import io
import json
import sys
from types import SimpleNamespace

import pytest

from reviewforge import provider


@pytest.mark.parametrize(
    "code",
    [
        "credit_balance_exhausted",
        "organization_usage_limit_exceeded",
        "organization_spend_limit_exceeded",
        "project_spend_limit_exceeded",
        "api_key_spend_limit_exceeded",
    ],
)
def test_billing_and_spend_limits_are_not_retried_as_rate_limits(code):
    exception_type = type("RateLimitError", (Exception,), {})
    error = provider.classify_error(exception_type(code))
    assert str(error) == "provider_" + code and not error.transient


@pytest.mark.parametrize(
    "name,message,expected,transient",
    [
        (
            "RateLimitError",
            "insufficient_quota: private-provider-detail",
            "provider_insufficient_quota",
            False,
        ),
        ("RateLimitError", "temporary rate limit", "provider_rate_limited", True),
        ("APIConnectionError", "connection failed", "provider_connection_failed", True),
        ("AuthenticationError", "invalid private-key", "provider_authentication_failed", False),
    ],
)
def test_error_classification_never_exposes_provider_text(name, message, expected, transient):
    exception_type = type(name, (Exception,), {})
    error = provider.classify_error(exception_type(message))
    assert str(error) == expected and error.transient is transient
    assert message not in str(error)


def test_worker_uses_single_bounded_completion(monkeypatch, capsys):
    calls = []

    def completion(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content='{"findings":[]}'), finish_reason="stop"
                )
            ],
            usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7),
        )

    sdk = SimpleNamespace(model_cost={"fake": {"max_input_tokens": 16000}}, completion=completion)
    monkeypatch.setitem(sys.modules, "litellm", sdk)
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {
                    "model": "fake",
                    "messages": [],
                    "timeout": 3,
                    "max_tokens": 2000,
                    "context_window": 16384,
                }
            )
        ),
    )
    provider.worker()
    output = json.loads(capsys.readouterr().out)
    assert output["input_tokens"] == 11 and output["output_tokens"] == 7
    assert len(calls) == 1
    assert calls[0]["num_retries"] == 0 and calls[0]["timeout"] == 3
    assert not sdk.telemetry and not sdk.set_verbose
    assert "tools" not in calls[0]


def test_worker_context_guard_precedes_network(monkeypatch, capsys):
    def forbidden(**kwargs):
        raise AssertionError("Must not dispatch an oversized request")

    sdk = SimpleNamespace(model_cost={"tiny": {"max_input_tokens": 5}}, completion=forbidden)
    monkeypatch.setitem(sys.modules, "litellm", sdk)
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {
                    "model": "tiny",
                    "messages": [],
                    "timeout": 3,
                    "max_tokens": 2000,
                    "context_window": 16384,
                }
            )
        ),
    )
    provider.worker()
    assert json.loads(capsys.readouterr().out)["error"] == "model_context_limit"


def test_parent_disables_dotenv_and_remote_metadata(monkeypatch):
    from reviewforge.config import Config

    def run(command, **kwargs):
        assert kwargs["env"]["LITELLM_MODE"] == "PRODUCTION"
        assert kwargs["env"]["PYTHON_DOTENV_DISABLED"] == "1"
        assert kwargs["env"]["LITELLM_LOCAL_MODEL_COST_MAP"] == "True"
        assert "-I" in command
        return SimpleNamespace(returncode=0, stdout='{"text":"{\\"findings\\":[]}"}')

    monkeypatch.setattr(provider.subprocess, "run", run)
    response = provider.LiteLLMProvider().complete([], Config(model="fake"), 1)
    assert json.loads(response.text) == {"findings": []}


@pytest.mark.parametrize(
    "supports_schema,supports_json,expected",
    [
        (True, True, "json_schema"),
        (False, True, "json_object"),
        (False, False, "prompt_json"),
    ],
)
def test_worker_passes_negotiated_format_to_sdk(
    monkeypatch, capsys, supports_schema, supports_json, expected
):
    calls = []

    def completion(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content='{"findings":[]}'), finish_reason="stop"
                )
            ],
            usage=None,
        )

    sdk = SimpleNamespace(
        model_cost={},
        completion=completion,
        supports_response_schema=lambda **kw: supports_schema,
        get_supported_openai_params=lambda **kw: ["response_format"] if supports_json else [],
    )
    monkeypatch.setitem(sys.modules, "litellm", sdk)
    request = {
        "model": "fake",
        "messages": [],
        "timeout": 1,
        "max_tokens": 2000,
        "context_window": 16384,
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request)))
    provider.worker()
    result = json.loads(capsys.readouterr().out)
    assert result["output_mode"] == expected
    if expected == "prompt_json":
        assert "response_format" not in calls[0]
    else:
        assert calls[0]["response_format"]["type"] == expected
