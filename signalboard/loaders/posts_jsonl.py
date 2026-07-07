from __future__ import annotations

import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


def parse_ts(value: str) -> datetime:
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


@dataclass(frozen=True)
class LoadedPosts:
    posts: list[dict]
    comments_by_post: dict[int, list[dict]]
    skipped_lines: int


def load_posts_jsonl(path: Path) -> LoadedPosts:
    posts: list[dict] = []
    comments_by_post: dict[int, list[dict]] = defaultdict(list)
    skipped = 0

    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                skipped += 1
                print(f"  Skipping line {line_no}: {exc}", file=sys.stderr)
                continue

            post_id = raw["id"]
            views = [
                {
                    "hour": parse_ts(v["hour"]),
                    "view_count": v["view_count"],
                    "average_view_time": v["average_view_time"],
                }
                for v in raw.get("views", [])
            ]

            posts.append(
                {
                    "_id": post_id,
                    "user": raw["user"],
                    "title": raw["title"],
                    "content": raw["content"],
                    "timestamp": parse_ts(raw["timestamp"]),
                    "views": views,
                }
            )

            for comment in raw.get("comments", []):
                comments_by_post[post_id].append(
                    {
                        "_id": comment["id"],
                        "post_id": post_id,
                        "user": comment["user"],
                        "timestamp": parse_ts(comment["timestamp"]),
                        "content": comment["content"],
                    }
                )

    return LoadedPosts(posts=posts, comments_by_post=dict(comments_by_post), skipped_lines=skipped)
