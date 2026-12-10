from dataclasses import dataclass
import re

from app.services.pdf_extractor import ExtractedPageText


@dataclass(frozen=True)
class ParsedQuestion:
    page_number: int
    question_number: str
    marks: int
    question_text: str
    ocr_confidence: float | None


_HEADER_IGNORE_RE = re.compile(
    r"^("
    r"MAULANA ABUL KALAM AZAD UNIVERSITY|"
    r"Paper\s*Code\s*:|"
    r"Time\s*Allotted\s*:|"
    r"Full\s*Marks\s*:|"
    r"The figures in the margin|"
    r"Candidates are required to give|"
    r"Page\s+\d+(\s+of\s+\d+)?$|"
    r"[—\-]+\s*END OF PAPER\s*[—\-]+|"
    r"Turn\s*Over|"
    r"^\d+\s*/\s*\d+$"
    r")",
    re.IGNORECASE,
)

_GROUP_RE = re.compile(
    r"^Group\s*[—\-–:]?\s*([A-C])\b",
    re.IGNORECASE,
)

_INSTRUCTION_RE = re.compile(
    r"^(?:(\d+)\.\s*)?Answer\s+any\b",
    re.IGNORECASE,
)

# e.g. "1. (i) What is..." or "2. (a) Explain..." or "Q3 (a) Explain..."
_NUM_SUB_RE = re.compile(
    r"^(?:Q\s*)?(\d+)\s*[.)]?\s*\(([a-z]|[ivxlcdm]+)\)\s+(.+)$",
    re.IGNORECASE,
)

# e.g. "(i) What is..." or "(a) Differentiate..."
_SUB_ONLY_RE = re.compile(
    r"^\(([a-z]|[ivxlcdm]+)\)\s+(.+)$",
    re.IGNORECASE,
)

# e.g. "3. Explain..." or "Q3 Explain..."
_NUM_ONLY_RE = re.compile(
    r"^(?:Q\s*)?(\d+)\s*[.)]\s+(.+)$",
    re.IGNORECASE,
)

# Trailing marks like "[5]", "[2+3]", "(5 Marks)", "[10 marks]"
_TRAILING_MARKS_RE = re.compile(
    r"(?:\[(\d+(?:\s*\+\s*\d+)*)(?:\s*marks?)?\]|\((\d+(?:\s*\+\s*\d+)*)\s*marks?\))\s*$",
    re.IGNORECASE,
)

_GROUP_DEFAULT_MARKS = {
    "A": 1,
    "B": 5,
    "C": 15,
}


def clean_extracted_text(raw_text: str) -> list[str]:
    """Normalize whitespace and return cleaned non-empty lines from page text."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Fix soft line-break hyphenations like "back-\npropagation" -> "backpropagation"
    normalized = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", normalized)
    lines: list[str] = []
    for raw_line in normalized.split("\n"):
        cleaned = re.sub(r"\s+", " ", raw_line).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def _extract_marks(text: str, default_marks: int) -> tuple[str, int]:
    """Strip trailing marks notation like [5] or [2+3] and return (clean_text, marks)."""
    match = _TRAILING_MARKS_RE.search(text)
    if not match:
        return text.strip(), default_marks

    expr = match.group(1) or match.group(2)
    parts = [int(p.strip()) for p in expr.split("+") if p.strip().isdigit()]
    marks = sum(parts) if parts else default_marks
    cleaned = text[: match.start()].strip()
    return cleaned, marks


def parse_questions_from_pages(pages: list[ExtractedPageText]) -> list[ParsedQuestion]:
    """Identify and normalize MAKAUT questions across extracted PDF pages."""
    results: list[ParsedQuestion] = []

    current_group_marks = 5
    current_parent_num: str | None = None

    active_page: int | None = None
    active_qnum: str | None = None
    active_lines: list[str] = []
    active_conf: float | None = None
    active_default_marks = 5

    def flush_active() -> None:
        nonlocal active_page, active_qnum, active_lines, active_conf
        if active_qnum is None or active_page is None or not active_lines:
            active_page = None
            active_qnum = None
            active_lines = []
            active_conf = None
            return

        joined = re.sub(r"\s+", " ", " ".join(active_lines)).strip()
        clean_text, marks = _extract_marks(joined, active_default_marks)
        if clean_text:
            results.append(
                ParsedQuestion(
                    page_number=active_page,
                    question_number=active_qnum,
                    marks=marks,
                    question_text=clean_text,
                    ocr_confidence=active_conf,
                )
            )
        active_page = None
        active_qnum = None
        active_lines = []
        active_conf = None

    for page in pages:
        lines = clean_extracted_text(page.raw_text)
        for line in lines:
            if _HEADER_IGNORE_RE.match(line):
                continue

            group_match = _GROUP_RE.match(line)
            if group_match:
                flush_active()
                group_letter = group_match.group(1).upper()
                current_group_marks = _GROUP_DEFAULT_MARKS.get(group_letter, 5)
                current_parent_num = "1" if group_letter == "A" else None
                continue

            instr_match = _INSTRUCTION_RE.match(line)
            if instr_match:
                flush_active()
                if instr_match.group(1):
                    current_parent_num = instr_match.group(1)
                # Detect instruction default like [5 × 3 = 15] or [1 × 10 = 10]
                m_instr = re.search(r"\[(\d+)\s*[×x*]\s*\d+", line)
                if m_instr:
                    current_group_marks = int(m_instr.group(1))
                continue

            m_num_sub = _NUM_SUB_RE.match(line)
            if m_num_sub:
                flush_active()
                parent, sub, rest = m_num_sub.group(1), m_num_sub.group(2), m_num_sub.group(3)
                current_parent_num = parent
                active_page = page.page_number
                active_qnum = f"Q{parent} ({sub})"
                active_lines = [rest]
                active_conf = page.ocr_confidence
                active_default_marks = current_group_marks
                continue

            m_sub = _SUB_ONLY_RE.match(line)
            if m_sub:
                flush_active()
                sub, rest = m_sub.group(1), m_sub.group(2)
                active_page = page.page_number
                active_qnum = (
                    f"Q{current_parent_num} ({sub})"
                    if current_parent_num
                    else f"Q ({sub})"
                )
                active_lines = [rest]
                active_conf = page.ocr_confidence
                active_default_marks = current_group_marks
                continue

            m_num = _NUM_ONLY_RE.match(line)
            if m_num:
                flush_active()
                num, rest = m_num.group(1), m_num.group(2)
                current_parent_num = num
                active_page = page.page_number
                active_qnum = f"Q{num}"
                active_lines = [rest]
                active_conf = page.ocr_confidence
                active_default_marks = current_group_marks
                continue

            # Ignore subject line header like "PCC-CS701 / Machine Learning"
            if re.match(r"^[A-Z]{2,5}-[A-Z0-9]+\s*/\s*.+$", line):
                continue

            # Continuation line for the active question
            if active_qnum is not None:
                active_lines.append(line)

    flush_active()
    return results
