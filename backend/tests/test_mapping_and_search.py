from fastapi.testclient import TestClient
import pymupdf


def _make_pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), "\n".join(lines), fontsize=10)
    return doc.tobytes()


def _make_screenshot_png(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=700, height=300)
    page.insert_text((40, 60), "\n".join(lines), fontsize=16)
    return page.get_pixmap(dpi=150).tobytes("png")


def test_cross_branch_mapping_similarity_search_and_analytics(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    # 1. Create Machine Learning subject with two branch/semester offerings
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

    # 2. Add active syllabus version with topics
    syl_resp = client.post(
        "/api/admin/subjects/PEC-AI601/syllabi",
        headers=admin_headers,
        json={
            "version_label": "MAKAUT R23",
            "effective_year": 2023,
            "is_active": True,
            "topics": [
                {
                    "module_number": 1,
                    "title": "Module 1: Supervised Learning",
                    "description": "Bias variance tradeoff linear regression overfitting",
                },
                {
                    "module_number": 4,
                    "title": "Module 4: Unsupervised Learning & Clustering",
                    "description": "K-Means clustering algorithm PCA dimensionality",
                },
            ],
        },
    )
    assert syl_resp.status_code == 201
    topics = syl_resp.json()["topics"]
    mod1_id = topics[0]["id"]

    # 3. Upload, extract & auto-map 2023 CSE Sem 7 paper
    cse_pdf = _make_pdf(
        [
            "Group — B",
            "3. (a) Explain bias variance tradeoff overfitting in supervised learning. [5]",
            "5. (a) Describe K-Means clustering algorithm step by step. [10]",
        ]
    )
    p1 = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("cse_2023.pdf", cse_pdf, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "7",
            "subject_code": "PCC-CS701",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2023",
        },
    )
    assert p1.status_code == 201
    p1_id = p1.json()["id"]
    ext1 = client.post(f"/api/admin/papers/{p1_id}/extract", headers=admin_headers)
    assert ext1.status_code == 200
    assert ext1.json()["extracted_count"] == 2

    map1 = client.post(f"/api/admin/papers/{p1_id}/auto-map", headers=admin_headers)
    assert map1.status_code == 200
    assert map1.json()["mappings_created"] >= 2
    assert map1.json()["similarity_links_created"] == 0

    # 4. Later upload, extract & auto-map 2022 AIML Sem 5 paper with identical question
    aiml_pdf = _make_pdf(
        [
            "Group — B",
            "2. (a) Explain bias variance tradeoff overfitting in supervised learning. [5]",
        ]
    )
    p2 = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("aiml_2022.pdf", aiml_pdf, "application/pdf")},
        data={
            "branch_code": "AIML",
            "semester_number": "5",
            "subject_code": "PEC-AI502",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2022",
        },
    )
    assert p2.status_code == 201
    p2_id = p2.json()["id"]
    ext2 = client.post(f"/api/admin/papers/{p2_id}/extract", headers=admin_headers)
    assert ext2.status_code == 200
    assert ext2.json()["extracted_count"] == 1

    map2 = client.post(f"/api/admin/papers/{p2_id}/auto-map", headers=admin_headers)
    assert map2.status_code == 200
    assert map2.json()["mappings_created"] >= 1
    assert map2.json()["similarity_links_created"] == 1

    # Verify & publish all questions and both papers, and confirm similarity link
    for pid in (p1_id, p2_id):
        assert (
            client.patch(
                f"/api/admin/papers/{pid}/publish?is_published=true",
                headers=admin_headers,
            ).status_code
            == 200
        )
        qs = client.get(f"/api/admin/papers/{pid}/questions", headers=admin_headers).json()
        for q in qs:
            assert (
                client.patch(
                    f"/api/admin/questions/{q['id']}",
                    headers=admin_headers,
                    json={"review_status": "verified", "is_published": True},
                ).status_code
                == 200
            )

    # Confirm any pending mappings in review queue
    pending = client.get("/api/admin/reviews/mappings", headers=admin_headers).json()
    for m in pending:
        assert (
            client.patch(
                f"/api/admin/mappings/{m['id']}",
                headers=admin_headers,
                json={"needs_review": False},
            ).status_code
            == 200
        )

    # Confirm the similarity link via admin review endpoint
    sim_reviews = client.get("/api/admin/reviews/similarity", headers=admin_headers)
    assert sim_reviews.status_code == 200
    assert len(sim_reviews.json()) == 1
    link_id = sim_reviews.json()[0]["id"]

    assert (
        client.patch(
            f"/api/admin/similarity/{link_id}",
            headers=admin_headers,
            json={"similarity_type": "identical", "is_confirmed": True},
        ).status_code
        == 200
    )

    # Verify stored_papers_count on public subject listing
    subj_list = client.get("/api/subjects?q=PEC-AI601")
    assert subj_list.status_code == 200
    assert subj_list.json()[0]["stored_papers_count"] == 2

    # 6. Public Cross-Branch Explorer (student guest access)
    client.cookies.clear()
    cross = client.get(f"/api/subjects/PEC-AI601/explorer?mode=cross&topic_id={mod1_id}")
    assert cross.status_code == 200
    cross_data = cross.json()
    assert len(cross_data["questions"]) == 2
    years_present = {q["source_year"] for q in cross_data["questions"]}
    assert years_present == {2023, 2022}

    # Check deterministic appeared_papers list sorted newest first
    first_q = cross_data["questions"][0]
    assert first_q["appeared_count"] == 2
    assert [p["exam_year"] for p in first_q["appeared_papers"]] == [2023, 2022]

    # 7. Public Strict Branch/Sem Filter
    strict = client.get(
        "/api/subjects/PEC-AI601/explorer?mode=strict&branch=AIML&semester=5"
    )
    assert strict.status_code == 200
    strict_qs = strict.json()["questions"]
    assert len(strict_qs) == 1
    assert strict_qs[0]["source_branch"] == "AIML"
    assert strict_qs[0]["source_semester"] == 5

    # 8. Deterministic Subject Analytics & Keyword Search
    analytics = client.get("/api/subjects/PEC-AI601/analytics")
    assert analytics.status_code == 200
    stats = analytics.json()
    assert stats["total_papers"] == 2
    assert stats["total_questions"] == 3
    assert stats["marks_distribution"] == {"5": 2, "10": 1}

    search = client.get("/api/questions/search?q=clustering&branch=CSE")
    assert search.status_code == 200
    assert len(search.json()) == 1
    assert search.json()[0]["marks"] == 10


def test_syllabus_pdf_upload_parses_modules(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    assert (
        client.post(
            "/api/admin/subjects",
            headers=admin_headers,
            json={"official_code": "PCC-CS501", "official_name": "DBMS", "offerings": []},
        ).status_code
        == 201
    )

    syl_pdf = _make_pdf(
        [
            "Module 1: ER Model & Relational Algebra",
            "Entity relationship diagrams and relational operators.",
            "Module 2: Normalization",
            "1NF, 2NF, 3NF and BCNF decomposition.",
        ]
    )
    resp = client.post(
        "/api/admin/subjects/PCC-CS501/syllabi/upload-pdf",
        headers=admin_headers,
        files={"file": ("dbms_syllabus.pdf", syl_pdf, "application/pdf")},
        data={"version_label": "MAKAUT R23", "effective_year": "2023"},
    )
    assert resp.status_code == 201
    topics = resp.json()["topics"]
    assert len(topics) == 2
    assert topics[0]["module_number"] == 1
    assert "ER Model" in topics[0]["title"]

    listed = client.get("/api/subjects/PCC-CS501/syllabi")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    syl_id = resp.json()["id"]
    client.cookies.clear()
    unauth_del = client.delete(f"/api/admin/syllabi/{syl_id}")
    assert unauth_del.status_code == 401

    deleted = client.delete(f"/api/admin/syllabi/{syl_id}", headers=admin_headers)
    assert deleted.status_code == 204

    listed_after = client.get("/api/subjects/PCC-CS501/syllabi")
    assert listed_after.status_code == 200
    assert listed_after.json() == []

    # Verify pasting long raw MAKAUT syllabus text (> 255 chars) succeeds cleanly
    long_line = "Module 1: " + ("Very long topic description " * 15)
    raw_resp = client.post(
        "/api/admin/subjects/PCC-CS501/syllabi",
        headers=admin_headers,
        json={
            "version_label": "MAKAUT R23 Raw",
            "effective_year": 2023,
            "is_active": True,
            "raw_text": f"{long_line}\nModule 2: Concurrency Control\n2PL and timestamp ordering.",
        },
    )
    assert raw_resp.status_code == 201
    assert len(raw_resp.json()["topics"]) == 2
    assert len(raw_resp.json()["topics"][0]["title"]) <= 255

    topic_id = raw_resp.json()["topics"][0]["id"]
    upd_topic = client.patch(
        f"/api/admin/syllabi/topics/{topic_id}",
        headers=admin_headers,
        json={
            "title": "Module 1: Updated ER Modeling",
            "description": "Full updated syllabus unit topics.",
        },
    )
    assert upd_topic.status_code == 200
    assert upd_topic.json()["title"] == "Module 1: Updated ER Modeling"
    assert upd_topic.json()["description"] == "Full updated syllabus unit topics."


def test_syllabus_screenshot_upload_and_ocr(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    assert (
        client.post(
            "/api/admin/subjects",
            headers=admin_headers,
            json={"official_code": "PCC-CS502", "official_name": "Operating Systems", "offerings": []},
        ).status_code
        == 201
    )

    # Reject non-image extensions cleanly
    bad_resp = client.post(
        "/api/admin/subjects/PCC-CS502/syllabi/upload-images",
        headers=admin_headers,
        files=[("files", ("notes.txt", b"not an image", "text/plain"))],
        data={"version_label": "MAKAUT R23", "effective_year": "2023"},
    )
    assert bad_resp.status_code == 400

    # Reject corrupted image signature cleanly
    corrupt_resp = client.post(
        "/api/admin/subjects/PCC-CS502/syllabi/upload-images",
        headers=admin_headers,
        files=[("files", ("bad.png", b"fake-png-bytes", "image/png"))],
        data={"version_label": "MAKAUT R23", "effective_year": "2023"},
    )
    assert corrupt_resp.status_code == 400

    # Multi-screenshot OCR syllabus upload
    shot1 = _make_screenshot_png(
        [
            "Module 1: Process Management",
            "Process states, threads, CPU scheduling algorithms.",
        ]
    )
    shot2 = _make_screenshot_png(
        [
            "Module 2: Deadlocks and Memory",
            "Banker algorithm, paging, segmentation, virtual memory.",
        ]
    )
    ok_resp = client.post(
        "/api/admin/subjects/PCC-CS502/syllabi/upload-images",
        headers=admin_headers,
        files=[
            ("files", ("os_part1.png", shot1, "image/png")),
            ("files", ("os_part2.png", shot2, "image/png")),
        ],
        data={"version_label": "MAKAUT R23 Screenshot", "effective_year": "2023"},
    )
    assert ok_resp.status_code == 201
    topics = ok_resp.json()["topics"]
    assert len(topics) == 2
    assert topics[0]["module_number"] == 1
    assert "Process" in topics[0]["title"]
    assert topics[1]["module_number"] == 2
    assert "Deadlocks" in topics[1]["title"]
    assert ok_resp.json()["version_label"] == "MAKAUT R23 Screenshot"
    assert topics[0]["description"] and "scheduling" in topics[0]["description"]
    assert topics[1]["description"] and "virtual memory" in topics[1]["description"]

    syl_id = ok_resp.json()["id"]
    del_resp = client.delete(f"/api/admin/syllabi/{syl_id}", headers=admin_headers)
    assert del_resp.status_code == 204


def test_whole_semester_multi_subject_syllabus_extract_and_approve(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (50, 60),
        "\n".join(
            [
                "MAKAUT Syllabus",
                "Course Code: PCC-CS501",
                "Course Name: Compiler Design",
                "Module 1: Lexical Analysis",
                "Tokens, regular expressions, finite automata.",
                "Module 2: Syntax Analysis",
                "Context free grammars, LL(1), LR parsing.",
            ]
        ),
        fontsize=10,
    )
    p2 = doc.new_page()
    p2.insert_text(
        (50, 60),
        "\n".join(
            [
                "Module 3: Syntax Directed Translation",
                "Attribute grammars and intermediate code generation.",
                "Module 4: Code Optimization",
                "DAG, peephole optimization, register allocation.",
                "HSMC-501: Introduction to Industrial Management",
                "Unit I: Organizational Structure",
                "Formal and informal organization, span of control.",
                "Unit II: Project Scheduling",
                "CPM and PERT network analysis.",
                "Unit III: Value Engineering",
                "Value analysis stages and DARSIRI method.",
            ]
        ),
        fontsize=10,
    )
    sem_pdf = doc.tobytes()

    extract_resp = client.post(
        "/api/admin/syllabi/extract-semester",
        headers=admin_headers,
        files=[("files", ("sem5_cse.pdf", sem_pdf, "application/pdf"))],
        data={
            "branch_code": "CSE",
            "semester_number": "5",
            "version_label": "MAKAUT R23",
            "effective_year": "2023",
        },
    )
    assert extract_resp.status_code == 200
    preview = extract_resp.json()
    assert preview["page_count"] == 2
    assert len(preview["subjects"]) == 2

    subj1, subj2 = preview["subjects"][0], preview["subjects"][1]
    assert subj1["subject_code"] == "PCC-CS501"
    assert subj1["subject_name"] == "Compiler Design"
    assert subj1["source_pages"] == [1, 2]
    assert len(subj1["modules"]) == 4  # Preserves actual 4 modules across pages

    assert subj2["subject_code"] == "HSMC-501"
    assert len(subj2["modules"]) == 3  # Preserves actual 3 units without cross-subject mix
    assert "Industrial Management" in subj2["subject_name"]

    # Confirm nothing persisted before admin approval
    before_list = client.get("/api/subjects")
    assert before_list.status_code == 200
    assert before_list.json() == []

    # Admin adds an offering code + unit and approves both subjects
    subj2_mods = list(subj2["modules"])
    subj2_mods.append(
        {
            "module_number": 4,
            "title": "Module 4: Supply Chain",
            "description": "JIT and EOQ models.",
        }
    )
    approve_resp = client.post(
        "/api/admin/syllabi/approve-semester",
        headers=admin_headers,
        json={
            "branch_code": "CSE",
            "semester_number": 5,
            "version_label": "MAKAUT R23",
            "effective_year": 2023,
            "is_active": True,
            "source_pdf_storage_key": preview["source_pdf_storage_key"],
            "subjects": [
                {
                    "subject_code": subj1["subject_code"],
                    "subject_name": subj1["subject_name"],
                    "modules": subj1["modules"],
                },
                {
                    "subject_code": subj2["subject_code"],
                    "subject_name": subj2["subject_name"],
                    "offering_code": "HM-HU501",
                    "modules": subj2_mods,
                },
            ],
        },
    )
    assert approve_resp.status_code == 201
    approved = approve_resp.json()
    assert approved["approved_count"] == 2
    syl1_id = approved["results"][0]["syllabus"]["id"]
    syl2_id = approved["results"][1]["syllabus"]["id"]
    assert len(approved["results"][0]["syllabus"]["topics"]) == 4
    assert len(approved["results"][1]["syllabus"]["topics"]) == 4

    # Deleting 1st syllabus must keep shared PDF accessible for 2nd syllabus
    assert client.delete(f"/api/admin/syllabi/{syl1_id}", headers=admin_headers).status_code == 204
    pdf_check = client.get(f"/api/admin/syllabi/{syl2_id}/pdf", headers=admin_headers)
    assert pdf_check.status_code == 200
    assert pdf_check.content.startswith(b"%PDF-")

    # Cross-offering lookup works for HM-HU501 -> HSMC-501
    alt_lookup = client.get("/api/subjects/HM-HU501")
    assert alt_lookup.status_code == 200
    assert alt_lookup.json()["official_code"] == "HSMC-501"


def test_makaut_multiline_table_semester_syllabus_formats() -> None:
    """Parse real MAKAUT table headers, split code/name rows, and skip Aim/Objective numbering."""
    from app.services.pdf_extractor import ExtractedPageText
    from app.services.semester_syllabus_extractor import parse_multi_subject_syllabus_pages

    pages = [
        ExtractedPageText(
            page_number=1,
            raw_text="\n".join(
                [
                    "Subject: Probability & Statistics",
                    "Course Code: PCCAIML 501",
                    "Objective: Throughout the course",
                    "1. Ideas of probability.",
                    "2. Basic statistics.",
                    "Chapter",
                    "Name of the Topic",
                    "01",
                    "Partial Differential Equations: First order PDE, wave equation.",
                    "02",
                    "Probability spaces, Bayes rule, random variables.",
                ]
            ),
            used_ocr=False,
            ocr_confidence=None,
            page_classification="digital",
            extraction_method="pymupdf",
        ),
        ExtractedPageText(
            page_number=2,
            raw_text="\n".join(
                [
                    "Operating Systems Code: PCC- CS502 Contacts: 3L",
                    "Unit",
                    "Content",
                    "1",
                    "Introduction: Generations, OS Services, System Calls.",
                    "2.",
                    "2.",
                    "Memory Management: Paging and Virtual Memory.",
                    "Subject Code",
                    "Subject Name",
                    "L",
                    "T",
                    "P",
                    "C",
                    "PCCAIML 502",
                    "Introduction to Machine Learning",
                    "3",
                    "Module:1",
                    "Supervised Learning: Linear Regression and SVM",
                    "Module:2",
                    "Unsupervised Learning: K-means clustering",
                ]
            ),
            used_ocr=False,
            ocr_confidence=None,
            page_classification="digital",
            extraction_method="pymupdf",
        ),
    ]

    extracted = parse_multi_subject_syllabus_pages(pages, exclude_labs=True)
    by_code = {s.subject_code: s for s in extracted}
    assert set(by_code) == {"PCCAIML501", "PCC-CS502", "PCCAIML502"}
    assert [m.title for m in by_code["PCCAIML501"].modules][0].startswith("Module 1: Partial Differential Equations")
    assert len(by_code["PCC-CS502"].modules) == 2
    assert "Memory Management" in by_code["PCC-CS502"].modules[1].title
    assert by_code["PCCAIML502"].subject_name == "Introduction to Machine Learning"
    assert len(by_code["PCCAIML502"].modules) == 2


def test_topic_relevance_handles_long_makaut_modules_and_plural_forms() -> None:
    """Short exam questions must score cleanly against long MAKAUT module topic catalogs."""
    from app.services.syllabus_mapper import compute_topic_relevance

    long_os_mem_desc = (
        "Basic concept Logical and Physical address map Memory allocation Contiguous "
        "Internal and External fragmentation and Compaction Paging Principle of operation "
        "Page allocation Hardware support Protection Virtual Memory Basics Page fault "
        "Working Set Demand paging Page replacement algorithms Optimal LRU FIFO Clock thrashing"
    )
    score_mem = compute_topic_relevance(
        "What is Demand paging and external fragmentation in virtual memory?",
        "Module 5: Memory Management",
        long_os_mem_desc,
    )
    assert score_mem >= 0.35

    score_deadlock = compute_topic_relevance(
        "Define deadlock prevention and banker's algorithm for deadlock avoidance.",
        "Module 4: Deadlocks",
        "Necessary and sufficient conditions for Deadlock Recovery detection avoidance",
    )
    assert score_deadlock >= 0.35


def test_ai_semantic_topic_mapping_handles_top_level_json_array(
    client: TestClient, admin_headers: dict[str, str], monkeypatch
) -> None:
    """AI semantic fallback must parse top-level JSON lists and promote confident mappings."""
    import json as json_lib
    import httpx
    from app.core.config import get_settings

    client.post(
        "/api/admin/subjects",
        headers=admin_headers,
        json={
            "official_code": "PCC-TEST502",
            "official_name": "Operating Systems",
            "offerings": [{"branch_code": "CSE", "semester_number": 5}],
        },
    )
    client.post(
        "/api/admin/subjects/PCC-TEST502/syllabi",
        headers=admin_headers,
        json={
            "version_label": "MAKAUT R23",
            "effective_year": 2023,
            "is_active": True,
            "topics": [
                {"module_number": 5, "title": "Module 5: Memory Management", "description": "Paging virtual memory"},
                {"module_number": 6, "title": "Module 6: I/O Hardware", "description": "Disk scheduling"},
            ],
        },
    )
    pdf = _make_pdf(["Group — B", "2. Which mapping is used by TLB? [5]"])
    p = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("os_tlb.pdf", pdf, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "5",
            "subject_code": "PCC-TEST502",
            "subject_name": "Operating Systems",
            "exam_type": "End Sem",
            "exam_year": "2025",
        },
    )
    pid = p.json()["id"]
    client.post(f"/api/admin/papers/{pid}/extract", headers=admin_headers)
    client.patch(f"/api/admin/papers/{pid}/publish?is_published=true", headers=admin_headers)

    class FakeResp:
        status_code = 200
        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": json_lib.dumps([{"index": 0, "module_number": "Module 5", "confidence": 0.94}])}
                            ]
                        }
                    }
                ]
            }

    orig_post = httpx.Client.post
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda self, url, *a, **kw: FakeResp() if "generativelanguage.googleapis.com" in str(url) else orig_post(self, url, *a, **kw),
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()
    try:
        res = client.post(f"/api/admin/papers/{pid}/auto-map", headers=admin_headers)
        assert res.status_code == 200
        assert res.json()["mappings_created"] == 1
        assert res.json()["flagged_for_review"] == 0
    finally:
        get_settings.cache_clear()
