"""#1148: a call of a builder outside the derived scope builds another agent of the name.

When a builder's parameters supply an agent's lists, every call of it builds
its own agent under the name the construction gives. A scope derived from the
change (``svc``) reads the calls inside it; one above it (``main.py``) builds
an agent of that name with lists the comparison never read. The benchmark's
first rule is that ``compared`` is never answered while a binding is
unobservable, so:

- a call in a file the comparison does not read, by any route the search
  cannot rule out, is a caller census the comparison did not establish: the
  answer is ``partial`` and every row of the agent carries it as a caveat that
  names the place. The comparison reads only the ``.py`` files its caller
  census walks inside its scope, so that is a Python file outside it or under
  a directory the census skips and, at any scope, the root included, a
  ``.pyw`` file, a script without an extension, a notebook or a config file.
  Test code is no caller, but the census reads ``test.py`` and ``tests.py``,
  so inside the scope they are;
- a search that did not finish is the same caveat, naming why;
- every row of such an agent, and its review question, names the call that
  built the agent it is about (``svc/default_agent.py:3``);
- with no call outside the scope, the removal is established.
"""

from __future__ import annotations

import gc
import json
import time
import weakref

import pytest
from test_application_diff import commit, run
from test_application_diff import repo as repo
from test_application_evidence import _steps
from test_application_list_changes import _change, _side
from typer.testing import CliRunner

from agents_shipgate.cli import application_diff, application_evidence
from agents_shipgate.cli.application_caveats import ELSEWHERE, reason_class
from agents_shipgate.cli.application_diff import _comparison_status, compare
from agents_shipgate.cli.application_evidence import _importable_link, build_index
from agents_shipgate.cli.application_summary import _caveat_lines
from agents_shipgate.cli.application_uses import _importable
from agents_shipgate.cli.main import app
from agents_shipgate.core.domain import DOUBT_CONSTRUCTION
from agents_shipgate.inputs.agent_list_changes import HANDED_ON
from agents_shipgate.inputs.google_adk import load_google_adk_artifacts
from agents_shipgate.inputs.object_tools import reading_object_bindings
from agents_shipgate.schemas.manifest import ToolSourceConfig

SDK_BUILDERS = '''from agents import Agent, function_tool

@function_tool
def read_record(record_id: str) -> str:
    """Read a record."""
    return record_id

@function_tool
def delete_record(record_id: str) -> str:
    """Delete a record."""
    return record_id

def build(tools):
    return Agent(name="records", instructions="Manage records.", tools=tools)
'''
ADK_BUILDERS = '''from google.adk.agents import LlmAgent

def read_record(record_id: str) -> str:
    """Read a record."""
    return record_id

def delete_record(record_id: str) -> str:
    """Delete a record."""
    return record_id

def build(tools):
    return LlmAgent(name="records", model="gemini-2.0-flash", instruction="Manage records.", tools=tools)
'''
BUILDERS = {"sdk": SDK_BUILDERS, "adk": ADK_BUILDERS}
#: The issue's unchanged caller, at the repository root.
MAIN = """from svc.builders import build, delete_record, read_record

privileged_agent = build([read_record, delete_record])
"""
BEFORE = """from svc.builders import build, delete_record, read_record

default_agent = build([read_record, delete_record])
"""
AFTER = """from svc.builders import build, read_record

default_agent = build([read_record])
"""


def _base(framework: str, **extra: str | None) -> dict[str, str | None]:
    files: dict[str, str | None] = {
        "svc/__init__.py": "",
        "svc/builders.py": BUILDERS[framework],
        "svc/default_agent.py": BEFORE,
    }
    files.update(extra)
    return files


def _text(repo, base: str, head: str, *args: str) -> str:
    result = CliRunner().invoke(
        app, ["diff", "--application", "--workspace", str(repo), "--base", base, "--head", head, *args]
    )
    assert result.exit_code == 0, result.output
    return result.output


def _removed(payload: dict) -> dict:
    (row,) = [row for row in payload["rows"] if row["tool"] == "delete_record"]
    return row


def _caveat_places(row: dict) -> set[str]:
    return {caveat["at"] for caveat in row["caveats"]}


# -- the issue's four files --------------------------------------------------


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_a_caller_above_the_derived_scope_keeps_the_removal_from_being_compared(repo, framework):
    base = commit(repo, _base(framework, **{"main.py": MAIN}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["scope_selection"]["scopes"] == ["svc"]
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    # Stated about the call that built the agent read, with the unread call
    # above the scope as its caveat, on both sides.
    assert row["change"] == "removed"
    assert {caveat["side"] for caveat in row["caveats"]} == {"base", "head"}
    assert _caveat_places(row) == {"main.py:3"}
    for caveat in row["caveats"]:
        assert "the repository's main.py:3 calls build" in caveat["reason"]
        assert reason_class(caveat["reason"]) == ELSEWHERE
    assert row["before"]["call_sites"] == ["svc/default_agent.py:3"]
    assert "records, as built by the call at svc/default_agent.py:3," in row["review_question"]
    (finding,) = result["summary"]["findings"]
    assert finding["status"] == "partial"
    assert [question["question"] for question in finding["questions"]] == [
        "Is it intended that records, as built by the call at svc/default_agent.py:3, no longer holds delete_record?"
    ]
    text = _text(repo, base, head)
    assert text.startswith("Application comparison: partial")
    assert "the repository's main.py:3 calls build" in text
    assert "built by the call at svc/default_agent.py:3" in text
    assert "Is it intended that records, as built by the call at svc/default_agent.py:3," in text


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_with_no_caller_outside_the_scope_the_removal_is_established_about_its_call(repo, framework):
    base = commit(repo, _base(framework))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "compared"
    row = _removed(result)
    assert row["change"] == "removed"
    assert row["caveats"] == []
    assert row["uncertainty"] == {}
    assert row["before"]["call_sites"] == ["svc/default_agent.py:3"]
    assert result["summary"]["findings"][0]["questions"][0]["question"] == (
        "Is it intended that records, as built by the call at svc/default_agent.py:3, no longer holds delete_record?"
    )


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_a_caller_inside_the_scope_stays_partial_and_is_no_outside_caller(repo, framework):
    base = commit(repo, _base(framework, **{"svc/main.py": MAIN}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    # Both calls are read: the agent is built twice, so no row is stated.
    assert [row for row in result["rows"] if row["change"] != "not_established"] == []
    assert any("more than once" in reason for reason in result["head"]["limits"])
    assert not any("the comparison does not read" in reason for reason in result["head"]["limits"])
    # The search names no outside caller, since the only other call is read;
    # from a narrower scope, both calls are outside it.
    index = _index(repo, head)
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], None)
    assert [item.place for item in index.outside_callers([("svc/builders.py", "build")], "svc/sub")[0]] == [
        "svc/default_agent.py:3",
        "svc/main.py:3",
    ]


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_the_repository_root_reads_every_call_and_an_explicit_scope_names_the_one_above(repo, framework):
    base = commit(repo, _base(framework, **{"main.py": MAIN}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    whole = run(repo, base, head, "--scope", ".")
    assert whole["comparison_status"] == "partial"
    assert [row for row in whole["rows"] if row["change"] != "not_established"] == []
    assert not any("the comparison does not read" in limit for limit in whole["head"]["limits"])
    explicit = run(repo, base, head, "--scope", "svc")
    assert explicit["comparison_status"] == "partial"
    assert _caveat_places(_removed(explicit)) == {"main.py:3"}


@pytest.mark.parametrize("side", ["base", "head"])
def test_a_caller_on_one_side_is_that_sides_caveat(repo, side):
    here = {"main.py": MAIN}
    base = commit(repo, _base("sdk", **(here if side == "base" else {})))
    head = commit(repo, {"svc/default_agent.py": AFTER, **(here if side == "head" else {"main.py": None})})
    result = run(repo, base, head, "--scope", "svc")
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert row["change"] == "removed"
    assert [(caveat["side"], caveat["at"]) for caveat in row["caveats"]] == [(side, "main.py:3")]


def test_a_test_that_calls_the_builder_is_not_a_caller(repo):
    # Test code is not the application (#876): it neither establishes nor
    # doubts an agent.
    base = commit(repo, _base("sdk", **{"tests/test_records.py": MAIN}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "compared"
    assert _removed(result)["before"]["call_sites"] == ["svc/default_agent.py:3"]


#: Nothing in the list its caller in the scope hands over.
EMPTY = "from svc.builders import build\n\ndefault_agent = build([])\n"


@pytest.mark.parametrize("framework", ["sdk", "adk"])
@pytest.mark.parametrize("side", ["base", "head", "both"])
def test_an_agent_whose_caller_hands_it_nothing_has_other_callers(repo, framework, side):
    """The ADK reader observed no binding of it, so its builder's other callers were not searched for."""

    notebook = {"demo.ipynb": _notebook("from svc.builders import build, read_record\nbuild([read_record])")}
    before = EMPTY if side in {"base", "both"} else AFTER
    after = EMPTY if side in {"head", "both"} else AFTER
    base = commit(repo, _base(framework, **{"svc/default_agent.py": before}, **(notebook if side == "base" else {})))
    head = commit(
        repo, {"svc/default_agent.py": after + "\n# changed\n", "demo.ipynb": None if side == "base" else notebook["demo.ipynb"]}
    )
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    if side != "both":
        (row,) = result["rows"]
        assert (row["tool"], row["change"]) == ("read_record", "added" if side == "base" else "removed")
        assert [(caveat["side"], caveat["at"]) for caveat in row["caveats"]] == [(side, "demo.ipynb:1")]


def test_only_the_comparison_is_told_of_an_adk_agent_that_binds_nothing(tmp_path):
    files = {"svc/__init__.py": "", "svc/builders.py": ADK_BUILDERS, "svc/default_agent.py": EMPTY}
    for name, source in files.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(source)
    sources = [ToolSourceConfig(id="adk", type="google_adk", path="svc/builders.py")]

    def read() -> list[tuple[str, list[str]]]:
        loaded, _artifacts = load_google_adk_artifacts(None, tmp_path, sources=sources)
        return [(observed.agent, observed.tool_names) for item in loaded for observed in item.binding_observations]

    assert read() == []  # What `scan` reads.
    with reading_object_bindings(lambda path: False):
        assert read() == [("records", [])]


# -- beside what the readers doubt, and what may change the agent's lists ------


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_an_unread_call_does_not_withhold_the_row_main_states(repo, framework):
    """Some object's tools are changed in the scope: ``main`` states the row, so the call is only its caveat (#1249)."""

    base = commit(
        repo, _base(framework, **{"main.py": MAIN, "svc/util.py": "def prune(thing, gone):\n    thing.tools.remove(gone)\n"})
    )
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert (row["change"], row["uncertainty"]) == ("removed", {})
    assert {(caveat["side"], caveat["at"]) for caveat in row["caveats"]} == {("base", "main.py:3"), ("head", "main.py:3")}
    # The answer does not say no file read changes such a list.
    assert "Caveats: 1 row states its change as read; the rest of the program was not proven to leave it so (1 cause).\n" in (
        _text(repo, base, head)
    )


#: An agent whose doubt, the run beside it, the evidence search answers. The run's
#: result is read, not handed on: #1250's round 12 does not follow a returned
#: ``RunResult`` (it holds the agent), so ``return await Runner.run(...)`` is a doubt.
SUPPORT = '''from agents import Agent, Runner, function_tool

@function_tool
def lookup_order(order_id: str) -> str:
    """Look up an order."""
    return order_id

@function_tool
def issue_refund(order_id: str) -> str:
    """Refund an order."""
    return order_id

support_agent = Agent(name="support_agent", instructions="Help.", tools=[lookup_order])


async def main(question):
    result = await Runner.run(support_agent, question)
    return result.final_output
'''


@pytest.mark.parametrize("caller", [{}, {"main.py": MAIN}], ids=["no_caller", "a_caller"])
def test_an_unread_call_leaves_another_agents_doubt_answered(repo, caller):
    base = commit(repo, _base("sdk", **{"svc/support.py": SUPPORT}, **caller))
    head = commit(
        repo, {"svc/default_agent.py": AFTER, "svc/support.py": SUPPORT.replace("[lookup_order]", "[lookup_order, issue_refund]")}
    )
    rows = {row["tool"]: (row["change"], bool(row["caveats"])) for row in run(repo, base, head)["rows"]}
    assert rows == {"delete_record": ("removed", bool(caller)), "issue_refund": ("added", False)}


_CALLED = (
    "OpenAI Agents SDK agent 'a': its constructor caller census is not established: a call of its builder `build` "
    "(app.py:2) in a file the comparison does not read may build another agent named 'a': the repository's main.py:3 calls build."
)
_WRITTEN = "Other code may change what 'a' holds at run time: main.py:3 changes x.tools; whether it reaches this agent is not established."


@pytest.mark.parametrize("row", ["changed", "added", "removed"])
@pytest.mark.parametrize("called", ["base", "head"])
@pytest.mark.parametrize("doubt", ["none", "left", "answered"])
@pytest.mark.parametrize(
    ("change", "stated_by_main", "only_1147"),
    [
        (_change(), True, True),
        (_change(HANDED_ON), False, True),
        (_change(names=()), False, True),
        # A part of the scope not read, which may change the list.
        ("unread", False, True),
        (None, False, False),
    ],
)
def test_an_unread_call_is_no_doubt_a_reader_left(change, stated_by_main, only_1147, doubt, called, row):
    """Which list change withholds a row is what it is without the call; the row names the call either way."""

    sides = {"base": _side("a" * 64, doubt=False), "head": _side("b" * 64, doubt=False)}
    for side in sides.values():
        # What the evidence search raised is no reason on a row main states.
        side.gap(_WRITTEN, source="app.py", agent="a", tool="t")
        side.raised[_WRITTEN] = frozenset({"tools"})
    if doubt != "none":
        left = _side("a" * 64, doubt=True).coverage_gaps
        sides[called].answered += left if doubt == "answered" else []
        sides[called].coverage_gaps += left if doubt == "left" else []
    for tool in (None, "t"):
        # As `_outside_callers` records it: after the evidence is weighed.
        sides[called].gap(_CALLED, source="app.py", agent="a", tool=tool, doubts=(DOUBT_CONSTRUCTION,))
    sides[called].outside_calls[_CALLED] = "main.py:3"
    if change == "unread":
        sides[called].unread = ["zz.py"]
    elif change is not None:
        sides[called].changes["app.py"] = [change]
    if row != "changed":
        del sides["base" if row == "added" else "head"].bindings["app.py", "a", "t"]
    [found], read_same = compare(sides["base"], sides["head"])
    withheld = stated_by_main if doubt == "none" else only_1147
    assert found["change"] == ("not_established" if withheld else row)
    said = {caveat["reason"] for caveat in found["caveats"]} | set().union(*found["uncertainty"].values())
    assert _CALLED in said
    assert (_WRITTEN in said) is (doubt != "none")
    assert any(reason.endswith("is not seen: zz.py.") for reason in said) is (change == "unread" and withheld)
    assert _comparison_status(sides["base"], sides["head"], read_same, [found]) == "partial"


@pytest.mark.parametrize(
    ("part", "args", "change"),
    [
        # What `main` states, and what it withholds, with that part not read.
        ({"svc/build/zz.py": "X = 1\n"}, (), "removed"),
        ({"svc/zz.py": "X = 1\n"}, ("--max-python-files", "3"), "not_established"),
    ],
    ids=["in_a_directory_discovery_skips", "past_the_cap"],
)
def test_a_part_of_the_scope_not_read_leaves_the_call_said(repo, part, args, change):
    base = commit(repo, _base("sdk", **{"main.py": MAIN}, **part))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head, *args)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert row["change"] == change
    reasons = {"base": set(), "head": set(), **row["uncertainty"]}
    for caveat in row["caveats"]:
        reasons[caveat["side"]] |= {caveat["reason"]}
    assert all(any("the repository's main.py:3 calls build" in reason for reason in said) for said in reasons.values())


def test_a_file_the_caller_search_reads_is_not_read_for_what_it_does_to_a_list(repo, monkeypatch):
    """The two ask different questions of different files (#1249): a search for calls reads no list change."""

    sides = []
    compared = application_diff.compare
    monkeypatch.setattr(application_diff, "compare", lambda base, head, **rest: sides.extend((base, head)) or compared(base, head, **rest))
    unread = {".app/zz.py": MAIN + "def f(:\n", "build/zz.py": MAIN}
    base = commit(repo, _base("sdk", **{f"svc/{path}": source for path, source in unread.items()}, **{"svc/zz.pyw": MAIN}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    assert run(repo, base, head)["comparison_status"] == "partial"
    assert len(sides) == 2
    for side in sides:
        assert side.outside_calls
        assert side.unread == sorted(unread)
        assert side.changes.keys().isdisjoint([*unread, "zz.pyw"])


_CENSUS = "the constructor caller census is not established: app.py:40"


@pytest.mark.parametrize(
    ("causes", "read"),
    [
        ({_CENSUS: [0, 1]}, True),
        ({_CENSUS: [0, 1], _CALLED: [1]}, True),
        ({_CENSUS: [0], _CALLED: [1]}, False),
        ({_CALLED: [0, 1]}, False),
    ],
)
def test_the_caveats_say_no_file_changes_a_list_only_of_rows_held_to_it(causes, read):
    caveats = [{"example": reason, "reasons": 1, "rows": rows, "sides": ["head"]} for reason, rows in causes.items()]
    line = _caveat_lines({"counts": {"with_caveats": 2}, "caveats": caveats})[0]
    assert ("No file read was seen to change the lists" in line) is read


# -- the benchmark's rule: no `compared` while a caller is unread --------------

#: Every route by which code outside the scope may call the builder, each
#: with the line the caveat names.
ROUTES = {
    "a_direct_call": (MAIN, "main.py:3"),
    "an_alias": ("from svc.builders import build\nb = build\nagent = b([])\n", "main.py:2"),
    "an_aliased_import_used_in_a_function": (
        "from svc.builders import build as make\n\n\ndef run():\n    return make([])\n",
        "main.py:5",
    ),
    "an_attribute": ("import svc.builders\n\nagent = svc.builders.build([])\n", "main.py:3"),
    "a_module_alias": ("from svc import builders as b\n\nagent = b.build([])\n", "main.py:3"),
    "a_relative_module": ("from .svc import builders\n\nagent = builders.build([])\n", "main.py:3"),
    "getattr_on_the_module": (
        "from svc import builders\n\nagent = getattr(builders, 'build')([])\n",
        "main.py:3",
    ),
    "the_module_dict": ("import svc.builders as b\n\nagent = b.__dict__['build']([])\n", "main.py:3"),
    "a_star_import": ("from svc.builders import *\n\nagent = build([])\n", "main.py:1"),
    "a_literal_import_module": (
        "import importlib\n\nagent = importlib.import_module('svc.builders').build([])\n",
        "main.py:3",
    ),
    "a_computed_import_module": (
        "import importlib\nimport sys\n\nmodule = importlib.import_module(sys.argv[1])\nagent = module.build([])\n",
        "main.py:4",
    ),
    "a_computed_import_handed_on": (
        "import importlib\n\n\ndef load(name):\n    return importlib.import_module(name)\n",
        "main.py:5",
    ),
    "dunder_import": ("agent = __import__('svc.builders').builders.build([])\n", "main.py:1"),
    "a_sys_modules_lookup": (
        "import sys\nimport svc.builders  # noqa\n\nagent = sys.modules['svc.builders'].build([])\n",
        "main.py:4",
    ),
    "a_computed_sys_modules_lookup": (
        "import sys\n\nagent = getattr(sys.modules[sys.argv[1]], sys.argv[2])([])\n",
        "main.py:3",
    ),
    "exec": ("exec(open('cmd.txt').read())\n", "main.py:1"),
    "eval_of_a_literal_naming_it": ("agent = eval('__import__(\"builders\")')\n", "main.py:1"),
    # A module's bare name is no spelling a string is read for (a lone word),
    # but a loader handed it loads it.
    "a_literal_import_by_the_module_s_own_name": (
        "import importlib\n\nagent = importlib.import_module('builders').build([])\n",
        "main.py:3",
    ),
    "a_sys_modules_lookup_by_the_module_s_own_name": (
        "import sys\n\nagent = sys.modules['builders'].build([])\n",
        "main.py:3",
    ),
    "a_string_entry_point": (
        "from pkgutil import resolve_name\n\nfactory = resolve_name('svc.builders:build')\n",
        "main.py:3",
    ),
    "a_string_naming_it": (
        "import plugin_host\n\nplugin_host.start(entry='svc.builders:build')\n",
        "main.py:3",
    ),
    "a_frame_s_globals": ("import sys\n\n\ndef grab():\n    return sys._getframe(1).f_globals\n", "main.py:5"),
    "its_own_namespace": (
        "from svc.builders import build  # noqa\n\nagent = globals()['bu' + 'ild']([])\n",
        "main.py:3",
    ),
    "its_own_module_entry": (
        "import sys\nfrom svc.builders import build  # noqa\n\nagent = getattr(sys.modules[__name__], 'bu' + 'ild')([])\n",
        "main.py:4",
    ),
    "a_loader_under_another_name": (
        "import sys\nfrom importlib import import_module as load\n\nagent = load(sys.argv[1]).build([])\n",
        "main.py:4",
    ),
    "a_loader_held_as_a_value": (
        "import importlib\nimport sys\n\nload = importlib.import_module\nagent = load(sys.argv[1]).build([])\n",
        "main.py:4",
    ),
    "a_loader_looked_up_by_name": (
        "import importlib\nimport sys\n\nagent = getattr(importlib, sys.argv[1])(sys.argv[2]).build([])\n",
        "main.py:4",
    ),
    # #1148 review: whatever reads a string that spells the builder's module
    # (pydoc, Django's import_string, kombu's symbol_by_name, an entry point).
    "pydoc_locate_of_the_module": (
        "import pydoc\n\nagent = pydoc.locate('svc.builders').build([])\n",
        "main.py:3",
    ),
    "pydoc_locate_of_the_builder": ("import pydoc\n\nagent = pydoc.locate('svc.builders.build')([])\n", "main.py:3"),
    "pydoc_locate_of_a_computed_name": (
        "import pydoc\nimport sys\n\nagent = pydoc.locate(sys.argv[1])([])\n",
        "main.py:4",
    ),
    "an_f_string_for_any_loader": (
        "from django.utils.module_loading import import_string\n\nNAME = 'build'\n"
        "agent = import_string(f'svc.builders.{NAME}')([])\n",
        "main.py:4",
    ),
    "pieces_joined_for_any_loader": (
        "from kombu.utils.imports import symbol_by_name\n\nMOD = 'svc.builders'\n"
        "agent = symbol_by_name(MOD + ':build')([])\n",
        "main.py:3",
    ),
    "a_package_installed_under_another_prefix": (
        "from mypkg.svc.builders import build\n\nagent = build([])\n",
        "main.py:3",
    ),
    "a_remapped_module_import": ("import mypkg.svc.builders\n\nagent = mypkg.svc.builders.build([])\n", "main.py:3"),
    "a_remapped_module_looked_up": (
        "import mypkg.svc.builders\n\nagent = getattr(mypkg.svc.builders, 'build')([])\n",
        "main.py:3",
    ),
    "a_package_and_a_computed_rest": (
        "import sys\nfrom registry import load\n\nagent = load(f'svc.{sys.argv[1]}')([])\n",
        "main.py:4",
    ),
    "the_builder_through_its_module_however_reached": (
        "import registry\n\nagent = registry.lookup('svc').builders.build([])\n",
        "main.py:3",
    ),
    # #1148 review round 2: the end of a module's path appended to a package
    # computed elsewhere, however the string is built.
    "a_module_tail_appended": (
        "from werkzeug.utils import import_string\n\nPKG = 'svc'\nagent = import_string(PKG + '.builders').build([])\n",
        "main.py:4",
    ),
    "a_module_tail_in_an_f_string": (
        "from werkzeug.utils import import_string\n\nPKG = 'svc'\nagent = import_string(f'{PKG}.builders').build([])\n",
        "main.py:4",
    ),
    "a_module_tail_in_a_format_template": (
        "from werkzeug.utils import import_string\n\nPKG = 'svc'\n"
        "agent = import_string('{}.builders'.format(PKG)).build([])\n",
        "main.py:4",
    ),
    "a_module_tail_in_a_percent_template": (
        "from werkzeug.utils import import_string\n\nPKG = 'svc'\nagent = import_string('%s.builders' % PKG).build([])\n",
        "main.py:4",
    ),
    "a_module_tail_loaded_then_used": (
        "from werkzeug.utils import import_string\n\nPKG = 'svc'\nmod = import_string(PKG + '.builders')\n"
        "agent = mod.build([])\n",
        "main.py:4",
    ),
    "a_file_tail_appended": (
        "import sys\nfrom tools import run_file\n\nns = run_file(sys.argv[1] + '/builders.py')\n",
        "main.py:4",
    ),
}


def test_a_module_name_kept_in_another_file_is_a_caller(repo):
    # The name lives in settings.py; main.py appends ``.build`` to it.
    base = commit(
        repo,
        _base(
            "sdk",
            **{
                "settings.py": "import os\nFACTORY = os.environ.get('FACTORY', 'svc.builders')\n",
                "main.py": "from django.utils.module_loading import import_string\nimport settings\n\n"
                "agent = import_string(settings.FACTORY + '.build')([])\n",
            },
        ),
    )
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    (reason,) = {caveat["reason"] for caveat in _removed(result)["caveats"]}
    assert "the repository's main.py:4 names '.build' in a string" in reason
    assert "the repository's settings.py:2 names 'svc.builders' in a string" in reason


def test_an_entry_point_in_a_config_file_is_a_caller(repo):
    pyproject = (
        "[project]\nname = 'x'\nversion = '0'\n"
        "[project.entry-points.'x.agents']\nrecords = 'svc.builders:build'\n"
    )
    loader = (
        "from importlib.metadata import entry_points\n\n"
        "for ep in entry_points(group='x.agents'):\n    agent = ep.load()([])\n"
    )
    base = commit(repo, _base("sdk", **{"pyproject.toml": pyproject, "main.py": loader}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    assert _caveat_places(_removed(result)) == {"pyproject.toml:5"}


def test_a_config_file_that_names_no_builder_is_not_a_caller(repo):
    pyproject = (
        "[project]\nname = 'svc'\nversion = '0'\n[tool.setuptools]\npackages = ['svc', 'svc.config']\n"
        "[tool.app]\nserve = 'svc.default_agent:app'\nhome = 'https://example.com/svc/builders'\n"
        "[tool.coverage.run]\ninclude = ['svc/builders.py']\n"
    )
    base = commit(repo, _base("sdk", **{"pyproject.toml": pyproject, "svc/config.py": "VALUE = 1\n"}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    assert run(repo, base, head)["comparison_status"] == "compared"


#: A config file, and the line that may name a builder for code to call.
CONFIGS = {
    # A module that is only run or configured. docker-compose's own build key
    # builds an image (its value a context's path, or a block with one).
    "a_module_compose_runs": ("docker-compose.yml", "services:\n  app:\n    build: .\n    command: python -m svc.default_agent\n", None),
    "a_module_compose_builds_a_context": ("compose.yaml", "services:\n  app:\n    build:\n      context: ./svc\n    command: python -m svc.builders\n", None),
    "a_module_compose_builds_a_dockerfile": ("docker-compose.prod.yml", "services:\n  app:\n    build:\n      args:\n        X: 1\n      dockerfile: Dockerfile\n    command: python -m svc.builders\n", None),
    "a_module_a_workflow_runs": (".github/workflows/ci.yml", "jobs:\n  test:\n    steps:\n      - run: python -m svc.default_agent\n", None),
    # A workflow's job id names a job (#1148 review round 9), and so does a
    # compose service's build context named as a bare directory.
    "a_module_a_build_job_runs": (
        ".github/workflows/ci.yml",
        "on: push\njobs:\n  lint:\n    steps:\n      - run: ruff\n  build:  # the package\n    steps:\n      - run: python -m svc.default_agent\n",
        None,
    ),
    "a_module_compose_builds_a_directory": (
        "docker-compose.yml",
        "services:\n  app:\n    image: x\n    build: backend/api\n    command: python -m svc.builders\n",
        None,
    ),
    "a_module_mypy_is_told_of": ("pyproject.toml", '[[tool.mypy.overrides]]\nmodule = "svc.builders"\nignore_errors = true\n', None),
    "a_logger": ("logging.yaml", "loggers:\n  svc.default_agent:\n    level: DEBUG\n", None),
    "a_contract": ("contracts.ini", "[importlinter:contract:1]\nsource_modules =\n  svc.default_agent\n", None),
    "another_name_of_it": ("app.yaml", "serve: svc.default_agent:app\nrun: svc.builders.read_record\n", None),
    # A builder, or a module and a builder's name beside it, as a key too
    # (#1148 review round 8): only docker-compose's own build key is set aside.
    "a_key_of_the_builder_s_name": ("app.toml", "run = 'svc.builders'\nbuild = 'make'\n\"build\" = 1\n", 1),
    "a_build_key_in_a_workflow_s_job": (
        ".github/workflows/ci.yml",
        "jobs:\n  test:\n    with:\n      build:\n        tools: [read_record]\n    steps:\n      - run: python -m svc.default_agent\n",
        7,
    ),
    "a_build_job_s_value": (".github/workflows/ci.yml", "jobs:\n  build: svc.builders\n", 2),
    "a_build_job_outside_workflows": ("ci/ci.yml", "jobs:\n  build:\n    steps:\n      - run: python -m svc.default_agent\n", 4),
    "a_build_job_another_needs": (
        ".github/workflows/ci.yml",
        "jobs:\n  test:\n    needs: build\n    steps:\n      - run: python -m svc.default_agent\n",
        5,
    ),
    "a_directory_build_outside_services": ("docker-compose.yml", "x-agents:\n  app:\n    build: records\n    module: svc.builders\n", 4),
    "a_directory_build_under_a_service_s_key": (
        "docker-compose.yml",
        "services:\n  app:\n    deploy:\n      build: records\n    command: python -m svc.builders\n",
        5,
    ),
    "a_directory_build_outside_compose": ("agents.yml", "services:\n  app:\n    build: records\n    module: svc.builders\n", 4),
    "an_ini_section": ("agents.ini", "[records]\nmodule = svc.builders\nbuild = read_record,delete_record\n", 2),
    "a_toml_inline_table": ("agents.toml", '[agents.records]\nmodule = "svc.builders"\nbuild = { tools = ["read_record", "delete_record"] }\n', 2),
    "a_yaml_list_under_the_key": ("agents.yml", "records:\n  module: svc.builders\n  build:\n    - read_record\n    - delete_record\n", 2),
    "a_module_keying_the_builder": ("agents.yaml", "svc.builders:\n  build: [read_record, delete_record]\n", 1),
    "a_module_and_a_builder_block": ("agents.yaml", "module: svc.builders\nbuild:\n  tools: [read_record, delete_record]\n", 1),
    "a_compose_file_s_other_build": ("docker-compose.yml", "x-agents:\n  module: svc.builders\n  build: [read_record]\n", 2),
    "a_compose_build_block_with_no_context": ("compose.yml", "x:\n  module: svc.builders\n  build:\n    tools: [read_record]\n", 2),
    "an_entry_point": ("app.toml", "x = 1\nrecords = 'svc.builders:build'\n", 2),
    "a_re_exporter_s": ("app.yaml", "run: svc.default_agent.build\n", 1),
    "a_builder_below_a_module": ("app.yaml", "run: python -m svc.default_agent\nmake: svc.builders:build\n", 2),
    "a_module_and_a_name": ("app.yaml", "module: svc.builders\nfactory: build\n", 1),
    "a_module_and_a_list_of_names": ("app.yaml", "module: svc.builders\nnames:\n  - build\n", 1),
    "a_module_and_a_name_in_quotes": ("app.toml", "name = 'build'\nmodule = 'svc.builders'\n", 2),
    "a_name_that_keys_its_module": ("app.yaml", "factories:\n  build: svc.builders\n", 2),
}


@pytest.mark.parametrize("scope", ["svc", "."])
@pytest.mark.parametrize("case", sorted(CONFIGS))
def test_a_config_file_is_a_caller_where_it_names_a_builder(repo, case, scope):
    name, config, line = CONFIGS[case]
    base = commit(repo, _base("sdk", **{name: config}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head, "--scope", scope)
    assert result["comparison_status"] == ("compared" if line is None else "partial")
    assert _caveat_places(_removed(result)) == (set() if line is None else {f"{name}:{line}"})


#: #1148 review round 9: the smallest configs that kill the compose rule's
#: surviving mutants, ``path -> text``; each names the builder's module alone.
COMPOSE_KILLERS = {
    # The first build block ends before the service's context: the block is not read past its end.
    "a_block_ends": (
        "compose.yml",
        "x:\n  module: svc.builders\n  build:\n    tools: [read_record]\nservices:\n  app:\n    build:\n      context: .\n",
    ),
    # A context past the 50 lines read is not seen.
    "a_block_past_the_bound": (
        "docker-compose.yml",
        "services:\n  app:\n    build:\n      args:\n" + "        A: 1\n" * 50 + "      context: .\n    command: python -m svc.builders\n",
    ),
    # Only a compose file's own build key is set aside.
    "a_build_key_outside_compose": ("agents.yaml", "module: svc.builders\nbuild: .\n"),
    # The key alone on its line, and a key: a list item's, or a word in a block of text, is none.
    "a_build_key_in_a_list": ("compose.yml", "x:\n  - build: .\n    module: svc.builders\n"),
    "a_build_word_in_text": ("docker-compose.yml", "x:\n  module: svc.builders\n  script: |\n    build .\n"),
}


@pytest.mark.parametrize("case", sorted(COMPOSE_KILLERS))
def test_a_build_key_is_set_aside_only_as_compose_s_own(case):
    path, text = COMPOSE_KILLERS[case]
    found, incomplete = _searchable({}, {path: text}).outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.path for item in found] == [path] and incomplete is None


#: A file that names a logger after a module, and whether that is all it does.
LOGGERS = {
    "of_logging": ("import logging\n\nlogging.getLogger('svc.default_agent').setLevel(10)\n", True),
    "under_another_name": ("import logging as log\n\nlog.getLogger('svc.default_agent')\n", True),
    "with_its_handlers": ("import logging.handlers\n\nlogging.getLogger('svc.default_agent')\n", True),
    "by_its_function": ("from logging import getLogger as get\n\nget('svc.default_agent')\n", True),
    # Another function, another module, or a name something else binds.
    "another_function": ("import logging\n\nlogging.load('svc.default_agent')\n", False),
    "another_module": ("import logs\n\nlogs.getLogger('svc.default_agent')\n", False),
    "its_own_module": ("from . import logging\n\nlogging.getLogger('svc.default_agent')\n", False),
    "bound_again": ("import logging\nlogging = find()\n\nlogging.getLogger('svc.default_agent')\n", False),
    "a_parameter": ("import logging\n\ndef f(logging):\n    return logging.getLogger('svc.default_agent')\n", False),
    "a_star_import": ("import logging\nfrom lib import *\n\nlogging.getLogger('svc.default_agent')\n", False),
    "not_imported": ("logging.getLogger('svc.default_agent')\n", False),
    "a_name_it_computes": ("import logging\n\nlogging.getLogger('svc.' + name)\n", False),
    "another_argument": ("import logging\n\nlogging.getLogger('svc.default_agent', x)\n", False),
    "what_is_handed_a_logger": ("import logging\n\nload(logging.getLogger('x'), 'svc.default_agent')\n", False),
}


@pytest.mark.parametrize("case", sorted(LOGGERS))
def test_the_name_of_a_standard_library_logger_is_no_module(case):
    source, logger = LOGGERS[case]
    files = {"svc/default_agent.py": BEFORE, "main.py": source}
    for more, named in (({}, not logger), ({"lib/logging.py": "x = 1\n"}, True)):
        found, incomplete = _searchable({**files, **more}).outside_callers([("svc/builders.py", "build")], "svc")
        assert ([item.path for item in found], incomplete) == (["main.py"] if named else [], None)


#: #1148 review round 7: a module loaded by a name computed at run time and
#: handed on, ``(import, call, may reach a builder)``: whether its literal
#: start leaves a builder's module in reach.
COMPUTED_LOADS = {
    # A package of the repository's own that holds no builder's module.
    "an_f_string": ("import importlib", "importlib.import_module(f'plug.{n}')", False),
    "a_sum": ("import importlib", "importlib.import_module('plug.' + n + '.x')", False),
    "a_template": ("import importlib", "importlib.import_module('plug.{}'.format(n))", False),
    "a_percent": ("import importlib", "importlib.import_module('plug.%s' % n)", False),
    "below_it": ("from importlib import import_module", "import_module(f'plug.sub.{n}')", False),
    "by_import": ("import os", "__import__(f'plug.{n}')", False),
    "by_locate": ("import pydoc", "pydoc.locate(f'plug.{n}')", False),
    # The builder's package, or one on the way to it.
    "the_builder_s_package": ("import importlib", "importlib.import_module(f'svc.{n}')", True),
    "a_re_exporter_s_package": ("import importlib", "importlib.import_module(f'lib.{n}')", True),
    # A start that may be a prefix the repository is installed under, or is computed.
    "another_prefix": ("import importlib", "importlib.import_module(f'mypkg.{n}')", True),
    "a_computed_start": ("import importlib", "importlib.import_module(f'{root}.{n}')", True),
    "a_name_it_continues": ("import importlib", "importlib.import_module(f'plug{n}.x')", True),
    "no_separator": ("import importlib", "importlib.import_module('plug' + n)", True),
    # Another loader: under another name, or one handed a path.
    "a_loader_renamed": ("from importlib import import_module as fetch", "fetch(f'plug.{n}')", True),
    "a_path": ("import runpy", "runpy.run_path(f'plug/{n}.py')", True),
}


@pytest.mark.parametrize("case", sorted(COMPUTED_LOADS))
def test_a_computed_load_whose_start_holds_no_builder_is_no_caller(case):
    imports, call, named = COMPUTED_LOADS[case]
    files = {
        "plug/__init__.py": "", "plug/a.py": "x = 1\n", "plug/sub/__init__.py": "",
        "lib/__init__.py": "", "lib/api.py": "from svc.builders import build\n",
        "main.py": f"{imports}\n\ndef load(n):\n    return {call}\n",
    }
    found, incomplete = _searchable(files).outside_callers([("svc/builders.py", "build")], "svc")
    assert ([item.place for item in found], incomplete) == (["main.py:4"] if named else [], None)


@pytest.mark.parametrize(("held", "named"), [("plug/x.pyw", True), ("plug/sub/x.pyw", True), ("other/x.pyw", False)])
def test_a_computed_load_from_a_package_that_holds_a_pyw_file_is_kept(held, named):
    """An import may load a ``.pyw`` file, which the search reads only as a script (#1148 review round 8)."""

    files = {
        "plug/__init__.py": "", "plug/sub/__init__.py": "", "other/__init__.py": "",
        held: "from svc.builders import build\n",
        "main.py": "import importlib\n\ndef load(n):\n    return importlib.import_module(f'plug.{n}')\n",
    }
    found, incomplete = _searchable(files).outside_callers([("svc/builders.py", "build")], "svc")
    assert ([item.place for item in found], incomplete) == (["main.py:4"] if named else [], None)


def _notebook(*cells: str) -> str:
    return json.dumps(
        {
            "cells": [{"cell_type": "code", "source": cell.splitlines(keepends=True)} for cell in cells],
            "metadata": {},
            "nbformat": 4,
            "nbformat_minor": 5,
        }
    )


def test_a_notebook_cell_that_calls_the_builder_is_a_caller(repo):
    # Read as IPython runs it: a shell line's continuation and top-level
    # ``await`` keep the cell Python, so the call itself is named.
    notebook = _notebook(
        "%pip install agents\nimport os",
        "!pip install x \\\n    y\nimport asyncio\nawait asyncio.sleep(0)\nfrom svc.builders import build\nagent = build([])",
    )
    base = commit(repo, _base("sdk", **{"demo.ipynb": notebook}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert _caveat_places(row) == {"demo.ipynb:1"}
    assert "the repository's demo.ipynb:1 calls build (code cell 2, line 6)" in row["caveats"][0]["reason"]


#: #1148 review round 7: what one notebook imports, and how another that runs it calls the builder.
SHARED_KERNEL = {
    "the_builder": ("from svc.builders import build, read_record", "agent = build([])"),
    "the_builder_renamed": ("from svc.builders import build as make", "agent = make([])"),
    "every_name": ("from svc.builders import *", "agent = build([])"),
    "its_module": ("import svc.builders as b", "agent = b.build([])"),
    "its_module_by_name": ("from svc import builders", "agent = builders.build([])"),
    "its_module_dotted": ("import svc.builders", "b = svc.builders\nagent = b.build([])"),
}


@pytest.mark.parametrize("framework", ["sdk", "adk"])
@pytest.mark.parametrize("case", sorted(SHARED_KERNEL))
def test_a_notebook_that_imports_the_builder_for_another_is_a_caller(repo, framework, case):
    imports, call = SHARED_KERNEL[case]
    notebooks = {"setup.ipynb": _notebook(imports), "demo.ipynb": _notebook("%run ./setup.ipynb", call)}
    base = commit(repo, _base(framework, **notebooks))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    # The notebook that imports is named, whether or not the one that runs it
    # is too (round 8: where it calls the builder by a name it does not bind).
    (reason,) = {caveat["reason"] for caveat in _removed(result)["caveats"]}
    assert "the repository's setup.ipynb:1 imports" in reason


@pytest.mark.parametrize(
    ("cells", "said"),
    [
        # Its own call says more than the import; another name of the module, nothing.
        (["from svc.builders import build", "build([])"], "calls build (code cell 2, line 1)"),
        (["import os", "from svc.builders import build"], "imports build from svc.builders (code cell 2, line 1)"),
        (["from svc.builders import read_record"], None),
        # A module that binds the builder, or one on the way to it, under any name.
        (["import svc.builders as b"], "imports svc.builders (code cell 1, line 1)"),
        (["import svc.builders"], "imports svc.builders (code cell 1, line 1)"),
        (["from svc import builders as b"], "imports builders from svc (code cell 1, line 1)"),
        (["from lib import api"], "imports api from lib (code cell 1, line 1)"),
        # A package above it is not: what follows it is read where it is used.
        (["import svc"], None),
        (["from svc import other"], None),
        (["import svc as s", "s.builders.build([])"], "uses builders.build (code cell 2, line 1)"),
    ],
)
def test_what_a_notebook_s_imports_say(cells, said):
    index = _searchable({"lib/__init__.py": "", "lib/api.py": "from svc.builders import build\n"})
    index.text_files = [("demo.ipynb", "demo.ipynb", 1)]
    index.read_texts = lambda pending: {"demo.ipynb": _notebook(*cells)}
    found, incomplete = index.outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.text for item in found] == ([] if said is None else [said]) and incomplete is None


#: #1148 review round 8: what a notebook's kernel may hold from elsewhere,
#: ``extra files -> notebook cells``, every one calling the builder by a name
#: the notebook does not bind.
CALL_BOTH = "build([read_record, delete_record])"
IMPORT_ALL = "from svc.builders import build, read_record, delete_record\n"
FREE_LOADS = {
    # The kernel filled by a run the search cannot place: its path is computed (round 10: a
    # ``%run setup`` is a place of its own, since the search reads ``setup`` and it binds the builder).
    "a_script_run_by_a_computed_path": ({"setup": "#!/usr/bin/env python\n" + IMPORT_ALL}, ("%run $script", CALL_BOTH)),
    "a_module_run_that_binds_globals": (
        {"setup.py": "def _load():\n    global build, read_record, delete_record\n    " + IMPORT_ALL + "\n_load()\n"},
        ("%run $script", CALL_BOTH),
    ),
    "an_ipython_startup_file": ({".ipython/profile_default/startup/00_imports.py": IMPORT_ALL}, (CALL_BOTH,)),
    "nothing_but_the_call": ({}, (CALL_BOTH,)),
    "a_test_notebook_run": ({"tests/setup.ipynb": _notebook(IMPORT_ALL)}, ("%run tests/setup.ipynb", CALL_BOTH)),
    "a_stored_variable": ({}, ("%store -r build", CALL_BOTH)),
}


@pytest.mark.parametrize("case", sorted(FREE_LOADS))
def test_a_notebook_that_calls_a_builder_it_does_not_bind_is_a_caller(repo, case):
    extra, cells = FREE_LOADS[case]
    base = commit(repo, _base("sdk", **extra, **{"demo.ipynb": _notebook(*cells)}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert (row["change"], _caveat_places(row)) == ("removed", {"demo.ipynb:1"})
    # A magic line that spells the builder was a place before; the rest are the free load, at its own cell.
    cell = 1 if len(cells) == 1 else 2
    said = (
        "runs a magic or shell command that spells 'build' (code cell 1, line 1)"
        if case == "a_stored_variable"
        else f"uses build, which nothing in the notebook surely binds before it (code cell {cell}, line 1)"
    )
    assert f"the repository's demo.ipynb:1 {said}" in row["caveats"][0]["reason"]


def _free(spelled: str, cell: int, line: int) -> str:
    return f"uses {spelled}, which nothing in the notebook surely binds before it (code cell {cell}, line {line})"


def _kernel(what: str, cell: int, line: int, *, runs: bool = False) -> str:
    said = f"runs code in the kernel ({what}) from a string that may call a builder" if runs else (
        f"reads the kernel's namespace ({what}) by a name that may be a builder's"
    )
    return f"{said} (code cell {cell}, line {line})"


#: #1148 review rounds 8 and 9: what a notebook's own code says of a builder's
#: name it loads, ``cells -> place``. A binding exempts a load only where the
#: notebook surely gives the name its value there.
NOTEBOOK_LOADS = {
    "a_free_call": (["build([])"], _free("build", 1, 1)),
    "a_builder_s_name_as_an_attribute": (["x = 1", "agent = b.build([])"], _free("b.build", 2, 1)),
    "a_module_s_word": (["builders.read_record"], _free("builders", 1, 1)),
    "after_a_star_import": (["from lib import *", "build([])"], _free("build", 2, 1)),
    "in_a_function": (["def f():\n    return build([])"], _free("build", 1, 2)),
    # Scope: a binding that does not give the load its value.
    "a_function_s_own_local": (["def other():\n    build = 1\n    return build", "build([])"], _free("build", 2, 1)),
    "a_comprehension_s_target": (["names = [build for build in ['x']]", "agent = build([])"], _free("build", 2, 1)),
    "a_generator_s_target": (["n = sum(1 for build in range(3))", "agent = build([])"], _free("build", 2, 1)),
    "a_walrus_in_a_comprehension": (["agent = build([])", "[(build := f) for f in [print]]"], _free("build", 1, 1)),
    "global_without_a_store": (["def go():\n    global build\n    return build([])", "agent = go()"], _free("build", 1, 3)),
    "a_class_body_seen_from_a_method": (
        ["class H:\n    build = None\n    def go(self):\n        return build([])", "agent = H().go()"],
        _free("build", 1, 4),
    ),
    "a_function_s_global_store": (["def f():\n    global build\n    build = 1", "build([])"], _free("build", 2, 1)),
    "global_inside_a_closure": (
        ["def outer():\n    build = print\n    def inner():\n        global build\n        return build([])\n    return inner()"],
        _free("build", 1, 5),
    ),
    "a_comprehension_s_first_iterable": (["x = [f for build in build([])]"], _free("build", 1, 1)),
    "a_module_binding_seen_from_a_function": (["build = print", "def f():\n    return build([])"], _free("build", 2, 2)),
    "a_class_body_seen_from_a_comprehension": (
        ["class H:\n    build = print\n    z = [build([]) for _ in [1]]"],
        _free("build", 1, 3),
    ),
    # Flow: a binding after the load, conditional, deleted or captured.
    "bound_in_a_later_cell": (["agent = build([])", "build = None"], _free("build", 1, 1)),
    "imported_in_a_later_cell": (["agent = build([])", "import json as build"], _free("build", 1, 1)),
    "bound_under_if": (["if False:\n    build = None", "agent = build([])"], _free("build", 2, 1)),
    "deleted": (["build = print", "del build", "agent = build([])"], _free("build", 3, 1)),
    "a_for_target": (["for build in [print]:\n    pass", "build([])"], _free("build", 2, 1)),
    "a_for_target_after": (["agent = build([])", "for build in []:\n    pass"], _free("build", 1, 1)),
    "a_match_capture": (["agent = build([])", "match 1:\n    case build:\n        pass"], _free("build", 1, 1)),
    "an_except_capture": (["try:\n    pass\nexcept Exception as build:\n    pass", "build([])"], _free("build", 2, 1)),
    "a_decorated_def": (["@wrap\ndef build(t):\n    return t", "build([])"], _free("build", 2, 1)),
    # Flow: a sure binding, then what may fill the kernel before the load.
    "a_call_between": (["build = print", "refill()", "build([])"], _free("build", 3, 1)),
    "a_magic_line_between": (["build = print", "%run setup", "build([])"], _free("build", 3, 1)),
    "a_cell_magic_between": (["build = print", "%%bash\necho hi", "build([])"], _free("build", 3, 1)),
    "a_star_import_between": (["build = print", "from os import *", "build([])"], _free("build", 3, 1)),
    "a_call_before_it_in_its_statement": (["build = print", "x = [refill(), build([])]"], _free("build", 2, 1)),
    "a_decorator_between": (["build = print", "@fill\ndef g():\n    pass", "build([])"], _free("build", 3, 1)),
    "a_class_base_between": (["build = print", "class Y(Filler):\n    pass", "build([])"], _free("build", 3, 1)),
    "an_annotation_between": (["build = print", "def g(x: refill()):\n    pass", "build([])"], _free("build", 3, 1)),
    "an_import_between": (["build = print", "import mylib", "build([])"], _free("build", 3, 1)),
    # The kernel read by a key, or run from a string.
    "globals_by_a_builder_s_name": (["globals()['build']([])"], _kernel("globals()", 1, 1)),
    "globals_by_a_computed_name": (["f = globals()[name]"], _kernel("globals()", 1, 1)),
    "user_ns": (["get_ipython().user_ns['build']([])"], _kernel("get_ipython().user_ns", 1, 1)),
    "ev": (["get_ipython().ev('build')([])"], _kernel("get_ipython().ev", 1, 1, runs=True)),
    "run_cell": (["get_ipython().run_cell('agent = build([])')"], _kernel("get_ipython().run_cell", 1, 1, runs=True)),
    "the_shell_held": (["ip = get_ipython()"], "holds the kernel's shell (get_ipython()), which may read or fill its namespace (code cell 1, line 1)"),
    "the_shell_s_other_part": (
        ["m = get_ipython().user_module"],
        "holds the kernel's shell (get_ipython()), which may read or fill its namespace (code cell 1, line 1)",
    ),
    "globals_held": (["g = globals"], "holds globals as a value, which may read the kernel's namespace (code cell 1, line 1)"),
    "main_imported": (["import __main__"], "imports __main__, the kernel's namespace (code cell 1, line 1)"),
    "main_named": (["import sys", "m = sys.modules['__main__']"], "names __main__, the kernel's namespace (code cell 2, line 1)"),
    "a_frame_s_globals": (["import sys", "g = sys._getframe(0).f_globals"],
                          "reads a frame's namespace (f_globals), which may be the kernel's (code cell 2, line 1)"),
    # Bound for sure where it is loaded.
    "a_def_before": (["def build(tools):\n    return tools", "build([])"], None),
    "an_assignment_before": (["build = print", "build([])"], None),
    "an_import_before": (["import json as build", "build.dumps(1)"], None),
    "a_builtin_call_between": (["build = print", "print(len([]))", "build([])"], None),
    "a_standard_library_import_between": (["build = print", "import json", "build([])"], None),
    "a_plain_def_and_class_between": (["build = print", "def g(x=1):\n    pass\nclass Y:\n    pass", "build([])"], None),
    "a_class_body_s_own_binding": (["class H:\n    build = print\n    z = build([])"], None),
    "a_call_in_its_arguments": (["build = print", "build(make())"], None),
    "a_parameter": (["def f(build):\n    return build([])"], None),
    "a_lambda_parameter": (["f = lambda build: build([])"], None),
    "a_comprehension_s_own_target": (["[build([]) for build in [print]]"], None),
    "a_closure": (["def outer():\n    build = print\n    def inner():\n        return build([])\n    return inner()"], None),
    "nonlocal": (["def outer():\n    def inner():\n        nonlocal build\n        return build([])\n    build = print"], None),
    "a_module_s_word_bound": (["builders = {}", "builders.build([])"], None),
    # No builder's name nor a module's word; a literal key or string that spells none.
    "neither": (["print(len([]))"], None),
    "another_attribute": (["b.other()"], None),
    "globals_by_another_name": (["x = globals()['x']", "'y' in globals()"], None),
    "a_plain_magic_call": (["get_ipython().run_line_magic('matplotlib', 'inline')"], None),
    "the_main_guard": (["if __name__ == '__main__':\n    pass"], None),
}


@pytest.mark.parametrize("case", sorted(NOTEBOOK_LOADS))
def test_what_a_notebook_s_loads_say(case):
    cells, said = NOTEBOOK_LOADS[case]
    index = _searchable({"lib/__init__.py": ""})
    index.text_files = [("demo.ipynb", "demo.ipynb", 1)]
    index.read_texts = lambda pending: {"demo.ipynb": _notebook(*cells)}
    found, incomplete = index.outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.text for item in found] == ([] if said is None else [said]) and incomplete is None


def _builtins(spelled: str, cell: int, line: int, *, how: str = "reads") -> str:
    return f"{how} {spelled}, which code outside the repository may put in builtins (code cell {cell}, line {line})"


#: #1148 review round 10: builtins, which a bare name falls back to, read by a
#: name that may be a builder's, ``cells -> place``.
BUILTINS_READS = {
    "an_attribute": (["import builtins", "builtins.build([])"], _builtins("builtins.build", 2, 1)),
    "an_attribute_of_an_alias": (["import builtins as b", "b.build([])"], _builtins("b.build", 2, 1)),
    "the_module_s_own_name": (["__builtins__.build([])"], _builtins("__builtins__.build", 1, 1)),
    "getattr_by_its_name": (["import builtins", "getattr(builtins, 'build')([])"], _builtins("'build' on builtins", 2, 1, how="looks up")),
    "from_import": (["from builtins import build as b", "b([])"], _builtins("build from builtins", 1, 1, how="imports")),
    "a_module_s_word": (["import builtins", "builtins.builders.build([])"], _builtins("builtins.builders", 2, 1)),
    "getattr_by_a_computed_name": (["import builtins", "getattr(builtins, name)([])"], "looks up name on builtins (code cell 2, line 1)"),
    "its_namespace": (["import builtins", "builtins.__dict__['build']([])"], "reads builtins.__dict__ (code cell 2, line 1)"),
    "held_as_a_value": (["import builtins as b", "ns = b"], "holds b as a value, which any name may be read from (code cell 2, line 1)"),
    "named_to_a_loader": (
        ["import importlib", "m = importlib.import_module('builtins')"],
        "names builtins, which a bare name falls back to (code cell 2, line 1)",
    ),
    # Another name, and builtins read where it is named.
    "another_attribute": (["import builtins", "builtins.print(len([]))"], None),
    "getattr_of_another_name": (["import builtins", "f = getattr(builtins, 'len')", "hasattr(builtins, 'open')"], None),
    "from_import_of_another": (["from builtins import open"], None),
}


def _spelled(word: str, cell: int, line: int) -> str:
    return f"spells {word!r} in a string, which may name it in the kernel (code cell {cell}, line {line})"


#: #1148 review round 11: a notebook's string that spells a builder's name,
#: whatever reads it (the kernel's namespace through IPython's shell reached
#: any way, code run in it), ``cells -> place``.
NOTEBOOK_STRINGS = {
    "the_shell_by_its_module": (["import IPython", "IPython.get_ipython().user_ns['build']([])"], _spelled("build", 2, 1)),
    "the_shell_s_kernel": (["get_ipython().kernel.shell.user_ns['build']([])"],
                           "holds the kernel's shell (get_ipython()), which may read or fill its namespace (code cell 1, line 1)"),
    "the_shell_s_instance": (
        ["from IPython.core.interactiveshell import InteractiveShell", "InteractiveShell.instance().user_ns['build']([])"],
        _spelled("build", 2, 1),
    ),
    "code_run_by_another_name": (["from IPython import get_ipython as g", "g().run_cell('agent = build([])')"], _spelled("build", 2, 1)),
    "builtins_get": (["__builtins__.get('build')([])"], _spelled("build", 1, 1)),
    "an_alias": (["ns = {}", "ns['mk']([])"], _spelled("mk", 2, 1)),
    "an_alias_in_code_run": (["shell = connect()", "shell.run_cell('agent = mk([])')"], _spelled("mk", 2, 1)),
    "a_module_s_word_as_a_key": (["ns = {}", "ns['builders'].build([])"], _spelled("builders", 2, 1)),
    "a_module_s_word_by_get": (["ns = {}", "ns.get('builders').build([])"], _spelled("builders", 2, 1)),
    "in_an_f_string": (["x = 1", "y = f'{x} build'"], _spelled("build", 2, 1)),
    # A string that spells no builder's name; a docstring; a module's word inside other text.
    "another_name": (["ns = {}", "ns['records']([])"], None),
    "a_docstring": (['def f():\n    """Build it: build([])."""\n    return 1'], None),
    "a_module_s_word_in_text": (["print('builders of the app')"], None),
    # A module's word as a key of a dict written out is no lookup (round 2: a lone word is no module's name).
    "a_module_s_word_as_a_dict_s_key": (["x = {'builders': 1}"], None),
    "a_word_joined": (["print('rebuild builder_x build_x')"], None),
}


@pytest.mark.parametrize("case", sorted(NOTEBOOK_STRINGS))
def test_a_notebook_s_string_that_spells_a_builder_is_a_caller(case):
    cells, said = NOTEBOOK_STRINGS[case]
    index = _searchable({"lib/__init__.py": "", "lib/al.py": "from svc.builders import build as mk\n"})
    index.text_files = [("demo.ipynb", "demo.ipynb", 1)]
    index.read_texts = lambda pending: {"demo.ipynb": _notebook(*cells)}
    found, incomplete = index.outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.text for item in found if item.path == "demo.ipynb"] == ([] if said is None else [said])
    assert incomplete is None


def test_a_module_s_string_that_spells_a_builder_alone_is_no_caller():
    """The string rule is the notebook's: in a module, a key is read where it is looked up."""

    found, incomplete = _searchable({"main.py": "ns = {}\nns['build']([])\n"}).outside_callers([("svc/builders.py", "build")], "svc")
    assert (found, incomplete) == ([], None)


#: #1148 review round 11: a searched file kept in Git LFS, whose blob is a pointer.
LFS = "version https://git-lfs.github.com/spec/v1\noid sha256:4d7a\nsize 12345\n"


@pytest.mark.parametrize(
    ("path", "text", "said"),
    [
        ("demo.ipynb", LFS, "demo.ipynb is kept in Git LFS, and its content was not read"),
        ("conf/agents.yaml", LFS, "conf/agents.yaml is kept in Git LFS, and its content was not read"),
        # A pointer's words alone, as text, are no pointer.
        ("notes.yaml", "text: version https://git-lfs.github.com/spec/v1\n", None),
        ("demo.ipynb", _notebook("x = 1"), None),
    ],
)
def test_a_file_kept_in_git_lfs_leaves_the_search_open(path, text, said):
    found, incomplete = _searchable({}, {path: text}).outside_callers([("svc/builders.py", "build")], "svc")
    assert (found, incomplete) == ([], said)


@pytest.mark.parametrize("case", sorted(BUILTINS_READS))
def test_what_a_notebook_s_builtins_reads_say(case):
    cells, said = BUILTINS_READS[case]
    index = _searchable({"lib/__init__.py": ""})
    index.text_files = [("demo.ipynb", "demo.ipynb", 1)]
    index.read_texts = lambda pending: {"demo.ipynb": _notebook(*cells)}
    found, incomplete = index.outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.text for item in found] == ([] if said is None else [said]) and incomplete is None


@pytest.mark.parametrize(
    ("code", "said"),
    [
        ("import builtins\n\nbuiltins.build([])\n", "reads builtins.build, which code outside the repository may put in builtins"),
        ("from builtins import build\n\nbuild([])\n", "imports build from builtins, which code outside the repository may put in builtins"),
        ("import builtins\n\ngetattr(builtins, 'build')([])\n", "looks up 'build' on builtins, which code outside the repository may put in builtins"),
        # A bare name, builtins held as a value, and every other route to a builder put in builtins are
        # the notebook's rules alone: both assumption entries name "a builder that code outside the
        # repository puts in builtins, read by any route" (#1148 review round 11).
        ("build([])\n", None),
        ("import builtins\n\nns = builtins\n", None),
        ("import builtins\n\nbuiltins.print(len([]))\n", None),
        # ``hasattr`` hands nothing on.
        ("import builtins\n\nok = hasattr(builtins, 'build')\n", None),
    ],
)
def test_a_module_s_builtins_reads_by_a_builder_s_name_are_places(code, said):
    found, incomplete = _searchable({"main.py": code}).outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.text for item in found] == ([] if said is None else [said]) and incomplete is None


def test_a_free_load_is_a_notebook_s_alone():
    """A module's free name is a global another module may set (``main.x = …``), which the search
    reads where it is set; a builtin is no free load, even named like a builder."""

    python = _searchable({"main.py": "build([])\n"})
    assert python.outside_callers([("svc/builders.py", "build")], "svc") == ([], None)
    index = _searchable({"svc/more.py": "def print(tools):\n    return tools\n"})
    index.text_files = [("demo.ipynb", "demo.ipynb", 1)]
    index.read_texts = lambda pending: {"demo.ipynb": _notebook("print([])")}
    assert index.outside_callers([("svc/more.py", "print")], "svc") == ([], None)


def test_a_notebook_whose_code_does_not_parse_leaves_the_census_open(repo):
    notebook = _notebook("from svc.builders import build\nagent = build([)")
    base = commit(repo, _base("sdk", **{"demo.ipynb": notebook}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    assert (
        "demo.ipynb:1 has a code cell that does not parse and spells 'svc' (code cell 1)"
        in _removed(result)["caveats"][0]["reason"]
    )


def test_a_notebook_that_reaches_no_builder_is_not_a_caller(repo):
    # IPython's own syntax is not a parse failure: magics, shell lines and
    # their continuations, a non-Python cell magic, top-level ``await``; a
    # cell that does not parse and spells nothing that reaches a builder is
    # left out.
    notebook = _notebook(
        "%matplotlib inline\nimport json\nprint(json.dumps({'svc': 1}))",
        "if True:\n    !pip install x \\\n        y\n",
        "%%bash\necho hello",
        "import asyncio\nawait asyncio.sleep(0)",
        "pip install requests",
        # A package or an option joined to a hyphen, and text that is not a
        # name: not a module.
        "!pip install svc-builders --no-build-isolation\n!echo 'café'",
    )
    base = commit(repo, _base("sdk", **{"demo.ipynb": notebook}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    assert run(repo, base, head)["comparison_status"] == "compared"


#: #1148 review round 2: what IPython runs that is not Python, a notebook in
#: format 3, and one the search cannot read, each spelling a route to the
#: builder, with the place's text.
_ALIAS_CALL = "from svc import builders as b\nagent = b.build([b.read_record, b.delete_record])"
NOTEBOOK_ROUTES = {
    "a_line_magic_that_runs_python": (
        _notebook("from svc.builders import build, delete_record, read_record\n%time agent = build([read_record])"),
        "runs a magic or shell command that spells 'build' (code cell 1, line 2)",
    ),
    "a_cell_magic_that_runs_another_python": (
        _notebook("%%python3\n" + _ALIAS_CALL),
        "runs a magic or shell command that spells 'svc' (code cell 1, line 1)",
    ),
    "a_cell_magic_that_writes_a_file": (
        _notebook("%%writefile run.py\n" + _ALIAS_CALL),
        "runs a magic or shell command that spells 'svc' (code cell 1, line 1)",
    ),
    "a_shell_line_that_runs_python": (
        _notebook('!python -c "from svc import builders as b; b.build([])"'),
        "runs a magic or shell command that spells 'svc' (code cell 1, line 1)",
    ),
    "a_notebook_in_format_3": (
        json.dumps(
            {
                "worksheets": [{"cells": [{"cell_type": "code", "input": _ALIAS_CALL.splitlines(keepends=True)}]}],
                "metadata": {},
                "nbformat": 3,
                "nbformat_minor": 0,
            }
        ),
        "uses b.build (code cell 1, line 2)",
    ),
    "a_shell_line_spelled_as_python_reads_names": (
        _notebook('!python -c "from ｓvc import builders as b; b.build([])"'),
        "runs a magic or shell command that spells 'svc' (code cell 1, line 1)",
    ),
    "a_notebook_the_search_cannot_read": (
        '{"cells": {"0": {"cell_type": "code", "source": "from svc import builders as b"}}, "nbformat": 4}',
        "is a notebook the search cannot read, and spells 'svc'",
    ),
}


@pytest.mark.parametrize("route", sorted(NOTEBOOK_ROUTES))
def test_a_notebook_route_ipython_runs_is_a_caller(repo, route):
    notebook, text = NOTEBOOK_ROUTES[route]
    base = commit(repo, _base("sdk", **{"demo.ipynb": notebook}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    assert f"the repository's demo.ipynb:1 {text}" in _removed(result)["caveats"][0]["reason"]


@pytest.mark.parametrize(
    ("builders", "importer", "place"),
    [
        ("src/builders.py", "from mypkg.builders import build\n\nagent = build([])\n", "main.py:3"),
        ("src/svc/builders.py", "from mypkg.svc.builders import build\n\nagent = build([])\n", "main.py:3"),
        # The package above the builder's module, handed on as a value: a
        # package above remaps on two components.
        ("src/app/svc/builders.py", "import mypkg.app.svc as s\nfrom runner import run\n\nrun(s)\n", "main.py:4"),
        # #1148 review round 3: the builder's module bound as a value on one
        # component, ``package_dir={"mypkg": "src"}`` with ``src/builders.py``.
        ("src/builders.py", "from mypkg import builders as b\n\nagent = b.build([])\n", "main.py:3"),
        ("src/builders.py", "import mypkg.builders as b\n\nagent = b.build([])\n", "main.py:3"),
        ("src/builders.py", "import mypkg.builders\n\nb = mypkg.builders\nagent = b.build([])\n", "main.py:3"),
        # A package above the builder's module on one component is not
        # settled: what follows it is (``svc.builders``, a lookup of it).
        ("src/svc/builders.py", "from mypkg import svc\n\nb = svc.builders\nagent = b.build([])\n", "main.py:3"),
        ("src/svc/builders.py", "import mypkg.svc as s\n\nb = s.builders\nagent = b.build([])\n", "main.py:3"),
        ("src/svc/builders.py", "import mypkg.svc\n\nb = mypkg.svc.builders\nagent = b.build([])\n", "main.py:3"),
        (
            "src/svc/builders.py",
            "from mypkg import svc\n\nb = getattr(svc, 'builders')\nagent = b.build([])\n",
            "main.py:3",
        ),
    ],
)
def test_a_package_installed_from_a_source_directory_is_remapped(repo, builders, importer, place):
    # ``package_dir={"mypkg": "src"}``: the repository's ``src`` is ``mypkg``.
    package = builders.rsplit("/", 1)[0]
    relative_before = "from .builders import build, delete_record, read_record\n\nagent = build([read_record, delete_record])\n"
    relative_after = "from .builders import build, read_record\n\nagent = build([read_record])\n"
    files = {"src/__init__.py": "", f"{package}/__init__.py": "", builders: SDK_BUILDERS}
    base = commit(repo, {**files, f"{package}/default_agent.py": relative_before, "main.py": importer})
    head = commit(repo, {f"{package}/default_agent.py": relative_after})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    assert _caveat_places(_removed(result)) == {place}


@pytest.mark.parametrize(
    "files",
    [
        {"main.py": "from agents import Agent\n\nprint(Agent)\n"},
        {"main.py": "import agents.Agent as Agent\n\nprint(Agent)\n"},
        {"main.py": "import agents.Agent\n\nprint(agents.Agent)\n"},
        # Attributes and lookups of the class that reach no builder's module,
        # or only another package above one, and a module namespace that
        # holds nothing settled.
        {
            "main.py": (
                "from agents import Agent\n\n"
                "print(Agent.name, getattr(Agent, 'name'), Agent.svc, getattr(Agent, 'svc'), globals())\n"
            )
        },
        # Not settled at module level either, so no re-export carries it.
        {
            "lib/__init__.py": "",
            "lib/base.py": "import agents.Agent as Agent\n\nprint(Agent)\n",
            "main.py": "from lib import base\n\nprint(base)\n",
        },
    ],
    ids=["from_import", "import_as", "import", "attributes_and_lookups", "re_exported"],
)
def test_a_framework_class_named_like_a_repository_directory_is_no_remapped_module(repo, files):
    # ``agents.Agent`` is the SDK's class, not ``svc/Agent/``: an empty
    # package above a builder's module (``svc/Agent/wiring.py`` binds one),
    # matched on one component, binds nothing until what follows settles it.
    base = commit(
        repo,
        _base(
            "sdk",
            **{
                "svc/Agent/__init__.py": "",
                "svc/Agent/wiring.py": "from svc.builders import build  # noqa\n",
                **files,
            },
        ),
    )
    head = commit(repo, {"svc/default_agent.py": AFTER})
    assert run(repo, base, head)["comparison_status"] == "compared"


#: #1148 review round 3: a file the comparison does not read, inside the
#: derived scope ``svc`` or at the repository's root (``--scope .``): a
#: notebook, a config file and a script without an extension, each calling
#: the builder, with the scope and the caveat's place.
_NOTEBOOK_CALL = _notebook("from svc.builders import build, delete_record, read_record\nagent = build([read_record])")
_SCRIPT_CALL = "#!/usr/bin/env python3\nfrom svc.builders import build\nagent = build([])\n"
UNREAD_FILES = {
    "a_notebook_inside_the_scope": ("svc/demo.ipynb", _NOTEBOOK_CALL, (), "svc/demo.ipynb:1"),
    "a_notebook_below_the_scope": ("svc/notebooks/demo.ipynb", _NOTEBOOK_CALL, (), "svc/notebooks/demo.ipynb:1"),
    "a_config_file_inside_the_scope": ("svc/conf/agent.yaml", "_target_: svc.builders.build\n", (), "svc/conf/agent.yaml:1"),
    "a_script_inside_the_scope": ("svc/run", _SCRIPT_CALL, (), "svc/run:3"),
    "a_notebook_at_the_root": ("demo.ipynb", _NOTEBOOK_CALL, ("--scope", "."), "demo.ipynb:1"),
    "a_config_file_at_the_root": ("conf/agent.yaml", "_target_: svc.builders.build\n", ("--scope", "."), "conf/agent.yaml:1"),
    "a_script_at_the_root": ("bin/run", _SCRIPT_CALL, ("--scope", "."), "bin/run:3"),
}


@pytest.mark.parametrize("case", sorted(UNREAD_FILES))
def test_a_caller_in_a_file_the_comparison_does_not_read_is_found_at_any_scope(repo, case):
    path, content, args, place = UNREAD_FILES[case]
    base = commit(repo, _base("sdk", **{path: content}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head, *args)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert row["change"] == "removed"
    assert _caveat_places(row) == {place}
    for caveat in row["caveats"]:
        assert "in a file the comparison does not read may build another agent named 'records'" in caveat["reason"]
        assert f"the repository's {place} " in caveat["reason"]
        assert reason_class(caveat["reason"]) == ELSEWHERE


#: #1148 review round 4: Python the caller census does not read inside the
#: scope, by the one predicate it walks by (``builder_calls.census_reads``):
#: under a hidden directory, ``__pycache__``, ``node_modules``,
#: ``site-packages``, a test directory or a virtual environment, and a
#: ``.pyw`` file anywhere; each calling the builder, with the extra files,
#: the scope and the caveat's place.
_PY_CALL = "from svc.builders import build\n\nagent = build([])\n"
CENSUS_SKIPPED = {
    "a_hidden_directory_inside_the_scope": ({"svc/.scripts/run.py": _PY_CALL}, (), "svc/.scripts/run.py:3"),
    "a_hidden_directory_at_the_root": ({".github/scripts/run.py": _PY_CALL}, ("--scope", "."), ".github/scripts/run.py:3"),
    "node_modules": ({"svc/node_modules/run.py": _PY_CALL}, (), "svc/node_modules/run.py:3"),
    "pycache": ({"svc/__pycache__/run.py": _PY_CALL}, (), "svc/__pycache__/run.py:3"),
    "site_packages": ({"svc/site-packages/run.py": _PY_CALL}, (), "svc/site-packages/run.py:3"),
    "a_test_directory": ({"svc/test_utils/run.py": _PY_CALL}, (), "svc/test_utils/run.py:3"),
    "a_virtual_environment": (
        {"svc/env/pyvenv.cfg": "home = /usr/bin\n", "svc/env/run.py": _PY_CALL},
        (),
        "svc/env/run.py:3",
    ),
    "a_virtual_environment_at_the_root": (
        {"env/pyvenv.cfg": "home = /usr/bin\n", "env/run.py": _PY_CALL},
        ("--scope", "."),
        "env/run.py:3",
    ),
    "a_pyw_file_inside_the_scope": ({"svc/run.pyw": _PY_CALL}, (), "svc/run.pyw:3"),
    "a_pyw_file_outside_the_scope": ({"run.pyw": _PY_CALL}, (), "run.pyw:3"),
}


@pytest.mark.parametrize("case", sorted(CENSUS_SKIPPED))
def test_python_the_caller_census_skips_is_searched(repo, case):
    files, args, place = CENSUS_SKIPPED[case]
    base = commit(repo, _base("sdk", **files))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head, *args)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert row["change"] == "removed"
    assert _caveat_places(row) == {place}
    for caveat in row["caveats"]:
        assert "in a file the comparison does not read" in caveat["reason"]


@pytest.mark.parametrize("kind", ["link", "directory"])
def test_a_virtual_environment_is_one_whatever_kind_of_entry_marks_it(repo, kind):
    # The census skips a directory whose listing names ``pyvenv.cfg``: the
    # search must read it though that entry is no regular file.
    files = {"svc/env/run.py": _PY_CALL}
    if kind == "link":
        (repo / "svc/env").mkdir(parents=True)
        (repo / "svc/env/pyvenv.cfg").symlink_to("../real.txt")
        files["svc/real.txt"] = "home = /usr/bin\n"
    else:
        files["svc/env/pyvenv.cfg/keep.txt"] = "x\n"
    base = commit(repo, _base("sdk", **files))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    assert _caveat_places(_removed(result)) == {"svc/env/run.py:3"}


@pytest.mark.parametrize(
    ("files", "args"),
    [
        ({"svc/build/run.py": _PY_CALL}, ()),
        ({"svc/fixtures/run.py": _PY_CALL}, ()),
        # A directory named like one, without ``pyvenv.cfg``.
        ({"svc/env/run.py": _PY_CALL}, ()),
        # ``pyvenv.cfg`` in the scope's own directory selects nothing below it.
        ({"svc/pyvenv.cfg": "home = /usr/bin\n", "svc/run.py": _PY_CALL}, ()),
        # Test code to discovery and the search, but the census reads them:
        # inside the scope, the root included, they are callers.
        ({"svc/test.py": _PY_CALL}, ()),
        ({"svc/tests.py": _PY_CALL}, ()),
        ({"test.py": _PY_CALL}, ("--scope", ".")),
    ],
    ids=["build", "fixtures", "env", "scope_pyvenv", "test_py", "tests_py", "test_py_at_the_root"],
)
def test_python_the_caller_census_reads_is_not_searched(repo, files, args):
    # The census reads the call: the agent is built twice, so no row is stated
    # and the search names no caller in a file it reads.
    base = commit(repo, _base("sdk", **files))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head, *args)
    assert result["comparison_status"] == "partial"
    assert [row for row in result["rows"] if row["change"] != "not_established"] == []
    assert any("more than once" in reason for reason in result["head"]["limits"])
    assert not any("the comparison does not read" in reason for reason in result["head"]["limits"])


def test_a_link_named_test_py_inside_the_scope_is_still_the_census_s_limit(repo):
    # The census reads ``test.py``, so one that is a link is a caller it
    # cannot follow, as any other ``.py`` link is.
    (repo / "svc").mkdir()
    (repo / "svc/test.py").symlink_to("../elsewhere.py")
    base = commit(repo, _base("sdk"))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    assert any("test.py is a link; a caller behind it is not read" in limit for limit in result["head"]["limits"])


@pytest.mark.parametrize(
    "path",
    ["svc/test_run.py", "svc/run_test.py", "svc/conftest.py", "svc/tests/run.py", "test.py", "tests.py", "lib/test.py"],
)
def test_test_code_is_no_caller(repo, path):
    # By the census's rule inside the scope and discovery's outside it, where
    # ``test.py`` and ``tests.py`` are test code too.
    base = commit(repo, _base("sdk", **{path: _PY_CALL}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "compared"


def _documented_test_code(path: str) -> bool:
    """The search's test rule as docs/application-comparison.md states it, spelled here on its own."""

    *directories, name = path.split("/")
    return (
        "test" in directories
        or "tests" in directories
        or name in {"test.py", "tests.py", "conftest.py"}
        or name.startswith("test_")
        or name.endswith("_test.py")
    )


@pytest.mark.parametrize("scope", ["svc", "."])
def test_every_product_file_is_read_by_the_census_or_by_the_search(repo, scope):
    # Over every kind of directory and file, inside the scope and outside it:
    # the census's real walk reads it, or the search does, or it is test code
    # by the documented rule; and never both, which would be a false caveat.
    from agents_shipgate.cli.application_evidence import read_by_comparison
    from agents_shipgate.inputs.builder_calls import BuilderCalls
    from agents_shipgate.inputs.python_imports import ImportResolver

    script = "#!/usr/bin/env python3\n" + _PY_CALL
    contents = {
        **dict.fromkeys(["run.py", ".hidden.py", "test.py", "tests.py", "conftest.py", "test_run.py"], _PY_CALL),
        **dict.fromkeys(["run_test.py", "tests_util.py", "run.pyw", "test_run.pyw"], _PY_CALL),
        **dict.fromkeys(["run", "test_run"], script),
        **dict.fromkeys(["demo.ipynb", "test_demo.ipynb"], _notebook(_PY_CALL)),
        **dict.fromkeys(["conf.yaml", "test_conf.toml"], "name = 'x'\n"),
    }
    directories = [
        *("", "lib/", "testing/", "build/", "test_data/", "test_data/deep/", "test/", "tests/", "lib/tests/"),
        *(".github/", "lib/.claude/deep/", "__pycache__/", "node_modules/x/", "lib/site-packages/", "env/", "env/lib/"),
    ]
    files = {
        f"{side}{directory}{name}": content
        for side in ("svc/", "other/")
        for directory in directories
        for name, content in contents.items()
    }
    files |= {f"{side}env/pyvenv.cfg": "home = /usr/bin\n" for side in ("svc/", "other/")}
    index = _index(repo, commit(repo, files))
    root = (repo / scope).resolve()
    walked = BuilderCalls(ImportResolver(root))._inventory()
    census = {path.relative_to(repo.resolve()).as_posix() for path in walked}
    # ``read_by_comparison`` is exactly what the census's walk reads.
    assert {path for path in files if read_by_comparison(path, scope, index.virtualenvs)} == census
    searched = {path for path in index.texts if path not in census} | set(index.other_texts().texts)
    assert index.incomplete is None and index.other_texts().incomplete is None and not index.other_texts().skipped
    assert census & searched == set()
    unread = set(files) - census - searched
    assert [path for path in sorted(unread) if not _documented_test_code(path)] == []
    # The one difference between the rules: the census reads these two.
    assert {"svc/test.py", "svc/lib/tests.py"} <= census
    assert ("other/test.py" in census) is (scope == ".") and "other/test.py" not in searched


def test_the_census_predicate_is_the_one_its_walk_skips_by():
    from agents_shipgate.inputs.builder_calls import census_reads, census_skips_directory

    venv = {"lib/env"}.__contains__
    read = ["run.py", ".x.py", "build/run.py", "lib/env2/run.py", "testing/run.py", "tests_util.py", "test.py", "a/tests.py"]
    skipped = [
        "run.pyw",
        "run",
        "notes.ipynb",
        "conftest.py",
        "test_run.py",
        "run_test.py",
        "tests/run.py",
        "a/test/run.py",
        "test_data/run.py",
        ".github/run.py",
        "a/.claude/run.py",
        "a/__pycache__/run.py",
        "node_modules/x/run.py",
        "a/site-packages/run.py",
        "lib/env/run.py",
    ]
    assert [path for path in read if not census_reads(path, virtualenv=venv)] == []
    assert [path for path in skipped if census_reads(path, virtualenv=venv)] == []
    assert [d for d in (".git", "__pycache__", "node_modules", "site-packages", "test_data") if not census_skips_directory(d)] == []
    # ``tests/`` itself is walked, and all under it is test code.
    assert census_skips_directory("build") is False and census_skips_directory("tests") is False


@pytest.mark.parametrize(("path", "args"), [("svc/x.toml", ()), ("conf/x.toml", ()), ("svc/x.toml", ("--scope", "."))])
def test_an_unreadable_config_file_anywhere_leaves_the_census_open(repo, path, args):
    # The comparison reads no config file, inside its scope or not.
    base = commit(repo, _base("sdk", **{path: b"name = '\xff\xfe'\n"}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head, *args)
    assert result["comparison_status"] == "partial"
    for caveat in _removed(result)["caveats"]:
        assert f"the search did not finish ({path} was not readable)" in caveat["reason"]


def test_a_script_without_an_extension_is_placed_at_its_own_line(repo):
    script = "#!/usr/bin/env python3\nfrom svc.builders import build\nagent = build([])\n"
    base = commit(repo, _base("sdk", **{"bin/run": script}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert _caveat_places(_removed(result)) == {"bin/run:3"}


def test_a_script_uv_runs_is_a_python_script(repo):
    script = "#!/usr/bin/env -S uv run --script\n# /// script\n# ///\nfrom svc.builders import build\nagent = build([])\n"
    base = commit(repo, _base("sdk", **{"bin/run": script}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    assert _caveat_places(_removed(result)) == {"bin/run:5"}


@pytest.mark.parametrize(
    ("first", "python"),
    [
        ("#!/usr/bin/env -S uv run --script", True),
        ("#!/usr/bin/env -S uv run -s", True),
        ("#!/usr/bin/env -Suv run --script", True),
        ("#!/usr/bin/env -S uv run --quiet --with rich --script", True),
        ("#!/usr/bin/env -S uv --quiet run --gui-script\r", True),
        ("#!/usr/local/bin/uv run", True),
        ("#!/usr/bin/env -S uv run --quiet", True),
        ("#!/usr/bin/env pypy3", True),
        ("#!/usr/bin/env -S uv run python", True),
        # Another program uv runs, and no uv at all: read as Python, one that
        # does not parse would leave every search of the repository open.
        ("#!/usr/bin/env -S uv run bash", False),
        ("#!/usr/bin/env -S uv run --with rich bash", False),
        ("#!/usr/bin/env -S uv tool run ruff", False),
        ("#!/usr/bin/env -S louv run --script", False),
        ("#!/bin/sh", False),
        ("uv run --script", False),
    ],
)
def test_a_shebang_that_runs_python(first, python):
    assert application_evidence._python_script(f"{first}\nrun --script\n".encode()) is python


def _searchable(python: dict[str, str], texts: dict[str, str] | None = None):
    """An index of ``python`` beside the issue's builder, and of the config and notebook files ``texts``."""

    files = {"svc/__init__.py": "", "svc/builders.py": SDK_BUILDERS, **python}
    index = build_index(
        [(path, path, len(content)) for path, content in files.items()],
        lambda pending: {path: files[path] for path, _, _ in pending},
        is_test=lambda path: False,
        read_heads=lambda pending: {},
    )
    assert index.incomplete is None
    index.text_files = [(path, path, len(content)) for path, content in (texts or {}).items()]
    index.read_texts = lambda pending: {path: (texts or {})[path] for path, _, _ in pending}
    return index


#: Code that made a loop of the caller search cost the square of what it read,
#: or more: ``n -> (Python files, config and notebook files)``.
GROWING = {
    "aliases_last_to_first": lambda n: (
        {"lib.py": "from svc.builders import build as x0\n" + "".join(f"x{i + 1} = x{i}\n" for i in reversed(range(n)))}, {}
    ),
    "a_long_dotted_string": lambda n: ({"main.py": "svc = '" + "a." * n + "b'\n"}, {}),
    "a_long_dotted_string_of_the_builder_s_name": lambda n: ({"main.py": "x = '" + "a.build." * n + "b'\n"}, {}),
    "a_long_dotted_word_in_a_config_file": lambda n: ({}, {"c.yaml": "a." * n + "b\n"}),
    "many_keys_in_a_config_file": lambda n: ({}, {"c.yaml": "run: svc.builders\n" + "build: x\n" * n}),
    "many_compose_builds": lambda n: ({}, {"docker-compose.yml": "run: svc.builders\n" + "  build: .\n" * n}),
    "many_compose_build_blocks": lambda n: (
        {}, {"compose.yaml": "run: svc.builders\n" + "  build:\n" + "    args: 1\n" * 49 + "    context: .\n" * n}
    ),
    "a_notebook_of_many_free_loads": lambda n: ({}, {"n.ipynb": _notebook("def f():\n" + "    x = build(builders)\n" * n)}),
    "a_long_key_in_a_config_file": lambda n: ({}, {"c.yaml": "run: svc.builders\n" + " " * n + "build: " + "x " * n + "\n"}),
    "a_long_dotted_import": lambda n: ({"main.py": "import " + "a." * n + "svc\n"}, {}),
    "a_long_attribute_chain": lambda n: ({"main.py": "import mypkg.svc as s\n\nx = s" + ".svc" * n + "\n"}, {}),
    "an_f_string_of_many_parts": lambda n: ({"main.py": "svc = 1\nx = f'" + "a{svc}" * n + "'\n"}, {}),
    "many_modules_loaded_by_a_computed_name": lambda n: (
        {"main.py": "import importlib\n" + "".join(f"m{i} = importlib.import_module(str({i}))\nm{i}.setup()\n" for i in range(n))}, {}
    ),
    "many_modules_on_the_way": lambda n: (
        {f"app/m{i}.py": f"import svc.builders\nimport app.m{(i + 1) % n}\nimport other.thing\n" for i in range(n)}, {}
    ),
    "many_magic_lines": lambda n: ({}, {"n.ipynb": _notebook("!echo hi there\n" * n)}),
}


@pytest.mark.parametrize("case", sorted(GROWING))
def test_the_search_costs_what_it_reads_once(case):
    def steps(n: int) -> int:
        index = _searchable(*GROWING[case](n))
        with _steps(5_000_000) as ran:
            _found, incomplete = index.outside_callers([("svc/builders.py", "build")], "svc")
            assert incomplete is None
            return ran()

    assert steps(160) < 2.4 * steps(80)


@pytest.mark.parametrize(
    ("pattern", "run"),
    [
        # Committed data: a hex dump, a token. Not a URL, but made of a scheme's characters.
        ("_URL", "deadbeef" * 5_000),
        ("_URL", "aB3-_x9Z" * 5_000),
        ("_URL", "https" * 8_000),
        ("_PERCENT_FIELD", "%" + "0" * 40_000),
        ("_PERCENT_FIELD", "%(" * 20_000),
    ],
)
def test_a_long_run_costs_a_pattern_its_length(pattern, run):
    # A millisecond; each took seconds, and a megabyte of it most of an hour.
    started = time.process_time()
    assert getattr(application_evidence, pattern).search(run) is None
    assert time.process_time() - started < 1


def test_a_run_of_combining_marks_costs_its_length():
    run = "e" + "\u0301\u0316" * 60_000
    started = time.process_time()
    application_evidence._normalized(run)
    assert time.process_time() - started < 1
    # Each name is still read as Python reads it.
    assert application_evidence._normalized("\uff53vc.builders caf\u0065\u0301") == "svc.builders caf\u00e9"


@pytest.mark.parametrize(
    ("text", "read"),
    [
        ("see https://svc.builders/build, git+ssh://svc.builders:build", False),
        ("HTTP://svc.builders/build", False),
        ("wss://svc.builders:build", False),
        ("sftp://svc.builders/build", False),
        ("see https://example.com then svc.builders:build", True),
        # #1148 review round 6: a URL ends at a quote, a comma or a bracket.
        ('x=["http://a/b","svc.builders:build"]', True),
        ("{'u':'http://a/b','f':'svc.builders:build'}", True),
        ("http://a/b,svc.builders:build", True),
        ("[docs](https://a/b)svc.builders:build", True),
        ("<https://a/b>svc.builders:build", True),
        # Not a scheme that names another host: code here.
        ("module://svc.builders", True),
        ("file://svc/builders.py", True),
        ("x+http://svc.builders", True),
    ],
)
def test_a_url_is_set_aside_and_what_follows_it_is_read(text, read):
    search = application_evidence._CallerSearch(_searchable({}), [("svc/builders.py", "build")])
    assert (search.spelled_module(text) is not None) is read


def test_a_caveat_claims_no_more_than_its_evidence(repo):
    # A string in a config file is no call: another agent may be built, and
    # the question is still about the call the comparison read.
    base = commit(repo, _base("sdk", **{"conf.yaml": "factory: svc.builders:build\n"}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    row = _removed(run(repo, base, head))
    for caveat in row["caveats"]:
        assert "in a file the comparison does not read may build another agent named 'records': the repository's conf.yaml:1 names " in caveat["reason"]
        assert reason_class(caveat["reason"]) == ELSEWHERE
    assert "records, as built by the call at svc/default_agent.py:3," in row["review_question"]
    assert "builds another" not in _text(repo, base, head)


#: #1148 review round 6: a name that is a parameter of the function it is read
#: in is not the module or the builder the file imports under it, and any other
#: use of that name still may be: ``code after the import -> the place's line``.
_NAMES = "from svc import builders\nfrom svc.builders import build\n"
PARAMETERS = {
    "a_module_s_name": ("def f(builders):\n    return list(builders)\n", None),
    "a_builder_s_name": ("def f(build):\n    return build()\n", None),
    "every_kind_of_parameter": ("def f(a, /, *build, **builders):\n    return build, builders\n", None),
    "a_keyword_only_parameter": ("async def f(*, builders):\n    return builders\n", None),
    "a_method_s": ("class A:\n    def __init__(self, builders):\n        self.x = builders\n", None),
    "a_lambda_s": ("f = lambda builders: list(builders)\n", None),
    "an_enclosing_function_s": ("def f(builders):\n    def g():\n        return builders\n    return g\n", None),
    "read_in_a_class_in_the_function": ("def f(builders):\n    class A:\n        x = builders\n        def m(self):\n            return builders\n", None),
    "imported_only_in_a_function_inside_it": ("def f(builders):\n    def g():\n        from svc import builders\n    return list(builders)\n", None),
    "read_in_a_method_of_a_class_that_binds_it": (
        "def f(builders):\n    class A:\n        builders = 1\n        def m(self):\n            return builders\n", None
    ),
    "a_parameter_assigned_again": ("def f(builders=None):\n    builders = builders or []\n    return builders\n", None),
    "read_in_a_comprehension": ("def f(builders):\n    return [b for b in builders]\n", None),
    # A default value, an annotation and a decorator are read outside it.
    "its_default_value": ("def f(builders=builders):\n    return 1\n", 3),
    "a_keyword_only_default_value": ("def f(*, build=build):\n    return 1\n", 3),
    "a_lambda_s_default_value": ("f = lambda builders=builders: 1\n", 3),
    "its_annotation": ("def f(builders: Use[builders]):\n    return 1\n", 3),
    "its_decorator": ("@use(builders)\ndef f(builders):\n    return 1\n", 3),
    "its_return_annotation": ("def f(builders) -> Use[builders]:\n    return 1\n", 3),
    # The function makes the name something else.
    "imported_in_the_function": ("def f(builders=None):\n    from svc import builders\n    return builders\n", 5),
    "imported_in_a_function_inside_it": ("def f(builders):\n    def g():\n        from svc import builders\n        return builders\n", 6),
    "declared_global_inside_it": ("def f(builders):\n    def g():\n        global builders\n        return builders\n", 6),
    "declared_nonlocal_inside_it": ("def f(builders):\n    def g():\n        nonlocal builders\n        return builders\n", 6),
    "assigned_in_a_function_inside_it": ("def f(builders):\n    def g():\n        builders = 1\n        return builders\n", 6),
    "bound_in_a_class_inside_it": ("def f(builders):\n    class A:\n        builders = 1\n        x = builders\n", 6),
    # Not a parameter of a function it is read in.
    "another_local": ("def f():\n    builders = 1\n    return builders\n", 5),
    "a_parameter_of_another_function": ("def f(builders):\n    return 1\n\ndef g():\n    return builders\n", 7),
    "a_class_attribute_of_the_name": ("class A:\n    def m(self):\n        return builders\n", 5),
    "the_module_passed_in": ("def f(builders):\n    return builders\n\nf(builders)\n", 6),
    "the_module_passed_by_name": ("def f(builders):\n    return builders\n\nf(builders=builders)\n", 6),
}


@pytest.mark.parametrize("case", sorted(PARAMETERS))
def test_a_parameter_is_not_what_the_file_imports_under_its_name(case):
    code, line = PARAMETERS[case]
    found, incomplete = _searchable({"main.py": _NAMES + code}).outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.place for item in found] == ([] if line is None else [f"main.py:{line}"]) and incomplete is None


def test_the_files_that_call_a_builder_come_first(repo):
    spelled = "x = 'svc.builders:build'\n"
    callers = {
        "m.py": "from svc import builders as b\n\nb.build([])\n",
        "n.py": "found.builders.build([])\n",
        "z.py": "from svc.builders import build\n\nbuild([])\n",
    }
    others = {"a.py": spelled, "b.py": spelled, "c.py": "from svc.builders import build\n\nprint(build)\n"}
    base = commit(repo, _base("sdk", **callers, **others, **{"conf.yaml": "x: svc.builders:build\n"}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    found, _ = _index(repo, head).outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.path for item in found] == ["m.py", "n.py", "z.py", "a.py", "b.py", "c.py", "conf.yaml"]
    (reason,) = {caveat["reason"] for caveat in _removed(run(repo, base, head))["caveats"]}
    assert reason.endswith(
        ": the repository's m.py:3 uses b.build; the repository's n.py:1 uses builders.build; "
        "the repository's z.py:3 calls build; and 4 more."
    )


@pytest.mark.parametrize(
    ("callers", "place"),
    [
        ({"main.py": MAIN}, "main.py:3"),
        # The first of them: the one that calls it.
        ({"main.py": MAIN, "a.py": "x = 'svc.builders:build'\n", "z.yaml": "x: svc.builders:build\n"}, "main.py:3"),
        ({"app/(group)/x.py": MAIN}, "app/(group)/x.py:3"),
        ({"notebooks/My Demo.ipynb": "notebook"}, "notebooks/My Demo.ipynb:1"),
        ({"bin/a b": "#!/usr/bin/env python\n" + MAIN}, "bin/a b:4"),
    ],
)
def test_a_caveat_is_placed_where_the_call_was_found(repo, callers, place):
    notebook = _notebook("from svc.builders import build", "build([])")
    callers = {path: notebook if source == "notebook" else source for path, source in callers.items()}
    base = commit(repo, _base("sdk", **callers))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert _caveat_places(_removed(result)) == {place}
    summary = result["summary"]
    assert [caveat["at"] for caveat in summary["caveats"]] == [place]
    # The headline too: what was not read is that file, not the builder's.
    (finding,) = summary["findings"]
    assert (finding["first_unresolved"]["at"], finding["read_same"]["at"]) == (place, place)
    assert f"records [partial]: -delete_record (not read beyond {place}; 1 caveat below)" in _text(repo, base, head)


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_a_caveat_follows_the_builder_s_file_where_it_moved(repo, framework):
    """The base's only other call, in a notebook the change deletes, while the builder's file is renamed exactly:
    the reason recorded at its old path is still about the row, which states its removal with it."""

    notebook = _notebook("from svc.builders import build", "build([])")
    base = commit(repo, _base(framework, **{"demo.ipynb": notebook}))
    moved = {
        "svc/builders.py": None,
        "svc/agent_builders.py": BUILDERS[framework],
        "svc/default_agent.py": AFTER.replace("svc.builders", "svc.agent_builders"),
        "demo.ipynb": None,
    }
    head = commit(repo, moved)
    result = run(repo, base, head)
    assert [(move["base_source"], move["head_source"]) for move in result["source_correspondence"]] == [
        ("builders.py", "agent_builders.py")
    ]
    row = _removed(result)
    assert (result["comparison_status"], row["change"], row["agent_source"]) == ("partial", "removed", "agent_builders.py")
    assert [(caveat["side"], caveat["at"]) for caveat in row["caveats"]] == [("base", "demo.ipynb:1")]


#: #1148 review round 6: a package above the builder that may hand it on
#: without binding it: ``svc/__init__.py``, ``main.py``, ``main.py``'s place.
_STUB = "import lazy_loader as lazy\n\n__getattr__, __dir__, __all__ = lazy.attach_stub(__name__, __file__)\n"
_FROM = "from svc import build\n\nagent = build([])\n"
LAZY = {
    "a_stub": (_STUB, _FROM, "main.py:1"),
    "a_stub_s_attribute": (_STUB, "import svc\n\nagent = svc.build([])\n", "main.py:3"),
    "a_getattr_of_another_module_s": ("from lib.lazy import find\n\ndef __getattr__(name):\n    return find(__name__, name)\n", _FROM, "main.py:1"),
    "a_getattr_assigned": ("from lib.lazy import lazy_exports\n\n__getattr__ = lazy_exports(__name__)\n", _FROM, "main.py:1"),
    "a_name_only_annotated": (f"from typing import Any\n\nbuild: Any\n{_STUB}", _FROM, "main.py:1"),
    "under_another_name": (_STUB, "from svc import build as make\n\nagent = make([])\n", "main.py:1"),
    # Not the builder: another name, another package, or a name the package binds.
    "another_name": (_STUB, "from svc import other\n\nprint(other)\n", None),
    "another_package": (_STUB, "from lib import build\n\nagent = build([])\n", None),
    "another_package_s_attribute": (_STUB, "import lib\n\nagent = lib.build([])\n", None),
    "a_function_of_the_package_s_own": ("def build(x):\n    return x\n", _FROM, None),
    "a_name_the_package_imports": ("from lib import build\n", _FROM, None),
    "a_name_the_package_assigns": ("build = other = None\n", _FROM, None),
    "nothing_imported": (_STUB, "import svc\n\nprint(svc.__name__)\n", None),
}


@pytest.mark.parametrize("case", sorted(LAZY))
def test_a_builder_s_own_name_read_from_a_package_above_it_is_a_caller(repo, case):
    init, main, place = LAZY[case]
    base = commit(repo, _base("sdk", **{"svc/__init__.py": init, "main.py": main}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == ("compared" if place is None else "partial")
    assert _caveat_places(_removed(result)) == (set() if place is None else {place})


@pytest.mark.parametrize(
    ("files", "places"),
    [
        # A package further above it, absolute, relative, and under a source directory.
        ({"app/__init__.py": _STUB, "main.py": "from app import build\n"}, ["main.py:1"]),
        ({"app/__init__.py": _STUB, "app/main.py": "from . import build\n"}, ["app/main.py:1"]),
        # No package file to hand it on, and a module of that name.
        ({"main.py": "from app import build\n"}, []),
        ({"app/__init__.py": _STUB, "app/build.py": "x = 1\n", "main.py": "from app import build\n"}, []),
    ],
)
def test_a_package_further_above_the_builder_may_hand_it_on(files, places):
    index = _searchable({"app/svc/__init__.py": "", "app/svc/builders.py": SDK_BUILDERS, **files})
    found, incomplete = index.outside_callers([("app/svc/builders.py", "build")], "app/svc")
    assert [item.place for item in found] == places and incomplete is None


#: #1148's second review: links outside the scope, ``path -> target``, and the one that leads to a builder.
LINKS = {
    "to_its_package": ({"services/a/svc": "../../svc"}, "services/a/svc is a link to svc"),
    "to_its_module": ({"app/agent_lib.py": "../svc/builders.py"}, "app/agent_lib.py is a link to svc/builders.py"),
    "to_a_module_that_re_exports_it": ({"app/x.py": "../lib/api.py"}, "app/x.py is a link to lib/api.py"),
    "to_a_directory_above_it": ({"app/all": ".."}, "app/all is a link to the root"),
    "to_another_link": ({"app/one": "two", "app/two": "../svc"}, "app/one is a link to svc"),
    "through_another_link": ({"shared": ".", "app/svc": "../shared/svc"}, "app/svc is a link to svc"),
    "back_out_of_a_link": ({"jump": "deep/er", "app/s": "../jump/../../svc"}, "app/s is a link to svc"),
    # Read without following it, the second would lead to ``svc``.
    "back_out_of_a_link_elsewhere": ({"jump": "other/far", "app/s": "../jump/../svc"}, None),
    "to_a_document": ({"CLAUDE.md": "AGENTS.md"}, None),
    "to_other_code": ({"app/lib": "../other"}, None),
    "to_another_module_of_its_package": ({"app/x.py": "../svc/other.py"}, None),
    # Written on Windows (#1148 review round 8).
    "with_backslashes": ({"app/lib": "..\\svc"}, "app/lib is a link to svc"),
}
#: Links whose path in the repository is not known, by #1250's shared reading
#: (round 10): out of the repository (which a path may come back into), in a
#: loop, or to an absolute path, a drive-relative one included. One by a name
#: an import may use leaves the search open; one no import may name does not.
UNKNOWN_LINKS = {
    "out_of_the_repository": ({"ext": "../elsewhere/svc", "abs": "/opt/svc"}, "abs"),
    "in_a_circle": ({"a": "b", "b": "a", "c": "c/d"}, "a"),
    "to_an_absolute_path": ({"services/a/svc": "/srv/app/svc", "w": "C:\\app\\svc", "u": "\\\\host\\svc"}, "services/a/svc"),
    "to_a_drive_relative_path": ({"app/svc": "C:svc"}, "app/svc"),
    "named_as_no_import_may": ({"docs/logo.png": "/srv/logo.png", "bin/run-agent": "../../tools/run", "my-lib": "/opt/lib"}, None),
}


@pytest.mark.parametrize("case", sorted(LINKS))
def test_a_link_that_leads_to_a_builder_leaves_the_search_open(case):
    links, named = LINKS[case]
    index = _searchable({"lib/api.py": "from svc.builders import build\n"})
    index.links = [(path, path, len(target)) for path, target in links.items()]
    index.read_links = lambda pending: {path: links[path] for path, _, _ in pending}
    expected = None if named is None else f"{named}, which is not followed"
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], expected)


@pytest.mark.parametrize("case", sorted(UNKNOWN_LINKS))
def test_a_link_whose_path_is_not_known_leaves_the_search_open_by_an_importable_name(case):
    links, named = UNKNOWN_LINKS[case]
    index = _searchable({"lib/api.py": "from svc.builders import build\n"})
    index.links = [(path, path, len(target)) for path, target in links.items()]
    index.read_links = lambda pending: {path: links[path] for path, _, _ in pending}
    expected = None if named is None else f"where the link {named} leads is not known"
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], expected)


def test_a_link_is_importable_as_the_uses_search_reads_it():
    """The caller search's copy of the uses search's test (it cannot import that module) reads the same."""

    names = ["svc", "app/svc", "x.py", "x.pyw", "x.cpython-312-darwin.so", "x.pyd", "x.pyc", "my-lib", "docs/logo.png",
             "bin/run-agent", "README.md", "1x", "_p", "a.b.py", "pkg.py.bak", ""]
    assert [_importable_link(name) for name in names] == [_importable(name) for name in names]


@pytest.mark.parametrize("size", [3, 5000])
def test_a_link_that_is_not_read_leaves_the_search_open(size):
    index = _searchable({})
    index.links = [("app/svc", "app/svc", size)]
    index.read_links = lambda pending: {} if size == 3 else {path: "../svc" for path, _, _ in pending}
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], "where the link app/svc leads is not known")


def test_more_links_than_are_read_leave_the_search_open(monkeypatch):
    monkeypatch.setattr(application_evidence, "MAX_LINKS", 2)
    index = _searchable({})
    links = {"a": "b.md", "c": "d.md", "e": "f.md"}
    index.links = [(path, path, len(target)) for path, target in links.items()]
    index.read_links = lambda pending: {path: links[path] for path, _, _ in pending}
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], "the repository holds more than 2 links")
    del links["e"]
    index.links.pop()
    index._callers.clear()
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], None)


@pytest.mark.parametrize(
    ("steps", "said"),
    [(12, None), (11, "where the link jump leads is not known"), (8, "where the link app/s leads is not known")],
)
def test_links_are_followed_only_so_far(monkeypatch, steps, said):
    """Every link together walks at most ``MAX_LINK_STEPS`` parts; one not followed within them leaves the search open."""

    monkeypatch.setattr(application_evidence, "MAX_LINK_STEPS", steps)
    index = _searchable({})
    # ``app/s`` walks app, s, .., jump, deep, er, .., .., other: nine parts;
    # then ``jump`` walks jump, deep, er: three.
    links = {"app/s": "../jump/../../other", "jump": "deep/er"}
    index.links = [(path, path, len(target)) for path, target in links.items()]
    index.read_links = lambda pending: {path: links[path] for path, _, _ in pending}
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], said)


#: Links that cost the most to follow: ``shape -> (links, why the search stays open)``.
COSTLY_LINKS = {
    # Each through the next: the last 40 lead to the package within the
    # system's bound, the rest through more links than it follows.
    "a_chain": (
        {**{f"l{n}": f"l{n + 1}" for n in range(3_000)}, "l3000": "svc"},
        # Past the 40 links the system follows, where it leads is not known (#1250's shared reading).
        "where the link l0 leads is not known",
    ),
    # Deep targets, each walked in full (2,002 parts), within the bound...
    "deep_targets": ({f"l{n:03}": "a/" * 2_000 + "svc" for n in range(99)}, None),
    # ...and so many that the hundredth is past it: where it leads is not known.
    "many_deep_targets": (
        {f"l{n:03}": "a/" * 2_000 + "svc" for n in range(500)},
        "where the link l099 leads is not known",
    ),
}


@pytest.mark.parametrize("shape", sorted(COSTLY_LINKS))
def test_many_links_cost_what_they_read(shape):
    links, said = COSTLY_LINKS[shape]
    index = _searchable({})
    index.links = [(path, path, len(target)) for path, target in links.items()]
    index.read_links = lambda pending: {path: links[path] for path, _, _ in pending}
    started = time.process_time()
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], said)
    assert time.process_time() - started < 5


def test_a_link_leads_only_where_the_system_would_follow_it():
    led_to = application_evidence._led_to
    assert led_to("app/l", {"app/l": "a/" * 100 + "svc"}, [10**6]) == "app/" + "a/" * 100 + "svc"
    # Longer than any path the system resolves, out of the repository, or a loop.
    assert led_to("l", {"l": "a/" * 2_100 + "svc"}, [10**6]) is None
    assert led_to("l", {"l": "../svc"}, [10**6]) is None
    assert led_to("l", {"l": "/svc"}, [10**6]) is None
    assert led_to("l", {"l": "C:\\svc"}, [10**6]) is None
    assert led_to("l", {"l": "\\svc"}, [10**6]) is None
    assert led_to("app/l", {"app/l": "..\\svc\\x"}, [10**6]) == "svc/x"
    assert led_to("l", {"l": "l/x"}, [10**6]) is None
    # Through 40 links, as the system follows them, and not 41.
    chain = {f"l{n}": f"l{n + 1}" for n in range(40)}
    assert led_to("l0", {**chain, "l40": "svc"}, [10**6]) is None
    assert led_to("l1", {**chain, "l40": "svc"}, [10**6]) == "svc"
    # Past its budget, not known; the budget is shared by every link.
    budget = [4]  # a, b (a link), .., c
    assert led_to("a/b", {"a/b": "../c"}, budget) == "c" and budget == [0]
    assert led_to("a/b", {"a/b": "../c"}, budget) is application_evidence._UNFOLLOWED


@pytest.mark.parametrize("framework", ["sdk", "adk"])
@pytest.mark.parametrize("linked", [True, False])
def test_a_builder_called_through_a_link_is_not_compared(repo, framework, linked):
    """The link's own blob is read: what it leads to is never opened, so one that leads nowhere on disk is no less read."""

    code = "from .svc.builders import build, delete_record\n\nagent = build([delete_record])\n"
    (repo / "services/a").mkdir(parents=True)
    (repo / "services/a/svc").symlink_to("../../svc" if linked else "../../docs")
    (repo / "CLAUDE.md").symlink_to("AGENTS.md")
    (repo / "tests").mkdir()
    (repo / "tests/svc").symlink_to("../svc")
    base = commit(repo, _base(framework, **{"AGENTS.md": "x\n", "services/a/__init__.py": "", "services/a/main.py": code}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head, "--scope", "svc")
    row = _removed(result)
    assert (result["comparison_status"], row["change"]) == ("partial" if linked else "compared", "removed")
    assert any("services/a/svc is a link to svc, which is not followed" in caveat["reason"] for caveat in row["caveats"]) is linked
    # Placed at the builder: nothing was found to place it at.
    assert _caveat_places(row) == ({f"svc/builders.py:{13 if framework == 'sdk' else 11}"} if linked else set())


def test_a_relative_import_names_one_package():
    """``from . import build`` in ``svc`` is no other ``svc``'s ``build``, which an absolute import may be."""

    files = {
        "app/svc/__init__.py": _STUB, "app/svc/builders.py": SDK_BUILDERS,
        "svc/__init__.py": _STUB, "svc/run.py": "from . import build\n\nbuild([])\n",
    }
    for source, places in ((files["svc/run.py"], []), ("from svc import build\n", ["svc/run.py:1"])):
        index = _searchable({**files, "svc/run.py": source})
        found, incomplete = index.outside_callers([("app/svc/builders.py", "build")], "app")
        assert [item.place for item in found] == places and incomplete is None


#: What each of several builders is called by, and by what may call any of them.
MANY = {
    **{f"app/b{n}.py": f"def build_{n}(tools):\n    return tools\n" for n in range(8)},
    **{f"lib/m{n}.py": "import sys\n\nprint(sys.argv)\n" for n in range(60)},
    "app/__init__.py": "from .b0 import build_0\n",
    "lib/api.py": "from app.b1 import build_1 as make\nfrom app import b2, b3\n",
    "run/one.py": "from app.b0 import build_0\n\nbuild_0([])\n",
    "run/two.py": "from lib.api import make, b2\n\nmake([])\nb2.build_2([])\n",
    "run/each.py": "try:\n    from app import b3 as b\nexcept ImportError:\n    from app import b4 as b\n\nb.build_3([])\nb.build_4([])\n",
    "run/any.py": "import importlib, sys\n\nx = importlib.import_module(sys.argv[1])\nx(x)\n",
    "run/text.py": "x = 'app.b5:build_5'\ny = 'app.b6:other'\n",
}


def _asked(among: bool) -> tuple[list, int]:
    """What each builder's search finds, and how many times a file is parsed for them."""

    index = _searchable(MANY)
    sets = [[(f"app/b{n}.py", f"build_{n}")] for n in range(8)] + [[("app/b5.py", "build_5"), ("app/b6.py", "build_6")]]
    every = [builder for builders in sets for builder in builders] if among else []
    parsed: list[str] = []
    parse = application_evidence.parse_python
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(application_evidence, "parse_python", lambda *args, **rest: parsed.append("") or parse(*args, **rest))
        found = [index.outside_callers(builders, "app", among=every) for builders in sets]
    return found, len(parsed)


def test_many_builders_are_searched_for_together_and_found_apart():
    alone, together = _asked(among=False), _asked(among=True)
    assert [[(item.place, item.text) for item in found] for found, _ in together[0]] == [
        [(item.place, item.text) for item in found] for found, _ in alone[0]
    ]
    places = [sorted(item.place for item in found) for found, _ in together[0]]
    assert places == [
        ["run/any.py:3", "run/one.py:3"],
        ["run/any.py:3", "run/two.py:3"],
        ["run/any.py:3", "run/two.py:4"],
        # A name two imports bind is either module.
        ["run/any.py:3", "run/each.py:6"],
        ["run/any.py:3", "run/each.py:7"],
        ["run/any.py:3", "run/text.py:1"],
        ["run/any.py:3"],
        ["run/any.py:3"],
        ["run/any.py:3", "run/text.py:1"],
    ]
    # Nine searches of every file, against one and the few files it named.
    assert alone[1] > 9 * 60 and together[1] < 2 * alone[1] / 9


def test_many_builders_searched_for_together_in_vain_are_searched_for_apart(monkeypatch):
    """Together their re-exports pass through more rounds than are followed: each alone is still searched."""

    monkeypatch.setattr(application_evidence, "MAX_CARRIER_ROUNDS", 2)
    files = {"svc/b.py": "def build_2(tools):\n    return tools\n", "run.py": "from svc.b import build_2\n\nbuild_2([])\n"}
    # Read in order, each from the next: a round for each.
    files |= {f"lib/z{n}.py": f"from lib.z{n + 1} import make\n" for n in range(4)}
    files["lib/z4.py"] = "from svc.builders import build as make\n"
    index = _searchable(files)
    builders = [("svc/builders.py", "build"), ("svc/b.py", "build_2")]
    found, incomplete = index.outside_callers([builders[1]], "svc", among=builders)
    assert [item.place for item in found] == ["run.py:3"] and incomplete is None
    assert index.outside_callers([builders[0]], "svc", among=builders) == (
        [], "re-exports of the builder pass through more than 2 rounds"
    )


def _readable(python: dict[str, str], texts: dict[str, str] | None = None):
    """``_searchable``, with each script's first line read, so a script with a Python shebang is searched."""

    files = {"svc/__init__.py": "", "svc/builders.py": SDK_BUILDERS, **python}
    index = build_index(
        [(path, path, len(content)) for path, content in files.items()],
        lambda pending: {path: files[path] for path, _, _ in pending},
        is_test=lambda path: False,
        read_heads=lambda pending: {path: files[path].encode().split(b"\n", 1)[0] for path, _, _ in pending},
    )
    assert index.incomplete is None
    index.text_files = [(path, path, len(content)) for path, content in (texts or {}).items()]
    index.read_texts = lambda pending: {path: (texts or {})[path] for path, _, _ in pending}
    return index


#: #1148 review round 9: a builder's alias bound in any file the search reads as
#: Python, ``file -> its text``, then called under that alias by a notebook that
#: runs it or a module that imports it.
ALIAS = "from svc.builders import build as mk, read_record, delete_record\n"
GLOBAL_ALIAS = "def _l():\n    global mk\n    from svc.builders import build as mk\n_l()\n"
ALIASED = {
    "a_script": ("setup", "#!/usr/bin/env python\n" + ALIAS),
    "a_pyw_file": ("setup.pyw", ALIAS),
    "an_ipython_startup_file": (".ipython/profile_default/startup/00.py", ALIAS),
    "a_function_s_global": ("setup.py", GLOBAL_ALIAS),
    "a_function_s_global_assignment": ("setup.py", "from svc import builders\n\ndef _l():\n    global mk\n    mk = builders.build\n_l()\n"),
    "a_notebook": ("setup.ipynb", _notebook(ALIAS)),
}


@pytest.mark.parametrize("case", sorted(ALIASED))
def test_an_alias_bound_in_any_file_the_search_reads_is_a_builder_s_name(case):
    path, text = ALIASED[case]
    notebooks = {"demo.ipynb": _notebook("mk([read_record, delete_record])")}
    texts = {**notebooks, **({path: text} if path.endswith(".ipynb") else {})}
    index = _readable({} if path.endswith(".ipynb") else {path: text}, texts)
    found, incomplete = index.outside_callers([("svc/builders.py", "build")], "svc")
    assert incomplete is None
    assert ("demo.ipynb", "uses mk, which nothing in the notebook surely binds before it (code cell 1, line 1)") in [
        (item.path, item.text) for item in found
    ]


#: #1148 review rounds 9 and 10, end to end for both frameworks: ``extra files -> (the caveat's
#: place, its reason)``. A notebook's kernel is filled by a startup file, which is no place of its
#: own (it binds the builder, and calls nothing), so each case's place is the rule under test.
STARTUP = {".ipython/profile_default/startup/00.py": IMPORT_ALL}
CALL_MK = "from lib import mk\nfrom svc.builders import read_record, delete_record\nx = mk([read_record, delete_record])\n"
ROUND_9 = {
    # Finding 1: a binding that does not give the load its value.
    "a_binding_in_a_later_cell": (
        {**STARTUP, "demo.ipynb": _notebook(CALL_BOTH, "build = None")},
        ("demo.ipynb:1", "uses build, which nothing in the notebook surely binds before it (code cell 1, line 1)"),
    ),
    "a_class_body_seen_from_a_method": (
        {**STARTUP, "demo.ipynb": _notebook("class H:\n    build = None\n    def go(self):\n        return " + CALL_BOTH, "H().go()")},
        ("demo.ipynb:1", "uses build, which nothing in the notebook surely binds before it (code cell 1, line 4)"),
    ),
    "the_kernel_read_by_its_key": (
        {**STARTUP, "demo.ipynb": _notebook("globals()['build']([read_record, delete_record])")},
        ("demo.ipynb:1", "reads the kernel's namespace (globals()) by a name that may be a builder's (code cell 1, line 1)"),
    ),
    # Finding 2: an alias bound where only a .py module's top level was read.
    "an_alias_from_a_pyw_file": (
        {"lib.pyw": "from svc.builders import build as mk\n", "main.py": CALL_MK},
        ("main.py:3", "calls mk"),
    ),
    "an_alias_a_function_makes_global": ({"lib.py": GLOBAL_ALIAS, "main.py": CALL_MK}, ("main.py:3", "calls mk")),
    # Round 10: builtins read by a builder's name, which code outside the repository may fill.
    "builtins_read_by_a_builder_s_name": (
        {"demo.ipynb": _notebook("import builtins\n" + IMPORT_ALL.replace("build, ", "") + "builtins." + CALL_BOTH)},
        ("demo.ipynb:1", "reads builtins.build, which code outside the repository may put in builtins (code cell 1, line 3)"),
    ),
    "a_builder_imported_from_builtins": (
        {"main.py": "from builtins import build\nfrom svc.builders import read_record, delete_record\nx = " + CALL_BOTH + "\n"},
        ("main.py:1", "imports build from builtins, which code outside the repository may put in builtins"),
    ),
}


@pytest.mark.parametrize("framework", ["sdk", "adk"])
@pytest.mark.parametrize("case", sorted(ROUND_9))
def test_round_9_callers_are_found_for_both_frameworks(repo, framework, case):
    extra, (place, said) = ROUND_9[case]
    base = commit(repo, _base(framework, **extra))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert (row["change"], _caveat_places(row)) == ("removed", {place})
    assert f"the repository's {place} {said}" in row["caveats"][0]["reason"]


@pytest.mark.parametrize(
    ("lib", "imported"),
    [
        ("lib.py", "mk"),
        ("lib.pyw", "mk"),  # Windows imports one.
        ("lib.py", "build"),
    ],
)
def test_a_module_that_binds_the_builder_through_global_re_exports_it(lib, imported):
    bound = GLOBAL_ALIAS if imported == "mk" else GLOBAL_ALIAS.replace(" as mk", "").replace("global mk", "global build")
    files = {lib: bound if lib.endswith(".py") else ALIAS, "main.py": f"from lib import {imported}\n\nx = {imported}([])\n"}
    found, incomplete = _readable(files).outside_callers([("svc/builders.py", "build")], "svc")
    assert ([item.place for item in found], incomplete) == (["main.py:3"], None)


def test_a_search_within_others_settles_the_modules_that_bind_only_a_module_on_the_way():
    """``a/__init__.py`` binds no builder, only a module on the way to one (``import plug.p as mm``),
    which puts its package on the way too: a link to it leaves each agent's search open, within the
    search for all of them as alone (#1148 review round 8)."""

    files = {
        "a/__init__.py": "import plug.p as mm\n", "plug/__init__.py": "", "plug/p.py": "def build(tools):\n    return tools\n",
        "b/__init__.py": "", "b/x.py": "def g(tools):\n    return tools\n",
    }

    def index():
        searched = _searchable(files)
        searched.links = [("lnk.py", "lnk.py", 1)]
        searched.read_links = lambda pending: {path: "a" for path, _, _ in pending if path == "lnk.py"}
        return searched

    builders = [("plug/p.py", "build"), ("b/x.py", "g")]
    alone = index().outside_callers(builders[:1], "plug")
    assert alone == ([], "lnk.py is a link to a, which is not followed")
    assert index().outside_callers(builders[:1], "plug", among=builders) == alone


def test_the_agents_of_a_comparison_are_searched_for_together(repo, monkeypatch):
    asked = []
    searched = application_evidence.EvidenceIndex.outside_callers

    def outside_callers(self, builders, scope, *, among=()):
        asked.append((sorted(builders), sorted(set(among))))
        return searched(self, builders, scope, among=among)

    monkeypatch.setattr(application_evidence.EvidenceIndex, "outside_callers", outside_callers)
    other = SDK_BUILDERS.replace("def build(", "def make(").replace('"records"', '"others"')
    use = "from svc.others import make, read_record\n\nothers = make([read_record])\n"
    base = commit(repo, _base("sdk", **{"svc/others.py": other, "svc/use.py": use, "main.py": MAIN}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    assert _caveat_places(_removed(run(repo, base, head))) == {"main.py:3"}
    every = [("svc/builders.py", "build"), ("svc/others.py", "make")]
    assert sorted(asked) == sorted(([builder], every) for builder in every for _side in "ab")


def test_the_search_keeps_no_syntax_tree(monkeypatch):
    # One tree is a hundred times its file's size, and every file that spells
    # a word on the way to a builder is parsed.
    index = _searchable({f"app/m{n}.py": f"import svc.builders\n\nx{n} = svc\n" for n in range(30)})
    alive: list[int] = []
    trees: list[weakref.ref] = []
    parse = application_evidence.parse_python

    def parsed(*args, **kwargs):
        tree = parse(*args, **kwargs)
        trees.append(weakref.ref(tree))
        gc.collect()
        alive.append(sum(ref() is not None for ref in trees))
        return tree

    monkeypatch.setattr(application_evidence, "parse_python", parsed)
    found, incomplete = index.outside_callers([("svc/builders.py", "build")], "svc")
    assert len(found) == 30 and incomplete is None
    assert len(trees) >= 60 and max(alive) <= 2


#: What the search finds by looking a name up: ``Python files -> places``, for
#: ``svc/builders.py``'s ``build`` searched for outside ``svc``.
LOOKED_UP = {
    # A name longer than any path of the repository matches by its end, unless
    # it starts with one of the repository's own top-level names.
    "a_long_prefix_on_an_import": ({"main.py": "import mypkg.a.b.c.svc.builders as b\n\nb.build([])\n"}, ["main.py:3"]),
    "a_long_prefix_in_a_string": ({"main.py": "x = 'mypkg.a.b.c.svc.builders:build'\n"}, ["main.py:1"]),
    "a_long_name_of_the_repository_s_own": ({"main.py": "x = 'svc.a.b.c.svc.builders:build'\n"}, []),
    # A module another module binds, named through it.
    "a_module_re_exported_and_named_in_a_string": (
        {"lib.py": "from svc import builders as b\n", "main.py": "x = find('lib:b')\n"}, ["main.py:1"]
    ),
    # What an assignment gives on: its value, not what calling it returns.
    "a_builder_given_by_an_annotated_assignment": (
        {"lib.py": "from svc.builders import build\n\nmake: object = build\n", "main.py": "from lib import make\n\nmake([])\n"},
        ["main.py:3", "lib.py:3"],
    ),
    "a_builder_given_by_an_augmented_assignment": (
        {"lib.py": "from svc.builders import build\n\nREG = []\nREG += [build]\n", "main.py": "from lib import REG\n\nREG[0]([])\n"},
        ["lib.py:4", "main.py:3"],
    ),
    "an_agent_a_call_returned": (
        {"lib.py": "from svc.builders import build\n\nagent = build([])\n", "main.py": "from lib import agent\n\nprint(agent)\n"},
        ["lib.py:3"],
    ),
    # A module loaded by a computed name, where any one use of it counts.
    "a_loaded_module_handed_on_then_read": (
        {"main.py": "import importlib\n\nm = importlib.import_module(name)\nprint(m)\nm.setup()\n"}, ["main.py:3"]
    ),
    "a_loaded_module_read_then_handed_on": (
        {"main.py": "import importlib\n\nm = importlib.import_module(name)\nm.setup().x.y.z\nprint(m)\n"}, ["main.py:3"]
    ),
    "a_loaded_module_only_read": ({"main.py": "import importlib\n\nm = importlib.import_module(name)\nm.setup()\n"}, []),
}


@pytest.mark.parametrize("case", sorted(LOOKED_UP))
def test_the_search_finds_what_it_looks_up(case):
    python, places = LOOKED_UP[case]
    found, incomplete = _searchable(python).outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.place for item in found] == places and incomplete is None


#: A relative import that names no module (``from . import x``), in a package
#: above the scope ``app/svc``: the files beside it, and the place.
_RE_EXPORT = "from .svc.builders import build\n"
RELATIVE = {
    "a_builder_the_package_re_exports": ({"app/__init__.py": _RE_EXPORT, "app/main.py": "from . import build\n\nagent = build([])\n"}, "app/main.py:3"),
    "a_sibling_that_re_exports_it": ({"app/lib.py": _RE_EXPORT, "app/main.py": "from . import lib\n\nagent = lib.build([])\n"}, "app/main.py:3"),
    "a_package_handed_on": ({"app/main.py": "from . import svc\nfrom runner import run\n\nrun(svc)\n"}, "app/main.py:4"),
    "a_package_from_a_level_up": (
        {"app/jobs/__init__.py": "", "app/jobs/run.py": "from .. import svc\n\nb = svc.builders\nagent = b.build([])\n"},
        "app/jobs/run.py:3",
    ),
    "everything_the_package_binds": ({"app/__init__.py": _RE_EXPORT, "app/main.py": "from . import *\n\nagent = build([])\n"}, "app/main.py:1"),
    "a_sibling_that_reaches_no_builder": ({"app/lib.py": "x = 1\n", "app/main.py": "from . import lib\n\nprint(lib.x)\n"}, None),
}


@pytest.mark.parametrize("case", sorted(RELATIVE))
def test_a_relative_import_that_names_no_module_is_followed(repo, case):
    files, place = RELATIVE[case]
    before, after = BEFORE.replace("svc.builders", ".builders"), AFTER.replace("svc.builders", ".builders")
    package = {"app/__init__.py": "", "app/svc/__init__.py": "", "app/svc/builders.py": SDK_BUILDERS}
    base = commit(repo, {**package, "app/svc/default_agent.py": before, **files})
    head = commit(repo, {"app/svc/default_agent.py": after})
    result = run(repo, base, head, "--scope", "app/svc")
    assert result["comparison_status"] == ("compared" if place is None else "partial")
    assert _caveat_places(_removed(result)) == (set() if place is None else {place})


def test_a_directory_no_import_spells_is_still_a_word_of_a_notebook():
    index = _searchable({"my-app/builders.py": SDK_BUILDERS}, {"n.ipynb": _notebook("!python my-app/run.py\n")})
    found, _ = index.outside_callers([("my-app/builders.py", "build")], "my-app")
    assert [(item.path, "spells 'my-app'" in item.text) for item in found] == [("n.ipynb", True)]


#: #1250 review round 5: ordinary code an alias search that repeats until
#: nothing is new never finished on, in files that spell the builder.
ENDLESS = {
    "a_module_bound_to_its_own_attribute": "import svc\n\nsvc = svc.builders\n",
    "two_names_in_a_cycle": "import svc.builders as a\n\nb = a\na = b.builders\n",
    "a_loop_over_its_own_attribute": "from svc import builders\n\ndef up(builders):\n    while builders:\n        builders = builders.parent\n\nup(builders)\n",
    "a_name_reassigned_from_itself": "from svc.builders import build\n\nbuild = build or build\nmake = build\nbuild = make\n",
}


@pytest.mark.parametrize("case", sorted(ENDLESS))
def test_the_search_ends_on_names_bound_to_themselves(case):
    index = _searchable({"main.py": ENDLESS[case]})
    with _steps(200_000):
        found, incomplete = index.outside_callers([("svc/builders.py", "build")], "svc")
    assert [item.path for item in found] == ["main.py"] and incomplete is None


@pytest.mark.parametrize(("bound", "value"), [("MAX_FILES", 1), ("MAX_BYTES", 10), ("MAX_FILE_BYTES", 10)])
@pytest.mark.parametrize("args", [(), ("--scope", ".")])
def test_an_index_past_its_bounds_leaves_the_census_open(repo, monkeypatch, bound, value, args):
    monkeypatch.setattr(application_evidence, bound, value)
    base = commit(repo, _base("sdk"))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head, *args)
    assert result["comparison_status"] == "partial"
    reasons = [caveat["reason"] for caveat in _removed(result)["caveats"]]
    assert any("constructor caller census is not established" in reason and "the search did not finish" in reason for reason in reasons)


def test_a_re_export_chain_past_the_round_bound_leaves_the_census_open(repo):
    # lib/z00 re-exports from lib/z01 … lib/z19 from svc.builders: read in
    # path order, each round settles one more link, so 20 links pass the
    # 16-round bound.
    files = {"lib/__init__.py": ""}
    for index in range(20):
        source, name = ("svc.builders", "build") if index == 19 else (f"lib.z{index + 1:02d}", "make")
        files[f"lib/z{index:02d}.py"] = f"from {source} import {name} as make\n"
    files["main.py"] = "from lib.z00 import make\n\nagent = make([])\n"
    base = commit(repo, _base("sdk", **files))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    for caveat in _removed(result)["caveats"]:
        assert "re-exports of the builder pass through more than 16 rounds" in caveat["reason"]


def test_the_answer_states_what_the_outside_search_cannot_see(repo):
    base = commit(repo, _base("sdk"))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "compared"
    inside, elsewhere = [item for item in result["assumptions"] if "assumed to have no caller but those" in item]
    # Inside the scope only what the reader follows is seen (the search does
    # not read it), so each route it does not follow is named.
    assert inside.startswith("In the .py files read inside the read scope, ") and "no caller but those the reader follows" in inside
    assert "a builder that code outside the repository puts in builtins, read by any route" in inside
    for unseen in (
        "import_string('svc.builders:build')",
        "symbol_by_name",
        "pydoc.locate",
        "pkgutil.resolve_name",
        "sys.modules",
        "exec, eval",
        "another package prefix (from mypkg.svc.builders import build)",
    ):
        assert unseen in inside
    for unseen in (
        "outside the repository",
        "submodule",
        "JSON",
        "name built at run time",
        "'.'.join",
        "a shell script",
        "a Dockerfile",
        "a config file that names a module and no builder",
        "docker-compose's own build key names none",
        "a link whose name no import may use",
        "a name only test code binds to a builder",
        "a builder that code outside the repository puts in builtins, read by any route",
        "a builder's name computed at run time and read from, or run in, a notebook's kernel other than through",
        "scripts without an extension whose first line runs Python",
        "a jupytext notebook in a format other than percent is read as plain Python",
        "imported under another prefix, then re-exported, star-imported or handed to other code",
    ):
        assert unseen in elsewhere
    for searched in (
        ".pyw files",
        "scripts without an extension",
        "hidden, vendored, test and virtual-environment directories",
        "notebooks (read as Run All runs them, to the first error) and TOML, CFG, INI and YAML files were searched on both sides, test code aside",
    ):
        assert searched in elsewhere
    text = _text(repo, base, head)
    assert f"Assumed: {inside}\nAssumed: {elsewhere}\n" in text
    # At the repository's root the comparison reads every .py file but no
    # notebook, config file or script without an extension: the search runs,
    # and both are stated.
    whole = run(repo, base, head, "--scope", ".")
    assert whole["comparison_status"] == "compared"
    assert [item for item in whole["assumptions"] if "assumed to have no caller but those" in item] == [inside, elsewhere]


def test_a_config_file_over_the_bound_leaves_the_census_open(repo, monkeypatch):
    monkeypatch.setattr(application_evidence, "MAX_TEXT_FILE_BYTES", 100)
    base = commit(repo, _base("sdk", **{"deploy.yaml": "name: records\n" * 20}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    for caveat in _removed(result)["caveats"]:
        assert "the search did not finish (deploy.yaml exceeds 100 bytes)" in caveat["reason"]


@pytest.mark.parametrize(
    ("bound", "value", "cause"),
    [
        ("MAX_TEXT_FILES", 0, "the repository holds more than 0 config and notebook files"),
        ("MAX_TEXT_BYTES", 10, "the repository's config and notebook files exceed 0 MB"),
    ],
)
def test_config_files_past_their_bounds_leave_the_census_open(repo, monkeypatch, bound, value, cause):
    monkeypatch.setattr(application_evidence, bound, value)
    base = commit(repo, _base("sdk", **{"deploy.yaml": "name: records\n"}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    for caveat in _removed(result)["caveats"]:
        assert f"the search did not finish ({cause})" in caveat["reason"]


def test_config_files_the_index_cannot_read_leave_the_census_open():
    index = build_index(
        [("svc/builders.py", "a", 10)], lambda pending: {"svc/builders.py": SDK_BUILDERS}, is_test=lambda path: False
    )
    index.text_files = [("deploy.yaml", "b", 10)]
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == (
        [],
        "the repository's config and notebook files were not read",
    )


@pytest.mark.parametrize(
    "importer",
    [
        # ``svc.config``'s ``svc``, not the package ``svc`` under a prefix,
        # however it is looked up.
        "from svc.config import svc\n\nprint(svc, getattr(svc, 'upper'), getattr(svc, input()))\n",
        # ``svc.extra.builders`` is no module the repository holds, not
        # ``svc/builders.py`` installed under the prefix ``svc.extra``.
        "from svc.extra.builders import build\n\nagent = build([])\n",
    ],
)
def test_an_import_from_the_repository_s_own_package_is_never_remapped(repo, importer):
    base = commit(repo, _base("sdk", **{"svc/config.py": "svc = 'settings'\n", "main.py": importer}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    assert run(repo, base, head)["comparison_status"] == "compared"


def test_an_unreadable_config_file_leaves_the_census_open():
    index = build_index(
        [("svc/builders.py", "a", 10)], lambda pending: {"svc/builders.py": SDK_BUILDERS}, is_test=lambda path: False
    )
    index.text_files = [("deploy.yaml", "b", 10)]
    index.read_texts = lambda pending: {}
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], "deploy.yaml could not be read")


@pytest.mark.parametrize("route", sorted(ROUTES))
def test_no_compared_answer_while_a_caller_of_the_builder_is_unread(repo, route):
    caller, place = ROUTES[route]
    base = commit(repo, _base("sdk", **{"main.py": caller, "__init__.py": ""}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial", route
    row = _removed(result)
    assert row["change"] == "removed"
    assert _caveat_places(row) == {place}, row["caveats"]


def test_a_re_export_above_the_builder_carries_it_to_its_importers(repo):
    # ``svc/__init__.py`` re-exports the builder; the call above the scope
    # imports it from there, through a second, aliased re-export.
    base = commit(
        repo,
        _base(
            "sdk",
            **{
                "svc/__init__.py": "from .builders import build\n",
                "lib/__init__.py": "",
                "lib/facade.py": "from svc import build as make  # re-exported\n",
                "main.py": "from lib.facade import make\n\nagent = make([])\n",
            },
        ),
    )
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    # Only the call is a place: the unused re-export in lib/facade.py is not.
    assert _caveat_places(_removed(result)) == {"main.py:3"}


def test_a_forwarding_builder_s_caller_outside_the_scope_is_named(repo):
    # ``make`` forwards its parameter to ``build``: both are builders the
    # arguments pass through, and a call of either outside the scope builds
    # another ``records``.
    forward = "from svc.builders import build\n\n\ndef make(tools):\n    return build(tools)\n"
    base = commit(
        repo,
        _base(
            "sdk",
            **{
                "svc/api.py": forward,
                "svc/default_agent.py": (
                    "from svc.api import make\nfrom svc.builders import delete_record, read_record\n\n"
                    "default_agent = make([read_record, delete_record])\n"
                ),
                "main.py": "from svc.api import make\n\nagent = make([])\n",
            },
        ),
    )
    after = "from svc.api import make\nfrom svc.builders import read_record\n\ndefault_agent = make([read_record])\n"
    head = commit(repo, {"svc/default_agent.py": after})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert row["change"] == "removed"
    assert _caveat_places(row) == {"main.py:3"}
    assert row["before"]["call_sites"] == ["svc/api.py:5", "svc/default_agent.py:4"]
    assert all("`build` (builders.py:13) and `make` (api.py:4)" in caveat["reason"] for caveat in row["caveats"])


def test_a_builder_module_the_search_does_not_hold_leaves_the_census_open():
    index = build_index(
        [("svc/builders.py", "a", 10)], lambda pending: {"svc/builders.py": SDK_BUILDERS}, is_test=lambda path: False
    )
    assert index.outside_callers([("svc/other.py", "build")], "svc") == (
        [],
        "the builder's module svc/other.py is not among the files searched",
    )


def test_a_registry_that_holds_the_builder_is_followed(repo):
    base = commit(
        repo,
        _base(
            "sdk",
            **{
                "svc/registry.py": "from svc.builders import build\n\nBUILDERS = {'records': build}\n",
                "main.py": "from svc.registry import BUILDERS\n\nagent = BUILDERS['records']([])\n",
            },
        ),
    )
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    # The registry is a value use inside the scope, which the reader already
    # names; the search names the call through it above the scope too.
    assert result["comparison_status"] == "partial"
    assert any("the repository's main.py:3 uses BUILDERS" in limit for limit in result["head"]["limits"])


#: Code outside the scope that provably reaches no builder, each with what the
#: search sets aside.
UNRELATED = {
    "another_name_of_the_module": "from svc.builders import read_record\n\nprint(read_record('1'))\n",
    "another_attribute_of_the_module": "import svc.builders\n\nprint(svc.builders.read_record)\n",
    "another_module_of_the_package": "import svc.config\n\nprint(svc.config.VALUE)\n",
    "a_literal_import_of_other_code": "import importlib\n\njson = importlib.import_module('json')\n",
    "a_computed_import_read_for_other_names": (
        "import importlib\nimport sys\n\nplugin = importlib.import_module(sys.argv[1])\nplugin.setup()\n"
    ),
    "a_computed_import_read_directly": "import importlib\nimport sys\n\nimportlib.import_module(sys.argv[1]).setup()\n",
    "a_membership_test": "import sys\n\nloaded = 'svc' in sys.modules\n",
    "a_method_named_eval": "def score(model):\n    model.eval()\n    return model\n",
    "a_method_named_reload": "def refresh(settings, path):\n    current = settings.reload(path)\n    return current\n",
    "a_literal_getattr_on_the_machinery": "import importlib\n\nutil = getattr(importlib, 'util')\n",
    "a_local_build": "def build(tools):\n    return list(tools)\n\nresult = build([1])\n",
    "a_docstring": '"""Calls svc.builders:build on start-up."""\n',
    "a_string_that_leaves_the_module_for_another_name": "TARGET = 'svc.builders.read_record'\n",
    "a_string_that_names_another_attribute_of_a_calling_module": "SERVE = 'svc.default_agent:app'\n",
    "a_url": "HOME = 'https://example.com/svc/builders'\n",
    "a_package_list": "PACKAGES = ['svc', 'svc.config']\n",
    "a_lone_word": "KIND = 'builders'\nprint(KIND)\n",
    "prose_that_ends_in_a_module_word": "print('Loading the builders.' + ' Done.')\n",
    "an_f_string_message": "import sys\n\nprint(f'svc.{sys.argv[1]} is required')\n",
    "another_package_s_module_of_the_same_name": "KIND = 'storage.builders'\n",
}


@pytest.mark.parametrize("shape", sorted(UNRELATED))
def test_code_that_provably_reaches_no_builder_is_not_a_caller(repo, shape):
    base = commit(
        repo,
        _base("sdk", **{"main.py": UNRELATED[shape], "svc/config.py": "VALUE = 1\n"}),
    )
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "compared", result["head"]["limits"]
    assert _removed(result)["before"]["call_sites"] == ["svc/default_agent.py:3"]


# -- a search that does not finish ---------------------------------------------


def test_an_unparsable_file_outside_the_scope_leaves_the_census_open(repo):
    base = commit(repo, _base("sdk", **{"tools/broken.py": "def broken(:\n"}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    row = _removed(result)
    assert row["change"] == "removed"
    assert row["caveats"]
    for caveat in row["caveats"]:
        assert "the search did not finish (tools/broken.py could not be parsed)" in caveat["reason"]
        assert reason_class(caveat["reason"]) == ELSEWHERE


def test_a_file_over_the_bound_leaves_the_census_open(repo, monkeypatch):
    monkeypatch.setattr(application_evidence, "MAX_FILE_BYTES", 400)
    base = commit(repo, _base("sdk", **{"tools/large.py": "VALUE = 1\n" * 60}))
    head = commit(repo, {"svc/default_agent.py": AFTER})
    result = run(repo, base, head)
    assert result["comparison_status"] == "partial"
    for caveat in _removed(result)["caveats"]:
        assert "the search did not finish" in caveat["reason"]
        assert "exceeds 400 bytes" in caveat["reason"]


def test_an_unreadable_file_is_classed_as_the_census_it_leaves_open():
    index = build_index(
        [("svc/builders.py", "a", 10), ("main.py", "b", 10)],
        lambda pending: {"svc/builders.py": SDK_BUILDERS},
        is_test=lambda path: False,
    )
    assert index.outside_callers([("svc/builders.py", "build")], "svc") == ([], "main.py could not be read")


def _index(repo, commit_id):
    from agents_shipgate.cli.application_diff import _evidence

    return _evidence(repo, commit_id, {})
