from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class RankedTopic:
    topic_id: int
    topic_name: str
    post_count: int
    trend_score: float
    rank: int


@dataclass(frozen=True)
class TrendFeedPost:
    post_id: int
    title: str
    user: str
    relevance: float
    comment_total: int
    score: float


@dataclass(frozen=True)
class TrendTopicLink:
    topic_id: int
    topic_name: str
    url: str


@dataclass
class TrendPost:
    title: str
    content: str
    topics: list[TrendTopicLink] = field(default_factory=list)
    generated_at: datetime = field(default_factory=lambda: datetime.now())

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "content": self.content,
            "topics": [
                {"topic_id": t.topic_id, "topic_name": t.topic_name, "url": t.url}
                for t in self.topics
            ],
            "generated_at": self.generated_at.isoformat(),
        }
