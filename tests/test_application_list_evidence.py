"""Part 1's table of list changes, with the evidence search asked first (#1147, part 2).

``test_application_list_changes`` settles each shape from what the readers alone
leave it. Here the search has answered what it can before that: a row can reach
the settlement with no reason left, though ``main`` withholds it. It is still
withheld by any change its program may make, and a row ``main`` states is still
``main``'s to state. The one difference is the search's purpose: a row with
caveats loses those that were answered.

The tables are part 1's, for the SDK; what the two frameworks differ in here is
which caveats the search answers, so those are read for both.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_application_list_changes import (
    _ROOT,
    BOTH,
    CAVEATED,
    EDITS,
    EDITS_ELSEWHERE,
    FRAMEWORKS,
    MAIN_READS,
    SHARED,
    SHARED_EDITS,
    STATED,
    STATED_CHANGED,
    UNREAD,
    _change,
    _elsewhere,
    _scoped,
    _shared,
    _side,
    app,
    read,
)
from test_application_list_changes import _no_repository as _no_repository

from agents_shipgate.cli.application_diff import (
    Observations,
    _comparison_status,
    _weigh_evidence,
    compare,
)
from agents_shipgate.cli.application_evidence import EvidenceIndex, build_index
from agents_shipgate.cli.discovery.signals import _is_test_path
from agents_shipgate.inputs.agent_list_changes import HANDED_ON


def _search(tree: Path) -> EvidenceIndex:
    """The evidence search of one side: every Python file its tree holds, whatever its scope leaves unread."""

    files = {path.relative_to(tree).as_posix(): path.read_bytes() for path in tree.rglob("*.py") if not path.is_symlink()}

    def texts(pending):
        return {path: files[path].decode() for path, _, _ in pending if files[path].isascii()}

    return build_index([(path, path, len(data)) for path, data in files.items()], texts, is_test=_is_test_path)


def weighed(base: tuple[Observations, Path], head: tuple[Observations, Path]) -> tuple[dict[tuple[str, str], dict], str]:
    """The rows, and the comparison's status, once the evidence search is asked of each ``(side, its tree)``."""

    _weigh_evidence(*((side, tree / side.scope, lambda index=_search(tree): index) for side, tree in (base, head)))
    rows, read_same = compare(base[0], head[0])
    return {(row["agent"], row["tool"]): row for row in rows}, _comparison_status(base[0], head[0], read_same, rows)


def asked(tmp_path, base: dict[str, str], head: dict[str, str]) -> tuple[dict[tuple[str, str], dict], str]:
    return weighed(*((read(tmp_path, side, files), tmp_path / side) for side, files in (("base", base), ("head", head))))


def directions(framework: str, code: str, others: dict[str, str]) -> dict[str, tuple[dict[str, str], dict[str, str]]]:
    """`delete_record` taken out of the list, and its body changed, with `code` on the side it is listed on."""

    listed = {"app.py": app(framework, code), **others}
    return {
        "removed": (listed, {"app.py": app(framework, listed="read_record")}),
        "changed": (listed, {"app.py": app(framework, code, body='x + "!"'), **others}),
    }


#: A framework run beside the agent: `main` withholds every row of the agent for
#: it, and the search answers it.
RUN = "\n\n\ndef main():\n    Runner.run_sync(src, 'hi')\n"
#: One the search answers whole, by framework.
RUNS = {"adk": "def helper(agent, q):\n    return Runner.run(agent, q)\n\n\ndef main():\n    helper(src, 'hi')", "sdk": RUN}
#: The shapes of part 1's table whose caveats the search answers, by framework.
ANSWERED = {
    "adk": {"in src.tools", "sys.path", "run helper"},
    "sdk": {
        "in src.tools", "sys.path", "run", "run helper", "local handle", "a class's own list",
        "an attribute no list has", "a method",
    },
}


_EVERY_EDIT = {
    **{name: (code, {}) for name, code in EDITS.items()},
    **{f"{name}, elsewhere": (code, _elsewhere("sdk", others)) for name, (code, others) in EDITS_ELSEWHERE.items()},
}


@pytest.mark.parametrize("edit", sorted(_EVERY_EDIT))
def test_an_edit_still_withholds_rows_whose_doubts_were_answered(tmp_path, edit):
    code, others = _EVERY_EDIT[edit]
    for direction, sides in directions("sdk", code + RUN, others).items():
        found, status = asked(tmp_path / direction, *sides)
        row = found["src", "delete_record"]
        assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", direction, [])
        assert status == "partial"


@pytest.mark.parametrize("shape", sorted({**STATED, **STATED_CHANGED}))
def test_a_row_main_states_is_still_stated(tmp_path, shape):
    imports, code = {**STATED, **STATED_CHANGED}[shape]
    found, _ = asked(
        tmp_path,
        {"app.py": app("sdk", code, imports=imports)},
        {"app.py": app("sdk", code, imports=imports, body='x + "!"')},
    )
    row = found["src", "delete_record"]
    assert (row["change"], row["uncertainty"], row["caveats"]) == ("changed", {}, [])


@FRAMEWORKS
@pytest.mark.parametrize("shape", sorted(CAVEATED))
def test_a_row_only_1147_states_loses_the_caveats_the_search_answers(tmp_path, framework, shape):
    imports, code = CAVEATED[shape]
    found, status = asked(
        tmp_path,
        {"app.py": app(framework, code, imports=imports)},
        {"app.py": app(framework, code, imports=imports, body='x + "!"')},
    )
    row = found["src", "delete_record"]
    answered = shape in ANSWERED[framework]
    assert (row["change"], row["uncertainty"], bool(row["caveats"])) == ("changed", {}, not answered)
    assert status == ("compared" if answered else "partial")


def test_a_list_two_agents_hold(tmp_path):
    for form, (code, agents) in SHARED.items():
        found, _ = asked(
            tmp_path / form,
            {"app.py": _shared("sdk", code, "read_record")},
            {"app.py": _shared("sdk", code, "read_record, delete_record")},
        )
        assert {key: (row["change"], row["caveats"]) for key, row in found.items()} == {
            (agent, "delete_record"): ("added", []) for agent in agents
        }, form
    for edit, (code, others) in SHARED_EDITS.items():
        found, _ = asked(
            tmp_path / edit,
            {"app.py": _shared("sdk", code, BOTH), **others},
            {"app.py": _shared("sdk", _ROOT, "read_record")},
        )
        assert {row["change"] for key, row in found.items() if key != ("root", "read_record")} == {"not_established"}, edit


# -- what `main` states, and what the search answered ----------------------------

#: A list handed on, in a file nothing ties to the agent: the search raises
#: nothing for it, and only a row `main` withholds is withheld by it.
_LISTS = {"other.py": "def listed(thing):\n    return thing.tools\n"}


@FRAMEWORKS
def test_the_same_change_is_judged_by_who_states_the_row(tmp_path, framework):
    """No row has a reason left: that `main` withholds the second, for its run, is what tells it apart."""

    run, said = RUNS[framework], {}
    for name, code, others in (("main states", "", _LISTS), ("only #1147 states", run, _LISTS), ("nothing handed on", run, {})):
        for direction, sides in directions(framework, code, others).items():
            found, status = asked(tmp_path / name / direction, *sides)
            row = found["src", "delete_record"]
            said.setdefault(name, set()).add((row["change"] == direction, status, *(row["uncertainty"].get("base") or [])))
            assert row["caveats"] == []
    handed_on = "An object's tools are handed on at other.py:2, where they may be changed; it may be this agent."
    assert said == {
        "main states": {(True, "compared")},
        "only #1147 states": {(False, "partial", handed_on)},
        "nothing handed on": {(True, "compared")},
    }


#: What the evidence search cannot read either.
_UNSEARCHED = {"not parsed", "hidden, not parsed", "not decoded"}


@FRAMEWORKS
@pytest.mark.parametrize("side", ["base", "head"])
@pytest.mark.parametrize("why", sorted(UNREAD))
def test_a_side_not_all_read_withholds_a_row_whose_doubts_were_answered(tmp_path, framework, side, why):
    """The search reads the repository, and answers the run; what the scope left unread it does not stand in for."""

    *left, named = UNREAD[why]
    unread = f"Not read, so what it changes of this agent's lists is not seen: {named}."
    said = {}
    for name, code, extra in (("answered", RUNS[framework], ()), ("unread", RUNS[framework], left), ("main states", "", left)):
        sides = {}
        for each, body in (("base", "x"), ("head", 'x + "!"')):
            text = app(framework, code, body=body)
            sides[each] = _scoped(tmp_path / name, each, text, *(extra if each == side else ())), tmp_path / name / each
        found, status = weighed(sides["base"], sides["head"])
        row = found["src", "delete_record"]
        said[name] = row["change"], status, row["uncertainty"], row["caveats"]
    assert said["answered"] == ("changed", "compared", {}, [])
    change, status, uncertainty, caveats = said["unread"]
    assert (change, status, caveats) == ("not_established", "partial", [])
    # Nothing else withholds it, unless the search itself could not read the file and answered nothing.
    assert uncertainty[side][-1] == unread and (uncertainty == {side: [unread]}) is (why not in _UNSEARCHED)
    if why in MAIN_READS:
        assert (said["main states"][0], said["main states"][2:]) == ("changed", ({}, []))


@pytest.mark.parametrize(
    ("helper", "status"),
    [
        ("def drop(agent):\n    agent.tools.pop(0)\n", "partial"),
        ("from app import src\n\n\ndef drop():\n    strip(src.tools)\n", "partial"),
        ("def drop(agent):\n    print(agent.tools)\n", "compared"),
    ],
    ids=["a write", "handed on", "a read"],
)
def test_an_agent_with_no_row_is_doubted_where_its_list_may_be_changed(tmp_path, helper, status):
    """The stop was answered, and no row asks: only the search's own doubt says the list may not be what was read."""

    runs = app("sdk", RUN)
    found, said = asked(tmp_path, {"app.py": runs, "helpers.py": helper}, {"app.py": runs, "helpers.py": "def drop(agent):\n    pass\n"})
    assert (found, said) == ({}, status)


@pytest.mark.parametrize("side", ["base", "head"])
@pytest.mark.parametrize("answered", [False, True])
@pytest.mark.parametrize(
    ("change", "stated_by_main", "only_1147"),
    [
        (_change(), True, True),
        (_change(HANDED_ON), False, True),
        (_change(names=()), False, True),
        (_change(names=("b",)), False, False),
        (None, False, False),
    ],
)
def test_an_answered_doubt_is_judged_as_one_that_stayed(change, stated_by_main, only_1147, answered, side):
    sides = {"base": _side("a" * 64, doubt=False), "head": _side("b" * 64, doubt=False)}
    if answered:
        # What `_settle_answered` leaves: the reader's gap, answered.
        sides[side].answered = _side("a" * 64, doubt=True).coverage_gaps
    if change is not None:
        sides[side].changes["app.py"] = [change]
    [row], read_same = compare(sides["base"], sides["head"])
    withheld = only_1147 if answered else stated_by_main
    assert (row["change"] == "not_established", row["caveats"]) == (withheld, [])
    # A row withheld with no gap left on either side is still no complete answer.
    assert _comparison_status(sides["base"], sides["head"], read_same, [row]) == ("partial" if withheld else "compared")


@pytest.mark.parametrize("missing", ["base", "head"])
@pytest.mark.parametrize("answered", [False, True])
def test_an_answered_doubt_about_the_side_that_does_not_show_the_binding(missing, answered):
    """A tool added or removed: `main` withholds it for what may hold it unread at the other side."""

    sides = {"base": _side("a" * 64, doubt=False), "head": _side("a" * 64, doubt=False)}
    del sides[missing].bindings["app.py", "a", "t"]
    sides["base"].changes["other.py"] = [_change(HANDED_ON, names=())]
    if answered:
        sides[missing].gap("a reader's doubt", source="app.py", agent="a")
        sides[missing].answered, sides[missing].coverage_gaps = sides[missing].coverage_gaps, []
    [row], _ = compare(sides["base"], sides["head"])
    assert (row["change"] == "not_established") is answered


_WRITTEN = "Other code may change what 'a' holds at run time: main.py:3 changes x.tools; whether it reaches this agent is not established."


@pytest.mark.parametrize("doubt", [False, True])
def test_a_reason_the_search_raised_is_no_doubt_about_what_main_states(doubt):
    sides = {"base": _side("a" * 64, doubt=doubt), "head": _side("b" * 64, doubt=doubt)}
    for side in sides.values():
        side.gap(_WRITTEN, source="app.py", agent="a", tool="t")
        side.raised.add(_WRITTEN)
    [row], _ = compare(sides["base"], sides["head"])
    assert row["change"] == "changed"
    assert any(caveat["reason"] == _WRITTEN for caveat in row["caveats"]) is doubt
