from fastapi.testclient import TestClient

SAMPLE_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def test_upload_requires_admin_auth(client: TestClient) -> None:
    response = client.post(
        "/api/admin/papers/upload",
        files={"file": ("ml_2023.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "7",
            "subject_code": "PCC-CS701",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2023",
        },
    )
    assert response.status_code == 401


def test_upload_rejects_spoofed_non_pdf_bytes(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    response = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("fake.pdf", b"not-a-real-pdf", "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "7",
            "subject_code": "PCC-CS701",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2023",
        },
    )
    assert response.status_code == 400
    assert "valid PDF" in response.json()["detail"]


def test_upload_publish_duplicate_and_download_flow(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    # Create multi-offering subject + syllabus first
    subj_resp = client.post(
        "/api/admin/subjects",
        headers=admin_headers,
        json={
            "official_code": "PEC-AI601",
            "official_name": "Machine Learning",
            "offerings": [
                {"branch_code": "AIML", "semester_number": 5, "offering_code": "PEC-AI502"},
                {"branch_code": "CSE", "semester_number": 7, "offering_code": "PCC-CS701"},
            ],
        },
    )
    assert subj_resp.status_code == 201

    upload = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("PCC-CS701_2023.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "7",
            "subject_code": "PCC-CS701",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2023",
            "session": "Odd 2023",
            "full_marks": "70",
        },
    )
    assert upload.status_code == 201
    paper = upload.json()
    paper_id = paper["id"]
    assert paper["is_published"] is False
    assert paper["subject_id"] is not None
    assert paper["branch_code"] == "CSE"
    assert paper["semester_number"] == 7

    # Duplicate PDF checksum is rejected cleanly
    dup = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("copy.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "7",
            "subject_code": "PCC-CS701",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2023",
        },
    )
    assert dup.status_code == 409

    # Unpublished paper is hidden from public student endpoints
    public_list = client.get("/api/papers")
    assert public_list.status_code == 200
    assert public_list.json() == []

    # Create a fresh unauthenticated client check by clearing cookies
    client.cookies.clear()
    hidden_pdf = client.get(f"/api/papers/{paper_id}/pdf")
    assert hidden_pdf.status_code == 404

    # Admin publishes the paper
    publish = client.patch(
        f"/api/admin/papers/{paper_id}/publish?is_published=true",
        headers=admin_headers,
    )
    assert publish.status_code == 200
    assert publish.json()["is_published"] is True

    # Now public student access can list and download the original PDF
    client.cookies.clear()
    public_list_after = client.get("/api/papers?branch=CSE&semester=7")
    assert public_list_after.status_code == 200
    assert len(public_list_after.json()) == 1

    pdf_resp = client.get(f"/api/papers/{paper_id}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content == SAMPLE_PDF_BYTES


def test_create_subject_deduplicates_offerings_and_matches_compact_code(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Duplicate (branch, semester) offerings don't trigger 500 and spaced codes match canonical papers."""
    subj_resp = client.post(
        "/api/admin/subjects",
        headers=admin_headers,
        json={
            "official_code": "PCCAIML 502",
            "official_name": "Machine Learning",
            "offerings": [
                {"branch_code": "AIML", "semester_number": 5},
                {"branch_code": "AIML", "semester_number": 5},
                {"branch_code": "CSE", "semester_number": 5, "offering_code": "PCC-CS505"},
            ],
        },
    )
    assert subj_resp.status_code == 201
    subj_body = subj_resp.json()
    assert len(subj_body["offerings"]) == 2

    upload = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("ml_compact.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={
            "branch_code": "AIML",
            "semester_number": "5",
            "subject_code": "PCCAIML502",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2026",
        },
    )
    assert upload.status_code == 201
    paper = upload.json()
    assert paper["subject_id"] == subj_body["id"]

    pub = client.patch(
        f"/api/admin/papers/{paper['id']}/publish?is_published=true",
        headers=admin_headers,
    )
    assert pub.status_code == 200

    client.cookies.clear()
    filtered = client.get("/api/papers?subject_code=PCCAIML%20502")
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["id"] == paper["id"]
