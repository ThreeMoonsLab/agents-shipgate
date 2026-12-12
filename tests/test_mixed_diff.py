"""One bounded cross-reference on a mixed review, with the actual compared refs."""

import json

import pytest
from typer.testing import CliRunner

from agents_shipgate.cli.main import app
from tests.test_application_diff import SDK, commit, git

HOST = {".claude/settings.json": '{"permissions":{"allow":["Bash(*)"]}}'}
APP = {"app.py": SDK.replace("execute", "issue_refund").replace("TOOLS", "[lookup, issue_refund]")}


@pytest.fixture
def mixed(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    base = commit(tmp_path, {"app.py": SDK.replace("TOOLS", "[lookup]")})
    head = commit(tmp_path, {**HOST, **APP})
    return tmp_path, base, head


def invoke(repo, *args):
    result = CliRunner().invoke(app, [args[0], "--workspace", str(repo), *args[1:]])
    assert result.exit_code == 0, result.output + repr(result.exception)
    return result.output


def test_mixed_exact_commits_and_both_comments(mixed):
    from scripts.github_action_application import markdown, render

    repo, base, head = mixed
    git(repo, "checkout", "--detach", base)
    refs = ["--base", base, "--head", head]
    for flags, mode, extra, change in [
        ([], "application", " --application", "Bash(*)"),
        (["--application"], "host", "", "issue_refund"),
    ]:
        args = ["diff", *flags, *refs]
        payload = json.loads(invoke(repo, *args, "--json"))
        notice = payload["other_surface"]
        assert notice["mode"] == mode
        assert notice["command"] == f"agents-shipgate diff{extra} --base {base} --head {head}"
        line = notice["message"] + " `" + notice["command"] + "`"
        text = invoke(repo, *args)
        assert text.count(line) == 1 and change in text
        if flags:
            assert line in markdown(render(payload), short=True)
        else:
            for style in ["capability-review", "findings"]:
                invoke(repo, "verify", *refs, "--ci-mode", "advisory", "--format", "json",
                       "--pr-comment-style", style)
                comment = (repo / "agents-shipgate-reports" / "pr-comment.md").read_text()
                assert comment.count(line) == 1 and len(comment) <= 6000


@pytest.mark.parametrize("files", [APP, HOST, {**HOST, "unrelated.py": "value = 12\n"}])
def test_single_surface_has_no_notice(mixed, files):
    repo, base, _ = mixed
    git(repo, "checkout", "--detach", base)
    head = commit(repo, files)
    for flags in [[], ["--application"]]:
        payload = json.loads(invoke(repo, "diff", *flags, "--base", base, "--head", head, "--json"))
        assert "other_surface" not in payload


def test_worktree_never_substitutes_an_older_commit(mixed):
    repo, base, head = mixed
    args = ["diff", "--base", base, "--json"]
    assert json.loads(invoke(repo, *args))["other_surface"]["command"].endswith(head)
    (repo / "app.py").unlink()
    notice = json.loads(invoke(repo, *args))["other_surface"]
    assert notice["command"] is None
    assert "Commit" in notice["message"]


def test_cross_reference_stops_before_materializing_all_changed_sources():
    from agents_shipgate.cli.diff_notice import _application
    from agents_shipgate.core.unread_inputs import ChangedInputs

    requests = []

    def blobs(side, paths):
        requests.append((side, len(paths)))
        return {path: b"#" * 1_000_000 for path in paths}

    inputs = ChangedInputs(tuple(f"file{n}.py" for n in range(100)), read=blobs)
    assert not _application(inputs)
    assert requests == [("head", 4), ("base", 4)]
