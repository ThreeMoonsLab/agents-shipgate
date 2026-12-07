# Implementation review for 0.1.0

Reviewed against main `664422bdd80f82d7175aa93378ed9e7274732d84`.
The runtime lives entirely in this optional integration. Its distribution-surface
entry is registered in the repository's existing documentation and parity test.
Existing core verification rules, signatures, policies, CI and agent instructions
are unchanged. A later revision added one CI job that runs this suite.

## Development stages

1. Defined a separate owner policy, immutable request scope, signed decision and
   persistent operation ledger. The policy explicitly permits the registered
   owner to be the author. Unknown review classes remain refused.
2. Implemented real WebAuthn registration and user-verifying assertions,
   GitHub App reads/merge execution, a receipt-validating engine adapter and a
   narrow MCP interface. Human enrollment has its own operator-held secret.
3. Exercised adversarial cases, corrected the findings below, built and installed
   the wheel into a fresh environment using the hashed dependency lock.

## Findings addressed during implementation review

- GitHub compare endpoints contain `...`. Path validation now rejects actual
  traversal segments while admitting this endpoint syntax.
- Boundary rows use `risk_level`. Eligibility now validates the real field,
  complete input coverage, pending action and an explicit review-class allowlist.
  Both boundary and verifier review items enter the signed request.
- A GitHub check name alone does not authenticate its result. Required checks
  are bound to App IDs, paginated completely and matched to active strict rules.
  Rules accepting any source are refused, so GitHub enforces the issuer at merge.
  Applicable ruleset configurations are also bound. The merge App cannot appear
  as a bypass actor for them.
- Approval can expire or be revoked during verification. The final reservation
  rechecks expiry, request state and the approving credential atomically.
  Deleting or replacing a passkey invalidates its unconsumed grants.
- A network timeout can hide a completed merge. Dispatched mutations are never
  replayed. Readback verifies the actual commit tree and parent history.
- Candidate symlinks could expose service files to a parser. Both Git trees are
  checked for symlinks and submodules before checkout and scanning.
- Trust in a report hash needs an authenticated producer. Evidence is produced
  locally by the separately installed pinned engine, whose current-control and
  receipt graph are validated. Requests accept no caller-supplied reports.
- A forged Content-Length must not defeat a body cap. HTTP middleware counts the
  received bytes as well as checking headers, Host, Origin and content type.
- Repository-wide regression caught the missing distribution registration and
  functions above the repository's complexity limits. The surface is now
  registered and validation/routing functions are split by responsibility.
  Neither the complexity limits nor their baseline was relaxed.

## Findings addressed after external review

- The bypass check read `bypass_actors`, which GitHub withholds from a token
  that cannot write the ruleset. An absent list passed. The service now requires
  `current_user_can_bypass: never` for its own token and refuses any listed actor.
- The squash commit title came from the PR title at merge time, outside the
  signed scope. The title and message are now signed, sent explicitly and
  compared with the observed merge commit.
- A merge GitHub did not perform could leave the ledger `dispatched` with no
  supported way out, blocking every later request. Token acquisition now
  precedes the reservation. 401 and 429 are definite refusals. A closed PR, a
  moved head, a different merge and an unmerged PR after the waiting period are
  recorded as `failed`. An unreadable outcome still decides nothing.
- New options cancelled the owner's outstanding challenge, which let a caller
  without a passkey block a revocation, and every posted decision spent a GitHub
  request before the challenge was looked up. Challenges are now authenticated
  and unstored, so none can be displaced, and the GitHub read follows the check.
- Agent calls waited on one lock inside the shared worker pool, so enough of
  them stopped the owner's endpoints from answering. They are refused while
  another verification or dispatch runs.
- The merge call could obtain a token after the reservation, and the base branch
  was last read during verification. The token and one more read of the PR now
  precede the reservation, and the merge call uses the token it is handed.
- The readback compared the commit title only. It compares the whole message.
  A closed PR or moved head is recorded only after two minutes, because either
  can be undone while a call is in flight.
- A response of an unexpected shape raised an internal error. It is a refusal.
  The ledger records a terminal event only when the transition happened. Old
  checkouts are removed. MCP tool names no longer contain dots.
- The up-to-date check used the PR's recorded base, which GitHub leaves in
  place when `main` moves. The branch tip is read, at preparation and again
  before the reservation. Merge queues and rules that disallow squash are refused.
- A revocation needed a GitHub read that any caller could exhaust, and that read
  ran before the passkey was checked. The passkey is verified first, and a
  revocation reads nothing from GitHub.
- A mismatching readback is recorded only two minutes after dispatch, because
  GitHub completes a merged PR's fields a moment after reporting the merge.
- The suite did not run in repository CI. The `owner approval` job runs it,
  with every install hashed, over a pinned pair of `main` commits.

Still open for the pilot and the operator: whether GitHub reports
`current_user_can_bypass` for an App installation as documented, whether GitHub
returns a supplied squash message unchanged, and whether the `owner approval`
job is added to the ruleset's required checks.

## Validation coverage

The integration tests use real WebAuthn verification and Ed25519 signatures with
test-only credentials. GitHub responses and merge effects are mocked. The
installed-engine test runs actual committed-tree verification twice over a
clean checkout, validates the receipt graph and compares evidence identities.
Only fetching is replaced with already-seeded Git objects in that test.

The core's existing human-review, review-request, control-contract and authorized-
execution regression tests were also run. The delivery bundle carries the
final validation results and test logs separately from this source document.

## Deployment limitations

This is a deployable candidate with tests on macOS and Python 3.12. The systemd
unit is a deployment example. A real Linux deployment, physical passkey ceremony,
GitHub App installation and end-to-end merge pilot remain operator validation.
The coding agent performed this implementation review. Independent security
review remains valuable before enabling production merges.

The integration suite has separate dependencies and a separate pytest entry
point. The repository's `owner approval` CI job installs the hashed lock in its
own environment and runs the suite, including the installed-engine test, on
every pull request. A deployment pipeline must still run the documented command
against the engine it deploys. Updating this service through itself is refused.

The service relies on an independently administered runtime and on GitHub's
strict branch protection remaining enforced. The REST merge API does not expose
an atomic expected-base condition. The signed operation therefore binds the
approved output tree and the documented up-to-date-base policy. The service has
no authority over an administrator who independently changes GitHub rules.
