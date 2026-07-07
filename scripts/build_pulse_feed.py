#!/usr/bin/env python3
"""Run Pulse Feed analysis pipeline and generate trending post."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from signalboard.app import ROOT, build_pulse_feed
from signalboard.repositories.post_comments import PostCommentRepository


def serialize_post_snapshot(app, post_id: int) -> dict:
    post = app.posts.find_by_id(post_id)
    analysis = app.post_analysis_repo.find_by_post(post_id)
    topic_links = app.post_analysis_topics.find_by_post(post_id)
    topics = []
    for link in topic_links:
        topic = app.topics.find_by_id(link["topic_id"])
        if topic:
            topics.append(
                {
                    "topic_id": topic["_id"],
                    "name": topic["name"],
                    "relevance": link["relevance"],
                    "description": topic.get("description"),
                }
            )

    comment_repo = PostCommentRepository(app.connection.database)
    post_comments = comment_repo.find_by_post(post_id)
    sentiments = []
    for c in post_comments:
        sa = app.comment_analysis.find_by_comment(c["_id"])
        if sa:
            sentiments.append({"comment_id": c["_id"], "sentiment": sa["sentiment"]})

    return {
        "post": {
            "id": post["_id"],
            "user": post["user"],
            "title": post["title"],
            "content": post["content"],
            "timestamp": post["timestamp"].isoformat(),
        },
        "analysis": {
            "fact_density": analysis["fact_density"],
            "intent": analysis["intent"],
            "authorship_quality": analysis["authorship_quality"],
            "vector_dimensions": len(analysis.get("vector", [])),
        },
        "topics": topics,
        "comment_sentiments": sentiments,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Pulse Feed trends")
    parser.add_argument("--skip-analysis", action="store_true", help="Skip post/comment analysis")
    parser.add_argument(
        "--skip-step-1",
        action="store_true",
        help="Skip expensive topic deduplication (state machine step 1)",
    )
    parser.add_argument("--limit-posts", type=int, default=None)
    parser.add_argument("--limit-comments", type=int, default=None)
    parser.add_argument("--force", action="store_true", help="Re-analyze already processed posts")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT,
        help="Directory for trending_post.json and new_post.json",
    )
    args = parser.parse_args()

    app = build_pulse_feed()
    example_post_id: int | None = None

    try:
        post_analysis_repo = app.post_analysis_repo
        post_analysis_repo.ensure_indexes()
        app.post_analysis_topics.ensure_indexes()
        app.comment_analysis.ensure_indexes()
        app.topics.ensure_indexes()

        if not args.skip_analysis:
            print("Analyzing posts...", file=sys.stderr)
            app.post_created_handler.handle_all(
                force=args.force, limit=args.limit_posts
            )

            if not args.force:
                analyzed = app.post_analysis.analyzed_post_ids()
                unanalyzed = app.posts.find_unanalyzed_ids(analyzed)
                if unanalyzed:
                    example_post_id = unanalyzed[0] if False else None

            analyzed_ids = sorted(app.post_analysis.analyzed_post_ids())
            if analyzed_ids:
                example_post_id = analyzed_ids[0]

            print("Analyzing comments...", file=sys.stderr)
            app.comment_created_handler.handle_all_from_db(
                limit=args.limit_comments
            )

        if not args.skip_step_1:
            print("Step 1: Deduplicating topics...", file=sys.stderr)
            merged = app.topic_deduplication.deduplicate()
            print(f"  Merged {merged} duplicate topic(s)", file=sys.stderr)

        print("Step 2: Computing trending topics...", file=sys.stderr)
        ranked_topics = app.trend_computation.compute_top_topics(limit=10)
        if not ranked_topics:
            print("No trending topics found.", file=sys.stderr)
            sys.exit(1)

        for t in ranked_topics:
            print(
                f"  #{t.rank} {t.topic_name} (score={t.trend_score}, posts={t.post_count})",
                file=sys.stderr,
            )

        print("Step 3: Loading trend feeds...", file=sys.stderr)
        top_for_post = ranked_topics[:5]
        feeds = app.trend_feed.load_feeds(top_for_post, limit=100)

        print("Step 4: Generating trending post...", file=sys.stderr)
        trend_post = app.trending_post_generator.generate(top_for_post, feeds)

        output_dir = args.output_dir
        output_dir.mkdir(parents=True, exist_ok=True)

        trending_path = output_dir / "trending_post.json"
        with trending_path.open("w", encoding="utf-8") as f:
            json.dump(trend_post.to_dict(), f, indent=2)
        print(f"Wrote {trending_path}", file=sys.stderr)

        if example_post_id is None:
            ids = app.post_analysis.analyzed_post_ids()
            example_post_id = sorted(ids)[0] if ids else None

        if example_post_id:
            snapshot = serialize_post_snapshot(app, example_post_id)
            new_post_path = output_dir / "new_post.json"
            with new_post_path.open("w", encoding="utf-8") as f:
                json.dump(snapshot, f, indent=2, default=str)
            print(f"Wrote {new_post_path}", file=sys.stderr)

    finally:
        app.connection.close()


if __name__ == "__main__":
    main()
