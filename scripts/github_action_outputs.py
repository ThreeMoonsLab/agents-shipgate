from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agents_shipgate.ci.exit_policy import GATE_FAILURE_EXIT_CODE
from agents_shipgate.core.errors import ConfigError
from agents_shipgate.core.verification_identity import validate_receipt_artifacts
from agents_shipgate.schemas.agent_control import validate_agent_control
from agents_shipgate.schemas.verification_identity import VerificationPlan, VerificationReceipt

try:
    from agents_shipgate.schemas.verification_identity import requires_verification_receipt
except ImportError:  # An engine released before the shared predicate (#1022).

    def requires_verification_receipt(
        verifier_payload: dict[str, Any],
        *,
        report_payload: dict[str, Any] | None = None,
    ) -> bool:
        """Owe nothing the installed engine cannot name.

        A ``shipgate_version`` older than this Action has no predicate to say
        whether its verifier owes a receipt, and restating one here would be
        the version list #1022 removed. A receipt that is present is still
        validated before any identity is published.
        """

        return False

TRUST_ROOT_CHECK_ID = "SHIP-VERIFY-TRUST-ROOT-TOUCHED"
POLICY_WEAKENING_CHECK_ID = "SHIP-VERIFY-POLICY-WEAKENED"
POLICY_BASE_ABSENT_CHECK_ID = "SHIP-VERIFY-POLICY-BASE-ABSENT"
# Both reason codes report on the release-policy surface; only a git-proven
# first adoption clears the weakened flag. Mirrors
# ``agents_shipgate.core.policy_reason_codes``, restated here because this
# script reads emitted JSON and must stay importable on its own.
POLICY_REASON_CODES = frozenset(
    {POLICY_WEAKENING_CHECK_ID, POLICY_BASE_ABSENT_CHECK_ID}
)
ADOPTION_EVIDENCE_KIND = "manifest_introduced"
MERGE_VERDICTS = {
    "blocked",
    "human_review_required",
    "insufficient_evidence",
    "unknown",
    "mergeable",
}


#: Evaluation states in which the trigger published no verdict at all. A
#: workflow must not read either as a skip.
_WITHHELD_STATUSES = frozenset({"unclassified", "not_evaluated"})

#: The exit codes of a `scan` or `verify` that ran to completion: `0`, and the
#: gate failure on a decision the run reached (STABILITY.md § Exit codes). Every
#: other code, and none, is a run that did not publish a verification result,
#: so no result in the directory is this run's (#1165).
COMPLETED_RUN_EXIT_CODES = frozenset({"0", str(GATE_FAILURE_EXIT_CODE)})

#: What the outputs step tells the Action's later steps, as its `evidence`
#: output: `validated` for a run that completed and whose directory validated,
#: `no_result` for a run that did not complete and states no outcome. A
#: directory the step refuses publishes no outputs at all.
EVIDENCE_VALIDATED = "validated"
EVIDENCE_NO_RESULT = "no_result"

#: The reason a run that did not complete publishes in place of a control.
NO_RESULT_REASON = (
    "This run has no validated verification result, so nothing in the output "
    "directory is published as its result. The run step's log names the error."
)


def no_result_outputs() -> dict[str, object]:
    """Every output, fixed, for a run that did not complete (#1165).

    Built without reading the output directory: no verdict, no merge authority,
    a control that stops, no identities and no artifact paths. The state is
    `human_review_required`, the one agent-control state whose `must_stop` is
    true and which authorizes nothing.
    """

    return {
        "status": "",
        "critical_count": 0,
        "high_count": 0,
        "medium_count": 0,
        "baseline_new_count": 0,
        "baseline_matched_count": 0,
        "baseline_resolved_count": 0,
        "adk_agent_count": 0,
        "adk_dynamic_toolset_count": 0,
        "report_json": "",
        "report_markdown": "",
        "report_sarif": "",
        "verifier_json": "",
        "verify_run_json": "",
        "agent_handoff_json": "",
        "verification_receipt_json": "",
        "run_id": "",
        "request_id": "",
        "receipt_id": "",
        "decision_id": "",
        "artifact_set_id": "",
        "pr_comment_markdown": "",
        "check_annotations_json": "",
        "capability_lock_json": "",
        "base_capability_lock_json": "",
        "capability_lock_diff_json": "",
        "attestation_json": "",
        "org_evidence_bundle_json": "",
        "host_grants_json": "",
        "org_status_json": "",
        "decision": "",
        "blocker_count": 0,
        "review_item_count": 0,
        "ci_would_fail": "false",
        "diff_enabled": "false",
        "action_diff_enabled": "false",
        "actions_added": 0,
        "actions_modified": 0,
        "actions_removed": 0,
        "should_run": "",
        "trigger_action": "",
        "trigger_evaluation_status": "",
        "trigger_rule_ids": "",
        "verifier_verdict": "",
        "merge_verdict": "unknown",
        "can_merge_without_human": "false",
        "agent_control_state": "human_review_required",
        "agent_control_reason": NO_RESULT_REASON,
        "agent_controller_must_stop": "true",
        "agent_controller_stop_reason": NO_RESULT_REASON,
        "agent_controller_completion_allowed": "false",
        "trust_root_touched": "false",
        "policy_weakened": "false",
        "capability_changes_added": 0,
        "capability_changes_modified": 0,
        "capability_changes_removed": 0,
    }


@dataclass(frozen=True)
class ActionInvocation:
    """What the Action's "Run Agents Shipgate" step did in this job.

    ``exit_code`` is the code it recorded for the CLI (``steps.scan.outputs.exit_code``),
    ``head`` the ``--head`` it passed (``head_ref``, else the workflow's
    ``github.sha``), ``workspace`` the ``--workspace`` it passed, and
    ``verify_mode`` the input that chose ``verify`` or ``scan``. A receipt is
    admitted as this invocation's evidence only when the CLI completed, ran
    ``verify``, and the receipt's verification subject is the repository and
    head this invocation evaluated.
    """

    exit_code: str
    head: str
    workspace: Path = Path(".")
    verify_mode: str = "verify"

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> ActionInvocation:
        env = os.environ if environ is None else environ
        # The run step's own selection, byte for byte: `head_ref` when it is
        # not empty, else `github.sha`.
        head = env.get("INPUT_HEAD_REF") or env.get("EVALUATED_HEAD_SHA") or ""
        return cls(
            exit_code=(env.get("SHIPGATE_EXIT_CODE") or "").strip(),
            head=head,
            verify_mode=env.get("VERIFY_MODE", "verify"),
        )

    @property
    def completed(self) -> bool:
        return self.exit_code in COMPLETED_RUN_EXIT_CODES

    @property
    def scan(self) -> bool:
        """Whether the run step ran `scan`: only for exactly ``scan``, as it does."""

        return self.verify_mode == "scan"

    @property
    def ending(self) -> str:
        """How the CLI ended, for a message: ``exited 2``."""

        return f"exited {self.exit_code}" if self.exit_code else "recorded no exit code"


@dataclass(frozen=True)
class ValidatedEvidence:
    """One output directory, read and validated once.

    ``verifier`` is ``{}`` when the run wrote no ``verifier.json`` (the scan
    route). ``report`` is the ``report.json`` this run wrote, or ``None``.
    ``receipt`` is the terminal receipt, validated over every artifact it binds,
    or ``None`` when none was present and none was owed. ``control`` and
    ``can_merge_without_human`` are the validated control projection.
    """

    verifier: dict[str, Any]
    report: dict[str, Any] | None
    verify_run: dict[str, Any]
    receipt: VerificationReceipt | None
    control: dict[str, Any]
    can_merge_without_human: bool


def clean(value: object) -> str:
    # `value or ""` would emit 0 as "", which breaks workflow checks
    # like `if: outputs.blocker_count == '0'`. Treat None as empty;
    # stringify everything else, including 0 and False.
    text = "" if value is None else str(value)
    return text.replace("\r", "").replace("\n", "")


def bool_clean(value: object) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    return clean(value)


def trigger_action(trigger: dict[str, Any]) -> str:
    """Project the trigger's *winning* verdict for workflow consumption.

    Two ways this used to disagree with the runtime it projects:

    - it read the raw ``stop_conditions_fired`` bit first, so the stop+run
      case — a matched capability rule overriding a whole-workspace negative,
      which is exactly the ``.snap`` shape the catalog gained content
      recognition for — was published as ``skip_shipgate`` while the runtime
      said run. The Action reinstated the skip the runtime had just refused
      (PR #404 review 2).
    - both withheld states collapsed into ``none``, indistinguishable from a
      trigger that ran and matched nothing. ``evaluation_status`` is exported
      alongside so a workflow can tell them apart, and this now returns
      ``withheld`` rather than a value that reads as a decision.

    ``stop_conditions_terminal`` is absent from payloads written before that
    field existed; there, a fired stop *was* terminal, which is the fallback.
    """

    if trigger and trigger.get("evaluation_status") in _WITHHELD_STATUSES:
        return "withheld"
    stop_decided = trigger.get(
        "stop_conditions_terminal", trigger.get("stop_conditions_fired")
    )
    if trigger.get("force_run"):
        return "force_run"
    if trigger.get("should_run") or trigger.get("run_shipgate"):
        return "run_shipgate"
    if stop_decided:
        return "skip_shipgate"
    if trigger.get("dry_run_recommended"):
        return "dry_run"
    if trigger.get("skip_reason") in {"skip_rule", "stop_conditions"}:
        return "skip_shipgate"
    if trigger:
        return "none"
    return ""


def merge_verdict_policy_exit_code(
    merge_verdict: str,
    fail_on_merge_verdicts: str,
) -> int:
    """Exit 20 when the merge verdict matches the opt-in policy."""
    if not fail_on_merge_verdicts.strip():
        return 0
    normalized = _normalize_merge_verdict_token(merge_verdict)
    if not normalized:
        return 21
    for raw in fail_on_merge_verdicts.split(","):
        token = _normalize_merge_verdict_token(raw)
        if token not in MERGE_VERDICTS:
            raise ValueError(
                f"Unsupported fail_on_merge_verdicts value {raw!r}; "
                f"expected one of {', '.join(sorted(MERGE_VERDICTS))}."
            )
        if token == normalized:
            return 20
    return 0


def validate_evidence(
    output_dir: Path, *, invocation: ActionInvocation | None = None
) -> ValidatedEvidence:
    """Read and validate the output directory, or raise.

    This is the one validation both the outputs step and the Check Run payload
    step run (#1165): the terminal receipt over every artifact it binds, this
    run's ``report.json``, ``verifier.json`` and ``verify-run.json`` against the
    receipt's request and decision (#1022), and the control projection. Given
    the ``invocation`` that ran the CLI, the directory must also be that
    invocation's: see :func:`_require_this_invocation`.
    """

    verifier_json = output_dir / "verifier.json"
    verify_run_json = output_dir / "verify-run.json"
    verifier_payload = _load_json(verifier_json)
    run_report = _run_report(output_dir, verifier_payload)
    verify_run = _load_json(verify_run_json)
    receipt = (
        _validated_receipt(
            output_dir,
            verifier_payload=verifier_payload,
            # The step publishes this run's report.json decision, counts and
            # fail policy, so a report the verifier names owes the receipt
            # too, whatever verifier.json itself states.
            report_payload=run_report,
            receipt_path=output_dir / "verification-receipt.json",
            documents=(
                ("report", run_report),
                ("verifier", verifier_payload),
                ("verify-run", verify_run if verify_run_json.is_file() else None),
            ),
        )
        if verifier_json.is_file()
        else None
    )
    if invocation is not None:
        _require_this_invocation(
            output_dir,
            verifier=verifier_payload,
            report=run_report,
            receipt=receipt,
            invocation=invocation,
        )
    release_decision = (run_report or {}).get("release_decision") or {}
    control, can_merge_without_human = _control_projection(verifier_payload, release_decision)
    return ValidatedEvidence(
        verifier=verifier_payload,
        report=run_report,
        verify_run=verify_run,
        receipt=receipt,
        control=control,
        can_merge_without_human=can_merge_without_human,
    )


def extract_outputs(
    output_dir: Path, *, invocation: ActionInvocation | None = None
) -> dict[str, object]:
    report_json = output_dir / "report.json"
    report_markdown = output_dir / "report.md"
    report_sarif = output_dir / "report.sarif"
    verifier_json = output_dir / "verifier.json"
    verify_run_json = output_dir / "verify-run.json"
    agent_handoff_json = output_dir / "agent-handoff.json"
    verification_receipt_json = output_dir / "verification-receipt.json"
    pr_comment_markdown = output_dir / "pr-comment.md"
    check_annotations_json = output_dir / "check-annotations.json"
    capability_lock_json = output_dir / "capabilities.lock.json"
    base_capability_lock_json = output_dir / "base.capabilities.lock.json"
    capability_lock_diff_json = output_dir / "capability-lock-diff.json"
    attestation_json = output_dir / "attestation.json"
    org_evidence_bundle_json = output_dir / "org-evidence-bundle.json"
    host_grants_json = output_dir / "host-grants.json"
    org_status_json = output_dir / "org-status.json"

    evidence = validate_evidence(output_dir, invocation=invocation)
    if invocation is not None and not invocation.completed:
        # Validated only so that a directory stating an outcome fails the step;
        # nothing in it is this run's, so nothing is projected from it.
        return no_result_outputs()
    verifier_payload = evidence.verifier
    payload = evidence.report or {}
    verify_run = evidence.verify_run
    receipt = evidence.receipt
    summary = payload.get("summary") or {}
    baseline = payload.get("baseline") or {}
    adk_surface = (payload.get("frameworks") or {}).get("google_adk") or {}
    release_decision = payload.get("release_decision") or {}
    fail_policy = release_decision.get("fail_policy") or {}
    tool_surface_diff = payload.get("tool_surface_diff") or {}
    diff_summary = tool_surface_diff.get("summary") or {}
    action_surface_diff = payload.get("action_surface_diff") or {}
    action_diff_summary = action_surface_diff.get("summary") or {}
    trigger = verifier_payload.get("trigger") or {}
    matched_rules = trigger.get("matched_rules") or []
    verifier_summary = payload.get("verifier_summary") or {}

    capability_added, capability_modified, capability_removed = _capability_counts(
        payload,
        verifier_payload,
        action_diff_summary,
        diff_summary,
    )
    trust_root_touched, policy_weakened = _verifier_flags(
        payload,
        verifier_payload,
    )
    verifier_verdict = _verifier_verdict(release_decision, verifier_summary, verifier_payload)
    merge_verdict = verifier_payload.get("merge_verdict") or _merge_verdict(verifier_verdict)
    control, can_merge_without_human = evidence.control, evidence.can_merge_without_human

    return {
        "status": summary.get("status", ""),
        "critical_count": summary.get("critical_count", 0),
        "high_count": summary.get("high_count", 0),
        "medium_count": summary.get("medium_count", 0),
        "baseline_new_count": baseline.get("new_count", 0),
        "baseline_matched_count": baseline.get("matched_count", 0),
        "baseline_resolved_count": baseline.get("resolved_count", 0),
        "adk_agent_count": adk_surface.get("agent_count", 0),
        "adk_dynamic_toolset_count": adk_surface.get("dynamic_toolset_count", 0),
        "report_json": report_json,
        "report_markdown": report_markdown,
        "report_sarif": report_sarif,
        "verifier_json": verifier_json,
        "verify_run_json": verify_run_json,
        "agent_handoff_json": agent_handoff_json,
        # Published only once the receipt validated (action.yml): a path to an
        # unchecked or absent receipt would read as a validated one.
        "verification_receipt_json": verification_receipt_json if receipt is not None else "",
        "run_id": verify_run.get("run_id", ""),
        "request_id": receipt.request_id if receipt is not None else "",
        "receipt_id": receipt.receipt_id if receipt is not None else "",
        "decision_id": receipt.decision_id if receipt is not None else "",
        "artifact_set_id": receipt.artifact_set_id if receipt is not None else "",
        "pr_comment_markdown": pr_comment_markdown,
        "check_annotations_json": check_annotations_json,
        "capability_lock_json": capability_lock_json,
        "base_capability_lock_json": base_capability_lock_json,
        "capability_lock_diff_json": capability_lock_diff_json,
        "attestation_json": attestation_json,
        "org_evidence_bundle_json": org_evidence_bundle_json,
        "host_grants_json": host_grants_json,
        "org_status_json": org_status_json,
        "decision": release_decision.get("decision", ""),
        "blocker_count": len(release_decision.get("blockers") or []),
        "review_item_count": len(release_decision.get("review_items") or []),
        # v0.8+ output. Pinned older package versions emit no release_decision,
        # so this stays false until the workflow installs v0.8+.
        "ci_would_fail": str(bool(fail_policy.get("would_fail_ci"))).lower(),
        "diff_enabled": str(bool(tool_surface_diff.get("enabled"))).lower(),
        "action_diff_enabled": str(bool(action_surface_diff.get("enabled"))).lower(),
        "actions_added": action_diff_summary.get("actions_added", 0),
        "actions_modified": action_diff_summary.get("actions_modified", 0),
        "actions_removed": action_diff_summary.get("actions_removed", 0),
        "should_run": bool_clean(trigger.get("should_run", trigger.get("run_shipgate", ""))),
        "trigger_action": trigger_action(trigger),
        # Exported so a workflow can recover *why* `should_run` is empty:
        # `unclassified` (read in full, classified nothing — run the scan) and
        # `not_evaluated` (the diff could not be read — repair the input) call
        # for different handling, and `trigger_action` alone cannot say which.
        "trigger_evaluation_status": clean(trigger.get("evaluation_status")),
        "trigger_rule_ids": ",".join(
            clean(rule.get("id"))
            for rule in matched_rules
            if isinstance(rule, dict) and rule.get("id")
        ),
        "verifier_verdict": verifier_verdict,
        "merge_verdict": merge_verdict,
        "can_merge_without_human": str(can_merge_without_human).lower(),
        "agent_control_state": control.get("state", ""),
        "agent_control_reason": control.get("reason", ""),
        "agent_controller_must_stop": str(bool(control.get("must_stop"))).lower(),
        "agent_controller_stop_reason": control.get("stop_reason", ""),
        "agent_controller_completion_allowed": str(bool(control.get("completion_allowed"))).lower(),
        "trust_root_touched": str(trust_root_touched).lower(),
        "policy_weakened": str(policy_weakened).lower(),
        "capability_changes_added": capability_added,
        "capability_changes_modified": capability_modified,
        "capability_changes_removed": capability_removed,
    }


def _validated_receipt(
    output_dir: Path,
    *,
    verifier_payload: dict[str, Any],
    report_payload: dict[str, Any] | None,
    receipt_path: Path,
    documents: tuple[tuple[str, dict[str, Any] | None], ...],
) -> VerificationReceipt | None:
    """Validate the terminal receipt before any identity output is published.

    A verify run owes one when the engine's shared predicate says it states an
    outcome, in ``verifier.json`` or in the ``report.json`` it names, and a
    receipt that is present is validated whether or not one was owed. Every
    artifact the receipt binds is hash-checked, and each of this run's
    ``report.json``, ``verifier.json`` and ``verify-run.json`` must name the
    receipt's request and decision. Anything else fails the step rather than
    publishing empty or unchecked identities.
    """

    if not receipt_path.is_file():
        if requires_verification_receipt(verifier_payload, report_payload=report_payload):
            raise ValueError(
                "verifier.json or report.json states a verification outcome but "
                f"{receipt_path.name} is missing; rerun verify so both come from one run"
            )
        return None
    receipt = VerificationReceipt.model_validate(_load_json(receipt_path))
    validate_receipt_artifacts(receipt, root=output_dir)
    for name, document in documents:
        if document is None:
            # Not this run's (absent, or a report the verifier does not
            # name). The receipt hash-binds every artifact it names, so it
            # did not bind this one.
            continue
        for key in ("request_id", "decision_id"):
            if document.get(key) != getattr(receipt, key):
                raise ValueError(
                    f"{name} {key} does not match the terminal verification receipt"
                )
    return receipt


def _states_an_outcome(verifier_payload: dict[str, Any]) -> bool:
    """Whether ``verifier.json`` states any outcome, whatever version it names."""

    return bool(
        verifier_payload.get("merge_verdict") not in (None, "", "unknown")
        or verifier_payload.get("can_merge_without_human")
        or verifier_payload.get("decision") is not None
        or verifier_payload.get("release_decision")
    )


def _require_this_invocation(
    output_dir: Path,
    *,
    verifier: dict[str, Any],
    report: dict[str, Any] | None,
    receipt: VerificationReceipt | None,
    invocation: ActionInvocation,
) -> None:
    """Refuse a result in ``output_dir`` that this invocation did not publish (#1165).

    Validation shows that an artifact set is internally consistent, not whose
    it is. A CLI that did not complete published no result, so after one the
    directory may state none: no receipt, no report, and a ``verifier.json``
    with no outcome, whatever version it names. A ``scan`` writes no
    ``verifier.json``, so after one any there is an earlier run's: a scan of
    several manifests writes each report beneath the directory and leaves its
    top level as it found it. After a ``verify`` that completed, a receipt
    counts only for the subject the run step asked for: the plan the receipt
    binds must name this workspace's repository and the commit its ``--head``
    resolves to, read with the engine's own Git helpers.
    """

    if not invocation.completed:
        if receipt is None and report is None and not _states_an_outcome(verifier):
            return
        raise ValueError(
            f"agents-shipgate {invocation.ending} before it published a verification result, so the "
            f"result in {output_dir} is not this run's; rerun once the run step's error "
            "is fixed"
        )
    if invocation.scan and (output_dir / "verifier.json").is_file():
        raise ValueError(
            "agents-shipgate scan writes no verifier.json, so the verification result in "
            f"{output_dir} is not this run's; give this use of the Action an output_dir "
            "of its own"
        )
    if receipt is None:
        return
    ref = receipt.artifact_manifest.artifacts.get("verification_plan_json")
    if ref is None:
        raise ValueError("the verification receipt binds no verification plan")
    plan_path = Path(ref.path) if Path(ref.path).is_absolute() else output_dir / ref.path
    plan = VerificationPlan.model_validate(_load_json(plan_path))
    if plan.subject.subject_id != receipt.subject_id:
        raise ValueError("the verification plan subject does not match the receipt")
    subject = plan.subject.git
    # Imported here: only a run that left a receipt needs Git, and these are
    # the helpers `verify` resolved the same workspace and head with.
    from agents_shipgate.cli.verify.git import (
        commit_sha,
        ensure_git_workspace,
        repository_identity,
    )

    try:
        root = ensure_git_workspace(invocation.workspace.resolve())
        repository = repository_identity(root)
        head = commit_sha(root, invocation.head or "HEAD")
    except Exception as exc:  # noqa: BLE001 - an unreadable workspace binds nothing.
        raise ValueError(
            f"the evaluated workspace could not be read to bind the verification receipt: {exc}"
        ) from exc
    if subject.repository_id != repository:
        raise ValueError(
            f"the verification receipt names repository {subject.repository_id!r}, "
            f"not the evaluated {repository!r}"
        )
    if head is None or subject.head_commit_sha != head:
        raise ValueError(
            f"the verification receipt names head commit {subject.head_commit_sha!r}, "
            f"not the evaluated {head!r}"
        )


def _run_report(output_dir: Path, verifier_payload: dict[str, Any]) -> dict[str, Any] | None:
    """The ``report.json`` this run wrote, or ``None`` when it wrote none.

    With no ``verifier.json`` the step is reading the scan route, whose report
    is its own. Beside a verifier, ``report.json`` is this run's only when
    ``verifier.json`` names it, as ``head_report_json`` or
    ``artifacts.report_json``, which ``verify`` does for every run whose head
    scan ran. A manifest-backed preview can leave an earlier report in place.
    The step only publishes from the report the verifier names and requires
    a receipt for that report (#1022).
    """

    report_json = output_dir / "report.json"
    if not report_json.is_file():
        return None
    if (output_dir / "verifier.json").is_file():
        artifacts = verifier_payload.get("artifacts")
        named = (
            verifier_payload.get("head_report_json"),
            artifacts.get("report_json") if isinstance(artifacts, dict) else None,
        )
        if not any(
            isinstance(value, str) and value and Path(value).name == report_json.name
            for value in named
        ):
            return None
    return _load_json(report_json)


def _control_projection(
    verifier_payload: dict[str, Any],
    report_release_decision: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Validate current control once and derive every compatibility mirror.

    Legacy verifier artifacts have no ``control`` and retain their old
    top-level fallback.  A current artifact with a malformed or contradictory
    control fails closed instead of publishing mutually inconsistent GitHub
    outputs.
    """

    raw = verifier_payload.get("control")
    if raw is None:
        legacy = verifier_payload.get("agent_controller") or {}
        return (
            legacy if isinstance(legacy, dict) else {},
            bool(verifier_payload.get("can_merge_without_human")),
        )

    control_model = validate_agent_control(raw)
    control = control_model.model_dump(mode="json")
    execution = verifier_payload.get("execution") or verifier_payload.get("head_status")
    applicability = verifier_payload.get("applicability")
    embedded_release = verifier_payload.get("release_decision") or {}
    decision = (
        verifier_payload.get("decision")
        or (embedded_release.get("decision") if isinstance(embedded_release, dict) else None)
        or report_release_decision.get("decision")
    )
    expected = bool(
        control_model.state == "complete"
        and (
            (execution == "succeeded" and decision == "passed")
            or (
                execution == "skipped"
                and decision is None
                and applicability in {None, "not_applicable"}
            )
        )
    )
    declared = verifier_payload.get("can_merge_without_human")
    if declared is not None and bool(declared) != expected:
        raise ValueError(
            "verifier can_merge_without_human contradicts the canonical control projection"
        )
    if control_model.completion_allowed != expected:
        raise ValueError(
            "verifier control completion authority contradicts execution/applicability"
        )
    return control, expected


def append_step_summary(output_dir: Path, values: dict[str, object]) -> None:
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not step_summary:
        return

    verifier_payload = _load_json(output_dir / "verifier.json")
    run_report = _run_report(output_dir, verifier_payload)
    payload = run_report or {}
    verify_run = _load_json(output_dir / "verify-run.json")
    release_decision = payload.get("release_decision") or {}
    summary = payload.get("summary") or {}
    fail_policy = release_decision.get("fail_policy") or {}
    action_surface_diff = payload.get("action_surface_diff") or {}
    action_diff_summary = action_surface_diff.get("summary") or {}
    tool_surface_diff = payload.get("tool_surface_diff") or {}
    diff_summary = tool_surface_diff.get("summary") or {}

    blocker_count = len(release_decision.get("blockers") or [])
    review_item_count = len(release_decision.get("review_items") or [])
    would_fail_ci = str(bool(fail_policy.get("would_fail_ci"))).lower()
    control = verifier_payload.get("control") or verifier_payload.get("agent_controller") or {}
    first_next_action = (
        control.get("next_action") or verifier_payload.get("first_next_action") or {}
    )
    with open(step_summary, "a", encoding="utf-8") as summary_file:
        summary_file.write("## Agents Shipgate\n\n")
        if verifier_payload:
            summary_file.write(
                f"- Merge verdict: `{clean(verifier_payload.get('merge_verdict'))}`\n"
            )
            if verify_run.get("run_id"):
                summary_file.write(f"- Run ID: `{clean(verify_run.get('run_id'))}`\n")
            summary_file.write(
                f"- Can merge without human: `{clean(values.get('can_merge_without_human'))}`\n"
            )
            if isinstance(control, dict) and control:
                summary_file.write(
                    "- Agent control: "
                    f"state=`{clean(values.get('agent_control_state'))}`, "
                    f"must_stop=`{clean(values.get('agent_controller_must_stop'))}`, "
                    f"completion_allowed="
                    f"`{clean(values.get('agent_controller_completion_allowed'))}`"
                )
                if values.get("agent_controller_stop_reason"):
                    summary_file.write(
                        f", stop_reason=`{clean(values.get('agent_controller_stop_reason'))}`"
                    )
                summary_file.write("\n")
            if isinstance(first_next_action, dict) and first_next_action:
                actor = clean(first_next_action.get("actor"))
                kind = clean(first_next_action.get("kind"))
                action = "/".join(part for part in (actor, kind) if part)
                if action:
                    summary_file.write(f"- First next action: `{action}`\n")
        if release_decision:
            summary_file.write(f"- Release gate: `{clean(release_decision.get('decision'))}`\n")
            agent_summary = payload.get("agent_summary") or {}
            if agent_summary.get("headline"):
                summary_file.write(f"- Summary: {clean(agent_summary.get('headline'))}\n")
            summary_file.write(f"- Blockers: {blocker_count}\n")
            summary_file.write(f"- Review items: {review_item_count}\n")
            evidence = release_decision.get("evidence_coverage") or {}
            ev_parts = []
            if evidence.get("low_confidence_tool_count"):
                ev_parts.append(
                    f"{clean(evidence.get('low_confidence_tool_count'))} low-confidence tool(s)"
                )
            if evidence.get("source_warning_count"):
                ev_parts.append(f"{clean(evidence.get('source_warning_count'))} source warning(s)")
            if evidence.get("human_review_recommended"):
                ev_parts.append("human review recommended")
            ev_suffix = f" ({'; '.join(ev_parts)})" if ev_parts else ""
            summary_file.write(
                f"- Evidence coverage: {clean(evidence.get('level', 'unknown'))}{ev_suffix}\n"
            )
            summary_file.write(
                "- Fail policy: "
                f"would_fail_ci=`{would_fail_ci}` "
                f"(exit {clean(fail_policy.get('exit_code'))})\n"
            )
        elif summary:
            summary_file.write(f"- Status: `{clean(summary.get('status'))}`\n")
            summary_file.write(
                f"- Critical: {clean(summary.get('critical_count', 0))} - "
                f"High: {clean(summary.get('high_count', 0))} - "
                f"Medium: {clean(summary.get('medium_count', 0))}\n"
            )
        else:
            summary_file.write("- Scan report: unavailable; no scan severity counts were computed.\n")
        if action_surface_diff.get("enabled"):
            summary_file.write(
                "- Action Surface Diff: "
                f"+{clean(action_diff_summary.get('actions_added', 0))} actions, "
                f"-{clean(action_diff_summary.get('actions_removed', 0))} actions, "
                f"{clean(action_diff_summary.get('actions_modified', 0))} modified, "
                f"{clean(action_diff_summary.get('blocking_findings', 0))} "
                "blocking finding(s)\n"
            )
        elif action_surface_diff.get("notes"):
            summary_file.write(
                f"- Action-surface diff: {clean(action_surface_diff.get('notes')[0])}\n"
            )
        if tool_surface_diff.get("enabled"):
            summary_file.write(
                "- What changed: "
                f"+{clean(diff_summary.get('tools_added', 0))} tools, "
                f"-{clean(diff_summary.get('tools_removed', 0))} tools, "
                f"{clean(diff_summary.get('tools_changed', 0))} changed, "
                f"{clean(diff_summary.get('new_high_risk_effects', 0))} "
                "new high-risk effect(s), "
                f"{clean(diff_summary.get('new_findings', 0))} new finding(s)\n"
            )
        elif tool_surface_diff.get("notes"):
            summary_file.write(f"- Tool-surface diff: {clean(tool_surface_diff.get('notes')[0])}\n")
        artifacts = (
            ("report_json", "Report JSON"),
            ("verifier_json", "Verifier JSON"),
            ("verify_run_json", "Verify-run JSON"),
            ("agent_handoff_json", "Agent handoff JSON"),
            ("pr_comment_markdown", "PR comment Markdown"),
            ("attestation_json", "Attestation JSON"),
            ("org_evidence_bundle_json", "Org evidence bundle JSON"),
            ("host_grants_json", "Host grants JSON"),
            ("org_status_json", "Org status JSON"),
        )
        for key, label in artifacts:
            if key == "report_json" and run_report is None:
                # Another run's report: linking it would present it as this one's.
                continue
            path = values.get(key)
            if path and Path(str(path)).is_file():
                summary_file.write(f"- {label}: `{clean(path)}`\n")


def write_github_outputs(values: dict[str, object]) -> None:
    output_path = os.environ["GITHUB_OUTPUT"]
    with open(output_path, "a", encoding="utf-8") as output:
        for key, value in values.items():
            output.write(f"{key}={clean(value)}\n")


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload if isinstance(payload, dict) else {}


def _normalize_merge_verdict_token(value: object) -> str:
    return str(value or "").strip().lower().replace(" ", "_").replace("-", "_")


def _capability_counts(
    payload: dict[str, Any],
    verifier_payload: dict[str, Any],
    action_diff_summary: dict[str, Any],
    diff_summary: dict[str, Any],
) -> tuple[int, int, int]:
    capability_change = payload.get("capability_change")
    if isinstance(capability_change, dict):
        return (
            len(capability_change.get("added") or []),
            len(capability_change.get("broadened") or [])
            + len(capability_change.get("narrowed") or []),
            len(capability_change.get("removed") or []),
        )

    capability_review = verifier_payload.get("capability_review")
    if isinstance(capability_review, dict) and capability_review:
        return (
            int(capability_review.get("added") or 0),
            int(capability_review.get("modified") or 0),
            int(capability_review.get("removed") or 0),
        )

    return (
        int(action_diff_summary.get("actions_added") or 0)
        + int(diff_summary.get("tools_added") or 0)
        + int(diff_summary.get("new_scopes") or 0)
        + int(diff_summary.get("controls_added") or 0),
        int(action_diff_summary.get("actions_modified") or 0)
        + int(diff_summary.get("tools_changed") or 0)
        + int(diff_summary.get("metadata_changes") or 0)
        + int(diff_summary.get("policy_drift_items") or 0),
        int(action_diff_summary.get("actions_removed") or 0)
        + int(diff_summary.get("tools_removed") or 0)
        + int(diff_summary.get("removed_scopes") or 0)
        + int(diff_summary.get("controls_removed") or 0),
    )


def _verifier_flags(
    payload: dict[str, Any],
    verifier_payload: dict[str, Any],
) -> tuple[bool, bool]:
    verifier_summary = payload.get("verifier_summary")
    if isinstance(verifier_summary, dict) and verifier_summary:
        return (
            bool(verifier_summary.get("protected_surface_touched")),
            bool(verifier_summary.get("policy_weakened")),
        )

    capability_review = verifier_payload.get("capability_review")
    if isinstance(capability_review, dict) and capability_review:
        return (
            bool(capability_review.get("trust_root_touched")),
            bool(capability_review.get("policy_weakened")),
        )

    active_findings = [
        finding
        for finding in (payload.get("findings") or [])
        if isinstance(finding, dict) and not finding.get("suppressed")
    ]
    return (
        bool(payload.get("protected_surface_changes"))
        or any(finding.get("check_id") == TRUST_ROOT_CHECK_ID for finding in active_findings),
        # Mirrors ``verifier_summary.policy_weakened``: the no-base fail-safe
        # keeps the flag raised because the direction is unprovable, except on
        # a proven first adoption, where there was no prior gate to weaken.
        # Both reason codes are read so a report written before the split
        # projects to the same answer it did then.
        any(
            finding.get("check_id") in POLICY_REASON_CODES
            and (finding.get("evidence") or {}).get("kind") != ADOPTION_EVIDENCE_KIND
            for finding in active_findings
        ),
    )


def _verifier_verdict(
    release_decision: dict[str, Any],
    verifier_summary: dict[str, Any],
    verifier_payload: dict[str, Any],
) -> str:
    verdict = release_decision.get("decision") or verifier_summary.get("verdict")
    if verdict:
        return str(verdict)
    head_status = verifier_payload.get("head_status")
    if head_status == "skipped":
        return "skipped"
    if head_status == "failed":
        return "failed"
    return ""


def _merge_verdict(verdict: object) -> str:
    if verdict == "passed":
        return "mergeable"
    if verdict == "review_required":
        return "human_review_required"
    if verdict in {"blocked", "insufficient_evidence"}:
        return str(verdict)
    if verdict in {"skipped", "mergeable"}:
        return "mergeable"
    if verdict:
        return "unknown"
    return ""


def check_evidence(output_dir: Path, invocation: ActionInvocation) -> str | None:
    """Why the Action must publish nothing from ``output_dir``, or ``None``.

    The steps that publish what the directory holds (annotations, the PR
    comment, the attestation and the org bundle) do so only for a run that
    completed and whose directory :func:`validate_evidence` admits, the
    outputs step's ``evidence=validated``.
    """

    try:
        validate_evidence(output_dir, invocation=invocation)
    except Exception as exc:  # noqa: BLE001 - whatever stops validation refuses the directory.
        return f"{type(exc).__name__}: {exc}"
    if not invocation.completed:
        return f"agents-shipgate {invocation.ending}, so this run has no verification result"
    return None


def _action_output_location(output_dir: Path, *, scan_only: bool) -> tuple[Path, Path | None, Path]:
    """Find the checkout and refuse output paths that could reach another location."""
    from agents_shipgate.cli.verify.git import ensure_git_workspace

    workspace = Path.cwd().resolve()
    lexical = output_dir.absolute()
    directory = lexical.resolve()
    try:
        root = ensure_git_workspace(workspace)
    except ConfigError:
        if not scan_only or any((parent / ".git").exists() for parent in (workspace, *workspace.parents)):
            raise
        root = None
    checkout = root or workspace
    if checkout.is_relative_to(directory):
        raise ConfigError("the directory is the workspace root or an ancestor of it")
    if directory.exists() and not directory.is_dir():
        raise ConfigError("the output path is not a directory")
    for path in (lexical, *lexical.parents):
        if (path.is_symlink() or path.is_junction()) and path.parent.resolve().is_relative_to(checkout):
            raise ConfigError("the output directory traverses a link in the checkout")
    return workspace, root, directory


def check_action_output_directory(
    output_dir: Path,
    env: Mapping[str, str],
    *,
    base_ref: str,
    head_ref: str,
    policy_packs: Sequence[str],
) -> None:
    """Apply the verifier's output protections before the Action touches its artifacts."""
    from agents_shipgate.cli import current_workspace
    from agents_shipgate.cli.verify import orchestrator

    scan_only = env.get("VERIFY_MODE") == "scan"
    workspace, root, directory = _action_output_location(output_dir, scan_only=scan_only)
    checkout = root or workspace
    inputs = [
        (label, Path(value))
        for variable, label in (
            ("CONFIG", "manifest"), ("BASELINE", "baseline"),
            ("DIFF_FROM", "comparison report"), ("REGISTRY_PATH", "registry"),
        )
        if (value := env.get(variable))
    ]
    inputs.extend(("policy pack", Path(path)) for path in policy_packs)
    input_root = workspace if scan_only else checkout
    orchestrator._reject_output_input_overlap(
        git_root=checkout,
        out_dir=directory,
        inputs=[(label, input_root / path) for label, path in inputs],
    )
    if root is None or not directory.is_relative_to(root):
        return
    relative = directory.relative_to(root)
    if ".git" in (part.casefold() for part in relative.parts):
        raise ConfigError("the directory is inside Git metadata")
    if not scan_only and (guard := getattr(orchestrator, "_reject_output_directory_content", None)):
        config_path = checkout / env.get("CONFIG", "shipgate.yaml")
        guard(
            git_root=root, workspace=workspace, out_dir=directory, explicit=True,
            base=base_ref or None, head=head_ref or "HEAD", archive_head=bool(head_ref),
            auto_base=not base_ref, manifest_free=not config_path.is_file(),
        )
    elif scan_only and (guard := getattr(current_workspace, "output_directory_refusal", None)):
        if reason := guard(root, directory):
            raise ConfigError(reason)
    else:
        _check_legacy_output_directory(
            root, relative, base_ref=base_ref, head_ref=head_ref, scan_only=scan_only,
        )


def _check_legacy_output_directory(
    root: Path, relative: Path, *, base_ref: str, head_ref: str, scan_only: bool,
) -> None:
    # Engine 1.0 predates the verifier's shared directory guard. Read the
    # index and any evaluated tree before the Action writes into the checkout.
    from agents_shipgate.cli.verify.git import (
        _run_git,
        commit_sha,
        detect_default_base,
        merge_base_sha,
    )
    from agents_shipgate.core.trust_roots import trust_root_class_for

    relative_text = relative.as_posix()
    if trust_root_class_for(f"{relative_text}/report.json"):
        raise ConfigError("the directory is inside a release trust root")
    git = ["--literal-pathspecs"]
    if _run_git(root, [*git, "ls-files", "--cached", "-z", "--", relative_text], text=False).stdout:
        raise ConfigError("the directory holds tracked repository files")
    commits = [commit_sha(root, "HEAD")]
    if head_ref:
        commits.append(commit_sha(root, head_ref))
    elif not scan_only and (base := base_ref or detect_default_base(root, "HEAD")):
        commits.append(merge_base_sha(root, base, "HEAD"))
    for commit in dict.fromkeys(filter(None, commits)):
        if _run_git(
            root, [*git, "ls-tree", "-r", "--name-only", "-z", commit, "--", relative_text],
            text=False,
        ).stdout:
            raise ConfigError("the directory holds tracked repository files")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    output_dir = Path(os.environ.get("OUTPUT_DIR") or "agents-shipgate-reports")
    invocation = ActionInvocation.from_env()
    if args[:1] == ["--check-output-directory"]:
        try:
            if not os.environ.get("OUTPUT_DIR"):
                raise ConfigError("output_dir must name a directory")
            base_ref, head_ref, *policy_packs = args[1:]
            check_action_output_directory(
                output_dir, os.environ, base_ref=base_ref, head_ref=head_ref,
                policy_packs=policy_packs,
            )
        except (ConfigError, OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
            print(f"Agents Shipgate refused output_dir: {str(exc)!r}", file=sys.stderr)
            return 2
        return 0
    if args == ["--check-evidence"]:
        reason = check_evidence(output_dir, invocation)
        if reason is not None:
            print(f"Agents Shipgate: no validated result to publish. {reason}", file=sys.stderr)
            return 1
        return 0
    if args:
        print(f"Unknown arguments: {' '.join(args)}", file=sys.stderr)
        return 2
    values = extract_outputs(output_dir, invocation=invocation)
    write_github_outputs(values)
    write_github_outputs(
        {"evidence": EVIDENCE_VALIDATED if invocation.completed else EVIDENCE_NO_RESULT}
    )
    if invocation.completed:
        append_step_summary(output_dir, values)
    else:
        append_no_result_summary(invocation)
    return 0


def append_no_result_summary(invocation: ActionInvocation) -> None:
    """The step summary of a run that did not complete: fixed, read from nothing."""

    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not step_summary:
        return
    with open(step_summary, "a", encoding="utf-8") as summary_file:
        summary_file.write("## Agents Shipgate\n\n")
        summary_file.write(f"- No validated verification result: agents-shipgate {invocation.ending}.\n")
        summary_file.write(f"- {NO_RESULT_REASON}\n")


if __name__ == "__main__":
    raise SystemExit(main())
