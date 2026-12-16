import json
from pathlib import Path
import threading
import time

from fastapi.testclient import TestClient
import httpx
from pydantic import ValidationError
import pymupdf
import pytest
from sqlalchemy.orm import Session

from app.api.deps import get_storage
from app.core.config import Settings, get_settings
from app.main import app
from app.models.academic import (
    Branch,
    QuestionPaper,
    Semester,
    Subject,
    SyllabusVersion,
)
from app.services.answer_cache import (
    _INFLIGHT_KEY_LOCKS,
    _acquire_key_lock,
)
from app.services.storage import (
    LocalDiskStorage,
    SupabaseStorage,
)
from app.services.storage_migration import migrate_local_pdfs_to_storage


def _make_pdf_bytes(page_texts: list[str], encrypt_password: str | None = None) -> bytes:
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        page.insert_text((50, 60), text, fontsize=10)
    if encrypt_password:
        buf = doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_128,
            user_pw=encrypt_password,
            owner_pw=encrypt_password,
        )
    else:
        buf = doc.tobytes()
    doc.close()
    return buf


class _InMemorySupabaseTransport(httpx.BaseTransport):
    """Deterministic offline mock transport mimicking Supabase Storage REST endpoints."""

    def __init__(self, expected_key: str) -> None:
        self.expected_key = expected_key
        self.objects: dict[tuple[str, str], bytes] = {}
        self.signed_calls: list[tuple[str, str, int]] = []

    def _check_auth(self, request: httpx.Request) -> bool:
        """Check authentication for both legacy JWT and new sb_secret_... key formats."""
        # Legacy JWT keys (start with "eyJ") use Authorization: Bearer header
        if self.expected_key.startswith("eyJ"):
            return request.headers.get("authorization") == f"Bearer {self.expected_key}"
        # New sb_secret_... keys use only apikey header
        else:
            return request.headers.get("apikey") == self.expected_key

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if not self._check_auth(request):
            return httpx.Response(401, json={"error": "Unauthorized"})

        path = request.url.path
        # POST /storage/v1/object/sign/{bucket}/{rel_path}
        if request.method == "POST" and path.startswith("/storage/v1/object/sign/"):
            rest = path[len("/storage/v1/object/sign/") :]
            bucket, rel_path = rest.split("/", 1)
            if (bucket, rel_path) not in self.objects:
                return httpx.Response(404, json={"error": "Object not found"})
            body = json.loads(request.content.decode("utf-8"))
            ttl = int(body.get("expiresIn", 60))
            self.signed_calls.append((bucket, rel_path, ttl))
            return httpx.Response(
                200,
                json={"signedURL": f"/object/sign/{bucket}/{rel_path}?token=mock-sig-{ttl}"},
            )

        # GET / HEAD /storage/v1/object/authenticated/{bucket}/{rel_path}
        if request.method in ("GET", "HEAD") and path.startswith(
            "/storage/v1/object/authenticated/"
        ):
            rest = path[len("/storage/v1/object/authenticated/") :]
            bucket, rel_path = rest.split("/", 1)
            if (bucket, rel_path) not in self.objects:
                return httpx.Response(404, json={"error": "Object not found"})
            content = b"" if request.method == "HEAD" else self.objects[(bucket, rel_path)]
            return httpx.Response(
                200,
                content=content,
                headers={"content-type": "application/pdf"},
            )

        # POST /storage/v1/object/{bucket}/{rel_path}
        if request.method == "POST" and path.startswith("/storage/v1/object/"):
            rest = path[len("/storage/v1/object/") :]
            bucket, rel_path = rest.split("/", 1)
            if request.headers.get("x-upsert") == "false" and (bucket, rel_path) in self.objects:
                return httpx.Response(409, json={"error": "Duplicate"})
            self.objects[(bucket, rel_path)] = request.content
            return httpx.Response(200, json={"Key": f"{bucket}/{rel_path}"})

        # DELETE /storage/v1/object/{bucket}
        if request.method == "DELETE" and path.startswith("/storage/v1/object/"):
            bucket = path[len("/storage/v1/object/") :]
            body = json.loads(request.content.decode("utf-8"))
            for rel_path in body.get("prefixes", []):
                self.objects.pop((bucket, rel_path), None)
            return httpx.Response(200, json=[])

        return httpx.Response(404, json={"error": "Unhandled route"})


def test_supabase_storage_config_validation_fails_closed_without_secret_leak() -> None:
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, storage_backend="supabase", supabase_url="", supabase_service_role_key="")
    assert "SUPABASE_URL" in str(exc.value)

    with pytest.raises(ValidationError) as exc2:
        Settings(
            _env_file=None,
            storage_backend="supabase",
            supabase_url="https://demo.supabase.co",
            supabase_service_role_key="",
        )
    assert "SUPABASE_SERVICE_ROLE_KEY" in str(exc2.value)

    ok = Settings(
        _env_file=None,
        storage_backend="supabase",
        supabase_url="https://demo.supabase.co",
        supabase_service_role_key="sb-secret-role-key-do-not-leak",
    )
    assert "sb-secret-role-key-do-not-leak" not in repr(ok)


def test_supabase_storage_provider_bucket_isolation_signed_urls_and_traversal_guards() -> None:
    transport = _InMemorySupabaseTransport("sb-service-key")
    storage = SupabaseStorage(
        supabase_url="https://demo.supabase.co",
        service_role_key="sb-service-key",
        papers_bucket="pyq-papers",
        syllabi_bucket="syllabi",
        http_transport=transport,
    )

    paper_bytes = _make_pdf_bytes(["Question 1 [5]"])
    syl_bytes = _make_pdf_bytes(["Module 1: Intro"])

    stored_p = storage.save_pdf(paper_bytes, prefix="papers")
    stored_s = storage.save_pdf(syl_bytes, prefix="syllabi")
    assert stored_p.storage_key.startswith("papers/")
    assert stored_s.storage_key.startswith("syllabi/")
    assert ("pyq-papers", stored_p.storage_key.split("/", 1)[1]) in transport.objects
    assert ("syllabi", stored_s.storage_key.split("/", 1)[1]) in transport.objects

    assert storage.exists(stored_p.storage_key) is True
    assert storage.read_bytes(stored_p.storage_key) == paper_bytes

    # open_local_pdf yields readable path and cleans up temporary file on exit
    temp_path_ref: Path | None = None
    with storage.open_local_pdf(stored_p.storage_key) as p:
        temp_path_ref = p
        assert p.is_file()
        assert p.read_bytes() == paper_bytes
    assert temp_path_ref is not None and not temp_path_ref.exists()

    signed = storage.create_signed_url(stored_p.storage_key, expires_in=90, download_filename="exam.pdf")
    assert signed is not None
    assert signed.startswith("https://demo.supabase.co/storage/v1/object/sign/pyq-papers/")
    assert "download=exam.pdf" in signed

    for bad_key in ("../secret.pdf", "papers/../x.pdf", "/etc/passwd", "other/x.pdf", "papers/bad\\key.pdf"):
        with pytest.raises(ValueError):
            storage.read_bytes(bad_key)
        with pytest.raises(ValueError):
            storage.create_signed_url(bad_key)

    storage.delete(stored_p.storage_key)
    assert storage.exists(stored_p.storage_key) is False


def test_private_authorization_draft_isolation_and_supabase_signed_redirects(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    transport = _InMemorySupabaseTransport("sb-service-key")
    supa_storage = SupabaseStorage(
        supabase_url="https://demo.supabase.co",
        service_role_key="sb-service-key",
        http_transport=transport,
    )
    app.dependency_overrides[get_storage] = lambda: supa_storage

    pdf_bytes = _make_pdf_bytes(["Group - A\n1. Define Normalization. [2]"])
    up = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("dbms_2024.pdf", pdf_bytes, "application/pdf")},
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

    # Extract using open_local_pdf over SupabaseStorage
    ext = client.post(f"/api/admin/papers/{paper_id}/extract", headers=admin_headers)
    assert ext.status_code == 200
    assert len(ext.json()["questions"]) >= 1

    # Draft paper MUST be hidden publicly without ever generating a signed URL
    client.cookies.clear()
    unauth_draft = client.get(f"/api/papers/{paper_id}/pdf", follow_redirects=False)
    assert unauth_draft.status_code == 404
    assert transport.signed_calls == []

    # Admin preview of unpublished draft streams privately (no signed URL leak) with nosniff + no-store
    admin_draft_preview = client.get(
        f"/api/papers/{paper_id}/pdf",
        headers=admin_headers,
        follow_redirects=False,
    )
    assert admin_draft_preview.status_code == 200
    assert admin_draft_preview.content == pdf_bytes
    assert admin_draft_preview.headers.get("x-content-type-options") == "nosniff"
    assert "no-store" in admin_draft_preview.headers.get("cache-control", "")
    assert transport.signed_calls == []

    # Publish -> public request now generates short-lived signed URL redirect cleanly
    pub = client.patch(
        f"/api/admin/papers/{paper_id}/publish?is_published=true",
        headers=admin_headers,
    )
    assert pub.status_code == 200

    client.cookies.clear()
    pub_dl = client.get(f"/api/papers/{paper_id}/pdf?download=true", follow_redirects=False)
    assert pub_dl.status_code == 307
    assert pub_dl.headers["location"].startswith("https://demo.supabase.co/storage/v1/object/sign/pyq-papers/")
    assert len(transport.signed_calls) == 1

    # Syllabus PDF upload & admin preview authorization over SupabaseStorage
    assert (
        client.post(
            "/api/admin/subjects",
            headers=admin_headers,
            json={"official_code": "PCC-CS501", "official_name": "DBMS", "offerings": []},
        ).status_code
        == 201
    )
    syl_bytes = _make_pdf_bytes(["Module 1: ER Model\nEntities, attributes, relations."])
    syl_up = client.post(
        "/api/admin/subjects/PCC-CS501/syllabi/upload-pdf",
        headers=admin_headers,
        files={"file": ("syllabus.pdf", syl_bytes, "application/pdf")},
        data={"version_label": "MAKAUT R23", "effective_year": "2023"},
    )
    assert syl_up.status_code == 201
    sv_id = syl_up.json()["id"]

    client.cookies.clear()
    assert client.get(f"/api/admin/syllabi/{sv_id}/pdf").status_code == 401
    syl_preview = client.get(f"/api/admin/syllabi/{sv_id}/pdf", headers=admin_headers)
    assert syl_preview.status_code == 200
    assert syl_preview.content == syl_bytes
    assert syl_preview.headers.get("x-content-type-options") == "nosniff"
    assert "no-store" in syl_preview.headers.get("cache-control", "")


def test_upload_validation_malformed_encrypted_page_limits_and_duplicate_before_save(
    client: TestClient, admin_headers: dict[str, str], storage_dir: Path, monkeypatch
) -> None:
    real_storage = LocalDiskStorage(storage_dir)
    save_calls: list[str] = []

    class _SpyStorage:
        def __init__(self, inner: LocalDiskStorage) -> None:
            self._inner = inner

        def save_pdf(self, data: bytes, prefix: str = "papers", object_key: str | None = None):
            save_calls.append(prefix)
            return self._inner.save_pdf(data, prefix=prefix, object_key=object_key)

        def __getattr__(self, name):
            return getattr(self._inner, name)

    app.dependency_overrides[get_storage] = lambda: _SpyStorage(real_storage)

    settings = get_settings()
    monkeypatch.setattr(settings, "max_pyq_pdf_pages", 3)
    monkeypatch.setattr(settings, "max_syllabus_pdf_pages", 3)

    base_data = {
        "branch_code": "CSE",
        "semester_number": "5",
        "subject_code": "PCC-CS501",
        "subject_name": "DBMS",
        "exam_type": "End Sem",
        "exam_year": "2024",
    }

    # 1. Fake %PDF- header with unparseable HTML payload -> rejected before save_pdf
    fake_pdf = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("spoof.pdf", b"%PDF-1.4\n<html>alert</html>", "application/pdf")},
        data=base_data,
    )
    assert fake_pdf.status_code == 400
    assert "parseable PDF" in fake_pdf.json()["detail"]
    assert save_calls == []

    # 2. Password-protected encrypted PDF -> rejected before save_pdf
    enc_bytes = _make_pdf_bytes(["Secret"], encrypt_password="pass")
    enc_resp = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("enc.pdf", enc_bytes, "application/pdf")},
        data=base_data,
    )
    assert enc_resp.status_code == 400
    assert "encrypted" in enc_resp.json()["detail"].lower()
    assert save_calls == []

    # 3. Page limit enforced BEFORE save_pdf on PYQ & Syllabus uploads
    too_many_pages = _make_pdf_bytes(["p1", "p2", "p3", "p4"])
    over_pyq = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("huge_pyq.pdf", too_many_pages, "application/pdf")},
        data=base_data,
    )
    assert over_pyq.status_code == 422
    assert "exceeding" in over_pyq.json()["detail"].lower()
    assert save_calls == []

    over_sem_syl = client.post(
        "/api/admin/syllabi/extract-semester",
        headers=admin_headers,
        files=[("files", ("huge_syl.pdf", too_many_pages, "application/pdf"))],
        data={"branch_code": "CSE", "semester_number": "5"},
    )
    assert over_sem_syl.status_code == 422
    assert save_calls == []

    # 4. Valid upload succeeds (1 save_pdf call); duplicate fails 409 WITHOUT calling save_pdf again
    valid_pdf = _make_pdf_bytes(["1. Explain ACID properties. [5]"])
    ok = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("ok.pdf", valid_pdf, "application/pdf")},
        data=base_data,
    )
    assert ok.status_code == 201
    assert len(save_calls) == 1

    dup = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("ok_copy.pdf", valid_pdf, "application/pdf")},
        data=base_data,
    )
    assert dup.status_code == 409
    assert len(save_calls) == 1  # Duplicate checked BEFORE storage.save_pdf!


def test_inflight_key_locks_serialize_concurrent_requests_and_cleanup_cleanly(
    db_session: Session,
) -> None:
    _INFLIGHT_KEY_LOCKS.clear()

    # Concurrency stress test on _acquire_key_lock for identical key + cleanup
    active_count = 0
    max_concurrent = 0
    guard = threading.Lock()

    def _worker() -> None:
        nonlocal active_count, max_concurrent
        with _acquire_key_lock("same-cache-key"):
            with guard:
                active_count += 1
                max_concurrent = max(max_concurrent, active_count)
            time.sleep(0.02)
            with guard:
                active_count -= 1

    threads = [threading.Thread(target=_worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert max_concurrent == 1  # Strictly serialized!
    assert len(_INFLIGHT_KEY_LOCKS) == 0  # Fully released without memory leak!

    # Also test many distinct keys leave zero idle lock entries
    for idx in range(50):
        with _acquire_key_lock(f"distinct-key-{idx}"):
            assert len(_INFLIGHT_KEY_LOCKS) == 1
    assert len(_INFLIGHT_KEY_LOCKS) == 0


def test_existing_file_migration_workflow_verifies_checksums_and_preserves_local_files(
    db_session: Session, tmp_path: Path
) -> None:
    local_dir = tmp_path / "local_uploads"
    local_storage = LocalDiskStorage(local_dir)
    transport = _InMemorySupabaseTransport("sb-service-key")
    supa_storage = SupabaseStorage(
        supabase_url="https://demo.supabase.co",
        service_role_key="sb-service-key",
        http_transport=transport,
    )

    cse = db_session.query(Branch).filter(Branch.code == "CSE").one()
    sem5 = db_session.query(Semester).filter(Semester.number == 5).one()
    subj = Subject(official_code="PCC-CS501", official_name="DBMS")
    db_session.add(subj)
    db_session.flush()

    paper_bytes = _make_pdf_bytes(["Q1 [5]"])
    syl_bytes = _make_pdf_bytes(["Module 1: DBMS"])
    stored_p = local_storage.save_pdf(paper_bytes, prefix="papers")
    stored_s = local_storage.save_pdf(syl_bytes, prefix="syllabi")

    p1 = QuestionPaper(
        subject_id=subj.id,
        subject_code="PCC-CS501",
        subject_name="DBMS",
        branch_id=cse.id,
        semester_id=sem5.id,
        exam_type="End Sem",
        exam_year=2024,
        original_filename="p1.pdf",
        storage_key=stored_p.storage_key,
        file_size_bytes=stored_p.size_bytes,
        sha256_checksum=stored_p.sha256_checksum,
        page_count=1,
        extraction_status="extracted",
        is_published=True,
    )
    # Missing file on local disk case
    p_missing = QuestionPaper(
        subject_id=subj.id,
        subject_code="PCC-CS501",
        subject_name="DBMS",
        branch_id=cse.id,
        semester_id=sem5.id,
        exam_type="End Sem",
        exam_year=2023,
        original_filename="missing.pdf",
        storage_key="papers/does_not_exist.pdf",
        file_size_bytes=123,
        sha256_checksum="0" * 64,
        page_count=1,
        extraction_status="uploaded",
        is_published=False,
    )
    sv1 = SyllabusVersion(
        subject_id=subj.id,
        version_label="MAKAUT R23",
        effective_year=2023,
        is_active=True,
        source_pdf_storage_key=stored_s.storage_key,
    )
    db_session.add_all([p1, p_missing, sv1])
    db_session.commit()

    # 1. Dry-run makes zero remote writes and preserves local files
    dry = migrate_local_pdfs_to_storage(db_session, local_storage, supa_storage, dry_run=True)
    assert dry.total_db_references == 3
    assert dry.unique_storage_keys == 3
    assert dry.failed_count == 1  # missing local file
    assert transport.objects == {}

    # 2. Live migration uploads valid keys, independently verifies SHA-256 & byte size, never deletes local files
    live = migrate_local_pdfs_to_storage(db_session, local_storage, supa_storage, dry_run=False)
    assert live.succeeded_count == 2
    assert live.failed_count == 1
    assert live.total_verified_bytes == stored_p.size_bytes + stored_s.size_bytes
    for rec in live.records:
        if rec.status == "succeeded":
            assert rec.original_sha256 == rec.verified_sha256
            assert rec.original_size_bytes == rec.verified_size_bytes

    # Original local files MUST remain untouched!
    assert local_storage.read_bytes(stored_p.storage_key) == paper_bytes
    assert local_storage.read_bytes(stored_s.storage_key) == syl_bytes

    # 3. Re-running skips existing already-verified files cleanly
    rerun = migrate_local_pdfs_to_storage(db_session, local_storage, supa_storage, dry_run=False)
    assert rerun.succeeded_count == 0
    assert rerun.skipped_count == 2
    assert rerun.failed_count == 1
