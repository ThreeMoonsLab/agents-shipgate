"""Where a module may change an agent's capability lists after the agent is built (#1147).

``diff --application`` alone reads this, and only to settle a row it would
state (``application_diff._settle_row``). It is not the readers' own record of
such a change (``openai_sdk_static._capability_changes``), which is a coverage
gap and a ``scan`` warning: nothing here is published, and nothing here makes
an agent or a comparison incomplete.

A change is one of five kinds:

- ``CHANGED``: a write to the list where the module spells it. ``x.tools`` is
  assigned or deleted, whatever the target (a tuple, ``for``, ``with``,
  ``|=``); one of its items is; a list method is called on it; or it is set by
  name.
- ``KEPT``: the same, where the write takes nothing out of the list
  (``x.tools.append(t)``, ``x.tools = [*x.tools, t]``, ``x.tools.reverse()``).
- ``HANDED_ON``: the list, or the object's namespace (``x.__dict__``,
  ``vars(x)``), goes somewhere the module does not show to be only reading it,
  or an attribute that is not spelled is set; the list may be changed there.
- ``REPLACED``: what holds an agent is given another one made from it
  (``x = x.clone(tools=[...])``).
- ``COPIED``: an object is copied with a list of the copy's own
  (``run(x.clone(tools=[...]))``), which may be run in its place.

Which agent the object is, is told only where the module builds it, or copies
it. An object that is certainly no agent -- a method's own ``self``, an
instance of a class the module defines -- is left out.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import cached_property

from agents_shipgate.inputs.list_expressions import (
    CAPABILITY_FIELDS,
    bindings_at,
    leaves_arguments_alone,
)
from agents_shipgate.inputs.openai_sdk_static import (
    _agent_subclasses,
    _AgentValues,
    _SdkNames,
)
from agents_shipgate.inputs.python_imports import ScopeIndex, _module_bindings
from agents_shipgate.inputs.python_static import dotted_name, last_name

CHANGED = "changed"
KEPT = "kept"
HANDED_ON = "handed_on"
REPLACED = "replaced"
COPIED = "copied"

#: A list's methods, and those that take nothing out of it.
_KEEP = frozenset({"append", "extend", "insert", "sort", "reverse"})
_LIST_METHODS = _KEEP | {"remove", "pop", "clear"}
#: Reading calls that give back what they are handed, not what it holds.
_GIVES_BACK = frozenset({"min", "max", "copy.copy"})
#: What reads a list that is in it: its members, its length, whether it is empty.
_READS = (
    ast.For, ast.AsyncFor, ast.comprehension, ast.If, ast.While, ast.IfExp, ast.Assert, ast.UnaryOp, ast.Compare,
    ast.BinOp, ast.AugAssign, ast.Starred, ast.FormattedValue, ast.Expr,
)
#: The frameworks' own agents, whose constructors make a new one.
_AGENTS = frozenset({"Agent", "LlmAgent"})
#: How an agent is copied: by its own method, or by a function handed it. The
#: copy holds the lists of the agent it is made from, but for those it is given.
_COPY_METHODS = frozenset({"clone", "model_copy"})
_COPY_FUNCTIONS = frozenset({"copy", "copy.copy", "copy.replace", "replace", "dataclasses.replace"})
#: Calls that reach an object's attributes by name, or all of them at once.
_REACHING_CALLS = frozenset({
    "vars", "getattr", "setattr", "delattr", "__setattr__", "__delattr__", "__init__", "attrgetter",
})


@dataclass(frozen=True)
class ListChange:
    """One place a module may change an object's capability lists."""

    kind: str
    line: int
    #: The lists it may change, by the attribute they are kept under.
    capabilities: frozenset[str]
    #: What a reader may call the object, where the module shows it to be an
    #: agent it builds or copies: the variable that is assigned to, and the
    #: name given there. Empty for any other object.
    names: frozenset[str] = frozenset()
    #: The module builds that agent, with a list of its own. Where it is
    #: ``REPLACED``: a call that builds one, or may, gave it, and not a copy.
    own_list: bool = False
    #: The ``(module tail, class)`` the object is built from, when imported.
    built_from: tuple[str, str] | None = None
    #: The object as the module spells it, for a reader that can follow it into
    #: another module (``cli/application_evidence.py``).
    receiver: ast.expr | None = field(default=None, compare=False, repr=False)


def list_changes(
    tree: ast.Module,
    text: str,
    builders: frozenset[str] | None = None,
    stand_ins: frozenset[str] = frozenset(),
    *,
    defer_bases: bool = False,
) -> list[ListChange]:
    """Every place a module may change an object's capability lists, in source order.

    ``builders``: what the program builds its agents through
    (``agent_builders``); the module's own, unless given. ``stand_ins``: the
    program's classes that stand in for another object (``stand_in_classes``),
    by name; the module's own are found here. ``defer_bases``: for a reader
    that sees the program only after the module (the evidence search), an
    instance of a class the module defines from a base it does not define is
    not taken for another object here; its change is kept, ``built_from``
    ``("", class)``, for that reader to decide once it knows every base (#1250
    review).
    """

    if builders is None:
        builders = agent_builders([(tree, text)])
    builds = "Agent" in text or any(name in text for name in builders)
    nodes = [node for node in ast.walk(tree) if _may_change(node, builds=builds)]
    if not nodes:
        return []
    module = _Module(tree, builders, stand_ins, defer_bases=defer_bases)
    for node in nodes:
        if isinstance(node, ast.Attribute):
            module.attribute(node)
        elif isinstance(node, ast.Call):
            module.call(node)
        elif isinstance(node, ast.MatchClass):
            module.pattern(node)
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            module.replaced(node)
    return sorted(module.found, key=lambda change: (change.line, change.kind))


def agent_builders(modules: Iterable[tuple[ast.Module, str]]) -> frozenset[str]:
    """The functions of these modules that may give back an agent, by name.

    One that builds an agent, or that gives back what another of them does. A
    name stands for every function that has it, so it may be of one that builds
    none.
    """

    # By name: what it is also called, the functions that call it, and those that give back what it does.
    same: dict[str | None, set[str]] = defaultdict(set)
    called: dict[str | None, set[str]] = defaultdict(set)
    returned: dict[str | None, set[str]] = defaultdict(set)
    for tree, text in modules:
        for node in ast.walk(tree) if "Agent" in text else ():
            if isinstance(node, ast.alias) and node.asname:
                same[node.name.rsplit(".", 1)[-1]].add(node.asname)
            elif isinstance(node, ast.ClassDef):
                for base in node.bases:
                    same[last_name(base.value if isinstance(base, ast.Subscript) else base)].add(node.name)
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                for name in {_called(call) for call in ast.walk(node) if isinstance(call, ast.Call)}:
                    called[name].add(node.name)
                for name in _gives_back(node):
                    returned[name].add(node.name)
    classes = _reached(_AGENTS, same)
    return _reached({name for agent in classes for name in called[agent]}, same, returned) | (classes - _AGENTS)


def _gives_back(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str | None]:
    """What a function calls for what it gives back: ``return f()``; ``x = f()``, then ``return x``."""

    calls, names, held = set(), set(), defaultdict(set)
    for node in ast.walk(function):
        value = _awaited(node.value) if isinstance(node, ast.Return | ast.Assign | ast.AnnAssign) else None
        if isinstance(value, ast.Name) and isinstance(node, ast.Return):
            names.add(value.id)
        elif isinstance(value, ast.Call) and isinstance(node, ast.Return):
            calls.add(_called(value))
        elif isinstance(value, ast.Call) and isinstance(target := _target(node), ast.Name):
            held[target.id].add(_called(value))
    return calls.union(*(held[name] for name in names))


def _reached(start: Iterable[str], *edges: dict[str | None, set[str]]) -> frozenset[str]:
    found, pending = set(start), list(start)
    while pending:
        name = pending.pop()
        more = {item for edge in edges for item in edge.get(name, ())} - found
        found |= more
        pending += more
    return frozenset(found)


def _may_change(node: ast.AST, *, builds: bool) -> bool:
    """Whether ``node`` is worth reading; ``builds``: the module may build an agent."""

    if isinstance(node, ast.Attribute):
        return node.attr in CAPABILITY_FIELDS or node.attr == "__dict__"
    if isinstance(node, ast.Call):
        return _called(node) in _REACHING_CALLS or bool(_given_lists(node))
    if isinstance(node, ast.MatchClass):
        return not CAPABILITY_FIELDS.isdisjoint(node.kwd_attrs)
    if not isinstance(node, ast.Assign | ast.AnnAssign) or not isinstance(node.value, ast.Call):
        return False
    return (builds or bool(_given_lists(node.value))) and _made_from_itself(node)


_Place = tuple[str | None, int | None]


class _Module:
    def __init__(
        self, tree: ast.Module, builders: frozenset[str], stand_ins: frozenset[str] = frozenset(), *, defer_bases: bool = False
    ) -> None:
        self.tree = tree
        self.builders = builders
        #: Classes of other modules that stand in, by name: one derived from them does too.
        self.other_stand_ins = stand_ins
        self.defer_bases = defer_bases
        self.scopes = ScopeIndex(tree)
        self.parents = self.scopes.parents
        self.bindings = _module_bindings(tree)[0]
        self.lookup = bindings_at(self.scopes, self.bindings)
        names = _SdkNames(tree)
        self.values = _AgentValues(tree, self.scopes, self.bindings, names, _agent_subclasses(tree, names))
        self.found: list[ListChange] = []
        #: The calls that replace an agent: a copy one makes is of that agent.
        self.replacing: set[ast.expr] = set()
        self._names: dict[int, tuple[dict[str, list[ast.Name]], set[str]]] = {}
        self._handles: dict[tuple[int, str], str | None] = {}

    @cached_property
    def imported(self) -> dict[str, tuple[str, str]]:
        """Each name the module imports from another, and the ``(module tail, name)`` it first is."""

        found: dict[str, tuple[str, str]] = {}
        for name, bindings in self.bindings.items():
            for item in bindings:
                if isinstance(item.statement, ast.ImportFrom) and isinstance(item.node, ast.alias):
                    found.setdefault(name, ((item.statement.module or "").rsplit(".", 1)[-1], item.node.name))
        return found

    @cached_property
    def stand_ins(self) -> frozenset[str]:
        """The module's classes whose instance may be, or answer for, another object (``stands_in``)."""

        classes = [node for node in ast.walk(self.tree) if isinstance(node, ast.ClassDef)]
        return stand_in_classes(classes, self.other_stand_ins)

    @cached_property
    def foreign_based(self) -> frozenset[str]:
        """The module's classes that derive, here or through another of its classes, from a base it does not define."""

        classes = [node for node in ast.walk(self.tree) if isinstance(node, ast.ClassDef)]
        defined = {node.name for node in classes}
        direct, derived = set(), defaultdict(set)
        for node in classes:
            for base in node.bases:
                name = last_name(base.value if isinstance(base, ast.Subscript) else base)
                if name in defined:
                    derived[name].add(node.name)
                elif name != "object":
                    direct.add(node.name)
        return _reached(direct, derived)

    def _deferred(self, call: ast.Call | None) -> tuple[str, str] | None:
        """``("", class)`` for a call of a class of this module that ``foreign_based`` holds, when deferring."""

        name = dotted_name(call.func) if call is not None else None
        return ("", name) if self.defer_bases and name in self.foreign_based else None

    @cached_property
    def rebound(self) -> frozenset[str]:
        """Every name a function inside the one that binds it may give another value."""

        return frozenset(name for node in ast.walk(self.tree) if isinstance(node, ast.Nonlocal) for name in node.names)

    @cached_property
    def agents(self) -> tuple[dict[_Place, list[tuple[ast.stmt, frozenset[str]]]], set[_Place]]:
        """What holds an agent.

        Each agent the module builds or copies, and what that agent may be
        called; and where a call builds one, or may, whatever it is called.
        """

        named: dict[_Place, list[tuple[ast.stmt, frozenset[str]]]] = {}
        built: set[_Place] = set()
        for node in ast.walk(self.tree):
            target = _target(node) if isinstance(node, ast.Assign | ast.AnnAssign) else None
            if target is None:
                continue
            value = _awaited(node.value)
            # ``self.agent = src``: the agent that ``src`` is.
            call, name = (self._value(value), value) if isinstance(value, ast.Name) else (value, target)
            if not isinstance(call, ast.Call):
                continue
            names = self._agent_names(call, name)
            if names:
                named.setdefault(self._place(target), []).append((node, names))
            if self._may_build(call):
                built.add(self._place(target))
        return named, built

    # -- what changes a list ------------------------------------------------

    def attribute(self, node: ast.Attribute) -> None:
        """``x.tools`` and ``x.__dict__``, read or written."""

        if node.attr in CAPABILITY_FIELDS:
            if isinstance(node.ctx, ast.Load):
                self._list(node, node.value, frozenset({node.attr}))
            elif not self._annotation(node):
                self._add(self._write(node), node, node.value, frozenset({node.attr}))
        elif node.attr == "__dict__":
            if isinstance(node.ctx, ast.Load):
                self._namespace(node, node.value)
            else:
                self._add(CHANGED, node, node.value, CAPABILITY_FIELDS)

    def call(self, call: ast.Call) -> None:
        """A call that reaches an attribute by its name, or an object's namespace."""

        func, args, name = call.func, call.args, _called(call)
        copied = _given_lists(call)
        if copied and call not in self.replacing:
            self._add(COPIED, call, _copied(call), copied)
        elif name == "attrgetter":
            self._getter(call)
        elif isinstance(func, ast.Name):
            if name == "vars" and args:
                self._namespace(call, args[0])
            elif name == "getattr" and len(args) >= 2:
                self._read_by_name(call, args[0], args[1])
            elif name in {"setattr", "delattr"} and len(args) >= 2:
                self._write_by_name(call, args[0], args[1])
        elif isinstance(func, ast.Attribute):
            if name in {"__setattr__", "__delattr__"} and args:
                # On the object, or through a class: ``object.__setattr__(x, "tools", v)``.
                through = len(args) > (2 if name == "__setattr__" else 1)
                self._write_by_name(call, *((args[0], args[1]) if through else (func.value, args[0])))
            elif name == "__init__":
                # ``x.__init__(tools=[...])``, and ``Base.__init__(self)``.
                through = bool(args) and isinstance(args[0], ast.Name) and self._own_instance(args[0])
                self._add(HANDED_ON, call, args[0] if through else func.value, CAPABILITY_FIELDS)

    def pattern(self, node: ast.MatchClass) -> None:
        """``case Agent(tools=held)``: the pattern names the list of whatever it matches."""

        self._add(HANDED_ON, node, None, CAPABILITY_FIELDS & set(node.kwd_attrs))

    def replaced(self, node: ast.Assign | ast.AnnAssign) -> None:
        """``x = x.clone(tools=[...])``: the agent ``x`` was built as is held no more."""

        target = _target(node)
        assert target is not None and isinstance(node.value, ast.Call)
        (named, built), place = self.agents, self._place(target)
        names = next((names for statement, names in named.get(place, []) if statement is not node), frozenset())
        # Whatever ``x`` was: ``x = Agent(name=x.name)``, ``x = x.clone(tools=[...])``.
        agent = place in built or self._may_build(node.value) or bool(_given_lists(node.value))
        if names or agent:
            self.found.append(ListChange(REPLACED, node.lineno, CAPABILITY_FIELDS, names, own_list=agent))
        if agent:
            self.replacing.add(node.value)

    # -- how it is reached --------------------------------------------------

    def _read_by_name(self, call: ast.Call, receiver: ast.expr, key: ast.expr) -> None:
        if not isinstance(key, ast.Constant):
            # Any attribute: a change only where what it reads is written to.
            if self._use(call) in {CHANGED, KEPT}:
                self._add(HANDED_ON, call, receiver, CAPABILITY_FIELDS)
        elif key.value in CAPABILITY_FIELDS:
            self._list(call, receiver, frozenset({key.value}))
        elif key.value == "__dict__":
            self._namespace(call, receiver)

    def _write_by_name(self, call: ast.Call, receiver: ast.expr, key: ast.expr) -> None:
        if not isinstance(key, ast.Constant):
            self._add(HANDED_ON, call, receiver, CAPABILITY_FIELDS)
        elif key.value in CAPABILITY_FIELDS:
            self._add(CHANGED, call, receiver, frozenset({key.value}))
        elif key.value == "__dict__":
            self._add(CHANGED, call, receiver, CAPABILITY_FIELDS)

    def _getter(self, call: ast.Call) -> None:
        """``operator.attrgetter("tools")(x)``: the list of whatever it is applied to."""

        spelled = [arg.value for arg in call.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)]
        named = frozenset(part for value in spelled for part in value.split(".")) & CAPABILITY_FIELDS
        if named:
            self._add(HANDED_ON, call, None, named)

    def _namespace(self, node: ast.expr, receiver: ast.expr) -> None:
        """An object's namespace: its entries are its lists."""

        parent = self.parents[node]
        outer = self.parents.get(parent)
        if isinstance(parent, ast.Subscript) and parent.value is node:
            self._entry(parent, receiver, parent.slice, written=not isinstance(parent.ctx, ast.Load))
        elif isinstance(parent, ast.Attribute) and isinstance(outer, ast.Call) and outer.func is parent and (
            parent.attr in {"get", "pop", "setdefault"} and outer.args
        ):
            self._entry(outer, receiver, outer.args[0], written=parent.attr == "pop")
        elif isinstance(parent, ast.Attribute):
            if parent.attr != "keys":  # ``.values()``, ``.items()``, ``.update(...)``, ...
                self._add(HANDED_ON, node, receiver, CAPABILITY_FIELDS)
        elif isinstance(parent, ast.BinOp) or self._use(node, named=False) is not None:
            self._add(HANDED_ON, node, receiver, CAPABILITY_FIELDS)

    def _entry(self, node: ast.expr, receiver: ast.expr, key: ast.expr, *, written: bool) -> None:
        if not isinstance(key, ast.Constant):
            self._add(HANDED_ON, node, receiver, CAPABILITY_FIELDS)
        elif key.value in CAPABILITY_FIELDS:
            if written:
                self._add(CHANGED, node, receiver, frozenset({key.value}))
            else:
                self._list(node, receiver, frozenset({key.value}))

    def _list(self, node: ast.expr, receiver: ast.expr, capabilities: frozenset[str]) -> None:
        use = self._use(node)
        if use is not None:
            self._add(use, node, receiver, capabilities)

    # -- what is done with it -----------------------------------------------

    def _use(self, node: ast.expr, *, named: bool = True) -> str | None:
        """What the code around a list (or a namespace) does with it; None when it only reads it.

        ``named``: a name it is assigned to is followed, once.
        """

        parent = self.parents[node]
        while isinstance(parent, ast.BoolOp) or (isinstance(parent, ast.IfExp) and parent.test is not node):
            node, parent = parent, self.parents[parent]
        if isinstance(parent, ast.Attribute):
            # A list has only its methods: any other attribute is another
            # object's, which is no agent's list. A method is a read of the
            # list only where it is called.
            if parent.attr not in _LIST_METHODS:
                return HANDED_ON if parent.attr.startswith("__") else None
            called = self.parents.get(parent)
            if not (isinstance(called, ast.Call) and called.func is parent):
                return HANDED_ON
            return KEPT if parent.attr in _KEEP else CHANGED
        if isinstance(parent, ast.Subscript) and parent.value is node:
            return None if isinstance(parent.ctx, ast.Load) else CHANGED
        if isinstance(parent, ast.Assign | ast.AnnAssign) and parent.value is node:
            return self._handle(parent) if named else HANDED_ON
        call = self.parents[parent] if isinstance(parent, ast.keyword) else parent
        if isinstance(call, ast.Call):
            # ``x.tools()`` is a method, not a list.
            return None if call.func is node or self._call_reads(call) else HANDED_ON
        return None if isinstance(parent, _READS) else HANDED_ON

    def _handle(self, statement: ast.Assign | ast.AnnAssign) -> str | None:
        """What is done with the name a list is assigned to.

        Read only, it changes nothing where the name is a function's own. A
        module's name, or a class's, is one another module may use.
        """

        target, scope = _target(statement), self._scope(statement)
        if not isinstance(target, ast.Name):
            return HANDED_ON
        # However often the name is given a list, what is done with it is read once.
        held = id(scope), target.id
        if held not in self._handles:
            self._handles[held] = self._held(scope, target.id)
        return self._handles[held]

    def _held(self, scope: ast.AST, name: str) -> str | None:
        named, declared = self._named(scope)
        uses = {
            self._write(node) if isinstance(self.parents[node], ast.AugAssign) else self._use(node, named=False)
            for node in named.get(name, [])
            # Given another value, or deleted, the name changes no list.
            if isinstance(node.ctx, ast.Load) or isinstance(self.parents[node], ast.AugAssign)
        }
        for use in (CHANGED, KEPT):
            if use in uses:
                return use
        private = isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef) and name not in declared
        return None if private and uses <= {None} else HANDED_ON

    def _write(self, target: ast.Attribute | ast.Name) -> str:
        parent = self.parents.get(target)
        if isinstance(parent, ast.AugAssign):
            return KEPT if isinstance(parent.op, ast.Add) else CHANGED
        return KEPT if isinstance(parent, ast.Assign) and _keeps_members(parent.value, _spelled(target)) else CHANGED

    def _scope(self, node: ast.AST) -> ast.AST:
        """The function ``node`` is in, or the module when it is in none, or in a class's body."""

        current = self.parents.get(node)
        while current is not None and not isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            current = self.parents.get(current)
        return self.tree if current is None or isinstance(current, ast.ClassDef) else current

    def _named(self, scope: ast.AST) -> tuple[dict[str, list[ast.Name]], set[str]]:
        """Each name in ``scope``, by where it is; and those it declares ``global`` or ``nonlocal``."""

        found = self._names.get(id(scope))
        if found is None:
            found = self._names[id(scope)] = {}, set()
            for node in ast.walk(scope):
                if isinstance(node, ast.Name):
                    found[0].setdefault(node.id, []).append(node)
                elif isinstance(node, ast.Global | ast.Nonlocal):
                    found[1].update(node.names)
        return found

    def _call_reads(self, call: ast.Call) -> bool:
        receiver = call.func.value if isinstance(call.func, ast.Attribute) else None
        if isinstance(receiver, ast.JoinedStr) or (isinstance(receiver, ast.Constant) and isinstance(receiver.value, str)):
            return True  # ``", ".join(x.tools)``
        return leaves_arguments_alone(call, self.lookup) and dotted_name(call.func) not in _GIVES_BACK

    # -- whose it is ---------------------------------------------------------

    def _add(self, kind: str, site: ast.expr | ast.pattern, receiver: ast.expr | None, capabilities: frozenset[str]) -> None:
        if receiver is not None and self._another_object(receiver):
            return
        change = ListChange(kind, site.lineno, capabilities, receiver=receiver)
        value = self._value(receiver) if isinstance(receiver, ast.Name) else None
        if isinstance(receiver, ast.Name) and value is not None:
            change = replace(
                change,
                names=self._agent_names(value, receiver),
                own_list=self._builds_agent(value) and _own_list(value, capabilities),
                built_from=self._import_of(value) or self._deferred(value),
            )
        elif isinstance(receiver, ast.Call) and self._deferred(receiver) is not None:
            change = replace(change, built_from=self._deferred(receiver))
        self.found.append(change)

    def _value(self, name: ast.Name) -> ast.Call | None:
        """The one call ``name`` is bound to."""

        value = self.values.value_of(name.id, name)
        return value if isinstance(value, ast.Call) else None

    def _another_object(self, receiver: ast.expr) -> bool:
        """Whether ``receiver`` is certainly not an agent the module is handed or builds."""

        if isinstance(receiver, ast.Name):
            if self._own_instance(receiver):
                return True
            # A name bound to a literal (``current = None``) says only what it held first.
            value = self._value(receiver) if receiver.id not in self.rebound else None
            return value is not None and self._another_object(value)
        if not isinstance(receiver, ast.Call):
            return False
        if dotted_name(receiver.func) in self.stand_ins or self._deferred(receiver) is not None:
            return False
        return dotted_name(receiver.func) == "super" or self.values.is_agent(receiver, receiver) is False

    def _builds_agent(self, call: ast.Call) -> bool:
        imported = self._import_of(call)
        return (imported[1] if imported else _called(call)) in _AGENTS

    def _may_build(self, call: ast.Call) -> bool:
        """Whether a call builds an agent, or is of something that may."""

        imported = self._import_of(call)
        return self._builds_agent(call) or (imported[1] if imported else _called(call)) in self.builders

    def _agent_names(self, call: ast.Call, held_by: ast.Name | ast.Attribute) -> frozenset[str]:
        """What a reader may call the agent ``call`` makes; empty when it neither builds nor copies one."""

        if self._builds_agent(call):
            given = [*_named(call), *call.args[:1]]
        elif _copied(call) is not None:
            given = _named(call)
        else:
            return frozenset()
        return frozenset({
            *(value.value for value in given if isinstance(value, ast.Constant) and isinstance(value.value, str)),
            *([held_by.id] if isinstance(held_by, ast.Name) else []),
        })

    def _place(self, target: ast.Name | ast.Attribute) -> _Place:
        """What holds a value: a name, in the scope that binds it; an attribute, in the class it is spelled in."""

        if isinstance(target, ast.Name):
            found = self.scopes.enclosing_bindings(target, target.id)
            return target.id, id(found[0]) if found else None
        current = self.parents.get(target)
        while current is not None and not isinstance(current, ast.ClassDef):
            current = self.parents.get(current)
        return _spelled(target), id(current) if current is not None else None

    def _own_instance(self, name: ast.Name) -> bool:
        """Whether ``name`` is the first parameter of a method: the instance, or the class, it is defined on."""

        found = self.scopes.enclosing_bindings(name, name.id)
        arguments = self.parents.get(found[0]) if found else None
        function = self.parents.get(arguments) if isinstance(arguments, ast.arguments) else None
        return (
            isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef)
            and isinstance(self.parents.get(function), ast.ClassDef)
            and [*function.args.posonlyargs, *function.args.args][:1] == found
            and not any(dotted_name(decorator) == "staticmethod" for decorator in function.decorator_list)
        )

    def _import_of(self, call: ast.Call) -> tuple[str, str] | None:
        return self.imported.get(call.func.id) if isinstance(call.func, ast.Name) else None

    def _annotation(self, node: ast.Attribute) -> bool:
        """``self.tools: list[Tool]``: declared, not assigned."""

        parent = self.parents.get(node)
        return isinstance(parent, ast.AnnAssign) and parent.target is node and parent.value is None


#: Class decorators that give back the class they are handed.
_PLAIN_DECORATORS = frozenset({
    "dataclass", "dataclasses.dataclass", "total_ordering", "functools.total_ordering",
    "final", "typing.final", "unique", "enum.unique", "runtime_checkable", "typing.runtime_checkable",
})
_STAND_IN_METHODS = frozenset({"__new__", "__getattr__", "__getattribute__"})


def stands_in(node: ast.ClassDef) -> bool:
    """Whether calling the class may give back another object, or an instance answer with one's attributes.

    Its own ``__new__`` or a metaclass may give back anything (``Wrap(agent)``
    the agent itself), ``__getattr__`` may answer with another object's
    attributes, and a decorator may put anything in the class's place (#1250
    review). A class derived from one that does is ``stand_in_classes``'s.
    """

    methods = {item.name for item in node.body if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)}
    return (
        not methods.isdisjoint(_STAND_IN_METHODS)
        or any(keyword.arg == "metaclass" for keyword in node.keywords)
        or any(
            dotted_name(decorator.func if isinstance(decorator, ast.Call) else decorator) not in _PLAIN_DECORATORS
            for decorator in node.decorator_list
        )
    )


def stand_in_classes(classes: Iterable[ast.ClassDef], also: Iterable[str] = ()) -> frozenset[str]:
    """The names of ``classes`` that stand in, and of every class derived from one by name (or from ``also``)."""

    direct, derived = set(also), defaultdict(set)
    for node in classes:
        if stands_in(node):
            direct.add(node.name)
        for base in node.bases:
            derived[last_name(base.value if isinstance(base, ast.Subscript) else base)].add(node.name)
    return _reached(direct, derived)


def _called(call: ast.Call) -> str | None:
    # ``Agent[Context](...)`` is a call of ``Agent``.
    func = call.func.value if isinstance(call.func, ast.Subscript) else call.func
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None


def _target(node: ast.Assign | ast.AnnAssign) -> ast.Name | ast.Attribute | None:
    """The one name, or attribute, an assignment gives its value to."""

    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return targets[0] if len(targets) == 1 and isinstance(targets[0], ast.Name | ast.Attribute) else None


def _made_from_itself(node: ast.Assign | ast.AnnAssign) -> bool:
    """``x = harden(x)``, ``self.x = self.x.clone(tools=[...])``; not a copy that keeps its lists."""

    target = _target(node)
    if target is None or not isinstance(node.value, ast.Call) or _keeps_lists(node.value):
        return False
    spelled = _spelled(target)
    return spelled is not None and any(
        isinstance(item, type(target)) and isinstance(item.ctx, ast.Load) and _spelled(item) == spelled
        for item in ast.walk(node.value)
    )


def _spelled(node: ast.expr) -> str | None:
    """``x``, ``self.x``, ``x.y.z``; None for any other expression. A loop: an expression may be too deep to unparse."""

    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else None


def _named(call: ast.Call) -> list[ast.expr]:
    return [item.value for item in call.keywords if item.arg == "name"]


def _copied(call: ast.Call) -> ast.expr | None:
    """What a call copies: the ``x`` of ``x.clone(name="y")``, ``dataclasses.replace(x, name="y")``."""

    if _spelled(call.func) in _COPY_FUNCTIONS:
        return call.args[0] if call.args else None
    return call.func.value if isinstance(call.func, ast.Attribute) and call.func.attr in _COPY_METHODS else None


def _given_lists(call: ast.Call) -> frozenset[str]:
    """The lists a copy may be given of its own: ``x.clone(tools=[...])``, ``x.model_copy(update={"tools": [...]})``."""

    if _copied(call) is None:
        return frozenset()
    given = {item.arg for item in call.keywords if item.arg != "update"}
    for update in [item.value for item in call.keywords if item.arg == "update"] + call.args:
        if isinstance(update, ast.Dict):
            given |= {key.value if isinstance(key, ast.Constant) else None for key in update.keys}
        elif update not in call.args:
            given.add(None)
    return CAPABILITY_FIELDS if None in given else CAPABILITY_FIELDS & given


def _keeps_lists(call: ast.Call) -> bool:
    """A copy given no list of its own."""

    return _copied(call) is not None and not _given_lists(call)


def _awaited(node: ast.expr | None) -> ast.expr | None:
    return node.value if isinstance(node, ast.Await) else node


def _keeps_members(value: ast.expr, spelled: str | None) -> bool:
    """``[*x.tools, t]``, ``x.tools + [t]``: every member of the list ``spelled``, and more."""

    parts = [value]
    while parts:
        part = parts.pop()
        if isinstance(part, ast.BinOp) and isinstance(part.op, ast.Add):
            parts += [part.left, part.right]
            continue
        held = [item.value for item in part.elts if isinstance(item, ast.Starred)] if isinstance(part, ast.List) else [part]
        if spelled is not None and any(_spelled(item) == spelled for item in held):
            return True
    return False


def _own_list(call: ast.Call, capabilities: frozenset[str]) -> bool:
    """Whether a construction gives its object these lists, and no other object holds them."""

    return all(
        item.arg is not None and (item.arg not in capabilities or isinstance(item.value, ast.List | ast.ListComp))
        for item in call.keywords
    )


__all__ = [
    "CHANGED", "COPIED", "HANDED_ON", "KEPT", "REPLACED", "ListChange", "agent_builders", "list_changes",
    "stand_in_classes", "stands_in",
]
