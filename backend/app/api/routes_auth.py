from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.models.academic import AdminUser
from app.schemas.auth import AdminLoginRequest, AdminLoginResponse, AdminUserOut

router = APIRouter(prefix="/api/admin/auth", tags=["admin-auth"])


@router.post("/login", response_model=AdminLoginResponse)
def admin_login(
    payload: AdminLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AdminLoginResponse:
    """Authenticate an admin user and set an HTTP-only session cookie."""
    email = payload.email.strip().lower()
    admin = db.scalar(select(AdminUser).where(AdminUser.email == email))
    if not admin or not admin.is_active or not verify_password(payload.password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    settings = get_settings()
    token = create_access_token(str(admin.id))
    response.set_cookie(
        key=settings.admin_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        max_age=settings.jwt_expire_minutes * 60,
    )
    return AdminLoginResponse(
        access_token=token,
        admin=AdminUserOut.model_validate(admin),
    )


@router.post("/logout")
def admin_logout(response: Response) -> dict[str, str]:
    """Clear the admin session cookie."""
    settings = get_settings()
    response.delete_cookie(key=settings.admin_cookie_name, samesite="lax")
    return {"status": "logged_out"}


@router.get("/me", response_model=AdminUserOut)
def admin_me(current_admin: AdminUser = Depends(get_current_admin)) -> AdminUserOut:
    """Return the currently authenticated admin user."""
    return AdminUserOut.model_validate(current_admin)
