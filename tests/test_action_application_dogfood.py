"""This repository runs its own Action in application mode on one SDK sample (#915).

`.github/workflows/agents-shipgate-application.yml` is the dogfood: `uses: ./`
with `application: "true"` and `application_scope` naming a sample under
`samples/`, from a full-history checkout. With `shipgate_version` empty the
Action installs the engine from the same checkout, so a run exercises this
tree's Action wiring and its application comparison together.

These tests hold the workflow to that shape: it runs this checkout's Action,
compares a sample the application reader reads, keeps every commit local,
asks for no token scope beyond `contents: read`, and stays advisory, so it
never decides whether a pull request can merge.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
import yaml

from scripts import install_action_engine
from tests.test_action_application import run_step
from tests.test_application_diff import commit, git

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/agents-shipgate-application.yml"
ACTION = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
RUNBOOK = ROOT / "docs/release-runbook.md"
JOB = "application-sample"

# The block every workflow a pull request triggers carries (#1050).
SUPERSEDED_RUNS = {
    "group": (
        "${{ github.workflow }}-${{ github.event_name }}-${{ github.event_name == 'pull_request'"
        " && github.event.pull_request.number || github.run_id }}"
    ),
    "cancel-in-progress": "${{ github.event_name == 'pull_request' }}",
}
_PINNED_CHECKOUT = re.compile(r"^actions/checkout@[0-9a-f]{40}$")
_CREDENTIAL = re.compile(r"\bsecrets\b|\bgithub\.token\b|\bgithub_token\b")


def _workflow() -> dict:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def _job() -> dict:
    jobs = _workflow()["jobs"]
    assert list(jobs) == [JOB], "the dogfood workflow runs one job"
    return jobs[JOB]


def _action_step() -> dict:
    steps = [step for step in _job()["steps"] if step.get("uses") == "./"]
    assert len(steps) == 1, "the dogfood job runs this checkout's Action exactly once"
    return steps[0]


def _scope() -> str:
    return _action_step()["with"]["application_scope"]


def _required_contexts() -> set[str]:
    """The check contexts the `Protect main` ruleset requires, as the runbook records them."""

    text = RUNBOOK.read_text(encoding="utf-8")
    table = text.split("| Existing workflow | Required check contexts |", 1)[1].split("\n\n", 1)[0]
    contexts = {name for row in table.splitlines()[2:] for name in re.findall(r"`([^`]+)`", row)}
    assert {"verify", "verify-self", "coverage"} <= contexts, contexts
    return contexts


def test_the_dogfood_job_runs_this_checkouts_action_in_application_mode() -> None:
    step = _action_step()
    inputs = step["with"]

    assert inputs["application"] == "true"
    assert set(inputs) <= set(ACTION["inputs"]), "every input is one action.yml declares"
    # No released engine and no candidate wheel: the Action installs its own
    # source, which is this checkout.
    assert not {"shipgate_version", "shipgate_wheel", "shipgate_wheel_sha256"} & set(inputs)
    assert ACTION["inputs"]["shipgate_version"]["default"] == ""
    # Base and head are the pull request's own commits, not refs named here.
    assert not {"base_ref", "head_ref"} & set(inputs)


def test_the_dogfood_scope_is_one_sdk_sample() -> None:
    scope = _scope()
    path = ROOT / scope

    assert scope.startswith("samples/") and scope.count("/") == 1, scope
    assert path.is_dir() and not path.is_symlink()
    # An OpenAI Agents SDK construction the application reader reads.
    sources = "\n".join(file.read_text(encoding="utf-8") for file in sorted(path.rglob("*.py")))
    assert "from agents import Agent" in sources and "Agent(" in sources


def test_the_checkout_keeps_every_commit_local_and_no_credential() -> None:
    steps = _job()["steps"]
    checkout = [index for index, step in enumerate(steps) if str(step.get("uses", "")).startswith("actions/checkout@")]

    assert len(checkout) == 1
    step = steps[checkout[0]]
    assert _PINNED_CHECKOUT.match(step["uses"]), step["uses"]
    # The comparison reads the base and head from local objects and the Action
    # never fetches, so a shallow checkout would only be a refusal.
    assert step["with"]["fetch-depth"] == 0
    assert step["with"]["persist-credentials"] is False
    assert checkout[0] < steps.index(_action_step())


def test_the_dogfood_holds_only_contents_read() -> None:
    workflow = _workflow()
    job = _job()

    assert workflow["permissions"] == {"contents": "read"}
    assert "permissions" not in job, "the job keeps the workflow's read-only token"
    # Nothing needs another scope: no PR comment, no Check Run, no credential.
    assert _action_step()["with"]["pr_comment"] == "false"
    assert not {"check_run", "github_token"} & set(_action_step()["with"])
    assert not _CREDENTIAL.search(WORKFLOW.read_text(encoding="utf-8"))


def test_the_dogfood_is_advisory() -> None:
    inputs = _action_step()["with"]
    job = _job()

    # No comparison status fails the job; only a refusal does.
    assert inputs.get("application_fail_on", "") == ""
    assert ACTION["inputs"]["application_fail_on"]["default"] == ""
    # A required check is matched by its job name, whatever workflow runs it,
    # so the job may not share a name with any context the ruleset requires.
    assert job.get("name", JOB) not in _required_contexts()
    assert isinstance(job["timeout-minutes"], int) and 0 < job["timeout-minutes"] <= 15


def test_the_dogfood_runs_when_a_sample_or_the_actions_own_files_change() -> None:
    workflow = _workflow()
    # PyYAML reads the bare `on:` key as the boolean True.
    on = workflow.get(True, workflow.get("on"))

    assert list(on) == ["pull_request"]
    paths = on["pull_request"]["paths"]
    expected = {
        "samples/**",
        "action.yml",
        WORKFLOW.relative_to(ROOT).as_posix(),
        install_action_engine.RUNTIME_LOCK.relative_to(ROOT).as_posix(),
        install_action_engine.BUILD_BACKEND_LOCK.relative_to(ROOT).as_posix(),
    }
    # Every script the Action starts on the application route.
    application_steps = [
        step for step in ACTION["runs"]["steps"]
        if step.get("id") in {"install", "scan"}
    ]
    for step in application_steps:
        expected |= {
            f"scripts/{name}"
            for name in re.findall(r"GITHUB_ACTION_PATH\}/scripts/([\w.]+\.py)", step["run"])
        }
    assert expected <= set(paths), sorted(expected - set(paths))
    for path in paths:
        if "*" not in path:
            assert (ROOT / path).is_file(), f"{path} names no file"
    assert _scope().startswith("samples/")


def test_the_dogfood_workflow_cancels_only_a_superseded_pull_request_run() -> None:
    workflow = _workflow()

    assert workflow["concurrency"] == SUPERSEDED_RUNS
    assert "concurrency" not in _job()


# --------------------------------------------------------------------------
# The sample the job names: the shipped step reads it, unchanged and changed
# --------------------------------------------------------------------------


@pytest.fixture
def sample_repository(tmp_path):
    workspace = tmp_path / "repository"
    workspace.mkdir()
    shutil.copytree(ROOT / _scope(), workspace / _scope())
    git(workspace, "init", "-q", "-b", "main")
    base = commit(workspace, {"README.md": "Sample repository.\n"})
    return workspace, base


def _run_dogfood_step(tmp_path, workspace, base, head):
    outputs, summary, _ = run_step(tmp_path, workspace, base, head, APPLICATION_SCOPE=_scope())
    assert outputs["exit_code"] == "0", summary
    return outputs, json.loads(Path(outputs["application_json"]).read_text()), summary


def test_an_unchanged_sample_compares_with_no_change(tmp_path, sample_repository):
    workspace, base = sample_repository
    head = commit(workspace, {"README.md": "A change outside the sample.\n"})

    outputs, payload, summary = _run_dogfood_step(tmp_path, workspace, base, head)

    assert outputs["application_status"] == "compared"
    assert payload["scope_selection"]["mode"] == "explicit"
    assert payload["rows"] == []
    assert "No established binding/interface/implementation changes" in summary


def test_a_tool_removed_from_the_sample_is_a_row(tmp_path, sample_repository):
    workspace, base = sample_repository
    root = workspace / _scope() / "agents/root.py"
    text = root.read_text(encoding="utf-8")
    assert "tools=[lookup_case, render_reply]" in text
    head = commit(workspace, {root.relative_to(workspace).as_posix(): text.replace(
        "tools=[lookup_case, render_reply]", "tools=[lookup_case]")})

    outputs, payload, summary = _run_dogfood_step(tmp_path, workspace, base, head)

    assert outputs["application_status"] == "compared"
    assert [(row["tool"], row["change"]) for row in payload["rows"]] == [("support.render_reply", "removed")]
    assert "support.render_reply" in summary
