"""Where an agent goes that the evidence search does not follow (#1147, part 2).

A reader that cannot follow an agent names the first use it refused; the others
sit behind it. Answering that one (a ``Runner.run`` beside the construction)
must not answer them, so once a doubt about an agent is answered, every
expression that may evaluate to the agent, or to anything computed from it, is
classified by one function (``classify``), whose answer is one of:

- an allowed form, from the closed list ``_FORMS`` (each entry names why it
  keeps nothing of the agent, and has a test);
- a new agent value, which is classified the same way: an attribute or a
  method's result (but for the few read-only fields of ``READ_ONLY_FIELDS``), a
  subscript, an awaited value, a container that holds it, a copy, and a
  framework consumer's result (``Runner(agent=src)`` holds the agent;
  ``Runner.run_sync(src)`` gives back a result whose ``last_agent`` is it), a
  read-only built-in's result but for those that keep nothing (``_KEEPS_NOTHING``);
  a name it is assigned to, a loop or comprehension variable over it, or a
  function's every call where the function gives it back, a repository
  function it is handed to included;
- unknown, which is a caveat naming the line. Anything not on the list is
  unknown: the default branch.

In every module: the agent's own, every module that holds it (a module object of
its module, a package on its path, or any module that binds one of these, or
binds an agent value under any name, or a package on that one's path), and
every module that imports one of those. A module loaded by a name built at run
time, or through a tracked link, that may be one of them, is a caveat too. A
repository function an agent value is handed to is followed only if every use
of that parameter is (summarised once per module per search), and only if no
other module binds its name; no built-in or reader is followed once the
repository writes into ``builtins`` or a reader's module (``_READER_MODULES``).
Nothing here imports or runs repository code.

What is read is bounded: at most ``_HELD_MODULES`` parsed modules, of at most
``_HELD_BYTES`` of source, are held at once; a question about a repository
function looks at most ``_HELPER_LOOKS`` of its parameters, and past that it is
not followed.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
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
)
from agents_shipgate.inputs.list_expressions import (
    READ_ONLY_CALLS,
    BindingsAt,
    bindings_at,
    leaves_arguments_alone,
)
from agents_shipgate.inputs.python_imports import ScopeIndex, _module_bindings
from agents_shipgate.inputs.python_static import dotted_name

#: Fields read off an agent value that never hold the agent: what the model or its author wrote.
#: ``name`` and ``description`` are strings given at construction; ``final_output`` is a run's output,
#: ``content`` and ``text`` a message's, all produced by the model.
READ_ONLY_FIELDS = frozenset({"name", "description", "final_output", "content", "text"})
#: Dunders that only name an object; any other reaches a namespace, so any of its names.
_NAMING_DUNDERS = frozenset({"__name__", "__qualname__", "__doc__", "__annotations__", "__module__", "__file__", "__package__"})
#: Built-ins that ask about the object they are handed first, and keep none of it.
_ASKING = frozenset({"hasattr", "callable", "id", "type", "bool", "len"})
#: Built-ins that ask whether it is an instance or subclass of a class they are handed.
_CLASS_CHECKS = frozenset({"isinstance", "issubclass"})
#: Built-ins, and ``copy``'s and ``dataclasses``' functions, that give back what they are handed, its items, or
#: something built of them (a shallow copy shares its lists).
_GIVE_BACK = frozenset({
    "min", "max", "sorted", "list", "tuple", "set", "frozenset", "iter", "next", "reversed", "enumerate", "zip",
    "filter", "map", "sum", "copy.copy", "copy.deepcopy", "dataclasses.replace",
})
#: The read-only built-ins and readers whose result keeps nothing of what they are handed: a string, a number,
#: a truth value or None. Any other one ``leaves_arguments_alone`` takes for a reader gives it back.
_KEEPS_NOTHING = frozenset({
    "len", "print", "repr", "str", "bool", "id", "hash", "isinstance", "any", "all",
    "json.dumps", "pprint", "pprint.pprint", "pprint.pformat", "pformat",
})
#: Built-in type names, which an ``isinstance`` may test against.
_BUILTIN_TYPES = frozenset({"str", "int", "float", "bool", "bytes", "list", "tuple", "dict", "set", "frozenset", "type", "object"})
#: Calls that look into the object they are handed first, by a name it is asked for.
_LOOKING_CALLS = frozenset({"getattr", "vars", "setattr", "delattr", "dir"})
#: Calls that give back the namespace of the module they are in (or a function's).
_NAMESPACE_CALLS = frozenset({"globals", "vars", "locals"})
_HELD_MODULES = 32
_HELD_BYTES = 2 * 1024 * 1024
_FILE = "file:"
_HELPER_LOOKS = 10_000
_MODULE_SUFFIXES = (".py", ".pyw", ".pyc", ".pyd", ".so")


class _Edge(NamedTuple):
    """An agent value handed to a repository function: its module, its name, its line (None: by its
    module-scope name), and the argument's position or keyword."""

    path: str
    function: str
    line: int | None
    position: int | str


@dataclass(frozen=True)
class Verdict:
    """What one appearance of an agent value is (``classify``).

    ``form``: the entry of ``_FORMS`` that allowed it, or ``unknown``, or
    ``value`` (it is, or makes, the new agent values ``values``, binds the
    names ``binds``, or gives the agent back from ``builder``), or ``helper``
    (followed only if the repository functions ``edges`` are).
    """

    form: str
    values: tuple[ast.AST, ...] = ()
    binds: tuple[ast.expr, ...] = ()
    builder: ast.AST | None = None
    edges: tuple[_Edge, ...] = ()


UNKNOWN = Verdict("unknown")


def _allowed(form: str) -> Verdict:
    return Verdict(form)


def _value(*nodes: ast.AST) -> Verdict:
    return Verdict("value", values=nodes)


@dataclass
class Context:
    """What a classification may rely on: whether built-ins are what they say, and whether it is in a helper."""

    builtins_followed: bool = True
    #: The repository function whose parameter is followed (in a summary), or None.
    helper: ast.AST | None = None
    #: ``module -> names other modules may bind in it`` (None: any), from ``EvidenceIndex.external_bindings``.
    external: dict[str, set[str | None]] = field(default_factory=dict)


def _dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__") and name not in _NAMING_DUNDERS


def _literal(node: ast.AST | None) -> bool:
    """A literal: a constant, or a list, tuple, set or dict of them."""

    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.List | ast.Tuple | ast.Set):
        return all(_literal(item) for item in node.elts)
    if isinstance(node, ast.Dict):
        return all(_literal(item) for item in (*node.keys, *node.values) if item is not None)
    return False


class _Module:
    """One parsed module, its scopes, and where each binding is read."""

    def __init__(self, path: str, tree: ast.Module, index: EvidenceIndex) -> None:
        self.path, self.tree, self.index = path, tree, index
        self.scan = _ModuleScan(path, tree, index.local_roots, index.modules)
        self.scan._bind_imports()
        self.scopes = ScopeIndex(tree)
        self.parents = self.scopes.parents

    @cached_property
    def bindings(self) -> dict[str, list[Any]]:
        return _module_bindings(self.tree)[0]

    @cached_property
    def lookup(self) -> BindingsAt:
        return bindings_at(self.scopes, self.bindings)

    @cached_property
    def _reads(self) -> tuple[dict[int, list[ast.Name]], dict[str, list[ast.Name]]]:
        """Every load, by the binding it may read (one scope lookup each), and by name where it reads the module's own."""

        bound: dict[int, list[ast.Name]] = {}
        module: dict[str, list[ast.Name]] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                found = self.scopes.enclosing_bindings(node, node.id)
                if not found:
                    module.setdefault(node.id, []).append(node)
                for binding in found:
                    bound.setdefault(id(binding), []).append(node)
        return bound, module

    def module_loads(self, name: str) -> list[ast.Name]:
        return self._reads[1].get(name, [])

    def local_loads(self, binding: ast.AST) -> list[ast.Name]:
        return self._reads[0].get(id(binding), [])

    def constructs(self, func: ast.expr) -> bool:
        func = func.value if isinstance(func, ast.Subscript) else func
        return self.scan._is_constructor(func) or (dotted_name(func) or "").rsplit(".", 1)[-1].endswith("Agent")

    def first_construction(self) -> int:
        lines = [node.lineno for node in ast.walk(self.tree) if isinstance(node, ast.Call) and self.constructs(node.func)]
        return min(lines, default=1)

    def function_of(self, node: ast.AST) -> ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | None:
        current = self.parents.get(node)
        # Ends: each step climbs to the node's one parent.
        while current is not None and not isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            current = self.parents.get(current)
        return current

    def declared(self, function: ast.AST) -> tuple[set[str], set[str]]:
        _, declared_global, declared_nonlocal = self.scopes._scope(function)
        return declared_global, declared_nonlocal

    def builtin(self, name: str, site: ast.AST) -> bool:
        """Whether ``name`` at ``site`` is the built-in: nothing binds it there."""

        return not self.lookup(name, site)

    def framework_class(self, node: ast.expr) -> bool:
        """A class an ``isinstance`` may test against without handing it on: the framework's, or a built-in type."""

        if isinstance(node, ast.Tuple):
            return bool(node.elts) and all(self.framework_class(item) for item in node.elts)
        root = node
        # Ends: each step descends to an attribute's value.
        while isinstance(root, ast.Attribute):
            root = root.value
        if not isinstance(root, ast.Name):
            return False
        if root.id in self.scan.framework:
            return True
        return node is root and root.id in _BUILTIN_TYPES and self.builtin(root.id, node)

    def edge(self, call: ast.Call, value: ast.AST, context: Context) -> _Edge | None:
        """The repository function a call is of, and where the value is among its arguments; None if not one,
        or if other code may bind that function's name (#1250 review)."""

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
            target, original = self.path, node.name
            edge = _Edge(self.path, node.name, node.lineno, position)
        elif isinstance(node, ast.alias) and isinstance(statement, ast.ImportFrom) and name in self.scan.imported:
            module, original, _ = self.scan.imported[name]
            paths = self.index.modules(module) if self.index.modules is not None else []
            if not original or len(paths) != 1:
                return None
            target = paths[0]
            edge = _Edge(target, original, None, position)
        else:
            return None
        rebound = context.external.get(target, set()) | context.external.get("*", set())
        if None in rebound or original in rebound:
            return None  # Other code may give it another value.
        return edge

    @cached_property
    def functions(self) -> dict[tuple[str, int | None], tuple[str, int, list[str], set[str]] | None]:
        """Each function by its name and line, and by its name alone where that is its one module-scope binding."""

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

    def summaries(self, context: Context) -> dict[tuple[str, int, str], tuple[bool, list[_Edge], bool]]:
        """For each parameter of each function: whether every use of it there is followed, the functions it is
        handed on to, and whether the function may give it back. Linear in the module: each parameter's loads
        are looked up once (``_reads``)."""

        found: dict[tuple[str, int, str], tuple[bool, list[_Edge], bool]] = {}
        for function in ast.walk(self.tree):
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            helper = Context(context.builtins_followed, function, context.external)
            arguments = function.args
            for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs):
                flow = _Flow(self, [(load, "value") for load in self.local_loads(argument)], helper)
                edges = [edge for _, more in flow.helper_uses for edge in more]
                found[(function.name, function.lineno, argument.arg)] = (not flow.unknown, edges, flow.returns)
        return found

    # -- module objects --------------------------------------------------------

    def consumed(self, node: ast.AST) -> bool:
        value = node
        # Ends: each step climbs to the node's one parent.
        while isinstance(self.parents.get(value), ast.List | ast.Tuple | ast.Starred | ast.keyword):
            value = self.parents[value]
        call = self.parents.get(value)
        return isinstance(call, ast.Call) and call.func is not value and _is_consumer(self.scan, call.func)

    def looks_into(self, node: ast.AST) -> bool:
        call = self.parents.get(node)
        return (
            isinstance(call, ast.Call) and call.args[:1] == [node] and isinstance(call.func, ast.Name)
            and call.func.id in _LOOKING_CALLS and self.builtin(call.func.id, call)
        )

    def dunder_after(self, node: ast.AST) -> ast.AST | None:
        current = node
        # Ends: each step climbs to the node's one parent.
        while isinstance(parent := self.parents.get(current), ast.Attribute) and parent.value is current:
            if _dunder(parent.attr):
                return parent
            current = parent
        return None

    def imported_uses(self, bound: str, alias: ast.alias) -> list[ast.Name]:
        return [
            node for node in self.loads_of(bound)
            if not (found := self.scopes.enclosing_bindings(node, node.id)) or alias in found
        ]

    def loads_of(self, name: str) -> list[ast.Name]:
        return self._by_name.get(name, [])

    @cached_property
    def _by_name(self) -> dict[str, list[ast.Name]]:
        found: dict[str, list[ast.Name]] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                found.setdefault(node.id, []).append(node)
        return found

    def namespace_calls(self) -> list[ast.Call]:
        return [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _NAMESPACE_CALLS
            and not node.args and not node.keywords and self.builtin(node.func.id, node)
        ]

    def module_uses(self, objects: _Objects) -> Iterable[tuple[str | None, ast.AST]]:
        """Each use here of a module object that holds the agent: by the name of a module it reaches (an agent
        value of that module there, which the flow then follows), or None for a use that may take any name."""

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
                        yield None, node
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

    def _object_use(self, node: ast.AST, held: set[str], chain: list[str], objects: _Objects) -> Iterable[tuple[str | None, ast.AST]]:
        """Follow ``node``'s attribute ``chain`` through the module objects it may hold.

        Ends: each step takes one attribute of the finite chain, and each object steps to a finite set of others.
        """

        reported: set[int] = set()
        pending = [(member, 0) for member in sorted(held)]
        while pending:
            member, depth = pending.pop()
            at = _climb(self.parents, node, depth)
            if depth == len(chain):
                if id(at) not in reported:
                    reported.add(id(at))
                    yield None, at  # The object itself, as a value.
                continue
            step = _climb(self.parents, node, depth + 1)
            following, found = self._step(member, chain[depth], step, objects, reported)
            pending.extend((other, depth + 1) for other in following)
            yield from found

    def _step(
        self, member: str, attribute: str, step: ast.AST, objects: _Objects, reported: set[int]
    ) -> tuple[set[str], list[tuple[str | None, ast.AST]]]:
        """``member.attribute``: a namespace dunder (any name), a module object it steps to, or a name of that
        module, which the flow follows if it is an agent value; a dunder after it, or a look into it, reaches its
        module's names."""

        if _dunder(attribute):
            if id(step) in reported:
                return set(), []
            reported.add(id(step))
            return set(), [(None, step)]
        if attribute in _NAMING_DUNDERS:
            return set(), []
        following = objects.step(member, attribute) if member != objects.agent_module else set()
        if following:
            return following, []
        looked = self.dunder_after(step) or (step if self.looks_into(step) else None)
        if looked is not None:
            if id(looked) in reported:
                return set(), []
            reported.add(id(looked))
            return set(), [(None, looked)]
        file = objects.file_of(member)
        return set(), [] if file is None else [(f"{file}:{attribute}", step)]


# -- the one classifier --------------------------------------------------------


def _dropped(module: _Module, node: ast.AST, parent: Any, context: Context) -> Verdict:
    """An expression statement: the value is computed and not kept."""

    return _allowed("dropped")


def _through(module: _Module, node: ast.AST, parent: Any, context: Context) -> Verdict:
    """``await v``, ``v or w``: gives back the value (or one of them), followed as the value."""

    return _value(parent)


def _if_expression(module: _Module, node: ast.AST, parent: ast.IfExp, context: Context) -> Verdict:
    """``a if v else b`` asks the value's own truth; ``v if c else d`` gives it back, followed as the value."""

    return _allowed("truth") if node is parent.test else _value(parent)


def _walrus(module: _Module, node: ast.AST, parent: ast.NamedExpr, context: Context) -> Verdict:
    """``(x := v)`` binds the name, and gives the value back."""

    return Verdict("value", values=(parent,), binds=(parent.target,))


def _assigned(module: _Module, node: ast.AST, parent: ast.Assign | ast.AnnAssign, context: Context) -> Verdict:
    """``x = v`` binds the names, each followed; to anything else (an attribute, an item, a class's name), it is kept there."""

    targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
    if parent.value is not node or isinstance(module.parents.get(parent), ast.ClassDef):
        return UNKNOWN
    if not all(isinstance(target, ast.Name) for target in targets):
        return UNKNOWN
    return Verdict("value", binds=tuple(targets))


def _returned(module: _Module, node: ast.AST, parent: ast.Return, context: Context) -> Verdict:
    """``return v``: every call of the function is the value. In a repository function it is handed to, its own
    ``return`` gives it back to the call, followed there as the value; a function nested in it keeps it."""

    if context.helper is not None:
        return _allowed("returned") if module.function_of(parent) is context.helper else UNKNOWN
    return Verdict("value", builder=parent)


def _attribute(module: _Module, node: ast.AST, parent: ast.Attribute, context: Context) -> Verdict:
    """``v.name`` and the other read-only fields keep nothing of it; any other attribute or method is a new value."""

    if parent.value is not node or not isinstance(parent.ctx, ast.Load) or _dunder(parent.attr):
        return UNKNOWN
    if parent.attr in READ_ONLY_FIELDS:
        return _allowed("read-only field")
    return _value(parent)


def _subscript(module: _Module, node: ast.AST, parent: ast.Subscript, context: Context) -> Verdict:
    """``v[k]`` is a new value; used as a key, or stored into, it is handed on."""

    if parent.value is node and isinstance(parent.ctx, ast.Load):
        return _value(parent)
    return UNKNOWN


def _container(module: _Module, node: ast.AST, parent: Any, context: Context) -> Verdict:
    """``[v]``, ``(v,)``, ``{k: v}``: a container that holds it is a new value; as a dict key it is hashed and compared."""

    if isinstance(parent, ast.Dict) and node in parent.keys:
        return UNKNOWN
    return _value(parent)


def _starred(module: _Module, node: ast.AST, parent: ast.Starred, context: Context) -> Verdict:
    """``*v``: spread into a call, as an argument; into a container, the container."""

    outer = module.parents.get(parent)
    if isinstance(outer, ast.Call) and parent in outer.args:
        return _argument(module, outer, parent, context)
    return _value(parent)


def _compare(module: _Module, node: ast.AST, parent: ast.Compare, context: Context) -> Verdict:
    """``v is x`` calls nothing; ``v == "x"``, ``v in ("a",)`` against literals only call literals' methods.
    Anything else (``v == other``, ``v in registry``) may hand it to the other operand's code."""

    if all(isinstance(op, ast.Is | ast.IsNot) for op in parent.ops):
        return _allowed("identity")
    others = [operand for operand in (parent.left, *parent.comparators) if operand is not node]
    return _allowed("compared with literals") if all(_literal(operand) for operand in others) else UNKNOWN


def _unary(module: _Module, node: ast.AST, parent: ast.UnaryOp, context: Context) -> Verdict:
    """``not v`` asks its own truth; any other operator calls its own operator method, which may give anything back."""

    return _allowed("truth") if isinstance(parent.op, ast.Not) else UNKNOWN


def _tested(module: _Module, node: ast.AST, parent: Any, context: Context) -> Verdict:
    """``if v:``, ``while v:``, ``assert v``: asks its own truth."""

    return _allowed("truth") if node is parent.test else UNKNOWN


def _formatted(module: _Module, node: ast.AST, parent: ast.FormattedValue, context: Context) -> Verdict:
    """``f"{v}"``: its own ``__format__`` gives a string."""

    return _allowed("formatted") if node is parent.value else UNKNOWN


def _iterated(module: _Module, node: ast.AST, parent: ast.For | ast.AsyncFor | ast.comprehension, context: Context) -> Verdict:
    """``for x in v``: each item is a new value, bound to the loop's plain name; any other target keeps it there."""

    if node is parent.iter and isinstance(parent.target, ast.Name):
        return Verdict("value", binds=(parent.target,))
    return UNKNOWN


def _element(module: _Module, node: ast.AST, parent: Any, context: Context) -> Verdict:
    """``[v for …]``: a comprehension that gives it as an item is a container that holds it; as a key, handed on."""

    if isinstance(parent, ast.DictComp) and node is parent.key:
        return UNKNOWN
    return _value(parent)


def _entered(module: _Module, node: ast.AST, parent: ast.withitem, context: Context) -> Verdict:
    """``with v as x``: its own ``__enter__`` runs, and what it gives is bound to the plain name, followed."""

    if node is not parent.context_expr:
        return UNKNOWN
    if parent.optional_vars is None:
        return _allowed("entered")
    if isinstance(parent.optional_vars, ast.Name):
        return Verdict("value", binds=(parent.optional_vars,))
    return UNKNOWN


def _called(module: _Module, node: ast.AST, parent: ast.Call, context: Context) -> Verdict:
    """``v(…)`` or ``v.method(…)``: its own code; the result is a new value. As an argument: ``_argument``."""

    if parent.func is node:
        return _value(parent)
    return _argument(module, parent, node, context)


def _keyword(module: _Module, node: ast.AST, parent: ast.keyword, context: Context) -> Verdict:
    """``f(k=v)``: an argument (``_argument``); ``f(**v)`` spreads it, handed on."""

    call = module.parents.get(parent)
    if parent.arg is None or not isinstance(call, ast.Call):
        return UNKNOWN
    return _argument(module, call, parent, context)


def _argument(module: _Module, call: ast.Call, value: ast.AST, context: Context) -> Verdict:
    """An agent value as an argument. Allowed: the framework's own consumer (whose result is a new value),
    ``isinstance`` against the framework's or a built-in class, an asking built-in, a read-only built-in or
    standard-library reader whose other arguments are literals, and a repository function every use of
    that parameter in which is one of these. A built-in or copy that gives it back makes a new value."""

    if _is_consumer(module.scan, call.func):
        return _value(call)
    name = dotted_name(call.func)
    others = [item for item in (*call.args, *(keyword.value for keyword in call.keywords)) if item is not value and not (isinstance(value, ast.keyword) and item is value.value)]
    first = call.args[:1] == [value]
    head = (name or "").split(".", 1)[0]
    builtin = context.builtins_followed and isinstance(call.func, ast.Name) and module.builtin(head, call)
    if builtin and first and name in _CLASS_CHECKS:
        return _allowed("class check") if len(call.args) == 2 and module.framework_class(call.args[1]) and not call.keywords else UNKNOWN
    if builtin and first and name in _ASKING and all(_literal(item) for item in others):
        return _allowed("asked")
    if builtin and first and name == "getattr" and others and isinstance(others[0], ast.Constant) and all(_literal(item) for item in others):
        return _allowed("read-only field") if others[0].value in READ_ONLY_FIELDS else _value(call)
    if context.builtins_followed and name in _GIVE_BACK and all(_literal(item) for item in others) and (
        builtin or not isinstance(call.func, ast.Name) and _standard_import(module, call, head)
    ):
        return _value(call)
    if context.builtins_followed and leaves_arguments_alone(call, module.lookup):
        if not all(_literal(item) for item in others):
            return UNKNOWN
        # A logging method gives back None; a reader not on the list may give back what it reads.
        keeps_nothing = name in _KEEPS_NOTHING or name not in READ_ONLY_CALLS
        return _allowed("read-only call") if keeps_nothing and name not in _GIVE_BACK else _value(call)
    if isinstance(value, ast.Starred) or not (value in call.args or isinstance(value, ast.keyword)):
        return UNKNOWN
    edge = module.edge(call, value, context)
    return Verdict("helper", edges=(edge,)) if edge is not None else UNKNOWN


def _standard_import(module: _Module, call: ast.Call, head: str) -> bool:
    """``copy.copy`` / ``dataclasses.replace`` only when ``copy`` / ``dataclasses`` is the standard library's."""

    found = module.lookup(head, call)
    if len(found) != 1:
        return False
    node, statement = found[0]
    return isinstance(node, ast.alias) and isinstance(statement, ast.Import) and node.name == head and node.asname is None


#: The closed list: the parent node types an agent value may appear under, each with the function that decides
#: it. Any other parent is unknown (``classify``'s default).
_FORMS: dict[type, Callable[..., Verdict]] = {
    ast.Expr: _dropped,
    ast.Await: _through,
    ast.BoolOp: _through,
    ast.IfExp: _if_expression,
    ast.NamedExpr: _walrus,
    ast.Assign: _assigned,
    ast.AnnAssign: _assigned,
    ast.Return: _returned,
    ast.Attribute: _attribute,
    ast.Subscript: _subscript,
    ast.List: _container,
    ast.Tuple: _container,
    ast.Set: _container,
    ast.Dict: _container,
    ast.Starred: _starred,
    ast.Compare: _compare,
    ast.UnaryOp: _unary,
    ast.If: _tested,
    ast.While: _tested,
    ast.Assert: _tested,
    ast.FormattedValue: _formatted,
    ast.For: _iterated,
    ast.AsyncFor: _iterated,
    ast.comprehension: _iterated,
    ast.ListComp: _element,
    ast.SetComp: _element,
    ast.GeneratorExp: _element,
    ast.DictComp: _element,
    ast.withitem: _entered,
    ast.Call: _called,
    ast.keyword: _keyword,
}


def classify(module: _Module, node: ast.AST, context: Context) -> Verdict:
    """What one expression that may evaluate to an agent value is, by where it appears. The default is unknown."""

    parent = module.parents.get(node)
    handler = _FORMS.get(type(parent))
    return UNKNOWN if handler is None else handler(module, node, parent, context)


class _Flow:
    """Follow agent values in one module, from ``seeds``, with ``classify``.

    A seed is ``(node, "value")`` for an expression that is an agent value, or ``(node, "builder")`` for a load
    of a function that gives one back. Ends: a node, a binding and a function are each taken once, out of the
    module's finite nodes.
    """

    def __init__(
        self, module: _Module, seeds: list[tuple[ast.AST, str]], context: Context, helpers: _Helpers | None = None
    ) -> None:
        self.module, self.context, self.helpers = module, context, helpers
        #: Whether a value is given back by ``return`` (in a repository function it is handed to).
        self.returns = False
        self.unknown: list[ast.AST] = []
        self.helper_uses: list[tuple[ast.AST, tuple[_Edge, ...]]] = []
        self.module_names: set[str] = set()
        self.builders: set[str] = set()
        self._seen: set[int] = set()
        self._pending: list[ast.AST] = []
        for node, how in seeds:
            if how == "builder":
                self._reference(node)
            else:
                self._pending.append(node)
        # Ends: see the class docstring.
        while self._pending:
            node = self._pending.pop()
            if id(node) not in self._seen:
                self._seen.add(id(node))
                self._apply(node, classify(module, node, context))

    def _apply(self, node: ast.AST, verdict: Verdict) -> None:
        if verdict.form == "unknown":
            self.unknown.append(node)
        elif verdict.form == "returned":
            self.returns = True
        elif verdict.form == "helper":
            self.helper_uses.append((node, verdict.edges))
            call = node if isinstance(node, ast.Call) else self.module.parents.get(node)
            # Ends: each step climbs to the node's one parent.
            while call is not None and not isinstance(call, ast.Call):
                call = self.module.parents.get(call)
            # What the function gives back may be the value: in a summary, always taken so; else as its summary says.
            if call is not None and (self.helpers is None or self.helpers.returns(verdict.edges)):
                self._pending.append(call)
        self._pending.extend(verdict.values)
        for target in verdict.binds:
            self._bind(node, target)
        if verdict.builder is not None:
            self._builder(node)

    def _bind(self, value: ast.AST, target: ast.expr) -> None:
        module = self.module
        if not isinstance(target, ast.Name):
            self.unknown.append(value)
            return
        parent = module.parents.get(target)
        if isinstance(parent, ast.comprehension) and parent.target is target:
            self._pending.extend(module.local_loads(target))  # The comprehension's own scope, wherever it is.
            return
        function = module.function_of(target)
        if function is None or target.id in module.declared(function)[0]:
            if self.context.helper is not None:
                self.unknown.append(value)  # A repository function that keeps it in its module.
            elif target.id not in self.module_names:
                self.module_names.add(target.id)
                self._pending.extend(module.module_loads(target.id))
        elif target.id in module.declared(function)[1]:
            self.unknown.append(value)  # Another function's name.
        else:
            self._pending.extend(module.local_loads(target))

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
            self.unknown.append(value)
            return
        if id(function) in self._seen:
            return
        self._seen.add(id(function))
        if module.function_of(function) is None:
            self.builders.add(function.name)
            references = module.module_loads(function.name)
        else:
            references = module.local_loads(function)
        if not references:
            self.unknown.append(value)  # Given back to callers the search does not see.
        for reference in references:
            self._reference(reference)

    def _reference(self, reference: ast.AST) -> None:
        parent = self.module.parents.get(reference)
        if isinstance(parent, ast.Call) and parent.func is reference:
            self._pending.append(parent)
        else:
            self.unknown.append(reference)


class _Helpers:
    """The repository functions an agent value is handed to, looked into once per search.

    A parameter is followed when every use of it in its function is, and every function it is handed on to is:
    all parameters reachable from it are fine on their own (the greatest fixpoint). Each module is read once for
    every parameter of its functions; a question looks at most ``_HELPER_LOOKS`` parameters.
    """

    def __init__(self, index: EvidenceIndex, context: Context) -> None:
        self.index, self.context = index, context
        self.tables: dict[str, tuple[dict[tuple[str, int, str], tuple[bool, list[_Edge], bool]], dict[Any, Any]] | None] = {}
        self.resolved: dict[_Edge, tuple[str, str, int, str] | None] = {}
        self.verdicts: dict[tuple[str, str, int, str], bool] = {}

    def _table(self, path: str) -> tuple[dict[tuple[str, int, str], tuple[bool, list[_Edge], bool]], dict[Any, Any]] | None:
        if path not in self.tables:
            module = _module(self.index, path)
            self.tables[path] = (module.summaries(self.context), module.functions) if module is not None else None
        return self.tables[path]

    def fine(self, edges: Iterable[_Edge]) -> bool:
        return all(self._fine(edge) for edge in edges)

    def returns(self, edges: Iterable[_Edge]) -> bool:
        """Whether a function an agent value is handed to may give it back (an unresolved one may)."""

        for edge in edges:
            key = self._resolve(edge)
            if key is None or self._summary(key)[2]:
                return True
        return False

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
            followed, edges, _ = self._summary(key)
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

    def _summary(self, key: tuple[str, str, int, str]) -> tuple[bool, list[_Edge], bool]:
        table = self._table(key[0])
        return table[0].get(key[1:], (False, [], True)) if table is not None else (False, [], True)


class _Objects:
    """The module objects that hold the agent's module ``path``, and how each leads to it.

    The agent's module and each package on its path, by a spelling of them; and every module that binds one of
    these, by ``file:<path>``, through any chain of imports. Ends: a module is looked at again only when a module
    it imports gains a binding, and bindings only grow, out of a finite set.
    """

    def __init__(self, index: EvidenceIndex, path: str) -> None:
        self.index, self.path = index, path
        self.spelled = _spellings(path)
        self.agent_module = next(iter(sorted(self.spelled)))
        self.holders: dict[str, dict[str, set[str]]] = {}
        #: Modules that bind an agent value by name (the search sets it): their module objects hold it too.
        self.value_holders: set[str] = set()
        #: The module files an analysis asked about, while one runs (``_Search._analyse``).
        self.consulted: set[str] | None = None
        known = set(index.paths) | set(index.import_binds)
        self._known = known
        #: While the holders are found, packages are those on the agent's own path (``kind``).
        self.files: set[str] = set()
        self._packages: tuple[frozenset[str], set[str]] | None = None
        pending = sorted(index.import_binds.keys() | index.name_imports.keys())
        # Ends: see the class docstring.
        while pending:
            module = pending.pop()
            if self._bind(module):
                pending.extend(sorted(index.imported_by.get(module, ())))
        packages = [str(parent / "__init__.py") for parent in PurePosixPath(path).parents if str(parent) != "."]
        self.files = {path, *(package for package in packages if package in known), *self.holders}
        self._packages = None

    def spellings(self, files: Iterable[str]) -> set[str]:
        return {spelling for file in files for spelling in _spellings(file) if not spelling.startswith("/")}

    def packages_of(self, files: Iterable[str]) -> set[str]:
        """The regular packages the repository holds on the path of each of ``files``."""

        found = set()
        for file in files:
            for parent in PurePosixPath(file).parents:
                package = str(parent / "__init__.py")
                if str(parent) != "." and package in self._known and package != file:
                    found.add(package)
        return found

    def kind(self, dotted: str) -> str | None:
        """``agent`` for a spelling of the agent's module; ``package`` for one of a package on the path of any
        module that holds it (#1250 round 8: a module that binds an agent value by name too)."""

        if dotted in self.spelled:
            return "agent"
        key = frozenset(self.value_holders)
        if self._packages is None or self._packages[0] != key:
            prefixes: set[str] = set()
            for form in {*self.spelled, *self.spellings({*self.files, *self.value_holders} - {self.path})}:
                separator = "/" if form.startswith("/") else "."
                parts = form.split(separator)
                prefixes.update(separator.join(parts[:end]) for end in range(1, len(parts)))
            self._packages = (key, prefixes - {""})
        return "package" if dotted in self._packages[1] else None

    def of(self, dotted: str) -> set[str]:
        if self.kind(dotted) == "agent":
            return {self.agent_module}
        found = {dotted} if self.kind(dotted) else set()
        assert self.index.modules is not None
        files = self.index.modules(dotted)
        if self.consulted is not None:
            self.consulted.update(files)
        return found | {f"{_FILE}{file}" for file in files if file in self.holders or file in self.value_holders}

    def file_of(self, member: str) -> str | None:
        """The module file an object is, if it is one module: the agent's module, or a ``file:`` holder."""

        if member == self.agent_module:
            return self.path
        return member.removeprefix(_FILE) if member.startswith(_FILE) else None

    def step(self, member: str, attribute: str) -> set[str]:
        if member.startswith(_FILE):
            return set(self.holders.get(member.removeprefix(_FILE), {}).get(attribute, ()))
        return self.of(_member_of(member, [attribute]))

    def related(self, name: str, *, start: bool = False, files: Iterable[str] = ()) -> bool:
        """Whether a module named ``name`` (only its start, if ``start``) may be one that holds the agent."""

        name = name.replace(":", ".")
        files = {*self.files, *self.value_holders, *files}
        spellings = self.spellings(files)
        full = {spelling for spelling in spellings if "/" + spelling.replace(".", "/") in {"/" + PurePosixPath(file).with_suffix("").as_posix().removesuffix("/__init__") for file in files}}
        for spelling in spellings:
            if start and (spelling.startswith(name) or name.startswith(spelling + ".")):
                return True
            if not start and (name == spelling or spelling.startswith(name + ".") or name.startswith(spelling + ".")):
                return True
        if not start and any(name.endswith("." + spelling) or f".{spelling}." in f".{name}." for spelling in full):
            return True
        if start:
            first = name.split(".", 1)[0]
            return "." not in name or first not in self.index.local_roots
        return False

    def loaders(self, files: Iterable[str]) -> list[Interference]:
        found = []
        files = set(files)
        for module, sites in sorted(self.index.loader_sites.items()):
            for line, how, literal, start in sites:
                if literal is not None and how not in {"__import__", "run_module", "resolve_name", "locate"}:
                    related = True
                elif literal is not None:
                    related = self.related(literal, files=files)
                else:
                    related = start is None or self.related(start, start=True, files=files)
                if related:
                    named = f"loads {literal!r}" if literal is not None else "loads a module by a name built at run time"
                    found.append(Interference("use", module, line, f"{named} ({how}), which may be one that holds it"))
        return found

    def _bind(self, module: str) -> bool:
        assert self.index.modules is not None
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
    pure = PurePosixPath(path)
    parts = [*pure.parent.parts, pure.stem] if pure.name != "__init__.py" else list(pure.parent.parts)
    return {".".join(parts[start:]) for start in range(len(parts))} | {"/" + "/".join(parts)}


#: Modules whose functions ``leaves_arguments_alone`` takes for readers: a write into one of them, or into
#: ``builtins``, and no built-in or reader is what it says.
_READER_MODULES = frozenset({"builtins", "__builtins__", "json", "pprint", "copy", "logging", "dataclasses"})


def context_of(index: EvidenceIndex) -> Context:
    """What every classification of a search relies on (#1250 review)."""

    rewritten = any(text.split(".", 1)[0] in _READER_MODULES for _, _, text in index.foreign_writes)
    return Context(builtins_followed=not rewritten, external=index.external_bindings)


class _Search:
    """Every appearance of the agent of module ``path`` built at ``line``, in every module that holds it or
    imports one that does, classified; and the loaders and links that may reach one of them.

    Ends: a module is analysed again only when a module it read the names of, imports, or imports a package above,
    gains an agent name; and the names of each module only grow (a name once a value stays one), out of a finite
    set.
    """

    def __init__(self, index: EvidenceIndex, path: str, module: _Module, line: int) -> None:
        self.index, self.path, self.module, self.line = index, path, module, line
        self.context = context_of(index)
        self.helpers = _memo(index, "helpers", lambda: _Helpers(index, self.context))
        self.objects: _Objects = _memo(index, ("objects", path), lambda: _Objects(index, path))
        seeds: list[tuple[ast.AST, str]] = [
            (node, "value") for node in ast.walk(module.tree)
            if isinstance(node, ast.Call) and node.lineno == line and module.constructs(node.func)
        ]
        if not seeds:
            seeds = [
                (node.value, "value") for node in ast.walk(module.tree)
                if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None
                and node.value.lineno <= line <= (node.value.end_lineno or node.value.lineno)
            ]
        self.placed = bool(seeds)
        self.found: list[Interference] = []
        #: ``module -> name -> "value" or "builder"``: what binds an agent value there.
        self.names: dict[str, dict[str, str]] = {}
        if self.placed:
            flow = _Flow(module, seeds, self.context, self.helpers)
            self.found.extend(self._caveats(path, module, flow))
            self.names[path] = self._exported(flow)

    def _caveats(self, path: str, module: _Module, flow: _Flow) -> list[Interference]:
        found = [_use(path, node, module) for node in flow.unknown]
        found.extend(_use(path, node, module) for node, edges in flow.helper_uses if not self.helpers.fine(edges))
        return found

    @staticmethod
    def _exported(flow: _Flow) -> dict[str, str]:
        return {**dict.fromkeys(flow.module_names, "value"), **dict.fromkeys(flow.builders, "builder")}

    def run(self) -> list[Interference]:
        results: dict[str, list[Interference]] = {}
        #: The modules whose agent names each analysis read: it is analysed again only when one of them grows.
        depends: dict[str, set[str]] = {}
        pending = self._importers()
        # Ends: see the class docstring.
        while pending:
            changed: set[str] = set()
            for chunk in _batches(self.index, sorted(pending)):
                _prefetch(self.index, chunk)
                for importer in chunk:
                    results[importer], names, depends[importer] = self._analyse(importer)
                    old = self.names.get(importer, {})
                    # Monotone: a name once a value stays one, so the names only grow.
                    merged = {**names, **old, **{name: "value" for name, how in names.items() if old.get(name, how) != how}}
                    if merged != old:
                        self.names[importer] = merged
                        changed.add(importer)
            affected: set[str] = set()
            for module in changed:
                for file in {module, *self.objects.packages_of({module})}:
                    affected |= self.index.imported_by.get(file, set())
            pending = {
                importer for importer in self._importers()
                if importer not in depends or depends[importer] & changed or importer in affected
            }
        found = list(self.found)
        for items in results.values():
            found.extend(items)
        files = self._files()
        found.extend(_through_links(self.index, self.path, self.line, files))
        found.extend(self.objects.loaders(files))
        return found

    def _files(self) -> set[str]:
        holders = {path for path, names in self.names.items() if names}
        return set(self.objects.files) | holders | self.objects.packages_of(holders)

    def _importers(self) -> set[str]:
        files = self._files()
        self.objects.value_holders = {path for path, names in self.names.items() if names}
        found = set(files)
        for file in files:
            found |= self.index.imported_by.get(file, set())
        return found

    def _analyse(self, importer: str) -> tuple[list[Interference], dict[str, str], set[str]]:
        module = _module(self.index, importer)
        if module is None:
            return [Interference("use", importer, 1, "may use it, and the search could not read it again")], {}, set()
        assert self.index.modules is not None
        found: list[Interference] = []
        seeds: list[tuple[ast.AST, str]] = []
        bound: dict[str, str] = {}
        consulted = self.objects.consulted = set()
        for node in ast.walk(module.tree):
            if isinstance(node, ast.ImportFrom):
                items, more = self._from_import(module, node, bound)
                found.extend(items)
                seeds.extend(more)
        uses = list(module.module_uses(self.objects))
        self.objects.consulted = None
        for name, node in uses:
            if name is None:
                found.append(_use(importer, node, module))
                continue
            file, _, attribute = name.rpartition(":")
            consulted.add(file)
            how = self.names.get(file, {}).get(attribute)
            if how is not None:
                seeds.append((node, how))
        if seeds or bound or importer in self.objects.files:
            # Its own namespace holds what it binds: as a value, it may take any of it.
            found.extend(_use(importer, call, module) for call in module.namespace_calls())
        flow = _Flow(module, seeds, self.context, self.helpers)
        found.extend(self._caveats(importer, module, flow))
        return found, {**bound, **self._exported(flow)}, consulted

    def _from_import(
        self, module: _Module, node: ast.ImportFrom, bound: dict[str, str]
    ) -> tuple[list[Interference], list[tuple[ast.AST, str]]]:
        """A name of a module that holds the agent, imported: an agent value of it is followed (and, at module
        scope, makes this module hold it by that name); a dunder or a look into any other name reaches its module's."""

        assert self.index.modules is not None
        source = module.scan._relative(node) if node.level else node.module or ""
        files = self.index.modules(source)
        if self.objects.consulted is not None:
            self.objects.consulted.update(files)
        holds = bool(self.objects.of(source)) or any(file in self.names for file in files)
        found: list[Interference] = []
        seeds: list[tuple[ast.AST, str]] = []
        if not holds and self.path not in files:
            return found, seeds
        for alias in node.names:
            if alias.name == "*" or _dunder(alias.name):
                found.append(Interference("use", module.path, node.lineno, f"imports {alias.name} of {source.lstrip('/')}, which may hand it on"))
                continue
            how = next((self.names.get(file, {}).get(alias.name) for file in files if alias.name in self.names.get(file, {})), None)
            uses = module.imported_uses(alias.asname or alias.name, alias)
            if how is not None:
                seeds.extend((use, how) for use in uses)
                if module.function_of(node) is None:
                    bound[alias.asname or alias.name] = how
                continue
            for use in uses:
                looked = module.dunder_after(use) or (use if module.looks_into(use) else None)
                if looked is not None:
                    found.append(_use(module.path, looked, module))
        return found, seeds


def _memo(index: EvidenceIndex, key: Any, build: Any) -> Any:
    if key not in index.memo:
        index.memo[key] = build()
    return index.memo[key]


def unfollowed_uses(index: EvidenceIndex, path: str, names: set[str], line: int | None) -> list[Interference]:
    """Where the agent of module ``path`` called ``names``, built at ``line``, goes that the search does not follow."""

    try:
        module = _module(index, path)
        if module is None:
            return [Interference("use", path, line or 1, "builds it in a module the search could not read again")]
        if line is None:
            # Its construction is not placed: which use is this agent's cannot be told (#1250 review).
            return [
                Interference(
                    "use", path, module.first_construction(),
                    "builds it where the comparison does not place its construction, so its uses are not followed",
                )
            ]
        def search() -> list[Interference] | None:
            found = _Search(index, path, module, line)
            return found.run() if found.placed else None

        found = _memo(index, ("search", path, line), search)
        if found is None:
            return [Interference("use", path, line, "builds it where the search finds no construction, so its uses are not followed")]
    except RecursionError:
        return [Interference("use", path, line or 1, "is used in code nested too deeply to follow")]
    return sorted(set(found), key=lambda item: (item.path, item.line, item.text))


def _through_links(index: EvidenceIndex, path: str, line: int, files: set[str]) -> list[Interference]:
    """Each tracked link, by a name an import may use, that leads to a module that holds the agent, to a directory
    above one, or where the search cannot follow it (#1250 review; #1148's design)."""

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
    name = PurePosixPath(link).name
    for suffix in _MODULE_SUFFIXES:
        if name.endswith(suffix):
            name = name[: -len(suffix)].split(".", 1)[0]
            break
    return name.isidentifier()


def _batches(index: EvidenceIndex, paths: list[str]) -> Iterable[list[str]]:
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
    for path, tree in index.trees([path for path in paths if path not in index.read]).items():
        _hold(index, path, tree)


def _module(index: EvidenceIndex, path: str) -> _Module | None:
    if path not in index.read:
        _hold(index, path, index.trees([path]).get(path))
    return index.read.get(path)


def _hold(index: EvidenceIndex, path: str, tree: ast.Module | None) -> None:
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
        shown = node
    return Interference("use", path, getattr(node, "lineno", 1), f"takes it where the search does not follow: {_short(shown)}")


__all__ = ["READ_ONLY_FIELDS", "Verdict", "classify", "unfollowed_uses"]
