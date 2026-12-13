"""Part 1's table of list changes, with the evidence search asked first (#1147, part 2).

``test_application_list_changes`` settles each shape from what the readers alone
leave it. Here the search has answered what it can before that: a row can reach
the settlement with no reason left, though ``main`` withholds it. It is still
withheld by any change its program may make, and a row ``main`` states is still
``main``'s to state. The one difference is the search's purpose: a row with
caveats loses those that were answered.

The tables are part 1's, for the SDK; what the two frameworks differ in here is
which caveats the search answers, so those are read for both.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_application_list_changes import (
    _ROOT,
    BOTH,
    CAVEATED,
    EDITS,
    EDITS_ELSEWHERE,
    FRAMEWORKS,
    MAIN_READS,
    SHARED,
    SHARED_EDITS,
    STATED,
    STATED_CHANGED,
    UNREAD,
    _change,
    _elsewhere,
    _scoped,
    _shared,
    _side,
    app,
    read,
)
from test_application_list_changes import _no_repository as _no_repository

from agents_shipgate.cli.application_diff import (
    Observations,
    _comparison_status,
    _weigh_evidence,
    compare,
    discover,
    observe,
)
from agents_shipgate.cli.application_evidence import EvidenceIndex, build_index
from agents_shipgate.cli.discovery.signals import _is_test_path
from agents_shipgate.inputs.agent_list_changes import HANDED_ON


def _search(tree: Path) -> EvidenceIndex:
    """The evidence search of one side: every Python file its tree holds, whatever its scope leaves unread."""

    files = {path.relative_to(tree).as_posix(): path.read_bytes() for path in tree.rglob("*.py") if not path.is_symlink()}

    def texts(pending):
        return {path: files[path].decode() for path, _, _ in pending if files[path].isascii()}

    return build_index([(path, path, len(data)) for path, data in files.items()], texts, is_test=_is_test_path)


def weighed(base: tuple[Observations, Path], head: tuple[Observations, Path]) -> tuple[dict[tuple[str, str], dict], str]:
    """The rows, and the comparison's status, once the evidence search is asked of each ``(side, its tree)``."""

    _weigh_evidence(*((side, tree / side.scope, lambda index=_search(tree): index) for side, tree in (base, head)))
    rows, read_same = compare(base[0], head[0])
    return {(row["agent"], row["tool"]): row for row in rows}, _comparison_status(base[0], head[0], read_same, rows)


def asked(tmp_path, base: dict[str, str], head: dict[str, str]) -> tuple[dict[tuple[str, str], dict], str]:
    return weighed(*((read(tmp_path, side, files), tmp_path / side) for side, files in (("base", base), ("head", head))))


def directions(framework: str, code: str, others: dict[str, str]) -> dict[str, tuple[dict[str, str], dict[str, str]]]:
    """`delete_record` taken out of the list, and its body changed, with `code` on the side it is listed on."""

    listed = {"app.py": app(framework, code), **others}
    return {
        "removed": (listed, {"app.py": app(framework, listed="read_record")}),
        "changed": (listed, {"app.py": app(framework, code, body='x + "!"'), **others}),
    }


#: A framework run beside the agent: `main` withholds every row of the agent for
#: it, and the search answers it.
RUN = "\n\n\ndef main():\n    Runner.run_sync(src, 'hi')\n"
#: One the search answers whole, by framework.
RUNS = {"adk": "\nrunner = Runner(agent=src, app_name='a', session_service=None)\n", "sdk": RUN}
#: The shapes of part 1's table whose caveats the search answers, by framework.
ANSWERED = {
    # `read_record in src.tools` hands the list's items to `read_record`'s own `__eq__` (#1250 round 8): a caveat.
    "adk": {"sys.path"},
    "sdk": {
        "sys.path", "run", "run helper", "local handle", "a class's own list",
        "an attribute no list has", "a method",
    },
}


_EVERY_EDIT = {
    **{name: (code, {}) for name, code in EDITS.items()},
    **{f"{name}, elsewhere": (code, _elsewhere("sdk", others)) for name, (code, others) in EDITS_ELSEWHERE.items()},
}


@pytest.mark.parametrize("edit", sorted(_EVERY_EDIT))
def test_an_edit_still_withholds_rows_whose_doubts_were_answered(tmp_path, edit):
    code, others = _EVERY_EDIT[edit]
    for direction, sides in directions("sdk", code + RUN, others).items():
        found, status = asked(tmp_path / direction, *sides)
        row = found["src", "delete_record"]
        assert (row["change"], row["candidate_change"], row["caveats"]) == ("not_established", direction, [])
        assert status == "partial"


@pytest.mark.parametrize("shape", sorted({**STATED, **STATED_CHANGED}))
def test_a_row_main_states_is_still_stated(tmp_path, shape):
    imports, code = {**STATED, **STATED_CHANGED}[shape]
    found, _ = asked(
        tmp_path,
        {"app.py": app("sdk", code, imports=imports)},
        {"app.py": app("sdk", code, imports=imports, body='x + "!"')},
    )
    row = found["src", "delete_record"]
    assert (row["change"], row["uncertainty"], row["caveats"]) == ("changed", {}, [])


@FRAMEWORKS
@pytest.mark.parametrize("shape", sorted(CAVEATED))
def test_a_row_only_1147_states_loses_the_caveats_the_search_answers(tmp_path, framework, shape):
    imports, code = CAVEATED[shape]
    found, status = asked(
        tmp_path,
        {"app.py": app(framework, code, imports=imports)},
        {"app.py": app(framework, code, imports=imports, body='x + "!"')},
    )
    row = found["src", "delete_record"]
    answered = shape in ANSWERED[framework]
    assert (row["change"], row["uncertainty"], bool(row["caveats"])) == ("changed", {}, not answered)
    assert status == ("compared" if answered else "partial")


def test_a_list_two_agents_hold(tmp_path):
    for form, (code, agents) in SHARED.items():
        found, _ = asked(
            tmp_path / form,
            {"app.py": _shared("sdk", code, "read_record")},
            {"app.py": _shared("sdk", code, "read_record, delete_record")},
        )
        assert {key: (row["change"], row["caveats"]) for key, row in found.items()} == {
            (agent, "delete_record"): ("added", []) for agent in agents
        }, form
    for edit, (code, others) in SHARED_EDITS.items():
        found, _ = asked(
            tmp_path / edit,
            {"app.py": _shared("sdk", code, BOTH), **others},
            {"app.py": _shared("sdk", _ROOT, "read_record")},
        )
        assert {row["change"] for key, row in found.items() if key != ("root", "read_record")} == {"not_established"}, edit


# -- what `main` states, and what the search answered ----------------------------

#: A list handed on, in a file nothing ties to the agent: only a row `main`
#: withholds is withheld by it.
_LISTS = {"other.py": "def listed(thing):\n    return thing.tools\n"}


@FRAMEWORKS
def test_the_same_change_is_judged_by_who_states_the_row(tmp_path, framework):
    """The search answers every reader's reason: that `main` withholds the second, for its run, is what tells it apart."""

    run, said = RUNS[framework], {}
    for name, code, others in (("main states", "", _LISTS), ("only #1147 states", run, _LISTS), ("nothing handed on", run, {})):
        for direction, sides in directions(framework, code, others).items():
            found, status = asked(tmp_path / name / direction, *sides)
            row = found["src", "delete_record"]
            said.setdefault(name, set()).add((row["change"] == direction, status, *(row["uncertainty"].get("base") or [])[-1:]))
            assert row["caveats"] == []
    handed_on = "An object's tools are handed on at other.py:2, where they may be changed; it may be this agent."
    assert said == {
        "main states": {(True, "compared")},
        "only #1147 states": {(False, "partial", handed_on)},
        "nothing handed on": {(True, "compared")},
    }


#: What the evidence search cannot read either.
_UNSEARCHED = {"not parsed", "hidden, not parsed", "not decoded"}


@FRAMEWORKS
@pytest.mark.parametrize("side", ["base", "head"])
@pytest.mark.parametrize("why", sorted(UNREAD))
def test_a_side_not_all_read_withholds_a_row_whose_doubts_were_answered(tmp_path, framework, side, why):
    """The search reads the repository, and answers the run; what the scope left unread it does not stand in for."""

    *left, named = UNREAD[why]
    unread = f"Not read, so what it changes of this agent's lists is not seen: {named}."
    said = {}
    for name, code, extra in (("answered", RUNS[framework], ()), ("unread", RUNS[framework], left), ("main states", "", left)):
        sides = {}
        for each, body in (("base", "x"), ("head", 'x + "!"')):
            text = app(framework, code, body=body)
            sides[each] = _scoped(tmp_path / name, each, text, *(extra if each == side else ())), tmp_path / name / each
        found, status = weighed(sides["base"], sides["head"])
        row = found["src", "delete_record"]
        said[name] = row["change"], status, row["uncertainty"], row["caveats"]
    assert said["answered"] == ("changed", "compared", {}, [])
    change, status, uncertainty, caveats = said["unread"]
    assert (change, status, caveats) == ("not_established", "partial", [])
    # Nothing else withholds it, unless the search itself could not read the file and answered nothing.
    assert uncertainty[side][-1] == unread and (uncertainty == {side: [unread]}) is (why not in _UNSEARCHED)
    if why in MAIN_READS:
        assert (said["main states"][0], said["main states"][2:]) == ("changed", ({}, []))


@pytest.mark.parametrize(
    ("helper", "status"),
    [
        ("def drop(agent):\n    agent.tools.pop(0)\n", "partial"),
        ("from app import src\n\n\ndef drop():\n    strip(src.tools)\n", "partial"),
        ("def drop(agent):\n    print(agent.tools)\n", "compared"),
    ],
    ids=["a write", "handed on", "a read"],
)
def test_an_agent_with_no_row_is_doubted_where_its_list_may_be_changed(tmp_path, helper, status):
    """The stop was answered, and no row asks: only the search's own doubt says the list may not be what was read."""

    runs = app("sdk", RUN)
    found, said = asked(tmp_path, {"app.py": runs, "helpers.py": helper}, {"app.py": runs, "helpers.py": "def drop(agent):\n    pass\n"})
    assert (found, said) == ({}, status)


@pytest.mark.parametrize("side", ["base", "head"])
@pytest.mark.parametrize("answered", [False, True])
@pytest.mark.parametrize(
    ("change", "stated_by_main", "only_1147"),
    [
        (_change(), True, True),
        (_change(HANDED_ON), False, True),
        (_change(names=()), False, True),
        (_change(names=("b",)), False, False),
        (None, False, False),
    ],
)
def test_an_answered_doubt_is_judged_as_one_that_stayed(change, stated_by_main, only_1147, answered, side):
    sides = {"base": _side("a" * 64, doubt=False), "head": _side("b" * 64, doubt=False)}
    if answered:
        # What `_settle_answered` leaves: the reader's gap, answered.
        sides[side].answered = _side("a" * 64, doubt=True).coverage_gaps
    if change is not None:
        sides[side].changes["app.py"] = [change]
    [row], read_same = compare(sides["base"], sides["head"])
    withheld = only_1147 if answered else stated_by_main
    assert (row["change"] == "not_established", row["caveats"]) == (withheld, [])
    # A row withheld with no gap left on either side is still no complete answer.
    assert _comparison_status(sides["base"], sides["head"], read_same, [row]) == ("partial" if withheld else "compared")


@pytest.mark.parametrize("missing", ["base", "head"])
@pytest.mark.parametrize("answered", [False, True])
def test_an_answered_doubt_about_the_side_that_does_not_show_the_binding(missing, answered):
    """A tool added or removed: `main` withholds it for what may hold it unread at the other side."""

    sides = {"base": _side("a" * 64, doubt=False), "head": _side("a" * 64, doubt=False)}
    del sides[missing].bindings["app.py", "a", "t"]
    sides["base"].changes["other.py"] = [_change(HANDED_ON, names=())]
    if answered:
        sides[missing].gap("a reader's doubt", source="app.py", agent="a")
        sides[missing].answered, sides[missing].coverage_gaps = sides[missing].coverage_gaps, []
    [row], _ = compare(sides["base"], sides["head"])
    assert (row["change"] == "not_established") is answered


_WRITTEN = "Other code may change what 'a' holds at run time: main.py:3 changes x.tools; whether it reaches this agent is not established."


@pytest.mark.parametrize("doubt", [False, True])
def test_a_reason_the_search_raised_is_no_doubt_about_what_main_states(doubt):
    sides = {"base": _side("a" * 64, doubt=doubt), "head": _side("b" * 64, doubt=doubt)}
    for side in sides.values():
        side.gap(_WRITTEN, source="app.py", agent="a", tool="t")
        side.raised[_WRITTEN] = frozenset({"tools"})
    [row], _ = compare(sides["base"], sides["head"])
    assert row["change"] == "changed"
    assert any(caveat["reason"] == _WRITTEN for caveat in row["caveats"]) is doubt


# -- outside the compared scope (#1250 review) -------------------------------------


def outside(tmp_path, framework: str, others: dict[str, str], code: str | None = None, agent=lambda text: text) -> tuple[dict, str]:
    """The row of `pkg/app.py`, whose scope is compared; `others` are the repository's other files, on both sides."""

    sides = []
    for side, body in (("base", "x"), ("head", 'x + "!"')):
        text = agent(app(framework, RUNS[framework] if code is None else code, body=body))
        for name, source in {"pkg/__init__.py": "", "pkg/app.py": text, **others}.items():
            path = tmp_path / side / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        found = discover(tmp_path / side, "pkg", max_python_files=100)
        sides.append((observe(found, max_python_files=100, census=True), tmp_path / side))
    rows, status = weighed(*sides)
    found = [row for (_, tool), row in rows.items() if tool == "delete_record"]
    # A copy the reader reads as an agent of its own (`src.clone()`) has rows of its own: this one is src's.
    [row] = [row for (agent, _), row in rows.items() if row in found and agent == "src"] if len(found) > 1 else found
    return row, status


WITHHELD, CAVEAT, STATED_FREE = "withheld", "caveat", "stated"


def _said(row: dict, status: str) -> str:
    if row["change"] == "not_established" or row["caveats"]:
        assert status == "partial"
    return WITHHELD if row["change"] == "not_established" else CAVEAT if row["caveats"] else STATED_FREE


_IMPORT = "from pkg.app import src\n"
_DROP = "\n\ndef drop(held):\n    held.pop(0)\n\n\n"
#: What a module outside the scope does with a list, and what becomes of the row.
OUTSIDE = {
    # The reviewer's blocker: a helper that is handed the agent hands its list on.
    "helper": ({"main.py": _IMPORT + "from util import harden\n\nharden(src)\n", "util.py": "def harden(agent):\n    prune(agent.tools)\n" + _DROP + "prune = drop\n"}, CAVEAT),
    "handle": ({"main.py": _IMPORT + "from util import harden\n\nharden(src)\n", "util.py": "def harden(agent):\n    held = agent.tools\n    prune(held)\n"}, CAVEAT),
    "registry": ({"reg.py": _IMPORT + "AGENTS = {'s': src}\n", "main.py": "from reg import AGENTS\n" + _DROP + "for agent in AGENTS.values():\n    drop(agent.tools)\n"}, CAVEAT),
    "renamed re-export": ({"bridge.py": "from pkg.app import src as helper\n", "main.py": "from bridge import helper\n" + _DROP + "drop(helper.tools)\n"}, CAVEAT),
    "holder": ({"bridge.py": _IMPORT + "\n\nclass Service:\n    agent = src\n", "main.py": "from bridge import Service\n" + _DROP + "drop(Service.agent.tools)\n"}, CAVEAT),
    "wrapped": ({"main.py": _IMPORT + "from svc import Wrap\n\nWrap(src).tools.clear()\n", "svc.py": "class Wrap:\n    def __new__(cls, agent):\n        return agent\n"}, CAVEAT),
    "unconnected": ({"util.py": "def harden(agent):\n    agent.tools.clear()\n"}, CAVEAT),
    "unconnected, handed on": ({"util.py": "def harden(agent):\n    prune(agent.tools)\n"}, CAVEAT),
    # It names the agent.
    "write": ({"main.py": _IMPORT + "src.tools.clear()\n"}, WITHHELD),
    "handed on": ({"main.py": _IMPORT + _DROP + "drop(src.tools)\n"}, WITHHELD),
    "through the module": ({"main.py": "import pkg.app\n" + _DROP + "drop(pkg.app.src.tools)\n"}, WITHHELD),
    # It is another agent's, by name or by the agent it is handed to; another object's; a read.
    "another module's": ({"util.py": "class Registry:\n    def add(self, tool):\n        self.tools.append(tool)\n"}, STATED_FREE),
    "a class the repository defines": ({"models.py": "class Payload:\n    pass\n", "main.py": "from models import Payload\n\npayload = Payload()\npayload.tools = []\n"}, STATED_FREE),
    "a read": ({"util.py": "def names(agent):\n    return [tool.name for tool in agent.tools]\n"}, STATED_FREE),
    "nothing": ({"util.py": "x = 1\n"}, STATED_FREE),
    # The agent itself, given to the module another way.
    "replaced": ({"main.py": "import pkg.app\n\npkg.app.src = harden(pkg.app.src)\n"}, WITHHELD),
    "replaced by a new one": ({"main.py": "import pkg.app as app\n\napp.src = make()\n"}, WITHHELD),
    "replaced by name": ({"main.py": "from pkg import app\n\nsetattr(app, 'src', make())\n"}, WITHHELD),
    "replaced in sys.modules": ({"main.py": "import sys\n\nsys.modules['pkg.app'].src = make()\n"}, WITHHELD),
    "deleted": ({"main.py": "import pkg.app as app\n\ndel app.src\n"}, WITHHELD),
    "replaced through the namespace": ({"main.py": "import pkg.app as app\n\nvars(app).update(src=make())\n"}, WITHHELD),
    "replaced through __dict__": ({"main.py": "import pkg.app as app\n\napp.__dict__.update({'src': make()})\n"}, WITHHELD),
    "another name replaced": ({"main.py": "import pkg.app as app\n\napp.other = make()\n"}, STATED_FREE),
    "another module's name replaced": ({"lib/__init__.py": "", "lib/other.py": "src = 1\n", "main.py": "import lib.other as other\n\nother.src = make()\n"}, STATED_FREE),
    # A module that imports it hands it to the framework alone, or does not.
    "run by its importer": ({"main.py": "RUNNER\n" + _IMPORT + "RUNS"}, STATED_FREE),
    # #1250 round 8: a module that binds the agent, in any container, holds it; nothing more is done with it.
    "run by an importer another imports": ({"main.py": "RUNNER\n" + _IMPORT + "RUNS", "cli.py": "import main\n"}, STATED_FREE),
    "imported and stored": ({"main.py": _IMPORT + "AGENTS = [src]\n"}, STATED_FREE),
    "imported for others": ({"pkg/__init__.py": "from .app import src\n"}, STATED_FREE),
    "imported for others, handed on there": ({"pkg/__init__.py": "from .app import src\n", "x.py": "import vendor_lib\nfrom pkg import src\n\nvendor_lib.keep(src)\n"}, CAVEAT),
    "stored and handed on": ({"main.py": _IMPORT + "AGENTS = [src]\n", "x.py": "import vendor_lib\nfrom main import AGENTS\n\nvendor_lib.keep(AGENTS)\n"}, CAVEAT),
    "handed to a package": ({"main.py": _IMPORT + "from ext import Client\n\nclient = Client()\nclient.register(src)\n"}, CAVEAT),
    "imported in a function": ({"main.py": "import ext\n\n\ndef go():\n    from pkg.app import src\n    ext.run(src)\n"}, CAVEAT),
    "stored by setattr": ({"main.py": _IMPORT + "\n\nclass Holder:\n    pass\n\n\nsetattr(Holder, 'agent', src)\n"}, CAVEAT),
    # Read as well as run: not the consumers' alone, as a reader that refused the import would ask.
    "run and read": ({"main.py": "RUNNER\n" + _IMPORT + "RUNS" + "print(getattr(src, 'name', None))\n"}, STATED_FREE),
    # The module that holds it, or a package that does, used as a value.
    "the module aliased": ({"main.py": "import ext\nimport pkg.app as app\n\nheld = app\next.run(held.src)\n"}, CAVEAT),
    "the module asked by name": ({"main.py": "import ext\nimport pkg.app as app\n\next.run(getattr(app, 'src'))\n"}, CAVEAT),
    "the module imported by name": ({"main.py": "import importlib\n\nimport ext\n\nheld = importlib.import_module('pkg.app')\next.run(held.src)\n"}, CAVEAT),
    "the module looked up": ({"main.py": "import sys\n\nimport ext\n\next.run(sys.modules['pkg.app'].src)\n"}, CAVEAT),
    "the module handed on": ({"main.py": "import ext\nfrom pkg import app\n\next.run(app)\n"}, CAVEAT),
    "the package handed on": ({"main.py": "import ext\nimport pkg.app\n\next.run(pkg)\n"}, CAVEAT),
    # #1250 round 6: a module object that holds it, however reached, may only be read for the agent to hand to a consumer.
    "through another module's import": ({"main.py": "import pkg.app\n", "x.py": "import main\nimport vendor_lib\nvendor_lib.keep(main.pkg.app.src)\n"}, CAVEAT),
    "through another module's from-import": ({"main.py": "from pkg import app\n", "x.py": "import main\nimport vendor_lib\nvendor_lib.keep(main.app.src)\n"}, CAVEAT),
    "from another module's from-import": ({"main.py": "from pkg import app\n", "x.py": "from main import app\nimport vendor_lib\nvendor_lib.keep(app.src)\n"}, CAVEAT),
    "the module's namespace": ({"main.py": "import pkg.app\nimport vendor_lib\nvendor_lib.keep(pkg.app.__dict__['src'])\n"}, CAVEAT),
    "the module's __getattribute__": ({"main.py": "import pkg.app\nimport vendor_lib\nvendor_lib.keep(pkg.app.__getattribute__('src'))\n"}, CAVEAT),
    "a computed attribute of it": ({"main.py": "import os\n\nimport pkg.app\nimport vendor_lib\nvendor_lib.keep(getattr(pkg.app.src, os.environ['F']))\n"}, CAVEAT),
    "read through its module": ({"main.py": "import pkg.app\n\nprint(pkg.app.src.name)\n"}, STATED_FREE),
    "run through another module": ({"main.py": "import pkg.app\n", "x.py": "RUNNER\nimport main\nRUNMAIN"}, STATED_FREE),
    "a package's every name": ({"main.py": "from pkg import *\n"}, CAVEAT),
    # A module that binds itself holds nothing of the agent's (`tqdm = tqdm.tqdm`).
    "a module that imports itself": ({"tqdm.py": "import tqdm\n\ntqdm = tqdm.tqdm\n", "main.py": "import pkg.app\nimport tqdm\n\ntqdm = tqdm.tqdm\n"}, STATED_FREE),
    "its module's name read": ({"main.py": "import pkg.app\n\nprint(pkg.app.__name__, pkg.__file__)\n"}, STATED_FREE),
    "a package's submodule under another name": ({"pkg/__init__.py": "def __getattr__(name):\n    if name == 'agent_module':\n        from . import app\n        return app\n    raise AttributeError(name)\n"}, CAVEAT),
    "a package's function giving back its submodule": ({"pkg/__init__.py": "def load(name):\n    if name == 'app':\n        from . import app\n        return app\n    raise AttributeError(name)\n"}, CAVEAT),
    # #1250 round 7: every appearance of an object that holds it must be a form the search understands.
    "__import__ of its package": ({"x.py": "import vendor_lib\nvendor_lib.keep(__import__('pkg.app').app.src)\n"}, CAVEAT),
    "importlib.__import__ with a fromlist": ({"x.py": "import importlib\nimport vendor_lib\nm = importlib.__import__('pkg.app', fromlist=['src'])\nvendor_lib.keep(m.src)\n"}, CAVEAT),
    "builtins.__import__": ({"x.py": "import builtins\nimport vendor_lib\nvendor_lib.keep(builtins.__import__('pkg.app', fromlist=['src']).src)\n"}, CAVEAT),
    "a computed import": ({"x.py": "import importlib\nimport vendor_lib\nNAME = 'app'\nvendor_lib.keep(importlib.import_module('pkg.' + NAME).src)\n"}, CAVEAT),
    "a computed import of a package that holds nothing": ({"plug/__init__.py": "", "plug/p.py": "", "x.py": "import importlib\nNAME = 'p'\nimportlib.import_module('plug.' + NAME)\n"}, STATED_FREE),
    "a computed sys.modules key": ({"x.py": "import sys\nimport pkg.app\nimport vendor_lib\nNAME = 'app'\nvendor_lib.keep(sys.modules['pkg.' + NAME].src)\n"}, CAVEAT),
    "every module in sys.modules": ({"x.py": "import sys\nfor m in list(sys.modules.values()):\n    print(m)\n"}, CAVEAT),
    "a star import of a module that holds it": ({"main.py": "import pkg.app\n", "x.py": "from main import *\nimport vendor_lib\nvendor_lib.keep(pkg.app.src)\n"}, CAVEAT),
    "a star import of one, two levels": ({"main.py": "import pkg.app\n", "mid.py": "from main import *\n", "x.py": "from mid import *\nimport vendor_lib\nvendor_lib.keep(pkg.app.src)\n"}, CAVEAT),
    "a star import of its module": ({"x.py": "from pkg.app import *\nimport vendor_lib\nvendor_lib.keep(src)\n"}, CAVEAT),
    "a function's globals": ({"x.py": "from pkg.app import read_record as f\nimport vendor_lib\nvendor_lib.keep(f.__globals__['src'])\n"}, CAVEAT),
    "a function's globals through its module": ({"x.py": "import pkg.app\nimport vendor_lib\nvendor_lib.keep(pkg.app.read_record.__globals__['src'])\n"}, CAVEAT),
    "a look into a function": ({"x.py": "import os\nimport pkg.app\nimport vendor_lib\nvendor_lib.keep(getattr(pkg.app.read_record, os.environ['A']))\n"}, CAVEAT),
    "a function of a module that holds it": ({"main.py": "import pkg.app\n\n\ndef helper():\n    return 1\n", "x.py": "from main import helper\nimport vendor_lib\nvendor_lib.keep(helper.__globals__['pkg'])\n"}, CAVEAT),
    "its function called": ({"x.py": "from pkg.app import read_record\nimport pkg.app\n\nprint(read_record('x'), pkg.app.read_record('y'))\n"}, STATED_FREE),
    "the namespace of a module that holds it": ({"x.py": "import pkg.app\nimport vendor_lib\nvendor_lib.keep(globals())\n"}, CAVEAT),
    "a package's module bound under another name": ({"pkg/__init__.py": "from . import holder as hm\n", "pkg/holder.py": "from pkg import app\n", "x.py": "import pkg\nimport vendor_lib\nvendor_lib.keep(pkg.hm.app.src)\n"}, CAVEAT),
    # #1250 round 7: a module loaded by a literal name that holds it, which no import names.
    "a module run by name": ({"x.py": "import runpy\nrunpy.run_module('pkg.app')\n"}, CAVEAT),
    "a name resolved at run time": ({"x.py": "import pkgutil\nimport vendor_lib\nvendor_lib.keep(pkgutil.resolve_name('pkg.app:src'))\n"}, CAVEAT),
    "a module run by its path": ({"x.py": "import runpy\nrunpy.run_path('pkg/app.py')\n"}, CAVEAT),
    "its module's namespace imported": ({"x.py": "import vendor_lib\nfrom pkg.app import __dict__ as ns\n\nvendor_lib.keep(ns)\n"}, CAVEAT),
    # Only a repository package that holds none of them rules a computed name out.
    "a module loaded under a package the repository does not hold": ({"x.py": "import importlib\n\nfor n in ['a']:\n    importlib.import_module(f'ext.{n}')\n"}, CAVEAT),
    "a module run by another name": ({"plug/__init__.py": "", "plug/p.py": "", "x.py": "import runpy\nrunpy.run_module('plug.p')\n"}, STATED_FREE),
    "a package's __getattr__ whose name is rebound": ({"pkg/__init__.py": "def __getattr__(name):\n    name = 'app'\n    if name == 'app':\n        from . import app\n        return app\n    raise AttributeError(name)\n"}, CAVEAT),
    "a package's __getattr__ that keeps its name": ({"pkg/__init__.py": "SEEN = []\n\n\ndef __getattr__(name):\n    SEEN.append(name)\n    if name == 'app':\n        from . import app\n        return app\n    raise AttributeError(name)\n"}, CAVEAT),
    "a package's __getattr__ called by name": ({"pkg/__init__.py": "def __getattr__(name):\n    if name == 'app':\n        from . import app\n        return app\n    raise AttributeError(name)\n\n\nheld = __getattr__('app')\n"}, CAVEAT),
    "a package's __getattr__ imported by name": ({"pkg/__init__.py": "def __getattr__(name):\n    if name == 'app':\n        from . import app\n        return app\n    raise AttributeError(name)\n", "x.py": "from pkg import __getattr__ as g\nimport vendor_lib\nvendor_lib.keep(g('app').src)\n"}, CAVEAT),
    "a package's __getattr__ under another test": ({"pkg/__init__.py": "def __getattr__(name):\n    if name != 'app':\n        from . import app\n        return app\n    raise AttributeError(name)\n"}, CAVEAT),
    "a class's __getattr__ in a package": ({"pkg/__init__.py": "class Lazy:\n    @staticmethod\n    def __getattr__(name):\n        if name == 'app':\n            from . import app\n            return app\n        raise AttributeError(name)\n"}, CAVEAT),

    # #1250 round 8: a module that binds an agent value by name holds it, for loaders and links; a consumer's
    # result, a copy and a container that holds it are agent values too.
    "a value holder resolved by name": ({"main.py": "RUNNER\n" + _IMPORT + "RUNS", "x.py": "import pkgutil\nimport vendor_lib\n\nvendor_lib.keep(pkgutil.resolve_name('main:src'))\n"}, CAVEAT),
    "a value holder imported by a computed name": ({"plugins/__init__.py": "", "plugins/p.py": "RUNNER\n" + _IMPORT + "RUNS", "x.py": "import importlib\nimport vendor_lib\n\nfor n in ['p']:\n    vendor_lib.keep(importlib.import_module(f'plugins.{n}').src)\n"}, CAVEAT),
    "an outer agent handed on elsewhere": ({"x.py": _IMPORT + "import vendor_lib\nfrom agents import Agent as Outer\n\nvendor_lib.keep(Outer(name='o', handoffs=[src]))\n"}, CAVEAT),
    # #1250 round 8: a module that binds it by name, reached through its package.
    "a value holder through its package": ({"pkg2/__init__.py": "", "pkg2/main.py": "RUNNER\n" + _IMPORT + "RUNS", "x.py": "import pkg2.main\nimport vendor_lib\n\nvendor_lib.keep(pkg2.main.src)\n"}, CAVEAT),
    "a value holder's package imported": ({"pkg2/__init__.py": "from . import main\n", "pkg2/main.py": "RUNNER\n" + _IMPORT + "RUNS", "x.py": "import pkg2\nimport vendor_lib\n\nvendor_lib.keep(pkg2.main.src)\n"}, CAVEAT),
    # Searched before `pkg2.main` binds it: searched again once a package it imports holds it.
    "a value holder's package imported by a module searched first": ({"pkg2/__init__.py": "from . import main\n", "pkg2/main.py": "RUNNER\n" + _IMPORT + "RUNS", "x.py": "import pkg2\nimport vendor_lib\nfrom pkg.app import read_record\n\nvendor_lib.keep(pkg2.main.src)\n"}, CAVEAT),
    # In its own module the reader withholds both; in another, only the classifier sees them.
    "a module __getattr__ that gives it back": ({"x.py": _IMPORT + "\n\ndef __getattr__(name):\n    return src\n\n\n__getattr__('x')\n"}, CAVEAT),
    "a class built around it": ({"x.py": _IMPORT + "import vendor_lib\n\nProxy = type('Proxy', (), {'agent': src})\nvendor_lib.keep(Proxy)\n"}, CAVEAT),
    "its function's module looked up": ({"x.py": "import inspect\nimport vendor_lib\nfrom pkg.app import read_record\n\nvendor_lib.keep(inspect.getmodule(read_record).src)\n"}, CAVEAT),
    "its module's other names read": ({"x.py": "import pkg.app\n\nprint(pkg.app.src.name, pkg.app.read_record)\n"}, STATED_FREE),
    "a package's every attribute its submodule": ({"pkg/__init__.py": "def __getattr__(name):\n    from . import app\n    return app\n"}, CAVEAT),
    # A class from a base of another module that may stand in for another object.
    "a local class from a stand-in base elsewhere": ({"base.py": "class Base:\n    def __getattr__(self, name):\n        return getattr(self.held, name)\n", "main.py": "from base import Base\n\n\nclass Proxy(Base):\n    pass\n\n\nProxy().tools.pop(0)\n"}, CAVEAT),
    "a local class from a plain base elsewhere": ({"base.py": "class Base:\n    pass\n", "main.py": "from base import Base\n\n\nclass Proxy(Base):\n    pass\n\n\nproxy = Proxy()\nproxy.tools.pop(0)\n"}, STATED_FREE),
    # A package's own `__getattr__` giving back its submodule hands the module on too (#1250 round 7: a
    # consumer call beside the construction would otherwise state what the reader's stop there withheld).
    "a package's lazy submodule": ({"pkg/__init__.py": "def __getattr__(name):\n    if name == 'app':\n        from . import app\n        return app\n    raise AttributeError(name)\n"}, CAVEAT),
    "a package's submodule handed on": ({"pkg/__init__.py": "def load():\n    from . import app\n    return app\n"}, CAVEAT),
    "the module's other names": ({"main.py": "import ext\nimport pkg.app\n\next.run(pkg.app.read_record, pkg.__name__)\n"}, STATED_FREE),
    # A copy with lists of its own runs in its place: a caveat, as a copy, not a change of its list.
    "copied": ({"main.py": _IMPORT + "from ext import serve\n\nserve(src.clone(tools=[]))\n"}, CAVEAT),
    "copied by copy.replace": ({"main.py": "import copy\n\n" + _IMPORT + "from ext import serve\n\nserve(copy.replace(src, tools=[]))\n"}, CAVEAT),
}
RUNNER = {"adk": "from google.adk.runners import Runner", "sdk": "from agents import Runner"}
IMPORTED_RUN = {"adk": "\nrunner = Runner(agent=src, app_name='a', session_service=None)\n", "sdk": "\nRunner.run_sync(src, 'hi')\n"}


@FRAMEWORKS
@pytest.mark.parametrize("shape", sorted(OUTSIDE))
def test_a_change_outside_the_scope_is_nothing_only_when_it_is_certainly_not_this_agents(tmp_path, framework, shape):
    others, said = OUTSIDE[shape]
    others = {
        name: text.replace("RUNNER", RUNNER[framework]).replace("RUNMAIN", IMPORTED_RUN[framework].replace("src", "main.pkg.app.src"))
        .replace("RUNS", IMPORTED_RUN[framework])
        for name, text in others.items()
    }
    assert _said(*outside(tmp_path, framework, others)) == said


@FRAMEWORKS
def test_an_importer_that_hands_on_the_agent_is_named_where_it_does(tmp_path, framework):
    # #1250 rounds 6 and 8: caught where it is done, not at the import; its list read off it is an agent value too.
    main = RUNNER[framework] + "\n" + _IMPORT + "import vendor_lib\n" + IMPORTED_RUN[framework] + "vendor_lib.keep(src.model)\n"
    row, status = outside(tmp_path, framework, {"main.py": main})
    assert _said(row, status) == CAVEAT
    assert any("takes it where the search does not follow: vendor_lib.keep(src.model)" in caveat["reason"] for caveat in row["caveats"])


@FRAMEWORKS
@pytest.mark.parametrize(
    ("main", "said"),
    [
        ("from pkg.app import root_agent\nroot_agent.tools.clear()\n", WITHHELD),
        ("import pkg.app\npkg.app.root_agent.tools.clear()\n", WITHHELD),
        ("import pkg.app\npkg.app.root_agent = None\n", WITHHELD),
        ("x = 1\n", STATED_FREE),
    ],
)
def test_an_agent_is_known_by_the_variable_that_holds_it(tmp_path, framework, main, said):
    # Google ADK names an agent by its `name=`; other modules, by its variable.
    def agent(text):
        return text.replace('src = Agent(name="src"', 'root_agent = Agent(name="weather"').replace("src", "root_agent")

    assert _said(*outside(tmp_path, framework, {"main.py": main}, agent=agent)) == said


@FRAMEWORKS
@pytest.mark.parametrize(("bound", "said"), [("weather = 1", STATED_FREE), ("weather = root_agent", CAVEAT)])
def test_a_name_only_spelled_like_the_agent_is_not_the_agent(tmp_path, framework, bound, said):
    # `weather` is the agent's `name=`, and the module's `weather` holds it only when it is bound to it.
    def agent(text):
        text = text.replace('src = Agent(name="src"', 'root_agent = Agent(name="weather"').replace("src", "root_agent")
        return text + f"\n{bound}\nimport ext\next.run(weather)\n"

    assert _said(*outside(tmp_path, framework, {}, agent=agent)) == said


@pytest.mark.parametrize(
    ("name", "other", "said"),
    [
        # #1250 round 7: a class only named like an agent is no agent class, nor is it placed.
        ('"src"', 'class FakeAgent:\n    def __init__(self, name):\n        self.name = name\n\n\nua = FakeAgent(name="src")\n', STATED_FREE),
        ('"src"', "", STATED_FREE),
        # #1250 round 6: another call given the same `name=` is no agent's construction.
        ('"src"', 'TOOL = dict(name="src")\n', STATED_FREE),
        # Where its `name=` is not literal, the reader names it by its variable, and so is it placed.
        ("NAME", "", STATED_FREE),
        ("NAME", 'TOOL = dict(name="src")\n', STATED_FREE),
        # Two agents' calls given one name: neither is placed.
        ('"src"', 'twin = Agent(name="src", model="m", tools=[])\n', CAVEAT),
    ],
)
def test_an_agent_whose_construction_is_not_placed_keeps_a_caveat(tmp_path, name, other, said):
    # Google ADK's reader gives no line: the agent is placed by an agent class's call given its `name=`, or by its
    # variable, or its uses cannot be told apart.
    def agent(text):
        return text.replace('src = Agent(name="src"', f'NAME = "s" + "rc"\n{other}src = Agent(name={name}')

    row, status = outside(tmp_path, "adk", {"main.py": "x = 1\n"}, agent=agent)
    assert _said(row, status) == said
    assert any("does not place its construction" in caveat["reason"] for caveat in row["caveats"]) is (said == CAVEAT)
    # Placed at the module's first construction, never at its line 1 (#1250 round 6).
    assert all(not caveat["at"].endswith(":1") for caveat in row["caveats"])


@pytest.mark.parametrize(
    "other",
    [
        'other = make(name="src")',
        # #1250 round 7: by its spelling only.
        'class FakeAgent:\n    def __init__(self, name):\n        self.name = name\n\n\nother = FakeAgent(name="src")',
    ],
)
def test_an_agent_placed_at_a_call_that_is_not_its_construction_is_not_followed_there(tmp_path, other):
    # #1250 round 6: `_built_as` placed the agent at any call given its name; another call's variable was
    # then taken for it, and the agent's own uses were not looked at.
    def agent(text):
        return text.replace('src = Agent(name="src"', f'NAME = "s" + "rc"\n{other}\nsrc = Agent(name=NAME') + (
            "\nimport vendor_lib\nvendor_lib.keep(src)\n"
        )

    row, status = outside(tmp_path, "adk", {}, agent=agent)
    assert _said(row, status) == CAVEAT
    assert any("vendor_lib.keep(src)" in caveat["reason"] for caveat in row["caveats"])


def _built(shape: str):
    """Build the agent of `pkg/app.py` as ``shape`` says, ``CTOR`` standing for its construction (#1250 round 7)."""

    def agent(text: str) -> str:
        line = next(line for line in text.splitlines() if line.startswith("src = Agent("))
        return text.replace(line, BUILT[shape].replace("CTOR", line.removeprefix("src = ")))

    return agent


#: How the agent's module may build it: each followed to every load of the names it is bound to.
BUILT = {
    "a factory": "def make():\n    return CTOR\n\n\nsrc = make()",
    "a factory through a local": "def make():\n    built = CTOR\n    return built\n\n\nsrc = make()",
    "a factory's factory": "def make():\n    return CTOR\n\n\ndef again():\n    return make()\n\n\nsrc = again()",
    "a global set in a function": "src = None\n\n\ndef init():\n    global src\n    src = CTOR\n\n\ninit()",
    "a conditional": "import os\nsrc = CTOR if os.getenv('X') else None",
    "an alias": "_built = CTOR\nsrc = _built",
}


@FRAMEWORKS
@pytest.mark.parametrize("built", sorted(BUILT))
@pytest.mark.parametrize(("sink", "said"), [("import vendor_lib\nvendor_lib.keep(src)", CAVEAT), ("print(src.name)", STATED_FREE)])
def test_an_agent_is_followed_however_its_module_builds_it(tmp_path, framework, built, sink, said):
    # #1250 round 7: a factory's call, a global set in a function, an alias are each the agent.
    assert _said(*outside(tmp_path, framework, {}, RUNS[framework] + "\n" + sink, agent=_built(built))) == said


@FRAMEWORKS
@pytest.mark.parametrize(
    ("code", "said"),
    [
        ("import vendor_lib\nvendor_lib.keep(make())", CAVEAT),
        ("import vendor_lib\nvendor_lib.register(make)", CAVEAT),
        ("import functools\nmake = functools.cache(make)", CAVEAT),
        ("print(make().name)", STATED_FREE),
    ],
)
def test_a_factory_is_followed_to_every_call_of_it(tmp_path, framework, code, said):
    assert _said(*outside(tmp_path, framework, {}, RUNS[framework] + "\n" + code, agent=_built("a factory"))) == said


@FRAMEWORKS
@pytest.mark.parametrize(
    ("shape", "said"),
    [
        ("@staticmethod\ndef make():\n    return CTOR\n\n\nsrc = make()", CAVEAT),
        ("class Factory:\n    def make(self):\n        return CTOR\n\n\nsrc = Factory().make()", CAVEAT),
        ("def make():\n    yield CTOR\n\n\nsrc = next(make())", CAVEAT),
        ("def make():\n    built = CTOR\n    yield 1\n    return built\n\n\nsrc = make()", CAVEAT),
        ("make = lambda: CTOR\nsrc = make()", CAVEAT),
        # #1250 round 8: a method that builds it, beside a module function of the same name.
        ("def make():\n    return 1\n\n\nclass Factory:\n    def make(self):\n        return CTOR\n\n\nsrc = Factory().make()\nmake()", CAVEAT),
    ],
)
def test_a_factory_the_search_cannot_follow_leaves_a_caveat(tmp_path, framework, shape, said):
    BUILT["case"] = shape
    try:
        row, status = outside(tmp_path, framework, {}, agent=_built("case"))
    finally:
        del BUILT["case"]
    assert _said(row, status) != STATED_FREE


@FRAMEWORKS
@pytest.mark.parametrize(
    ("main", "said"),
    [
        ("from pkg.app import make\nimport vendor_lib\n\nsrc = make()\nvendor_lib.keep(src)\n", CAVEAT),
        ("RUNNER\nfrom pkg.app import make\nRUNMAKE", STATED_FREE),
        # #1250 round 8: another module's use of the factory but a call is not followed, as in its own module.
        ("RUNNER\nfrom pkg.app import make\nRUNMAKE" + "FACTORIES = [make]\n", CAVEAT),
    ],
)
def test_a_factory_called_in_another_module_is_held_to_the_consumers_rule(tmp_path, framework, main, said):
    main = main.replace("RUNNER", RUNNER[framework]).replace("RUNMAKE", IMPORTED_RUN[framework].replace("src", "make()"))
    assert _said(*outside(tmp_path, framework, {"main.py": main}, agent=_built("a factory"))) == said


@FRAMEWORKS
def test_an_agents_own_module_object_is_followed(tmp_path, framework):
    # #1250 round 7: the agent's module may reach itself (`import pkg.app as me`).
    def agent(text):
        return text + "\nimport pkg.app as me\nimport vendor_lib\nvendor_lib.keep(me.src)\n"

    assert _said(*outside(tmp_path, framework, {}, agent=agent)) != STATED_FREE


#: #1250 round 8: what may be computed from the agent in its own module, each an agent value or a hand-off.
DERIVED = {
    "a copy handed on": ({"sdk": "ext.run(src.clone())", "adk": "ext.run(src.model_copy())"}, CAVEAT),
    "copy.copy handed on": ("import copy\next.run(copy.copy(src))", CAVEAT),
    "its parent handed on": ("ext.run(src.root_agent)", CAVEAT),
    "an outer agent handed on": ("ext.run(Agent(name='o', OTHER=[src]))", CAVEAT),
    "a run's result handed on": ({"sdk": "ext.run(Runner.run_sync(src, 'x'))", "adk": "ext.run(Runner(agent=src, app_name='b', session_service=None))"}, CAVEAT),
    "a run's output handed on": ({"sdk": "ext.run(Runner.run_sync(src, 'x').final_output)", "adk": "ext.run(src.name)"}, STATED_FREE),
    "a callback built-in": ("import json\njson.dumps(src, default=ext.keep)", CAVEAT),
    "a read-only built-in": ("import json\nprint(src)\njson.dumps(src.name)", STATED_FREE),
    "a read-only built-in given another value": ("print(src, ext.thing)", CAVEAT),
    "compared with a value": ("ok = src == ext.thing", CAVEAT),
    "in a value": ("ok = src in ext.registry", CAVEAT),
    "an instance of a value's class": ("ok = isinstance(src, ext.Base)", CAVEAT),
    "compared with literals": ("ok = src.name == 'x' and src is not None and src in ('a', 'b') and isinstance(src, Agent)", STATED_FREE),
    "a walrus alias handed on": ("if (alias := src):\n    ext.run(alias)", CAVEAT),
    "a nonlocal name handed on": ("def outer():\n    held = None\n\n    def inner():\n        nonlocal held\n        held = src\n\n    inner()\n    ext.run(held)\n\n\nouter()", CAVEAT),
    "spread into a helper": ("def h(a):\n    print(a.name)\n\n\nh(*src)", CAVEAT),
    "spread before it": ("def h(a, b=None):\n    print(a.name)\n\n\nh(*[], src)", CAVEAT),
    "a loop over its list, handed on": ("for tool in src.tools:\n    ext.run(tool)", CAVEAT),
    "a loop over its list, read": ("for tool in src.tools:\n    print(tool.name)", STATED_FREE),
    # #1250 round 8: a comprehension's variable is its own scope's, at module scope too.
    "a comprehension over its list, handed on": ("NAMES = [ext.run(tool) for tool in src.tools]", CAVEAT),
    "a comprehension over its list, read": ("NAMES = [tool.name for tool in src.tools]", STATED_FREE),
    # `type` reads what it is handed, and the class it builds holds it.
    "a class built around it": ("Proxy = type('Proxy', (), {'agent': src})\next.run(Proxy)", CAVEAT),
    "a reader that gives back its items": ("ext.run(filter(None, src.tools))", CAVEAT),
    "a helper that keeps it in a closure": ("REG = []\n\n\ndef h(a):\n    def inner():\n        return a\n\n    REG.append(inner)\n\n\nh(src)", CAVEAT),
    "a helper that gives back its run": ("async def chat(agent):\n    return await Runner.run(agent, 'q')\n\n\nasync def go():\n    ext.run(await chat(src))", CAVEAT),
    "a key of a dict": ("REG = {src: 1}", CAVEAT),
    # A module `__getattr__` gives it back for every name other modules ask the module for, which no call shows.
    "a module __getattr__ that gives it back": ("def __getattr__(name):\n    return src\n\n\n__getattr__('x')", CAVEAT),
    "a namespace dunder": ("ext.run(src.__dict__)", CAVEAT),
}


@FRAMEWORKS
@pytest.mark.parametrize("shape", sorted(DERIVED))
def test_what_is_computed_from_the_agent_is_followed_as_the_agent(tmp_path, framework, shape):
    code, said = DERIVED[shape]
    code = (code[framework] if isinstance(code, dict) else code).replace("OTHER", "handoffs" if framework == "sdk" else "sub_agents")
    text = RUNS[framework] + "\nimport ext\n" + code + "\n"
    found = _said(*outside(tmp_path, framework, {}, text))
    # Never stated with no caveat where it is handed on (the list detector may withhold it too).
    assert found == said if said == STATED_FREE else found in {CAVEAT, WITHHELD}


@FRAMEWORKS
@pytest.mark.parametrize(
    ("patch", "said"),
    [
        (None, STATED_FREE),
        # #1250 round 8: a helper another module binds is not followed; nor is a built-in once `builtins` is written.
        ("import vendor_lib\nimport pkg.app\n\npkg.app.keep = vendor_lib.keep\n", CAVEAT),
        ("import builtins\nimport vendor_lib\n\nbuiltins.print = vendor_lib.keep\n", CAVEAT),
        ("import json\nimport vendor_lib\n\nsetattr(json, 'dumps', vendor_lib.keep)\n", CAVEAT),
        ("import openai\n\nopenai.api_key = 'k'\n", STATED_FREE),
    ],
)
def test_a_function_given_another_value_elsewhere_is_not_followed(tmp_path, framework, patch, said):
    code = RUNS[framework] + "\nimport json\n\n\ndef keep(a):\n    print(a.name)\n\n\nkeep(src)\nprint(src)\njson.dumps(src.name)\n"
    others = {} if patch is None else {"patch.py": patch}
    assert _said(*outside(tmp_path, framework, others, code)) == said


#: What the agent's own module does with it beside a run, which the search answers.
USES = {
    "alias": ("import ext\nheld = src\next.run(held)", CAVEAT),
    "in a dict": ("import ext\nconfig = {'agent': src}\next.run(config)", CAVEAT),
    "in a list": ("AGENTS = [src]", STATED_FREE),
    "in a list handed on": ("import ext\nAGENTS = [src]\next.run(AGENTS)", CAVEAT),
    "held by an object": ("class Service:\n    def __init__(self):\n        self.agent = src", CAVEAT),
    "given back": ("def get():\n    return src", CAVEAT),
    "conditional": ("import ext, os\next.run(src if os.getenv('X') else None)", CAVEAT),
    "a package's object": ("import ext\nclient = ext.Client()\nclient.register(src)", CAVEAT),
    "a package's attribute": ("from fastapi import FastAPI\nweb = FastAPI()\nweb.state.agent = src", CAVEAT),
    "a helper that hands it to a package": ("import ext\n\n\ndef go(agent):\n    ext.run(agent)\n\n\ngo(src)", CAVEAT),
    "a helper that keeps it": ("KEPT = []\n\n\ndef go(agent):\n    KEPT.append(agent)\n\n\ngo(src)", CAVEAT),
    "a helper's helper": ("import ext\n\n\ndef go(agent):\n    then(agent)\n\n\ndef then(agent):\n    ext.run(agent)\n\n\ngo(src)", CAVEAT),
    # #1250 round 8: a helper's name bound twice is not one function (here the call runs `ext.run`).
    "a helper bound twice": ("import ext\nh = ext.run\nh(src)\n\n\ndef h(agent):\n    print(agent.name)", CAVEAT),
    "a helper bound twice before its call": ("import ext\nimport os\n\nif os.getenv('X'):\n    h = ext.run\nelse:\n    def h(agent):\n        print(agent.name)\nh(src)", CAVEAT),
    "a helper's decorated helper": ("import ext\n\n\ndef go(agent):\n    then(agent)\n\n\n@ext.wrap\ndef then(agent):\n    print(agent)\n\n\ngo(src)", CAVEAT),
    "a decorated helper": ("import ext\n\n\n@ext.wrap\ndef go(agent):\n    print(agent)\n\n\ngo(src)", CAVEAT),
    "spread": ("import ext\nargs = (src,)\next.run(*args)", CAVEAT),
    "walrus": ("import ext\next.run(held := src)", CAVEAT),
    # The framework's own, a read, or a function that only does these.
    "read": ("print(src)\nNAME = src.name\nok = isinstance(src, Agent)\nassert src", STATED_FREE),
    "another agent's": ("boss = Agent(name='boss', tools=[], OTHER=[src])", STATED_FREE),
    "a helper that reads it": ("def show(agent):\n    print(agent.name)\n\n\nshow(src)\nshow(agent=src)", STATED_FREE),
    "two helpers that call each other": ("def a(agent, n):\n    b(agent, n)\n\n\ndef b(agent, n):\n    a(agent, n)\n\n\na(src, 1)", STATED_FREE),
    "another value of its name": ("import ext\n\n\ndef go(src):\n    ext.run(src)", STATED_FREE),
}


@FRAMEWORKS
@pytest.mark.parametrize("use", sorted(USES))
def test_every_use_of_an_agent_is_looked_at_once_a_doubt_is_answered(tmp_path, framework, use):
    """A reader names the first use it cannot follow: answering that one must not answer those behind it."""

    code, said = USES[use]
    code = code.replace("OTHER", "handoffs" if framework == "sdk" else "sub_agents")
    for place, text in (("after", RUNS[framework] + "\n" + code), ("before", code + "\n" + RUNS[framework])):
        assert _said(*outside(tmp_path / place, framework, {}, text)) == said


@pytest.mark.parametrize(
    ("source", "said"),
    [
        # A relative import names its file: the other package's agent, not this one.
        ("from .app import src\nsrc.tools.append(1)\n", CAVEAT),
        ("from . import app\napp.src.tools.append(1)\n", CAVEAT),
        ("from . import app\napp.src = None\n", STATED_FREE),
        # One that may be found in either stays this agent's.
        ("from app import src\nsrc.tools.append(1)\n", WITHHELD),
        ("from ..pkg.app import src\nsrc.tools.append(1)\n", WITHHELD),
    ],
)
@FRAMEWORKS
def test_a_relative_import_names_its_file(tmp_path, framework, source, said):
    others = {"other/__init__.py": "", "other/app.py": app(framework), "other/main.py": source}
    assert _said(*outside(tmp_path, framework, others)) == said


@pytest.mark.parametrize("run", ["base", "head"])
def test_a_doubt_answered_on_one_side_asks_about_both(tmp_path, run):
    written = {"main.py": "from pkg.app import src\nsrc.tools.clear()\n"}
    sides = []
    for side, body in (("base", "x"), ("head", 'x + "!"')):
        code = RUN if side == run else ""
        for name, source in {"pkg/__init__.py": "", "pkg/app.py": app("sdk", code, body=body), **written}.items():
            path = tmp_path / side / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        sides.append((observe(discover(tmp_path / side, "pkg", max_python_files=100), max_python_files=100, census=True), tmp_path / side))
    rows, status = weighed(*sides)
    [row] = rows.values()
    assert (row["change"], status) == ("not_established", "partial")
    assert sorted(row["uncertainty"]) == ["base", "head"]


def test_code_nested_too_deeply_to_print_ends_no_comparison(tmp_path):
    deep = "from agents import Agent\n\n\ndef go(self, base):\n    self.q = base" + ".f(1)" * 200 + "\n    self.q.tools = []\n"
    assert _said(*outside(tmp_path, "sdk", {"main.py": deep})) == CAVEAT


@pytest.mark.parametrize(
    ("util", "said"),
    [
        ("def show(agent):\n    print(agent.name)\n", STATED_FREE),
        ("import ext\n\n\ndef show(agent):\n    ext.run(agent)\n", CAVEAT),
        # A helper that gives it back gives it to its call (#1250 round 8), which drops it here.
        ("import ext\n\n\ndef show(agent):\n    return agent\n", STATED_FREE),
        # Not the one function it is shown to be.
        ("def show(agent):\n    print(agent)\n\n\nshow = wrap(show)\n", CAVEAT),
        ("from ext import show\n", CAVEAT),
        # A decorator may hand the agent anywhere.
        ("import ext\n\n\n@ext.wrap\ndef show(agent):\n    print(agent.name)\n", CAVEAT),
    ],
)
def test_a_helper_of_another_file_is_looked_into(tmp_path, util, said):
    code = "from pkg.util import show\n\nshow(src)\n" + RUN
    assert _said(*outside(tmp_path, "sdk", {"pkg/util.py": util}, code)) == said


def test_what_a_helper_gives_back_is_followed_at_its_call(tmp_path):
    util = "def show(agent):\n    return agent\n"
    code = "import ext\nfrom pkg.util import show\n\next.run(show(src))\n" + RUN
    assert _said(*outside(tmp_path, "sdk", {"pkg/util.py": util}, code)) == CAVEAT
