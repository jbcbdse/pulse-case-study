from __future__ import annotations

from signalboard.ai.bedrock import BedrockClient


class PostAuthorshipQualityAnalyzer:
    TOOL_NAME = "submit_quality"
    TOOL_SPEC = {
        "toolSpec": {
            "name": TOOL_NAME,
            "description": "Submit authorship quality score",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "authorship_quality": {
                            "type": "number",
                            "description": "Grammar and writing quality 0-100; penalize obscenity",
                        }
                    },
                    "required": ["authorship_quality"],
                }
            },
        }
    }

    def __init__(self, bedrock: BedrockClient):
        self._bedrock = bedrock

    def analyze(self, post: dict) -> float:
        prompt = f"""Score authorship quality 0-100 for grammar, clarity, and appropriateness.
Penalize obscene or very low-quality writing. Boost well-written posts of reasonable length.

Title: {post['title']}
Content: {post['content'][:3000]}"""

        if self._bedrock.supports_tools:
            result = self._bedrock.invoke_tool(
                prompt,
                tool_name=self.TOOL_NAME,
                tool_spec=self.TOOL_SPEC,
                max_tokens=256,
            )
            score = float(result["authorship_quality"])
        else:
            score = 50.0
        return max(0.0, min(100.0, score))
