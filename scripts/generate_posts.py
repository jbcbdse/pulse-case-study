"""Generate mock posts for Pulse Feed POC (raw data only).

Post titles, bodies, and comments are generated via Amazon Bedrock.
Views and timestamps are synthesized programmatically.

Output: posts.jsonl (one complete post per line, append-friendly for resume).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

random.seed(42)

MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
COMMENT_BATCH_SIZE = int(os.getenv("COMMENT_BATCH_SIZE", "25"))
DEFAULT_WORKERS = int(os.getenv("GENERATE_WORKERS", "4"))
OUTPUT_PATH = ROOT / "posts.jsonl"
WRITE_LOCK = threading.Lock()
_thread_local = threading.local()

INTENTS = [
    "informational",
    "anecdotal",
    "discussion",
    "question",
    "instructional",
    "misc",
]

TOPICS = [
    "AI and LLMs",
    "machine learning ops",
    "CPU and GPU hardware",
    "Rust systems programming",
    "Python backend development",
    "Go microservices",
    "Kubernetes and cloud native",
    "DevOps and CI/CD",
    "cybersecurity and CVEs",
    "blockchain and crypto",
    "quantum computing",
    "robotics and automation",
    "edge computing",
    "WebAssembly",
    "PostgreSQL and databases",
    "networking and protocols",
    "open source maintainership",
    "startup engineering",
    "developer tooling",
    "tech industry trends",
]

LENGTH_SPECS = {
    "short": (80, 200),
    "medium": (200, 500),
    "long": (500, 1000),
}

VIEW_PATTERNS = ["viral", "steady", "declining", "flat", "spike"]

INTENT_GUIDANCE = {
    "informational": "News or article-style post sharing concrete facts, specs, releases, or research results.",
    "anecdotal": "Personal experience story from a developer — what happened, what broke, lessons learned.",
    "discussion": "Opinion or debate prompt meant to spark thread discussion; take a stance or ask 'what do you think?'",
    "question": "Genuine question seeking advice, recommendations, or factual answers from the community.",
    "instructional": "How-to guide or tutorial with numbered steps. Describe code in prose; avoid large code blocks.",
    "misc": "Community/meta post — meetups, hiring, off-topic musings, tooling rants, desk setups.",
}

POST_WITH_COMMENTS_TOOL = {
    "toolSpec": {
        "name": "submit_post_with_comments",
        "description": "Submit a SignalBoard forum post and its comment thread",
        "inputSchema": {
            "json": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Concise forum-style headline"},
                    "content": {"type": "string", "description": "Full post body; use newlines for paragraphs"},
                    "comments": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Forum comments, each 1-3 sentences",
                    },
                },
                "required": ["title", "content", "comments"],
            }
        },
    }
}

COMMENTS_TOOL = {
    "toolSpec": {
        "name": "submit_comments",
        "description": "Submit additional forum comments on a post",
        "inputSchema": {
            "json": {
                "type": "object",
                "properties": {
                    "comments": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of comment strings, 1-3 sentences each",
                    }
                },
                "required": ["comments"],
            }
        },
    }
}


@dataclass
class PostSpec:
    index: int
    intent: str
    topic: str
    length: str
    quality: str
    comment_count: int
    comment_tone: str
    view_pattern: str
    total_views: int


def word_count(text: str) -> int:
    return len(text.split())


def rng_for(spec: PostSpec) -> random.Random:
    return random.Random(spec.index + 42)


def bedrock_client():
    region = os.getenv("AWS_REGION", "us-east-1")
    profile = os.getenv("AWS_PROFILE")
    session = boto3.Session(profile_name=profile, region_name=region)
    return session.client("bedrock-runtime")


def get_client():
    if not hasattr(_thread_local, "client"):
        _thread_local.client = bedrock_client()
    return _thread_local.client


def invoke_bedrock(client, prompt: str, max_tokens: int = 8192) -> str:
    for attempt in range(5):
        try:
            response = client.converse(
                modelId=MODEL_ID,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig=inference_config(max_tokens),
            )
            return response["output"]["message"]["content"][0]["text"]
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"ThrottlingException", "ServiceUnavailableException"} and attempt < 4:
                time.sleep(2**attempt)
                continue
            raise
    raise RuntimeError("Bedrock invoke failed after retries")


def invoke_bedrock_tool(
    client,
    prompt: str,
    tool_name: str,
    tool_spec: dict,
    max_tokens: int = 8192,
) -> dict:
    for attempt in range(5):
        try:
            response = client.converse(
                modelId=MODEL_ID,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                toolConfig={
                    "tools": [tool_spec],
                    "toolChoice": {"tool": {"name": tool_name}},
                },
                inferenceConfig=inference_config(max_tokens),
            )
            for block in response["output"]["message"]["content"]:
                if "toolUse" in block and block["toolUse"]["name"] == tool_name:
                    return block["toolUse"]["input"]
            raise ValueError("Model response did not include expected tool use")
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"ThrottlingException", "ServiceUnavailableException"} and attempt < 4:
                time.sleep(2**attempt)
                continue
            raise
    raise RuntimeError("Bedrock tool invoke failed after retries")


def use_tool_calling() -> bool:
    return os.getenv("BEDROCK_USE_TOOLS", "1") == "1" and "claude" in MODEL_ID.lower()


def model_max_tokens(requested: int) -> int:
    if "haiku" in MODEL_ID.lower():
        return min(requested, 4096)
    return requested


def inference_config(max_tokens: int) -> dict:
    cfg = {"maxTokens": model_max_tokens(max_tokens), "temperature": 0.7}
    if "haiku-4-5" not in MODEL_ID.lower():
        cfg["topP"] = 0.9
    return cfg


def parse_jsonl_strings(text: str) -> list[str]:
    lines = []
    for line in text.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("```"):
            continue
        value = json.loads(line)
        if isinstance(value, str):
            lines.append(value.strip())
        elif isinstance(value, dict):
            for key in ("comment", "content", "text"):
                if key in value:
                    lines.append(str(value[key]).strip())
                    break
    if lines:
        return lines

    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1:
        arr = json.loads(text[start : end + 1])
        for item in arr:
            if isinstance(item, str):
                lines.append(item.strip())
            elif isinstance(item, dict):
                for key in ("comment", "content", "text"):
                    if key in item:
                        lines.append(str(item[key]).strip())
                        break
    if not lines:
        raise ValueError(f"No parseable comments found: {text[:300]!r}")
    return lines


def fetch_extra_comments(client, post: dict, tone: str, count: int) -> list[str]:
    if count <= 0:
        return []
    prompt = prompt_for_extra_comments(post, tone, count)
    if use_tool_calling():
        result = invoke_bedrock_tool(
            client, prompt, "submit_comments", COMMENTS_TOOL, model_max_tokens(2048)
        )
        return [str(c).strip() for c in result.get("comments", [])]

    raw = invoke_bedrock(client, prompt, max_tokens=model_max_tokens(2048))
    return parse_jsonl_strings(raw)


def build_post_specs(count: int) -> list[PostSpec]:
    specs: list[PostSpec] = []
    lengths = ["short"] * (count // 5) + ["medium"] * (count // 2) + ["long"] * (count - count // 5 - count // 2)
    random.shuffle(lengths)

    for i in range(count):
        intent = INTENTS[i % len(INTENTS)]
        topic = TOPICS[i % len(TOPICS)]
        length = lengths[i] if i < len(lengths) else random.choice(["short", "medium", "long"])
        quality = "poor" if i % 13 == 0 or (i % 19 == 0 and random.random() > 0.5) else random.choice(
            ["polished", "casual", "casual"]
        )

        comment_count = random.randint(0, 45)
        if i % 7 == 0:
            comment_count = random.randint(30, 45)
        if i % 23 == 0:
            comment_count = 0

        comment_tone = random.choice(["positive", "negative", "mixed", "neutral"])
        if i % 9 == 0:
            comment_tone = "negative"
        if i % 5 == 0:
            comment_tone = "positive"

        total_views = random.randint(20, 15000)
        view_pattern = VIEW_PATTERNS[i % len(VIEW_PATTERNS)]
        if total_views > 8000:
            view_pattern = random.choice(["viral", "spike"])

        specs.append(
            PostSpec(
                index=i,
                intent=intent,
                topic=topic,
                length=length,
                quality=quality,
                comment_count=comment_count,
                comment_tone=comment_tone,
                view_pattern=view_pattern,
                total_views=total_views,
            )
        )
    return specs


def tone_guide(tone: str) -> str:
    return {
        "positive": "Mostly supportive, appreciative, agreeing.",
        "negative": "Mostly skeptical, critical, disagreeing, or calling out flaws.",
        "mixed": "Mix of agreement, questions, caveats, and pushback.",
        "neutral": "Mostly factual follow-ups, questions, links, brief reactions.",
    }[tone]


def prompt_for_post_with_comments(spec: PostSpec) -> str:
    lo, hi = LENGTH_SPECS[spec.length]
    quality_note = {
        "polished": "Well-written, clear grammar, professional tone.",
        "casual": "Casual forum voice, contractions OK, minor typos acceptable.",
        "poor": "Low quality: bad spelling, missing punctuation, rambling, low substance.",
    }[spec.quality]
    comment_line = (
        f"Also write exactly {spec.comment_count} forum comments ({tone_guide(spec.comment_tone)})."
        if spec.comment_count
        else "Use an empty comments array."
    )
    return f"""Write one realistic SignalBoard forum post (2010s Slashdot / early Reddit style, emerging tech focus).

intent: {spec.intent} — {INTENT_GUIDANCE[spec.intent]}
topic: {spec.topic}
length: {lo}-{hi} words
style: {quality_note}
{comment_line}

Each comment should be 1-3 sentences with varied voices. No usernames in comment text.
Include specific tech details in the post where appropriate.
If you mention code, describe it in prose rather than pasting multi-line source.
"""


def prompt_for_extra_comments(post: dict, tone: str, count: int) -> str:
    excerpt = post["content"][:800]
    return f"""Write exactly {count} additional realistic forum comments on this SignalBoard post.

Title: {post["title"]}
Post excerpt: {excerpt}
Tone: {tone_guide(tone)}

These must differ from typical first-pass comments — more follow-ups, deeper replies, or new angles.
Return via the submit_comments tool.
"""


def generate_views(post_time: datetime, pattern: str, total_views: int, rng: random.Random) -> list[dict]:
    hours = rng.randint(12, 72)
    views = []
    remaining = total_views
    for i in range(hours):
        hour = post_time + timedelta(hours=i)
        if hour > datetime.now(timezone.utc):
            break
        progress = i / max(hours - 1, 1)
        if pattern == "viral":
            weight = progress**1.8
        elif pattern == "declining":
            weight = (1 - progress) ** 1.2
        elif pattern == "spike":
            weight = math.exp(-((progress - 0.3) ** 2) / 0.02)
        elif pattern == "flat":
            weight = 1.0
        else:
            weight = 0.5 + 0.5 * progress
        hour_views = max(1, int(total_views * weight / hours * rng.uniform(0.6, 1.4)))
        hour_views = min(hour_views, remaining)
        remaining -= hour_views
        views.append(
            {
                "hour": hour.isoformat(),
                "view_count": hour_views,
                "average_view_time": round(rng.uniform(3, 180), 1),
            }
        )
    return views


def comment_timestamps(post_time: datetime, count: int, rng: random.Random) -> list[datetime]:
    now = datetime.now(timezone.utc)
    span_hours = max((now - post_time).total_seconds() / 3600, 1)
    times = []
    for _ in range(count):
        t = post_time + timedelta(hours=rng.expovariate(1 / (span_hours * 0.3)))
        if t > now:
            t = now - timedelta(minutes=rng.randint(5, 500))
        times.append(t)
    times.sort()
    return times


def build_comments(post_id: int, post_time: datetime, texts: list[str], rng: random.Random) -> list[dict]:
    return [
        {
            "id": post_id * 1000 + i + 1,
            "post": post_id,
            "user": f"user_{uuid.uuid4().hex[:8]}",
            "timestamp": ts.isoformat(),
            "content": text,
        }
        for i, (text, ts) in enumerate(zip(texts, comment_timestamps(post_time, len(texts), rng)))
    ]


def fetch_post_with_comments(client, spec: PostSpec) -> tuple[dict, list[str]]:
    lo, _ = LENGTH_SPECS[spec.length]
    max_tokens = 8192 if spec.length == "long" else 6144 if spec.length == "medium" else 4096
    prompt = prompt_for_post_with_comments(spec)

    for attempt in range(3):
        if use_tool_calling():
            result = invoke_bedrock_tool(
                client,
                prompt,
                "submit_post_with_comments",
                POST_WITH_COMMENTS_TOOL,
                model_max_tokens(max_tokens),
            )
        else:
            raise RuntimeError("Combined generation requires Claude tool calling")

        title = str(result.get("title", "")).strip()
        content = str(result.get("content", "")).strip()
        comments = [str(c).strip() for c in result.get("comments", []) if str(c).strip()]
        wc = word_count(content)
        if title and content and (wc >= lo * 0.7 or attempt == 2):
            return {"title": title, "content": content}, comments
        print(f"  Retry {attempt + 1}: post {spec.index + 1} only {wc} words", flush=True)

    return {"title": title, "content": content}, comments


def supplement_comments(
    client, post: dict, spec: PostSpec, texts: list[str]
) -> list[str]:
    needed = spec.comment_count - len(texts)
    while needed > 0:
        batch_size = min(COMMENT_BATCH_SIZE, needed)
        batch = fetch_extra_comments(client, post, spec.comment_tone, batch_size)
        texts.extend(batch)
        needed = spec.comment_count - len(texts)
        if not batch:
            break
    return texts[: spec.comment_count]


def build_post(spec: PostSpec) -> dict:
    client = get_client()
    rng = rng_for(spec)
    generated, comment_texts = fetch_post_with_comments(client, spec)

    post_age_hours = rng.randint(6, 168)
    post_time = datetime.now(timezone.utc) - timedelta(hours=post_age_hours)
    post_id = spec.index + 1

    post = {
        "id": post_id,
        "user": f"user_{uuid.uuid4().hex[:8]}",
        "title": generated["title"],
        "content": generated["content"],
        "timestamp": post_time.isoformat(),
        "views": generate_views(post_time, spec.view_pattern, spec.total_views, rng),
        "comments": [],
    }

    if spec.comment_count > 0:
        if len(comment_texts) < spec.comment_count:
            comment_texts = supplement_comments(client, post, spec, comment_texts)
        while len(comment_texts) < spec.comment_count:
            comment_texts.append(comment_texts[-1] if comment_texts else "Interesting thread.")
        post["comments"] = build_comments(post_id, post_time, comment_texts[: spec.comment_count], rng)

    return post


def load_existing_ids(path: Path) -> set[int]:
    ids: set[int] = set()
    if not path.exists():
        return ids
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                ids.add(json.loads(line)["id"])
    return ids


def append_post(path: Path, post: dict) -> None:
    with WRITE_LOCK:
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(post, ensure_ascii=False) + "\n")


def generate_one(spec: PostSpec, output_path: Path, count: int) -> tuple[int, str | None]:
    post_id = spec.index + 1
    try:
        post = build_post(spec)
        append_post(output_path, post)
        msg = f"post {post_id}/{count}: {word_count(post['content'])} words, {len(post['comments'])} comments"
        return post_id, msg
    except Exception as exc:
        return post_id, f"FAILED post {post_id}: {exc}"


def generate_posts(count: int, resume: bool, output_path: Path, workers: int) -> int:
    specs = build_post_specs(count)
    existing_ids = load_existing_ids(output_path) if resume else set()

    if resume and existing_ids:
        print(f"Resuming from {output_path}: {len(existing_ids)} posts already written")
    elif not resume and output_path.exists():
        output_path.unlink()
        existing_ids = set()

    pending = [spec for spec in specs[:count] if spec.index + 1 not in existing_ids]
    if not pending:
        return len(existing_ids)

    print(f"Workers: {workers} | Comment batch size: {COMMENT_BATCH_SIZE}")
    failures = 0
    completed = 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(generate_one, spec, output_path, count): spec for spec in pending
        }
        for future in as_completed(futures):
            post_id, msg = future.result()
            completed += 1
            if msg and msg.startswith("FAILED"):
                failures += 1
                print(f"  {msg}", file=sys.stderr, flush=True)
            else:
                print(f"  [{completed}/{len(pending)}] {msg}", flush=True)

    if failures:
        print(f"\n{failures} post(s) failed — re-run with --resume to retry gaps", file=sys.stderr)

    return len(load_existing_ids(output_path))


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SignalBoard mock posts via Bedrock")
    parser.add_argument("--count", type=int, default=1000, help="Number of posts (default: 1000)")
    parser.add_argument("--resume", action="store_true", help="Resume from existing posts.jsonl")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="Parallel workers (default: 4)")
    parser.add_argument(
        "--output", type=Path, default=OUTPUT_PATH, help="Output JSONL path (default: posts.jsonl)"
    )
    args = parser.parse_args()

    print(f"Model: {MODEL_ID}")
    print(f"Profile: {os.getenv('AWS_PROFILE', '(default)')}")
    print(f"Region: {os.getenv('AWS_REGION', 'us-east-1')}")
    print(f"Output: {args.output}")
    print(f"Generating {args.count} posts...\n")

    written = generate_posts(args.count, args.resume, args.output, args.workers)
    print(f"\nWrote {written} posts to {args.output}")


if __name__ == "__main__":
    main()
