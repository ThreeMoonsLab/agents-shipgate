"""Where an agent goes that the evidence search does not follow (#1147, part 2).

A reader that cannot follow an agent names the first use it refused; the others
sit behind it. Answering that one (a ``Runner.run`` beside the construction)
must not answer them, so once a doubt about an agent is answered, every
appearance of the agent, and of every object that holds it, is looked at, and
each must be a form the search fully understands (#1250 review). Any other is a
caveat that names the line: it may take the agent to code the repository does
not hold, which may change its lists.

- In its own module the agent is followed from its construction: kept by plain
  names (in the module, or in a function, or a function's ``global`` name),
  given back by a function (every call of which then gives the agent, followed
  the same way; a function used any other way, decorated, a method or a module
  ``__getattr__`` is not followed), or dropped. Each use of a name that holds it
  must be the framework's own consumer, a read, an ``isinstance``-like question,
  a call that leaves its arguments alone, or an argument of a repository
  function every use of that parameter in which is one of these (looked into
  once per search, through every function it is handed on to).
- Anywhere else the agent may only be handed to the framework's own consumers
  (``application_evidence.escape_line``'s rule), whether it is imported by name
  or reached through a module object: the agent's module, a package on its
  path, or any module that binds one of these through any chain of imports.
  A function that gives the agent back is held to the same rule (``Runner.run(
  make())``). A module object used as a value, a star import of one, a
  namespace dunder of anything reached from one (``app.__dict__``,
  ``app.helper.__globals__``), a namespace call (``globals()``, ``vars()``) in
  a module that holds one, and a look into one (``getattr(app.helper, name)``)
  may each take any name; so may a package's own ``__getattr__`` giving back
  its submodule, under any name (a consumer call beside the construction would
  otherwise answer the reader's stop there and state what it withheld).
- A module loaded by a name built at run time (``__import__``,
  ``import_module(name)``, ``runpy``, ``sys.modules`` read other than by one
  literal key) may be any module that holds it, unless the name's literal
  start rules each of them out; ``exec`` and ``eval`` are the write search's.
- A tracked link whose name could be imported, and which leads to a module that
  holds the agent, to a directory above one, out of the repository, or
  anywhere the search cannot follow, is another way to import it.

An agent whose construction the comparison does not place keeps a caveat of its
own, since its uses cannot be told apart. Nothing here imports or runs
repository code.

What is read is bounded: at most ``_HELD_MODULES`` parsed modules, of at most
``_HELD_BYTES`` of source, are held at once, read in batches of that size and
let go oldest first; what a module does with another's names is kept, and read
once per search. A repository function's parameters are summarised once per
search, when its module is first read for one, and a question about one looks
at most ``_HELPER_LOOKS`` of them: past that, it is not followed.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from functools import cached_property
from pathlib import PurePosixPath
from typing import Any, NamedTuple

from agents_shipgate.cli.application_evidence import (
    MAX_LINKS,
    EvidenceIndex,
    Interference,
    _is_consumer,
    _member_of,
    _ModuleScan,
    _short,
    escape_line,
)
from agents_shipgate.inputs.list_expressions import BindingsAt, bindings_at, leaves_arguments_alone
from agents_shipgate.inputs.python_imports import ScopeIndex, _module_bindings
from agents_shipgate.inputs.python_static import dotted_name

#: What a value is put in, on its way to the call it is handed to.
_HOLDERS = (ast.List, ast.Tuple, ast.Set, ast.Starred, ast.keyword)
#: What reads a value that is in it, and keeps none.
_READS = (ast.Attribute, ast.Compare, ast.Expr, ast.FormattedValue, ast.If, ast.While, ast.Assert, ast.UnaryOp)
#: Built-in calls that ask about the object they are handed first, and keep
#: none of it; what they reach of its lists is the list detector's to find. Only
#: the first argument is asked: ``setattr(holder, "agent", agent)`` keeps it.
_ASKING_CALLS = frozenset({
    "isinstance", "issubclass", "type", "id", "bool", "hasattr", "getattr", "setattr", "delattr", "vars", "callable",
})
#: Reading calls that give back what they are handed.
_GIVE_BACK = frozenset({"min", "max", "copy.copy", "sorted", "list", "tuple", "set", "frozenset", "iter", "next", "reversed", "enumerate", "zip"})
#: Dunders that only name an object; any other (``__dict__``, ``__globals__``,
#: ``__getattribute__``, ``__spec__``) reaches a namespace, so any of its names.
_NAMING_DUNDERS = frozenset({"__name__", "__qualname__", "__doc__", "__annotations__", "__module__", "__file__", "__package__"})
#: Calls that look into the object they are handed first, by a name it is asked for.
_LOOKING_CALLS = frozenset({"getattr", "vars", "setattr", "delattr", "dir"})
#: Calls that give back the namespace of the module they are in (or a function's).
_NAMESPACE_CALLS = frozenset({"globals", "vars", "locals"})
#: The most parsed modules held at once (``_hold``), and the most source bytes
#: of them: a syntax tree, with its scopes, is tens to hundreds of times its
#: source.
_HELD_MODULES = 32
_HELD_BYTES = 2 * 1024 * 1024
#: A module object, of the agent's module or a package on its path, by a
#: spelling of it; or of another module that binds one, by ``file:<path>``.
_FILE = "file:"
#: The most repository-function parameters one question looks at (``_Helpers``).
_HELPER_LOOKS = 10_000
#: Suffixes a module file may have; a link whose name has none and is no package name is not imported.
_MODULE_SUFFIXES = (".py", ".pyw", ".pyc", ".pyd", ".so")


class _Edge(NamedTuple):
    """An argument handed to a repository function: its module, its name, its line (None: by its
    module-scope name), and the argument's position or keyword."""

    path: str
    function: str
    line: int | None
    position: int | str


def _dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__") and name not in _NAMING_DUNDERS


class _Module:
    """One module's uses of a name, and which of them are followed."""

    def __init__(self, path: str, tree: ast.Module, index: EvidenceIndex) -> None:
        self.path, self.tree, self.index = path, tree, index
        self.scan = _ModuleScan(path, tree, index.local_roots, index.modules)
        self.scan._bind_imports()
        self.scopes = ScopeIndex(tree)
        self.parents = self.scopes.parents

    @cached_property
    def bindings(self) -> dict[str, list[Any]]:
        """The module's own bindings, read only when a use asks (most of a module's never does)."""

        return _module_bindings(self.tree)[0]

    @cached_property
    def lookup(self) -> BindingsAt:
        return bindings_at(self.scopes, self.bindings)

    @cached_property
    def loads(self) -> dict[str, list[ast.Name]]:
        """Every load of each name, wherever it is."""

        found: dict[str, list[ast.Name]] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                found.setdefault(node.id, []).append(node)
        return found

    def constructs(self, func: ast.expr) -> bool:
        """A call of the framework's agent constructor, or of a class named like one: what the reader placed."""

        func = func.value if isinstance(func, ast.Subscript) else func
        return self.scan._is_constructor(func) or (dotted_name(func) or "").rsplit(".", 1)[-1].endswith("Agent")

    def first_construction(self) -> int:
        """The first line that may build an agent, where the comparison placed none: what to point at."""

        lines = [node.lineno for node in ast.walk(self.tree) if isinstance(node, ast.Call) and self.constructs(node.func)]
        return min(lines, default=1)

    def function_of(self, node: ast.AST) -> ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | None:
        """The function ``node`` is in, or None at module scope (a class body or a comprehension is in its function)."""

        current = self.parents.get(node)
        # Ends: each step climbs to the node's one parent.
        while current is not None and not isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            current = self.parents.get(current)
        return current

    def declared(self, function: ast.AST) -> tuple[set[str], set[str]]:
        """The names a function declares ``global``, and ``nonlocal``."""

        _, declared_global, declared_nonlocal = self.scopes._scope(function)
        return declared_global, declared_nonlocal

    def module_loads(self, name: str) -> list[ast.Name]:
        """Every load of ``name`` that reads the module's own (no function binds it there)."""

        return [load for load in self.loads.get(name, []) if not self.scopes.enclosing_bindings(load, name)]

    def local_loads(self, binding: ast.AST, name: str) -> list[ast.Name]:
        """Every load of ``name`` that may read ``binding``."""

        return [load for load in self.loads.get(name, []) if binding in self.scopes.enclosing_bindings(load, name)]

    # -- what a value is handed to -------------------------------------------

    def handed(self, node: ast.expr) -> tuple[bool, list[_Edge]]:
        """Whether a value is an argument of a call that is followed; the repository functions that decide it."""

        value: ast.AST = node
        # Ends: each step climbs to the node's one parent.
        while isinstance(self.parents.get(value), _HOLDERS):
            value = self.parents[value]
        call = self.parents.get(value)
        if not isinstance(call, ast.Call) or call.func is value:
            return False, []
        if _is_consumer(self.scan, call.func):
            return True, []
        if isinstance(value, ast.Starred) or not (value is node or isinstance(value, ast.keyword) and value.value is node):
            return False, []  # In a container: only the framework's own takes it apart.
        name = dotted_name(call.func)
        if name in _ASKING_CALLS and not self.lookup(name, call) and call.args[:1] == [value]:
            return True, []
        if leaves_arguments_alone(call, self.lookup) and name not in _GIVE_BACK:
            return True, []
        edge = self._edge(call, value)
        return (True, [edge]) if edge is not None else (False, [])

    def _edge(self, call: ast.Call, value: ast.AST) -> _Edge | None:
        """The repository function a call is of, and where the value is among its arguments; None if not one."""

        if not isinstance(call.func, ast.Name):
            return None
        name = call.func.id
        position: int | str
        if isinstance(value, ast.keyword):
            if value.arg is None:
                return None
            position = value.arg
        else:
            before = call.args[: call.args.index(value)]  # type: ignore[arg-type]
            if any(isinstance(arg, ast.Starred) for arg in before):
                return None
            position = len(before)
        found = self.lookup(name, call)
        if len(found) != 1:
            return None
        node, statement = found[0]
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            return _Edge(self.path, node.name, node.lineno, position)
        if isinstance(node, ast.alias) and isinstance(statement, ast.ImportFrom) and name in self.scan.imported:
            module, original, _ = self.scan.imported[name]
            paths = self.index.modules(module) if self.index.modules is not None else []
            if original and len(paths) == 1:
                return _Edge(paths[0], original, None, position)
        return None

    @cached_property
    def summaries(self) -> dict[tuple[str, int, str], tuple[bool, list[_Edge]]]:
        """For each parameter of each function: whether every use of it here is followed, and the functions it
        is handed on to. A parameter only read, asked about or handed to calls that are followed is."""

        found: dict[tuple[str, int, str], tuple[bool, list[_Edge]]] = {}
        for function in ast.walk(self.tree):
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            arguments = function.args
            for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs):
                followed, edges = True, []
                for load in self.local_loads(argument, argument.arg):
                    parent = self.parents.get(load)
                    if isinstance(parent, _READS):
                        continue
                    here, more = self.handed(load)
                    edges.extend(more)
                    if not here:
                        followed = False
                        break
                found[(function.name, function.lineno, argument.arg)] = (followed, edges)
        return found

    @cached_property
    def functions(self) -> dict[tuple[str, int | None], tuple[str, int, list[str], set[str]] | None]:
        """Each function by its name and line, and by its name alone where that is its one module-scope
        binding: its name, line, positional parameters and keyword ones; None for one decorated."""

        found: dict[tuple[str, int | None], tuple[str, int, list[str], set[str]] | None] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                arguments = node.args
                found[(node.name, node.lineno)] = None if node.decorator_list else (
                    node.name,
                    node.lineno,
                    [argument.arg for argument in (*arguments.posonlyargs, *arguments.args)],
                    {argument.arg for argument in (*arguments.args, *arguments.kwonlyargs)},
                )
        for name, defined in self.bindings.items():
            node = defined[0].node if len(defined) == 1 else None
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                found[(name, None)] = found.get((node.name, node.lineno))
        return found

    # -- another module ------------------------------------------------------

    def consumed(self, node: ast.AST) -> bool:
        """Whether a value is handed, as it is, to the framework's own consumer, or asked with ``isinstance``."""

        value = node
        # Ends: each step climbs to the node's one parent.
        while isinstance(self.parents.get(value), ast.List | ast.Tuple | ast.Starred | ast.keyword):
            value = self.parents[value]
        call = self.parents.get(value)
        if not isinstance(call, ast.Call) or call.func is value:
            return False
        if isinstance(call.func, ast.Name) and call.func.id == "isinstance" and call.args[:1] == [value]:
            return True
        return _is_consumer(self.scan, call.func)

    def looks_into(self, node: ast.AST) -> bool:
        """``getattr(node, …)``, ``vars(node)``, ``dir(node)``, … with the built-in."""

        call = self.parents.get(node)
        return (
            isinstance(call, ast.Call) and call.args[:1] == [node] and isinstance(call.func, ast.Name)
            and call.func.id in _LOOKING_CALLS and not self.lookup(call.func.id, call)
        )

    def dunder_after(self, node: ast.AST) -> ast.AST | None:
        """The first attribute of ``node``'s chain that reaches a namespace, if any."""

        current = node
        # Ends: each step climbs to the node's one parent.
        while isinstance(parent := self.parents.get(current), ast.Attribute) and parent.value is current:
            if _dunder(parent.attr):
                return parent
            current = parent
        return None

    def imported_uses(self, bound: str, alias: ast.alias) -> list[ast.Name]:
        """Every use of the name ``alias`` binds, a rebinding of it included: at module scope, or in the function that imports it."""

        return [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Name) and node.id == bound
            and (not (found := self.scopes.enclosing_bindings(node, node.id)) or alias in found)
        ]

    def namespace_calls(self) -> list[ast.Call]:
        """``globals()``, and ``vars()`` or ``locals()`` with no argument: the namespace they are in, as a value."""

        return [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _NAMESPACE_CALLS
            and not node.args and not node.keywords and not self.lookup(node.func.id, node)
        ]

    def module_uses(self, objects: _Objects) -> Iterable[tuple[str | None, str, ast.AST]]:
        """Each use here of a module object that holds the agent (``_Objects``) that the search does not follow.

        By the name of the agent's module it reaches and how (``value``, or
        ``called`` for a call whose result goes to a consumer), or None for
        a use that may take any of its names.
        """

        bound = objects.holders.get(self.path, {})
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                held = set(bound.get(node.id, ()))
                alias = self.scan._module_bound(node.id)
                held |= objects.of(alias) if alias else set()
            elif isinstance(node, ast.Call | ast.Subscript) and self.scan._dynamic_module(node):
                looked_up = self.scan._looked_up(node)
                held = objects.of(looked_up) if looked_up else set()
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name | ast.Attribute) and (
                    node.func.id if isinstance(node.func, ast.Name) else node.func.attr
                ) == "__import__":
                    literal = node.args[0] if node.args else None
                    if isinstance(literal, ast.Constant) and isinstance(literal.value, str) and objects.related(literal.value):
                        yield None, "value", node  # What it gives back is a package of it; not followed.
                    continue
            else:
                continue
            if not held:
                continue
            chain, top = [], node
            # Ends: each step climbs to the node's one parent.
            while isinstance(parent := self.parents.get(top), ast.Attribute) and parent.value is top:
                chain.append(parent.attr)
                top = parent
            yield from self._object_use(node, held, chain, objects)

    def _object_use(
        self, node: ast.AST, held: set[str], chain: list[str], objects: _Objects
    ) -> Iterable[tuple[str | None, str, ast.AST]]:
        """Follow ``node``'s attribute ``chain`` through the module objects it may hold.

        Ends: each step takes one attribute of the finite chain, and each
        object steps to a finite set of others.
        """

        reported: set[int] = set()
        pending = [(member, 0) for member in sorted(held)]
        while pending:
            member, depth = pending.pop()
            at = _climb(self.parents, node, depth)
            if depth == len(chain):
                if id(at) not in reported:
                    reported.add(id(at))
                    yield None, "value", at  # The object itself, as a value.
                continue
            attribute = chain[depth]
            step = _climb(self.parents, node, depth + 1)
            if _dunder(attribute):
                if id(step) not in reported:
                    reported.add(id(step))
                    yield None, "value", step  # Its namespace: any of its names.
                continue
            if attribute in _NAMING_DUNDERS:
                continue  # A name only (``__name__``).
            following = objects.step(member, attribute) if member != objects.agent_module else set()
            if following:
                pending.extend((other, depth + 1) for other in following)
            else:
                yield from self._named_attribute(step, attribute, member == objects.agent_module, reported)

    def _named_attribute(
        self, step: ast.AST, attribute: str, of_agent_module: bool, reported: set[int]
    ) -> Iterable[tuple[str | None, str, ast.AST]]:
        """Another name of a module that holds it: a function, a class or a value of that module, whose namespace a
        dunder or a look into it reaches; of the agent's module, by that name, unless it goes to a consumer."""

        looked = self.dunder_after(step) or (step if self.looks_into(step) else None)
        if looked is not None:
            if id(looked) not in reported:
                reported.add(id(looked))
                yield None, "value", looked
        elif of_agent_module and not self.consumed(step):
            parent = self.parents.get(step)
            called = isinstance(parent, ast.Call) and parent.func is step and self.consumed(parent)
            yield attribute, "called" if called else "value", step

class _Flow:
    """Where the agent built at ``line`` goes in its own module (#1250 review).

    From its construction: a value kept by plain names (each of whose loads is
    then followed), given back by a function (each call of which is then the
    agent), or dropped; any other use is checked by ``_Module.handed``. Ends: a
    value, a binding and a function are each taken once, out of the module's
    finite nodes.
    """

    def __init__(self, module: _Module, names: set[str], line: int) -> None:
        self.module = module
        #: Uses the search does not follow.
        self.bad: list[ast.AST] = []
        #: Uses followed only if the repository functions they are handed to are.
        self.helper_uses: list[tuple[ast.AST, list[_Edge]]] = []
        #: The module's names that hold the agent, and those of its functions that give it back.
        self.module_names: set[str] = set()
        self.builders: set[str] = set()
        self._seen: set[int] = set()
        self._pending: list[ast.AST] = [
            node for node in ast.walk(module.tree)
            if isinstance(node, ast.Call) and node.lineno == line and module.constructs(node.func)
        ]
        if not self._pending:
            # The reader's line names no construction the search knows: what is assigned there.
            self._pending = [
                node.value for node in ast.walk(module.tree)
                if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None
                and node.value.lineno <= line <= (node.value.end_lineno or node.value.lineno)
            ]
        #: Whether its construction was found at all.
        self.placed = bool(self._pending)
        # Ends: see the class docstring.
        while self._pending:
            node = self._pending.pop()
            if id(node) not in self._seen:
                self._seen.add(id(node))
                self._value(node)

    def _value(self, value: ast.AST) -> None:
        module = self.module
        parent = module.parents.get(value)
        if isinstance(parent, ast.Await | ast.BoolOp) or isinstance(parent, ast.IfExp) and value is not parent.test:
            self._pending.append(parent)
        elif isinstance(parent, ast.NamedExpr) and parent.value is value:
            self._bind(parent.target)
            self._pending.append(parent)
        elif isinstance(parent, ast.Assign | ast.AnnAssign) and parent.value is value:
            self._assigned(value, parent)
        elif isinstance(parent, ast.Return):
            self._builder(value)
        elif not isinstance(parent, _READS):  # Not built and dropped (an expression statement), nor read.
            followed, edges = module.handed(value)  # type: ignore[arg-type]
            if not followed:
                self.bad.append(value)
            elif edges:
                self.helper_uses.append((value, edges))

    def _assigned(self, value: ast.AST, statement: ast.Assign | ast.AnnAssign) -> None:
        """The agent assigned: to plain names, each followed; to anything else, for whoever holds that."""

        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
        if isinstance(self.module.parents.get(statement), ast.ClassDef) or not all(isinstance(target, ast.Name) for target in targets):
            self.bad.append(value)  # A class's attribute, or unpacked or stored.
            return
        for target in targets:
            self._bind(target)

    def _bind(self, target: ast.expr) -> None:
        """A name the agent is bound to: each load of it is the agent."""

        module = self.module
        if not isinstance(target, ast.Name):
            self.bad.append(target)
            return
        function = module.function_of(target)
        if function is None or target.id in module.declared(function)[0]:
            self._module_name(target.id)
        elif target.id in module.declared(function)[1]:
            self.bad.append(target)  # Another function's name.
        else:
            self._pending.extend(module.local_loads(target, target.id))

    def _module_name(self, name: str) -> None:
        if name not in self.module_names:
            self.module_names.add(name)
            self._pending.extend(self.module.module_loads(name))

    def _builder(self, value: ast.AST) -> None:
        """A function that gives the agent back: each call of it is the agent; any other use of it is not followed."""

        module = self.module
        function = module.function_of(value)
        if (
            not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef)
            or function.decorator_list
            or isinstance(module.parents.get(function), ast.ClassDef)
            or function.name in {"__getattr__", "__dir__"}
            or any(isinstance(node, ast.Yield | ast.YieldFrom) for node in ast.walk(function))
        ):
            self.bad.append(value)  # A lambda, a method, a decorated function, a generator or a module's own lookup.
            return
        if id(function) in self._seen:
            return
        self._seen.add(id(function))
        outer = module.function_of(function)
        if outer is None:
            self.builders.add(function.name)
            references = module.module_loads(function.name)
        else:
            references = module.local_loads(function, function.name)
        if not references:
            self.bad.append(value)  # Given back to callers the search does not see.
        for reference in references:
            parent = module.parents.get(reference)
            if isinstance(parent, ast.Call) and parent.func is reference:
                self._pending.append(parent)
            else:
                self.bad.append(reference)


class _Helpers:
    """The repository functions an agent is handed to, looked into once per search.

    A parameter is followed when every use of it in its function is, and every
    function it is handed on to is: all parameters reachable from it are fine
    on their own (the greatest fixpoint, so a cycle of them is followed). Each
    module is read once for every parameter of its functions; a question looks
    at most ``_HELPER_LOOKS`` parameters, and past that it is not followed.
    """

    def __init__(self, index: EvidenceIndex) -> None:
        self.index = index
        #: ``module -> (its parameters' summaries, its functions)``, read once; None if it cannot be read.
        self.tables: dict[str, tuple[dict[tuple[str, int, str], tuple[bool, list[_Edge]]], dict[Any, Any]] | None] = {}
        self.resolved: dict[_Edge, tuple[str, str, int, str] | None] = {}
        self.verdicts: dict[tuple[str, str, int, str], bool] = {}

    def _table(self, path: str) -> tuple[dict[tuple[str, int, str], tuple[bool, list[_Edge]]], dict[Any, Any]] | None:
        if path not in self.tables:
            module = _module(self.index, path)
            self.tables[path] = (module.summaries, module.functions) if module is not None else None
        return self.tables[path]

    def fine(self, edges: list[_Edge]) -> bool:
        return all(self._fine(edge) for edge in edges)

    def _fine(self, edge: _Edge) -> bool:
        start = self._resolve(edge)
        if start is None:
            return False
        if start in self.verdicts:
            return self.verdicts[start]
        seen: set[tuple[str, str, int, str]] = set()
        frontier = [start]
        verdict = True
        # Ends: each parameter is entered once, and at most ``_HELPER_LOOKS`` are.
        while frontier and verdict:
            key = frontier.pop()
            if key in seen or self.verdicts.get(key) is True:
                continue
            seen.add(key)
            if len(seen) > _HELPER_LOOKS or self.verdicts.get(key) is False:
                verdict = False
                break
            followed, edges = self._summary(key)
            resolved = [self._resolve(other) for other in edges]
            if not followed or None in resolved:
                self.verdicts[key] = False
                verdict = False
                break
            frontier.extend(other for other in resolved if other is not None)
        if verdict:
            self.verdicts.update(dict.fromkeys(seen, True))
        else:
            self.verdicts[start] = False
        return verdict

    def _resolve(self, edge: _Edge) -> tuple[str, str, int, str] | None:
        if edge not in self.resolved:
            table = self._table(edge.path)
            found = table[1].get((edge.function, edge.line)) if table is not None else None
            key = None
            if found is not None:
                name, line, positional, keywords = found
                if isinstance(edge.position, int):
                    parameter = positional[edge.position] if edge.position < len(positional) else None
                else:
                    parameter = edge.position if edge.position in keywords else None
                key = (edge.path, name, line, parameter) if parameter is not None else None
            self.resolved[edge] = key
        return self.resolved[edge]

    def _summary(self, key: tuple[str, str, int, str]) -> tuple[bool, list[_Edge]]:
        table = self._table(key[0])
        return table[0].get(key[1:], (False, [])) if table is not None else (False, [])


class _Objects:
    """The module objects that hold the agent's module ``path``, and how each leads to it.

    The agent's module and each package on its path, by a spelling of them;
    and every module that binds one of these, by ``file:<path>``, through any
    chain of imports (``import pkg.app`` binds ``pkg``; ``from main import
    app`` binds what ``main`` binds). Ends: a module is looked at again only
    when a module it imports gains a binding, and bindings only grow, out of a
    finite set.
    """

    def __init__(self, index: EvidenceIndex, path: str) -> None:
        self.index, self.path = index, path
        self.spelled = _spellings(path)
        self.agent_module = next(iter(sorted(self.spelled)))
        #: ``module path -> name -> the objects it may hold``.
        self.holders: dict[str, dict[str, set[str]]] = {}
        pending = sorted(index.import_binds.keys() | index.name_imports.keys())
        # Ends: see the class docstring.
        while pending:
            module = pending.pop()
            if self._bind(module):
                pending.extend(sorted(index.imported_by.get(module, ())))
        known = set(index.paths) | set(index.import_binds)
        packages = [
            str(parent / "__init__.py") for parent in PurePosixPath(path).parents if str(parent) != "."
        ]
        #: Every module file that holds it: the agent's, the packages' on its path, and each that binds one.
        self.files = {path, *(package for package in packages if package in known), *self.holders}
        #: What an import may call any of them.
        self.spellings = {spelling for file in self.files for spelling in _spellings(file) if not spelling.startswith("/")}

    def kind(self, dotted: str) -> str | None:
        """``agent`` for a spelling of the agent's module, ``package`` for one of a package on its path."""

        if dotted in self.spelled:
            return "agent"
        separator = "/" if dotted.startswith("/") else "."
        return "package" if any(form.startswith(dotted + separator) for form in self.spelled) else None

    def of(self, dotted: str) -> set[str]:
        """The objects a module spelled ``dotted`` may be."""

        if self.kind(dotted) == "agent":
            return {self.agent_module}
        found = {dotted} if self.kind(dotted) else set()
        assert self.index.modules is not None
        return found | {f"{_FILE}{file}" for file in self.index.modules(dotted) if file in self.holders}

    def step(self, member: str, attribute: str) -> set[str]:
        """What ``member.attribute`` may be, of these objects."""

        if member.startswith(_FILE):
            return set(self.holders.get(member.removeprefix(_FILE), {}).get(attribute, ()))
        found = self.of(_member_of(member, [attribute]))
        assert self.index.modules is not None
        for file in self.index.modules(member):
            found |= self.holders.get(file, {}).get(attribute, set())  # What the package's ``__init__`` binds.
        return found

    def related(self, name: str, *, start: bool = False) -> bool:
        """Whether a module named ``name`` (only its start, if ``start``) may be one of them, or a package
        of one: by a spelling of one, by a name under one, or installed under a prefix."""

        name = name.replace(":", ".")
        for spelling in self.spellings:
            if spelling.startswith(name) if start else (
                name == spelling or spelling.startswith(name + ".") or name.endswith("." + spelling)
                or f".{spelling}." in f".{name}."
            ):
                return True
            if name.startswith(spelling + "."):
                return True
        if start:
            first = name.split(".", 1)[0]
            return "." not in name or first not in self.index.local_roots
        return False

    def loaders(self) -> list[Interference]:
        """Where a module may be loaded by a name built at run time that may be one of them (#1250 review)."""

        found = []
        for module, sites in sorted(self.index.loader_sites.items()):
            for line, how, literal, start in sites:
                if literal is not None and how not in {"__import__", "run_module", "resolve_name", "locate"}:
                    related = True  # Loaded by a path or a spec: which module, not known.
                elif literal is not None:
                    related = self.related(literal)
                else:
                    related = start is None or self.related(start, start=True)
                if related:
                    named = f"loads {literal!r}" if literal is not None else "loads a module by a name built at run time"
                    found.append(Interference("use", module, line, f"{named} ({how}), which may be one that holds it"))
        return found

    def _bind(self, module: str) -> bool:
        """Add what ``module`` binds to these objects; whether it gained one."""

        assert self.index.modules is not None
        # Only a module that already binds one is a holder: not this one, while it is being looked at.
        bound = {name: set(members) for name, members in self.holders.get(module, {}).items()}
        before = sum(len(members) for members in bound.values())
        for name, targets in self.index.import_binds.get(module, {}).items():
            for target in targets:
                bound.setdefault(name, set()).update(self.of(target))
        for name, source, original in self.index.name_imports.get(module, []):
            for file in self.index.modules(source):
                bound.setdefault(name, set()).update(self.holders.get(file, {}).get(original, set()))
        bound = {name: members for name, members in bound.items() if members}
        if bound:
            self.holders[module] = bound
        return sum(len(members) for members in bound.values()) > before


def _climb(parents: dict[ast.AST, ast.AST], node: ast.AST, steps: int) -> ast.AST:
    for _ in range(steps):
        node = parents[node]
    return node


def _spellings(path: str) -> set[str]:
    """What an import may call the module at ``path``: each dotted suffix, and its path from the root."""

    pure = PurePosixPath(path)
    parts = [*pure.parent.parts, pure.stem] if pure.name != "__init__.py" else list(pure.parent.parts)
    return {".".join(parts[start:]) for start in range(len(parts))} | {"/" + "/".join(parts)}


def _spans(statement: ast.stmt, line: int | None) -> bool:
    return line is not None and statement.lineno <= line <= (statement.end_lineno or statement.lineno)


def unfollowed_uses(index: EvidenceIndex, path: str, names: set[str], line: int | None) -> list[Interference]:
    """Where the agent of module ``path`` called ``names``, built at ``line``, goes that the search does not follow."""

    try:
        module = _module(index, path)
        if module is None:
            return [Interference("use", path, line or 1, "builds it in a module the search could not read again")]
        if line is None:
            # Its construction is not placed (two of one name, or none spelled):
            # which use is this agent's cannot be told (#1250 review). Placed at
            # the module's first construction, the reader's own place for it.
            return [
                Interference(
                    "use", path, module.first_construction(),
                    "builds it where the comparison does not place its construction, so its uses are not followed",
                )
            ]
        flow = _Flow(module, names, line)
        if not flow.placed:
            return [Interference("use", path, line, "builds it where the search finds no construction, so its uses are not followed")]
        helpers = _memo(index, "helpers", lambda: _Helpers(index))
        found = [_use(path, node, module) for node in flow.bad]
        found.extend(_use(path, node, module) for node, edges in flow.helper_uses if not helpers.fine(edges))
        objects = _memo(index, ("objects", path), lambda: _Objects(index, path))
        found.extend(_through_links(index, path, line, objects.files))
        found.extend(_memo(index, ("loaders", path), objects.loaders))
        found.extend(_elsewhere(index, path, objects, flow))
    except RecursionError:
        return [Interference("use", path, line or 1, "is used in code nested too deeply to follow")]
    return sorted(set(found), key=lambda item: (item.path, item.line, item.text))


def _memo(index: EvidenceIndex, key: Any, build: Any) -> Any:
    """What one search keeps of ``key``, built once."""

    if key not in index.memo:
        index.memo[key] = build()
    return index.memo[key]


def _elsewhere(index: EvidenceIndex, path: str, objects: _Objects, flow: _Flow) -> list[Interference]:
    """What every module that holds the agent's module, or imports one, does with it that the search does not follow."""

    importers = _importers(index, objects)
    for batch in _batches(index, [importer for importer in importers if (importer, path) not in index.uses]):
        _prefetch(index, batch)
        for importer in batch:
            index.uses[importer, path] = _imports(index, importer, path, objects)
    return [
        item
        for importer in importers
        for name, how, item in index.uses[importer, path]
        if name is None or name in flow.module_names or name in flow.builders and how == "value"
    ]


def _through_links(index: EvidenceIndex, path: str, line: int, files: set[str]) -> list[Interference]:
    """Each tracked link, by a name an import may use, that leads to a module that holds the agent, to a
    directory above one, or where the search cannot follow it.

    Another way to import the module, which no import is matched to: whatever
    imports it that way is not looked at. A link not read, not followed within
    its bound, out of the repository (it may come back in) or in a loop may be
    one (#1250 review; #1148's design).
    """

    if len(index.links) > MAX_LINKS:
        return [Interference("use", path, line, f"may be imported through a link, and the repository holds more than {MAX_LINKS}")]
    found = []
    for link, target in sorted(index.linked().items()):
        if not _importable(link):
            continue
        if target is None:
            found.append(Interference("use", link, 1, "is a link the search could not follow inside the repository, which may lead to it"))
        elif target == "" or target in files or any(file.startswith(target + "/") for file in files):
            found.append(Interference("use", link, 1, f"is a link to {target or 'the root'}, through which it may be imported"))
    return found


def _importable(link: str) -> bool:
    """Whether an import may name the link: a package name, or a module name with a module's suffix."""

    name = PurePosixPath(link).name
    for suffix in _MODULE_SUFFIXES:
        if name.endswith(suffix):
            name = name[: -len(suffix)].split(".", 1)[0]
            break
    return name.isidentifier()


def _importers(index: EvidenceIndex, objects: _Objects) -> list[str]:
    """Every module that holds the agent's module, and every module that imports one of those: each is looked at."""

    found = set(objects.files)
    for file in objects.files:
        found |= index.imported_by.get(file, set())
    return sorted(found)


def _batches(index: EvidenceIndex, paths: list[str]) -> Iterable[list[str]]:
    """``paths`` in order, in batches that each fit the budget (one file at least)."""

    batch: list[str] = []
    size = 0
    for path in paths:
        if batch and (size + index.sizes.get(path, 0) > _HELD_BYTES or len(batch) >= _HELD_MODULES):
            yield batch
            batch, size = [], 0
        batch.append(path)
        size += index.sizes.get(path, 0)
    if batch:
        yield batch


def _prefetch(index: EvidenceIndex, paths: list[str]) -> None:
    """Read in one batch the modules of ``paths`` not held."""

    for path, tree in index.trees([path for path in paths if path not in index.read]).items():
        _hold(index, path, tree)


def _module(index: EvidenceIndex, path: str) -> _Module | None:
    """One module of the repository, parsed once while it is held."""

    if path not in index.read:
        _hold(index, path, index.trees([path]).get(path))
    return index.read.get(path)


def _hold(index: EvidenceIndex, path: str, tree: ast.Module | None) -> None:
    """Hold a parsed module, letting the oldest go past the budget: memory stays bounded however many are read."""

    module = None if tree is None else _Module(path, tree, index)
    index.read[path] = module
    held = sum(index.sizes.get(other, 0) for other in index.read)
    # Ends: each step lets one module go, and the one just held stays.
    while (held > _HELD_BYTES or len(index.read) > _HELD_MODULES) and len(index.read) > 1:
        oldest = next(iter(index.read))
        if oldest == path:
            break
        held -= index.sizes.get(oldest, 0)
        del index.read[oldest]


def _use(path: str, node: ast.AST, module: _Module) -> Interference:
    shown = statement = module.scopes.statement_of(node)
    if hasattr(statement, "body"):
        shown = node  # Not the whole of a block.
    return Interference("use", path, getattr(node, "lineno", 1), f"takes it where the search does not follow: {_short(shown)}")


def _imports(index: EvidenceIndex, importer: str, path: str, objects: _Objects) -> list[tuple[str | None, str, Interference]]:
    """Each use another module makes of a name of module ``path``, or of a module that holds it, that the search does not follow.

    By that name and how (``value``; ``called`` for a call of it whose result
    goes to a consumer), or None for a use that may take any of them: what
    each agent of the module is asked about is read once, whichever agent
    asks first.
    """

    return list(_imported(index, importer, path, objects))


def _imported(index: EvidenceIndex, importer: str, path: str, objects: _Objects) -> Iterable[tuple[str | None, str, Interference]]:
    module = _module(index, importer)
    if module is None:
        yield None, "value", Interference("use", importer, 1, "may use it, and the search could not read it again")
        return
    if index.modules is None:
        return
    for node in ast.walk(module.tree):
        if isinstance(node, ast.ImportFrom):
            yield from _from_import(index, importer, path, objects, module, node)
    yield from ((name, how, _use(importer, use, module)) for name, how, use in module.module_uses(objects))
    # Its own namespace, which holds what it imports, as a value.
    yield from ((None, "value", _use(importer, call, module)) for call in module.namespace_calls())


def _from_import(
    index: EvidenceIndex, importer: str, path: str, objects: _Objects, module: _Module, node: ast.ImportFrom
) -> Iterable[tuple[str | None, str, Interference]]:
    """What one ``from … import …`` does with a module that holds the agent: a name of it imported, or every name."""

    assert index.modules is not None
    source = module.scan._relative(node) if node.level else node.module or ""
    if path in index.modules(source):
        yield from _from_agent_module(index, importer, module, node)
        return
    if not objects.of(source):
        return
    for alias in node.names:
        if alias.name == "*" or _dunder(alias.name):
            # Every name of a module object that holds it, or its namespace.
            yield None, "value", Interference("use", importer, node.lineno, f"imports {alias.name} of {source.lstrip('/')}, which may hand it on")
        elif not any(objects.step(member, alias.name) for member in objects.of(source)):
            yield from _looked_into(importer, module, alias)


def _from_agent_module(
    index: EvidenceIndex, importer: str, module: _Module, node: ast.ImportFrom
) -> Iterable[tuple[str | None, str, Interference]]:
    """What one ``from <the agent's module> import …`` does with each name it imports."""

    for alias in node.names:
        if alias.name == "*" or _dunder(alias.name):
            yield None, "value", Interference("use", importer, node.lineno, f"imports {alias.name} of its module, and may hand it on")
            continue
        yield from _looked_into(importer, module, alias)
        if importer not in index.imported_paths and escape_line(module.tree, node.lineno, alias.name):
            continue  # It hands it to the framework's own consumers alone.
        # Anything else: the consumers' alone is not all it does, or another module imports this one.
        yielded = False
        for use in module.imported_uses(alias.asname or alias.name, alias):
            if module.consumed(use):
                continue
            parent = module.parents.get(use)
            called = isinstance(parent, ast.Call) and parent.func is use and module.consumed(parent)
            yield alias.name, "called" if called else "value", _use(importer, use, module)
            yielded = True
        if not yielded:
            yield alias.name, "value", Interference("use", importer, node.lineno, f"imports {alias.name}, and may hand it on")


def _looked_into(importer: str, module: _Module, alias: ast.alias) -> Iterable[tuple[str | None, str, Interference]]:
    """A name of a module that holds the agent, imported: a dunder of it or a look into it reaches that module's names."""

    for use in module.imported_uses(alias.asname or alias.name, alias):
        looked = module.dunder_after(use) or (use if module.looks_into(use) else None)
        if looked is not None:
            yield None, "value", _use(importer, looked, module)


__all__ = ["unfollowed_uses"]
