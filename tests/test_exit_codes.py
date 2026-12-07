"""One exit-code table, and every published copy of it (#1045).

``agents_shipgate.schemas.exit_codes.EXIT_CODES`` is the table. This file checks
three things against it:

1. **Every rendering is a projection of it.** The contract's
   ``exit_code_policy``, both ``.well-known`` maps, ``docs/errors.json``, the
   Markdown tables in ``STABILITY.md``, the README, ``AGENTS.md`` and the agent
   guide, the one-line lists in the skill and ``docs/architecture.md``, the
   list in ``.cursorrules``, and ``cli.agent_mode``'s error table. A new
   hand-written ``| Code | Meaning |`` table anywhere in the repository fails
   too.
2. **Every exit code the CLI raises is in it.** An AST walk of
   ``src/agents_shipgate/cli`` collects the code of every call that ends the
   process, however it is spelled (``typer.Exit``, ``SystemExit``, any
   ``.exit``/``._exit``, the ``exit``/``quit`` builtins, import aliases), of
   every raised Click exception, and of every ``exit_code=`` argument. It
   resolves each through constants, local assignments, parameters and the
   functions that return it, and checks every value it reads; a part it
   cannot read is a leaf, pinned with where its value comes from in
   ``DYNAMIC_EXIT_SITES``. Every scope that can exit ``20`` must be named in
   STABILITY's row ``20`` (``EXIT_20_SCOPES``).
3. **STABILITY's exit-``20`` rule is the one ``ci/exit_policy.py`` applies.** A
   truth table over CI mode, ``fail_on``, decision, evidence gaps and finding
   kind is run through ``exit_code_for_report``, and each case's expected exit
   comes from the documented rule, whose clauses must appear in STABILITY's
   rows. It documents today's rule only.
"""

from __future__ import annotations

import ast
import functools
import importlib
import itertools
import json
import re
import subprocess
import textwrap
from dataclasses import dataclass
from pathlib import Path

import pytest

from agents_shipgate.ci.exit_policy import exit_code_for_report
from agents_shipgate.cli import agent_mode
from agents_shipgate.schemas import exit_codes
from agents_shipgate.schemas.contract import EXIT_CODE_POLICY, build_contract_payload
from agents_shipgate.schemas.exit_codes import EXIT_CODES
from agents_shipgate.schemas.report import FindingSupport, ReleaseDecisionItem
from tests.test_release_decision import _finding, _report

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
PACKAGE_ROOT = SRC_ROOT / "agents_shipgate"
CLI_ROOT = PACKAGE_ROOT / "cli"

STABILITY_HREF = "STABILITY.md#exit-codes"

#: Every Markdown table of exit codes, and the column and link it renders.
MARKDOWN_TABLES: dict[str, tuple[str, str | None]] = {
    "STABILITY.md": ("detail", None),
    "README.md": ("summary", STABILITY_HREF),
    "AGENTS.md": ("summary", STABILITY_HREF),
    "docs/agents/any-coding-agent.md": ("summary", "../../STABILITY.md#exit-codes"),
}

#: The one-line lists of every code, by label.
INLINE_LISTS = (
    "skills/agents-shipgate/SKILL.md",
    "plugins/claude-code/skills/agents-shipgate/SKILL.md",
    "adoption-kits/claude-code-skill/SKILL.md",
    "docs/architecture.md",
)


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def _flat(text: str) -> str:
    return " ".join(text.split())


def _code_list(codes, last: str) -> str:
    spelled = [f"`{code}`" for code in sorted(codes)]
    return ", ".join(spelled[:-1]) + f" {last} " + spelled[-1]


HANDLED_ERROR_CODES = frozenset(exit_codes.agent_mode_error_exits())
RESULT_CODES = exit_codes.contract_codes() - HANDLED_ERROR_CODES


# --- 1. Every rendering is a projection of the table -------------------------


def test_the_table_is_well_formed() -> None:
    codes = [row.code for row in EXIT_CODES]
    assert codes == sorted(set(codes)), "one row per code, in ascending order"
    assert 1 not in codes, "exit 1 is an uncaught internal error, not a contract code"
    names = [row.name for row in EXIT_CODES]
    assert len(set(names)) == len(names)
    for row in EXIT_CODES:
        for field in ("name", "label", "policy", "summary", "detail"):
            value = getattr(row, field)
            assert value and value == value.strip(), (row.code, field)
            assert "|" not in value and "\n" not in value, (row.code, field)
        assert (row.agent_mode_error is None) == (row.agent_mode_message is None), row.code
    assert RESULT_CODES == {0, 6, 20}
    assert HANDLED_ERROR_CODES == {2, 3, 4, 5}


def test_contract_exit_code_policy_is_the_table() -> None:
    expected = {str(row.code): row.policy for row in EXIT_CODES}
    assert EXIT_CODE_POLICY == expected
    assert build_contract_payload().exit_code_policy == expected


def test_well_known_maps_are_the_table() -> None:
    data = json.loads(_read(".well-known/agents-shipgate.json"))
    assert data["exit_code_policy"] == {str(row.code): row.policy for row in EXIT_CODES}
    assert data["exit_codes"] == {str(row.code): row.name for row in EXIT_CODES}


def test_error_catalog_is_the_table() -> None:
    catalog = json.loads(_read("docs/errors.json"))
    assert catalog["exit_codes"] == exit_codes.error_catalog_exit_codes()
    assert catalog["exit_codes"] == {str(row.code): row.detail.replace("**", "") for row in EXIT_CODES}
    kinds = {entry["id"]: entry["exit_code"] for entry in catalog["errors"]}
    for entry in catalog["errors"]:
        assert entry["exit_code"] in exit_codes.contract_codes(), entry["id"]
    for row in EXIT_CODES:
        if row.agent_mode_error is not None:
            assert row.agent_mode_error in kinds, (row.code, row.agent_mode_error)
            assert kinds[row.agent_mode_error] in HANDLED_ERROR_CODES


@pytest.mark.parametrize("rel", sorted(MARKDOWN_TABLES))
def test_markdown_table_is_the_table(rel: str) -> None:
    column, href = MARKDOWN_TABLES[rel]
    rendered = exit_codes.markdown_table(column, rule_href=href)
    text = _read(rel)
    assert rendered in text, (
        f"{rel}'s exit-code table is not the rendering of schemas/exit_codes.py. "
        f"Replace it with:\n\n{rendered}"
    )
    assert text.count("| Code | Meaning |") == 1, rel


def _has_exit_code_table(text: str) -> bool:
    """Whether a Markdown table in ``text`` has rows keyed ``0``, ``2`` and ``20``.

    Read by its first column, whatever the header says, so a copy headed
    ``| Exit | Meaning |`` or with bare numbers is found too. A numbered list
    starts at 1, so it does not have a ``0`` row.
    """

    block: list[str] = []
    for line in [*text.splitlines(), ""]:
        if line.lstrip().startswith("|"):
            block.append(line)
            continue
        keys = {
            cells[1].strip().strip("`").strip()
            for row in block
            if len(cells := row.split("|")) > 2
        }
        if {"0", "2", "20"} <= keys:
            return True
        block = []
    return False


def test_the_table_detector_reads_the_first_column() -> None:
    assert _has_exit_code_table("| Exit | What |\n|---|---|\n| 0 | ok |\n| 2 | bad |\n| 20 | gate |")
    assert _has_exit_code_table(exit_codes.markdown_table("summary"))
    assert not _has_exit_code_table("| Step | Rule |\n|---|---|\n| 1 | a |\n| 2 | b |\n| 20 | c |")


def test_no_other_file_writes_out_an_exit_code_table() -> None:
    """A new hand-written copy is the drift this table exists to stop."""

    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md", "*.txt", "*.mdc"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
    )
    if listed.returncode != 0:
        pytest.skip("not a Git checkout; the tracked files cannot be listed")
    tables = {
        rel
        for rel in listed.stdout.decode("utf-8").split("\0")
        if rel
        and (REPO_ROOT / rel).is_file()
        and _has_exit_code_table((REPO_ROOT / rel).read_text(encoding="utf-8", errors="replace"))
    }
    # llms-full.txt is generated from AGENTS.md by scripts/build-llms-full.py.
    assert tables == {*MARKDOWN_TABLES, "llms-full.txt"}
    agents_table = exit_codes.markdown_table("summary", rule_href=STABILITY_HREF)
    assert agents_table in _read("llms-full.txt")


@pytest.mark.parametrize("rel", INLINE_LISTS)
def test_inline_list_is_the_table(rel: str) -> None:
    assert f"**Exit codes**: {exit_codes.inline_labels()}" in _flat(_read(rel)), rel


def test_cursor_rules_list_is_the_table() -> None:
    """This repository's ``.cursorrules`` lists every code by its label, one bullet each."""

    bullets = "\n".join(f"- `{row.code}` {row.label}" for row in EXIT_CODES)
    # The blank line after the last bullet: a row added by hand fails too.
    assert f"## Exit codes\n\n{bullets}\n\n" in _read(".cursorrules")


def test_report_1_0_contract_lists_every_code() -> None:
    codes = " / ".join(f"`{row.code}`" for row in EXIT_CODES)
    assert f"| Exit codes {codes} | stable |" in _read("docs/report-1-0-contract.md")


def test_agent_mode_error_table_is_the_table() -> None:
    assert agent_mode._CLI_ERROR_EXITS == {
        row.code: (row.agent_mode_error, row.agent_mode_message)
        for row in EXIT_CODES
        if row.agent_mode_error is not None
    }


@pytest.mark.parametrize(
    ("rel", "spellings"),
    [
        (
            "AGENTS.md",
            (
                f"exit {_code_list(HANDLED_ERROR_CODES, 'or')} —",
                f"exits — {_code_list(RESULT_CODES, 'and')} —",
            ),
        ),
        ("CLAUDE.md", (f"({_code_list(HANDLED_ERROR_CODES, 'or')})",)),
        *(
            (
                rel,
                (
                    f"({_code_list(HANDLED_ERROR_CODES, 'or')})",
                    "Result exits (" + ", ".join(f"`{c}`" for c in sorted(RESULT_CODES)) + ")",
                ),
            )
            for rel in INLINE_LISTS[:3]
        ),
    ],
)
def test_agent_mode_prose_splits_error_and_result_codes_as_the_table_does(
    rel: str, spellings: tuple[str, ...]
) -> None:
    """Which exits add an agent-mode line is the table's ``agent_mode_error``."""

    text = _flat(_read(rel))
    for spelling in spellings:
        assert spelling in text, (rel, spelling)


# --- 2. Every exit code the CLI raises is in the table -------------------------


@dataclass(frozen=True)
class ExitSite:
    path: str
    scope: str
    expression: str


@dataclass(frozen=True)
class Resolution:
    """The codes an expression can take, and each part the walk cannot read.

    A part the walk cannot read is a *leaf*: it adds no code, and the other
    branches of the expression are still resolved and checked, so a literal
    beside a dynamic value is never hidden by it.
    """

    values: frozenset[int] = frozenset()
    leaves: frozenset[str] = frozenset()

    def __or__(self, other: Resolution) -> Resolution:
        return Resolution(self.values | other.values, self.leaves | other.leaves)


_NOTHING = Resolution()


def _codes(*values: int) -> Resolution:
    return Resolution(frozenset(values))


def _leaf(text: str) -> Resolution:
    return Resolution(leaves=frozenset({text}))


def _union(resolutions) -> Resolution:
    result = _NOTHING
    for resolution in resolutions:
        result = result | resolution
    return result


def _resolve_constant(expr: ast.Constant) -> Resolution:
    """``None`` exits ``0`` and an int is its own code; any other literal is a leaf."""

    if expr.value is None:
        return _codes(0)
    if isinstance(expr.value, int) and not isinstance(expr.value, bool):
        return _codes(expr.value)
    return _leaf(f"constant: {expr.value!r}")


@dataclass(frozen=True)
class DynamicSite:
    """An exit-code site with leaves the walk cannot read, and why each is fine.

    ``leaves`` is pinned exactly: a new dynamic leaf at the site fails, and so
    does one that went away. Every value the walk *can* read at the site is
    still checked against the table.
    """

    leaves: frozenset[str]
    reason: str


_INIT_APPLY_RESULT = DynamicSite(
    leaves=frozenset({"attribute: ai_result.exit_code"}),
    reason=(
        "`ApplyResult.exit_code` (cli/discovery/agent_instructions/apply.py), "
        "the largest `exit_contribution` of the agent-instruction targets `init` "
        "wrote: 2 for a skipped target, else 0. "
        "`test_init_apply_result_exit_code_is_zero_or_two` holds that claim."
    ),
)
_ROOT_SEAM_LEAVES = frozenset({"attribute: exc.code", "call: run(*args, **kwargs)"})
_ROOT_SEAM = (
    "The root error seam forwards the code a command already exited with: "
    "`SystemExit.code`, or the return value of a non-standalone Click run. "
    "`_emit_cli_exit_error` emits nothing unless that code is a key of "
    "`_CLI_ERROR_EXITS`, which is the table's projection "
    "(`test_root_seam_reports_only_handled_error_codes`)."
)
_STORED_HEAD_EXIT = (
    "`VerifierArtifact.head_exit_code`, a reported field, not this process's "
    "exit. A verifier built in this process writes it only through "
    "`head_exit_code=` keywords, which are sites of this walk; one read back "
    "from a `verifier.json` on disk carries whatever int the file holds, and "
    "the model narrows it no further."
)
#: Exit-code sites under ``cli/`` with leaves no static rule reads, keyed by
#: file, enclosing function and expression. A new site with a leaf fails until
#: it is listed here with its leaves; a listed site that is gone, or whose
#: leaves changed, fails too.
DYNAMIC_EXIT_SITES: dict[ExitSite, DynamicSite] = {
    ExitSite("agents_shipgate/cli/_register_init.py", "register.init", "final_exit"): (
        _INIT_APPLY_RESULT
    ),
    ExitSite(
        "agents_shipgate/cli/_register_init.py",
        "register.init",
        "max(manifest_exit, agent_instructions_exit) or None",
    ): _INIT_APPLY_RESULT,
    ExitSite("agents_shipgate/cli/setup_control.py", "_emit", "exit_code"): _INIT_APPLY_RESULT,
    ExitSite("agents_shipgate/cli/setup_control.py", "setup_control_envelope", "exit_code"): (
        _INIT_APPLY_RESULT
    ),
    ExitSite("agents_shipgate/cli/agent_mode.py", "_emit_cli_exit_error", "exit_code"): (
        DynamicSite(leaves=_ROOT_SEAM_LEAVES, reason=_ROOT_SEAM)
    ),
    ExitSite("agents_shipgate/cli/agent_mode.py", "emit_agent_mode_error_action", "exit_code"): (
        DynamicSite(
            leaves=_ROOT_SEAM_LEAVES,
            reason="An emitter parameter; its one caller here is the root seam. " + _ROOT_SEAM,
        )
    ),
    ExitSite("agents_shipgate/cli/bootstrap.py", "bootstrap", "step['exit_code']"): DynamicSite(
        leaves=frozenset({"subscript: step['exit_code']"}),
        reason=(
            "`bootstrap` exits with the return code of the last child step that "
            "failed, `python -P -m agents_shipgate <detect|init|scan|apply-patches>` "
            "(`_run_step` records it in the step dict, the `_run_step` site "
            "below). The child's codes are this walk's other sites; a child that "
            "dies on an uncaught error passes its `1` through, as the table's "
            "closing note says of exit `1`."
        ),
    ),
    ExitSite("agents_shipgate/cli/bootstrap.py", "_run_step", "completed.returncode"): DynamicSite(
        leaves=frozenset({"attribute: completed.returncode"}),
        reason=(
            "The `\"exit_code\"` of a step dict: the return code of the child "
            "`agents-shipgate` process `bootstrap` ran (`subprocess.run`), whose "
            "own exit codes are this walk's other sites."
        ),
    ),
    ExitSite(
        "agents_shipgate/cli/agent_interface.py", "control", "bound_verifier.head_exit_code"
    ): DynamicSite(
        leaves=frozenset({"attribute: bound_verifier.head_exit_code"}),
        reason="`agent control` reports the stored run's code in its envelope. "
        + _STORED_HEAD_EXIT,
    ),
    ExitSite("agents_shipgate/cli/verification.py", "assemble", "verifier.head_exit_code"): (
        DynamicSite(
            leaves=frozenset({"attribute: verifier.head_exit_code"}),
            reason="`verification assemble` records the assembled verifier's code. "
            + _STORED_HEAD_EXIT,
        )
    ),
    ExitSite(
        "agents_shipgate/cli/verify/orchestrator.py",
        "_write_verify_run_artifact",
        "verifier.head_exit_code",
    ): DynamicSite(
        leaves=frozenset({"attribute: verifier.head_exit_code"}),
        reason="`verify-run.json` records the verifier's code. " + _STORED_HEAD_EXIT,
    ),
}


def _module_name(path: Path) -> str:
    rel = path.relative_to(SRC_ROOT).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _module_path(name: str) -> Path | None:
    base = SRC_ROOT.joinpath(*name.split("."))
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.is_file():
            return candidate
    return None


def _shallow_walk(node: ast.AST):
    """Every node in ``node``'s body, not entering nested functions or classes."""

    stack = list(ast.iter_child_nodes(node))
    while stack:
        child = stack.pop()
        yield child
        if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue
        stack.extend(ast.iter_child_nodes(child))


def _import_from_source(node: ast.ImportFrom, package: str) -> str:
    """The absolute module a ``from ... import`` reads, its relative level resolved."""

    source_module = node.module or ""
    if not node.level:
        return source_module
    base = package.split(".")
    if node.level > 1:
        base = base[: -(node.level - 1)]
    return ".".join([*base, *([source_module] if source_module else [])])


class _Module:
    _cache: dict[str, _Module] = {}

    def __init__(self, name: str, path: Path, source: str | None = None) -> None:
        self.name = name
        self.path = path
        if source is None:
            source = path.read_text(encoding="utf-8")
        self.tree = ast.parse(source, filename=str(path))
        self.parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(self.tree):
            for child in ast.iter_child_nodes(parent):
                self.parents[child] = parent
        self.functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        self.classes: dict[str, ast.ClassDef] = {}
        self.constants: dict[str, ast.expr] = {}
        self.imports: dict[str, tuple[str, str | None]] = {}
        self._index_top_level()
        self._index_imports(name if path.name == "__init__.py" else name.rpartition(".")[0])

    def _index_top_level(self) -> None:
        """The module's own functions, classes and named constants."""

        for node in self.tree.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                self.functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                self.classes[node.name] = node
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.constants[target.id] = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.value is not None:
                    self.constants[node.target.id] = node.value

    def _index_imports(self, package: str) -> None:
        """Each name an import anywhere in the module binds: (module, attribute)."""

        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom):
                source_module = _import_from_source(node, package)
                for alias in node.names:
                    self.imports[alias.asname or alias.name] = (source_module, alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname:
                        self.imports[alias.asname] = (alias.name, None)

    @classmethod
    def load(cls, name: str) -> _Module | None:
        if name not in cls._cache:
            path = _module_path(name)
            if path is None or not name.startswith("agents_shipgate"):
                return None
            cls._cache[name] = cls(name, path)
        return cls._cache[name]

    def enclosing_function(self, node: ast.AST):
        current = self.parents.get(node)
        while current is not None:
            if isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef):
                return current
            current = self.parents.get(current)
        return None

    def qualname(self, node: ast.AST) -> str:
        names = []
        current = self.parents.get(node)
        while current is not None:
            if isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                names.append(current.name)
            current = self.parents.get(current)
        return ".".join(reversed(names)) or "<module>"


class _Resolver:
    """Resolve an exit-code expression to the codes it can take, and its leaves."""

    MAX_DEPTH = 24

    def __init__(self) -> None:
        self._active: set[tuple[str, int, str]] = set()

    def resolve(self, expr: ast.expr | None, module: _Module, fn, depth: int = 0) -> Resolution:
        if depth > self.MAX_DEPTH:
            return _leaf(f"too deep: {ast.unparse(expr)}")
        if expr is None:
            return _codes(0)
        if isinstance(expr, ast.Constant):
            return _resolve_constant(expr)
        if isinstance(expr, ast.IfExp):
            return self.resolve(expr.body, module, fn, depth + 1) | self.resolve(
                expr.orelse, module, fn, depth + 1
            )
        if isinstance(expr, ast.BoolOp):
            return _union(self.resolve(value, module, fn, depth + 1) for value in expr.values)
        if isinstance(expr, ast.Name):
            return self._resolve_name(expr.id, module, fn, depth)
        if isinstance(expr, ast.Call):
            return self._resolve_call(expr, module, fn, depth)
        if isinstance(expr, ast.Attribute):
            return self._resolve_attribute(expr, depth)
        return _leaf(f"{type(expr).__name__.lower()}: {ast.unparse(expr)}")

    def _resolve_attribute(self, expr: ast.Attribute, depth: int) -> Resolution:
        """``fail_policy.exit_code``: what ``build_release_decision`` stored.

        A ``FailPolicy`` is built only there, from ``exit_code_for_report``,
        and the one read under ``cli/`` is ``run_scan`` returning the report it
        just built; ``test_fail_policy_exit_code_is_the_exit_policy_result``
        holds both claims. Every other attribute is a leaf.
        """

        if (
            expr.attr == "exit_code"
            and isinstance(expr.value, ast.Attribute)
            and expr.value.attr == "fail_policy"
        ):
            policy = _Module.load("agents_shipgate.ci.exit_policy")
            fn = policy.functions["exit_code_for_report"]
            return _union(
                self.resolve(node.value, policy, fn, depth + 1)
                for node in _shallow_walk(fn)
                if isinstance(node, ast.Return)
            )
        return _leaf(f"attribute: {ast.unparse(expr)}")

    def _resolve_name(self, name: str, module: _Module, fn, depth: int) -> Resolution:
        if fn is not None:
            local = self._resolve_local(name, module, fn, depth)
            if local is not None:
                return local
            outer = module.enclosing_function(fn)
            if outer is not None:
                # A closure reads the name from the function it is defined in.
                return self._resolve_name(name, module, outer, depth + 1)
        return self._resolve_module_name(name, module, depth)

    def _resolve_local(self, name: str, module: _Module, fn, depth: int) -> Resolution | None:
        """``name`` as ``fn`` binds it; ``None`` when ``fn`` does not bind it."""

        key = (module.name, fn.lineno, f"<local {name}>")
        if key in self._active:
            # ``x = f(x)``: the self-reference adds no value the other
            # bindings of ``x`` do not already contribute.
            return _NOTHING
        assigned = [
            node
            for node in _shallow_walk(fn)
            if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.NamedExpr)
            and name in _assigned_names(node)
        ]
        bound_otherwise = any(
            isinstance(node, ast.For | ast.AsyncFor | ast.With | ast.AsyncWith | ast.ExceptHandler)
            and name in _bound_by_statement(node)
            for node in _shallow_walk(fn)
        )
        params = _parameters(fn)
        if not (assigned or bound_otherwise or name in params):
            return None
        self._active.add(key)
        try:
            result = _NOTHING
            if bound_otherwise:
                result = result | _leaf(f"loop, with or except binding: {name}")
            for node in assigned:
                result = result | self._resolve_assignment(node, name, module, fn, depth)
            if name in params:
                # A reassigned parameter can still reach the exit with the
                # value its caller passed.
                result = result | self._resolve_parameter(
                    name, params.index(name), module, fn, depth
                )
            return result
        finally:
            self._active.discard(key)

    def _resolve_assignment(self, node: ast.AST, name: str, module: _Module, fn, depth: int):
        """The value one assignment in ``fn`` gives ``name``."""

        if isinstance(node, ast.AugAssign):
            return _leaf(f"augmented assignment: {ast.unparse(node)}")
        position = _unpacked_position(node, name)
        if position is None:
            return self.resolve(node.value, module, fn, depth + 1)
        if position < 0:
            return _leaf(f"binding pattern: {ast.unparse(node)}")
        return self._resolve_element(node.value, position, module, fn, depth)

    def _resolve_module_name(self, name: str, module: _Module, depth: int) -> Resolution:
        """``name`` as a module-level constant or an imported int; else a leaf."""

        if name in module.constants:
            return self.resolve(module.constants[name], module, None, depth + 1)
        if name in module.imports:
            source, attr = module.imports[name]
            if attr is not None:
                imported = importlib.import_module(source)
                value = getattr(imported, attr, None)
                if isinstance(value, int) and not isinstance(value, bool):
                    return _codes(value)
        return _leaf(f"name: {name}")

    def _resolve_element(self, expr: ast.expr, position: int, module: _Module, fn, depth: int):
        """Element ``position`` of the tuple ``expr`` evaluates to."""

        if isinstance(expr, ast.Tuple):
            if position >= len(expr.elts) or any(isinstance(e, ast.Starred) for e in expr.elts):
                return _leaf(f"tuple shape: {ast.unparse(expr)}")
            return self.resolve(expr.elts[position], module, fn, depth + 1)
        if isinstance(expr, ast.IfExp):
            return self._resolve_element(
                expr.body, position, module, fn, depth + 1
            ) | self._resolve_element(expr.orelse, position, module, fn, depth + 1)
        if isinstance(expr, ast.Call):
            func = expr.func
            # ``TABLE.get(key, default)`` over a module-level dict of tuples.
            if (
                isinstance(func, ast.Attribute)
                and func.attr == "get"
                and isinstance(func.value, ast.Name)
                and isinstance(module.constants.get(func.value.id), ast.Dict)
            ):
                table = module.constants[func.value.id]
                result = _union(
                    self._resolve_element(entry, position, module, None, depth + 1)
                    for entry in [*table.values, *expr.args[1:2]]
                )
                if len(expr.args) < 2:
                    result = result | _leaf(f"dict get without a default: {ast.unparse(expr)}")
                return result
            target = self._callee(func, module, fn)
            if target is not None:
                callee_module, callee = target
                returns = [node for node in _shallow_walk(callee) if isinstance(node, ast.Return)]
                if not returns:
                    return _leaf(f"returns nothing: {callee.name}")
                return _union(
                    _leaf(f"returns None: {callee.name}")
                    if node.value is None
                    else self._resolve_element(
                        node.value, position, callee_module, callee, depth + 1
                    )
                    for node in returns
                )
        return _leaf(f"element {position}: {ast.unparse(expr)}")

    def _resolve_parameter(self, name: str, index: int, module: _Module, fn, depth: int):
        key = (module.name, fn.lineno, name)
        if key in self._active:
            return _NOTHING
        self._active.add(key)
        try:
            if isinstance(module.parents.get(fn), ast.ClassDef):
                return _leaf(f"method parameter: {fn.name}.{name}")
            calls = _callers(module, fn)
            if not calls:
                return _leaf(f"parameter with no caller: {fn.name}.{name}")
            default = _parameter_default(fn, name)
            result = _NOTHING
            for caller_module, call in calls:
                if any(isinstance(arg, ast.Starred) for arg in call.args) or any(
                    keyword.arg is None for keyword in call.keywords
                ):
                    result = result | _leaf(f"star arguments: {ast.unparse(call)}")
                    continue
                argument = _argument(call, name, index)
                if argument is None:
                    if default is None:
                        result = result | _leaf(f"argument not passed: {fn.name}.{name}")
                        continue
                    result = result | self.resolve(default, module, None, depth + 1)
                    continue
                scope = caller_module.enclosing_function(call)
                result = result | self.resolve(argument, caller_module, scope, depth + 1)
            return result
        finally:
            self._active.discard(key)

    def _resolve_call(self, call: ast.Call, module: _Module, fn, depth: int) -> Resolution:
        if isinstance(call.func, ast.Name) and call.func.id in {"max", "min", "int"}:
            return _union(
                self.resolve(argument, module, fn, depth + 1)
                for argument in [*call.args, *(kw.value for kw in call.keywords)]
            )
        target = self._callee(call.func, module, fn)
        if target is None:
            return _leaf(f"call: {ast.unparse(call)}")
        callee_module, callee = target
        key = (callee_module.name, callee.lineno, "<return>")
        if key in self._active:
            return _NOTHING
        self._active.add(key)
        try:
            returns = [node for node in _shallow_walk(callee) if isinstance(node, ast.Return)]
            if not returns:
                return _leaf(f"returns nothing: {callee.name}")
            return _union(
                self.resolve(node.value, callee_module, callee, depth + 1) for node in returns
            )
        finally:
            self._active.discard(key)

    def _callee(self, func: ast.expr, module: _Module, fn=None):
        if isinstance(func, ast.Name):
            return _callee_by_name(func.id, module, fn)
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            return _callee_by_attribute(func, module)
        return None


def _callee_by_name(name: str, module: _Module, fn):
    """The function ``name(...)`` calls: nested, of the module, or imported."""

    scope = fn
    while scope is not None:
        # A function defined inside the caller or one enclosing it.
        for node in _shallow_walk(scope):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name:
                return module, node
        scope = module.enclosing_function(scope)
    if name in module.functions:
        return module, module.functions[name]
    source, attr = module.imports.get(name, ("", None))
    if attr is None:
        return None
    imported = _Module.load(source)
    if imported is not None and attr in imported.functions:
        return imported, imported.functions[attr]
    return None


def _callee_by_attribute(func: ast.Attribute, module: _Module):
    """The function ``alias.name(...)`` calls, ``alias`` an imported module."""

    bound = module.imports.get(func.value.id)
    if bound is None:
        return None
    source, attr = bound
    imported = _Module.load(source if attr is None else f"{source}.{attr}")
    if imported is not None and func.attr in imported.functions:
        return imported, imported.functions[func.attr]
    return None


def _assigned_names(node: ast.AST) -> set[str]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return {sub.id for target in targets for sub in ast.walk(target) if isinstance(sub, ast.Name)}


@functools.cache
def _cli_modules() -> tuple[_Module, ...]:
    return tuple(_Module.load(_module_name(path)) for path in sorted(CLI_ROOT.rglob("*.py")))


def _callers(module: _Module, fn) -> list[tuple[_Module, ast.Call]]:
    """Calls of ``fn``: in its own module by name, elsewhere under ``cli/`` by import."""

    found = []
    for candidate in {module.name: module, **{m.name: m for m in _cli_modules()}}.values():
        local = candidate is module
        aliases = {
            alias
            for alias, (source, attr) in candidate.imports.items()
            if source == module.name and attr == fn.name
        }
        modules = {
            alias
            for alias, (source, attr) in candidate.imports.items()
            if (source if attr is None else f"{source}.{attr}") == module.name
        }
        for node in ast.walk(candidate.tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name) and (
                (local and func.id == fn.name) or func.id in aliases
            ):
                found.append((candidate, node))
            elif isinstance(func, ast.Attribute) and func.attr == fn.name and (
                local or (isinstance(func.value, ast.Name) and func.value.id in modules)
            ):
                found.append((candidate, node))
    return found


def _bound_by_statement(node: ast.AST) -> set[str]:
    if isinstance(node, ast.For | ast.AsyncFor):
        targets = [node.target]
    elif isinstance(node, ast.With | ast.AsyncWith):
        targets = [item.optional_vars for item in node.items if item.optional_vars is not None]
    else:
        return {node.name} if getattr(node, "name", None) else set()
    return {sub.id for target in targets for sub in ast.walk(target) if isinstance(sub, ast.Name)}


def _unpacked_position(node: ast.AST, name: str) -> int | None:
    """``None`` when ``node`` binds ``name`` directly, its tuple position, or -1."""

    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    if any(isinstance(target, ast.Name) and target.id == name for target in targets):
        return None
    for target in targets:
        if isinstance(target, ast.Tuple) and not any(
            isinstance(elt, ast.Starred) for elt in target.elts
        ):
            for i, elt in enumerate(target.elts):
                if isinstance(elt, ast.Name) and elt.id == name:
                    return i
    return -1


def _parameters(fn) -> list[str]:
    args = fn.args
    return [arg.arg for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs)]


def _parameter_default(fn, name: str) -> ast.expr | None:
    args = fn.args
    positional = [*args.posonlyargs, *args.args]
    offset = len(positional) - len(args.defaults)
    for i, arg in enumerate(positional):
        if arg.arg == name and i >= offset:
            return args.defaults[i - offset]
    for arg, default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        if arg.arg == name:
            return default
    return None


def _argument(call: ast.Call, name: str, index: int) -> ast.expr | None:
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    if index < len(call.args):
        return call.args[index]
    return None


#: Callables that end the process with their argument as the code, however
#: they are reached: ``typer.Exit``, ``click.exceptions.Exit``, ``SystemExit``,
#: ``sys.exit``, ``os._exit``, ``ctx.exit`` on any context, and the builtins.
_EXIT_CALLABLES = frozenset({"Exit", "SystemExit", "exit", "_exit", "quit"})


def _click_exception_codes() -> dict[str, int]:
    """Click's exception classes, by name, and the code Click exits with."""

    import typer

    codes: dict[str, int] = {"Abort": 1}
    modules = [importlib.import_module(typer.BadParameter.__module__)]
    try:
        modules.append(importlib.import_module("click.exceptions"))
    except ImportError:
        pass
    for exceptions in modules:
        for name, value in vars(exceptions).items():
            code = getattr(value, "exit_code", None)
            if isinstance(value, type) and isinstance(code, int) and name != "Exit":
                codes[name] = code
    return codes


_CLICK_EXCEPTION_CODES = _click_exception_codes()


def _callable_name(func: ast.expr, module: _Module) -> str | None:
    """The name ``func`` calls, through ``import ... as`` aliases."""

    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        imported = module.imports.get(func.id)
        if imported is not None:
            source, attr = imported
            return attr if attr is not None else source.rpartition(".")[2]
        return func.id
    return None


def _exit_call_code(call: ast.Call, module: _Module) -> tuple[bool, ast.expr | None]:
    """Whether ``call`` ends the process, and the expression of its code."""

    func = call.func
    name = _callable_name(func, module)
    if name not in _EXIT_CALLABLES:
        return False, None
    if isinstance(func, ast.Name) and func.id in module.functions:
        return False, None  # a function of this module that happens to be named so
    for keyword in call.keywords:
        if keyword.arg == "code":
            return True, keyword.value
    return True, call.args[0] if call.args else None


def _raised_exception_code(node: ast.Raise, module: _Module, seen=frozenset()) -> int | None:
    """The code Click exits with for a raised Click exception class, else None."""

    exc = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
    name = _callable_name(exc, module) if exc is not None else None
    return _exception_class_code(name, module, seen)


def _exception_class_code(name: str | None, module: _Module, seen=frozenset()) -> int | None:
    if name is None or name in seen:
        return None
    if name in module.classes:
        cls = module.classes[name]
        for statement in cls.body:
            targets = (
                statement.targets
                if isinstance(statement, ast.Assign)
                else [statement.target]
                if isinstance(statement, ast.AnnAssign)
                else []
            )
            value = getattr(statement, "value", None)
            if any(isinstance(t, ast.Name) and t.id == "exit_code" for t in targets) and (
                isinstance(value, ast.Constant) and isinstance(value.value, int)
            ):
                return value.value
        for base in cls.bases:
            code = _exception_class_code(_callable_name(base, module), module, seen | {name})
            if code is not None:
                return code
        return None
    return _CLICK_EXCEPTION_CODES.get(name)


def _module_exit_sites(module: _Module, resolver: _Resolver, rel: str):
    """(site, resolution) for every exit-code site in one module."""

    for node in ast.walk(module.tree):
        fn = module.enclosing_function(node)
        scope = module.qualname(node)
        if isinstance(node, ast.Raise) and node.exc is not None:
            exc = node.exc
            if not isinstance(exc, ast.Call) and _callable_name(exc, module) in _EXIT_CALLABLES:
                # ``raise typer.Exit``: the class, raised without a code.
                yield ExitSite(rel, scope, ast.unparse(exc)), _codes(0)
                continue
            code = _raised_exception_code(node, module)
            if code is not None:
                yield ExitSite(rel, scope, ast.unparse(exc)), _codes(code)
            continue
        if isinstance(node, ast.Dict):
            # ``{"exit_code": ...}``: a code recorded in a mapping a caller
            # reads back, as ``bootstrap`` does with each step's result.
            for key, value in zip(node.keys, node.values, strict=True):
                if (
                    isinstance(key, ast.Constant)
                    and isinstance(key.value, str)
                    and (key.value == "exit_code" or key.value.endswith("_exit_code"))
                ):
                    yield ExitSite(rel, scope, ast.unparse(value)), resolver.resolve(
                        value, module, fn
                    )
            continue
        if not isinstance(node, ast.Call):
            continue
        is_exit, expression = _exit_call_code(node, module)
        expressions = [expression] if is_exit else []
        # ``exit_code=`` and ``head_exit_code=``: a code reported in an
        # agent-mode line or recorded for the process to exit with.
        expressions += [
            kw.value
            for kw in node.keywords
            if kw.arg is not None and (kw.arg == "exit_code" or kw.arg.endswith("_exit_code"))
        ]
        for expr in expressions:
            site = ExitSite(rel, scope, ast.unparse(expr) if expr is not None else "")
            yield site, resolver.resolve(expr, module, fn)


def _cli_exit_sites():
    """(site, resolution) for every exit-code site under ``cli/``."""

    resolver = _Resolver()
    for path in sorted(CLI_ROOT.rglob("*.py")):
        module = _Module.load(_module_name(path))
        assert module is not None, path
        yield from _module_exit_sites(module, resolver, path.relative_to(SRC_ROOT).as_posix())


@functools.cache
def _sites_by_key() -> dict[ExitSite, Resolution]:
    """Every site under ``cli/``, merged by key. Cached: the tree does not change in a run."""

    merged: dict[ExitSite, Resolution] = {}
    for site, resolution in _cli_exit_sites():
        merged[site] = merged.get(site, _NOTHING) | resolution
    return merged


def test_every_exit_code_the_cli_raises_is_in_the_table() -> None:
    table = exit_codes.contract_codes()
    sites = _sites_by_key()
    outside = [
        f"{site.path} {site.scope}: {site.expression} -> {code}"
        for site, resolution in sites.items()
        for code in sorted(resolution.values - table)
    ]
    assert not outside, "exit codes outside schemas/exit_codes.py:\n" + "\n".join(outside)
    dynamic = {site: resolution.leaves for site, resolution in sites.items() if resolution.leaves}
    unlisted = {site: leaves for site, leaves in dynamic.items() if site not in DYNAMIC_EXIT_SITES}
    assert not unlisted, (
        "exit-code sites with parts no rule reads; resolve them or list them in "
        "DYNAMIC_EXIT_SITES with their leaves and where the value comes from:\n"
        + "\n".join(f"{site}: {sorted(leaves)}" for site, leaves in sorted(unlisted.items(), key=str))
    )
    changed = {
        site: (sorted(entry.leaves), sorted(dynamic.get(site, ())))
        for site, entry in DYNAMIC_EXIT_SITES.items()
        if dynamic.get(site) != entry.leaves
    }
    assert not changed, f"DYNAMIC_EXIT_SITES entries whose leaves changed or are gone: {changed}"
    raised = set().union(*(resolution.values for resolution in sites.values()))
    assert raised == table, f"the table lists codes no CLI site raises: {sorted(table - raised)}"


#: Each scope under ``cli/`` that can exit ``20``, and the words of STABILITY's
#: row ``20`` that name its command. ``None`` marks a scope that only reports or
#: forwards a ``20`` some other listed scope produced.
EXIT_20_SCOPES: dict[tuple[str, str], str | None] = {
    ("agents_shipgate/cli/_register_scan.py", "register.scan"): "`scan` and `verify` exit `20`",
    ("agents_shipgate/cli/verify/command.py", "verify"): "`scan` and `verify` exit `20`",
    ("agents_shipgate/cli/verify/command.py", "_verify_envelope"): None,
    ("agents_shipgate/cli/verify/command.py", "_verify_envelope.denied"): None,
    ("agents_shipgate/cli/verify/orchestrator.py", "run_verify"): None,
    ("agents_shipgate/cli/verify/orchestrator.py", "_build_verifier"): None,
    ("agents_shipgate/cli/skill.py", "_run"): "`skill lint`, `skill security` and `skill review`",
    ("agents_shipgate/cli/fixture.py", "fixture_run"): (
        "`fixture run` exits with the code of the `scan` or `verify` it runs"
    ),
    ("agents_shipgate/cli/fixture.py", "_run_verify_pr_fixture"): (
        "when a replay fixture's verifier result differs from the one it records"
    ),
    ("agents_shipgate/cli/fixture.py", "fixture_verify"): (
        "`fixture verify` when a fixture's summary or release decision differs"
    ),
    ("agents_shipgate/cli/org.py", "org_status"): "`org status`",
    ("agents_shipgate/cli/_register_baseline.py", "register.baseline_status"): (
        "`baseline status --require-owner`/`--require-expiry`/`--max-age-days`"
    ),
    ("agents_shipgate/cli/host_audit.py", "audit"): "`audit --host --drift --fail-on-drift`",
    ("agents_shipgate/cli/registry.py", "registry_report"): "`registry report --fail-on-bypass`",
    ("agents_shipgate/cli/registry.py", "_drift_report_command"): (
        "`registry report --drift --fail-on-drift`"
    ),
    ("agents_shipgate/cli/registry.py", "registry_verify"): "`registry verify --fail-on-issue`",
}


def test_every_scope_that_exits_20_is_named_in_stability_row_20() -> None:
    """A new way to exit ``20`` must be named in the rule a caller reads."""

    row = exit_codes.exit_code(20).detail
    scopes = {
        (site.path, site.scope)
        for site, resolution in _sites_by_key().items()
        if 20 in resolution.values
    }
    unnamed = sorted(scopes - set(EXIT_20_SCOPES))
    assert not unnamed, (
        "these scopes can exit 20 but EXIT_20_SCOPES does not say which command of "
        f"STABILITY's row 20 they are: {unnamed}"
    )
    assert not set(EXIT_20_SCOPES) - scopes, sorted(set(EXIT_20_SCOPES) - scopes)
    for scope, words in EXIT_20_SCOPES.items():
        if words is not None:
            assert words in row, (scope, words)


def test_fail_policy_exit_code_is_the_exit_policy_result() -> None:
    """The claims ``_Resolver._resolve_attribute`` and ``_STORED_HEAD_EXIT`` rest on.

    A ``FailPolicy`` is built only by ``build_release_decision``, from
    ``exit_code_for_report``, and the one ``fail_policy.exit_code`` read under
    ``cli/`` is ``run_scan`` returning the report it just built.
    ``head_exit_code`` is written only through ``head_exit_code=`` keywords
    under ``cli/``, never by attribute assignment.
    """

    fail_policy_builders = []
    fail_policy_reads = []
    head_writers = []
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        rel = path.relative_to(SRC_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if name == "FailPolicy":
                    fail_policy_builders.append(
                        (rel, [ast.unparse(kw) for kw in node.keywords if kw.arg == "exit_code"])
                    )
                if any(kw.arg == "head_exit_code" for kw in node.keywords):
                    head_writers.append(rel)
            if (
                isinstance(node, ast.Attribute)
                and node.attr == "exit_code"
                and isinstance(node.value, ast.Attribute)
                and node.value.attr == "fail_policy"
                and rel.startswith("agents_shipgate/cli/")
            ):
                fail_policy_reads.append(rel)
            if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    assert not (
                        isinstance(target, ast.Attribute)
                        and target.attr in {"head_exit_code", "fail_policy"}
                    ), (rel, ast.unparse(target))
    assert fail_policy_builders == [
        ("agents_shipgate/ci/release_decision.py", ["exit_code=exit_code"])
    ]
    decision_source = _flat(_read("src/agents_shipgate/ci/release_decision.py"))
    assert "exit_code = exit_code_for_report(" in decision_source
    assert fail_policy_reads == ["agents_shipgate/cli/scan/orchestrator.py"]
    assert head_writers and all(rel.startswith("agents_shipgate/cli/") for rel in head_writers)


def test_init_apply_result_exit_code_is_zero_or_two() -> None:
    """The claim the ``init`` entries of ``DYNAMIC_EXIT_SITES`` rest on."""

    apply = _Module.load("agents_shipgate.cli.discovery.agent_instructions.apply")
    result_class = apply.classes["ApplyResult"]
    target_class = apply.classes["TargetOutcome"]

    def method(cls: ast.ClassDef, name: str):
        return next(
            node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name
        )

    exit_code = method(result_class, "exit_code")
    assert [ast.unparse(d) for d in exit_code.decorator_list] == ["property"]
    returns = [ast.unparse(n.value) for n in _shallow_walk(exit_code) if isinstance(n, ast.Return)]
    assert returns == ["max((t.exit_contribution for t in self.targets), default=0)"]
    targets = next(
        node
        for node in result_class.body
        if isinstance(node, ast.AnnAssign) and ast.unparse(node.target) == "targets"
    )
    assert ast.unparse(targets.annotation) == "list[TargetOutcome]"
    contribution = method(target_class, "exit_contribution")
    resolver = _Resolver()
    resolved = _union(
        resolver.resolve(node.value, apply, contribution)
        for node in _shallow_walk(contribution)
        if isinstance(node, ast.Return)
    )
    assert resolved == _codes(0, 2)


def test_root_seam_reports_only_handled_error_codes(monkeypatch, capsys) -> None:
    """The claim the root-seam entries of ``DYNAMIC_EXIT_SITES`` rest on."""

    monkeypatch.setenv(agent_mode.AGENT_MODE_ENV_VAR, "1")
    for code in [*range(0, 30), 64, 127, 255, -1, None, "2"]:
        token = agent_mode._CLI_ROUTING_REPORTED.set(False)
        try:
            agent_mode._emit_cli_exit_error(code)
        finally:
            agent_mode._CLI_ROUTING_REPORTED.reset(token)
        lines = [line for line in capsys.readouterr().err.splitlines() if line.strip()]
        expected = 1 if code in HANDLED_ERROR_CODES else 0
        assert len(lines) == expected, (code, lines)
        if lines:
            assert json.loads(lines[0])["exit_code"] == code


def test_every_named_exit_code_in_the_package_is_in_the_table() -> None:
    """Integers bound to an exit-code name, wherever they sit, are codes too.

    Module-level ``*EXIT*`` names, ``exit_code = N`` in a class body (Click's
    own idiom for an exception's code) and ``x.exit_code = N``.
    """

    found: dict[str, int] = {}
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        rel = path.relative_to(SRC_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {
            child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)
        }
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign | ast.AnnAssign):
                continue
            value = node.value
            if not (
                isinstance(value, ast.Constant)
                and isinstance(value.value, int)
                and not isinstance(value.value, bool)
            ):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            parent = parents.get(node)
            for target in targets:
                if isinstance(target, ast.Name) and parent is tree and "EXIT" in target.id.upper():
                    found[f"{rel}:{target.id}"] = value.value
                elif (
                    isinstance(target, ast.Name)
                    and isinstance(parent, ast.ClassDef)
                    and target.id == "exit_code"
                ):
                    found[f"{rel}:{parent.name}.exit_code"] = value.value
                elif isinstance(target, ast.Attribute) and target.attr == "exit_code":
                    found[f"{rel}:{ast.unparse(target)}"] = value.value
    assert "agents_shipgate/cli/_register_baseline.py:BASELINE_INTEGRITY_EXIT_CODE" in found
    outside = {name: code for name, code in found.items() if code not in exit_codes.contract_codes()}
    assert outside == {}


def _probe_sites(source: str) -> dict[str, Resolution]:
    module = _Module(
        "agents_shipgate.cli._probe", CLI_ROOT / "_probe.py", source=textwrap.dedent(source)
    )
    sites: dict[str, Resolution] = {}
    for site, resolution in _module_exit_sites(module, _Resolver(), "probe"):
        key = f"{site.scope}: {site.expression}"
        sites[key] = sites.get(key, _NOTHING) | resolution
    return sites


def test_the_walk_finds_every_spelling_of_an_exit() -> None:
    """Each way a module can end the process is a site, however it is spelled."""

    sites = _probe_sites(
        """
        import click
        import sys as _sys
        import typer
        from sys import exit as _exit
        from typer import Exit as Stop


        class RefusedError(click.ClickException):
            exit_code = 9


        class QuietRefusal(RefusedError):
            pass


        def one(context):
            context.exit(9)
            click.get_current_context().exit(9)
            exit(9)
            quit(9)
            _sys.exit(9)
            _exit(9)
            Stop(9)
            raise RefusedError("no")
            raise QuietRefusal("no")
            raise typer.BadParameter("no")
            raise click.ClickException("no")
            raise typer.Abort()
            raise typer.Exit
            return {"label": "step", "exit_code": 7, "head_exit_code": 8}
        """
    )
    assert sites == {
        "one: 9": _codes(9),
        "one: 7": _codes(7),
        "one: 8": _codes(8),
        "one: RefusedError('no')": _codes(9),
        "one: QuietRefusal('no')": _codes(9),
        "one: typer.BadParameter('no')": _codes(2),
        "one: click.ClickException('no')": _codes(1),
        "one: typer.Abort()": _codes(1),
        "one: typer.Exit": _codes(0),
    }


def test_the_resolver_reads_every_branch_it_can() -> None:
    """A dynamic part does not hide a literal beside it, and each form resolves."""

    sites = _probe_sites(
        """
        import typer
        LIMIT_EXIT_CODE = 6
        TABLE = {"a": ("x", 3), "b": ("y", 4)}


        def _code(flag):
            if flag:
                return 20
            return 0


        def _exit(exc, exit_code):
            return typer.Exit(exit_code)


        def command(flag, kind, result):
            code = 2 if kind else 3
            final = result.exit_code
            if flag:
                final = 9
            _label, mapped = TABLE.get(kind, ("z", 5))
            raise _exit(None, 4)
            raise typer.Exit(LIMIT_EXIT_CODE)
            raise typer.Exit(max(code, _code(flag)))
            raise SystemExit(code)
            raise typer.Exit()
            raise typer.Exit(final)
            raise typer.Exit(mapped)
            raise typer.Exit(code=result["code"])
        """
    )
    assert sites == {
        "_exit: exit_code": _codes(4),
        "command: LIMIT_EXIT_CODE": _codes(6),
        "command: max(code, _code(flag))": _codes(0, 2, 3, 20),
        "command: code": _codes(2, 3),
        "command: ": _codes(0),
        "command: final": Resolution(frozenset({9}), frozenset({"attribute: result.exit_code"})),
        "command: mapped": _codes(3, 4, 5),
        "command: result['code']": _leaf("subscript: result['code']"),
    }


# --- 3. STABILITY's exit-20 rule is the one ci/exit_policy.py applies ----------

_STABILITY = _flat(_read("STABILITY.md"))
_RULE = {
    "either_mode": (
        "**(1) Either mode:** a `release_decision.blockers[]` entry or an active "
        "finding has a severity in the resolved `fail_on`"
    ),
    "strict_decision": "the decision is `blocked` or `insufficient_evidence`",
    "strict_gap": "the run has a semantic, binding or policy evidence gap",
    "strict_blocks_release": "or an active finding sets `blocks_release`",
    "default_fail_on": "else the mode's default: none in advisory, `critical` in strict",
    "active": (
        "An active finding is unsuppressed, carries no `support` or a `support` with "
        "`policy_eligible: true`, and, when a baseline is loaded, is not baseline-matched"
    ),
    "exit_zero": "no exit-`20` condition holds",
    "advisory_default": (
        "Advisory mode with an empty resolved `fail_on` (the advisory default) "
        "therefore exits `0` on every decision, `blocked` included"
    ),
}


#: The decisions on which STABILITY's row ``20`` says strict mode exits 20,
#: read from that row's text, so the truth table below expects what the
#: document says today.
_STRICT_DECISIONS = frozenset(
    re.findall(
        r"`(\w+)`",
        re.search(r"the decision is (.*?);", exit_codes.exit_code(20).detail).group(1),
    )
)


def test_each_clause_of_the_exit_rule_is_in_stability() -> None:
    rows = _flat(exit_codes.exit_code(0).detail + " " + exit_codes.exit_code(20).detail)
    for name, clause in _RULE.items():
        assert clause in _STABILITY, (name, clause)
        assert clause in rows, (name, clause)
    assert _STRICT_DECISIONS == {"blocked", "insufficient_evidence"}


#: Finding kinds, each with the facts the documented rule reads.
_FINDINGS = {
    "none": None,
    "active_critical": {"severity": "critical"},
    "active_high": {"severity": "high"},
    "active_low": {"severity": "low"},
    "suppressed_critical": {"severity": "critical", "suppressed": True},
    "baseline_matched_critical": {"severity": "critical", "baseline_status": "matched"},
    "unsupported_critical": {"severity": "critical", "unsupported": True},
    "blocks_release_medium": {"severity": "medium", "blocks_release": True},
    "suppressed_blocks_release": {"severity": "medium", "blocks_release": True, "suppressed": True},
}
_DECISIONS = ("passed", "review_required", "insufficient_evidence", "blocked")
#: ``None`` is "no --fail-on and no ci.fail_on": the mode's default applies.
_FAIL_ON = (None, [], ["critical"], ["high"], ["medium"], ["low"], ["critical", "high"])
_MODES = ("advisory", "strict")


def _build_finding(kind: str):
    facts = _FINDINGS[kind]
    if facts is None:
        return None
    finding = _finding(
        check_id=f"check.{kind}",
        severity=facts["severity"],
        suppressed=facts.get("suppressed", False),
        baseline_status=facts.get("baseline_status"),
    )
    finding.blocks_release = facts.get("blocks_release", False)
    if facts.get("unsupported"):
        finding.support = FindingSupport(policy_eligible=False, support_hash="unsupported")
    return finding


def _documented_exit(mode, fail_on, decision, gap, finding_kind, blocker_severity, baseline_loaded):
    """The exit STABILITY § Exit codes states, and the clauses it rests on."""

    facts = _FINDINGS[finding_kind]
    resolved = fail_on if fail_on is not None else (["critical"] if mode == "strict" else [])
    clauses = ["default_fail_on"] if fail_on is None else []
    active = (
        facts is not None
        and not facts.get("suppressed", False)
        and not facts.get("unsupported", False)
        and not (baseline_loaded and facts.get("baseline_status") == "matched")
    )
    if facts is not None:
        clauses.append("active")
    reasons = []
    if blocker_severity is not None and blocker_severity in resolved:
        reasons.append("either_mode")
    if active and facts["severity"] in resolved:
        reasons.append("either_mode")
    if mode == "strict":
        if decision in _STRICT_DECISIONS:
            reasons.append("strict_decision")
        if gap:
            reasons.append("strict_gap")
        if active and facts.get("blocks_release"):
            reasons.append("strict_blocks_release")
    if reasons:
        return 20, clauses + reasons
    if mode == "advisory" and not resolved:
        clauses.append("advisory_default")
    return 0, clauses + ["exit_zero"]


def _truth_table():
    for mode, fail_on, decision, gap, finding_kind, baseline_loaded in itertools.product(
        _MODES, _FAIL_ON, _DECISIONS, (False, True), _FINDINGS, (False, True)
    ):
        # A `blocked` decision has a blocker; the engine builds no other.
        for blocker_severity in (("critical", "low") if decision == "blocked" else (None,)):
            yield mode, fail_on, decision, gap, finding_kind, blocker_severity, baseline_loaded


def test_the_truth_table_covers_each_case_the_rule_names() -> None:
    seen = {
        (case[0], clause, expected)
        for case in _truth_table()
        for expected, clauses in [_documented_exit(*case)]
        for clause in clauses
    }
    for mode in _MODES:
        assert (mode, "either_mode", 20) in seen
        assert (mode, "exit_zero", 0) in seen
        assert (mode, "default_fail_on", 0) in seen
    for clause in ("strict_decision", "strict_gap", "strict_blocks_release"):
        assert ("strict", clause, 20) in seen
        assert ("advisory", clause, 20) not in seen
    assert ("advisory", "advisory_default", 0) in seen


@pytest.mark.parametrize("mode", _MODES)
def test_exit_policy_follows_the_documented_rule(mode: str) -> None:
    """Every row of the truth table, through ``exit_code_for_report``.

    The table pins today's rule: which decisions strict mode exits ``20`` on is
    whatever STABILITY states now, and a change to it fails here until the
    documented rule and this table change with it.
    """

    mismatches = []
    rows = 0
    for case in _truth_table():
        if case[0] != mode:
            continue
        _mode, fail_on, decision, gap, finding_kind, blocker_severity, baseline_loaded = case
        finding = _build_finding(finding_kind)
        report = _report(findings=[finding] if finding is not None else [])
        blockers = (
            [ReleaseDecisionItem(check_id="check.blocker", severity=blocker_severity, title="b")]
            if blocker_severity is not None
            else []
        )
        actual = exit_code_for_report(
            report,
            mode,
            blockers=blockers,
            fail_on=fail_on,
            new_findings_only=baseline_loaded,
            release_decision=decision,
            has_semantic_gaps=gap,
        )
        expected, clauses = _documented_exit(*case)
        for clause in clauses:
            assert _RULE[clause] in _STABILITY, clause
        rows += 1
        if actual != expected:
            mismatches.append((case, expected, actual, clauses))
    assert rows > 500
    assert not mismatches, "\n".join(map(repr, mismatches[:20]))


def test_the_base_floor_reaches_the_exit_code_only() -> None:
    """``verify``'s base floor (#1024), as STABILITY's row 20 states it."""

    from agents_shipgate.ci.release_decision import build_release_decision
    from tests.test_release_decision import _tool

    clause = (
        "without `--fail-on`, it adds the base manifest's declared `ci.fail_on` to the "
        "resolved list for the exit code only, in either mode"
    )
    assert clause in _STABILITY
    tools = [_tool()]
    report = _report(findings=[_finding(severity="high")], tools=tools)
    for mode in _MODES:
        floored = build_release_decision(
            report=report, tools=tools, ci_mode=mode, fail_on=None,
            new_findings_only=False, exit_fail_on_floor=["high"],
        )
        plain = build_release_decision(
            report=report, tools=tools, ci_mode=mode, fail_on=None, new_findings_only=False,
        )
        assert floored.fail_policy.exit_code == 20
        assert floored.decision == plain.decision
        assert floored.fail_policy.fail_on == plain.fail_policy.fail_on
        assert plain.fail_policy.exit_code == 0, (mode, plain.decision)


def test_exit_one_is_outside_the_contract() -> None:
    assert re.search(r"Exit `1` means", exit_codes.NOT_A_CONTRACT_CODE)
    assert "1" not in EXIT_CODE_POLICY
