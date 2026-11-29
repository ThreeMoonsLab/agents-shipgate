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
- a write to the agent's own capability lists withholds its rows and names
  the line; a write the search cannot tie to an agent, a copy with other
  capabilities, or the agent handed to code the repository does not hold is a
  caveat naming the line;
- what no search answers is one ``assumptions`` entry per answer.

Every other stop — a decorator or class hook the reader does not follow, a
generic opaque use, reflection or ``exec`` machinery — is not answered here
and stays as read.
"""

from __future__ import annotations

import ast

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

from agents_shipgate.cli.application_caveats import CALLER, reason_class
from agents_shipgate.cli.application_evidence import (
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


def test_an_agent_handed_to_a_name_the_module_never_binds_is_an_escape():
    index = _index({"app.py": "from agents import Agent\nagent = Agent(name='a')\nconsume(agent)\nprint(agent)\n"})
    assert [(item.kind, item.place, item.target) for item in index.writes_and_escapes()] == [
        ("escape", "app.py:3", "agent")
    ]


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
