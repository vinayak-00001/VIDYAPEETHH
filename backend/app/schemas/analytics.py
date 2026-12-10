from pydantic import BaseModel, Field


class AnalyticsEventCreate(BaseModel):
    event_type: str = Field(
        pattern="^(page_view|subject_view|topic_view|paper_view|paper_download)$"
    )
    entity_type: str | None = Field(default=None, max_length=32)
    entity_id: str | None = Field(default=None, max_length=64)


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
