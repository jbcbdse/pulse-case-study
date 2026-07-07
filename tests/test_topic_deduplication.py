from unittest.mock import MagicMock

from signalboard.repositories.post_analysis_topics import PostAnalysisTopicRepository
from signalboard.repositories.topics import TopicRepository
from signalboard.services.topic_deduplication import TopicDeduplicationService


def test_merge_reassigns_links(db, mock_bedrock):
    topics = TopicRepository(db)
    links = PostAnalysisTopicRepository(db)
    generator = MagicMock()

    topics._collection.insert_many(
        [
            {
                "_id": 1,
                "name": "ai",
                "description": "AI",
                "embedding_text": "llm",
                "vector": [1.0, 0.0],
                "parent_id": None,
            },
            {
                "_id": 2,
                "name": "machine learning",
                "description": "ML",
                "embedding_text": "ml models",
                "vector": [0.99, 0.01],
                "parent_id": None,
            },
        ]
    )
    links.upsert_link(10, 2, 0.7)

    mock_bedrock.invoke_tool.return_value = {"should_merge": True}
    service = TopicDeduplicationService(mock_bedrock, topics, links, generator)
    merged = service.deduplicate()

    assert merged == 1
    assert topics.find_by_id(2) is None
    reassigned = links.find_by_topic(1)
    assert any(doc["post_id"] == 10 for doc in reassigned)
