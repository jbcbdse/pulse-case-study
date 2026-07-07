from __future__ import annotations

import os
import time
from typing import Any

import boto3
from botocore.exceptions import ClientError


class BedrockClient:
    """Thin wrapper around Bedrock Runtime converse API."""

    def __init__(
        self,
        *,
        model_id: str | None = None,
        region: str | None = None,
        profile: str | None = None,
    ):
        self.model_id = model_id or os.getenv(
            "BEDROCK_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0"
        )
        region = region or os.getenv("AWS_REGION", "us-east-1")
        profile = profile if profile is not None else os.getenv("AWS_PROFILE")
        session = boto3.Session(profile_name=profile, region_name=region)
        self._client = session.client("bedrock-runtime")

    def invoke(self, prompt: str, *, max_tokens: int = 8192) -> str:
        for attempt in range(5):
            try:
                response = self._client.converse(
                    modelId=self.model_id,
                    messages=[{"role": "user", "content": [{"text": prompt}]}],
                    inferenceConfig=self._inference_config(max_tokens),
                )
                return response["output"]["message"]["content"][0]["text"]
            except ClientError as exc:
                if self._is_retryable(exc) and attempt < 4:
                    time.sleep(2**attempt)
                    continue
                raise
        raise RuntimeError("Bedrock invoke failed after retries")

    def invoke_tool(
        self,
        prompt: str,
        *,
        tool_name: str,
        tool_spec: dict[str, Any],
        max_tokens: int = 8192,
    ) -> dict[str, Any]:
        for attempt in range(5):
            try:
                response = self._client.converse(
                    modelId=self.model_id,
                    messages=[{"role": "user", "content": [{"text": prompt}]}],
                    toolConfig={
                        "tools": [tool_spec],
                        "toolChoice": {"tool": {"name": tool_name}},
                    },
                    inferenceConfig=self._inference_config(max_tokens),
                )
                for block in response["output"]["message"]["content"]:
                    if "toolUse" in block and block["toolUse"]["name"] == tool_name:
                        return block["toolUse"]["input"]
                raise ValueError("Model response did not include expected tool use")
            except ClientError as exc:
                if self._is_retryable(exc) and attempt < 4:
                    time.sleep(2**attempt)
                    continue
                raise
        raise RuntimeError("Bedrock tool invoke failed after retries")

    def _inference_config(self, max_tokens: int) -> dict[str, Any]:
        cfg: dict[str, Any] = {
            "maxTokens": self._model_max_tokens(max_tokens),
            "temperature": 0.7,
        }
        if "haiku-4-5" not in self.model_id.lower():
            cfg["topP"] = 0.9
        return cfg

    def _model_max_tokens(self, requested: int) -> int:
        if "haiku" in self.model_id.lower():
            return min(requested, 4096)
        return requested

    @staticmethod
    def _is_retryable(exc: ClientError) -> bool:
        code = exc.response.get("Error", {}).get("Code", "")
        return code in {"ThrottlingException", "ServiceUnavailableException"}

    @property
    def supports_tools(self) -> bool:
        return os.getenv("BEDROCK_USE_TOOLS", "1") == "1" and "claude" in self.model_id.lower()
