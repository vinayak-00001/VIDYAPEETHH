from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the Vidyapeethh FastAPI application."""
    settings = settings_override or get_settings()
    settings.validate_production_security()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Stage 1 API for Vidyapeethh (MAKAUT B.Tech PYQ & Syllabus Platform).",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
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
