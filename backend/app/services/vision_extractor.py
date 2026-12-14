import base64
from dataclasses import dataclass
import json
import time
from typing import Callable, Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import Settings, get_settings


class VisionExtractionError(RuntimeError):
    """Raised when a configured Vision AI provider fails or returns invalid structured JSON."""


class ExtractedSubQuestionItem(BaseModel):
    """Normalized sub-question schema matching the common extraction contract."""

    marker: str = Field(min_length=1, max_length=16)
    question_text: str = Field(min_length=1)
    marks: int | None = Field(default=None, ge=1, le=100)


class ExtractedQuestionBlock(BaseModel):
    """Normalized question/group block extracted from a document page."""

    group: str | None = Field(default=None, max_length=16)
    question_number: str = Field(min_length=1, max_length=32)
    question_text: str | None = None
    marks: int | None = Field(default=None, ge=1, le=100)
    sub_questions: list[ExtractedSubQuestionItem] = Field(default_factory=list)
    source_page: int = Field(ge=1)


class VisionPageStructure(BaseModel):
    """Structured extraction output expected from any Vision AI provider."""

    source_page: int = Field(ge=1)
    raw_text: str = ""
    questions: list[ExtractedQuestionBlock] = Field(default_factory=list)
    unparsed_text: str | None = None
    warnings: list[str] = Field(default_factory=list)


class VisionSyllabusText(BaseModel):
    """Structured verbatim syllabus text extracted from a scanned page or screenshot."""

    source_page: int = Field(ge=1)
    raw_text: str = ""
    warnings: list[str] = Field(default_factory=list)


class VisionExtractionProvider(Protocol):
    """Pluggable interface for Phase 2/5 Vision AI document understanding."""

    provider_name: str
    model_name: str

    def extract_page_structure(
        self, image_png_bytes: bytes, page_number: int
    ) -> VisionPageStructure:
        """Analyze a rendered PYQ page image and return Pydantic-validated JSON structure."""

    def extract_syllabus_text(
        self, image_png_bytes: bytes, page_number: int
    ) -> VisionSyllabusText:
        """Transcribe a syllabus page/screenshot preserving modules, codes, and topics verbatim."""


@dataclass(frozen=True)
class VisionProviderStatus:
    configured_provider: str
    is_enabled: bool
    note: str


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    return cleaned


def _build_pyq_vision_prompt(page_number: int) -> str:
    return (
        "You are transcribing a scanned MAKAUT B.Tech university question paper page.\n"
        f"This image is page {page_number}.\n"
        "STRICT RULES:\n"
        "1. Read EVERY visible question, sub-question, code snippet, MCQ option, and marks annotation on this page.\n"
        "2. Transcribe wording VERBATIM from the image. Do NOT invent missing words or write answers.\n"
        "3. Use visual layout to interpret faint/smudged markers accurately (e.g., (i)..(xii), (a)..(c), Group A/B/C, marks like [5] or [2+3]).\n"
        "4. Keep MCQ choices (a, b, c, d) or statement bullets inside their parent question's question_text.\n"
        "5. If any partial/unreadable fragment cannot be assigned cleanly, put it verbatim in unparsed_text and add a warning.\n"
        "6. Ignore website watermarks/URLs like makaut.com.\n\n"
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        f'  "source_page": {page_number},\n'
        '  "raw_text": "Plain verbatim transcription of the page questions",\n'
        '  "questions": [\n'
        "    {\n"
        '      "group": "A" | "B" | "C" | null,\n'
        '      "question_number": "1" | "2" | ...,\n'
        '      "question_text": "Full text if no sub_questions, else null",\n'
        '      "marks": 5,\n'
        '      "sub_questions": [\n'
        '        {"marker": "i" | "a", "question_text": "Verbatim text", "marks": 1}\n'
        "      ],\n"
        f'      "source_page": {page_number}\n'
        "    }\n"
        "  ],\n"
        '  "unparsed_text": null,\n'
        '  "warnings": []\n'
        "}"
    )


def _build_syllabus_vision_prompt(page_number: int) -> str:
    return (
        "You are transcribing a MAKAUT B.Tech university syllabus screenshot or scanned page.\n"
        f"This image is page {page_number}.\n"
        "STRICT RULES:\n"
        "1. Preserve every module/unit heading exactly on its own line starting with 'Module X: Title' or 'Unit X: Title'.\n"
        "2. Transcribe all topics, subtopics, credit hours, and course codes verbatim.\n"
        "3. Do NOT summarize, omit, or invent syllabus content.\n\n"
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        f'  "source_page": {page_number},\n'
        '  "raw_text": "Line-separated verbatim syllabus transcription",\n'
        '  "warnings": []\n'
        "}"
    )


class GeminiVisionProvider:
    """Google Gemini API free-tier multimodal Vision extractor with bounded retry/backoff."""

    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-3.5-flash-lite",
        timeout_seconds: float = 45.0,
        max_retries: int = 3,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.api_key = api_key
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._sleep = sleep_fn

    def _post_multimodal_json(self, prompt: str, image_png_bytes: bytes) -> dict:
        if not self.api_key:
            raise VisionExtractionError(
                "GEMINI_API_KEY is not configured for Gemini Vision extraction."
            )

        encoded_img = base64.b64encode(image_png_bytes).decode("ascii")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {
                            "inlineData": {
                                "mimeType": "image/png",
                                "data": encoded_img,
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.1,
            },
        }

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(
                        url,
                        headers={"x-goog-api-key": self.api_key},
                        json=body,
                    )
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    self._sleep(1.5 * (attempt + 1))
                    continue
                raise VisionExtractionError(f"Gemini Vision request failed: {exc}") from exc

            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                headers = getattr(resp, "headers", None) or {}
                retry_after_raw = str(headers.get("Retry-After", "")).strip()
                delay = 2.0 * (attempt + 1)
                if retry_after_raw.isdigit():
                    delay = min(max(float(retry_after_raw), 1.0), 10.0)
                self._sleep(delay)
                continue

            if resp.status_code != 200:
                raise VisionExtractionError(
                    f"Gemini Vision API returned status {resp.status_code}: {resp.text[:300]}"
                )

            data = resp.json()
            try:
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError, TypeError) as exc:
                raise VisionExtractionError(
                    "Unexpected Gemini Vision API response structure."
                ) from exc

            cleaned = _strip_json_fences(raw_text)
            try:
                parsed = json.loads(cleaned)
            except json.JSONDecodeError as exc:
                raise VisionExtractionError(
                    f"Gemini Vision output was not valid JSON: {exc}"
                ) from exc

            if not isinstance(parsed, dict):
                raise VisionExtractionError("Gemini Vision output JSON must be an object.")
            return parsed

        raise VisionExtractionError(f"Gemini Vision failed after retries: {last_error}")

    def extract_page_structure(
        self, image_png_bytes: bytes, page_number: int
    ) -> VisionPageStructure:
        prompt = _build_pyq_vision_prompt(page_number)
        parsed = self._post_multimodal_json(prompt, image_png_bytes)
        parsed.setdefault("source_page", page_number)
        for q in parsed.get("questions", []):
            if isinstance(q, dict):
                q.setdefault("source_page", page_number)
        try:
            return VisionPageStructure.model_validate(parsed)
        except ValidationError as exc:
            raise VisionExtractionError(
                f"Gemini Vision output failed Pydantic validation: {exc}"
            ) from exc

    def extract_syllabus_text(
        self, image_png_bytes: bytes, page_number: int
    ) -> VisionSyllabusText:
        prompt = _build_syllabus_vision_prompt(page_number)
        parsed = self._post_multimodal_json(prompt, image_png_bytes)
        parsed.setdefault("source_page", page_number)
        try:
            return VisionSyllabusText.model_validate(parsed)
        except ValidationError as exc:
            raise VisionExtractionError(
                f"Gemini Vision syllabus output failed validation: {exc}"
            ) from exc


def get_vision_extractor(
    settings: Settings | None = None,
) -> VisionExtractionProvider | None:
    """Return configured Vision AI extractor (Gemini free tier when configured), else None."""
    cfg = settings or get_settings()
    provider = cfg.vision_ai_provider.strip().lower()
    if provider in ("", "none", "disabled"):
        return None
    if provider == "auto":
        if not cfg.gemini_api_key.strip():
            return None
        return GeminiVisionProvider(
            api_key=cfg.gemini_api_key.strip(),
            model_name=cfg.gemini_vision_model,
            timeout_seconds=cfg.ai_timeout_seconds,
        )
    if provider == "gemini":
        if not cfg.gemini_api_key.strip():
            raise VisionExtractionError(
                "GEMINI_API_KEY is required when VISION_AI_PROVIDER=gemini."
            )
        return GeminiVisionProvider(
            api_key=cfg.gemini_api_key.strip(),
            model_name=cfg.gemini_vision_model,
            timeout_seconds=cfg.ai_timeout_seconds,
        )
    raise VisionExtractionError(
        f"Unsupported VISION_AI_PROVIDER '{provider}'. Supported values: 'auto', 'gemini', 'none'."
    )
