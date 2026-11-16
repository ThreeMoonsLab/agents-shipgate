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

The markers are the issue's reference classifier, verbatim, so the engine and
the benchmark's offline re-tier agree on every reason. A reason no marker
names is ``unread``: an unknown reason never states a change. A reason its
reader records as doubting which definition or settings are bound (#1146) is
``unread`` too, whatever its text.
"""

from __future__ import annotations

from collections.abc import Mapping

from agents_shipgate.core.domain import DOUBT_DEFINITION_IDENTITY, DOUBT_SETTINGS

UNREAD = "unread"
CALLER = "caller"
ELSEWHERE = "elsewhere"

#: The list, the tool or the construction was not read. Checked first: a
#: reason that names one of these withholds the row whatever else it says.
UNREAD_MARKERS = (
    "Structural binding for",
    "binds unresolved tool",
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
)
#: Other code might change a list that was read (D2, open).
CALLER_MARKERS = ("returned agent handle", "incomplete binding path")
#: A whole-program doubt about a binding that was read (D1).
ELSEWHERE_MARKERS = (
    "import-search carrier identity",
    "import search identity is unread",
    "constructor identity is not established",
    "constructor caller census is not established",
    "may be reached through reflection",
    "may be reached through dynamic import machinery",
)
#: What a reader records a reason as doubting (#1146) that means the binding
#: read may not be the one bound: such a reason withholds the row whatever its
#: text, so a kind can only move a reason toward withholding.
UNREAD_DOUBTS = frozenset({DOUBT_DEFINITION_IDENTITY, DOUBT_SETTINGS})
#: A list built by an expression the reader does not resolve.
_DYNAMIC_LIST_MARKERS = ("dynamic tools expression", "dynamic handoffs")


def reason_class(reason: str, doubts: frozenset[str] = frozenset()) -> str:
    """``unread``, ``caller`` or ``elsewhere`` for one recorded reason.

    ``doubts`` is what the reader that wrote the reason recorded it as
    doubting (#1146): which definition or settings are bound is not read.
    """

    if doubts & UNREAD_DOUBTS or any(marker in reason for marker in UNREAD_MARKERS):
        return UNREAD
    if any(marker in reason for marker in _DYNAMIC_LIST_MARKERS):
        # A dynamic list is unread, unless what the reader names as not read
        # is only a caller's returned handle.
        tail = reason.split("Not read:", 1)[1] if "Not read:" in reason else ""
        return CALLER if "returned agent handle" in tail else UNREAD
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

