from dataclasses import dataclass
import json
from typing import Protocol

import httpx
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.schemas.ai_answer import StructuredAnswerPayload


class AiProviderError(RuntimeError):
    """Raised when the configured AI provider fails or returns invalid structured output."""


@dataclass(frozen=True)
class AiGenerationResult:
    payload: StructuredAnswerPayload
    provider: str
    model_name: str


class AiAnswerProvider(Protocol):
    """Protocol for configurable AI answer generation providers."""

    provider_name: str
    model_name: str

    def generate_answer(
        self,
        question_text: str,
        marks_target: int,
        subject_name: str,
        subject_code: str,
        topic_titles: list[str],
        language: str,
        answer_format: str,
    ) -> AiGenerationResult:
        """Generate and Pydantic-validate an exam-oriented answer."""


def _marks_guidance(marks_target: int) -> str:
    if marks_target <= 2:
        return (
            f"Target weightage: {marks_target} mark(s). Write a crisp, direct 2-3 sentence "
            "definition, formula, or exact distinction. Avoid lengthy prose; keep sections to 1 concise block."
        )
    if marks_target <= 6:
        return (
            f"Target weightage: {marks_target} marks. Structure the answer into 3-5 clear points "
            "covering core concept/definition, key formula or steps, and a short example or comparison."
        )
    return (
        f"Target weightage: {marks_target} marks (long exam answer). Structure thoroughly with: "
        "(1) Introduction & Definition, (2) Step-by-step Derivation / Algorithm / Architecture, "
        "(3) Diagram or Component Breakdown, (4) Worked Example, and (5) Advantages, Limitations & Summary."
    )


def build_exam_prompt(
    question_text: str,
    marks_target: int,
    subject_name: str,
    subject_code: str,
    topic_titles: list[str],
    language: str,
    answer_format: str,
) -> str:
    """Build a strict JSON-output exam-answer prompt grounded in MAKAUT marks allocation."""
    topics_str = ", ".join(topic_titles) if topic_titles else "General Subject Syllabus"
    guidance = _marks_guidance(marks_target)

    return (
        "You are an academic exam-preparation assistant for MAKAUT B.Tech students.\n"
        "Answer the following previous-year university exam question accurately.\n"
        "Do NOT invent historical exam years or statistics.\n\n"
        f"Subject: {subject_code} - {subject_name}\n"
        f"Syllabus Topic(s): {topics_str}\n"
        f"Language: {language}\n"
        f"Format style: {answer_format}\n"
        f"{guidance}\n\n"
        f"Question ({marks_target} Marks): {question_text}\n\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        f'  "structured_for_marks": {marks_target},\n'
        '  "summary": "Brief 1-2 sentence direct overview",\n'
        '  "sections": [\n'
        '    {"heading": "Section heading or null", "body": "Clear explanation", "bullets": ["Optional bullet points"]}\n'
        "  ],\n"
        '  "exam_tips": ["Key formula, keyword, or diagram note to highlight in exam"]\n'
        "}"
    )


def _parse_json_payload(raw_text: str, expected_marks: int) -> StructuredAnswerPayload:
    """Extract JSON from model response and validate strictly with Pydantic."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()

    try:
        parsed_dict = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AiProviderError(f"AI response was not valid JSON: {exc}") from exc

    if isinstance(parsed_dict, dict) and "structured_for_marks" not in parsed_dict:
        parsed_dict["structured_for_marks"] = expected_marks

    try:
        payload = StructuredAnswerPayload.model_validate(parsed_dict)
    except ValidationError as exc:
        raise AiProviderError(f"AI response failed Pydantic validation: {exc}") from exc

    if payload.structured_for_marks != expected_marks:
        payload = payload.model_copy(update={"structured_for_marks": expected_marks})
    return payload


class GeminiApiProvider:
    """Google Gemini API provider (free-tier compatible REST client)."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model_name: str, timeout_seconds: float = 45.0) -> None:
        self.api_key = api_key
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds

    def generate_answer(
        self,
        question_text: str,
        marks_target: int,
        subject_name: str,
        subject_code: str,
        topic_titles: list[str],
        language: str,
        answer_format: str,
    ) -> AiGenerationResult:
        if not self.api_key:
            raise AiProviderError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY or switch AI_PROVIDER=ollama."
            )

        prompt = build_exam_prompt(
            question_text=question_text,
            marks_target=marks_target,
            subject_name=subject_name,
            subject_code=subject_code,
            topic_titles=topic_titles,
            language=language,
            answer_format=answer_format,
        )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
            },
        }

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(
                    url,
                    headers={"x-goog-api-key": self.api_key},
                    json=body,
                )
        except httpx.HTTPError as exc:
            raise AiProviderError(f"Gemini API request failed: {exc}") from exc

        if resp.status_code != 200:
            raise AiProviderError(
                f"Gemini API returned status {resp.status_code}: {resp.text[:300]}"
            )

        data = resp.json()
        try:
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AiProviderError("Unexpected Gemini API response structure.") from exc

        payload = _parse_json_payload(raw_text, marks_target)
        return AiGenerationResult(
            payload=payload,
            provider=self.provider_name,
            model_name=self.model_name,
        )


class OllamaProvider:
    """Local Ollama provider for open-weight model evaluation (₹0 local inference)."""

    provider_name = "ollama"

    def __init__(self, base_url: str, model_name: str, timeout_seconds: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds

    def generate_answer(
        self,
        question_text: str,
        marks_target: int,
        subject_name: str,
        subject_code: str,
        topic_titles: list[str],
        language: str,
        answer_format: str,
    ) -> AiGenerationResult:
        prompt = build_exam_prompt(
            question_text=question_text,
            marks_target=marks_target,
            subject_name=subject_name,
            subject_code=subject_code,
            topic_titles=topic_titles,
            language=language,
            answer_format=answer_format,
        )

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model_name,
                        "messages": [{"role": "user", "content": prompt}],
                        "format": "json",
                        "stream": False,
                    },
                )
        except httpx.HTTPError as exc:
            raise AiProviderError(f"Ollama request failed: {exc}") from exc

        if resp.status_code != 200:
            raise AiProviderError(
                f"Ollama returned status {resp.status_code}: {resp.text[:300]}"
            )

        data = resp.json()
        try:
            raw_text = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise AiProviderError("Unexpected Ollama response structure.") from exc

        payload = _parse_json_payload(raw_text, marks_target)
        return AiGenerationResult(
            payload=payload,
            provider=self.provider_name,
            model_name=self.model_name,
        )


def build_ai_provider(settings: Settings | None = None) -> AiAnswerProvider:
    """Instantiate the configured AI provider from application settings."""
    cfg = settings or get_settings()
    provider = cfg.ai_provider.strip().lower()
    if provider == "ollama":
        return OllamaProvider(
            base_url=cfg.ollama_base_url,
            model_name=cfg.ollama_model,
            timeout_seconds=cfg.ai_timeout_seconds,
        )
    if provider == "gemini":
        return GeminiApiProvider(
            api_key=cfg.gemini_api_key,
            model_name=cfg.gemini_model,
            timeout_seconds=cfg.ai_timeout_seconds,
        )
    raise AiProviderError(f"Unsupported AI_PROVIDER: '{cfg.ai_provider}'.")
