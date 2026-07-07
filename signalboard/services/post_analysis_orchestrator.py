from __future__ import annotations

from signalboard.models.analysis import PostAnalysisResult
from signalboard.repositories.post_analysis import PostAnalysisRepository
from signalboard.repositories.posts import PostRepository
from signalboard.services.analyzers.post_authorship_quality_analyzer import PostAuthorshipQualityAnalyzer
from signalboard.services.analyzers.post_density_analyzer import PostDensityAnalyzer
from signalboard.services.analyzers.post_intent_analyzer import PostIntentAnalyzer
from signalboard.services.analyzers.post_topic_analyzer import PostTopicAnalyzer
from signalboard.services.analyzers.post_vector_generator import PostVectorGenerator


class PostAnalysisOrchestrator:
    def __init__(
        self,
        posts: PostRepository,
        post_analysis: PostAnalysisRepository,
        density: PostDensityAnalyzer,
        intent: PostIntentAnalyzer,
        authorship: PostAuthorshipQualityAnalyzer,
        topics: PostTopicAnalyzer,
        vectors: PostVectorGenerator,
    ):
        self._posts = posts
        self._post_analysis = post_analysis
        self._density = density
        self._intent = intent
        self._authorship = authorship
        self._topics = topics
        self._vectors = vectors

    def analyzed_post_ids(self) -> set[int]:
        return self._post_analysis.analyzed_ids()

    def is_analyzed(self, post_id: int) -> bool:
        return self._post_analysis.exists(post_id)

    def analyze_post(self, post_id: int, *, force: bool = False) -> PostAnalysisResult | None:
        if not force and self.is_analyzed(post_id):
            return None

        post = self._posts.find_by_id(post_id)
        if not post:
            raise ValueError(f"Post {post_id} not found")

        intent = self._intent.analyze(post)
        fact_density = self._density.analyze(post)
        authorship_quality = self._authorship.analyze(post)
        topic_links = self._topics.analyze(post)
        vector = self._vectors.analyze(post, intent)

        self._post_analysis.upsert(
            post_id,
            fact_density=fact_density,
            intent=intent.value,
            authorship_quality=authorship_quality,
            vector=vector,
        )

        return PostAnalysisResult(
            post_id=post_id,
            fact_density=fact_density,
            intent=intent,
            authorship_quality=authorship_quality,
            vector=vector,
            topics=topic_links,
        )
