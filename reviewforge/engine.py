import time
import uuid
from dataclasses import asdict

from . import PROMPT_VERSION, SCHEMA_VERSION, __version__
from .budget import Budget, BudgetExceeded
from .contracts import VERIFICATION_SCHEMA
from .prompts import messages_for
from .provider import ProviderError
from .validation import (
    InvalidResponse,
    deduplicate,
    parse_response,
    validate_candidates,
    verify_decisions,
)


def request_validated(make_messages, validate, config, provider, budget, schema=None):
    """All review, repair, retry, and verification attempts share this single budget."""
    repair, retries = False, 0
    last_failure = None
    while True:
        try:
            messages = make_messages(repair)
            try:
                budget.reserve(messages, schema)
            except BudgetExceeded as exc:
                if last_failure is not None:
                    raise BudgetExceeded(str(exc)) from last_failure
                raise
            kwargs = {"response_schema": schema} if schema is not None else {}
            response = provider.complete(
                messages, config, min(config.timeout, budget.remaining()), **kwargs
            )
            last_failure = None
            if response.input_tokens is None or response.output_tokens is None:
                budget.usage_known = False
            else:
                budget.actual_input += response.input_tokens
                budget.actual_output += response.output_tokens
            if response.output_mode:
                budget.output_modes.add(response.output_mode)
            if budget.remaining() <= 0:
                raise BudgetExceeded("run_deadline")
            return validate(response.text)
        except InvalidResponse as exc:
            last_failure = exc
            if repair:
                raise
            repair = True
        except ProviderError as exc:
            last_failure = exc
            budget.usage_known = False
            if not exc.transient or retries >= 2 or budget.remaining() <= 1:
                raise
            retries += 1
            time.sleep(min(0.25 * 2**retries, max(0, budget.remaining())))


def review(plan, config, provider):
    budget = Budget(config, plan.started)
    findings, errors = [], []
    rejected = suppressed = 0
    assessed = dismissed = 0
    segments = {segment["id"]: segment for file in plan.files for segment in file.segments}
    fatal = False
    for chunk in plan.chunks:
        segment = segments[chunk.id]
        if fatal:
            segment.update(status="failed", reason="provider_unavailable")
            continue
        verifying = False
        try:
            accepted, bad, low = request_validated(
                lambda repair: messages_for(chunk, repair),
                lambda text: validate_candidates(parse_response(text), chunk),
                config,
                provider,
                budget,
            )
            rejected += bad
            suppressed += low
            if config.verify_findings and accepted:
                verifying = True
                accepted = deduplicate(accepted)
                before = len(accepted)
                accepted = request_validated(
                    lambda repair: messages_for(chunk, repair, accepted),
                    lambda text: verify_decisions(text, accepted),
                    config,
                    provider,
                    budget,
                    VERIFICATION_SCHEMA,
                )
                assessed += before
                dismissed += before - len(accepted)
            findings.extend(accepted)
            segment.update(
                status="failed" if bad else "reviewed", reason="invalid_locations" if bad else ""
            )
        except InvalidResponse:
            segment.update(
                status="failed",
                reason="invalid_verification" if verifying else "invalid_model_output",
            )
        except BudgetExceeded as exc:
            segment.update(status="deferred", reason=str(exc))
            if isinstance(exc.__cause__, ProviderError):
                errors.append(str(exc.__cause__))
            elif isinstance(exc.__cause__, InvalidResponse):
                errors.append("invalid_model_output")
        except ProviderError as exc:
            segment.update(status="failed", reason=str(exc))
            errors.append(str(exc))
            if not exc.transient:
                fatal = True
    for file in plan.files:
        if file.status != "planned":
            continue
        states = {segment["status"] for segment in file.segments}
        file.status = "reviewed" if states == {"reviewed"} else "partial"
        if file.status == "partial":
            file.reason = "incomplete_segments"
    success = sum(seg["status"] == "reviewed" for seg in segments.values())
    incomplete = any(file.status in {"partial", "deferred"} for file in plan.files)
    failed = any(seg["status"] == "failed" for seg in segments.values())
    if not plan.files:
        status = "no_changes"
    elif failed and not success:
        status = "failed"
    elif incomplete:
        status = "partial"
    else:
        status = "complete"
    findings = deduplicate(findings)
    omitted = max(0, len(findings) - config.max_findings)
    findings = findings[: config.max_findings]
    warnings = ["Committed snapshots only; staged, unstaged and untracked changes are ignored."]
    if not success:
        warnings.append("No source content was successfully reviewed.")
    if omitted:
        warnings.append(f"Finding display limit omitted {omitted} additional accepted findings.")
    if rejected:
        warnings.append(f"Rejected {rejected} candidates with invalid locations.")
    return {
        "schema_version": SCHEMA_VERSION,
        "tool_version": __version__,
        "prompt_version": PROMPT_VERSION,
        "run_id": str(uuid.uuid4()),
        "status": status,
        "summary": (
            f"{len(findings)} findings; {success}/{len(segments)} segments reviewed; "
            f"status: {status}."
        ),
        "revisions": plan.revisions,
        "findings": findings,
        "coverage": {
            "files": [asdict(file) for file in plan.files],
            "context_only_files": plan.context_files,
        },
        "usage": budget.usage(config.model),
        "rejected_candidates": rejected,
        "suppressed_candidates": suppressed,
        "omitted_findings": omitted,
        "verification": {
            "enabled": config.verify_findings,
            "assessed": assessed,
            "dismissed": dismissed,
        },
        "warnings": warnings,
        "errors": sorted(set(errors)),
    }
