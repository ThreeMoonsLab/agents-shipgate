"""#1023: verify fails closed without a base or a manifest, and anchors gate paths.

Five ways `verify` reported a diff it never computed, or misrouted a removed
gate:

* With no detectable base (a default branch other than main/master, no
  ``origin/HEAD``), the run read no committed change, published a complete
  diff and granted merge. It now stops with exit 2, names ``base_unresolved``
  and offers ``--base`` and ``--no-base``. A repository with no remote uses its
  local ``main`` the way `check` does (#649). Since verifier 0.22 the stop is
  typed, ``base_status: base_unresolved`` (#1071).
* A change that deletes ``shipgate.yaml`` was routed to ``configure`` and then
  ``init --write``. When the base had the manifest it is now a human stop,
  typed since verifier 0.22 as ``diff_status.reason: manifest_removed``.
* ``SHIP-VERIFY-CI-GATE-REMOVED`` joined repository-relative paths onto the
  manifest's directory, so a nested manifest turned a comment in the root
  workflow into a removed gate.
* A depth-1 checkout could not archive ``--head`` (the commit pack walked into
  the missing parent) and agent mode said to edit ``shipgate.yaml``.
* `check` counted verify's own untracked reports as changed files.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote

import pytest
from typer.testing import CliRunner

from agents_shipgate.cli.main import app

runner = CliRunner()

#: Git that ignores the caller's configuration, hooks and exported ``GIT_*``.
_GIT_ENV = {
    **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}

MANIFEST = """\
version: "0.1"
project:
  name: test
agent:
  name: test-agent
  declared_purpose:
    - test
environment:
  target: local
tool_sources:
  - id: tools
    type: mcp
    path: tools.json
"""

WORKFLOW = """\
name: agents-shipgate
on: [pull_request]
jobs:
  shipgate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
"""

GATE = ".github/workflows/agents-shipgate.yml"
CHECK_ID = "SHIP-VERIFY-CI-GATE-REMOVED"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        [
            "git",
            "-c", "user.name=Test",
            "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false",
            "-c", f"core.hooksPath={os.devnull}",
            "-c", "protocol.file.allow=always",
            *args,
        ],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        env=_GIT_ENV,
    ).stdout.strip()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(repo: Path, *, branch: str, manifest_dir: str = "") -> None:
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", branch)
    root = repo / manifest_dir if manifest_dir else repo
    _write(root / "shipgate.yaml", MANIFEST)
    _write(root / "tools.json", '{"tools": []}\n')
    _write(repo / GATE, WORKFLOW)
    _write(repo / "README.md", "base\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


def _ci_clone(origin: Path, destination: Path, sha: str) -> Path:
    """A CI-style checkout: every branch fetched, no ``origin/HEAD``."""

    destination.mkdir()
    _git(destination, "init", "-q", "-b", "ci")
    _git(destination, "remote", "add", "origin", f"file://{origin}")
    _git(destination, "fetch", "-q", "origin", "+refs/heads/*:refs/remotes/origin/*")
    _git(destination, "checkout", "-q", "--detach", sha)
    return destination



def test_committed_verify_sarif_locates_findings_from_repository_root(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    sample = Path(__file__).resolve().parents[1] / "samples" / "support_refund_agent"
    scope = "services/refund agent"
    shutil.copytree(sample, repo / scope)
    _write(repo / "shipgate.yaml", MANIFEST)
    _git(repo, "init", "-q", "-b", "main")
    head = _commit(repo, "Add root and nested manifests")
    out = tmp_path / "reports"

    result = runner.invoke(
        app,
        [
            "verify", "--workspace", str(repo), "--config", f"{scope}/shipgate.yaml",
            "--base", head, "--head", head, "--out", str(out), "--ci-mode", "advisory",
        ],
    )

    assert result.exit_code == 0, result.output
    sarif = json.loads((out / "report.sarif").read_text(encoding="utf-8"))
    results = sarif["runs"][0]["results"]
    locations = [
        location["physicalLocation"]
        for item in results
        for location in item.get("locations", [])
    ]
    uris = {location["artifactLocation"]["uri"] for location in locations}
    assert "services/refund%20agent/shipgate.yaml" in uris
    assert "services/refund%20agent/specs/support-tools.openapi.yaml" in uris
    assert all(
        unquote(uri).startswith(f"{scope}/") and (repo / unquote(uri)).is_file()
        for uri in uris
    )
    approval = next(item for item in results if item["ruleId"] == "SHIP-POLICY-APPROVAL-MISSING")
    assert len(approval["locations"]) == 2
    assert all(
        location["physicalLocation"]["region"]["startLine"] > 1
        for location in approval["locations"]
    )
    semantic = [item for item in results if item["ruleId"].startswith("SHIP-SEMANTIC-")]
    assert semantic
    assert all(
        item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        == "services/refund%20agent/shipgate.yaml"
        for item in semantic
    )


def _develop_origin(tmp_path: Path) -> tuple[Path, str, str]:
    """An origin whose default branch is ``develop``, with two PR branches."""

    origin = tmp_path / "origin"
    _project(origin, branch="develop")
    _git(origin, "checkout", "-q", "-b", "pr-delete-workflow")
    (origin / GATE).unlink()
    workflow_pr = _commit(origin, "delete the gate workflow")
    _git(origin, "checkout", "-q", "develop")
    _git(origin, "checkout", "-q", "-b", "pr-delete-manifest")
    (origin / "shipgate.yaml").unlink()
    manifest_pr = _commit(origin, "delete the manifest")
    _git(origin, "checkout", "-q", "develop")
    return origin, workflow_pr, manifest_pr


def _verify(workspace: Path, *args: str, out: Path, config: str = "shipgate.yaml"):
    result = runner.invoke(
        app,
        [
            "verify",
            "--workspace", str(workspace),
            "--config", config,
            "--out", str(out),
            "--format", "json",
            *args,
        ],
    )
    return result, json.loads(result.stdout)


def _finding_ids(out: Path) -> list[str]:
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    return [finding["check_id"] for finding in report["findings"]]


def _action_text(payload: dict) -> str:
    action = payload["control"]["next_action"]
    return " ".join(str(action.get(key) or "") for key in ("kind", "command", "expects", "why"))


# --- no detectable base ------------------------------------------------------


def test_no_detectable_base_fails_closed_naming_base_and_no_base(tmp_path: Path) -> None:
    origin, workflow_pr, _ = _develop_origin(tmp_path)
    ci = _ci_clone(origin, tmp_path / "ci", workflow_pr)

    result, payload = _verify(
        ci, "--ci-mode", "strict", "--head", workflow_pr, out=tmp_path / "out"
    )

    assert result.exit_code == 2, result.output
    assert payload["execution"] == "failed"
    assert payload["merge_verdict"] == "unknown"
    assert payload["can_merge_without_human"] is False
    assert payload["control"]["state"] != "complete"
    assert payload["control"]["permissions"]["merge"] is False
    assert payload["base_ref"] is None
    assert payload["base_status"] == "base_unresolved"
    status = payload["diff_status"]
    assert status["completeness"] == "unavailable"
    assert status["reason"] == "refs_missing"
    # Kept for one cycle, for consumers written against verifier 0.21.
    assert status["detail"].startswith("base_unresolved")
    assert "--base" in status["remediation"] and "--no-base" in status["remediation"]
    assert "base_unresolved" in payload["headline"]
    action = _action_text(payload)
    assert payload["control"]["next_action"]["kind"] == "fetch_base"
    assert "--base" in action and "--no-base" in action
    assert not (tmp_path / "out" / "report.json").exists()


def test_the_same_change_with_its_base_named_is_blocked(tmp_path: Path) -> None:
    """The contrast that makes the stop above necessary: the change is a gate removal."""

    origin, workflow_pr, _ = _develop_origin(tmp_path)
    ci = _ci_clone(origin, tmp_path / "ci", workflow_pr)

    result, payload = _verify(
        ci,
        "--ci-mode", "strict",
        "--base", "origin/develop",
        "--head", workflow_pr,
        out=tmp_path / "out",
    )

    assert result.exit_code == 20, result.output
    assert payload["merge_verdict"] == "blocked"
    assert CHECK_ID in _finding_ids(tmp_path / "out")


def test_no_base_flag_still_opts_out_explicitly(tmp_path: Path) -> None:
    origin, workflow_pr, _ = _develop_origin(tmp_path)
    ci = _ci_clone(origin, tmp_path / "ci", workflow_pr)

    result, payload = _verify(
        ci, "--no-base", "--head", workflow_pr, out=tmp_path / "out"
    )

    assert result.exit_code == 0, result.output
    assert payload["base_status"] == "not_requested"
    assert payload["diff_status"]["completeness"] == "complete"


def test_a_remote_less_repository_uses_its_local_main(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _project(repo, branch="main")
    _git(repo, "checkout", "-q", "-b", "feature")
    (repo / GATE).unlink()
    _commit(repo, "delete the gate workflow")

    result, payload = _verify(repo, "--ci-mode", "strict", out=tmp_path / "out")

    assert payload["base_ref"] == "main"
    assert GATE in payload["changed_files"]
    assert payload["control"]["state"] != "complete"
    assert payload["control"]["permissions"]["merge"] is False
    assert result.exit_code == 20, result.output
    assert payload["merge_verdict"] == "blocked"
    assert CHECK_ID in _finding_ids(tmp_path / "out")


def test_on_the_default_branch_tip_there_is_nothing_committed_to_compare(
    tmp_path: Path,
) -> None:
    """A default branch at ``HEAD`` resolves the comparison; it is not missing."""

    repo = tmp_path / "repo"
    _project(repo, branch="main")

    result, payload = _verify(repo, out=tmp_path / "out")

    assert result.exit_code == 0, result.output
    assert payload["diff_status"]["completeness"] == "complete"
    assert payload["base_status"] == "not_requested"


# --- a deleted manifest -------------------------------------------------------


def _assert_manifest_removal_stop(result, payload: dict) -> None:
    assert result.exit_code != 0, result.output
    action = payload["control"]["next_action"]
    assert action["actor"] == "human"
    assert action["kind"] == "stop"
    assert payload["control"]["state"] == "human_review_required"
    assert payload["control"]["permissions"]["merge"] is False
    assert payload["can_merge_without_human"] is False
    assert "removes" in payload["headline"] and "shipgate.yaml" in payload["headline"]
    # Typed since verifier 0.22 (#1071): the reason, not the sentence, says why.
    assert payload["diff_status"]["reason"] == "manifest_removed"
    assert payload["diff_status"]["fetch_repairable"] is False
    # Published 0.22 text, now projected from cli/verify/git.py's reason table.
    assert payload["diff_status"]["remediation"] == (
        "A human decides whether Shipgate may be removed. To verify the change "
        "instead, restore the manifest and rerun."
    )
    rendered = json.dumps(payload["control"])
    for misroute in ("configure", "initialize", "init --write", "--preview"):
        assert misroute not in rendered


@pytest.mark.parametrize(
    "checkout_manifest", [None, MANIFEST.encode(), b"\xff"], ids=["absent", "valid", "invalid"]
)
def test_deleting_the_manifest_with_a_resolvable_base_is_a_human_stop(
    tmp_path: Path, checkout_manifest: bytes | None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "1")
    origin, _, manifest_pr = _develop_origin(tmp_path)
    checkout = _git(origin, "rev-parse", "develop") if checkout_manifest is not None else manifest_pr
    ci = _ci_clone(origin, tmp_path / "ci", checkout)
    if checkout_manifest is not None:
        (ci / "shipgate.yaml").write_bytes(checkout_manifest)

    for mode in ("advisory", "strict"):
        out = tmp_path / f"out-{mode}"
        result, payload = _verify(
            ci,
            "--ci-mode", mode,
            "--base", "origin/develop",
            "--head", manifest_pr,
            out=out,
        )
        _assert_manifest_removal_stop(result, payload)
        assert payload["base_status"] == "skipped"
        assert '"error": "config_error"' not in result.stderr
        assert payload["base_ref"] == "origin/develop"
        assert payload["head_exit_code"] == 2
        assert payload["head_report_json"] is None
        assert not payload["trigger"]["force_run"]
        assert not (out / "report.json").exists()
        assert not (out / "verification-plan.json").exists()
        assert not (out / "verification-receipt.json").exists()
        assert not (out / "verify-run.json").exists()


def test_explicit_head_can_use_a_provisional_manifest_when_the_base_never_had_it(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    _project(repo, branch="main")
    _write(repo / "draft.yaml", MANIFEST)
    out = tmp_path / "out"

    result, payload = _verify(repo, "--base", "main", "--head", "HEAD", out=out, config="draft.yaml")

    assert result.exit_code == 0, result.output
    assert payload["head_status"] == "succeeded"
    assert not payload["can_merge_without_human"]
    assert (out / "report.json").is_file()


def test_deleting_the_manifest_without_a_resolvable_base_fails_closed(
    tmp_path: Path,
) -> None:
    origin, _, manifest_pr = _develop_origin(tmp_path)
    ci = _ci_clone(origin, tmp_path / "ci", manifest_pr)

    result, payload = _verify(ci, "--head", manifest_pr, out=tmp_path / "out")

    assert result.exit_code == 2, result.output
    assert payload["control"]["next_action"]["kind"] == "fetch_base"
    assert payload["base_status"] == "base_unresolved"
    assert payload["diff_status"]["reason"] == "refs_missing"
    assert payload["control"]["permissions"]["merge"] is False
    assert "configure" not in json.dumps(payload["control"])


def test_deleting_the_manifest_with_a_named_base_that_is_not_here_fails_closed(
    tmp_path: Path,
) -> None:
    """``diff_base: target`` without ``fetch-depth: 0`` names a base the
    checkout does not hold. It cannot show whether the manifest was removed,
    so it is an unknown base in both modes, never the setup or host route."""

    origin, _, manifest_pr = _develop_origin(tmp_path)
    ci = _ci_clone(origin, tmp_path / "ci", manifest_pr)

    for mode in ("advisory", "strict"):
        result, payload = _verify(
            ci,
            "--ci-mode", mode,
            "--base", "origin/not-fetched",
            "--head", manifest_pr,
            out=tmp_path / f"out-{mode}",
        )

        assert result.exit_code == 2, result.output
        assert payload["base_status"] == "ref_missing"
        assert payload["diff_status"]["reason"] == "refs_missing"
        assert payload["control"]["next_action"]["kind"] == "fetch_base"
        assert payload["control"]["permissions"]["merge"] is False
        assert payload.get("host_comparison") is None
        rendered = json.dumps(payload["control"])
        for misroute in ("configure", "initialize", "init --write"):
            assert misroute not in rendered


def _depth_one(origin: Path, destination: Path, sha: str) -> Path:
    """The default ``actions/checkout`` layout: one commit, fetched by SHA."""

    _git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    destination.mkdir()
    _git(destination, "init", "-q", "-b", "ci")
    _git(destination, "remote", "add", "origin", f"file://{origin}")
    _git(destination, "fetch", "-q", "--depth=1", "origin", sha)
    _git(destination, "checkout", "-q", "--detach", sha)
    assert _git(destination, "rev-parse", "--is-shallow-repository") == "true"
    return destination


def _assert_unknown_base_stop(result, payload: dict) -> None:
    assert result.exit_code == 2, result.output
    assert payload["base_status"] == "ref_missing"
    assert payload["diff_status"]["reason"] == "refs_missing"
    assert payload["control"]["next_action"]["kind"] == "fetch_base"
    assert payload["control"]["permissions"]["merge"] is False
    assert payload.get("host_comparison") is None
    rendered = json.dumps(payload["control"])
    for misroute in ("configure", "initialize", "init --write"):
        assert misroute not in rendered


def test_a_depth_one_checkout_cannot_show_the_manifest_never_existed(
    tmp_path: Path,
) -> None:
    """``diff_base: target`` on the default depth-1 checkout (#1023 review
    cycle 2). History there ends at the PR commit, so ``rev-list`` finds no
    commit that ever held the manifest; that silence is not proof."""

    origin, _, manifest_pr = _develop_origin(tmp_path)
    shallow = _depth_one(origin, tmp_path / "shallow", manifest_pr)

    for mode in ("advisory", "strict"):
        result, payload = _verify(
            shallow,
            "--ci-mode", mode,
            "--base", "origin/develop",
            "--head", manifest_pr,
            out=tmp_path / f"out-{mode}",
        )
        _assert_unknown_base_stop(result, payload)


def test_a_manifest_free_depth_one_checkout_with_an_absent_base_stops(
    tmp_path: Path,
) -> None:
    """The same layout without any manifest: advisory used to exit 0 on the
    host route, and strict used to route to ``configure``. Neither can be told
    from a deleted gate here, so both stop for the base."""

    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    _write(origin / ".claude" / "settings.json", '{"permissions": {"deny": ["Bash(rm *)"]}}\n')
    _commit(origin, "base")
    _git(origin, "checkout", "-q", "-b", "change")
    _write(origin / ".claude" / "settings.json", '{"permissions": {"allow": ["Bash(*)"]}}\n')
    change = _commit(origin, "widen")
    shallow = _depth_one(origin, tmp_path / "shallow", change)

    for mode in ("advisory", "strict"):
        result, payload = _verify(
            shallow,
            "--ci-mode", mode,
            "--base", "origin/main",
            "--head", change,
            out=tmp_path / f"out-{mode}",
        )
        _assert_unknown_base_stop(result, payload)


def test_a_graft_file_cannot_show_the_manifest_never_existed(tmp_path: Path) -> None:
    """``info/grafts`` cuts history without making the clone shallow."""

    origin, _, manifest_pr = _develop_origin(tmp_path)
    ci = _ci_clone(origin, tmp_path / "ci", manifest_pr)
    _write(ci / ".git" / "info" / "grafts", f"{manifest_pr}\n")
    assert _git(ci, "rev-parse", "--is-shallow-repository") == "false"

    for mode in ("advisory", "strict"):
        result, payload = _verify(
            ci,
            "--ci-mode", mode,
            "--base", "origin/not-fetched",
            "--head", manifest_pr,
            out=tmp_path / f"out-{mode}",
        )
        _assert_unknown_base_stop(result, payload)


def test_a_named_base_that_is_not_here_keeps_setup_where_history_shows_no_manifest(
    tmp_path: Path,
) -> None:
    """Complete history that never held the manifest is first adoption."""

    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _write(repo / "README.md", "hello\n")
    _commit(repo, "initial")

    result, payload = _verify(
        repo, "--ci-mode", "strict", "--base", "origin/main", out=tmp_path / "out"
    )

    assert result.exit_code == 2, result.output
    assert payload["control"]["next_action"]["kind"] == "configure"


def test_a_shallow_base_that_holds_the_manifest_asks_for_history(tmp_path: Path) -> None:
    """The base holds the manifest, and only the merge base says whether this
    change removed it; a depth-1 checkout cannot read that, so it says so."""

    origin, _, manifest_pr = _develop_origin(tmp_path)
    _git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    shallow = tmp_path / "shallow"
    shallow.mkdir()
    _git(shallow, "init", "-q", "-b", "ci")
    _git(shallow, "remote", "add", "origin", f"file://{origin}")
    _git(shallow, "fetch", "-q", "--depth=1", "origin", manifest_pr)
    _git(shallow, "fetch", "-q", "--depth=1", "origin", "+develop:refs/remotes/origin/develop")
    _git(shallow, "checkout", "-q", "--detach", manifest_pr)

    result, payload = _verify(
        shallow, "--base", "origin/develop", "--head", manifest_pr, out=tmp_path / "out"
    )

    assert result.exit_code == 2, result.output
    assert payload["diff_status"]["reason"] == "merge_base_missing"
    assert payload["control"]["next_action"]["kind"] == "fetch_base"
    assert payload["control"]["permissions"]["merge"] is False
    assert "configure" not in json.dumps(payload["control"])


def test_an_uncommitted_manifest_deletion_is_a_human_stop(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _project(repo, branch="main")
    (repo / "shipgate.yaml").unlink()

    result, payload = _verify(repo, out=tmp_path / "out")

    _assert_manifest_removal_stop(result, payload)

    envelope = runner.invoke(
        app,
        [
            "verify",
            "--workspace", str(repo),
            "--out", str(tmp_path / "out-control"),
            "--format", "control",
        ],
    )
    control = json.loads(envelope.stdout)
    assert envelope.exit_code == 2, envelope.output
    assert control["control_state"] == "human_review_required"
    assert control["next_action"]["kind"] == "stop"
    assert control["permissions"]["merge"] is False


def test_a_repository_that_never_had_the_manifest_keeps_the_setup_route(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _write(repo / "README.md", "hello\n")
    _commit(repo, "initial")

    result, payload = _verify(repo, "--ci-mode", "strict", out=tmp_path / "out")

    assert result.exit_code == 2, result.output
    assert payload["control"]["next_action"]["kind"] == "configure"


# --- the gate check anchors at the repository root ---------------------------


def _monorepo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    _project(repo, branch="main", manifest_dir="apps/agent")
    _git(repo, "checkout", "-q", "-b", "feature")
    return repo


def test_a_nested_manifest_does_not_read_a_root_workflow_edit_as_removal(
    tmp_path: Path,
) -> None:
    repo = _monorepo(tmp_path)
    with (repo / GATE).open("a", encoding="utf-8") as handle:
        handle.write("# a comment\n")
    _commit(repo, "comment the workflow")

    out = tmp_path / "out"
    result, payload = _verify(
        repo, "--base", "main", out=out, config="apps/agent/shipgate.yaml"
    )

    assert GATE in payload["changed_files"]
    assert payload["execution"] == "succeeded", result.output
    assert CHECK_ID not in _finding_ids(out)


def test_a_nested_manifest_still_sees_the_root_workflow_deleted(tmp_path: Path) -> None:
    repo = _monorepo(tmp_path)
    (repo / GATE).unlink()
    _commit(repo, "delete the gate workflow")

    out = tmp_path / "out"
    result, payload = _verify(
        repo,
        "--ci-mode", "strict",
        "--base", "main",
        out=out,
        config="apps/agent/shipgate.yaml",
    )

    assert result.exit_code == 20, result.output
    assert CHECK_ID in _finding_ids(out)


def test_a_nested_copy_of_the_workflow_does_not_hide_a_root_deletion(
    tmp_path: Path,
) -> None:
    repo = _monorepo(tmp_path)
    _write(repo / "apps" / "agent" / GATE, WORKFLOW)
    _commit(repo, "add a nested copy")
    _git(repo, "branch", "-f", "main", "HEAD")
    (repo / GATE).unlink()
    _commit(repo, "delete the root gate workflow")

    out = tmp_path / "out"
    result, _payload = _verify(
        repo,
        "--ci-mode", "strict",
        "--base", "main",
        out=out,
        config="apps/agent/shipgate.yaml",
    )

    assert result.exit_code == 20, result.output
    assert CHECK_ID in _finding_ids(out)


# --- a depth-1 checkout ------------------------------------------------------


def test_a_depth_one_checkout_archives_its_head(tmp_path: Path) -> None:
    origin, workflow_pr, _ = _develop_origin(tmp_path)
    _git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    shallow = tmp_path / "shallow"
    shallow.mkdir()
    _git(shallow, "init", "-q", "-b", "ci")
    _git(shallow, "remote", "add", "origin", f"file://{origin}")
    _git(shallow, "fetch", "-q", "--depth=1", "origin", workflow_pr)
    _git(shallow, "checkout", "-q", "--detach", workflow_pr)
    assert _git(shallow, "rev-parse", "--is-shallow-repository") == "true"

    result, payload = _verify(
        shallow, "--no-base", "--head", workflow_pr, out=tmp_path / "out"
    )

    assert result.exit_code == 0, result.output
    assert payload["execution"] == "succeeded"

    result, payload = _verify(shallow, "--head", workflow_pr, out=tmp_path / "out2")

    assert result.exit_code == 2, result.output
    assert payload["control"]["next_action"]["kind"] == "fetch_base"
    remediation = payload["diff_status"]["remediation"]
    assert "fetch-depth: 0" in remediation
    assert "shipgate.yaml" not in _action_text(payload)


# --- check leaves verify's reports out of its change set ---------------------


def test_check_after_verify_does_not_count_the_reports(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _project(repo, branch="main")

    result, _payload = _verify(repo, "--no-base", out=repo / "agents-shipgate-reports")
    assert result.exit_code == 0, result.output
    assert (repo / "agents-shipgate-reports" / "verifier.json").is_file()
    _write(repo / "notes.md", "an edit the developer made\n")

    checked = runner.invoke(
        app,
        [
            "check",
            "--agent", "claude-code",
            "--workspace", str(repo),
            "--config", "shipgate.yaml",
            "--base", "HEAD",
            "--format", "agent-boundary-json",
        ],
    )

    payload = json.loads(checked.stdout)
    assert "notes.md" in payload["changed_files"]
    assert not [
        path for path in payload["changed_files"] if path.startswith("agents-shipgate-reports/")
    ]


# --- verifier 0.22 types both stops (#1071) ----------------------------------

_SCHEMAS = Path(__file__).resolve().parents[1] / "docs"


def _schema_errors(version: str, payload: dict) -> list[str]:
    from jsonschema import Draft202012Validator

    schema = json.loads(
        (_SCHEMAS / f"verifier-schema.v{version}.json").read_text(encoding="utf-8")
    )
    return [error.message for error in Draft202012Validator(schema).iter_errors(payload)]


def _no_base_stop(tmp_path: Path) -> dict:
    origin, workflow_pr, _ = _develop_origin(tmp_path)
    ci = _ci_clone(origin, tmp_path / "ci", workflow_pr)
    result, payload = _verify(ci, "--head", workflow_pr, out=tmp_path / "out-no-base")
    assert result.exit_code == 2, result.output
    return payload


def _removal_stop(tmp_path: Path) -> dict:
    origin, _, manifest_pr = _develop_origin(tmp_path)
    ci = _ci_clone(origin, tmp_path / "ci", manifest_pr)
    result, payload = _verify(
        ci, "--base", "origin/develop", "--head", manifest_pr, out=tmp_path / "out-removed"
    )
    assert result.exit_code == 2, result.output
    return payload


def test_the_no_base_stop_is_typed_apart_from_a_missing_head(tmp_path: Path) -> None:
    """Both stops are ``refs_missing``; only ``base_status`` tells them apart."""

    payload = _no_base_stop(tmp_path)
    assert payload["verifier_schema_version"] == "0.22"
    assert payload["base_status"] == "base_unresolved"
    assert payload["diff_status"]["reason"] == "refs_missing"
    assert not _schema_errors("0.22", payload)
    # A strict 0.21 reader rejects the value: the reason the version moved.
    assert _schema_errors("0.21", {**payload, "verifier_schema_version": "0.21"})

    result, missing_head = _verify(
        tmp_path / "ci",
        "--base", "origin/develop",
        "--head", "0" * 40,
        out=tmp_path / "out-head",
    )
    assert result.exit_code == 2, result.output
    assert missing_head["diff_status"]["reason"] == "refs_missing"
    assert missing_head["base_status"] == "ref_missing"


def test_the_manifest_removal_stop_is_typed(tmp_path: Path) -> None:
    payload = _removal_stop(tmp_path)
    assert payload["verifier_schema_version"] == "0.22"
    assert payload["diff_status"]["completeness"] == "unavailable"
    assert payload["diff_status"]["reason"] == "manifest_removed"
    assert not _schema_errors("0.22", payload)
    assert _schema_errors("0.21", {**payload, "verifier_schema_version": "0.21"})


def test_a_0_21_verifier_still_reads_as_it_was_published(tmp_path: Path) -> None:
    """A 0.21 artifact keeps its values; the reader parses no ``detail``."""

    from agents_shipgate.schemas.verifier import VerifierArtifact

    no_base = _no_base_stop(tmp_path / "no-base")
    removed = _removal_stop(tmp_path / "removed")
    legacy_no_base = {**no_base, "verifier_schema_version": "0.21", "base_status": "ref_missing"}
    legacy_removed = {
        **removed,
        "verifier_schema_version": "0.21",
        "diff_status": {**removed["diff_status"], "reason": "not_attempted"},
    }
    for legacy in (legacy_no_base, legacy_removed):
        assert not _schema_errors("0.21", legacy)
        assert VerifierArtifact.model_validate(legacy).verifier_schema_version == "0.22"
    assert VerifierArtifact.model_validate(legacy_no_base).base_status == "ref_missing"
    assert VerifierArtifact.model_validate(legacy_removed).diff_status.reason == "not_attempted"


@pytest.mark.parametrize("version", ["0.21", "0.20", "0.16", "0.3"])
def test_a_legacy_verifier_cannot_claim_a_typed_stop(tmp_path: Path, version: str) -> None:
    from agents_shipgate.schemas.verifier import VerifierArtifact

    no_base = _no_base_stop(tmp_path / "no-base")
    removed = _removal_stop(tmp_path / "removed")
    with pytest.raises(ValueError, match="cannot claim base_status base_unresolved"):
        VerifierArtifact.model_validate({**no_base, "verifier_schema_version": version})
    with pytest.raises(ValueError, match="cannot claim diff_status reason manifest_removed"):
        VerifierArtifact.model_validate({**removed, "verifier_schema_version": version})


def test_engine_consumers_read_the_typed_stop_not_the_detail(tmp_path: Path) -> None:
    """No consumer routes on the ``base_unresolved`` token in ``detail``.

    With the token gone, the fetch route, the withheld repair task and the
    compact agent result's base diagnostic still follow ``base_status``.
    """

    from agents_shipgate.ci.agent_result import build_agent_result
    from agents_shipgate.cli.verify import orchestrator
    from agents_shipgate.schemas.verifier import VerifierArtifact, VerifierDiffStatus
    from agents_shipgate.triggers import INPUT_UNAVAILABLE, evaluate

    repo = tmp_path / "repo"
    _project(repo, branch="main")
    verifier = orchestrator._build_verifier(
        git_root=repo,
        config_path=repo / "shipgate.yaml",
        base=None,
        head="HEAD",
        changed_files=[],
        diff_text="",
        trigger=evaluate(
            paths=[],
            diff_text="",
            manifest_present=True,
            user_requested=True,
            input_status=INPUT_UNAVAILABLE,
        ),
        base_status="base_unresolved",
        base_tree=None,
        diff_status=VerifierDiffStatus(
            completeness="unavailable",
            reason="refs_missing",
            detail="No base ref could be detected.",
            fetch_repairable=True,
        ),
        base_report=None,
        base_notes=[],
        report=None,
        head_status="failed",
        head_exit_code=2,
        out_dir=tmp_path / "out",
        manifest_provenance_value="repository",
    )

    action = verifier.control.next_action
    assert action is not None
    assert action.kind == "fetch_base"
    assert "--base <ref>" in action.expects and "--no-base" in action.expects
    assert verifier.control.permissions.merge is False
    assert verifier.fix_task is None
    codes = {item.code for item in build_agent_result(verifier=verifier, report=None).diagnostics}
    assert "verify_base_base_unresolved" in codes

    # The same holds for the artifact `verify` itself publishes, read back
    # with its token stripped.
    published = _no_base_stop(tmp_path / "published")
    published["diff_status"]["detail"] = "No base ref could be detected."
    read = VerifierArtifact.model_validate(published)
    codes = {item.code for item in build_agent_result(verifier=read, report=None).diagnostics}
    assert "verify_base_base_unresolved" in codes


@pytest.mark.parametrize(
    ("base_status", "base_ref", "expects"),
    [
        ("ref_missing", "origin/develop", "origin/develop"),
        ("ref_missing", None, "the requested base and head refs"),
        ("archive_failed", "origin/develop", "origin/develop"),
    ],
)
def test_a_named_unavailable_base_keeps_its_fetch_route(
    base_status: str, base_ref: str | None, expects: str
) -> None:
    """Only the typed no-base stop names ``--base``/``--no-base`` (#1071).

    A named ref that is not available, or a base that could not be archived,
    still routes to fetching what was asked for, on the same control route.
    """

    from agents_shipgate.cli.verify import orchestrator
    from agents_shipgate.schemas.verifier import VerifierDiffStatus

    def control(status: str, ref: str | None):
        return orchestrator._derive_verifier_control(
            execution="failed",
            merge_verdict="unknown",
            release_decision=None,
            fix_task=None,
            capability_review=None,
            headline="Verification stopped before a scan.",
            first_next_action_override=None,
            base_status=status,
            base_ref=ref,
            diff_status=VerifierDiffStatus(
                completeness="unavailable", reason="refs_missing", fetch_repairable=True
            ),
        )

    named = control(base_status, base_ref)
    assert named.next_action is not None
    assert named.next_action.kind == "fetch_base"
    assert named.next_action.expects == expects
    assert named.next_action.why == (
        "Make the requested diff refs available locally, then rerun verify."
    )
    assert named.permissions.merge is False

    unresolved = control("base_unresolved", base_ref)
    assert unresolved.next_action is not None
    assert unresolved.next_action.kind == "fetch_base"
    assert "--base <ref>" in unresolved.next_action.expects
    assert "--no-base" in unresolved.next_action.expects
    assert unresolved.permissions.merge is False
