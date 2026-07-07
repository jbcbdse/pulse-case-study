from unittest.mock import MagicMock

from signalboard.handlers.post_created_handler import PostCreatedHandler
from signalboard.models.events import PostCreatedEvent
from signalboard.services.post_analysis_orchestrator import PostAnalysisOrchestrator


def test_handler_delegates_to_orchestrator():
    orchestrator = MagicMock(spec=PostAnalysisOrchestrator)
    posts = MagicMock()
    handler = PostCreatedHandler(orchestrator, posts)

    handler.handle(PostCreatedEvent(post_id=42))

    orchestrator.analyze_post.assert_called_once_with(42, force=False)


def test_handle_all_uses_unanalyzed_ids():
    orchestrator = MagicMock(spec=PostAnalysisOrchestrator)
    orchestrator.analyzed_post_ids.return_value = {1}
    posts = MagicMock()
    posts.find_unanalyzed_ids.return_value = [2, 3]
    handler = PostCreatedHandler(orchestrator, posts)

    count = handler.handle_all()

    assert count == 2
    assert orchestrator.analyze_post.call_count == 2
