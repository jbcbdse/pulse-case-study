from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from signalboard.ai.bedrock import BedrockClient
from signalboard.ai.embeddings import EmbeddingService
from signalboard.db.connection import DatabaseConnection
from signalboard.handlers.comment_created_handler import CommentCreatedHandler
from signalboard.handlers.post_created_handler import PostCreatedHandler
from signalboard.repositories import (
    PostAnalysisRepository,
    PostAnalysisTopicRepository,
    PostCommentAnalysisRepository,
    PostCommentRepository,
    PostRepository,
    TopicRepository,
    TopicTrendRepository,
)
from signalboard.services.analyzers.comment_sentiment_analyzer import CommentSentimentAnalyzer
from signalboard.services.analyzers.post_authorship_quality_analyzer import (
    PostAuthorshipQualityAnalyzer,
)
from signalboard.services.analyzers.post_density_analyzer import PostDensityAnalyzer
from signalboard.services.analyzers.post_intent_analyzer import PostIntentAnalyzer
from signalboard.services.analyzers.post_topic_analyzer import PostTopicAnalyzer
from signalboard.services.analyzers.post_vector_generator import PostVectorGenerator
from signalboard.services.analyzers.topic_embedding_text_generator import TopicEmbeddingTextGenerator
from signalboard.services.comment_analysis_service import CommentAnalysisService
from signalboard.services.post_analysis_orchestrator import PostAnalysisOrchestrator
from signalboard.services.post_import import PostImportService
from signalboard.services.topic_deduplication import TopicDeduplicationService
from signalboard.services.trend_computation import TrendComputationService
from signalboard.services.trend_feed import TrendFeedService
from signalboard.services.trending_post_generator import TrendingPostGeneratorService

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://127.0.0.1:27017/?replicaSet=rs0&directConnection=true",
)
DEFAULT_MONGO_DB = os.getenv("MONGO_DB", "signalboard")


@dataclass
class PulseFeedApp:
    connection: DatabaseConnection
    post_created_handler: PostCreatedHandler
    comment_created_handler: CommentCreatedHandler
    topic_deduplication: TopicDeduplicationService
    trend_computation: TrendComputationService
    trend_feed: TrendFeedService
    trending_post_generator: TrendingPostGeneratorService
    post_analysis: PostAnalysisOrchestrator
    posts: PostRepository
    post_analysis_repo: PostAnalysisRepository
    post_analysis_topics: PostAnalysisTopicRepository
    topics: TopicRepository
    comment_analysis: PostCommentAnalysisRepository


def build_post_import_service(
    uri: str | None = None, db_name: str | None = None
) -> tuple[PostImportService, DatabaseConnection]:
    connection = DatabaseConnection(uri or DEFAULT_MONGO_URI, db_name or DEFAULT_MONGO_DB)
    db = connection.database

    service = PostImportService(
        posts=PostRepository(db),
        comments=PostCommentRepository(db),
        topics=TopicRepository(db),
        topic_trends=TopicTrendRepository(db),
    )
    return service, connection


def build_pulse_feed(
    uri: str | None = None,
    db_name: str | None = None,
    *,
    bedrock: BedrockClient | None = None,
    embeddings: EmbeddingService | None = None,
) -> PulseFeedApp:
    connection = DatabaseConnection(uri or DEFAULT_MONGO_URI, db_name or DEFAULT_MONGO_DB)
    db = connection.database

    bedrock = bedrock or BedrockClient()
    embeddings = embeddings or EmbeddingService()

    posts = PostRepository(db)
    post_comments = PostCommentRepository(db)
    topics = TopicRepository(db)
    post_analysis_repo = PostAnalysisRepository(db)
    post_analysis_topics = PostAnalysisTopicRepository(db)
    comment_analysis = PostCommentAnalysisRepository(db)

    embedding_text_generator = TopicEmbeddingTextGenerator(bedrock)
    topic_analyzer = PostTopicAnalyzer(
        bedrock,
        embeddings,
        topics,
        post_analysis_topics,
        embedding_text_generator,
    )
    orchestrator = PostAnalysisOrchestrator(
        posts=posts,
        post_analysis=post_analysis_repo,
        density=PostDensityAnalyzer(bedrock),
        intent=PostIntentAnalyzer(bedrock),
        authorship=PostAuthorshipQualityAnalyzer(bedrock),
        topics=topic_analyzer,
        vectors=PostVectorGenerator(embeddings),
    )

    comment_service = CommentAnalysisService(
        comment_analysis=comment_analysis,
        sentiment=CommentSentimentAnalyzer(bedrock),
    )

    return PulseFeedApp(
        connection=connection,
        post_created_handler=PostCreatedHandler(orchestrator, posts),
        comment_created_handler=CommentCreatedHandler(
            comment_service, post_comments, comment_analysis
        ),
        topic_deduplication=TopicDeduplicationService(
            bedrock, topics, post_analysis_topics, embedding_text_generator
        ),
        trend_computation=TrendComputationService(
            posts,
            post_comments,
            post_analysis_repo,
            post_analysis_topics,
            comment_analysis,
            topics,
        ),
        trend_feed=TrendFeedService(
            posts,
            post_analysis_repo,
            post_analysis_topics,
            post_comments,
            comment_analysis,
        ),
        trending_post_generator=TrendingPostGeneratorService(bedrock),
        post_analysis=orchestrator,
        posts=posts,
        post_analysis_repo=post_analysis_repo,
        post_analysis_topics=post_analysis_topics,
        topics=topics,
        comment_analysis=comment_analysis,
    )
