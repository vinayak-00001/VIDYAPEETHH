import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.question_parser import ParsedQuestion

_QNUM_PARTS_RE = re.compile(
    r"^(?:Q\s*)?(\d+)(?:\s*\(\s*([a-z]+|[ivxlcdm]+)\s*\))?$",
    re.IGNORECASE,
)

_ROMAN_ORDER = [
    "i", "ii", "iii", "iv", "v", "vi", "vii", "viii",
    "ix", "x", "xi", "xii", "xiii", "xiv", "xv",
]

_INLINE_SUB_MARKER_RE = re.compile(
    r"(?:^|\s)[\(\[\{]([b-f]|ii|iii|iv|v)[\)\]\}]\s+[A-Z]",
)


def _parse_qnum_components(qnum: str) -> tuple[int | None, str | None]:
    match = _QNUM_PARTS_RE.match(qnum.strip())
    if not match:
        return None, None
    return int(match.group(1)), (match.group(2).lower() if match.group(2) else None)


def _check_sub_gap(prev_sub: str, curr_sub: str) -> str | None:
    """Return missing sub-question marker if prev_sub -> curr_sub skips exactly one letter/numeral."""
    if prev_sub in _ROMAN_ORDER and curr_sub in _ROMAN_ORDER:
        prev_idx = _ROMAN_ORDER.index(prev_sub)
        curr_idx = _ROMAN_ORDER.index(curr_sub)
        if curr_idx - prev_idx == 2:
            return _ROMAN_ORDER[prev_idx + 1]
        return None

    if len(prev_sub) == 1 and len(curr_sub) == 1 and prev_sub.isalpha() and curr_sub.isalpha():
        if ord(curr_sub) - ord(prev_sub) == 2:
            return chr(ord(prev_sub) + 1)
    return None


def validate_extracted_questions(questions: list["ParsedQuestion"]) -> list[list[str]]:
    """Run deterministic Phase 4 structural & quality checks on extracted paper questions."""
    warnings_by_idx: list[list[str]] = [[] for _ in questions]

    seen_qnums: dict[str, int] = {}
    prev_main_num: int | None = None
    prev_sub_by_parent: dict[int, tuple[int, str]] = {}

    for idx, q in enumerate(questions):
        w = warnings_by_idx[idx]
        qnum_clean = q.question_number.strip()

        if qnum_clean.upper() == "UNPARSED":
            w.append("Unparsed text block preserved from source PDF; split or assign question number.")
            continue

        norm_key = re.sub(r"\s+", " ", qnum_clean.upper())
        if norm_key in seen_qnums:
            w.append(f"Duplicate question marker '{qnum_clean}' detected; check original PDF.")
            first_idx = seen_qnums[norm_key]
            dup_msg = f"Duplicate question marker '{qnum_clean}' appears again later."
            if dup_msg not in warnings_by_idx[first_idx]:
                warnings_by_idx[first_idx].append(dup_msg)
        else:
            seen_qnums[norm_key] = idx

        main_num, sub_marker = _parse_qnum_components(qnum_clean)
        if main_num is not None:
            if prev_main_num is not None and main_num > prev_main_num + 1:
                missing_nums = ", ".join(
                    f"Q{n}" for n in range(prev_main_num + 1, min(main_num, prev_main_num + 5))
                )
                w.append(f"Possible missing question(s) before {qnum_clean}: {missing_nums}.")
            prev_main_num = main_num

            if sub_marker is not None:
                if main_num in prev_sub_by_parent:
                    prev_idx, prev_sub = prev_sub_by_parent[main_num]
                    skipped = _check_sub_gap(prev_sub, sub_marker)
                    if skipped:
                        warnings_by_idx[prev_idx].append(
                            f"Possible missing sub-question ({skipped}) after Q{main_num} ({prev_sub})."
                        )
                prev_sub_by_parent[main_num] = (idx, sub_marker)

        # Marks sanity checks
        if q.marks <= 0:
            w.append("Invalid marks (<= 0); set marks manually.")
        elif q.exam_group == "A" and q.marks > 2:
            w.append(f"Unusual Group A marks ({q.marks}); expected 1-2 marks.")
        elif q.exam_group == "B" and q.marks > 10:
            w.append(f"Unusual Group B marks ({q.marks}); check against PDF.")
        elif q.exam_group == "C" and q.marks > 15:
            w.append(f"Unusual Group C marks ({q.marks}); check against PDF.")

        # Merged question heuristics
        if _INLINE_SUB_MARKER_RE.search(q.question_text):
            w.append("Text may contain merged sub-questions; inspect against source PDF.")
        elif len(q.question_text) > 750 and re.search(r"\[\s*\d+(?:\s*\+\s*\d+)?\s*\]", q.question_text):
            w.append("Long block with embedded marks notation; verify questions are not merged.")

        if q.ocr_confidence is not None and q.ocr_confidence < 0.72:
            w.append(f"Low OCR confidence ({q.ocr_confidence:.2f}); verify wording against source PDF.")

    return warnings_by_idx
