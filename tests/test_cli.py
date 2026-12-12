import json
import re
import shutil
from pathlib import Path
from types import UnionType
from typing import Union, get_args, get_origin

import pytest
import typer
from pydantic import BaseModel
from typer.main import get_command
from typer.testing import CliRunner

from agents_shipgate import __version__
from agents_shipgate.checks import registry
from agents_shipgate.cli._artifact_lifecycle import VERIFIER_ROUTE_ARTIFACT_NAMES
from agents_shipgate.cli._helpers import _safe_output_name
from agents_shipgate.cli.main import app
from agents_shipgate.cli.scan import run_scan
from agents_shipgate.schemas.capabilities import (
    CAPABILITY_LOCK_DIFF_SCHEMA_VERSION,
    CAPABILITY_LOCK_SCHEMA_VERSION,
    CAPABILITY_STANDARD_VERSION,
)
from agents_shipgate.schemas.capability_attestation import (
    CAPABILITY_DELTA_ATTESTATION_SCHEMA_PATH,
    CAPABILITY_DELTA_ATTESTATION_SCHEMA_VERSION,
    CAPABILITY_DELTA_PREDICATE_TYPE,
)
from agents_shipgate.schemas.capability_payload import (
    CAPABILITY_PAYLOAD_SCHEMA_PATH,
    CAPABILITY_PAYLOAD_SCHEMA_VERSION,
)
from agents_shipgate.schemas.contract import (
    AGENT_BOUNDARY_RESULT_SCHEMA_PATH,
    AGENT_BOUNDARY_RESULT_SCHEMA_VERSION,
    AGENT_CONTROL_ENVELOPE_BUDGET_BYTES,
    AGENT_CONTROL_ENVELOPE_SCHEMA_PATH,
    AGENT_CONTROL_ENVELOPE_SCHEMA_VERSION,
    AGENT_CONTROL_FIELDS,
    AGENT_CONTROL_PERMISSIONS,
    AGENT_CONTROL_STATES,
    AGENT_HANDOFF_SCHEMA_PATH,
    AGENT_HANDOFF_SCHEMA_VERSION,
    AGENT_INTERFACE_OPERATIONS,
    AGENT_READ_ORDER,
    AGENT_REFRESH_TRIGGERS,
    AGENT_RESULT_CONTROL_FIELDS,
    AGENT_RESULT_SCHEMA_PATH,
    AGENT_RESULT_SCHEMA_VERSION,
    ARTIFACTS,
    ATTESTATION_SCHEMA_VERSION,
    CODEX_BOUNDARY_RESULT_SCHEMA_VERSION,
    COMMANDS,
    CONTRACT_VERSION,
    CURRENT_CONTROL_FALLBACK_READ_ORDER,
    CURRENT_CONTROL_SCHEMA_PATH,
    CURRENT_CONTROL_SCHEMA_VERSION,
    DEFAULT_PATHS,
    DO_NOT_AUTO_ASSERT,
    EXIT_CODE_POLICY,
    EXTERNAL_INTEGRATION_SURFACES,
    GATING_SIGNAL,
    HOST_GRANTS_BASELINE_SCHEMA_VERSION,
    HOST_GRANTS_DRIFT_SCHEMA_VERSION,
    HOST_GRANTS_INVENTORY_SCHEMA_VERSION,
    HUMAN_AUTHORIZATION_EVALUATION_SCHEMA_VERSION,
    HUMAN_AUTHORIZATION_REQUEST_SCHEMA_VERSION,
    HUMAN_AUTHORIZATION_SCHEMA_PATH,
    HUMAN_AUTHORIZATION_SCHEMA_VERSION,
    HUMAN_AUTHORIZATION_TRUST_POLICY_ACCOUNT_PATH,
    HUMAN_AUTHORIZATION_TRUST_POLICY_SCHEMA_VERSION,
    MANUAL_REVIEW_SIGNALS,
    MCP_TOOLS,
    MERGE_VERDICTS,
    MINIMUM_CONTROL_CONTRACT_VERSION,
    ORG_EVIDENCE_BUNDLE_SCHEMA_VERSION,
    PRIMARY_COMMANDS,
    REGISTRY_SCHEMA_VERSION,
    RELEASE_DECISIONS,
    TRIGGER_CATALOG_SCHEMA_VERSION,
    VERIFICATION_ARTIFACT_MANIFEST_SCHEMA_VERSION,
    VERIFICATION_PLAN_SCHEMA_VERSION,
    VERIFICATION_RECEIPT_SCHEMA_VERSION,
    VERIFICATION_UNIT_RESULT_SCHEMA_VERSION,
    VERIFIER_READ_ORDER,
    VERIFY_RUN_SCHEMA_VERSION,
)
from agents_shipgate.schemas.governance_benchmark import (
    GOVERNANCE_BENCHMARK_CATALOG_SCHEMA_VERSION,
    GOVERNANCE_BENCHMARK_RESULT_SCHEMA_VERSION,
)
from agents_shipgate.schemas.packet import EvidencePacket
from agents_shipgate.schemas.preflight import PREFLIGHT_SCHEMA_VERSION
from agents_shipgate.schemas.report import ReadinessReport
from agents_shipgate.schemas.surfaces import ToolSurfaceDiffSummary
from agents_shipgate.schemas.verifier import VerifierArtifact

runner = CliRunner()
ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def _plain_cli_output(text: str) -> str:
    return ANSI_RE.sub("", text)


def test_cli_advisory_exits_zero(tmp_path):
    result = runner.invoke(
        app,
        [
            "scan",
            "--config",
            "samples/support_refund_agent/shipgate.yaml",
            "--out",
            str(tmp_path),
            "--ci-mode",
            "advisory",
        ],
    )

    assert result.exit_code == 0
    assert f"Agents Shipgate {__version__}" in result.output
    # v0.8: CLI summary leads with the release decision; the support_refund
    # sample has new criticals → decision=blocked. (Advisory exit is still 0.)
    assert "Decision: blocked" in result.output
    assert "Summary:" in result.output
    assert "Reason:" in result.output
    assert "Next action:" in result.output
    assert "Fail policy:" in result.output


def test_cli_pass_summary_names_static_evidence_boundary(tmp_path):
    result = runner.invoke(
        app,
        [
            "scan",
            "--config",
            "samples/openai_agents_sdk_agent/shipgate.yaml",
            "--out",
            str(tmp_path),
            "--ci-mode",
            "advisory",
            "--no-packet",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "Decision: passed" in result.output
    assert "Release ready" in result.output
    assert "2/2 actions pass-eligible" in result.output
    assert "Runtime behavior was not verified" in result.output


def test_cli_strict_exits_gate_failure_code(tmp_path):
    result = runner.invoke(
        app,
        [
            "scan",
            "--config",
            "samples/support_refund_agent/shipgate.yaml",
            "--out",
            str(tmp_path),
            "--ci-mode",
            "strict",
        ],
    )

    assert result.exit_code == 20
    assert "Exit code: 20" in result.output


def test_cli_invalid_config_exits_two(tmp_path):
    bad_config = tmp_path / "shipgate.yaml"
    bad_config.write_text("version: '0.1'\n", encoding="utf-8")

    result = runner.invoke(app, ["scan", "--config", str(bad_config)])

    assert result.exit_code == 2
    assert "Config error:" in result.output


def test_cli_input_parse_error_exits_three(tmp_path):
    config = tmp_path / "shipgate.yaml"
    config.write_text(
        """
version: "0.1"
project:
  name: parse-error
agent:
  name: parse-error-agent
  declared_purpose:
    - test
environment:
  target: local
tool_sources:
  - id: missing
    type: mcp
    path: missing.json
""",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["scan", "--config", str(config)])

    assert result.exit_code == 3
    assert "Input parsing error:" in result.output


def test_cli_missing_config_prints_next_action_hint(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENTS_SHIPGATE_AGENT_MODE", raising=False)

    result = runner.invoke(app, ["scan", "--workspace", str(tmp_path)])

    assert result.exit_code == 2
    assert "Config error:" in result.output
    # The human reader gets the same rank-1 recovery step that agent
    # mode emits as JSON — a cold user must not hit a dead end.
    assert "next: agents-shipgate verify" in result.output


def test_cli_change_me_placeholder_error_routes_to_manifest_edit(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENTS_SHIPGATE_AGENT_MODE", raising=False)
    config = tmp_path / "shipgate.yaml"
    config.write_text(
        """
version: "0.1"
project:
  name: placeholder-repo
agent:
  name: placeholder-agent
  declared_purpose:
    - test
environment:
  target: local
tool_sources:
  - id: placeholder
    type: mcp
    path: CHANGE_ME.yaml
""",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["scan", "--config", str(config)])

    assert result.exit_code == 3
    # Named from the parsed manifest, so the route says which field still
    # holds the placeholder rather than that one exists somewhere.
    assert "still declares CHANGE_ME at tool_sources[0].path" in result.output
    # The manifest the run read, not the bare filename: `--workspace` can
    # select a nested one, and a caller-relative `shipgate.yaml` is a
    # different file (#329 review).
    assert f"next: Edit {config}" in result.output


def test_a_missing_file_named_change_me_is_not_a_placeholder_manifest(tmp_path):
    """The placeholder route is a fact about the manifest, not about the text.

    A manifest with every field filled in, pointing at a file that happens to
    be named `CHANGE_ME-tools.json`, matched a substring search of the failure
    and was told it still contained template placeholders (#329 review 3).
    """

    config = tmp_path / "shipgate.yaml"
    config.write_text(
        """version: "0.1"
project:
  name: real-project
agent:
  name: support-agent
  declared_purpose:
    - look things up
environment:
  target: local
tool_sources:
  - id: tools
    type: mcp
    path: CHANGE_ME-tools.json
""",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["scan", "--config", str(config)])

    assert result.exit_code == 3
    assert "CHANGE_ME" not in result.output.replace("CHANGE_ME-tools.json", "")
    assert "next: Review:" in result.output


def test_cli_agent_mode_suppresses_prose_hint(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")

    result = runner.invoke(app, ["scan", "--workspace", str(tmp_path)])

    assert result.exit_code == 2
    # Agent mode keeps the docs/errors.json single-JSON-line contract:
    # the prose hint lines stay human-mode only.
    assert not [line for line in result.output.splitlines() if line.startswith("next: ")]


def test_cli_list_checks_outputs_catalog():
    result = runner.invoke(app, ["list-checks"])

    assert result.exit_code == 0
    assert "SHIP-POLICY-APPROVAL-MISSING" in result.output
    assert "SHIP-API-RETRY-WITHOUT-IDEMPOTENCY" in result.output
    assert "SHIP-API-OPERATIONAL-READINESS" in result.output
    assert "Deprecated compatibility alias" in result.output


def test_cli_version_outputs_version():
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == f"Agents Shipgate {__version__}"


def test_cli_contract_json_outputs_runtime_contract():
    result = runner.invoke(app, ["contract", "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    # Key order is part of the agent-facing contract payload.
    assert list(payload) == [
        "contract_version",
        "minimum_control_contract_version",
        "cli_version",
        "report_schema_version",
        "packet_schema_version",
        "verifier_schema_version",
        "verify_run_schema_version",
        "verification_plan_schema_version",
        "verification_unit_result_schema_version",
        "verification_artifact_manifest_schema_version",
        "verification_receipt_schema_version",
        "current_control_schema_version",
        "current_control_schema_path",
        "current_control_artifact",
        "agent_refresh_triggers",
        "current_control_fallback_read_order",
        "agent_control_schema_version",
        "agent_control_schema_path",
        "agent_control_budget_bytes",
        "human_authorization_request_schema_version",
        "human_authorization_schema_version",
        "human_authorization_evaluation_schema_version",
        "human_authorization_trust_policy_schema_version",
        "human_authorization_trust_policy_default_path",
        "human_authorization_schema_path",
        "human_review_request_schema_version",
        "human_review_request_schema_path",
        "human_review_request_artifact",
        "human_review_decision_schema_version",
        "human_review_evaluation_schema_version",
        "human_review_decision_schema_path",
        "agent_handoff_schema_version",
        "agent_handoff_schema_path",
        "agent_handoff_artifact",
        "codex_boundary_result_schema_version",
        "agent_boundary_result_schema_version",
        "agent_boundary_result_schema_path",
        "capability_lock_schema_version",
        "capability_lock_diff_schema_version",
        "capability_diff_schema_version",
        "capability_diff_schema_path",
        "application_comparison_schema_version",
        "application_comparison_schema_path",
        "capability_payload_schema_version",
        "capability_payload_schema_path",
        "capability_delta_attestation_schema_version",
        "capability_delta_attestation_schema_path",
        "capability_delta_predicate_type",
        "capability_delta_attestation_artifact",
        "capability_payload_v2_schema_version",
        "capability_payload_v2_schema_path",
        "capability_delta_attestation_v2_schema_version",
        "capability_delta_attestation_v2_schema_path",
        "capability_delta_predicate_type_v2",
        "capability_delta_attestation_v2_artifact",
        "preflight_schema_version",
        "capability_standard_version",
        "governance_benchmark_catalog_schema_version",
        "governance_benchmark_result_schema_version",
        "attestation_schema_version",
        "registry_schema_version",
        "org_evidence_bundle_schema_version",
        "host_grants_inventory_schema_version",
        "host_grants_baseline_schema_version",
        "host_grants_drift_schema_version",
        "trigger_catalog_schema_version",
        "deprecated_surfaces",
        "external_integration_surfaces",
        "gating_signal",
        "agent_result_schema_version",
        "agent_result_schema_path",
        "agent_result_control_fields",
        "agent_control_fields",
        "agent_control_permissions",
        "agent_control_states",
        "manual_review_signals",
        "agent_interface_operations",
        "exit_code_policy",
        "mcp_tools",
        "primary_commands",
        "commands",
        "default_paths",
        "artifacts",
        "agent_read_order",
        "verifier_read_order",
        "merge_verdicts",
        "release_decisions",
        "do_not_auto_assert",
    ]
    assert payload == {
        "contract_version": CONTRACT_VERSION,
        "minimum_control_contract_version": MINIMUM_CONTROL_CONTRACT_VERSION,
        "cli_version": __version__,
        "report_schema_version": str(ReadinessReport.model_fields["report_schema_version"].default),
        "packet_schema_version": str(EvidencePacket.model_fields["packet_schema_version"].default),
        "verifier_schema_version": str(
            VerifierArtifact.model_fields["verifier_schema_version"].default
        ),
        "verify_run_schema_version": VERIFY_RUN_SCHEMA_VERSION,
        "verification_plan_schema_version": VERIFICATION_PLAN_SCHEMA_VERSION,
        "verification_unit_result_schema_version": (VERIFICATION_UNIT_RESULT_SCHEMA_VERSION),
        "verification_artifact_manifest_schema_version": (
            VERIFICATION_ARTIFACT_MANIFEST_SCHEMA_VERSION
        ),
        "verification_receipt_schema_version": VERIFICATION_RECEIPT_SCHEMA_VERSION,
        "current_control_schema_version": CURRENT_CONTROL_SCHEMA_VERSION,
        "current_control_schema_path": CURRENT_CONTROL_SCHEMA_PATH,
        "current_control_artifact": ARTIFACTS["current_control"],
        "agent_refresh_triggers": list(AGENT_REFRESH_TRIGGERS),
        "current_control_fallback_read_order": list(CURRENT_CONTROL_FALLBACK_READ_ORDER),
        "agent_control_schema_version": AGENT_CONTROL_ENVELOPE_SCHEMA_VERSION,
        "agent_control_schema_path": AGENT_CONTROL_ENVELOPE_SCHEMA_PATH,
        "agent_control_budget_bytes": AGENT_CONTROL_ENVELOPE_BUDGET_BYTES,
        "human_authorization_request_schema_version": (
            HUMAN_AUTHORIZATION_REQUEST_SCHEMA_VERSION
        ),
        "human_authorization_schema_version": HUMAN_AUTHORIZATION_SCHEMA_VERSION,
        "human_authorization_evaluation_schema_version": (
            HUMAN_AUTHORIZATION_EVALUATION_SCHEMA_VERSION
        ),
        "human_authorization_trust_policy_schema_version": (
            HUMAN_AUTHORIZATION_TRUST_POLICY_SCHEMA_VERSION
        ),
        "human_authorization_trust_policy_default_path": (
            HUMAN_AUTHORIZATION_TRUST_POLICY_ACCOUNT_PATH
        ),
        "human_authorization_schema_path": HUMAN_AUTHORIZATION_SCHEMA_PATH,
        "human_review_request_schema_version": "shipgate.human_review_request/v1",
        "human_review_request_schema_path": "docs/human-review-request-schema.v1.json",
        "human_review_request_artifact": ARTIFACTS["human_review_request"],
        "human_review_decision_schema_version": "shipgate.human_review_decision/v1",
        "human_review_evaluation_schema_version": "shipgate.human_review_evaluation/v1",
        "human_review_decision_schema_path": "docs/human-review-decision-schema.v1.json",
        "agent_handoff_schema_version": AGENT_HANDOFF_SCHEMA_VERSION,
        "agent_handoff_schema_path": AGENT_HANDOFF_SCHEMA_PATH,
        "agent_handoff_artifact": ARTIFACTS["agent_handoff"],
        "codex_boundary_result_schema_version": CODEX_BOUNDARY_RESULT_SCHEMA_VERSION,
        "agent_boundary_result_schema_version": AGENT_BOUNDARY_RESULT_SCHEMA_VERSION,
        "agent_boundary_result_schema_path": AGENT_BOUNDARY_RESULT_SCHEMA_PATH,
        "capability_lock_schema_version": CAPABILITY_LOCK_SCHEMA_VERSION,
        "capability_lock_diff_schema_version": CAPABILITY_LOCK_DIFF_SCHEMA_VERSION,
        "capability_diff_schema_version": "0.4",
        "capability_diff_schema_path": "docs/capability-diff-schema.v0.4.json",
        "application_comparison_schema_version": "0.5",
        "application_comparison_schema_path": "docs/application-comparison-schema.v0.5.json",
        "capability_payload_schema_version": CAPABILITY_PAYLOAD_SCHEMA_VERSION,
        "capability_payload_schema_path": CAPABILITY_PAYLOAD_SCHEMA_PATH,
        "capability_delta_attestation_schema_version": (
            CAPABILITY_DELTA_ATTESTATION_SCHEMA_VERSION
        ),
        "capability_delta_attestation_schema_path": (
            CAPABILITY_DELTA_ATTESTATION_SCHEMA_PATH
        ),
        "capability_delta_predicate_type": CAPABILITY_DELTA_PREDICATE_TYPE,
        "capability_delta_attestation_artifact": ARTIFACTS[
            "capability_delta_attestation"
        ],
        "capability_payload_v2_schema_version": "shipgate.capability_payload/v2",
        "capability_payload_v2_schema_path": "docs/capability-payload-schema.v2.json",
        "capability_delta_attestation_v2_schema_version": "shipgate.capability_delta_attestation/v2",
        "capability_delta_attestation_v2_schema_path": "docs/capability-delta-attestation-schema.v2.json",
        "capability_delta_predicate_type_v2": "https://threemoonslab.com/agents-shipgate/capability-delta/v2",
        "capability_delta_attestation_v2_artifact": "agents-shipgate-reports/capability-delta-attestation.v2.json",
        "preflight_schema_version": PREFLIGHT_SCHEMA_VERSION,
        "capability_standard_version": CAPABILITY_STANDARD_VERSION,
        "governance_benchmark_catalog_schema_version": (
            GOVERNANCE_BENCHMARK_CATALOG_SCHEMA_VERSION
        ),
        "governance_benchmark_result_schema_version": (GOVERNANCE_BENCHMARK_RESULT_SCHEMA_VERSION),
        "attestation_schema_version": ATTESTATION_SCHEMA_VERSION,
        "registry_schema_version": REGISTRY_SCHEMA_VERSION,
        "org_evidence_bundle_schema_version": ORG_EVIDENCE_BUNDLE_SCHEMA_VERSION,
        "host_grants_inventory_schema_version": HOST_GRANTS_INVENTORY_SCHEMA_VERSION,
        "host_grants_baseline_schema_version": HOST_GRANTS_BASELINE_SCHEMA_VERSION,
        "host_grants_drift_schema_version": HOST_GRANTS_DRIFT_SCHEMA_VERSION,
        "trigger_catalog_schema_version": TRIGGER_CATALOG_SCHEMA_VERSION,
        "deprecated_surfaces": {
            "codex-boundary-json": (
                "Deprecated compatibility projection through 1.x; use agent-boundary-json."
            )
        },
        "external_integration_surfaces": list(EXTERNAL_INTEGRATION_SURFACES),
        "gating_signal": GATING_SIGNAL,
        "agent_result_schema_version": AGENT_RESULT_SCHEMA_VERSION,
        "agent_result_schema_path": AGENT_RESULT_SCHEMA_PATH,
        "agent_result_control_fields": list(AGENT_RESULT_CONTROL_FIELDS),
        "agent_control_fields": list(AGENT_CONTROL_FIELDS),
        "agent_control_permissions": list(AGENT_CONTROL_PERMISSIONS),
        "agent_control_states": list(AGENT_CONTROL_STATES),
        "manual_review_signals": list(MANUAL_REVIEW_SIGNALS),
        "agent_interface_operations": list(AGENT_INTERFACE_OPERATIONS),
        "exit_code_policy": dict(EXIT_CODE_POLICY),
        "mcp_tools": list(MCP_TOOLS),
        "primary_commands": dict(PRIMARY_COMMANDS),
        "commands": dict(COMMANDS),
        "default_paths": dict(DEFAULT_PATHS),
        "artifacts": dict(ARTIFACTS),
        "agent_read_order": list(AGENT_READ_ORDER),
        "verifier_read_order": list(VERIFIER_READ_ORDER),
        "merge_verdicts": list(MERGE_VERDICTS),
        "release_decisions": list(RELEASE_DECISIONS),
        "do_not_auto_assert": list(DO_NOT_AUTO_ASSERT),
    }


def test_contract_manual_review_signals_resolve_to_model_fields():
    for signal in MANUAL_REVIEW_SIGNALS:
        if signal.startswith("packet."):
            root_model = EvidencePacket
            segments = signal.split(".")[1:]
        else:
            root_model = ReadinessReport
            segments = signal.split(".")
        _assert_field_path_resolves(root_model, segments, signal)


def test_cli_contract_text_outputs_key_values():
    result = runner.invoke(app, ["contract"])

    assert result.exit_code == 0, result.output
    assert CONTRACT_VERSION in result.output
    assert __version__ in result.output
    assert str(ReadinessReport.model_fields["report_schema_version"].default) in result.output
    assert str(EvidencePacket.model_fields["packet_schema_version"].default) in result.output
    assert GATING_SIGNAL in result.output


def _assert_field_path_resolves(
    root_model: type[BaseModel],
    segments: list[str],
    signal: str,
) -> None:
    model = root_model
    for index, raw_segment in enumerate(segments):
        is_array = raw_segment.endswith("[]")
        field_name = raw_segment.removesuffix("[]")
        assert field_name in model.model_fields, (
            f"{signal!r} references missing field {field_name!r} on {model.__name__}"
        )
        if index == len(segments) - 1:
            return
        annotation = model.model_fields[field_name].annotation
        model = (
            _list_item_model(annotation, signal, field_name)
            if is_array
            else _model_annotation(annotation, signal, field_name)
        )


def _list_item_model(
    annotation: object,
    signal: str,
    field_name: str,
) -> type[BaseModel]:
    annotation = _unwrap_optional(annotation)
    assert get_origin(annotation) is list, (
        f"{signal!r} marks {field_name!r} as an array field, but it is {annotation!r}"
    )
    args = get_args(annotation)
    assert args, f"{signal!r} array field {field_name!r} has no item type"
    return _model_annotation(args[0], signal, field_name)


def _model_annotation(
    annotation: object,
    signal: str,
    field_name: str,
) -> type[BaseModel]:
    annotation = _unwrap_optional(annotation)
    assert isinstance(annotation, type) and issubclass(annotation, BaseModel), (
        f"{signal!r} traverses through {field_name!r}, but it resolves to "
        f"{annotation!r}, not a Pydantic model"
    )
    return annotation


def _unwrap_optional(annotation: object) -> object:
    origin = get_origin(annotation)
    if origin in (Union, UnionType):
        args = [arg for arg in get_args(annotation) if arg is not type(None)]
        if len(args) == 1:
            return args[0]
    return annotation


def test_cli_scan_help_hides_deferred_flags():
    result = runner.invoke(app, ["scan", "--help"])
    root = get_command(app)
    scan_command = root.get_command(typer.Context(root), "scan")
    public_options = {
        option
        for parameter in scan_command.params
        if getattr(parameter, "opts", None) and not getattr(parameter, "hidden", False)
        for option in parameter.opts
    }
    hidden_options = {
        option
        for parameter in scan_command.params
        if getattr(parameter, "opts", None) and getattr(parameter, "hidden", False)
        for option in parameter.opts
    }

    assert result.exit_code == 0
    assert "--deep-import" not in result.output
    assert "--deep-import" in hidden_options
    assert "--baseline-mode" in public_options
    assert "--policy-pack" in public_options


# Visibility policy: root --help shows only the three prominent flows; every
# supporting command remains directly invokable for compatibility.
HIDDEN_TOP_LEVEL_COMMANDS = {
    "agent",
    "apply-patches",
    "attest",
    "baseline",
    "bootstrap",
    "capability",
    "contract",
    "detect",
    "evidence-packet",
    "explain",
    "explain-finding",
    "feedback",
    "findings",
    "fixture",
    "install-hooks",
    "list-checks",
    "mcp",
    "mcp-serve",
    "org",
    "preflight",
    "registry",
    "scan",
    "scenario",
    "skill",
    "self-check",
    "trigger",
}
VISIBLE_CORE_COMMANDS = {
    # The six a reader needs to get from a fresh checkout to an answer.
    # `init` and `doctor` were hidden while every quickstart step named
    # them, and `diff` is the first-value command (#652).
    "diff",
    "check",
    "verify",
    "audit",
    "init",
    "doctor",
}


def test_cli_help_hides_niche_commands_but_keeps_them_invokable():
    root = get_command(app)
    ctx = typer.Context(root)
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    output = _plain_cli_output(result.output)

    for name in HIDDEN_TOP_LEVEL_COMMANDS:
        assert root.get_command(ctx, name).hidden, f"{name} should be hidden from --help"
        assert f"│ {name}" not in output
        # Hidden, not removed: the command still resolves and answers --help.
        invoked = runner.invoke(app, [name, "--help"])
        assert invoked.exit_code == 0, f"{name} must remain invokable: {invoked.output}"

    for name in VISIBLE_CORE_COMMANDS:
        assert not root.get_command(ctx, name).hidden, f"{name} must stay visible"
        assert re.search(rf"\b{re.escape(name)}\b", output), output


def test_every_root_command_and_group_has_help_text():
    """`--help-all` lists every command with a description, groups included.

    `verification` and `authorization` once rendered as bare names (#1056).
    """
    root = get_command(app)
    ctx = typer.Context(root)
    helpless = [
        name
        for name in root.list_commands(ctx)
        if not root.get_command(ctx, name).get_short_help_str(limit=200).strip()
    ]
    assert helpless == []

    result = runner.invoke(app, ["--help-all"], terminal_width=160)
    assert result.exit_code == 0, result.output
    rows = re.findall(r"^│ ([a-z][a-z-]*) +(\S?)", _plain_cli_output(result.output), re.M)
    assert {"verification", "authorization"} <= {name for name, _ in rows}
    assert [name for name, first_char in rows if not first_char or first_char == "│"] == []


def test_diff_help_describes_both_comparison_modes():
    result = runner.invoke(app, ["diff", "--help"], terminal_width=120)
    assert result.exit_code == 0, result.output
    help_text = " ".join(_plain_cli_output(result.output).replace("│", " ").split())
    assert "Review changed coding-agent grants or application-agent wiring." in help_text
    assert "application mode uses HEAD." in help_text


def test_cli_tool_surface_summary_detects_no_changes():
    from agents_shipgate.cli._helpers import _tool_surface_diff_has_changes

    assert _tool_surface_diff_has_changes(ToolSurfaceDiffSummary()) is False
    assert _tool_surface_diff_has_changes(ToolSurfaceDiffSummary(tools_added=1)) is True


def test_cli_scan_no_plugins_forces_plugins_off(monkeypatch, tmp_path):
    class FakeEntryPoint:
        value = "acme_shipgate_checks:run"

        def load(self):
            raise AssertionError("plugin should not be loaded")

    monkeypatch.setattr(registry, "entry_points", lambda group: [FakeEntryPoint()])

    result = runner.invoke(
        app,
        [
            "scan",
            "--config",
            "samples/clean_read_only_agent/shipgate.yaml",
            "--out",
            str(tmp_path),
            "--format",
            "json",
            "--no-plugins",
        ],
        env={"AGENTS_SHIPGATE_ENABLE_PLUGINS": "1"},
    )

    assert result.exit_code == 0


def test_cli_explain_outputs_check_details():
    result = runner.invoke(app, ["explain", "SHIP-POLICY-APPROVAL-MISSING"])

    assert result.exit_code == 0
    assert "Default severity: critical" in result.output
    assert "Rationale:" in result.output


def test_cli_explain_outputs_atomic_api_check_details():
    result = runner.invoke(app, ["explain", "SHIP-API-RETRY-WITHOUT-IDEMPOTENCY"])

    assert result.exit_code == 0
    assert "Default severity: high" in result.output
    assert "OpenAI API write tool may be retried without idempotency evidence." in result.output


def test_cli_explain_outputs_legacy_compatibility_alias():
    result = runner.invoke(app, ["explain", "SHIP-API-OPERATIONAL-READINESS"])

    assert result.exit_code == 0
    assert "Deprecated compatibility alias" in result.output


def test_cli_explain_unknown_check_suggests_close_match():
    result = runner.invoke(app, ["explain", "SHIP-POLICY-APPROVAL-MISSNG"])

    assert result.exit_code == 2
    assert "Did you mean SHIP-POLICY-APPROVAL-MISSING?" in result.output


def test_cli_init_prints_manifest_template(tmp_path):
    (tmp_path / "api.openapi.yaml").write_text(
        "openapi: 3.1.0\ninfo:\n  title: T\n  version: '1'\npaths: {}\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["init", "--workspace", str(tmp_path)])

    assert result.exit_code == 0
    assert "tool_sources:" in result.output
    assert "api.openapi.yaml" in result.output
    assert "yaml-language-server" in result.output


def test_cli_init_write_json_reports_placeholders(tmp_path):
    result = runner.invoke(
        app,
        ["init", "--workspace", str(tmp_path), "--write", "--json"],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["created"] is True
    assert payload["path"].endswith("shipgate.yaml")
    placeholder_paths = {entry["path"] for entry in payload["placeholders"]}
    # Every starter manifest puts CHANGE_ME under at least agent.name and
    # agent.declared_purpose; the exact path strings can vary slightly with
    # rendering, but both keys must appear.
    assert any("name" in path for path in placeholder_paths)
    assert any("declared_purpose" in path for path in placeholder_paths)
    assert "next_action" in payload


def test_cli_explain_json_returns_full_metadata():
    result = runner.invoke(app, ["explain", "SHIP-POLICY-APPROVAL-MISSING", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["id"] == "SHIP-POLICY-APPROVAL-MISSING"
    for key in ("category", "default_severity", "mvp_tier", "description"):
        assert key in payload


def test_cli_findings_json_reports_only_heuristic_advisories(tmp_path):
    run_scan(
        config_path=Path("samples/support_refund_agent/shipgate.yaml"),
        output_dir=tmp_path,
        formats=["json"],
        ci_mode="advisory",
        packet_enabled=False,
    )

    result = runner.invoke(
        app,
        [
            "findings",
            "--from",
            str(tmp_path / "report.json"),
            "--provenance-kind",
            "keyword_heuristic,regex_heuristic",
            "--json",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["filters"]["provenance_kind"] == [
        "keyword_heuristic",
        "regex_heuristic",
    ]
    assert payload["filters"]["include_suppressed"] is False
    assert "suppressed_omitted" in payload["summary"]
    assert "suppressed_excluded" not in payload["summary"]
    # The only heuristic findings are the prohibited-action word matches,
    # published as non-blocking advisories (#1055 Option A, #1035); every
    # other heuristic policy match stays an evidence gap.
    assert payload["summary"]["matched_findings"] == len(payload["findings"]) > 0
    assert payload["summary"]["by_provenance_kind"]["keyword_heuristic"] == len(
        payload["findings"]
    )
    assert {finding["check_id"] for finding in payload["findings"]} == {
        "SHIP-SCOPE-PROHIBITED-TOOL-PRESENT"
    }
    assert all(finding["agent_action"] == "informational" for finding in payload["findings"])


def test_cli_findings_text_lists_heuristic_advisories_not_gaps(tmp_path):
    run_scan(
        config_path=Path("samples/support_refund_agent/shipgate.yaml"),
        output_dir=tmp_path,
        formats=["json"],
        ci_mode="advisory",
        packet_enabled=False,
    )

    result = runner.invoke(
        app,
        [
            "findings",
            "--from",
            str(tmp_path / "report.json"),
            "--provenance-kind",
            "keyword_heuristic",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "Scope: active findings only" in result.output
    assert "Provenance counts:" in result.output
    assert "keyword_heuristic:" in result.output
    # Only the advisory prohibited-action matches (#1035); no policy gap is
    # rendered as a finding.
    assert "SHIP-SCOPE-PROHIBITED-TOOL-PRESENT" in result.output
    assert "No findings matched." not in result.output
    assert "Policy applicability is supported only by heuristic evidence" not in result.output


def test_cli_findings_invalid_provenance_kind_exits_three(tmp_path):
    run_scan(
        config_path=Path("samples/support_refund_agent/shipgate.yaml"),
        output_dir=tmp_path,
        formats=["json"],
        ci_mode="advisory",
        packet_enabled=False,
    )

    result = runner.invoke(
        app,
        [
            "findings",
            "--from",
            str(tmp_path / "report.json"),
            "--provenance-kind",
            "made_up",
        ],
    )

    assert result.exit_code == 3
    assert "unsupported --provenance-kind value" in result.output


def test_cli_findings_pre_freeze_report_agent_mode_error(tmp_path, monkeypatch):
    """A pre-freeze report reaches an agent as a typed error with a route.

    Was "requires >= 0.15 for provenance_kind"; the 1.0 freeze routes every
    external report input through one boundary (#569). The agent-facing
    contract is unchanged: exit 3, `input_parse_error`, and a `next_actions`
    command that actually produces a readable report.
    """

    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    old_report = tmp_path / "report.json"
    old_report.write_text(
        json.dumps({"report_schema_version": "0.14", "findings": []}),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["findings", "--from", str(old_report), "--json"],
    )

    assert result.exit_code == 3
    assert "[report_schema_pre_freeze]" in result.output
    json_lines = [line for line in (result.output or "").splitlines() if line.startswith("{")]
    assert json_lines
    payload = json.loads(json_lines[-1])
    assert payload["error"] == "input_parse_error"
    assert payload["next_actions"][0]["command"] == (
        "agents-shipgate scan -c shipgate.yaml --format json"
    )


def test_cli_agent_mode_emits_structured_error_on_missing_config(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    result = runner.invoke(
        app,
        ["scan", "--config", str(tmp_path / "missing.yaml")],
    )

    assert result.exit_code == 2
    # Find the JSON line on stderr/stdout (typer.testing combines them).
    json_lines = [line for line in (result.output or "").splitlines() if line.startswith("{")]
    assert json_lines, f"no structured-error JSON line in output: {result.output!r}"
    payload = json.loads(json_lines[-1])
    assert payload["error"] == "config_error"
    assert "next_action" in payload


def test_cli_doctor_enumerates_sources():
    result = runner.invoke(
        app,
        [
            "doctor",
            "--config",
            "samples/support_refund_agent/shipgate.yaml",
        ],
    )

    assert result.exit_code == 0
    assert "Total tools:" in result.output
    assert "support_openapi" in result.output


def test_cli_scan_accepts_workspace(tmp_path):
    result = runner.invoke(
        app,
        [
            "scan",
            "--workspace",
            "samples/support_refund_agent",
            "--out",
            str(tmp_path),
            "--format",
            "json",
        ],
    )

    assert result.exit_code == 0
    assert "Project: support-refund-agent" in result.output


def test_cli_scan_workspace_writes_separate_report_dirs(tmp_path):
    result = runner.invoke(
        app,
        [
            "scan",
            "--workspace",
            "samples/multi_agent_workspace",
            "--out",
            str(tmp_path),
            "--format",
            "json",
            "--ci-mode",
            "advisory",
        ],
    )

    assert result.exit_code == 0
    assert "Scanning 2 manifests" in result.output
    assert len(list(tmp_path.glob("*/report.json"))) == 2
    # v0.8: per-manifest workspace summary leads with the baseline-aware
    # release_decision.decision, NOT the legacy baseline-blind summary.status.
    # Regression for PR #38 reviewer feedback.
    decision_lines = [line for line in result.output.splitlines() if "shipgate.yaml:" in line]
    assert decision_lines, "expected per-manifest summary lines in workspace output"
    for line in decision_lines:
        assert any(
            f": {decision} " in line
            for decision in ("blocked", "review_required", "insufficient_evidence", "passed")
        ), f"workspace summary line should lead with decision: {line!r}"
        assert "blockers=" in line


def test_cli_scan_workspace_continues_after_config_error(tmp_path):
    workspace = tmp_path / "workspace"
    valid = workspace / "valid"
    invalid = workspace / "invalid"
    valid.mkdir(parents=True)
    invalid.mkdir()
    (valid / "tools.json").write_text(
        """
{
  "tools": [
    {
      "name": "docs.lookup",
      "description": "Look up internal documentation metadata.",
      "annotations": {"readOnlyHint": true},
      "auth": {"mode": "none"}
    }
  ]
}
""",
        encoding="utf-8",
    )
    (valid / "shipgate.yaml").write_text(
        """
version: "0.1"
project:
  name: valid-workspace
agent:
  name: valid-agent
  declared_purpose:
    - read documentation
environment:
  target: local
tool_sources:
  - id: tools
    type: mcp
    path: tools.json
agent_bindings:
  declarations:
    - agent: root
      complete: true
      tools:
        - tool: docs.lookup
          source_id: tools
      handoffs: []
      reason: reviewed workspace test binding
action_surface:
  actions:
    - tool: docs.lookup
      source_id: tools
      effect: read
      authority:
        mode: none
""",
        encoding="utf-8",
    )
    (invalid / "shipgate.yaml").write_text("version: '0.1'\n", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "scan",
            "--workspace",
            str(workspace),
            "--out",
            str(tmp_path / "reports"),
            "--format",
            "json",
            "--ci-mode",
            "advisory",
        ],
    )

    assert result.exit_code == 2
    # v0.8: workspace per-manifest summaries lead with release_decision.
    # The clean valid manifest produces decision=passed.
    assert "valid/shipgate.yaml: passed" in result.output
    assert "invalid/shipgate.yaml: config_error" in result.output
    assert len(list((tmp_path / "reports").glob("*/report.json"))) == 1


def test_safe_output_name_normalizes_unsafe_segments():
    output_name = _safe_output_name(Path("../../etc/passwd/shipgate.yaml"))

    assert output_name
    assert "/" not in output_name
    assert "\\" not in output_name
    assert ":" not in output_name
    assert ".." not in output_name


def test_cli_verbose_json_logs(tmp_path):
    result = runner.invoke(
        app,
        [
            "scan",
            "--config",
            "samples/support_refund_agent/shipgate.yaml",
            "--out",
            str(tmp_path),
            "--format",
            "json",
            "--verbose",
        ],
        env={"AGENTS_SHIPGATE_LOG_FORMAT": "json"},
    )

    assert result.exit_code == 0
    assert '"message": "loaded sources"' in result.output
    assert '"source_count": 5' in result.output


def test_cli_doctor_json_includes_baseline_status():
    result = runner.invoke(
        app,
        [
            "doctor",
            "--config",
            "samples/support_refund_agent/shipgate.yaml",
            "--json",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert "baseline" in payload[0]
    assert payload[0]["baseline"]["default_path"] == ".agents-shipgate/baseline.json"


def test_cli_baseline_save_and_scan(tmp_path):
    sample = tmp_path / "support_refund_agent"
    shutil.copytree(
        "samples/support_refund_agent",
        sample,
        ignore=shutil.ignore_patterns("agents-shipgate-reports"),
    )
    sample_config = sample / "shipgate.yaml"
    baseline_path = tmp_path / "baseline.json"
    save = runner.invoke(
        app,
        [
            "baseline",
            "save",
            "--config",
            str(sample_config),
            "--out",
            str(baseline_path),
        ],
    )

    assert save.exit_code == 0
    assert baseline_path.exists()
    assert "Findings saved:" in save.output

    scan = runner.invoke(
        app,
        [
            "scan",
            "--config",
            str(sample_config),
            "--out",
            str(tmp_path / "reports"),
            "--format",
            "json",
            "--ci-mode",
            "strict",
            "--baseline",
            str(baseline_path),
        ],
    )

    # Baselines accept finding debt, never semantic evidence gaps. The support
    # fixture intentionally retains an unresolved wildcard surface, so strict
    # mode must still fail even when every fingerprint is baseline-matched.
    assert scan.exit_code == 20
    assert "Baseline delta: matched=" in scan.output


def test_cli_baseline_save_preserves_verification_evidence_and_report(tmp_path):
    sample = tmp_path / "support_refund_agent"
    shutil.copytree(
        "samples/support_refund_agent",
        sample,
        ignore=shutil.ignore_patterns("agents-shipgate-reports"),
    )
    reports = sample / "agents-shipgate-reports"
    reports.mkdir()
    preserved = {
        "report.json": b'{"current": "verification report"}\n',
        **{
            name: f"current verification artifact: {name}\n".encode()
            for name in VERIFIER_ROUTE_ARTIFACT_NAMES
        },
    }
    for name, contents in preserved.items():
        (reports / name).write_bytes(contents)

    baseline_path = sample / ".agents-shipgate" / "baseline.json"
    result = runner.invoke(
        app,
        [
            "baseline",
            "save",
            "--config",
            str(sample / "shipgate.yaml"),
            "--out",
            str(baseline_path),
        ],
    )

    assert result.exit_code == 0, result.output
    assert baseline_path.is_file()
    for name, contents in preserved.items():
        assert (reports / name).read_bytes() == contents, name


def test_cli_scan_missing_baseline_exits_three(tmp_path):
    result = runner.invoke(
        app,
        [
            "scan",
            "--config",
            "samples/support_refund_agent/shipgate.yaml",
            "--baseline",
            str(tmp_path / "missing-baseline.json"),
        ],
    )

    assert result.exit_code == 3
    assert "Baseline file not found" in result.output


# --- Ranked next-action diagnostics integration ----------------------------


def _stderr_json_lines(output: str) -> list[dict]:
    return [
        json.loads(line)
        for line in (output or "").splitlines()
        if line.strip().startswith("{") and '"error"' in line
    ]


def test_agent_mode_scan_missing_config_emits_next_actions(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    result = runner.invoke(app, ["scan", "--config", str(tmp_path / "missing.yaml")])

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    assert payloads, f"no agent-mode JSON in output: {result.output!r}"
    payload = payloads[-1]
    assert payload["error"] == "config_error"
    assert isinstance(payload["next_action"], str)
    assert payload["next_action"]
    assert isinstance(payload["next_actions"], list)
    assert payload["next_actions"]
    rank_one = payload["next_actions"][0]
    assert payload["next_action"] == rank_one["command"]


def test_agent_mode_doctor_missing_config_matches_scan(tmp_path, monkeypatch):
    """Cross-command consistency: scan and doctor surface the same diagnostic
    for missing manifest."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    scan_result = runner.invoke(app, ["scan", "--config", str(tmp_path / "missing.yaml")])
    doctor_result = runner.invoke(app, ["doctor", "--config", str(tmp_path / "missing.yaml")])

    scan_payload = _stderr_json_lines(scan_result.output)[-1]
    doctor_payload = _stderr_json_lines(doctor_result.output)[-1]
    # Same rank-1 next_action whether the agent reached for scan or doctor.
    assert (
        scan_payload["next_actions"][0]["command"] == doctor_payload["next_actions"][0]["command"]
    )


def test_detect_emits_negative_control_diagnostic_for_empty_workspace(
    tmp_path,
):
    # Empty workspace — no python, no pyproject, no prompts/tools.
    result = runner.invoke(app, ["detect", "--workspace", str(tmp_path), "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    diagnostics = payload.get("diagnostics", [])
    assert any(d["id"] == "SHIP-DIAG-NO-AGENT-SURFACE" for d in diagnostics)
    assert payload["next_actions"]
    rank_one = payload["next_actions"][0]
    assert rank_one["kind"] == "stop"
    # next_action stays string-typed even when rank-1 is "stop".
    assert isinstance(payload["next_action"], str)
    assert payload["next_action"].startswith("Stop:")


def test_detect_plain_json_carries_diagnostics_without_agent_mode(tmp_path):
    """Diagnostics surface in --json output even when AGENTS_SHIPGATE_AGENT_MODE
    is unset. The env var only gates structured-error stderr emission."""
    result = runner.invoke(app, ["detect", "--workspace", str(tmp_path), "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert "diagnostics" in payload
    assert "next_actions" in payload


def test_doctor_emits_unresolved_source_diagnostic_without_failing(tmp_path):
    """Deliberate behavior change: a required tool_sources path that doesn't
    resolve causes ``doctor --json`` to exit 0 with a diagnostic — not the
    legacy InputParseError(3)."""
    config = tmp_path / "shipgate.yaml"
    config.write_text(
        """
version: "0.1"
project:
  name: missing-source
agent:
  name: missing-source-agent
  declared_purpose:
    - test
environment:
  target: local
tool_sources:
  - id: missing
    type: mcp
    path: missing.json
""",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["doctor", "--config", str(config), "--json"])

    assert result.exit_code == 0, result.output
    payloads = json.loads(result.output)
    assert len(payloads) == 1
    payload = payloads[0]
    unresolved = payload["unresolved_sources"]
    assert len(unresolved) == 1
    assert unresolved[0]["id"] == "missing"
    assert unresolved[0]["declared_path"] == "missing.json"
    diag_ids = [d["id"] for d in payload["diagnostics"]]
    assert "SHIP-DIAG-MISSING-SOURCE-FILE" in diag_ids


def test_scan_still_raises_on_missing_required_source(tmp_path):
    """Regression guard: doctor's behavior change must not leak into scan.
    scan should still fail with InputParseError(3) when a required
    tool_sources path doesn't resolve."""
    config = tmp_path / "shipgate.yaml"
    config.write_text(
        """
version: "0.1"
project:
  name: missing-source
agent:
  name: missing-source-agent
  declared_purpose:
    - test
environment:
  target: local
tool_sources:
  - id: missing
    type: mcp
    path: missing.json
""",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["scan", "--config", str(config)])
    assert result.exit_code == 3


# Regression coverage for PR #47 reviewer findings -----------------------------


_MISSING_SOURCE_MANIFEST = """
version: "0.1"
project:
  name: missing-source
agent:
  name: missing-source-agent
  declared_purpose:
    - test
environment:
  target: local
tool_sources:
  - id: missing
    type: mcp
    path: missing.json
"""


def test_doctor_human_output_fails_loudly_on_missing_required_source(tmp_path):
    """P1-1 regression: the human (non-JSON) doctor output must not silently
    pass when a required tool_sources path doesn't resolve. It used to raise
    InputParseError(3); now it surfaces the diagnostic and exits 3."""
    config = tmp_path / "shipgate.yaml"
    config.write_text(_MISSING_SOURCE_MANIFEST, encoding="utf-8")

    result = runner.invoke(app, ["doctor", "--config", str(config)])

    assert result.exit_code == 3, result.output
    assert "Unresolved required sources:" in result.output
    assert "missing.json" in result.output
    assert "SHIP-DIAG-MISSING-SOURCE-FILE" in result.output


def test_missing_manifest_recovery_uses_config_workspace(tmp_path, monkeypatch):
    """P2-1 regression: agent-mode rank-1 command must point at the config's
    parent dir, not whichever cwd the CLI was invoked from."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    foreign_cwd = tmp_path / "elsewhere"
    foreign_cwd.mkdir()
    monkeypatch.chdir(foreign_cwd)

    config = tmp_path / "repo" / "shipgate.yaml"
    config.parent.mkdir()

    result = runner.invoke(app, ["scan", "--config", str(config)])

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    assert payloads, result.output
    rank_one = payloads[-1]["next_actions"][0]
    assert "agents-shipgate verify --workspace" in rank_one["command"]
    # Routes recovery to the config's parent directory, not the foreign cwd.
    assert str(tmp_path / "repo") in rank_one["command"]
    assert str(foreign_cwd) not in rank_one["command"]


def test_doctor_flags_outside_manifest_dir_source_as_diagnostic(tmp_path):
    """P2-2 regression: a required tool_sources path that resolves outside
    the manifest directory must surface as SHIP-DIAG-MISSING-SOURCE-FILE
    with reason="outside_manifest_dir" — not crash the loader."""
    repo = tmp_path / "repo"
    repo.mkdir()
    # The "outside" file genuinely exists, so the existence check alone
    # would pass it through. Containment must catch it.
    outside = tmp_path / "outside.json"
    outside.write_text('{"tools": []}', encoding="utf-8")

    config = repo / "shipgate.yaml"
    config.write_text(
        """
version: "0.1"
project:
  name: outside-source
agent:
  name: outside-source-agent
  declared_purpose:
    - test
environment:
  target: local
tool_sources:
  - id: escaped
    type: mcp
    path: ../outside.json
""",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["doctor", "--config", str(config), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)[0]
    unresolved = payload["unresolved_sources"]
    assert len(unresolved) == 1
    assert unresolved[0]["id"] == "escaped"
    assert unresolved[0]["reason"] == "outside_manifest_dir"
    diag = next(d for d in payload["diagnostics"] if d["id"] == "SHIP-DIAG-MISSING-SOURCE-FILE")
    assert "outside" in diag["next_actions"][0]["why"].lower()


def test_invalid_manifest_dispatches_to_invalid_diagnostic(tmp_path, monkeypatch):
    """P1 regression: ConfigError where the file exists but is invalid must
    surface SHIP-DIAG-INVALID-MANIFEST with an `edit` rank-1 action — NOT
    SHIP-DIAG-MISSING-MANIFEST with a detect/init command. Otherwise the
    coding agent runs `init`, which refuses to overwrite, and loops."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    config = tmp_path / "shipgate.yaml"
    # Valid YAML structure but schema-invalid (missing required project, etc.)
    config.write_text("not: a valid manifest\n", encoding="utf-8")

    for command in (["scan", "--config", str(config)], ["doctor", "--config", str(config)]):
        result = runner.invoke(app, command)
        assert result.exit_code == 2, result.output
        payloads = _stderr_json_lines(result.output)
        assert payloads, result.output
        rank_one = payloads[-1]["next_actions"][0]
        assert rank_one["kind"] == "edit", (
            f"{command[0]} dispatched to {rank_one!r}, expected kind=edit"
        )
        assert str(config) in rank_one["path"]
        # And the next_action string must NOT advertise a detect command —
        # that would route the agent away from the actual fix.
        assert not payloads[-1]["next_action"].startswith("agents-shipgate detect")


def test_invalid_yaml_manifest_dispatches_to_invalid_diagnostic(tmp_path, monkeypatch):
    """Companion to the schema-invalid case: an unparseable YAML file is
    also "exists but invalid" — same dispatch."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    config = tmp_path / "shipgate.yaml"
    config.write_text("version: '0.1\nproject:\n  name: \"x", encoding="utf-8")

    result = runner.invoke(app, ["scan", "--config", str(config)])

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    rank_one = payloads[-1]["next_actions"][0]
    assert rank_one["kind"] == "edit"
    assert str(config) in rank_one["path"]


def test_missing_manifest_command_quotes_workspace_with_spaces(tmp_path, monkeypatch):
    """P2 regression: dynamic `command` strings must POSIX-shell-quote
    paths so a coding-agent shell runner doesn't word-split a workspace
    containing spaces."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    spaced = tmp_path / "space path" / "repo dir"
    spaced.mkdir(parents=True)
    config = spaced / "shipgate.yaml"
    # File does not exist → MISSING-MANIFEST path → command embeds workspace.

    result = runner.invoke(app, ["scan", "--config", str(config)])

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    rank_one = payloads[-1]["next_actions"][0]
    command = rank_one["command"]
    # Path must round-trip through shlex; the quoted form survives split.
    import shlex

    parts = shlex.split(command)
    assert parts[:2] == ["agents-shipgate", "verify"]
    assert "--workspace" in parts
    workspace_arg = parts[parts.index("--workspace") + 1]
    assert workspace_arg == str(spaced)


def test_doctor_workspace_dispatches_invalid_manifest(tmp_path, monkeypatch):
    """P1 regression (round 3): doctor --workspace with an existing-but-invalid
    shipgate.yaml must surface SHIP-DIAG-INVALID-MANIFEST pointing at the
    actual file, not SHIP-DIAG-MISSING-MANIFEST with a detect command."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    repo = tmp_path / "repo"
    repo.mkdir()
    config = repo / "shipgate.yaml"
    # Schema-invalid (missing required project block) but valid YAML.
    config.write_text("not: a manifest\n", encoding="utf-8")

    result = runner.invoke(app, ["doctor", "--workspace", str(repo)])

    assert result.exit_code == 2, result.output
    payloads = _stderr_json_lines(result.output)
    assert payloads, result.output
    rank_one = payloads[-1]["next_actions"][0]
    assert rank_one["kind"] == "edit", (
        f"--workspace mode dispatched to {rank_one!r}, "
        "expected SHIP-DIAG-INVALID-MANIFEST edit action"
    )
    assert str(config) in rank_one["path"]
    assert not payloads[-1]["next_action"].startswith("agents-shipgate detect")


def test_scan_glob_dispatches_invalid_manifest(tmp_path, monkeypatch):
    """P1 regression (round 3): same dispatch must work for glob configs."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    repo = tmp_path / "subdir"
    repo.mkdir()
    config = repo / "shipgate.yaml"
    config.write_text("not: a manifest\n", encoding="utf-8")
    glob_pattern = str(tmp_path / "*" / "shipgate.yaml")

    result = runner.invoke(app, ["scan", "--config", glob_pattern])

    assert result.exit_code == 2, result.output
    payloads = _stderr_json_lines(result.output)
    rank_one = payloads[-1]["next_actions"][0]
    assert rank_one["kind"] == "edit"
    assert str(config) in rank_one["path"]


def test_glob_with_no_matches_yields_workspace_cwd_not_glob_chars(tmp_path, monkeypatch):
    """P1 regression (round 3): a glob with no matches must produce a
    missing-manifest hint targeting cwd, not a workspace argument
    containing literal `*` characters."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["scan", "--config", "no_such_dir/*/shipgate.yaml"])

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    rank_one = payloads[-1]["next_actions"][0]
    assert rank_one["kind"] == "command"
    # No literal glob metacharacter ends up in the workspace argument.
    import shlex as _shlex

    parts = _shlex.split(rank_one["command"])
    workspace_arg = parts[parts.index("--workspace") + 1]
    assert "*" not in workspace_arg
    assert "?" not in workspace_arg


def test_artifact_only_command_quotes_workspace_with_spaces(tmp_path, monkeypatch):
    """P2 regression (round 3): SHIP-DIAG-MCP-OPENAPI-ARTIFACT-ONLY's rank-1
    command must shell-quote the workspace path."""
    spaced = tmp_path / "space dir" / "artifact only"
    spaced.mkdir(parents=True)
    # Plant an MCP file matching MCP_PATTERNS so the artifact-only
    # diagnostic fires.
    (spaced / "mcp-tools.json").write_text('{"tools": [{"name": "x"}]}', encoding="utf-8")

    result = runner.invoke(app, ["detect", "--workspace", str(spaced), "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    diag_ids = [d["id"] for d in payload["diagnostics"]]
    assert "SHIP-DIAG-MCP-OPENAPI-ARTIFACT-ONLY" in diag_ids
    artifact_only = next(
        d for d in payload["diagnostics"] if d["id"] == "SHIP-DIAG-MCP-OPENAPI-ARTIFACT-ONLY"
    )
    command = artifact_only["next_actions"][0]["command"]
    import shlex as _shlex

    parts = _shlex.split(command)
    assert parts[0] == "agents-shipgate"
    workspace_arg = parts[parts.index("--workspace") + 1]
    assert workspace_arg == str(spaced)


def test_scan_bad_flag_value_does_not_dispatch_to_invalid_manifest(tmp_path, monkeypatch):
    """P1 regression (round 4): a bad CLI flag value (e.g. --fail-on banana)
    raises ConfigError before the manifest is touched. The error must NOT
    surface SHIP-DIAG-INVALID-MANIFEST claiming the loader rejected the
    file — the manifest is fine; the fix is the flag value."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")

    result = runner.invoke(
        app,
        [
            "scan",
            "--config",
            "samples/clean_read_only_agent/shipgate.yaml",
            "--fail-on",
            "banana",
        ],
    )

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    assert payloads, result.output
    rank_one = payloads[-1]["next_actions"][0]
    # Must not advertise an edit action against the manifest, and must
    # not advertise a detect/init command (this isn't a missing manifest
    # either — it's a flag-value problem).
    assert rank_one["kind"] != "edit", (
        f"flag-value error dispatched to {rank_one!r}; the manifest is fine"
    )
    assert "samples/clean_read_only_agent" not in str(rank_one.get("path") or "")


@pytest.mark.parametrize(
    ("bad_flag", "bad_value"),
    [
        ("--format", "txt"),
        ("--ci-mode", "yolo"),
        ("--packet-format", "docx"),
    ],
)
def test_scan_other_bad_flag_values_skip_manifest_diagnostic(
    tmp_path, monkeypatch, bad_flag, bad_value
):
    """P1 regression coverage for the rest of the option parsers."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")

    result = runner.invoke(
        app,
        [
            "scan",
            "--config",
            "samples/clean_read_only_agent/shipgate.yaml",
            bad_flag,
            bad_value,
        ],
    )

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    rank_one = payloads[-1]["next_actions"][0]
    assert rank_one["kind"] != "edit"


def test_absolute_glob_no_match_targets_glob_prefix(tmp_path, monkeypatch):
    """P2 regression (round 4): an absolute glob with no matches must route
    recovery to the longest non-glob prefix (the area the user explicitly
    pointed at), not the caller's cwd."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    foreign_cwd = tmp_path / "elsewhere"
    foreign_cwd.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(foreign_cwd)

    glob_pattern = str(repo / "*" / "shipgate.yaml")
    result = runner.invoke(app, ["scan", "--config", glob_pattern])

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    rank_one = payloads[-1]["next_actions"][0]
    assert rank_one["kind"] == "command"
    import shlex as _shlex

    parts = _shlex.split(rank_one["command"])
    workspace_arg = parts[parts.index("--workspace") + 1]
    # Routes to the explicit glob prefix, not the foreign cwd.
    assert workspace_arg == str(repo)
    assert workspace_arg != str(foreign_cwd)


def test_relative_glob_no_match_still_falls_back_to_cwd(tmp_path, monkeypatch):
    """A purely relative glob (no leading non-glob component) keeps the
    existing cwd-fallback behavior — there's no useful prefix to route to."""
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["scan", "--config", "*/shipgate.yaml"])

    assert result.exit_code == 2
    payloads = _stderr_json_lines(result.output)
    rank_one = payloads[-1]["next_actions"][0]
    import shlex as _shlex

    parts = _shlex.split(rank_one["command"])
    workspace_arg = parts[parts.index("--workspace") + 1]
    assert workspace_arg == str(tmp_path)


def test_doctor_edit_action_paths_include_manifest_directory(tmp_path):
    """P2-3 regression: edit-action paths must include the manifest's
    directory so workspace and nested-manifest runs route the agent to
    the correct file, not just `shipgate.yaml:<line>`."""
    repo = tmp_path / "subdir"
    repo.mkdir()
    config = repo / "shipgate.yaml"
    config.write_text(_MISSING_SOURCE_MANIFEST, encoding="utf-8")

    result = runner.invoke(app, ["doctor", "--config", str(config), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)[0]
    diag = next(d for d in payload["diagnostics"] if d["id"] == "SHIP-DIAG-MISSING-SOURCE-FILE")
    edit_path = diag["next_actions"][0]["path"]
    # Edit target carries the directory the user pointed doctor at.
    assert str(config) in edit_path
    assert edit_path != "shipgate.yaml" and not edit_path.startswith("shipgate.yaml:")
