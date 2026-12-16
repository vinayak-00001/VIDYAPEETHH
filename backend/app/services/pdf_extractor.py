from dataclasses import dataclass
import io
import logging
from pathlib import Path
import re

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
import pymupdf
import pytesseract

from app.core.config import get_settings
from app.services.vision_extractor import VisionExtractionError, VisionExtractionProvider

logger = logging.getLogger("vidyapeethh.pdf_extractor")

ALLOWED_IMAGE_PIL_FORMATS = {"PNG", "JPEG", "WEBP"}
MAX_IMAGE_PIXELS = 25_000_000


class OcrUnavailableError(RuntimeError):
    """Raised when scanned PDF OCR is required but Tesseract binary is unavailable."""


class InvalidImageError(ValueError):
    """Raised when an uploaded image screenshot cannot be safely decoded."""


class PdfPageLimitExceededError(ValueError):
    """Raised when a PDF exceeds the maximum allowed page count before OCR."""


@dataclass(frozen=True)
class ExtractedPageText:
    page_number: int
    raw_text: str
    used_ocr: bool
    ocr_confidence: float | None
    page_classification: str = "digital"
    extraction_method: str = "pymupdf"
    structured_data: dict | None = None


@dataclass(frozen=True)
class PdfExtractionResult:
    page_count: int
    pages: list[ExtractedPageText]
    document_classification: str = "digital"


def classify_pdf_page(
    page: pymupdf.Page, min_digital_chars_per_page: int = 40, sort_text: bool = True
) -> tuple[str, str]:
    """Classify a PDF page as 'digital' or 'scanned' and return its usable embedded text."""
    digital_text = (page.get_text("text", sort=sort_text) or "").strip()
    if len(digital_text) < min_digital_chars_per_page:
        return "scanned", digital_text

    # Guard against PDFs whose embedded layer has replacement or Private-Use-Area broken glyphs
    bad_chars = digital_text.count("\ufffd")
    if bad_chars / max(len(digital_text), 1) > 0.15:
        return "scanned", ""

    pua_chars = sum(1 for ch in digital_text if 0xE000 <= ord(ch) <= 0xF8FF)
    if pua_chars >= 3:
        return "scanned", ""

    # Detect multi-column table PDFs where question numbers & marks are detached from question bodies
    detached_marks = re.findall(
        r"(?m)^\s*\d{1,2}\.\s*\n\s*\[\s*\d+(?:\s*\+\s*\d+)*\s*\]",
        digital_text,
    )
    if len(detached_marks) >= 2:
        return "scanned", ""

    return "digital", digital_text


def _summarize_document_classification(pages: list[ExtractedPageText]) -> str:
    classes = {p.page_classification for p in pages}
    if not classes or classes == {"digital"}:
        return "digital"
    if classes == {"scanned"}:
        return "scanned"
    return "mixed"


def _deskew_gray(gray: np.ndarray) -> np.ndarray:
    """Correct small scan skew angles using foreground text pixel orientation."""
    inverted = cv2.bitwise_not(gray)
    _, thresh = cv2.threshold(inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 50:
        return gray

    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle

    if abs(angle) < 0.5 or abs(angle) > 15.0:
        return gray

    height, width = gray.shape[:2]
    center = (width // 2, height // 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        gray,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def preprocess_scanned_image(rgb_image: np.ndarray) -> np.ndarray:
    """Apply grayscale, deskewing, and contrast normalization without blurring thin numbers."""
    gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
    if float(np.mean(gray)) < 127.0:
        gray = cv2.bitwise_not(gray)
    deskewed = _deskew_gray(gray)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(deskewed)


def _run_tesseract_with_confidence(processed_image: np.ndarray) -> tuple[str, float]:
    """Run Tesseract OCR and return extracted text and normalized confidence (0..1)."""
    pil_img = Image.fromarray(processed_image)
    try:
        data = pytesseract.image_to_data(
            pil_img,
            config="--oem 3 --psm 6",
            output_type=pytesseract.Output.DICT,
        )
        raw_text = pytesseract.image_to_string(pil_img, config="--oem 3 --psm 6")
    except pytesseract.TesseractNotFoundError as exc:
        raise OcrUnavailableError(
            "Tesseract OCR binary is not installed or not found on PATH."
        ) from exc

    confidences = [
        float(c)
        for c in data.get("conf", [])
        if isinstance(c, (int, float, str)) and str(c).lstrip("-").isdigit() and int(c) >= 0
    ]
    avg_conf = round(sum(confidences) / len(confidences) / 100.0, 4) if confidences else 0.0
    return raw_text, avg_conf


def _pixmap_to_rgb(page: pymupdf.Page, dpi: int) -> np.ndarray:
    """Render a PyMuPDF page at the given DPI and normalize into an RGB array."""
    pixmap = page.get_pixmap(dpi=dpi)
    rgb = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )
    if pixmap.n == 4:
        return cv2.cvtColor(rgb, cv2.COLOR_RGBA2RGB)
    if pixmap.n == 1:
        return cv2.cvtColor(rgb, cv2.COLOR_GRAY2RGB)
    return rgb


def extract_pdf_pages(
    pdf_path: Path,
    min_digital_chars_per_page: int = 40,
    ocr_dpi: int = 400,
    vision_dpi: int = 200,
    vision_provider: VisionExtractionProvider | None = None,
    cached_pages: dict[int, ExtractedPageText] | None = None,
    reprocess_pages: set[int] | None = None,
    document_purpose: str = "pyq",
    max_pages: int | None = None,
) -> PdfExtractionResult:
    """Classify pages and extract via PyMuPDF (digital) or Vision AI / OpenCV+Tesseract (scanned)."""
    pages: list[ExtractedPageText] = []
    cached_lookup = cached_pages or {}
    reprocess_set = reprocess_pages or set()

    with pymupdf.open(pdf_path) as doc:
        if doc.needs_pass:
            raise ValueError("Password-protected or encrypted PDFs are not supported.")
        page_count = len(doc)
        if max_pages is not None and page_count > max_pages:
            raise PdfPageLimitExceededError(
                f"PDF contains {page_count} pages, exceeding the maximum limit of {max_pages} pages."
            )
        for idx in range(page_count):
            page_num = idx + 1
            if page_num in cached_lookup and page_num not in reprocess_set:
                pages.append(cached_lookup[page_num])
                continue

            page = doc[idx]
            classification, digital_text = classify_pdf_page(
                page,
                min_digital_chars_per_page,
                sort_text=(document_purpose != "syllabus"),
            )

            if classification == "digital":
                pages.append(
                    ExtractedPageText(
                        page_number=page_num,
                        raw_text=digital_text,
                        used_ocr=False,
                        ocr_confidence=None,
                        page_classification="digital",
                        extraction_method="pymupdf",
                    )
                )
                continue

            if vision_provider is not None:
                try:
                    vision_rgb = _pixmap_to_rgb(page, vision_dpi)
                    png_buf = io.BytesIO()
                    Image.fromarray(vision_rgb).save(png_buf, format="PNG")
                    if document_purpose == "syllabus":
                        syl_res = vision_provider.extract_syllabus_text(
                            png_buf.getvalue(), page_num
                        )
                        pages.append(
                            ExtractedPageText(
                                page_number=page_num,
                                raw_text=syl_res.raw_text.strip(),
                                used_ocr=True,
                                ocr_confidence=None,
                                page_classification="scanned",
                                extraction_method="vision_ai",
                            )
                        )
                        continue
                    vision_struct = vision_provider.extract_page_structure(
                        png_buf.getvalue(), page_num
                    )
                    pages.append(
                        ExtractedPageText(
                            page_number=page_num,
                            raw_text=vision_struct.raw_text.strip(),
                            used_ocr=True,
                            ocr_confidence=None,
                            page_classification="scanned",
                            extraction_method="vision_ai",
                            structured_data=vision_struct.model_dump(),
                        )
                    )
                    continue
                except VisionExtractionError:
                    pass  # Fall back gracefully to local OpenCV + Tesseract OCR

            if not get_settings().ocr_enabled:
                logger.warning(
                    "Skipping local Tesseract OCR on page %d because OCR_ENABLED is false.",
                    page_num,
                )
                pages.append(
                    ExtractedPageText(
                        page_number=page_num,
                        raw_text="",
                        used_ocr=False,
                        ocr_confidence=None,
                        page_classification="scanned",
                        extraction_method="skipped_ocr_disabled",
                    )
                )
                continue

            ocr_rgb = _pixmap_to_rgb(page, ocr_dpi)
            processed = preprocess_scanned_image(ocr_rgb)
            ocr_text, ocr_conf = _run_tesseract_with_confidence(processed)
            pages.append(
                ExtractedPageText(
                    page_number=page_num,
                    raw_text=ocr_text.strip(),
                    used_ocr=True,
                    ocr_confidence=ocr_conf,
                    page_classification="scanned",
                    extraction_method="tesseract",
                )
            )

    doc_class = _summarize_document_classification(pages)
    return PdfExtractionResult(
        page_count=page_count,
        pages=pages,
        document_classification=doc_class,
    )


def preprocess_screenshot_image(rgb_image: np.ndarray) -> np.ndarray:
    """Prepare UI or mobile screenshots (light or dark mode) for sharp Tesseract OCR."""
    gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
    if float(np.mean(gray)) < 127.0:
        gray = cv2.bitwise_not(gray)

    height, width = gray.shape[:2]
    if width < 1600 or height < 1200:
        gray = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)

    deskewed = _deskew_gray(gray)
    _, thresholded = cv2.threshold(
        deskewed, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
    )
    return thresholded


def _decode_validated_rgb_image(raw_bytes: bytes) -> Image.Image:
    """Decode and validate an image buffer safely against corruption or pixel bombs."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if (img.format or "").upper() not in ALLOWED_IMAGE_PIL_FORMATS:
                raise InvalidImageError(
                    "Unsupported image format. Please upload PNG, JPG, or WebP screenshots."
                )
            width, height = img.size
            if width <= 0 or height <= 0 or (width * height) > MAX_IMAGE_PIXELS:
                raise InvalidImageError(
                    "Image dimensions exceed the maximum supported resolution."
                )
            transposed = ImageOps.exif_transpose(img)
            return transposed.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise InvalidImageError(
            "Uploaded file is not a valid readable screenshot image."
        ) from exc


def extract_images_and_build_pdf(
    image_bytes_list: list[bytes],
    vision_provider: VisionExtractionProvider | None = None,
) -> tuple[bytes, PdfExtractionResult]:
    """Run Vision AI (or OpenCV+Tesseract fallback) on syllabus screenshots and archive as PDF."""
    if not image_bytes_list:
        raise InvalidImageError("At least one screenshot image is required.")

    rgb_images: list[Image.Image] = []
    pages: list[ExtractedPageText] = []

    for idx, raw_bytes in enumerate(image_bytes_list, start=1):
        rgb_pil = _decode_validated_rgb_image(raw_bytes)
        rgb_images.append(rgb_pil)

        if vision_provider is not None:
            try:
                png_buf = io.BytesIO()
                rgb_pil.save(png_buf, format="PNG")
                syl_res = vision_provider.extract_syllabus_text(png_buf.getvalue(), idx)
                if syl_res.raw_text.strip():
                    pages.append(
                        ExtractedPageText(
                            page_number=idx,
                            raw_text=syl_res.raw_text.strip(),
                            used_ocr=True,
                            ocr_confidence=None,
                            page_classification="scanned",
                            extraction_method="vision_ai",
                        )
                    )
                    continue
            except VisionExtractionError:
                pass  # Fall back gracefully to local OpenCV + Tesseract OCR

        if not get_settings().ocr_enabled:
            logger.warning(
                "Skipping local Tesseract OCR on screenshot %d because OCR_ENABLED is false.",
                idx,
            )
            raise OcrUnavailableError(
                "Local Tesseract OCR is disabled and Vision AI could not extract text."
            )

        rgb_arr = np.asarray(rgb_pil, dtype=np.uint8)
        processed = preprocess_screenshot_image(rgb_arr)
        ocr_text, ocr_conf = _run_tesseract_with_confidence(processed)
        pages.append(
            ExtractedPageText(
                page_number=idx,
                raw_text=ocr_text.strip(),
                used_ocr=True,
                ocr_confidence=ocr_conf,
                page_classification="scanned",
                extraction_method="tesseract",
            )
        )

    pdf_buffer = io.BytesIO()
    first, rest = rgb_images[0], rgb_images[1:]
    first.save(
        pdf_buffer,
        format="PDF",
        resolution=150.0,
        save_all=True,
        append_images=rest,
    )
    return pdf_buffer.getvalue(), PdfExtractionResult(
        page_count=len(pages),
        pages=pages,
        document_classification="scanned",
    )
