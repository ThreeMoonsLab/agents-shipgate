"""Schema round-trip tests (M4 · trust hardening).

Every committed schema under ``docs/`` (``manifest-v0.1.json``,
``checks.json``, the current-minor ``report-schema.v0.*.json``,
the current-minor ``packet-schema.v0.*.json``, and
``verifier-schema.v0.1.json``, ``verify-run-schema.v1.json``,
``agent-handoff-schema.v2.json``, ``codex-boundary-result-schema.v1.json``,
and ``agent-result-schema.v1.json``)
MUST match what
``scripts/generate_schemas.py`` produces from the live Pydantic models.

These tests call the generator's builder functions directly, so an edit that
forgets to regenerate fails locally with a clear diff. The advisory comparison
tests also validate real CLI responses against the advertised schema files.

If a test here fails, run::

    python scripts/generate_schemas.py
    git add docs/ && git commit

That is the same remediation surfaced by
``scripts/generate_schemas.py --check`` in CI.
"""

from __future__ import annotations

import difflib
import importlib.util
import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from test_application_diff import SDK, commit, run
from test_application_diff import repo as repo
from typer.testing import CliRunner

from agents_shipgate.cli.main import app

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATOR_PATH = REPO_ROOT / "scripts" / "generate_schemas.py"


def _load_generator():
    """Import scripts/generate_schemas.py without adding scripts/ to sys.path.

    importlib.util keeps the module local to this test file. The
    generator's top-level ``sys.path.insert(0, str(SRC))`` then makes
    ``agents_shipgate`` importable from a source checkout, the same as
    when the script runs standalone.
    """
    spec = importlib.util.spec_from_file_location(
        "agents_shipgate_schema_generator", GENERATOR_PATH
    )
    assert spec is not None and spec.loader is not None, (
        f"could not load {GENERATOR_PATH}"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def generator():
    return _load_generator()


def _assert_match(target: Path, generated_content: str) -> None:
    assert target.exists(), (
        f"{target.relative_to(REPO_ROOT)} is missing. "
        "Run `python scripts/generate_schemas.py` to create it."
    )
    committed = target.read_text(encoding="utf-8")
    if committed == generated_content:
        return
    diff = "".join(
        difflib.unified_diff(
            committed.splitlines(keepends=True),
            generated_content.splitlines(keepends=True),
            fromfile=f"{target.relative_to(REPO_ROOT)} (committed)",
            tofile=f"{target.relative_to(REPO_ROOT)} (generated)",
            n=2,
        )
    )
    pytest.fail(
        f"{target.relative_to(REPO_ROOT)} drifted from the live Pydantic "
        f"model. Run `python scripts/generate_schemas.py` and commit "
        f"the result.\n\n{diff}"
    )


def test_manifest_schema_matches_committed_file(generator):
    target, content = generator.build_manifest_schema()
    _assert_match(target, content)


def test_report_schema_matches_committed_file(generator):
    target, content = generator.build_report_schema()
    _assert_match(target, content)


def test_packet_schema_matches_committed_file(generator):
    target, content = generator.build_packet_schema()
    _assert_match(target, content)


def test_verifier_schema_matches_committed_file(generator):
    target, content = generator.build_verifier_schema()
    _assert_match(target, content)


def test_agent_result_schema_matches_committed_file(generator):
    target, content = generator.build_agent_result_schema()
    _assert_match(target, content)


def test_agent_boundary_result_schema_matches_committed_file(generator):
    target, content = generator.build_agent_boundary_result_schema()
    _assert_match(target, content)


def test_verify_run_schema_matches_committed_file(generator):
    target, content = generator.build_verify_run_schema()
    _assert_match(target, content)


def test_agent_handoff_schema_matches_committed_file(generator):
    target, content = generator.build_agent_handoff_schema()
    _assert_match(target, content)


def test_capability_payload_schema_matches_committed_file(generator):
    target, content = generator.build_capability_payload_schema()
    _assert_match(target, content)


@pytest.fixture(scope="module")
def diff_validators(generator):
    """Use the files and versions advertised by the installed CLI."""

    result = CliRunner().invoke(app, ["contract", "--json"])
    assert result.exit_code == 0, result.output
    contract = json.loads(result.output)
    validators = {}
    for family, builder in (
        ("capability_diff", generator.build_capability_diff_schema),
        ("application_comparison", generator.build_application_comparison_schema),
    ):
        target, content = builder()
        _assert_match(target, content)
        path = contract[f"{family}_schema_path"]
        assert REPO_ROOT / path == target
        schema = json.loads(target.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        assert schema["$id"].endswith(f"/main/{path}")
        key = f"{family}_schema_version"
        assert schema["properties"][key]["const"] == contract[key]
        validators[family] = Draft202012Validator(schema)
    return validators


def _host_diff(repo, base, *args):
    result = CliRunner().invoke(
        app, ["diff", "--workspace", str(repo), "--base", base, "--json", *args]
    )
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def test_host_diff_schema_covers_both_targets_and_unread_inputs(repo, diff_validators):
    validator = diff_validators["capability_diff"]
    path = ".claude/settings.json"
    broken = commit(repo, {path: "{bad json"})
    base = commit(repo, {path: '{"permissions":{"allow":["Read(**)"]}}'})
    head = commit(repo, {path: '{"permissions":{"allow":["Bash(*)"]}}'})
    committed = _host_diff(repo, base, "--head", head)
    working = _host_diff(repo, base)
    unread = _host_diff(repo, broken)
    assert committed["head_commit"] == head and "head_commit" not in working
    assert committed["rows"] == working["rows"] and working["rows"]
    assert unread["comparison_status"] == "incomparable"
    for payload in (committed, working, unread):
        validator.validate(payload)
    assert not validator.is_valid({**working, "head_ref": head})
    assert not validator.is_valid({**unread, "rows": committed["rows"]})
    assert not validator.is_valid({**working, "static_analysis_only": False})
    del committed["rows"][0]["expands"]
    assert not validator.is_valid(committed)


def test_application_schema_distinguishes_observed_and_candidate_changes(repo, diff_validators):
    validator = diff_validators["application_comparison"]
    broken = commit(repo, {"agent.py": "from agents import Agent\nAgent(\n"})
    base = commit(repo, {"agent.py": SDK.replace("TOOLS", "[lookup]")})
    head = commit(repo, {"agent.py": SDK.replace("TOOLS", "[lookup, execute]")})
    candidate = run(repo, broken, base)
    observed = run(repo, base, head, "--scope", ".")
    assert candidate["rows"][0]["change"] == "not_established"
    assert observed["rows"][0]["change"] == "added"
    validator.validate(candidate)
    validator.validate(observed)
    assert not validator.is_valid({**observed, "application_comparison_schema_version": "0.4"})
    assert not validator.is_valid({**observed, "release_decision": {"decision": "passed"}})
    row = observed["rows"][0]
    assert not validator.is_valid({**observed, "rows": [{**row, "before": row["after"]}]})
    del row["caveats"]
    assert not validator.is_valid(observed)
    candidate["rows"][0]["uncertainty"] = {}
    assert not validator.is_valid(candidate)


def test_application_schema_covers_zero_and_multiple_derived_scopes(repo, diff_validators):
    validator = diff_validators["application_comparison"]
    paths = ("first/agent.py", "second/agent.py")
    base = commit(repo, {path: SDK.replace("TOOLS", "[lookup]") for path in paths})
    docs = commit(repo, {"README.md": "No Python changes"})
    head = commit(repo, {path: SDK.replace("TOOLS", "[execute]") for path in paths})
    empty = run(repo, base, docs)
    multi = run(repo, docs, head)
    assert empty["comparison_status"] == "not_established"
    assert len(multi["comparisons"]) == 2
    validator.validate(empty)
    validator.validate(multi)
    del multi["comparisons"][0]["base"]["tree"]
    assert not validator.is_valid(multi)


def test_diff_schemas_only_accept_a_notice_for_the_other_mode(repo, diff_validators):
    base = commit(repo, {"agent.py": SDK.replace("TOOLS", "[lookup]")})
    head = commit(
        repo,
        {
            "agent.py": SDK.replace("TOOLS", "[lookup, execute]"),
            ".claude/settings.json": '{"permissions":{"allow":["Bash(*)"]}}',
        },
    )
    application = run(repo, base, head)
    host = _host_diff(repo, base, "--head", head)
    (repo / "agent.py").write_text(SDK.replace("TOOLS", "[execute]"), encoding="utf-8")
    dirty = _host_diff(repo, base)
    assert dirty["other_surface"]["command"] is None
    diff_validators["capability_diff"].validate(dirty)
    for family, doc, other in (
        ("application_comparison", application, host),
        ("capability_diff", host, application),
    ):
        validator = diff_validators[family]
        validator.validate(doc)
        assert not validator.is_valid({**doc, "other_surface": other["other_surface"]})


def test_capability_payload_examples_match_committed_files(generator):
    """The worked examples are generated from a shipped sample, not written.

    A hand-written example is a claim about the format that nothing checks; the
    #425 pattern is to generate it and gate it on drift.
    """

    for builder in (
        generator.build_capability_payload_state_example,
        generator.build_capability_payload_delta_example,
    ):
        target, content = builder()
        _assert_match(target, content)


def test_checks_catalog_matches_committed_file(generator):
    target, content = generator.build_checks_catalog()
    _assert_match(target, content)


def test_schema_index_links_the_generated_schema_versions_and_guides(generator):
    outputs = [(name, builder()) for name, builder in generator.BUILDERS]
    target, content = generator.build_schema_index(outputs)
    _assert_match(target, content)

    expected = {
        path.name
        for name, (path, _text) in outputs
        if name == "manifest" or generator.is_schema_document(path.name)
    }
    current_files = re.findall(r"\[`v[0-9.]+`\]\(([^)]+)\)", content)
    assert set(current_files) == expected
    assert len(current_files) == len(expected)
    for link in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", content):
        assert (target.parent / link).is_file(), link


def test_check_mode_passes_on_current_repo(generator, capsys):
    """End-to-end: `generate_schemas.py --check` exits 0 when artifacts match.

    Catches regressions in the --check wiring itself (e.g., a future
    refactor that bypasses one of the four builders).
    """
    exit_code = generator.main(["--check"])
    assert exit_code == 0, (
        "generate_schemas.py --check exited non-zero — at least one "
        "schema file drifted. Run `python scripts/generate_schemas.py` "
        "and commit."
    )


def test_check_mode_reports_drift(generator, tmp_path, monkeypatch, capsys):
    """Negative control: a synthetic drift must trigger exit 1 with a diff.

    Asserts the failure path is wired correctly so check-mode never
    silently passes on a real drift. Redirects DOCS to a temp tree so
    one stale file plus three missing files exercise both drift shapes
    (mismatch + missing).
    """
    monkeypatch.setattr(generator, "DOCS", tmp_path)
    stale_target = tmp_path / "manifest-v0.1.json"
    stale_target.write_text('{"stale": true}\n', encoding="utf-8")

    exit_code = generator.main(["--check"])
    err = capsys.readouterr().err

    assert exit_code == 1
    assert "drift detected" in err, "expected unified-diff preview for stale file"
    assert "missing" in err, "expected 'missing' marker for absent files"
    assert "schemas.md: missing" in err
    assert "python scripts/generate_schemas.py" in err, (
        "expected remediation command in failure output"
    )


def test_builders_are_pure(generator):
    """Build functions return ``(Path, str)`` and produce identical output
    on repeated calls.

    Locks the M4 invariant that builders are I/O-free and deterministic
    — the same model state must always produce byte-identical schema
    text, which is what makes the round-trip test trustworthy.
    """
    for builder in (
        generator.build_manifest_schema,
        generator.build_report_schema,
        generator.build_packet_schema,
        generator.build_checks_catalog,
        generator.build_verifier_schema,
        generator.build_agent_result_schema,
        generator.build_agent_boundary_result_schema,
        generator.build_verify_run_schema,
        generator.build_agent_handoff_schema,
        generator.build_capability_diff_schema,
        generator.build_application_comparison_schema,
        generator.build_attestation_schema,
        generator.build_org_governance_schema,
        generator.build_org_evidence_bundle_schema,
        generator.build_registry_schema,
        generator.build_host_grants_inventory_schema,
        generator.build_host_grants_baseline_schema,
        generator.build_host_grants_drift_schema,
    ):
        target_a, content_a = builder()
        target_b, content_b = builder()
        assert isinstance(target_a, Path)
        assert isinstance(content_a, str)
        assert target_a == target_b
        assert content_a == content_b, (
            f"{builder.__name__} produced different output on repeated call; "
            "generator is not deterministic."
        )
        assert content_a.endswith("\n"), (
            f"{builder.__name__} output missing trailing newline; canonical "
            "form requires it for stable git diffs."
        )


def test_checks_catalog_ignores_enabled_plugins(generator, monkeypatch):
    """Regression: the generated docs/checks.json must be the built-in
    catalog only, regardless of ``AGENTS_SHIPGATE_ENABLE_PLUGINS``.

    Before the fix, ``build_checks_catalog()`` called
    ``check_catalog()`` without an explicit ``plugins_enabled=False``.
    With the env var set and any third-party plugin installed, the
    function would resolve plugins from entry points and include them
    in the generated catalog. ``--check`` would then either falsely
    flag drift against the built-in-only committed
    ``docs/checks.json``, or — on a `write` run — silently overwrite
    the committed artifact with a plugin-augmented one.

    The fix forces ``plugins_enabled=False`` at the build site. This
    test installs a fake plugin entry point with a distinctive
    ``check_id`` and asserts:

    1. the plugin's check_id is absent from the generator output, and
    2. the generator output is byte-identical to a clean run with
       plugins env unset.
    """
    from agents_shipgate.checks import registry

    def plugin(_context):  # pragma: no cover — never executed
        return []

    plugin.AGENTS_SHIPGATE_METADATA = {
        "id": "PLUGIN-DETERMINISM-CANARY",
        "category": "custom",
        "default_severity": "medium",
        "description": "Canary plugin for generator determinism test.",
    }

    class FakeEntryPoint:
        value = "acme_shipgate_checks:run"

        def load(self):
            return plugin

    # First, generate the baseline (plugins env unset).
    monkeypatch.delenv("AGENTS_SHIPGATE_ENABLE_PLUGINS", raising=False)
    monkeypatch.setattr(registry, "entry_points", lambda group: [])
    _baseline_target, baseline_content = generator.build_checks_catalog()
    assert "PLUGIN-DETERMINISM-CANARY" not in baseline_content, (
        "sanity: baseline must not already contain the canary id"
    )

    # Now enable plugins AND install the canary plugin via a fake
    # entry point. The generator must still produce byte-identical
    # output — plugins must not leak into the deterministic artifact.
    monkeypatch.setenv("AGENTS_SHIPGATE_ENABLE_PLUGINS", "1")
    monkeypatch.setattr(registry, "entry_points", lambda group: [FakeEntryPoint()])

    # Cross-check the threat model: with plugins enabled at the
    # registry call site, the catalog WOULD include the canary. If
    # this assertion ever flips, the upstream check_catalog()
    # plugin-resolution path no longer works the way the regression
    # is testing for, and this test needs to be reworked rather than
    # falsely passing.
    augmented = registry.check_catalog()
    assert any(check.id == "PLUGIN-DETERMINISM-CANARY" for check in augmented), (
        "test setup did not actually enable the plugin path; the "
        "regression check below would pass vacuously"
    )

    _target, content = generator.build_checks_catalog()
    assert "PLUGIN-DETERMINISM-CANARY" not in content, (
        "AGENTS_SHIPGATE_ENABLE_PLUGINS=1 leaked a plugin into the "
        "generated docs/checks.json — generator must force "
        "plugins_enabled=False so the committed artifact is "
        "deterministic regardless of host environment."
    )
    assert content == baseline_content, (
        "generator output diverged between plugins-off and "
        "plugins-on runs; the committed artifact must be a pure "
        "function of the built-in catalog."
    )
