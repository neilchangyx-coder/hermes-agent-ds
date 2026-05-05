from __future__ import annotations

import hashlib
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from run_agent import AIAgent


def _build_agent(*, api_key: str = "test-key", provider: str = "custom") -> AIAgent:
    with (
        patch("run_agent.get_tool_definitions", return_value=[]),
        patch("run_agent.check_toolset_requirements", return_value={}),
        patch("run_agent.OpenAI"),
        patch("hermes_logging.setup_logging"),
    ):
        agent = AIAgent(
            api_key=api_key,
            provider=provider,
            base_url="https://example.invalid/v1",
            model="test-model",
            quiet_mode=True,
            skip_context_files=True,
            skip_memory=True,
        )
    agent.api_key = api_key
    agent._interrupt_requested = False
    agent._touch_activity = lambda *_args, **_kwargs: None
    agent._capture_rate_limits = lambda *_args, **_kwargs: None
    return agent


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]


def test_interruptible_api_call_gates_chat_completions_requests(monkeypatch):
    import run_agent

    agent = _build_agent()
    agent.api_mode = "chat_completions"

    captured: list[tuple[str, str, int]] = []

    @contextmanager
    def _fake_gate(provider: str, key: str, estimated_tokens: int = 0):
        captured.append((provider, key, estimated_tokens))
        yield

    response = SimpleNamespace(ok=True)
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = response

    monkeypatch.setattr(run_agent.provider_limiter, "gate", _fake_gate)
    with (
        patch.object(agent, "_create_request_openai_client", return_value=mock_client),
        patch.object(agent, "_close_request_openai_client"),
    ):
        result = agent._interruptible_api_call(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "max_tokens": 25,
            }
        )

    assert result is response
    assert captured == [("custom", _fingerprint("test-key"), captured[0][2])]
    assert captured[0][2] > 25


def test_interruptible_streaming_api_call_gates_chat_completion_streams(monkeypatch):
    import run_agent

    agent = _build_agent()
    agent.api_mode = "chat_completions"

    captured: list[tuple[str, str, int]] = []

    @contextmanager
    def _fake_gate(provider: str, key: str, estimated_tokens: int = 0):
        captured.append((provider, key, estimated_tokens))
        yield

    chunks = iter(
        [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(
                            content="Hello",
                            tool_calls=None,
                            reasoning_content=None,
                            reasoning=None,
                        ),
                        finish_reason=None,
                    )
                ],
                model="test-model",
                usage=None,
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(
                            content=" world",
                            tool_calls=None,
                            reasoning_content=None,
                            reasoning=None,
                        ),
                        finish_reason="stop",
                    )
                ],
                model="test-model",
                usage=None,
            ),
        ]
    )
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = chunks

    monkeypatch.setattr(run_agent.provider_limiter, "gate", _fake_gate)
    with (
        patch.object(agent, "_create_request_openai_client", return_value=mock_client),
        patch.object(agent, "_close_request_openai_client"),
    ):
        response = agent._interruptible_streaming_api_call(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "max_tokens": 40,
            }
        )

    assert response.choices[0].message.content == "Hello world"
    assert captured == [("custom", _fingerprint("test-key"), captured[0][2])]
    assert captured[0][2] > 40


def test_interruptible_streaming_api_call_gates_anthropic_streams(monkeypatch):
    import run_agent

    agent = _build_agent(provider="")
    agent.api_mode = "anthropic_messages"

    captured: list[tuple[str, str, int]] = []

    @contextmanager
    def _fake_gate(provider: str, key: str, estimated_tokens: int = 0):
        captured.append((provider, key, estimated_tokens))
        yield

    events = [
        SimpleNamespace(
            type="content_block_delta",
            delta=SimpleNamespace(type="text_delta", text="hello"),
        ),
    ]
    final_message = SimpleNamespace(content=[], stop_reason="end_turn")
    mock_stream = MagicMock()
    mock_stream.__enter__ = MagicMock(return_value=mock_stream)
    mock_stream.__exit__ = MagicMock(return_value=False)
    mock_stream.__iter__ = MagicMock(return_value=iter(events))
    mock_stream.get_final_message.return_value = final_message
    agent._anthropic_client = MagicMock()
    agent._anthropic_client.messages.stream.return_value = mock_stream

    monkeypatch.setattr(run_agent.provider_limiter, "gate", _fake_gate)

    response = agent._interruptible_streaming_api_call(
        {
            "messages": [{"role": "user", "content": "hello"}],
            "max_tokens": 20,
        }
    )

    assert response is final_message
    assert captured == [("anthropic", _fingerprint("test-key"), captured[0][2])]
    assert captured[0][2] > 20


def test_interruptible_streaming_api_call_gates_bedrock_streams(monkeypatch):
    import agent.bedrock_adapter as bedrock_adapter
    import run_agent

    agent = _build_agent(provider="bedrock")
    agent.api_mode = "bedrock_converse"

    captured: list[tuple[str, str, int]] = []

    @contextmanager
    def _fake_gate(provider: str, key: str, estimated_tokens: int = 0):
        captured.append((provider, key, estimated_tokens))
        yield

    fake_client = MagicMock()
    fake_client.converse_stream.return_value = {"stream": True}

    monkeypatch.setattr(run_agent.provider_limiter, "gate", _fake_gate)
    monkeypatch.setattr(
        bedrock_adapter,
        "_get_bedrock_runtime_client",
        lambda _region: fake_client,
    )
    monkeypatch.setattr(
        bedrock_adapter,
        "stream_converse_with_callbacks",
        lambda *_args, **_kwargs: {"ok": True},
    )

    response = agent._interruptible_streaming_api_call(
        {
            "messages": [{"role": "user", "content": "hello"}],
            "max_tokens": 20,
        }
    )

    assert response == {"ok": True}
    assert captured == [("bedrock", _fingerprint("test-key"), captured[0][2])]
    assert captured[0][2] > 20


def test_agent_init_reloads_provider_limiter_config(monkeypatch):
    import run_agent

    calls: list[str] = []
    monkeypatch.setattr(run_agent.provider_limiter, "load_config", lambda: calls.append("loaded"))

    _build_agent()

    assert calls == ["loaded"]
