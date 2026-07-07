from __future__ import annotations

from signalboard.ai.bedrock import BedrockClient
from signalboard.models.analysis import CommentSentimentResult
from signalboard.models.events import CommentCreatedEvent


class CommentSentimentAnalyzer:
    TOOL_NAME = "submit_sentiments"
    TOOL_SPEC = {
        "toolSpec": {
            "name": TOOL_NAME,
            "description": "Submit sentiment scores for comments",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "sentiments": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "comment_id": {"type": "integer"},
                                    "sentiment": {
                                        "type": "number",
                                        "description": "Sentiment -100 to 100, 0 neutral",
                                    },
                                },
                                "required": ["comment_id", "sentiment"],
                            },
                        }
                    },
                    "required": ["sentiments"],
                }
            },
        }
    }

    def __init__(self, bedrock: BedrockClient):
        self._bedrock = bedrock

    def analyze_batch(self, comments: list[CommentCreatedEvent]) -> list[CommentSentimentResult]:
        if not comments:
            return []

        lines = []
        for c in comments:
            lines.append(f"ID {c.comment_id}: {c.content[:500]}")

        prompt = f"""Analyze sentiment for each forum comment. Score -100 (very negative) to 100 (very positive), 0 neutral.

Comments:
{chr(10).join(lines)}"""

        if self._bedrock.supports_tools:
            result = self._bedrock.invoke_tool(
                prompt,
                tool_name=self.TOOL_NAME,
                tool_spec=self.TOOL_SPEC,
                max_tokens=2048,
            )
            raw = result.get("sentiments", [])
        else:
            raw = [{"comment_id": c.comment_id, "sentiment": 0} for c in comments]

        by_id = {c.comment_id: c for c in comments}
        results: list[CommentSentimentResult] = []
        for item in raw:
            cid = int(item["comment_id"])
            if cid not in by_id:
                continue
            sentiment = max(-100.0, min(100.0, float(item["sentiment"])))
            results.append(CommentSentimentResult(comment_id=cid, sentiment=sentiment))

        analyzed_ids = {r.comment_id for r in results}
        for c in comments:
            if c.comment_id not in analyzed_ids:
                results.append(CommentSentimentResult(comment_id=c.comment_id, sentiment=0.0))

        return results
