"""Application-only observed list membership through consumed SDK builders (#1001)."""

from __future__ import annotations

import pytest

from tests.test_imported_tool_bindings import _commit, _compare, _git

_TOOLS = """from agents import function_tool

@function_tool
def read():
    return 'before'

BASE = [read]
"""
_BUILDER = """from agents import Agent, Runner
from tools import BASE

def build(handoffs):
    return Agent(name="Finance", tools=[*BASE], handoffs=list(handoffs))
"""
_CACHE = """
_agent = None
def get_agent():
    global _agent
    if _agent is None:
        _agent = build([])
    return _agent

async def main():
    output = await Runner.run(get_agent(), input='hello')
    return output.final_output
"""
_TUPLE = """
def pair():
    agent = build([])
    return agent, another

async def main():
    selected, other = pair()
    output = await Runner.run(selected, input='hello')
    return output.final_output
"""
_DIRECT = """
async def main():
    agent = build([])
    output = await Runner.run(agent, input='hello')
    return output.final_output
"""
_HANDOFF = """from agents import Agent, Runner
from tools import BASE

def leaf():
    return Agent(name='Quote', tools=BASE)

def middle():
    return Agent(name='Middle', handoffs=[leaf()])

def root():
    return Agent(name='Root', handoffs=[leaf(), middle()])

def main():
    output = Runner.run_sync(root(), 'hello')
    return output.final_output
"""
_SMOKE = """import importlib, sys
for module in sys.argv[1:]:
    importlib.import_module(module)
"""


def _changes(tmp_path, source, **others):
    _git(tmp_path, "init", "-q", "-b", "main")
    files = {"agent.py": source, "tools.py": _TOOLS, **others}
    base = _commit(tmp_path, files)
    head = _commit(tmp_path, {"tools.py": files["tools.py"].replace("'before'", "'after'")})
    return _compare(tmp_path, base, head)


@pytest.mark.parametrize("caller", [_DIRECT, _TUPLE, _CACHE], ids=["direct", "unpacked", "cached"])
def test_bound_agent_reaches_sdk_runner(tmp_path, caller):
    result = _changes(tmp_path, _BUILDER + caller)
    assert [(r["agent"], r["tool"], r["change"]) for r in result["rows"]] == [("Finance", "read", "changed")]


@pytest.mark.parametrize(
    "caller",
    [
        _TUPLE.replace(
            "    return agent, another",
            "    def expose():\n        return agent, another\n    publish(expose)\n    return other, another",
        ),
        _DIRECT.replace(
            "    output = await Runner.run(agent, input='hello')\n    return output.final_output",
            "    def consume():\n        Runner.run_sync(agent, 'hello')\n    publish(consume)",
        ),
        _DIRECT.replace("return output.final_output", "return lambda: output.final_output"),
        _DIRECT.replace("return output.final_output", "return (output.final_output for _ in items)"),
        _DIRECT.replace("return output.final_output", "return [output.final_output for _ in items]"),
    ],
    ids=["nested-tuple", "nested-consumer", "lambda", "generator", "comprehension"],
)
def test_nested_handle_or_result_use_cannot_prove_a_local_consumer(tmp_path, caller):
    result = _changes(tmp_path, _BUILDER + caller)
    assert result["comparison_status"] == "partial"
    assert [(r["agent"], r["tool"], r["change"]) for r in result["rows"]] == [
        ("Finance", "read", "not_established"),
    ]


def test_comprehension_first_iterable_reads_the_result_in_the_enclosing_function(tmp_path):
    caller = _TUPLE.replace("return output.final_output", "return [x.id for x in output.final_output.items]")
    result = _changes(tmp_path, _BUILDER + caller)
    assert [(r["agent"], r["tool"], r["change"]) for r in result["rows"]] == [("Finance", "read", "changed")]


@pytest.mark.parametrize(
    "caller",
    [
        _DIRECT.replace("    output =", "    agent.tools.clear()\n    output ="),
        _DIRECT.replace("    output =", "    publish(agent)\n    output ="),
        _DIRECT.replace("output.final_output", "output.last_agent"),
        _DIRECT.replace("    output =", "    Runner.run = publish\n    output ="),
        _DIRECT.replace("    output =", "    alias = Runner\n    alias.run = publish\n    output ="),
        _DIRECT.replace("    output =", "    from agents import Runner as R\n    R.run = publish\n    output ="),
        _DIRECT.replace("    output =", "    import agents\n    agents.Runner.run = publish\n    output ="),
        _DIRECT.replace("    output =", "    alias = agent\n    alias.tools.clear()\n    output ="),
        _TUPLE.replace("    output =", "    selected.tools.clear()\n    output ="),
        _TUPLE + "\nextra, other = pair()\nextra.tools.clear()\n",
        _CACHE + "\nget_agent().tools.clear()\n",
        _CACHE + "\n_agent.tools.clear()\n",
    ],
    ids=["write", "escape", "run-result", "patched-runner", "patched-alias", "second-import", "module-patch", "alias", "tuple-write", "second-unpack", "cache-call", "cache-value"],
)
def test_retained_or_mutated_handles_remain_unread(tmp_path, caller):
    result = _changes(tmp_path, _BUILDER + caller)
    assert result["comparison_status"] == "partial"
    assert all(row["change"] == "not_established" for row in result["rows"])


@pytest.mark.parametrize(
    "foreign",
    [
        "from agents import Runner as R\nR.run = publish\n",
        "import agent\ngetattr(agent, '_agent').tools.clear()\n",
    ],
)
def test_cached_agent_consumer_checks_foreign_readers(tmp_path, foreign):
    result = _changes(tmp_path, _BUILDER + _CACHE, **{"mutator.py": foreign})
    assert result["comparison_status"] == "partial"
    assert all(row["change"] == "not_established" for row in result["rows"])


def test_shared_list_read_by_handoffs_beside_discarded_import(tmp_path):
    result = _changes(tmp_path, _HANDOFF, **{"smoke.py": _SMOKE})
    assert result["comparison_status"] == "partial"
    assert [(r["agent"], r["tool"], r["change"]) for r in result["rows"]] == [("Quote", "read", "changed")]
    assert any("hands off" in limit for limit in result["head"]["limits"])


@pytest.mark.parametrize(
    ("source", "smoke", "mutator"),
    [
        (_HANDOFF, _SMOKE.replace("    importlib.", "    held = importlib."), ""),
        (_HANDOFF, _SMOKE + "\nimport builtins\nlookup = builtins.__import__\nlookup('tools').BASE.clear()\n", ""),
        (_HANDOFF, _SMOKE, "from tools import BASE\nBASE.clear()\n"),
        (_HANDOFF, _SMOKE, "from tools import BASE as items\nitems.append(extra)\n"),
        (_HANDOFF + "\nroot().handoffs[0].tools.clear()\n", _SMOKE, ""),
        (_HANDOFF + "\npublish(leaf())\n", _SMOKE, ""),
        (_HANDOFF + "\nBASE.append(other)\n", _SMOKE, ""),
    ],
    ids=["retained-import", "dynamic-write", "foreign-clear", "import-alias", "root-write", "leaf-escape", "shared-write"],
)
def test_shared_list_mutation_or_unknown_handoff_consumer(tmp_path, source, smoke, mutator):
    result = _changes(tmp_path, source, **{"smoke.py": smoke, "mutator.py": mutator})
    assert result["comparison_status"] == "partial"
    assert all(row["change"] == "not_established" for row in result["rows"])
