from pymongo.database import Database

from signalboard.repositories._bulk import UpsertStats, bulk_upsert


class PostAnalysisRepository:
    COLLECTION = "post_analysis"

    def __init__(self, db: Database):
        self._collection = db[self.COLLECTION]

    def ensure_indexes(self) -> None:
        self._collection.create_index("intent", name="post_analysis_intent")
        self._collection.create_index("authorship_quality", name="post_analysis_quality")

    def upsert(
        self,
        post_id: int,
        *,
        fact_density: float,
        intent: str,
        authorship_quality: float,
        vector: list[float],
    ) -> None:
        self._collection.update_one(
            {"_id": post_id},
            {
                "$set": {
                    "post_id": post_id,
                    "fact_density": fact_density,
                    "intent": intent,
                    "authorship_quality": authorship_quality,
                    "vector": vector,
                }
            },
            upsert=True,
        )

    def find_by_post(self, post_id: int) -> dict | None:
        return self._collection.find_one({"_id": post_id})

    def exists(self, post_id: int) -> bool:
        return self._collection.count_documents({"_id": post_id}, limit=1) > 0

    def analyzed_ids(self) -> set[int]:
        return {doc["_id"] for doc in self._collection.find({}, {"_id": 1})}

    def find_all(self) -> list[dict]:
        return list(self._collection.find({}))

    def bulk_upsert_partial(self, docs: list[dict]) -> UpsertStats:
        return bulk_upsert(self._collection, docs)
