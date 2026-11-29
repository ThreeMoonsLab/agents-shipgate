"""The complexity ratchet (#495): ``scripts/check_lint_baseline.py``.

The first tests hold this repository to its committed baseline. The rest
plant small trees, with low limits and the ruff this suite runs, and check
the rules the script's docstring states: a new function over a limit fails,
a listed one that grows fails, a listed one that shrinks or goes fails until
one ``--update`` records it, keys do not move with lines, and anything the
script cannot read is a refusal rather than a pass.
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

import pytest

from scripts import check_lint_baseline as ratchet

REPO_ROOT = Path(__file__).resolve().parent.parent
RUFF = (sys.executable, "-m", "ruff")

#: Low limits, so the planted functions stay short.
LIMITS = ratchet.Limits(max_complexity=3, max_statements=6)

#: Complexity 4, three statements.
BRANCHY = """\
def branchy(a, b, c):
    if a:
        if b:
            if c:
                return 1
    return 0
"""

#: Complexity 1; nine statements as ruff counts them (it leaves out the `return`).
LONG = "def long(x):\n" + "".join(f"    x{i} = x\n" for i in range(9)) + "    return x\n"


# --- this repository --------------------------------------------------------------


def test_every_function_over_a_limit_is_in_the_baseline_as_measured() -> None:
    comparison = ratchet.compare_tree(REPO_ROOT, REPO_ROOT / ratchet.BASELINE_NAME, RUFF)
    assert comparison.ok, "\n".join([*comparison.report(), comparison.remedy()])


def test_the_baseline_is_measured_with_the_locked_ruff() -> None:
    baseline = ratchet.load_baseline(REPO_ROOT / ratchet.BASELINE_NAME)
    locked = ratchet.locked_ruff_version(REPO_ROOT)
    assert baseline.ruff_version == locked, (
        f"{ratchet.LOCK_NAME} pins ruff {locked}, and {ratchet.BASELINE_NAME} was measured "
        f"with ruff {baseline.ruff_version}. After moving ruff in the lock, install it "
        f"({ratchet.INSTALL_COMMAND}) and run `{ratchet.UPDATE_COMMAND}`."
    )
    assert baseline.limits == ratchet.read_limits(REPO_ROOT)


def test_the_baseline_file_is_in_the_form_update_writes() -> None:
    path = REPO_ROOT / ratchet.BASELINE_NAME
    assert path.read_text(encoding="utf-8") == ratchet.render_baseline(ratchet.load_baseline(path))


# --- planted trees ----------------------------------------------------------------


def _pyproject(limits: ratchet.Limits, extra: str = "", *, ruff: str = "", lint: str = "") -> str:
    """A root ``pyproject.toml``: ``ruff`` and ``lint`` go in those tables, ``extra`` at the end."""

    return (
        f'[tool.ruff]\ntarget-version = "py312"\n{ruff}\n'
        f'[tool.ruff.lint]\nselect = ["F"]\n{lint}\n'
        f"[tool.ruff.lint.mccabe]\nmax-complexity = {limits.max_complexity}\n\n"
        f"[tool.ruff.lint.pylint]\nmax-statements = {limits.max_statements}\n" + extra
    )


@pytest.fixture(scope="module")
def ruff_version() -> str:
    return ratchet.ruff_version(RUFF, REPO_ROOT)


@pytest.fixture
def root(tmp_path: Path, ruff_version: str) -> Path:
    (tmp_path / "pyproject.toml").write_text(_pyproject(LIMITS))
    (tmp_path / "constraints").mkdir()
    (tmp_path / "constraints" / "dev.txt").write_text(
        f"ruff=={ruff_version} \\\n    --hash=sha256:{'0' * 64}\n"
    )
    return tmp_path


def _plant(root: Path, files: dict[str, str]) -> None:
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text))


def _update(root: Path) -> ratchet.Baseline:
    baseline, _ = ratchet.update_tree(root, root / ratchet.BASELINE_NAME, RUFF)
    return baseline


def _compare(root: Path) -> ratchet.Comparison:
    return ratchet.compare_tree(root, root / ratchet.BASELINE_NAME, RUFF)


def _differences(root: Path) -> list[tuple[str, str, str, int | None, int | None]]:
    return [
        (d.kind, d.key.function, d.key.rule, d.recorded, d.measured)
        for d in _compare(root).differences
    ]


def _entries(root: Path) -> dict[tuple[str, str, str], int]:
    baseline = ratchet.load_baseline(root / ratchet.BASELINE_NAME)
    return {(k.path, k.function, k.rule): v for k, v in baseline.entries.items()}


def _main(root: Path, *args: str) -> int:
    return ratchet.main(["--root", str(root), *args])


def test_a_tree_that_matches_its_baseline_passes(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _plant(root, {"pkg/a.py": BRANCHY + "\n\n" + LONG})
    _update(root)
    assert _entries(root) == {
        ("pkg/a.py", "branchy", "C901"): 4,
        ("pkg/a.py", "long", "PLR0915"): 9,
    }
    assert _compare(root).ok
    assert _main(root) == 0
    assert "OK:" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (BRANCHY, ("new", "branchy", "C901", None, 4)),
        (LONG, ("new", "long", "PLR0915", None, 9)),
    ],
)
def test_a_new_function_over_a_limit_fails(
    root: Path, source: str, expected: tuple, capsys: pytest.CaptureFixture[str]
) -> None:
    """The negative control: a deliberately over-complex or over-long function."""

    _plant(root, {"pkg/a.py": "def small():\n    return 1\n"})
    _update(root)
    assert _entries(root) == {}
    _plant(root, {"pkg/b.py": source})
    assert _differences(root) == [expected]
    assert _main(root) == 1
    out = capsys.readouterr().out
    assert f"new: pkg/b.py::{expected[1]} {expected[2]}" in out
    assert ratchet.REMEDY in out


def test_deleting_a_listed_function_needs_one_update(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _plant(root, {"pkg/a.py": BRANCHY + "\n\n" + LONG, "pkg/b.py": BRANCHY})
    _update(root)
    before = _entries(root)
    _plant(root, {"pkg/a.py": LONG})
    assert _differences(root) == [("gone", "branchy", "C901", 4, None)]
    assert _main(root) == 1
    assert ratchet.TIGHTENING_REMEDY in capsys.readouterr().out
    assert _main(root, "--update") == 0
    assert _compare(root).ok
    assert _entries(root) == {
        k: v for k, v in before.items() if k != ("pkg/a.py", "branchy", "C901")
    }


def test_a_listed_function_that_grows_fails(root: Path) -> None:
    _plant(root, {"pkg/a.py": BRANCHY})
    _update(root)
    _plant(root, {"pkg/a.py": BRANCHY.replace("return 1", "if a:\n                    return 1")})
    assert _differences(root) == [("grew", "branchy", "C901", 4, 5)]
    assert _compare(root).remedy() == ratchet.REMEDY
    _update(root)
    assert _entries(root) == {("pkg/a.py", "branchy", "C901"): 5}
    assert _compare(root).ok


def test_a_listed_function_that_shrinks_fails_until_it_is_recorded(root: Path) -> None:
    deeper = BRANCHY.replace("return 1", "if a:\n                    return 1")
    _plant(root, {"pkg/a.py": deeper})
    _update(root)
    _plant(root, {"pkg/a.py": BRANCHY})
    assert _differences(root) == [("shrank", "branchy", "C901", 5, 4)]
    assert _compare(root).remedy() == ratchet.TIGHTENING_REMEDY
    _update(root)
    assert _compare(root).ok


def test_a_listed_function_brought_under_the_limit_is_gone(root: Path) -> None:
    _plant(root, {"pkg/a.py": BRANCHY})
    _update(root)
    _plant(root, {"pkg/a.py": "def branchy(a, b, c):\n    return a and b and c\n"})
    assert _differences(root) == [("gone", "branchy", "C901", 4, None)]


def test_keys_do_not_move_with_lines(root: Path) -> None:
    _plant(root, {"pkg/a.py": BRANCHY + "\n\n" + LONG})
    _update(root)
    above = "import os\n\n# a comment\n\n\ndef small():\n    return os.sep\n\n\n" + "\n" * 40
    _plant(root, {"pkg/a.py": above + BRANCHY + "\n\n" + "\n" * 7 + LONG})
    assert _compare(root).ok


def test_a_rename_is_a_gone_key_and_a_new_one(root: Path) -> None:
    _plant(root, {"pkg/a.py": BRANCHY})
    _update(root)
    _plant(root, {"pkg/a.py": BRANCHY.replace("def branchy", "def renamed")})
    assert _differences(root) == [
        ("gone", "branchy", "C901", 4, None),
        ("new", "renamed", "C901", None, 4),
    ]
    # The new key needs the reviewer's note, so this is not only a tightening.
    assert _compare(root).remedy() == ratchet.REMEDY


NESTED = """\
def outer(a, b, c):
    def inner(a, b, c):
        if a:
            if b:
                if c:
                    return 1
        return 0

    return inner


class Reader:
    async def read(self, a, b, c):
        if a:
            if b:
                if c:
                    return 1
        return 0

    @property
    def value(self):
        if self.a:
            if self.b:
                if self.c:
                    return 1
        return 0

    @value.setter
    def value(self, v):
        if v:
            if self.b:
                if self.c:
                    self.v = 1


def build():
    class Local:
        def method(self, a, b, c):
            if a:
                if b:
                    if c:
                        return 1
            return 0

    return Local


def \\
        continued(a, b, c):
    if a:
        if b:
            if c:
                return 1
    return 0


def café(a, b, c):
    if a:
        if b:
            if c:
                return 1
    return 0
"""


def test_nested_functions_methods_and_async_functions_have_distinct_keys(root: Path) -> None:
    _plant(root, {"pkg/a.py": NESTED})
    _update(root)
    assert sorted(function for (_, function, rule) in _entries(root) if rule == "C901") == [
        "Reader.read",
        "Reader.value",
        "Reader.value[2]",
        "build",
        "build.<locals>.Local.method",
        "café",
        "continued",
        "outer",
        "outer.<locals>.inner",
    ]
    # Growing the setter is the setter's change, not the getter's.
    _plant(
        root,
        {"pkg/a.py": NESTED.replace("self.v = 1", "if v:\n                        self.v = 1")},
    )
    assert _differences(root) == [("grew", "Reader.value[2]", "C901", 4, 5)]


OVERLOAD_STUB = """\
@overload
def branchy(a: {kind}, b, c) -> {kind}: ...


"""


@pytest.mark.parametrize("stubs_after", [0, 1, 3])
def test_overload_stubs_do_not_rename_the_implementation(root: Path, stubs_after: int) -> None:
    def source(stubs: int) -> str:
        kinds = ["int", "str", "bytes", "float"][:stubs]
        header = "from typing import overload\n\n\n"
        return header + "".join(OVERLOAD_STUB.format(kind=kind) for kind in kinds) + BRANCHY

    _plant(root, {"pkg/a.py": source(2)})
    _update(root)
    assert _entries(root) == {("pkg/a.py", "branchy", "C901"): 4}
    _plant(root, {"pkg/a.py": source(stubs_after)})
    assert _compare(root).ok


def test_an_overload_stub_ruff_reports_has_its_own_key(root: Path) -> None:
    (root / "pyproject.toml").write_text(_pyproject(ratchet.Limits(1, 6)))
    stub = (
        "from typing import overload\n\n\n@overload\ndef f(a):\n    if a:\n        return 1\n\n\n"
    )
    _plant(root, {"pkg/a.py": stub + "def f(a):\n    if a:\n        return 1\n    return 0\n"})
    _update(root)
    assert sorted(function for (_, function, _) in _entries(root)) == ["f", "f[overload 1]"]


#: Ruff configuration that would exempt ``pkg/b.py``, or every function under
#: ``pkg/``, if the check read it: per case, files to add and the root's
#: ``[tool.ruff]`` and ``[tool.ruff.lint]`` additions.
EXEMPTING_CONFIGURATIONS = {
    "nested ruff.toml raising the limits": (
        {
            "pkg/ruff.toml": 'extend = "../pyproject.toml"\n'
            "[lint.mccabe]\nmax-complexity = 250\n[lint.pylint]\nmax-statements = 500\n"
        },
        "",
        "",
    ),
    "nested ruff.toml lint.exclude": (
        {"pkg/ruff.toml": 'extend = "../pyproject.toml"\n[lint]\nexclude = ["b.py"]\n'},
        "",
        "",
    ),
    "nested ruff.toml exclude": (
        {"pkg/ruff.toml": 'extend = "../pyproject.toml"\nexclude = ["b.py"]\n'},
        "",
        "",
    ),
    "nested pyproject.toml at ruff's default limits": (
        {"pkg/pyproject.toml": "[tool.ruff]\nline-length = 100\n"},
        "",
        "",
    ),
    "root lint.exclude": ({}, "", 'exclude = ["pkg/b.py"]\n'),
    "root extend-exclude": ({}, 'extend-exclude = ["pkg/b.py"]\n', ""),
}


@pytest.mark.parametrize("case", sorted(EXEMPTING_CONFIGURATIONS))
def test_no_ruff_configuration_exempts_a_function(root: Path, case: str) -> None:
    files, ruff_extra, lint_extra = EXEMPTING_CONFIGURATIONS[case]
    _plant(root, {"pkg/a.py": BRANCHY})
    _update(root)
    (root / "pyproject.toml").write_text(_pyproject(LIMITS, ruff=ruff_extra, lint=lint_extra))
    _plant(root, {**files, "pkg/b.py": BRANCHY.replace("def branchy", "def other")})
    # The listed function is still measured, and the new one is still new.
    assert _differences(root) == [("new", "other", "C901", None, 4)]


def test_a_noqa_comment_or_a_per_file_ignore_does_not_exempt_a_function(root: Path) -> None:
    (root / "pyproject.toml").write_text(
        _pyproject(
            LIMITS, '\n[tool.ruff.lint.per-file-ignores]\n"pkg/b.py" = ["C901", "PLR0915"]\n'
        )
    )
    _plant(root, {"pkg/a.py": "def small():\n    return 1\n"})
    _update(root)
    _plant(
        root,
        {
            "pkg/a.py": BRANCHY.replace(
                "def branchy(a, b, c):", "def branchy(a, b, c):  # noqa: C901"
            ),
            "pkg/b.py": LONG,
        },
    )
    assert _differences(root) == [
        ("new", "branchy", "C901", None, 4),
        ("new", "long", "PLR0915", None, 9),
    ]


def test_moving_a_limit_is_reported_until_the_baseline_is_rewritten(root: Path) -> None:
    _plant(root, {"pkg/a.py": BRANCHY})
    _update(root)
    (root / "pyproject.toml").write_text(_pyproject(ratchet.Limits(4, 6)))
    comparison = _compare(root)
    assert not comparison.ok
    assert comparison.moved_limits == (LIMITS, ratchet.Limits(4, 6))
    assert "max-complexity 4" in comparison.report()[0]
    assert comparison.remedy() == ratchet.MOVED_LIMITS_REMEDY
    _update(root)
    assert _compare(root).ok
    assert _entries(root) == {}


def test_update_rewrites_the_file_whole_and_reports_the_change(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _plant(root, {"pkg/a.py": BRANCHY})
    assert _main(root, "--update") == 0
    assert "no comparable previous baseline" in capsys.readouterr().out
    _plant(root, {"pkg/a.py": BRANCHY + "\n\n" + LONG})
    assert _main(root, "--update") == 0
    assert "new: pkg/a.py::long PLR0915" in capsys.readouterr().out
    text = (root / ratchet.BASELINE_NAME).read_text(encoding="utf-8")
    assert text == ratchet.render_baseline(ratchet.load_baseline(root / ratchet.BASELINE_NAME))
    assert text.count("\n    {") == 2  # one entry per line


# --- refusals: no comparison is never a pass --------------------------------------


def test_a_ruff_other_than_the_baseline_s_is_refused(root: Path) -> None:
    _plant(root, {"pkg/a.py": BRANCHY})
    _update(root)
    path = root / ratchet.BASELINE_NAME
    document = json.loads(path.read_text(encoding="utf-8"))
    document["ruff_version"] = "0.0.1"
    path.write_text(json.dumps(document))
    with pytest.raises(ratchet.RatchetError, match="measured with ruff 0.0.1"):
        _compare(root)
    assert _main(root) == 2


def test_update_refuses_a_ruff_other_than_the_locked_one(root: Path) -> None:
    (root / "constraints" / "dev.txt").write_text("ruff==0.0.1 \\\n    --hash=sha256:00\n")
    _plant(root, {"pkg/a.py": BRANCHY})
    with pytest.raises(ratchet.RatchetError, match="pins ruff 0.0.1"):
        _update(root)
    assert not (root / ratchet.BASELINE_NAME).exists()
    assert _main(root, "--update") == 2


@pytest.mark.parametrize(
    "content",
    [
        b'# -*- coding: latin-1 -*-\nx = "\xe9"\n',
        b'x = "\xff"\n',
    ],
)
def test_a_file_ruff_cannot_read_is_refused(root: Path, content: bytes) -> None:
    """Ruff skips such a file with a warning and reports nothing in it, unless E902 is selected."""

    _plant(root, {"pkg/a.py": "def small():\n    return 1\n"})
    _update(root)
    (root / "pkg" / "b.py").write_bytes(content + BRANCHY.encode())
    with pytest.raises(ratchet.RatchetError, match=r"could not read a file \(E902\)"):
        _compare(root)
    assert _main(root) == 2
    assert _main(root, "--update") == 2


def test_a_listed_file_an_ignore_file_hides_is_refused(root: Path) -> None:
    _plant(root, {"pkg/a.py": BRANCHY, "pkg/b.py": BRANCHY})
    _update(root)
    before = (root / ratchet.BASELINE_NAME).read_text(encoding="utf-8")
    (root / ".ignore").write_text("pkg/a.py\n")
    with pytest.raises(ratchet.RatchetError, match="no longer lints pkg/a.py"):
        _compare(root)
    with pytest.raises(ratchet.RatchetError, match="no longer lints pkg/a.py"):
        _update(root)
    assert (root / ratchet.BASELINE_NAME).read_text(encoding="utf-8") == before
    assert _main(root) == 2
    # A deleted file is gone, and that only tightens.
    (root / "pkg" / "a.py").unlink()
    assert _differences(root) == [("gone", "branchy", "C901", 4, None)]


def test_a_file_ruff_cannot_parse_is_refused(root: Path) -> None:
    _plant(root, {"pkg/a.py": "def small():\n    return 1\n"})
    _update(root)
    _plant(root, {"pkg/b.py": "def broken(:\n    pass\n"})
    with pytest.raises(ratchet.RatchetError, match="invalid-syntax"):
        _compare(root)


def test_a_missing_baseline_is_refused(root: Path) -> None:
    with pytest.raises(ratchet.RatchetError, match="does not exist"):
        _compare(root)
    assert _main(root) == 2


FAKE_RUFF = """\
import sys
from pathlib import Path

version, output, status = sys.argv[1:4]
if sys.argv[4:] == ["--version"]:
    print(version)
    sys.exit(0)
sys.stdout.write(Path(output).read_text())
sys.stderr.write("fake ruff stderr\\n")
sys.exit(int(status))
"""


def _diagnostic(root: Path, **overrides: object) -> dict:
    diagnostic = {
        "cell": None,
        "code": "C901",
        "filename": str(root / "pkg" / "a.py"),
        "location": {"row": 1, "column": 5},
        "message": f"`branchy` is too complex (4 > {LIMITS.max_complexity})",
    }
    diagnostic.update(overrides)
    return diagnostic


@pytest.mark.parametrize(
    ("version", "output", "status", "refusal"),
    [
        ("ruff {v}", "[]", 2, "ruff exited 2: fake ruff stderr"),
        ("ruff {v}", "", 0, "not JSON"),
        ("ruff {v}", "warning: something\n[]", 0, "not JSON"),
        ("ruff {v}", "{}", 0, "not a list of diagnostics"),
        ("ruff {v}", "[1]", 0, "not a list of diagnostics"),
        ("ruff {v}", [{"code": "invalid-syntax"}], 0, "reported invalid-syntax"),
        ("ruff {v}", [{"code": None}], 0, "reported an error"),
        ("ruff {v}", [{"message": "`branchy` is very complex"}], 0, "not in the form"),
        ("ruff {v}", [{"message": "`branchy` is too complex (4 > 9)"}], 0, "against 9"),
        ("ruff {v}", [{"location": {"row": 2, "column": 5}}], 0, "no function definition"),
        ("ruff {v}", [{"message": "`other` is too complex (4 > 3)"}], 0, "no function definition"),
        ("ruff {v}", [{"filename": "/elsewhere/a.py"}], 0, "outside"),
        ("ruff {v}", [{"cell": 1}], 0, "notebook"),
        ("ruff {v}", [{"location": None}], 0, "without a file"),
        ("ruff {v}", [{}, {}], 0, "twice"),
        ("not ruff", "[]", 0, "not a ruff version"),
    ],
)
def test_output_the_script_cannot_read_is_refused(
    root: Path,
    ruff_version: str,
    monkeypatch: pytest.MonkeyPatch,
    version: str,
    output: str | list,
    status: int,
    refusal: str,
) -> None:
    _plant(root, {"pkg/a.py": BRANCHY})
    _update(root)
    if isinstance(output, list):
        output = json.dumps([_diagnostic(root, **overrides) for overrides in output])
    fake = root / "fake_ruff.py"
    fake.write_text(FAKE_RUFF)
    (root / "output.txt").write_text(output)
    fake_ruff = (
        sys.executable,
        str(fake),
        version.format(v=ruff_version),
        str(root / "output.txt"),
        str(status),
    )
    with pytest.raises(ratchet.RatchetError, match=refusal):
        ratchet.compare_tree(root, root / ratchet.BASELINE_NAME, fake_ruff)
    monkeypatch.setattr(ratchet, "RUFF", fake_ruff)
    assert _main(root) == 2
    assert _main(root, "--update") == 2


def test_a_ruff_that_cannot_be_started_is_refused(root: Path) -> None:
    with pytest.raises(ratchet.RatchetError, match="could not run"):
        ratchet.ruff_version((str(root / "no-such-ruff"),), root)


@pytest.mark.parametrize(
    ("printed", "version"),
    [("ruff 0.17.4", "0.17.4"), ("ruff 0.17.4+3 (abc123 2026-11-01)", "0.17.4+3")],
)
def test_the_ruff_version_is_read_from_a_release_or_a_development_build(
    root: Path, printed: str, version: str
) -> None:
    fake = root / "fake_ruff.py"
    fake.write_text(FAKE_RUFF)
    (root / "output.txt").write_text("[]")
    fake_ruff = (sys.executable, str(fake), printed, str(root / "output.txt"), "0")
    assert ratchet.ruff_version(fake_ruff, root) == version


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("entries"),
        lambda d: d.update(extra=1),
        lambda d: d.update(max_complexity=True),
        lambda d: d["entries"].append(dict(d["entries"][0])),
        lambda d: d["entries"][0].update(value=0),
        lambda d: d["entries"][0].update(rule="E501"),
        lambda d: d["entries"][0].pop("function"),
    ],
)
def test_a_malformed_baseline_is_refused(root: Path, mutate) -> None:
    _plant(root, {"pkg/a.py": BRANCHY})
    _update(root)
    path = root / ratchet.BASELINE_NAME
    document = json.loads(path.read_text(encoding="utf-8"))
    mutate(document)
    path.write_text(json.dumps(document))
    with pytest.raises(ratchet.RatchetError):
        ratchet.load_baseline(path)


def test_a_baseline_with_a_repeated_json_key_is_refused(root: Path) -> None:
    path = root / "baseline.json"
    path.write_text('{"ruff_version": "1", "ruff_version": "2"}')
    with pytest.raises(ratchet.RatchetError, match="duplicate JSON keys"):
        ratchet.load_baseline(path)
