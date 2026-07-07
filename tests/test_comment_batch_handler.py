from datetime import datetime, timezone
from unittest.mock import MagicMock

from signalboard.handlers.comment_created_handler import CommentCreatedHandler
from signalboard.models.events import CommentCreatedEvent
from signalboard.repositories.post_comment_analysis import PostCommentAnalysisRepository
from signalboard.repositories.post_comments import PostCommentRepository
from signalboard.services.comment_analysis_service import CommentAnalysisService


def test_handle_batch_delegates(db, mock_bedrock):
    service = MagicMock(spec=CommentAnalysisService)
    service.analyze_batch.return_value = 2
    comments = PostCommentRepository(db)
    analysis = PostCommentAnalysisRepository(db)
    handler = CommentCreatedHandler(service, comments, analysis)

    events = [
        CommentCreatedEvent(
            comment_id=1,
            post_id=10,
            user="user_a",
            content="hello",
            timestamp=datetime.now(timezone.utc),
        )
    ]
    assert handler.handle_batch(events) == 2
    service.analyze_batch.assert_called_once_with(events)
