import logging
import os

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.api.routes_academic import router as academic_router
from app.api.routes_analytics import router as analytics_router
from app.api.routes_answers import router as answers_router
from app.api.routes_auth import router as auth_router
from app.api.routes_health import router as health_router
from app.api.routes_mapping import router as mapping_router
from app.api.routes_papers import router as papers_router
from app.api.routes_questions import router as questions_router
from app.api.routes_search import router as search_router
from app.core.config import Settings, get_settings

logger = logging.getLogger("vidyapeethh.api")


def _resolve_trusted_hosts(settings: Settings) -> list[str] | None:
    if settings.allowed_host_list:
        if "*" in settings.allowed_host_list:
            return None
        return settings.allowed_host_list
    if settings.is_production:
        hosts = ["*.onrender.com", "localhost", "127.0.0.1", "testserver"]
        render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
        if render_host and render_host not in hosts:
            hosts.append(render_host)
        return hosts
    return None


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the Vidyapeethh FastAPI application."""
    settings = settings_override or get_settings()
    settings.validate_production_security()

    is_prod = settings.is_production
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Stage 1 API for Vidyapeethh (MAKAUT B.Tech PYQ & Syllabus Platform).",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")

        if is_prod:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )

        is_dev_docs = not is_prod and path in {"/docs", "/redoc", "/openapi.json"}
        is_inline_paper_pdf = (
            path.startswith("/api/papers/")
            and path.endswith("/pdf")
            and request.query_params.get("download", "").lower() != "true"
        )

        if is_inline_paper_pdf:
            ancestors = " ".join(["'self'", *settings.cors_origin_list])
            response.headers.setdefault(
                "Content-Security-Policy", f"frame-ancestors {ancestors}"
            )
        elif not is_dev_docs:
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault(
                "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
            )

        if path.startswith("/api/admin/"):
            response.headers.setdefault("Cache-Control", "no-store")

        return response

    trusted_hosts = _resolve_trusted_hosts(settings)
    if trusted_hosts:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled error during %s %s (%s)",
            request.method,
            request.url.path,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred."},
        )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(academic_router)
    app.include_router(papers_router)
    app.include_router(questions_router)
    app.include_router(mapping_router)
    app.include_router(search_router)
    app.include_router(answers_router)
    app.include_router(analytics_router)

    return app


app = create_app()
