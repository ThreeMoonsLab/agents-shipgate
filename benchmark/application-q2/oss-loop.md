# Replay public application changes offline

[The rolling queue](oss_loop.py) is a development tool for [#1169](https://github.com/ThreeMoonsLab/agents-shipgate/issues/1169). It accepts exported discovery pages, records source observations before invoking the engine, checks repeated answers and plans local issue actions. It cannot create issues, post comments or contact maintainers. It produces no Q1/Q2 scores, adoption measurements or release decisions.

## Run the six-case pilot

Use a trusted checkout, Python 3.12 or newer and the project's development environment. Prepare full clones separately using the [benchmark's acquisition instructions](README.md#what-a-run-is). Keep the clones in the runner's `owner__repo` layout. The evaluator uses existing Git objects only. Do not run a target's installer, tests, hooks or project launcher.

```bash
mkdir -p ~/.local/state/shipgate-q2
python benchmark/application-q2/oss_loop.py \
  --db ~/.local/state/shipgate-q2/development.sqlite \
  --clones ~/.cache/shipgate-q2/repos --budget 6
```

This reads [six source records](oss-seed.json) and checks their pins against the development corpus. The notes use nonblind agent review. They cover ten named changes, the retained cinescout helper and an unsupported ZeroRuntime comparison. The helper check objects only to an established removal. A candidate on its own does not establish one.

Use `--source /trusted/checkout` to compare another source tree. A source archive records its engine digest and has no Git commit claim. For an installed release, run the coordinator with that environment's Python and add `--wheel /trusted/download.whl`. It checks installed package files against the wheel and records its SHA-256. Acquire and authenticate trusted release artifacts separately. The engine identity includes distribution and dependency digests. A changed engine creates separate jobs. An answer from an unexpected engine is held as `engine_mismatch`.

A case inspection consumes one budget slot. A successful, malformed or crashing engine response receives one further attempt to check reproducibility. Timeouts and infrastructure failures remain in the denominator. Set `--timeout` in seconds per attempt, from 1 to 900. Repeating the command resumes saved work. After hydrating missing clones or pins, add `--retry-unavailable` to revisit those inspections. Use a fresh database for a full independent rerun.

## Export one public discovery page

[oss_discover.py](oss_discover.py) is a separate, optional network step. Choose a public repository and a new local output file. It makes one anonymous GitHub GET for up to 100 pull requests (default 25), ordered by latest update. It follows no redirects, downloads no repository objects and runs no evaluation.

```bash
python benchmark/application-q2/oss_discover.py \
  --repository jpka/attest --state all --cursor 1 \
  --clones ~/.cache/shipgate-q2/repos --out ~/.local/state/shipgate-q2/attest-1.json
```

Use `open`, `closed` (including merged) or `all`. A full page or next link returns exit 1 and the next page number in `next_cursor`. Errors also return 1 and retain the current cursor. Honor `Retry-After` and `X-RateLimit-Reset` before retrying. Keep the same repository, state and page size across pages. Exit 0 means the listing reached its end. Pages may shift during the walk, so refresh from page 1 to find changed heads.

The exporter computes a unique merge base from the listed base and head in the existing clone. Missing objects, ambiguous ancestry or a base already containing the head leave the case unavailable with a reason. Frozen cases are listed in `skipped` and excluded from `members`. Pass each saved page to the offline loop with `--page`. Discovered cases still need source review.

## Import an incremental page

Supply `--page file.json` using the seed format. Record the query, retrieval time, current cursor, next cursor, whether the search was complete, and at most 100 members. A partial or rate-limited export must set `complete` to false. Advance the cursor externally after import. This tool records pagination and does not run a live search. Keep the database, clone cache and acquisition credentials separate.

Each member names a slug, GitHub repository, positive PR number, state, full merge-base and head commit IDs. Retain unavailable pins as null. A changed head or merge base produces a new revision. Before reading source, the coordinator checks every new and saved case against the current holdout. It refuses a frozen PR or a frozen head used on either side of a comparison. If the queue predates a holdout and now overlaps it, preserve the old database for review and start a separate development queue with eligible cases.

Without `review`, Git source inspection records direct SDK/ADK markers from changed Python lines and queues the source read. Markers are hints and do not prove framework identity or application relevance. Reimport with a reviewed scope, framework, reviewer, review level, minimal trigger, unknowns, source lines and expected changes. Keep the trigger stable across equivalent cases. Use the `irrelevant` classification for reviewed exclusions. Both `irrelevant` and `unsupported` require an empty `expected_changes` list. A supported case without a changed marker stays in adjudication. An accepted review is immutable for that revision.

## Inspect evidence and dry-run actions

The local SQLite `evidence` table stores each page, case, inspection, review, build, receipt, job, finding, outbox entry and fix record with a checksum. Jobs include the command and private stdout and stderr. Store the database on trusted private storage. A checksum detects accidental changes and cannot authenticate an untrusted database. The CLI locks out concurrent writers. Review the output before sharing it.

Two answer IDs cover semantics and presentation separately, using [summarize.py](summarize.py). Mechanical checks cover malformed output, repeated crashes, inconsistent totals, incomplete rows under a complete headline and differing answers. Source expectations route omissions, wrong directions, withheld rows, exact duplicate candidates and missing names in the JSON summary to adjudication. Use [goldens.py](goldens.py) separately for text rendering. No finding is inferred solely from a partial answer.

Without a complete open and closed issue index the tool withholds mechanical issue proposals. Export a reviewed marker index using `--issues file.json`. Each issue record needs `number`, `state` (`open` or `closed`), a 64-hex `problem` fingerprint and the `occurrences` recorded in its issue and comment markers. A genuinely empty index looks like this.

```json
{"repository":"ThreeMoonsLab/agents-shipgate","complete":true,"issues":[]}
```

A marker contains the stable problem fingerprint and an occurrence binding the case, build and detector. Reimporting a marker after an interrupted acknowledgement yields `duplicate`. A new occurrence against a closed issue needs recurrence review. Every proposed action remains local and carries `publish: false`.

For mechanical regressions, pass `--fix file.json` with `repository` set to the same destination, integer `issue`, original `occurrence`, full fix `commit`, the `minimal` reproducer's case ID and a nonempty `neighbors` list of case IDs. Supply `--issues` with a complete index whose entry for that issue links the original problem and occurrence. Import all fixtures into the same queue first. The original, reproducer and each neighbor must have distinct pairs of full merge-base and head commits. Changing the PR number alone cannot create an independent case.

The coordinator checks the original review receipt, build and job and recomputes the finding before evaluating the fix. The current detector must confirm that original occurrence. Existing compatible databases need no migration. Keep historical records when a detector changes and reproduce the failure under the current detector before checking a fix. A local `resolved` record requires clean pinned source, two successful attempts per case, at least one positive expected binding change per case and no detected regression. Both attempts must show every expected addition, removal or change with matching binding identities on the required sides. An unsupported example or a check only for the absence of a removal cannot prove a fix. A pending or failed replay keeps its evidence. Semantic findings need independent adjudication. No issue is updated.

Exit 0 means a complete page with all jobs successful, no outbox items and no pending fix. Exit 1 retains pending work, findings or incomplete evidence. Exit 2 reports a refused invocation. No exit authorizes a merge.
