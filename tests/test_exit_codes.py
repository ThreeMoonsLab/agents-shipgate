"""One exit-code table, and every published copy of it (#1045).

``agents_shipgate.schemas.exit_codes.EXIT_CODES`` is the table. This file checks
three things against it:

1. **Every rendering is a projection of it.** The contract's
   ``exit_code_policy``, both ``.well-known`` maps, ``docs/errors.json``, the
   Markdown tables in ``STABILITY.md``, the README, ``AGENTS.md`` and the agent
   guide, the one-line lists in the skill and ``docs/architecture.md``, and
   ``cli.agent_mode``'s error table. A new hand-written ``| Code | Meaning |``
   table anywhere in the repository fails too.
2. **Every exit code the CLI raises is in it.** An AST walk of
   ``src/agents_shipgate/cli`` collects each ``typer.Exit`` / ``SystemExit`` /
   ``sys.exit`` argument and each ``exit_code=`` argument, and resolves a name
   through constants, local assignments, parameters and the functions that
   return it. A value it cannot resolve statically must be listed, with where
   the value comes from, in ``DYNAMIC_EXIT_SITES``.
3. **STABILITY's exit-``20`` rule is the one ``ci/exit_policy.py`` applies.** A
   truth table over CI mode, ``fail_on``, decision, evidence gaps and finding
   kind is run through ``exit_code_for_report``, and each case's expected exit
   comes from the documented rule, whose clauses must appear in STABILITY's
   rows. It documents today's rule only.
"""

from __future__ import annotations

import ast
import importlib
import itertools
import json
import re
import subprocess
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
    assert catalog["exit_codes"] == {
        str(row.code): row.detail.replace("**", "") for row in EXIT_CODES
    }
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
        and "| Code | Meaning |" in (REPO_ROOT / rel).read_text(encoding="utf-8", errors="replace")
    }
    # llms-full.txt is generated from AGENTS.md by scripts/build-llms-full.py.
    assert tables == {*MARKDOWN_TABLES, "llms-full.txt"}
    agents_table = exit_codes.markdown_table("summary", rule_href=STABILITY_HREF)
    assert agents_table in _read("llms-full.txt")


@pytest.mark.parametrize("rel", INLINE_LISTS)
def test_inline_list_is_the_table(rel: str) -> None:
    assert f"**Exit codes**: {exit_codes.inline_labels()}" in _flat(_read(rel)), rel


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


class Unresolved(Exception):
    pass


_INIT_APPLY_RESULT = (
    "`init` exits with the larger of `manifest_exit` (the literals 0 and 2 in "
    "the same function, which the walk resolves) and `ApplyResult.exit_code` "
    "from `cli/discovery/agent_instructions/apply.py`, a property returning "
    "the largest `exit_contribution` of its targets: 2 for a skipped target, "
    "else 0. Both are table codes."
)
_ROOT_SEAM = (
    "The root error seam forwards the code a command already exited with, "
    "and `_emit_cli_exit_error` returns before emitting unless that code is a "
    "key of `_CLI_ERROR_EXITS`, which is projected from the table "
    "(`test_agent_mode_error_table_is_the_table`). Every code a command can "
    "exit with is a site of this walk."
)
#: Exit-code expressions under ``cli/`` that no static rule resolves, keyed by
#: file, enclosing function and expression, each with where the value comes
#: from and why it is a table code. A new unresolved site fails until it is
#: listed here; a listed site that no longer exists fails as stale.
DYNAMIC_EXIT_SITES: dict[ExitSite, str] = {
    ExitSite("agents_shipgate/cli/_register_init.py", "register.init", "final_exit"): (
        _INIT_APPLY_RESULT
    ),
    ExitSite(
        "agents_shipgate/cli/_register_init.py",
        "register.init",
        "max(manifest_exit, agent_instructions_exit) or None",
    ): _INIT_APPLY_RESULT + " `or None` turns 0 into no code.",
    ExitSite("agents_shipgate/cli/setup_control.py", "_emit", "exit_code"): (
        "An emitter parameter. `init` passes it the same `max(manifest_exit, "
        "agent_instructions_exit)`; see the `register.init` entries."
    ),
    ExitSite("agents_shipgate/cli/setup_control.py", "setup_control_envelope", "exit_code"): (
        "An emitter parameter. `init` passes it the same `max(manifest_exit, "
        "agent_instructions_exit)`; see the `register.init` entries."
    ),
    ExitSite("agents_shipgate/cli/agent_mode.py", "_emit_cli_exit_error", "exit_code"): _ROOT_SEAM,
    ExitSite("agents_shipgate/cli/agent_mode.py", "emit_agent_mode_error_action", "exit_code"): (
        "An emitter parameter. Its callers' `exit_code=` arguments are sites of "
        "their own, apart from the root seam's: " + _ROOT_SEAM
    ),
    ExitSite("agents_shipgate/cli/bootstrap.py", "bootstrap", "step['exit_code']"): (
        "`bootstrap` exits with the return code of the last child step that "
        "failed, `python -P -m agents_shipgate <detect|init|scan|apply-patches>` "
        "(`_run_step`). That child's codes are this walk's other sites; a child "
        "that dies on an uncaught error passes its `1` through, as the table's "
        "closing note says of exit `1`."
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


class _Module:
    _cache: dict[str, _Module] = {}

    def __init__(self, name: str, path: Path) -> None:
        self.name = name
        self.path = path
        self.tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        self.parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(self.tree):
            for child in ast.iter_child_nodes(parent):
                self.parents[child] = parent
        self.functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        self.constants: dict[str, ast.expr] = {}
        self.imports: dict[str, tuple[str, str | None]] = {}
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        for node in self.tree.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                self.functions[node.name] = node
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.constants[target.id] = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.value is not None:
                    self.constants[node.target.id] = node.value
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom):
                source = node.module or ""
                if node.level:
                    base = package.split(".")
                    if node.level > 1:
                        base = base[: -(node.level - 1)]
                    source = ".".join([*base, *([source] if source else [])])
                for alias in node.names:
                    self.imports[alias.asname or alias.name] = (source, alias.name)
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
    """Resolve an exit-code expression to the set of ints it can take."""

    MAX_DEPTH = 24

    def __init__(self) -> None:
        self._active: set[tuple[str, int, str]] = set()

    def resolve(self, expr: ast.expr | None, module: _Module, fn, depth: int = 0) -> set[int]:
        if depth > self.MAX_DEPTH:
            raise Unresolved("too deep")
        if expr is None:
            return {0}
        if isinstance(expr, ast.Constant):
            if expr.value is None:
                return {0}
            if isinstance(expr.value, int) and not isinstance(expr.value, bool):
                return {expr.value}
            raise Unresolved(f"constant {expr.value!r}")
        if isinstance(expr, ast.IfExp):
            return self.resolve(expr.body, module, fn, depth + 1) | self.resolve(
                expr.orelse, module, fn, depth + 1
            )
        if isinstance(expr, ast.BoolOp):
            values: set[int] = set()
            for value in expr.values:
                values |= self.resolve(value, module, fn, depth + 1)
            return values
        if isinstance(expr, ast.Name):
            return self._resolve_name(expr.id, module, fn, depth)
        if isinstance(expr, ast.Call):
            return self._resolve_call(expr, module, fn, depth)
        if isinstance(expr, ast.Attribute):
            return self._resolve_attribute(expr, depth)
        raise Unresolved(type(expr).__name__)

    def _resolve_attribute(self, expr: ast.Attribute, depth: int) -> set[int]:
        """The two exit-code fields the CLI reads back from a model it built.

        ``fail_policy.exit_code`` is what ``build_release_decision`` stored
        from ``exit_code_for_report``, the only place a ``FailPolicy`` is
        built; ``head_exit_code`` is only ever written through a
        ``head_exit_code=`` keyword, and each of those is a site of this walk.
        ``test_exit_code_fields_are_written_where_the_resolver_says`` holds
        both claims.
        """

        if expr.attr == "exit_code" and isinstance(expr.value, ast.Attribute) and (
            expr.value.attr == "fail_policy"
        ):
            policy = _Module.load("agents_shipgate.ci.exit_policy")
            fn = policy.functions["exit_code_for_report"]
            values: set[int] = set()
            for node in _shallow_walk(fn):
                if isinstance(node, ast.Return):
                    values |= self.resolve(node.value, policy, fn, depth + 1)
            return values
        if expr.attr == "head_exit_code":
            return set()
        raise Unresolved(f"attribute {ast.unparse(expr)}")

    def _resolve_name(self, name: str, module: _Module, fn, depth: int) -> set[int]:
        if fn is not None:
            key = (module.name, fn.lineno, f"<local {name}>")
            if key in self._active:
                # ``x = f(x)``: the self-reference adds no value the other
                # bindings of ``x`` do not already contribute.
                return set()
            assigned = [
                node
                for node in _shallow_walk(fn)
                if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.NamedExpr)
                and name in _assigned_names(node)
            ]
            if any(isinstance(node, ast.AugAssign) for node in assigned):
                raise Unresolved(f"{name} is augmented")
            if any(
                isinstance(node, ast.For | ast.AsyncFor | ast.With | ast.AsyncWith | ast.ExceptHandler)
                and name in _bound_by_statement(node)
                for node in _shallow_walk(fn)
            ):
                raise Unresolved(f"{name} is bound by a loop, with or except")
            params = _parameters(fn)
            if assigned or name in params:
                self._active.add(key)
                try:
                    values: set[int] = set()
                    for node in assigned:
                        position = _unpacked_position(node, name)
                        if position is None:
                            values |= self.resolve(node.value, module, fn, depth + 1)
                        else:
                            values |= self._resolve_element(
                                node.value, position, module, fn, depth
                            )
                    if name in params:
                        # A reassigned parameter can still reach the exit
                        # with the value its caller passed.
                        values |= self._resolve_parameter(
                            name, params.index(name), module, fn, depth
                        )
                    return values
                finally:
                    self._active.discard(key)
            outer = module.enclosing_function(fn)
            if outer is not None:
                # A closure reads the name from the function it is defined in.
                return self._resolve_name(name, module, outer, depth + 1)
        if name in module.constants:
            return self.resolve(module.constants[name], module, None, depth + 1)
        if name in module.imports:
            source, attr = module.imports[name]
            if attr is not None:
                imported = importlib.import_module(source)
                value = getattr(imported, attr, None)
                if isinstance(value, int) and not isinstance(value, bool):
                    return {value}
        raise Unresolved(f"name {name}")

    def _resolve_element(self, expr: ast.expr, position: int, module: _Module, fn, depth: int):
        """Element ``position`` of the tuple ``expr`` evaluates to."""

        if isinstance(expr, ast.Tuple):
            return self.resolve(_element(expr, position), module, fn, depth + 1)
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
                values: set[int] = set()
                for entry in [*table.values, *expr.args[1:2]]:
                    values |= self._resolve_element(entry, position, module, None, depth + 1)
                if len(expr.args) < 2:
                    raise Unresolved(f"{func.value.id}.get has no default")
                return values
            target = self._callee(func, module, fn)
            if target is not None:
                callee_module, callee = target
                returns = [node for node in _shallow_walk(callee) if isinstance(node, ast.Return)]
                if not returns:
                    raise Unresolved(f"{callee.name} returns nothing")
                values = set()
                for node in returns:
                    if node.value is None:
                        raise Unresolved(f"{callee.name} returns None")
                    values |= self._resolve_element(
                        node.value, position, callee_module, callee, depth + 1
                    )
                return values
        raise Unresolved(f"element {position} of {type(expr).__name__}")

    def _resolve_parameter(self, name: str, index: int, module: _Module, fn, depth: int):
        key = (module.name, fn.lineno, name)
        if key in self._active:
            return set()
        self._active.add(key)
        try:
            if isinstance(module.parents.get(fn), ast.ClassDef):
                raise Unresolved(f"method parameter {name}")
            calls = _callers(module, fn)
            if not calls:
                raise Unresolved(f"parameter {name} of {fn.name} has no caller")
            values: set[int] = set()
            default = _parameter_default(fn, name)
            for caller_module, call in calls:
                argument = _argument(call, name, index)
                if argument is None:
                    if default is None:
                        raise Unresolved(f"{fn.name} call leaves {name} unresolved")
                    argument = default
                    caller_module, scope = module, None
                else:
                    scope = caller_module.enclosing_function(call)
                values |= self.resolve(argument, caller_module, scope, depth + 1)
            return values
        finally:
            self._active.discard(key)

    def _resolve_call(self, call: ast.Call, module: _Module, fn, depth: int) -> set[int]:
        if isinstance(call.func, ast.Name) and call.func.id in {"max", "min", "int"}:
            values: set[int] = set()
            for argument in call.args:
                values |= self.resolve(argument, module, fn, depth + 1)
            return values
        target = self._callee(call.func, module, fn)
        if target is None:
            raise Unresolved(f"call {ast.unparse(call.func)}")
        callee_module, callee = target
        key = (callee_module.name, callee.lineno, "<return>")
        if key in self._active:
            return set()
        self._active.add(key)
        try:
            values = set()
            returns = [node for node in _shallow_walk(callee) if isinstance(node, ast.Return)]
            if not returns:
                raise Unresolved(f"{callee.name} returns nothing")
            for node in returns:
                values |= self.resolve(node.value, callee_module, callee, depth + 1)
            return values
        finally:
            self._active.discard(key)

    def _callee(self, func: ast.expr, module: _Module, fn=None):
        if isinstance(func, ast.Name):
            scope = fn
            while scope is not None:
                # A function defined inside the caller or one enclosing it.
                for node in _shallow_walk(scope):
                    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and (
                        node.name == func.id
                    ):
                        return module, node
                scope = module.enclosing_function(scope)
            if func.id in module.functions:
                return module, module.functions[func.id]
            if func.id in module.imports:
                source, attr = module.imports[func.id]
                if attr is None:
                    return None
                imported = _Module.load(source)
                if imported is not None and attr in imported.functions:
                    return imported, imported.functions[attr]
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            bound = module.imports.get(func.value.id)
            if bound is not None:
                source, attr = bound
                imported = _Module.load(source if attr is None else f"{source}.{attr}")
                if imported is not None and func.attr in imported.functions:
                    return imported, imported.functions[func.attr]
        return None


def _assigned_names(node: ast.AST) -> set[str]:
    targets = (
        node.targets
        if isinstance(node, ast.Assign)
        else [node.target]
    )
    names = set()
    for target in targets:
        for sub in ast.walk(target):
            if isinstance(sub, ast.Name):
                names.add(sub.id)
    return names


def _cli_modules() -> list[_Module]:
    return [_Module.load(_module_name(path)) for path in sorted(CLI_ROOT.rglob("*.py"))]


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
    """``None`` when ``node`` binds ``name`` directly, else its tuple position."""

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
    raise Unresolved(f"{name} is bound by a pattern the walk does not read")


def _element(expr: ast.Tuple, position: int) -> ast.expr:
    if position >= len(expr.elts) or any(isinstance(elt, ast.Starred) for elt in expr.elts):
        raise Unresolved("tuple shape")
    return expr.elts[position]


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
    if any(isinstance(arg, ast.Starred) for arg in call.args) or any(
        keyword.arg is None for keyword in call.keywords
    ):
        raise Unresolved("star arguments")
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    if index < len(call.args):
        return call.args[index]
    return None


def _exit_call_code(call: ast.Call) -> tuple[bool, ast.expr | None]:
    """Whether ``call`` ends the process, and the expression of its code."""

    func = call.func
    is_exit = (
        (isinstance(func, ast.Name) and func.id in {"SystemExit", "Exit"})
        or (isinstance(func, ast.Attribute) and func.attr == "Exit")
        or (
            isinstance(func, ast.Attribute)
            and func.attr in {"exit", "_exit"}
            and isinstance(func.value, ast.Name)
            and func.value.id in {"sys", "os", "ctx"}
        )
    )
    if not is_exit:
        return False, None
    for keyword in call.keywords:
        if keyword.arg == "code":
            return True, keyword.value
    return True, call.args[0] if call.args else None


def _cli_exit_sites():
    """(site, resolved codes or the reason it is unresolved), for every site."""

    resolver = _Resolver()
    for path in sorted(CLI_ROOT.rglob("*.py")):
        module = _Module.load(_module_name(path))
        assert module is not None, path
        for node in ast.walk(module.tree):
            if not isinstance(node, ast.Call):
                continue
            is_exit, expression = _exit_call_code(node)
            expressions = [expression] if is_exit else []
            # ``exit_code=`` and ``head_exit_code=``: a code reported in an
            # agent-mode line or recorded for the process to exit with.
            expressions += [
                kw.value
                for kw in node.keywords
                if kw.arg is not None and (kw.arg == "exit_code" or kw.arg.endswith("_exit_code"))
            ]
            if not is_exit and not expressions:
                continue
            fn = module.enclosing_function(node)
            for expr in expressions:
                site = ExitSite(
                    path=path.relative_to(SRC_ROOT).as_posix(),
                    scope=module.qualname(node),
                    expression=ast.unparse(expr) if expr is not None else "",
                )
                try:
                    yield site, resolver.resolve(expr, module, fn), None
                except Unresolved as exc:
                    yield site, None, str(exc)


def test_every_exit_code_the_cli_raises_is_in_the_table() -> None:
    table = exit_codes.contract_codes()
    raised: set[int] = set()
    outside: list[str] = []
    unresolved: dict[ExitSite, str] = {}
    for site, codes, reason in _cli_exit_sites():
        if codes is None:
            unresolved[site] = reason
            continue
        raised |= codes
        for code in sorted(codes - table):
            outside.append(f"{site.path} {site.scope}: {site.expression} -> {code}")
    assert not outside, "exit codes outside schemas/exit_codes.py:\n" + "\n".join(outside)
    new = {site: reason for site, reason in unresolved.items() if site not in DYNAMIC_EXIT_SITES}
    assert not new, (
        "exit-code expressions no rule resolves; resolve them or list them in "
        "DYNAMIC_EXIT_SITES with where the value comes from:\n"
        + "\n".join(f"{site}: {reason}" for site, reason in sorted(new.items(), key=str))
    )
    stale = set(DYNAMIC_EXIT_SITES) - set(unresolved)
    assert not stale, f"DYNAMIC_EXIT_SITES lists sites that resolve or are gone: {stale}"
    assert raised == table, (
        f"the table lists codes no CLI site raises: {sorted(table - raised)}"
    )


def test_exit_code_fields_are_written_where_the_resolver_says() -> None:
    """The two claims ``_Resolver._resolve_attribute`` rests on.

    A ``FailPolicy`` is built only by ``build_release_decision``, from
    ``exit_code_for_report``; ``head_exit_code`` is written only through a
    ``head_exit_code=`` keyword under ``cli/``, never by attribute assignment.
    """

    fail_policy_builders = []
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
            if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    assert not (
                        isinstance(target, ast.Attribute)
                        and target.attr in {"head_exit_code", "fail_policy"}
                    ), (rel, ast.unparse(target))
    assert fail_policy_builders == [("agents_shipgate/ci/release_decision.py", ["exit_code=exit_code"])]
    decision_source = _flat(_read("src/agents_shipgate/ci/release_decision.py"))
    assert "exit_code = exit_code_for_report(" in decision_source
    assert head_writers and all(rel.startswith("agents_shipgate/cli/") for rel in head_writers)


def test_every_named_exit_constant_is_in_the_table() -> None:
    """A module-level ``*EXIT*`` integer anywhere in the package is a code too."""

    found: dict[str, int] = {}
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            targets = (
                node.targets
                if isinstance(node, ast.Assign)
                else [node.target]
                if isinstance(node, ast.AnnAssign)
                else []
            )
            value = getattr(node, "value", None)
            for target in targets:
                if (
                    isinstance(target, ast.Name)
                    and "EXIT" in target.id.upper()
                    and isinstance(value, ast.Constant)
                    and isinstance(value.value, int)
                    and not isinstance(value.value, bool)
                ):
                    found[f"{path.relative_to(SRC_ROOT).as_posix()}:{target.id}"] = value.value
    assert found, "the walk found no exit constants at all"
    assert {name for name, code in found.items() if code not in exit_codes.contract_codes()} == set()
    assert "agents_shipgate/cli/_register_baseline.py:BASELINE_INTEGRITY_EXIT_CODE" in found


def test_the_resolver_sees_through_the_forms_the_cli_uses() -> None:
    """The walk is only as good as its resolver: pin each form it must read."""

    source = '''
import typer
LIMIT_EXIT_CODE = 6

def _code(flag):
    if flag:
        return 20
    return 0

def _exit(exc, exit_code):
    return typer.Exit(exit_code)

def command(flag, kind):
    code = 2 if kind else 3
    raise _exit(None, 4)
    raise typer.Exit(LIMIT_EXIT_CODE)
    raise typer.Exit(max(code, _code(flag)))
    raise SystemExit(code)
    raise typer.Exit()
'''
    path = CLI_ROOT / "_resolver_probe.py"
    module = _Module.__new__(_Module)
    module.name = "agents_shipgate.cli._resolver_probe"
    module.path = path
    module.tree = ast.parse(source)
    module.parents = {
        child: parent for parent in ast.walk(module.tree) for child in ast.iter_child_nodes(parent)
    }
    module.functions = {
        node.name: node for node in module.tree.body if isinstance(node, ast.FunctionDef)
    }
    module.constants = {"LIMIT_EXIT_CODE": ast.Constant(6)}
    module.imports = {}
    resolver = _Resolver()
    resolved = []
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Call):
            is_exit, expr = _exit_call_code(node)
            if is_exit:
                resolved.append(resolver.resolve(expr, module, module.enclosing_function(node)))
    assert sorted(map(sorted, resolved)) == sorted(
        map(sorted, [{4}, {6}, {0, 2, 3, 20}, {2, 3}, {0}])
    )
    with pytest.raises(Unresolved):
        resolver.resolve(ast.parse("step['exit_code']", mode="eval").body, module, None)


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
