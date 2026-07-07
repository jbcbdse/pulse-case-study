from __future__ import annotations

import sys

from signalboard.models.events import PostCreatedEvent
from signalboard.services.post_analysis_orchestrator import PostAnalysisOrchestrator


class PostCreatedHandler:
    def __init__(self, orchestrator: PostAnalysisOrchestrator, posts_repo):
        self._orchestrator = orchestrator
        self._posts = posts_repo

    def handle(self, event: PostCreatedEvent, *, force: bool = False):
        return self._orchestrator.analyze_post(event.post_id, force=force)

    def handle_all(self, *, force: bool = False, limit: int | None = None) -> int:
        analyzed = self._orchestrator.analyzed_post_ids()
        if force:
            post_ids = self._posts.find_all_ids()
        else:
            post_ids = self._posts.find_unanalyzed_ids(analyzed)

        if limit:
            post_ids = post_ids[:limit]

        processed = 0
        for i, post_id in enumerate(post_ids, 1):
            self.handle(PostCreatedEvent(post_id=post_id), force=force)
            processed += 1
            if i % 10 == 0 or i == len(post_ids):
                print(f"  Analyzed {i}/{len(post_ids)} posts", file=sys.stderr)

        return processed
