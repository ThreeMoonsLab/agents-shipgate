"""#810: ``check`` on host settings that set a key outside the rule allow-list.

A Claude Code or Cursor settings file that parses but sets a top-level key
outside the host-boundary rule allow-list (``enabledPlugins``,
``extraKnownMarketplaces``, ``outputStyle``, ...) produces a
``HOST-CONFIG-PARSE-FAILED`` row with evidence kind
``unknown_host_config_key``. The publication predicate counted that row as
read input, while boundary input coverage counted it as unread, so the
projection built a result whose control could publish with ``partial``
coverage and the schema rejected it: every maintained ``check`` format exited
1 with a traceback.

Both now share one answer (``parse_failure_kind_was_read``). These tests pin:

* every variant answers in text, agent-boundary-json and agent-control-json,
  in worktree and git_range modes, with ``complete`` coverage;
* the authority those answers carry: never ``allow``, never ``complete``,
  never merge or report_complete, and a wildcard beside the key still blocks;
* content that was not read stays ``partial`` and unpublished;
* the audit id the deprecated projection already published is unchanged for
  input with no input issue;
* the intended changes on input that did not crash: a mixed change now
  reports complete coverage; ``check --diff`` / MCP ``shipgate.check`` become
  comparable with rows; and beside an input issue with no row of its own
  (an unreadable legacy host policy), every projection, the deprecated
  ``codex-boundary-json`` and ``check --diff`` / MCP included, adds
  ``BOUNDARY-INPUT-INCOMPLETE``, stops for a human and takes a new audit id;
* ``diff`` names the same keys in the file's coverage, beside a row or not,
  wherever its readers do not compare them either (#1153).

Some of these keys are still modelled by the host comparison
(``enabledPlugins`` and ``extraKnownMarketplaces`` as plugin grants); only the
boundary rules lack them. The Claude Code settings the inventory publishes as
permission-mode grants (``enableAllProjectMcpServers``,
``enabledMcpjsonServers``, ...) are not unknown keys since #827: ``check``
rates them by the same table (``tests/test_prompt_disabling_settings.py``).
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

import agents_shipgate.core.codex_boundary as codex_boundary
from agents_shipgate.cli.main import app
from agents_shipgate.core.agent_boundary import _coverage_for
from agents_shipgate.core.codex_boundary import (
    boundary_assessment_is_evidence_backed,
    violations_within_agent_actionable_band,
)
from agents_shipgate.mcp_server.server import shipgate_check
from agents_shipgate.schemas.agent_result_v1 import AgentResultViolatedRule

runner = CliRunner()

_READ = {"permissions": {"allow": ["Read(**)"]}}


def _settings(**extra: object) -> str:
    return json.dumps({**_READ, **extra})


# name -> (path, base text, head text, unmodelled key, expected decision,
# expected control state). The key-only changes route through the graded
# review band; a high-risk allow rule beside the key keeps its human route.
_VARIANTS = {
    "enabled_plugins_added": (
        ".claude/settings.json",
        _settings(),
        _settings(enabledPlugins={"x@y": True}),
        "enabledPlugins",
        "require_review",
        "agent_action_required",
    ),
    "enabled_plugins_added_disabled": (
        ".claude/settings.json",
        _settings(),
        _settings(enabledPlugins={"x@y": False}),
        "enabledPlugins",
        "require_review",
        "agent_action_required",
    ),
    "enabled_plugins_true_to_false": (
        ".claude/settings.json",
        _settings(enabledPlugins={"x@y": True}),
        _settings(enabledPlugins={"x@y": False}),
        "enabledPlugins",
        "require_review",
        "agent_action_required",
    ),
    "extra_known_marketplaces_only": (
        ".claude/settings.json",
        _settings(),
        _settings(
            extraKnownMarketplaces={
                "m": {"source": {"source": "github", "repo": "o/r"}}
            }
        ),
        "extraKnownMarketplaces",
        "require_review",
        "agent_action_required",
    ),
    "output_style": (
        ".claude/settings.json",
        _settings(),
        _settings(outputStyle="Explanatory"),
        "outputStyle",
        "require_review",
        "agent_action_required",
    ),
    # `enableAllProjectMcpServers` and `enabledMcpjsonServers` were variants
    # here until #827 rated them as the settings the host inventory models;
    # `tests/test_prompt_disabling_settings.py` pins them now. The list's
    # counterpart is still unread.
    "disabled_mcpjson_servers": (
        ".claude/settings.json",
        _settings(),
        _settings(disabledMcpjsonServers=["local"]),
        "disabledMcpjsonServers",
        "require_review",
        "agent_action_required",
    ),
    "local_settings_enabled_plugins": (
        ".claude/settings.local.json",
        _settings(),
        _settings(enabledPlugins={"x@y": True}),
        "enabledPlugins",
        "require_review",
        "agent_action_required",
    ),
    "cursor_cli_unknown_key": (
        ".cursor/cli.json",
        _settings(),
        _settings(editor={"vimMode": True}),
        "editor",
        "require_review",
        "agent_action_required",
    ),
    "shell_allow_rule_plus_unknown_key": (
        ".claude/settings.json",
        _settings(),
        json.dumps(
            {
                "permissions": {"allow": ["Read(**)", "Bash(npm test:*)"]},
                "outputStyle": "Explanatory",
            }
        ),
        "outputStyle",
        "require_review",
        "review_publishable",
    ),
}

_ADAPTER_FOR_PATH = {
    ".claude/settings.json": "claude_code",
    ".claude/settings.local.json": "claude_code",
    ".cursor/cli.json": "cursor",
}


def _git(repo: Path, *args: str) -> None:
    # The root conftest drops inherited GIT_DIR and its kind, which would
    # otherwise outrank `-C` and point this at the repository the suite was
    # started from (tests/test_git_fixture_isolation.py).
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _repo(
    tmp_path: Path,
    path: str,
    base: str,
    head: str,
    *,
    mode: str,
    extra_base_files: dict[str, str] | None = None,
) -> list[str]:
    """Commit ``base`` on main, apply ``head`` for ``mode``; return range args."""

    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    target = tmp_path / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(base + "\n", encoding="utf-8")
    for relative, text in (extra_base_files or {}).items():
        extra = tmp_path / relative
        extra.parent.mkdir(parents=True, exist_ok=True)
        extra.write_text(text, encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "base")
    if mode == "worktree":
        target.write_text(head + "\n", encoding="utf-8")
        return []
    _git(tmp_path, "checkout", "-qb", "change")
    target.write_text(head + "\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "change")
    return ["--base", "main", "--head", "change"]


def _check(tmp_path: Path, range_args: list[str], format_: str, agent: str = "claude-code"):
    invoked = runner.invoke(
        app,
        [
            "check",
            "--agent",
            agent,
            "--workspace",
            str(tmp_path),
            *range_args,
            "--format",
            format_,
        ],
    )
    assert invoked.exit_code == 0, invoked.output
    return invoked


def _no_merge_authority(permissions: dict[str, bool]) -> None:
    assert permissions["merge"] is False
    assert permissions["report_complete"] is False


@pytest.mark.parametrize("config_source", ["global", "command"])
def test_check_fixtures_ignore_external_excludes(tmp_path: Path, config_source: str) -> None:
    """Run both local-settings variants under a conflicting Git config."""
    excludes = tmp_path / "ignore"
    excludes.write_text("**/.claude/settings.local.json\n", encoding="utf-8")
    child_env = os.environ.copy()
    for key in (
        "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "PYTEST_ADDOPTS",
        "SHIPGATE_TEST_SHARD", "SHIPGATE_TEST_SHARDS",
    ):
        child_env.pop(key, None)
    command = [sys.executable, "-m", "pytest", "-q"]
    node = f"{Path(__file__).resolve()}::test_check_answers_an_unmodelled_settings_key_in_every_format"
    command.extend(f"{node}[local_settings_enabled_plugins-{mode}]" for mode in ("worktree", "git_range"))
    if config_source == "global":
        config = tmp_path / "gitconfig"
        subprocess.run(
            ["git", "config", "--file", str(config), "core.excludesFile", str(excludes)],
            check=True,
        )
        child_env["GIT_CONFIG_GLOBAL"] = str(config)
    else:
        # Git exports its command-line overrides to the alias subprocess.
        command = [
            "git", "-c", f"core.excludesFile={excludes}",
            "-c", f"alias.shipgate-fixture=!{shlex.join(command)}", "shipgate-fixture",
        ]
    result = subprocess.run(
        command,
        cwd=Path(__file__).resolve().parents[1],
        env=child_env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("mode", ["worktree", "git_range"])
@pytest.mark.parametrize("variant", sorted(_VARIANTS))
def test_check_answers_an_unmodelled_settings_key_in_every_format(
    tmp_path: Path, variant: str, mode: str
) -> None:
    path, base, head, key, decision, state = _VARIANTS[variant]
    range_args = _repo(tmp_path, path, base, head, mode=mode)

    boundary = json.loads(_check(tmp_path, range_args, "agent-boundary-json").output)
    assert boundary["input_mode"] == mode
    # The file was read: coverage is complete even though the key's meaning
    # is not modelled, which is what the row below still owes review for.
    assert boundary["input_coverage"] == "complete"
    assert boundary["issues"] == []
    assert {
        item["adapter"]: (item["status"], item["paths"])
        for item in boundary["host_coverage"]
        if item["status"] != "not_applicable"
    } == {_ADAPTER_FOR_PATH[path]: ("complete", [path])}
    assert {
        "id": "HOST-CONFIG-PARSE-FAILED",
        "evidence": {"kind": "unknown_host_config_key", "key": key},
    } in [
        {"id": item["id"], "evidence": item["evidence"]}
        for item in boundary["violations"]
    ]
    # Authority: never allow, never complete, never merge.
    assert boundary["decision"] == decision
    assert boundary["control"]["state"] == state
    assert boundary["control"]["completion_allowed"] is False
    _no_merge_authority(boundary["control"]["permissions"])
    if state == "agent_action_required":
        assert boundary["control"]["next_action"]["kind"] == "verify"
        assert "HOST-CONFIG-PARSE-FAILED" in [
            item["rule_id"] for item in boundary["pending_review"]
        ]

    control = json.loads(_check(tmp_path, range_args, "agent-control-json").output)
    assert control["decision"] == decision
    assert control["control_state"] == state
    assert control["permissions"] == boundary["control"]["permissions"]
    assert control["input_id"] == boundary["audit_id"]

    text = _check(tmp_path, range_args, "text").output
    assert f"Control: {state}" in text
    assert "You may not: merge, report_complete" in text


@pytest.mark.parametrize("agent", ["codex", "cursor"])
def test_every_calling_agent_gets_the_same_answer(tmp_path: Path, agent: str) -> None:
    path, base, head, _key, decision, state = _VARIANTS["enabled_plugins_added"]
    range_args = _repo(tmp_path, path, base, head, mode="git_range")

    caller = json.loads(
        _check(tmp_path, range_args, "agent-boundary-json", agent=agent).output
    )
    claude = json.loads(_check(tmp_path, range_args, "agent-boundary-json").output)

    assert (caller["decision"], caller["control"]["state"]) == (decision, state)
    assert caller["input_coverage"] == "complete"
    assert caller["host_coverage"] == claude["host_coverage"]


@pytest.mark.parametrize("mode", ["worktree", "git_range"])
def test_audit_id_matches_the_deprecated_projection_that_never_crashed(
    tmp_path: Path, mode: str
) -> None:
    """With no input issue, the fix changes coverage, not the assessment's identity.

    ``codex-boundary-json`` bypassed the v3 validator and already published
    this input's audit id; the current contract must name the same one. An
    input issue beside the key is different: both projections gain a row and
    a new audit id (``test_an_unmodelled_key_does_not_explain_an_input_issue``).
    """

    path, base, head, *_ = _VARIANTS["enabled_plugins_added"]
    range_args = _repo(tmp_path, path, base, head, mode=mode)

    legacy = json.loads(_check(tmp_path, range_args, "codex-boundary-json").output)
    current = json.loads(_check(tmp_path, range_args, "agent-boundary-json").output)

    assert current["audit_id"] == legacy["audit_id"]
    assert legacy["decision"] == current["decision"] == "require_review"


@pytest.mark.parametrize("mode", ["worktree", "git_range"])
def test_wildcard_beside_an_unmodelled_key_still_blocks_with_complete_coverage(
    tmp_path: Path, mode: str
) -> None:
    """Intended change on an input that did not crash.

    ``Bash(*)`` plus ``enabledPlugins`` was already a block; its coverage read
    ``partial`` only because the plugin key was miscounted as unread. The
    decision, control, permissions and audit id are unchanged.
    """

    range_args = _repo(
        tmp_path,
        ".claude/settings.json",
        _settings(),
        json.dumps(
            {
                "permissions": {"allow": ["Read(**)", "Bash(*)"]},
                "enabledPlugins": {"x@y": True},
            }
        ),
        mode=mode,
    )

    boundary = json.loads(_check(tmp_path, range_args, "agent-boundary-json").output)
    assert boundary["decision"] == "block"
    assert boundary["control"]["state"] == "human_review_required"
    assert not any(boundary["control"]["permissions"].values())
    assert boundary["input_coverage"] == "complete"
    assert [
        item["status"]
        for item in boundary["host_coverage"]
        if item["adapter"] == "claude_code"
    ] == ["complete"]
    assert {item["id"] for item in boundary["violations"]} == {
        "HOST-PERMISSION-WILDCARD-ALLOW",
        "HOST-CONFIG-PARSE-FAILED",
    }

    control = json.loads(_check(tmp_path, range_args, "agent-control-json").output)
    assert (control["decision"], control["control_state"]) == (
        "block",
        "human_review_required",
    )
    assert not any(control["permissions"].values())

    legacy = json.loads(_check(tmp_path, range_args, "codex-boundary-json").output)
    assert legacy["audit_id"] == boundary["audit_id"]

    assert "Control: human_review_required" in _check(tmp_path, range_args, "text").output


@pytest.mark.parametrize("mode", ["worktree", "git_range"])
def test_unreadable_settings_stay_partial_and_unpublished(
    tmp_path: Path, mode: str
) -> None:
    """Sharing the read/unread answer must not reach content that was unread."""

    range_args = _repo(
        tmp_path,
        ".claude/settings.json",
        _settings(),
        '{"permissions": {"allow": ["Read(**)"]}, "enabledPlugins": ',
        mode=mode,
    )

    boundary = json.loads(_check(tmp_path, range_args, "agent-boundary-json").output)
    assert boundary["input_coverage"] == "partial"
    assert [
        item["status"]
        for item in boundary["host_coverage"]
        if item["adapter"] == "claude_code"
    ] == ["partial"]
    assert "json_parse_failed" in [
        item["evidence"].get("kind")
        for item in boundary["violations"]
        if item["id"] == "HOST-CONFIG-PARSE-FAILED"
    ]
    assert boundary["control"]["state"] == "human_review_required"
    assert not any(boundary["control"]["permissions"].values())

    control = json.loads(_check(tmp_path, range_args, "agent-control-json").output)
    assert control["control_state"] == "human_review_required"
    assert not any(control["permissions"].values())
    assert "Control: human_review_required" in _check(tmp_path, range_args, "text").output


_UNREADABLE_LEGACY_HOST_POLICY = {
    "policies/host-boundary.shipgate.yaml": "rules: [unclosed\n"
}

# name -> (head text, decision, expected rule ids, codex-boundary-json next
# action kind). The unreadable policy is a warning-level input issue with no
# row of its own; the settings change beside it is the only changed file.
_INPUT_ISSUE_VARIANTS = {
    "enabled_plugins_added": (
        _settings(enabledPlugins={"x@y": True}),
        "require_review",
        {"BOUNDARY-INPUT-INCOMPLETE", "HOST-CONFIG-PARSE-FAILED"},
        "review",
    ),
    "wildcard_plus_enabled_plugins": (
        json.dumps(
            {
                "permissions": {"allow": ["Read(**)", "Bash(*)"]},
                "enabledPlugins": {"x@y": True},
            }
        ),
        "block",
        {
            "BOUNDARY-INPUT-INCOMPLETE",
            "HOST-CONFIG-PARSE-FAILED",
            "HOST-PERMISSION-WILDCARD-ALLOW",
        },
        "stop",
    ),
}


@pytest.mark.parametrize("mode", ["worktree", "git_range"])
@pytest.mark.parametrize("variant", sorted(_INPUT_ISSUE_VARIANTS))
def test_an_unmodelled_key_does_not_explain_an_input_issue(
    tmp_path: Path, variant: str, mode: str
) -> None:
    """A read row cannot stand in for the generic incomplete-input row.

    An unreadable legacy host policy is a warning-level input issue with no
    row of its own. The unknown-key row used to suppress
    ``BOUNDARY-INPUT-INCOMPLETE`` as though it explained that issue, leaving
    partial coverage beside a publishable control: the same crash. It now
    stops for a human exactly as a shell change beside the same policy does.

    Intended change on input that did not crash. The deprecated
    ``codex-boundary-json`` output answered this input before, without the
    row: for the key alone it routed to ``verify`` by the coding agent
    (``agent_action_required``), and beside the wildcard it already blocked.
    It now carries the row, stops for a human, and names the same audit id
    as the current contract, so the two projections cannot disagree.
    """

    head, decision, rule_ids, legacy_next = _INPUT_ISSUE_VARIANTS[variant]
    range_args = _repo(
        tmp_path,
        ".claude/settings.json",
        _settings(),
        head,
        mode=mode,
        extra_base_files=_UNREADABLE_LEGACY_HOST_POLICY,
    )

    boundary = json.loads(_check(tmp_path, range_args, "agent-boundary-json").output)
    assert boundary["input_mode"] == mode
    assert boundary["input_coverage"] == "partial"
    assert boundary["issues"] == ["policy_load_failed"]
    assert {item["id"] for item in boundary["violations"]} == rule_ids
    assert boundary["decision"] == decision
    assert boundary["control"]["state"] == "human_review_required"
    assert not any(boundary["control"]["permissions"].values())

    legacy = json.loads(_check(tmp_path, range_args, "codex-boundary-json").output)
    assert {item["id"] for item in legacy["violated_rules"]} == rule_ids
    assert legacy["decision"] == decision
    assert legacy["control"]["state"] == "human_review_required"
    assert legacy["control"]["must_stop"] is True
    assert legacy["control"]["human_review"]["required"] is True
    assert (
        legacy["control"]["next_action"]["actor"],
        legacy["control"]["next_action"]["kind"],
    ) == ("human", legacy_next)
    assert legacy["audit_id"] == boundary["audit_id"]

    control = json.loads(_check(tmp_path, range_args, "agent-control-json").output)
    assert control["control_state"] == "human_review_required"
    assert not any(control["permissions"].values())
    assert control["input_id"] == boundary["audit_id"]
    assert "Control: human_review_required" in _check(tmp_path, range_args, "text").output


@pytest.mark.parametrize("variant", sorted(_INPUT_ISSUE_VARIANTS))
def test_provided_diff_beside_an_input_issue_names_it(
    tmp_path: Path, variant: str
) -> None:
    """Intended change on input that did not crash.

    ``check --diff`` and MCP ``shipgate.check`` answered this input before
    without the incomplete-input row. They now carry it, which changes their
    audit id; the input issue still keeps coverage partial and the host
    comparison incomparable, and a detached diff still publishes nothing.
    """

    head, decision, rule_ids, _legacy_next = _INPUT_ISSUE_VARIANTS[variant]
    _repo(
        tmp_path,
        ".claude/settings.json",
        _settings(),
        head,
        mode="worktree",
        extra_base_files=_UNREADABLE_LEGACY_HOST_POLICY,
    )
    diff_text = subprocess.run(
        ["git", "-C", str(tmp_path), "diff"], check=True, capture_output=True, text=True
    ).stdout
    diff_path = tmp_path.parent / f"{tmp_path.name}.diff"
    diff_path.write_text(diff_text, encoding="utf-8")
    diff_args = ["--diff", str(diff_path)]

    cli = json.loads(_check(tmp_path, diff_args, "agent-boundary-json").output)
    mcp = shipgate_check(agent="claude-code", workspace=str(tmp_path), diff_text=diff_text)
    legacy = json.loads(_check(tmp_path, diff_args, "codex-boundary-json").output)

    for payload in (cli, mcp):
        assert payload["input_mode"] == "provided_diff"
        assert payload["input_coverage"] == "partial"
        assert payload["issues"] == ["policy_load_failed"]
        assert payload["comparison_status"] == "incomparable"
        assert payload["incomparable_reasons"] == ["diff_input_coverage_incomplete"]
        assert {item["id"] for item in payload["violations"]} == rule_ids
        assert payload["decision"] == decision
        assert payload["control"]["state"] == "human_review_required"
        assert not any(payload["control"]["permissions"].values())
    assert {item["id"] for item in legacy["violated_rules"]} == rule_ids
    assert legacy["control"]["state"] == "human_review_required"
    assert cli["audit_id"] == mcp["audit_id"] == legacy["audit_id"]


@pytest.mark.parametrize(
    ("head", "decision", "row_count"),
    [
        (_settings(enabledPlugins={"x@y": True}), "require_review", 1),
        (
            json.dumps(
                {
                    "permissions": {"allow": ["Read(**)", "Bash(*)"]},
                    "enabledPlugins": {"x@y": True},
                }
            ),
            "block",
            2,
        ),
    ],
    ids=["enabled_plugins_added", "wildcard_plus_enabled_plugins"],
)
def test_provided_diff_with_an_unmodelled_key_is_comparable(
    tmp_path: Path, head: str, decision: str, row_count: int
) -> None:
    """Intended change on an input that did not crash.

    A detached diff never publishes, so ``check --diff`` and MCP
    ``shipgate.check`` answered, but ``partial`` coverage withheld the host
    comparison: ``incomparable`` / ``diff_input_coverage_incomplete`` with no
    rows. Complete coverage now carries the rows.
    """

    _repo(tmp_path, ".claude/settings.json", _settings(), head, mode="worktree")
    diff_text = subprocess.run(
        ["git", "-C", str(tmp_path), "diff"], check=True, capture_output=True, text=True
    ).stdout
    diff_path = tmp_path.parent / f"{tmp_path.name}.diff"
    diff_path.write_text(diff_text, encoding="utf-8")

    cli = json.loads(
        _check(tmp_path, ["--diff", str(diff_path)], "agent-boundary-json").output
    )
    mcp = shipgate_check(agent="claude-code", workspace=str(tmp_path), diff_text=diff_text)

    for payload in (cli, mcp):
        assert payload["input_mode"] == "provided_diff"
        # A detached diff may not be the whole change (#1154); every file
        # it names was read, so its rows still compare.
        assert payload["input_coverage"] == "unknown"
        assert payload["comparison_status"] == "comparable"
        assert payload["incomparable_reasons"] == []
        assert len(payload["rows"]) == row_count
        assert payload["decision"] == decision
        # Unbound to a checkout, so still nothing to publish.
        assert payload["control"]["state"] == "human_review_required"
        assert not any(payload["control"]["permissions"].values())
    assert cli["audit_id"] == mcp["audit_id"]


# --- diff names the keys check names (#1153) ---------------------------------
#
# `check` names each key above in `unknown_host_config_key` evidence. `diff`
# names a key its own readers do not compare in the file's coverage `detail`,
# whether or not the file also gives a row. The two sets are compared only
# where both commands treat the key as unmodelled. Every variant is placed in
# exactly one of the three groups below, so a new one must be placed too.

#: Both commands name the key: `diff` in the coverage detail, beside a row or not.
_DIFF_NAMES_THE_KEY = (
    "disabled_mcpjson_servers",
    "output_style",
    "shell_allow_rule_plus_unknown_key",
)
#: `diff` compares these as plugin grants, so the change is a row it shows,
#: not a key it names. Only the boundary rules lack them.
_DIFF_COMPARES_THE_KEY = (
    "enabled_plugins_added",
    "enabled_plugins_added_disabled",
    "enabled_plugins_true_to_false",
    "extra_known_marketplaces_only",
    "local_settings_enabled_plugins",
)
#: The Cursor reader publishes no keys it does not compare, so `diff` names no
#: Cursor key, alone or beside a row. A known gap outside #1153.
_DIFF_NAMES_NO_CURSOR_KEY = ("cursor_cli_unknown_key",)
_NOT_COMPARED = "keys this entry does not compare: "


def _diff(tmp_path: Path, range_args: list[str], *extra: str):
    """`diff` over the change `check` read: the committed range, or the working tree."""

    invoked = runner.invoke(
        app,
        ["diff", "--workspace", str(tmp_path), *(range_args or ["--base", "main"]), *extra],
        env={"NO_COLOR": "1"},
    )
    assert invoked.exit_code == 0, invoked.output
    return invoked.output


def test_every_variant_has_a_place_in_the_diff_parity_groups() -> None:
    groups = (_DIFF_NAMES_THE_KEY, _DIFF_COMPARES_THE_KEY, _DIFF_NAMES_NO_CURSOR_KEY)
    placed = [variant for group in groups for variant in group]
    assert sorted(placed) == sorted(_VARIANTS)


@pytest.mark.parametrize("mode", ["worktree", "git_range"])
@pytest.mark.parametrize(
    "variant",
    [
        *_DIFF_NAMES_THE_KEY,
        *(
            pytest.param(
                variant,
                marks=pytest.mark.xfail(
                    strict=True,
                    raises=AssertionError,
                    reason="the Cursor reader publishes no unmodelled keys, so diff names none",
                ),
            )
            for variant in _DIFF_NAMES_NO_CURSOR_KEY
        ),
    ],
)
def test_diff_names_the_unmodelled_keys_check_names(
    tmp_path: Path, variant: str, mode: str
) -> None:
    """The same change, the same keys, beside a row or alone (#1153).

    ``shell_allow_rule_plus_unknown_key`` is the #1153 shape: the allow rule
    is a row, and `diff` dropped ``outputStyle`` beside it.
    """

    path, base, head, key, *_ = _VARIANTS[variant]
    range_args = _repo(tmp_path, path, base, head, mode=mode)

    boundary = json.loads(_check(tmp_path, range_args, "agent-boundary-json").output)
    checked = sorted(
        item["evidence"]["key"]
        for item in boundary["violations"]
        if item["evidence"].get("kind") == "unknown_host_config_key"
    )
    payload = json.loads(_diff(tmp_path, range_args, "--json"))
    named = [
        sorted(item["detail"].removeprefix(_NOT_COMPARED).split(", "))
        for item in payload["coverage"]["items"]
        if item["source"] == path and (item["detail"] or "").startswith(_NOT_COMPARED)
    ]

    assert named == [checked] == [[key]]
    assert f"({_NOT_COMPARED}{key})" in _diff(tmp_path, range_args)


@pytest.mark.parametrize("variant", _DIFF_COMPARES_THE_KEY)
def test_diff_shows_a_key_it_compares_as_a_row(tmp_path: Path, variant: str) -> None:
    """Why the plugin keys are not parity cases: `diff` reads them as grants."""

    path, base, head, key, *_ = _VARIANTS[variant]
    range_args = _repo(tmp_path, path, base, head, mode="git_range")

    boundary = json.loads(_check(tmp_path, range_args, "agent-boundary-json").output)
    assert {"kind": "unknown_host_config_key", "key": key} in [
        item["evidence"] for item in boundary["violations"]
    ]
    payload = json.loads(_diff(tmp_path, range_args, "--json"))
    assert [row["subject"] for row in payload["rows"]] == [f"claude-code {path}"]
    assert [
        (item["status"], item["rows"], item["detail"])
        for item in payload["coverage"]["items"]
        if item["source"] == path
    ] == [("compared", 1, None)]


# --- the shared read/unread answer ------------------------------------------


def _row(kind: str, *, rule: str = "HOST-CONFIG-PARSE-FAILED") -> AgentResultViolatedRule:
    return AgentResultViolatedRule(
        id=rule,
        check_id=f"SHIP-{rule}",
        action="require_review",
        risk_level="medium",
        title="Host configuration could not be parsed",
        path=".claude/settings.json",
        evidence={"kind": kind},
        recommendation="Review the change.",
    )


def _claude_status(rows: list[AgentResultViolatedRule]) -> str:
    coverage = _coverage_for(
        changed_files=[".claude/settings.json"], violations=rows, issues=[]
    )
    return next(item.status for item in coverage if item.adapter == "claude_code")


def test_coverage_and_publication_read_parse_failure_rows_the_same_way(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Coverage cannot drift from publication again.

    A kind the publication predicate treats as read input is read input for
    coverage too, including one added later whose name happens to say
    ``parse`` — the substring coverage otherwise uses to spot unread content.
    """

    monkeypatch.setattr(
        codex_boundary,
        "_PARSEABLE_EVIDENCE_KINDS",
        codex_boundary._PARSEABLE_EVIDENCE_KINDS | {"parsed_unmodelled_value"},
    )
    for kind in sorted(codex_boundary._PARSEABLE_EVIDENCE_KINDS):
        rows = [_row(kind)]
        assert boundary_assessment_is_evidence_backed(rows) is True, kind
        assert violations_within_agent_actionable_band(rows) is True, kind
        assert _claude_status(rows) == "complete", kind


@pytest.mark.parametrize(
    ("rule", "kind"),
    [
        ("HOST-CONFIG-PARSE-FAILED", "json_parse_failed"),
        ("HOST-CONFIG-PARSE-FAILED", "old_json_parse_failed"),
        ("HOST-CONFIG-PARSE-FAILED", "host_config_content_unresolved"),
        ("CODEX-CONFIG-PARSE-FAILED", "toml_parse_failed"),
        ("CODEX-CONFIG-PARSE-FAILED", "codex_config_content_unresolved"),
        ("CODEX-CONFIG-PARSE-FAILED", "hooks_json_parse_failed"),
    ],
)
def test_unread_parse_failure_rows_stay_partial_and_unpublished(
    rule: str, kind: str
) -> None:
    rows = [_row(kind, rule=rule)]

    assert boundary_assessment_is_evidence_backed(rows) is False
    assert violations_within_agent_actionable_band(rows) is False
    assert _claude_status(rows) == "partial"
