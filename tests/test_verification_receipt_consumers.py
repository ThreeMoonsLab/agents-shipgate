"""The three receipt consumers, fed real ``verify`` output (#1022).

``attest``, ``org bundle`` and the GitHub Action's output step each gated
receipt validation on a version literal the engine had stopped emitting —
verifier ``0.5``–``0.7`` and ``shipgate.verify_run/v3`` — and every test fed
them synthetic dictionaries with no receipt beside them. So ``attest`` crashed
on every current verify output, ``org bundle`` published a forged receipt
identity, and the Action exported four empty identities and an unchecked
receipt path. These tests run ``verify`` on a git-initialised copy of
``samples/support_refund_agent`` and hand its directory to all three.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib
import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import jsonschema
import pytest
from typer.testing import CliRunner

from agents_shipgate.cli.main import app
from agents_shipgate.schemas.attestation import ATTESTATION_SCHEMA_VERSION
from agents_shipgate.schemas.legacy_verifier_shapes import (
    LEGACY_VERIFIER_SHAPES,
    has_legacy_verifier_shape,
)
from agents_shipgate.schemas.verification_identity import (
    VERIFIER_SCHEMA_VERSIONS_BEFORE_RECEIPTS,
    requires_verification_receipt,
)
from agents_shipgate.schemas.verifier import VerifierArtifact
from agents_shipgate.schemas.verify_run import VERIFY_RUN_SCHEMA_VERSION
from scripts.github_action_outputs import append_step_summary, extract_outputs

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE = REPO_ROOT / "samples" / "support_refund_agent"
ATTESTATION_SCHEMA = json.loads(
    (REPO_ROOT / "docs" / f"attestation-schema.v{ATTESTATION_SCHEMA_VERSION}.json").read_text(
        encoding="utf-8"
    )
)
CURRENT_VERIFIER = VerifierArtifact.model_fields["verifier_schema_version"].default
IDENTITY_FIELDS = ("request_id", "receipt_id", "decision_id", "artifact_set_id")
#: The identity fields verifier 0.5 added with receipts; no legacy verifier has one.
RECEIPT_ERA_FIELDS = (
    "request_id",
    "subject_id",
    "input_set_id",
    "engine_requirement_id",
    "executor_id",
    "decision_id",
)
RECEIPT = "verification-receipt.json"
LEGACY_VERSIONS = sorted(VERIFIER_SCHEMA_VERSIONS_BEFORE_RECEIPTS)
#: One ``verifier.json`` per legacy version, as the build that wrote it wrote
#: it, with only the run's absolute paths replaced by ``/workspace``. Each is
#: ``verify`` on a git-initialised copy of that tree's
#: ``samples/clean_read_only_agent`` (decision ``passed``):
#:
#: - ``0.1``: tag ``v0.15.0``, the last release that wrote ``0.1``;
#: - ``0.2``: ``d4407d816b``, the last commit that wrote ``0.2``;
#: - ``0.3``: ``15beff67ee``, the last commit that wrote ``0.3``;
#: - ``0.4``: ``358f7eec5d`` (#272), the one commit that wrote ``0.4``.
LEGACY_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "legacy_verifier"

runner = CliRunner()


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _repo(root: Path, *, sample: bool = True) -> Path:
    repo = root / "repo"
    if sample:
        shutil.copytree(SAMPLE, repo)
    else:
        repo.mkdir()
        (repo / ".mcp.json").write_text('{"mcpServers": {}}\n', encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    return repo


def _verify(repo: Path, out: Path, *, config: str = "shipgate.yaml") -> int:
    result = runner.invoke(
        app,
        [
            "verify",
            "--workspace",
            str(repo),
            "--config",
            str(repo / config),
            "--ci-mode",
            "advisory",
            "--json",
            "--out",
            str(out),
        ],
    )
    assert (out / "verifier.json").is_file(), result.output
    return result.exit_code


@pytest.fixture(scope="module")
def verified(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """One real verify run on the sample, shared read-only by every test."""

    root = tmp_path_factory.mktemp("receipt-consumers")
    repo = _repo(root)
    out = root / "verify-out"
    assert _verify(repo, out) == 0
    return repo, out


@pytest.fixture
def run(verified: tuple[Path, Path], tmp_path: Path) -> tuple[Path, Path]:
    """A private copy of the verify output, free to tamper with."""

    repo, out = verified
    copy = tmp_path / "verify-out"
    shutil.copytree(out, copy)
    return repo, copy


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _attest(out: Path, target: Path) -> object:
    return runner.invoke(
        app, ["attest", "--from", str(out / "verifier.json"), "--out", str(target)]
    )


def _bundle(repo: Path, out: Path) -> object:
    return runner.invoke(
        app,
        [
            "org",
            "bundle",
            "--workspace",
            str(repo),
            "--config",
            str(repo / "shipgate.yaml"),
            "--from",
            str(out / "verifier.json"),
            "--json",
        ],
    )


def _legacy(version: str) -> dict:
    return _json(LEGACY_FIXTURES / f"verifier.v{version}.json")


def _legacy_run(root: Path, verifier: dict) -> Path:
    """A verify output directory holding only ``verifier.json``, as a legacy run left it."""

    out = root / "legacy-out"
    out.mkdir()
    (out / "verifier.json").write_text(json.dumps(verifier, indent=2), encoding="utf-8")
    return out


def _tamper(out: Path, field: str) -> None:
    receipt = _json(out / RECEIPT)
    receipt[field] = "sha256:" + ("f" if field == "receipt_id" else "e") * 64
    (out / RECEIPT).write_text(json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")


# --- the run itself is current output ---------------------------------------


def test_the_fixture_is_current_verify_output(verified: tuple[Path, Path]) -> None:
    _repo_path, out = verified
    verifier = _json(out / "verifier.json")

    assert verifier["verifier_schema_version"] == CURRENT_VERIFIER
    assert verifier["verifier_schema_version"] not in VERIFIER_SCHEMA_VERSIONS_BEFORE_RECEIPTS
    assert _json(out / "verify-run.json")["schema_version"] == VERIFY_RUN_SCHEMA_VERSION
    assert verifier["execution"] == "succeeded"
    assert requires_verification_receipt(verifier) is True
    assert (out / RECEIPT).is_file()


@pytest.mark.parametrize("agent_mode", ["0", "1"])
def test_reproduce_returns_mismatch_as_data(
    run: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, agent_mode: str
) -> None:
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", agent_mode)
    _repo_path, out = run
    args = ["verification", "reproduce", "--receipt", str(out / RECEIPT), "--artifacts-root", str(out)]
    good = runner.invoke(app, args)
    assert good.exit_code == 0, good.output
    assert json.loads(good.stdout)["valid"] is True

    with (out / "verifier.json").open("a", encoding="utf-8") as artifact:
        artifact.write("\n")
    failed = runner.invoke(app, args)
    assert failed.exit_code == 3, failed.output
    payload = json.loads(failed.stdout)
    assert payload["valid"] is False
    assert "verifier" in payload["mismatch"]
    assert failed.stderr == ""


def test_prepare_rejects_an_explicit_config_outside_the_workspace(run: tuple[Path, Path]) -> None:
    repo, out = run
    external = out / "shipgate.yaml"
    external.write_text((repo / "shipgate.yaml").read_text())
    result = runner.invoke(
        app, ["verification", "prepare", "--workspace", str(repo), "--config", str(external),
              "--out", str(out / "external-prepare" / "plan.json")],
        env={"AGENTS_SHIPGATE_AGENT_MODE": "1"},
    )
    assert result.exit_code == 2, result.output
    assert "Path escapes workspace" in result.stderr
    [line] = [line for line in result.stderr.splitlines() if line.startswith("{")]
    assert json.loads(line)["error"] == "config_error"
    assert "Traceback" not in result.stderr


# --- attest -----------------------------------------------------------------


def test_attest_binds_the_receipt_of_a_real_verify_run(
    run: tuple[Path, Path], tmp_path: Path
) -> None:
    _repo_path, out = run
    target = tmp_path / "attestation.json"

    result = _attest(out, target)

    assert result.exit_code == 0, result.output
    attestation = _json(target)
    receipt = _json(out / RECEIPT)
    assert attestation["verification_receipt_sha256"] == (
        hashlib.sha256((out / RECEIPT).read_bytes()).hexdigest()
    )
    for field in IDENTITY_FIELDS:
        assert attestation[field] == receipt[field]
        assert attestation[field]
    report = _json(out / "report.json")
    policy = json.dumps(report["effective_policy"], sort_keys=True, separators=(",", ":"))
    assert attestation["policy_snapshot_sha256"] == hashlib.sha256(policy.encode()).hexdigest()
    assert attestation["human_ack"]["satisfied"] == report["human_ack"]["satisfied"]
    assert attestation["artifact_sha256"]["report_json"] == hashlib.sha256((out / "report.json").read_bytes()).hexdigest()
    jsonschema.validate(attestation, ATTESTATION_SCHEMA)


@pytest.mark.parametrize("field", ["receipt_id", "decision_id"])
def test_attest_refuses_a_tampered_receipt_in_one_line(
    run: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    _repo_path, out = run
    _tamper(out, field)
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    target = tmp_path / "attestation.json"

    result = _attest(out, target)

    assert result.exit_code == 3
    assert "Traceback" not in result.output
    assert not target.exists()
    message = next(
        line for line in result.output.splitlines() if line.startswith("Verification receipt")
    )
    assert message.startswith(f"Verification receipt error ({RECEIPT}): ")
    assert f"{field} must hash" in message
    agent_line = json.loads(
        [line for line in result.output.splitlines() if line.startswith("{")][-1]
    )
    assert agent_line["error"] == "input_parse_error"
    assert agent_line["exit_code"] == 3
    assert agent_line["message"] == message
    assert agent_line["next_action"]
    assert agent_line["next_actions"][0]["kind"] == "review"


# --- org bundle -------------------------------------------------------------


def test_org_bundle_publishes_the_validated_receipt_identity(run: tuple[Path, Path]) -> None:
    repo, out = run

    result = _bundle(repo, out)

    assert result.exit_code == 0, result.output
    bundle = json.loads(result.output)
    receipt = _json(out / RECEIPT)
    for field in IDENTITY_FIELDS:
        assert bundle[field] == receipt[field]
        assert bundle["attestation"][field] == receipt[field]
    assert bundle["attestation"]["verification_receipt_sha256"] == (
        hashlib.sha256((out / RECEIPT).read_bytes()).hexdigest()
    )
    assert bundle["artifacts"]["verification_receipt"]["sha256"]


def test_org_bundle_accepts_the_attestation_attest_wrote(run: tuple[Path, Path]) -> None:
    """The Action's order: ``attest`` beside the run, then ``org bundle``."""

    repo, out = run
    assert _attest(out, out / "attestation.json").exit_code == 0

    result = _bundle(repo, out)

    assert result.exit_code == 0, result.output
    bundle = json.loads(result.output)
    assert bundle["receipt_id"] == _json(out / RECEIPT)["receipt_id"]
    assert bundle["source_attestation"]


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("verdict", "decision", "passed"),
        ("capability", "added", 900),
        ("human_ack", "satisfied", False),
        ("capability_lock", "source_set_hash", "0" * 64),
        (None, "head_tree_sha", "0" * 40),
        (None, "policy_snapshot_sha256", "0" * 64),
        (None, "run_id", "sha256:" + "0" * 64),
    ],
)
def test_org_bundle_refuses_attestation_fields_that_disagree_with_a_valid_receipt(
    run: tuple[Path, Path], section: str | None, field: str, value: object,
) -> None:
    repo, out = run
    path = out / "attestation.json"
    assert _attest(out, path).exit_code == 0
    attestation = _json(path)
    data = attestation[section] if section is not None else attestation
    assert data[field] != value
    data[field] = value
    path.write_text(json.dumps(attestation), encoding="utf-8")

    result = _bundle(repo, out)

    assert result.exit_code == 3
    field_path = f"{section}.{field}" if section else field
    assert f"Attestation {field_path} does not match verifier.json" in result.output


@pytest.mark.parametrize("receipt_backed", [False, True])
def test_org_bundle_requires_approval_to_match_the_verified_head(tmp_path: Path, receipt_backed: bool) -> None:
    repo = _repo(tmp_path)
    out = tmp_path / "verify-out"
    config = "shipgate.yaml" if receipt_backed else "missing.yaml"
    assert _verify(repo, out, config=config) == (0 if receipt_backed else 2)
    path = out / "attestation.json"
    assert _attest(out, path).exit_code == 0
    attestation = _json(path)
    attestation["approval"] = {
        "status": "not_approved",
        "source": "github_pull_request_reviews",
        "source_sha256": "0" * 64,
        "pr_number": "42",
        "pr_author": "test-author",
        "head_sha": "0" * 40,
    }
    path.write_text(json.dumps(attestation), encoding="utf-8")
    result = _bundle(repo, out)
    assert result.exit_code == 3
    expected = "does not match the receipt-bound head commit" if receipt_backed else "needs the verification receipt"
    assert expected in result.output


def test_org_bundle_reports_invalid_attestation_as_explicit_input_error(
    run: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    repo, out = run
    (out / "attestation.json").write_text('{"verdict": []}', encoding="utf-8")

    result = _bundle(repo, out)

    assert result.exit_code == 3
    assert "does not match the release attestation schema" in result.output
    error = json.loads(result.stderr.splitlines()[-1])
    assert error["error"] == "input_parse_error"
    assert error["next_actions"][0]["kind"] == "review"


@pytest.mark.parametrize("field", ["receipt_id", "decision_id"])
def test_org_bundle_refuses_a_forged_receipt_identity(
    run: tuple[Path, Path], field: str
) -> None:
    repo, out = run
    _tamper(out, field)

    result = _bundle(repo, out)

    assert result.exit_code == 3
    assert "Traceback" not in result.output
    assert f"Verification receipt error ({RECEIPT}): " in result.output
    assert "sha256:" + "f" * 64 not in result.output
    assert "sha256:" + "e" * 64 not in result.output


def test_org_bundle_refuses_an_attestation_from_another_run(run: tuple[Path, Path]) -> None:
    """The identity cross-check that a version literal had left as dead code."""

    repo, out = run
    assert _attest(out, out / "attestation.json").exit_code == 0
    attestation = _json(out / "attestation.json")
    attestation["receipt_id"] = "sha256:" + "f" * 64
    (out / "attestation.json").write_text(json.dumps(attestation), encoding="utf-8")

    result = _bundle(repo, out)

    assert result.exit_code == 3
    assert "Attestation receipt_id does not match the terminal verification receipt" in (
        result.output
    )


# --- the GitHub Action's output step ----------------------------------------


def test_action_outputs_publish_the_validated_receipt_identity(run: tuple[Path, Path]) -> None:
    _repo_path, out = run

    outputs = extract_outputs(out)

    receipt = _json(out / RECEIPT)
    for field in IDENTITY_FIELDS:
        assert outputs[field] == receipt[field]
        assert outputs[field]
    assert outputs["verification_receipt_json"] == out / RECEIPT


@pytest.mark.parametrize("field", ["receipt_id", "decision_id"])
def test_action_outputs_fail_the_step_on_a_tampered_receipt(
    run: tuple[Path, Path], field: str
) -> None:
    _repo_path, out = run
    _tamper(out, field)

    with pytest.raises(ValueError, match=f"{field} must hash"):
        extract_outputs(out)


def test_action_outputs_fail_when_verifier_identity_disagrees_with_the_receipt(
    run: tuple[Path, Path],
) -> None:
    """A ``verifier.json`` that is not the one the receipt binds is caught."""

    _repo_path, out = run
    verifier = _json(out / "verifier.json")
    verifier["decision_id"] = "sha256:" + "e" * 64
    (out / "verifier.json").write_text(json.dumps(verifier, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="verifier_json"):
        extract_outputs(out)


# --- a missing receipt fails closed; a legacy verifier owes none ------------


def test_a_missing_receipt_fails_closed_in_all_three_consumers(
    run: tuple[Path, Path], tmp_path: Path
) -> None:
    repo, out = run
    (out / RECEIPT).unlink()

    attest = _attest(out, tmp_path / "attestation.json")
    assert attest.exit_code == 3
    assert f"{RECEIPT} is missing" in attest.output
    assert not (tmp_path / "attestation.json").exists()

    bundle = _bundle(repo, out)
    assert bundle.exit_code == 3
    assert f"{RECEIPT} is missing" in bundle.output

    with pytest.raises(ValueError, match=f"{RECEIPT} is missing"):
        extract_outputs(out)


@pytest.mark.parametrize("legacy", LEGACY_VERSIONS)
def test_a_verifier_from_before_receipts_owes_none(
    verified: tuple[Path, Path], tmp_path: Path, legacy: str
) -> None:
    """What a ``0.1``-``0.4`` build wrote is read by all three, with no receipt."""

    repo, _out = verified
    verifier = _legacy(legacy)
    assert verifier["verifier_schema_version"] == legacy
    assert (verifier["decision"], verifier["can_merge_without_human"]) == ("passed", True)
    out = _legacy_run(tmp_path, verifier)

    attest = _attest(out, tmp_path / "attestation.json")
    assert attest.exit_code == 0, attest.output
    attestation = _json(tmp_path / "attestation.json")
    assert all(attestation[field] is None for field in IDENTITY_FIELDS)
    assert attestation["verification_receipt_sha256"] is None
    assert attestation["verdict"]["decision"] == "passed"

    bundle = _bundle(repo, out)
    assert bundle.exit_code == 0, bundle.output
    assert json.loads(bundle.output)["receipt_id"] is None

    outputs = extract_outputs(out)
    assert all(outputs[field] == "" for field in IDENTITY_FIELDS)
    assert outputs["verification_receipt_json"] == ""
    assert outputs["merge_verdict"] == "mergeable"


def _with_unnamed_key(verifier: dict) -> None:
    verifier["capability_review"]["policy_weakening_proven"] = False


def _with_wrong_type(verifier: dict) -> None:
    verifier["changed_files"] = "shipgate.yaml"


@pytest.mark.parametrize("edit", [_with_unnamed_key, _with_wrong_type])
@pytest.mark.parametrize("legacy", LEGACY_VERSIONS)
def test_a_legacy_label_without_that_versions_shape_owes_a_receipt(
    verified: tuple[Path, Path], tmp_path: Path, legacy: str, edit
) -> None:
    """A ``0.1``-``0.4`` label is honoured only on that version's shape (#1069)."""

    repo, _out = verified
    verifier = _legacy(legacy)
    edit(verifier)
    out = _legacy_run(tmp_path, verifier)

    attest = _attest(out, tmp_path / "attestation.json")
    assert attest.exit_code == 3
    assert f"{RECEIPT} is missing" in attest.output
    assert not (tmp_path / "attestation.json").exists()

    bundle = _bundle(repo, out)
    assert bundle.exit_code == 3
    assert f"{RECEIPT} is missing" in bundle.output

    with pytest.raises(ValueError, match=f"{RECEIPT} is missing"):
        extract_outputs(out)


@pytest.mark.parametrize("keep", ["receipt_era_removed", "label_top_level_only"])
@pytest.mark.parametrize("legacy", LEGACY_VERSIONS)
def test_current_output_under_a_legacy_label_owes_a_receipt(
    run: tuple[Path, Path], tmp_path: Path, legacy: str, keep: str
) -> None:
    """Current ``verify`` output under each ``0.1``-``0.4`` label owes a receipt in all three.

    Either with the receipt-era identity fields removed, or with only the
    top-level keys that version's schema names (#1069).
    """

    repo, out = run
    (out / RECEIPT).unlink()
    verifier = _json(out / "verifier.json")
    named = LEGACY_VERIFIER_SHAPES[legacy]["root"]["properties"]
    verifier = {
        key: value
        for key, value in verifier.items()
        if (key in named if keep == "label_top_level_only" else key not in RECEIPT_ERA_FIELDS)
    }
    verifier.update(
        verifier_schema_version=legacy,
        decision="passed",
        merge_verdict="mergeable",
        can_merge_without_human=True,
    )
    if keep == "label_top_level_only":
        # Every top-level key is one the label's schema names.
        assert set(verifier) <= set(named)
    assert has_legacy_verifier_shape(verifier, legacy) is False
    (out / "verifier.json").write_text(json.dumps(verifier, indent=2), encoding="utf-8")
    report = _json(out / "report.json")
    report["release_decision"]["decision"] = "passed"
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    attest = _attest(out, tmp_path / "attestation.json")
    assert attest.exit_code == 3
    assert f"{RECEIPT} is missing" in attest.output
    assert not (tmp_path / "attestation.json").exists()

    bundle = _bundle(repo, out)
    assert bundle.exit_code == 3
    assert f"{RECEIPT} is missing" in bundle.output

    with pytest.raises(ValueError, match=f"{RECEIPT} is missing"):
        extract_outputs(out)


def test_a_relabelled_current_verifier_is_not_legacy(
    run: tuple[Path, Path], tmp_path: Path
) -> None:
    """A ``0.4`` label on a payload that carries receipt-era identities is not believed.

    Review C1-3: current output relabelled ``0.4``, claiming a pass, with its
    receipt deleted, was accepted by all three consumers.
    """

    repo, out = run
    (out / RECEIPT).unlink()
    verifier = _json(out / "verifier.json")
    verifier.update(
        {
            "verifier_schema_version": "0.4",
            "decision": "passed",
            "merge_verdict": "mergeable",
            "can_merge_without_human": True,
        }
    )
    (out / "verifier.json").write_text(json.dumps(verifier, indent=2), encoding="utf-8")

    attest = _attest(out, tmp_path / "attestation.json")
    assert attest.exit_code == 3
    assert f"{RECEIPT} is missing" in attest.output
    assert not (tmp_path / "attestation.json").exists()

    bundle = _bundle(repo, out)
    assert bundle.exit_code == 3
    assert f"{RECEIPT} is missing" in bundle.output

    with pytest.raises(ValueError, match=f"{RECEIPT} is missing"):
        extract_outputs(out)


def test_action_outputs_refuse_a_report_outcome_no_receipt_binds(
    run: tuple[Path, Path],
) -> None:
    """Review C1-1: the step publishes ``report.json``'s decision, so it owes the receipt.

    ``verifier.json`` stripped to a run that states nothing, the receipt
    deleted, and ``report.json`` saying ``passed``: the step published
    ``decision=passed`` and ``merge_verdict=mergeable`` with no receipt.
    """

    _repo_path, out = run
    verifier = _json(out / "verifier.json")
    verifier["execution"] = verifier["head_status"] = "not_run"
    for key in ("decision", "release_decision", "merge_verdict", "control"):
        verifier.pop(key, None)
    (out / "verifier.json").write_text(json.dumps(verifier, indent=2), encoding="utf-8")
    (out / RECEIPT).unlink()
    report = _json(out / "report.json")
    report["release_decision"]["decision"] = "passed"
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    assert requires_verification_receipt(verifier) is False
    # The verifier still names the report as its own, so the step reads it.
    assert verifier["head_report_json"]
    assert verifier["artifacts"]["report_json"]

    with pytest.raises(ValueError, match=f"{RECEIPT} is missing"):
        extract_outputs(out)


def test_action_outputs_publish_nothing_from_a_report_the_verifier_does_not_name(
    run: tuple[Path, Path],
) -> None:
    """The same edit, with the report unnamed too, publishes no outcome at all."""

    _repo_path, out = run
    verifier = _json(out / "verifier.json")
    verifier["execution"] = verifier["head_status"] = "not_run"
    for key in ("decision", "release_decision", "merge_verdict", "control", "head_report_json"):
        verifier.pop(key, None)
    verifier["artifacts"].pop("report_json")
    (out / "verifier.json").write_text(json.dumps(verifier, indent=2), encoding="utf-8")
    (out / RECEIPT).unlink()
    report = _json(out / "report.json")
    report["release_decision"]["decision"] = "passed"
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    outputs = extract_outputs(out)

    assert outputs["decision"] == ""
    assert outputs["merge_verdict"] not in {"mergeable", "passed"}
    assert outputs["ci_would_fail"] == "false"
    assert outputs["blocker_count"] == 0
    assert all(outputs[field] == "" for field in IDENTITY_FIELDS)


# --- runs that state no outcome are not closed by a receipt -----------------


@pytest.mark.parametrize("route", ["host_only", "missing_manifest"])
def test_a_run_that_states_no_outcome_owes_no_receipt(tmp_path: Path, route: str) -> None:
    """The manifest-free host route and a failed run publish, they do not fail.

    The engine writes no receipt for either; failing closed on them would turn
    the host-only advisory workflow red on every pull request.
    """

    repo = _repo(tmp_path, sample=route == "missing_manifest")
    out = tmp_path / "verify-out"
    exit_code = _verify(
        repo, out, config="missing.yaml" if route == "missing_manifest" else "shipgate.yaml"
    )
    assert exit_code == (2 if route == "missing_manifest" else 0)
    verifier = _json(out / "verifier.json")
    assert verifier["verifier_schema_version"] == CURRENT_VERIFIER
    assert verifier["execution"] == ("failed" if route == "missing_manifest" else "not_run")
    assert not (out / RECEIPT).exists()
    assert not (out / "report.json").exists()
    assert requires_verification_receipt(verifier) is False

    outputs = extract_outputs(out)

    assert outputs["merge_verdict"] == "unknown"
    assert outputs["can_merge_without_human"] == "false"
    assert all(outputs[field] == "" for field in IDENTITY_FIELDS)
    assert outputs["verification_receipt_json"] == ""


def test_attest_and_bundle_ignore_an_unbound_report(tmp_path: Path) -> None:
    repo = _repo(tmp_path, sample=True)
    out = tmp_path / "verify-out"
    assert _verify(repo, out, config="missing.yaml") == 2
    assert not (out / RECEIPT).exists()
    (out / "report.json").write_text(
        json.dumps({
            "human_ack": {"satisfied": True},
            "effective_policy": {"ci_mode": "advisory"},
            "privacy_audit": {"test_marker": True},
        }),
        encoding="utf-8",
    )

    target = out / "attestation.json"
    result = _attest(out, target)

    assert result.exit_code == 0, result.output
    attestation = _json(target)
    assert attestation["human_ack"]["satisfied"] is None
    assert attestation["policy_snapshot_sha256"] is None
    assert "report_json" not in attestation["artifact_sha256"]

    result = _bundle(repo, out)
    assert result.exit_code == 0, result.output
    bundle = json.loads(result.output)
    assert bundle["privacy"] == {}
    assert bundle["source_report"] is None
    assert "report" not in bundle["artifacts"]


def test_the_host_route_ignores_an_earlier_runs_report(
    run: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Action ignores a stale report restored after the host run's cleanup."""

    _sample_repo, out = run
    earlier = _json(out / "report.json")
    assert earlier["release_decision"]["decision"]
    host_root = tmp_path / "host"
    host_root.mkdir()
    repo = _repo(host_root, sample=False)

    assert _verify(repo, out) == 0

    verifier = _json(out / "verifier.json")
    assert verifier["execution"] == "not_run"
    assert verifier["head_report_json"] is None
    assert "report_json" not in verifier["artifacts"]
    assert not (out / RECEIPT).exists()
    assert not (out / "report.json").exists()
    (out / "report.json").write_text(json.dumps(earlier), encoding="utf-8")

    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    outputs = extract_outputs(out)
    append_step_summary(out, outputs)

    assert outputs["merge_verdict"] == "unknown"
    assert outputs["decision"] == ""
    assert outputs["status"] == ""
    assert outputs["blocker_count"] == 0
    assert outputs["ci_would_fail"] == "false"
    assert all(outputs[field] == "" for field in IDENTITY_FIELDS)
    assert outputs["verification_receipt_json"] == ""
    text = summary.read_text(encoding="utf-8")
    assert "Merge verdict: `unknown`" in text
    assert "Release gate:" not in text
    assert "Report JSON:" not in text


def test_a_no_outcome_run_cannot_carry_a_forged_attestation_identity(
    tmp_path: Path,
) -> None:
    """With no receipt to check against, a bundle publishes no receipt identity."""

    repo = _repo(tmp_path)
    out = tmp_path / "verify-out"
    assert _verify(repo, out, config="missing.yaml") == 2
    assert _attest(out, out / "attestation.json").exit_code == 0
    attestation = _json(out / "attestation.json")
    assert all(attestation[field] is None for field in IDENTITY_FIELDS)
    # A complete forged identity: the attestation model alone accepts it.
    attestation.update({field: "sha256:" + "f" * 64 for field in IDENTITY_FIELDS})
    attestation["verification_receipt_sha256"] = "f" * 64
    (out / "attestation.json").write_text(json.dumps(attestation), encoding="utf-8")

    result = _bundle(repo, out)

    assert result.exit_code == 3
    assert "Attestation request_id names a verification receipt" in result.output


def test_org_bundle_refuses_a_release_outcome_from_a_run_that_stated_none(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    out = tmp_path / "verify-out"
    assert _verify(repo, out, config="missing.yaml") == 2
    assert not (out / RECEIPT).exists()
    path = out / "attestation.json"
    assert _attest(out, path).exit_code == 0
    attestation = _json(path)
    attestation["verdict"].update(
        merge_verdict="mergeable", decision="passed", can_merge_without_human=True,
    )
    path.write_text(json.dumps(attestation), encoding="utf-8")

    result = _bundle(repo, out)

    assert result.exit_code == 3
    assert "Attestation verdict.merge_verdict does not match verifier.json" in result.output


# --- the predicate ----------------------------------------------------------


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.1", False),
        ("0.2", False),
        ("0.3", False),
        ("0.4", False),
        ("0.5", True),
        ("0.7", True),
        ("0.8", True),
        ("0.21", True),
        ("0.22", True),
        # A version newer than this build is never read as one that owes none.
        ("0.23", True),
        ("1.0", True),
        (None, True),
    ],
)
def test_the_predicate_names_only_the_versions_before_receipts(
    version: str | None, expected: bool
) -> None:
    # Output a legacy build wrote, which states a pass: a legacy label reads its
    # own version's output; every other label, or none, reads each version's.
    written = [version] if version in VERIFIER_SCHEMA_VERSIONS_BEFORE_RECEIPTS else LEGACY_VERSIONS
    for source in written:
        payload = _legacy(source)
        if version is None:
            del payload["verifier_schema_version"]
        else:
            payload["verifier_schema_version"] = version
        assert requires_verification_receipt(payload) is expected


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"execution": "not_run", "merge_verdict": "unknown"}, False),
        ({"execution": "failed", "merge_verdict": "unknown"}, False),
        ({"head_status": "failed", "merge_verdict": "unknown"}, False),
        ({"merge_verdict": "unknown", "can_merge_without_human": False}, False),
        ({}, False),
        # The engine closes these with a receipt.
        ({"execution": "skipped", "merge_verdict": "mergeable"}, True),
        ({"execution": "succeeded"}, True),
        ({"head_status": "succeeded"}, True),
        # A run that states any outcome owes one, whatever it calls its execution.
        ({"execution": "failed", "merge_verdict": "mergeable"}, True),
        ({"execution": "failed", "can_merge_without_human": True}, True),
        ({"execution": "not_run", "decision": "passed"}, True),
        ({"execution": "not_run", "release_decision": {"decision": "passed"}}, True),
        # Unhashable junk is read, not raised on.
        ({"execution": ["succeeded"], "verifier_schema_version": ["0.4"]}, False),
    ],
)
def test_the_predicate_reads_the_outcome_a_verifier_states(
    payload: dict, expected: bool
) -> None:
    payload = {"verifier_schema_version": CURRENT_VERIFIER, **payload}
    assert requires_verification_receipt(payload) is expected


@pytest.mark.parametrize("field", RECEIPT_ERA_FIELDS)
def test_a_legacy_label_on_a_receipt_era_payload_is_not_believed(field: str) -> None:
    for written in LEGACY_VERSIONS:
        legacy = _legacy(written)
        assert requires_verification_receipt(legacy) is False
        # A field only receipt-era output carries, even null, is never legacy.
        assert requires_verification_receipt({**legacy, field: None}) is True
    # A relabelled run that states no outcome still owes nothing.
    assert requires_verification_receipt(
        {"verifier_schema_version": "0.4", "execution": "not_run", field: None}
    ) is False


# --- the legacy shapes (#1069) ------------------------------------------------


_SHAPE_KEYWORDS = ("type", "properties", "additionalProperties", "items", "anyOf", "oneOf", "$ref")


def _shape_of(node: object) -> object:
    """A published schema node reduced to the keywords that decide a shape."""

    if isinstance(node, bool):
        return node
    assert isinstance(node, dict)
    shape: dict = {}
    for keyword in _SHAPE_KEYWORDS:
        if keyword not in node:
            continue
        value = node[keyword]
        if keyword == "properties":
            shape[keyword] = {name: _shape_of(child) for name, child in value.items()}
        elif keyword in ("anyOf", "oneOf"):
            assert "anyOf" not in shape
            shape["anyOf"] = [_shape_of(branch) for branch in value]
        elif keyword == "$ref":
            assert value.startswith("#/$defs/")
            shape[keyword] = value.removeprefix("#/$defs/")
        elif keyword in ("additionalProperties", "items"):
            shape[keyword] = _shape_of(value)
        else:
            shape[keyword] = value
    # The check reads a reference, or a union, on its own.
    for alone in ("$ref", "anyOf"):
        assert alone not in shape or len(shape) == 1, shape
    return shape


@pytest.mark.parametrize("version", LEGACY_VERSIONS)
def test_the_frozen_legacy_shapes_are_the_published_schemas(version: str) -> None:
    name = f"verifier-schema.v{version}.json"
    raw = (REPO_ROOT / "docs" / name).read_bytes()
    pins = _json(REPO_ROOT / "scripts" / "published_schema_pins.json")["sha256"]
    assert pins[name] == hashlib.sha256(raw).hexdigest()
    schema = json.loads(raw)
    assert schema["properties"]["verifier_schema_version"]["const"] == version
    frozen = LEGACY_VERIFIER_SHAPES[version]

    # The allow-lists are the published property sets, object by object.
    assert schema["additionalProperties"] is False
    assert set(frozen["root"]["properties"]) == set(schema["properties"])
    assert frozen["root"]["additionalProperties"] is False
    assert set(frozen["defs"]) == set(schema["$defs"])
    for definition, published in schema["$defs"].items():
        assert set(frozen["defs"][definition].get("properties", {})) == set(
            published.get("properties", {})
        )
        assert frozen["defs"][definition].get("additionalProperties") == published.get(
            "additionalProperties"
        )
    assert frozen == {
        "root": _shape_of(schema),
        "defs": {definition: _shape_of(node) for definition, node in schema["$defs"].items()},
    }


def test_the_legacy_shapes_are_the_versions_before_receipts() -> None:
    assert set(LEGACY_VERIFIER_SHAPES) == VERIFIER_SCHEMA_VERSIONS_BEFORE_RECEIPTS
    for shape in LEGACY_VERIFIER_SHAPES.values():
        assert not set(RECEIPT_ERA_FIELDS) & set(shape["root"]["properties"])


@pytest.mark.parametrize("legacy", LEGACY_VERSIONS)
def test_legacy_output_has_its_versions_shape(legacy: str) -> None:
    verifier = _legacy(legacy)

    assert has_legacy_verifier_shape(verifier, legacy) is True
    assert requires_verification_receipt(verifier) is False
    # The same payload under a receipt-era label owes one: it states a pass.
    assert requires_verification_receipt({**verifier, "verifier_schema_version": "0.5"}) is True


_SHAPE_EDITS = {
    "top-level key the schema does not name": lambda v: v.update(diff_status=None),
    "nested key the schema does not name": lambda v: v["capability_review"].update(
        policy_weakening_proven=False
    ),
    "key a closed list item does not name": lambda v: v["capability_review"].update(
        top_changes=[{"id": "cap", "extra": None}]
    ),
    "top-level value of another type": lambda v: v.update(changed_files="shipgate.yaml"),
    "nested value of another type": lambda v: v["capability_review"].update(added="1"),
    "object where only a string or null is allowed": lambda v: v.update(headline={}),
    "boolean where an integer is allowed": lambda v: v.update(head_exit_code=True),
}


@pytest.mark.parametrize("edit", sorted(_SHAPE_EDITS))
@pytest.mark.parametrize("legacy", LEGACY_VERSIONS)
def test_the_predicate_owes_a_receipt_off_the_labelled_shape(legacy: str, edit: str) -> None:
    verifier = _legacy(legacy)
    _SHAPE_EDITS[edit](verifier)

    assert has_legacy_verifier_shape(verifier, legacy) is False
    assert requires_verification_receipt(verifier) is True


@pytest.mark.parametrize(
    ("written", "label"), [("0.1", "0.3"), ("0.2", "0.4"), ("0.3", "0.1"), ("0.4", "0.2")]
)
def test_one_legacy_versions_output_is_not_anothers(written: str, label: str) -> None:
    """``0.3`` replaced ``agent_controller`` with ``control`` (#270), so the label is checked."""

    verifier = {**_legacy(written), "verifier_schema_version": label}

    assert requires_verification_receipt(verifier) is True


_JSON_VALUES = [
    None, 0, 1.0, 1.5, "x", True, [], [None, {}], {"x": [1, {"y": None}]}, {"state": []},
]


@pytest.mark.parametrize("value", _JSON_VALUES)
def test_the_shape_check_reads_any_json_value(value: object) -> None:
    for legacy in LEGACY_VERSIONS:
        verifier = _legacy(legacy)
        for key in ("capability_review", "fix_task", "release_decision", "trigger", "artifacts"):
            assert isinstance(has_legacy_verifier_shape({**verifier, key: value}, legacy), bool)
        assert has_legacy_verifier_shape(value, legacy) is False
    for version in (None, "0.5", ["0.4"], 0.4):
        assert has_legacy_verifier_shape(_legacy("0.4"), version) is False


def _as_json_schema(node: object) -> object:
    """A frozen shape node written as JSON Schema again, for ``jsonschema`` to read."""

    if isinstance(node, bool):
        return node
    assert isinstance(node, dict)
    schema: dict = {}
    for keyword, value in node.items():
        if keyword == "$ref":
            schema[keyword] = f"#/$defs/{value}"
        elif keyword == "properties":
            schema[keyword] = {name: _as_json_schema(child) for name, child in value.items()}
        elif keyword == "anyOf":
            schema[keyword] = [_as_json_schema(branch) for branch in value]
        elif keyword in ("additionalProperties", "items"):
            schema[keyword] = _as_json_schema(value)
        else:
            schema[keyword] = value
    return schema


def _shape_corpus() -> list[dict]:
    """Legacy output, the edits above, and every JSON value at each key and nested key."""

    corpus = []
    for written in LEGACY_VERSIONS:
        verifier = _legacy(written)
        corpus.append(verifier)
        for edit in _SHAPE_EDITS.values():
            edited = copy.deepcopy(verifier)
            edit(edited)
            corpus.append(edited)
        for key, value in verifier.items():
            corpus.extend({**verifier, key: other} for other in _JSON_VALUES)
            if isinstance(value, dict):
                for inner in value:
                    corpus.extend(
                        {**verifier, key: {**value, inner: other}} for other in _JSON_VALUES
                    )
    return corpus


@pytest.mark.parametrize("label", LEGACY_VERSIONS)
def test_the_shape_check_agrees_with_jsonschema_on_the_frozen_shapes(label: str) -> None:
    shape = LEGACY_VERIFIER_SHAPES[label]
    schema = {
        **_as_json_schema(shape["root"]),
        "$defs": {name: _as_json_schema(node) for name, node in shape["defs"].items()},
    }
    validator = jsonschema.Draft202012Validator(schema)
    readings = Counter()

    for payload in _shape_corpus():
        reading = has_legacy_verifier_shape(payload, label)
        assert reading is validator.is_valid(payload), payload
        readings[reading] += 1

    assert readings[True] and readings[False]


def test_the_shape_check_reads_a_deeply_nested_value() -> None:
    deep: dict = {}
    node = deep
    for _ in range(5000):
        node["x"] = {}
        node = node["x"]
    verifier = {**_legacy("0.4"), "trigger": deep}

    assert has_legacy_verifier_shape(verifier, "0.4") is True


@pytest.mark.parametrize(
    ("version", "report", "expected"),
    [
        (CURRENT_VERIFIER, None, False),
        (CURRENT_VERIFIER, {}, True),
        (CURRENT_VERIFIER, {"release_decision": {"decision": "passed"}}, True),
        ("0.22", {}, True),
        ("0.4", {"release_decision": {"decision": "passed"}}, False),
    ],
)
def test_a_report_beside_a_receipt_era_verifier_owes_a_receipt(
    version: str, report: dict | None, expected: bool
) -> None:
    if version in VERIFIER_SCHEMA_VERSIONS_BEFORE_RECEIPTS:
        # Output that version's build wrote.
        verifier = _legacy(version)
    else:
        verifier = {"verifier_schema_version": version, "execution": "not_run"}
    assert requires_verification_receipt(verifier, report_payload=report) is expected


_CONSUMERS = (
    "src/agents_shipgate/cli/attest.py",
    "src/agents_shipgate/cli/org.py",
    "scripts/github_action_outputs.py",
)


@pytest.mark.parametrize("path", _CONSUMERS)
def test_no_consumer_lists_receipt_era_versions(path: str) -> None:
    """Naming current versions is the defect; only legacy ones may be named."""

    source = (REPO_ROOT / path).read_text(encoding="utf-8")
    assert "shipgate.verify_run/v" not in source
    receipt_era = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Set | ast.Tuple | ast.List):
            for element in node.elts:
                if (
                    isinstance(element, ast.Constant)
                    and isinstance(element.value, str)
                    and re.fullmatch(r"0\.\d+", element.value)
                    and element.value not in VERIFIER_SCHEMA_VERSIONS_BEFORE_RECEIPTS
                ):
                    receipt_era.append(element.value)
    assert not receipt_era, f"{path} names receipt-era versions {receipt_era}"
    assert "requires_verification_receipt" in source or "load_verified_receipt" in source


# --- an Action pinned to an engine older than the predicate -----------------


def test_action_outputs_on_an_engine_without_the_predicate(
    run: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """``shipgate_version`` may install an engine that predates the predicate.

    The step must still import, still validate a receipt that is present, and
    publish nothing unchecked when one is absent.
    """

    import agents_shipgate.schemas.verification_identity as identity
    import scripts.github_action_outputs as action_outputs

    _repo_path, out = run
    monkeypatch.delattr(identity, "requires_verification_receipt")
    try:
        older = importlib.reload(action_outputs)
        assert older.requires_verification_receipt(_json(out / "verifier.json")) is False

        assert older.extract_outputs(out)["receipt_id"] == _json(out / RECEIPT)["receipt_id"]
        _tamper(out, "receipt_id")
        with pytest.raises(ValueError, match="receipt_id must hash"):
            older.extract_outputs(out)
        (out / RECEIPT).unlink()
        outputs = older.extract_outputs(out)
        assert outputs["receipt_id"] == ""
        assert outputs["verification_receipt_json"] == ""
    finally:
        monkeypatch.undo()
        importlib.reload(action_outputs)
    assert action_outputs.requires_verification_receipt is requires_verification_receipt
