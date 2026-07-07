from __future__ import annotations

from pymongo.database import Database

from signalboard.repositories._bulk import UpsertStats, bulk_upsert, bulk_upsert_batches
from signalboard.util.vectors import cosine_similarity


class PostRepository:
    COLLECTION = "posts"

    def __init__(self, db: Database):
        self._collection = db[self.COLLECTION]

    def ensure_indexes(self) -> None:
        self._collection.create_index([("timestamp", -1)], name="posts_timestamp")
        self._collection.create_index("user", name="posts_user")

    def drop(self) -> None:
        self._collection.drop()

    def upsert_many(self, docs: list[dict], batch_size: int) -> UpsertStats:
        return bulk_upsert_batches(self._collection, docs, batch_size)

    def delete_except(self, ids: list[int]) -> int:
        if not ids:
            return self._collection.delete_many({}).deleted_count
        return self._collection.delete_many({"_id": {"$nin": ids}}).deleted_count

    def count(self) -> int:
        return self._collection.count_documents({})

    def find_by_id(self, post_id: int) -> dict | None:
        return self._collection.find_one({"_id": post_id})

    def find_all_ids(self) -> list[int]:
        return [doc["_id"] for doc in self._collection.find({}, {"_id": 1})]

    def find_unanalyzed_ids(self, analyzed_ids: set[int]) -> list[int]:
        return [pid for pid in self.find_all_ids() if pid not in analyzed_ids]
