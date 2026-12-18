from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
import hashlib
import logging

from fastapi import BackgroundTasks, Request
from sqlalchemy import Engine, case, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.academic import AiGeneratedAnswer, AnalyticsEvent
from app.schemas.analytics import (
    AdminAnalyticsSummary,
    EntityTrafficStat,
    TrafficWindowStats,
)
from app.services.rate_limiter import extract_client_ip

logger = logging.getLogger("vidyapeethh.analytics")
VIEW_EVENT_TYPES = ("page_view", "subject_view", "topic_view", "paper_view")


def compute_anonymized_visitor_hash(request: Request) -> str:
    """Create a one-way salted hash from trusted client IP + User-Agent (never storing raw PII)."""
    settings = get_settings()
    client_ip = extract_client_ip(request)
    user_agent = request.headers.get("user-agent", "")
    raw = f"{settings.jwt_secret_key}:{client_ip}:{user_agent}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def record_analytics_event(
    db: Session,
    request: Request,
    event_type: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> AnalyticsEvent:
    """Persist a privacy-conscious usage analytics event."""
    visitor_hash = compute_anonymized_visitor_hash(request)
    event = AnalyticsEvent(
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        visitor_hash=visitor_hash,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def _persist_analytics_events(
    bind: Engine,
    visitor_hash: str,
    events: Sequence[tuple[str, str | None, str | None]],
) -> None:
    """Persist queued analytics events on a dedicated session after response delivery."""
    try:
        with Session(
            bind=bind,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        ) as bg_db:
            bg_db.add_all(
                [
                    AnalyticsEvent(
                        event_type=event_type,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        visitor_hash=visitor_hash,
                    )
                    for event_type, entity_type, entity_id in events
                ]
            )
            bg_db.commit()
    except Exception as exc:
        logger.warning("Background analytics persistence failed (%s).", type(exc).__name__)


def schedule_analytics_events(
    background_tasks: BackgroundTasks,
    db: Session,
    request: Request,
    events: Sequence[tuple[str, str | None, str | None]],
) -> None:
    """Schedule non-blocking analytics writes so read endpoints never wait on DB commits."""
    if not events:
        return
    visitor_hash = compute_anonymized_visitor_hash(request)
    background_tasks.add_task(_persist_analytics_events, db.get_bind(), visitor_hash, list(events))


def build_admin_analytics_summary(db: Session) -> AdminAnalyticsSummary:
    """Compute genuine deterministic traffic, visitor, and AI cache statistics via SQL aggregation."""
    now = datetime.now(UTC)
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    total_page_views = int(
        db.scalar(
            select(func.count(AnalyticsEvent.id)).where(
                AnalyticsEvent.event_type.in_(VIEW_EVENT_TYPES)
            )
        )
        or 0
    )

    daily_events_raw, weekly_events_raw, monthly_events_raw = db.execute(
        select(
            func.coalesce(func.sum(case((AnalyticsEvent.created_at >= day_ago, 1), else_=0)), 0),
            func.coalesce(func.sum(case((AnalyticsEvent.created_at >= week_ago, 1), else_=0)), 0),
            func.coalesce(func.sum(case((AnalyticsEvent.created_at >= month_ago, 1), else_=0)), 0),
        )
    ).one()
    daily_events = int(daily_events_raw or 0)
    weekly_events = int(weekly_events_raw or 0)
    monthly_events = int(monthly_events_raw or 0)

    dialect = db.bind.dialect.name if db.bind is not None else "postgresql"
    utc_day_expr = (
        func.date(func.timezone("UTC", AnalyticsEvent.created_at))
        if dialect == "postgresql"
        else func.date(AnalyticsEvent.created_at)
    )
    visitor_days_subq = (
        select(
            AnalyticsEvent.visitor_hash.label("vh"),
            func.count(func.distinct(utc_day_expr)).label("visit_days"),
        )
        .where(AnalyticsEvent.visitor_hash.is_not(None))
        .group_by(AnalyticsEvent.visitor_hash)
        .subquery()
    )
    est_unique_raw, total_visits_raw, new_vis_raw, ret_vis_raw = db.execute(
        select(
            func.count(visitor_days_subq.c.vh),
            func.coalesce(func.sum(visitor_days_subq.c.visit_days), 0),
            func.coalesce(
                func.sum(case((visitor_days_subq.c.visit_days == 1, 1), else_=0)), 0
            ),
            func.coalesce(
                func.sum(case((visitor_days_subq.c.visit_days > 1, 1), else_=0)), 0
            ),
        )
    ).one()
    estimated_unique_visitors = int(est_unique_raw or 0)
    total_visits = int(total_visits_raw or 0)
    new_visitors = int(new_vis_raw or 0)
    returning_visitors = int(ret_vis_raw or 0)

    subject_rows = db.execute(
        select(
            AnalyticsEvent.entity_id,
            func.count(AnalyticsEvent.id).label("views"),
        )
        .where(
            AnalyticsEvent.event_type == "subject_view",
            AnalyticsEvent.entity_id.is_not(None),
        )
        .group_by(AnalyticsEvent.entity_id)
        .order_by(func.count(AnalyticsEvent.id).desc())
        .limit(10)
    ).all()
    top_subjects = [
        EntityTrafficStat(entity_id=entity_id, views=int(views))
        for entity_id, views in subject_rows
        if entity_id
    ]

    topic_rows = db.execute(
        select(
            AnalyticsEvent.entity_id,
            func.count(AnalyticsEvent.id).label("views"),
        )
        .where(
            AnalyticsEvent.event_type == "topic_view",
            AnalyticsEvent.entity_id.is_not(None),
        )
        .group_by(AnalyticsEvent.entity_id)
        .order_by(func.count(AnalyticsEvent.id).desc())
        .limit(10)
    ).all()
    top_topics = [
        EntityTrafficStat(entity_id=entity_id, views=int(views))
        for entity_id, views in topic_rows
        if entity_id
    ]

    views_expr = func.coalesce(
        func.sum(case((AnalyticsEvent.event_type == "paper_view", 1), else_=0)), 0
    )
    downloads_expr = func.coalesce(
        func.sum(case((AnalyticsEvent.event_type == "paper_download", 1), else_=0)), 0
    )
    paper_rows = db.execute(
        select(
            AnalyticsEvent.entity_id,
            views_expr.label("views"),
            downloads_expr.label("downloads"),
        )
        .where(
            AnalyticsEvent.event_type.in_(("paper_view", "paper_download")),
            AnalyticsEvent.entity_id.is_not(None),
        )
        .group_by(AnalyticsEvent.entity_id)
        .order_by((views_expr + downloads_expr).desc(), downloads_expr.desc())
        .limit(10)
    ).all()
    top_papers = [
        EntityTrafficStat(
            entity_id=entity_id,
            views=int(views or 0),
            downloads=int(downloads or 0),
        )
        for entity_id, views, downloads in paper_rows
        if entity_id
    ]

    ai_status_rows = db.execute(
        select(
            AiGeneratedAnswer.verification_status,
            func.count(AiGeneratedAnswer.id),
        ).group_by(AiGeneratedAnswer.verification_status)
    ).all()
    ai_cache_by_status = {status_val: int(cnt) for status_val, cnt in ai_status_rows}

    return AdminAnalyticsSummary(
        total_page_views=total_page_views,
        total_visits=total_visits,
        estimated_unique_visitors=estimated_unique_visitors,
        new_visitors=new_visitors,
        returning_visitors=returning_visitors,
        traffic=TrafficWindowStats(
            daily_events=daily_events,
            weekly_events=weekly_events,
            monthly_events=monthly_events,
        ),
        top_subjects=top_subjects,
        top_topics=top_topics,
        top_papers=top_papers,
        ai_cache_by_status=ai_cache_by_status,
    )
