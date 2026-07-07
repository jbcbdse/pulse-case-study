from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from signalboard.models.trends import RankedTopic
from signalboard.repositories.post_analysis import PostAnalysisRepository
from signalboard.repositories.post_analysis_topics import PostAnalysisTopicRepository
from signalboard.repositories.post_comment_analysis import PostCommentAnalysisRepository
from signalboard.repositories.post_comments import PostCommentRepository
from signalboard.repositories.posts import PostRepository
from signalboard.repositories.topics import TopicRepository


def _percent_rank(values: list[float]) -> list[float]:
    if not values:
        return []
    indexed = sorted(enumerate(values), key=lambda x: x[1])
    ranks = [0.0] * len(values)
    n = len(values)
    for rank_pos, (idx, _) in enumerate(indexed):
        ranks[idx] = rank_pos / max(n - 1, 1)
    return ranks


class TrendComputationService:
    WEIGHTS = {
        "quality": 0.20,
        "comments": 0.15,
        "comment_freq": 0.15,
        "comment_trend": 0.15,
        "views": 0.15,
        "view_trend": 0.20,
    }

    def __init__(
        self,
        posts: PostRepository,
        post_comments: PostCommentRepository,
        post_analysis: PostAnalysisRepository,
        post_analysis_topics: PostAnalysisTopicRepository,
        comment_analysis: PostCommentAnalysisRepository,
        topics: TopicRepository,
    ):
        self._posts = posts
        self._post_comments = post_comments
        self._post_analysis = post_analysis
        self._post_analysis_topics = post_analysis_topics
        self._comment_analysis = comment_analysis
        self._topics = topics

    def compute_top_topics(
        self,
        *,
        as_of: datetime | None = None,
        limit: int = 10,
    ) -> list[RankedTopic]:
        as_of = as_of or datetime.now(timezone.utc)
        lookback = timedelta(days=7)
        recent_window = timedelta(hours=24)
        prior_window = timedelta(hours=24)

        sentiment_by_post = self._comment_analysis.sentiment_stats_by_post()
        comment_stats = self._comment_counts(as_of, lookback, recent_window, prior_window)
        view_stats = self._view_stats(as_of, lookback, recent_window, prior_window)

        eligible = self._eligible_posts(sentiment_by_post)
        post_scores = self._post_topic_scores(
            eligible, comment_stats, view_stats, sentiment_by_post
        )
        rollups = self._topic_rollups(post_scores)
        if not rollups:
            return []

        return self._rank_topics(rollups, limit=limit)

    def _comment_counts(
        self,
        as_of: datetime,
        lookback: timedelta,
        recent_window: timedelta,
        prior_window: timedelta,
    ) -> dict[int, dict]:
        cutoff = as_of - lookback
        recent_start = as_of - recent_window
        prior_start = as_of - prior_window * 2
        prior_end = as_of - prior_window

        stats: dict[int, dict] = defaultdict(
            lambda: {"comment_total": 0, "comments_recent": 0, "comments_prior": 0}
        )
        for doc in self._post_comments.find_all():
            ts = doc["timestamp"]
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts < cutoff:
                continue
            post_id = doc["post_id"]
            stats[post_id]["comment_total"] += 1
            if ts >= recent_start:
                stats[post_id]["comments_recent"] += 1
            if prior_start <= ts < prior_end:
                stats[post_id]["comments_prior"] += 1
        return dict(stats)

    def _view_stats(
        self,
        as_of: datetime,
        lookback: timedelta,
        recent_window: timedelta,
        prior_window: timedelta,
    ) -> dict[int, dict]:
        recent_start = as_of - recent_window
        prior_start = as_of - prior_window * 2
        prior_end = as_of - prior_window
        cutoff = as_of - lookback

        stats: dict[int, dict] = defaultdict(
            lambda: {"views_total": 0, "views_recent": 0, "views_prior": 0}
        )
        for post in self._posts.find_all_ids():
            doc = self._posts.find_by_id(post)
            if not doc:
                continue
            for view in doc.get("views", []):
                hour = view["hour"]
                if hour.tzinfo is None:
                    hour = hour.replace(tzinfo=timezone.utc)
                if hour < cutoff:
                    continue
                count = view.get("view_count", 0)
                stats[post]["views_total"] += count
                if hour >= recent_start:
                    stats[post]["views_recent"] += count
                if prior_start <= hour < prior_end:
                    stats[post]["views_prior"] += count
        return dict(stats)

    def _eligible_posts(self, sentiment_by_post: dict[int, dict]) -> set[int]:
        eligible: set[int] = set()
        for analysis in self._post_analysis.find_all():
            if analysis.get("authorship_quality", 0) < 40:
                continue
            post_id = analysis["_id"]
            stats = sentiment_by_post.get(post_id, {})
            total = stats.get("comment_total", 0)
            negative = stats.get("negative_comments", 0)
            if total == 0 or negative / total < 0.5:
                eligible.add(post_id)
        return eligible

    def _post_topic_scores(
        self,
        eligible: set[int],
        comment_stats: dict[int, dict],
        view_stats: dict[int, dict],
        sentiment_by_post: dict[int, dict],
    ) -> list[dict]:
        analysis_by_post = {a["_id"]: a for a in self._post_analysis.find_all()}
        rows: list[dict] = []

        for link in self._post_analysis_topics.find_all():
            post_id = link["post_id"]
            if post_id not in eligible:
                continue
            relevance = link.get("relevance", 0)
            if relevance < 0.30:
                continue

            analysis = analysis_by_post.get(post_id)
            if not analysis:
                continue

            quality_score = (
                analysis.get("authorship_quality", 0) / 100.0 * 0.65
                + analysis.get("fact_density", 0) / 100.0 * 0.35
            )
            comments = comment_stats.get(post_id, {})
            views = view_stats.get(post_id, {})
            comment_trend = max(
                comments.get("comments_recent", 0) - comments.get("comments_prior", 0), 0
            )
            view_trend = max(views.get("views_recent", 0) - views.get("views_prior", 0), 0)
            comment_freq = comments.get("comments_recent", 0) / 24.0

            rows.append(
                {
                    "topic_id": link["topic_id"],
                    "post_id": post_id,
                    "relevance": relevance,
                    "quality_score": quality_score,
                    "comment_total": comments.get("comment_total", 0),
                    "comment_frequency": comment_freq,
                    "comment_trend": comment_trend,
                    "views_total": views.get("views_total", 0),
                    "view_trend": view_trend,
                }
            )
        return rows

    def _topic_rollups(self, rows: list[dict]) -> list[dict]:
        by_topic: dict[int, list[dict]] = defaultdict(list)
        for row in rows:
            by_topic[row["topic_id"]].append(row)

        rollups: list[dict] = []
        for topic_id, group in by_topic.items():
            posts = {r["post_id"] for r in group}
            if len(posts) < 2:
                continue

            total_rel = sum(r["relevance"] for r in group)
            if total_rel == 0:
                continue

            def weighted(field: str) -> float:
                return sum(r["relevance"] * r[field] for r in group) / total_rel

            rollups.append(
                {
                    "topic_id": topic_id,
                    "post_count": len(posts),
                    "avg_quality": weighted("quality_score"),
                    "avg_comments": weighted("comment_total"),
                    "avg_comment_frequency": weighted("comment_frequency"),
                    "avg_comment_trend": weighted("comment_trend"),
                    "avg_views": weighted("views_total"),
                    "avg_view_trend": weighted("view_trend"),
                }
            )
        return rollups

    def _rank_topics(self, rollups: list[dict], *, limit: int) -> list[RankedTopic]:
        qualities = [r["avg_quality"] for r in rollups]
        comments = [r["avg_comments"] for r in rollups]
        comment_freqs = [r["avg_comment_frequency"] for r in rollups]
        comment_trends = [r["avg_comment_trend"] for r in rollups]
        views = [r["avg_views"] for r in rollups]
        view_trends = [r["avg_view_trend"] for r in rollups]

        quality_pct = _percent_rank(qualities)
        comments_pct = _percent_rank(comments)
        comment_freq_pct = _percent_rank(comment_freqs)
        comment_trend_pct = _percent_rank(comment_trends)
        views_pct = _percent_rank(views)
        view_trend_pct = _percent_rank(view_trends)

        scored: list[tuple[float, dict]] = []
        for i, rollup in enumerate(rollups):
            trend_score = (
                self.WEIGHTS["quality"] * quality_pct[i]
                + self.WEIGHTS["comments"] * comments_pct[i]
                + self.WEIGHTS["comment_freq"] * comment_freq_pct[i]
                + self.WEIGHTS["comment_trend"] * comment_trend_pct[i]
                + self.WEIGHTS["views"] * views_pct[i]
                + self.WEIGHTS["view_trend"] * view_trend_pct[i]
            ) * 100
            scored.append((trend_score, rollup))

        scored.sort(key=lambda x: x[0], reverse=True)
        results: list[RankedTopic] = []
        for rank, (score, rollup) in enumerate(scored[:limit], 1):
            topic = self._topics.find_by_id(rollup["topic_id"])
            name = topic["name"] if topic else str(rollup["topic_id"])
            results.append(
                RankedTopic(
                    topic_id=rollup["topic_id"],
                    topic_name=name,
                    post_count=rollup["post_count"],
                    trend_score=round(score, 2),
                    rank=rank,
                )
            )
        return results
