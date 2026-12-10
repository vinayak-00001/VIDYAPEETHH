from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
import pymupdf
import pytesseract


class OcrUnavailableError(RuntimeError):
    """Raised when scanned PDF OCR is required but Tesseract binary is unavailable."""


@dataclass(frozen=True)
class ExtractedPageText:
    page_number: int
    raw_text: str
    used_ocr: bool
    ocr_confidence: float | None


@dataclass(frozen=True)
class PdfExtractionResult:
    page_count: int
    pages: list[ExtractedPageText]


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
    """Apply grayscale, noise removal, deskewing, and adaptive thresholding for OCR."""
    gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
    denoised = cv2.medianBlur(gray, 3)
    deskewed = _deskew_gray(denoised)
    thresholded = cv2.adaptiveThreshold(
        deskewed,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )
    return thresholded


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


def extract_pdf_pages(
    pdf_path: Path,
    min_digital_chars_per_page: int = 40,
    ocr_dpi: int = 300,
) -> PdfExtractionResult:
    """Extract text page-by-page using PyMuPDF first, falling back to OpenCV + Tesseract OCR."""
    pages: list[ExtractedPageText] = []

    with pymupdf.open(pdf_path) as doc:
        page_count = len(doc)
        for idx in range(page_count):
            page = doc[idx]
            digital_text = (page.get_text("text") or "").strip()

            if len(digital_text) >= min_digital_chars_per_page:
                pages.append(
                    ExtractedPageText(
                        page_number=idx + 1,
                        raw_text=digital_text,
                        used_ocr=False,
                        ocr_confidence=None,
                    )
                )
                continue

            pixmap = page.get_pixmap(dpi=ocr_dpi)
            rgb = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                pixmap.height, pixmap.width, pixmap.n
            )
            if pixmap.n == 4:
                rgb = cv2.cvtColor(rgb, cv2.COLOR_RGBA2RGB)
            elif pixmap.n == 1:
                rgb = cv2.cvtColor(rgb, cv2.COLOR_GRAY2RGB)

            processed = preprocess_scanned_image(rgb)
            ocr_text, ocr_conf = _run_tesseract_with_confidence(processed)
            pages.append(
                ExtractedPageText(
                    page_number=idx + 1,
                    raw_text=ocr_text.strip(),
                    used_ocr=True,
                    ocr_confidence=ocr_conf,
                )
            )

    return PdfExtractionResult(page_count=page_count, pages=pages)
