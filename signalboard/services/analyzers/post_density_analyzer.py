from __future__ import annotations

from signalboard.ai.bedrock import BedrockClient


class PostDensityAnalyzer:
    TOOL_NAME = "submit_density"
    TOOL_SPEC = {
        "toolSpec": {
            "name": TOOL_NAME,
            "description": "Submit fact density score",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "fact_density": {
                            "type": "number",
                            "description": "Facts-per-word score 0-100",
                        }
                    },
                    "required": ["fact_density"],
                }
            },
        }
    }

    def __init__(self, bedrock: BedrockClient):
        self._bedrock = bedrock

    def analyze(self, post: dict) -> float:
        prompt = f"""Score this post's information density from 0-100 (facts per word).
Walls of text with little substance score low; fact-rich paragraphs score high.

Title: {post['title']}
Content: {post['content'][:3000]}"""

        if self._bedrock.supports_tools:
            result = self._bedrock.invoke_tool(
                prompt,
                tool_name=self.TOOL_NAME,
                tool_spec=self.TOOL_SPEC,
                max_tokens=256,
            )
            score = float(result["fact_density"])
        else:
            score = 50.0
        return max(0.0, min(100.0, score))
