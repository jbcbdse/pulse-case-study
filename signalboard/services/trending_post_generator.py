from __future__ import annotations

from datetime import datetime, timezone

from signalboard.ai.bedrock import BedrockClient
from signalboard.models.trends import RankedTopic, TrendFeedPost, TrendPost, TrendTopicLink
from signalboard.util.users import format_user


class TrendingPostGeneratorService:
    TOOL_NAME = "submit_trend_post"
    TOOL_SPEC = {
        "toolSpec": {
            "name": TOOL_NAME,
            "description": "Submit generated Pulse Feed trend post",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["title", "content"],
                }
            },
        }
    }

    def __init__(self, bedrock: BedrockClient):
        self._bedrock = bedrock

    def generate(
        self,
        topics: list[RankedTopic],
        feeds: dict[int, list[TrendFeedPost]],
        *,
        top_n: int = 5,
    ) -> TrendPost:
        selected = topics[:top_n]
        topic_links = [
            TrendTopicLink(
                topic_id=t.topic_id,
                topic_name=t.topic_name,
                url=f"/trends/{t.topic_id}",
            )
            for t in selected
        ]

        sections = []
        for topic in selected:
            posts = feeds.get(topic.topic_id, [])[:3]
            post_lines = []
            for p in posts:
                user = format_user(p.user)
                post_lines.append(
                    f"- [{p.title}](/posts/{p.post_id}) by {user} "
                    f"({p.comment_total} comments)"
                )
            posts_text = "\n".join(post_lines) if post_lines else "- (no standout posts)"
            sections.append(
                f"## [{topic.topic_name}](/trends/{topic.topic_id})\n"
                f"Trend score: {topic.trend_score}. Sample posts:\n{posts_text}"
            )

        required_links = ", ".join(
            f"[{t.topic_name}](/trends/{t.topic_id})" for t in selected
        )
        prompt = f"""Write a Pulse Feed trend post for SignalBoard highlighting today's top {len(selected)} trends.

Use engaging prose (not a bullet list sidebar). MUST include markdown links to ALL topics:
{required_links}

You MAY cite trending posts using markdown links like [title](/posts/id).
Refer to users as MrSmith<id> (e.g. MrSmithabc123 from user_abc123).

Trend data:
{chr(10).join(sections)}

Return a compelling title and body in markdown."""

        if self._bedrock.supports_tools:
            result = self._bedrock.invoke_tool(
                prompt,
                tool_name=self.TOOL_NAME,
                tool_spec=self.TOOL_SPEC,
                max_tokens=2048,
            )
            title = result["title"]
            content = result["content"]
        else:
            title = "Pulse Feed: Today's Top Trends"
            content = self._fallback_content(selected, feeds)

        self._ensure_topic_links(content, selected)

        return TrendPost(
            title=title,
            content=content,
            topics=topic_links,
            generated_at=datetime.now(timezone.utc),
        )

    def _ensure_topic_links(self, content: str, topics: list[RankedTopic]) -> None:
        for topic in topics:
            link = f"/trends/{topic.topic_id}"
            if link not in content:
                raise ValueError(f"Generated content missing required link to {topic.topic_name}")

    def _fallback_content(
        self,
        topics: list[RankedTopic],
        feeds: dict[int, list[TrendFeedPost]],
    ) -> str:
        parts = ["Here's what's trending across SignalBoard today.\n"]
        for topic in topics:
            parts.append(f"\n### [{topic.topic_name}](/trends/{topic.topic_id})\n")
            for post in feeds.get(topic.topic_id, [])[:2]:
                user = format_user(post.user)
                parts.append(
                    f"Discussion is heating up around [{post.title}](/posts/{post.post_id}) "
                    f"from {user}.\n"
                )
        return "".join(parts)
