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
