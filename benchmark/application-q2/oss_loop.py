"""Replay a bounded queue of source-reviewed application PRs offline (#1169)."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MAX_FILES = 200
MAX_SOURCE_BYTES = 2_000_000
MAX_PAGE = 100
MAX_TIMEOUT = 900


def sibling(name):
    spec = importlib.util.spec_from_file_location(f"q2_{name}", HERE / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = sibling("oss_findings")
runner = sibling("run")
scoring = sibling("summarize")
lines = sibling("changed_lines")
digest = rules.digest


def now():
    return datetime.now(UTC).isoformat()


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON fields")
    return fields


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_unique)


def save(db, kind, key, record):
    """Append immutable receipts. Each completed pair survives the next interruption."""
    checksum = digest([kind, key, record])
    db.execute("INSERT OR IGNORE INTO evidence VALUES (?, ?, ?, ?)",
               (kind, key, json.dumps(record, allow_nan=False), checksum))
    if read(db, kind, key) != record:
        raise ValueError(f"existing {kind} evidence differs for {key}")
    return checksum


def read(db, kind, key):
    row = db.execute("SELECT body, checksum FROM evidence WHERE kind=? AND id=?", (kind, key)).fetchone()
    if row is None:
        return None
    record = json.loads(row[0], object_pairs_hook=_unique)
    if digest([kind, key, record]) != row[1]:
        raise ValueError(f"{kind} evidence checksum mismatch")
    return record


def keys(db, kind):
    return [row[0] for row in db.execute("SELECT id FROM evidence WHERE kind=? ORDER BY rowid", (kind,))]


def _env():
    # No credential, user Python path or Git configuration inherited by a replay.
    return {
        "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "",
        "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "core.fsmonitor", "GIT_CONFIG_VALUE_0": "false",
        "GIT_CONFIG_KEY_1": "core.hooksPath", "GIT_CONFIG_VALUE_1": os.devnull,
        "AGENTS_SHIPGATE_AGENT_MODE": "1", "AGENTS_SHIPGATE_PYTHON": sys.executable,
    }


def git(repo, *args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], cwd=repo, env=_env(),
        stderr=subprocess.DEVNULL, timeout=60,
    )


def _check_wheel(path):
    from importlib.metadata import distribution

    dist = distribution("agents-shipgate")
    installed = Path(dist.locate_file("agents_shipgate")).resolve()
    with ZipFile(path) as wheel:
        names = {n for n in wheel.namelist() if n.startswith("agents_shipgate/") and not n.endswith("/")}
        local = {"agents_shipgate/" + f.relative_to(installed).as_posix()
                 for f in installed.rglob("*") if f.is_file() and "__pycache__" not in f.parts}
        if not names or names != local:
            raise ValueError("wheel package differs from installed files")
        if any(wheel.read(name) != Path(dist.locate_file(name)).read_bytes() for name in names):
            raise ValueError("wheel package differs from installed bytes")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def engine(wheel, timeout, source=ROOT):
    """Measure the trusted interpreter and engine, independently of the target clone."""
    inspect = (
        "import json,sys;"
        "sys.path.insert(0, sys.argv[1]) if sys.argv[1] else None;"
        "from agents_shipgate.core.verification_identity import build_engine_requirement;"
        "print(build_engine_requirement(plugins_enabled=False).model_dump_json())"
    )
    prefix = [sys.executable, "-I"]
    source = source.resolve()
    src = "" if wheel else str(source / "src")
    requirement = json.loads(subprocess.check_output(
        [*prefix, "-c", inspect, src], env=_env(), cwd=ROOT, timeout=60,
    ))
    if wheel:
        origin = {"mode": "wheel", "wheel_sha256": _check_wheel(wheel)}
        argv = [*prefix, "-m", "agents_shipgate"]
    else:
        launcher = source / "shipgate"
        archive = not (source / ".git").exists()
        origin = {
            "mode": "source_archive" if archive else "source",
            "commit": None if archive else git(source, "rev-parse", "HEAD").decode().strip(),
            "launcher_sha256": hashlib.sha256(launcher.read_bytes()).hexdigest(),
            "modified": None if archive else bool(git(source, "status", "--porcelain", "--", "src", "shipgate", "pyproject.toml")),
        }
        argv = [*prefix, str(launcher)]
    return {**origin, "identity": requirement, "argv": argv, "timeout": timeout,
            "platform": platform.platform(), "processors": os.cpu_count(), "workers": 1}


def _source(repo, ref, path):
    if path.startswith("/") or ".." in path.split("/") or not path.endswith(".py"):
        raise ValueError("expected a repository-relative Python source")
    blob = f"{ref}:{path}"
    if int(git(repo, "cat-file", "-s", blob)) > MAX_SOURCE_BYTES:
        raise ValueError("source exceeds byte bound")
    return git(repo, "cat-file", "blob", blob)


def _test_path(path):
    name = Path(path).name
    return ({"test", "tests"} & set(Path(path).parts) or name.startswith("test_")
            or name.endswith("_test.py") or name in ("conftest.py", "tests.py", "test.py"))


def _bounded_paths(repo, base, head):
    # Read modes and object IDs without materialising a patch. Even a deleted
    # file with no head-side source can otherwise exceed the byte limit.
    fields = git(repo, *lines._DIFF, "--raw", "--no-abbrev", "-z", base, head, "--", "*.py").split(b"\0")[:-1]
    if len(fields) > 2 * MAX_FILES:
        raise ValueError("changed Python path limit exceeded")
    for header, raw in zip(fields[::2], fields[1::2], strict=True):
        path = raw.decode()
        if _test_path(path):
            continue
        before, after, base_blob, head_blob, _ = header.removeprefix(b":").split()
        for mode, blob in ((before, base_blob), (after, head_blob)):
            if mode == b"000000":
                continue
            if mode not in (b"100644", b"100755") or int(git(repo, "cat-file", "-s", blob)) > MAX_SOURCE_BYTES:
                raise ValueError("unreadable or oversized Python source")
        yield path


def _markers(repo, case):
    base, head = case["merge_base"], case["head"]
    if git(repo, "merge-base", base, head).decode().strip() != base:
        raise ValueError("merge base is not an ancestor of the head")
    markers = []
    for path in _bounded_paths(repo, base, head):
        patch = git(repo, *lines._DIFF, "--text", "--unified=0", base, head, "--", f":(literal){path}")
        for side, ref, changed in zip(("base", "head"), (base, head), lines._changed_lines(patch), strict=True):
            if changed:
                for marker in lines._markers(_source(repo, ref, path), changed):
                    markers.append({"side": side, "path": path, **marker})
    return markers


def _citations(repo, case, review):
    links = []
    for location in review["sources"]:
        ref = case[location["side"]]
        path, line = location["path"], location["line"]
        content = _source(repo, ref, path).splitlines()
        if not 1 <= line <= len(content):
            raise ValueError("source expectation references a missing line")
        links.append(f"https://github.com/{case['repository']}/blob/{ref}/{quote(path)}#L{line}")
    return links


def inspect_case(case, repo):
    review = case.get("review")
    if not (repo / ".git").is_dir() or not case["merge_base"] or not case["head"]:
        return {"status": "unavailable", "reason": "clone or full pin unavailable"}
    try:
        markers = _markers(repo, case)
        links = _citations(repo, case, review) if review else []
    except (OSError, ValueError, SyntaxError, RecursionError, subprocess.SubprocessError) as exc:
        return {"status": "unavailable", "reason": f"source inspection failed ({type(exc).__name__})"}
    if not review:
        return {"status": "needs_source_review", "markers": markers}
    if review["framework"] == "irrelevant":
        return {"status": "irrelevant", "reason": review["scope"], "sources": links}
    if not markers and review["framework"] != "unsupported":
        return {"status": "needs_adjudication", "reason": "no changed SDK or ADK marker", "sources": links}
    return {"status": "ready", "markers": markers, "sources": links}


def _validate_expectations(framework, changes):
    if not isinstance(changes, list):
        raise ValueError("expected a list of source changes")
    if framework in ("unsupported", "irrelevant"):
        if changes:
            raise ValueError("unsupported and irrelevant cases cannot assert binding changes")
        return
    if not changes:
        raise ValueError("missing expected changes")
    for change in changes:
        if not all(isinstance(change[k], str) and change[k].strip() for k in ("agent", "tool")):
            raise ValueError("missing source expectation identity")
        if change["change"] not in ("added", "removed", "changed", "no_removal"):
            raise ValueError("invalid source expectation")
        if "in_summary" in change and type(change["in_summary"]) is not bool:
            raise ValueError("invalid summary expectation")


def _validate_review(review):
    required = {"framework", "scope", "unknowns", "reviewer", "level", "sources", "expected_changes", "trigger"}
    if set(review) != required or review["level"] not in ("agent_reviewed", "human_reviewed"):
        raise ValueError("invalid source review")
    if not all(isinstance(review[k], str) and review[k].strip() for k in required - {"sources", "expected_changes"}):
        raise ValueError("missing reviewer, scope, trigger or unknowns")
    if review["framework"] not in ("google_adk", "openai_agents_sdk", "unsupported", "irrelevant"):
        raise ValueError("unknown framework")
    if not isinstance(review["sources"], list) or not review["sources"]:
        raise ValueError("missing source evidence")
    for site in review["sources"]:
        if not isinstance(site["path"], str) or not site["path"].strip():
            raise ValueError("invalid source path")
        if site["side"] not in ("head", "merge_base") or type(site["line"]) is not int or site["line"] < 1:
            raise ValueError("invalid source evidence")
    _validate_expectations(review["framework"], review["expected_changes"])


def _holdout():
    frozen = load(HERE / "holdout.json")["members"]
    return {(m["repository"].casefold(), m["number"]) for m in frozen} | {
        m["head"] for m in frozen if m["head"]
    }


def _case(member, holdout):
    if type(member["number"]) is not int or member["number"] < 1:
        raise ValueError("invalid PR number")
    repo = member["repository"].casefold()
    if (repo, member["number"]) in holdout or any(member.get(k) in holdout for k in ("merge_base", "head")):
        raise ValueError("frozen holdout members cannot enter the development queue")
    if member.get("review") is not None:
        _validate_review(member["review"])
    return {key: member.get(key) for key in ("repository", "number", "merge_base", "head", "review")}


def case_id(case):
    return digest([case["repository"].casefold(), case["number"], case["merge_base"], case["head"]])


def enqueue(db, page, holdout):
    if len(page["members"]) > MAX_PAGE or type(page["complete"]) is not bool:
        raise ValueError("invalid discovery page or page bound exceeded")
    if not page["query"] or not page["retrieved_at"] or (page["next_cursor"] and page["complete"]):
        raise ValueError("missing or contradictory discovery metadata")
    cases = [_case(m, holdout) for m in runner._validated_members(page)]
    for case in cases:
        key = case_id(case)
        old = read(db, "case", key)
        if old and case["review"] is not None:
            previous = old["review"] or read(db, "review", key)
            if previous is not None and previous != case["review"]:
                raise ValueError("source expectations for a revision are immutable")
            if previous is None:
                save(db, "review", key, case["review"])
        elif not old:
            save(db, "case", key, case)
    save(db, "page", digest(page), page)


def _queue(db, holdout):
    """Recheck all revisions before inspecting any. A database can predate frozen pins."""
    cases = {}
    for key in keys(db, "case"):
        case = read(db, "case", key)
        runner._validated_members({"members": [{**case, "slug": key}]})
        if case_id(case) != key:
            raise ValueError("stored case does not match its identity")
        late = read(db, "review", key)
        if late is not None:
            if case["review"] is not None and late != case["review"]:
                raise ValueError("conflicting source reviews")
            case["review"] = late
        cases[key] = _case(case, holdout)
    return cases


def _invalid(answer):
    if type(answer["summary"]["counts"]["total"]) is not int:
        return "summary counts are malformed"
    for finding in answer["summary"].get("findings", []):
        if not isinstance(finding["agent"], str) or not isinstance(finding["tools"], list):
            return "summary finding is malformed"
        if any(not isinstance(tool["tool"], str) for tool in finding["tools"]):
            return "summary tool is malformed"
    if any(not isinstance(row[name], str) for row in answer["rows"] for name in ("agent", "tool")):
        return "row identity is malformed"
    return None


def classify(result, case, build):
    if result.returncode != 0:
        if result.returncode == 1 and "Traceback (most recent call last)" in result.stderr:
            return {"status": "crash", "reason": "uncaught exception"}
        return {"status": "refused" if result.returncode > 0 else "resource_failure"}
    try:
        reason = runner._invalid_answer_reason(result.stdout, case)
        if reason:
            return {"status": "invalid_output", "reason": reason}
        answer = json.loads(result.stdout, object_pairs_hook=_unique)
        if answer["engine"] != build["identity"]:
            return {"status": "engine_mismatch"}
        if reason := _invalid(answer):
            return {"status": "invalid_output", "reason": reason}
        return {
            "status": "ok", "answer_id": scoring.answer_id(answer),
            "presentation_id": scoring.presentation_id(answer),
            "comparison_status": answer["comparison_status"],
        }
    except (ValueError, KeyError, TypeError, RecursionError):
        return {"status": "invalid_output", "reason": "missing or malformed evidence"}


def run_once(command, repo, case, build):
    started = time.monotonic()
    try:
        result = subprocess.run(command, cwd=repo, env=_env(), timeout=build["timeout"],
                                capture_output=True, encoding="utf-8")
        output = {"stdout": result.stdout, "stderr": result.stderr, "exit": result.returncode,
                  **classify(result, case, build)}
    except subprocess.TimeoutExpired as exc:
        output = {"status": "timeout", "stdout": (exc.stdout or b"").decode(errors="replace"),
                  "stderr": (exc.stderr or b"").decode(errors="replace")}
    except (OSError, UnicodeError) as exc:
        output = {"status": "unavailable", "reason": type(exc).__name__}
    return {**output, "finished_at": now(), "seconds": round(time.monotonic() - started, 3)}


def replay(case, repo, build):
    command = [*build["argv"], "diff", "--application", "--base", case["merge_base"],
               "--head", case["head"], "--json"]
    attempts = [run_once(command, repo, case, build)]
    if attempts[0]["status"] in {"ok", "invalid_output", "crash"}:
        attempts.append(run_once(command, repo, case, build))
    statuses = {a["status"] for a in attempts}
    return {"command": command, "attempts": attempts,
            "status": attempts[0]["status"] if len(statuses) == 1 else "unstable"}


def seed():
    frozen = {m["slug"]: m for m in load(HERE / "development.json")["members"]}
    page = load(HERE / "oss-seed.json")
    for member in page["members"]:
        expected = frozen[member["slug"]]
        if any(member[k] != expected[k] for k in ("repository", "number", "merge_base", "head")):
            raise ValueError("seed does not match development pins")
    return page


def _stored_job(db, key, case, build_id):
    """Require the review, source receipt, build and saved job to describe one run."""
    job_key = digest([key, build_id])
    job = read(db, "job", job_key)
    if job is None:
        return None
    receipt = read(db, "receipt", job_key)
    expected = {"case_id": key, "build_id": build_id, "review": case["review"], "status": "ready"}
    if not receipt or set(receipt) != {*expected, "markers", "sources"}:
        raise ValueError("missing or incomplete source receipt")
    if not case["review"] or any(receipt[k] != v for k, v in expected.items()):
        raise ValueError("missing or mismatched source receipt")
    if any(job.get(k) != v for k, v in receipt.items() if k != "status"):
        raise ValueError("job differs from source receipt")
    if digest(read(db, "build", build_id)) != build_id:
        raise ValueError("missing or mismatched build evidence")
    return job


def _one(db, key, case, clones, build, budget, retry):
    build_id = digest(build)
    job_key = digest([key, build_id])
    if existing := _stored_job(db, key, case, build_id):
        return existing, False
    inspection_key = digest([key, build_id, case["review"]])
    if prior := read(db, "retry_inspection", inspection_key) or read(db, "inspection", inspection_key):
        if prior["status"] != "unavailable" or not retry:
            return prior, False
    if budget <= 0:
        return {"status": "queued", "reason": "budget exhausted"}, False
    repo = runner.clone_dir(clones, case["repository"])
    inspection = inspect_case(case, repo)
    if inspection["status"] != "ready":
        with db:
            record = {"case_id": key, **inspection}
            if prior and inspection["status"] == "unavailable":
                save(db, "retry", digest([inspection_key, record]), record)
            else:
                save(db, "retry_inspection" if prior else "inspection", inspection_key, record)
        return record, True
    receipt = {"case_id": key, "build_id": build_id, "review": case["review"], **inspection}
    with db:
        save(db, "receipt", job_key, receipt)
    result = {**receipt, **replay(case, repo, build)}
    with db:
        save(db, "job", job_key, result)
    return result, True


def _original_finding(db, request, index, cases):
    if request["repository"] != rules.TARGET or not runner._SHA.fullmatch(request["commit"]):
        raise ValueError("invalid fix target")
    if type(request["issue"]) is not int or request["issue"] < 1:
        raise ValueError("invalid issue")
    original = read(db, "finding", request["occurrence"])
    if not original or not original["mechanical"] or original["occurrence"] != request["occurrence"]:
        raise ValueError("automatic resolution requires a recorded mechanical failure")
    issue = (index or {}).get(original["problem"])
    if not issue or issue["number"] != request["issue"] or request["occurrence"] not in issue["occurrences"]:
        raise ValueError("a complete issue index must link this issue to the original occurrence")
    key, build_id = original["case_id"], original["build_id"]
    if key not in cases:
        raise ValueError("missing original case")
    prior = _stored_job(db, key, cases[key], build_id)
    evidence = digest(["job", digest([key, build_id]), prior])
    if not prior or evidence != original["evidence_sha256"]:
        raise ValueError("original failure evidence absent or inconsistent")
    if original not in rules.occurrences(prior, evidence):
        raise ValueError("the current detector cannot confirm the original occurrence")
    return original


def _fix_cases(db, request, index, cases):
    original = _original_finding(db, request, index, cases)
    if not isinstance(request["neighbors"], list) or not request["neighbors"]:
        raise ValueError("at least one neighboring case is required")
    selected = [original["case_id"], request["minimal"], *request["neighbors"]]
    if not set(selected) <= set(cases):
        raise ValueError("unknown fix case")
    pins = {(cases[key]["merge_base"], cases[key]["head"]) for key in selected}
    if len(pins) != len(selected) or any(not base or not head for base, head in pins):
        raise ValueError("original, reproducer and neighbors require distinct complete source pins")
    return selected


def _fix(db, request, build, results, selected):
    status = "fixed_pending_replay"
    if build["mode"] == "source" and build["commit"] == request["commit"] and build["modified"] is False:
        jobs = [results[key] for key in selected]
        if all(item["status"] == "ok" for item in jobs):
            status = "resolved" if all(_accepted(item) for item in jobs) else "unresolved"
        elif any(item["status"] in ("crash", "invalid_output") for item in jobs):
            status = "unresolved"
    record = {"request": request, "build_id": digest(build), "status": status}
    with db:
        save(db, "fix", digest(record), record)
    return record


def _accepted(job):
    return (
        len(job["attempts"]) == 2
        and all(a["status"] == "ok" for a in job["attempts"])
        and rules.positive_replay(job["attempts"], job["review"])
        and not rules.detect(job["attempts"], job["review"])
    )


def _summary(db, key, result):
    case = read(db, "case", key)
    return {
        **{k: case[k] for k in ("repository", "number", "merge_base", "head")},
        "status": result["status"], "reason": result.get("reason"),
        "sources": result.get("sources", []),
        "attempts": [{k: v for k, v in a.items() if k not in ("stdout", "stderr")}
                     for a in result.get("attempts", [])],
    }


def _actions(db, job, index, planned):
    evidence = digest(["job", digest([job["case_id"], job["build_id"]]), job])
    for finding in rules.occurrences(job, evidence):
        item = rules.plan(finding, index)
        if item["action"] == "would_create":
            if finding["problem"] in planned:
                item["action"] = "grouped"
            planned.add(finding["problem"])
        with db:
            save(db, "finding", finding["occurrence"], finding)
            save(db, "outbox", digest(item), item)
        yield item


def coordinate(db, page, clones, build, budget, issues=None, fix=None, retry=False):
    """Commit at job boundaries. The CLI holds an exclusive writer lease throughout."""
    index = rules.issue_index(issues)
    holdout = _holdout()
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS evidence (kind TEXT, id TEXT, body TEXT, checksum TEXT, "
                   "PRIMARY KEY (kind,id))")
        enqueue(db, page, holdout)
        cases = _queue(db, holdout)
        selected = _fix_cases(db, fix, index, cases) if fix is not None else None
        save(db, "build", digest(build), build)
    results, outbox, planned = {}, [], set()
    for key, case in cases.items():
        job, spent = _one(db, key, case, clones, build, budget, retry)
        budget -= int(spent)
        results[key] = job
        if "attempts" in job:
            outbox.extend(_actions(db, job, index, planned))
    statuses = Counter(item["status"] for item in results.values())
    return {
        "publish": False, "development_only": True, "build_id": digest(build),
        "search_complete": page["complete"], "next_cursor": page["next_cursor"],
        "counts": dict(statuses), "outbox": outbox,
        "cases": {key: _summary(db, key, result) for key, result in results.items()},
        "fix": _fix(db, fix, build, results, selected) if selected else None,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--clones", type=Path, required=True)
    parser.add_argument("--page", type=Path, help="A rolling discovery page. Default is the six-case pilot.")
    parser.add_argument("--issues", type=Path, help="Local issue marker index, including closed issues.")
    parser.add_argument("--fix", type=Path, help="Check a local mechanical fix plan.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--source", type=Path, default=ROOT, help="Trusted source checkout or archive.")
    mode.add_argument("--wheel", type=Path, help="Require this exact installed wheel instead of source.")
    parser.add_argument("--budget", type=int, default=6, help="Maximum new case inspections this invocation.")
    parser.add_argument("--retry-unavailable", action="store_true", help="Retry missing clone or pin inspections.")
    parser.add_argument("--timeout", type=int, default=MAX_TIMEOUT)
    args = parser.parse_args(argv)
    if not 0 <= args.budget <= MAX_PAGE or not 1 <= args.timeout <= MAX_TIMEOUT:
        parser.error("budget must be 0–100 and timeout must be 1–900 seconds")
    try:
        page = load(args.page) if args.page else seed()
        build = engine(args.wheel, args.timeout, args.source)
        with closing(sqlite3.connect(args.db, timeout=0)) as db:
            db.execute("PRAGMA locking_mode=EXCLUSIVE")
            db.execute("BEGIN EXCLUSIVE")
            report = coordinate(db, page, args.clones, build, args.budget,
                                load(args.issues) if args.issues else None,
                                load(args.fix) if args.fix else None, retry=args.retry_unavailable)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.error(f"development replay refused ({type(exc).__name__}): {exc}")
    print(json.dumps(report, indent=2))
    return int(not report["search_complete"] or set(report["counts"]) != {"ok"} or bool(report["outbox"])
               or bool(report["fix"] and report["fix"]["status"] != "resolved"))


if __name__ == "__main__":
    raise SystemExit(main())
