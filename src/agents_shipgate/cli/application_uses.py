"""Where an agent goes that the evidence search does not follow (#1147, part 2).

A reader that cannot follow an agent names the first use it refused; the others
sit behind it. Answering that one (a ``Runner.run`` beside the construction)
must not answer them, so once a doubt about an agent is answered, every use of
the agent is looked at (#1250 review):

- in its own module, each use of its names must be the framework's own
  consumer, a read, or a call of a repository function every use of that
  parameter in which is one of these; and its construction must be kept by
  names alone, given back by its builder, or handed to a consumer;
- a module that imports it by name must hand it to the framework's own
  consumers alone, and no repository module may import that module
  (``application_evidence.escape_line``, the rule for a reader that refused
  the import itself, so that a ``Runner.run`` beside the construction asks no
  less); otherwise each use there the search does not follow is a caveat, or
  the import itself when it follows every one;
- in any module that reaches the agent's module, or a package holding it (an
  import, ``importlib.import_module`` with a literal name, ``sys.modules`` by
  key, an alias of one of these), the module may not be used as a value, and
  its attribute of the agent's name is held to the rule above.

Any other use may take the agent to code the repository does not hold, which
may change its lists: a caveat that names the line. An agent whose construction
the comparison does not place keeps a caveat of its own, since its uses cannot
be told apart. Nothing here imports or runs repository code.

What is read is bounded: at most ``_HELD_MODULES`` parsed modules, of at most
``_HELD_BYTES`` of source, are held at once, read in batches of that size and
let go oldest first; what a module does with another's names is kept, and read
once per search. A helper function is looked into once per parameter
(``seen``), so the walk ends.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from functools import cached_property
from pathlib import PurePosixPath
from typing import Any

from agents_shipgate.cli.application_evidence import (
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
#: The most parsed modules held at once (``_hold``), and the most source bytes
#: of them: a syntax tree, with its scopes, is tens to hundreds of times its
#: source.
_HELD_MODULES = 32
_HELD_BYTES = 2 * 1024 * 1024


class _Module:
    """One module's uses of a name, and which of them are followed."""

    def __init__(self, path: str, tree: ast.Module, index: EvidenceIndex) -> None:
        self.path, self.tree, self.index = path, tree, index
        self.scan = _ModuleScan(path, tree, index.local_roots, index.modules)
        self.scan._bind_imports()
        self.scopes = ScopeIndex(tree)
        self.parents = self.scopes.parents
        self._modules_of: dict[str, set[str]] = {}

    @cached_property
    def bindings(self) -> dict[str, list[Any]]:
        """The module's own bindings, read only when a use asks (most of a module's never does)."""

        return _module_bindings(self.tree)[0]

    @cached_property
    def lookup(self) -> BindingsAt:
        return bindings_at(self.scopes, self.bindings)

    def unfollowed(self, names: set[str], line: int, seen: set[tuple[str, str, str]]) -> list[ast.AST]:
        """Each use of the agent built at ``line`` and called ``names`` that the search does not follow."""

        uses: list[ast.AST] = [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names and self._is_built(node, names, line)
        ]
        built = [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Call) and node.lineno == line and self._constructs(node.func)
        ]
        return [
            *(node for node in built if not self._named(node)),
            *(node for node in uses if not self._followed(node, names, line, seen)),
        ]

    def _constructs(self, func: ast.expr) -> bool:
        """A call of the framework's agent constructor, or of a class named like one (a subclass)."""

        func = func.value if isinstance(func, ast.Subscript) else func
        return self.scan._is_constructor(func) or (dotted_name(func) or "").rsplit(".", 1)[-1].endswith("Agent")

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

    def _named(self, call: ast.Call) -> bool:
        """Whether a construction is kept by names alone, given back by its builder, or handed to a consumer."""

        parent = self.parents.get(call)
        if isinstance(parent, ast.Assign | ast.AnnAssign):
            targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            # A class's name for it is an attribute, for whoever holds the class.
            return all(isinstance(target, ast.Name) for target in targets) and not isinstance(self.parents.get(parent), ast.ClassDef)
        return isinstance(parent, ast.Return | ast.Expr) or self._handed(call, set())

    def _followed(self, node: ast.expr, names: set[str], line: int | None, seen: set[tuple[str, str, str]]) -> bool:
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
        return self._handed(node, seen)

    def _handed(self, node: ast.expr, seen: set[tuple[str, str, str]]) -> bool:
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
        return self._repository_call(call, value, seen)

    def _repository_call(self, call: ast.Call, value: ast.AST, seen: set[tuple[str, str, str]]) -> bool:
        """Whether a call is of one repository function, in which the parameter is only used as it is here."""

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
        if key in seen:
            return True  # Ends: each parameter of each function is looked into once.
        seen.add(key)
        return all(
            module._followed(node, set(), None, seen)
            for node in ast.walk(function)
            if isinstance(node, ast.Name) and node.id == parameter
        )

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

    # -- another module's uses ----------------------------------------------

    def imported_uses(self, bound: str, alias: ast.alias) -> list[ast.Name]:
        """Every use of the name ``alias`` binds, a rebinding of it included: at module scope, or in the function that imports it."""

        return [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Name) and node.id == bound
            and (not (found := self.scopes.enclosing_bindings(node, node.id)) or alias in found)
        ]

    def modules_of(self, name: str) -> set[str]:
        """Every module ``name`` may hold here: each import of it, and the one module its every binding agrees on."""

        if name not in self._modules_of:
            found = {target for target in self.scan.import_targets.get(name, set()) if target}
            bound = self.scan._module_bound(name)
            self._modules_of[name] = found | ({bound} if bound else set())
        return self._modules_of[name]

    def module_uses(self, path: str) -> Iterable[tuple[str | None, ast.AST]]:
        """Each use here of the module ``path``, or of a package holding it, that may take one of its names elsewhere.

        The module, or a package holding it, used as a value (handed on,
        stored, ``getattr``'d) may take any of its names anywhere (None). Its
        attribute used any other way than the search follows is a use of the
        name it is (``app.support_agent``).
        """

        assert self.index.modules is not None
        spelled = _spellings(path)
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                held = self.modules_of(node.id)
            elif isinstance(node, ast.Call | ast.Subscript) and self.scan._dynamic_module(node):
                looked_up = self.scan._looked_up(node)
                held = {looked_up} if looked_up else set()
            else:
                continue
            if not held:
                continue
            chain, top = [], node
            # Ends: each step climbs to the node's one parent.
            while isinstance(parent := self.parents.get(top), ast.Attribute) and parent.value is top:
                chain.append(parent.attr)
                top = parent
            yield from self._module_use(node, held, chain, path, spelled)

    def _module_use(
        self, node: ast.AST, held: set[str], chain: list[str], path: str, spelled: set[str]
    ) -> Iterable[tuple[str | None, ast.AST]]:
        assert self.index.modules is not None
        for dotted in sorted(held):
            for depth in range(len(chain) + 1):
                if path not in self.index.modules(_member_of(dotted, chain[:depth])):
                    continue
                # The agent's module, reached ``depth`` attributes from ``node``.
                at = _climb(self.parents, node, min(depth + 1, len(chain)))
                if depth == len(chain):
                    if not self._lazy_submodule(at, path):
                        yield None, at  # The module itself, as a value.
                elif not self._followed(at, set(), None, set()):
                    yield chain[depth], at
                return
            reached = _member_of(dotted, chain)
            separator = "/" if reached.startswith("/") else "."
            if any(form.startswith(reached + separator) for form in spelled):
                yield None, _climb(self.parents, node, len(chain))  # A package holding it, as a value.
                return


    def _lazy_submodule(self, node: ast.AST, path: str) -> bool:
        """``return agent`` in a package's own module ``__getattr__``, of a submodule of that package.

        It gives back ``package.agent``, which an import of the submodule binds
        anyway; whoever reads it is a module that reaches the package, asked
        about it as such (``_importers``).
        """

        if not isinstance(self.parents.get(node), ast.Return) or PurePosixPath(self.path).name != "__init__.py":
            return False
        function = self.parents.get(node)
        # Ends: each step climbs to the node's one parent.
        while function is not None and not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            function = self.parents.get(function)
        submodule = PurePosixPath(path)
        holder = submodule.parent.parent if submodule.name == "__init__.py" else submodule.parent
        return (
            holder == PurePosixPath(self.path).parent
            and isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef)
            and function.name == "__getattr__"
            and self.parents.get(function) is self.tree
        )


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

    if line is None:
        # Its construction is not placed (two of one name, or none spelled):
        # which use is this agent's cannot be told (#1250 review).
        return [Interference("use", path, 1, "builds it where the comparison does not place its construction, so its uses are not followed")]
    try:
        module = _module(index, path)
        if module is None:
            return [Interference("use", path, line, "builds it in a module the search could not read again")]
        found = [_use(path, node, module) for node in module.unfollowed(names, line, set())]
        held = {name for name in names if module.holds(name, names, line)}
        for batch in _batches(index, [importer for importer in _importers(index, path) if (importer, path) not in index.uses]):
            _prefetch(index, batch)
            for importer in batch:
                index.uses[importer, path] = _imports(index, importer, path)
        for importer in _importers(index, path):
            found.extend(item for name, item in index.uses[importer, path] if name is None or name in held)
    except RecursionError:
        return [Interference("use", path, line, "is used in code nested too deeply to follow")]
    return sorted(set(found), key=lambda item: (item.path, item.line, item.text))


def _importers(index: EvidenceIndex, path: str) -> list[str]:
    """Every module whose imports may load ``path``, or a package that holds it."""

    packages = [str(parent / "__init__.py") for parent in PurePosixPath(path).parents if str(parent) != "."]
    found = set(index.imported_by.get(path, ())).union(*(index.imported_by.get(package, ()) for package in packages))
    return sorted(found - {path})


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


def _imports(index: EvidenceIndex, importer: str, path: str) -> list[tuple[str | None, Interference]]:
    """Each use another module makes of a name of module ``path`` that the search does not follow.

    By that name, or None for a use that may take any of them: what each agent
    of the module is asked about is read once, whichever agent asks first.
    """

    return list(_imported(index, importer, path))


def _imported(index: EvidenceIndex, importer: str, path: str) -> Iterable[tuple[str | None, Interference]]:
    module = _module(index, importer)
    if module is None:
        yield None, Interference("use", importer, 1, "may use it, and the search could not read it again")
        return
    if index.modules is None:
        return
    tree = module.tree
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        source = module.scan._relative(node) if node.level else node.module or ""
        if path not in index.modules(source):
            continue
        for alias in node.names:
            if alias.name == "*":
                yield None, Interference("use", importer, node.lineno, "imports every name of its module, and may hand it on")
                continue
            if importer not in index.imported_paths and escape_line(tree, node.lineno, alias.name):
                continue  # It hands it to the framework's own consumers alone.
            bound = alias.asname or alias.name
            every = module.imported_uses(bound, alias)
            uses = [use for use in every if not module._followed(use, set(), None, set())]
            yield from ((alias.name, _use(importer, use, module)) for use in uses)
            if not uses:
                # Not the consumers' alone, as a reader that refused the import asks (``escape_line``):
                # held for others (a re-export, a module another imports), or read as well.
                yield alias.name, Interference("use", importer, node.lineno, f"imports {alias.name}, and may hand it on")
    yield from ((name, _use(importer, use, module)) for name, use in module.module_uses(path))


__all__ = ["unfollowed_uses"]
