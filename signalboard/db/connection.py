from pymongo import MongoClient
from pymongo.database import Database


class DatabaseConnection:
    """MongoDB connection wrapper; inject into repositories."""

    def __init__(self, uri: str, db_name: str, *, server_selection_timeout_ms: int = 10_000):
        self._client = MongoClient(uri, serverSelectionTimeoutMS=server_selection_timeout_ms)
        self._client.admin.command("ping")
        self._db = self._client[db_name]
        self.db_name = db_name

    @property
    def database(self) -> Database:
        return self._db

    def close(self) -> None:
        self._client.close()
