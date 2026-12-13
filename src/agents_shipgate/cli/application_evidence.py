"""When a whole-program doubt is raised at all (#1147, part 2).

"No other code can interfere with this agent" is a universal negative over a
Python program; it cannot be proven statically, and the readers' proofs stop
short of it in most real applications: a ``Runner.run(agent, …)`` beside the
construction, a builder reachable through ``importlib``, a ``sys.path`` line.
Those stops were raised as doubts on every row of the agent. This module
answers four narrower questions instead, from one syntax-tree pass over every
Python file of the commit (the whole repository, not only the compared scope;
test code excluded):

1. **Is there evidence of interference?** An assignment, ``del``, ``setattr``
   or namespace write to a framework name (``agents.Agent = …``,
   ``setattr(adk, "LlmAgent", …)``, ``Agent.__init__ = …`` on anything that
   can be a framework class or an agent), a module that
   binds a framework constructor name and is star-imported, a write to
   ``sys.modules``, ``sys.meta_path``, ``sys.path_hooks`` or
   ``builtins.__import__``, a repository module named like the framework that
   the import can find (at the repository root, at a compared scope's root,
   or anywhere once the repository writes ``sys.path``), and a write to an
   agent's capability fields (``x.tools = …``, ``x.tools.append(…)``,
   ``setattr(x, "tools", …)``, ``x.clone(tools=…)``), or one of its lists going
   where it may be changed (``list.remove(x.tools, t)``, ``drop(x.tools)``).
   ``inputs/agent_list_changes.py`` finds these in a module, for this search as
   for the compared files; which agent each is about, this search tells.
2. **Constructor identity is not escape.** What ``Agent`` names at a call site
   is a question about rebinding (item 1). Whether the constructed object is
   changed later is the capability-write search. A module that imports the
   constructed value is no doubt only when it hands it to the framework's
   own consumers alone and nothing imports that module (``escape_line``):
   the write search does not follow a value through other code.
3. **The framework's own consumers.** ``Runner.run``, ``Runner.run_sync``,
   ``Runner.run_streamed``, ``handoff``, ADK's ``Runner(agent=…)``,
   ``InMemoryRunner``, ``App``, ``AgentTool`` and the framework's agent
   constructors do not change an agent's capability lists, so handing an agent
   to them is not an escape. Where else it goes, ``application_uses`` finds.
4. **The whole repository.** One pass over every file, so a caller or a write
   outside the derived scope is seen.

What stays unanswerable — reflection, ``exec``, names built at run time, code
outside the repository — is stated once per answer as an assumption, never as
a per-row doubt. Nothing here imports or runs repository code.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from agents_shipgate.core.python_source import parse_python
from agents_shipgate.inputs.agent_list_changes import (
    COPIED,
    HANDED_ON,
    REPLACED,
    ListChange,
    list_changes,
    stands_in,
)
from agents_shipgate.inputs.list_expressions import CAPABILITY_FIELDS as _CAPABILITIES
from agents_shipgate.inputs.tool_reach import _BUILTIN_NAMES as _BUILTINS

SDK = "openai_agents_sdk"
ADK = "google_adk"
BOTH = frozenset({SDK, ADK})

#: Names the readers rely on as a framework's agent constructors and tool
#: wrappers, by the frameworks that export them.
_EXPORTS: dict[str, frozenset[str]] = {
    "Agent": BOTH,
    "LlmAgent": frozenset({ADK}),
    "function_tool": frozenset({SDK}),
    "FunctionTool": frozenset({ADK}),
    "LongRunningFunctionTool": frozenset({ADK}),
}
#: A class's or function's construction and lookup protocol: a write to one,
#: on any receiver, can change what calling a framework constructor builds.
_CONSTRUCTION_DUNDERS = frozenset(
    {
        "__init__",
        "__new__",
        "__call__",
        "__init_subclass__",
        "__class__",
        "__code__",
        "__defaults__",
        "__kwdefaults__",
        "__bases__",
        "__dict__",
        "__getattr__",
        "__getattribute__",
        "__setattr__",
        "__set_name__",
        "__class_getitem__",
    }
)
_MUTATORS = frozenset(
    {"append", "extend", "insert", "remove", "pop", "clear", "sort", "reverse", "__setitem__", "__delitem__", "__iadd__"}
)
_TABLE_MUTATORS = _MUTATORS | {"update", "setdefault", "popitem"}
_FRAMEWORK_ROOTS = {"agents": SDK, "openai_agents": SDK}
#: Framework callables that take an agent and do not change its capability
#: lists, by the tail of their import path (item 3).
_CONSUMERS: dict[str, frozenset[str]] = {
    SDK: frozenset({"Runner.run", "Runner.run_sync", "Runner.run_streamed", "handoff", "Agent", "RunConfig"}),
    ADK: frozenset(
        {
            "Runner",
            "InMemoryRunner",
            "App",
            "AgentTool",
            "Agent",
            "LlmAgent",
            "SequentialAgent",
            "ParallelAgent",
            "LoopAgent",
        }
    ),
}
@dataclass(frozen=True)
class Stop:
    """Where a reader's proof that nothing else interferes stopped, read from its reason.

    ``kinds`` names what stopped it, each answered by the search:

    - ``census``: the builder's callers could not all be found (reflection,
      dynamic imports, computed access, a bound). The census only gathers the
      modules whose import patches the proof checks; the search reads them all.
    - ``import_search``: ``sys.path`` or an import-search carrier changes. Only
      a repository module named like the framework could then shadow it.
    - ``definition``: a tool's definition was read through such a search
      (``definition`` holds its scope-relative path). Only another repository
      module at the same import path could then be the one bound.
    - ``escape``: another module imports the constructed value. Not a doubt
      about its constructor when that module only hands it to the framework's
      own consumers and no repository module imports that module
      (``escape_line``); anything else it does stays as read.
    - ``consumer``: the framework namespace is used where the reader does not
      follow it (``consumer_at``). Not a doubt when every framework name on that
      line is a call of the framework's own consumer (item 3).
    - ``reassign``: an import the scope does not read could rebind the
      constructor name; the search reads it.
    """

    kinds: frozenset[str]
    consumer_at: tuple[str, int] | None = None
    definition: str | None = None
    #: ``escape``: where the import is and the name it retains.
    escape_at: tuple[str, int, str] | None = None


_PLACE = r"[\w.\-/]+\.py:\d+"
_ISSUES = (
    ("census", re.compile(r"the constructor caller census is not established: .+")),
    (
        "import_search",
        re.compile(
            rf"{_PLACE} (?:changes or retains [\w.]+; import search identity is unread"
            r"|has unread import-search carrier identity"
            r"|retains an imported sys/site namespace; import search identity is unread)"
        ),
    ),
    (
        "escape",
        re.compile(
            r"an import at (?P<path>[\w.\-/]+\.py):(?P<line>\d+) retains the constructed value from "
            rf"{_PLACE} through '(?P<name>[^']+)'"
        ),
    ),
    ("consumer", re.compile(r"a framework constructor or namespace is retained or used opaquely in (?P<path>[\w.\-/]+\.py):(?P<line>\d+)")),
    (
        "reassign",
        re.compile(
            rf"{_PLACE} imports '[^']+' from above the read scope, which is not read and could reassign it"
        ),
    ),
)
_AGENT = r"(?:OpenAI Agents SDK agent '[^']*' at " + _PLACE + r"|Google ADK agent '[^']*')"
_DEFINITION = re.compile(
    r"OpenAI Agents SDK agent '[^']*' at " + _PLACE + r" binds '[^']*' \((?P<definition>[\w.\-/]+\.py):\d+\), but "
    r"(?P<search>.+?); the definition read for it is not established as the one bound\."
)
_CONSTRUCTOR = re.compile(r"(?P<prefix>.*?)constructor identity is not established: (?P<issue>.+?)\.?")
_REACHED = re.compile(
    r"'[^']+' \([^)]*\) may be reached through (?:reflection|dynamic import machinery|a dynamic import) at " + _PLACE
)


def _issue(issue: str) -> tuple[str, re.Match[str]] | None:
    for kind, pattern in _ISSUES:
        found = pattern.fullmatch(issue)
        if found is not None:
            return kind, found
    return None


def _definition_stop(tool: re.Match[str], text: str) -> Stop | str | None:
    """A tool's definition read through an import search: its stop, the rest of ``text`` to read, or None."""

    found = _issue(tool.group("search"))
    if found is None or found[0] != "import_search":
        return None
    rest = text[tool.end():]
    if not rest:
        return Stop(frozenset({"definition", "import_search"}), definition=tool.group("definition"))
    if not rest.startswith("; "):
        return None
    return rest[2:]


def parse_stop(reason: str) -> Stop | None:
    """The proof stop ``reason`` states, or None when it states anything else.

    A whole grammar, never a marker search: a reason the grammar does not read
    in full — evidence, an unread list, a reason it has not seen — is not a
    stop, and stays as it was.
    """

    definition: str | None = None
    kinds: set[str] = set()
    consumer: tuple[str, int] | None = None
    text = reason
    tool = _DEFINITION.match(text)
    if tool is not None:
        read = _definition_stop(tool, text)
        if read is None or isinstance(read, Stop):
            return read
        kinds |= {"definition", "import_search"}
        definition = tool.group("definition")
        text = read
    constructor = _CONSTRUCTOR.fullmatch(text)
    if constructor is not None:
        prefix = constructor.group("prefix")
        if not re.fullmatch(rf"(?:the |{_AGENT}: its )", prefix):
            return None
        found = _issue(constructor.group("issue"))
        if found is None:
            return None
        kinds.add(found[0])
        if found[0] == "consumer":
            consumer = (found[1].group("path"), int(found[1].group("line")))
        escape = None
        if found[0] == "escape":
            escape = (found[1].group("path"), int(found[1].group("line")), found[1].group("name"))
        return Stop(frozenset(kinds), consumer, definition, escape)
    # A census detail stated on its own: "Google ADK agent 'a': 'f' (x.py:3)
    # may be reached through dynamic import machinery at y.py:6".
    bare = re.sub(r"^Google ADK agent '[^']*': ", "", text)
    if not kinds and all(_REACHED.fullmatch(part) for part in bare.split("; ")):
        return Stop(frozenset({"census"}))
    return None


def consumer_line(tree: ast.Module, line: int, local_roots: frozenset[str] | set[str] = frozenset()) -> bool:
    """Whether a reader's opaque use at ``line`` is no escape of the framework (items 2 and 3).

    The reader names the first use of the constructor's namespace it could not
    follow; others may sit behind it. So the answer is module-wide: every use
    of a framework name in the module must be one the framework itself owns —
    a call of the framework's own code (``Runner.run``, ``InMemoryRunner(…)``,
    an agent or tool constructor), a framework value handed to such a call
    (``tools=[google_search]``), a decorator, an annotation or an
    ``isinstance`` test. A framework name handed to other code, stored,
    returned or written leaves the stop as read. On the flagged line itself,
    every call must be of the framework, of code the repository holds (whose
    writes the search reads) or a built-in: a module value handed there to code
    the repository does not hold leaves the stop as read too.
    """

    scan = _ModuleScan("", tree, set(local_roots))
    scan._bind_imports()
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    used = [node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id in scan.framework]
    if not all(_owned_use(scan, parents, name) for name in used):
        return False
    if not _line_calls_owned(scan, tree, line):
        return False
    return bool(used) or any(isinstance(node, ast.Call) and node.lineno == line for node in ast.walk(tree))


def _line_calls_owned(scan: _ModuleScan, tree: ast.Module, line: int) -> bool:
    """Every call on ``line`` is of the framework, of code the repository holds, or a built-in."""

    defined = {
        node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
    }
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or call.lineno != line:
            continue
        root = _root_name(call.func)
        if root is None:
            return False  # A computed callee.
        if root in scan.framework or root in defined:
            continue
        if root in scan.imported:
            if scan.imported[root][2]:
                continue  # Repository code: the search reads its writes.
            return False
        if root not in _BUILTIN_NAMES:
            return False
    return True


def escape_line(tree: ast.Module, line: int, name: str) -> bool:
    """Whether a module that imports a constructed value only hands it to the framework (item 2).

    The import at ``line`` must bind ``name`` by ``from … import``, and every
    use in the module of the name it binds must be an argument of the
    framework's own consumer (``Runner(agent=…)``, ``Runner.run(agent, …)``,
    another agent's constructor) or an ``isinstance`` test; there must be one.
    An unused import (a re-export), a module import, an attribute of the
    value, a store, or any other use leaves the stop as read. Whether other
    repository code imports this module is the caller's to check.
    """

    bound, imported = None, None
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.lineno <= line <= (node.end_lineno or node.lineno):
            for alias in node.names:
                if alias.name == name:
                    bound, imported = alias.asname or alias.name, alias
    if bound is None:
        return False
    scan = _ModuleScan("", tree, set())
    scan._bind_imports()
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    uses = [node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == bound]
    # Any other binding of the name may replace the imported value without a
    # use the check below sees: another import (``import vendor as agent``),
    # a ``def`` or ``class`` of that name, or a function's ``global``/``nonlocal``
    # declaration, under which an import or a ``del`` rebinds the module's name.
    if any(
        isinstance(node, ast.alias) and node is not imported and (node.asname or node.name.split(".", 1)[0]) == bound
        or isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and node.name == bound
        or isinstance(node, ast.Global | ast.Nonlocal) and bound in node.names
        for node in ast.walk(tree)
    ):
        return False
    return bool(uses) and all(_consumed(scan, parents, use) for use in uses)


def _consumed(scan: _ModuleScan, parents: dict[int, ast.AST], name: ast.Name) -> bool:
    """``name`` is handed, as it is, to the framework's own consumer, or tested with ``isinstance``."""

    if not isinstance(name.ctx, ast.Load):
        return False
    current: ast.AST = name
    # Ends, as every walk over ``parents`` does: each step climbs to the node's one parent.
    while id(current) in parents and isinstance(parents[id(current)], ast.List | ast.Tuple | ast.Starred | ast.keyword):
        current = parents[id(current)]
    call = parents.get(id(current))
    if not isinstance(call, ast.Call) or call.func is current:
        return False
    if isinstance(call.func, ast.Name) and call.func.id == "isinstance" and call.args[:1] == [current]:
        return True
    return _is_consumer(scan, call.func)


def _is_consumer(scan: _ModuleScan, func: ast.expr) -> bool:
    """A call of the framework's own consumer: ``Runner.run``, ADK's ``Runner``, an agent constructor."""

    callee, chain = _root_name(func), []
    if callee not in scan.framework:
        return False
    while isinstance(func, ast.Attribute | ast.Subscript | ast.Call):
        if isinstance(func, ast.Attribute):
            chain.insert(0, func.attr)
        func = func.func if isinstance(func, ast.Call) else func.value
    family, dotted = scan.framework[callee]
    return ".".join([dotted.rsplit(".", 1)[-1], *chain]) in _CONSUMERS[family]


def _owned_use(scan: _ModuleScan, parents: dict[int, ast.AST], name: ast.Name) -> bool:
    if not isinstance(name.ctx, ast.Load):
        return False
    node: ast.AST = name
    while id(node) in parents and isinstance(parents[id(node)], ast.Attribute | ast.Subscript) and (
        parents[id(node)].value is node  # type: ignore[attr-defined]
    ):
        node = parents[id(node)]
    parent = parents.get(id(node))
    if isinstance(parent, ast.Call) and parent.func is node:
        return True  # The framework's own code, called: it changes no repository agent's lists.
    # A framework value handed to the framework's own call: ``tools=[google_search]``.
    current_value: ast.AST = node
    while id(current_value) in parents and isinstance(parents[id(current_value)], ast.List | ast.Tuple | ast.Starred | ast.keyword):
        current_value = parents[id(current_value)]
    call = parents.get(id(current_value))
    if isinstance(call, ast.Call) and call.func is not current_value and _root_name(call.func) in scan.framework:
        return True
    if isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and node in parent.decorator_list:
        return True
    # An annotation: an argument's, a return's or an annotated assignment's.
    current: ast.AST = node
    while id(current) in parents and isinstance(parents[id(current)], ast.Subscript | ast.BinOp | ast.Tuple | ast.List):
        current = parents[id(current)]
    owner = parents.get(id(current))
    if isinstance(owner, ast.arg | ast.AnnAssign) and owner.annotation is current:
        return True
    if isinstance(owner, ast.FunctionDef | ast.AsyncFunctionDef) and owner.returns is current:
        return True
    return (
        isinstance(owner, ast.Call)
        and isinstance(owner.func, ast.Name)
        and owner.func.id in {"isinstance", "issubclass"}
        and current in owner.args[1:]
    )


#: Names Python binds without an import: never repository code to search, and
#: never handed an agent by the frameworks' own calls. Written out in
#: ``tool_reach``: the scanner imports no ``builtins``.
_BUILTIN_NAMES = _BUILTINS
#: The most files and bytes one side's search reads.
MAX_FILES = 20_000
MAX_BYTES = 128 * 1024 * 1024
MAX_FILE_BYTES = 2_000_000
#: The most places one doubt names before it counts the rest.
MAX_PLACES = 3
#: The longest link read; the most links one may lead through, as the system
#: follows them; the most links read; and the parts all of them together may
#: walk (#1148's caller search, shared).
MAX_LINK_BYTES = 4096
MAX_LINKS_FOLLOWED = 40
MAX_LINKS = 20_000
MAX_LINK_STEPS = 200_000


@dataclass(frozen=True)
class Interference:
    """One piece of evidence, at a repository-relative ``path`` and ``line``."""

    kind: str  # framework_name | import_table | shadow | capability | binding | use
    path: str
    line: int
    text: str
    families: frozenset[str] = BOTH
    #: Capability writes and escapes: the name the receiver or argument
    #: resolves to, and the module it was imported from (``None``: this one).
    target: str | None = None
    module: str | None = None
    copy: bool = False
    #: The receiver's one binding in its module is the import it is tied to:
    #: only then may a write through it be set aside as another agent's
    #: (``from m import x`` then ``x = other`` may be anything; #1250 review).
    sole_import: bool = False
    #: The lists it may change, by the attribute they are kept under.
    capabilities: frozenset[str] = _CAPABILITIES
    #: The ``(module tail, class)`` the object it changes is built from.
    built_from: tuple[str, str] | None = None

    @property
    def place(self) -> str:
        return f"{self.path}:{self.line}"


@dataclass
class EvidenceIndex:
    """What one commit's repository says about interference."""

    files: int = 0
    incomplete: str | None = None
    items: list[Interference] = field(default_factory=list)
    #: ``sys.path`` and ``site.addsitedir`` writes: not interference alone.
    path_writes: list[tuple[str, int]] = field(default_factory=list)
    #: Repository modules named like a framework's package, by framework:
    #: ``(container directory, module path)``.
    framework_modules: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    #: Every directory and module name the repository holds: what an import
    #: of repository code can name.
    local_roots: set[str] = field(default_factory=set)
    #: Every product ``.py`` path searched.
    paths: list[str] = field(default_factory=list)
    #: Every repository path some repository import may load (generous: by
    #: path suffix, so a module is never taken for one nothing imports).
    imported_paths: set[str] = field(default_factory=set)
    #: ``module path -> names other code binds in it from outside``
    #: (``other.x = …``, ``del other.x``, ``setattr(other, "x", …)``); None
    #: for a write that may bind any name (a computed ``setattr``, a
    #: namespace write). ``"*"`` holds writes into a module the search
    #: cannot name, which may be any module (#1250 review).
    external_bindings: dict[str, set[str | None]] = field(default_factory=dict)
    #: ``module path -> paths whose imports may load it`` (as generous).
    imported_by: dict[str, set[str]] = field(default_factory=dict)
    #: Files the search read, read and parsed again in one batch, since it
    #: keeps no syntax tree: ``path -> tree``, None for one it does not hold or
    #: cannot parse.
    trees: Callable[[list[str]], dict[str, ast.Module | None]] = field(
        default=lambda paths: dict.fromkeys(paths), repr=False
    )
    #: The repository's files, by what an import may name them.
    modules: _Modules | None = field(default=None, repr=False)
    #: What ``application_uses`` holds of it, by path: bounded (``application_uses``).
    read: dict[str, Any] = field(default_factory=dict, repr=False)
    #: The size of each file the search read, by path.
    sizes: dict[str, int] = field(default_factory=dict, repr=False)
    #: ``(importer, module) -> uses`` ``application_uses`` found, kept once read.
    uses: dict[tuple[str, str], Any] = field(default_factory=dict, repr=False)
    #: ``module path -> name -> modules`` every import in it binds the name to
    #: (``import a.b`` binds ``a``), and ``(bound, module, name)`` of each
    #: ``from module import name`` of repository code: what the uses search
    #: follows a module object through (``application_uses``).
    import_binds: dict[str, dict[str, set[str]]] = field(default_factory=dict, repr=False)
    name_imports: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict, repr=False)
    #: What ``application_uses`` worked out once per search, by key.
    memo: dict[Any, Any] = field(default_factory=dict, repr=False)
    #: ``module -> where it may load a module by a name built at run time`` (``_ModuleScan.loader_sites``).
    loader_sites: dict[str, list[tuple[int, str, str | None, str | None]]] = field(default_factory=dict, repr=False)
    #: ``(module, line, the module written into)`` of each write into ``builtins`` or a module the repository does not hold.
    foreign_writes: list[tuple[str, int, str]] = field(default_factory=list, repr=False)
    #: ``(path, object, size)`` of every tracked link, test code aside, and a
    #: reader of their blobs (#1250 review; the design of #1148's caller search).
    links: list[tuple[str, str, int]] = field(default_factory=list, repr=False)
    read_links: Callable[[list[tuple[str, str, int]]], dict[str, str]] | None = field(default=None, repr=False)
    _linked: dict[str, str | None] | None = field(default=None, repr=False)

    def linked(self) -> dict[str, str | None]:
        """``link -> the repository path it leads to`` (``""`` for the root), for each tracked link; None
        for one whose path in the repository is not known: not read, not followed within
        ``MAX_LINK_STEPS``, leaving the repository (it may come back in by the checkout's own name or an
        absolute path, ``pkg_link -> ../proj/pkg``), or in a loop.

        From the links' own blobs: nothing on disk is opened, followed or
        asked. Ends, in memory and time bounded by the links' bytes and
        ``MAX_LINK_STEPS`` (:func:`_led_to`); a caller asks only when there are
        at most ``MAX_LINKS``.
        """

        if self._linked is None:
            readable = [item for item in self.links if item[2] <= MAX_LINK_BYTES]
            texts = self.read_links(readable) if readable and self.read_links is not None else {}
            budget = [MAX_LINK_STEPS]
            self._linked = {}
            for path, _, _ in sorted(self.links):
                # Unread, not followed within the bound, out of the repository
                # (which a path may come back into: #1250 review) or in a loop:
                # None, which leaves the search open.
                led = _led_to(path, texts, budget) if path in texts else _UNFOLLOWED
                self._linked[path] = led if isinstance(led, str) else None
        return self._linked

    def rebinding(self, family: str, roots: set[str], *, path_changed: bool = False) -> list[Interference]:
        """Evidence that what a framework name resolves to is not the framework's.

        ``roots`` are the directories an import is resolved from without any
        ``sys.path`` change (the repository root and the compared scopes'
        roots). ``path_changed``: the reason itself names a ``sys.path`` change.
        """

        found = [
            item for item in self.items if item.kind in {"framework_name", "import_table"} and family in item.families
        ]
        for container, module in self.framework_modules.get(family, []):
            if container in roots:
                found.append(
                    Interference(
                        "shadow",
                        module,
                        1,
                        f"is a repository module named like the {_LABEL[family]} package",
                        frozenset({family}),
                    )
                )
            elif self.path_writes or path_changed:
                path, line = self.path_writes[0] if self.path_writes else (module, 1)
                found.append(
                    Interference(
                        "shadow",
                        path,
                        line,
                        f"changes sys.path while the repository holds {module}, named like the "
                        f"{_LABEL[family]} package",
                        frozenset({family}),
                    )
                )
        return sorted(set(found), key=lambda item: (item.path, item.line, item.text))

    def import_root(self, scope: str) -> str:
        """Where a compared scope's modules are imported from: its outermost enclosing non-package."""

        root = PurePosixPath(scope) if scope not in {"", "."} else PurePosixPath("")
        # Ends: each step drops the last component of a relative path.
        while str(root) not in {"", "."} and f"{root.as_posix()}/__init__.py" in self.paths:
            root = root.parent
        return "" if str(root) in {"", "."} else root.as_posix()

    def same_module_elsewhere(self, path: str, relative: str) -> list[str]:
        """Other repository files an import of ``relative`` (read at ``path``) could also find."""

        return sorted(
            other
            for other in self.paths
            if other != path and (other == relative or other.endswith("/" + relative))
        )

    def about_agents(self) -> list[Interference]:
        return [item for item in self.items if item.kind in {"capability", "binding"}]


_LABEL = {SDK: "OpenAI Agents SDK", ADK: "Google ADK"}


def build_index(
    files: list[tuple[str, str, int]],
    read_blobs: Callable[[list[tuple[str, str, int]]], dict[str, str]],
    *,
    is_test: Callable[[str], bool],
    read_heads: Callable[[list[tuple[str, str, int]]], dict[str, bytes]] | None = None,
) -> EvidenceIndex:
    """Search ``files`` once: ``(path, object, size)`` of every ``.py`` blob, and of every
    file without an extension, which is searched when its first line runs Python.

    A Python script counts toward the bounds as a module does: one too large,
    or one that does not decode, leaves the search incomplete (#1250 review).
    """

    index = EvidenceIndex()
    product = [item for item in files if not is_test(item[0])]
    modules = [item for item in product if item[0].endswith(".py")]
    candidates = [item for item in product if not item[0].endswith(".py")]
    if read_heads is None:
        read = read_blobs(candidates)
        heads = {path: text.encode("utf-8").split(b"\n", 1)[0] for path, text in read.items()}
    else:
        heads = read_heads(candidates) if candidates else {}
    unheaded = next((path for path, _, _ in candidates if path not in heads), None)
    scripts = [item for item in candidates if _python_script(heads.get(item[0], b""))]
    product = modules + scripts
    index.files = len(product)
    index.paths = sorted(path for path, _, _ in modules)
    index.incomplete = _over_bounds(product)
    if index.incomplete is None and unheaded is not None and read_heads is not None:
        index.incomplete = f"{unheaded} could not be read"
    if index.incomplete is not None:
        return index
    texts = read_blobs(product)
    missing = next((path for path, _, _ in product if path not in texts), None)
    if missing is not None:
        index.incomplete = f"{missing} could not be read"
        return index
    for path in index.paths:
        _note_module_name(index, path)
    index.modules = _Modules(index.paths)
    scans = _scan_modules(index, product, texts, index.modules)
    if scans is not None:
        _link_modules(index, scans, index.modules)
    blobs = {item[0]: item for item in product}
    index.sizes = {path: size for path, _, size in product}

    def trees(paths: list[str]) -> dict[str, ast.Module | None]:
        held = [blobs[path] for path in paths if path in blobs]
        texts = read_blobs(held) if held else {}
        return {path: _parsed(path, texts) for path in paths}

    index.trees = trees
    return index


#: What :func:`_led_to` answers for a link it did not follow within its bound.
_UNFOLLOWED = object()
#: Calls that load a module, or look one up, by a name or path (#1250 review; #1148's list).
LOADERS = frozenset({
    "import_module", "__import__", "load_module", "module_from_spec", "spec_from_file_location", "spec_from_loader",
    "load_source", "load_compiled", "load_package", "run_path", "run_module", "getmodule", "resolve_name", "locate",
    "SourceFileLoader", "SourcelessFileLoader", "zipimporter",
})
#: Modules whose attributes load modules or reach every module.
_MACHINERY = frozenset({"importlib", "imp", "runpy", "pkgutil", "zipimport", "sys", "builtins", "pydoc"})
_FORMAT_FIELD = re.compile(r"\{[^{}]*\}")
_PERCENT_FIELD = re.compile(r"%(?:\([^()]*\))?[-#0 +]*(?:\*|[1-9]\d*)?(?:\.(?:\*|\d+))?[a-zA-Z]")


def literal_start(node: ast.expr) -> str | None:
    """The literal text a string computed at run time starts with: ``f"plug.{name}"``,
    ``"plug." + name``, ``"plug.{}".format(name)``, ``"plug.%s" % name`` (#1148's reading)."""

    # Ends: each step descends to a ``+``'s left operand.
    while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        node = node.left
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        first = node.values[0] if node.values else None
        return first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        template, fields = node.func.value, _FORMAT_FIELD
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        template, fields = node.left, _PERCENT_FIELD
    else:
        return None
    if not (isinstance(template, ast.Constant) and isinstance(template.value, str)):
        return None
    return fields.split(template.value, 1)[0]
#: What separates a link target's parts: a link made on Windows spells them with ``\\`` (#1252 review).
_LINK_PARTS = re.compile(r"[/\\]")
#: An absolute target: from the root, a drive, or a network share.
_ABSOLUTE_TARGET = re.compile(r"[/\\]|[A-Za-z]:")


def _led_to(path: str, links: dict[str, str], budget: list[int]) -> str | object | None:
    """The repository path the link at ``path`` leads to, once each link on the way is followed.

    ``links`` holds each link's own text, by its path. None when it leaves the
    repository, or passes through more than ``MAX_LINKS_FOLLOWED`` links,
    where the system refuses it too (a loop). ``_UNFOLLOWED`` once ``budget``,
    the parts every link together may walk, is spent: what it leads to is then
    not known.
    """

    #: The path so far, each prefix of it spelled once.
    at: list[str] = []
    pending = _LINK_PARTS.split(path)[::-1]
    followed = 0
    # Ends: each step pops a part, and parts are added only by following a
    # link, at most ``MAX_LINKS_FOLLOWED + 1`` times, each by at most
    # ``MAX_LINK_BYTES`` of them; the budget bounds all links together.
    while pending:
        budget[0] -= 1
        if budget[0] < 0:
            return _UNFOLLOWED
        part = pending.pop()
        if part == "..":
            if not at:
                return None
            at.pop()
        elif part not in {"", "."}:
            spelled = f"{at[-1]}/{part}" if at else part
            if len(spelled) > MAX_LINK_BYTES:
                return None  # Longer than any path the system resolves.
            target = links.get(spelled)
            if target is None:
                at.append(spelled)
                continue
            followed += 1
            if _ABSOLUTE_TARGET.match(target) or followed > MAX_LINKS_FOLLOWED:
                return None
            pending.extend(_LINK_PARTS.split(target)[::-1])
    return at[-1] if at else ""


def _parsed(path: str, texts: dict[str, str]) -> ast.Module | None:
    try:
        return parse_python(texts[path], filename=path)
    except (KeyError, SyntaxError, ValueError, RecursionError):
        return None


def _python_script(head: bytes) -> bool:
    """Whether a file's first line is a shebang that runs Python."""

    first = head.split(b"\n", 1)[0]
    return first.startswith(b"#!") and b"python" in first


def _over_bounds(product: list[tuple[str, str, int]]) -> str | None:
    """Why the search would read more than its bounds allow, or None."""

    if len(product) > MAX_FILES:
        return f"the repository holds more than {MAX_FILES} Python files"
    if sum(size for _, _, size in product) > MAX_BYTES:
        return f"the repository's Python files exceed {MAX_BYTES // (1024 * 1024)} MB"
    large = next((path for path, _, size in product if size > MAX_FILE_BYTES), None)
    if large is not None:
        return f"{large} exceeds {MAX_FILE_BYTES} bytes"
    return None


def _scan_modules(
    index: EvidenceIndex, product: list[tuple[str, str, int]], texts: dict[str, str], modules: _Modules
) -> dict[str, _ModuleScan] | None:
    """Parse and scan every module once; None, with ``index.incomplete`` set, when one does not parse."""

    scans: dict[str, _ModuleScan] = {}
    for path, _, _ in sorted(product):
        try:
            # The shared parser keeps a repository's own invalid escapes
            # (SyntaxWarning) out of this search's output.
            tree = parse_python(texts[path], filename=path)
        except (SyntaxError, ValueError, RecursionError):
            index.incomplete = f"{path} could not be parsed"
            return None
        scan = _ModuleScan(path, tree, index.local_roots, modules)
        try:
            scan.run()
            scan.list_changes(texts[path])
        except RecursionError:
            index.incomplete = f"{path} is nested too deeply to search"
            return None
        scan.forget_tree()
        scans[path] = scan
        index.items.extend(scan.items)
        index.path_writes.extend(scan.path_writes)
    return scans


def _link_modules(index: EvidenceIndex, scans: dict[str, _ModuleScan], modules: _Modules) -> None:
    """What the modules do to each other: imports, writes into re-exported framework names, star imports."""

    for path, scan in scans.items():
        for other in {other for module in scan.import_names for other in modules(module)} - {path}:
            index.imported_paths.add(other)
            index.imported_by.setdefault(other, set()).add(path)
    stand_ins = _stand_ins(scans)
    defining = _defining(scans)
    index.items = [item for item in index.items if not _plain_class(item.built_from, defining, stand_ins)]
    _record_bindings(index, scans)
    for scan in scans.values():
        for module, name in scan.module_writes:
            for written in ["*"] if module is None else modules(module):
                index.external_bindings.setdefault(written, set()).add(name)
    # Which names each module binds to a framework name, through any chain of
    # repository re-exports; a write into one is a write to the framework.
    reexported = _reexported_names(scans, modules)
    for path, scan in scans.items():
        for module, name, line, text in scan.reexport_writes:
            if any(name in reexported.get(other, ()) for other in modules(module)):
                index.items.append(Interference("framework_name", path, line, f"{text}, a re-exported framework name"))
    _star_exports(index, scans)
    index.path_writes.sort()


def _defining(scans: dict[str, _ModuleScan]) -> dict[str, list[_ModuleScan]]:
    """The scans of the modules a class may be imported from, by module tail, and by ``/path`` for the module itself."""

    defining: dict[str, list[_ModuleScan]] = {}
    for path, scan in scans.items():
        defining.setdefault(_module_tail(path), []).append(scan)
        defining[f"/{path}"] = [scan]  # A class of this very module.
    return defining


def _record_bindings(index: EvidenceIndex, scans: dict[str, _ModuleScan]) -> None:
    """What each module binds to a module, for the uses search (``application_uses``)."""

    for path, scan in scans.items():
        bound = {name: {target for target in targets if target} for name, targets in scan.import_targets.items()}
        index.import_binds[path] = {name: targets for name, targets in bound.items() if targets}
        index.name_imports[path] = list(scan.local_imports)
        if scan.loader_sites:
            index.loader_sites[path] = list(scan.loader_sites)
        index.foreign_writes.extend((path, line, text) for line, text in scan.foreign_writes)


def _plain_class(
    built_from: tuple[str, str] | None, defining: dict[str, list[_ModuleScan]], stand_ins: frozenset[str]
) -> bool:
    """Whether every repository module that name may be imported from defines it as a class that is no agent's.

    Not one that may stand in for another object (``stand_ins``): its call
    may give back the agent itself, or its instance answer with the agent's
    attributes (#1250 review). ``("/path", class)`` is a class of that very
    module.
    """

    tail, name = built_from or ("", "")
    scans = defining.get(tail, []) if built_from else []
    return bool(scans) and name not in stand_ins and all(name in scan.plain_classes for scan in scans)


def _stand_ins(scans: dict[str, _ModuleScan]) -> frozenset[str]:
    """Every repository class that may stand in for another object, by name, a class derived from one included."""

    found = {name for scan in scans.values() for name in scan.stand_ins}
    derived: dict[str, set[str]] = {}
    for scan in scans.values():
        for name, bases in scan.class_bases.items():
            for base in bases:
                derived.setdefault(base, set()).add(name)
    pending = list(found)
    while pending:  # Ends: a name is added, and pending, once.
        for name in derived.get(pending.pop(), ()):
            if name not in found:
                found.add(name)
                pending.append(name)
    return frozenset(found)


def _reexported_names(scans: dict[str, _ModuleScan], modules: _Modules) -> dict[str, set[str]]:
    """``path -> names that module binds to a framework name``, through repository re-export chains."""

    reexported = {path: set(scan.framework) for path, scan in scans.items()}
    grown = True
    while grown:  # Ends: a round that continues adds a name some import statement binds, once per module.
        grown = False
        for path, scan in scans.items():
            for bound, module, name in scan.local_imports:
                if bound not in reexported[path] and any(
                    name in reexported.get(other, ()) for other in modules(module)
                ):
                    reexported[path].add(bound)
                    grown = True
    return reexported


def _star_exports(index: EvidenceIndex, scans: dict[str, _ModuleScan]) -> None:
    """A module that binds a framework constructor name rebinds it wherever it is star-imported."""

    exporters: dict[str, list[tuple[str, int, str]]] = {}
    star_imported: set[str] = set()
    for path, scan in scans.items():
        for name, line in scan.local_exports:
            exporters.setdefault(_module_tail(path), []).append((path, line, name))
        star_imported.update(scan.star_imports)
    for tail in sorted(star_imported & exporters.keys()):
        for path, line, name in exporters[tail]:
            index.items.append(
                Interference("framework_name", path, line, f"binds {name}, and is star-imported", _EXPORTS[name])
            )


class _Modules:
    """The repository files an import may name: by path suffix, which is generous, or exactly.

    A relative import names its file, spelled here by that file's path from
    the root (``/b/agent``; #1250 review); any other, by its dotted name.

    Built once per search and shared by every module's scan: a copy per module
    grows with the square of the repository (#1250 review).
    """

    def __init__(self, paths: list[str]) -> None:
        self.paths = frozenset(paths)
        self.by_suffix: dict[str, list[str]] = {}
        for path in paths:
            parts = path.split("/")
            for start in range(len(parts)):
                self.by_suffix.setdefault("/".join(parts[start:]), []).append(path)

    def __call__(self, module: str) -> list[str]:
        if module.startswith("/"):
            return [path for path in _files(module[1:]) if path in self.paths]
        return [path for file in _files(module.replace(".", "/")) for path in self.by_suffix.get(file, [])]

    def holds(self, module: str) -> bool:
        """Whether the repository holds ``module`` as a module or a package."""

        return bool(self(module))


def _files(stem: str) -> tuple[str, ...]:
    return (f"{stem}.py", f"{stem}/__init__.py") if stem else ("__init__.py",)


def _member_of(module: str, names: list[str]) -> str:
    """What ``names`` inside ``module`` is called, by path or by dotted name."""

    if module.startswith("/"):
        return "/" + "/".join(part for part in (module[1:], *names) if part)
    return ".".join(part for part in (module, *names) if part)


def _module_tail(path: str) -> str:
    pure = PurePosixPath(path)
    return pure.parent.name if pure.name == "__init__.py" else pure.stem


def _note_module_name(index: EvidenceIndex, path: str) -> None:
    parts = PurePosixPath(path).parts
    # A name an import can bind to repository code: a module's own name, or a
    # regular package (a directory holding ``__init__.py``). A directory
    # without one (``docs/vendor_registry/``) is not taken for repository
    # code, so a vendor package of that name stays code the repository does
    # not hold (#1147 review). A namespace package is therefore not
    # repository code either: its stops stay as read.
    if parts and parts[-1].endswith(".py"):
        index.local_roots.add(PurePosixPath(parts[-1]).stem)
        if parts[-1] == "__init__.py" and len(parts) >= 2:
            index.local_roots.add(parts[-2])
    # A regular module or package the framework's import resolves to before
    # the installed one when its directory is searched first. A directory
    # without ``__init__.py`` is a namespace portion, which an installed
    # regular package outranks, so it is not one.
    name, family, depth = parts[-1], None, 0
    if name in {"agents.py", "openai_agents.py"}:
        family, depth = SDK, 1
    elif name == "__init__.py" and len(parts) >= 2 and parts[-2] in {"agents", "openai_agents"}:
        family, depth = SDK, 2
    elif (name == "__init__.py" and len(parts) >= 2 and parts[-2] == "google") or (
        name == "adk.py" and len(parts) >= 2 and parts[-2] == "google"
    ):
        family, depth = ADK, 2
    elif name == "__init__.py" and len(parts) >= 3 and parts[-3:-1] == ("google", "adk"):
        family, depth = ADK, 3
    if family is not None:
        container = "/".join(parts[:-depth])
        known = index.framework_modules.setdefault(family, [])
        if (container, path) not in known:
            known.append((container, path))


def _root_name(node: ast.AST) -> str | None:
    while isinstance(node, ast.Attribute | ast.Subscript | ast.Call):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else None


def _attribute_chain(value: ast.expr) -> tuple[str | None, list[str]]:
    """``("a", ["b", "c"])`` for ``a.b.c``; the name is None when the chain starts at anything else."""

    chain: list[str] = []
    while isinstance(value, ast.Attribute):
        chain.append(value.attr)
        value = value.value
    return (value.id if isinstance(value, ast.Name) else None), chain[::-1]


def constructs_agent(tree: ast.Module, path: str = "") -> Callable[[ast.expr], bool]:
    """Whether a callee is the framework's agent constructor (by what its import names: ``Agent``,
    ``LlmAgent as Llm``, ``ga.Agent``), or a class this module defines that derives from one through
    its own classes. A class only named like one (``FakeAgent``) is neither (#1250 review)."""

    scan = _ModuleScan(path, tree, set())
    scan._bind_imports()

    def framework_class(func: ast.expr) -> bool:
        root, chain = _attribute_chain(func)
        if root is None or root not in scan.framework:
            return False
        return ".".join([scan.framework[root][1], *chain]).rsplit(".", 1)[-1].endswith("Agent")

    bases = {node.name: node.bases for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}
    derived: set[str] = set()
    grown = True
    while grown:  # Ends: each round that continues adds one of the module's classes.
        grown = False
        for name, listed in bases.items():
            if name not in derived and any(
                framework_class(base.value if isinstance(base, ast.Subscript) else base)
                or isinstance(base, ast.Name) and base.id in derived
                for base in listed
            ):
                derived.add(name)
                grown = True

    def constructs(func: ast.expr) -> bool:
        func = func.value if isinstance(func, ast.Subscript) else func
        return framework_class(func) or isinstance(func, ast.Name) and func.id in derived and func.id not in scan.imported

    return constructs


def _last_name(node: ast.expr) -> str:
    """``C`` of ``a.b.C``; empty for an expression that ends in no name."""

    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _short(node: ast.AST) -> str:
    try:
        text = ast.unparse(node)
    except RecursionError:
        return "an expression nested too deeply to print"
    return text if len(text) <= 80 else text[:77] + "..."


class _ModuleScan:
    """One module's evidence; names resolve through this module's own imports only."""

    def __init__(
        self, path: str, tree: ast.Module, local_roots: set[str], modules: _Modules | None = None
    ) -> None:
        self.path = path
        self.tree = tree
        self.local_roots = local_roots
        #: The repository's modules, to tell ``from pkg import mod`` (a module)
        #: from ``from pkg import value``; shared by every scan of a search.
        self.modules = _Modules([]) if modules is None else modules
        #: Names this module binds to a module, by the dotted module they name
        #: (``import a.b`` binds ``a``; ``from pkg import mod`` binds ``pkg.mod``).
        self.module_names: dict[str, str] = {}
        self.items: list[Interference] = []
        self.path_writes: list[tuple[str, int]] = []
        self.local_exports: list[tuple[str, int]] = []
        self.star_imports: set[str] = set()
        #: name -> (family, imported dotted path) for names bound to a framework.
        self.framework: dict[str, tuple[str, str]] = {}
        #: name -> (module, original name) for names imported from elsewhere.
        self.imported: dict[str, tuple[str, str, bool]] = {}
        self._parents: dict[int, ast.AST] | None = None
        self.sys_names: set[str] = set()
        self.sys_attrs: dict[str, str] = {}
        self.builtins_names: set[str] = set()
        #: Where a module may be loaded or looked up by a name built at run time, for the uses
        #: search: ``(line, how, the module's name if literal, the literal start of it if not)``.
        self.loader_sites: list[tuple[int, str, str | None, str | None]] = []
        #: Writes into ``builtins`` or into a module the repository does not hold: ``(line, that module)``.
        self.foreign_writes: list[tuple[int, str]] = []
        #: Names assigned from a framework agent construction in this module.
        self.agents: set[str] = set()
        #: Classes this module defines, and those that derive from no agent class.
        self.classes: set[str] = set()
        self.plain_classes: set[str] = set()
        #: Those whose call may give back another object, or whose instance
        #: may answer with one's attributes (``stands_in``), and every class's
        #: bases by their last name.
        self.stand_ins: set[str] = set()
        self.class_bases: dict[str, list[str]] = {}
        #: Names every assignment of which, in this module, builds a value of
        #: a class that is no agent class (``payload = Request(...)``).
        self.plain_values: set[str] = set()
        #: Writes to an attribute of a name imported from repository code:
        #: ``(module, name, line, text)``, evidence when that module re-exports
        #: a framework name under ``name``.
        self.reexport_writes: list[tuple[str, str, int, str]] = []
        #: ``(bound, module, name)`` of every name imported from repository code.
        self.local_imports: list[tuple[str, str, str]] = []
        #: Every dotted module an import statement here may load (``import a.b``:
        #: ``a.b``; ``from a import b``: ``a`` and ``a.b``).
        self.import_names: list[str] = []
        self._binding_sites: dict[str, list[ast.AST]] | None = None
        #: Writes into a module's namespace from here: ``(dotted module or
        #: None if it cannot be named, name or None for any)``.
        self.module_writes: list[tuple[str | None, str | None]] = []
        #: For each name an import binds, the module of every such import, None
        #: for one that binds no repository-style module.
        self.import_targets: dict[str, set[str | None]] = {}
        #: The one module a name is surely bound to, or None (``_module_bound``),
        #: and whether a name is surely bound to none (``_not_a_module``).
        self._module_of_name: dict[str, str | None] = {}
        self._no_module_names: dict[str, bool] = {}

    # -- bindings -------------------------------------------------------
    def _bind_imports(self) -> None:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                self._bind_import(node)
            elif isinstance(node, ast.ImportFrom):
                self._bind_import_from(node)

    def _bind_import(self, node: ast.Import) -> None:
        self.import_names.extend(alias.name for alias in node.names)
        for alias in node.names:
            top = alias.name.split(".", 1)[0]
            bound = alias.asname or top
            named = None
            if top in _FRAMEWORK_ROOTS:
                self.framework[bound] = (_FRAMEWORK_ROOTS[top], alias.name if alias.asname else top)
            elif alias.name.startswith("google.adk") or (top == "google" and not alias.asname):
                self.framework[bound] = (ADK, alias.name if alias.asname else top)
            elif alias.name == "sys":
                self.sys_names.add(bound)
            elif alias.name == "builtins":
                self.builtins_names.add(bound)
            else:
                self.imported[bound] = (alias.name, "", top in self.local_roots)
                self.module_names[bound] = named = alias.name if alias.asname else top
            self.import_targets.setdefault(bound, set()).add(named)

    def _bind_import_from(self, node: ast.ImportFrom) -> None:
        module = self._relative(node) if node.level else node.module or ""
        top = module.split(".", 1)[0]
        self.import_names.append(module)
        self.import_names.extend(_member_of(module, [alias.name]) for alias in node.names)
        local = bool(node.level) or top in self.local_roots
        for alias in node.names:
            if alias.name == "*":
                self.star_imports.add(re.split(r"[./]", module)[-1])
                continue
            bound = alias.asname or alias.name
            named = None
            if not node.level and top in _FRAMEWORK_ROOTS:
                self.framework[bound] = (_FRAMEWORK_ROOTS[top], f"{module}.{alias.name}")
            elif not node.level and module.startswith("google.adk"):
                self.framework[bound] = (ADK, f"{module}.{alias.name}")
            elif not node.level and module == "sys":
                self.sys_attrs[bound] = alias.name
            else:
                self.imported[bound] = (module, alias.name, local)
                self.local_imports.append((bound, module, alias.name))
                member = _member_of(module, [alias.name])
                if self.modules.holds(member):
                    self.module_names[bound] = named = member
            self.import_targets.setdefault(bound, set()).add(named)

    def _relative(self, node: ast.ImportFrom) -> str:
        """The file a relative import names, by its path from the root: ``/b/agent``."""

        base = PurePosixPath(self.path).parent
        for _ in range(node.level - 1):
            base = base.parent
        return _member_of("/" if base.as_posix() == "." else f"/{base.as_posix()}", (node.module or "").split("."))

    def _family_of(self, name: str | None) -> frozenset[str] | None:
        if name in self.framework:
            return frozenset({self.framework[name][0]})
        return None

    def _is_constructor(self, func: ast.expr) -> bool:
        func = func.value if isinstance(func, ast.Subscript) else func
        return _root_name(func) in self.framework and _last_name(func).endswith("Agent")

    def _bind_values(self) -> None:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ClassDef):
                self.classes.add(node.name)
                if stands_in(node):
                    self.stand_ins.add(node.name)
                self.class_bases.setdefault(node.name, []).extend(
                    _last_name(base.value if isinstance(base, ast.Subscript) else base) for base in node.bases
                )
                if not any(_root_name(base) in self.framework or _last_name(base).endswith("Agent") for base in node.bases):
                    self.plain_classes.add(node.name)
        plain: dict[str, bool] = {}
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.Assign | ast.AnnAssign) or node.value is None:
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [t.id for t in targets if isinstance(t, ast.Name)]
            value = node.value
            if isinstance(value, ast.Call) and self._is_constructor(value.func):
                self.agents.update(names)
            for name in names:
                plain[name] = plain.get(name, True) and self._builds_plain_value(value)
        self.plain_values = {
            name
            for name, only in plain.items()
            if only and all(isinstance(site, ast.Assign | ast.AnnAssign) for site in self._bindings(name))
        }

    def _builds_plain_value(self, value: ast.expr) -> bool:
        """A literal, or a call of a class that is no agent class (``Request(...)``)."""

        if isinstance(value, ast.Dict | ast.List | ast.Tuple | ast.Set | ast.Constant | ast.JoinedStr):
            return True
        if not isinstance(value, ast.Call):
            return False
        func = value.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        if _root_name(func) in self.framework or name.endswith("Agent") or not name[:1].isupper():
            return False  # A framework call, an agent class, or a function that may return an agent.
        if name == "ModuleType":
            return False  # ``types.ModuleType(…)`` builds a module (#1250 review).
        # A class this module defines is plain only if no base is an agent
        # class; one imported is taken by its name.
        return name in self.plain_classes or name not in self.classes

    # -- the scan ---------------------------------------------------------
    def run(self) -> None:
        self._bind_imports()
        self._bind_values()
        if any(self._reaches_exec(node) for node in ast.walk(self.tree)):
            # Code run from a string may bind any name in any module
            # (``exec("other.x = app.support_agent")``; #1250 review).
            self.module_writes.append((None, None))
        self._local_exports()
        classes = self._enclosing_classes()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign | ast.Delete):
                if isinstance(node, ast.AnnAssign) and node.value is None:
                    continue
                targets = node.targets if isinstance(node, ast.Assign | ast.Delete) else [node.target]
                for target in targets:
                    for item in target.elts if isinstance(target, ast.Tuple | ast.List) else [target]:
                        self._target(node, item, classes)
            elif isinstance(node, ast.Call):
                self._call(node, classes)
            if isinstance(node, ast.Subscript | ast.Call) and self._dynamic_module(node):
                # ``sys.modules["app"]`` reaches ``app`` as an import does (#1250 review).
                looked_up = self._looked_up(node)
                if looked_up is not None:
                    self.import_names.append(looked_up)
            self._loader_site(node)

    def forget_tree(self) -> None:
        """Drop the syntax tree once scanned: linking the modules reads only what the scan recorded.

        One tree is most of a module's memory, and a search holds every scan.
        """

        self.tree = ast.Module(body=[], type_ignores=[])
        self._binding_sites = None
        self._parents = None

    def _local_exports(self) -> None:
        for node in self.tree.body:
            names: list[str] = []
            if isinstance(node, ast.Assign):
                names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
                names = [node.target.id]
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                names = [node.name]
            elif isinstance(node, ast.Import | ast.ImportFrom):
                names = [
                    alias.asname or alias.name.split(".", 1)[0]
                    for alias in node.names
                    if alias.name != "*" and (alias.asname or alias.name.split(".", 1)[0]) not in self.framework
                ]
            self.local_exports.extend((name, node.lineno) for name in names if name in _EXPORTS)

    def _enclosing_classes(self) -> dict[int, str]:
        """``id(node) -> class name`` for every node inside a method of a class."""

        found: dict[int, str] = {}
        for cls in ast.walk(self.tree):
            if isinstance(cls, ast.ClassDef):
                for method in cls.body:
                    if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef):
                        for inner in ast.walk(method):
                            found[id(inner)] = cls.name
        return found

    def _reexported_write(self, node: ast.AST, receiver: ast.expr, attr: str | None, text: str) -> None:
        """Record a write into ``receiver`` that is evidence if it names a re-exported framework name.

        ``Carrier.x = …`` after ``from bridge import Carrier``; ``bridge.Carrier.x
        = …`` or ``bridge.Carrier = …`` after ``import bridge``.
        """

        root = _root_name(receiver)
        if root not in self.imported:
            return  # Not imported: no module can re-export into it.
        # Followed for every import: only a repository module resolves, so a
        # write through a namespace package is found too (#1250 review).
        module, name, _ = self.imported[root]
        if not name:
            _, chain = _attribute_chain(receiver)
            member = chain[0] if chain else attr
            if member is None or "." in module:
                return
            name = member
        self.reexport_writes.append((module, name, getattr(node, "lineno", 1), text))

    def _may_be_framework(self, receiver: ast.expr, enclosing: str | None) -> bool:
        """Whether a construction-dunder write's receiver can be a framework class or an agent.

        Fail-closed: only a plain dotted name is resolved, through this
        module's own bindings. It is no framework class and no agent when it
        is ``self``/``cls`` in a class that derives from no agent class, or a
        name every binding of which in this module is such a class or a value
        built by the standard library from literals (``Actor =
        namedtuple("Actor", "…")`` before ``Actor.__new__.__defaults__ = …``).
        A framework name, an agent, any import, a parameter, a computed
        receiver (``getattr(mod, name).__init__``) or anything else may be.
        """

        node = receiver
        while isinstance(node, ast.Attribute):
            node = node.value
        if not isinstance(node, ast.Name):
            return True  # A call, subscript or other computed receiver.
        name = node.id
        if name in self.framework or name in self.agents or name in self.imported:
            return True
        if name in {"self", "cls"}:
            if node is not receiver:
                return True  # ``self.kind`` may hold a framework class or an agent.
            return enclosing is None or enclosing not in self.plain_classes
        sites = self._bindings(name)
        return not sites or not all(self._plain_binding(site) for site in sites)

    def _bindings(self, name: str) -> list[ast.AST]:
        """Every statement or node in this module that binds ``name``."""

        if self._binding_sites is None:
            self._binding_sites = _binding_sites(self.tree)
        return self._binding_sites.get(name, [])

    def _plain_binding(self, site: ast.AST) -> bool:
        """A class deriving from no agent class, or a standard-library value built from literals."""

        if isinstance(site, ast.ClassDef):
            return site.name in self.plain_classes
        if not isinstance(site, ast.Assign | ast.AnnAssign) or site.value is None:
            return False
        value = site.value
        if isinstance(value, ast.Constant | ast.JoinedStr):
            return True
        if not isinstance(value, ast.Call):
            return False
        callee = _root_name(value.func)
        if callee not in self.imported:
            return False
        module = self.imported[callee][0]
        if module.split(".", 1)[0] not in sys.stdlib_module_names:
            return False
        # Arguments that are literals only: a framework class handed in could come back.
        return all(
            isinstance(part, ast.Constant | ast.JoinedStr | ast.FormattedValue | ast.List | ast.Tuple | ast.keyword | ast.Load)
            for argument in [*value.args, *value.keywords]
            for part in ast.walk(argument)
        )

    def _is_sys(self, node: ast.AST, attr: str) -> bool:
        if isinstance(node, ast.Attribute) and node.attr == attr:
            return isinstance(node.value, ast.Name) and node.value.id in self.sys_names
        return isinstance(node, ast.Name) and self.sys_attrs.get(node.id) == attr

    def _add(self, kind: str, node: ast.AST, text: str, families: frozenset[str] = BOTH, **extra: object) -> None:
        self.items.append(Interference(kind, self.path, getattr(node, "lineno", 1), text, families, **extra))  # type: ignore[arg-type]

    def _target(self, statement: ast.stmt, target: ast.expr, classes: dict[int, str]) -> None:
        verb = "deletes" if isinstance(statement, ast.Delete) else "assigns"
        if isinstance(target, ast.Attribute):
            self._attribute_target(statement, target, classes, verb)
        elif isinstance(target, ast.Subscript):
            self._subscript_target(statement, target, classes, verb)

    def _attribute_target(self, statement: ast.stmt, target: ast.Attribute, classes: dict[int, str], verb: str) -> None:
        self._module_write(target.value, target.attr)
        root = _root_name(target.value)
        if root in self.framework:
            # Any attribute of a framework name: ``agents.Agent = …``,
            # ``Agent.__pydantic_validator__ = …``.
            self._add("framework_name", statement, f"{verb} {_short(target)}", self._family_of(root) or BOTH)
        elif target.attr in _EXPORTS:
            # ``builders.Agent = Fake``: whatever the receiver, a module
            # that imported the constructor now names something else.
            self._add("framework_name", statement, f"{verb} {_short(target)}", _EXPORTS[target.attr])
        elif target.attr in _CONSTRUCTION_DUNDERS:
            # ``B.__init__ = …`` through an alias, ``value.__class__.__init__
            # = …`` through an instance: evidence unless the receiver is
            # proven to be neither a framework class nor an agent.
            if self._may_be_framework(target.value, classes.get(id(statement))):
                self._add("framework_name", statement, f"{verb} {_short(target)}")
        elif root is not None:
            # ``Carrier.x = …`` where ``Carrier`` may be another module's
            # re-export of a framework name: resolved once every module
            # is read.
            self._reexported_write(statement, target.value, target.attr, f"{verb} {_short(target)}")
        if target.attr == "__import__" and isinstance(target.value, ast.Name) and target.value.id in self.builtins_names:
            self._add("import_table", statement, f"{verb} {_short(target)}")
        if any(self._is_sys(target, attr) for attr in ("modules", "meta_path", "path_hooks")):
            self._add("import_table", statement, f"{verb} {_short(target)}")
        if self._is_sys(target, "path"):
            self.path_writes.append((self.path, statement.lineno))

    def _subscript_target(self, statement: ast.stmt, target: ast.Subscript, classes: dict[int, str], verb: str) -> None:
        holder = target.value
        if self._is_sys(holder, "modules"):
            self._replaced_module(target.slice)
            if not _own_or_foreign_key(target.slice):
                self._add("import_table", statement, f"{verb} {_short(target)}")
        elif self._is_sys(holder, "path"):
            self.path_writes.append((self.path, statement.lineno))
        elif _is_namespace(holder):
            owner = holder.value if isinstance(holder, ast.Attribute) else (holder.args[0] if isinstance(holder, ast.Call) and holder.args else None)
            key = target.slice.value if isinstance(target.slice, ast.Constant) else None
            self._module_write(owner, key if isinstance(key, str) else None)
            if (owner is not None and _root_name(owner) in self.framework) or key in _EXPORTS:
                families = _EXPORTS.get(key) if isinstance(key, str) else None
                self._add("framework_name", statement, f"{verb} {_short(target)}", families or BOTH)
        elif isinstance(target.slice, ast.Constant) and target.slice.value in _EXPORTS:
            # ``carrier["Agent"] = …`` into whatever mapping: a namespace
            # the search did not recognise is still named by its key.
            self._add("framework_name", statement, f"{verb} {_short(target)}", _EXPORTS[target.slice.value])

    def _call(self, node: ast.Call, classes: dict[int, str]) -> None:
        func = node.func
        loaded = _literal_import(node)
        if loaded is not None:
            # ``importlib.import_module("main")`` imports ``main`` as an
            # import statement does (#1147 review).
            self.import_names.append(loaded)
        if isinstance(func, ast.Name) and func.id in {"setattr", "delattr"} and node.args:
            self._setattr_call(node, classes)
            return
        if isinstance(func, ast.Attribute):
            self._method_call(node, func, classes)
        if _is_replace(func) and node.args and any(keyword.arg in _CAPABILITIES for keyword in node.keywords):
            self._copy(node, node.args[0], classes)

    def _setattr_call(self, node: ast.Call, classes: dict[int, str]) -> None:
        owner = node.args[0]
        key = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else None
        self._module_write(owner, key if isinstance(key, str) else None)
        if _root_name(owner) in self.framework:
            self._add("framework_name", node, f"calls {_short(node)}", self._family_of(_root_name(owner)) or BOTH)
        elif isinstance(key, str) and key in _EXPORTS:
            self._add("framework_name", node, f"calls {_short(node)}", _EXPORTS[key])
        elif isinstance(key, str) and key in _CONSTRUCTION_DUNDERS:
            if self._may_be_framework(owner, classes.get(id(node))):
                self._add("framework_name", node, f"calls {_short(node)}")
        elif key == "__import__" and _root_name(owner) in self.builtins_names:
            self._add("import_table", node, f"calls {_short(node)}")
        elif isinstance(owner, ast.Name | ast.Attribute):
            self._reexported_write(node, owner, key if isinstance(key, str) else None, f"calls {_short(node)}")

    def _method_call(self, node: ast.Call, func: ast.Attribute, classes: dict[int, str]) -> None:
        holder = func.value
        if _is_namespace(holder) and func.attr in {"update", "setdefault", "__setitem__"}:
            owner = holder.value if isinstance(holder, ast.Attribute) else (holder.args[0] if isinstance(holder, ast.Call) and holder.args else None)
            # ``vars(app).update(support_agent=…)`` gives that name another value (#1250 review).
            spelled = _namespace_keys(node)
            for key in spelled if spelled is not None else [None]:
                self._module_write(owner, key)
            keys = {keyword.arg for keyword in node.keywords} | {
                key.value
                for argument in node.args
                if isinstance(argument, ast.Dict)
                for key in argument.keys
                if isinstance(key, ast.Constant)
            } | {argument.value for argument in node.args[:1] if isinstance(argument, ast.Constant)}
            if (owner is not None and _root_name(owner) in self.framework) or keys & _EXPORTS.keys():
                self._add("framework_name", node, f"calls {_short(node)}")
        if any(self._is_sys(holder, attr) for attr in ("modules", "meta_path", "path_hooks")) and func.attr in _TABLE_MUTATORS:
            key = node.args[0] if node.args else None
            self._replaced_modules(holder, node)
            if not (self._is_sys(holder, "modules") and key is not None and _own_or_foreign_key(key)):
                self._add("import_table", node, f"calls {_short(node)}")
        elif self._is_sys(holder, "path") and func.attr in _MUTATORS:
            self.path_writes.append((self.path, node.lineno))
        elif isinstance(holder, ast.Name) and holder.id == "site" and func.attr == "addsitedir":
            self.path_writes.append((self.path, node.lineno))
        elif func.attr in {"clone", "model_copy"} and _copies_capabilities(node):
            self._copy(node, holder, classes)

    def _copy(self, node: ast.Call, receiver: ast.expr, classes: dict[int, str]) -> None:
        """A copy with other capabilities, unless what it copies is proven no agent."""

        if not self._no_agent(node, receiver, classes):
            text = f"copies with new capabilities: {_short(node)}"
            self._add("capability", node, text, copy=True, **self._tie(receiver))

    def list_changes(self, text: str) -> None:
        """Each place this module may change an object's capability lists, tied to the object as far as it can be.

        Which objects are certainly no agent is that reader's to say. A name
        given another object (``REPLACED``) changes no list of the one it
        named. A copy is recorded as a copy, once: ``COPIED`` where ``_copy``
        has not already named that line.
        """

        copied = {item.line for item in self.items if item.copy}
        found: dict[Interference, None] = {}
        # A class of this module from a base defined elsewhere is decided once
        # every module is read (``_plain_class``): its base may stand in for
        # another object (#1250 review).
        for change in list_changes(self.tree, text, defer_bases=True):
            if change.kind == REPLACED or (change.kind == COPIED and change.line in copied):
                continue
            tie = {} if change.receiver is None else self._tie(change.receiver)
            built_from = change.built_from
            if built_from is not None and not built_from[0]:
                built_from = (f"/{self.path}", built_from[1])  # This very module.
            item = Interference(
                "capability", self.path, change.line, _said(change), copy=change.kind == COPIED,
                capabilities=change.capabilities, built_from=built_from, **tie,  # type: ignore[arg-type]
            )
            found[item] = None
        self.items.extend(found)

    def _no_agent(self, node: ast.AST, receiver: ast.expr, classes: dict[int, str]) -> bool:
        """Whether what is copied is proven no agent."""

        if not isinstance(receiver, ast.Name):
            return False
        if receiver.id in {"self", "cls"} and classes.get(id(node)) in self.plain_classes:
            # The instance itself, of a class this module defines that derives
            # from no agent class; ``self.agent`` may be an agent.
            return True
        # Every value this name is given is a literal or a plain class's instance.
        return receiver.id in self.plain_values and receiver.id not in self.agents

    def _tie(self, receiver: ast.expr) -> dict[str, object]:
        """The name and module of the object a list is changed of, as far as the search can tell."""

        root = _root_name(receiver)
        if isinstance(receiver, ast.Name) and root is not None:
            if root in self.imported:
                module, name, _local = self.imported[root]
                return {"target": name or root, "module": module, "sole_import": self._only_imported(root)}
            if root in self.agents:
                return {"target": root}
        held = self._module_attribute(receiver)
        if held is not None:
            # ``app.support_agent.tools = …`` after ``import app``: the agent the
            # imported module holds under that name.
            return {"target": held[1], "module": held[0], "sole_import": self._only_imported(_root_name(receiver))}
        return {}

    def _only_imported(self, name: str | None) -> bool:
        """Whether ``name``'s one binding in this module is an import."""

        sites = self._bindings(name or "")
        return len(sites) == 1 and isinstance(sites[0], ast.alias)

    def _module_write(self, receiver: ast.expr | None, name: str | None) -> None:
        """Record a write into a module's namespace from here (#1250 review).

        ``other.x = …``, ``del other.x``, ``setattr(other, "x", …)`` bind ``x``
        in ``other``, also through ``m = other``; a computed ``setattr`` or a
        namespace write (``vars(other)[k] = …``) may bind any name (``name`` is
        None). A module looked up at run time binds in the module the lookup
        names, or else in any module. A receiver the search does not tie to one
        module (``_module_named``), and does not prove to be no module
        (``self``, ``cls``, a plain value, an agent, a ``def`` or a ``class``),
        may be any module: ``m = [other][0]``, ``getattr(svc, "other")``, a
        parameter; its name (any name, if computed) is taken as bound in every
        module: fail closed, whatever it costs.
        """

        if receiver is None:
            return
        root = _root_name(receiver)
        imported = self.imported.get(root or "")
        if root in self.builtins_names | {"__builtins__"} or (
            imported is not None and not imported[2] and not self.modules.holds(imported[0])
        ):
            # Into ``builtins`` or a module the repository does not hold (``json.dumps = …``): what a
            # built-in or a standard-library reader does is then not known (#1250 review).
            self.foreign_writes.append((getattr(receiver, "lineno", 1), "builtins" if imported is None else imported[0]))
        dynamic = self._dynamic_module(receiver)
        dotted = self._looked_up(receiver) if dynamic else self._module_named(receiver)
        if dynamic or dotted is not None or not self._not_a_module(receiver):
            self.module_writes.append((dotted, name))
        if dotted is not None and name is not None:
            # The agent it names is that module's no more (``app.agent = harden(app.agent)``).
            self._add("binding", receiver, f"gives {_short(receiver)}.{name} another value", target=name, module=dotted)

    def _loader_site(self, node: ast.AST) -> None:
        """Record where a module may be loaded or looked up by a name the search does not read
        (#1250 review): a loader's call (``__import__``, ``importlib.import_module``, ``runpy``, …),
        ``sys.modules`` read other than by one literal key, ``getattr`` of a machinery module, and
        ``__import__`` or ``__builtins__`` as a value. ``importlib.import_module`` and
        ``sys.modules`` by a whole literal name are imports the scan records already.
        """

        if isinstance(node, ast.Call):
            func = node.func
            spelled = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
            if spelled in LOADERS:
                literal, start = self._loaded_name(node)
                if not (spelled == "import_module" and literal is not None):
                    self.loader_sites.append((node.lineno, spelled, literal, start))
            elif spelled == "getattr" and node.args and self._machinery(node.args[0]):
                attribute = node.args[1] if len(node.args) > 1 else None
                literal = attribute.value if isinstance(attribute, ast.Constant) and isinstance(attribute.value, str) else None
                if literal is None or literal in LOADERS | {"modules", "__import__", "__dict__"}:
                    self.loader_sites.append((node.lineno, "getattr", None, None))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in {"__import__", "__builtins__"}:
            parent = self._parent_of(node)
            if not (isinstance(parent, ast.Call) and parent.func is node):
                self.loader_sites.append((node.lineno, node.id, None, None))
        elif isinstance(node, ast.Attribute) and self._is_sys(node, "modules") or (
            isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and self.sys_attrs.get(node.id) == "modules"
        ):
            parent = self._parent_of(node)
            by_key = isinstance(parent, ast.Subscript) and parent.value is node and self._looked_up(parent) is not None
            grand = self._parent_of(parent) if isinstance(parent, ast.Attribute) else None
            by_get = (
                isinstance(parent, ast.Attribute) and parent.attr == "get"
                and isinstance(grand, ast.Call) and self._looked_up(grand) is not None
            )
            if not (by_key or by_get):
                self.loader_sites.append((node.lineno, "sys.modules", None, None))

    def _loaded_name(self, call: ast.Call) -> tuple[str | None, str | None]:
        """The module a loader's call names, if its first argument is a literal; else the literal start of it."""

        if not call.args:
            return None, None
        first = call.args[0]
        package = call.args[1] if len(call.args) > 1 else next((kw.value for kw in call.keywords if kw.arg == "package"), None)
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            return self._relative_name(first.value, package), None
        start = literal_start(first)
        return None, None if start is None else self._relative_name(start, package)

    def _relative_name(self, name: str, package: ast.expr | None) -> str | None:
        """A name a loader resolves against ``package``: only this module's own (``__name__``,
        ``__package__``) is read; a relative one against anything else is not known."""

        if not name.startswith("."):
            return name
        if not (isinstance(package, ast.Name) and package.id in {"__name__", "__package__"}):
            return None
        own = PurePosixPath(self.path)
        parts = list(own.parent.parts) if own.name == "__init__.py" or package.id == "__package__" else [*own.parent.parts, own.stem]
        dots = len(name) - len(name.lstrip("."))
        parts = parts[: len(parts) - (dots - 1)] if dots > 1 else parts
        rest = name[dots:]
        return ".".join([*parts, rest]) if rest else ".".join(parts) + "."

    def _machinery(self, node: ast.expr) -> bool:
        """A name bound to a module that loads modules or reaches every module: ``importlib``, ``builtins``, …"""

        if not isinstance(node, ast.Name):
            return False
        if node.id in self.sys_names | self.builtins_names | {"__builtins__"}:
            return True
        module = self.imported.get(node.id)
        return module is not None and not module[1] and module[0].split(".", 1)[0] in _MACHINERY

    def _parent_of(self, node: ast.AST | None) -> ast.AST | None:
        if self._parents is None:
            self._parents = {id(child): parent for parent in ast.walk(self.tree) for child in ast.iter_child_nodes(parent)}
        return None if node is None else self._parents.get(id(node))

    def _reaches_exec(self, node: ast.AST) -> bool:
        """Whether ``node`` may reach ``exec`` or ``eval``: any load of either name (``e = exec``
        too), an import of them from ``builtins``, ``builtins.exec``, or ``getattr`` or a
        subscript on ``builtins`` or ``__builtins__`` (#1250 review)."""

        builtins = {*self.builtins_names, "__builtins__"}
        if isinstance(node, ast.Name):
            return node.id in {"exec", "eval"} and isinstance(node.ctx, ast.Load)
        if isinstance(node, ast.ImportFrom):
            return node.module == "builtins" and any(alias.name in {"exec", "eval", "*"} for alias in node.names)
        if isinstance(node, ast.Attribute):
            return node.attr in {"exec", "eval"} and isinstance(node.value, ast.Name) and node.value.id in builtins
        if isinstance(node, ast.Subscript):
            return isinstance(node.value, ast.Name) and node.value.id in builtins
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr" and node.args:
            return isinstance(node.args[0], ast.Name) and node.args[0].id in builtins
        return False

    def _replaced_module(self, key: ast.expr | None) -> None:
        """A ``sys.modules`` entry stored (``sys.modules["svc.other"] = proxy``): every name of
        that module may now be another's; a computed key may be any module (#1250 review)."""

        if isinstance(key, ast.Name) and key.id == "__name__":
            self.module_writes.append((self.path.removesuffix(".py").removesuffix("/__init__").replace("/", "."), None))
        elif isinstance(key, ast.Constant) and isinstance(key.value, str):
            self.module_writes.append((key.value, None))
        else:
            self.module_writes.append((None, None))

    def _replaced_modules(self, holder: ast.expr, node: ast.Call) -> None:
        """``sys.modules.update({…})``, ``.setdefault("a", …)``, ``.pop("a")``: each entry it may store."""

        if not self._is_sys(holder, "modules"):
            return
        key = node.args[0] if node.args else None
        stored = key.keys if isinstance(key, ast.Dict) else [key]
        for each in stored if not node.keywords else [None]:
            self._replaced_module(each)

    def _module_named(self, value: ast.expr) -> str | None:
        """The one module ``value`` surely names, or None: ``other``, ``m`` after ``m = other``, ``svc.other``."""

        root, chain = _attribute_chain(value)
        return None if root is None else self._member(self._module_bound(root), chain)

    def _member(self, dotted: str | None, chain: list[str]) -> str | None:
        """The module ``dotted.<chain>`` names, or None; an attribute counts only as a module the repository holds."""

        if dotted is None or not chain:
            return dotted
        member = _member_of(dotted, chain)
        return member if self.modules.holds(member) else None

    def _module_bound(self, name: str) -> str | None:
        """The one module every binding of ``name`` in this file agrees on, or None.

        Imports that all name one module, or one assignment: of a run-time
        lookup, or of another such name (``m = other``; #1217's module-alias
        form). So a name has at most one module, and what it may name cannot
        grow: one bound twice (``import tqdm`` then ``tqdm = tqdm.tqdm``) and
        one assigned from itself (``a = b.x`` then ``b = a``) have none, and a
        write through either may be to any module (#1250 review).
        """

        trail: list[tuple[str, list[str]]] = []
        current: str | None = name
        # Ends: each step enters a name this file binds that has no entry yet,
        # or finds one; a name met again is entered as None, so a cycle has none.
        while current is not None and current not in self._module_of_name:
            self._module_of_name[current] = None
            sites = self._bindings(current)
            value = sites[0].value if len(sites) == 1 and isinstance(sites[0], ast.Assign | ast.AnnAssign) else None
            if sites and all(isinstance(site, ast.alias) for site in sites):
                targets = self.import_targets.get(current, set())
                self._module_of_name[current] = next(iter(targets)) if len(targets) == 1 else None
            elif value is not None and self._dynamic_module(value):
                self._module_of_name[current] = self._looked_up(value)
            elif value is not None:
                root, chain = _attribute_chain(value)
                trail.append((current, chain))
                current = root
        dotted = None if current is None else self._module_of_name[current]
        for alias, chain in reversed(trail):
            dotted = self._module_of_name[alias] = self._member(dotted, chain)
        return dotted

    def _not_a_module(self, receiver: ast.expr) -> bool:
        """``self`` or ``cls``, or a name every binding of which here is a plain value, an agent, a ``def`` or a ``class``."""

        if not isinstance(receiver, ast.Name):
            return False
        name = receiver.id
        if name not in self._no_module_names:
            sites = self._bindings(name)
            if name in {"self", "cls"}:
                self._no_module_names[name] = not any(self._binds_module(site) for site in sites)
            else:
                self._no_module_names[name] = bool(sites) and all(self._binds_no_module(site) for site in sites)
        return self._no_module_names[name]

    def _binds_module(self, site: ast.AST) -> bool:
        """An assignment of a module or of a run-time lookup (``self = sys.modules[__name__]``)."""

        value = site.value if isinstance(site, ast.Assign | ast.AnnAssign) else None
        return value is not None and (self._dynamic_module(value) or self._module_named(value) is not None)

    def _binds_no_module(self, site: ast.AST) -> bool:
        """A ``def``, a ``class``, or an assignment of a plain value or an agent."""

        if isinstance(site, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            return True
        value = site.value if isinstance(site, ast.Assign | ast.AnnAssign) else None
        return value is not None and (
            self._builds_plain_value(value) or (isinstance(value, ast.Call) and self._is_constructor(value.func))
        )

    def _looked_up(self, node: ast.expr) -> str | None:
        """The dotted module a run-time lookup names, or None: ``sys.modules[__name__]`` is this
        module, and ``sys.modules["a.b"]``, ``sys.modules.get("a.b")`` or ``import_module("a.b")`` is ``a.b``."""

        key = node.slice if isinstance(node, ast.Subscript) else (node.args[0] if isinstance(node, ast.Call) and node.args else None)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name | ast.Attribute):
            spelled = node.func.id if isinstance(node.func, ast.Name) else node.func.attr
            if spelled not in {"import_module", "get", "reload"}:
                return None  # ``__import__("a.b")`` hands back ``a``.
        if isinstance(key, ast.Name) and key.id == "__name__":
            return self.path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")
        if isinstance(key, ast.Constant) and isinstance(key.value, str) and key.value and not key.value.startswith("."):
            return key.value
        return None

    def _dynamic_module(self, node: ast.expr) -> bool:
        """``sys.modules[…]``, ``sys.modules.get(…)``, or a call of ``import_module``, ``__import__`` or ``reload``."""

        if isinstance(node, ast.Subscript):
            return self._is_sys(node.value, "modules")
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        spelled = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
        if isinstance(func, ast.Attribute) and spelled == "get":
            return self._is_sys(func.value, "modules")
        return spelled in {"import_module", "__import__", "reload"}

    def _module_attribute(self, value: ast.expr) -> tuple[str, str] | None:
        """``(module, name)`` for ``<module>.<name>`` or ``<package>.<module>.<name>``; None otherwise.

        Only a name bound to a module counts (``import app``, ``import pkg.app``,
        ``from pkg import app`` where the repository holds ``pkg/app.py``):
        ``registry.agent`` after ``from app import registry`` is an attribute
        of a value, which the search does not follow (#1250 review).
        """

        root, chain = _attribute_chain(value)
        if not chain or root is None or root not in self.module_names:
            return None
        return _member_of(self.module_names[root], chain[:-1]), chain[-1]


def _said(change: ListChange) -> str:
    """What a change does, as the line that names it says it."""

    owner = "an object" if change.receiver is None else _short(change.receiver)
    if change.kind == COPIED:
        return f"copies {owner} with new capabilities"
    verb = "hands on" if change.kind == HANDED_ON else "changes"
    if len(change.capabilities) > 1:
        return f"may change any list of {owner}"
    return f"{verb} {owner}.{next(iter(change.capabilities))}"


def _literal_import(node: ast.Call) -> str | None:
    """The module a call of ``importlib.import_module``/``__import__`` names by a literal; else None."""

    func = node.func
    spelled = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
    if spelled not in {"import_module", "__import__"} or not node.args:
        return None
    name = node.args[0]
    if not (isinstance(name, ast.Constant) and isinstance(name.value, str)) or name.value.startswith("."):
        return None
    return name.value


def _binding_sites(tree: ast.Module) -> dict[str, list[ast.AST]]:
    """``name -> every statement or node in the module that binds it``."""

    sites: dict[str, list[ast.AST]] = {}
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    for node in ast.walk(tree):
        for name, site in _bindings_of(node, parents):
            sites.setdefault(name, []).append(site)
    return sites


def _bindings_of(node: ast.AST, parents: dict[int, ast.AST]) -> list[tuple[str, ast.AST]]:
    """The names one node binds, each with the statement or node that binds it."""

    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return [(node.name, node)]
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
        owner = parents.get(id(node))
        direct = isinstance(owner, ast.Assign | ast.AnnAssign) and node in (
            owner.targets if isinstance(owner, ast.Assign) else [owner.target]
        )
        return [(node.id, owner if direct else node)]  # type: ignore[list-item]
    if isinstance(node, ast.arg):
        return [(node.arg, node)]
    if isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar) and node.name:
        return [(node.name, node)]
    if isinstance(node, ast.Global | ast.Nonlocal):
        return [(bound, node) for bound in node.names]
    if isinstance(node, ast.alias) and node.name != "*":
        # An import binds its name too (``from app import support_agent as payload``).
        return [(node.asname or node.name.split(".", 1)[0], node)]
    return []


def _namespace_keys(node: ast.Call) -> list[str] | None:
    """The names ``ns.update(…)``, ``ns.setdefault(…)`` or ``ns.__setitem__(…)`` writes, when every one is spelled."""

    func = node.func
    assert isinstance(func, ast.Attribute)
    if func.attr != "update":
        first = node.args[0] if node.args else None
        return [first.value] if isinstance(first, ast.Constant) and isinstance(first.value, str) else None
    keys: list[str] = []
    for argument in node.args:
        if not isinstance(argument, ast.Dict):
            return None
        for key in argument.keys:
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                return None
            keys.append(key.value)
    for keyword in node.keywords:
        if keyword.arg is None:
            return None
        keys.append(keyword.arg)
    return keys


def _is_namespace(node: ast.expr) -> bool:
    """``x.__dict__``, ``vars(x)``, ``globals()``, ``f.__globals__`` or a frame's ``f_globals``."""

    if isinstance(node, ast.Attribute) and node.attr in {"__dict__", "__globals__", "f_globals", "f_locals", "f_builtins"}:
        return True
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"vars", "globals"}


def _own_or_foreign_key(key: ast.expr) -> bool:
    """A ``sys.modules`` key naming this module, or a literal outside the frameworks."""

    if isinstance(key, ast.Name) and key.id == "__name__":
        return True
    if isinstance(key, ast.Constant) and isinstance(key.value, str):
        top = key.value.split(".", 1)[0]
        return top not in _FRAMEWORK_ROOTS and not key.value.startswith("google")
    return False


def _copies_capabilities(node: ast.Call) -> bool:
    for keyword in node.keywords:
        if keyword.arg in _CAPABILITIES:
            return True
        if keyword.arg == "update":
            if not isinstance(keyword.value, ast.Dict):
                return True
            return any(
                key is None or not isinstance(key, ast.Constant) or key.value in _CAPABILITIES
                for key in keyword.value.keys
            )
        if keyword.arg is None:
            return True  # ``**changes``: not read.
    return False


def _is_replace(func: ast.expr) -> bool:
    return (isinstance(func, ast.Name) and func.id == "replace") or (
        isinstance(func, ast.Attribute) and func.attr == "replace" and _root_name(func) == "dataclasses"
    )
