from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from signalboard.loaders.posts_jsonl import load_posts_jsonl
from signalboard.repositories._bulk import UpsertStats
from signalboard.repositories.post_comments import PostCommentRepository
from signalboard.repositories.posts import PostRepository
from signalboard.repositories.topic_trends import TopicTrendRepository
from signalboard.repositories.topics import TopicRepository


@dataclass(frozen=True)
class ImportSummary:
    source_path: Path
    posts_loaded: int
    comments_loaded: int
    skipped_lines: int
    posts_total: int
    post_upsert: UpsertStats
    posts_removed: int
    comments_total: int
    comment_upsert: UpsertStats
    comments_removed: int
    topics_total: int
    topic_trends_total: int


class PostImportService:
    def __init__(
        self,
        posts: PostRepository,
        comments: PostCommentRepository,
        topics: TopicRepository,
        topic_trends: TopicTrendRepository,
    ):
        self._posts = posts
        self._comments = comments
        self._topics = topics
        self._topic_trends = topic_trends

    def ensure_indexes(self) -> None:
        self._posts.ensure_indexes()
        self._comments.ensure_indexes()
        self._topics.ensure_indexes()
        self._topic_trends.ensure_indexes()

    def import_from_jsonl(
        self,
        path: Path,
        *,
        drop: bool = False,
        prune: bool = False,
        batch_size: int = 500,
    ) -> ImportSummary:
        loaded = load_posts_jsonl(path)
        post_ids = [p["_id"] for p in loaded.posts]
        comment_count = sum(len(v) for v in loaded.comments_by_post.values())

        if drop:
            self._posts.drop()
            self._comments.drop()

        self.ensure_indexes()

        post_upsert = self._posts.upsert_many(loaded.posts, batch_size)
        comment_upsert, comments_removed = self._comments.sync_for_posts(
            loaded.comments_by_post, batch_size
        )

        posts_removed = 0
        comments_orphans_removed = 0
        if prune:
            posts_removed = self._posts.delete_except(post_ids)
            comments_orphans_removed = self._comments.delete_for_posts_except(post_ids)

        return ImportSummary(
            source_path=path,
            posts_loaded=len(loaded.posts),
            comments_loaded=comment_count,
            skipped_lines=loaded.skipped_lines,
            posts_total=self._posts.count(),
            post_upsert=post_upsert,
            posts_removed=posts_removed,
            comments_total=self._comments.count(),
            comment_upsert=comment_upsert,
            comments_removed=comments_removed + comments_orphans_removed,
            topics_total=self._topics.count(),
            topic_trends_total=self._topic_trends.count(),
        )
