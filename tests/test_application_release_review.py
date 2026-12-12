"""Synthetic observations exercise #830 without evaluating the frozen holdout."""

from __future__ import annotations

import copy
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest


@pytest.fixture
def review(monkeypatch):
    folder = Path(__file__).resolve().parents[1] / "benchmark" / "application-q2"
    monkeypatch.syspath_prepend(str(folder))
    spec = importlib.util.spec_from_file_location("release_review", folder / "release_review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def example(review, sample, n, useful):
    rows = {}
    for i in range(n):
        rows[str(i)] = {
            "execution": "ok", "stderr": "", "traceback": False, "exit_code": 0,
            "answer_id": f"answer-{i}", "presentation_id": f"summary-{i}",
            "repository": f"org/repo{i % 4}", "rows": {"added": 1, "removed": 0, "changed": 0},
        }
    form = review.sheet(sample, rows)
    for i, case in enumerate(form["cases"].values()):
        case.update(level="Q2" if i < useful else "Q1", source_lines="app.py:3",
                    false_complete=False, false_established=False, manual_only=False,
                    qualifying_line=5 if i < useful else None)
    return rows, [{**copy.deepcopy(form), "scorer": name} for name in ("one", "two")]


def test_exact_thresholds_and_lower_disputed_score(review):
    results = {}
    for sample, n, k in (("development", 49, 4), ("holdout", 30, 6)):
        rows, forms = example(review, sample, n, k)
        results[sample] = review.measure(sample, rows, rows, forms)
    report = review.thresholds(results)
    assert report["status"] == "ready_for_owner_review" and report["outreach_authorized"] is False
    assert report["holdout_q2_interval_95"] == pytest.approx([0.077135, 0.385667], abs=0.00001)
    assert review.interval(30, 0)[0] == 0 and review.interval(30, 30)[1] == 1
    forms[0]["cases"]["0"]["level"] = "Q1"
    results["holdout"] = review.measure("holdout", rows, rows, forms)
    assert results["holdout"]["disputed"] == ["0"]
    assert results["holdout"]["q2"] == 5
    assert len(review.thresholds(results)["failures"]) == 2


@pytest.mark.parametrize(("field", "value"), [
    ("manual_only", True), ("false_complete", True), ("false_established", True),
    ("source_lines", ""), ("level", None), ("answer_id", "stale"), ("presentation_id", "stale"),
    ("qualifying_line", False), ("qualifying_line", -1),
])
def test_missing_changed_or_inconsistent_score_never_counts(review, field, value):
    rows, forms = example(review, "development", 1, 1)
    forms[0]["cases"]["0"][field] = value
    with pytest.raises(ValueError):
        review.measure("development", rows, rows, forms)


def test_holdout_precision_noise_execution_and_repeat(review):
    rows, forms = example(review, "holdout", 3, 1)
    forms[0]["cases"]["0"]["qualifying_line"] = 6
    forms[1]["cases"]["2"].update(level="Q0", false_established=True)
    rows["1"]["traceback"] = True
    for row in rows.values():
        row["rows"]["not_established"] = 10
    repeat = copy.deepcopy(rows)
    repeat["0"]["answer_id"] = "different"
    result = review.measure("holdout", rows, repeat, forms)
    assert len(result["failures"]) == 5
    assert result["median_rows"] == 11


def test_missing_scores_duplicate_scorer_and_unaccounted_refusal(review):
    rows, forms = example(review, "development", 1, 1)
    forms[1]["scorer"] = " ONE "
    with pytest.raises(ValueError, match="distinct"):
        review.measure("development", rows, rows, forms)
    with pytest.raises(ValueError):
        review.measure("development", rows, rows, forms[:1])
    row = {**rows["0"], "execution": "refused", "exit_code": 2, "refusal": {}}
    assert not review._execution(row)
    row["refusal"] = {"error": "config_error", "next_action": "review the input"}
    assert review._execution(row)
    row["traceback"] = True
    assert not review._execution(row)


def _write(path, data):
    path.write_text(json.dumps(data))


def test_wheel_and_contract_must_match(review, tmp_path):
    wheel = tmp_path / "agents_shipgate-1.2.3-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("agents_shipgate-1.2.3.dist-info/METADATA", "Name: agents-shipgate\nVersion: 1.2.3\n")
    contract = tmp_path / "contract.json"
    _write(contract, {"cli_version": "1.2.3", "contract_version": "9"})
    manifest = dict(source="PyPI", clean_install=True, version="1.2.3", contract_version="9",
                    contract_sha256=review.digest(contract), wheel_sha256=review.digest(wheel),
                    launcher_sha256="0" * 64, engine_requirement_id="sha256:" + "1" * 64)
    _write(tmp_path / "build.json", manifest)
    assert review._build(tmp_path, wheel) == manifest
    for overrides in ({"wheel_sha256": "0" * 64}, {"source": "checkout"}, {"clean_install": False},
                      {"contract_version": "10"}, {"contract_sha256": "0" * 64}):
        _write(tmp_path / "build.json", {**manifest, **overrides})
        with pytest.raises(ValueError):
            review._build(tmp_path, wheel)


def test_short_repeat_refused_before_grading(review, monkeypatch, tmp_path):
    from datetime import UTC, datetime, timedelta

    stamp = datetime(2020, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(review, "_build", lambda *_: {})
    monkeypatch.setattr(review, "_release_run", lambda *_: ({}, stamp + timedelta(hours=23), stamp))
    with pytest.raises(ValueError, match="24 hours"):
        review.evaluate(tmp_path, None)


def test_snapshot_checks_case_pins_and_complete_index(review, monkeypatch, tmp_path):
    monkeypatch.setattr(review, "HERE", tmp_path)
    monkeypatch.setattr(review, "SAMPLES", {"development": 1})
    pin = {"slug": "case", "repository": "org/repo", "number": 1,
           "merge_base": "a" * 40, "head": "b" * 40}
    corpus = tmp_path / "development.json"
    _write(corpus, {"members": [pin]})
    _write(tmp_path / "run-inputs.json", {"members": [pin], "corpus_sha256": review.digest(corpus)})
    record = {"slug": "case", "status": "ok", "exit_code": 0}
    _write(tmp_path / "runs.json", [record])
    payload = {"comparison_status": "partial", "rows": [],
               "base": {"compared_commit": pin["merge_base"]}, "head": {"compared_commit": pin["head"]}}
    _write(tmp_path / "case.json", payload)
    assert review.snapshot("development", tmp_path)["case"]["answer_id"]
    _write(tmp_path / "case.json", {**payload, "head": payload["base"]})
    with pytest.raises(ValueError, match="pinned"):
        review.snapshot("development", tmp_path)
    _write(tmp_path / "runs.json", [record, record])
    with pytest.raises(ValueError, match="members"):
        review.snapshot("development", tmp_path)


def test_release_checks_the_actual_replay_mode_even_if_receipts_are_rehashed(review, monkeypatch, tmp_path):
    """A custom scope, shorter deadline or different engine can change the answer."""
    from datetime import UTC, datetime

    monkeypatch.setattr(review, "HERE", tmp_path)
    monkeypatch.setattr(review, "SAMPLES", {"development": 1})
    pin = dict(slug="case", repository="org/repo", number=1, merge_base="a" * 40, head="b" * 40)
    corpus = tmp_path / "development.json"
    _write(corpus, {"members": [pin]})
    launcher = tmp_path / "engine"
    launcher.write_text("synthetic")
    review.run._record_replay_inputs(tmp_path, corpus_bytes=corpus.read_bytes(), members=[pin],
                                     engine=[str(launcher)], jobs=1, fetch=False)
    inputs = tmp_path / "run-inputs.json"
    receipt = review.read(inputs)
    build = dict(launcher_sha256=review.digest(launcher), version="1.3.0", engine_requirement_id="same")
    engine = dict(package="agents-shipgate", version="1.3.0", engine_requirement_id="same")
    records = [dict(slug="case", status="ok", exit_code=0, traceback=False)]
    index = tmp_path / "runs.json"
    _write(index, records)
    _write(tmp_path / "case.json", dict(comparison_status="partial", rows=[], engine=engine,
           base={"compared_commit": pin["merge_base"]}, head={"compared_commit": pin["head"]}))
    (tmp_path / "case.err").write_text("")

    def release(**changes):
        _write(inputs, {**receipt, **changes})
        _write(tmp_path / "completed.json", dict(
            finished_at_utc=datetime.now(UTC).isoformat(), inputs_sha256=review.digest(inputs),
            runs_sha256=review.digest(index), files=review.run._output_hashes(tmp_path, records),
        ))
        return review._release_run("development", tmp_path, build)

    assert release()[0]["case"]["execution"] == "ok"
    for change in ({"timeout_seconds": 3}, {"agent_mode": False}, {"schema": "unknown"},
                   {"engine_argv": [str(launcher), "--scope", "smaller"]},
                   {"diff_argv_template": ["diff", "--json"]}):
        with pytest.raises(ValueError, match="replay mode"):
            release(**change)
