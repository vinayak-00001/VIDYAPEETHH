import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.academic import AdminUser
from app.services.ai_providers import AiAnswerProvider, build_ai_provider
from app.services.storage import LocalDiskStorage, StorageBackend, SupabaseStorage

bearer_scheme = HTTPBearer(auto_error=False)


def get_storage() -> StorageBackend:
    """Provide the configured storage backend (local disk for dev/tests or private Supabase buckets)."""
    settings = get_settings()
    settings.validate_storage_configuration()
    if settings.storage_backend == "supabase":
        return SupabaseStorage(
            supabase_url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
            papers_bucket=settings.supabase_papers_bucket,
            syllabi_bucket=settings.supabase_syllabi_bucket,
        )
    return LocalDiskStorage(settings.storage_path)


def get_ai_provider() -> AiAnswerProvider:
    """Provide the configured AI answer provider (Gemini free-tier or local Ollama)."""
    settings = get_settings()
    return build_ai_provider(settings)


def _extract_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> str | None:
    if credentials and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    settings = get_settings()
    return request.cookies.get(settings.admin_cookie_name)


def get_current_admin(
    request: Request,
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AdminUser:
    """Authenticate an authorised administrator from Bearer token or HTTP-only cookie."""
    token = _extract_token(request, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
        )

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired admin token.",
        )

    try:
        admin_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin token subject.",
        ) from exc

    admin = db.scalar(
        select(AdminUser).where(AdminUser.id == admin_id, AdminUser.is_active.is_(True))
    )
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin account not found or inactive.",
        )
    if payload.get("tv") != admin.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin token has been revoked.",
        )
    return admin


def get_optional_admin(
    request: Request,
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AdminUser | None:
    """Return authenticated admin if present, otherwise None for guest student access."""
    token = _extract_token(request, credentials)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    try:
        admin_id = uuid.UUID(str(payload["sub"]))
    except ValueError:
        return None
    admin = db.scalar(
        select(AdminUser).where(AdminUser.id == admin_id, AdminUser.is_active.is_(True))
    )
    if not admin or payload.get("tv") != admin.token_version:
        return None
    return admin
