#!/usr/bin/env python3
"""Hold every function to the complexity limits, except those a committed baseline lists (#495).

The defect class this exists for is two branches of one long function
disagreeing about the same fact. In #424 two branches of ``_assess_effect``
(613 lines) disagreed about what a reviewed risk tag is; in #436
``_verifier_headline`` reached the function that names the blocking cause from
only two of its branches; in #460 one route into a dimension excluded
declaration sources and its sibling did not. People found each by reading
carefully, and nothing stopped the functions from growing that large.

Two ruff rules measure it, at the limits ``pyproject.toml`` records:

- ``C901``, McCabe cyclomatic complexity, against
  ``[tool.ruff.lint.mccabe] max-complexity``;
- ``PLR0915``, statements in one function, against
  ``[tool.ruff.lint.pylint] max-statements``.

Plain ``ruff check .`` does not select them. Ruff can exempt a function that is
over a limit today only with a ``# noqa`` comment on its line, and hundreds of
those would touch nearly every module an open pull request edits. This script
runs the two rules instead and compares what they report with
``scripts/lint_baseline.json``: one entry per function and rule it is over the
limit of, keyed by its file, its qualified name as ``__qualname__`` spells it
and the rule, never by line number, with the measured value. A second definition with the same
qualified name in a file, such as a property's setter, is keyed ``name[2]``.

    python scripts/check_lint_baseline.py           # compare: exit 0, 1 or 2
    python scripts/check_lint_baseline.py --update  # rewrite the baseline

The comparison is exact in both directions, like the ratchets in
``tests/test_import_layers.py``. A function over a limit with no entry fails
(``new``), and so does an entry whose function now measures more (``grew``):
#495's own evidence is long functions growing longer. An entry whose
function measures less (``shrank``), or is under the limit, renamed or deleted
(``gone``), fails too until it is recorded, so the recorded value is always
the current one and growing back to the old size is caught as growth.
``--update`` rewrites the whole file from the tree in one command, whichever
the direction, and its diff is what review reads: an added or raised entry
needs a reason in the pull request.

For every file git tracks that ruff would select, the baseline is the only
exemption. Those are ``*.py``, ``*.pyi`` and ``*.ipynb`` files, plus the root's
``include`` and ``extend-include`` patterns.

- Ruff runs with ``--isolated``, so it reads no configuration file. A nested
  ``ruff.toml`` or ``pyproject.toml``, an ``exclude``, a ``lint.exclude`` or a
  ``per-file-ignores`` exempts nothing.
- This script passes ruff what it needs from the root ``pyproject.toml``: the
  two limits, ``target-version``, and ``include`` and ``extend-include``, both
  passed as ``extend-include``, so the selection can only widen. A root
  ``extend`` names a configuration file this script does not read, so it is
  refused.
- With ``--ignore-noqa``, a ``# noqa`` comment exempts nothing either.
- Ruff still skips files that an ignore file hides (a ``.gitignore``
  entry for a file added anyway, or a ``.ignore``) and files in its default
  exclusions. So the check reads ``git ls-files`` and refuses when ruff did not
  lint a tracked file it would select. It refuses where the listing cannot
  vouch for the tree: when the root is not the top of a git work tree, when
  ``git ls-files`` fails, and when git tracks nothing there. For a copy made
  with ``git archive``, ``git init -q && git add -A`` makes one.
- Untracked files are not held to this: CI checks a commit, and an untracked
  file is not in one. For the same reason a listed file that is no longer
  tracked reads as ``gone``.

Exit ``2`` means no comparison was made, and is never a pass:
- ruff did not run, failed, or printed output this script cannot read;
- ruff could not read a file (``E902``);
- ruff is not the version the baseline was measured with (``C901`` counts can
  change between ruff versions);
- ruff reported something this script cannot attribute to one function
  definition;
- ruff left a tracked file unlinted, or git cannot list the tracked files.

``tests/test_lint_baseline.py`` runs the comparison in the test suite.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import tokenize
import tomllib
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

#: Relative to the root being checked.
BASELINE_NAME = "scripts/lint_baseline.json"
LOCK_NAME = "constraints/dev.txt"

RULES = ("C901", "PLR0915")

#: The ruff this script runs; ``python -m ruff`` of the interpreter running it.
RUFF: tuple[str, ...] = (sys.executable, "-m", "ruff")

UPDATE_COMMAND = "python scripts/check_lint_baseline.py --update"
INSTALL_COMMAND = "python -m pip install --require-hashes --requirement constraints/dev.txt"

REMEDY = (
    "A function over a limit is how this repository's recurring defect starts: two "
    "branches of one long function disagreeing (#424, #436, #460). Prefer splitting "
    f"it. Otherwise run `{UPDATE_COMMAND}` and commit {BASELINE_NAME}; an added or "
    "raised entry needs a sentence in the pull request saying why the function could "
    "not be split, and a removed or lowered one needs nothing. See CONTRIBUTING.md, "
    "Complexity ratchet."
)

#: When every difference only lowers or removes an entry.
TIGHTENING_REMEDY = (
    f"Each of these only tightens the baseline. Run `{UPDATE_COMMAND}` and commit "
    f"{BASELINE_NAME}; nothing more is needed."
)

#: When ``pyproject.toml`` moved a limit.
MOVED_LIMITS_REMEDY = (
    f"The baseline must be measured at the limits in force. Run `{UPDATE_COMMAND}`, "
    f"commit {BASELINE_NAME}, and say in the pull request why the limit moved."
)

_COMMENT = (
    "Functions over the C901 and PLR0915 limits in pyproject.toml, keyed by path, "
    "qualified name and rule, with the value ruff measured. Written by "
    f"`{UPDATE_COMMAND}`, never by hand; see the script's docstring (#495)."
)

#: The two rules, and ``E902``, which ruff reports for a file it cannot read: a
#: file it skipped would otherwise read as a file with no function over a limit.
_SELECT = (*RULES, "E902")

_MESSAGES = {
    "C901": re.compile(r"`(?P<name>[^`]+)` is too complex \((?P<value>\d+) > (?P<limit>\d+)\)"),
    "PLR0915": re.compile(r"Too many statements \((?P<value>\d+) > (?P<limit>\d+)\)"),
}
_MEASURES = {"C901": "complexity", "PLR0915": "statements"}
#: ``ruff 0.17.4``, or a development build's ``ruff 0.17.4+12 (abc123 2026-11-01)``.
_VERSION = re.compile(r"ruff (\d+\.\d+\.\d+\S*)(?: \([^)]*\))?")
_LOCK_PIN = re.compile(r"^ruff==([^\s\\;]+)", re.MULTILINE)
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_TIMEOUT_SECONDS = 300


class RatchetError(Exception):
    """The comparison could not be made. Never a pass."""


@dataclass(frozen=True, order=True)
class Key:
    """One function over one rule's limit. No line number, on purpose."""

    path: str  # relative to the root, with forward slashes
    function: str  # qualified name; a repeated one is suffixed [2], [3], ...
    rule: str

    def __str__(self) -> str:
        return f"{self.path}::{self.function} {self.rule}"


@dataclass(frozen=True)
class Limits:
    max_complexity: int
    max_statements: int

    def of(self, rule: str) -> int:
        return self.max_complexity if rule == "C901" else self.max_statements

    def __str__(self) -> str:
        return f"max-complexity {self.max_complexity}, max-statements {self.max_statements}"


@dataclass(frozen=True)
class Baseline:
    ruff_version: str
    limits: Limits
    entries: Mapping[Key, int]


@dataclass(frozen=True)
class Difference:
    kind: str  # "new", "grew", "shrank" or "gone"
    key: Key
    recorded: int | None
    measured: int | None

    def describe(self, limits: Limits) -> str:
        measure = _MEASURES[self.key.rule]
        limit = limits.of(self.key.rule)
        if self.kind == "new":
            return f"new: {self.key}: {measure} {self.measured}, over the limit of {limit}"
        if self.kind == "gone":
            return (
                f"gone: {self.key}: recorded at {self.recorded}; the function is now "
                f"within the limit of {limit}, renamed or deleted"
            )
        return f"{self.kind}: {self.key}: {measure} {self.recorded} -> {self.measured}"


@dataclass(frozen=True)
class Comparison:
    limits: Limits
    #: ``(recorded, configured)`` when ``pyproject.toml`` moved a limit.
    moved_limits: tuple[Limits, Limits] | None
    differences: tuple[Difference, ...]

    @property
    def ok(self) -> bool:
        return self.moved_limits is None and not self.differences

    def report(self) -> list[str]:
        if self.moved_limits is not None:
            recorded, configured = self.moved_limits
            return [f"pyproject.toml sets {configured}; the baseline was measured at {recorded}"]
        return [difference.describe(self.limits) for difference in self.differences]

    def remedy(self) -> str:
        """What to do about a failed comparison."""

        if self.moved_limits is not None:
            return MOVED_LIMITS_REMEDY
        if all(difference.kind in {"shrank", "gone"} for difference in self.differences):
            return TIGHTENING_REMEDY
        return REMEDY


# --- configuration ----------------------------------------------------------------


def _ruff_table(root: Path) -> dict:
    """``[tool.ruff]`` of ``root/pyproject.toml``."""

    path = root / "pyproject.toml"
    try:
        document = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise RatchetError(f"cannot read {path}: {exc}") from exc
    return _table(_table(document, "tool"), "ruff")


def read_limits(root: Path) -> Limits:
    """The two limits ``root/pyproject.toml`` records."""

    path = root / "pyproject.toml"
    lint = _table(_ruff_table(root), "lint")
    values = []
    for table, option in (("mccabe", "max-complexity"), ("pylint", "max-statements")):
        value = _table(lint, table).get(option)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise RatchetError(
                f"{path} records no positive integer [tool.ruff.lint.{table}] {option}"
            )
        values.append(value)
    return Limits(*values)


def _table(document: object, name: str) -> dict:
    value = document.get(name, {}) if isinstance(document, dict) else None
    return value if isinstance(value, dict) else {}


#: Ruff's default Python file types. Its default documentation and configuration
#: files do not contain Python functions.
DEFAULT_INCLUDE = ("*.py", "*.pyi", "*.ipynb")


def include_patterns(root: Path) -> list[str]:
    """The root's ``include`` and ``extend-include``, which the check adds to ruff's.

    ``include`` replaces ruff's default selection in ``ruff check .``; adding it
    instead only widens what the check reads. ``extend`` would pull settings
    from another file, which this script does not read, so it is refused.
    """

    ruff = _ruff_table(root)
    path = root / "pyproject.toml"
    if "extend" in ruff:
        raise RatchetError(
            f"{path}: [tool.ruff] extend names another configuration file, which this "
            "check does not read; keep the ruff configuration in pyproject.toml"
        )
    patterns: list[str] = []
    for option in ("include", "extend-include"):
        value = ruff.get(option, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise RatchetError(f"{path}: [tool.ruff] {option} is not a list of strings")
        patterns += [item for item in value if item not in patterns]
    return patterns


def ruff_check_args(
    root: Path, limits: Limits, *, mirror_prefix: Path | None = None
) -> list[str]:
    """``ruff check`` reading no configuration file, given what the root records.

    ``--isolated`` keeps every ruff configuration out, nested ones included, so
    the limits are passed explicitly, with the root's ``target-version`` (which
    decides what parses) and its ``include`` and ``extend-include`` (which add
    files, such as the repository launcher). Nothing that removes a file or a
    rule is passed.
    """

    ruff = _ruff_table(root)
    args = [
        "check",
        "--isolated",
        "--no-cache",
        "--config",
        f"lint.mccabe.max-complexity = {limits.max_complexity}",
        "--config",
        f"lint.pylint.max-statements = {limits.max_statements}",
    ]
    target = ruff.get("target-version")
    if target is not None:
        if not isinstance(target, str) or not re.fullmatch(r"py3\d+", target):
            raise RatchetError(
                f"{root / 'pyproject.toml'}: [tool.ruff] target-version is {target!r}"
            )
        args += ["--target-version", target]
    include = include_patterns(root)
    if mirror_prefix is not None:
        include = [_mirrored_pattern(pattern, mirror_prefix) for pattern in include]
    if include:
        args += ["--config", f"extend-include = {json.dumps(include, ensure_ascii=False)}"]
    return args


def _mirrored_pattern(pattern: str, prefix: Path) -> str:
    """Move an absolute include glob into the filename-only mirror."""
    path = Path(pattern)
    if not path.is_absolute():
        return pattern
    # The temporary directory can itself contain characters with glob meaning.
    literal_prefix = re.sub(r"[*?\[\]{}]", r"[\g<0>]", prefix.as_posix())
    return f"{literal_prefix}/{path.relative_to(path.anchor).as_posix()}"


def locked_ruff_version(root: Path) -> str:
    """The ruff ``root/constraints/dev.txt`` pins."""

    path = root / LOCK_NAME
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise RatchetError(f"cannot read {path}: {exc}") from exc
    pins = _LOCK_PIN.findall(text)
    if len(pins) != 1:
        raise RatchetError(f"{path} pins ruff {len(pins)} times; expected exactly once")
    return pins[0]


# --- ruff -------------------------------------------------------------------------


def _run(
    argv: Sequence[str], root: Path, env: Mapping[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            list(argv),
            cwd=root,
            env=None if env is None else dict(env),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            timeout=_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RatchetError(f"could not run {' '.join(argv)}: {exc}") from exc


def _tail(text: str) -> str:
    text = text.strip()
    return text[-2000:] if text else "(nothing on stderr)"


def ruff_version(ruff: Sequence[str], root: Path) -> str:
    proc = _run([*ruff, "--version"], root)
    match = _VERSION.fullmatch(proc.stdout.strip())
    if proc.returncode != 0 or match is None:
        raise RatchetError(
            f"`{' '.join(ruff)} --version` exited {proc.returncode} and printed "
            f"{proc.stdout.strip()!r}, not a ruff version: {_tail(proc.stderr)}. "
            f"Install the locked toolchain: {INSTALL_COMMAND}"
        )
    return match.group(1)


def run_ruff(ruff: Sequence[str], root: Path, limits: Limits) -> list[dict]:
    """Ruff's JSON diagnostics for the two rules, over every file it lints under ``root``."""

    argv = [
        *ruff,
        *ruff_check_args(root, limits),
        "--ignore-noqa",
        "--select",
        ",".join(_SELECT),
        "--output-format",
        "json",
        "--exit-zero",
        ".",
    ]
    proc = _run(argv, root)
    if proc.returncode != 0:
        raise RatchetError(f"ruff exited {proc.returncode}: {_tail(proc.stderr)}")
    try:
        diagnostics = json.loads(proc.stdout)
    except ValueError as exc:
        raise RatchetError(
            f"ruff printed output that is not JSON ({exc}): {proc.stdout[:200]!r}"
        ) from exc
    if not isinstance(diagnostics, list) or not all(isinstance(item, dict) for item in diagnostics):
        raise RatchetError(
            f"ruff printed JSON that is not a list of diagnostics: {proc.stdout[:200]!r}"
        )
    return diagnostics


def linted_files(ruff: Sequence[str], root: Path, limits: Limits) -> set[str]:
    """The files under ``root`` that the same ``ruff check`` lints, relative and POSIX."""

    return _ruff_file_list([*ruff, *ruff_check_args(root, limits)], root)


def _ruff_file_list(argv: Sequence[str], root: Path) -> set[str]:
    proc = _run([*argv, "--show-files", "."], root)
    if proc.returncode != 0:
        raise RatchetError(f"ruff --show-files exited {proc.returncode}: {_tail(proc.stderr)}")
    resolved_root = root.resolve()
    return {_relative(name, resolved_root) for name in proc.stdout.split("\n") if name}


def _relative(filename: str, resolved_root: Path) -> str:
    """``filename``, which ruff printed absolute, relative to the root.

    Ruff runs in the resolved root and prints paths under it, so a file's own
    path is not resolved and a linked file keeps its name. Resolving it is the
    fallback, for a platform that spells the same directory two ways.
    """

    for candidate in (Path(filename), Path(os.path.realpath(filename))):
        try:
            return candidate.relative_to(resolved_root).as_posix()
        except ValueError:
            continue
    raise RatchetError(f"ruff reported a file outside {resolved_root}: {filename}")


def _tracked_files(root: Path) -> set[str]:
    """List Git index paths, refusing a listing that cannot vouch for the tree."""
    # An inherited GIT_DIR (from a hook or an alias) would point git elsewhere.
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    workaround = "For a copy made with `git archive`, run `git init -q && git add -A` in it first."
    probe = _run(["git", "rev-parse", "--show-toplevel"], root, env)
    if probe.returncode != 0:
        raise RatchetError(
            f"{root} is not in a git work tree ({_tail(probe.stderr)}). The check reads "
            "`git ls-files` to know that ruff linted every tracked source file, so it "
            f"runs only in a checkout. {workaround}"
        )
    toplevel = Path(probe.stdout.rstrip("\n")).resolve()
    if toplevel != root.resolve():
        raise RatchetError(
            f"{root} is not the top of its git work tree, {toplevel}, so `git ls-files` "
            f"would not list the files the check must see. {workaround}"
        )
    listing = _run(["git", "ls-files", "-z"], root, env)
    if listing.returncode != 0:
        raise RatchetError(f"git ls-files exited {listing.returncode}: {_tail(listing.stderr)}")
    tracked = {_literal_git_path(path) for path in listing.stdout.split("\0") if path}
    if not tracked:
        raise RatchetError(f"git tracks no file under {root}. {workaround}")
    return tracked


def _literal_git_path(name: str) -> str:
    """Require a path that Ruff can report unambiguously on one UTF-8 line."""
    if (
        Path(name).anchor
        or ".." in Path(name).parts
        or "\n" in name
        or "\r" in name
        or any("\udc80" <= char <= "\udcff" for char in name)
    ):
        raise RatchetError(f"cannot compare Ruff's file listing with Git path {name!r}")
    return name


def _existing_source(path: Path) -> bool:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    return stat.S_ISREG(mode) or stat.S_ISLNK(mode)


def _entry_spelling(parent: Path, name: str, names_by_dir: dict[Path, set[str]]) -> str:
    """Read the spelling Ruff sees when Git and the filesystem disagree."""
    if parent not in names_by_dir:
        names_by_dir[parent] = set(os.listdir(parent))
    names = names_by_dir[parent]
    if name in names:
        return name
    expected = (parent / name).lstat()
    # Normalization-equivalent names can be distinct files. Confirm that
    # the observed spelling identifies the same entry.
    key = unicodedata.normalize("NFC", name)
    matches = [
        actual for actual in names
        if unicodedata.normalize("NFC", actual) == key
        and os.path.samestat(expected, (parent / actual).lstat())
    ]
    if len(matches) != 1:
        raise RatchetError(f"cannot establish the filesystem spelling of {str(parent / name)!r}")
    return matches[0]


def _source_spelling(root: Path, relative: str, names_by_dir: dict[Path, set[str]]) -> Path:
    path = root
    for name in Path(relative).parts:
        path /= _entry_spelling(path, name, names_by_dir)
    return path.relative_to(root)


def _selected_missing_files(
    ruff: Sequence[str], root: Path, limits: Limits, tracked: set[str], linted: set[str]
) -> set[str]:
    """Let Ruff select names missed in the checkout, with exclusions disabled."""
    try:
        with tempfile.TemporaryDirectory(prefix="shipgate-lint-") as directory:
            prefix = Path(directory).resolve()
            # Keep the checkout's absolute path under the temporary prefix so
            # both absolute and project-relative include globs still apply.
            mirror = prefix / root.relative_to(root.anchor)
            mirror.mkdir(parents=True)
            names_by_dir: dict[Path, set[str]] = {}
            for relative in sorted(tracked - linted):
                if not _existing_source(root / relative):
                    continue
                spelling = _source_spelling(root, relative, names_by_dir)
                if spelling.as_posix() in linted:
                    continue
                placeholder = mirror / spelling
                placeholder.parent.mkdir(parents=True, exist_ok=True)
                placeholder.touch(exist_ok=False)
            return _ruff_file_list(
                [
                    *ruff,
                    *ruff_check_args(root, limits, mirror_prefix=prefix),
                    "--no-respect-gitignore",
                    "--config",
                    "exclude = []",
                    "--config",
                    f"include = {json.dumps(DEFAULT_INCLUDE)}",
                ],
                mirror,
            )
    except OSError as exc:
        raise RatchetError(f"cannot enumerate tracked filenames with Ruff: {exc}") from exc


# --- attributing a diagnostic to a function ---------------------------------------


def function_index(source: bytes) -> dict[tuple[int, int], tuple[str, str]]:
    """``(row, column)`` of each function's name -> ``(key name, name)``.

    Rows and columns are 1-based, as ruff reports a function's location: the
    position of its name. The key name is the qualified name, ``outer``,
    ``Class.method`` or ``outer.<locals>.inner``, with ``[2]``, ``[3]``, ...
    appended to a repeated one in source order. ``@overload`` stubs are
    numbered apart, as ``name[overload 1]``, ``name[overload 2]``, ..., so
    adding or removing a stub does not rename the implementation.
    """

    try:
        tree = ast.parse(source)
        names = _def_names(source)
    # A source too deeply nested for the parser raises RecursionError, or
    # MemoryError ("Parser stack overflowed"), rather than SyntaxError.
    except (SyntaxError, ValueError, RecursionError, MemoryError, tokenize.TokenError) as exc:
        raise RatchetError(f"cannot parse: {exc!r}") from exc
    functions = sorted(_functions(tree))
    if [function[3] for function in functions] != [name for *_, name in names]:
        raise RatchetError("its function definitions and its `def` tokens do not line up")
    seen: Counter[tuple[str, bool]] = Counter()
    index: dict[tuple[int, int], tuple[str, str]] = {}
    for (_, _, qualname, name, overload), (row, column, _) in zip(functions, names, strict=True):
        seen[qualname, overload] += 1
        count = seen[qualname, overload]
        if overload:
            key_name = f"{qualname}[overload {count}]"
        else:
            key_name = qualname if count == 1 else f"{qualname}[{count}]"
        index[(row, column + 1)] = (key_name, name)
    return index


def _functions(tree: ast.AST) -> list[tuple[int, int, str, str, bool]]:
    """``(line, column, qualified name, name, is an overload stub)`` per definition."""

    functions: list[tuple[int, int, str, str, bool]] = []
    pending: list[tuple[ast.AST, str, bool]] = [(tree, "", False)]
    while pending:
        node, scope, in_function = pending.pop()
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, (*_FUNCTIONS, ast.ClassDef)):
                pending.append((child, scope, in_function))
                continue
            if in_function:
                qualname = f"{scope}.<locals>.{child.name}"
            else:
                qualname = f"{scope}.{child.name}" if scope else child.name
            is_function = isinstance(child, _FUNCTIONS)
            if is_function:
                overload = any(_is_overload(item) for item in child.decorator_list)
                functions.append((child.lineno, child.col_offset, qualname, child.name, overload))
            pending.append((child, qualname, is_function))
    return functions


def _is_overload(decorator: ast.expr) -> bool:
    """``@overload``, ``@typing.overload`` or ``@typing_extensions.overload``."""

    if isinstance(decorator, ast.Name):
        return decorator.id == "overload"
    return isinstance(decorator, ast.Attribute) and decorator.attr == "overload"


def _def_names(source: bytes) -> list[tuple[int, int, str]]:
    """The name token after each ``def`` keyword: ``(row, 0-based column, name)``."""

    names: list[tuple[int, int, str]] = []
    after_def = False
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        if token.type != tokenize.NAME:
            continue
        if after_def:
            names.append((*token.start, token.string))
            after_def = False
        elif token.string == "def":
            after_def = True
    return names


@dataclass(frozen=True)
class _Reported:
    """One diagnostic, read and checked against the limits."""

    rule: str
    filename: str
    row: int
    column: int
    name: str | None  # C901 names the function; PLR0915 does not
    value: int


def _read_diagnostic(diagnostic: Mapping[str, object], limits: Limits) -> _Reported:
    code, filename, message = (diagnostic.get(f) for f in ("code", "filename", "message"))
    location = diagnostic.get("location")
    where = f"{filename}: {message}"
    if code == "E902":
        raise RatchetError(
            f"ruff could not read a file (E902), so it measured nothing in it: {where}"
        )
    if code not in RULES:
        raise RatchetError(
            f"ruff reported {code or 'an error'} rather than {' or '.join(RULES)} at {where}"
        )
    if diagnostic.get("cell") is not None:
        raise RatchetError(
            f"ruff reported a notebook cell, which this script cannot attribute, at {where}"
        )
    if not (isinstance(filename, str) and isinstance(message, str) and isinstance(location, dict)):
        raise RatchetError(
            f"ruff printed a diagnostic without a file, message and location: {diagnostic!r}"
        )
    row, column = location.get("row"), location.get("column")
    if not (isinstance(row, int) and isinstance(column, int)):
        raise RatchetError(f"ruff printed a diagnostic without a row and column: {diagnostic!r}")
    match = _MESSAGES[code].fullmatch(message)
    if match is None:
        raise RatchetError(f"ruff's {code} message is not in the form this script reads: {where}")
    if int(match["limit"]) != limits.of(code):
        raise RatchetError(
            f"ruff measured {code} against {match['limit']}, but pyproject.toml records "
            f"{limits.of(code)}, at {where}"
        )
    name = match["name"] if code == "C901" else None
    return _Reported(code, filename, row, column, name, int(match["value"]))


def _index_file(path: Path, relative: str) -> dict[tuple[int, int], tuple[str, str]]:
    try:
        source = path.read_bytes()
    except OSError as exc:
        raise RatchetError(f"cannot read {relative}: {exc}") from exc
    try:
        return function_index(source)
    except RatchetError as exc:
        raise RatchetError(f"{relative}: {exc}") from exc


def measure(
    root: Path, diagnostics: Sequence[Mapping[str, object]], limits: Limits
) -> dict[Key, int]:
    """Each reported function's key and measured value, or a refusal."""

    resolved_root = root.resolve()
    indexes: dict[str, dict[tuple[int, int], tuple[str, str]]] = {}
    measured: dict[Key, int] = {}
    for diagnostic in diagnostics:
        reported = _read_diagnostic(diagnostic, limits)
        relative = _relative(reported.filename, resolved_root)
        if relative not in indexes:
            indexes[relative] = _index_file(resolved_root / relative, relative)
        found = indexes[relative].get((reported.row, reported.column))
        if found is None or reported.name not in (None, found[1]):
            raise RatchetError(
                f"{relative}:{reported.row}:{reported.column}: ruff reported {reported.rule} "
                "where this script finds no function definition of that name"
            )
        key = Key(relative, found[0], reported.rule)
        if key in measured:
            raise RatchetError(f"ruff reported {key} twice")
        measured[key] = reported.value
    return measured


# --- the baseline -----------------------------------------------------------------


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError(
            f"duplicate JSON keys: {sorted(k for k, n in Counter(keys).items() if n > 1)}"
        )
    return dict(pairs)


_TOP_FIELDS = {"comment", "ruff_version", "max_complexity", "max_statements", "entries"}
_ENTRY_FIELDS = {"path", "function", "rule", "value"}


def _positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def load_baseline(path: Path) -> Baseline:
    try:
        document = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except FileNotFoundError as exc:
        raise RatchetError(f"{path} does not exist; write it with `{UPDATE_COMMAND}`") from exc
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise RatchetError(f"cannot read {path}: {exc}") from exc
    if not isinstance(document, dict) or set(document) != _TOP_FIELDS:
        raise RatchetError(f"{path} does not hold exactly the fields {sorted(_TOP_FIELDS)}")
    version = document["ruff_version"]
    if not isinstance(version, str) or not version:
        raise RatchetError(f"{path}: ruff_version is not a version")
    if not _positive_int(document["max_complexity"]) or not _positive_int(
        document["max_statements"]
    ):
        raise RatchetError(f"{path}: max_complexity and max_statements must be positive integers")
    rows = document["entries"]
    if not isinstance(rows, list):
        raise RatchetError(f"{path}: entries is not a list")
    entries: dict[Key, int] = {}
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != _ENTRY_FIELDS
            or not all(isinstance(row[field], str) and row[field] for field in ("path", "function"))
            or row["rule"] not in RULES
            or not _positive_int(row["value"])
        ):
            raise RatchetError(f"{path}: not an entry of {sorted(_ENTRY_FIELDS)}: {row!r}")
        key = Key(row["path"], row["function"], row["rule"])
        if key in entries:
            raise RatchetError(f"{path}: {key} is listed twice")
        entries[key] = row["value"]
    return Baseline(
        version, Limits(document["max_complexity"], document["max_statements"]), entries
    )


def render_baseline(baseline: Baseline) -> str:
    """The file ``--update`` writes: one entry per line, sorted, so a diff is per function."""

    rows = [
        json.dumps(
            {"path": key.path, "function": key.function, "rule": key.rule, "value": value},
            ensure_ascii=False,
        )
        for key, value in sorted(baseline.entries.items())
    ]
    lines = [
        "{",
        f'  "comment": {json.dumps(_COMMENT)},',
        f'  "ruff_version": {json.dumps(baseline.ruff_version)},',
        f'  "max_complexity": {baseline.limits.max_complexity},',
        f'  "max_statements": {baseline.limits.max_statements},',
        '  "entries": [',
        *(f"    {row}," for row in rows[:-1]),
        *(f"    {row}" for row in rows[-1:]),
        "  ]",
        "}",
    ]
    return "\n".join(lines) + "\n"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


# --- comparing and updating -------------------------------------------------------


def compare(recorded: Mapping[Key, int], measured: Mapping[Key, int]) -> tuple[Difference, ...]:
    differences = []
    for key in sorted(recorded.keys() | measured.keys()):
        before, after = recorded.get(key), measured.get(key)
        if before == after:
            continue
        if before is None:
            kind = "new"
        elif after is None:
            kind = "gone"
        else:
            kind = "grew" if after > before else "shrank"
        differences.append(Difference(kind, key, before, after))
    return tuple(differences)


def _refuse_unlinted_files(ruff: Sequence[str], root: Path, limits: Limits) -> None:
    """Refuse when ruff did not lint a tracked source file.

    Ruff skips a file that an ignore file hides (a ``.gitignore`` entry for a
    file added anyway, or a ``.ignore``) or that sits in one of its default
    exclusions, and so does ``ruff check .``. Its functions would go
    unmeasured: a new one over a limit would pass, and a listed one would read
    as ``gone``, which only tightens. What git tracks is what CI checks out, so
    a listed file that is no longer tracked is gone in CI too, and is read so.
    """

    tracked = _tracked_files(root)
    linted = linted_files(ruff, root, limits)
    missing = sorted(_selected_missing_files(ruff, root, limits, tracked, linted))
    if missing:
        shown = ", ".join(missing[:10]) + (f" and {len(missing) - 10} more" if missing[10:] else "")
        raise RatchetError(
            f"ruff did not lint {shown}, which git tracks, so its functions would go "
            "unmeasured. An ignore file (a .gitignore entry for a file added anyway, or a "
            ".ignore) or one of ruff's default exclusions hides it. Remove that entry or move "
            "the file; a file not meant to be checked should not be tracked."
        )


def compare_tree(root: Path, baseline_path: Path, ruff: Sequence[str] | None = None) -> Comparison:
    """Compare the tree under ``root`` with the baseline at ``baseline_path``."""

    ruff = RUFF if ruff is None else ruff
    root = root.resolve()
    baseline = load_baseline(baseline_path)
    limits = read_limits(root)
    version = ruff_version(ruff, root)
    if version != baseline.ruff_version:
        raise RatchetError(
            f"the baseline was measured with ruff {baseline.ruff_version}, and "
            f"`{' '.join(ruff)}` is ruff {version}. C901 and PLR0915 counts can change "
            "between ruff versions, so the comparison would not mean anything. Install the "
            f"locked toolchain ({INSTALL_COMMAND}); if the lock moved, run `{UPDATE_COMMAND}` "
            "with it."
        )
    if limits != baseline.limits:
        return Comparison(limits, (baseline.limits, limits), ())
    measured = measure(root, run_ruff(ruff, root, limits), limits)
    _refuse_unlinted_files(ruff, root, limits)
    return Comparison(limits, None, compare(baseline.entries, measured))


def update_tree(
    root: Path, baseline_path: Path, ruff: Sequence[str] | None = None
) -> tuple[Baseline, tuple[Difference, ...] | None]:
    """Rewrite the baseline from the tree; returns it and what changed, when that is known.

    Refuses unless the ruff running is the one ``constraints/dev.txt`` pins, so
    the file is never measured with a ruff CI does not run.
    """

    ruff = RUFF if ruff is None else ruff
    root = root.resolve()
    version = ruff_version(ruff, root)
    locked = locked_ruff_version(root)
    if version != locked:
        raise RatchetError(
            f"{LOCK_NAME} pins ruff {locked}, and `{' '.join(ruff)}` is ruff {version}; the "
            f"baseline must be measured with the locked ruff. Install it: {INSTALL_COMMAND}"
        )
    limits = read_limits(root)
    measured = measure(root, run_ruff(ruff, root, limits), limits)
    try:
        previous: Baseline | None = load_baseline(baseline_path)
    except RatchetError:
        previous = None
    _refuse_unlinted_files(ruff, root, limits)
    baseline = Baseline(version, limits, measured)
    _write(baseline_path, render_baseline(baseline))
    if previous is None or previous.limits != limits:
        return baseline, None
    return baseline, compare(previous.entries, measured)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Compare C901 and PLR0915 over the tree with scripts/lint_baseline.json (#495). "
            "Exit 0: they match; 1: they differ; 2: no comparison could be made."
        )
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="rewrite the baseline from the tree, with the ruff constraints/dev.txt pins",
    )
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    baseline_path = root / BASELINE_NAME
    try:
        if args.update:
            baseline, changes = update_tree(root, baseline_path)
            print(f"wrote {BASELINE_NAME}: {len(baseline.entries)} entries at {baseline.limits}")
            for change in changes or ():
                print(f"  {change.describe(baseline.limits)}")
            if changes is None:
                print("  (no comparable previous baseline; review the whole file)")
            return 0
        comparison = compare_tree(root, baseline_path)
    except RatchetError as exc:
        print(f"check_lint_baseline: no comparison was made: {exc}", file=sys.stderr)
        return 2
    if comparison.ok:
        print(f"OK: every function over {comparison.limits} is in {BASELINE_NAME}, as measured.")
        return 0
    for line in comparison.report():
        print(line)
    print(comparison.remedy())
    return 1


if __name__ == "__main__":
    sys.exit(main())
