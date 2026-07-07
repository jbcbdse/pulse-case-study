from __future__ import annotations

from pymongo.database import Database

from signalboard.repositories._bulk import UpsertStats, bulk_upsert


class PostCommentRepository:
    COLLECTION = "post_comments"

    def __init__(self, db: Database):
        self._collection = db[self.COLLECTION]

    def ensure_indexes(self) -> None:
        self._collection.create_index("post_id", name="post_comments_post_id")
        self._collection.create_index([("timestamp", -1)], name="post_comments_timestamp")

    def drop(self) -> None:
        self._collection.drop()

    def sync_for_posts(
        self,
        comments_by_post: dict[int, list[dict]],
        batch_size: int,
    ) -> tuple[UpsertStats, int]:
        upsert_stats = UpsertStats()
        removed = 0

        for post_id, comments in comments_by_post.items():
            comment_ids = [c["_id"] for c in comments]

            for i in range(0, len(comments), batch_size):
                batch = bulk_upsert(self._collection, comments[i : i + batch_size])
                upsert_stats = UpsertStats(
                    upserted=upsert_stats.upserted + batch.upserted,
                    modified=upsert_stats.modified + batch.modified,
                )

            removed += self._collection.delete_many(
                {"post_id": post_id, "_id": {"$nin": comment_ids}}
            ).deleted_count

        return upsert_stats, removed

    def delete_for_posts_except(self, post_ids: list[int]) -> int:
        if not post_ids:
            return self._collection.delete_many({}).deleted_count
        return self._collection.delete_many({"post_id": {"$nin": post_ids}}).deleted_count

    def count(self) -> int:
        return self._collection.count_documents({})

    def find_by_post(self, post_id: int) -> list[dict]:
        return list(self._collection.find({"post_id": post_id}))

    def find_all(self, *, limit: int | None = None) -> list[dict]:
        cursor = self._collection.find({}).sort("timestamp", -1)
        if limit:
            cursor = cursor.limit(limit)
        return list(cursor)

    def find_unanalyzed(self, analyzed_ids: set[int], *, limit: int | None = None) -> list[dict]:
        query = {"_id": {"$nin": list(analyzed_ids)}} if analyzed_ids else {}
        cursor = self._collection.find(query).sort("timestamp", -1)
        if limit:
            cursor = cursor.limit(limit)
        return list(cursor)
