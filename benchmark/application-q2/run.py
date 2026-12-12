"""Run one engine's ``diff --application`` over an application review corpus.

Usage:
    python benchmark/application-q2/run.py --engine ./shipgate \
        --corpus benchmark/application-q2/development.json \
        --clones ~/.cache/shipgate-q2/repos --out ~/.cache/shipgate-q2/out-<build> \
        [--fetch] [--jobs 4]

Clones are full-object, one per repository (``<owner>__<repo>``), and each
member's pins are kept under ``refs/q2/<slug>/base`` and ``refs/q2/<slug>/head``
so garbage collection cannot drop a head no branch reaches. ``--fetch`` is the
only step that touches the network: it clones a missing repository and fetches
a member's pins when they are not already complete. Every other git call runs
with lazy fetching disabled, and the diff itself never fetches: each run is
``diff --application --base <merge base> --head <head> --json`` in the clone's
root with no ``--scope``, so the scope is derived from the change, as it is for
a new user.

Per member it writes ``<slug>.json`` (the engine's stdout, only when it exits
0), ``<slug>.err`` (its stderr tail) and a row in ``runs.json``: ``status`` is
``ok``, ``invalid_output`` (stdout failed the comparison or pin checks),
``refused`` (the engine exited non-zero, e.g. ``objects_missing``), ``timeout``
or ``unavailable`` (a pin could not be obtained), with the exit code, seconds
and reason. Outputs a member already had in ``--out``, and the
previous ``runs.json``, are removed first, so a stale answer can never stand in
for this run's, and a run that stops early leaves no ``runs.json`` for
``summarize.py`` to read. The exit code is 0 only when every member answered
with ``ok``.

Use ``--retain-run`` with an empty output directory to retain one replay.
It writes ``run-inputs.json`` before running any member. The input receipt
remains available if the run stops early, and later runs refuse that directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

DIFF_TIMEOUT_SECONDS = 900
NETWORK_TIMEOUT_SECONDS = 600
#: Never prompt for credentials (a deleted or private repository would block on
#: a terminal prompt) and never fetch lazily while probing.
_GIT_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
_SHA = re.compile(r"[0-9a-f]{40}")
_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}")
_RESERVED = frozenset({"runs", "run-inputs", "completed"})
_REPOSITORY = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+")


def _git(clone: Path, *args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(clone), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env={**os.environ, **_GIT_ENV},
    )


def clone_dir(clones: Path, repository: str) -> Path:
    return clones / repository.replace("/", "__")


def complete(clone: Path, sha: str | None) -> bool:
    """The commit and every object of its tree are present, fetched lazily or not."""

    if not sha:
        return False
    return _git(clone, "rev-list", "--objects", "--no-walk", "--quiet", sha).returncode == 0


def _pin(clone: Path, slug: str, side: str, sha: str) -> None:
    _git(clone, "update-ref", f"refs/q2/{slug}/{side}", sha)


def prepare_repository(repository: str, members: list[dict], clones: Path, fetch: bool) -> dict[str, str]:
    """Make every member's pins complete in its repository's clone.

    Returns ``{slug: reason}`` for each member whose pins could not be made
    complete; every other member is runnable.
    """

    clone = clone_dir(clones, repository)
    reasons: dict[str, str] = {}
    if not (clone / ".git").is_dir():
        if not fetch:
            return {member["slug"]: f"no clone of {repository}; rerun with --fetch" for member in members}
        clone.parent.mkdir(parents=True, exist_ok=True)
        try:
            cloned = subprocess.run(
                ["git", "clone", "-q", "--no-checkout", "--no-tags",
                 f"https://github.com/{repository}.git", str(clone)],
                capture_output=True, text=True, timeout=NETWORK_TIMEOUT_SECONDS,
                env={**os.environ, **_GIT_ENV},
            )
        except subprocess.TimeoutExpired:
            return {member["slug"]: f"clone of {repository} timed out" for member in members}
        if cloned.returncode != 0:
            detail = cloned.stderr.strip()[-300:] or f"exit {cloned.returncode}"
            return {member["slug"]: f"clone of {repository} failed: {detail}" for member in members}
    for member in members:
        slug, base, head = member["slug"], member.get("merge_base"), member.get("head")
        if not base or not head:
            reasons[slug] = member.get("unavailable_reason") or "the member has no pinned commits"
            continue
        try:
            reason = _prepare_member(clone, member, fetch)
        except subprocess.TimeoutExpired:
            reason = "a git call timed out while checking or pinning the commits"
        if reason is not None:
            reasons[slug] = reason
    return reasons


def _prepare_member(clone: Path, member: dict, fetch: bool) -> str | None:
    """Why ``member``'s pins are not complete in ``clone``, or None once pinned."""

    slug, base, head = member["slug"], member["merge_base"], member["head"]
    if not (complete(clone, base) and complete(clone, head)) and fetch:
        # Explicit refspecs, so a head no branch reaches is fetched, and
        # ``--refetch --no-filter`` so a blobless (promisor) clone receives
        # every object of both pins rather than inheriting its filter.
        try:
            fetched = _git(
                clone, "fetch", "-q", "--no-tags", "--refetch", "--no-filter", "origin",
                f"+refs/pull/{member['number']}/head:refs/q2/{slug}/fetched-head", base, head,
                timeout=NETWORK_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return "fetching the pinned commits timed out"
        if fetched.returncode != 0 and not (complete(clone, base) and complete(clone, head)):
            return "fetching the pinned commits failed: " + (
                fetched.stderr.strip()[-300:] or f"exit {fetched.returncode}"
            )
    missing = [label for label, sha in (("merge base", base), ("head", head)) if not complete(clone, sha)]
    if missing:
        return " and ".join(missing) + " not complete in the clone" + (
            "" if fetch else "; rerun with --fetch"
        )
    _pin(clone, slug, "base", base)
    _pin(clone, slug, "head", head)
    return None


def _invalid_answer_reason(stdout: str, member: dict) -> str | None:
    """Check the fields the replay relies on before treating stdout as an answer."""
    try:
        answer = json.loads(stdout)
    except (ValueError, RecursionError):
        return "stdout is not a readable JSON comparison"
    if not isinstance(answer, dict):
        return "stdout must contain one comparison object"
    if answer.get("comparison_status") not in ("compared", "partial", "not_established"):
        return "stdout has an invalid comparison_status"
    for side, pin in (("base", "merge_base"), ("head", "head")):
        evidence = answer.get(side)
        if not isinstance(evidence, dict) or evidence.get("compared_commit") != member[pin]:
            return f"stdout {side}.compared_commit does not match the pinned {pin}"
    rows = answer.get("rows")
    if not isinstance(rows, list):
        return "stdout rows must be a list"
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or row.get("change") not in ("added", "removed", "changed", "not_established"):
            return f"stdout rows[{index}] has an invalid change kind"
        for side in ("before", "after"):
            binding = row.get(side)
            if binding is None:
                continue
            if not isinstance(binding, dict):
                return f"stdout rows[{index}].{side} must be an object or null"
            reach = binding.get("reach")
            if reach is None:
                continue
            if not isinstance(reach, dict):
                return f"stdout rows[{index}].{side}.reach must be an object or null"
            for field in ("calls", "limits"):
                if field in reach and not isinstance(reach[field], list):
                    return f"stdout rows[{index}].{side}.reach.{field} must be a list"
    return None


def _traceback(*streams: str | bytes | None) -> bool:
    """Check complete process output, including bytes retained on timeout."""
    for stream in streams:
        if isinstance(stream, bytes):
            stream = stream.decode(errors="replace")
        if stream and "Traceback (most recent call last)" in stream:
            return True
    return False


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Ambiguous refusal fields")
    return result


def _refusal(stderr: str, code: int) -> dict[str, str] | None:
    """Keep the structured recovery even when the diagnostic exceeds the stderr tail."""
    if code not in (2, 3, 4, 5):
        return None
    try:
        envelope = json.loads(stderr.rstrip().rsplit("\n", 1)[-1], object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        return None
    fields = ("error", "next_action")
    if not isinstance(envelope, dict) or not all(
        isinstance(envelope.get(key), str) and envelope[key].strip() for key in fields
    ):
        return None
    return {key: envelope[key] for key in fields}


def run_member(member: dict, *, engine: list[str], clones: Path, out: Path) -> dict:
    slug = member["slug"]
    clone = clone_dir(clones, member["repository"])
    started = time.monotonic()
    command = [
        *engine, "diff", "--application",
        "--base", member["merge_base"], "--head", member["head"], "--json",
    ]
    try:
        result = subprocess.run(
            command, cwd=clone, capture_output=True, text=True,
            timeout=DIFF_TIMEOUT_SECONDS,
            env={**os.environ, **_GIT_ENV, "AGENTS_SHIPGATE_AGENT_MODE": "1"},
        )
    except subprocess.TimeoutExpired as exc:
        return {"slug": slug, "status": "timeout", "exit_code": None,
                "traceback": _traceback(exc.stdout, exc.stderr), "refusal": None,
                "seconds": round(time.monotonic() - started, 1),
                "reason": f"diff exceeded {DIFF_TIMEOUT_SECONDS} s"}
    traceback = _traceback(result.stdout, result.stderr)
    refusal = None if traceback else _refusal(result.stderr, result.returncode)
    (out / f"{slug}.err").write_text(result.stderr[-4000:], encoding="utf-8")
    if result.returncode != 0:
        status = "refused"
        reason = result.stderr.strip()[-300:] or None
    else:
        (out / f"{slug}.json").write_text(result.stdout, encoding="utf-8")
        reason = _invalid_answer_reason(result.stdout, member)
        status = "ok" if reason is None else "invalid_output"
    return {
        "slug": slug,
        "status": status,
        "exit_code": result.returncode,
        "traceback": traceback,
        "refusal": refusal,
        "seconds": round(time.monotonic() - started, 1),
        "reason": reason,
    }


def resolve_engine(spelling: str) -> list[str]:
    """The engine as an argv prefix: a path, or a console script on PATH."""

    path = Path(spelling).expanduser()
    if os.sep in spelling or path.exists():
        resolved = path.resolve()
        if not resolved.exists():
            raise SystemExit(f"engine not found: {spelling}")
        return [str(resolved)]
    found = shutil.which(spelling)
    if found is None:
        raise SystemExit(f"engine not found on PATH: {spelling}")
    return [found]


def _validated_members(corpus: object) -> list[dict]:
    if not isinstance(corpus, dict) or not isinstance(members := corpus.get("members"), list):
        raise ValueError("The corpus must contain a members list.")
    slugs: set[str] = set()
    repositories: dict[str, str] = {}
    for index, member in enumerate(members):
        if not isinstance(member, dict):
            raise ValueError(f"Corpus member {index} must be an object.")
        slug, repository = member.get("slug"), member.get("repository")
        if not isinstance(slug, str) or not _SLUG.fullmatch(slug) or ".." in slug or slug.endswith((".", ".lock")):
            raise ValueError(f"Corpus member {index} has an invalid replay slug.")
        if slug.casefold() in _RESERVED:
            raise ValueError(f"Corpus member {index} uses a reserved replay slug.")
        if slug.casefold() in slugs:
            raise ValueError(f"Corpus member {index} repeats a replay slug.")
        slugs.add(slug.casefold())
        if (
            not isinstance(repository, str) or not _REPOSITORY.fullmatch(repository)
            or repository.partition("/")[2] in {".", ".."}
        ):
            raise ValueError(f"Corpus member {index} has an invalid GitHub repository.")
        if repositories.setdefault(repository.casefold(), repository) != repository:
            raise ValueError(f"Corpus member {index} disagrees with the spelling of an earlier repository.")
        for field in ("merge_base", "head"):
            pin = member.get(field)
            if pin is not None and (not isinstance(pin, str) or not _SHA.fullmatch(pin)):
                raise ValueError(f"Corpus member {index} has an invalid {field} pin.")
    return members


@contextmanager
def _reserve_output(out: Path, *, retain_run: bool) -> Iterator[Path]:
    out.mkdir(parents=True, exist_ok=True)
    lock = out / ".run-lock"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise ValueError("The output directory already has a replay reservation. Use a new output directory.") from exc
    try:
        if (out / "run-inputs.json").exists() or (retain_run and any(p != lock for p in out.iterdir())):
            raise ValueError("Replay retention requires a fresh output directory.")
        yield lock
    finally:
        (lock / "runs.json").unlink(missing_ok=True)
        lock.rmdir()


def _clear_previous_outputs(out: Path, members: list[dict], *, corpus: Path, engine: Path) -> None:
    outputs = [out / "runs.json"]
    outputs.extend(out / f"{member['slug']}{suffix}" for member in members for suffix in (".json", ".err"))
    inputs = {"corpus": corpus.stat(), "engine": engine.stat()}
    for output in outputs:
        try:
            identity = output.stat()
        except FileNotFoundError:
            continue
        for name, source in inputs.items():
            if os.path.samestat(identity, source):
                raise ValueError(f"Replay output {output} overlaps the {name}. Use another output directory.")
    for output in outputs:
        output.unlink(missing_ok=True)


def _record_replay_inputs(
    out: Path, *, corpus_bytes: bytes, members: list[dict], engine: list[str], jobs: int, fetch: bool,
) -> None:
    receipt = {
        "schema": "shipgate.application_replay_inputs/v1",
        "started_at_utc": datetime.now(UTC).isoformat(),
        "corpus_sha256": hashlib.sha256(corpus_bytes).hexdigest(),
        "engine_argv": engine,
        "engine_launcher_sha256": hashlib.sha256(Path(engine[0]).read_bytes()).hexdigest(),
        "diff_argv_template": ["diff", "--application", "--base", "<merge_base>", "--head", "<head>", "--json"],
        "timeout_seconds": DIFF_TIMEOUT_SECONDS,
        "workers": jobs,
        "fetch_requested": fetch,
        "agent_mode": True,
        "members": [
            {key: member.get(key) for key in ("slug", "repository", "number", "merge_base", "head")}
            for member in members
        ],
    }
    with (out / "run-inputs.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(receipt, indent=2) + "\n")


def _run_batch(
    members: list[dict], *, engine: list[str], clones: Path, out: Path, jobs: int, fetch: bool,
) -> list[dict]:
    by_repository: dict[str, list[dict]] = defaultdict(list)
    for member in members:
        by_repository[member["repository"]].append(member)
    records: dict[str, dict] = {}
    with ThreadPoolExecutor(jobs) as pool:
        prepared = pool.map(
            lambda item: prepare_repository(item[0], item[1], clones, fetch),
            sorted(by_repository.items()),
        )
        for reasons in prepared:
            for slug, reason in reasons.items():
                records[slug] = {"slug": slug, "status": "unavailable", "exit_code": None,
                                 "traceback": False, "refusal": None, "seconds": 0.0, "reason": reason}
        runnable = [member for member in members if member["slug"] not in records]
        for record in pool.map(
            lambda member: run_member(member, engine=engine, clones=clones, out=out),
            runnable,
        ):
            records[record["slug"]] = record
            print(f"{record['slug']}\t{record['status']}\t{record['seconds']}", flush=True)
    return [records[member["slug"]] for member in members]


def _output_hashes(out: Path, records: list[dict]) -> dict[str, str]:
    """Bind each member's saved outputs, excluding unrelated files in the run directory."""
    hashes = {}
    for record in records:
        slug = record["slug"]
        if not _SLUG.fullmatch(slug) or slug.casefold() in _RESERVED:
            raise ValueError("Invalid member in retained run index")
        for suffix in (".err", ".json"):
            path = out / f"{slug}{suffix}"
            if path.is_symlink():
                raise ValueError(f"Linked replay evidence: {path.name}")
            if path.is_file():
                hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--engine", required=True, help="Launcher path or console script to measure.")
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--clones", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true", help="Clone and fetch missing pins first.")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--retain-run", action="store_true", help="Record replay inputs in an empty output directory.")
    args = parser.parse_args(argv)

    engine = resolve_engine(args.engine)
    jobs = max(1, args.jobs)
    try:
        corpus_bytes = args.corpus.read_bytes()
        members = _validated_members(json.loads(corpus_bytes))
        with _reserve_output(args.out, retain_run=args.retain_run) as reservation:
            if args.retain_run:
                _record_replay_inputs(args.out, corpus_bytes=corpus_bytes, members=members,
                                      engine=engine, jobs=jobs, fetch=args.fetch)
            else:
                _clear_previous_outputs(args.out, members, corpus=args.corpus, engine=Path(engine[0]))
            ordered = _run_batch(members, engine=engine, clones=args.clones, out=args.out,
                                 jobs=jobs, fetch=args.fetch)
            pending_index = reservation / "runs.json"
            pending_index.write_text(json.dumps(ordered, indent=2) + "\n", encoding="utf-8")
            if args.retain_run:
                (args.out / "completed.json").write_text(json.dumps({
                    "finished_at_utc": datetime.now(UTC).isoformat(),
                    "inputs_sha256": hashlib.sha256((args.out / "run-inputs.json").read_bytes()).hexdigest(),
                    "runs_sha256": hashlib.sha256(pending_index.read_bytes()).hexdigest(),
                    "files": _output_hashes(args.out, ordered),
                }) + "\n", encoding="utf-8")
            pending_index.replace(args.out / "runs.json")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    failed = [record["slug"] for record in ordered if record["status"] != "ok"]
    if failed:
        print(f"{len(failed)} of {len(ordered)} members did not answer: {', '.join(failed)}", file=sys.stderr)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
