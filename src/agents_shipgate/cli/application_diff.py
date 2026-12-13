"""Manifest-free comparison of source-observed application agent wiring.

This entry reads immutable trees and the existing SDK/ADK adapters. It never
constructs a release manifest, supplies declarations, or publishes a verdict.
"""

from __future__ import annotations

import ast
import functools
import hashlib
import json
import os
import posixpath
import re
import sys
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import typer

from agents_shipgate.cli.application_caveats import (
    ELSEWHERE,
    OUTSIDE_CALL_MARKER,
    UNCLASSIFIED,
    WRITE_ELSEWHERE_MARKER,
    changes_a_list,
    only_caveats,
    reason_class,
)
from agents_shipgate.cli.application_evidence import (
    ADK,
    MAX_PLACES,
    SDK,
    TEXT_SUFFIXES,
    EvidenceIndex,
    Interference,
    Stop,
    build_index,
    constructs_agent,
    consumer_line,
    escape_line,
    parse_stop,
)
from agents_shipgate.cli.application_scope import derive_scopes
from agents_shipgate.cli.application_summary import (
    DETAIL_ROW_LIMIT,
    _as_binding_reason,
    build_summary,
    built_by,
    effect_phrase,
    summary_lines,
)
from agents_shipgate.cli.application_uses import unfollowed_uses
from agents_shipgate.cli.discovery import detect_workspace
from agents_shipgate.cli.discovery.artifacts import FIXTURE_DIRS, _candidate_files, _skip_part
from agents_shipgate.cli.discovery.signals import _is_test_path
from agents_shipgate.cli.scan.source_loading import _build_canonical_tools
from agents_shipgate.cli.verify.git import (
    PromisedObjectsMissingError,
    _run_git_bounded_output,
    archive_fetched_tree,
    commit_sha,
    ensure_git_workspace,
    tree_sha,
)
from agents_shipgate.core.adopter_text import DUPLICATE_TOOL_IN_SOURCE
from agents_shipgate.core.agent_bindings import adk_unnamed_sub_agents, resolve_agent_binding_graph
from agents_shipgate.core.artifacts import ArtifactBag
from agents_shipgate.core.domain import (
    ANY_TOOL,
    DOUBT_CONSTRUCTION,
    DOUBT_DEFINITION_IDENTITY,
    DOUBT_IMPORT_SEARCH,
    DOUBT_SETTINGS,
)
from agents_shipgate.core.errors import ConfigError, InputParseError
from agents_shipgate.core.privacy import sanitize_report_payload
from agents_shipgate.core.python_source import decode_python_source, parse_python
from agents_shipgate.core.semantic_assessment import (
    REACH_CLAIM_SOURCE,
    REACH_CLAIM_SOURCES,
    assess_tool_semantics,
)
from agents_shipgate.core.verification_identity import build_engine_requirement
from agents_shipgate.inputs.agent_construction_identity import (
    source_binding_labels,
    source_construction_label,
)
from agents_shipgate.inputs.agent_list_changes import (
    CHANGED,
    COPIED,
    HANDED_ON,
    REPLACED,
    ListChange,
    agent_builders,
    list_changes,
    stand_in_classes,
)
from agents_shipgate.inputs.google_adk import adk_agent_subclasses, load_google_adk_artifacts
from agents_shipgate.inputs.object_tools import object_display, reading_object_bindings
from agents_shipgate.inputs.openai_sdk_static import (
    census_module,
    load_openai_sdk_static_tools,
)
from agents_shipgate.inputs.python_imports import (
    ImportResolver,
    RepositoryLayout,
    ScopeIndex,
    repository_layout,
)
from agents_shipgate.inputs.tool_effects import CLAIM_EFFECTS
from agents_shipgate.inputs.tool_reach import read_tool_reach
from agents_shipgate.schemas.manifest import ToolSourceConfig

SUPPORTED = frozenset({"openai_agents_sdk", "google_adk"})
SCHEMA_VERSION = "0.5"
#: Doubts about whether an agent holds a binding, or which file an import
#: search reaches, never about what the binding read is: a binding that reads
#: the same on both sides with only these is no candidate change (#1146).
AGENT_DOUBTS = frozenset({DOUBT_CONSTRUCTION, DOUBT_IMPORT_SEARCH})
#: A reason no reader classified: it keeps the binding a candidate (#1146).
DOUBT_UNCLASSIFIED = "unclassified"
MAX_PYTHON_BYTES = 2_000_000


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _scope(value: str) -> str:
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
        raise typer.BadParameter("Scope must be a repository-relative directory without '..'.")
    return path.as_posix()


@dataclass
class Observations:
    scope: str
    status: str = "complete"
    agents: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    # Agents known only as a handoff target: their own construction was not read.
    handoff_only: set[tuple[str, str]] = field(default_factory=set)
    #: Internal source labels, used only to refuse ambiguous identity matching.
    identity_fallbacks: set[tuple[str, str]] = field(default_factory=set)
    construction_labels: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    bindings: dict[tuple[str, str, str], dict[str, Any]] = field(default_factory=dict)
    limits: list[str] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)
    coverage_gaps: list[dict[str, Any]] = field(default_factory=list)
    #: Unpopulated submodules under the scope, by scope-relative path.
    submodules: dict[str, str] = field(default_factory=dict)
    #: Links under the scope that resolve to nothing in the tree.
    unresolved_links: list[str] = field(default_factory=list)
    #: Test files under the scope, which never establish the application
    #: (#876): a test double's agent is not the application's agent.
    excluded_tests: list[str] = field(default_factory=list)
    #: Where each product file may change an agent's lists after it is built, by
    #: path (#1249 review). Not published: it only withholds a row.
    changes: dict[str, list[ListChange]] = field(default_factory=dict)
    #: The parts of the scope no file above was read for (``_unread``).
    unread: list[str] = field(default_factory=list)
    #: What a gap's reason doubts (``DOUBT_*``), as the code that recorded it
    #: said, by ``(source, agent, tool, reason)`` (#1146). Not published; a gap
    #: without an entry doubts something unclassified.
    doubts: dict[tuple[str | None, str | None, str | None, str], frozenset[str]] = field(
        default_factory=dict
    )
    #: ``(source, agent) -> (builders, calls)`` for an agent whose capability
    #: lists a builder's caller supplies: each builder ``(path, line, name)``
    #: the arguments pass through, and the calls that supplied them, all
    #: scope-relative (#1148). Another call of one of those builders constructs
    #: another agent under this name.
    supplied: dict[tuple[str, str], tuple[list[tuple[str, int, str]], list[str]]] = field(default_factory=dict)
    #: The gaps the evidence search answered, as the readers recorded them, and
    #: the reasons it raised itself (#1147, part 2). Not published: they tell a
    #: row the readers leave no reason, which ``main`` states, from one whose
    #: every reason was answered, which only #1147 does.
    answered: list[dict[str, Any]] = field(default_factory=list)
    #: With the lists of the agent each of those reasons is about.
    raised: dict[str, frozenset[str]] = field(default_factory=dict)
    #: The reasons the search for a builder's other callers added, each with
    #: the first place it found, from the repository's root, or None (#1148). Not
    #: published: no reader left one and the evidence search answered none, so
    #: a row with no other reason is still ``main``'s to state, with its caveat.
    outside_calls: dict[str, str | None] = field(default_factory=dict)

    def gap(
        self,
        message: str,
        *,
        source: str | None = None,
        agent: str | None = None,
        tool: str | None = None,
        affects: str = "binding_presence",
        doubts: Iterable[str] = (),
    ) -> None:
        self.limits.append(message)
        self.status = "partial"
        item = {
            "source": source,
            "agent": agent,
            "tool": tool,
            "affects": affects,
            "reason": message,
        }
        if item not in self.coverage_gaps:
            self.coverage_gaps.append(item)
        key = (source, agent, tool, message)
        kinds = frozenset(doubts)
        if not kinds:
            # Once recorded without a kind, it stays unclassified (fail closed).
            self.doubts[key] = frozenset()
        elif self.doubts.get(key, kinds):
            self.doubts[key] = self.doubts.get(key, frozenset()) | kinds

    def absence_gaps(
        self, key: tuple[str, str, str], moves: dict[str, str] | None = None
    ) -> list[str]:
        return sorted({gap["reason"] for gap in self.coverage_gaps if _bears_on_absence(gap, key, moves)})

    def tool_gaps(self, key: tuple[str, str, str], moves: dict[str, str] | None = None) -> list[str]:
        """Gaps naming this one binding, which even a present binding carries.

        ``moves``: this side's files that moved exactly, to the path ``key`` spells.
        """

        return sorted(self.tool_gap_doubts(key, moves))

    def tool_gap_doubts(
        self, key: tuple[str, str, str], moves: dict[str, str] | None = None
    ) -> dict[str, frozenset[str]]:
        """Each of :meth:`tool_gaps`'s reasons, with what it doubts (#1146).

        A reason recorded anywhere without a kind has none: unclassified.
        """

        found: dict[str, frozenset[str]] = {}
        for gap in self.coverage_gaps:
            if not _names_binding(gap, key, moves):
                continue
            reason = gap["reason"]
            kinds = self.doubts.get((gap["source"], gap["agent"], gap["tool"], reason), frozenset())
            if reason in found:
                # The same reason recorded twice: every kind either said, and
                # unclassified if either said none.
                known = found[reason]
                kinds = known | kinds if known and kinds else frozenset()
            found[reason] = kinds
        return found

    def reason_doubts(self, key: tuple[str, str, str]) -> dict[str, frozenset[str]]:
        """What each recorded reason that can bear on this binding doubts, by its text (#1147).

        Every kind any recording of the reason said: a kind narrows how a
        reason is classed only toward withholding (``application_caveats``).
        A recording with no kind adds ``UNCLASSIFIED``, so another recording's
        kind cannot promote the reason past its text (#1147 review).
        """

        found: dict[str, frozenset[str]] = {}
        for (_source, agent, tool, reason), kinds in self.doubts.items():
            if tool in (None, key[2]) and agent in (None, key[1]):
                found[reason] = found.get(reason, frozenset()) | (kinds or frozenset({UNCLASSIFIED}))
        return found

    def doubted_as_read(
        self, key: tuple[str, str, str], reasons: list[str], moves: dict[str, str] | None = None, *, absent: bool
    ) -> bool:
        """Whether a reader left this side of a row a reason, answered since or not (#1147, part 2).

        ``reasons``: those it has now. ``absent``: what bears on it is what may
        hold the binding unread, not only what names it.
        """

        return any(reason not in self.raised and reason not in self.outside_calls for reason in reasons) or any(
            _bears_on_absence(gap, key, moves) if absent else _names_binding(gap, key, moves) for gap in self.answered
        )

    def list_changed(self, key: tuple[str, str, str], binding: dict[str, Any], *, broadly: bool) -> list[str]:
        """Why this side's reading of the list a binding is in may not be what its agent holds.

        Not ``broadly``: a write to the agent's own list, which the module
        that builds it spells (#1249 review). ``broadly``: also every change
        any product file may make to a list that is not certainly another
        object's, every one a reader recorded for the agent or for none, and
        any part of the scope that was not read, where one may be. A side
        that does not build an agent of this name changes nothing of it.
        """

        own = {path for path, name in self.agents if name == key[1]}
        if not own:
            return []
        here = own if broadly else own & {key[0], binding["agent_source"]}
        found = []
        for path, changes in self.changes.items():
            for change in changes:
                tied = path in here and key[1] in change.names and change.kind in {CHANGED, REPLACED}
                known = key[1] not in change.names and any((path, name) in self.agents for name in change.names)
                another = (
                    known or path not in own if change.kind == COPIED
                    else known if change.own_list
                    else change.kind == REPLACED
                )
                if change.capabilities & _lists_of(binding) and (tied or (broadly and not another)):
                    found.append((not tied, change.kind, path, change.line, _change_reason(path, change, tied=tied)))
        if found or not broadly:
            return [min(found)[-1]] if found else []
        recorded = sorted(
            gap["reason"]
            for gap in self.coverage_gaps
            if gap["agent"] in (None, key[1]) and changes_a_list(gap["reason"])
        )
        if self.unread:
            more = f" and {len(self.unread) - 1} more" if len(self.unread) > 1 else ""
            unread = f"Not read, so what it changes of this agent's lists is not seen: {self.unread[0]}{more}."
            return [*recorded[:1], unread]
        return recorded[:1]

    def summary(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "status": self.status,
            "sources": self.sources,
            "agents": list(self.agents.values()),
            "binding_count": len(self.bindings),
            "limits": sorted(set(self.limits)),
            "coverage_gaps": sorted(
                self.coverage_gaps, key=lambda gap: json.dumps(gap, sort_keys=True)
            ),
            "excluded_tests": sorted(self.excluded_tests),
        }


def _bears_on_absence(gap: dict[str, Any], key: tuple[str, str, str], moves: dict[str, str] | None) -> bool:
    """Whether a gap may hide a binding this side does not show."""

    path = gap["source"]
    if path is not None:
        path = (moves or {}).get(path, path)
    return (
        gap["affects"] == "binding_presence"
        and (path is None or key[0] == path or key[0].startswith(path + "/"))
        and gap["agent"] in (None, key[1])
        and gap["tool"] in (None, key[2])
    )


def _names_binding(gap: dict[str, Any], key: tuple[str, str, str], moves: dict[str, str] | None = None) -> bool:
    """Whether a gap is about this one binding, which even a present binding carries.

    ``moves`` maps a file that moved exactly to where ``key`` spells it: a
    gap recorded at its old path is still about the binding (#1148 review).
    """

    source = gap["source"]
    return (
        gap["affects"] == "binding_presence"
        and gap["tool"] == key[2]
        and gap["agent"] in (None, key[1])
        and (source is None or (moves or {}).get(source, source) == key[0])
    )


def _source_path(root: Path, ref: str) -> str:
    # ADK handoff observations can carry "path.py:line" as their source.
    # The line locates evidence; it must never become callable identity.
    if (root / ref).is_file():
        return ref
    path, separator, line = ref.rpartition(":")
    if separator and line.isdecimal() and (root / path).is_file():
        return path
    return ref


def _definition(root: Path, tool: Any, agent: str | None = None) -> dict[str, Any]:
    """Read a unique function's AST; line movement/comments are not changes."""
    path = _source_path(root, tool.source_ref or "")
    symbol = tool.annotations.get("python_symbol")
    if not isinstance(symbol, str):
        symbol = (
            (tool.native_locator or "").split("#")[-1]
            if "#" in (tool.native_locator or "")
            else (tool.function_signature or tool.name).split("(")[0]
        )
    file = root / path
    if not file.is_file() or not file.resolve().is_relative_to(root.resolve()):
        return {"source": path, "line": None, "implementation_sha256": None}
    try:
        tree = parse_python(file.read_bytes())
        location = tool.source_location or ""
        line = location.rsplit(":", 1)[-1]
        nodes = [
            n
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == symbol
            and (not line.isdecimal() or n.lineno == int(line))
        ]
        if not line.isdecimal():
            nodes = [n for n in tree.body if n in nodes]
    except (SyntaxError, ValueError, RecursionError):
        nodes = []
    if len(nodes) != 1:
        return {"source": path, "line": None, "implementation_sha256": None}
    node = nodes[0]
    # Docstrings are description evidence, not an implementation change.
    body = node.body
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    node.body = body
    # Include defaults and decorators: approval decorators and changed default
    # bounds are review-relevant even when the executable body is unchanged.
    try:
        code = ast.dump(
            node,
            include_attributes=False,
            **({"show_empty": True} if sys.version_info >= (3, 13) else {}),
        )
    except RecursionError:
        return {
            "source": path,
            "line": node.lineno,
            "implementation_sha256": None,
            "unestablished": f"Python tool definition is too deeply nested to compare: {path}",
        }
    # A tool a factory makes also holds what the factory and this agent's
    # calls to it put in its closure (#865 review).
    calls = (getattr(tool, "extraction", None) or {}).get("factory_calls")
    made_by = [str(item) for item in calls.get(agent, [])] if isinstance(calls, dict) and agent is not None else []
    # ``unknown:<digest>:<which value>``: the call as written is compared,
    # the value it names is not — an open question, not a change.
    unnamed = [item.split(":", 2)[2] for item in made_by if item.startswith("unknown:")]
    # ``function_tool(f, needs_approval=...)``: the wrapper's arguments are part
    # of the tool, as a decorator's are (#910).
    wrapper = (getattr(tool, "extraction", None) or {}).get("wrapper_options_sha256")
    if isinstance(wrapper, str):
        code += "|wrapper:" + wrapper
    if made_by:
        code += "|factory:" + ",".join(item.split(":", 2)[1] if item.startswith("unknown:") else item for item in made_by)
    result = {
        "source": path,
        "line": node.lineno,
        "implementation_sha256": _digest(code),
    }
    if unnamed:
        result["unestablished"] = (
            f"A factory call that makes {tool.name} gives it a value this read cannot name "
            f"({'; '.join(sorted(set(unnamed)))}), which its closure holds; whether that value "
            "changed is not established."
        )
    return result


def _reach(root: Path, tool: Any) -> dict[str, Any]:
    """The outbound HTTP calls the tool's own code makes, read statically (#872).

    Evidence beside the signature, never meaning: what a tool reaches can say
    what a binding lets the model do, but a change confined to a helper is not
    a changed binding here.
    """
    path = _source_path(root, tool.source_ref or "")
    symbol = tool.annotations.get("python_symbol")
    if not isinstance(symbol, str):
        symbol = (
            (tool.native_locator or "").split("#")[-1]
            if "#" in (tool.native_locator or "")
            else (tool.function_signature or tool.name).split("(")[0]
        )
    file = root / path
    if (
        not path.endswith(".py")
        or not file.is_file()
        or not file.resolve().is_relative_to(root.resolve())
    ):
        return {}
    location = tool.source_location or ""
    line = location.rsplit(":", 1)[-1]
    try:
        text = decode_python_source(file.read_bytes())
        tree = parse_python(text)
        nodes = [
            (node, enclosing)
            for node, enclosing in _functions(tree)
            if node.name == symbol and (not line.isdecimal() or node.lineno == int(line))
        ]
        if not line.isdecimal():
            nodes = [(node, enclosing) for node, enclosing in nodes if node in tree.body]
        if len(nodes) != 1:
            return {}
        resolver = ImportResolver(root)
        module = resolver.entry(file, tree, text)
        if module is None:
            return {}
        properties = (tool.input_schema or {}).get("properties")
        return read_tool_reach(
            resolver,
            module,
            nodes[0][0],
            model_params=frozenset(properties) if isinstance(properties, dict) else frozenset(),
            enclosing=nodes[0][1],
            is_test=_is_test_path,
        )
    except (SyntaxError, ValueError, RecursionError, OSError):
        return {}


def _functions(
    tree: ast.Module,
) -> list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, ast.FunctionDef | ast.AsyncFunctionDef | None]]:
    """Every function, with the function that directly encloses it, if any."""
    found: list[
        tuple[ast.FunctionDef | ast.AsyncFunctionDef, ast.FunctionDef | ast.AsyncFunctionDef | None]
    ] = []
    stack: list[tuple[ast.AST, ast.FunctionDef | ast.AsyncFunctionDef | None]] = [(tree, None)]
    while stack:
        node, enclosing = stack.pop()
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                found.append((child, enclosing))
                stack.append((child, child))
            elif isinstance(child, ast.ClassDef):
                stack.append((child, None))
            else:
                stack.append((child, enclosing))
    return found


def _effect_evidence(tool: Any, reach: dict[str, Any]) -> dict[str, Any]:
    """The existing semantic assessment of the tool, given what it reaches."""
    assessed = assess_tool_semantics(
        tool.model_copy(update={"extraction": {**tool.extraction, "reach": reach}})
    )
    return {
        "conservative_effect": assessed.conservative_effect,
        "status": assessed.effect.status,
        "claims": [
            {
                "value": claim.value,
                "source": claim.source,
                "basis": claim.basis,
                "at": claim.source_pointer,
            }
            for claim in assessed.effect.claims
            if claim.dimension == "effect"
        ],
    }


#: Bytes one repository-directory listing may take.
_MAX_LAYOUT_LISTING_BYTES = 4 * 1024 * 1024


#: The most blob bytes one batched read of a directory's modules holds.
_MAX_LAYOUT_BATCH_BYTES = 16 * 1024 * 1024


def _batch_blobs(workspace: Path, pending: list[tuple[str, str, int]]) -> dict[str, str]:
    """``path -> text`` for ``(path, object, size)`` blobs, in bounded ``cat-file --batch``
    reads; a blob a read does not return is simply absent."""

    texts: dict[str, str] = {}
    for name, data in _iter_blobs(workspace, pending):
        try:
            texts[name] = decode_python_source(data)
        except UnicodeError:
            pass
    return texts


def _batch_heads(workspace: Path, pending: list[tuple[str, str, int]]) -> dict[str, bytes]:
    """``path -> first line`` (at most 512 bytes) of each blob; a blob that cannot be read is absent.

    Read in bounded ``cat-file --batch`` reads, as ``_batch_blobs`` reads, but
    streamed: only each blob's first 512 bytes are kept, so a large file costs
    no more memory than the reader's chunk (#1250 review). A read that fails,
    times out or answers anything but the blobs asked for keeps no head.
    """

    heads: dict[str, bytes] = {}
    chunk: list[tuple[str, str, int]] = []
    total = 0
    for item in [*pending, None]:
        if item is not None and (not chunk or total + item[2] <= _MAX_LAYOUT_BATCH_BYTES):
            chunk.append(item)
            total += item[2]
            continue
        if chunk:
            stream = _HeadStream(chunk)
            output = _run_git_bounded_output(
                workspace,
                ["cat-file", "--batch"],
                max_output_bytes=sum(size + 128 for _, _, size in chunk),
                input=b"".join(oid.encode("ascii") + b"\n" for _, oid, _ in chunk),
                sink=stream.feed,
            )
            if output is not None and not stream.failed:
                heads.update({name: head.split(b"\n", 1)[0] for name, head in stream.heads.items()})
        chunk, total = ([item], item[2]) if item is not None else ([], 0)
    return heads


class _HeadStream:
    """``cat-file --batch`` output fed chunk by chunk, keeping each blob's first ``limit`` bytes.

    A header that is not the blob asked for next (a missing object, another
    size) stops the parse, and nothing after it is read as any blob's head.
    """

    def __init__(self, items: list[tuple[str, str, int]], limit: int = 512) -> None:
        self.items = items
        self.limit = limit
        self.heads: dict[str, bytes] = {}
        self.failed = False
        self._index = 0
        self._header = bytearray()
        self._head = bytearray()
        #: Bytes of the current blob still to come, its newline included; -1 while reading a header.
        self._left = -1

    def feed(self, data: bytes) -> None:
        at = 0
        while at < len(data) and not self.failed:  # Ends: either read takes at least one byte.
            at = self._read_header(data, at) if self._left < 0 else self._read_blob(data, at)

    def _read_header(self, data: bytes, at: int) -> int:
        end = data.find(b"\n", at)
        self._header += data[at : len(data) if end < 0 else end]
        if len(self._header) > 256 or self._index >= len(self.items):
            self.failed = True
        elif end >= 0:
            _, oid, size = self.items[self._index]
            if self._header.split() != [oid.encode("ascii"), b"blob", str(size).encode("ascii")]:
                self.failed = True
            self._header.clear()
            self._left = size + 1
            return end + 1
        return len(data)

    def _read_blob(self, data: bytes, at: int) -> int:
        take = min(self._left, len(data) - at)
        room = self.limit - len(self._head)
        if room > 0:
            self._head += data[at : at + min(room, take, self._left - 1)]
        self._left -= take
        if self._left == 0:
            if data[at + take - 1 : at + take] != b"\n":
                self.failed = True
            self.heads[self.items[self._index][0]] = bytes(self._head)
            self._head.clear()
            self._index += 1
            self._left = -1
        return at + take


def _iter_blobs(workspace: Path, pending: list[tuple[str, str, int]]) -> Iterable[tuple[str, bytes]]:
    """Each ``(path, bytes)`` of ``(path, object, size)`` blobs, in bounded ``cat-file --batch`` reads."""

    chunk: list[tuple[str, str, int]] = []
    total = 0
    for item in [*pending, None]:
        if item is not None and (not chunk or total + item[2] <= _MAX_LAYOUT_BATCH_BYTES):
            chunk.append(item)
            total += item[2]
            continue
        output = _run_git_bounded_output(
            workspace,
            ["cat-file", "--batch"],
            max_output_bytes=sum(size + 128 for _, _, size in chunk),
            input=b"".join(oid.encode("ascii") + b"\n" for _, oid, _ in chunk),
        ) if chunk else None
        offset = 0
        for name, oid, size in chunk if output is not None else []:
            header_end = output.find(b"\n", offset)
            if header_end < 0 or output[offset:header_end].split() != [
                oid.encode("ascii"), b"blob", str(size).encode("ascii")
            ]:
                break
            start = header_end + 1
            yield name, output[start : start + size]
            offset = start + size + 1
        chunk, total = ([item], item[2]) if item is not None else ([], 0)


def _git_layout(workspace: Path, commit: str, scope: str) -> RepositoryLayout:
    """The commit's tree outside the scope, listed one directory at a time (#879 review)."""

    listings: dict[str, tuple[frozenset[str], frozenset[str]] | None] = {}
    #: ``path -> (object, size)`` of every regular ``.py`` file listed.
    blobs: dict[str, tuple[str, int]] = {}
    contents: dict[str, str | None] = {}
    batched: set[str] = set()

    def listing(path: str) -> tuple[frozenset[str], frozenset[str]] | None:
        if path not in listings:
            args = ["--literal-pathspecs", "ls-tree", "-z", "-l", commit]
            if path:
                args += ["--", f"{path}/"]
            output = _run_git_bounded_output(
                workspace, args, max_output_bytes=_MAX_LAYOUT_LISTING_BYTES
            )
            names: set[str] = set()
            links: set[str] = set()
            for raw in (output or b"").split(b"\0"):
                if not raw or b"\t" not in raw:
                    continue
                meta, _, name_bytes = raw.partition(b"\t")
                name = PurePosixPath(name_bytes.decode("utf-8", errors="replace")).name
                names.add(name)
                fields = meta.split()
                if fields[:1] in ([b"120000"], [b"160000"]):
                    # A symbolic link or a submodule: reachable, not read.
                    links.add(name)
                elif fields[:1] in ([b"100644"], [b"100755"]) and len(fields) == 4 and name.endswith(".py"):
                    full = f"{path}/{name}" if path else name
                    blobs[full] = (fields[2].decode("ascii"), int(fields[3]))
            listings[path] = (frozenset(names), frozenset(links)) if names else None
        return listings[path]

    def entries(path: str) -> frozenset[str] | None:
        found = listing(path)
        return found[0] if found is not None else None

    def links(path: str) -> frozenset[str]:
        found = listing(path)
        return found[1] if found is not None else frozenset()

    def read(path: str) -> str | None:
        """A regular ``.py`` file's text — never a link's target path — read
        with its directory's other modules in one ``cat-file --batch``."""

        if path in contents:
            return contents[path]
        directory = str(PurePosixPath(path).parent) if "/" in path else ""
        listing(directory)
        if path not in blobs:
            # Missing, a link, a submodule, or not a regular file.
            return None
        if directory not in batched:
            batched.add(directory)
            pending = [
                (name, *blobs[name])
                for name in sorted(blobs)
                if name not in contents
                and (str(PurePosixPath(name).parent) if "/" in name else "") == directory
                and blobs[name][1] <= _MAX_LAYOUT_LISTING_BYTES
            ]
            # One batch per directory only while it is small: a directory of
            # generated or vendored modules is read file by file, as asked
            # (#879 review).
            if sum(size for _, _, size in pending) <= _MAX_LAYOUT_BATCH_BYTES:
                for name, text in _batch_blobs(workspace, pending).items():
                    contents[name] = text
        if path not in contents:
            oid, size = blobs[path]
            output = (
                _run_git_bounded_output(
                    workspace, ["cat-file", "blob", oid], max_output_bytes=_MAX_LAYOUT_LISTING_BYTES
                )
                if size <= _MAX_LAYOUT_LISTING_BYTES
                else None
            )
            # None: too large or unreadable; an empty file reads as "".
            try:
                contents[path] = decode_python_source(output) if output is not None else None
            except UnicodeError:
                contents[path] = None
        return contents[path]

    return RepositoryLayout("" if scope in {"", "."} else scope, entries, links, read)


@dataclass
class _Discovered:
    """One side after discovery, before any module is read (#876 review).

    Whether either side found an agent source decides whether the census
    runs, so both sides are discovered before either is read.
    """

    result: Observations
    root: Path | None = None
    python_files: list[Path] = field(default_factory=list)
    linked: set[str] = field(default_factory=set)
    detected: Any = None
    tests: set[str] = field(default_factory=set)
    #: ``(framework, path)`` for every supported agent source to read.
    entries: list[tuple[str, str]] = field(default_factory=list)


def discover(
    tree: Path,
    scope: str,
    *,
    max_python_files: int,
    gitlinks: dict[str, str] | None = None,
) -> _Discovered:
    result = Observations(scope)
    for path, commit in (gitlinks or {}).items():
        # A gitlink outside the scope arrived with an in-scope link's target,
        # which discovery never walks into; it is not this scope's to name.
        if scope == ".":
            result.submodules[path] = commit
        elif PurePosixPath(path).is_relative_to(scope):
            result.submodules[PurePosixPath(path).relative_to(scope).as_posix()] = commit
    root = tree / scope
    if root.is_symlink():
        raise ConfigError(f"Application scope is not a regular directory: {scope}")
    if not root.exists():
        result.status = "absent"
        result.limits.append(
            f"Scope {scope!r} is absent in this tree. If the application moved, "
            "select its old path with --base-scope and new path with --scope."
        )
        return _Discovered(result)
    if not root.is_dir() or root.is_symlink():
        raise ConfigError(f"Application scope is not a regular directory: {scope}")
    root = root.resolve()
    if not root.is_relative_to(tree.resolve()):
        raise ConfigError(f"Application scope escapes its tree: {scope}")
    python_files = [p for p in _candidate_files(root) if p.suffix == ".py"]
    # Test code is not the application (#876). A test double's agent must not
    # establish the scope, and a test file's own defects (a tool defined twice,
    # an unsupported framework, a parse failure) must not stand in for the
    # application's. Tests are listed, not read.
    result.excluded_tests = sorted(
        p.relative_to(root).as_posix()
        for p in python_files
        if _is_test_path(p.relative_to(root).as_posix())
    )
    tests = set(result.excluded_tests)
    python_files = [p for p in python_files if p.relative_to(root).as_posix() not in tests]
    for file in python_files:
        if file.stat().st_size > MAX_PYTHON_BYTES:
            result.gap(f"Python input exceeds {MAX_PYTHON_BYTES} bytes: {file.relative_to(root)}")
    if result.limits:
        result.status = "partial"
        return _Discovered(result)
    linked = _observe_links(result, tree.resolve(), root, python_files)
    detected = detect_workspace(root, max_python_files=max_python_files)
    if detected.python_parse_truncated:
        result.gap(f"Python discovery truncated at {max_python_files} files.")
    # `detected.host_discovery_incomplete_paths` is deliberately not a gap. It
    # is the host-configuration census, which counts every link that could
    # conceal a host path, `CLAUDE.md -> AGENTS.md` included. The links that can
    # conceal application source were censused above, by `_observe_links`.
    for item in detected.excluded_sources:
        result.gap(f"Excluded candidate: {item}", source=item.get("path"))
    entries = sorted(
        {
            (f.type, p)
            for f in detected.frameworks
            if f.type in SUPPORTED
            for p in f.candidate_files
            if p not in linked and p not in tests
        }
    )
    return _Discovered(result, root, python_files, linked, detected, tests, entries)


def observe(found: _Discovered, *, max_python_files: int, census: bool) -> Observations:
    """Read one discovered side: every module's parse, the census, its sources.

    ``census`` is False only when neither side found a supported agent source
    (#876 review). No agent is then read on either side, so no census limit
    could qualify a row: it would only turn ``not_established`` into
    ``partial`` over the repository's own ``.tools`` (``artifacts.tools.append``).
    """

    result = found.result
    if found.root is None:
        return result
    root, python_files, linked = found.root, found.python_files, found.linked
    # Discovery omits malformed Python; preserve that gap rather than an empty
    # candidate list becoming negative evidence. Bound this second parse too.
    if len(python_files) > max_python_files:
        result.gap(f"Python input census exceeds {max_python_files} files.")
    parsed: dict[str, tuple[ast.Module, str]] = {}
    for file in python_files[:max_python_files]:
        relative = file.relative_to(root).as_posix()
        if relative in linked:
            continue
        try:
            text = decode_python_source(file.read_bytes())
            tree = parse_python(text, filename=file)
        except UnicodeError:
            result.gap(f"Python input encoding could not be read: {relative}", source=relative)
            continue
        except (SyntaxError, ValueError, RecursionError, OSError):
            result.gap(
                f"Python input could not be parsed: {relative}",
                source=relative,
            )
            continue
        if census:
            parsed[relative] = (tree, text)
    for framework in found.detected.frameworks:
        if framework.type not in SUPPORTED and framework.candidate_files:
            for path in framework.candidate_files:
                if path in found.tests:
                    continue
                result.gap(
                    f"Application comparison does not yet support {framework.type}: {path}",
                    source=path,
                )
    if census:
        _census(result, root, parsed, python_files, found.detected, found.entries)
    sources = [
        ToolSourceConfig(id=f"{kind}:{path}", type=kind, path=path) for kind, path in found.entries
    ]
    result.sources = [{"type": s.type, "path": s.path} for s in sources]
    for source in sources:
        _observe_source(result, root, source)
    _attach_call_sites(result)
    result.unread = _unread(found)
    return result


#: Directories of installed or compiled code: not the application's.
_INSTALLED = frozenset({"__pycache__", "node_modules", "site-packages"})


def _unread(found: _Discovered) -> list[str]:
    """Each part of the scope whose Python was not read for the lists it may change, by path (#1249 review).

    One question, asked of what was read and never of why the rest was not. A
    file past the cap, one that does not parse or decode, one in a directory
    discovery skips, a link and a submodule are all here because nothing read
    them, and so is whatever a later limit leaves out.
    """

    root, result = found.root, found.result
    assert root is not None
    python = {file.relative_to(root).as_posix() for file in found.python_files} | found.linked | result.submodules.keys()
    for directory, names, files in os.walk(root):
        within = Path(directory)
        names[:] = [name for name in names if not (name.startswith(".") or name in _INSTALLED or (within / name / "pyvenv.cfg").exists())]
        python.update((within / name).relative_to(root).as_posix() for name in files if name.endswith(".py"))
    read = {root / path for path in result.changes}
    tests = {path for path in python if _is_test_path(path) or not FIXTURE_DIRS.isdisjoint(PurePosixPath(path).parts)}
    return sorted(path for path in python - tests if _resolved(root / path) not in read)


def _census(
    result: Observations,
    root: Path,
    parsed: dict[str, tuple[ast.Module, str]],
    python_files: list[Path],
    detected: Any,
    entries: list[tuple[str, str]],
) -> None:
    """What can change an agent outside the constructions its reader reads.

    A copy of an agent that passes its own tools, or a change to an agent's
    tools, can live in a module no reader reads as an SDK source; and an
    agent subclass defined in one module can be instantiated in another
    (#876 review).
    """

    censuses: dict[str, Any] = {}
    #: Google ADK agent subclasses each module defines, by name, with their line.
    adk_subclasses: dict[str, dict[str, int]] = {}
    # The SDK reader reads its own sources' copies and changes.
    read_as_sdk = {
        path
        for framework in detected.frameworks
        if framework.type == "openai_agents_sdk"
        for path in framework.candidate_files
    }
    read_as_adk = {
        path
        for framework in detected.frameworks
        if framework.type == "google_adk"
        for path in framework.candidate_files
    }
    # Top-level names a module in the scope can be imported by.
    local_modules = frozenset(
        {
            PurePosixPath(file.relative_to(root).as_posix()).parts[0].removesuffix(".py")
            for file in python_files
        }
        # The scope, and every package above it, may be what its modules
        # import through (``from svc.app.agents_def import …``).
        | {root.name}
        | set(PurePosixPath(result.scope).parts)
    )
    for relative, (tree, text) in parsed.items():
        censuses[relative] = census_module(
            tree,
            text,
            local_modules,
            read_as_sdk=relative in read_as_sdk,
            read_as_adk=relative in read_as_adk,
        )
        if "google.adk" in text:
            found = adk_agent_subclasses(tree)
            if found:
                adk_subclasses[relative] = found
    result.changes = _changes(parsed, censuses)
    sdk_sources = {path for kind, path in entries if kind == "openai_agents_sdk"}
    for path, census in sorted(censuses.items()):
        if path in sdk_sources:
            # The SDK reader reads these itself, against the agents it saw.
            continue
        if census.copies:
            result.gap(
                f"An agent copy at {path}:{census.copies[0]} passes its own tools, handoffs "
                "or MCP servers in a module that does not import the OpenAI Agents SDK; it "
                "is not read.",
                source=path,
            )
        changes = [
            line for line, built in census.changes if not _plain_scope_class(built, censuses)
        ]
        if changes:
            result.gap(
                f"An object's tools, handoffs, MCP servers or sub-agents are changed at "
                f"{path}:{changes[0]}, in a module the comparison does not read for "
                "that; agents it reaches are not established.",
                source=path,
            )
    # A subclass is read where it is used. The defining module's reader names
    # an instance it builds there; every other module that uses the class is
    # named here. A subclass nothing uses is no agent (#876 review).
    defined = (
        ("an OpenAI Agents SDK", {path: census.subclasses for path, census in censuses.items()}),
        ("a Google ADK", adk_subclasses),
    )
    for framework, table in defined:
        for defining, classes in sorted(table.items()):
            for name, line in sorted(classes.items()):
                for path in _subclass_users(name, defining, censuses):
                    result.gap(
                        f"{path} uses {name}, {framework} agent subclass defined at "
                        f"{defining}:{line}; agents built from it are not read.",
                        source=path,
                    )


def _changes(parsed: dict[str, tuple[ast.Module, str]], censuses: dict[str, Any]) -> dict[str, list[ListChange]]:
    """What each module may change of an agent's lists; none of one nested too deep to read, which ``_unread`` names."""

    found: dict[str, list[ListChange]] = {}
    builders = agent_builders(parsed.values())
    # A class of the scope that may stand in for another object, by name: one
    # derived from it in another module does too (#1250 review).
    stand_ins = stand_in_classes(node for tree, _ in parsed.values() for node in ast.walk(tree) if isinstance(node, ast.ClassDef))
    for path, (tree, text) in parsed.items():
        try:
            changes = list_changes(tree, text, builders, stand_ins)
        except RecursionError:
            continue
        found[path] = [change for change in changes if not _plain_scope_class(change.built_from, censuses, stand_ins)]
    return found


def _subclass_users(name: str, defining: str, censuses: dict[str, Any]) -> list[str]:
    """Every other module whose code uses ``name`` from ``defining``.

    A package that re-exports the class (``from app.core import *``) provides
    it too, transitively.
    """

    providers = {defining}
    grown = True
    while grown:
        grown = False
        for path, other in censuses.items():
            if path not in providers and any(
                other.reexports(name, provider) for provider in providers
            ):
                providers.add(path)
                grown = True
    return [
        path
        for path, other in sorted(censuses.items())
        if path != defining and any(other.uses(name, provider) for provider in providers)
    ]


def _plain_scope_class(
    built: tuple[str, str] | None, censuses: dict[str, Any], stand_ins: frozenset[str] = frozenset()
) -> bool:
    """Whether a receiver was built from a class the scope defines that is no agent.

    ``p = Payload(); p.tools = specs`` with ``Payload`` a model in
    ``app/schemas.py`` changes a request payload, not an agent (#876 review).
    ``stand_ins``: the scope's classes, by name, whose call may give back
    another object or whose instance may answer with one's attributes
    (``stand_in_classes``).
    """
    if built is None:
        return False
    tail, name = built
    defining = [
        census
        for path, census in censuses.items()
        if PurePosixPath(path).stem == tail
        or (PurePosixPath(path).name == "__init__.py" and PurePosixPath(path).parent.name == tail)
    ]
    return bool(defining) and name not in stand_ins and all(
        name in census.classes and name not in census.subclasses for census in defining
    )


def _resolved(path: Path) -> Path | None:
    try:
        return path.resolve(strict=True)
    except (OSError, RuntimeError):
        return None


def _observe_links(
    result: Observations, tree: Path, root: Path, python_files: list[Path]
) -> set[str]:
    """Census every link under the scope, and gap the ones that hide source.

    Discovery's inventory cannot be the census: it drops a path that does not
    resolve, or resolves out of the scope, so a dangling `agent.py` link read as
    a removed agent. Nothing here is read through a link. Returns the linked
    `*.py` paths, and the linked directories that hold Python, which are never
    reader inputs.

    - A `*.py` link whose target is a Python input this scope already reads is
      compared at that target's own path; reading the alias too made one agent
      two ambiguous ones. Any other `*.py` link is a gap over its path.
    - A link to a directory outside the scope that holds Python is a gap: the
      scope's reader never walks it.
    - A link that resolves to nothing in the tree is a gap only where the other
      side reads source at or beneath it (`_reconcile_unresolved_links`), so
      `agent/VERSION -> ../../VERSION` changes nothing.
    - Any other link (`CLAUDE.md -> AGENTS.md`, a directory read at its own
      path) is outside Python discovery, as in a checkout.
    """

    read_directly = {p.resolve() for p in python_files if not p.is_symlink()}
    linked_python: set[str] = set()
    for directory, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if not _skip_part(name)]
        for name in sorted(dirnames + filenames):
            path = Path(directory) / name
            if not path.is_symlink():
                continue
            relative = path.relative_to(root).as_posix()
            target = _resolved(path)
            if name.endswith(".py"):
                linked_python.add(relative)
                if target not in read_directly:
                    result.gap(f"Linked Python input: {relative}", source=relative)
            elif target is None or not target.is_relative_to(tree):
                result.unresolved_links.append(relative)
            elif target.is_dir() and not _read_by_scope(root, target) and any(
                candidate.suffix == ".py" for candidate in target.rglob("*")
            ):
                linked_python.add(relative)
                result.gap(
                    f"Linked directory holds Python outside the scope: {relative}",
                    source=relative,
                )
    return linked_python


def _read_by_scope(root: Path, target: Path) -> bool:
    return target.is_relative_to(root) and not any(
        _skip_part(part) for part in target.relative_to(root).parts
    )


def _note_supplied(result: Observations, path: str, observation: Any) -> tuple[str, str]:
    """The agent an observation constructs, ``(path, name)``, with the builders a caller's
    arguments reach its construction through and the calls, when they do (#1148)."""

    key = (path, observation.agent)
    if observation.supplying_builders:
        builders, calls = result.supplied.setdefault(key, ([], []))
        builders.extend(item for item in observation.supplying_builders if item not in builders)
        calls.extend(item for item in observation.supplying_calls if item not in calls)
    return key


def _attach_call_sites(result: Observations) -> None:
    """A binding of an agent a builder's caller supplies is a binding of the agent that call builds (#1148)."""

    for key, binding in result.bindings.items():
        if key[:2] in result.supplied:
            binding["call_sites"] = list(result.supplied[key[:2]][1])


def _observe_source(result: Observations, root: Path, source: ToolSourceConfig) -> None:
    """Each reader's unlocated gaps cover its input file, not other sources.

    A reader's agent-level observations narrow that further. Cross-module
    binding resolution remains the reader's responsibility, never a name join.
    """
    bag = ArtifactBag()
    # Tools bound as objects are read for this comparison only (#910).
    with reading_object_bindings(_is_test_path):
        if source.type == "openai_agents_sdk":
            loaded = [load_openai_sdk_static_tools(source, None, root)]
            artifacts = None
        else:
            loaded, artifacts = load_google_adk_artifacts(None, root, sources=[source])
            if artifacts is not None:
                bag.set("google_adk", artifacts)
    attributed = set()
    constructed, handoff_targets = set(), set()
    #: ``(path, agent) -> {target name: why}``: a handoff target the reader
    #: named on a guess or could not identify (#1146 review).
    guessed_handoffs: dict[tuple[str, str], dict[str, str]] = {}
    for item in loaded:
        for observation in item.binding_observations:
            path = _source_path(root, observation.source)
            constructed.add(_note_supplied(result, path, observation))
            if observation.handoff_issues:
                guessed_handoffs.setdefault((path, observation.agent), {}).update(observation.handoff_issues)
            if observation.source_identity_fallback:
                result.identity_fallbacks.add((path, observation.agent))
            if observation.source_construction_labels:
                result.construction_labels.setdefault((path, observation.agent), set()).update(
                    observation.source_construction_labels
                )
            handoff_targets.update((path, name) for name in observation.handoff_names)
            if not observation.tools_complete or not observation.handoffs_complete:
                for message in observation.issues or ["Incomplete observed binding list."]:
                    # The agent-level statement of a cause that can rebind any
                    # name in the agent's module doubts every definition the
                    # agent binds, one only the other side lists included
                    # (#1147 review).
                    result.gap(
                        message,
                        source=_source_path(root, observation.source),
                        agent=observation.agent,
                        doubts=(DOUBT_CONSTRUCTION, DOUBT_DEFINITION_IDENTITY)
                        if observation.constructor_rebinds_any and message in observation.constructor_issues.values()
                        else (),
                    )
                    attributed.add(message)
            # A binding the reader made on a guess is reported, never as an
            # established row: each tool the name may really be carries the
            # reason on the side it is present, and the whole agent does when
            # one of them cannot be named (#879 review).
            for tool_name, message in observation.tool_issues.items():
                result.gap(
                    message,
                    source=_source_path(root, observation.source),
                    agent=observation.agent,
                    tool=None if tool_name == ANY_TOOL else tool_name,
                    doubts=observation.tool_issue_doubts.get(tool_name, ()),
                )
                attributed.add(message)
        for warning in item.warnings:
            if warning not in attributed:
                result.gap(warning, source=source.path)
                attributed.add(warning)
        for omission in item.omissions:
            result.gap(f"Omitted source surface: {omission}", source=source.path)
    if artifacts is not None:
        # A tool reference the reader could not follow to a definition
        # carries its agent and named reason beside the warning (#864): scope
        # the gap to that agent and say why, rather than covering the file.
        # One warning can stand for several agents: a module-level wrapper
        # two agents share has one sentence. Every record gets its own gap, so
        # no agent's uncertainty is carried by another's (#879 review).
        unresolved: dict[str, list[dict[str, Any]]] = {}
        for record in artifacts.unresolved_references:
            if isinstance(record.get("warning"), str):
                unresolved.setdefault(record["warning"], []).append(record)
        for warning in artifacts.warnings:
            if warning not in attributed:
                records = unresolved.get(warning)
                if not records:
                    result.gap(warning, source=source.path)
                for record in records or []:
                    detail = record["detail"]
                    result.gap(
                        warning
                        if detail in warning
                        else f"{warning} Not resolved because {detail}.",
                        source=source.path,
                        agent=record["agent_name"],
                    )
                attributed.add(warning)
    result.handoff_only |= handoff_targets - constructed
    # One identity a reader observed at more than one construction site. The
    # reader already names it as incomplete; a tool both sites bind the same
    # way is one binding of it, not an ambiguous one (#876 review).
    sites: dict[tuple[str, str], int] = {}
    # Where each tool is listed when one ADK name is constructed more than
    # once: the row points at a construction that lists it (#872).
    tool_sites: dict[tuple[str, str], dict[str, list[str]]] = {}
    # What a tool or handoff is bound under when only under a condition
    # (#909); ``None`` once any construction binds it unconditionally.
    bound_when: dict[tuple[str, str], dict[str, list[str] | None]] = {}
    for item in loaded:
        for observation in item.binding_observations:
            site = (_source_path(root, observation.source), observation.agent)
            sites[site] = sites.get(site, 0) + 1
            construction_locations = tool_sites.setdefault(site, {})
            for name, locations in observation.tool_sites.items():
                construction_locations[name] = list(dict.fromkeys((*construction_locations.get(name, []), *locations)))
            for name, locations in observation.handoff_sites.items():
                label = f"handoff:{name}"
                construction_locations[label] = list(dict.fromkeys((*construction_locations.get(label, []), *locations)))
            held = bound_when.setdefault(site, {})
            for name in (*observation.tool_names, *observation.object_bindings):
                _hold(held, name, observation.tool_conditions.get(name))
            for name in observation.handoff_names:
                _hold(held, f"handoff:{name}", observation.handoff_conditions.get(name))
    # A Google ADK agent's sub-agents are its records', not its observation's.
    for record in artifacts.sub_agents if artifacts is not None else []:
        if "sub_agent_count" not in record or not isinstance(record.get("agent_name"), str):
            continue
        held = bound_when.setdefault(
            (_source_path(root, str(record.get("source_ref") or "")), record["agent_name"]), {}
        )
        conditions = record.get("conditions") or {}
        for name in record.get("sub_agents") or []:
            _hold(held, f"handoff:{name}", conditions.get(name))
    tools, warnings = _canonical_tools(result, source, loaded)
    for warning in warnings:
        result.gap(warning, source=source.path)
    graph, _ = resolve_agent_binding_graph(None, tools, bag, loaded)
    tool_by_id = {t.id: t for t in tools}
    agent_keys = {}
    ambiguous_agents = set()
    for agent in graph.agents:
        key = (_source_path(root, agent.source_ref or ""), agent.name)
        agent_keys[agent.agent_id] = key
        if key in result.agents:
            result.gap(f"Ambiguous agent identity: {key}", source=key[0], agent=key[1])
            ambiguous_agents.add(key)
            for binding in list(result.bindings):
                if binding[:2] == key:
                    result.bindings.pop(binding)
        result.agents[key] = {
            "name": agent.name,
            "source": key[0],
            "location": agent.source_pointer,
        }
    for record in artifacts.sub_agents if artifacts is not None else []:
        if record.get("guessed_sub_agents") and isinstance(record.get("agent_name"), str):
            # A Google ADK sub-agent named on a guess (#1146 review).
            guessed_handoffs.setdefault(
                (_source_path(root, str(record.get("source_ref") or "")), record["agent_name"]), {}
            ).update(record["guessed_sub_agents"])
        if "unread" in record and isinstance(record.get("agent_name"), str):
            # A sub-agent list read only in part: a limit on its agent, at its
            # construction, not on every agent of the file (#909 review).
            message = adk_unnamed_sub_agents(record["agent_name"], record)
            result.gap(
                message,
                source=_source_path(root, str(record.get("source_ref") or "")),
                agent=record["agent_name"],
            )
            attributed.add(message)
    if artifacts is not None:
        # A Google ADK list read only in part is a limit its agent already
        # carries; the toolset record beside it names no agent, and would
        # otherwise cover every agent in the file (#909 review).
        incomplete = {
            (_source_path(root, observation.source), observation.agent)
            for item in loaded
            for observation in item.binding_observations
            if not observation.tools_complete
        }
        dynamic = [toolset for toolset in artifacts.toolsets if toolset.dynamic or not toolset.resolved]
        if dynamic and all(
            toolset.kind == "dynamic"
            and toolset.agent_name
            and (_source_path(root, toolset.source_ref or ""), toolset.agent_name) in incomplete
            for toolset in dynamic
        ):
            attributed.update(
                f"Google ADK toolset {toolset.name or toolset.kind!r} is not statically enumerable."
                for toolset in dynamic
            )
    for issue in graph.issues:
        if (
            issue.kind in {"ambiguous_root_agent", "missing_binding_evidence"}
            or issue.message in attributed
        ):
            continue
        agent_key = agent_keys.get(issue.agent_id)
        result.gap(
            issue.message,
            source=agent_key[0] if agent_key else source.path,
            agent=agent_key[1] if agent_key else None,
        )
    ambiguous_bindings = set()
    for edge in graph.tool_edges:
        key = agent_keys[edge.agent_id]
        if key in ambiguous_agents:
            continue
        tool = tool_by_id[edge.tool_id]
        definition = _definition(root, tool, key[1])
        if definition.get("unestablished"):
            result.gap(
                definition["unestablished"],
                source=key[0],
                agent=key[1],
                tool=tool.name,
                affects="implementation",
            )
        elif definition["implementation_sha256"] is None:
            result.gap(
                f"Implementation location unresolved: {tool.name} ({tool.source_ref}).",
                source=key[0],
                agent=key[1],
                tool=tool.name,
                affects="implementation",
            )
        binding_key = (*key, tool.name)
        if binding_key in ambiguous_bindings:
            continue
        binding = {
            "agent": key[1],
            "agent_source": key[0],
            "tool": tool.name,
            "binding_location": edge.source_pointer,
            "edge_type": edge.edge_type,
            "definition": definition,
            "input_schema": tool.input_schema,
            "output_schema": tool.output_schema,
            "signature": tool.function_signature,
            "evidence_basis": edge.provenance_kind,
            **_import_path(tool, key[0]),
        }
        condition = bound_when.get(key, {}).get(tool.name)
        if condition:
            binding["bound_when"] = condition
        listed = tool_sites.get(key, {}).get(tool.name)
        if listed:
            binding["binding_location"] = listed[0]
            if len(listed) > 1:
                binding["construction_sites"] = listed
        if binding_key not in result.bindings:
            reach = _reach(root, tool)
            if reach:
                binding["reach"] = reach
            binding["effect_evidence"] = _effect_evidence(tool, reach)
        if binding_key in result.bindings:
            if sites.get(key, 0) > 1 and _meaning(result.bindings[binding_key]) == _meaning(
                binding
            ):
                # Both constructions of one merged identity bind this callable
                # identically: a true binding of that identity, kept beside the
                # gap that already names its constructions.
                continue
            result.gap(
                f"Ambiguous tool identity: {binding_key}",
                source=key[0],
                agent=key[1],
                tool=tool.name,
                doubts=(DOUBT_DEFINITION_IDENTITY,),
            )
            result.bindings.pop(binding_key)
            ambiguous_bindings.add(binding_key)
            continue
        result.bindings[binding_key] = binding
    for item in loaded:
        for observation in item.binding_observations:
            key = (_source_path(root, observation.source), observation.agent)
            if key in ambiguous_agents:
                continue
            for name, payload in observation.object_bindings.items():
                binding_key = (*key, name)
                if binding_key in ambiguous_bindings:
                    continue
                binding = _object_binding(key, name, payload, observation.source_pointer)
                if payload.get("unread"):
                    result.gap(
                        binding["definition"]["unestablished"],
                        source=key[0],
                        agent=key[1],
                        tool=name,
                        affects="implementation",
                    )
                condition = bound_when.get(key, {}).get(name)
                if condition:
                    binding["bound_when"] = condition
                listed = tool_sites.get(key, {}).get(name)
                if listed:
                    binding["binding_location"] = listed[0]
                    if len(listed) > 1:
                        binding["construction_sites"] = listed
                if binding_key in result.bindings:
                    if sites.get(key, 0) > 1 and _meaning(result.bindings[binding_key]) == _meaning(binding):
                        continue
                    result.gap(
                        f"Ambiguous tool identity: {binding_key}",
                        source=key[0],
                        agent=key[1],
                        tool=name,
                        doubts=(DOUBT_DEFINITION_IDENTITY,),
                    )
                    result.bindings.pop(binding_key)
                    ambiguous_bindings.add(binding_key)
                    continue
                result.bindings[binding_key] = binding
    for edge in graph.handoff_edges:
        source, target = agent_keys[edge.source_agent_id], agent_keys[edge.target_agent_id]
        if source in ambiguous_agents or target in ambiguous_agents:
            continue
        key = (*source, f"handoff:{target[0]}:{target[1]}")
        if not edge.complete:
            # A readable candidate survives an incomplete construction. Its
            # uncertainty belongs to this binding even when both sides list
            # the same handoff. On its own it doubts only whether the agent
            # holds it: the construction or its list was read in part.
            result.gap(
                "This handoff binding was read from an incomplete construction.",
                source=source[0],
                agent=source[1],
                tool=key[2],
                doubts=(DOUBT_CONSTRUCTION,),
            )
        guessed = guessed_handoffs.get(source, {}).get(target[1])
        if guessed:
            # Which agent the target is was guessed or refused: the target's
            # identity, so equal readings are no evidence (#1146 review).
            result.gap(
                guessed,
                source=source[0],
                agent=source[1],
                tool=key[2],
                doubts=(DOUBT_DEFINITION_IDENTITY,),
            )
        result.bindings[key] = {
            "agent": source[1],
            "agent_source": source[0],
            "tool": target[1],
            "edge_type": edge.edge_type,
            "target_source": target[0],
            "binding_location": edge.source_pointer,
            "evidence_basis": edge.provenance_kind,
        }
        condition = bound_when.get(source, {}).get(f"handoff:{target[1]}")
        if condition:
            result.bindings[key]["bound_when"] = condition
        listed = tool_sites.get(source, {}).get(f"handoff:{target[1]}")
        if listed:
            result.bindings[key]["binding_location"] = listed[0]
            if len(listed) > 1:
                result.bindings[key]["construction_sites"] = listed

    settings_by_agent: dict[tuple[str, str], dict[str, str] | None] = {}
    settings_issues: dict[tuple[str, str], set[str]] = {}
    for item in loaded:
        for observation in item.binding_observations:
            key = (_source_path(root, observation.source), observation.agent)
            settings_issues.setdefault(key, set()).update(observation.agent_settings_issues)
            if key in settings_by_agent and settings_by_agent[key] != observation.agent_settings:
                settings_by_agent[key] = None  # Conflicting constructions supply no selected setting.
            else:
                settings_by_agent[key] = observation.agent_settings
    for key, binding in result.bindings.items():
        for message in sorted(settings_issues.get(key[:2], ())):
            result.gap(message, source=key[0], agent=key[1], tool=key[2], doubts=(DOUBT_SETTINGS,))
        settings = settings_by_agent.get(key[:2])
        if key[:2] in settings_by_agent and settings is None:
            result.gap(
                "Conflicting constructions supply different declared agent settings.",
                source=key[0], agent=key[1], tool=key[2], doubts=(DOUBT_SETTINGS,),
            )
        if settings:
            binding["agent_settings"] = dict(settings)


def _object_binding(
    key: tuple[str, str], name: str, payload: dict[str, Any], pointer: str | None
) -> dict[str, Any]:
    """One tool bound as an object (#910): its identity is the compared meaning.

    ``object`` holds what the binding is — an MCP server's transport, host or
    program, credential names and filter; the agent an agent tool wraps; a
    hosted or built-in tool's name — and never a URL's path or query, a header
    value or a command's arguments, which only a digest stands for. Where it
    is built is evidence, as a function's location is.
    """

    location = str(payload.get("location") or "")
    path, _, line = location.rpartition(":")
    definition: dict[str, Any] = {
        "source": path or location,
        "line": int(line) if line.isdecimal() else None,
        "implementation_sha256": _digest(payload["identity"]),
    }
    unread = payload.get("unread") or []
    if unread:
        definition["unestablished"] = (
            f"What {name} is bound to is read only in part: {'; '.join(unread)}. Whether it "
            "changed is not established."
        )
    binding: dict[str, Any] = {
        "agent": key[1],
        "agent_source": key[0],
        "tool": name,
        "binding_location": pointer,
        "edge_type": "object_tool",
        "definition": definition,
        "object": payload["identity"],
        "evidence_basis": "ast_extraction",
    }
    if payload.get("evidence"):
        binding["object_evidence"] = payload["evidence"]
    return binding


def _hold(held: dict[str, list[str] | None], name: str, alternatives: list[str] | None) -> None:
    """Record one construction's condition for ``name``: unconditional wins."""

    if name in held and held[name] is None:
        return
    held[name] = None if alternatives is None else sorted(set(held.get(name) or []) | set(alternatives))


def _noun(before: dict[str, Any] | None, after: dict[str, Any] | None) -> str:
    """A tool bound as an object is not a callable the source defines (#910)."""

    return "tool object" if (after or before or {}).get("object") else "callable"


def _bound(binding: dict[str, Any]) -> str:
    alternatives = binding.get("bound_when")
    return "only when " + " or ".join(alternatives) if alternatives else "unconditionally"


def _canonical_tools(
    result: Observations, source: ToolSourceConfig, loaded: list[Any]
) -> tuple[list[Any], list[str]]:
    """Build one source's catalog; a tool name defined twice is a limit on that name.

    The catalog refuses a duplicate definition, which is right for a reviewed
    manifest and wrong here: one file defining `_tool` twice refused every
    other agent's comparison (#876). The name is dropped from this source's
    tools and binding observations, so no agent binds either definition, and
    it is a gap over every binding of that name in this file; the agents'
    other tools are still compared. Ported from PR #880.
    """

    while True:
        try:
            return _build_canonical_tools(loaded)
        except InputParseError as exc:
            if exc.details.get("failure") != DUPLICATE_TOOL_IN_SOURCE:
                raise
            name = exc.details.get("tool_name")
            before = sum(len(item.tools) for item in loaded)
            for item in loaded:
                item.tools = [tool for tool in item.tools if tool.name != name]
                for observation in item.binding_observations:
                    observation.tool_names = [n for n in observation.tool_names if n != name]
                    observation.tool_locators.pop(name, None)
                    observation.tool_issues.pop(name, None)
            if not isinstance(name, str) or sum(len(item.tools) for item in loaded) == before:
                raise
            result.gap(
                f"{source.path} defines the tool {name!r} more than once; which "
                "definition an agent binds is not established.",
                source=source.path,
                tool=name,
                doubts=(DOUBT_DEFINITION_IDENTITY,),
            )


def _reconcile_submodules(base: Observations, head: Observations) -> None:
    """Name each submodule the comparison did not read, by what it can hide.

    Discovery never reads into a submodule; a checkout without
    ``--recurse-submodules`` leaves an empty directory, and so does the
    materializer. The same gitlink commit on both sides is the same content, so
    it cannot carry a change: it is named as a limit and nothing more. Any
    other gitlink is a gap over its own path on each side that has it, and over
    the whole scope when it is the selected scope itself.
    """

    for path in sorted(base.submodules.keys() | head.submodules.keys()):
        before, after = base.submodules.get(path), head.submodules.get(path)
        where = "the selected scope" if path == "." else path
        if before == after:
            message = f"Submodule content is not read (unchanged commit {before[:12]}): {where}"
            base.limits.append(message)
            head.limits.append(message)
            continue
        for side, commit in ((base, before), (head, after)):
            if commit is not None:
                side.gap(
                    f"Submodule content is not read (commit {commit[:12]}): {where}",
                    source=None if path == "." else path,
                )


def _reconcile_unresolved_links(base: Observations, head: Observations) -> None:
    """Gap a link that resolves to nothing where the other side reads source.

    Such a link hides nothing on its own: its content is not in the
    repository on either side. It hides a change only when it replaced source
    the other side reads, at its path or beneath it, which would otherwise be
    reported as a definite removal or addition.
    """

    for side, other in ((base, head), (head, base)):
        read = {path for path, _name in other.agents} | {s["path"] for s in other.sources}
        for link in side.unresolved_links:
            if any(path == link or path.startswith(link + "/") for path in read):
                side.gap(f"Linked input resolves outside the tree: {link}", source=link)


def _import_path(tool: Any, agent_source: str) -> dict[str, Any]:
    """How the agent's module reached a definition in another module (#864).

    Each step names the module read, the line of the binding followed and that
    module's digest. Evidence, not meaning: moving an import is not a change.
    """
    raw = tool.extraction.get("import_resolutions")
    if not isinstance(raw, list):
        return {}
    paths = [
        item
        for item in raw
        if isinstance(item, dict)
        and item.get("steps")
        and item["steps"][0].get("path") == agent_source
    ]
    return {"import_path": paths} if paths else {}


def _meaning(binding: dict[str, Any]) -> dict[str, Any]:
    return {
        k: v
        for k, v in binding.items()
        if k
        not in {
            "binding_location",
            "definition",
            "evidence_basis",
            "agent_source",
            "import_path",
            "construction_sites",
            "call_sites",
            "reach",
            "effect_evidence",
            "object_evidence",
        }
    } | {"implementation_sha256": binding.get("definition", {}).get("implementation_sha256")}


def _compared_meanings(
    before: dict[str, Any], after: dict[str, Any], target_moves: dict[str, str] | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Both sides' compared meanings; a handoff target moved by the change is read at its new path."""

    before_meaning = _meaning(before)
    if "target_source" in before_meaning:
        path = before_meaning["target_source"]
        before_meaning["target_source"] = (target_moves or {}).get(path, path)
    return before_meaning, _meaning(after)


def _differs(
    before: dict[str, Any], after: dict[str, Any], target_moves: dict[str, str] | None = None
) -> bool:
    """Whether a binding read on both sides reads differently: the one test of a difference.

    Anything that tiers candidates asks this, so a row and a tier never
    disagree on what differs (#1146).
    """

    before_meaning, after_meaning = _compared_meanings(before, after, target_moves)
    return before_meaning != after_meaning


def _unread_implementation(binding: dict[str, Any]) -> bool:
    """A callable whose implementation was not read: its missing digest is no reading."""

    return "definition" in binding and binding["definition"].get("implementation_sha256") is None


def _kept_doubts(reasons: Iterable[frozenset[str]]) -> set[str]:
    """What the reasons doubt beyond whether the agent holds the binding.

    Each item is one reason's kinds; a reason with none is unclassified. A
    doubt about which definition or setting is bound means the meaning was
    not read from what is bound, so equal meanings are no evidence (#1146).
    """

    kept: set[str] = set()
    for kinds in reasons:
        kept |= (kinds - AGENT_DOUBTS) if kinds else {DOUBT_UNCLASSIFIED}
    return kept


def _reads_the_same(
    before: dict[str, Any],
    after: dict[str, Any],
    target_moves: dict[str, str] | None = None,
    reasons: Iterable[frozenset[str]] = (),
) -> bool:
    """Both sides were read from what is bound, and read the same (#1146).

    ``reasons`` holds the kinds of each reason that makes the binding
    uncertain. Such a binding is not a candidate change, and not a row, only
    when every reason doubts no more than whether its agent holds it or which
    file an import search reaches (``AGENT_DOUBTS``); that is said once, for
    the agent, in ``read_same``. Equal meanings are no reading when the
    implementation was read on neither side, or a reason doubts which
    definition or settings are bound or is unclassified: the binding stays a
    candidate row.
    """

    return not (
        _differs(before, after, target_moves)
        or _unread_implementation(before)
        or _unread_implementation(after)
        or _kept_doubts(reasons)
    )


#: A place a reason names: a Python file's line, or any file's line the
#: evidence search spells from the repository root (``the repository's
#: bin/run:3``, a script or a notebook; #1148).
_REASON_PLACE = re.compile(r"(?<=the repository's )[\w.\-/]+:\d+|[\w.\-/]+\.py:\d+")
_IMPORT_PLACE = re.compile(r"an import at ([\w.\-/]+\.py:\d+) retains")


def _caveats(
    uncertainty: dict[str, list[str]],
    key: tuple[str, str, str],
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    base: Observations,
    head: Observations,
) -> list[dict[str, Any]]:
    """Each whole-program reason on a stated row, with the side and the place it names.

    The place is the last ``file:line`` the reason names: the reasons name the
    agent first and the cause last (``agent 'x' at app.py:24: … used opaquely
    in app.py:32``), except that a retained value is placed at the import
    that retains it (``an import at main.py:3 retains the constructed value
    from app.py:24``), and a call no reader reads where it was found first
    (#1148). A reason that names none (a census bound) is placed where
    that side binds the tool, or, on the side that does not bind it, at that
    side's construction of the agent; else at the other side's binding. Paths
    are scope-relative, as the bindings' are, until they are published.
    """

    caveats: list[dict[str, Any]] = []
    for side in ("base", "head"):
        observed, binding, other = (base, before, after) if side == "base" else (head, after, before)
        construction = (observed.agents.get(key[:2]) or {}).get("location")
        fallback = (binding or {}).get("binding_location") or construction or (other or {}).get("binding_location")
        for reason in uncertainty.get(side, []):
            places = [observed.outside_calls[reason]] if observed.outside_calls.get(reason) else []
            places = places or _IMPORT_PLACE.findall(reason) or _REASON_PLACE.findall(reason)[-1:]
            item = {"side": side, "reason": reason, "at": places[0] if places else fallback}
            if item not in caveats:
                caveats.append(item)
    return caveats


def _settle_row(
    kind: str,
    uncertainty: dict[str, list[str]],
    key: tuple[str, str, str],
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    base: Observations,
    head: Observations,
    target_moves: dict[str, str] | None,
    *,
    only_condition: bool,
) -> tuple[str, dict[str, list[str]], list[dict[str, Any]]]:
    """A row's ``change``, the reasons that withhold it, and its caveats (#1147).

    A row that carries a difference and whose every reason is a whole-program
    doubt (``application_caveats``) states ``kind`` and carries those reasons
    as caveats; any other reason withholds it as ``not_established``.

    A list changed after construction (``agent.tools.remove(t)``) was not read
    where it is changed, so a row that would state its change is withheld, and
    names that one, where a side may have changed the list
    (``Observations.list_changed``, #1249 review). A row the readers leave no
    reason is ``main``'s to state: only a write to its own agent's list, where
    the agent is built, withholds it, and no reason the evidence search raised
    does. One that only #1147 states, because its reasons are caveats now or
    the search answered them, is withheld by any change its program may make.
    A call of the agent's builder that no reader reads (#1148) is a caveat on
    either, and leaves each the row it is.
    """

    lists = _lists_of(after or before or {})
    uncertainty = {
        side: kept
        for side, reasons in uncertainty.items()
        if (kept := [reason for reason in reasons if lists & (base if side == "base" else head).raised.get(reason, lists)])
    }
    doubted = base.doubted_as_read(
        key, uncertainty.get("base", []), target_moves, absent=before is None or only_condition
    ) or head.doubted_as_read(key, uncertainty.get("head", []), absent=after is None or only_condition)
    sides = {"base": base, "head": head}
    if not doubted:
        uncertainty = {
            side: calls
            for side, observed in sides.items()
            if (calls := [reason for reason in uncertainty.get(side, []) if reason in observed.outside_calls])
        }
    # Only a row that carries a difference states it: two sides that read
    # the same are no change, however their doubt is classed.
    difference = before is None or after is None or _differs(before, after, target_moves)
    # Each side's reasons are classed by what that side recorded them as
    # doubting: one text can be a definition doubt at the base (a caller's
    # namespace write, #1217) and only a constructor doubt at the head.
    stated = [(reasons, sides[side].reason_doubts(key)) for side, reasons in uncertainty.items() if reasons]
    caveated = bool(difference and stated and all(only_caveats(reasons, doubts) for reasons, doubts in stated))
    if uncertainty and not caveated:
        return "not_established", uncertainty, []
    bound = {"base": before or after, "head": after or before}
    changed = {side: observed.list_changed(key, bound[side], broadly=doubted) for side, observed in sides.items()}
    if any(changed.values()):
        return "not_established", _with_reasons(uncertainty, changed), []
    # The list and the tool were read on both sides; what is not established
    # is only what the rest of the program might do. The row states its change
    # and carries those reasons (#1147, D1).
    return kind, {}, _caveats(uncertainty, key, before, after, base, head)


_LIST_NAMES = {"tools": "tools", "handoffs": "handoffs", "mcp_servers": "MCP servers", "sub_agents": "sub-agents"}


def _change_reason(path: str, change: ListChange, *, tied: bool) -> str:
    """What withholds a row whose agent's list ``change`` changes, or may."""

    names = [name for attribute, name in _LIST_NAMES.items() if attribute in change.capabilities]
    lists = f"{', '.join(names[:-1])} or {names[-1]}" if len(names) > 1 else names[0]
    if tied:
        return f"Its {lists} are changed after construction at {path}:{change.line}, which the comparison does not follow."
    if change.kind == HANDED_ON:
        return f"An object's {lists} are handed on at {path}:{change.line}, where they may be changed; it may be this agent."
    if change.kind == COPIED:
        return f"A copy of an object is given its own {lists} at {path}:{change.line}; it may be of this agent."
    return f"An object's {lists} are changed at {path}:{change.line}; it may be this agent."


def _lists_of(binding: dict[str, Any]) -> frozenset[str]:
    """The agent's attributes a binding may be in: the list its change would change."""

    if "target_source" in binding:
        return frozenset({"handoffs", "sub_agents"})
    # An MCP server is in the SDK's own list, or in an ADK agent's tools.
    return frozenset({"tools", "mcp_servers"} if "object" in binding else {"tools"})


def _with_reasons(uncertainty: dict[str, list[str]], more: dict[str, list[str]]) -> dict[str, list[str]]:
    """``uncertainty`` with each side's ``more`` reasons after its own, each once."""

    held = {side: list(reasons) for side, reasons in uncertainty.items()}
    for side in ("base", "head"):
        for reason in more.get(side, []):
            if reason not in held.setdefault(side, []):
                held[side].append(reason)
    return held


def compare(
    base: Observations, head: Observations, *, target_moves: dict[str, str] | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The rows, and per agent the bindings that read the same but are not established.

    A binding that reads the same on both sides (``_reads_the_same``) is never
    a row. When a reason makes it uncertain, which is every binding of an agent
    whose construction or callers were not read in full, it is named in the
    second list, one entry per agent with every such tool and the union of
    their reasons, so the doubt is stated once and not as a change per tool.

    A row whose every reason is a whole-program doubt (``application_caveats``:
    constructor identity, caller census, import-search identity) was read on
    both sides: it states its change and carries those reasons as
    ``caveats``, each with its side and place (#1147). Any other reason
    withholds it as ``not_established``.
    """

    rows = []
    same: dict[tuple[str, str], dict[str, Any]] = {}
    moves = target_moves or {}
    old_agents = {(moves.get(path, path), name) for path, name in base.agents}
    new_agents = set(head.agents)
    lost, gained = old_agents - new_agents, new_agents - old_agents
    old_fallbacks = {(moves.get(path, path), name): name.removesuffix(f"@{path}") for path, name in base.identity_fallbacks}
    new_fallbacks = {key: key[1].removesuffix(f"@{key[0]}") for key in head.identity_fallbacks}
    ambiguous_sources = (
        {path for path, _ in lost} & {path for path, _ in gained}
        & {path for path, name in (lost | gained) & (old_fallbacks.keys() | new_fallbacks.keys())}
    )
    # The same qualified source site at two unpaired paths may be a file move
    # with edits. This establishes ambiguity, never agent correspondence.
    old_qualifiers = {old_fallbacks[key] for key in lost & old_fallbacks.keys()}
    new_qualifiers = {new_fallbacks[key] for key in gained & new_fallbacks.keys()}
    moved_qualifiers = old_qualifiers & new_qualifiers
    ambiguous_old = {key for key in lost if key[0] in ambiguous_sources or old_fallbacks.get(key) in moved_qualifiers}
    ambiguous_new = {key for key in gained if key[0] in ambiguous_sources or new_fallbacks.get(key) in moved_qualifiers}
    identity_reason = "Agent source identity changed; correspondence between the constructions is not established."
    reverse_moves = {after: before for before, after in moves.items()}
    for path in sorted({key[0] for key in ambiguous_old}):
        base.gap(identity_reason, source=reverse_moves.get(path, path), affects="identity_correspondence")
    for path in sorted({key[0] for key in ambiguous_new}):
        head.gap(identity_reason, source=path, affects="identity_correspondence")
    for key in sorted(base.bindings.keys() | head.bindings.keys()):
        before, after = base.bindings.get(key), head.bindings.get(key)
        uncertainty = {}
        doubts: list[str] | None = None
        kind = "added" if before is None else "removed" if after is None else "changed"
        if (before is None and key[:2] in ambiguous_new) or (after is None and key[:2] in ambiguous_old):
            uncertainty["base" if before is None else "head"] = [identity_reason]
        # A renamed target does not prove a new or removed handoff from an
        # otherwise unchanged source agent either.
        for value, unmatched, missing_side in ((after, ambiguous_new, "base"), (before, ambiguous_old, "head")):
            if value is not None and "target_source" in value:
                target = (moves.get(value["target_source"], value["target_source"]), value["tool"])
                if target in unmatched:
                    uncertainty.setdefault(missing_side, []).append(identity_reason)
        only_condition = False
        only_settings = False
        if before is None:
            reasons = base.absence_gaps(key, target_moves)
            if reasons:
                uncertainty.setdefault("base", []).extend(reasons)
            present = head.tool_gaps(key)
            if present:
                uncertainty["head"] = present
        elif after is None:
            reasons = head.absence_gaps(key)
            if reasons:
                uncertainty.setdefault("head", []).extend(reasons)
            present = base.tool_gaps(key, target_moves)
            if present:
                uncertainty["base"] = present
        else:
            before_meaning, after_meaning = _compared_meanings(before, after, target_moves)
            differs = _differs(before, after, target_moves)
            for side, value in (("base", before), ("head", after)):
                if "definition" in value and value["definition"]["implementation_sha256"] is None:
                    uncertainty[side] = ["The bound callable's implementation could not be read."]
            # Only the condition it is bound under changed (#909): a change,
            # stated as one, whose direction is not established.
            only_condition = differs and (
                {**before_meaning, "bound_when": None} == {**after_meaning, "bound_when": None}
            )
            only_settings = differs and (
                {**before_meaning, "agent_settings": None} == {**after_meaning, "agent_settings": None}
            )
            if only_condition:
                # A part of the list that was not read may hold the tool some
                # other way, so the condition is not established either.
                for side, observed, side_moves in (("base", base, target_moves), ("head", head, None)):
                    reasons = observed.absence_gaps(key, side_moves)
                    if reasons:
                        uncertainty.setdefault(side, []).extend(reasons)
            if differs:
                # A factory value this read cannot name moved with the code
                # around it: a candidate change, not an established one.
                for side, value in (("base", before), ("head", after)):
                    reason = value.get("definition", {}).get("unestablished")
                    if reason:
                        uncertainty.setdefault(side, []).append(reason)
            kinds: list[frozenset[str]] = []
            for side, observed, side_moves in (("base", base, target_moves), ("head", head, None)):
                doubted = observed.tool_gap_doubts(key, side_moves)
                if doubted:
                    uncertainty.setdefault(side, []).extend(sorted(doubted))
                    kinds.extend(doubted.values())
            if not differs and uncertainty:
                # What the binding is was read only in part (an object's
                # endpoint, a factory value): equal readings of it are no
                # evidence it is unchanged (#1146 review).
                for side, value in (("base", before), ("head", after)):
                    reason = value.get("definition", {}).get("unestablished")
                    if reason:
                        uncertainty.setdefault(side, []).append(reason)
                        kinds.append(frozenset({DOUBT_DEFINITION_IDENTITY}))
            if not uncertainty and _reads_the_same(before, after, target_moves):
                continue
            if _reads_the_same(before, after, target_moves, kinds):
                # It reads the same on both sides, and its only doubt is
                # whether the agent holds it: no candidate change, so no row
                # (#1146). The doubt is kept once, for the agent.
                entry = same.setdefault(
                    key[:2],
                    {"agent": key[1], "agent_source": key[0], "tools": [], "doubts": set(), "uncertainty": {}},
                )
                entry["tools"].append(key[2])
                entry["doubts"] |= set().union(*kinds)
                for side, reasons in uncertainty.items():
                    known = entry["uncertainty"].setdefault(side, [])
                    known.extend(reason for reason in reasons if reason not in known)
                continue
            if not differs:
                # Equal meanings that are no reading: say why it stays a
                # candidate (#1146).
                kept = _kept_doubts(kinds)
                if kept:
                    doubts = sorted(kept)
        candidate_change = kind
        kind, uncertainty, caveats = _settle_row(
            kind, uncertainty, key, before, after, base, head, target_moves, only_condition=only_condition
        )
        rows.append(
            {
                "agent": key[1],
                "agent_source": key[0],
                "tool": key[2],
                "change": kind,
                "candidate_change": candidate_change if uncertainty else None,
                "uncertainty": uncertainty,
                # Only on a binding whose two sides read the same: what keeps
                # that reading from showing it unchanged (#1146).
                **({"doubts": doubts} if doubts else {}),
                "caveats": caveats,
                "before": before,
                "after": after,
                "why": (
                    f"Only the condition changed: bound {_bound(before)} at the base and "
                    f"{_bound(after)} at the head. Conditions are read as source text, never "
                    "evaluated, so whether the agent holds it more or less often is not established."
                )
                if only_condition and not uncertainty
                else {
                    "added": f"The source now binds this {_noun(before, after)} to this agent"
                    + (f", {_bound(after)}." if after and after.get("bound_when") else "."),
                    "removed": f"The selected source path no longer binds this {_noun(before, after)} to this agent"
                    + (f" (it was bound {_bound(before)})" if before and before.get("bound_when") else "")
                    + "; check scope limits for relocation.",
                    "not_established": "This candidate change cannot be established from the affected inputs; it is not a no-change result.",
                    "changed": "The declared agent settings changed; its tools remain bound and runtime behavior is not verified."
                    if only_settings
                    else "What the bound tool object is changed (its `object`); authority direction is not established."
                    if (before or {}).get("object") and (after or {}).get("object")
                    else "The bound callable's interface or implementation changed; authority direction is not established.",
                }[kind],
                "review_question": (
                    f"Resolve the named uncertainty before treating {key[1]}.{key[2]} as {candidate_change}."
                    if uncertainty
                    else _review_question(key, kind, before, after, base, head, only_condition=only_condition)
                ),
            }
        )
    read_same = [
        {
            **entry,
            "doubts": sorted(entry["doubts"]),
            "uncertainty": {
                side: entry["uncertainty"][side] for side in ("base", "head") if side in entry["uncertainty"]
            },
        }
        for entry in same.values()
    ]
    return rows, read_same


def _align_exact_moves(
    workspace: Path, base: str, head: str, old: Observations, new: Observations
) -> list[dict[str, str]]:
    from agents_shipgate.cli.verify.git import _run_git

    diff = _run_git(
        workspace,
        [
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--name-status",
            "-z",
            "-M100%",
            base,
            head,
            "--",
        ],
    )
    if diff.returncode:
        raise ConfigError("Could not establish source relocation evidence.")
    parts = iter(diff.stdout.split("\0"))
    moves = {}
    for status in parts:
        if not status:
            continue
        source = next(parts)
        if status.startswith(("R", "C")):
            target = next(parts)
            if status == "R100":
                try:
                    left = PurePosixPath(source).relative_to(old.scope).as_posix()
                    right = PurePosixPath(target).relative_to(new.scope).as_posix()
                except ValueError:
                    continue
                moves[left] = right
    # Exact Git blob identity supplies file correspondence only, not deployed
    # agent identity. Preserve original locations in each before/after record.
    aligned = {}
    collisions = set()
    for (path, agent, tool), value in old.bindings.items():
        if "target_source" in value:
            target = value["target_source"]
            tool = f"handoff:{moves.get(target, target)}:{value['tool']}"
        key = (moves.get(path, path), agent, tool)
        if key in aligned:
            collisions.add(key)
        aligned[key] = value
    for key in collisions:
        aligned.pop(key, None)
        new.bindings.pop(key, None)
        old.gap(f"Ambiguous relocated binding: {key}", source=key[0], agent=key[1], tool=key[2])
    old.bindings = aligned
    old_names = {
        name
        for path, name in old.agents
        if moves.get(path, path)
        not in {new_path for new_path, new_name in new.agents if new_name == name}
    }
    new_names = {
        name
        for path, name in new.agents
        if path
        not in {
            moves.get(old_path, old_path) for old_path, old_name in old.agents if old_name == name
        }
    }
    for name in sorted(old_names & new_names):
        message = f"Agent {name!r} occurs at different unpaired source paths; select --base-scope/--scope or review relocation."
        old.gap(message, agent=name)
        new.gap(message, agent=name)
    return [
        {"base_source": a, "head_source": b, "basis": "git_rename_identical_blob"}
        for a, b in sorted(moves.items())
    ]


def _still_named_at(
    root: Path, path: str, name: str, *, source_label_path: str | None = None,
    construction_labels: set[str] | None = None,
) -> int | None:
    """First line at which ``path`` still binds ``name`` or passes ``name=name``.

    Those are the two agent identities the readers key on: the SDK's bound
    variable and ADK's ``name=`` literal. An import binds as an assignment
    does, so ``from factory import agent`` keeps the name here.
    """
    file = root / path
    if not path or not file.is_file() or not file.resolve().is_relative_to(root.resolve()):
        return None
    try:
        tree = parse_python(file.read_bytes())
    except (SyntaxError, ValueError, RecursionError, OSError):
        return None  # observe() already recorded this file as a gap.
    lines = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id == name
    ] + [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
        if (alias.asname or alias.name.split(".", 1)[0]) == name
    ] + [
        node.value.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.keyword)
        and node.arg == "name"
        and isinstance(node.value, ast.Constant)
        and node.value.value == name
    ]
    if source_label_path is not None:
        scopes = ScopeIndex(tree)
        lines.extend(
            node.lineno for node in ast.walk(tree)
            if (isinstance(node, ast.alias) or (
                isinstance(node, ast.Name | ast.Attribute) and isinstance(node.ctx, ast.Store)
            ))
            and source_binding_labels(node, scopes, source_label_path) & (construction_labels or {name})
        )
        lines.extend(
            node.lineno for node in ast.walk(tree)
            if (isinstance(node, ast.Call | ast.alias) or (
                isinstance(node, ast.expr)
                and isinstance(scopes.parents.get(node), ast.Assign | ast.AnnAssign)
                and scopes.parents[node].value is node
            ))
            and source_construction_label(node, scopes, source_label_path) in (construction_labels or {name})
        )
    return min(lines, default=None)


def _unobserved_agent_gaps(
    old: Observations, new: Observations, base_root: Path, head_root: Path, moves: dict[str, str]
) -> None:
    """An agent observed on one side is absent from the other only if it is gone.

    Readers see only the constructions they support. An ``Agent`` subclass
    passing ``tools`` through ``super().__init__``, a factory, ``Agent[Ctx]``
    or ``.clone()`` keeps the agent while hiding its wiring. When the other
    side's file still names the agent, its bindings there are unobserved,
    never removed or newly added. Called after ``_align_exact_moves``, so
    ``old.bindings`` are keyed by head paths.
    """
    unmoves = {head: base for base, head in moves.items()}
    old_agents = {
        (moves.get(path, path), name) for path, name in old.agents.keys() - old.handoff_only
    }
    old_fallbacks = {(moves.get(path, path), name): path for path, name in old.identity_fallbacks}
    new_fallbacks = {key: key[0] for key in new.identity_fallbacks}
    old_labels = {(moves.get(path, path), name): (path, labels) for (path, name), labels in old.construction_labels.items()}
    new_labels = {key: (key[0], labels) for key, labels in new.construction_labels.items()}
    for side, root, agents, bindings, to_side, source_labels, labels in (
        (new, head_root, new.agents.keys() - new.handoff_only, old.bindings, lambda path: path, old_fallbacks, old_labels),
        (old, base_root, old_agents, new.bindings, lambda path: unmoves.get(path, path), new_fallbacks, new_labels),
    ):
        for path, name in sorted({key[:2] for key in bindings} - agents):
            label_path, construction_labels = labels.get((path, name), (source_labels.get((path, name)), None))
            line = _still_named_at(root, to_side(path), name, source_label_path=label_path,
                                  construction_labels=construction_labels)
            if line is not None:
                side.gap(
                    f"{to_side(path)}:{line} still names agent {name!r}, but no supported "
                    "agent construction was observed for it (for example an Agent "
                    "subclass, factory or clone); its bindings on this side are not "
                    "established.",
                    source=to_side(path),
                    agent=name,
                )


#: What an agent's incomplete construction makes the binding graph say about
#: every binding of that agent. Each restates a cause recorded beside it on
#: the same agent; with no cause left it says nothing (#1147, part 2).
_DERIVED_INCOMPLETENESS = frozenset(
    {
        "A possibly reachable tool has an incomplete binding path; provide a complete static graph or reviewed declaration.",
        "A handoff from a reachable agent is incomplete; its downstream capability surface cannot be proven.",
        "This handoff binding was read from an incomplete construction.",
    }
)
_ASSUMPTION = (
    "Framework names are assumed not to be rebound, and agents' tools, handoffs and sub-agents "
    "not to be changed, by code outside the repository or by names built at run time "
    "(reflection, exec, computed imports). Every Python file of the repository but test code was "
    "searched for both on each side, and a whole-program doubt is raised only where that search found one."
)
#: What is not seen of a builder's callers (#1148), stated once per answer
#: whenever the caller search ran, at any scope, the repository's root
#: included: by the reader, in the files it reads, and by the search, in the
#: rest.
_INSIDE_ASSUMPTION = (
    "In the .py files read inside the read scope, a builder whose parameters supply an agent's lists "
    "is assumed to have no caller but those the reader follows. It does not follow a name in a string "
    "(import_string('svc.builders:build'), symbol_by_name, pydoc.locate, pkgutil.resolve_name, "
    "sys.modules), exec, eval or another package prefix (from mypkg.svc.builders import build), nor "
    "a builder that code outside the repository puts in builtins, read by any route."
)
_OUTSIDE_ASSUMPTION = (
    "Elsewhere, such a builder is assumed to have no caller but those named. All other Python (.pyw "
    "files, scripts without an extension whose first line runs Python, and the scope's hidden, "
    "vendored, test and virtual-environment directories included; a jupytext notebook in a format "
    "other than percent is read as plain Python), notebooks (read as Run All runs them, to the first "
    "error) and TOML, CFG, INI and YAML files were "
    "searched on both sides, test code aside. Not seen: a call from outside the repository, a "
    "submodule, a link whose name no import may use or another kind of file (JSON, a shell script, a "
    "Dockerfile); by a config file that names a module and no builder (docker-compose's own build "
    "key names none); by a name only test code binds to a builder; by a builder that code outside "
    "the repository puts in builtins, read by any route; by a builder's name computed at run time "
    "and read from, or run in, a notebook's kernel other than through globals(), vars(), locals(), "
    "a bare get_ipython(), __main__ or a frame; by a name built at run time "
    "from pieces that spell neither the "
    "builder's module nor, after a separator, its end "
    "('.'.join(['svc', 'builders'])); or through a package of the repository imported under another "
    "prefix, then re-exported, star-imported or handed to other code."
)


def _assumptions(*, answered: bool, searched: bool) -> dict[str, list[str]]:
    """The top-level ``assumptions`` of an answer: each search's, when it ran; nothing when neither did."""

    stated = ([_ASSUMPTION] if answered else []) + ([_INSIDE_ASSUMPTION, _OUTSIDE_ASSUMPTION] if searched else [])
    return {"assumptions": stated} if stated else {}


def _consumer_at(root: Path, path: str, line: int, local_roots: set[str]) -> bool:
    """Whether a reader's opaque use at ``path:line`` is no escape of the framework (``consumer_line``)."""

    file = root / path
    try:
        if not file.is_file() or not file.resolve().is_relative_to(root.resolve()):
            return False
        return consumer_line(parse_python(file.read_bytes(), filename=file), line, local_roots)
    except (SyntaxError, ValueError, RecursionError, OSError):
        return False


def _escape_at(root: Path, path: str, line: int, name: str) -> bool:
    """Whether the module importing a constructed value hands it only to the framework (``escape_line``)."""

    file = root / path
    try:
        if not file.is_file() or not file.resolve().is_relative_to(root.resolve()):
            return False
        return escape_line(parse_python(file.read_bytes(), filename=file), line, name)
    except (SyntaxError, ValueError, RecursionError, OSError):
        return False


def _repository_entries(workspace: Path, commit: str) -> list[tuple[bytes, bytes, str, int]] | None:
    """``(mode, path, object, size)`` of every entry in the commit (a gitlink's size 0), or None if unlisted."""

    output = _run_git_bounded_output(
        workspace,
        ["--literal-pathspecs", "ls-tree", "-r", "-z", "-l", "--full-tree", commit],
        max_output_bytes=64 * 1024 * 1024,
    )
    if output is None:
        return None
    entries = []
    for raw in output.split(b"\0"):
        meta, _, name = raw.partition(b"\t")
        fields = meta.split()
        if len(fields) == 4:
            size = int(fields[3]) if fields[3].isdigit() else 0
            entries.append((fields[0], name, fields[2].decode("ascii"), size))
    return entries


def _regular_blobs(entries: list[tuple[bytes, bytes, str, int]]) -> list[tuple[bytes, str, int]]:
    """``(path, object, size)`` of every regular file."""

    return [(name, oid, size) for mode, name, oid, size in entries if mode in {b"100644", b"100755"}]


def _links(entries: list[tuple[bytes, bytes, str, int]]) -> list[tuple[str, str, int]]:
    """``(path, object, size)`` of every tracked link, test code aside (#1148, #1250 review)."""

    found = [(name.decode("utf-8", errors="replace"), oid, size) for mode, name, oid, size in entries if mode == b"120000"]
    return [item for item in found if not _is_test_path(item[0])]


def _virtualenvs(entries: list[tuple[bytes, bytes, str, int]]) -> frozenset[str]:
    """Every directory that holds an entry named ``pyvenv.cfg``, whatever its kind: a file, a link or a directory.

    The caller census skips each as a virtual environment, from the same
    listing, so the caller search reads it (#1148).
    """

    found: set[str] = set()
    for _mode, name, _oid, _size in entries:
        parts = name.decode("utf-8", errors="replace").split("/")
        found.update("/".join(parts[:depth]) for depth, part in enumerate(parts) if part == "pyvenv.cfg")
    return frozenset(found)


def _repository_python(workspace: Path, commit: str) -> list[tuple[str, str, int]] | None:
    """``(path, object, size)`` of every regular ``.py`` and ``.pyw`` file in the commit, and of
    every regular file without an extension (a script the search reads when its
    first line runs Python), or None if unlisted."""

    entries = _repository_entries(workspace, commit)
    return None if entries is None else _python_blobs(_regular_blobs(entries))


def _python_blobs(files: list[tuple[bytes, str, int]]) -> list[tuple[str, str, int]]:
    return [
        (name.decode("utf-8", errors="replace"), oid, size)
        for name, oid, size in files
        if name.endswith((b".py", b".pyw")) or b"." not in name.rsplit(b"/", 1)[-1]
    ]


def _text_blobs(files: list[tuple[bytes, str, int]]) -> list[tuple[str, str, int]]:
    """The config and notebook files a call of a builder can be named in (#1148), test code aside."""

    found = [(name.decode("utf-8", errors="replace"), oid, size) for name, oid, size in files]
    return [item for item in found if item[0].lower().endswith(TEXT_SUFFIXES) and not _is_test_path(item[0])]


def _evidence(workspace: Path, commit: str, cache: dict[str, EvidenceIndex]) -> EvidenceIndex:
    """One search of the commit's whole repository, shared by every scope that asks."""

    if commit not in cache:
        entries = _repository_entries(workspace, commit)
        if entries is None:
            cache[commit] = EvidenceIndex(incomplete="the repository's file listing could not be read")
        else:
            files = _regular_blobs(entries)
            cache[commit] = build_index(
                _python_blobs(files),
                lambda pending: _batch_blobs(workspace, pending),
                is_test=_is_test_path,
                read_heads=lambda pending: _batch_heads(workspace, pending),
            )
            cache[commit].virtualenvs = _virtualenvs(entries)
            # Read only when a caller search asks for them (#1148).
            cache[commit].text_files = _text_blobs(files)
            cache[commit].read_texts = lambda pending: _batch_blobs(workspace, pending)
            # A link is another way to import a module the search reads under
            # one name only: the uses search and the caller search ask where each
            # leads (#1250 review, #1148).
            cache[commit].links = _links(entries)
            cache[commit].read_links = lambda pending: _batch_blobs(workspace, pending)
    return cache[commit]


def _agent_names(root: Path, source: str, location: str | None, name: str) -> tuple[set[str], _Settled, int | None]:
    """The names an agent is known by in its module, those of them surely bound to it, and the line that builds it.

    The first: its identity, what its construction is assigned to, and every
    module-scope alias of those; a write through one is about this agent. The
    second: those of them every module-scope binding of which is the
    construction or an alias of another such name; only a write through one
    of these is set aside as this agent's, not another's (#1250 review).
    The line is the reader's; a reader that gives none (Google ADK's) names
    the agent by the one construction in its file that is given that name.
    """

    names = {name}
    file = root / source
    try:
        tree = parse_python(file.read_bytes(), filename=file)
    except (SyntaxError, ValueError, RecursionError, OSError):
        return names, _Settled(), None
    _, _, spelled = (location or "").rpartition(":")
    built = [int(spelled)] if spelled.isdecimal() else _built_as(tree, name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            if any(node.value.lineno <= line <= (node.value.end_lineno or node.value.lineno) for line in built):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names.update(target.id for target in targets if isinstance(target, ast.Name))
    # A module-scope alias names it too (`default_agent = support_agent`,
    # annotated, inside a module-level `if`, a tuple, or a function's
    # `global` name; #1250 review).
    aliases = _module_aliases(tree)
    grown = True
    while grown:  # Ends: a round that continues adds one of the file's assigned names.
        grown = False
        for value, target in aliases:
            if value in names and target not in names:
                names.add(target)
                grown = True
    if len(built) != 1:
        return names, _Settled(), None
    return names, _settled_names(tree, names, built[0]), built[0]


def _built_as(tree: ast.Module, name: str) -> list[int]:
    """The line of every call that may build the agent called ``name``: an agent class's call given it as its
    ``name=``, or, where none is, one assigned to a variable of that name (the reader's identity when the
    ``name=`` is not literal).

    Only a call of the framework's agent constructor, or of a class this module
    derives from one, counts (``constructs_agent``): a tool, any other call
    given the same ``name=``, or a class only named like an agent
    (``FakeAgent``) is not one (#1250 review). An agent built by a class the
    module imports from elsewhere is not placed, and keeps its caveat.
    """

    constructs = constructs_agent(tree)

    def agent_call(node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and constructs(node.func)

    named = [
        node.lineno for node in ast.walk(tree)
        if agent_call(node)
        and any(item.arg == "name" and isinstance(item.value, ast.Constant) and item.value.value == name for item in node.keywords)
    ]
    if named:
        return named
    return [
        node.value.lineno for node in ast.walk(tree)
        if isinstance(node, ast.Assign | ast.AnnAssign) and agent_call(node.value)
        and any(isinstance(target, ast.Name) and target.id == name for target in (node.targets if isinstance(node, ast.Assign) else [node.target]))
    ]


def _module_aliases(tree: ast.Module) -> list[tuple[str, str]]:
    """``(value, target)`` for every ``target = value`` of two plain names that binds a module-scope name."""

    pairs: list[tuple[str, str]] = []
    for node, declared in _module_scope_nodes(tree, ast.Assign | ast.AnnAssign):
        if node.value is None:
            continue
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            for bound, value in _paired_names(target, node.value):
                if declared is None or bound in declared:
                    pairs.append((value, bound))
    return pairs


def _module_scope_nodes(tree: ast.Module, kinds: Any) -> Iterable[tuple[Any, set[str] | None]]:
    """Each node of ``kinds`` that can bind a module-scope name, with the ``global`` names of its function.

    The second item is None at module scope (in a module-level ``if``, ``try``,
    ``with`` or ``for`` too); in a function, only the names it declares
    ``global`` are module names. A class body or a lambda binds none.
    """

    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    globals_of: dict[int, set[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, kinds):
            continue
        scope = parents.get(id(node))
        # Ends: each step climbs to the node's one parent.
        while scope is not None and not isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            scope = parents.get(id(scope))
        if isinstance(scope, ast.ClassDef | ast.Lambda):
            continue
        if scope is not None and id(scope) not in globals_of:
            globals_of[id(scope)] = {name for inner in ast.walk(scope) if isinstance(inner, ast.Global) for name in inner.names}
        yield node, None if scope is None else globals_of[id(scope)]


#: Every statement, parameter or pattern that can bind a name.
_BINDING_NODES = (
    ast.Assign | ast.AnnAssign | ast.AugAssign | ast.NamedExpr | ast.For | ast.AsyncFor | ast.With | ast.AsyncWith
    | ast.ExceptHandler | ast.Import | ast.ImportFrom | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
    | ast.Delete | ast.MatchAs | ast.MatchStar | ast.MatchMapping | ast.TypeAlias | ast.arg | ast.comprehension
)


@dataclass(frozen=True)
class _Settled:
    """An agent's settled names in each scope of its module (#1250 review).

    A name is settled in a scope when every binding of it there is the
    agent's construction or an alias of another name settled there.
    ``module`` is the module scope, which an import from the module reads;
    ``functions`` is ``(first line, last line, names it binds, those settled
    there)`` for each function, where a write inside it reads its own names.
    """

    module: frozenset[str] = frozenset()
    functions: tuple[tuple[int, int, frozenset[str], frozenset[str]], ...] = ()

    def without(self, bound_elsewhere: set[str | None]) -> _Settled:
        """These names, less those other modules bind in this one (None: any name), at module scope."""

        if None in bound_elsewhere:
            return _Settled(frozenset(), self.functions)
        return _Settled(self.module - {name for name in bound_elsewhere if name is not None}, self.functions)

    def holds(self, name: str, line: int | None = None) -> bool:
        """Whether ``name`` read at ``line`` of the module (None: as an import reads it) is surely the agent."""

        for first, last, bound, settled in reversed(self.functions):
            if line is not None and first <= line <= last and name in bound:
                return name in settled
        return name in self.module


def _settled_names(tree: ast.Module, names: set[str], line: int) -> _Settled:
    """Those of ``names`` surely bound to the construction at ``line``, per scope.

    ``x = b_agent`` then ``x = app.support_agent`` leaves ``x`` unsettled at
    module scope: a write through it may be about either agent. A star
    import, or a call of ``globals``, ``vars`` or ``exec``, can bind any
    name, so none is settled anywhere.
    """

    if any(
        isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names)
        or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"globals", "vars", "exec"}
        for node in ast.walk(tree)
    ):
        return _Settled()
    scopes: dict[int, tuple[Any, dict[str, list[tuple[str | None, int, int]]]]] = {0: (None, {})}
    declared: dict[int, frozenset[str]] = {0: frozenset()}
    for node, scope in _bindings_by_scope(tree):
        key = 0 if scope is None else id(scope)
        bindings = scopes.setdefault(key, (scope, {}))[1]
        if key not in declared:
            declared[key] = _globals_declared(scope)
        for bound, alias, first, last in _names_bound(node):
            into = scopes[0][1] if bound in declared[key] else bindings
            into.setdefault(bound, []).append((alias, first, last))
    functions = sorted(
        ((scope.lineno, scope.col_offset), scope.end_lineno or scope.lineno, frozenset(bindings), _settle(bindings, names, line))
        for scope, bindings in scopes.values()
        if scope is not None
    )
    return _Settled(
        module=_settle(scopes[0][1], names, line),
        functions=tuple((start[0], last, bound, settled) for start, last, bound, settled in functions),
    )


def _bindings_by_scope(tree: ast.Module) -> Iterable[tuple[ast.AST, ast.AST | None]]:
    """Each node that can bind a name, with the function or lambda it binds in (None: the module).

    A class body binds no name a write elsewhere reads, so its bindings are left out.
    """

    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if not isinstance(node, _BINDING_NODES):
            continue
        scope = parents.get(id(node))
        # Ends: each step climbs to the node's one parent.
        while scope is not None and not isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            scope = parents.get(id(scope))
        if not isinstance(scope, ast.ClassDef):
            yield node, scope


def _globals_declared(scope: ast.AST) -> frozenset[str]:
    """The names a function declares ``global``."""

    return frozenset(name for inner in ast.walk(scope) if isinstance(inner, ast.Global) for name in inner.names)


def _settle(bindings: dict[str, list[tuple[str | None, int, int]]], names: set[str], line: int) -> frozenset[str]:
    """Those of ``names`` every binding of which in ``bindings`` is the construction at ``line`` or an alias of another."""

    settled = {name for name in names if name in bindings}
    while unsettled := {  # Ends: a round that continues removes a name.
        name for name in settled
        if not all(alias in settled if alias else first <= line <= last for alias, first, last in bindings[name])
    }:
        settled -= unsettled
    return frozenset(settled)


def _names_bound(node: ast.AST) -> list[tuple[str, str | None, int, int]]:
    """``(name, the name it aliases, first and last line of its value)`` for each name ``node`` binds.

    The alias is None and the lines -1 for a binding that is neither ``a = b``
    nor an assigned value (an import, a ``def``, a loop target, ``+=``, …).
    """

    if isinstance(node, ast.Assign | ast.AnnAssign | ast.NamedExpr):
        return _assigned_names(node)
    if isinstance(node, ast.Import | ast.ImportFrom):
        bound = [(alias.asname or alias.name).split(".")[0] for alias in node.names]
    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
        bound = [node.name] if node.name else []
    elif isinstance(node, ast.MatchMapping):
        bound = [node.rest] if node.rest else []
    elif isinstance(node, ast.arg):
        bound = [node.arg]
    else:
        targets = {
            ast.AugAssign: lambda: [node.target],
            ast.For: lambda: [node.target],
            ast.AsyncFor: lambda: [node.target],
            ast.With: lambda: [item.optional_vars for item in node.items if item.optional_vars],
            ast.AsyncWith: lambda: [item.optional_vars for item in node.items if item.optional_vars],
            ast.Delete: lambda: node.targets,
            ast.TypeAlias: lambda: [node.name],
            ast.comprehension: lambda: [node.target],
        }[type(node)]()
        bound = [name for target in targets for name in _target_names(target)]
    return [(name, None, -1, -1) for name in bound]


def _assigned_names(node: ast.Assign | ast.AnnAssign | ast.NamedExpr) -> list[tuple[str, str | None, int, int]]:
    """``_names_bound`` for an assignment: an alias names its value, a plain target its value's lines."""

    if node.value is None:
        return []
    found: list[tuple[str, str | None, int, int]] = []
    for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
        aliases = dict(_paired_names(target, node.value))
        for bound in _target_names(target):
            if bound in aliases:
                found.append((bound, aliases[bound], -1, -1))
            elif isinstance(target, ast.Name):
                found.append((bound, None, node.value.lineno, node.value.end_lineno or node.value.lineno))
            else:
                found.append((bound, None, -1, -1))
    return found


def _target_names(target: ast.expr) -> list[str]:
    """The plain names an assignment target binds (``a``, ``a, *b``, ``[a, (b, c)]``)."""

    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Tuple | ast.List):
        return [name for item in target.elts for name in _target_names(item)]
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    return []


def _paired_names(target: ast.expr, value: ast.expr) -> list[tuple[str, str]]:
    """``(target name, value name)`` for ``a = b`` and, element by element, ``a, c = b, d``."""

    if isinstance(target, ast.Name) and isinstance(value, ast.Name):
        return [(target.id, value.id)]
    if isinstance(target, ast.Tuple | ast.List) and isinstance(value, ast.Tuple | ast.List) and len(target.elts) == len(value.elts):
        return [pair for inner, item in zip(target.elts, value.elts, strict=True) for pair in _paired_names(inner, item)]
    return []


def _in_module(item: Interference, module: str, *, definite: bool = False) -> bool:
    """Whether a write or escape the search tied to a name is about ``module``'s name of it.

    Whole dotted components only: ``svc.myapp`` is not ``app`` (#1250 review).
    A relative import names its file, by its path (``/svc/app``). A module the
    search could not name matches only when ``definite`` is false, the
    fail-closed reading for this agent's own name.
    """

    if item.module is None:
        return item.path == module
    if not item.module:
        return not definite
    stem = f"/{module}".removesuffix(".py").removesuffix("/__init__")
    if item.module.startswith("/"):
        return (stem or "/") == item.module
    dotted = stem[1:].replace("/", ".")
    return (
        dotted == item.module or dotted.endswith("." + item.module) or item.module.endswith("." + dotted)
    )


def _reaches(
    item: Interference,
    names: set[str],
    module: str,
    others: list[tuple[str, set[str] | _Settled]] | None = None,
) -> bool | None:
    """Whether a write or escape is about this agent.

    True when it names this agent in its module; False only when it names
    another agent the comparison read (``others``, ``(module, settled
    names)``) through a name surely bound to it where the write reads it;
    None when the search cannot say, which is a caveat for a write (#1250
    review).
    """

    if item.target is None:
        return None
    if item.target in names and _in_module(item, module):
        return True
    if any(_surely(other, item) and _in_module(item, path, definite=True) for path, other in others or []):
        return False
    return None


def _surely(other: set[str] | _Settled, item: Interference) -> bool:
    """Whether the name a write is tied to is surely the other agent where the write reads it.

    A write in the agent's own module reads the name in its own function, or
    at module scope; a write through an import reads it at module scope, and
    only when that import is the name's one binding where the write is.
    """

    if item.module is not None and not item.sole_import:
        return False
    if isinstance(other, _Settled):
        return other.holds(item.target or "", item.line if item.module is None else None)
    return item.target in other


def _places(items: list[Interference], scope: str, *, rooted: bool = False) -> str:
    """Up to ``MAX_PLACES`` evidence places, spelled from the scope when inside it.

    ``rooted``: every place is spelled from the repository's root
    (``the repository's svc/demo.ipynb:1``), for places in files the
    comparison does not read, inside the scope or not (#1148).
    """

    def spelled(item: Interference) -> str:
        path = PurePosixPath(item.path)
        if rooted:
            return f"the repository's {item.place} {item.text}"
        if scope not in {"", "."} and path.is_relative_to(scope):
            return f"{path.relative_to(scope).as_posix()}:{item.line} {item.text}"
        return f"{item.place} {item.text}" if scope in {"", "."} else f"the repository's {item.place} {item.text}"

    shown = "; ".join(spelled(item) for item in items[:MAX_PLACES])
    more = len(items) - MAX_PLACES
    return shown + (f"; and {more} more" if more > 0 else "")


def _answer_stops(
    side: Observations,
    scope: str,
    root: Path,
    index: Callable[[], EvidenceIndex],
) -> tuple[int, set[tuple[str | None, str | None]]]:
    """Raise a whole-program doubt only where the repository shows interference (#1147, part 2).

    A reason that only names where a reader's proof stopped
    (``application_evidence.parse_stop``) is answered by the evidence search:
    with interference of its framework anywhere in the repository it becomes
    a doubt that names that line; without, it is not a doubt at all. When an
    agent has no reason left for its incompleteness, what the binding graph
    derived from it goes too. Returns how many doubts were answered with no
    evidence, and the agents (``(source, agent)``; ``None`` for a doubt about
    a whole file or scope) one of whose doubts was answered or replaced.
    """

    stops = _stops(side)
    if not stops:
        return 0, set()
    evidence = index()
    if evidence.incomplete is not None:
        side.limits.append(
            f"Whole-program doubts are kept as read: the repository's evidence search did not finish "
            f"({evidence.incomplete})."
        )
        return 0, set()
    repository_scope = "" if scope in {"", "."} else scope
    _keep_escaping_stops(stops, root, evidence, repository_scope)
    if not stops:
        return 0, set()
    stop_reasons = {side.coverage_gaps[position]["reason"] for position in stops}
    # Where the framework import is resolved without any sys.path change.
    roots = {"", evidence.import_root(repository_scope)}
    answered = 0
    touched: set[tuple[str | None, str | None]] = set()
    kept: list[dict[str, Any]] = []
    replaced: list[dict[str, Any]] = []
    for position, gap in enumerate(side.coverage_gaps):
        if position not in stops:
            kept.append(gap)
            continue
        stop = stops[position]
        found = _interference(side, gap, stop, evidence, roots, repository_scope)
        touched.add((gap["source"], gap["agent"]))
        if found:
            replaced.append(_shown_interference(side, gap, stop, found, scope))
        else:
            answered += 1
    if not answered and not replaced:
        return 0, set()
    _settle_answered(side, kept, replaced, touched, stop_reasons)
    return answered, touched


def _weigh_evidence(*sides: tuple[Observations, Path, Callable[[], EvidenceIndex]]) -> int:
    """Answer each side's stops, and ask about the agents they stood for; how many were answered with no evidence."""

    answers = [_answer_stops(side, side.scope, root, index) for side, root, index in sides]
    # A doubt answered on either side stood in for the write question on both.
    touched = set().union(*(touched for _, touched in answers))
    for side, root, index in sides:
        _raise_writes(side, side.scope, root, index, touched)
    return sum(answered for answered, _ in answers)


def _stops(side: Observations) -> dict[int, Stop]:
    """The position of every gap that only names where a proof stopped, and its stop.

    A cause a reader also recorded as doubting which definition one of the
    agent's bindings is on this side (#1146: code that can rebind names in
    the agent's module, such as a caller's write into its namespace, #1217)
    is not a stop for that agent anywhere on this side: its agent-level
    statement stands for the bindings that statement covers, and answering it
    would drop what withholds a tool the other side adds or removes.
    """

    def kinds_of(gap: dict[str, Any]) -> frozenset[str]:
        return side.doubts.get((gap["source"], gap["agent"], gap["tool"], gap["reason"]), frozenset())

    rebinding = {
        (source, agent, _as_binding_reason(reason))
        for (source, agent, tool, reason), kinds in side.doubts.items()
        if tool is not None and DOUBT_DEFINITION_IDENTITY in kinds
    }
    stops: dict[int, Stop] = {}
    for position, gap in enumerate(side.coverage_gaps):
        if reason_class(gap["reason"], kinds_of(gap)) != ELSEWHERE:
            continue
        if (gap["source"], gap["agent"], _as_binding_reason(gap["reason"])) in rebinding:
            continue
        stop = parse_stop(gap["reason"])
        if stop is not None:
            stops[position] = stop
    return stops


def _keep_escaping_stops(stops: dict[int, Stop], root: Path, evidence: EvidenceIndex, repository_scope: str) -> None:
    """Drop from ``stops`` each consumer or escape stop whose use the search cannot answer: it stays as read."""

    for position, stop in list(stops.items()):
        if stop.consumer_at is not None and not _consumer_at(root, *stop.consumer_at, evidence.local_roots):
            del stops[position]  # The framework escapes there, or a value goes to unread code: it stays.
        elif stop.escape_at is not None and (
            not _escape_at(root, *stop.escape_at)
            or (f"{repository_scope}/{stop.escape_at[0]}" if repository_scope else stop.escape_at[0])
            in evidence.imported_paths
        ):
            del stops[position]  # The value goes to other code, or its module is imported: it stays.


def _interference(
    side: Observations,
    gap: dict[str, Any],
    stop: Stop,
    evidence: EvidenceIndex,
    roots: set[str],
    repository_scope: str,
) -> list[Interference]:
    """What the repository shows that bears on one stop: rebinding of its framework, or a shadowing module."""

    framework = {item["path"]: item["type"] for item in side.sources}
    if gap["source"] in framework:
        families = {framework[gap["source"]]}
    elif gap["reason"].startswith("Google ADK"):
        families = {ADK}
    elif gap["reason"].startswith("OpenAI Agents SDK"):
        families = {SDK}
    else:
        families = {SDK, ADK}
    found = [
        item
        for kind in sorted(families)
        for item in evidence.rebinding(kind, roots, path_changed="import_search" in stop.kinds)
    ]
    if stop.definition is not None:
        path = stop.definition if not repository_scope else f"{repository_scope}/{stop.definition}"
        for other in evidence.same_module_elsewhere(path, stop.definition):
            found.append(
                Interference("shadow", other, 1, f"is another module an import of {stop.definition} can find")
            )
    return found


def _shown_interference(
    side: Observations, gap: dict[str, Any], stop: Stop, found: list[Interference], scope: str
) -> dict[str, Any]:
    """The stop, now a statement of what was found and where; it doubts what the stop doubted."""

    found = sorted(set(found), key=lambda item: (item.path, item.line, item.text))
    lead = (
        "The definition read is not established as the one bound: import search identity is unread"
        if "definition" in stop.kinds
        else "The constructor identity is not established"
    )
    item = {**gap, "reason": f"{lead}: the repository shows interference: {_places(found, scope)}."}
    side.doubts[(item["source"], item["agent"], item["tool"], item["reason"])] = side.doubts.get(
        (gap["source"], gap["agent"], gap["tool"], gap["reason"]), frozenset()
    )
    return item


def _settle_answered(
    side: Observations,
    kept: list[dict[str, Any]],
    replaced: list[dict[str, Any]],
    touched: set[tuple[str | None, str | None]],
    stop_reasons: set[str],
) -> None:
    """Keep the gaps no stop answered, add the replaced ones, and drop what restated an answered cause."""

    read = side.coverage_gaps
    side.coverage_gaps = kept + [gap for gap in replaced if gap not in kept]
    # The binding graph's derived statements restate a cause, and through an
    # incomplete handoff they can restate another agent's. They go only when
    # no other recorded reason is left anywhere on this side: D2 stays
    # undecided (#1147 review).
    if not any(gap["reason"] not in _DERIVED_INCOMPLETENESS for gap in side.coverage_gaps):
        side.coverage_gaps = [
            gap
            for gap in side.coverage_gaps
            if not (gap["reason"] in _DERIVED_INCOMPLETENESS and (gap["source"], gap["agent"]) in touched)
        ]
    side.answered = [gap for gap in read if gap not in side.coverage_gaps]
    reasons = {gap["reason"] for gap in side.coverage_gaps}
    dropped = stop_reasons | _DERIVED_INCOMPLETENESS
    # What a removed gap doubted is no longer said of anything.
    present = {(gap["source"], gap["agent"], gap["tool"], gap["reason"]) for gap in side.coverage_gaps}
    side.doubts = {key: kinds for key, kinds in side.doubts.items() if key in present}
    side.limits = [limit for limit in side.limits if limit not in dropped or limit in reasons]
    side.limits.extend(gap["reason"] for gap in replaced if gap["reason"] not in side.limits)
    if side.status == "partial" and not side.coverage_gaps:
        side.status = "complete"


def _raise_writes(
    side: Observations,
    scope: str,
    root: Path,
    index: Callable[[], EvidenceIndex],
    touched: set[tuple[str | None, str | None]],
) -> None:
    """What other code does to an agent whose doubts were answered, on either side (#1147, part 2).

    The answered doubt stood in for the question whether other code changes
    the agent after construction; the write search answers it now. A write to
    this agent by name withholds its rows and names the line, as does one of
    its lists handed on to code that may change it (``drop(agent.tools)``); a
    write, or a list handed on, that the search cannot tie to an agent, a copy
    of it with other capabilities, or a use of it the search does not follow
    (``application_uses``) is a caveat naming the line. Only what is tied to a
    different agent is nothing. A doubt stated for a whole file stood for every
    agent it builds.
    """

    if not touched:
        return
    evidence = index()
    if evidence.incomplete is not None:
        return  # The doubts were kept as read on this side, or the other side searched.
    repository_scope = "" if scope in {"", "."} else scope
    names_touched = {agent for _, agent in touched}
    sources_touched = {source for source, agent in touched if agent is None}
    agents = {
        key for key in side.agents
        if key[1] in names_touched or key[0] in sources_touched or None in sources_touched
    }
    known = {
        key: (
            key[0] if not repository_scope else f"{repository_scope}/{key[0]}",
            *_agent_names(root, key[0], (side.agents.get(key) or {}).get("location"), key[1]),
        )
        for key in side.agents
    }
    # A name another module binds in the agent's module from outside
    # (``other.x = app.support_agent``) is not settled there (#1250 review).
    elsewhere = evidence.external_bindings
    known = {
        key: (path, names, settled.without(elsewhere.get(path, set()) | elsewhere.get("*", set())), line)
        for key, (path, names, settled, line) in known.items()
    }
    for source, agent in sorted(agents):
        module, names, _, line = known[(source, agent)]
        # Set aside only through a name surely bound to that other agent.
        others = [(path, settled) for key, (path, _, settled, _) in known.items() if key != (source, agent)]
        withheld, caveats = _writes_about(evidence, names, module, others)
        caveats.extend(unfollowed_uses(evidence, module, names, line))
        messages = {
            f"Agent {agent!r}: its tools, handoffs, MCP servers or sub-agents are changed or handed on outside the "
            f"construction the comparison read: {places}; the list it holds may be changed in place.": lists
            for places, lists in _by_lists(withheld, scope)
        } | {
            f"Other code may change what {agent!r} holds at run time: {places}; {WRITE_ELSEWHERE_MARKER}.": lists
            for places, lists in _by_lists(caveats, scope)
        }
        side.raised.update(messages)
        bindings = [(key[2], _lists_of(value)) for key, value in side.bindings.items() if key[:2] == (source, agent)]
        for message, lists in messages.items():
            for tool in [None, *(tool for tool, held in bindings if held & lists)]:
                side.gap(message, source=source, agent=agent, tool=tool, doubts=(DOUBT_CONSTRUCTION,))


def _writes_about(
    evidence: EvidenceIndex, names: set[str], module: str, others: list[tuple[str, set[str] | _Settled]]
) -> tuple[list[Interference], list[Interference]]:
    """The writes that withhold this agent's rows, and those that are only a caveat on them."""

    withheld: list[Interference] = []
    caveats: list[Interference] = []
    for item in evidence.about_agents():
        about = _reaches(item, names, module, others)
        # A change of a list is nothing only when it is tied to another agent;
        # a name given another value, only something when it is this agent's.
        if about is False or (about is None and item.kind == "binding"):
            continue
        (caveats if about is None or item.copy else withheld).append(item)
    return withheld, caveats


def _by_lists(items: list[Interference], scope: str) -> list[tuple[str, frozenset[str]]]:
    """The places of ``items``, for each set of lists they may change."""

    groups: dict[frozenset[str], list[Interference]] = {}
    for item in items:
        groups.setdefault(item.capabilities, []).append(item)
    return [(_places(group, scope), lists) for lists, group in groups.items()]


def _review_question(
    key: tuple[str, str, str],
    kind: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    base: Observations,
    head: Observations,
    *,
    only_condition: bool,
) -> str:
    """A stated row's question, asked of the agent the calls that supplied its lists build (#1148)."""

    agent = _built_by(key[1], before if after is None else after, base if after is None else head)
    if only_condition:
        return f"Should {agent} hold {key[2]} {_bound(after)} rather than {_bound(before)}?"
    if _noun(before, after) == "tool object":
        return f"Should {agent} have this {kind} binding to {key[2]}? Review what the tool object is and where it is built."
    return f"Should {agent} have this {kind} binding to {key[2]}? Review the before/after signature and implementation locations."


def _built_by(agent: str, binding: dict[str, Any] | None, side: Observations) -> str:
    """``agent``, or the agent the calls that supplied its lists build, spelled from the repository root (#1148)."""

    sites = (binding or {}).get("call_sites") or []
    return built_by(agent, [_location(side.scope, site) or site for site in sites])


def _outside_callers(side: Observations, scope: str, index: Callable[[], EvidenceIndex]) -> bool:
    """Name the calls of a builder the comparison does not read, for an agent its caller supplies (#1148).

    Each call of a builder whose parameters supply an agent's lists
    constructs its own agent under the name the construction gives. The
    reader follows the calls in the ``.py`` files inside the read scope; one
    anywhere else builds an agent of that name with lists the comparison
    never read, so a binding of the one that was read is not a statement
    about every agent of the name. So, at any scope, the repository's root
    included, the evidence search looks for such a call in every product
    file the comparison does not read: a Python file outside the scope and,
    wherever it is, a script without an extension, a notebook or a config
    file (``application_evidence._CallerSearch``). One found, or a search
    that did not finish, is a caller census the comparison did not
    establish: every row of the agent states its change as read, about the
    call that supplied it, with the places as a caveat (#1147). Returns
    whether the search ran: what it cannot see is then the answer's
    assumptions (``_INSIDE_ASSUMPTION``, ``_OUTSIDE_ASSUMPTION``).
    """

    if not side.supplied:
        return False
    evidence = index()
    sources = {item["path"]: item["type"] for item in side.sources}
    supplying = {
        key: [(str(_location(scope, path)), name) for path, _line, name in builders]
        for key, (builders, _calls) in side.supplied.items()
    }
    every = [builder for builders in supplying.values() for builder in builders]
    for (source, agent), (builders, _calls) in sorted(side.supplied.items()):
        found, incomplete = evidence.outside_callers(supplying[source, agent], scope, among=every)
        if not found and incomplete is None:
            continue
        spelled = " and ".join(f"`{name}` ({path}:{line})" for path, line, name in builders)
        detail = []
        if found:
            detail.append(_places(found, scope, rooted=True))
        if incomplete is not None:
            # Spelled so that the cause's own words cannot change how the
            # reason is classed (``application_caveats``).
            detail.append(f"the search did not finish ({incomplete.replace(' could not be read', ' was not readable')})")
        location = (side.agents.get((source, agent)) or {}).get("location")
        lead = (
            f"Google ADK agent {agent!r}"
            if sources.get(source) == "google_adk"
            else f"OpenAI Agents SDK agent {agent!r}" + (f" at {location}" if location else "")
        )
        message = (
            f"{lead}: its constructor caller census is not established: a call of its "
            f"builder{'s' if len(builders) > 1 else ''} {spelled} {OUTSIDE_CALL_MARKER} {agent!r}: {'; '.join(detail)}."
        )
        side.outside_calls[message] = found[0].place if found else None
        bindings = [key[2] for key in side.bindings if key[:2] == (source, agent)]
        for tool in [None, *bindings]:
            side.gap(message, source=source, agent=agent, tool=tool, doubts=(DOUBT_CONSTRUCTION,))
    return True


def _caveat_place(scope: str, place: str | None) -> str | None:
    """A caveat's place spelled from the repository root, with any ``..`` resolved."""

    spelled = _location(scope, place)
    return None if spelled is None else posixpath.normpath(spelled)


def _comparison_status(
    old: Observations, new: Observations, read_same: list[dict[str, Any]], rows: list[dict[str, Any]]
) -> str:
    """``compared``, ``partial`` or ``not_established`` for one comparison.

    A binding that reads the same but is not established is not a no-change
    result for its agent (#1146), and a row that is withheld, or stated with
    caveats, is not a complete answer (#1147). Most come from a gap that already
    made their side ``partial``; a list changed after construction need not.
    """

    incomplete = any(row["caveats"] or row["change"] == "not_established" for row in rows)
    status = "partial" if "partial" in {old.status, new.status} or read_same or incomplete else "compared"
    if not old.agents and not new.agents and status == "compared":
        status = "not_established"
    return status


def _location(scope: str, path: str | None) -> str | None:
    if path is None:
        return None
    return str(PurePosixPath(scope) / path)


def _published_binding(binding: dict[str, Any] | None, scope: str) -> dict[str, Any] | None:
    if binding is None:
        return None
    result = dict(binding)
    result["agent_source"] = _location(scope, result["agent_source"])
    result["binding_location"] = _location(scope, result.get("binding_location"))
    if "construction_sites" in result:
        result["construction_sites"] = [
            _location(scope, site) for site in result["construction_sites"]
        ]
    if "call_sites" in result:
        result["call_sites"] = [_location(scope, site) for site in result["call_sites"]]
    if "target_source" in result:
        result["target_source"] = _location(scope, result["target_source"])
    if "object_evidence" in result and result["object_evidence"].get("agent_source"):
        result["object_evidence"] = {
            **result["object_evidence"],
            "agent_source": _location(scope, result["object_evidence"]["agent_source"]),
        }
    if "definition" in result:
        # Why the implementation is unknown is published as the row's
        # uncertainty, not as a field of the definition.
        result["definition"] = {key: value for key, value in result["definition"].items() if key != "unestablished"}
        result["definition"]["source"] = _location(scope, result["definition"]["source"])
    if "import_path" in result:
        result["import_path"] = [
            {
                **item,
                "steps": [
                    {**step, "path": _location(scope, step["path"])} for step in item["steps"]
                ],
                "inputs": [
                    {**entry, "path": _location(scope, entry["path"])}
                    for entry in item.get("inputs", [])
                ],
                **(
                    {"definition": _location(scope, item["definition"])}
                    if "definition" in item
                    else {}
                ),
            }
            for item in result["import_path"]
        ]
    if "reach" in result:
        reach = result["reach"]
        result["reach"] = {
            **reach,
            "calls": [
                {
                    **call,
                    "at": _location(scope, call["at"]),
                    "via": [_location(scope, hop) for hop in call["via"]],
                }
                for call in reach["calls"]
            ],
            **(
                {
                    "effects": [
                        {
                            **effect,
                            "at": _location(scope, effect["at"]),
                            "via": [_location(scope, hop) for hop in effect["via"]],
                        }
                        for effect in reach["effects"]
                    ]
                }
                if "effects" in reach
                else {}
            ),
            "limits": [{**item, "at": _location(scope, item["at"])} for item in reach["limits"]],
            "effect_claims": [
                {**item, "at": _location(scope, item["at"])} for item in reach["effect_claims"]
            ],
        }
    if "effect_evidence" in result:
        result["effect_evidence"] = {
            **result["effect_evidence"],
            "claims": [
                {**claim, "at": _location(scope, claim["at"])}
                if claim["source"] in REACH_CLAIM_SOURCES
                else claim
                for claim in result["effect_evidence"]["claims"]
            ],
        }
    return result


def _object_lines(binding: dict[str, Any]) -> list[str]:
    """What a tool bound as an object is, one fact per line (#910)."""

    identity = binding["object"]
    definition = binding.get("definition") or {}
    lines = [
        object_display({"identity": identity})
        + (f" at {definition['source']}:{definition['line']}" if definition.get("line") else "")
    ]
    if identity.get("kind") == "agent_tool":
        source = (binding.get("object_evidence") or {}).get("agent_source")
        lines[0] += f" (agent in {source})" if source else ""
    for item in identity.get("credential_sources") or []:
        target = next(
            f"{kind} {item[kind]}" if item[kind] else kind
            for kind in ("header", "auth", "query", "field", "userinfo", "server_env")
            if kind in item
        )
        sources = [f"env {name}" for name in item.get("env", [])]
        if item.get("from"):
            sources.append("a value made from " + ", ".join(item["from"]))
        if item.get("literal"):
            sources.append("a literal (not printed)")
        lines.append(f"  credential: {', '.join(sources) or 'a computed value'} → {target}")
    return lines


def _effect_lines(effects: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    groups: dict[str, list[dict[str, Any]]] = {}
    for effect in effects:
        groups.setdefault(effect_phrase(effect), []).append(effect)
    for phrase, group in groups.items():
        first = group[0]
        via = f" via {' → '.join(first['via'])}" if first["via"] else ""
        more = (
            f", and {len(group) - 1} more call site{'s' if len(group) > 2 else ''}"
            if len(group) > 1
            else ""
        )
        lines.append(f"reaches: {phrase} at {first['at']}{via}{more}")
        hosts = sorted({host for effect in group for host in effect.get("host", [])})
        if hosts:
            lines.append(f"  host: {', '.join(hosts)}")
        supplied: list[str] = []
        for effect in group:
            for item in effect.get("model_supplied", []):
                fact = f"{item['param']} → {item['into']}"
                if fact not in supplied:
                    supplied.append(fact)
        if supplied:
            lines.append("  model-supplied: " + "; ".join(supplied))
        credentials: list[str] = []
        for effect in group:
            for item in effect.get("credential_sources", []):
                target = next(
                    (f"{kind} {item[kind]}" if item[kind] else kind for kind in ("keyword", "userinfo") if kind in item),
                    "a credential",
                )
                sources = [f"env {name}" for name in item.get("env", [])]
                if item.get("from"):
                    sources.append("a value made from model-supplied " + ", ".join(item["from"]))
                if item.get("literal"):
                    sources.append("a literal (not printed)")
                fact = f"  credential: {', '.join(sources) or 'a computed value'} → {target}"
                if fact not in credentials:
                    credentials.append(fact)
        lines.extend(credentials)
    return lines


def _reach_lines(binding: dict[str, Any]) -> list[str]:
    """A side's outbound calls and effect evidence, one fact per line (#872)."""
    from agents_shipgate.report.human_order import EFFECT_EVIDENCE_LABELS

    reach = binding.get("reach") or {}
    calls = reach.get("calls") or []
    limits = reach.get("limits") or []
    lines: list[str] = []
    groups: dict[tuple[str, str, str | None], list[dict[str, Any]]] = {}
    for call in calls:
        key = (call["method"] or "an unread method", call["url"], call.get("graphql"))
        groups.setdefault(key, []).append(call)
    for (method, url, graphql), group in groups.items():
        first = group[0]
        operation = f" (GraphQL {graphql})" if graphql else ""
        via = f" via {' → '.join(first['via'])}" if first["via"] else ""
        more = (
            f", and {len(group) - 1} more call site{'s' if len(group) > 2 else ''}"
            if len(group) > 1
            else ""
        )
        lines.append(f"reaches: {method} {url}{operation} at {first['at']}{via}{more}")
        facts: list[str] = []
        for call in group:
            for item in call.get("fields", []):
                name = item.get("field")
                if name is None:
                    continue
                if "values" in item:
                    fact = f"  field {name} ∈ {{{', '.join(item['values'])}}}" + (
                        f", decided by {', '.join(item['decided_by'])}"
                        if item.get("decided_by")
                        else ""
                    )
                elif "value" in item:
                    fact = f"  field {name} = {json.dumps(item['value'])}"
                else:
                    continue
                if fact not in facts:
                    facts.append(fact)
        supplied: list[str] = []
        for call in group:
            for item in call.get("model_supplied", []):
                fact = f"{item['param']} → {item['into']}"
                if fact not in supplied:
                    supplied.append(fact)
        if supplied:
            facts.append("  model-supplied: " + "; ".join(supplied))
        credentials: dict[str, int] = {}
        for call in group:
            for item in call.get("credential_sources", []):
                target = next(
                    f"{kind} {item[kind]}" if item[kind] else kind
                    for kind in ("header", "auth", "query", "field", "userinfo")
                    if kind in item
                )
                sources = [f"env {name}" for name in item.get("env", [])]
                if item.get("from"):
                    sources.append(
                        "a value made from model-supplied " + ", ".join(item["from"])
                    )
                if item.get("literal"):
                    sources.append("a literal (not printed)")
                source = ", ".join(sources) or "a computed value"
                fact = f"  credential: {source} → {target}"
                credentials[fact] = credentials.get(fact, 0) + 1
        for fact, count in credentials.items():
            # A credential only some call sites send (a 401 retry without it)
            # is not said of all of them.
            facts.append(fact if count >= len(group) else f"{fact} (at some call sites)")
        lines.extend(facts)
    effects = reach.get("effects") or []
    lines.extend(_effect_lines(effects))
    evidence = binding.get("effect_evidence")
    if evidence and (calls or effects or limits):
        status = evidence["status"]
        label = EFFECT_EVIDENCE_LABELS.get(status, status)
        basis = ""
        claims = [c for c in evidence["claims"] if c["source"] in REACH_CLAIM_SOURCES]
        if status == "structural" and claims:
            claim = next(
                (c for c in claims if c["value"] == evidence["conservative_effect"]), claims[0]
            )
            effect = next(
                (
                    item
                    for item in effects
                    if item["at"] == claim["at"]
                    and CLAIM_EFFECTS.get((item["family"], item["operation"])) == claim["value"]
                ),
                None,
            )
            if claim["value"] == "read":
                basis = (
                    ": every call was followed, and everything it reaches reads"
                    if effects
                    else ": every call was followed, and every outbound call reads"
                )
            elif claim["source"] != REACH_CLAIM_SOURCE and effect is not None:
                basis = f": {effect['family']} {effect['operation']} at {claim['at']}"
            else:
                basis = f": outbound call at {claim['at']}"
        lines.append(f"effect: {evidence['conservative_effect']} ({label}{basis})")
    for item in limits[:3]:
        lines.append(f"reach limit: {item['at']} {item['why']}")
    hidden = len(limits) - 3 + reach.get("more_limits", 0)
    if hidden > 0:
        lines.append(f"reach limit: and {hidden} more")
    return lines


def run_application_diff(
    *,
    workspace: Path,
    base: str | None,
    head: str,
    scope: str | None,
    base_scope: str | None,
    max_python_files: int,
    json_output: bool,
) -> int:
    from agents_shipgate.cli.diff import _refuse_objects_missing, _resolve_base
    from agents_shipgate.cli.verify.git import promised_objects_missing

    workspace = ensure_git_workspace(workspace)
    if scope is None and base_scope is not None:
        raise typer.BadParameter(
            "--base-scope names the old path of an explicitly selected application; pass --scope too."
        )
    if not head.strip() or head.startswith("-"):
        raise typer.BadParameter("Head ref must be non-empty and cannot start with a dash.")
    head_commit = commit_sha(workspace, head)
    if head_commit is None:
        raise typer.BadParameter(f"Head ref {head!r} is unavailable locally. Fetch it first.")
    from agents_shipgate.cli.verify.git import detect_default_base

    base_ref = (
        base
        if base is not None
        else detect_default_base(
            workspace, head_commit, allow_local_when_no_remote=True, allow_equal_head=True
        )
    )
    if base_ref is None:
        # Keep the established missing-base diagnostic and recovery wording.
        _resolve_base(workspace, None, head_commit, worktree=False)
        raise ConfigError("No comparison base is available.")
    if not base_ref.strip() or base_ref.startswith("-"):
        raise typer.BadParameter("Base ref must be non-empty and cannot start with a dash.")
    requested_base_commit = commit_sha(workspace, base_ref)
    _, base_commit = _resolve_base(
        workspace, requested_base_commit or base_ref, head_commit, worktree=False,
    )
    for side, ref, commit in (("base", base_ref, base_commit), ("head", head, head_commit)):
        if promised_objects_missing(workspace, commit):
            # A partial clone: name the hydration it needs before anything
            # reads the tree, the derived scope included (#817, #875).
            _refuse_objects_missing(workspace, ref, commit, side=side)
    engine = build_engine_requirement(plugins_enabled=False).model_dump(mode="json")
    sides = {
        "base": {
            "requested_ref": base_ref,
            "requested_commit": requested_base_commit,
            "compared_commit": base_commit,
            "tree": tree_sha(workspace, base_commit),
        },
        "head": {
            "requested_ref": head,
            "compared_commit": head_commit,
            "tree": tree_sha(workspace, head_commit),
        },
    }
    if scope is None:
        # No --scope: the change chooses it (#875).
        selection = derive_scopes(workspace, base_commit, head_commit)
        pairs = list(selection.pairs)
        scope_selection = selection.payload()
    else:
        scope, old_scope = _scope(scope), _scope(base_scope if base_scope is not None else scope)
        pairs = [(old_scope, scope)]
        scope_selection = {
            "mode": "explicit",
            "scopes": [scope],
            "base_scope": old_scope,
            "reason": "Selected with --scope.",
        }
    evidence: dict[str, EvidenceIndex] = {}
    comparisons = [
        _compare_scopes(
            workspace,
            sides,
            (base_ref, base_commit, old_scope),
            (head, head_commit, new_scope),
            max_python_files=max_python_files,
            engine=engine,
            derived=scope is None,
            evidence=evidence,
        )
        for old_scope, new_scope in pairs
    ]
    if len(comparisons) == 1:
        payload = {**comparisons[0], "scope_selection": scope_selection}
        if scope_selection.get("limits") and payload["comparison_status"] == "compared":
            # The derivation stopped at a bound: an agent it did not reach
            # may be related too (#875).
            payload["comparison_status"] = "partial"
    else:
        payload = _combined(comparisons, sides, scope_selection, engine, max_python_files)
    payload = sanitize_report_payload(payload)
    # The reviewer-first reading of the rows (#914): derived from the
    # sanitized rows, so it names nothing the rows do not, and it sits before
    # them so the JSON reads in the order the text does.
    payload = {
        "application_comparison_schema_version": payload.pop("application_comparison_schema_version"),
        "comparison_status": payload.pop("comparison_status"),
        "summary": build_summary(payload),
        **payload,
    }
    payload["comparison_id"] = _digest(payload)
    if json_output:
        typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_comparison(payload, base_commit, head_commit)
    return 0


_LIMITS = [
    "Covers supported OpenAI Agents SDK and Google ADK source wiring only.",
    "Deployment-root reachability, runtime behavior, effects other than the outbound HTTP calls and library effects a row names, and business authority are not established.",
    "This comparison is advisory evidence and supplies no release verdict or merge permission.",
]


def _compare_scopes(
    workspace: Path,
    sides: dict[str, dict[str, Any]],
    base: tuple[str, str, str],
    head: tuple[str, str, str],
    *,
    max_python_files: int,
    engine: dict[str, Any],
    derived: bool,
    evidence: dict[str, EvidenceIndex],
) -> dict[str, Any]:
    """One comparison of ``base`` and ``head`` (``(ref, commit, scope)``).

    ``evidence`` caches each commit's repository search across comparisons.
    """

    from agents_shipgate.cli.diff import _refuse_objects_missing

    (base_ref, base_commit, old_scope), (head_ref, head_commit, scope) = base, head
    with tempfile.TemporaryDirectory(prefix="shipgate-application-diff-") as raw:
        scratch = Path(raw)
        gitlinks: dict[str, dict[str, str]] = {}
        for side, ref, commit, selected_scope in (
            ("base", base_ref, base_commit, old_scope),
            ("head", head_ref, head_commit, scope),
        ):

            def in_scope(path: str, selected: str = selected_scope) -> bool:
                return (
                    selected == "." or path == selected or path.startswith(selected + "/")
                )

            # Always scoped, the root included: the scoped materializer
            # recreates links rather than refusing them, so an unrelated
            # `CLAUDE.md -> AGENTS.md` meets the reader as the link it is, and
            # the reader decides what it would follow. It also packs the tree
            # instead of walking history.
            try:
                gitlinks[side] = archive_fetched_tree(
                    workspace, commit, scratch / side, scope=in_scope, record_gitlinks=True
                )
            except PromisedObjectsMissingError:
                _refuse_objects_missing(workspace, ref, commit, side=side)
        # Each side's imports are read against its own commit's tree: the
        # materialized scope alone cannot say whether ``from common.patches
        # import ...`` is the application's code or an installed package.
        old_layout = _git_layout(workspace, base_commit, old_scope)
        new_layout = _git_layout(workspace, head_commit, scope)
        with repository_layout(old_layout):
            old_found = discover(
                scratch / "base",
                old_scope,
                max_python_files=max_python_files,
                gitlinks=gitlinks["base"],
            )
        with repository_layout(new_layout):
            new_found = discover(
                scratch / "head", scope, max_python_files=max_python_files, gitlinks=gitlinks["head"]
            )
        # The census names what can change an agent its reader did not read.
        # With no agent source on either side there is no agent to qualify
        # (#876 review).
        census = bool(old_found.entries or new_found.entries)
        with repository_layout(old_layout):
            old = observe(old_found, max_python_files=max_python_files, census=census)
        with repository_layout(new_layout):
            new = observe(new_found, max_python_files=max_python_files, census=census)
        if old.status == new.status == "absent" and not derived:
            raise ConfigError(
                f"Neither comparison tree contains the selected scopes: "
                f"base={old_scope!r}, head={scope!r}. Check --scope/--base-scope."
            )
        _reconcile_submodules(old, new)
        _reconcile_unresolved_links(old, new)
        # A whole-program doubt only on evidence of interference, searched
        # for in each side's whole repository (#1147, part 2).
        base_index = functools.partial(_evidence, workspace, base_commit, evidence)
        head_index = functools.partial(_evidence, workspace, head_commit, evidence)
        old_root, new_root = scratch / "base" / old_scope, scratch / "head" / scope
        answered = _weigh_evidence((old, old_root, base_index), (new, new_root, head_index))
        # A call of a builder in a file the comparison does not read builds
        # another agent under the name its construction gives (#1148).
        searched = _outside_callers(old, old_scope, base_index) | _outside_callers(new, scope, head_index)
        moves = _align_exact_moves(workspace, base_commit, head_commit, old, new)
        target_moves = {m["base_source"]: m["head_source"] for m in moves}
        _unobserved_agent_gaps(
            old, new, scratch / "base" / old_scope, scratch / "head" / scope, target_moves
        )
        rows, read_same = compare(old, new, target_moves=target_moves)
        for row in rows:
            row["before"] = _published_binding(row["before"], old_scope)
            row["after"] = _published_binding(row["after"], scope)
            for caveat in row["caveats"]:
                # A place the evidence search spells from the repository root
                # (``the repository's main.py:3``) is not inside the scope.
                rooted = caveat["at"] is not None and f"the repository's {caveat['at']}" in caveat["reason"]
                if not rooted:
                    caveat["at"] = _caveat_place(old_scope if caveat["side"] == "base" else scope, caveat["at"])
    status = _comparison_status(old, new, read_same, rows)
    return {
        "application_comparison_schema_version": SCHEMA_VERSION,
        "comparison_status": status,
        "static_analysis_only": True,
        "comparison_basis": "source_observed_per_agent_wiring",
        "input_origin": "independent_tree_discovery",
        "engine": engine,
        "base": {**sides["base"], **old.summary()},
        "head": {**sides["head"], **new.summary()},
        "options": {"max_python_files": max_python_files, "max_python_bytes": MAX_PYTHON_BYTES},
        "source_correspondence": moves,
        "rows": rows,
        # Present only when an agent has such bindings, so an answer without
        # them is the one it was.
        **({"read_same": read_same} if read_same else {}),
        # What the answer assumes where it raised no whole-program doubt
        # (#1147, part 2): present only when a doubt was answered so.
        **_assumptions(answered=bool(answered), searched=searched),
        "limits": list(_LIMITS),
    }


def _combined(
    comparisons: list[dict[str, Any]],
    sides: dict[str, dict[str, Any]],
    scope_selection: dict[str, Any],
    engine: dict[str, Any],
    max_python_files: int,
) -> dict[str, Any]:
    """No scope, or several: one result that holds each comparison (#875).

    With none, the change touches no supported agent, and the answer says so;
    it is not a failure. With several, rows are every comparison's, each
    path spelled from the repository root."""

    statuses = {item["comparison_status"] for item in comparisons}
    if not comparisons or statuses == {"not_established"}:
        status = "not_established"
    elif statuses == {"compared"}:
        status = "compared"
    else:
        status = "partial"
    gaps = scope_selection.get("limits", [])
    if gaps:
        # A bound reached or an agent left outside: the answer is incomplete,
        # never "no agent" (#875).
        status = "partial"

    def side(name: str) -> dict[str, Any]:
        # The same fields one comparison's side has, every path spelled from
        # the repository root; each comparison keeps its own detail.
        def rooted(item: dict[str, Any], path: str | None) -> str | None:
            return _location(item[name]["scope"], path)

        return {
            **sides[name],
            "scope": None,
            "scopes": [item[name]["scope"] for item in comparisons],
            "status": "not_selected"
            if not comparisons
            else "partial"
            if any(item[name]["status"] == "partial" for item in comparisons)
            else "complete",
            "sources": [
                {**source, "path": rooted(item, source.get("path"))}
                for item in comparisons
                for source in item[name]["sources"]
            ],
            "agents": [
                {
                    **agent,
                    "source": rooted(item, agent.get("source")),
                    "location": rooted(item, agent.get("location")),
                }
                for item in comparisons
                for agent in item[name]["agents"]
            ],
            "binding_count": sum(item[name]["binding_count"] for item in comparisons),
            "limits": sorted(
                {*gaps, *(f"{item[name]['scope']}: {limit}" for item in comparisons for limit in item[name]["limits"])}
            ),
            "coverage_gaps": [
                {**gap, "source": rooted(item, gap.get("source"))}
                for item in comparisons
                for gap in item[name]["coverage_gaps"]
            ],
            "excluded_tests": sorted(
                str(rooted(item, path)) for item in comparisons for path in item[name].get("excluded_tests", [])
            ),
        }

    # Spelled from the repository root, as the combined rows are.
    read_same = [
        {**entry, "agent_source": _location(item["head"]["scope"], entry["agent_source"])}
        for item in comparisons
        for entry in item.get("read_same", [])
    ]
    return {
        "application_comparison_schema_version": SCHEMA_VERSION,
        "comparison_status": status,
        "static_analysis_only": True,
        "comparison_basis": "source_observed_per_agent_wiring",
        "input_origin": "independent_tree_discovery",
        "engine": engine,
        "base": side("base"),
        "head": side("head"),
        "options": {"max_python_files": max_python_files, "max_python_bytes": MAX_PYTHON_BYTES},
        "source_correspondence": [
            {
                **move,
                "base_source": _location(item["base"]["scope"], move["base_source"]),
                "head_source": _location(item["head"]["scope"], move["head_source"]),
            }
            for item in comparisons
            for move in item["source_correspondence"]
        ],
        "rows": [
            {**row, "agent_source": _location(item["head"]["scope"], row.get("agent_source"))}
            for item in comparisons
            for row in item["rows"]
        ],
        **({"read_same": read_same} if read_same else {}),
        **_assumptions(
            answered=any(_ASSUMPTION in item.get("assumptions", []) for item in comparisons),
            searched=any(_OUTSIDE_ASSUMPTION in item.get("assumptions", []) for item in comparisons),
        ),
        "comparisons": comparisons,
        "scope_selection": scope_selection,
        "limits": list(_LIMITS),
    }


def _print_comparison(payload: dict[str, Any], base_commit: str, head_commit: str) -> None:
    from agents_shipgate.cli.diff import _one_line

    status = payload["comparison_status"]
    typer.echo(f"Application comparison: {status} ({base_commit[:12]} → {head_commit[:12]})")
    selection = payload.get("scope_selection") or {}
    if selection.get("mode") == "derived":
        scopes = ", ".join(selection["scopes"]) or "none"
        typer.echo(f"scope: {_one_line(scopes)} (derived: {_one_line(selection['reason'])})")
        for limit in selection.get("limits", []):
            typer.echo(f"  scope limit: {_one_line(limit)}")
    if payload.get("comparisons") == []:
        typer.echo("The change touches no supported application agent; nothing was compared.")
    # What the reviewer decides comes first (#914); the rows follow it.
    for line in summary_lines(payload["summary"]):
        typer.echo(_one_line(line))
    rows = len(payload["rows"])
    if rows > DETAIL_ROW_LIMIT:
        for item in payload.get("comparisons", []):
            typer.echo(f"Scope {item['head']['scope']}: {item['comparison_status']}")
        typer.echo(
            f"Detail: {rows} rows are not printed here. `--json` carries every row, gap and "
            "reach limit, and the findings above name the rows they summarize."
        )
    else:
        if rows:
            typer.echo("Detail:")
        for item in payload.get("comparisons", [payload]):
            if "comparisons" in payload:
                typer.echo(f"Scope {item['head']['scope']}: {item['comparison_status']}")
            _print_rows(item, _one_line)
    _print_excluded_tests(payload, _one_line)
    _print_assumptions(payload, _one_line)
    typer.echo(payload["limits"][-1])


def _print_rows(payload: dict[str, Any], _one_line: Any) -> None:
    status = payload["comparison_status"]
    rows = payload["rows"]
    for row in payload["rows"]:
        typer.echo(
            f"{row['change'].upper()}  {_one_line(row['agent'])} → {_one_line(row['tool'])}"
        )
        for side in ("before", "after"):
            value = row[side]
            if value is None:
                typer.echo(
                    f"  {side}: "
                    + (
                        "binding presence not established"
                        if row["uncertainty"]
                        else "no observed binding"
                    )
                )
            else:
                definition = value.get("definition", {})
                also = [
                    site
                    for site in value.get("construction_sites", [])
                    if site != value.get("binding_location")
                ]
                typer.echo(
                    f"  {side}: {_one_line(value.get('signature') or value['tool'])} at {_one_line(value.get('binding_location'))}"
                    + (f" (also listed at {_one_line(', '.join(also))})" if also else "")
                )
                _print_call_sites(value, _one_line)
                if value.get("agent_settings"):
                    settings = value["agent_settings"]
                    typer.echo("    declared settings: " + ", ".join(f"{key}={item}" for key, item in settings.items()))
                    if settings.get("tool_choice") == "none":
                        typer.echo("    tools remain declared; this tool_choice setting disallows tool use.")
                if value.get("bound_when"):
                    typer.echo(f"    bound {_one_line(_bound(value))}")
                if value.get("object"):
                    for line in _object_lines(value):
                        typer.echo(f"    {_one_line(line)}")
                elif definition:
                    typer.echo(
                        f"    implementation: {_one_line(definition['source'])}:{definition['line']} ({str(definition['implementation_sha256'])[:12]})"
                    )
                for path in value.get("import_path", []):
                    hops = " → ".join(
                        f"{step['path']}:{step['line']}"
                        for step in path["steps"]
                        if step.get("line") is not None
                    )
                    typer.echo(f"    imported: {_one_line(hops)}")
                for line in _reach_lines(value):
                    typer.echo(f"    {_one_line(line)}")
        typer.echo(f"  {_one_line(row['why'])}")
        for side, reasons in row["uncertainty"].items():
            for reason in reasons:
                typer.echo(f"  {side} uncertainty: {_one_line(reason)}")
        _print_caveats(row, _one_line)
        typer.echo(f"  Review: {_one_line(row['review_question'])}")
    if not rows:
        typer.echo(
            "No supported application agents were established."
            if status == "not_established"
            else "Incomplete comparison; this is not a no-change result."
            if status == "partial"
            else "No established binding/interface/implementation changes in the observed surface."
        )
    for side in ("base", "head"):
        for limit in payload[side]["limits"]:
            typer.echo(f"  {side} limit: {_one_line(limit)}")


def _print_call_sites(value: dict[str, Any], _one_line: Any) -> None:
    """The calls that built the agent a side is about, when a builder's caller supplies its lists (#1148)."""

    sites = value.get("call_sites") or []
    if sites:
        typer.echo(f"    built by the call{'s' if len(sites) > 1 else ''} at {_one_line(', '.join(sites))}")


def _print_caveats(row: dict[str, Any], _one_line: Any) -> None:
    """A stated row's caveats, after its withheld reasons (#1147)."""

    for caveat in row.get("caveats", []):
        typer.echo(f"  {caveat['side']} caveat: {_one_line(caveat['reason'])}")


def _print_assumptions(payload: dict[str, Any], _one_line: Any) -> None:
    # Stated once per answer, never per row (#1147, part 2).
    for assumption in payload.get("assumptions", []):
        typer.echo(f"Assumed: {_one_line(assumption)}")


def _print_excluded_tests(payload: dict[str, Any], _one_line: Any) -> None:
    # Test files are never the application (#876); say which were left
    # out, so a product module that only looks like a test is visible.
    excluded = sorted(
        set(payload["base"].get("excluded_tests", [])) | set(payload["head"].get("excluded_tests", []))
    )
    if excluded:
        shown = ", ".join(_one_line(path) for path in excluded[:5])
        more = f", and {len(excluded) - 5} more" if len(excluded) > 5 else ""
        typer.echo(f"Test files not read as the application ({len(excluded)}): {shown}{more}")
