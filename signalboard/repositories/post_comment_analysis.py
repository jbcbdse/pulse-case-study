from pymongo.database import Database

from signalboard.repositories._bulk import UpsertStats, bulk_upsert, bulk_upsert_batches


class PostCommentAnalysisRepository:
    COLLECTION = "post_comment_analysis"

    def __init__(self, db: Database):
        self._collection = db[self.COLLECTION]

    def ensure_indexes(self) -> None:
        self._collection.create_index("post_id", name="post_comment_analysis_post")

    def upsert(self, comment_id: int, post_id: int, sentiment: float) -> None:
        self._collection.update_one(
            {"_id": comment_id},
            {"$set": {"comment_id": comment_id, "post_id": post_id, "sentiment": sentiment}},
            upsert=True,
        )

    def bulk_upsert(self, docs: list[dict], batch_size: int = 500) -> UpsertStats:
        return bulk_upsert_batches(self._collection, docs, batch_size)

    def analyzed_ids(self) -> set[int]:
        return {doc["_id"] for doc in self._collection.find({}, {"_id": 1})}

    def sentiment_stats_by_post(self) -> dict[int, dict]:
        pipeline = [
            {
                "$group": {
                    "_id": "$post_id",
                    "comment_total": {"$sum": 1},
                    "negative_comments": {
                        "$sum": {"$cond": [{"$lt": ["$sentiment", -20]}, 1, 0]}
                    },
                }
            }
        ]
        result: dict[int, dict] = {}
        for row in self._collection.aggregate(pipeline):
            result[row["_id"]] = {
                "comment_total": row["comment_total"],
                "negative_comments": row["negative_comments"],
            }
        return result

    def find_by_comment(self, comment_id: int) -> dict | None:
        return self._collection.find_one({"_id": comment_id})
