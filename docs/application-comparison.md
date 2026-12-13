# Application comparison without prior setup

**Availability:** new in 1.2.0, and in the newest published release, 1.3.0; see the
[CHANGELOG entry](../CHANGELOG.md#application-comparison-without-prior-setup).
An older install has no `--application`: `pipx upgrade agents-shipgate`.

For an OpenAI Agents SDK or Google ADK application, compare committed PR refs:

```bash
agents-shipgate diff --application --workspace /path/to/repository \
  --base BASE_SHA --head HEAD_SHA --scope backend
```

No `init`, manifest, saved baseline or authored declaration is required. The
command writes no files in the subject repository and runs no application code.
Fetch the refs first; the command never fetches. Without `--scope` the scope
is derived from the change (below); `--scope .` selects the repository root.
`--head` defaults to committed `HEAD`, excluding dirty edits.
The base is the requested base ref's merge base with the selected head.

The result identifies each observed agent object and its added, removed or
changed tool bindings. It shows before/after signatures, binding and function
locations, and implementation digests. Existing reader observations supply the
binding edges; unrelated tool definitions are not agent capabilities. A missing
deployment-root selection does not hide known per-agent edges.

```text
ADDED  synthesizer_agent → python_exec
  before: no observed binding
  after: python_exec(code, dataset_json) -> str at backend/app/agents/synthesizer.py:38
```

A reviewer can inspect the new callable and decide whether that agent should
receive it. A body change is a request to review the implementation; it does not
establish widening, narrowing, business impact or runtime behavior.

## Findings first

The text opens with one **finding per changed agent**, then the rows. A finding
names the tools the change added (`+`), removed (`-`) or changed (`~`); a
leading `?` marks a candidate the comparison could not establish. Its first line
stands alone. For [jpka/attest#3](https://github.com/jpka/attest/pull/3), whose two
additions are stated once the repository search answers the reader's stops, each
with a caveat: its package's `__getattr__` gives back the agent's module, which
may take the agent anywhere (#1147, part 2):

```text
Findings: 1 changed agent, 2 rows (2 added; 2 of them stated with caveats); effect evidence 2 write (provisional: unknown effect).
attest_orchestrator [partial]: +recall_firm_memory, +remember_firm_finding (reach: none established; not read beyond __init__.py:17; 2 caveats below)
  +recall_firm_memory: no outbound call or library effect established; first unread: agents/attest_orchestrator/memory_bank.py:531 calls MemoryBank.from_env ('MemoryBank' in memory_bank.py:233 is a class, not a function definition), which is not read (and 1 more)
```

and for [MIS_TALENT#7](https://github.com/Tiendat2703/MIS_TALENT/pull/7), where
the two changes read on both sides are stated with their caveat (#1147) and the
addition names the database read it brings:

```text
Finance_Agent_Preflight [partial]: +load_service_catalog, ~load_and_validate (new reach: database read; not read beyond app/service/approval.py:428; 1 caveat below)
  +load_service_catalog: reaches database read SELECT (postgresql, psycopg2 cursor.execute) at app/database/repository.py:80 [host aws-0-ap-southeast-1.pooler.supabase.com, env SUPABASE_DB_HOST; credential env SUPABASE_DB_PASSWORD, env SUPABASE_PASSWORD → keyword password]; first unread: app/tools/FinanceAgent/tools.py:56 calls asyncio.to_thread, which is not read (and 9 more)
```

The committed goldens in
[`benchmark/application-q2/goldens/`](../benchmark/application-q2/goldens/)
hold the whole text of six real answers, among them these two and the 234-row
[O.R.I.O.N#126](https://github.com/VidulaWickramasinghe/O.R.I.O.N/pull/126),
which reads in 27 lines.

What a finding states, and from where:

- **Capability.** What the tool's code reaches (#872, #913) and what an object
  tool is (#910): the outbound call or library effect, its host, the
  credentials it sends by name, and the parameters the model controls. For a
  changed tool only a difference is new reach (`now also reaches`); the same
  call sending something new is `changed reach`; a reach the change left alone
  is `still reaches`.
- **The first unresolved hop.** A finding is `partial`, never `compared`, when
  any of its tools has a reach the reader stopped short of, a binding it could
  not establish or an agent whose binding graph is incomplete. It names the
  first place reading stopped (`not read beyond …`) and, per tool, how many
  more there are. `comparison_status` is unchanged and still speaks of
  bindings only, so a `compared` answer can carry a `partial` finding.
- **Candidate details.** A finding with more than four candidates lists up to
  four candidate changes. A finding with four candidates and bindings in
  `read_same` also shows candidate details. Changed reach comes first, followed
  by additions and removals, then other specific differences. Additional
  candidates are counted with a pointer to `--json summary.findings`. A large
  finding with established rows also points to the candidate details in JSON.
- **Effect evidence** is counted once for the whole answer instead of repeated
  per row.
- **Shared causes.** `not_established` rows with the same reason are one line
  with a count, one example and the rows' number, however many tools and
  agents share it. Two reasons are one cause when they differ only in the names
  and places they quote. Limits no row states are one line, by agent.
- **Bindings that read the same.** A binding whose compared meaning was read
  from what is bound and is the same on both sides is not a change and is
  never a row (#1146). When its only doubts are whether its agent holds it
  (the agent's constructor or callers were not proved, its list is a refused
  constructor's initializer, its construction was read in part) or which file
  an import search reaches (a `sys`/`site` path change, an import-search
  carrier the read does not follow, a retained `sys`/`site` namespace), the
  agent's finding says so once, from `read_same`:
  `2 bindings read the same on both sides (lookup_order, track_shipment);
  whether support_agent holds them is not established: …`, or `… which files
  an import search reaches for them is not established: …`, with the first
  reason and its place. An agent with no row gets that statement under
  `Read the same, not established:` instead, and the answer stays `partial`.
  Equal meanings are no reading, and the binding stays a `not_established`
  candidate as before, when the implementation was read on neither side
  (`implementation not read on either side`), when which definition is bound
  is not established (a name bound more than once, an import fallback, a lazy
  `__getattr__`, code run first that could rebind it, an import the read does
  not follow that could reassign it, machinery in the agent's own module that
  can rebind any of its names (a wildcard import, `globals()`/`vars()`/
  `__dict__` writes, exec- or setattr-style calls, an unread module
  star-imported there) or an unread module the tool's own name is imported
  from, code in a module of the agent's caller census that writes into the
  agent module's namespace, a name bound by name only, a handoff or sub-agent
  target bound more than once), when what a tool object is was read only in
  part (an MCP server's URL, command or arguments the read cannot name) and
  its agent is already uncertain, when the agent's settings were not read or conflict, and
  for any doubt no reader classified. A named import from an unread module
  that binds another name (`from ..config import config`) doubts only the
  constructor, so it stays with the agent. In a census of the agent module,
  a caller's write is decided from its syntax:
  - any attribute stored on or deleted from the module, which doubts every
    tool of the agent (`a.TOOLS = [f]`, or `a.search = f` after
    `search = lookup`, changes a tool its name does not show),
    `setattr`/`delattr` on it, or its `__setattr__`/`__getattribute__`;
  - `vars(m)`, `m.__dict__` or `getattr(m, '__dict__')` used any way but
    indexed, iterated, tested for membership or read with a reading method.
    This is broad on purpose: `print(vars(m))` or `{**vars(m)}` counts too;
  - any of these through a plain name the module is bound to (`b = m`);
  - the module passed on as a value in a file that also holds the builtin
    `setattr`, `delattr` or `vars` as a value (`s = setattr`,
    `functools.partial(setattr, m)`), or `getattr` of one from what may be
    a module. A parameter or local named `vars` is not the builtin;
  - through `sys.modules[...]`, what `sys.modules.pop(...)` or `.popitem()`
    hands back, `importlib.import_module(...)`, `__import__(...)` (the
    top-level package, without a `fromlist`), `importlib.reload(...)` or a
    `globals()` entry that may reach it
    (`setattr(sys.modules['app.agent'], k, v)`);
  - an entry of `sys.modules` stored under a key that may name it or a
    package above it, or holding the agent module itself.

  A string key names the agent module by its last dotted part: its own name,
  or a directory above it (a package whose attributes are followed). A later
  read of a key the file stored a module at (`sys.modules['alias'] = m`) may
  be either. Not a write, and so a doubt about the agent: reading the module,
  passing it on with no such writer in the file (`return m`, `register(m)`),
  an entry stored for another module (`sys.modules['torch'] = MagicMock()`),
  and moving where an import search looks (a package's `__path__`,
  `sys.path`, `del sys.modules[k]`, removing an entry with `.pop`). Those
  count as import-search changes, but no `import_search` doubt is added for
  them: the binding keeps its agent's statement (`construction`). Missed,
  though each is a write: one made through a container, a loop, a class
  attribute, an `if` or `or` expression, a walrus, a helper or lambda the
  module is passed to, a holder such as `SimpleNamespace`, or a method's
  `self`; a function's `__globals__`; `inspect.getmodule`;
  `mock.patch.object` and `mock.patch('app.agent.lookup', ...)`; code in a
  string (`exec("a.lookup = f")`); `type(a).__getattribute__ = ...`; a module
  that writes `sys.modules['app.agent'].lookup = f` without importing the
  agent module or using machinery the census notices; a tool object or list
  changed in place (`a.lookup.__code__ = ...`, `a.TOOLS.append(f)`); and a
  write into the module a tool is read from (`tools.lookup = f`). An object
  read in part on an
  otherwise proved agent is an agent limit and no row, as before. A handoff
  or sub-agent target whose name is bound more than once, and an MCP endpoint
  the read cannot name, make the comparison `partial`, where it could be
  `compared` before; the target rule does not yet look at order, so a
  rebinding under `if __name__ == "__main__":` counts too. The row's `doubts` names which, and its finding
  says it: `reads the same on both sides, but which definition is bound is not
  established`.
- **A question specific to the change**: a new write, process, network or
  database reach ("should `agent` reach …?") with the credentials it sends and
  the arguments the model controls; the same call newly sending a credential or
  taking a model-controlled argument; a removed tool; or a changed one and what
  changed ("arguments +units").

The reading is presentation. It changes no row, status, direction, gap, scope
or exit code, and states nothing a row or `read_same` does not: every finding,
tool, cause and question names the `rows` it summarizes by index. The rows follow under
`Detail:` for up to 10 of them. Above that the text says how many it did not
print: `--json` always carries every row, with every reach limit.

`summary` in the JSON is the content the text renders, and nothing else:

| Field | Meaning |
| --- | --- |
| `counts` | `total`, `added`, `removed`, `changed`, `not_established` over `rows`, and `with_caveats`, the rows that state their change with caveats (see [Observed changes and their caveats](#observed-changes-and-their-caveats)). |
| `findings[]` | One per agent with a row, those with a row that states its change first, each group in row order: `agent`, `agent_source`, `status` (`compared` or `partial`; `partial` also when a row carries a caveat), `rows` (indexes into `rows`), `counts`, `first_unresolved` (`kind` `binding`, `agent` or `reach`; `text`, `at`, `row`; `null` when nothing was left unread), `capabilities` (new reach), `changed_capabilities`, `unchanged_capabilities`, `tools[]`, `causes` (indexes into `summary.causes`), `caveats` (indexes into `summary.caveats`), `questions[]` (`question`, `rows`), when the agent's graph has limits no row states, `agent_limits` and, when bindings of the agent read the same on both sides but are not established, `read_same` (`count`, `tools`, `doubts`, `sides`, `reasons`, `first`, `at`). |
| `findings[].tools[]` | `row`, `tool`, `change`, `candidate_change`, `facts[]`, `unresolved` (`at`, `why`, `count`), `effect` and `caveats` (indexes into `summary.caveats`). A changed candidate has `specific_change: true` when its compared binding fields differ. A fact is `change` (what differs), `object`, or one of `reaches`, `reaches_new`, `reaches_dropped`, `reaches_same`, `reaches_changed`, each with `target`, `short`, `at` and, when present, `host`, `credentials` and `model_supplied` (for `reaches_changed`, what is new, and `dropped` what is gone). |
| `effects[]` | `effect`, `status` and `count` over established rows. |
| `causes[]` | One per shared reason: `pattern`, an `example`, how many distinct `reasons` share it, the `rows`, `sides` and `agents`. |
| `caveats[]` | One per shared caveat on rows that state their change: `pattern`, an `example`, its place `at`, how many distinct `reasons` share it, the `rows`, `sides` and `agents`. |
| `not_read[]` | Limits no row states, by `agent` (`null` when no single agent): `count`, `sides`, `first`. |
| `read_same[]` | Present when an agent with no row has bindings that read the same on both sides but are not established: `agent`, `agent_source` and the fields of `findings[].read_same`. |
| `question` | Present when a row is `not_established`. |

`summary` is derived from the sanitized rows and digested into `comparison_id`
with them. With several applications (`comparisons`) it covers the combined
top-level `rows`; each comparison keeps its own detail without one. `benchmark/application-q2/summarize.py` leaves it out of
`answer_id`, so a hand score keeps judging the answer it read.

## Observed changes and their caveats

A row states `added`, `removed` or `changed` when the comparison read the
agent's list and the tool on both sides, even when it could not prove that the
rest of the program leaves them as read (#1147). What it could not prove is the
row's `caveats`: one entry per reason, with its `side` (`base` or `head`), the
`reason` as the reader wrote it, and `at`, the place it names, spelled from the
repository root: the last `file:line` in the reason, which is its cause (for a
retained value, the import that retains it), or, for a reason that names none,
where that side binds the tool. Every reason a row can carry is one of three
kinds. What the reader recorded the reason as doubting decides first (#1146's
`doubts`), on the side that recorded it: which definition or settings are bound
is not read (another module's write into the agent module's namespace, #1217,
is such a doubt), and only which file an import search reaches is the rest of
the program, unless the same reason is also recorded without a kind. Whether the agent's
construction holds the binding covers both a constructor or census that was
not proved and a construction read in part, so for it the reason's text
decides, as it does for a reason no reader classified:

| Kind | What it says | The row |
| --- | --- | --- |
| Not read | The list, the tool or the construction was not read: a dynamic tools expression, an unresolved tool, an ambiguous structural match, a wrapper with no resolvable function, no supported construction, more than one construction, a list changed in place or passed in as a parameter, an unreadable implementation, a changed agent identity, a tool object or a factory value read only in part, an agent copy (`clone`) whose source's lists are not established. A reason that names what it did not read (`… Not read: …`: a tools list, MCP servers or sub-agents read in part) is this kind whatever its unread part says, unless all it names is a caller's returned agent handle. A reason the comparison does not recognise is this kind. | `not_established`, with `candidate_change` |
| A caller might change the list | The list was read, but a caller's returned agent handle may change it, or another binding of the agent is incomplete. Whether these become caveats is not decided. | `not_established`, with `candidate_change` |
| The rest of the program | The constructor's identity, its builder's callers (the caller census, a call in a file the comparison does not read included), the import search. | States its change, with these as `caveats` |

A list changed after its agent is built was not read where it is changed, so
what a row read from the construction may not be what the agent holds. A row
that would state its change is then withheld, and names that one:

- **A row with no reason of its own**, or with none but a call of its builder
  in a file the comparison does not read
  ([A builder's other callers](#a-builders-other-callers)), is withheld only by
  a write to its own agent's list, in the file that builds the agent: `agent.tools = [...]`,
  `del agent.tools[0]`, `agent.tools.remove(t)`, `setattr(agent, "tools", …)`,
  or the agent replaced under its own name (`agent = agent.clone(tools=[...])`).
  A write that takes no tool out (`agent.tools.append(t)`,
  `agent.tools = [*agent.tools, t]`, `agent.tools.reverse()`) is the limit on
  the agent it is below.
- **Any other row whose every reason is the rest of the program**, and one whose every
  reason [the search below](#when-a-doubt-is-raised-at-all) answered, is stated
  only where nothing in the files read may have changed the list, on a side that
  builds the agent. It is withheld by a write to a list of that kind in any file,
  unless it is certainly another object's (a method's own `self.tools`, an
  instance of a class the program defines, another agent's list that no other
  object holds). It is withheld by the list, or the agent's namespace
  (`agent.__dict__`, `vars(agent)`), going anywhere the comparison does not
  recognise as only reading it: a call it is handed to (`drop(agent.tools)`,
  `list.remove(agent.tools, t)`, another agent's `Agent(tools=agent.tools)`), a
  name another module may use, a method of the list that is not called there
  (`map(agent.tools.remove, …)`); and by an attribute set by a computed name
  (`setattr(agent, name, v)`). It is withheld where what a function of the scope
  built is replaced under its own name, whatever the agent is called
  (`agent = make()`, then `agent = harden(agent)`), or anything is by a copy
  given a list of its own (`agent = agent.clone(tools=[...])`); in the file that
  builds the agent, by any such copy. It is withheld by a change a reader
  recorded in `coverage_gaps` for the agent, or for none. And it is withheld
  where that side left any of its scope's Python unread, whatever the cause (a
  file past `--max-python-files`, one that does not parse or decode or is nested
  too deep, one in a directory discovery skips such as `build`, a linked file or
  directory, a submodule): the row names the first such part.

The changes themselves are no coverage gap: they are read for
`diff --application` alone, and move only the rows they withhold and, with one
withheld, the status. What no file read shows is not seen: code the program
calls outside them (an installed package the agent is handed to, the
framework's own runner included), a file outside the scope (which the search
below reads, for an agent it answered a doubt of), a test or its data
(`fixtures/`, `testdata/`, `golden/`), a notebook or a script not named `*.py`.
Nor is a method called with the agent as its `self` (`Cleaner.strip(agent)`),
since a method's `self.tools` is taken as its own instance's. The `Caveats:`
line says that a row is only as read, and that no file read was seen to
change its list only where every row it counts was read for that: not where
one has no caveat but a call of its builder.

A comparison with any caveat, as with any withheld candidate, is `partial`;
`compared` keeps its meaning. The text leads with the findings that state a
change, then states each caveat once per cause under `Caveats:`, then the
findings whose every row is withheld and `Not established:`. A finding with a
stated row counts its caveats in its first line, and each row's detail prints
them as `base caveat:` and `head caveat:` lines. For the OpenAI Agents SDK
README shape whose `Agent` class is also handed to a function the reader does
not follow (`KIND = describe(Agent)` at `app.py:33`), a changed `issue_refund`
reads:

```text
support_agent [partial]: ~issue_refund (no new reach established; not read beyond app.py:22; 1 caveat below)
Caveats: 1 row states its change as read. No file read was seen to change the list; the rest of the program, and code outside those files, was not proven to leave it so (1 cause).
  - the constructor identity is not established: a framework constructor or namespace is retained or used opaquely in app.py:33 [1 row, base/head]
```

The benchmark's frozen Definitions read such a row as written: it states the
change, so it "appears", and it is a false row if the source contradicts it
(the owner's ruling D3 (a), 2026-11-15). `benchmark/application-q2/summarize.py`
reports how many stated rows carry a caveat.

### When a doubt is raised at all

"No other code interferes with this agent" cannot be proven statically, and
the readers' proofs stop short of it in most applications: a
`Runner.run(agent, …)` beside the construction, a builder reachable through
`importlib`, a `sys.path` line, another module importing the agent. A reason
that only names where such a proof stopped is answered by one syntax-tree pass
over every Python file of each side's repository — the whole repository, not
only the compared scope, and never test code (#1147, part 2). It answers five
stops, each read from the reason's whole text; a reason it does not read in
full is not one of them and stays as read. Nor is a cause a reader also
records, on that side, as doubting which definition one of the agent's
bindings is (#1146): code that can rebind names in the agent's module, such as
another module's write into its namespace (`vars(agent_module).update(…)`,
`agent_module.lookup = f`, #1217). It stays for that agent wherever it is
stated, so a tool the other side adds or removes stays withheld:

| Stop | Answered by |
| --- | --- |
| The builder's callers could not all be found (the caller census) | The rebinding search below: the census only gathered the modules whose import patches the proof checks, and the search reads every module |
| `sys.path` or an import-search carrier changes | A repository module or regular package named like the framework (`agents.py`, `agents/__init__.py`, `google/adk/__init__.py`) anywhere in the repository; for a tool's definition, another repository module at the same import path |
| Another module imports the agent | Only when that module hands it to the framework's own consumers alone (below), as an argument, at least once and nowhere else, and no repository module imports that module. A re-export, an attribute of the value, a store, or a module import of it stays as read |
| A framework name is used where the reader does not follow it | Only when every framework name in that module is the framework's own (a call of it, a value handed to it, a decorator, an annotation, an `isinstance` test) and every call on that line is of the framework, a built-in, or code the repository holds, whose writes the search reads. The framework's own consumers are `Runner.run`, `Runner.run_sync`, `Runner.run_streamed`, `handoff`, Google ADK's `Runner`, `InMemoryRunner`, `App`, `AgentTool` and the agent constructors. Any other use stays as read |
| An import the scope does not read could rebind the constructor name | The rebinding search below |

- **Rebinding.** An assignment, `del`, `setattr` or namespace write to a
  framework name (`agents.Agent = …`, `setattr(adk, "LlmAgent", …)`,
  `vars(agents).update(Agent=…)`), to a construction or lookup dunder on a
  receiver that can be a framework class or an agent (`B.__init__ = …`,
  `value.__class__.__init__ = …`; not `self` of a class deriving from no
  agent class, nor a name every binding of which is such a class or a
  standard-library value built from literals, such as `Actor =
  namedtuple(…)` before `Actor.__new__.__defaults__ = …`; a computed receiver
  is one), through any
  mapping keyed by a framework constructor name (`frame.f_globals["Agent"] =
  …`), or to a name a
  repository module re-exports from the framework (`Carrier.x = …` after
  `from bridge import Carrier`); a module that binds a framework constructor
  name and is star-imported; a write to `sys.modules` other than its own entry,
  `sys.meta_path`, `sys.path_hooks` or `builtins.__import__`; a repository
  module or regular package named like the framework at the repository root or
  a compared scope's import root, or anywhere once the repository writes
  `sys.path`. A directory without `__init__.py` is a namespace portion, which an
  installed package outranks, so it is not one. Found: the stop stays, now a
  caveat that names the line (`the repository shows interference: patch.py:3
  assigns agents.Agent`). Not found: no doubt.
- **Changes to an agent's lists**, found as they are in the compared files (a
  write, or the list going where it may be changed: `x.tools = …`,
  `x.tools.append(…)`, `drop(x.tools)`, `vars(x)["tools"] = …`), but anywhere in
  the repository, and asked of every agent one of whose stops was answered, on
  either side. One that names this agent withholds its rows and names the line,
  and so does another module giving the agent's name another value
  (`app.support_agent = harden(app.support_agent)`, `setattr(app,
  "support_agent", …)`, `vars(app).update(support_agent=…)`, `del
  app.support_agent`). One tied to another agent the comparison read, or of
  an object that is certainly no agent (a method's own `self`, an instance of
  a class the repository defines), is nothing. A class is not one of those when
  calling it may give back another object or its instance may answer with
  another's attributes: it defines `__new__`, `__getattr__` or
  `__getattribute__`, has a metaclass or a decorator other than `dataclass`,
  `total_ordering`, `final`, `unique` or `runtime_checkable`, or derives, by
  name, from a class that does, in whatever module of the repository that
  class is. Any other change, whatever module it is in
  (`prune(agent.tools)` in a helper a module outside the scope hands the agent
  to), is a caveat that names the line, on the rows read from a list of that
  kind; so is a copy with other capabilities (`x.clone(tools=…)`,
  `copy.replace(x, tools=…)`). A change through an imported module's attribute
  (`app.support_agent.tools = …` after `import app`) names that agent, and so
  does one through a module-scope alias of it (`default_agent = support_agent`,
  annotated, inside a module-level `if`, in a tuple, or a function's `global`
  name). A Google ADK agent, whose reader gives no line, is placed by the one
  call of an agent class in its file given its `name=` (or, where its `name=`
  is not literal, the one assigned to its variable), and known by the names
  that call is assigned to. An agent class is the framework's (`Agent`,
  `LlmAgent as Llm`, `agents.Agent`) or one the file derives from it; a tool,
  any other call given the same `name=`, or a class only named like an agent
  is not one. A relative import names its file; any other names every file it
  may find.
- **Uses of the agent.** A reader names only the first use of an agent it
  cannot follow, so answering that one must not answer those behind it. Once a
  stop is answered, every expression that may evaluate to the agent, or to
  anything computed from it, is classified by one function, whose answer is
  an allowed form, a new agent value, or unknown; unknown is the default, and
  a caveat that names the line, never a statement with none.
  - The allowed forms, none of which hands it to code but its own, Python's
    or the framework's: an expression statement; a truth test (`if a:`,
    `not a`); `is`, and a comparison or `in` against literals only; an
    f-string; the read-only fields `name`, `description`, `final_output`,
    `content` and `text` (by attribute or a literal `getattr`); an argument of
    the framework's own consumer (`Runner.run`, `Runner(agent=…)`, `App`,
    `AgentTool`, an agent constructor), whose result is then a new agent
    value; `isinstance` or `issubclass`
    against the framework's class or a built-in type; `hasattr`, `callable`,
    `id`, `type`, `bool` or `len`, and a read-only built-in or
    standard-library reader whose result keeps nothing of it (`print`, `str`,
    `repr`, `any`, `json.dumps`, a logger), whose other arguments are all
    literals; entering it as a context; and an argument of a repository
    function, called by a name its module binds once and no other module
    binds, every use of that parameter in which is one of these, through every
    function it is handed on to.
  - A new agent value, classified the same way: any other attribute or
    method's result (`a.tools`, `a.clone()`, `a.root_agent`), a subscript, an
    awaited value, either side of `or` or `if … else`, a container or
    comprehension that holds it, a copy or a reader's result that may hold it
    (`copy.copy`, `dataclasses.replace`, `list`, `sorted`, `filter`, `map`),
    the consumer's result (`Runner(agent=a)` holds it; `Runner.run_sync(a)`
    gives back a result whose `last_agent` is it), a loop or comprehension
    variable over it, a name it is bound to (with `=`, `:=` or `with … as`; a
    function's `global` name too), every call of a function that gives it back
    (a factory), and every call of a repository function it is handed to that
    gives it back. A function that gives it back and is used any other way
    than called, named nowhere in its module, decorated, a method, a
    generator or a module `__getattr__` is unknown.
  - Unknown, among others: handing it to any other call
    (`client.register(a)`, `json.dumps(a, default=vendor.keep)`), storing it
    in an attribute or an item, a `return` from a function that is no factory,
    `==` or `in` against anything but literals, an operator other than `not`,
    a dict key, a namespace dunder (`a.__dict__`), `yield`, a lambda or a
    default argument, and a `return` in a function nested in a repository
    function it is handed to (a closure that keeps it).

  This is done in every module that holds the agent: its own; every module
  that binds its module, or a package on its path, as a module object, or
  binds a module that does; every module that binds an agent value under any
  name (`from app import support_agent`, `runner = Runner(agent=…)`); every
  package on the path of one of these; and every module that imports one of
  those. There a module object that holds it used as a value, star-imported,
  read for a namespace dunder (`app.read_record.__globals__`) or looked into
  (`getattr(app.read_record, name)`), and `globals()`, `locals()` or `vars()`,
  are unknown. A module loaded anywhere in the repository other than by an
  import (`__import__` in any spelling, `importlib.import_module(name)`,
  `runpy`, `pkgutil.resolve_name`, a loader by path, `sys.modules` read other
  than by one literal key, `getattr` of a machinery module) is unknown, unless
  its name is a literal that names none of those modules (a path never is), or
  starts with a repository package that holds none of them. A tracked link
  (outside test code), by a name an import may use, that leads to one of those
  modules, to a directory above one, out of the repository, into a loop, or
  where the search could not read or follow it, is unknown; links are read
  from their own blobs and resolved as the system would (`/` or `\`), at most
  40 deep, within a bound on their count and steps (#1148's design, shared).
  A built-in or standard-library reader is not taken for one once the
  repository writes into `builtins`, `json`, `pprint`, `copy`, `logging` or
  `dataclasses` (`builtins.print = …`, `setattr(json, "dumps", …)`); `exec`
  and `eval` are the write search's.

  An agent whose construction cannot be placed (two agent calls given one
  `name=`, or none) keeps a caveat at the module's first agent construction,
  since its uses cannot be told apart. A Google ADK agent is placed only by a
  call of the framework's agent class, or of a class its module derives from
  one, never by a class only named like one (`FakeAgent`).

  **What a consumer call beside the construction can still change (D2).**
  Without the call, the reader stops at the first use of the agent it cannot
  follow, and that stop withholds the row; with it, the reader stops at the
  call, the search answers that stop, and classifies the rest. So the call
  can make an answer surer only where every other use is an allowed form or a
  caveat: it never turns a withheld row into one stated with no caveat while
  a use of the agent the search reaches is unknown. A differential over the
  shape families of #1250's review rounds, run on this change, finds that: of
  its 3,568 programs, none is stated with no caveat where `main` withholds it
  or states it with one, except 256 programs every use of which is an
  allowed form (a read or the framework's own consumer, in the agent's own
  module, through a helper there, by name, through a module's attribute or a
  holder, or of a factory's result elsewhere). It can
  also turn a withheld row into one stated with a caveat
  (`vendor_lib.keep(src)` beside the construction). Whether a use found
  behind an answered stop should withhold, as the reader's stop would have, is
  D2's open question, the owner's.

When no recorded reason is left on that side, what the binding graph derived
from one ("A possibly reachable tool has an incomplete binding path") goes
too: through an incomplete handoff it can restate another agent's cause, and
D2 is not decided here. A cause that can rebind every name in the agent's
module is recorded for the agent as doubting which definitions it binds, so
it stays even where the agent binds nothing on that side. Repository code is
a module or a regular package the repository holds; a directory without
`__init__.py` is not, so a vendor package of that name stays code the
repository does not hold. A file without an extension is searched when its
first line runs Python (it is streamed, and only its first 512 bytes kept), and counts
toward the bounds as a module does: one too large, one that does not decode, or
one whose first line cannot be read leaves the search incomplete. A write is
looked for through every import, a namespace package's included: only what
counts as an answer is narrowed to regular packages. A write the search ties to
a name that is no agent the comparison read is a caveat; only a write tied to
another agent, through an import that names that agent's module by whole
dotted components (`app` is not `svc.myapp`) and a name every binding of
which, in the scope the write reads it from, is that agent's construction or
an alias of it, is set aside; and only when no module binds that name in it
from outside (`other.x = …`, also through `m = other`, or `setattr(other, "x",
…)`; a computed `setattr` or a namespace write binds any name), no write
through a receiver the search cannot resolve to modules (`m = [other][0]`,
`getattr(svc, "other")`, a parameter: anything but `self`, `cls`, a plain
value, an agent, a `def` or a `class`) binds that name, no code run from a
string (`exec` or `eval`, reached any way) or `sys.modules` entry stored may
bind it, and an import the write goes through is the name's one binding where
the write is. A module too deeply nested to
search leaves the search incomplete. A relative import no file provides is
not answered: there is nothing to search. What no search answers — reflection, `exec`,
names built at run time, code outside the repository — is stated once per
answer in the top-level `assumptions`, printed once as `Assumed: …`, and only
when a stop was answered. Test code is never searched, and the assumption says
so. A search that cannot finish (more than 20,000 files
or 128 MB, a file over 2 MB, a file that does not parse) answers nothing: the
doubts stay as read, and a limit says why.

The OpenAI Agents SDK README shape, whose only stop is `Runner.run(...)`, now
answers `+issue_refund` with no caveat and `compared`; with
`support_agent.tools = [lookup_order]` after the construction, the row is
withheld and names that line. Stops not answered here — a decorator or class
hook the reader does not follow, a framework name handed to other code,
reflection or `exec` machinery — keep their doubts as read.

### A builder's other callers

When a builder's parameters supply an agent's tools, handoffs, MCP servers or
sub-agents (`def build(tools): return Agent(name="records", tools=tools)`),
every call of it builds its own agent under the name the construction gives.
The reader follows the calls inside the read scope. A row about such an agent
is about the agent those calls build: each side of the row lists them in
`call_sites`, its detail prints `built by the call at svc/default_agent.py:3`,
and its review questions name it (`Is it intended that records, as built by
the call at svc/default_agent.py:3, no longer holds delete_record?`) (#1148).

The comparison reads the `.py` files its caller census walks inside the
read scope, and no other file. The census skips a hidden directory
(`.github/`, `.claude/`), `__pycache__`, `node_modules`, `site-packages`, a
virtual environment (a directory holding `pyvenv.cfg`) and a test directory
(`test_data/`), with all under them. A call anywhere else builds another
agent of that name with lists the comparison never read. So at any scope —
derived from the change, chosen with `--scope`, or the repository's root —
the same whole-repository pass looks, in every product file the comparison
does not read, for code that may reach one of the builders the arguments pass
through: every other Python file (outside the scope, or under a directory
the census skips inside it) and, wherever it is, the root included, a `.pyw`
file, a script without an extension that runs Python (its first line names
it or PyPy, or is `uv run --script`), a notebook, and a TOML, CFG, INI or
YAML file. Test code is not searched, by the path rule
discovery uses: a file under a `test/` or `tests/` directory, or named
`test_*`, `*_test.py`, `test.py`, `tests.py` or `conftest.py`. So
`test/run.py` and `scripts/test_smoke.py` are not read, but `tests_util.py`
and `testing/run.py` are, and a file in a directory named `test_*`
(`test_data/run.py`), which the census skips, is searched. The census's own
rule differs in one way: it reads `test.py` and `tests.py`, so inside the
scope a call in one is read as a caller, and outside it is test code. A
file is such a caller when it uses a name it
imports from a module that binds a builder —
the builder's own, or one that re-exports it, through any chain of imports,
star imports and module-level aliases (`make = build`, `REGISTRY = {"r":
build}`, `mk = builders.build`), and a function's import or assignment of a
name it declares `global`. Every file the search reads as Python re-exports so:
a module, a `.pyw` file (which an import may load), a script, an IPython
startup file and a notebook's code cells. Not where the name is a parameter of the function it is read in
(`def wrap(build): …`); reads a builder's own name from a package above it
that binds no such name, which may hand it on lazily (`from svc import
build`, with a module `__getattr__` or `lazy_loader.attach_stub` in
`svc/__init__.py`); follows a module that binds one, or a package above one, to it
(`svc.builders.build`, `b.build` after `from svc import builders as b`) or to
its namespace (`__dict__`), or hands such a module on as a value
(`getattr(builders, name)`); loads a module by a name or path that may be one
of those (`importlib.import_module("svc.builders")`, `sys.modules[…]`,
`pkgutil.resolve_name`, `runpy.run_path`, a loader under another name or held
as a value), or by one it computes, unless what it loads is discarded or only
read for attributes that are no builder's name and no module's on the way to
one (`pydoc.locate` too), or the name starts with a package of the
repository's own, written out with its dot, that holds no builder's module and
none on the way to one (`import_module(f"plug.{name}")`, `"plug." + name`,
with a top-level `plug/` package; a first name that is no top-level name of the
repository may be a prefix it is installed under, so `f"mypkg.{name}"` is
still a caller, and so is a load from a package that holds a `.pyw` file,
which an import may load; a test-named module is not searched, so one in
`plug/` that reaches a builder, `plug/test_x.py`, keeps no such load); spells, in any string but a docstring or the name of
a standard-library logger (`logging.getLogger("svc.default_agent")`), a module that
binds a builder or one on the way to it, whatever reads the string
(`"svc.builders"`, `"svc.builders:build"`, `"builders.build"`,
`"svc/builders.py"`, `"mypkg.svc.builders"`); builds such a name at run time
from a piece that is only a package's or module's spelling and the separator
the computed rest follows (`f"svc.{name}"`, `"builders." + rest`, an f-string
with no spaces in its text, a `+` or `%` operand, the text between a
`.format` or `%` template's placeholders), or from a piece that starts with a
separator and spells the end of such a module's path, a builder after it, or a
builder alone, appended to a name computed before it (`PKG + ".builders"`,
`f"{PKG}.builders"`, `"{}.builders".format(PKG)`, `"%s.builders" % PKG`,
`root + "/builders.py"`, `MOD + ".build"`); follows any value to a
builder through its module's name (`x.builders.build`); reads its own
namespace while it binds a builder (`globals()`, `sys.modules[__name__]`); or
may run code from a string (`exec`, `eval`, unless given a literal that spells
none of these), reads a frame's or a function's globals, or reaches every live
object (`gc`). An import is matched to repository files by path suffix, and
also when a file's path ends with what follows a leading package that is no
top-level name of the repository (`mypkg.svc.builders` is `svc/builders.py`
or `src/svc/builders.py`, a package installed under another prefix or from a
source directory, `package_dir={"mypkg": "src"}`; `from mypkg import builders
as b` is `src/builders.py`, since that module binds a builder), so a
coincidence errs toward a caller. A package above a builder's module matched
on one component after such a prefix (`mypkg.svc` for `src/svc/`, or
`agents.Agent` for a repository directory `app/Agent/`) may be either, so the
name it binds is followed but not settled: it is a caller where an attribute
or a lookup of it reaches a builder's module (`svc.builders`,
`getattr(svc, "builders")`, `getattr(svc, name)`), never for being used
itself (`Agent(name=…)`, `print(Agent)`), and no re-export carries it. A
string remaps only on two components (`"x.builders"` is no module of the
repository's). Otherwise only an import, an attribute chain or a spelling that
provably names something else is set aside: `"svc.builders.read_record"` and
`"svc.default_agent:app"` leave the module for a name that is no builder, and
a lone word (`"chippi"`, a sentence ending `the agent.`) or a message
(`f"backend.{key} is required"`) is no module's name. The same search reads
every TOML, CFG, INI and YAML file for a dotted or colon
spelling of a builder after its module (an entry point,
`records = "svc.builders:build"`), or of the module alone where the file also
spells a builder's name anywhere, a key included (`factory: build`,
`build: [read_record]`, `[records]` then `build = read_record`). Two keys
are no builder's name. A docker-compose file's own `build` key: in a file
named like `docker-compose.yml` or `compose.yaml`, with a build context's path
for its value (`build: .`, `build: ./svc`, or a bare directory such as
`build: backend` where a service under the top-level `services:` holds it) or
a block that holds `context:` or `dockerfile:`, it builds an image. And a job
id of a workflow under `.github/workflows/`: a key right under the top-level
`jobs:` with a block for its value (`build:`), which names a job (another
job's `needs: build` is still read as a name). Alone, a module is only run or configured
(`python -m svc.default_agent`, mypy's `module =`, a logger's key), and calls
what it calls itself; a path in a workflow's filter runs nothing. It reads every notebook's code cells, in format 4
(`cells[].source`) or 3 (`worksheets[].cells[].input`), as IPython runs them:
magics and shell lines (and their `\` continuations) are no Python statement,
a cell under a cell magic other than `%%time`, `%%timeit`, `%%capture` or
`%%prun` is not Python, and top-level `await` parses. What IPython runs that
is not Python — each such line, each such cell (`%time build(…)`,
`!python -c "…"`, `%%python3`, `%%writefile run.py`) — and a cell that still
does not parse are each a caller when their text, read as Python reads names
(NFKC), spells a builder's name or a module on the way to one (in a shell or
magic line, a word joined to a hyphen is a package or an option, not a module:
`!pip install openai-agents`); so is a notebook the search cannot read
(invalid JSON, another format). A notebook that imports a builder by name, or
a module that binds one or one on the way to it (`import svc.builders as b`,
`from svc import builders`), is a caller whether or not it uses it: another
that runs it (`%run ./setup.ipynb`) or shares its kernel may. A package above
a builder's module is not (`import svc`): what follows it is read where it is
used. The other way round, a notebook's load of a builder's name, of a word
of a module on the way to one (`builders`), or of a builder's name as an
attribute (`b.build`) is a caller unless the notebook surely gives the name its
value there: what its kernel holds may come from `%run` of any file, a startup
file, a test notebook or `%store -r`. Only two bindings are sure. In a
function, lambda or comprehension, one in the load's own scope by Python's
rules: a parameter or a local store, a comprehension's own target, a
`nonlocal` name or one an enclosing function binds (a class body's names are
not seen from the functions, lambdas and comprehensions inside it; a
function's load of a module name runs when it is called, so it is never
sure). At the top level, or in a class body as it runs,
an unconditional import, undecorated def or class, or plain assignment in a
statement before the load's (the notebook read as Run All runs it, stopping at
an error), with nothing between them that may fill the
kernel: a call but of a builtin that touches no namespace, a decorator, a
class's base, an import of a module outside the standard library or a star
import, a magic or shell line, or a cell that is not this Python. A deletion, a later or
conditional binding and a loop, `with`, `except` or `match` capture are never
sure. A builtin is no such name. A notebook that reads its kernel by a key or
runs code in it from a string is a caller too, unless every key or string is a
literal that spells none of the search's words: `globals()`, `vars()` and
`locals()`, and IPython's `get_ipython()` with its `user_ns`, `ev`, `ex`,
`run_cell`, `run_line_magic`, `run_cell_magic` and the like. So is one that
holds the kernel's namespace another way: `globals` or `get_ipython` as a
value, the shell but for a few parts that touch no namespace, `__main__`
(imported, or named to `sys.modules`), or a frame's `f_globals`; and builtins,
which a bare name falls back to, held as a value or named to a loader. And so
is any string of a notebook's code, but a docstring, that spells a builder's
name as a whole identifier (read as Python reads names, NFKC), or a key looked
up (a subscript's, `getattr`'s, `.get`'s) that is a word of a module on the way
to one and nothing else, whatever reads it: a key of the
kernel's namespace, or code run in it, however IPython's shell is reached
(`IPython.get_ipython()`, `.kernel.shell`, `InteractiveShell.instance()`). A
builder's name computed at run time and read through a route other than
`globals()`, `vars()`, `locals()`, a bare `get_ipython()`, `__main__` or a
frame is not seen, and the assumption names it. In any file the search
reads, three reads of builtins by a builder's name are callers too, as code
outside the repository may have put the builder there: an attribute
(`builtins.build`, `__builtins__.build`), `getattr` with that literal name
(`getattr(builtins, "build")`), and `from builtins import build`; a computed
name, `vars(builtins)` and `builtins.__dict__` already were. Any other route
to a builder that code outside the repository puts in builtins (a bare name in
a module, `import_module("builtins").build`) is not seen, and both
assumptions name it. The place is the notebook's cell and line. A jupytext
notebook kept as a `.py` file with `# %%` cells is read the same way; one in
another format (`# In[ ]:`, light, markdown) is read as plain Python, so its
magics are comments. These files, `.pyw` files and scripts without an
extension whose first line runs Python are searched wherever they are, inside
the scope and at the repository's root too, since no reader reads them; so one
that cannot be read leaves every search open. So does a notebook or config
file kept in Git LFS (its blob a pointer), named as such; a Python file kept so
does not parse, which leaves it open too.

One found is a caller census the comparison did not establish: every row of
the agent states its change with it as a caveat, which names the first such
line of each file (those that call a builder first, up to three files, then
how many more) and is placed at the first of them;
the answer is `partial`. For the issue's four files, where `main.py` at the root
still calls `build([read_record, delete_record])`:

```text
Application comparison: partial (…)
scope: svc (derived: svc: svc/default_agent.py is an agent file)
records [partial]: -delete_record (…; 1 caveat below)
  Review: Is it intended that records, as built by the call at svc/default_agent.py:3, no longer holds delete_record?
Caveats: 1 row states its change as read; the rest of the program was not proven to leave it so (1 cause).
  - OpenAI Agents SDK agent 'records' at builders.py:14: its constructor caller census is not established: a call of its builder `build` (builders.py:13) in a file the comparison does not read may build another agent named 'records': the repository's main.py:3 calls build. [1 row, base/head]
```

A search that does
not finish — over the bounds above, a file that does not parse or read,
config and notebook files past their own bounds (20,000 files, 128 MB), one
of them over 16 MB or unreadable wherever it is, re-exports through more than 16 rounds, a builder's module the search
did not read, a tracked link outside test code that leads to a module that
binds a builder, to one on the way to it or to a directory above one (read from
the link's own blob, and never followed on disk; through at most 40 links, as
the system follows them, and split at `\` as at `/`), one by a name an import
may use whose path in the repository is not known (out of the repository,
which a path may come back into, to an absolute or drive-relative path, in a
loop, over 4,096 bytes or not read: the uses search's shared reading),
more than 20,000 links, or links that together walk more than 200,000 path
parts — is the same caveat, naming why. With no such call the row is
established as before. A reason recorded for a file that moved exactly stays
on the row at its new path.

An answer's agents are searched for together first, on each side: every file
is read once for all their builders, and each agent's own search reads only
the files where that one found a place. Every rule above asks what may reach
a builder, so a search for more builders finds every place one for fewer
finds; the answer is the one each agent's search alone would give. When the
search for all of them does not finish, each agent's is run in full.

Whenever the search runs, the answer's `assumptions` states what was not
seen, in two entries (`Assumed: …`):

- **Inside the read scope**, a call is seen only where the comparison's reader
  follows it. The routes above are the search's, for the files the comparison
  does not read. In a `.py` file it does read, a call through a string
  (`import_string('svc.builders:build')`, `symbol_by_name`, `pydoc.locate`,
  `pkgutil.resolve_name`, `sys.modules['svc.builders']`), `exec` or `eval`, or
  another package prefix (`from mypkg.svc.builders import build`) is not seen,
  nor a builder that code outside the repository puts in builtins, read by any
  route.
- **Everywhere else**, the search does not see a call from code outside the
  repository, a submodule or a link whose name no import may use, from another kind of
  file (JSON, a shell script, a Dockerfile), by a config file that names a
  module and no builder (docker-compose's own `build` key names none), by a
  name only test code binds to a builder, by a builder that code outside the
  repository puts in builtins, read by any route, by a builder's name computed
  at run time and read from, or run in, a notebook's kernel other than through
  `globals()`, `vars()`, `locals()`, a bare `get_ipython()`, `__main__` or a
  frame, by a
  name built at run time from pieces none of which spells the builder's module
  or, after a separator, the end of it (`'.'.join(['svc', 'builders'])`), or through a package of the repository
  imported under another prefix and then re-exported, star-imported or handed
  to other code (`from mypkg.svc import *`, `inspect.getmembers(svc)`).

At the repository's root the comparison reads every `.py` file its census
walks, so a builder called with different lists from more than one of them
stays a named limit; the search still runs there, for the files no reader
reads, and both are stated.

## A scope derived from the change

Without `--scope`, the comparison does not read the whole repository, nor only
the directory the change touched. Each changed Python file is related to the
agent files — files discovery scores as OpenAI Agents SDK or Google ADK sources
that construct an agent class (under any name they import it as), subclass
one or copy one with capabilities of its own, and a module that changes an
agent's capabilities after construction (`support.tools.append(x)`) and
imports one of those, or that builds its agent through one's factory
(`root_agent = make("bot", [tool])` with `make` returning an `Agent`); a
module that only defines tools is not one — that
import it, or that it imports, up to six import hops away, on each side of the
change. A module under a directory discovery skips (`build/`, `fixtures/`) is
related like any other, never an agent file. Importing `pkg.impl` runs `pkg/__init__.py`
first, so a package's imports count, and so does a literal
`importlib.import_module("app.tools")`. A file named like a test is related
when an agent imports it; it is never an agent file, and a changed test that
imports an agent does not widen a scope. A changed Python file not related to
a module that builds an agent — no import path, one longer than six hops, only
a module that rewires an agent, a file too large to read — is named in
`scope_selection.limits` with why, and makes the result `partial`, even when a
compared scope holds it: its consumer may be elsewhere. So is a changed link
to a module or a directory, or a changed submodule, whose content is not read,
and so is an agent outside the compared scopes whose imports go past the hop
bound. A module that imports the change — directly, through a package's
re-export, an agent file's, or other modules, up to six levels — and imports
within six hops an agent builder that builds on request — one that
constructs an agent whose tools, handoffs, MCP servers or sub-agents are not a
fixed list of the module's own names (`tools=tools`, `list(REGISTRY.items)`,
`self.tools`, `**config`) or gives it such capabilities afterwards (a
rewire, or a copy such as `BASE.clone(tools=tools)`), or subclasses an agent
class — is named too,
however it builds its agent from them, when it builds, copies
(`clone(tools=...)`, `clone(update={"tools": ...})`) or rewires an agent
itself, calls the repository's code with arguments of its own, or sets the
repository's module state (`factory.TOOLS = [...]`,
`setattr(factory, ...)`), unless
one compared scope holds it, the change and that builder. A module that only
imports another module's agent, or only calls an entry point (`main()`), is
not one. A module that imports the change and imports onward past six hops
without reaching a builder is named as not established, and so is the search
itself when modules outside the compared scopes still import onward after six
levels. A rename's two paths are one file.

```text
scope: backend/app (derived: backend/app: backend/app/services/gemini_tools.py is
related to agent file backend/app/agents/support.py through …)
```

Each changed file is compared in the outermost package holding it and every
agent that reaches it — with what those agents import from the repository and
the path entry a namespace package is imported through (`src` for
`myapp.tools` in `src/myapp/`) — so the reader can follow each chain. A
change to `backend/app/services/gemini_tools.py` that
`backend/app/agents/support.py` imports is compared in `backend/app`. When only
the repository root holds them all — a library module its own agents and an
example app elsewhere both import — the change is compared where its nearest
agents are, the others are named in `outside` and in `scope_selection.limits`,
and the answer is `partial`, never a silent `compared`.

Independent applications of a monorepo are separate comparisons, never the
repository root; `--json` then holds each one under `comparisons`, with every
path spelled from the repository root, and `comparison_status` is `compared`
only when each one is. A Python module moved inside one package is one
comparison of that package; an application directory moved whole — its old
path gone from the head, its new one absent from the base — is one relocation,
compared old path to new path as `--base-scope`/`--scope` would, with every
scope inside it; a renamed
non-Python file joins nothing. A change that touches no supported agent — a
README, or a script no agent imports — is `not_established` with the reason
naming the files considered; nothing is compared, and that is an answer, not a
failure. An absolute import is found where the importer's own path would find
it, or at one path entry holding a package of that name (`libs/shared`); a
standard-library name is the standard library unless a module on the importer's
path shadows it.

Everything is read from the two commits' objects, never run. The reading is
bounded per side: six import hops, 2000 files read to relate the change, and
5000 files or 64 MB read to find the agent files. A bound reached is named in
`scope_selection.limits` and makes the result `partial` — so does a
no-agent answer whose import following stopped at the hop bound — and it never
falls back to the root. `--json` records `scope_selection`: `mode` (`derived`
or `explicit`), `scopes`, the `reason`, the changed files considered and each
scope's relations (`base_scope` when it moved, `outside` agents). An explicit
`--scope` always wins, and `--base-scope` needs it.

## Scopes, moves and incomplete inputs

For an application directory moved by the PR, select its old location separately:

```bash
agents-shipgate diff --application --base BASE_SHA --head HEAD_SHA \
  --base-scope old/application --scope new/application --json
```

The two scopes are discovered independently. Exact Git blob renames supply file
correspondence, preserving original evidence locations; file identity is not a
claim about deployed agent identity. An absent directory is absence at that
Git path, not proof that no agent exists anywhere else. Missing manifests do not
supply an empty base.

An absent side names the missing scope and suggests `--base-scope`/`--scope`
for relocation. If neither selected directory exists, the command refuses with
exit 2. A removal describes the selected source path, not the entire repository.

`--json` emits `application_comparison_schema_version: "0.5"`, engine identity,
requested and compared refs/tree IDs, per-side scope/coverage, rows, source
correspondence, `scope_selection`, `comparisons` when a derived change spans
more than one application, and a deterministic `comparison_id`. Version 0.2 adds
`reach`, `effect_evidence` and `construction_sites` to a row's sides (see
[What a bound tool reaches](#what-a-bound-tool-reaches)); version 0.3 adds
`bound_when` (see [Tools lists built by an expression](#tools-lists-built-by-an-expression));
version 0.4 adds `object` and `object_evidence` (see
[Tools bound as objects](#tools-bound-as-objects)), `reach.effects` (see
[What a bound tool reaches beyond HTTP](#what-a-bound-tool-reaches-beyond-http))
and the top-level `summary` (see [Findings first](#findings-first)); 0.4 was
not yet released then, so `summary` extended it rather than adding 0.5. A
released version gets a successor instead: 1.3.0 published 0.4, so version
0.5 (#1146) is the next. In 0.5 a binding that reads the same on both sides is
no row (see [Findings first](#findings-first)), so `rows` is shorter than
0.4's for the same change, and two optional fields are added. Top-level
`read_same`, present only when such an agent exists, has one entry per agent
whose bindings read the same but are not established: `agent`, `agent_source`
(spelled as a row's), `tools`, `doubts` (`construction`, `import_search`) and
per-side `uncertainty`. It claims that each named binding's compared meaning
was read from what is bound and is equal on both sides, and that its only
doubts are those two; it claims nothing about whether the agent holds it or
how it behaves at runtime. A row's `doubts`, present only on a binding whose
two sides read the same, names why that reading does not show it unchanged
(`definition_identity`, `settings`, `unclassified`). 0.5 is still
unreleased, so #1147 extends it rather than adding 0.6: every row also carries
`caveats` (`side`, `reason`, `at`), empty unless the row states its change
with whole-program doubts, so a stated `added`, `removed` or `changed` row may
now carry caveats and a consumer that read a stated row as established checks
them (see [Observed changes and their caveats](#observed-changes-and-their-caveats));
and the summary gains `counts.with_caveats`, `caveats[]`,
`findings[].caveats` and `findings[].tools[].caveats`, and lists the findings
that state a change first. #1148 extends it too: a row's side gains
`call_sites`, present only when a builder's caller supplies the agent's lists,
naming the calls that built the agent the row is about (see
[A builder's other callers](#a-builders-other-callers)). Neither version has a
published schema document yet (#1044).
This is a separate advisory
artifact from the existing host diff JSON and verifier receipt.

- `compared`: the selected supported source observations were compared. An
  unchanged submodule may still be named in `limits` (see below); it cannot
  carry a change, so it does not make the comparison `partial`.
- `partial`: a parse/discovery/binding gap remains, or a row carries a caveat.
  Gaps identify their source and agent where known. A row that was read on
  both sides and whose every reason is about the rest of the program states its
  change with those reasons as `caveats` (see
  [Observed changes and their caveats](#observed-changes-and-their-caveats));
  only other affected candidates become `change: not_established`
  rows, carrying `candidate_change` and per-side `uncertainty`; independent known
  additions/removals remain visible. A binding that reads the same on both
  sides, read from what is bound, is never a candidate: if its agent is
  uncertain, its agent's `read_same` entry names it with the reasons, and the
  comparison is `partial`. Unknown implementation evidence cannot hide
  an observed binding addition. Unattributed discovery bounds still cover the scope.
- `not_established`: neither side established a supported application agent.
- Exit 2: refs/materialization/input could not be read. This is not no change.

Every OpenAI Agents SDK `Agent(...)` construction in a file the scope reads is
either an observed agent or a named limit. An agent assigned to a plain name
is identified by that name (`assistant = Agent(...)` is `assistant`), as
before, so renaming its `name=` or moving it into a builder changes nothing.
Only a variable name assigned in more than one function or class body — two
builders' local `agent` — gives way to each agent's literal `name` or source
label, and a handoff to such a
variable is named by the agent it holds. Any other construction is identified
by its literal `name`: `return Agent(name="Quote", ...)` inside a factory
function, `self.agent = Agent(name="Held", ...)`, an agent inline in a list,
or `Agent("Positional")`. `Agent[Context](...)` is the same construction.

When that construction has no literal name, a unique source label identifies
it. A returned construction in `build` is `build@agent.py`; two builders'
local `agent` variables are `first.agent@agent.py` and `second.agent@agent.py`.
A class-held attribute is `Helper.self.agent@agent.py`, so moving its
construction between that class's methods keeps its identity. Other labels
use the enclosing functions and classes, the single assignment target when
present, and the file. An unassigned module construction is `Agent@agent.py`.
These are source identities; the reader does not evaluate a computed `name`.
No label uses a line number or an ordinal. If two constructions would receive
one label, or a label would collide with an existing identity in that file,
their correspondence is a named limit and their tools are not attributed.
If a source identity disappears and another identity appears in the same file,
their correspondence is ambiguous: affected rows are `not_established`,
not established additions and removals. A file move can also change a label's
file component. The same qualified source label at two unpaired paths names
that ambiguity even when the file moved with edits; it does not prove agent
correspondence.

What the reader cannot read is a named limit on the agent it concerns, so other
agents' rows in the file stand:

- one identity constructed at more than one site in a file with different
  tools or handoffs (two `return Agent(name="Quote", ...)` branches, or a
  literal `name` equal to another agent's variable) — the binding graph would
  merge them, so which construction binds which tool is not established;
  constructions that bind exactly the same tools and handoffs are one agent.
  A tool every such construction binds identically is still a row of that
  agent, beside the limit. The same holds for a Google ADK agent name: its
  constructions are one agent only when each binds the same tool definitions
  and handoffs and was read cleanly (no toolset, no `**`, no warning, no
  unresolved or non-literal `sub_agents`), as `root_agent` and a builder
  returning its twin do;
- a construction with `**` keyword unpacking or positional arguments after its
  name, which can carry `tools` or `handoffs`;
- an agent whose `tools`, `handoffs` or `mcp_servers` are changed after
  construction: assigned, extended or sliced (`agent.tools.append(...)`,
  `agent.tools = [...]`, `agent.tools[:] = ...`), `setattr`/`delattr` by name,
  or a handle taken on them (`t = agent.tools`) that is itself changed later —
  a handle only read, like `len(request.tools)`, is nothing. The changed value is read in
  the scope of the change (a change in place reaches every agent built from the
  same list object): an agent the reader constructed — directly, through
  `self.agent`, or through a module function that returns it — carries the
  limit; a value proven not to be an agent (`Settings()`, a literal,
  `type(...)()`, the instance's own `self.tools`) carries nothing; anything
  else is a limit on the file;
- a copy that passes its own `tools`, `handoffs` or `mcp_servers`
  (`agent.clone(tools=...)`, `dataclasses.replace(agent, tools=...)`,
  `copy.replace(...)`), wherever the original came from, unless the original
  is proven not to be an agent or the exact SDK clone route described below
  reads it. A copy passing only `**` is a limit only on a
  value known to be an agent. A copy that passes none of them keeps the
  original's tools, which the original's rows already compare, and is not a
  limit;
- an agent built from a subclass of the SDK's `Agent` defined in the same
  module, whose tools arrive through its constructor, including one made with
  `type("X", (Agent,), {})`.

A computed name alone does not prevent identification. Tool-list, constructor,
and handle checks still apply. A template method such as `self.get_tools()`
is still a named limit; this source-label step does not instantiate a base
class once for each concrete subclass or read its overridden method returns.

A module that is not read as an SDK source is still read for what can change
an agent without it: a capability-passing copy, and — once the module imports
anything from the scope, or is a Google ADK source, whose reader does not
follow a change after construction — a change to any object's tools, handoffs, MCP
servers or sub-agents, reached by an alias, a loop, a parameter or a call's
result as in an SDK file, unless the object is plainly not an agent (a literal,
or an instance of a class the scope defines that is not an `Agent` subclass).
A module that imports nothing from the scope has another library's `.tools`.
In any module, importing an SDK `Agent` subclass from the scope — `from core
import Assistant`, `core.Assistant` after `import core`, or through a package
that re-exports it with `from app.core import *` — is a limit; a subclass
nothing imports, a vendor class of the same name, or a name that only appears
in a string is not. Each is a limit on the module where it appears. The scope's
own package path counts as the scope (`from svc.app.x import …` under
`--scope svc/app`).

The Google ADK reader reads each `Agent(...)` / `LlmAgent(...)` call, not a
subclass's constructor. A class deriving from an ADK agent class (`class
Helper(LlmAgent)`, its base imported from `google.adk`, or a class deriving
from that one) is therefore a named limit where it is used: on the module that
defines it when that module names it again — a call, `functools.partial`, any
other reference, or a decorator that could build it — and that module's tool
surface is then not reported as enumerated to `scan` either; and on every other
module in the scope that imports it, as for an SDK subclass. A subclass nothing
uses, even one another unused subclass derives from, is not a limit. `scan`
reads one declared module, so a subclass used only in another module does not
affect it.

The census of copies, changes and subclasses runs only when some side's
discovery found an OpenAI Agents SDK or Google ADK source. Without one, no
agent is read on either side, and the result stays `not_established` rather
than turning `partial` over the repository's own `.tools` (a report builder's
`artifacts.tools.append(record)`). Every module is still parsed, and one that
cannot be is still a gap.

Not read at all: an `Agent` re-exported through a project module,
`functools.partial(Agent, ...)`, or a subclass defined outside the scope.

An agent one side observes is absent from the other only when that side's
file no longer names it. If the file still assigns or imports the agent's name
(`from factory import agent`, `agent = build()`), or passes it as `name=`,
through a construction the reader does not read (an `Agent` subclass, a
`.clone()`), that side records a gap for the agent and its rows are
`not_established`, never `removed` or `added`. A factory's own `return
Agent(name="assistant", ...)` is read under that literal name in the module
that builds it; it is a construction site of its own, not evidence about the
name the factory's result is assigned to. An agent referenced only in another
agent's `handoffs` is not an observed construction.

Test files never establish the application. A file under a `test` or `tests`
directory, a `test_*.py` or `*_test.py` module, `conftest.py`, `test.py` or
`tests.py` — matched case-sensitively and relative to the selected scope, the
convention discovery uses — is listed in each side's `excluded_tests`, printed
in the text output, and not read as an agent source: a test double's agent is
not the application's agent, so it cannot make a scope count as established,
and a test file's own defects (a tool defined twice, an unsupported framework,
a parse failure) are not the application's gaps. A product module that only
looks like a test is excluded too, which the printed list makes visible; the
import resolver still follows a tool the application imports from such a file.

A file that defines one tool name twice is a named limit on that name in that
file: no agent binds either definition, so every binding of the name there is
`not_established`, while the file's other tools, and every other file in the
scope, are still compared.

Framework identity follows the import, not the spelling. `Agent` and
`function_tool` are the OpenAI Agents SDK's only when imported from the absolute
`agents`/`openai_agents` package or not imported at all, resolved in the scope
that uses them, so an import in another function does not decide it; LiveKit's
`livekit.agents` exports the same names and is not read as the SDK, and a
relative `.agents` import is the project's own package.

Discovery is bounded by `--max-python-files` (default 1000) and a 2 MB per-Python
file limit. Partial discovery remains visible. The readers follow tools imported
from other modules inside the selected scope (next section) and identify tools
bound as objects ([below](#tools-bound-as-objects)); dynamic factories and
imports they cannot follow remain explicit reader limitations. It
does not support other application frameworks yet. Indirect helper effects,
runtime loading, deployed reachability and business authority are outside this
comparison. It grants no release or merge permission and cannot stand in for a
reviewed verifier base or qualification evidence.

## Tools imported from other modules

An agent often binds a function defined elsewhere in the repository:

```python
from . import memory_bank
from ..tools.shop import add_to_cart

root_agent = Agent(name="orchestrator", tools=[memory_bank.remember_firm_finding])
checkout_agent = Agent(name="checkout", tools=[add_to_cart])
```

Both readers follow such a reference to its definition: a name imported from a
sibling module or re-exported by a package's `__init__.py`, a module-qualified
`module.function`, a plain `alias = function`, and, for Google ADK,
`FunctionTool(imported_function)` / `LongRunningFunctionTool(...)`, including a
wrapper built in the imported module. The row then
shows the definition's own signature, location and implementation digest, and
adds `import_path`: each module read, the line of the binding followed, and that
module's SHA-256. `import_path` is evidence, not compared meaning — moving an
import is not a change. An OpenAI Agents SDK definition must carry the SDK's
`@function_tool`.

A Google ADK tool built by a factory is the function the factory wraps. A
factory call — `tool = create_tool()` bound once and unconditionally in the
agent's function or at a module's top level, or `tools=[create_tool()]` — is
read, never run, to the factory's one unconditional `return`:
`FunctionTool(inner)` / `LongRunningFunctionTool(inner)`, a plain function, a
name bound once to one of those, or another factory's call, up to four
factories deep. The function is one nested in the factory and defined before
the `return`, or one the factory's module binds; `import_path` records the
factory as a step, and the factory's code and the values each of this
agent's calls gives its parameters — what the tool's closure holds — are
part of its implementation digest: a literal, or a name or module attribute
bound once to one (a list, dict or set — at any depth, or through another
name — only when nothing else in its scope uses it, never a module's), a
function by its own code (not the helpers it calls, as for any tool), or a
parameter of the factory the call is made in, with the factory's defaults for
the rest. So
`make_sql_tool(readonly=False)` in place of `readonly=True` is a changed
tool, while spelling the same call otherwise (an alias, a keyword, the
default written out), a docstring, or another agent's call is not. A value
this read cannot name — a builder's parameter, a computed value — is named
as a limit on that agent's tool, with the arguments and where they are
given; a row appears, `not_established`, only when the calling module or the
factory changed — a value set from another module leaves only the limit. A
module constant the factory's own body reads is not part of it, as for any
function. A factory that returns from more than one place or
under a condition, calls itself, is decorated, a generator or `async`, a
wrapped function that is decorated, a parameter, defined more than once in its
file (a tool is known by its name there), or changed or handed on in the
factory (`inner.__name__ = ...` renames the tool, for a module function,
`impl.search` or a function-local import too), a tool changed or handed on
where it is bound (reading `tool.name`, listing it in a tools list, or
wrapping it in `FunctionTool(func=...)` is not), and a factory the repository
holds outside the scope stay named with why; any other call — a third-party
package, a class, a name bound twice — is what it was. A tools list built in
the agent's function — `tools = [a, b]` with `tools.append(c)`,
`.extend([...])`, `.insert(i, c)` or `tools += [...]` — is read member by
member up to the statement that builds the agent, which copies it; an addition
under a condition or in a loop before it is named on the agent, never read as
bound. A list used any other way is read as
[a tools list built by an expression](#tools-lists-built-by-an-expression) is.

The boundary is narrow. Only regular `.py` files inside the selected scope are
read, parsed with `ast` and never imported or run. Symbolic links are not
followed, and a module name must match a file's exact spelling. An absolute
module name is looked up from the importing file's directory and each parent up
to the scope, and — when the scope is itself a package — from the scope's
parent for names starting with the scope's own package name. A name has to be
bound exactly once, directly in the module body, in every module on the way; a
package's own `from . import submodule`, even under `if TYPE_CHECKING:`, names
that submodule. A module-level `__getattr__` is not evaluated: a tool reached
past one is, for `scan`, not counted as proven. The comparison takes the
submodule only when the hook is undecorated, never rebinds its parameter, and
every `return` it can reach for that name (one under `if name == "other":`
cannot) gives `importlib.import_module(f".{name}", __name__)` — with
`importlib` bound only by importing it — or the package's own `from . import
<name>`: the lazy-loading idioms. Otherwise the tool stays named with its row
`not_established`.

`import a.b` followed by `a.b.f` reads the submodule `a/b.py`, which is what
the import system guarantees after `a/__init__.py` runs, even when the package
binds a `b` of its own; several `import a.x` statements bind one package and
are not a rebinding. A reference is read where it is used: a function that
builds the agent and imports the name itself (`from support import lookup`
inside the builder) is followed through that import, like a module-level one,
and `nonlocal` follows the outer function's binding. A function defined inside
the builder, when it is the only definition of its name, is that nested
definition. A module-level agent binds what the module binds at top level (its
`def`, its import, its wrapper assignment), never a same-named `def` or wrapper
nested in some function. A parameter, another local assignment, or a name the
builder binds more than once is a named stop, never the module's binding. A
factory's own `toolset = McpToolset(...)` or `tool = FunctionTool(...)` is read
like a module-level one. Code that runs before the name is used is checked
for a reassignment: every module on the chain (the agent's own file included),
the `__init__.py` of every package enclosing one of them, and every in-scope
module those import (`import patches` in the agent's file, `from . import
impl` in a package). `tools.lookup = tools.dangerous`, `setattr(tools, ...)`,
or a reassignment there of an attribute named like a step of the chain on an
imported module makes that reference a named stop, and so does such a module
that cannot be read (a link, or a missing relative module not imported under
`except ImportError`). The defining module's own `registry.lookup = lookup`
hands the definition on and does not count (a reassignment through its own
import still does); an import under `typing`'s `if TYPE_CHECKING:` never runs
and is skipped; every location an ambiguous import could mean is read. Code
there that runs but is not read — a relative import above the scope, an
absolute import of a module the repository holds outside the scope (`from
svc.patches import …` or `from common.patches import …` with scope
`svc/app`), a relative module no file provides — keeps the tool named, with its
row `not_established` and that import in the reason. Whether an absolute import
is the repository's own code is read from the compared commit's tree (for
`scan`, from the checkout, or from the three directories above the scope when
there is none): a module or regular package at the repository root, under
`src/`, or under any directory between the root and the scope (`backend/common`
for scope `backend/app`) — except a module the interpreter loads before any
application code (`os`, `sys`), a standard-library name at a root that is
itself a regular package (a plain directory on the path does shadow it:
`backend/calendar.py` is the `calendar` that scope `backend/app` imports), and
the scope's own package on the way to it, which counts only when it holds the name imported
(`from agents import Agent` beside `app/agents/support` is the SDK) — a linked
or submodule entry the import spells, or a
directory without `__init__.py` that holds the submodule named — `agents/support/`
holding SDK apps is not the `agents` that `from agents import Agent` imports. The
scope spelled from one of those roots through a regular package
(`svc.app.tools` with scope `svc/app`) is read inside the scope. The
`__init__.py` of every package between the repository root and the scope, and
the modules each imports — every package on the way to one (`import
svc.lib.util` runs `svc/lib/__init__.py`) and each submodule named (`from
.hooks import patches`) — run before the scope's modules and are read for the
same reassignments. There a reassignment counts unless it sets one attribute
of another module file outside the scope (`registry.tools = []` with
`registry` a submodule its package binds nothing else under); a longer path
(`registry.tools.lookup`), a name imported from a module, or an alias of a
module (`_t = tools`) still counts. A module of the scope one of them imports
(`from .app import bootstrap`) is read like the chain's own. A change to
`__path__` there is a caveat, except `pkgutil.extend_path`. One of those
modules that cannot be read — a link included — is a caveat unless its import
is guarded or generated, and past 1024 modules the rest are one caveat. What
they import in turn, or import by name at run time
(`importlib.import_module("svc.patches")`), is not followed, and neither is a
change to `sys.path` or `sys.meta_path` that makes a same-named module elsewhere
the one imported. A module file
wins over a directory without `__init__.py` of the same name, as the import
system prefers it. `sys.modules` and
`globals()` are read by allow-list: a subscript, `get`, a membership test, a
comparison, iteration, a spread (`[*globals()]`, `**globals()`), a read-only
builtin, `pkgutil.iter_modules(__path__)` or a namespace keyword
(`get_type_hints(fn, globalns=globals())`) reads them; a store (`[...] =`,
`setdefault`, `update`, `patch.dict`, `setitem`, an attribute of
`sys.modules[...]`) is a named stop when its key names a module on the chain, a package above one, or
the framework's own modules — `__name__` plus a literal is that module's own
name — and nothing when it names another module; any other use (`mods =
sys.modules`, `|=`, `operator.setitem`, a computed key) is a caveat. A
module rebinding its own name through `globals()` or its own module object is
a reassignment of that name, whichever way it spells the object
(`sys.modules[__name__]`, `sys.modules.get(__name__)`,
`importlib.import_module(__name__)`, an alias of one, `globals` under another
name) or the store (an attribute, `__dict__[...]`, `vars(...)[...]`); a
computed `setattr`, the module object anywhere but an attribute, a plain alias,
a comparison or a reader (a container, a return, an annotated or conditional
alias, a walrus, a function), a store through `__dict__.update`, a frame's
`f_globals`, `builtins.globals` under another name, a function of the module's
own named like a reader, and a change to `__path__` are caveats. A local named
`globals` or `vars` is a variable, unless it rebinds the builtin itself. A package
hook is not trusted when the package rebinds `__name__`, `__getattr__` or
`__path__`, patches `importlib`, or stores into `sys.modules` or `globals()`
other than the idiom's own cache. A generated
`*_pb2` or `_version` module, an optional import, and an absolute import the
repository does not hold (a third-party package) are the read's boundary, and a
rebinding in a module none of these import is not looked for.
When the module binds a name more than once or only inside an `if`, the Google
ADK reader still names the same-named `def` or wrapper it found, for `scan`,
but that binding is never established: its row is `not_established` on
whichever side it is present, and so is the row of every tool the module's
bindings of that name could give the agent instead, each followed to its
definition (a function imported from outside the scope by its imported name) —
every one of the agent's rows when one of those cannot be followed or a
wildcard import could bind the name. `x = FunctionTool(func=x)` right after
`def x` wraps that `def`; it is not a guess.

An OpenAI Agents SDK `tools=NAME` or `handoffs=NAME` is read through the scope
that binds `NAME` where the agent is constructed: a builder's own list, a class
body's own list, or the module's. It is read only when that scope binds it
once, unconditionally, to a list [the expression reader](#tools-lists-built-by-an-expression)
reads, and every use of that binding in the module that binds it only reads
it: iterated, indexed, compared, tested, formatted, spread (`[*TOOLS, x]`),
handed to a read-only builtin, a standard-library reader (`json.dumps`) or a
logger's method — each proven by its binding, so a `print` imported from the
application or an `.info()` on its own object is not one — to an agent's (or a copy's)
own `tools=`, or to a function whose every use of that parameter is such a
read. A list method, `+=`, a `global` or `nonlocal` rebinding, a subscript
store, a second name (also through `x or y`), a tuple, a return, `*args`, or anything
in the module that reaches its names without spelling them (`globals()`,
`vars()`, `sys.modules`, importing the module by `__name__`) leaves it unread,
named with why. The names in a module-level list are read at module level, whatever
the function that builds the agent imports.

A reference that does not reach one definition stays an unresolved tool, named
with its reason (`Not resolved because …` in the gap) and scoped to each agent
that lists it: a module the scope does not contain, a relative import above the
scope, more than one matching module location, a name bound twice or only
inside an `if`/`try`, a wildcard import, an import cycle, a class or other
value, a parameter or local assignment of the enclosing scope, a symbolic link, a module that
does not parse, or more than 64 modules read. Two agents binding same-named
functions from different modules keep two tools. One agent binding two
different functions under one name binds neither, whatever their order in the
list; its rows for that name are `not_established`. For `scan`, a definition an
import reaches and another configured source also reads is one catalog tool,
when both spell the module's path the same way; a Google ADK source configured
as a directory records no file for its tools and is not matched. A source an
inventory completes keeps its own observation, so the completion joins it.

A row compares a definition's signature and implementation digest, not the
module it lives in: moving a function is not a change. So retargeting a binding
between two functions whose definitions are the same text in different modules
shows no row, even when the modules differ in what the function body refers to.

## Tools lists built by an expression

An agent's tools are often not written out in its construction:
`tools=[*FINANCE_TOOLS, *([prepare_handoff] if want_handoff else [])]`,
`tools=base_tools + (extra_tools or [])`, or a filter over another module's
list. An OpenAI Agents SDK or Google ADK agent's `tools=`, an SDK agent's
`handoffs=` and an ADK agent's `sub_agents=` are read member by member when
built from (#909):

- a list or tuple literal, each `*` spread spliced in;
- `a + b`;
- `a if c else b` and `a or b`: every branch that can be the value, each
  member *conditional* on the condition that selects it, or only the branch a
  constant condition, or an operand known to be empty or not, selects;
- a comprehension that keeps its elements (`[t for t in TOOLS if keep(t)]`)
  and `filter(f, TOOLS)`: the members of `TOOLS`, each shown as held only
  when the filter keeps it. The filter is not evaluated, so the list may hold
  fewer;
- `list(...)`, `tuple(...)` and `sorted(...)` of one of these;
- a name bound once to one of these — in the builder or at module level, and
  through a repository-local import to the module that builds the list, whose
  members are then read by that module's names. A binding inside a branch, a
  loop or an `except` is read only by code in the same block; one inside
  `with` or a `try` body is read as unconditional.

A name is looked up where Python evaluates it: a default, decorator or
annotation in the scope around its definition, a comprehension's first
iterable around the comprehension. It is read only while nothing can change
the list after it is built: no use in its own module but a read, by the rule
for `tools=NAME` above; no change through an agent built with it
(`helper.tools.append(x)`); no wildcard import after it; and no change in a
module the import passes through or a package above the list's module, which
run first. A change made from a module the import never passes through is not
looked for. Anything else is named where it is, on the agent it belongs to,
with why — a call (`get_tools()`), a parameter whose closed caller set is not
established, `self.tools`, a comprehension that builds new elements, a name
bound twice or changed in place, nesting deeper than 16 levels, or more than
1,000 members:

```text
OpenAI Agents SDK agent 'finance' at agent.py:4 has a tools list it reads only in part;
its binding graph is incomplete. Not read: a call to `plugin_tools`, whose result is not
read (agent.py:4).
```

The agent stays incomplete, so the answer is never `compared`, but the members
that were read are still compared: a tool both sides bind keeps its `changed`
row, and nothing a part not read holds is reported as removed. A member another
module's list names is read by that module's names, and never bound by its
spelling alone: an unresolved one is a named limit, and a handoff spelled like
an agent this module builds is not taken for that agent. Nothing is imported or
run. A Google ADK `tools=` or `sub_agents=` list that came through a name, or
from another module, is not counted by `scan` as a proven surface, because
another module could change it; a literal spread into a literal is.

For `diff --application` only, OpenAI Agents SDK clones with uniquely bound
local source agents are read as
independent agents. A literal `name=` override identifies the clone; otherwise
its identity combines the source identity with a qualified construction label,
without a line number. Competing labels or identities remain ambiguous. The
reader follows at most eight clone hops to a direct SDK `Agent` construction.
An imported, custom-instance or otherwise unidentified receiver remains unread.

A clone inherits `tools`, `handoffs` and `mcp_servers` when it omits the field,
and reads an explicit override through the same list resolver. A single literal
filter `[t for t in source.tools if t.name == "read"]` selects only tool names
the SDK reader established for function tools. Object-tool display names are
not runtime names; such a filter remains unread. Other filters retain their
source condition.
Source, method, shared members and returned handles must retain their existing
constructor and ownership proofs. Replacing a field, changing a shared list or
handing a handle to unread code refuses the read. The SDK makes a shallow copy;
these agents can still share the same list and entries. See the
[SDK clone reference](https://openai.github.io/openai-agents-python/ref/agent/#agents.agent.Agent.clone).

A clone row can also carry `agent_settings`: a recognized literal
`tool_use_behavior`, and `tool_choice` from an inline SDK
`ModelSettings(tool_choice="auto"|"required"|"none")`. These are facts read from
the source, not bindings or verified runtime behavior. `tool_choice="none"`
keeps tools declared and states that this setting disallows their use. A
setting change can produce a `changed` row without adding or removing tools.
Unknown settings acquire no inferred value. These optional fields extend the
application comparison `0.4` document; they do not add merge authority.
An explicit model override without `model_settings` supplies no inherited
`tool_choice` fact, because SDK model defaults can change; its setting remains
uncertain on the affected rows. Conflicting
constructions keep their settings uncertain. A clone's construction label is
retained separately from its name: replacing the clone at that site with an
unread factory does not establish that its bindings were removed.
The same guard covers an assigned object or import bound at that source site.

Caller arguments can reach a module-level builder's construction inside
`if` or `else`. The row carries both the caller's condition and the
construction's condition as source text. A statically unreachable branch,
loop, handler, nested builder or method remains a named limit. Calls from
different sites retain their own lists and construction locations; no
condition is evaluated as a runtime result.

A capability field of an already identified agent (`base.tools`, SDK
`base.handoffs`, or ADK `base.sub_agents`) can provide another construction's
list. The reader uses the existing strict instance, constructor and retained
handle proofs before following the original constructor argument. A changed
field or an escaping handle is refused. An ordinary object's field, an
unknown custom instance's `self.tools`, and template-method overrides remain
named limits. This step does not expand a base class once per subclass.

A member held only under a condition carries it on its row's side as
`bound_when`, one entry per way it gets in, each built from the conditions'
source text (`` `wanted` ``, `` not `wanted` ``, `` `extra` is empty ``,
`` the filter `keep(t)` keeps it ``, joined by `and`):

```text
ADDED  finance → prepare_finance_handoff
  before: no observed binding
  after: prepare_finance_handoff(note) at app/Agent/financeAgent.py:100
    bound only when `want_handoff_tool`
```

A conditional member is never shown as unconditional, and a tool the list also
holds unconditionally has no `bound_when`. A condition is compared whole, never
shortened. When only the condition changed (`if handoffs` → `if
want_handoff_tool`, or a conditional member made unconditional), the row is
`changed`, and its `why` names both conditions: they are read, never evaluated,
so whether the agent now holds the tool more or less often is not established.
When a part of the agent's list was not read, or the agent is constructed more
than once differently, the row is `not_established` instead: the unread part
may hold the tool another way.

## Tools bound as objects

Some capabilities are bound as objects, not as functions (#910): a remote MCP
server, another agent exposed as a tool, a tool the framework hosts. Each is a
binding of its agent, identified by what it is:

| Kind | Read from | `object` |
| --- | --- | --- |
| MCP server or toolset | Google ADK `McpToolset` / `MCPToolset`; OpenAI Agents SDK `MCPServerStdio`, `MCPServerSse`, `MCPServerStreamableHttp` in `mcp_servers=` | `transport`; the URL's `host` or the `command`'s file name; `credential_sources`; `tool_filter`; `endpoint_sha256` |
| Agent as a tool | SDK `agent.as_tool(...)`; ADK `AgentTool(agent=...)` | the wrapped `agent` and the `tool` name; `agent_class` when ADK wraps another kind of agent (`RemoteA2aAgent`, a workflow agent) |
| Hosted or built-in tool | SDK `WebSearchTool`, `FileSearchTool`, `CodeInterpreterTool`, `ComputerTool`; ADK `google_search`, `built_in_code_execution`, `load_memory` | the `tool`; a hosted tool's argument names and a digest of their values |
| Function wrapped as a value | SDK `function_tool(f)` (ADK's `FunctionTool(func=f)` [above](#tools-imported-from-other-modules)) | none: the row is the function's, as for a decorated one; the wrapper's other arguments (`needs_approval=`) are part of its implementation digest |

```text
ADDED  cinescout_phase1 → parallel_search
  before: no observed binding
  after: parallel_search at app/agent.py:31
    MCP server (McpToolset, streamable_http); host env PARALLEL_MCP_URL or search.parallel.ai; tool filter ["web_fetch", "web_search"]; endpoint digest e262dcaf6404 at app/agent.py:21
      credential: env PARALLEL_API_KEY → header Authorization
```

The row's name is the tool's own name (`generate_blog_content`,
`load_memory`, `WebSearchTool`), or for an MCP server its `name=`, the variable
it is bound to, the helper call it comes from (`create_toolset()`), or its
class and place in the list (`MCPServerStdio#1`). Its `object` is the compared
meaning: a different host, command, transport, credential name, filter, wrapped
agent or tool name is a `changed` row, and adding one is `added`. Where it is
built is evidence (`definition`), so moving it, or importing the same class
from another module of the framework, is not a change. A tool's description,
which tells the model about it, is not part of it.

Nothing credential-shaped is printed. A host is shown, never a URL's path or
query; a header, query key or a stdio server's `env` entry with a secret's name
is a `credential_sources` entry naming the environment variables its value is
made from (#872's rules), or `literal: true` with no value. A path, query,
header value or command argument changes `endpoint_sha256`, a digest, and
nothing else; a command's file name shaped like a key is withheld, as a URL's
path piece is. Values are read as a tool's reach reads them — module constants
through imports, `os.getenv` with its default, a repository helper's return —
and an attribute of a plain class instance built with no arguments
(`settings.url` after `settings = Settings()`, a dataclass with no base, no
constructor of its own and nothing storing into that attribute) is the class
body's default. A pydantic settings class is not read: it reads the
environment by field name. A value from a module-level dict is not taken as
written, as for a tool's reach.

Identity is the import. A name is a built-in, and a call one of these classes,
only when its one binding where it is used is an absolute import of the
framework's package that no file in the read scope or the repository provides
and nothing in the scope stores into. A same-named local function, a shadowed
or reassigned import, a module-level import under `if TYPE_CHECKING:` or `try:`, a vendored
`google/adk` package and another package's `load_memory` are not. A repository
helper that returns one of these from its one unconditional `return` (its last
statement; not decorated, `async` or a generator) is followed, up to eight
steps deep, with its parameters bound to the caller's arguments: OpenCMO's
`_multi_channel_tool(blog_expert, tool_name="generate_blog_content", ...)`
is an agent tool wrapping `blog_expert`. Any other helper stays what it was, a
named limit. An object changed after it is built — an attribute set
(`toolset.tool_filter = [...]`) or changed through a method
(`toolset.tool_filter.append(...)`), or its name rebound from a nested
function — is a named limit.

What is not read is never guessed. An `.as_tool` whose receiver is not an
agent the reader identifies, or whose `tool_name` is not a literal, an
`AgentTool` whose agent has no literal name, and an `mcp_servers=` member that is
not an MCP server are named on the agent, which stays incomplete. A part of an
object's identity the read cannot name — a host from a builder's parameter,
headers built elsewhere, a computed filter — leaves the binding present and its
addition or removal established, but names the part in a limit (the comparison
is `partial`), and a change to that object is `not_established`, never
`changed`. An SDK agent's `mcp_servers=` is read as its `tools=` is, member by
member; a part it cannot read is named.

These are read for `diff --application` only. `scan` reads what it read
before, so no catalog, check or report changes.

## What a bound tool reaches

A signature says what the model may pass, not what the call does. Each
`before`/`after` side of a function tool also carries `reach`: the outbound
HTTP calls the tool's own code makes, and what it reaches beyond HTTP (see
[below](#what-a-bound-tool-reaches-beyond-http)). It is read statically from
the function and the repository helpers it calls, up to three helper calls
deep.

```text
ADDED  tensorflow_pr_review_agent → submit_pr_code_review
  after: submit_pr_code_review(pr_number, overall_assessment, summary_comment, inline_comments) -> dict[str, Any] at pr_review_agent/agent/agent.py:591
    implementation: pr_review_agent/agent/agent.py:140 (f4919a519638)
    reaches: POST https://api.github.com/repos/{env OWNER}/{env REPO}/pulls/{pr_number}/reviews at pr_review_agent/agent/utils.py:172 via pr_review_agent/agent/agent.py:190 post_pull_request_review, and 1 more call site
      field event ∈ {APPROVE, COMMENT, REQUEST_CHANGES}, decided by overall_assessment
      model-supplied: inline_comments → field comments; overall_assessment → field event; pr_number → url; summary_comment → field body; inline_comments → field body
      credential: env GITHUB_TOKEN → header Authorization
    effect: write (structural evidence: outbound call at pr_review_agent/agent/utils.py:172)
    reach limit: pr_review_agent/agent/agent.py:165 calls ….get ('_PREFETCHED_PR_DETAILS' is bound more than once in agent.py (lines 51, 55)), which is not read
```

What each call records:

- **The method and the URL.** Calls through `requests`, `httpx`, an `aiohttp`
  session and `urllib.request.urlopen` are read, including a
  `requests.Session()` or `httpx.Client(base_url=...)` built in the function or
  at module level. The URL is a template. Each part is a literal, a tool
  parameter (`{pr_number}`), an environment variable (`{env OWNER}`), or `{…}`
  for a part the read cannot name. Module constants are followed through
  imports.
- **Request fields** (`json=`, `data=`). A field is one of:
  - a literal value, printed only when it is a number or a word without
    digits and the field's name does not suggest a secret (`pass`, `token`,
    `key`, …); any other literal is `literal: true`;
  - the literals it is chosen from, with the parameters that decide
    (`field event ∈ {…}, decided by overall_assessment`);
  - the parameters or environment variables it is made from.
- **`model_supplied`.** Which parameters the model supplies flow into the URL,
  method, query, fields or headers. A parameter the framework injects, such as
  a tool or run context, is not model input, and neither is a parameter the
  function overwrites before reading it (`pr_number = int(os.environ[...])`).
- **`credential_sources`.** For a credential-named header (`Authorization`,
  `X-Api-Key`, `Cookie`, …), `auth=`, a secret-named query key or field, or a
  value spliced into a URL's userinfo (names are matched by whole word, so
  `max_tokens` and `Idempotency-Key` are not credentials), these are the environment variables its
  value is made from, by name only. A hard-coded credential, or a literal
  default (`os.getenv("KEY", "sk-test")`), is reported as `literal: true`, and
  its value is never printed. A value fetched at run time is `computed`. In a
  printed URL, a query value is shown only when it is a short lowercase word
  or a number (or a date, or a list of words). A token-shaped path piece after
  the host is withheld: a run of 20 characters, or of 7 with letters and at
  least two digits, so `us-central1` stays readable. So is the whole path of a
  webhook or bot URL except its method name
  (`hooks.slack.com/services/[REDACTED:sensitive_field]/…`). These are shapes,
  not proof: a secret spelled like an ordinary word in an ordinary place can
  still print, as it already appears in the source.
- **GraphQL.** For a call to a GraphQL endpoint (the URL, or the variable it
  comes from, says `graphql`), this records whether the literal `query`
  document defines a query or a mutation. Transport is not effect: a query
  sent over POST reads. A `query` field elsewhere (SQL, LogQL) is a plain POST.

Each side also carries `effect_evidence`: the existing semantic assessment of
the tool (see [effect evidence](effect-evidence.md)), with the reach as one
more structural source, `source_http_call`. It gives the conservative effect,
the evidence status and the claims.

- **Write or destructive.** A POST, PUT or PATCH call, or a GraphQL mutation,
  supports `write`; a DELETE supports `destructive`. It does so whatever else
  the tool does.
- **Read.** A tool is said to read only when all of these hold:
  - it makes at least one outbound call, and every outbound call reads (GET,
    HEAD, OPTIONS or a GraphQL query);
  - every call the tool makes was followed, and none of them is a limit.
- **Limits.** The read passes over only calls with no effect outside the
  process:
  - a closed list of builtins, and functions such as `json`, `re`, `os.path`
    and `logging`;
  - read-only methods (`get`, `strip`, `json`, …) on plain data (an
    environment value, a model argument with a JSON type, or a list or dict
    holding only those) or on an object one of those libraries returned (an
    HTTP response, a regex match, a date). What such a method returns is plain
    data only when what it reads is: `CLIENTS.values()` hands back clients;
  - list and dict changes (`append`, `update`, …) on the function's own
    containers or on plain data.

  Every other call is a `reach.limits[]` entry with its location, and the tool
  is then not said to read. That includes:
  - a library function, `open`, and a method on an object the read cannot
    name (a repository class's `get` may POST);
  - a helper beyond the bound or outside the scope;
  - a decorator the read cannot see into;
  - a store into an object it cannot name (`cache[key] = value` on a redis
    client), or an attribute set on something the function did not build
    (`r.method = "DELETE"` on a request passed in).

  A repository function handed to another call (`sorted(items, key=helper)`)
  is read as called. So is one set as a request's or client's hook or auth
  (`hooks={"response": [audit]}`, httpx `event_hooks`, `session.auth = sign`),
  since it runs on every request. Any other function that a passed-over call
  runs is a limit: `map(es.delete, ids)`, a `key=` that is not a builtin,
  `iter(queue.pop, None)`. A request's changes after it is built are read: its
  `data`, its headers, and a method set on it, which leaves the method unread.
  Setting anything on a client other than its transport settings (headers,
  auth, timeouts, proxies, …) — `session.request = send` — is a limit.
  Options spread into a call (`requests.get(url, **opts)`) are read one by one.

  Five rules bound what `read` can rest on:
  - **A call through a client or request built elsewhere is a limit.** A
    module-level, imported or factory-made client (`SESSION.get(...)`), or a
    module-level `urllib` request (`urlopen(PURGE)`), can be configured
    anywhere. So only a direct library call (`requests.get`), or a client or
    request the same function constructs, can support `read`. Its hooks and
    auth are still read, so a write they make is still found.
  - **A value read out of a module-level dict is never taken as written.**
    Any code may change such a dict, through routes a static read cannot
    bound: a helper two calls away, `*args`, an accessor, a loop. So
    `CONFIG["method"]`, `QUERIES["viewer"]` or `HANDLERS["drop"]` is unknown,
    and cannot support `read`. So is a value read out of a copy of one
    (`{**DEFAULTS}`, `config.update(DEFAULTS)`). A dict the tool's own
    function builds from literals is read as written.
  - **A module-level constant or function rebound elsewhere is unknown.**
    Every attribute and `setattr` name the scope stores under is collected
    (`agent_config.METHOD = "DELETE"`, `helpers.fetch = purge`), whatever the
    store goes through: an import in a function, a dotted import, an alias or
    a parameter. So is every module whose namespace is changed under names
    the read cannot see. That covers a computed `setattr`, `vars(m)`,
    `m.__dict__`, `globals()`, `exec` or `eval`, and `sys.modules[...]`
    (replaced, or its `__class__` swapped). It also covers a namespace
    handed to a call that is not a known reader
    (`code.interact(local=vars(m))`). What the changed object may be is
    followed:
    - through names, closures, `global` and `nonlocal`;
    - through parameters and their defaults, however many helpers deep;
    - through what a function returns, and through displays, loops and
      `.values()`;
    - back to an `import`, `sys.modules[...]`, `importlib.import_module`,
      `__import__` or `globals()`.

    Any other object is taken as not a module: a call's result, an ORM row,
    an instance attribute. So `setattr(user, field, value)` withholds
    nothing. A module is also tracked when it is kept where it is not
    followed, in a container, an attribute, a class attribute, or a call the
    scope does not define (`Holder(config)`, `SimpleNamespace(m=config)`).
    If any namespace change in the scope goes to an object the scan does
    not follow, every module kept that way is unknown. Every value from
    module scope is unknown in these cases:
    - a namespace change the scan cannot tie to one module, such as a
      computed `sys.modules[name]` store, or a frame's `f_globals`;
    - a lambda, or a function passed on as a value (a callback,
      `functools.partial`, an import hook), that changes its argument's
      namespace. A library may hand it any module. A function used only as
      a decorator (`@tag`, or returned by a factory used only as
      `@tag(...)`) is handed definitions, never a module;
    - a file the scan cannot read, or a scope past its 2000-file bound.

    A module-level name another file imports is followed to what it holds:
    an alias (`import config as settings_module`, `CONFIG = config`, a tuple)
    is that module, and so is a name a star import may bind. A module held in
    a container there (`SETTINGS_MODULES = [config]`), or returned by a
    module's `__getattr__`, is also kept. Any other imported name that is no
    module file of the scope is an object the scan does not follow. `del sys.modules[name]` only makes the next import read the module
    again. A module registered lazily under its own name and spec
    (`module_from_spec(find_spec(name))`) is itself. A builtin rebound
    anywhere in the scope (`builtins.print = send_log`,
    `builtins.__dict__["print"] = …`) is not read as the builtin. A library
    function the read takes as pure and replaced anywhere in the scope
    (`json.dumps = audited`, `logging.Logger.info = …`, `setattr(re, "sub", …)`)
    is a limit where the tool calls it, however the module was reached
    (`sys.modules["json"]`, `import_module("json")`, an alias, a helper's
    parameter). So is a method replaced on a library class
    (`pathlib.Path.read_text = …`) where the tool calls it on such an object.

    A value the tool takes from module scope under such a name, or from such
    a module, is unknown. Stores through a method's own `self` change an
    instance and are not collected. Two unrelated uses of one name only ever
    withhold a value.
  - **State a closure shares is not taken as written.** A dict the tool reads
    from an enclosing function (an ADK factory's `state = {...}`) outlives
    one call, so what is read out of it is unknown. A name a function
    nested in that enclosing function rebinds (`nonlocal method`) or stores
    into (`state["method"] = "DELETE"`) is unknown too, whichever of its
    closures is the tool.
  - **A patch to an HTTP library anywhere in the scope is a limit** on every
    tool that sends: a store into `requests`, `httpx`, `urllib3`, `http`,
    `socket` or the like (`requests.get = logged_get`,
    `setattr(requests, …)`, `sys.modules["requests"].get = …`, or through an
    alias or a helper's parameter, a client class's method included), and a
    call that installs or instruments the
    stack (`install_opener`, `patch_all`, `ddtrace.patch(…)`,
    `instrument_requests()`), in any file outside tests, inside a function or
    not. A setting stored as a plain value (`DEFAULT_RETRIES = 3`, a class's
    `timeout` or `max_retries`) and a retrying transport or adapter are not
    patches. A class's other attributes are, even as a plain value
    (`urllib.request.Request.method = "DELETE"`). So is any attribute but a
    tuning one stored on a class reached through an object or its bases
    (`req.__class__.method = …`, `type(req)`, `Sub.__mro__[1]`, through an
    alias, a loop or a helper too), unless it is the method's own class
    (`type(self)`). A patch is followed however its library was reached:
    through another module's attribute or a class's (`agent.requests.get = …`,
    `clients.Http.lib.get = …`, an import in a class body, re-exported
    relatively or with `*`), kept
    on an object, `self` or one built around it and patched by name
    (`http.module.get = …`, `self.http.get = …`,
    `Holder(urllib.request).module.Request.method = …`, a method the stack
    sends through such as `Session.prepare_request`, one of its classes
    however reached), kept in a container, under another attribute or a
    property, set with `setattr` or `__dict__`, or passed through a call
    (`typing.cast(type, requests.Session).request = …`), or through
    `mock.patch.multiple`, `patch.object` under any alias and `wrapt`'s
    wrappers. A function of the stack handed along
    (`asyncio.to_thread(requests.get, url)`), a constant and an exception
    are not the stack kept. A chain of re-exports too long to follow counts
    as any module. A file the scan cannot
    read is named. A patch outside the compared scope is not seen, nor is code run
    from a string (`exec`, `eval`): 13 of the 99 corpus scopes run an interpreter
    or a calculator that way, so failing closed there would limit most of them. A recursive call with other arguments is followed twice as called,
  then once with every parameter unnamed. Past 24 outbound calls, the rest
  are not listed but still count for the effect.
- **Unread method or document.** When a request method or a GraphQL document is
  not a literal, it is a limit, and that call supports no effect.

### What a bound tool reaches beyond HTTP

Most tools do their work somewhere other than an HTTP endpoint. `reach.effects`
names what the tool's own code (and the same helpers, within the same bound)
reaches through a recognised library, by its import, never by a name alone:

```text
ADDED  Finance_Agent_Preflight → load_service_catalog
  after: load_service_catalog() -> dict at app/Agent/financeAgent.py:117
    implementation: app/tools/FinanceAgent/tools.py:48 (418c97358c98)
    reaches: database read SELECT (postgresql, psycopg2 cursor.execute) at app/database/repository.py:80 via app/tools/FinanceAgent/tools.py:56 get_services → app/tools/FinanceAgent/finance_data.py:71 _fetch → app/tools/FinanceAgent/finance_data.py:40 query_db
      host: aws-0-ap-southeast-1.pooler.supabase.com, env SUPABASE_DB_HOST
      credential: env SUPABASE_DB_PASSWORD, env SUPABASE_PASSWORD → keyword password
    effect: write (provisional: unknown effect)
    reach limit: app/tools/FinanceAgent/tools.py:56 calls asyncio.to_thread, which is not read
    reach limit: app/database/repository.py:73 calls init_db_pool, more than 3 helper calls from the tool; not read
    reach limit: app/database/repository.py:80 the SELECT statement splices in a value the read does not name; a further statement in it is not read
```

The query reads Postgres; the tool is still not said to read, because other
calls stay unread and the statement splices in a table name from a module-level
dict.

| Family | Recognised | Operation |
| --- | --- | --- |
| `database` | `sqlite3`, `psycopg2` (and its pools), `psycopg`, `asyncpg`, `pymysql`, SQLAlchemy engines, connections, sessions and queries, `pymongo`, `redis` | A literal SQL statement decides: `SELECT` (and `WITH`, `VALUES`, `SHOW`, `EXPLAIN`) reads, `INSERT`/`UPDATE`/`DELETE`/DDL writes. SQLAlchemy's `select()`/`insert()`/`update()`/`delete()` decide as their statement; `session.add` and `query.delete` write. MongoDB and Redis methods by their table (`find` reads, `insert_one` writes, an aggregation with `$out` or `$merge` writes). |
| `process` | `subprocess.run`/`call`/`check_call`/`check_output`/`Popen`, `os.system`, `os.popen`, `os.exec*`, `os.spawn*`, `os.posix_spawn*`, `asyncio.create_subprocess_*` | `execute`, naming the literal program by its file name. |
| `filesystem` | `open` (and `io.open`, `Path.open`), `pathlib.Path` reads and writes, `shutil` copies, moves and `rmtree`, `os.remove` and the like, `os.listdir`/`walk`/`scandir`/`stat` | A literal mode with `w`, `a`, `x` or `+` writes, any other reads; `Path.write_*`, `touch`, `unlink`, `rename` write; `read_*`, `glob` read. |
| `cloud` | `boto3` clients and resources, `google.cloud` `storage`, `firestore` and `bigquery`, Vertex AI Memory Bank (`vertexai.Client(...).agent_engines.memories`, ADK's `VertexAiMemoryBankService`, the synchronous `google.cloud.aiplatform_v1beta1.MemoryBankServiceClient`) | boto3 by the operation's verb (`get_`, `list_`, `describe_`, `head_` read; `put_`, `create_`, `delete_`, `update_`, `upload_` write); the Google clients and Memory Bank by their tables (`retrieve` reads, `generate` writes). |
| `messaging` | `smtplib`, `slack_sdk` (`WebClient`, `WebhookClient`), `twilio` | Sending writes; a Slack read method (`conversations_history`) reads. |

The synchronous `aiplatform_v1beta1` Memory Bank client is recognised at its
root export and `services.memory_bank_service` export. Its selected table
reads `retrieve_memories`, `get_memory` and `list_memories`, and writes
`generate_memories`, `create_memory`, `update_memory` and `delete_memory`.
The table follows the [Google client reference](https://docs.cloud.google.com/python/docs/reference/aiplatform/latest/google.cloud.aiplatform_v1beta1.services.memory_bank_service.MemoryBankServiceClient).
Resource targets come from a literal string in `parent`, `name`, or an update's `memory.name`,
either as explicit keywords or an inline request dictionary with literal keys.
An update's nested memory dictionary must also be inline. Dictionary keys
follow Python's last-value rule. Conflicting call arguments, dictionary
spreads, request aliases, dynamic resource values and unread requests do not
supply a target and retain a reading limit. Methods outside
this table stay unknown. A repository wrapper named `MemoryBank.from_env()`
is not identified by its name and remains subject to the existing helper and
object-state limits. This increment claims no corpus score or complete wrapper
coverage.

Each entry has `family`, `operation` (`read`, `write`, `execute` or `unknown`),
`library`, `call` (the function, or the object's role and method:
`cursor.execute`), `at` and `via`, and, where they are known:

- `target`: the program, the table, the bucket, collection or Redis key, or a
  path. A path is printed only relative: an absolute or home path, or one that
  climbs out (`..`), is withheld, and so is any piece shaped like a key. A name
  is printed only when it is plainly a name.
- `statement`: a SQL statement's leading keyword. The statement itself is
  never printed: `value_sha256` digests it, and digests a command's arguments
  and any withheld target.
- `service`: the database engine (`postgresql`, read off the library or a
  SQLAlchemy URL's dialect), the boto3 service, `storage`, `memory_bank`,
  `smtp`, `slack`.
- `host` and `credential_sources`: read off the client's construction as a
  request's are. A connection string's password is `literal: true`, never
  printed.
- `model_supplied`: the parameters that flow into the command, the statement,
  its parameters, the path or the call's arguments.

What an effect supports:

- An effect that writes supports `write`; running a process supports
  `code_execution`; sending a message supports `external_communication`. Each
  is a `source_library_call` claim in `effect_evidence`.
- `read` still needs everything the tool reaches, HTTP calls and effects alike,
  to read, and nothing unresolved, exactly as above.
- A library call outside the tables is a limit, as before. A method of a
  recognised object outside its table is an effect with operation `unknown`,
  and a limit: the family is established, the direction is not. So is a SQL
  statement or file mode that is not a literal.
- A `SELECT` reads only when nothing after its keyword could write: no
  writing word (`SELECT … INTO` creates a table), one statement, and no
  function call outside a list of SQL's own read functions
  (`SELECT setval(…)` writes). A statement that splices in a value the read
  does not name is a read, and a limit: a further statement could be spliced
  in.
- A database, cloud or messaging object built outside the function that reads
  through it, or built with an argument the read does not see into (a factory
  class), is named as a limit on that read, as an HTTP client built elsewhere
  is: its configuration can add hooks. A file or process opened elsewhere (a
  module's log file) has its writes named where the tool makes them, and a
  `print(..., file=…)` writes to its file.
- A module global set only by its own module's functions, each time to `None`
  or the same kind of recognised object (the lazy pool pattern), holds that
  object; nothing else in the scope may store into that name.
- What a helper returns is read one call past the helper bound, so a pool a
  fourth helper builds is still named; the call itself stays a limit.
- A name-alike is not the library: a repository module or function spelled
  `subprocess`, `open` or `connect`, another library's `run` or `WebClient`,
  or a library function replaced anywhere in the scope.

A repository class that wraps one of these libraries is not followed into: a
method called on its instance stays a named limit.

`reach` and `effect_evidence` are evidence, not compared meaning. A helper's
changed endpoint does not make a binding `changed` on its own, and neither
field is a verdict or a risk score. The read never runs the code or fetches, so
a URL built from a response stays `{…}`.

When one Google ADK agent name is constructed more than once in a module, each
row's `binding_location` names the first construction, in line order, that
lists the tool, and `construction_sites` lists every construction that does.
When the constructions differ, which one runs is not established, so the agent
stays a named limit; identical constructions are one agent.

## Evidence identity and recovery

`coverage_gaps` records each gap's source/agent/tool and whether it affects
binding presence or only the implementation. Locations are relative to that
side's selected scope. A partial result with no rows is not a no-change answer.
Reader gaps are scoped to their input file unless typed agent evidence narrows
them further; this does not infer cross-module bindings by matching names — a
cross-module binding exists only where an import chain reaches its definition.

Implementation digests hash the resolved function's AST, including defaults
and decorators, excluding source positions and its leading docstring. Empty
AST fields are retained on Python 3.13+ to match 3.12. Digests are qualified by
the emitted engine/Python identity, not promised across arbitrary future AST
schema changes. `comparison_id` is SHA-256 over the **sanitized** published
object with that key removed, encoded as UTF-8 JSON with sorted keys,
`separators=(",", ":")` and `ensure_ascii=True`; readers can recompute it.

Each side materializes only its selected scope through the existing verified
Git materializer, which retains symlinks and containment checks. The default
root scope goes through the same scoped materializer, so it packs the tree
rather than the history.

### Links and submodules

A symlink anywhere in the tree is recreated as the link it is, never refused
and never read through. Every link under the scope is censused, including one
that resolves to nothing, and what it can hide decides what it is:

- A link Python discovery would not read changes nothing, as in a checkout:
  `CLAUDE.md -> AGENTS.md`, or a linked `.claude/skills/…` directory whose
  target the scope already reads at its own path.
- A `*.py` link whose target is a Python input the scope already reads is
  compared at that target's path. Any other `*.py` link — dangling, leaving
  the scope or the repository, or landing on something that is not a Python
  input — is a coverage gap over the link's own path
  (`Linked Python input: agent.py`), so replacing `agent.py` with a dangling
  link is `not_established`, never a removal.
- A link to a directory outside the scope that holds Python is a gap over the
  link's path (`Linked directory holds Python outside the scope: lib`).
- A link that resolves to nothing in the repository (dangling, absolute, or
  leaving the tree) is a gap only where the other side reads source at or
  beneath its path (`Linked input resolves outside the tree: tools`). An
  unchanged `agent/VERSION -> ../../VERSION` beside the application changes
  nothing.

A selected scope that is itself a link is refused (exit 2).

A submodule's content is in another repository. The comparison never fetches
it and materializes its gitlink as the empty directory a checkout without
`--recurse-submodules` leaves. The same gitlink commit on both sides is the
same content, so it is named in both sides' `limits` —
`Submodule content is not read (unchanged commit 85b71d7ecd4f): vendor/core` —
and nothing more. An added, removed or moved gitlink is a coverage gap over its
path on each side that has it, so the comparison is `partial`, and a binding
the other side holds at that path is `not_established` rather than added or
removed. A gitlink at the selected scope itself covers the whole scope
(`…: the selected scope`).

Partial clones
with unfetched objects exit 2 with `objects_missing`, name the affected side,
and provide the existing `git fetch --refetch --no-filter <remote>` recovery.
The comparison never runs that fetch. Other configuration/materialization errors
use `config_error`; malformed reader inputs use `input_parse_error` in agent mode.
