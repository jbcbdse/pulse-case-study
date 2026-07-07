from signalboard.repositories.post_analysis import PostAnalysisRepository
from signalboard.repositories.post_analysis_topics import PostAnalysisTopicRepository
from signalboard.repositories.post_comment_analysis import PostCommentAnalysisRepository
from signalboard.repositories.post_comments import PostCommentRepository
from signalboard.repositories.posts import PostRepository
from signalboard.repositories.topics import TopicRepository
from signalboard.services.trend_computation import TrendComputationService
from tests.conftest import seed_trend_data


def test_compute_top_topics(db):
    as_of = seed_trend_data(db)
    service = TrendComputationService(
        PostRepository(db),
        PostCommentRepository(db),
        PostAnalysisRepository(db),
        PostAnalysisTopicRepository(db),
        PostCommentAnalysisRepository(db),
        TopicRepository(db),
    )

    ranked = service.compute_top_topics(as_of=as_of, limit=10)

    assert len(ranked) >= 1
    assert ranked[0].rank == 1
    assert ranked[0].trend_score > 0
