import io

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
import pymupdf


def _build_digital_makaut_pdf_bytes() -> bytes:
    """Create a realistic 2-page digital MAKAUT question paper PDF in memory."""
    doc = pymupdf.open()

    page1 = doc.new_page()
    page1_text = "\n".join(
        [
            "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
            "Paper Code: PCC-CS701",
            "MACHINE LEARNING",
            "Time Allotted: 3 Hours Full Marks: 70",
            "Group — A (Very Short Answer Type Questions)",
            "1. Answer any ten of the following: [1 × 10 = 10]",
            "(i) What is the difference between supervised and unsupervised learning?",
            "(ii) Define overfitting in the context of machine learning models.",
            "Group — B (Short Answer Type Questions)",
            "Answer any three of the following: [5 × 3 = 15]",
            "2. (a) Explain the bias-variance trade-off with a neat diagram. [5]",
            "3. Explain how Information Gain and Entropy are used in ID3. [5]",
        ]
    )
    page1.insert_text((50, 60), page1_text, fontsize=10)

    page2 = doc.new_page()
    page2_text = "\n".join(
        [
            "PCC-CS701 / Machine Learning",
            "Page 2",
            "Group — C (Long Answer Type Questions)",
            "Answer any three of the following: [15 × 3 = 45]",
            "4. (a) Explain Support Vector Machines and the kernel trick. [8]",
            "4. (b) Differentiate between hard margin and soft margin SVM. [7]",
        ]
    )
    page2.insert_text((50, 60), page2_text, fontsize=10)

    return doc.tobytes()


def _build_scanned_image_pdf_bytes() -> bytes:
    """Create a 1-page image-only PDF (no text layer) to exercise OpenCV + Tesseract OCR."""
    img = Image.new("RGB", (1400, 600), color="white")
    draw = ImageDraw.Draw(img)
    lines = [
        "Group - B (Short Answer Type Questions)",
        "2. (a) Explain the bias variance tradeoff in machine learning. [5]",
        "2. (b) Derive the normal equation for linear regression. [10]",
    ]
    y = 80
    for line in lines:
        draw.text((60, y), line, fill="black")
        y += 90

    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")

    doc = pymupdf.open()
    page = doc.new_page(width=700, height=300)
    page.insert_image(page.rect, stream=img_buf.getvalue())
    return doc.tobytes()


def test_digital_pdf_extraction_and_admin_review_workflow(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    pdf_bytes = _build_digital_makaut_pdf_bytes()

    upload = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("PCC-CS701_2023.pdf", pdf_bytes, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "7",
            "subject_code": "PCC-CS701",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2023",
        },
    )
    assert upload.status_code == 201
    paper_id = upload.json()["id"]

    extract = client.post(
        f"/api/admin/papers/{paper_id}/extract",
        headers=admin_headers,
    )
    assert extract.status_code == 200
    data = extract.json()
    assert data["page_count"] == 2
    assert data["ocr_pages"] == 0
    assert data["extraction_status"] == "extracted"
    assert data["extracted_count"] == 6

    questions = data["questions"]
    assert questions[0]["question_number"] == "Q1 (i)"
    assert questions[0]["marks"] == 1
    assert questions[0]["page_number"] == 1
    assert questions[0]["review_status"] == "needs_review"
    assert questions[0]["is_published"] is False

    assert questions[2]["question_number"] == "Q2 (a)"
    assert questions[2]["marks"] == 5

    assert questions[3]["question_number"] == "Q3"
    assert questions[3]["marks"] == 5

    assert questions[4]["question_number"] == "Q4 (a)"
    assert questions[4]["marks"] == 8
    assert questions[4]["page_number"] == 2

    # Publish the paper, then verify only published questions appear publicly
    pub_paper = client.patch(
        f"/api/admin/papers/{paper_id}/publish?is_published=true",
        headers=admin_headers,
    )
    assert pub_paper.status_code == 200

    client.cookies.clear()
    public_before_review = client.get(f"/api/papers/{paper_id}/questions")
    assert public_before_review.status_code == 200
    assert public_before_review.json() == []

    # Admin corrects and verifies one question
    q_id = questions[2]["id"]
    review = client.patch(
        f"/api/admin/questions/{q_id}",
        headers=admin_headers,
        json={
            "question_text": "Explain the bias-variance trade-off with a neat diagram.",
            "marks": 5,
            "review_status": "verified",
            "is_published": True,
        },
    )
    assert review.status_code == 200
    assert review.json()["review_status"] == "verified"
    assert review.json()["is_published"] is True

    client.cookies.clear()
    public_after_review = client.get(f"/api/papers/{paper_id}/questions")
    assert public_after_review.status_code == 200
    assert len(public_after_review.json()) == 1
    assert public_after_review.json()[0]["question_number"] == "Q2 (a)"


def test_scanned_image_pdf_triggers_opencv_and_tesseract_ocr(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    scanned_pdf = _build_scanned_image_pdf_bytes()

    upload = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("scanned_paper.pdf", scanned_pdf, "application/pdf")},
        data={
            "branch_code": "AIML",
            "semester_number": "5",
            "subject_code": "PEC-AI502",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2022",
        },
    )
    assert upload.status_code == 201
    paper_id = upload.json()["id"]

    extract = client.post(
        f"/api/admin/papers/{paper_id}/extract",
        headers=admin_headers,
    )
    assert extract.status_code == 200
    data = extract.json()
    assert data["page_count"] == 1
    assert data["ocr_pages"] == 1
    assert data["extraction_status"] == "extracted"
    assert data["extracted_count"] >= 1
    assert all(q["ocr_confidence"] is not None for q in data["questions"])


def test_parser_handles_scanned_makaut_ocr_noise_and_multiline_marks() -> None:
    from app.services.pdf_extractor import ExtractedPageText
    from app.services.question_parser import parse_questions_from_pages

    noisy_pages = [
        ExtractedPageText(
            page_number=1,
            used_ocr=True,
            ocr_confidence=0.81,
            raw_text="\n".join(
                [
                    "Group-A (Very Short Answer Type Question)",
                    "1. Answer any ten of the following : [1x10=10]",
                    "() Inheritance represents IS-A relationship.",
                    "(*) What happens when a constructor has a return type?",
                    "a} Compilation error",
                    "b) Runtime error",
                    "Group-B (Short Answer Type Question)",
                    "Answer any three of the following : [5x3=15]",
                    ".2. Explain features of OOP? [5]",
                    "https://www.makaut.com",
                ]
            ),
        ),
        ExtractedPageText(
            page_number=2,
            used_ocr=True,
            ocr_confidence=0.82,
            raw_text="\n".join(
                [
                    "3° Compare procedural and object-oriented programming [5]",
                    "languages in brief.",
                    "4. Explain static keyword with example. [5]",
                    "5. Benefits of interfaces in Java? [5]",
                    "6 Why multiple inheritance uses interfaces? [5]",
                    "Group-C (Long Answer Type Question)",
                    "Answer any three of the following : [15x3=45]",
                    "7.8) What is parametric constructor? [5]",
                    "(b) Illustrate this keyword. [5]",
                    "*{c) Explain constructor overloading. [5]",
                    "~9. (a) Write an abstract class Shape with calculate_area [6]",
                    "method overridden by Circle and Triangle.",
                    "https://www.makaut.com",
                ]
            ),
        ),
    ]

    parsed = parse_questions_from_pages(noisy_pages)
    numbers = [q.question_number for q in parsed]
    assert numbers == [
        "Q1 (i)",
        "Q1 (ii)",
        "Q2",
        "Q3",
        "Q4",
        "Q5",
        "Q6",
        "Q7 (a)",
        "Q7 (b)",
        "Q7 (c)",
        "Q9 (a)",
    ]
    assert parsed[1].marks == 1 and "Compilation error" in parsed[1].question_text
    assert parsed[3].marks == 5 and parsed[3].question_text.endswith("languages in brief.")
    assert parsed[-1].marks == 6
    assert "makaut.com" not in parsed[2].question_text
    assert "makaut.com" not in parsed[-1].question_text
    assert any("missing question" in w.lower() for w in parsed[-1].validation_warnings)


def test_page_cache_mixed_classification_vision_schema_and_raw_traceability(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    from app.services.pdf_extractor import ExtractedPageText
    from app.services.question_parser import parse_questions_from_pages

    # 1. Mixed digital + scanned 2-page PDF upload & extraction with page cache check
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (50, 60),
        "\n".join(
            [
                "Group - B (Short Answer Type Questions)",
                "2. Explain normalization in DBMS. [5]",
            ]
        ),
        fontsize=10,
    )
    img = Image.new("RGB", (1400, 400), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((60, 80), "Group - C (Long Answer Type Questions)", fill="black")
    draw.text((60, 160), "4. (a) Compare B+ Tree and Hashing. [8]", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    p2 = doc.new_page(width=700, height=250)
    p2.insert_image(p2.rect, stream=buf.getvalue())
    mixed_pdf = doc.tobytes()

    up = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("mixed_paper.pdf", mixed_pdf, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "5",
            "subject_code": "PCC-CS501",
            "subject_name": "DBMS",
            "exam_type": "End Sem",
            "exam_year": "2024",
        },
    )
    assert up.status_code == 201
    paper_id = up.json()["id"]

    first_ext = client.post(f"/api/admin/papers/{paper_id}/extract", headers=admin_headers)
    assert first_ext.status_code == 200
    body1 = first_ext.json()
    assert body1["document_classification"] == "mixed"
    assert body1["cached_pages"] == 0
    assert body1["ocr_pages"] == 1
    q0 = body1["questions"][0]
    assert q0["exam_group"] == "B"
    assert q0["extraction_method"] == "pymupdf"
    assert q0["raw_extracted_text"] == q0["question_text"]

    # Admin corrects question text; raw_extracted_text must stay preserved
    edit_resp = client.patch(
        f"/api/admin/questions/{q0['id']}",
        headers=admin_headers,
        json={"question_text": "Explain 1NF, 2NF, 3NF normalization in DBMS."},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["raw_extracted_text"] == q0["question_text"]
    assert edit_resp.json()["question_text"] == "Explain 1NF, 2NF, 3NF normalization in DBMS."

    # Re-extract with force=true hits cached pages; reprocess_pages=[2] selectively re-runs page 2
    second_ext = client.post(
        f"/api/admin/papers/{paper_id}/extract?force=true&reprocess_pages=2",
        headers=admin_headers,
    )
    assert second_ext.status_code == 200
    body2 = second_ext.json()
    assert body2["cached_pages"] == 1

    # 2. Vision structured output + validation warnings + unparsed preservation
    vision_page = ExtractedPageText(
        page_number=1,
        raw_text="",
        used_ocr=True,
        ocr_confidence=None,
        page_classification="scanned",
        extraction_method="vision_ai",
        structured_data={
            "source_page": 1,
            "raw_text": "Q8 (a) ... Q8 (c) ...",
            "questions": [
                {
                    "group": "C",
                    "question_number": "8",
                    "source_page": 1,
                    "sub_questions": [
                        {"marker": "a", "question_text": "What is MVC pattern?", "marks": 5},
                        {"marker": "c", "question_text": "Explain MVC benefits.", "marks": 5},
                    ],
                }
            ],
            "unparsed_text": "Some unclear footer question text that could not be matched.",
        },
    )
    v_parsed = parse_questions_from_pages([vision_page])
    assert [q.question_number for q in v_parsed] == ["Q8 (a)", "Q8 (c)", "UNPARSED"]
    assert v_parsed[0].extraction_method == "vision_ai"
    assert any("missing sub-question (b)" in w.lower() for w in v_parsed[0].validation_warnings)
    assert any("unparsed" in w.lower() for w in v_parsed[2].validation_warnings)


def test_gemini_vision_retry_structured_pyq_and_tesseract_fallback(
    client: TestClient, admin_headers: dict[str, str], monkeypatch
) -> None:
    import json as json_lib
    import httpx
    from app.api import routes_questions
    from app.services.vision_extractor import GeminiVisionProvider, VisionExtractionError

    # 1. Verify GeminiVisionProvider retries 429 and strips JSON markdown fences cleanly
    attempts = {"count": 0}

    class FakeResp:
        def __init__(self, status_code: int, payload: dict, text: str = ""):
            self.status_code = status_code
            self._payload = payload
            self.text = text

        def json(self) -> dict:
            return self._payload

    orig_post = httpx.Client.post

    def fake_post(self, url, *args, **kwargs):
        if "generativelanguage.googleapis.com" not in str(url):
            return orig_post(self, url, *args, **kwargs)
        attempts["count"] += 1
        if attempts["count"] == 1:
            return FakeResp(429, {}, "rate limited")
        structured = {
            "source_page": 1,
            "raw_text": "Group B\n2. (a) Explain bias variance tradeoff. [5]",
            "questions": [
                {
                    "group": "B",
                    "question_number": "2",
                    "sub_questions": [
                        {
                            "marker": "a",
                            "question_text": "Explain bias variance tradeoff.",
                            "marks": 5,
                        }
                    ],
                }
            ],
            "unparsed_text": None,
            "warnings": [],
        }
        return FakeResp(
            200,
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": f"```json\n{json_lib.dumps(structured)}\n```"}
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    provider = GeminiVisionProvider(
        api_key="test-key",
        model_name="gemini-2.5-flash",
        sleep_fn=lambda _: None,
    )
    res = provider.extract_page_structure(b"fake-png-bytes", page_number=1)
    assert attempts["count"] == 2
    assert res.questions[0].question_number == "2"
    assert res.questions[0].sub_questions[0].marker == "a"

    # 2. Verify scanned PDF upload uses GeminiVisionProvider and falls back gracefully on error
    scanned_pdf = _build_scanned_image_pdf_bytes()
    upload = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("vision_scan.pdf", scanned_pdf, "application/pdf")},
        data={
            "branch_code": "AIML",
            "semester_number": "5",
            "subject_code": "PEC-AI502",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2023",
        },
    )
    assert upload.status_code == 201
    paper_id = upload.json()["id"]

    class StubVisionProvider:
        provider_name = "gemini"
        model_name = "gemini-2.5-flash"

        def extract_page_structure(self, image_png_bytes: bytes, page_number: int):
            return provider.extract_page_structure(image_png_bytes, page_number)

    attempts["count"] = 1  # Next call succeeds directly
    monkeypatch.setattr(routes_questions, "get_vision_extractor", lambda: StubVisionProvider())
    vision_ext = client.post(f"/api/admin/papers/{paper_id}/extract", headers=admin_headers)
    assert vision_ext.status_code == 200
    v_body = vision_ext.json()
    assert v_body["extracted_count"] == 1
    assert v_body["questions"][0]["extraction_method"] == "vision_ai"
    assert v_body["questions"][0]["question_number"] == "Q2 (a)"
    assert v_body["questions"][0]["marks"] == 5

    # Now simulate Gemini outage -> automatic fallback to Tesseract OCR on clear_cache=true
    class FailingVisionProvider:
        provider_name = "gemini"
        model_name = "gemini-2.5-flash"

        def extract_page_structure(self, image_png_bytes: bytes, page_number: int):
            raise VisionExtractionError("Quota exceeded")

    monkeypatch.setattr(routes_questions, "get_vision_extractor", lambda: FailingVisionProvider())
    fallback_ext = client.post(
        f"/api/admin/papers/{paper_id}/extract?force=true&clear_cache=true",
        headers=admin_headers,
    )
    assert fallback_ext.status_code == 200
    f_body = fallback_ext.json()
    assert f_body["extracted_count"] >= 1
    assert f_body["questions"][0]["extraction_method"] == "tesseract"


def test_group_a_numbered_code_lines_do_not_hijack_group_b_numbering() -> None:
    """Numbered source-code lines inside a Group-A MCQ must not advance last_main_num to 6."""
    from app.services.pdf_extractor import ExtractedPageText
    from app.services.question_parser import parse_questions_from_pages

    raw_text = "\n".join(
        [
            "GROUP - A",
            "(Multiple Choice Type Questions)",
            "1. Choose the correct alternatives for any ten of the following: [10 x 1 = 10]",
            "i) What will be output of the program?",
            "1. int x = 1;",
            "2. int y = 2;",
            "6. System.out.println(x + y);",
            "a) 1   b) 2   c) 3   d) Error",
            "ii) Which keyword prevents inheritance in Java?",
            "GROUP - B",
            "(Short Answer Type Questions)",
            "2. Explain method overloading with an example. [5]",
            "3. Differentiate abstract class and interface. [5]",
        ]
    )
    pages = [
        ExtractedPageText(
            page_number=1,
            raw_text=raw_text,
            used_ocr=False,
            ocr_confidence=None,
            page_classification="digital",
            extraction_method="pymupdf",
        )
    ]
    parsed = parse_questions_from_pages(pages)
    qnums = [q.question_number for q in parsed]
    assert "Q1 (i)" in qnums
    assert "Q1 (ii)" in qnums
    assert "Q2" in qnums
    assert "Q3" in qnums
    assert "UNPARSED" not in qnums
    q1_i = next(q for q in parsed if q.question_number == "Q1 (i)")
    assert "6. System.out.println(x + y);" in q1_i.question_text


def test_vision_cross_page_continuation_group_c_and_unparsed_noise_filter() -> None:
    """Filter end/footer noise, merge cross-page splits, promote sub-parts, and infer Group C."""
    from app.services.pdf_extractor import ExtractedPageText
    from app.services.question_parser import parse_questions_from_pages

    pages = [
        ExtractedPageText(
            page_number=1,
            raw_text="1. (a) What is cloud? [1]\n(xi) Output of code?\nint x = 5;",
            used_ocr=True,
            ocr_confidence=None,
            page_classification="scanned",
            extraction_method="vision_ai",
            structured_data={
                "source_page": 1,
                "raw_text": "GROUP - A\n(xi) Output of code?\nint x = 5;\nGROUP - B\n6. Compare IaaS vs PaaS.",
                "questions": [
                    {
                        "group": "A",
                        "question_number": "xi",
                        "question_text": "Output of code?\nint x = 5;",
                        "marks": 1,
                        "source_page": 1,
                    },
                    {
                        "group": "B",
                        "question_number": "6",
                        "question_text": "Compare IaaS vs PaaS.",
                        "marks": 5,
                        "source_page": 1,
                    },
                ],
                "unparsed_text": "-5604/5(O) 1 [ Turn over",
                "warnings": [],
            },
        ),
        ExtractedPageText(
            page_number=2,
            raw_text="7. Build SLA model.\n8. (a) Define VM. (b) Hypervisor.",
            used_ocr=True,
            ocr_confidence=None,
            page_classification="scanned",
            extraction_method="vision_ai",
            structured_data={
                "source_page": 2,
                "raw_text": "7. Build SLA model.",
                "questions": [
                    {
                        "group": None,
                        "question_number": "7",
                        "question_text": "Build SLA model.",
                        "marks": 15,
                        "source_page": 2,
                    },
                    {
                        "group": "C",
                        "question_number": "8",
                        "sub_questions": [
                            {"marker": "a", "question_text": "Define VM.", "marks": 5},
                            {"marker": "b", "question_text": "Hypervisor.", "marks": 5},
                        ],
                        "source_page": 2,
                    },
                ],
                "unparsed_text": None,
                "warnings": [],
            },
        ),
        ExtractedPageText(
            page_number=3,
            raw_text="(c) Parameters of SLAs? [5]\n9. Explain Cloud Bursting.",
            used_ocr=True,
            ocr_confidence=None,
            page_classification="scanned",
            extraction_method="vision_ai",
            structured_data={
                "source_page": 3,
                "raw_text": "(c) Parameters of SLAs? [5]\n9. Explain Cloud Bursting.",
                "questions": [
                    {
                        "group": None,
                        "question_number": "9",
                        "question_text": "Explain Cloud Bursting.",
                        "marks": 15,
                        "source_page": 3,
                    }
                ],
                "unparsed_text": "(c) Parameters of SLAs? [5]\n*** END OF PAPER ***",
                "warnings": [],
            },
        ),
    ]

    parsed = parse_questions_from_pages(pages)
    qnums = [q.question_number for q in parsed]
    assert qnums == ["Q1 (xi)", "Q6", "Q7", "Q8 (a)", "Q8 (b)", "Q8 (c)", "Q9"]
    q7 = next(q for q in parsed if q.question_number == "Q7")
    assert q7.exam_group == "C"
    assert not any("Group B" in w for w in q7.validation_warnings)
    q8c = next(q for q in parsed if q.question_number == "Q8 (c)")
    assert q8c.marks == 5
    assert q8c.exam_group == "C"
    assert "Parameters of SLAs?" in q8c.question_text
