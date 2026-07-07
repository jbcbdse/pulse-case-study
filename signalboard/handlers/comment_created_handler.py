from __future__ import annotations

import sys

from signalboard.models.events import CommentCreatedEvent
from signalboard.repositories.post_comment_analysis import PostCommentAnalysisRepository
from signalboard.repositories.post_comments import PostCommentRepository
from signalboard.services.comment_analysis_service import CommentAnalysisService


class CommentCreatedHandler:
    BATCH_SIZE = 20

    def __init__(
        self,
        service: CommentAnalysisService,
        comments: PostCommentRepository,
        comment_analysis: PostCommentAnalysisRepository,
    ):
        self._service = service
        self._comments = comments
        self._comment_analysis = comment_analysis

    def handle_batch(self, events: list[CommentCreatedEvent]) -> int:
        return self._service.analyze_batch(events)

    def handle_all_from_db(
        self,
        *,
        batch_size: int = BATCH_SIZE,
        limit: int | None = None,
    ) -> int:
        analyzed = self._comment_analysis.analyzed_ids()
        pending = self._comments.find_unanalyzed(analyzed, limit=limit)
        total = 0

        for i in range(0, len(pending), batch_size):
            batch_docs = pending[i : i + batch_size]
            events = [
                CommentCreatedEvent(
                    comment_id=doc["_id"],
                    post_id=doc["post_id"],
                    user=doc["user"],
                    content=doc["content"],
                    timestamp=doc["timestamp"],
                )
                for doc in batch_docs
            ]
            total += self.handle_batch(events)
            print(
                f"  Analyzed comments {min(i + batch_size, len(pending))}/{len(pending)}",
                file=sys.stderr,
            )

        return total
