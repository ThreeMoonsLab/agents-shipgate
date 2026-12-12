"""No network, target execution, external issue writes or holdout scoring."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "benchmark" / "application-q2"
spec = importlib.util.spec_from_file_location("oss_loop", HERE / "oss_loop.py")
assert spec and spec.loader
loop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loop)
rules = loop.rules
BUILD = {"identity": {"id": "test"}, "argv": ["shipgate"], "timeout": 5,
         "mode": "source", "commit": "1" * 40, "modified": False}
INDEX = {"repository": rules.TARGET, "complete": True, "issues": []}


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    yield connection
    connection.close()


def page():
    batch = loop.seed()
    batch["members"] = batch["members"][:1]
    return batch


def answer(case, build=BUILD):
    changes = case["review"]["expected_changes"]
    rows = []
    for change in changes:
        binding = {k: change[k] for k in ("agent", "tool")}
        rows.append({
            **change,
            "before": None if change["change"] == "added" else binding,
            "after": None if change["change"] in ("removed", "no_removal") else binding,
        })
    return {"rows": rows, "base": {"compared_commit": case["merge_base"]},
            "head": {"compared_commit": case["head"]}, "engine": build["identity"],
            "summary": {"counts": {"total": len(rows)}}, "comparison_status": "compared"}


def result(case, payload, build=BUILD):
    cmd = subprocess.CompletedProcess([], 0, json.dumps(payload), "")
    return {**loop.classify(cmd, case, build), "stdout": cmd.stdout, "stderr": ""}


def run(db, tmp_path, batch=None, build=BUILD, budget=6, issues=INDEX, fix=None):
    return loop.coordinate(db, batch or page(), tmp_path, build, budget, issues, fix)


def test_pilot_is_pinned_and_separate_from_holdout(db, tmp_path):
    batch = loop.seed()
    assert len(batch["members"]) == 6
    assert sum(len(m["review"]["expected_changes"]) for m in batch["members"]) == 11
    assert run(db, tmp_path, batch)["counts"] == {"unavailable": 6}
    held = loop.load(HERE / "holdout.json")["members"][0]
    batch["members"][0]["head"] = held["head"]
    with pytest.raises(ValueError, match="holdout"):
        run(db, tmp_path, batch)


@pytest.mark.parametrize("identity", ["pr", "head", "merge_base"])
def test_resumed_cases_are_rechecked_before_any_source_read(db, tmp_path, monkeypatch, identity):
    batch = page()
    later = loop.seed()["members"][1]
    batch["members"].append(later)
    run(db, tmp_path, batch, budget=0)
    # The second revision has since become a holdout. It is absent from the
    # new page and must still stop the entire queue before the first job.
    blocked = (later["repository"].casefold(), later["number"]) if identity == "pr" else later[identity]
    monkeypatch.setattr(loop, "_holdout", lambda: {blocked})
    monkeypatch.setattr(loop, "inspect_case", lambda *a: pytest.fail("started an inspection"))
    with pytest.raises(ValueError, match="holdout"):
        run(db, tmp_path)
    assert not loop.keys(db, "job")


def test_a_cached_case_cannot_change_pins_under_its_key(db, tmp_path):
    run(db, tmp_path, budget=0)
    key, = loop.keys(db, "case")
    original = loop.read(db, "case", key)
    loop.save(db, "case", "a" * 64, original)
    with pytest.raises(ValueError, match="identity"):
        run(db, tmp_path)


@pytest.mark.parametrize(
    ("key", "value"),
    [("agent", []), ("tool", {"name": "not text"}), ("in_summary", "false")],
)
def test_invalid_expectations_do_not_poison_an_immutable_queue(db, tmp_path, key, value):
    batch = page()
    batch["members"][0]["review"]["expected_changes"][0][key] = value
    with pytest.raises(ValueError, match="expectation"):
        run(db, tmp_path, batch)
    assert not loop.keys(db, "case")


def test_search_cursor_budget_and_spoofing(db, tmp_path):
    batch = {**page(), "complete": False, "next_cursor": "page-2"}
    report = run(db, tmp_path, batch, budget=0)
    assert report["search_complete"] is False
    assert report["counts"] == {"queued": 1}
    assert report["next_cursor"] == "page-2"
    assert loop.read(db, "page", loop.digest(batch)) == batch
    with pytest.raises(ValueError, match="target"):
        run(db, tmp_path, issues={**INDEX, "repository": "owner/untrusted"})
    batch["members"][0]["merge_base"] = "abc"
    with pytest.raises(ValueError, match="pin"):
        run(db, tmp_path, batch)


@pytest.fixture
def ready(monkeypatch):
    monkeypatch.setattr(loop, "inspect_case", lambda *a: {"status": "ready", "markers": [], "sources": []})

    def success(command, repo, case, build):
        return result(case, answer(case, build), build)

    monkeypatch.setattr(loop, "run_once", success)


def test_resume_revision_and_engine_identity(db, tmp_path, ready):
    batch = page()
    first = run(db, tmp_path, batch)
    assert run(db, tmp_path, batch, budget=0) == first
    batch["members"][0]["head"] = "f" * 40
    assert run(db, tmp_path, batch)["counts"] == {"ok": 2}
    assert run(db, tmp_path, batch, {**BUILD, "commit": "2" * 40})["counts"] == {"ok": 2}
    assert len(loop.keys(db, "job")) == 4
    batch["members"][0]["review"]["reviewer"] = "other"
    with pytest.raises(ValueError, match="immutable"):
        run(db, tmp_path, batch)
    db.execute("UPDATE evidence SET body='{}' WHERE kind='job'")
    with pytest.raises(ValueError, match="checksum"):
        run(db, tmp_path)


def test_review_is_saved_before_first_replay(db, tmp_path, ready, monkeypatch):
    def fail(*args):
        assert len(loop.keys(db, "receipt")) == 1
        raise InterruptedError
    with monkeypatch.context() as patch:
        patch.setattr(loop, "run_once", fail)
        with pytest.raises(InterruptedError):
            run(db, tmp_path)
    assert not loop.keys(db, "job")
    assert run(db, tmp_path)["counts"] == {"ok": 1}


def test_late_source_review_can_be_replayed_but_not_changed(db, tmp_path, ready):
    unreviewed = page()
    del unreviewed["members"][0]["review"]
    run(db, tmp_path, unreviewed, budget=0)
    first = run(db, tmp_path)
    assert run(db, tmp_path) == first
    assert run(db, tmp_path, unreviewed) == first
    changed = page()
    changed["members"][0]["review"]["scope"] = "revised expectations"
    with pytest.raises(ValueError, match="immutable"):
        run(db, tmp_path, changed)


def test_retry_with_terminal_inspection_persists(db, tmp_path, monkeypatch):
    assert run(db, tmp_path)["counts"] == {"unavailable": 1}
    monkeypatch.setattr(loop, "inspect_case", lambda *_: {"status": "irrelevant"})
    retried = loop.coordinate(db, page(), tmp_path, BUILD, 1, retry=True)
    assert retried["counts"] == {"irrelevant": 1}
    assert run(db, tmp_path, budget=0)["counts"] == retried["counts"]


def test_real_git_source_inspection_ignores_title_and_never_imports_target(db, tmp_path, monkeypatch):
    repo = tmp_path / "a__b"
    repo.mkdir()

    def git(*args):
        return loop.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", *args).decode().strip()

    def commit(code):
        (repo / "agent.py").write_text(code)
        git("add", "agent.py")
        git("commit", "-qm", "fixture")
        return git("rev-parse", "HEAD")

    git("init", "-q")
    base = commit("raise RuntimeError('target cannot run')\n")
    other = commit("from other import Agent\nagent=Agent(tools=[lookup])\n")
    head = commit("from agents import Agent as SDK\nagent=SDK(tools=[lookup])\nraise RuntimeError\n")
    candidate = {"repository": "a/b", "number": 1, "merge_base": base, "head": other,
                 "state": "open", "slug": "a-b", "title": "ADK"}
    before = run(db, tmp_path, {**page(), "members": [candidate]})
    assert before["counts"] == {"needs_source_review": 1}
    assert loop.read(db, "inspection", loop.keys(db, "inspection")[0])["markers"] == []
    candidate["head"] = head
    run(db, tmp_path, {**page(), "members": [candidate]})
    receipt = loop.read(db, "inspection", loop.keys(db, "inspection")[-1])
    assert receipt["markers"][0]["constructor"] == "agents.Agent"
    assert not loop.keys(db, "job")
    original_git = loop.git

    def reject_patch(repo, *args):
        assert "--text" not in args
        return original_git(repo, *args)

    monkeypatch.setattr(loop, "MAX_SOURCE_BYTES", 4)
    monkeypatch.setattr(loop, "git", reject_patch)
    with pytest.raises(ValueError, match="oversized"):
        loop._markers(repo, candidate)


def test_candidate_is_never_an_established_false_removal_or_a_score():
    case = loop.seed()["members"][4]
    payload = answer(case)
    payload["comparison_status"] = "partial"
    payload["rows"][0].update(change="not_established", candidate_change="removed")
    attempts = [result(case, payload)] * 2
    assert rules.detect(attempts, case["review"]) == []
    payload["rows"][0]["change"] = "removed"
    assert rules.detect([result(case, payload)] * 2, case["review"])[0][0] == "unexpected_removal"
    assert rules.detect(attempts, loop.seed()["members"][5]["review"]) == []


def test_semantics_presentation_and_known_owner_links():
    case = loop.seed()["members"][1]
    payload = answer(case)
    payload.update(comparison_status="partial")
    payload["rows"][0].update(change="not_established", before={"x": 1}, after={"x": 1})
    first = result(case, payload)
    job = {"case_id": "one", "review": case["review"], "attempts": [first, first], "build_id": "engine"}
    findings = rules.occurrences(job, "proof")
    assert {item["kind"]: item["related"] for item in findings} == {
        "withheld": [1147, 1001], "candidate_noise": [1146], "summary_missing": [914, 1168]}
    assert {rules.plan(f, {})["action"] for f in findings} == {"needs_adjudication"}
    payload["summary"]["extra"] = "presentation only"
    second = result(case, payload)
    assert first["answer_id"] == second["answer_id"]
    assert rules.detect([first, second], case["review"]) == [("nondeterministic", "presentation_id", True)]


def test_invalid_outcomes_and_retry():
    case = page()["members"][0]
    output = answer(case)
    output["base"]["compared_commit"] = "9" * 40
    assert result(case, output)["status"] == "invalid_output"
    output = answer(case)
    del output["summary"]
    assert result(case, output)["status"] == "invalid_output"
    assert rules.detect([{"status": "timeout"}], case["review"]) == []
    failure = {"status": "invalid_output", "reason": "base"}
    assert rules.detect([failure, failure], case["review"]) == [("invalid_output", "base", True)]


def test_summary_matches_exact_agent_and_tool_pair():
    case = loop.seed()["members"][1]
    payload = answer(case)
    row = payload["rows"][0]
    case["review"]["expected_changes"] = [row]
    payload["summary"]["findings"] = [
        {"agent": row["agent"], "tools": [{"tool": row["tool"] + "_wrapper"}]},
        {"agent": "other_agent", "tools": [{"tool": row["tool"]}]},
    ]
    assert rules.detect([result(case, payload)] * 2, case["review"])[0][0] == "summary_missing"
    payload["summary"]["findings"][0]["tools"].append({"tool": row["tool"]})
    assert rules.detect([result(case, payload)] * 2, case["review"]) == []


def test_offline_replay_drops_credentials_and_bounds_timeout(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_TOKEN", "must-not-be-forwarded")
    monkeypatch.setenv("PYTHONPATH", "untrusted")

    def timeout(cmd, **kw):
        assert kw["env"]["GIT_ALLOW_PROTOCOL"] == ""
        assert set(kw["env"]).isdisjoint({"GITHUB_TOKEN", "PYTHONPATH"})
        assert kw["cwd"] == tmp_path
        assert cmd[1:3] == ["diff", "--application"]
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    monkeypatch.setattr(subprocess, "run", timeout)
    replay = loop.replay(page()["members"][0], tmp_path, BUILD)
    assert len(replay["attempts"]) == 1 and replay["status"] == "timeout"


def test_outbox_is_idempotent_even_if_remote_marker_arrives_before_local_ack(db, tmp_path, ready, monkeypatch):
    failure = {"status": "invalid_output", "reason": "malformed"}
    monkeypatch.setattr(loop, "run_once", lambda *a: failure)
    report = run(db, tmp_path)
    action, = report["outbox"]
    assert not action["publish"] and action["action"] == "would_create"
    assert run(db, tmp_path) == report
    assert len(loop.keys(db, "outbox")) == 1
    issue = {"number": 7, "state": "open", "problem": action["problem"], "occurrences": []}
    index = {**INDEX, "issues": [issue]}
    assert run(db, tmp_path, issues=index)["outbox"][0]["action"] == "would_update"
    issue["occurrences"] = [action["occurrence"]]
    assert run(db, tmp_path, issues=index)["outbox"][0]["action"] == "duplicate"
    issue["state"] = "closed"
    change = run(db, tmp_path, build={**BUILD, "commit": "2" * 40}, issues=index)["outbox"][0]
    assert change["action"] == "recurrence_review" and action["problem"] == change["problem"]
    assert change["occurrence"] != action["occurrence"]
    assert run(db, tmp_path, issues={**index, "complete": False})["outbox"][0]["action"] == "needs_issue_search"


def _fix_fixture(db, tmp_path, monkeypatch, *, same_pins=False):
    batch = page()
    for number in [7, 8]:
        member = {**batch["members"][0], "number": number, "slug": f"case-{number}"}
        if not same_pins:
            member["head"] = str(number) * 40
        batch["members"].append(member)
    with monkeypatch.context() as patch:
        patch.setattr(loop, "run_once", lambda *a: {"status": "crash", "reason": "fixture"})
        original = run(db, tmp_path, batch)
    failure = original["outbox"][0]
    occurrence = failure["occurrence"]
    issue = {"number": 7, "state": "open", "problem": failure["problem"], "occurrences": [occurrence]}
    _, minimal, neighbor = list(original["cases"])
    request = {"occurrence": occurrence, "issue": 7, "commit": "2" * 40, "repository": rules.TARGET,
               "minimal": minimal, "neighbors": [neighbor]}
    return batch, request, {**INDEX, "issues": [issue]}, {**BUILD, "commit": request["commit"]}


def test_fix_requires_positive_replay_of_original_reproducer_and_neighbor(db, tmp_path, ready, monkeypatch):
    batch, request, index, candidate = _fix_fixture(db, tmp_path, monkeypatch)
    pending = run(db, tmp_path, batch, candidate, budget=0, issues=index, fix=request)
    assert pending["fix"]["status"] == "fixed_pending_replay"
    assert run(db, tmp_path, batch, candidate, issues=index, fix=request)["fix"]["status"] == "resolved"
    bad = {**BUILD, "commit": "3" * 40}
    monkeypatch.setattr(loop, "run_once", lambda *a: {"status": "crash", "reason": "fixture"})
    failed = run(db, tmp_path, batch, bad, issues=index, fix={**request, "commit": bad["commit"]})
    assert failed["fix"]["status"] == "unresolved"


def test_pr_numbers_do_not_turn_one_replay_into_three(db, tmp_path, ready, monkeypatch):
    batch, request, index, candidate = _fix_fixture(db, tmp_path, monkeypatch, same_pins=True)
    with pytest.raises(ValueError, match="distinct complete source pins"):
        run(db, tmp_path, batch, candidate, issues=index, fix=request)
    assert not loop.keys(db, "fix")


def test_fix_requires_complete_issue_and_exact_marker(db, tmp_path, ready, monkeypatch):
    batch, request, index, candidate = _fix_fixture(db, tmp_path, monkeypatch)
    issue = index["issues"][0]
    monkeypatch.setattr(loop, "run_once", lambda *a: pytest.fail("replayed an unbound request"))
    for unbound in (
        None, INDEX, {**index, "complete": False},
        {**index, "issues": [{**issue, "number": 8}]},
        {**index, "issues": [{**issue, "problem": "b" * 64}]},
        {**index, "issues": [{**issue, "occurrences": []}]},
    ):
        with pytest.raises(ValueError, match="complete issue index"):
            run(db, tmp_path, batch, candidate, issues=unbound, fix=request)
    with pytest.raises(ValueError, match="multiple problems"):
        rules.issue_index({**index, "issues": [issue, {**issue, "number": 8, "problem": "b" * 64}]})
    assert not loop.keys(db, "fix")


@pytest.mark.parametrize("missing", ["receipt", "build", "job"])
def test_fix_requires_the_original_evidence_chain(db, tmp_path, ready, monkeypatch, missing):
    batch, request, index, candidate = _fix_fixture(db, tmp_path, monkeypatch)
    db.execute("DELETE FROM evidence WHERE kind=?", (missing,))
    with pytest.raises(ValueError, match="source receipt|build evidence|failure evidence"):
        run(db, tmp_path, batch, candidate, issues=index, fix=request)
    assert not loop.keys(db, "fix")


@pytest.mark.parametrize(("kind", "error"), [("receipt", "source receipt"), ("finding", "detector")])
def test_self_consistent_records_must_agree_with_the_original_run(db, tmp_path, ready, monkeypatch, kind, error):
    batch, request, index, candidate = _fix_fixture(db, tmp_path, monkeypatch)
    key = loop.keys(db, kind)[0]
    record = loop.read(db, kind, key)
    if kind == "receipt":
        record["review"]["reviewer"] = "different reviewer"
    else:
        record["locations"] = ["different failure"]
    db.execute("DELETE FROM evidence WHERE kind=? AND id=?", (kind, key))
    loop.save(db, kind, key, record)
    with pytest.raises(ValueError, match=error):
        run(db, tmp_path, batch, candidate, issues=index, fix=request)
    assert not loop.keys(db, "fix")


def test_unsupported_framework_cannot_satisfy_positive_fix_assertions(db, tmp_path):
    case = page()["members"][0]
    review = {**case["review"], "framework": "unsupported"}
    with pytest.raises(ValueError, match="unsupported"):
        run(db, tmp_path, {**page(), "members": [{**case, "review": review}]})
    output = answer(case)
    output["rows"] = []
    output["summary"]["counts"]["total"] = 0
    assert not loop._accepted({"review": review, "attempts": [result(case, output)] * 2})


@pytest.mark.parametrize("after", [None, {}, {"agent": "other", "tool": "other"}])
def test_a_claimed_change_without_matching_binding_is_not_a_fix(after):
    case = page()["members"][0]
    output = answer(case)
    output["rows"][0]["after"] = after
    assert not loop._accepted({"review": case["review"], "attempts": [result(case, output)] * 2})


@pytest.mark.parametrize("field", ["comparison_status", "candidate_change", "uncertainty"])
def test_unestablished_changes_cannot_prove_a_fix(field):
    case = page()["members"][0]
    output = answer(case)
    if field == "comparison_status":
        output[field] = "not_established"
    else:
        output["rows"][0][field] = "added" if field == "candidate_change" else {"head": ["not read"]}
    assert not loop._accepted({"review": case["review"], "attempts": [result(case, output)] * 2})


def test_pending_inspections_do_not_starve_later_cases(db, tmp_path):
    batch = loop.seed()
    assert run(db, tmp_path, batch, budget=2)["counts"] == {"unavailable": 2, "queued": 4}
    assert run(db, tmp_path, batch, budget=2)["counts"] == {"unavailable": 4, "queued": 2}


def test_missing_review_receipt_cannot_resume_a_job(db, tmp_path, ready):
    run(db, tmp_path)
    db.execute("DELETE FROM evidence WHERE kind='receipt'")
    with pytest.raises(ValueError, match="receipt"):
        run(db, tmp_path)
