"""Keep application profiling tied to actual changes and bounded reads (#1046)."""

import ast
import json
import os
import subprocess
from contextlib import nullcontext
from pathlib import Path

import pytest

from agents_shipgate.inputs import python_imports
from agents_shipgate.inputs.builder_calls import BuilderCalls
from agents_shipgate.inputs.list_expressions import ListExpressions
from agents_shipgate.inputs.python_imports import ImportResolver
from benchmark.perf import application_scaling as scaling
from tests.test_application_diff import SDK, commit, git, run


def test_side_syntax_shares_only_identical_census_inputs(tmp_path, monkeypatch):
    text = "import sys as active\nactive.path.append('unread')\n"
    first, second = tmp_path / "first.py", tmp_path / "second.py"
    first.write_text(text)
    second.write_text(text)
    census = {p.name: (ast.parse(text), text) for p in (first, second)}
    original = python_imports.load_text_file
    reads = []

    def record(path):
        reads.append(path)
        return original(path)

    monkeypatch.setattr(python_imports, "load_text_file", record)
    with python_imports.application_syntax(tmp_path, census):
        left, right = ImportResolver(tmp_path), ImportResolver(tmp_path)
        a = left._patch_scan(first)
        a.bindings["active"].clear()
        a.attribute_patches.clear()
        b = right.module(first)
        assert reads == [first, first]
        assert a.tree is b.tree is census[first.name][0]
        assert b.bindings["active"] and b.attribute_patches
        assert a is not b
        assert left._constructor_syntax(a) is right._constructor_syntax(b)
        assert left._constructor_scope(a) is right._constructor_scope(b)
        assert "sys.path" in str(list(right._read_import_search_issue(b)))
        assert left.module(second).tree is not b.tree
        first.write_text("fresh = 1\n")
        changed = ImportResolver(tmp_path).module(first)
        assert changed.tree is not b.tree and "fresh" in changed.bindings
        monkeypatch.setattr(python_imports, "MAX_MODULES", 1)
        with pytest.raises(python_imports._Stop, match="more than 1 modules"):
            right.module(second)
        monkeypatch.setattr(python_imports, "MAX_PATCH_SCAN_MODULES", 0)
        with pytest.raises(python_imports._Stop, match="more than 0 modules"):
            right._patch_scan(second)
    assert ImportResolver(tmp_path).module(second).tree is not census[second.name][0]


def test_ending_syntax_context_on_failure_drops_the_prior_tree(tmp_path):
    text = "value = 1\n"
    file = tmp_path / "a.py"
    file.write_text(text)
    tree = ast.parse(text)
    with pytest.raises(RuntimeError, match="aborted"), python_imports.application_syntax(
        tmp_path, {"a.py": (tree, text)},
    ):
        assert ImportResolver(tmp_path).module(file).tree is tree
        raise RuntimeError("aborted")
    assert ImportResolver(tmp_path).module(file).tree is not tree


@pytest.mark.parametrize("first", ["main", "other"])
def test_shared_syntax_keeps_the_complete_answer_for_both_entry_orders(tmp_path, monkeypatch, first):
    from agents_shipgate.cli import application_diff

    git(tmp_path, "init", "-q", "-b", "main")
    second = "other" if first == "main" else "main"
    tool = (
        "from agents import function_tool\n"
        "@function_tool\ndef lookup(value: str) -> str:\n    return value.strip()\n"
    )
    files = {
        "shared.py": tool,
        "search.py": "import sys as active\nactive.path.append('unread')\n",
        f"{first}.py": "from agents import Agent\nfrom shared import lookup\n"
                       "support = Agent(name='support', tools=[lookup])\n",
        f"{second}.py": "import search\nfrom agents import Agent\nfrom shared import lookup\n"
                        "billing = Agent(name='billing', tools=[lookup])\n",
    }
    base = commit(tmp_path, files)
    head = commit(tmp_path, {"shared.py": tool.replace("strip", "lower")})
    optimized = run(tmp_path, base, head)
    assert {row["agent"] for row in optimized["rows"]} == {"billing", "support"}
    assert "sys.path" in json.dumps(optimized)
    monkeypatch.setattr(application_diff, "application_syntax", lambda *args: nullcontext())
    uncached = run(tmp_path, base, head)
    assert json.dumps(optimized) == json.dumps(uncached)


def test_ordinary_caller_index_is_shared_only_within_a_read(monkeypatch, tmp_path):
    created = []
    original = BuilderCalls.__init__

    def count(self, resolver):
        created.append(resolver)
        original(self, resolver)

    monkeypatch.setattr(BuilderCalls, "__init__", count)
    git(tmp_path, "init", "-q", "-b", "main")
    base = commit(tmp_path, {"app.py": SDK.replace("TOOLS", "[lookup]")})
    head = commit(tmp_path, {"app.py": SDK.replace("TOOLS", "[lookup, execute]")})
    payload = run(tmp_path, base, head)
    assert [(row["tool"], row["change"]) for row in payload["rows"]] == [("execute", "added")]
    assert created
    assert len(created) == len({id(resolver) for resolver in created})

    # A new read of the same directory gets a different caller inventory.
    first, second = ImportResolver(tmp_path), ImportResolver(tmp_path)
    assert first.builder_calls() is first.builder_calls()
    assert first.builder_calls() is not second.builder_calls()


def test_scaling_fixture_cannot_use_the_invoking_repository(monkeypatch):
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_CONFIG_COUNT"):
        monkeypatch.setenv(key, "outside")
        assert key not in scaling.environment()


def test_import_search_reuses_only_the_current_trees_lexical_index(monkeypatch, tmp_path):
    path = tmp_path / "agent.py"
    path.write_text("LABELS = {'one': 1, 'two': (alias := 2)}\nresult = alias\n")
    resolver = ImportResolver(tmp_path)
    module = resolver.module(path)
    assert "alias" in module.bindings
    counts = {"bindings": 0, "effects": 0}
    original_bindings = python_imports._module_bindings
    original_effects = python_imports._import_search_effects

    def bindings(tree):
        counts["bindings"] += 1
        return original_bindings(tree)

    def effects(tree, **kwargs):
        counts["effects"] += 1
        return original_effects(tree, **kwargs)

    monkeypatch.setattr(python_imports, "_module_bindings", bindings)
    monkeypatch.setattr(python_imports, "_import_search_effects", effects)
    assert list(resolver._read_import_search_issue(module)) == []
    assert counts == {"bindings": 0, "effects": 1}

    path.write_text("import sys as active\nactive.path.append('unread')\n")
    second = ImportResolver(tmp_path)
    changed = second.module(path)
    assert counts["bindings"] > 0
    assert "alias" not in changed.bindings
    assert "sys.path" in str(list(second._read_import_search_issue(changed)))
    assert list(resolver._read_import_search_issue(module)) == []


@pytest.mark.parametrize("body, mode, unchanged, indexed", [
    ("return value.strip()", "ordinary", False, False),
    ("return value.strip()", "namespace", False, True),
    ("return forward(value)\ndef forward(items): return len(items)", "ordinary", True, True),
    ("return mutate(value)\ndef mutate(items): items.clear()", "ordinary", False, True),
    ("value.clear()", "strict", False, True),
    ("child = Agent(name='child', tools=value)", "ordinary", True, True),
    ("child = Agent(name='child', tools=value)\n    child.tools.clear()", "ordinary", False, True),
])
def test_only_intrinsic_refusal_skips_foreign_indexing(tmp_path, monkeypatch, body, mode, unchanged, indexed):
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "helpers.py").write_text(
        f"from agents import Agent\ndef consume(value):\n    {body}\n"
    )
    path = tmp_path / "main.py"
    path.write_text("from helpers import consume\nagent = consume([])\n")
    resolver = ImportResolver(tmp_path)
    module = resolver.module(path)
    calls = resolver.builder_calls()
    lists = ListExpressions(
        ref=module.ref, module=module, tree=module.tree, scopes=calls.scopes(module),
        bindings=module.bindings, resolver=resolver, agent_reads=lambda *_: False,
        module_agent_reads=lambda _, call, field: field == "tools" and isinstance(call.func, ast.Name)
        and call.func.id == "Agent",
    )
    lists._checking_constructor_namespaces = mode == "namespace"
    seen = []
    original = lists._foreign

    def record(home):
        seen.append(home.ref)
        return original(home)

    monkeypatch.setattr(lists, "_foreign", record)
    call = module.tree.body[-1].value
    assert lists._callee_leaves_alone(lists.entry, call, 0, None, strict_container=mode == "strict") is unchanged
    assert ("helpers.py" in seen) is indexed


def test_parameter_refusal_reduces_path_checks_without_changing_output(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from agents_shipgate.cli.main import app
    from agents_shipgate.inputs import list_expressions

    base, head = scaling.generate(tmp_path, 6, "dense")
    args = ["diff", "--application", "--workspace", str(tmp_path), "--base", base, "--head", head, "--json"]
    kind = ImportResolver._kind
    probes = 0

    def count(self, directory, name):
        nonlocal probes
        probes += 1
        return kind(self, directory, name)

    monkeypatch.setattr(ImportResolver, "_kind", count)
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert [(row["tool"], row["change"]) for row in json.loads(result.stdout)["rows"]] == [
        ("cancel_order", "added"),
    ]
    early_probes, probes = probes, 0
    monkeypatch.setattr(list_expressions, "_refused_before_call", lambda *_: False)
    full = CliRunner().invoke(app, args)
    assert full.exit_code == 0, full.output
    assert full.stdout_bytes == result.stdout_bytes
    assert 0 < early_probes < probes


def test_dense_fixture_has_the_reported_shape_and_an_actual_binding_change(tmp_path):
    base, head = scaling.generate(tmp_path, 30, "dense")
    assert scaling.git(tmp_path, "diff", "--numstat", base, head) == "1\t1\tagents_app/app.py"
    modules = 0
    for source in (tmp_path / "agents_app").glob("*.py"):
        text = source.read_text()
        tree = ast.parse(text)
        agents = [call for call in ast.walk(tree) if isinstance(call, ast.Call)
                  and isinstance(call.func, ast.Name) and call.func.id == "Agent"]
        if not agents:
            continue
        modules += 1
        assert len(agents) == 1
        assert len(text.splitlines()) == 500
        assert len([node for node in tree.body if isinstance(node, ast.ImportFrom) and node.level]) == 4
        assert len([node for node in tree.body if isinstance(node, ast.FunctionDef)
                    and any(isinstance(item, ast.Name) and item.id == "function_tool"
                            for item in node.decorator_list)]) == 3
    assert modules == 30
    with pytest.raises(ValueError, match="empty"):
        scaling.generate(tmp_path, 30)


def test_dense_timeout_keeps_both_measurements_and_stops_at_first_failed_size(monkeypatch, capsys):
    calls = []

    def timeout(argv, **kwargs):
        calls.append((argv[1], kwargs["timeout"]))
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(scaling, "generate", lambda *args: ("base", "head"))
    monkeypatch.setattr(scaling.subprocess, "run", timeout)
    monkeypatch.setattr("sys.argv", ["benchmark", "--engine", "dummy", "--scenario", "dense",
                                    "--sizes", "30", "100", "--timeout", "60"])
    assert scaling.main() == 1
    assert calls == [("scan", 60), ("diff", 60)]
    assert capsys.readouterr().out.count('"status": "timeout"') == 2


@pytest.mark.parametrize(("catalog", "error"), [([], "scan missed"), ([{"name": "cancel_order"}], "comparison missed")])
def test_measuring_a_candidate_or_an_incidental_string_is_not_success(tmp_path, monkeypatch, catalog, error):
    monkeypatch.setattr(scaling, "generate", lambda *args: ("base", "head"))
    reports = tmp_path / "agents-shipgate-reports"
    reports.mkdir()
    (reports / "report.json").write_text(json.dumps({
        "tool_inventory": [], "tool_catalog": catalog, "warning": "could not read cancel_order",
    }))
    payload = {"rows": [{"tool": "cancel_order", "agent": "support", "change": "not_established",
                         "candidate_change": "added"}]}
    monkeypatch.setattr(scaling.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(
        argv, 0, stdout=json.dumps(payload), stderr="",
    ))
    with pytest.raises(ValueError, match=error):
        scaling.measure(Path("dummy"), tmp_path, 30)


@pytest.mark.perf
@pytest.mark.skipif(os.name == "nt", reason="the checkout launcher has a POSIX shebang")
@pytest.mark.parametrize("size", scaling.SIZES)
def test_sparse_sdk_scan_and_application_diff_smoke(tmp_path, size):
    result = scaling.measure(Path(__file__).resolve().parents[1] / "shipgate", tmp_path, size)
    # The CLI reports timing regressions separately until CI timings are calibrated.
    assert result["scan"]["status"] == result["diff"]["status"] == "ok", result
