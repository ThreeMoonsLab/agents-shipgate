"""Where a module may change an agent's capability lists after the agent is built (#1147).

``diff --application`` alone reads this, and only to settle a row it would
state (``application_diff._settle_row``). It is not the readers' own record of
such a change (``openai_sdk_static._capability_changes``), which is a coverage
gap and a ``scan`` warning: nothing here is published, and nothing here makes
an agent or a comparison incomplete.

A change is one of four kinds:

- ``CHANGED``: a write to the list where the module spells it. ``x.tools`` is
  assigned or deleted, whatever the target (a tuple, ``for``, ``with``,
  ``|=``); one of its items is; a list method is called on it; or it is set by
  name.
- ``ADDED_TO``: the same, where the write only adds to the list
  (``x.tools.append(t)``, ``x.tools += [t]``).
- ``HANDED_ON``: the list, the object's namespace (``x.__dict__``,
  ``vars(x)``) or the object itself goes somewhere the module does not show to
  be only reading it, so it may be changed there.
- ``REPLACED``: the name that holds the object is given another one made from
  it (``x = x.clone(tools=[...])``).

Whether the object is an agent, and which, is told only as far as the module
shows it. An object that is certainly another one -- a method's own ``self``,
an instance of a class the module defines -- is left out.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field, replace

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
from agents_shipgate.inputs.python_static import dotted_name

CHANGED = "changed"
ADDED_TO = "added_to"
HANDED_ON = "handed_on"
REPLACED = "replaced"

_ADDS = frozenset({"append", "extend", "insert"})
_LIST_METHODS = _ADDS | {"remove", "pop", "clear", "sort", "reverse"}
#: Reading calls that give back what they are handed, not what it holds.
_GIVES_BACK = frozenset({"min", "max", "copy.copy"})
#: What reads a list that is in it: its members, its length, whether it is empty.
_READS = (
    ast.For, ast.AsyncFor, ast.comprehension, ast.If, ast.While, ast.IfExp, ast.Assert, ast.UnaryOp, ast.Compare,
    ast.BinOp, ast.AugAssign, ast.Starred, ast.FormattedValue, ast.Expr,
)
#: The frameworks' own agents, whose constructors make a new one.
_AGENTS = frozenset({"Agent", "LlmAgent"})
#: Copies of an agent that hold the lists of the one they are made from.
_COPIES = frozenset({"clone", "replace", "copy", "model_copy"})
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
    #: What a reader may call the object, as an agent built in this module: the
    #: variable its one construction is assigned to, and the name that is
    #: given there. Empty when the module does not show which object it is.
    names: frozenset[str] = frozenset()
    #: That construction is of a new agent, with a list of its own.
    own_list: bool = False
    #: The ``(module tail, class)`` that construction names, when imported.
    built_from: tuple[str, str] | None = None
    #: The object as the module spells it, for a reader that can follow it into
    #: another module (``cli/application_evidence.py``).
    receiver: ast.expr | None = field(default=None, compare=False, repr=False)


def list_changes(tree: ast.Module, text: str) -> list[ListChange]:
    """Every place a module may change an object's capability lists, in source order."""

    builds = "Agent" in text
    nodes = [node for node in ast.walk(tree) if _may_change(node, builds=builds)]
    if not nodes:
        return []
    module = _Module(tree)
    for node in nodes:
        if isinstance(node, ast.Attribute):
            module.attribute(node)
        elif isinstance(node, ast.Call):
            module.call(node)
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            module.replaced(node)
    return sorted(module.found, key=lambda change: (change.line, change.kind))


def _may_change(node: ast.AST, *, builds: bool) -> bool:
    """Whether ``node`` is worth reading; ``builds``: the module may build an agent."""

    if isinstance(node, ast.Attribute):
        return node.attr in CAPABILITY_FIELDS or node.attr == "__dict__"
    if isinstance(node, ast.Call):
        return _called(node) in _REACHING_CALLS
    return builds and isinstance(node, ast.Assign | ast.AnnAssign) and _made_from_itself(node)


class _Module:
    def __init__(self, tree: ast.Module) -> None:
        self.tree = tree
        self.scopes = ScopeIndex(tree)
        self.parents = self.scopes.parents
        self.bindings = _module_bindings(tree)[0]
        self.lookup = bindings_at(self.scopes, self.bindings)
        names = _SdkNames(tree)
        self.values = _AgentValues(tree, self.scopes, self.bindings, names, _agent_subclasses(tree, names))
        self.found: list[ListChange] = []
        self._names: dict[int, dict[str, list[ast.Name]]] = {}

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
        if name == "attrgetter":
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

    def replaced(self, node: ast.Assign | ast.AnnAssign) -> None:
        """``x = x.clone(tools=[...])``: the object ``x`` was built as is held no more."""

        target = _target(node)
        assert target is not None
        for _, statement in self.lookup(target.id, target):
            value = getattr(statement, "value", None)
            if statement is not node and isinstance(value, ast.Call):
                names = frozenset({target.id, *_given_name(value)})
                self.found.append(ListChange(REPLACED, node.lineno, CAPABILITY_FIELDS, names))

    # -- how it is reached --------------------------------------------------

    def _read_by_name(self, call: ast.Call, receiver: ast.expr, key: ast.expr) -> None:
        if not isinstance(key, ast.Constant):
            # Any attribute: a change only where what it reads is written to.
            if self._use(call) in {CHANGED, ADDED_TO}:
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
            return ADDED_TO if parent.attr in _ADDS else CHANGED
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
        if target is None:
            return HANDED_ON
        uses = {
            self._write(node) if isinstance(self.parents[node], ast.AugAssign) else self._use(node, named=False)
            for node in self._named(scope).get(target.id, [])
            # Given another value, or deleted, the name changes no list.
            if isinstance(node.ctx, ast.Load) or isinstance(self.parents[node], ast.AugAssign)
        }
        for use in (CHANGED, ADDED_TO):
            if use in uses:
                return use
        private = isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef) and not any(
            isinstance(node, ast.Global | ast.Nonlocal) and target.id in node.names for node in ast.walk(scope)
        )
        return None if private and uses <= {None} else HANDED_ON

    def _write(self, target: ast.Attribute | ast.Name) -> str:
        parent = self.parents.get(target)
        return ADDED_TO if isinstance(parent, ast.AugAssign) and isinstance(parent.op, ast.Add) else CHANGED

    def _scope(self, node: ast.AST) -> ast.AST:
        """The function ``node`` is in, or the module when it is in none, or in a class's body."""

        current = self.parents.get(node)
        while current is not None and not isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            current = self.parents.get(current)
        return self.tree if current is None or isinstance(current, ast.ClassDef) else current

    def _named(self, scope: ast.AST) -> dict[str, list[ast.Name]]:
        names = self._names.get(id(scope))
        if names is None:
            names = self._names[id(scope)] = {}
            for node in ast.walk(scope):
                if isinstance(node, ast.Name):
                    names.setdefault(node.id, []).append(node)
        return names

    def _call_reads(self, call: ast.Call) -> bool:
        receiver = call.func.value if isinstance(call.func, ast.Attribute) else None
        if isinstance(receiver, ast.JoinedStr) or (isinstance(receiver, ast.Constant) and isinstance(receiver.value, str)):
            return True  # ``", ".join(x.tools)``
        return leaves_arguments_alone(call, self.lookup) and dotted_name(call.func) not in _GIVES_BACK

    # -- whose it is ---------------------------------------------------------

    def _add(self, kind: str, site: ast.expr, receiver: ast.expr | None, capabilities: frozenset[str]) -> None:
        if receiver is not None and self._another_object(receiver):
            return
        value = self.values.value_of(receiver.id, receiver) if isinstance(receiver, ast.Name) else None
        change = ListChange(kind, site.lineno, capabilities, receiver=receiver)
        if isinstance(receiver, ast.Name) and isinstance(value, ast.Call):
            built_from = self._import_of(value)
            agent = (built_from[1] if built_from else _called(value)) in _AGENTS
            change = replace(
                change,
                names=frozenset({receiver.id, *_given_name(value)}),
                own_list=agent and _own_list(value, capabilities),
                built_from=built_from,
            )
        self.found.append(change)

    def _another_object(self, receiver: ast.expr) -> bool:
        """Whether ``receiver`` is certainly not an agent the module is handed or builds."""

        if isinstance(receiver, ast.Call) and dotted_name(receiver.func) == "super":
            return True
        if isinstance(receiver, ast.Name) and self._own_instance(receiver):
            return True
        return self.values.is_agent(receiver, receiver) is False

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
        if isinstance(call.func, ast.Name):
            for item in self.bindings.get(call.func.id, []):
                if isinstance(item.statement, ast.ImportFrom) and isinstance(item.node, ast.alias):
                    return (item.statement.module or "").rsplit(".", 1)[-1], item.node.name
        return None

    def _annotation(self, node: ast.Attribute) -> bool:
        """``self.tools: list[Tool]``: declared, not assigned."""

        parent = self.parents.get(node)
        return isinstance(parent, ast.AnnAssign) and parent.target is node and parent.value is None


def _called(call: ast.Call) -> str | None:
    func = call.func
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None


def _target(node: ast.Assign | ast.AnnAssign) -> ast.Name | None:
    """The one name an assignment binds."""

    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return targets[0] if len(targets) == 1 and isinstance(targets[0], ast.Name) else None


def _made_from_itself(node: ast.Assign | ast.AnnAssign) -> bool:
    """``x = harden(x)``, ``x = x.clone(tools=[...])``; not a copy that keeps its lists."""

    target = _target(node)
    return target is not None and isinstance(node.value, ast.Call) and not _keeps_lists(node.value) and any(
        isinstance(item, ast.Name) and item.id == target.id for item in ast.walk(node.value)
    )


def _given_name(call: ast.Call) -> list[str]:
    """The literal name a construction gives its object: ``Agent("a")``, ``Agent(name="a")``."""

    given = [*(item.value for item in call.keywords if item.arg == "name"), *call.args[:1]]
    return [value.value for value in given if isinstance(value, ast.Constant) and isinstance(value.value, str)]


def _keeps_lists(call: ast.Call) -> bool:
    """``x.clone(name="y")``: a copy given no list of its own holds the lists of the object it copies."""

    return _called(call) in _COPIES and all(
        item.arg is not None and item.arg != "update" and item.arg not in CAPABILITY_FIELDS for item in call.keywords
    )


def _own_list(call: ast.Call, capabilities: frozenset[str]) -> bool:
    """Whether a construction gives its object these lists, and no other object holds them."""

    return all(
        item.arg is not None and (item.arg not in capabilities or isinstance(item.value, ast.List | ast.ListComp))
        for item in call.keywords
    )


__all__ = ["ADDED_TO", "CHANGED", "HANDED_ON", "REPLACED", "ListChange", "list_changes"]
