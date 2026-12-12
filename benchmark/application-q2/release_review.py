"""Prepare independent score sheets and calculate the #830 application measurements.

Never runs an engine, chooses a release, contacts a participant or authorizes
outreach. Build provenance, scorer independence and source readings require
human verification. Use only the development sheet before the release event.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import run
import summarize

HERE = Path(__file__).resolve().parent
SAMPLES = {"development": 49, "holdout": 30}
LEVELS = ("irrelevant", "Q0", "Q1", "Q2")
FIELDS = ("slug", "repository", "number", "merge_base", "head")


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _check(key not in result, f"duplicate key {key}")
        result[key] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _answer(folder, member, record):
    slug = member["slug"]
    stderr = (folder / f"{slug}.err")
    status = record["status"]
    payload = None
    if status == "ok":
        path = folder / f"{slug}.json"
        invalid = run._invalid_answer_reason(path.read_text(encoding="utf-8"), member)
        _check(record["exit_code"] == 0 and not invalid, f"{slug} invalid success: {invalid}")
        payload = read(path)
    summary = summarize.summarize_member(record, payload)
    return {**summary, "repository": member["repository"], "execution": status,
            "engine": (payload or {}).get("engine"), "exit_code": record["exit_code"],
            "traceback": record.get("traceback"), "refusal": record.get("refusal"),
            "stderr": stderr.read_text(encoding="utf-8") if stderr.is_file() else None}


def snapshot(sample, folder):
    corpus = HERE / f"{sample}.json"
    members = run._validated_members(read(corpus))
    receipt = read(folder / "run-inputs.json")
    records = read(folder / "runs.json")
    pins = [{key: member.get(key) for key in FIELDS} for member in members]
    _check(receipt["corpus_sha256"] == digest(corpus) and receipt["members"] == pins,
           f"{sample} receipt does not match frozen inputs")
    _check(len(members) == SAMPLES[sample] and
           [item["slug"] for item in records] == [m["slug"] for m in members],
           f"{sample} run members differ from the corpus")
    return {m["slug"]: _answer(folder, m, r) for m, r in zip(members, records, strict=True)}


def sheet(sample, answers):
    return {
        "sample": sample, "scorer": None,
        "cases": {slug: {
            "answer_id": row["answer_id"], "presentation_id": row["presentation_id"],
            "execution": row["execution"], "level": None, "source_lines": None,
            "false_complete": None, "false_established": None, "manual_only": None,
            "qualifying_line": None,
        } for slug, row in answers.items()},
    }


def _tail(n, k, p):
    return sum(math.comb(n, j) * p**j * (1 - p)**(n - j) for j in range(k, n + 1))


def _quantile(n, k, target):
    low, high = 0.0, 1.0
    for _ in range(60):
        mid = (low + high) / 2
        if _tail(n, k, mid) < target:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def interval(n, k):
    """Equal-tailed exact 95% Clopper-Pearson interval."""
    return [0.0 if k == 0 else _quantile(n, k, 0.025),
            1.0 if k == n else _quantile(n, k + 1, 0.975)]


def _identity(row):
    return row["answer_id"], row["presentation_id"], row["execution"]


def _validate_score(slug, row, score):
    _check(_identity(score) == _identity(row), f"{slug} stale score")
    _check(score["level"] in LEVELS and isinstance(score["source_lines"], str)
           and score["source_lines"].strip(), f"{slug} incomplete reading")
    for key in ("false_complete", "false_established", "manual_only"):
        _check(type(score[key]) is bool, f"{slug} missing {key}")
    if score["level"] in ("Q1", "Q2"):
        stated = sum(row["rows"][kind] for kind in ("added", "changed", "removed"))
        _check(stated > 0 and row["execution"] == "ok" and not any(
            score[key] for key in ("false_complete", "false_established", "manual_only")
        ), f"{slug} inconsistent level")
    if score["level"] == "Q2":
        _check(type(score["qualifying_line"]) is int and score["qualifying_line"] > 0,
               f"{slug} no line for Q2")


def _execution(row):
    stderr = row["stderr"]
    if row["traceback"] is not False or stderr is None or "Traceback (most recent call last)" in stderr:
        return False
    if row["execution"] == "ok":
        return row["exit_code"] == 0
    if row["execution"] != "refused" or row["exit_code"] not in (2, 3, 4, 5):
        return False
    refusal = row["refusal"]
    return isinstance(refusal, dict) and all(
        isinstance(refusal.get(k), str) and refusal[k].strip() for k in ("error", "next_action")
    )


def _scorers(sample, answers, sheets):
    names = set()
    for form in sheets:
        _check(form["sample"] == sample and set(form["cases"]) == set(answers),
               f"{sample} invalid membership")
        name = form["scorer"]
        _check(isinstance(name, str) and name.strip(), f"{sample} missing scorer")
        names.add(name.strip().casefold())
    _check(len(sheets) == len(names) == 2, f"{sample} needs two distinct scorers")


def _case_limits(sample, slug, row, repeat, votes):
    reasons = []
    if sample == "holdout" and (not _execution(row) or not _execution(repeat)):
        reasons.append("unaccounted execution")
    if (row["answer_id"], row["execution"]) != (repeat["answer_id"], repeat["execution"]):
        reasons.append("changed answer")
    if row["execution"] == "refused" and row["refusal"] != repeat["refusal"]:
        reasons.append("changed refusal")
    if any(v["false_complete"] for v in votes):
        reasons.append("false complete")
    if sample == "holdout" and any(v["false_established"] for v in votes):
        reasons.append("false established row")
    if all(v["level"] == "Q2" for v in votes) and any(v["qualifying_line"] > 5 for v in votes):
        reasons.append("qualifying row after line five")
    return [f"{slug}: {reason}" for reason in reasons]


def measure(sample, answers, repeat, sheets):
    _scorers(sample, answers, sheets)
    failures, q1, q2, disputed = [], [], [], []
    for slug, row in answers.items():
        votes = [form["cases"][slug] for form in sheets]
        for score in votes:
            _validate_score(slug, row, score)
        levels = [LEVELS.index(score["level"]) for score in votes]
        if min(levels) != max(levels):
            disputed.append(slug)
        if min(levels) >= 2:
            q1.append(slug)
        if min(levels) == 3:
            q2.append(slug)
        failures.extend(_case_limits(sample, slug, row, repeat[slug], votes))
    median = statistics.median(sum(row["rows"].values()) for row in answers.values())
    if median > 10:
        failures.append(f"{sample} median rows exceeds ten")
    return {"n": len(answers), "q1": len(q1), "q2": len(q2), "q2_cases": q2,
            "execution_gaps": [slug for slug, row in answers.items() if not _execution(row)],
            "q2_repositories": len({answers[s]["repository"] for s in q2}),
            "median_rows": median, "disputed": disputed, "failures": failures,
            "readings_in_dispute": {slug: [
                {"scorer": form["scorer"], "level": form["cases"][slug]["level"],
                 "source_lines": form["cases"][slug]["source_lines"]} for form in sheets
            ] for slug in disputed}}


def _time(value):
    timestamp = datetime.fromisoformat(value)
    _check(timestamp.tzinfo is not None and timestamp <= datetime.now(UTC),
           "timestamps must be dated observations")
    return timestamp


def _check_replay_mode(receipt):
    """Keep the release on the registered command with its original time budget."""
    argv = receipt["engine_argv"]
    _check(receipt["schema"] == "shipgate.application_replay_inputs/v1"
           and receipt["timeout_seconds"] == run.DIFF_TIMEOUT_SECONDS
           and receipt["agent_mode"] is True
           and isinstance(argv, list) and len(argv) == 1
           and isinstance(argv[0], str) and bool(argv[0].strip())
           and receipt["diff_argv_template"] == [
               "diff", "--application", "--base", "<merge_base>", "--head", "<head>", "--json",
           ], "unexpected application replay mode")


def _release_run(sample, folder, build):
    receipt = read(folder / "run-inputs.json")
    _check_replay_mode(receipt)
    end = read(folder / "completed.json")
    _check(end["inputs_sha256"] == digest(folder / "run-inputs.json"), "run inputs changed")
    _check(end["runs_sha256"] == digest(folder / "runs.json"), "run index changed")
    _check(receipt["engine_launcher_sha256"] == build["launcher_sha256"], "engine launcher changed")
    start, finish = _time(receipt["started_at_utc"]), _time(end["finished_at_utc"])
    _check(start <= finish, "invalid replay chronology")
    answers = snapshot(sample, folder)
    _check(end["files"] == run._output_hashes(folder, read(folder / "runs.json")), "run artifacts changed")
    for slug, row in answers.items():
        if row["execution"] == "ok":
            engine = row["engine"]
            _check(engine["package"] == "agents-shipgate" and engine["version"] == build["version"]
                   and engine["engine_requirement_id"] == build["engine_requirement_id"],
                   f"{slug} unbound engine")
    return answers, start, finish


def thresholds(results):
    holdout = results["holdout"]
    failures = [reason for sample in results.values() for reason in sample["failures"]]
    if holdout["q2"] < 6 or holdout["q2_repositories"] < 4:
        failures.append("holdout requires six Q2 cases across four repositories")
    if holdout["q2"] + results["development"]["q2"] < 10:
        failures.append("ten Q2 cases required across both samples")
    return {"status": "shortfall" if failures else "ready_for_owner_review",
            "outreach_authorized": False, "samples": results, "failures": failures,
            "holdout_q2_interval_95": interval(holdout["n"], holdout["q2"])}


def _build(root, wheel):
    sys.path.insert(0, str(HERE.parents[1] / "scripts"))
    try:
        from _release_support import inspect_wheel
    finally:
        sys.path.pop(0)

    _, version, sha = inspect_wheel(wheel)
    build = read(root / "build.json")
    contract = read(root / "contract.json")
    _check(build["source"] == "PyPI" and build["clean_install"] is True
           and build["wheel_sha256"] == sha and build["version"] == version
           and contract["cli_version"] == version
           and isinstance(build["contract_version"], str) and build["contract_version"].isdigit()
           and contract["contract_version"] == build["contract_version"]
           and digest(root / "contract.json") == build["contract_sha256"]
           and re.fullmatch("[0-9a-f]{64}", build["launcher_sha256"])
           and re.fullmatch("sha256:[0-9a-f]{64}", build["engine_requirement_id"]),
           "missing released wheel evidence")
    return build


def evaluate(root, wheel):
    build = _build(root, wheel)
    results = {}
    for sample in SAMPLES:
        base = root / sample
        first, _, finished = _release_run(sample, base / "first", build)
        repeat, started, _ = _release_run(sample, base / "repeat", build)
        _check(started - finished >= timedelta(hours=24), f"{sample} repeat before 24 hours")
        results[sample] = measure(sample, first, repeat, [read(base / f"{n}.json") for n in ("a", "b")])
    return {**thresholds(results), "build": build}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    prepare = commands.add_parser("sheet")
    prepare.add_argument("sample", choices=SAMPLES)
    prepare.add_argument("folder", type=Path)
    check = commands.add_parser("evaluate")
    check.add_argument("root", type=Path)
    check.add_argument("wheel", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "sheet":
            result = sheet(args.sample, snapshot(args.sample, args.folder))
        else:
            result = evaluate(args.root, args.wheel)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as exc:
        result = {"status": "incomplete", "outreach_authorized": False, "error": str(exc)}
    print(json.dumps(result, indent=2))
    return 1 if result.get("status") in {"incomplete", "shortfall"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
