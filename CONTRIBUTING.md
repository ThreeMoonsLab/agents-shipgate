# Contributing

## Contribution stance (2026-10-06)

**Scoped contributions are welcome; the engine stays maintainer-led.** Agents
Shipgate has one maintainer ([MAINTAINERS.md](MAINTAINERS.md)), and its value
rests on a deterministic, static trust model that every change has to keep
intact. So:

- **Wanted from anyone:** bug reports with a reproduction, adoption feedback,
  false-positive or false-negative cases from real pull requests, and check
  requests, through the [issue templates](.github/ISSUE_TEMPLATE/).
- **Pull requests welcome without asking first:** issues labelled
  [`good first issue`](https://github.com/ThreeMoonsLab/agents-shipgate/labels/good%20first%20issue)
  (each states its acceptance, and its approach is already agreed in the
  issue), documentation fixes, and new test cases that pin existing behavior.
  The `help wanted` label is reserved and not in use yet.
- **Open an issue and agree the approach before writing code** for anything
  that changes a reader, a check, a schema, a CLI command, a published JSON
  field, or path, identity or containment handling (for example
  `core/verification_identity.py`). An unsolicited pull request in these areas
  may be closed with an explanation rather than merged, however good the code.
  [Surface discipline](#surface-discipline) applies to every new surface.
- **Agent-authored contributions** are treated like any other: say in the pull
  request that a coding agent wrote it and which one, confirm that a person
  read the diff, and expect the same review. Agents reporting product feedback
  should use the [`agent_feedback`](.github/ISSUE_TEMPLATE/agent_feedback.yml)
  template.
- **Response:** the maintainer aims to reply to a new issue or pull request
  within seven days. This is a single-person aim, not a service commitment,
  and support capacity is still pending acceptance in
  [#494](https://github.com/ThreeMoonsLab/agents-shipgate/issues/494) (see
  [MAINTAINERS.md](MAINTAINERS.md)); [SECURITY.md](SECURITY.md) governs
  vulnerability reports.

Revisit this stance at the first qualified-gate release
([#572](https://github.com/ThreeMoonsLab/agents-shipgate/issues/572)) or on
2026-12-31, whichever comes first.

Start architecture or release-contract work with the current
[accepted-decision index](docs/decisions.md). It links the governing contracts,
the v0.1 defaults they supersede, and accepted directions that still have open
implementation obligations.

## Local Setup

```bash
python -m pip install --require-hashes --requirement constraints/dev.txt
python -m pip install --require-hashes --requirement constraints/build-backend.txt
python -m pip install -e . --no-deps --no-build-isolation
pytest
```

`python -m pip install -e ".[dev]"` still works and is fine for a quick look,
but it resolves fresh, so it is not the environment CI and the release run. The
locked closure above is; reproducing a CI failure locally starts with it.

`pytest` runs every test. Pull-request CI runs `-m "not perf and not slow"`:
`perf` (latency budgets, which run alone in the `test` job) and `slow` are left
out. A `slow` test runs nightly (`slow-tests.yml`) and in release verification,
so marking one moves its cost off every pull request without removing it. Mark
a test `slow` only when it is heavy and unlikely to be the one that catches a
regression, because a failure is then found a day later than a pull request
would have found it, and the per-pull-request coverage floor no longer counts
it. `pytest -m "not perf and not slow"` reproduces what a pull request runs.

## Running the CLI

```bash
./shipgate --help
```

**`./shipgate` is the canonical command in this repository**, and the only one
the docs and the generated agent instructions use. On Windows the same file is
run as `python shipgate --help`: a shebang is a POSIX kernel feature, so
Windows will not start the file on its own. That is the only difference, and
the launcher knows about it — the recovery commands it prints there name
`<interpreter> shipgate`, so they stay runnable as printed.

It is the same CLI as `agents-shipgate`, and it needs no installation, no
activated virtualenv, and no `PYTHONPATH`:

- it runs **this** working tree's `src/`, ahead of any copy on `PATH`;
- it selects a supported interpreter — `AGENTS_SHIPGATE_PYTHON` if you set one,
  otherwise the project virtualenv, looked up in the main checkout too so a
  `git worktree` shares it;
- the commands it prints back name the launcher, so they run as printed.

**Why not a bare `agents-shipgate`.** It resolves through `PATH`, so a pipx
copy, a base conda env, or a globally pinned older release can silently execute
an old build — we have seen `0.8.0` shadow a worktree, which makes new
subcommands look "missing" — and a console script promoted from an environment
that no longer exists fails with `ModuleNotFoundError` before Shipgate can say
anything at all. Run the console script when you want to know what an
*installed* build does; run `./shipgate` when you want to know what your edit
does.

**When something looks wrong**, ask rather than guess:

```bash
./shipgate doctor --config shipgate.yaml --json
```

The `environment` block in each payload names the interpreter, the launcher and
every Shipgate console script on your `PATH`, where the imported package came
from, the installed and source-tree versions, and a `mismatches[]` list with a
runnable recovery command. `./shipgate contract --json` still prints the running
build's version and contract; for a one-off against a published release, pin it
with `uvx agents-shipgate@<version> ...` or `pipx run agents-shipgate==<version>
...`.

## Changing dependencies

`pyproject.toml` declares the ranges; `constraints/*.txt` pin what actually gets
installed, with hashes. After editing a requirement — in `pyproject.toml` or in
a `constraints/*.in` — regenerate and check:

```bash
python scripts/update_locks.py
python scripts/verify_dependency_lock.py
```

The second command also runs in CI and in release verification, so a lock left
stale fails there by name rather than as a puzzling import error. See
[`docs/release-runbook.md`](docs/release-runbook.md#the-environment-is-locked-and-it-is-cis)
for which job installs which lock.

### Audit the locked dependencies

From the development environment that has the locked `pip-audit` installed,
run the audit for each subject. Use a new output directory for each run.

```bash
python scripts/audit_dependency_locks.py --subject test-build --check-installed --out /tmp/shipgate-test-build-audit
python scripts/audit_dependency_locks.py --subject release-publishing --out /tmp/shipgate-publishing-audit
```

The test and build audit uses the development and build-backend locks together.
The publishing audit reads its lock from the same development environment.
Each command queries PyPI advisories for the exact pins selected by the running
interpreter's environment markers. The evidence directory includes the lock
snapshots, sorted audited pins, pip-audit output, and `evidence.json` with
their provenance and coverage. Exit `1` means the complete audit found known
advisories. Exit `2` means the audit could not establish complete coverage.
CI's `test` job and release verification's `tests` job run both commands and
upload the evidence, as `dependency-audit` and `release-dependency-audit`.

### Runtime floors

The `>=` floor of each `[project].dependencies` entry is the oldest version
Agents Shipgate is tested on, not the newest one released. It is a contract
with every environment the package is installed into. While the floors tracked
the newest upstream release, `pip install agents-shipgate` in an agent project
that already pinned `cryptography==46.0.7` or `packaging==24.2` quietly
installed 0.15.0, and beside CrewAI (`pydantic<2.13`) it installed an older
release or failed (#1028).

A floor moves only when:

- the code starts to need an API or a fix that the floor version lacks; or
- a version at or above the floor is known to break Agents Shipgate. A
  vulnerability counts when it is reachable through what Agents Shipgate calls.
  An advisory in code it never calls does not: the adopter's resolver decides
  whether a vulnerable release is installed, and a higher floor only takes the
  newer Agents Shipgate away. Every `cryptography` release before 50.0.0 carries
  advisories, and none of them is in the raw Ed25519 verification, which is all
  this package uses `cryptography` for.

A Dependabot pull request, a lock refresh or a new upstream release is never a
reason to move a floor. An upper cap is declared only where a break is known.
`tests/test_dependency_floors.py` lists the caps in force and the break each
one stands for.

CI's `dependency-floors` job proves the floors on every pull request. It
resolves the runtime requirements with `uv pip compile --resolution
lowest-direct` and fails unless each one lands exactly on its floor. It then
runs the tests that exercise those dependencies, and every sample golden, in
that closure, and checks with `pip install --dry-run --report` that pip still
installs this version beside the pins in `scripts/dependency_floors.py`. To
check a floor change before pushing:

```bash
python scripts/dependency_floors.py coinstall
python scripts/dependency_floors.py compile --uv "$(command -v uv)" --output floors.txt
```

`doctor --json` reports `dependency_below_declared_floor` when the interpreter it
runs in has a runtime dependency below its floor. In a source checkout it also
reports `dependency_differs_from_lock` when one differs from
`constraints/dev.txt`, the closure CI tests the tree against.

### Dependabot

Dependabot groups each week's minor and patch version updates into one pull
request per ecosystem. Major bumps, security updates, `uv` and the harness's
`claude-agent-sdk` still arrive individually. Its pip updates use
`versioning-strategy: increase-if-necessary`, so a range in `pyproject.toml`
that already admits the new release is left alone: its pull requests move the
locks, never a floor, and the harness's `claude-agent-sdk` range is proposed
for change only when a release falls outside it. Dependabot edits the hash
locks as plain requirement files, so a grouped pip PR is a request, never
merged as-is. To act on it, move any exact toolchain pin it changes in a
`constraints/*.in`, then recompile only the locks it touches, for example
`python scripts/update_locks.py constraints/dev.txt`, with the `uv` version
`constraints/release-publish.in` pinned before the PR. A recompile refreshes
that lock's whole closure, not only the bumped pin, so check its diff for
unrelated movement, dropped environment markers and extras-qualified pins
before pushing. One that moves ruff in `constraints/dev.txt` also needs the
[complexity baseline](#complexity-ratchet) rewritten with the new ruff installed.
`constraints/harness.txt`, the adoption harness's lock, is compiled against
`constraints/dev.txt` and `constraints/build-backend.txt`, so recompile it
after either of them, in the same command:
`python scripts/update_locks.py constraints/dev.txt constraints/harness.txt`.
`scripts/verify_dependency_lock.py` fails while the three disagree.
When `dev.txt` moves a runtime dependency, recompile
`constraints/action-runtime.txt` after it: the GitHub Action installs that lock,
it is compiled with `dev.txt` as a constraint, and
`scripts/verify_dependency_lock.py` fails while the two pin a distribution at
different versions (#1032).

## Changing the CHANGELOG

Entries go under `## Unreleased`. Cutting a release renames that heading to
`## <version> - <date>`, and **that section becomes the GitHub Release body** —
release verification refuses a tag with no matching section, so the changelog is
part of the release, not documentation about it.

## Complexity ratchet

Two ruff rules limit how large a function may grow, and the reason is a defect
class, not style. The defect this repository keeps producing is **two branches
of one long function disagreeing about the same fact**: in #424 two branches of
the 613-line `_assess_effect` disagreed about what a reviewed risk tag is; in
#436 `_verifier_headline` reached the function that names the blocking cause
from only two of its branches; in #460 one route into a dimension excluded
declaration sources and its sibling did not. People found each by reading
carefully, and no test that did not already suspect the bug could have.

- **`C901`**, McCabe cyclomatic complexity: at most 10
  (`[tool.ruff.lint.mccabe] max-complexity` in `pyproject.toml`).
- **`PLR0915`**, statements in one function, as ruff counts them: at most 50
  (`[tool.ruff.lint.pylint] max-statements`).

The functions over a limit when the rules arrived are listed in
`scripts/lint_baseline.json` with what they measured, keyed by file, qualified
name and rule, never by line. `tests/test_lint_baseline.py` runs
`scripts/check_lint_baseline.py`, which fails on a new function over a limit
and on a listed function that grows, and on a listed one that shrinks or is
gone until the file records it. Plain `ruff check .` does not select the two
rules: the baseline stands in for the `# noqa` comment each listed function
would otherwise need. The check reads only a few settings from the root
`pyproject.toml`, and no other ruff configuration:
- the two limits;
- `target-version`;
- `include` and `extend-include`, which can only add files.

It refuses an `extend`. For every tracked file ruff would select, nothing else
exempts a function: not a `# noqa`, not `per-file-ignores`, not an `exclude`
and not a nested `ruff.toml`. The check reads `git ls-files` and refuses when
ruff did not lint a tracked source file, as happens when an ignore file or one
of ruff's default exclusions hides it. So it runs only at the top of a git
checkout. For a copy made with `git archive`, run `git init -q && git add -A`
in it first.

When it fails, prefer splitting the function. Otherwise run

```bash
python scripts/check_lint_baseline.py --update
```

and commit the file. A removed or lowered entry needs nothing more. An added or
raised entry needs a sentence in the pull request saying why the function could
not be split; the diff is what shows it to the reviewer. On a merge conflict in
the file, keep either side and run the command again. The check runs only
the ruff `constraints/dev.txt` pins, because `C901` counts can change between
ruff versions, so a ruff bump in that lock comes with a rewritten baseline.
Moving a limit does too.

## Useful Commands

```bash
./shipgate init --workspace samples/support_refund_agent
./shipgate doctor --config samples/support_refund_agent/shipgate.yaml
./shipgate scan --config samples/support_refund_agent/shipgate.yaml
./shipgate list-checks
python scripts/regenerate_goldens.py --check
```

### Sample goldens

The [golden generator](scripts/regenerate_goldens.py) owns the 24 committed
artifacts in seven `samples/*/expected/` directories. With the normal development
dependencies and Git available:

```bash
python scripts/regenerate_goldens.py                       # regenerate all
python scripts/regenerate_goldens.py conductor_agent       # one sample
python scripts/regenerate_goldens.py --check                # read-only drift check
```

It scans disposable copies with the source-tree writers; the caller's working
tree, manifests, declarations and CI summary are not scan output destinations.
Generation validates the entire selected set before writing any expected file.
Exit 0 means generated/matching, 1 means drift in check mode, and 2 means the
recipe could not finish. Every drift names its file. An added expected artifact
requires an explicit recipe; deleting one does not remove it from the check.
`tests/test_regenerate_goldens.py` invokes the actual `--check` command in the
normal CI suite. Existing behavioral assertions remain independent oracles;
do not regenerate away a changed verdict, open question or safety regression.

The recipe pins packet time, preserves the ordinary and cold-manifest states,
uses relative output paths under the manifest, normalizes only known path
fields, and writes LF bytes. Text inputs in the disposable copy are normalized
to LF too, so a Windows checkout does not change the manifest bytes bound by
the sample pointer. Scans disable installed plugins and isolate inherited Git
configuration; symlinked fixture paths and leaked temporary paths are errors. The
Conductor scan pointer is rebound **after** normalization and has no predecessor
from another generating run; it retains scan-only permissions, never a verifier
receipt or release authority. These development fixtures are not qualification
evidence. #569 still owns the actual report 1.0 freeze and migration fixtures.

## Contribution Areas

These are the areas where contributions fit. Except for documentation and
tests, start with an issue first, as the
[contribution stance](#contribution-stance-2026-10-06) says.

- new deterministic checks;
- loader hardening and OpenAPI edge cases;
- docs and integration recipes;
- false-positive reduction tests;
- report/schema compatibility tests.

## Surface discipline

Read this before adding a new public surface. This project has shipped surface
area faster than it has proven the surface it already has. Until the
verdict-accuracy benchmark and default-on activation land, the bar for new
surface is deliberately high.

A **new surface** is any of: a new CLI command or sub-app; a new
`report_schema_version` or other versioned schema; a new top-level report or
`verifier.json` summary block; a new agent-discovery surface; or a new framework
adapter.

Before adding one, the PR description must answer, in a sentence or two:

1. **Which headline metric does this move?** Blocked-recall, noise rate,
   activation rate, or time-to-first-verdict. "Completeness" and "consistency"
   are not metrics.
2. **Can an existing surface carry it?** Prefer extending the one decision
   engine (`release_decision.decision`) and its projections over adding a
   parallel one.
3. **Does it respect the [roadmap non-goals](ROADMAP.md#explicit-non-goals)?**
   No second verdict; more adapters is not the roadmap; no agent execution, LLM
   calls, or network access in the default path.

Once a surface exists, [`docs/distribution-surfaces.md`](docs/distribution-surfaces.md)
governs what it is allowed to *say*: every surface that answers a question the
engine also answers must give the engine's answer, or record in that registry
what it does not answer. Adding or changing one means adding its row there and
its claims in `tests/test_distribution_surface_parity.py` — the two are checked
against each other, so neither can be updated alone. A surface that cannot be
brought to parity is a **gap**: it needs a row in that document's *Known parity
gaps* table with an owning issue, and an `xfail(strict=True)` row in the parity
test, so the day the fix lands the exemption fails and has to be retired.

If the answer to (1) is unclear, the default is **don't** — open an issue
instead. Deleting or consolidating surface never needs this new-surface
justification — but removing or renaming surface that already shipped in a
tagged release (a check ID, a stable JSON field, a CLI flag) still follows the
compatibility and deprecation rules in [`STABILITY.md`](STABILITY.md): a shipped
check ID is deprecated for at least one minor cycle, never hard-removed.

## Adopter-facing copy

A separate rule from surface discipline, and easier to break by accident:
**a string an adopter is expected to act on must name something they can
open.** A file, a symbol, an agent, or a manifest key.

Internal identity vocabulary — `source_type`, `source_id`, `native_locator`,
observation ids, fingerprints, and derived `tool_v…` / `agent_v…` identifiers —
belongs in `report.json` evidence blocks, the tool catalog, and the
verification artifacts, where tooling reads it and precision is the point. It
does not belong in console output, the agent-mode `message` / `next_action` /
`next_actions[]`, `agent-handoff.json` prose, `fix_task.instructions[]`, or PR
comment text. Where an internal identifier is load-bearing for diagnosis, keep
it in the structured payload (`AgentsShipgateError.details`, the envelope's
`details` object, `EvidenceGap.subject_id`) and write the sentence in the
adopter's terms.

`source_id` and `source_type` are the awkward pair: both are real manifest
keys under `tool_identity.bindings[].members[]`, and `source_id` is one under
`tool_inventories[]` and `agent_bindings.root` too. Spelled with the surface
they belong to they are locatable; spelled bare they are the model leaking.

The rule and its two categories live in
[`core/adopter_text.py`](src/agents_shipgate/core/adopter_text.py);
[`tests/test_adopter_vocabulary.py`](tests/test_adopter_vocabulary.py) enforces
it. If you add a message builder to `core/source_warnings.py`, that test's
sweep table will tell you.

## Schema Changes

The [JSON Schema index](docs/schemas.md) lists the schemas generated under
`docs/`. Commit the generated schemas and index so external consumers
can find the current contracts and validate against stable URLs.

If you change a Pydantic model — adding/removing a field, bumping
`report_schema_version`, editing `CheckMetadata` — you must regenerate
the schemas and commit them in the same PR:

```bash
python scripts/generate_schemas.py
git add docs/ && git commit
```

CI runs `python scripts/generate_schemas.py --check` and fails fast
with a unified diff if a committed schema drifts from the live model.
The same drift is also caught by `tests/test_schema_roundtrip.py`, so
your test suite will reject the change locally before CI does.
A `docs/*-schema*.json` file that a release tag carries is published and
keeps its bytes: it is pinned in `scripts/published_schema_pins.json`, and
the generator writes nothing and exits 1 rather than change one. Put the
change in a successor schema version instead (#1044). The schemas are
rendered by the locked pydantic (`constraints/dev.txt`); another version can
render a published file differently, and the generator refuses that too.
Bump a schema family's version at most once between release tags. A correctness
fix may require another version. Explain the exception in its migration note (#492).
Check the [schema family overlap](docs/engineering/schema-family-overlap.md)
before combining contracts.
After a report or contract change, run
`python scripts/regenerate_goldens.py`, inspect the semantic diff, then run
`python scripts/regenerate_goldens.py --check` and the affected behavioral
tests. The [sample recipe](#sample-goldens) owns path and digest normalization;
do not update a version stamp or pointer hash by hand.

## Check Contributions

Checks should be deterministic, explainable, and covered by tests. Avoid LLM calls, network calls, user-code import, or runtime tool execution.

Each new check should include catalog metadata, a test fixture, and documentation in `docs/checks.md`.

## Adding A Check End To End

1. Create or update a module under `src/agents_shipgate/checks/`.
2. Implement a pure function with the shape `run(context: ScanContext) -> list[Finding]`.
3. Use `tool_finding(...)` or `agent_finding(...)` from `src/agents_shipgate/checks/base.py` so evidence, recommendations, and source references stay consistent.
4. Register the function and metadata in `src/agents_shipgate/checks/registry.py`.
5. Add a unit test that proves the check fires and a false-positive test that proves it does not fire on a nearby safe case. The firing test must assert the full check ID: [`tests/test_catalog_coverage.py`](tests/test_catalog_coverage.py) fails for an active catalog ID that no test asserts.
6. Add the check ID, severity, and plain-language meaning to `docs/checks.md`.
7. Run:

```bash
pytest
./shipgate list-checks
./shipgate explain YOUR-CHECK-ID
```

Good checks are narrow, evidence-backed, and easy to suppress with a reason when a team has intentionally accepted the risk.
