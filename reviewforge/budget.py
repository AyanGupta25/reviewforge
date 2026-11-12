import json
import time

from .contracts import CANDIDATE_SCHEMA


def estimate_tokens(messages):
    # One UTF-8 byte per token plus envelope overhead: deliberately conservative,
    # deterministic, offline, and independent of provider tokenizer downloads.
    return len(json.dumps(messages, ensure_ascii=True).encode("utf-8")) + 64


class BudgetExceeded(ValueError):
    pass


class Budget:
    def __init__(self, config, started=None):
        self.config = config
        self.started = started or time.monotonic()
        self.attempts = 0
        self.input_tokens = 0
        self.actual_input = 0
        self.actual_output = 0
        self.usage_known = True
        self.output_modes = set()

    def remaining(self):
        return self.config.deadline - (time.monotonic() - self.started)

    def reserve(self, messages, response_schema=None):
        overhead = schema_overhead(self.config, response_schema)
        tokens = estimate_tokens(messages) + overhead
        if self.remaining() <= 0:
            raise BudgetExceeded("run_deadline")
        if self.attempts >= self.config.max_requests:
            raise BudgetExceeded("request_limit")
        if self.input_tokens + tokens > self.config.max_input_tokens:
            raise BudgetExceeded("input_token_limit")
        if estimate_tokens(messages) > self.config.chunk_tokens:
            raise BudgetExceeded("chunk_context_limit")
        if tokens + self.config.output_tokens > self.config.context_window:
            raise BudgetExceeded("model_context_limit")
        self.attempts += 1
        self.input_tokens += tokens

    def usage(self, model):
        return {
            "model": model,
            "attempts": self.attempts,
            "estimated_input_tokens": self.input_tokens,
            "estimator": "UTF-8 bytes of escaped JSON plus 64 (conservative)",
            "actual_input_tokens": self.actual_input if self.usage_known else None,
            "actual_output_tokens": self.actual_output if self.usage_known else None,
            "duration_seconds": round(time.monotonic() - self.started, 3),
            "output_modes": sorted(self.output_modes),
        }


def schema_overhead(config, schema=None):
    if config.structured_output == "off":
        return 0
    envelope = {
        "type": "json_schema",
        "json_schema": {
            "name": "reviewforge",
            "strict": True,
            "schema": schema or CANDIDATE_SCHEMA,
        },
    }
    return len(json.dumps(envelope).encode("utf-8")) + 64
