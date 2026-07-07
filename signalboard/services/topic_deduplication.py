from __future__ import annotations

from signalboard.ai.bedrock import BedrockClient
from signalboard.repositories.post_analysis_topics import PostAnalysisTopicRepository
from signalboard.repositories.topics import TopicRepository
from signalboard.services.analyzers.topic_embedding_text_generator import TopicEmbeddingTextGenerator
from signalboard.util.vectors import cosine_similarity


class TopicDeduplicationService:
    TOOL_NAME = "confirm_merge"
    TOOL_SPEC = {
        "toolSpec": {
            "name": TOOL_NAME,
            "description": "Confirm whether two topics should merge",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "should_merge": {"type": "boolean"},
                        "survivor_id": {"type": "integer"},
                    },
                    "required": ["should_merge"],
                }
            },
        }
    }

    SIMILARITY_THRESHOLD = 0.92

    def __init__(
        self,
        bedrock: BedrockClient,
        topics: TopicRepository,
        post_analysis_topics: PostAnalysisTopicRepository,
        embedding_text_generator: TopicEmbeddingTextGenerator,
    ):
        self._bedrock = bedrock
        self._topics = topics
        self._post_analysis_topics = post_analysis_topics
        self._embedding_text_generator = embedding_text_generator

    def deduplicate(self) -> int:
        all_topics = self._topics.find_all()
        merged = 0
        seen: set[int] = set()

        for i, topic_a in enumerate(all_topics):
            if topic_a["_id"] in seen:
                continue
            vector_a = topic_a.get("vector")
            if not vector_a:
                continue

            for topic_b in all_topics[i + 1 :]:
                if topic_b["_id"] in seen:
                    continue
                vector_b = topic_b.get("vector")
                if not vector_b:
                    continue

                if cosine_similarity(vector_a, vector_b) < self.SIMILARITY_THRESHOLD:
                    continue

                if not self._confirm_merge(topic_a, topic_b):
                    continue

                survivor = topic_a if topic_a["_id"] < topic_b["_id"] else topic_b
                duplicate = topic_b if survivor["_id"] == topic_a["_id"] else topic_a

                self._post_analysis_topics.reassign_topic(duplicate["_id"], survivor["_id"])
                self._topics.merge_topics(duplicate["_id"], survivor["_id"])
                seen.add(duplicate["_id"])
                merged += 1

        return merged

    def _confirm_merge(self, topic_a: dict, topic_b: dict) -> bool:
        prompt = f"""Are these two forum topics duplicates that should be merged?

Topic A: {topic_a['name']} — {topic_a.get('description', '')}
Embedding context A: {topic_a.get('embedding_text', '')}

Topic B: {topic_b['name']} — {topic_b.get('description', '')}
Embedding context B: {topic_b.get('embedding_text', '')}"""

        if self._bedrock.supports_tools:
            result = self._bedrock.invoke_tool(
                prompt,
                tool_name=self.TOOL_NAME,
                tool_spec=self.TOOL_SPEC,
                max_tokens=256,
            )
            return bool(result.get("should_merge"))

        return True
