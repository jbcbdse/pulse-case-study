from __future__ import annotations

from dataclasses import dataclass

from pymongo.collection import Collection
from pymongo.operations import ReplaceOne


@dataclass(frozen=True)
class UpsertStats:
    upserted: int = 0
    modified: int = 0

    @classmethod
    def from_result(cls, result) -> UpsertStats:
        if result is None:
            return cls()
        return cls(upserted=result.upserted_count, modified=result.modified_count)


def bulk_upsert(collection: Collection, docs: list[dict]) -> UpsertStats:
    if not docs:
        return UpsertStats()
    ops = [ReplaceOne({"_id": doc["_id"]}, doc, upsert=True) for doc in docs]
    result = collection.bulk_write(ops, ordered=False)
    return UpsertStats.from_result(result)


def bulk_upsert_batches(
    collection: Collection,
    docs: list[dict],
    batch_size: int,
) -> UpsertStats:
    total = UpsertStats()
    for i in range(0, len(docs), batch_size):
        batch = bulk_upsert(collection, docs[i : i + batch_size])
        total = UpsertStats(
            upserted=total.upserted + batch.upserted,
            modified=total.modified + batch.modified,
        )
    return total
