#!/usr/bin/env python3
"""CLI entry point for importing posts.jsonl into MongoDB."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from signalboard.app import DEFAULT_MONGO_DB, DEFAULT_MONGO_URI, ROOT, build_post_import_service


def print_summary(summary) -> None:
    print(f"Loaded {summary.posts_loaded} posts and {summary.comments_loaded} comments from {summary.source_path}")
    if summary.skipped_lines:
        print(f"  Skipped {summary.skipped_lines} malformed line(s)", file=sys.stderr)

    print(f"Synced into database:")
    print(f"  posts:         {summary.posts_total} total")
    print(f"    upserted:    {summary.post_upsert.upserted}")
    print(f"    modified:    {summary.post_upsert.modified}")
    if summary.posts_removed:
        print(f"    removed:     {summary.posts_removed}")
    print(f"  post_comments: {summary.comments_total} total")
    print(f"    upserted:    {summary.comment_upsert.upserted}")
    print(f"    modified:    {summary.comment_upsert.modified}")
    if summary.comments_removed:
        print(f"    removed:     {summary.comments_removed}")
    print(f"  topics:        {summary.topics_total} (unchanged)")
    print(f"  topic_trends:  {summary.topic_trends_total} (unchanged)")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import posts.jsonl into MongoDB (idempotent upsert by default)"
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=ROOT / "posts.jsonl",
        help="Path to posts.jsonl (default: posts.jsonl)",
    )
    parser.add_argument("--uri", default=DEFAULT_MONGO_URI, help="MongoDB connection URI")
    parser.add_argument("--db", default=DEFAULT_MONGO_DB, help="Database name (default: signalboard)")
    parser.add_argument(
        "--drop",
        action="store_true",
        help="Drop posts/post_comments before import (not required for re-runs)",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Remove posts/comments in DB that are absent from the source file",
    )
    parser.add_argument("--batch-size", type=int, default=500)
    args = parser.parse_args()

    if not args.file.exists():
        print(f"File not found: {args.file}", file=sys.stderr)
        sys.exit(1)

    service, connection = build_post_import_service(args.uri, args.db)
    try:
        summary = service.import_from_jsonl(
            args.file,
            drop=args.drop,
            prune=args.prune,
            batch_size=args.batch_size,
        )
    finally:
        connection.close()

    print_summary(summary)


if __name__ == "__main__":
    main()
