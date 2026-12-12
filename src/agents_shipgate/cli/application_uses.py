"""Where an agent goes that the evidence search does not follow (#1147, part 2).

A reader that cannot follow an agent names the first use it refused; the others
sit behind it. Answering that one (a ``Runner.run`` beside the construction)
must not answer them, so once a doubt about an agent is answered, every use of
the agent is looked at (#1250 review):

- in its own module, each use of its names must be the framework's own
  consumer, a read, or a call of a repository function every use of that
  parameter in which is one of these; and its construction must be kept by
  names alone, given back by its builder, or handed to a consumer;
- anywhere else, the agent may only be handed to the framework's own consumers
  (``application_evidence.escape_line``'s rule, the one a reader that refused
  the import itself asks, so a ``Runner.run`` beside the construction asks no
  less):
  - a module that imports it by name must hand it to those alone, and no
    repository module may import that module;
  - a module object that holds it -- the agent's module, a package on its path,
    or any module that binds one of these, through any chain of imports
    (``import pkg.app`` binds ``pkg``; ``from main import app``) -- may only be
    read for an attribute: ``main.pkg.app.src`` must be handed to a consumer,
    and the object itself used as a value (``m = app``, ``getattr(app, …)``,
    ``register(app)``) or read for a namespace dunder (``app.__dict__``) may take
    any of its names anywhere. A package's own ``__getattr__`` giving back its
    submodule under the submodule's own name is no such use;
- a tracked link that leads to the agent's module, to a package on its path or
  to a directory above them is another way to import it, which no import above
  is matched to.

Any other use may take the agent to code the repository does not hold, which
may change its lists: a caveat that names the line. An agent whose construction
the comparison does not place keeps a caveat of its own, since its uses cannot
be told apart. Nothing here imports or runs repository code.

What is read is bounded: at most ``_HELD_MODULES`` parsed modules, of at most
``_HELD_BYTES`` of source, are held at once, read in batches of that size and
let go oldest first; what a module does with another's names is kept, and read
once per search. A helper function is looked into once per parameter per
search (``index.memo``), so the walk ends and does not repeat.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath
from typing import Any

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
#: A module object's dunders that only name it; any other (``__dict__``,
#: ``__getattribute__``, ``__spec__``) reaches its names.
_NAMING_DUNDERS = frozenset({"__name__", "__file__", "__doc__", "__package__", "__version__", "__all__"})
#: The most parsed modules held at once (``_hold``), and the most source bytes
#: of them: a syntax tree, with its scopes, is tens to hundreds of times its
#: source.
_HELD_MODULES = 32
_HELD_BYTES = 2 * 1024 * 1024
#: A module object, of the agent's module or a package on its path, by a
#: spelling of it; or of another module that binds one, by ``file:<path>``.
_FILE = "file:"


#: The most helper parameters one walk looks into (``_Walk``): past it, a use is not followed.
_WALK_STEPS = 10_000


@dataclass
class _Walk:
    """One walk through repository helpers: the parameters being looked into, how many results leaned on
    one of them (a cycle), and the looks left. Ends: a parameter being looked into is not entered again, and
    each look spends one of ``_WALK_STEPS``."""

    seen: set[tuple[str, str, str]] = field(default_factory=set)
    assumed: int = 0
    steps: int = _WALK_STEPS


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

    # -- the agent's own module ----------------------------------------------

    def unfollowed(self, names: set[str], line: int) -> list[ast.AST]:
        """Each use of the agent built at ``line`` and called ``names`` that the search does not follow."""

        uses: list[ast.AST] = [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names and self._is_built(node, names, line)
        ]
        built = [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Call) and node.lineno == line and self._constructs(node.func)
        ]
        walk = _Walk()
        return [
            *(node for node in built if not self._named(node, walk)),
            *(node for node in uses if not self._followed(node, names, line, walk)),
        ]

    def _constructs(self, func: ast.expr) -> bool:
        """A call of the framework's agent constructor, or of a class named like one (a subclass)."""

        func = func.value if isinstance(func, ast.Subscript) else func
        return self.scan._is_constructor(func) or (dotted_name(func) or "").rsplit(".", 1)[-1].endswith("Agent")

    def first_construction(self) -> int:
        """The first line that may build an agent, where the comparison placed none: what to point at."""

        lines = [node.lineno for node in ast.walk(self.tree) if isinstance(node, ast.Call) and self._constructs(node.func)]
        return min(lines, default=1)

    def _is_built(self, node: ast.Name, names: set[str], line: int) -> bool:
        """Whether the name, where it is used, is the agent: the module's, or that of the function that builds it."""

        found = self.scopes.enclosing_bindings(node, node.id)
        if not found:
            return self.holds(node.id, names, line)
        return any(_spans(self.scopes.statement_of(site), line) for site in found if isinstance(site, ast.Name))

    def holds(self, name: str, names: set[str], line: int) -> bool:
        """Whether a name of the module's may be the agent: one it is built under, or an alias; not one only spelled like its ``name=``."""

        return any(
            _spans(binding.statement, line)
            or isinstance(getattr(binding.statement, "value", None), ast.Name) and binding.statement.value.id in names
            for binding in self.bindings.get(name, [])
        )

    def _named(self, call: ast.Call, walk: _Walk) -> bool:
        """Whether a construction is kept by names alone, given back by its builder, or handed to a consumer."""

        parent = self.parents.get(call)
        if isinstance(parent, ast.Assign | ast.AnnAssign):
            targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            # A class's name for it is an attribute, for whoever holds the class.
            return all(isinstance(target, ast.Name) for target in targets) and not isinstance(self.parents.get(parent), ast.ClassDef)
        return isinstance(parent, ast.Return | ast.Expr) or self._handed(call, walk)

    def _followed(self, node: ast.expr, names: set[str], line: int | None, walk: _Walk) -> bool:
        parent = self.parents.get(node)
        if isinstance(parent, _READS):
            return True
        if isinstance(parent, ast.Assign | ast.AnnAssign) and getattr(parent, "value", None) is node:
            # A module's alias of it is one of its names.
            targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            return all(isinstance(target, ast.Name) and target.id in names for target in targets)
        if isinstance(parent, ast.Return):
            # Its builder's: who calls that is the caller census's question.
            return line is not None and isinstance(node, ast.Name) and bool(self.scopes.enclosing_bindings(node, node.id))
        return self._handed(node, walk)

    def _handed(self, node: ast.expr, walk: _Walk) -> bool:
        """Whether a value is an argument of a call that is followed."""

        value: ast.AST = node
        # Ends: each step climbs to the node's one parent.
        while isinstance(self.parents.get(value), _HOLDERS):
            value = self.parents[value]
        call = self.parents.get(value)
        if not isinstance(call, ast.Call) or call.func is value:
            return False
        if _is_consumer(self.scan, call.func):
            return True
        if isinstance(value, ast.Starred) or not (value is node or isinstance(value, ast.keyword) and value.value is node):
            return False  # In a container: only the framework's own takes it apart.
        name = dotted_name(call.func)
        if name in _ASKING_CALLS and not self.lookup(name, call) and call.args[:1] == [value]:
            return True
        if leaves_arguments_alone(call, self.lookup) and name not in _GIVE_BACK:
            return True
        return self._repository_call(call, value, walk)

    def _repository_call(self, call: ast.Call, value: ast.AST, walk: _Walk) -> bool:
        """Whether a call is of one repository function, in which the parameter is only used as it is here.

        Each parameter of each function is looked into once per search
        (``index.memo``): a result that leaned on one still being looked into
        (a cycle, taken as followed) is kept only for this walk, and a result
        that it is not followed is kept for good.
        """

        found = self._function(call.func.id, call) if isinstance(call.func, ast.Name) else None
        if found is None:
            return False
        module, function = found
        parameters = [arg.arg for arg in (*function.args.posonlyargs, *function.args.args)]
        if isinstance(value, ast.keyword):
            keywords = {arg.arg for arg in (*function.args.args, *function.args.kwonlyargs)}
            parameter = value.arg if value.arg in keywords else None
        else:
            before = call.args[: call.args.index(value)]  # type: ignore[arg-type]
            spread = any(isinstance(arg, ast.Starred) for arg in before)
            parameter = None if spread or len(before) >= len(parameters) else parameters[len(before)]
        if parameter is None or function.decorator_list:
            return False
        key = module.path, f"{function.name}:{function.lineno}", parameter
        memo = self.index.memo
        if ("parameter", key) in memo:
            return memo["parameter", key]
        if key in walk.seen:
            walk.assumed += 1
            return True  # Ends: a parameter still being looked into is taken as followed, for now.
        walk.steps -= 1
        if walk.steps < 0:
            return False  # Past the bound: not followed (fail closed).
        walk.seen.add(key)
        assumed = walk.assumed
        try:
            followed = all(
                module._followed(node, set(), None, walk)
                for node in ast.walk(function)
                if isinstance(node, ast.Name) and node.id == parameter
            )
        finally:
            walk.seen.discard(key)
        if not followed or walk.assumed == assumed:
            memo["parameter", key] = followed
        return followed

    def _function(self, name: str, site: ast.AST) -> tuple[_Module, ast.FunctionDef | ast.AsyncFunctionDef] | None:
        """The one function ``name`` is at ``site``, in this module or the one it is imported from."""

        found = self.lookup(name, site)
        if len(found) != 1:
            return None
        node, statement = found[0]
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            return self, node
        if isinstance(node, ast.alias) and isinstance(statement, ast.ImportFrom) and name in self.scan.imported:
            module, original, _ = self.scan.imported[name]
            paths = self.index.modules(module) if self.index.modules is not None else []
            other = _module(self.index, paths[0]) if original and len(paths) == 1 else None
            defined = other.bindings.get(original, []) if other is not None else []
            if other is not None and len(defined) == 1 and isinstance(defined[0].node, ast.FunctionDef | ast.AsyncFunctionDef):
                return other, defined[0].node
        return None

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

    def imported_uses(self, bound: str, alias: ast.alias) -> list[ast.Name]:
        """Every use of the name ``alias`` binds, a rebinding of it included: at module scope, or in the function that imports it."""

        return [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Name) and node.id == bound
            and (not (found := self.scopes.enclosing_bindings(node, node.id)) or alias in found)
        ]

    def module_uses(self, objects: _Objects) -> Iterable[tuple[str | None, ast.AST]]:
        """Each use here of a module object that holds the agent (``_Objects``) that may take one of its names elsewhere.

        By the name of the agent's module it reaches, or None for a use that
        may take any of them: the object itself used as a value, or read for
        a namespace dunder.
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
    ) -> Iterable[tuple[str | None, ast.AST]]:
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
                if id(at) not in reported and not self._lazy_submodule(at, member, objects):
                    reported.add(id(at))
                    yield None, at  # The object itself, as a value.
                continue
            attribute = chain[depth]
            step = _climb(self.parents, node, depth + 1)
            if attribute.startswith("__") and attribute.endswith("__"):
                if attribute not in _NAMING_DUNDERS and id(step) not in reported:
                    reported.add(id(step))
                    yield None, step  # Its namespace: any of its names.
                continue
            if member == objects.agent_module and not member.startswith(_FILE):
                if not self.consumed(step):
                    yield attribute, step
                continue
            pending.extend((following, depth + 1) for following in objects.step(member, attribute))

    def _lazy_submodule(self, node: ast.AST, member: str, objects: _Objects) -> bool:
        """``return app`` in a package's own module ``__getattr__``, under ``if name == "app":``, of its submodule ``app``.

        It gives back ``package.app``, which an import of the submodule binds
        anyway; whoever reads it reaches the package, and is asked about it as
        such. Under any other name (or none) it hands the module on.
        """

        if not isinstance(self.parents.get(node), ast.Return) or PurePosixPath(self.path).name != "__init__.py":
            return False
        submodule = objects.submodule_of(self.path, member)
        if submodule is None:
            return False
        tests: list[ast.expr] = []
        current: ast.AST | None = self.parents.get(node)
        # Ends: each step climbs to the node's one parent.
        while current is not None and not isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            parent = self.parents.get(current)
            if isinstance(parent, ast.If) and current in parent.body:
                tests.append(parent.test)
            current = parent
        if not (
            isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef)
            and current.name == "__getattr__"
            and self.parents.get(current) is self.tree
            and (current.args.posonlyargs or current.args.args)
        ):
            return False
        parameter = [*current.args.posonlyargs, *current.args.args][0].arg
        return any(_tests_name(test, parameter, submodule) for test in tests)


def _tests_name(test: ast.expr, parameter: str, submodule: str) -> bool:
    """``parameter == "submodule"``, either way round."""

    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)):
        return False
    sides = (test.left, *test.comparators)
    return any(isinstance(side, ast.Name) and side.id == parameter for side in sides) and any(
        isinstance(side, ast.Constant) and side.value == submodule for side in sides
    )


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

    def submodule_of(self, package_init: str, member: str) -> str | None:
        """The name ``member`` has in the package ``package_init`` is the ``__init__`` of, if it is its direct
        submodule there: the agent's module or a package on its path."""

        if member.startswith(_FILE):
            return None
        last = member.replace("/", ".").rsplit(".", 1)[-1]
        package = PurePosixPath(package_init).parent
        candidate = "/" + (package / last).as_posix() if str(package) != "." else "/" + last
        return last if self.kind(candidate) else None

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
        found = [_use(path, node, module) for node in module.unfollowed(names, line)]
        held = {name for name in names if module.holds(name, names, line)}
        found.extend(_through_links(index, path, line))
        objects = index.memo.get(("objects", path))
        if objects is None:
            objects = index.memo["objects", path] = _Objects(index, path)
        importers = _importers(index, path, objects)
        for batch in _batches(index, [importer for importer in importers if (importer, path) not in index.uses]):
            _prefetch(index, batch)
            for importer in batch:
                index.uses[importer, path] = _imports(index, importer, path, objects)
        for importer in importers:
            found.extend(item for name, item in index.uses[importer, path] if name is None or name in held)
    except RecursionError:
        return [Interference("use", path, line or 1, "is used in code nested too deeply to follow")]
    return sorted(set(found), key=lambda item: (item.path, item.line, item.text))


def _through_links(index: EvidenceIndex, path: str, line: int) -> list[Interference]:
    """Each tracked link that leads to ``path``, to a package on its path or to a directory above it.

    Another way to import the module, which no import is matched to: whatever
    imports it that way is not looked at. A link not read, or not followed
    within its bound, may be one (#1250 review; #1148's design).
    """

    if len(index.links) > MAX_LINKS:
        return [Interference("use", path, line, f"may be imported through a link, and the repository holds more than {MAX_LINKS}")]
    found = []
    for link, target in sorted(index.linked().items()):
        if target is None:
            found.append(Interference("use", link, 1, "is a link the search could not follow, which may lead to it"))
        elif target in {"", path} or path.startswith(target + "/"):
            found.append(Interference("use", link, 1, f"is a link to {target or 'the root'}, through which it may be imported"))
    return found


def _importers(index: EvidenceIndex, path: str, objects: _Objects) -> list[str]:
    """Every module that may reach ``path``: by an import of it, or of a package that holds it, or through a module object."""

    packages = [str(parent / "__init__.py") for parent in PurePosixPath(path).parents if str(parent) != "."]
    found = set(index.imported_by.get(path, ())).union(*(index.imported_by.get(package, ()) for package in packages))
    return sorted((found | objects.holders.keys()) - {path})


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


def _imports(index: EvidenceIndex, importer: str, path: str, objects: _Objects) -> list[tuple[str | None, Interference]]:
    """Each use another module makes of a name of module ``path`` that the search does not follow.

    By that name, or None for a use that may take any of them: what each agent
    of the module is asked about is read once, whichever agent asks first.
    """

    return list(_imported(index, importer, path, objects))


def _imported(index: EvidenceIndex, importer: str, path: str, objects: _Objects) -> Iterable[tuple[str | None, Interference]]:
    module = _module(index, importer)
    if module is None:
        yield None, Interference("use", importer, 1, "may use it, and the search could not read it again")
        return
    if index.modules is None:
        return
    for node in ast.walk(module.tree):
        if isinstance(node, ast.ImportFrom):
            yield from _from_import(index, importer, path, objects, module, node)
    yield from ((name, _use(importer, use, module)) for name, use in module.module_uses(objects))


def _from_import(
    index: EvidenceIndex, importer: str, path: str, objects: _Objects, module: _Module, node: ast.ImportFrom
) -> Iterable[tuple[str | None, Interference]]:
    """What one ``from … import …`` does with the agent's module: a name of it imported, or every name of an object that holds it."""

    assert index.modules is not None
    source = module.scan._relative(node) if node.level else node.module or ""
    if path not in index.modules(source):
        if any(alias.name == "*" for alias in node.names) and objects.of(source):
            # Every name of a module object that holds it: a module it binds among them.
            yield None, Interference("use", importer, node.lineno, f"imports every name of {source.lstrip('/')}, and may hand it on")
        return
    for alias in node.names:
        if alias.name == "*":
            yield None, Interference("use", importer, node.lineno, "imports every name of its module, and may hand it on")
            continue
        if importer not in index.imported_paths and escape_line(module.tree, node.lineno, alias.name):
            continue  # It hands it to the framework's own consumers alone.
        # Anything else: the consumers' alone is not all it does, or another module imports this one.
        uses = [use for use in module.imported_uses(alias.asname or alias.name, alias) if not module.consumed(use)]
        yield from ((alias.name, _use(importer, use, module)) for use in uses)
        if not uses:
            yield alias.name, Interference("use", importer, node.lineno, f"imports {alias.name}, and may hand it on")


__all__ = ["unfollowed_uses"]
