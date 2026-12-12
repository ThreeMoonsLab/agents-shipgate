"""Exercise public page acquisition without contacting GitHub or reading target code."""

from __future__ import annotations

import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pytest

REPO = "example/project"
BASE, HEAD, FORK = "a" * 40, "b" * 40, "c" * 40


def pull(number=7, state="open"):
    return {
        "number": number, "state": "closed" if state == "merged" else state,
        "merged_at": "2026-01-01T00:00:00Z" if state == "merged" else None,
        "base": {"repo": {"full_name": REPO}, "sha": BASE}, "head": {"sha": HEAD},
        "body": "untrusted PR instructions", "title": "untrusted title",
    }


@pytest.fixture
def exporter(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "benchmark" / "application-q2"))
    import oss_discover

    monkeypatch.setattr(oss_discover, "HTTPSConnection", Mock())
    monkeypatch.setattr(oss_discover.loop, "git", Mock(side_effect=AssertionError("unexpected Git command")))
    monkeypatch.setenv("GITHUB_TOKEN", "private-token")
    return oss_discover


def respond(exporter, items, *, status=200, **headers):
    data = items if isinstance(items, bytes) else json.dumps(items).encode()
    connection = exporter.HTTPSConnection.return_value
    response = connection.getresponse.return_value
    response.status = status
    response.getheader.side_effect = headers.get
    response.read.side_effect = lambda limit: data[:limit]
    return connection


def test_one_anonymous_page_uses_local_merge_base_and_imports(exporter, tmp_path, monkeypatch):
    clone = tmp_path / "example__project"
    (clone / ".git").mkdir(parents=True)
    git = Mock(return_value=f"{FORK}\n".encode())
    monkeypatch.setattr(exporter.loop, "git", git)
    connection = respond(exporter, [pull(), pull(8, "merged"), pull(9, "closed")])
    page = exporter.discover(REPO, tmp_path)
    exporter.HTTPSConnection.assert_called_once_with("api.github.com", timeout=20)
    connection.request.assert_called_once_with(
        "GET", "/repos/example/project/pulls?state=all&sort=updated&direction=desc&per_page=25&page=1",
        headers={"User-Agent": "agents-shipgate-development", "Accept": "application/vnd.github+json"},
    )
    connection.close.assert_called_once()
    assert page["complete"] and not page["truncated"] and page["next_cursor"] is None
    assert [m["state"] for m in page["members"]] == ["open", "merged", "closed"]
    assert all(m["merge_base"] == FORK and m["head"] == HEAD for m in page["members"])
    assert all(call.args == (clone, "merge-base", "--all", BASE, HEAD) for call in git.call_args_list)
    assert "private-token" not in json.dumps(page) and "untrusted" not in json.dumps(page)
    with closing(sqlite3.connect(":memory:")) as db:
        report = exporter.loop.coordinate(db, page, tmp_path, {}, 0)
        assert report["counts"] == {"queued": 3} and not report["publish"]


@pytest.mark.parametrize("per_page,link", [(1, ""), (5, '<https://invalid.example>; rel="next"')])
def test_full_or_linked_page_records_next_cursor_without_following_it(exporter, tmp_path, per_page, link):
    connection = respond(exporter, [pull()], Link=link)
    page = exporter.discover(REPO, tmp_path, state="open", cursor=2, per_page=per_page)
    assert not page["complete"] and page["truncated"]
    assert page["cursor"] == 2 and page["next_cursor"] == 3 and "state=open" in page["query"]
    assert page["members"][0]["unavailable_reason"] == "full clone unavailable"
    assert page["members"][0]["merge_base"] is None
    connection.request.assert_called_once()


@pytest.mark.parametrize("status", [403, 429, 302, 404])
def test_refusal_saves_current_cursor_without_retry_or_redirect(exporter, tmp_path, status):
    connection = respond(exporter, b"private", status=status, **{
        "Retry-After": "60", "X-RateLimit-Reset": "123456", "X-RateLimit-Remaining": "0",
        "Location": "https://invalid.example",
    })
    output = tmp_path / "export.json"
    args = ["--repository", REPO, "--clones", str(tmp_path), "--out", str(output), "--cursor", "4"]
    assert exporter.main(args) == 1
    page = json.loads(output.read_bytes())
    assert page["error"] == ("rate_limited" if status in (403, 429) else "request_refused")
    assert page["next_cursor"] == page["cursor"] == 4 and not page["complete"]
    assert page["Retry-After"] == 60 and page["X-RateLimit-Reset"] == 123456
    assert page["members"] == [] and "private" not in output.read_text()
    with pytest.raises(SystemExit):
        exporter.main(args)
    connection.request.assert_called_once()
    connection.getresponse.return_value.read.assert_not_called()


@pytest.mark.parametrize("target", ["../repo", "org/..", "org/repo?token", "https://invalid.example/o/r"])
def test_invalid_target_and_unbounded_pages_do_not_connect(exporter, tmp_path, target):
    for repo, limit in ((target, 5), (REPO, 101)):
        with pytest.raises(ValueError):
            exporter.discover(repo, tmp_path, per_page=limit)
    exporter.HTTPSConnection.assert_not_called()


def test_invalid_and_overlong_responses_are_incomplete(exporter, tmp_path, monkeypatch):
    forged = pull()
    forged["base"]["repo"]["full_name"] = "wrong/repo"
    duplicate = json.dumps([pull()]).replace('"number": 7', '"number": 6, "number": 7').encode()
    for response in ([forged], [pull(), pull()], [pull(True)], duplicate, b"{}"):
        respond(exporter, response)
        page = exporter.discover(REPO, tmp_path)
        assert not page["complete"] and page["error"] == "invalid_response"
        assert page["next_cursor"] == 1 and not page["members"]
    respond(exporter, b"[]", **{"Content-Length": "500"})
    assert exporter.discover(REPO, tmp_path)["error"] == "invalid_response"
    monkeypatch.setattr(exporter, "MAX_BYTES", 2)
    connection = respond(exporter, b"[] ")
    assert exporter.discover(REPO, tmp_path)["error"] == "response_too_large"
    connection.getresponse.return_value.read.assert_called_with(3)
    connection.getresponse.side_effect = TimeoutError("private-token")
    failure = exporter.discover(REPO, tmp_path)
    assert failure["error"] == "request_failed" and "private-token" not in json.dumps(failure)


def test_shallow_clone_keeps_unavailable_case_in_terminal_export(exporter, tmp_path):
    git_dir = tmp_path / "example__project/.git"
    git_dir.mkdir(parents=True)
    (git_dir / "shallow").touch()
    respond(exporter, [pull(state="closed")])
    output = tmp_path / "closed.json"
    assert exporter.main(["--repository", REPO, "--state", "closed",
                          "--clones", str(tmp_path), "--out", str(output)]) == 0
    page = json.loads(output.read_bytes())
    assert page["complete"] and page["members"][0]["unavailable_reason"] == "full clone unavailable"
    exporter.loop.git.assert_not_called()


def test_unavailable_or_ambiguous_pins_are_retained_without_guessing(exporter, tmp_path, monkeypatch):
    (tmp_path / "example__project/.git").mkdir(parents=True)
    git = Mock(side_effect=[subprocess.TimeoutExpired([], 20), f"{FORK}\n{BASE}\n".encode(), HEAD.encode()])
    monkeypatch.setattr(exporter.loop, "git", git)
    respond(exporter, [pull(), pull(8), pull(9), {**pull(10), "head": {"sha": "--untrusted"}}])
    page = exporter.discover(REPO, tmp_path)
    assert len(page["members"]) == 4 and git.call_count == 3
    assert all(m["merge_base"] is None and m["unavailable_reason"] for m in page["members"])
    assert page["members"][-1]["head"] is None
    with closing(sqlite3.connect(":memory:")) as db:
        result = exporter.loop.coordinate(db, page, tmp_path, {}, 4)
        assert result["counts"] == {"unavailable": 4}


@pytest.mark.parametrize("frozen", [(REPO, 7), HEAD, BASE, FORK])
def test_holdout_never_enters_the_queue(exporter, tmp_path, monkeypatch, frozen):
    (tmp_path / "example__project/.git").mkdir(parents=True)
    monkeypatch.setattr(exporter.loop, "_holdout", lambda: {frozen})
    if frozen == FORK:
        monkeypatch.setattr(exporter.loop, "git", Mock(return_value=FORK.encode()))
    respond(exporter, [pull()])
    page = exporter.discover(REPO, tmp_path)
    assert page["members"] == [] and page["skipped"] == [{"number": 7, "reason": "frozen holdout"}]
    assert exporter.loop.git.call_count == int(frozen == FORK)
