from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_optional_admin
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.models.academic import AdminUser
from app.schemas.auth import AdminLoginRequest, AdminLoginResponse, AdminUserOut
from app.services.rate_limiter import admin_login_limiter, extract_client_ip

router = APIRouter(prefix="/api/admin/auth", tags=["admin-auth"])


@router.post("/login", response_model=AdminLoginResponse)
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AdminLoginResponse:
    """Authenticate an admin user and set an HTTP-only session cookie."""
    settings = get_settings()
    email = payload.email.strip().lower()
    client_ip = extract_client_ip(request)
    ip_key = f"login_ip:{client_ip}"
    email_key = f"login_email:{email}"

    limit = settings.login_rate_limit_attempts
    window = settings.login_rate_limit_window_seconds
    throttle_msg = "Too many failed login attempts. Please try again later."

    admin_login_limiter.assert_not_limited(
        ip_key, limit=limit, detail=throttle_msg, window_seconds=window
    )
    admin_login_limiter.assert_not_limited(
        email_key, limit=limit, detail=throttle_msg, window_seconds=window
    )

    admin = db.scalar(select(AdminUser).where(AdminUser.email == email))
    if not admin or not admin.is_active or not verify_password(payload.password, admin.password_hash):
        admin_login_limiter.record_hit(
            ip_key, limit_for_eviction=limit, window_seconds=window
        )
        admin_login_limiter.record_hit(
            email_key, limit_for_eviction=limit, window_seconds=window
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    admin_login_limiter.clear_key(email_key)
    token = create_access_token(str(admin.id), token_version=admin.token_version)
    response.set_cookie(
        key=settings.admin_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
        max_age=settings.jwt_expire_minutes * 60,
    )
    return AdminLoginResponse(
        access_token=token,
        admin=AdminUserOut.model_validate(admin),
    )


@router.post("/logout")
def admin_logout(
    response: Response,
    db: Session = Depends(get_db),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> dict[str, str]:
    """Revoke all existing sessions for the authenticated admin via token_version and clear cookie."""
    if current_admin is not None:
        current_admin.token_version += 1
        db.commit()

    settings = get_settings()
    response.delete_cookie(
        key=settings.admin_cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=AdminUserOut)
def admin_me(current_admin: AdminUser = Depends(get_current_admin)) -> AdminUserOut:
    """Return the currently authenticated admin user."""
    return AdminUserOut.model_validate(current_admin)
