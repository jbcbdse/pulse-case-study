from __future__ import annotations

import json
import os
from typing import Any

import boto3


class EmbeddingService:
    """Bedrock Titan text embeddings."""

    def __init__(
        self,
        *,
        model_id: str | None = None,
        region: str | None = None,
        profile: str | None = None,
    ):
        self.model_id = model_id or os.getenv(
            "BEDROCK_EMBED_MODEL_ID", "amazon.titan-embed-text-v2:0"
        )
        region = region or os.getenv("AWS_REGION", "us-east-1")
        profile = profile if profile is not None else os.getenv("AWS_PROFILE")
        session = boto3.Session(profile_name=profile, region_name=region)
        self._client = session.client("bedrock-runtime")

    def embed(self, text: str) -> list[float]:
        body: dict[str, Any] = {"inputText": text}
        if "v2" in self.model_id:
            body["dimensions"] = 256
            body["normalize"] = True

        response = self._client.invoke_model(
            modelId=self.model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )
        payload = json.loads(response["body"].read())
        return payload["embedding"]
