from __future__ import annotations

from signalboard.ai.bedrock import BedrockClient
from signalboard.ai.embeddings import EmbeddingService
from signalboard.models.analysis import ExtractedTopic
from signalboard.repositories.post_analysis_topics import PostAnalysisTopicRepository
from signalboard.repositories.topics import TopicRepository
from signalboard.services.analyzers.topic_embedding_text_generator import TopicEmbeddingTextGenerator


class PostTopicAnalyzer:
    TOOL_NAME = "submit_topics"
    TOOL_SPEC = {
        "toolSpec": {
            "name": TOOL_NAME,
            "description": "Submit extracted topics for a post",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "topics": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "relevance": {"type": "number"},
                                    "description": {"type": "string"},
                                    "parent_hint": {"type": "string"},
                                },
                                "required": ["name", "relevance", "description"],
                            },
                        }
                    },
                    "required": ["topics"],
                }
            },
        }
    }

    SIMILARITY_THRESHOLD = 0.88

    def __init__(
        self,
        bedrock: BedrockClient,
        embeddings: EmbeddingService,
        topics: TopicRepository,
        post_analysis_topics: PostAnalysisTopicRepository,
        embedding_text_generator: TopicEmbeddingTextGenerator,
    ):
        self._bedrock = bedrock
        self._embeddings = embeddings
        self._topics = topics
        self._post_analysis_topics = post_analysis_topics
        self._embedding_text_generator = embedding_text_generator

    def analyze(self, post: dict) -> list[tuple[int, float]]:
        extracted = self._extract_topics(post)
        links: list[tuple[int, float]] = []

        for topic in extracted:
            topic_id = self._resolve_topic(topic, post)
            links.append((topic_id, topic.relevance))

        self._post_analysis_topics.upsert_links(post["_id"], links)
        self._post_analysis_topics.delete_for_post_except(
            post["_id"], [tid for tid, _ in links]
        )
        return links

    def _extract_topics(self, post: dict) -> list[ExtractedTopic]:
        prompt = f"""Analyze this forum post and extract up to 5 relevant tech topics with relevance scores (0-1).

Title: {post['title']}
Content: {post['content'][:3000]}

For each topic provide name, relevance (0-1), a one-sentence description, and optional parent_hint
for a broader category."""

        if self._bedrock.supports_tools:
            result = self._bedrock.invoke_tool(
                prompt,
                tool_name=self.TOOL_NAME,
                tool_spec=self.TOOL_SPEC,
                max_tokens=1024,
            )
            raw_topics = result.get("topics", [])
        else:
            raw_topics = [{"name": "general tech", "relevance": 0.5, "description": "Technology discussion"}]

        topics: list[ExtractedTopic] = []
        for raw in raw_topics:
            relevance = float(raw.get("relevance", 0.5))
            relevance = max(0.0, min(1.0, relevance))
            topics.append(
                ExtractedTopic(
                    name=raw["name"].strip().lower(),
                    relevance=relevance,
                    description=raw.get("description", ""),
                    parent_hint=raw.get("parent_hint"),
                )
            )
        return topics

    def _resolve_topic(self, topic: ExtractedTopic, post: dict) -> int:
        existing = self._topics.find_by_name(topic.name)
        if existing:
            return existing["_id"]

        embedding_text = self._embedding_text_generator.generate(
            topic_name=topic.name,
            post_title=post["title"],
            post_excerpt=post["content"],
            parent_hint=topic.parent_hint,
        )
        vector = self._embeddings.embed(embedding_text)
        similar = self._topics.find_similar_by_vector(
            vector, threshold=self.SIMILARITY_THRESHOLD
        )
        if similar:
            return similar["_id"]

        parent_id = self._topics.resolve_parent(topic.parent_hint)
        created = self._topics.insert(
            name=topic.name,
            description=topic.description,
            embedding_text=embedding_text,
            vector=vector,
            parent_id=parent_id,
        )
        return created["_id"]
