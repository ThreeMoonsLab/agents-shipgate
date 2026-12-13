"""#1147, part 2: a whole-program doubt is raised only on evidence of interference.

A reader's proof that no other code interferes with an agent stops short in
most applications — a ``Runner.run(agent, …)`` beside the construction, a
builder reachable through ``importlib``, a ``sys.path`` line — and every such
stop was a doubt on every row of the agent. One syntax-tree pass over every
Python file of each side's repository answers the stops it can:

- a caller census, an import search, an agent imported by another module and
  a framework consumer's call are answered: with no evidence, no doubt;
- evidence of rebinding (``agents.Agent = …``, a ``sys.modules`` write, a
  construction dunder written on any receiver, a write into a re-exported
  framework name, a repository ``agents`` package where the import finds it)
  keeps the doubt, as a caveat that names that line;
- a write to the agent's own capability lists, or one of them handed on to code
  that may change it, withholds its rows and names the line; a write the search cannot tie to an agent, a copy with other
  capabilities, or the agent handed to code the repository does not hold is a
  caveat naming the line;
- what no search answers is one ``assumptions`` entry per answer.

Every other stop — a decorator or class hook the reader does not follow, a
generic opaque use, reflection or ``exec`` machinery — is not answered here
and stays as read.
"""

from __future__ import annotations

import ast
import contextlib
import sys
from pathlib import Path

import pytest
from test_application_diff import commit, run
from test_application_diff import repo as repo
from test_application_observed_rows import SCOPEIQ, SYNTHESIZER, _rows
from test_application_read_same import (
    _CALLER_ADK_AGENT,
    _CALLER_SDK_AGENT,
    _CALLER_WRITES,
    _MORE_NAMESPACE_WRITES,
    _NAMESPACE_WRITES,
)
from typer.testing import CliRunner

from agents_shipgate.cli import application_evidence
from agents_shipgate.cli.application_caveats import CALLER, reason_class
from agents_shipgate.cli.application_evidence import (
    MAX_FILE_BYTES,
    EvidenceIndex,
    build_index,
    consumer_line,
    escape_line,
    parse_stop,
)
from agents_shipgate.cli.main import app

#: The OpenAI Agents SDK README shape (#1146).
README = '''import asyncio

from agents import Agent, Runner, function_tool


@function_tool
def lookup_order(order_id: str) -> str:
    """Look up an order."""
    return f"order {order_id}"


@function_tool
def track_shipment(order_id: str) -> str:
    """Track a shipment."""
    return f"tracking {order_id}"


@function_tool
def issue_refund(order_id: str, amount: float) -> str:
    """Refund an order."""
    return REFUND


support_agent = Agent(
    name="support",
    instructions="Help customers with orders.",
    tools=TOOLS,
)
AFTER

async def main() -> None:
    result = await Runner.run(support_agent, "where is order 42?")
    print(result.final_output)


if __name__ == "__main__":
    asyncio.run(main())
'''
BASE_TOOLS = "[lookup_order, track_shipment]"
HEAD_TOOLS = "[lookup_order, track_shipment, issue_refund]"
REFUND = 'f"refunded {amount} on {order_id}"'
DOUBLED = 'f"refunded {amount * 2} on {order_id}"'


def _readme(tools: str = HEAD_TOOLS, *, after: str = "", refund: str = REFUND) -> str:
    return README.replace("TOOLS", tools).replace("AFTER", after).replace("REFUND", refund)


def _text(repo, base: str, head: str) -> str:
    result = CliRunner().invoke(
        app, ["diff", "--application", "--workspace", str(repo), "--base", base, "--head", head]
    )
    assert result.exit_code == 0, result.output
    return result.output


def _reasons(row: dict) -> list[str]:
    return [reason for items in row["uncertainty"].values() for reason in items]


# -- the README shape --------------------------------------------------------


def test_the_readme_shape_answers_the_added_tool_with_no_caveat_and_one_assumption(repo):
    base = commit(repo, {"app.py": _readme(BASE_TOOLS)})
    head = commit(repo, {"app.py": _readme()})
    result = run(repo, base, head)

    assert _rows(result) == [("support_agent", "issue_refund", "added", None)]
    [row] = result["rows"]
    assert row["uncertainty"] == {} and row["caveats"] == []
    assert "read_same" not in result
    # Nothing was left unread and the search found no interference: the
    # answer is complete, and what no search rules out is said once.
    assert result["comparison_status"] == "compared"
    assert len(result["assumptions"]) == 1
    text = _text(repo, base, head)
    assert text.count("Assumed: ") == 1
    assert "support_agent [compared]: +issue_refund" in text


@pytest.mark.parametrize(
    "after",
    [
        "\nsupport_agent.tools = [lookup_order]\n",
        "\nsupport_agent.tools.append(lookup_order)\n",
        "\nsetattr(support_agent, 'tools', [lookup_order])\n",
    ],
)
def test_a_tools_write_after_construction_is_raised_and_names_the_line(repo, after):
    base = commit(repo, {"app.py": _readme(BASE_TOOLS)})
    head = commit(repo, {"app.py": _readme(after=after)})
    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert (row["tool"], row["change"], row["candidate_change"]) == ("issue_refund", "not_established", "added")
    assert any("app.py:30" in reason for reason in _reasons(row)), _reasons(row)
    # setattr in the agent's module can rebind any of its names: the tools it
    # already bound stay withheld rows for which definition is bound (#1146
    # follow-up), never read-same entries.
    others = [row for row in result["rows"] if row["tool"] != "issue_refund"]
    assert all(other["change"] == "not_established" for other in others)
    assert all("definition_identity" in other.get("doubts", []) for other in others)
    assert bool(others) == after.startswith("\nsetattr")
    assert result["comparison_status"] == "partial"
    assert "assumptions" in result  # The consumer was answered; the write was not.


def test_a_tools_write_in_another_module_is_raised_and_names_that_line(repo):
    extra = "from app import lookup_order, support_agent\n\nsupport_agent.tools.append(lookup_order)\n"
    base = commit(repo, {"app.py": _readme(BASE_TOOLS), "extra.py": extra})
    head = commit(repo, {"app.py": _readme(), "extra.py": extra})
    result = run(repo, base, head)

    [row] = result["rows"]
    assert row["change"] == "not_established"
    assert any("extra.py:3" in reason for reason in _reasons(row)), _reasons(row)


def test_a_write_outside_the_derived_scope_is_searched_too(repo):
    """The search reads the whole repository, not only the derived scope (item 4)."""

    outside = "from svc.app import lookup_order, support_agent\n\nsupport_agent.tools = [lookup_order]\n"
    files = {"svc/__init__.py": "", "svc/app.py": _readme(BASE_TOOLS), "main.py": outside}
    base = commit(repo, files)
    head = commit(repo, {**files, "svc/app.py": _readme()})
    result = run(repo, base, head)

    assert result["scope_selection"]["scopes"] == ["svc"]
    [row] = result["rows"]
    assert row["change"] == "not_established"
    assert any("main.py:3" in reason for reason in _reasons(row)), _reasons(row)


# -- evidence of rebinding keeps the doubt -----------------------------------


@pytest.mark.parametrize(
    ("files", "place"),
    [
        pytest.param({"patch.py": "import agents\n\nagents.Agent = agents.Agent\n"}, "patch.py:3", id="assigns"),
        pytest.param({"patch.py": "import agents\n\nsetattr(agents, 'Agent', object)\n"}, "patch.py:3", id="setattr"),
        pytest.param({"patch.py": "import sys\n\nsys.modules['agents'] = None\n"}, "patch.py:3", id="sys-modules"),
        pytest.param(
            {"patch.py": "def wrap(value):\n    value.__class__.__init__ = None\n"}, "patch.py:2", id="dunder-any-receiver"
        ),
        pytest.param(
            {
                "bridge.py": "from agents import Agent as Carrier\n",
                "patch.py": "from bridge import Carrier\n\nCarrier.__pydantic_validator__ = None\n",
            },
            "patch.py:3",
            id="re-exported",
        ),
    ],
)
def test_evidence_of_rebinding_keeps_the_doubt_and_names_its_line(repo, files, place):
    """A changed tool states its change, with a caveat that names the interference."""

    base = commit(repo, {"app.py": _readme(), **files})
    head = commit(repo, {"app.py": _readme(refund=DOUBLED), **files})
    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert (row["change"], row["candidate_change"], row["uncertainty"]) == ("changed", None, {})
    assert {caveat["side"] for caveat in row["caveats"]} == {"base", "head"}
    assert all(caveat["at"] == place for caveat in row["caveats"]), row["caveats"]
    assert result["comparison_status"] == "partial"
    assert "assumptions" not in result


def test_a_repository_agents_package_at_the_root_shadows_the_framework(repo):
    files = {"agents/__init__.py": "", "agents/helpers.py": "x = 1\n"}
    base = commit(repo, {"app.py": _readme(), **files})
    head = commit(repo, {"app.py": _readme(refund=DOUBLED), **files})
    result = run(repo, base, head)

    for row in result["rows"]:
        assert row["change"] == "not_established" or row["caveats"], row
    assert "assumptions" not in result


def test_a_namespace_directory_named_like_the_framework_does_not_shadow_it(repo):
    """A directory with no ``__init__.py`` is a namespace portion; an installed package outranks it."""

    files = {"agents/helpers.py": "x = 1\n"}
    base = commit(repo, {"app.py": _readme(), **files})
    head = commit(repo, {"app.py": _readme(refund=DOUBLED), **files})
    result = run(repo, base, head)

    [row] = result["rows"]
    assert (row["change"], row["caveats"]) == ("changed", [])


# -- consumers and escapes ---------------------------------------------------


def test_handing_the_agent_to_code_the_repository_does_not_hold_is_a_caveat(repo):
    """``Runner.run`` takes the agent and changes nothing (item 3); another library might."""

    body = _readme().replace("import asyncio\n", "import asyncio\n\nfrom vendor_registry import register\n")
    body = body.replace("    print(result.final_output)\n", "    print(result.final_output)\n    register(support_agent)\n")
    base = commit(repo, {"app.py": body})
    head = commit(repo, {"app.py": body.replace(REFUND, DOUBLED)})
    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert row["change"] == "changed"
    assert row["caveats"], row
    assert all("register" in caveat["reason"] for caveat in row["caveats"])
    assert not any("Runner" in caveat["reason"] for caveat in row["caveats"])


def test_an_opaque_use_that_is_not_a_consumer_stays_as_read(repo):
    """Item 2 is not taken further here: ``describe(Agent)`` is not answered."""

    body = _readme() + "\n\ndef describe(kind):\n    return kind.__name__\n\n\nKIND = describe(Agent)\n"
    base = commit(repo, {"app.py": body})
    head = commit(repo, {"app.py": body.replace(REFUND, DOUBLED)})
    result = run(repo, base, head)

    [row] = result["rows"]
    assert row["change"] == "changed"
    assert row["caveats"] and all("used opaquely" in caveat["reason"] for caveat in row["caveats"])


def test_the_derived_d2_reason_stays_while_its_cause_stays(repo):
    """D2 is open: the derived "incomplete binding path" goes only with the cause it restates.

    The README shape with its ``Agent`` class also handed to a function the
    reader does not follow (``describe(Agent)``): that opaque use is not the
    framework's own, so the constructor doubt is not answered, and the added
    tool on the existing agent keeps the binding graph's derived reason and
    stays withheld. The classifier's D2 markers are part 1's, unchanged.
    """

    extra = "\n\ndef describe(kind):\n    return kind.__name__\n\n\nKIND = describe(Agent)\n"
    base = commit(repo, {"app.py": _readme(BASE_TOOLS) + extra})
    head = commit(repo, {"app.py": _readme() + extra})
    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", "added", [])
    assert any("incomplete binding path" in reason for reason in row["uncertainty"]["base"])
    assert reason_class(
        "A possibly reachable tool has an incomplete binding path; provide a complete static graph or reviewed declaration."
    ) == CALLER
    assert reason_class(
        "OpenAI Agents SDK agent 'a' at app.py:3 uses a dynamic tools expression; its binding graph is incomplete. "
        "Not read: the caller's returned agent handle may change its capability list (app.py:9)."
    ) == CALLER
    assert result["comparison_status"] == "partial"


def test_scopeiq_states_the_new_python_exec_binding_once_its_doubts_are_answered(repo):
    """#867's ScopeIQ#2 shape: the agents are imported by routes.py and run by ``Runner.run``."""

    base = commit(repo, {**SCOPEIQ, "backend/app/agents/synthesizer.py": SYNTHESIZER.replace("TOOLS", "[rag_query]")})
    head = commit(
        repo, {**SCOPEIQ, "backend/app/agents/synthesizer.py": SYNTHESIZER.replace("TOOLS", "[rag_query, python_exec]")}
    )
    result = run(repo, base, head)

    assert _rows(result) == [("synthesizer_agent", "python_exec", "added", None)]
    assert result["rows"][0]["caveats"] == []
    assert result["comparison_status"] == "compared"
    assert result["head"]["binding_count"] == 5


# -- the pieces --------------------------------------------------------------


@pytest.mark.parametrize(
    ("reason", "kinds"),
    [
        (
            "OpenAI Agents SDK agent 'a' at app.py:24: its constructor identity is not established: a framework "
            "constructor or namespace is retained or used opaquely in app.py:32.",
            {"consumer"},
        ),
        (
            "the constructor identity is not established: the constructor caller census is not established: 'f' "
            "(x.py:3) may be reached through dynamic import machinery at y.py:6",
            {"census"},
        ),
        (
            "Google ADK agent 'a': 'f' (app/x.py:32) may be reached through dynamic import machinery at scripts/c.py:6",
            {"census"},
        ),
        (
            "OpenAI Agents SDK agent 'o' at api_main.py:828 binds 'x' (tools/x.py:17), but api_main.py:15 changes or "
            "retains sys.path; import search identity is unread; the definition read for it is not established as "
            "the one bound.; the constructor identity is not established: api_main.py:15 changes or retains sys.path; "
            "import search identity is unread",
            {"definition", "import_search"},
        ),
        (
            "the constructor identity is not established: an import at routes.py:3 retains the constructed value "
            "from agents/social.py:22 through 'social_agent'",
            {"escape"},
        ),
    ],
)
def test_the_stop_grammar_reads_each_answered_kind(reason, kinds):
    stop = parse_stop(reason)
    assert stop is not None and stop.kinds == kinds


@pytest.mark.parametrize(
    "reason",
    [
        "the constructor identity is not established: the constructor reference is changed by attribute in a.py:3",
        "the constructor identity is not established: an unread decorator receives a function carrying the "
        "constructor namespace in a.py:4",
        "the constructor identity is not established: constructor identity is unread through executable or "
        "reflective machinery in a.py:5",
        "OpenAI Agents SDK agent 'a' at a.py:1 binds unresolved tool 'x': it resolves to nothing.",
        "the constructor identity is not established: a framework constructor or namespace is retained or used "
        "opaquely in a.py:2; something else",
        # #1147 review: a relative import no file provides cannot be searched.
        "the constructor identity is not established: svc/app.py:3 imports 'local_settings', which no file in the "
        "read scope provides and which could reassign it",
        "Something new.",
    ],
)
def test_a_reason_the_grammar_does_not_read_in_full_is_not_a_stop(reason):
    assert parse_stop(reason) is None


@pytest.mark.parametrize(
    ("source", "line", "local", "answered"),
    [
        ("from agents import Runner\nasync def f(a):\n    await Runner.run(a, 'x')\n", 3, set(), True),
        ("from agents import Runner\ndef f(a):\n    Runner.run_sync(a, 'x')\n", 3, set(), True),
        ("from google.adk.runners import InMemoryRunner\nr = InMemoryRunner(agent=a)\n", 2, set(), True),
        ("from google.adk.agents import LoopAgent\nloop = LoopAgent(name='l', sub_agents=[a])\n", 2, set(), True),
        (
            "from google.adk.agents import Agent\nfrom google.adk.tools import google_search\n"
            "a = Agent(name='a', tools=[google_search])\n",
            3,
            set(),
            True,
        ),
        ("from agents import Agent\nKIND = describe(Agent)\n", 2, set(), False),
        ("from agents import Runner\nkeep = Runner\n", 2, set(), False),
        # Another framework use the reader did not name still decides.
        (
            "from agents import Agent, Runner\nasync def f(a):\n    await Runner.run(a, 'x')\n"
            "def g():\n    return describe(Agent)\n",
            3,
            set(),
            False,
        ),
        # A module's own value handed to repository code, whose writes the
        # search reads (item 2); to code the repository does not hold, not.
        ("from agents import Agent\nfrom . import registry\ndef f():\n    return registry.load()\n", 4, {"registry"}, True),
        ("from agents import Agent\nimport vendor\ndef f():\n    return vendor.load()\n", 4, {"registry"}, False),
    ],
)
def test_an_opaque_use_is_answered_only_when_the_framework_does_not_escape(source, line, local, answered):
    assert consumer_line(ast.parse(source), line, local) is answered


def test_the_search_does_not_finish_on_an_unparseable_file_and_answers_nothing():
    files = [("ok.py", "1", 1), ("bad.py", "2", 1)]
    texts = {"ok.py": "x = 1\n", "bad.py": "def (:\n"}
    index = build_index(files, lambda pending: {path: texts[path] for path, _, _ in pending}, is_test=lambda _: False)
    assert index.incomplete == "bad.py could not be parsed"


def test_test_code_is_not_searched():
    files = [("tests/test_patch.py", "1", 1)]
    texts = {"tests/test_patch.py": "import agents\nagents.Agent = None\n"}
    index = build_index(
        files, lambda pending: {path: texts[path] for path, _, _ in pending}, is_test=lambda path: path.startswith("tests/")
    )
    assert index.items == [] and index.files == 0


def test_evidence_outside_the_derived_scope_is_placed_from_the_repository_root(repo):
    """A caveat names the interference where it is, not inside the compared scope."""

    files = {"svc/__init__.py": "", "patch.py": "import agents\n\nagents.Agent = agents.Agent\n"}
    base = commit(repo, {**files, "svc/app.py": _readme()})
    head = commit(repo, {**files, "svc/app.py": _readme(refund=DOUBLED)})
    result = run(repo, base, head)

    assert result["scope_selection"]["scopes"] == ["svc"]
    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert row["change"] == "changed"
    assert {caveat["at"] for caveat in row["caveats"]} == {"patch.py:3"}
    assert all("the repository's patch.py:3 assigns agents.Agent" in caveat["reason"] for caveat in row["caveats"])


@pytest.mark.parametrize(
    ("source", "answered"),
    [
        ("from app import agent\nfrom agents import Runner\nRunner.run_sync(agent, 'x')\n", True),
        (
            "from app import agent as a\nfrom google.adk.runners import Runner\n"
            "runner = Runner(agent=a, app_name='x', session_service=None)\n",
            True,
        ),
        ("from app import agent\nfrom google.adk.agents import Agent\nroot = Agent(name='r', sub_agents=[agent])\n", True),
        # A re-export: what the importers of this module do is not read here.
        ("from app import agent\n", False),
        ("from app import agent\nfrom agents import Runner\nRunner.run_sync(agent, 'x')\nprint(agent.name)\n", False),
        ("from app import agent\nfrom vendor import register\nregister(agent)\n", False),
        ("from app import agent\nfrom shared import register\nregister(agent)\n", False),
        ("from app import agent\nagent.tools = []\n", False),
        ("from app import agent\ndef f():\n    global agent\n    agent = None\n", False),
        ("import app\nfrom agents import Runner\nRunner.run_sync(app.agent, 'x')\n", False),
    ],
)
def test_an_imported_agent_is_no_doubt_only_when_handed_to_the_framework_alone(source, answered):
    assert escape_line(ast.parse(source), 1, "agent") is answered


def _index(texts):
    files = [(path, str(number), len(text)) for number, (path, text) in enumerate(sorted(texts.items()))]
    return build_index(files, lambda pending: {path: texts[path] for path, _, _ in pending}, is_test=lambda _: False)


@pytest.mark.parametrize(
    ("code", "line"),
    [
        # #1250 review, mutation M11: a framework callee that is no consumer.
        ("from agents import set_default\nset_default(agent)\n", 4),
        ("consume(agent)\nprint(agent)\n", 3),
        ("from agents import Runner\nRunner.run_sync(agent, 'x')\n", None),
        ("from agents import Runner\nRunner.run_sync(starting_agent=agent, input='x')\n", None),
        ("from agents import handoff\nboss = Agent(name='b', handoffs=[handoff(agent)])\n", None),
        ("boss = Agent[int](name='b', handoffs=[agent])\n", None),
        # A built-in that asks about what it is handed first keeps nothing of it; one that is handed it later may.
        ("print(getattr(agent, 'name', None), hasattr(agent, 'tools'))\n", None),
        ("class Holder:\n    pass\n\n\nsetattr(Holder, 'agent', agent)\n", 7),
        ("held = getattr(Holder, 'agent', agent)\n", 3),
    ],
)
def test_an_agent_handed_to_anything_but_a_consumer_is_not_followed(code, line):
    from agents_shipgate.cli.application_uses import unfollowed_uses

    index = _index({"app.py": "from agents import Agent\nagent = Agent(name='a')\n" + code})
    assert [item.line for item in unfollowed_uses(index, "app.py", {"agent"}, 2)] == ([line] if line else [])


@pytest.mark.parametrize(
    "write",
    ["value.cr_frame.f_globals['Agent'] = object\n", "frame.f_globals.update({'Agent': object})\n", "table['LlmAgent'] = 1\n"],
)
def test_a_framework_name_written_through_any_mapping_is_evidence(write):
    index = _index({"patch.py": "def patch(value, frame, table):\n    " + write})
    assert [(item.kind, item.place) for item in index.items] == [("framework_name", "patch.py:2")]


def test_a_module_imported_by_other_repository_code_is_recorded():
    index = _index(
        {
            "pkg/__init__.py": "",
            "pkg/service.py": "from .agents import support\n",
            "pkg/agents.py": "x = 1\n",
            "main.py": "from pkg import service\n",
        }
    )
    assert {"pkg/service.py", "pkg/agents.py", "pkg/__init__.py"} <= index.imported_paths
    assert "main.py" not in index.imported_paths


@pytest.mark.parametrize(
    ("source", "evidence"),
    [
        # kkmiecik-coder/CRM#5's namedtuple idiom: a standard-library value built
        # from literals is no framework class and no agent.
        (
            "from collections import namedtuple\n\nActor = namedtuple('Actor', 'actor_type user_id worker_id')\n"
            "Actor.__new__.__defaults__ = (None,)\n",
            [],
        ),
        ("import agents\n\nagents.Agent.__init__ = lambda self, **kw: None\n", ["patch.py:3"]),
        # An unresolved receiver stays evidence.
        ("import importlib\n\nmod = importlib.import_module('agents')\ngetattr(mod, NAME).__init__ = None\n", ["patch.py:4"]),
    ],
    ids=["namedtuple-defaults", "framework-agent-init", "computed-receiver"],
)
def test_a_construction_dunder_write_is_evidence_only_where_it_can_reach_a_framework_class(source, evidence):
    index = _index({"patch.py": source})
    assert [item.place for item in index.items if item.kind == "framework_name"] == evidence


#: #1217's caller writes into the agent module's namespace, one of each kind:
#: each can rebind any name there, so every tool of that agent is a
#: definition doubt on the side that has it.
_NAMESPACE_WRITE_FORMS = ("attribute", "aliased-vars", "vars-passed", "sys-modules", "dunder-import-package", "map-setattr")


@pytest.mark.parametrize("change", ["added", "removed"])
@pytest.mark.parametrize("form", _NAMESPACE_WRITE_FORMS)
@pytest.mark.parametrize("framework", ["google_adk", "openai_agents_sdk"])
def test_a_namespace_write_keeps_a_tool_the_other_side_adds_or_removes_withheld(repo, framework, form, change):
    # The write is on the side that does not bind ``describe``. Its census
    # doubt is a definition doubt on that side's bindings; answering the
    # agent-level statement of the same cause there dropped the binding
    # graph's derived reason with it, and ``+describe`` was stated with no
    # doubt at all, although the write can put it in that side's list
    # (#1217 with #1147, part 2).
    agent = _CALLER_ADK_AGENT if framework == "google_adk" else _CALLER_SDK_AGENT
    decorator = "" if framework == "google_adk" else "@function_tool\n"
    both = agent.replace(
        "def build():", f"{decorator}def describe(q: str) -> str:\n    return q\n\n\ndef build():"
    ).replace("tools=[lookup]", "tools=[lookup, describe]")
    write = {**_NAMESPACE_WRITES, **_MORE_NAMESPACE_WRITES}[form]
    written = "base" if change == "added" else "head"
    base = commit(repo, _CALLER_WRITES(agent, write) if change == "added" else _CALLER_WRITES(both, ""))
    head = commit(repo, _CALLER_WRITES(both, "") if change == "added" else _CALLER_WRITES(agent, write))

    result = run(repo, base, head, "--scope", ".")

    [row] = [row for row in result["rows"] if row["tool"] == "describe"]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", change, [])
    assert row["uncertainty"][written]


# -- #1250 review ----------------------------------------------------------------


def _stated_without_doubt(result: dict, tool: str = "issue_refund") -> bool:
    [row] = [row for row in result["rows"] if row["tool"] == tool]
    return row["change"] != "not_established" and not row["caveats"]


_SELF_HOLDER = """

class Manager:
    def __init__(self, agent):
        self.agent = agent

    def strip(self):
        self.agent.tools.clear()


Manager(support_agent).strip()
"""
_PARAMETER_SHADOW = """

class Request:
    pass


payload = Request()


def strip(payload):
    payload.tools.clear()


strip(support_agent)
"""


@pytest.mark.parametrize("holder", [_SELF_HOLDER, _PARAMETER_SHADOW], ids=["self-attribute", "parameter-shadows-plain-value"])
@pytest.mark.parametrize("where", ["same-module", "other-module"])
def test_a_write_through_a_held_or_shadowing_name_is_not_exempt(repo, holder, where):
    # #1250 review: `self.agent` is not `self`, and a parameter named like a
    # module's plain value may be an agent. Each write keeps a doubt.
    if where == "same-module":
        files = lambda tools: {"app.py": _readme(tools) + holder}  # noqa: E731
    else:
        defined = holder.split("\n\n\n" + ("Manager(" if "Manager(" in holder else "strip("))[0]
        call = "Manager(support_agent).strip()" if "Manager(" in holder else "strip(support_agent)"
        name = "Manager" if "Manager(" in holder else "strip"

        def files(tools):
            body = _readme(tools).replace("import asyncio\n", f"import asyncio\n\nfrom manager import {name}\n")
            body = body.replace("    print(result.final_output)\n", f"    print(result.final_output)\n    {call}\n")
            return {"app.py": body, "manager.py": defined.lstrip() + "\n"}
    base = commit(repo, files(BASE_TOOLS))
    head = commit(repo, files(HEAD_TOOLS))

    result = run(repo, base, head)

    assert not _stated_without_doubt(result)


@pytest.mark.parametrize(
    ("source", "kind"),
    [
        ("from agents import Agent\n\n\nclass Patcher:\n    def __init__(self):\n        self.kind = Agent\n\n"
         "    def patch(self):\n        self.kind.__init__ = None\n", "framework_name"),
        ("class Holder:\n    def __init__(self, agent):\n        self.agent = agent\n\n    def strip(self):\n"
         "        self.agent.tools.clear()\n", "capability"),
        ("class Holder:\n    def strip(self):\n        self.tools.clear()\n", None),
    ],
    ids=["self-attribute-dunder", "self-attribute-tools", "self-itself-is-plain"],
)
def test_only_self_itself_is_an_instance_of_its_plain_class(source, kind):
    index = _index({"patch.py": source})
    assert [item.kind for item in index.items] == ([kind] if kind else [])


def test_a_derived_reason_another_agent_handed_off_to_stays(repo):
    # #1250 review: `billing_agent`'s derived "incomplete binding path"
    # restates `triage_agent`'s cause through its incomplete handoff; that
    # cause stays, so the derived reason stays and `refund` is withheld (D2).
    triage = (
        "from agents import Agent\nfrom b import billing_agent\n\n\ndef describe(kind):\n    return kind.__name__\n\n\n"
        'triage_agent = Agent(name="triage", instructions="x", handoffs=[billing_agent])\nKIND = describe(Agent)\n'
    )
    billing = (
        "from agents import Agent, function_tool\n\n\n@function_tool\ndef lookup(order_id: str) -> str:\n"
        '    """Look up."""\n    return order_id\n\n\n@function_tool\ndef refund(order_id: str) -> str:\n'
        '    """Refund."""\n    return order_id\n\n\nbilling_agent = Agent(name="billing", instructions="x", tools=TOOLS)\n'
    )
    base = commit(repo, {"r.py": triage, "b.py": billing.replace("TOOLS", "[lookup]")})
    head = commit(repo, {"b.py": billing.replace("TOOLS", "[lookup, refund]")})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "refund"]
    assert (row["change"], row["candidate_change"]) == ("not_established", "added")
    assert any("incomplete binding path" in reason for reason in _reasons(row))


def test_a_write_too_deep_to_print_is_still_a_doubt(repo):
    # #1250 review: printing a deeply nested expression raised RecursionError
    # out of build_index and crashed the comparison (exit 1). The write is
    # now named without its text, and stays a caveat.
    deep = "x.tools.append(" + "a+" * 3000 + "a)\n"
    files = {"svc/__init__.py": "", "tools/deep.py": deep}
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS)})
    head = commit(repo, {"svc/app.py": _readme()})

    result = run(repo, base, head)

    [row] = result["rows"]
    assert row["caveats"] and all("tools/deep.py:1" in caveat["reason"] for caveat in row["caveats"])
    assert not _stated_without_doubt(result)


def test_a_module_too_deep_to_scan_answers_nothing(monkeypatch):
    # The scan itself recursing too deep leaves the search incomplete, so
    # every doubt stays as read (fail closed).
    from agents_shipgate.cli import application_evidence

    def deep(self):
        raise RecursionError

    monkeypatch.setattr(application_evidence._ModuleScan, "run", deep)
    index = _index({"app.py": "x = 1\n"})
    assert index.incomplete == "app.py is nested too deeply to search"


@pytest.mark.parametrize(
    "outside",
    [
        "from svc import app\n\napp.support_agent.tools = [app.lookup_order]\n",
        "import svc.app as a\n\na.support_agent.tools.clear()\n",
        # A dotted import chain (#1250 review, round 2).
        "import svc.app\n\nsvc.app.support_agent.tools.clear()\n",
    ],
    ids=["from-package-import-module", "module-alias-clear", "dotted-chain"],
)
def test_a_write_through_an_imported_module_attribute_names_the_agent(repo, outside):
    # The write is outside the derived scope `svc`, so only the search sees it
    # (the reader withholds a write inside the scope on its own).
    files = {"svc/__init__.py": "", "main.py": outside}
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS)})
    head = commit(repo, {"svc/app.py": _readme()})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert row["change"] == "not_established"
    assert any("main.py:3" in reason for reason in _reasons(row))


@pytest.mark.parametrize(
    "handoff",
    ["register([support_agent])", "register(agents=[support_agent])", "register(*[support_agent])",
     "register({'a': support_agent})", "register((support_agent,))"],
)
def test_an_agent_handed_on_inside_a_container_is_a_caveat(repo, handoff):
    body = _readme().replace("import asyncio\n", "import asyncio\n\nfrom vendor_registry import register\n")
    body = body.replace("    print(result.final_output)\n", f"    print(result.final_output)\n    {handoff}\n")
    base = commit(repo, {"app.py": body})
    head = commit(repo, {"app.py": body.replace(REFUND, DOUBLED)})

    result = run(repo, base, head)

    [row] = result["rows"]
    assert row["change"] == "changed" and row["caveats"], row
    assert result["comparison_status"] == "partial"


@pytest.mark.parametrize("change", ["added", "removed"])
@pytest.mark.parametrize("form", _NAMESPACE_WRITE_FORMS[:3] + ("sys-modules", "map-setattr"))
@pytest.mark.parametrize("framework", ["google_adk", "openai_agents_sdk"])
def test_a_namespace_write_keeps_its_doubt_on_an_agent_that_binds_nothing_there(repo, framework, form, change):
    # #1250 review: with `tools=[]` on the written side no binding carried the
    # write's definition doubt, its agent-level census statement was answered,
    # and `±describe` was stated. That statement now carries the doubt itself.
    agent = _CALLER_ADK_AGENT if framework == "google_adk" else _CALLER_SDK_AGENT
    decorator = "" if framework == "google_adk" else "@function_tool\n"
    with_describe = agent.replace(
        "def build():", f"{decorator}def describe(q: str) -> str:\n    return q\n\n\ndef build():"
    )
    empty = with_describe.replace("tools=[lookup]", "tools=[]")
    only = with_describe.replace("tools=[lookup]", "tools=[describe]")
    write = {**_NAMESPACE_WRITES, **_MORE_NAMESPACE_WRITES}[form].replace("PATCHES['lookup']", "PATCHES['Agent']")
    base = commit(repo, _CALLER_WRITES(empty, write) if change == "added" else _CALLER_WRITES(only, ""))
    head = commit(repo, _CALLER_WRITES(only, "") if change == "added" else _CALLER_WRITES(empty, write))

    result = run(repo, base, head, "--scope", ".")

    [row] = [row for row in result["rows"] if row["tool"] == "describe"]
    assert (row["change"], row["candidate_change"]) == ("not_established", change)


def test_a_search_that_does_not_finish_keeps_every_doubt(repo):
    # #1250 review, mutation M9: one file that does not parse, and evidence
    # the search would have found; nothing is answered and nothing assumed.
    files = {"a_broken.py": "def (:\n", "z_patch.py": "import agents\n\nagents.Agent = object\n"}
    base = commit(repo, {"app.py": _readme(BASE_TOOLS), **files})
    head = commit(repo, {"app.py": _readme()})

    result = run(repo, base, head)

    [row] = result["rows"]
    assert row["change"] == "not_established"
    assert "assumptions" not in result
    assert any("a_broken.py could not be parsed" in limit for limit in result["base"]["limits"])


def test_a_framework_named_module_shadows_only_where_an_import_finds_it():
    # #1250 review, mutation M12: at the repository root, or anywhere once
    # sys.path is changed; a deep `vendor/agents/__init__.py` alone is not.
    deep = _index({"vendor/agents/__init__.py": "", "app.py": "x = 1\n"})
    assert deep.rebinding("openai_agents_sdk", {""}) == []
    assert deep.rebinding("openai_agents_sdk", {""}, path_changed=True)
    root = _index({"agents/__init__.py": "", "app.py": "x = 1\n"})
    assert [item.kind for item in root.rebinding("openai_agents_sdk", {""})] == ["shadow"]


@pytest.mark.parametrize(
    "source",
    [
        "from app import agent\nfrom agents import Runner\nRunner.run_sync(agent, 'x')\nimport vendor as agent\n",
        "from app import agent\nfrom agents import Runner\nRunner.run_sync(agent, 'x')\n\n\ndef f():\n"
        "    global agent\n    import vendor as agent\n",
        "from app import agent\nfrom agents import Runner\nRunner.run_sync(agent, 'x')\n\n\ndef agent():\n    pass\n",
    ],
    ids=["second-import", "import-under-global", "def-of-the-name"],
)
def test_an_imported_agent_rebound_another_way_stays_a_doubt(source):
    # #1250 review, M8: the `global` check is kept: under it an import
    # rebinds the module's name with no use the check would see.
    assert escape_line(ast.parse(source), 1, "agent") is False


def test_a_vendor_package_named_like_a_repository_directory_is_not_repository_code(repo):
    # #1250 review (a): `docs/vendor_registry/` is no package, so
    # `from vendor_registry import register` is code the repository does not hold.
    body = _readme().replace("import asyncio\n", "import asyncio\n\nfrom vendor_registry import register\n")
    body = body.replace("    print(result.final_output)\n", "    print(result.final_output)\n    register(support_agent)\n")
    base = commit(repo, {"app.py": body, "docs/vendor_registry/example.py": "x = 1\n"})
    head = commit(repo, {"app.py": body.replace(REFUND, DOUBLED)})

    result = run(repo, base, head)

    [row] = result["rows"]
    assert row["caveats"] and result["comparison_status"] == "partial"
    # A regular package of that name is repository code.
    index = _index({"vendor_registry/__init__.py": "", "app.py": "from vendor_registry import register\n"})
    assert "vendor_registry" in index.local_roots
    assert "vendor_registry" not in _index({"docs/vendor_registry/example.py": "x = 1\n"}).local_roots


def test_a_literal_dynamic_import_is_an_import():
    # #1250 review (b).
    index = _index({"main.py": "from app import agent\n", "loader.py": "import importlib\n\nimportlib.import_module('main')\n"})
    assert "main.py" in index.imported_paths


def test_a_python_script_without_an_extension_is_searched():
    # #1250 review (c): an executable script that runs Python is read; another file is not.
    script = "#!/usr/bin/env python3\nimport agents\n\nagents.Agent = object\n"
    texts = {"bin/run": script, "bin/build": "#!/bin/sh\nmake\n", "app.py": "x = 1\n"}
    files = [(path, str(number), len(text)) for number, (path, text) in enumerate(sorted(texts.items()))]
    index = build_index(files, lambda pending: {path: texts[path] for path, _, _ in pending}, is_test=lambda _: False)
    assert [(item.kind, item.place) for item in index.items] == [("framework_name", "bin/run:4")]
    assert index.paths == ["app.py"]


# -- #1250 review, round 2 -------------------------------------------------------

_ALIAS = "\ndefault_agent = support_agent\n"


@pytest.mark.parametrize(
    ("app_extra", "outside", "withheld"),
    [
        # `registry` is a value, not a module: its attribute is not followed,
        # so the write is a caveat, not set aside.
        ("\nregistry = {}\n", "from svc.app import registry\n\nregistry.agent.tools.clear()\n", False),
        # An alias of the agent names it.
        (_ALIAS, "from svc import app\n\napp.default_agent.tools.clear()\n", True),
        (_ALIAS, "from svc.app import default_agent\n\ndefault_agent.tools.clear()\n", True),
        ("", "from svc.app import support_agent\n\nsupport_agent.tools.clear()\n", True),
    ],
    ids=["value-attribute", "module-alias-attribute", "imported-alias", "imported-agent"],
)
def test_a_write_outside_the_scope_is_withheld_or_a_caveat_never_dropped(repo, app_extra, outside, withheld):
    files = {"svc/__init__.py": "", "main.py": outside}
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS) + app_extra})
    head = commit(repo, {"svc/app.py": _readme() + app_extra})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    if withheld:
        assert row["change"] == "not_established"
        assert any("main.py:3" in reason for reason in _reasons(row))
    else:
        assert row["change"] == "not_established" or any("main.py:3" in c["reason"] for c in row["caveats"])
        assert result["comparison_status"] == "partial"


#: Ways `issue_refund` is taken out of the agent's list after it is built, so a
#: row that states `removed` at the head states a change that did not happen.
#: The search answers every doubt the README shape's row had, so nothing but
#: the change itself can withhold it: in the compared scope, the settlement
#: (``test_application_list_evidence``); outside it, the search.
_LIST_EDITS = {
    "assign": "support_agent.tools = [lookup_order]",
    "unbound-list-remove": "list.remove(support_agent.tools, issue_refund)",
    "helper": "def drop(items):\n    items.remove(issue_refund)\n\n\ndrop(support_agent.tools)",
    "operator-delitem": "operator.delitem(support_agent.tools, 2)",
    "handle": "held = support_agent.tools\nheld.remove(issue_refund)",
    "getattr": "getattr(support_agent, 'tools').remove(issue_refund)",
    "instance-dict-update": "support_agent.__dict__.update(tools=[lookup_order])",
    "instance-dict-store": "vars(support_agent)['tools'] = [lookup_order]",
    "object-setattr": "object.__setattr__(support_agent, 'tools', [lookup_order])",
}


def _edited(where: str, edit: str, tools: str = HEAD_TOOLS) -> dict[str, str]:
    if where == "agent-module":
        return {"app.py": _readme(tools, after=f"\nimport operator\n\n{edit}\n" if edit else "")}
    named = "from svc.app import issue_refund, lookup_order, support_agent"
    if edit and "svc.app" in edit:
        named = "import svc.app"
    outside = f"import operator\n\n{named}\n\n{edit}\n" if edit else ""
    return {"svc/__init__.py": "", "svc/app.py": _readme(tools), "main.py": outside}


@pytest.mark.parametrize("where", ["agent-module", "outside-the-scope"])
@pytest.mark.parametrize("edit", sorted(_LIST_EDITS))
def test_a_list_changed_after_construction_withholds_a_row_the_search_left_no_reason(repo, edit, where):
    outside = where == "outside-the-scope"
    base = commit(repo, _edited(where, _LIST_EDITS[edit]))
    head = commit(repo, _edited(where, _LIST_EDITS[edit] if outside else "", BASE_TOOLS))

    result = run(repo, base, head)

    assert result["scope_selection"]["scopes"] == ["svc" if outside else "."]
    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", "removed", [])
    place = "the repository's main.py:" if outside else "app.py:"
    assert any(place in reason for reason in _reasons(row)), _reasons(row)
    assert result["comparison_status"] == "partial"
    assert "assumptions" in result  # The row's own doubts were answered.


@pytest.mark.parametrize("where", ["agent-module", "outside-the-scope"])
def test_a_real_removal_is_stated_whatever_reads_the_list(repo, where):
    # A read is one of the forms the search follows (#1250 round 8), in the agent's module or another: its list's
    # length, and each tool's name.
    agent = "support_agent" if where == "agent-module" else "svc.app.support_agent"
    reads = f"print(len({agent}.tools))\nNAMES = [tool.name for tool in {agent}.tools]"
    base = commit(repo, _edited(where, reads))
    head = commit(repo, _edited(where, reads, BASE_TOOLS))

    result = run(repo, base, head)

    [row] = result["rows"]
    assert (row["change"], row["uncertainty"], row["caveats"]) == ("removed", {}, [])
    assert result["comparison_status"] == "compared"


@pytest.mark.parametrize(
    ("files", "caveat"),
    [
        # In a module that imports the agent, through another name for it.
        (
            {"main.py": "from svc.app import issue_refund, support_agent\n\nfor one in [support_agent]:\n    list.remove(one.tools, issue_refund)\n"},
            "main.py:4 hands on one.tools",
        ),
        ({"main.py": "import operator\n\nfrom svc.app import support_agent\n\noperator.attrgetter('tools')(support_agent).clear()\n"},
         "main.py:5 hands on an object.tools"),
        # The agent's own name, through a package that re-exports it.
        (
            {"svc/__init__.py": "from svc.app import support_agent\n", "main.py": "from svc import support_agent\n\nregister(support_agent.tools)\n"},
            "main.py:3 hands on support_agent.tools",
        ),
        # In a module no import connects to the agent's: what it is handed may be the agent's all the same.
        ({"main.py": "from settings import load\n\nstart(load().tools)\n", "settings.py": "def load():\n    return 1\n"}, "main.py:3 hands on load().tools"),
        ({"client.py": "async def tools(session):\n    found = await session.list_tools()\n    return found.tools\n"}, "client.py:3 hands on found.tools"),
        # Certainly another object's, another list, or only read.
        ({"main.py": "from models import Payload\n\npayload = Payload()\nstart(payload.tools)\n", "models.py": "class Payload:\n    tools = []\n"}, None),
        ({"main.py": "class Registry:\n    def all(self):\n        return self.tools\n"}, None),
        # (Another list's doubt is the agent's, so the answer is partial, but no doubt about this row.)
        ({"main.py": "def route(request):\n    start(request.handoffs)\n"}, ""),
        ({"main.py": "def names(request):\n    return [tool.name for tool in request.tools]\n"}, None),
    ],
    ids=[
        "another-name", "by-its-name", "re-exported", "a-configuration", "an-mcp-client",
        "a-class-the-repository-defines", "its-own-instance", "another-list", "only-read",
    ],
)
def test_a_list_handed_on_anywhere_is_a_caveat_unless_it_is_certainly_not_this_agents(repo, files, caveat):
    base = commit(repo, {"svc/__init__.py": "", "svc/app.py": _readme(BASE_TOOLS), **files})
    head = commit(repo, {"svc/app.py": _readme()})

    result = run(repo, base, head)

    [row] = result["rows"]
    assert (row["tool"], row["change"]) == ("issue_refund", "added")
    assert any(caveat in c["reason"] for c in row["caveats"]) if caveat else row["caveats"] == []
    assert result["comparison_status"] == ("compared" if caveat is None else "partial")


@pytest.mark.parametrize(
    ("code", "said", "target"),
    [
        ("a.tools.clear()", "changes a.tools", "a"),
        ("a.tools.append(t)", "changes a.tools", "a"),
        ("a.tools.reverse()", "changes a.tools", "a"),
        ("drop(a.tools)", "hands on a.tools", "a"),
        ("setattr(a, name, [])", "may change any list of a", "a"),
        ("import operator\noperator.attrgetter('tools')(a)", "hands on an object.tools", None),
        ("match a:\n    case Agent(tools=held):\n        held.clear()", "hands on an object.tools", None),
        ("payload = Request()\npayload.tools = []", "changes payload.tools", None),
        ("class Proxy:\n    def __getattr__(self, name):\n        return getattr(a, name)\n\n\nproxy = Proxy()\nproxy.tools = []", "changes proxy.tools", None),
        ("class Same:\n    def __new__(cls):\n        return a\n\n\nsame = Same()\nsame.tools = []", "changes same.tools", None),
        ("class Plain:\n    pass\n\n\nplain = Plain()\nplain.tools = []", None, None),
        ("@dataclass\nclass Plain:\n    pass\n\n\nplain = Plain()\nplain.tools = []", None, None),
        # A metaclass, a decorator, or a base that stands in may put another object in its place.
        ("class Meta(type):\n    def __call__(cls):\n        return a\n\n\nclass Same(metaclass=Meta):\n    pass\n\n\nsame = Same()\nsame.tools = []", "changes same.tools", None),
        ("@wrap\nclass Same:\n    pass\n\n\nsame = Same()\nsame.tools = []", "changes same.tools", None),
        ("class Base:\n    def __new__(cls):\n        return a\n\n\nclass Same(Base):\n    pass\n\n\nsame = Same()\nsame.tools = []", "changes same.tools", None),
        # A copy given lists of its own is a copy, once, however it is spelled.
        ("a.clone(tools=[])", "copies with new capabilities: a.clone(tools=[])", "a"),
        ("import copy\ncopy.replace(a, tools=[])", "copies a with new capabilities", "a"),
        # A name given another object changes no list of the one it named.
        ("from agents import Agent\nb = Agent(name='b', tools=[])\nb = harden(b)", None, None),
    ],
)
def test_a_list_change_is_tied_to_what_its_module_imports(code, said, target):
    index = _index({"svc/app.py": "", "main.py": "from svc.app import a\n" + code + "\n"})
    found = [(item.text, item.target) for item in index.items if item.kind == "capability"]
    assert found == ([(said, target)] if said else [])
    assert all(item.copy == item.text.startswith("copies") for item in index.items if item.kind == "capability")


@pytest.mark.parametrize(
    ("models", "said"),
    [
        ("class Payload:\n    pass\n", None),
        # A class derived from one that stands in, in another module, by name.
        ("from base import Base\n\n\nclass Payload(Base):\n    pass\n", "changes payload.tools"),
        ("@register\nclass Payload:\n    pass\n", "changes payload.tools"),
    ],
)
def test_an_instance_of_a_repository_class_is_another_object_only_if_the_class_cannot_stand_in(models, said):
    index = _index({
        "base.py": "class Base:\n    def __new__(cls, *args):\n        return args[0]\n",
        "models.py": models,
        "main.py": "from models import Payload\nfrom svc import a\npayload = Payload(a)\npayload.tools = []\n",
    })
    found = [item.text for item in index.items if item.kind == "capability"]
    assert found == ([said] if said else [])


def test_one_name_given_two_lists_is_tied_to_each():
    # What is done with a name is read once for each scope and name; whose list it is given is not.
    given = "from svc.app import a, b\n\n\ndef f():\n    held = a.tools\n    held = b.tools\n    held.clear()\n    held = make().tools\n"
    index = _index({"svc/app.py": "", "main.py": given})
    assert [(item.line, item.text, item.target) for item in index.items if item.kind == "capability"] == [
        (5, "changes a.tools", "a"), (6, "changes b.tools", "b"), (8, "changes make().tools", None),
    ]


def test_a_tied_write_is_set_aside_only_for_another_agent_the_comparison_read():
    from agents_shipgate.cli.application_diff import _reaches
    from agents_shipgate.cli.application_evidence import Interference

    def write(target, module, sole_import=True):
        return Interference(
            "capability", "main.py", 3, "calls x.tools.clear()", target=target, module=module, sole_import=sole_import
        )

    mine, other = ({"support_agent", "default_agent"}, "svc/app.py"), ({"billing_agent"}, "svc/billing.py")
    assert _reaches(write("default_agent", "svc.app"), *mine, [(other[1], other[0])]) is True
    assert _reaches(write("billing_agent", "svc.billing"), *mine, [(other[1], other[0])]) is False
    # A name that is no agent the comparison read: not established, a caveat.
    assert _reaches(write("registry", "svc.app"), *mine, [(other[1], other[0])]) is None
    assert _reaches(write("support_agent", "vendor.app"), *mine, [(other[1], other[0])]) is None
    # #1250 review, round 3 (mutation R1d): modules match by whole dotted
    # components; `app` is not `svc.myapp`, so the write is not set aside.
    assert _reaches(write("default", "app"), {"support_agent"}, "svc/app.py", [("svc/myapp.py", {"default"})]) is None
    assert _reaches(write("billing_agent", "billing"), *mine, [(other[1], other[0])]) is False
    # A module the search could not name (a relative import) is this agent's
    # when the name is, and never another agent's.
    assert _reaches(write("support_agent", ""), *mine, [(other[1], other[0])]) is True
    assert _reaches(write("billing_agent", ""), *mine, [(other[1], other[0])]) is None
    # #1250 review, round 6: an import that is not the name's one binding
    # where the write is (`from svc.billing import billing_agent` then
    # `billing_agent = …`) sets nothing aside; a write to this agent is still its.
    assert _reaches(write("billing_agent", "svc.billing", False), *mine, [(other[1], other[0])]) is None
    assert _reaches(write("default_agent", "svc.app", False), *mine, [(other[1], other[0])]) is True


def test_a_helper_is_looked_into_once_and_a_cycle_is_not_taken_for_its_answer():
    # #1250 rounds 6 and 7: each helper parameter is summarised once per search, and a parameter is followed
    # only if every parameter it reaches is (`b` reaches `a`, which hands it to `ext.run`): a cycle is no answer.
    from agents_shipgate.cli.application_uses import unfollowed_uses

    code = "import ext\n\n\ndef a(agent):\n    b(agent)\n    ext.run(agent)\n\n\ndef b(agent):\n    a(agent)\n\n\na(agent)\nb(agent)\n"
    index = _index({"app.py": "from agents import Agent\nagent = Agent(name='a')\n" + code})
    assert [item.line for item in unfollowed_uses(index, "app.py", {"agent"}, 2)] == [15, 16]
    assert index.memo["helpers"].verdicts[("app.py", "a", 6, "agent")] is False
    assert list(index.memo["helpers"].tables) == ["app.py"]


@pytest.mark.parametrize(("then", "lines"), [("def then(agent):\n", []), ("@wrap\ndef then(agent):\n", [3])])
def test_a_helper_that_hands_it_to_a_function_the_search_cannot_resolve_is_not_followed(then, lines):
    # #1250 round 7: every parameter a use reaches must be resolved; a decorated one is not.
    from agents_shipgate.cli.application_uses import unfollowed_uses

    util = "from ext import wrap\n\n\ndef go(agent):\n    then(agent)\n\n\n" + then + "    print(agent.name)\n"
    index = _index({"app.py": "from agents import Agent\nfrom util import go\nagent = Agent(name='a')\ngo(agent)\n", "util.py": util})
    assert [item.line for item in unfollowed_uses(index, "app.py", {"agent"}, 3)] == [4] * bool(lines)


def test_a_search_too_deep_or_with_no_construction_leaves_a_caveat(monkeypatch):
    # #1250 round 8: the two fail-closed branches of `unfollowed_uses`.
    from agents_shipgate.cli import application_uses

    files = {"app.py": "from agents import Agent\nagent = Agent(name='a')\nprint(1)\n"}
    [found] = application_uses.unfollowed_uses(_index(files), "app.py", {"agent"}, 3)
    assert "finds no construction" in found.text

    def deep(self):
        raise RecursionError

    monkeypatch.setattr(application_uses._Search, "run", deep)
    [found] = application_uses.unfollowed_uses(_index(files), "app.py", {"agent"}, 2)
    assert "nested too deeply" in found.text


def _classified(code: str, target: str, *, helper: bool = False) -> str:
    """The form `classify` gives the first `target` node (by its source) in `code`, where `src` is the agent."""

    from agents_shipgate.cli.application_uses import Context, _Module, classify

    tree = ast.parse(code)
    module = _Module("app.py", tree, EvidenceIndex(modules=application_evidence._Modules(["app.py"])))
    after = HEADER.count("\n")
    found = [node for node in ast.walk(tree) if isinstance(node, ast.expr) and node.lineno > after and ast.unparse(node) == target]
    node = min(found, key=lambda item: (item.lineno, item.col_offset))
    function = module.function_of(node) if helper else None
    # A summary follows the parameter of the outermost function it is in.
    while function is not None and module.function_of(function) is not None:
        function = module.function_of(function)
    return classify(module, node, Context(helper=function)).form


HEADER = "from agents import Agent, Runner\nimport copy\nimport ext\nimport json\nsrc = Agent(name='a')\n"


@pytest.mark.parametrize(
    ("code", "target", "form"),
    [
        ("src", "src", "dropped"),
        ("x = src", "src", "value"),
        ("x.y = src", "src", "unknown"),
        ("class C:\n    x = src", "src", "unknown"),
        ("print(src.name)", "src", "read-only field"),
        ("print(src.tools)", "src", "value"),
        ("src.__dict__", "src", "unknown"),
        ("src.tools = []", "src", "unknown"),
        ("src[0]", "src", "value"),
        ("REG[src]", "src", "unknown"),
        ("[src]", "src", "value"),
        ("{src: 1}", "src", "unknown"),
        ("{1: src}", "src", "value"),
        ("ok = src is None", "src", "identity"),
        ("ok = src == 'a'", "src", "compared with literals"),
        ("ok = src == other", "src", "unknown"),
        ("ok = src in registry", "src", "unknown"),
        ("ok = not src", "src", "truth"),
        ("ok = -src", "src", "unknown"),
        ("if src:\n    pass", "src", "truth"),
        ("x = f'{src}'", "src", "formatted"),
        ("for a in src:\n    pass", "src", "value"),
        ("for a.b in src:\n    pass", "src", "unknown"),
        ("x = [a for a in src]", "src", "value"),
        ("x = [src for a in y]", "src", "value"),
        ("with src as s:\n    pass", "src", "value"),
        ("with src:\n    pass", "src", "entered"),
        ("src()", "src", "value"),
        ("print(src)", "src", "read-only call"),
        ("print(src, file=f)", "src", "unknown"),
        ("ok = isinstance(src, Agent)", "src", "class check"),
        ("ok = isinstance(src, (Agent, str))", "src", "class check"),
        ("ok = isinstance(src, ext.Base)", "src", "unknown"),
        ("ok = hasattr(src, 'tools')", "src", "asked"),
        # Only the first argument is asked about.
        ("ok = hasattr('x', src)", "src", "unknown"),
        ("x = getattr(src, 'name')", "src", "read-only field"),
        ("x = getattr(src, 'tools')", "src", "value"),
        ("x = getattr(src, n)", "src", "unknown"),
        ("x = copy.copy(src)", "src", "value"),
        ("x = list(src)", "src", "value"),
        ("ext.keep(src)", "src", "unknown"),
        ("json.dumps(src, default=ext.keep)", "src", "unknown"),
        ("Runner.run_sync(src, 'x')", "src", "value"),
        ("x = Agent(name='o', handoffs=[src])", "[src]", "value"),
        ("ext.keep(*src)", "src", "unknown"),
        ("ext.keep(**src)", "src", "unknown"),
        ("async def f():\n    await src", "src", "value"),
        ("x = src or y", "src", "value"),
        ("x = (y := src)", "src", "value"),
        ("x = src if c else None", "src", "value"),
        ("x = a if src else b", "src", "truth"),
        ("def f():\n    return src", "src", "value"),
        ("lambda: src", "src", "unknown"),
        ("def f(a=src):\n    pass", "src", "unknown"),
        ("raise src", "src", "unknown"),
        ("x = src + 1", "src", "unknown"),
        ("del x[src]", "src", "unknown"),
        ("match src:\n    case _:\n        pass", "src", "unknown"),
        ("assert True, src", "src", "unknown"),
        ("x = (src,)", "src", "value"),
        ("x = {src}", "src", "value"),
    ],
)
def test_one_classifier_decides_every_appearance(code, target, form):
    # #1250 round 8: each allowed form, a new agent value, or unknown.
    assert _classified(HEADER + code, target) == form


def test_in_a_repository_function_a_return_gives_it_back_to_the_call():
    assert _classified(HEADER + "def f(a):\n    return a", "a", helper=True) == "returned"
    # #1250 round 8: a function nested in it that gives it back keeps it, for whoever calls that one.
    assert _classified(HEADER + "def f(a):\n    def inner():\n        return a\n\n    return 1", "a", helper=True) == "unknown"


_DEPRECATED_NODES = frozenset({"Num", "Str", "Bytes", "NameConstant", "Ellipsis", "Index", "ExtSlice", "Suite", "AugLoad", "AugStore", "Param"})


def test_every_other_node_type_is_unknown():
    # #1250 round 8: the classifier's default is unknown; nothing it does not list is allowed.
    from agents_shipgate.cli.application_uses import _FORMS, Context, classify

    child = ast.Name(id="src", ctx=ast.Load())
    listed = set(_FORMS)
    kinds: list[type] = []
    pending = [ast.AST]
    while pending:  # Ends: the class tree is finite.
        kind = pending.pop()
        pending.extend(kind.__subclasses__())
        if not kind.__subclasses__() and kind not in listed and kind.__name__ not in _DEPRECATED_NODES:
            kinds.append(kind)
    assert len(kinds) > 50

    class Stub:
        parents: dict = {}

    for kind in kinds:
        stub = Stub()
        stub.parents = {child: kind.__new__(kind)}  # No fields: none is read for a type not on the list.
        assert classify(stub, child, Context()).form == "unknown", kind.__name__


@pytest.mark.parametrize("cycle", [True, False])
def test_a_cycle_of_helpers_that_only_read_it_is_followed(cycle):
    from agents_shipgate.cli.application_uses import unfollowed_uses

    back = "    a(agent)\n" if cycle else ""
    code = f"def a(agent):\n    b(agent)\n    print(agent.name)\n\n\ndef b(agent):\n{back}    print(agent.name)\n\n\na(agent)\n"
    index = _index({"app.py": "from agents import Agent\nagent = Agent(name='a')\n" + code})
    assert unfollowed_uses(index, "app.py", {"agent"}, 2) == []


def test_a_question_past_the_looks_it_may_take_is_not_followed(monkeypatch):
    # #1250 round 7: the bound's direction is pinned. A clean chain of 6 helpers is followed under the bound, and
    # not past it.
    from agents_shipgate.cli import application_uses

    chain = "".join(f"def h{k}(agent):\n    h{k + 1}(agent)\n\n\n" for k in range(5)) + "def h5(agent):\n    print(agent.name)\n\n\nh0(agent)\n"
    files = {"app.py": "from agents import Agent\nagent = Agent(name='a')\n" + chain}
    assert application_uses.unfollowed_uses(_index(files), "app.py", {"agent"}, 2) == []
    monkeypatch.setattr(application_uses, "_HELPER_LOOKS", 3)
    assert [item.line for item in application_uses.unfollowed_uses(_index(files), "app.py", {"agent"}, 2)] == [27]


@pytest.mark.parametrize(
    ("base", "said"),
    [
        ("class Base:\n    pass\n", None),
        # #1250 round 6: a base in another module that stands in for another object.
        ("class Base:\n    def __getattr__(self, name):\n        return getattr(self.held, name)\n", "changes proxy.tools"),
        ("class Root:\n    def __new__(cls, *args):\n        return args[0]\n\n\nclass Base(Root):\n    pass\n", "changes proxy.tools"),
    ],
)
def test_a_class_of_the_module_is_another_object_only_if_no_base_elsewhere_stands_in(base, said):
    index = _index({
        "base.py": base,
        "main.py": "from base import Base\n\n\nclass Proxy(Base):\n    pass\n\n\nproxy = Proxy()\nproxy.tools = []\n",
    })
    assert [item.text for item in index.items if item.kind == "capability"] == ([said] if said else [])


@pytest.mark.parametrize(
    ("links", "led"),
    [
        ({"a": "pkg"}, {"a": "pkg"}),
        ({"a": "b", "b": "pkg/app.py"}, {"a": "pkg/app.py", "b": "pkg/app.py"}),
        ({"d/a": "../pkg"}, {"d/a": "pkg"}),
        ({"a": "."}, {"a": ""}),
        # Out of the repository (where a path may come back in), or a loop: not known (#1250 round 7).
        ({"a": "../outside"}, {"a": None}),
        ({"a": "/etc"}, {"a": None}),
        ({"a": "b", "b": "a"}, {"a": None, "b": None}),
        # A link made on Windows (#1252 review).
        ({"a": "sub\\..\\pkg"}, {"a": "pkg"}),
        ({"a": "C:\\pkg"}, {"a": None}),
    ],
)
def test_a_link_leads_where_the_system_would_follow_it(links, led):
    # #1250 round 6, with #1148's design: from the links' own blobs, at most 40 deep.
    index = EvidenceIndex(links=[(path, path, len(target)) for path, target in links.items()],
                          read_links=lambda pending: {path: links[path] for path, _, _ in pending})
    assert index.linked() == led


def test_a_link_not_read_or_followed_too_far_is_not_known(monkeypatch):
    index = EvidenceIndex(links=[("big", "big", application_evidence.MAX_LINK_BYTES + 1)], read_links=lambda pending: {})
    assert index.linked() == {"big": None}
    monkeypatch.setattr(application_evidence, "MAX_LINK_STEPS", 3)
    deep = EvidenceIndex(links=[("a", "a", 9)], read_links=lambda pending: {"a": "x/y/z/w/v"})
    assert deep.linked() == {"a": None}


def test_a_link_the_search_cannot_follow_may_lead_to_the_agent():
    from agents_shipgate.cli.application_uses import _through_links

    index = EvidenceIndex(
        links=[("big", "big", application_evidence.MAX_LINK_BYTES + 1), ("docs", "docs", 3)],
        read_links=lambda pending: {path: "doc" for path, _, _ in pending},
    )
    found = _through_links(index, "pkg/app.py", 3, {"pkg/app.py"})
    assert [(item.path, item.text) for item in found] == [
        ("big", "is a link the search could not follow inside the repository, which may lead to it")
    ]


def test_an_agent_class_is_the_frameworks_or_one_its_module_derives_from_it():
    # #1250 round 7: what places a Google ADK agent; never a class only named like one.
    from agents_shipgate.cli.application_evidence import constructs_agent

    tree = ast.parse(
        "from google.adk.agents import Agent, LlmAgent as Llm\nfrom google.adk import agents as ga\n\n\n"
        "class Base(Agent):\n    pass\n\n\nclass MyAgent(Base):\n    pass\n\n\nclass FakeAgent:\n    pass\n"
    )
    constructs = constructs_agent(tree)
    names = ["Agent", "Llm", "ga.Agent", "ga.LlmAgent", "Base", "MyAgent", "FakeAgent", "OtherAgent", "ga.Runner"]
    assert [name for name in names if constructs(ast.parse(f"{name}()").body[0].value.func)] == names[:6]


def test_more_links_than_the_bound_leave_its_uses_open(monkeypatch):
    from agents_shipgate.cli import application_uses

    monkeypatch.setattr(application_uses, "MAX_LINKS", 1)
    index = EvidenceIndex(links=[("a", "a", 1), ("b", "b", 1)], read_links=lambda pending: {"a": "x", "b": "y"})
    [found] = application_uses._through_links(index, "pkg/app.py", 3, {"pkg/app.py"})
    assert "holds more than 1" in found.text


@pytest.mark.parametrize(
    ("files", "link", "target", "caveat"),
    [
        # #1250 round 7: a link to a module that holds it, or a directory with one.
        ({"main.py": "from pkg import app\n", "x.py": "from main_link import app\nimport vendor_lib\n\nvendor_lib.keep(app.support_agent)\n"}, "main_link.py", "main.py", True),
        ({"lib/__init__.py": "from pkg import app\n", "x.py": "from lib_link import app\nimport vendor_lib\n\nvendor_lib.keep(app.support_agent)\n"}, "lib_link", "lib", True),
        # Out of the repository, where it may come back in.
        ({}, "pkg_link", "../elsewhere/pkg", True),
        ({}, "pkg_link", "/opt/pkg", True),
        # A name no import may use, or a link to a module that holds nothing of it.
        ({}, "notes.md", "../elsewhere/notes.md", False),
        ({"other.py": "x = 1\n"}, "other_link.py", "other.py", False),
    ],
)
def test_a_link_to_a_module_that_holds_it_leaves_its_uses_open(repo, files, link, target, caveat):
    files = {"pkg/__init__.py": "", **files}
    base = commit(repo, {**files, "pkg/app.py": _readme(BASE_TOOLS)})
    (repo / link).symlink_to(target)
    head = commit(repo, {**files, "pkg/app.py": _readme()})

    result = run(repo, base, head, "--scope", "pkg")

    [row] = result["rows"]
    assert (row["tool"], row["change"]) == ("issue_refund", "added")
    assert any(link in caveat_["reason"] for caveat_ in row["caveats"]) is caveat


@pytest.mark.parametrize("target", ["pkg", "pkg/app.py", ".", None])
def test_a_link_to_the_agents_module_or_above_it_leaves_its_uses_open(repo, target):
    # #1250 round 6: `pkg_link -> pkg` imports the agent as `pkg_link.app`, which no import was matched to.
    files = {"pkg/__init__.py": "", "AGENTS.md": "x\n", "main.py": "from pkg_link.app import support_agent\nimport vendor_lib\n\nvendor_lib.keep(support_agent)\n"}
    base = commit(repo, {**files, "pkg/app.py": _readme(BASE_TOOLS)})
    if target is not None:
        (repo / "pkg_link").symlink_to(target)
    (repo / "CLAUDE.md").symlink_to("AGENTS.md")  # A link elsewhere is nothing.
    head = commit(repo, {**files, "pkg/app.py": _readme()})

    result = run(repo, base, head, "--scope", "pkg")

    [row] = result["rows"]
    assert (row["tool"], row["change"]) == ("issue_refund", "added")
    linked = [caveat for caveat in row["caveats"] if "pkg_link" in caveat["reason"]]
    assert bool(linked) is (target is not None)
    assert not any("CLAUDE.md" in caveat["reason"] for caveat in row["caveats"])
    assert result["comparison_status"] == ("partial" if target is not None else "compared")


_OTHER_DEFAULT = 'from agents import Agent\n\ndefault = Agent(name="other", instructions="x", tools=[])\n'


@pytest.mark.parametrize("alias", ["", "\n\ndef init():\n    global default\n    default = support_agent\n"],
                         ids=["no-alias", "global-alias"])
def test_a_write_is_not_set_aside_for_a_module_whose_name_merely_ends_alike(repo, alias):
    # #1250 review, round 3: `from app import default` names no module
    # `svc.myapp`, whose `default` is another agent; a function's `global`
    # name bound to the agent is the agent's name.
    files = {"main.py": "import sys\n\nfrom app import default\n\ndefault.tools.clear()\n", "svc/myapp.py": _OTHER_DEFAULT}
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS) + alias})
    head = commit(repo, {**files, "svc/app.py": _readme() + alias})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    if alias:
        assert row["change"] == "not_established"
        assert any("main.py:5" in reason for reason in _reasons(row))
    else:
        assert any("main.py:5" in caveat["reason"] for caveat in row["caveats"])


@pytest.mark.parametrize(
    "alias",
    [
        "\ndefault_agent: object = support_agent\n",
        "\nif True:\n    default_agent = support_agent\n",
        "\ndefault_agent, spare = support_agent, None\n",
    ],
    ids=["annotated", "conditional", "tuple"],
)
def test_every_module_scope_alias_of_the_agent_names_it(repo, alias):
    # #1250 review, round 3.
    files = {"svc/__init__.py": "", "main.py": "from svc.app import default_agent\n\ndefault_agent.tools.clear()\n"}
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS) + alias})
    head = commit(repo, {**files, "svc/app.py": _readme() + alias})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert row["change"] == "not_established"
    assert any("main.py:3" in reason for reason in _reasons(row))


def test_only_a_module_scope_alias_names_the_agent():
    from agents_shipgate.cli.application_diff import _module_aliases

    tree = ast.parse(
        "a = agent\nb: object = a\nif x:\n    c = agent\nd, e = agent, None\n"
        "def f():\n    g = agent\n    global h\n    h = agent\n"
        "class K:\n    i = agent\n"
    )
    assert sorted(_module_aliases(tree)) == [
        ("a", "b"), ("agent", "a"), ("agent", "c"), ("agent", "d"), ("agent", "h"),
    ]


_OTHER_REBOUND = (
    'from agents import Agent\n\nfrom svc import app\n\n'
    'b_agent = Agent(name="b", instructions="x", tools=[])\nx = b_agent\nx = REBOUND\n'
)


@pytest.mark.parametrize(
    ("rebound", "set_aside"),
    [("app.support_agent", False), ("b_agent", True)],
    ids=["rebound-to-this-agent", "only-the-other-agent"],
)
def test_a_write_is_set_aside_only_through_a_name_surely_bound_to_the_other_agent(repo, rebound, set_aside):
    # #1250 final review: `x = b_agent` then `x = app.support_agent` in
    # svc/other.py; `from svc.other import x; x.tools.clear()` may write
    # either agent, so it is a caveat, never set aside as b_agent's.
    files = {
        "svc/__init__.py": "",
        "svc/other.py": _OTHER_REBOUND.replace("REBOUND", rebound),
        "main.py": "from svc.other import x\n\nx.tools.clear()\n",
    }
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS)})
    head = commit(repo, {**files, "svc/app.py": _readme()})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    named = [*_reasons(row), *(caveat["reason"] for caveat in row["caveats"])]
    assert any("main.py:3" in reason for reason in named) is not set_aside, row


def test_a_name_is_settled_only_where_every_binding_in_its_scope_is_the_agent():
    from agents_shipgate.cli.application_diff import _settled_names

    def settled(source, names):
        return set(_settled_names(ast.parse(source), set(names), 1).module)

    built = "b = Agent()\n"
    assert settled(built + "x = b\n", {"b", "x"}) == {"b", "x"}
    assert settled(built + "x = b\nx = other\n", {"b", "x"}) == {"b"}
    assert settled(built + "x = b\ny = x\nx = c.d\n", {"b", "x", "y"}) == {"b"}
    assert settled(built + "x, z = b, 1\n", {"b", "x"}) == {"b", "x"}
    assert settled(built + "if t:\n    x = b\nelse:\n    x = c\n", {"b", "x"}) == {"b"}
    assert settled(built + "x = b\ndef f():\n    global x\n    x = c\n", {"b", "x"}) == {"b"}
    assert settled(built + "x = b\ny = [x for x in z]\n", {"b", "x"}) == {"b"}
    for rebinding in ("for x in y:\n    pass\n", "import x\n", "def x():\n    pass\n", "x += 1\n",
                      "with y as x:\n    pass\n", "del x\n", "(x := c)\n"):
        assert settled(built + "x = b\n" + rebinding, {"b", "x"}) == {"b"}, rebinding
    for anything in ("from m import *\n", "globals()['x'] = c\n", "vars()\n", "exec(s)\n"):
        assert settled(built + "x = b\n" + anything, {"b", "x"}) == set(), anything
    # A name no statement binds is not surely the agent's.
    assert settled("Agent()\n", {"b"}) == set()

    # A function's own names are read in it: a local or a parameter of that
    # name is not the module's, and the module's stays settled.
    local = _settled_names(ast.parse(built + "x = b\ndef f(x):\n    x.tools.clear()\n"), {"b", "x"}, 1)
    assert local.module == {"b", "x"}
    assert local.holds("x") and not local.holds("x", 3) and local.holds("b", 3)
    # Agentic-AI-Scientist#2's shape: built in one function, rebound from a
    # call in another; a write in the first is the agent's, in the second not.
    split = _settled_names(ast.parse(
        "def build():\n    proposer = Agent()\n    proposer.handoffs = []\n    return proposer\n"
        "def run():\n    proposer = build()\n    proposer.tools.clear()\n"
    ), {"proposer"}, 2)
    assert split.holds("proposer", 3) and not split.holds("proposer", 7) and not split.holds("proposer")
    # An agent whose module cannot be read has nothing settled, in the same
    # shape: cinescout-ai#9's Google ADK agents carry a location with no line
    # (`app/agent.py`), and a plain set there crashed `_raise_writes`.
    from pathlib import Path

    from agents_shipgate.cli.application_diff import _agent_names

    for location in ("app/agent.py", "app/agent.py:1"):
        names, unread, line = _agent_names(Path("/nonexistent"), "app/agent.py", location, "adk_agent")
        assert names == {"adk_agent"} and not unread.without({"x"}).holds("adk_agent") and line is None, location


_OTHER_AGENT_X = 'from agents import Agent\n\nx = Agent(name="b", instructions="x", tools=[])\n'
_THIRD = {
    "attribute": "from svc import app, other\n\nother.x = app.support_agent\n",
    "setattr": "from svc import app, other\n\nsetattr(other, 'x', app.support_agent)\n",
    "computed-setattr": "from svc import app, other\n\nname = 'x'\nsetattr(other, name, app.support_agent)\n",
    "namespace": "from svc import app, other\n\nvars(other)['x'] = app.support_agent\n",
    "sys-modules": "import sys\n\nfrom svc import app\n\nsys.modules['svc.other'].x = app.support_agent\n",
}


@pytest.mark.parametrize("form", list(_THIRD))
@pytest.mark.parametrize("write", ["main.py", "svc/other.py"])
def test_a_name_another_module_binds_from_outside_is_never_set_aside(repo, form, write):
    # #1250 review, round 6: third.py binds `x` in svc/other.py; a write
    # through `x`, from main.py or inside svc/other.py, may be support_agent's.
    files = {"svc/__init__.py": "", "svc/other.py": _OTHER_AGENT_X, "third.py": _THIRD[form]}
    if write == "main.py":
        files["main.py"] = "from svc.other import x\n\nx.tools.clear()\n"
    else:
        files["svc/other.py"] = _OTHER_AGENT_X + "\n\ndef strip():\n    x.tools.clear()\n"
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS)})
    head = commit(repo, {**files, "svc/app.py": _readme()})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert row["change"] == "not_established" or row["caveats"], row
    assert result["comparison_status"] != "compared"


_UNRESOLVED = {
    "module-alias": "from svc import app, other\n\nm = other\nm.x = app.support_agent\n",
    "list-item": "from svc import app, other\n\nm = [other][0]\nm.x = app.support_agent\n",
    "getattr": "import svc\nfrom svc import app\n\ngetattr(svc, 'other').x = app.support_agent\n",
    "parameter": "from svc import app, other\n\n\ndef patch(mod):\n    mod.x = app.support_agent\n\n\npatch(other)\n",
    "unknown-lookup": "import sys\n\nfrom svc import app\n\nsetattr(sys.modules[NAME], 'x', app.support_agent)\n",
    "exec-string": "from svc import app, other\n\nexec('other.x = app.support_agent')\n",
    # Round 8: every other way to reach exec, and a module replaced in sys.modules.
    "exec-imported-alias": "from builtins import exec as run\n\nrun('from svc import app, other; other.x = app.support_agent')\n",
    "exec-getattr": "import builtins\n\ngetattr(builtins, 'exec')('from svc import app, other; other.x = app.support_agent')\n",
    "exec-dunder-builtins": "__builtins__['exec']('from svc import app, other; other.x = app.support_agent')\n",
    "exec-name-alias": "e = exec\ne('from svc import app, other; other.x = app.support_agent')\n",
    "module-type-proxy": (
        "import sys\nimport types\n\nfrom svc import app\n\nm = types.ModuleType('svc.other')\n"
        "sys.modules['svc.other'] = m\nm.x = app.support_agent\n"
    ),
    "sys-modules-replaced": (
        "import sys\n\nfrom svc import app\n\n\nclass Proxy:\n    x = app.support_agent\n\n\n"
        "sys.modules['svc.other'] = Proxy()\n"
    ),
    "computed-setattr-parameter": (
        "from svc import app, other\n\n\ndef patch(mod, name, value):\n    setattr(mod, name, value)\n\n\n"
        "patch(other, 'x', app.support_agent)\n"
    ),
    # A name is tied to a module only when all it is bound to is that one
    # module: here the search read one of two, and missed svc/other.py.
    "attribute-of-a-module": "import hub\n\nfrom svc import app\n\nm = hub.sub\nm.x = app.support_agent\n",
    "two-imports": (
        "if FLAG:\n    from svc import other as m\nelse:\n    from svc import app as m\n\n"
        "from svc import app\n\nm.x = app.support_agent\n"
    ),
    "lookup-then-rebound": (
        "import importlib\n\nfrom svc import app, other\n\nm = importlib.import_module('svc.app')\nm = other\n"
        "m.x = app.support_agent\n"
    ),
    "alias-of-a-rebound-name": (
        "from svc import app, other\n\nhandle = app\nhandle = [other][0]\nm = handle\nm.x = app.support_agent\n"
    ),
}


@pytest.mark.parametrize("form", list(_UNRESOLVED))
def test_a_write_through_a_receiver_the_search_cannot_resolve_sets_nothing_aside(repo, form):
    # #1250 review, round 7: a third module writes `x` through a receiver that
    # is (or may be) svc/other.py; the write could bind `x` in any module.
    files = {
        "svc/__init__.py": "", "svc/other.py": _OTHER_AGENT_X, "third.py": _UNRESOLVED[form],
        "main.py": "from svc.other import x\n\nx.tools.clear()\n",
    }
    if "hub" in _UNRESOLVED[form]:
        files["hub.py"] = "from svc import other as sub\n"
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS)})
    head = commit(repo, {**files, "svc/app.py": _readme()})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert row["change"] == "not_established" or row["caveats"], row
    assert result["comparison_status"] != "compared"


def test_a_receiver_is_resolved_to_modules_or_taken_for_any_module():
    index = _index({
        "svc/__init__.py": "",
        "svc/other.py": "x = 1\n",
        "a.py": "from svc import other\n\nm = other\nn = m\nn.x = 1\n",
        "b.py": "from svc import other\n\nm = [other][0]\nm.p = 1\n",
        "c.py": "import svc\n\ngetattr(svc, 'other').q = 1\n",
        "d.py": "from svc import other\n\n\ndef f(mod):\n    mod.r = 1\n\n\nf(other)\n",
        "e.py": "class C:\n    def go(self):\n        self.s = 1\n        self.inner.t = 1\n\n\nthing = Thing()\nthing.u = 1\n",
        "f.py": "def load(settings, name):\n    setattr(settings, name, 1)\n",
        "g.py": "from svc import other\n\n\ndef go(self):\n    self = other\n    self.v = 1\n",
    })
    assert index.external_bindings["svc/other.py"] == {"x"}
    # A list item, getattr, a parameter and what `self.inner` holds may be any
    # module; `self` itself and a plain object are not, unless `self` is
    # assigned a module. A computed name on such a receiver may be any name.
    assert index.external_bindings["*"] == {"p", "q", "r", "t", "v", None}
    # A module built with types.ModuleType is a module, not a plain value; a
    # sys.modules entry stored replaces every name of that module.
    proxy = _index({
        "svc/__init__.py": "",
        "svc/other.py": "x = 1\n",
        "g.py": "import sys\nimport types\n\nm = types.ModuleType('anything')\nm.v = 1\nsys.modules['svc.other'] = m\n",
    })
    assert proxy.external_bindings["*"] == {"v"}
    assert proxy.external_bindings["svc/other.py"] == {None}


def test_an_import_rebound_in_the_importing_module_sets_nothing_aside(repo):
    # #1250 review, round 6: `x` is b's settled name in svc/m.py, but main.py
    # rebinds it after importing it.
    files = {
        "svc/__init__.py": "",
        "svc/m.py": _OTHER_AGENT_X,
        "main.py": "from svc import app\nfrom svc.m import x\n\nx = app.support_agent\nx.tools.clear()\n",
    }
    base = commit(repo, {**files, "svc/app.py": _readme(BASE_TOOLS)})
    head = commit(repo, {**files, "svc/app.py": _readme()})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    named = [*_reasons(row), *(caveat["reason"] for caveat in row["caveats"])]
    assert any("main.py:5" in reason for reason in named), row


def test_writes_into_a_module_namespace_are_recorded_as_its_bindings():
    index = _index({
        "svc/__init__.py": "",
        "svc/other.py": "x = 1\n",
        "a.py": "from svc import other\n\nother.x = 2\ndel other.y\nsetattr(other, 'z', 3)\n",
        "b.py": "import svc.other\n\nsvc.other.w = 4\n",
        "c.py": "from svc import other\n\nsetattr(other, name, 5)\n",
        "d.py": "import importlib\n\nm = importlib.import_module(name)\nm.v = 6\n",
        "e.py": "from svc import other\n\nvalue = Thing()\nvalue.x = 7\nother.x.attr = 8\n",
        "svc/self_patch.py": "import sys\n\nsys.modules[__name__].s = 1\nme = sys.modules[__name__]\nme.t = 2\n",
        "f.py": "import sys\n\nsys.modules['svc.self_patch'].u = 3\n",
    })
    assert index.external_bindings["svc/other.py"] == {"x", "y", "z", "w", None}
    # A run-time lookup the search cannot name, and `other.x`, which may hold
    # a module, may be any module; `value`, a plain object, is none.
    assert index.external_bindings["*"] == {"v", "attr"}
    # A lookup the search can name binds in that module only.
    assert index.external_bindings["svc/self_patch.py"] == {"s", "t", "u"}
    # `value.x = 7` is no module; `other.x.attr = 8` writes into what `x` holds, not `other`.
    assert "attr" not in index.external_bindings["svc/other.py"]


@pytest.mark.parametrize("regular", [True, False], ids=["regular-package", "namespace-package"])
def test_a_write_into_a_re_exported_framework_name_is_found_through_any_package(repo, regular):
    # #1250 review, round 2: "regular packages only" narrows what counts as
    # an answer, never what counts as a write.
    files = {
        "lib/bridge.py": "from agents import Agent as Carrier\n",
        "patch.py": "from lib.bridge import Carrier\n\nCarrier.__pydantic_validator__ = None\n",
    }
    if regular:
        files["lib/__init__.py"] = ""
    base = commit(repo, {"app.py": _readme(), **files})
    head = commit(repo, {"app.py": _readme(refund=DOUBLED)})

    result = run(repo, base, head)

    [row] = result["rows"]
    assert row["caveats"] and any("patch.py:3" in caveat["reason"] for caveat in row["caveats"])


def test_a_name_an_import_binds_is_no_plain_value(repo):
    manager = (
        "class Request:\n    pass\n\n\npayload = Request()\n\n\n"
        "def strip():\n    from app import support_agent as payload\n    payload.tools.clear()\n"
    )
    base = commit(repo, {"app.py": _readme(BASE_TOOLS), "manager.py": manager})
    head = commit(repo, {"app.py": _readme()})

    result = run(repo, base, head)

    assert not _stated_without_doubt(result)


@pytest.mark.parametrize("size", [1000, 300 * 1024], ids=["small", "over-256k"])
def test_a_python_script_without_an_extension_is_searched_end_to_end(repo, size):
    body = "#!/usr/bin/env python3\nimport agents\n\nagents.Agent = object\n"
    body += "#" + "x" * (size - len(body)) + "\n"
    base = commit(repo, {"app.py": _readme(), "bin/serve": body})
    head = commit(repo, {"app.py": _readme(refund=DOUBLED)})

    result = run(repo, base, head)

    [row] = result["rows"]
    assert row["caveats"] and any("bin/serve:4" in caveat["reason"] for caveat in row["caveats"])


def test_a_python_script_the_search_cannot_read_leaves_it_incomplete():
    big = "#!/usr/bin/env python\n" + "#" * (MAX_FILE_BYTES + 1) + "\n"
    texts = {"bin/big": big, "app.py": "x = 1\n"}
    files = [(path, str(number), len(text)) for number, (path, text) in enumerate(sorted(texts.items()))]
    index = build_index(files, lambda pending: {path: texts[path] for path, _, _ in pending}, is_test=lambda _: False)
    assert index.incomplete == f"bin/big exceeds {MAX_FILE_BYTES} bytes"
    # A script whose head reads as Python but whose text does not decode.
    heads = {"bin/run": b"#!/usr/bin/python3"}
    index = build_index(
        [("bin/run", "1", 20), ("app.py", "2", 6)],
        lambda pending: {path: "x = 1\n" for path, _, _ in pending if path == "app.py"},
        is_test=lambda _: False,
        read_heads=lambda pending: {path: heads[path] for path, _, _ in pending},
    )
    assert index.incomplete == "bin/run could not be read"
    # #1250 review, round 3 (F3a): a file whose first line cannot be read at
    # all may be a script; the search does not finish.
    index = build_index(
        [("bin/x", "1", 20), ("app.py", "2", 6)],
        lambda pending: {path: "x = 1\n" for path, _, _ in pending},
        is_test=lambda _: False,
        read_heads=lambda pending: {},
    )
    assert index.incomplete == "bin/x could not be read"


def test_a_large_file_is_read_only_for_its_first_line(repo):
    # #1250 review, round 3: a file without an extension is streamed through
    # the batch reader and only its head kept, so memory stays at one chunk;
    # a Python one too large to search leaves the search incomplete.
    import tracemalloc

    from agents_shipgate.cli import application_diff

    script = "#!/usr/bin/env python3\n" + "#" * (MAX_FILE_BYTES + 1) + "\n"
    data = b"\x00" * (8 * 1024 * 1024)
    base = commit(repo, {"app.py": _readme(BASE_TOOLS), "bin/big": script, "bin/data": data})
    head = commit(repo, {"app.py": _readme()})
    files = application_diff._repository_python(repo, base)
    pending = [item for item in files if item[0].startswith("bin/")]
    tracemalloc.start()
    try:
        heads = application_diff._batch_heads(repo, pending)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert heads == {"bin/big": b"#!/usr/bin/env python3", "bin/data": b"\x00" * 512}
    assert peak < 1024 * 1024, peak  # 10 MB read, one 64 KB chunk held at a time
    # A missing object answers no head, so the search does not finish.
    assert application_diff._batch_heads(repo, [("bin/x", "0" * 40, 1000)]) == {}

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "issue_refund"]
    assert row["change"] == "not_established"
    assert "assumptions" not in result


def test_the_head_stream_reads_any_chunking_and_stops_at_a_header_not_asked_for():
    from agents_shipgate.cli.application_diff import _HeadStream

    items = [("a", "1" * 40, 600), ("b", "2" * 40, 0), ("c", "3" * 40, 5)]
    blobs = [b"#!/usr/bin/python\n" + b"x" * 582, b"", b"ab\ncd"]
    stream = b"".join(
        f"{oid} blob {size}\n".encode() + blob + b"\n" for (_, oid, size), blob in zip(items, blobs, strict=True)
    )
    for step in (1, 2, 7, 64, 513, len(stream)):
        reader = _HeadStream(items)
        for at in range(0, len(stream), step):
            reader.feed(stream[at : at + step])
        assert not reader.failed, step
        assert reader.heads == {"a": blobs[0][:512], "b": b"", "c": b"ab\ncd"}, step
    missing = _HeadStream(items)
    missing.feed(("1" * 40 + " missing\n" + "2" * 40 + " blob 0\n\n").encode())
    assert missing.failed and missing.heads == {}
    resized = _HeadStream(items)
    resized.feed(stream.replace(b" blob 5\n", b" blob 4\n"))
    assert resized.failed and "c" not in resized.heads


def test_a_caller_reason_is_never_answered_or_dropped():
    """#1249 re-review: a joined reason whose tail names only a returned handle classes CALLER (D2).

    Its earlier clause may name something not read without a marker, so part 2
    must never promote or drop such a reason: it is not a stop, and the D2 gate
    keeps it and the derived reason it stands beside.
    """

    from agents_shipgate.cli.application_diff import (
        _DERIVED_INCOMPLETENESS,
        Observations,
        _settle_answered,
        _stops,
    )

    joined = (
        "The source initializer names 'f', but its binding is not established: something the reader did not read; "
        "OpenAI Agents SDK agent 'a' at app.py:3 uses a dynamic tools expression; its binding graph is incomplete. "
        "Not read: the caller's returned agent handle may change its capability list (app.py:9)."
    )
    assert reason_class(joined) == CALLER
    assert parse_stop(joined) is None
    derived = sorted(_DERIVED_INCOMPLETENESS)[0]
    side = Observations(scope=".")
    side.gap(joined, source="app.py", agent="a")
    side.gap(derived, source="app.py", agent="a")
    assert _stops(side) == {}
    _settle_answered(side, list(side.coverage_gaps), [], {("app.py", "a")}, set())
    assert [gap["reason"] for gap in side.coverage_gaps] == [joined, derived]


# -- the search ends, in work and memory that follow the repository ----------


class _OverBudget(BaseException):
    """The step budget is spent; no ``except Exception`` in the code under test hides it."""


@contextlib.contextmanager
def _steps(limit: int):
    """Count the lines and jumps the evidence search runs and stop it past ``limit``: a bound on work, never on time.

    ``sys.monitoring``, not ``sys.settrace``: coverage keeps its own trace function.
    """

    monitoring, ran = sys.monitoring, 0
    tool, events = monitoring.PROFILER_ID, (monitoring.events.LINE, monitoring.events.JUMP)

    def step(code, *_):
        nonlocal ran
        if code.co_filename != application_evidence.__file__:
            return monitoring.DISABLE
        ran += 1
        if ran > limit:
            raise _OverBudget(f"the evidence search ran more than {limit} steps")
        return None

    monitoring.use_tool_id(tool, "evidence-search-steps")
    try:
        for event in events:
            monitoring.register_callback(tool, event, step)
        monitoring.set_events(tool, events[0] | events[1])
        yield lambda: ran
    finally:
        monitoring.set_events(tool, monitoring.events.NO_EVENTS)
        for event in events:
            monitoring.register_callback(tool, event, None)
        monitoring.free_tool_id(tool)


#: Ordinary Python that gives a name bound to a module a value read from that
#: name. Each made the search for module aliases run without end: the name
#: gained a longer dotted module every round (`tqdm.tqdm`, `tqdm.tqdm.tqdm`, …).
_SELF_ASSIGNED = {
    "class-of-its-module": ("import tqdm\n\ntqdm = tqdm.tqdm\n", "tqdm"),
    "standard-library": ("import datetime\n\ndatetime = datetime.datetime\n", "datetime"),
    "two-targets": ("import StringIO\n\nStringIO = BytesIO = StringIO.StringIO\n", "StringIO"),
    "two-name-cycle": ("import lib\n\na = lib.x\nb = a\na = b.y\n", "a"),
    "cycle-of-single-bindings": ("a = b.x\nb = a.y\n", "a"),
    "climbing-loop": ("import node\n\n\ndef root(node):\n    while node:\n        node = node.parent\n", "node"),
    "module-the-repository-holds": ("import pkg\n\npkg = pkg.pkg\n", "pkg"),
}


@pytest.mark.parametrize("form", list(_SELF_ASSIGNED))
def test_a_name_assigned_from_itself_ends_the_search_and_may_be_any_module(form):
    source, name = _SELF_ASSIGNED[form]
    with _steps(5_000):
        index = _index({
            "pkg/__init__.py": "", "pkg/pkg.py": "x = 1\n", "util.py": source + f"\n{name}.mark = 1\n",
        })

    assert index.incomplete is None
    assert index.external_bindings == {"*": {"mark"}}


@pytest.mark.parametrize("form", list(_SELF_ASSIGNED))
def test_a_name_assigned_from_itself_elsewhere_leaves_the_readme_answer_as_it_is(repo, form):
    base = commit(repo, {"app.py": _readme(BASE_TOOLS), "lib/util.py": _SELF_ASSIGNED[form][0]})
    head = commit(repo, {"app.py": _readme()})

    with _steps(50_000):
        result = run(repo, base, head)

    [row] = result["rows"]
    assert (row["tool"], row["change"], row["caveats"]) == ("issue_refund", "added", [])
    assert result["comparison_status"] == "compared" and len(result["assumptions"]) == 1


def test_a_vendored_six_ends_the_search_and_its_import_hooks_keep_the_doubt(repo):
    six = pytest.importorskip("six")
    base = commit(repo, {"app.py": _readme(BASE_TOOLS), "lib/six.py": Path(six.__file__).read_text(encoding="utf-8")})
    head = commit(repo, {"app.py": _readme()})

    with _steps(2_000_000):
        result = run(repo, base, head)

    [row] = result["rows"]
    assert row["change"] == "not_established"
    assert any("sys.meta_path.append" in reason for reason in _reasons(row))


def _steps_to_index(texts: dict[str, str]) -> int:
    with _steps(5_000_000) as ran:
        assert _index(texts).incomplete is None
        return ran()


def test_following_module_aliases_costs_a_step_a_name_in_any_order():
    # `a9 = a8` … `a1 = a0`, `a0 = other`: last name first, so a search that
    # repeats until nothing is new would need a round for every name.
    def chain(length: int) -> dict[str, str]:
        names = "".join(f"a{n} = a{n - 1}\n" for n in range(length - 1, 0, -1))
        writes = "".join(f"a{n}.mark = 1\n" for n in range(length))
        return {"other.py": "", "util.py": f"import other\n\n{names}a0 = other\n{writes}"}

    assert _index(chain(50)).external_bindings == {"other.py": {"mark"}}
    assert _steps_to_index(chain(200)) < 2.2 * _steps_to_index(chain(100))


def test_the_search_costs_a_step_a_module_however_many_the_repository_holds():
    def repository(files: int) -> dict[str, str]:
        return {
            f"svc/p{n}/mod{n}.py": "from vendor.thing import a, b\nfrom . import c\nimport vendor.other as m\n\nm.part.x = 1\n"
            for n in range(files)
        }

    assert _steps_to_index(repository(200)) < 2.2 * _steps_to_index(repository(100))


def test_no_scan_keeps_its_syntax_tree_or_its_own_copy_of_what_the_repository_holds(monkeypatch):
    # 5,000 tiny files reached 2.7 GB: every module's scan kept its own set of
    # every path. Whatever a scan holds that is as large as the repository is
    # one object, shared by all of them; and no scan keeps its syntax tree.
    scans = []
    run_scan = application_evidence._ModuleScan.run
    monkeypatch.setattr(application_evidence._ModuleScan, "run", lambda scan: (scans.append(scan), run_scan(scan)))
    files = {f"svc/p{n}/mod{n}.py": "x = 1\n" for n in range(40)}

    _index(files)

    def size(value: object) -> int:
        parts = [value, *vars(value).values()] if type(value).__module__ == application_evidence.__name__ else [value]
        return max((len(part) for part in parts if isinstance(part, dict | list | set | frozenset)), default=0)

    assert len(scans) == len(files) and not any(scan.tree.body for scan in scans)
    large = {name for scan in scans for name, value in vars(scan).items() if size(value) >= len(files)}
    assert large, "a scan reads the repository's modules through something it holds"
    assert {name: len({id(getattr(scan, name)) for scan in scans}) for name in large} == dict.fromkeys(large, 1)
