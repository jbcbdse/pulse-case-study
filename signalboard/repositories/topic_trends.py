from __future__ import annotations

from datetime import datetime

from pymongo import ReturnDocument
from pymongo.database import Database


class TopicTrendRepository:
    COLLECTION = "topic_trends"

    def __init__(self, db: Database):
        self._collection = db[self.COLLECTION]
        self._counter = db["counters"]

    def ensure_indexes(self) -> None:
        self._collection.create_index([("date", -1), ("rank", 1)], name="topic_trends_date_rank")
        self._collection.create_index("topic_id", name="topic_trends_topic_id")

    def count(self) -> int:
        return self._collection.count_documents({})

    def next_id(self) -> int:
        result = self._counter.find_one_and_update(
            {"_id": "topic_trends"},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return result["seq"]

    def insert_snapshot(
        self,
        *,
        date: datetime,
        topic_id: int,
        rank: int,
        trend_score: float,
        post_count: int,
    ) -> None:
        self._collection.insert_one(
            {
                "_id": self.next_id(),
                "date": date,
                "topic_id": topic_id,
                "rank": rank,
                "trend_score": trend_score,
                "post_count": post_count,
            }
        )
