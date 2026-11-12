import json

import pytest

from reviewforge.cli import main
from reviewforge.config import Config
from reviewforge.contracts import CANDIDATE_SCHEMA, get_schema
from reviewforge.provider import native_output

from .conftest import finding
from .test_engine import payload, run


def test_exported_schemas_are_valid_and_report_conforms(changed, capsys):
    jsonschema = pytest.importorskip("jsonschema")
    for kind in ("report", "candidate", "verification"):
        assert main(["schema", "--kind", kind]) == 0
        jsonschema.Draft202012Validator.check_schema(json.loads(capsys.readouterr().out))
    report, _ = run(changed, [payload(finding())])
    jsonschema.validate(report, get_schema("report"))
    jsonschema.validate({"findings": [finding()]}, CANDIDATE_SCHEMA)


def test_native_output_negotiates_without_dispatch():
    from types import SimpleNamespace

    schema = {"type": "object"}
    sdk = SimpleNamespace(supports_response_schema=lambda **kw: True)
    native = native_output(sdk, "fake", schema, "auto")
    assert native["type"] == "json_schema" and native["json_schema"]["strict"]
    sdk = SimpleNamespace(
        supports_response_schema=lambda **kw: False,
        get_supported_openai_params=lambda **kw: ["response_format"],
    )
    assert native_output(sdk, "fake", schema, "auto") == {"type": "json_object"}
    assert native_output(sdk, "fake", schema, "off") is None
    from reviewforge.provider import ProviderError

    with pytest.raises(ProviderError, match="not_supported"):
        native_output(sdk, "fake", schema, "required")
    assert native_output(object(), "unknown", schema, "auto") is None


def test_verification_dismisses_only_after_complete_decisions(changed):
    report, _ = run(changed, [payload(finding())])
    identifier = report["findings"][0]["id"]
    decisions = json.dumps(
        {
            "decisions": [
                {
                    "id": identifier,
                    "verdict": "dismiss",
                    "reason": "Candidate is not justified by this code.",
                }
            ]
        }
    )
    verified, provider = run(changed, [payload(finding()), decisions], verify_findings=True)
    assert verified["status"] == "complete" and not verified["findings"]
    assert verified["verification"] == {"enabled": True, "assessed": 1, "dismissed": 1}
    assert verified["usage"]["attempts"] == len(provider.calls) == 2


def test_verification_keeps_valid_findings(changed):
    report, _ = run(changed, [payload(finding())])
    identifier = report["findings"][0]["id"]
    decisions = json.dumps(
        {
            "decisions": [
                {
                    "id": identifier,
                    "verdict": "keep",
                    "reason": "None fails at the new attribute access.",
                }
            ]
        }
    )
    verified, _ = run(changed, [payload(finding()), decisions], verify_findings=True)
    assert verified["status"] == "complete" and len(verified["findings"]) == 1


def test_verification_failure_and_budget_do_not_claim_completion(changed):
    report, provider = run(
        changed, [payload(finding()), '{"decisions":[]}', '{"decisions":[]}'], verify_findings=True
    )
    assert report["status"] == "failed" and not report["findings"]
    assert len(provider.calls) == 3
    report, provider = run(changed, [payload(finding())], verify_findings=True, max_requests=1)
    assert report["status"] == "partial" and not report["findings"]
    assert len(provider.calls) == 1


def test_verification_does_not_call_provider_for_empty_candidates(changed):
    report, provider = run(changed, [payload()], verify_findings=True)
    assert report["status"] == "complete" and len(provider.calls) == 1


def test_boolean_configuration_is_explicit(tmp_path, capsys):
    assert main(["schema"]) == 0
    assert json.loads(capsys.readouterr().out)["properties"]["schema_version"]
    with pytest.raises(ValueError, match="boolean"):
        Config(verify_findings="false").validate()


def test_schema_input_is_reserved_against_context_window():
    from reviewforge.budget import Budget, BudgetExceeded

    messages = [{"role": "user", "content": "x" * 7500}]
    config = Config(context_window=10000)
    with pytest.raises(BudgetExceeded, match="model_context_limit"):
        Budget(config).reserve(messages)
    Budget(Config(context_window=10000, structured_output="off")).reserve(messages)
