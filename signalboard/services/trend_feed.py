from __future__ import annotations

from signalboard.models.trends import RankedTopic, TrendFeedPost
from signalboard.repositories.post_analysis import PostAnalysisRepository
from signalboard.repositories.post_analysis_topics import PostAnalysisTopicRepository
from signalboard.repositories.post_comment_analysis import PostCommentAnalysisRepository
from signalboard.repositories.post_comments import PostCommentRepository
from signalboard.repositories.posts import PostRepository


class TrendFeedService:
    def __init__(
        self,
        posts: PostRepository,
        post_analysis: PostAnalysisRepository,
        post_analysis_topics: PostAnalysisTopicRepository,
        post_comments: PostCommentRepository,
        comment_analysis: PostCommentAnalysisRepository,
    ):
        self._posts = posts
        self._post_analysis = post_analysis
        self._post_analysis_topics = post_analysis_topics
        self._post_comments = post_comments
        self._comment_analysis = comment_analysis

    def load_feed_for_topic(
        self,
        topic: RankedTopic,
        *,
        limit: int = 100,
    ) -> list[TrendFeedPost]:
        links = self._post_analysis_topics.find_by_topic(topic.topic_id)
        sentiment_stats = self._comment_analysis.sentiment_stats_by_post()
        analysis_by_post = {a["_id"]: a for a in self._post_analysis.find_all()}

        candidates: list[TrendFeedPost] = []
        for link in links:
            post_id = link["post_id"]
            analysis = analysis_by_post.get(post_id)
            if not analysis or analysis.get("authorship_quality", 0) < 40:
                continue

            stats = sentiment_stats.get(post_id, {})
            total = stats.get("comment_total", 0)
            negative = stats.get("negative_comments", 0)
            if total > 0 and negative / total >= 0.5:
                continue

            post = self._posts.find_by_id(post_id)
            if not post:
                continue

            relevance = link.get("relevance", 0)
            comment_total = len(self._post_comments.find_by_post(post_id))
            score = relevance * 0.5 + min(comment_total / 50.0, 1.0) * 0.5

            candidates.append(
                TrendFeedPost(
                    post_id=post_id,
                    title=post["title"],
                    user=post["user"],
                    relevance=relevance,
                    comment_total=comment_total,
                    score=score,
                )
            )

        candidates.sort(key=lambda p: p.score, reverse=True)
        return candidates[:limit]

    def load_feeds(
        self,
        topics: list[RankedTopic],
        *,
        limit: int = 100,
    ) -> dict[int, list[TrendFeedPost]]:
        return {topic.topic_id: self.load_feed_for_topic(topic, limit=limit) for topic in topics}
