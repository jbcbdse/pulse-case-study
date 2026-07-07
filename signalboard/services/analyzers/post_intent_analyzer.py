from __future__ import annotations

from signalboard.ai.bedrock import BedrockClient
from signalboard.ai.prompts import INTENT_DESCRIPTION, POST_INTENTS
from signalboard.models.analysis import PostIntent


class PostIntentAnalyzer:
    TOOL_NAME = "submit_intent"
    TOOL_SPEC = {
        "toolSpec": {
            "name": TOOL_NAME,
            "description": "Submit post intent classification",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "intent": {
                            "type": "string",
                            "enum": POST_INTENTS,
                        }
                    },
                    "required": ["intent"],
                }
            },
        }
    }

    def __init__(self, bedrock: BedrockClient):
        self._bedrock = bedrock

    def analyze(self, post: dict) -> PostIntent:
        prompt = f"""Classify this forum post intent.

{INTENT_DESCRIPTION}

Title: {post['title']}
Content: {post['content'][:2000]}"""

        if self._bedrock.supports_tools:
            result = self._bedrock.invoke_tool(
                prompt,
                tool_name=self.TOOL_NAME,
                tool_spec=self.TOOL_SPEC,
                max_tokens=256,
            )
            intent = result["intent"]
        else:
            intent = "misc"

        try:
            return PostIntent(intent)
        except ValueError:
            return PostIntent.MISC
