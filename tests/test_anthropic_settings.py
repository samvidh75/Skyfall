"""What a Claude request asks for: little thinking, and instructions kept in the cache."""
import pytest

from skyfall.providers.anthropic import THINKING_HEADROOM, build_payload
from skyfall.types import Message


def payload(model):
    return build_payload(model, [Message("system", "rules"), Message("user", "hi")], [], 500)


@pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-opus-5-6", "claude-sonnet-5", "claude-sonnet-4-6"])
def test_models_that_think_are_told_to_think_little(model):
    p = payload(model)
    assert p["output_config"] == {"effort": "low"} and p["max_tokens"] == 500 + THINKING_HEADROOM


@pytest.mark.parametrize("model", ["claude-haiku-4-5", "claude-sonnet-4-5", "claude-3-5-sonnet-latest"])
def test_older_models_are_not_sent_a_setting_they_refuse(model):
    p = payload(model)
    assert "output_config" not in p and p["max_tokens"] == 500


def test_instructions_are_cached_and_no_sampling_is_sent():
    p = payload("claude-haiku-5-5")
    assert p["system"] == [{"type": "text", "text": "rules", "cache_control": {"type": "ephemeral"}}]
    assert not {"temperature", "top_p", "top_k", "thinking"} & set(p)
