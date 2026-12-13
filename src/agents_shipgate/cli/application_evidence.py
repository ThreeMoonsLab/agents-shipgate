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
import functools
import heapq
import json
import re
import sys
import unicodedata
from collections import deque
from collections.abc import Callable, Iterable, Iterator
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
from agents_shipgate.inputs.builder_calls import census_reads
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
    #: ``path -> text`` of every product file searched, for the questions
    #: asked of the whole repository later: who calls a builder (#1148).
    texts: dict[str, str] = field(default_factory=dict, repr=False)
    #: ``(path, object, size)`` of every config and notebook file
    #: (``TEXT_SUFFIXES``), test code aside, and how to read them: a call of a
    #: builder can be named there (an entry point, a notebook cell). Read only
    #: when a caller search runs (#1148).
    text_files: list[tuple[str, str, int]] = field(default_factory=list, repr=False)
    read_texts: Callable[[list[tuple[str, str, int]]], dict[str, str]] | None = field(default=None, repr=False)
    #: Directories holding ``pyvenv.cfg``, from the listing: the caller census
    #: skips each as a virtual environment, so the caller search reads it (#1148).
    virtualenvs: frozenset[str] = frozenset()
    _other_texts: _OtherTexts | None = field(default=None, repr=False)
    _callers: dict[tuple[tuple[tuple[str, str], ...], str], tuple[list[Interference], str | None]] = field(
        default_factory=dict, repr=False
    )
    #: The search for all the builders asked about together, by the same key.
    _together: dict[tuple[tuple[tuple[str, str], ...], str], _CallerSearch] = field(default_factory=dict, repr=False)

    def other_texts(self) -> _OtherTexts:
        """The config and notebook files read, and why the rest were not."""

        if self._other_texts is None:
            self._other_texts = _read_other_texts(self.text_files, self.read_texts)
        return self._other_texts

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

    def outside_callers(
        self, builders: list[tuple[str, str]], scope: str, *, among: Iterable[tuple[str, str]] = ()
    ) -> tuple[list[Interference], str | None]:
        """Every place outside what the comparison of ``scope`` reads that may call one of ``builders``,
        and why the search did not finish.

        ``builders`` are ``(repository-relative module path, function name)``;
        ``scope`` is the repository-relative directory the comparison read
        (``""`` or ``"."`` for the root). The comparison reads only the ``.py``
        files inside it that its caller census reads (:func:`read_by_comparison`),
        so every other product file is searched: a Python file outside it or
        under a directory the census skips, and, wherever it is, a script without
        an extension, a ``.pyw`` file, a notebook or a config file. A place is
        code that may reach one of the builder functions by any route the
        search cannot rule out (#1148): see :class:`_CallerSearch`. The second
        value is None when every such file was searched; otherwise the places
        found so far are no complete answer.

        ``among`` is every builder that will be asked about with this scope.
        They are searched for together first, so that the files are read once,
        and each alone only where that found a place. The answer is the same
        (:class:`_CallerSearch`): a search for more builders finds a place in
        every file one for fewer does. One that does not finish leaves each
        search to read every file, as it would alone. It is one search more,
        kept with the answers; each it narrows parses only the files it named
        and shares its parsed re-exports.
        """

        if self.incomplete is not None:
            return [], self.incomplete
        key = (tuple(sorted(set(builders))), scope)
        if key not in self._callers:
            together = (tuple(sorted({*builders, *among})), scope)
            if together != key and together not in self._together:
                self._together[together] = _CallerSearch(self, list(together[0]))
                self._together[together].outside(scope)
            self._callers[key] = _CallerSearch(self, builders, within=self._together.get(together)).outside(scope)
        return self._callers[key]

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
    """Search ``files`` once: ``(path, object, size)`` of every ``.py`` and ``.pyw`` blob, and of
    every file without an extension, which is searched when its first line runs Python.

    A Python script counts toward the bounds as a module does: one too large,
    or one that does not decode, leaves the search incomplete (#1250 review).
    A ``.pyw`` file is a script whatever its first line: Python run without a
    console (#1148).
    """

    index = EvidenceIndex()
    product = [item for item in files if not is_test(item[0])]
    modules = [item for item in product if item[0].endswith(".py")]
    windowed = [item for item in product if item[0].endswith(".pyw")]
    candidates = [item for item in product if not item[0].endswith((".py", ".pyw"))]
    if read_heads is None:
        read = read_blobs(candidates)
        heads = {path: text.encode("utf-8").split(b"\n", 1)[0] for path, text in read.items()}
    else:
        heads = read_heads(candidates) if candidates else {}
    unheaded = next((path for path, _, _ in candidates if path not in heads), None)
    scripts = windowed + [item for item in candidates if _python_script(heads.get(item[0], b""))]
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
        index.texts = {path: texts[path] for path, _, _ in product}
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


#: ``uv run`` on the script itself (``--script``, or nothing but options), which
#: runs Python without naming it; not ``uv run bash``.
_UV_SCRIPT = re.compile(
    rb"(?:[/\s]|-S)uv\s(?:\S+\s+)*?run(?:\s(?:.*\s)?(?:--script|-s|--gui-script)(?:\s|$)|(?:\s+-\S+)*\s*$)"
)


def _python_script(head: bytes) -> bool:
    """Whether a file's first line is a shebang that runs Python: it names it, or PyPy, or is ``uv run --script``."""

    first = head.split(b"\n", 1)[0]
    if not first.startswith(b"#!"):
        return False
    return b"python" in first or b"pypy" in first or _UV_SCRIPT.search(first) is not None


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


def _imported_name(node: ast.AST, statement: ast.AST | None) -> str:
    """What an import's alias binds, dotted (``logging.getLogger``); ``""`` for a binding of another kind."""

    if not isinstance(node, ast.alias):
        return ""
    if isinstance(statement, ast.ImportFrom):
        return "" if statement.level else f"{statement.module}.{node.name}"
    return node.name if node.asname else node.name.split(".", 1)[0]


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


# -- Who else may call a builder (#1148) ----------------------------------

#: Calls that hand back a module chosen by their arguments: by a name, by a
#: file path, or by an object of it. (``reload`` hands back the module it is
#: given, which was reached another way the search reads.)
_MODULE_LOADERS = frozenset(
    {
        "import_module",
        "__import__",
        "load_module",
        "module_from_spec",
        "spec_from_file_location",
        "spec_from_loader",
        "load_source",
        "load_compiled",
        "load_package",
        "run_path",
        "run_module",
        "getmodule",
        "resolve_name",
        "SourceFileLoader",
        "SourcelessFileLoader",
        "zipimporter",
    }
)
#: What reads another frame's or function's globals, and what reaches every
#: live object: a builder is reached through them with no name spelled.
_INTROSPECTION_ATTRIBUTES = frozenset({"f_globals", "f_locals", "__globals__"})
_INTROSPECTION_CALLS = frozenset({"get_objects", "get_referrers", "get_referents"})
#: A module's attributes that reach every name it binds.
_NAMESPACE_DUNDERS = frozenset({"__dict__", "__getattr__", "__getattribute__", "__loader__", "__spec__"})
#: Modules whose attributes load modules, run code or reach every object: an
#: attribute of one looked up by a name the search cannot read may be any of
#: those (``getattr(importlib, name)``).
_CALLER_MACHINERY = frozenset({"importlib", "imp", "runpy", "pkgutil", "inspect", "zipimport", "sys", "builtins", "gc"})
#: Words a file must spell to reach a builder by run-time lookup, beside the
#: builder's names and its modules'.
_DYNAMIC_WORDS = _MODULE_LOADERS | _INTROSPECTION_ATTRIBUTES | _INTROSPECTION_CALLS | _CALLER_MACHINERY | {
    "modules",
    "exec",
    "eval",
    "__builtins__",
    "pydoc",
}
#: What a machinery module's attribute may be that reaches a builder.
_REACHING_ATTRIBUTES = _MODULE_LOADERS | _INTROSPECTION_CALLS | {"exec", "eval", "modules", "_getframe", "currentframe"}
_STAR_IMPORT = re.compile(r"(?<!\w)import\s+\*")
#: The most rounds of re-exports followed out of a builder's module.
MAX_CARRIER_ROUNDS = 16
#: Files other than Python that can name a builder for code to call: entry
#: points and other configuration (``records = "svc.builders:build"``), and
#: notebooks, whose code cells are read as Python.
TEXT_SUFFIXES = (".toml", ".cfg", ".ini", ".yaml", ".yml", ".ipynb")
MAX_TEXT_FILES = 20_000
MAX_TEXT_BYTES = 128 * 1024 * 1024
MAX_TEXT_FILE_BYTES = 16 * 1024 * 1024
#: A dotted, colon or path spelling in a string: ``svc.builders``,
#: ``svc.builders:build``, ``svc/builders.py``, a piece such as ``svc.builders.``
#: (its rest computed) or ``.build`` (appended to a module named elsewhere).
_SPELLING = re.compile(r"([./\\:]?)([A-Za-z_]\w*(?:[./\\:][A-Za-z_]\w*)*)([./\\:]?)")
#: A URL, to a quote, a comma or a bracket. Only of a whole scheme that names
#: another host: ``module://svc.builders``, ``file://svc/builders.py`` and
#: ``x+http://svc.builders`` may name code here. Spelled out, so that a long run
#: that is no URL (committed hex, a token) costs its length.
_URL = re.compile(r"(?<![\w+.\-])(?i:(?:git\+)?(?:https?|wss?|s?ftps?|ssh|git))://[^\s\"'`,<>()\[\]{}]*")
_WORD = re.compile(r"\w+")
#: A docker-compose file (``docker-compose.yml``, ``compose.yaml``, ``docker-compose.prod.yml``).
_COMPOSE_FILE = re.compile(r"(?i)(?:^|/)[^/]*compose[^/]*\.ya?ml$")
#: The value of docker-compose's ``build`` key that is a build context's path (``.``, ``./svc``, ``..``),
#: and a key of its block form.
_COMPOSE_CONTEXT = re.compile(r"""(["']?)(?:\.{1,2}|\.{1,2}/[^\s"'#]*|/[^\s"'#]*)\1""")
_COMPOSE_BLOCK_KEY = re.compile(r"[ \t]*(?:context|dockerfile)[ \t]*:")
#: A build context named as a bare relative directory (``backend``, ``services/api/``): docker-compose's
#: own only where a service under the top-level ``services:`` holds the key (#1148 review round 9).
_COMPOSE_DIRECTORY = re.compile(r"""(["']?)[\w.\-]+(?:/[\w.\-]+)*/?\1""")
#: A GitHub Actions workflow, whose keys right under the top-level ``jobs:`` are job ids, not names.
_WORKFLOW_FILE = re.compile(r"(?:^|/)\.github/workflows/[^/]+\.ya?ml$")
_TOP_KEY = re.compile(r"([\w.\-]+)[ \t]*:[ \t]*(?:#.*)?$")
#: The most lines of a ``build`` block read for its context.
_COMPOSE_BLOCK_LINES = 50
#: Lines of a notebook cell that IPython runs as a magic or a shell command.
_MAGIC = re.compile(r"^\s*[%!]")
#: Cell magics whose cell is still Python.
_PYTHON_CELL_MAGICS = frozenset({"%%time", "%%timeit", "%%capture", "%%prun"})


def read_by_comparison(path: str, scope: str, virtualenvs: frozenset[str] = frozenset()) -> bool:
    """Whether the comparison of ``scope`` reads ``path`` itself: a file inside it that the caller
    census reads (#1148).

    The census (``builder_calls.census_reads``) reads the ``.py`` files inside
    the scope (``test.py`` and ``tests.py`` included, which are test code to
    the caller search) but test code and those under a directory it skips: a hidden
    one (``.github/``), ``__pycache__``, ``node_modules``, ``site-packages``,
    a test directory (``test_data/``) or a virtual environment, a directory
    that ``virtualenvs`` (repository paths of directories holding
    ``pyvenv.cfg``) names. It reads no other kind of file: a script without an
    extension, a ``.pyw`` file, a notebook or a config file. All of those are
    the caller search's to read, wherever they are, the root included.
    """

    root = scope in {"", "."}
    if not (root or path.startswith(scope + "/")):
        return False
    relative = path if root else path[len(scope) + 1 :]
    return census_reads(
        relative, virtualenv=lambda directory: (directory if root else f"{scope}/{directory}") in virtualenvs
    )


@dataclass
class _OtherTexts:
    """The config and notebook files read, by path, and why the rest were not.

    ``incomplete`` is a bound on all of them together; ``skipped`` names each
    file not read (too large, or not readable). Either leaves every search
    open, since the comparison reads none of them itself.
    """

    texts: dict[str, str] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)
    incomplete: str | None = None


def _read_other_texts(
    files: list[tuple[str, str, int]], read: Callable[[list[tuple[str, str, int]]], dict[str, str]] | None
) -> _OtherTexts:
    """Read the config and notebook files within their bounds."""

    if not files:
        return _OtherTexts()
    if read is None:
        return _OtherTexts(incomplete="the repository's config and notebook files were not read")
    if len(files) > MAX_TEXT_FILES:
        return _OtherTexts(incomplete=f"the repository holds more than {MAX_TEXT_FILES} config and notebook files")
    if sum(size for _, _, size in files) > MAX_TEXT_BYTES:
        return _OtherTexts(
            incomplete=f"the repository's config and notebook files exceed {MAX_TEXT_BYTES // (1024 * 1024)} MB"
        )
    found = _OtherTexts()
    readable = []
    for path, oid, size in files:
        if size > MAX_TEXT_FILE_BYTES:
            found.skipped[path] = f"{path} exceeds {MAX_TEXT_FILE_BYTES} bytes"
        else:
            readable.append((path, oid, size))
    found.texts = read(readable) if readable else {}
    found.skipped.update({path: f"{path} could not be read" for path, _, _ in readable if path not in found.texts})
    return found


def _compose_build(text: str, word: re.Match[str]) -> bool:
    """Whether ``word`` is a docker-compose file's own ``build`` key, which builds an image: alone on its
    line but for indentation, with a build context's path for its value (``build: .``, ``build: ./svc``)
    or a block that holds ``context:`` or ``dockerfile:``.

    Ends: a value is one line, and a block is read for at most
    ``_COMPOSE_BLOCK_LINES`` lines; :meth:`_CallerSearch._spells_name` asks only
    of a ``build`` that every earlier one on its line could not be.
    """

    start = text.rfind("\n", 0, word.start()) + 1
    indent = text[start : word.start()]
    if indent.strip(" \t"):
        return False
    end = text.find("\n", word.end())
    end = len(text) if end < 0 else end
    rest = text[word.end() : end]
    if not rest.startswith(":"):
        return False
    value = rest[1:].split(" #", 1)[0].strip()
    if value:
        if _COMPOSE_CONTEXT.fullmatch(value) is not None:
            return True
        return _COMPOSE_DIRECTORY.fullmatch(value) is not None and word.start() in _nested_keys(text, "services", 2)
    position = end + 1
    for _ in range(_COMPOSE_BLOCK_LINES):
        if position > len(text):
            break
        stop = text.find("\n", position)
        stop = len(text) if stop < 0 else stop
        line, position = text[position:stop], stop + 1
        if not line.strip():
            continue
        if len(line) - len(line.lstrip(" \t")) <= len(indent):
            return False  # The block ended.
        if _COMPOSE_BLOCK_KEY.match(line):
            return True
    return False


@functools.lru_cache(maxsize=8)
def _nested_keys(text: str, top: str, depth: int) -> frozenset[int]:
    """Where each key ``depth`` levels under the top-level key ``top`` starts: the job ids under a
    workflow's ``jobs:`` (depth 1), the keys of each service under a compose file's ``services:``
    (depth 2). Block style only: a level's indentation is that of its first key. Ends: one pass,
    once per file (a string keeps its hash)."""

    found: set[int] = set()
    indents: list[int] = []  # Of each level under ``top``, while inside it.
    inside = False
    position = 0
    while position <= len(text):  # Ends: each step moves past one line.
        stop = text.find("\n", position)
        stop = len(text) if stop < 0 else stop
        line, start, position = text[position:stop], position, stop + 1
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(stripped)
        if indent == 0:
            found_top = _TOP_KEY.match(line)
            inside, indents = found_top is not None and found_top.group(1) == top, []
            continue
        if not inside:
            continue
        while indents and indent < indents[-1]:
            indents.pop()
        if not indents or indent > indents[-1]:
            if indents and len(indents) >= depth:
                continue  # Deeper than asked.
            indents.append(indent)
        if len(indents) == depth and indent == indents[-1]:
            found.add(start + indent)
    return frozenset(found)


def _job_id(text: str, word: re.Match[str]) -> bool:
    """Whether ``word`` is a workflow's job id: a block key right under the top-level ``jobs:``."""

    end = text.find("\n", word.end())
    rest = text[word.end() : len(text) if end < 0 else end]
    return (
        rest.startswith(":")
        and not rest[1:].split("#", 1)[0].strip()
        and word.start() in _nested_keys(text, "jobs", 1)
    )


@dataclass
class _Notebook:
    """A notebook's code cells as Python, ``(cell number, source)``, and what IPython runs that
    is not Python: each magic or shell line (with its ``\\`` continuations), read as ``pass``,
    and each cell under a cell magic, as ``(cell number, line, raw text)``."""

    cells: list[tuple[int, str]] = field(default_factory=list)
    opaque: list[tuple[int, int, str]] = field(default_factory=list)


def _notebook_cells(text: str) -> _Notebook | None:
    """A notebook in format 4 (``cells[].source``) or 3 (``worksheets[].cells[].input``); None
    for anything else, which the search does not read as a notebook."""

    try:
        document = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if not isinstance(document, dict):
        return None
    if document.get("nbformat") == 3 or "worksheets" in document:
        worksheets = document.get("worksheets")
        if not isinstance(worksheets, list) or not all(
            isinstance(sheet, dict) and isinstance(sheet.get("cells", []), list) for sheet in worksheets
        ):
            return None
        raw_cells = [cell for sheet in worksheets for cell in sheet.get("cells", [])]
        key = "input"
    else:
        raw_cells = document.get("cells")
        key = "source"
    if not isinstance(raw_cells, list):
        return None
    notebook = _Notebook()
    for number, cell in enumerate(raw_cells, 1):
        if not isinstance(cell, dict):
            return None
        if cell.get("cell_type") != "code":
            continue
        source = cell.get(key, "")
        source = "".join(part for part in source if isinstance(part, str)) if isinstance(source, list) else source
        if not isinstance(source, str):
            return None
        _read_cell(notebook, number, source)
    return notebook


def _read_cell(notebook: _Notebook, number: int, source: str) -> None:
    """One code cell: its Python, and what IPython runs that is not Python."""

    first = source.lstrip().split(None, 1)[0] if source.strip() else ""
    if first.startswith("%%") and first not in _PYTHON_CELL_MAGICS:
        # ``%%bash``, ``%%writefile``, ``%%python3``: not Python here, but what
        # the cell runs or writes may call a builder.
        notebook.opaque.append((number, 1, source))
        return
    lines, continued = [], False
    for offset, line in enumerate(source.splitlines(), 1):
        magic = continued or _MAGIC.match(line) is not None
        if magic:
            notebook.opaque.append((number, offset, line))
        indent = line[: len(line) - len(line.lstrip())]
        lines.append(f"{indent}pass" if magic and not continued else "" if magic else line)
        continued = magic and line.rstrip().endswith("\\")
    notebook.cells.append((number, "\n".join(lines) + "\n"))


@dataclass
class _NotebookCode:
    """A notebook's code cells that parse, read as one module, and what lies between them."""

    code: str
    #: ``(cell number, line in the cell)`` of each line of ``code``.
    where: list[tuple[int, int]]
    #: Code cells that do not parse alone: ``(cell number, source)``.
    unparsed: list[tuple[int, str]]
    #: Lines of ``code`` before which what is not this Python may fill the
    #: kernel: a magic or shell line (read as ``pass``), and the first line
    #: after a cell under a cell magic or a cell that does not parse.
    barriers: list[int]


def _notebook_code(notebook: _Notebook, path: str) -> _NotebookCode:
    read: list[tuple[int, str]] = []
    unparsed: list[tuple[int, str]] = []
    for number, source in notebook.cells:
        (read if _parse_cell(source, path) is not None else unparsed).append((number, source))
    where = [(number, offset) for number, source in read for offset in range(1, source.count("\n") + 1)]
    line_of = {position: line for line, position in enumerate(where, 1)}
    read_cells = {number for number, _ in read}
    # A cell IPython does not run as this Python: one under a cell magic, or one that does not parse.
    outside = {number for number, _, _ in notebook.opaque if number not in read_cells} | {number for number, _ in unparsed}
    barriers = {line_of[(number, offset)] for number, offset, _ in notebook.opaque if (number, offset) in line_of}
    for skipped in outside:
        after = next((line for line, (number, _) in enumerate(where, 1) if number > skipped), None)
        if after is not None:
            barriers.add(after)
    return _NotebookCode("".join(source for _, source in read), where, unparsed, sorted(barriers))


def _parse_cell(source: str, path: str) -> ast.Module | None:
    """A notebook's code as Python; None if it does not parse. (The parser takes a
    top-level ``await``, as IPython runs it: only compiling refuses one.)"""

    try:
        return parse_python(source, filename=path)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def _join(stem: str, tail: str) -> str:
    """``stem/tail``, or the one of them that is not empty: ``from . import x`` names no module, so its stem is the package."""

    return f"{stem}/{tail}" if stem and tail else stem or tail


def _components(spelling: str) -> list[str]:
    """The names a dotted, colon or path spelling is made of: ``svc/builders.py:build`` is three."""

    return re.split(r"[./\\:]", re.sub(r"\.py[cw]?(?=:|$)", "", spelling))


def _segments(path: str) -> set[str]:
    """The names an import of ``path`` can spell: its directories and its module's stem."""

    parts = PurePosixPath(path).parts
    words = set(parts[:-1])
    stem = PurePosixPath(parts[-1]).stem if parts else ""
    if stem and stem != "__init__":
        words.add(stem)
    return words


def _module_level(tree: ast.Module) -> list[ast.stmt]:
    """Every statement that runs at module scope: inside ``if``, ``try``, ``with`` and loops too."""

    return _scope_level(tree.body)


def _scope_level(body: list[ast.stmt]) -> list[ast.stmt]:
    """Every statement of one scope's ``body``, inside ``if``, ``try``, ``with`` and loops too, but
    none of a function or class it defines."""

    found: list[ast.stmt] = []
    pending: deque[ast.stmt] = deque(body)
    while pending:  # Ends: each step replaces a statement by those inside it.
        node = pending.popleft()
        found.append(node)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        for name in ("body", "orelse", "finalbody", "handlers"):
            for child in getattr(node, name, []) or []:
                if isinstance(child, ast.ExceptHandler):
                    pending.extend(child.body)
                elif isinstance(child, ast.stmt):
                    pending.append(child)
        for case in getattr(node, "cases", []) or []:
            pending.extend(case.body)
    return found


def _target_names(target: ast.expr) -> set[str]:
    """The module names an assignment to ``target`` binds, or whose value it changes (``REG[k] = …``)."""

    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, ast.Tuple | ast.List):
        return set().union(*(_target_names(item) for item in target.elts)) if target.elts else set()
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    root = _root_name(target)
    return {root} if root is not None else set()


def _held_names(value: ast.expr) -> frozenset[str]:
    """The names ``value`` holds the value of, not only what calling it returns."""

    called = {id(node.func) for node in ast.walk(value) if isinstance(node, ast.Call)}
    return frozenset(
        node.id
        for node in ast.walk(value)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and id(node) not in called
    )


@dataclass
class _Exports:
    """What a module's module-level statements bind: its imports, and each assignment's
    ``(names its value holds, names it binds)``. All the carrier search reads of a module, so
    its syntax tree, most of its memory, is not kept."""

    imports: list[ast.Import | ast.ImportFrom] = field(default_factory=list)
    assigned: list[tuple[frozenset[str], frozenset[str]]] = field(default_factory=list)
    #: Each assignment of an attribute chain on a name: ``((name, *attributes), names it binds)``
    #: (``mk = builders.build``; #1148 review round 9).
    chained: list[tuple[tuple[str, ...], frozenset[str]]] = field(default_factory=list)


def _exports(tree: ast.Module) -> _Exports:
    """What a module's statements bind in its namespace: at module level, and in a function that
    declares the names ``global`` (``def _l(): global mk; from svc.builders import build as mk``),
    whose imports and assignments of those names are the module's (#1148 review round 9)."""

    exports = _Exports()
    _export(_module_level(tree), exports, None)
    for function in ast.walk(tree):
        if isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            statements = _scope_level(function.body)
            declared = frozenset(name for node in statements if isinstance(node, ast.Global) for name in node.names)
            if declared:
                _export(statements, exports, declared)
    return exports


def _export(statements: list[ast.stmt], exports: _Exports, only: frozenset[str] | None) -> None:
    """Add ``statements``' imports and assignments to ``exports``; ``only``: of those names alone."""

    for node in statements:
        if isinstance(node, ast.Import | ast.ImportFrom):
            if only is None:
                exports.imports.append(node)
                continue
            kept = [alias for alias in node.names if (alias.asname or alias.name.split(".", 1)[0]) in only]
            if kept:
                copied = ast.ImportFrom(node.module, kept, node.level) if isinstance(node, ast.ImportFrom) else ast.Import(kept)
                exports.imports.append(ast.copy_location(copied, node))
        elif isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            held = _held_names(node.value)
            bound = frozenset().union(*(_target_names(target) for target in targets))
            if only is not None:
                bound &= only
            if held and bound:
                exports.assigned.append((held, bound))
            root, chain = _attribute_chain(node.value) if isinstance(node.value, ast.Attribute) else (None, [])
            if root is not None and chain and bound:
                exports.chained.append(((root, *chain), bound))


def _module_names(tree: ast.Module) -> frozenset[str]:
    """Every name a module's module-level statements bind, but what a star import does."""

    names: set[str] = set()
    for node in _module_level(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            names.update(alias.asname or alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names.update(*(_target_names(target) for target in targets if isinstance(target, ast.Name | ast.Tuple | ast.List)))
    return frozenset(names)


class _Words:
    """Words to find in a text, each whole.

    Looked up a word of the text at a time: one pattern of them all would try
    each of them at every character, and a repository can hold thousands.
    """

    def __init__(self, words: set[str]) -> None:
        self.plain = frozenset(word for word in words if _WORD.fullmatch(word))
        # A directory's name that no import spells (``my-app``).
        odd = sorted((re.escape(word) for word in words - self.plain if word), key=len, reverse=True)
        self.odd = re.compile(r"(?<!\w)(?:" + "|".join(odd) + r")(?!\w)") if odd else None

    def finditer(self, text: str) -> Iterator[re.Match[str]]:
        plain = (word for word in _WORD.finditer(text) if word.group() in self.plain)
        return plain if self.odd is None else heapq.merge(plain, self.odd.finditer(text), key=re.Match.start)

    def search(self, text: str) -> re.Match[str] | None:
        """One of them in ``text``, not the first: a pattern is tried where no plain one is found."""

        plain = next((word for word in _WORD.finditer(text) if word.group() in self.plain), None)
        return plain if plain is not None or self.odd is None else self.odd.search(text)


def _normalized(text: str) -> str:
    """``text`` as Python reads names (NFKC), a thousand characters at a time: the cost of one
    run of combining marks is the square of its length, and no name is that long."""

    if text.isascii():
        return text
    return "".join(unicodedata.normalize("NFKC", part) for part in re.findall(r"\s+|\S{1,1000}", text))


class _CallerSearch:
    """Who may call a builder where the comparison does not read (#1148).

    Another call of a builder whose parameters supply an agent's lists
    constructs another agent under the same name, with lists the comparison
    never read. Every product file the index holds that the comparison does
    not read (:func:`read_by_comparison`) is read by syntax; a file is a
    possible caller when it

    - uses a name it imports from a module that binds a builder: the
      builder's own module or one that re-exports it (``from .builders import
      build`` in ``svc/__init__.py``), through any chain of re-exports and
      module-level aliases (``make = build``, ``REGISTRY = {"r": build}``);
      star-imports from one; or reads its own namespace while it binds one
      (``globals()``);
    - follows a module that binds a builder, or a package above one, to the
      builder (``svc.builders.build``, ``b.build`` after ``from svc import
      builders as b``) or to its namespace (``__dict__``), or hands such a
      module on as a value (``getattr(builders, name)``);
    - loads a module by a name or a file path that is a builder's module, a
      re-exporter or a package above one, or by one it computes, unless what
      it loads is discarded or only read for attributes that are no
      builder's name and no module's on the way to one
      (``importlib.import_module(name).setup()``); or reads ``sys.modules``
      other than by a literal name of other code;
    - names a builder with its module in a string (``"svc.builders:build"``);
    - may run code from a string (``exec``, ``eval``, unless handed a literal
      that spells none of the words above), reads another frame's or
      function's globals, or reaches every live object.

    Only a name an import provably binds to something else, or an attribute
    chain that provably leaves the builder's modules, is set aside. An import
    is matched to repository files generously, by path suffix, so a
    coincidence errs toward a caller. Code outside the repository and test
    code are not read.

    A search finds at least what one for fewer builders finds: every rule asks
    what may reach one, and a name two imports bind is each thing they bind it
    to. The re-exports are the least set closed under the import rules, which
    only grows with its seeds; each rule's words, modules and names grow with
    it; and each exception (a literal ``exec``, a load only read for other
    attributes, a computed name's start, a config file's module with no
    builder's name) holds only while what reaches a builder is not spelled, so
    it only shrinks. So a file where a search for several finds no place is
    none for any of them, and a search ``within`` another reads only the files
    it named, and, of the modules, only those that re-export one of them.
    """

    def __init__(
        self, index: EvidenceIndex, builders: list[tuple[str, str]], *, within: _CallerSearch | None = None
    ) -> None:
        self.index = index
        #: A finished search for these builders and others, at the same scope.
        self.within = within if within is not None and within.finished else None
        within = self.within
        self.finished = False
        #: The files it found a place in.
        self.placed: set[str] = set()
        self.paths = set(index.paths) if within is None else within.paths
        #: The files a builder may be re-exported by: every file the search reads
        #: as Python (a module, a ``.pyw`` file, a script, a notebook's cells),
        #: settled when the carriers are (#1148 review round 9).
        self.exporters: list[str] | None = None if within is None else sorted({*within.names, *within.module_refs})
        #: The repository's top-level names: an import that starts with one
        #: is the repository's own, never a package installed under a prefix.
        self.top_names = (
            {PurePosixPath(path).parts[0].removesuffix(".py") for path in index.paths}
            if within is None
            else within.top_names
        )
        #: The most components a module's path has. A name with more can match
        #: one only by its last ``depth``, so no more of it is compared
        #: (:meth:`ending`): a long one costs its length, not its square.
        self.depth = max((path.count("/") + 1 for path in index.paths), default=1) if within is None else within.depth
        #: ``module path -> names it binds to a builder``.
        self.names: dict[str, set[str]] = {}
        #: ``module path -> {name: {(stem, relative)}}``: names it binds, at
        #: module level, to a module that reaches a builder.
        self.module_refs: dict[str, dict[str, set[tuple[str, bool]]]] = {}
        #: Of the modules in either: each by every end of its path; every run of
        #: directories above one; and every directory above one, from the root.
        #: So a name is looked up, not compared with each of them.
        self.by_suffix: dict[str, list[str]] = {}
        self.runs: set[str] = set()
        self.ancestors: set[str] = set()
        #: What the two say that is asked often, until either grows.
        self._held: frozenset[str] | None = None
        self._all_names: frozenset[str] | None = None
        self._words: dict[bool, _Words] = {}
        self._targets: dict[tuple[str, bool, int], list[str]] = {}
        self._windowed: frozenset[str] | None = None
        #: ``builder's own name -> the modules that define one``.
        self.defined: dict[str, set[str]] = {}
        for path, name in builders:
            self._hold(path, self.names.get(path, set()) | {name}, {})
            self.defined.setdefault(name, set()).add(path)
        #: ``package -> the names its __init__ binds``, once asked.
        self._package_names: dict[str, frozenset[str]] = {} if within is None else within._package_names
        self._exports: dict[str, _Exports] = {} if within is None else within._exports
        #: ``notebook path -> its code cells read as one module``, once asked.
        self._notebook_code: dict[str, _NotebookCode | None] = {} if within is None else within._notebook_code
        #: The files whose place calls a builder by name.
        self.calls: set[str] = set()
        self.incomplete: str | None = None
        #: Settled with the carriers: every attribute that may lead to a
        #: builder, and ``module name -> builder names``.
        self._reaching: set[str] = set()
        self._tails: dict[str, set[str]] = {}

    def _hold(self, path: str, names: set[str], refs: dict[str, set[tuple[str, bool]]]) -> bool:
        """Record what ``path`` binds to a builder, and to a module that reaches one; whether it is news."""

        if names == self.names.get(path, set()) and refs == self.module_refs.get(path, {}):
            return False
        if path not in self.names and path not in self.module_refs:
            parts = path.split("/")
            above = parts[:-1]
            for start in range(len(parts)):
                self.by_suffix.setdefault("/".join(parts[start:]), []).append(path)
                self.runs.update("/".join(above[start:end]) for end in range(start + 1, len(above) + 1))
                self.ancestors.add("/".join(above[: start + 1]))
            self._targets.clear()
        if names:
            self.names[path] = names
        if refs:
            self.module_refs[path] = refs
        self._held = self._all_names = None
        self._words.clear()
        return True

    # -- resolution ---------------------------------------------------------
    def ending(self, stem: str) -> str:
        """``stem``, or the first component and the last ``depth`` of one longer than any module's path."""

        parts = stem.split("/")
        return stem if len(parts) <= self.depth + 1 else "/".join([parts[0], *parts[-self.depth :]])

    def _named(self, stem: str) -> list[str]:
        """The modules that bind a builder, or a module on the way to one, whose path ends in ``stem``."""

        return [
            *sorted(self.by_suffix.get(f"{stem}.py", [])),
            *sorted(self.by_suffix.get(f"{stem}.pyw", [])),  # Windows imports one (#1148 review round 9).
            *sorted(self.by_suffix.get(f"{stem}/__init__.py", [])),
        ]

    def targets(self, stem: str, relative: bool, *, tail: int = 1) -> list[str]:
        """The modules that bind a builder, or a module on the way to one, that an import of ``stem``
        may load: exactly when relative, else by path suffix.

        An absolute import matches a module whose path ends in it (``svc.builders``
        is ``src/svc/builders.py``), and one whose whole path ends it, for a
        package installed under another prefix (``mypkg.svc.builders`` is
        ``svc/builders.py``). ``tail`` is the fewest components a remapped
        import keeps: an import remaps on one (``mypkg.builders``, which counts
        only when that module binds a builder or a module on the way to one),
        a string's spelling only on two or more (``x.builders`` is no module of
        the repository's, ``x.svc.builders`` is).
        """

        key = stem, relative, tail
        if key not in self._targets:
            if relative:
                spelled = [f"{stem}.py", f"{stem}/__init__.py"] if stem else ["__init__.py"]
                found = [path for path in spelled if path in self.names or path in self.module_refs]
            else:
                found = self._named(stem)
                for kept in self._remapped(stem, tail):
                    # Matched by suffix too: ``mypkg.builders`` is ``src/builders.py``
                    # when ``package_dir={"mypkg": "src"}`` installs it.
                    found.extend(self._named(kept))
            self._targets[key] = list(dict.fromkeys(found))
        return self._targets[key]

    def _remapped(self, stem: str, tail: int = 1) -> list[str]:
        """What ``stem`` may be if its leading package is a prefix the repository is installed under.

        ``mypkg/svc/builders`` may be ``svc/builders``; an import that starts
        with one of the repository's own top-level names is never remapped.
        """

        parts = self.ending(stem).split("/")
        if parts[0] in self.top_names:
            return []
        return ["/".join(parts[start:]) for start in range(1, len(parts) - tail + 1)]

    def windowed_runs(self) -> frozenset[str]:
        """Every run of directories above a ``.pyw`` file: a package an import may load one from."""

        if self._windowed is None:
            runs: set[str] = set()
            for path in self.index.texts:
                if path.endswith(".pyw"):
                    above = path.split("/")[:-1]
                    runs.update("/".join(above[start:end]) for start in range(len(above)) for end in range(start + 1, len(above) + 1))
            self._windowed = frozenset(runs)
        return self._windowed

    def carries(self, stem: str, relative: bool, name: str) -> bool:
        """Whether a module ``stem`` names binds ``name`` to a builder."""

        return any(name in self.names.get(path, ()) for path in self.targets(stem, relative))

    def refs(self, stem: str, relative: bool, name: str) -> set[tuple[str, bool]]:
        """The modules that reach a builder which a module ``stem`` names binds ``name`` to."""

        return set().union(*(self.module_refs.get(path, {}).get(name, ()) for path in self.targets(stem, relative)))

    def reaches(self, stem: str, relative: bool, *, tail: int = 1) -> bool:
        """Whether a module ``stem`` names binds a builder or a module on the way to one, or is a package above one."""

        if self.targets(stem, relative, tail=tail):
            return True
        if relative:
            return stem in self.ancestors if stem else bool(self.names or self.module_refs)
        if stem in self.runs:
            return True
        # A package installed under another prefix: ``mypkg.app.svc`` above
        # ``app/svc/builders.py``. A directory matched on one component is a
        # coincidence of names (``from agents import Agent`` and the
        # repository's ``app/Agent/``), so a package above a builder's module
        # remaps only on two; one that binds a builder itself matched above.
        return any(kept in self.runs for kept in self._remapped(stem, max(tail, 2)))

    def import_binding(self, alias: ast.alias) -> tuple[str | None, str, bool]:
        """The name ``import a.b.c [as m]`` binds to a module that reaches a builder, that module's stem,
        and whether the binding is settled.

        ``import a.b.c`` binds ``a``, which reaches a builder when ``a`` or
        ``a.b.c`` does; ``as m`` binds ``a.b.c`` itself. None when neither does.
        A binding that only :meth:`above` matches is not settled.
        """

        full = alias.name.replace(".", "/")
        bound = alias.asname or full.split("/", 1)[0]
        stem = full if alias.asname else bound
        if self.reaches(full, False) or (not alias.asname and self.reaches(bound, False)):
            return bound, stem, True
        return (bound if self.above(full) else None), stem, False

    def above(self, stem: str) -> bool:
        """Whether an absolute import of ``stem`` may be a package above a builder's module only
        when its last component alone is kept after a prefix that is no top-level name of the
        repository.

        That is an import of the repository's package under another prefix
        (``mypkg.svc`` for ``src/svc/``, when ``package_dir={"mypkg": "src"}``)
        or a coincidence of names (``agents.Agent`` and the repository's
        ``app/Agent/``); only what follows it can tell. So the name it binds is
        followed, but not settled: it is a caller only where an attribute of it
        reaches a builder (``svc.builders``) or a lookup of one may
        (``getattr(svc, name)``), never for being used itself.
        """

        parts = stem.split("/")
        if len(parts) < 2 or parts[0] in self.top_names:
            return False
        return parts[-1] in self.runs

    def lazily(self, stem: str, relative: bool, name: str) -> bool:
        """Whether ``name``, read from the package ``stem``, may be a builder of that name the package
        hands on without binding it: a module ``__getattr__``, ``lazy_loader.attach_stub``.

        The package is one above the builder's module, and neither binds the
        name itself nor holds a module of it.
        """

        for path in self.defined.get(name, ()):
            for package in [parent.as_posix() for parent in PurePosixPath(path).parents][:-1]:
                if (package == stem if relative else f"/{package}".endswith(f"/{stem}")) and self._may_hand_on(package, name):
                    return True
        return False

    def _may_hand_on(self, package: str, name: str) -> bool:
        init = f"{package}/__init__.py"
        if init not in self.paths or not self.paths.isdisjoint({f"{package}/{name}.py", f"{package}/{name}/__init__.py"}):
            return False
        if package not in self._package_names:
            tree = self._tree(init)
            self._package_names[package] = frozenset() if tree is None else _module_names(tree)
        return name not in self._package_names[package]

    def from_stem(self, path: str, node: ast.ImportFrom) -> tuple[str, bool]:
        """The module ``from … import`` at ``path`` names: ``(stem, relative)``."""

        module = (node.module or "").replace(".", "/")
        if not node.level:
            return module, False
        base = PurePosixPath(path).parent
        for _ in range(node.level - 1):
            base = base.parent
        return _join("" if str(base) in {"", "."} else base.as_posix(), module), True

    def names_module(self, text: str) -> bool:
        """Whether a literal module name or file path may be a builder's module, a re-exporter or above one."""

        if not text or (text.startswith(".") and not text.startswith("./")):
            return True  # Relative to a package the call computes.
        if "/" in text or "\\" in text or text.endswith((".py", ".pyc")):
            path = text.replace("\\", "/").removeprefix("./")
            if path.startswith("/") or ".." in path.split("/"):
                return True  # Outside what the search can name.
            return self.reaches(path.removesuffix(".pyc").removesuffix(".py").rstrip("/"), False)
        return self.reaches(text.split(":", 1)[0].replace(".", "/"), False) or self.spelled_module(text) is not None

    @property
    def all_names(self) -> frozenset[str]:
        """Every name any module binds to a builder."""

        if self._all_names is None:
            self._all_names = frozenset().union(*self.names.values())
        return self._all_names

    @property
    def held(self) -> frozenset[str]:
        """Every name any module binds to a builder, or to a module that reaches one."""

        if self._held is None:
            self._held = self.all_names.union(*self.module_refs.values())
        return self._held

    def words(self, *, dynamic: bool) -> _Words:
        """What a file must spell to reach a builder: its names, its modules' and, for a caller, run-time lookup."""

        if dynamic in self._words:
            return self._words[dynamic]
        words = set(_DYNAMIC_WORDS) if dynamic else set()
        for path, names in self.names.items():
            words |= names | _segments(path)
        for path, refs in self.module_refs.items():
            words |= set(refs) | _segments(path)
        self._words[dynamic] = _Words(words)
        return self._words[dynamic]

    def reaching_words(self) -> set[str]:
        """Every attribute that may lead to a builder: its names, a namespace, a module on the way to one."""

        words = set(_NAMESPACE_DUNDERS) | self.all_names
        for path in [*self.names, *self.module_refs]:
            words |= _segments(path) | set(self.module_refs.get(path, {}))
        return words

    def spelled_module(self, text: str, *, piece: bool = False) -> tuple[int, str] | None:
        """The first spelling in ``text`` that may name a builder's module, a module that reaches one, or a builder.

        Whatever reads the string — ``pydoc.locate``, an ``import_string``, an
        entry point — a dotted, colon or path spelling of such a module is a
        place: ``svc.builders``, ``svc.builders:build``, ``svc/builders.py``,
        ``mypkg.svc.builders``, ``builders.build``. So is a piece of a string
        built at run time (``piece``: an f-string's text, an operand of ``+``
        or ``%``, the receiver of ``.format``) that is only a spelling of a
        package or module on the way and the separator its computed rest
        follows (``f"svc.{name}"``, ``"builders." + rest``),
        or that starts with a builder's name appended to a module named
        elsewhere (``".build"``). A spelling that leaves the module for a name
        that is no builder (``svc.builders.read_record``,
        ``svc.default_agent:app``) is set aside, and so is a lone word: prose
        and identifiers (``"chippi"``, ``"agent."``) are not modules. Returns
        ``(offset, spelling)``.
        """

        text = _URL.sub(lambda found: " " * len(found.group(0)), text)
        for match in _SPELLING.finditer(text):
            leading, body, trailing = match.groups()
            if not piece and body.isidentifier():
                continue  # A lone word.
            comps = _components(body)
            # A piece that is only a module's spelling and the separator its
            # computed rest follows (``"svc."``), or that starts with a
            # separator and spells the end of a module's path, a builder after
            # it, or a builder alone, appended to a name computed before it
            # (``".builders"``, ``"/builders.py"``, ``".build"``).
            open_end = piece and trailing in {".", ":"} and match.start() == 0 and match.end() == len(text)
            appended = piece and bool(leading) and match.start() == 0 and self._spells_tail(comps)
            if appended or self._spelling_reaches(comps, open_end=open_end):
                return match.start(), match.group(0)
        return None

    def named_in_config(self, text: str, *, compose: bool = False, workflow: bool = False) -> tuple[int, str] | None:
        """The first spelling in a config file that may name a builder for code to call.

        A module with a builder's name after it (``svc.builders:build``); or a
        module alone, where the file also spells a builder's name anywhere, as
        a key too (``module: svc.builders``, then ``factory: build`` or
        ``build: [read_record]``). Alone, a module is only run or configured
        (``python -m svc.default_agent``, mypy's ``module =``, a logger's key),
        which calls what it calls itself. ``compose``: the file is a
        docker-compose file, whose own ``build`` key builds an image and names
        no builder (:func:`_compose_build`). ``workflow``: the file is a GitHub
        Actions workflow, whose job ids name no builder (:func:`_job_id`). No path
        is read: a workflow's path filter runs nothing.
        """

        text = _URL.sub(lambda found: " " * len(found.group(0)), text)
        alone: tuple[int, str] | None = None
        for match in _SPELLING.finditer(text):
            body = match.group(2)
            if body.isidentifier() or "/" in body or "\\" in body:
                continue
            comps = _components(body)
            if any(
                comps[end] in self.all_names and self.carries(self._stem(comps, end), False, comps[end])
                for end in range(1, len(comps))
            ):
                return match.start(), match.group(0)
            if alone is None and self._spelling_reaches(comps, open_end=False):
                alone = match.start(), match.group(0)
        return alone if alone is not None and self._spells_name(text, compose=compose, workflow=workflow) else None

    def _spells_name(self, text: str, *, compose: bool, workflow: bool = False) -> bool:
        """Whether a config file spells a builder's name, but as a docker-compose file's own ``build`` key
        or a workflow's job id."""

        return any(
            word.group() in self.all_names
            and not (compose and word.group() == "build" and _compose_build(text, word))
            and not (workflow and _job_id(text, word))
            for word in _WORD.finditer(text)
        )

    def _spells_tail(self, comps: list[str]) -> bool:
        """Whether ``comps`` start with a builder's name, or are the end of a reaching module's path
        (:meth:`_spelling_reaches` finds one with a name it binds after it)."""

        return comps[0] in self.all_names or (len(comps) <= self.depth and bool(self._named("/".join(comps))))

    def _stem(self, comps: list[str], end: int) -> str:
        """The module the first ``end`` components spell, as :meth:`ending` shortens it."""

        return "/".join(comps[:end] if end <= self.depth + 1 else [comps[0], *comps[end - self.depth : end]])

    def _spelling_reaches(self, comps: list[str], *, open_end: bool) -> bool:
        for end in range(1, len(comps)):
            # A module, and after it a name it binds: ``svc.builders.build``,
            # ``svc.builders:build``, ``x.builders.build``.
            if comps[end] in self.held and (
                self.carries(self._stem(comps, end), False, comps[end])
                or self.refs(self._stem(comps, end), False, comps[end])
            ):
                return True
        whole = self._stem(comps, len(comps))
        # The module alone is a module of the repository's only when a
        # remapped spelling keeps two components (not ``x.builders``).
        if len(comps) >= 2 and self.targets(whole, False, tail=2):
            return True  # The module itself: ``svc.builders``, ``mypkg.svc.builders``.
        return open_end and self.reaches(whole, False, tail=2)  # ``svc.``, and a computed rest.

    def module_tails(self) -> dict[str, set[str]]:
        """``module name -> builder names``: ``x.builders.build`` names one, whatever ``x`` is."""

        tails: dict[str, set[str]] = {}
        for path, names in self.names.items():
            tails.setdefault(_module_tail(path), set()).update(names)
        return tails

    # -- the search -----------------------------------------------------------
    def _candidate(self, path: str, pattern: _Words) -> bool:
        text = self._source(path)
        # An identifier is read normalized (NFKC): non-ASCII text is always read.
        if not text.isascii() or pattern.search(text) is not None or _STAR_IMPORT.search(text) is not None:
            return True
        # A notebook, or a jupytext one kept as ``.py``, may read its kernel by a computed key.
        notebook = path.lower().endswith(".ipynb") or _PERCENT_CELL.search(text) is not None
        return notebook and _KERNEL_WORD.search(text) is not None

    def _source(self, path: str) -> str:
        """The Python a file holds: its text, or a notebook's code cells read as one module."""

        if path in self.index.texts:
            return self.index.texts[path]
        code = self.notebook_code(path)
        return "" if code is None else code.code

    def notebook_code(self, path: str) -> _NotebookCode | None:
        """A notebook's code cells, read as IPython runs them and as one module; None for one the
        search cannot read as a notebook."""

        if path not in self._notebook_code:
            text = self.index.other_texts().texts.get(path)
            notebook = None if text is None else _notebook_cells(text)
            self._notebook_code[path] = None if notebook is None else _notebook_code(notebook, path)
        return self._notebook_code[path]

    def _tree(self, path: str) -> ast.Module | None:
        """``path``'s syntax tree, not kept: one is a hundred times its file's size."""

        if path not in self.index.texts:
            # A notebook's cells that do not parse together are a place of their own (:meth:`_notebook_place`).
            code = self.notebook_code(path)
            return None if code is None else _parse_cell(code.code, path)
        try:
            return parse_python(self.index.texts[path], filename=path)
        except (SyntaxError, ValueError, RecursionError):
            self.incomplete = f"{path} could not be parsed"
            return None

    def _exported(self, path: str) -> _Exports | None:
        if path not in self._exports:
            tree = self._tree(path)
            if tree is None:
                if path not in self.index.texts:
                    self._exports[path] = _Exports()
                    return self._exports[path]
                return None
            try:
                self._exports[path] = _exports(tree)
            except RecursionError:
                self.incomplete = f"{path} is nested too deeply to search"
                return None
        return self._exports[path]

    def _settle_carriers(self) -> None:
        """Every module that re-exports a builder, or a module on the way to one, through any chain."""

        if self.exporters is None:
            notebooks = [path for path in self.index.other_texts().texts if path.lower().endswith(".ipynb")]
            self.exporters = sorted({*self.index.texts, *notebooks})
        for _ in range(MAX_CARRIER_ROUNDS):
            pattern = self.words(dynamic=False)
            grown = False
            for path in self.exporters:
                if not self._candidate(path, pattern):
                    continue
                exports = self._exported(path)
                if exports is None:
                    return
                grown = self._hold(path, *self._module_bindings(path, exports)) or grown
            if not grown:
                return
        self.incomplete = f"re-exports of the builder pass through more than {MAX_CARRIER_ROUNDS} rounds"

    def _module_bindings(self, path: str, exports: _Exports) -> tuple[set[str], dict[str, set[tuple[str, bool]]]]:
        """The names ``path`` binds at module level to a builder, and to a module that reaches one."""

        names = set(self.names.get(path, set()))
        refs = {name: set(modules) for name, modules in self.module_refs.get(path, {}).items()}
        for node in exports.imports:
            if isinstance(node, ast.ImportFrom):
                self._imported_from(path, node, names, refs)
                continue
            for alias in node.names:
                bound, stem, settled = self.import_binding(alias)
                if bound is not None and settled:
                    refs.setdefault(bound, set()).add((stem, False))
        for (root, *chain), bound in exports.chained:
            if self._chain_carries(refs.get(root, set()), chain):
                names |= bound
        self._aliased(exports.assigned, names)
        return names, refs

    def _chain_carries(self, modules: set[tuple[str, bool]], chain: list[str]) -> bool:
        """Whether an attribute ``chain`` on a name bound to ``modules`` (each ``(stem, relative)``)
        may be a builder: ``builders.build``, ``svc.builders.build``. Ends: one step per attribute."""

        for attribute in chain[:-1]:
            following: set[tuple[str, bool]] = set()
            for stem, relative in modules:
                following |= self.refs(stem, relative, attribute)
                joined = _join(stem, attribute)
                if self.reaches(joined if relative else self.ending(joined), relative):
                    following.add((joined if relative else self.ending(joined), relative))
            modules = following
        return any(self.carries(stem, relative, chain[-1]) for stem, relative in modules)

    def _imported_from(
        self, path: str, node: ast.ImportFrom, names: set[str], refs: dict[str, set[tuple[str, bool]]]
    ) -> None:
        """What ``from … import`` at module level binds to a builder, or to a module that reaches one."""

        stem, relative = self.from_stem(path, node)
        for alias in node.names:
            if alias.name == "*":
                for target in self.targets(stem, relative):
                    names |= self.names.get(target, set())
                    for name, modules in self.module_refs.get(target, {}).items():
                        refs.setdefault(name, set()).update(modules)
                continue
            bound = alias.asname or alias.name
            if self.carries(stem, relative, alias.name):
                names.add(bound)
            modules = self.refs(stem, relative, alias.name)
            if self.reaches(_join(stem, alias.name), relative):
                modules.add((_join(stem, alias.name), relative))
            if modules:
                refs.setdefault(bound, set()).update(modules)

    @staticmethod
    def _aliased(assigned: list[tuple[frozenset[str], frozenset[str]]], names: set[str]) -> None:
        """Add to ``names`` every module name an assignment gives one of them (``make = build``)."""

        givers: dict[str, list[int]] = {}
        for number, (held, _bound) in enumerate(assigned if names else []):
            for name in held:
                givers.setdefault(name, []).append(number)
        pending = list(names)
        followed: set[int] = set()
        while pending:  # Ends: each name is pended once, and each assignment followed once.
            for number in givers.get(pending.pop(), []):
                if number not in followed:
                    followed.add(number)
                    pending.extend(assigned[number][1] - names)
                    names |= assigned[number][1]

    def outside(self, scope: str) -> tuple[list[Interference], str | None]:
        """Each file the comparison of ``scope`` does not read that may call a builder, at its first
        such place, those that call one by name first; and why not all were searched.

        The comparison reads the ``.py`` files inside ``scope`` that its caller
        census reads (:func:`read_by_comparison`) and no other file. So the
        search reads every other Python file (one under a hidden, vendored, test
        or virtual-environment directory inside the scope, a script without an
        extension and a ``.pyw`` file included) and every config and notebook
        file, wherever it is; and one it cannot read leaves it open, wherever
        it is.
        """

        found, incomplete = self._unread_places(scope)
        self.placed = {item.path for item in found}
        return sorted(found, key=lambda item: (item.path not in self.calls, item.path)), incomplete

    def _unread_places(self, scope: str) -> tuple[list[Interference], str | None]:
        unsearched = next((path for path in sorted(self.names) if path not in self.paths), None)
        if unsearched is not None:
            # An import is matched to the files searched: a builder's module
            # outside them would match nothing.
            return [], f"the builder's module {unsearched} is not among the files searched"
        self._settle_carriers()
        if self.incomplete is not None:
            return [], self.incomplete
        pattern = self.words(dynamic=True)
        self._reaching, self._tails = self.reaching_words(), self.module_tails()
        found, unfinished = self._python_places(scope, pattern)
        if unfinished is not None:
            return found, unfinished
        self.finished = True
        other = self.index.other_texts()
        if other.incomplete is not None:
            return found, other.incomplete
        for path in self._searched(other.texts):
            if other.texts[path].startswith(_LFS_POINTER):
                return found, f"{path} is kept in Git LFS, and its content was not read"
            place = self._text_place(path, other.texts[path], pattern)
            if place is not None:
                found.append(Interference("caller", path, place[0], place[1]))
        return found, next((other.skipped[path] for path in sorted(other.skipped)), self._through_a_link())

    def _through_a_link(self) -> str | None:
        """Why a tracked link leaves the search open, or None.

        One that leads to a module that binds a builder or is on the way to
        one, or to a directory above one, is another path to the builder that
        no import of it is matched to. So may one whose path in the repository
        is not known (not read, not followed within its bound, out of the
        repository or in a loop: #1250's shared reading), by a name an import
        may use.
        """

        if len(self.index.links) > MAX_LINKS:
            return f"the repository holds more than {MAX_LINKS} links"
        for path, target in sorted(self.index.linked().items()):
            if target is None:
                if _importable_link(path):
                    return f"where the link {path} leads is not known"
                continue
            if not target or target in self.names or target in self.module_refs or target in self.ancestors:
                return f"{path} is a link to {target or 'the root'}, which is not followed"
        return None

    def _searched(self, texts: Iterable[str]) -> list[str]:
        """The files to search of ``texts``: those the search this one is within found a place in, if any."""

        return sorted(texts if self.within is None else self.within.placed.intersection(texts))

    def _python_places(self, scope: str, pattern: _Words) -> tuple[list[Interference], str | None]:
        """Each Python file the comparison of ``scope`` does not read that may call a builder, at its first such place."""

        found: list[Interference] = []
        for path in self._searched(self.index.texts):
            if read_by_comparison(path, scope, self.index.virtualenvs) or not self._candidate(path, pattern):
                continue
            tree = self._tree(path)
            if tree is None:
                return found, self.incomplete  # A defence: the index parsed every file.
            try:
                scan = self._scan(path, tree, pattern)
                if scan.notebook:
                    text = self.index.texts[path]
                    scan.barriers = [text.count("\n", 0, magic.start()) + 1 for magic in _COMMENTED_MAGIC.finditer(text)]
                place = scan.first()
            except RecursionError:
                return found, f"{path} is nested too deeply to search"  # A defence: the scan does not recurse.
            if place is not None:
                found.append(Interference("caller", path, place[0], place[1]))
        return found, None

    def _scan(self, path: str, tree: ast.Module, pattern: _Words) -> _CallerScan:
        return _CallerScan(self, path, tree, pattern=pattern, reaching=self._reaching, tails=self._tails)

    def _text_place(self, path: str, text: str, pattern: _Words) -> tuple[int, str] | None:
        """Where a config file names a builder's module, or a notebook's code may call a builder (#1148)."""

        if not path.lower().endswith(".ipynb"):
            spelled = self.named_in_config(
                text, compose=_COMPOSE_FILE.search(path) is not None, workflow=_WORKFLOW_FILE.search(path) is not None
            )
            if spelled is None:
                return None
            return text.count("\n", 0, spelled[0]) + 1, f"names {spelled[1]!r}"
        notebook = _notebook_cells(text)
        if notebook is None:
            # A notebook the search cannot read (another format, invalid JSON)
            # is a place when it spells what reaches a builder.
            word = self._spells(text)
            return None if word is None else (1, f"is a notebook the search cannot read, and spells {word!r}")
        return self._notebook_place(path, notebook, pattern)

    def spells_builder(self, text: str, *, key: bool = False) -> str | None:
        """A builder's name or alias that ``text`` spells as a whole identifier, read as Python reads a
        name (NFKC); or, for a key looked up (``key``), a word of a module on the way to one that is the
        whole text (``ns["builders"]``)."""

        text = _normalized(text)
        named = next((word.group() for word in _WORD.finditer(text) if word.group() in self.all_names), None)
        if named is not None or not key:
            return named
        return text if text in self.words(dynamic=False).plain else None

    def _spells(self, text: str, *, shell: bool = False) -> str | None:
        """A builder's name or a module on the way to one that ``text`` spells, or None.

        Read as Python reads a name (NFKC). In a shell or magic line, a word
        joined to a hyphen is a package or an option, not a module
        (``!pip install openai-agents``).
        """

        text = _normalized(text)
        for word in self.words(dynamic=False).finditer(text):
            joined = text[word.start() - 1 : word.start()] == "-" or text[word.end() : word.end() + 1] == "-"
            if not (shell and joined):
                return word.group(0)
        star = _STAR_IMPORT.search(text)
        return None if star is None else star.group(0)

    def _notebook_place(self, path: str, notebook: _Notebook, pattern: _Words) -> tuple[int, str] | None:
        """Where a notebook's code cells may call a builder, read as one module.

        What IPython runs that is not Python (a magic or shell line, a cell
        under a cell magic) and a cell that does not parse are each a place
        when they spell a builder's name or a module on the way to one. A cell
        that spells neither is left out, and the rest are read together.
        """

        for number, line, raw in notebook.opaque:
            word = self._spells(raw, shell=True)
            if word is not None:
                return 1, f"runs a magic or shell command that spells {word!r} (code cell {number}, line {line})"
        code = self.notebook_code(path)
        if code is None:
            code = _notebook_code(notebook, path)
        for number, source in code.unparsed:
            word = self._spells(source)
            if word is not None:
                return 1, f"has a code cell that does not parse and spells {word!r} (code cell {number})"
        where = code.where
        if not (
            pattern.search(code.code) or _STAR_IMPORT.search(code.code) or _KERNEL_WORD.search(code.code) or not code.code.isascii()
        ):
            return None  # Spells no word: no string of it spells a builder's name either.
        tree = _parse_cell(code.code, path)
        if tree is None:
            # Each cell parses alone but not together: read as unparsed.
            return 1, "has code cells that do not parse together"
        scan = self._scan(path, tree, pattern)
        scan.notebook, scan.barriers = True, code.barriers
        place = scan.first()
        if place is None:
            return None
        cell, line = where[place[0] - 1] if 0 < place[0] <= len(where) else (0, place[0])
        return 1, f"{place[1]} (code cell {cell}, line {line})"


def _pieces(node: ast.Constant, parent: ast.AST | None, messages: dict[int, bool]) -> list[tuple[str, bool]]:
    """A string, and each piece of a name built at run time from it: ``(text, is a piece)``.

    A piece is an f-string's text, an operand of ``+`` or ``%``, or the text
    between a ``.format`` or ``%`` template's placeholders. A string with
    spaces in its text is a message, not a name (``f"backend.{key} is required"``):
    ``messages`` holds that of each f-string, once asked.
    """

    text = node.value
    if isinstance(parent, ast.JoinedStr):
        if id(parent) not in messages:
            messages[id(parent)] = any(
                isinstance(value, ast.Constant) and isinstance(value.value, str) and re.search(r"\s", value.value)
                for value in parent.values
            )
        return [(text, not messages[id(parent)])]
    if isinstance(parent, ast.Attribute) and parent.attr == "format" and parent.value is node:
        fields = _FORMAT_FIELD
    elif isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.Mod) and parent.left is node:
        fields = _PERCENT_FIELD
    else:
        return [(text, isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.Add | ast.Mod))]
    if re.search(r"\s", text):
        return [(text, False)]
    return [*((segment, True) for segment in fields.split(text) if segment), (text, True)]


#: Loaders whose first argument is the name of the module they load.
_NAME_LOADERS = frozenset({"import_module", "__import__", "run_module", "resolve_name", "locate"})
#: The literal start of a module name computed at run time that is whole package names.
_PACKAGE_START = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\.")


_SCOPES = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef


def _looked_up_key(node: ast.Constant, parent: ast.AST | None) -> bool:
    """Whether a string is a key something is looked up by: a subscript's, ``getattr``'s name, or the
    first argument of ``.get``, ``.pop`` or ``.setdefault``; not a key of a dict written out."""

    if isinstance(parent, ast.Subscript):
        return parent.slice is node
    if not isinstance(parent, ast.Call):
        return False
    func = parent.func
    if isinstance(func, ast.Name) and func.id == "getattr":
        return len(parent.args) > 1 and parent.args[1] is node
    return isinstance(func, ast.Attribute) and func.attr in {"get", "pop", "setdefault"} and bool(parent.args) and parent.args[0] is node
#: A module's suffixes an import may load (the uses search's ``_MODULE_SUFFIXES``).
_LINK_MODULE_SUFFIXES = (".py", ".pyw", ".pyc", ".pyd", ".so")


def _importable_link(link: str) -> bool:
    """Whether an import may name the link: a package name, or a module name with a module's suffix.
    The uses search's ``_importable``, which this module cannot import (that one imports it)."""

    name = PurePosixPath(link).name
    for suffix in _LINK_MODULE_SUFFIXES:
        if name.endswith(suffix):
            name = name[: -len(suffix)].split(".", 1)[0]
            break
    return name.isidentifier()


def _read_outside(scope: ast.AST) -> list[ast.AST]:
    """The parts of a function or class that are read in the scope around it."""

    parts = [*getattr(scope, "decorator_list", []), *getattr(scope, "bases", []), *getattr(scope, "keywords", [])]
    return [*parts, *(part for part in (getattr(scope, "args", None), getattr(scope, "returns", None)) if part is not None)]


def _parameters(scope: ast.AST) -> frozenset[str]:
    arguments = getattr(scope, "args", None)
    if not isinstance(arguments, ast.arguments):
        return frozenset()
    named = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
    return frozenset(argument.arg for argument in named if argument is not None)


def _otherwise_bound(scope: ast.AST) -> frozenset[str]:
    """The names a function or class imports or declares ``global`` or ``nonlocal``, and those it binds
    any other way that are not its parameters; nothing a function or class inside it binds."""

    chosen: set[str] = set()
    stored: set[str] = set()
    body = getattr(scope, "body", [])
    pending = list(body) if isinstance(body, list) else [body]
    while pending:  # Ends: each step replaces a node by those inside it.
        node = pending.pop()
        if isinstance(node, ast.Import | ast.ImportFrom):
            chosen.update(alias.asname or alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.Global | ast.Nonlocal):
            chosen.update(node.names)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            stored.add(node.id)
        else:
            # A function or class inside it, ``except … as e``, ``case {**rest}``.
            stored.update(name for name in (getattr(node, "name", None), getattr(node, "rest", None)) if isinstance(name, str))
            pending.extend(_read_outside(node) if isinstance(node, _SCOPES) else ast.iter_child_nodes(node))
    return frozenset(chosen | (stored - _parameters(scope)))


_COMPREHENSIONS = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
#: Builtins that run code, or read or write a namespace: a call of one may fill the kernel.
_NAMESPACE_BUILTINS = frozenset(
    {"exec", "eval", "globals", "vars", "locals", "setattr", "delattr", "__import__", "breakpoint", "getattr"}
)
#: What IPython's shell object reads or runs in the kernel: by a key (``user_ns``) or from a string.
_KERNEL_NAMESPACES = frozenset({"user_ns", "user_global_ns"})
_KERNEL_RUNNERS = frozenset(
    {
        "ev", "ex", "run_cell", "run_cell_async", "run_line_magic", "run_cell_magic", "magic", "run_code",
        "push", "system", "getoutput", "safe_execfile", "safe_run_module", "safe_execfile_ipy",
    }
)
#: How a Git LFS pointer starts: a file kept in LFS, whose content the blob does not hold.
_LFS_POINTER = "version https://git-lfs.github.com/spec/"
#: What of IPython's shell neither reads nor fills the kernel's namespace.
_SHELL_PARTS = frozenset({"config", "display_formatter", "set_next_input", "enable_matplotlib", "enable_gui"})
#: What a notebook names that holds the kernel's names, or the builtins a bare name falls back to.
_KERNEL_MODULES = {"__main__": "the kernel's namespace", "builtins": "which a bare name falls back to"}
#: Why a read of builtins by a builder's name is a place.
_BUILTINS_FILLED = "which code outside the repository may put in builtins"
#: The builtins that hand out the kernel's namespace, and IPython's shell.
_KERNEL_NAMES = frozenset({"globals", "vars", "locals", "get_ipython"})
#: A jupytext percent-format notebook kept as a ``.py`` file, and its magic and shell lines, commented out.
_PERCENT_CELL = re.compile(r"^# ?%%", re.MULTILINE)
_COMMENTED_MAGIC = re.compile(r"^[ \t]*#[ \t]*[%!]", re.MULTILINE)
#: What a notebook reads its kernel's namespace through: :meth:`_CallerScan._kernel_read`.
_KERNEL_WORD = re.compile(r"\b(?:globals|vars|locals|get_ipython|__main__|f_globals|f_locals)\b")


def _outside_parts(scope: ast.AST) -> list[ast.AST]:
    """What of a function, lambda or class runs where it is defined: decorators, bases, default values."""

    parts: list[ast.AST] = []
    for part in _read_outside(scope):
        if isinstance(part, ast.arguments):
            parts.extend([*part.defaults, *(value for value in part.kw_defaults if value is not None)])
            named = [*part.posonlyargs, *part.args, *part.kwonlyargs, part.vararg, part.kwarg]
            parts.extend(argument.annotation for argument in named if argument is not None and argument.annotation is not None)
        else:
            parts.append(part)
    return parts


def _comprehension_parts(node: ast.AST) -> list[ast.AST]:
    """A comprehension's parts but its own targets, which bind only inside it."""

    assert isinstance(node, _COMPREHENSIONS)
    parts: list[ast.AST] = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
    for generator in node.generators:
        parts.extend([generator.iter, *generator.ifs])
    return parts


def _comprehension_targets(node: ast.AST) -> frozenset[str]:
    assert isinstance(node, _COMPREHENSIONS)
    return frozenset(
        name.id for generator in node.generators for name in ast.walk(generator.target) if isinstance(name, ast.Name)
    )


def _function_names(scope: ast.AST) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """A function's or lambda's ``(locals, globals, nonlocals)`` under Python's rules.

    Local: a parameter, or a name it stores or deletes anywhere in its own body
    (an import, a def, a ``for``, ``with``, ``except`` or ``match`` capture, a
    walrus inside a comprehension in it), but a comprehension's own targets;
    less what it declares ``global`` or ``nonlocal``. Ends: each node of its
    own body is visited once; of a scope inside it, only what runs here.
    """

    stored: set[str] = set()
    declared_global: set[str] = set()
    declared_nonlocal: set[str] = set()
    body = getattr(scope, "body", [])
    pending: list[ast.AST] = list(body) if isinstance(body, list) else [body]
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Global):
            declared_global.update(node.names)
        elif isinstance(node, ast.Nonlocal):
            declared_nonlocal.update(node.names)
        stored.update(_binds(node))
        pending.extend(_same_scope(node))
    local = (_parameters(scope) | stored) - declared_global - declared_nonlocal
    return frozenset(local), frozenset(declared_global), frozenset(declared_nonlocal)


def _binds(node: ast.AST) -> list[str]:
    """The names ``node`` itself binds or deletes in the scope it runs in: a store, an import, a
    ``except``/``match`` capture, a def's or class's own name."""

    if isinstance(node, ast.Import | ast.ImportFrom):
        return [alias.asname or alias.name.split(".", 1)[0] for alias in node.names if alias.name != "*"]
    if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
        return [node.id]
    if isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
        return [node.name] if node.name else []
    if isinstance(node, ast.MatchMapping):
        return [node.rest] if node.rest else []
    if isinstance(node, _SCOPES) and not isinstance(node, ast.Lambda):
        return [node.name]
    return []


def _same_scope(node: ast.AST) -> list[ast.AST]:
    """What of ``node`` runs in the scope ``node`` is in: of a function, lambda or class, what is read
    where it is defined; of a comprehension, all but its own targets."""

    if isinstance(node, _SCOPES):
        return _outside_parts(node)
    if isinstance(node, _COMPREHENSIONS):
        return _comprehension_parts(node)
    return list(ast.iter_child_nodes(node))


def _runs_now(statement: ast.AST) -> Iterator[ast.AST]:
    """Every node of ``statement`` that runs when it does: not a function's or lambda's body."""

    pending: list[ast.AST] = [statement]
    while pending:  # Ends: each node is visited once.
        node = pending.pop()
        yield node
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            pending.extend(_outside_parts(node))
        else:
            pending.extend(ast.iter_child_nodes(node))


def _stores_now(statement: ast.AST, name: str) -> bool:
    """Whether ``statement`` binds or deletes ``name`` in its own scope when it runs."""

    pending: list[ast.AST] = [statement]
    while pending:  # Ends: each node is visited once.
        node = pending.pop()
        if name in _binds(node):
            return True
        pending.extend(_same_scope(node))
    return False


def _sure_binding(statement: ast.stmt, name: str) -> bool:
    """Whether ``statement``, run, always binds ``name``: an import, an undecorated def or class, or a
    plain assignment to it. Not a deletion, nor a loop, ``with``, ``except``, ``match`` or ``if``."""

    if isinstance(statement, ast.Import | ast.ImportFrom):
        return any((alias.asname or alias.name.split(".", 1)[0]) == name for alias in statement.names if alias.name != "*")
    if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return statement.name == name and not statement.decorator_list
    if isinstance(statement, ast.Assign):
        return any(
            isinstance(item, ast.Name) and item.id == name
            for target in statement.targets
            for item in ([target] if isinstance(target, ast.Name) else getattr(target, "elts", []))
        )
    if isinstance(statement, ast.AnnAssign):
        return statement.value is not None and isinstance(statement.target, ast.Name) and statement.target.id == name
    return False


class _CallerScan:
    """One file's first place that may call a builder (:class:`_CallerSearch`)."""

    def __init__(
        self,
        search: _CallerSearch,
        path: str,
        tree: ast.Module,
        *,
        pattern: _Words,
        reaching: set[str],
        tails: dict[str, set[str]],
    ) -> None:
        self.search = search
        self.path = path
        self.tree = tree
        self.words = pattern
        self.reaching = reaching
        self.tails = tails
        #: Names bound to ``pydoc``, whose ``locate`` loads by a dotted name.
        self.pydoc: set[str] = set()
        self.parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        #: ``bound name -> the builder name its import binds``.
        self.builders: dict[str, str] = {}
        #: ``bound name -> {(stem, relative, settled)}``, the modules that reach a
        #: builder it is bound to. Not settled, one only :meth:`_CallerSearch.above`
        #: matches: followed, but a caller only where what follows settles it.
        self.modules: dict[str, set[tuple[str, bool, bool]]] = {}
        #: Names bound to a module loader by import (``from importlib import
        #: import_module as load``), and to a machinery module.
        self.loaders: set[str] = set()
        self.machinery: set[str] = {"__builtins__"}
        self.sys_names: set[str] = set()
        self.sys_modules: set[str] = set()
        self.builtins_names: set[str] = {"__builtins__"}
        self.places: list[tuple[int, str]] = []
        #: Those of them that call a builder by name.
        self.calls: set[tuple[int, str]] = set()
        #: Asked of many nodes, and answered once: whether an f-string is a
        #: message, and whether a name is only read for other attributes.
        self.messages: dict[int, bool] = {}
        self.plain: dict[str, bool] | None = None
        self.bound: dict[int, tuple[frozenset[str], frozenset[str]]] = {}
        self.loggers: dict[str, str] | None = None
        #: A notebook's imports of a builder by name: :meth:`first`.
        self.handed: list[tuple[int, str]] = []
        #: A notebook runs in a kernel other code fills: :meth:`_free_load`. So
        #: does a jupytext notebook kept as a ``.py`` file (``# %%`` cells).
        self.notebook = path.lower().endswith(".ipynb") or _PERCENT_CELL.search(search._source(path)) is not None
        #: Lines before which what is not this Python may have filled the
        #: kernel: a magic or shell line, a cell that is not Python (``barriers``).
        self.barriers: list[int] = []
        self.names_of: dict[int, tuple[frozenset[str], frozenset[str], frozenset[str]]] = {}
        self.anywhere: frozenset[str] | None = None

    def first(self) -> tuple[int, str] | None:
        self._bind()
        for node in ast.walk(self.tree):
            self._node(node)
        # What a notebook imports, another that runs it (``%run``) or shares
        # its kernel may call.
        first = min(self.places or self.handed, default=None)
        if first in self.calls:
            self.search.calls.add(self.path)
        return first

    def _bind(self) -> None:
        search = self.search
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom):
                self._bind_from(node)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".", 1)[0]
                    if alias.name == "sys":
                        self.sys_names.add(alias.asname or "sys")
                    elif alias.name == "builtins":
                        self.builtins_names.add(alias.asname or "builtins")
                    elif alias.name == "pydoc":
                        self.pydoc.add(alias.asname or "pydoc")
                    if top in _CALLER_MACHINERY:
                        self.machinery.add(alias.asname or top)
                    bound, stem, settled = search.import_binding(alias)
                    if bound is not None:
                        self.modules.setdefault(bound, set()).add((stem, False, settled))
                        # ``import svc.builders`` binds ``svc``, and loads the module too.
                        full = alias.name.replace(".", "/")
                        self._hand_on(node, f"imports {alias.name}", {(stem, False, settled), (full, False, settled)})

    def _bind_machinery(self, node: ast.ImportFrom) -> None:
        """A loader under another name loads as the loader does; a name from the machinery is one too."""

        if not node.level and node.module == "sys":
            self.sys_modules.update(alias.asname or alias.name for alias in node.names if alias.name == "modules")
        for alias in node.names:
            if alias.name in _MODULE_LOADERS or (node.module == "pydoc" and alias.name == "locate"):
                self.loaders.add(alias.asname or alias.name)
            elif not node.level and (node.module or "").split(".", 1)[0] in _CALLER_MACHINERY:
                self.machinery.add(alias.asname or alias.name)

    def _bind_from(self, node: ast.ImportFrom) -> None:
        search = self.search
        stem, relative = search.from_stem(self.path, node)
        self._bind_machinery(node)
        for alias in node.names:
            if alias.name == "*":
                if search.reaches(stem, relative):
                    self._place(node, f"imports * from {'.' * node.level}{node.module or ''}")
                continue
            bound = alias.asname or alias.name
            imported = f"imports {alias.name} from {'.' * node.level}{node.module or ''}"
            if search.carries(stem, relative, alias.name):
                self.builders[bound] = alias.name
                self._hand_on(node, imported)
            if search.lazily(stem, relative, alias.name):
                self._place(node, imported)
            modules = self._steps(stem, relative, alias.name)
            if modules:
                self.modules.setdefault(bound, set()).update(modules)
                self._hand_on(node, imported, modules)

    def _hand_on(self, node: ast.AST, text: str, modules: set[tuple[str, bool, bool]] | None = None) -> None:
        """A notebook's import of a builder by name, or of a module that binds one or a module on the
        way to one: another notebook that runs it (``%run ./setup.ipynb``) or shares its kernel may
        call the builder through it, so it is a place when the notebook has none of its own
        (:meth:`first`). A package above a builder's module is not: what follows it is read where
        it is used (``svc.builders.build``)."""

        if not self.path.lower().endswith(".ipynb"):
            return
        if modules is None or any(settled and self.search.targets(stem, relative) for stem, relative, settled in modules):
            self.handed.append((getattr(node, "lineno", 1), text))

    def _place(self, node: ast.AST, text: str, *, read: ast.AST | None = None) -> None:
        """Record a place; ``read``, the expression that reads a builder there, makes it a call when it is called."""

        place = getattr(node, "lineno", 1), text
        self.places.append(place)
        parent = self.parents.get(id(read))
        if isinstance(parent, ast.Call) and parent.func is read:
            self.calls.add(place)

    def _node(self, node: ast.AST) -> None:
        parent = self.parents.get(id(node))
        self._kernel_held(node, parent)
        self._builtins_read(node, parent)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            self._name(node, parent)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            self._attribute(node, parent)
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in self.builtins_names:
            self._place(node, "may run code from a string (a built-in looked up by name)")
        elif isinstance(node, ast.ImportFrom) and node.module == "builtins" and not node.level:
            if any(alias.name in {"exec", "eval", "*"} for alias in node.names):
                self._place(node, "may run code from a string (imported from builtins)")
        elif isinstance(node, ast.Call):
            self._call(node)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and not isinstance(parent, ast.Expr):
            self._string(node, parent)

    def _string(self, node: ast.Constant, parent: ast.AST | None) -> None:
        """A string that may name a builder for code to load or call: a bare string statement (a
        docstring) is never run."""

        if self._names_logger(node, parent):
            return
        # Any string that spells a module reaching a builder, whatever reads it.
        spelled = next(
            (
                found
                for text, piece in _pieces(node, parent, self.messages)
                if (found := self.search.spelled_module(text, piece=piece)) is not None
            ),
            None,
        )
        if spelled is not None:
            self._place(node, f"names {spelled[1]!r} in a string")
        elif self.notebook:
            # In a notebook, any string that spells a builder's name, whatever reads it: a key of the
            # kernel's namespace or code run in it, however the shell is reached (#1148 review round 11).
            word = self.search.spells_builder(node.value, key=_looked_up_key(node, parent))
            if word is not None:
                self._place(node, f"spells {word!r} in a string, which may name it in the kernel")

    def _names_logger(self, node: ast.Constant, parent: ast.AST | None) -> bool:
        """``logging.getLogger("svc.default_agent")`` of the standard library: a logger's name loads nothing."""

        if not (isinstance(parent, ast.Call) and parent.args == [node] and not parent.keywords):
            return False
        func = parent.func
        if isinstance(func, ast.Attribute) and func.attr == "getLogger" and isinstance(func.value, ast.Name):
            return func.value.id in self._logging("logging")
        return isinstance(func, ast.Name) and func.id in self._logging("logging.getLogger")

    def _logging(self, imported: str) -> frozenset[str]:
        """The names every binding of which in the file imports ``imported`` from the standard library."""

        if self.loggers is None:
            bound: dict[str, set[str]] = {}
            for node in ast.walk(self.tree):
                for name, by in _bindings_of(node, self.parents):
                    bound.setdefault(name, set()).add(_imported_name(by, self.parents.get(id(by))))
                if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names):
                    bound.setdefault("*", set()).add("")
            # A star import, or a module of the repository's, may be what the name is.
            own = "*" in bound or "logging" in self.search.index.local_roots
            self.loggers = {} if own else {name: next(iter(by)) for name, by in bound.items() if len(by) == 1}
        return frozenset(name for name, by in self.loggers.items() if by == imported)

    def _attribute(self, node: ast.Attribute, parent: ast.AST | None) -> None:
        receiver = node.value.id if isinstance(node.value, ast.Name) else None
        if receiver in self.sys_names and node.attr == "modules":
            self._module_table(node, parent)
        if receiver in self.builtins_names and node.attr in {"exec", "eval"}:
            self._place(node, f"may run code from a string ({node.attr})")
        if node.attr in _INTROSPECTION_ATTRIBUTES:
            self._place(node, f"reads {node.attr}")
        if node.attr in _MODULE_LOADERS and not (isinstance(parent, ast.Call) and parent.func is node):
            self._place(node, f"holds the module loader {node.attr} as a value")
        if receiver in self.machinery and node.attr in _NAMESPACE_DUNDERS:
            self._place(node, f"reads {receiver}.{node.attr}")
        if isinstance(node.value, ast.Attribute) and node.attr in self.tails.get(node.value.attr, ()):
            # ``<anything>.builders.build``: the builder through its module,
            # however the module was reached (``locate("svc").builders.build``).
            self._place(node, f"uses {node.value.attr}.{node.attr}", read=node)

    def _name(self, node: ast.Name, parent: ast.AST | None) -> None:
        if (node.id in self.builders or node.id in self.modules) and not self._is_parameter(node):
            self._imported(node, parent)
        elif self.notebook:
            self._free_load(node, parent)
        if node.id in {"exec", "eval"} and not self._literal_code(node, parent):
            self._place(node, f"may run code from a string ({node.id})")
        if node.id in self.sys_modules:
            self._module_table(node, parent)
        if node.id in {"globals", "vars", "locals"} and isinstance(parent, ast.Call) and self._own_namespace_reaches():
            self._place(node, f"reads its own namespace ({node.id}), which may hold a builder")
        if node.id in self.loaders and not (isinstance(parent, ast.Call) and parent.func is node):
            self._place(node, f"holds the module loader {node.id} as a value")
        if node.id in {"vars", "dir"} and isinstance(parent, ast.Call) and parent.args:
            target = parent.args[0]
            if isinstance(target, ast.Name) and target.id in self.machinery:
                self._place(node, f"reads {node.id}({target.id})")

    def _free_load(self, node: ast.Name, parent: ast.AST | None) -> None:
        """In a notebook, a load of a builder's name or of a word of a module on the way to one
        (``build``, ``builders``), or of a builder's name as an attribute (``b.build``), unless
        the notebook surely gives the name its value there (:meth:`_bound_here`): what the kernel
        holds may come from elsewhere (``%run`` of any file, a startup file, ``%store -r``). A
        builtin is not such a load (#1148 review rounds 8 and 9)."""

        attribute = parent.attr if isinstance(parent, ast.Attribute) and parent.value is node else None
        words = self.search.words(dynamic=False).plain
        if not (node.id in words or attribute in self.search.held) or node.id in _BUILTIN_NAMES:
            return
        if self._bound_here(node):
            return
        spelled = node.id if node.id in words else f"{node.id}.{attribute}"
        self._place(
            node, f"uses {spelled}, which nothing in the notebook surely binds before it", read=node if node.id in words else parent
        )

    def _bound_here(self, name: ast.Name) -> bool:
        """Whether the notebook surely gives ``name`` its value at this load. Only:

        - in a function, lambda or comprehension, a binding in the load's own
          scope under Python's rules: a parameter or a local store, a
          comprehension's target inside it, or a ``nonlocal`` name, or one an
          enclosing function binds. A class body's names are not seen from
          the functions, lambdas and comprehensions inside it. A function's
          load of a module name runs when it is called, after anything else
          may have filled the kernel, so it is never sure;
        - at the notebook's top level (or in a class body, as it runs), an
          unconditional import, undecorated def or class, or plain assignment,
          in a statement before the load's, after which nothing may fill the
          kernel (:meth:`_surely_bound`).

        Not a deletion, a later or conditional binding, nor a loop, ``with``,
        ``except`` or ``match`` capture.
        """

        on_path = {id(name)}
        child: ast.AST = name
        scope = self.parents.get(id(name))
        deferred = False  # Passed a function, lambda or generator: runs later.
        nested = False  # Passed a function, lambda or comprehension: a class body's names are not seen.
        while scope is not None and not isinstance(scope, ast.Module):  # Ends: each step climbs to the one parent.
            on_path.add(id(scope))
            said, later = self._said_by(scope, child, name, on_path, hidden=deferred or nested)
            if said is not None:
                return said
            if later is not None:
                deferred, nested = deferred or later, True
            child, scope = scope, self.parents.get(id(scope))
        return scope is not None and not deferred and self._surely_bound(scope.body, child, name)

    def _said_by(
        self, scope: ast.AST, child: ast.AST, name: ast.Name, on_path: set[int], *, hidden: bool
    ) -> tuple[bool | None, bool | None]:
        """What one scope around a load says of it: ``(sure or not, if it decides; whether the load
        runs later, if the load is in a scope of its own there that a class body's names are not
        seen from)``. ``hidden``: the load is in such a scope already."""

        if isinstance(scope, _COMPREHENSIONS):
            if id(scope.generators[0].iter) in on_path:
                return None, None  # The first iterable is read in the scope around.
            return (True if name.id in _comprehension_targets(scope) else None), isinstance(scope, ast.GeneratorExp)
        if not isinstance(scope, _SCOPES) or any(child is part for part in _read_outside(scope)):
            return None, None
        if isinstance(scope, ast.ClassDef):
            return (True if not hidden and self._surely_bound(scope.body, child, name) else None), None
        return self._function_says(scope, name)

    def _function_says(self, scope: ast.AST, name: ast.Name) -> tuple[bool | None, bool | None]:
        """A function's or lambda's word on a load in it: sure where it binds the name or takes it from
        an enclosing function (``nonlocal``), not where it declares it ``global``; else a load of an
        enclosing scope's name that runs when it is called."""

        if id(scope) not in self.names_of:
            self.names_of[id(scope)] = _function_names(scope)
        local, declared_global, declared_nonlocal = self.names_of[id(scope)]
        if name.id in local or name.id in declared_nonlocal:
            return True, None
        return (False, None) if name.id in declared_global else (None, True)

    def _surely_bound(self, body: list[ast.stmt], statement: ast.AST, name: ast.Name) -> bool:
        """Whether the last statement of ``body`` before ``statement`` that binds or deletes ``name``
        surely binds it, and nothing between it and the load may fill the kernel: no call but of a
        builtin that touches no namespace, no star import, no magic or shell line, no cell that is
        not this Python."""

        index = next((number for number, item in enumerate(body) if item is statement), None)
        if index is None:
            return False
        for earlier in range(index - 1, -1, -1):  # Ends: each statement before the load's once.
            if not _stores_now(body[earlier], name.id):
                continue
            if not _sure_binding(body[earlier], name.id):
                return False
            between = [node for item in body[earlier + 1 : index] for node in _runs_now(item)]
            if any(self._may_fill(node) for node in [*between, *self._runs_before(statement, name)]):
                return False
            end = body[earlier].end_lineno or body[earlier].lineno
            return not any(end < line <= name.lineno for line in self.barriers)
        return False

    def _runs_before(self, statement: ast.AST, name: ast.Name) -> list[ast.AST]:
        """What of the load's own statement may run before it: all of it but the calls the load is
        in, and the arguments of a call whose callee holds it."""

        around = set()
        node: ast.AST | None = name
        while node is not None and node is not statement:  # Ends: each step climbs to the one parent.
            parent = self.parents.get(id(node))
            if isinstance(parent, ast.Call):
                around.add(id(parent))
                if parent.func is node:
                    around.update(id(item) for argument in [*parent.args, *parent.keywords] for item in ast.walk(argument))
            node = parent
        return [node for node in _runs_now(statement) if id(node) not in around]

    def _may_fill(self, node: ast.AST) -> bool:
        """A node that may fill the kernel: a call but of a builtin that touches no namespace, a star
        import or an import of a module outside the standard library, which runs its code, and a
        decorator or a class's base or keyword, which Python calls."""

        if isinstance(node, ast.Import | ast.ImportFrom):
            modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            return (
                (isinstance(node, ast.ImportFrom) and (node.level > 0 or any(alias.name == "*" for alias in node.names)))
                or any(module.split(".", 1)[0] not in sys.stdlib_module_names for module in modules)
            )
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            return bool(node.decorator_list) or bool(getattr(node, "bases", None)) or bool(getattr(node, "keywords", None))
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        return not (
            isinstance(func, ast.Name)
            and func.id in _BUILTIN_NAMES
            and func.id not in _NAMESPACE_BUILTINS
            and func.id not in self._bound_anywhere()
        )

    def _bound_anywhere(self) -> frozenset[str]:
        """Every name the file binds anywhere: a builtin's name among them is no longer the builtin."""

        if self.anywhere is None:
            self.anywhere = frozenset(bound for item in ast.walk(self.tree) for bound, _ in _bindings_of(item, self.parents))
        return self.anywhere

    def _kernel_read(self, node: ast.Call) -> None:
        """In a notebook, a read of the kernel's namespace by a key, or code run in it from a string:
        ``globals()``, ``vars()`` and ``locals()``, and IPython's ``user_ns``, ``ev``, ``ex``,
        ``run_cell``, ``run_line_magic`` and the rest. A place unless every key or string is a
        literal that spells none of the search's words, as a magic line must not."""

        func = node.func
        if not isinstance(func, ast.Name):
            return
        parent = self.parents.get(id(node))
        if func.id in {"globals", "locals"} or (func.id == "vars" and not node.args):
            if func.id not in self._bound_anywhere() and not self._literal_key(node, parent):
                self._place(node, f"reads the kernel's namespace ({func.id}()) by a name that may be a builder's")
            return
        if func.id != "get_ipython":
            return
        attribute = parent.attr if isinstance(parent, ast.Attribute) and parent.value is node else None
        if attribute in _KERNEL_NAMESPACES:
            if not self._literal_key(parent, self.parents.get(id(parent))):
                self._place(node, f"reads the kernel's namespace (get_ipython().{attribute}) by a name that may be a builder's")
        elif attribute in _KERNEL_RUNNERS:
            call = self.parents.get(id(parent))
            values = [*call.args, *(keyword.value for keyword in call.keywords)] if isinstance(call, ast.Call) else [None]
            if not all(self._plain_text(value) for value in values):
                self._place(node, f"runs code in the kernel (get_ipython().{attribute}) from a string that may call a builder")
        elif attribute not in _SHELL_PARTS:
            self._place(node, "holds the kernel's shell (get_ipython()), which may read or fill its namespace")

    def _kernel_held(self, node: ast.AST, parent: ast.AST | None) -> None:
        """In a notebook, the kernel's namespace held other ways: ``globals``, ``vars``, ``locals`` or
        ``get_ipython`` as a value, the module ``__main__`` (imported, or named to ``sys.modules``
        or a loader), and a frame's globals (``sys._getframe().f_globals``)."""

        if not self.notebook:
            return
        if isinstance(node, ast.Name):
            called = isinstance(parent, ast.Call) and parent.func is node
            if node.id in _KERNEL_NAMES and not called and node.id not in self._bound_anywhere():
                self._place(node, f"holds {node.id} as a value, which may read the kernel's namespace")
        elif isinstance(node, ast.Attribute) and node.attr in {"f_globals", "f_locals"}:
            self._place(node, f"reads a frame's namespace ({node.attr}), which may be the kernel's")
        elif isinstance(node, ast.Import | ast.ImportFrom):
            modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            if "__main__" in modules and not (isinstance(node, ast.ImportFrom) and node.level):
                self._place(node, "imports __main__, the kernel's namespace")
        elif isinstance(node, ast.Constant) and node.value in _KERNEL_MODULES and not isinstance(parent, ast.Compare):
            self._place(node, f"names {node.value}, {_KERNEL_MODULES[node.value]}")

    def _builtins_read(self, node: ast.AST, parent: ast.AST | None) -> None:
        """A read of builtins by a name that may be a builder's: what a bare name falls back to,
        which code outside the repository may fill (``builtins.build = …`` in a site or startup
        file): ``builtins.build``, ``getattr(builtins, "build")``, ``from builtins import build``.
        In a notebook, builtins held as a value too, which any name may then be read from
        (#1148 review round 10). A computed name, ``vars(builtins)`` and ``builtins.__dict__``
        are places of the machinery rules."""

        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in self.builtins_names:
            if isinstance(node.ctx, ast.Load) and self._builder_word(node.attr):
                self._place(node, f"reads {node.value.id}.{node.attr}, {_BUILTINS_FILLED}", read=node)
        elif isinstance(node, ast.ImportFrom) and node.module == "builtins" and not node.level:
            named = next((alias.name for alias in node.names if self._builder_word(alias.name)), None)
            if named is not None:
                self._place(node, f"imports {named} from builtins, {_BUILTINS_FILLED}")
        elif isinstance(node, ast.Call) and self._builtins_lookup(node) is not None:
            key = node.args[1]
            if isinstance(key, ast.Constant) and isinstance(key.value, str) and self._builder_word(key.value):
                self._place(node, f"looks up {key.value!r} on {self._builtins_lookup(node)}, {_BUILTINS_FILLED}", read=node)
        elif self.notebook and isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in self.builtins_names:
            if not self._builtins_read_here(node, parent):
                self._place(node, f"holds {node.id} as a value, which any name may be read from")

    def _builder_word(self, name: str) -> bool:
        return name in self.search.words(dynamic=False).plain

    def _builtins_lookup(self, call: ast.Call) -> str | None:
        """The builtins name ``getattr(builtins, key)`` looks a key up on, or None."""

        func, first = call.func, call.args[0] if len(call.args) >= 2 else None
        if isinstance(func, ast.Name) and func.id == "getattr" and isinstance(first, ast.Name):
            return first.id if first.id in self.builtins_names else None
        return None

    def _builtins_read_here(self, name: ast.Name, parent: ast.AST | None) -> bool:
        """Whether builtins is read where it is named: an attribute or a key of it, or the first
        argument of ``getattr``, ``hasattr``, ``vars`` or ``dir``, each a rule of its own."""

        if isinstance(parent, ast.Attribute | ast.Subscript) and parent.value is name:
            return True
        return (
            isinstance(parent, ast.Call)
            and isinstance(parent.func, ast.Name)
            and parent.func.id in {"getattr", "hasattr", "vars", "dir"}
            and bool(parent.args)
            and parent.args[0] is name
        )

    def _literal_key(self, namespace: ast.AST, parent: ast.AST | None) -> bool:
        """Whether a namespace is only looked up, tested or read by a literal key that spells none of
        the search's words: ``ns['x']``, ``ns.get('x')``, ``'x' in ns``."""

        if isinstance(parent, ast.Subscript) and parent.value is namespace:
            return self._plain_text(parent.slice)
        if isinstance(parent, ast.Compare) and namespace in parent.comparators:
            return True
        call = self.parents.get(id(parent)) if parent is not None else None
        if (
            isinstance(parent, ast.Attribute)
            and parent.value is namespace
            and parent.attr in {"get", "pop", "setdefault", "__getitem__", "__contains__"}
            and isinstance(call, ast.Call)
            and call.func is parent
        ):
            return bool(call.args) and self._plain_text(call.args[0])
        return False

    def _plain_text(self, value: ast.AST | None) -> bool:
        """A literal string that spells none of the search's words, read as a magic line is."""

        return isinstance(value, ast.Constant) and isinstance(value.value, str) and self.search._spells(value.value, shell=True) is None

    def _imported(self, node: ast.Name, parent: ast.AST | None) -> None:
        """A use of a builder, or of a module on the way to one, that the file imports."""

        if node.id in self.builders:
            called = isinstance(parent, ast.Call) and parent.func is node
            self._place(node, f"{'calls' if called else 'uses'} {self.builders[node.id]}", read=node)
        if node.id in self.modules:
            self._chain(node)

    def _is_parameter(self, name: ast.Name) -> bool:
        """Whether ``name`` is a parameter of a function it is read in, so not what the file imports under it.

        Only a parameter: not where a function it is read in imports the name,
        declares it ``global`` or ``nonlocal``, or assigns it without its being
        a parameter. A default value, an annotation and a decorator are read
        outside the function.
        """

        child: ast.AST = name
        scope = self.parents.get(id(name))
        in_function = False
        while scope is not None:  # Ends: each step climbs to the node's one parent.
            if isinstance(scope, _SCOPES) and not any(child is part for part in _read_outside(scope)):
                # A function reads no name of a class it is defined in.
                if not (in_function and isinstance(scope, ast.ClassDef)):
                    parameters, others = self._bound_in(scope)
                    if name.id in others or name.id in parameters:
                        return name.id not in others
                in_function = in_function or not isinstance(scope, ast.ClassDef)
            child, scope = scope, self.parents.get(id(scope))
        return False

    def _bound_in(self, scope: ast.AST) -> tuple[frozenset[str], frozenset[str]]:
        """A function's parameters, and each name it binds any other way; a class has none of the first."""

        if id(scope) not in self.bound:
            self.bound[id(scope)] = _parameters(scope), _otherwise_bound(scope)
        return self.bound[id(scope)]

    def _own_namespace_reaches(self) -> bool:
        """Whether this module binds a builder, or a module on the way to one."""

        return bool(self.builders) or any(settled for modules in self.modules.values() for *_, settled in modules)

    def _call(self, node: ast.Call) -> None:
        if self.notebook:
            self._kernel_read(node)
        func = node.func
        spelled = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
        if spelled == "getattr" and len(node.args) >= 2:
            self._getattr(node, node.args[0], node.args[1])
        if spelled in _INTROSPECTION_CALLS:
            self._place(node, f"calls {spelled}")
        located = (
            spelled == "locate" and isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name) and func.value.id in self.pydoc
        )
        if spelled not in _MODULE_LOADERS and not located and not (isinstance(func, ast.Name) and func.id in self.loaders):
            return
        values = [*node.args, *(keyword.value for keyword in node.keywords)]
        texts = [value.value for value in values if isinstance(value, ast.Constant) and isinstance(value.value, str)]
        if node.args and len(texts) == len(values):
            named = next((text for text in texts if self.search.names_module(text)), None)
            if named is not None:
                self._place(node, f"loads {named!r}")
        elif not self._plain_use(node) and not self._rules_out(node, spelled):
            self._place(node, f"loads a module it names at run time ({spelled})")

    def _rules_out(self, node: ast.Call, spelled: str | None) -> bool:
        """Whether a module name computed at run time starts with a package of the repository's own
        that holds no builder's module and no module on the way to one: ``import_module(f"plug.{name}")``.

        Only a loader whose first argument is the module's name, and only a
        start that is whole package names and a dot. A first name that is no
        top-level name of the repository may be a prefix it is installed under
        (``mypkg.``), so it rules nothing out; nor does a package that holds a
        ``.pyw`` file, which an import may load and the search reads only as a
        script. A test-named module is not searched, so one that reaches a
        builder (``plug/test_x.py``) does not keep the load: the answer's
        assumption on test code states it.
        """

        if spelled not in _NAME_LOADERS or not node.args:
            return False
        start = literal_start(node.args[0])
        if start is None or not _PACKAGE_START.fullmatch(start):
            return False
        stem = start[:-1].replace(".", "/")
        return (
            stem.split("/", 1)[0] in self.search.top_names
            and not self.search.reaches(stem, False)
            and stem not in self.search.windowed_runs()
        )

    def _getattr(self, node: ast.Call, receiver: ast.expr, attribute: ast.expr) -> None:
        """``getattr`` of a frame's globals, or of a machinery module's loader or of a name it computes."""

        literal = attribute.value if isinstance(attribute, ast.Constant) and isinstance(attribute.value, str) else None
        if literal in _INTROSPECTION_ATTRIBUTES:
            self._place(node, f"reads {literal}")
        if isinstance(receiver, ast.Name) and receiver.id in self.machinery | self.builtins_names:
            if literal is None or literal in _REACHING_ATTRIBUTES:
                self._place(node, f"looks up {_short(attribute)} on {receiver.id}")

    def _chain(self, name: ast.Name) -> None:
        """Follow a module that reaches a builder through its attributes; place where it does."""

        modules = self.modules[name.id]
        current: ast.expr = name
        spelled = [name.id]
        while modules:  # Ends: each step climbs to the node's one parent. None: another name, which is no builder.
            parent = self.parents.get(id(current))
            if not (isinstance(parent, ast.Attribute) and parent.value is current):
                if any(settled or self._looked_up_on(parent, current, stem, relative) for stem, relative, settled in modules):
                    self._place(name, f"uses {'.'.join(spelled)} as a value")
                return
            attr = parent.attr
            spelled.append(attr)
            if attr in _NAMESPACE_DUNDERS or any(
                self.search.carries(stem, relative, attr) or self.search.lazily(stem, relative, attr)
                for stem, relative, _ in modules
            ):
                self._place(name, f"uses {'.'.join(spelled)}", read=parent)
                return
            modules = set().union(*(self._steps(stem, relative, attr) for stem, relative, _ in modules))
            current = parent

    def _steps(self, stem: str, relative: bool, attr: str) -> set[tuple[str, bool, bool]]:
        """The modules ``attr`` of module ``stem`` may be, of those that reach a builder, and whether each is settled."""

        found = {(*module, True) for module in self.search.refs(stem, relative, attr)}
        joined = _join(stem, attr)
        if not relative:
            joined = self.search.ending(joined)
        if self.search.reaches(joined, relative):
            found.add((joined, relative, True))
        elif not relative and self.search.above(joined):
            found.add((joined, relative, False))
        return found

    def _looked_up_on(self, parent: ast.AST | None, node: ast.expr, stem: str, relative: bool) -> bool:
        """Whether ``getattr(node, …)`` may look up a module on the way to a builder: by a name it
        computes, or by one that reaches a builder."""

        if not (isinstance(parent, ast.Call) and parent.args[:1] == [node] and len(parent.args) >= 2):
            return False
        func = parent.func
        if (func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None) != "getattr":
            return False
        attribute = parent.args[1]
        if not (isinstance(attribute, ast.Constant) and isinstance(attribute.value, str)):
            return True
        return any(settled for *_, settled in self._steps(stem, relative, attribute.value))

    def _module_table(self, node: ast.expr, parent: ast.AST | None) -> None:
        """A read of ``sys.modules``: a place unless by a literal name of other code, or a membership test."""

        if isinstance(parent, ast.Subscript) and parent.value is node:
            if isinstance(parent.ctx, ast.Load):
                self._looked_up(parent, parent.slice)
            return  # A store or a delete is the rebinding search's.
        if isinstance(parent, ast.Compare) and node in parent.comparators:
            return  # ``name in sys.modules``.
        call = self.parents.get(id(parent)) if parent is not None else None
        if (
            isinstance(parent, ast.Attribute)
            and parent.value is node
            and parent.attr in {"get", "pop", "setdefault"}
            and isinstance(call, ast.Call)
            and call.func is parent
        ):
            self._looked_up(call, call.args[0] if call.args else None)
            return
        self._place(node, "reads sys.modules")

    def _looked_up(self, lookup: ast.expr, key: ast.expr | None) -> None:
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            if self.search.names_module(key.value):
                self._place(lookup, f"looks up {key.value!r} in sys.modules")
        elif isinstance(key, ast.Name) and key.id == "__name__":
            # This module itself: its own namespace, as ``globals()`` is.
            if self._own_namespace_reaches() and not self._plain_use(lookup):
                self._place(lookup, "reads its own namespace (sys.modules[__name__]), which may hold a builder")
        elif not self._plain_use(lookup):
            self._place(lookup, "looks a module up in sys.modules by a name it computes")

    def _literal_code(self, node: ast.Name, parent: ast.AST | None) -> bool:
        """``exec("…")`` or ``eval("…")`` of a literal that spells nothing that reaches a builder."""

        if not (isinstance(parent, ast.Call) and parent.func is node and parent.args and not parent.keywords):
            return False
        code = parent.args[0]
        if not (isinstance(code, ast.Constant) and isinstance(code.value, str)):
            return False
        return self.words.search(code.value) is None and _STAR_IMPORT.search(code.value) is None

    def _plain_use(self, node: ast.expr) -> bool:
        """A loaded module is discarded, or only read for attributes that reach no builder."""

        parent = self.parents.get(id(node))
        if isinstance(parent, ast.Expr):
            return True
        if isinstance(parent, ast.Attribute) and parent.value is node:
            return self._plain_attributes(parent)
        if not (isinstance(parent, ast.Assign | ast.AnnAssign) and parent.value is node):
            return False
        targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
        return all(isinstance(target, ast.Name) and self._plain_name(target.id) for target in targets)

    def _plain_name(self, name: str) -> bool:
        """Every use of ``name`` in the file only reads attributes that reach no builder."""

        if self.plain is None:
            self.plain = {}
            for use in ast.walk(self.tree):
                if isinstance(use, ast.Name) and isinstance(use.ctx, ast.Load):
                    holder = self.parents.get(id(use))
                    read = isinstance(holder, ast.Attribute) and holder.value is use and self._plain_attributes(holder)
                    self.plain[use.id] = read and self.plain.get(use.id, True)
        return self.plain.get(name, True)

    def _plain_attributes(self, attribute: ast.Attribute) -> bool:
        """Every attribute of the chain that starts at ``attribute`` reaches no builder."""

        current: ast.AST = attribute
        while isinstance(current, ast.Attribute):
            if current.attr in self.reaching:
                return False
            parent = self.parents.get(id(current))
            if not (isinstance(parent, ast.Attribute) and parent.value is current):
                return True
            current = parent
        return True
