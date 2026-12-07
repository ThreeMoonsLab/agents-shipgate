"""Compare the host inventories selected by a caller, without creating policy."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from agents_shipgate.core.boundary_registry import (
    is_claude_plugin_manifest_path,
    is_claude_plugin_marketplace_path,
    is_host_configuration_location,
)
from agents_shipgate.core.capability_diff_rows import (
    CapabilityDiffRow,
    capability_diff_rows,
    review_changes,
    review_grant_evidence,
    review_question,
)
from agents_shipgate.core.hook_script_reference import NO_REPOSITORY_REFERENCE_LIMITS
from agents_shipgate.core.host_grants import (
    _CLAUDE_PROJECT_SETTINGS_SOURCES,
    _PATH_REDACTION_MARKER,
    DISPLAY_ONLY_ARTIFACT_FIELDS,
    LOADED_HOOK_BASES,
    PluginScopeFacts,
    _issue_source_label,
    build_host_comparison_payload,
    build_host_drift_payload,
    hook_dependency_issues,
    hook_dependency_limits,
    hook_loading_basis,
    host_comparison_baseline,
    host_grants_sha256,
    inventory_is_complete,
    normalized_host_grants,
    public_host_path,
    without_hook_dependency_bytes,
    without_host_sources,
)
from agents_shipgate.core.permission_review import permission_review_guidance
from agents_shipgate.core.unread_inputs import (
    ChangedInputs,
    UnreadDiscovery,
    discover_unread_inputs,
)
from agents_shipgate.schemas.host_comparison import (
    BLOCKING_SOURCE_IDENTITY_NOTES,
    COVERAGE_LIMIT_ORDER,
    MAX_COVERAGE_ITEMS,
    HostComparison,
    HostComparisonCoverage,
    HostComparisonCoverageItem,
    HostComparisonReview,
    HostComparisonReviewChange,
    HostComparisonReviewSummary,
)

#: Coverage's identity question (#812): every path it asks about, in one call,
#: to ``True`` (bytes proven identical), ``False`` (shown to differ) or
#: ``None`` (neither shown). A path left out of the answer reads ``None``.
IdentityAnswers = Callable[[Sequence[str]], Mapping[str, "bool | None"]]

#: Blocking issue kinds an unchanged source may carry without refusing the
#: comparison (#721). `unreadable` is deliberately absent: an unchanged symlink
#: whose in-tree target changed would read as an unchanged limit and hide the
#: change it points to, and a link the reader does not read through (#700) is
#: `unreadable` with no target read on either side. A source reached through
#: a link the reader does read through qualifies only when ``unchanged`` proves
#: the link and the file it lands on both unchanged (#822). An `unreadable`
#: in-tree directory link qualifies only through ``unchanged_link`` (#1004).
UNCHANGED_LIMIT_ISSUE_KINDS = frozenset({"unsupported", "parse_failed"})

#: ``unchanged_limits[].detail`` of an unread in-tree directory link proven
#: unchanged (#1004), in place of the reader's advice to replace the link,
#: which no longer applies to a limit the comparison compares past.
UNCHANGED_LINK_DETAIL = (
    "An in-tree directory link this entry does not read through. Git shows the "
    "link and the directory it names identical in base and head, with no link "
    "beneath it, and no path at or beneath it is one a host reads for agent "
    "configuration, so it was not compared."
)


def unchanged_limits(
    before: dict[str, Any],
    after: dict[str, Any],
    unchanged: Callable[[str], bool],
    absent: Callable[[str], bool] | None = None,
    unchanged_link: Callable[[str], bool] | None = None,
) -> list[dict[str, str]] | None:
    """The limits both inventories share and the change did not touch, or ``None``.

    ``None`` whenever any partial or experimental coverage is not explained by
    such a limit: an issue only one side has, an issue of another kind, a
    source that changed or whose identity cannot be proven, or a host whose
    coverage differs between the two sides.

    ``absent`` answers whether nothing is at a repository path on either side;
    it only lets a selected hook script both sides report missing be named
    (#702), and anything short of proof is ``False``.

    ``unchanged_link`` answers whether an ``unreadable`` source is an in-tree
    directory link the reader does not read through, identical on both sides
    by Git identity together with the directory it names, and with no path at
    or beneath it that a host reads for agent configuration (#1004). Only then
    is such a limit named. A link at a configuration location is never named,
    whatever the answer, so configuration cannot be moved behind a link.
    Without it, ``unreadable`` refuses as it always has.
    """

    def blocking(inventory: dict[str, Any]) -> dict[tuple[str, str, str], dict[str, Any]]:
        return {
            (str(issue["kind"]), str(issue["host"]), str(issue["source"])): issue
            for issue in inventory.get("issues", [])
            if issue.get("blocking")
        }

    base_issues, head_issues = blocking(before), blocking(after)
    if set(base_issues) != set(head_issues):
        return None
    scripts = _same_script_limits(before, after)
    limits: list[dict[str, str]] = []
    for key in sorted(base_issues):
        kind, host, source = key
        detail = str(head_issues[key]["message"])
        if key in scripts:
            # A selected hook script both sides failed to read alike (#702):
            # unchanged exactly when the file the host would run is, through
            # any in-tree link on its path (#822), or when it is on neither.
            if not _script_unchanged(*scripts[key], unchanged, absent):
                return None
        elif kind == "unreadable":
            # An in-tree directory link the reader leaves unread (#1004):
            # unchanged with the directory it names, and holding no
            # configuration. Anything else unreadable still refuses.
            if (
                unchanged_link is None
                or is_host_configuration_location(source)
                or not unchanged_link(source)
            ):
                return None
            detail = UNCHANGED_LINK_DETAIL
        elif kind not in UNCHANGED_LIMIT_ISSUE_KINDS or not unchanged(source):
            return None
        limits.append({"host": host, "limit": kind, "source": source, "detail": detail})

    base_coverage = {item["host"]: item for item in before.get("host_coverage", [])}
    head_coverage = {item["host"]: item for item in after.get("host_coverage", [])}
    if set(base_coverage) != set(head_coverage):
        return None
    for host in sorted(base_coverage):
        status = base_coverage[host].get("status")
        if status != head_coverage[host].get("status"):
            return None
        if status == "complete":
            continue
        if status == "partial":
            # Partial coverage comes only from a blocking issue on that host,
            # and every one of those qualified above.
            if not any(limit["host"] == host for limit in limits):
                return None
            continue
        if status == "experimental":
            sources = sorted(set(base_coverage[host].get("sources_observed", [])))
            if not sources or sources != sorted(set(head_coverage[host].get("sources_observed", []))):
                return None
            if not all(unchanged(source) for source in sources):
                return None
            limits.extend(
                {
                    "host": host,
                    "limit": "experimental_coverage",
                    "source": source,
                    "detail": f"{host} coverage is experimental; this unchanged source was not compared",
                }
                for source in sources
            )
            continue
        return None
    return limits


def _script_limit_keys(inventory: dict[str, Any]) -> dict[tuple[str, str, str], tuple[str, str]]:
    """Each selected hook script limit issue, by its issue key, to ``(host, path)`` (#702)."""

    ids = hook_dependency_issues(inventory)
    return {
        (str(issue["kind"]), str(issue["host"]), str(issue["source"])): ids[str(issue["issue_id"])]
        for issue in inventory.get("issues", [])
        if str(issue.get("issue_id")) in ids
    }


def _same_script_limits(
    before: dict[str, Any], after: dict[str, Any]
) -> dict[tuple[str, str, str], tuple[str, str]]:
    """Script limit issues both sides raise for the same script with the same limit, to ``(path, limit)``."""

    base, head = _script_limit_keys(before), _script_limit_keys(after)
    base_limits, head_limits = hook_dependency_limits(before), hook_dependency_limits(after)
    return {
        key: (script[1], base_limits[script])
        for key, script in base.items()
        if head.get(key) == script
        and script in base_limits
        and base_limits.get(script) == head_limits.get(script)
    }


def _script_unchanged(
    path: str,
    limit: str,
    unchanged: Callable[[str], bool] | None,
    absent: Callable[[str], bool] | None,
) -> bool:
    """Whether a script limit both sides share is proven not to hide a change (#702).

    The file the host would run is the same on both sides, or, where both
    sides found it missing, nothing is at its path on either side: a script
    in neither commit cannot have been changed by the change. A script
    present on one side only, as an ignored or untracked file or behind a
    gitlink, is not.
    """

    if unchanged is not None and unchanged(path):
        return True
    return limit == "missing_input" and absent is not None and absent(path)


def without_untouched_script_limits(
    before: dict[str, Any], after: dict[str, Any], touched: Callable[[str], bool]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Both inventories without the bytes of each limited hook script the change does not touch (#702).

    For a route that cannot name a limit (`check`, a provided diff): such a
    script is left out of the comparison on both sides rather than refusing
    it, as before scripts were read, and the route reviews a script the
    change touches itself. A touched one keeps its limit.
    """

    left_out = {
        script
        for inventory in (before, after)
        for script in hook_dependency_limits(inventory)
        if not touched(script[1])
    }
    if not left_out:
        return before, after

    def without(inventory: dict[str, Any]) -> dict[str, Any]:
        issues = hook_dependency_issues(inventory)
        return without_hook_dependency_bytes(
            inventory,
            issue_ids={issue for issue, script in issues.items() if script in left_out},
            dependencies=left_out,
        )

    return without(before), without(after)


def _withheld_scripts(
    before: dict[str, Any],
    after: dict[str, Any],
    unchanged: Callable[[str], bool] | None,
    absent: Callable[[str], bool] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[tuple[str, str], str]] | None:
    """Both inventories without the bytes of each script a limit leaves unproven (#702 review).

    A selected hook script either side could not read is compared no further,
    unless both sides carry the same limit on it and :func:`_script_unchanged`
    proves it hides no change, which :func:`unchanged_limits` names.
    Only that script's bytes are withheld: its declaring hook, and every other
    grant, is still compared. Returns both inventories and ``{(side, issue
    id): the script's path}``, or ``None`` when no script is withheld.
    """

    base, head = hook_dependency_issues(before), hook_dependency_issues(after)
    shared = dict(_same_script_limits(before, after).values())
    withheld = {
        script
        for script in {*base.values(), *head.values()}
        if not (
            script[1] in shared
            and _script_unchanged(script[1], shared[script[1]], unchanged, absent)
        )
    }
    if not withheld:
        return None
    scope_of = {
        (side, issue_id): script[1]
        for side, ids in (("base", base), ("head", head))
        for issue_id, script in ids.items()
        if script in withheld
    }
    return (
        without_hook_dependency_bytes(
            before, issue_ids={key[1] for key in scope_of if key[0] == "base"}, dependencies=withheld
        ),
        without_hook_dependency_bytes(
            after, issue_ids={key[1] for key in scope_of if key[0] == "head"}, dependencies=withheld
        ),
        scope_of,
    )


#: The one unresolved instruction structure a comparison may leave uncompared
#: beside the rest (#973): a plain instruction document (``AGENTS.md``,
#: ``AGENTS.override.md``, ``CLAUDE.md``) refused only because its text is past
#: the classifier's size bound. Read within the bound, that profile is
#: ``guidance`` with one digest whatever the text says, and the reader
#: publishes no grant for it, so no other source's grant can depend on what it
#: says. Every other unresolved structure keeps refusing: a skill or command
#: can declare ``allowed-tools`` and ``hooks``, a Cursor rule its activation,
#: a role this entry does not read anything at all, and a NUL byte or text
#: that could not be captured whole is not "readable but long".
_WITHHOLDABLE_DOCUMENT = {
    "profile": "plain_instruction/v1",
    "status": "unresolved",
    "reason": "instruction_text_limit",
}


def _withholdable_document(artifact: dict[str, Any]) -> bool:
    """Whether one artifact is a plain instruction document past the size bound, read directly (#973)."""

    structure = artifact.get("instruction_structure") or {}
    return (
        artifact.get("kind") == "instructions"
        and artifact.get("parse_status") == "unsupported"
        and not artifact.get("resolved_through")
        and all(structure.get(key) == value for key, value in _WITHHOLDABLE_DOCUMENT.items())
    )


def _withheld_documents(
    before: dict[str, Any],
    after: dict[str, Any],
    unchanged: Callable[[str], bool] | None,
) -> tuple[dict[str, Any], dict[str, Any], dict[tuple[str, str], str]] | None:
    """Both inventories without each plain instruction document only its size bound refused (#973).

    The document is left uncompared on both sides and its path is the scope a
    ``partial`` comparison names. It qualifies only when every one of these
    holds, and is otherwise left to refuse the comparison as before:

    - both sides publish it at the same path, read directly (no in-tree link,
      #700/#822), for the same hosts, and every blocking issue either side
      raises at that path is ``unsupported`` from such an artifact — so it is
      neither added nor removed, unreadable, parse-failed, behind a link, or
      a skill, command, Cursor rule or unread role at a familiar name;
    - its path publishes as itself, so the scope names that file;
    - no hook names it as a script whose bytes are compared (#702), and no
      grant but its own instruction grant is published at its path;
    - ``unchanged`` does not prove it identical: an unchanged one is named in
      ``unchanged_limits`` exactly as #721 names it, and a comparison that
      is otherwise complete stays ``comparable``.

    Returns both inventories and ``{(side, issue id): the document's path}``,
    or ``None`` when no document is withheld.
    """

    def documents(inventory: dict[str, Any]) -> dict[str, tuple[frozenset[str], frozenset[str]]]:
        """``{path: (hosts, blocking issue ids)}`` for each withholdable document."""

        published: dict[str, list[dict[str, Any]]] = {}
        for artifact in inventory.get("artifacts", []):
            published.setdefault(str(artifact.get("path")), []).append(artifact)
        raised: dict[str, list[dict[str, Any]]] = {}
        for issue in inventory.get("issues", []):
            if issue.get("blocking"):
                raised.setdefault(str(issue.get("source")), []).append(issue)
        found: dict[str, tuple[frozenset[str], frozenset[str]]] = {}
        for path, issues in raised.items():
            artifacts = published.get(path, [])
            hosts = frozenset(str(artifact.get("host")) for artifact in artifacts)
            if (
                artifacts
                and all(_withholdable_document(artifact) for artifact in artifacts)
                and all(issue.get("kind") == "unsupported" for issue in issues)
                and {str(issue.get("host")) for issue in issues} == hosts
            ):
                found[path] = (hosts, frozenset(str(issue["issue_id"]) for issue in issues))
        return found

    base, head = documents(before), documents(after)
    # A hook script's bytes are an input of its hook's grant (#702), and
    # withholding a path withholds every grant published there, so only the
    # document's own instruction grant may name it.
    depended_on = {
        str(entry["path"])
        for inventory in (before, after)
        for grant in inventory.get("grants", [])
        for entry in grant.get("script_inputs") or []
        if entry.get("path")
    } | {
        str(grant.get("source"))
        for inventory in (before, after)
        for grant in inventory.get("grants", [])
        if grant.get("kind") != "instruction_trust_root"
    }
    paths = {
        path
        for path in base.keys() & head.keys()
        if base[path][0] == head[path][0]
        and _bounded(path)
        and public_host_path(path) == path
        and path not in depended_on
        and not (unchanged is not None and unchanged(path))
    }
    if not paths:
        return None

    def withheld(source: str) -> bool:
        return source in paths

    scope_of = {
        (side, issue_id): path
        for side, found in (("base", base), ("head", head))
        for path in paths
        for issue_id in found[path][1]
    }
    return (
        without_host_sources(
            before, issue_ids={key[1] for key in scope_of if key[0] == "base"}, withheld=withheld
        ),
        without_host_sources(
            after, issue_ids={key[1] for key in scope_of if key[0] == "head"}, withheld=withheld
        ),
        scope_of,
    )


def _script_differences_not_shown(
    before: dict[str, Any], after: dict[str, Any], identities: IdentityAnswers | None
) -> dict[str, Any]:
    """``after``, reading as ``before`` each script whose bytes differ only as a checkout may make them.

    Script bytes are captured raw: the base from its Git blob, a working tree
    from the file a checkout wrote, which ``eol=crlf`` or ``core.autocrlf``
    converts (#702 review). A difference ``identities`` neither shows nor
    rules out is then no row, and coverage asks the same question again and
    names the script ``unchanged_not_proven``. Only the comparison reads the
    result; the published inventory digests are of what was read.
    """

    def readings(inventory: dict[str, Any]) -> dict[tuple[str, str], tuple[Any, Any]]:
        return {
            (str(grant["host"]), str(entry["path"])): (entry.get("sha256"), entry.get("size_bytes"))
            for grant in inventory.get("grants", [])
            for entry in grant.get("script_inputs") or []
            if entry.get("path") and entry.get("sha256")
        }

    base, head = readings(before), readings(after)
    differing = {key for key in base.keys() & head.keys() if base[key] != head[key]}
    if identities is None or not differing:
        return after
    answers = identities(sorted({path for _host, path in differing}))
    unproven = {key for key in differing if answers.get(key[1]) is None}
    if not unproven:
        return after
    base_artifacts = {
        (str(item["host"]), str(item["path"])): item
        for item in before.get("artifacts", [])
        if item.get("kind") == "hook_script"
    }

    def entry_as_base(host: str, entry: dict[str, Any]) -> dict[str, Any]:
        key = (host, str(entry.get("path")))
        if key not in unproven or not entry.get("sha256"):
            return entry
        sha256, size_bytes = base[key]
        return {**entry, "sha256": sha256, "size_bytes": size_bytes}

    return {
        **after,
        "grants": [
            {
                **grant,
                "script_inputs": [
                    entry_as_base(str(grant["host"]), entry) for entry in grant["script_inputs"]
                ],
            }
            if grant.get("script_inputs")
            else grant
            for grant in after.get("grants", [])
        ],
        "artifacts": [
            base_artifacts.get((str(item["host"]), str(item["path"])), item)
            if item.get("kind") == "hook_script" and (str(item["host"]), str(item["path"])) in unproven
            else item
            for item in after.get("artifacts", [])
        ],
    }


#: Unresolved references that establish no repository file (#702): a bare
#: command with no path-shaped argument, an absolute path outside the
#: workspace, or a hook no host is established to load.
_NO_SCRIPT_TO_NAME = NO_REPOSITORY_REFERENCE_LIMITS | {"hook_selection_not_established"}
#: How many unresolved handlers one coverage item's detail names.
_UNRESOLVED_NAMED = 3


def _unresolved_script_facts(
    before: dict[str, Any],
    after: dict[str, Any],
    changed_inputs: ChangedInputs | None,
) -> dict[tuple[str, str, str, str | None], dict[str, Any]]:
    """Selected executable declarations whose script could not be resolved (#702, #1084).

    One ``script_not_resolved`` item per declaring file, side and host: a
    hook the host loads names a command, such as an interpreter wrapper or a
    conditional expansion, whose script this entry does not follow, so a
    change to that script would show nowhere. Named only while the change
    could touch it: the changed-file set could not be listed, or it holds the
    declaring file or a file no reader of this entry read. Never a row, a
    widening or a limit.
    """

    paths = None if changed_inputs is None else changed_inputs.paths
    read = _read_by_entry(before, after)
    files: dict[str, set[str]] = {}
    for inventory in (before, after):
        for artifact in inventory.get("artifacts", []):
            files.setdefault(str(artifact["host"]), set()).add(str(artifact["path"]))
    found: dict[tuple[str, str], dict[str, set[str]]] = {}
    for side, inventory in (("base", before), ("head", after)):
        for grant in inventory.get("grants", []):
            if grant.get("kind") == "hook" and hook_loading_basis(grant) not in LOADED_HOOK_BASES:
                continue
            for entry in grant.get("script_inputs") or []:
                limit = entry.get("limit")
                if entry.get("path") or not limit or limit in _NO_SCRIPT_TO_NAME:
                    continue
                if grant.get("kind") == "command_setting":
                    where = f"command setting {grant['setting']}"
                elif limit in {"unsupported_hook_shape", "handler_bound_exceeded"}:
                    where = str(grant["event"])
                else:
                    where = f"{grant['event']} handler {entry['handler']}"
                host = str(grant["host"])
                key = (host, _file_of(str(grant["source"]), files.get(host, set())))
                found.setdefault(key, {}).setdefault(f"{where} ({limit})", set()).add(side)
    facts: dict[tuple[str, str, str, str | None], dict[str, Any]] = {}
    for (host, source), named in sorted(found.items()):
        touched = paths is None or any(
            public_host_path(path) == source or not read(path) for path in paths
        )
        if not touched:
            continue
        sides = set().union(*named.values())
        side = "both" if sides == {"base", "head"} else next(iter(sides))
        shown = sorted(named)
        detail = "; ".join(shown[:_UNRESOLVED_NAMED])
        if len(shown) > _UNRESOLVED_NAMED:
            detail += f"; {len(shown) - _UNRESOLVED_NAMED} more"
        item = facts.setdefault(
            (source, "script_not_resolved", side, detail),
            {
                "source": source,
                "hosts": set(),
                "side": side,
                "status": "script_not_resolved",
                "rows": 0,
                "detail": detail,
            },
        )
        item["hosts"].add(host)
    return facts


def _shows_a_change_no_row_shows(item: dict[str, Any]) -> bool:
    """Whether an item names a change no row describes, so it ranks with those (#812).

    A changed file with no row, and a script no row can show (#702). A file
    whose rows sit beside keys no reader compares that changed is one too
    (#1153): its rows show only what they compare, and those keys show
    nowhere else, so the cap must not count them away behind files the
    entries already name.
    """

    return item["status"] in {
        "changed_without_grant_change", "changed_without_rows", "script_not_resolved"
    } or bool(item["rows"] and item.get("detail"))


#: Coverage order (#812): what refused the comparison, then a changed input no
#: reader of this entry read (#821), then changes no row describes (a file's
#: rows beside changed keys no reader compares among them, #1153), then
#: sources only one side published, then sources not proven
#: unchanged, then sources both sides read that gave rows, then sources compared
#: with no change. What the entries above the block cannot show comes before
#: what they already show, a file's rows, so the cap never counts an `env` edit
#: away behind files the entries already name (review cycle 5). The cap keeps a
#: prefix of this order.
#:
#: Within the blocking limits the kind decides next, most actionable first
#: (:data:`COVERAGE_LIMIT_ORDER`), because a refused comparison publishes
#: nothing else and the source name alone decided the cap: on a corpus
#: repository twenty-one routine `unsupported` items sorted ahead of the one
#: `unreadable` source and pushed it past ten (#812 follow-up). Then the source
#: name, and after it every remaining field an item's identity is keyed by in
#: :func:`_group_coverage` — side, limit and status — so no two items can tie
#: and the same two inventories always publish the same list.
def _coverage_rank(item: dict[str, Any]) -> tuple[int, int, str, str, str, str, str]:
    limit = item.get("limit")
    if item["status"] == "blocking_limit":
        rank = 0
    elif item["status"] == "changed_not_read":
        # A changed input no reader read (#821) is the one change nothing
        # else in the output shows at all: not a row, not a limit, not a file
        # this entry compared. A refused comparison publishes only its limits
        # beside it, which stay first.
        rank = 1
    elif _shows_a_change_no_row_shows(item):
        rank = 2
    elif item["side"] != "both":
        rank = 3
    elif item["status"] == "unchanged_not_proven":
        rank = 4
    elif item["rows"]:
        rank = 5
    else:
        rank = 6
    # These are raw facts, not model instances yet, so the key stays total for
    # a kind the tuple does not list: it sorts after every registered one
    # rather than ahead of them. That is not a safety net — `limit` is a closed
    # literal, so an item carrying such a kind is refused by the model right
    # after this sort when the cap keeps it, and past the cap it is only
    # counted into `omitted_items` and never reaches the model. Either way it
    # is never printed last. What keeps a newly registered kind in its place is
    # `test_every_published_limit_kind_has_a_place_in_the_order`.
    kind = (
        COVERAGE_LIMIT_ORDER.index(limit)
        if limit in COVERAGE_LIMIT_ORDER
        else len(COVERAGE_LIMIT_ORDER)
    )
    # `status` is last because the rank does not separate every status: the two
    # statuses for a changed source with no row share rank 2, and
    # `_group_coverage`'s key keeps them apart, so two hosts reading one source
    # on one side can hold both at once. Without it the key ties there and only
    # `sorted`'s stability decides, which is weaker than the order this docstring
    # claims. Last, so no existing pair changes places.
    #
    # A `changed_not_read` item keys on its candidate rule where another keys
    # on its limit (#821), so that field keeps the key total for both.
    return (
        rank,
        kind,
        item["source"],
        item["side"],
        str(limit if limit is not None else item.get("candidate")),
        item["status"],
        # A `script_not_resolved` item (#702) is keyed on its detail too.
        str(item.get("detail") or ""),
    )


def _group_coverage(
    facts: dict[tuple[str, str, str, str | None], dict[str, Any]],
    unread: UnreadDiscovery | None = None,
) -> HostComparisonCoverage:
    """One item per source, status, side and limit, its hosts merged and capped.

    ``unread`` adds the changed inputs no reader of this entry read (#821),
    one item per source, side and candidate rule, and records whether they
    were looked for; ``None`` records nothing about them.
    """

    facts = dict(facts)
    for fact in unread.facts if unread is not None else []:
        item = facts.setdefault(
            (fact["source"], fact["status"], fact["side"], fact["candidate"]),
            {**fact, "hosts": set()},
        )
        item["hosts"] |= fact["hosts"]
    items = sorted(facts.values(), key=_coverage_rank)
    return HostComparisonCoverage(
        items=[
            HostComparisonCoverageItem(**{**item, "hosts": sorted(item["hosts"])})
            for item in items[:MAX_COVERAGE_ITEMS]
        ],
        omitted_items=max(0, len(items) - MAX_COVERAGE_ITEMS),
        read_sources_only=not any(item["status"] == "changed_not_read" for item in items),
        unread_candidates=(
            None if unread is None else "examined" if unread.examined else "not_examined"
        ),
        unread_candidates_not_examined=unread.not_examined if unread is not None else 0,
    )


def _read_by_entry(before: dict[str, Any], after: dict[str, Any]) -> Callable[[str], bool]:
    """Whether either inventory published a file, so it is already an item of its own (#821).

    As an artifact, the file of a grant, or the source of a blocking issue:
    exactly the facts coverage names a source from. A non-blocking issue is
    not an item, so a file only one of those names is still named as unread.
    """

    names: set[str] = set()
    for inventory in (before, after):
        names.update(str(artifact["path"]) for artifact in inventory.get("artifacts", []))
        names.update(str(grant["source"]) for grant in inventory.get("grants", []))
        names.update(
            str(issue["source"]) for issue in inventory.get("issues", []) if issue.get("blocking")
        )
    names |= {name.split("#", 1)[0] for name in names}

    def read(path: str) -> bool:
        return public_host_path(path) in names or _issue_source_label(path) in names

    return read


def _removes_mcp_server(payload: dict[str, Any]) -> bool:
    """Whether a compared change removes an MCP server, whose row #929 may bound."""

    return any(
        change.get("current") is None
        and (change.get("baseline") or {}).get("kind") == "mcp_server"
        for change in payload.get("changes") or []
    )


def _unread(
    before: dict[str, Any], after: dict[str, Any], changed_inputs: ChangedInputs | None
) -> UnreadDiscovery | None:
    if changed_inputs is None:
        return None
    return discover_unread_inputs(changed_inputs, read_by_entry=_read_by_entry(before, after))


def _blocking_facts(
    before: dict[str, Any],
    after: dict[str, Any],
    scope_of: Mapping[tuple[str, str], str] | None = None,
    identities: IdentityAnswers | None = None,
    link_notes: Mapping[str, str] | None = None,
) -> dict[tuple[str, str, str, str | None], dict[str, Any]]:
    """The blocking issues behind a refused or partial comparison, as coverage facts (#812).

    Only what the inventories already published: every blocking issue, keyed
    by its published source and kind. With ``scope_of`` — ``{(side, issue
    id): the directory a partial comparison left uncompared}`` (#808) — only
    those issues, each naming its directory as ``scope``: any other blocking
    issue of a partial comparison is an unchanged limit, named there instead.

    A limit both sides carry has its ``detail`` end with one of
    :data:`BLOCKING_SOURCE_IDENTITY_NOTES` (#973): whether ``identities``
    shows the file changed in this change, proves it identical, or neither.
    Without ``identities`` (a provided diff) it is never established.

    ``link_notes`` says, by source, why an ``unreadable`` link was not proven
    unchanged where a bound decided it (#1004), and ends that limit's
    ``detail``.
    """

    Found = dict[tuple[str, str, str], tuple[str, str | None]]

    def blocking(side: str, inventory: dict[str, Any]) -> Found:
        found: Found = {}
        for issue in inventory.get("issues", []):
            if not issue.get("blocking"):
                continue
            scope = None
            if scope_of is not None:
                scope = scope_of.get((side, str(issue["issue_id"])))
                if scope is None:
                    continue
            key = (str(issue["source"]), str(issue["kind"]), str(issue["host"]))
            found[key] = (str(issue["message"]), scope)
        return found

    base, head = blocking("base", before), blocking("head", after)
    # Whether each source both sides limit changed in this change (#973): a
    # refusal that names a file only as "unsupported in base and head" was
    # read as naming an unchanged one. One question for all of them, asked
    # only of a path that names one file; anything else is not established.
    shared = sorted({
        key[0]
        for key in set(base) & set(head)
        if "#" not in key[0]
        and not _PATH_REDACTION_MARKER.search(key[0])
        and not _REDACTION_DIGEST.search(key[0])
    })
    answers = identities(shared) if identities is not None and shared else {}
    facts: dict[tuple[str, str, str, str | None], dict[str, Any]] = {}
    for key in sorted(set(base) | set(head)):
        source, kind, host = key
        side = "both" if key in base and key in head else "base" if key in base else "head"
        # The head's message first, as a refused comparison has always named
        # it, and with it the directory the head's limit is bounded by.
        message, scope = head.get(key) or base[key]
        if side == "both":
            message = f"{message} {BLOCKING_SOURCE_IDENTITY_NOTES[answers.get(source)]}"
        if kind == "unreadable" and link_notes and source in link_notes:
            message = f"{message} {link_notes[source]}"
        item = facts.setdefault(
            (source, "blocking_limit", side, kind),
            {
                "source": source,
                "hosts": set(),
                "side": side,
                "status": "blocking_limit",
                "rows": 0,
                "limit": kind,
                # The first host's message, in host order: hosts reading one
                # source through one reader publish the same one.
                "detail": message,
                **({"scope": scope} if scope is not None else {}),
            },
        )
        item["hosts"].add(host)
    return facts


def _link_notes(
    before: dict[str, Any],
    after: dict[str, Any],
    unchanged_link: Callable[[str], bool] | None,
) -> dict[str, str]:
    """Why each ``unreadable`` link a bound decided was not proven unchanged (#1004 review).

    Asked of the proof's optional ``reason(source)``: a link the comparison
    examined past a bound, or never examined because the comparison's budget
    was spent before it. Nothing else is said, so any other unproven link
    keeps the detail it had.
    """

    reason = getattr(unchanged_link, "reason", None)
    if reason is None:
        return {}
    sources = {
        str(issue.get("source"))
        for inventory in (before, after)
        for issue in inventory.get("issues", [])
        if issue.get("blocking") and issue.get("kind") == "unreadable"
    }
    return {source: note for source in sorted(sources) if (note := reason(source))}


def _blocking_coverage(
    before: dict[str, Any],
    after: dict[str, Any],
    unread: UnreadDiscovery | None = None,
    identities: IdentityAnswers | None = None,
    link_notes: Mapping[str, str] | None = None,
) -> HostComparisonCoverage:
    """The sources behind a refused comparison, each with its limit and side (#812).

    Only what the inventories already published: every blocking issue, keyed
    by its published source and kind. The refusal itself is decided elsewhere
    and is not changed by naming them. A changed input this entry does not
    read (#821) is named beside them: it is not a source either side compared.
    """

    return _group_coverage(
        _blocking_facts(before, after, identities=identities, link_notes=link_notes), unread
    )


#: The digest `public_host_path` stamps after a redacted component. A source
#: inside a file (`<file>#profiles.dev`) is redacted as one string, so its
#: digest differs from the file's own; matching a source to its file ignores
#: it (#812).
_REDACTION_DIGEST = re.compile(r"~[0-9a-f]{12}(?=/|#|$)")


def _file_of(source: str, files: set[str]) -> str:
    """The published file a grant source belongs to (#812).

    A source is its own file, or lies inside one: a Codex profile publishes
    `<file>#profiles.<name>` and a marketplace entry's inline hooks
    `<file>#plugins.<name>`. Only a published artifact path can own a source,
    so a `#` in a directory name is never taken for a separator. A source no
    published file owns, or that two files could own, stays its own.
    """

    if source in files or "#" not in source:
        return source
    digestless: dict[str, list[str]] = {}
    for path in sorted(files):
        digestless.setdefault(_REDACTION_DIGEST.sub("", path), []).append(path)
    for index in sorted((i for i, char in enumerate(source) if char == "#"), reverse=True):
        prefix = source[:index]
        if prefix in files:
            return prefix
        owners = digestless.get(_REDACTION_DIGEST.sub("", prefix), [])
        if len(owners) == 1:
            return owners[0]
        if owners:
            break
    return source


def _no_grant_change_shown(
    host: str, path: str, changes: list[dict[str, Any]], *, hook_basis_changed: bool
) -> bool:
    """Whether the data shows that a changed file with no row moved no grant this entry compares (#812).

    ``changes`` are the file's artifact changes. None means its bytes differ
    while its published artifact did not change, as for an edited ``env``
    value or ``apiKeyHelper``, whose values the artifact digest redacts. True
    only when the published data shows it:

    - The file's artifact digests the whole file. A plugin manifest or a
      marketplace publishes only its hooks, and only while it declares them,
      and the grants it selects are published under the hook files; a path
      with `#` is a projection of a file.
    - At most one artifact changed, and every side that has it parsed it. When
      both sides have it, nothing but that digest differs: a retargeted link
      (`resolved_through`), a parse status or an instruction structure is
      something this entry reads.
    - It is not a Claude Code project settings file while a hook's loading
      basis changed. Those settings decide which plugin hooks load, and that
      change is published on the hook file's grant, not on the settings file.

    It never says which fields changed: the digest also moves when rules are
    reordered or repeated, which changes no grant, and the change may be in
    fields a grant reads.
    """

    if (
        "#" in path
        or is_claude_plugin_manifest_path(path)
        or is_claude_plugin_marketplace_path(path)
        or (
            hook_basis_changed
            and host == "claude-code"
            and path in _CLAUDE_PROJECT_SETTINGS_SOURCES
        )
        or len(changes) > 1
    ):
        return False
    if not changes:
        return True
    before, after = changes[0].get("baseline"), changes[0].get("current")
    present = [artifact for artifact in (before, after) if artifact is not None]
    if any(artifact.get("kind") == "hook_script" for artifact in present):
        # Its comparison is on the declaring hook's row, as plugin selection
        # changes are on selected hooks. Zero rows here proves no absence.
        return False
    if not present or any(artifact.get("parse_status") != "parsed" for artifact in present):
        return False
    if before is None or after is None:
        return True
    # The keys no reader compares (#1027) move with that digest; they are
    # named in the item's detail, not read as a change in a compared grant.
    unread = {"redacted_sha256", *DISPLAY_ONLY_ARTIFACT_FIELDS}
    return {key: value for key, value in before.items() if key not in unread} == {
        key: value for key, value in after.items() if key not in unread
    }


#: The most keys no reader compares a coverage item names (#1027).
MAX_UNMODELLED_KEYS_NAMED = 5


def _unmodelled_changes(read: list[list[dict[str, Any]]]) -> str | None:
    """A coverage detail naming the keys no reader compares that differ between the sides (#1027).

    ``read`` is each side's artifacts for one file. Read off the
    ``unmodelled_keys`` a Claude Code settings artifact publishes: a key whose
    digest differs, or which only one side has. ``None`` when none does, as
    for a redacted value's edit, which moves neither digest.
    """

    sides = [
        {
            (str(entry["key"]), str(entry["sha256"]))
            for artifact in artifacts
            for entry in artifact.get("unmodelled_keys") or []
        }
        for artifacts in read
    ]
    changed = sorted({key for key, _digest in sides[0] ^ sides[1]})
    if not changed:
        return None
    named = ", ".join(changed[:MAX_UNMODELLED_KEYS_NAMED])
    more = len(changed) - MAX_UNMODELLED_KEYS_NAMED
    return f"keys this entry does not compare: {named}" + (f" and {more} more" if more > 0 else "")


def _compared_coverage(
    before: dict[str, Any],
    after: dict[str, Any],
    payload: dict[str, Any],
    limits: list[dict[str, str]],
    identities: IdentityAnswers | None,
    unread: UnreadDiscovery | None = None,
) -> HostComparisonCoverage:
    """What a comparable comparison established about each source it read (#812).

    :func:`_compared_facts`, grouped and capped with any unread inputs.
    """

    return _group_coverage(_compared_facts(before, after, payload, limits, identities), unread)


def _compared_facts(
    before: dict[str, Any],
    after: dict[str, Any],
    payload: dict[str, Any],
    limits: list[dict[str, str]],
    identities: IdentityAnswers | None,
    *,
    hooks_withheld: bool = False,
) -> dict[tuple[str, str, str, str | None], dict[str, Any]]:
    """What a comparison established about each source it compared, as coverage facts (#812).

    Read off the payload the rows were projected from and the two inventories.
    A file's rows are the grant changes it publishes, including those of a
    source inside it. The side is which inventories published the file, as
    an artifact or as the file of a grant. A changed file that gives no row is
    ``changed_without_grant_change`` only where :func:`_no_grant_change_shown`
    shows it, and otherwise ``changed_without_rows``. Either, and a file with
    rows, carries in ``detail`` the keys no reader compares that changed
    (:func:`_unmodelled_changes`, #1027, #1153). A source named as an
    unchanged limit is already published there and is not repeated.

    ``hooks_withheld`` is a partial comparison's (#808): its inventories leave
    out the withheld directories, and with them any hook grant whose loading
    basis the project settings decide. Whether a settings change moved that
    basis is then not shown, so it is taken as moved, and a changed project
    settings file with no row is ``changed_without_rows``, never
    ``changed_without_grant_change``.

    A file both sides read that gives no row and whose artifact did not change
    takes its status from ``identities``, asked once for all such files. The
    artifact digest redacts values such as ``env`` values and
    ``apiKeyHelper``, so an equal digest is not an unchanged file:

    - ``True`` (its bytes are proven identical) is ``compared``.
    - ``False`` (Git shows its content differs) is a change with no row.
    - ``None`` (neither is shown, such as a difference only a checkout
      line-ending conversion makes, or a Git failure) is
      ``unchanged_not_proven``, never a change and never no change.

    The question is not asked, and the file is ``unchanged_not_proven``, when
    there is no ``identities`` (a provided diff), the published path is
    redacted and so names no file, the read followed a link
    (``resolved_through``), or no artifact publishes the source on both
    sides. The answers are private to this function; only the status is
    published.
    """

    files: dict[str, set[str]] = {}
    for inventory in (before, after):
        for artifact in inventory.get("artifacts", []):
            files.setdefault(str(artifact["host"]), set()).add(str(artifact["path"]))

    def file_key(host: str, source: str) -> tuple[str, str]:
        return (host, _file_of(source, files.get(host, set())))

    def observed(inventory: dict[str, Any]) -> set[tuple[str, str]]:
        return {
            (str(artifact["host"]), str(artifact["path"]))
            for artifact in inventory.get("artifacts", [])
        } | {
            file_key(str(grant["host"]), str(grant["source"]))
            for grant in inventory.get("grants", [])
        }

    rows: dict[tuple[str, str], int] = {}
    # A withheld hook grant is compared nowhere, so its basis is not shown unmoved.
    hook_basis_changed = hooks_withheld
    #: Hosts with a row from inside a file no published file could be named
    #: for: no file on such a host is said to have changed no compared grant.
    unattributed: set[str] = set()
    for change in payload.get("changes") or []:
        grant = change.get("current") or change.get("baseline")
        if grant:
            key = file_key(str(grant["host"]), str(grant["source"]))
            rows[key] = rows.get(key, 0) + 1
            if "#" in key[1] and key[1] not in files.get(key[0], set()):
                unattributed.add(key[0])
        if (
            change.get("baseline") is not None
            and change.get("current") is not None
            and change["current"].get("kind") == "hook"
            and hook_loading_basis(change["baseline"]) != hook_loading_basis(change["current"])
        ):
            hook_basis_changed = True
    changed: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for change in payload.get("artifact_changes") or []:
        artifact = change.get("current") or change.get("baseline")
        if artifact:
            if artifact.get("kind") == "hook_script" and None in (
                change.get("baseline"),
                change.get("current"),
            ):
                # A script only one side's hooks select (#702): that side read
                # it, and the selection change is the declaring hook's row.
                continue
            key = (str(artifact["host"]), str(artifact["path"]))
            changed.setdefault(key, []).append(change)
    base, head = observed(before), observed(after)
    named = {(limit["host"], limit["source"]) for limit in limits}
    published: list[dict[tuple[str, str], list[dict[str, Any]]]] = []
    for inventory in (before, after):
        by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for artifact in inventory.get("artifacts", []):
            by_key.setdefault((str(artifact["host"]), str(artifact["path"])), []).append(artifact)
        published.append(by_key)

    def askable(key: tuple[str, str]) -> bool:
        """Whether the file's published path names one file both sides read directly."""

        path = key[1]
        read = [by_key.get(key, []) for by_key in published]
        return bool(
            identities is not None
            and all(read)
            and not any(artifact.get("resolved_through") for side in read for artifact in side)
            and not _PATH_REDACTION_MARKER.search(path)
            and not _REDACTION_DIGEST.search(path)
        )

    listed = [
        key for key in sorted(base | head | set(rows)) if not (key in named and not rows.get(key))
    ]

    def side_of(key: tuple[str, str]) -> str:
        return "both" if key in base and key in head else "base" if key in base else "head"

    # Only a zero-row file both sides read with an unchanged artifact asks;
    # one side only is an added or removed file. One question for all of
    # them, and one answer per file however many hosts read it.
    asked = {
        key
        for key in listed
        if not rows.get(key) and key not in changed and side_of(key) == "both"
    }
    paths = sorted({key[1] for key in asked if askable(key)})
    answers = identities(paths) if identities is not None and paths else {}

    facts: dict[tuple[str, str, str, str | None], dict[str, Any]] = {}
    for key in listed:
        host, source = key
        side = side_of(key)
        count = rows.get(key, 0)
        same: bool | None = True
        if key in asked:
            same = answers.get(source) if askable(key) else None
        if count or (key not in changed and same):
            status = "compared"
        elif same is None:
            status = "unchanged_not_proven"
        elif host not in unattributed and _no_grant_change_shown(
            host, source, changed.get(key, []), hook_basis_changed=hook_basis_changed
        ):
            status = "changed_without_grant_change"
        else:
            status = "changed_without_rows"
        # A source with rows and one without never merge, so a count is never
        # spread over a host that contributed none.
        item = facts.setdefault(
            (source, status if not count else "rows", side, None),
            {"source": source, "hosts": set(), "side": side, "status": status, "rows": 0},
        )
        item["hosts"].add(host)
        item["rows"] += count
        if count or status in {"changed_without_grant_change", "changed_without_rows"}:
            # A change in keys no reader compares is named, never read as no
            # change (#1027), and beside the file's rows as well: a row shows
            # only the grants it compares, so pairing such a key with any
            # modelled edit would otherwise hide it (#1153).
            detail = _unmodelled_changes([by_key.get(key, []) for by_key in published])
            if detail:
                item["detail"] = detail
    return facts


#: Both sides' plugin reference graphs, base first (#808).
PluginScopes = tuple[PluginScopeFacts, PluginScopeFacts]


def _within(path: str, directory: str) -> bool:
    """Whether ``path`` is ``directory`` or lies under it, compared case-insensitively.

    Folded because the plugin reader matches a reference to a file
    case-insensitively (#714): a selection may reach a file spelled otherwise.
    """

    folded, root = path.casefold(), directory.casefold()
    return folded == root or folded.startswith(f"{root}/")


def _bounded(root: str | None) -> bool:
    """Whether a plugin directory can bound what a limit hides (#808).

    It must name a directory below the repository root, and publish as itself:
    a redacted or shortened path would no longer be a prefix of the published
    paths under it, and a ``#`` would be read as a member separator.
    """

    return bool(root) and "#" not in str(root) and _issue_source_label(str(root)) == root


@dataclass(frozen=True)
class _Retained:
    """The part of a comparison that no withheld plugin directory can affect (#808)."""

    #: The outermost directories left uncompared, in order.
    scopes: tuple[str, ...]
    #: Both inventories without anything under them.
    before: dict[str, Any]
    after: dict[str, Any]
    #: The unchanged limits of what remains.
    limits: list[dict[str, str]]
    #: ``{(side, issue id): the directory it left uncompared}``, or for a
    #: withheld hook script, that script's path (#702).
    scope_of: dict[tuple[str, str], str]
    #: Whether a withheld directory can hold hooks whose loading basis the
    #: project settings decide; not when only hook scripts are withheld.
    hooks_withheld: bool = True


def _retained_comparison(
    before: dict[str, Any],
    after: dict[str, Any],
    scopes: PluginScopes | None,
    unchanged: Callable[[str], bool] | None,
    absent: Callable[[str], bool] | None = None,
    unchanged_link: Callable[[str], bool] | None = None,
) -> _Retained | None:
    """What a refused comparison can still compare, or ``None`` (#808, #702, #973).

    First each selected hook script a limit leaves unproven is withheld
    (:func:`_withheld_scripts`), then each plain instruction document only
    its size bound refused (:func:`_withheld_documents`), then any plugin
    directory a limit is bounded by (:func:`_independent_of_plugin_scopes`).
    Every other blocking limit must be one ``unchanged`` proves, as on a
    comparable comparison.
    """

    withheld = _withheld_scripts(before, after, unchanged, absent)
    scripts: dict[tuple[str, str], str] = {}
    if withheld is not None:
        before, after, scripts = withheld
    documents: dict[tuple[str, str], str] = {}
    unread_documents = _withheld_documents(before, after, unchanged)
    if unread_documents is not None:
        before, after, documents = unread_documents
    if scopes is not None:
        plugins = _independent_of_plugin_scopes(
            before, after, scopes, unchanged, absent, unchanged_link
        )
        if plugins is not None:
            return replace(
                plugins,
                scopes=tuple(sorted({*plugins.scopes, *scripts.values(), *documents.values()})),
                scope_of={**scripts, **documents, **plugins.scope_of},
            )
    if not scripts and not documents:
        return None
    if documents and not any(
        inventory.get("artifacts") or inventory.get("grants") for inventory in (before, after)
    ):
        # Nothing was read beside the document, so nothing would be retained (#808).
        return None
    limits: list[dict[str, str]] | None = []
    if not (inventory_is_complete(before) and inventory_is_complete(after)):
        limits = (
            unchanged_limits(before, after, unchanged, absent, unchanged_link)
            if unchanged is not None
            else None
        )
    if limits is None:
        return None
    return _Retained(
        scopes=tuple(sorted({*scripts.values(), *documents.values()})),
        before=before,
        after=after,
        limits=limits,
        scope_of={**scripts, **documents},
        # A plain instruction document declares no hook, so no hook's loading
        # basis is withheld with it.
        hooks_withheld=False,
    )


def _independent_of_plugin_scopes(
    before: dict[str, Any],
    after: dict[str, Any],
    scopes: PluginScopes,
    unchanged: Callable[[str], bool] | None,
    absent: Callable[[str], bool] | None = None,
    unchanged_link: Callable[[str], bool] | None = None,
) -> _Retained | None:
    """The comparison outside the plugin directories its limits are bounded by, or ``None`` (#808).

    Independence is read off the reference graph the inventories were built
    from, never off directory names alone. A plugin-reference limit can hide
    only what that plugin's references select, and a reference is followed
    only inside its plugin directory (#714), so what it hides is published
    under that directory. Hook grants may also read a selected executable.
    Three edges can cross a plugin directory, and
    either one refuses retention, because a row outside the directory would
    then depend on what is inside it:

    - project settings (``.claude/settings.json``, ``.claude/settings.local.json``)
      decide the loading basis of every plugin's hooks, so a withheld
      directory holding them withholds nothing independently;
    - a marketplace entry outside a withheld directory can declare inline
      hooks for the plugin inside it, and those grants are published under
      the marketplace;
    - a selected hook and its script bytes can lie on opposite sides of the
      withheld boundary, so neither half is independent of the other.

    ``None`` — refuse as before — whenever independence is not established:
    a blocking limit that is not a plugin reference and not an unchanged
    limit of the rest, a reference no directory bounds (one naming a path
    outside its plugin), a plugin at the repository root, a directory that
    does not publish as itself, either edge above, a host coverage status
    this reader does not derive from its issues, or nothing read outside the
    directories at all, which would retain nothing.
    """

    if any(
        item.get("status") not in {"complete", "partial"}
        for inventory in (before, after)
        for item in inventory.get("host_coverage", [])
    ):
        # What remains has its coverage recomputed from its artifacts and
        # blocking issues, which can only say `complete` or `partial`; any
        # other status would be lost, so nothing is retained past one.
        return None
    roots_by_issue: dict[tuple[str, str], frozenset[str | None]] = {}
    for side, inventory, facts in (("base", before, scopes[0]), ("head", after, scopes[1])):
        for issue in inventory.get("issues", []):
            if not issue.get("blocking"):
                continue
            roots = facts.issue_roots.get(str(issue["issue_id"]))
            if roots is None:
                continue  # Not a plugin reference: what remains must answer for it.
            if not roots or not all(_bounded(root) for root in roots):
                return None
            roots_by_issue[(side, str(issue["issue_id"]))] = roots
    if not roots_by_issue:
        return None
    outer: list[str] = []
    for root in sorted(
        {str(root) for roots in roots_by_issue.values() for root in roots},
        key=lambda root: (root.count("/"), root),
    ):
        if not any(_within(root, kept) for kept in outer):
            outer.append(root)

    def withheld(path: str) -> bool:
        return any(_within(path, root) for root in outer)

    if any(withheld(settings) for settings in _CLAUDE_PROJECT_SETTINGS_SOURCES):
        return None
    for inventory in (before, after):
        for grant in inventory.get("grants", []):
            for entry in grant.get("script_inputs") or []:
                path = entry.get("path")
                if path and withheld(str(grant.get("source", ""))) != withheld(path):
                    # Script bytes are comparison inputs of their declaring
                    # hook. Neither half is independent across this boundary.
                    return None
    for facts in scopes:
        for source, root in facts.inline_roots.items():
            # The whole source: its member only extends the marketplace's path.
            if withheld(root) and not withheld(source):
                return None
    ids = {
        side: {issue for key_side, issue in roots_by_issue if key_side == side}
        for side in ("base", "head")
    }
    rest_before = without_host_sources(before, issue_ids=ids["base"], withheld=withheld)
    rest_after = without_host_sources(after, issue_ids=ids["head"], withheld=withheld)
    if not any(
        inventory.get("artifacts") or inventory.get("grants")
        for inventory in (rest_before, rest_after)
    ):
        return None
    limits: list[dict[str, str]] | None = []
    if not (inventory_is_complete(rest_before) and inventory_is_complete(rest_after)):
        # Whatever remains incomplete must be a limit both sides share on a
        # source the change did not touch, proven exactly as #721 proves one.
        limits = (
            unchanged_limits(rest_before, rest_after, unchanged, absent, unchanged_link)
            if unchanged is not None
            else None
        )
    if limits is None:
        return None
    scope_of = {
        key: next(root for root in outer if any(_within(str(each), root) for each in roots))
        for key, roots in roots_by_issue.items()
    }
    return _Retained(
        scopes=tuple(sorted(outer)),
        before=rest_before,
        after=rest_after,
        limits=limits,
        scope_of=scope_of,
    )


def compare_host_inventories(
    before: dict,
    after: dict,
    *,
    head_kind: str,
    base_commit=None,
    head_commit=None,
    redact_permission_arguments: bool = False,
    unchanged: Callable[[str], bool] | None = None,
    identities: IdentityAnswers | None = None,
    coverage: bool = True,
    changed_inputs: ChangedInputs | Callable[[], ChangedInputs] | None = None,
    plugin_scopes: PluginScopes | None = None,
    absent: Callable[[str], bool] | None = None,
    unchanged_link: Callable[[str], bool] | None = None,
) -> HostComparison:
    """Compare two inventories, refusing unless every limit is proven unchanged.

    ``absent`` answers whether nothing is at one repository path on either
    side, through no gitlink, link or file on the way (#702); anything short
    of proof is ``False``. It lets a selected hook script both sides report
    missing be named in ``unchanged_limits``, since a script in neither
    commit cannot have been changed; without it such a script is withheld.

    ``unchanged`` answers whether one repository-relative source is identical
    on both sides, and for a source reached through an in-tree link, that the
    link and the file it lands on both are (#822); anything short of proof is
    ``False``. Without it, an incomplete inventory refuses the comparison as it
    always has.

    ``unchanged_link`` answers the same for an ``unreadable`` in-tree
    directory link the reader does not read through (#1004): the link, the
    directory it names and everything beneath it identical by Git identity,
    and nothing at or beneath it a path a host reads for agent configuration.
    Without it, such a link refuses the comparison as it always has. If it
    also has ``reason(source)``, a refused comparison's coverage detail for a
    link ends with that reason where a bound decided it.

    ``identities`` is coverage's own question, asked once with every path it
    needs (#812): for each, ``True`` when its bytes are proven identical,
    ``False`` when they are shown to differ, and ``None`` when neither is
    shown. It is separate from ``unchanged`` because "not proven identical"
    is not "changed": a line-ending conversion at checkout is neither.
    Without it, coverage calls no zero-row file unchanged or changed. A caller
    that publishes no coverage (`check`, a provided diff) passes
    ``coverage=False``: none is recorded and nothing is asked for it.

    ``changed_inputs`` is the comparison's own changed-file set and a bounded
    way to look at it (#821). With it, coverage also names each changed input
    a documented candidate rule recognises and no reader of this entry read,
    and records whether the set could be listed. Without it, coverage records
    nothing about such inputs. It never adds, removes or reorders a row, and
    never touches a row's direction, severity, the reasons, the limits or the
    digests.

    The same discovery bounds one row's wording (#929): a removed MCP server
    that a changed, unread MCP declaration of the same comparison shares a
    host and plugin scope with says only that its source no longer declares
    it. ``changed_inputs`` may be a function returning the set, called at
    most once and only when it is needed: always with coverage, and without
    it (`check`) only when a removed MCP server is among the changes.

    ``plugin_scopes`` are both readers' plugin reference graphs (#808). With
    them, and with coverage recorded, a comparison refused only by
    plugin-reference limits that each plugin directory bounds, and that no
    compared source depends on, is ``partial`` instead: those directories are
    left uncompared on both sides and named, as ``scope``, on the blocking
    limits that caused it, and the rest is compared as a comparable
    comparison would be, so any other blocking limit must be one
    ``unchanged`` proves, and is then named in ``unchanged_limits``.
    ``incomparable_reasons`` stays what the refusal would have said. Without
    coverage the scope could be named nowhere, so such a comparison refuses
    as before; that is `check`'s.
    """

    reasons: list[str] = []
    limits: list[dict[str, str]] = []
    retained: _Retained | None = None
    list_changed_inputs = None if isinstance(changed_inputs, ChangedInputs) else changed_inputs
    if list_changed_inputs is not None:
        changed_inputs = list_changed_inputs() if coverage else None
    # The digests are of what each side read; the comparison reads a script
    # whose bytes differ only as a checkout may make them as unchanged (#702).
    read_after = after
    after = _script_differences_not_shown(before, after, identities)
    if not (inventory_is_complete(before) and inventory_is_complete(after)):
        shared = (
            unchanged_limits(before, after, unchanged, absent, unchanged_link)
            if unchanged is not None
            else None
        )
        if shared is None:
            if not inventory_is_complete(before):
                reasons.append("base_inventory_incomplete")
            if not inventory_is_complete(after):
                reasons.append("head_inventory_incomplete")
            if coverage:
                retained = _retained_comparison(
                    before, after, plugin_scopes, unchanged, absent, unchanged_link
                )
        else:
            limits = shared
    baseline_file = base_commit or "compared input"
    if retained is not None:
        # Both sides without the withheld directories, whose remaining limits
        # were proven unchanged exactly as a comparable comparison's are.
        limits = retained.limits
        payload: dict = build_host_comparison_payload(
            before=retained.before, after=retained.after, baseline_file=baseline_file
        )
    elif reasons:
        payload = {}
    elif limits:
        payload = build_host_comparison_payload(before=before, after=after, baseline_file=baseline_file)
    else:
        payload = build_host_drift_payload(
            baseline=host_comparison_baseline(before),
            inventory=after,
            baseline_file=baseline_file,
        )
    if payload.get("incomparable_reasons"):
        reasons.extend(payload["incomparable_reasons"])
        retained = None
    # Refused: nothing was compared, so no row, limit or review is published.
    refused = bool(reasons) and retained is None
    if refused:
        limits = []
    # What the run established, from the facts above and nothing else (#812).
    # It stays on the comparison: it is not an input to the inventory digests,
    # a saved baseline or the rows.
    unread = _unread(before, after, changed_inputs) if coverage else None
    if not coverage:
        established = None
    elif refused:
        established = _blocking_coverage(
            before, after, unread, identities, _link_notes(before, after, unchanged_link)
        )
    elif retained is not None:
        # The limits that left a directory uncompared, each naming it, then
        # what the rest established, read off the inventories it compared.
        established = _group_coverage(
            {
                **_blocking_facts(before, after, retained.scope_of, identities),
                **_compared_facts(
                    retained.before,
                    retained.after,
                    payload,
                    limits,
                    identities,
                    hooks_withheld=retained.hooks_withheld,
                ),
                **_unresolved_script_facts(retained.before, retained.after, changed_inputs),
            },
            unread,
        )
    else:
        established = _group_coverage(
            {
                **_compared_facts(before, after, payload, limits, identities),
                **_unresolved_script_facts(before, after, changed_inputs),
            },
            unread,
        )
    if unread is None and not refused and _removes_mcp_server(payload):
        # Only to word a removed server's row; no coverage is recorded (#929).
        unread = _unread(
            before,
            after,
            list_changed_inputs() if list_changed_inputs is not None else changed_inputs,
        )
    rows = (
        []
        if refused
        else capability_diff_rows(
            payload,
            redact_permission_arguments=redact_permission_arguments,
            current_grants=(retained.after if retained is not None else after).get("grants", []),
            unread_mcp_declarations=unread.mcp_declarations if unread is not None else (),
        )
    )
    return HostComparison(
        comparison_status=(
            "incomparable" if refused else "partial" if retained is not None else "comparable"
        ),
        incomparable_reasons=reasons,
        base_commit=base_commit,
        head_commit=head_commit,
        head_kind=head_kind,
        base_inventory_sha256=host_grants_sha256(normalized_host_grants(before)),
        head_inventory_sha256=host_grants_sha256(normalized_host_grants(read_after)),
        paths=sorted(
            {item["path"] for inventory in (before, after) for item in inventory["artifacts"]}
        ),
        rows=rows,
        unchanged_limits=limits,
        coverage=established,
        # How these rows are presented, decided here where the rows are built
        # and published with them, so the text and every JSON reader state the
        # same facts about the same comparison (#795).
        review=(
            None
            if refused
            else host_comparison_review(
                rows, base_commit=base_commit, head_kind=head_kind, head_commit=head_commit,
                before_grants=before.get("grants", []),
                after_grants=after.get("grants", []),
                redacted=redact_permission_arguments,
                incomplete_context=bool(
                    reasons or limits
                    or (established is not None and (
                        established.unread_candidates_not_examined
                        or established.omitted_items
                        or any(
                            "claude-code" in item.hosts and item.status == "changed_not_read"
                            for item in established.items
                        )
                    ))
                ),
            )
        ),
    )


#: The tokens a reviewer copies to read the same comparison again (#795). The
#: canonical console script, not this process's spelling: the command is for
#: whoever reads the output, on their machine.
REPRODUCE_PROGRAM = "agents-shipgate"


def reproduce_command(
    *, base_commit: str | None, head_kind: str, head_commit: str | None
) -> str | None:
    """The command that reads this comparison again, or ``None`` where there is none.

    Only where the comparison names a base commit and its head is a commit or a
    working tree. A provided diff and `check` name no base commit, so they
    offer no command rather than one they cannot stand behind. For a commit
    head the command is run after checking that commit out; `diff` reads the
    working tree.
    """

    if not base_commit or head_kind not in {"commit", "worktree"}:
        return None
    if head_kind == "commit" and not head_commit:
        return None
    return f"{REPRODUCE_PROGRAM} diff --base {base_commit}"


def host_comparison_review(
    rows: Sequence[CapabilityDiffRow],
    *,
    base_commit: str | None,
    head_kind: str,
    head_commit: str | None,
    before_grants: Sequence[dict[str, Any]] | None = None,
    after_grants: Sequence[dict[str, Any]] | None = None,
    redacted: bool = False,
    incomplete_context: bool = False,
) -> HostComparisonReview:
    """What the text says about these rows, as data (#795).

    One projection of :func:`review_changes`, so the block cannot count or
    classify a change differently from the sentence printed beside it. The
    question and the reproduction command are published only where the text
    prints them: the question after at least one change, and the command
    wherever the comparison names commits it can be run against, change or no
    change. A zero-row result is exactly where a reviewer asks how the answer
    was reached, so it is the last place to withhold the command (#812
    follow-up).
    """

    changes = review_changes(rows)
    return HostComparisonReview(
        changes=[
            HostComparisonReviewChange(
                row_indexes=list(change.row_indexes),
                severity=change.severity,
                direction=change.direction,
                subject=change.subject,
                before=change.before,
                after=change.after,
                change=change.change,
                why=change.why,
                expands=change.expands,
                guidance=(
                    permission_review_guidance(
                        *evidence, relation=change.direction,
                        before_grants=before_grants, after_grants=after_grants,
                        redacted=redacted, incomplete_context=incomplete_context,
                    )
                    if before_grants is not None and after_grants is not None
                    and (evidence := review_grant_evidence(rows, change.row_indexes)) is not None
                    else None
                ),
            )
            for change in changes
        ],
        summary=HostComparisonReviewSummary(
            rows=len(rows),
            changes=len(changes),
            widenings=sum(1 for change in changes if change.expands),
        ),
        question=review_question(changes) if changes else None,
        reproduce_command=reproduce_command(
            base_commit=base_commit, head_kind=head_kind, head_commit=head_commit
        ),
    )
