# Pulse Feed

A single-day learning exercise in system design and implementation for a fictional community platform called **SignalBoard** — a Digg/Reddit-style site focused on emerging technology.

## What I explored

SignalBoard users post and comment, but there are no upvotes. Engagement is measured through comments, views, and view time. The goal was to design **Pulse Feed**: a non-personalized "what's trending" feature that surfaces community-wide topics and highlights quality discussion, similar to a global trending list.

Over one day I worked through:

- **Signal selection** — topic relevance, comment volume and velocity, view trends, information density, authorship quality, and comment sentiment
- **Data model** — normalized schema for posts, analysis, topics, and nightly trend rollups
- **Pipeline design** — event-driven post/comment analysis, client telemetry, and a scheduled trend build
- **Production thinking** — AWS eventing, observability, rollout, and scaling tradeoffs
- **A working prototype** — Python services that analyze posts with Bedrock, compute trends, and generate a prose trending summary

See [design.md](design.md) for the full design write-up.

## Repository layout

| Path | Description |
|------|-------------|
| `design.md` | System design, SQL for trend scoring, infrastructure, and rollout |
| `signalboard/` | Python package — analyzers, handlers, trend computation, feed generation |
| `scripts/` | Import posts, build Pulse Feed, generate synthetic data |
| `tests/` | Unit tests for analyzers, handlers, and trend logic |
| `docker-compose.yml` | Local MongoDB with vector search (`mongot`) |

## Quick start

**Prerequisites:** Python 3.12, [uv](https://docs.astral.sh/uv/), Docker, and AWS credentials for Bedrock (see `.env`).

```bash
# Start MongoDB
docker compose up -d

# Install dependencies
uv sync --extra dev

# Run tests
uv run pytest

# Import posts (expects a posts.jsonl file)
uv run python scripts/import_posts.py path/to/posts.jsonl

# Run the full Pulse Feed pipeline
uv run python scripts/build_pulse_feed.py
```

Sample output from a pipeline run is in [trending_post.md](trending_post.md).

## How trends are scored

Topics are ranked from a 7-day lookback using relevance-weighted engagement across six signals: quality, comment volume, comment frequency, comment trend, view volume, and view trend. Posts dominated by negative sentiment are filtered out before scoring.

The nightly job identifies the top topics, selects representative posts under each, and uses an LLM to write a readable trending summary with links to topic feeds.
