from __future__ import annotations

from signalboard.models.events import CommentCreatedEvent
from signalboard.repositories.post_comment_analysis import PostCommentAnalysisRepository
from signalboard.services.analyzers.comment_sentiment_analyzer import CommentSentimentAnalyzer


class CommentAnalysisService:
    def __init__(
        self,
        comment_analysis: PostCommentAnalysisRepository,
        sentiment: CommentSentimentAnalyzer,
    ):
        self._comment_analysis = comment_analysis
        self._sentiment = sentiment

    def analyze_batch(self, comments: list[CommentCreatedEvent]) -> int:
        if not comments:
            return 0

        results = self._sentiment.analyze_batch(comments)
        docs = [
            {
                "_id": r.comment_id,
                "comment_id": r.comment_id,
                "post_id": next(c.post_id for c in comments if c.comment_id == r.comment_id),
                "sentiment": r.sentiment,
            }
            for r in results
        ]
        self._comment_analysis.bulk_upsert(docs)
        return len(results)
