"""Which reasons withhold an application row, and which are caveats on it (#1147).

A row of ``diff --application`` names a binding change: a tool added to or
removed from an agent, or a tool whose definition changed. Every reason the
comparison records against such a row says why something about it is not
established. They fall into three classes:

- ``unread``: the list, the tool or the agent construction itself was not read
  (a dynamic tools expression, an unresolved tool, an ambiguous structural
  match, a list changed in place or passed in as a parameter, an unreadable
  implementation, a changed agent identity, ...). The change is not known, so
  the row is withheld (``change: not_established``).
- ``caller``: the list was read, but other code might change it through a
  returned agent handle, or another binding of the agent is incomplete. The
  owner has not ruled on these (#1147, D2), so they withhold the row too.
- ``elsewhere``: the list and the tool were read; what is not established is
  a statement about the rest of the program — that no other code rebinds the
  framework constructor, that the builder's callers are all known, that the
  import search finds the module that was read. Such a row states its change
  (``added``, ``removed`` or ``changed``) and carries the reasons as
  ``caveats`` (#1147, D1).

The readers record what each reason doubts (#1146) for the reasons they
attach to a binding, and that kind decides first: a doubt about which
definition or settings are bound is ``unread`` and a doubt only about which
file an import search reaches is ``elsewhere``, whatever the text. A doubt
about whether the agent's construction holds the binding covers both a
constructor or caller census that was not proved (``elsewhere``) and a
construction read in part (``unread``), so for it, as for a reason no reader
classified, the issue's reference classifier decides, so the engine and the
benchmark's offline re-tier agree, with one rule the reference lacks: a reason
that names what it did not read (``Not read: …``) is ``unread`` whatever else
its text says, unless all it names is a caller's returned agent handle (D2). A
whole-program marker inside such a tail never states a change. A reason no
marker names is ``unread``: an unknown reason never states a change.

A row's own reasons are not all a side can know about its agent: a change to
the agent's lists after construction (``agent.tools.remove(t)``) is recorded
for the agent, or for the file that makes it, not for each binding. A side
that records one did not read what the agent holds, so no row of that agent
states its change from that side's reading (``LIST_CHANGE_MARKERS``).
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from agents_shipgate.core.domain import (
    DOUBT_DEFINITION_IDENTITY,
    DOUBT_IMPORT_SEARCH,
    DOUBT_SETTINGS,
)

UNREAD = "unread"
CALLER = "caller"
ELSEWHERE = "elsewhere"

#: The list, the tool or the construction was not read. Checked first: a
#: reason that names one of these withholds the row whatever else it says.
UNREAD_MARKERS = (
    "Structural binding for",
    "binds unresolved tool",
    # Not in the reference: Google ADK's spelling of an unresolved tool, which
    # the unknown-reason fallback classed unread already (#1249 review).
    "references unresolved tool",
    "has no statically resolvable function",
    "constructed more than once",
    "no supported agent construction was observed",
    "incomplete construction",
    "no literal or assigned identity",
    "may change its capability lists",
    "may be changed in place",
    "is a parameter of",
    "could not be read",
    "source identity changed",
    # Not in the reference: what a tool object is, or the value a factory
    # gives it, was read only in part (#1147 review). Whatever the unread
    # part's own text says, the tool was not read.
    "is read only in part",
    "this read cannot name",
    # Not in the reference: an agent copy (``source.clone(name=…)``) holds the
    # lists of the agent it copies, and those were not read, or may be changed
    # (#1249 review). The reader spells it as a constructor doubt.
    "inherited field or retained handle is not established",
)
#: Other code might change a list that was read (D2, open).
CALLER_MARKERS = ("returned agent handle", "incomplete binding path")
#: The doubt the evidence search raises (#1147, part 2) for a write to some
#: object's capability lists, a copy of an agent with other capabilities, or
#: an agent handed to code the repository does not hold, when it cannot say
#: the write reaches this agent. Not one of the reference classifier's
#: markers: the reference predates the search.
WRITE_ELSEWHERE_MARKER = "whether it reaches this agent is not established"
#: A whole-program doubt about a binding that was read (D1).
ELSEWHERE_MARKERS = (
    "import-search carrier identity",
    "import search identity is unread",
    "constructor identity is not established",
    "constructor caller census is not established",
    "may be reached through reflection",
    "may be reached through dynamic import machinery",
    WRITE_ELSEWHERE_MARKER,
)
#: What a reader records a reason as doubting (#1146) that means the binding
#: read may not be the one bound: such a reason withholds the row whatever its
#: text, so a kind can only move a reason toward withholding.
UNREAD_DOUBTS = frozenset({DOUBT_DEFINITION_IDENTITY, DOUBT_SETTINGS})
#: Only which file an import search reaches: a whole-program doubt (D1).
ELSEWHERE_DOUBTS = frozenset({DOUBT_IMPORT_SEARCH})
#: A list built by an expression the reader does not resolve.
_DYNAMIC_LIST_MARKERS = ("dynamic tools expression", "dynamic handoffs")
#: How a reader names what it did not read of a list, a server set or a
#: sub-agent list: ``… Not read: <part> (<where>); <part> (<where>).``
NOT_READ_MARKER = "Not read:"
_RETURNED_HANDLE = r"the caller's returned agent handle may change its capability list(?: \([^()]*\))?"
#: A ``Not read:`` tail that names nothing but a caller's returned agent handle (D2).
_RETURNED_HANDLE_ONLY = re.compile(rf"\s*{_RETURNED_HANDLE}(?:; {_RETURNED_HANDLE})*\.?\s*")
#: A record that an agent's capability lists are changed after construction:
#: in place or through a handle (``agent.tools.remove(t)``, ``del
#: agent.tools[0]``, a caller's returned handle), by its builder, or in a module
#: the comparison does not read for that (the census, which cannot say which
#: agent the change reaches). Where a side records one for an agent, what was
#: read from its construction may not be what it holds: none of its rows was
#: read on both sides, whatever the row's own reasons say (#1249 review).
LIST_CHANGE_MARKERS = (
    "changed after construction",
    "or MCP servers are changed at",
    "or sub-agents are changed at",
    "may be changed in place",
    "may change its capability lists",
    "returned agent handle may change",
)
#: The census's change to an object's lists in a module the comparison does not
#: read for that: which agents it reaches is not established, so beside the
#: agents of its own file it bears on any agent whose row names that module.
REACH_UNKNOWN_MARKER = "agents it reaches are not established"
#: A recording of a reason with no kind (``Observations.gap`` keeps it so):
#: joined with another recording's kinds it keeps the reason unclassified,
#: so no kind can promote it (#1147 review).
UNCLASSIFIED = "unclassified"


def reason_class(reason: str, doubts: frozenset[str] = frozenset()) -> str:
    """``unread``, ``caller`` or ``elsewhere`` for one recorded reason.

    ``doubts`` is what the reader that wrote the reason recorded it as
    doubting (#1146); empty when it recorded nothing.
    """

    if doubts & UNREAD_DOUBTS:
        return UNREAD
    if NOT_READ_MARKER in reason:
        # The reason names what it did not read: not read, whatever the tail
        # says. A whole-program marker inside the tail (a factory callable's
        # census, a sub-agent's constructor) never promotes it (#1147 review).
        tail = reason.split(NOT_READ_MARKER, 1)[1]
        if any(marker in reason for marker in UNREAD_MARKERS) or not _RETURNED_HANDLE_ONLY.fullmatch(tail):
            return UNREAD
        return CALLER
    if doubts and doubts <= ELSEWHERE_DOUBTS:
        return ELSEWHERE
    if any(marker in reason for marker in UNREAD_MARKERS):
        return UNREAD
    if any(marker in reason for marker in _DYNAMIC_LIST_MARKERS):
        # A dynamic list that names nothing it did not read is not read.
        return UNREAD
    if any(marker in reason for marker in CALLER_MARKERS):
        return CALLER
    if any(marker in reason for marker in ELSEWHERE_MARKERS):
        return ELSEWHERE
    return UNREAD


def only_caveats(reasons: list[str], doubts: Mapping[str, frozenset[str]] | None = None) -> bool:
    """Whether every reason is a whole-program doubt, so the row states its change.

    ``doubts`` maps a reason to what its reader recorded it as doubting.
    """

    return bool(reasons) and all(
        reason_class(reason, (doubts or {}).get(reason, frozenset())) == ELSEWHERE for reason in reasons
    )


def changes_a_list(reason: str) -> bool:
    """Whether a reason records that an agent's capability lists are changed after construction."""

    return any(marker in reason for marker in LIST_CHANGE_MARKERS)


def reach_unknown(reason: str) -> bool:
    """Whether a change names no agent it reaches (the census's)."""

    return REACH_UNKNOWN_MARKER in reason

