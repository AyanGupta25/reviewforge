"""Offline mechanics by default; live reviews and human scoring are explicit."""

import argparse
import json
import os
import re
import statistics
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path, PurePosixPath

from reviewforge.config import Config
from reviewforge.context import build_plan
from reviewforge.engine import review
from reviewforge.git_source import GitSource
from reviewforge.provider import FakeProvider, LiteLLMProvider
from reviewforge.reporting import render, write_output
from reviewforge.validation import location_valid


def make_case(root, case):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")

    def git(*args):
        result = subprocess.run(
            ["git", "-C", str(root), *args], check=True, capture_output=True, env=env, timeout=30
        )
        return result.stdout.decode().strip()

    git("init", "-b", "main")
    git("config", "user.name", "ReviewForge fixture")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "commit.gpgsign", "false")
    git("config", "core.autocrlf", "false")
    commits = []
    for version in ("before", "after"):
        previous = case["before"] if version == "after" else {}
        for filename in set(previous) | set(case[version]):
            relative = PurePosixPath(filename)
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or "\\" in filename
                or ":" in filename
                or any(part.lower() == ".git" for part in relative.parts)
            ):
                raise ValueError("Invalid fixture filename")
            path = root / filename
            if filename not in case[version]:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(case[version][filename], encoding="utf-8", newline="")
        git("add", "-A")
        git("commit", "--allow-empty", "-m", version)
        commits.append(git("rev-parse", "HEAD"))
    return commits


def score(cases, reports, judgments):
    """Humans map each finding ID to one semantic label, or null for a false positive."""
    true_positive = false_positive = total_findings = clean_findings = 0
    matched = set()
    for case in cases:
        report = reports[case["id"]]
        labels = {label["id"]: label for label in case["expected"]}
        decisions = judgments.get(case["id"], {})
        for finding in report["findings"]:
            total_findings += 1
            if finding["id"] not in decisions:
                raise ValueError(
                    "Every finding requires a human judgment, including false positives"
                )
            label_id = decisions[finding["id"]]
            if label_id is not None and (not isinstance(label_id, str) or label_id not in labels):
                raise ValueError("Judgment must be an expected label ID or null, never UNJUDGED")
            label = labels.get(label_id) if isinstance(label_id, str) else None
            key = case["id"], label_id
            location_matches = (
                bool(label)
                and finding["path"] == label["path"]
                and (
                    finding["side"] == label["side"]
                    and finding["start_line"] <= label["end_line"]
                    and finding["end_line"] >= label["start_line"]
                )
            )
            if location_matches and key not in matched:
                true_positive += 1
                matched.add(key)
            else:
                false_positive += 1
            if not labels:
                clean_findings += 1
    expected = sum(len(case["expected"]) for case in cases)
    clean = sum(not case["expected"] for case in cases)
    return {
        "precision": true_positive / total_findings if total_findings else None,
        "recall": true_positive / expected if expected else None,
        "false_positives_per_clean_case": clean_findings / clean if clean else None,
        "true_positives": true_positive,
        "false_positives": false_positive,
        "note": "Semantic matches supplied by human judgment, checked for location overlap.",
    }


def observations(records):
    total = sum(record["total_segments"] for record in records)
    reviewed = sum(record["reviewed_segments"] for record in records)
    locations = sum(record["accepted_locations"] for record in records)
    valid = sum(record["valid_locations"] for record in records)
    durations = [record["usage"]["duration_seconds"] for record in records]
    return {
        "complete_case_rate": (
            sum(record["status"] == "complete" for record in records) / len(records)
            if records
            else None
        ),
        "segment_coverage": reviewed / total if total else None,
        "valid_location_rate": valid / locations if locations else None,
        "median_latency_seconds": statistics.median(durations) if durations else None,
        "total_duration_seconds": sum(durations),
        "estimated_input_tokens": sum(
            record["usage"]["estimated_input_tokens"] for record in records
        ),
        "provider_attempts": sum(record["usage"]["attempts"] for record in records),
    }


def quality_gate(metrics):
    thresholds = (
        ("precision", 0.8),
        ("recall", 0.6),
        ("valid_location_rate", 1.0),
        ("complete_case_rate", 1.0),
        ("segment_coverage", 1.0),
    )
    return all(
        metrics.get(key) is not None and metrics[key] >= limit for key, limit in thresholds
    ) and (
        metrics.get("false_positives_per_clean_case") is not None
        and metrics["false_positives_per_clean_case"] <= 0.25
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=Path("tests/fixtures/review/cases.json"))
    parser.add_argument("--output", type=Path, required=True, help="New output directory")
    parser.add_argument("--live", action="store_true", help="Explicitly authorize model requests")
    parser.add_argument("--model")
    parser.add_argument(
        "--score", action="store_true", help="Score existing reports without model calls"
    )
    parser.add_argument("--judgments", type=Path)
    args = parser.parse_args(argv)
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        parser.error("Evaluation requires 1-100 cases")
    identifiers = [case.get("id") for case in cases if isinstance(case, dict)]
    if (
        len(identifiers) != len(cases)
        or not all(
            isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,80}", value)
            for value in identifiers
        )
        or len(set(identifiers)) != len(identifiers)
    ):
        parser.error("Evaluation case IDs must be unique safe names")
    if args.score:
        if not args.judgments:
            parser.error("--score requires --judgments")
        metadata = json.loads((args.output / "evaluation.json").read_text(encoding="utf-8"))
        if metadata["mode"] != "live-unscored":
            parser.error("Quality scoring requires live reports, not offline mechanics")
        reports = {
            case["id"]: json.loads(
                (args.output / (case["id"] + ".json")).read_text(encoding="utf-8")
            )
            for case in cases
        }
        metrics = score(cases, reports, json.loads(args.judgments.read_text(encoding="utf-8")))
        metrics.update(observations(metadata["cases"]))
        metrics["quality_targets_met"] = quality_gate(metrics)
        write_output(
            args.output / "metrics.json", json.dumps(metrics, indent=2) + "\n", overwrite=True
        )
        metadata["quality_validated"] = metrics["quality_targets_met"]
        metadata["quality_metrics"] = metrics
        write_output(
            args.output / "evaluation.json", json.dumps(metadata, indent=2) + "\n", overwrite=True
        )
        print(json.dumps(metrics, indent=2))
        return 0 if metrics["quality_targets_met"] else 1
    if args.live and not args.model:
        parser.error("--live requires --model")
    args.output.mkdir(parents=True, exist_ok=False)
    config = Config(model=args.model or "offline-fake").validate()
    records = []
    judgments = {}
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="reviewforge-eval-") as directory:
            root = Path(directory)
            base, head = make_case(root, case)
            plan = build_plan(GitSource(root), base, head, config)
            provider = (
                LiteLLMProvider()
                if args.live
                else FakeProvider(['{"findings":[]}'] * len(plan.chunks))
            )
            report = review(plan, config, provider)
            write_output(args.output / (case["id"] + ".json"), render(report, "json"))
            write_output(args.output / (case["id"] + ".md"), render(report, "markdown"))
            judgments[case["id"]] = {finding["id"]: "UNJUDGED" for finding in report["findings"]}
            records.append(
                {
                    "case": case["id"],
                    "status": report["status"],
                    "usage": report["usage"],
                    "reviewed_segments": sum(
                        segment["status"] == "reviewed"
                        for file in report["coverage"]["files"]
                        for segment in file["segments"]
                    ),
                    "findings": len(report["findings"]),
                    "total_segments": sum(
                        len(file["segments"]) for file in report["coverage"]["files"]
                    ),
                    "accepted_locations": len(report["findings"]),
                    "valid_locations": sum(
                        any(
                            location_valid(finding, chunk, primary=True)
                            and all(location_valid(ref, chunk) for ref in finding["evidence"])
                            for chunk in plan.chunks
                        )
                        for finding in report["findings"]
                    ),
                }
            )
    result = {
        "mode": "live-unscored" if args.live else "offline-mechanics-only",
        "quality_validated": False,
        "config": asdict(config),
        "cases": records,
        "observations": observations(records),
        "note": (
            "Offline empty responses validate plumbing only. Human scoring required for quality."
        ),
    }
    write_output(args.output / "evaluation.json", json.dumps(result, indent=2) + "\n")
    write_output(args.output / "judgments.template.json", json.dumps(judgments, indent=2) + "\n")
    print(f"Wrote {len(cases)} case reports ({result['mode']}).")
    return 0 if all(record["status"] == "complete" for record in records) else 2


if __name__ == "__main__":
    raise SystemExit(main())
