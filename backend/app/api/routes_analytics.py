from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_optional_admin
from app.core.database import get_db
from app.models.academic import AdminUser
from app.schemas.analytics import AdminAnalyticsSummary, AnalyticsEventCreate
from app.services.analytics import build_admin_analytics_summary, record_analytics_event

router = APIRouter(tags=["analytics"])


@router.post("/api/analytics/events", status_code=status.HTTP_202_ACCEPTED)
def ingest_analytics_event(
    payload: AnalyticsEventCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> dict[str, str]:
    """Record a privacy-conscious usage event for guest student traffic."""
    if not current_admin:
        record_analytics_event(
            db=db,
            request=request,
            event_type=payload.event_type,
            entity_type=payload.entity_type,
            entity_id=payload.entity_id,
        )
    return {"status": "recorded"}


@router.get("/api/admin/analytics/summary", response_model=AdminAnalyticsSummary)
def get_private_admin_analytics(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> AdminAnalyticsSummary:
    """Return private website usage analytics for authorised administrators only."""
    return build_admin_analytics_summary(db)
