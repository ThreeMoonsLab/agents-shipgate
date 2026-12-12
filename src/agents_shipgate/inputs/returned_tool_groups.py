"""Factory-owned tool groups with no captured factory values (#874)."""

from __future__ import annotations

import ast
from dataclasses import replace

from agents_shipgate.inputs.builder_calls import BuilderCalls, CallLimit
from agents_shipgate.inputs.python_imports import PythonModule, Resolution, _Stop

_Function = ast.FunctionDef | ast.AsyncFunctionDef
_MAX_DEFINITIONS = 64
_MAX_NODES = 20_000


def _inert_header(function: _Function, locals_: set[str], home: PythonModule) -> bool:
    """Defaults, type parameters and annotations can run before the return."""
    args = function.args
    defaults = (*args.defaults, *args.kw_defaults)
    if getattr(function, "type_params", ()) or any(
        value is not None and not isinstance(value, ast.Constant) for value in defaults
    ):
        return False
    annotations = [function.returns, *(node.annotation for node in ast.walk(args) if isinstance(node, ast.arg))]
    return all(
        item is None or isinstance(item, ast.Constant) and item.value is None
        or isinstance(item, ast.Name) and item.id in {"bool", "bytes", "int", "float", "str"}
        and item.id not in locals_ and item.id not in home.bindings
        for item in annotations
    )


def _sdk_import(home: PythonModule, factory: _Function, calls: BuilderCalls) -> bool:
    """Require an exact SDK import and its unmodified provider and namespace."""
    bindings = home.bindings.get("function_tool", [])
    if len(bindings) != 1 or not bindings[0].top_level or home.star_import:
        return False
    statement, alias = bindings[0].statement, bindings[0].node
    if not (
        isinstance(statement, ast.ImportFrom) and statement.module == "agents" and not statement.level
        and isinstance(alias, ast.alias) and alias.name == "function_tool" and statement.lineno < factory.lineno
    ):
        return False
    resolver = calls.resolver
    if resolver._external_provider_issue(home, statement, alias):
        return False
    try:
        steps = [
            {"path": calls._module(path).ref, "name": "function_tool"}
            for path in calls._candidates({"function_tool", "agents"}, home.path)
        ]
        return not resolver._no_import_patch({"module": home}, steps, external_symbol="agents")
    except (_Stop, CallLimit):
        return False


def _independent(function: _Function, locals_: set[str], home: PythonModule, sdk: bool) -> bool:
    if not _inert_header(function, locals_, home):
        return False
    decorators = function.decorator_list
    if sdk:
        if len(decorators) != 1 or not isinstance(decorators[0], ast.Name) or decorators[0].id != "function_tool":
            return False
    elif decorators:
        return False
    # Do not silently identify two tool closures with distinct captures by
    # their shared definition. Even an apparent shadow stays out of scope.
    return not any(
        isinstance(node, ast.Name) and node.id in locals_
        or isinstance(node, ast.Nonlocal | ast.Global | ast.Yield | ast.YieldFrom)
        for node in ast.walk(function)
    )


def _definitions(factory: _Function, home: PythonModule, sdk: bool) -> dict[str, _Function]:
    prelude = [node for node in factory.body[:-1] if not (
        isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
    )]
    definitions = {node.name: node for node in prelude if isinstance(node, _Function)}
    if not definitions or len(prelude) != len(definitions) or len(definitions) > _MAX_DEFINITIONS:
        return {}
    parameters = {node.arg for node in ast.walk(factory.args) if isinstance(node, ast.arg)}
    if parameters.intersection(definitions) or not _inert_header(factory, set(), home):
        return {}
    locals_ = parameters.union(definitions)
    return definitions if all(_independent(node, locals_, home, sdk) for node in definitions.values()) else {}


def _members(returned: ast.Dict) -> list[ast.Name]:
    if not all(isinstance(key, ast.Constant) and isinstance(key.value, str) for key in returned.keys):
        return []
    if len({key.value for key in returned.keys}) != len(returned.keys):
        return []
    if not all(isinstance(value, ast.List) for value in returned.values):
        return []
    members = [item for value in returned.values for item in value.elts]
    if not all(isinstance(item, ast.Name) for item in members):
        return []
    # Two bindings to the same object can expose duplicate tool names.
    # Require every group, including unselected groups, to be disjoint.
    return members if len({item.id for item in members}) == len(members) else []


def returned_tools(
    home: PythonModule, factory: _Function, returned: ast.Dict, calls: BuilderCalls, *, sdk: bool,
) -> dict[ast.expr, Resolution]:
    """All groups must consist solely of these exact, direct definitions."""
    if factory not in home.tree.body or not isinstance(factory, ast.FunctionDef) or factory.decorator_list:
        return {}
    if any(index >= _MAX_NODES for index, _ in enumerate(ast.walk(factory))):
        return {}
    definitions = _definitions(factory, home, sdk)
    members = _members(returned)
    if not definitions or set(definitions) != {item.id for item in members}:
        return {}
    if sdk and not _sdk_import(home, factory, calls):
        return {}
    try:
        for site in calls.callers(home, factory).sites:
            calls.invoke(home, factory, site)
    except CallLimit:
        return {}
    step = {
        "binding": "factory", "sha256": home.sha256, "path": home.ref, "line": factory.lineno, "name": factory.name,
    }
    result: dict[ast.expr, Resolution] = {}
    for item in members:
        found = calls.resolve(home, item)
        if found.module is not home or found.definition is not definitions[item.id] or found.caveats:
            return {}
        result[item] = replace(found, steps=(step, *found.steps))
    return result
