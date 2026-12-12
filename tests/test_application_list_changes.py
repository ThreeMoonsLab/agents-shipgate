"""A list changed after its agent is built withholds the rows read from it (#1249 review).

`main` is the reference, in both directions:

- a row `main` states is withheld only by a write to its own agent's list;
- a row `main` withholds is stated, with its caveats (#1147), only where
  nothing in the program may have changed the list.

The expected column of every table is `main`'s real answer at 8028efc5d5, where
the tables also ran. `MAIN_STATES` is the deliberate difference: `main` states a
row over those edits.
"""

from __future__ import annotations

import ast
import sys
import textwrap

import pytest

from agents_shipgate.cli import application_diff
from agents_shipgate.cli.application_diff import Observations, compare, discover, observe
from agents_shipgate.inputs.agent_list_changes import (
    CHANGED,
    COPIED,
    HANDED_ON,
    KEPT,
    REPLACED,
    ListChange,
    agent_builders,
    list_changes,
)

TEMPLATES = {
    "sdk": '''from agents import Agent, Runner, function_tool
IMPORTS

@function_tool
def read_record(x: str) -> str:
    """Read."""
    return x


@function_tool
def delete_record(x: str) -> str:
    """Delete."""
    return BODY


src = Agent(name="src", tools=[LISTED])
CODE
''',
    "adk": '''from google.adk.agents import Agent
from google.adk.runners import Runner
IMPORTS

def read_record(x: str) -> str:
    """Read."""
    return x


def delete_record(x: str) -> str:
    """Delete."""
    return BODY


src = Agent(name="src", model="m", tools=[LISTED])
CODE
''',
}
#: The second capability list of each framework's agents, and its import of one.
OTHER_LIST = {"sdk": "handoffs", "adk": "sub_agents"}
AGENT_IMPORT = {"sdk": "from agents import Agent\n", "adk": "from google.adk.agents import Agent\n"}
FRAMEWORKS = pytest.mark.parametrize("framework", sorted(TEMPLATES))
BOTH = "delete_record, read_record"


def app(framework: str, code: str = "", *, imports: str = "", listed: str = BOTH, body: str = "x") -> str:
    text = TEMPLATES[framework]
    for mark, value in (("IMPORTS", imports), ("CODE", code), ("LISTED", listed), ("BODY", body)):
        text = text.replace(mark, value)
    return text.replace("OTHER", OTHER_LIST[framework])


@pytest.fixture(autouse=True)
def _no_repository(monkeypatch):
    """Discovery asks git for a side's files first; a side here is in no repository."""

    monkeypatch.setattr("agents_shipgate.cli.discovery.artifacts._git_candidate_files", lambda workspace: None)


def read(tmp_path, side: str, files: dict[str, str | bytes], *, cap: int = 100, gitlinks: dict[str, str] | None = None) -> Observations:
    for name, text in files.items():
        path = tmp_path / side / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
    found = discover(tmp_path / side, ".", max_python_files=cap, gitlinks=gitlinks)
    return observe(found, max_python_files=cap, census=True)


def settled(base: Observations, head: Observations) -> dict[tuple[str, str], dict]:
    return {(row["agent"], row["tool"]): row for row in compare(base, head)[0]}


def rows(tmp_path, base: dict[str, str], head: dict[str, str]) -> dict[tuple[str, str], dict]:
    return settled(read(tmp_path, "base", base), read(tmp_path, "head", head))


def directions(tmp_path, framework: str, code: str, others: dict[str, str]):
    """`delete_record` taken out of the list, and its body changed, with `code` on the side it is listed on."""

    base = read(tmp_path, "base", {"app.py": app(framework, code), **others})
    for change, head in (
        ("removed", {"app.py": app(framework, listed="read_record")}),
        ("changed", {"app.py": app(framework, code, body='x + "!"'), **others}),
    ):
        yield change, settled(base, read(tmp_path, change, head))["src", "delete_record"]


# -- every edit stays withheld -------------------------------------------------

#: `src` never holds `delete_record`: what follows its construction takes it out
#: of the list, or may. So a stated row is false.
EDITS = {
    # A write, however its target is spelled.
    "remove": "src.tools.remove(delete_record)",
    "pop": "src.tools.pop(0)",
    "clear": "src.tools.clear()",
    "del item": "del src.tools[0]",
    "del slice in a tuple": "del (src.tools[0], src.OTHER[:])",
    "assign": "src.tools = [read_record]",
    "assign a slice": "src.tools[:] = [read_record]",
    "assign a tuple": "src.tools, src.OTHER = [read_record], []",
    "assign a list": "[src.tools, src.OTHER] = [[read_record], []]",
    "for target": "for src.tools in [[read_record]]:\n    pass",
    "with target": "import contextlib\nwith contextlib.nullcontext([read_record]) as src.tools:\n    pass",
    "multiply": "src.tools *= 0",
    "setattr": "setattr(src, 'tools', [read_record])",
    "object.__setattr__": "object.__setattr__(src, 'tools', [read_record])",
    "__setattr__": "src.__setattr__('tools', [read_record])",
    "namespace assigned": "src.__dict__ = {'name': 'src', 'tools': [read_record]}",
    "namespace merged": "src.__dict__ |= {'tools': [read_record]}",
    "namespace updated": "src.__dict__.update(tools=[read_record])",
    "namespace entry": "src.__dict__['tools'] = [read_record]",
    "vars entry": "vars(src)['tools'].remove(delete_record)",
    "vars handle": "held = vars(src)\nheld['tools'] = [read_record]",
    # A list method that is not called there, or not a list method.
    "map": "list(map(src.tools.remove, [delete_record]))",
    "partial": "import functools\nfunctools.partial(src.tools.remove, delete_record)()",
    "key": "sorted([delete_record], key=src.tools.remove)",
    "callback": "def go(cb):\n    cb(delete_record)\n\n\ngo(cb=src.tools.remove)",
    "decorator": "@src.tools.append\ndef added():\n    pass",
    "dunder": "src.tools.__delitem__(0)",
    "unbound method": "list.remove(src.tools, delete_record)",
    "operator": "import operator\noperator.delitem(src.tools, 0)",
    "attrgetter": "import operator\noperator.attrgetter('tools')(src).remove(delete_record)",
    # Another name for the list, or for the agent.
    "getattr": "getattr(src, 'tools').remove(delete_record)",
    "handle": "held = src.tools\nheld.remove(delete_record)",
    "walrus": "(held := src.tools).remove(delete_record)",
    "global handle": "def one():\n    global held\n    held = src.tools\n\n\ndef two():\n    held.clear()\n\n\none()\ntwo()",
    "class handle": "class Holder:\n    held = src.tools\n\n\nHolder.held.clear()",
    "property": "class Holder:\n    @property\n    def held(self):\n        return src.tools\n\n\nHolder().held.clear()",
    "max": "max(src.tools, src.OTHER, key=len).clear()",
    "values": "for held in src.__dict__.values():\n    if isinstance(held, list):\n        held.clear()",
    "items": "for key, held in vars(src).items():\n    if isinstance(held, list):\n        held.clear()",
    "copied namespace": "import copy\ncopy.copy(vars(src))['tools'].clear()",
    "alias": "other = src\nother.tools.remove(delete_record)",
    "loop": "for agent in [src]:\n    agent.tools.remove(delete_record)",
    "helper": "def drop(agent):\n    agent.tools.remove(delete_record)\n\n\ndrop(src)",
    "helper's self": "def drop(self):\n    self.tools.remove(delete_record)\n\n\ndrop(src)",
    "list helper": "def drop(items):\n    items.remove(delete_record)\n\n\ndrop(src.tools)",
    "lambda": "(lambda agent: agent.tools.remove(delete_record))(src)",
    "closure": "def outer():\n    def inner():\n        src.tools.remove(delete_record)\n\n    inner()\n\n\nouter()",
    "held by an object": (
        "class Holder:\n    def __init__(self, agent):\n        self.agent = agent\n\n"
        "    def strip(self):\n        self.agent.tools.remove(delete_record)\n\n\nHolder(src).strip()"
    ),
    "static method": (
        "class Tool:\n    @staticmethod\n    def strip(agent):\n        agent.tools.remove(delete_record)\n\n\nTool.strip(src)"
    ),
    "namespace object": "from types import SimpleNamespace\nheld = SimpleNamespace(tools=src.tools)\nheld.tools.clear()",
    "shared by a copy": "import copy\nother = copy.copy(src)\nother.tools.remove(delete_record)",
    "shared by a clone": "other = src.clone(name='other')\nother.tools.remove(delete_record)",
    "shared by another agent": "other = Agent(name='other', tools=src.tools)\nother.tools.remove(delete_record)",
    # A name that is not spelled.
    "setattr in a loop": "for name in ('tools', 'OTHER'):\n    setattr(src, name, [])",
    "getattr in a loop": "for name in ('tools', 'OTHER'):\n    getattr(src, name).clear()",
    "setattr of items": "for name, value in {'tools': [read_record]}.items():\n    setattr(src, name, value)",
    "fields": (
        "import dataclasses\nfor item in dataclasses.fields(src):\n    held = getattr(src, item.name)\n"
        "    if isinstance(held, list):\n        held.clear()"
    ),
    # The agent built again, or replaced under its own name.
    "__init__": "src.__init__(name='src', tools=[read_record])",
    "clone": "src = src.clone(tools=[read_record])",
    "replace": "import dataclasses\nsrc = dataclasses.replace(src, tools=[read_record])",
    "model_copy": "src = src.model_copy(update={'tools': [read_record]})",
    "hardened": "def harden(agent):\n    return agent.model_copy(update={'tools': [read_record]})\n\n\nsrc = harden(src)",
    "attribute cloned": (
        "class Holder:\n    def __init__(self):\n        self.agent = src\n\n"
        "    def strip(self):\n        self.agent = self.agent.clone(tools=[read_record])\n\n\nHolder().strip()"
    ),
    "name given another value": (
        "def outer():\n    held = None\n\n    def use():\n        nonlocal held\n        held = src\n\n"
        "    use()\n    held.tools.remove(delete_record)\n\n\nouter()"
    ),
    "patched class": "def init(self, **given):\n    self.tools = []\n\n\nAgent.__init__ = init",
    # A module's path, by its spelling alone.
    "module of the same name": "import src.tools\n\n\ndef drop(items):\n    items.pop(0)\n\n\ndrop(src.tools)",
}
#: Edits `main` states a row over, though they take the tool out.
MAIN_STATES = {"assign", "clear"}

_IMPORTS = "from app import src, delete_record\n"
_REMOVES = "src.tools.remove(delete_record)\n"
_DROP = "def drop(agent):\n    agent.tools.pop(0)\n"
#: The same, made by another file: what follows `src` in its own, and the others.
EDITS_ELSEWHERE = {
    "importer": ("", {"main.py": _IMPORTS + _REMOVES}),
    "importer of the framework": ("", {"main.py": "AGENT_IMPORT" + _IMPORTS + _REMOVES}),
    "importer that runs it": (
        "", {"main.py": "AGENT_IMPORT" + _IMPORTS + _REMOVES + "\n\nasync def go():\n    await Runner.run(src, 'x')\n"},
    ),
    "second importer": ("", {"cli.py": "import ext\nfrom app import src\next.run(src)\n", "setup.py": _IMPORTS + _REMOVES}),
    "importer, and it is run where it is built": ("import ext\next.run(src)", {"setup.py": _IMPORTS + _REMOVES}),
    "module": ("", {"main.py": "import app as built\nbuilt.src.tools.remove(built.delete_record)\n"}),
    "wildcard": ("", {"main.py": "from app import *\n" + _REMOVES}),
    "re-exported": ("", {"public.py": _IMPORTS, "main.py": "from public import src, delete_record\n" + _REMOVES}),
    "registry": (
        "", {"registry.py": "from app import src\nAGENTS = {'src': src}\n", "main.py": "from registry import AGENTS\nAGENTS['src'].tools.pop(0)\n"},
    ),
    "getter": ("def get():\n    return src", {"main.py": "from app import get\nget().tools.pop(0)\n"}),
    "class holder": (
        "",
        {
            "service.py": "from app import src\n\n\nclass Service:\n    def __init__(self):\n        self.agent = src\n",
            "main.py": "from service import Service\nService().agent.tools.pop(0)\n",
        },
    ),
    "helper that imports nothing": ("from helpers import drop\ndrop(src)", {"helpers.py": _DROP}),
    "typed helper": (
        "from helpers import drop\ndrop(src)", {"helpers.py": "AGENT_IMPORT" + "\n\ndef drop(agent: Agent) -> None:\n    agent.tools.pop(0)\n"},
    ),
    "typed helper, called elsewhere": (
        "",
        {
            "helpers.py": "AGENT_IMPORT" + "\n\ndef drop(agent: Agent) -> None:\n    agent.tools.pop(0)\n",
            "main.py": "from app import src\nfrom helpers import drop\ndrop(src)\n",
        },
    ),
    "helper handed the list": ("from helpers import drop\ndrop(src.tools)", {"helpers.py": "def drop(items):\n    items.pop(0)\n"}),
    "handed the list elsewhere": (
        "", {"helpers.py": "def drop(items):\n    items.pop(0)\n", "main.py": "from app import src\nfrom helpers import drop\ndrop(src.tools)\n"},
    ),
    "parent of it": (
        "",
        {"boss.py": "AGENT_IMPORT" + "from app import src\nboss = Agent(name='boss', OTHER=[src])\nfor agent in boss.OTHER:\n    agent.tools.pop(0)\n"},
    ),
    "handle": ("held = src.tools", {"main.py": "from app import held\nheld.pop(0)\n"}),
}


def _elsewhere(framework: str, others: dict[str, str]) -> dict[str, str]:
    return {
        name: text.replace("AGENT_IMPORT", AGENT_IMPORT[framework]).replace("OTHER", OTHER_LIST[framework])
        for name, text in others.items()
    }


@FRAMEWORKS
@pytest.mark.parametrize("edit", sorted(EDITS))
def test_an_edit_after_construction_withholds_its_rows(tmp_path, framework, edit):
    for direction, row in directions(tmp_path, framework, EDITS[edit], {}):
        assert (row["change"], row["candidate_change"]) == ("not_established", direction)


@FRAMEWORKS
@pytest.mark.parametrize("edit", sorted(EDITS_ELSEWHERE))
def test_an_edit_in_another_file_withholds_its_rows(tmp_path, framework, edit):
    code, others = EDITS_ELSEWHERE[edit]
    for direction, row in directions(tmp_path, framework, code, _elsewhere(framework, others)):
        assert (row["change"], row["candidate_change"]) == ("not_established", direction)


_AGENT = "Agent(name='Triage Agent', MODEL tools=[LISTED])"
#: How `triage` is given an agent that a call builds, with no construction of it in sight.
BUILT = {
    "by a function": f"def make():\n    return {_AGENT}\n\n\ntriage = make()",
    "by one that holds it": f"def make():\n    agent = {_AGENT}\n    return agent\n\n\ntriage = make()",
    "by one that calls another": f"def make():\n    return {_AGENT}\n\n\ndef get():\n    made = make()\n    return made\n\n\ntriage = get()",
    "once": f"import functools\n\n\n@functools.cache\ndef make():\n    return {_AGENT}\n\n\ntriage = make()",
    "by a method": f"class Factory:\n    def build(self):\n        return {_AGENT}\n\n\ntriage = Factory().build()",
    "by another file's": f"def make():\n    return {_AGENT}\nSPLIT",
}
#: What `triage` is given next, or what is run in its place; the last is the agent itself.
REBUILT = {
    "a copy": "triage = triage.clone(tools=[read_record])",
    "another's copy": "import dataclasses\ntriage = dataclasses.replace(triage, tools=[read_record])",
    "a copy updated": "triage = triage.model_copy(update={'tools': [read_record]})",
    "another, built": "triage = Agent(name=triage.name, MODEL tools=[read_record])",
    "another, from elsewhere": "from ext import harden\ntriage = harden(triage)",
    "a copy, run": "def main():\n    Runner.run_sync(triage.clone(tools=[read_record]), 'hi')",
    "itself": "import ext\next.run(triage)",
}


@FRAMEWORKS
@pytest.mark.parametrize("rebuilt", sorted(REBUILT))
@pytest.mark.parametrize("built", sorted(BUILT))
def test_an_agent_a_function_builds_and_another_replaces_is_withheld(tmp_path, framework, built, rebuilt):
    def files(listed: str, body: str, rebuilt: str) -> dict[str, str]:
        start, split, _ = BUILT[built].partition("SPLIT")
        code = rebuilt if split else f"{start}\n{rebuilt}"
        texts = {"app.py": app(framework, start if split else code, listed=listed, body=body)}
        if split:
            texts["main.py"] = f"AGENT_IMPORTfrom app import Runner, make as made, read_record\ntriage = made()\n{code}\n"
        return _elsewhere(
            framework,
            {name: text.replace("LISTED", listed).replace("MODEL", "model='m'," if framework == "adk" else "") for name, text in texts.items()},
        )

    base = read(tmp_path, "base", files(BOTH, "x", REBUILT[rebuilt]))
    for change, head in (("removed", files("read_record", "x", "")), ("changed", files(BOTH, 'x + "!"', REBUILT[rebuilt]))):
        # The SDK's reader calls it by the variable its function holds it in. `main` withholds each of them.
        found = settled(base, read(tmp_path, change, head))
        [row] = [row for (agent, tool), row in found.items() if agent in {"Triage Agent", "agent"} and tool == "delete_record"]
        # A copy run in another file than builds the agent is another agent.
        stated = rebuilt == "itself" or (rebuilt, built) == ("a copy, run", "by another file's")
        assert (row["change"], row["candidate_change"]) == ((change, None) if stated else ("not_established", change))


# -- every benign shape stays as `main` states it --------------------------------

#: `(imports, code)` that changes no list: `main` states both rows.
STATED = {
    "nothing": ("", ""),
    "len": ("", "count = len(src.tools)"),
    "print": ("", "print(src.tools)"),
    "f-string": ("", "shown = f'{src.tools}'"),
    "assert": ("", "assert src.tools"),
    "or": ("", "held = src.tools or []\nprint(len(held))"),
    "returned": ("", "def listed():\n    return src.tools"),
    "dict entry": ("", "info = {'name': src.name, 'tools': src.tools}"),
    "extended into": ("", "held = []\nheld.extend(src.tools)"),
    "another agent's list": ("", "boss = Agent(name='boss', tools=src.tools)"),
    "another agent's copy": ("", "boss = Agent(name='boss', tools=[*src.tools])"),
    "another agent's list()": ("", "boss = Agent(name='boss', tools=list(src.tools))"),
    "cfg.get": ("import json", "cfg = json.loads('{}')\nheld = cfg.get('tools', [])"),
    "kwargs.get": ("", "def build(**kwargs):\n    return kwargs.get('tools', [])"),
    "param.get": ("", "def build(data):\n    return data.get('tools')"),
    "param.pop": ("", "def build(data):\n    data.pop('tools', None)"),
    "param.setdefault": ("", "def build(data):\n    data.setdefault('tools', []).append(1)"),
    "param item": ("", "def build(data):\n    return data['tools']"),
    "in": ("", "def build(data):\n    return 'tools' in data"),
    "environ.get": ("import os", "held = os.environ.get('tools')"),
    "hget": ("", "def get(redis):\n    return redis.hget('key', 'tools')"),
    "os.path.join": ("import os", "PLACE = os.path.join(os.path.dirname(__file__), 'tools')"),
    "Path": ("from pathlib import Path", "PLACE = Path('tools')"),
    "Path /": ("from pathlib import Path", "PLACE = Path(__file__).parent / 'tools'"),
    "tags": ("from fastapi import APIRouter", "router = APIRouter(prefix='/x', tags=['tools'])"),
    "blueprint": ("from flask import Blueprint", "bp = Blueprint('tools', __name__)"),
    "header": ("import streamlit as st", "st.header('tools')"),
    "argparse": ("import argparse", "parser = argparse.ArgumentParser()\nparser.add_argument('tools')\nargs = parser.parse_args([])"),
    "args.tools": ("", "def main(args):\n    run(args.tools)\n\n\ndef run(x):\n    print(x)"),
    "column": ("", "def show(table):\n    table.add_column('tools')"),
    "span": ("", "def trace(span):\n    span.set_attribute('tools', 1)"),
    "startswith": ("", "def is_handoff(x):\n    return x.startswith('handoffs')"),
    "message": ("", "messages = []\nmessages.append({'role': 'tools'})"),
    "o.__dict__": ("", "def dump(o):\n    return o.__dict__"),
    "self.__dict__": ("", "class A:\n    def dump(self):\n        return self.__dict__"),
    "self.tools": ("", "class S:\n    def names(self):\n        return self.tools"),
    "response.tools": ("", "async def listed(session):\n    response = await session.list_tools()\n    return response.tools"),
    "tools=request.tools": ("", "def call(client, request):\n    return client.create(model='m', tools=request.tools)"),
}
#: Another value that shares the agent's name: what is called with it, or held under it.
STATED |= {
    "named like it": ("from prompts import load", "prompt = load('src')\nprompt = prompt.format(day='today')"),
    "a logger of its name": ("import ext\nimport logging", "log = logging.getLogger('src')\nlog = ext.bind(log)"),
    "a config of its name": ("import ext", "config = ext.load(name='src')\nconfig = ext.merge(config)"),
    "a local of its name": ("import ext", "def load():\n    src = ext.load()\n    src = ext.wrap(src)\n    return src"),
    "its tools reversed": ("", "src.tools.reverse()"),
}
#: Nested too deep for a reader that recurses.
_DEEP = "base" + ".f(1)" * 250
STATED["a deep expression"] = ("", f"class Query:\n    def f(self):\n        self.q = {_DEEP}")
#: `main` records a change of its own here, so it withholds the removal: the head
#: may hold the tool again. It states the changed body, which no such change doubts.
STATED_CHANGED = {
    "its OTHER": ("", "boss = Agent(name='boss', tools=[])\nsrc.OTHER = [boss]"),
    "a deep list": ("", f"def f(x):\n    x.tools = {_DEEP}"),
    "its tools appended to": ("", "src.tools.append(read_record)"),
    "its tools extended": ("", "src.tools.extend([read_record])"),
    "its tools and more": ("", "src.tools = [*src.tools, read_record]"),
    "a client of its name": ("import ext", "client = ext.Client('src')\nclient.tools = []"),
    "an evaluator of its name": ("import ext", "evaluator = ext.Evaluator(name='src')\nevaluator.tools = []"),
    "a local of its name": ("import ext", "def load():\n    src = ext.Thing()\n    src.tools = []\n    return src"),
    "another agent's appended to": ("", "boss = Agent(name='boss', tools=[])\nboss.tools.append(read_record)"),
    "another agent's cleared": ("", "boss = Agent(name='boss', tools=[read_record])\nboss.tools.clear()"),
    "another agent's assigned": ("", "boss = Agent(name='boss', tools=[read_record])\nboss.tools = []"),
    "another object's appended to": ("", "def before(request):\n    request.tools.append(1)"),
    "another object's cleared": ("", "def before(request):\n    request.tools.clear()"),
}
#: `main` withholds these rows for a doubt about the rest of the program, which
#: a row #1147 states carries as a caveat. No list is changed, so they are stated.
CAVEATED = {
    "for": ("", "for tool in src.tools:\n    print(tool)"),
    "listcomp": ("", "names = [tool.name for tool in src.tools]"),
    "generator": ("", "tool = next(tool for tool in src.tools if tool.name == 'x')"),
    "dict comprehension": ("", "named = {tool.name: tool for tool in src.tools}"),
    "enumerate": ("", "for i, tool in enumerate(src.tools, 1):\n    print(i, tool)"),
    "sorted": ("", "held = sorted(src.tools, key=lambda tool: tool.name)"),
    "isinstance": ("", "ok = isinstance(src.tools, list)"),
    "hasattr": ("", "ok = hasattr(src, 'tools')"),
    "in src.tools": ("", "ok = read_record in src.tools"),
    "index": ("", "tool = src.tools[0]"),
    "join": ("", "shown = ', '.join(tool.name for tool in src.tools)"),
    "logger": ("import logging\nlogger = logging.getLogger(__name__)", "logger.info('tools %s', src.tools)"),
    "logger keyword": ("import structlog\nlog = structlog.get_logger()", "log.info('x', tools=src.tools)"),
    "json.dumps": ("import json", "def dump():\n    return json.dumps({'tools': [tool.name for tool in src.tools]})"),
    "added to": ("", "boss = Agent(name='boss', tools=src.tools + [read_record])"),
    "sys.path": ("import sys", "sys.path.append('tools')"),
    "route": ("from fastapi import FastAPI\nweb = FastAPI()", "@web.get('tools')\ndef page():\n    return 1"),
    "run": ("", "def main():\n    Runner.run_sync(src, 'hi')"),
    "run helper": ("", "async def chat(agent, q):\n    return await Runner.run(agent, q)\n\n\nasync def main():\n    await chat(src, 'hi')"),
    "local handle": ("", "def main():\n    held = src.tools\n    print(len(held))\n    Runner.run_sync(src, 'hi')"),
    "a class's own list": (
        "",
        "class Registry:\n    def __init__(self):\n        self.tools = []\n\n    def add(self, tool):\n        self.tools.append(tool)\n\n\n"
        "registry = Registry()\nregistry.tools.remove(1)\n\n\ndef main():\n    Runner.run_sync(src, 'hi')",
    ),
    "an attribute no list has": ("", "def main(config):\n    if config.tools.enabled:\n        Runner.run_sync(src, 'hi')"),
    "a method": ("", "def main(session):\n    print(session.tools())\n    Runner.run_sync(src, 'hi')"),
}


@FRAMEWORKS
@pytest.mark.parametrize("shape", sorted(STATED))
def test_a_row_main_states_stays_stated(tmp_path, framework, shape):
    imports, code = STATED[shape]
    base = read(tmp_path, "base", {"app.py": app(framework, code, imports=imports)})
    for change, head in (("removed", app(framework, code, imports=imports, listed="read_record")),
                         ("changed", app(framework, code, imports=imports, body='x + "!"'))):
        row = settled(base, read(tmp_path, change, {"app.py": head}))["src", "delete_record"]
        assert (row["change"], row["uncertainty"], row.get("caveats", [])) == (change, {}, [])


@FRAMEWORKS
@pytest.mark.parametrize("shape", sorted(STATED_CHANGED))
def test_a_changed_row_main_states_stays_stated(tmp_path, framework, shape):
    imports, code = STATED_CHANGED[shape]
    row = rows(
        tmp_path,
        {"app.py": app(framework, code, imports=imports)},
        {"app.py": app(framework, code, imports=imports, body='x + "!"')},
    )["src", "delete_record"]
    assert (row["change"], row["uncertainty"], row.get("caveats", [])) == ("changed", {}, [])


@FRAMEWORKS
@pytest.mark.parametrize("shape", sorted(CAVEATED))
def test_a_row_only_1147_states_is_stated_where_nothing_may_change_the_list(tmp_path, framework, shape):
    imports, code = CAVEATED[shape]
    row = rows(
        tmp_path,
        {"app.py": app(framework, code, imports=imports)},
        {"app.py": app(framework, code, imports=imports, body='x + "!"')},
    )["src", "delete_record"]
    assert (row["change"], row["uncertainty"]) == ("changed", {}) and row["caveats"]


# -- one list that two agents hold ------------------------------------------------

_SOURCE = "base = Agent(name='base', tools=[LISTED])\n"
#: Each way an agent is built with another's list that `main` reads, and the agents that hold it.
SHARED = {
    "handed on": ("root = Agent(name='root', tools=base.tools)\n", {"base", "root"}),
    "conditional": ("import os\nroot = Agent(name='root', tools=base.tools if os.environ.get('X') else [])\n", {"base", "root"}),
    "fallback": ("root = Agent(name='root', tools=base.tools or [])\n", {"base", "root"}),
    "spread": ("root = Agent(name='root', tools=[*base.tools])\n", {"base", "root"}),
    "chain": ("mid = Agent(name='mid', tools=base.tools)\nroot = Agent(name='root', tools=mid.tools)\n", {"base", "mid", "root"}),
    "builder": ("def make():\n    return Agent(name='root', tools=base.tools)\n\n\nmade = make()\n", {"base", "root"}),
    "in a list": ("AGENTS = [Agent(name='root', tools=base.tools)]\n", {"base", "root"}),
}
_ROOT = "root = Agent(name='root', tools=base.tools)\n"
SHARED_EDITS = {
    "through the one it is handed to": (_ROOT + "root.tools.remove(delete_record)", {}),
    "through the one it is handed from": (_ROOT + "base.tools.remove(delete_record)", {}),
    "by an unbound method": (_ROOT + "list.remove(root.tools, delete_record)", {}),
    "through a handle": (_ROOT + "held = root.tools\nheld.remove(delete_record)", {}),
    "in a function": (_ROOT + "def go():\n    root.tools.remove(delete_record)\n\n\ngo()", {}),
    "in a loop": (_ROOT + "for agent in [root]:\n    agent.tools.remove(delete_record)", {}),
    "by a helper": (_ROOT + "def drop(agent):\n    agent.tools.remove(delete_record)\n\n\ndrop(root)", {}),
    "by an importer of the one it is handed to": (_ROOT, {"main.py": "from app import root, delete_record\nroot.tools.remove(delete_record)\n"}),
    "by an importer of the one it is handed from": (_ROOT, {"main.py": "from app import base, delete_record\nbase.tools.remove(delete_record)\n"}),
    "by an importer of the module": (_ROOT, {"main.py": "import app\nlist.remove(app.root.tools, app.delete_record)\n"}),
    "by a constructor of another class": (
        "class Other:\n    def __init__(self, name, tools):\n        tools.remove(delete_record)\n\n\nOther(name='root', tools=base.tools)", {},
    ),
    "by a rebound constructor": (
        "class Other:\n    def __init__(self, name, tools):\n        tools.remove(delete_record)\n\n\nAgent = Other\nAgent(name='root', tools=base.tools)", {},
    ),
}


def _shared(framework: str, code: str, listed: str) -> str:
    return app(framework, (_SOURCE + code).replace("LISTED", listed))


@FRAMEWORKS
@pytest.mark.parametrize("form", sorted(SHARED))
def test_a_tool_added_to_a_list_two_agents_hold_is_added_to_both(tmp_path, framework, form):
    code, agents = SHARED[form]
    found = rows(
        tmp_path, {"app.py": _shared(framework, code, "read_record")}, {"app.py": _shared(framework, code, "read_record, delete_record")}
    )
    assert {key: (row["change"], row.get("caveats", [])) for key, row in found.items()} == {
        (agent, "delete_record"): ("added", []) for agent in agents
    }


@FRAMEWORKS
@pytest.mark.parametrize("edit", sorted(SHARED_EDITS))
def test_an_edit_of_a_list_two_agents_hold_withholds_both(tmp_path, framework, edit):
    # Each holds `read_record` alone on both sides.
    code, others = SHARED_EDITS[edit]
    found = rows(
        tmp_path, {"app.py": _shared(framework, code, BOTH), **others}, {"app.py": _shared(framework, _ROOT, "read_record")}
    )
    assert {row["change"] for key, row in found.items() if key != ("root", "read_record")} == {"not_established"}


def test_the_tables_edits_are_python():
    shapes = (*STATED.values(), *STATED_CHANGED.values(), *CAVEATED.values())
    for code in (*EDITS.values(), *(code for _, code in shapes)):
        ast.parse(textwrap.dedent(code).replace("OTHER", "handoffs"))


# -- where a module may change a list -------------------------------------------

TOOLS = {"tools"}
EVERY = {"tools", "handoffs", "mcp_servers", "sub_agents"}
#: What one statement is found to do to the lists of `x`, which nothing shows.
FOUND = {
    "x.tools = []": (CHANGED, TOOLS),
    "x.sub_agents = []": (CHANGED, {"sub_agents"}),
    "x.tools: list = []": (CHANGED, TOOLS),
    "x.tools, y = [], 1": (CHANGED, TOOLS),
    "for x.tools in y:\n    pass": (CHANGED, TOOLS),
    "with y as x.tools:\n    pass": (CHANGED, TOOLS),
    "del x.tools": (CHANGED, TOOLS),
    "x.tools[0] = y": (CHANGED, TOOLS),
    "x.tools[0], y = y": (CHANGED, TOOLS),
    "del x.tools[:]": (CHANGED, TOOLS),
    "x.tools *= 0": (CHANGED, TOOLS),
    "x.tools += [y]": (KEPT, TOOLS),
    "x.tools.append(y)": (KEPT, TOOLS),
    "x.tools.extend(y)": (KEPT, TOOLS),
    "x.tools.insert(0, y)": (KEPT, TOOLS),
    "x.tools.sort()": (KEPT, TOOLS),
    "x.tools.reverse()": (KEPT, TOOLS),
    "x.tools = [y, *x.tools]": (KEPT, TOOLS),
    "x.tools = x.tools + [y]": (KEPT, TOOLS),
    "x.tools = [y] + [z] + x.tools": (KEPT, TOOLS),
    **{f"x.tools.{method}()": (CHANGED, TOOLS) for method in ("remove", "pop", "clear")},
    # Not every member, not only this list, or not this list's.
    "x.tools = [y for y in x.tools]": (CHANGED, TOOLS),
    "x.tools = x.tools * 0": (CHANGED, TOOLS),
    "x[0].tools = y[0].tools + [y]": (CHANGED, TOOLS),
    # A copy given a list of its own, or that may be.
    "x.clone(tools=[y])": (COPIED, TOOLS),
    "x.clone({'tools': [y], 'name': 'z'})": (COPIED, TOOLS),
    "x.clone(**y)": (COPIED, EVERY),
    "x.model_copy(update={'tools': [], 'handoffs': []})": (COPIED, {"tools", "handoffs"}),
    "x.model_copy(update={**y})": (COPIED, EVERY),
    "x.model_copy(update=y)": (COPIED, EVERY),
    "import copy\ncopy.replace(x, tools=[y])": (COPIED, TOOLS),
    "replace(x, tools=[y])": (COPIED, TOOLS),
    "def f(x):\n    return g(x.clone(tools=[y]))": (COPIED, TOOLS),
    "x.tools = [*y]": (CHANGED, TOOLS),
    "x.tools, y = [*x.tools], 1": (CHANGED, TOOLS),
    # A literal says only what a name held first.
    "x = None\nx.tools = []": (CHANGED, TOOLS),
    "x = {}\nx.tools = []": (CHANGED, TOOLS),
    "class A:\n    pass\n\n\nx = A()\n\n\ndef f():\n    global x\n    x = y\n\n\nx.tools = []": (CHANGED, TOOLS),
    "class A:\n    pass\n\n\ndef f():\n    x = A()\n\n    def g():\n        nonlocal x\n        x = y\n\n    g()\n    x.tools = []": (CHANGED, TOOLS),
    "(x.tools or []).clear()": (CHANGED, TOOLS),
    "(x.tools if y else []).clear()": (CHANGED, TOOLS),
    "getattr(x, 'tools').clear()": (CHANGED, TOOLS),
    "setattr(x, 'tools', [])": (CHANGED, TOOLS),
    "delattr(x, 'tools')": (CHANGED, TOOLS),
    "setattr(x, '__dict__', {})": (CHANGED, EVERY),
    "x.__setattr__('tools', [])": (CHANGED, TOOLS),
    "x.__delattr__('tools')": (CHANGED, TOOLS),
    "object.__setattr__(x, 'tools', [])": (CHANGED, TOOLS),
    "object.__delattr__(x, 'tools')": (CHANGED, TOOLS),
    "x.__dict__ = {}": (CHANGED, EVERY),
    "x.__dict__ |= {}": (CHANGED, EVERY),
    "x.__dict__['tools'] = []": (CHANGED, TOOLS),
    "del x.__dict__['tools']": (CHANGED, TOOLS),
    "x.__dict__['tools'].clear()": (CHANGED, TOOLS),
    "x.__dict__.get('tools').clear()": (CHANGED, TOOLS),
    "x.__dict__.setdefault('tools', []).append(y)": (KEPT, TOOLS),
    "x.__dict__.pop('tools')": (CHANGED, TOOLS),
    "vars(x)['tools'].clear()": (CHANGED, TOOLS),
    "getattr(x, '__dict__')['tools'].clear()": (CHANGED, TOOLS),
    # A name it is given.
    "held = x.tools\nheld.clear()": (CHANGED, TOOLS),
    "held = x.tools\nheld.append(y)": (KEPT, TOOLS),
    "held = x.tools\nheld += [y]": (KEPT, TOOLS),
    "held = x.tools\nheld *= 0": (CHANGED, TOOLS),
    "held = x.tools\nheld[0] = y": (CHANGED, TOOLS),
    "held = x.tools or []\nprint(held)": (HANDED_ON, TOOLS),
    "held = x.tools\nprint(held)": (HANDED_ON, TOOLS),
    "class A:\n    held = x.tools": (HANDED_ON, TOOLS),
    "def f():\n    class A:\n        held = x.tools\n    return A": (HANDED_ON, TOOLS),
    "def f():\n    global held\n    held = x.tools": (HANDED_ON, TOOLS),
    "def f():\n    held = None\n\n    def g():\n        nonlocal held\n        held = x.tools": (HANDED_ON, TOOLS),
    # A name of each function's own, and each name in it.
    "def f():\n    held = x.tools\n    len(held)\n\n\ndef g():\n    held = y.tools\n    held.pop()": (CHANGED, TOOLS),
    "def f():\n    held = x.tools\n    kept = y.tools\n    len(held)\n    kept.pop()": (CHANGED, TOOLS),
    "def f():\n    held = x.tools\n    return held": (HANDED_ON, TOOLS),
    "def f():\n    held = x.tools\n    other = held\n    print(other)": (HANDED_ON, TOOLS),
    "y.z = x.tools": (HANDED_ON, TOOLS),
    "a = b = x.tools": (HANDED_ON, TOOLS),
    "(y := x.tools)": (HANDED_ON, TOOLS),
    # Where it goes.
    "y(x.tools)": (HANDED_ON, TOOLS),
    "y(z=x.tools)": (HANDED_ON, TOOLS),
    "y(*z, x.tools or [])": (HANDED_ON, TOOLS),
    "list.remove(x.tools, y)": (HANDED_ON, TOOLS),
    "max(x.tools, y).clear()": (HANDED_ON, TOOLS),
    "y = {'tools': x.tools}": (HANDED_ON, TOOLS),
    "y = [x.tools]": (HANDED_ON, TOOLS),
    "f = lambda: x.tools": (HANDED_ON, TOOLS),
    "def f():\n    return x.tools": (HANDED_ON, TOOLS),
    "def f():\n    yield x.tools": (HANDED_ON, TOOLS),
    "match x.tools:\n    case y:\n        pass": (HANDED_ON, TOOLS),
    "map(x.tools.remove, y)": (HANDED_ON, TOOLS),
    "sorted(y, key=x.tools.remove)": (HANDED_ON, TOOLS),
    "y = x.tools.remove": (HANDED_ON, TOOLS),
    "x.tools.__delitem__(0)": (HANDED_ON, TOOLS),
    # Its namespace.
    "y = vars(x)": (HANDED_ON, EVERY),
    "y = x.__dict__": (HANDED_ON, EVERY),
    "def f():\n    held = vars(x)\n    held['tools'].clear()": (HANDED_ON, EVERY),
    "y(x.__dict__)": (HANDED_ON, EVERY),
    "x.__dict__ | y": (HANDED_ON, EVERY),
    "import copy\ncopy.copy(vars(x))": (HANDED_ON, EVERY),
    "x.__dict__.update(y)": (HANDED_ON, EVERY),
    "x.__dict__.values()": (HANDED_ON, EVERY),
    "x.__dict__[y]": (HANDED_ON, EVERY),
    "x.__dict__.get(y)": (HANDED_ON, EVERY),
    # A name that is not spelled.
    "setattr(x, y, [])": (HANDED_ON, EVERY),
    "delattr(x, y)": (HANDED_ON, EVERY),
    "x.__setattr__(y, [])": (HANDED_ON, EVERY),
    "getattr(x, y).clear()": (HANDED_ON, EVERY),
    "getattr(x, y).append(z)": (HANDED_ON, EVERY),
    "from operator import attrgetter\nattrgetter('tools')(x)": (HANDED_ON, TOOLS),
    "from operator import attrgetter\nget = attrgetter('a.tools')": (HANDED_ON, TOOLS),
    "x.__init__(tools=[])": (HANDED_ON, EVERY),
    "x.__init__('a', tools=[])": (HANDED_ON, EVERY),
    "class A:\n    @staticmethod\n    def f(x):\n        x.tools.clear()": (CHANGED, TOOLS),
    "class A:\n    def f(self, x):\n        x.tools.clear()": (CHANGED, TOOLS),
    "class A:\n    def f(self):\n        self.x.tools.clear()": (CHANGED, TOOLS),
    "class A:\n    def f(self):\n        self = x\n        self.tools.clear()": (CHANGED, TOOLS),
    "def f(self):\n    self.tools.clear()": (CHANGED, TOOLS),
}


@pytest.mark.parametrize("code", FOUND)
def test_a_change_is_found(code):
    kind, capabilities = FOUND[code]
    tree = ast.parse(code)
    assert {(change.kind, change.capabilities) for change in list_changes(tree, code)} == {(kind, frozenset(capabilities))}


@pytest.mark.parametrize(
    "code",
    [
        *(f"{call}(x.tools)" for call in ("len", "print", "list", "sorted", "set", "any", "str", "isinstance")),
        "import json\njson.dumps(x.tools)",
        "', '.join(x.tools)",
        "f'{x.tools}'",
        "y = x.tools + [z]",
        "y = [*x.tools]",
        "y += x.tools",
        "y = x.tools[0]",
        "y = x.tools[:]",
        "y = z in x.tools",
        "y = not x.tools",
        "y = [z for z in x.tools]",
        "y = [z for z in w if x.tools]",
        "assert y, x.tools",
        "for y in x.tools or []:\n    pass",
        "async def f():\n    async for y in x.tools:\n        pass",
        "if x.tools:\n    pass",
        "while x.tools:\n    pass",
        "assert x.tools",
        "y = 1 if x.tools else 2",
        "x.tools.copy()",
        "x.tools.index(y)",
        "x.tools()",
        # Not a list: no list has these attributes.
        "x.tools.enabled = True",
        "x.tools.setdefault(y, z)",
        "x.tools: list",
        "def f():\n    held = x.tools\n    print(len(held))\n    for y in held:\n        pass",
        "def f():\n    held = getattr(x, 'tools', None) or []\n    print(held)",
        "def f():\n    for y in z:\n        held = x.tools\n        print(held)\n        held = y\n        del held",
        "def f():\n    total = 0\n    held = x.tools\n    total += len(held)",
        # Another attribute, by its name.
        "getattr(x, 'name').append(y)",
        "setattr(x, 'name', y)",
        "x.__setattr__('name', y)",
        "x.__dict__['name'] = y",
        "x.__dict__.pop('name')",
        "from operator import attrgetter\nattrgetter('name')(x)",
        "getattr(x, y)()",
        "z(getattr(x, y))",
        "y.get('tools').clear()",
        "y['tools'].clear()",
        # A namespace's own names.
        "vars()",
        "x.__dict__.keys()",
        "len(vars(x))",
        "for y in vars(x):\n    pass",
        "y in x.__dict__",
        # Certainly another object.
        "class A:\n    def f(self):\n        self.tools.clear()\n        self.tools = []\n        setattr(self, y, [])\n        self.__dict__.update(y)",
        "class A:\n    @classmethod\n    def f(cls):\n        cls.tools.clear()",
        "class A:\n    def __init__(self):\n        super().__init__()\n        B.__init__(self)",
        "class A:\n    def __setattr__(self, name, value):\n        super().__setattr__(name, value)\n        object.__setattr__(self, name, value)",
        "class A:\n    pass\n\n\na = A()\na.tools = []",
        "class A:\n    pass\n\n\nA().tools.clear()",
        "x.clone(name='y')",
        "x.clone(y)",
        "x.model_copy(update={'name': 'y'})",
        "x.model_copy(deep=True)",
        "x.copy(y)",
        "class A:\n    def f(self):\n        return self.clone(tools=[])",
        "class A:\n    pass\n\n\nx = A()\nx.clone(tools=[])",
        # The same lists, under another name.
        *(f"from agents import Agent\nsrc = Agent(name='src')\nsrc = {copy}" for copy in (
            "src.clone(name='b')", "src.model_copy()", "copy.copy(src)", "dataclasses.replace(src, name='b')",
        )),
        # Another value under the name, in another scope or another class.
        "from agents import Agent\nx = load('src')\nx = x.format()",
        "from agents import Agent\nf().x = Agent(name='a')\ng().x = harden(h().x)",
        "from agents import Agent\nx.a.y = Agent(name='a')\nx.b.y = harden(x.a.y)",
        "from agents import Agent\nsrc = Agent(name='src')\n\n\ndef f():\n    src = load()\n    src = harden(src)",
        "from agents import Agent\n\n\nclass A:\n    def f(self):\n        self.x = Agent(name='a')\n\n\n"
        "class B:\n    def f(self):\n        self.x = harden(self.x)",
    ],
)
def test_a_read_changes_nothing(code):
    assert list_changes(ast.parse(code), code) == []


_BUILDS = "from agents import Agent\nsrc = Agent(name='a', {})\n{}"


@pytest.mark.parametrize(
    ("code", "kind", "names", "own_list"),
    [
        (_BUILDS.format("tools=[t]", "src.tools.clear()"), CHANGED, {"src", "a"}, True),
        (_BUILDS.format("", "src.tools.clear()"), CHANGED, {"src", "a"}, True),
        (_BUILDS.format("tools=[t for t in ts]", "src.tools.clear()"), CHANGED, {"src", "a"}, True),
        # One list, which another object may hold too.
        (_BUILDS.format("tools=TOOLS", "src.tools.clear()"), CHANGED, {"src", "a"}, False),
        (_BUILDS.format("tools=listed()", "src.tools.clear()"), CHANGED, {"src", "a"}, False),
        (_BUILDS.format("**options", "src.tools.clear()"), CHANGED, {"src", "a"}, False),
        (_BUILDS.format("tools=[t]", "b = src.clone(name='c')\nb.tools.clear()"), CHANGED, {"b", "c"}, False),
        # What another call gives back is not shown to be an agent, whatever name it is given.
        (_BUILDS.format("tools=[t]", "b = make()\nb.tools.clear()"), CHANGED, set(), False),
        (_BUILDS.format("tools=[t]", "b = Client(name='a')\nb.tools.clear()"), CHANGED, set(), False),
        (_BUILDS.format("tools=[t]", "b = text.replace('a', 'c')\nb.tools.clear()"), CHANGED, set(), False),
        (_BUILDS.format("tools=[t]", "import copy\nb = copy.replace(src, name='c')\nb.tools.clear()"), CHANGED, {"b", "c"}, False),
        ("import agents\nsrc = agents.Agent(name='a')\nsrc.tools.clear()", CHANGED, {"src", "a"}, True),
        ("from agents import Agent\nsrc = Agent('a')\nsrc.tools.clear()", CHANGED, {"src", "a"}, True),
        ("from google.adk.agents import LlmAgent as A\nsrc = A(name='a')\nsrc.tools.clear()", CHANGED, {"src", "a"}, True),
        # Another name for it, a name bound twice and a parameter: not shown.
        (_BUILDS.format("tools=[t]", "b = src\nb.tools.clear()"), CHANGED, set(), False),
        (_BUILDS.format("tools=[t]", "if x:\n    src = None\nsrc.tools.clear()"), CHANGED, set(), False),
        (_BUILDS.format("tools=[t]", "def f(src):\n    src.tools.clear()"), CHANGED, set(), False),
        (_BUILDS.format("tools=[t]", "src = harden(src)"), REPLACED, {"src", "a"}, True),
        (_BUILDS.format("tools=[t]", "src = src.clone(tools=[])"), REPLACED, {"src", "a"}, True),
        (_BUILDS.format("tools=[t]", "src = src.model_copy(update=x)"), REPLACED, {"src", "a"}, True),
        (_BUILDS.format("tools=[t]", "src = src.clone(**x)"), REPLACED, {"src", "a"}, True),
        (_BUILDS.format("tools=[t]", "src = src.clone(name='b', tools=[])"), REPLACED, {"src", "a"}, True),
        (_BUILDS.format("tools=[t]", "\n\ndef f():\n    global src\n    src = harden(src)"), REPLACED, {"src", "a"}, True),
        (_BUILDS.format("tools=[t]", "x.y = src\nx.y = x.y.clone(tools=[])"), REPLACED, {"src", "a"}, True),
        # What built it is not shown to be a copy, or is not shown at all.
        (_BUILDS.format("tools=[t]", "b = src.clone(name='c')\nb = harden(b)"), REPLACED, {"b", "c"}, False),
        ("from agents import Agent\nx = Agent(name=x.name, tools=[])", REPLACED, set(), True),
        ("x = x.clone(tools=[])", REPLACED, set(), True),
        ("x.y = replace(x.y, tools=[])", REPLACED, set(), True),
        ("from agents import Agent\n\n\ndef f():\n    return Agent(name='a')\n\n\nx = f()\nx = harden(x)", REPLACED, set(), True),
        ("from agents import Agent\n\n\nasync def f():\n    return Agent(name='a')\n\n\nx = await f()\nx = harden(x)", REPLACED, set(), True),
        ("from agents import Agent\nx = Agent[T](name='a')\nx = harden(x)", REPLACED, {"x", "a"}, True),
        ("from agents import Agent\nx.y = Agent(name=z)\nx.y = harden(x.y)", REPLACED, set(), True),
        (
            "from agents import Agent\n\n\nclass A:\n    def __init__(self):\n        self.x = Agent(name='a')\n\n"
            "    def f(self):\n        self.x = self.x.clone(tools=[])",
            REPLACED, {"a"}, True,
        ),
    ],
)
def test_a_change_names_the_object_its_module_shows(code, kind, names, own_list):
    [change] = list_changes(ast.parse(code), code)
    assert (change.kind, change.names, change.own_list) == (kind, names, own_list)


_MAKES = "from agents import Agent\n\n\ndef make():\n    return Agent(name='a')\n"


@pytest.mark.parametrize(
    ("modules", "builders"),
    [
        ([_MAKES], {"make"}),
        (["from agents import Agent as A\n\n\ndef make():\n    return A()\n"], {"make", "A"}),
        (["from agents import Agent\n\n\nclass B(Agent[T]):\n    pass\n\n\ndef make():\n    return B()\n"], {"make", "B"}),
        (["from agents import Agent\n\n\nclass C:\n    async def make(self):\n        self.a = Agent()\n"], {"make"}),
        # What gives back what another does, in whichever module.
        ([_MAKES, "# Agent\ndef get():\n    return make()\n"], {"make", "get"}),
        (["# Agent\nasync def get():\n    x = await make()\n    return x\n", _MAKES], {"make", "get"}),
        ([_MAKES, "# Agent\nfrom a import make as made\n\n\ndef get():\n    return made()\n"], {"make", "made", "get"}),
        # What only calls one gives back something else.
        ([_MAKES, "# Agent\ndef ask():\n    x = make()\n    y = run(x)\n    return y\n"], {"make"}),
        (["# Agent\ndef make():\n    return load()\n"], set()),
    ],
)
def test_what_may_build_an_agent(modules, builders):
    assert agent_builders([(ast.parse(code), code) for code in modules]) == builders


def test_what_another_module_builds_an_agent_through():
    made = "x = make()\nx = harden(x)\ny = other()\ny = harden(y)"
    assert list_changes(ast.parse(made), made) == []
    for code in (made, "from b import make as made\n" + made.replace("make()", "made()")):
        [change] = list_changes(ast.parse(code), code, frozenset({"make"}))
        assert (change.kind, code.splitlines()[change.line - 1], change.names) == (REPLACED, "x = harden(x)", frozenset())


def test_a_name_replaced_again_and_again_is_one_change_each_time():
    code = "from agents import Agent\nsrc = Agent(name='a')\n" + "src = src.clone(tools=[])\n" * 100
    assert len(list_changes(ast.parse(code), code)) == 100


@pytest.mark.parametrize(
    "code",
    [
        f"# Agent\nx.y = {_DEEP}",
        f"# Agent\nx.y = x.y{_DEEP[4:]}",
        f"# Agent\nx = x{_DEEP[4:]}",
        f"# Agent\ndef f():\n    x = {_DEEP}\n    return {_DEEP}",
        f"x.tools = {_DEEP}",
        f"x.tools = {' + '.join(['a'] * 1200)}",
        f"f({_DEEP}.tools)",
        f"{_DEEP}.clone(tools=[])",
    ],
    ids=range(8),
)
def test_a_deep_expression_is_read(code):
    list_changes(ast.parse(code), code)


def _work(code: str) -> int:
    """What reading ``code`` takes: the calls it makes, and the steps of its generators."""

    tree, steps, before = ast.parse(code), 0, sys.getprofile()

    def count(frame, event, arg):
        nonlocal steps
        steps += event in {"call", "c_call"}

    sys.setprofile(count)
    try:
        list_changes(tree, code)
    finally:
        sys.setprofile(before)
    return steps


@pytest.mark.parametrize(
    "code",
    [
        lambda n: "def f(agent):\n" + "    t = agent.tools\n    len(t)\n" * n,
        lambda n: "def f(agent):\n" + "    t = agent.tools\n    t.pop()\n" * n,
        lambda n: "def f(agent):\n" + "    t = vars(agent)['tools']\n    len(t)\n" * n,
        lambda n: "def f(agent):\n" + "    t = getattr(agent, k)\n    len(t)\n" * n,
        lambda n: "t = agent.tools\nlen(t)\n" * n,
        lambda n: "def f(agent):\n" + "".join(f"    t{i} = agent.tools\n    len(t{i})\n" for i in range(n)),
        lambda n: "".join(f"def f{i}(agent):\n    t = agent.tools\n    len(t)\n" for i in range(n)),
        lambda n: "".join(f"t{i} = agent.tools\n" for i in range(n)),
        lambda n: "from agents import Agent\n" + "a = Agent(name='a')\na.tools.clear()\n" * n,
        lambda n: "from agents import Agent\na = Agent(name='a')\n" + "a = a.clone(tools=[])\n" * n,
        lambda n: "from agents import Agent\nx.a = Agent(name='a')\n" + "x.a = x.a.clone(tools=[])\n" * n,
        lambda n: "from agents import Agent\nb = Agent(name='a')\n" + "x.a = b\n" * n + "x.a = x.a.clone(tools=[])\n" * n,
        lambda n: "from agents import Agent\n" + "make = other\n" * n + "".join(f"a{i} = make()\na{i}.tools.clear()\n" for i in range(n)),
        lambda n: _MAKES + "a = make()\na = harden(a)\n" * n,
        lambda n: _MAKES + "def f():\n" + "    a = make()\n    return a\n" * n + "a = f()\na = f(a)\n",
        lambda n: _MAKES + "".join(f"def f{i}():\n    return f{i + 1}()\n" for i in range(n)) + f"def f{n}():\n    return make()\na = f0()\na = f0(a)\n",
        lambda n: "a = a.clone(tools=[])\nb = a.clone(tools=[])\n" * n,
    ],
)
def test_twice_the_code_takes_twice_the_work(code):
    # Not each change, or each assignment, times every use of a name.
    assert _work(code(80)) < 2.05 * _work(code(40))


# -- which rows it withholds ------------------------------------------------------

_DOUBT = "the constructor identity is not established: a framework constructor or namespace is retained or used opaquely in app.py:40"


def _side(digest: str, *, doubt: bool, tool: str = "t", binding: dict | None = None) -> Observations:
    side = Observations(scope=".")
    for name in ("a", "b"):
        side.agents["app.py", name] = {"name": name, "source": "app.py", "location": "app.py"}
    side.bindings["app.py", "a", tool] = {
        "agent": "a",
        "agent_source": "app.py",
        "tool": tool,
        "binding_location": "app.py:9",
        "edge_type": "direct_tool",
        "definition": {"source": "app.py", "line": 3, "implementation_sha256": digest},
        **(binding or {}),
    }
    if doubt:
        side.gap(_DOUBT, source="app.py", agent="a", tool=tool)
    return side


def _change(kind=CHANGED, capabilities=("tools",), names=("a",), own_list=True) -> ListChange:
    return ListChange(kind, 12, frozenset(capabilities), frozenset(names), own_list)


@pytest.mark.parametrize("written", ["base", "head"])
@pytest.mark.parametrize(
    ("path", "change", "stated_by_main", "only_1147"),
    [
        # Its own list, where it is built.
        ("app.py", _change(), True, True),
        ("app.py", _change(REPLACED), True, True),
        ("app.py", _change(own_list=False), True, True),
        # A write that only adds to it: `main`'s own gap says what that doubts.
        ("app.py", _change(KEPT), False, True),
        # What may be its list: only where `main` withholds.
        ("app.py", _change(HANDED_ON), False, True),
        ("app.py", _change(names=()), False, True),
        ("other.py", _change(), False, True),
        ("other.py", _change(HANDED_ON, names=()), False, True),
        # Another agent's, which shares it, or does not.
        ("app.py", _change(names=("b",), own_list=False), False, True),
        ("app.py", _change(names=("b",)), False, False),
        # `a = Agent(name="b")`: a name of its own, whatever another agent's is.
        ("app.py", _change(HANDED_ON, names=("a", "b")), False, True),
        # Another object's: no agent has that name there.
        ("other.py", _change(names=("b",)), False, True),
        # Another name was given another object, which was a copy.
        ("app.py", _change(REPLACED, names=("c",), own_list=False), False, False),
        # What a call built was replaced: it may be this agent, unless it is another.
        ("app.py", _change(REPLACED, names=()), False, True),
        ("other.py", _change(REPLACED, names=()), False, True),
        ("app.py", _change(REPLACED, names=("c",)), False, True),
        ("app.py", _change(REPLACED, names=("b",)), False, False),
        # A copy is given a list of its own, where the agent is built: it may be run as this one.
        ("app.py", _change(COPIED), False, True),
        ("app.py", _change(COPIED, names=()), False, True),
        ("app.py", _change(COPIED, names=("b",)), False, False),
        ("other.py", _change(COPIED, names=()), False, False),
        # Another list of its own.
        ("app.py", _change(capabilities=("handoffs", "mcp_servers", "sub_agents")), False, False),
    ],
)
def test_which_rows_a_list_change_withholds(path, change, stated_by_main, only_1147, written):
    for doubt, withheld in ((False, stated_by_main), (True, only_1147)):
        sides = {"base": _side("a" * 64, doubt=doubt), "head": _side("b" * 64, doubt=doubt)}
        sides[written].changes[path] = [change]
        [row], _ = compare(sides["base"], sides["head"])
        assert (row["change"] == "not_established") is withheld
        named = [reason for reason in row["uncertainty"].get(written, []) if f" at {path}:12" in reason]
        assert bool(named) is withheld and len(named) <= 1
        assert bool(row["caveats"]) is (doubt and not withheld)


@pytest.mark.parametrize(
    ("tool", "binding", "capability"),
    [
        ("t", {}, "tools"),
        ("handoff:app.py:b", {"tool": "b", "target_source": "app.py"}, "handoffs"),
        ("handoff:app.py:b", {"tool": "b", "target_source": "app.py"}, "sub_agents"),
        ("server", {"object": {"kind": "mcp_server"}}, "mcp_servers"),
        ("server", {"object": {"kind": "mcp_server"}}, "tools"),
    ],
)
def test_a_change_of_the_list_a_binding_is_in_withholds_it(tool, binding, capability):
    for changed in ("tools", "handoffs", "sub_agents", "mcp_servers"):
        base = _side("a" * 64, doubt=True, tool=tool, binding=binding)
        base.changes["app.py"] = [_change(capabilities=(changed,))]
        head = Observations(scope=".")
        head.agents.update(base.agents)
        [row], _ = compare(base, head)
        if changed == capability:
            assert row["change"] == "not_established"
        elif "object" not in binding and not (tool != "t" and changed in ("handoffs", "sub_agents")):
            assert row["change"] == "removed"


def test_a_side_that_does_not_build_the_agent_changes_nothing_of_it():
    base, head = Observations(scope="."), _side("b" * 64, doubt=True)
    base.changes["app.py"] = [_change(names=())]
    base.gap("An object's tools, handoffs, MCP servers or sub-agents are changed at other.py:7.", source="other.py")
    [row], _ = compare(base, head)
    assert (row["change"], [caveat["side"] for caveat in row["caveats"]]) == ("added", ["head"])


def test_an_agent_of_the_same_name_in_another_file_is_another():
    # `main` states the row, and the write is to the other file's `a`.
    base, head = _side("a" * 64, doubt=False), _side("b" * 64, doubt=False)
    base.agents["other.py", "a"] = {"name": "a", "source": "other.py", "location": "other.py"}
    base.changes["other.py"] = [_change()]
    [row], _ = compare(base, head)
    assert (row["change"], row["uncertainty"]) == ("changed", {})


def test_the_row_names_the_change_that_is_surest():
    base, head = _side("a" * 64, doubt=True), _side("b" * 64, doubt=True)
    base.unread = ["cc.py"]
    base.changes = {
        "aa.py": [_change(HANDED_ON, EVERY, names=())],
        "app.py": [_change()],
        "bb.py": [_change(names=())],
    }
    for at, said in (
        ("app.py", "Its tools are changed after construction at app.py:12, which the comparison does not follow."),
        ("bb.py", "An object's tools are changed at bb.py:12; it may be this agent."),
        (
            "aa.py",
            "An object's tools, handoffs, MCP servers or sub-agents are handed on at aa.py:12, where they may be "
            "changed; it may be this agent.",
        ),
    ):
        [row], _ = compare(base, head)
        assert row["uncertainty"]["base"] == [_DOUBT, said]
        del base.changes[at]
    base.changes = {"app.py": [_change(COPIED, names=())]}
    [row], _ = compare(base, head)
    assert row["uncertainty"]["base"] == [_DOUBT, "A copy of an object is given its own tools at app.py:12; it may be of this agent."]
    base.changes = {}
    # None seen: the one a reader recorded, and what was not read.
    recorded = "An object's tools, handoffs, MCP servers or sub-agents are changed at aa.py:7."
    base.gap(recorded, source="aa.py")
    [row], _ = compare(base, head)
    assert sorted(row["uncertainty"]["base"]) == [
        recorded, "Not read, so what it changes of this agent's lists is not seen: cc.py.", _DOUBT
    ]


@FRAMEWORKS
@pytest.mark.parametrize(
    ("models", "stated"), [("class Payload:\n    tools = []\n", True), ("from elsewhere import Payload\n", False)],
    ids=["defined", "imported"],
)
def test_an_object_of_a_class_the_program_defines_is_another(tmp_path, framework, models, stated):
    others = {
        "models.py": models,
        "service.py": "from app import src\nfrom models import Payload\n\npayload = Payload()\npayload.tools.clear()\n",
    }
    code = "def main():\n    Runner.run_sync(src, 'hi')"
    row = rows(
        tmp_path, {"app.py": app(framework, code), **others}, {"app.py": app(framework, code, body='x + "!"'), **others}
    )["src", "delete_record"]
    assert (row["change"] == "changed") is stated


#: The scope one side leaves unread, and why: the files it adds there, the links
#: (to another file of its tree), the cap, its submodules, and the part named.
UNREAD = {
    "past the cap": ({"z.py": ""}, {}, 1, {}, "z.py"),
    "more past the cap": ({"y.py": "", "z.py": ""}, {}, 1, {}, "y.py and 1 more"),
    "not parsed": ({"z.py": "def f(:\n"}, {}, 100, {}, "z.py"),
    "hidden, not parsed": ({".app/z.py": "def f(:\n"}, {}, 100, {}, ".app/z.py"),
    "not decoded": ({"z.py": b"x = '\xe9'\n"}, {}, 100, {}, "z.py"),
    "in a directory discovery skips": ({"build/z.py": ""}, {}, 100, {}, "build/z.py"),
    "linked file": ({}, {"z.py": "shared/z.py"}, 100, {}, "z.py"),
    "linked directory": ({}, {"lib": "shared"}, 100, {}, "lib"),
    "dangling link": ({}, {"z.py": "nowhere.py"}, 100, {}, "z.py"),
    "submodule": ({}, {}, 100, {"app/vendor": "a" * 40}, "vendor"),
}
#: Of those, the ones that leave `main` with no doubt of its own about the row.
MAIN_READS = {"past the cap", "more past the cap", "not parsed", "hidden, not parsed", "in a directory discovery skips", "submodule"}
#: The same, where everything that may be the application's was read.
READ = {
    "link to a file that is read": ({}, {"z.py": "app/app.py"}, 100, {}),
    "test not parsed": ({"tests/test_z.py": "def f(:\n"}, {}, 100, {}),
    "linked test": ({}, {"tests/test_z.py": "nowhere.py"}, 100, {}),
    "installed": ({"node_modules/z.py": "", "env/pyvenv.cfg": "", "env/z.py": "", ".cache/z.py": ""}, {}, 100, {}),
    "not Python": ({"z.txt": "def f(:\n"}, {}, 100, {}),
    "test data": ({"fixtures/z.py": "def f(:\n", "a/testdata/b/z.py": "", "golden/z.py": ""}, {}, 100, {}),
    "test data in a submodule": ({}, {}, 100, {"app/fixtures": "a" * 40}),
    "submodule outside the scope": ({}, {}, 100, {"vendor": "a" * 40}),
}
_RUN = "def main():\n    Runner.run_sync(src, 'hi')"


def _scoped(tmp_path, side: str, app_text: str, files=None, links=None, cap=100, gitlinks=None) -> Observations:
    tree = tmp_path / side
    for name, text in {"app/app.py": app_text, "shared/z.py": "", **{f"app/{name}": text for name, text in (files or {}).items()}}.items():
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_bytes(text if isinstance(text, bytes) else text.encode())
    for name, target in (links or {}).items():
        (tree / "app" / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / "app" / name).symlink_to(tree / target)
    return observe(discover(tree, "app", max_python_files=cap, gitlinks=gitlinks), max_python_files=cap, census=True)


def _changed_with(tmp_path, framework: str, code: str, side: str, left: tuple) -> dict:
    sides = {
        name: _scoped(tmp_path, name, app(framework, code, body=body), *(left if name == side else ()))
        for name, body in (("base", "x"), ("head", 'x + "!"'))
    }
    return settled(sides["base"], sides["head"])["src", "delete_record"]


@FRAMEWORKS
@pytest.mark.parametrize("side", ["base", "head"])
@pytest.mark.parametrize("why", sorted(UNREAD))
def test_a_side_not_all_read_withholds_a_row_only_1147_states(tmp_path, framework, side, why):
    # What was not read may take the tool out of the list.
    *left, named = UNREAD[why]
    row = _changed_with(tmp_path / "doubted", framework, _RUN, side, left)
    said = f"Not read, so what it changes of this agent's lists is not seen: {named}."
    assert row["change"] == "not_established"
    assert [(name, reason) for name, reasons in row["uncertainty"].items() for reason in reasons if "Not read" in reason] == [(side, said)]
    if why in MAIN_READS:
        # A row `main` states, it states whatever else was not read.
        row = _changed_with(tmp_path / "stated", framework, "", side, left)
        assert (row["change"], row["uncertainty"], row["caveats"]) == ("changed", {}, [])


@FRAMEWORKS
@pytest.mark.parametrize("side", ["base", "head"])
def test_a_file_nested_too_deep_to_read_is_not_read(tmp_path, monkeypatch, framework, side):
    def overflow(tree, text, *args):
        if text.startswith("# deep"):
            raise RecursionError
        return list_changes(tree, text, *args)

    monkeypatch.setattr(application_diff, "list_changes", overflow)
    left = [{"z.py": "# deep\n"}]
    row = _changed_with(tmp_path / "doubted", framework, _RUN, side, left)
    assert (row["change"], "z.py" in row["uncertainty"][side][-1]) == ("not_established", True)
    row = _changed_with(tmp_path / "stated", framework, "", side, left)
    assert (row["change"], row["uncertainty"], row["caveats"]) == ("changed", {}, [])


@FRAMEWORKS
@pytest.mark.parametrize("why", sorted(READ))
def test_a_side_all_read_states_a_row_only_1147_states(tmp_path, framework, why):
    for side in ("base", "head"):
        row = _changed_with(tmp_path / side, framework, _RUN, side, READ[why])
        assert row["change"] == "changed" and row["caveats"]


def test_a_list_handed_on_is_no_gap_and_leaves_the_comparison_complete(tmp_path):
    # `scan` and `main` read these files as they did: nothing is published.
    found = read(tmp_path, "head", {"app.py": app("sdk", "def listed():\n    return src.tools\n\n\nlist.remove(src.tools, 1)")})
    assert found.changes["app.py"]
    assert not any("handed on" in gap["reason"] for gap in found.coverage_gaps)
