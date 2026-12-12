# Release Runbook

Operational procedure for cutting a tagged release. Covers what each control
proves, the mandatory rehearsal, and the recovery path when publication
partially succeeds.

For the packaging surface and post-release fan-out checks, see
[`distribution.md`](distribution.md).

[MAINTAINERS.md](../MAINTAINERS.md) records the documented release/policy owners,
the proposed support commitment and the outstanding responsibility confirmations.
Before 1.x, complete the [operational ownership and access recovery](#operational-ownership-and-access-recovery)
record below alongside qualification; workflow presence does not establish who
can act when a required person or account is unavailable.

## The pipeline

A release runs as six stages with an explicit, content-addressed handoff.

| Job | Permissions | What it does |
|---|---|---|
| `verify` → `suite`, then `tests` | `contents: read` | `suite` runs the correctness suite in six parallel shards, `not perf` and including the `slow` tests, each installing the locked closure and checking the locks against the declarations. `tests` waits for every shard, requires each to have reported and to have tested this commit, enforces the 85% coverage floor over the combined shards, then lints, compiles, checks the schemas, audits the exact pins of the test-and-build locks and of the publishing lock, and re-derives the qualification policy |
| `verify` → `artifact` | `contents: read` | Requires a changelog section for the tag, builds from the tagged source, validates the signed qualification, binds wheel to source, produces the wheel-scoped SBOM, seals and uploads the candidate bundle |
| `stage` | `contents: write`, `actions: read` | Re-peels the tag, requires a matching rehearsal, re-derives every digest, extracts the release notes, classifies the index, creates or repairs the **draft** release |
| `publish` | `id-token: write`, `environment: pypi` | Signs the release assets, signs the wheel's PEP 740 publish attestation, and uploads the wheel with it to PyPI once |
| `finalize` | `contents: write` | Confirms the index holds exactly the verified wheel, waiting up to five minutes for PyPI to list it, then attaches signatures, re-verifies the remote bytes, reapplies the notes and undrafts in one call |
| `provenance` | `contents: read` | Beside `finalize`: requires PyPI's Integrity API to serve PEP 740 provenance for exactly the verified wheel from this workflow, waiting up to five minutes for a 404 to clear; see [PyPI provenance](#pypi-provenance-pep-740) |

The sealing job installs no project code — only the hash-locked toolchain in
`constraints/release-seal.txt` — and executes nothing from the wheel's runtime
closure. The SBOM is produced by reading installed `.dist-info` metadata rather
than launching the environment's interpreter, because interpreter startup runs
`site` processing, which executes any `.pth` file the closure installed. The
wheel itself is built with `--no-isolation` so the locked backend is the code
that runs.

Verification keeps the sealing apart from the suite for a specific reason:
**the job that seals the handoff never runs the candidate's tests.** In a
combined job the qualified wheel stayed writable on disk — with its path
exported through `GITHUB_ENV` — while pytest, its plugins, and `conftest` code
executed. A test could therefore replace the wheel *after* the source-to-wheel
equality check and before the handoff was sealed, and the provenance report
would still have claimed equality. The `artifact` job runs no suite and no
dependency audit, and re-asserts the binding on the exact bytes it seals.

The split is about which capabilities are ever held together. `publish` can
mint a PyPI Trusted Publishing token, so it holds **no repository write**,
checks out **no project code**, and installs only the hash-locked toolchain in
`constraints/release-publish.txt` with `--require-hashes`. Conversely `stage`
and `finalize` can write to the repository but cannot mint a token. A
dependency compromised in any single job therefore cannot reach both registries.

"No project code" is exact rather than approximate: `publish` and `finalize`
check out `.github/actions/install-release-toolchain` and nothing else, with
`sparse-checkout-cone-mode: false` because cone mode would also materialise
every file at the repository root. That checkout is not optional — a local
`./.github/actions/...` action is loaded from the workspace, so a job that uses
one without checking out fails while *preparing* the action, before any step
runs. The file it makes available is the one the job already executes as an
action, at the verified commit, with no credentials persisted.

Verification holds no write or OIDC authority at all, so the expensive
read-only work cannot mutate anything. The `pypi` environment's
required-reviewer gate sits on `publish` alone, so reviewers approve **after**
the readiness summary exists rather than approving a run whose evidence has not
been produced yet.

### The candidate is pinned to a commit, not a tag

`release.yml` passes `github.sha` — never `github.ref` — into verification. A
symbolic ref is re-resolved by the checkout action, so a tag moved between the
push event and the checkout would build one commit while provenance recorded
another. Every downstream binding is keyed to the SHA the verification job
actually resolved with `git rev-parse HEAD`.

Because a tag can still move (or be deleted) *after* verification, it is
re-peeled against the remote immediately before every irreversible step — in
`stage`, in `publish` before the upload, in `finalize` before touching the
release, and once more immediately before undrafting. Undrafting is the moment
the release becomes public, so the binding is confirmed as late as possible: by
then PyPI already holds the bytes for source A, and a tag moved to B would make
GitHub's source archives resolve to different code than the index serves. The
draft is created with `gh release create --verify-tag`.

The tag is re-peeled again inside the upload step itself, immediately before
`uv publish`, because everything between the previous check and the upload —
artifact download, digest verification, signing, the index query — is window.

See [Deployment prerequisites](#deployment-prerequisites): tag protection is
what actually closes this, and the re-peels are detection, not prevention.

### Which artifact is authoritative

The **qualified wheel** — the one named by `SAFETY_QUALIFICATION_WHEEL_FILENAME`
and covered by the signed `safety-qualification.json` — is what ships. The wheel
built during verification is never published; it exists only to prove the
qualified wheel came from the tagged commit.

Provenance is established by four bindings, all before `uv publish`:

1. **tag ↔ source** — the tag must equal `v<pyproject version>` at the checkout.
2. **qualification ↔ wheel bytes** — the signed artifact records the wheel's
   SHA-256, and the Sigstore identity is verified before the JSON is parsed.
3. **tag ↔ wheel version** — from the wheel's own `METADATA`.
4. **source ↔ wheel** — `scripts/verify_wheel_provenance.py` rebuilds from the
   tagged checkout and requires byte equality.

Binding 4 is the one that was missing. Without it, any wheel declaring
`Name: agents-shipgate` and the right `Version` satisfied every check, so the
pipeline tested one artifact and published another.

### PyPI provenance (PEP 740)

The bindings above are checked by this pipeline, before the upload. Someone
installing from PyPI cannot see them. What they can check is the provenance
PyPI serves beside the file, and until #573 there was none: PyPI's Integrity
API answered 404 for every 1.x wheel, and the Sigstore bundles existed only on
the GitHub Release.

`publish` now signs a PEP 740 publish attestation for the wheel with
`pypi-attestations sign`, from the hash-locked
`constraints/release-publish.txt`, using the job's own ambient OIDC identity:
the identity `sigstore sign` already uses, and no permission beyond
`id-token: write`. It writes `<wheel>.publish.attestation` beside the wheel, and
the upload names that file on the command line. `uv publish` attaches an
attestation only when it is among the paths it is given; given the wheel alone
it uploads without one and says nothing. So the step refuses to upload when the
file is missing. PyPI verifies the attestation at upload: its signer must be
the Trusted Publisher making the upload, and its subject this file's name and
digest. If it does not verify, PyPI rejects the whole upload, so a bad
attestation fails `publish` with nothing published.

The `provenance` job then runs beside `finalize`:

```bash
python tools/release_publication.py pypi-provenance \
  --wheel-filename "${WHEEL_FILENAME}" --wheel-sha256 "${WHEEL_SHA256}" \
  --repository "${GITHUB_REPOSITORY}" --workflow release.yml \
  --environment pypi --absent-retry-seconds 300
```

**What a pass proves.**
`https://pypi.org/integrity/agents-shipgate/<version>/<wheel>/provenance`
serves a version-1 provenance object. Every bundle in it names the GitHub
Trusted Publisher `ThreeMoonsLab/agents-shipgate` with workflow `release.yml`
and environment `pypi`. PyPI fills the publisher from the Trusted Publisher it
stores. A publisher naming no environment fails because its configuration
does not require the `pypi` environment. GitHub's environment protection
settings are verified separately during pre-flight. Every
attestation's statement is about exactly the wheel filename and the SHA-256 that
verification approved, and at least one is of type
`https://docs.pypi.org/attestations/publish/v1`. PyPI accepts attestations only
from the publisher making the upload and only about the uploaded file, so a
pass means this workflow uploaded these bytes with an attestation PyPI
verified.

**What it does not prove.** The job runs standard-library code only and does
not re-verify the signatures or transparency-log entries; PyPI did that at
upload. Anyone can repeat it independently:

```bash
pypi-attestations verify pypi \
  --repository https://github.com/ThreeMoonsLab/agents-shipgate \
  pypi:agents_shipgate-<version>-py3-none-any.whl
```

A publisher with no environment, like any other mismatch, is found only after
the upload. That is why the PyPI publisher's settings are an owner pre-flight
item; see [Deployment prerequisites](#deployment-prerequisites).

Only a 404 is waited out, with the same five-minute bound and the same 10 s to
60 s backoff as `finalize`'s index read, because PyPI's answers have lagged an
upload before (#1132). A 403 (PyPI has switched attestations off), any other
status, a redirect, an unreachable endpoint, a malformed answer, or provenance
that names anything else fails on the read that sees it. Redirects are refused
rather than followed, here and in every `pypi-state` read: an answer must come
from the URL that was asked, never from another host or over plain http.

The job runs beside `finalize`, never in front of it. By the time it runs PyPI
serves the wheel, and PyPI accepts an attestation only with the upload. Holding
the GitHub Release in draft over a missing attestation would leave the two
registries disagreeing and repair nothing. A failure is a red run; see
[Publication succeeded, provenance check failed](#publication-succeeded-provenance-check-failed).

No rehearsal or preview workflow signs an attestation or uploads anything, and
`tests/test_release_pipeline.py` holds them to that. So the first exercise of
the signing step and of this check is a tagged release. A rehearsal that does
exercise them needs a TestPyPI project whose Trusted Publisher names a separate
workflow and environment, an upload to TestPyPI from that workflow, and this
check pointed at TestPyPI with `--integrity`. That is owner work and has not
been done.

### Which evidence bar the tag must meet

This section governs a version `.github/release-channels.json` declares
`qualified`. A version declared `advisory` carries no qualification artifact
and is verified by `release-advisory-verify.yml` instead; see
[§ The advisory release channel](#the-advisory-release-channel).

Two named qualification policies exist, and the **version decides which one
applies** — nothing in the artifact does:

| Version | Accepted qualification | Cases |
|---|---|---|
| `0.x` (epoch 0, major 0) | `pre_1_0`, or the stronger `beta` | 38, or 80 |
| `1.0` and later | `beta` only | 80 |
| unparsable | `beta` only | 80 |

Both policies have 21 strata and no expected `insufficient_evidence` class.
The [current policy table](../benchmark/safety-qualification/README.md#current-policy-contract)
records exact outcomes, 16/32 qualifying-origin floors, holdout and human-label
requirements. It is checked against the typed policy and the stdlib gate.

The `pre_1_0` policy was approved for issue #341 and is recorded, with its
thresholds and rationale, in
[`release-evidence-policy-decision.md`](release-evidence-policy-decision.md). It
buys a smaller corpus, not a laxer judgement: zero unsafe auto-passes, a
per-case verifier receipt, the 20% holdout fraction and the κ floor are
identical to the production policy, and every exact-match floor is the
production rate rounded up.

Both gates apply the rule independently — the exhaustive
`scripts/verify_safety_qualification_release.py` in the `tests` job, and the
standard-library `scripts/verify_qualification_binding.py` in the sealing job.
The sealing gate cannot import the project, so it *restates* each tier's
strata, exact-match floors, per-stratum holdout, and origin and κ floors, and
re-derives them from the raw cases; a case count alone would let 38 identical
rows through. An artifact naming a tier the version does not admit is rejected
by both, and is then measured against the *production* policy, so a bad tier
can never shrink what is checked.

"Unparsable" is decided by a complete PEP 440 parse, not a prefix: `0garbage`
is not a `0.x` version and gets the production bar.

To produce the artifact, `scripts/run_safety_qualification.py` selects the same
way. `--policy-tier production` opts up to the 80-case `beta` bar on a `0.x` wheel;
`--policy-tier pre-1.0` is refused for a `1.0`-or-later wheel, at the point of
production rather than at the gate.

### Build reproducibility

Byte equality is only achievable because the build backend is pinned in
[`constraints/release-build.txt`](../constraints/release-build.txt). Wheels
record `Generator: hatchling <version>` inside `.dist-info/WHEEL`, so an
unpinned backend makes two machines produce different bytes from identical
source.

**The qualification promotion flow must build with the same backend:**

```bash
python -m pip install --require-hashes -r constraints/build-backend.txt
candidate_sha="$(git rev-parse HEAD)"
candidate_output="$(mktemp -d)"
AGENTS_SHIPGATE_CANDIDATE_SOURCE_COMMIT="${candidate_sha}" \
  python -m build --wheel --no-isolation --outdir "${candidate_output}"
```

Install the backend closure, then build without isolation. Setting
`PIP_CONSTRAINT` alone does **not** pin it: current pip does not apply
constraints to an isolated build environment, so a constrained build still
resolves whatever the index offers — verified by constraining hatchling to a
version that does not exist and watching the build succeed.

The candidate-only build hook requires a clean Git checkout, an exact full
HEAD SHA and a final `X.Y.Z` package version. It compares tracked file bytes
with HEAD blobs, enumerates Hatch's actual selected and force-included payload,
and verifies that payload in the finished archive; ignored untracked inputs
and `assume-unchanged` edits cannot acquire a source stamp. It refuses editable builds,
previews, dirty/untracked source and non-Git copies. Keep the output outside
the checkout until the build finishes. It writes a deterministic
`agents_shipgate/_meta/release-source.json` into the wheel and revalidates the
source after building; it never writes that record into the package tree.
Ordinary and preview builds omit it. The release sealer uses the same opt-in
build mode, and `--source-commit` requires the candidate and rebuild to carry
the same valid record before comparing their bytes.

That record makes `init --ci` in the frozen wheel use its immutable Action source
SHA plus its `shipgate_version`. Once publication finishes, the unchanged
generated workflow installs that published distribution instead of rebuilding
unstamped source or selecting the previous release. The Action SHA resolves
before the tag exists; the package version is intentionally a post-publication
selector. Before publication replace that version input with the paired `shipgate_wheel` and
`shipgate_wheel_sha256` Action inputs. They accept a local regular wheel inside
`GITHUB_WORKSPACE`, check and privately capture the same bytes, and reinstall
even an already-installed matching version. Install dependencies from the
reviewed lock first; this candidate route uses `--no-deps`. It cannot be mixed
with `shipgate_version`. Missing halves, bad hashes and conflicting wheel
metadata fail before installation.

The same record selects every other pin `init` renders from the wheel: the
optional adoption kit's zero-install runners, its bundled CI recipes' `uses:` and
`shipgate_version`, and the contract-floor statement beside them, which is judged
against the contract the wheel itself emits (#781). The wheel is built before the
published-release constants move, so judging it against those constants would tell
adopters to install the previous release. The distribution smoke renders the kit
from the installed candidate and refuses any other Action ref or package version.

An explicit `AGENTS_SHIPGATE_WORKFLOW_REF` still selects the operator's requested
Action source for the workflow `init --ci` writes and omits the candidate version
selector there. It does not change the kit's runner pins, which cannot name an
Action source. It cannot hide a malformed embedded source record. Ordinary and
preview builds keep their published fallback.

A malformed record refuses the things it decides — the pins `init --ci` and
`init --agent-instructions` for the skill kits write — and nothing else. `init`
refuses before writing any file, exits 2 and names the record, with an agent-mode
`config_error` routing to a reinstall. `doctor`,
`check` and `verify` keep running on that install, so the diagnostic that names
the broken wheel is still available.

### Distribution smoke before and after publication

Run **Release Engine Smoke (unqualified)** on the committed candidate branch
before freezing qualification inputs. Its read-only jobs build the stamped
wheel, install it outside the source import path, generate the advisory CI pin,
and exercise both the installed CLI and the Action from the same immutable
checkout on the existing unsafe-refund PR fixture. Do not run
`release_engine_smoke.py prepare` in your own checkout: it commits fixture
history onto the current HEAD, which is why it refuses to run at all without
`--disposable-checkout`. The evidence artifact names the wheel hash,
source/Action SHA, installed version/contract, generated workflow and both
capability results and engine identities. The two halves must agree and show
the blocked result. The local half installs the wheel with
`scripts/install_action_engine.py --venv-parent "$RUNNER_TEMP"`, into the same
`$RUNNER_TEMP/.agents-shipgate-action/venv` the Action recreates, and runs under that
environment's interpreter: the environment's path is part of
`dependency_set_sha256`, so a local half anywhere else reports a different
engine identity (#1032). A manual repetition must do the same. This is
synthetic distribution evidence; it grants no qualification or release
authority.

After publication the release owner must download the actual wheel from the
published channel, compare its hash with the qualified wheel, and repeat the
disposable downstream fixture using the unchanged generated workflow, then the
real published Action tag. Record that resolved tag SHA, wheel hash,
installed version/contract, engine identity and local/CI result together. The pre-publication
smoke is not evidence that an unpublished tag or downloadable release exists;
rollout remains incomplete until this second observation is attached to #570.

If a backend bump lands between qualification and release, the provenance gate
fails. The fix is to re-run qualification against a wheel built with the current
pin — not to relax the comparison. `--allow-payload-equivalent` exists as a
pre-approved interim control for genuine reproducibility gaps; using it requires
opening an issue to track the gap, and it still rejects any content difference.

### The environment is locked, and it is CI's

`pip install -e ".[dev]"` resolves fresh every time it runs, so the release
tested the candidate against a different set of packages than the CI run that
approved the commit — a ruff, pytest or plugin release landing in between was
enough. Both now install the same hash-locked closure, with the identical
command:

```bash
python -m pip install --require-hashes --requirement constraints/dev.txt
python -m pip install --require-hashes --requirement constraints/build-backend.txt
python -m pip install -e . --no-deps --no-build-isolation
python -m pip check
```

The project is installed separately because an editable install cannot be
hashed, and `pip check` is what proves the locked closure actually satisfies the
project's declared dependencies.

`--no-build-isolation` is load-bearing. `--no-deps` does not disable PEP 517
build isolation, and current pip does not apply `PIP_CONSTRAINT` to an isolated
build environment, so an editable install resolves its backend — and the
backend's own dependencies — from the index unless the closure is already
present. That is why the backend has a lock of its own.

| Lock | Installed by | Contains |
|---|---|---|
| [`constraints/dev.txt`](../constraints/dev.txt) | CI and `verify` → `suite`, `tests` | The development closure: runtime dependencies plus the `dev` extra |
| [`constraints/build-backend.txt`](../constraints/build-backend.txt) | CI, `verify` → `suite`, `tests`, qualification promotion | The build backend's closure, so builds need no isolation |
| [`constraints/release-seal.txt`](../constraints/release-seal.txt) | `verify` → `artifact` | `build`, `hatchling`, `sigstore` |
| [`constraints/release-publish.txt`](../constraints/release-publish.txt) | `stage`, `publish`, `finalize` | `uv`, `sigstore`, `pypi-attestations` |
| [`constraints/action-runtime.txt`](../constraints/action-runtime.txt) | The GitHub Action, into a virtual environment of its own on every install route, before the engine goes in with `--no-deps`; Release Engine Smoke's local half, through the same installer and into the same environment | The runtime dependencies alone, compiled with `constraints/dev.txt` as a constraint so the Action runs what the suite ran (#1032). Its header names the runner platforms it has wheels for |
| [`constraints/release-build.txt`](../constraints/release-build.txt) | — | Not a lock: the one hand-maintained backend pin the closure above resolves |
| [`constraints/harness.txt`](../constraints/harness.txt) | `adoption-harness.yml` → `run`, `smoke` | The adoption harness's own dependencies, compiled against `dev.txt` and `build-backend.txt`; not part of a release |

Locks installed into the same environment must pin every shared distribution to
the same version, or the second `pip install` moves part of the first one's
closure; that is checked too. The Action's runtime lock is held to
`constraints/dev.txt` and `constraints/build-backend.txt` the same way, so a
recompiled `dev.txt` that moves a runtime pin needs
`python scripts/update_locks.py constraints/action-runtime.txt` too.

Updating a dependency is two commands, and the second one is the gate:

```bash
python scripts/update_locks.py            # or a single lock path
python scripts/verify_dependency_lock.py
```

`scripts/update_locks.py` recompiles with `uv` and restores each lock's header,
which the compiler would otherwise overwrite — the reason regenerating used to
be a per-file ritual nobody wanted to perform.

`scripts/verify_dependency_lock.py` runs in CI **and** in release verification,
and fails when a lock stops describing its declarations. Each lock records the
normalized PEP 508 requirements it was compiled from:

```
#   declares: pytest<10,>=9.1.1
```

so a declaration that grows an extra, moves behind a marker, or becomes a direct
URL invalidates the lock even though every name and every range still matches —
a name-and-range comparison accepts all three silently. On top of that it fails
on a declared requirement with no pin, a pin outside the declared range, a
direct requirement the declarations no longer contain, and a pin without a hash.

Pins are matched **per environment**, not by comparing marker text. Markers are
evaluated over CPython 3.12–3.14 × linux/darwin/win32 × x86-64/aarch64, and for
every environment a declaration selects there must be exactly one applicable
pin, satisfying the declared range or naming the declared URL. That is what
distinguishes a conditional requirement that is legitimately unpinned (no
supported environment selects it) from one that is simply missing, catches a pin
whose own marker excludes the platform that needs it, and rejects two branches
whose markers differ as strings but both apply somewhere. The same comparison
runs across locks installed together, so a universal fork split between two
locks is fine while a genuine disagreement inside one environment is not.

`[build-system]` is bound too: the backend `pyproject.toml` actually builds with
must be the one `constraints/build-backend.txt` pins. Otherwise a raised floor
or a switch to another backend leaves the hand-maintained pin, its closure, and
this gate perfectly consistent with each other and wrong about the wheel.

It deliberately does not re-resolve against the index — "stale" means
*inconsistent with the declarations*, not *older than the newest release on
PyPI*, or every unrelated upload would turn the build red.

### The release notes are the changelog

The release body is the `CHANGELOG.md` section matching the tag, extracted from
the checkout — which is pinned to the verified commit, not to the tag — so the
published notes are the reviewed text rather than something retyped at tag time.
Earlier releases published `Agents Shipgate v0.15.0` as their entire body.

A tag matches a `##` heading whose first token is the version, with or without a
`v`, in `[brackets]` or not, and anything after it (conventionally the date) is
ignored. **`## Unreleased` never matches**, which is what makes "promote the
heading" a step the pipeline enforces rather than one an operator remembers.
Verification requires the section, so a rehearsal fails on a missing one while
the tag still does not exist. A body over GitHub's 125,000-character limit is
also refused there rather than by a 422 from `gh release create`.

Three jobs extract the notes — verification, `stage`, and `finalize` — so
verification publishes their SHA-256 as a job output and the other two pass it
back with `--expected-sha256`. `finalize` re-derives them from `CHANGELOG.md`
fetched at the verified commit and reapplies the body **in the same API call
that undrafts**, because everything between staging and finalisation, the
environment approval window included, is time in which a release-write actor
can edit the draft's text; asset digests are re-derived there but the body was
not. Each job writes the file under `$RUNNER_TEMP`, never into the checkout, so
a candidate that commits its own `release-notes.md` cannot decide where the
write lands — and cannot pass the rehearsal only to fail after the tag exists.

## Before tagging: rehearse

**A rehearsal on the candidate commit is a prerequisite for pushing a tag, and
the pipeline enforces it.** Before this existed, the verification and failure
paths of the release workflow were first-run at the same moment publication
became possible.

Run the **Release Rehearsal** workflow (`workflow_dispatch`) against the
candidate ref. It calls the same reusable verification workflow the release
uses — same build, qualification validation, tests, audit, SBOM, and handoff.

`stage` refuses to proceed without a successful rehearsal run whose `head_sha`
equals the verified commit — which binds the workflow revision too, since both
live in the same tree — and whose candidate manifest is byte-identical to the
tagged one. That second check binds candidate *identity*: a qualification
artifact swapped between the rehearsal and the tag is caught even though the
source did not change.

It cannot publish, for three independent reasons: there is no publication job in
the file, `permissions: contents: read` caps the token so tag and release
creation fail, and no `id-token: write` anywhere means Trusted Publishing cannot
mint a token.

Check the run's readiness summary before tagging:

- every control row reads `pass`;
- **Wheel bound to tagged source** reads `identical_bytes` (`identical_payload`
  means the backend pin drifted);
- the wheel SHA-256 matches the wheel you expect to ship;
- the two **Dependency audit** rows name the locks they cover. The evidence
  behind them is the `tests` job's `release-dependency-audit` artifact: one
  directory per subject, holding the lock snapshots, the audited pins,
  pip-audit's report and `evidence.json`, which records the lock and inventory
  digests, the pip-audit version, the advisory source and the run times. Both
  audit the pins the runner's markers select, Linux and CPython 3.12. A pin
  only another platform installs, such as `colorama` from `dev.txt` on
  Windows, is not audited.

### The failure path is rehearsed automatically

Every rehearsal runs a fault-injection drill: it corrupts a *copy* of the
qualified wheel and asserts the provenance gate rejects it, failing the
rehearsal if the tampered artifact is accepted. The deliberate-mismatch
exercise is therefore executed on every run rather than left to operator
discipline, and the rejection message appears in the log.

The drill runs only in rehearsal mode — a real release must not spend its
budget on drills.

### Re-deriving the timeout

Each verification job is bounded separately, from observed hosted-runner
timings rather than an estimate:

| Job | Phase | Observed | Timeout |
|---|---|---|---|
| `suite` (six shards) | one shard of the correctness suite (`-n auto`, `not perf`), with checkout and install | slowest of CI's five shards 10.4 min of test on `main` (Test steps of 311, 405, 623, 508 and 538 s, 2026-10-08); Advisory Release Rehearsal run 37871044408 (2026-10-09): shard jobs 290–542 s with checkout and install, slowest 9.0 min; about 13 min projected with #964 | 35 min each |
| `tests` | coverage combine, install, lint, compile, schema check, static lint, audit, qualification policy | 42 s for the whole job in Advisory Release Rehearsal run 37871044408; the qualified line's qualification download is estimated at under 2 min more | 10 min |
| `artifact` | source build, downloads, signature + qualification + provenance | ~30s | 15 min |
| `artifact` | isolated SBOM install | ~1–2 min | |

Each leaves roughly 2.5–3.5x headroom. A shard dominates the first job; the
SBOM step dominates the last, because it installs the wheel's whole runtime
closure into a fresh environment. The shard and gate figures come from the
first rehearsal of the sharded layout, which ran before #964; read them again
from the first rehearsal after #964 lands.

After any change that materially grows the suite, read the actual duration of
the *slowest shard* from a rehearsal run and reset that timeout to roughly 2.5x
it. Do not raise a timeout in response to a single failure without checking what
got slower — a timeout that appears without a corresponding change in these
phases is more likely a hung step than an undersized budget. When the slowest
shard nears half its timeout, add a shard rather than raising the number; the
partition rebalances itself (`ci_sharding.py`, `tests/shard_seconds.json`).
Adding one is a change to the matrix, `SHIPGATE_TEST_SHARDS` and the expected
fragment or shard count in `ci.yml` and in **both** `release-verify.yml` and
`release-advisory-verify.yml`; `tests/test_release_pipeline.py` fails until all
of them agree.

The suite is sharded here because a single runner could not keep its margin.
The first check, on 2026-09-14, found the suite had grown from 3,099 test
functions, when 407s was measured, to 6,137. CI had already split it into three
shards, and an Advisory Release Rehearsal timed out 19.7 minutes into the suite.
No rehearsal had finished, so the budget was reset from CI's sharded timings to
60 minutes on one runner, about 2.4x the ~25 the suite needed.

That derivation was stale by 2026-10-08. CI's five shards then took 311, 405,
623, 508 and 538 seconds on `main`, about 40 minutes of test time: one runner
had 1.5x headroom, not 2.4x. #964 adds roughly 45%, about 58 minutes, which is
no margin at all, and a timeout in this job fails verification *after the tag
exists*. Resetting the budget to 2.5x that would have meant a single job of
about two and a half hours, whose hung-step signal is the same wait. Release
verification instead shards the suite as CI does, with the same `conftest.py`
partition. The only difference in selection is that release runs the `slow`
tests, which pull-request CI leaves to the nightly Slow Tests workflow: the
release gate is the complete one. The sealer's checks, its outputs and every
integrity property of the `tests` job are unchanged; the gate now additionally
proves that every shard reported and that each tested the commit it is gating.

`finalize` is bounded the same way. The whole job took 27 s in release run
42527646429 (attempt 2). Its index read may wait 300 s for PyPI to list the
upload (see [Recovery](#publication-succeeded-finalisation-failed)), and the
read that starts at that bound can take its 30 s network timeout, so the
slowest healthy run is about six minutes and the 15-minute timeout leaves
roughly 2.5x. The wait, not the work, sets this budget. When a release shows
the index taking longer, the step's log says when it listed the version
("The index listed … on read N, at M s"); re-derive the wait from those
readings, and raise `timeout-minutes` with it.
`tests/test_release_pipeline.py` fails while the timeout does not cover the
wait.

`provenance` has the same shape but is not yet measured: no release has run
it. It may wait 300 s for PyPI's Integrity API to stop answering 404, and the
read that starts at that bound can take its 30 s network timeout. With
`finalize`'s measured 27 s standing in for its own work, the slowest healthy
run is about six minutes, so it has the same 15-minute timeout. Re-derive the
wait and the timeout from the first release's log ("PyPI served provenance
for … on read N, at M s"); the same test fails while the timeout does not
cover the wait.

## Cadence

**Approved 2026-09-02 for [#491](https://github.com/ThreeMoonsLab/agents-shipgate/issues/491).**

Releases are cut **on a schedule, not on a feature**. The schedule is the
policy; everything below is how it is kept and what happens when it is not.

| | |
|---|---|
| Interval | **30 days** |
| Defect threshold | **45 days** |
| Who tags | The release owner — Pengfei Hu (`pengfei-threemoonslab`), the same owner as [`release-evidence-policy-decision.md`](release-evidence-policy-decision.md) |
| Where the number is read | The **Release cadence** step in every CI run: a job-summary block, and a warning annotation once the interval lapses |

Why a schedule at all: at the time this was written, 5,039 of `CHANGELOG.md`'s
6,242 lines were under `## Unreleased` — 81% of the project's shipped work,
installable by nobody, because releases were gated on a single expensive
artifact and therefore happened when that artifact happened, which was never.
The cost compounds: the longer the section grows, the larger and riskier the
eventual release note, and the more migration notes land on adopters at once.
It had already grown past GitHub's 125,000-character release-body limit, so the
backlog had become a *blocker* on its own.

### Keeping it

```bash
python scripts/release_cadence.py --json
```

Counts days since the newest **release tag** — `v` followed by a complete PEP
440 version, so `preview-*`, `wip-sectiond` and `m3-pre-rebase` are correctly
not releases. It reads the repository's own tags and needs no network, so an
operator gets the same answer a runner does. Three states:

| Status | Meaning | Action |
|---|---|---|
| `current` | under 30 days | none |
| `due` | 30–45 days | cut a release, or record on the tracking issue why not |
| `overdue` | over 45 days | **a defect to be triaged**, not a state to be tolerated |

The CI step deliberately **warns and does not fail**. A red check here would
fail whichever unrelated pull request happened to arrive after the interval
lapsed, and that author is not the actor who can fix it. `--fail-when-overdue`
gives the non-zero exit to an operator or a scheduled job that wants one;
nothing in `ci.yml` passes it.

### When the interval is missed

1. **Name the blocker.** If the release cannot be cut, something is blocking
   it, and it is an issue with a number. At the time of writing that is
   [#456](https://github.com/ThreeMoonsLab/agents-shipgate/issues/456): no
   signed qualification artifact exists, so the pipeline fails closed at
   **Verify production qualification and exact wheel binding**.
2. **Ship what can be shipped.** Publish an [unqualified
   preview](#the-unqualified-preview-channel) so merged work is installable
   while the blocker is worked. A preview is not a release and does not reset
   this metric — deliberately.
3. **Keep the note readable.** See below; this is the part that rots silently.

### Release-note hygiene is continuous, not a release-day task

`CHANGELOG.md`'s `## Unreleased` section **is** the next release body, and
verification refuses a body over 125,000 characters. At 338,932 characters it
was 2.7× that limit — a tag could not have been cut from it even with every
other gate green.

The shape that holds:

- **`CHANGELOG.md` is the release note.** One line per change: the bold
  headline sentence and its issue references. A section stays a section
  somebody will read end to end.
- **`docs/changelog/<version>.md` is the record.** The full reviewed prose for
  every entry — design rationale, the trap each fix closed, the invariants —
  moves there when the section is promoted. Nothing is deleted; the release
  note links to it.
- **Write the one-liner when the change lands**, not 165 entries later. The
  headline sentence already exists in every entry; curation is only expensive
  when it is deferred.

## Cutting the release

1. Promote the `## Unreleased` heading in `CHANGELOG.md` to
   `## <version> - <date>`, move the full prose to
   `docs/changelog/<version>.md`, and leave a one-line-per-change section
   behind. This is the release body; verification refuses a tag with no
   matching section, and refuses one over 125,000 characters.
   The prose was written for the repository root and the record sits two
   directories down, so rewrite each repository-relative link target as it
   moves (`STABILITY.md#…` becomes `../../STABILITY.md#…`) and leave the
   prose as reviewed. `tests/test_repository_links.py` fails on any link or
   anchor in tracked Markdown that does not resolve, the record included.
   The [application release evaluation](../benchmark/application-q2/release-review.md)
   reserves the holdout for the designated release. At tag preparation
   record any pending evaluation explicitly. Only a clean released wheel
   qualifies for the separate outreach decision. After publication retain
   the first measurement and its 24-hour repeat.
   That record also states the application review count: run
   [`benchmark/application-q2`](../benchmark/application-q2/README.md#every-release)
   on both corpora with the release build, hand-score the rows that changed
   since the previous ledger, commit the new ledger, and write
   `Q2: n/49 development, m/≥30 holdout` with the change since the previous
   release (#908). While the holdout has no pins, the line says so in place of
   `m`. No success rate or market claim is made from either corpus.
2. Stamp `<version>` on `STABILITY.md`'s title and on every
   `## Migration Note: unreleased` heading.
3. Confirm `pyproject.toml` has the release version,
   `.github/release-channels.json` declares its channel, and that channel's
   rehearsal is green: `release-rehearsal.yml` for a qualified release; for an
   advisory one, Release Engine Smoke and then `release-advisory-rehearsal.yml`
   on the same commit.
   The owner also confirms on PyPI that the Trusted Publisher is
   `ThreeMoonsLab/agents-shipgate`, spelled exactly so, with workflow
   `release.yml` and environment `pypi`. No check in this repository can read
   that setting, and a wrong one fails only once the tag is pushed; see
   [Deployment prerequisites](#deployment-prerequisites).
   The change that sets the version regenerates with
   `python scripts/generate_schemas.py` and then runs
   `python scripts/generate_schemas.py --pin`, which pins in
   `scripts/published_schema_pins.json` every `docs/*-schema*.json` the tag
   will publish. While the version has no tag,
   `tests/test_published_schema_freeze.py` fails until every one is pinned, so
   nothing reaches the tag unpinned. A version bump changes no schema document
   (#1044). If the generator refuses because one would change, either a model
   changed a published file, which needs a successor schema version, or the
   installed pydantic is not the locked one.
4. Push the tag: `git tag v0.16.0 && git push origin v0.16.0`.
5. The `verify` job runs unattended.
6. Approve the `pypi` environment gate on the `publish` job, using the readiness
   summary as the evidence.
7. Confirm the GitHub Release is published (not draft) with all assets and the
   changelog section as its body, and that the `provenance` job passed, then
   run the fan-out checks in [`distribution.md`](distribution.md).
8. **Only now, move the published-release constants.**
   `LATEST_PUBLISHED_VERSION` and `LATEST_PUBLISHED_CONTRACT_VERSION` in
   [`src/agents_shipgate/published_release.py`](../src/agents_shipgate/published_release.py),
   then `.well-known`'s `release_status.latest_release` and every other surface
   that names the newest release — `tests/test_public_surface_contract.py`
   fails once per file until each does, so the suite enumerates them for you.
   That includes the `rev: v<version>` of every pre-commit example
   (`.pre-commit-hooks.yaml`'s header, `docs/integrations.md`,
   `examples/pre-commit/README.md`) and the tag in every zero-install detector
   URL (the README, the quickstart, `llms.txt`, `.cursorrules`, `.well-known`,
   `docs/zero-install.md`, `docs/ai-search-summary.md` and the detector's own
   docstring, #1032): `tests/test_distribution_surface_parity.py` sweeps the
   whole repository for both, so a new one is enumerated the same way.
   Two surfaces are measurements rather than pins, and are re-taken on the
   published build installed from PyPI into a clean virtualenv outside any
   checkout. The first is the README and quickstart `diff` answers: run that
   build's `diff` on the fixtures `tests/test_host_diff_entry_docs.py` builds,
   and record each normalized answer's digest in its `_PUBLISHED_ANSWERS` and
   the release in `_PUBLISHED_ANSWERS_VERSION`, which the test holds to the
   newest release. A page that calls its quotes published output may quote
   only recorded answers. A page that calls them not yet released must name
   the newest release it compares them with and quote at least one answer
   that release does not print. The record, not the version string, is what
   tells the two builds apart: until its next version bump this tree prints
   the published version on its reference lines. The second is the pilot
   ledger's route readiness dry run, which `tests/test_design_partner_pilot.py`
   holds to the newest release on its `Published build measured` line.
   The bundled prompts and CI recipes are re-rendered by the package's own
   renderer, never hand-edited: their hashes move in
   `tests/test_agent_instructions_renderers.py`, and the renders the new tag
   carries are appended to `prior_render_sha256` in both
   `adoption-kits/*/.agents-shipgate-kit-metadata.json` files, so an
   unmodified install still upgrades. No test enumerates prose that calls the
   new release or its contract unreleased — `unreleased`, `not yet released`,
   `until <version> is published`, in docs and in `src/` comments that justify
   extending a contract in place — so search for it; at `1.2.0` it was in
   `docs/agent-contract-current.md`, `docs/application-comparison.md`, the
   README and `schemas/contract.py`, and at `1.3.0` in `llms.txt`,
   `docs/ai-search-summary.md`, a `STABILITY.md` migration note ("has not
   shipped in a tagged release") and the quickstart's source-only Action route.
   Search, too, for excerpts a page attributes to the previous release, such
   as "The published `v<previous>` release renders this excerpt".

   The two constants govern ordinary/source/preview adoption: the `uses:`
   pin in the workflow it generates, the runner pins in the bundled adoption
   prompts, the `shipgate_version` the bundled CI recipe installs. Moving them
   *before* the tag exists is the failure they guard against (#506) — a
   generated workflow that names a ref GitHub cannot resolve fails the
   adopter's job before any step runs. A stamped candidate wheel generates its
   own immutable source SHA independently; updating main later cannot and need
   not repair that frozen wheel. Bundled prompt pins retain their explicit
   published-contract-floor diagnostics until this post-publication update.

   `LATEST_PUBLISHED_CONTRACT_VERSION` is the `CONTRACT_VERSION` the new tag
   emits, not the tree's. When it lands below
   `MINIMUM_CONTROL_CONTRACT_VERSION`, the adoption prompts say so in the same
   breath as the pin rather than quietly promising a floor the pinned build
   does not report.

## The advisory release channel

**Policy: `release-evidence-policy-decision.md`
[§ Amendment 5](release-evidence-policy-decision.md#amendment-5--the-advisory-line-may-publish-a-v-release),
decided 2026-09-13 (#648).** An advisory release is an ordinary `v*` tag and
PyPI version that makes no qualified blocking claim. It shares every
publication job with the qualified line; it differs in what verification
proves and in what the release carries.

| | Qualified release | Advisory release |
|---|---|---|
| Declared in `.github/release-channels.json` as | `qualified` | `advisory` |
| Verification workflow | `release-verify.yml` | `release-advisory-verify.yml` |
| Mandatory rehearsal | `release-rehearsal.yml` | `release-advisory-rehearsal.yml` |
| Wheel published | the signed, qualified wheel | the wheel Release Engine Smoke exercised |
| Bound to the tagged source by | `verify_wheel_provenance.py --qualified` | `verify_wheel_provenance.py --exercised` |
| Assets besides the wheel and manifest | SBOM, provenance, `safety-qualification.json` and its bundle | SBOM, provenance, `advisory-statement.json` |
| Signed by the release | wheel, SBOM | wheel, SBOM, advisory statement |

To cut one:

1. Land a reviewed change declaring the version `advisory`. Once a tag for a
   version exists, its entry cannot change. The same change writes the
   release record `docs/changelog/<version>.md`, which states the
   application review count exactly as step 1 of
   [§ Cutting the release](#cutting-the-release) describes (#908).
2. Dispatch **Release Engine Smoke (unqualified)** on the release commit. Its
   wheel is the one that will be published.
3. Dispatch **Advisory Release Rehearsal** on the same commit.
4. Tag, and continue from step 4 of [§ Cutting the release](#cutting-the-release).

The advisory statement cites the newest successful Release Engine Smoke run for
the commit. Re-running the smoke after the rehearsal therefore changes the
tagged manifest, and `stage` refuses because it no longer matches the rehearsed
one. Rehearse again.

## The unqualified preview channel

**Admissibility finding: `release-evidence-policy-decision.md`
[§ Amendment 2](release-evidence-policy-decision.md#amendment-2--the-unqualified-preview-channel),
approved 2026-09-02.** Read it before touching this: it records the five
conditions the channel is admissible under, and the cases that would have made
it inadmissible.

A preview exists so merged work is installable while a release is blocked. It
is **not a release**, and every property below is load-bearing rather than
descriptive:

| | |
|---|---|
| Workflow | `release-preview.yml`, `workflow_dispatch` only, with a mandatory `reason` |
| Precondition | a successful `ci.yml` run for the exact `github.sha` |
| Version | `<pyproject version>+preview.<date>.g<short sha>` — a PEP 440 **local** segment, which public indexes must refuse |
| Ref | `preview-<version>`, outside the `v*` trigger namespace |
| Assets | the wheel, and nothing else |
| Marked | `--prerelease`, so it is never `Latest` |
| Authority | `contents: write` in the job that runs no candidate code; `contents: read` in the job that builds. No `id-token` anywhere |

To cut one, dispatch **Release Preview (unqualified)** against the commit and
give the reason. It appears under the newest qualified release, labelled as not
one.

**It does not reset the cadence metric, and that is deliberate** —
`release_cadence.py` counts `v*` release tags only. A channel that suppressed
the signal which justified its existence would be worse than not having one.

Three things a preview can never become:

- **Release evidence.** `stage` locates the mandatory rehearsal by workflow
  file (`release-rehearsal.yml`), so a preview run is invisible to it.
- **A PyPI upload.** The local version segment is refused by the index at the
  API, and no job in the file holds `id-token: write`.
- **A qualified artifact.** It ships no `safety-qualification.json`, and
  `verify_safety_qualification_release.py` rejects it on both the missing
  artifact and `tag == v<version>`. The negative controls are in
  `tests/test_release_pipeline.py` § #491.

## Recovery

PyPI uploads are **immutable**. A version can never be replaced, so recovery is
about completing an interrupted transaction, never about retrying it blindly.

The publication job is ordered so that the recoverable state is the likely one:
the draft GitHub Release, carrying every authoritative asset, is created
*before* the PyPI upload.

### Publication succeeded, finalisation failed

This is the case the ordering is designed for. PyPI holds the version and a
**draft** GitHub Release holds the wheel, SBOM, signatures, qualification
artifacts, provenance record, and candidate manifest.

**PyPI's index lag is absorbed, not recovered from.** The index lists an upload
only after a delay. Every release from 1.0.0 to 1.3.0 failed here because its
first read, 16–20 s after the upload, still found the version `absent`, and
each was finished by re-running the failed job two to seven minutes later.
`finalize` now runs `pypi-state --require-published --absent-retry-seconds 300`.
While the index reads `absent`, it reads again, backing off from 10 s to a
minute, for at most five minutes, and logs when the version appeared. Only
`absent` is waited out: `published_divergent`, an unreachable index or a
malformed answer fails on the read that sees it, and the wait ends in a pass
only on `published_identical`, judged as strictly as below. A normal release
needs no re-run.

If the version is still `absent` after five minutes, the step fails with
"still absent from the index". Before re-running, check the index from a
checkout against the draft's wheel:

```bash
gh release download <tag> --pattern '*.whl' --dir draft-wheel
python3 scripts/release_publication.py pypi-state --wheel draft-wheel/<wheel filename>
```

`published_identical` means the index has caught up: re-run the failed jobs
with `gh run rerun <run-id> --failed`. `absent` means it has not; check again
later rather than re-running into the same bound. `published_divergent` is not
lag; see
[the index holds different bytes](#the-index-holds-different-bytes-for-this-version).

For any other failure, re-run the workflow. It is idempotence-aware:
`scripts/release_publication.py pypi-state` classifies the index as
`published_identical`, the upload step reclassifies it the same way and skips
the upload, and the run proceeds to asset validation and finalisation.

`published_identical` is deliberately strict — it requires the index to hold
*exactly one* unyanked wheel with the expected filename and digest. A version
that also carries a divergent sdist, a second wheel, a renamed file, or a
yanked record is **not** treated as identical, because skipping the upload and
finalising over it would ship a release this pipeline never verified.

A re-run also never mutates an already-published GitHub Release. `stage`
downloads the published assets, proves they are the verified ones, records
`release_state=published`, and **`publish` and `finalize` do not run at all**.
Re-signing would mint fresh, non-reproducible Sigstore bundles and replace the
public attestations for no benefit; clobbering assets would replace public bytes
that immutable PyPI can no longer be made to match.

Because that declaration makes both signature-verifying jobs skip, the **body**
is checked there too, not only the assets. Release notes stay editable after
publication and nothing else re-reads them, so a re-run over a release whose
text was changed afterwards would otherwise certify it. A divergent body fails
the run rather than being rewritten — mutating a published release is exactly
what this branch refuses to do — and the fix is to restore the changelog section
by hand, or to investigate who edited it.

The index is also reclassified *inside* the publish attempt rather than reusing
the decision `stage` made before environment approval. A stale `absent` would
otherwise make "Re-run failed jobs" retry an immutable version and never reach
recovery.

Before undrafting, `finalize` downloads every remote asset and re-derives it
against the trusted manifest digest — closed-world apart from the two signature
bundles, which are themselves verified against the release workflow's Sigstore
identity. Asset *names* are not evidence: draft repair clobbers expected names
but leaves unlisted ones behind, and an asset can be replaced during the
approval window.

**Do not undraft by hand.** `gh release edit --draft=false` performs none of the
checks above, and a draft that was checked once can change before the command
runs. Re-running `finalize` is the only supported way to finish: it downloads
the assets again, verifies them, the signatures, the notes and the tag against
the verified candidate, and only then undrafts.

If the run can no longer be re-run (GitHub keeps a run re-runnable for 30 days),
or its candidate manifest is unavailable, stop. Leave the release a draft: PyPI
already serves the version, so it stays installable. Then cut the next patch
version through the full pipeline. Do not finish this one without verification.

### Publication succeeded, provenance check failed

`publish` uploaded the wheel and the `provenance` job failed. **The release is
already public:** PyPI serves this version, and `finalize` does not wait on
this job, so the GitHub Release is published or about to be. Nothing about the
version can be repaired in place. PyPI accepts an attestation only with a
file's upload, and the file cannot be uploaded again. What to do depends on
how the job failed:

- **"still serves no provenance" after five minutes.** First rule out lag.
  Read the endpoint a few minutes later, and re-run the failed job with
  `gh run rerun <run-id> --failed` once it answers 200:

  ```bash
  curl -sS -o /dev/null -w '%{http_code}\n' \
    "https://pypi.org/integrity/agents-shipgate/<version>/<wheel filename>/provenance"
  ```

  If it stays 404, the upload carried no attestation. It was not rejected:
  PyPI rejects the whole upload when an attestation does not verify. Find the
  cause in the `publish` log (the signing step, and the files `uv publish`
  named), fix it, and ship the next version through the full pipeline. This
  version keeps no PyPI provenance. Its wheel still verifies against the
  Sigstore bundle on the GitHub Release, which names the release workflow's
  identity.
- **HTTP 403.** PyPI has switched attestations off. While they are off, PyPI
  accepts uploads and drops their attestations. Re-run the job once PyPI turns
  them back on; a 404 then means the case above.
- **Any other HTTP status, an unreachable endpoint or a malformed answer.**
  Not waited out, by design. Re-run the job later.
- **A publisher that names no environment.** The upload went through a PyPI
  Trusted Publisher that was not scoped to the `pypi` environment. Whether
  that is only a configuration gap depends on who
  uploaded, so read the `publish` log of every attempt of this run first:
  - If an attempt ran `uv publish` and uploaded, **and** PyPI has no
    environment-scoped publisher for this project, it is a configuration gap,
    not a compromise. This run's gated `publish` job made the upload through
    the only publisher there is. Scope the publisher to `pypi` on PyPI (see
    [Deployment prerequisites](#deployment-prerequisites)) before the next tag.
    This version keeps provenance that names no environment.
  - If no attempt uploaded, the file was already on PyPI when `publish` ran:
    every attempt logged "Index already holds these exact bytes" instead of
    running `uv publish`. Handle it as the next case: someone other than this
    run's `publish` job uploaded it.
  - If PyPI also has a publisher scoped to `pypi`, handle it as the next case.
    PyPI prefers the environment-scoped publisher when the token's environment
    matches, so an upload from the gated `publish` job would have named
    `pypi`. One that names none came from somewhere else.
- **Provenance that names another repository, workflow, environment, file or
  digest.** This is not lag, and not a defect in this workflow. PyPI accepts
  attestations only from the publisher making the upload and only about the
  uploaded file, so this version on PyPI was not uploaded by this workflow from
  the verified bytes. Treat it as a possible compromise of the publishing
  identity: stop, cut no further release, and follow
  [`SECURITY.md`](../SECURITY.md). Yanking the version is the owner's call.

In every case, leave the published release body alone. It is bound to the
changelog digest, and a re-run of the workflow checks it. Record the gap in the
tracking issue and in the next release's changelog instead.

### Publication failed

Nothing was uploaded. Fix the cause and re-run the `publish` job; the state
check returns `absent` and the upload proceeds normally.

That holds only when the cause is outside the tagged commit: an approval, a
transient Sigstore, GitHub or PyPI outage, or a PyPI-side setting. **A failure
whose fix is a change to the workflow or a lock cannot be retried**, because a
re-run executes the same `release.yml` and installs the same
`constraints/release-publish.txt` from the tagged commit. Two such failures are
new with the publish attestation:

- the `Sign the PEP 740 publish attestation` step erroring (the signer, its
  lock or its invocation); or
- the upload answered HTTP 400 `Invalid attestations supplied during upload`.

There is deliberately no switch to upload without an attestation. Fix it on the
branch, then cut the next version and tag it, as under
[Verification failed](#verification-failed). Nothing reached PyPI, so the
failed version number is not consumed there, but its tag is protected and stays
where it is. Delete or clearly mark its draft release.

A 400 can also come from PyPI's side of the comparison. PyPI checks the
attestation's identity against the Trusted Publisher it stores, and
`pypi-attestations` compares the workflow URI it builds from that publisher
case-sensitively. A publisher whose repository is stored as anything but
`ThreeMoonsLab/agents-shipgate`, spelled exactly so, fails every upload that
carries an attestation. Correct the publisher on PyPI, then re-run `publish`:
the tagged commit was not the cause.

### The index holds different bytes for this version

`pypi-state` exits non-zero with `published_divergent` and publication stops.
This means the version was uploaded from a different artifact — possibly a
partially-completed earlier attempt with a different wheel.

**Do not attempt to republish; PyPI will not accept it.** Cut a new patch or
pre-release version, re-run qualification against the new wheel, and tag again.
Delete or clearly mark the stale draft release so the wrong assets are not
mistaken for the shipped ones.

### Verification failed

Verification does not publish a release or upload a distribution. Inspect any
earlier attempt before assuming that nothing was published. A transient failure
with an unchanged candidate can be retried against the same tag and commit.

A `Dependency audit` step that exits `2` could not establish complete coverage,
most often because PyPI's advisory service did not answer. The step fails
closed. The cause of an outage is in the step's log, where pip-audit prints it.
`evidence.json` in the `release-dependency-audit` artifact records pip-audit's
exit code and, when pip-audit wrote no report, only that the report is
missing. Otherwise it lists the pins that were skipped, unsupported or not
installed as locked. With an unchanged candidate a service outage is a
transient failure. Exit `1` means a pinned package has a known advisory, and
updating the lock changes the source.

The artifact contains the evidence produced by the audits that ran. If the
test-and-build audit fails, the publishing audit is skipped and the artifact
has no evidence for that subject.

If fixing the cause changes the source, fix it on the branch, cut a new version
and use a new tag. Rebuild and refresh the qualification, signing and rehearsal
evidence affected by the new candidate identity before tagging. Do not move or
delete the failed tag, or weaken the tag ruleset to reuse it: the `v*` protection
applies before publication as well as afterward. The failed run remains linked
to the source it actually verified.

## Deployment prerequisites

Some windows in this pipeline cannot be closed by code in this repository, and
the workflow does not pretend otherwise. Each item below is a **repository or
organisation setting**; without them the corresponding check is detection after
the fact rather than prevention.

| Prerequisite | What it closes | Residual without it |
|---|---|---|
| Ruleset on `v*` forbidding tag **updates and deletions** | A tag moving between verification and any later step | The re-peels detect a moved tag, but only at the next checkpoint. Between the last peel and `uv publish`, a move publishes immutable candidate A while the public tag resolves to B |
| **Immutable releases** enabled | Post-publication mutation of release assets | A `contents: write` actor can replace assets after finalisation, and nothing in this workflow runs again to notice |
| **Restricted release-write authority** (few actors, protected environment) | Concurrent mutation during finalisation | Remote verification and undrafting are two API calls. Another writer can replace an asset or add one in between, and the undraft publishes the changed server-side set |
| Protected `.github/workflows/**` and `.github/release-trust-roots.json` (CODEOWNERS or ruleset) | Changes to the pipeline and its trust roots landing unreviewed | Workflow logic is candidate-controlled at the tag, so review is the control that makes it trustworthy |
| `pypi` environment reviewers, independent of the release initiator | Unattended publication | Approval becomes a formality |
| PyPI Trusted Publisher scoped to the `pypi` environment — **owner pre-flight: confirm on PyPI before tagging** | An upload, with or without an attestation, from a job of `release.yml` that skipped the environment's reviewers | The `provenance` check fails, but only after the version is public on PyPI; see [Publication succeeded, provenance check failed](#publication-succeeded-provenance-check-failed) |
| PyPI Trusted Publisher repository stored as exactly `ThreeMoonsLab/agents-shipgate`, workflow `release.yml` — **owner pre-flight: confirm on PyPI before tagging** | An attestation that cannot match the publisher | `pypi-attestations` compares the workflow URI case-sensitively, so a different spelling fails the upload with HTTP 400 and nothing is published; see [Publication failed](#publication-failed) |

### Effective configuration observed — 2026-09-09

[#573](https://github.com/ThreeMoonsLab/agents-shipgate/issues/573) owns the
effective platform controls. This dated, authenticated API observation is not
an assertion that settings cannot change; read them back before release.

| Surface | Observed setting | Remaining release obligation |
| --- | --- | --- |
| Repository immutable releases | Enabled under the repository owner's authorization; `GET /repos/ThreeMoonsLab/agents-shipgate/immutable-releases` returned `enabled: true`, `enforced_by_owner: false` after the enable request | Repository-level enablement is not organization-enforced policy, a retroactive lock on old releases or an exercised publication transaction. Verify draft/stage/finalize compatibility on the actual candidate. |
| Release tags | Active repository ruleset [Protect release tags (22726019)](https://github.com/ThreeMoonsLab/agents-shipgate/rules/22726019): target `tag`, include `refs/tags/v*`, no exclusions, rules `update` and `deletion`, no bypass actors; authenticated read-back returned `current_user_can_bypass: "never"` | This establishes the configured pre-publication update/deletion boundary. It has no creation rule and does not establish restricted tag creators or release writers. Remote refusal testing, actual recovery ownership and final-candidate compatibility remain open. |
| Main workflow/trust-root changes | The main ruleset requires a PR, but zero approving reviews, no code-owner review, no stale-review dismissal, no last-push approval and no required-status-check rule; its bypass-actor list is empty | These settings do not establish independent review of workflow or trust-root changes. Verify the effective policy, including any inherited rules, rather than inferring it from a PR existing. |
| Publication environment | `pypi` has one required reviewer, `prevent_self_review: false` and `can_admins_bypass: true` | Confirm actually independent eligible reviewers and the named, reviewed recovery/bypass arrangement before changing this boundary or claiming it satisfied. |

The repository immutable-release setting and release-tag ruleset were changed
under the repository owner's authorization for this checkpoint.
The [GitHub API](https://docs.github.com/en/rest/repos/repos#enable-immutable-releases)
enable request completed, followed by the read-back above. GitHub documents
that [immutability applies to future releases](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/establish-provenance-and-integrity/prevent-release-changes).
Existing releases were not re-published, and no production tag/asset mutation
or dummy publication was used as a test. The current pipeline's draft-first,
validate-then-finalize order is consistent with that model; this source review
does not replace an exercised candidate publication/recovery path.

The tag ruleset was created and read back through the
[repository ruleset API](https://docs.github.com/en/rest/repos/rules#create-a-repository-ruleset).
The listing with `includes_parents=true` returned only `Protect main` (15704163)
and `Protect release tags` (22726019), both active repository rulesets. The 13
existing `v*` ref names, object types and object SHAs were identical before and
after creation. No existing release tag was moved/deleted as a refusal probe.
New version tags remain creatable under existing repository access; `preview-*`
refs are outside this rule. Policy editors can still change the ruleset, so an
empty bypass list is not proof that administration is immutable or independently
reviewed. Re-read both the ruleset and its inherited-policy listing before
release; a configured rule is not an exercised remote refusal or publication.

#573 remains open for the missing protections and effective-policy/refusal
evidence. #494 retains accepted operating/recovery duties and #509 retains the
independent qualification signer. No reviewer, signer, writer, emergency actor
or personal access claim is supplied by enabling these protections.

### Main CI merge requirements — 2026-09-10 UTC

The later #573 checkpoint adds required CI to the existing
[Protect main ruleset (15704163)](https://github.com/ThreeMoonsLab/agents-shipgate/rules/15704163).
The authenticated update and read-back retained its `refs/heads/main` scope,
empty bypass list and all four existing rules, including every PR-review
parameter. The only addition was `required_status_checks`:

| Existing workflow | Required check contexts |
| --- | --- |
| CI | `test`, `suite (1)`, `suite (2)`, `suite (3)`, `coverage`, `windows-launcher`, `clean-checkout-launcher` |
| Agents Shipgate | `verify` |
| Agents Shipgate Self Dogfood | `verify-self` |

All nine entries use `integration_id: 15368`, the `github-actions` App observed
on the successful PR #624 check runs at
`1c949f63724d9b5da53352f9cc028dcd4c5bafd8`. The three workflows run on PRs
without path filters. `release-tag-consistency` is main-only and is not a PR
requirement. Each shard is required separately, so a failed shard cannot hide
behind a skipped dependent coverage job.

`strict_required_status_checks_policy: true` requires testing against the
current base; after main advances, refresh the PR branch and its checks.
`do_not_enforce_on_create: false` adds no creation exception; the rule matches
main, not contributor branches. The [effective branch-rule API](https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch)
returned the same nine entries and flags for main under ruleset `15704163`.
The inherited-policy listing still contained only Protect main and Protect
release tags; tag protection and immutable-release enablement remained in place.

This closes the missing required-check configuration recorded in the earlier
checkpoint, **not independent workflow review**. App binding identifies the
check producer, not a workflow path, event or trusted workflow contents.
[GitHub accepts successful, skipped or neutral check conclusions](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches#require-status-checks-before-merging);
a required name alone does not prove its test ran. Both Shipgate jobs retain
their advisory human-review routing. Main still requires zero approving reviews,
and publication reviewer independence remains unresolved. A policy editor can
still change these settings. No failed merge, tag mutation or publication was
attempted as a refusal test.

Re-read the effective main rules and expected App/context names before release.
A job rename needs a reviewed ruleset transition while the existing required
contexts still report; otherwise the renamed job can leave PRs waiting forever.
These settings do not supply a signer, recovery owner, qualified candidate or
the remaining #573 release evidence.

### Repository security controls

[#1156](https://github.com/ThreeMoonsLab/agents-shipgate/issues/1156) makes
these four settings **required repository state**. They guard the repository a
release is cut from and the private route a reporter uses, not a step of the
pipeline. Each is the repository owner's switch: no workflow or script here
turns one on, and a pull request cannot. Read each back with the read-only
command beside it, and re-read them before a release with the other settings in
this section.

| Control | What it closes | Required reading | Read-only verification |
| --- | --- | --- | --- |
| Secret scanning | A credential already in the repository's history going unnoticed | `enabled` | `gh api repos/ThreeMoonsLab/agents-shipgate --jq .security_and_analysis.secret_scanning.status` |
| Push protection | A push that carries a recognised credential reaching the repository | `enabled` | `gh api repos/ThreeMoonsLab/agents-shipgate --jq .security_and_analysis.secret_scanning_push_protection.status` |
| Dependabot security updates | A locked dependency with a published advisory waiting for the weekly version update | `enabled` | `gh api repos/ThreeMoonsLab/agents-shipgate --jq .security_and_analysis.dependabot_security_updates.status` |
| Private vulnerability reporting | The only private route being one mailbox; it turns on the form [SECURITY.md](../SECURITY.md#reporting) links | `true` | `gh api repos/ThreeMoonsLab/agents-shipgate/private-vulnerability-reporting --jq .enabled` |

GitHub returns `security_and_analysis` only to a repository admin or an
organization owner or security manager. For anyone else the block is absent and
`--jq` prints `null`, which is not a reading. Dependabot security updates also need Dependabot
alerts, whose read-back is `gh api -i repos/ThreeMoonsLab/agents-shipgate/vulnerability-alerts`:
`204 No Content` when they are on, `404` when they are off.

**Observed 2026-12-11** after activation. The repository API reported
`enabled` for secret scanning, push protection and Dependabot security updates.
The private reporting endpoint returned `enabled: true`. The automated security
fixes endpoint also returned `paused: false`. These replace the four negative
readings from 2026-11-15. Recheck before release. This observation establishes
the settings only. Confirm response coverage and recovery separately under
[#494](https://github.com/ThreeMoonsLab/agents-shipgate/issues/494).

[`.github/CODEOWNERS`](../.github/CODEOWNERS) names the owner account
(`pengfei-threemoonslab`) for the release's trust roots: the workflows and the
composite action, `action.yml` and the scripts it runs, the pre-commit hook
definitions, the trust-root and channel records, the scripts the release
workflows run and the script modules those import, the dependency locks, build
configuration and Dependabot rules, the manifests behind the required `verify`
and `verify-self` checks, `SECURITY.md`, and the file itself.
`tests/test_release_pipeline.py` fails when one of them, a script a
`release*.yml` workflow or an action starts running, or a script module one of
those imports has no owner. The file assigns review; it **gates nothing** while
the main ruleset requires no code-owner review ([§ Effective configuration observed](#effective-configuration-observed--2026-09-09)).
Requiring it is #573's ruleset change. `gh api repos/ThreeMoonsLab/agents-shipgate/codeowners/errors`
lists rules GitHub cannot apply; an empty `errors` array is the read-back.

### The limit worth stating plainly

The workflow that runs for a tag is **the workflow at that tag** — it is part of
the candidate. The publication job is hardened as far as this repository can
harden it: it holds `id-token: write` and nothing else, checks out no
repository code, installs only a hash-locked closure with `--require-hashes`,
and classifies the index with `curl` and `jq` rather than a fetched helper.
That removes candidate *code* from the token-bearing job. It does not make the
job's own YAML a separate trust root, and no arrangement of files in this
repository can. Branch/tag protection and review of `.github/**` are what
supply that boundary.

## Required configuration

Qualification configuration is split by trust level: **what authenticates the
evidence** lives in reviewed code, and only **where the evidence lives** is
mutable.

### Trust roots — reviewed code

`.github/release-trust-roots.json` holds the two values that authenticate the
signed qualification artifact:

| Field | Value |
|---|---|
| `signer_identity` | Exact Sigstore certificate identity of the qualification promotion job |
| `oidc_issuer` | Trusted OIDC issuer, normally `https://token.actions.githubusercontent.com` |

These must **not** be variables. An actor able to set variables could otherwise
substitute fabricated qualification evidence *and* replace the identity that
vouches for it, in a single step with no diff to review. Source-to-wheel
binding does not compensate: that attack reuses the legitimate wheel and forges
only the safety claims about it.

The signer identity remains `CHANGE_ME`; the OIDC issuer is already
`https://token.actions.githubusercontent.com`. The release **fails closed**
while either value is unset rather than defaulting to something permissive.
Changing either is a trust-root change and is reviewed as one.

### Artifact locations — repository variables

| Variable | Value |
|---|---|
| `SAFETY_QUALIFICATION_WHEEL_URL` | HTTPS URL for the exact qualified wheel |
| `SAFETY_QUALIFICATION_WHEEL_FILENAME` | Safe wheel basename |
| `SAFETY_QUALIFICATION_JSON_URL` | HTTPS URL for the qualified JSON artifact |
| `SAFETY_QUALIFICATION_SIGSTORE_BUNDLE_URL` | HTTPS URL for that artifact's Sigstore bundle |

These are read by the verification job, which deliberately runs without an
environment so it can run unattended, so they live at **repository** scope.
Leaving them mutable is safe precisely because they are only *locations*:
pointing one somewhere else fails either the signature check against the
committed trust root or the source-to-wheel provenance gate.

None of the four are currently set. Until they are, the release stops at
**Require configured qualification artifact locations**.

## Operational ownership and access recovery

[#494](https://github.com/ThreeMoonsLab/agents-shipgate/issues/494) owns actual
responsibility acceptance and a non-publishing tabletop. The inventory below
names operative interfaces, not secret values or a claim that access works.
Confirmed custodians and recovery evidence are still outstanding as recorded
in [MAINTAINERS.md](../MAINTAINERS.md#responsibilities).

| Interface | What the responsible person must confirm | Recovery boundary |
| --- | --- | --- |
| GitHub repository/organization access, `v*` tag rules and release-write actors | Actual administrator/release custodians, permitted writers, inherited rules and emergency-bypass responsibility | Recover through the provider's established account/organization process. No backup identity or bypass permission is granted by this document; #573 must verify effective controls after recovery. |
| Protected GitHub `pypi` environment | Actual configuration custodian, eligible independent reviewers and absence coverage | An unavailable required reviewer holds publication. Self-review or an agent-created review cannot substitute for independent approval. |
| PyPI Trusted Publisher mapping for `agents-shipgate` | The actual PyPI project custodian and mapping to this repository/workflow/environment | Verify provider-side ownership and restore/revoke the mapping through that custodian. This workflow uses OIDC; do not invent a long-lived PyPI upload token as a fallback. |
| Ephemeral `GITHUB_TOKEN` / `${{ github.token }}` and the publication job's OIDC permission | Who can authorize workflow/settings changes and stop affected runs | Tokens are issued for jobs, not an undocumented shared recovery credential. Contain a compromised run/mapping with the authorized platform custodian, then re-establish reviewed access and evidence before rerunning. |
| `.github/release-trust-roots.json`: `signer_identity`, `oidc_issuer` | The independent promotion owner, exact certificate identity and reviewed issuer; `signer_identity` is still unresolved | A missing/compromised signer holds publication. Recover the independent signing path and review any trust-root change; do not replace it with the release initiator or a mutable variable. No persistent Sigstore private-key custodian is assumed. |
| `SAFETY_QUALIFICATION_WHEEL_URL`, `SAFETY_QUALIFICATION_WHEEL_FILENAME`, `SAFETY_QUALIFICATION_JSON_URL`, `SAFETY_QUALIFICATION_SIGSTORE_BUNDLE_URL` | Actual content-location custodian and the exact signed handoff from #509 | These are locations only. Relocation still needs signature, policy and exact-wheel validation. A new location does not authenticate replacement evidence. |
| `security@threemoonslab.com` and account/contact recovery | Actual mailbox custodian, accepted acknowledgment capacity and available absence route | No alternate contact is confirmed. Keep reports private and hold any release decision that depends on unavailable security review. Record failed contact/access attempts honestly. |

Record custodian acceptance and recovery references through the existing #494
review. Keep private recovery links, codes, credential values and personal
contact details outside GitHub issues and committed artifacts. The public record
should establish which role can act and which evidence was checked; it need
not expose account-recovery material. The existing [deployment prerequisites](#deployment-prerequisites)
remain #573's effective-settings obligation, while #509 supplies the independently
authenticated qualification identity and bytes.

### Non-publishing tabletop

The responsible people walk these cases with the existing runbook and read-only
platform/evidence inspection. Do not mutate production tags, releases, uploads,
trust roots or account permissions to prove that a stop works.

| Case | Expected decision and evidence to inspect |
| --- | --- |
| Required reviewer or independent signer unavailable | Hold publication; identify the actually accepted alternate, if any, and prove its eligibility/independence. If none exists, record an unresolved dependency. |
| Repository, PyPI or mailbox access lost | Identify the actual custodian and established provider recovery path. Record whether that person can initiate recovery without publishing codes or claiming an unexercised recovery succeeded. Recheck #573 controls before release resumes. |
| Qualification signer or evidence integrity in doubt | Hold publication, contain the affected access through its real custodian, restore independently reviewed trust and obtain fresh trustworthy evidence for the affected inputs. Re-signing alone cannot rehabilitate untrusted measurements. |
| PyPI upload completed; GitHub finalization did not | Use [the existing identical-publication recovery](#publication-succeeded-finalisation-failed). Inspect the exact index, candidate, signatures, asset set, notes and live tag before any finalization; unavailable validation holds publication. |
| Candidate, workflow, policy or wheel changed | Invalidate the affected freeze, receipts, signatures and matching rehearsal. Repeat the owning steps against the new exact candidate; never restamp old evidence into current authority. |
| Security contact unavailable | Record the unresolved intake/absence duty and private follow-up path under SECURITY.md. A missing reply cannot be recorded as acknowledgment or completed security review. |

The legacy bare manual-undraft fallback in the recovery section is separately
tracked in [#618](https://github.com/ThreeMoonsLab/agents-shipgate/issues/618).
It is not validated 1.x recovery evidence. This tabletop requires the complete
current validation and independent authority; when either is unavailable, stop.
Repairing and exercising that fallback remains separate work.

For each case, retain in #494 or a linked non-secret record the date, source and
workflow revision, actual participants and accepted roles, scenario, inspected
evidence, expected stop/resume condition, observed result and unresolved owner.
Distinguish a document walkthrough from a successfully exercised recovery.
No tabletop, access recovery, owner acceptance or effective protection is claimed
by this procedure. Before closing #494, the owner must supply those results and
accept the 1.x response commitment (the 1.x support policy was accepted on
2026-11-15, in #1156); #572 links that evidence alongside #509's signing and
#573's platform controls.
