from __future__ import annotations

from pymongo import ReturnDocument
from pymongo.database import Database

from signalboard.util.vectors import cosine_similarity


class TopicRepository:
    COLLECTION = "topics"

    def __init__(self, db: Database):
        self._collection = db[self.COLLECTION]
        self._counter = db["counters"]

    def ensure_indexes(self) -> None:
        self._collection.create_index("name", unique=True, name="topics_name")
        self._collection.create_index("parent_id", name="topics_parent_id")

    def count(self) -> int:
        return self._collection.count_documents({})

    def find_by_id(self, topic_id: int) -> dict | None:
        return self._collection.find_one({"_id": topic_id})

    def find_by_name(self, name: str) -> dict | None:
        return self._collection.find_one({"name": name.strip().lower()})

    def find_all(self) -> list[dict]:
        return list(self._collection.find({}))

    def next_id(self) -> int:
        result = self._counter.find_one_and_update(
            {"_id": "topics"},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return result["seq"]

    def insert(
        self,
        *,
        name: str,
        description: str,
        embedding_text: str,
        vector: list[float],
        parent_id: int | None = None,
    ) -> dict:
        topic_id = self.next_id()
        doc = {
            "_id": topic_id,
            "name": name.strip().lower(),
            "description": description,
            "embedding_text": embedding_text,
            "vector": vector,
            "parent_id": parent_id,
        }
        self._collection.insert_one(doc)
        return doc

    def update_embedding(self, topic_id: int, *, embedding_text: str, vector: list[float]) -> None:
        self._collection.update_one(
            {"_id": topic_id},
            {"$set": {"embedding_text": embedding_text, "vector": vector}},
        )

    def find_similar_by_vector(
        self,
        vector: list[float],
        *,
        threshold: float = 0.88,
        exclude_id: int | None = None,
    ) -> dict | None:
        best: dict | None = None
        best_score = threshold
        for topic in self.find_all():
            if exclude_id is not None and topic["_id"] == exclude_id:
                continue
            topic_vector = topic.get("vector")
            if not topic_vector:
                continue
            score = cosine_similarity(vector, topic_vector)
            if score >= best_score:
                best_score = score
                best = topic
        return best

    def merge_topics(self, source_id: int, target_id: int) -> None:
        self._collection.delete_one({"_id": source_id})

    def resolve_parent(self, parent_hint: str | None) -> int | None:
        if not parent_hint:
            return None
        existing = self.find_by_name(parent_hint)
        return existing["_id"] if existing else None
