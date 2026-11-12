import hashlib
import json
import re
from pathlib import PurePosixPath

from .schemas import CATEGORIES, SEVERITIES
from .security import safe_text

LOCATION = {"path", "side", "start_line", "end_line"}
FIELDS = LOCATION | {
    "severity",
    "category",
    "title",
    "body",
    "trigger",
    "impact",
    "confidence",
    "suggestion",
    "evidence",
}


class InvalidResponse(ValueError):
    pass


def parse_response(text, key="findings"):
    if not isinstance(text, str) or len(text) > 1048576:
        raise InvalidResponse("response_size")
    text = text.strip()
    if text.startswith("```json\n") and text.endswith("\n```"):
        text = text[8:-4]
    try:

        def unique_keys(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate_key")
                result[key] = value
            return result

        data = json.loads(text, object_pairs_hook=unique_keys)
    except (ValueError, RecursionError) as exc:
        raise InvalidResponse("invalid_json") from exc
    if not isinstance(data, dict) or set(data) != {key}:
        raise InvalidResponse("invalid_envelope")
    if not isinstance(data[key], list) or len(data[key]) > 20:
        raise InvalidResponse("invalid_findings_array")
    return data[key]


def verify_decisions(text, candidates):
    decisions = parse_response(text, key="decisions")
    expected = {item["id"] for item in candidates}
    seen, keep = set(), set()
    for item in decisions:
        if not isinstance(item, dict) or set(item) != {"id", "verdict", "reason"}:
            raise InvalidResponse("invalid_verification_fields")
        if (
            not isinstance(item["id"], str)
            or item["id"] not in expected
            or item["id"] in seen
            or not isinstance(item["verdict"], str)
            or item["verdict"] not in {"keep", "dismiss"}
            or not isinstance(item["reason"], str)
            or not 1 <= len(item["reason"]) <= 1000
        ):
            raise InvalidResponse("invalid_verification_decision")
        seen.add(item["id"])
        if item["verdict"] == "keep":
            keep.add(item["id"])
    if seen != expected:
        raise InvalidResponse("incomplete_verification")
    return [item for item in candidates if item["id"] in keep]


def location_valid(location, chunk, primary=False):
    if not isinstance(location, dict):
        return False
    path, side = location.get("path"), location.get("side")
    start, end = location.get("start_line"), location.get("end_line")
    if (
        not isinstance(path, str)
        or ".." in PurePosixPath(path).parts
        or PurePosixPath(path).is_absolute()
        or not isinstance(side, str)
        or side not in {"LEFT", "RIGHT"}
        or type(start) is not int
        or type(end) is not int
        or start < 1
        or end < start
        or end - start > 20
    ):
        return False
    allowed = any(
        block.path == path
        and block.side == side
        and block.start_line <= start <= end <= block.end_line
        for block in chunk.blocks
    )
    if not allowed or not primary:
        return allowed
    primary_path = next((block.path for block in chunk.blocks if block.side == side), None)
    return path == primary_path and any(
        line in chunk.changed[side] for line in range(start, end + 1)
    )


def validate_candidates(candidates, chunk):
    accepted, rejected, suppressed = [], 0, 0
    for item in candidates:
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise InvalidResponse("invalid_finding_fields")
        lengths = {"title": 200, "body": 3000, "trigger": 1000, "impact": 1000, "suggestion": 2000}
        if any(
            not isinstance(item[name], str) or not 1 <= len(item[name]) <= limit
            for name, limit in lengths.items()
        ):
            raise InvalidResponse("invalid_finding_text")
        if (
            not isinstance(item["severity"], str)
            or item["severity"] not in SEVERITIES
            or not isinstance(item["category"], str)
            or item["category"] not in CATEGORIES
            or not isinstance(item["confidence"], str)
            or item["confidence"] not in {"high", "medium", "low"}
        ):
            raise InvalidResponse("invalid_finding_enum")
        evidence = item["evidence"]
        if not isinstance(evidence, list) or not 1 <= len(evidence) <= 8:
            raise InvalidResponse("invalid_evidence")
        if not location_valid(item, chunk, primary=True) or any(
            not isinstance(ref, dict) or set(ref) != LOCATION or not location_valid(ref, chunk)
            for ref in evidence
        ):
            rejected += 1
            continue
        if item["confidence"] == "low":
            suppressed += 1
            continue
        # Trigger/impact are explicit schema requirements, not a claim of semantic proof.
        clean = dict(item)
        for name in lengths:
            clean[name] = safe_text(clean[name])
            if not clean[name].strip():
                raise InvalidResponse("empty_sanitized_finding_text")
        signature = re.sub(r"\W+", " ", clean["title"].lower()).strip()
        key = [clean[name] for name in ("path", "side", "start_line", "end_line", "category")]
        clean["id"] = hashlib.sha256(json.dumps(key + [signature]).encode()).hexdigest()[:20]
        accepted.append(clean)
    return accepted, rejected, suppressed


def deduplicate(findings):
    result, seen = [], set()
    for item in sorted(
        findings,
        key=lambda f: (
            SEVERITIES.index(f["severity"]),
            f["path"],
            f["side"],
            f["start_line"],
            f["id"],
        ),
    ):
        signature = re.sub(r"\W+", " ", item["title"].lower()).strip()
        key = item["path"], item["side"], item["category"], signature
        location = (item["start_line"], item["end_line"])
        duplicate = any(
            old_key == key and location[0] <= old_end + 1 and old_start <= location[1] + 1
            for old_key, old_start, old_end in seen
        )
        if not duplicate:
            result.append(item)
            seen.add((key, *location))
    return result
