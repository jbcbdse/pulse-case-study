from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import mongomock
import pytest

from signalboard.ai.bedrock import BedrockClient
from signalboard.ai.embeddings import EmbeddingService
from signalboard.repositories.post_analysis import PostAnalysisRepository
from signalboard.repositories.post_analysis_topics import PostAnalysisTopicRepository
from signalboard.repositories.post_comment_analysis import PostCommentAnalysisRepository
from signalboard.repositories.post_comments import PostCommentRepository
from signalboard.repositories.posts import PostRepository
from signalboard.repositories.topics import TopicRepository
from signalboard.services.trend_computation import TrendComputationService


@pytest.fixture
def db():
    client = mongomock.MongoClient()
    return client["test_signalboard"]


@pytest.fixture
def mock_bedrock():
    client = MagicMock(spec=BedrockClient)
    client.supports_tools = True
    return client


@pytest.fixture
def mock_embeddings():
    emb = MagicMock(spec=EmbeddingService)
    emb.embed.return_value = [0.1, 0.2, 0.3, 0.4]
    return emb


def seed_trend_data(db):
    now = datetime.now(timezone.utc)
    posts = PostRepository(db)
    comments = PostCommentRepository(db)
    analysis = PostAnalysisRepository(db)
    links = PostAnalysisTopicRepository(db)
    topics = TopicRepository(db)

    posts._collection.insert_many(
        [
            {
                "_id": 1,
                "user": "user_abc123",
                "title": "AI breakthrough",
                "content": "Facts about LLMs",
                "timestamp": now - timedelta(days=1),
                "views": [
                    {
                        "hour": now - timedelta(hours=12),
                        "view_count": 50,
                        "average_view_time": 30,
                    },
                    {
                        "hour": now - timedelta(hours=36),
                        "view_count": 10,
                        "average_view_time": 20,
                    },
                ],
            },
            {
                "_id": 2,
                "user": "user_def456",
                "title": "Rust systems",
                "content": "Memory safety",
                "timestamp": now - timedelta(days=2),
                "views": [
                    {
                        "hour": now - timedelta(hours=6),
                        "view_count": 30,
                        "average_view_time": 40,
                    }
                ],
            },
            {
                "_id": 3,
                "user": "user_ghi789",
                "title": "More AI",
                "content": "Another LLM post",
                "timestamp": now - timedelta(days=1),
                "views": [],
            },
            {
                "_id": 4,
                "user": "user_jkl012",
                "title": "Rust async",
                "content": "Tokio runtime",
                "timestamp": now - timedelta(days=1),
                "views": [],
            },
        ]
    )

    comments._collection.insert_many(
        [
            {
                "_id": 101,
                "post_id": 1,
                "user": "user_x",
                "content": "Great",
                "timestamp": now - timedelta(hours=2),
            },
            {
                "_id": 102,
                "post_id": 2,
                "user": "user_y",
                "content": "Nice",
                "timestamp": now - timedelta(hours=3),
            },
            {
                "_id": 103,
                "post_id": 3,
                "user": "user_z",
                "content": "Cool",
                "timestamp": now - timedelta(hours=1),
            },
        ]
    )

    for post_id, quality in [(1, 80), (2, 70), (3, 75), (4, 72)]:
        analysis.upsert(
            post_id,
            fact_density=60,
            intent="informational",
            authorship_quality=quality,
            vector=[0.1, 0.2],
        )

    topics._collection.insert_many(
        [
            {
                "_id": 1,
                "name": "ai",
                "description": "AI",
                "embedding_text": "llm neural",
                "vector": [0.9, 0.1],
                "parent_id": None,
            },
            {
                "_id": 2,
                "name": "rust",
                "description": "Rust",
                "embedding_text": "memory safety",
                "vector": [0.1, 0.9],
                "parent_id": None,
            },
        ]
    )

    links.upsert_link(1, 1, 0.9)
    links.upsert_link(2, 2, 0.8)
    links.upsert_link(3, 1, 0.85)
    links.upsert_link(4, 2, 0.75)

    comment_analysis = PostCommentAnalysisRepository(db)
    comment_analysis.upsert(101, 1, 50)
    comment_analysis.upsert(102, 2, 30)
    comment_analysis.upsert(103, 3, 10)

    return now
