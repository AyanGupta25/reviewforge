"""Small provider boundary, isolated in a killable process with no target code."""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .contracts import CANDIDATE_SCHEMA


class ProviderError(ValueError):
    def __init__(self, code, transient=False):
        super().__init__(code)
        self.transient = transient


@dataclass
class Response:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    output_mode: str = ""


class FakeProvider:
    """Explicit dependency injection for tests, not a silent live-provider fallback."""

    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def complete(self, messages, config, timeout, response_schema=None):
        self.calls.append(messages)
        try:
            result = next(self.responses)
        except StopIteration as exc:
            raise ProviderError("fake_responses_exhausted") from exc
        if isinstance(result, Exception):
            raise result
        return result if isinstance(result, Response) else Response(result)


class LiteLLMProvider:
    def complete(self, messages, config, timeout, response_schema=None):
        root = str(Path(__file__).resolve().parents[1])
        payload = json.dumps(
            {
                "model": config.model,
                "messages": messages,
                "timeout": timeout,
                "max_tokens": config.output_tokens,
                "context_window": config.context_window,
                "structured_output": config.structured_output,
                "schema": response_schema or CANDIDATE_SCHEMA,
            }
        )
        command = (
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "from reviewforge.provider import worker; worker()"
        )
        env = os.environ.copy()
        for name in ("GH_TOKEN", "GITHUB_TOKEN", "ACTIONS_RUNTIME_TOKEN"):
            env.pop(name, None)
        env.update(
            DO_NOT_TRACK="true",
            LITELLM_LOCAL_MODEL_COST_MAP="True",
            LITELLM_MODE="PRODUCTION",
            PYTHON_DOTENV_DISABLED="1",
        )
        try:
            result = subprocess.run(
                [sys.executable, "-I", "-c", command, root],
                input=payload,
                text=True,
                encoding="utf-8",
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
                cwd=root,
                env=env,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ProviderError("provider_timeout", transient=True) from exc
        if result.returncode or len(result.stdout) > 1048576:
            raise ProviderError("provider_process_failed")
        try:
            data = json.loads(result.stdout)
            if "error" in data:
                raise ProviderError(data["error"], data.get("transient", False))
            return Response(
                data["text"],
                data.get("input_tokens"),
                data.get("output_tokens"),
                data.get("output_mode", ""),
            )
        except (KeyError, json.JSONDecodeError) as exc:
            raise ProviderError("provider_protocol_error") from exc


def worker():
    """Only trusted installed tool code runs here; stdout is a bounded JSON protocol."""
    import contextlib

    request = json.loads(sys.stdin.read())
    try:
        with contextlib.redirect_stdout(sys.stderr):
            import litellm

            litellm.telemetry = False
            litellm.suppress_debug_info = True
            litellm.set_verbose = False
            info = litellm.model_cost.get(request["model"], {})
            limit = info.get("max_input_tokens") or info.get("max_tokens")
            from .budget import estimate_tokens

            schema = request.get("schema", CANDIDATE_SCHEMA)
            native = native_output(
                litellm, request["model"], schema, request.get("structured_output", "auto")
            )
            overhead = len(json.dumps(native).encode("utf-8")) if native else 0
            required = estimate_tokens(request["messages"]) + overhead + request["max_tokens"]
            if required > min(limit or request["context_window"], request["context_window"]):
                raise ProviderError("model_context_limit")
            response = litellm.completion(
                model=request["model"],
                messages=request["messages"],
                max_tokens=request["max_tokens"],
                timeout=request["timeout"],
                num_retries=0,
                stream=False,
                **({"response_format": native} if native else {}),
            )
            content = response.choices[0].message.content
            if not isinstance(content, str) or len(content) > 1048576:
                raise ProviderError("invalid_provider_content")
            if getattr(response.choices[0], "finish_reason", None) == "length":
                raise ProviderError("provider_output_truncated")
            usage = getattr(response, "usage", None)
            data = {
                "text": content,
                "input_tokens": getattr(usage, "prompt_tokens", None),
                "output_tokens": getattr(usage, "completion_tokens", None),
                "output_mode": native["type"] if native else "prompt_json",
            }
    except ImportError:
        data = {"error": "missing_litellm_install_project_dependencies"}
    except Exception as exc:
        classified = classify_error(exc)
        data = {"error": str(classified), "transient": classified.transient}
    print(json.dumps(data))


def classify_error(exc):
    """Inspect provider errors internally, but emit only fixed codes, never raw messages."""
    if isinstance(exc, ProviderError):
        return exc
    name = type(exc).__name__
    details = (
        str(exc) + " " + str(getattr(exc, "body", "")) + " " + str(getattr(exc, "code", ""))
    ).lower()
    for code in (
        "credit_balance_exhausted",
        "organization_usage_limit_exceeded",
        "organization_spend_limit_exceeded",
        "project_spend_limit_exceeded",
        "api_key_spend_limit_exceeded",
    ):
        if code in details:
            return ProviderError("provider_" + code)
    if any(
        code in details
        for code in (
            "insufficient_quota",
            "billing_hard_limit_reached",
            "billing_not_active",
            "exceeded your current quota",
        )
    ):
        return ProviderError("provider_insufficient_quota")
    if "invalid_json_schema" in details:
        return ProviderError("provider_invalid_json_schema")
    if name == "AuthenticationError":
        return ProviderError("provider_authentication_failed")
    if name == "PermissionDeniedError":
        return ProviderError("provider_permission_denied")
    if name == "NotFoundError":
        return ProviderError("provider_model_not_found")
    if name == "RateLimitError":
        return ProviderError("provider_rate_limited", transient=True)
    if name in {"Timeout", "APITimeoutError"}:
        return ProviderError("provider_timeout", transient=True)
    if name == "APIConnectionError":
        return ProviderError("provider_connection_failed", transient=True)
    if name in {"ServiceUnavailableError", "InternalServerError"}:
        return ProviderError("provider_service_unavailable", transient=True)
    if name == "BadRequestError":
        return ProviderError("provider_bad_request")
    return ProviderError("provider_request_failed")


def native_output(sdk, model, schema, mode):
    """Negotiate before dispatch; never retry an API request silently with weaker constraints."""
    if mode == "off":
        return None
    try:
        supported = getattr(sdk, "supports_response_schema", lambda **kw: False)(model=model)
        if supported:
            return {
                "type": "json_schema",
                "json_schema": {
                    "name": "reviewforge",
                    "strict": True,
                    "schema": schema,
                },
            }
        params = getattr(sdk, "get_supported_openai_params", lambda **kw: [])(model=model) or []
        if "response_format" in params and mode != "required":
            return {"type": "json_object"}
    except Exception as exc:
        if mode == "required":
            raise ProviderError("structured_output_capability_unknown") from exc
    if mode == "required":
        raise ProviderError("structured_output_not_supported")
    return None
