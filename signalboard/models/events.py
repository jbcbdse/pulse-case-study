from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class PostCreatedEvent:
    post_id: int


@dataclass(frozen=True)
class CommentCreatedEvent:
    comment_id: int
    post_id: int
    user: str
    content: str
    timestamp: datetime
