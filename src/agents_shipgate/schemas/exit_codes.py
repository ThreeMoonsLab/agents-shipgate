"""The one table of process exit codes Agents Shipgate publishes (#1045).

Every published statement of what an exit code means is a projection of
:data:`EXIT_CODES`, and ``tests/test_exit_codes.py`` checks each one against
it:

- ``name``: ``.well-known/agents-shipgate.json`` → ``exit_codes``;
- ``policy``: ``schemas.contract.EXIT_CODE_POLICY``, which ``contract --json``
  and ``.well-known/agents-shipgate.json`` publish as ``exit_code_policy``;
- ``detail``: the ``STABILITY.md`` § Exit codes table, and ``docs/errors.json``
  → ``exit_codes`` without the bold markers (:func:`plain_detail`);
- ``summary``: the tables in ``README.md``, ``AGENTS.md`` and
  ``docs/agents/any-coding-agent.md`` (:func:`markdown_table`);
- ``label``: the one-line lists in the skill ``SKILL.md`` copies and
  ``docs/architecture.md`` (:func:`inline_labels`), and the list in this
  repository's ``.cursorrules``;
- ``agent_mode_error`` and ``agent_mode_message``: the error line
  ``cli.agent_mode`` adds to a handled error exit in agent mode. ``None`` marks
  a result code (``0``, ``6``, ``20``), which carries its own evidence and adds
  no line.

The same test collects every exit code the CLI raises and asserts that it is
in this table, so a new code cannot ship undocumented.

Exit ``1`` is not a contract code. Python exits ``1`` on an uncaught exception
(a traceback, which is a bug to report) and Click exits ``1`` when a run is
interrupted. No command chooses ``1``; ``bootstrap`` passes on the code of a
child step it ran, a ``1`` included.

This module imports nothing from the package, so every layer can read it.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExitCode:
    """One published exit code and each wording it is published in."""

    code: int
    #: Stable identifier. ``pass`` keeps the spelling it shipped with, though
    #: exit ``0`` is not merge permission.
    name: str
    #: A few words, for the one-line lists.
    label: str
    #: The ``exit_code_policy`` meaning ``contract --json`` publishes.
    policy: str
    #: One table cell for the README, ``AGENTS.md`` and the agent guide.
    summary: str
    #: The full rule: ``STABILITY.md`` and ``docs/errors.json``.
    detail: str
    #: The agent-mode error kind for a handled error exit; ``None`` for a
    #: result code.
    agent_mode_error: str | None = None
    #: The agent-mode ``message`` when the command supplied none.
    agent_mode_message: str | None = None


EXIT_CODES: tuple[ExitCode, ...] = (
    ExitCode(
        code=0,
        name="pass",
        label="success",
        policy="command completed; inspect JSON verdict fields for release state",
        summary=(
            "Success; the gate did not fail (with no `fail_on` in effect, advisory "
            "mode exits `0` on every decision, `blocked` included)"
        ),
        detail=(
            "Success. For `scan` and `verify`: no exit-`20` condition holds. "
            "Advisory mode with an empty resolved `fail_on` (the advisory default) "
            "therefore exits `0` on every decision, `blocked` included. Exit `0` "
            "is not merge permission."
        ),
    ),
    ExitCode(
        code=2,
        name="config_error",
        label="configuration or usage error",
        policy="configuration or CLI flag error",
        summary=(
            "Configuration or usage error (manifest missing or invalid, an option "
            "or argument rejected)"
        ),
        detail=(
            "Configuration, usage, catalog lookup or patch-payload error: the "
            "manifest is missing or invalid, an option or argument was rejected, "
            "a check id or fingerprint is unknown, or a patch is malformed "
            "(`config_error`, `config_already_exists`, `unknown_check_id`, "
            "`unknown_fingerprint`, `malformed_patch`), or a partial clone is "
            "missing the objects `diff` needs (`objects_missing`). Some commands "
            "also exit `2` instead of `3` on an input file they cannot read, "
            "among them `apply-patches --from`, `evidence-packet --from` (an "
            "invalid one too), `init --agent-instructions-kit`, `mcp audit "
            "--diff`, `preflight --host-baseline`, `registry report --control-map`, "
            "`scan --changed-files`, `scan`/`verify --policy-pack` and `trigger "
            "--changed-files`/`--diff`/`--detect-json`."
        ),
        agent_mode_error="config_error",
        agent_mode_message="The command rejected its arguments or configuration.",
    ),
    ExitCode(
        code=3,
        name="input_parse_error",
        label="input parse error",
        policy="input parse or missing artifact error",
        summary=(
            "Input parse error (file missing, malformed, path traversal blocked, "
            "file too large)"
        ),
        detail=(
            "Input parse error (`input_parse_error`): a referenced input file or "
            "output path could not be read, parsed, validated or safely resolved "
            "(missing, malformed YAML or JSON, too large, or outside its allowed "
            "root, path traversal blocked)."
        ),
        agent_mode_error="input_parse_error",
        agent_mode_message="The command could not read or validate an input.",
    ),
    ExitCode(
        code=4,
        name="other_error",
        label="other error",
        policy="other or internal error",
        summary="Other Agents Shipgate error",
        detail=(
            "Other Agents Shipgate error (`other_error`, `internal_error`), "
            "including a plugin or adapter failure under `--strict-plugins`, or "
            "an environment that cannot start Agents Shipgate at all "
            "(`environment_error`)."
        ),
        agent_mode_error="other_error",
        agent_mode_message="The command stopped before producing a result.",
    ),
    ExitCode(
        code=5,
        name="write_refused",
        label="write refused",
        policy="requested write refused; nothing written",
        summary="A requested write was refused and nothing was written (`apply-patches` only)",
        detail=(
            "A requested write was refused and nothing was written. Only "
            "`apply-patches` exits `5`: when the report names no `manifest_dir`; "
            "when a patch target is not the Shipgate manifest inside "
            "`manifest_dir` and the workspace; or when a derived declaration "
            "meets a row the manifest already answers differently, two equally "
            "compatible rows naming the same tool, or a manifest that changed "
            "since the scan. Agent mode reports it as `other_error`."
        ),
        agent_mode_error="other_error",
        agent_mode_message="The requested operation was refused.",
    ),
    ExitCode(
        code=6,
        name="baseline_integrity_failure",
        label="baseline integrity failure",
        policy="baseline integrity failure",
        summary=(
            "Baseline integrity failure: `baseline verify --strict` reported "
            "`SHIP-BASELINE-INTEGRITY-MISMATCH` (the baseline is not backed by its "
            "audit log); no other command exits `6`"
        ),
        detail=(
            "Baseline integrity failure (v0.11+): `baseline verify --strict` "
            "reported `SHIP-BASELINE-INTEGRITY-MISMATCH`, so the baseline is not "
            "backed by its audit log. No other command exits `6`; `scan` keeps "
            "using `20` for a gate failure whatever its integrity mode."
        ),
    ),
    ExitCode(
        code=20,
        name="gate_failure",
        label="gate failure",
        policy=(
            "gate failure: a fail_on match in either CI mode, a strict-mode "
            "condition, a fixture that differs from its golden or recorded "
            "expectation, or an opt-in gate flag or governance gate"
        ),
        summary=(
            "Gate failure: a blocker or finding matched `fail_on` (either mode), or "
            "strict mode saw a `blocked` or `insufficient_evidence` decision, a "
            "semantic, binding or policy evidence gap, or a `blocks_release` "
            "finding; elsewhere, `skill lint`/`security`/`review` on a `fail_on` "
            "match, `fixture verify` or `fixture run` on a fixture that differs "
            "from its golden or recorded expectation, `org status` on a governance "
            "violation, and an opt-in gate flag such as `audit --host --drift "
            "--fail-on-drift` that found a violation"
        ),
        detail=(
            "Gate failure. `scan` and `verify` exit `20` when either holds. "
            "**(1) Either mode:** a `release_decision.blockers[]` entry or an "
            "active finding has a severity in the resolved `fail_on`. **(2) Strict "
            "mode only, with or without a `fail_on` match:** the decision is "
            "`blocked` or `insufficient_evidence`; the run has a semantic, binding "
            "or policy evidence gap (a non-zero `semantic_coverage.gap_count`, "
            "`binding_coverage.gap_count` or `policy_gap_count` under "
            "`release_decision.evidence_coverage`), even where a named concern "
            "makes the decision `review_required`; or an active finding sets "
            "`blocks_release`. The resolved `fail_on` is `--fail-on` when given, "
            "else the manifest's `ci.fail_on`, else the mode's default: none in "
            "advisory, `critical` in strict. With a base, `verify` floors each "
            "knob the command line leaves open (#1024): without `--fail-on`, it "
            "adds the base manifest's declared `ci.fail_on` to the resolved list "
            "for the exit code only, in either mode, even where the change's own "
            "list (which still sets the blockers and the verdict) leaves a "
            "severity out; without `--ci-mode`, it runs strict when the base "
            "declares strict. An active finding is unsuppressed, carries no "
            "`support` or a `support` with `policy_eligible: true`, and, when a "
            "baseline is loaded, is not baseline-matched. `fixture run` exits with "
            "the code of the `scan` or `verify` it runs, and `20` when a replay "
            "fixture's verifier result differs from the one it records; `fixture "
            "verify` on a replay fixture does the same. Other commands exit `20` "
            "only on their own conditions: `skill lint`, `skill security` and "
            "`skill review` when an unsuppressed finding has a severity in their "
            "`fail_on` (`--fail-on`, else the skill config's `policy.fail_on`, "
            "else `critical` and `high` under `--ci-mode strict`, else none); "
            "`fixture verify` when a fixture's summary or release decision "
            "differs from its checked-in golden; `org status`, an opt-in "
            "governance gate, when it reports a violation; and an opt-in gate "
            "flag, without which its command is advisory and exits `0`: "
            "`baseline status --require-owner`/`--require-expiry`/"
            "`--max-age-days` on a violation, `audit --host --drift "
            "--fail-on-drift` on host-grant drift or a baseline it cannot compare "
            "(both v0.13+), `registry report --fail-on-bypass` when it lists a "
            "bypass row, `registry report --drift --fail-on-drift` when a recorded "
            "comparison found drift or could not compare or the monitoring has a "
            "gap, and `registry verify --fail-on-issue` when the registry has an "
            "issue."
        ),
    ),
)

#: The sentence every Markdown rendering of the table ends with.
NOT_A_CONTRACT_CODE = (
    "Any other code is outside the contract. Exit `1` means the run ended on an "
    "uncaught internal error (a traceback, which is a bug to report) or was "
    "interrupted."
)

_BY_CODE = {row.code: row for row in EXIT_CODES}


def exit_code(code: int) -> ExitCode:
    """The row for ``code``; ``KeyError`` when it is not a contract code."""

    return _BY_CODE[code]


def contract_codes() -> frozenset[int]:
    """Every code the contract documents."""

    return frozenset(_BY_CODE)


def exit_code_policy() -> dict[str, str]:
    """``exit_code_policy``, as ``contract --json`` and ``.well-known`` publish it."""

    return {str(row.code): row.policy for row in EXIT_CODES}


def exit_code_names() -> dict[str, str]:
    """``.well-known/agents-shipgate.json`` → ``exit_codes``."""

    return {str(row.code): row.name for row in EXIT_CODES}


def plain_detail(row: ExitCode) -> str:
    """``detail`` without Markdown emphasis, for ``docs/errors.json``."""

    return row.detail.replace("**", "")


def error_catalog_exit_codes() -> dict[str, str]:
    """``docs/errors.json`` → ``exit_codes``."""

    return {str(row.code): plain_detail(row) for row in EXIT_CODES}


def agent_mode_error_exits() -> dict[int, tuple[str, str]]:
    """Handled error exits → (agent-mode error kind, default message)."""

    return {
        row.code: (row.agent_mode_error, row.agent_mode_message or "")
        for row in EXIT_CODES
        if row.agent_mode_error is not None
    }


def markdown_table(column: str, *, rule_href: str | None = None) -> str:
    """The ``| Code | Meaning |`` table of one column, with its closing note.

    ``column`` is ``"summary"`` or ``"detail"``. ``rule_href``, when given, is
    the link to ``STABILITY.md`` § Exit codes from the rendering's directory;
    the summary tables point there for the full rule.
    """

    lines = ["| Code | Meaning |", "|---|---|"]
    lines.extend(f"| `{row.code}` | {getattr(row, column)} |" for row in EXIT_CODES)
    note = NOT_A_CONTRACT_CODE
    if rule_href is not None:
        note = f"{note} The full rule for each code: [STABILITY.md § Exit codes]({rule_href})."
    return "\n".join(lines) + "\n\n" + note


def inline_labels() -> str:
    """`` `0` success, `2` configuration or usage error, … `20` gate failure``."""

    return ", ".join(f"`{row.code}` {row.label}" for row in EXIT_CODES)


__all__ = [
    "EXIT_CODES",
    "NOT_A_CONTRACT_CODE",
    "ExitCode",
    "agent_mode_error_exits",
    "contract_codes",
    "error_catalog_exit_codes",
    "exit_code",
    "exit_code_names",
    "exit_code_policy",
    "inline_labels",
    "markdown_table",
    "plain_detail",
]
