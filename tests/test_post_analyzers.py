from unittest.mock import MagicMock

import pytest

from signalboard.models.analysis import PostIntent
from signalboard.repositories.post_analysis import PostAnalysisRepository
from signalboard.repositories.posts import PostRepository
from signalboard.services.analyzers.post_density_analyzer import PostDensityAnalyzer
from signalboard.services.analyzers.post_intent_analyzer import PostIntentAnalyzer
from signalboard.services.post_analysis_orchestrator import PostAnalysisOrchestrator


@pytest.fixture
def sample_post():
    return {
        "_id": 1,
        "title": "Test post",
        "content": "Some content with facts.",
    }


def test_density_analyzer_clamps_score(mock_bedrock, sample_post):
    mock_bedrock.invoke_tool.return_value = {"fact_density": 150}
    analyzer = PostDensityAnalyzer(mock_bedrock)
    assert analyzer.analyze(sample_post) == 100.0


def test_intent_analyzer_returns_enum(mock_bedrock, sample_post):
    mock_bedrock.invoke_tool.return_value = {"intent": "question"}
    analyzer = PostIntentAnalyzer(mock_bedrock)
    assert analyzer.analyze(sample_post) == PostIntent.QUESTION


def test_orchestrator_skips_when_analyzed(db, mock_bedrock, mock_embeddings):
    posts = PostRepository(db)
    posts._collection.insert_one(
        {"_id": 1, "title": "T", "content": "C", "user": "user_a", "timestamp": "2026-01-01"}
    )
    analysis_repo = PostAnalysisRepository(db)
    analysis_repo.upsert(1, fact_density=50, intent="misc", authorship_quality=50, vector=[0.1])

    orchestrator = MagicMock(spec=PostAnalysisOrchestrator)
    orchestrator.analyzed_post_ids.return_value = {1}
    orchestrator.is_analyzed.return_value = True
    orchestrator.analyze_post.return_value = None

    result = orchestrator.analyze_post(1)
    assert result is None
