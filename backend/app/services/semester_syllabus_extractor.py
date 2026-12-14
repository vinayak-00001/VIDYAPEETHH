from dataclasses import dataclass, field
import re

from app.services.pdf_extractor import ExtractedPageText

# Broad MAKAUT paper code pattern (handles PCC-CS502, PCC- CS502, PCCAIML 501, PECAIML501A, HSMC-501)
_MAKAUT_CODE_CORE = (
    r"(?:PCC|PEC|OEC|HSMC|HM|BS|ES|ESC|MC|PW|PROJ|CS|AI|IT|EC|EE|ME|CE|BT|CH)"
    r"[-\s]{0,2}(?:[A-Z]{1,6}[-\s]{0,2})?\d{3,4}[A-Z]?"
)

_EXPLICIT_CODE_RE = re.compile(
    rf"^(?:(?:Course|Paper|Subject)\s*)?Code\s*[:\-–]\s*({_MAKAUT_CODE_CORE}|[A-Z0-9-]{{4,20}})(?:\s+(?:Semester|Sem|Credits?)\s*[:\-–].*)?$",
    re.IGNORECASE,
)
_EXPLICIT_NAME_RE = re.compile(
    r"^(?:Name\s+of\s+the\s+(?:Subject|Course)|(?:Course|Paper|Subject)\s*(?:Name|Title)|Subject)\s*[:\-–]\s*(.+)$",
    re.IGNORECASE,
)
_INLINE_CODE_SEP_RE = re.compile(
    rf"^({_MAKAUT_CODE_CORE})\s*[:\-–|]\s*([A-Za-z][A-Za-z0-9 &(),/'-]{{2,120}})$",
    re.IGNORECASE,
)
_INLINE_HYPHEN_CODE_SPACE_RE = re.compile(
    r"^([A-Z]{2,6}-[A-Z]{0,5}\d{3,4}[A-Z]?)\s+([A-Za-z][A-Za-z0-9 &(),/'-]{3,110})$",
)
_INLINE_NAME_CODE_RE = re.compile(
    rf"^(.+?)\s*(?:Course\s+|Paper\s+|Subject\s+)?Code\s*[:\-–]\s*({_MAKAUT_CODE_CORE})(?:\s+(?:Contacts?|Semester|Sem|Credits?)\s*[:\-–].*)?$",
    re.IGNORECASE,
)
_BARE_MAKAUT_CODE_RE = re.compile(rf"^({_MAKAUT_CODE_CORE})$", re.IGNORECASE)
_LTPC_ROW_RE = re.compile(
    rf"^({_MAKAUT_CODE_CORE})\s+([A-Za-z][A-Za-z0-9 &(),/'-]{{2,120}}?)(?:\s+\d+\s+\d+\s+\d+(?:\s+\d+(?:\.\d+)?)?)?$",
    re.IGNORECASE,
)

_MODULE_HEADER_RE = re.compile(
    r"^(?:Module|Unit)\s*[-\u2013\u2014:]?\s*(\d+|[IVX]+)\s*[:\-–—.]?\s*(.*)$",
    re.IGNORECASE,
)
_TABLE_UNIT_HEADER_RE = re.compile(
    r"^(?:(?:Chapter|Unit)\s+(?:Name\s+of\s+the\s+Topic|Content)|Unit\s*\|\s*Content)",
    re.IGNORECASE,
)
_LAB_SECTION_RE = re.compile(
    r"^(?:Laboratory\s+Experiments|Lab\s+Experiments)\s*:?$",
    re.IGNORECASE,
)
_UNIT_ROW_START_RE = re.compile(r"^0?(\d{1,2})\.?\s+(.+)$")
_UNIT_NUM_ONLY_RE = re.compile(r"^0?(\d{1,2})\.?$")

_STOP_SECTION_RE = re.compile(
    r"^("
    r"Text\s*[Bb]ooks?(?:\(s\))?\s*(?:and\s+Reference\s*[Bb]ooks?)?\s*:?$|"
    r"List\s+of\s+Books\s*:?$|"
    r"Reference\s+Books\s*:?$|"
    r"Sub\s*Total\s*:|"
    r"Total\s+Lecture\s+hours\s*:|"
    r"End\s+Semester\s+Examination\s+Scheme|"
    r"Examination\s+Scheme\s+for\s+end\s+semester|"
    r"Any\s+experiment\s+specially\s+designed"
    r")",
    re.IGNORECASE,
)

_METADATA_SKIP_RE = re.compile(
    r"^("
    r"Name\s+of\s+the\s+Course\s*:|"
    r"(?:Duration|Teaching\s+Scheme|Examination\s+Scheme|Maximum\s+Marks|Credit(?:\s+Points)?)\s*[:\-]?|"
    r"(?:Theory|Tutorial|Practical|Attendance|Mid\s+Semester|End\s+Semester|Continuous\s+Assessment|Assignment\s+and\s+Quiz|External\s+Asses?sement|Distribution\s+of\s+marks)\s*[:\-]?|"
    r"Contacts?\s*:\s*\d+[LPT]|"
    r"Semester\s*[:\-–]\s*[IVX0-9]+|"
    r"Pre-?requisite\s*:|"
    r"Subject\s+Code\s+Subject\s+Name"
    r")",
    re.IGNORECASE,
)

_ROMAN_MAP = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5,
    "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10,
}

_SYLLABUS_NOISE_RE = re.compile(
    r"^("
    r"Page\s+\d+(?:\s+of\s+\d+)?$|"
    r"SEMESTER\s*[-–:]?\s*[IVX0-9]+$|"
    r"Name\s+of\s+the\s+Course\s*:|"
    r"Maulana\s+Abul\s+Kalam\s+Azad\s+University|"
    r"\(Formerly\s+West\s+Bengal\s+University|"
    r"Syllabus\s+for\s+B\.?\s*Tech|"
    r"\(Applicable\s+from\s+the\s+academic\s+session|"
    r"MAKAUT\s+Syllabus|"
    r"^\d+\s*/\s*\d+$"
    r")",
    re.IGNORECASE,
)

_LAB_NAME_RE = re.compile(
    r"(?:\b(?:Lab|Laboratory|Practical|Workshop|Sessional)\b\s*$|\bLab\b\s*(?:\(|$))",
    re.IGNORECASE,
)
_LAB_BODY_RE = re.compile(
    r"(?:^Contacts?\s*:\s*\d+\s*P\b|^Laboratory\s+Experiments\b|^Lab\s+Experiments\b|Practical\s*:\s*[1-9]\d*\s*hrs)",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass(frozen=True)
class ParsedSyllabusModule:
    module_number: int
    title: str
    description: str | None = None


@dataclass(frozen=True)
class ExtractedSemesterSubject:
    subject_code: str
    subject_name: str
    modules: list[ParsedSyllabusModule]
    source_pages: list[int]
    raw_text: str
    warnings: list[str] = field(default_factory=list)


def normalize_subject_code(raw_code: str) -> str:
    """Normalize whitespace inside MAKAUT codes (e.g. 'PCC- CS502' -> 'PCC-CS502', 'PCCAIML 501' -> 'PCCAIML501')."""
    cleaned = re.sub(r"\s+", "", raw_code.strip().upper())
    return re.sub(r"-{2,}", "-", cleaned)[:32]


def _extract_unit_title_and_desc(unit_num: int, text: str) -> tuple[str, str]:
    """Split 'Introduction: Concept of OS...' into crisp title and remainder."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    cleaned = re.sub(r"\s+\d{1,2}(?:\s+\d{1,2})?\s*$", "", cleaned).strip()
    colon_idx = cleaned.find(":")
    if 2 <= colon_idx <= 75:
        head = cleaned[:colon_idx].strip()
        tail = cleaned[colon_idx + 1 :].strip()
        return f"Module {unit_num}: {head}"[:255], tail
    if len(cleaned) <= 80:
        return f"Module {unit_num}: {cleaned}"[:255], ""
    first_clause = re.split(r"[.;,\-–]", cleaned, maxsplit=1)[0].strip()
    if 3 <= len(first_clause) <= 75:
        return f"Module {unit_num}: {first_clause}"[:255], cleaned
    return f"Module {unit_num}", cleaned


def _is_table_header_at(lines: list[str], idx: int) -> tuple[bool, int]:
    """Return (matched, advance_count) for single-line or multi-line table column headers."""
    ln = lines[idx]
    if _TABLE_UNIT_HEADER_RE.match(ln):
        return True, 1
    if idx + 1 < len(lines):
        nxt = lines[idx + 1]
        if re.fullmatch(r"Unit", ln, re.IGNORECASE) and re.search(r"\bContent\b", nxt, re.IGNORECASE):
            return True, 2
        if re.fullmatch(r"Chapter", ln, re.IGNORECASE) and re.search(r"\bName\s+of\s+the\s+Topic\b", nxt, re.IGNORECASE):
            return True, 2
    return False, 0


def _parse_numeric_table_units(lines: list[str]) -> list[tuple[int, str, str | None]]:
    """Extract sequential table-formatted syllabus units/chapters (1..N or 01..N)."""
    in_table = False
    has_table_header = any(_is_table_header_at(lines, k)[0] for k in range(len(lines)))
    units: list[tuple[int, str, list[str]]] = []
    expected_next = 1
    current_num: int | None = None
    current_title = ""
    current_desc: list[str] = []

    i = 0
    while i < len(lines):
        ln = lines[i]
        if _STOP_SECTION_RE.match(ln):
            break
        hdr_hit, hdr_step = _is_table_header_at(lines, i)
        if hdr_hit:
            in_table = True
            i += hdr_step
            continue
        if not in_table and has_table_header:
            i += 1
            continue

        matched_num: int | None = None
        matched_rest = ""
        m_only = _UNIT_NUM_ONLY_RE.match(ln)
        if m_only and i + 1 < len(lines) and not _STOP_SECTION_RE.match(lines[i + 1]):
            candidate = int(m_only.group(1))
            if candidate == expected_next:
                matched_num = candidate
                # Skip a redundant isolated number line if PyMuPDF emitted both hours/num tokens
                if _UNIT_NUM_ONLY_RE.match(lines[i + 1]) and i + 2 < len(lines) and not _STOP_SECTION_RE.match(lines[i + 2]):
                    matched_rest = lines[i + 2]
                    i += 2
                else:
                    matched_rest = lines[i + 1]
                    i += 1
        else:
            m_row = _UNIT_ROW_START_RE.match(ln)
            if m_row:
                candidate = int(m_row.group(1))
                # Guard against false split on "10-15 activities" or years/hours
                if candidate == expected_next and not re.match(r"^\d+\s*[-–]", ln):
                    matched_num = candidate
                    matched_rest = m_row.group(2)
                    if _UNIT_NUM_ONLY_RE.match(matched_rest) and i + 1 < len(lines):
                        matched_rest = lines[i + 1]
                        i += 1

        if matched_num is not None:
            if current_num is not None:
                units.append((current_num, current_title, current_desc))
            current_num = matched_num
            expected_next = matched_num + 1
            in_table = True
            title, rest_desc = _extract_unit_title_and_desc(matched_num, matched_rest)
            current_title = title
            current_desc = [rest_desc] if rest_desc else []
        elif current_num is not None:
            # Skip isolated standalone hours/marks numbers like "16", "20", "8", "4"
            if not re.match(r"^\d{1,3}(?:\s+\d{1,3})?$", ln):
                current_desc.append(ln)
        i += 1

    if current_num is not None:
        units.append((current_num, current_title, current_desc))

    if len(units) >= 2:
        return [
            (num, title[:255], " ".join(desc).strip() or None)
            for num, title, desc in units
        ]
    return []


def parse_syllabus_modules_from_text(raw_text: str) -> list[tuple[int, str, str | None]]:
    """Split extracted or pasted syllabus text into flexible (module_number, title, description) tuples."""
    non_empty_lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in raw_text.splitlines()
        if line.strip()
    ]
    if not non_empty_lines:
        return []

    has_module_headers = any(_MODULE_HEADER_RE.match(line) for line in non_empty_lines)
    if not has_module_headers and any("|" in line for line in non_empty_lines):
        pipe_results: list[tuple[int, str, str | None]] = []
        for idx, line in enumerate(non_empty_lines, start=1):
            raw_title, _, raw_desc = line.partition("|")
            title_clean = raw_title.strip() or f"Module {idx}"
            desc_clean = raw_desc.strip()
            if len(title_clean) > 255:
                desc_clean = f"{title_clean} {desc_clean}".strip()
                title_clean = title_clean[:252].rstrip() + "..."
            pipe_results.append((idx, title_clean, desc_clean or None))
        return pipe_results

    if has_module_headers:
        parsed: list[tuple[int, str, list[str]]] = []
        current_num: int | None = None
        current_title = ""
        current_desc: list[str] = []

        for cleaned in non_empty_lines:
            if _STOP_SECTION_RE.match(cleaned):
                break
            m = _MODULE_HEADER_RE.match(cleaned)
            if m:
                if current_num is not None:
                    parsed.append((current_num, current_title, current_desc))
                num_token = m.group(1).upper()
                current_num = (
                    int(num_token) if num_token.isdigit() else _ROMAN_MAP.get(num_token, len(parsed) + 1)
                )
                rest = m.group(2).strip()
                rest = re.sub(r"\s+\d+\s*(?:hours?|hrs?|L)\s*$", "", rest, flags=re.IGNORECASE).strip()
                if "|" in rest:
                    title_part, _, desc_part = rest.partition("|")
                    rest = title_part.strip()
                    current_desc = [desc_part.strip()] if desc_part.strip() else []
                else:
                    current_desc = []
                full_title = f"Module {current_num}: {rest}" if rest else f"Module {current_num}"
                if len(full_title) > 255:
                    current_desc.insert(0, full_title)
                    current_title = full_title[:252].rstrip() + "..."
                else:
                    current_title = full_title
            elif current_num is not None:
                if not re.match(r"^(?:hours?|hrs?|\d{1,3})$", cleaned, re.IGNORECASE):
                    current_desc.append(cleaned)

        if current_num is not None:
            parsed.append((current_num, current_title, current_desc))

        if parsed:
            return [
                (num, title[:255], " ".join(desc).strip() or None)
                for num, title, desc in parsed
            ]

    table_units = _parse_numeric_table_units(non_empty_lines)
    if table_units:
        return table_units

    filtered_body: list[str] = []
    for ln in non_empty_lines:
        if _STOP_SECTION_RE.match(ln):
            break
        if not _METADATA_SKIP_RE.match(ln):
            filtered_body.append(ln)
    summary = " ".join(filtered_body or non_empty_lines).strip()
    return [(1, "Module 1: Syllabus Overview", summary or None)]


def _is_plausible_subject_name(candidate: str) -> bool:
    clean = candidate.strip()
    if len(clean) < 3 or clean.endswith(";") or clean.endswith("?"):
        return False
    if _MODULE_HEADER_RE.match(clean):
        return False
    return True


def _clean_subject_name(raw_name: str) -> str:
    cleaned = re.sub(r"\s+Semester\s*[:\-–].*$", "", raw_name, flags=re.IGNORECASE)
    return cleaned.strip(" -:|")


def _is_lab_subject(name: str, raw_text: str) -> bool:
    """Return True if a detected subject is a lab/practical course rather than a theory exam subject."""
    if _LAB_NAME_RE.search(name):
        return True
    if _LAB_BODY_RE.search(raw_text) and not re.search(
        r"End\s+Semester\s+Exam(?:ination)?\s*[:\-]?\s*\d{2,3}", raw_text, re.IGNORECASE
    ):
        return True
    return False


def _validate_extracted_subject(
    code: str,
    name: str,
    modules: list[ParsedSyllabusModule],
    raw_text: str,
    seen_codes: set[str],
) -> list[str]:
    warnings: list[str] = []
    if code.startswith("UNASSIGNED"):
        warnings.append("Subject code was not detected automatically; enter official code before saving.")
    elif code in seen_codes:
        warnings.append(f"Duplicate subject code '{code}' detected in this syllabus document.")

    if not name or name.lower() in ("untitled subject", "detected syllabus section"):
        warnings.append("Subject name could not be identified clearly; verify before saving.")

    if len(modules) == 1 and "Syllabus Overview" in modules[0].title:
        warnings.append("Modules/units could not be auto-split; review and add units manually if needed.")
    elif modules and all(not (m.description or "").strip() for m in modules):
        if all(len(m.title) < 12 for m in modules):
            warnings.append("Module topics/descriptions appear empty; check source pages.")

    if len(raw_text.strip()) < 30:
        warnings.append("Very little syllabus content was extracted under this subject.")

    return warnings


def parse_multi_subject_syllabus_pages(
    pages: list[ExtractedPageText],
    default_subject_code: str | None = None,
    default_subject_name: str | None = None,
    exclude_labs: bool = True,
) -> list[ExtractedSemesterSubject]:
    """Segment a whole-semester (or single-subject) syllabus document into isolated subjects."""
    buckets: list[dict] = []
    current_bucket: dict | None = None

    def add_or_merge_subject(code: str, name: str, page_num: int) -> dict:
        nonlocal current_bucket
        norm_code = normalize_subject_code(code)
        clean_name = _clean_subject_name(name) or "Untitled Subject"
        if (
            current_bucket is not None
            and current_bucket["code"] == norm_code
            and not current_bucket["has_units"]
        ):
            if current_bucket["name"] in ("Untitled Subject", "Detected Syllabus Section") and clean_name:
                current_bucket["name"] = clean_name
            current_bucket["pages"].add(page_num)
            return current_bucket

        bucket = {
            "code": norm_code,
            "name": clean_name,
            "pages": {page_num},
            "lines": [],
            "has_units": False,
        }
        buckets.append(bucket)
        current_bucket = bucket
        return bucket

    line_entries: list[tuple[int, str]] = []
    for page in pages:
        for raw_line in page.raw_text.splitlines():
            cleaned = re.sub(r"\s+", " ", raw_line).strip()
            if cleaned and not _SYLLABUS_NOISE_RE.match(cleaned):
                line_entries.append((page.page_number, cleaned))

    idx = 0
    unassigned_counter = 0
    while idx < len(line_entries):
        page_num, line = line_entries[idx]

        # Pattern 1: "Subject: Probability & Statistics" / "Name of the Subject: Operating Systems" paired with Code
        m_exp_name = _EXPLICIT_NAME_RE.match(line)
        if m_exp_name:
            cand_name = _clean_subject_name(m_exp_name.group(1))
            if idx + 1 < len(line_entries):
                m_next_code = _EXPLICIT_CODE_RE.match(line_entries[idx + 1][1])
                if m_next_code and _is_plausible_subject_name(cand_name):
                    add_or_merge_subject(m_next_code.group(1), cand_name, page_num)
                    idx += 2
                    continue

        # Pattern 1b: "<Title> Code: PCC-CS502 Contacts: 3L" all on a single line
        m_inline_nc = _INLINE_NAME_CODE_RE.match(line)
        if m_inline_nc and not _EXPLICIT_CODE_RE.match(line):
            cand_name = _clean_subject_name(m_inline_nc.group(1))
            if _is_plausible_subject_name(cand_name) and not _METADATA_SKIP_RE.match(cand_name):
                add_or_merge_subject(m_inline_nc.group(2), cand_name, page_num)
                idx += 1
                continue

        # Pattern 2: "<Title>\nCode: PCC-CS502" (e.g. "Operating Systems\nCode: PCC- CS502")
        if idx + 1 < len(line_entries):
            m_next_code = _EXPLICIT_CODE_RE.match(line_entries[idx + 1][1])
            if (
                m_next_code
                and line_entries[idx + 1][1].lower().startswith("code:")
                and _is_plausible_subject_name(line)
                and not _METADATA_SKIP_RE.match(line)
                and not _STOP_SECTION_RE.match(line)
            ):
                add_or_merge_subject(m_next_code.group(1), line, page_num)
                idx += 2
                continue

        # Pattern 3: Explicit "Course Code: XXX"
        m_exp_code = _EXPLICIT_CODE_RE.match(line)
        if m_exp_code:
            code_val = m_exp_code.group(1)
            name_val = ""
            if idx + 1 < len(line_entries):
                m_next_name = _EXPLICIT_NAME_RE.match(line_entries[idx + 1][1])
                if m_next_name:
                    name_val = _clean_subject_name(m_next_name.group(1))
                    idx += 1
            add_or_merge_subject(code_val, name_val or "Untitled Subject", page_num)
            idx += 1
            continue

        # Pattern 4: Table row "PCCAIML 502 Introduction to Machine Learning 3 0 0 3"
        m_ltpc = _LTPC_ROW_RE.match(line)
        if m_ltpc and _is_plausible_subject_name(m_ltpc.group(2)):
            add_or_merge_subject(m_ltpc.group(1), m_ltpc.group(2), page_num)
            idx += 1
            continue

        # Pattern 4b: Multi-line table row where "PCCAIML 502" is followed on next line by "Introduction to Machine Learning"
        m_bare_code = _BARE_MAKAUT_CODE_RE.match(line)
        if m_bare_code and idx + 1 < len(line_entries):
            next_ln = line_entries[idx + 1][1]
            if (
                _is_plausible_subject_name(next_ln)
                and not _METADATA_SKIP_RE.match(next_ln)
                and not _STOP_SECTION_RE.match(next_ln)
                and not _EXPLICIT_CODE_RE.match(next_ln)
                and not re.match(r"^\d+(?:\s+\d+)*$", next_ln)
            ):
                add_or_merge_subject(m_bare_code.group(1), next_ln, page_num)
                idx += 2
                continue

        # Pattern 5: Inline "<CODE>: <Name>" or "<HYPHEN-CODE> <Name>"
        m_sep = _INLINE_CODE_SEP_RE.match(line)
        if m_sep and _is_plausible_subject_name(m_sep.group(2)):
            add_or_merge_subject(m_sep.group(1), m_sep.group(2), page_num)
            idx += 1
            continue

        m_hyph = _INLINE_HYPHEN_CODE_SPACE_RE.match(line)
        if m_hyph and _is_plausible_subject_name(m_hyph.group(2)):
            add_or_merge_subject(m_hyph.group(1), m_hyph.group(2), page_num)
            idx += 1
            continue

        # Regular syllabus body line
        if current_bucket is None:
            if default_subject_code:
                add_or_merge_subject(
                    default_subject_code,
                    default_subject_name or "Untitled Subject",
                    page_num,
                )
            else:
                unassigned_counter += 1
                add_or_merge_subject(
                    f"UNASSIGNED-{unassigned_counter}",
                    default_subject_name or "Detected Syllabus Section",
                    page_num,
                )

        current_bucket["pages"].add(page_num)
        current_bucket["lines"].append(line)
        if (
            _MODULE_HEADER_RE.match(line)
            or _TABLE_UNIT_HEADER_RE.match(line)
            or _LAB_SECTION_RE.match(line)
        ):
            current_bucket["has_units"] = True
        idx += 1

    non_empty_buckets = [b for b in buckets if b["lines"]]
    if not non_empty_buckets and buckets:
        non_empty_buckets = buckets

    has_identified_subject = any(not b["code"].startswith("UNASSIGNED") for b in non_empty_buckets)
    results: list[ExtractedSemesterSubject] = []
    seen_codes: set[str] = set()
    for b in non_empty_buckets:
        raw_text = "\n".join(b["lines"]).strip()
        if exclude_labs and _is_lab_subject(b["name"], raw_text):
            continue

        parsed_tuples = parse_syllabus_modules_from_text(raw_text)
        modules = [
            ParsedSyllabusModule(module_number=num, title=title, description=desc)
            for num, title, desc in parsed_tuples
        ]
        if (
            has_identified_subject
            and b["code"].startswith("UNASSIGNED")
            and len(modules) == 1
            and "Syllabus Overview" in modules[0].title
            and len(raw_text) < 200
        ):
            continue

        warnings = _validate_extracted_subject(
            b["code"], b["name"], modules, raw_text, seen_codes
        )
        seen_codes.add(b["code"])
        results.append(
            ExtractedSemesterSubject(
                subject_code=b["code"],
                subject_name=b["name"][:255],
                modules=modules,
                source_pages=sorted(b["pages"]),
                raw_text=raw_text,
                warnings=warnings,
            )
        )

    return results
