"""#1147: an observed change is a row with its caveats; only what was not read is withheld.

A row the comparison read on both sides — the agent's list and the tool —
states its change (``added``, ``removed``, ``changed``) when every reason
against it is a whole-program doubt: the constructor's identity, its builder's
callers, the import search (the owner's D1, 2026-11-15). Those reasons are the
row's ``caveats``, each with its side and place, and the answer stays
``partial``. Any other reason — the list, the tool or the construction was not
read, or a caller's handle may change the list (D2, open) — withholds the row
as ``not_established``. The frozen benchmark Definitions read such a row as
written (D3 (a)): it states the change, so it "appears".

These tests hold:

- the classifier is the issue's reference: its markers, its order, and an
  unknown reason that never states a change; every marker is a message the
  engine writes;
- a changed tool whose only doubt is about the rest of the program is a
  ``changed`` row with one caveat per side, naming the place;
- a row with any not-read or caller reason stays withheld, the README shape's
  derived "incomplete binding path" included (D2 is open);
- the four wrong-candidate families of the development corpus stay withheld,
  each from its shape;
- #867's ScopeIQ#2 shape: two agents, five direct edges, no single root;
- the summary leads with what the change is, states each caveat once, then
  what was withheld.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from application_doubts import candidate
from test_application_diff import commit, run
from test_application_diff import repo as repo
from typer.testing import CliRunner

from agents_shipgate.cli.application_caveats import (
    CALLER,
    CALLER_MARKERS,
    ELSEWHERE,
    ELSEWHERE_MARKERS,
    LIST_CHANGE_MARKERS,
    REACH_UNKNOWN_MARKER,
    UNREAD,
    UNREAD_MARKERS,
    WRITE_ELSEWHERE_MARKER,
    changes_a_list,
    only_caveats,
    reason_class,
)
from agents_shipgate.cli.application_diff import (
    Observations,
    _caveat_place,
    _comparison_status,
    compare,
)
from agents_shipgate.cli.application_summary import build_summary, summary_lines
from agents_shipgate.cli.main import app
from agents_shipgate.core.domain import (
    DOUBT_CONSTRUCTION,
    DOUBT_DEFINITION_IDENTITY,
    DOUBT_IMPORT_SEARCH,
    DOUBT_SETTINGS,
)
from agents_shipgate.inputs.openai_sdk_static import _capability_changes

ROOT = Path(__file__).resolve().parents[1]

#: The OpenAI Agents SDK README shape (#1146), whose ``Agent`` class is handed
#: to a function the reader does not follow at the last line: a framework
#: namespace used opaquely, which no reader proves harmless.
APP = '''from agents import Agent, function_tool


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


def describe(kind):
    return kind.__name__


KIND = describe(Agent)
'''
ESCAPE_LINE = "app.py:33"
ALL_TOOLS = "[lookup_order, track_shipment, issue_refund]"


def _app(tools: str = ALL_TOOLS, refund: str = 'f"refunded {amount} on {order_id}"') -> str:
    return APP.replace("TOOLS", tools).replace("REFUND", refund)


def _text(repo, base: str, head: str) -> str:
    result = CliRunner().invoke(
        app, ["diff", "--application", "--workspace", str(repo), "--base", base, "--head", head]
    )
    assert result.exit_code == 0, result.output
    return result.output


def _rows(result: dict) -> list[tuple[str, str, str, str | None]]:
    return [(r["agent"], r["tool"], r["change"], r["candidate_change"]) for r in result["rows"]]


def _reasons(row: dict) -> list[str]:
    return [reason for items in row["uncertainty"].values() for reason in items]


# -- the classifier ----------------------------------------------------------


@pytest.mark.parametrize("marker", UNREAD_MARKERS)
def test_a_not_read_marker_withholds_even_beside_a_whole_program_doubt(marker):
    assert reason_class(f"x {marker} y; the constructor identity is not established: z") == UNREAD


@pytest.mark.parametrize("marker", ELSEWHERE_MARKERS)
def test_a_whole_program_marker_is_a_caveat(marker):
    assert reason_class(f"x {marker} y") == ELSEWHERE


@pytest.mark.parametrize("marker", CALLER_MARKERS)
def test_a_caller_marker_withholds_while_d2_is_open(marker):
    assert reason_class(f"x {marker} y") == CALLER


def test_a_dynamic_list_is_unread_unless_only_a_returned_handle_is_not_read():
    # MIS_TALENT#7's Finance_Agent, as the reader writes it.
    caller = (
        "OpenAI Agents SDK agent 'Finance_Agent' at app/Agent/financeAgent.py:67 uses a dynamic tools expression; "
        "its binding graph is incomplete. Not read: the caller's returned agent handle may change its capability "
        "list (app/Agent/financeAgent.py:75)."
    )
    two_handles = caller.replace(
        " (app/Agent/financeAgent.py:75).",
        " (a.py:1); the caller's returned agent handle may change its capability list (a.py:2).",
    )
    unread = "agent 'a' uses a dynamic tools expression; its graph is incomplete. Not read: `tools` comes from a caller"
    assert reason_class(caller) == CALLER
    assert reason_class(two_handles) == CALLER
    assert reason_class(unread) == UNREAD
    # A dynamic list that names nothing it did not read is not read.
    assert reason_class("agent 'a' uses a dynamic tools expression; the constructor identity is not established: x") == UNREAD


@pytest.mark.parametrize(
    "reason",
    [
        # xju2/hepagent#72/#74's shape, the factory callable's census in the tail.
        "OpenAI Agents SDK agent 'a' at app.py:5 has a tools list it reads only in part; its binding graph is "
        "incomplete. Not read: the factory callable is not established: 'make_tools' (tools.py:10) may be reached "
        "through dynamic import machinery at loader.py:1 (app.py:5).",
        # carlospolop/chack-agent#25's MCP servers.
        "OpenAI Agents SDK agent 'a' at app.py:5 has MCP servers it reads only in part. Not read: the constructor "
        "identity is not established: x (app.py:6).",
        # The Google ADK sub-agent list (FEDOT.MAS#38/#42, tuatha#1, adk_tutorial#7, Vesta#53/#58/#70).
        "Google ADK agent 'a' has sub-agents that were not statically named. Not read: the constructor caller "
        "census is not established: y (app.py:7).",
        # A returned agent handle beside another unread part.
        "OpenAI Agents SDK agent 'a' at app.py:3 uses a dynamic tools expression; its binding graph is incomplete. "
        "Not read: the caller's returned agent handle may change its capability list (app.py:9); `TOOLS` may be "
        "changed in place (app.py:4).",
    ],
    ids=["tools-list-in-part", "mcp-servers-in-part", "adk-sub-agents", "handle-and-more"],
)
def test_a_reason_naming_what_it_did_not_read_is_not_read_whatever_its_tail_says(reason):
    """#1147 review: a whole-program marker inside a ``Not read:`` tail never states a change.

    The issue's reference classifier reads these by their markers and classes
    the first three as whole-program doubts.
    """

    assert reason_class(reason) == UNREAD
    assert reason_class(reason, frozenset({DOUBT_IMPORT_SEARCH})) == UNREAD
    assert not only_caveats([reason])


def test_a_tool_object_or_factory_value_read_in_part_is_not_read_whatever_it_names():
    factory = (
        "A factory call that makes lookup gives it a value this read cannot name (the constructor identity is not "
        "established: x), which its closure holds; whether that value changed is not established."
    )
    tool_object = (
        "What search is bound to is read only in part: the constructor caller census is not established: y. "
        "Whether it changed is not established."
    )
    assert reason_class(factory) == UNREAD
    assert reason_class(tool_object) == UNREAD


def test_a_kind_cannot_promote_a_reason_another_recording_left_unclassified():
    """#1147 review: a reason recorded once without a kind stays unclassified wherever else it carries one."""

    reason = (
        "OpenAI Agents SDK agent 'a' at app.py:3 binds 'f' (tools.py:1), but x; the definition read for it is not "
        "established as the one bound."
    )
    side = Observations(scope=".")
    side.gap(reason, source="app.py", agent="a")
    side.gap(reason, source="app.py", agent="a", tool="f", doubts=(DOUBT_IMPORT_SEARCH,))
    assert reason_class(reason, side.reason_doubts(("app.py", "a", "f"))[reason]) == UNREAD
    # Recorded only with the kind, the kind decides, as #1146's tags say.
    tagged = Observations(scope=".")
    tagged.gap(reason, source="app.py", agent="a", tool="f", doubts=(DOUBT_IMPORT_SEARCH,))
    assert reason_class(reason, tagged.reason_doubts(("app.py", "a", "f"))[reason]) == ELSEWHERE


def test_an_unknown_reason_never_states_a_change():
    assert reason_class("Something the classifier has never seen.") == UNREAD
    assert not only_caveats([])
    assert not only_caveats(["the constructor identity is not established: x", "Something new."])
    assert only_caveats(["the constructor identity is not established: x"])


@pytest.mark.parametrize("kind", [DOUBT_DEFINITION_IDENTITY, DOUBT_SETTINGS])
def test_a_reason_recorded_as_doubting_what_is_bound_withholds_whatever_its_text(kind):
    """#1146's doubt kinds can only move a reason toward withholding."""

    reason = "the constructor identity is not established: x"
    assert reason_class(reason) == ELSEWHERE
    assert reason_class(reason, frozenset({kind})) == UNREAD
    assert reason_class(reason, frozenset({DOUBT_CONSTRUCTION, DOUBT_IMPORT_SEARCH})) == ELSEWHERE
    assert not only_caveats([reason], {reason: frozenset({kind})})
    assert only_caveats([reason], {reason: frozenset({DOUBT_IMPORT_SEARCH})})


def test_the_readers_kind_decides_before_the_text():
    """#1146's tags: an import-search doubt is a caveat whatever its text; a construction doubt is read by text."""

    unmarked = "OpenAI Agents SDK agent 'a' at app.py:3 binds 'f' (tools.py:1), but x; the definition read for it is not established as the one bound."
    assert reason_class(unmarked) == UNREAD
    assert reason_class(unmarked, frozenset({DOUBT_IMPORT_SEARCH})) == ELSEWHERE
    # A construction read in part is not read; a constructor not proved is a caveat.
    assert reason_class("This handoff binding was read from an incomplete construction.", frozenset({DOUBT_CONSTRUCTION})) == UNREAD
    assert reason_class("the constructor identity is not established: x", frozenset({DOUBT_CONSTRUCTION})) == ELSEWHERE
    assert reason_class("something new", frozenset({DOUBT_CONSTRUCTION})) == UNREAD
    # An unread import that could reassign the tool's name doubts which
    # definition is bound: not read, by its kind and by the reference's text.
    reassign = (
        "OpenAI Agents SDK agent 'a' at app.py:3 binds 'f' (tools.py:1), but app.py:2 imports 'helpers' from above "
        "the read scope, which is not read and could reassign it; the definition read for it is not established as "
        "the one bound."
    )
    assert reason_class(reassign) == UNREAD
    assert reason_class(reassign, frozenset({DOUBT_DEFINITION_IDENTITY})) == UNREAD
    # kkmiecik-coder/CRM#5: a census doubt joined to an unread list (#1001's)
    # is still a list that was not read.
    crm = (
        "The source initializer names 'policz_wycene', but its binding is not established: the constructor caller "
        "census is not established: 'zbuduj_agenta_wyceny' (bots_pro/agenci.py:65) may be reached through dynamic "
        "import machinery at _smoke.py:5; OpenAI Agents SDK agent 'Wycena' at bots_pro/agenci.py:84 uses a dynamic "
        "tools expression; its binding graph is incomplete. Not read: `NARZEDZIA_WYCENY` may be changed in place in "
        "bots_pro/agenci.py (bots_pro/agenci.py:91).; the constructor identity is not established: the constructor "
        "caller census is not established: 'zbuduj_agenta_wyceny' (bots_pro/agenci.py:65) may be reached through "
        "dynamic import machinery at _smoke.py:5"
    )
    assert reason_class(crm, frozenset({DOUBT_CONSTRUCTION})) == UNREAD
    assert not only_caveats([crm], {crm: frozenset({DOUBT_CONSTRUCTION})})


def test_every_marker_is_a_message_the_engine_writes():
    """A reworded engine message fails here rather than silently changing its class."""

    texts: list[str] = []
    for path in (ROOT / "src" / "agents_shipgate").rglob("*.py"):
        if path.name == "application_caveats.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            # One message, however it is split across source lines: an
            # f-string's literal parts with a stand-in for each value.
            if isinstance(node, ast.JoinedStr):
                texts.append("".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                texts.append(node.value)
    # Composed from two parts: "`{name}` is a parameter{where}" with " of `f`".
    composed = {"is a parameter of": "is a parameter{}"}
    for marker in (*UNREAD_MARKERS, *CALLER_MARKERS, *ELSEWHERE_MARKERS):
        if marker == WRITE_ELSEWHERE_MARKER:
            continue  # Written from application_diff through the constant itself.
        assert any(composed.get(marker, marker) in text for text in texts), marker


# -- rows ----------------------------------------------------------------------


def test_a_changed_tool_with_only_a_whole_program_doubt_states_its_change_with_caveats(repo):
    base = commit(repo, {"app.py": _app()})
    head = commit(repo, {"app.py": _app(refund='f"refunded {amount * 2} on {order_id}"')})
    result = run(repo, base, head)

    assert _rows(result) == [("support_agent", "issue_refund", "changed", None)]
    [row] = result["rows"]
    assert row["uncertainty"] == {}
    assert [(c["side"], c["at"]) for c in row["caveats"]] == [("base", ESCAPE_LINE), ("head", ESCAPE_LINE)]
    assert all("constructor identity is not established" in c["reason"] for c in row["caveats"])
    # A caveat keeps the answer incomplete; ``compared`` keeps its meaning.
    assert result["comparison_status"] == "partial"

    summary = result["summary"]
    assert summary["counts"]["changed"] == 1 and summary["counts"]["with_caveats"] == 1
    [cause] = summary["caveats"]
    assert (cause["at"], cause["rows"], cause["sides"]) == (ESCAPE_LINE, [0], ["base", "head"])
    [finding] = summary["findings"]
    assert (finding["status"], finding["caveats"]) == ("partial", [0])
    assert finding["tools"][0]["caveats"] == [0]

    # The reader also states the doubt for the agent; its rows already say it.
    agent_level = [
        gap["reason"] for gap in result["head"]["coverage_gaps"] if gap["tool"] is None and "constructor identity" in gap["reason"]
    ]
    # What is left for the agent is the graph's own derived statement.
    assert agent_level and finding["agent_limits"]["count"] == 1
    assert "constructor identity" not in finding["agent_limits"]["first"]

    text = _text(repo, base, head)
    assert "support_agent [partial]: ~issue_refund (" in text and "1 caveat below" in text
    assert "?~issue_refund" not in text
    assert "binding graph is also incomplete: 1 limit (base/head); first: A possibly reachable tool" in text
    assert text.count("Caveats: 1 row states its change as read") == 1
    assert "CHANGED  support_agent → issue_refund" in text
    assert "  base caveat: the constructor identity is not established" in text


def test_an_agent_new_at_the_head_states_its_tools_with_caveats(repo):
    base = commit(repo, {"other.py": "x = 1\n"})
    head = commit(repo, {"other.py": "x = 1\n", "app.py": _app()})
    result = run(repo, base, head)

    assert _rows(result) == [
        ("support_agent", "issue_refund", "added", None),
        ("support_agent", "lookup_order", "added", None),
        ("support_agent", "track_shipment", "added", None),
    ]
    for row in result["rows"]:
        assert [(c["side"], c["at"]) for c in row["caveats"]] == [("head", ESCAPE_LINE)]
    assert result["comparison_status"] == "partial"


def test_an_added_tool_stays_withheld_while_another_binding_is_incomplete(repo):
    """D2 is open: "another binding on this agent is incomplete" is not a caveat.

    The README shape's base side carries the binding graph's "A possibly
    reachable tool has an incomplete binding path", derived from the same
    constructor doubt; the reference classifier reads it as D2, so under D1
    alone the addition is withheld, not stated.
    """

    base = commit(repo, {"app.py": _app("[lookup_order, track_shipment]")})
    head = commit(repo, {"app.py": _app()})
    result = run(repo, base, head)

    assert _rows(result) == [("support_agent", "issue_refund", "not_established", "added")]
    [row] = result["rows"]
    assert row["caveats"] == []
    assert reason_class(_reasons(row)[0]) == CALLER
    assert any("incomplete binding path" in reason for reason in _reasons(row))


def test_a_not_read_reason_beside_a_whole_program_one_withholds(repo):
    dynamic = _app("TOOLS_LIST").replace("tools=TOOLS_LIST", "tools=list(TOOLS_BY_NAME.values())").replace(
        "\n\nsupport_agent = Agent(",
        "\n\nTOOLS_BY_NAME = {'lookup': lookup_order, 'track': track_shipment, 'refund': issue_refund}\n\nsupport_agent = Agent(",
    )
    base = commit(repo, {"app.py": dynamic})
    head = commit(repo, {"app.py": dynamic.replace("return f\"refunded {amount} on {order_id}\"", "return f\"refunded {amount * 2} on {order_id}\"")})
    result = run(repo, base, head)

    assert all(row["change"] == "not_established" for row in result["rows"]), _rows(result)
    assert all(row["caveats"] == [] for row in result["rows"])


# -- the four wrong-candidate families of the development corpus -------------

#: cianfhoghlaim/tuatha#1: the head builds the same tools through a factory.
FACTORY_BASE = '''from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner


def generate_appm_item(topic: str) -> str:
    """Generate an item."""
    return topic


def lookup_appm_lo(code: str) -> str:
    """Look up a learning outcome."""
    return code


root_agent = Agent(name="appm_agent", model="gemini-2.0-flash", tools=[generate_appm_item, lookup_appm_lo])
runner = InMemoryRunner(agent=root_agent)
'''
FACTORY_HEAD = '''from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner
from google.adk.tools import FunctionTool


def _tool(name: str):
    def run(topic: str) -> str:
        return topic

    run.__name__ = name
    return FunctionTool(run)


appm_formative_item_generate_tool = _tool("generate_appm_item")
appm_syllabus_lookup_tool = _tool("lookup_appm_lo")

root_agent = Agent(
    name="appm_agent",
    model="gemini-2.0-flash",
    tools=[appm_formative_item_generate_tool, appm_syllabus_lookup_tool],
)
runner = InMemoryRunner(agent=root_agent)
'''

#: VidulaWickramasinghe/O.R.I.O.N#126: ``name_override`` renames a bound
#: tool while the list holds a tool the reader cannot resolve.
RENAME_MAIN = '''from agents import Agent, Runner

from tools.legacy import legacy_report
from tools.security import apply_security_profile_tool, list_profiles

orion = Agent(name="orion", instructions="Help.", tools=[apply_security_profile_tool, list_profiles, legacy_report])


async def main() -> None:
    await Runner.run(orion, "hi")
'''
RENAME_TOOLS = '''from agents import function_tool


@function_tool
def list_profiles() -> str:
    """List profiles."""
    return "profiles"


DECORATOR
def apply_security_profile_tool(profile: str) -> str:
    """Apply a profile."""
    return profile
'''
RENAME_LEGACY = '''def legacy_report() -> str:
    """Not decorated: not a tool the reader can resolve."""
    return "report"
'''

#: buriro-ezekia/cinescout-ai#9 (merge base 47a1cabd, head 24d9459d): the list
#: became a builder's parameter. At the head, ``create_evidence_verifier``
#: (app/phase2/agent.py:74) still passes ``create_parallel_search_toolset()``
#: through ``_specialist_agent``, which forwards ``tools`` (L49, ``tools or
#: []``); the base built the same agent directly, and the pipeline went from
#: ``SequentialAgent(sub_agents=…)`` to ``Workflow(edges=…)``. The toolset
#: factory and its ``web_search``/``web_fetch`` filter are unchanged, so the
#: candidate removal is false and must stay withheld (#1147 owner comment,
#: 2026-11-17).
CINESCOUT_FILES = {
    "app/__init__.py": "",
    "app/phase2/__init__.py": "",
    "app/phase2/tools.py": '''"""Tool factories."""

from __future__ import annotations

from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset


def create_parallel_search_toolset() -> McpToolset:
    """Create a fresh Parallel MCP toolset for one specialist-agent graph."""

    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(url="https://search.example/mcp", timeout=30),
        tool_filter=["web_search", "web_fetch"],
    )
''',
    "app/phase2/contracts.py": '''from dataclasses import dataclass


@dataclass(frozen=True)
class StageContract:
    agent_name: str
    output_key: str


def stage_contract(role: str) -> StageContract:
    return StageContract(agent_name=role, output_key=role + "_output")
''',
}
PARAMETER_BASE = '''from __future__ import annotations

from google.adk.agents import Agent, SequentialAgent
from google.adk.apps import App

from app.phase2.contracts import stage_contract
from app.phase2.tools import create_parallel_search_toolset


def create_evidence_verifier() -> Agent:
    """Create the only specialist with direct access to Parallel Search MCP."""

    contract = stage_contract("evidence_verifier")
    return Agent(
        name=contract.agent_name,
        model="gemini-2.0-flash",
        description="Executes the research plan and assesses source-backed evidence.",
        tools=[create_parallel_search_toolset()],
        output_key=contract.output_key,
    )


def create_brief_interpreter() -> Agent:
    """Create the specialist that interprets the production brief."""

    contract = stage_contract("brief_interpreter")
    return Agent(
        name=contract.agent_name,
        model="gemini-2.0-flash",
        description="Identifies production claims and context that require verification.",
        output_key=contract.output_key,
    )


def create_phase2_pipeline() -> SequentialAgent:
    """Create a fresh deterministic Phase 2 pipeline."""

    return SequentialAgent(
        name="cinescout_phase2_pipeline",
        description="Deterministic specialist workflow.",
        sub_agents=[create_brief_interpreter(), create_evidence_verifier()],
    )


phase2_root_agent = create_phase2_pipeline()
phase2_app = App(root_agent=phase2_root_agent, name="phase2_app")
root_agent = phase2_root_agent
'''
PARAMETER_HEAD = '''from __future__ import annotations

from google.adk import START, Workflow
from google.adk.agents import Agent
from google.adk.apps import App

from app.phase2.contracts import stage_contract
from app.phase2.tools import create_parallel_search_toolset


def _specialist_agent(
    *,
    role: str,
    description: str,
    tools: list | None = None,
) -> Agent:
    """Create one isolated single-turn specialist workflow node."""

    contract = stage_contract(role)
    return Agent(
        name=contract.agent_name,
        model="gemini-2.0-flash",
        description=description,
        tools=tools or [],
        output_key=contract.output_key,
    )


def create_evidence_verifier() -> Agent:
    """Create the only specialist with direct access to Parallel Search MCP."""

    return _specialist_agent(
        role="evidence_verifier",
        description="Executes the research plan and assesses source-backed evidence.",
        tools=[create_parallel_search_toolset()],
    )


def create_brief_interpreter() -> Agent:
    """Create the specialist that interprets the production brief."""

    return _specialist_agent(
        role="brief_interpreter",
        description="Identifies production claims and context that require verification.",
    )


def create_phase2_specialists() -> tuple[Agent, ...]:
    """Create fresh specialist nodes in the canonical Phase 2 order."""

    return (create_brief_interpreter(), create_evidence_verifier())


def create_phase2_pipeline() -> Workflow:
    """Create a fresh deterministic graph workflow."""

    specialists = create_phase2_specialists()
    return Workflow(
        name="cinescout_phase2_pipeline",
        description="Deterministic specialist workflow.",
        edges=[(START, *specialists)],
    )


phase2_root_agent = create_phase2_pipeline()
phase2_app = App(root_agent=phase2_root_agent, name="phase2_app")
root_agent = phase2_root_agent
'''

#: JinyanSu1/Agentic-AI-Scientist#2: the agent is now built from a subclass.
IDENTITY_BASE = '''from agents import Agent, Runner, function_tool


@function_tool
def inspect_plot(path: str) -> str:
    """Inspect a plot."""
    return path


@function_tool
def run_experiment(name: str) -> str:
    """Run an experiment."""
    return name


def build():
    agent = Agent(name="research", instructions="Research.", tools=[run_experiment])
    return Runner.run_sync(agent, "go")
'''
IDENTITY_HEAD = IDENTITY_BASE.replace(
    "def build():\n    agent = Agent(name=\"research\", instructions=\"Research.\", tools=[run_experiment])",
    "class ResearchAgent(Agent):\n    pass\n\n\n"
    "def build():\n    agent = ResearchAgent(name=\"research\", instructions=\"Research.\", tools=[run_experiment, inspect_plot])",
)


@pytest.mark.parametrize(
    ("base_files", "head_files", "expected"),
    [
        pytest.param(
            {"subjects/appm.py": FACTORY_BASE},
            {"subjects/appm.py": FACTORY_HEAD},
            {("appm_agent", "generate_appm_item", "removed"), ("appm_agent", "lookup_appm_lo", "removed")},
            id="factory-produced-tools",
        ),
        pytest.param(
            {
                "app/main.py": RENAME_MAIN,
                "app/tools/__init__.py": "",
                "app/tools/legacy.py": RENAME_LEGACY,
                "app/tools/security.py": RENAME_TOOLS.replace("DECORATOR", "@function_tool"),
            },
            {
                "app/main.py": RENAME_MAIN,
                "app/tools/__init__.py": "",
                "app/tools/legacy.py": RENAME_LEGACY,
                "app/tools/security.py": RENAME_TOOLS.replace(
                    "DECORATOR", '@function_tool(name_override="apply_security_profile")'
                ),
            },
            {("orion", "apply_security_profile", "added"), ("orion", "apply_security_profile_tool", "removed")},
            id="name-override-rename",
        ),
        pytest.param(
            {**CINESCOUT_FILES, "app/phase2/agent.py": PARAMETER_BASE},
            {**CINESCOUT_FILES, "app/phase2/agent.py": PARAMETER_HEAD},
            {("adk_agent", "create_parallel_search_toolset()", "removed")},
            id="list-became-a-builder-parameter",
        ),
        pytest.param(
            {"ai_scientist/research.py": IDENTITY_BASE},
            {"ai_scientist/research.py": IDENTITY_HEAD},
            {("agent", "run_experiment", "removed")},
            id="changed-agent-identity",
        ),
    ],
)
def test_the_corpus_wrong_candidate_families_stay_withheld(repo, base_files, head_files, expected):
    """Each family's candidates would be false as stated; each carries a not-read reason."""

    base = commit(repo, base_files)
    head = commit(repo, {**{path: None for path in base_files if path not in head_files}, **head_files})
    result = run(repo, base, head)

    candidates = {(r["agent"], r["tool"], r["candidate_change"]) for r in result["rows"]}
    assert candidates == expected
    for row in result["rows"]:
        assert row["change"] == "not_established" and row["caveats"] == [], row
        assert any(reason_class(reason) == UNREAD for reason in _reasons(row)), _reasons(row)
    assert result["comparison_status"] == "partial"


# -- #867's ScopeIQ#2 case ---------------------------------------------------

#: The shape of rafliogun49/scopeiq#2 (base edf6d5c0a8fbb692f1e117df77eb7ba1d63ba699,
#: head fb0d02045b357e96ebf4cdc451e1000784bf26f7, scope ``backend``): two agent
#: modules, three same-module ``@function_tool`` wrappers on ``social_agent``
#: and ``rag_query`` and ``python_exec`` on ``synthesizer_agent``, five direct
#: edges and no single root agent. Reconstructed from #867's record of the
#: pinned refs; the tool bodies are placeholders.
SOCIAL = '''from agents import Agent, function_tool


@function_tool
def search_posts(query: str) -> str:
    """Search social posts."""
    return query


@function_tool
def summarize_thread(thread_id: str) -> str:
    """Summarize a thread."""
    return thread_id


@function_tool
def score_sentiment(text: str) -> float:
    """Score sentiment."""
    return 0.0


social_agent = Agent(
    name="social",
    instructions="Read social signals.",
    tools=[search_posts, summarize_thread, score_sentiment],
)
'''
SYNTHESIZER = '''from agents import Agent, function_tool


@function_tool
def rag_query(question: str) -> str:
    """Query the knowledge base."""
    return question


@function_tool
def python_exec(code: str, dataset_json: str) -> str:
    """Run analysis code over a dataset."""
    return f"ran {len(code)} characters over {len(dataset_json)} bytes"


synthesizer_agent = Agent(
    name="synthesizer",
    instructions="Synthesize findings.",
    tools=TOOLS,
)
'''
ROUTES = '''from agents import Runner

from app.agents.social import social_agent
from app.agents.synthesizer import synthesizer_agent


async def analyze(question: str) -> str:
    signals = await Runner.run(social_agent, question)
    report = await Runner.run(synthesizer_agent, signals.final_output)
    return report.final_output
'''
SCOPEIQ = {
    "backend/app/__init__.py": "",
    "backend/app/agents/__init__.py": "",
    "backend/app/agents/social.py": SOCIAL,
    "backend/app/routes.py": ROUTES,
}


def _scopeiq(repo) -> tuple[str, str]:
    base = commit(repo, {**SCOPEIQ, "backend/app/agents/synthesizer.py": SYNTHESIZER.replace("TOOLS", "[rag_query]")})
    head = commit(
        repo, {**SCOPEIQ, "backend/app/agents/synthesizer.py": SYNTHESIZER.replace("TOOLS", "[rag_query, python_exec]")}
    )
    return base, head


def test_scopeiq_two_agents_five_direct_edges_and_no_single_root(repo):
    base, head = _scopeiq(repo)
    result = run(repo, base, head)

    assert sorted(agent["name"] for agent in result["head"]["agents"]) == ["social_agent", "synthesizer_agent"]
    assert result["head"]["binding_count"] == 5
    assert result["base"]["binding_count"] == 4
    # The change is the one candidate, on the agent that owns it, with where
    # it is bound and defined; the agent nothing changed has no row.
    [row] = result["rows"]
    assert (row["agent"], row["tool"], candidate(row)) == ("synthesizer_agent", "python_exec", "added")
    assert row["before"] is None
    assert row["after"]["binding_location"] == "backend/app/agents/synthesizer.py:16"
    assert row["after"]["definition"]["source"] == "backend/app/agents/synthesizer.py"
    assert row["after"]["signature"] == "python_exec(code, dataset_json) -> str"
    # No root is asserted, and no verdict.
    assert not any(key in result for key in ("root_agent", "release_decision", "merge_verdict"))


# -- the summary order -------------------------------------------------------


def _binding(tool: str, digest: str) -> dict:
    return {
        "agent": "a",
        "agent_source": "app.py",
        "tool": tool,
        "binding_location": "app.py:9",
        "edge_type": "direct_tool",
        "definition": {"source": "app.py", "line": 3, "implementation_sha256": digest},
        "signature": f"{tool}() -> str",
    }


def test_the_text_leads_with_changes_then_each_caveat_once_then_what_was_withheld():
    caveat = "the constructor identity is not established: a framework constructor or namespace is retained or used opaquely in app.py:40"
    withheld = "OpenAI Agents SDK agent 'b' at other.py:4 binds unresolved tool 'x': it resolves to nothing."
    rows = [
        {
            "agent": "a", "agent_source": "app.py", "tool": tool, "change": "changed", "candidate_change": None,
            "uncertainty": {}, "caveats": [{"side": side, "reason": caveat, "at": "app.py:40"} for side in ("base", "head")],
            "before": _binding(tool, "1" * 64), "after": _binding(tool, "2" * 64),
        }
        for tool in ("read", "write")
    ] + [
        {
            "agent": "b", "agent_source": "other.py", "tool": "send", "change": "not_established",
            "candidate_change": "added", "uncertainty": {"base": [withheld]}, "caveats": [],
            "before": None, "after": {**_binding("send", "3" * 64), "agent": "b", "agent_source": "other.py"},
        }
    ]
    # The withheld agent's row comes first in row order; its finding follows.
    rows = rows[2:] + rows[:2]
    payload = {"rows": rows, "base": {"limits": [], "coverage_gaps": []}, "head": {"limits": [], "coverage_gaps": []}}
    summary = build_summary(payload)

    assert [finding["agent"] for finding in summary["findings"]] == ["a", "b"]
    assert summary["counts"]["with_caveats"] == 2
    [cause] = summary["caveats"]
    assert cause["rows"] == [1, 2] and cause["reasons"] == 1
    lines = summary_lines(summary)
    order = [
        next(i for i, line in enumerate(lines) if line.startswith(prefix))
        for prefix in ("Findings:", "a [partial]: ~read, ~write", "Caveats: 2 rows state their change", "b [partial]: ?+send", "Not established:")
    ]
    assert order == sorted(order), lines
    assert sum(caveat in line for line in lines) == 1


def test_an_agent_level_spelling_of_a_caveat_is_the_same_cause():
    """A reader states one doubt for the agent and for its bindings; the summary names it once."""

    issue = "a framework constructor or namespace is retained or used opaquely in app.py:40"
    spellings = [
        f"OpenAI Agents SDK agent 'a' at app.py:22: its constructor identity is not established: {issue}.",
        f"the constructor identity is not established: {issue}",
    ]
    rows = [
        {
            "agent": "a", "agent_source": "app.py", "tool": tool, "change": "added", "candidate_change": None,
            "uncertainty": {}, "caveats": [{"side": "head", "reason": reason, "at": "app.py:40"}],
            "before": None, "after": _binding(tool, "1" * 64),
        }
        for tool, reason in zip(("read", "write"), spellings, strict=True)
    ]
    payload = {"rows": rows, "base": {"limits": [], "coverage_gaps": []}, "head": {"limits": [], "coverage_gaps": []}}
    summary = build_summary(payload)

    [cause] = summary["caveats"]
    assert (cause["rows"], cause["reasons"]) == ([0, 1], 2)
    assert "(1 cause)" in "\n".join(summary_lines(summary))


# -- #1147 review: fail-open shapes -------------------------------------------

_P3_TOOLS = '''from agents import function_tool


@function_tool
def refund(x: str) -> str:
    """R."""
    return x


def make_tools():
    return [refund]
'''
_P3_LOADER = 'import importlib\n\nimport tools\n\nM = importlib.import_module("x")\n'


def _p3_app(tools: str) -> str:
    return (
        "from agents import Agent, WebSearchTool\n\nfrom tools import make_tools, refund\n\n"
        f'agent = Agent(name="a", instructions="i", tools={tools})\n'
    )


@pytest.mark.parametrize(
    ("base_tools", "head_tools", "change"),
    [
        ("[WebSearchTool(), refund]", "[WebSearchTool(), *make_tools()]", "removed"),
        ("[WebSearchTool(), *make_tools()]", "[WebSearchTool(), refund]", "added"),
    ],
)
def test_a_tools_list_read_in_part_withholds_its_row_whatever_its_tail_names(repo, base_tools, head_tools, change):
    # #1147 review (p3): `refund` is still bound through `make_tools()`, but
    # the list read in part named the factory's census in its `Not read:`
    # tail, and a whole-program marker there stated a false row.
    base = commit(repo, {"tools.py": _P3_TOOLS, "loader.py": _P3_LOADER, "app.py": _p3_app(base_tools)})
    head = commit(repo, {"app.py": _p3_app(head_tools)})

    result = run(repo, base, head, "--scope", ".")

    [row] = [row for row in result["rows"] if row["tool"] == "refund"]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", change, [])
    assert any("reads only in part" in reason for reason in _reasons(row))


_P6_APP = '''from agents import Agent, function_tool


@function_tool
def lookup(x: str) -> str:
    """L."""
    return BODY


def build():
    return Agent(name="a", instructions="i", tools=[lookup])


agent = build()
'''
_P6_LOADERS = {
    "importlib-attribute-write": (
        'import importlib\n\nimportlib.import_module("app").lookup = None\n',
        'import importlib\n\nM = importlib.import_module("app")\n',
    ),
    "sys-modules-setattr": (
        'import sys\n\nimport app\n\nsetattr(sys.modules["app"], "lookup", None)\n',
        'import sys\n\nimport app\n\nM = getattr(sys.modules["app"], "lookup")\n',
    ),
}


@pytest.mark.parametrize("written", ["base", "head"])
@pytest.mark.parametrize("form", sorted(_P6_LOADERS))
def test_a_namespace_write_on_one_side_withholds_a_changed_tool(repo, form, written):
    # #1147 review (p6): the census reads the same on both sides; only the
    # side with the write records it as doubting which definition is bound
    # (#1217). Classed with one dict for both sides, the head's kinds replaced
    # the base's, and a write at the base stated `~lookup` with caveats.
    write, read = _P6_LOADERS[form]
    base = commit(repo, {"app.py": _P6_APP.replace("BODY", "x"), "loader.py": write if written == "base" else read})
    head = commit(
        repo, {"app.py": _P6_APP.replace("BODY", 'x + "!"'), "loader.py": read if written == "base" else write}
    )

    result = run(repo, base, head, "--scope", ".")

    [row] = result["rows"]
    assert (row["tool"], row["change"], row["candidate_change"], row["caveats"]) == (
        "lookup", "not_established", "changed", [],
    )


def test_a_definition_doubt_recorded_on_one_side_only_withholds_that_side():
    # #1249 re-review: with the same reason text on both sides, classing the
    # base's reasons with the head's kinds went unnoticed. Here each side has
    # its own text: the base's is a definition doubt (a caller's write), the
    # head's a constructor doubt. Swapping the sides states the row.
    written = (
        "the constructor identity is not established: the constructor caller census is not established: 'build' "
        "(app.py:3)'s module attribute 'lookup' is written at loader.py:3"
    )
    read = (
        "the constructor identity is not established: the constructor caller census is not established: 'build' "
        "(app.py:3) may be reached through dynamic import machinery at loader.py:1"
    )
    for written_side in ("base", "head"):
        base, head = _sides()
        base.bindings[("app.py", "a", "t")] = _binding("t", "a" * 64)
        head.bindings[("app.py", "a", "t")] = _binding("t", "b" * 64)
        sides = {"base": base, "head": head}
        other = "head" if written_side == "base" else "base"
        sides[written_side].gap(
            written, source="app.py", agent="a", tool="t", doubts=(DOUBT_CONSTRUCTION, DOUBT_DEFINITION_IDENTITY)
        )
        sides[other].gap(read, source="app.py", agent="a", tool="t", doubts=(DOUBT_CONSTRUCTION,))

        [row], _ = compare(base, head)

        assert (row["change"], row["caveats"]) == ("not_established", []), written_side
        assert row["uncertainty"][written_side] == [written]


def _sides() -> tuple[Observations, Observations]:
    base, head = Observations(scope="."), Observations(scope=".")
    for side in (base, head):
        side.agents[("app.py", "a")] = {"name": "a", "source": "app.py", "location": "app.py:9"}
    return base, head


@pytest.mark.parametrize(
    ("base_kinds", "head_kinds", "stated"),
    [
        ((DOUBT_CONSTRUCTION, DOUBT_DEFINITION_IDENTITY), (DOUBT_CONSTRUCTION,), False),
        ((DOUBT_CONSTRUCTION,), (DOUBT_CONSTRUCTION, DOUBT_DEFINITION_IDENTITY), False),
        ((DOUBT_CONSTRUCTION,), (DOUBT_CONSTRUCTION,), True),
    ],
    ids=["definition-doubt-at-base", "definition-doubt-at-head", "constructor-doubt-only"],
)
def test_each_side_classes_its_reasons_by_its_own_kinds(base_kinds, head_kinds, stated):
    reason = (
        "the constructor identity is not established: the constructor caller census is not established: 'build' "
        "(app.py:3) may be reached through dynamic import machinery at loader.py:1"
    )
    base, head = _sides()
    base.bindings[("app.py", "a", "t")] = _binding("t", "a" * 64)
    head.bindings[("app.py", "a", "t")] = _binding("t", "b" * 64)
    base.gap(reason, source="app.py", agent="a", tool="t", doubts=base_kinds)
    head.gap(reason, source="app.py", agent="a", tool="t", doubts=head_kinds)

    [row], _ = compare(base, head)

    assert (row["change"] == "changed") is stated
    assert bool(row["caveats"]) is stated


def test_two_sides_that_read_the_same_never_state_a_change():
    # Mutation C of the #1147 review: without the difference check, equal
    # sides whose only reason is a whole-program doubt no reader classified
    # (so the binding is not in `read_same`) were stated `changed`.
    reason = "the constructor identity is not established: a framework constructor or namespace is retained or used opaquely in app.py:40"
    base, head = _sides()
    for side in (base, head):
        side.bindings[("app.py", "a", "t")] = _binding("t", "a" * 64)
        side.gap(reason, source="app.py", agent="a", tool="t")

    rows, read_same = compare(base, head)

    assert not read_same
    assert [(row["tool"], row["change"], row["caveats"]) for row in rows] == [("t", "not_established", [])]


def test_a_comparison_with_a_caveat_is_never_compared():
    # Mutation D of the #1147 review: every caveat comes from a gap that made
    # its side partial, so the clause holds the rule rather than deciding it.
    base, head = _sides()
    stated = [{"caveats": [{"side": "base", "reason": "x", "at": "app.py:1"}]}]
    assert (base.status, head.status) == ("complete", "complete")
    assert _comparison_status(base, head, [], stated) == "partial"
    assert _comparison_status(base, head, [], [{"caveats": []}]) == "compared"


def test_a_caveat_place_is_published_without_parent_steps():
    assert _caveat_place("svc", "../main.py:3") == "main.py:3"
    assert _caveat_place("svc", "app.py:3") == "svc/app.py:3"
    assert _caveat_place(".", "app.py:3") == "app.py:3"
    assert _caveat_place("svc", None) is None


def test_the_summary_keeps_another_agents_identically_worded_limit(repo):
    # #1147 review (p4): `support_agent`'s doubt, tied to its row, hid the
    # identically worded doubt of `other_agent`, which has no row.
    shape = APP.replace(
        "support_agent = Agent(",
        'other_agent = Agent(name="other", instructions="i", tools=[])\nsupport_agent = Agent(',
    )
    assert shape != APP
    base = commit(repo, {"app.py": _with_tools(shape)})
    head = commit(repo, {"app.py": _with_tools(shape).replace("refunded {amount}", "refunded {amount}!")})

    result = run(repo, base, head)

    assert [item["agent"] for item in result["summary"]["not_read"]] == ["other_agent"]
    assert "1 limit on other_agent" in _text(repo, base, head)


def _with_tools(text: str) -> str:
    return text.replace("TOOLS", ALL_TOOLS).replace("REFUND", 'f"refunded {amount} on {order_id}"')


# -- #1249 review: a list changed after construction ---------------------------

#: `a` is listed at construction and taken out of the list after it, so the
#: agent never holds it. The readers record the change for the agent (or, in a
#: module no SDK reader reads, for the file), never for the binding; the
#: binding carries only a constructor doubt, which #1147 made a caveat.
_CHANGED_SDK = '''from agents import Agent, function_tool


@function_tool
def a(x: str) -> str:
    return "BODY"


@function_tool
def b(x: str) -> str:
    return "b"


src = Agent(name="src", tools=LISTED)
CHANGE
'''
_CHANGED_ADK = '''from google.adk.agents import Agent


def a(x: str) -> str:
    return "BODY"


def b(x: str) -> str:
    return "b"


src = Agent(name="src", model="gemini-2.0-flash", instruction="i", tools=LISTED)
CHANGE
'''


def _changed_app(template: str, listed: str, change: str = "", body: str = "a") -> str:
    return template.replace("LISTED", listed).replace("CHANGE", change).replace("BODY", body)


@pytest.mark.parametrize("direction", ["removed", "added", "changed"])
@pytest.mark.parametrize(
    ("template", "change"),
    [
        (_CHANGED_SDK, "src.tools.remove(a)"),
        (_CHANGED_SDK, "del src.tools[0]"),
        (_CHANGED_SDK, "handle = src.tools\nhandle.remove(a)"),
        (_CHANGED_ADK, "src.tools.remove(a)"),
    ],
    ids=["sdk-remove", "sdk-del", "sdk-handle", "adk-remove"],
)
def test_a_list_changed_after_construction_withholds_its_rows(repo, template, change, direction):
    # On `main` each of these rows was withheld by its constructor doubt; as a
    # caveat, it stated a tool the agent never holds as removed, added or
    # changed, because the change itself is recorded for the agent.
    taken_out, never_listed = _changed_app(template, "[a, b]", change), _changed_app(template, "[b]")
    base_app, head_app = {
        "removed": (taken_out, never_listed),
        "added": (never_listed, taken_out),
        "changed": (taken_out, _changed_app(template, "[a, b]", change, body="a2")),
    }[direction]
    base = commit(repo, {"app.py": base_app})
    head = commit(repo, {"app.py": head_app})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "a"]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", direction, [])
    # The row names the change that withholds it, so no withheld row is left
    # with only whole-program reasons.
    assert not only_caveats(_reasons(row))
    assert result["comparison_status"] == "partial"


@pytest.mark.parametrize("template", [_CHANGED_SDK, _CHANGED_ADK], ids=["sdk", "adk"])
def test_a_list_changed_in_a_module_that_retains_the_agent_withholds_its_rows(repo, template):
    # The change is in another module, which the census records for that
    # file: which agents it reaches is not established. The row's own reason
    # is only that the module retains the constructed agent.
    main = "from app import src\n\nsrc.tools.clear()\n"
    base = commit(repo, {"app.py": _changed_app(template, "[a, b]"), "main.py": main})
    head = commit(repo, {"app.py": _changed_app(template, "[a, b]", body="a2"), "main.py": main})

    result = run(repo, base, head, "--scope", ".")

    [row] = [row for row in result["rows"] if row["tool"] == "a"]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", "changed", [])
    assert any("are changed at main.py:3" in reason for reason in _reasons(row))


def test_an_agent_copy_whose_source_list_is_not_established_is_not_read(repo):
    # `c` copies `src`, whose list is replaced before the copy: `c` holds
    # `[b]`. The copy's only reason is the reader's "the clone's source, method,
    # inherited field or retained handle is not established", spelled as a
    # constructor doubt; it stated `~a` on `c`.
    shape = _CHANGED_SDK + 'c = src.clone(name="c")\n'
    base = commit(repo, {"app.py": _changed_app(shape, "[a]", "src.tools = [b]")})
    head = commit(repo, {"app.py": _changed_app(shape, "[a]", "src.tools = [b]", body="a2")})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if (row["agent"], row["tool"]) == ("c", "a")]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", "changed", [])
    assert all(reason_class(reason) == UNREAD for reason in _reasons(row))


def test_a_list_change_counts_only_on_a_side_that_constructs_the_agent():
    # The census names no agent. On a side that does not construct this one,
    # its change cannot be to this agent's list.
    reason = (
        "the constructor identity is not established: an import at other.py:1 retains the constructed value from "
        "app.py:9 through 'a'"
    )
    census = (
        "An object's tools, handoffs, MCP servers or sub-agents are changed at other.py:3, in a module the comparison "
        "does not read for that; agents it reaches are not established."
    )
    base, head = Observations(scope="."), Observations(scope=".")
    head.agents[("app.py", "a")] = {"name": "a", "source": "app.py", "location": "app.py:9"}
    head.bindings[("app.py", "a", "t")] = _binding("t", "a" * 64)
    head.gap(reason, source="app.py", agent="a", tool="t")
    base.gap(census, source="other.py")

    [row], _ = compare(base, head)
    assert (row["change"], [c["side"] for c in row["caveats"]]) == ("added", ["head"])

    head.gap(census, source="other.py")
    [row], _ = compare(base, head)
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", "added", [])
    assert row["uncertainty"] == {"head": [reason, census]}


@pytest.mark.parametrize(
    ("reason", "withheld"),
    [
        # The module that changes some object's lists retains this agent.
        ("the constructor identity is not established: an import at other.py:1 retains the constructed value "
         "from app.py:9 through 'a'", True),
        # Nothing ties the other module's change to this agent: a row with no
        # reason of its own is stated, as it was (an ADK `a.tools.append(...)`
        # in one file left another file's agent's additions unstated).
        (None, False),
    ],
    ids=["retained-there", "unrelated"],
)
def test_the_census_bears_on_an_agent_in_another_file_only_where_the_row_names_it(reason, withheld):
    census = (
        "An object's tools, handoffs, MCP servers or sub-agents are changed at other.py:3, in a module the comparison "
        "does not read for that; agents it reaches are not established."
    )
    base, head = Observations(scope="."), Observations(scope=".")
    for side, digest in ((base, "a" * 64), (head, "b" * 64)):
        side.agents[("app.py", "a")] = {"name": "a", "source": "app.py", "location": "app.py:9"}
        side.bindings[("app.py", "a", "t")] = _binding("t", digest)
        side.gap(census, source="other.py")
        if reason:
            side.gap(reason, source="app.py", agent="a", tool="t")

    [row], _ = compare(base, head)

    assert (row["change"] == "not_established") is withheld
    assert any(census in reasons for reasons in row["uncertainty"].values()) is withheld


def test_a_change_on_a_value_the_reader_cannot_identify_bears_on_the_agents_of_its_file():
    # Unlike the census's, the SDK reader's own record of such a change names
    # the file whose agents it leaves not established (xju2/hepagent#72's
    # `wrap_tools(base_agent.tools, self)` in another module of the scope).
    reason = "the constructor identity is not established: a framework constructor or namespace is retained or used opaquely in app.py:40"
    unattributed = (
        "OpenAI Agents SDK tools, handoffs or MCP servers are changed at {path}:7 on a value this reader cannot "
        "identify; the agents constructed in {path} are not established."
    )
    for path, stated in (("repl.py", True), ("app.py", False)):
        base, head = Observations(scope="."), Observations(scope=".")
        head.agents[("app.py", "a")] = {"name": "a", "source": "app.py", "location": "app.py:9"}
        head.bindings[("app.py", "a", "t")] = _binding("t", "a" * 64)
        head.gap(reason, source="app.py", agent="a", tool="t")
        head.gap(unattributed.format(path=path), source=path)

        [row], _ = compare(base, head)

        assert (row["change"] == "added", bool(row["caveats"])) == (stated, stated), path


def test_every_list_change_marker_is_a_message_the_engine_writes():
    texts = [
        "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
        if isinstance(node, ast.JoinedStr)
        else node.value
        for path in (ROOT / "src" / "agents_shipgate").rglob("*.py")
        if path.name != "application_caveats.py"
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str))
    ]
    for marker in (*LIST_CHANGE_MARKERS, REACH_UNKNOWN_MARKER):
        assert any(marker in text for text in texts), marker
    for marker in LIST_CHANGE_MARKERS:
        assert changes_a_list(f"x {marker} y")
    assert not changes_a_list("the constructor identity is not established: x")


#: Ways `a` is taken out of `src`'s list that are not a list method on
#: `src.tools` or an assignment to it: the list (or `src`'s namespace) goes
#: somewhere the readers do not recognise as only reading it, or the attribute
#: is set or reached by name. Each left only a constructor doubt on the
#: binding, so #1147 stated a row though `a` is not held (#1249 review).
_ESCAPES = {
    "dunder-delitem": "src.tools.__delitem__(0)",
    "dunder-setitem": "src.tools.__setitem__(slice(None), [b])",
    "operator-delitem": "operator.delitem(src.tools, 0)",
    # The stacked part 2 (#1250) stated this one with no caveat at all.
    "unbound-list-remove": "list.remove(src.tools, a)",
    "unbound-list-pop": "list.pop(src.tools, 0)",
    "instance-dict-entry": "src.__dict__['tools'].remove(a)",
    "instance-dict-store": "src.__dict__['tools'] = [b]",
    "instance-dict-update": "src.__dict__.update(tools=[b])",
    "object-setattr": "object.__setattr__(src, 'tools', [b])",
    "bound-setattr": "src.__setattr__('tools', [b])",
    "attrgetter": "operator.attrgetter('tools')(src).remove(a)",
    # Ordinary code: the list handed to a function of the application.
    "helper": "def drop(items):\n    items.remove(a)\n\n\ndrop(src.tools)",
}


def _escaped_app(template: str, listed: str, change: str = "", body: str = "a") -> str:
    return "import operator\n" + _changed_app(template, listed, change, body)


@pytest.mark.parametrize("template", [_CHANGED_SDK, _CHANGED_ADK], ids=["sdk", "adk"])
@pytest.mark.parametrize("spelling", sorted(_ESCAPES))
def test_a_list_that_escapes_what_the_reader_models_withholds_its_rows(repo, template, spelling):
    # `src` never holds `a`: a `removed` row would state a change that did not happen.
    base = commit(repo, {"app.py": _escaped_app(template, "[a, b]", _ESCAPES[spelling])})
    head = commit(repo, {"app.py": _escaped_app(template, "[b]")})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "a"]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", "removed", [])
    assert any(changes_a_list(reason) for reason in _reasons(row))


@pytest.mark.parametrize("template", [_CHANGED_SDK, _CHANGED_ADK], ids=["sdk", "adk"])
@pytest.mark.parametrize("direction", ["removed", "changed"])
def test_a_list_replaced_after_construction_withholds_a_row_with_no_reason_of_its_own(repo, template, direction):
    # `main` itself stated these: the binding carries no reason, and the
    # reader's "changed after construction" record was for the agent alone.
    replaced = _changed_app(template, "[a, b]", "src.tools = [b]")
    base = commit(repo, {"app.py": replaced})
    changed = _changed_app(template, "[a, b]", "src.tools = [b]", body="a2")
    head = commit(repo, {"app.py": _changed_app(template, "[b]") if direction == "removed" else changed})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "a"]
    assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", direction, [])
    assert all(changes_a_list(reason) for reason in _reasons(row))


@pytest.mark.parametrize("template", [_CHANGED_SDK, _CHANGED_ADK], ids=["sdk", "adk"])
def test_a_real_removal_is_still_stated(repo, template):
    base = commit(repo, {"app.py": _escaped_app(template, "[a, b]")})
    head = commit(repo, {"app.py": _escaped_app(template, "[b]")})

    result = run(repo, base, head)

    [row] = [row for row in result["rows"] if row["tool"] == "a"]
    assert (row["change"], row["uncertainty"], row["caveats"]) == ("removed", {}, [])
    assert result["comparison_status"] == "compared"


def test_reading_the_list_leaves_a_stated_row_stated(repo):
    # Reads the readers model leave the row as #1147 states it.
    reads = (
        "\nCOUNT = len(support_agent.tools)\nNAMES = [tool.name for tool in support_agent.tools]\n"
        "print(support_agent.tools)\nprint(', '.join(str(tool) for tool in support_agent.tools))\n"
    )
    base = commit(repo, {"app.py": _app() + reads})
    head = commit(repo, {"app.py": _app(refund='f"refunded {amount * 2} on {order_id}"') + reads})

    result = run(repo, base, head)

    assert _rows(result) == [("support_agent", "issue_refund", "changed", None)]
    assert result["rows"][0]["caveats"]


def test_escapes_are_reported_only_for_the_comparison():
    # `scan` reads the same SDK files: the detector reports an escape only when
    # asked, so no scan warning moves.
    escapes = [change for change in _ESCAPES.values() if "\n" not in change]
    tree = ast.parse(
        "import operator\nfrom agents import Agent\nsrc = Agent(name='s', tools=[])\n"
        + "\n".join(escapes)
        + "\nlen(src.tools)\nprint(', '.join(src.tools))\nfor t in src.tools:\n    print(t)\n"
        + "x = src.__dict__['name']\nhasattr(src, 'tools')\n"
    )
    assert _capability_changes(tree) == []
    found = _capability_changes(tree, escapes=True)
    assert sorted({site.lineno for _, site in found}) == list(range(4, 4 + len(escapes)))
    assert all(isinstance(receiver, ast.Name) and receiver.id == "src" for receiver, _ in found)
