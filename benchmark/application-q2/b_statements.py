"""State #1149's B statements from the changed lines of pinned pull requests.

B starts from the changed lines instead of rebuilding each agent's whole tools
set. It reads Python source at the merge base and the head only, with no engine,
and emits two kinds of statement:

- ``element``: this pull request adds (or removes) element X in a list or call
  argument, and that list reaches the ``tools=``, ``handoffs=``,
  ``sub_agents=`` or ``mcp_servers=`` argument of agent constructor Y. The
  statement gives the list's file and line, every hop from the list to the
  constructor, the conditions on that path, and what was not read.
- ``body``: this pull request changes the code of function X at file:line,
  and X is a tool on both sides: decorated with the Agents SDK's
  ``function_tool``, wrapped by a ``FunctionTool``, or named by an element
  that reaches a constructor. It names the agents whose constructors were read
  to bind X, or says that they were not read.

The statement rules, fixed before any statement was scored. Rules 2 and 4
carry wording revised after scoring, in the review of #1248: rule 2 names the
unread cases the probe now records, and rule 4 names the function-name match
the scored code already made. The results file lists each revision.

1. A constructor is a directly imported OpenAI Agents SDK or Google ADK agent
   class (``changed_lines._CONSTRUCTORS``), or a class defined in the
   repository that subclasses one directly. Files under a ``test``/``tests``
   directory and ``test_*.py``/``*_test.py``/``conftest.py`` are never read.
2. From each capability argument the probe walks backward through list,
   tuple and set literals, unpacking, ``+``, conditional expressions,
   ``or``, single-generator comprehensions, ``list()``/``tuple()``, names
   bound in the same function or module, ``append``/``insert``/``extend``/
   ``+=`` on those names, names imported from a repository module,
   ``self.<attribute>`` assigned in the class or a base class in the
   repository, the return values of repository functions and of the class's
   own ``self.`` methods, a parameter's default, a parameter's callers in the
   repository (found with ``git grep -w``; a method's are its ``self.`` calls
   in its class; at most 25 per function, the rest recorded as not read),
   function-local imports, and changes to ``agent.<argument>`` after
   ``agent = Constructor(...)`` in the same scope. ``super().__init__(...)``
   in a direct subclass is a constructor too. It follows at most four hops
   between functions or modules. Anything else is recorded as not read, with
   its location, and so is a ``git grep`` that fails or reports an error. So
   are a repository subclass that binds such an attribute or method again, a
   method's calls from outside its class, an ``__init__``'s calls through a
   repository subclass, and a base class past the hop limit.
3. An element is touched when one of its own lines, or the line of a hop on
   its path, is a changed line on that side.
4. A touched element is stated only when the same element text does not reach
   a constructor of the same identity on the other side by any path that was
   read, and does not resolve to a repository function of the same name that
   does. Identity is the agent's literal ``name`` and the argument when the
   constructor has one, and the file, function and constructor otherwise. It
   is then stated when the other side has the same list (same file, function
   and last hop), when every list reaching that constructor on the other side
   was read, or when no constructor of that identity was read on the other
   side, which the statement says. Otherwise it is withheld, and listed with
   the reason.
5. A starred element whose value was read is not stated itself: the elements
   it unpacks are.
6. A function's code changes when its ``ast.dump`` (decorators included)
   differs between the sides and a changed line falls inside it. Comments and
   formatting alone are not a change.

Every statement is a claim about the pins, scored by hand. The probe is a
prototype for the decision in #1149, not a reader.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
import posixpath
import subprocess
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple


def _load_changed_lines():
    spec = importlib.util.spec_from_file_location(
        "application_q2_changed_lines_for_b", Path(__file__).with_name("changed_lines.py"),
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_CL = _load_changed_lines()
_CAPABILITIES = ("tools", "handoffs", "sub_agents", "mcp_servers")
_SDK_IMPORTS = ("from agents", "import agents", "google.adk")
_TEST_DIRS = {"test", "tests", "testing"}
_MAX_HOPS = 4
_MAX_CALLERS = 25
_MAX_STEPS = 800
_SHORT = 120
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)


def _short(node: ast.AST | str) -> str:
    text = node if isinstance(node, str) else ast.unparse(node)
    text = " ".join(text.split())
    return text if len(text) <= _SHORT else text[: _SHORT - 3] + "..."


def is_test_path(path: str) -> bool:
    parts = path.split("/")
    name = parts[-1]
    return (
        bool(_TEST_DIRS.intersection(parts[:-1])) or name.startswith("test_")
        or name.endswith("_test.py") or name == "conftest.py"
    )


class Trail(NamedTuple):
    """The hops from a capability argument back to an origin, and the conditions on them."""

    hops: tuple = ()
    conditions: tuple = ()
    depth: int = 0
    seen: frozenset = frozenset()
    agent: str | None = None

    def hop(self, path: str, node: ast.AST, text: str, *, far: bool = False, conditions: tuple = ()) -> Trail:
        return self._replace(
            hops=(*self.hops, (path, node.lineno, text)), conditions=(*self.conditions, *conditions),
            depth=self.depth + far,
        )


class Origin(NamedTuple):
    kind: str  # "list", "element" or "unread"
    path: str
    line: int
    trail: Trail
    node: ast.AST | None = None
    reason: str = ""


class Module:
    """One parsed file at one ref, with its scopes, definitions and imports."""

    def __init__(self, path: str, source: bytes):
        self.path = path
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            self.tree = ast.parse(source)
        self.imports = _CL._import_names(self.tree)
        self.parents: dict[ast.AST, ast.AST] = {}
        self.qualnames: dict[ast.AST, str] = {}
        self.defs: dict[str, ast.AST] = {}
        for parent in ast.walk(self.tree):
            for child in ast.iter_child_nodes(parent):
                self.parents[child] = parent
        self._name_scopes(self.tree, "")
        self.toplevel = {
            node.name: node for node in self.tree.body
            if isinstance(node, (*_FUNCTIONS, ast.ClassDef))
        }
        self.local_imports = _local_imports(self.tree.body)
        self._scoped: dict[int, tuple] = {}

    def scope_imports(self, scope: ast.AST | None) -> tuple[dict, dict]:
        """(qualified names, import entries) a scope can see: its own imports over the module's."""
        if not isinstance(scope, _FUNCTIONS):
            return self.imports, self.local_imports
        if id(scope) not in self._scoped:
            entries = _local_imports([node for node in _scope_nodes(scope)
                                      if isinstance(node, (ast.Import, ast.ImportFrom))])
            qualified = {**self.imports}
            for name, entry in entries.items():
                qualified.pop(name, None)
                if entry is not None and not entry[2]:
                    qualified[name] = entry[1] if entry[0] == "module" else f"{entry[1]}.{entry[3]}"
            self._scoped[id(scope)] = (qualified, {**self.local_imports, **entries})
        return self._scoped[id(scope)]

    def _name_scopes(self, node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (*_FUNCTIONS, ast.ClassDef)):
                qualname = f"{prefix}{child.name}"
                self.qualnames[child] = qualname
                self.defs.setdefault(qualname, child)
                inner = f"{qualname}.<locals>." if isinstance(child, _FUNCTIONS) else f"{qualname}."
                self._name_scopes(child, inner)
            else:
                self._name_scopes(child, prefix)

    def scope_of(self, node: ast.AST) -> ast.AST:
        parent = self.parents.get(node)
        while parent is not None and not isinstance(parent, (*_FUNCTIONS, ast.Lambda)):
            parent = self.parents.get(parent)
        return parent or self.tree

    def class_of(self, function: ast.AST) -> ast.ClassDef | None:
        parent = self.parents.get(function)
        return parent if isinstance(parent, ast.ClassDef) else None

    def scope_name(self, scope: ast.AST) -> str:
        return self.qualnames.get(scope, "<module>")


def _local_imports(nodes: list[ast.AST]) -> dict[str, tuple | None]:
    """Imports among ``nodes`` by local name; a name bound twice is withheld (None)."""
    found: dict[str, tuple | None] = {}
    for node in nodes:
        entries = []
        if isinstance(node, ast.ImportFrom):
            entries = [(alias.asname or alias.name, ("from", node.module, node.level, alias.name, node))
                       for alias in node.names if alias.name != "*"]
        elif isinstance(node, ast.Import):
            entries = [(alias.asname or alias.name.split(".", 1)[0],
                        ("module", alias.name if alias.asname else alias.name.split(".", 1)[0], 0, None, node))
                       for alias in node.names]
        for name, entry in entries:
            found[name] = None if name in found else entry
    return found


def _scope_nodes(scope: ast.AST):
    """Every node in a scope, not descending into nested functions or classes."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def _control_text(parent: ast.AST, child: ast.AST) -> str | None:
    if isinstance(parent, ast.If):
        if child in parent.body:
            return f"if {_short(parent.test)}"
        return f"if not ({_short(parent.test)})" if child in parent.orelse else None
    if isinstance(parent, (ast.For, ast.AsyncFor)) and child in parent.body:
        return f"for {_short(parent.target)} in {_short(parent.iter)}"
    if isinstance(parent, ast.While) and child in parent.body:
        return f"while {_short(parent.test)}"
    if isinstance(parent, ast.ExceptHandler):
        return f"except {_short(parent.type)}" if parent.type else "except"
    if isinstance(parent, ast.match_case):
        return f"case {_short(parent.pattern)}"
    if isinstance(parent, (ast.Try, getattr(ast, "TryStar", ast.Try))) and child in parent.body:
        return "inside try"
    return None


def _conditions(module: Module, node: ast.AST, scope: ast.AST) -> tuple:
    found = []
    child, parent = node, module.parents.get(node)
    while parent is not None and parent is not scope:
        if (text := _control_text(parent, child)) is not None:
            found.append(text)
        child, parent = parent, module.parents.get(parent)
    return tuple(reversed(found))


class Side:
    """One ref of one repository: its Python paths, parsed modules and searches."""

    def __init__(self, repo: Path, ref: str, changed: dict[str, set[int]]):
        self.repo, self.ref, self.changed = repo, ref, changed
        listing = _CL._git(repo, "ls-tree", "-r", "-z", "--name-only", ref)
        self.paths = sorted(
            path for raw in listing.split(b"\0") if (path := os.fsdecode(raw)).endswith(".py")
        )
        self.path_set = set(self.paths)
        self.unread: dict[str, str] = {}
        self._modules: dict[str, Module | None] = {}
        self._greps: dict[tuple, list[str]] = {}
        self._resolved: dict[tuple, str | None] = {}
        self.callers: dict[tuple, list | None] = {}
        self.subclasses: dict[int, list] = {}

    def module(self, path: str) -> Module | None:
        if path not in self._modules:
            self._modules[path] = None
            if path in self.path_set and not is_test_path(path):
                try:
                    self._modules[path] = Module(path, _CL._git(self.repo, "show", f"{self.ref}:{path}"))
                except (OSError, ValueError, SyntaxError, RecursionError,
                        subprocess.CalledProcessError, subprocess.TimeoutExpired):
                    self.unread[path] = "Could not read Python source."
        return self._modules[path]

    def grep(self, *words: str, word: bool = False) -> list[str]:
        key = (words, word)
        if key not in self._greps:
            command = ["git", "--no-replace-objects", "grep", "-l", "-z", "-F", "--no-color"]
            command += ["-w"] if word else []
            for text in words:
                command += ["-e", text]
            done = _run_grep(self.repo, [*command, self.ref, "--", "*.py"])
            if (failure := _grep_failure(done)) is not None:
                self.unread[f"*.py (git grep for {', '.join(words)})"] = failure
            prefix = f"{self.ref}:"
            found = [os.fsdecode(raw).removeprefix(prefix) for raw in done.stdout.split(b"\0") if raw]
            self._greps[key] = sorted(path for path in found if not is_test_path(path)) if done.returncode == 0 else []
        return self._greps[key]

    def resolve(self, from_path: str, module: str | None, level: int) -> str | None:
        key = (from_path, module, level)
        if key not in self._resolved:
            self._resolved[key] = self._resolve(from_path, module, level)
        return self._resolved[key]

    def _resolve(self, from_path: str, module: str | None, level: int) -> str | None:
        parts = module.split(".") if module else []
        if level:
            base = posixpath.dirname(from_path).split("/") if "/" in from_path else []
            if level - 1 > len(base):
                return None
            stem = "/".join([*base[: len(base) - (level - 1)], *parts])
            candidates = [f"{stem}.py", f"{stem}/__init__.py"] if stem else ["__init__.py"]
            return next((path for path in candidates if path in self.path_set), None)
        if not parts:
            return None
        stem = "/".join(parts)
        suffixes = (f"{stem}.py", f"{stem}/__init__.py")
        matches = [path for path in self.paths if any(path == s or path.endswith("/" + s) for s in suffixes)]
        if len(matches) > 1:
            here = posixpath.dirname(from_path)
            matches = [path for path in matches if _is_ancestor(_import_root(path, stem), here)]
        return matches[0] if len(matches) == 1 else None


def _run_grep(repo: Path, command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        command, cwd=repo, capture_output=True, timeout=60, check=False,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"},
    )


def _grep_failure(done: subprocess.CompletedProcess) -> str | None:
    """Why a search may have missed files, or None when it read every file.

    Exit 1 means no match, but git grep also exits 1 when it could not read a
    blob; it then says so on stderr. The stderr text is not kept: it can name
    machine-local paths.
    """
    if done.returncode in (0, 1) and not done.stderr.strip():
        return None
    stderr = " and wrote to stderr" if done.stderr.strip() else ""
    return f"`git grep` exited {done.returncode}{stderr}; the files it would find were not read."


def _import_root(path: str, stem: str) -> str:
    for suffix in (f"{stem}.py", f"{stem}/__init__.py"):
        if path.endswith(suffix):
            return path[: -len(suffix)].rstrip("/")
    return path


def _is_ancestor(root: str, directory: str) -> bool:
    return not root or directory == root or directory.startswith(root + "/")


def _imported(side: Side, module: Module, name: str, scope: ast.AST | None = None):
    """What an import binds in a scope: ("module", path) or ("name", path, attr), or None."""
    entry = module.scope_imports(scope)[1].get(name)
    if entry is None:
        return None
    kind, target, level, attr, _node = entry
    if kind == "module":
        path = side.resolve(module.path, target, 0)
        return ("module", path) if path else None
    path = side.resolve(module.path, target, level)
    if path is None:
        return None
    if path.endswith("__init__.py"):
        directory = path[: -len("__init__.py")]
        for candidate in (f"{directory}{attr}.py", f"{directory}{attr}/__init__.py"):
            if candidate in side.path_set:
                return ("module", candidate)
    return ("name", path, attr)


def _call_target(
    side: Side, module: Module, func: ast.expr, hops: int = 0, scope: ast.AST | None = None,
) -> tuple[str, str] | None:
    """The repository file and top-level name a call or reference names, following re-exports."""
    local = module.scope_imports(scope)[1] if isinstance(scope, _FUNCTIONS) else {}
    if isinstance(func, ast.Name):
        if func.id in module.toplevel and func.id not in local:
            return module.path, func.id
        found = _imported(side, module, func.id, scope)
    elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        target = _imported(side, module, func.value.id, scope)
        found = ("name", target[1], func.attr) if target and target[0] == "module" else None
    else:
        return None
    if not found or found[0] != "name":
        return None
    target_module = side.module(found[1])
    if target_module is None or hops >= 3:
        return None
    if found[2] in target_module.toplevel:
        return found[1], found[2]
    return _call_target(side, target_module, ast.Name(id=found[2]), hops + 1)


def _constructor(side: Side, module: Module, call: ast.Call, subclasses: set[str]) -> str | None:
    """The constructor a call makes: an SDK/ADK agent class, or a repository subclass of one."""
    func = call.func.value if isinstance(call.func, ast.Subscript) else call.func
    scope = module.scope_of(call)
    qualified = _CL._qualified(func, module.scope_imports(scope)[0])
    if qualified in _CL._CONSTRUCTORS:
        return qualified
    if isinstance(func, ast.Attribute) and func.attr == "__init__" and isinstance(func.value, ast.Call) \
            and isinstance(func.value.func, ast.Name) and func.value.func.id == "super":
        owner = module.class_of(scope) if isinstance(scope, _FUNCTIONS) else None
        inherited = _direct_base(module, owner) if owner is not None else None
        return f"{inherited} subclass {owner.name}" if inherited else None
    name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
    target = _call_target(side, module, func, scope=scope) if name in subclasses else None
    target_module = side.module(target[0]) if target else None
    node = target_module.toplevel.get(target[1]) if target_module else None
    if isinstance(node, ast.ClassDef) and _method(node, "__init__") is None:
        inherited = _direct_base(target_module, node)
        return f"{inherited} subclass {node.name}" if inherited else None
    return None


def _direct_base(module: Module, owner: ast.ClassDef) -> str | None:
    return next((qualified for base in owner.bases
                 if (qualified := _CL._qualified(base, module.imports)) in _CL._CONSTRUCTORS), None)


class Sink(NamedTuple):
    path: str
    line: int
    constructor: str
    argument: str
    agent: str | None
    identity: tuple
    origins: list
    expanded: set

    def describe(self) -> dict:
        return {
            "constructor": self.constructor, "argument": self.argument,
            "at": f"{self.path}:{self.line}", "agent": self.agent,
        }


def _agent_name(call: ast.Call) -> ast.expr | None:
    for keyword in call.keywords:
        if keyword.arg == "name":
            return keyword.value
    return call.args[0] if call.args else None


def _sink(module: Module, call: ast.Call, keyword: ast.keyword, constructor: str) -> Sink:
    name = _agent_name(call)
    literal = name.value if isinstance(name, ast.Constant) and isinstance(name.value, str) else None
    family = "adk" if "google.adk" in constructor else "sdk"
    identity = (
        ("named", family, literal, keyword.arg) if literal is not None
        else ("site", module.path, module.scope_name(module.scope_of(call)), constructor, keyword.arg)
    )
    agent = repr(literal) if literal is not None else (f"name={_short(name)}" if name is not None else None)
    return Sink(module.path, call.lineno, constructor, keyword.arg, agent, identity, [], set())


class Walk:
    """Walk one capability argument backward to the lists and elements that reach it."""

    def __init__(self, side: Side, sink: Sink, name_parameter: tuple | None = None):
        self.side, self.sink, self.steps = side, sink, 0
        self.name_parameter = name_parameter

    def unread(self, module: Module, node: ast.AST, trail: Trail, reason: str) -> None:
        self.sink.origins.append(Origin("unread", module.path, getattr(node, "lineno", 0), trail, reason=reason))

    def expr(self, node: ast.expr, module: Module, scope: ast.AST, trail: Trail) -> None:
        key = (module.path, id(node))
        if key in trail.seen:
            return
        self.steps += 1
        if self.steps > _MAX_STEPS:
            self.unread(module, node, trail, "the walk stopped at its step limit")
            return
        trail = trail._replace(seen=trail.seen | {key})
        handler = self._HANDLERS.get(type(node))
        if handler is None:
            self.unread(module, node, trail, f"`{_short(node)}` was not read")
        else:
            handler(self, node, module, scope, trail)

    def _literal(self, node, module, scope, trail) -> None:
        self.sink.origins.append(Origin("list", module.path, node.lineno, trail, node))
        for element in node.elts:
            if isinstance(element, ast.Starred):
                before = len(self.sink.origins)
                self.expr(element.value, module, scope, trail.hop(module.path, element, "unpacked into the list"))
                added = self.sink.origins[before:]
                if added and all(origin.kind != "unread" for origin in added):
                    self.sink.expanded.add((module.path, element.lineno, element.col_offset))

    def _starred(self, node, module, scope, trail) -> None:
        self.expr(node.value, module, scope, trail.hop(module.path, node, "unpacked"))

    def _binop(self, node, module, scope, trail) -> None:
        if not isinstance(node.op, ast.Add):
            self.unread(module, node, trail, f"`{_short(node)}` was not read")
            return
        for side in (node.left, node.right):
            self.expr(side, module, scope, trail.hop(module.path, side, "concatenated"))

    def _ifexp(self, node, module, scope, trail) -> None:
        test = _short(node.test)
        self.expr(node.body, module, scope, trail.hop(module.path, node.body, "when true", conditions=(f"if {test}",)))
        self.expr(node.orelse, module, scope,
                  trail.hop(module.path, node.orelse, "when false", conditions=(f"if not ({test})",)))

    def _boolop(self, node, module, scope, trail) -> None:
        for value in node.values:
            self.expr(value, module, scope, trail.hop(module.path, value, f"operand of `{_short(node)}`"))

    def _comprehension(self, node, module, scope, trail) -> None:
        if len(node.generators) != 1:
            self.unread(module, node, trail, f"`{_short(node)}` was not read")
            return
        generator = node.generators[0]
        same = isinstance(node.elt, ast.Name) and isinstance(generator.target, ast.Name) \
            and node.elt.id == generator.target.id
        text = "filtered by a comprehension" if same else f"each element becomes `{_short(node.elt)}`"
        conditions = tuple(f"if {_short(test)}" for test in generator.ifs)
        self.expr(generator.iter, module, scope, trail.hop(module.path, node, text, conditions=conditions))

    def _constant(self, node, module, scope, trail) -> None:
        if node.value is not None:
            self.unread(module, node, trail, f"`{_short(node)}` was not read")

    def _call(self, node, module, scope, trail) -> None:
        if isinstance(node.func, ast.Name) and node.func.id in {"list", "tuple"} \
                and len(node.args) == 1 and not node.keywords:
            self.expr(node.args[0], module, scope, trail.hop(module.path, node, f"copied by `{node.func.id}()`"))
            return
        callee = self._callable(module, scope, node.func)
        if callee is None or trail.depth >= _MAX_HOPS:
            self.unread(module, node, trail, f"the result of `{_short(node.func)}(...)` was not read")
            return
        callee_module, function = callee
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
                and node.func.value.id == "self":
            self._subclass_bindings(module.class_of(scope), node.func.attr, trail)
        returns = [ret for ret in _scope_nodes(function) if isinstance(ret, ast.Return) and ret.value is not None]
        if not returns:
            self.unread(module, node, trail, f"`{_short(node.func)}` returns no list that was read")
        for ret in returns:
            self.expr(ret.value, callee_module, function, trail.hop(
                callee_module.path, ret, f"returned by `{callee_module.qualnames[function]}`", far=True,
                conditions=_conditions(callee_module, ret, function),
            ))

    def _callable(self, module: Module, scope: ast.AST, func: ast.expr):
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "self":
            owner = module.class_of(scope) if isinstance(scope, _FUNCTIONS) else None
            method = _method(owner, func.attr) if owner else None
            return (module, method) if method else None
        target = _call_target(self.side, module, func, scope=scope)
        target_module = self.side.module(target[0]) if target else None
        node = target_module.toplevel.get(target[1]) if target_module else None
        return (target_module, node) if isinstance(node, _FUNCTIONS) else None

    def _name(self, node, module, scope, trail) -> None:
        if isinstance(scope, _FUNCTIONS) and self._local(node.id, module, scope, trail):
            return
        entries = module.scope_imports(scope)[1]
        local = isinstance(scope, _FUNCTIONS) and entries is not module.local_imports \
            and node.id in entries and node.id not in module.local_imports
        if not local and self._bindings(node.id, module, module.tree, trail):
            return
        imported = _imported(self.side, module, node.id, scope)
        if imported and imported[0] == "name" and trail.depth < _MAX_HOPS:
            target = self.side.module(imported[1])
            if target is not None:
                statement = entries[node.id][4]
                self.expr(ast.Name(id=imported[2], lineno=statement.lineno), target, target.tree,
                          trail.hop(module.path, statement, f"imported from `{imported[1]}`", far=True))
                return
        self.unread(module, node, trail, f"`{node.id}` was not read")

    def _local(self, name: str, module: Module, function: ast.AST, trail: Trail) -> bool:
        if any(isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names
               for node in _scope_nodes(function)):
            return False
        found = self._bindings(name, module, function, trail)
        parameter = _parameter(function, name)
        if parameter is not None:
            self._parameter(name, parameter, module, function, trail)
        return found or parameter is not None

    def _bindings(self, name: str, module: Module, scope: ast.AST, trail: Trail) -> bool:
        found = False
        for node in _scope_nodes(scope):
            found |= self._binding(node, name, module, scope, trail)
        return found

    def _binding(self, node: ast.AST, name: str, module: Module, scope: ast.AST, trail: Trail) -> bool:
        conditions = ()
        value, text = _assigned(node, name)
        if value is None and text is None:
            mutation = _mutation(node, name)
            if mutation is None:
                return False
            value, text = mutation
        conditions = _conditions(module, node, scope)
        hopped = trail.hop(module.path, node, text, conditions=conditions)
        if value is None:
            self.unread(module, node, hopped, text)
        elif text.endswith(".append(...)`") or text.endswith(".insert(...)`"):
            self.sink.origins.append(Origin("element", module.path, value.lineno, hopped, value))
        else:
            self.expr(value, module, scope, hopped)
        return True

    def _parameter(self, name: str, parameter: tuple, module: Module, function: ast.AST, trail: Trail) -> None:
        kind, default = parameter
        qualname = module.qualnames[function]
        if kind != "plain":
            self.unread(module, function, trail, f"`{name}` collects `{kind}` arguments of `{qualname}`")
            return
        if default is not None:
            self.expr(default, module, module.scope_of(function),
                      trail.hop(module.path, default, f"default of parameter `{name}` of `{qualname}`"))
        if trail.depth >= _MAX_HOPS:
            self.unread(module, function, trail, f"callers of `{qualname}` were not read (hop limit)")
            return
        callers = _callers(self.side, module, function)
        if not callers:
            self.unread(module, function, trail, f"no caller of `{qualname}` was read")
        elif len(callers) > _MAX_CALLERS:
            self.unread(module, function, trail,
                        f"callers of `{qualname}` beyond the first {_MAX_CALLERS} were not read")
        for where in _callers_elsewhere(self.side, module, function, callers) if callers else ():
            self.unread(module, function, trail, f"callers of `{qualname}` {where} were not read")
        for caller_module, call in callers[:_MAX_CALLERS]:
            self._argument(name, module, function, caller_module, call, trail)

    def _argument(self, name, module, function, caller_module, call, trail) -> None:
        qualname = module.qualnames[function]
        argument = _argument(call, function, name, module.class_of(function) is not None)
        caller_scope = caller_module.scope_of(call)
        hopped = trail.hop(caller_module.path, call, f"passed as `{name}` to `{qualname}`", far=True,
                           conditions=_conditions(caller_module, call, caller_scope))
        if self.name_parameter and self.name_parameter[0] is function and hopped.agent is None:
            named = _argument(call, function, self.name_parameter[1], module.class_of(function) is not None)
            if isinstance(named, ast.Constant) and isinstance(named.value, str):
                hopped = hopped._replace(agent=repr(named.value))
        if argument is _UNREAD:
            self.unread(caller_module, call, hopped, f"the call to `{qualname}` unpacks its arguments")
        elif argument is not None:
            self.expr(argument, caller_module, caller_scope, hopped)

    def _attribute(self, node, module, scope, trail) -> None:
        value = node.value
        if isinstance(value, ast.Name) and value.id == "self" and isinstance(scope, _FUNCTIONS):
            owner = module.class_of(scope)
            if owner is not None and self._self_attribute(owner, node.attr, module, trail):
                self._subclass_bindings(owner, node.attr, trail)
                return
        elif isinstance(value, ast.Name) and trail.depth < _MAX_HOPS:
            imported = _imported(self.side, module, value.id, scope)
            target = self.side.module(imported[1]) if imported and imported[0] == "module" else None
            if target is not None:
                hopped = trail.hop(module.path, node, f"read from module `{imported[1]}`", far=True)
                self.expr(ast.Name(id=node.attr, lineno=node.lineno), target, target.tree, hopped)
                return
        self.unread(module, node, trail, f"`{_short(node)}` was not read")

    def _self_attribute(self, owner: ast.ClassDef, attr: str, module: Module, trail: Trail) -> bool:
        found = False
        for method in owner.body:
            if isinstance(method, _FUNCTIONS) and method.args.args:
                own = method.args.args[0].arg
                for node in _scope_nodes(method):
                    found |= self._attribute_binding(node, own, attr, module, method, trail)
            elif (value := _assigned(method, attr)[0]) is not None:
                found = True
                self.expr(value, module, module.tree,
                          trail.hop(module.path, method, f"class attribute `{owner.name}.{attr}`"))
        for base in owner.bases:
            target = _call_target(self.side, module, base)
            base_module = self.side.module(target[0]) if target else None
            base_class = base_module.toplevel.get(target[1]) if base_module else None
            if isinstance(base_class, ast.ClassDef) and trail.depth >= _MAX_HOPS:
                self.unread(module, base, trail, f"base class `{base_class.name}` was not read (hop limit)")
            elif isinstance(base_class, ast.ClassDef):
                hopped = trail._replace(depth=trail.depth + 1)
                found |= self._self_attribute(base_class, attr, base_module, hopped)
        return found

    def _subclass_bindings(self, owner: ast.ClassDef, attr: str, trail: Trail) -> None:
        """Record each repository subclass of ``owner`` that binds ``attr`` again: ``self`` may be one."""
        for sub_module, sub in _subclasses(self.side, owner):
            if _binds(sub, attr):
                self.unread(sub_module, sub, trail, f"`{attr}` in subclass `{sub.name}` was not read")

    def _attribute_binding(self, node, own: str, attr: str, module: Module, method, trail: Trail) -> bool:
        target = _self_target(node, own, attr)
        if target is None:
            return False
        value, text = target
        hopped = trail.hop(module.path, node, text, conditions=_conditions(module, node, method))
        if value is None:
            self.unread(module, node, hopped, text)
        elif text.endswith(".append(...)`") or text.endswith(".insert(...)`"):
            self.sink.origins.append(Origin("element", module.path, value.lineno, hopped, value))
        else:
            self.expr(value, module, method, hopped)
        return True

    _HANDLERS = {
        ast.List: _literal, ast.Tuple: _literal, ast.Set: _literal, ast.Starred: _starred,
        ast.BinOp: _binop, ast.IfExp: _ifexp, ast.BoolOp: _boolop, ast.ListComp: _comprehension,
        ast.GeneratorExp: _comprehension, ast.SetComp: _comprehension, ast.Constant: _constant,
        ast.Call: _call, ast.Name: _name, ast.Attribute: _attribute,
    }


_UNREAD = object()
_ADDERS = {"append", "insert", "extend"}
_CHANGERS = {"remove", "pop", "clear", "discard", "sort", "reverse"}


def _assigned(node: ast.AST, name: str) -> tuple:
    """(value, hop text) when ``node`` binds ``name``; (None, reason) when it binds it unreadably."""
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == name:
                return node.value, f"assigned to `{name}`"
            if isinstance(target, (ast.Tuple, ast.List)) and any(
                    isinstance(el, ast.Name) and el.id == name for el in ast.walk(target)):
                return None, f"`{name}` is unpacked from `{_short(node.value)}`"
    elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and isinstance(node.target, ast.Name) \
            and node.target.id == name and node.value is not None:
        return node.value, f"assigned to `{name}`"
    elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
        return (node.value, f"extended by `{name} +=`") if isinstance(node.op, ast.Add) \
            else (None, f"`{name}` is changed by an operator")
    elif isinstance(node, (ast.For, ast.AsyncFor, ast.With, ast.AsyncWith)) and any(
            isinstance(el, ast.Name) and el.id == name for el in ast.walk(
                node.target if isinstance(node, (ast.For, ast.AsyncFor)) else ast.Tuple(
                    elts=[item.optional_vars for item in node.items if item.optional_vars]))):
        return None, f"`{name}` is bound by a loop or context manager"
    return None, None


def _mutation(node: ast.AST, name: str) -> tuple | None:
    """(element or list, hop text) for an in-place change of ``name``; (None, reason) when unread."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
            and isinstance(node.func.value, ast.Name) and node.func.value.id == name:
        return _method_mutation(node, name)
    if isinstance(node, (ast.Assign, ast.AugAssign, ast.Delete)):
        targets = node.targets if isinstance(node, (ast.Assign, ast.Delete)) else [node.target]
        for target in targets:
            if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) and target.value.id == name:
                return None, f"`{name}` is changed by item assignment"
    return None


def _method_mutation(call: ast.Call, label: str) -> tuple | None:
    method = call.func.attr
    if method in _ADDERS and call.args and not call.keywords:
        element = call.args[-1] if method == "insert" else call.args[0]
        text = "extended by" if method == "extend" else "added by"
        return element, f"{text} `{label}.{method}(...)`"
    if method in _CHANGERS:
        return None, f"`{label}` is changed in place by `{method}`"
    return None


def _self_target(node: ast.AST, own: str, attr: str) -> tuple | None:
    def is_self(target):
        return isinstance(target, ast.Attribute) and target.attr == attr \
            and isinstance(target.value, ast.Name) and target.value.id == own

    label = f"{own}.{attr}"
    if isinstance(node, ast.Assign) and any(is_self(target) for target in node.targets):
        return node.value, f"assigned to `{label}`"
    if isinstance(node, ast.AnnAssign) and is_self(node.target) and node.value is not None:
        return node.value, f"assigned to `{label}`"
    if isinstance(node, ast.AugAssign) and is_self(node.target):
        return (node.value, f"extended by `{label} +=`") if isinstance(node.op, ast.Add) \
            else (None, f"`{label}` is changed by an operator")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and is_self(node.func.value):
        return _method_mutation(node, label)
    return None


def _parameter(function: ast.AST, name: str) -> tuple | None:
    arguments = function.args
    if arguments.vararg and arguments.vararg.arg == name:
        return ("*args", None)
    if arguments.kwarg and arguments.kwarg.arg == name:
        return ("**kwargs", None)
    positional = [*arguments.posonlyargs, *arguments.args]
    defaults = [None] * (len(positional) - len(arguments.defaults)) + list(arguments.defaults)
    pairs = [*zip(positional, defaults, strict=True), *zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True)]
    for arg, default in pairs:
        if arg.arg == name:
            return ("plain", default)
    return None


def _argument(call: ast.Call, function: ast.AST, name: str, method: bool):
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    positional = [arg.arg for arg in (*function.args.posonlyargs, *function.args.args)]
    if method and positional:
        positional = positional[1:]
    if name not in positional:
        return _UNREAD if any(keyword.arg is None for keyword in call.keywords) else None
    index = positional.index(name)
    if any(isinstance(arg, ast.Starred) for arg in call.args[: index + 1]):
        return _UNREAD
    if index < len(call.args):
        return call.args[index]
    return _UNREAD if any(keyword.arg is None for keyword in call.keywords) else None


def _method(owner: ast.ClassDef, name: str) -> ast.AST | None:
    return next((node for node in owner.body if isinstance(node, _FUNCTIONS) and node.name == name), None)


def _callers(side: Side, module: Module, function: ast.AST) -> list:
    key = (module.path, module.qualnames[function])
    if key not in side.callers:
        side.callers[key] = _find_callers(side, module, function)
    return side.callers[key]


def _find_callers(side: Side, module: Module, function: ast.AST) -> list:
    owner = module.class_of(function)
    if owner is not None and function.name != "__init__":
        return [
            (module, node) for method in owner.body if isinstance(method, _FUNCTIONS)
            for node in _scope_nodes(method)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == function.name and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
        ]
    if owner is not None:
        target, word = (module.path, owner.name), owner.name
    elif module.parents.get(function) is module.tree:
        target, word = (module.path, function.name), function.name
    else:
        scope = module.scope_of(function)
        return [(module, node) for node in _scope_nodes(scope) if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name) and node.func.id == function.name]
    found = []
    for path in sorted({module.path, *side.grep(word, word=True)}):
        caller = side.module(path)
        if caller is None:
            continue
        found += [(caller, node) for node in ast.walk(caller.tree) if isinstance(node, ast.Call)
                  and _call_target(side, caller, node.func, scope=caller.scope_of(node)) == target]
    return found


def _callers_elsewhere(side: Side, module: Module, function: ast.AST, callers: list) -> list[str]:
    """Where a method's callers can be that ``_find_callers`` does not read."""
    owner = module.class_of(function)
    if owner is None:
        return []
    if function.name == "__init__":
        return [f"through subclass `{sub.name}`" for _module, sub in _subclasses(side, owner)]
    read = {id(call) for _module, call in callers}
    for path in side.grep(function.name, word=True):
        caller = side.module(path)
        if caller is not None and any(
                isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == function.name and id(node) not in read for node in ast.walk(caller.tree)):
            return [f"outside `{owner.name}`"]
    return []


def _subclasses(side: Side, owner: ast.ClassDef) -> list[tuple[Module, ast.ClassDef]]:
    """Repository classes that name ``owner``, or one of these, as a base (matched by name)."""
    if id(owner) in side.subclasses:
        return side.subclasses[id(owner)]
    found: list[tuple[Module, ast.ClassDef]] = []
    names, queue = {owner.name}, [owner.name]
    while queue:
        name = queue.pop(0)
        for path in side.grep(name, word=True):
            module = side.module(path)
            for node in ast.walk(module.tree) if module is not None else ():
                if isinstance(node, ast.ClassDef) and node is not owner and all(
                        node is not other for _module, other in found) and any(
                        getattr(base, "id", getattr(base, "attr", None)) == name for base in node.bases):
                    found.append((module, node))
                    if node.name not in names:
                        names.add(node.name)
                        queue.append(node.name)
    side.subclasses[id(owner)] = found
    return found


def _binds(owner: ast.ClassDef, attr: str) -> bool:
    """Whether a class defines ``attr`` or binds or changes ``self.<attr>`` in one of its methods."""
    for item in owner.body:
        if isinstance(item, _FUNCTIONS) and (item.name == attr or item.args.args and any(
                _self_target(node, item.args.args[0].arg, attr) is not None for node in _scope_nodes(item))):
            return True
        if not isinstance(item, _FUNCTIONS) and _assigned(item, attr) != (None, None):
            return True
    return False


def _sinks(side: Side, module: Module, subclasses: set[str]) -> list[Sink]:
    sinks = []
    for node in ast.walk(module.tree):
        if not isinstance(node, ast.Call):
            continue
        constructor = _constructor(side, module, node, subclasses)
        if constructor is None:
            continue
        for keyword in node.keywords:
            if keyword.arg in _CAPABILITIES:
                sink = _sink(module, node, keyword, constructor)
                scope = module.scope_of(node)
                walk = Walk(side, sink, _name_parameter(node, scope))
                walk.expr(keyword.value, module, scope, Trail().hop(module.path, keyword.value, f"`{keyword.arg}=`"))
                _after_construction(walk, module, node, keyword.arg, scope)
                sinks.append(sink)
    return sinks


def _name_parameter(call: ast.Call, scope: ast.AST) -> tuple | None:
    """(function, parameter) when the agent's name is a parameter of the function that builds it."""
    name = _agent_name(call)
    if isinstance(name, ast.Name) and isinstance(scope, _FUNCTIONS) and _parameter(scope, name.id):
        return scope, name.id
    return None


def _after_construction(walk: Walk, module: Module, call: ast.Call, argument: str, scope: ast.AST) -> None:
    """Changes to ``agent.<argument>`` after ``agent = Constructor(...)`` in the same scope."""
    parent = module.parents.get(call)
    if not (isinstance(parent, ast.Assign) and len(parent.targets) == 1 and isinstance(parent.targets[0], ast.Name)):
        return
    own = parent.targets[0].id
    for node in _scope_nodes(scope):
        target = _self_target(node, own, argument)
        if target is None:
            continue
        value, text = target
        trail = Trail().hop(module.path, node, text, conditions=_conditions(module, node, scope))
        if value is None:
            walk.unread(module, node, trail, text)
        elif text.endswith(".append(...)`") or text.endswith(".insert(...)`"):
            walk.sink.origins.append(Origin("element", module.path, value.lineno, trail, value))
        else:
            walk.expr(value, module, scope, trail)


class Scan(NamedTuple):
    sinks: list
    elements: list
    tools: dict


def _subclass_names(modules: list[Module]) -> list[str]:
    return sorted({node.name for module in modules for node in module.tree.body
                   if isinstance(node, ast.ClassDef) and _direct_base(module, node)})


def scan(side: Side) -> Scan:
    paths = {*side.grep(*_SDK_IMPORTS), *side.changed}
    modules = [m for path in sorted(paths) if (m := side.module(path)) is not None]
    subclasses = _subclass_names(modules)
    if subclasses:
        extra = sorted(set(side.grep(*subclasses, word=True)) - paths)
        modules += [m for path in extra if (m := side.module(path)) is not None]
    sinks = [sink for module in modules for sink in _sinks(side, module, set(subclasses))]
    elements = [element for sink in sinks for element in _elements(side, sink)]
    return Scan(sinks, elements, _tools(side, modules, elements))


def _elements(side: Side, sink: Sink) -> list[dict]:
    found = []
    for origin in sink.origins:
        if origin.kind == "list":
            nodes = origin.node.elts
        elif origin.kind == "element":
            nodes = [origin.node]
        else:
            continue
        module = side.module(origin.path)
        for node in nodes:
            found.append({
                "sink": sink, "text": ast.unparse(node), "path": origin.path, "line": node.lineno,
                "end": node.end_lineno or node.lineno, "trail": origin.trail, "node": node,
                "role": (origin.path, module.scope_name(module.scope_of(node)), origin.trail.hops[-1][2]),
                "expanded": (origin.path, node.lineno, node.col_offset) in sink.expanded
                and isinstance(node, ast.Starred),
                "tool": _tool_function(side, module, node),
            })
    return found


def _tool_function(side: Side, module: Module, node: ast.expr) -> tuple[str, str] | None:
    scope = module.scope_of(node)
    if isinstance(node, ast.Call) and node.args and _wrapper(module, node.func, scope):
        node = node.args[0]
    elif isinstance(node, ast.Call):
        node = next((kw.value for kw in node.keywords
                     if kw.arg == "func" and _wrapper(module, node.func, scope)), None)
    if not isinstance(node, (ast.Name, ast.Attribute)):
        return None
    target = _call_target(side, module, node, scope=scope)
    target_module = side.module(target[0]) if target else None
    if target_module is not None and isinstance(target_module.toplevel.get(target[1]), _FUNCTIONS):
        return target
    return None


def _wrapper(module: Module, func: ast.expr, scope: ast.AST | None = None) -> bool:
    qualified = _CL._qualified(func, module.scope_imports(scope)[0])
    return qualified in _CL._WRAPPERS or qualified in _CL._DECORATORS


def _tools(side: Side, modules: list[Module], elements: list[dict]) -> dict:
    """Tool functions by (path, name): how each is a tool and the constructors that bind it."""
    tools: dict[tuple, dict] = {}

    def entry(key):
        return tools.setdefault(key, {"decorated": False, "wrapped": False, "sinks": []})

    for element in elements:
        if element["tool"] is not None:
            entry(element["tool"])["sinks"].append((element["sink"], element["trail"].agent))
    for module in modules:
        for node in ast.walk(module.tree):
            if isinstance(node, _FUNCTIONS) and module.parents.get(node) is module.tree and any(
                    _CL._qualified(dec.func if isinstance(dec, ast.Call) else dec, module.imports)
                    in _CL._DECORATORS for dec in node.decorator_list):
                entry((module.path, node.name))["decorated"] = True
            elif isinstance(node, ast.Call) and _wrapper(module, node.func, module.scope_of(node)) \
                    and (key := _tool_function(side, module, node)) is not None:
                entry(key)["wrapped"] = True
    return tools


def _touched(element: dict, changed: dict[str, set[int]]) -> bool:
    lines = changed.get(element["path"], set())
    if lines.intersection(range(element["line"], element["end"] + 1)):
        return True
    return any(line in changed.get(path, ()) for path, line, _text in element["trail"].hops)


def _not_read(sink: Sink | None) -> list[str]:
    if sink is None:
        return []
    return sorted({f"{origin.path}:{origin.line}: {origin.reason}" for origin in sink.origins if origin.kind == "unread"})


def _index(found: Scan) -> dict:
    index: dict[tuple, dict] = {}
    for sink in found.sinks:
        entry = index.setdefault(sink.identity, {"sinks": [], "texts": set(), "roles": set(), "names": set()})
        entry["sinks"].append(sink)
    for element in found.elements:
        entry = index[element["sink"].identity]
        entry["texts"].add(element["text"])
        entry["roles"].add(element["role"])
        if element["tool"] is not None:
            entry["names"].add(element["tool"][1])
    return index


def _reach(element: dict, other: dict | None) -> tuple[dict | None, str]:
    """The reach entry for a touched element, or None and why it is withheld."""
    sink = element["sink"]
    if other is None:
        other_side = "no constructor of this identity was read"
    elif element["text"] in other["texts"] or (element["tool"] and element["tool"][1] in other["names"]):
        return None, ""
    elif element["role"] in other["roles"]:
        other_side = "the same list was read"
    elif not any(_not_read(candidate) for candidate in other["sinks"]):
        other_side = "every list reaching this constructor was read"
    else:
        return None, "a list reaching this constructor on the other side was not read"
    hops = [f"{path}:{line}: {text}" for path, line, text in reversed(element["trail"].hops)]
    described = sink.describe()
    if element["trail"].agent is not None:
        described["agent"] = element["trail"].agent
    return {
        **described, "via": hops, "conditions": list(element["trail"].conditions),
        "other_side": other_side,
        "not_read": sorted({*_not_read(sink), *(item for s in (other or {}).get("sinks", ()) for item in _not_read(s))}),
    }, ""


def element_statements(sides: dict[str, Side], scans: dict[str, Scan]) -> tuple[list, list]:
    statements: dict[tuple, dict] = {}
    withheld: list[dict] = []
    for side, other, change in (("head", "base", "adds"), ("base", "head", "removes")):
        other_index = _index(scans[other])
        for element in scans[side].elements:
            if element["expanded"] or not _touched(element, sides[side].changed):
                continue
            reach, reason = _reach(element, other_index.get(element["sink"].identity))
            key = (side, element["path"], element["line"], element["text"])
            if reason:
                withheld.append({"side": side, "path": element["path"], "line": element["line"],
                                 "element": element["text"], "constructor_at": f"{element['sink'].path}:"
                                 f"{element['sink'].line}", "reason": reason})
            elif reach is not None:
                statement = statements.setdefault(key, {
                    "kind": "element", "change": change, "side": side, "element": element["text"],
                    "path": element["path"], "line": element["line"], "reaches": [],
                })
                if reach not in statement["reaches"]:
                    statement["reaches"].append(reach)
    return list(statements.values()), _unique(withheld)


def _unique(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for row in rows:
        key = json.dumps(row, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(row)
    return out


def body_statements(sides: dict[str, Side], scans: dict[str, Scan]) -> list[dict]:
    statements = []
    for path in sorted(set(sides["head"].changed) | set(sides["base"].changed)):
        head, base = sides["head"].module(path), sides["base"].module(path)
        if head is None or base is None:
            continue
        for name, node in sorted(head.toplevel.items()):
            before = base.toplevel.get(name)
            head_tool = scans["head"].tools.get((path, name))
            base_tool = scans["base"].tools.get((path, name))
            if not (isinstance(node, _FUNCTIONS) and isinstance(before, _FUNCTIONS) and head_tool and base_tool):
                continue
            line = _first_changed(node, sides["head"].changed.get(path, set()))
            old = _first_changed(before, sides["base"].changed.get(path, set()))
            if (line or old) and ast.dump(node) != ast.dump(before):
                statements.append(_body(path, name, node, line or node.lineno, head_tool))
    return statements


def _first_changed(node: ast.AST, changed: set[int]) -> int | None:
    start = min([node.lineno, *(dec.lineno for dec in node.decorator_list)])
    return min(changed.intersection(range(start, (node.end_lineno or node.lineno) + 1)), default=None)


def _body(path: str, name: str, node: ast.AST, line: int, tool: dict) -> dict:
    reaches = {
        (sink.identity, agent): {**sink.describe(), **({"agent": agent} if agent else {})}
        for sink, agent in tool["sinks"]
    }
    how = [kind for kind in ("decorated", "wrapped") if tool[kind]] + (["named in a list"] if reaches else [])
    return {
        "kind": "body", "change": "changes", "side": "head", "tool": name, "path": path, "line": line,
        "def_line": node.lineno, "tool_by": how, "reaches": [reaches[key] for key in sorted(reaches, key=repr)],
        "not_read": [] if reaches else [f"the agents that bind `{name}` were not read"],
    }


def _changed(repo: Path, base: str, head: str, unread: list) -> dict[str, dict[str, set[int]]]:
    changed: dict[str, dict[str, set[int]]] = {"base": {}, "head": {}}
    paths = _CL._git(repo, *_CL._DIFF, "--name-only", "-z", base, head, "--", "*.py")
    for raw in sorted(paths.split(b"\0")):
        path = os.fsdecode(raw)
        if not raw or is_test_path(path):
            continue
        try:
            patch = _CL._git(repo, *_CL._DIFF, "--text", "--unified=0", base, head, "--", f":(literal){path}")
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            unread.append({"path": path, "reason": "Could not read the diff for this file."})
            continue
        for side, lines in zip(("base", "head"), _CL._changed_lines(patch), strict=True):
            if lines:
                changed[side][path] = lines
    return changed


def inspect_member(member: dict, clones: Path) -> dict:
    slug, repository = member["slug"], member["repository"]
    base, head = member.get("merge_base"), member.get("head")
    row = {"slug": slug, "merge_base": base, "head": head, "statements": [], "withheld": [], "unread": []}
    if (
        not _CL._REPOSITORY.fullmatch(repository) or repository.split("/")[1] in {".", ".."}
        or not all(isinstance(ref, str) and _CL._SHA.fullmatch(ref) for ref in (base, head))
    ):
        return {**row, "status": "unavailable", "reason": "The repository or pinned refs are invalid."}
    repo = clones / repository.replace("/", "__")
    try:
        changed = _changed(repo, base, head, row["unread"])
        sides = {"base": Side(repo, base, changed["base"]), "head": Side(repo, head, changed["head"])}
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return {**row, "status": "unavailable", "reason": "The pinned Git diff could not be read."}
    scans = {name: scan(side) for name, side in sides.items()}
    elements, withheld = element_statements(sides, scans)
    statements = sorted([*elements, *body_statements(sides, scans)],
                        key=lambda s: (s["path"], s["line"], s["kind"], s["side"], s.get("element") or s["tool"]))
    for number, statement in enumerate(statements, 1):
        statement["id"] = f"{slug}#{number}"
    unread = row["unread"] + [{"path": path, "side": name, "reason": reason}
                              for name, side in sides.items() for path, reason in sorted(side.unread.items())]
    return {**row, "status": "partial" if unread else "read", "statements": statements,
            "withheld": sorted(withheld, key=lambda w: (w["side"], w["path"], w["line"], w["element"])),
            "unread": unread}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--clones", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args(argv)
    members = json.loads(args.corpus.read_bytes())["members"]
    with ThreadPoolExecutor(max(1, args.jobs)) as workers:
        results = list(workers.map(lambda member: inspect_member(member, args.clones), members))
    print(json.dumps(results, ensure_ascii=True, indent=2))
    return int(any(result["status"] == "unavailable" for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
