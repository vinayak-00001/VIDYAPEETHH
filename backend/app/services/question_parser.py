from dataclasses import dataclass, replace
import re

from app.services.extraction_validator import validate_extracted_questions
from app.services.pdf_extractor import ExtractedPageText
from app.services.vision_extractor import VisionPageStructure


@dataclass(frozen=True)
class ParsedQuestion:
    page_number: int
    question_number: str
    marks: int
    question_text: str
    ocr_confidence: float | None
    exam_group: str | None = None
    extraction_method: str | None = None
    validation_warnings: tuple[str, ...] = ()


_HEADER_IGNORE_RE = re.compile(
    r"^("
    r"(?:.*?\b)?MAULANA\s+ABUL\s+KALAM\s+AZAD\s+UNIVERSITY|"
    r"(?:.*?\b)?Paper\s*C[ao]de\s*:|"
    r"UPID\s*:|"
    r"Name\s*:\s*[.\u2026_\-\s]+|"
    r"Roll\s*No\.?\s*:|"
    r"Invigilator['’]?s\s+Signature\s*:|"
    r"[A-Z0-9]{1,6}/B\.?TECH\b|"
    r"\(\s*(?:Multiple\s+Choice|Very\s+Short\s+Answer|Short\s+Answer|Long\s+Answer)\s+Type\s+Questions?\s*\)|"
    r"Time\s*Allotted\s*:|"
    r"Full\s*Marks\s*:|"
    r"The\s+[Ff]igures\s+in\s+the\s+margin|"
    r"Candidates?\s+(?:are|is)\s+required\s+to\s+give|"
    r"Page\s+\d+(\s+of\s+\d+)?$|"
    r"[—\-*#]+\s*(?:END|FAD)\s+OF\s+PAPER|"
    r"Turn\s*Over|"
    r"(?:https?|h[it][tp]{1,2}o?s?)://\S+|www\.makaut\.\S+|"
    r"^[|\s._]+$|"
    r"^\d{4}$|"
    r"^\d+\s*\d+\s*=\s*\d+$|"
    r"^\d+\s*/\s*\d+$"
    r")",
    re.IGNORECASE,
)

_GROUP_RE = re.compile(
    r"^Group\s*[—\-–:\u00b7\u2022]?\s*([A-C])\b",
    re.IGNORECASE,
)

_INSTRUCTION_RE = re.compile(
    r"^(?:(\d+)\s*[.,)]?\s*)?(?:An\s*s?w?er\s+(?:any|all)|Choose\s+the\s+correct\s+al[a-z\s]*\s+for\s+(?:any|all))\b",
    re.IGNORECASE,
)

_NOISE_PREFIX = r"^[~*•·.,:;\"'‘’“”`\\/<>\-_|\s]{0,5}"

# e.g. "1. (i) What...", "2. (a) Explain...", "7. {a} ...", "11. a) Explain..."
_NUM_SUB_RE = re.compile(
    _NOISE_PREFIX + r"(?:Q\s*)?(\d{1,2})\s*[.,°:)]?\s*[\(\[\{<]\s*([a-z]|[ivxlcdm]+)\s*[\)\]\}>]\s+(.+)$",
    re.IGNORECASE,
)
_NUM_SUB_RIGHT_BRACKET_RE = re.compile(
    _NOISE_PREFIX + r"(?:Q\s*)?(\d{1,2})\s*[.,°:]\s*([a-d]|[ivxlcdm]+)\s*[\)\]\}>]\s+(.+)$",
    re.IGNORECASE,
)
# OCR-garbled sub-tag right after question number like "7.8) What..." or "8. sf} What..."
_NUM_GARBLED_SUB_RE = re.compile(
    _NOISE_PREFIX + r"(?:Q\s*)?(\d{1,2})\s*[.,°:]+\s*[A-Za-z0-9]{1,3}[\)\]\}>]\s+([A-Z].+)$",
)

# e.g. "(i) What is...", "(a) Differentiate...", "{c) Write..."
_SUB_ONLY_RE = re.compile(
    _NOISE_PREFIX + r"[\(\[\{<]\s*([a-z]|[ivxlcdm]+)\s*[\)\]\}>]\s+(.+)$",
    re.IGNORECASE,
)
# OCR-garbled roman marker in Group A like "() The...", "(*) A class...", "c'™) Which...", '<<") What...'
_GROUP_A_GARBLED_PAREN_RE = re.compile(
    r"^\s*(?:[\(\[\{<][^\)\]\}>]{0,4}[\)\]\}>]|[^\s\(\[\{]{1,5}[\)\}\]])\s+((?:[A-Z]|main\s*\().+)$"
)

# e.g. "3. Explain...", "3° What...", "Q3 Explain...", "4, ..."
_NUM_ONLY_RE = re.compile(
    _NOISE_PREFIX + r"(?:Q\s*)?(\d{1,2})\s*[.,°:)]\s+(.+)$",
    re.IGNORECASE,
)
# Question number missing punctuation before capital letter, e.g. "6 Why multiple..."
_NUM_BARE_RE = re.compile(
    _NOISE_PREFIX + r"(?:Q\s*)?(\d{1,2})\s+([A-Z].+)$",
)

# Trailing marks like "[5]", "[2+3]", "(5 Marks)", "(5 ]", "[ 4+2 ]", "(7) ;", "[5] |"
_TRAILING_MARKS_RE = re.compile(
    r"(?:\[\s*(\d+(?:\s*[+*]\s*\d+)*)(?:\s*marks?)?\s*[\]\)]|\(\s*(\d+(?:\s*[+*]\s*\d+)*)(?:\s*marks?)?\s*[\)\]])(?:\s*[|.;,]+)?\s*$",
    re.IGNORECASE,
)

_GROUP_DEFAULT_MARKS = {
    "A": 1,
    "B": 5,
    "C": 15,
}

_ROMAN_TO_INT = {
    "i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5,
    "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10,
    "xi": 11, "xii": 12, "xiii": 13, "xiv": 14, "xv": 15,
}
_INT_TO_ROMAN = {v: k for k, v in _ROMAN_TO_INT.items()}


_STANDALONE_MARKER_RE = re.compile(
    r"^(?:Q\s*)?(?:\d{1,2}\s*[.)]|[\(\[\{]\s*(?:[a-z]|[ivxlcdm]+)\s*[\)\]\}])\s*$",
    re.IGNORECASE,
)


def clean_extracted_text(raw_text: str) -> list[str]:
    """Normalize whitespace, rejoin wrapped marker lines, and return non-empty lines."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Fix soft line-break hyphenations like "back-\npropagation" -> "backpropagation"
    normalized = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", normalized)
    raw_lines = [
        re.sub(r"\s+", " ", raw_line).strip()
        for raw_line in normalized.split("\n")
        if raw_line.strip()
    ]
    lines: list[str] = []
    idx = 0
    while idx < len(raw_lines):
        curr = raw_lines[idx]
        if (
            _STANDALONE_MARKER_RE.match(curr)
            and idx + 1 < len(raw_lines)
            and not _HEADER_IGNORE_RE.match(raw_lines[idx + 1])
            and not _GROUP_RE.match(raw_lines[idx + 1])
        ):
            lines.append(f"{curr} {raw_lines[idx + 1]}")
            idx += 2
            continue
        lines.append(curr)
        idx += 1
    return lines


def _extract_marks(text: str, default_marks: int) -> tuple[str, int]:
    """Strip trailing marks notation like [5], (7), or [2+3] and return (clean_text, marks)."""
    match = _TRAILING_MARKS_RE.search(text)
    if not match:
        return text.strip(), default_marks

    expr = match.group(1) or match.group(2)
    sep = "+" if "+" in expr else "*"
    parts = [int(p.strip()) for p in expr.split(sep) if p.strip().isdigit()]
    if sep == "+" and parts:
        marks = sum(parts)
    elif len(parts) >= 2:
        marks = parts[0] * parts[1]
    else:
        marks = parts[0] if parts else default_marks

    if marks <= 0 or marks > 100:
        return text.strip(), default_marks

    cleaned = text[: match.start()].strip()
    return cleaned, marks


_MAKAUT_FOOTER_NOISE_RE = re.compile(
    r"^(?:[*\-\s]*\d{3,5}/\d+(?:\([A-Za-z]\))?(?:\s+\d+)?(?:\s*\[?\s*Turn\s*over\s*\]?)?|"
    r"\*{2,}.*(?:END|FAD)\s+OF\s+PAPER.*|"
    r"\d{1,2})$",
    re.IGNORECASE,
)


def _strip_unparsed_noise(raw_text: str) -> str:
    """Remove university headers, running page codes, and end-of-paper banners."""
    kept: list[str] = []
    for raw_ln in raw_text.splitlines():
        line = re.sub(r"\s+", " ", raw_ln).strip()
        if not line:
            continue
        if _HEADER_IGNORE_RE.match(line) or _MAKAUT_FOOTER_NOISE_RE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def _text_appears_at_page_top(fragment: str, page_raw_text: str, next_q_text: str | None) -> bool:
    """Return True if fragment appears before the next parsed question in raw page text."""
    first_line = next((ln.strip() for ln in fragment.splitlines() if ln.strip()), "")
    if not first_line:
        return False
    norm_raw = page_raw_text.lower()
    frag_idx = norm_raw.find(first_line[:35].lower())
    if frag_idx == -1:
        return True  # Top continuation omitted from raw_text or lightly normalized
    if not next_q_text:
        return True
    next_first = next((ln.strip() for ln in next_q_text.splitlines() if ln.strip()), "")
    if not next_first:
        return True
    next_idx = norm_raw.find(next_first[:35].lower())
    return next_idx == -1 or frag_idx < next_idx


def _vision_structure_to_parsed_questions(
    structured: dict,
    page_number: int,
    ocr_confidence: float | None,
    default_marks: int = 5,
    default_group: str | None = None,
) -> list[ParsedQuestion]:
    """Normalize Vision AI structured JSON into common ParsedQuestion entries."""
    parsed_struct = VisionPageStructure.model_validate(structured)
    items: list[ParsedQuestion] = []
    running_group = default_group
    for block in parsed_struct.questions:
        raw_qnum = block.question_number.strip()
        q_digits = re.sub(r"^[Qq]", "", raw_qnum).strip()
        block_main_num = int(q_digits) if q_digits.isdigit() else None
        sub_marks_sum = (
            sum(sub.marks for sub in block.sub_questions if sub.marks is not None)
            if block.sub_questions
            else 0
        )
        effective_block_marks = sub_marks_sum or (block.marks or 0)

        group_val = block.group.strip().upper() if block.group else running_group
        if (
            not block.group
            and group_val == "B"
            and block_main_num is not None
            and block_main_num >= 7
            and effective_block_marks >= 10
        ):
            group_val = "C"

        if group_val:
            running_group = group_val
        group_default_marks = _GROUP_DEFAULT_MARKS.get(group_val or "", default_marks)

        if group_val == "A" and q_digits.lower() in _ROMAN_TO_INT and not block.sub_questions:
            qnum_base = f"Q1 ({q_digits.lower()})"
        else:
            qnum_base = raw_qnum
            if not qnum_base.upper().startswith("Q") and qnum_base.upper() != "UNPARSED":
                qnum_base = f"Q{qnum_base}"

        if block.sub_questions:
            for sub in block.sub_questions:
                marker = sub.marker.strip().strip("()")
                marks_val = (
                    sub.marks
                    if sub.marks is not None
                    else (block.marks or group_default_marks)
                )
                items.append(
                    ParsedQuestion(
                        page_number=block.source_page or page_number,
                        question_number=f"{qnum_base} ({marker})",
                        marks=marks_val,
                        question_text=sub.question_text.strip(),
                        ocr_confidence=ocr_confidence,
                        exam_group=group_val,
                        extraction_method="vision_ai",
                    )
                )
        elif block.question_text:
            items.append(
                ParsedQuestion(
                    page_number=block.source_page or page_number,
                    question_number=qnum_base,
                    marks=block.marks or group_default_marks,
                    question_text=block.question_text.strip(),
                    ocr_confidence=ocr_confidence,
                    exam_group=group_val,
                    extraction_method="vision_ai",
                )
            )

    if parsed_struct.unparsed_text and parsed_struct.unparsed_text.strip():
        cleaned_unparsed = _strip_unparsed_noise(parsed_struct.unparsed_text)
        if cleaned_unparsed:
            items.append(
                ParsedQuestion(
                    page_number=page_number,
                    question_number="UNPARSED",
                    marks=_GROUP_DEFAULT_MARKS.get(running_group or "", default_marks),
                    question_text=cleaned_unparsed,
                    ocr_confidence=ocr_confidence,
                    exam_group=running_group,
                    extraction_method="vision_ai",
                )
            )
    return items


def parse_questions_from_pages(pages: list[ExtractedPageText]) -> list[ParsedQuestion]:
    """Identify and normalize MAKAUT questions across extracted PDF pages, then validate."""
    results: list[ParsedQuestion] = []

    current_group: str | None = None
    current_group_marks = 5
    current_parent_num: str | None = None
    last_main_num = 0
    group_a_roman_idx = 0

    active_page: int | None = None
    active_qnum: str | None = None
    active_group: str | None = None
    active_method: str | None = None
    active_lines: list[str] = []
    active_conf: float | None = None
    active_default_marks = 5

    unparsed_page: int | None = None
    unparsed_lines: list[str] = []
    unparsed_conf: float | None = None
    unparsed_method: str | None = None

    def flush_unparsed() -> None:
        nonlocal unparsed_page, unparsed_lines, unparsed_conf, unparsed_method
        if not unparsed_lines or unparsed_page is None:
            unparsed_page = None
            unparsed_lines = []
            unparsed_conf = None
            unparsed_method = None
            return
        joined = re.sub(r"\s+", " ", " ".join(unparsed_lines)).strip()
        is_substantive = current_group is not None or "?" in joined or len(joined) >= 55
        # Skip MAKAUT header banner lines like CS/B.TECH(...)
        if is_substantive and not re.match(r"^[A-Z0-9]{1,6}/B\.?TECH", joined, re.IGNORECASE):
            results.append(
                ParsedQuestion(
                    page_number=unparsed_page,
                    question_number="UNPARSED",
                    marks=current_group_marks,
                    question_text=joined,
                    ocr_confidence=unparsed_conf,
                    exam_group=current_group,
                    extraction_method=unparsed_method,
                )
            )
        unparsed_page = None
        unparsed_lines = []
        unparsed_conf = None
        unparsed_method = None

    def start_question(
        page_num: int, qnum: str, text: str, conf: float | None, method: str | None
    ) -> None:
        nonlocal active_page, active_qnum, active_group, active_method
        nonlocal active_lines, active_conf, active_default_marks
        flush_unparsed()
        flush_active()
        active_page = page_num
        active_qnum = qnum
        active_group = current_group
        active_method = method
        active_lines = [text]
        active_conf = conf
        active_default_marks = current_group_marks

    def flush_active() -> None:
        nonlocal active_page, active_qnum, active_group, active_method, active_lines, active_conf
        if active_qnum is None or active_page is None or not active_lines:
            active_page = None
            active_qnum = None
            active_group = None
            active_method = None
            active_lines = []
            active_conf = None
            return

        extracted_line_marks: int | None = None
        cleaned_lines: list[str] = []
        for raw_ln in active_lines:
            cleaned_ln, line_marks = _extract_marks(raw_ln, -1)
            if line_marks > 0 and extracted_line_marks is None:
                extracted_line_marks = line_marks
            if cleaned_ln:
                cleaned_lines.append(cleaned_ln)

        joined = re.sub(r"\s+", " ", " ".join(cleaned_lines)).strip()
        # Strip trailing footer noise if a footer URL glued onto the final line
        joined = re.sub(r"\s*(?:https?|h[it][tp]{1,2}o?s?)://\S+.*$", "", joined, flags=re.IGNORECASE).strip()
        marks = extracted_line_marks if extracted_line_marks is not None else active_default_marks
        clean_text, trailing_marks = _extract_marks(joined, marks)
        marks = trailing_marks if extracted_line_marks is None else marks
        if clean_text:
            results.append(
                ParsedQuestion(
                    page_number=active_page,
                    question_number=active_qnum,
                    marks=marks,
                    question_text=clean_text,
                    ocr_confidence=active_conf,
                    exam_group=active_group,
                    extraction_method=active_method,
                )
            )
        active_page = None
        active_qnum = None
        active_group = None
        active_method = None
        active_lines = []
        active_conf = None

    def next_group_a_sub(raw_sub: str | None = None) -> str:
        nonlocal group_a_roman_idx
        if raw_sub:
            token = raw_sub.lower()
            if token in _ROMAN_TO_INT and _ROMAN_TO_INT[token] >= group_a_roman_idx + 1:
                group_a_roman_idx = _ROMAN_TO_INT[token]
                return token
        group_a_roman_idx += 1
        return _INT_TO_ROMAN.get(group_a_roman_idx, str(group_a_roman_idx))

    def valid_main_num(num_str: str, allow_bare: bool = False) -> bool:
        num = int(num_str)
        if num < 1 or num > 25:
            return False
        if current_group == "A" and (num != 1 or active_qnum is not None):
            return False
        if last_main_num > 0:
            if num < last_main_num:
                return False
            if allow_bare and num != last_main_num + 1:
                return False
        return True

    for page in pages:
        if page.structured_data:
            flush_unparsed()
            flush_active()
            v_items = _vision_structure_to_parsed_questions(
                page.structured_data,
                page_number=page.page_number,
                ocr_confidence=page.ocr_confidence,
                default_marks=current_group_marks,
                default_group=current_group,
            )
            if v_items and results and results[-1].page_number == page.page_number - 1 and results[-1].question_number != "UNPARSED":
                prev_q = results[-1]
                # Merge duplicate question split across page break (e.g. code + MCQ options on next page)
                if v_items[0].question_number == prev_q.question_number and v_items[0].question_number != "UNPARSED":
                    merged_text = f"{prev_q.question_text}\n{v_items[0].question_text}".strip()
                    results[-1] = replace(prev_q, question_text=merged_text)
                    v_items = v_items[1:]
                # Reattach top-of-page unparsed continuation onto previous page's final question
                elif v_items[-1].question_number == "UNPARSED":
                    unparsed_item = v_items[-1]
                    first_non_unparsed = next(
                        (it.question_text for it in v_items if it.question_number != "UNPARSED"),
                        None,
                    )
                    if _text_appears_at_page_top(unparsed_item.question_text, page.raw_text, first_non_unparsed):
                        u_text = unparsed_item.question_text.strip()
                        m_cont_sub = re.match(r"^\s*[\(\[]\s*([a-d]|[ivxlcdm]+)\s*[\)\]]\s+(.+)$", u_text, re.IGNORECASE | re.DOTALL)
                        m_prev_parent = re.match(r"^Q(\d+)\b", prev_q.question_number)
                        if m_cont_sub and m_prev_parent:
                            sub_tok = m_cont_sub.group(1).lower()
                            sub_body, sub_marks = _extract_marks(m_cont_sub.group(2).strip(), prev_q.marks)
                            promoted = ParsedQuestion(
                                page_number=page.page_number,
                                question_number=f"Q{m_prev_parent.group(1)} ({sub_tok})",
                                marks=sub_marks,
                                question_text=sub_body,
                                ocr_confidence=unparsed_item.ocr_confidence,
                                exam_group=prev_q.exam_group,
                                extraction_method=unparsed_item.extraction_method,
                            )
                            v_items = [promoted, *v_items[:-1]]
                        elif re.match(r"^(?:[ivx]{1,4}[.)]\s|[a-z]|methods\.|class\s|return\s|\d+[.)]\s)", u_text, re.IGNORECASE):
                            clean_u = re.sub(r"\n\s*\d+\s*(?:\+\s*\(?\s*\d+(?:\s*\+\s*\d+)*\s*\)?)+\s*$", "", u_text).strip()
                            results[-1] = replace(prev_q, question_text=f"{prev_q.question_text}\n{clean_u}".strip())
                            v_items = v_items[:-1]

            results.extend(v_items)
            if v_items:
                last_grouped = next((it for it in reversed(v_items) if it.exam_group), None)
                if last_grouped and last_grouped.exam_group:
                    current_group = last_grouped.exam_group
                    current_group_marks = _GROUP_DEFAULT_MARKS.get(current_group, current_group_marks)
            continue

        lines = clean_extracted_text(page.raw_text)
        for line in lines:
            if _HEADER_IGNORE_RE.match(line):
                continue

            group_match = _GROUP_RE.match(line)
            if group_match:
                flush_unparsed()
                flush_active()
                current_group = group_match.group(1).upper()
                current_group_marks = _GROUP_DEFAULT_MARKS.get(current_group, 5)
                if current_group == "A":
                    current_parent_num = "1"
                    last_main_num = max(last_main_num, 1)
                    group_a_roman_idx = 0
                else:
                    current_parent_num = None
                continue

            instr_match = _INSTRUCTION_RE.match(line)
            if instr_match:
                flush_unparsed()
                flush_active()
                if instr_match.group(1):
                    instr_num = int(instr_match.group(1))
                    if 1 <= instr_num <= 25:
                        current_parent_num = str(instr_num)
                        last_main_num = max(last_main_num, instr_num)
                m_instr = re.search(r"[\[\(](\d+)\s*[×x*]\s*\d+", line)
                if m_instr:
                    parsed_mark = int(m_instr.group(1))
                    if 1 <= parsed_mark <= 30:
                        current_group_marks = parsed_mark
                continue

            m_num_sub = _NUM_SUB_RE.match(line) or _NUM_SUB_RIGHT_BRACKET_RE.match(line)
            if m_num_sub and valid_main_num(m_num_sub.group(1)):
                parent, sub, rest = m_num_sub.group(1), m_num_sub.group(2), m_num_sub.group(3)
                current_parent_num = parent
                last_main_num = max(last_main_num, int(parent))
                if current_group == "A" and parent == "1":
                    sub = next_group_a_sub(sub)
                else:
                    sub = sub.lower()
                start_question(
                    page.page_number,
                    f"Q{parent} ({sub})",
                    rest,
                    page.ocr_confidence,
                    page.extraction_method,
                )
                continue

            m_num_garbled = _NUM_GARBLED_SUB_RE.match(line)
            if m_num_garbled and valid_main_num(m_num_garbled.group(1)):
                parent, rest = m_num_garbled.group(1), m_num_garbled.group(2)
                current_parent_num = parent
                last_main_num = max(last_main_num, int(parent))
                sub = "i" if (current_group == "A" and parent == "1") else "a"
                if current_group == "A" and parent == "1":
                    sub = next_group_a_sub(None)
                start_question(
                    page.page_number,
                    f"Q{parent} ({sub})",
                    rest,
                    page.ocr_confidence,
                    page.extraction_method,
                )
                continue

            m_sub = _SUB_ONLY_RE.match(line)
            if m_sub:
                raw_sub, rest = m_sub.group(1), m_sub.group(2)
                if current_group == "A":
                    sub = next_group_a_sub(raw_sub)
                else:
                    sub = raw_sub.lower()
                qlabel = (
                    f"Q{current_parent_num} ({sub})"
                    if current_parent_num
                    else f"Q ({sub})"
                )
                start_question(
                    page.page_number,
                    qlabel,
                    rest,
                    page.ocr_confidence,
                    page.extraction_method,
                )
                continue

            if current_group == "A":
                m_seq_roman = re.match(r"^\s*([ivx]{1,4})\)\s+(.+)$", line, re.IGNORECASE)
                if (
                    m_seq_roman
                    and _ROMAN_TO_INT.get(m_seq_roman.group(1).lower()) == group_a_roman_idx + 1
                ):
                    sub = next_group_a_sub(m_seq_roman.group(1))
                    qlabel = (
                        f"Q{current_parent_num} ({sub})"
                        if current_parent_num
                        else f"Q ({sub})"
                    )
                    start_question(
                        page.page_number,
                        qlabel,
                        m_seq_roman.group(2),
                        page.ocr_confidence,
                        page.extraction_method,
                    )
                    continue

                m_ga = _GROUP_A_GARBLED_PAREN_RE.match(line)
                if m_ga and not re.match(r"^(?:[a-d]|[ivx]+)[\)\}\]]\s+", line, re.IGNORECASE):
                    rest = m_ga.group(1)
                    sub = next_group_a_sub(None)
                    qlabel = (
                        f"Q{current_parent_num} ({sub})"
                        if current_parent_num
                        else f"Q ({sub})"
                    )
                    start_question(
                        page.page_number,
                        qlabel,
                        rest,
                        page.ocr_confidence,
                        page.extraction_method,
                    )
                    continue

            if current_group != "A" and current_parent_num is not None:
                m_rp_sub = re.match(r"^\s*([a-d])\)\s+(.+)$", line, re.IGNORECASE)
                if m_rp_sub and not re.search(r"write\s+short\s+notes", active_lines[0] if active_lines else "", re.IGNORECASE):
                    sub = m_rp_sub.group(1).lower()
                    start_question(
                        page.page_number,
                        f"Q{current_parent_num} ({sub})",
                        m_rp_sub.group(2),
                        page.ocr_confidence,
                        page.extraction_method,
                    )
                    continue

            m_num = _NUM_ONLY_RE.match(line)
            if m_num and valid_main_num(m_num.group(1)):
                num, rest = m_num.group(1), m_num.group(2)
                current_parent_num = num
                last_main_num = max(last_main_num, int(num))
                start_question(
                    page.page_number,
                    f"Q{num}",
                    rest,
                    page.ocr_confidence,
                    page.extraction_method,
                )
                continue

            m_bare = _NUM_BARE_RE.match(line)
            if m_bare and valid_main_num(m_bare.group(1), allow_bare=True):
                num, rest = m_bare.group(1), m_bare.group(2)
                current_parent_num = num
                last_main_num = max(last_main_num, int(num))
                start_question(
                    page.page_number,
                    f"Q{num}",
                    rest,
                    page.ocr_confidence,
                    page.extraction_method,
                )
                continue

            # Ignore subject line header like "PCC-CS701 / Machine Learning"
            if re.match(r"^[A-Z]{2,5}-[A-Z0-9]+\s*/\s*.+$", line):
                continue

            # Continuation line for the active question, or preserve as unparsed text
            if active_qnum is not None:
                active_lines.append(line)
            else:
                if unparsed_page is None:
                    unparsed_page = page.page_number
                    unparsed_conf = page.ocr_confidence
                    unparsed_method = page.extraction_method
                unparsed_lines.append(line)

    flush_unparsed()
    flush_active()

    warnings_by_idx = validate_extracted_questions(results)
    return [
        replace(q, validation_warnings=tuple(warnings_by_idx[i]))
        for i, q in enumerate(results)
    ]
