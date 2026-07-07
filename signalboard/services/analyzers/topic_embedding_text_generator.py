from __future__ import annotations

from signalboard.ai.bedrock import BedrockClient


class TopicEmbeddingTextGenerator:
    TOOL_NAME = "submit_embedding_text"
    TOOL_SPEC = {
        "toolSpec": {
            "name": TOOL_NAME,
            "description": "Submit contextual keywords for topic embedding",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "embedding_text": {
                            "type": "string",
                            "description": (
                                "Dense keywords, synonyms, and related concepts "
                                "for vector comparison. No platform names or labels."
                            ),
                        }
                    },
                    "required": ["embedding_text"],
                }
            },
        }
    }

    def __init__(self, bedrock: BedrockClient):
        self._bedrock = bedrock

    def generate(
        self,
        *,
        topic_name: str,
        post_title: str,
        post_excerpt: str,
        parent_hint: str | None = None,
    ) -> str:
        parent_line = f"Broader category hint: {parent_hint}" if parent_hint else ""
        prompt = f"""Generate embedding text for a topic identified in a tech forum post.

Topic label: {topic_name}
Post title: {post_title}
Post excerpt: {post_excerpt[:800]}
{parent_line}

Write a short passage of contextual keywords, synonyms, and related technical concepts
that capture how this topic appears in this post. Do NOT include platform names, schema
labels, or filler phrases. Output only semantically dense comparison text."""

        if self._bedrock.supports_tools:
            result = self._bedrock.invoke_tool(
                prompt,
                tool_name=self.TOOL_NAME,
                tool_spec=self.TOOL_SPEC,
                max_tokens=512,
            )
            return result["embedding_text"].strip()

        text = self._bedrock.invoke(prompt, max_tokens=256)
        return text.strip()
