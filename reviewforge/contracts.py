"""Versioned JSON contracts shared by providers, consumers, and evaluation."""

from copy import deepcopy

from . import SCHEMA_VERSION
from .schemas import CATEGORIES, SEVERITIES


def obj(properties):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def string(**constraints):
    return {"type": "string", **constraints}


def array(items, **constraints):
    return {"type": "array", "items": items, **constraints}


LOCATION = obj(
    {
        "path": string(minLength=1),
        "side": string(enum=["LEFT", "RIGHT"]),
        "start_line": {"type": "integer", "minimum": 1},
        "end_line": {"type": "integer", "minimum": 1},
    }
)
CANDIDATE = obj(
    {
        **LOCATION["properties"],
        "severity": string(enum=list(SEVERITIES)),
        "category": string(enum=list(CATEGORIES)),
        "confidence": string(enum=["high", "medium", "low"]),
        **{
            name: string(minLength=1, maxLength=limit)
            for name, limit in {
                "title": 200,
                "body": 3000,
                "trigger": 1000,
                "impact": 1000,
                "suggestion": 2000,
            }.items()
        },
        "evidence": array(LOCATION, minItems=1, maxItems=8),
    }
)
CANDIDATE_SCHEMA = obj({"findings": array(CANDIDATE, maxItems=20)})
VERIFICATION_SCHEMA = obj(
    {
        "decisions": array(
            obj(
                {
                    "id": string(),
                    "verdict": string(enum=["keep", "dismiss"]),
                    "reason": string(minLength=1, maxLength=1000),
                }
            ),
            maxItems=20,
        )
    }
)


def report_schema():
    """JSON Schema for the persisted report; providers only receive candidate schemas."""
    finding = obj({**CANDIDATE["properties"], "id": string(pattern="^[0-9a-f]{20}$")})
    segment = obj(
        {
            "id": string(),
            "status": string(enum=["planned", "reviewed", "deferred", "failed"]),
            "reason": string(),
        }
    )
    coverage = obj(
        {
            "path": string(),
            "old_path": string(),
            "change": string(),
            "status": string(enum=["planned", "reviewed", "excluded", "partial", "deferred"]),
            "reason": string(),
            "segments": array(segment),
        }
    )
    schema = obj(
        {
            "schema_version": string(const=SCHEMA_VERSION),
            "tool_version": string(),
            "prompt_version": string(),
            "run_id": string(),
            "status": string(enum=["complete", "partial", "failed", "no_changes"]),
            "summary": string(),
            "revisions": obj(
                {
                    name: string()
                    for name in ("requested_base", "requested_head", "base", "head", "merge_base")
                }
            ),
            "findings": array(finding),
            "coverage": obj({"files": array(coverage), "context_only_files": array(string())}),
            "usage": obj(
                {
                    "model": string(),
                    "attempts": {"type": "integer", "minimum": 0},
                    "estimated_input_tokens": {"type": "integer", "minimum": 0},
                    "estimator": string(),
                    "actual_input_tokens": {"type": ["integer", "null"], "minimum": 0},
                    "actual_output_tokens": {"type": ["integer", "null"], "minimum": 0},
                    "duration_seconds": {"type": "number", "minimum": 0},
                    "output_modes": array(string()),
                }
            ),
            **{
                name: {"type": "integer", "minimum": 0}
                for name in (
                    "rejected_candidates",
                    "suppressed_candidates",
                    "omitted_findings",
                )
            },
            "verification": obj(
                {
                    "enabled": {"type": "boolean"},
                    "assessed": {"type": "integer", "minimum": 0},
                    "dismissed": {"type": "integer", "minimum": 0},
                }
            ),
            "warnings": array(string()),
            "errors": array(string()),
        }
    )
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "ReviewForge report " + SCHEMA_VERSION
    # Demonstration metadata is emitted only by the explicitly synthetic example generator.
    schema["properties"]["demonstration"] = {"type": "boolean"}
    return schema


def get_schema(kind):
    return deepcopy(
        {
            "candidate": CANDIDATE_SCHEMA,
            "verification": VERIFICATION_SCHEMA,
            "report": report_schema(),
        }[kind]
    )
