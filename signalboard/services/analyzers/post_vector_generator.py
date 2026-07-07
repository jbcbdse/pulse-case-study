from __future__ import annotations

from signalboard.ai.embeddings import EmbeddingService
from signalboard.models.analysis import PostIntent


class PostVectorGenerator:
    def __init__(self, embeddings: EmbeddingService):
        self._embeddings = embeddings

    def analyze(self, post: dict, intent: PostIntent) -> list[float]:
        text = f"{post['title']}\n{intent.value}\n{post['content'][:2000]}"
        return self._embeddings.embed(text)
