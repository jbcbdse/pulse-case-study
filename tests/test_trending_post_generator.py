from unittest.mock import MagicMock

from signalboard.models.trends import RankedTopic, TrendFeedPost
from signalboard.services.trending_post_generator import TrendingPostGeneratorService


def test_generator_includes_topic_links(mock_bedrock):
    mock_bedrock.invoke_tool.return_value = {
        "title": "Pulse: Top Trends",
        "content": (
            "AI is hot with [AI](/trends/1) leading discussion. "
            "Also see [Rust](/trends/2) gaining traction."
        ),
    }
    service = TrendingPostGeneratorService(mock_bedrock)
    topics = [
        RankedTopic(topic_id=1, topic_name="ai", post_count=2, trend_score=90, rank=1),
        RankedTopic(topic_id=2, topic_name="rust", post_count=2, trend_score=80, rank=2),
    ]
    feeds = {
        1: [
            TrendFeedPost(
                post_id=1,
                title="AI post",
                user="user_abc123",
                relevance=0.9,
                comment_total=5,
                score=0.8,
            )
        ],
        2: [],
    }

    result = service.generate(topics, feeds, top_n=2)

    assert "/trends/1" in result.content
    assert "/trends/2" in result.content
    assert len(result.topics) == 2


def test_fallback_uses_mr_smith(mock_bedrock):
    mock_bedrock.supports_tools = False
    service = TrendingPostGeneratorService(mock_bedrock)
    topics = [
        RankedTopic(topic_id=1, topic_name="ai", post_count=2, trend_score=90, rank=1),
    ]
    feeds = {
        1: [
            TrendFeedPost(
                post_id=1,
                title="AI post",
                user="user_abc123",
                relevance=0.9,
                comment_total=5,
                score=0.8,
            )
        ],
    }
    result = service.generate(topics, feeds, top_n=1)
    assert "MrSmithabc123" in result.content
