from pymongo.database import Database

from signalboard.repositories._bulk import UpsertStats, bulk_upsert


class PostAnalysisTopicRepository:
    COLLECTION = "post_analysis_topics"

    def __init__(self, db: Database):
        self._collection = db[self.COLLECTION]

    def ensure_indexes(self) -> None:
        self._collection.create_index(
            [("post_id", 1), ("topic_id", 1)],
            unique=True,
            name="post_analysis_topics_post_topic",
        )
        self._collection.create_index("topic_id", name="post_analysis_topics_topic")

    def upsert_link(self, post_id: int, topic_id: int, relevance: float) -> None:
        doc_id = f"{post_id}:{topic_id}"
        self._collection.update_one(
            {"_id": doc_id},
            {"$set": {"post_id": post_id, "topic_id": topic_id, "relevance": relevance}},
            upsert=True,
        )

    def upsert_links(self, post_id: int, links: list[tuple[int, float]]) -> None:
        for topic_id, relevance in links:
            self.upsert_link(post_id, topic_id, relevance)

    def delete_for_post_except(self, post_id: int, topic_ids: list[int]) -> int:
        if not topic_ids:
            return self._collection.delete_many({"post_id": post_id}).deleted_count
        return self._collection.delete_many(
            {"post_id": post_id, "topic_id": {"$nin": topic_ids}}
        ).deleted_count

    def reassign_topic(self, source_id: int, target_id: int) -> int:
        updated = 0
        for doc in self._collection.find({"topic_id": source_id}):
            post_id = doc["post_id"]
            relevance = doc["relevance"]
            self.upsert_link(post_id, target_id, relevance)
            updated += 1
        self._collection.delete_many({"topic_id": source_id})
        return updated

    def find_by_post(self, post_id: int) -> list[dict]:
        return list(self._collection.find({"post_id": post_id}))

    def find_by_topic(self, topic_id: int) -> list[dict]:
        return list(self._collection.find({"topic_id": topic_id}))

    def find_all(self) -> list[dict]:
        return list(self._collection.find({}))

    def bulk_upsert(self, docs: list[dict]) -> UpsertStats:
        return bulk_upsert(self._collection, docs)
