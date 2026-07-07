from unittest.mock import MagicMock

from signalboard.ai.bedrock import BedrockClient
from signalboard.ai.embeddings import EmbeddingService
from signalboard.services.analyzers.topic_embedding_text_generator import TopicEmbeddingTextGenerator


def test_embedding_text_has_no_boilerplate(mock_bedrock, mock_embeddings):
    mock_bedrock.invoke_tool.return_value = {
        "embedding_text": "processor design, x86, ARM, core count, instruction sets"
    }
    generator = TopicEmbeddingTextGenerator(mock_bedrock)

    text = generator.generate(
        topic_name="cpu architecture",
        post_title="GPU compute vs CPU",
        post_excerpt="Discussion of parallel hardware",
        parent_hint="hardware",
    )

    assert "SignalBoard" not in text
    assert "community topic" not in text.lower()
    mock_bedrock.invoke_tool.assert_called_once()
    prompt = mock_bedrock.invoke_tool.call_args[0][0]
    assert "Do NOT include platform names" in prompt


def test_embedding_service_called_with_agent_output(mock_bedrock):
    mock_bedrock.invoke_tool.return_value = {"embedding_text": "llm transformers attention"}
    generator = TopicEmbeddingTextGenerator(mock_bedrock)
    text = generator.generate(
        topic_name="ai",
        post_title="LLM news",
        post_excerpt="New model release",
    )
    embeddings = MagicMock(spec=EmbeddingService)
    embeddings.embed.return_value = [0.1, 0.2]
    vector = embeddings.embed(text)
    embeddings.embed.assert_called_once_with("llm transformers attention")
    assert vector == [0.1, 0.2]
