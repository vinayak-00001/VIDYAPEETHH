import re

from pydantic import BaseModel, Field, field_validator

_ENTITY_TYPE_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$", re.ASCII)
_ENTITY_ID_RE = re.compile(r"^[A-Za-z0-9/_.: -]{1,64}$", re.ASCII)


class AnalyticsEventCreate(BaseModel):
    event_type: str = Field(
        pattern="^(page_view|subject_view|topic_view|paper_view|paper_download)$"
    )
    entity_type: str | None = Field(default=None, max_length=32)
    entity_id: str | None = Field(default=None, max_length=64)

    @field_validator("entity_type", mode="before")
    @classmethod
    def _validate_entity_type(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip().lower()
        if not cleaned:
            return None
        if not _ENTITY_TYPE_RE.fullmatch(cleaned):
            raise ValueError("Invalid entity_type format.")
        return cleaned

    @field_validator("entity_id", mode="before")
    @classmethod
    def _validate_entity_id(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned:
            return None
        if ".." in cleaned or not _ENTITY_ID_RE.fullmatch(cleaned):
            raise ValueError("Invalid entity_id format.")
        return cleaned


class EntityTrafficStat(BaseModel):
    entity_id: str
    views: int
    downloads: int = 0


class TrafficWindowStats(BaseModel):
    daily_events: int
    weekly_events: int
    monthly_events: int


class AdminAnalyticsSummary(BaseModel):
    total_page_views: int
    total_visits: int
    estimated_unique_visitors: int
    new_visitors: int
    returning_visitors: int
    traffic: TrafficWindowStats
    top_subjects: list[EntityTrafficStat]
    top_topics: list[EntityTrafficStat]
    top_papers: list[EntityTrafficStat]
    ai_cache_by_status: dict[str, int]
