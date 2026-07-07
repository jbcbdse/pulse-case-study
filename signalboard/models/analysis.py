from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class PostIntent(StrEnum):
    INFORMATIONAL = "informational"
    ANECDOTAL = "anecdotal"
    DISCUSSION = "discussion"
    QUESTION = "question"
    INSTRUCTIONAL = "instructional"
    MISC = "misc"


@dataclass
class ExtractedTopic:
    name: str
    relevance: float
    description: str
    parent_hint: str | None = None


@dataclass
class PostAnalysisResult:
    post_id: int
    fact_density: float
    intent: PostIntent
    authorship_quality: float
    vector: list[float]
    topics: list[tuple[int, float]] = field(default_factory=list)


@dataclass
class CommentSentimentResult:
    comment_id: int
    sentiment: float
