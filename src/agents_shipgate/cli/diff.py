"""`shipgate diff` — what this change does to the agent's authority.

The engine already computes this. `audit --host --drift` compares two host
inventories and names every typed grant change; it just required a baseline
someone had committed in advance and reachable from the branch, which is
why the answer was two checkouts and a recorded file away.

This command supplies the other side from Git instead: materialise the base
tree, read it with the same host readers, and hand both inventories to the
same comparator. No manifest, no committed baseline, no verdict — the rows
are the answer, and the release decision stays where it lives (#651).
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import NoReturn

import typer

from agents_shipgate import _perf
from agents_shipgate.cli.workspace_guard import require_workspace
from agents_shipgate.core.agent_control_envelope import single_line_text
from agents_shipgate.core.capability_diff_rows import (
    ABSENT,
    ReviewChange,
    widens_outside_agent_jobs,
)
from agents_shipgate.core.host_grants import (
    HostStaticParseCache,
    build_host_boundary_snapshot,
)
from agents_shipgate.schemas.diff_versions import (
    CAPABILITY_DIFF_SCHEMA_VERSION as DIFF_SCHEMA_VERSION,
)

# 0.2 adds `unchanged_limits` (#721). 0.3 adds `coverage`, what the run
# established about each source it read or could not read (#812), and `review`,
# what the text says about the same rows: the changes it presents, the rows
# each stands for, the counters it prints, its question and its reproduction
# command (#795). Rows keep every value and the row count they published.
# 0.4 names, in `coverage`, the changed inputs this entry does not read: a
# `changed_not_read` item with its `candidate` rule, `read_sources_only` that
# is `false` while one is listed, and whether the change set was examined
# (`unread_candidates`, `unread_candidates_not_examined`) (#821). 0.4, shipped
# in 1.2.0, also publishes `comparison_status: partial`: the rows outside a
# plugin directory the comparison could not compare, with that directory as
# `coverage.items[].scope` on the limits that caused it (#808).



def _validate_host_diff_ref(ref: str, option: str) -> None:
    from agents_shipgate.cli.verify.git import _validate_ref_token
    from agents_shipgate.core.errors import ConfigError

    if not ref.strip() or ref.startswith("-"):
        label = option.removeprefix("--").capitalize()
        raise typer.BadParameter(
            f"{label} ref must be non-empty and cannot start with a dash.", param_hint=option,
        )
    try:
        _validate_ref_token(ref)
    except ConfigError as exc:
        raise typer.BadParameter(str(exc), param_hint=option) from exc


def _resolve_base(
    workspace: Path, base: str | None, head_commit: str | None, *, worktree: bool,
) -> tuple[str, str]:
    """The base ref and the merge-base commit this diff compares against."""

    from agents_shipgate.cli.verify.git import (
        _history_is_truncated,
        commit_sha,
        detect_default_base,
        merge_base_sha,
        shallow_merge_base_is_proven,
    )

    if base is not None:
        _validate_host_diff_ref(base, "--base")

    def refuse_shallow() -> None:
        from agents_shipgate.cli.agent_mode import emit_agent_mode_error_action
        from agents_shipgate.invocation import join_argv
        from agents_shipgate.schemas.diagnostics import NextAction

        command = join_argv(["git", "-C", str(workspace), "fetch", "--unshallow"])
        message = (
            f"This checkout is shallow; run {command} "
            "(or use fetch-depth: 0 in CI), then rerun diff."
        )
        # A shallow boundary is expected missing history, not a corrupt graph.
        # Keep archive validation intact and recover before scanning either side.
        # Plain stderr keeps the command copyable; Rich parameter panels can
        # split paths/flags across lines in a narrow or color-enabled terminal.
        typer.echo(message, err=True)
        emit_agent_mode_error_action(
            "config_error",
            message=message,
            exit_code=2,
            action=NextAction(kind="command", command=command, why=message),
        )
        raise typer.Exit(2)

    truncated = _history_is_truncated(workspace) is True

    # Same resolver `check` uses (#649), including its narrow local
    # fallback: a local `main` is refused while a remote exists, because the
    # remote is the authority it might be stale against, and used only where
    # the repository has no remote at all.
    requested = base or detect_default_base(
        workspace, head_commit or "HEAD", allow_local_when_no_remote=True, allow_equal_head=True
    )
    if requested is None:
        hint = " (use --base HEAD for uncommitted changes only)" if worktree else ""
        raise typer.BadParameter(
            f"No base ref could be detected. Pass --base <ref> explicitly{hint}.",
            param_hint="--base",
        )
    base_tip = commit_sha(workspace, requested)
    if base_tip is None:
        if truncated:
            # The ref is missing and history is cut: fetching is the repair,
            # and it is a more useful answer than "fetch it first".
            refuse_shallow()
        raise typer.BadParameter(
            f"Base ref {requested!r} is not available locally. Fetch it first; "
            "this command never fetches.",
            param_hint="--base",
        )
    resolved = merge_base_sha(workspace, base_tip, head_commit) if head_commit is not None else None
    if resolved is None or head_commit is None:
        if truncated:
            refuse_shallow()
        raise typer.BadParameter(
            f"No merge base between {requested!r} and {'HEAD' if worktree else head_commit}, so there is no "
            "common point to compare from.",
            param_hint="--base",
        )
    if truncated:
        # A merge can expose an older common ancestor along one parent while
        # a shallow graft hides a newer one along another. A nonempty answer
        # alone is therefore insufficient. After excluding the candidate and
        # its ancestry, every visible path from both tips must terminate: any
        # remaining root may be a graft hiding a better common ancestor.
        # HEAD/self and fully visible paths to the candidate remain usable.
        if not shallow_merge_base_is_proven(workspace, base_tip, head_commit, resolved):
            refuse_shallow()
    return requested, resolved


def _refuse_objects_missing(workspace: Path, base_ref: str, base_commit: str, *, side: str = "base") -> NoReturn:
    """Name the hydration a partial clone needs instead of a traceback (#817).

    In a `--filter=blob:none` clone only what was checked out has blobs, and in
    a `--filter=tree:0` clone only its trees too; the base tree's objects do
    not arrive until something fetches them, and Shipgate never does. The
    repair is the one `verify` names for the same `objects_missing` reason,
    worded by the same function, bound here to this workspace and to the
    remotes the clone was promised objects by. `--refetch` alone would keep the
    clone's filter and fetch no blob, which is why `--no-filter` is part of it.

    Only a remote the clone's configuration names as a promisor is put in a
    command, one ranked command per remote in configuration order. When none
    can be named, no name is supplied in its place: the one next action is a
    `review`, and the example carries a `<remote>` placeholder.
    """

    from agents_shipgate.cli.agent_mode import emit_agent_mode_error
    from agents_shipgate.cli.verify.git import (
        objects_missing_remediation,
        promisor_remotes,
    )
    from agents_shipgate.invocation import join_argv
    from agents_shipgate.schemas.diagnostics import NextAction

    fetch = ["git", "-C", str(workspace), "fetch", "--refetch", "--no-filter"]
    refused = (
        f"The {side} side of this diff, {_one_line(base_ref)} ({base_commit[:8]}), "
        "could not be read (objects_missing)"
    )
    remotes = promisor_remotes(workspace)
    if remotes:
        commands = [join_argv([*fetch, remote]) for remote in remotes]
        message = f"{refused}. " + objects_missing_remediation(commands[0])
        actions = [NextAction(kind="command", command=commands[0], why=message)]
        actions.extend(
            NextAction(
                kind="command",
                command=command,
                why=(
                    f"If `{_one_line(remotes[0])}` cannot supply the {side}'s objects, "
                    f"hydrate from `{_one_line(remote)}`, another remote this "
                    "partial clone was promised objects by, then rerun."
                ),
            )
            for remote, command in zip(remotes[1:], commands[1:], strict=True)
        )
    else:
        message = (
            f"{refused}, and no remote this partial clone was promised objects by "
            "can be named in a command. "
            + objects_missing_remediation(f"{join_argv(fetch)} <remote>")
        )
        actions = [NextAction(kind="review", why=message)]
    typer.echo(message, err=True)
    emit_agent_mode_error(
        "objects_missing",
        message=message,
        exit_code=2,
        next_action=actions[0].to_legacy_string(),
        next_actions=[action.model_dump(mode="json") for action in actions],
    )
    raise typer.Exit(2)


def _one_line(value: object) -> str:
    return single_line_text(str(value))


def _render_table(changes: list[ReviewChange]) -> list[str]:
    """Two lines per change: the fact, then why it matters.

    One line per row put `why` in a seventh column and ran to about 190
    characters, so the column a reviewer most needs was the one their
    terminal wrapped or truncated.

    Every field carries repository text — a step name, a `uses:` value, a
    permission rule — so each is rendered on one line: a newline, escape or
    bidi control inside one is shown, and cannot print a row of its own.

    A change is usually one row. A replaced or moved permission rule the
    engine linked is one change with its before and after (#795).
    """

    severity_width = max(len(_one_line(change.severity)) for change in changes)
    direction_width = max(len(_one_line(change.direction)) for change in changes)
    indent = " " * (severity_width + direction_width + 5)
    lines: list[str] = []
    for change in changes:
        marker = "⚠" if change.expands else " "
        before, after = _one_line(change.before), _one_line(change.after)
        if change.change is not None:
            transition = _one_line(change.change)
        elif change.before != ABSENT and change.after != ABSENT:
            transition = f"{before} → {after}"
        else:
            transition = after if change.before == ABSENT else f"{before} → gone"
        lines.append(
            f"{marker} {_one_line(change.severity).ljust(severity_width)}  "
            f"{_one_line(change.direction).ljust(direction_width)}  {_one_line(change.subject)}"
        )
        lines.append(f"{indent}{transition}")
        lines.append(f"{indent}{_one_line(change.why)}")
        lines.append("")
    return lines[:-1]


def _echo_coverage(comparison, *, blank_before: bool = True) -> bool:
    """Print "What this run established" after a blank line; true if anything printed (#812).

    ``blank_before=False`` where the line just printed was already blank.
    """

    from agents_shipgate.report.host_comparison import coverage_lines

    lines = coverage_lines(comparison, bullet="  ")
    if lines and blank_before:
        typer.echo("")
    for line in lines:
        typer.echo(line)
    return bool(lines)


def _echo_references(
    comparison, *, blank_before: bool = False, refused: bool = False,
    committed_command: str | None = None,
) -> None:
    """Print the compared commits and the command that reads them again (#812 follow-up).

    On every result this command produces, not only one with a change: a
    reviewer handed "no static host-grant changes detected" or a refusal needs
    the compared commits and the rerun most of all, and until now the two
    results that said the least were also the two that said nothing about
    where the answer came from. The lines are the ones a result with changes
    prints, from the same function.

    With ``refused``, the commits are labelled as this run's inputs, so the
    line does not read `Compared:` four lines under `Cannot compare against …`.
    """

    from agents_shipgate.report.host_comparison import (
        REFUSED_REFERENCE_LABEL,
        comparison_reference_lines,
    )

    lines = comparison_reference_lines(
        comparison, label=REFUSED_REFERENCE_LABEL if refused else "Compared"
    )
    if lines and committed_command is not None:
        lines[-1] = f"Reproduce: {committed_command}"
    if lines and blank_before:
        typer.echo("")
    for line in lines:
        typer.echo(line)


def _host_refs(workspace: Path, head: str | None) -> tuple[Path, str | None, str | None]:
    from agents_shipgate.cli.verify.git import commit_sha, ensure_git_workspace
    from agents_shipgate.core.errors import ConfigError

    try:
        workspace = ensure_git_workspace(workspace)
    except ConfigError as exc:
        raise typer.BadParameter(str(exc), param_hint="--workspace") from exc
    if head is not None:
        _validate_host_diff_ref(head, "--head")
    head_commit = commit_sha(workspace, head if head is not None else "HEAD")
    if head is not None and head_commit is None:
        raise typer.BadParameter(f"Head ref {head!r} is not available locally.", param_hint="--head")
    compared_head = head_commit if head is not None else None
    return workspace, head_commit, compared_head


def run_capability_diff(
    *,
    workspace: Path,
    base: str | None,
    json_output: bool,
    head: str | None = None,
) -> int:
    require_workspace(workspace)
    from agents_shipgate.cli.diff_notice import application_notice, notice_line
    from agents_shipgate.cli.verify.changed_inputs import comparison_changed_inputs
    from agents_shipgate.cli.verify.git import (
        PromisedObjectsMissingError,
        archive_fetched_tree,
        blob_path_identities,
        blob_path_unchanged,
        tree_path_absent,
        unread_link_prover,
    )
    from agents_shipgate.cli.verify.host_tree import materialize_host_tree
    from agents_shipgate.core.host_comparison import REPRODUCE_PROGRAM, compare_host_inventories

    workspace, head_commit, compared_head = _host_refs(workspace, head)
    with _perf.phase("diff.resolve_base"):
        base_ref, base_commit = _resolve_base(workspace, base, head_commit, worktree=head is None)

    with tempfile.TemporaryDirectory(prefix="shipgate-diff-base-") as scratch:

        def read_commit(side: str, ref: str, commit: str):
            tree = Path(scratch) / side
            tree.mkdir()
            try:
                with _perf.phase(f"diff.{side}_materialize"):
                    tree, snapshot = materialize_host_tree(
                        workspace, commit, tree, archive=archive_fetched_tree,
                    )
            except PromisedObjectsMissingError:
                _refuse_objects_missing(workspace, ref, commit, side=side)
            if snapshot is not None:
                return snapshot
            with _perf.phase(f"diff.{side}_snapshot"):
                return build_host_boundary_snapshot(
                    tree, cache=HostStaticParseCache(reference_workspace=workspace),
                )

        if head is not None and compared_head is not None:
            head_snapshot = read_commit("head", head, compared_head)
        else:
            with _perf.phase("diff.head_snapshot"):
                head_snapshot = build_host_boundary_snapshot(workspace, cache=HostStaticParseCache())
        base_snapshot = read_commit("base", base_ref, base_commit)

    with _perf.phase("diff.changed_inputs"):
        changed_inputs = comparison_changed_inputs(workspace, base_commit, compared_head)

    # One comparison for diff, verify and check (#721).
    with _perf.phase("diff.compare"):
        comparison = compare_host_inventories(
            base_snapshot.inventory,
            head_snapshot.inventory,
            head_kind="commit" if compared_head is not None else "worktree",
            base_commit=base_commit,
            head_commit=head_commit,
            unchanged=lambda source: blob_path_unchanged(workspace, base_commit, compared_head, source),
            absent=lambda path: tree_path_absent(workspace, base_commit, compared_head, path),
            unchanged_link=unread_link_prover(workspace, base_commit, compared_head),
            identities=lambda paths: blob_path_identities(workspace, base_commit, compared_head, paths),
            changed_inputs=changed_inputs,
            plugin_scopes=(base_snapshot.plugin_scopes, head_snapshot.plugin_scopes),
        )
    committed_command = None
    target = "working tree"
    if compared_head is not None:
        committed_command = f"{REPRODUCE_PROGRAM} diff --base {base_commit} --head {compared_head}"
        target = f"{_one_line(head)} ({compared_head[:8]})"
        if comparison.review is not None:
            comparison.review.reproduce_command = committed_command

    rows = list(comparison.rows)
    limits = [limit.model_dump(mode="json") for limit in comparison.unchanged_limits]
    payload = {
        "comparison_status": comparison.comparison_status,
        "incomparable_reasons": comparison.incomparable_reasons,
    }

    notice = application_notice(
        workspace, base_commit, head_commit, worktree=compared_head is None, inputs=changed_inputs,
    )
    if json_output:
        with _perf.phase("diff.render"):
            typer.echo(
                json.dumps(
                    {
                        "capability_diff_schema_version": DIFF_SCHEMA_VERSION,
                        "workspace": str(workspace.resolve()),
                        "base_ref": base_ref,
                        "base_commit": base_commit,
                        **({"head_ref": head, "head_commit": compared_head} if compared_head is not None else {}),
                        "comparison_status": payload.get("comparison_status"),
                        "incomparable_reasons": payload.get("incomparable_reasons") or [],
                        "rows": [row.as_dict() for row in rows],
                        "unchanged_limits": limits,
                        "coverage": (
                            comparison.coverage.model_dump(mode="json")
                            if comparison.coverage is not None
                            else None
                        ),
                        # The same block `verifier.json` publishes, so the two
                        # answer alike, and the counters here are the ones the text
                        # prints below (#795).
                        "review": (
                            comparison.review.model_dump(mode="json")
                            if comparison.review is not None
                            else None
                        ),
                        **({"other_surface": notice} if notice else {}),
                        "static_analysis_only": True,
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
        return 0

    if notice:
        typer.echo(notice_line(notice))
    partial = payload.get("comparison_status") == "partial"
    if payload.get("comparison_status") != "comparable" and not partial:
        typer.echo(
            f"Cannot compare against {_one_line(base_ref)}: "
            + "; ".join(_one_line(reason) for reason in payload.get("incomparable_reasons") or [])
        )
        typer.echo(
            "This is an input limit, not a finding about the change. Nothing "
            "below is a claim that the change is safe."
        )
        if compared_head is None and any(
            failure.reason == "resource_bound_exceeded" and failure.phase == "inventory_enumeration"
            for failure in head_snapshot.input_failures.values()
        ):
            typer.echo("Use --head HEAD to compare the committed host inputs.")
        _echo_coverage(comparison)
        _echo_references(comparison, blank_before=True, refused=True, committed_command=committed_command)
        return 0

    if partial:
        from agents_shipgate.report.host_comparison import partial_scope_lines

        # Never the comparable headline (#808): what was not compared is
        # named before any row, and a zero-row result is never "no change".
        typer.echo(
            f"Partial comparison against {_one_line(base_ref)} ({base_commit[:8]}) "
            f"-> {target}: "
            + "; ".join(_one_line(reason) for reason in payload.get("incomparable_reasons") or [])
        )
        for line in partial_scope_lines(comparison):
            typer.echo(line)
    else:
        typer.echo(
            f"Agent capability diff  {_one_line(base_ref)} ({base_commit[:8]}) -> {target}"
        )
    typer.echo("")
    if limits:
        typer.echo(
            "Not compared: unchanged in this change and not read, so no claim is made about them:"
        )
        for limit in limits:
            typer.echo(
                f"  {_one_line(limit['host'])} {_one_line(limit['source'])} — "
                f"{_one_line(limit['limit'])}"
            )
        typer.echo("")
    if not rows:
        if not partial:
            from agents_shipgate.report.host_comparison import (
                NO_CHANGE_HEADLINE,
                not_compared_headline,
            )

            # A settings file that changed with no row is named, never
            # presented as no change (#1027).
            typer.echo(not_compared_headline(comparison) or NO_CHANGE_HEADLINE)
        # A partial result already said, above, that it is not a no-change
        # answer, and a blank line followed it; its block names what was and
        # was not compared.
        _echo_coverage(comparison, blank_before=not partial)
        _echo_references(comparison, blank_before=True, committed_command=committed_command)
        return 0
    from agents_shipgate.report.host_comparison import (
        permission_guidance_lines,
        presented_changes,
        review_question,
    )

    changes = presented_changes(comparison)
    for line in _render_table(changes):
        typer.echo(line)
    typer.echo("")
    widened = sum(1 for change in changes if change.expands)
    # A workflow token widened outside every agent job is still a widening,
    # counted apart: it is not what the agent may do (#1011). The two counts
    # add up to `review.summary.widenings`.
    outside = sum(1 for change in changes if widens_outside_agent_jobs(change.expands, change.why))
    widenings = [
        *([f"{widened - outside} widening what the agent may do"] if widened - outside else []),
        *([f"{outside} widening a workflow job's token outside any agent job"] if outside else []),
    ]
    typer.echo(
        # The three numbers `--json`'s `review.summary` publishes: a linked
        # replacement or move is one change, and `rows` stays the row count.
        f"{len(changes)} change(s)"
        + (f" from {len(rows)} rows" if len(rows) != len(changes) else "")
        + (f", {', '.join(widenings)} (⚠)" if widenings else "")
        + "."
    )
    typer.echo(
        "Static configuration only: this is what the files permit, not what "
        "the agent did. No verdict is implied."
    )
    if _echo_coverage(comparison):
        typer.echo("")
    typer.echo(review_question(changes))
    _echo_references(comparison, committed_command=committed_command)
    for line in permission_guidance_lines(comparison):
        typer.echo(line)
    return 0


def diff(
    workspace: Path = typer.Option(
        Path("."),
        "--workspace",
        help="Checkout to compare; paths inside a checkout resolve to its repository root.",
    ),
    base: str | None = typer.Option(
        None,
        "--base",
        help=(
            "Base ref. Defaults to the detected default branch; the "
            "comparison runs from its merge base with the selected head ref."
        ),
    ),
    application: bool = typer.Option(
        False,
        "--application",
        help=(
            "Compare OpenAI Agents SDK or Google ADK wiring across committed refs. "
            "No manifest required. Advisory comparison with no merge verdict."
        ),
    ),
    head: str | None = typer.Option(None, "--head", help="Committed head ref. Without it, host mode reads the working tree and application mode uses HEAD."),
    scope: str | None = typer.Option(None, "--scope", help="Application directory relative to the repository; derived from the change when omitted."),
    base_scope: str | None = typer.Option(None, "--base-scope", help="Old application directory for an explicitly selected scope move."),
    max_python_files: int | None = typer.Option(None, "--max-python-files", min=1, help="Application discovery parse bound."),
    json_output: bool = typer.Option(False, "--json", help="Emit the rows as JSON."),
) -> None:
    """Review changed coding-agent grants or application-agent wiring.

    Host mode shows one row per changed grant with before and after values and why it matters.
    """

    if application:
        from agents_shipgate.cli.application_diff import run_application_diff
        from agents_shipgate.core.errors import ConfigError, InputParseError
        try:
            code = run_application_diff(workspace=workspace, base=base, head=head or "HEAD",
                                        scope=scope, base_scope=base_scope,
                                        max_python_files=max_python_files if max_python_files is not None else 1000, json_output=json_output)
        except (ConfigError, InputParseError) as exc:
            from agents_shipgate.cli.agent_mode import emit_agent_mode_error
            typer.echo(f"Application comparison could not read its inputs: {exc}", err=True)
            emit_agent_mode_error("input_parse_error" if isinstance(exc, InputParseError) else "config_error", message=str(exc), exit_code=2)
            raise typer.Exit(2) from exc
        raise typer.Exit(code)
    if scope is not None or base_scope is not None or max_python_files is not None:
        raise typer.BadParameter("--scope, --base-scope and --max-python-files require --application.")
    raise typer.Exit(
        run_capability_diff(workspace=workspace, base=base, head=head, json_output=json_output)
    )


__all__ = ["diff", "run_capability_diff", "DIFF_SCHEMA_VERSION", "ABSENT"]
