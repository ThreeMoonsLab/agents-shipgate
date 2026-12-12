"""Bounded, source-only evidence for lists returned by SDK builders (#1001).

This augments application comparison only. The regular reader keeps its
strict ownership proof for scans. An opaque returned handle still prevents
an observed row. Here we follow two additional, concrete routes to a
framework consumer, including every use of each intermediate value.
"""

from __future__ import annotations

import ast

from agents_shipgate.inputs.builder_calls import (
    MAX_ALIAS_ROUNDS,
    MAX_CONTEXTS,
    BuilderCalls,
    CallLimit,
    CallSite,
    Invocation,
)
from agents_shipgate.inputs.list_expressions import (
    MAX_MEMBERS,
    ListExpressions,
    ListResolution,
    _nearest_scope,
    bindings_at,
    evaluation_site,
)
from agents_shipgate.inputs.python_imports import (
    PythonModule,
    reference_spelling,
    reflective_access,
)


def _sdk_import(calls: BuilderCalls, module: PythonModule, value: ast.expr, symbol: str) -> bool:
    """An actual, unambiguous SDK import at this use, including function-local imports."""
    if not isinstance(value, ast.Name):
        return False
    scopes = calls.scopes(module)
    found = bindings_at(scopes, module.bindings)(value.id, value)
    if len(found) != 1 or any(isinstance(n, ast.alias) and n.name == "*" for n in scopes.parents):
        return False
    binding, statement = found[0]
    return (
        isinstance(statement, ast.ImportFrom) and not statement.level
        and statement.module == "agents"
        and isinstance(binding, ast.alias) and binding.name == symbol
        and not calls.resolver.repository_holds(statement.module, [symbol])
        and _sdk_uses(calls, module, symbol, value.id)
    )


def _sdk_uses(calls: BuilderCalls, module: PythonModule, symbol: str, local: str) -> bool:
    """Follow possible aliases for writes, never to establish an SDK import."""
    aliases = {symbol, local}
    for _ in range(MAX_ALIAS_ROUNDS):
        readers = [
            calls.scopes(calls._module(path)).parents
            for path in calls._candidates(aliases, module.path)
        ]
        # The SDK submodule and a local re-export can expose the same class.
        # A rename can introduce a reader in a previously unseen file.
        more = {
            node.asname for parents in readers for node, parent in parents.items()
            if isinstance(node, ast.alias) and isinstance(parent, ast.ImportFrom)
            and node.name in aliases and node.asname
        }
        if more <= aliases:
            return all(_only_sdk_calls(parents, symbol, aliases) for parents in readers)
        aliases.update(more)
    return False


def _sdk_reference(node: ast.AST, aliases: set[str]) -> bool:
    """Check both attribute access and literal patch targets such as 'agents.Runner.run'."""
    if isinstance(node, ast.Attribute):
        return node.attr in aliases
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return False
    owner, _, name = node.value.rpartition(".")
    return name in aliases or (name in {"run", "run_sync"} and owner.rpartition(".")[2] in aliases)


def _only_sdk_calls(parents: dict[ast.AST, ast.AST], symbol: str, aliases: set[str]) -> bool:
    """Include alternate bindings of the same class in the SDK consumer check."""
    names = {
        node.asname or node.name for node, parent in parents.items()
        if isinstance(node, ast.alias) and isinstance(parent, ast.ImportFrom)
        and node.name in aliases
    }
    if any(isinstance(node, ast.alias) and node.name == "*" for node in parents):
        names.update(aliases)
    for node, parent in parents.items():
        if _sdk_reference(node, aliases):
            return False
        if not isinstance(node, ast.Name) or node.id not in names:
            continue
        if symbol == "Runner":
            if not (isinstance(parent, ast.Attribute) and parent.attr in {"run", "run_sync"}):
                return False
            node, parent = parent, parents.get(parent)
        if not isinstance(parent, ast.Call) or parent.func is not node:
            return False
    return True


def _data_read(parents: dict[ast.AST, ast.AST], name: ast.Name) -> bool:
    """RunResult can retain agents. Follow only extracts of plain result data."""
    field = parents.get(name)
    if not isinstance(field, ast.Attribute) or not isinstance(field.ctx, ast.Load):
        return False
    parent = parents.get(field)
    return (
        field.attr == "final_output"
        or (field.attr == "interruptions" and isinstance(parent, ast.If) and parent.test is field)
        or (field.attr == "to_input_list" and isinstance(parent, ast.Call) and parent.func is field)
    )


def _runner_arguments(call: ast.Call) -> bool:
    """Exclude hooks and opaque arguments that could pass the handle to user code."""
    if len(call.args) > 2 or any(isinstance(arg, ast.Starred) for arg in call.args):
        return False
    if len(call.args) + sum(kw.arg == "input" for kw in call.keywords) != 2:
        return False
    return all(
        kw.arg in {"input", "context", "max_turns"}
        or (kw.arg == "hooks" and isinstance(kw.value, ast.Constant) and kw.value.value is None)
        for kw in call.keywords
    )


def _runner(calls: BuilderCalls, module: PythonModule, value: ast.expr) -> bool:
    """Runner.run(agent, ...) consumes a handle without handing its list on."""
    parents = calls.scopes(module).parents
    call = parents.get(value)
    if not (
        isinstance(call, ast.Call) and bool(call.args) and call.args[0] is value
        and isinstance(call.func, ast.Attribute) and call.func.attr in {"run", "run_sync"}
        and _runner_arguments(call)
        and _sdk_import(calls, module, call.func.value, "Runner")
        and reflective_access(module.tree) is None
    ):
        return False
    result = parents.get(call)
    if isinstance(result, ast.Await):
        result = parents.get(result)
    if isinstance(result, ast.Expr):
        return True
    if not (isinstance(result, ast.Assign) and len(result.targets) == 1 and isinstance(result.targets[0], ast.Name)):
        return False
    uses = _loads(calls, module, result.targets[0], result_data=True)
    return bool(uses) and all(_data_read(parents, use) for use in uses)


def _loads(calls: BuilderCalls, module: PythonModule, target: ast.Name, *, result_data: bool = False) -> list[ast.Name]:
    """Only a local, singly bound value. An alias or another use is checked by the caller."""
    owner = calls.function_at(module, target)
    if owner is None or any(isinstance(n, ast.Global | ast.Nonlocal) and target.id in n.names for n in ast.walk(owner)):
        return []
    scopes = calls.scopes(module)
    if not result_data and scopes.enclosing_bindings(target, target.id) != [target]:
        return []
    uses = [
        n for n in ast.walk(owner)
        if isinstance(n, ast.Name) and n.id == target.id and isinstance(n.ctx, ast.Load)
    ]
    # A nested function returning a tuple can hand the agent to entirely
    # different callers. Never attribute that return to the outer function.
    # The first iterable of a comprehension still runs in the outer scope.
    if any(_nearest_scope(scopes, evaluation_site(scopes, use)) is not owner for use in uses):
        return []
    return uses


def _direct_consumers(calls: BuilderCalls, module: PythonModule, target: ast.Name) -> bool:
    uses = _loads(calls, module, target)
    return bool(uses) and all(_runner(calls, module, value) for value in uses)


def _unpacked(calls: BuilderCalls, site: CallSite, size: int, index: int) -> bool:
    """Follow one slot of an immediately unpacked fixed-length tuple."""
    parent = calls.scopes(site.module).parents.get(site.call)
    if not isinstance(parent, ast.Assign) or len(parent.targets) != 1 or parent.value is not site.call:
        return False
    target = parent.targets[0]
    return (
        isinstance(target, ast.Tuple) and len(target.elts) == size
        and all(isinstance(item, ast.Name) for item in target.elts)
        and _direct_consumers(calls, site.module, target.elts[index])
    )


def _returned_slot(calls: BuilderCalls, module: PythonModule, target: ast.Name) -> bool:
    uses = _loads(calls, module, target)
    if len(uses) != 1:
        return False
    scopes = calls.scopes(module)
    returned = scopes.parents.get(uses[0])
    owner = calls.function_at(module, target)
    if not (
        isinstance(returned, ast.Tuple) and isinstance(scopes.parents.get(returned), ast.Return)
        and all(isinstance(item, ast.Name) for item in returned.elts)
        and isinstance(owner, ast.FunctionDef) and owner in module.tree.body
    ):
        return False
    census = calls.callers(module, owner)
    return bool(census.sites) and not census.limits and all(
        _unpacked(calls, site, len(returned.elts), returned.elts.index(uses[0])) for site in census.sites
    )


def _private_cache_slot(
    calls: BuilderCalls, module: PythonModule, name: str, guard: ast.If, result: ast.Return,
) -> bool:
    """A private, None-initialized cache, read only by its guard and return."""
    bindings = module.bindings.get(name, [])
    if not (name.startswith("_") and len(bindings) == 2 and isinstance(bindings[1].node, ast.Global)):
        return False
    initial = bindings[0].statement
    if not (
        isinstance(initial, ast.Assign) and initial in module.tree.body
        and len(initial.targets) == 1 and isinstance(initial.value, ast.Constant) and initial.value.value is None
    ):
        return False
    allowed = {bindings[0].node, guard.test.left, guard.body[0].targets[0], result.value}
    for reader in calls.borrowers(module, name):
        if calls.dynamic_importer(reader) or calls.reflective_write(reader, module):
            return False
        for node in ast.walk(reader.tree):
            if isinstance(node, ast.Name) and node.id == name and node not in allowed:
                return False
            if isinstance(node, ast.alias) and node.name in {name, "*"}:
                return False
            if isinstance(node, ast.Attribute) and node.attr == name:
                return False
            if isinstance(node, ast.Constant) and node.value == name:
                return False
    return True


def _cached(calls: BuilderCalls, module: PythonModule, target: ast.Name) -> bool:
    owner = calls.function_at(module, target)
    if not (isinstance(owner, ast.FunctionDef) and owner in module.tree.body and len(owner.body) == 3):
        return False
    declaration, guard, result = owner.body
    if not (
        isinstance(declaration, ast.Global) and declaration.names == [target.id]
        and isinstance(guard, ast.If) and not guard.orelse
        and guard.body == [calls.scopes(module).parents.get(target)]
        and isinstance(guard.test, ast.Compare) and isinstance(guard.test.left, ast.Name)
        and guard.test.left.id == target.id and len(guard.test.ops) == 1
        and isinstance(guard.test.ops[0], ast.Is)
        and isinstance(guard.test.comparators[0], ast.Constant) and guard.test.comparators[0].value is None
        and isinstance(result, ast.Return) and isinstance(result.value, ast.Name) and result.value.id == target.id
        and _private_cache_slot(calls, module, target.id, guard, result)
    ):
        return False
    census = calls.callers(module, owner)
    return bool(census.sites) and not census.limits and all(
        _runner(calls, site.module, site.call) for site in census.sites
    )


def _consumed(calls: BuilderCalls, site: CallSite) -> bool:
    module, call = site.module, site.call
    if reflective_access(module.tree) is not None:
        return False
    assignment = calls.scopes(module).parents.get(call)
    if not (
        isinstance(assignment, ast.Assign) and assignment.value is call
        and len(assignment.targets) == 1 and isinstance(assignment.targets[0], ast.Name)
    ):
        return False
    target = assignment.targets[0]
    return (
        _direct_consumers(calls, module, target)
        or _returned_slot(calls, module, target)
        or _cached(calls, module, target)
    )


def _simple_import_node(node: ast.AST) -> bool:
    if isinstance(node, ast.ImportFrom | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
        return False
    if isinstance(node, ast.alias):
        return not node.asname and node.name in {"sys", "os", "importlib"}
    if isinstance(node, ast.Call):
        return reference_spelling(node.func) in {"print", "os.environ.setdefault", "importlib.import_module"}
    if isinstance(node, ast.Attribute):
        return node.attr not in {"__import__", "__dict__"}
    return not (isinstance(node, ast.Name) and node.id in {"__import__", "import_module"})


def _discarded_imports(calls: BuilderCalls, module: PythonModule) -> set[ast.AST]:
    """A bare importlib.import_module(m) statement passes no handle on.

    This concerns list use only. No constructor, tool identity, or caller
    census outside this proof inherits an exemption for a dynamic import.
    """
    found = calls.dynamic_importer(module)
    if not isinstance(found, ast.Import) or not any(a.name == "importlib" and not a.asname for a in found.names):
        return set()
    if len(module.bindings.get("importlib", [])) != 1 or reflective_access(module.tree) is not None:
        return set()
    parents = calls.scopes(module).parents
    matched: set[ast.AST] = {found}
    for node in ast.walk(module.tree):
        if not _simple_import_node(node):
            return set()
        if isinstance(node, ast.Name) and node.id == "importlib":
            attr = parents.get(node)
            call = parents.get(attr)
            if not (
                isinstance(attr, ast.Attribute) and attr.attr == "import_module"
                and isinstance(call, ast.Call) and call.func is attr
                and len(call.args) == 1 and not call.keywords
                and isinstance(parents.get(call), ast.Expr)
            ):
                return set()
            matched.add(call)
    return matched if len(matched) > 1 else set()


def _returned_agent(calls: BuilderCalls, module: PythonModule, keyword: ast.AST) -> ast.FunctionDef | None:
    parents = calls.scopes(module).parents
    agent = parents.get(keyword)
    returned = parents.get(agent)
    owner = parents.get(returned)
    if (
        isinstance(agent, ast.Call) and _sdk_import(calls, module, agent.func, "Agent")
        and all(item.arg for item in agent.keywords)
        and isinstance(returned, ast.Return) and isinstance(owner, ast.FunctionDef)
        and owner in module.tree.body
    ):
        return owner
    return None


def _handoffs_consumed(
    calls: BuilderCalls, module: PythonModule, owner: ast.FunctionDef,
    discarded: frozenset[ast.AST], visited: list[CallSite], seen: frozenset[ast.FunctionDef] = frozenset(),
) -> bool:
    """Follow only returned handoff lists ending at a direct SDK runner."""
    if owner in seen or len(seen) >= 3:
        return False
    census = calls._census(module, owner, discarded_import_nodes=discarded)
    if not census.sites or census.limits or census.namespace_written or len(visited) + len(census.sites) > MAX_CONTEXTS:
        return False
    visited.extend(census.sites)
    for site in census.sites:
        if _runner(calls, site.module, site.call):
            continue
        parents = calls.scopes(site.module).parents
        group = parents.get(site.call)
        keyword = parents.get(group)
        if not (isinstance(group, ast.List) and isinstance(keyword, ast.keyword) and keyword.arg == "handoffs"):
            return False
        parent = _returned_agent(calls, site.module, keyword)
        if parent is None or not _handoffs_consumed(calls, site.module, parent, discarded, visited, seen | {owner}):
            return False
    return True


def _sole_read(module: PythonModule, name: str, use: ast.Name) -> bool:
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Name) and node.id == name and node is not use:
            return False
        if isinstance(node, ast.Attribute) and node.attr == name:
            return False
        if isinstance(node, ast.Constant) and node.value == name:
            return False
        if isinstance(node, ast.alias) and node.name == name and node.asname:
            return False
    return reflective_access(module.tree) is None


def _capability_access(module: PythonModule) -> bool:
    """The source of a handoff list is usable only without a handle-based list access."""
    fields = {"tools", "handoffs", "__dict__"}
    return any(
        isinstance(node, ast.Attribute) and node.attr in fields
        or isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in fields
        for node in ast.walk(module.tree)
    )


class SDKApplicationLists(ListExpressions):
    """Keep consumer proofs local to this application reader and this invocation."""

    def construction_changed(self, invocation: Invocation | None, field: str) -> bool:
        if not super().construction_changed(invocation, field):
            return False
        if invocation is None or invocation.parent is not None or self.calls is None:
            return True
        if not hasattr(self, "_consumed_calls"):
            self._consumed_calls: dict[ast.Call, bool] = {}
        try:
            if invocation.site.call not in self._consumed_calls:
                self._consumed_calls[invocation.site.call] = _consumed(self.calls, invocation.site)
            return not self._consumed_calls[invocation.site.call]
        except CallLimit:
            return True

    def resolve(self, expr: ast.expr | None, *, invocation: Invocation | None = None) -> ListResolution:
        result = super().resolve(expr, invocation=invocation)
        if not result.complete and isinstance(expr, ast.Name) and invocation is None and self.calls and self.entry.module:
            try:
                return self._handoff_list(self.calls, self.entry.module, expr) or result
            except CallLimit:
                pass
        return result

    def _handoff_list(self, calls: BuilderCalls, module: PythonModule, expr: ast.Name) -> ListResolution | None:
        keyword = self.entry.scopes.parents.get(expr)
        if not (isinstance(keyword, ast.keyword) and keyword.arg == "tools"):
            return None
        owner = _returned_agent(calls, module, keyword)
        resolution = calls.resolve(module, expr)
        defining, value = resolution.module, resolution.value
        if not (
            owner and defining and isinstance(value, ast.List) and 0 < len(value.elts) <= MAX_MEMBERS
            and all(isinstance(elt, ast.Name) for elt in value.elts)
            and not resolution.caveats and [s["binding"] for s in resolution.steps] == ["import", "value"]
            and all(s["name"] == expr.id for s in resolution.steps)
            and _sole_read(module, expr.id, expr)
        ):
            return None
        statement = calls.scopes(defining).parents.get(value)
        if not (
            isinstance(statement, ast.Assign) and statement in defining.tree.body and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name) and statement.targets[0].id == expr.id
            and _sole_read(defining, expr.id, statement.targets[0])
        ):
            return None
        discarded = self._borrowers(calls, defining, module, expr.id)
        if not discarded or not _handoffs_consumed(calls, module, owner, discarded, []):
            return None
        step = f"{expr.id} ({defining.ref}:{statement.lineno})"
        return self._resolve(value, self._foreign(defining), 1, frozenset()).through(step)

    def _borrowers(
        self, calls: BuilderCalls, defining: PythonModule, owner: PythonModule, name: str,
    ) -> frozenset[ast.AST]:
        discarded: set[ast.AST] = set()
        for module in calls.borrowers(defining, name):
            if calls.dynamic_importer(module):
                bare = _discarded_imports(calls, module)
                if not bare:
                    return frozenset()
                discarded.update(bare)
            if calls.reflective_write(module, defining) or _capability_access(module):
                return frozenset()
            if module.path == owner.path:
                continue
            if self._changed_through(self._foreign(module), defining, name) is not None:
                return frozenset()
        return frozenset(discarded)
