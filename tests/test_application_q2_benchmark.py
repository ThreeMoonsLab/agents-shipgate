"""The application review benchmark stays reproducible and honest (#908).

`benchmark/application-q2/` holds the development corpus, the frozen holdout
rule and its recorded pool, the runner and the per-build ledgers that #868's
Q1/Q2 counts come from. These tests hold the files to the contract the README
states: pinned commits, one hand score per member that names the answer it
judged, a ledger that says what its scores say, levels that imply each other,
a summarizer whose counts are mechanical, and a holdout rule that cannot move
once frozen. They run no engine and fetch nothing.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "benchmark" / "application-q2"
SHA = re.compile(r"^[0-9a-f]{40}$")
LEVELS = ("q0", "q1", "q2")


def _module(name: str):
    spec = importlib.util.spec_from_file_location(f"application_q2_{name}", BENCH / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


summarize = _module("summarize")
pool_script = _module("pool")
run = _module("run")
changed_lines = _module("changed_lines")
b_statements = _module("b_statements")
DEVELOPMENT = json.loads((BENCH / "development.json").read_text(encoding="utf-8"))
HOLDOUT = json.loads((BENCH / "holdout.json").read_text(encoding="utf-8"))
POOL = json.loads((BENCH / "pool.json").read_text(encoding="utf-8"))
CORPORA = {DEVELOPMENT["corpus"]: DEVELOPMENT["members"], HOLDOUT["corpus"]: HOLDOUT["members"]}
SCORES = sorted((BENCH / "results").glob("*.scores.json"))
README = (BENCH / "README.md").read_text(encoding="utf-8")


def test_changed_lines_marks_the_edited_argument_wrapper_and_decorated_body() -> None:
    source = b"""from agents import Agent as SDKAgent, function_tool
from google.adk.tools import FunctionTool

@function_tool
def read():
    return "changed value"

wrapped = FunctionTool(func=read)
agent = SDKAgent(
    name="Test",
    tools=[wrapped],
)
"""
    assert changed_lines._markers(source, {6, 8, 10, 11}) == [
        {"line": 6, "kind": "decorated_function", "function": "read"},
        {"line": 8, "kind": "tool_wrapper", "constructor": "google.adk.tools.FunctionTool"},
        {"line": 11, "kind": "constructor_argument", "constructor": "agents.Agent", "argument": "tools"},
    ]


@pytest.mark.parametrize("shadow", [
    "SDKAgent = factory",
    "def inner(SDKAgent):\n    return SDKAgent()",
    "def inner():\n    from unrelated import Agent as SDKAgent",
    "from other import *",
])
def test_changed_lines_withholds_ambiguous_import_spellings(shadow: str) -> None:
    source = f"from agents import Agent as SDKAgent\n{shadow}\nagent = SDKAgent(tools=[])\n"
    assert changed_lines._markers(source.encode(), {len(source.splitlines())}) == []


@pytest.mark.parametrize("name", ["Agent", "LlmAgent"])
def test_changed_lines_reads_direct_adk_llm_agent_imports(name: str) -> None:
    module = "google.adk.agents.llm_agent"
    source = f"from {module} import {name} as Model\nagent = Model(tools=[])\n"

    assert changed_lines._markers(source.encode(), {2}) == [{
        "line": 2, "kind": "constructor_argument", "constructor": f"{module}.{name}",
        "argument": "tools",
    }]


def test_changed_lines_requires_an_adk_module_import() -> None:
    source = b"import google.auth\nagent = google.adk.Agent(tools=[])\n"
    assert changed_lines._markers(source, {2}) == []

    source = b"import google.adk\n" + source
    assert changed_lines._markers(source, {3}) == [{
        "line": 3, "kind": "constructor_argument", "constructor": "google.adk.Agent",
        "argument": "tools",
    }]


def test_changed_lines_ignores_unchanged_lines_within_a_hunk() -> None:
    diff = b"@@ -2,3 +2,3 @@\n-before\n+after\n unchanged\n-old\n+new\n"

    assert changed_lines._changed_lines(diff) == ({2, 4}, {2, 4})


@pytest.mark.parametrize("setting", ["diff.interHunkContext=10", "color.diff=always"])
def test_changed_lines_uses_pinned_git_diff_coordinates(tmp_path, setting) -> None:
    repo = tmp_path / "owner__project"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    git("init", "-q")
    key, value = setting.split("=", 1)
    git("config", "--local", key, value)
    source = repo / "agent.py"
    before = 'from agents import Agent\nnoise = 1\nAgent(tools=[])\nnoise = 2\nAgent(tools=[read])\n'
    source.write_bytes(before.encode())
    git("add", "agent.py")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    after = before.replace("noise = 1", "noise = 3").replace("noise = 2", "noise = 4")
    source.write_bytes(after.replace("tools=[read]", "tools=[write]").encode())
    git("add", "agent.py")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-qm", "head")
    head = git("rev-parse", "HEAD")

    result = changed_lines.inspect_member({
        "slug": "case", "repository": "owner/project", "merge_base": base, "head": head,
    }, tmp_path)

    assert result["status"] == "read"
    assert [(marker["side"], marker["line"]) for marker in result["markers"]] == [
        ("base", 5), ("head", 5),
    ]


def test_changed_lines_reads_only_edited_sides_and_retains_unread_files(tmp_path, monkeypatch):
    base, head = "a" * 40, "b" * 40

    def fake_git(repo, *args):
        assert repo == tmp_path / "owner__project"
        if "--name-only" in args:
            return b"agent.py\0broken.py\0"
        if "--unified=0" in args:
            return b"@@ -1,0 +2,1 @@\n+edited line\n"
        if args == ("show", f"{head}:agent.py"):
            return b"from agents import Agent\nagent = Agent(tools=[])\n"
        assert args == ("show", f"{head}:broken.py")
        return b"invalid syntax!\n"

    monkeypatch.setattr(changed_lines, "_git", fake_git)
    result = changed_lines.inspect_member({
        "slug": "case", "repository": "owner/project", "merge_base": base, "head": head,
    }, tmp_path)
    assert result["status"] == "partial"
    marker, = result["markers"]
    assert (marker["path"], marker["side"], marker["line"]) == ("agent.py", "head", 2)
    assert result["unread"] == [{
        "path": "broken.py", "side": "head", "reason": "Could not read Python source.",
    }]


def _b_statements(tmp_path: Path, base: dict[str, str], head: dict[str, str | None]) -> dict:
    """Commit ``base`` then ``head`` (``None`` deletes a file) and run the B probe on the pair."""
    repo = tmp_path / "owner__project"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    git("init", "-q")
    pins = []
    for files in (base, head):
        for path, text in files.items():
            target = repo / path
            if text is None:
                target.unlink()
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-qm", "pin")
        pins.append(git("rev-parse", "HEAD"))
    return b_statements.inspect_member({
        "slug": "case", "repository": "owner/project", "merge_base": pins[0], "head": pins[1],
    }, tmp_path)


_B_TOOLS = """from agents import function_tool

@function_tool
def lookup(order: str) -> str:
    return order

def track(order):
    return order

def refund(order):
    return order

BASE_TOOLS = [lookup, track]
"""
_B_FACTORY = """from agents import Agent

def build_agent(name, tools):
    return Agent(name=name, tools=[*tools])
"""
_B_SERVICE = """from app.factory import build_agent
from app.tools import BASE_TOOLS

def make():
    return build_agent("Support", BASE_TOOLS)
"""


def test_b_statements_follow_a_builder_parameter_to_the_named_agent(tmp_path) -> None:
    head_tools = _B_TOOLS.replace("    return order\n\ndef track", "    return order.upper()\n\ndef track", 1)
    head_tools = head_tools.replace("[lookup, track]", "[lookup, track, refund]")
    result = _b_statements(
        tmp_path, {"app/tools.py": _B_TOOLS, "app/factory.py": _B_FACTORY, "app/service.py": _B_SERVICE},
        {"app/tools.py": head_tools},
    )

    assert result["status"] == "read"
    body, element = result["statements"]
    assert (body["kind"], body["tool"], body["path"], body["line"]) == ("body", "lookup", "app/tools.py", 5)
    assert body["tool_by"] == ["decorated", "named in a list"]
    assert body["reaches"] == [{
        "constructor": "agents.Agent", "argument": "tools", "at": "app/factory.py:4", "agent": "'Support'",
    }]
    assert (element["change"], element["element"], element["line"]) == ("adds", "refund", 13)
    reach, = element["reaches"]
    assert reach["agent"] == "'Support'"
    assert reach["other_side"] == "the same list was read"
    assert reach["via"] == [
        "app/tools.py:13: assigned to `BASE_TOOLS`",
        "app/service.py:2: imported from `app/tools.py`",
        "app/service.py:5: passed as `tools` to `build_agent`",
        "app/factory.py:4: unpacked into the list",
        "app/factory.py:4: `tools=`",
    ]


def test_b_statements_do_not_state_an_element_that_moves_between_lists_of_one_agent(tmp_path) -> None:
    base = "from agents import Agent\nA = [one, two]\nB = [three]\nagent = Agent(name='X', tools=A + B)\n"
    head = base.replace("A = [one, two]", "A = [one]").replace("B = [three]", "B = [three, two]")
    result = _b_statements(tmp_path, {"agent.py": base}, {"agent.py": head})

    assert result["statements"] == []
    assert result["withheld"] == []


def test_b_statements_withhold_when_the_other_side_list_was_not_read(tmp_path) -> None:
    base = "from agents import Agent\nagent = Agent(name='X', tools=registry.load())\n"
    head = "from agents import Agent\nagent = Agent(name='X', tools=[lookup])\n"
    result = _b_statements(tmp_path, {"agent.py": base}, {"agent.py": head})

    assert result["statements"] == []
    withheld, = result["withheld"]
    assert (withheld["side"], withheld["element"], withheld["constructor_at"]) == ("head", "lookup", "agent.py:2")
    assert withheld["reason"] == "a list reaching this constructor on the other side was not read"


def test_b_statements_read_function_local_imports_and_name_conditions(tmp_path) -> None:
    base = (
        "def build(flag):\n"
        "    from google.adk.agents import LlmAgent\n"
        "    from tools import search\n"
        "    tools = [search]\n"
        "    return LlmAgent(name='finder', tools=tools)\n"
    )
    head = base.replace(
        "    tools = [search]\n", "    tools = [search]\n    if flag:\n        tools.append(fetch)\n",
    )
    result = _b_statements(tmp_path, {"app.py": base, "tools.py": "def search():\n    pass\n"}, {"app.py": head})

    statement, = result["statements"]
    assert (statement["change"], statement["element"], statement["line"]) == ("adds", "fetch", 6)
    reach, = statement["reaches"]
    assert reach["constructor"] == "google.adk.agents.LlmAgent"
    assert reach["agent"] == "'finder'"
    assert reach["conditions"] == ["if flag"]
    assert reach["other_side"] == "every list reaching this constructor was read"


def test_b_statements_say_when_no_constructor_was_read_on_the_other_side(tmp_path) -> None:
    head = "from agents import Agent\nhelper = Agent(name='Helper', handoffs=[billing])\n"
    result = _b_statements(tmp_path, {"other.py": "x = 1\n"}, {"agent.py": head})

    statement, = result["statements"]
    assert (statement["change"], statement["element"]) == ("adds", "billing")
    assert statement["reaches"][0]["other_side"] == "no constructor of this identity was read"
    assert statement["reaches"][0]["argument"] == "handoffs"


def test_b_statements_ignore_formatting_comments_and_test_files(tmp_path) -> None:
    base = (
        "from agents import Agent, function_tool\n\n@function_tool\ndef lookup(order):\n    return order\n\n"
        "agent = Agent(name='X', tools=[lookup])\n"
    )
    head = base.replace("    return order\n", "    # a comment only\n    return (order)\n")
    head = head.replace("tools=[lookup]", "tools=[\n    lookup,\n]")
    test = "from agents import Agent\nagent = Agent(name='T', tools=[probe])\n"
    result = _b_statements(
        tmp_path, {"agent.py": base, "tests/test_agent.py": test},
        {"agent.py": head, "tests/test_agent.py": test.replace("[probe]", "[probe, other]")},
    )

    assert result["statements"] == []
    assert b_statements.is_test_path("pkg/tests/agent.py")
    assert b_statements.is_test_path("test_agent.py") and b_statements.is_test_path("conftest.py")
    assert not b_statements.is_test_path("app/contest.py")


def test_b_statements_resolve_a_subclass_constructor_and_self_attributes(tmp_path) -> None:
    base = (
        "from agents import Agent\n\n"
        "class Base(Agent):\n"
        "    def __init__(self, tools):\n"
        "        self.extra = [audit]\n"
        "        super().__init__(name='Worker', tools=[*tools, *self.extra])\n\n"
        "def make():\n"
        "    return Base(tools=[search])\n"
    )
    head = base.replace("self.extra = [audit]", "self.extra = [audit, export]")
    result = _b_statements(tmp_path, {"agent.py": base}, {"agent.py": head})

    statement, = result["statements"]
    assert (statement["element"], statement["line"]) == ("export", 5)
    reach, = statement["reaches"]
    assert reach["constructor"] == "agents.Agent subclass Base"
    assert reach["via"][0] == "agent.py:5: assigned to `self.extra`"


def test_b_statements_report_a_failed_search_as_unread(tmp_path, monkeypatch) -> None:
    def failed_grep(repo, command):
        return subprocess.CompletedProcess(command, 128, b"", b"fatal: unable to search")

    monkeypatch.setattr(b_statements, "_run_grep", failed_grep)
    agent = "from agents import Agent\nagent = Agent(name='X', tools=[lookup])\n"
    result = _b_statements(tmp_path, {"agent.py": agent}, {"agent.py": agent.replace("[lookup]", "[lookup, track]")})

    assert result["status"] == "partial"
    assert {entry["side"] for entry in result["unread"]} == {"base", "head"}
    assert all("`git grep` exited 128" in entry["reason"] for entry in result["unread"])


def test_b_statements_report_a_search_over_a_missing_blob_as_unread(tmp_path) -> None:
    # git grep exits 1, not 128, when it cannot read a blob, and says so only on stderr.
    other = "from agents import Agent\nhelper = Agent(name='Helper', tools=[probe])\n"
    agent = "from agents import Agent\nagent = Agent(name='X', tools=[lookup])\n"
    repo = tmp_path / "owner__project"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    git("init", "-q")
    pins = []
    for text in (agent, agent.replace("[lookup]", "[lookup, track]")):
        (repo / "agent.py").write_text(text, encoding="utf-8")
        (repo / "other.py").write_text(other, encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-qm", "pin")
        pins.append(git("rev-parse", "HEAD"))
    blob = git("rev-parse", f"{pins[1]}:other.py")
    (repo / ".git" / "objects" / blob[:2] / blob[2:]).unlink()

    result = b_statements.inspect_member({
        "slug": "case", "repository": "owner/project", "merge_base": pins[0], "head": pins[1],
    }, tmp_path)

    assert result["status"] == "partial"
    searches = [entry for entry in result["unread"] if entry["path"].startswith("*.py (git grep")]
    assert {entry["side"] for entry in searches} == {"base", "head"}
    assert all("wrote to stderr" in entry["reason"] for entry in searches)


def test_b_statements_report_callers_beyond_the_limit_as_unread(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(b_statements, "_MAX_CALLERS", 1)
    factory = "from agents import Agent\n\ndef build(tools):\n    return Agent(name='X', tools=tools)\n"
    callers = "from factory import build\n\none = build([lookup])\ntwo = build([track])\n"
    result = _b_statements(
        tmp_path, {"factory.py": factory, "app.py": callers},
        {"app.py": callers.replace("[lookup]", "[lookup, refund]")},
    )

    statement, = result["statements"]
    assert statement["element"] == "refund"
    reach, = statement["reaches"]
    assert "factory.py:3: callers of `build` beyond the first 1 were not read" in reach["not_read"]


def test_b_statements_withhold_when_a_method_is_called_outside_its_class(tmp_path) -> None:
    # make() already gave 'X' refund at the base; only the in-class self.build call was read.
    builder = (
        "from agents import Agent\n\nBASE = [lookup]\n\n\nclass Builder:\n"
        "    def build(self, tools):\n        return Agent(name='X', tools=tools)\n\n"
        "    def default(self):\n        return self.build(BASE)\n"
    )
    service = "from app.builder import Builder\n\n\ndef make():\n    return Builder().build([lookup, refund])\n"
    head = builder.replace("BASE = [lookup]", "EXTRA = [lookup, refund]").replace("build(BASE)", "build(EXTRA)")
    result = _b_statements(tmp_path, {"app/builder.py": builder, "app/service.py": service}, {"app/builder.py": head})

    assert result["statements"] == []
    withheld, = result["withheld"]
    assert (withheld["element"], withheld["reason"]) == (
        "refund", "a list reaching this constructor on the other side was not read",
    )


_B_SUBCLASS_CASES = {
    "an attribute a subclass sets": (
        "from agents import Agent\n\n\nclass Base:\n    def __init__(self):\n        self.tools = [lookup]\n\n"
        "    def build(self):\n        return Agent(name='X', tools=self.tools)\n\n\n"
        "class Child(Base):\n    def __init__(self):\n        super().__init__()\n        self.tools = [lookup, refund]\n",
        "        self.tools = [lookup]\n", "        self.tools = [lookup, refund]\n",
        "app.py:12: `tools` in subclass `Child` was not read",
    ),
    "a method a subclass overrides": (
        "from agents import Agent\n\n\nclass Base:\n    def get_tools(self):\n        return [lookup]\n\n"
        "    def build(self):\n        return Agent(name='X', tools=self.get_tools())\n\n\n"
        "class Child(Base):\n    def get_tools(self):\n        return []\n",
        "return [lookup]", "return [lookup, refund]",
        "app.py:12: `get_tools` in subclass `Child` was not read",
    ),
    "a constructor a subclass inherits": (
        "from agents import Agent\n\n\nclass Base:\n    def __init__(self, tools):\n"
        "        self.agent = Agent(name='X', tools=tools)\n\n\nclass Child(Base):\n    pass\n\n\n"
        "one = Base(tools=[lookup])\ntwo = Child(tools=[lookup, refund])\n",
        "Base(tools=[lookup])", "Base(tools=[lookup, refund])",
        "app.py:5: callers of `Base.__init__` through subclass `Child` were not read",
    ),
}


@pytest.mark.parametrize("case", sorted(_B_SUBCLASS_CASES))
def test_b_statements_report_what_a_subclass_binds_as_not_read(tmp_path, case) -> None:
    source, old, new, note = _B_SUBCLASS_CASES[case]
    result = _b_statements(tmp_path, {"app.py": source}, {"app.py": source.replace(old, new, 1)})

    statement, = result["statements"]
    assert statement["element"] == "refund"
    reach, = statement["reaches"]
    assert reach["other_side"] == "the same list was read"
    assert note in reach["not_read"]


def test_b_statements_report_a_base_class_past_the_hop_limit_as_not_read(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(b_statements, "_MAX_HOPS", 0)
    agent = (
        "from agents import Agent\nfrom base import Base\n\n\nclass Child(Base):\n    def __init__(self):\n"
        "        super().__init__()\n        self.tools = self.tools + [lookup]\n\n"
        "    def build(self):\n        return Agent(name='X', tools=self.tools)\n"
    )
    base = "class Base:\n    def __init__(self):\n        self.tools = [audit]\n"
    result = _b_statements(
        tmp_path, {"base.py": base, "app.py": agent}, {"app.py": agent.replace("[lookup]", "[lookup, refund]")},
    )

    statement, = result["statements"]
    reach, = statement["reaches"]
    assert "app.py:5: base class `Base` was not read (hop limit)" in reach["not_read"]


def test_the_development_corpus_is_pinned_and_unique() -> None:
    members = DEVELOPMENT["members"]
    assert len(members) == 49
    slugs = [member["slug"] for member in members]
    assert len(set(slugs)) == len(slugs)
    for member in members:
        assert SHA.match(member["merge_base"]), member["slug"]
        assert SHA.match(member["head"]), member["slug"]
        assert member["merge_base"] != member["head"], member["slug"]
        assert member["state"] in {"merged", "open"}, member["slug"]
        assert member["url"] == f"https://github.com/{member['repository']}/pull/{member['number']}"
        assert member["admitted_by"] in DEVELOPMENT["selection"], member["slug"]
        assert set(member["frameworks"]) <= {"openai_agents_sdk", "google_adk"}, member["slug"]
    assert sum(member["state"] == "merged" for member in members) == 46


def _ledger_rows(path: Path) -> dict[str, list[str]]:
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| ["):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            assert len(cells) == 12, line
            url = re.search(r"\]\((https://[^)]+)\)", cells[0]).group(1)
            rows[url] = cells
    return rows


@pytest.mark.parametrize("scores_path", SCORES, ids=lambda path: path.name)
def test_every_ledger_says_what_its_scores_say(scores_path: Path) -> None:
    document = json.loads(scores_path.read_text(encoding="utf-8"))
    members = CORPORA[document["corpus"]]
    scores = document["scores"]
    assert set(scores) == {member["slug"] for member in members}
    ledger = scores_path.with_name(scores_path.name.replace(".scores.json", ".md"))
    assert ledger.is_file(), f"{scores_path.name} has no ledger beside it"
    rows = _ledger_rows(ledger)
    assert len(rows) == len(members)

    mark = {True: "yes", False: "no"}
    counts = {level: 0 for level in LEVELS}
    for member in members:
        score = scores[member["slug"]]
        cells = rows[member["url"]]
        assert set(score) == {"answer_id", *LEVELS, "rationale"}, member["slug"]
        if score["answer_id"] is None:
            # A member that timed out, was refused or was unavailable has no
            # answer, never an earlier build's (README § What a run is), so its
            # score names none, and with no answer it never meets Q1.
            assert cells[1] in {"`timeout`", "`refused`", "`unavailable`"}, member["slug"]
            assert not score["q1"], member["slug"]
        else:
            assert re.fullmatch(r"sha256:[0-9a-f]{64}", score["answer_id"]), member["slug"]
        assert all(isinstance(score[level], bool) for level in LEVELS), member["slug"]
        assert score["rationale"].strip() and "|" not in score["rationale"], member["slug"]
        # Q2 is Q1 and more; Q1 is only scored on a relevant pull request.
        assert not score["q2"] or score["q1"], member["slug"]
        assert not score["q1"] or score["q0"], member["slug"]
        assert [cells[8], cells[9], cells[10]] == [mark[score[level]] for level in LEVELS], member["slug"]
        assert cells[11] == score["rationale"], member["slug"]
        if score["q1"]:
            # A Q1 answer states a change: an added, removed or changed row.
            assert sum(int(cells[index]) for index in (2, 3, 4)) > 0, member["slug"]
        for level in LEVELS:
            counts[level] += score[level]
    text = ledger.read_text(encoding="utf-8")
    total = len(members)
    expected = f"**Q0: {counts['q0']}/{total}. Q1: {counts['q1']}/{total}. Q2: {counts['q2']}/{total}**"
    assert expected in text


def test_the_2026_09_30_ledger_reproduces_the_published_counts() -> None:
    ledger = (BENCH / "results" / "2026-09-30-6ced6f70.md").read_text(encoding="utf-8")
    for line in (
        "1 `compared`, 42 `partial`, 6 `not_established`",
        "Pull requests with any row: 9 of 49",
        "**Q0: 37/49. Q1: 2/49. Q2: 1/49**",
    ):
        assert line in ledger
    rows = _ledger_rows(BENCH / "results" / "2026-09-30-6ced6f70.md")
    columns = {name: index for index, name in enumerate(("added", "removed", "changed", "not_established"), 2)}
    totals = {name: sum(int(cells[index]) for cells in rows.values()) for name, index in columns.items()}
    assert totals == {"added": 8, "removed": 0, "changed": 60, "not_established": 230}


def _write_run(out: Path, records: list[dict], outputs: dict[str, dict]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "runs.json").write_text(json.dumps(records), encoding="utf-8")
    for slug, payload in outputs.items():
        (out / f"{slug}.json").write_text(json.dumps(payload), encoding="utf-8")


def test_the_counts_are_mechanical_and_the_levels_are_only_joined(tmp_path: Path) -> None:
    corpus = {"corpus": "toy", "members": [
        {"slug": slug, "repository": f"o/{slug}", "number": 1, "url": "u"} for slug in "abcde"
    ]}
    side = {"reach": {"calls": [{"method": "GET"}], "limits": []}}
    hop = {"reach": {"calls": [], "limits": [{"at": "x.py:1"}]}}
    answer_a = {"comparison_status": "compared", "comparison_id": "sha256:a", "rows": [
        {"change": "added", "before": None, "after": side},
        {"change": "changed", "before": hop, "after": hop,
         "caveats": [{"side": "head", "reason": "the constructor identity is not established: x", "at": "x.py:1"}]},
    ]}
    answer_b = {"comparison_status": "partial", "comparison_id": "sha256:b", "rows": []}
    _write_run(
        tmp_path,
        [{"slug": "a", "status": "ok"}, {"slug": "b", "status": "ok"},
         {"slug": "c", "status": "refused"}, {"slug": "d", "status": "timeout"},
         {"slug": "e", "status": "unavailable"}],
        {
            "a": answer_a,
            "b": answer_b,
            # A stale file from an earlier run beside a refused member is never read.
            "c": {"comparison_status": "compared", "comparison_id": "sha256:old", "rows": []},
        },
    )
    members = summarize.load_run(corpus, tmp_path)
    scores = {
        "a": {"answer_id": summarize.answer_id(answer_a), "q0": True, "q1": True, "q2": False, "rationale": "x"},
        # Judged another answer than the one this run produced: stale.
        "b": {"answer_id": summarize.answer_id({**answer_b, "rows": [{"change": "added"}]}),
              "q0": True, "q1": True, "q2": True, "rationale": "y"},
    }
    totals = summarize.totals(members, scores)

    assert totals["status"] == {"compared": 1, "partial": 1, "refused": 1, "timeout": 1, "unavailable": 1}
    assert totals["members_with_rows"] == 1
    assert totals["rows"] == {"added": 1, "removed": 0, "changed": 1, "not_established": 0}
    # How many rows that state their change carry a caveat (#1147).
    assert totals["rows_with_caveats"] == 1
    assert totals["sides_with_calls"] == 1
    assert totals["sides_with_unresolved_hop"] == 2
    assert totals["stale_scores"] == ["b"]
    assert (totals["scored"], totals["q0"], totals["q1"], totals["q2"]) == (1, 1, 1, 0)

    with pytest.raises(SystemExit, match="runs.json"):
        summarize.load_run(corpus, tmp_path / "typo")


def test_a_score_survives_another_machine_or_release(tmp_path: Path) -> None:
    # ``comparison_id`` digests the engine's version, Python, platform and build:
    # the same answer read elsewhere keeps its score, and a different answer
    # does not (#926 review).
    corpus = {"corpus": "toy", "members": [{"slug": "a", "repository": "o/a", "number": 1, "url": "u"}]}
    answer = {"comparison_status": "compared", "rows": [{"change": "added"}],
              "engine": {"version": "1.2.0", "platform": "darwin"}, "comparison_id": "sha256:1"}
    score = {"answer_id": summarize.answer_id(answer), "q0": True, "q1": True, "q2": True, "rationale": "x"}
    elsewhere = {**answer, "engine": {"version": "1.3.0", "platform": "linux"}, "comparison_id": "sha256:2"}
    _write_run(tmp_path, [{"slug": "a", "status": "ok"}], {"a": elsewhere})
    assert summarize.totals(summarize.load_run(corpus, tmp_path), {"a": score})["q2"] == 1
    moved = {**elsewhere, "rows": [{"change": "changed"}]}
    _write_run(tmp_path, [{"slug": "a", "status": "ok"}], {"a": moved})
    totals = summarize.totals(summarize.load_run(corpus, tmp_path), {"a": score})
    assert (totals["q2"], totals["stale_scores"]) == (0, ["a"])


def test_a_multi_scope_score_survives_another_machine_or_release(tmp_path: Path) -> None:
    # A multi-scope answer repeats the engine block inside each of its
    # ``comparisons``; those copies identify the engine too, so tuatha#1's score
    # went stale on any other machine (#961 review).
    corpus = {"corpus": "toy", "members": [{"slug": "a", "repository": "o/a", "number": 1, "url": "u"}]}
    here = {"version": "1.2.0", "platform": "darwin"}
    scope = {"comparison_status": "partial", "rows": [{"change": "not_established"}], "engine": here}
    answer = {"comparison_status": "partial", "rows": [{"change": "not_established"}] * 2,
              "comparisons": [scope, {**scope, "rows": []}], "engine": here, "comparison_id": "sha256:1"}
    score = {"answer_id": summarize.answer_id(answer), "q0": True, "q1": False, "q2": False, "rationale": "x"}
    there = {"version": "1.3.0", "platform": "linux"}
    elsewhere = {**answer, "engine": there, "comparison_id": "sha256:2",
                 "comparisons": [{**part, "engine": there} for part in answer["comparisons"]]}
    _write_run(tmp_path, [{"slug": "a", "status": "ok"}], {"a": elsewhere})
    totals = summarize.totals(summarize.load_run(corpus, tmp_path), {"a": score})
    assert (totals["scored"], totals["q0"], totals["stale_scores"]) == (1, 1, [])
    moved = {**elsewhere, "comparisons": [elsewhere["comparisons"][0], {**elsewhere["comparisons"][1], "rows": [{"change": "changed"}]}]}
    _write_run(tmp_path, [{"slug": "a", "status": "ok"}], {"a": moved})
    totals = summarize.totals(summarize.load_run(corpus, tmp_path), {"a": score})
    assert (totals["scored"], totals["stale_scores"]) == (0, ["a"])


def test_a_score_survives_the_summary_block(tmp_path: Path) -> None:
    # The summary (#914) is a reading of the rows, derived from them: a build
    # that adds or rewords it has not changed the answer a hand score judged.
    corpus = {"corpus": "toy", "members": [{"slug": "a", "repository": "o/a", "number": 1, "url": "u"}]}
    answer = {"comparison_status": "partial", "rows": [{"change": "not_established"}], "comparison_id": "sha256:1"}
    score = {"answer_id": summarize.answer_id(answer), "q0": True, "q1": False, "q2": False, "rationale": "x"}
    with_summary = {**answer, "summary": {"findings": [{"agent": "a"}]}, "comparison_id": "sha256:2"}
    assert summarize.answer_id(with_summary) == summarize.answer_id(answer)
    reworded = {**with_summary, "summary": {"findings": [{"agent": "b"}]}}
    assert summarize.answer_id(reworded) == summarize.answer_id(answer)
    assert summarize.presentation_id(answer) is None
    assert summarize.presentation_id(reworded) != summarize.presentation_id(with_summary)
    _write_run(tmp_path, [{"slug": "a", "status": "ok"}], {"a": with_summary})
    totals = summarize.totals(summarize.load_run(corpus, tmp_path), {"a": score})
    assert (totals["scored"], totals["stale_scores"]) == (1, [])
    moved = {**with_summary, "rows": [{"change": "added"}]}
    assert summarize.answer_id(moved) != summarize.answer_id(answer)
    assert summarize.presentation_id(moved) == summarize.presentation_id(with_summary)


def test_presentation_identity_keeps_scope_summaries_in_order() -> None:
    left = {"engine": {"version": "1"}, "comparisons": [{}, {"summary": {"count": 1}}]}
    right = {"engine": {"version": "2"}, "comparisons": [{"summary": {"count": 1}}, {}]}
    assert summarize.answer_id(left) == summarize.answer_id(right)
    assert summarize.presentation_id(left) != summarize.presentation_id(right)
    assert summarize.presentation_id(left) == summarize.presentation_id({**left, "engine": {}})


def test_the_readme_quotes_868s_levels_verbatim() -> None:
    for definition in (
        "**Q0 (relevant):** the PR changes an SDK/ADK agent's tools, handoffs or sub-agents in application code.",
        "**Q1 (correct and complete):** every binding change on the affected agents appears, with no false rows, and `compared` is never reported while a binding is unobservable.",
        "**Q2 (useful):** Q1, the PR modifies an agent that exists at the base, and each changed row names what the tool reaches (#872) or names the unresolved hop.",
        "**Any material omission or false row disqualifies the case.**",
    ):
        assert definition in README


def test_the_holdout_rule_is_frozen_by_its_digest() -> None:
    # Editing a definition or any step changes this digest; holdout.json records
    # the frozen one, so a change shows up here and in review rather than
    # silently. Step 4 reads "a binding change, as defined above", so the
    # definitions are frozen with the steps (#926 review).
    section = README[README.index("## Definitions"):README.index("## Every release")]
    assert "**A binding change**" in section and "## Holdout selection rule" in section
    assert hashlib.sha256(section.encode()).hexdigest() == HOLDOUT["rule_sha256"]
    # The pool is part of the rule: an edit to it is as visible as one to a step.
    assert hashlib.sha256((BENCH / "pool.json").read_bytes()).hexdigest() == HOLDOUT["pool_sha256"]
    assert HOLDOUT["window_start"] == "2026-10-02T00:00:00Z"
    assert "`2026-10-02T00:00:00Z`" in section
    assert HOLDOUT["target_members"] == 30 and "first 30 members" in section


def test_the_pool_was_recorded_with_every_request() -> None:
    assert POOL["queries"] == list(pool_script.QUERIES)
    assert POOL["size_shards"] == list(pool_script.SIZE_SHARDS)
    assert POOL["generated_at"] < "2026-10-03"
    assert POOL["repositories"] == sorted(set(POOL["repositories"]))
    seen = set()
    for request in POOL["requests"]:
        assert request["query"].startswith(tuple(POOL["queries"]))
        seen.update(request["repositories"])
    assert seen == set(POOL["repositories"]) and len(seen) > 100


def test_a_pinned_holdout_follows_its_rule() -> None:
    if HOLDOUT["status"] == "awaiting_window":
        assert HOLDOUT["members"] == [] and HOLDOUT["skipped"] == []
        return
    assert HOLDOUT["status"] == "pinned"
    members = HOLDOUT["members"]
    assert len(members) == HOLDOUT["target_members"]
    development = {member["repository"] for member in DEVELOPMENT["members"]}
    walked = sorted([*members, *HOLDOUT["skipped"]], key=lambda item: (item["created_at"], item["url"]))
    assert [item["url"] for item in walked if item in members] == [item["url"] for item in members]
    assert len({item["url"] for item in walked}) == len(walked)
    # The walk stops at the 30th member (step 5): nothing after it was walked.
    assert walked[-1] is members[-1]
    assert HOLDOUT["walk"]["walked_through"] == members[-1]["created_at"]
    assert HOLDOUT["walk"]["candidates_walked"] == len(walked)
    # Every pull request created through the stop is accounted for: the ones steps 1-3
    # set aside before judging, and the candidates walked.
    counts = HOLDOUT["walk"]["through_walked_through"]
    assert (
        counts["pull_requests_created"]
        - counts["in_development_repositories"]
        - counts["closed_unmerged"]
        - counts["no_non_test_python_file"]
        == counts["candidates"]
        == len(walked)
    )
    for item in walked:
        assert item["reason"].strip()
        assert item["created_at"] >= HOLDOUT["window_start"]
        assert item["repository"] in POOL["repositories"]
        assert item["repository"] not in development
        assert item["url"].startswith("https://github.com/") and item["url"].endswith(f"/pull/{item['number']}")
        assert item["state"] in {"merged", "open"}
        if item.get("unavailable_reason"):
            assert item["merge_base"] is None and item["head"] is None
        else:
            assert SHA.match(item["merge_base"]) and SHA.match(item["head"])
            assert item["merge_base"] != item["head"]
    # Who judged relevance, and that the judge consulted no engine output (#1158).
    assert "consulted no engine output" in HOLDOUT["judge"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", HOLDOUT["generated"])


def test_every_release_after_1_2_0_records_the_count() -> None:
    runbook = (ROOT / "docs" / "release-runbook.md").read_text(encoding="utf-8")
    assert runbook.count("benchmark/application-q2") >= 1
    assert "`Q2: n/49 development, m/≥30 holdout`" in runbook
    advisory = runbook[runbook.index("## The advisory release channel"):]
    assert "application review count" in advisory

    def version(path: Path) -> tuple[int, ...]:
        return tuple(int(part) for part in path.stem.split("."))

    for record in sorted((ROOT / "docs" / "changelog").glob("*.md")):
        if version(record) > (1, 2, 0):
            text = record.read_text(encoding="utf-8")
            assert re.search(r"Q2: \d+/49 development", text), f"{record.name} lacks the Q2 line"


# -- the runner: a failed rerun never reports an earlier answer (#926 review) ------


def _runner_case(tmp_path: Path, slugs: tuple[str, ...]) -> tuple[dict, Path, Path, Path]:
    members = [
        {"slug": slug, "repository": f"o/{slug}", "number": 1,
         "merge_base": "a" * 40, "head": "b" * 40}
        for slug in slugs
    ]
    corpus = {"corpus": "toy", "members": members}
    corpus_path = tmp_path / "corpus.json"
    corpus_path.write_text(json.dumps(corpus))
    clones, out = tmp_path / "clones", tmp_path / "out"
    for slug in slugs:
        (clones / f"o__{slug}" / ".git").mkdir(parents=True)
    engine = tmp_path / "engine"
    engine.write_text("")
    return corpus, corpus_path, clones, out


def _git_ok(command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(command, 0, "", "")


def _pinned_answer(status: str = "compared", **fields) -> dict:
    return {
        "comparison_status": status,
        "base": {"compared_commit": "a" * 40},
        "head": {"compared_commit": "b" * 40},
        "rows": [],
        **fields,
    }


@pytest.mark.parametrize("interrupted", [False, True])
def test_retained_replay_keeps_input_pins_and_refuses_to_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupted: bool,
) -> None:
    corpus, corpus_path, clones, out = _runner_case(tmp_path, ("case",))
    engine = tmp_path / "engine"
    receipt = out / "run-inputs.json"
    answer = _pinned_answer(summary={"findings": []})

    def run_command(command, **kwargs):
        if command[0] == "git":
            return _git_ok(command)
        assert receipt.is_file()
        if interrupted:
            raise KeyboardInterrupt
        return subprocess.CompletedProcess(command, 0, json.dumps(answer), "")

    monkeypatch.setattr(run.subprocess, "run", run_command)
    args = ["--engine", str(engine), "--corpus", str(corpus_path), "--clones", str(clones), "--out", str(out)]
    if interrupted:
        with pytest.raises(KeyboardInterrupt):
            run.main([*args, "--retain-run"])
        assert not (out / "runs.json").exists()
        assert not (out / "completed.json").exists()
    else:
        assert run.main([*args, "--retain-run"]) == 0
        summarized = summarize.load_run(corpus, out)["case"]
        assert summarized["presentation_id"] == summarize.presentation_id(answer)

    before = {path.name: path.read_bytes() for path in out.iterdir()}
    inputs = json.loads(before["run-inputs.json"])
    assert inputs["members"] == corpus["members"]
    assert inputs["corpus_sha256"] == hashlib.sha256(corpus_path.read_bytes()).hexdigest()
    assert inputs["engine_launcher_sha256"] == hashlib.sha256(engine.read_bytes()).hexdigest()
    assert inputs["fetch_requested"] is False
    assert inputs["agent_mode"] is True
    for repeat in (args, [*args, "--retain-run"]):
        with pytest.raises(SystemExit, match="2"):
            run.main(repeat)
        assert {path.name: path.read_bytes() for path in out.iterdir()} == before


def test_retained_receipt_binds_only_its_members_and_inputs(tmp_path, monkeypatch):
    _, corpus, clones, out = _runner_case(tmp_path, ("ok", "refused", "bad", "timeout", "missing"))
    engine = tmp_path / "engine"
    message = {"error": "objects_missing", "message": "x" * 4500, "next_action": "hydrate"}

    def execute(command, **kwargs):
        if command[0] == "git":
            return _git_ok(command)
        assert kwargs["env"]["AGENTS_SHIPGATE_AGENT_MODE"] == "1"
        member = kwargs["cwd"].name
        if member == "o__timeout":
            raise subprocess.TimeoutExpired(
                command, kwargs["timeout"], stderr=b"Traceback (most recent call last):\n"
            )
        if member == "o__refused":
            return subprocess.CompletedProcess(command, 2, "", "error\n" + json.dumps(message) + "\n")
        if member == "o__bad":
            return subprocess.CompletedProcess(command, 0, "not JSON", "")
        return subprocess.CompletedProcess(command, 0, json.dumps(_pinned_answer()), "")

    monkeypatch.setenv("AGENTS_SHIPGATE_AGENT_MODE", "0")
    monkeypatch.setattr(run, "complete", lambda clone, sha: clone.name != "o__missing")
    monkeypatch.setattr(run.subprocess, "run", execute)
    assert run.main(["--engine", str(engine), "--corpus", str(corpus), "--clones", str(clones),
                     "--out", str(out), "--retain-run"]) == 1
    receipt = json.loads((out / "completed.json").read_text())
    records = json.loads((out / "runs.json").read_text())
    inputs = json.loads((out / "run-inputs.json").read_text())
    start = datetime.fromisoformat(inputs["started_at_utc"])
    end = datetime.fromisoformat(receipt["finished_at_utc"])
    assert start <= end <= datetime.now(UTC)
    assert receipt["inputs_sha256"] == hashlib.sha256((out / "run-inputs.json").read_bytes()).hexdigest()
    assert receipt["runs_sha256"] == hashlib.sha256((out / "runs.json").read_bytes()).hexdigest()
    assert receipt["files"] == {
        name: hashlib.sha256((out / name).read_bytes()).hexdigest()
        for name in ("ok.json", "ok.err", "refused.err", "bad.json", "bad.err")
    }
    assert [record["traceback"] for record in records] == [False, False, False, True, False]
    assert [record["refusal"] for record in records] == [
        None, {"error": "objects_missing", "next_action": "hydrate"}, None, None, None,
    ]
    assert len((out / "refused.err").read_text()) == 4000
    (out / "unrelated.json").write_text("outside this run")
    assert run._output_hashes(out, records) == receipt["files"]
    (out / "ok.json").write_text("{}")
    assert run._output_hashes(out, records) != receipt["files"]


@pytest.mark.parametrize("code", [0, 2])
def test_traceback_before_stderr_tail_overrides_an_apparent_success_or_refusal(tmp_path, monkeypatch, code):
    corpus, _, clones, out = _runner_case(tmp_path, ("case",))
    out.mkdir()
    diagnostic = json.dumps({"error": "config_error", "next_action": "review"})
    stderr = "Traceback (most recent call last):\n" + "x" * 4100 + "\n" + diagnostic
    result = subprocess.CompletedProcess([], code, json.dumps(_pinned_answer()), stderr)
    monkeypatch.setattr(run.subprocess, "run", lambda *args, **kwargs: result)
    record = run.run_member(corpus["members"][0], engine=["engine"], clones=clones, out=out)
    assert "Traceback" not in (out / "case.err").read_text()
    assert record["traceback"] is True and record["refusal"] is None


@pytest.mark.parametrize(
    ("code", "stderr"),
    [
        (2, "no machine-readable recovery"),
        (2, '{"error":true,"next_action":"review"}'),
        (2, '{"error":"config_error","next_action":"  "}'),
        (2, '{"error":"config_error","next_action":null,"next_action":"review"}'),
        (2, '{"error":"config_error","next_action":"review"}\nnot the final line'),
        (1, '{"error":"internal_error","next_action":"review"}'),
    ],
)
def test_incomplete_or_unexpected_errors_are_not_structured_refusals(code, stderr):
    assert run._refusal(stderr, code) is None


@pytest.mark.parametrize(
    ("field", "value"), [("slug", "runs"), ("slug", "Completed"),
                         ("head", "HEAD"), ("repository", "invalid-repository")],
)
def test_replay_rejects_invalid_inputs_before_creating_output(
    tmp_path: Path, field: str, value: str,
) -> None:
    corpus, corpus_path, clones, out = _runner_case(tmp_path, ("case",))
    corpus["members"][0][field] = value
    corpus_path.write_text(json.dumps(corpus), encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        run.main(["--engine", str(tmp_path / "engine"), "--corpus", str(corpus_path),
                  "--clones", str(clones), "--out", str(out), "--retain-run"])
    assert not out.exists()


@pytest.mark.parametrize(
    ("input_name", "output_name"),
    [("corpus", "runs.json"), ("corpus", "case.json"), ("engine", "runs.json"), ("engine", "case.err")],
)
def test_replay_refuses_to_replace_its_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    input_name: str, output_name: str,
) -> None:
    _, corpus, clones, out = _runner_case(tmp_path, ("case",))
    engine = tmp_path / "engine"
    out.mkdir()
    for name in ("runs.json", "case.json", "case.err"):
        (out / name).write_text(f"previous {name}", encoding="utf-8")
    if input_name == "corpus":
        corpus = corpus.replace(out / output_name)
    else:
        engine.write_text("local test launcher", encoding="utf-8")
        engine = engine.replace(out / output_name)
    before = {path.name: path.read_bytes() for path in out.iterdir()}

    def unexpected_run(command, **kwargs):
        pytest.fail(f"Replay started a subprocess before rejecting the overlap: {command[0]}")

    monkeypatch.setattr(run.subprocess, "run", unexpected_run)
    with pytest.raises(SystemExit, match="2"):
        run.main(["--engine", str(engine), "--corpus", str(corpus), "--clones", str(clones), "--out", str(out)])
    assert f"overlaps the {input_name}" in capsys.readouterr().err
    assert {path.name: path.read_bytes() for path in out.iterdir()} == before


@pytest.mark.parametrize(
    ("stdout", "reason"),
    [
        ("malformed", "not a readable JSON comparison"),
        ("[]", "one comparison object"),
        (json.dumps(_pinned_answer("complete")), "invalid comparison_status"),
        (json.dumps(_pinned_answer(head={"compared_commit": "c" * 40})), "head.compared_commit"),
        (json.dumps(_pinned_answer(rows={})), "rows must be a list"),
        (json.dumps(_pinned_answer(rows=[{"change": []}])), "invalid change kind"),
        (json.dumps(_pinned_answer(rows=[{"change": "changed", "after": []}])), "after must be an object"),
        (json.dumps(_pinned_answer(rows=[{"change": "changed", "after": {"reach": []}}])), "after.reach"),
        (json.dumps(_pinned_answer(rows=[{"change": "changed", "after": {"reach": {"calls": "GET"}}}])),
         "after.reach.calls"),
        (json.dumps(_pinned_answer(rows=[{"change": "changed", "before": {"reach": {"limits": {"at": "x.py:1"}}}}])),
         "before.reach.limits"),
    ],
)
def test_a_zero_exit_with_invalid_stdout_is_retained_as_a_failed_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stdout: str, reason: str,
) -> None:
    corpus, corpus_path, clones, out = _runner_case(tmp_path, ("valid", "invalid"))
    valid = _pinned_answer("not_established")

    def fake_run(command, **kwargs):
        if command[0] == "git":
            return _git_ok(command)
        output = stdout if kwargs["cwd"].name == "o__invalid" else json.dumps(valid)
        return subprocess.CompletedProcess(command, 0, output, "")

    monkeypatch.setattr(run.subprocess, "run", fake_run)
    assert run.main(["--engine", str(tmp_path / "engine"), "--corpus", str(corpus_path),
                     "--clones", str(clones), "--out", str(out), "--retain-run"]) == 1
    good, bad = json.loads((out / "runs.json").read_text(encoding="utf-8"))
    assert good["status"] == "ok"
    assert bad["status"] == "invalid_output" and bad["exit_code"] == 0
    assert reason in bad["reason"]
    assert (out / "invalid.json").read_text(encoding="utf-8") == stdout
    summaries = summarize.load_run(corpus, out)
    assert summaries["valid"]["status"] == "not_established"
    assert summaries["invalid"]["status"] == "invalid_output"
    assert summaries["invalid"]["answer_id"] is None


@pytest.mark.parametrize("outcome", ["success", "refused", "timeout", "unavailable", "fetch_failed"])
def test_a_rerun_reports_current_outputs_and_fails_for_any_failed_member(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    corpus, corpus_path, clones, out = _runner_case(tmp_path, ("case",))
    if outcome == "fetch_failed":
        # No clone yet: ``--fetch`` has to make one, and the clone fails.
        (clones / "o__case" / ".git").rmdir()
    # An earlier run in the same directory, and a file of another corpus.
    _write_run(out, [{"slug": "case", "status": "ok"}],
               {"case": {"comparison_status": "compared", "rows": [{"change": "added"}]}})
    (out / "case.err").write_text("previous build diagnostic")
    (out / "other.json").write_text("unrelated output")
    corpus_path = corpus_path.replace(out / "corpus.json")
    engine = (tmp_path / "engine").replace(out / "engine")
    current = _pinned_answer("partial", rows=[{
        "change": "removed", "before": {"reach": {"calls": [{"method": "GET"}], "limits": []}},
    }])
    engine_calls = []

    def fake_run(command, **kwargs):
        if command[0] == "git":
            if "clone" in command:
                return subprocess.CompletedProcess(command, 128, "", "fatal: repository not found")
            return _git_ok(command)
        engine_calls.append(command)
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        if outcome == "refused":
            return subprocess.CompletedProcess(command, 2, "", "current refusal")
        return subprocess.CompletedProcess(command, 0, json.dumps(current), "")

    monkeypatch.setattr(run, "complete", lambda clone, sha: outcome != "unavailable")
    monkeypatch.setattr(run.subprocess, "run", fake_run)
    args = ["--engine", str(engine), "--corpus", str(corpus_path),
            "--clones", str(clones), "--out", str(out)]
    if outcome == "fetch_failed":
        args.append("--fetch")

    exit_code = run.main(args)
    (record,) = json.loads((out / "runs.json").read_text())
    summary = summarize.load_run(corpus, out)["case"]

    assert exit_code == (0 if outcome == "success" else 1)
    assert (out / "other.json").read_text() == "unrelated output"
    assert json.loads(corpus_path.read_text()) == corpus and engine.is_file()
    assert summary["rows"]["added"] == 0
    assert "previous build" not in ((out / "case.err").read_text() if (out / "case.err").exists() else "")
    assert len(engine_calls) == (0 if outcome in {"unavailable", "fetch_failed"} else 1)
    if outcome == "success":
        assert (record["status"], summary["status"], summary["rows"]["removed"]) == ("ok", "partial", 1)
        assert summary["sides_with_calls"] == 1
    else:
        expected = {"refused": "refused", "timeout": "timeout"}.get(outcome, "unavailable")
        assert record["status"] == summary["status"] == expected
        assert record["reason"]
        assert not (out / "case.json").exists()


@pytest.mark.parametrize("failure", ["refused", "timeout", "unavailable"])
def test_a_successful_member_does_not_hide_another_members_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    corpus, corpus_path, clones, out = _runner_case(tmp_path, ("good", "bad"))
    _write_run(out, [{"slug": "good", "status": "ok"}, {"slug": "bad", "status": "ok"}], {
        slug: {"comparison_status": "compared", "rows": [{"change": "added"}]} for slug in ("good", "bad")
    })

    def fake_run(command, **kwargs):
        if command[0] == "git":
            return _git_ok(command)
        # Every member's earlier answer is gone before the first engine starts.
        assert not (out / "bad.json").exists()
        if kwargs["cwd"].name == "o__bad" and failure == "timeout":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        code = 2 if kwargs["cwd"].name == "o__bad" else 0
        return subprocess.CompletedProcess(command, code, json.dumps(_pinned_answer("partial")), "")

    monkeypatch.setattr(run, "complete", lambda clone, sha: clone.name != "o__bad" or failure != "unavailable")
    monkeypatch.setattr(run.subprocess, "run", fake_run)

    exit_code = run.main(["--engine", str(tmp_path / "engine"), "--corpus", str(corpus_path),
                          "--clones", str(clones), "--out", str(out), "--jobs", "1"])

    assert exit_code == 1
    statuses = {record["slug"]: record["status"] for record in json.loads((out / "runs.json").read_text())}
    assert statuses == {"good": "ok", "bad": failure}
    summary = summarize.load_run(corpus, out)
    assert summary["good"]["status"] == "partial"
    assert all(item["rows"]["added"] == 0 for item in summary.values())


def test_a_run_that_stops_early_leaves_nothing_to_summarize(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus, corpus_path, clones, out = _runner_case(tmp_path, ("case",))
    _write_run(out, [{"slug": "case", "status": "ok"}], {"case": {"comparison_status": "compared", "rows": []}})

    def interrupted(command, **kwargs):
        if command[0] == "git":
            return _git_ok(command)
        raise KeyboardInterrupt

    monkeypatch.setattr(run, "complete", lambda clone, sha: True)
    monkeypatch.setattr(run.subprocess, "run", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run.main(["--engine", str(tmp_path / "engine"), "--corpus", str(corpus_path),
                  "--clones", str(clones), "--out", str(out)])
    with pytest.raises(SystemExit, match="runs.json"):
        summarize.load_run(corpus, out)


def test_a_git_timeout_while_pinning_makes_the_member_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus, corpus_path, clones, out = _runner_case(tmp_path, ("case",))

    def slow_git(command, **kwargs):
        if command[0] == "git":
            raise subprocess.TimeoutExpired(command, kwargs.get("timeout", 60))
        raise AssertionError("the engine must not run on unpinned commits")

    monkeypatch.setattr(run.subprocess, "run", slow_git)
    assert run.main(["--engine", str(tmp_path / "engine"), "--corpus", str(corpus_path),
                     "--clones", str(clones), "--out", str(out)]) == 1
    (record,) = json.loads((out / "runs.json").read_text())
    assert record["status"] == "unavailable"
    assert "timed out" in record["reason"]
