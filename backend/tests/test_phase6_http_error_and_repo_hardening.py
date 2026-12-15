from pathlib import Path
import subprocess

from fastapi.testclient import TestClient
import pymupdf

from app.api.deps import get_ai_provider
from app.core.config import Settings
from app.main import create_app
from app.services.ai_providers import AiProviderError
from app.services.pdf_extractor import OcrUnavailableError
from tests.test_analytics_and_rate_limit import _publish_paper_and_question


def _make_prod_app(**overrides):
    params = {
        "_env_file": None,
        "app_env": "production",
        "jwt_secret_key": "xK9#vP2!mN7$qR4@wT8&zB5*cL3^jF6_yH1+dG0=",
        "database_url": "postgresql+psycopg://app:StrongPass!@db.supabase.co:6543/postgres?sslmode=require",
        "cors_origins": "https://vidyapeethh.vercel.app",
    }
    params.update(overrides)
    cfg = Settings(**params)
    return create_app(settings_override=cfg)


def test_public_syllabi_omits_storage_key_while_admin_keeps_it(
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

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), "Module 1: Normalization\n1NF, 2NF, 3NF, BCNF.", fontsize=10)
    syl_bytes = doc.tobytes()
    doc.close()

    up = client.post(
        "/api/admin/subjects/PCC-CS501/syllabi/upload-pdf",
        headers=admin_headers,
        files={"file": ("dbms_syl.pdf", syl_bytes, "application/pdf")},
        data={"version_label": "MAKAUT R23", "effective_year": "2023"},
    )
    assert up.status_code == 201
    assert up.json()["source_pdf_storage_key"].startswith("syllabi/")

    # Public call preserves syllabus topics & version metadata but strips internal storage key
    client.cookies.clear()
    pub_res = client.get("/api/subjects/PCC-CS501/syllabi")
    assert pub_res.status_code == 200
    pub_list = pub_res.json()
    assert len(pub_list) == 1
    assert pub_list[0]["version_label"] == "MAKAUT R23"
    assert len(pub_list[0]["topics"]) >= 1
    assert pub_list[0]["source_pdf_storage_key"] is None

    # Authenticated admin still receives storage key so Source PDF preview button stays active
    admin_res = client.get("/api/subjects/PCC-CS501/syllabi", headers=admin_headers)
    assert admin_res.status_code == 200
    assert admin_res.json()[0]["source_pdf_storage_key"].startswith("syllabi/")


def test_error_responses_sanitize_internal_exceptions_and_ai_upstream_errors(
    client: TestClient, admin_headers: dict[str, str], monkeypatch
) -> None:
    paper_id, q_id = _publish_paper_and_question(client, admin_headers)

    class _ExplodingAiProvider:
        provider_name = "gemini"
        model_name = "gemini-test"

        def generate_answer(self, **_kwargs):
            raise AiProviderError("SENSITIVE_UPSTREAM_BODY_INTERNAL_TRACE")

    from app.main import app

    app.dependency_overrides[get_ai_provider] = lambda: _ExplodingAiProvider()
    client.cookies.clear()
    ai_err = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 5})
    assert ai_err.status_code == 503
    assert "SENSITIVE_UPSTREAM_BODY" not in ai_err.text
    assert ai_err.json()["detail"] == "AI answer service is temporarily unavailable."

    # Simulate unexpected extraction RuntimeError & OcrUnavailableError
    def _boom_extract(*_args, **_kwargs):
        raise RuntimeError("/internal/secret/path/file.pdf leaked")

    monkeypatch.setattr("app.api.routes_questions.extract_pdf_pages", _boom_extract)
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 60), "Q1. Test [2]", fontsize=10)
    up2 = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("fresh.pdf", doc.tobytes(), "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "5",
            "subject_code": "PCC-CS501",
            "subject_name": "DBMS",
            "exam_type": "End Sem",
            "exam_year": "2024",
        },
    )
    doc.close()
    assert up2.status_code == 201
    fresh_id = up2.json()["id"]

    ext500 = client.post(f"/api/admin/papers/{fresh_id}/extract", headers=admin_headers)
    assert ext500.status_code == 500
    assert "/internal/secret/path" not in ext500.text
    assert ext500.json()["detail"] == "Failed to extract questions from PDF."

    def _ocr_down(*_args, **_kwargs):
        raise OcrUnavailableError("/usr/local/bin/tesseract missing")

    monkeypatch.setattr("app.api.routes_questions.extract_pdf_pages", _ocr_down)
    ext503 = client.post(f"/api/admin/papers/{fresh_id}/extract", headers=admin_headers)
    assert ext503.status_code == 503
    assert "/usr/local/bin" not in ext503.text
    assert ext503.json()["detail"] == "Document OCR service is temporarily unavailable."


def test_production_disables_openapi_docs_and_enforces_trusted_hosts_cors_and_headers(
    client: TestClient,
) -> None:
    # Development keeps /docs & /openapi.json accessible
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200

    # Production disables Swagger/ReDoc/OpenAPI
    prod_app = _make_prod_app(allowed_hosts="api.vidyapeethh.in,*.onrender.com,testserver")

    @prod_app.get("/_test_unhandled")
    def _boom():
        raise RuntimeError("INTERNAL_DB_CREDENTIALS_STRING")

    with TestClient(prod_app, raise_server_exceptions=False) as prod_client:
        assert prod_client.get("/docs").status_code == 404
        assert prod_client.get("/redoc").status_code == 404
        assert prod_client.get("/openapi.json").status_code == 404

        # Unhandled exception sanitized by global handler
        unhandled = prod_client.get("/_test_unhandled")
        assert unhandled.status_code == 500
        assert "INTERNAL_DB_CREDENTIALS_STRING" not in unhandled.text
        assert unhandled.json()["detail"] == "An internal server error occurred."

        # TrustedHostMiddleware allows valid host and rejects spoofed Host header
        ok_cors = prod_client.options(
            "/api/branches",
            headers={
                "Host": "api.vidyapeethh.in",
                "Origin": "https://vidyapeethh.vercel.app",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            },
        )
        assert ok_cors.status_code == 200
        assert ok_cors.headers.get("access-control-allow-origin") == "https://vidyapeethh.vercel.app"
        assert ok_cors.headers.get("strict-transport-security", "").startswith("max-age=")
        assert ok_cors.headers.get("x-content-type-options") == "nosniff"
        assert ok_cors.headers.get("x-frame-options") == "DENY"

        # Disallowed header rejected by restricted CORS policy
        bad_header_cors = prod_client.options(
            "/api/branches",
            headers={
                "Host": "api.vidyapeethh.in",
                "Origin": "https://vidyapeethh.vercel.app",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "X-Custom-Evil-Header",
            },
        )
        assert bad_header_cors.status_code == 400

        # Spoofed Host header blocked by TrustedHostMiddleware
        bad_host = prod_client.get(
            "/api/branches", headers={"Host": "evil-attacker.example.com"}
        )
        assert bad_host.status_code == 400


def test_pdf_framing_headers_allow_configured_frontend_iframe_and_admin_no_store(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    paper_id, _ = _publish_paper_and_question(client, admin_headers)
    admin_resp = client.get("/api/admin/papers", headers=admin_headers)
    assert admin_resp.status_code == 200
    assert "no-store" in admin_resp.headers.get("cache-control", "")
    assert admin_resp.headers.get("x-frame-options") == "DENY"

    # Inline published PDF allows configured frontend frame ancestor without X-Frame-Options: DENY conflict
    client.cookies.clear()
    pdf_inline = client.get(f"/api/papers/{paper_id}/pdf")
    assert pdf_inline.status_code == 200
    assert pdf_inline.headers.get("x-content-type-options") == "nosniff"
    assert "x-frame-options" not in pdf_inline.headers
    csp = pdf_inline.headers.get("content-security-policy", "")
    assert "frame-ancestors 'self' http://localhost:3000" in csp


def test_repo_gitignore_and_pinned_requirements_hygiene() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    req_lines = [
        line.strip()
        for line in (repo_root / "backend" / "requirements.txt").read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert len(req_lines) == 15
    assert all("==" in line and ">=" not in line for line in req_lines)
    req_joined = "\n".join(req_lines).lower()
    assert "pytest" not in req_joined
    assert "pip-audit" not in req_joined

    dev_lines = [
        line.strip()
        for line in (repo_root / "backend" / "requirements-dev.txt").read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert "-r requirements.txt" in dev_lines
    assert any(l.startswith("pytest==") for l in dev_lines)
    assert any(l.startswith("pip-audit==") for l in dev_lines)

    lock_text = (repo_root / "backend" / "requirements.lock").read_text()
    lock_pkgs = {
        line.split("==", 1)[0].strip().lower()
        for line in lock_text.splitlines()
        if line.strip() and not line.strip().startswith("#") and "==" in line
    }
    assert {"fastapi", "uvicorn", "sqlalchemy", "alembic", "psycopg", "pyjwt", "pymupdf"}.issubset(
        lock_pkgs
    )
    assert lock_pkgs.isdisjoint(
        {"pytest", "pip-audit", "pluggy", "iniconfig", "cyclonedx-python-lib", "rich"}
    )

    py_ver = (repo_root / ".python-version").read_text().strip()
    assert py_ver == "3.14.10"

    # Verify frontend/src/lib is NOT ignored while secrets/uploads/dumps ARE ignored
    chk_lib = subprocess.run(
        ["git", "check-ignore", "frontend/src/lib/api.ts"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
    )
    assert chk_lib.returncode == 1  # Not ignored

    for sensitive_sample in (
        "backend/.env.production",
        "backend/uploads/papers/test.pdf",
        "backup.dump",
        "export.sql",
    ):
        chk_sec = subprocess.run(
            ["git", "check-ignore", sensitive_sample],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
        )
        assert chk_sec.returncode == 0, f"{sensitive_sample} must be ignored by .gitignore"
