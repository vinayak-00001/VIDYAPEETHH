from collections import defaultdict
from datetime import UTC, datetime, timedelta
import hashlib

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.academic import AiGeneratedAnswer, AnalyticsEvent
from app.schemas.analytics import (
    AdminAnalyticsSummary,
    EntityTrafficStat,
    TrafficWindowStats,
)


def compute_anonymized_visitor_hash(request: Request) -> str:
    """Create a one-way salted hash from client IP + User-Agent (never storing raw PII)."""
    settings = get_settings()
    forwarded = request.headers.get("x-forwarded-for")
    client_ip = (
        forwarded.split(",")[0].strip()
        if forwarded
        else (request.client.host if request.client else "unknown")
    )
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


def build_admin_analytics_summary(db: Session) -> AdminAnalyticsSummary:
    """Compute genuine deterministic traffic, visitor, and AI cache statistics."""
    now = datetime.now(UTC)
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    events = list(db.scalars(select(AnalyticsEvent)).all())

    view_event_types = {"page_view", "subject_view", "topic_view", "paper_view"}
    total_page_views = sum(1 for e in events if e.event_type in view_event_types)

    visitor_days: dict[str, set[str]] = defaultdict(set)
    for e in events:
        if e.visitor_hash:
            day_str = e.created_at.astimezone(UTC).strftime("%Y-%m-%d")
            visitor_days[e.visitor_hash].add(day_str)

    estimated_unique_visitors = len(visitor_days)
    total_visits = sum(len(days) for days in visitor_days.values())
    new_visitors = sum(1 for days in visitor_days.values() if len(days) == 1)
    returning_visitors = sum(1 for days in visitor_days.values() if len(days) > 1)

    def _aware(dt: datetime) -> datetime:
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)

    daily_events = sum(1 for e in events if _aware(e.created_at) >= day_ago)
    weekly_events = sum(1 for e in events if _aware(e.created_at) >= week_ago)
    monthly_events = sum(1 for e in events if _aware(e.created_at) >= month_ago)

    subject_views: dict[str, int] = defaultdict(int)
    topic_views: dict[str, int] = defaultdict(int)
    paper_views: dict[str, int] = defaultdict(int)
    paper_downloads: dict[str, int] = defaultdict(int)

    for e in events:
        if not e.entity_id:
            continue
        if e.event_type == "subject_view":
            subject_views[e.entity_id] += 1
        elif e.event_type == "topic_view":
            topic_views[e.entity_id] += 1
        elif e.event_type == "paper_view":
            paper_views[e.entity_id] += 1
        elif e.event_type == "paper_download":
            paper_downloads[e.entity_id] += 1

    top_subjects = [
        EntityTrafficStat(entity_id=k, views=v)
        for k, v in sorted(subject_views.items(), key=lambda kv: kv[1], reverse=True)[:10]
    ]
    top_topics = [
        EntityTrafficStat(entity_id=k, views=v)
        for k, v in sorted(topic_views.items(), key=lambda kv: kv[1], reverse=True)[:10]
    ]

    all_paper_ids = set(paper_views.keys()) | set(paper_downloads.keys())
    top_papers = sorted(
        [
            EntityTrafficStat(
                entity_id=pid,
                views=paper_views.get(pid, 0),
                downloads=paper_downloads.get(pid, 0),
            )
            for pid in all_paper_ids
        ],
        key=lambda item: (item.views + item.downloads, item.downloads),
        reverse=True,
    )[:10]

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
