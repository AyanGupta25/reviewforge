import argparse
import json
import sys
from dataclasses import fields

from .config import Config, load_config
from .context import build_plan
from .contracts import get_schema
from .engine import review
from .git_source import GitSource
from .provider import LiteLLMProvider
from .reporting import check_output, exit_code, render, write_output
from .security import safe_text


def parser():
    result = argparse.ArgumentParser(
        prog="reviewforge", description="Read-only committed code review"
    )
    commands = result.add_subparsers(dest="command", required=True)
    schema = commands.add_parser("schema", help="Print a versioned JSON Schema without model calls")
    schema.add_argument("--kind", choices=("candidate", "report", "verification"), default="report")
    command = commands.add_parser("review", help="Review merge-base to head snapshots")
    command.add_argument("--repo", default=".")
    command.add_argument("--base", required=True)
    command.add_argument("--head", default="HEAD")
    command.add_argument("--config", help="Explicit trusted JSON configuration file")
    command.add_argument("--format", choices=("terminal", "markdown", "json"), default="terminal")
    command.add_argument("--output", help="Output file (default: stdout)")
    command.add_argument("--overwrite", action="store_true")
    command.add_argument("--dry-run", action="store_true", help="Plan without model requests")
    command.add_argument(
        "--trust-repo",
        action="store_true",
        help="Explicitly trust only the selected repository root for this invocation",
    )
    for field in fields(Config):
        name = "--" + field.name.replace("_", "-")
        if field.name == "exclude":
            command.add_argument(name, action="append", default=None, help="Exclude a path glob")
        elif field.name == "verify_findings":
            command.add_argument(name, action=argparse.BooleanOptionalAction, default=None)
        elif field.name == "structured_output":
            command.add_argument(name, choices=("auto", "required", "off"))
        elif field.name == "fail_on":
            command.add_argument(name, choices=("none", "critical", "high", "medium", "low"))
        else:
            command.add_argument(name, type=type(field.default), default=None)
    return result


def main(argv=None, provider=None):
    args = parser().parse_args(argv)
    if args.command == "schema":
        sys.stdout.write(json.dumps(get_schema(args.kind), indent=2) + "\n")
        return 0
    source = None
    try:
        config = load_config(
            {field.name: getattr(args, field.name) for field in fields(Config)}, args.config
        )
        source = GitSource(args.repo, trust_repo=args.trust_repo)
        if args.output:
            check_output(args.output, source, args.overwrite)
        plan = build_plan(source, args.base, args.head, config)
        if args.dry_run:
            report, code = plan.public(), 0
        else:
            if plan.chunks and not config.model and provider is None:
                raise ValueError("Set --model provider/model or configure a trusted user config")
            report = review(plan, config, provider if provider is not None else LiteLLMProvider())
            code = exit_code(report, config.fail_on)
        content = render(report, args.format)
        if args.output:
            write_output(args.output, content, source, args.overwrite)
        else:
            sys.stdout.write(content)
        return code
    except KeyboardInterrupt:
        print("Review interrupted.", file=sys.stderr)
        return 130
    except (ValueError, OSError) as exc:
        # Paths/provider errors may contain repository-controlled text. No tracebacks or keys.
        message = safe_text(str(exc))
        print("ReviewForge: " + message, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
