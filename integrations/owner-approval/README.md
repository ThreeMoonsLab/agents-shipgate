# Agents Shipgate owner approval

Version 0.1.0 is an opt-in, separately deployed integration for one public GitHub
repository. A registered repository administrator can authorize their own PR with
a passkey. The service verifies the final PR again and performs one squash merge
through its GitHub App. Codex can prepare requests and follow execution over MCP.

This integration introduces an explicit `owner_authorization` policy. Its signed
decision identifies the service issuer, the registered owner and the complete
operation scope. The existing independent-reviewer `human_review_decision/v1`
evaluator and its author exclusion remain unchanged.

## Supported scope

- One configured public repository on github.com, same-repository PRs targeting
  `main`, one registered owner with current GitHub `admin` permission.
- The operator explicitly enables `allow_author_owner`. The author identity stays
  in the signed scope even when it equals the owner identity.
- The base is the current tip of `main`, read from the branch. A PR's own
  recorded base stays where it was when `main` moves and is not used. A ruleset
  with a merge queue, or a PR rule that does not allow squash, is refused.
- Head and base must be ready before preparation, with every configured check
  successful from its configured GitHub App. The active ruleset must require
  those checks pinned to their exact App IDs, strict up-to-date checks, and PRs.
  A required context accepting any source is refused. Every applicable ruleset
  must answer `current_user_can_bypass: never` to the merge App's own token. A
  missing answer is refused. GitHub returns a ruleset's `bypass_actors` only to a
  caller that can write the ruleset, which this App cannot, so an absent list is
  not treated as an empty one. When the list is returned it must be empty.
  A ruleset inherited from the organization is read through the repository's
  own endpoint. Confirm in the pilot that the App's read shows `always` once the
  App is added as a bypass actor; the check is only as good as that answer. Extra GitHub requirements still
  apply at the merge API, including any independent review requirement.
- Static verification may be `passed`, or have only non-blocking low/medium
  `SHIP-VERIFY-TRUST-ROOT-TOUCHED` review items. The boundary comparison may have
  only low/medium `SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` review rows.
  Both complete review sets are displayed and signed.
- Incomplete inputs, missing declarations, policy weakening, unsupported review
  classes, failed checks and a stopped boundary remain refused. A generic human
  approval cannot remove them. Changes to this service require external review.
- No fork, private repository, symlink/submodule input, stacked merge expansion, release upload, branch
  protection bypass, file editing or automatic conflict resolution is supported.

The service preserves static findings, release decisions and old control files.
Its `shipgate.owner_operation_control/v1` permits only `request_execution` through
this executor. It never grants a coding agent direct `gh pr merge` authority.
The service keeps one checkout, for the range it verified last.
The executor's versioned policy evaluates the real owner decision and all current
obligations together. `report_merged` becomes true only after an actual merge is
observed and its output tree is checked. Consumers of the old control contract
must not interpret this as a change to the old `permissions.merge` field.

## Deployment boundary

Deploy on a separate service account or machine that the coding agent cannot
read or modify. The service runtime, trusted engine, policy, SQLite ledger,
decision key, enrollment secret and GitHub App key all belong to that boundary.
Storing them in a different directory of the same unrestricted agent account
does not establish isolation. Agent-side credentials grant only request/query/
execute access. Do not also give that agent an unrestricted repository-admin
token and assume this service controls every possible merge path. The same holds
for any identity of the agent that satisfies the ruleset by itself: this service
refuses rulesets with bypass actors, so the ruleset cannot reserve merging for
the App, and a GitHub token that may merge can merge without this service.

Initial enrollment is an operator ceremony. The operator registers the stable
GitHub user ID and login, verifies that this is the intended owner, then delivers
the one-time bootstrap secret directly to that person. The person registers a
passkey through the HTTPS page with user verification required. The service
checks their current repository-admin status against GitHub. This version uses
that explicit provisioning boundary instead of GitHub OAuth login. The agent
must never receive the bootstrap secret or be allowed to reset enrollment.
The software authenticator in the tests is fixture data only.

## Install and configure

Use Python 3.12 or later. Build the wheel in an isolated build environment and
install the reviewed wheel in a service-owned environment. Install its locked
dependencies with hashes first.

```sh
python -m pip install --require-hashes -r requirements.lock
python -m pip install --no-deps agents_shipgate_owner_approval-0.1.0-py3-none-any.whl
```

Install a separately reviewed Agents Shipgate engine in a separate environment.
The engine is invoked with isolated Python, plugins disabled and a sanitized
environment. Candidate code, hooks and tests are never executed by this service.
Tests run in GitHub CI. The engine must support contract 42's receipt/current-
control graph and `check --format agent-boundary-json`. The implementation was
tested against the repository's 1.3.0 engine on the reviewed main revision.

Calculate the engine ID using the installed helper and the engine interpreter.

```sh
/opt/shipgate-engine/bin/python -I \
  /opt/shipgate-owner/lib/python3.12/site-packages/shipgate_owner_approval/engine_reader.py identity
```

Copy `config.example.json` to the protected service configuration directory and
replace every example identity. Repository IDs, GitHub user IDs, App IDs and
installation IDs are distinct. Obtain check App IDs from successful check runs
on the intended repository. Every active required context must be configured.
Pin the engine ID printed above. An engine change requires a reviewed policy
update. Keep the policy outside the repository being evaluated.

Create a dedicated GitHub App and install it only on the selected repository.
Its installation permissions are Contents write, Pull requests read, Checks
read and Administration read, plus GitHub's implicit Metadata read. No webhook,
Actions write, workflow-edit or ruleset-bypass permission is needed. Contents
write is broader than merge-only in GitHub, so its token remains inside this
service and the adapter exposes no generic write endpoint.

The operator creates an Ed25519 decision-signing key, a random agent token and a
separate random enrollment secret of at least 32 random bytes each. All config
and secret files must be owned by the service user with mode 0600. The state
directory must be owned by that user with mode 0700. Never commit these files.
After enrollment, remove `enrollment_secret_file` from configuration and restart.
Existing registration also prevents replacement through the public endpoints.
Key recovery is an external operator action and invalidates pending approvals.

Serve the loopback HTTP listener behind an HTTPS proxy at the configured exact
origin. Preserve Host and Origin, bound request bodies to 64 KiB, and rate-limit
public ceremony endpoints. The Origin check stops a browser on another site. It
does not authenticate a caller that writes its own headers, so the ceremony
endpoints are reachable by anyone who can reach the proxy. Such a caller can
obtain challenges but cannot answer one. Challenges are authenticated values
that the service does not store, so no number of them displaces the one the
owner is answering. Only a completed decision records its nonce, until it
expires. A restart ends outstanding challenges. The passkey response is verified
before the owner's GitHub role is read, so only the passkey's holder causes a
GitHub request. A revocation reads nothing from GitHub: it only removes
authority, and a GitHub failure or an exhausted rate limit cannot stop it.

Rate-limit `/agent/*` as well. One verification or dispatch runs at a time. A
second agent call is refused with `service_busy` instead of waiting, so agent
calls cannot occupy the worker threads that also serve the owner's revocation.
The execution that follows an approval waits its turn. The application disables CORS, verifies Host/Origin,
requires JSON for POSTs and serves its own scripts with a restrictive CSP.

```sh
shipgate-owner-approval --config /etc/shipgate-owner/config.json
```

`shipgate-owner-approval.service.example` shows a single-process systemd setup.
Place both installed environments under `/opt` for that example. Only the state
directory needs to be writable at runtime. Back up the ledger and audit records
in operator-controlled storage. The ledger's signatures authenticate decisions
and receipts, but the local event table alone is not tamper-proof against its
own administrator. This version has no organization-wide trust or delegation.
The `/identity` endpoint publishes the Ed25519 public key and its SHA-256 issuer
ID. Pin that key through the deployment operator before independently validating
audit signatures. An untrusted document carrying its own public key establishes
no trust. Rotate keys through the operator and retain old public keys for history.

## Codex connection and normal operation

Give Codex only the agent token, stored in an agent-owned mode-0600 file. Configure
its MCP server to run the installed `shipgate-owner-approval-mcp` executable.

```toml
[mcp_servers.shipgate_owner_approval]
command = "/absolute/path/to/shipgate-owner-approval-mcp"
args = ["--origin", "https://approve.example.com", "--agent-token-file", "/absolute/path/to/agent-token"]
```

The operator configures this outside candidate-controlled repo configuration.
The adapter implements newline-delimited stdio MCP with protocol 2025-03-26.
Its four tools are `review_prepare`, `review_status`, `merge_execute` and
`merge_result`. There is no approve tool. The names use only letters, digits and
underscores, the set every tool-calling client accepts.

1. Codex finishes changes and GitHub checks, then calls `review_prepare` with
   the PR number. The service fetches current metadata and independently verifies
   the exact committed range in its own checkout.
2. The owner opens the returned URL, inspects the full diff, hashes and all
   review items, and selects **Approve and merge automatically**. The passkey
   response proves user verification for a one-time challenge that the service
   authenticated for that exact request and action. The ledger records the
   challenge once a decision has used it.
3. The service signs the decision and schedules execution. Codex can also call
   `merge_execute` for an approved request, including after a service restart.
4. Execution verifies the signature, expiry, current owner role, policy, diff,
   rules, checks, engine and committed evidence again. Any changed scope causes
   refusal. The service never runs commands supplied by a request.
5. The executor obtains its GitHub token and reads the PR and the tip of `main`
   once more: still open, same base branch, same tip, head and title. It then atomically reserves the
   request, calls the synchronous GitHub merge API with that token, the exact
   approved head, squash method and commit text, and checks the observed merge
   commit, its complete message and its tree before producing a signed receipt.

The squash commit text is part of the signed scope. Its title is the PR title as
observed at preparation followed by ` (#N)`, and its message names the approved
head and tree. The service sends both to GitHub explicitly. GitHub's default
would take the title from the PR, which its author can edit after approval, and a
title such as `[skip ci]` changes what runs on `main`. A title edited after
preparation changes the scope and needs a new request. This replaces the
repository's configured default squash message for merges made by this service.
The readback compares the whole message. If GitHub alters a message it was
given, for example by adding a trailer, the merge is recorded `failed` without a
receipt; the pilot must show one clean receipt before this is relied on.

The merge API pins the head commit and nothing else. The base branch is read
immediately before the call, which leaves an edit of the PR the time of one
request. A merge into another branch in that time is refused at readback and
recorded as `failed`.

Approval validity defaults to 15 minutes and a passkey challenge to 3 minutes.
The default is a policy value, adjustable within the schema's explicit bounds.
Expired approval prevents dispatch. A request accepted by GitHub can finish
after expiry. Revocation is guaranteed before the reservation/dispatch boundary.
The UI refuses revocation after dispatch, when a remote merge may already exist.

## Concurrency and recovery

The request fixes the observed base and evidence before dispatch. GitHub's
merge API atomically checks the expected head but offers no expected-base CAS.
Consequently the signed `base_policy` is `up_to_date_approved_tree`. Strict
required checks must remain enforced for the App. If main moves to unreviewed
history, the up-to-date requirement prevents direct merging. If it advances
through commits already contained in the approved head, the approved result tree
remains the bound output. The result reader also checks the actual squash parent
is within the approved base-to-head history. This is not a promise that the
base SHA cannot change during the API call. Administrator bypass and concurrent
ruleset weakening are outside the service's enforcement boundary.

A failure to obtain the GitHub token, or a PR that changed since verification,
is found before the reservation. The request stays `approved` and can be
executed again while the approval is valid. The merge call uses the token it was
handed and never obtains one.

A network failure after dispatch leaves the request `dispatched`. Further calls
only reconcile GitHub's result and never resend that merge mutation. An unknown
outcome blocks subsequent requests in this single-repository service. It ends in
one of these ways, each recorded in the ledger. None of them replays a grant.

- GitHub shows the approved merge. The request becomes `merged` with a receipt.
- GitHub refused with 400, 401, 403, 404, 405, 409, 422 or 429. These are sent
  before any merge is performed, and the request becomes `failed` at once.
- A read more than two minutes after dispatch shows the PR closed without a
  merge, or at a different head. The dispatched call pinned the approved head
  and needs an open PR. The request becomes `failed`.
- A read shows a merge that is not the approved one: another head, tree, commit
  message, merge method, base branch or base history. Such a read also counts
  only more than two minutes after dispatch. The request becomes `failed` with
  that reason and no receipt. Treat it as an incident. Something other than this
  executor's approved operation reached `main`.
- A later read, more than 15 minutes after dispatch, still shows the PR open,
  unmerged and at the approved head. The merge API is synchronous and GitHub ends
  a request it cannot finish within seconds, so the dispatched call did not
  merge. The request becomes `failed`.

A read that fails, or an unreadable response, decides nothing and leaves the
request `dispatched`. Executing any other approved request first reconciles an
earlier dispatch. After a `failed` outcome, prepare and approve a new request.
Do not reset a row to approved or replay an old grant.

## Validation

Run the isolated integration suite and then the existing repository control tests.
The optional installed-engine test uses a locally cloned clean fixture with
network fetching replaced by pre-seeded objects. All scanner execution, input
currency, receipt validation and evidence-identity comparisons are real.

```sh
python -m pytest integrations/owner-approval/tests -c integrations/owner-approval/pyproject.toml
SHIPGATE_TEST_ENGINE=/opt/shipgate-engine/bin/python \
  python -m pytest integrations/owner-approval/tests/test_verifier.py -c integrations/owner-approval/pyproject.toml
python -m ruff check integrations/owner-approval
```

Tests exercise real WebAuthn registration/assertion verification and signed
decisions with test-only credentials, changed heads/bases, expiry, revocation,
replay, parallel dispatch, forged check issuers, unsupported findings, redirects,
response loss, settled and undecided remote outcomes, ruleset bypass answers,
malformed GitHub payloads, forged and flooded challenges, concurrent agent calls
and separation of agent and human endpoints. GitHub effects are mocked. The
repository's `owner approval` CI job runs this suite from the hashed lock with
the engine of the same checkout, over one pinned pair of `main` commits
(`SHIPGATE_TEST_HEAD`). Without that variable the engine test uses the two
newest commits of `origin/main`, which this narrow route may not support. A real isolated-owner/passkey/GitHub App pilot is still required before
enabling merges on a production repository.
