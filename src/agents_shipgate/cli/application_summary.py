"""A reviewer-first reading of an application comparison (#914).

``diff --application`` answers with one row per tool binding. That is exact and
too long to review: a hundred rows share three causes, every effect reads
``write (provisional: unknown effect)``, and every row asks the same question.
This module reads the rows once and states what a reviewer decides: one
finding per changed agent, the first thing not read, one line per shared
cause, and a question specific to what changed.

It is presentation. It reads a finished payload and changes nothing in it: no
status, row, direction, gap or exit code. Nothing it says is absent from a row
or from ``read_same`` (an agent's bindings that read the same on both sides but
are not established, which are not rows: #1146), and every statement about a
change names the rows (by index into ``rows``) it summarizes. A statement that
something was not read is never dropped to shorten a line: a finding with an
unresolved binding, an unread reach or a binding that reads the same but is
not established is ``partial``, and the full list stays in the payload.

The text and the JSON ``summary`` block are one content model. ``summary_lines``
renders the block and nothing else, so another renderer (the PR comment) can
print the same finding.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from agents_shipgate.cli.application_caveats import OUTSIDE_CALL_MARKER

#: The most tools a finding describes one line each.
MAX_TOOL_LINES = 4
#: More tools than this are counted rather than listed in a finding's header.
MAX_HEADER_TOOLS = 6
MAX_CAUSE_LINES = 4
MAX_QUESTION_LINES = 2
#: Findings beyond this many print their header line only.
MAX_FINDINGS_FULL = 3
#: Per-row text is printed under the summary up to this many rows. Above it the
#: rows are in ``--json``, which always carries all of them.
DETAIL_ROW_LIMIT = 10

_KINDS = ("added", "removed", "changed", "not_established")
_MARKS = {"added": "+", "removed": "-", "changed": "~", "not_established": "?"}
_CANDIDATE_NOUN = {"added": "addition", "removed": "removal", "changed": "change"}
_CREDENTIAL_TARGETS = ("header", "auth", "query", "field", "userinfo", "keyword", "server_env")

#: Libraries whose effect is named by a function, not a method on an object.
FUNCTION_LIBRARIES = frozenset({"builtins", "subprocess", "os", "shutil", "asyncio", "io"})

_QUOTED = re.compile(r"""(?<!\w)'[^']*'(?!\w)|(?<!\w)"[^"]*"(?!\w)|`[^`]*`""")
_LOCATION = re.compile(r"[\w.\-/]+\.py(?::\d+)?")
#: The first place a call of a builder that no reader reads was found at.
_OUTSIDE_CALL = re.compile(re.escape(OUTSIDE_CALL_MARKER) + r" .*?: the repository's (.+?:\d+) ")
#: A reader's agent-level statement of a doubt it also attached to the
#: agent's bindings: "OpenAI Agents SDK agent 'a' at app.py:3: its constructor
#: identity is not established: …" is the bindings' "the constructor identity
#: is not established: …".
_AGENT_PREFIX = re.compile(
    r"^(?:OpenAI Agents SDK agent '(?P<sdk>[^']*)' at [\w.\-/]+\.py:\d+|Google ADK agent '(?P<adk>[^']*)'): its "
)


def _as_binding_reason(reason: str) -> str:
    return _AGENT_PREFIX.sub("the ", reason).rstrip(".")


def _named_agent(reason: str) -> str | None:
    """The agent a reader's agent-level statement names, or None."""

    found = _AGENT_PREFIX.match(reason)
    return None if found is None else found.group("sdk") if found.group("sdk") is not None else found.group("adk")


def effect_phrase(effect: dict[str, Any]) -> str:
    """One effect beyond HTTP as a reviewer reads it (#913)."""

    words = [effect["family"], effect["operation"]]
    if effect["family"] in {"cloud", "messaging"} and effect.get("service"):
        words.append(effect["service"])
    if effect.get("statement"):
        words.append(effect["statement"] + (" on" if effect.get("target") else ""))
    if effect.get("target"):
        words.append(effect["target"])
    if effect.get("shell"):
        words.append("through a shell")
    library = effect["library"]
    call = effect["call"] if library in FUNCTION_LIBRARIES else f"{library} {effect['call']}"
    if effect["family"] == "database" and effect.get("service"):
        call = f"{effect['service']}, {call}"
    return " ".join(words) + f" ({call})"


def credential_phrase(item: dict[str, Any]) -> str:
    """A credential a call or object sends: where it comes from, where it goes."""

    target = next(
        (
            f"{kind} {item[kind]}" if item[kind] else kind
            for kind in _CREDENTIAL_TARGETS
            if kind in item
        ),
        "a credential",
    )
    sources = [f"env {name}" for name in item.get("env", [])]
    if item.get("from"):
        sources.append("a value made from model-supplied " + ", ".join(item["from"]))
    if item.get("literal"):
        sources.append("a literal (not printed)")
    return f"{', '.join(sources) or 'a computed value'} → {target}"


def bound_phrase(binding: dict[str, Any] | None) -> str:
    alternatives = (binding or {}).get("bound_when")
    return "only when " + " or ".join(alternatives) if alternatives else "unconditionally"


def pattern_of(reason: str) -> str:
    """A reason with the names and places that vary taken out.

    Two reasons with one pattern state one cause about different tools or
    lines. The pattern only groups; the reason itself is always kept.
    """

    return _LOCATION.sub("…", _QUOTED.sub("…", reason))


def _object_text(binding: dict[str, Any]) -> str:
    from agents_shipgate.inputs.object_tools import object_display

    return object_display({"identity": binding["object"]})


def _params(binding: dict[str, Any]) -> list[str]:
    properties = (binding.get("input_schema") or {}).get("properties")
    return list(properties) if isinstance(properties, dict) else []


#: Why two sides that read the same are still a candidate (a row's
#: ``doubts``, #1146): the reading is not of what is bound.
_DOUBT_FACTS = {
    "definition_identity": "reads the same on both sides, but which definition is bound is not established",
    "settings": "reads the same on both sides, but the agent's declared settings were not read",
    "unclassified": "reads the same on both sides, but what is bound is not established",
}


def _what_changed(
    before: dict[str, Any], after: dict[str, Any], doubts: tuple[str, ...] | list[str] = ()
) -> list[str]:
    """What differs between a tool's two sides, in the words a reviewer uses.

    Every part of a binding's compared meaning (``_meaning`` in
    ``application_diff``) that can differ between two sides of one binding is
    named here, and so is an implementation read on neither side. Nothing is a
    change for a reason this cannot state: a binding that reads the same on
    both sides is a row only for a doubt the row names in ``doubts`` (#1146),
    and then that doubt is what is said. An empty answer for a row is a bug,
    and a test holds every row to a non-empty one.
    """

    changes: list[str] = []
    old = (before.get("definition") or {}).get("implementation_sha256")
    new = (after.get("definition") or {}).get("implementation_sha256")
    if old != new:
        changes.append("implementation changed")
    elif old is None and "definition" in before and "definition" in after:
        # No digest on either side is no reading: the body may have changed.
        changes.append("implementation not read on either side; whether it changed is not established")
    if any(before.get(key) != after.get(key) for key in ("signature", "input_schema", "output_schema")):
        added = [name for name in _params(after) if name not in _params(before)]
        removed = [name for name in _params(before) if name not in _params(after)]
        if added or removed:
            changes.append(
                "arguments "
                + ", ".join([*(f"+{name}" for name in added), *(f"-{name}" for name in removed)])
            )
        else:
            changes.append("signature changed")
    if before.get("bound_when") != after.get("bound_when"):
        changes.append(f"bound {bound_phrase(before)} → {bound_phrase(after)}")
    if before.get("agent_settings") != after.get("agent_settings"):
        changes.append("declared agent settings changed")
    if before.get("object") != after.get("object"):
        identity_before, identity_after = before.get("object") or {}, after.get("object") or {}
        keys = sorted(
            key
            for key in identity_before.keys() | identity_after.keys()
            if identity_before.get(key) != identity_after.get(key)
        )
        changes.append("tool object changed" + (f" ({', '.join(keys)})" if keys else ""))
    if before.get("edge_type") != after.get("edge_type"):
        changes.append(f"bound as {before.get('edge_type')} → {after.get('edge_type')}")
    if not changes:
        changes.extend(_DOUBT_FACTS[doubt] for doubt in doubts if doubt in _DOUBT_FACTS)
    return changes


def _reach_items(binding: dict[str, Any]) -> list[dict[str, Any]]:
    """Each distinct outbound call or library effect a tool's code reaches.

    Call sites of one call are one item, the way the row's own text groups
    them; the item keeps the first site and the union of what the sites send.
    """

    reach = binding.get("reach") or {}
    items: dict[tuple[Any, ...], dict[str, Any]] = {}
    for call in reach.get("calls") or []:
        method = call.get("method") or "an unread method"
        key = ("http", method, call["url"], call.get("graphql"))
        text = f"{method} {call['url']}" + (f" (GraphQL {call['graphql']})" if call.get("graphql") else "")
        item = items.setdefault(
            key, {"text": text, "short": f"{method} {call['url']}", "at": call["at"], "host": [], "credentials": [], "model_supplied": []}
        )
        _merge(item, call, "credential_sources", "credentials", credential_phrase)
        _merge(item, call, "model_supplied", "model_supplied", lambda x: f"{x['param']} → {x['into']}")
    for effect in reach.get("effects") or []:
        phrase = effect_phrase(effect)
        key = ("effect", phrase)
        short = " ".join(
            [effect["family"], effect["operation"]]
            + ([effect["service"]] if effect.get("service") and effect["family"] != "database" else [])
            + ([effect["target"]] if effect.get("target") else [])
        )
        item = items.setdefault(
            key,
            {"text": phrase, "short": short, "at": effect["at"], "host": [], "credentials": [], "model_supplied": []},
        )
        for host in effect.get("host") or []:
            if host not in item["host"]:
                item["host"].append(host)
        _merge(item, effect, "credential_sources", "credentials", credential_phrase)
        _merge(item, effect, "model_supplied", "model_supplied", lambda x: f"{x['param']} → {x['into']}")
    return list(items.values())


def _merge(item: dict[str, Any], source: dict[str, Any], key: str, into: str, phrase: Any) -> None:
    for value in source.get(key) or []:
        text = phrase(value)
        if text not in item[into]:
            item[into].append(text)


_REACH_PREFIX = {
    "reaches": "reaches",
    "reaches_new": "now also reaches",
    "reaches_dropped": "no longer reaches",
    "reaches_same": "still reaches",
    "reaches_changed": "still reaches",
}


def _reach_fact(item: dict[str, Any], kind: str = "reaches") -> dict[str, Any]:
    fact: dict[str, Any] = {
        "kind": kind,
        "text": f"{_REACH_PREFIX[kind]} {item['text']}",
        "target": item["text"],
        "short": item["short"],
        "at": item["at"],
    }
    for key in ("host", "credentials", "model_supplied"):
        if item[key]:
            fact[key] = item[key]
    return fact


def _unresolved(binding: dict[str, Any] | None) -> dict[str, Any] | None:
    """The first hop a tool's reach stopped at, and how many more there are."""

    reach = (binding or {}).get("reach") or {}
    limits = reach.get("limits") or []
    if not limits:
        return None
    first = limits[0]
    return {
        "at": first["at"],
        "why": first["why"],
        "count": len(limits) + reach.get("more_limits", 0),
    }


def _entry(index: int, row: dict[str, Any]) -> dict[str, Any]:
    """One tool of a finding: what the row says, in the reviewer's order."""

    change = row["change"]
    kind = row["candidate_change"] if change == "not_established" else change
    before, after = row["before"], row["after"]
    observed = after if after is not None else before
    facts: list[dict[str, Any]] = []
    if kind == "changed" and before is not None and after is not None:
        facts.extend(
            {"kind": "change", "text": text} for text in _what_changed(before, after, row.get("doubts", ()))
        )
    if observed is not None and observed.get("object"):
        fact = {"kind": "object", "text": _object_text(observed)}
        credentials = [credential_phrase(item) for item in observed["object"].get("credential_sources") or []]
        if credentials:
            fact["credentials"] = credentials
        facts.append(fact)
    if observed is not None:
        current = _reach_items(observed)
        if kind == "removed":
            facts.extend(_reach_fact(item, "reaches_dropped") for item in current)
        elif kind == "changed" and before is not None and after is not None:
            previous = {i["text"]: i for i in _reach_items(before)}
            for item in current:
                old = previous.get(item["text"])
                if old is None:
                    facts.append(_reach_fact(item, "reaches_new"))
                    continue
                # The same call, sending something it did not or no longer
                # sending something it did: a change to the reach itself.
                fields = ("host", "credentials", "model_supplied")
                added = {key: [v for v in item[key] if v not in old[key]] for key in fields}
                dropped = {key: [v for v in old[key] if v not in item[key]] for key in fields}
                if any(added.values()) or any(dropped.values()):
                    fact = _reach_fact({**item, **added}, "reaches_changed")
                    if any(dropped.values()):
                        fact["dropped"] = {key: value for key, value in dropped.items() if value}
                    facts.append(fact)
                else:
                    facts.append(_reach_fact(item, "reaches_same"))
            now = {i["text"] for i in current}
            facts.extend(_reach_fact(i, "reaches_dropped") for i in previous.values() if i["text"] not in now)
        else:
            facts.extend(_reach_fact(item) for item in current)
    entry: dict[str, Any] = {
        "row": index,
        "tool": row["tool"],
        "change": change,
        "candidate_change": row["candidate_change"],
        "facts": facts,
    }
    if change == "not_established" and kind == "changed" and before is not None and after is not None:
        # Compare the fields that describe the binding. A fallback or doubt
        # in the prose about that binding is not a specific change.
        if _has_binding_difference(before, after):
            entry["specific_change"] = True
    hop = _unresolved(observed) if change != "not_established" else None
    if hop is not None:
        entry["unresolved"] = hop
    if observed is not None and observed.get("effect_evidence"):
        evidence = observed["effect_evidence"]
        entry["effect"] = {"effect": evidence["conservative_effect"], "status": evidence["status"]}
    return entry


_REACH_KINDS = frozenset(_REACH_PREFIX)


def _has_capability(entry: dict[str, Any]) -> bool:
    """The tool reaches something, or is a tool object: a question about it exists."""

    return any(fact["kind"] in _REACH_KINDS or fact["kind"] == "object" for fact in entry["facts"])


def _reach_moved(entry: dict[str, Any]) -> bool:
    """What the tool reaches, or the object it is, is among the change."""

    return any(
        fact["kind"] in {"reaches", "reaches_new", "reaches_dropped", "reaches_changed", "object"}
        for fact in entry["facts"]
    )


def _kind(entry: dict[str, Any]) -> str:
    change = entry["change"]
    return change if change != "not_established" else (entry["candidate_change"] or change)


def _has_binding_difference(before: dict[str, Any], after: dict[str, Any]) -> bool:
    fields = ("signature", "input_schema", "output_schema", "bound_when", "agent_settings", "object", "edge_type")
    old_digest = (before.get("definition") or {}).get("implementation_sha256")
    new_digest = (after.get("definition") or {}).get("implementation_sha256")
    return old_digest != new_digest or any(before.get(field) != after.get(field) for field in fields)


def _candidate_priority(entry: dict[str, Any]) -> int:
    if _reach_moved(entry):
        return 0
    if _kind(entry) in {"added", "removed"}:
        return 1
    if entry.get("specific_change"):
        return 2
    return 3


def _mark(entry: dict[str, Any]) -> str:
    """``+`` added, ``-`` removed, ``~`` changed; a leading ``?`` is a candidate."""

    return ("?" if entry["change"] == "not_established" else "") + _MARKS[_kind(entry)]


#: Added first: what an agent gained is the first thing a reviewer asks.
_DISPLAY_ORDER = {"added": 0, "changed": 1, "removed": 2}


def _display_key(entry: dict[str, Any]) -> tuple[int, int, int]:
    return (entry["change"] == "not_established", _DISPLAY_ORDER[_kind(entry)], entry["row"])


def _capability_words(entries: list[dict[str, Any]], kinds: frozenset[str]) -> list[str]:
    """Short names of what a finding's tools reach, for its header."""

    words: list[str] = []
    for entry in entries:
        if entry["change"] == "not_established":
            continue
        for fact in entry["facts"]:
            if fact["kind"] in kinds:
                word = fact["short"]
            elif fact["kind"] == "object" and entry["change"] == "added" and "reaches" in kinds:
                word = fact["text"].split(";")[0]
            else:
                continue
            if word not in words:
                words.append(word)
    return words


def _names(tools: list[str], limit: int = 4) -> str:
    shown = ", ".join(tools[:limit])
    return shown + (f", and {len(tools) - limit} more" if len(tools) > limit else "")


def _reach_question(agent: str, tool: str, fact: dict[str, Any]) -> str:
    sending = "; ".join(fact.get("credentials", [])[:2])
    controlled = fact.get("model_supplied", [])
    shown = ", ".join(controlled[:3]) + (", …" if len(controlled) > 3 else "")
    if fact["kind"] == "reaches_changed":
        # The reach is the same call; what it sends is what changed.
        parts = ([f"send {sending}"] if sending else []) + (
            [f"let the model control {shown}"] if controlled else []
        )
        return f"Should {tool} now {' and '.join(parts)} in its call to {fact['target']}?"
    return (
        f"Should {agent} reach {fact['target']} through {tool}"
        + (f", sending {sending}" if sending else "")
        + (f", with the model controlling {shown}" if controlled else "")
        + "?"
    )


def built_by(agent: str, sites: list[str] | tuple[str, ...]) -> str:
    """``agent``, named as the agent the calls at ``sites`` build, when a builder's caller supplies its lists (#1148).

    Another call of the builder builds another agent of the same name, so a
    statement about this one is about the agent those calls build.
    """

    if not sites:
        return agent
    return f"{agent}, as built by the call{'s' if len(sites) > 1 else ''} at {', '.join(sites)},"


def _call_sites(row: dict[str, Any]) -> tuple[str, ...]:
    """The calls that built the agent a row is about: the base's for a removal, else the head's."""

    removal = "removed" in {row["change"], row.get("candidate_change")}
    side = row["before"] if removal or row["after"] is None else row["after"]
    return tuple((side or {}).get("call_sites") or ())


def _built_questions(agent: str, entries: list[dict[str, Any]], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """:func:`_questions`, each asked of the agent the calls that built it build (#1148)."""

    groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for entry in entries:
        groups.setdefault(_call_sites(rows[entry["row"]]), []).append(entry)
    questions: list[dict[str, Any]] = []
    for sites, group in groups.items():
        questions.extend(_questions(built_by(agent, sites), group))
    return questions


def _questions(agent: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Questions specific to what changed, each naming the rows it asks about."""

    asked: dict[str, list[int]] = {}

    def ask(text: str, rows: list[int]) -> None:
        known = asked.setdefault(text, [])
        known.extend(row for row in rows if row not in known)

    plain: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    for entry in entries:
        if entry["change"] == "not_established":
            continue
        added = entry["change"] == "added"
        row = [entry["row"]]
        for fact in entry["facts"]:
            if fact["kind"] == "reaches_new" or (fact["kind"] == "reaches" and added):
                ask(_reach_question(agent, entry["tool"], fact), row)
            elif fact["kind"] == "reaches_changed" and (fact.get("credentials") or fact.get("model_supplied")):
                ask(_reach_question(agent, entry["tool"], fact), row)
            elif fact["kind"] == "object" and added:
                sending = f", sending {'; '.join(fact['credentials'][:2])}" if fact.get("credentials") else ""
                ask(f"Should {agent} hold {fact['text'].split(';')[0]}{sending}?", row)
        if added and not _has_capability(entry):
            plain.append(entry)
        elif entry["change"] == "removed":
            removed.append(entry)
        elif entry["change"] == "changed":
            changed.append(entry)
    if plain:
        unread = any("unresolved" in entry for entry in plain)
        ask(
            f"Should {agent} be able to call {_names([e['tool'] for e in plain])}? "
            + (
                f"What {'it' if len(plain) == 1 else 'they'} reach{'es' if len(plain) == 1 else ''} was not read in full."
                if unread
                else "No outbound call or library effect was established."
            ),
            [e["row"] for e in plain],
        )
    if removed:
        ask(
            f"Is it intended that {agent} no longer holds {_names([e['tool'] for e in removed])}?",
            [e["row"] for e in removed],
        )
    if changed:
        kinds = [
            word
            for word in ("implementation", "arguments", "signature", "bound", "tool object")
            if any(
                fact["kind"] == "change" and fact["text"].startswith(word)
                for e in changed
                for fact in e["facts"]
            )
        ]
        ask(
            f"Do the changes to {_names([e['tool'] for e in changed])}"
            + (f" ({', '.join(kinds)})" if kinds else "")
            + f" still match what {agent} should be able to do?",
            [e["row"] for e in changed],
        )
    return [{"question": text, "rows": rows} for text, rows in asked.items()]


def _side_gaps(payload: dict[str, Any]) -> list[tuple[str, str | None, str | None, str]]:
    """Every gap and limit a side names, as (side, agent, source, reason)."""

    out: list[tuple[str, str | None, str | None, str]] = []
    for side in ("base", "head"):
        data = payload.get(side) or {}
        attributed: dict[str, tuple[str | None, str | None]] = {}
        for gap in data.get("coverage_gaps") or []:
            attributed.setdefault(gap["reason"], (gap.get("agent"), gap.get("source")))
        for reason in data.get("limits") or []:
            agent, source = attributed.get(reason, (None, None))
            if agent is None:
                # A multi-scope answer prefixes a limit with its scope.
                agent, source = next(
                    (owner for known, owner in attributed.items() if reason.endswith(": " + known)),
                    (None, None),
                )
            out.append((side, agent, source, reason))
    return out


def _same_source(source: str | None, sources: set[str]) -> bool:
    """Whether a gap's source is one of a row's agent sources, however either is prefixed."""

    return source is None or any(
        known == source or known.endswith("/" + source) or source.endswith("/" + known) for known in sources
    )


def _first_named(reasons: list[str]) -> str:
    """The first reason that names a place; else the first."""

    return next((reason for reason in reasons if pattern_of(reason) != reason), reasons[0])


def _place(text: str) -> str | None:
    """The place a reason names: the first, or, of a call no reader reads, where that is (#1148)."""

    call = _OUTSIDE_CALL.search(text)
    if call is not None:
        return call.group(1)
    found = _LOCATION.search(text)
    return found.group(0) if found else None


def _read_same(entry: dict[str, Any]) -> dict[str, Any]:
    """One agent's bindings that read the same on both sides but are not established (#1146)."""

    reasons = [reason for _side, items in sorted(entry["uncertainty"].items()) for reason in items]
    first = _first_named(reasons)
    return {
        "count": len(entry["tools"]),
        "tools": list(entry["tools"]),
        "doubts": list(entry.get("doubts", [])),
        "sides": sorted(entry["uncertainty"]),
        "reasons": len(set(reasons)),
        "first": first,
        "at": _place(first),
    }


def _caveat_pattern(reason: str) -> str:
    """A caveat's cause: a reader's agent-level spelling of a binding's doubt is the same cause."""

    return pattern_of(_as_binding_reason(reason))


def _caveat_causes(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Caveats on rows that state their change, one entry per cause (#1147).

    Like ``causes``, with the place its example names; and each cause's
    position, by pattern.
    """

    noted: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        for caveat in sorted(row.get("caveats") or [], key=lambda item: (item["side"], item["reason"])):
            cause = noted.setdefault(
                _caveat_pattern(caveat["reason"]),
                {"example": caveat["reason"], "at": caveat["at"], "reasons": set(), "rows": set(), "sides": set(), "agents": []},
            )
            cause["reasons"].add(caveat["reason"])
            cause["rows"].add(index)
            cause["sides"].add(caveat["side"])
            if row["agent"] not in cause["agents"]:
                cause["agents"].append(row["agent"])
    caveat_position = {pattern: index for index, pattern in enumerate(noted)}
    caveats = [
        {
            "pattern": pattern,
            "example": cause["example"],
            "at": cause["at"],
            "reasons": len(cause["reasons"]),
            "rows": sorted(cause["rows"]),
            "sides": sorted(cause["sides"]),
            "agents": cause["agents"],
        }
        for pattern, cause in noted.items()
    ]
    return caveats, caveat_position


def _untied_gaps(
    payload: dict[str, Any], rows: list[dict[str, Any]], same: dict[tuple[str, str], dict[str, Any]]
) -> dict[str | None, list[tuple[str, str]]]:
    """Each agent's ``(side, reason)`` limits that nothing else in the output states."""

    # Reasons already stated elsewhere in the output: by a row, by the
    # statement about bindings that read the same, or as a scope limit under
    # the scope line.
    tied = {reason for row in rows for reasons in row["uncertainty"].values() for reason in reasons}
    tied |= {caveat["reason"] for row in rows for caveat in row.get("caveats") or []}
    tied |= {reason for entry in same.values() for reasons in entry["uncertainty"].values() for reason in reasons}
    tied |= set((payload.get("scope_selection") or {}).get("limits") or [])
    # The agent's own statement of a doubt its bindings carry is said by them
    # (#1147: a caveat is stated once per cause): the same agent's, in the
    # same source, never another agent's identically worded doubt.
    owned: dict[tuple[str, str], set[str]] = {}
    for row in rows:
        for reason in [*(r for reasons in row["uncertainty"].values() for r in reasons),
                       *(caveat["reason"] for caveat in row.get("caveats") or [])]:
            owned.setdefault((row["agent"], _as_binding_reason(reason)), set()).add(row["agent_source"])
    for entry in same.values():
        for reason in (r for reasons in entry["uncertainty"].values() for r in reasons):
            owned.setdefault((entry["agent"], _as_binding_reason(reason)), set()).add(entry["agent_source"])
    by_agent: dict[str | None, list[tuple[str, str]]] = {}
    for side, agent, source, reason in _side_gaps(payload):
        # A limit recorded for no agent still names its agent in its text.
        owner = agent if agent is not None else _named_agent(reason)
        sources = owned.get((owner, _as_binding_reason(reason))) if owner is not None else None
        if reason not in tied and not (sources is not None and _same_source(source, sources)):
            by_agent.setdefault(agent, []).append((side, reason))
    return by_agent


def _entry_caveats(
    entries: list[dict[str, Any]], rows: list[dict[str, Any]], caveat_position: dict[str, int]
) -> list[int]:
    """Set each tool entry's ``caveats`` (positions in ``summary.caveats``); the finding's, sorted."""

    for entry in entries:
        entry["caveats"] = sorted(
            {caveat_position[_caveat_pattern(caveat["reason"])] for caveat in rows[entry["row"]].get("caveats") or []}
        )
    return sorted({cause for entry in entries for cause in entry["caveats"]})


def build_summary(payload: dict[str, Any]) -> dict[str, Any]:
    """The reviewer-first block for a finished comparison payload."""

    rows: list[dict[str, Any]] = payload["rows"]
    order: dict[tuple[str, str], list[int]] = {}
    for index, row in enumerate(rows):
        order.setdefault((row["agent_source"], row["agent"]), []).append(index)

    # One cause once, however many agents and rows share it.
    found: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        # Sides in a fixed order: the summary must not depend on how a reader
        # of the JSON happens to order a row's keys.
        for side, reasons in sorted(row["uncertainty"].items()):
            for reason in reasons:
                cause = found.setdefault(
                    pattern_of(reason),
                    {"example": reason, "reasons": set(), "rows": set(), "sides": set(), "agents": []},
                )
                cause["reasons"].add(reason)
                cause["rows"].add(index)
                cause["sides"].add(side)
                if row["agent"] not in cause["agents"]:
                    cause["agents"].append(row["agent"])
    patterns = list(found)
    position = {pattern: index for index, pattern in enumerate(patterns)}
    causes = [
        {
            "pattern": pattern,
            "example": found[pattern]["example"],
            "reasons": len(found[pattern]["reasons"]),
            "rows": sorted(found[pattern]["rows"]),
            "sides": sorted(found[pattern]["sides"]),
            "agents": found[pattern]["agents"],
        }
        for pattern in patterns
    ]

    caveats, caveat_position = _caveat_causes(rows)

    # Bindings that read the same on both sides, which are not rows, by agent:
    # their doubt is stated once, on the agent (#1146).
    same = {(entry["agent_source"], entry["agent"]): entry for entry in payload.get("read_same") or []}
    by_agent = _untied_gaps(payload, rows, same)

    findings: list[dict[str, Any]] = []
    claimed: set[str | None] = set()
    for (source, name), idxs in order.items():
        entries = [_entry(index, rows[index]) for index in idxs]
        counts = Counter(rows[index]["change"] for index in idxs)
        # One agent name built in several files states its limits once.
        limits = [] if name in claimed else by_agent.get(name, [])
        claimed.add(name)
        reasons_here = [
            (index, position[pattern_of(reason)], reason)
            for index in idxs
            for _side, reasons in sorted(rows[index]["uncertainty"].items())
            for reason in reasons
        ]
        own = sorted({cause for _, cause, _ in reasons_here})
        observed = rows[idxs[0]]["after"] or rows[idxs[0]]["before"] or {}
        read_same = _read_same(same[(source, name)]) if (source, name) in same else None
        first: dict[str, Any] | None = None
        if reasons_here:
            # A reason that names a place is a hop; one that does not is the
            # generic statement that the graph is incomplete.
            index, _, reason = next(
                (item for item in reasons_here if pattern_of(item[2]) != item[2]), reasons_here[0]
            )
            first = {"kind": "binding", "text": reason, "row": index}
        elif limits:
            first = {"kind": "agent", "text": _first_named([reason for _, reason in limits]), "row": None}
        elif read_same is not None:
            first = {"kind": "agent", "text": read_same["first"], "row": None}
        else:
            hopped = next((e for e in entries if "unresolved" in e), None)
            if hopped is not None:
                hop = hopped["unresolved"]
                first = {"kind": "reach", "text": f"{hop['at']} {hop['why']}", "row": hopped["row"]}
        if first is not None:
            first["at"] = _place(first["text"])
        noted_here = _entry_caveats(entries, rows, caveat_position)
        finding: dict[str, Any] = {
            "agent": name,
            "agent_source": observed.get("agent_source", source),
            # A stated row with caveats is not a complete answer either (#1147).
            "status": "partial" if first is not None or noted_here else "compared",
            "rows": idxs,
            "counts": {kind: counts.get(kind, 0) for kind in _KINDS},
            "first_unresolved": first,
            "capabilities": _capability_words(entries, frozenset({"reaches", "reaches_new"})),
            "changed_capabilities": _capability_words(entries, frozenset({"reaches_changed"})),
            "unchanged_capabilities": _capability_words(entries, frozenset({"reaches_same"})),
            "tools": entries,
            "causes": own,
            "caveats": noted_here,
            "questions": _built_questions(name, entries, rows),
        }
        if limits:
            finding["agent_limits"] = {
                "count": len({reason for _, reason in limits}),
                "sides": sorted({side for side, _ in limits}),
                "first": _first_named([reason for _, reason in limits]),
            }
        if read_same is not None:
            finding["read_same"] = read_same
        findings.append(finding)
    # The findings that state a change lead; those whose every row is withheld
    # follow, in row order within each (#1147).
    findings.sort(key=lambda finding: not _states_a_change(finding))

    effects = Counter(
        (entry["effect"]["effect"], entry["effect"]["status"])
        for finding in findings
        for entry in finding["tools"]
        if "effect" in entry and entry["change"] != "not_established"
    )
    unestablished = sum(1 for row in rows if row["change"] == "not_established")
    summary: dict[str, Any] = {
        "counts": {
            "total": len(rows),
            **{kind: sum(1 for r in rows if r["change"] == kind) for kind in _KINDS},
            # Rows that state their change and carry caveats (#1147).
            "with_caveats": sum(1 for row in rows if row.get("caveats")),
        },
        "findings": findings,
        "effects": [{"effect": e, "status": s, "count": n} for (e, s), n in effects.items()],
        "causes": causes,
        "caveats": caveats,
        "not_read": [
            {
                "agent": agent,
                "count": len({reason for _, reason in items}),
                "sides": sorted({side for side, _ in items}),
                "first": _first_named([reason for _, reason in items]),
            }
            for agent, items in by_agent.items()
            if agent not in claimed
        ],
    }
    # An agent with no row states its bindings that read the same here, once.
    unclaimed = [
        {"agent": entry["agent"], "agent_source": entry["agent_source"], **_read_same(entry)}
        for key, entry in same.items()
        if key not in order
    ]
    if unclaimed:
        summary["read_same"] = unclaimed
    if unestablished:
        summary["question"] = (
            f"Resolve the named causes before treating the {unestablished} candidate "
            f"change{'s' if unestablished != 1 else ''} as {'a change' if unestablished == 1 else 'changes'}."
        )
    return summary


def _states_a_change(finding: dict[str, Any]) -> bool:
    """Whether any of the finding's rows states its change, with or without caveats."""

    return any(entry["change"] != "not_established" for entry in finding["tools"])


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" + ("" if count == 1 else "s")


def _tool_line(entry: dict[str, Any]) -> str:
    parts: list[str] = []
    reaches = [f for f in entry["facts"] if f["kind"] in _REACH_KINDS]
    for fact in entry["facts"]:
        if fact["kind"] in _REACH_KINDS:
            continue
        text = fact["text"]
        if fact.get("credentials"):
            text += " [credential: " + "; ".join(fact["credentials"]) + "]"
        parts.append(text)
    for fact in reaches[:2]:
        now = "now " if fact["kind"] == "reaches_changed" else ""
        extra = []
        if fact.get("host"):
            extra.append(now + "host " + ", ".join(fact["host"]))
        for credential in fact.get("credentials", [])[:2]:
            extra.append(now + "credential " + credential)
        if fact.get("model_supplied"):
            shown = fact["model_supplied"][:3]
            more = len(fact["model_supplied"]) - 3
            extra.append(now + "model-supplied " + "; ".join(shown) + (f"; and {more} more" if more > 0 else ""))
        for key, value in (fact.get("dropped") or {}).items():
            extra.append(f"no longer {key.replace('_', '-')} " + "; ".join(value[:2]))
        parts.append(f"{fact['text']} at {fact['at']}" + (f" [{'; '.join(extra)}]" if extra else ""))
    if len(reaches) > 2:
        parts.append(f"and {len(reaches) - 2} more reach{'es' if len(reaches) != 3 else ''}")
    if not reaches and not any(f["kind"] == "object" for f in entry["facts"]):
        if entry["change"] == "changed":
            parts.append("no outbound call or library effect established, before or after")
        elif entry["change"] == "added":
            parts.append("no outbound call or library effect established")
        elif entry["change"] == "removed":
            parts.append("no outbound call or library effect established before")
        elif not parts:
            parts.append("reach is not established")
    hop = entry.get("unresolved")
    if hop:
        more = hop["count"] - 1
        parts.append(f"first unread: {hop['at']} {hop['why']}" + (f" (and {more} more)" if more else ""))
    candidate = " (candidate, not established)" if entry["change"] == "not_established" else ""
    return f"{_mark(entry)}{entry['tool']}{candidate}: " + "; ".join(parts)


def _effects_line(effects: list[dict[str, Any]]) -> str | None:
    from agents_shipgate.report.human_order import EFFECT_EVIDENCE_LABELS

    if not effects:
        return None
    return "effect evidence " + ", ".join(
        f"{item['count']} {item['effect']} ({EFFECT_EVIDENCE_LABELS.get(item['status'], item['status'])})"
        for item in effects
    )


def _read_same_line(agent: str, item: dict[str, Any]) -> str:
    """Bindings that read the same but are not established, as one statement about their agent.

    It says what the doubt is: whether the agent's construction holds them,
    or which files an import search reaches for them (#1146).
    """

    one = item["count"] == 1
    more = item["reasons"] - 1
    them = "it" if one else "them"
    doubts = set(item.get("doubts") or ())
    holds = f"whether {agent} holds {them}"
    search = f"which file{'' if one else 's'} an import search reaches for {them}"
    if doubts == {"import_search"}:
        doubt = f"{search} is not established"
    elif "import_search" in doubts:
        doubt = f"{holds}, and {search}, are not established"
    else:
        doubt = f"{holds} is not established"
    return (
        f"{_plural(item['count'], 'binding')} read{'s' if one else ''} the same on both sides "
        f"({_names(item['tools'])}); {doubt}: {item['first']}"
        + (f" (and {_plural(more, 'more reason')})" if more else "")
    )


def _doubt_notes(finding: dict[str, Any]) -> list[str]:
    """What a finding's first line says it did not read, and how many caveats follow (#1147)."""

    notes: list[str] = []
    first = finding["first_unresolved"]
    if first is not None:
        notes.append(f"not read beyond {first['at']}" if first["at"] else f"not read: {first['text']}")
    noted = finding.get("caveats") or []
    if noted:
        # Each caveat is stated once, under ``Caveats:``; the finding counts them.
        notes.append(f"{_plural(len(noted), 'caveat')} below")
    return notes


def finding_lines(finding: dict[str, Any], *, qualify: bool = False, full: bool = True) -> list[str]:
    """One finding as text; the first line stands alone."""

    entries = sorted(finding["tools"], key=_display_key)
    counts = finding["counts"]
    established = [e for e in entries if e["change"] != "not_established"]
    candidates = [e for e in entries if e["change"] == "not_established"]
    large_finding = len(entries) > MAX_TOOL_LINES
    read_same = finding.get("read_same")
    binding_count = len(entries) + (read_same["count"] if read_same is not None else 0)
    large_candidate_finding = not established and (
        large_finding or (len(entries) == MAX_TOOL_LINES and read_same is not None)
    )
    # The stable sort keeps display order within each priority.
    candidate_details = sorted(
        (entry for entry in candidates if _candidate_priority(entry) < 3),
        key=_candidate_priority,
    ) if large_candidate_finding else []
    name = finding["agent"] + (f" ({finding['agent_source']})" if qualify else "")
    if len(entries) <= MAX_HEADER_TOOLS:
        what = _names([f"{_mark(e)}{e['tool']}" for e in entries], MAX_HEADER_TOOLS)
    else:
        parts = []
        for kind in ("added", "removed", "changed"):
            if counts[kind]:
                names = _names([f"{_MARKS[kind]}{e['tool']}" for e in established if e["change"] == kind], 3)
                parts.append(f"{counts[kind]} {kind} ({names})")
        if counts["not_established"]:
            candidate_counts = Counter(e["candidate_change"] or "" for e in candidates)
            detail = ", ".join(
                f"{n} candidate {_CANDIDATE_NOUN.get(kind, 'change')}s" for kind, n in sorted(candidate_counts.items())
            )
            if not full and not established and candidate_details:
                names = _names([f"{_mark(e)}{e['tool']}" for e in candidate_details], MAX_TOOL_LINES)
                detail += f"; {names}"
            parts.append(f"{counts['not_established']} not established ({detail})")
        what = "; ".join(parts)
    notes: list[str] = []
    if established:
        words, changed_words = finding["capabilities"], finding["changed_capabilities"]
        if words:
            notes.append("new reach: " + ", ".join(words[:3]) + (f", and {len(words) - 3} more" if len(words) > 3 else ""))
        if changed_words:
            notes.append("changed reach: " + ", ".join(changed_words[:2]) + (", …" if len(changed_words) > 2 else ""))
        if not words and not changed_words:
            if counts["added"]:
                notes.append("reach: none established")
            elif counts["changed"]:
                unchanged = finding["unchanged_capabilities"]
                notes.append(
                    "no new reach established"
                    + (
                        "; still reaches " + ", ".join(unchanged[:2]) + (", …" if len(unchanged) > 2 else "")
                        if unchanged
                        else ""
                    )
                )
    if large_finding and established and candidates:
        notes.append("candidate details in --json summary.findings")
    notes.extend(_doubt_notes(finding))
    lines = [f"{name} [{finding['status']}]: {what}" + (f" ({'; '.join(notes)})" if notes else "")]
    if not full:
        return lines
    if established:
        shown = established if len(entries) <= MAX_TOOL_LINES else [
            entry for entry in established if _reach_moved(entry)
        ][:MAX_TOOL_LINES]
    elif large_candidate_finding:
        shown = [
            entry for entry in candidate_details
            if binding_count > MAX_HEADER_TOOLS or entry["facts"]
        ][:MAX_TOOL_LINES]
    else:
        shown = [entry for entry in entries if _has_capability(entry)]
    for entry in shown:
        lines.append("  " + _tool_line(entry))
    if large_candidate_finding and len(candidates) > len(shown):
        omitted = len(candidates) - len(shown)
        named = len(candidate_details) - len(shown)
        detail = f" ({named} with a named change)" if named else ""
        lines.append(f"  {_plural(omitted, 'additional candidate')}{detail}: see --json summary.findings.")
    rest = [e for e in established if e not in shown]
    if rest:
        groups = Counter(
            (e["change"], "; ".join(f["text"] for f in e["facts"] if f["kind"] == "change")) for e in rest
        )
        described = "; ".join(
            f"{n} {kind}" + (f" ({what})" if what else "") for (kind, what), n in groups.most_common(3)
        )
        unread = sum(1 for e in rest if "unresolved" in e)
        same = [
            fact["short"]
            for e in rest
            for fact in e["facts"]
            if fact["kind"] == "reaches_same"
        ]
        still = list(dict.fromkeys(same))
        lines.append(
            f"  and {len(rest)} more: {described}"
            + (f"; still reaching {', '.join(still[:3])}" + (f", and {len(still) - 3} more" if len(still) > 3 else "") if still else "")
            + (f"; reach not read in full for {unread}" if unread else "")
        )
    if read_same is not None:
        lines.append("  " + _read_same_line(finding["agent"], read_same))
    if "agent_limits" in finding:
        limits = finding["agent_limits"]
        lines.append(
            f"  this agent's binding graph is also incomplete: {_plural(limits['count'], 'limit')} "
            f"({'/'.join(limits['sides'])}); first: {limits['first']}"
        )
    questions = finding["questions"]
    for item in questions[:MAX_QUESTION_LINES]:
        lines.append(f"  Review: {item['question']}")
    if len(questions) > MAX_QUESTION_LINES:
        lines[-1] += f" (and {len(questions) - MAX_QUESTION_LINES} more in --json)"
    return lines


def _caveat_lines(summary: dict[str, Any]) -> list[str]:
    """Each caveat on a stated row, once per cause (#1147)."""

    caveats = summary.get("caveats") or []
    if not caveats:
        return []
    rows = summary["counts"].get("with_caveats", 0)
    states, lists, them = ("states its", "the list", "it") if rows == 1 else ("state their", "the lists", "them")
    # A row whose one cause is an unread call of its builder is stated whatever
    # some other object's list has done to it (``_settle_row``, #1148).
    held = {row for cause in caveats if OUTSIDE_CALL_MARKER not in cause["example"] for row in cause["rows"]}
    unchanged = f". No file read was seen to change {lists}; the rest of the program, and code outside those files,"
    if not all(held.issuperset(cause["rows"]) for cause in caveats):
        unchanged = "; the rest of the program"
    lines = [
        f"Caveats: {_plural(rows, 'row')} {states} change as read{unchanged} was not proven to leave {them} so "
        f"({_plural(len(caveats), 'cause')})."
    ]
    for cause in caveats[:MAX_CAUSE_LINES]:
        extra = []
        if cause["reasons"] > 1:
            extra.append(f"{cause['reasons'] - 1} similar")
        extra.append(f"{_plural(len(cause['rows']), 'row')}, {'/'.join(cause['sides'])}")
        lines.append(f"  - {cause['example']} [{'; '.join(extra)}]")
    if len(caveats) > MAX_CAUSE_LINES:
        lines.append(f"  - and {len(caveats) - MAX_CAUSE_LINES} more causes (see --json summary.caveats)")
    return lines


def _kinds_text(total: dict[str, int]) -> str:
    """The row counts by change, and how many of them carry caveats (#1147)."""

    kinds = ", ".join(f"{total[kind]} {kind.replace('_', ' ')}" for kind in _KINDS if total[kind])
    if total.get("with_caveats"):
        kinds += f"; {total['with_caveats']} of them stated with caveats"
    return kinds


def _findings_text(summary: dict[str, Any], names: Counter[str]) -> list[str]:
    """Every finding, with each caveat once between the stated and the withheld ones (#1147).

    What the change is leads, then each caveat on it once, then what was
    withheld. Findings arrive stated-first.
    """

    lines: list[str] = []
    stated = sum(1 for finding in summary["findings"] if _states_a_change(finding))
    for position, finding in enumerate(summary["findings"]):
        if position == stated:
            lines.extend(_caveat_lines(summary))
        lines.extend(
            finding_lines(finding, qualify=names[finding["agent"]] > 1, full=position < MAX_FINDINGS_FULL)
        )
    if stated == len(summary["findings"]):
        lines.extend(_caveat_lines(summary))
    return lines


def summary_lines(summary: dict[str, Any]) -> list[str]:
    """The text a reviewer reads first, from the ``summary`` block alone."""

    total = summary["counts"]
    lines: list[str] = []
    if total["total"]:
        kinds = _kinds_text(total)
        effects = _effects_line(summary["effects"])
        lines.append(
            f"Findings: {_plural(len(summary['findings']), 'changed agent')}, {_plural(total['total'], 'row')} ({kinds})"
            + (f"; {effects}" if effects else "")
            + "."
        )
    unclaimed = summary.get("read_same") or []
    # One agent name built in two files is qualified wherever it is printed.
    names = Counter([f["agent"] for f in summary["findings"]] + [item["agent"] for item in unclaimed])
    lines.extend(_findings_text(summary, names))
    if len(summary["findings"]) > MAX_FINDINGS_FULL:
        more = len(summary["findings"]) - MAX_FINDINGS_FULL
        lines.append(f"{_plural(more, 'more agent')}: tool lines and questions are in --json summary.findings.")
    if unclaimed:
        # Agents with no row: what reads the same on them is not a change,
        # and not established either (#1146).
        bindings = sum(item["count"] for item in unclaimed)
        lines.append(
            f"Read the same, not established: {_plural(bindings, 'binding')} on "
            f"{_plural(len(unclaimed), 'agent')} with no row."
        )
        for item in unclaimed[:MAX_FINDINGS_FULL]:
            name = item["agent"] + (f" ({item['agent_source']})" if names[item["agent"]] > 1 else "")
            lines.append("  " + _read_same_line(name, item))
        if len(unclaimed) > MAX_FINDINGS_FULL:
            more = len(unclaimed) - MAX_FINDINGS_FULL
            lines.append(f"  and {_plural(more, 'more agent')} (see --json summary.read_same)")
    causes = summary["causes"]
    if causes:
        unestablished = total["not_established"]
        lines.append(
            f"Not established: {_plural(unestablished, 'row')} "
            f"{'has' if unestablished == 1 else 'share'} {_plural(len(causes), 'cause')}."
        )
        for cause in causes[:MAX_CAUSE_LINES]:
            extra = []
            if cause["reasons"] > 1:
                extra.append(f"{cause['reasons'] - 1} similar")
            extra.append(f"{_plural(len(cause['rows']), 'row')}, {'/'.join(cause['sides'])}")
            lines.append(f"  - {cause['example']} [{'; '.join(extra)}]")
        if len(causes) > MAX_CAUSE_LINES:
            lines.append(f"  - and {len(causes) - MAX_CAUSE_LINES} more causes (see --json summary.causes)")
        lines.append(f"  Review: {summary['question']}")
    not_read = summary["not_read"]
    if not_read:
        owners = [item["agent"] or "no single agent" for item in not_read]
        limits = sum(item["count"] for item in not_read)
        lines.append(
            f"Also not read, and not tied to a row above: {_plural(limits, 'limit')} on {', '.join(owners[:4])}"
            + (f", and {len(owners) - 4} more" if len(owners) > 4 else "")
            + f"; first: {not_read[0]['first']}"
        )
    return lines
