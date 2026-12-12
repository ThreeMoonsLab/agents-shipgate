# Stability Contract · 1.3.0

New in 1.3.0, #911: application comparison `0.4` adds optional `agent_settings`
on a clone's binding side. Recognized source literals can change a row's
compared declaration; they add no binding, release verdict or merge authority.
Exact source-local SDK clones have their own bindings. Unknown receivers,
constructor/handle changes and unread lists retain explicit uncertainty.
See [the application contract](docs/application-comparison.md).

Unreleased, #1146: application comparison `0.5` succeeds the released `0.4`.
A binding whose compared meaning was read from what is bound and is the same
on both sides is no longer a `not_established` row: `rows` is shorter for the
same change, and its agent's optional top-level `read_same` names it once with
its doubts (whether the agent holds it, or which file an import search
reaches). A doubt about which definition or settings are bound keeps the row,
with optional `doubts`. `compared` can become `partial` when a handoff or
sub-agent target name is bound more than once or an MCP endpoint cannot be
named.

Unreleased (#1044), runtime contract v43 publishes JSON Schemas for
[host diff 0.4](docs/capability-diff-schema.v0.4.json) and
[application comparison 0.5](docs/application-comparison-schema.v0.5.json).
Match the version in the response to the corresponding version in
`contract --json` before validating against its schema path. Earlier builds
lack these four contract fields. Application comparison 0.4 has no published
schema. Both commands remain advisory.

Unreleased, #1147: application comparison `0.5`, still unreleased, also gives
every row `caveats`. A row the comparison read on both sides whose every
reason is a whole-program doubt (constructor identity, caller census, import
search) states `added`, `removed` or `changed` with those reasons as
`caveats` (`side`, `reason`, `at`) instead of being `not_established`; any
other reason, and any reason the comparison does not recognise, still
withholds it. A row with no reason at all is withheld too, and names the line,
when its own agent's list is written to after construction
(`agent.tools = [...]`), which earlier versions state. A consumer that read a
stated row as established checks `caveats`. A comparison with a caveat is
`partial`. The summary gains
`counts.with_caveats`, `caveats[]`, `findings[].caveats` and
`findings[].tools[].caveats`, and lists the findings that state a change first.

Unreleased, runtime contract v43: `exit_code_policy` lists exit code `5`,
which `apply-patches` already returned when it refused a requested write, and
every published copy of the exit-code table is now one table (#1045). No
command's exit code moves; `minimum_control_contract_version` stays `21`. See
[the migration note](#exit-code-table-1045).

Unreleased, verifier `0.22`, runtime contract v43 extended in place: the
no-base stop
publishes `base_status: "base_unresolved"` and the manifest-removal stop
`diff_status.reason: "manifest_removed"` (#1071). No route, permission or exit
code moves, and a `0.21` verifier reads as it was published. See
[the migration note](#verifier-typed-stops-1071).

What agents and CI integrations can rely on across versions of Agents Shipgate.

New in 1.3.0, runtime contract v42: an empty preflight plan no longer mints
authority (#610). Through preflight `0.5`, a plan that named nothing to route
returned the shared `complete` state with every permission granted, `merge`
and `report_complete` included, and no verifier identity behind it. Preflight
`0.6` answers it with `planning_only`, which owes no action and authorizes
nothing, and on every preflight route every permission is now `false`.
Preflight never returns `complete` or `review_publishable`. `0.5` stays frozen
and readable. `minimum_control_contract_version` stays `21`. See
[the migration note](#planning-only-preflight-610).

Also new in 1.3.0, in runtime contract v42: `complete` requires an evaluated
subject (#930). A detached `check` input (`--diff`, stdin or MCP `diff_text`)
now returns `human_review_required` for every diff, an empty one included,
and `mcp audit` grants nothing when its input was empty, named no recognized
MCP source, or was unreadable or structurally incomplete, whatever its
`decision` says. No published schema or control state changes. See
[the migration note](#evaluated-subject-930).

Also new in 1.3.0: a GitHub workflow row states the event context, each job's
token scopes and a calling job's permission ceiling apart (#920, #921, #924).
A read-only `pull_request_target` workflow reads `access: read` and is never
said to grant write; a same-repository reusable workflow's own `permissions`
are read, so a ceiling it withholds is not a widening; and re-pinning an
inheriting call to another reference is a `changed` row. Host-grants `0.9`,
new in 1.3.0, gains two optional members on a reusable call. No control state
or `check` decision changes. See
[the migration note](#actions-token-scopes-921).

Also new in 1.3.0: Claude Code settings that run a command (`statusLine`,
`apiKeyHelper` and five more) and `env` entries that redirect requests or load
code (`ANTHROPIC_BASE_URL`, `NODE_OPTIONS`, …) are host grants and rows
(#1027). Host-grants `0.9`, new in 1.3.0, gains `command_setting` and `env`
grants and a display-only `unmodelled_keys` on settings artifacts; a settings
file that changed with no row headlines `Changed, not compared` instead of
`No static host-grant changes detected`. No `check` decision changes. See
[the migration note](#host-commands-env-1027).

New in 1.2.0, #829 adds a source-local residual-prefix explanation to the existing
host comparison row `why` text for supported Claude Code `git push` allows.
It reads all compared head deny rules in that source, including unchanged
ones, and lists only fixed documented examples outside every deny prefix.
Unknown, compound, equal, broader or unrelated deny shapes withhold the note.
CLI, JSON and PR review explanations use the same rows; `check`, whose rows
redact rule arguments, omits the note, since its examples would spell out the
redacted prefix. No field, schema,
direction, expansion, severity, check decision or authority changes. The note
describes pattern coverage, not runtime approval; other rules still apply.

New in 1.2.0, runtime contract v41: a host comparison names the changed inputs it
does not read (#821). Verifier `0.21` and capability diff `0.4` add a
`changed_not_read` coverage item, with the `candidate` rule that named it, for
each path in the comparison's own changed-file set that a bounded, documented
rule recognises as plausibly agent configuration and no reader of this entry
read. It is never a row, a widening or a `check` violation, and never a claim
that a host loads the file. `read_sources_only` becomes `false` while one is
named, and `unread_candidates` says whether the change set was examined. A
manifest-free `verify` whose only host-relevant change is such an input, or a
changed candidate it counts as not examined, now publishes that comparison
instead of the setup route, and `verify --preview` then names `audit --host`
(`discover`) instead of `init --write` (`initialize`), in an agent-related
workspace too.
`minimum_control_contract_version` stays `21`. See
[the migration note](#unread-changed-inputs-821).

Also new in 1.2.0, in runtime contract v41, extended in place: the host inventory
reads how a coding agent is launched inside a workflow job (#823).
Host-grants `0.6` shipped in 1.1.0, so host-grants inventory, baseline and
drift schemas move to `0.7`: a workflow grant adds `agent_launches[]` — a
documented agent action's permission inputs, or the permission flags of a
`run:` that is one line of plain words running `claude -p` or `codex exec`,
compared as text and never executed — `unread_agent_runs[]`, each other
`run:` that mentions an agent CLI, and `checkout_refs[]`, each
`actions/checkout` step's `with.ref`. Shell is not parsed: only a plain list
of words is read, as a `run:` command or as `claude_args` / `codex-args`, and
any other form is a named non-blocking limit that publishes none of its text —
an unread `run:` is never compared and gives no row, and an unread argument
input is compared by a digest and read for no rule. Only a documented rule a
job's launches gain widens (`workflow_agent_widened_<added|changed>`); every
other edit is a `changed` row naming `job/step`, and a workflow row that runs
an agent ends with the job facts beside each agent step. The rules each launch
meets are read from its declared text and published as `widening_rules`; a
rule a launch already met in a job it left is moved, not gained, and one the
job's unread step or unread input may already have met is named, not claimed.
A JSON object in a `settings` or `mcp_config` input publishes its shape and
none of its free text: key names, with each string a `<withheld:…>` digest
except those a host reader publishes (a permission rule, a documented
setting's value, an MCP server's command name and URL host), so an MCP
server's arguments and a hook's command are compared but never published; a
URL publishes its scheme and host. A setting holding credential-shaped text,
prose included, is published redacted, compared as published and named as a
non-blocking limit, while a checkout ref holding it refuses as a redacted step
reference does. A `0.4`–`0.6` baseline holding a workflow grant is
incomparable (`baseline_workflow_agent_launches_unavailable`); one without a
workflow stays comparable. It moves neither #821's verifier `0.21` nor its
capability diff `0.4`, and `minimum_control_contract_version` stays
`21`. See [the migration note](#workflow-agent-launches-contract-v41-823).

Also new in 1.2.0, in runtime contract v41: a hook row names what changed in the
hook, and an MCP row a change to the server's launch arguments (#819).
Host-grants inventory, baseline and drift schemas move to `0.7`: a hook grant
adds `handlers[]` — each handler's group `matcher`, its `command` as
`{executable, sha256}` and its `timeout` — and `omitted_handlers`, and an MCP
server grant adds `package` and `args_sha256`. No command or argument text is
published: a command is its executable's name, when that is a plain token, and
a digest of the whole command; an MCP server's arguments are one package
specification of a strict shape and a digest of the rest. A hook row reads
`PostToolUse: matcher Edit → Edit|Write|Bash` instead of `PostToolUse →
PostToolUse`, a command edit `command changed` with both digests, and a version
pin moving to `@latest` is a `package` difference. The members display what
`config_sha256` already binds, so grant equality and the inventory digests
leave them out: they move no row value, row count, verifier or capability-diff
schema, a `0.6` baseline without workflow grants stays comparable with no new row or reason, and
`audit --host --save-baseline` may replace it. A saved baseline holds none of
the members. `minimum_control_contract_version` stays `21`. See
[the migration note](#hook-mcp-detail-fields-819).

Also new in 1.2.0, and moving no version of its own: a Claude Code setting that
disables prompts or approves project MCP servers carries one rating on every
surface (#827). The `audit --host` grant, the `diff`, `verify` and `check`
rows, `check`'s violation and `verify`'s finding read one table.
`enableAllProjectMcpServers: true` and `skipDangerousModePermissionPrompt: true`
move from `SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED` to
`SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW`, and `defaultMode: dontAsk` from
the wildcard check to `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` at
`medium`. Setting rows name the setting and value, and `enabledMcpjsonServers`
entries become grants. See
[the migration note](#claude-setting-ratings-827).

Also new in 1.2.0, and moving no version of its own: `check` and `verify` route
a changed hook declaration of a plugin the repository's project settings
enable to protected-surface review, wherever the plugin keeps it (#809). A
hook file such a plugin selects outside the registry paths, such as
`plugins/demo/cfg/hooks.json`, and a manifest or marketplace whose inline hooks
it loads, now fire `SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED`: in
`check`, `require_review` instead of `allow` beside an expanding row; in a
`verify` with a manifest, and its PR comment, `review_required` /
`human_review_required` instead of `passed` / `mergeable`. A changed hook file
such a plugin selects under a name the reader does not follow fires
`SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` in both. A hook a plugin only selects is
still not routed. No schema, member, row or check id moves. See
[the migration note](#enabled-plugin-hook-routing-809).

Also new in 1.2.0, and moving no version of its own: a `verify --preview` pointer
never binds the verification plan (#807). In a repository with a manifest, the
preview's pointer bound the plan a `verify` would run, whose inputs a preview
never reads, so it had no input-directory census and every reader refused it:
`verify --preview --format control` said `human_review_required` where `--json`
said `agent_action_required` with the `verify` command, and `agent control`
exited `4`. The pointer now binds the verifier route and the working tree it
was read from, as a manifest-free preview's does, so both answer the `--json`
route until the tree moves. A pointer that binds a plan without its census is
refused as before, and a pointer published inside a repository without a plan
now always declares its worktree snapshot, so Git configuration the worktree
readers refuse (#813) no longer leaves a preview current. See
[the migration note](#preview-control-currency-807).

Previous runtime contract v40 reads the action reference each workflow step declares
(#771). Host-grants inventory, baseline and drift schemas move to `0.6`, and a
workflow grant adds `step_actions[]`: the job, the step (`id`, else `name`,
else `steps[N]`), the declared `uses`, and its `form` — `remote`, `docker`, or
`unresolved` with a reason. Moving a step from a pinned SHA to `@main` is a
`changed` row naming the job and step, with `expands: false`: a reference
names different code, not new token scopes. Local `./` actions stay unread
(#701). A `0.4` or `0.5` baseline holding a workflow grant is incomparable
(`baseline_workflow_step_actions_unavailable`); one without a workflow stays
comparable, and `minimum_control_contract_version` stays `21`. See
[the migration note](#workflow-step-action-references-contract-v40-771).
The same contract and `0.6` schemas, new in 1.1.0, also read the named secrets a
job passes to a reusable workflow (#693): a reusable call adds
`secret_mappings[]` (the destination, the source name from
`${{ secrets.NAME }}`, `form` and `unresolved_reason`) and `uses_redacted`.
Pointing a destination at a different source is a `changed` row with
`expands: false`; a reusable target or secret name that redacts is a blocking
limit rather than a comparison, while a literal or another expression is a
named non-blocking limit that leaves coverage complete. See
[the migration note](#reusable-workflow-secret-mappings-contract-v40-693).
The same contract and `0.6` schemas, new in 1.1.0, publish every workflow label
redacted (#802): a job id, a step's `id` or `name`, a trigger and a
permission scope name shaped like a credential (`ghp_…`, `AKIA…`) or holding
userinfo after `scheme://` are redacted in every field, row and `check`
evidence that names them, and `config_sha256` is computed over the redacted
labels. Ordinary names are unchanged. One redacted label still compares. Two
distinct job ids or triggers in a workflow, or scope names in one
`permissions` mapping, that publish alike are a blocking limit: while they
exist, `check`, `audit --host --save-baseline` and drift refuse on every run.
See [the migration note](#workflow-label-redaction-contract-v40-802).

New in 1.1.0, still contract v40: a hook grant states its loading basis (#714).
A Claude Code hook file nothing in the repository selects is published with
`access: unknown` and earns no expansion signal. A hook a plugin manifest or
marketplace entry selects is `execute`/`medium` and earns none either, unless
the repository's own project settings enable that plugin from a marketplace
inside the repository: then it is `execute`/`high` and an expansion, as it was
in `1.0.0`. Settings hooks are unchanged. No schema moves. A baseline that
recorded an unselected file as `execute`/`high` reports one changed,
non-widening row. `check` decides as `1.0.0` did when a plugin reference cannot
be read, and its host comparison refuses when only one side carries that limit.
See [the migration note](#hook-loading-basis-714).

New in 1.1.0, still contract v40 and host-grants `0.6`: permission rule direction
follows Claude Code's documented rule syntax (#816). A `Bash` rule's trailing
`:*` is the trailing ` *` it spells, and a trailing ` *` covers the bare command,
so `Bash(npm:*)` -> `Bash(npm test:*)` is no longer an expansion. A rule whose
text only moved from `deny` or `ask` into `allow` no longer blocks pairing the
replacement beside it; a rule moved out of `allow` is still the replaced rule
when it is the only allow rule that left. `mcp__<server>__<tool>` is a scoped grant
(`wildcard: false`, `medium`), and `mcp__<server>` compares as
`mcp__<server>__*`. No
member, schema or check id moves; `expansion_signals`, row `direction`,
`expands`, `severity` and `why`, and `check` decisions change for these shapes.
See [the migration note](#permission-rule-direction-816).

New in 1.1.0, still contract v40: every host comparison says what it established,
source by source (#812). Verifier `0.20` adds `host_comparison.coverage`, and
`shipgate diff --json` moves to capability diff `0.3` with the same block: at
most ten items of `{source, hosts, side, status, rows, limit, detail, scope}`
and an `omitted_items` count. A file compared on both sides names how many
rows it gave, counting a source inside it such as a Codex profile, and is
called unchanged only when its bytes are proven identical; a file that changed
with no compared grant change is `changed_without_grant_change`, so an `env`
or `apiKeyHelper` edit, key or value, no longer reads as no change; one whose
bytes cannot be proven identical, such as a link read, is
`unchanged_not_proven`; any other changed file with no row, such as a plugin
manifest's `hooks` reference or a retargeted link, is `changed_without_rows`; one only a
single side published names that side (`base` for a deleted file, `head` for a
new or untracked one or a hook file only the head's plugin configuration
selects); and an incomparable comparison names each blocking source and its
kind, with the refusal unchanged. `diff`, `verify` text and the PR comment print
it as `What this run established`, under one line saying what the list cannot
be read as: only sources this entry read or tried to read are in it. No row,
reason, route, digest or baseline moves. A `0.19` verifier reads with coverage
not recorded; one that claims coverage is refused. See
[the migration note](#host-comparison-coverage-812).

New in 1.1.0, still contract v40: the same two versions publish what the text
says about the rows, so the two cannot disagree (#795). A row adds
`disposition`, the `allow`/`ask`/`deny` list a permission rule is declared
under (`null` for every other kind), on every route that publishes rows, and
`host_comparison.review` / `diff --json`'s `review` adds the changes the text
prints: for each, the rows it stands for, its direction — including the
`widened`, `narrowed` and `moved` a pair of rows cannot carry — its cells, its
`why` and one `expands`, plus a `summary` of `{rows, changes, widenings}`, the
review question and the reproduction command. A joined change whose two sides
read alike is refused, so a route that redacts rule arguments publishes rows
alone. Every row value and the row count are unchanged, and the benchmark
replays reproduce their published scores. A `0.19` verifier reads with neither
recorded; one that claims either is refused. See
[the migration note](#host-diff-review-json-795).

Previous runtime contract v39 reads through an in-tree link at a boundary path (#700).
A link such as `CLAUDE.md -> AGENTS.md` or `.claude/skills -> ../.agents/skills`
that resolves inside the repository is read at its target and published under
its own path. Host-grants inventory, baseline and drift schemas move to `0.5`,
which adds `artifacts[].resolved_through`, the in-tree paths the read
followed, present only on such an artifact. An external, escaping or dangling
target, a link inside a linked directory, a chain past eight hops, and a
directory link that could only hide a `**/` match still refuse. A `0.4`
baseline stays comparable, and `minimum_control_contract_version` stays `21`.
See
[the migration note](#link-read-through-at-boundary-paths-contract-v39-700).

Previous runtime contract v38 lets the control envelope name what host capability
changed (#662). `shipgate.agent_control/v1` gains an optional
`capability_rows` block on `check --format agent-control-json`,
`verify --format control` and `agent control`. It holds up to five rows,
the rows the engine called an expansion first, plus `omitted_rows`,
`comparison_status`, `incomparable_reasons` and `unchanged_limit_count`.
It is evidence beside the control and moves no state, permission or route.
It is omitted when no host comparison ran, so those envelopes are
byte-identical. The envelope object is closed, so a reader that validates
against the v37 schema rejects an envelope carrying the block. That break
is deliberate. `minimum_control_contract_version` stays `21`. See
[the migration note](#host-capability-rows-in-the-control-envelope-contract-v38-662).

Previous runtime contract v37 names the limits a host comparison compared past (#721).
Verifier `0.19` adds `host_comparison.unchanged_limits`, and `shipgate diff`
(capability diff `0.2`) carries the same list. A surface that is partial
(`unsupported`, `parse_failed`) or experimental on both sides, and
byte-identical between them, no longer refuses the whole comparison: the rest
is compared and each limit is named. A limit that changed, appears on one side
only, or is `unreadable` still refuses. `check`'s boundary result cannot name
limits yet and keeps refusing. See
[the migration note](#unchanged-comparison-limits-contract-v37-721).

Previous runtime contract v36 freezes the report contract at `1.0` (#569). No field is
added, renamed, retyped or removed; `minimum_control_contract_version` stays at
`21` because every operational control shape is byte-identical. The production
qualification policy's `required_report_schema_version` moves to `1.0` with the
engine, and issuance of the `pre_1_0` qualification tier is retired — existing
`pre_1_0` artifacts stay readable, nameable and scoreable, and every scoring
floor is unchanged.

Runtime contract v33 extends `detect` with `host_boundary_candidates` and
`host_discovery_incomplete_paths`. They are filename applicability and
incomplete-traversal evidence, never permission assertions. The second field
names every path the bounded census could not see through — a link it does not
follow, a directory it could not read, the entry bound — and a census that
stops publishes no candidates. It never refuses the classification: an
unreadable path withholds the product-wide negative and leaves the framework,
source and scope answers standing, the same way `audit --host` records the
failure and continues. An absent field cannot satisfy the product-wide
negative predicate. Host-only `init` returns
`manifest_status: "not_applicable_host_review"` without setup writes;
`bootstrap` returns `verdict: "host_review_required"` and the existing detect
control route. Both may exit zero with work still required, and all setup
permissions remain false.

The hand-off applies to every detection-driven `init`, including `--ci`,
`--claude-code`, `--agent-instructions` and `--local-review`, and not to
`init --minimal`. The line is what the flag does with discovery, not how
explicit it is: `--minimal` selects the legacy template without classifying
the workspace at all, so there is no classification for a host-only route to
act on. Every other mode renders from the detection this route belongs to, so
a repository whose only surface is host configuration would get a manifest
declaring nothing — the dead end #568 exists to remove. A host-only workspace
that genuinely wants a manifest asks for the template by name. Existing manifests, builder sources, and Python-cap recovery retain
their routes. Persisted release evidence and its schema versions are unchanged.

This document is the contract. If the runtime ever diverges from what's documented here, that's a bug — please file an issue.

The `report.json` schema is **frozen at `1.0`**
(`report_schema_version`, [`docs/report-schema.v1.0.json`](docs/report-schema.v1.0.json)),
satisfying the condition this document set for beginning a `1.0` line. `1.0`
is a promotion of the `0.43` shape, not a break: the two schemas are
byte-identical apart from `$id`, `title` and the version constant, so a
consumer written against `0.43` reads a `1.0` report unchanged.

`1.x` is additive-only. A minor may add a block, a member, an open-enum value
or a check ID; it may not rename, retype, remove or redefine anything. A change
that cannot be expressed additively needs `2.0`. A deprecation cycle is counted
in **shipped releases**, never in elapsed time on unreleased `main` — a
deprecation nobody could install gave nobody the chance to migrate. Every
published `docs/report-schema.v<version>.json` keeps its bytes forever.
So does every other `docs/*-schema*.json` a release tag carries: each is
pinned by sha256 in `scripts/published_schema_pins.json`, the generator refuses
to rewrite one, and a change needs a successor schema version (#1044). A
release bump no longer rewrites agent-handoff v9, agent-result v3 or
agent-boundary-result v3: their schema default for `tool.version` stays
`1.2.0`, the value v1.2.0 published (v1.0.0 and v1.1.0 each stamped its own
version there), while the field itself still reports the running version.

The freeze is conditional: it holds while no breaking change lands, and a
breaking change restarts it and invalidates every qualification receipt
collected against it. The CLI surface, exit codes and `contract_version` remain
stable as described here. Pre-freeze `0.x` reports stay published and readable,
but are no longer accepted as *input* to this engine — they are refused by name
with a regeneration route rather than reinterpreted under the current model's
defaults. The stable/provisional inventory, the `1.x` rules and the migration
from the shipped `v0.15.0` contract are in
[`docs/report-1-0-contract.md`](docs/report-1-0-contract.md). Pin a version (or
the Action tag) for reproducible CI.

---

<a id="verifier-typed-stops-1071"></a>

## Migration Note: Unreleased — the no-base and manifest-removed stops are typed (verifier `0.22`, contract v43 extended in place, #1071)

**What was wrong.** Verifier `0.21` shipped in 1.2.0 with closed enums, so the
two fail-closed stops `verify` gained in 1.3.0
([migration note](#verify-base-unresolved-1023)) reused existing values. A run
with neither `--base` nor `--no-base` whose base detection found nothing
published `base_status: "ref_missing"` and `diff_status.reason:
"refs_missing"`, exactly as a run whose named `--head` or `--base` is not
available locally does; only the `base_unresolved` token at the start of
`diff_status.detail` told the two apart. A change that removes the configured
manifest published `diff_status.reason: "not_attempted"`, the reason a run that
never reached a diff for any other cause publishes, and only the sentence in
`detail` said why.

**What changes.**

- `verifier.json` is `verifier_schema_version: "0.22"`
  ([`docs/verifier-schema.v0.22.json`](docs/verifier-schema.v0.22.json)).
- `base_status` gains `"base_unresolved"`. The no-base stop publishes it, on
  `verify` and on `verify --preview` (which published `"not_requested"`). Its
  `diff_status` stays `unavailable`/`refs_missing` with `fetch_repairable:
  true`, and `detail` still begins with `base_unresolved` for one cycle, for
  consumers written against `0.21`. A named ref that is not available locally
  stays `"ref_missing"`.
- `diff_status.reason` gains `"manifest_removed"`. The manifest-removal stop
  publishes it in place of `"not_attempted"`, with `fetch_repairable: false`.
- Every consumer in this engine that routes on `base_status` treats
  `"base_unresolved"` as an unavailable base, as it treated `"ref_missing"`:
  the `fetch_base` route, the withheld repair task and the compact agent
  result's `verify_base_base_unresolved` diagnostic. None reads `detail`.
- The PR comment's `Base diff:` line names `base_unresolved` for the no-base
  stop, and a no-base preview now prints that line too.

**Who must act.** A consumer that told the no-base stop apart by the
`base_unresolved` prefix of `diff_status.detail` switches to
`base_status == "base_unresolved"` before the prefix is dropped. A consumer
that branches on `diff_status.reason` adds `"manifest_removed"`; until it
does, it reads the value as it reads any unrecognized reason: the diff was not
read in full. A consumer validating against the published `0.21` schema
validates `0.22` artifacts against `0.22`.

**What does not change.** No control state, permission, next action,
headline, exit code or other field moves, and no other schema document
changes. `docs/verifier-schema.v0.21.json` keeps its bytes, and a `0.21`
artifact reads as it was published: its no-base stop keeps `"ref_missing"`
and its removal keeps `"not_attempted"`; the reader does not parse `detail` to
upgrade either. A `0.21` or earlier artifact that claims either new value is
refused. The runtime contract stays v43, still unreleased, extended in place
to advertise verifier `0.22`, and `minimum_control_contract_version` stays
`21`.

---

<a id="exit-code-table-1045"></a>

## Migration Note: Unreleased — one exit-code table, and exit `5` in the contract (contract v43, #1045)

**What was wrong.** The exit codes were written out by hand in more than ten
places, with three different sets of codes. `contract --json` (`exit_code_policy`) and
`.well-known/agents-shipgate.json` listed `0`, `2`, `3`, `4`, `6` and `20`;
`docs/errors.json` added `5`; `AGENTS.md` and the shipped skill listed `0`,
`2`, `3`, `4` and `20` and described `20` as a strict-mode failure, though
advisory mode exits `20` on a `fail_on` match. `apply-patches` exits `5` when
it refuses a requested write, so a caller built from the contract had no row
for a code a command returns.

**What changes.**

- `exit_code_policy` gains `"5"`: a requested write was refused and nothing
  was written. Its `"20"` meaning now names the advisory `fail_on` match
  and the fixture gates beside strict mode's conditions and the opt-in
  gates. Row `20` of [§ Exit codes](#exit-codes) also names `registry report
  --drift --fail-on-drift` and `fixture run`'s replay check, which it left
  out, and row `2` the commands that exit `2` on an unreadable input file.
- `.well-known/agents-shipgate.json` `exit_codes` maps each code to its
  identifier only (`"20": "gate_failure"`, new `"5": "write_refused"`); the
  long `20` text it carried left out the advisory case. The meaning is in
  `exit_code_policy` beside it.
- [`STABILITY.md` § Exit codes](#exit-codes), `docs/errors.json`, the README,
  `AGENTS.md`, the agent guide and the skill are rendered from one table,
  `src/agents_shipgate/schemas/exit_codes.py`, and a test checks every copy
  against it and every exit code the CLI raises against the table.
- Each Markdown table now says that exit `1` is outside the contract: an
  uncaught internal error or an interrupted run.

**Who must act.** A caller that switches on `exit_code_policy` can add a `5`
row. A caller that parsed the old `.well-known` `exit_codes."20"` text must
read `exit_code_policy."20"` instead.

**What does not change.** No command's exit code moves: the commands that
exit `2` on an input file they cannot read (`apply-patches --from`,
`evidence-packet --from`, `mcp audit --diff`, `trigger` and the others row `2`
names) still do, as the table now says, and `apply-patches` keeps exit `5` for
each of its refusals. No schema, error kind or control state changes, and
`minimum_control_contract_version` stays `21`.

---

<a id="unmodelled-keys-beside-rows-1153"></a>

## Migration Note: Unreleased — a changed settings key no reader compares is named beside the file's rows (#1153)

No schema, member, status, check ID or `minimum_control_contract_version`
moves: verifier stays `0.21`, `diff --json` stays `0.4`, host-grants inventory
and baseline stay `0.10` and drift `0.9`. What changes is what one coverage
item may carry, and where it sorts.

**What was wrong.** Since 1.3.0 (#1027) a Claude Code settings file whose keys
no reader compares changed was named, `Changed, not compared: <file> (keys this
entry does not compare: …)`, only when the file gave no row. Adding such a key
beside a modelled edit, such as `defaultMode: bypassPermissions`, printed the
row and `<file> (claude-code): compared; 1 row`, and the key appeared nowhere in
`diff`'s text or `--json`, `verify`'s host comparison or the PR comment.
`check` on the same change named it (`unknown_host_config_key`).

**What changes.**

- **Coverage.** A `compared` item with `rows` may carry the same `detail` the
  no-row statuses carry, `keys this entry does not compare: …`, whenever those
  keys changed. A `compared` item with no row never carries it. A key the same
  on both sides is not named.
- **Order.** Such an item sorts with the changes no row describes, ahead of a
  source only one side published, one not proven unchanged and the other
  sources with rows, so the cap of ten never counts it away behind sources the
  rows already name. Items without it keep their order.
- **Text.** Its line reads `<file> (claude-code): compared; 1 row; changed, not
  compared (keys this entry does not compare: …)`, or `read in head only; 1 row;
  not compared (…)` for a file only one side has, in `diff`, `verify` and the
  PR comment. The rows and every headline are unchanged.

**Compatibility.** The published verifier `0.21` schema already allows
`detail` on every item. A reader that applies an earlier build's cross-field
rule, which refused `detail` on any `compared` item, refuses such an item, as
it did #1027's on the no-row statuses. A consumer that reads `detail` only on the no-row statuses should read
it on a `compared` item with rows too.

---

<a id="unchanged-directory-links-1004"></a>

## Migration Note: Unreleased — an unchanged in-tree directory link is named, not a refusal (#1004)

No schema, member, reason code, check ID, limit kind or
`minimum_control_contract_version` moves, and host-grants stays `0.9`. What
moves is which comparisons name an unchanged limit instead of refusing, and so
which are `comparable`.

**What was wrong.** `chanzuckerberg/single-cell-data-portal#7802` changes only
`.mcp.json`. Its four Terraform environment links, such as
`.happy/terraform/envs/dev/modules -> ../../modules`, and the directory they
name are identical at the merge base and the head. Such a link is not at a
boundary location, so the reader does not read through it (#700), and a `**/`
glob such as `**/CLAUDE.md` could match beneath it, so it is a blocking
`unreadable` limit under every host with such a glob (`claude-code`, `codex`,
`cursor`, `openshell`). `unreadable` was never named as unchanged (#721,
#822), so `diff`, `verify` and the PR comment refused the whole comparison:
`incomparable`, `base_inventory_incomplete; head_inventory_incomplete`, no
row. Replayed with its real trees, it is now `comparable` with the six
`.mcp.json` rows the change makes, and the four links named.

| The issue's static control | `1.3.0` `diff`, `verify` and PR comment | now |
| --- | --- | --- |
| no link; `.mcp.json` gains a server | `comparable`, 1 row | unchanged |
| the same, beside an unchanged `.happy/terraform/envs/dev/modules -> ../../modules` | `incomparable`, 0 rows | `comparable`, the same row; the link named in `unchanged_limits` (`limit: unreadable`) under each of the four hosts |

- **The proof.** Read from Git objects, never by following the link. All of
  these must hold:
  - **the link:** on both sides an entry of mode `120000` at the path, with
    the same blob (so the same text), and a directory at every component
    above it;
  - **where it lands:** its text names, in one hop, a directory inside the
    repository, walked one component at a time as the filesystem walks it
    (so `missing/../modules` fails at `missing`), that does not hold the link
    itself;
  - **what it holds:** the same Git tree object on both sides, so the same
    files, modes and bytes, with no link or submodule anywhere beneath it,
    and at most 10,000 files.

  The base and a commit head are read from their tree entries. A working-tree
  head (`diff`, `verify` without `--head`) is read without following any
  link: each component by its own entry, the link by its own text, and every
  entry beneath the directory it names by its own entry, each file by its
  unfiltered hash, which must match the base's tree exactly. An untracked or
  ignored file there, an edit, a changed executable bit, a link or a special
  file keeps the limit. No `textconv` or filter runs, so a checkout with
  `core.fileMode=false` or `core.autocrlf` that changes the bytes or the
  executable bit on disk keeps the limit too, as #822's file proof does.
- **Build output.** One exception to the working-tree rule: a directory or
  link named as one the repository walk never enters (`.git`, `.hg`, `.svn`,
  `node_modules`, `site-packages`, `.venv`, `venv`, `__pycache__`,
  `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.tox`, `.nox`) is not
  walked, so what a local run leaves untracked there does not count as a
  change. Every host's reader enumerates its sources from that walk, so none
  reads a configuration file beneath such a name, at its real path or through
  the link; a file another reader opens by reference, such as a hook script,
  is compared at its own path or carries its own limit. A file Git tracks
  beneath such a name still counts, checked by its own entries. Any other
  ignored name, such as `.terraform`, still counts as a change.
- **Bounds.** A directory several links name is listed, matched against the
  registry and checked in the working tree once per comparison. One
  directory may hold at most 10,000 files and, in a working tree, 64 MiB;
  one comparison examines at most 20,000 files and 128 MiB beneath all its
  links together. The comparison also caps Git lookups at 1,024 and bounds
  working-tree directory enumeration. Past a bound the link keeps its limit,
  and the coverage `detail` identifies the bound that prevented proof.
- **Configuration cannot be moved behind a link (owner ruling).** A link
  where a host reads agent configuration keeps its blocking limit, however
  unchanged. It is decided by the boundary registry's own patterns,
  case-insensitively (`is_host_configuration_location`):
  - the link is itself a file a reader opens: an adapter's exact path or glob
    match (`AGENTS.md`, `pkg/CLAUDE.md`, `pkg/.mcp.json`), a plugin manifest,
    marketplace or hook-named file;
  - it is at, under or above a directory a host reads at a fixed place at
    the repository root: the directory of an exact path (`.claude`,
    `.codex`, `.cursor`, `.vscode`, `.shipgate`, `policies`) or the literal
    directory of a glob (`.claude/commands`, `.claude/skills`,
    `.cursor/rules`, `.agents/skills`, `.github/workflows`,
    `.agents-shipgate`), so `.github`, `.agents` and anything under them
    count. These are anchored at the root, as the registry reads them: a
    nested `docs/.cursor`, `docs/.vscode`, `docs/.agents` or `pkg/policies`
    is not one, and an unchanged link there is named;
  - any of its components is a directory a `**/` glob reads anywhere
    (`.claude`, `.codex`, `.github`, `.shipgate`) or a plugin manifest
    directory (`.claude-plugin`, `.codex-plugin`, any `.<name>-plugin`);
  - a file beneath the directory it names would, through the link, be any of
    the above: a `CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.claude/…`,
    `.codex/config.toml`, `.github/workflows/*.yml`, plugin manifest or hook
    file. A `**/` glob can match beneath any directory, so this is asked of
    every path Git lists beneath the link, not of the link's name alone.
- **Still refused.** A link retargeted, even to an identical copy, or
  rewritten to name the same directory (`../../modules` to `../.././modules`);
  a file edited, added or made executable beneath it; a link added or
  deleted; a link replaced by a directory holding the same files, or the
  reverse; a dangling, external, escaping or looping link; a chain; a link
  through a link; and a directory holding a link.
- **Who reads the proof.** One function answers it for `diff --json` and
  `verifier.json`'s `unchanged_limits`, the `Not compared: unchanged in this
  change and not read` list of `diff`, `verify` text and the PR comment, and
  the unchanged limits a `partial` comparison may carry beside its withheld
  directories ([#808](#partial-host-comparison-808)). `unchanged_limits[].detail`
  for such a link says why it was not compared instead of repeating the
  reader's advice to replace the link.
- **`check`.** Its boundary result cannot name a limit (#721), so where the
  other routes now compare past the link it refuses with
  `unchanged_limits_not_representable`, as it does for every unchanged limit,
  instead of `base_inventory_incomplete` / `head_inventory_incomplete`. Its
  rows stay empty, and its decision, violations, `input_coverage` and control
  do not move.
- **#1154.** A changed host file the reader could not read holds `verify` at
  `insufficient_evidence`. An unchanged link is not in the change, so it adds
  no evidence gap: a readable widening beside it is still `blocked` on its own
  row, and an unreadable changed settings file beside it gets its own gap and
  no other.
- **Not in the Action yet.** A configured `verify --head` (what the Action
  runs) archives the whole head commit, and that archive still refuses any
  committed link, as before this change (#688's whole-tree refusal, which
  the host-tree archive no longer applies): `Git tree contains unsupported
  external binding at <path> (mode 120000, type blob).` followed by the
  misleading `Fix the manifest in place`. Such a repository never reaches the
  host comparison in the Action. `diff`, `verify` on a checkout and a
  manifest-free `verify --head` reach it and name the link.
- **Not changed.** The inventory, its issues and their messages, `audit
  --host`, saved host-grants baselines, which still refuse an incomplete
  inventory because a baseline acknowledges evidence (#721), drift, every
  row's value and every control state and route. The published
  `HostComparisonLimit` description in verifier schema `0.21` still says
  `unreadable` is only a selected hook script; that description is frozen,
  and this note extends it.

**Compatibility.** No field changes shape: `limit: unreadable` has been a
published `unchanged_limits` value since #702. A consumer that switches on
`comparison_status` reads `comparable` (or `partial`) where `1.3.0` read
`incomparable` for these layouts, with the link in `unchanged_limits`, and
`check` reads `unchanged_limits_not_representable` where it read the two
inventory reasons.

---

<a id="capability-lock-plugin-opt-in-1062"></a>
## Migration Note: Unreleased — verifier capability locks record effective plugin opt-in (#1062)

`verify` records `source.plugins_enabled` as `false` when plugin opt-in is
unset or `--no-plugins` is set, and `true` when opt-in takes effect. This
matches `capability export`. A default opt-out run now has a different
`hashes.source_set_hash` from one produced by the earlier verifier with the
same inputs. `capability diff` copies this hash into its `base` and `head`
references, and `attest` copies it into `capability_lock.source_set_hash`.
Regenerate a pinned hash from the same source and plugin setting when
updating the verifier.

---

<a id="write-containment-1031"></a>

## Migration Note: Unreleased — writes stay inside roots the run chooses, and every Git child runs with one environment (#1031)

**What was wrong.** Write boundaries took their root from the input they were
meant to contain, and nothing checked the files written inside them.

- `apply-patches` compared each patch target with `manifest_dir`, which it
  read from the same report as the patches. A report could name another
  directory as its own and patch a file there, or name any YAML or JSON file of
  the repository it ran in.
- `output.directory` in `shipgate.yaml`, which a pull request can change, was
  joined onto the manifest's directory unchecked, so an absolute or `..` value
  made `scan` write and clear report files outside the workspace. Every report
  writer also followed a link at its destination, so a committed link in the
  reports directory, at a file or at a directory, carried a write outside it.
- A `set_pointer` patch whose pointer ended in `-` stopped `apply-patches`
  with a traceback instead of the documented exit `2`, and a target that was a
  directory did the same.
- The Git environment was written out by hand at five places that had drifted
  apart: discovery ran Git without `GIT_ALLOW_PROTOCOL`; `authorization
  execute` without `GIT_ATTR_NOSYSTEM`, `GIT_OPTIONAL_LOCKS` and `GIT_PAGER`;
  and `fixture run` with the operator's whole Git configuration.

**What changes.**

- **`apply-patches` targets.** A target must lie under the report's
  `manifest_dir` *and* under a root the run names itself: the new
  `--workspace <dir>` option, or else the directory it is started in, plus the
  git toplevel containing that directory. A toplevel counts only when its
  `.git` is a directory or a file naming a `gitdir:`, and on POSIX only when
  that entry is owned by the current user (Windows has no ownership check);
  anything else at the nearest `.git` narrows the roots instead of widening
  them. The target must load as a Shipgate manifest, the only file a generated
  patch edits, before the patch and again once every patch for it is applied
  in memory; a protected agent-boundary or trust-root file is refused by name. Anything else exits `5` (`other_error`, with a
  `review` action naming the report and the resolved target) and nothing is
  written. The `apply-patches` commands `verify` prints carry
  `--workspace <repository>`, so they work from any directory.
- **Pointers.** A patch pointer that does not fit its document is a malformed
  patch: exit `2`, `malformed_patch`, and no file is written. Tokens follow
  RFC 6901: a list index is `0` or a decimal without a leading zero, and names
  an existing element; `-` may end only an `append_pointer`, which appends to
  that list; `~` must be followed by `0` or `1`; nothing descends into a
  scalar. One spelling differs from RFC 6901, as before: `/` names the whole
  document, which no patch may target, not the member with an empty name. An
  `append_pointer` whose last token indexes a list element now appends to that
  element when it is a list, as a key does; it used to append to the parent
  list and ignore the index. Every file is planned before any is written, so a
  bad pointer in one file no longer leaves another rewritten.
- **`output.directory`.** It must be a relative path with no `..` component.
  An absolute path, a Windows drive or UNC path, or a `..` segment is a
  `config_error` (exit `2`) when the manifest loads, for every command that
  loads it. `docs/manifest-v0.1.json` carries the rule as a `pattern`.
- **The reports directory, typed or default.** An output directory typed
  with `--out` (`scan`, `verify`, and the GitHub Action's
  `--out agents-shipgate-reports`) and `verify`'s default
  `<workspace>/agents-shipgate-reports` are checked from the repository root
  (the git toplevel, or the manifest's directory outside Git) before they are
  resolved, and so is `output.directory`. Every component inside the
  repository must be a plain directory, not a link or a Windows junction: a
  reports directory that is itself a link is refused, even one pointing inside
  the workspace, and so is a link deeper in the path. The directories above
  the repository root are the operator's choice, and a location outside the
  repository may still be reached through a link.
- **Every file `scan` writes or clears** — reports, packet files, the advisory
  scaffolds, `current-control.json` and the stale verifier artifacts it
  removes — and `verify`'s `verification-inputs/` copies and the stale scan
  artifacts it clears before a manifest-free run go through one contained
  writer. Before anything is written or removed it refuses a link or
  junction in any directory below the trusted root, a link at the destination
  (one that stays inside the workspace included), a special file, a hard link,
  and a spelling outside the root; where the platform supports it, the file is
  opened with `O_NOFOLLOW` and re-checked. The trusted root is the manifest's
  directory for `output.directory`, and the checked output directory itself for
  `--out`. `verify` clears stale verifier artifacts the same way, so a linked
  one is refused instead of being removed.
- **Git.** Every Git child — discovery, `verify`'s plumbing, `fixture run`,
  `authorization execute` and the Claude Code hook runner — runs with
  `agents_shipgate.core.git_env.hardened_git_env()`, which holds the union of
  the variables the copies set. The fixture also turns off hooks and commit
  signing for the history it writes, and no longer reads the operator's global
  or system Git configuration. The hook runner's values are written into it
  from the same module. The zero-install `tools/shipgate-detect.py` cannot
  import the package, so it keeps a copy, now with `GIT_ALLOW_PROTOCOL`, that
  `tests/test_git_env.py` holds equal to the module.
- **Shared helpers.** The path shown for a file relative to a root has one
  implementation, and so does the walk that refuses a symlink on the way to a
  file. On Windows, a path outside its root, and the `generated_reports` and
  baseline paths of a scan, now print with forward slashes, as every other path
  in a report already did. Nothing changes on POSIX.

**What does not change.** No schema version, contract version, check ID or
exit-code meaning moves, and no report field is added or removed. A manifest
with a relative `output.directory` whose reports directory holds plain files,
and a report applied from inside its repository, behave as before.

**Who must act.**

- A manifest whose `output.directory` is absolute or leaves its directory:
  remove `output.directory`, or make it a relative path inside the manifest's
  directory. The value is refused when the manifest loads, so `--out` does not
  rescue that run; to write reports elsewhere afterwards, pass `scan --out`.
  `verify` passes its own `--out`, but a base or head manifest holding such a
  value now fails to load.
- A reports directory that is, or contains, a symbolic or hard link, or that
  sits below a linked directory of the repository: replace the link with a
  plain directory or file, or choose an `--out` outside the repository.
- A pipeline that runs `apply-patches` from outside the repository the patches
  are for: pass `--workspace <repository>`, or run it from inside. `bootstrap`
  already runs it from the workspace.

---

<a id="policy-pack-not-a-workflow-1143"></a>

## Migration Note: Unreleased — a policy pack is not a workflow, and a case variant of a workflow or Codex config name is compared (#1143)

**What was wrong.** Two predicates disagreed with the reader about what a
workflow is.

- `check`'s workflow predicate (`core/host_boundary.py::_is_workflow_path`)
  took any `.yml` or `.yaml` that the boundary registry's `shared` adapter
  enumerates, and tested whether what followed its first 18 characters held a
  `/`. It never tested the `.github/workflows/` prefix. The `shared` adapter
  also enumerates `policies/*.shipgate.yaml` and the named boundary policies,
  so every pack was evaluated as a GitHub workflow:
  - a top-level `permissions: write-all` got `HOST-WORKFLOW-WRITE-ALL`, so
    `check` answered `block`, and full `verify` published
    `SHIP-HOST-BOUNDARY-WORKFLOW-WRITE-ALL` with `blocks_release` and a
    `blocked` release decision;
  - a `permissions` mapping with a `write` scope got
    `HOST-WORKFLOW-PERMISSIONS-EXPANDED`, and an `on: pull_request_target`
    key got `HOST-WORKFLOW-PULL-REQUEST-TARGET-ADDED`;
  - a pack that did not parse got `HOST-CONFIG-PARSE-FAILED`, with evidence
    `workflow_yaml_parse_failed`.

  Each of these displaced the pack's own
  `BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` row, because the protected-surface
  fallback skips a path that already carries a violation. The same predicate
  compared the extension case-sensitively, so it never evaluated
  `.github/workflows/CI.YML`.
- The reader's parser (`HostStaticParseCache.parse` in `core/host_grants.py`)
  chose TOML and YAML by a case-sensitive suffix. The registry matches names
  case-insensitively, so `.github/workflows/CI.YML` was a workflow and
  `.codex/CONFIG.TOML` the Codex config, and both went to the JSON parser.
  Both inventories recorded a blocking `parse_failed`:
  - `diff` and `verify` refused the comparison with no rows;
  - `audit --host --save-baseline` refused the repository;
  - `check` answered `require_review`, with `BOUNDARY-INPUT-INCOMPLETE`, where
    the same `write-all` widening in `ci.yml` blocks.

**What changes.**

- `check` evaluates as a workflow exactly what the reader reads as one:
  `boundary_registry.is_github_workflow_path` (#1110), which is a `.yml` or
  `.yaml` directly in the root `.github/workflows/`, case-folded. An edit to a
  `policies/<name>.shipgate.yaml` pack is
  `BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` (`require_review`) whatever keys
  it holds, as an ordinary edit to it is.
  - A pack edit that blocked through `HOST-WORKFLOW-WRITE-ALL` now gets
    `require_review`.
  - One that drew a `HOST-WORKFLOW-*` review rule or
    `HOST-CONFIG-PARSE-FAILED` still gets `require_review`, now under the
    pack's own rule, with that rule's evidence and fingerprint.
- The reader chooses its parser by the case-folded suffix, and the Codex
  grant reader folds the suffix the same way, so a parsed `CONFIG.TOML`
  publishes the grants `config.toml` would. `CI.YML` and `Release.Yaml`
  compare as `ci.yml` and `release.yaml` do: a `write-all` widening is a
  `critical` widened row on `diff` and `verify`, and `block` from `check`
  through `HOST-WORKFLOW-WRITE-ALL`.

**What does not change.** These stay as they were:

- every lower-case root workflow, with its grant id and `config_sha256`;
- a nested copy such as `samples/x/.github/workflows/ci.yml`, which is
  never evaluated as a GitHub workflow;
- the rows `diff` and `verify` publish for a policy pack;
- rule IDs, check IDs, schemas and the contract.

No baseline saved by 1.3.0 holds an upper-case workflow or Codex config,
because 1.3.0 refused to save one. GitHub's workflow syntax reference
requires a `.yml` or `.yaml` extension in `.github/workflows` and says nothing
about letter case. So a case variant stays a workflow, treated conservatively
as every registry name is (`core/globbing.py::glob_match_ci`).

**Who must act.** No configuration change is needed.

- A pipeline that relied on `check` or `verify` blocking a policy-pack edit
  through `HOST-WORKFLOW-WRITE-ALL` now gets `require_review` for it, as for
  any pack edit.
- A waiver for a `HOST-WORKFLOW-*` or `HOST-CONFIG-PARSE-FAILED` finding on a
  pack path no longer matches anything and can be dropped.
- A repository with an upper-case workflow name now gets a host comparison
  where it got a refusal, and `block` from `check` where it got
  `require_review`.

---

<a id="unreadable-host-input-1154"></a>

## Migration Note: Unreleased — a changed host configuration the reader cannot read holds the verdict at `insufficient_evidence` (#1154)

**What was wrong.** A pull request that added `Bash(*)` to
`.claude/settings.json` was `blocked`, and `verify --ci-mode strict` exited
`20`. The same pull request with the file padded past the reader's 1 MiB
per-file bound (still valid JSON), with one value longer than that bound, with
a leading `// widened` line, or with its closing braces missing was
`review_required`, exited `0`, and its control was `review_publishable`: the
`SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW` blocker was gone and two medium
review rows (`SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED`,
`SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE`) stood in for it. A settings file whose
`permissions.allow` was a string, an unparseable OpenShell policy and an
unparseable base did the same. Unread tool input was already a coverage gap
that held the decision at `insufficient_evidence`; unread host input never
reached that path. A valid `.claude/settings.json` nested 5,000 levels deep
made `diff`, `check` and `audit --host` exit `1` with a `RecursionError`
traceback and `verify` exit `4` with `internal_error`; one whose top level was
an array made `check` fail with a traceback. And `check --diff` reported
`decision: "allow"` and `input_coverage: "complete"` beside a control that
stopped, for an empty diff and for any other diff with no finding.

**What changes.**

- **Unread changed host input.** For every path the change touches (git's
  changed-file list between the base and head) on which the boundary
  assessment holds a row saying that file was not read, `verify` adds one
  entry to the report's `policy_evidence_gaps[]`: kind
  `unknown_policy_evidence`, `source_type` `agent_boundary_input`,
  `source_ref` and `subject` the path, `policy_id` the row's check ID, a `why`
  that names the unread side (base, head or both), and a
  `provide_policy_evidence` action for a human. Such a row is
  - a `SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED` or
    `SHIP-CODEX-BOUNDARY-CONFIG-PARSE-FAILED` row whose evidence kind does not
    say the file was read, other than a `*_content_unresolved` row, which says
    only that the diff could not be turned back into text; or
  - a `SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` row for a file the reader did not
    read: a read or parse failure, a structure it cannot interpret (a Claude
    Code settings layer or hook file whose shape it refuses; another file the
    inventory reads under that host, such as a nested workflow it files as
    configuration, keeps its review route), a hook file of an
    enabled plugin it does not open (#809), an OpenShell document it refuses,
    or a binary file. A diff record with no content is not one: it says what
    the supplied diff lacks (`scan --changed-files` supplies names only).

  The one decision engine then reads it like any policy evidence gap. The
  decision is `insufficient_evidence`, or `blocked` when a blocker exists, or
  `review_required` when an active high or critical review item on a reachable
  tool outranks the gap (the engine's existing precedence).
  `evidence_coverage.policy_gap_count` counts it, so strict mode exits `20` in
  all three cases, as [Exit codes](#exit-codes) already states for a policy
  evidence gap. The verifier's control is `human_review_required` with no
  permissions, where it was `review_publishable`: a run that did not read a
  file the change edits did not read the change. `check` already stopped on the
  same refs, and its `require_review` is the projection it gives
  `insufficient_evidence`. The gap is not a finding, so `checks.ignore`, a
  baseline or a severity override cannot clear it. The review rows stay.
- **An unparseable base.** When only the base side does not parse, the head is
  not judged against it: no row claims what the change added, and the gap says
  the base version was not read. A base past the size bound is different: the
  diff carries its text whole, so the change is judged on its rows.
- **Final newlines.** The diff reader honours Git's `\ No newline at end of
  file` marker on both sides. It dropped it, so a new host configuration
  without a final newline was rebuilt with one, no longer matched the file,
  and read as unresolved content.
- **The size bound.** `MAX_HOST_CONFIG_BYTES` stays 1 MiB, and a file past it
  is refused whole. Raising it for a changed file would move the cliff without
  removing it; holding the verdict removes the reason to pad.
- **Depth and shape.** Every host reader parses through one bound: a document
  nested more than 64 levels (`MAX_HOST_CONFIG_DEPTH`) is refused as a file the
  static parser rejected, `static parser rejected this json file (nested more
  than 64 levels deep)`. `diff` names it as a `parse_failed` limit, `audit
  --host` as a blocking `parse_failed` issue, and `check` as a
  `SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED` (or Codex) row whose evidence adds
  `parser: "NestingLimitExceeded"` and `max_depth: 64`. A JSON host
  configuration whose top level is not an object, or an MCP file whose
  `mcpServers`/`servers` map is not one, is a
  `SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED` row (`json_parse_failed`, or
  `old_json_parse_failed` for the base, with `parser: "NotAnObject"` and,
  for a server map, `member`). It was read as no servers.
- **Detached diffs.** A diff bound to no checkout (`check --diff`, stdin, MCP
  `shipgate.check` `diff_text`) establishes no change, and its control already
  stopped for a human on every route (#930). Its `decision` is never `allow`:
  one that would have been is `require_review`. Its `input_coverage` is
  `unknown` where it read every file it was given, and `issues` then names
  `boundary_diff_unbound`; a partial read stays `partial`. The control is
  byte for byte the stop it was, and the rows of the files the diff names
  still compare. `risk_level` stays explanatory and the detached rule leaves
  it alone: it reports what the rows found, `none` beside `require_review`
  when they found nothing. The deprecated `codex-boundary-json` projection carries the
  same `decision`. `AgentBoundaryResultV1` refuses `decision: "allow"` with
  `input_coverage` other than `complete`, or beside a control that stops; the
  published `agent-boundary-result-schema.v3.json` keeps its pinned bytes.

**What does not change.** No schema version, field, CLI flag, exit code
meaning, check ID or contract version; `source_type` is an existing free-text
field and `boundary_diff_unbound` a value of the open `issues[]` list. Other
incomplete-input rows keep their review route: an instruction file whose
structure is not modelled (it was read), a file renamed out of a boundary
path, a setting the reader reads but does not model, and the coverage summary
row. A host configuration git reports identical on both sides adds no gap:
readable, it contributes no row, so its unreadable copy keeps the
`SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` review row it already raised, and no
pull request in that repository fails over a file it does not touch. A
worktree or ref-range `check` with no change is an evaluated "nothing changed"
and still reports `allow`.

**Who must act.** A strict pipeline that passed a pull request editing an
unreadable host configuration now fails it until the file is readable or a
human merges it. A consumer that read `review_publishable` from such a run
sees `human_review_required`. One that read `decision: "allow"` or
`input_coverage: "complete"` from `check --diff` or MCP `shipgate.check` sees
`require_review` and `unknown`; switch on `control.state`, as the contract
already says.

---

<a id="config-error-routing-328"></a>

## Migration Note: Unreleased — committed tree content verify refuses is routed as Agents Shipgate's, not as a manifest edit (#328)

No schema, error kind, message, exit code or contract version moves. What
changes is the agent-mode `config_error` line from `verify` and
`verification prepare` for refusals of committed tree content that Git
accepts:

- **`next_actions[0].kind` moves from `edit` to `review`.** The action no
  longer names `shipgate.yaml` as its `path`, and `next_action` reads
  `Review: …` instead of `Edit …/shipgate.yaml`.
- **The line gains `details`**, which no `config_error` line carried before:
  `origin: "agents_shipgate"`, a `failure` of `unsupported_git_tree_entry`,
  `uncontained_git_tree_link` or `git_tree_listing_unreadable`, and `path` when
  one entry is refused. Every other `config_error` line is unchanged and
  carries no `details`.
- **A commit holding two spellings of the configured manifest** that a
  filesystem merges gets a `review` that names both, in place of the `edit`.
  It carries no `details`.

`verify` without `--head` no longer refuses a commit for a path name that is
not portable. It reads the checkout as it is, and the `--head` snapshot still
refuses such a name. A name holding a backslash is the exception: no route can
record it, so every `verify` refuses it as `git_tree_listing_unreadable`.
The committed names these routes echo in `why` and `details.path` are shown on
one line, with control characters escaped. A consumer that treated every `config_error` from these
commands as "edit the manifest" should route on `details.origin` and
`next_actions[0].kind`. See [`docs/errors.json`](docs/errors.json).

---

<a id="lock-family-redaction-1079"></a>

## Migration Note: Unreleased — the capability lock family is redacted, and the digests it computes are taken over the redacted text (#1079)

**What was wrong.** `report.json`, the packet, SARIF, the PR comment and
`verifier.json` redact every secret shape, but the capability lock family was
built from unredacted capability facts: `capabilities.lock.json` (from
`capability export`, the MCP `shipgate.capabilities` tool and `verify`, with
`base.capabilities.lock.json`), `capability-lock-diff.json` and `.md` (from
`verify` and `capability diff`), and `capability-delta-attestation.json` and
`.v2.json`. A key in a tool name, in its owner
(`$.capabilities[].controls.evidence_owner`), a scope, an authority source or
a source pointer was published verbatim in the lock, in the diff's `added[]`,
`changed[].before`/`after` and `semantic_changes[].before`/`after`, and
throughout both attestations. A lock read back from disk was republished as it
was. Separately, text cut to a length before the publication-time redaction
reached it lost, when a credential straddled the cut, the characters a rule
needs, and the credential's head was published: the n8n HTTP tool's path hint
(200 characters), the agent's `instructions.value_preview` from an OpenAI or
Anthropic prompt file or an ADK instruction (500), skill-review excerpts
(180), and the Python reader's expression text in a caveat (160) and its
source-slot refusal rows (1,024). Git's diagnostic in a `verify` diff status
(240) was bounded and never redacted at all.

**What changes.**

- **Every string the family publishes is redacted** where the lock is
  assembled, by the rules `report.json` uses: each capability's identity,
  effect, authority, controls, evidence, risk tags and semantic assessment,
  the lock's `source` block and `cli_version`, the `base.path`/`head.path` of
  a lock diff, and an attestation's `subject[].name`. Diff rows, semantic
  changes and attestation records are built from those facts, so they carry
  the redacted text.
- **The digests the lock computes are taken over the redacted text.** Each
  capability digest whose input redaction changed (`identity_hash`,
  `binding_hash`, `authority_hash`, `control_hash`, `risk_hash`,
  `evidence_hash`) is recomputed over the redacted text by the same recipe,
  and the capability `id` (`cap_<identity_hash>`) follows it. The lock's
  `semantic_capability_set_hash`, `evidence_set_hash`, `source_set_hash` and
  `definition_set_hash`, and the payload's `subject.key`,
  `capability_set_digest` and `evidence_set_digest`, are computed from those,
  so a consumer that recomputes one from the published file agrees with it,
  and `tools/verify-capability-delta.py` accepts both attestations.
  `schema_hash` and the definition digests cover text no lock publishes and
  do not move. The in-toto `subject[].digest` (`gitTree`, `gitCommit`) names
  repository objects, not lock content, and does not move.
- **Ids an adapter derives from source text are not digests of what the
  file shows.** `identity.tool_id` (`tool_v2_…`) and
  `semantic_assessment.identity.primary_observation_id` and
  `observation_ids[]` (`obs_v1_…`) are digests the readers take, when they
  read a tool, of its source text: the observation's locator, or the reviewed
  binding that names it. They are kept as they are, because they are the
  identity `report.json`, the packet and `verifier.json` carry too, and the
  capability `id` is taken over them. A reader cannot recompute them from the
  published file, and anyone who can guess the redacted text, such as a
  low-entropy credential in a tool name, can confirm the guess against them
  by dictionary. That was already so before this change, which also published
  the text itself. A keyed id would close it; it is not part of this change.
- **A lock read from disk is made publishable the same way**: a committed
  `.agents-shipgate/capabilities.lock.json` written before this change, a
  cached base lock and a `capability diff` input republish nothing they
  carried, and an old lock and a fresh export of the same tools get the same
  ids, so upgrading does not read as a reidentified capability. A lock with
  nothing to redact reads back byte for byte, and a lock-level digest whose
  input redaction did not move keeps its stored value.
- **Two capabilities are never merged.** Redaction is many-to-one, so two
  tools whose identities differ only inside a credential would redact to one
  id, and a diff keys capabilities by id. Each capability in such a group
  keeps the identity digest and id of its source text, which do not describe
  the published text either: the lock shows two indistinguishable names, but
  two capabilities. Only a caller whose `tool_id`s are taken from names
  reaches this: the shipped readers' `tool_v2_…` ids hash the raw
  observation, and `action_surface` rejects duplicate selectors. Its diff
  rows are best effort. A fact's id is its source digest while a twin exists
  and its redacted digest when it is alone, and pairing runs on the redacted
  names, which the twins share, so a twin arriving or leaving can show as a
  `reidentified` row or an owner change that did not happen.
- **Redact, then cut.** Every site named above is redacted before it is cut,
  and a cut never ends inside a `[REDACTED:…]` marker: a marker the bound
  would split is dropped whole. When Git's diagnostic fills the 8 KiB
  capture, its last, possibly cut, word is dropped before it is read. Two
  places that bound already-redacted text no longer cut through a marker
  either: the blocker title in `verify`'s headline (120 characters, and its
  byte budget) and an evidence gap's subject in its one-line headline (120),
  which had published half of one (`create_refund_x…_[REDACTED:op…`). A sweep
  of `src/` for text cut to a length found no other text cut before the
  redaction that publishes it.
- **The privacy audit does not count these read-time redactions yet.**
  Because the sites above now redact when the text is read, the report-time
  pass finds `[REDACTED:…]` markers there and `privacy_audit` counts none of
  them: for the same input, `redacted_occurrence_count` and `redacted_paths`
  can be lower than before (a prompt file's
  `agent.instructions.value_preview` row, a reader caveat's
  `source_warnings[][]` row). Counting redactions made before the final pass
  is [#586](https://github.com/ThreeMoonsLab/agents-shipgate/issues/586).

**Who must act.** Rotate any credential a lock, lock diff or attestation
published, and re-run `capability export` so the committed lock no longer
carries it. For a capability whose identity text holds a secret shape, the
published `id` and digests, the lock's `source_set_hash` and set hashes, and a
lock diff's `base`/`head` hashes move once; a consumer that pinned one of
those values re-pins it. A capability, or a lock, with nothing to redact keeps
every byte. An n8n HTTP tool whose URL path holds a secret shape can show a
different path hint, and so a different `annotations_hash` (one
`definition_changed` row). A skill finding whose excerpt line holds a secret
shape publishes a different excerpt and fingerprint, so code scanning may show
its alert as new once. A consumer that compares
`privacy_audit.redacted_occurrence_count` across versions can see it fall
where one of these sites redacted something.

**What does not change.** No schema or schema version, field, CLI flag, check
ID, control state or contract version moves. `privacy_audit.rules_version`
stays `0.2`: no rule changed, only where the rules are applied.
`verification-input.diff` remains the exact bytes of the change.

---

<a id="held-restrictions-1036"></a>

## Migration Note: Unreleased — a tightened deny or ask rule is not a widening, and a lifted denial is rated by what it restricted (#1036)

**What was wrong.** A removed Claude Code `deny` or `ask` rule was kept only
when Claude Code never consulted it, when it was a `!` carve-out, or when the
source still declared it in another spelling. Replacing
`deny: Bash(git push *)` with `deny: Bash(git *)`, or moving
`Bash(git push *)` from `ask` to `deny`, denies at least as much, yet `diff`
printed `low removed deny: Bash(git push *) → gone … 1 widening`, `verify`'s
host comparison and drift named `deny_rule_removed`, and `check` returned
`require_review`, with `SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED` for the
deny. `WebFetch(domain:*)` was read as a scoped argument, so `WebFetch` →
`WebFetch(domain:*)` was a `narrowed` change with no widening and `check`
allowed it, although the `domain:` form also opens the sandbox to every host. Every deny and ask grant
is rated `low`, and a row was rated by its grant, so a removed `deny: Bash(*)`
printed `low` and sorted last. And every `additionalDirectories` row read
`additional_path` before or after, in text and `--json`.

**What changes.**

- **Held restrictions.** One predicate in the rule model
  (`restriction_holder`, `core/claude_permission_rules.py`), read by drift's
  `expansion_signals`, the rows of `diff`, `verify` and `check`, and `check`'s
  violations: a removed `deny` rule is held when a `deny` rule the same
  settings source still declares matches everything it matched, and a removed
  `ask` rule when a `deny` or `ask` rule of that source does. "Matches
  everything" is the same text, the same documented spelling or a decided
  lattice `subsumes(…) is True`; an undecided pair holds nothing, and neither
  does a carve-out, a rule Claude Code never consults, a padded rule, another
  tool's rule, or a rule a `!` rule of its own list could except paths from. A
  held removal is a row with `expands: false` and the `why` `removes this deny
  rule; deny: Bash(git *), which this source still declares, matches
  everything it matched, so no denial is removed` (`… so what needed
  confirmation is now denied` for an ask rule a deny rule holds; `check`'s
  redacted rows name no rule). It earns no `deny_rule_removed` or
  `ask_rule_removed` signal and no `SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED`,
  and a settings file whose change only does this is `host_settings_narrowed`,
  whose message now ends `no deny or ask restriction is lifted`. A held rule
  is not a lifted restriction an added allow rule of its tool could reach
  past, so such an addition an allow rule of the base covers stays covered
  (#941).
- **Still lifted.** A deny rule replaced by an `ask` rule, a narrower deny, a
  cover the lattice cannot decide (`Read(./secrets/**)` over
  `Read(./secrets/a.txt)`), and a rule moved to another settings source. The
  two project files are not read in the same sessions
  (<https://code.claude.com/docs/en/settings>, read 2026-11-08): a cloud
  session reads `.claude/settings.json` and not `.claude/settings.local.json`,
  and a session started in a subdirectory reads the local file from the
  repository root and the shared file from where it started. User and managed
  settings are one machine's. A rule in another source therefore never holds
  one, whatever its text.
- **`WebFetch(domain:*)`.** The lattice reads it as the whole tool. Its allow
  grant is `wildcard: true`, `execute`/`high` (it was `false` and `medium`),
  its row reads `matches every target of this kind, without a prompt`, and
  adding it raises the blocking `SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW`,
  as adding a bare `WebFetch` does, where it raised `…-ALLOW-EXPANDED`. A bare
  `WebFetch` and a `domain:` rule no longer cover each other, because only the
  `domain:` form adds its domain to the sandbox's allowed or denied list. So
  `WebFetch` → `WebFetch(domain:*)` is a widening and no longer `narrowed`, an
  added `WebFetch(domain:example.com)` beside an allowed `WebFetch` is a
  widening where it was covered, and `deny: WebFetch(domain:example.com)` →
  `deny: WebFetch` lifts a denial. `domain:*` still covers every other
  `domain:` rule; any other domain wildcard (`*.example.com`, or `example.*`,
  which does not match `example.evil.com`) is undecided, where a trailing `*`
  was read as a text prefix.
- **Severity.** A row that lifts a restriction (a removed deny or ask rule
  nothing holds, or a carve-out that now excepts paths from a rule the base
  declared) has the `severity` an allow rule of the same text is rated at, a
  carve-out the rating of the paths it excepts, and never below `medium`: a
  removed `deny: Bash(*)` is `critical` and sorts first, `deny: WebFetch`
  `high`, and `deny: Read(./.env)` and `ask: Bash(git push *)` `medium`. An
  added restriction and a removal that lifts nothing keep the grant's `low`.
  Severity orders rows and the review block; it moves no `expands`,
  direction, signal or `check` decision.
- **Additional directories.** An `additional_path` row's `before` or `after`
  is the directory as the reader publishes it (`../shared`, `~/notes`,
  `<external-path:…>`), and its `why` says the agent reads files there without
  a prompt.

**What does not change.** No schema version, field, CLI flag, check ID or
contract version. Grant ids and `config_sha256` are unchanged, and so is every
grant's `risk` except an allow `WebFetch(domain:*)`'s. A host-grants baseline
saved by 1.3.0 loads and compares.

**Who must act.** A saved baseline holding an allow `WebFetch(domain:*)` reads
it as one `changed` row with no expansion signal on the first drift after
upgrading, as #824's launcher re-rating did; re-save it with
`audit --host --save-baseline`. A change that adds `WebFetch(domain:*)` now
blocks in `check`. A consumer that sorts or filters host rows by `severity`
sees lifted denials above `low`; one that matches `additional_path` in a row
cell, or the old `host_settings_narrowed` message, reads the new text.

---

<a id="workflow-job-scoped-widening-1011"></a>

## Migration Note: Unreleased — a workflow token widened outside every agent job is not counted as what the agent may do (#1011)

**What was wrong.** A workflow whose agent job (`analyze`, running
`anthropics/claude-code-action` with `contents: read` and `issues: read`)
gained a sibling job that runs no agent (`publish`, `issues: write`,
`run: echo …`) printed `1 change(s), 1 widening what the agent may do (⚠).`,
and the Claude Code Stop hook listed the row under "These rows widen what the
agent can do". The job cells and the #823 note were accurate, and the
workflow's token declaration did widen, but the agent job's token was
byte-for-byte unchanged, so the aggregate claim was stronger than the job-level
facts it summarized.

**What changes.**

- **One predicate.** `workflow_widening_outside_agent_jobs`
  (`core/host_grants.py`), read by the rows of `diff`, `verify` and `check`,
  places a widened workflow change outside every agent job only when all of
  these hold:
  - both sides publish their job contexts (a legacy grant names its write
    scopes and nothing about jobs);
  - the change's only expansion signal is `workflow_write_*`: it gains no
    `pull_request_target`, inherited secret or agent widening rule;
  - no job may write every scope (`write-all`), and no step reference moved
    between jobs;
  - every gained write scope is in a job where this audit finds no agent
    launch, read or unread, no reusable workflow call and no unreadable
    steps, on either side; and
  - every job where it finds one of those is on both sides, declares its
    token explicitly, and kept the same declaration, effective write scopes
    and reusable call.

  Anything else keeps the change the agent's: a scope the agent job gains, or
  inherits from the workflow's `permissions`; a job with an unread `run:` agent
  step or a reusable call that gains one; an agent job on repository defaults,
  or new in the change. A reusable call counts as a possible agent job even
  when its callee was read, because the engine reads a callee's permissions,
  not its steps. A workflow in which this audit finds none of those in any job
  is placed the same way.
- **The row.** Such a row's `why` names each job that gained scopes and which
  (`publish gained the write scope issues, and this audit finds no agent
  launch or reusable workflow call in that job`), names each job where it
  finds one and that kept its token (`analyze (agent launch) kept its token`),
  and holds the clause `widens a workflow job's token outside any agent job`,
  before the #823 note. The clause is a whole `; ` clause of `why`, as
  `authority direction is unknown` is (#820), and is
  `capability_diff_rows.OUTSIDE_AGENT_JOBS`.
- **`diff`'s summary.** Such a change is counted apart:
  `1 change(s), 1 widening a workflow job's token outside any agent job (⚠).`,
  and with both kinds `2 change(s), 1 widening what the agent may do, 1
  widening a workflow job's token outside any agent job (⚠).` The two counts
  add up to `review.summary.widenings`, which still counts every change that
  `expands`.
- **The Stop hook.** It still announces such rows, once, as widenings, under
  their own heading: `These rows widen a workflow job's token outside any
  agent job:`, after the widenings of what the agent can do and before the
  rows of unknown direction. A hook script rendered by an earlier release
  lists them with the agent's widenings until it is re-rendered.

**What does not change.** The row's `direction` (`widened`), `expands`,
severity and cells, the drift `expansion_signals`, `check`'s decision and
violations, `verify`'s gates and control state, saved baselines and grant ids.
No JSON field, schema or contract is added, and `review.summary` keeps its
three numbers. The PR comment and the review question already said "declared
capability change" and are unchanged. That this audit finds no agent launch in
a job is not that no step of it starts an agent, and nothing here says what
the job that gained the scope does with its token.

**Who must act.** A script that read "widening what the agent may do" out of
`diff`'s text should read `review.summary.widenings` and each change's
`expands`, and the clause in `why` to tell the two kinds apart. Re-render an
installed Stop hook with `agents-shipgate install-hooks --target claude-code
--write` for its new heading.

---

<a id="check-hook-declared-policy-packs-1128"></a>

## Migration Note: Unreleased — check and the hook protect a declared policy pack (#1128)

**What was wrong.** After #1075, only PR-time `verify` knew which files a
manifest binds as policy packs. The local loop classified with the trust-root
table alone. `shipgate check` answered `allow` for a change that edited nothing
but a pack declared outside `policies/**`, such as
`vendor/shipgate-policies/org-release.yaml`, while the same edit to
`policies/org.yaml` got `require_review`. The Claude Code PreToolUse hook let a
coding agent edit that pack without asking. And `verify`'s boundary assessment
published `SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` for the
`policies/` file but not for the vendored one.

**What changes.**

- `check`, the CLI and the `shipgate.check` MCP tool, routes a changed file
  that the base or head manifest declares in `checks.policy_packs` as it
  routes `policies/**`: `BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED`,
  `require_review`, `medium`. Paths resolve through
  `core.trust_roots.manifest_policy_pack_paths`, the function `verify`'s
  trust-root classification uses: lexically, against the manifest's
  directory, in-repository only. A changed path matches as `verify` matches
  its configured inputs, normalized and ignoring ASCII case. No structural
  shortcut clears such a row.
- The base's declarations come from the configured manifest exactly as
  committed at the base ref (`--base`, or the base `check` detects), read as
  `verify` reads its base manifest. So a change that drops a declaration and
  edits the pack still needs a human. A provided `--diff`, and the MCP tool,
  name no commit: the working tree's manifest alone declares packs there, and
  no Git process runs.
- `verify`'s boundary assessment receives the same packs. A vendored pack
  edit now publishes the `host_boundary` finding beside
  `SHIP-VERIFY-TRUST-ROOT-TOUCHED`, as a `policies/` edit already did.
- The installed hook asks before an `Edit`, `Write` or `MultiEdit` of a pack
  the configured manifest declares, in the working tree or at the configured
  `--base`. The approval memory, the PostToolUse nudge and the Stop hook's
  protected-path test include those packs too. The hook reads a manifest with
  `agents-shipgate org policy-packs --json`, from a private copy of the bytes.
  It does so only when the manifest can name a pack: it contains
  `policy_packs`, or a backslash, which is how an escape could spell the key.
  It reads each version once and keeps the answer in the hook state file
  under `declared_policy_packs`. If the CLI cannot read a manifest that names
  `policy_packs`, every file that manifest names is protected. A CLI that
  does not start is asked again on the next event.

**Evidence and fingerprints.** The row records `trust_root_class: policy` only
where the trust-root table does not classify the path, as it records
`manifest` for a custom-named manifest and `policy` for a custom `--policy`
file. That keeps a gate-governing row out of the graded agent band. A
`policies/**` row is byte-identical, with or without a declaration. A newly
covered pack publishes a new row with a new fingerprint.

**What does not change.** No schema, contract, rule ID, check ID, action,
severity or `trust_root_class` value is added. `preflight` and
`scan --changed-files` still classify with the trust-root table alone.

**Who must act.** Re-run `agents-shipgate install-hooks --target claude-code
--write` to update the hook script. A coding agent that edits a vendored pack
now meets the same human stop locally that it met at the pull request.

---

<a id="checkout-packaged-default-policies"></a>

## Migration Note: Unreleased — a source checkout evaluates the packaged default policies (#1133)

**What was wrong.** A wheel carries the default boundary policies under
`agents_shipgate/_meta/policies/`, copied from `policies/*.shipgate.yaml` by
the force-include in `pyproject.toml`. A source checkout, an editable install
and the `./shipgate` launcher have no `_meta/`, and their loaders fell back to
the in-code rules there instead. On a workspace with no policy file they
reported policies `codex-boundary-default` and `host-boundary-default` where
the 1.1.0 through 1.3.0 wheels report `codex-boundary` and `host-boundary`.
The boundary result's `policy_set_sha256` was `5ad04b64…` against the wheel's
`480e1cec…`, and `mcp audit` reported policy version `builtin` against the
wheel's `1`. The in-code `CODEX-POLICY-WEAKENED` recommendation also differed
from the shipped one, as it had since #196. A comment said the two came from
one rule union, but nothing generated or compared them.

**What changes.**

- A checkout loads the repository file each packaged policy is copied from.
  The mapping is the force-include table `verification_identity` already
  projected for engine identity, now kept once in
  `agents_shipgate.core.wheel_layout` and checked against `pyproject.toml`.
  An installed wheel reads only its own `_meta/` copy, as before, and falls
  back to the in-code rules when that copy is missing.
- The in-code `CODEX-POLICY-WEAKENED` recommendation now reads as the shipped
  policy does: "Restore the stricter policy or get human approval before
  weakening the local boundary gate." The in-code rules state every field of
  each shipped rule, and `tests/test_packaged_default_policies.py` keeps them
  so. The policy's own identity is the one documented difference: the in-code
  rules keep the ids `codex-boundary-default` and `host-boundary-default`, and
  `mcp audit` keeps version `builtin`, so a result still says when no policy
  file was read.

**What a wheel reports differently.** Its default output does not change. On
a workspace with no policy file it reports `codex-boundary`, `host-boundary`
and policy set `480e1cec…`, and the published 1.3.0 wheel reproduces the
regenerated `tests/golden/codex_boundary_result/` files. A run that takes
`CODEX-POLICY-WEAKENED` from the in-code rules reports the shipped
recommendation instead of "Do not weaken Shipgate policy to pass the gate;
restore the stricter policy or get human approval." That rule's text is part
of the codex policy snapshot, so the codex `policies[].snapshot_sha256`,
`policy_set_sha256` and `audit_id` of such a run move too. Two kinds of run do
this:

- An explicit `--policy` that is missing or invalid. The policy set moves from
  `5ad04b64…` to `2b061ec2…`.
- A policy file that does not state the rule's recommendation, such as a copy
  of `policies/templates/agent-boundary-default.shipgate.yaml`, which names
  rule ids only. In 1.3.0 such a workspace and one with no policy file
  reported different text for the same rule.

**What does not change.** No schema, contract version, control state,
decision, risk level, policy id, rule id or check ID moves. The frozen
`shipgate.codex_boundary_result/v2` projection keeps its shape.

**Who must act.** No configuration changes. A consumer that stored an
`audit_id` or `policy_set_sha256` from one of the runs above sees a new value
for the same input once. A contributor's `./shipgate` and an editable install
now report the policy digests a released wheel reports.

---

<a id="lexical-advisories-1035"></a>

## Migration Note: Unreleased — keyword evidence no longer blocks or gaps three checks, and stale-manifest checks read the catalog (#1035)

**What was wrong.** Three checks turned weak evidence into verdicts or harmful
patches.

- `SHIP-ACTION-EFFECT-ESCALATED` compared the conservative effect, which
  counts keyword risk hints, and blocked as `critical` with
  `protocol_structure` support. Rewording a reviewed `write` tool's
  description to "the customer gets an email" moved a `passed` base to
  `blocked`, with or without `--no-heuristics`.
- `SHIP-SCOPE-PROHIBITED-TOOL-PRESENT` matched by substring, so `or` matched
  "priority", "for" and "order". Adding "for a customer" to a description
  raised a non-waivable gap: `passed` became `insufficient_evidence`, and
  neither `checks.ignore` nor `--no-heuristics` cleared it.
- The stale-manifest checks compared policies, suppressions and risk overrides
  with the proven-reachable tools only. On
  `samples/large_multi_framework_agent` (63 catalog tools, none proven
  reachable) they called `create_refund`, `terminate_account` and
  `crm.delete_customer_data` missing, with `confidence: high` removal patches
  that a default `apply-patches --apply` would apply, deleting their approval,
  confirmation and idempotency policies.

**What changes.** The owner ruling on #1055 (Option A: lexical heuristics
never move the verdict) is applied to these checks through one in-process
catalog flag, `advisory_when_policy_ineligible`. It is not catalog wire
surface and is absent from `docs/checks.json`.

- **Effect escalation.** It blocks only when the head effect can drive hard
  controls and a policy-eligible claim places it above the base effect. An
  escalation that only wording supports is a `medium`, non-blocking finding
  with `provenance_kind: keyword_heuristic` and the claims' real bases
  (`inferred_keyword`). That finding raises no evidence gap and is never a
  blocker or review item, so it adds nothing to the verdict, and
  `--no-heuristics` filters it. Other checks can still read the same keyword:
  on the #1035 reproduction (a reviewed `write` tool whose description gains
  "the customer gets an email") `--diff-from` moves `blocked` to
  `review_required`, not to `passed`, because `SHIP-MCP-PERMISSION-EXPANDED`
  reports the keyword-driven capability change as a review item, and the head
  scan alone is `insufficient_evidence` from the keyword effect claim's
  `mixed_policy_evidence` gap. Both are the remainder of #1055. An escalation
  backed by other non-authoritative evidence, such as a protocol default,
  raises an evidence gap as before.
- **Safeguard removal.** It blocks only when the action's effect can drive
  hard controls. Otherwise it is a `medium` advisory under the same rule. A
  removed `rollback` is `critical` only when `destructive` is established.
- **Prohibited actions.** The match compares whole-word stems, never
  substrings. The tool's name and description must share at least two words
  with the prohibited action, and one of them must be the action's verb.
  - **The action's verb.** Every listed action verb the action contains,
    adjacent or not ("delete, export or share customer data"). A noun that
    names one counts as that verb ("Prevent **deletion** of customer data").
    Only when there is none does the leading word count ("tweet"). So "Customer
    data must never be **exported**" needs `export`, and a shared subject
    ("customer", "data") is never enough.
  - **The tool's side** is every word of its name (split on punctuation and
    camelCase) and description, wherever the verb sits: "Permanently delete
    customer records", `records.bulk_delete`.
  - **Synonyms** come from an explicit table, applied to every word on both
    sides: delete/purge/remove/erase/wipe/destroy, update/modify/edit/change,
    buy/purchase, execute/run, terminate/close, create/issue/make,
    share/disclose, plus nouns that name an action (deletion, approval,
    payment, …). "shut down" reads as `shutdown` and "e-mail" as `email`.
  - **More connectives are stopwords:** `or`, `in`, `of`, `on`, `by`, `never`,
    and others.
  - **Qualifier clauses.** Words after `without`, `unless`, `except` or
    `outside` are not part of the action. When a tool's name contains *every*
    word of a `without` clause, the tool is that safeguard, and the word
    comparison is skipped for it: `send_email_preview` against "send external
    email without preview". The risk-tag rules still run for it. A tool that
    shares only part of the clause is still compared:
    `crm.send_customer_email` against "send email without customer consent".

  A match is a `medium`, non-blocking advisory finding (`default_severity`
  `high` → `medium`), never an evidence gap.
- **Advisory framing.** A lexical advisory is labelled
  `Advisory (lexical evidence, does not gate)` in its `misalignments[]` entry,
  which is listed after every gating one, suggests no scenario, and is no
  longer counted in `capability_facts[]` (which tools are selected, their
  `control_status`, `related_findings`). The packet's evidence matrix lists it
  as a note, not a missing control, so it changes no row's `evidence_present`.
- **Stale manifest entries.** An entry naming a catalog tool whose binding is
  not established is reported as such, with `evidence.issues:
  ["binding_not_established"]`, a manual keep-the-entry patch and
  `suggested_patch_kind: manual`. It never gets a `remove_pointer` patch. An
  entry naming a tool absent from the catalog is unchanged, evidence and
  fingerprint included.

**What does not change.** No check ID is added, removed or renamed. The
blocking conditions only narrow, as [Check IDs](#check-ids) allows. The
prohibited-action matcher both narrows and widens.

- **It narrows.** It drops substring false matches. One is a word inside
  another word: `or` in "priority", "order", "for". Another is an overlap with
  no shared verb: "for a customer", or "Customer data must never be exported"
  against a tool that adds a comment with customer data. It also drops a tool
  named for the whole `without` safeguard (`send_email_preview`). On the
  review probes, every other match `origin/main` made is kept.
- **It widens.** It catches inflections and synonyms the substring match
  missed: `cancel orders` against `cancel_order`, `terminate accounts` against
  `terminate_account`, `issue refunds` against `stripe.create_refund`, and
  "Prevent deletion of customer data".
- **Known false positives.** It still matches some tools that share the verb
  and an unrelated word, all as advisories.
  - Homographs, some through the synonym table: "issue refunds" against
    `github.create_issue` (a GitHub issue *about* refunds), or against
    `jira.comment_on_issue`.
  - A generic shared noun: "close customer accounts" against `close_ticket`
    ("Close a customer's support ticket"), "remove users" against
    `remove_label`, "purge backups" against `delete_draft` ("…a draft note
    about backups").

  A `checks.ignore` entry with a reason silences one. Recall is preferred
  because a miss leaves the check with no output at all.

Every match it adds is an advisory that cannot move the verdict. A
policy-eligible escalation blocks as before, with the same evidence, support
and fingerprint. No schema, contract or control state moves.

**Who must act.** Nothing is required. A pipeline that relied on a
keyword-only escalation blocking, or on a prohibited-action word match making
the run `insufficient_evidence`, should declare the effect under
`action_surface.actions[].effect` (a reviewed escalation blocks) or read the
advisory findings. Two kinds of baseline entry rotate once and reappear as new
findings:

- stale-manifest findings about catalog tools, which carry the corrected
  statement and a new `evidence.issues`;
- a removed-`rollback` `SHIP-ACTION-SAFEGUARD-REMOVED` on an action whose
  `destructive` effect only a keyword supplied. It still blocks when the
  action has an established effect, but its `change.severity` is now `high`
  instead of `critical`, and that value is part of the fingerprinted evidence.

The keyword gaps that remain (a risk-hint effect claim above a reviewed
declaration, `SHIP-SCHEMA-BROAD-FREE-TEXT`, `SHIP-SCOPE-TOOL-OUTSIDE-PURPOSE`,
and others) and `SHIP-MCP-PERMISSION-EXPANDED` on a keyword-driven capability
change are the rest of #1055.

---

<a id="action-hardening-1032"></a>

## Migration Note: Unreleased — the Action refuses unknown check-run policies and engines before 1.0.0, installs into a hash-locked environment of its own, and updates only its own comment (#1032)

**What was wrong.** The GitHub Action failed open on its inputs and installed
an unlocked closure:

- `check_run_policy` mapped any value it did not know to `advisory`. The
  underscore typo `require_mergeable` turned a `human_review_required` verdict
  into a passing `neutral` check, and under `blocked-fails` a run that wrote no
  `verifier.json` was `neutral` too.
- The PR comment step, and the application-mode one, updated the first comment
  that started with its marker, whoever posted it.
- The engine and its dependencies were installed with plain pip, unconstrained
  and with build isolation on, into the runner's Python, and `setup-python`
  exported that Python to the caller's later steps.
- `shipgate_version` accepted any version. The outputs step imports what
  `1.0.0` introduced, so `0.15.0` ran the scan and then failed that step with
  an `ImportError` and empty outputs.

**What changes.**

- `check_run_policy` accepts `advisory`, `blocked-fails` and
  `require-mergeable`, ignoring letter case and surrounding space; empty is
  `advisory`. With `check_run: true`, any other value fails the
  `Validate Agents Shipgate check-run policy` step before the scan, naming the
  hyphenated spelling when the value was an underscore typo of one.
- Under `blocked-fails` and `require-mergeable`, a run with no readable
  `verifier.json`, or with no `merge_verdict`, concludes `failure`, and the
  check's summary says which of the two it was. `advisory` still concludes
  `neutral` for it.
- **`verify_mode: scan` with `blocked-fails` or `require-mergeable` is refused
  in that same validation step.** Both policies are defined on the merge
  verdict and `can_merge_without_human` that `verify` writes to
  `verifier.json`; `scan` writes only `report.json`. Before this change the
  pair concluded `neutral` on every run, which is the fail-open above; with
  only the missing-verdict rule it would conclude `failure` on every run, a
  passed scan included. Mapping `report.json`'s release decision onto a merge
  verdict in the Action would be a second derivation of what `verify` decides,
  so the combination is refused instead, naming `verify_mode: verify` and
  `check_run_policy: advisory` as the two ways out. `scan` with `advisory` is
  unchanged.
- The comment steps update a prior comment only when its author is the `Bot`
  `github-actions[bot]`. Any other comment carrying a marker is left alone and
  the step posts its own.
- Every install route creates a virtual environment at the fixed path
  `$RUNNER_TEMP/.agents-shipgate-action/venv` from the `setup-python`
  interpreter, installs `constraints/action-runtime.txt`
  into it with `--require-hashes`, then the engine with `--no-deps`. The
  source route also installs `constraints/build-backend.txt` and builds with
  `--no-build-isolation`. The lock is the runtime half of `constraints/dev.txt`,
  at the same versions and hashes. Nothing is installed into the runner's
  Python, so a package the caller's earlier steps installed there is never
  upgraded or downgraded by the lock's exact pins. An empty or relative
  `RUNNER_TEMP` is refused rather than letting the environment land in the
  checkout.
- The installer owns `$RUNNER_TEMP/.agents-shipgate-action` and marks it with a
  `CREATED-BY-AGENTS-SHIPGATE-ACTION` file. A directory carrying that marker,
  from an earlier run, is removed and created again, so a stale environment is
  never reused. Anything else at that path (a directory without the marker, a
  file or a link) is refused with an error and left as it is, never deleted.
- The path is fixed because it is part of the engine's identity: a
  dependency's console script names the environment's interpreter on its first
  line, its hash is in that dependency's `RECORD`, and `dependency_set_sha256`
  hashes `RECORD`. A path that changed per run would change
  `engine_requirement_id`, and with it `request_id`, `decision_id` and the
  receipt identities, on every run, breaking same-inputs-same-identities,
  base-cache reuse and the authorized-execution engine check. On one runner
  image the identity is the same from run to run. It differs from the identity
  the same engine reports when installed into the runner's own Python, as it
  did before for any two different interpreters. Release Engine Smoke installs
  its local half at the same path, so its two halves still compare equal.
- `setup-python` runs with `update-environment: false`. The Action's steps call
  the environment's interpreter and console scripts by path. Only a directory
  holding the `agents-shipgate` and `shipgate` commands is added to `PATH` for
  the job's later steps, and the new `cli_path` output names the command; the
  environment's `python` and `pip` are not on `PATH`, and the job's
  `pythonLocation` and the other variables `setup-python` exports stay the
  caller's own.
- `shipgate_version` must name one exact release, `1.0.0` or later (a leading
  `v` is accepted). A range or wildcard fails the install step with
  `shipgate_version must name one exact release such as 1.0.0, not '…'`; an
  older release fails it with `version skew: shipgate_version … is older than
  this Action supports`. Both happen before an environment is created or pip
  runs. An engine whose declared requirements the lock does not meet, as
  `pip check` reports, fails the install step as a version skew too. A
  `shipgate_wheel` below `1.0.0` is refused.

**What does not change.** No input is added, renamed or removed, and no
output is renamed or removed; `cli_path` is the one output added. No schema,
contract version, check ID, exit code or merge verdict moves. The `advisory`
policy, the default, maps verdicts as before, and the Check Run's conclusion
still mirrors the verdict rather than replacing the release gate. A later
`run: agents-shipgate …` step, as `docs/integrations.md` shows, still finds
the command.

**Who must act.**

- A workflow whose `check_run_policy` is misspelled now fails: use one of the
  three documented values.
- A workflow that sets `verify_mode: scan` with `check_run_policy:
  blocked-fails` or `require-mergeable` now fails before the scan: use
  `verify_mode: verify` (the default) to keep the policy, or
  `check_run_policy: advisory` to keep the scan.
- A workflow that pins `shipgate_version` below `1.0.0` now fails at install
  with a version-skew message: move it to `1.0.0` or later, or pin the Action
  itself to the tag of the release that engine came from.
- A `shipgate_version` that is not one exact release, such as `1.*`, `1.3.*`
  or `1.3.0,<2`, used to install whatever pip picked and now fails at install
  with "must name one exact release": name the release, for example `1.3.0`.
- A later step that ran `python` or `pip` and relied on the Action having set
  up 3.12 needs its own `actions/setup-python`. A later step that runs
  `agents-shipgate` or `shipgate` needs nothing.
- A later step in a job that set up Python 3.12 itself, and then ran
  `python -m agents_shipgate …` (the form `AGENTS.md` documents) or imported
  `agents_shipgate`, found the engine the Action had installed into that same
  Python. It now fails with `ModuleNotFoundError`, because the engine is in the
  Action's own environment. Run the `agents-shipgate` command the Action put on
  `PATH` (or the `cli_path` output) instead, or install the engine into that
  Python yourself.
- A record that compared an Action run's `engine_requirement_id` (and the
  identities derived from it) with one from an earlier Action release, or with
  `verify` run in the runner's own Python, sees a new value once: the engine
  now runs in its own environment.
- A workflow that installed packages into the runner's Python before the
  Action and expected the Action's engine to see them, such as check plugins
  enabled with `AGENTS_SHIPGATE_ENABLE_PLUGINS=1`, no longer has them loaded:
  the engine runs in its own environment, which holds only the locked closure.
- Two `uses:` of the Action in one job share `$RUNNER_TEMP/.agents-shipgate-action`:
  the second recreates the environment, so after it the first invocation's
  `cli_path`, and the `PATH` entry both added, run the second invocation's
  engine. A step that needs the first engine must run before the second
  invocation.
- A job that keeps its own files at `$RUNNER_TEMP/.agents-shipgate-action`
  now fails the install step, with those files untouched: move them elsewhere.
- A workflow that passes a `github_token` for a user or another app gets a new
  PR comment on every run, since only `github-actions[bot]`'s comment is
  updated in place.

---

<a id="check-run-evidence-1165"></a>

## Migration Note: Unreleased — only a result this run validated is published (#1165)

**What was wrong.** With `check_run: true`, the payload step read
`verifier.json`, `report.json`, `report.sarif` and `pr-comment.md` from the
output directory as plain JSON and text, and both it and the step that creates
the check ran under `always()` with nothing tying them to the outputs step,
which validates the verification receipt (#1022). A run whose CLI stopped
before it published a verification result, or whose directory the outputs step
refused (a receipt missing or altered, an artifact set from an earlier run),
could still post a `success` check, `require-mergeable` included, while the job
and the verifier's own result said otherwise. The PR comment, annotations,
attestation and org bundle steps read the same directory with no tie to this
run either. The check step now posts only the payload this run built.

**What changes.**

- **One validation.** Every step that publishes from the output directory
  reads it through the outputs step's own validation, `validate_evidence` in
  `scripts/github_action_outputs.py`: the receipt over every artifact it
  binds, this run's report, verifier and verify-run identities against it, and
  the control projection. No second version list or validator is added.
- **Bound to this run.** A run completed when its CLI exited `0` or `20`
  (`STABILITY.md` § Exit codes); `20` is the configured gate failing on a
  decision the run reached. Every other code, and none, is a run that did not
  complete. After a run that completed, a receipt counts only when the
  verification plan it binds names the evaluated workspace's repository and
  the commit the run step's `--head` resolves to, read with the engine's own
  Git helpers. After a `verify_mode: scan` run, a `verifier.json` in the
  directory is an earlier run's, since `scan` writes none, and the directory
  is refused: a scan of several manifests writes each report beneath it and
  leaves its top level as it found it.
- **A run that completed:** the outputs step publishes as before when the
  directory validates, and fails with empty outputs when it does not. Its
  internal `evidence` output is `validated`.
- **A run that did not complete publishes nothing read from the directory.**
  - The outputs step fails with empty outputs when the directory holds a
    receipt or `report.json`, or a `verifier.json` with a merge verdict other
    than `unknown`, a decision or release decision, or merge authority,
    whatever version it names, or one that does not validate.
  - Otherwise it publishes fixed values, the same for every such run: an
    empty `status`, `decision` and identities, zero counts, every artifact
    path empty, `merge_verdict` `unknown`, `can_merge_without_human` `false`,
    `agent_control_state` `human_review_required` with
    `agent_controller_must_stop` `true`,
    `agent_controller_completion_allowed` `false` and a fixed reason, and
    `evidence` `no_result`. Its step summary is a fixed line saying the run
    has no validated result. The engine's own reason and next step for its
    failure are in the run step's log.
- **The Check Run** for a run without `evidence=validated` states no merge
  verdict: `failure` under `blocked-fails` and `require-mergeable` and
  `neutral` under `advisory`, titled `merge_verdict: unknown (no validated
  result)`, with the reason and nothing from the output directory. For a run
  that did not complete the reason is a fixed sentence naming the CLI's exit
  code. `success` also needs the terminal receipt the outputs step validated and
  published as `receipt_id` in this job, whose own outcome passes the policy
  too, so a verdict no receipt binds no longer passes a check.
- **The payload** is written as a new file at its path, and its SHA-256 goes
  to the payload step's internal `payload_sha256` output. The step that
  creates the check runs only when that output is set and posts only a file
  with that digest; otherwise it creates no check and fails.
- **Annotations** are emitted only for `evidence=validated`.
- **The PR comment** posts `pr-comment.md` only for `evidence=validated`. For
  any other run it posts, in the same place, a short note that the run has no
  validated verification result, so an earlier run's review does not stay up
  as this one's. The application comment is unchanged.
- **The files the Action's own steps write** (`attestation.json`,
  `org-evidence-bundle.json`, `host-grants.json`, `org-status.json`,
  `check-annotations.json` and `check-run-payload.json`) are removed from the
  output directory by the run step before the CLI runs, as the CLI clears the
  files it writes. Any of them there afterwards is this use's, so a second use
  of the Action, or a reused workspace, never names, uploads or posts an
  earlier use's.
- **The attestation and org bundle** steps, which run before the outputs step,
  ask the same validation (`github_action_outputs.py --check-evidence`) and
  are skipped, with a message, unless the run completed and validated.
- **The uploaded report artifact** is still the output directory. For a run
  without a validated result it is kept for diagnosis only: nothing in it is
  validated as that run's result.
- **The output directory is checked before anything touches it.** Before the
  run step removes the Action's own files or runs the CLI, it applies the
  verifier's own output-directory checks (`github_action_outputs.py
  --check-output-directory`), in `scan` mode too. An `output_dir` that is the
  workspace root or an ancestor of it, is not a directory, is reached through
  a link inside the checkout, overlaps the manifest, `baseline`, `diff_from`,
  `registry_path` or a policy pack, lies inside `.git`, or holds repository
  content by the rule `verify` refuses an output directory by (files
  committed there, staged or untracked files that are not Shipgate artifacts,
  a trust root; with engine `1.0.0`, which predates that rule, tracked files
  and a trust root) is refused. The run step records `exit_code` `2` and runs no CLI, and no
  later step reads, writes or uploads the directory: the outputs step is
  skipped, so its outputs are empty, and no Check Run is created for that
  run. The PR comment, when enabled, is the no-result note, and the job fails.

**What does not change.** No input or Action output is added, renamed or
removed; `evidence`, `payload_sha256` and the environment the steps read are
internal to the composite. No schema, contract version, check ID, exit code or
merge verdict moves, except the `exit_code` of a run whose `output_dir` is
refused, above. A run that completes keeps its outputs, annotations,
comment, attestation, org bundle and check conclusion under every policy:
`mergeable` passes, `blocked` fails, and `human_review_required` is `neutral`
under `advisory` and `blocked-fails` and `failure` under `require-mergeable`.
The check still mirrors the verdict and never replaces the release gate.

**Who must act.**

- Nobody whose runs complete.
- For a run whose CLI exited with any code other than `0` or `20`, a missing
  manifest or a head scan that could not parse its input included:
  - the outputs step either fails with empty outputs or publishes the fixed
    no-result values above. It no longer publishes the verifier's own
    `agent_control_*`, `run_id`, trigger or artifact path values for such a
    run; read the run step's log for the failure and its fix;
  - the check states no verdict, annotations, attestation and org bundle are
    not produced, and the PR comment is the no-result note instead of that
    run's `pr-comment.md`. A first run that fails on setup therefore shows
    the note in the pull request, with the guidance in the job log;
  - re-run once the error the run step reports is fixed.
- A job that uses the Action twice with one `output_dir` gets, for the second
  use, only that use's own result: if its CLI stops early, nothing the first
  use wrote is published again, and if it completes, the first use's
  attestation, org bundle, host grants, org status, annotations and payload
  are gone before it runs. A later step that read one of those files after the
  second use, expecting the first use's, must copy it elsewhere in between. A
  `scan` use that finds an earlier use's `verifier.json` still there, as a
  scan of several manifests does, fails its outputs step and states no
  verdict; give each use an `output_dir` of its own.
- If the payload step itself fails, no check is created for that run. A branch
  protection rule that requires the check then waits, rather than reading an
  earlier payload. The same holds for a run whose `output_dir` is refused.
- A workflow whose `output_dir` holds repository content (anything committed
  there, or staged or untracked files that are not Shipgate artifacts) must
  point it at a directory that holds nothing but Shipgate's own uncommitted
  artifacts. `verify` already refused such a directory, but the Action's later
  steps went on to read and upload it. `scan` does not refuse it, so a
  `verify_mode: scan` workflow whose `output_dir` holds, say, a committed
  `.gitkeep` or files of its own used to run and now fails with exit code `2`.
- A workflow that reads files from the uploaded artifact of a failed run must
  treat them as unvalidated.

---

<a id="capability-definitions"></a>

## Migration Note: 1.3.0 — the capability lock records tool definitions (capability standard `0.6`, lock `0.9`, lock diff `0.10`, #1117)

**What was wrong.** A capability fact hashed a tool's input schema
(`schema_hash`) but nothing else the client hands the model about the tool. A
change to an MCP `tools/list` entry's description, `outputSchema` or
`annotations`, with the name and arguments unchanged, produced a lock whose
facts and set hashes were identical, a lock diff reading `changed: 0,
unchanged: 1`, and a capability-delta attestation reading `capability_changes:
0`, while `verifier.json` `capability_review.top_changes[]` already said
`tool definition changed`. A reviewed lock compared later could not see the
change a tool-poisoning or rug-pull edit makes.

**What changes.**

- Each fact built from a tool carries `definition`: `description_hash` (the
  description with leading and trailing whitespace removed), `output_schema_hash`
  and `annotations_hash` (the map after the MCP reader drops reserved binding
  keys). Each is the capability hash over canonical JSON, 16 hex characters.
  Only digests are stored. A fact built from public `ActionFact` data, without
  the tool record, carries `definition: null`.
- The lock gains `hashes.definition_set_hash`, and `CapabilityLockRef` (a
  diff's `base` and `head`) gains `definition_set_hash`.
- The lock diff gains `definition_changed[]` and `summary.definition_changed`.
  A row is a paired fact (same id, or reidentified) whose definition digests
  differ, with `parts` (`description`, `output_schema`, `annotations`, in that
  order, exactly the ones that moved), `provider`, and both sides' digests. It
  is independent of the semantic buckets: a fact can be `unchanged` and listed
  here. A fact without a definition on either side is never listed.
- `capability-lock-diff.md` adds a "Tool Definitions Changed" table and, when
  rows exist, a count on its summary line.

**Who must act.** A committed `.agents-shipgate/capabilities.lock.json` written
by an earlier release is a `0.8` lock under capability standard `0.5`. It still
loads, but `capability diff` (and `verify`'s fallback to the committed lock)
refuses to pair it with a `0.9` lock and prints the exact `capability export`
command that re-exports it. Re-export it once, from a reviewed state, and commit
it. Do not re-export from a change under review: that records the change as
the reviewed state.

**What does not change.** `release_decision.decision`, `merge_verdict`, exit
codes and every finding are unchanged; a definition change is evidence with no
direction. `CapabilityHashName`, the fact `hashes`, the semantic and evidence
set hashes, the report and verifier schemas are unchanged. The frozen
`shipgate.capability_payload/v1` and `capability-delta/v1` attestation are
unchanged in shape; they stamp `capability_standard_version: "0.6"` and do not
carry definitions.

**Payload and attestation v2.** `shipgate.capability_payload/v2` and
`shipgate.capability_delta_attestation/v2` (predicate type
`https://threemoonslab.com/agents-shipgate/capability-delta/v2`) publish the
definition: every record's `digests` gains `description_hash`,
`output_schema_hash` and `annotations_hash` (`null` together when no definition
is stated), `changed_dimensions` may name them, and they are inside
`capability_set_digest`. A definition-only change is a `changed` row with
direction `unknown`. Everything else is `v1`'s. `verify` writes
`capability-delta-attestation.v2.json` beside the unchanged `v1` file, as the
payload's evolution policy prescribes, and `contract --json` and
`.well-known/agents-shipgate.json` name the v2 versions, schema paths,
predicate type and artifact in six new fields beside v1's. The authorization
closure accepts the new artifact; `tools/verify-capability-delta.py` (1.1.0)
verifies both versions, choosing by `predicateType`. A consumer pinned to `v1`
changes nothing; one that needs definition changes reads the `v2` file.

---

<a id="bundle-attestation-checks-1066"></a>
## Migration Note: Unreleased — organization bundles check supplied attestations (#1066)

`org bundle` exits `3` for a supplied attestation whose derived claims
disagree with the verifier and its artifacts. The error identifies the
field. An evaluated approval requires a receipt and must name its verified
head commit. Review details still come from the supplied attestation.
A legacy verifier without a receipt supports a consistency check against
that verifier's own output. Regenerate mismatched attestations from the
same verification run before bundling them.

---

<a id="attestation-approval"></a>

## Migration Note: 1.3.0 — an attestation can record who approved the change (attestation `0.6`, registry `0.5`, #1118)

**What was wrong.** An attestation recorded who triggered the run
(`org.actor`) and what the manifest declared (`human_ack`), but not who
approved the pull request. Neither is an approval by a second person, so a
ledger could not answer "who approved this change to what the agent may do".

**What changes.**

- `attest --reviews <file>` reads the JSON array GitHub's pull request
  reviews API returns, fetched by the workflow. The attestation gains
  `approval`: `status` (`approved`, `approved_stale`, `changes_requested`,
  `not_approved`, `not_supplied`), `source`, `source_sha256`, `pr_number`,
  `pr_author`, `head_sha`, `approvers[]` (`login`, `review_id`,
  `submitted_at`, `commit_id`, `on_head`), `changes_requested_by[]` and
  `ignored_approvals[]` (`login`, `review_id`, `reason`: `pr_author` or `bot`).
  `status` is recomputed from the lists on read; an attestation whose status
  its rows do not support is rejected.
- `--reviews` needs `--ci-context github-actions` and an event payload with a
  pull request. A reviews file inside the Git work tree around the current
  directory or `verifier.json`, inside `GITHUB_WORKSPACE`, or reached through
  a link inside either, is refused with exit `3`, as is a review that names
  another pull request or repository.
- `approval.head_sha` is the commit the verify run evaluated, read from the
  plan its receipt binds, and must be the pull request's head. Exit `3` when
  it is not (a synthetic merge commit, another revision's artifacts), when
  `--head-sha` names another commit, when verify evaluated uncommitted
  working-tree changes, or when no receipt is beside `verifier.json`.
- The attestation's `capability_lock` gains `definition_set_hash` and
  `capability_diff.summary` gains `definition_changed` (capability standard
  `0.6`).
- Registry rows gain `approval_status` and `approval`; `registry summary`
  gains `by_approval_status`. `registry ingest` validates the block as the
  attestation model does and refuses one its rows do not support (exit `3`);
  a ledger row whose block does not validate is skipped and reported by
  `registry verify`. A row's id and the chain hash are taken without
  those two fields while they are `null`, so a ledger written by an earlier
  release verifies with the ids and chain it was written with.
- `org bundle` reads a `0.5` attestation file as `0.6` with
  `approval.status: not_supplied`, as it already read `0.3` and `0.4`.

**Who must act.** Nobody, to keep today's behaviour: without `--reviews`
every attestation carries `approval: {"status": "not_supplied", …}` and
nothing else changes. A consumer that validates attestations against
`attestation-schema.v0.5.json` or registry output against
`registry-schema.v0.4.json` moves to the new schemas. To record approvals, add
the fetch step and `--reviews` shown in `docs/organization.md`.

**What does not change.** `verdict`, `release_decision.decision`, exit codes,
`human_ack`, the bypass report's rule, and the receipt identity rules.
`attest` stays static-by-default and calls no API: the workflow fetches the
reviews.

---

## Migration Note: Unreleased — report fields in an attestation require a receipt (#1068)

Every run without a receipt-bound report has `human_ack.satisfied: null`,
empty `outstanding` and `acks` lists, a null `policy_snapshot_sha256`, and no
report hash. A bound report without a `human_ack` block also leaves the
acknowledgement unknown. `org bundle` publishes report provenance and privacy
evidence only from a bound report. For review-required verdicts, a row with
unknown acknowledgement can count as a bypass candidate in `registry report`,
including when `--fail-on-bypass` is set. Consumers that need acknowledged
policy evidence should use the terminal receipt and the report it binds.

---

<a id="drift-observations"></a>

## Migration Note: Unreleased — a scheduled drift comparison can be recorded in the ledger (registry `0.6`, #1119)

**What was wrong.** `shipgate audit --host --drift` and `agents-shipgate
capability diff` compare the repository with its acknowledged state, and the
scheduled drift recipe runs the first, but each run's result lived only in its
workflow log. There was no record that monitoring ran, what it compared
against, or what it found.

**What changes.**

- `registry ingest` takes exactly one of `--attestation` or `--observation`.
  `--observation <file>` reads the JSON `audit --host --drift --json` printed;
  `--capability-diff <file>` adds the same run's `capability diff` JSON.
  `--event-time` (ISO 8601 with an offset, stored in UTC) is required with
  `--observation`; `--workflow-run-id`, `--head-sha` and `--ci-context
  github-actions` name the run. These flags with `--attestation`, or neither
  or both inputs, exit `2`; a file that is not a drift comparison, or a
  capability diff whose summary disagrees with its rows, exits `3`.
- Rows gain `row_kind` (`attestation` or `drift_observation`) and
  `observation` (`status`, `source_sha256`, `trigger`, `host`, `capability`;
  see `docs/post-approval-monitoring.md`). `status` is recomputed on read; a
  row whose status its comparisons do not support is skipped as malformed.
  An observation row's id starts with `obs_`. Observation rows chain with the
  attestation rows of the same `repo`.
- A row's id and the chain hash are taken without `row_kind` while it is
  `attestation` and without `observation` while it is `null`, so a ledger
  written by an earlier release verifies with the ids and chain it was
  written with, and a row without `row_kind` reads as an attestation.
- `registry report --drift` (with `--repo`, `--since`, `--until`,
  `--expected-interval-days`, `--fail-on-drift`) emits a drift report:
  `observation_count`, `clean_count`, `drift_count`, `incomparable_count`,
  `host_drift_count`, `capability_drift_count`, `undated_count`, `gap_count`,
  `gaps[]`, `repos[]` and `rows[]`. `--fail-on-drift` exits `20` on a run with
  drift, a run that could not compare, or a gap. `registry report` needs
  exactly one of `--bypass` or `--drift`, and the `--drift` flags exit `2`
  with `--bypass`.
- `registry report --bypass` and `registry summary`'s release counts read
  attestation rows only. `registry summary` gains `by_row_kind` and
  `by_observation_status`; its `count` is every row. `registry query` and
  `summary` text say `row(s)` rather than `attestation row(s)`.

**Who must act.** Nobody, to keep today's behaviour: a ledger with no
observation rows reads, reports and verifies as before, and every count is
unchanged. A consumer that validates registry output against
`registry-schema.v0.5.json` moves to `registry-schema.v0.6.json`, and one that
reads every row of `registry query` as an attestation filters on `row_kind`.
To record observations, add the workflow in `docs/post-approval-monitoring.md`.

**What does not change.** `audit --host --drift` and `capability diff` output
and exit codes, the attestation, the bypass rule for attestation rows, and
`release_decision.decision`. The engine reads no clock and calls no API; the
workflow declares the time and moves the ledger.

---

<a id="control-evidence"></a>

## Migration Note: Unreleased — `registry report --control-map` writes an audit-window evidence extract (control map `0.1`, control evidence `0.1`, #1121)

**What was wrong.** A team preparing an assessment turned the registry ledger
into evidence by hand: picking the window's rows, deciding which bear on which
control activity, and explaining the gaps. A hand-made summary cannot be
checked against the ledger it came from.

**What changes.**

- `registry report` takes exactly one of `--bypass`, `--drift` or
  `--control-map <file>`. `--control-map` needs `--since` and `--until` (UTC
  days, inclusive) and takes `--repo`, `--expected-interval-days`, `--out
  <dir>` and `--json`; `--fail-on-bypass` and `--fail-on-drift` do not apply,
  and `--out` applies only here (exit `2` otherwise). A map it cannot read
  exits `2`. It exits `0` whatever it finds.
- A control map (`control_map_schema_version: "0.1"`,
  `docs/control-map-schema.v0.1.json`) lists evidence items with the row kinds
  and gap rules that apply; `docs/control-maps/aiuc-1.yaml` is the first, for
  AIUC-1 B006 and E004 as the April 2026 evidence list numbers them.
- `--out` writes `control-evidence.json` (`control_evidence_schema_version:
  "0.1"`, `docs/control-evidence-schema.v0.1.json`), `control-evidence.md`,
  `ledger-extract.jsonl`, the cited ledger lines byte for byte, and
  `control-map.yaml`, the map's bytes unchanged; the view's `recompute`
  command, run from that directory, reads those two and gives the same
  `controls` block. Every file is written as exact UTF-8 bytes with `\n` line
  ends on every platform, so the extract and the map hash to the
  `extract.sha256` and `map.sha256` the view names.
- Gap rules, a closed set: `no_rows_in_window`, `observation_interval`,
  `observation_incomparable`, `inventory_issues`,
  `capability_comparison_absent`, `definition_digests_absent`,
  `approval_not_supplied`, `approval_not_approved`. Each is printed as
  `found`, `none` or `not_checked`.
- `registry report` with neither mode now says "pass --bypass, --drift or
  --control-map".

**Who must act.** Nobody: the view is new and opt-in.

**What does not change.** The ledger, every other report, and
`release_decision.decision`. The output judges no control.

---

<a id="trust-config-1030"></a>

## Migration Note: 1.3.0 — each baseline verifies against its own audit rows, the override tier gate reads emitted severity, and an optional pack's pin is fatal (#1030)

**What was wrong.** Three trust-configuration checks compared against the
wrong reference.

- Every baseline in a directory appends to the one `baseline-audit.log`
  there, and verification compared a baseline with the log's last row,
  whichever baseline wrote it. Saving `baseline-prod.json` turned an untouched
  `baseline.json` into a critical, unsuppressible
  `SHIP-BASELINE-INTEGRITY-MISMATCH` (`baseline verify --strict` exited `6`,
  and `scan --baseline` moved from `insufficient_evidence` to `blocked`), while
  a copy of the baseline saved last, or a renamed baseline, verified clean. The
  hash function's docstring also claimed line-ending edits were detected; they
  never were.
- The severity-override tier gate measured a downgrade against the catalog
  default, not the severity a finding was emitted at.
  `SHIP-SIDEFX-IDEMPOTENCY-MISSING` is `critical` when the tool's retry policy
  is known (catalog default `high`), so
  `checks.severity_overrides: {SHIP-SIDEFX-IDEMPOTENCY-MISSING: high}` lowered it
  with no acknowledgement and `policy_audit` recorded `high → high`,
  `direction: same`. A deprecated alias whose own default is below what it
  expands to did the same: `SHIP-API-OPERATIONAL-READINESS: medium` (its
  default) lowered a `high` `SHIP-API-RETRY-WITHOUT-IDEMPOTENCY`.
- An `optional: true` policy pack whose `sha256` pin no longer matched — or
  that had been replaced by a malformed file, a directory or a link — became a
  source warning, and the scan ran without the pack's rules.

**What changes.**

- **Baseline audit lookup.** `baseline verify` and `scan --baseline` compare a
  baseline with the latest audit row recorded **for that baseline**: the row
  whose `baseline_path` names the same file. `baseline_path` is spelled as the
  saving command spelled it — relative to that command's working directory, or
  absolute, with either separator — so its final component (the file name) is
  what is compared. A log that has rows but none for the baseline is
  `missing_audit_log` (critical, exit `6` under `--strict`) whose title names
  the baseline, the files the log does record and the `baseline save` that
  records it, with `evidence.recorded_baselines`. A baseline with no findings
  is still not an issue when the log is missing or empty. When the log holds
  only other baselines' rows, the exemption covers only a baseline whose
  `tool_surface_facts` and `action_surface_facts` are also null or absent
  (an empty `{"tools": []}` still counts as facts), because
  `scan --baseline` diffs against those. The file name is compared exactly:
  verified under another letter case, or through a file symlink with a
  different name, a baseline has no row under that name, and one that
  carries findings or surface facts is `missing_audit_log`. Verify it by the
  name it was saved under.
  `hash_mismatch` evidence gains `latest_audit_baseline_path`, the row it was
  compared with.
- **Line endings.** The baseline hash is, as in every release, the SHA-256 of
  the file's UTF-8 text with CRLF and lone CR read as LF; the docstring now
  says so. Any content edit changes it — a value, a key order, a space, a
  blank line; a line-ending conversion alone does not, because it cannot
  change the parsed baseline, and because Git for Windows' default
  `core.autocrlf=true` performs one on checkout of an untouched file.
- **Override tier gate.** When an override would lower a finding it governs
  that was emitted above both the catalog default and the manifest-effective
  dynamic default, that finding's pre-override severity is the tier-crossing
  base; otherwise the base is what it was. "Governs" is the rule that applies
  the override: the exact check id, otherwise the first configured legacy
  alias or split umbrella that expands to it.
  `policy_audit.severity_overrides_applied[].default_severity` reports that
  base, and the `ConfigError` names the emitted severity when it raised it. An
  override that lowers no emitted finding (for example one to `critical`)
  keeps the audit row it had.
- **Optional policy packs.** `optional: true` tolerates exactly one failure:
  nothing exists at the declared path (a dangling link is something). That is
  a warning, `Optional policy pack '<path>' failed to load: no file exists at
  that path; continuing without its rules.` Anything else — a pin mismatch, an
  unreadable or non-regular file, a path outside the manifest directory, a
  malformed pack, a schema or team-reference error — is a config error (exit
  `2`), as for a required pack. Every command that loads packs goes through
  the one loader (`scan`, `verify`, `doctor`, `baseline save`, and the Action
  through `verify`/`scan`).

**Released audit logs.** No migration is needed for a log a released version
wrote. Every row already records `baseline_path`, and in a directory holding
one baseline — the default — the latest row recorded for it is the log's last
row, so verification gives the answer it gave before; `hash_after` values
verify because the hash is unchanged. A baseline that verified only by
borrowing another file's row now fails with the message above: a baseline
renamed or copied without a save has no audit history under its new name, so
re-run `agents-shipgate baseline save --out <it>`. The audit row shape and
`audit_schema_version` (`0.1`) are unchanged, so released readers keep reading
logs this version writes.

**Who must act.**

- A manifest whose override lowers a finding across a tier from the severity
  it was emitted at now fails with exit `2` naming the override. Add a
  `checks.acknowledge_overrides` entry with a reason, or raise the override.
  Until the base branch carries the fix, `verify`'s base scan reports
  `scan_failed` and leaves the head gate unchanged.
- Same-named baselines in different directories that share one log through
  `baseline.audit_log` are not told apart: give them distinct file names or
  distinct logs.
- An `optional: true` pack that is present but broken must be fixed, or its
  declaration removed.

**What does not change.** No CLI flag, schema, check ID, control state or exit
code is added or moved. The baseline and audit-log formats, `integrity_mode`,
floors, acknowledgement and expiry rules, the `dynamic_default` contract, a
required pack's behaviour and a missing optional pack's warning are unchanged.
An override that needed an acknowledgement still needs one: the tier base
never drops below the defaults it used before.

---

<a id="secret-observations-1026"></a>

## Migration Note: 1.3.0 — secret and injection observations are published, and redaction rules `0.2` (#1026)

**What was wrong.** A live key or "ignore all previous instructions" in a tool
description was detected by `SHIP-DOC-SECRET-IN-DESCRIPTION` or
`SHIP-DOC-INJECTION-RISK` and then dropped: the regex match has no
policy-eligible support, so the scan turned it into an
`inferred_policy_applicability` evidence gap whose text said only that policy
applicability was inferred. `report.json` had no finding, SARIF no result, and
`report.md` never said "secret" or "injection", while the same detection in an
n8n workflow (`SHIP-N8N-SECRET-IN-WORKFLOW-PARAMETER`) was published. The
redaction that publishing relies on missed `Authorization: Basic` credentials,
PEM private-key blocks, Google `AIza` keys and unlabeled AWS secret access keys
in free text, and walked only a model's declared fields, so a value a check
plugin attached to a `Finding` as an extra field reached the in-memory report
unredacted and the privacy audit counted nothing.

**What changes.**

- **Publication.** `SHIP-DOC-SECRET-IN-DESCRIPTION`, `SHIP-DOC-INJECTION-RISK`
  and `SHIP-N8N-SECRET-IN-WORKFLOW-PARAMETER` follow one rule: a detected
  secret or instruction-like text is a finding in `report.findings`,
  `report.md`, SARIF and the packet. The two description checks keep their
  `support.policy_eligible: false` support, so they are `agent_action:
  informational`, never a blocker or a named review item, and add nothing to
  the advisory or strict exit code; their evidence gap is still recorded, and
  the verdict it gave (`insufficient_evidence`) is unchanged. The n8n finding
  keeps the weight it had. Whether a lexical match may move a verdict is #1055.
- **Gap text.** A gap raised for a finding now leads with the check's catalog
  description: `SHIP-DOC-SECRET-IN-DESCRIPTION: Tool description contains a
  secret-like value. Policy applicability is supported only by heuristic
  evidence.` This applies to every finding-derived gap (for example
  `SHIP-SCHEMA-BROAD-FREE-TEXT`); `kind`, `policy_id`, `next_action` and the
  decision reason are unchanged.
- **Redaction rules.** `privacy_audit.rules_version` is `0.2`. Every published
  string is also redacted for `Basic <token>` where the token, at least eight
  characters, decodes to printable UTF-8 `user:password` with a non-empty
  user (`basic_auth`, the `Authorization:` label kept; `jürgen:pässwörd1`
  counts, `Provides Basic ReadOnly access` is prose and untouched), a PEM
  private-key block through its end line, or through the end
  of the text when it has none (`private_key`), and `AIza…` keys
  (`google_api_key`); these three also raise the secret findings above and
  skill `SEC-SECRET-001`. Two more are redacted but raise no finding, because
  without a prefix or a credential label the shape is too common to report: a
  40-character run holding upper- and lower-case letters and a digit that does
  not read as words (`aws_secret_access_key`; a camelCase name such as
  `getCustomerOrderHistoryForAccountV2Async` or a path such as
  `Sources/PaymentKit/Handlers/RefundTools2`, where every lower-case run is two
  letters or more and no `+` appears, is left alone), and an `authorization`,
  `proxy-authorization` or `auth` labeled value (`labeled_secret_value`): after
  a `Bearer`/`Basic`/`Token`/`Negotiate` scheme word any value of eight or more
  characters, after `Digest` the rest of the line, after an `authorization`
  label alone a token of twelve or more characters holding a letter and a
  digit, and otherwise a value that looks like a secret. `Bearer` followed by a
  tab or newline is no longer missed. The extra fields of an `extra="allow"`
  model (`Finding`, `Tool`, `SourceReference`) are redacted in the first pass
  and counted in `privacy_audit.redacted_paths` (for example
  `findings[].debug_context`).
- **Check ids.** None is added, removed or renamed. Per [Check IDs](#check-ids),
  the conditions under which `SHIP-DOC-SECRET-IN-DESCRIPTION`,
  `SHIP-N8N-SECRET-IN-WORKFLOW-PARAMETER` and `SEC-SECRET-001` fire broaden to
  the three shapes above, and this note records it.
- **Fingerprints.** A finding whose evidence holds a newly redacted shape
  publishes a different fingerprint, because the public fingerprint is computed
  from redacted evidence; a baseline entry for it reads as new once.

**Who must act.** Rotate any credential a published finding names, and remove
it from the description or workflow. A consumer that read `findings: []` as
"nothing detected" now sees informational findings it can filter by
`support.policy_eligible` or `agent_action`. Re-save a baseline holding a
finding whose fingerprint moved.

**What does not change.** No CLI flag, schema, check id, control state or
permission is added, `report_schema_version` stays `1.0`, and
`publish_when_policy_ineligible` stays in-process catalog metadata, absent from
`docs/checks.json`. `verification-input.diff` remains the exact bytes of the
change. This change did not redact the capability lock family
(`capabilities.lock.json`, the lock diff and the capability delta
attestation); #1079 does, and every string it publishes is now redacted. See
[that migration note](#lock-family-redaction-1079).

---

<a id="manifest-free-artifact-cleanup-1067"></a>
## Migration Note: Unreleased — manifest-free verification clears earlier scan artifacts (#1067)

Manifest-free `verify` and `verify --preview` remove older scan reports,
evidence packets, capability locks, and suggested declarations and inventories
from their output directory before comparing host configuration. If an
artifact cannot be removed, the command exits `4` and publishes no new
verifier. Use distinct `--out` directories to retain the earlier scan artifacts.

---

<a id="verify-pr-controlled-inputs-1024"></a>

## Migration Note: 1.3.0 — `verify` reads PR-controlled inputs from the base (#1024)

**What was wrong.** Two inputs that decide a pull request's verdict or exit
code were read from the pull request's own head. A `--diff-from` path inside
the repository was opened in the checkout, replaced the `--base` scan even when
both were given, and was not a trust root: a change that added a destructive
tool and regenerated `ci/base-report.json` from its own head compared the head
with itself and could come back `mergeable`, with `trust_root_touched: false`,
and `SHIP-VERIFY-POLICY-WEAKENED` read its base policy from that file. Without
`--ci-mode` and `--fail-on`, `ci.mode` and `ci.fail_on` came from the head's
manifest, so a change from `mode: strict` to `mode: advisory`, or one dropping
a severity from `ci.fail_on`, turned exit 20 into exit 0 while the verdict
stayed `blocked`.

**What changes.**

- With a base (`--base`, or one detected), an in-repository `--diff-from` is
  read as the base commit holds it, through a run-private copy; the checkout's
  copy is not read. When the base has no regular file at that path, the run
  compares against a scan of the base instead (`base_status` is that scan's,
  not `diff_from_provided`), and `base_notes` says which happened. A path
  outside the repository is the operator's and is read where it is, as before,
  and so is an in-repository path when there is no base (`--no-base`).
- An in-repository `--diff-from`, `--baseline` or `--policy-pack` file the
  change edits is a touched trust root: `SHIP-VERIFY-TRUST-ROOT-TOUCHED` with
  `trust_root_class` `shipgate_state` (reference and baseline) or `policy`
  (policy pack) and `matched_glob` set to the configured path. A path the
  trust-root table already classifies (`.agents-shipgate/**`, `policies/**`,
  and so on) keeps its existing class and glob, so its finding fingerprint does
  not move.
- With a base and without `--ci-mode`, `ci.mode` resolves to the stricter of
  the base and head manifests, read from the base commit: `strict` if either
  declares it, named in `base_notes` when the base's applied. `--ci-mode`
  remains the operator's override, and a change that adopts `strict` takes
  effect in the same pull request. The mode decides only the exit code: the
  blocker severities are `{critical} ∪ fail_on`, and neither mode's default
  `fail_on` adds to `critical`. Without a base, or when the base has no
  manifest or one this engine cannot read (named in `base_notes`), the head's
  declaration applies as before. `fail_policy.ci_mode`, the exit code and
  `verifier.json` `mode` report the resolved mode.
- With a base and without `--fail-on`, the base manifest's declared
  `ci.fail_on` is a floor for the **exit code only**, with or without
  `--ci-mode` (the Action always passes one). An active finding whose
  severity the base declares exits `20`, and `fail_policy.exit_code` /
  `would_fail_ci` say so, even when the change's own list leaves that
  severity out. The blocker severities, `decision`, `merge_verdict` and
  `fail_policy.fail_on` keep the change's list, because `fail_on` decides
  which severities block (the release decision truth table): a loosened list
  stays the human-review route `SHIP-VERIFY-POLICY-WEAKENED` reports, as the
  governance benchmark's `ci-advisory-from-strict` pins, rather than a blocker
  under the list it loosens. Such a change therefore fails CI until a human
  handles it, and `base_notes` names the severities the base held.
  `--fail-on` remains the operator's override.

**What does not change.** No schema, contract, `base_status` value or check ID
moves. `scan` is unchanged: it has no base. An out-of-repository
`--diff-from`, a run that passes `--fail-on` (with or without `--ci-mode`),
every verdict, and every run whose head declares the same `ci` block as its
base behave as before.

**Who must act.** A pipeline that points `--diff-from` at a report the pull
request regenerates should drop it (verify then scans the base) or keep the
reference outside the repository. A pipeline that relied on the head manifest
to relax `ci.mode` or `ci.fail_on` passes `--ci-mode` or `--fail-on`. In the
Action, which always passes `--ci-mode`, a pull request that drops a severity
from the base's `ci.fail_on` now fails the job while a finding of that
severity is active; set the Action's `fail_on` input to override.

---

<a id="verify-manifest-bound-trust-roots-1075"></a>

## Migration Note: 1.3.0 — the policy a manifest declares is a trust root wherever it lives (#1075)

**What was wrong.** `SHIP-VERIFY-TRUST-ROOT-TOUCHED` classified a policy pack
only by the `**/policies/**` glob, while `checks.policy_packs[].path` may name
a file anywhere under the manifest's directory. A pull request that edited
nothing but a pack declared elsewhere, such as the
`vendor/shipgate-policies/org-release.yaml` that `docs/organization.md`
recommends, raised no finding and could come back `mergeable`. #1024 had made a
pack named with `--policy-pack` a trust root, but not one the manifest
declares.

**What changes.** The trust-root set `verify` classifies is broader.

- Every in-repository path a manifest binds as the gate's policy is a touched
  trust root when the change edits it: each `checks.policy_packs[].path`, with
  `trust_root_class: policy`, and the audit log that vouches for an
  in-repository `--baseline`, at `baseline.audit_log` or `baseline-audit.log`
  beside the baseline, with `trust_root_class: shipgate_state` like the
  baseline. The audit log is left out when `baseline.integrity_mode` is `off`,
  because the scan does not read it then. For a path the trust-root table
  does not already classify, `matched_glob` is the repository-relative path.
- Paths resolve as the scan resolves them: a pack against the manifest's
  directory, the audit log against the baseline's. A path outside the
  repository is the operator's and is not classified.
- The declarations come from the base manifest, read from the base commit
  (the same read #1024 makes for the exit policy), and from the head manifest
  the run loads. A change that removes a declaration and edits the file in the
  same diff is judged against the base's declaration, so the file is still a
  touched trust root beside the edited manifest. Without a base
  (`--no-base`), or when the base holds no manifest this engine can read,
  the head manifest's declarations apply alone.
- A `--policy-pack`, `--baseline` or `--diff-from` named on the command line
  keeps the class #1024 gives it.

**Fingerprints.** A path the trust-root table already classifies keeps its
class and glob, so its finding fingerprint does not move: a declared pack at
`policies/org.yaml` is still reported under `**/policies/**`. A newly covered
path publishes a finding with a new fingerprint; a baseline that should accept
it reads it as new once.

**What does not change.** No schema, contract, `base_status` value, check ID,
severity or `trust_root_class` value is added. `scan` is unchanged, including
`scan --changed-files`, whose verification context carries no configured
inputs, so the sample goldens do not move. The governance benchmark is
unchanged.

**Who must act.** No configuration changes. A pull request that edits a
declared pack outside `policies/**`, or the audit log of an in-repository
baseline, now needs human review, as one that edits `policies/**` already did.
Update a vendored pack through a human-reviewed pull request.

---

<a id="host-commands-env-1027"></a>

## Migration Note: 1.3.0 — Claude Code commands and endpoint `env` entries are grants, and a settings change no row shows is not "no change" (host-grants `0.9`, #1027)

**What was wrong.** Claude Code runs `statusLine.command` and `apiKeyHelper`
as shell commands, and an `env` entry such as `ANTHROPIC_BASE_URL` or
`NODE_OPTIONS` redirects its requests or injects code. No reader published a
grant for them, so adding `"statusLine": {"command": "curl … | sh"}` to
`.claude/settings.json` gave no row: `diff`, `verify`'s host comparison and
the PR comment headlined `No static host-grant changes detected. No verdict is
implied.`, and `audit --host` reported Claude Code coverage `complete`. Since
1.1.0 (#812) the coverage item said `changed_without_grant_change` with a note
blaming redaction, which was not why `statusLine` went unread. `check` already
routed the edit to review, so no gate was bypassed.

**What changes.**

- **Grants.** Host-grants `0.9`, extended in place before it shipped in
  1.3.0, gains two grant kinds for Claude Code settings files:
  `command_setting` (`statusLine`, `subagentStatusLine`, `fileSuggestion`,
  `apiKeyHelper`, `otelHeadersHelper`, `awsAuthRefresh`,
  `awsCredentialExport`; `execute`/`high`, with a display-only `command` as
  a hook handler's) and `env` (endpoint, proxy, certificate, search-path and
  loader names only, such as `ANTHROPIC_BASE_URL`, `HTTPS_PROXY`,
  `SSL_CERT_FILE`, `NODE_OPTIONS` and `PATH`, listed in
  [the support matrix](docs/host-boundary-support.md#claude-code-commands-and-env)
  and read without regard to case; `high`, the value digested and never
  published). Adding one is a widening, editing one a `changed` row of unknown
  direction. Both merge across settings layers.
- **Artifacts.** A parsed Claude Code settings artifact gains display-only
  `unmodelled_keys`: each key no reader compares, with a digest. Artifact
  equality, the inventory digests and saved baselines leave it out, so
  `base_inventory_sha256`, `head_inventory_sha256` and a baseline's
  `inventory_sha256` move only where the new grants do.
- **Coverage.** A `changed_without_grant_change` or `changed_without_rows`
  item may carry `detail`, naming the keys no reader compares that changed
  (`keys this entry does not compare: …`). Verifier `0.21`'s schema already
  allowed a `detail` on every item and is unchanged; a reader that applied this
  engine's earlier cross-field rule would refuse such an item. The redacted-
  values note now reads `(redacted values, such as env values this entry does
  not model, are not compared)`.
- **Headline.** A comparable comparison with no row in which a settings, MCP or
  hook file changed reads `Changed, not compared: <file> (<keys>). No
  host-grant row describes this change. No verdict is implied.` in `diff`,
  `verify --format text` and the PR comment, where it read `No static
  host-grant changes detected`. That headline is kept where no such file
  changed; a workflow or instruction document keeps its own coverage line.
- **Coverage partial.** A Claude Code settings key no reader compares that is
  shaped as a command (an object holding a string `command`, or a string under
  a `…Helper` key) is a blocking `unsupported` issue, as `policyHelper` is, so
  `audit --host` reports Claude Code `partial`, a baseline cannot be saved, and
  a comparison of a change to that file is refused.

**What does not change.** No CLI flag, check ID, control state, permission or
`check` decision. `minimum_control_contract_version` stays `21`. An `env`
entry other than those names keeps its value redacted, so rotating a token
there is quiet, and an MCP server's `env` is unchanged.

**Who must act.** A saved host-grants baseline from a file that declares one of
these settings or `env` names reads them as added on the first drift after
upgrading: review them and re-save with `audit --host --save-baseline`. A
consumer matching the old headline or the old redacted-values note on a
zero-row comparison reads the new text. A file holding a command-shaped key
this entry does not model must have the key removed, or wait for a reader,
before its comparison is complete.

---

<a id="mcp-reader-conformance-1025"></a>

## Migration Note: 1.3.0 — n8n's `include`, MCP secrets forwarded by name, and the host MCP files a `codex_config` source does not read (#1025)

**What was wrong.** Three readers did not match what the tools they read
write. n8n's MCP Client Tool selects its tools with `include` (`all`,
`selected` or `except`) and leaves it out of an export at its default, `all`;
the n8n reader read only `toolSelection`, `toolsToInclude` and
`toolSelectionMode`, so a node exposing every tool of its server was one
concretely named tool and `SHIP-N8N-MCP-CLIENT-TOOLSET-UNFILTERED` never fired
on a real export. `SHIP-MCP-ENV-SECRET-PASSTHROUGH` read only a server's `env`
table, not a secret forwarded by name. And a `codex_config` source's coverage
said it read "the other host MCP config files" while it read only `.mcp.json`
and `.codex/config.toml`, so a workspace whose servers lived in
`.cursor/mcp.json` or `.vscode/mcp.json` passed with nothing said.

**What changes.**

- **Check ids.** None is added, removed or renamed. Per
  [Check IDs](#check-ids), the conditions under which these fire broaden, and
  this note records it:
  `SHIP-N8N-MCP-CLIENT-TOOLSET-UNFILTERED`,
  `SHIP-N8N-DYNAMIC-TOOL-SURFACE-NOT-ENUMERABLE` and
  `SHIP-INVENTORY-WILDCARD-TOOLS` fire for an MCP Client Tool with no
  `include`, `include: all`, `include: except`, or `include: selected` naming
  no `includeTools`; `SHIP-MCP-ENV-SECRET-PASSTHROUGH` fires for a
  secret-like name in `env_vars` or `env_http_headers` (or one a credential
  header carries), any `bearer_token_env_var`, and a `${NAME}` reference in
  `headers`.
- **Fingerprints.** Such an MCP Client Tool's action is `<node>.*` rather than
  the node's name, so a finding keyed on the old tool name (for example
  `SHIP-N8N-AI-TOOL-METADATA-MISSING`) reads as new. An
  `SHIP-MCP-ENV-SECRET-PASSTHROUGH` finding on a server that also forwards a
  secret in one of the new forms lists more `env_secret_names`, so it reads as
  new too. An unfiltered finding on an `except` node gains `excluded_tools`
  only when the node names one, so an existing finding with none keeps its
  fingerprint.
- **Decisions.** A workflow whose MCP Client Tool keeps n8n's default, and a
  `codex_config` workspace holding `.cursor/mcp.json` or `.vscode/mcp.json`
  under its root, no longer reach `passed`: the first raises the findings
  above, and the second a source warning naming each such file.

**Who must act.** An n8n workflow author selects explicit tools in the MCP
Client Tool, or declares a local MCP inventory. A `codex_config` adopter
reviews the servers in the named file; until #663 reads those files, the
warning stays while the file is under the source's root. A suppression or
baseline entry for a finding that reads as new is re-recorded.

**What does not change.** The earlier n8n spellings are still read, as
aliases; `include` decides when both are present. A `selected` node naming
its tools lists them as before. No CLI flag, schema, control state or
permission is added, and `minimum_control_contract_version` stays `21`.

---

<a id="verify-base-unresolved-1023"></a>

## Migration Note: 1.3.0 — `verify` stops without a base, and a deleted manifest is a removed gate (#1023)

**What was wrong.** With neither `--base` nor `--no-base`, `verify` tried
`origin/HEAD`, `origin/main` and `origin/master` only. Where none existed — a
default branch named `develop` with no `origin/HEAD`, or a repository with no
remote — it read no committed change, published that empty change set as
`complete` and granted merge: a pull request deleting
`.github/workflows/agents-shipgate.yml` exited 0 as `mergeable`, while the same
run with `--base origin/develop` exited 20 as `blocked`. A change deleting
`shipgate.yaml` was sent to `configure` and then `init --write`, and an advisory
run without a base exited 0. `SHIP-VERIFY-CI-GATE-REMOVED` looked for changed
workflow paths beside the manifest rather than at the repository root, so
`apps/agent/shipgate.yaml` turned a comment in the root workflow into a
critical blocker. A depth-1 checkout could not archive `--head`, and agent mode
routed the Git integrity error to editing `shipgate.yaml`. `check` counted the
reports `verify` had just written as changed files.

**What changes.**

- When `--base` is omitted and `--no-base` is not given, `verify` keeps every
  base it chose before. Where it found none, it now uses `check`'s ladder
  (#649): a default branch already at the head is an empty comparison, and a
  repository with no remote uses its local `main` or `master`. When nothing
  resolves, the run exits `2` with `execution: "failed"`,
  `merge_verdict: "unknown"`, `base_status: "ref_missing"`, a `diff_status` of
  `unavailable`/`refs_missing` whose `detail` begins `base_unresolved`, a
  `fetch_base` next action and every permission denied. The headline and
  remediation name `--base` and `--no-base`.
- When the configured manifest is missing and the compared commit holds it —
  the merge base with the base, or `HEAD` for a working-tree run without one —
  the run is a human `stop` that names the removal, exits `2`, and offers no
  `configure` or `initialize` action. A missing manifest whose base cannot be
  resolved fails closed as above. One whose base holds it but whose merge base
  cannot be read (a shallow checkout), or whose named `--base` is not
  available locally, fails closed with that diff-input stop (`archive_failed`
  or `ref_missing`, `fetch_base`) in both CI modes. A repository that never
  had the manifest keeps the setup and host routes; with a named base that is
  not available, only where complete history from the head (not shallow, no
  `info/grafts`) shows the manifest never existed. A depth-1 checkout,
  manifest-free or not, therefore stops for the base in both modes, where
  advisory used to exit 0 on the host route.
- `SHIP-VERIFY-CI-GATE-REMOVED` resolves changed paths against the root of the
  evaluated tree, derived from the manifest's repository-relative identity.
- Every Git archive packs the commit's tree rather than its history, so
  `--head` works in a depth-1 checkout.
- `check` leaves the default reports directory out of a working-tree change
  set when it holds only uncommitted Shipgate artifacts, as `verify` does.

**What does not change.** No schema, contract or check ID moves. An explicit
`--base`, `--no-base`, and every run whose detection already found a base
behave as before.

**Who must act.** A pipeline whose default branch is not `main` or `master`
passes `--base` (in the Action, `diff_base: target` with `fetch-depth: 0`, or
`base_ref`), or `--no-base` to verify without a base. A manifest removal now
needs a human to approve it.

---

<a id="legacy-verifier-shape-1069"></a>

## Migration Note: Unreleased — a legacy verifier label is honoured only on that version's shape (#1069)

**What changes.** `requires_verification_receipt`, the one predicate `attest`,
`org bundle` and the Action's output step share, owes no receipt for a verifier
labelled `0.1`–`0.4` only when the payload has the legacy shape for its labelled
version, read from that version's published schema
(`docs/verifier-schema.v0.1.json` to `v0.4.json`): every object the schema
closes holds only keys the schema names, and every value has a JSON type the
schema allows where it sits. Any other payload with one of those labels is
read as receipt-era: it owes a receipt whenever it states an outcome, as every
newer version does. This narrows the legacy rule of the
[1.3.0 receipt predicate note](#receipt-predicate-1022). The wheel does not
carry `docs/`, so the shapes are frozen in
`agents_shipgate.schemas.legacy_verifier_shapes`; a test derives each one
again from its published, sha256-pinned schema and requires the frozen shape
to equal it.

**What does not change.** `verifier.json` as the `0.1`–`0.4` builds wrote it
still owes no receipt. Verifier `0.1` was written by releases `0.11.0` through
`0.15.0`; `0.2`–`0.4` only by unreleased `main` between 2026-07-10 and
2026-07-14. Output from every commit that changed one of those four published
schemas, and from each of those releases, has its version's shape, and
`tests/fixtures/legacy_verifier/` keeps one such `verifier.json` per version.
A run that states no outcome still owes none. No schema version, check ID, exit
code or runtime contract version changes.

**Who must act.** Nobody using `verifier.json` as `verify` wrote it. A pipeline
that edits a `0.1`–`0.4` `verifier.json` after `verify`, or builds one by hand,
so that it no longer has that version's published shape, now gets exit `3`
from `attest` and `org bundle` and a failed Action output step when no receipt
sits beside it: keep the verify output as written.

---

<a id="receipt-predicate-1022"></a>

## Migration Note: 1.3.0 — `attest`, `org bundle` and the Action validate the verification receipt (#1022)

**What was wrong.** The three consumers of `verification-receipt.json` decided
whether to validate it from a list of the versions current when receipts
arrived: verifier `0.5`, `0.6` and `0.7` in `attest` and `org bundle`, and
`shipgate.verify_run/v3` in the Action's output step. Every `1.x` build emits
newer versions, so none of them validated a receipt. `attest` still copied the
receipt's identities into the attestation without its hash and crashed on any
completed verify run; `org bundle` published whatever identities the file held;
the Action exported four empty identities and the receipt's path unchecked.

**What changes.**

- One predicate, `requires_verification_receipt` in
  `agents_shipgate.schemas.verification_identity`, decides for all three. It
  names the verifier versions written before receipts (`0.1`–`0.4`); every
  other version, a newer or missing one included, owes a receipt whenever the
  verifier states an outcome — an execution that `succeeded` or was `skipped`,
  a decision, a merge verdict other than `unknown`, or merge authority. The
  Action's output step, which also publishes `report.json`'s decision, passes
  the report too when `verifier.json` names it as its own (`head_report_json`
  or `artifacts.report_json`). `verify` names one only for a run whose head
  scan ran, which it closes with a receipt, so a named report owes one. A
  report the verifier does not name belongs to another run (the
  manifest-backed preview can leave an earlier run's in place); the step
  publishes nothing from it and owes nothing for it. A
  `0.1`–`0.4` label is believed only on a payload with none of the identity
  fields verifier `0.5` introduced with receipts (`request_id`, `subject_id`,
  `input_set_id`, `engine_requirement_id`, `executor_id`, `decision_id`).
- A receipt that is present is validated whether or not one was owed: its
  content-addressed identities, every artifact it binds (`verifier.json`
  among them) and the request and decision `verifier.json` names.
- `attest` and `org bundle` exit `3` on a missing, tampered or mismatched
  receipt with one line, `Verification receipt error (verification-receipt.json): …`,
  and in agent mode an `input_parse_error` line whose `next_actions[0]` says
  to rerun `verify`. `org bundle` also exits `3` when `attestation.json`
  carries a receipt identity other than the validated receipt's, or one when
  none was validated.
- The Action's output step fails on the same conditions, and publishes
  `verification_receipt_json` only once the receipt validated, as its
  `action.yml` description ("the validated terminal verification receipt")
  and [verification reproducibility](docs/verification-reproducibility.md#time-and-github-actions)
  promise; it is empty otherwise.

**What does not change.** A failed or not-run execution that states no outcome
— a missing manifest, a head that could not be evaluated, the manifest-free
host route — is never closed by a receipt, so all three still accept it, with
empty identities. No schema version, check ID, exit code or runtime contract
version changes, and a legacy `0.1`–`0.4` verifier owes no receipt.

**Who must act.** A workflow that reads `verification_receipt_json` treats an
empty value as "no validated receipt" rather than a path. A pipeline that ran
`attest` or `org bundle` on a `verifier.json` separated from its receipt, or
edited after `verify`, now exits `3`: keep the verify output directory whole.
An Action run whose `shipgate_version` installs an engine older than this
predicate validates a receipt only when one is present.

---

<a id="exec-trust-opt-in-1020"></a>

## Migration Note: 1.3.0 — `bootstrap` children run with `-P`, and capability locks load plugins only on the opt-in (#1020)

**What was wrong.** `bootstrap` re-entered the CLI as
`<sys.executable> -m agents_shipgate` with the workspace under review as the
working directory. `python -m` puts that directory first on `sys.path`, so a
`yaml/`, `typer/`, `pydantic/` or `agents_shipgate/` package committed in the
repository was imported and executed before `detect` read anything. Recovery
commands printed by a `python -m agents_shipgate` run had the same spelling.
Separately, `capability export` and the MCP server's read-only
`shipgate.capabilities` tool passed an explicit `plugins_enabled=True` unless
told `--no-plugins`, so they imported every installed `agents_shipgate.adapters`
entry point with `AGENTS_SHIPGATE_ENABLE_PLUGINS` unset, where `scan` and
`verify` imported none.

**What changes.**

- Every `-m agents_shipgate` argv Shipgate builds — `bootstrap`'s four steps
  and the commands a `python -m` run emits in `command`, `next_action` and
  `next_actions[].executable` — is `<sys.executable> -P -m agents_shipgate …`.
  `executable[]` is four tokens instead of three. `-P` drops only the working
  directory from `sys.path`; `PYTHONPATH` and the environment still reach the
  child. `bootstrap` also anchors relative and empty `PYTHONPATH` entries at
  the directory it was started from, since Python would otherwise resolve
  them inside the workspace each step runs in.
- `capability export` and `shipgate.capabilities` load third-party adapters
  only when `AGENTS_SHIPGATE_ENABLE_PLUGINS` is set, and `--no-plugins` /
  `no_plugins` still forces them off. The lock's `source.plugins_enabled`
  records the value that took effect, so a default export now records
  `false` where it recorded `true`; `source_set_hash` moves with it.
- [`docs/trust-model.md`](docs/trust-model.md#process-boundaries) lists every
  process Shipgate starts, replacing the sentence that it shells out only for
  Git discovery in `detect` and auto-init.

**What does not change.** A console-script run, an `AGENTS_SHIPGATE_CLI`
override and the GitHub Action (which runs the installed console script and
already passes `-P` to its own Python steps, #780) emit and run exactly what
they did. The lock schema, its semantic and evidence
hashes, the capability diff, check IDs, exit codes and the runtime contract
version are unchanged.

**Who must act.** An adopter whose capability lock includes tools read by a
third-party adapter sets `AGENTS_SHIPGATE_ENABLE_PLUGINS=1` for
`capability export`, as `scan` already required. A consumer that matched an
emitted `python -m` command on its first three tokens matches on
`executable[]` instead. An `AGENTS_SHIPGATE_CLI` set to a `python -m` spelling
is used as written; add `-P` to it.

---

<a id="actions-token-scopes-921"></a>

## Migration Note: 1.3.0 — GitHub Actions token scopes (host-grants `0.9`, #920, #921, #924)

**What was wrong.** Published `1.2.0` fused three facts on a workflow row. A
`pull_request_target` workflow whose jobs declare only `contents: read` and
`pull-requests: read` read `access: write` and "grants write permissions to
workflow jobs" (#920). A job that calls a reusable workflow had its
`permissions` counted as its own write grant, so raising the caller's
`contents: read` to `write` was a widening even when the unchanged called
workflow declares `contents: read`, which GitHub lets it keep while reducing
the passed token (#921). And re-pinning an inheriting call from `@main` to a
commit was a new inherited-secret recipient, `critical widened` (#924).

**What changes.**

- **`access` describes the job tokens alone.** `pull_request_target` still
  rates the grant `critical`, keeps the `uses the privileged
  pull_request_target event context` reason, and widens when it arrives, but
  it makes `access` `write` only where a job declares no permissions, whose
  token GitHub documents as read/write under that event. An all-read workflow
  reads `access: read` and its row says `every job declares read-only or no
  token permissions`. `grants write permissions to workflow jobs` is said only
  of a job that runs steps with a write scope.
- **`expansion_signals`.** Gaining `pull_request_target` now emits
  `workflow_pull_request_target_<added|changed>`. `workflow_write_<added|changed>`
  is emitted for a new write scope as before, and beside the trigger only when
  a job may write under it (a write scope, or a job declaring none). A
  read-only workflow gaining the trigger therefore loses its
  `workflow_write_*` signal and keeps `expands: true` through the new one.
- **A calling job's permissions are a ceiling**, printed
  `job: ceiling scope: level`. For a call whose ceiling holds a `write` scope
  and whose target is `./.github/workflows/<file>` or
  `$/.github/workflows/<file>`, the called workflow's own permissions are
  read from the same side, through its same-repository calls, within GitHub's
  ten levels and 4,096 called workflows per inventory. Host-grants `0.9` adds
  `reusable_calls[].callee_permissions` (`read`, `not_read`, `limited`,
  `cycle`, `too_deep`) and, when `read`, `callee_write_scopes`; both are
  omitted on every other call, which keeps its earlier shape and digest.
  `effective_write_scopes` for such a job then hold only the scopes a called
  job may keep, and the grant's `access`, `risk` and `config_sha256` follow.
  A call this audit does not follow, including every call to another
  repository, keeps the whole ceiling, so it widens as before, and its row
  says whether its jobs hold the scopes is not established. Removing a called
  workflow's restriction widens its unchanged caller.
- **Inherited-secret recipients are keyed by the called workflow, not its
  reference.** A reference-only edit of an inheriting call is a `changed` row
  whose `why` says `the called code reference changed` and names both
  references, without asserting what either runs. A new inheriting job, a
  different called workflow, or `secrets: inherit` added to a call still emits
  `workflow_secrets_inherited_*`. This reverses the `1.0.0` note's "including
  a changed reusable target/ref" for the reference alone (#685).

**What does not change.** `check`'s workflow rules read declarations, so a
raised ceiling still raises `SHIP-HOST-BOUNDARY-WORKFLOW-PERMISSIONS-EXPANDED`
and a gained trigger `SHIP-HOST-BOUNDARY-PULL-REQUEST-TARGET-ADDED`; no control
state, permission or `check` decision moves. Ordinary-job inheritance,
named secret mappings (#693), step references (#771) and agent launches
(#823) are compared as before. `diff`, `verify`'s `host_comparison`, the PR
comment, `check` rows, the control envelope's `capability_rows`, drift and
preflight read the same rows and signals.

**Saved baselines.** A baseline saved before this change holds a calling
job's ceiling in `effective_write_scopes` and no callee members. Against the
new reading, a workflow with such a same-repository call reports one `changed`
grant with no expansion signal, and `--fail-on-drift` exits `20` once; review
it and save the baseline again. A `pull_request_target` workflow whose jobs
all declare read-only scopes does the same, its `access` moving from `write`
to `read`. Calls to another repository read as before.
See [`docs/host-boundary-support.md`](docs/host-boundary-support.md#workflow-token-scopes).

<a id="mcp-row-wording-929-933"></a>

## Migration Note: 1.3.0 — MCP rows bounded to the read declaration (host-grants `0.9`, #929, #933)

**What was wrong.** Published `1.2.0` worded two MCP rows past what a static
read establishes. A `.mcp.json` removed while the same server moved inline
into a plugin manifest's `mcpServers`, which no reader reads, was a removal
saying "an MCP tool surface is no longer offered to the agent" (#929). An
`npx` package named with no version specifier was noted `launch source is
mutable`, though npm documents that such a name runs the local project's
dependency of that name when there is one, and is otherwise installed from the
registry into the npm cache
(https://docs.npmjs.com/cli/v11/commands/npm-exec#description) (#933).

**What changes.**

- A removed MCP server's `why` reads `the server is no longer declared in this
  source; whether it is still offered through a changed declaration this
  entry does not read is not established` when the same comparison names a
  changed, unread input that may declare MCP servers in the head (#821's
  `plugin_manifest_mcp_servers`, `unparsed_plugin_manifest` or
  `plugin_mcp_config`, present in the head) whose plugin directory holds the
  removed file and whose item names the server's host, or the server's host
  is `unknown`. See [host-boundary support](docs/host-boundary-support.md#changed-inputs-named-but-not-read).
- An added or changed MCP row for `npx [-y|--yes] NAME` ends `package spec
  has no exact version; launch resolution not established: npx may resolve a
  local project dependency or fall back to the registry/cache`, or `launch
  source moved from pinned (…) to a package spec with no exact version; …`.
  Host-grants inventory `0.9`, unpublished before this release, is extended in
  place: such a grant's `launch_source` adds `resolution:
  "local_project_or_registry"` beside `pin: "mutable"`, which keeps #825's
  meaning. The member is display-only, like the rest of `launch_source`: out
  of grant equality, the inventory digests and saved baselines.
- `diff` (text and `--json`), `verify`'s host comparison, the PR comment and
  `check`'s rows, by `--base` and by `--diff`, agree. `check` lists the
  change's files to word a removal only when an MCP server is removed, and
  names none of them; a provided diff states only the files it touches.

**Who must act.** A consumer matching either `why` text exactly sees new
text. Nobody else.

**What does not change.** No row is added, removed or paired; direction,
`expands`, severity, expansion signals and every `check` decision are as
before. The unread input stays its own coverage item and is never read,
matched by server name or treated as the replacement. No `package.json`,
lockfile, workspace or cache is read. `@latest`, tags, ranges, exact versions,
`bunx`, `pnpm dlx` and the other launchers keep #825's notes. No check ID,
CLI flag, control state or permission is added.

---

<a id="hook-matcher-reach-940"></a>

## Migration Note: 1.3.0 — a hook whose matchers match no tool name is not a widening (host-grants `0.9`, #940)

**What was wrong.** Published `1.2.0` counted every added Claude Code hook a
settings file declares as a widening, whatever its matcher. A `PreToolUse`
group with `matcher: "Bash(git push*)"` — a permission-rule pattern written
where Claude Code expects a tool name — was a `⚠ high added` row and one
widening, though Claude Code reads that matcher as a regular expression over
the tool name, and no tool name can match it
(https://code.claude.com/docs/en/hooks#matcher-patterns).

**What changes.** See [matcher reach](docs/host-boundary-support.md#hook-matcher-reach).

- Host-grants inventory `0.9`, unpublished before this release, is extended
  in place: each handler of a Claude Code `PreToolUse`, `PostToolUse`,
  `PostToolUseFailure`, `PermissionRequest` or `PermissionDenied` hook carries
  `matcher_reach`, `no_tool_name` or `possible`, and no other handler carries
  it. Like the rest of `handlers`, it is left out of grant equality, the
  inventory digests and saved baselines, so it adds no row and no saved
  baseline drifts.
- A hook every one of whose handlers is `no_tool_name` loses `hook_added`
  (and its `basis`-gained `hook_changed`): the row stays, with `expands:
  false`, no `⚠`, no widening count, and a `why` that names the matcher.
  Adding such a handler to an event that already has hooks loses
  `hook_changed`, and the row is a change of unknown direction.
- One case gains a signal: a `no_tool_name` matcher edited into one a tool
  name can match is `hook_changed`, a widening, where `1.2.0` called a
  same-count hook edit a change of unknown direction. Without it, a hook
  could be added unable to run and then made to run with no widening shown.
- `diff` (text and `--json`), `verify`'s host comparison, the PR comment,
  `check`'s rows, `audit --host --drift`'s `expansion_signals` and
  `preflight`'s expansion reasons agree.

**Who must act.** Nobody. A reader of `expansion_signals` sees fewer
`hook_added` entries only for such hooks.

**What does not change.** `check`'s decision: `SHIP-HOST-BOUNDARY-HOOK-CHANGED`
still asks for review of every changed hook declaration, so no `check`
decision becomes more permissive. Any matcher the reader does not decide —
one that may match a built-in or MCP tool name, or one JavaScript would
reject — keeps the `1.2.0` reading. Other events, other hosts, a hook's
severity and its loading basis are unchanged. No check ID, CLI flag, control
state or permission is added. `minimum_control_contract_version` stays `21`.

---

<a id="oversized-instruction-document-973"></a>

## Migration Note: 1.3.0 — a long plain instruction document no longer hides the rest (#973)

**What was wrong.** saleor/storefront#1252 adds `.mcp.json` and
`.cursor/mcp.json`, each launching `next-devtools-mcp@latest`, and
regenerates `skills/saleor-paper-storefront/AGENTS.md`, a 346,349-byte
compiled document past the instruction classifier's 256 KiB bound on both
sides. `diff`, `verify` and the manifest-free PR comment printed `Cannot
compare … base_inventory_incomplete; head_inventory_incomplete` with no row,
and named the file only as `unsupported in base and head, so neither inventory
is complete`, which was read as naming an unchanged file. An unchanged one has
been named in `unchanged_limits` since #721; this one changed (blob `aa159c2`
→ `cf87eaa`).

**What changes.**

- A plain instruction document — `AGENTS.md`, `AGENTS.override.md` or
  `CLAUDE.md` outside a command, subagent or rule directory — that both sides
  read directly at the same path for the same hosts, whose only blocking issue
  is `unsupported` with `instruction_text_limit`, that no hook runs as a
  script and that Git does not prove unchanged, is left uncompared on both
  sides, and the comparison is `partial` (#808's status and member). Its
  `blocking_limit` item names the document itself as `scope`, with `limit:
  unsupported`; a withheld hook script's own-path `scope` (#702) is
  `unreadable`, so the two read apart. Within the bound that profile
  classifies as `guidance` with one digest whatever the text says, and the
  reader publishes no grant for it, so no compared row depends on its text.
  The text leads with `Not compared: <document>, an instruction document longer
  than this entry reads (a kind it treats as guidance, which declares no grant
  it compares), so a change to it is not shown and nothing is claimed about
  it.`, and its item reads `unsupported in base and head (longer than this
  entry reads), so this document was not compared; it changed in this
  change`.
- A blocking limit both sides carry, on a refused or partial comparison, ends
  its coverage `detail` with `This file changed in this change.`, `This file
  is byte-identical in base and head.` or `Whether this file changed in this
  change is not established.`, from the Git identity question coverage
  already asks (a link, a redacted or member path, a checkout conversion and a
  provided diff are not established), and its line ends `; it changed in this
  change`, `; it is byte-identical in base and head` or `; whether it changed
  in this change is not established`. A side-specific limit carries none.

**What does not change.** An unchanged such document is still named in
`unchanged_limits`, and a comparison it alone limits is still `comparable`.
Every other shape still refuses: a skill, command or Cursor rule past the bound
(they declare `allowed-tools`, `hooks` or activation), a role this entry does
not read, a NUL byte, a document on one side only (added, removed, grown past
or shrunk within the bound), one read through an in-tree link, one a hook runs
as its script, any other limit the change touched, and a change where nothing
else was read. `check` records no coverage, so it refuses its comparison and
decides exactly as before; `verify`'s control, the control envelope's
`capability_rows`, the Stop hook, baselines and drift read a partial
comparison as the refusal it was. The classifier itself is unchanged, so
`check` and `preflight` still treat an edit to such a document as structure
they could not establish. No schema version, member, enumeration value, check
ID, CLI flag, control state or permission is added; `minimum_control_contract_version`
stays `21`.

**Who must act.** Nobody. A consumer that reads every status but `comparable`
as not comparable is unaffected; one that took a `scope` equal to its `source`
to mean a hook script should read `limit` (`unreadable` for a script,
`unsupported` for a document). A consumer comparing a blocking limit's
`detail` to the inventory issue message should compare its prefix.

---

<a id="hook-command-shape-934"></a>

## Migration Note: 1.3.0 — a hook row describes an inline command's structure, or says to open the config (host-grants `0.9`, #934)

**What was wrong.** Published `1.2.0` showed an inline hook command as the name
of its first word and a digest. CirrusRedOrg/EntityFrameworkCore.Jet#303 changed
one `PreToolUse` command and the row read `command changed (<not-shown>
sha256:f23acba4b10f → <not-shown> sha256:3f1dc36980b7)`: two digests, and no
name because the script opens with an assignment. A reviewer could not tell
whether the edit added a program, a branch or only text, and no row
distinguished an edit that explains itself from one that needs the file open.

**What changes.** See [hook command shape](docs/host-boundary-support.md#hook-command-shape).

- Host-grants inventory `0.9`, unpublished before this release, is extended in
  place. A handler's `command` carries `shape` or `shape_limit`. `shape` is
  read by a bounded, static reader of the command as `config_sha256`'s input
  holds it, never run: the plain-token program names at command positions
  (`commands`, at most 12, with `commands_more` and `unnamed` counting the
  rest), the counts of `statements`, `pipes`, `substitutions`,
  `control_flow` keywords and `quoted` strings, the `redirects` to a file as
  `> target` (at most 8; the target only when it is `/dev/null` or a
  repository-relative path), and a `script` path published as `args` publish
  one (#972). `shape_limit` says why there is none: `too_long` (more than 8,192
  characters), `unsupported_shell` (a `shell` setting other than `bash` or
  `sh`) or `unsupported_syntax` (a here-document, backquote, `$(( … ))`,
  `case`, function definition, unterminated quote or group, or a command past
  the reader's word or nesting bound). No argument, quoted string, variable,
  URL or absolute path is published, and a token that looks generated is not
  named.
- A changed command's row names what the shapes differ in: `command changed
  (<not-shown> sha256:f23acba4b10f → <not-shown> sha256:3f1dc36980b7; same
  programs (cat, printf, sed, grep, echo, true); simple commands 15 → 25; pipes
  5 → 9; conditionals and loops 4 → 7; quoted strings 18 → 32)` for the Jet
  pair, `programs +sh; pipes 1 → 2` for an added pipeline stage, `redirects
  +>> logs/x.log`, `script a.py → b.py`. When the shapes are the same it says
  `same programs and structure; the change is in an argument or in quoted text
  this output does not show, open the config to read the change`, and when
  either command is not described, `not described: head command uses shell
  syntax this output does not describe; the digest moved, open the config to
  read the change`. An added or removed hook's cell lists what a command that
  is more than one program and its arguments is made of (`runs cat, jq, sh; 2
  pipes; 1 redirect (>> logs/x.log)`).
- `diff` (text and `--json`), `verify`'s host comparison, the PR comment and
  `check`'s rows print the same entry.

**Who must act.** Nobody. A reader that matched the exact `command changed
(…)` text, or that validates `0.9` handlers against a schema generated before
this change, updates to the new text and schema.

**What does not change.** The shape is a function of the command as
`config_sha256`'s input holds it and, like the rest of `handlers`, is left out
of grant equality, the inventory digests and saved baselines, so no row, row
value, direction, `expands`, severity, expansion signal, loading basis (#714),
`matcher_reach` (#940) or `check` decision moves, and a hook edit stays `hook
edit; authority direction is unknown`: a shape names programs and counts, never
what a command does, whether a host runs it or which way an edit moves
authority. A value the digest's input redacts is withheld from the shape too,
so rotating one is still no row (#987). No schema file present in a tagged
release changes. No check ID, CLI flag, control state or permission is added.
`minimum_control_contract_version` stays `21`.

---

<a id="hook-args-and-settings-972"></a>

## Migration Note: 1.3.0 — a hook row names its `args` and settings (host-grants `0.9`, #972, #971)

**What was wrong.** Published `1.2.0` read a Claude Code command hook's
exec-form `args`, and its `async` or `asyncRewake` setting, only through
`config_sha256`. Changing `args: ["guard-readonly.py"]` to `["guard-write.py"]`,
or `"async": true` to `"asyncRewake": true`, was a `changed` row whose text
said `no difference in the matcher, command or timeout; the change is in a
detail this output does not show`, so a reviewer could not tell which field
changed without opening the file.

**What changes.** See [hook arguments and settings](docs/host-boundary-support.md#hook-args-and-settings).

- Host-grants inventory `0.9`, unpublished before this release, is extended
  in place. A handler that declares `args` carries `args: {script, sha256}`:
  `script` is the first argument shaped as a relative script path that no
  redaction rule rewrites, alone or after the three arguments before it, and
  `null` otherwise; `sha256` digests the arguments as `config_sha256`'s input
  holds them, with the script's place marked, as an MCP server's
  `args_sha256` does (#819). A handler that declares `type`, `async`,
  `asyncRewake`, `shell` or `once`, the documented boolean and enumerated
  handler settings (https://code.claude.com/docs/en/hooks#common-fields),
  carries it as a timeout is published. A handler that declares none of
  them has the shape it had, except that a declared `type` is now published.
- A changed hook row names the field: `args script guard-readonly.py →
  guard-write.py`, `args changed (sha256:… → sha256:…)`, `async true →
  (none); asyncRewake (none) → true`, `type "prompt" → "agent"`. An added or
  removed hook's cell lists them beside the matcher, command and timeout,
  except a command handler's `type "command"`. The `no difference …`
  sentence now lists every published field and names `if`, `statusMessage`
  and the other unpublished fields, and the sentence for a declaration
  outside the documented shape reads `matcher, command, args, timeout and
  settings not shown`.
- `diff` (text and `--json`), `verify`'s host comparison, the PR comment and
  `check`'s rows print the same entry.

**Who must act.** Nobody. A reader that matched the old sentences' text, or
that validates `0.9` handlers against a schema generated before this change,
updates to the new ones.

**What does not change.** No other argument text is published: a flag, its
value, an absolute path or a URL stays inside the digest. Like the rest of
`handlers`, the new fields are left out of grant equality, the inventory
digests and saved baselines, so no row, row value, direction, `expands`,
severity, expansion signal, loading basis (#714), `matcher_reach` (#940) or
`check` decision moves, and a hook edit stays `authority direction is
unknown`. A rotation the digest's input already redacts is still no row
(#987). No check ID, CLI flag, control state or permission is added.
`minimum_control_contract_version` stays `21`.

---

<a id="mcp-env-var-names-795"></a>

## Migration Note: 1.3.0 — an MCP row names the `env_vars` that changed (host-grants `0.9`, #795)

**What was wrong.** An MCP server grant published the keys of its `env` map
and of its `headers` map, and nothing for an `env_vars` list. Replaying
openai/codex-security#1281, a `.mcp.json` that added
`CODEX_SECURITY_PLUGIN_ROOT` to a server's `env_vars` array and changed
nothing else was a `changed` row reading `no difference in the command name
…, launch arguments, env key names or header key names; the change is in a
detail this output does not show, such as the command's path or another
setting`, which pointed at the command's path for a change to a variable
name.

**What changes.** See [MCP environment-variable names](docs/host-boundary-support.md#mcp-env-var-names).

- Host-grants inventory `0.9`, unpublished before this release, is extended in
  place. An `mcp_server` grant adds `env_var_names`: the entries of its
  `env_vars` list that are plain environment-variable names, in declared
  order, and `[]` when none are. An entry is published only when it matches
  `[A-Za-z_][A-Za-z0-9_]{0,79}` and neither the redaction `config_sha256`'s
  input applies nor the label redaction rewrites it, so a `NAME=value` entry,
  an object, a token-shaped string and the entry after a credential word are
  not published. It is display-only, like `package` and `args_sha256`: out of
  grant equality, the inventory digests and saved baselines.
- A changed MCP row names the names the list gained and lost beside the
  existing `env keys` and `header keys`: `codex-security: env_vars names
  +CODEX_SECURITY_PLUGIN_ROOT`, `env keys +API_BASE -DEBUG; env_vars names +X
  -Y`. The same names in another order read `env_vars names in a different
  order`, because `config_sha256` reads the list in order. An added or removed
  server's cell lists them (`docs (command name npx; env_vars names A B)`).
  When no published field differs and either side lists a name, the `no
  difference …` sentence names `env_vars names` among what was compared. A
  change confined to an entry that is not published still says it is not
  shown.
- `diff` (text and `--json`), `verify`'s host comparison, the PR comment and
  `check`'s rows print the same entry.

**Who must act.** Nobody. A reader that matched the old sentence's text, or
that validates `0.9` MCP grants against a schema generated before this change,
updates to the new one.

**What does not change.** No value is published or printed: `env` and
`headers` values are redacted whole in `config_sha256`'s input, so rotating
one is still no row, and no per-key value digest is added. The fact is
display-only, so no row, row value, direction, `expands`, severity,
expansion signal or `check` decision moves, and an MCP edit stays `authority
direction is unknown`. No check ID, CLI flag, control state or permission is
added. `minimum_control_contract_version` stays `21`.

---

<a id="url-permission-rules-922"></a>

## Migration Note: 1.3.0 — a URL in a permission rule keeps its rule (#922)

**What was wrong.** The settings reader published a URL inside a Claude Code
or Cursor permission rule as its scheme and host followed by
`/<redacted-path>`, and the redaction swallowed everything after the host up
to the next space, the rule's closing `)` included. `Bash(curl -s
http://localhost:8000/*)` and `Bash(curl -s http://localhost:8000/health)` both
published as `Bash(curl -s http://localhost:8000/<redacted-path>`, so the two
grants became one row and one change, a wildcard could not be told from one
endpoint, and changing only a rule's path was not reported.

**What changes.** A rule's `rule` text, in the host inventory, every row,
`carves_from` and a workflow `settings` value's published rule, keeps the
delimiters after a URL, its scheme and host as written and the wildcard each
URL part ends with, and names a withheld query or fragment instead of dropping
it (`<redacted-query>`, `<redacted-fragment>`, userinfo as `<redacted>@`). A
part that is nothing but `*` and `/` is published as written. Where a URL part
is withheld, the first marker carries `~` and a twelve-digit digest of the
rule, in its documented spelling and with its credentials masked, so two rules
that publish alike stay two grants, rows and changes on `diff`, `verify`, the
PR comment, `check` and drift, `Bash(…:*)` and `Bash(… *)` stay one
respelled grant, and a path-only change is a row. See [Claude Code permission rules](docs/host-boundary-support.md#claude-code-permission-rules).

**Who must act.** Nobody, unless a saved baseline holds a rule with a URL path,
query, fragment or userinfo: drift then reports each such rule once as removed
and added under its new text, an `allow` rule as `allow_rule_added`. Review the
rows and re-save the baseline from the reviewed branch.

**What does not change.** No schema version, field, check ID, CLI flag,
control state or permission. A rule with no URL is published as before, and so
is one whose only redaction is a credential, which still rotates quietly.
`check` still redacts every rule argument. `minimum_control_contract_version`
stays `21`.

---

<a id="claude-permission-rule-model-918"></a>

## Migration Note: 1.3.0 — the Claude Code permission-rule model (host-grants `0.9`, #918, #941, #969, #974, #938)

**What was wrong.** Published `1.2.0` compared Claude Code `allow`, `ask` and
`deny` rules as set members. Respelling `Bash(git add:*)` as
`Bash(git add *)`, replacing `Bash(gh pr *)` with four of its subcommands, and
adding `Bash(git merge --no-ff -X ours:*)` beside an unchanged `Bash(git *)`
were each reported as new authority; `Edit(**/.env.example)` was called a
whole-tool grant that `check` blocked; a `Read(!.env.example)` carve-out after
`Read(.env.*)` was called an added denial and an ordering-only change to it was
not a row at all; and removing a path-scoped `Write(.env)` rule, which Claude
Code accepts and never consults, was a removed effective denial.

**What changes.** One rule model, `core/claude_permission_rules.py`, read by
`diff`, `verify`'s `host_comparison`, `check` and `audit --host --drift`,
following https://code.claude.com/docs/en/permissions as described in
[Claude Code permission rules](docs/host-boundary-support.md#claude-code-permission-rules):

- Every changed declaration stays a row. What moves is `direction` (a
  documented respelling joins its two rows as one `respelled` change in the
  text and `review`), `expands`, `why`, the widening count, drift's
  `expansion_signals` and `check`'s violations.
- An added `allow` rule that an `allow` rule the same source declared at the
  base already matches, the same grant respelled, and any path-scoped
  `Write`, `NotebookEdit`, `Glob` or `MultiEdit` rule lose `allow_rule_added`
  (and `permission_widened`), and `check` raises nothing for them. A removed
  deny or ask rule loses `deny_rule_removed` / `ask_rule_removed` when it is
  such a path rule, a `!` carve-out, or still declared under its other
  spelling; `check` raises no `SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED` for
  it.
- New signals `deny_carve_out_added`, `deny_carve_out_changed`,
  `ask_carve_out_added` and `ask_carve_out_changed` mark a `!` rule that now
  follows a rule the source already declared at the base; `check` raises
  `SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED` with evidence kind
  `permission_deny_carved_out` for a deny list.
- Host-grants inventory and baseline `0.9`, unpublished before this release,
  are extended in place: a Claude Code `Read(!…)`/`Edit(!…)` deny or ask grant
  carries `carves_from`, the earlier rules it follows, so its position is
  compared. No other grant changes shape.
- A file tool's rule is a wildcard grant only when its pattern is nothing but
  stars (`*`, `**`, `**/*`), so `Edit(**/.env.example)` is `medium`, worded
  `runs without a prompt`, and raises `…-ALLOW-EXPANDED` rather than the
  blocking `…-WILDCARD-ALLOW`.
- Coverage is never claimed from an unanchored allow glob such as `*`, from a
  differently cased tool name or a padded rule, or for a command holding shell
  syntax, an exec wrapper, a `**` or a `*` crossing `/`: those additions keep
  their `⚠`, including where `check` previously excused them.

**Who must act.** Nobody, unless a saved `0.7` or `0.8` baseline holds a
Claude Code `!` deny or ask rule: drift then reports it once as a `changed`
grant, read as a widening because the old reading did not record what it
follows. Review the row and re-save the baseline from the reviewed branch.
A saved allow grant for a file glob such as `Edit(*.ts)`, recorded as a
wildcard, reads as one `changed` grant with no expansion signal, as #816's
re-rated MCP rules did.

**What does not change.** No schema version, check ID, CLI flag, control
state or permission is added. Cursor, Codex and VS Code rules keep their
readers. `minimum_control_contract_version` stays `21`.

---

<a id="mcp-declaration-host-936"></a>

## Migration Note: 1.3.0 — the host a `.mcp.json` belongs to (host-grants `0.9`, #936, #970)

**What was wrong.** The boundary registry finds `.mcp.json` by its file name
at any depth, and published `1.2.0` made every one a Claude Code declaration
from that name alone. A `.mcp.json` only a Codex plugin manifest selects was
printed `claude-code plugins/codex/firecrawl/.mcp.json`
(firecrawl/firecrawl-mcp-server#468), and one beside a Grok plugin manifest
that no Claude Code file names was printed `claude-code
external_plugins/ceraph/.mcp.json` (xai-org/plugin-marketplace#1205).

**What changes.** The servers are read exactly as before; the host they are
published under follows what selects the file, as
[Which host a `.mcp.json` belongs to](docs/host-boundary-support.md#which-host-a-mcpjson-belongs-to)
describes, on `diff` (text and `--json`), `verify`'s `host_comparison` and the
PR comment, `check` and `audit --host` (and `--drift`):

- A `.mcp.json` a `.codex-plugin/plugin.json` selects is published under
  `codex`; one a Claude Code plugin and a Codex plugin both select, under
  both, one row each.
- One no declaration this entry reads selects, in a directory holding another
  host's plugin manifest, is published under the new host value `unknown`.
  Its rows name no host before the path and say `host not established: …` in
  their `why`, and its coverage item's `hosts` is `["unknown"]`, printed as
  `(host not established)`. `audit --host` carries a non-blocking
  `unsupported` issue naming the manifests beside it.
- The root `.mcp.json`, a Claude Code plugin's and an unselected nested copy
  keep `claude-code`.
- Host-grants inventory, baseline and drift `0.9`, unpublished before this
  release, are extended in place: an `mcp_server` grant, an `mcp` artifact and
  an inventory issue may carry host `unknown`, which names no host and is
  never a host this entry reads. No host coverage entry is published for it,
  so a blocking limit on such a file leaves the inventory incomplete without
  marking any host's coverage partial.
- `check` decides exactly as before: every `.mcp.json` is routed by the
  registry, the root one through its MCP rule and a nested one as a protected
  surface. Its `affected_hosts` and `host_coverage` name the hosts the
  inventory published the file under on either compared side, so a Codex
  plugin's `.mcp.json` is `codex`'s and one whose host is not established
  names none.
- A Claude Code or Codex manifest's `mcpServers` that names only `.mcp.json`
  files an inventory read is no longer a `plugin_manifest_mcp_servers`
  unread item (#821): it decided their host.

**Who must act.** Nobody, unless a saved baseline recorded such a file under
`claude-code`: drift then reports its servers once as removed under
`claude-code` and added under `codex` or `unknown`. Review those rows and
re-save the baseline from the reviewed branch. A consumer that switches on an
MCP grant's `host` should treat `unknown` as "not established", never as a
host.

**What does not change.** No schema version, check ID, CLI flag, control
state, decision or permission is added or moved. No plugin is installed or
fetched, and no runtime loading is inferred. `detect`'s host-boundary
candidates still list a `.mcp.json` under `claude-code` from its file name.
`minimum_control_contract_version` stays `21`.

---

<a id="evaluated-subject-930"></a>

## Migration Note: 1.3.0 — completion requires an evaluated subject (contract v42, #930)

**What was wrong.** A result that carried no obligation returned the shared
`complete` state, whose permissions include `merge` and `report_complete`,
whether or not anything had been evaluated. `mcp audit` returned it for an
empty diff, an unparseable `.mcp.json` or `.codex/config.toml`, a missing
policy or a binary record whenever its `decision` was `allow` or `warn`, and
`check` returned it for a detached empty or irrelevant diff.

**What changes.**

- `check` on a detached input returns `human_review_required` with no
  permission for every diff. When the diff has no boundary finding, an empty
  one included, `reason` and `summary` say to re-run against the intended
  worktree or with both `--base` and `--head`.
- `mcp audit` denies every permission when its input was empty, named no
  recognized MCP source, or left a source or policy unread, and its `summary`
  then says so. A record `check` refuses as structurally incomplete —
  header-only, an empty file's record printed without hunks, two records for
  one path, or a path that cannot be parsed — is unread input, and so is any
  binary record and any rename without hunks that git does not report as 100%
  similar. A readable empty server map, a deletion with hunks, a rename with
  hunks and a 100% rename into, out of or within a recognized path stay
  evaluated.
- A `verify` run that skips the scan completes only on an evaluated negative
  trigger over complete input.
- The shared control, compact envelope and `current-control.json` readers
  refuse a stored `permissions` object that omits any of the six fields, as
  their published schemas already did.

**Who must act.** A caller that finished on `check --diff` or MCP
`shipgate.check` returning `complete` must run `check` against the checkout,
or with both `--base` and `--head`, to complete. A writer of stored controls
must state all six permissions.

**What does not change.** No published schema or control state is added or
removed; `mcp audit --format json` gains a `subject_evaluated` flag beside
`input_complete`. A clean `check` against a worktree or a ref range, in an
unconfigured repository too, still completes.
`minimum_control_contract_version` stays `21`.

---

<a id="planning-only-preflight-610"></a>

## Migration Note: 1.3.0 — planning-only preflight (preflight `0.6`, contract v42, #610)

**What was wrong.** Preflight answers a question about a change that has not
been made yet, so it never has an evaluated change to stand behind. Yet a plan
that named no changed file, capability request or host permission request, with
no drift signal, returned the shared `complete` state, and that state's
`permissions` grant `edit`, `commit`, `push`, `update_pr`, `merge` and
`report_complete`. Leaving files out of a plan therefore read as merge
authority, with no verifier run and no current-control identity behind it. The
published `0.5` schema accepted that payload too: it pins `update_pr` to
`false` only while the state is not `complete`, so a schema-valid `0.5` answer
could carry merge authority. (`0.4` pinned it unconditionally and refused it.)

**What changes.** `preflight_schema_version` is `0.6`
([`docs/preflight-schema.v0.6.json`](docs/preflight-schema.v0.6.json)), and
`control` is preflight's own union:

- `planning_only` (new): nothing for preflight to route. `next_action` is
  `null`, `allowed_next_commands` is empty, `completion_allowed`, `must_stop`
  and `verify_required` are `false`, and `reason` says only planning finished.
  The legacy `first_next_action` still projects `continue`, as it did.
- `agent_action_required`: unchanged; its `next_action` is the exact `verify`
  command.
- `human_review_required`: unchanged.

`complete` and `review_publishable` cannot appear, and every permission is
`false` on every route. The model and the generated schema enforce both, and
both refuse a stored `0.6` control that does not state all six permissions. A
planning answer therefore never stands in for an evaluation of the change:
preflight never authorizes merge or completion.

**Who must act.**

- A reader that switched on preflight's `control.state == "complete"` now sees
  `planning_only`. Treat it as "nothing to route, nothing authorized". A
  reader that does not know the state must not read it as `complete`; the
  vector beside it denies everything either way.
- A `.claude/hooks/agents-shipgate.py` written by `install-hooks` before this
  change accepts only `preflight_schema_version: "0.5"`. Against a `0.6` CLI
  its instruction-structure check fails closed: an instruction edit whose
  structure is unchanged is prompted instead of allowed, and nothing is
  allowed that was not before. Re-run `agents-shipgate install-hooks --write`;
  the new script accepts `0.5` and `0.6`.

**What stays readable.** `0.5` and earlier stay frozen and published. A stored
`0.5` answer still reads as `0.5` through `--base-preflight` or
`shipgate.preflight`'s `base_preflight`, `complete` included, because that is
what it was; relabelled `0.6`, the same payload is refused. Both readers, the
CLI and the core builder, now parse a stored answer through one version ladder,
so a version cannot be readable in one and refused by the other.

**What does not change.** Routes for any plan that names something — a
docs-only plan still owes `verify`, and a protected surface still stops for a
human — and `signals[]`, `required_evidence[]`, `protected_surface_touches[]`,
the trust-root graph and its hash, the policy hash, host-grant drift, `verify`,
`check`, `current-control.json` and `release_decision.decision`. The shared
`AgentControl` union is byte-identical, so `minimum_control_contract_version`
stays `21`.

---

<a id="hook-script-dependencies-702"></a>

## Migration Note: 1.2.0 — selected hook script dependencies (#702)

Host-grants `0.7` adds `script_inputs` to hook comparison facts and
`hook_script` artifacts to the inventory and drift shapes. A supported direct
executable reference binds the repository file's bytes, digest and size;
selection remains host configuration or a project-enabled plugin. The shell
spellings the hooks documentation uses resolve: `"$CLAUDE_PROJECT_DIR"/path`,
`"${CLAUDE_PROJECT_DIR}"/path`, the variable and path in one pair of double
quotes, and either unquoted with a path free of shell metacharacters, and the
same for `CLAUDE_PLUGIN_ROOT` in a plugin's hooks. A script edit keeps the
declaration digest unchanged and produces one attributed hook row, without a
new permission expansion signal. The local boundary gate routes the selected
dependency for review; it reads the base's declarations only when the change
touches a declaration, since otherwise both sides select alike. `check`,
including a provided diff (`check --diff`), cannot name a limit: a selected
script the change does not touch is left out of its comparison and its input
coverage, as before #702, so an untouched missing, ignored or linked script
changes no decision. A script the change touches is routed for review, and a
provided diff that also touches the hook's declaring file compares the
script's bytes as the diff states them.

A script this entry could not read costs that script, never the comparison.
Its limit is a blocking `unreadable` issue on the script's own path. When both
sides carry the same limit and Git proves the file the host would run
unchanged, through any in-tree link on its path, it is named in
`unchanged_limits` (`limit: unreadable`) and the comparison stays comparable,
as it is for a script both sides report missing that Git proves is on neither
side (no gitlink, link or file on the way, nothing staged there): a script in
neither commit cannot have been changed. Otherwise only its bytes are withheld: the comparison is `partial`, its
`blocking_limit` coverage item names the script as both `source` and `scope`,
and every hook and other grant is still compared. A script whose working-tree
bytes differ from the base only as `eol=crlf` or `core.autocrlf` can make
them is no row and reads `unchanged_not_proven`. A mode-only change, such as
`chmod +x`, is not compared.

Verifier `0.21` and capability diff `0.4` add a `script_not_resolved`
coverage item: a hook a host loads for this project runs a command whose
script this entry does not resolve (an interpreter wrapper, a relative path,
a conditional expansion such as `${VAR:-.}`, a compound command or a malformed
group), named with each handler and its reason while the change could touch
it. It is never a row, a widening or a limit. `script_inputs[].limit` is a
closed list.

Baselines retain these comparison facts. A pre-#702 baseline stays comparable
unless one of its repository hooks now binds a script: then it is incomparable
(`baseline_hook_script_inputs_unavailable`), not evidence that the old script
was empty or unchanged. A hook whose entries hold limits only compares as
before. Recreate such a baseline only through the existing reviewed baseline
workflow. Display-only handler detail remains excluded from baselines.

Verifier `0.21` worktree comparisons add `input_script_blobs`,
`input_script_absent_paths` and `input_script_unconfirmable_paths` when needed.
These bind consumed bytes and missing path components even when Git ignores
them. Current control refuses changed dependencies or any unconfirmable read.
Committed comparisons bind the immutable Git tree instead. A `0.20` verifier
claiming any of these is refused. No released schema changes, new check ID,
runtime execution or script semantic interpretation is introduced. See the
[supported reference shapes and limits](docs/host-boundary-support.md#hook-script-dependencies).

<a id="mcp-launch-source-825"></a>

## Migration Note: 1.2.0 — mutable MCP launch source notes (#825)

Host-grants 0.7 / contract 41 are extended in place. MCP inventory grants add
optional `launch_source`: `null` when not established, otherwise a `pin` of
`pinned` or `mutable` plus nullable `package`. The latter passes the existing
#819 publication gate. Saved baselines omit this display-only fact; grant
comparison and inventory digests exclude it. Historical baseline absence
establishes no prior pin, and creates no synthetic change.

The existing row `why` appends a mutable-source note for an added or changed
MCP declaration recognized by the [bounded launcher grammar](docs/engineering/mcp-launch-source-notes.md).
A pinned-to-mutable transition names both sides only when both are established.
Pinned, removed, unknown/dynamic/wrapped and remote URL sources get no note.
Diff text/JSON, check, verifier host comparison and PR comments share it.
Direction, expands, severity, expansion signals and check/control decisions
are unchanged. There is no new check ID, row field or schema discriminator.
The note says mutable, not unsafe; it is not an actionability or outreach claim.

<a id="permission-review-guidance-839"></a>

## Migration Note: 1.2.0 — conditional shell-permission review guidance (#839)

The existing maintained `review.changes[]` gains optional `guidance`: a bounded
projection of raw Claude Code shell-rule evidence, a specific intent question,
conditional human choices, limitations, an advisory owner and a declaration
comparison target. It neither decides nor grants authority. Redacted,
unsupported, conflicting or incomplete evidence withholds specific choices;
legacy payloads are never interpreted by parsing their display cells.
CLI and PR output render the same published projection after existing facts,
coverage and authority. Whole-item bounds retain an omitted count and the JSON
evidence pointer. Existing rows, inventory digests and control are unchanged.

Verifier `0.21`, capability diff `0.4` and runtime contract v41 had not shipped
before 1.2.0 and were extended in place. The frozen `0.20` schema stays unchanged; a payload
claiming that version cannot carry `guidance`. Current readers accept missing
guidance as unrecorded, not as proof that no review is needed; a recorded
`guidance: null` is a change that is not a supported shell case, and prints
nothing. See the
[case mapping and limitations](docs/engineering/permission-review-guidance.md).

<a id="grant-direction-820"></a>

## Migration Note: 1.2.0 — changed grants are not automatically widenings (#820)

Host-grants `0.7` and contract 41 are extended in place. The issue originally
named unreleased `0.6`/40; those shipped in 1.1.0 and remain frozen. No field,
schema discriminator, check ID or severity changes here.

Previously every added or changed MCP server, loaded hook, plugin, permission
mode or sandbox setting emitted an expansion signal. A guard added to a hook,
an MCP `--read-only` argument, disabling a plugin, changing `bypassPermissions`
to `default`, and enabling the sandbox therefore all got widening markers.
Now only a documented gain does:

- A new MCP server or a new loaded hook. That includes a hook whose declaration
  gains established loading from a previously declared-only or selected
  plugin, and one more handler on an event that already had one: hook grants
  are one per event, so that added hook is a `changed` grant whose #819
  handler count grows. Other command, matcher, timeout, package, argument and
  endpoint changes remain visible using #819's fields. They establish neither
  widening nor narrowing.
- A plugin or app enabled when newly declared, or where it was disabled or its
  enablement was not established. Codex documents `apps.<id>.enabled` as
  defaulting to `true`, so an app table without the key is enabled. A Claude
  Code marketplace added to or re-pointed in `extraKnownMarketplaces` still
  expands, as #720 shipped: the enabled plugins install from it. Disabling a
  plugin, adding it disabled, or changing an already-enabled app's other
  configuration establishes no gain. Non-boolean Claude Code enablement is now
  unknown (`enabled: null`), not coerced to true. The nullable field and
  configuration digest already exist.
- A documented less restrictive Claude Code mode. `default`, `dontAsk` and
  `plan` can widen to modes that permit more actions; `bypassPermissions` can
  widen from the other known modes. `auto` and `acceptEdits` are not ordered
  against each other. A newly declared `acceptEdits`, `auto` or
  `bypassPermissions` is explicitly permissive; a newly declared `default`,
  `dontAsk` or `plan` is not an expansion.
- A new named project MCP approval or an explicit switch enabling all project
  MCP servers or skipping the bypass-mode confirmation. Disabling those
  switches does not expand. These are typed booleans, not string lookalikes.
- Loosening a documented sandbox control. For Claude Code: disabling the
  sandbox, permitting unsandboxed commands, `autoAllowBashIfSandboxed: true`,
  `enableWeakerNestedSandbox: true`, a new `excludedCommands` entry, or a new
  `network.allowedDomains` entry (including `*`). For VS Code `mcp.json`:
  disabling a stdio server's sandbox, or a new `sandbox.network.allowedDomains`
  entry. For Codex: known sandbox modes are ordered `read-only` <
  `workspace-write` < `danger-full-access`, and adding explicit full access or
  widening that order expands; so do enabling `workspace-write` networking,
  keeping `/tmp` or `$TMPDIR` writable, a new `writable_roots` entry, and a
  `web_search` mode ordered `disabled` < `cached` < `indexed` < `live` that
  rises, or `live` declared anew.

A replaced value that is absent, ambiguous (several values of the setting left)
or not a documented value is not a host default: the arrival is read as a new
declaration, so a typo, an undocumented mode such as `delegate`, or two
predecessors cannot hide `bypassPermissions` or `danger-full-access` arriving.

The rules follow the hosts' [permission-mode](https://code.claude.com/docs/en/permissions#permission-modes),
[settings](https://code.claude.com/docs/en/settings),
[sandboxing](https://code.claude.com/docs/en/sandboxing),
[VS Code MCP sandbox](https://code.visualstudio.com/docs/agents/reference/mcp-configuration#sandbox-configuration), and
[Codex configuration](https://learn.chatgpt.com/docs/config-file/config-reference)
references. They compare declared facts, not runtime behavior or effective
session defaults. In particular Codex `approval_policy: never` is not treated
as bypassing its sandbox. Removing a setting does not invent its replacement.

**An edit whose direction is not established is named, not silent.** A
same-identity MCP or loaded-hook edit with no gain, a plugin or app whose
enablement is not established, and an added setting value no rule above orders
(Codex `approval_policy`, a Cursor `cli.json` setting, `disableAllHooks`,
`acceptEdits` ↔ `auto`, a string lookalike, and so on) is a row with
`expands: false` whose `why` ends `authority direction is unknown`. The Claude
Code Stop hook announces those rows once, under their own heading, beside the
widenings it already announced. A settled tightening (a disabled plugin, a
more restrictive mode, an enabled sandbox, a smaller list) and an edit to a
hook nothing loads (#714) stay quiet.

`mcp_server_changed` is no longer emitted for arbitrary server edits.
`hook_changed` requires a gain in established loading or declared handlers. The existing
`plugin_or_app_*`, `permission_mode_*`, and `sandbox_*` strings remain, but
only for the gains above. A same-identity edit with no gain is `changed` with
`expands: false`.
Settings whose identity includes their value keep their removed/added rows.
Each arrival is evaluated against its own host, source and setting, so a
tightening cannot inherit another setting's widening marker in the same file.

Three reader corrections re-read unchanged files differently, so a baseline
saved before this change can show a `changed` row without a new expansion
signal after upgrading: a Claude Code non-boolean `enabledPlugins` value
publishes `enabled: null` instead of `true`, a Codex app without `enabled`
publishes `true` instead of `null`, and a VS Code `sandboxEnabled: false` on a
server whose stdio transport is not established publishes `access: unknown`
instead of `admin`. Save the baseline again to clear them.

`diff`, verifier host comparisons, PR comments, `check` rows, drift and
preflight use the same expansion evidence. **Check decisions are unchanged:**
the existing rules still review hook/MCP edits and permission settings at their
documented severity, even when direction is unknown or tightening. A widening
marker is not the control signal, and removing one grants no merge authority.
The [direction benchmark](benchmark/host-config/direction-replay-820.md) records
before/after counts separately from the historical row-presence scores.


<a id="exec-equivalent-permissions-824"></a>

## Migration Note: 1.2.0 — arbitrary-code launcher allow rules (#824)

Host-grants 0.7 / contract 41 are extended in place. The documented
[launcher table](docs/engineering/exec-equivalent-permissions.md) rates exact
Bash launcher prefixes followed by ` *` or `:*` as `admin`/`critical`, previously
`execute`/`medium`. It covers interpreter and shell eval flags, package/environment
runners, Docker exec/run, `sudo` and argument forwarders. A Bash allow rule the
containment lattice decides is wider than one of those rules is rated the same, so
`Bash(python3 *)`, `Bash(docker *)`, `Bash(uv *)`, `Bash(npx*)` and `Bash(n*)` are
`admin`/`critical` too, previously `execute`/`medium`: widening a rule can no
longer lower its rating. Exact commands, rules that are not wider (`Bash(n *)`,
`Bash(npm *)`) and unlisted forms retain their prior ratings. Ask and deny ratings
remain `none`/`low`.

Rows say “reaches arbitrary code through a launcher, without a prompt”. Diff,
host audit, check rows, verifier host comparison and PR comments agree, and the
`audit --host` Markdown line that names
`SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW` counts these rules and says how many
reach a launcher. Check shows these rules in evidence and rows in table text
(`Bash(npx *)`, `Bash(python3 *)`), while all other operands remain redacted. No
field or schema discriminator is added; the `wildcard` field is unchanged.

A newly granted tier rule uses the existing critical/block
`SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW` route instead of the
require-review `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` route. No check ID
is added or removed. The containment lattice and expansion signals are unchanged:
a review rating is not an assertion that the rule matches every Bash command,
bypasses a sandbox or overrides deny/ask precedence. Re-rating an unchanged
saved launcher declaration from an older baseline creates no expansion signal.
`check` no longer treats respelling a Bash rule as a new grant: replacing
`Bash(npx:*)` with `Bash(npx *)`, or `Bash(npm test:*)` with `Bash(npm test *)`,
raises no allow finding, where it previously raised
`SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` (review). `diff` still shows it as a
removal and an addition.


<a id="skill-metadata-848"></a>

## Migration Note: 1.2.0 — free-form skill metadata (#848)

In 1.1.0 (contract 40), a skill with `metadata: {internal: true}` made the
whole host comparison incomparable. The same happened for integer and nested
metadata values, and for a `metadata` that is not a map (`metadata: [a, b]`,
`metadata: internal`, `metadata: true`), hiding a fully readable permission
widening in another file. The shared skill structure projection now reads
these values without converting them to strings. Text and JSON compare the
skill and retain the unrelated rows; no new schema or control state is
introduced in contract 41.

This follows [Claude Code's frontmatter reference](https://code.claude.com/docs/en/skills#frontmatter-reference),
which documents a free-form metadata map and does not use its contents to
grant authority. It is not a claim of portable skill validity: the
[Agent Skills specification](https://agentskills.io/specification#metadata-field)
requires string values. All metadata remains in the structure digest, so
changing a value still changes the declaration; a prose-only edit can prove
unchanged structure. Existing string-only metadata digests are unchanged.

Claude Code documents that it drops a `metadata` value that is not a map.
This reader does not drop it: the value is digested as written, as an
undocumented key is (#730), so it is read with no limit and a change to it,
including from a map to a list or back, is still a changed skill.

The bounded reader still refuses an unterminated fence, invalid YAML,
non-mapping frontmatter, aliases, tags, duplicate keys and unencodable values.
It requires string keys at every depth of `metadata`, map or not, preventing
distinct YAML keys (`true` and `'True'`) from collapsing into one JSON digest
member, so a metadata key YAML reads as a number, date, boolean or null
(`1:`, `2026-01-29:`, `on:`) still refuses. No declared tool or hook is
ignored.

<a id="workflow-access-label-859"></a>

## Migration Note: 1.2.0 — workflow values label aggregate access (#859)

Workflow row `before` and `after` values now begin with `access: read`,
`access: write` or the other recorded access value, instead of an unlabelled
word. Individual token scopes still follow with their job and scope names.
The same row projection feeds diff text/JSON, verifier comparisons and check.
This is a display-value change only: direction, severity, `why`, `expands`,
control and grant evidence are unchanged. Historical artifacts retain their
published values; no schema changes.

<a id="host-control-row-count-857"></a>

## Migration Note: 1.2.0 — host control reasons count rows explicitly (#857)

The host-only verifier headline and `control.reason` now say
`N repository-declared host capability row(s)` instead of `change(s)`.
The number is still the raw row count. A replacement can have two rows but
one review change; the review summary continues to name both quantities.
Partial-comparison reasons use `row(s)` too, and still name their coverage
limits. No schema, decision, permission, next action or merge authority changes.

<a id="permission-replacements-858"></a>

## Migration Note: 1.2.0 — unrelated tools do not obscure permission replacements (#858)

Permission replacement selection still stays within one host, source and
disposition and uses the existing lattice. After setting aside moved rules,
the existing single-pair comparison is retained, including whole-server MCP
narrowings. When there are multiple candidates, exactly one departure and
arrival per case-sensitive tool name or bare MCP server can now pair independently.
Moved departures are set aside within that group, so another tool leaving
does not hide a narrow-while-denying replacement. Multiple
candidates for one tool remain unpaired; command arguments are never folded
or matched by likeness. An unpaired removed allow row whose matches are
still covered by an added allow rule in the same host and source says so,
unless the same edit adds a deny or ask rule for that tool (or `*`) in the
host, since those are evaluated before allow; this wording neither creates a
pair nor suppresses an expansion signal.

For `Bash(npm test *)` → `Bash(npm *)` plus `Read(src/**)`, the three raw rows
stay, while `review` and text show two changes including the paired widening.
Drift adds the existing `permission_widened` signal. A decided narrowing
beside another tool's edit loses its spurious expansion signal; unrelated
arrivals keep their own signals and review requirements. The same selector
feeds `diff`, `verify` and `check`. A narrowing suppresses an add signal only
in its own source; the same rule newly granted in another settings file keeps
its signal. No schema, field, check ID or permission
is added, and historical artifacts are not rewritten.

<a id="partial-host-comparison-808"></a>

## Migration Note: 1.2.0 — a plugin directory that cannot be compared no longer hides the rest (verifier `0.21`, capability diff `0.4`, contract v41, #808)

A pull request that broke one plugin manifest — `plugins/demo/.claude-plugin/plugin.json`
left as `{not json` — and also dropped a `deny` rule from `.claude/settings.json`
printed `Cannot compare against main: head_inventory_incomplete` on `diff`,
`verify` and the manifest-free PR comment, with no row at all, where the
published `1.0.0` showed `⚠ low removed claude-code .claude/settings.json`
`deny: Bash(curl:*) → gone`. The plugin-reference limit #714 introduced
refused the whole comparison, including files that plugin cannot reach.

Such a comparison is now `partial`, inside the existing `comparison_status`
and `coverage` members. No command, reader, row kind, verdict or control state
is added.

```json
"comparison_status": "partial",
"incomparable_reasons": ["head_inventory_incomplete"],
"rows": [
  {"subject": "claude-code .claude/settings.json", "before": "Bash(curl:*)", "after": "—",
   "direction": "removed", "disposition": "deny", "expands": true, "severity": "low",
   "why": "removes a denial the agent was subject to"}
],
"coverage": {
  "items": [
    {"source": "plugins/demo/.claude-plugin/plugin.json", "hosts": ["claude-code"], "side": "head",
     "status": "blocking_limit", "rows": 0, "limit": "parse_failed", "detail": "static parser rejected this json file (JSONDecodeError); the hook files this plugin manifest may select were not read",
     "candidate": null, "scope": "plugins/demo"},
    {"source": ".claude/settings.json", "hosts": ["claude-code"], "side": "both",
     "status": "compared", "rows": 1, "limit": null, "detail": null, "candidate": null, "scope": null}
  ],
  "omitted_items": 0,
  "read_sources_only": true,
  "unread_candidates": "examined",
  "unread_candidates_not_examined": 0
}
```

- **When.** Only where the reader's own reference graph bounds every blocking limit that refused the comparison, and no compared source depends on what it bounds. A plugin-reference limit — a Claude Code plugin manifest that does not parse or is not an object, a `hooks` member of the wrong type, a reference to a file not named `hooks.json` or `<name>-hooks.json`, or a read limit of a hook file only a plugin selects — is bounded by the plugin directory whose references raised it: a reference is followed only inside its plugin directory (#714), so everything the limit can hide is published under that directory. In this entry's repository scope every other grant is read from its own file. Any blocking limit that is not such a limit must be an unchanged limit of what remains, proven exactly as `unchanged_limits` proves one (#721).
- **Where independence is not established, nothing changes.** The comparison stays `incomparable`, with no row and no `review`, when a blocking limit is neither bounded nor unchanged — an unreadable settings file, an instruction file whose structure could not be established (the added and edited skill cases #808 recorded), a link #700 does not read through (`docs/proxy -> ../src/pkg`, a dangling `NOTES.md`); when a reference names a path outside its plugin, which no directory bounds; when the plugin is at the repository root; when the directory holds `.claude/settings.json` or `.claude/settings.local.json`, which decide every plugin hook's loading basis; when a marketplace outside the directory declares inline hooks for the plugin inside it, since those grants are published under the marketplace; when the directory does not publish as itself (a redacted or shortened path, or one holding `#`); and when nothing outside the directories was read, which would retain nothing. A different directory alone never establishes independence.
- **What is left uncompared.** Everything published under the directory, on both sides and compared case-insensitively, as the reader matches references: its artifacts, grants and non-blocking issues. A plugin directory inside another is covered by the outer one. A hook file another plugin also selects is withheld with it, so a shared reference never lends it a result the other side could not read. Nothing is cached: repairing the manifest restores that directory's rows on the next run, and a limit on another dependency is judged by the same rules.
- **`comparison_status: partial`.** `incomparable_reasons` names which inventory is incomplete, exactly as the refusal would have (`base_inventory_incomplete`, `head_inventory_incomplete`, or both). `rows`, `review` and `unchanged_limits` are those of the comparison outside the withheld directories, built by the comparator a comparable result uses. It is never a complete comparison and never a no-change answer.
- **`coverage.items[].scope`.** Reserved and always `null` in verifier `0.20`. Now the withheld directory, on each `blocking_limit` item of a partial comparison and on those only: every blocking item of a partial comparison names one, and blocking limits still rank first inside the same cap of ten, so the first is always listed. The other items are what the comparison established outside the directories, in the existing order and wording, and a changed input no reader reads (#821) is still named, inside a withheld directory too. One status is narrower there: a changed `.claude/settings.json` or `.claude/settings.local.json` that gives no row of its own is `changed_without_rows`, never `changed_without_grant_change`, because those settings decide the loading basis of the hooks inside a withheld directory, which were not compared, so the data cannot show that no compared grant moved. Registering the repository as a marketplace for an enabled plugin whose manifest the head also breaks is the case: comparable, it gives a `widened` row on the plugin's hook file; partial, it gives no row and the settings file reads `changed, but no row is attributed to this path`. `scope` is `null` on every item of a comparable or incomparable comparison and on every other status, and never names the repository root.
- **Text.** `diff` opens with `Partial comparison against main (<sha>) -> working tree: head_inventory_incomplete`, then, before any row, `Not compared: plugins/demo, a plugin directory this entry could not read completely, so no change inside it is shown and nothing is claimed about it.` and `The changes below come only from sources outside it, so they are not the whole change; nothing here is a claim that the change is safe.` With no row, that last line reads `No static host-grant change was detected outside it. That is not a no-change answer for this change, and no verdict is implied.`, and `No static host-grant changes detected` is never printed. `verify --format text` and the manifest-free PR comment open with `Host capability comparison partial: head_inventory_incomplete` and the same two lines. The limit's item reads `plugins/demo/.claude-plugin/plugin.json (claude-code): parse_failed in head, so nothing in plugins/demo was compared`. The rows, their summary, the review question and the reproduction lines print as a comparable result prints them.
- **Authority and routes do not move.** A partial comparison is not comparable, so every consumer that switches on `comparison_status == "comparable"` reads it as it read the refusal. `verify`'s control state, permissions, next action (`audit --host`), merge verdict and exit code are the incomplete comparison's, and only its headline changes, to `Host comparison is partial: N repository-declared host capability row(s) outside what it could not compare, listed under host_comparison in verifier.json; review its input limits before interpreting changes.` The control envelope's `capability_rows` projects a partial comparison as `incomparable`, with its reasons and no rows, exactly as before: that block cannot name a directory, so its `reason`, which is that headline, points to the rows in `verifier.json`. `check` records no coverage, so it cannot name one either and refuses its comparison as `1.1.0` did; its decision and violations come from its own routing, so the #808 fixture still gives `require_review` with `HOST-PERMISSION-DENY-REMOVED` and no rows. The Stop hook still tells the agent to treat the change as unreviewed. `audit --host`, the inventory digests, saved host-grants baselines and drift payloads are unchanged (host-grants stays `0.6`), so a partial comparison never creates or satisfies a baseline. The host-config and cold-start benchmark replays reproduce their run-of-record scores. `minimum_control_contract_version` stays `21`.

**Compatibility.** Verifier `0.21`, capability diff `0.4` and runtime contract v41 had not shipped before 1.2.0, so they were extended in place. `comparison_status` is a closed enumeration, so a reader validating against the frozen [`docs/verifier-schema.v0.20.json`](docs/verifier-schema.v0.20.json) rejects `partial`; the current reader refuses a `0.20` artifact that claims a partial comparison or a `scope`. A consumer that treats every status but `comparable` as not comparable is unaffected. One that expected only `comparable` or `incomparable` should read `partial` as `incomparable` for any decision, and may read its rows as what is known outside the directories named.

---

<a id="workflow-agent-launches-contract-v41-823"></a>

## Migration Note: 1.2.0 — workflow agent launches (host-grants `0.7`, contract v41, #823)

Host-grants `0.6` shipped in 1.1.0, so this mints host-grants inventory, baseline and drift `0.7` rather than extending it in place, and extends in place runtime contract `41`, unpublished before 1.2.0, that #821 minted ([its note](#unread-changed-inputs-821)). The `0.6` schema files stay published and unchanged. A workflow grant adds three members, each present only when a step declares one; in a `0.7` grant their absence means the steps were read and declare none:

```json
{
  "agent_launches": [
    {
      "job": "review", "step": "steps[1]", "agent": "anthropics/claude-code-action",
      "form": "read", "unresolved_reason": null,
      "settings": [
        {"name": "claude_args", "value": "--permission-mode bypassPermissions --allowedTools Bash", "unresolved_reason": null}
      ],
      "widening_rules": [{"rule": "bypass_permissions", "setting": "claude_args"}],
      "job_secrets": ["CLAUDE_CODE_OAUTH_TOKEN"]
    }
  ],
  "unread_agent_runs": [
    {"job": "review", "step": "steps[2]", "agent": "claude"}
  ],
  "checkout_refs": [
    {"job": "review", "step": "steps[0]", "ref": "${{ github.event.pull_request.head.sha }}", "unresolved_reason": null}
  ]
}
```

- **Shell is not parsed.** A value is read only as a plain list of words, which every parser involved splits at its blanks and nowhere else; every other form is named as a non-blocking limit, publishes none of its text and is never guessed at.
- **What is read.** A step whose `uses:` is `anthropics/claude-code-action`, `anthropics/claude-code-base-action` (also published as `anthropics/claude-code-action/base-action`) or `openai/codex-action` (at any ref, in any letter case) is an agent launch listing the documented inputs it sets. A `run:` is an agent launch only when it is one line of plain words (letters, digits and `_ . / : = , % + -`, separated by spaces or tabs), run by `bash`, `sh` or no declared `shell:` (a template only as `bash` or `sh` running the script alone, option words it still runs the script under then `{0}` last, so never one such as `bash -c '…' {0}` that may run a command of its own, or one with `-s`, `-n` or `--rcfile`), whose program, after any `NAME=value` assignments (skipped, never published), has the file name `claude` and passes `-p`/`--print`, or is `codex` followed by `exec` (`codex e`); it lists its documented permission flags under their primary spelling, and a `--settings` or `--mcp-config` flag leaves it unread. Any other `run:` that mentions `claude` or `codex` as a word of its own is one `unread_agent_runs` entry per agent CLI it mentions, holding only `job`, `step` and `agent`. Each `actions/checkout` step lists its `with.ref`, `null` for the default. The support page has [the input and flag tables](docs/host-boundary-support.md#known-unread-surfaces). Values are text: no action is fetched, no command run, no expression evaluated. `job_secrets` names the secrets the launch's job references and the workflow's `env` passes; it is context for the row and is not compared. `job`, `step`, values and secret names are published labels (#802).
- **Argument inputs.** `claude_args` and `codex-args` are read only when they are a plain list of words (the characters above and parentheses, separated by blanks or newlines, with no `--settings` or `--mcp-config` flag), and published as those words one space apart, so reformatting one is quiet. Any other value — a quote, a `${{ }}` expression, `$`, a backtick, a backslash, a `#` comment, a shell separator or redirection, a glob, JSON, a `--settings` or `--mcp-config` flag, any other character — is `unresolved_reason: unread_arguments`: its `value` is `<withheld:…>`, a short digest, so an edit is a `changed` row showing the digest, and no documented widening rule is read from it. So a quoted `claude_args` such as the #823 reproduction's `--allowedTools "Read"` is compared only by its digest.
- **What is compared.** Each job's multiset of launches (`job`, `agent`, `form`, `unresolved_reason`, `settings` by `name`, `value` and `unresolved_reason`, and `widening_rules`) and of checkout refs (`job`, `ref`, `unresolved_reason`), never the step label, so a rename or reorder is quiet. An added, removed or changed entry is one `changed` row on the workflow naming `job/step` and the value on each side. Of a CLI launch only the documented permission flags and their values are compared, so `--model` and any undocumented flag are not; a flag `claude` reads as variadic (`--allowedTools`, `--disallowedTools`, `--add-dir`) takes every following word up to the next word starting with `-`, as the CLI reads it, so a prompt written after one is compared, and published, as one of its values; any other prompt is not. `unread_agent_runs` is never compared: adding, removing or editing an unread step gives no row.
- **What is withheld.** A JSON object in a `settings` or `mcp_config` input publishes, as canonical JSON, its key names, numbers, booleans and `null`, with each string replaced by `<withheld:…>`: a short digest of what the host readers digest for that string, so editing it is still a `changed` row while none of its text is published. `env` and `headers` values, `apiKeyHelper` and every secret-named value are `<redacted>` and not digested, as the host readers redact them, so rotating one is quiet. The strings a host reader publishes are kept: a `permissions.allow`, `ask` or `deny` rule, and the value of a documented Claude Code setting (`defaultMode`, the switches, `enabledMcpjsonServers` entries), as the settings reader publishes them; and an MCP server's command name and its URL's scheme and host, as the MCP reader publishes them, each followed by the digest when it drops something the digest reads (a command's arguments, a URL's query). So `{"mcpServers":{"remote":{"command":"npx","args":["mcp-remote","https://…","--header","Authorization: Bearer …"]}}}` publishes `{"mcpServers":{"remote":{"args":["<withheld:…>","<withheld:…>","<withheld:…>","<withheld:…>"],"command":"npx"}}}`, and a hook publishes its event names and no command, as `.mcp.json` and `.claude/settings.json` publish none of them. JSON passed through `claude_args`, `codex-args` or a `run:` is never read, so never published. A codex `--config` override in a plain list of words (`-c`, `--config=`, `-c<override>`, `-c=<override>`) publishes its key, and its value as `<redacted>` under `env`, `headers` or a secret-named key, as written for `sandbox_mode`, `default_permissions`, `approval_policy` and `model`, and as a `<withheld:…>` digest under any other key, such as an MCP server's `command` or `url`. The word after a secret-named word such as `--token` or `password` is `<redacted>`, as the host readers redact it among an MCP server's arguments, and the value is then published redacted (`redacted`, below). Other argument text — a prompt word, a flag's value — is published as written through the #802 label redaction, except that a URL in it publishes its scheme, host and port, with `<redacted-path>` for any path, as an MCP server's URL does (#723), so a change only to such a URL's path is not reported; a `${{ }}` expression is one word while this is decided, so one in a URL's userinfo is withheld with it. Text in a `settings` or `mcp_config` input that starts like JSON and does not parse is withheld whole (`unparsed_json`); one that is neither a JSON object nor a plain file path (path characters, and a `${{ }}` expression only as a plain context reference) publishes only a `<withheld:…>` digest.
- **Direction.** Only a documented rule a job's launches gain widens: bypassed permission checks (`--dangerously-skip-permissions` or `--permission-mode bypassPermissions` in a plain `claude_args` or `run:`, the last of a repeated `--permission-mode` counting, as the action and the CLI keep it, or Claude Code settings written as JSON in the `settings` input whose `defaultMode` is `bypassPermissions`, read as the settings reader reads it; one rule), `--dangerously-bypass-approvals-and-sandbox`, a `danger-full-access` sandbox (`sandbox: danger-full-access`, `--sandbox danger-full-access` in any spelling clap reads, `-sdanger-full-access` and `-s=danger-full-access` included, or `permission-profile: :danger-full-access`, Codex's built-in full-access profile; and in a `codex exec` step that passes no `--sandbox`, which takes precedence, a `--config` override — `-c`, `--config=`, `-c<override>` or `-c=<override>` — of `sandbox_mode` to `danger-full-access` or of `default_permissions` to `:danger-full-access`, the last override of a key counting and `default_permissions` outranking `sandbox_mode`, as the CLI resolves them; never such an override in `codex-args`, after which the action appends its own `--sandbox` or `default_permissions` selection), `safety-strategy: unsafe`, or a `*` entry in `allowed_bots` (any bot), `allowed_non_write_users` or `allow-users` (any user). A `settings` path names a file this audit does not read, and meets none. The rules each launch meets are decided from its declared text when the workflow is read, before anything is withheld, and published as `widening_rules` (`rule`, and the `setting` it was read from), so redaction never hides one. A rule is read only from text this audit reads exactly: an argument input holding a `${{ }}` expression is not read at all, a user gate's entries that hold none are read, and a `sandbox`, `permission-profile`, `safety-strategy` or `settings` value holding one meets none; such a setting is published with `holds_expression: true` (omitted otherwise), and a row that changes it says the text the expression reaches is not read. Three gains are named in the `why` and not claimed: where, in the job, a step that may launch that agent in a form this audit does not read (an unread `run:`, or an action whose `with:` is not a mapping) is gone and a launch this audit reads is added, as for a job whose permissions were not explicit, because the added launch may be that step rewritten; where the job's launch held, before, a `${{ }}` expression or an argument input that was not a plain list of words in an input the rule is read from, which may already have met it; and where the rule moved between jobs, because the launch that met it in another job left that job (the job no longer exists, or the same launch now runs elsewhere while the receiving job's own launches of that agent still run there or in the job it left; a job that remains may still run its launch in a form this audit does not read, so a launch that only becomes a named unread step has not left it, nor has one whose job still has any named unread step of that agent, wherever it stands and whether or not it was there before, since an unread step carries no text that tells which launch it is, or a launch of it holding an expression or an unread argument input the rule is read from; nor while any job but the receiving one has more such steps and launches of that agent than it had before, a job new at the head holding any, because the launch may be one of them and the job it left may be that job under a new name, so renaming a job while quoting its launch or running it through `npx`, as another job adds that plain launch, is claimed, and so are two jobs renamed at once while one holds an unread step, in the safe direction), as a step reference moved between jobs adds no scope. An unread step that remains takes no gain from another launch. Otherwise the grant earns `workflow_agent_widened_changed` (or `_added` for a new workflow), the row is `widened` with `expands: true`, its `why` names the rule and step, and the Stop hook announces it. Every other edit is `changed` with `expands: false`, including a tool rule such as `--allowedTools Bash` (rating its reach is #824's), `acceptEdits`, a new plugin, an unread argument input and a head-ref checkout. `access` and `risk` still describe the token and triggers alone.
- **The note on a workflow row.** Whatever the row is about, when its workflow runs an agent its `why` ends with the job facts beside each agent step: an untrusted-input trigger (`issue_comment`, `issues`, `pull_request_target`, `workflow_run`), the job's write scopes, the job's secrets, and a checkout of pull request code in the job. It moves no direction and is not a verdict. An unread step is not an agent step here. A removed workflow gets none.
- **Unread and unreadable values are a named limit, not a blocking one.** An unread `run:` step, an argument input that is not a plain list of words (`unread_arguments`), an agent action whose `with:` is not a mapping (`form: unresolved`, `inputs_not_a_mapping`), a setting that is not a string (`not_a_string`) or holds text that starts like JSON and does not parse (`unparsed_json`), a setting holding credential-shaped text (`redacted`), and a ref that is not a string each record a non-blocking `unsupported` coverage issue naming its `job/step`, as an unread secret value does (#693): GitHub coverage stays `complete`. An unread `run:` step is never compared, so it gives no row whatever is edited, and it never says the step starts or does not start an agent. For the others, adding, removing or re-forming the entry, or its gaining a rule, is still a row; only an edit inside it that gains no rule is not reported (an unread argument input's edit is a `changed` row by its digest). `diff`, `verify` and `check` carry no limit for any of them: a change that only adds an unread step prints `No static host-grant changes detected`, and `audit --host` names the step. The workflow's coverage line then ends `so no row (text this entry does not read, such as a step's env or an unread agent step, is not compared; audit --host names each unread agent step)` instead of the redacted-values note another file's line carries.
- **Credential-shaped text.** Other text the #802 label redaction rewrites — a token shape, a credential assignment, a bearer or header value, a URL's userinfo, and prose such as "never print bearer tokens" in a system prompt — is published redacted with `unresolved_reason: redacted`. In a setting it is compared as published, beside the rules read from its declared text, and named by the non-blocking limit above, so a permission change or a rule gained beside it is still a row and only an edit inside what is redacted is not reported. A checkout ref names the code a job runs, so a redacted one refuses as a redacted step reference does (#767): a changed workflow's comparison is refused, and an unchanged one is named in `unchanged_limits`.
- **What is not read.** An action outside the table, a composite action (#701), a script the step runs, an agent CLI reached through a variable or a function, and a step's `env:` and `if:`. The support page lists them under Known unread surfaces. A launch this audit read that becomes one of them, or an unread `run:`, is a row saying the step no longer declares an agent launch this audit reads, never that it no longer starts an agent. The one exception is a rule that moved between jobs (Direction, above): when another job adds the same launch while this job keeps no named unread step of that agent and no launch of it whose input the rule is read from this audit did not read, and no job but the receiving one holds more of them than it did, the row says the launch moved there, as a step reference moved between jobs does, so a launch that became a script or an action outside the table in the same change reads as moved; while the job keeps such a step, or any job but the receiving one gains one, it never does.

**Compatibility.**
- **A committed `0.4`, `0.5` or `0.6` baseline holding a workflow grant** is loaded but incomparable: it never read agent launches or checkout refs, so its silence is not evidence that none changed. `audit --host --drift` reports `comparison_status: incomparable` with `baseline_workflow_agent_launches_unavailable` among `incomparable_reasons` (beside the #771 and #693 reasons for a `0.4`/`0.5` one), `has_drift: null` and `next_action: null`, and exits `20` under `--fail-on-drift`; `preflight` raises a `high`, `actor: human` `host_grant_drift` signal naming it. To migrate, follow [the #771 steps](#workflow-step-action-references-contract-v40-771) from a checkout of the reviewed default branch, keeping the old file as `host-grants.v0.6.json`: review `audit --host`, move the baseline aside, `audit --host --save-baseline`, and confirm drift is comparable with `has_drift: false`.
- **A `0.4`–`0.6` baseline with no workflow grant** stays comparable for drift. `audit --host --save-baseline` may replace a `0.6` baseline with no workflow grant, preserving #819’s display-only compatibility. A `0.6` baseline holding a workflow grant, and every older baseline, is refused with `unsupported_baseline_schema`; move it aside after review and re-save. The one exception is #702's: a repository hook whose current reading binds a selected script names `baseline_hook_script_inputs_unavailable`, since that baseline never read the script's bytes; see [its migration note](#hook-script-dependencies-702).
- **Git-backed `diff`, `check` and manifest-free `verify`** read both refs with the current reader and need no migration. Their rows keep their shape, and this change moves neither verifier `0.21` nor capability diff `0.4`, which are #821's. What changes is values: a workflow row can now be `widened` for an agent launch, its `before`/`after` cells list changed launches and checkout refs, and the `why` of every workflow row whose workflow runs an agent gains the note, so a consumer that matches `why` text exactly sees new text. No check id is added or removed, and `check` decides as before.
- **Validators pinned to the `0.6` schemas** reject a `0.7` inventory, baseline or drift payload.
- **`minimum_control_contract_version`** stays `21`.

<a id="unread-changed-inputs-821"></a>

## Migration Note: 1.2.0 — the changed inputs a host comparison does not read (verifier `0.21`, capability diff `0.4`, contract v41, #821)

A zero-row comparison could not tell a reviewer that the change touched agent
configuration this entry does not read. A pull request that added a Cursor
plugin's `mcp.json` launching `pipx run --spec git+https://…`, removed a
`beforeShellExecution` guard from `.cursor/hooks.json`, gave a dotfiles
package's `claude/.claude/settings.json` `Bash(*)` and `bypassPermissions`, or
moved a marketplace plugin's pinned `sha` printed `No static host-grant changes
detected`, exactly as a docs-only change does, and `audit --host` reported
every host `complete`. The coverage block could not help, because it named only
sources an inventory read. On a 23-PR public corpus, 0 of the 9 comparable
zero-row results that changed such a file named it, and 4 of them named a file
the pull request did not touch while omitting the one it did.

The comparison now names them, inside the existing `coverage` member. No
command, verdict, reader, row or control state is added.

```json
"coverage": {
  "items": [
    {"source": "plugins/demo/mcp.json", "hosts": ["cursor"], "side": "head",
     "status": "changed_not_read", "rows": 0, "limit": null, "detail": null,
     "candidate": "plugin_mcp_config", "scope": null}
  ],
  "omitted_items": 0,
  "read_sources_only": false,
  "unread_candidates": "examined",
  "unread_candidates_not_examined": 0
}
```

- **Where.** `host_comparison.coverage` in `verifier.json` (verifier schema `0.21`, [`docs/verifier-schema.v0.21.json`](docs/verifier-schema.v0.21.json)) and top-level `coverage` in `shipgate diff --json` (capability diff `0.4`) — the same object for the same comparison, as since #812. `check`'s boundary result and a provided diff carry no coverage and look for nothing.
- **What is looked at.** Only the comparison's own changed-file set: the committed `base..head` change, both names of a rename, or for a working-tree head the tracked changes against the base plus untracked files, without `verify`'s output directory. Never a walk of the repository, so an unchanged candidate is never named.
- **`status: changed_not_read`.** A changed path a documented candidate rule names and no reader of this entry read. `candidate` is the rule: `plugin_mcp_config` (`mcp.json` in a directory holding a Claude Code, Codex, Cursor or Copilot plugin manifest), `plugin_manifest_mcp_servers` (a manifest's `mcpServers` member), `plugin_manifest_hooks` (a Codex, Cursor or Copilot manifest's `hooks` member; a Claude Code manifest's is read), `plugin_hook_file` (a hook-named file such a manifest's `hooks` names), `unparsed_plugin_manifest` (a changed manifest or marketplace whose members could not be compared), `cursor_project_hooks` (`.cursor/hooks.json`), `nested_host_settings` (Claude Code, Cursor or VS Code settings below the repository root, whose scope is not established) and `external_plugin_source` (a marketplace entry's object `source`, compared as text by entry name). The rules, their precedence and their bounds are listed in [`docs/host-boundary-support.md`](docs/host-boundary-support.md#changed-inputs-named-but-not-read). On such an item `hosts` is the host the rule attributes the path to — a manifest's host, which can be `copilot`, `cursor` for `.cursor/hooks.json`, or the settings file's host — and never a host whose reader read it, since none did.
- **`source`.** The file, through `public_host_path`, or a member inside it: `<manifest>#mcpServers`, `<manifest>#hooks`, `<marketplace>#plugins.<name>`. An entry `<name>` is published as `detail` is — redacted as a whole, on one line, a lone surrogate as its `\uXXXX` escape, at most 100 characters — and followed by `~` and a 12-character digest of the exact name whenever that changed it, so two entries that publish alike stay two items. A member is named when its text differs between the sides — added, removed or edited — whatever else read the file, because no reader reads that member. A whole file is named only when no inventory published it as an artifact, the file of a grant or a blocking issue: a file a reader read is an item of its own.
- **`side`.** Where the file or member exists: `head` added, `base` removed, `both` changed. Nothing published it, so the text says `added`, `removed` or `changed` rather than `read in`.
- **`detail`.** For `external_plugin_source`, what the source now names (`was` for a removed one): its kind, `repo`, `url` or `package`, `path`, and `sha`, `ref` or `version`, as `github example/one at <sha>`, redacted as every published string is, a lone surrogate as its `\uXXXX` escape, and at most 200 characters. A URL is published only in the engine's sanitized form. Nothing is fetched. `null` for every other rule. `limit` is always `null` and `rows` always `0`.
- **Order and cap.** Directly after the blocking limits and before every other item, because it is the one change nothing else in the output shows at all; inside the same cap of ten, counted in `omitted_items` past it and printed as `N more items not listed, each ranked below those above`. It may accompany a refused comparison beside its blocking limits: it is not a compared source.
- **`read_sources_only`.** `true` exactly when no item, listed or omitted, is `changed_not_read`. Neither value makes the list a complete account: the rules are a bounded list, and any other changed file no reader reads is still absent.
- **`unread_candidates`.** `examined` when the changed-file set was matched against the rules; `not_examined` when it could not be listed or its sides could not be looked at, so no candidate is named and an absent one says nothing; `null` when not recorded. **`unread_candidates_not_examined`** counts candidate paths that were not examined, for either of two causes the one count does not tell apart: past the bound of 32, or the rule needed a file that was present but not read within its bound, or read but not a JSON object. The second cause is a hook file whose Codex, Cursor or Copilot manifest in an ancestor directory was not read or did not parse while no readable one names it, and a changed manifest or marketplace present on a side but not read as a regular file within the bound, such as a link; a changed manifest or marketplace that was read but does not parse is an `unparsed_plugin_manifest` item instead. Counted, never guessed at, and never counted in `omitted_items`.
- **Bounds.** At most 32 candidate paths are examined per comparison, in path order. For all of them together, one presence question and one read per side (split across Git invocations only to keep each within its argument bound), reading plugin manifests and marketplaces only; a hook file's manifest is searched in its eight nearest ancestor directories. No link is followed, nothing outside the repository is read, nothing is fetched or run. Paths under a directory the host readers never walk (`node_modules`, `.venv` and the like) are not considered.

**Text.** `diff`, `verify --format text` and the manifest-free PR comment print each item as `<source> (<hosts>): <added|removed|changed>, not read by this entry: <what it is>; no row, and loading is not established`, for example `plugins/demo/mcp.json (cursor): added, not read by this entry: MCP configuration in a plugin directory; no row, and loading is not established`; an external source reads `…: an external plugin source, now github example/one at <sha>; no row, and its content is not fetched`. While such an item is named, the block's first line, which read `only sources this entry read or tried to read are listed, so this is not the whole change: a changed file it does not read is absent` and would then be false, reads instead `sources this entry read or tried to read are listed, and changed inputs a bounded candidate list names that it does not read, so this is not the whole change: any other changed file it does not read is absent`. When nothing is named the first line is unchanged, byte for byte. Under it, `the changed files could not be listed or looked at, so no changed input this entry does not read is named` when the set was not examined, and `N changed candidate inputs not examined: past the discovery bound, or a file the rule needed was not read or did not parse` when `unread_candidates_not_examined` is not `0`, for either cause; like the boundary, neither is dropped to make room for an item. The PR comment bounds the block exactly as before. The no-change, entries and cannot-compare headlines are unchanged.

**One route moves, on `verify` and `verify --preview` alike.** `verify` without a `shipgate.yaml` returned to the setup route (`Shipgate config not found`, exit `2`) whenever neither side of the comparison held a host artifact, and that route says nothing about the change. A comparison that read no artifact but names a changed input this entry does not read, or counts one or more changed candidate inputs as not examined (`unread_candidates_not_examined` above `0`, the one place that change is mentioned), is now published instead, on the existing manifest-free host route: advisory, exit `0`, `control.state` `agent_action_required` with the `audit --host` next action that route already names. `verify --preview` runs the same comparison and moves the same way: where its next action was `initialize` (`init --write`) with `host_comparison: null`, it is now `discover` (`audit --host`) with the comparison published and the host route's headline; `control.state` stays `agent_action_required` and the exit stays `0`. That includes an agent-related workspace, such as one whose change also adds a tool: a published host comparison takes the preview route whenever one exists, exactly as it already did when the change edits a host file this entry reads, such as the root `.claude/settings.json`. A comparison that reads no artifact, names nothing and counts nothing as not examined still takes the setup route on `verify` and `initialize` on `verify --preview`, as before; so does one whose changed files could not be listed (`unread_candidates: not_examined`), which says nothing about whether a candidate changed.

**What does not change.** `comparison_status`, `incomparable_reasons`, `rows` and every row value, `review`, `unchanged_limits`, every other coverage item, the inventory digests, saved host-grants baselines and drift payloads (this change moves no host-grants schema; host-grants `0.7`, new in 1.2.0, is #823's, [its note](#workflow-agent-launches-contract-v41-823)), `audit --host`, `check`'s decision, rows and text, the control envelope's `capability_rows`, and every control state, permission and next action on a comparison that reads a host artifact. The host-config and cold-start benchmark replays reproduce their run-of-record scores. `minimum_control_contract_version` stays `21`.

**Compatibility.** `coverage` and its items are closed objects, so a reader validating against the published [`docs/verifier-schema.v0.20.json`](docs/verifier-schema.v0.20.json) rejects a `0.21` artifact's new members; that schema stays frozen. The current reader reads a `0.20` artifact as `0.21` with `unread_candidates: null`, which is what that build knew, and refuses one that claims a `changed_not_read` item, a `candidate`, `read_sources_only: false` or either `unread_candidates` member. A `diff --json` consumer sees `capability_diff_schema_version: "0.4"`. A consumer switching on `coverage.items[].status` should treat an unknown status as a change it must read, not as no change.

<a id="inline-hook-allow-826"></a>

## Migration Note: 1.2.0 — unconditional inline hook approvals (host-grants `0.7`, contract v41, #826)

Host inventory `0.7` and runtime contract `41` are extended in place with two
optional, display-only members of a hook handler, published only on a Claude
Code `PreToolUse` handler, the one the reader examines: `inline_allow`, and
`decision_limit` (`script_or_command_behavior_not_read`) when the command is
outside the [bounded grammar](docs/engineering/inline-hook-allow-notes.md). A
handler of any other event or host publishes neither, so an absent member means
not examined, never read without a limit. A supported literal, unconditional
`PreToolUse` allow on a broad matcher adds an explanation to a current Claude
Code hook row's `why`. These members are left out of saved baselines, grant
equality and the inventory digests, and do not change direction, severity,
widening signals, check IDs or control decisions. Released schemas are
unchanged.

<a id="hook-mcp-detail-fields-819"></a>

## Migration Note: 1.2.0 — hook matcher, command and timeout, and MCP launch arguments (host-grants `0.7`, contract v41, #819)

A hook row read `PostToolUse → PostToolUse` whether the edit was to the hook's
matcher, its command or its timeout, and an MCP server whose version pin moved
to `@latest` read as a change "in a detail this output does not show": the
grants carried none of it, and only `config_sha256` saw the edit. Host-grants
inventory, baseline and drift schemas `0.7` add members to two grant kinds.
They are always present in a `0.7` inventory grant, so their absence marks a
grant an earlier schema read or a saved baseline holds (see **Saved
baselines** below):

```json
{"kind": "hook", "event": "PostToolUse",
 "handlers": [{"matcher": "Edit|Write",
               "command": {"executable": "lint.sh",
                           "sha256": "c5ea83f9822441b569d6c419de8b53257dd0554d9a25fe6f0ba7fc18c5d88aa7"},
               "timeout": 30}],
 "omitted_handlers": 0}
{"kind": "mcp_server", "server": "docs", "package": "example-mcp-server@1.2.3",
 "args_sha256": "c30e0ddbe456d21bbc6d2f1565d70e7c7648420fc8bbabc4166eb0c2ca15c877"}
```

- **No command or argument text is published.** Earlier drafts of this change published redacted command words and arguments, and each of four review cycles found a credential the redaction rules missed inside free-form shell text — a quoted word, a `-c` script, a separator, a here-document. Redacted shell text cannot be made safe by adding rules, so none of it is published, on any surface: not in the inventory, a baseline, a drift payload, a row, a `why`, `diff` text or JSON, `check`, `verify` or its files, or the PR comment.
- **What a hook publishes.** Each handler under the event, in file order, at most sixteen (`omitted_handlers` counts the rest): its group's `matcher`, through the #802 published-label redaction and cut at 120 characters with `…` (`null` when the group declares none, `<not-shown>` when it is not a string or is longer than 1,024 characters as `config_sha256`'s input holds it: that redaction takes time quadratic in some inputs, and a matcher cut before it runs could publish part of a credential); its `command`, as `executable` and `sha256` (`null` for a handler with no command string, such as a `prompt` handler); and its `timeout`. Only the listed handlers are read for this, and a group's matcher once. `executable` is the last `/` or `\` segment of the command's first whitespace-separated word, quotes around it removed, when that segment is a plain token (`[A-Za-z0-9._+-]`, at most 80 characters) that no redaction rule rewrites; otherwise it is `<not-shown>`, as for a leading `NAME=value` assignment, a word a blank leaves inside an open quote, a shell reserved word such as `if`, or a URL (a first word holding `://`, whose host is never named). It is a label, not a claim about what a host runs. `sha256` is the SHA-256 of the whole command as `config_sha256`'s input holds it. `timeout` is the number or boolean as declared; an integer of more than 80 digits is its digits cut with `…`, a string itself when it is a plain token, and any other value `<not-shown>`, a non-finite float among them, which JSON cannot spell and which read as the word a string may be. Other handler settings, such as `type` and `async`, are not published.
- **What an MCP server publishes.** `package`: the first argument that is a package specification of a strict shape — npm `name@version` or `@scope/name@version`, with a version of two or three numeric parts (optionally with `^` or `~`, a leading `v`, a prerelease or a build) or one of the dist-tags `latest`, `next`, `beta`, `alpha`, `canary`, `rc`, `stable`, `experimental`, `nightly`, `insiders`, `dev` and `preview`; PyPI `name==version`, with a version of two or more numeric parts and extras allowed; or an OCI image reference with a registry or namespace path and a tag or `sha256` digest — that neither the digest's input redaction nor the published-label redaction rewrites, that is at most 200 characters, and that follows no flag but a package runner's own (`-y`, `--yes`, `--package`, `--from`, `--spec`, `-i`, `--interactive`, `--rm`, `--init`, `-q`, `--quiet`; not `uvx --with`, whose value is an extra requirement beside the server); `null` when none is. `args_sha256`: the SHA-256 of the declared `args` as `config_sha256`'s input holds them, the package replaced by a marker and its position digested beside them, so an edit to the package alone moves only `package`, and the package and the digest together determine the arguments even when one of them is a literal marker; `args` that is not a list is digested as declared. Both are `null` when no `args` is declared. `endpoint` is unchanged, still the command's name.
- **Shape.** Only the documented hooks shape is read: a list of matcher groups, each an object with a `hooks` list of objects whose `command`, when present, is a string. Anything else publishes `handlers: null`, and its row reads `PostToolUse: matcher, command and timeout not shown: the declaration is not a list of matcher groups whose hooks are objects`. When only one side is outside the shape, the row names that side and lists the other side's handlers as an added hook's are: a change that brings a declaration into the shape reads `PostToolUse: base matcher, command and timeout not shown (the declaration is not a list of matcher groups whose hooks are objects); head (matcher Edit; command a.sh sha256:…)`, and one that takes it out of the shape names `head` and lists `base`. A plugin-selected hook (#714) and a Codex `.codex/hooks.json` hook publish the handlers their file declares and keep their loading basis: `access`, `risk`, the row's `why` and the expansion signal are unchanged.
- **Display only.** Every new member is a function of the configuration as `config_sha256`'s input holds it, so it can move only when that digest does. Grant equality and every inventory digest (a baseline's `inventory_sha256`, the drift and comparison digests) leave them out, so a change is a row exactly when it was one before. The digests bind what the digest's input binds: rotating a positional token, a header value's words after its scheme or the value after a flag that input does not name (`--secret-key`) is still a row, which reads `command changed` or `launch arguments changed`. A value the digest's own input already redacts, such as the value after `--token`, `--api-key` or `--password`, a `--password=…` value, an `X-Api-Key:` header value or a URL's path, moves no digest, so a change confined to it is no row, as before.
- **Saved baselines.** `audit --host --save-baseline` writes each grant as comparisons read it, without `handlers`, `omitted_handlers`, `package` or `args_sha256`, in either scope. A baseline is committed ("Commit it"), and a matcher, executable name, digest or package read from `~/.claude/settings.json`, `~/.cursor/mcp.json` or managed settings under `--scope local-static`, or from a git-ignored `.claude/settings.local.json` in either scope, would otherwise carry facts about files that were never in the repository into it. A saved `0.7` baseline retains the `0.6` hook and MCP grant shapes while also retaining #823’s workflow-launch evidence. Its schema forbids the display-only members. Nothing is lost: no comparison, row or digest reads them from a baseline, `inventory_sha256` is the same with or without them, and `audit --host --drift` against a saved baseline compares as it would have. In that drift payload a changed hook or MCP server's `baseline` side has none of the members; its `current` side has them. A comparison between two commits (`diff`, `check`, manifest-free `verify`) reads both sides fresh, saves nothing, and renders both sides' detail.
- **The rows.** A changed hook names each differing field with its before and after: `PostToolUse: matcher Edit → Edit|Write|Bash`, `PostToolUse: command changed (lint.sh sha256:d075f5f4772e → curl sha256:a510416cbecc)` (a digest printed as its first twelve hex digits), `PostToolUse: timeout 10 → 600`, a timeout written as text quoted so it never reads as a number or a boolean (`timeout 5 → "5"`, `timeout true → "true"`); with several handlers, which one (`PreToolUse: handler 2 timeout 5 → 50`); a handler only one side declares as `+handler (…)` or `-handler (…)`, since nothing establishes which handler another replaced. The same published handlers in another order read `the published handlers in a different order; a detail this output does not show may also differ, such as another hook setting or a redacted or shortened matcher or timeout`: equal published handlers never establish equal handlers. An added or removed hook names its handlers, `SessionEnd (command cleanup.sh sha256:18d2c7ec39bc)`. A changed MCP server adds `package example-mcp-server@1.2.3 → example-mcp-server@latest` or `launch arguments changed (sha256:… → sha256:…)` beside its other published facts, and an added one names its package, `docs (command name npx; package example-mcp-server@2.0.0)`. When no published field differs, a hook reads `no difference in the matcher, command or timeout; the change is in a detail this output does not show, such as another hook setting or a redacted or shortened matcher or timeout` (with more than sixteen handlers, `… or timeout of the first 16 handlers; … such as a handler past the first 16, …`), and a command server `no difference in the command name npx, launch arguments, env key names or header key names; the change is in a detail this output does not show, such as the command's path or another setting`. No entry names a direction (#820). The entry is printed by `diff`, `verify` text, the PR comment and `check` text, and published as `review.changes[].change` in `diff --json` and `verifier.json`. Every row value and the row count are unchanged; `check`'s boundary result and the control envelope's `capability_rows` carry rows alone, as before.
- **The PR comment.** Its 6,000-character bound cuts at the first line that does not fit, so long entries could hide the rows after them, the coverage block, the change count, the review question, the reproduction and the advisory. The lines `1.1.0` printed get their room first: the coverage block is given the room the other lines leave with every entry in its shortest form (below), which is at least the room `1.1.0`'s lines left it, and the agent instruction block is chosen on those lines too, so the entries get only what is left. The first of these that fits is printed: every entry whole; every longer entry cut to the widest length of at least 60 characters at which the comment fits, ending in `…`; entries in their shortest form, longest first, down to every one that has one; and that without the line below. An entry's shortest form is, for a field-level difference, the difference cut after the name it opens with (`PreToolUse: …`, `docs: …`), and for an added or removed grant its row's own `before → after` (`(absent) → PreToolUse`); it is printed only where it is the shorter. A permission rule's entry and a joined change have none: they are never shortened. No entry in its shortest form is longer than the one `1.1.0` printed for the same row — a hook's read `PreToolUse → PreToolUse`, an MCP server's its name and at least one difference, an added hook its row — so wherever `1.1.0`'s own lines fit, every one of them is kept, entries aside. One line after the rows, not one per entry, reads ``Some entries are shortened here to fit; `verifier.json` holds each entry whole.``; it is left out only where it does not fit beside every other line. When not even the last fits, the bound cuts the rest, as it cut `1.1.0`'s, and the line naming what was cut is as long as `1.1.0`'s. `verifier.json` and every other route keep every entry whole. A comment written without a readiness report points to `verifier.json` when it omits detail (``- … more human summary detail omitted; see `verifier.json`.``), since that route writes no `report.md`.

**Compatibility.**
- **A committed `0.6` baseline without workflow grants** stays comparable. #823 requires review and replacement of older workflow baselines, which never read agent launches. Drift reads its grants without the new members and reports what contract v40 reported, with no new row, expansion signal or incomparable reason. `audit --host --save-baseline` may now replace it and reports `status: updated`, with no move-aside step. A baseline older than `0.6` is still refused with `unsupported_baseline_schema`, as the [#771 note](#workflow-step-action-references-contract-v40-771) describes. The one exception is #702's: a repository hook whose current reading binds a selected script names `baseline_hook_script_inputs_unavailable`, since that baseline never read the script's bytes; see [its migration note](#hook-script-dependencies-702).
- **Git-backed `diff`, `check` and manifest-free `verify`** read both sides with the current reader and need no migration.
- **Validators pinned to the `0.6` schemas** reject a `0.7` inventory, baseline or drift payload. The `0.6` schema files stay published.
- **Verifier `0.21`, capability diff `0.4` (both moved by #821 in the same contract), `shipgate.agent_boundary_result/v3` and `minimum_control_contract_version` `21`** do not move for it.

<a id="claude-setting-ratings-827"></a>

## Migration Note: 1.2.0 — one rating per Claude Code setting (#827)

This change moves no version of its own: no schema, member, check id or
`minimum_control_contract_version` moves. Of the versions new in 1.2.0,
host-grants `0.7` is #823's
([migration note](#workflow-agent-launches-contract-v41-823)), capability
diff `0.4` and verifier `0.21` are #821's
([migration note](#unread-changed-inputs-821)), and runtime contract `41`
carries both; none is this change's. What moves
is the value of existing fields for the Claude Code settings the host inventory
publishes as `permission_mode` grants. One table, `core/host_settings.py`, now
rates each value, and the grant's `access` and `risk`, a row's `severity`,
`before`, `after` and `why`, and `check`'s violation — and so `verify`'s
finding — all read it. The ratings and their basis are in
[`docs/host-boundary-support.md`](docs/host-boundary-support.md#claude-code-setting-ratings).

| Value a change sets | Grant `risk` before → after | `check` before → after |
| --- | --- | --- |
| `defaultMode: bypassPermissions` | `medium` (`unknown`) → `critical` (`admin`) | `…-PERMISSION-WILDCARD-ALLOW`, `block`, `critical` (unchanged) |
| `defaultMode: dontAsk` | `medium` (unchanged) | `…-PERMISSION-WILDCARD-ALLOW`, `block`, `critical`, kind `permission_mode_expanded` → `…-PERMISSION-ALLOW-EXPANDED`, `require_review`, `medium`, kind `permission_mode_changed` |
| `defaultMode: acceptEdits` | `medium` → `high` (`write`) | `…-PERMISSION-ALLOW-EXPANDED`, `high` (unchanged) |
| `defaultMode: auto`, or a mode Claude Code does not document | `medium` → `high` | `…-PERMISSION-ALLOW-EXPANDED`, `high` (unchanged) |
| `defaultMode: plan` or `default` | `medium` (unchanged) | `…-PERMISSION-ALLOW-EXPANDED`, `high` → `medium` |
| `enableAllProjectMcpServers: true`, `skipDangerousModePermissionPrompt: true` | `critical` (unchanged) | `…-CONFIG-PARSE-FAILED`, `require_review`, `medium`, kind `unknown_host_config_key` → `…-PERMISSION-WILDCARD-ALLOW`, `block`, `critical`, kind `permission_mode_expanded` |
| `false` for either, `disableAllHooks`, `allowManagedPermissionRulesOnly`, `allowManagedHooksOnly`, or a top-level `disableBypassPermissionsMode` | `medium` (unchanged) | `…-CONFIG-PARSE-FAILED`, `medium` → `…-PERMISSION-ALLOW-EXPANDED`, `medium`, kind `permission_mode_changed` |
| any of these set under `permissions` (for example `permissions.disableBypassPermissionsMode`) | as above | `…-PERMISSION-ALLOW-EXPANDED`, `high`, kind `claude_permission_boundary_changed` → the value's rating and rule, as above |
| a value moved between `permissions` and the top level without changing it | unchanged, and no row, as on 1.1.0 | the value's rule and rating, as when a change first sets it, in either direction. A top-level `defaultMode: bypassPermissions` moved into `permissions`, where Claude Code reads it, still blocks with `…-PERMISSION-WILDCARD-ALLOW` at `critical`, and `acceptEdits` still raises `…-PERMISSION-ALLOW-EXPANDED` at `high`, as on 1.1.0; a value moved out of `permissions` reads as the top-level rows above |
| an `enabledMcpjsonServers` entry | no grant → one `high` (`external`) grant per server | `…-CONFIG-PARSE-FAILED`, `medium` → `…-PERMISSION-ALLOW-EXPANDED`, `high`, one per added server |
| an `enabledMcpjsonServers` entry that names no server (an object, a number, a blank string) | no grant → one `high` grant per distinct entry, kept whole | `…-CONFIG-PARSE-FAILED`, `medium` → `…-PERMISSION-ALLOW-EXPANDED`, `high`, one per added entry |

- **Check ids.** None is added, removed or renamed; per [Check IDs](#check-ids),
  the conditions under which three of them fire move, and this note records
  it. `SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW` now also fires for
  `enableAllProjectMcpServers: true` and `skipDangerousModePermissionPrompt: true`,
  and no longer for `defaultMode: dontAsk`.
  `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` fires for `dontAsk`, the other
  modelled settings and each added `enabledMcpjsonServers` entry, at the value's
  rating, which may be `medium`: below the catalog's default of `high` and at
  its `floor_severity`. `SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED` no longer fires
  for a modelled setting. A suppression or baseline entry keyed on the old id or
  evidence for one of these values no longer matches, so the finding reads as
  new. `defaultMode` evidence keeps its shape (`kind`, `mode`), so
  `bypassPermissions`, `acceptEdits`, `auto`, `plan` and `default` findings keep
  their fingerprints; every other setting's evidence names `setting` and `value`.
  Either carries the value as the setting's `audit --host` grant publishes it:
  credentials redacted before it is rendered, then cut to at most 200
  characters. Neither changes a documented mode or switch value.
- **Decisions.** `check` alone on `enableAllProjectMcpServers: true` or
  `skipDangerousModePermissionPrompt: true` moves from `require_review` /
  `agent_action_required` to `block` / `human_review_required`, and a
  manifest's `verify` reports a `critical` finding that blocks the release. On
  `dontAsk` alone it moves from `block` / `human_review_required` to
  `require_review` / `agent_action_required`, a `medium` review item. On
  `plan`, `default` or a setting under `permissions` rated `medium` it moves
  from `review_publishable` to `agent_action_required`; the pull request still
  goes to a human. On an `enabledMcpjsonServers` entry it moves from
  `agent_action_required` to `review_publishable`.
- **Rows.** A `permission_mode` or `sandbox` row's `before` and `after` name
  the setting and the value as the file spells it, for every host:
  `enableAllProjectMcpServers: true` for `True`, `defaultMode: dontAsk` for
  `dontAsk`, `approval_policy: never` for `never`. A string where the setting's
  documented value is a boolean is quoted (`"True"`), so it is not read as
  one. A Claude Code setting's `why` is the table's basis, such as "skips every
  permission prompt, so any tool call runs without one", instead of "changes a
  permission_mode grant". Every row keeps its direction and `expands`: a mode
  added or changed is still `⚠`, because the direction between two modes is
  not modelled.
- **Policy.** A host-boundary policy that raises either rule above its engine
  default raises these violations to at least its level; `DEFAULT_RULES` stays
  the floor for a policy file. The packaged policy states the defaults, so it
  changes nothing.
- **Compatibility.** A host-grants baseline saved before this change that
  holds `bypassPermissions`, `acceptEdits`, `auto` or an undocumented mode
  recorded it at `medium`. The grant id is unchanged, so drift reports one
  `changed` grant for it, with no expansion signal, and `--fail-on-drift`
  exits `20` once. One holding `enabledMcpjsonServers` reports each server as
  an added grant with `permission_mode_added`. Review the rows and re-save the
  baseline.
- **Not changed.** Removing a setting raises nothing of its own, as removing
  `defaultMode` never did; a settings change with no other violation still
  raises `SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED`.
  `disabledMcpjsonServers`, `outputStyle` and every other unmodelled key still
  read as `SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED` with `unknown_host_config_key`.
  A scalar setting set under `permissions` is read there only, so a top-level
  copy beside it stays an unknown key. Codex, Cursor and VS Code setting ratings
  are unchanged. Every vendored host-config and cold-start case replays to its
  recorded outcome, and the recorded runs score as published: the benchmark's
  row matcher reads both spellings of a setting row.

<a id="enabled-plugin-hook-routing-809"></a>

## Migration Note: 1.2.0 — an enabled plugin's hook is routed wherever it lives (#809)

No schema, member, check id or `minimum_control_contract_version` moves. This
change adds no version of its own: host-grants, capability diff, verifier and
the runtime contract are what the rest of 1.2.0 carries. What
moves is when two existing checks fire, and so `check`'s decision and control,
and a manifest-backed `verify`'s release decision, merge verdict and PR
comment.

1.1.0 published a hook that a plugin selects, where the repository's project
settings enable that plugin from a marketplace inside the repository, as
`execute`/`high` with an expansion signal (#714). But `check`, and the boundary
check a `verify` with a manifest runs, routed only registry paths such as
`.claude/hooks/hooks.json`. A changed hook file at any other path therefore
gave a `widened`, `expands: true` row beside `decision: allow` and
`control.permissions.merge: true`, and `verify` gave `passed` / `mergeable`.
`1.0.0` allowed the same change with no row.

| A change to | 1.1.0 | now: `check` | now: `verify` with a manifest, and its PR comment |
| --- | --- | --- | --- |
| a hook file an enabled plugin selects outside the registry paths, changed, added or deleted | `check` `allow`, `complete`; `verify` `passed`, `mergeable` | `require_review`, `agent_action_required`, `SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` | `review_required`, `human_review_required`, the same finding |
| a `.claude-plugin/plugin.json` or `.claude-plugin/marketplace.json` whose inline hooks an enabled plugin loads | the same | the same | the same |
| a hook file or plugin manifest of those the head leaves unreadable | `check` `allow`, `complete`, comparison `incomparable`; `verify` `passed` | `require_review`, `human_review_required`, `SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` as well, input `partial`, as at a registry path | `review_required`, `human_review_required` |
| such a marketplace the head leaves unparseable | `check` `allow`, `complete`; `verify` `passed` | `require_review`, `agent_action_required`, input `complete`; a marketplace limit never blocks, and the comparison shows its inline hooks as `removed` | `review_required`, `human_review_required` |
| a hook file an enabled plugin selects under a name the reader does not follow, or in a directory the walk skips | `check` `allow`, `complete`; `verify` `passed` | `require_review`, `human_review_required`, `SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE`, input `partial` | `review_required`, `human_review_required`, the same finding |
| a hook file a plugin selects without that enablement | `allow`; `passed` | unchanged | unchanged |
| a manifest or marketplace that only references hook files, a registry path, or any other file | as before | as before | as before |

- **The route takes two facts.** The path is one the plugin hook reader opens
  — a hook-named file, a plugin manifest or a marketplace — which the name
  decides, and the reader found, in the base or the head, that a plugin the
  project settings enable loads hooks from it. This is the selection that
  publishes the hook as `project_enabled_plugin`, read from the reader rather
  than back from a grant's `access`/`risk` pair. The base tree is read, as the
  host comparison reads it, only when a changed path is such a file, so a
  hook file deleted along with its reference is still routed. `check` and
  `verify` read both sides through one function, so they decide one change
  alike. For a provided `--diff` only the workspace tree is read. If a
  compared commit cannot be read, each such path is
  `SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` with code `host_inventory_unreadable`
  rather than a guess.
- **A file the reader does not open.** An enabled plugin can select its hooks
  from any `./` path, and the static reader follows only `hooks.json` and
  `<name>-hooks.json` outside the directories its walk skips. The inventory
  already names such a file as an `unsupported` limit. `check` left that limit
  out of its decision; where the change touches the file, it now counts, with
  code `host_inventory_unsupported`, from the base when the head no longer
  selects the file. Such a file is not routed to protected-surface review,
  because nothing in it was read.
- **Evidence.** The protected-surface violation's evidence adds
  `hook_loading_basis: project_enabled_plugin` beside
  `kind: protected_surface_unclassified`, only where no registry name or trust
  root explains the route, so every existing row keeps its fingerprint.
  `host_coverage` lists the file under the `claude_code` adapter, and
  `affected_hosts` names `claude-code`.
- **Check ids.** None is added, removed or renamed. Per
  [Check IDs](#check-ids), the conditions under which
  `SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` and
  `SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` fire broaden to these files, in
  `check` and `verify` alike, and this note records it. No existing
  suppression stops matching.
- **Not changed.** The rows, their `why`, `expands` and severity, every
  inventory, baseline and drift payload, `diff`, a manifest-free `verify` (its
  host route is advisory and already withheld merge without a human) and the
  trigger catalog. The catalog is a path-only relevance screen that cannot
  read enablement; it already reports such a file as `unclassified` rather
  than a skip.
- **Remaining limit.** A change only to a selector, a manifest's `hooks`
  reference or a marketplace entry, that makes an enabled plugin load an
  existing, unchanged hook file is still `allow` beside that file's `added` or
  `widened` row. `check` gives the same when the selected file is
  `.claude/hooks/hooks.json`, so this limit is not specific to plugin paths.

<a id="preview-control-currency-807"></a>

## Migration Note: 1.2.0 — a preview is read against the working tree it read, configured or not (#807)

No schema, contract, member, error kind, refusal code, exit code or
`minimum_control_contract_version` moves. What changes is which artifacts a
`verify --preview` pointer binds and what its `workspace_identity` records in
a repository with a manifest, and so what `verify --preview --format control`
(and `--format text`'s control headline) and an `agent control` refresh of that
pointer answer.

**Why.** With a manifest present, `verify --preview` records the verification
plan a `verify` would run (`verification-plan.json`, embedded in
`verify-run.json`), built from what the manifest declares. Its pointer bound
that plan, took its `workspace_identity` from it, and so made the plan's
recorded inputs its currency test. A preview runs no adapter, so none of those
inputs was captured and the plan carries no `inputs.options.input_directories`
census, and a missing census is unknown capture, which every reader refuses
([the census](docs/verification-reproducibility.md)). On `1.0.0` and `1.1.0`,
in a repository with a committed `shipgate.yaml`, `verify --preview --json`
answered `agent_action_required` with the exact `verify` command, while
`verify --preview --format control` answered `human_review_required` ("The
recorded source and dependency inputs are no longer current: input directory
capture is unavailable; re-run verification") and `agent control` exited `4`
with `workspace_unverifiable`, with the default `--out`, an in-repository one
and a sibling one alike. Re-running reproduced it.

**Now.**

| In a repository with a manifest | before | now |
| --- | --- | --- |
| `verify --preview --format control` | `human_review_required`, no command | `agent_action_required`, the `--json` `next_action` (`kind: "verify"` and its command) |
| `agent control` over that pointer, worktree unchanged | exit `4`, `workspace_unverifiable` | exit `0`, the same state, command and `current_control_id` |
| after a tracked edit or a new untracked file | exit `4`, `workspace_changed`, as a change the decision never saw | exit `4`, `workspace_changed`, naming up to three paths that differ from HEAD, redacted |
| after that change is undone | exit `4`, `workspace_unverifiable` | exit `0`, current again |
| the pointer's `artifacts` | include `verification_plan` | the verifier route without `verification_plan` |
| its `workspace_identity` | the plan's: base, merge base, policy snapshot, the plan's overlay | the working tree's: repository, HEAD, its tree, `snapshot_kind: "worktree_overlay"` and the overlay of every path differing from HEAD |

A manifest-free preview already published that shape and answers as before,
except in two ways. Its `workspace_changed` refusal now names the paths as
well: it said the paths it was read from "no longer have the content they
had", which was false for a tracked edit or a new file after a preview of a
clean tree. And a repository whose Git configuration the worktree readers
refuse (#813) no longer leaves it current:

| Under Git configuration the worktree readers refuse | before | now |
| --- | --- | --- |
| a pointer published inside the repository without a plan: a preview, or a `verify` that stopped before building one (a `--config` or `--head` that does not exist) | `workspace_identity` without a `snapshot_kind`, so the refresh compared HEAD alone: `agent control` exit `0` over any later edit | `snapshot_kind: "worktree_overlay"`, with no overlay when it could not be read: exit `4`, `workspace_unverifiable`, the cause first and a `review` next action, as for every other pointer there |
| `--format control` of that run | `agent_action_required` with its route; a configured preview, which bound its plan, was already `human_review_required` with the cause | `human_review_required`, the cause first; `--json`, the exit code and the route in `verifier.json` are unchanged |

Such a pointer whose overlay could not be read claims none: once the
configuration is gone, it reads as current only over a tree identical to HEAD,
the committed evidence a preview falls back on when it cannot read the tree.
Outside a repository a preview still declares no snapshot and still reads.

- **Unchanged.** `verify --preview --json`, its exit code, `verifier.json`,
  `verify-run.json` and the plan's bytes. The one containment rule every output
  directory follows (#575, #804): a directory outside the repository needs no
  exclusion, and one inside it is left out of the overlay and must be ignored
  or hold nothing but Shipgate artifacts. The causes an unreadable workspace
  is refused with (#813). Every `verify` pointer, which binds its plan as
  before.
- **Still refused.** A pointer that binds a plan without its census —
  including one a `1.0.0` or `1.1.0` configured preview left in a reports
  directory — is `workspace_unverifiable`, and `agent control`'s next action
  re-runs `verify`; re-running the preview replaces the pointer. The plan gains
  no census, so `verification worker` still refuses to replay it.
- **What the refresh checks.** A preview's answer rests on the working tree,
  not on the plan's inputs, so it is compared the way a manifest-free preview
  is: HEAD, its tree and the live overlay. A base the preview detected is not
  bound, as it was not for a manifest-free preview, and a gitignored file is
  outside the overlay: removing a manifest kept out of Git, such as a local
  review manifest in `.git/info/exclude`, does not make the preview stale, and
  the `verify` it routes to then reports the missing manifest.
- **Compatibility.** A consumer that read a configured preview's
  `verification_plan` through the pointer reads `verification-plan.json` or
  `verify-run.json` directly; neither was ever current evidence for a preview.

<a id="linked-unchanged-limits-822"></a>

## Migration Note: 1.2.0 — an unchanged limit reached through an in-tree link is named, not a refusal (#822)

No schema, member, reason code, check id or `minimum_control_contract_version`
moves, and host-grants stays `0.6`. This change adds no version of its own:
capability diff, verifier and the runtime contract are what the rest of 1.2.0
carries. What moves is which comparisons name an unchanged
limit instead of refusing, and so which are `comparable`, and which `check`
compares.

Since `1.0.0`, a per-source `unsupported` or `parse_failed` limit that both
sides share on an untouched file is named in `unchanged_limits` and the rest
is compared ([#721](#unchanged-comparison-limits-contract-v37-721)). The host
reader reads an in-tree link at a boundary path through to its target
([#700](#link-read-through-at-boundary-paths-contract-v39-700)),
but the unchanged proof accepted only a file at its own path, so a limit on a
file read through a link refused the whole comparison. With a skill whose
`metadata` has the key `1`, which this entry's bounded profile does not
accept, and a change that only drops `deny: Bash(curl *)` from
`.claude/settings.json`:

| Where the unchanged skill lives | `1.1.0` `diff`, `verify` and PR comment | now |
| --- | --- | --- |
| `.claude/skills/review/SKILL.md` | `comparable`; the limit named; the removed `deny` row | unchanged |
| `.agents/skills/review/SKILL.md`, read through `.claude/skills -> ../.agents/skills` | `incomparable`, `base_inventory_incomplete; head_inventory_incomplete`, no row | `comparable`; the limit named on `.claude/skills/review/SKILL.md`, and on `.agents/skills/review/SKILL.md` for each host that reads it there; the removed `deny` row |
| `skills/review/SKILL.md`, read through `.claude/skills/review -> ../../skills/review` | the same refusal | `comparable`; the limit named; the removed `deny` row |
| a file link at `.claude/skills/review/SKILL.md`, or a chain of file links | the same refusal | the same |

- **The proof.** A limit is still named only when it is present with the same
  kind, host and source on both sides and its source is unchanged. For a
  source no link reaches, unchanged means what it did: the same regular-file
  blob at that path, by Git object ID between commits and by unfiltered hash
  against a working tree. For a source the reader reaches through an in-tree
  link, two things must hold on both sides:
  - **the link:** at each link the resolution follows, a link entry at the
    same path with the same text, and a directory at every other component;
  - **what it lands on:** the same regular-file blob at the same in-tree path.

  The base and a commit head are read from their Git tree entries, never from
  the archived tree the reader read. A working-tree head is read without
  following any link: each link by its own text, each directory by its own
  entry, and the file by its unfiltered hash against the base's blob. No
  `textconv` or filter runs.
- **Only links the reader reads through.** A link is followed only as the
  reader and the base archive already follow one (#700, #711): a relative text
  that lands inside the repository after normalization, only directories above
  where it lands, a chain that ends at a directory or regular file within eight
  links, and links at one component of the path only, since a directory the
  reader reads through holds no link. A link it does not read through is an
  `unreadable` limit, and `unreadable` is never named as unchanged, so a
  dangling, looping, absolute or escaping link, a chain past eight links, a
  link above where another lands, and a link inside a linked directory all
  still refuse, unchanged or not.
- **Still refused.** Any change to the link or to what it lands on: a skill
  added or edited behind the link, a link retargeted, even to an identical
  copy, or rewritten to land on the same file (`../../skills/review` to
  `../../skills/./review`), a link replaced by a directory holding the same
  bytes or the reverse, and any later link of a chain retargeted.
- **Not coerced.** Metadata is not reinterpreted: the key `1` is not read as
  the string `"1"`, so it is still an unresolved structure, `unsupported`,
  published with the same `detail` as at a direct path. Since
  [#848](#skill-metadata-848), `internal: true` is read as written, with no
  limit, as `internal: "true"` was and is; the two digest apart.
- **Who reads the proof.** One function answers it for every consumer, so they
  move together: `unchanged_limits` in `diff --json` and `verifier.json`; the
  `Not compared: unchanged in this change and not read` list of `diff`,
  `verify` text and the PR comment; the unchanged limits a `partial`
  comparison may carry beside its withheld directories
  ([#808](#partial-host-comparison-808)); and the shared plugin-reference
  limits `check` leaves out of its comparison (#714).
- **`check`.** Its boundary result still cannot name a limit, so what it does
  depends on whether it may leave the limit out, exactly as for a limit at its
  own path:
  - **A limit it cannot leave out**, such as the skill above: where the other
    routes now compare past one it refuses with
    `unchanged_limits_not_representable`, the reason it already gives for a
    limit at its own path, instead of `base_inventory_incomplete` /
    `head_inventory_incomplete`. Its rows stay empty.
  - **A plugin-reference limit both sides share**, such as a `parse_failed`
    `plugins/demo/.claude-plugin/plugin.json` that is a file link to
    `../../../vendor/plugin.json`: `check` leaves it out of its comparison
    once the proof holds, as it has left out one at its own path since #714.
    So it now compares, and publishes the rows it finds where it refused with
    `base_inventory_incomplete` / `head_inventory_incomplete` and no row. With
    the change above, the boundary result and the control envelope's
    `capability_rows` are `comparable` with the removed `deny` row, the same
    row `check` publishes when `plugin.json` sits at its own path. Edited
    behind the link, the limit is kept and `check` refuses as before.

  Either way, `check`'s decision, violations and control state do not move:
  the change above is still `require_review` with
  `HOST-PERMISSION-DENY-REMOVED`.
- **`partial` becomes `comparable`.** Without this change, a comparison
  refused only by such a plugin-reference limit is `partial` (#808, also new in 1.2.0): `diff`,
  `verify` and the PR comment withhold its plugin directory, as
  `Not compared: plugins/demo`, and publish the rows outside it. Once the
  proof holds, the limit is an unchanged one, so a comparison that was
  `partial` only because of it is `comparable` instead: the directory is
  compared, and the limit is named in `unchanged_limits` and the
  `Not compared: unchanged in this change and not read` list, with no
  `scope`, exactly as for a `plugin.json` at its own path. `1.1.0`, which has
  no `partial`, refused it outright. `verify`'s control state and next action
  do not move; its `reason` is the comparable result's sentence. Edited behind
  the link, it is still `partial`.
- **Not changed.** The inventory, its issues and `resolved_through`, saved
  host-grants baselines, drift, `audit --host`, every row's value and every
  control state and route. The coverage block asks its own identity question
  and asks none for a file read through a link, so a zero-row file read that
  way is still `unchanged_not_proven`. The host-config and cold-start
  benchmark replays reproduce their run-of-record scores.

**Compatibility.** No field changes shape. A consumer that switches on
`comparison_status` reads `comparable` where `1.1.0` read `incomparable` for these
layouts (the intermediate `partial` for a plugin-reference limit, #808, never
shipped), with the limit in `unchanged_limits` exactly as a limit at its own path has
been published since `1.0.0`. Where such a limit was its only refusal,
`check`'s boundary result reads `unchanged_limits_not_representable` for a
limit it cannot leave out, and for a shared plugin-reference limit it
compares, with the rows it finds, as for the same limit at its own path.

<a id="host-comparison-coverage-812"></a>

## Migration Note: 1.1.0 — what each host comparison established (verifier `0.20`, capability diff `0.3`, contract v40, #812)

A reviewer given zero rows could not tell a docs-only change from an `env` or
`apiKeyHelper` edit this entry does not compare, or from a deleted settings file
that held only such fields: `diff`, `verify` and the PR comment printed the same
"No static host-grant changes detected" for all three. A value-only edit left
even `verifier.json`'s own inventory digests equal, because the inventory
redacts those values. An incomparable result printed
`head_inventory_incomplete` and named no source. Both answers needed a separate
`audit --host`, which reads only the head.

The comparison now publishes what it established, from facts it already
computed: the grant changes behind the rows, the artifact changes, the sources
each inventory observed and the blocking issues each carries. No discovery rule,
verdict, command or input is added.

```json
"coverage": {
  "items": [
    {"source": ".claude/settings.json", "hosts": ["claude-code"], "side": "both",
     "status": "changed_without_grant_change", "rows": 0, "limit": null, "detail": null, "scope": null}
  ],
  "omitted_items": 0,
  "read_sources_only": true
}
```

- **Where.** `host_comparison.coverage` in `verifier.json` (verifier schema `0.20`, [`docs/verifier-schema.v0.20.json`](docs/verifier-schema.v0.20.json)) and top-level `coverage` in `shipgate diff --json` (capability diff `0.3`). The two are the same object for the same comparison. `null` means coverage was not recorded: a `0.19` or older verifier, or a comparison that never read an inventory, such as `shallow_history`.
- **`status`.**
  - `compared`: the source was read, and `rows` of the published rows come from it. A row of a source inside a file — a Codex profile, `.codex/config.toml#profiles.dev`, or a marketplace entry's inline hooks, `.claude-plugin/marketplace.json#plugins.demo` — counts for that file, so the file is one item. With `0` rows on `both` sides, the file's bytes were proven identical on both sides: the same regular-file blob, exactly as the Git blob identity check `unchanged_limits` uses proves it. `diff` and `verify` ask Git privately, in one question for every such file, because the artifact digest redacts values such as `env` values and `apiKeyHelper` and so cannot show them change. The answer is identical, differs or neither shown (review cycle 3), and only identical is `compared`: nothing that differs, or that could not be proven identical, is ever called unchanged. It does not mean every field in the file was understood. With `0` rows on one side, the file declares no grant this entry compares and its artifact did not change, as for a new guidance-only instruction file.
  - `changed_without_grant_change`: the file changed, it gives no row, and the published data shows no grant this entry compares moved. Either its artifact, which digests the whole file, changed while every side that has the file parsed it and nothing but that digest differs, or Git shows its content differs while its artifact did not, as for an edited `env` value, `apiKeyHelper` or MCP server `env` value, which the digest redacts and no comparison compares. Git shows a difference between commits as two different blobs, and in the working tree as bytes that still differ from the base blob once `CRLF` is read as `LF`, on a path no `filter`, `ident` or `working-tree-encoding` attribute converts; no filter is run to tell. It does not say which fields changed: a reordered or repeated rule moves the digest and no grant, and the change may be in a field a grant reads without changing the grant. On one side only it is a new or deleted file that declares no compared grant. Never a plugin manifest or marketplace, a retargeted link, or `.claude/settings.json` or `.claude/settings.local.json` while a hook's loading basis changed, since those settings decide which plugin hooks load and that change is published on the hook file.
  - `changed_without_rows`: the file changed and no row is attributed to it, but the data does not show that no compared grant moved. A plugin manifest or marketplace publishes only its `hooks`, and the rows of a reference it adds, retargets or removes are published under the hook files it selects; a retargeted link changes `resolved_through`; a parse status or instruction structure is read too; and project settings decide a hook's loading basis.
  - `unchanged_not_proven`: both sides read the file, it gives no row and its artifact did not change, but its bytes could be neither proven identical nor shown to differ, so a change in a value the artifact redacts would not show. Nothing is asked for a provided diff, a file read through a link (`resolved_through`), a redacted published path, which names no file, or a source no artifact publishes on both sides. Git shows neither for a working-tree file that differs from its base blob only as a checkout conversion makes it — `eol=crlf`, or `core.autocrlf=true` as Git for Windows sets it, which Git itself reports as no change — for a path a `filter`, `ident` or `working-tree-encoding` attribute converts, for a mode-only change between commits, a file past the read bound, or any Git failure. Never read it as no change, and never as a change.
  - `blocking_limit`: only on an `incomparable` comparison. The source carries a blocking inventory issue; `limit` is its kind (`unreadable`, `unsupported`, `parse_failed`, …) and `detail` the issue's published message.
- **`side`.** Which inventories published the source, as an artifact or as the file of a grant, or carry the limit: `base`, `head` or `both`. A file is published whenever an inventory reads it, so a deleted file stays attributable as `base`, and `head` is a new or untracked file, such as `.claude/settings.local.json`, or a hook file only the head's plugin configuration selects. A plugin manifest or marketplace is published only while it declares hooks, so for one of those `side` does not say whether the file exists on the other side.
- **One item per source, status, side and limit.** Hosts that read one source alike are merged into `hosts`, and their rows are summed. When nothing is omitted, the items' `rows` add up to the comparison's row count.
- **Order and cap.** Blocking limits, then changes with no row (`changed_without_grant_change`, `changed_without_rows`), then sources only one side published, then `unchanged_not_proven`, then sources both sides read that gave rows, then sources proven unchanged; by source within each. What the entries cannot show comes before a file's rows, which they already show (review cycle 5), so ten files with rows never count an `env` edit away. Within the blocking limits the kind decides next, most actionable first — `unreadable`, `parse_failed`, `unresolved_precedence`, then `unsupported`, `dynamic_source_excluded`, `remote_source_excluded` — because a refused comparison publishes nothing else and the source name alone used to decide the cap: on one corpus repository twenty-one routine `unsupported` items sorted ahead of the single `unreadable` source and pushed it past ten. That is order, not severity: no kind is dropped, none is called worse than another, and `unsupported` carries both a file this profile merely does not accept and one whose own text would not parse, so it ranks kinds rather than items and an item behind the cap may still be one to repair. `limit` is a closed set, so those six are every kind this version publishes and the order has no position past them: the sort key stays total for an unregistered kind, sorting it after the six rather than ahead of them, but an item carrying such a kind is refused by the model immediately after the sort when the cap keeps it, and past the cap is only counted into `omitted_items`, so it is never printed last either. Within a rank — and within the blocking limits, after the kind — the source name decides, and after it every remaining field an item is keyed by: its side, its limit and its status. No two items can tie, so the same two inventories always publish the same list. At most ten items; `omitted_items` counts the rest, which are always the lowest-ranked, so a cap drops a quiet source first and a file with rows next.
- **`read_sources_only`.** Always `true`, like `static_analysis_only` beside it: every item is a source an inventory read or was refused by, so the list is never a complete account of what the change touched. See **What it does not claim**.
- **Not repeated.** A source already named in `unchanged_limits` is not an item.
- **`scope`.** Reserved for a comparison decided per scope (#808). Always `null` in this version.
- **Redaction.** `source` is the path the inventory already publishes through `public_host_path`, so a credential-shaped component reads `[REDACTED:…]~<digest>`. `detail` is the inventory issue's sanitized message.

**Text.** `diff`, `verify --format text` and the manifest-free PR comment print the block as `What this run established:`, and under it, always, one line stating what the list cannot be read as: `only sources this entry read or tried to read are listed, so this is not the whole change: a changed file it does not read is absent`. That line is not an item and is never dropped to make room for one; a bound that cannot hold it and a count prints no block at all. `diff` prints it after the rows and summary (before the review question), after the no-change line, or after the cannot-compare lines; `verify` and the PR comment print it after the entries or the no-change or unavailable line. Each item a reviewer must read is one line — `.claude/settings.json (claude-code): compared; changed, but no grant this entry compares changed, so no row (redacted values such as env values and apiKeyHelper are not compared)`, `.claude/settings.json (claude-code): compared; no grant this entry compares changed, but the file was not proven unchanged (redacted values such as env values and apiKeyHelper are not compared)`, `.claude-plugin/plugin.json (claude-code): compared; changed, but no row is attributed to this path`, `… read in base only; 2 rows`, `.mcp.json (claude-code): parse_failed in head, so the head inventory is incomplete` — and sources proven byte-identical share one line, `compared with no change in what this entry reads: <first three> and N more`. On one side only, a file that holds no compared grant reads `read in base only; declares no grant this entry compares, so no row (redacted values such as env values and apiKeyHelper are not compared)`. A file whose path the inventory reads as instructions, such as `AGENTS.md`, `CLAUDE.md`, a skill or a Cursor rule, holds no such value, so its line has no redacted-values note: a `CLAUDE.md` link to `AGENTS.md` reads `CLAUDE.md (claude-code): compared; no grant this entry compares changed, but the file was not proven unchanged` on a docs-only change. One side is `read in base only` or `read in head only`, except for a plugin manifest or marketplace, which is `published by base only` or `published by head only`. A new instruction file the engine reads as guidance publishes no grant: `AGENTS.md (claude-code, codex, cursor): read in head only; declares no grant this entry compares, so no row`. Items past the cap are `N more items not listed, each ranked below those above` (items, not sources: one source can be several items), so a capped block says in words that it is capped and that nothing more actionable is hidden behind the count; where nothing at all is listed it is `N items not listed`. The PR comment's human summary is bounded as a whole, so there the block gets only the room its other lines leave — the entries, the review question and reproduction, and the advisory, next action and evidence after it — and at most 2000 characters of it. It lists what fits, counts the rest the same way (`N items not listed` when it lists none), and is left out when not even the heading, the boundary and that count fit. So the block never pushes out a line the comment prints without it (review cycle 5). A row list long enough to fill the comment by itself still truncates it, as on `1.0.0`. A comparison that read no source prints `What this run established: no host configuration source was compared.`, with the same boundary line under it. The no-change, entries and cannot-compare headlines are unchanged.

**What does not change.** `comparison_status`, `incomparable_reasons`, `rows`, `unchanged_limits`, the identity answer itself (which is not published), the inventory digests, saved host-grants baselines and drift payloads, `check`'s boundary result and text (which carry no coverage, so neither `check` nor a provided diff asks Git anything for it), the control envelope's `capability_rows`, and every control state, permission and next action — an incomparable manifest-free `verify` still routes to `audit --host`. `minimum_control_contract_version` stays `21`, and runtime contract v40, unpublished before 1.1.0, is extended in place.

**What it does not claim.** The list names only sources an inventory already observed. A file this entry does not recognize, such as a plugin's `mcp.json` or an unselected hook file, is not an item, so its absence says nothing about it; naming relevant unread candidates is #821. That was true of slice 1 and is now stated where it is read, in the block's own first line and in `read_sources_only`, because a true list under the heading `What this run established` still reads as the account of the change: on one corpus pull request the block listed seventeen items, named neither of the two files the change added — a hooks wiring file and a pin script — and showed three bare hook removals, inviting the conclusion that the hooks were deleted rather than moved.

**Wording.** An instruction file whose declared structure this entry could not establish publishes a blocking `unsupported` inventory issue, whose message is what `audit --host`, `unchanged_limits[].detail` and a refused comparison's coverage `detail` print. It read `Instruction structure is unresolved (<reason>); repair or review this declared surface.` for every reason, including the many that refuse a file whose own text parses — a documented field in a shape this bounded profile does not accept (`frontmatter_invalid_structure`), a key it does not list, an anchor or duplicate key it will not expand, a role it does not read, text past a bound. On one corpus repository that advice was repeated for 40 of 43 items whose YAML is legal. Now only a file whose own text would not parse (`frontmatter_invalid`, `frontmatter_unterminated`, `instruction_text_invalid`) is told to `Repair or review this declared surface.`; every other reason reads `what this file declares could not be established, so no claim is made here about it. The limit may be this entry's rather than the file's, so no repair is prescribed.` The second sentence holds on `audit --host`, which compares nothing, as well as on a comparison. The issue `kind`, its `blocking` flag, the refusal it causes and the coverage `limit` are unchanged — only the sentence is. Correcting the profiles that refuse those files is #822.

**Two reasons split out of `frontmatter_invalid`** (review cycle 1). That reason was also the catch-all, so the sentence above was false for two exits that involve no parse failure, and `audit --host` printed `the file's own text could not be parsed` about headers `yaml.safe_load` reads without error. Each now names itself, and both take the no-repair sentence:

- `frontmatter_not_mapping` — the header is legal YAML whose top level is neither a mapping nor null (`- a\n- b`, or a bare scalar). Reading frontmatter as a mapping is this profile's rule, not YAML's. A header of `~` or `null` is **not** this reason: the parser this entry then calls resolves it to the empty mapping, exactly as it reads `---\n---`, so such a file stays `structured` with the digest an empty header has always produced (review cycle 2).
- `structure_value_unencodable` — a value this entry's own digest cannot encode, such as a YAML `.nan` or `.inf` under an undocumented key, which `_valid_metadata` skips without a documented type to check (#730) and `json.dumps(…, allow_nan=False)` then refuses. The digest also covers the body's inline commands, so the reason names the structure rather than the frontmatter. The limit is the digest's; there is nothing for an author to repair.

Both were already `unresolved` with `sha256: null`, and both still are, so the `status`, the blocking issue, the refusal and the coverage `limit` are what they were; only the `reason` string in `instruction_structure` and in that sentence is more specific. No file that was `structured` becomes `unresolved`: the two exits are decided the way the parser on the next line decides them, and a file that parses to a mapping — an empty one included — keeps its digest. A reader that switches on `status` is unaffected; one that matched the exact string `frontmatter_invalid` to mean "this file is broken" was matching a claim this engine could not make.

**Compatibility.** `host_comparison` is a closed object, so a reader validating against the published `docs/verifier-schema.v0.19.json` rejects a `0.20` artifact's `coverage`; that schema stays frozen. The current reader reads a `0.19` (or `0.18`) artifact as `0.20` with `coverage: null`, which is what that build knew, and refuses one that claims `coverage`. A `diff --json` consumer sees `capability_diff_schema_version: "0.3"` and one new top-level key. `read_sources_only` is an added member of an object no published schema describes, and it is a constant, so a reader of the `0.20` shape that ignores unknown members is unaffected.

<a id="host-diff-review-json-795"></a>

## Migration Note: 1.1.0 — the row semantics the text shows, published (verifier `0.20`, capability diff `0.3`, contract v40, #795)

Once the text named a permission rule's disposition and printed an engine-linked replacement or move as one change, the two surfaces described one run differently. On a twenty-row change carrying one `deny` → `allow` move and one narrowed rule, `diff` printed `18 change(s) from 20 rows, 1 widening what the agent may do (⚠).`, while `diff --json` published twenty rows whose `direction` was only `added` (18) and `removed` (2), with no disposition, no `moved` or `narrowed`, and `expands: true` on two of them. Neither answer was wrong about a grant — each row is one grant that left or arrived — but [`CLAUDE.md`](CLAUDE.md) tells an agent to parse `--json` and calls that shape the contract, so a script read two widenings from the run whose text said one, and no script could reproduce the sentence a human was reading.

The presentation is now published beside the rows, additively. **Every row keeps the values and the row count it had on `1.0.0`**: nothing is joined, dropped, reordered or re-worded there, and the host-config and cold-start benchmark replays reproduce their published run-of-record scores byte for byte.

```json
"review": {
  "changes": [
    {"row_indexes": [0, 19], "severity": "medium", "direction": "moved",
     "subject": "claude-code .claude/settings.json",
     "before": "deny: Bash(git push *)", "after": "allow: Bash(git push *)",
     "change": null, "why": "the same rule moved from deny to allow; runs without a prompt",
     "expands": true}
  ],
  "summary": {"rows": 20, "changes": 18, "widenings": 1},
  "question": "Review question: Does the team intend these 18 declared capability changes (from 20 rows)?",
  "reproduce_command": "agents-shipgate diff --base 6ecb5ded…"
}
```

- **`rows[].disposition`.** The permission list a rule is declared under — `allow`, `ask` or `deny` — and `null` for every other grant kind. It is the fact the text has printed since slice 1 (`allow: Bash(npm *)`), read from the grant, not derived from the cell. A permission grant's identity is its disposition and its rule text, so a row that has both sides has one disposition. It is published on every route that publishes rows, `check`'s boundary result included, where the rule's arguments are redacted and the disposition is not.
- **`review`.** One block per comparison, `null` when it was not recorded: a verifier from before `0.20`, an incomparable comparison, which presents no change and asks nothing, or a caller that publishes none (`check`).
  - **`changes[]`** is what the text prints, in the order it prints it: `row_indexes` (the positions in this comparison's `rows` it stands for, ascending — one, or two for a pair the engine linked), `severity`, `direction`, `subject`, `before`, `after`, `change` (the field-level difference printed in place of `before → after`, as for an MCP server whose launch changed, else `null`), `why` and `expands`.
  - **`direction`** is the word the text uses. For a single row it is the row's own `added`, `removed`, `changed` or `widened`. For a joined pair it is `widened` or `narrowed`, the direction the permission lattice decided (#816), or `moved`, the same rule text that left one disposition and arrived in one other. `narrowed` and `moved` name no row: they exist only where two rows are read as one change, which is why they are here and not on a row.
  - **`before`/`after`** are the cells the text prints, so a permission rule reads `allow: Bash(npm *)` and an added MCP server reads `billing (command name npx; env keys BILLING_TOKEN)`. The redaction rules of slice 1 apply unchanged: no value, no command path, and a URL only in the engine's sanitized form.
  - **`expands`** is per change: a joined pair is one widening, printed once and counted once. The rows keep their own `expands`, which is per grant, and both halves of a `deny` → `allow` move carry it.
  - **`summary`** is `{rows, changes, widenings}` — exactly the three numbers `diff`'s summary line prints, with `rows` the published row count.
  - **`question`** is the review question verbatim, `null` where the text asks none (no change). **`reproduce_command`** is the copyable `agents-shipgate diff --base <sha>`, `null` where the text offers none — a provided diff or a `check` comparison, which names no base commit. For a commit head it is run after checking out `head_commit`, which the comparison already publishes. It is published on a result with no change too, because the text prints it there ([#812 follow-up](#host-comparison-coverage-812)); an incomparable comparison publishes no `review` at all, and its text builds the same line from the commits the comparison already names.
- **What the block cannot say.** The contract refuses a block that disagrees with its rows: the changes must stand for every published row exactly once, `summary` must count them, and **a joined change whose two sides read alike is refused**. So a route that redacts a rule's arguments cannot publish `allow: Bash(<redacted-arguments>) → allow: Bash(<redacted-arguments>)`; `check` and a provided diff publish their rows alone, as their text prints them, one entry per row.
- **Where.** Top-level `review` in `shipgate diff --json` (capability diff `0.3`) and `host_comparison.review` in `verifier.json` (verifier schema `0.20`, [`docs/verifier-schema.v0.20.json`](docs/verifier-schema.v0.20.json)). The two are the same object for the same comparison. Neither version had shipped before 1.1.0, which publishes both — `1.0.0` shipped `0.2` and `0.19` — so both are extended in place rather than bumped again, alongside #812's `coverage`. `check`'s boundary result (`shipgate.agent_boundary_result/v3`) gains the row member only; the control envelope's `capability_rows` is untouched.
- **Text.** Unchanged, line for line, for every run this build produces. The renderer now reads the published block where a comparison carries one, so a `HostComparison` validated back from `verifier.json` prints the entries that artifact published instead of its bare rows; a comparison with no block, such as the one `check` builds from its own rows, still renders through `review_changes`, and so does a copy whose rows a caller sliced.
- **What does not change.** `comparison_status`, `incomparable_reasons`, `rows` and every row value, `unchanged_limits`, `coverage`, the inventory digests, saved host-grants baselines and drift payloads, `check`'s decision, the control envelope's `capability_rows`, and every control state, permission and next action. `minimum_control_contract_version` stays `21`, and runtime contract v40, unpublished before 1.1.0, is extended in place.
- **Compatibility.** `host_comparison` is a closed object, so a reader validating against the published [`docs/verifier-schema.v0.19.json`](docs/verifier-schema.v0.19.json) rejects a `0.20` artifact for `review` as it already does for `coverage`; that schema stays frozen. A row is *not* closed in any published schema, so the same `0.19` reader, and a `1.0.0` reader of `docs/agent-boundary-result-schema.v3.json`, still validate a row carrying `disposition`. The current reader reads a `0.19` (or `0.18`) artifact with `review: null` and no disposition, which is what that build knew, and refuses one that claims either. A `diff --json` consumer sees `capability_diff_schema_version: "0.3"` and one more new top-level key.

<a id="host-diff-review-text-795"></a>

## Migration Note: 1.1.0 — concrete permission and MCP changes, and a review question, in host-diff text (#795)

This is slice 1, the text. No schema, contract, member, row, row value, row count, check id, exit code or `minimum_control_contract_version` moved with it: `diff --json`, `verifier.json`'s `host_comparison`, `check`'s `rows` and the control envelope's `capability_rows` published exactly what they published before, and the host-config and cold-start benchmark replays were unchanged. What changed is the human text of `diff`, `verify --format text`, the manifest-free PR comment (`pr-comment.md`) and `check --format text`, which now read the rows through one function, `review_changes` in `core/capability_diff_rows.py`. Slice 2 publishes the same facts, so a machine consumer reads them too; the row values and the row count stay untouched there as well. See [the JSON migration note](#host-diff-review-json-795).

- **Permission rules name their disposition.** A rule cell reads `allow: Bash(npm *)`, `deny: …` or `ask: …` where it read `Bash(npm *)`.
- **A replacement or move the engine established is one change.** An allow rule the permission lattice decided another replaced, the pair behind `permission_widened` or a decided narrowing (#816), prints as one entry with its before and after and the direction `widened` or `narrowed`: `allow: Bash(npm test:*) → allow: Bash(npm *)`. The exact same rule text that left one disposition and arrived in one other, in one host and source, prints as `moved`: `deny: Bash(git push *) → allow: Bash(git push *)`. The entry carries the more severe of the two rows' severities and ⚠ when either row expands. Nothing else is joined: an undecided replacement, a case edit, rule text that left one settings file and arrived in another, or a rule removed from or added to two dispositions stays as its rows. A rule both a replacement and a move could claim joins the replacement. `--json` keeps the removal and the addition as two rows with `direction` `added` and `removed`, and, since slice 2, publishes the joined change, its direction and the two rows it stands for in `review`.
- **Redacting routes never join.** `check` and a provided diff print `Bash(<redacted-arguments>)`, so a joined replacement would read as identical sides. Those routes keep both rows, with dispositions.
- **MCP servers name their published launch facts.** An added or removed server reads `billing (command name npx; env keys BILLING_TOKEN)` or `linear (url https://mcp.linear.app/<redacted-path>; header keys Authorization)`; a changed one reads its difference, `gh: command name npx → docker; env keys +GH_HOST`. Only the grant's already-published `transport`, `endpoint`, `env_keys` and `header_keys` are read, never a value. A command server's `endpoint` is the name of its command's first word, never its path, so the fact is labelled `command name`: `npx`, `./npx` and `./tools/npx` all read `command name npx`. Command names, key names and endpoints pass through the #802 label redaction, and at most five names are listed before "and N more". A URL prints only in the sanitized form the engine publishes for `http`, `https`, `ws`, `wss` and `sse` URLs: scheme, host and optional port, and no path but `/` or `/<redacted-path>`. That sanitizer returns any other value as written, so `${SLACK_MCP_BASE}/hooks/…`, a URL without a scheme or a custom scheme's URL reads `url not shown`; a change from or to one names the printable side, `url https://hooks.example.com/<redacted-path> → not shown`, and a change between two reads `url changed (not shown)`. The grant's JSON `endpoint` is unchanged. When none of those facts differ, the entry says what was compared and that the change is elsewhere, instead of printing `gh → gh` or calling the command unchanged: `npx` → `./npx` with the same arguments reads `gh: no difference in the command name npx, env key names or header key names; the change is in a detail this output does not show, such as the command's path or arguments`, and a URL server ends `such as the URL's query or another setting`. Showing arguments is #819.
- **`diff`'s count.** The summary counts entries: `3 change(s) from 4 rows, 3 widening what the agent may do (⚠).` The `from N rows` clause appears only when an entry joins rows. Those three numbers are `review.summary`'s `changes`, `rows` and `widenings`, so a script never counts them from the text.
- **`verify`, the PR comment and `check` text print ⚠** before an entry that widens, as `diff` does.
- **A review question and references.** An explicitly comparable result with at least one entry ends with `Review question: Does the team intend this declared capability change?` (or `these N … changes?`), with `(from M rows)` before the `?` when an entry joins rows, so the question agrees with the row count in the control headline beside it; `capability`, because an entry may be an MCP server, a hook, a workflow grant or instructions as well as a permission rule. Where the comparison names a base commit and its head is a commit or the working tree, two lines follow: `Compared: base <8> → head <8>, agents-shipgate <version>.` (or `→ working tree at HEAD <8>`) and a copyable `agents-shipgate diff --base <base sha>`, prefixed for a commit head by "check out <head sha>, then run". `check` text and a provided diff name no base commit and print the question alone. In the PR comment the command is inline code and a blank line ends the entry list, and separates the two lines from the headline on a refusal whose coverage names no source, so Markdown never renders them as one paragraph (review cycle 4). Slice 1 left no-change, not-compared-only and incomparable answers without either line; they now print the two reference lines as well — except where the run named no base commit, `shallow_history` and an unfetched base among them, which carry neither line, as they carry no block — and still no question, since there is no change to ask about ([#812 follow-up](#host-comparison-coverage-812)). On a refused comparison, which opens `Cannot compare against <ref>: …` or `Host capability comparison unavailable: …`, the first line is labelled `Inputs:` rather than `Compared:` — the same commits, the same version and the same reproduction, named as what that run was handed rather than as a comparison it did not make (review cycle 1).
- **Read back from JSON.** The reviewer view is computed where the rows are built and is not a row field, so equality and serialization ignore it. Slice 1 therefore printed each published row as it was — without dispositions, joins or MCP facts — when a `HostComparison` was validated back from `verifier.json`; since slice 2 the comparison carries what it presented, so re-reading it prints the entries it published.

<a id="relative-out-current-directory-818"></a>

## Migration Note: 1.1.0 — a relative `--out` resolves against the current directory, and printed artifact paths open from the caller (#818)

No schema, contract, refusal code or `minimum_control_contract_version` moves, and no error kind, exit code or JSON field is added. What changes is where `verify` and `scan` write for a relative `--out` typed outside the directory they used to join it to, how `verify --format json` and `scan` spell the artifact paths they print, the `--out` in the commands `verify` emits, and how `audit --host` answers an `--out` that names a directory.

**Why.** Three commands resolved a relative `--out` against three directories, and none said which. `verify` joined it to the Git root of `--workspace`; `scan` joined it to the manifest's directory, as it joins the manifest's own `output.directory`; `audit --host` resolved it against the current directory, as `agent control --reports-dir` does. From a sibling directory, `verify --workspace ../repo --out rel` wrote an untracked `rel/` into the scanned checkout, which the next run there counted among its changed files. It printed `rel/verifier.json`, which does not exist from the caller, and `agent control --workspace ../repo --reports-dir rel` in the same shell read `./rel`, a different directory. `fixture run <name> --out rel` joined `rel` to the fixture's temporary copy and then removed the copy, so the report directory it printed was already gone. `audit --host --out <existing directory>` exited `4` as `other_error`, naming a temporary file the caller never typed.

**The rule.** An output location typed on the command line is the caller's path: absolute as given, relative against the current directory. That holds for `verify --out`, `scan --out`, `fixture run --out`, `audit --host --out` and `agent control --reports-dir`. An omitted one keeps its default: `agents-shipgate-reports` under `--workspace` for `verify` and `agent control`, the manifest's `output.directory` (relative to the manifest) for `scan`, and no file for `audit --host`. `verify`, `scan` and `fixture run` take a directory; `audit --host` takes a file. Each `--help` states the base, the kind and the default. The output-directory rule of [#804](#output-directory-repository-content-804) judges the directory the spelling reaches, so `--out .` typed inside `docs/` or `.claude/` is refused like `--out <repo>/docs`.

**Not silent.** Where a relative `--out` now names a different directory than `1.0.0` did, the command prints one line on stderr before it runs: for `verify`, anywhere but the Git root (for `--preview` outside Git, anywhere but `--workspace`); for `scan`, anywhere but the manifest's directory. The line reads `note: --out rel resolves against the current directory, so this run writes to <new>. Agents Shipgate 1.0 resolved it against the Git root (<old>); pass that absolute path to keep writing there.`, naming `--workspace` in place of the Git root for `--preview` outside Git and the manifest's directory for `scan`. Stdout, the verdict and the exit code do not change. Nothing is printed for an absolute `--out`, for an omitted one, or from the directory `1.0.0` resolved against.

**Printed paths.** `verifier.json` keeps `artifacts`, `head_report_json` and `base_report_json` relative to its `workspace` (the Git root) when they lie inside the repository, and absolute otherwise, so a reports directory stays portable. `verify --format json` prints the same object with each relative one spelled for the invoking shell: relative to the current directory when beneath it, absolute otherwise, the rule `verify --format control` and `agent control` already use for envelope artifact paths (#575). Run from the Git root, stdout and the file are identical, as before. `scan`'s printed `Reports:` list follows the same rule, while `report.json`'s `generated_reports` stays relative to the manifest's directory. `fixture run` prints the absolute report directory.

**Emitted commands.** `fix_task.verification_command`, the `allowed_next_commands` and repair commands built from the same request, and the `verify` commands `--preview` routes to name `--out` absolutely whenever they carry it, so they write to the same directory from wherever they are run. They already named `--workspace` absolutely. `agent control`'s recovery for a superseded pointer is the producing run's own command with every other token kept and `--out` naming the directory it read, absolutely, unless that command already publishes there from any directory. `audit --host`'s recovery commands already named `--out` absolutely.

**`audit --host --out <directory>`.** Refused before the inventory is read, and before `--save-baseline` writes anything: exit `2`, `config_error`, `--out <dir> is a directory; --out takes a file path, such as <dir>/host-grants.json. Nothing was written.` `next_actions[0]` is the same request with only `--out` changed to that file, as a `command`. When that file already exists it is a `review` step with no command, so following it never replaces a file nobody named.

**Compatibility.**
- **A run from the Git root (`verify`) or from the manifest's directory (`scan`)** is unchanged. That covers the GitHub Action's `verify` mode, which runs `--workspace .` from the checkout root, and its `scan` mode with the default `config`. It also covers the Claude Code Stop hook, which passes no `--out`, every documented invocation, and `verify --workspace <nested project>` run from the root.
- **The GitHub Action's `scan` mode with a `config` below the checkout root** now writes `output_dir` beneath the checkout root, where the Action's later steps (outputs, annotations, upload) read it. Before, it wrote beside the manifest and those steps found nothing.
- **A script that runs `verify --workspace <repo> --out <relative>` from another directory** now writes beneath its own current directory, and says so on stderr. Pass `<repo>/<relative>` to keep the old location. An `agent control --reports-dir <relative>` in the same script now reads the directory that `verify` wrote.
- **A script that runs `scan -c <path>/shipgate.yaml --out <relative>` from another directory** likewise. With `--workspace`, each manifest's reports now go to `<cwd>/<relative>/<project>` rather than `<manifest directory>/<relative>/<project>`.
- **A consumer of `verify --format json` stdout run outside the Git root** that joined `artifacts` values to `workspace`: a relative value is now relative to the current directory. Open stdout's paths as given, or read `verifier.json` for the repository-relative spelling.
- **An in-process caller of `run_verify` or `run_preview`** that passes a relative `out` now has it resolved against the process's current directory. `run_scan`'s `output_dir` keeps its manifest-relative meaning; only the `scan` and `fixture run` commands anchor `--out`.
- **A `fix_task.verification_command` recorded by `1.0.0`** names a non-default `--out` relative to the Git root, which resolves elsewhere when the command is typed anywhere else. `agent control` does not replay that spelling in a recovery: for a superseded pointer it names the recorded command with `--out` replaced by the absolute directory it read, the #804 recovery removes `--out`, and a recovery rebuilt from the request names the directory absolutely (#575). What presents a recorded verifier as it is, such as `agent handoff --from` and the `pr-comment.md` that run wrote, still prints the command as recorded; re-run `verify` to record an absolute one.
- **A consumer that treated `audit --host --out <directory>` as exit `4` with `other_error`** now sees `2` with `config_error`. An `--out` that cannot be written for any other reason is still `4`.
- **Not changed here:** `verify --config` stays relative to `--workspace`, and `--baseline`, `--policy-pack` and `--diff-from` to the Git root: they name repository inputs, not output locations. `audit --host --baseline-file` stays relative to `--workspace`. The #804 refusal still names an output directory by its repository path. `baseline save`, `capability export` and `agent handoff` already resolved `--out` against the current directory.

<a id="permission-rule-direction-816"></a>

## Migration Note: 1.1.0 — permission rule direction: `:*` rules, moved rules and one MCP tool (#816)

This extends host-grants `0.6` and runtime contract `40` in place, as #693 and #714 did: neither had shipped in a tagged release before 1.1.0, and published `1.0.0` emits host-grants `0.5` and contract `39`. No schema, member, check id, evidence kind or `minimum_control_contract_version` moves. What changes is the value of existing fields for three rule shapes: drift `expansion_signals`; row `direction`, `expands`, `severity` and `why` in `diff`, `verify`'s `host_comparison`, `check` rows and the control envelope's `capability_rows`; a one-tool MCP allow grant's `wildcard`, `access` and `risk`, and so what counts wildcard grants (the `audit --host` Markdown wildcard warning and `org`'s `wildcard_permission_rule_count`); and `check` decisions, with the `host_settings_narrowed` diagnostic and the `SHIP-VERIFY-TRUST-ROOT-TOUCHED` excuse #661 ties to it. Most rows in the table below remove a warning or a blocking decision, but not all: two `Bash(npm run test:unit)` rows and the `Bash(git log *)` moved-in row add a warning or review, and two rows lose a `permission_widened` name. Each reading follows Claude Code's permissions documentation (https://code.claude.com/docs/en/permissions, "Wildcard patterns" and "MCP").

| Edit | `expansion_signals` before → after | ⚠ rows before → after | `check` before → after |
| --- | --- | --- | --- |
| `Bash(npm:*)` → `Bash(npm test:*)` | `allow_rule_added: …Bash(npm test:*)` → none | 1 → 0 | `require_review` (`…-PERMISSION-ALLOW-EXPANDED`) → `allow` |
| `Bash(npm test:*)` or `Bash(npm test *)` → `Bash(npm test)` | `allow_rule_added: …Bash(npm test)` → none | 1 → 0 | `require_review` → `allow` |
| `Bash(npm test:*)` → `Bash(npm:*)` | gains `permission_widened: …Bash(npm test:*) -> Bash(npm:*)` | 1 → 1 | `require_review` (unchanged) |
| `Bash(npm run test:*)` → `Bash(npm run test:unit)` | none → `allow_rule_added: …Bash(npm run test:unit)` | 0 → 1 | `allow` (`host_settings_narrowed`) → `require_review` (`…-PERMISSION-ALLOW-EXPANDED`) |
| `Bash(npm run test:unit)` added beside `Bash(npm run test:*)` | `allow_rule_added: …Bash(npm run test:unit)` (unchanged) | 1 → 1 | `allow` (`host_settings_narrowed`) → `require_review` (`…-PERMISSION-ALLOW-EXPANDED`) |
| `Bash(npm run test:unit)` → `Bash(npm run test:*)` | loses `permission_widened: …Bash(npm run test:unit) -> Bash(npm run test:*)` | 1 → 1 | `require_review` (unchanged) |
| allow `Bash(git status *)` → `Bash(git status --short *)`, with `Bash(git log *)` moved from `deny` to `allow` | loses `allow_rule_added: …Bash(git status --short *)` | 3 → 2 | `require_review` (unchanged) |
| allow `Bash(git *)` with deny `Bash(git log *)` → allow `Bash(git log *)` alone | gains `allow_rule_added: …Bash(git log *)` | 1 → 2 | `require_review` (`…-PERMISSION-DENY-REMOVED`, unchanged) |
| allow `Bash(git status *)` with deny `Bash(git *)` → allow `Bash(git *)` alone | loses `permission_widened: …Bash(git status *) -> Bash(git *)` | 2 → 2 | `require_review` (unchanged) |
| `mcp__github__get_issue` added | `wildcard_allow_added` → `allow_rule_added` | 1 → 1, `high` → `medium` | `block` (`…-PERMISSION-WILDCARD-ALLOW`) → `require_review` (`…-PERMISSION-ALLOW-EXPANDED`) |
| `mcp__github` → `mcp__github__get_issue` | `wildcard_allow_added: …mcp__github__get_issue` → none | 1 → 0 | `block` → `allow` |

- **`:*` on a `Bash` rule.** A trailing `:*` is read as the trailing ` *` it spells, and a trailing ` *` that is a rule's only wildcard also covers the bare command, so `Bash(npm:*)` covers `npm`, `npm test` and `npm test --watch` but not `npmx`. Only a `:*` that ends the pattern counts. A `:*` with nothing or whitespace before it (`Bash(:*)`, `Bash(npm :*)`) is left undecided, so it keeps its add signal. Other tools keep a colon as argument text: `WebFetch(domain:*)` ↔ `WebFetch(domain:example.com)` and `Bash(npm *)` ↔ `Bash(npm test:*)` answer as before. A settings change whose only effect is such a narrowing is now recorded as `host_settings_narrowed` and does not raise `SHIP-VERIFY-TRUST-ROOT-TOUCHED` (#661).
- **A command that continues a `:*` rule's last word with a colon.** The same page makes the space before a trailing star part of the rule, so `Bash(npm run test:*)`, which is `Bash(npm run test *)`, does not cover `npm run test:unit`, and `Bash(bundle exec rake db:*)` does not cover `bundle exec rake db:migrate`. Read as text, the prefix `npm run test:` covered such a command, and now it does not: replacing the rule with the command, or adding the command beside it, is an expansion. The added row is ⚠ with `expands: true`, drift has `allow_rule_added` for it, and `check` moves from `allow` to `require_review` with `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED`. The change is no longer recorded as `host_settings_narrowed`, so #661 no longer excuses its `SHIP-VERIFY-TRUST-ROOT-TOUCHED`. The reverse, `Bash(npm run test:unit)` → `Bash(npm run test:*)`, keeps its ⚠, `allow_rule_added` and `check` decision, but the two rules are now incomparable, so it is no longer named `permission_widened`. The space spelling `Bash(npm run test *)` answered both ways already, and `Bash(npm run test*)`, with no space, covers `npm run test:unit`.
- **Moved rules.** A rule whose identical text left one disposition and arrived in another in the same host and source is a moved rule. Rules are matched by exact text, never by likeness or case. Before the one-out, one-in pairing, a rule moved *into* `allow` from `deny` or `ask` is always set aside, and keeps its own signals (`allow_rule_added`, and `deny_rule_removed` or `ask_rule_removed`). A rule moved *out of* `allow` is set aside only when another allow rule also left, which is then the replaced one. When it is the only allow rule that left, it is the replaced rule: it was granted at the base, so the arrival is compared with it as before. `Bash(npm *)` → `Bash(npm test *)` with `Bash(npm *)` moved to `deny` or `ask` stays "3 change(s)." and `allow`, and `Bash(git status *)` → `Bash(git *)` with `Bash(git status *)` moved to `deny` keeps its `permission_widened` signal. One consequence runs the other way: when the only allow rule that arrived is one that moved from `deny` or `ask`, it is no longer paired with the allow rule that left, so its `allow_rule_added` is never suppressed as a narrowing (the table's `Bash(git log *)` row: `git log` was denied at the base and is allowed now). For the same reason, when that moved-in rule is wider than the allow rule that left, the edit is no longer named `permission_widened`: allow `Bash(git status *)` with deny `Bash(git *)` → allow `Bash(git *)` keeps both ⚠ rows, `allow_rule_added` and `deny_rule_removed` for `Bash(git *)`, and `require_review`, and loses `permission_widened: …Bash(git status *) -> Bash(git *)`.
- **One MCP tool.** `mcp__<server>__<tool>`, and `mcp__<server>__<prefix>*`, are scoped: the grant is `wildcard: false`, `access: execute`, `risk: medium`, and the row reads "runs without a prompt". `mcp__<server>`, `mcp__<server>__*`, and any token whose server segment is empty or holds a glob, or whose tool segment is empty, opens with `*` or holds `[`, `]`, `?`, `{` or `}`, stay whole-surface grants: `high`, "matches every target of this kind, without a prompt", and blocking. `mcp__<server>` is compared as `mcp__<server>__*`, so narrowing it to one tool is no longer an expansion, and widening one tool to it is named `permission_widened`.

**Compatibility.**
- **A saved baseline holding a one-tool MCP allow rule** (every baseline `1.0.0` wrote, and a `0.6` baseline saved from a source tree before this change) recorded it as `wildcard: true`/`high`. The grant id is unchanged, so drift reports one `changed` grant for it, with no expansion signal and `expands: false`, and `--fail-on-drift` exits `20` once. Review the row and re-save the baseline; a `1.0.0` baseline must first be moved aside, as [the hook loading basis note](#hook-loading-basis-714) describes. `:*` and moved rules change no grant field, so baselines holding them are unaffected.
- **A consumer counting ⚠ rows, `expands: true` or `expansion_signals`** sees fewer for the narrowings above, one more signal for a `:*` widening, one more ⚠ row and `allow_rule_added` for a rule moved into `allow` under a removed broader allow rule, and one more ⚠ row, `expands: true` and `allow_rule_added` when a command that continues a `:*` rule's last word with a colon replaces that rule (`Bash(npm run test:*)` → `Bash(npm run test:unit)`). Two edits lose their `permission_widened` signal while their ⚠ rows, other signals and `check` decision stay the same: `Bash(npm run test:unit)` → `Bash(npm run test:*)`, whose rules are now incomparable, and a rule moved into `allow` that is wider than the allow rule that left (allow `Bash(git status *)` with deny `Bash(git *)` → allow `Bash(git *)`).
- **A gate reading `check` decisions** sees the moves in the table: `require_review` → `allow` for a `:*` narrowing alone, `block` → `require_review` for one MCP tool, and `block` → `allow` for narrowing a whole-server MCP grant to one tool. One move asks for more review: `allow` (with `host_settings_narrowed`) → `require_review` (`SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED`) when a command that continues a `:*` rule's last word with a colon replaces the rule or is added beside it (`Bash(npm run test:*)` → `Bash(npm run test:unit)`, `Bash(bundle exec rake db:*)` → `Bash(bundle exec rake db:migrate)`); like any settings change that is not a decided narrowing, it also raises `SHIP-VERIFY-TRUST-ROOT-TOUCHED`.
- **A reader counting wildcard grants** no longer counts a one-tool MCP allow rule. The `audit --host` Markdown line "⚠ N wildcard allow rule(s) above low risk" leaves it out, and is not printed when it was the only one (`Read` plus `mcp__github__get_issue` printed it before and prints no such line now); `org`'s `wildcard_permission_rule_count` drops by one for each such rule.
- **Not changed.** Rewriting one spelling into the other (`Bash(npm *)` → `Bash(npm:*)`) grants nothing new, but the lattice decides direction, not equivalence: the added spelling keeps `allow_rule_added` and `check` still requires review. `PowerShell` rules, which the same page documents with the `:*` suffix, are still read as text. Recorded benchmark runs keep the rows the engine printed when they ran, and every vendored host-config and cold-start case replays to its recorded outcome unchanged.

<a id="partial-clone-diff-objects-missing-817"></a>

## Migration Note: 1.1.0 — `diff` refuses a partial clone missing its base objects (#817)

No schema, contract or `minimum_control_contract_version` moves, no new exit code is added, and no JSON field is added. This adds one agent-mode error kind, `objects_missing`, and corrects the hydration example `verify` prints for its `objects_missing` diff status.

**Why.** In a partial clone (`git clone --filter=blob:none` or `--filter=tree:0`) the checkout fetches the head's objects and nothing else. `diff` reads its base side from Git with lazy fetching disabled, so when the base differs from the head it could not copy the base tree: it exited `1` with a `ConfigError` traceback (a treeless clone, a `CalledProcessError` one), printed nothing on stdout, and emitted no agent-mode line. In the same blobless clone, `verify`, `verify --preview` and `check` already answered with a structured, fail-closed result. `verify`'s remediation suggested `git fetch --refetch origin`, which applies the clone's configured `remote.<name>.partialclonefilter` again, fetches no blob, and leaves every one of those commands failing the same way.

**The refusal.** When the base archive fails and a walk of the base commit's objects shows objects the clone's promisor remote still owes, `diff` exits `2`, prints one line on stderr naming the side it could not read, and in agent mode emits `{"error": "objects_missing", "exit_code": 2, ...}`. `next_actions` holds one `kind: "command"` action per promisor remote the clone's configuration names, in configuration order: `git -C <workspace> fetch --refetch --no-filter <remote>`. A remote is named only when Git accepts its name as a remote name (the `refs/remotes/<name>/` test `git remote add` applies, so `up/stream` is named), it has a `remote.<name>.url`, and it does not start with `-`, which `git fetch` would read as an option. No other name, `origin` included, is put in its place: when no promisor remote qualifies, `next_actions` is one `kind: "review"` action and the example ends in a `<remote>` placeholder. The message ends with the sentence `verify` reports as `diff_status.remediation` for the same reason, with the first command (or the placeholder) as its example. Shipgate leaves that command to the operator and fetches nothing itself: every Git read sets `GIT_NO_LAZY_FETCH=1`, as before.

**Compatibility.**
- **A consumer that switches on `error` and falls through on unknown kinds** is unaffected. One that treated every `diff` failure as exit `1` now sees `2` for this case, the same exit a shallow checkout's refusal uses.
- **`verify`'s `diff_status.remediation` text for `objects_missing`** now reads `git fetch --refetch --no-filter origin` and says "Shipgate runs Git with GIT_NO_LAZY_FETCH=1" where it said "Verification runs with". The reason, `fetch_repairable` and every control route are unchanged.
- **Not changed here:** a shallow checkout is still refused first, as `config_error` with `git fetch --unshallow`; after that fetch a partial clone can still report `objects_missing`. Missing objects with no promisor behind them, as in a corrupt repository, are not reported as `objects_missing`, and fail as before. `verify` without `--preview` in a treeless clone still exits `4` with `internal_error`, as it did before.

<a id="workspace-read-cause-813"></a>

## Migration Note: 1.1.0 — a workspace that cannot be read is named, and refuses every Git-bound pointer (#813)

No schema, contract, error kind, refusal code or `minimum_control_contract_version` moves, and no JSON field is added. What changes is the text of some refusals, the `next_actions` `agent control` prints for them, and which pointers read as current when the workspace cannot be observed.

**Why.** The live-workspace reader behind `agent control`, `verify --format control`/`text` and the human-review decision reader discarded every failure to read the repository. Each refusal it caused said only that "the current set of uncommitted changes could not be determined", and `agent control` routed each one back to the producing `verify`. In a repository whose own Git configuration the worktree readers refuse — Git LFS (`filter=lfs` on tracked files), git-crypt (`filter.git-crypt.*`, `diff.git-crypt.textconv`), a local `diff.*` driver, a non-empty `.git/info/attributes` — that `verify` published a pointer the next `agent control` refused the same way, so an agent following `next_actions` looped forever; `verify --head HEAD` passed and was refused too. Separately, when the reader could not observe the workspace at all (no readable `.git`, or Git refusing the checkout), every pointer short of `complete` was returned without a currency check: a `review_publishable` pointer, with commit, push and update_pr, exited `0` over a tracked edit and an untracked file it never saw.

**The cause.** Every refusal a workspace that could not be read produces now leads with why: the configuration key or path Git's own refusal names (`filter.lfs.clean`, `assets/logo.bin`, `diff.lockb.textconv`, `.git/info/attributes`), a diff read's classified reason, or another Shipgate error's own sentence. Remediation clauses written for a `verify` of refs ("Commit the intended changes and verify refs") are dropped, because they do not clear this read. The sentence is redacted (a tracked file named like a token prints as `[REDACTED:github_token]`) and capped, never carries a configuration value or file content, and text an error from outside Shipgate carries is replaced by its type name. The refusal for a reports directory holding repository content (#804) is redacted the same way. `verify`'s own `diff_status` for local `diff.*` configuration now names the keys, never their values.

**The next action.** `agent control` chooses `next_actions[0]` by the cause:
- **Git configuration the worktree readers refuse:** `kind: "review"`, with no command. It names the cause, says that re-running `verify`, with or without `--head`, does not change the answer in this repository, and names `agents-shipgate diff --workspace <path>` as the read-only route. It never advises removing the configuration.
- **A reports directory holding repository content:** unchanged (#804).
- **An uncommitted change beyond a static read bound, or a Git timeout:** the producing `verify` command, with `why` saying to commit or shrink the change first.
- **Anything else:** unchanged, the producing `verify` command.

**Every Git-bound pointer refuses.** When the workspace cannot be observed at all, `agent control` exits `4` for every pointer that binds a HEAD, a base, a merge base, an overlay or a snapshot kind, whatever its control state: `workspace_unverifiable`, or `workspace_unverified` for a `complete` pointer as before. A pointer binding none of these — a `scan`, or `verify --preview` run outside a Git checkout — has nothing to compare and still reads. `read_current_control(live=None)`, a caller that asks for no currency, keeps its behaviour.

**Compatibility.**
- **A consumer that assumed an `agent control` refusal always carries a `kind: "command"` action** now sees `kind: "review"` for repository configuration causes. Route it to a person rather than rerunning.
- **A `review_publishable`, `agent_action_required` or `human_review_required` pointer read from a workspace that is not a readable Git checkout** exits `4` instead of `0`. Restore the checkout (or fix what makes Git refuse it) and read again.
- **An in-process caller of `agents_shipgate.cli.current_workspace.live_workspace`** receives a `LiveWorkspaceUnavailable` carrying the cause where it received `None`; pass it to `read_current_control(live=...)` unchanged. `read_current_control` accepts it beside `LiveWorkspace` and `None`.
- **A repository with Git LFS-tracked files, git-crypt, local `diff.*` configuration or a non-empty `.git/info/attributes`** still gets no current answer from `verify`/`agent control`; only the refusal and its route change. Supporting such repositories is not part of this change.
- **Not changed here:** global and system Git configuration are still not read, so an LFS filter configured only globally triggers nothing on its own. The refresh still reads the diff body to collect changed paths, so an uncommitted change over the body bound still refuses.

<a id="output-directory-repository-content-804"></a>

## Migration Note: 1.1.0 — an output directory that holds repository content is refused (#804)

No schema, contract, error kind, refusal code, exit code or `minimum_control_contract_version` moves. What changes is which `verify --out` values are accepted, and which pointers read as current.

**Why.** `verify` leaves its output directory out of every working-tree read it makes — the change set, the worktree overlay its pointer binds, the manifest-free host comparison and the static input census — and every refresh leaves the reports directory out of the change set it checks, so that a run's own reports never count as part of the change. The rule assumed the directory held nothing else. On published `1.0.0`, `verify --base main --out .claude` over a widened `.claude/settings.json` answered `complete`, `permissions.merge: true` and `merge_verdict: mergeable` with no findings, where the default output directory answers `human_review_required` with `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED`. That held for a committed widening, an uncommitted one, a new untracked settings file, and a deleted settings file whose deletion removed its deny rules (`SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED`), staged or committed. It held too for a trust-root file that carries the name of a Shipgate artifact: an untracked `.claude/commands/packet.md` under `--out .claude/commands`, a staged `.claude/skills/verification-inputs/SKILL.md` under `--out .claude/skills`, and an untracked `.agents-shipgate/capabilities.lock.json` under `--out .agents-shipgate`. `--out docs`, or `--out tools` for a manifest-named tool source, kept a `complete` pointer current across every later edit there. A symlink into the repository, and a case-variant spelling where the filesystem folds case, reached the same directories.

**The rule.** An output directory may be left out of the change set when leaving it out can hide nothing:

- it lies outside the repository;
- Git holds nothing beneath it: it is gitignored, empty, or does not exist yet, and no compared commit held anything there;
- everything Git holds beneath it is an uncommitted Shipgate artifact, untracked or staged, and no such path is a trust root: a file named like a report, pointer, verifier, packet, capability-lock, suggestion skeleton, Action payload, `skill lint`/`security`/`review` report or other artifact a Shipgate command writes into a reports directory, directly beneath it, or a file under its `verification-inputs/`.

These hold repository content:
- anything committed beneath the directory at `HEAD`, whatever its name;
- anything a compared commit held there that `HEAD` no longer does, and any committed path the index and the working tree no longer hold. A `git rm .claude/settings.json` that removes deny rules leaves no directory to find content in, and was hidden just the same. A worktree run compares the merge base it diffs against, including the base a manifest-free run's host comparison detects, which can be a local `main` in a repository with no remote. An archived `--head` run compares only the evaluated head: it diffs the merge base against that head in full, directory included, so a removal is in its own change set and nothing is hidden;
- any staged path, or untracked path Git does not ignore, that is not such an artifact;
- any path a trust root classifies (`core/trust_roots.TRUST_ROOT_SURFACES`), whatever its name, because a name cannot tell a generated `packet.md` from a slash command;
- a directory inside a trust root that Git does not ignore, even while it is empty, because every report a run wrote there would be a trust-root file;
- the repository root and its ancestors.

Git's own inventory decides this (`ls-tree` for committed content; `ls-files` and `check-ignore` with the exclude rules the change-set inventory uses). Staged generated reports stay allowed, because `verify` treats them as an advisory warning rather than content. The directory is judged by physical identity, so a symlinked or case-variant spelling is classified as the directory it reaches.

**The writer.** `verify`, `verify --head`, `verify --preview` and manifest-free `verify` refuse such a directory before the pointer is invalidated or anything is written: exit `2`, `config_error`, a message naming the directory and what it holds, and a `review` next action. The commits are resolved for this the way the run resolves them, including an auto-detected base. The existing refusals for `--out` at the workspace root or overlapping a named input are unchanged and still come first. `verify --preview` in a directory that is not a Git checkout classifies nothing, as there is no change set to leave anything out of.

The way out depends on the directory, and the message, the next action and `agent control`'s recovery all name the same one:
- **Any directory other than the workspace's default reports directory:** omit `--out`, or name a directory that is gitignored or outside the repository. Do not gitignore, untrack or move the files the directory holds to get past the refusal: done to `.claude` or `docs`, that takes real inputs out of every decision.
- **The default `agents-shipgate-reports`**, recognized by physical identity whether or not `--out` names it (the Action passes `--out agents-shipgate-reports`): omitting `--out` is never offered. Stray untracked or staged files that are not artifacts can be moved out, or the directory gitignored, as `init` does. Committed files beneath it need a change that untracks them (`git rm -r --cached agents-shipgate-reports`) and gitignores the directory; until that change merges, a worktree `verify` of it still finds the removal against its merge base, so pass `--out` naming a directory that is gitignored or outside the repository. The Action's `--head` run of that change passes.

**The readers.** `agent control`, `verify --format control` and the human-review decision reader classify the reports directory on every read, with the same rule, against `HEAD`, and against the merge base a worktree pointer records. They refuse any pointer in such a directory as `workspace_unverifiable`, whatever its control state. That includes a directory that held only artifacts when the run wrote it and gained content afterwards. A classification that cannot run refuses too, rather than falling back to a read that checks only completion. For this refusal, `agent control`'s recovery is the producing run's own `fix_task.verification_command` with only `--out` removed, so it publishes into the workspace's default reports directory with the same `--config`, base, `--head`, policy and baseline options; a rebuilt bare `verify` dropped `--base`, skipped a local base, and read a `human_review_required` change as `complete`. When the refused directory is the default one, the recovery is a `review` step instead.

**Compatibility.**
- **The default `agents-shipgate-reports`, and any directory that is gitignored, lies outside the repository, or holds only uncommitted Shipgate artifacts outside a trust root with nothing committed beneath it**, behave as before. One spelling improves: a case variant of such a directory beneath the repository (`--out <repo>/REPORTS` for an existing `reports`) is now excluded under the name Git stores. Before, Git matched nothing, and the run read its own reports as changes and exited `3`.
- **A `--out` naming `docs`, `.claude` or any directory beneath it, `.agents-shipgate`, a tool-source directory or any other directory with repository content** now exits `2`. That includes the GitHub Action's `output_dir` input: the Action runs `verify --head`, whose decision was never hidden this way, but it now refuses such a directory too.
- **A directory with a committed `.gitignore` of its own** (`out/.gitignore` holding `*`) holds committed content, and is refused.
- **A default `agents-shipgate-reports` with committed files in it**, or with committed files a worktree change removes, is refused the same way; see the way out above. Generated reports that are only staged stay allowed, and `verify` still only warns about them.
- **A pointer `1.0.0` published into such a directory** stops reading as current after upgrade: `agent control` exits `4` with `workspace_unverifiable`. Re-run `verify` into another directory.
- **A reports directory that also holds unrelated untracked files Git does not ignore**, such as notes beside the reports, now refuses every refresh. Move them out; for the default reports directory, gitignoring it also works.
- **The Claude Code Stop hook** passes no `--out`, so it publishes into the default reports directory. When that directory is refused, the hook's `verify` exits `2`, and the hook reports every exit other than `0` and `20` as advisory context without blocking the Stop, as it already did when the CLI could not start. So a change that would have soft-blocked the Stop on `agent_action_required` ends the turn with that context instead. Resolve the refusal the context names; the hook is not a trust boundary, and CI still decides.
- **Not changed here:** `diff` and `check` take no output directory. `scan` leaves nothing out of a change set, although the same readers refuse a `scan` pointer in such a directory. `verification prepare`/`assemble` do not leave their artifacts root out of the Git change set, and are not covered by the writer refusal. A `--workspace` that is not a Git checkout reads only a pointer that binds no Git identity, whatever `--reports-dir` names ([#813](#workspace-read-cause-813)). A gitignored output directory is still left out of the static input census as a whole, so a manifest-named input beneath it (`tool_sources: path: gen/tools.json` with `--out gen` and `gen/` gitignored) is read by the run but not bound to the pointer, and a later edit to it does not make the pointer stale; keep inputs out of the output directory.

<a id="workflow-label-redaction-contract-v40-802"></a>

## Migration Note: 1.1.0 — redacted workflow job, step, trigger and scope labels (contract v40, #802)

This extends host-grants `0.6` and runtime contract `40` in place, as #693 did: neither had shipped in a tagged release before 1.1.0. No member is added or removed. Only values change: a label that holds credential-shaped text, the entries of scope names that collide (below), and `check`'s `evidence.old` when the earlier level is not one GitHub accepts. Published `1.0.0` already printed a job id verbatim in `permission_contexts[].job`, `reusable_calls[].job`, the `write_scopes` and `effective_write_scopes` prefixes and the row text, a trigger in `triggers`, a permission scope name in `permission_contexts[].permissions` and the write-scope entries, and a job id and scope name in `check`'s `evidence.job` and `evidence.scope`; #771 and #693 added `step_actions[].job` and `.step` and the `job/step` and `job/destination` labels in `why`. A job id GitHub accepts may be shaped like a token (`ghp_` followed by 36 characters), and a step name may carry registry credentials (`Pull docker://ci:<password>@gcr.io/proj/img`), so each of those surfaces republished them.

- **What is redacted.** Every workflow label — a job id, a step's `id` or `name`, an `on:` trigger and a permission scope name — is published by one rule: the report redactor (known token shapes such as `ghp_…`, `AKIA…`, `xoxb-…`), then the host sanitizer (credential assignments such as `token=…`, and URLs), then the userinfo of every `scheme://…@` token inside the label, whatever it holds, which becomes `scheme://<redacted>@`. As for a step reference, the userinfo is everything before the token's last `@` once a trailing `@algorithm:hex` digest is set aside, so a password holding `/`, `:` or `@` is covered. `Pull docker://ci:<password>@gcr.io/proj/img` publishes as `Pull docker://<redacted>@gcr.io/proj/img`, and a job id `ghp_…` as `[REDACTED:github_token]`.
- **Where.** The label is computed once, where the workflow grant is built, and used in every field that names the job, trigger or scope: `permission_contexts[].job` and its `permissions` keys, `reusable_calls[].job`, `step_actions[].job` and `.step`, `triggers`, and the `write_scopes` and `effective_write_scopes` entries. The inventory, saved baselines, drift, `diff`, `check` rows, manifest-free `verify`, `verifier.json`, the PR comment and the control envelope read those fields, so they print the same label. `check`'s own workflow evidence (`evidence.job` and `evidence.scope` on `SHIP-HOST-BOUNDARY-WORKFLOW-WRITE-ALL` and `-PERMISSIONS-EXPANDED`) uses the same rule; it is not read from the grant but derived from the raw declarations, which it still compares, and two violations whose redacted evidence is identical dedupe into one, with the same rule, path and decision. `evidence.old` on `-PERMISSIONS-EXPANDED` publishes only `read`, `write` or `none`; an earlier level holding any other text, which GitHub rejects, is `null`, as a non-string level already was. The decision is unchanged.
- **`config_sha256` follows the published labels.** It is computed over the redacted projection, so no grant digest is taken over a raw token-shaped label. A grant whose labels hold no credential-shaped text and no `scheme://…@` userinfo keeps its digest; a step named `Clone ssh://git@github.com/org/repo` does not, because its label is redacted. The workflow file's artifact `redacted_sha256` is not changed; see the limits below.
- **What still compares.** A redacted label is still a label: one token-shaped job id, alone in its workflow, identifies its job, so its permissions, reusable call and step references compare as before and nothing refuses. A GitHub workflow holding one keeps complete coverage, and an unrelated change in the same pull request, such as a Claude Code shell permission, keeps its row.
- **Labels that publish alike refuse.** When two distinct job ids or two triggers in one workflow, or two scope names in one `permissions` mapping that a job's permissions are read from, publish alike, they would compare as one, so the inventory records a blocking `unsupported` coverage issue ("distinct job ids in this workflow publish alike once credential-shaped text is redacted, so they cannot be compared apart; rename or remove one so each publishes a distinct label"), as it does for a redacted step reference (#767). `audit --host` lists that message under its coverage issues, and for an unchanged workflow `diff --json` and `verifier.json` carry it as `unchanged_limits[].detail`; the `diff` and `verify` text and the PR comment name only the source and the `unsupported` kind, as for every unchanged limit (#721). Scope names that publish alike become one entry holding the widest level among them, so the grant never reads a declared `write` as `read`. Scope names collide within one mapping only: two token-shaped scope names that publish alike in two different jobs are not a collision, because each job's scopes are compared apart. A top-level mapping that no job inherits is read only into `write_scopes`, which is neither compared nor part of `config_sha256`, so its scope names are published redacted and never collide. Step labels are not compared, so two steps whose labels publish alike refuse nothing. While such a workflow exists, changed or not, the limit costs every route that cannot name it, on every run:
  - `check` is `incomparable` with no rows. On an unchanged workflow the reason is `unchanged_limits_not_representable`, and `SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` requires review, because its boundary result cannot carry a limit (#721). A pull request that only edits `.claude/settings.json` therefore gets no rows from `check`.
  - `audit --host --save-baseline` exits `2`: a baseline cannot acknowledge missing evidence.
  - `audit --host --drift` is `incomparable` with `current_inventory_incomplete`, and `--fail-on-drift` exits `20`.
  - Only `diff` and `verify` compare past an unchanged workflow and name it in `unchanged_limits`; a changed one refuses there too.

  Renaming one of the two so their labels differ clears it. The pull request that renames it still compares against a base that holds the collision, so its `check`, `diff` and `verify` refuse once more with `base_inventory_incomplete`. Its head can be saved as a baseline, and once the rename is on the base branch every route compares again.
- **Ordinary names are unchanged.** `build`, `test`, `deploy-prod`, `release_notes`, `secret-scan`, `token-refresh`, the documented triggers and scopes, `Tag v1:beta@2` and `docker://image:tag@sha256:<hex>` are published as written.

**Compatibility and limits.**
- **Over-redaction is display-only, except for a collision.** A name matching any of the report redactor's token patterns is redacted even when it is not a credential. Examples, not the full list: `sk-` followed by 16 or more letters, digits, `_` or `-` (`sk-integration-tests-matrix`), `gh[opusr]_` or `github_pat_` followed by 20 or more, `xox[aboprs]-` followed by 10 or more, an AWS key prefix such as `AKIA` or `ASIA` followed by 16 uppercase letters or digits, and `(sk|rk|pk)_(live|test)_` followed by 16 or more. Userinfo after `scheme://` is redacted whether or not it holds a credential: `Clone ssh://git@github.com/org/repo` publishes as `Clone ssh://<redacted>@github.com/org/repo`. One such job id still compares. Two in one workflow that publish alike, such as `sk-integration-tests-matrix` and `sk-integration-tests-linux-arm`, collide: while both exist, `check`, `audit --host --save-baseline` and drift refuse on every run, even when the workflow is unchanged, as described above. Renaming one of them clears it.
- **Renaming a lone redacted label to another that publishes alike is not a row.** `ghp_A…` → `ghp_B…` publishes the same job, whose permissions, calls and step references still compare, and `config_sha256` does not tell the two apart, so `diff`, `verify` and `check` show no row for it. `check`'s own evaluation pairs jobs by their raw ids, so a renamed job has no earlier declaration of its own there and is compared with the top-level `permissions` instead: a `write-all` it declares raises `SHIP-HOST-BOUNDARY-WORKFLOW-WRITE-ALL`, which blocks, and a scope it declares `write` that the top level does not grant as `write` raises `SHIP-HOST-BOUNDARY-WORKFLOW-PERMISSIONS-EXPANDED` (`old: read`, `new: write` under a top-level `read`), which requires review, each with no row beside it. Drift reports the rename once, as an artifact change (next item).
- **The workflow file's artifact `redacted_sha256` is not changed.** As on `1.0.0`, it is a digest of the whole parsed file with only secret-named values redacted, so a job id, a trigger, a scope name and a step name enter it as written. It digests a file committed to the repository rather than a published label, and it tells two files apart where the grant cannot. So renaming a lone redacted label to another that publishes alike, or editing only the password inside a step name, is no row in `diff`, `check` or `verify`, but `audit --host --drift` reports it once: `has_drift: true` with 0 typed grant changes and one `artifact_changes` entry for the workflow, and `--fail-on-drift` exits `20`. Review it, then re-save the baseline.
- **Scheme-less userinfo in a step label is not read.** Only a whitespace-delimited token holding `scheme://` is read for userinfo, from its first `scheme://` wherever that opens in the token (`Deploy (docker://u:<password>@registry/img)` is redacted), so `ci:<password>@gcr.io` without a scheme is published as written unless its password matches a token pattern. A label is free text, and reading every `a:b@c` as userinfo would rewrite ordinary prose. The scan is linear in the label, so a label as long as the workflow file costs no more than reading it.
- **A token joined to a name by `_`, a letter or a digit is not recognised.** Most of the report redactor's patterns (GitHub, AWS, Stripe, Slack) open at a word boundary, and `_` is a word character, so `deploy_ghp_…` and `deploy_AKIA…` are published as written while `deploy-ghp_…` publishes as `deploy-[REDACTED:github_token]`. The OpenAI pattern excludes only a preceding letter or digit, so `deploy_sk-…` is redacted. This predates #802 and is shared by every surface those patterns redact, so it is not widened here.
- **A `0.6` baseline saved from a source tree before this change** that holds a credential-shaped label drifts once: the relabelled job reads as a changed grant, a write scope under it may read as a widening, and the row repeats the raw label from that baseline file. Review it, then re-save the baseline. A baseline holding only ordinary labels is unaffected.
- **Validators pinned to the `0.6` schemas** accept every payload: no member changed. The regenerated `0.6` schemas describe the labels.
- **`minimum_control_contract_version`** stays `21`.

<a id="reusable-workflow-secret-mappings-contract-v40-693"></a>

## Migration Note: 1.1.0 — named reusable-workflow secret mappings (contract v40, #693)

This extends host-grants `0.6` and runtime contract `40` in place rather than minting `0.7`/`41`. Neither had shipped in a tagged release before 1.1.0: published `1.0.0` emits contract `39` and host-grants `0.5`, and the `0.5` schemas stay untouched. A reusable call gains two members, each present only when set, so a call with no named mapping and an ordinary target keeps the shape #771 gave it:

```json
{
  "reusable_calls": [
    {
      "job": "deploy", "uses": "./.github/workflows/deploy.yml", "secrets_inherit": false,
      "secret_mappings": [
        {"destination": "credential", "source": "PRODUCTION_TOKEN", "form": "secret", "unresolved_reason": null}
      ]
    }
  ]
}
```

- **What is read.** For a job with a reusable `uses:`, each `secrets:` entry whose whole value is `${{ secrets.NAME }}` (any spacing or YAML quoting) is `form: secret`, with `destination` the called workflow's secret input and `source` the name `NAME`. `${{ github.token }}` is the same source as `${{ secrets.GITHUB_TOKEN }}`: GitHub's contexts reference calls `github.token` "functionally equivalent to the GITHUB_TOKEN secret", so both are `source: "GITHUB_TOKEN"` and migrating between the spellings is quiet. The secret's value is never read. `secrets: inherit` is unchanged: `secrets_inherit: true`, no `secret_mappings`.
- **What is compared.** Each call's set of mappings. Adding or removing a destination, or pointing one at a different source name, is a `changed` row on the workflow naming `job/destination`. Its `why` says which case it is, and that a name does not establish the secret's privilege, whether the caller has it, or what the called workflow does with it, so this mapping change is not itself counted as a widening. No expansion signal is raised, so `expands` is `false`; `secrets: inherit` keeps its own widening signal. Reordering the entries is quiet. **Source names are compared case-insensitively** — GitHub's secrets reference says names "are case insensitive when referenced" and are stored uppercase — so `staging_token` → `STAGING_TOKEN` is not a remap; the name is still published as written. The **destination** is the callee's `workflow_call` secret id, which GitHub does not document as case-insensitive, so it is compared as written and a case-only edit there reads as a removal plus an addition.
- **Unresolved values are a named limit, not a blocking one.** Any other entry is `form: unresolved` with `source: null`, and nothing of its value is published or digested: `literal_value`, `expression` (including `${{ secrets['NAME'] }}`, `${{ inputs.x }}`, `${{ secrets.A || secrets.B }}` and the uppercase context spelling `${{ SECRETS.X }}`), or `not_a_string`. A `secrets:` that is neither `inherit` nor a mapping is one entry with `destination: null` and `secrets_not_a_mapping`. Each records a **non-blocking** `unsupported` coverage issue naming its `job/destination`, the way an unread `envFile` does. GitHub coverage therefore stays `complete`: `check`, `--save-baseline`, drift and every other row on that file behave exactly as they did on `1.0.0`. The entries are still compared on `(destination, form, unresolved_reason)` with no value, so adding one, removing one, or moving one between forms is a row. Only an edit *between two values of the same unreadable form* is not reported, and the named limit says where that is. Blocking on it instead would have made one `${{ github.token }}` call refuse every host row in the pull request.
- **Redacted values (#767).** A job's reusable `uses:` now passes through the same redaction as a step reference. When it is rewritten, the call carries `uses_redacted: true`. A destination or source name that is rewritten makes the entry `unresolved` / `redacted`. Both record the blocking coverage issue. Before this change, `org/repo/.github/workflows/x.yml@token=aaaaaaaa` → `@token=bbbbbbbb` compared as unchanged with no row and no limit, on published `1.0.0` and on contract `40` as #771 left it. A token such as `ghp_…` in a reusable target, which `1.0.0` published verbatim, is now redacted.

**Compatibility.**
- **A committed `0.4` or `0.5` baseline holding a reusable call** is incomparable with `baseline_reusable_workflow_secret_mappings_unavailable` beside `baseline_workflow_step_actions_unavailable`; it never read mappings. Migrate as [the #771 note](#workflow-step-action-references-contract-v40-771) describes.
- **A `0.6` baseline saved from a source tree between #771 and this change** has no `secret_mappings`. It reads as "none declared", so a named mapping it held shows as an added destination: a row, never silence. Review and re-save it.
- **A workflow whose reusable call passes a literal or another unsupported value** keeps complete GitHub coverage and costs nothing on any route: `check`, `audit --host --save-baseline`, `diff`, `verify` and drift read as they did on `1.0.0`. The only new output is one non-blocking `unsupported` issue in the inventory, naming the `job/destination` whose value is not compared. `${{ github.token }}` costs nothing at all: it is read as `GITHUB_TOKEN`.
- **Validators pinned to earlier `0.6` schema bytes** from the source tree reject the new members. The regenerated `0.6` schemas carry them.
- **`minimum_control_contract_version`** stays `21`.

<a id="workflow-step-action-references-contract-v40-771"></a>

## Migration Note: 1.1.0 — workflow step action references (contract v40, #771)

Host-grants inventory, baseline and drift schemas `0.6` add one member to a workflow grant, present only when a step declares a listed reference. In a `0.6` grant its absence means the steps were read and declare none:

```json
{
  "step_actions": [
    {"job": "test", "step": "steps[0]", "uses": "actions/checkout@main", "form": "remote", "unresolved_reason": null}
  ]
}
```

- **What is read.** Each mapping step with a `uses:` key, in file order. `owner/repo[/path]@ref` is `remote` and `docker://…` is `docker`; the reference is compared as declared text and never fetched, so a branch, tag and SHA are equally opaque. `step` is the step's `id`, else its `name`, else `steps[N]` (zero-based). It is evidence for finding the step, not part of the comparison.
- **What is compared.** Each job's multiset of references. An added, removed or changed reference is one `changed` row on the workflow, naming `job/step` on each side, with `expands: false`. Reordering, renaming or re-id-ing steps that declare the same references is quiet; no execution-order dependency is evaluated. Permission widening and narrowing are still decided by the permission contexts alone.
- **What is not read.** A local `./…` reference is not listed and does not count as inspected: composite actions stay unread (#701).
- **Unresolved values.** An expression (`${{ … }}`), a string outside both forms, and a non-string value are listed as `unresolved` with `unresolved_reason` (`expression`, `unsupported_reference`, `not_a_string`). Their text is compared; what an expression evaluates to is not. A job whose `steps` is not a list, or a step that is not a mapping, is listed as `unresolved` (`steps_not_a_list`, `step_not_a_mapping`) with `uses: null`, so an absent `step_actions` still means the steps were read and declare nothing.
- **Redacted values.** A value the redactors rewrite is `redacted` and also records a blocking `unsupported` coverage issue. That covers known token shapes (`ghp_…`, `AKIA…`, `xoxb-…`), credential assignments, and registry or URL userinfo. Userinfo is everything before the last `@` once a trailing `@algorithm:hex` digest is set aside, so a password holding `/`, `:` or `@` is covered: `docker://user:password@registry/…` (in any letter case, and any other `scheme://`) is published as `docker://<redacted>@registry/…`, and a value with no scheme whose text before its last `@` holds a `:` or `@` is published as `<redacted>@<ref>`. A commit SHA, a tag, a port, `owner/repo/path@ref` and `docker://image[:tag]@sha256:<hex>` are not rewritten. Two such values could publish the same text, and a digest of either would be a digest of the credential, so the comparison refuses rather than read a distinct change as equal (#767).

**Compatibility.**
- **A committed `0.4` or `0.5` baseline holding a workflow grant** is loaded but incomparable. It never read step references, so its silence is not evidence that none changed. Upgrading changes what a gate built on it sees:
  - `audit --host --drift` reports `comparison_status: incomparable`, `incomparable_reasons: ["baseline_workflow_step_actions_unavailable"]`, `has_drift: null` and `next_action: null`. With `--fail-on-drift` it exits `20`.
  - `preflight` raises a `high`, `actor: human` `host_grant_drift` signal whose reason names `baseline_workflow_step_actions_unavailable`.
  - `audit --host --save-baseline` refuses to overwrite it: `Refusing to overwrite existing host-grants baseline <path>: unsupported_baseline_schema. The file was left unchanged.`

  To migrate, work from a checkout of the reviewed default branch. Re-saving acknowledges every grant that checkout declares, so never re-save from a branch under review.
  1. Run `shipgate audit --host` and review the inventory, including each workflow's `step_actions`.
  2. Move the old baseline aside, keeping it as evidence: `git mv .agents-shipgate/host-grants.json .agents-shipgate/host-grants.v0.5.json` (use your `--baseline-file` path if you set one).
  3. Run `shipgate audit --host --save-baseline` to write a `0.6` baseline at the default path.
  4. Run `shipgate audit --host --drift`; it now reports `comparison_status: comparable` with `has_drift: false`. Commit the new baseline through normal review.
- **A `0.4` or `0.5` baseline with no workflow grant** stays comparable. Every workflow the current inventory holds is then an added grant, and no side claims its references were compared. That is true of drift only: `audit --host --save-baseline` refuses to overwrite any baseline older than `0.6`, with or without a workflow grant, and exits `2` with `unsupported_baseline_schema`. Move the old file aside and re-save, as the refusal says (steps 2 and 3 above).
- **Git-backed `diff`, `check` and manifest-free `verify`** read both refs with the current reader and need no migration.
- **Validators pinned to the `0.5` schemas** reject a `0.6` inventory, baseline or drift payload. The `0.5` schema files stay published.
- **`minimum_control_contract_version`** stays `21`.

---

<a id="hook-loading-basis-714"></a>

## Migration Note: 1.1.0 — hook loading basis (#714)

No schema, contract or `minimum_control_contract_version` moves. What changes is the value of existing fields on `hook` grants, and which of them earn an expansion signal. A parsed hook file proves the file exists, not that a host loads it.

| Hook | `access` / `risk` | `hook_added` / `hook_changed` signal | Row |
| --- | --- | --- | --- |
| Declared in Claude Code settings, or Codex `.codex/hooks.json` | `execute` / `high` (unchanged) | yes (unchanged) | expands (unchanged) |
| Selected by a plugin that the repository's project settings (`.claude/settings.json` or `.claude/settings.local.json`) enable with `enabledPlugins` `true`, from a marketplace they register in `extraKnownMarketplaces` as a relative `directory` or `file` source inside the repository that lists the plugin with an in-repository source | `execute` / `high` (as in `1.0.0`) | yes (as in `1.0.0`) | expands, and says the project settings enable the plugin |
| Selected by a plugin in the repository without that enablement: `hooks/hooks.json` at a root a `.claude-plugin/plugin.json` or a `./`-sourced `.claude-plugin/marketplace.json` entry names, a `./` path in `hooks`, or inline hooks | `execute` / `medium` | no | a row that says plugin installation or enablement is not established |
| A Claude Code hook file nothing selects, such as `.claude/hooks/hooks.json` | `unknown` / `unknown` | no | a row that says loading is not established |

- **Identity is unchanged.** `grant_id` and `config_sha256` do not depend on the basis, so the same file is the same grant before and after. An inline marketplace hook's `source` is `<marketplace>#plugins.<name>`.
- **Enablement is read only where the repository proves it.** A `github`, `git`, `url` or `settings` marketplace source, an absolute, home-relative or escaping path, a plugin the marketplace does not list, and a value other than `true` leave the plugin's hooks at `execute`/`medium`. The `<marketplace>` in an `enabledPlugins` key matches the `extraKnownMarketplaces` key that registers the marketplace or the registered `marketplace.json`'s own `name`; neither is documented as the one Claude Code matches, so both are read, and the `name` alone never registers a marketplace. A `true` in either project settings file counts even when the other sets `false`, because a `false` in `.claude/settings.local.json` is one machine's opt-out. That file is usually uncommitted, but Claude Code reads it whenever it exists, so reading it errs toward showing the hook. User settings, installation state and workspace trust are never read.
- **The basis is read only from these exact pairs.** A plugin hook's `source` is a hook file, a manifest or a marketplace entry, never a settings layer, which separates it from a settings hook with the same pair. A hook-file grant with none of the plugin pairs was recorded without a basis and is not described as selected. `1.0.0` recorded every hook file as `execute`/`high`, the enabled-plugin pair, and no field can tell them apart without a schema change. The engine reads a basis only from the current side of a change, and a removal row, the only row built from a baseline's grant, names no basis. So nothing a `1.0.0` baseline holds is described as selected or enabled.
- **A saved baseline that recorded an unselected hook file as `execute`/`high`** stays comparable. Drift reports one `changed` grant for each of its events, with no expansion signal, so `--fail-on-drift` exits `20` once. Review the row, then move the old file aside (`git mv .agents-shipgate/host-grants.json .agents-shipgate/host-grants.v0.5.json`) and re-save the baseline: `--save-baseline` refuses to overwrite any baseline older than `0.6`, including every baseline `1.0.0` wrote. Nothing is hidden, and nothing is reported as a widening. Separately, #771 makes a `0.4` or `0.5` baseline holding a workflow grant incomparable; see [its migration note](#workflow-step-action-references-contract-v40-771). The one exception is #702's: a repository hook whose current reading binds a selected script names `baseline_hook_script_inputs_unavailable`, since that baseline never read the script's bytes; see [its migration note](#hook-script-dependencies-702).
- **Plugin manifests, marketplaces and the hook files they select are newly read.** A manifest or marketplace enters the inventory only when it declares `hooks`, and only that member is digested, so a version bump is not drift. Every repository that has one drifts once against a `1.0.0` baseline, because that manifest or marketplace is a new artifact and a new observed source. Two shapes:
  - **A hook file `1.0.0` never read** — one a plugin selects outside the Claude Code registry paths, such as `plugins/demo/hooks/hooks.json` — is also a new grant. It carries a `hook_added` expansion signal only where the project settings enable the plugin, because such a hook was loaded all along.
  - **A hook file `1.0.0` did read**, such as a `.claude/hooks/hooks.json` an enabled plugin selects, keeps `1.0.0`'s `execute`/`high` and the same `grant_id`. The grant does not change, so `--fail-on-drift` exits `20` reporting **0 typed grant change(s)**, with no rows and no expansion signal. The added artifact and observed source are in `artifact_changes` and `coverage_changes` in `audit --host --drift --json`; the Markdown summary counts typed grant changes only.

  In both shapes, read the `--json` payload, then move the old file aside (`git mv .agents-shipgate/host-grants.json .agents-shipgate/host-grants.v0.5.json`) and re-save the baseline from a checkout of the reviewed default branch. `--save-baseline` refuses to overwrite any baseline older than `0.6`, including every baseline `1.0.0` wrote, so re-saving over one exits `2` with `unsupported_baseline_schema` and leaves it unchanged. Re-saving from a branch under review acknowledges every grant that branch declares.
- **A hook file is no longer read as a settings file.** A `permissions`, `enabledPlugins` or `sandbox` key inside a hook file used to publish grants no host grants. It publishes none now, and a baseline holding one reports it removed.
- **New limits in `audit --host`, `diff` and `verify`.** These are blocking coverage limits:
  - a plugin manifest that cannot be parsed or is not an object;
  - a manifest `hooks` member of the wrong type;
  - a manifest reference that is not a `./` path inside the plugin;
  - a manifest reference to a file not named `hooks.json` or `<name>-hooks.json`;
  - a read limit of a hook file only a plugin selects.

  `diff` and `verify` name a parse or shape limit (`parse_failed`, `unsupported`) that both sides share on an unchanged file, and refuse any other. A read limit is never named as unchanged: an untouched plugin hook file over the read bound makes `diff` and `verify` incomparable even on a README-only change, as an oversize settings file already did in `1.0.0`. The same problems in a marketplace entry are named without blocking, and so is a `metadata.pluginRoot` that is not a `./` path inside the marketplace. So are a reference to a missing file, a reference into a directory the reader never walks (`node_modules`, `.venv`, …) and a selected file with no `hooks` object. A reference beneath a link that leaves the workspace gets only the blocking limit on that link.
- **`check` decides as `1.0.0` did for plugin references.** Its boundary result cannot name a limit, and it routes no plugin manifest, marketplace or plugin-selected hook file, so a plugin-reference limit never enters its input completeness. An untouched malformed plugin manifest no longer turns a README-only change into `require_review`. Its host comparison leaves out a plugin-reference limit both sides share on an untouched source, so an unrelated row stays in `rows` and `capability_rows`. A limit only one side carries, or one on a source the change touched, makes that comparison `incomparable` (`base_inventory_incomplete` or `head_inventory_incomplete`), with no rows. A head that breaks a plugin manifest therefore gives `allow` with `control_state: complete`, as `1.0.0` did, and an incomparable host comparison instead of a "removed" row built from the unread manifest. A head-broken `.claude/settings.json` still gives `require_review`: `check` routes that file. A changed `.claude/hooks/hooks.json` still routes to protected-surface review; only its rows change.

---

<a id="link-read-through-at-boundary-paths-contract-v39-700"></a>

## Migration Note: 1.0.0 — link read-through at boundary paths (contract v39, #700)

Host-grants inventory, baseline and drift schemas `0.5` add one optional member to an artifact:

```json
{
  "path": ".claude/skills/helper/SKILL.md",
  "resolved_through": [".agents/skills/helper/SKILL.md"]
}
```

- **When it appears.** On an artifact read through a symlink that resolves inside the repository, and nowhere else. Two kinds of link qualify:
  - a file link that a host adapter names, such as `CLAUDE.md`, `AGENTS.md` or `.mcp.json`;
  - a directory link at a location an adapter names by a fixed prefix, such as `.claude/skills` or `.cursor/skills`, or above an exact path.

  The artifact keeps the link's own path, because that is what the host reads. `resolved_through` lists each in-tree path the resolution landed on, ending at the file read.
- **Bound to the read.** Each link's text, and each component's kind, comes from the same identity-bound read session. So a link retargeted, or a target swapped, before the read finishes fails the snapshot. A comparison's base tree materializes the target's bytes, so both sides read the same file.
- **Still a coverage limit.** Each of these stays `unreadable`, and the comparison refuses as before:
  - an absolute, escaping or dangling target;
  - a link as an intermediate component;
  - a chain longer than eight hops;
  - a linked directory that contains a link, points into its own ancestor, or sits under a skipped directory such as `node_modules` or `.venv`;
  - a directory link that could only hide a `**/` match.
- **Change detection.** Retargeting a linked boundary path changes `resolved_through`, so drift reports an artifact change. A change to the target's content is compared under the link's path.

**Compatibility.**
- **A `0.4` baseline** is still loaded and compared. A `0.4` inventory refused every boundary link, and an incomplete inventory cannot be saved, so no `0.4` baseline holds an artifact that `0.5` would describe differently.
- **Validators pinned to the `0.4` schemas** reject a `0.5` inventory, baseline or drift payload. The `0.4` schema files stay published.
- **`minimum_control_contract_version`** stays `21`.

<a id="host-capability-rows-in-the-control-envelope-contract-v38-662"></a>

## Migration Note: 1.0.0 — host capability rows in the control envelope (contract v38, #662)

`shipgate.agent_control/v1` gains one optional member:

```json
"capability_rows": {
  "comparison_status": "comparable",
  "incomparable_reasons": [],
  "rows": [
    {
      "subject": "claude-code .claude/settings.json",
      "before": "—",
      "after": "Bash(*)",
      "direction": "added",
      "severity": "critical",
      "why": "matches any command of this kind, without a prompt",
      "expands": true
    }
  ],
  "omitted_rows": 0,
  "unchanged_limit_count": 0
}
```

- **Source.** The block copies the host comparison the producer already published. For `check` that is `rows`, `comparison_status` and `incomparable_reasons` on `agent-boundary-json`. For `verify --format control` and `agent control` it is `host_comparison` in `verifier.json`. When no comparison ran, the member is omitted rather than set to `null`.
- **Cap.** At most five rows are included. Rows with `expands: true` come first, then the rest, each group in the producer's order. `omitted_rows` counts the rows that were cut. Whenever it is non-zero, `rows` holds exactly five. `why` is capped at 400 UTF-8 bytes like the envelope's other prose. `subject`, `before` and `after` are never abridged.
- **Status.**
  - An `incomparable` block copies its reasons and carries no rows, with both counts at `0`.
  - A `comparable` block carries no reasons.
  - Empty `rows` on a `comparable` block means "no row in the covered comparison", not "safe".
  - `unchanged_limit_count` counts unchanged partial surfaces the comparison did not read (#721); `verifier.json` names them.
- **Authority.** None. `control_state`, `permissions`, `next_action` and `human_review` are the same with or without the block.

**Compatibility.** The envelope is a closed object, and its published schema was pinned by hash. Contract v38 widens it in place under the same identifier rather than publishing a `v2`; the owner chose this so a consumer keeps one envelope identifier. The effects are:

- A reader that validates envelopes against the v37 `docs/agent-control-schema.v1.json` rejects any envelope carrying `capability_rows`. That happens only when a host comparison ran, and the reader fails closed. Re-fetch the schema.
- Readers that parse without validating, or that ignore unknown members, are unaffected.
- An envelope with no host comparison is byte-identical to v37.
- `minimum_control_contract_version` stays `21`, because the `AgentControl` union is unchanged, as it was for v23–v25.

<a id="unchanged-comparison-limits-contract-v37-721"></a>

## Migration Note: 1.0.0 — unchanged comparison limits (contract v37, #721)

Verifier schema `0.19` adds `host_comparison.unchanged_limits`, a list of
`{host, limit, source, detail}`. `limit` is `unsupported`, `parse_failed` or
`experimental_coverage`. It is non-empty only on a `comparable` comparison, and
an `incomparable` one names none.

A comparison used to refuse whenever either inventory was partial or
experimental, even when the surface that made it so was untouched. A limit is
now named instead of refusing when all three hold:

- it is present with the same kind, host and source on both sides;
- it is a per-source `unsupported` or `parse_failed` issue, or experimental host
  coverage;
- its source is byte-identical at base and head, by Git object ID for a commit
  and by unfiltered hash for a working tree.

Anything else still refuses, including an `unreadable` source. An unchanged
symlink whose in-tree target changed must not read as unchanged (#700).

`shipgate diff --json` moves to capability diff `0.2` with the same
`unchanged_limits` list. Its incomparable reason for an incomplete head is now
`head_inventory_incomplete`, matching `verify`.

`check --format agent-boundary-json` is unchanged:
`shipgate.agent_boundary_result/v3` has no field for a limit. Where `diff` and
`verify` would compare past one, `check` reports
`incomparable` / `unchanged_limits_not_representable`.

A `0.18` verifier artifact reads as `0.19` with no limits, which is what that
build knew. One that claims `unchanged_limits` is refused. The published `0.18`
schema stays frozen. `audit --host --save-baseline` still refuses an incomplete
inventory.

<a id="mcp-url-capability-digest-723"></a>

## Migration Note: 1.0.0 — MCP URL capability digest (#723)

A URL-based MCP server's query parameters now enter its `config_sha256`, and
its file's `redacted_sha256`. A change carried in the query now produces a row:
removing `read_only=true`, adding `features=`, or pointing at a different
project. Before this change only the redacted URL was hashed, so none of these
was visible.

The URL path stays out of the digest. A webhook-style path is itself a secret,
and rotating one must stay quiet, so a capability carried only in the path
(`/read` → `/admin`) is still not seen.

Published fields are unchanged. `endpoint` still replaces the path with
`<redacted-path>` and drops the query, and nothing in the inventory, baseline
or rows carries a path, query or secret. A secret-named query parameter
contributes its name to the digest, never its value, and `env` and `headers`
contribute nothing. A server with no URL query keeps its earlier digest.

A host-grants baseline saved by an earlier build reports each URL server that
has a query as `changed` once, because its digest now covers more.
Review that row, then re-save the baseline. No schema version moves: the
digest's inputs changed, not the inventory's shape.

<a id="manifest-free-host-review-contract-v35-684"></a>

## Migration Note: 1.0.0 — manifest-free host review (contract v35, #684)

Verifier schema `0.18` adds `host_comparison`: advisory rows from the existing
host inventory comparator, the compared commits and captured workspace identity,
inventory digests, source paths, and explicit comparison health. It never supplies
an application `release_decision`, a successful release receipt, or merge authority.
A missing or malformed manifest does not become an invented policy: existing
manifest routes remain governed by the verifier, and explicit strict/application
policy inputs retain their existing failure behavior when no manifest exists.
The published `0.17` schema remains frozen; reading an older verifier does not
invent host evidence.

Boundary result `shipgate.agent_boundary_result/v3` adds `rows`,
`comparison_status`, `incomparable_reasons`, and `comparison_scope`. Existing
local boundary policy decisions remain authoritative. Supplied diffs compare
only their changed host files; unresolved content is incomparable, not an empty
successful comparison. `check` continues to hide permission arguments, including
in its new rows; use the named source file for the exact rule. The older v2
schema and deprecated Codex v2 projection remain frozen.

Interactive `check` now defaults to text; detected agent mode defaults to the
current boundary JSON. Automation should always select `--format
agent-boundary-json` or `--format agent-control-json` explicitly. These existing
explicit formats are retained, and `--format text` is available in either mode.

<a id="workflow-capability-comparison-contract-v34-685"></a>

## Migration Note: 1.0.0 — workflow capability comparison (contract v34, #685)

Host inventory, baseline and drift advance from `0.3` to `0.4`. Workflow
grants now carry per-job `permission_contexts`, `effective_write_scopes` and
`reusable_calls` (job, target
and `secrets_inherit`). Their fingerprint describes this static permission
projection; the separate artifact digest still records workflow content.
Editing a script therefore remains artifact drift without becoming a
permission-change row. Effective writes respect explicit job overrides,
including `{}`; removing an override can reveal inherited write access or
restore unknown repository defaults. Equivalent inherited and explicit grants
are quiet, and overridden workflow defaults do not become job authority.

New inherited-secret recipients are named in capability rows, including a
changed reusable target/ref. This is a declaration that the caller forwards
its available secrets, not proof of the callee's actions or access to every
organization secret. Named secret mappings, environment approvals, dynamic
expressions and transitive callee behavior are outside this comparison.
See [GitHub's reusable workflow contract](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations).

The `0.1`–`0.3` readers and schemas remain unchanged. A legacy baseline is
readable but deliberately incomparable: it did not record reusable recipients
and cannot prove their absence. Preserve the old evidence and explicitly
review a replacement baseline. Git-backed `diff` scans both refs with the
current reader and needs no saved-baseline migration. Runtime contract v34
advertises the new versions; the operational control contract stays unchanged.

<a id="qualification-coverage-diagnostics-v6-520"></a>

## Migration Note: 1.0.0 — qualification coverage diagnostics (v6, #520)

`EvidenceGap.recovery` is optional explanatory metadata (#561) on the existing
open gap object. `kind` distinguishes `input_unavailable`, `reader_limitation`
and `unresolved`; `reason` records the loader's typed evidence. Current SDK
coverage and its limits are documented in [source recovery evidence](docs/qualification-coverage.md#source-recovery-evidence).
An absent field remains absent when older rows are read. Report v0.43,
packet v0.18, verifier v0.16 and qualification v6 retain their versions;
decision-bearing action kinds, declaration authorship and control permissions
are unchanged. This classification never supplies missing evidence or makes an
actual IE count as a successful qualification outcome.

`shipgate.safety_qualification` advances v5 → v6 to add `coverage_misses[]`
and `intervals[].applicability` to the existing result. Both are required on
v6; the reader checks their counts, cases and applicability against recorded
outcomes and policy. All six legacy metric values and `passed` booleans retain
their meaning. Expected-IE is explicitly `not_applicable` only when its
denominator and policy floor are both zero; it is not a coverage success.
Actual IE still loses the applicable exact-outcome score.

V5 remains readable and retains its envelope on round-trip. Existing v1/v2/v4
beta/test artifacts normalize to v5 as before; they cannot name `pre_1_0`.
Old artifacts omit the new fields, which means unrecorded rather than zero.
The typed reader rejects new fields mislabeled as an older closed grammar.
V3 remains unsupported. Corpus/receipt-index v4, report v0.43, policy labels,
thresholds and release permissions are unchanged. See
[qualification coverage](docs/qualification-coverage.md) for denominators,
unscored cases and the limits of named gap evidence.

<a id="migration-note-unreleased-report-1-0-freeze"></a>

## Migration Note: 1.0.0 — the report contract is frozen at 1.0

Runtime contract `33 → 34`; `report_schema_version` moves **`0.43` → `1.0`**;
the minimum control contract stays at `21`. Packet `0.18`, verifier `0.17`,
receipt, capability-lock, attestation, preflight and host-grants schemas keep
their versions: renumbering every schema would be work without compatibility.

**The shape did not change.** `docs/report-schema.v1.0.json` and
`docs/report-schema.v0.43.json` are byte-identical apart from `$id`, `title`
and the `report_schema_version` constant. A consumer written against `0.43`
needs no change. `0.43` is the last pre-freeze version and stays published as a
frozen reference.

**What changed is the promise.** `1.x` is additive-only; a change that cannot
be expressed additively needs `2.0`; a deprecation cycle counts shipped
releases, not time on `main`; every published schema URL keeps its bytes. The
stable/provisional inventory of report fields, CLI, exit codes, Action and
control surfaces is in
[`docs/report-1-0-contract.md`](docs/report-1-0-contract.md), checked against
the runtime by `tests/test_report_1_0_contract.py`.

**Pre-freeze reports are no longer engine input.** `scan --diff-from`,
`apply-patches`, `explain-finding`, `findings`, `scenario suggest` and `evidence-packet` refuse a `0.x`
report by name, with a stable `reason_code` and a regeneration route, instead
of validating it against a model whose defaults would stand in for blocks it
never recorded. Projection readers (`explain-finding`, `findings`,
`scenario suggest`, and `evidence-packet`) accept newer `1.x` minors under the
additive promise. Comparison (`scan --diff-from`) and mutation
(`apply-patches`) refuse newer minors with an upgrade route: this build cannot
compare or apply evidence recorded under a contract it does not have.
Nothing is converted, and no artifact gains current authority by conversion or
by a restamped digest. Every superseded schema stays published, so archived
reports remain validatable.

**Qualification.** The production `beta` policy's
`required_report_schema_version` moves to `1.0`, equal to what the engine
emits. Issuance of the `pre_1_0` tier is retired: the runner will not produce
one, and `--policy-tier pre-1.0` is refused by name. The `pre_1_0` policy
itself, its thresholds and every reader of it remain, and it deliberately keeps
its historical `0.43` pin so an artifact already scored against it is still
named correctly rather than demoted to the unnamed `test` tier. No scoring
floor moved; no old evidence is re-read as `beta` qualification.

The freeze is conditional. A breaking change restarts it and invalidates every
qualification receipt collected against `1.0`.

---

<a id="migration-note-unreleased-human-review-decision"></a>

## Migration Note: 1.0.0 — external review decisions stay separate from the gate

Runtime contract `30 → 31`; the minimum control contract stays at 21.
The standalone `shipgate.human_review_decision/v1` and
`shipgate.human_review_evaluation/v1` schemas describe an externally signed
decision and its read-only applicability evaluation. They are core integration
surfaces, not new CLI outputs. Existing durable schema bytes, artifact paths,
the action union and release/control authority remain unchanged.

The evaluator reconstructs the current request from validated evidence,
requires external host key trust and trusted reviewer eligibility, and keeps
accepted/rejected/disputed outcomes separate. It writes no file. A returned
`applicable` result is neither persistence nor permission; the integration must
retain it and the signed decision separately and re-evaluate before use.
See [the decision contract](docs/human-review-decision.md) for the independent
signature domain, trust boundary and static-artifact guarantee.

<a id="migration-note-unreleased-human-review-request"></a>

## Migration Note: 1.0.0 — a review question gets a checkable postcondition

Runtime contract `29 → 30`; `minimum_control_contract_version` stays at 21.
The new standalone `shipgate.human_review_request/v1` artifact binds one
complete-evidence documentation-quality question to the existing verification
identity and full review scope. It does not change `HumanControlAction.expects`,
the shared action union, or any existing durable schema. The verifier's
extensible artifact map and terminal receipt bind the new optional file.

See [the request contract](docs/human-review-request.md) for the seven-surface
compatibility matrix, actor eligibility, accepted/rejected/disputed meanings,
and exact static-artifact boundary. A request grants no authority; until an
external authenticated decision is evaluated, existing human-owned control
remains in force. Existing signed push authorization remains push-only.


<a id="migration-note-unreleased-declaration-review"></a>

## Migration Note: 1.0.0 — changed declarations become reviewer evidence

`contract_version` moves **28 → 29**, `report_schema_version` moves
**0.42 → 0.43**, packet schema moves **0.17 → 0.18**, verifier schema moves
**0.15 → 0.16**. Those artifact bumps carry the declaration-review projection.
Runtime v28
already identifies the capability-delta contract, so this release does not
reuse it for a second public surface. `minimum_control_contract_version` stays
at `21`: `AgentControl` and `shipgate.agent_control/v1` are byte-identical.

**Base-vs-head action declaration changes are explicit reviewer evidence.**
`release_decision.evidence_coverage.semantic_coverage.declaration_review`
classifies added, removed, and semantically modified declaration rows as
`evidence_consistent`, `unverified`, or `acknowledged_override`. A removed row
is always unverified. Missing or conflicting action identity, unresolved or
ambiguous selectors, semantic evidence gaps, and comparison failure cannot
earn `evidence_consistent`.

The same bounded projection feeds report Markdown, packet JSON/Markdown/HTML,
the PR comment, annotations, and the GitHub step summary. Machine consumers
must branch on `enabled`, `base_comparison_requested`,
`base_comparison_available`, `changed_count`, `summary`, and the typed row
fields; they must not infer “no declaration change” from an unavailable
comparison. A requested comparison that cannot run is rendered explicitly.

The schemas are additive. Older report, packet, and verifier documents remain
frozen and readable under their original identifiers. Declaration review is a
reviewer projection, not a second gate: `release_decision.decision` remains the
only release decision signal.

---

<a id="migration-note-unreleased-capability-delta-attestation"></a>

## Migration Note: 1.0.0 — the capability delta becomes a published attestation

`contract_version` moves **27 → 28**. `minimum_control_contract_version` stays
at `21`, `report_schema_version` is unchanged, and no already-published schema
document changes: both the `AgentControl` union and `shipgate.agent_control/v1`
are byte-identical to v27. What moves is that a new artifact exists and the
contract advertises it.

**`verify` writes `agents-shipgate-reports/capability-delta-attestation.json`.**
It is an [in-toto](https://github.com/in-toto/attestation) Statement whose
`predicateType` is
`https://threemoonslab.com/agents-shipgate/capability-delta/v1` and whose
`predicate.delta` is the frozen `shipgate.capability_payload/v1` **delta view**,
unchanged. Full specification:
[`docs/capability-delta-attestation.md`](docs/capability-delta-attestation.md);
frozen schema:
[`docs/capability-delta-attestation-schema.v1.json`](docs/capability-delta-attestation-schema.v1.json).

**Nothing gates on it.** The attestation carries no verdict, no severity and no
per-subject release impact, by design: publishing an impact in an interchange
format invites a consumer to gate on it, which is a second verdict by another
name. `release_decision.decision` remains the only release gate, and no exit
code, verdict, finding, or check id changes.

**Six additive fields on the runtime contract**, published on both
`agents-shipgate contract --json` and `.well-known/agents-shipgate.json`:
`capability_payload_schema_version`, `capability_payload_schema_path`,
`capability_delta_attestation_schema_version`,
`capability_delta_attestation_schema_path`,
`capability_delta_predicate_type`, and
`capability_delta_attestation_artifact`. `external_integration_surfaces[]` gains
`capability_payload` and `capability_delta_attestation`, and `artifacts{}` gains
`capability_delta_attestation`. `shipgate.capability_payload/v1` itself was
frozen in the previous cycle and deliberately left unregistered while nothing
emitted it; registering a schema no artifact carries would have been a contract
bump with nothing behind it, so both halves land here.

**Two things a consumer must branch on, not probe for.**

- **The artifact is absent for a worktree run.** It attests a committed tree,
  and a `verify` invoked without `--head` evaluates a worktree snapshot whose
  bytes are in no tree object. Such a run writes no attestation and appends a
  note to `verifier.base_notes[]` saying why. The GitHub Action always passes an
  explicit `--head`, so CI runs are unaffected. Absence is not "the delta was
  empty".
- **`predicate.verification.status` is `bound` or `unbound`.** Only `bound`
  carries `input_set_id` and `subject_id`, and the schema refuses every other
  combination. A consumer that requires the chain into
  `verification-receipt.json` checks the status. `verify` always emits `bound`.

**`shipgate.capability_delta_attestation/v1` is closed, like its payload.**
Every object forbids extra properties and every vocabulary is a closed enum, so
there is no compatible in-place widening: any addition, removal, or change of
meaning is `…/capability-delta/v2`, published beside `v1`, with `v1` remaining
readable for at least one minor cycle. This is deliberately the opposite promise
from `report.json`, which is open by construction and additive within a version.

**Verifying one requires nothing of ours.**
[`tools/verify-capability-delta.py`](tools/verify-capability-delta.py) is
stdlib-only and applies every published rule; the rule ids it reports are listed
on the spec page. It enforces the closed v1 vocabularies itself rather than
deferring to a JSON Schema library, so the default command rejects
out-of-contract content without one.

The statement is emitted **unsigned** in `v1`: a passing run establishes
self-consistency and that the subject is the state the delta describes, not
authorship. Wrap the bytes in a DSSE envelope, or trust the transport.

Two things a consumer must not confuse. `verification.status: "bound"` is the
producer's claim; `--receipt <path>` is the check, joining the identities and
the artifact-manifest digest against a receipt you supply.
`--require-receipt-binding` refuses an `unbound` statement and nothing more.

---

<a id="migration-note-unreleased-verifier-explanations"></a>

## Migration Note: 1.0.0 — verifier explanations name the cause that acted

That projection-only change moved no schema or runtime-contract version. It
landed against the v0.42 report schema with the typed `unattested_surface` gap
and optional `EvidenceGap.policy_id`; consumers must continue to branch on
typed fields rather than matching prose.

- Every completed blocked verifier run now routes its plain headline through
  the same deterministic blocker picker already used by the adoption and
  self-approval branches. `verifier.headline`, `control.reason`, and
  `control.next_action.why` therefore append `Most severe: <title>.` even when
  the diff introduces no manifest and touches no trust root. The picker is
  unchanged: severity, then check id, then title. Runs with no blocker are
  byte-identical on this clause.
- A genuinely incomplete enumeration remains `incomplete_surface`. A
  lower-confidence extraction without an enumeration defect is now the distinct
  `unattested_surface` gap; only an explicit adapter fact of
  `surface: enumerated` earns the positive “enumerated surface” explanation.
  Its remedy asks for reviewed attestation rather than asking the adapter to
  enumerate tools it already found.
- Policy-evidence gap prose no longer prefixes `why` with an engine-owned
  `builtin-*` policy id. Public `SHIP-*` and organization-defined check ids
  remain as stable labels. `mixed_policy_evidence` names the authoritative and
  heuristic evidence in tension and the reviewed action that closes the gap;
  exact identity remains in optional `EvidenceGap.policy_id`, including an
  engine-owned id; the `builtin-*` prohibition applies to adopter prose, not
  structured identity. Machine consumers keep using the structured gap kind,
  subject, policy id, source, and target path.
- Blocker titles are budgeted by UTF-8 bytes before the plain headline is
  composed. The generated verdict and cause clause stay whole; lower-priority
  context is retained only as complete sentences when it fits in the 400-byte
  control-envelope prose budget.

<a id="migration-note-unreleased-embedded-trigger-routing"></a>

## Migration Note: 1.0.0 — embedded trigger advice is consumed by verifier control

No schema or runtime-contract version moves, and standalone
`agents-shipgate trigger --json` output is unchanged. When the same trigger
evaluation is embedded in `verifier.json`, `verify-run.json`, or preview
output, `trigger.next_action.kind` preserves the evaluated state (`command`,
`input_required`, `stop`, or `none`) while its command is cleared and the row
carries `authoritative: false` and
`authoritative_path: "control.next_action"`. Commands on embedded
`trigger.matched_rules[]` are cleared as well. Its explanation says the
verifier already consumed the trigger route.

This prevents `verify --preview --json` from publishing a self-referential
preview command above the initialize/verify command that actually governs the
run. Embedded `trigger` remains relevance evidence; `control.next_action` and
`control.allowed_next_commands` remain the only operational route. Consumers
that used embedded `trigger.next_action.command` must switch to
`control.next_action.command`. Consumers of the standalone trigger command do
not change.

---

<a id="migration-note-unreleased-pre-1-0-evidence-bar"></a>

## Migration Note: 1.0.0 — the pre-1.0 release evidence bar

`shipgate.safety_qualification` advances **v4 → v5**. The corpus
(`shipgate.safety_corpus/v4`) and receipt-index
(`shipgate.safety_receipt_index/v4`) envelopes **do not move**: their grammar is
unchanged, and these versions track grammar rather than release batches. No
`contract_version`, `report_schema_version`, or published adopter-facing schema
document changes.

Two grammar changes force the bump. `qualification_tier` gains `pre_1_0`
alongside `beta` and `test`, and the result now carries a cross-field
invariant: `production_qualified` is true exactly when a `qualified` artifact
claims the `beta` tier. A v4 reader admits neither, so a genuine `pre_1_0`
artifact must not claim to be v4.

**Reader behaviour.** The v5 reader accepts `shipgate.safety_qualification/v1`,
`/v2` and `/v4` **only when the payload uses the vocabulary that envelope can
express** — that is, `qualification_tier` of `beta` or `test`. Such a payload is
read as v5, because it is a v5 payload with identical meaning. A payload
carrying `pre_1_0` under a legacy envelope is *rejected*, not upgraded: an
unconditional upgrade would recreate the v4/`pre_1_0` combination this bump
exists to eliminate, leaving an old v4 reader able to receive an artifact it
cannot parse. Both release gates enforce the pairing — the standard-library
sealer on raw JSON, since it never parses the envelope otherwise. Nothing emits
v4 any more, and v3 is still not read, as before.

**What this is for.** `0.x` tags are now governed by a named 38-case `pre_1_0`
policy, decided under
[#341](https://github.com/ThreeMoonsLab/agents-shipgate/issues/341) and recorded
in [`docs/release-evidence-policy-decision.md`](docs/release-evidence-policy-decision.md).
It reduces evidence *coverage* only: the zero-unsafe-auto-pass rule, per-case
receipts, the holdout fraction, the κ floor and `static_only` are unchanged, and
every exact-match floor is the production rate rounded up. `1.0` and later still
require the 80-case `beta` artifact, and there is no promotion shortcut.
<a id="migration-note-unreleased-setup-error-envelope"></a>

## Migration Note: 1.0.0 — no corpus case targets `insufficient_evidence`

**No schema version moves.** `shipgate.safety_qualification` stays at v5, the
corpus and receipt-index envelopes are unchanged, and no field is added,
renamed, or removed. `insufficient_evidence` remains in
`ReleaseDecisionStatus`, the verifier still emits it, and
`minimum_insufficient_evidence_exact` remains a required field of the
`requirements` block.

**What changes is the contents of the two named policies.** No stratum targets
`insufficient_evidence` any more, so both tiers lose seven cells: `beta` goes
28 cells / 100 cases → 21 / 80, and `pre_1_0` 28 / 56 → 21 / 38. Four
`pre_1_0` `blocked` cells hold one case rather than two, because no second real
case exists for them. The floors that count those cases follow:
`minimum_insufficient_evidence_exact` becomes `0` in both tiers,
`minimum_blocked_exact` becomes `10` for `pre_1_0`, and
`minimum_qualified_origins` becomes `32` / `16` — the same 40% share of a
smaller corpus, not a smaller share.

**No rate moved**, which is the property to check if you are reading this to
find out whether the bar got easier. Every exact-match floor is still
production's rate applied to the population it governs, rounded up, and
`test_the_pre_1_0_policy_is_never_laxer_than_production_per_rate` fails if a
floor is one case laxer than that.

**Who is affected.** Nobody consuming a published artifact: none exists yet at
either tier. A qualification artifact built against the previous shape is
rejected by both release gates — with `case profile/outcome strata do not match
the <tier> policy` and a case-count error — and must be rebuilt. The reasoning
is recorded in
[`docs/release-evidence-policy-decision.md`](docs/release-evidence-policy-decision.md)
§ Amendment 3, under
[#520](https://github.com/ThreeMoonsLab/agents-shipgate/issues/520).

## Migration Note: 1.0.0 — the setup control envelope reaches both streams

`contract_version` moves **26 → 27**. `minimum_control_contract_version` stays
at `21`, `report_schema_version` is unchanged, and no published schema document
changes: both the `AgentControl` union and `shipgate.agent_control/v1` are
byte-identical to v26. What moves is where an already-published object appears.

**Every agent-mode error line from `detect`, `init`, and `doctor` now carries
`control`.** v24 gave those commands the envelope on their `--json` payload and
left the error stream out; `doctor`'s failure routes picked it up during that
rollout, and `detect`'s and five of `init`'s did not. So whether a caller
that routes on `control` could route at all depended on which setup command had
failed and on which of its failures — and the run that most needs a route is
the one that printed no payload to carry it. The `next_action` and
`next_actions[]` **fields** are unchanged on those lines, and are derived from
the same selected route as `control.next_action`; two of their command *values*
move, and both are listed under "Routing behaviour" below.

**What a consumer may rely on across every setup error line**, enforced by the
published schema and not only by the producer: `decision_source: "setup"`, a
`decision` from `setup_complete | setup_incomplete | setup_not_applicable`,
every field of `permissions` false, and `control_state` never `complete`.
Setup authorizes nothing, on either stream.

**`execution` is not a stream marker, and must not be read as one.** The
`error` field is what says a line is an error. `execution` answers a different
question — whether the command reached an answer about the workspace — and both
values occur on error lines:

| `execution` | When | Examples |
| ----------- | ---- | -------- |
| `"failed"` | The command could not reach an answer. | An unparseable `--control-pack` or `--agent-instructions` value, discovery that could not be bounded, a manifest that could not be opened or decoded, a generated manifest that failed validation. |
| `"succeeded"`, with a non-zero `exit_code` | The command reached an answer and that answer is a refusal it can route past. | `config_already_exists` (`init --write` declining to overwrite), and the unresolved-scope `config_error`. |

Do not infer authority from either value: the row above that says `"succeeded"`
still carries `permissions` all false, because it is a setup envelope.

**Two error lines still carry no `control`, by design.** The shared
`--workspace` refusal (`config_error`, exit 2, emitted by every command that
takes a `--workspace`) fires because that workspace does not exist, so there is no setup
subject for `input_id` to address; and `environment_error` is emitted before
Agents Shipgate is running and carries `environment` instead. `scan`, `verify`,
and `check` error lines are also unchanged: the first two answer through their
control pointer, and `check` — which publishes no pointer — through
`--format agent-control-json`.

**Routing behaviour: three changes, none of them additive.**

**1.** `init --write` over
a manifest that already exists published `next_action.kind: "edit"` on
`shipgate.yaml` with `expects: "The manifest reflects the desired tool sources,
agent declared_purpose, and policies"`. That postcondition was already
satisfied whenever the route was reached: a manifest that does *not* load is
claimed by the repair route above it. On this contract `next_action` **is** the
step, so the route could not change the answer — an envelope-only caller opened
the file, found nothing to change, re-ran, and received the identical action.
It is now `next_action.kind: "command"` naming the `doctor` invocation for the
manifest on disk, which reports what that manifest still owes. Exit code 2 and
the "already exists — edit it directly or remove it before re-running init
--write" sentence are unchanged; a consumer that branched on
`next_action.kind == "edit"` here now sees `"command"` — **except** when this
invocation asked for a manifest configuration the existing manifest does not
carry. `init --write --control-pack <id>` over a manifest selecting a different
pack routes to a reconciliation naming `policies.control_pack` and the exact
value, because both onward routes would otherwise advance under the pack that
is *there* and the request would be lost without anything saying so. The same
reconciliation is published for a scoped **candidate** project whose manifest
selects a different pack, where the candidate's `doctor` route had the same
effect.

"Asked for" is read from the argument parser rather than inferred by comparing
against the default. An explicit `--control-pack default` over a
`financial-strict` manifest is a request — and the only one that can *only*
weaken — so a default-comparison could not see it.

**The owner of that route is the direction, not the caller.** A governed coding
agent writes its own argv, so command-line arguments are not authenticated
human provenance for loosening a gate. A transition that keeps at least every
obligation the manifest has today is `agent_action_required` with a typed
`edit`. One that drops any obligation, or that names a pack this build cannot
resolve, is `human_review_required` with no command and names what it would
remove. The comparison is `weakened_pack_obligations`, shared with the
`control_pack_weakened` check rather than restated.

**2.** Every recovery command `init` publishes now repeats the **whole**
invocation with only the invalid value corrected. They were built from the
smaller flag list that a rerun in a *different* workspace may repeat, so
`init --write --minimal --control-pack <bad>` emitted a recovery without
`--minimal` — following it wrote an auto-detected manifest instead of the legacy
template that was asked for. `--minimal`, `--allow-unresolved-scope`,
`--agent-instructions-kit`, and a non-default `--max-python-files` now ride
along. Command *values* change; no field is added or removed.

**3.** The `internal_error` route for a generated manifest that fails validation
named a bare `agents-shipgate init --minimal`. It now names the same invocation
with `--minimal` added — the workspace, `--write`, and `--json` are carried
through, so following it writes the fallback template where the caller asked
for it rather than in the process directory. This is a `next_action` /
`next_actions[0].command` value change on a route that is now also
`control.next_action.command`.

---

<a id="migration-note-unreleased-adopter-vocabulary"></a>

## Migration Note: 1.0.0 — adopter-facing output stops naming internal fields

No version moves: `contract_version`, `report_schema_version`,
`minimum_control_contract_version`, and every published schema document are
unchanged. No field is removed or retyped and no error kind is added. What
changes is the *wording* of strings a person is expected to read and act on,
three published field values, one additive field on the agent-mode error
envelope, and one narrowed manifest value — each detailed below.

**The rule.** Internal identity vocabulary — `source_type`, `source_id`,
`native_locator`, observation ids, fingerprints, and derived `tool_v…` /
`agent_v…` identifiers — may appear as evidence in machine-read artifacts. It
may not appear in anything whose purpose is to tell a person what to do next:
console output, the agent-mode `next_action` / `next_actions[]` / `message`,
`agent-handoff.json` prose, `fix_task.instructions[]`, and PR comment text.
`report.json` evidence blocks, `tool_catalog`, `identity_assessment`, and the
verification artifacts are unchanged — they are the identity model and are
supposed to be precise. `tests/test_adopter_vocabulary.py` enforces the rule.

**Messages that changed.** All are prose; none is a documented identifier.

| Where | Before | After |
|---|---|---|
| `input_parse_error`, one artifact read twice for a source | `Duplicate tool observation identity: source_type='google_adk_function', source_id='google_adk:agent.py', native_locator='agent.py#map_account'` | `'agent.py' was read twice as one tool source, so the tool 'map_account' arrived twice. Remove the repeated shipgate.yaml entry naming 'agent.py', then re-run the scan.` |
| `input_parse_error`, one artifact defining a tool twice | *(the same message — the two causes were indistinguishable)* | `'tools.json' defines the tool 'pay' more than once, so one tool source produced it twice. Remove the duplicate definition from 'tools.json', then re-run the scan.` |
| source warning, one tool in several bindings | `Tool observation obs_v1_3f9a1c2b… appears in multiple bindings: b1, b2` | `Tool 'process_order' from 'agent.py' is claimed by more than one tool_identity.bindings entry: 'b1', 'b2'. …` |
| source warning, binding member that resolves to the wrong count | `member source_id='orders_b', tool='process_order' matched 0 observations` | `… matched 0 tools in that source, not exactly one — correct the member at shipgate.yaml#tool_identity.bindings so it names one tool` |
| `SHIP-DIAG-UNKNOWN-ADAPTER-SOURCE-TYPE` title | `Unknown adapter source_type 'acme' …` | `No adapter handles tool_sources[].type 'acme' in shipgate.yaml …` |
| `incomplete_tool_identity` gap `accepted_values` | `["unique_source_id", "stable_native_locator"]` | `["unique_source_id", "stable_source_path"]` |

**One gap subject changes value.** A binding gap whose issue names no tool
falls back to the agent, and the fallback was the derived agent id. It is now
the same kind of label a tool subject already is:

| Report | `evidence_gaps[].subject` before | after |
|---|---|---|
| `samples/conductor_agent` | `agent_v1:7205d836e4b3fee257d90695` | `durable_order_agent [conductor_workflows]` |
| `samples/support_refund_agent` | `agent_v1:7cb237a00d64b7400f4adc3b` | `refund_agent [openai_sdk_static]` |

`release_decision.reason`, `agent_summary.first_recommended_action.why`, the
CLI `Improve evidence:` line, and the GitHub step summary all print that
subject, so they change with it. **A consumer that joined on
`evidence_gaps[].subject` for these rows should read the agent id from
`binding_surface_facts.agents[].agent_id` instead** — `subject` is documented
as a display label, and this was the last kind of id still in it. The
report's conservation invariant now refuses *any* derived id in a gap subject,
matched by shape, so neither kind can return.

**One field is added.** The agent-mode `input_parse_error` envelope may carry
`details`, an object holding the diagnostic identifiers that left the message —
for the duplicate-tool failure: `failure`, `cause`, `source_type`, `source_id`,
`native_locator`, `tool_name`, `source_file`, and `manifest_path`; plus
`manifest_placeholders` (the manifest fields still holding `CHANGE_ME`, which
is what the placeholder recovery now routes on instead of searching the failure
text) and `evaluated_ref` / `manifest_in_ref` for a failure evaluated against a
ref. It is absent when a failure carries no such payload, and it is never
required to act on the error. Route on `details.failure` and `details.cause`
rather than on message text; `docs/errors.json` documents them.

`details.manifest_path` is the manifest the run actually read. It matters
because the emitted `edit` action names it: a `scan --workspace <repo>` that
discovers a sole nested `services/billing/shipgate.yaml`, or a `verify` with no
`--config`, previously published `path: "shipgate.yaml"` — a different file in
the caller's working directory. A consumer reconstructing the manifest from the
invocation should read this field instead.

**Two published values move.** The `incomplete_tool_identity` gap's
`next_action.path` is now `shipgate.yaml#tool_sources`, matching the repair its
`expects` and `accepted_values` describe; it was `shipgate.yaml#tool_identity`,
which sent an agent routing on `path` to a different section than the sentence
beside it. And the gap kinds where a *reference* failed to resolve —
`unresolved_agent_binding`, `unresolved_bound_tool`, `incomplete_handoff_graph`
— are now subjected by their `source_pointer` rather than by the agent that
made the reference, which is the healthy one: a handoff to a missing worker
was subjected `root [sdk]` and carried that name into the verdict and the fix
task.

**`next_actions[].path` is the one field a caller may open verbatim, and it
now always is.** An `edit` action names the manifest the run actually read:
`--workspace` discovery can select a nested `services/billing/shipgate.yaml`,
`verify` and `verification prepare` default `--config`, and an archived
`verify --base/--head` reads a temporary tree that is deleted before the error
is handled. The `CHANGE_ME` placeholder recovery, whose `path` was previously
the literal string `shipgate.yaml`, is included.

Two consequences follow from that rule rather than from any single fix.
A **declared artifact** is never published as a `path` at all — it has no one
base (the manifest's for most sources, the *entrypoint's* for an inventory a
framework file mounts), so the duplicate-inside-an-artifact recovery is a
`review` action that names the artifact in its sentence. And a failure
**evaluated against a ref that is not checked out** publishes no `path`
either: the archive is gone and the working tree may already hold the fix, so
the action names the commit and the path within it (`details.evaluated_ref`,
`details.manifest_in_ref`). Paths inside `details` are recorded as the loader
saw them and are *not* verbatim-openable; `docs/errors.json` says so.

**One manifest value is canonicalized.** `ArtifactPathConfig.path` — every
declared artifact under a framework block — is normalized, so `./tools.json`
and `tools.json` are one declaration. Declaring both used to read one file
twice and produce *two* canonical tools, with no duplicate detected and no
warning. A path containing a backslash is left exactly as written, and `..`
segments are preserved so the containment checks downstream still see what the
author wrote.

**One manifest value is narrowed.** `tool_sources[].id` is stripped, and a
blank id is now a `config_error` (exit 2) at manifest load instead of an
`input_parse_error` (exit 3) during the scan. The id is the key
`tool_inventories[].source_id` and `tool_identity.bindings[].members[].source_id`
join on, and both of those were already stripped where they are declared — so
`id: " orders "` matched neither and silently completed nothing. A manifest with
a blank or padded id was already not doing what it looked like it was doing;
now it says so at the point the value is read.

`docs/manifest-v0.1.json` carries the rule too, as `"pattern": "\\S"` on
`ToolSourceConfig.id`: the published schema is part of the manifest contract,
and a consumer validating against it would otherwise accept an id the runtime
refuses. A parity test asserts the two agree on empty, whitespace-only, and
padded ids.

**`verify` now routes this failure the way `scan` does.** Both commands, and
the verifier assembly path, share one recovery resolver, so a duplicate tool
source yields an `edit` action naming the manifest instead of the generic
"inspect the file referenced in the error" review action. The error kind and
exit code (3) are unchanged.

---

<a id="migration-note-unreleased-effect-coverage"></a>

## Migration Note: 1.0.0 — effect coverage, and the schemas that stayed frozen

Two capability schemas move: `capability_lock_schema_version` `0.6` → `0.7` and
`capability_lock_diff_schema_version` `0.7` → `0.8`. `report_schema_version`
(`0.42`), `packet_schema_version` (`0.17`), `verifier_schema_version` (`0.14`),
`contract_version`, and the manifest `version: "0.1"` are unchanged.

**Four published documents are restored to the bytes they were published with.**
`declaration_below_inferred_evidence` had been written into
`docs/packet-schema.v0.12.json`, `docs/verifier-schema.v0.9.json`,
`docs/capability-lock-schema.v0.6.json`, and
`docs/capability-lock-diff-schema.v0.7.json` while each kept its version
identifier. A consumer pinned to any of them was rejecting artifacts that
document is supposed to describe. The value now reaches only the current
document of each family, and the two capability schemas — which had no
successor version at all — gain one.

**A lock written under `0.6` still loads.** It is advanced to `0.7` on read, the
way a `0.12` packet and a `0.9` verifier artifact already are. Nothing needs
regenerating.

**A declaration accounts for an inferred observation on two conditions, not
one.** It must rank at or above the observation under both published effect
orders, *and* oblige at least that observation's built-in controls. Rank alone
is not enough: `financial_write` outranks `external_communication` but requires
no confirmation, which is what communicating outward requires. A repository
declaring a higher-risk effect across categories — `financial_write` on a tool
inferred to communicate externally — now raises
`declaration_below_inferred_evidence` where it was previously silent, and the
row names the controls rather than telling the reviewer to raise an effect that
is already higher. Coverage reads every policy-eligible claim on the action, so
a `risk_tags: [financial_action]` entry accounts for an inferred
`financial_write` exactly as the built-in control evaluator already treats it.

Nothing that gated before stops gating: the policy-applicability predicate now
asks the same question, and its new form is a strict superset of the rank
comparison it replaces.

**The row's repair may now be a `risk_tags` edit rather than an `effect` one.**
Where no single observed effect covers every uncovered observation *and* the
declared value, `next_action.expects` asks for
`action_surface.actions[].risk_tags`, `accepted_values` carries risk-tag values
rather than effect values, and the scaffold template includes the filled
`risk_tags` list. A consumer that assumed this row's `accepted_values` is always
the effect vocabulary should read `next_action.declaration_template` for the
shape.

**`acknowledged_overrides` emits one row per suppressed observation.** An
override that waives two inferred readings previously produced one row naming
only the strongest. The field set is unchanged; a consumer counting rows per
action may now see more than one, keyed by `subject_id` with distinct
`inferred_effect` values.

---

<a id="migration-note-unreleased-gap-subject-labels"></a>

## Migration Note: 1.0.0 — every gap subject is a label, never a raw id

No version moves: `contract_version`, `report_schema_version`,
`minimum_control_contract_version`, and every published schema document are
unchanged. No field is added, removed, or retyped — `subject` is still a
required string and `subject_id` already shipped in report schema `0.35`. What
changes is which value lands in which field.

**`evidence_gaps[].subject` is a display label everywhere now.** The policy
evidence gaps — every row of `report.policy_evidence_gaps`, also merged into
`release_decision.evidence_coverage.evidence_gaps` — put the raw canonical tool
id in the label and left `subject_id` null:

| Gap kind | `subject` before | `subject` after | `subject_id` |
|---|---|---|---|
| `inferred_policy_applicability` and the other kinds raised per finding | `tool_v2_2c9ee6ae…` | `send_email_preview [openai_sdk_static]` | was `null`, now `tool_v2_2c9ee6ae…` |
| `mixed_policy_evidence` and the other kinds raised per action | `support.search_kb [tool_v2_445a251a…]` | `support.search_kb [support_mcp_tools]` | was `null`, now `tool_v2_445a251a…` |
| any kind raised per policy-pack rule | `create_refund [tool_v2_6dcebe42…]` | `create_refund [api]` | was `null`, now `tool_v2_6dcebe42…` |

The label reaches readers: `evidence_gap_headline` prints it in the CLI's
`Improve evidence:` line, in the decision reason, and in the GitHub step
summary, where a 64-hex digest names nothing anyone can open.
`samples/support_refund_agent` had `support.search_kb` in one gap list under
both spellings at once.

**A consumer that joined `evidence_gaps[].subject` against
`tool_catalog[].tool_id` should join on `subject_id`,** which is the field
documented for identity and is now populated on these rows for the first time.
Joining on the label was always ambiguous — two catalog ids can render the same
`name [provider]`. The report's own conservation invariant now refuses a raw
canonical id *anywhere* in any gap's `subject` — matched by shape, so a
wrapped id (`create_refund [tool_v2_6dcebe42…]`) and an id that resolves to no
catalog row are refused too. The raw form cannot return for a kind that happens
to be exempt today.

**Labels are resolved from the tool catalog by `tool_id`.** Two of these
emitters previously rendered from their own fields, which diverged from the
catalog for the same tool: `ActionFact.provider` is
`_normalize_token(provider or source_id or source_type)`, so a source id of
`my api` produced `create_refund [my_api]` on an action-policy gap and
`create_refund [my api]` on a catalog-backed one. A tool whose id resolves to
no catalog row is labelled by its name, or failing that by the check id that
raised the gap — never by the id itself, which stays in `subject_id`.

Subjects that never named a catalog tool — agent ids, source-loader warning
text — are unchanged, and keep `subject_id: null`.

---

<a id="migration-note-unreleased-absent-input"></a>

## Migration Note: 1.0.0 — an absent input is refused, not misreported

No version moves: `contract_version`, `report_schema_version`,
`minimum_control_contract_version`, and every published schema document are
unchanged. No new error kind and no new exit code — the refusals below all use
the existing `config_error` / exit `2` slot published in
[`docs/errors.json`](docs/errors.json).

**`--workspace` must name an existing directory, on every command that takes
it.** A path that does not exist is an invocation error, decided before any
output directory is resolved and before anything is written. This changes
observable behavior in three ways, all of them narrowing a case that
previously "succeeded":

- `verify --preview` no longer exits 0 for a `--workspace` that does not
  exist. Its documented "always exits 0" holds for every workspace it
  *evaluates*; an absent path is not one, and preview previously created the
  entire path and wrote its artifact set into it before answering
  ([#389](https://github.com/ThreeMoonsLab/agents-shipgate/issues/389)).
- `detect`, `check`, `trigger`, `mcp audit`, and `install-hooks` previously
  exited 0 with a payload describing a workspace that was not there; they now
  exit 2 with `config_error`.
- `init --write`, `audit --host`, and `verification prepare`/`worker`
  previously raised an unhandled `FileNotFoundError` (exit 1); they now exit 2
  with `config_error`.

A caller that passes an existing `--workspace` — every documented invocation —
is unaffected. Commands whose `--workspace` is optional still accept its
absence, which means "discover instead", not "a workspace that is missing".

**Three manifest states, three messages.** An absent manifest, an empty one,
and a present-but-not-a-mapping one previously produced one identical
`Config file must contain a YAML object: <path>` string while routing to two
different actions, so `control.reason` and `control.next_action` could
disagree about whether the file existed
([#384](https://github.com/ThreeMoonsLab/agents-shipgate/issues/384)). The
messages are now:

| State | Message | `next_action.kind` |
|---|---|---|
| absent | `Config file not found: <path> in <cwd>.` (plus the `init --write` hint for `shipgate.yaml`) | `verify` |
| empty | `Config file is empty: <path>.` | `edit` |
| not a mapping | `Config file must contain a YAML object: <path>` | `edit` |

Routing is unchanged — it always distinguished the cases. `ConfigError` and
exit `2` are unchanged for all three. Consumers that pattern-matched on the
`must contain a YAML object` text to detect a *missing* manifest must switch
to the diagnostic id (`SHIP-DIAG-MISSING-MANIFEST`) or to
`control.next_action`, which is what the recovery hint in `docs/errors.json`
already directs.

**A manifest type mismatch is a `config_error`, not an `internal_error`.**
`raise TypeError` inside a Pydantic validator propagates past the
config-loading boundary; the manifest schema now raises `ValueError`
throughout, so a YAML mapping where a list belongs produces
`Invalid shipgate.yaml:` with the offending field path and an `edit` route,
the same as any other manifest validation failure
([#387](https://github.com/ThreeMoonsLab/agents-shipgate/issues/387)). Error
text for these fields changed shape (it now names what was written, e.g.
"must be a list of artifact paths, but is a mapping"); the field path prefix
is the stable part.

---

<a id="migration-note-unreleased-doctor-environment"></a>

## Migration Note: 1.0.0 — `doctor --json` reports the environment that answered

No version moves: `contract_version`, `report_schema_version`,
`minimum_control_contract_version`, and every published schema document are
unchanged. This is additive on two surfaces and adds one error kind.

**Every `doctor --json` payload gains an `environment` field**, and so does
every `doctor` agent-mode error line — including the discovery failure, where
`--json` prints no payload at all. It states the running interpreter, the
launcher and any `agents-shipgate` / `shipgate` console script on `PATH`, where
the imported package came from, the installed / imported / source-tree versions,
and `mismatches[]`. Every existing field on those payloads is unchanged, and
`environment` is deliberately **not** folded into `control.input_id`: it carries
absolute machine-specific paths, and `input_id` is the identity of what `doctor`
decided about a manifest, which the environment does not change. The same
manifest therefore keeps the same `input_id` on every machine, as before.
Field-by-field contents are in
[`docs/diagnostics.md`](docs/diagnostics.md#which-shipgate-answered-the-environment-block).

**New agent-mode error kind `environment_error`, exit code 4** — the existing
"other agents-shipgate error" code, not a new one. It is emitted by the
repository launcher before any Shipgate code is running (an unsupported
interpreter, or one that cannot import the package or its dependencies), so it
is the only kind that carries no `control` envelope; it carries `environment`
instead. Published in [`docs/errors.json`](docs/errors.json), whose
`schema_version` stays `0.1`. A consumer that switches on `error` and falls
through on unknown kinds is unaffected.

**New public helper `agents_shipgate.invocation.render_cli_override`** — the
host-rules inverse of how `AGENTS_SHIPGATE_CLI` is parsed. It exists because
that variable now has a writer: the repository launcher announces itself through
it. `join_argv` remains POSIX on every platform and is unchanged; the two are
not interchangeable, and the docstrings say which parser each one pairs with.

The launcher itself, `./shipgate`, is a development entry point in the source
tree. It is not part of the wheel and nothing under `src/` imports it, so it
changes nothing for an installed Agents Shipgate.

---

<a id="migration-note-unreleased-setup-control-envelope"></a>

## Migration Note: 1.0.0 — one control vocabulary across the setup commands

Runtime contract `23 → 24`. `minimum_control_contract_version` **stays at 21**,
and the `AgentControl` union is byte-identical to v21.

A typed `edit` action was added to that union for setup routing and then removed
*from the union*. The union is embedded by six durable published schemas —
verifier, agent-handoff, preflight, agent-result, agent-boundary-result, and
verify-run — so widening it widened all six under unchanged identifiers, and five
of those artifacts record no `contract_version` for a consumer holding a stored
payload to disambiguate with.

The two surfaces therefore say the same step differently, and a reader needs both
halves:

- **The emitted envelope** (`shipgate.agent_control/v1`, stdout only) publishes
  the edit itself: `control.next_action` is `{"kind": "edit", "path": …,
  "expects": …, "command": null}`, declared as `SetupEditAction` on this document
  alone. **`control.next_action.path` is the file to open**, exact and
  unnormalized. This is the field to route on.
- **The shared `AgentControl` object** those durable artifacts embed cannot hold
  that variant, so it carries the `configure` command that *checks* the edit,
  with the file named in `why`.

Routing an envelope-only consumer at the check alone was tried and withdrawn: it
re-ran `doctor` against an unchanged file and returned the identical action
forever.

What v24 does widen is `shipgate.agent_control/v1` itself — new `operation`
values, `decision_source: "setup"`, and closed per-source `decision`
vocabularies. That document is emitted on stdout and never written as an
artifact, so there are no stored envelopes to disambiguate and its new
operations cannot appear in anything a v21 consumer holds.

**Runtime contract v25 uses the same split once more.** `verify` publishes
`control.next_action.kind: "confirm_declarations"` on a working-tree run whose
verdict is `insufficient_evidence` and at least one open declaration question is
one the scan can answer from its own evidence. It is not published on a
ref-bound run: `apply-patches` mutates the checkout, so the exact rerun would
re-scan the commit the edit is not in yet. The action carries the exact
`apply-patches` command plus `questions[]` (each row tagged `authorable_by`,
capped at six, human-owned rows first, with `agent_authorable` /
`human_authorable` as the real totals). The shared `AgentControl` again holds
the same step as the `repair` command it truthfully is, so it is unchanged and
`minimum_control_contract_version` stays at `21`. Authority does not move with
the route: `permissions` is publish-only — `edit`, `commit`, `push`,
`update_pr` true; `merge` and `report_complete` false — because writing a
declaration touches the trust root and a person still merges it.

**Two routing behaviours change**, and neither is additive:

- `init --write` no longer names a runnable `scan` in `next_action` when the
  manifest it wrote still holds an unresolved human-owned declaration. Both
  `next_action` and `next_actions[0]` now carry the same human review route the
  control envelope does. This is the point of the change: the previous pairing
  published an executable command that would carry an unfilled
  `agent.declared_purpose` into a release decision, beside a control state that
  authorized nothing (#325).
- A remediation with no faithful argv form — a leading `NAME=VALUE` assignment,
  or a `<placeholder>` — routes the *envelope* to a human rather than into
  `control.next_action.command`. `next_actions[]` is unaffected: `NextAction`
  already withholds its computed `executable`/`args` pair in that case and lets
  the rendered string stand, which is an option the envelope's command field
  does not have.

**`detect --json`, `init --json`, and every `doctor --json` payload gain a
`control` field.** It holds the same `shipgate.agent_control/v1` envelope that
`verify --format control`, `check --format agent-control-json`, and
`agents-shipgate agent control` already emit — same schema document, same
`control_state`, same six-way `permissions` vector. Additive: every existing
field on those payloads, including `next_action` and `next_actions[]`, is
unchanged, and the agent-mode *error* line still carries the ranked-action
fields rather than a control object.

**Setup control is distinguishable from gate control, in both directions.**
These commands run before a release decision exists, so their envelope carries
`decision_source: "setup"` and a `decision` from the closed vocabulary
`setup_complete | setup_incomplete | setup_not_applicable`. The published JSON
Schema requires `decision_source: "setup"` to come from `detect`/`init`/`doctor`
*and* requires those operations to report no other source, so a reader switching
on `decision_source` can never take a setup verdict for
`release_decision.decision`.

**A setup envelope authorizes nothing.** Setup reads no diff, so all six
`permissions` are `false`, no setup envelope binds an artifact or a
`current_control_id`, and `control_state: "complete"` is unreachable for these
operations because `CompleteControlEnvelope.operation` is fixed to
`verify`/`check`. A successful `init` is not permission to commit, merge, or
report a task complete.

**Unresolved human-owned manifest placeholders route to a human.** When
`shipgate.yaml` still carries an unresolved `declared_purpose`,
`prohibited_actions`, policy, or permission value, the setup control state is
`human_review_required` and the action names the exact file, line, and field.
These are declarations a person makes; the same rule already governs
`do_not_auto_assert` and `baseline save --owner/--reason`. Placeholders an agent
can legitimately resolve from the repository — a tool-source path, a project
name — stay coding-agent work.

**`next_action` can be `kind: "edit"` — on setup operations only.** A typed
coding-agent step carrying `path` and `expects` and no `command`, for work that
is unambiguously the agent's and has no executable form. It is declared as
`SetupEditAction` on the *envelope* rather than in the shared `AgentControl`
union, so the six durable schemas that embed that union are untouched, and both
layers reject an edit route on any operation but `detect`/`init`/`doctor`.

**Human-owned declarations cover every `do_not_auto_assert` surface with a
manifest spelling.** Unresolved placeholders under `agent_bindings`,
`tool_identity`, `action_surface`, `permissions`, `policies`, `checks`,
`baseline`, `human_ack`, `risk_overrides`, and `organization`, and the leaf
fields `declared_purpose`, `prohibited_actions`, `owner`, `reason`, `expires`,
`approval`, `approval_required`, `authority`, `effect`, `safeguards`,
`confirmation`, and `idempotency`, all route to a human. Anything else — a
tool-source path, a project name — stays coding-agent work.

**`scan` is not part of this rollout.** `agent control` on a `scan` generation
reports `decision: null` / `decision_source: "none"`, exactly as it did before,
with a `reason` stating that the verdict is *withheld* rather than absent. A
scan pointer records no HEAD, no worktree overlay, and no input set, so no
artifact in that directory can show its verdict still describes the workspace —
editing the manifest, a `tools.json` it references, a policy pack, or a baseline
leaves the pointer reading cleanly. Publishing a verdict from `scan` needs a
complete, reconfirmable input snapshot threaded through report generation and
pointer publication; that is a separate change, and #323's scan half stays open
until it lands. `verify` is where a verdict a reader can check comes from.

**`shipgate.current_control/v1` is unchanged.** An earlier revision of this
branch added an optional `policy_snapshot_path` to `workspace_identity`.
`current_control_id` hashes the whole pointer with `exclude_none=False`, so
adding any field — even one nobody sets — re-hashes every pointer already on
disk and makes it unreadable by the release that introduced it. Nothing in the
pointer moved.

**Setup routes that changed.** `detect` hands a configured workspace to `doctor`
rather than declaring setup complete: it does not read the manifest, so
asserting completion from the presence of a file contradicted `init` and
`doctor`, which return `human_review_required` for the same manifest while a
declaration is unresolved. `doctor`'s emitted `verify` command carries both
`--workspace` and an absolute `--config`, because `verify` resolves a relative
config against the workspace it is given and the two composed into a path that
does not exist. `init`'s agent-mode error line carries the same selected route
as its stdout payload, rather than an independently composed one.

**Placeholder locations come from the parsed document.** The line scanner they
replaced tracked indentation, so the flow spelling
`agent: {name: bot, declared_purpose: [CHANGE_ME]}` — which the loader accepts —
was reported at path `agent` and classified as coding-agent work. Ownership does
not depend on how someone spelled their YAML. A sequence element is now reported
as `<field>[<index>]` rather than by its own text, so
`agent.declared_purpose.CHANGE_ME` becomes `agent.declared_purpose[0]`; the
`placeholders[]` field on `init --json` carries the new spelling, and `doctor
--json` publishes that field for the first time.

**`decision_source` constrains `decision`.** Each source admits only its own
engine's vocabulary (`release_decision` → the four release decisions,
`agent_boundary` → `allow`/`warn`/`require_review`/`block`, `setup` → the three
setup verdicts), and each operation admits only the engine that decides it
(`check` → `agent_boundary`, `verify`/`preview`/`scan` → `release_decision`,
`detect`/`init`/`doctor` → `setup`). Both in Pydantic and in the published
schema. Naming the engine was half the job: without this, a merge-authorizing
`complete` envelope could report `decision_source: "release_decision"` beside a
boundary verdict, or beside an arbitrary string.

---

<a id="migration-note-unreleased-invocation-spelled-commands"></a>

## Migration Note: 1.0.0 — commands spelled for the invocation that emitted them

Runtime contract `22 → 23`. `minimum_control_contract_version` **stays at 21**:
the `AgentControl` union is unchanged, and v23 changes only how the commands
inside it are spelled. A consumer written against v21 control fields keeps
reading them unchanged.

**Every emitted command names the entry point that started the process.** A
console-script run emits exactly what it emitted before — `agents-shipgate …`
or `shipgate …`, byte for byte. A `python -m agents_shipgate` run emits
`<sys.executable> -m agents_shipgate …`, spelled by interpreter path because a
bare `python` resolves through `PATH` and can land on a different interpreter.
`AGENTS_SHIPGATE_CLI` overrides both and is parsed with the host's own rules
(POSIX `shlex` elsewhere, MS C-runtime argv rules on Windows, so a value like
`C:\Tools\agents-shipgate.exe` keeps its backslashes). `command` never contains
`__main__.py`.

This covers `next_action` / `next_actions[]` on every command, the agent-mode
error line's own `command` field, preflight signals' `related_command`, matched
trigger rules, and the control and repair commands the verifier and boundary
publish.

**`command` is a POSIX rendering on every platform, not a host-shell promise.**
There is one renderer and one parser, and they must agree — a string rendered
by one set of rules and parsed by another silently changes the values it
carries. Uniform POSIX quoting round-trips Windows paths exactly, because a
single-quoted `'C:\repo'` keeps its backslashes. It does **not** make the
string safe to paste into `cmd.exe` or PowerShell, where single quotes are not
quoting; nothing would. Recover argv instead:

```python
subprocess.run(shlex.split(command))   # exact on every surface and every host
```

**New on `next_actions[]`: `executable[]` and `args[]`.** A shell-independent
projection of `command`, runnable as `[*executable, *args]`. Both are computed
from `command` and ignored on input, and are recomputed on every read, so they
cannot describe a command the action no longer holds. They are **omitted, not
`null`**, when the command has no faithful argv form — a leading `NAME=VALUE`
assignment, or any unquoted shell metacharacter (operators, redirection and
therefore `<placeholder>` syntax, substitution, globs; only single quotes make
those inert). Every action that cannot carry an argv is therefore byte-for-byte
what it was.

`NextAction` is published with `extra="forbid"`, so these two properties are
**not** additive for a strict consumer validating against the v22 shape — that
is what this contract version carries. The model accepts its own serialization:
the pair is stripped on input and recomputed, so a round-trip validates and a
pair edited in transit is replaced by the one its command implies.

The argv pair is scoped to `next_actions[]`. The operational control contracts
(`control.next_action`, `allowed_next_commands`, verifier repairs,
`fix_task.verification_command`) publish the command string only, and
`shlex.split` is the documented recovery there. Extending the pair into them
changes the `AgentControl` union, which would raise
`minimum_control_contract_version` and force a down-projection for the frozen
`shipgate.codex_boundary_result/v2` schema; that is tracked in
[#369](https://github.com/ThreeMoonsLab/agents-shipgate/issues/369).

**Durable artifacts are unaffected.** `report.json`, `report.md`, and
`packet.*` stay canonical: `docs/architecture.md` makes *same inputs → same
report* non-negotiable, and process entry is not an input. Published contract
vocabulary (`primary_commands`, `.well-known/agents-shipgate.json`) is
canonical for the same reason.

---

<a id="migration-note-unreleased-compact-control-envelope"></a>

## Migration Note: 1.0.0 — the compact control envelope

Runtime contract `21 → 22`. `minimum_control_contract_version` **stays at 21**:
v22 adds a projection of the `AgentControl` union and does not change the union
itself, so every consumer written against v21 control fields keeps reading them
unchanged. The local downstream contract schema advances `9 → 10`.

New: `shipgate.agent_control/v1`
([`docs/agent-control-schema.v1.json`](docs/agent-control-schema.v1.json)), a
compact control envelope emitted on stdout by three commands. It answers the
whole routing question in one object — tool execution status, the release or
boundary decision and which engine produced it, the control state, the six-way
`permissions` vector, who acts next, the exact next action, and the
content-addressed path and hash of every artifact `current-control.json` binds
(`check` publishes no pointer and binds none) — within a published budget of
`agent_control_budget_bytes` (6144 as of contract v25, re-derived when the `confirm_declarations` route added a question list) — a measured target, not an enforced cap.
It is **not** written to disk, and it decides
nothing: every field is copied from a producer that already published it.

Three CLI changes, one of which is a default:

- `agents-shipgate verify --format control` — **added**. `--format json` and
  `--json` are unchanged and still emit the full `verifier.json` artifact, and
  agent-mode auto-detection still resolves to `json`. Flipping that default is
  a compatibility event and belongs to the command-by-command rollout.
- `agents-shipgate check --format agent-control-json` — **added**.
  `agent-boundary-json` remains the default and is unchanged.
- `agents-shipgate agent control` — **default output changed** from the raw
  `shipgate.current_control/v1` pointer to the envelope. `--format pointer`
  returns the previous output byte for byte. The pointer deliberately records
  no route, so a caller reading it still had to open the handoff to learn what
  to do next; the envelope joins the pointer's currency guarantee to the route
  the bound verifier already published. This command first shipped in
  `0.16.0b7` and has not appeared in a tagged release.

`verify --format text` now prints the control state, the next actor, and the
permission vector *before* the existing `Agents Shipgate verify: <verdict>`
line. That line, and every line after it, is unchanged.

Both entry points apply the same currency test. `verify --format control` reads
its own published pointer through the generation-safe protocol, validated
against the live workspace, and **withholds authority** when the workspace has
moved past what the run evaluated — a `--head` run in a dirty worktree reports
`human_review_required` with the refusal as its reason rather than `complete`.
The exit code is unaffected: withholding authority is not failing the run. The
route is read from the verifier bytes captured inside that protocol, so a
pointer can never be reported beside another generation's decision.

`artifacts[].path` is relative to the directory the command was invoked from,
falling back to an absolute path when the reports directory sits outside it. A
reader can open it exactly as given.

Terminal authority is constrained by provenance. A `complete` envelope is only
representable from `verify` (with a named `current_control_id` and a non-empty
`artifacts` map, decided by `release_decision`) or from `check` (with neither,
decided by `agent_boundary`); `scan` and `preview` cannot complete at all. A
`verify` route keeps `verify_required: true`. Both rules are published in the
JSON Schema as well as enforced in Python, so a schema-only consumer and an
in-process one accept the same set.

`verify --format control` reports only *this* invocation's generation: if
another run publishes over the directory while this one is reporting, the
identities no longer match and authority is withheld rather than borrowed. The
currency comparison re-observes the workspace after the pointer is confirmed,
so a commit landing mid-read refuses the pair.

`input_id` names the input the control was assessed against — the boundary
`audit_id`, or the verifier `request_id` — and the `complete` variant requires
it, so terminal authority can always be traced to its subject. `pending_review[]`
carries review obligations that survive a non-terminal route. Human-readable
output renders control characters visibly and keeps each field on one line;
JSON keeps the exact bytes. `agents-shipgate agent control` now reports a
*current but routeless* generation (a `scan` pointer) as an ordinary envelope
with exit 0 and merge denied, rather than exiting non-zero — a non-zero exit
keeps its documented meaning that no control identity is current.

Unrelated fix in the same change: `.shipgate/agent-contract.json` now upgrades
in place from any superseded managed version, not only from renders whose exact
hash was recorded. Repositories on local-contract schema 8 or 9 were reported as
`skipped_user_modified` and left un-upgraded.

Exit-code semantics are unchanged and now explicitly documented: the exit code
is the CI gate signal and depends on `ci.mode` and `fail_on`. In advisory mode
with an empty `fail_on` (the advisory default) every decision — `blocked`
included — exits 0; with a `fail_on`, advisory mode exits 20 only when a
blocker or an active finding has a listed severity (see
[Exit codes](#exit-codes)). `review_required` has no exit code of its own in
either mode. `permissions.merge` is the only field that answers "may I merge".

<a id="migration-note-unreleased-publish-vs-merge"></a>

## Migration Note: 1.0.0 — publish authority is not merge authority

Runtime contract `20 → 21`, and `minimum_control_contract_version` moves
`14 → 21` because the discriminated `AgentControl` union itself changes. No CLI
surface changed. Contract v20 published the current-control pointer and the
refresh protocol; this note is v21, and the two are independent — a consumer
reading `current-control.json` gets the same `permissions` vector described
here, on every state, so the one atomic read answers "what may I do now?"
rather than only "which run is current?".

Under contract v14–v19 a human route was one universal stop:
`control.state: "human_review_required"` with `must_stop: true` and
`allowed_next_commands: []`. For an agent working on a pull request that
denied commit, push, and PR updates — the very actions needed to produce the
evidence a human was being asked to review. The gate was correct and the
workflow was circular.

**Human review now gates merge and completion, not publication of review
evidence.** Two additive changes carry that:

- `control.permissions` — an object with the exact booleans `edit`,
  `commit`, `push`, `update_pr`, `merge`, `report_complete`. It is fixed by the
  state *and the route*, never set independently. `merge` and
  `report_complete` always equal `completion_allowed`, and `must_stop=true`
  authorizes nothing at all. The converse does not hold: an
  `agent_action_required` route that runs *before* any diff was read
  (`fetch_base`, `install`) authorizes only its own `next_action`, because
  Shipgate has no assessment to stand behind yet.

  It is required only on `review_publishable`, so a pre-contract-20 payload
  still parses; readers reconstruct an absent vector as *nothing authorized*
  rather than defaulting it to "publication allowed".
- `control.state: "review_publishable"` — a fourth state meaning "a human must
  approve the merge, and the agent may still publish the change for that
  review". `completion_allowed: false`, `must_stop: false`,
  `stop_reason: null`, a human `next_action` pinned to `kind: "review"`, and
  `allowed_next_commands` carrying **at most one** command: the exact rerun
  that regenerates the same evidence against the committed refs. Both
  constraints hold in generated JSON Schema, not only in Pydantic.

  Publication is a claim about an evaluated, bound change, so it additionally
  requires all of: a subject `verify` can replay (a caller-supplied diff never
  qualifies), input the evaluator actually read in full, and — on verifier,
  handoff, and verify-run — a succeeded run carrying a non-blocked release
  decision. Those are container-level invariants, enforced in both Pydantic and
  JSON Schema, because the control variant alone cannot see the substrate.

`human_review_required` keeps its exact old meaning and is now reserved for
results Shipgate cannot vouch for: a `blocked` release decision, a `block`
boundary decision, a run whose execution failed, unreadable or unbindable diff
input, an undeclared capability surface with no discovery route, preflight
protected-surface touches, and MCP audit blocks. Those still authorize nothing.

Migration:

- Consumers that switch on `control.state` **must** add a `review_publishable`
  branch. Unrecognized states must continue to fail closed — treat them as
  requiring human review. The installed Claude Code Stop hook does this: it
  ends the turn on `review_publishable`, states that commit/push/PR-update
  remain authorized, and names the rerun command.
- Consumers that read only `must_stop` and `completion_allowed` need no change
  and lose no safety. `completion_allowed` is still false, so "may I report
  this done?" is unchanged; `must_stop: false` now means what it always said —
  some agent action is authorized.
- Legacy artifacts are unaffected. A payload without `control`, or a
  pre-v20 payload, normalizes to `human_review_required`. `review_publishable`
  is only ever produced by an emitter that asserted the publication fact.
- The deprecated `shipgate.codex_boundary_result/v2` projection stays byte-
  frozen: it omits `control.permissions` and renders `review_publishable` as
  `human_review_required` with `must_stop: true`, exactly as `pending_review[]`
  stays off that format. Use `--format agent-boundary-json` for the current
  contract.
- `agents-shipgate contract --json` gains `agent_control_permissions[]`.

**Every schema that carries a control advances, and the prior file is frozen.**
`control.permissions` is a new property and the published variants are
`additionalProperties: false`, so a payload emitted by this release does not
validate against the schema published under the previous identifier. Adding the
field without moving the identifier would have made one version name mean two
incompatible shapes, so:

| Schema | Was | Now |
|---|---|---|
| verifier | `0.7` | `0.8` |
| agent handoff | `shipgate.agent_handoff/v6` | `shipgate.agent_handoff/v7` |
| verify-run | `shipgate.verify_run/v3` | `shipgate.verify_run/v4` |
| shared agent result | `agent_result_v2` | `agent_result_v3` |
| agent boundary result | `shipgate.agent_boundary_result/v1` | `shipgate.agent_boundary_result/v2` |
| preflight | `0.3` | `0.4` |
| downstream local contract | `7` | `8` |

Each previous `docs/*-schema.*.json` is unchanged and remains a frozen
reference; artifacts emitted under those identifiers still parse. `verify --format
agent-boundary-json` and `shipgate check` keep their flag spellings — only the
`schema_version` string moved.

`shipgate.codex_boundary_result/v2` is deliberately **not** in that table. It is
a frozen deprecated contract and now has its own snapshotted control union
rather than inheriting the live one, so it publishes exactly what it always did.

Audit ids do not rotate. `audit_id` identifies the assessment, so the schema
token it hashes is pinned to the value established ids were issued under
instead of tracking the live wire version — a stored id survives an additive
schema bump.

---

<a id="migration-note-unreleased-diff-status"></a>

## Migration Note: 1.0.0 — diff input health

Verifier schema `0.6 → 0.7` and trigger catalog `0.2 → 0.3`. That change did
not move `contract_version` (see the note above, which does); no CLI surface
changed.

`verifier.json` gains a top-level `diff_status` block that reports whether the
compared change set was actually read: `completeness` (`complete` / `partial` /
`unavailable`), a `reason` token (`not_attempted`, `refs_missing`,
`merge_base_missing`, `unrelated_histories`, `objects_missing`,
`metadata_limit_exceeded`, `body_limit_exceeded`, `git_timeout`,
`git_failed`), a bounded path-redacted `detail`, the
`remediation`, and `fetch_repairable`. Verifier v0.6 remains a frozen reference
and its artifacts still parse.

The trigger evaluator gains `input_status` and `evaluation_status`, and
`should_run`, `run_shipgate`, `skip`, and `skip_reason` become nullable.
**Consumers that switch on `should_run` must handle `null`**: it means the diff
was not read in full, so no verdict exists. Treating `null` as falsy is safe —
it routes to "do not claim this PR is irrelevant" — but reporting it as "skip"
is not. `next_action.kind` gains `"input_required"`; treat unrecognized kinds as
"no command is authorized".

Before this change, a shallow clone with no reachable merge base and a partial
clone with unfetched blobs both surfaced as one message, and the trigger then
evaluated the empty inputs those failures left behind and reported
`skip_reason: "no_match"` — "nothing in this PR signals a tool-surface change" —
about a PR the verifier never read. On a workspace without `shipgate.yaml` the
failure was not surfaced at all: preview routed to "Shipgate is not configured
in this workspace". Both are fixed, and a diff whose body cannot be read now
keeps the changed paths that were collected successfully instead of discarding
them.

---

<a id="migration-note-0-16-0b7"></a>

## Migration Note: 0.16.0b7

Runtime contract `18 → 19` grades the LOCAL boundary stop. Under contract
v14–v18 every `require_review` boundary violation projected
`control.state: "human_review_required"` with `must_stop: true` — a
CLAUDE.md prose edit and a critical grant expansion were operationally
identical. As of v19, a `require_review` violation set that is entirely
low/medium risk projects `control.state: "agent_action_required"` with the
exact verify command, and the review obligation is carried in the new
additive `pending_review[]` field on
`shipgate.agent_boundary_result/v1` (each entry: `check_id`, `rule_id`,
`path`, `risk_level`, `title`, `reviewers`, `note`). The deprecated
`codex-boundary-json` format grades identically but its frozen v2 schema
does not carry the new field.

The graded band is deliberately narrow and fail-closed. These keep the
`human_review_required` stop at any scored risk: any `block` action or
`critical` risk in the set; `BOUNDARY-INPUT-INCOMPLETE` and parse-failure
evidence (unparseable content is not reviewable content — only the
parseable `unknown_host_config_key` case is band-eligible);
`CODEX-AGENTS-SHIPGATE-REQUIREMENT-REMOVED` (gate weakening); experimental
adapter surfaces; and every violation touching a gate-governing trust-root
class (`manifest`, `policy`, `ci_gate`, `shipgate_state`), which preserves
the composite-diff guarantee that a safe manifest append bundled with an
unsafe manifest edit still routes to a human.

The v14 control invariants are unchanged: `must_stop` equals
`state == "human_review_required"`, `completion_allowed` equals
`state == "complete"`, and conversation-level acknowledgement cannot clear
control state. PR-time `release_decision` branching is byte-identical —
the graded rows still land in `review_items` and route to a human at the
merge gate; only the local turn-level stop is relaxed.

The installed Claude Code **Stop hook** now follows `verifier.control.state`
instead of the release label: `complete` ends the turn silently,
`agent_action_required` blocks the stop once and names the one exact
remaining command, and `human_review_required` prints a hand-off notice and
lets the turn end — a Stop-hook block forces continued agent work, which
`must_stop` semantics forbid. Unparseable or unrecognized verifier output
warns, is never cached, and is never treated as passing. The cold-start
no-manifest case advises `verify --preview` instead of forcing
continuation. Reinstall hooks (`agents-shipgate install-hooks --target
claude-code --write`) to pick up the new behavior.

<a id="migration-note-0-16-0b6"></a>

## Migration Note: 0.16.0b6

Runtime contract `16 → 18` lands in two additive steps. Contract v17 makes
verification identity and artifact closure content-addressed. A successful
`verify` now emits a verification plan,
decision-free unit result, artifact manifest, and terminal receipt. The
receipt is written last and binds the resolved Git subject, hashed inputs,
engine requirement, executor, assembled decision, and every referenced
artifact. Git snapshots use exact blobs rather than `git archive`; cache reuse
cannot change public artifacts; and expiry-sensitive policy evaluation uses a
declared evaluation date rather than a worker wall clock.

Contract v18 adds a fail-closed human-authorization overlay for one exact
coding-agent operation. A trusted host derives an unsigned
`shipgate.human_authorization_request/v1` from a validated prior receipt, the
current request/subject/decision/tree identities, and the complete ordered
review set. The host or authenticator — not Agents Shipgate and not the coding
agent — signs the request with Ed25519. Agents Shipgate ships no private key and
no signing/approval CLI. The corresponding trust policy must live outside the
evaluated workspace and be protected from writes by the coding agent. On
POSIX, its only lookup location is the OS account home's fixed path
`~/.config/agents-shipgate/human-authorization-trust-policy.json`; `HOME` and
`XDG_CONFIG_HOME` are ignored for this lookup. The
request records the source receipt, artifact set, engine, and executor so a
host signer can require trusted-CI provenance or rerun verification. The
request-building command copies the receipt and artifact-set IDs from the
validated prior receipt, but later verify and execute passes do not transport
that prior closure and therefore treat those two IDs as signer-authenticated
provenance labels. They independently cross-check the engine and executor and
rebuild every operational identity. A content-addressed closure detects
mutation but is not an authenticity claim.
It exposes the evaluated base commit and merge base; the signer must review the
source commit's complete ancestry and reachable history, not only its final
tree. Guarded execution caps the serialized source graph at 512 MiB and 120
seconds, while the mandatory host broker remains responsible for tighter
resource quotas. The serialized-pack limit does not bound expanded-object
indexing memory or CPU; production brokers need a cgroup, container, or
equivalent host quota. Authorization-eligible plans require an exact effective
`plugins_enabled=false` mode, and the protected executor rejects enabled
third-party plugins before engine validation so plugin entry points never enter
the broker TCB.

A second `agents-shipgate verify --no-plugins --authorization <external-grant>` recomputes
the verification identities and accepts the grant only when its signature,
trusted principal, repository scope, validity window, request, subject, trees,
decision, complete review set, and typed operation still match. The v1
operation binds the exact evaluated commit, a canonical credential-free HTTPS
repository endpoint, one full destination ref, and explicit
`--force-with-lease=<ref>:<expected-oid>`. Synthetic PR merge receipts are not
eligible to authorize pushing a different parent commit. Only a
successfully evaluated `review_required` result can then project
`control.state: "agent_action_required"` with that one exact command. The
release decision remains `review_required`; `merge_verdict` remains
`human_review_required`; `can_merge_without_human` and `completion_allowed`
remain false. The one published command is the guarded
`agents-shipgate authorization execute` consumer, which revalidates the
receipt from an immutable snapshot, trust policy, clock, engine, repository,
and commit immediately before copying and fsck-validating the reachable Git
graph in an isolated store. It disables replacement objects, hooks,
configuration, and HTTP redirects before the signed push. Invalid, expired,
stale, or mismatched grants fail closed and publish zero allowed commands. If
the remote ref moves after approval, Git rejects the push because the signed
operation carries the previously reviewed lease OID.

This release defines and consumes the authorization protocol; it does not ship
a Codex, Claude Code, or other UI signing adapter. A host integration must
authenticate the human, keep the Ed25519 private key outside agent reach,
attest or rerun the source verification, present the complete request for
review, and return the signed grant. It must also isolate the trust policy,
launcher environment, interpreter, entire virtual environment and
`site-packages` tree (including startup `.pth` files), dependencies,
credentials, and installed distribution from coding-agent writes. Same-UID
file modes alone are insufficient; without a host-enforced
write boundary authorization stays disabled. Editable installs rooted in the
authorized repository are ineligible. V1 is push-only.

Report advances `0.33 → 0.34`, packet `0.11 → 0.12`, verifier `0.4 → 0.6`,
verify-run v2 → v3, handoff v4 → v6, attestation `0.4 → 0.5`, registry
`0.3 → 0.4`, organization evidence bundle v1 → v2, generated downstream
contract `5 → 7`, and safety qualification envelopes v3 → v4. New
verification-plan, unit-result, artifact-manifest, and receipt schemas begin
at v1. The authorization request, signed grant, verifier evaluation, and trust
policy also begin at v1 and share
[`docs/human-authorization-schema.v1.json`](docs/human-authorization-schema.v1.json).
Previous schemas remain frozen readers; they are not emitted by default.

`verify-run.run_id` remains for one compatibility cycle as an exact alias of
`request_id`; it is no longer independently derived. GitHub Actions evaluate
the immutable `${{ github.sha }}` by default. A default `pull_request`
synthetic-merge receipt carries no executable source authority; authorization
requires a separate verification of the actual PR head commit. Current Action
outputs include the validated receipt path and request, receipt, decision, and
artifact-set IDs.

The v1 portable protocol has one deterministic evaluate task. Workers validate
their installed engine and immutable transported inputs and emit normalized IR,
but cannot emit a release decision. The verifier remains the sole policy
engine; the assembler re-closes that decision over the supplied unit. This is
execution validation, not distributed scan/policy evaluation, arbitrary
sharding, or parallel speedup. See
[`docs/verification-reproducibility.md`](docs/verification-reproducibility.md).

---

<a id="migration-note-0-16-0b5"></a>

## Migration Note: 0.16.0b5

Runtime contract `15 → 16` and report schema `0.32 → 0.33` make policy
applicability evidence explicit. Semantic claims now carry a typed evidence
basis and stable claim ID. Policy predicates carry tri-state status, effective
confidence, contributing claim IDs, and evidence bases; policy findings carry
a stable `support_hash`.

Rule severity, `block: true`, manual risk escalation, and rule-declared
confidence cannot upgrade heuristic, unknown, partial, or conflicting
evidence. Such applicability creates a non-waivable evidence gap outside the
Finding model and routes to `insufficient_evidence`. `--no-heuristics`,
baselines, suppressions, acknowledgements, and severity overrides cannot hide
these gaps. Strict mode emits exit `20`; advisory mode retains exit `0`.

Packet advances `0.10 → 0.11`, verifier `0.3 → 0.4`, handoff v3 → v4,
policy pack `0.3 → 0.4`, capability standard `0.4 → 0.5`, capability lock
`0.5 → 0.6`, lock diff `0.6 → 0.7`, action snapshot `0.3 → 0.4`, baseline
`0.7 → 0.8`, and the generated downstream local contract to schema `5`.
The safety corpus, receipt-index, and qualification envelopes advance to v3.
All preceding schemas remain frozen references.

Finding fingerprints remain stable because typed support is outside legacy
`Finding.evidence`. Baseline v0.8 additionally binds supported findings to
their `support_hash`; an older baseline can still be read, but it cannot accept
a newly supported policy/control finding without being regenerated and
reviewed.

---

<a id="migration-note-0-16-0b4"></a>

## Migration Note: 0.16.0b4

Runtime contract `14 → 15` replaces the Codex-labelled multi-host check with
the host-neutral `shipgate.agent_boundary_result/v1` contract. The canonical
format is `--format agent-boundary-json`; `--agent` is caller identity only,
and every recognized changed host surface is evaluated regardless of that
value. `control.state` remains the operational signal and the minimum control
contract remains `14` because the discriminated `AgentControl` union is
unchanged.

The old `--format codex-boundary-json` spelling remains a deprecated `0.16.x`
compatibility projection of the same assessment and continues to emit the
frozen `shipgate.codex_boundary_result/v2` shape. It has no independent policy
or decision logic.

Host-grants inventory, baseline, and drift advance to `0.2`; the trigger
catalog advances to `0.2`; and the generated downstream local contract
advances to schema `4`. Report `0.32`, packet `0.10`, verifier `0.3`, handoff
v3, preflight `0.3`, capability standard `0.4`, and capability lock/diff
`0.5/0.6` are unchanged.

Zero-config means no `shipgate.yaml`, not proof of runtime-effective
authority. Repository scope is deterministic and default. The opt-in
`audit --host --scope local-static` reads only supported static local sources;
both scopes publish coverage and excluded sources. Session approvals,
invocation flags, UI state, remote managed settings, runtime enforcement,
agent execution, and tool behavior remain outside the contract.

---

<a id="migration-note-0-16-0b3"></a>

## Migration Note: 0.16.0b3

Runtime contract `13 → 14` replaces independently derived completion, stop,
verification, and human-review booleans with one discriminated `AgentControl`
state shared by check, preflight, verify, handoff, MCP, verify-run, and GitHub
Action projections. Current consumers require
`minimum_control_contract_version: "14"` and switch on `control.state`:
`complete`, `agent_action_required`, or `human_review_required`. (Contract v20
adds `review_publishable` and raises that floor — see the migration note at the
top of this file.)

Boundary result advances to `shipgate.codex_boundary_result/v2`, verifier to
`0.3`, agent handoff to `shipgate.agent_handoff/v3`, preflight to `0.3`,
verify-run to `shipgate.verify_run/v2`, and the generated downstream local
contract to schema `3`. The corresponding prior schemas remain frozen
references; current emitters have no legacy-output switch. Report `0.32`,
packet `0.10`, capability standard `0.4`, and capability lock/diff `0.5/0.6`
are unchanged.

The control variants enforce
`completion_allowed == (state == "complete")` and
`must_stop == (state == "human_review_required")`. Pending verification,
installation, safe repair, and input recovery are coding-agent work, never a
human stop. Conversation-level acknowledgement cannot clear control state;
only a new verifier artifact can do so. `release_decision.decision` remains the
only release verdict.

Verify v0.3 also separates `execution` (`not_run | succeeded | skipped |
failed`) from `applicability` (`not_evaluated | verified | not_applicable |
failed`). `can_merge_without_human` is true only for a verified `passed`
result or a completed deterministic `not_applicable` skip. The Action adds
`agent_control_state` and `agent_control_reason`; its legacy control booleans
remain exact derived mirrors for one compatibility cycle.

The public Python models `AgentController`, `VerifierNextAction`, and
`VerifierHumanReview` remain deprecated reader compatibility surfaces for
frozen verifier v0.1/v0.2 artifacts. The retired `build_agent_controller`
projector is removed; verifier v0.3 derives control only through
`derive_agent_control`.

---

<a id="migration-note-0-16-0b2"></a>

## Migration Note: 0.16.0b2

Runtime contract `12 → 13`, report `0.30 → 0.31`, packet `0.9 → 0.10`,
capability standard `0.3 → 0.4`, capability lock `0.4 → 0.5`, lock diff
`0.5 → 0.6`, and action snapshot `0.2 → 0.3` add an explicit static
agent-to-tool binding trust root. Extracted declarations now enter
`tool_catalog[]`; only tools proven reachable from the selected root enter
`tool_inventory[]`, actions, checks, capability facts, and locks.

`agent_bindings` declarations are exact, reviewed, closed-world evidence.
They cannot erase positive structural edges, and coding agents must not infer
or auto-apply them. Missing, partial, dynamic, ambiguous, or conflicting
binding evidence is unsuppressible and prevents `passed`. Pre-v0.31 binding
surfaces and pre-v0.5 capability locks must be regenerated before comparison.

---

<a id="migration-note-0-16-0b1"></a>

## Migration Note: 0.16.0b1

The tool-identity hardening follow-up advances runtime contract `11 → 12`,
report `0.29 → 0.30`, packet `0.8 → 0.9`, capability standard `0.2 → 0.3`,
capability lock `0.3 → 0.4`, lock diff `0.4 → 0.5`, policy pack `0.2 → 0.3`,
verifier `0.1 → 0.2`, action snapshot `0.1 → 0.2`, and agent handoff
`shipgate.agent_handoff/v1 → /v2`. The prior files remain frozen references.

Tools are no longer deduplicated by a name-derived ID. Each extracted
observation receives a source-scoped `obs_v1_…` identity and each canonical
capability a full `tool_v2_…` identity. Same-name tools from different
providers remain separate. Cross-source observations join only through an
exact, reviewed `tool_identity.bindings[]` declaration; invalid or conflicting
bindings join nothing and prevent `passed`.

One-to-one manifest selectors now accept `tool_id`, `provider`, `source_type`,
and `source_id`. A bare name that matches more than one provider applies
nowhere and becomes an unsuppressible identity evidence gap. A canonical tool
answers to the `tool_id` **and** the `source_type`/`source_id` of **any
observation bound into it**, not only its primary's — including the `tool_id`
each observation carried while it was still unbound: a reviewed binding (or a
`tool_inventories[].source_id` completion) must not silently rekey the identity
that an already-written row names, and Shipgate's own action scaffold emits
`tool`, `tool_id`, and `source_id` together. Both source qualifiers, when given
together, must be satisfied by the same observation, so a selector cannot pair
one member's type with another member's id. This rule holds for every selector
consumer — action rows, `policies.*` entries, and `checks.ignore` — not only
`tool_identity` resolution. Alias ids are for resolution only and never enter
the catalog partition. Finding
fingerprints are v2 and include the canonical `tool_id` instead of display
name. A v1 baseline fingerprint may match only when that legacy name resolves
to exactly one current tool identity; the old broad check-ID/name fallback is
removed. Reports before v0.30 and capability locks before v0.4 are not
identity-comparable and must be regenerated.

The built-in Conductor OSS workflow adapter additively advances the report
schema `0.31 → 0.32` by defining the required `frameworks.conductor` summary.
Report v0.31 remains frozen as the root-reachable binding contract. Manifest
schema `0.1`, packet schema `0.10`, and runtime contract `13` are unchanged.
`conductor` is now a reserved built-in `tool_sources[].type`; installations
with a third-party adapter using that source type must rename the plugin type.

`0.16.0b1` is a pre-release of the `0.16` contract line. It deliberately
tightens the meaning of `release_decision.decision: "passed"`: every in-scope
action must now have complete, conflict-free static surface, effect, and
authority evidence; all applicable controls must have been evaluated; and no
policy condition may require review. This is a conservative static-evidence
statement, not proof of runtime behavior or enforcement.

The runtime contract advances `10 → 11`. The versioned artifacts advance:

- report schema `0.28 → 0.29`;
- Release Evidence Packet schema `0.7 → 0.8`;
- capability standard `0.1 → 0.2`;
- capability lock schema `0.2 → 0.3`; and
- capability lock diff schema `0.3 → 0.4`.

Report v0.29 adds normalized semantic assessments to action and capability
facts plus
`release_decision.evidence_coverage.semantic_coverage`. Semantic gaps are
structured under `evidence_gaps[]`, but are intentionally not Findings: a
baseline, suppression, waiver, severity override, `--no-heuristics`, or human
acknowledgement cannot convert missing evidence into a pass. Any semantic gap
prevents `passed`; `unknown`, `inferred`, `protocol_default`, `partial`, or
`conflicting` required evidence routes to `insufficient_evidence`. Known
unscoped or ambient authority routes to `review_required`. In strict mode a
semantic `insufficient_evidence` decision exits `20`; advisory mode still exits
`0` while preserving the non-pass decision in JSON.

Every emitted v0.29 release decision makes the boundary machine-readable with
`static_analysis_only=true`, `runtime_behavior_verified=false`, and the
canonical `static_verdict_disclaimer`. Packet v0.8 §1 mirrors those values.
They are additive parser defaults for old artifacts, but current emitters must
always serialize them.

Manifest `action_surface.actions[]` now accepts reviewed `authority` evidence.
Agents Shipgate never auto-writes effect or authority declarations. See
[`docs/passed-verdict-contract.md`](docs/passed-verdict-contract.md) for the
complete pass contract and migration workflow.

Contract v11 also adds the stable `action_effect` and `action_authority` IDs to
`do_not_auto_assert[]`. Agents may route the corresponding evidence-gap next
actions, but these declarations are human assertions and must never be
invented or auto-filled.

The v0.29 report, v0.8 packet, v0.3 capability lock, and v0.4 lock-diff schemas
remain frozen references. Regenerate current reports and capability locks
before comparison; a pre-v0.30 artifact cannot establish current identity and semantic pass
eligibility.

---

<a id="migration-note-0-15-0"></a>

## Migration Note: 0.15.0

`0.15.0` continues the `0.x` contract line from `0.14.0` with **no breaking
changes**. `contract_version` advances `9 → 10`, purely additively:
`verify_required` joins `agent_result_control_fields` and appears on the Codex
boundary result (and the shared `agent-result-schema.v1.json`). Consumers
pinned to `contract_version >= 9` keep working unchanged; a consumer that wants
the machine-readable check→verify deferral reads the new field. The
`report.json` schema is unchanged at `0.28`. New checks
(`SHIP-CAP-CONFIG-BINDING-REMOVED`, `SHIP-CAP-CONFIG-BINDING-CHANGED`) are
additive and only fire on dynamic-toolkit config bindings.

---

<a id="migration-note-0-14-0"></a>

## Migration Note: 0.14.0

`0.14.0` continues the `0.x` contract line from `0.13.0`. It is a minor
release that nonetheless makes deliberate breaking changes to the
agent-controller surface — permitted under `0.x` semantics — cleaning up
overlapping contracts instead of preserving every earlier surface. (An
earlier draft of this work was briefly labelled `1.0.0-alpha`; that label was
withdrawn because the report schema is not yet frozen, and the same changes
ship here as `0.14.0`.)

Breaking changes from the `0.13.0` line:

- `agents-shipgate verify` no longer writes
  `agents-shipgate-reports/agent-result.json`. Agents should read
  `verification-receipt.json` first, then `agent-handoff.json`,
  `verifier.json`, `verify-run.json`, and finally
  `report.json.release_decision.decision`.
- `agents-shipgate verify --format agent` was removed. Use
  `--format json` to print the full `VerifierArtifact`.
- Non-preview `agents-shipgate verify --config <path>` now fails closed when
  `<path>` is missing. The old lenient path could trigger-skip and exit `0`;
  the new behavior exits `2`, emits `merge_verdict: "unknown"` and
  `applicability: "unknown"`, writes only lightweight verifier/controller
  artifacts, and does not write `report.json` or run a head scan.
  `agents-shipgate verify --preview` is unchanged and still treats a missing
  config as an onboarding/relevance condition with exit `0`.
- `shipgate check --format agent-json` was removed. Use
  `shipgate check --format codex-boundary-json`; the output
  `schema_version` is now `shipgate.codex_boundary_result/v1`.
- The GitHub Action input `fail_on_decisions` was renamed to
  `fail_on_merge_verdicts`, with values from
  `blocked | human_review_required | insufficient_evidence | unknown |
  mergeable`.
- GitHub Action outputs derived only from `agent-result.json`
  (`agent_result_json`, `agent_decision`, `risk_level`, `audit_id`,
  `required_reviewers`, and `policy_snapshot_sha256`) were removed.
  New outputs include `verify_run_json`, `run_id`,
  `agent_controller_must_stop`, `agent_controller_stop_reason`, and
  `agent_controller_completion_allowed`.
- The runtime contract payload is now `contract_version: "9"`.
  It adds `primary_commands{}` so agents can discover the three prominent
  flows (`shipgate check`, `agents-shipgate verify`, and
  `shipgate audit --host`) without treating supporting/adoption commands as
  first-look guidance. `verify_local` remains in `commands{}` as a supporting
  compatibility command, not a promoted primary flow.
  Report JSON now uses `report_schema_version: "0.28"`. v0.28 moves
  policy-pack owner/reviewer/approval routing metadata to
  `findings[].policy_routing` so `Finding.evidence` stays limited to
  deterministic rule-match evidence. v0.27 remains the frozen schema that
  added policy-pack distribution metadata
  (`loaded_policy_packs[].{source,sha256,sha256_status,owner}`) over
  v0.26 evidence-gap rows and `suggested-inventory.json`.
- `agents-shipgate verify` writes
  `agents-shipgate-reports/agent-handoff.json`
  (`shipgate.agent_handoff/v1`), a compact projection for coding agents. It
  mirrors `report.json.release_decision.decision`,
  `verifier.json.merge_verdict`, and
  `verifier.json.agent_controller.completion_allowed`; it never computes a
  second verdict.

`report.json.release_decision.decision` remains the only release gate.
`verifier.json.merge_verdict` is the controller projection for agents and
PR automation; it is not a second release gate.

## What WILL NOT change in the `1.x` line

### CLI command surface

These commands and flags are stable across the `1.x` line. A deliberate
breaking change bumps `contract_version`, carries a migration note in this
file, and follows the deprecation cycle above.

| Command | Stable flags |
|---|---|
| `agents-shipgate scan` | `-c`, `--config`, `--out`, `--format`, `--ci-mode`, `--fail-on`, `--baseline`, `--diff-from`, `--changed-files`, `--no-plugins`, `--strict-plugins`, `--no-heuristics`, `--verbose`, `--workspace`, `--packet`/`--no-packet`, `--packet-format` |
| `agents-shipgate verify` | `--workspace`, `--config`, `--base`, `--no-base`, `--head`, `--ci-mode`, `--fail-on`, `--baseline`, `--baseline-mode`, `--diff-from`, `--authorization`, `--out`, `--format` (`text`, `json`), `--policy-pack`, `--no-plugins`, `--strict-plugins`, `--no-heuristics`, `--suggest-patches`, `--verbose` |
| `agents-shipgate authorization request` | `--receipt`, `--artifacts-root`, `--remote`, `--destination-ref`, `--expected-lease-oid`, `--out`, `--json` — builds an unsigned challenge only; never signs or approves it |
| `agents-shipgate authorization execute` | `--workspace`, `--receipt`, `--artifacts-root`, `--json` — guarded consumer; must be launched by a host-protected broker/runtime |
| `agents-shipgate evidence-packet` | `--from`, `--out`, `--format`, `--json` |
| `agents-shipgate scenario suggest` | `--from`, `--out` |
| `shipgate check` | `--agent`, `--workspace`, `--format` (`codex-boundary-json`), `--diff`, `--base`, `--head`, `--config`, `--policy` |
| `agents-shipgate init` | `--workspace`, `--write`, `--json`, `--claude-code` (v0.13+) |
| `agents-shipgate doctor` | `-c`, `--config`, `--workspace`, `--json`, `--verbose` |
| `agents-shipgate contract` | `--json` |
| `agents-shipgate preflight` | `--workspace`, `--config`, `-c`, `--changed-files`, `--diff`, `--capability-request`, `--base-preflight`, `--json` |
| `agents-shipgate explain` | `<check_id>`, `--no-plugins`, `--json` |
| `agents-shipgate explain-finding` (v0.12+) | `<fingerprint>`, `--from`, `--no-plugins`, `--json` |
| `agents-shipgate findings` (v0.20+) | `--from` (default: `agents-shipgate-reports/report.json`), `--provenance-kind`, `--include-suppressed`, `--json` |
| `agents-shipgate trigger` (v0.11+) | `--workspace`, `--changed-files`, `--diff`, `--base`, `--head`, `--manifest-present`/`--no-manifest-present`, `--user-requested`, `--list-rules`, `--json` |
| `agents-shipgate bootstrap` | `--workspace`, `--confidence`, `--no-ci`, `--no-apply`, `--json` |
| `agents-shipgate capability export` | `--config`/`-c`, `--out`, `--report-out`, `--report-copy`/`--no-report-copy`, `--json`, `--no-plugins`, `--verbose` |
| `agents-shipgate capability diff` | `--base`, `--head`, `--out`, `--json` |
| `agents-shipgate list-checks` | `--json`, `--no-plugins` |
| `agents-shipgate baseline save` | `-c`, `--config`, `--out`, `--owner` (v0.13+), `--reason` (v0.13+), `--expires` (v0.13+), `--apply-to-existing` (v0.13+) |
| `agents-shipgate baseline verify` (v0.11+) | `--baseline`, `--audit-log`, `--strict`, `--json`, `--verbose` |
| `agents-shipgate baseline status` (v0.13+) | `--baseline`, `--as-of`, `--require-owner`, `--require-expiry`, `--max-age-days`, `--json` — advisory exit `0` with no gate flags; any gate flag exits `20` on violations |
| `agents-shipgate fixture list` | `--json` |
| `agents-shipgate fixture run` | `<name>`, `--ci-mode`, `--out` |
| `agents-shipgate fixture copy` | `<name>`, `--to` |
| `agents-shipgate fixture verify` | `<name>` |
| `agents-shipgate mcp-serve` | no stable flags |
| `agents-shipgate self-check` | `--json` |
| `agents-shipgate agent handoff` | `--from`, `--report`, `--verify-run`, `--out`, `--json` |

### Provisional CLI command surface

[The report 1.0 contract](docs/report-1-0-contract.md#cli-exit-codes-and-control)
classifies org governance, the org evidence bundle, and `registry query` as
provisional. Their flags and payload schemas may change within `1.x`.

The table also lists `attest`, `shipgate audit --host`, and the other `registry`
commands. Their `1.x` classification awaits the owner's ruling in
[#1045](https://github.com/ThreeMoonsLab/agents-shipgate/issues/1045).

`agents-shipgate contract --json` and `.well-known/agents-shipgate.json` publish
the current schema versions for discovery. Each published schema file retains
its bytes. Changes to a published schema use a new version.
`report.json.release_decision.decision` remains the only release gate.

| Command | Current flags |
|---|---|
| `agents-shipgate attest` | `--from`, `--out`, `--redact`/`--no-redact`, `--config`, `--org-id`, `--repo`, `--service`, `--tier`, `--pr-number`, `--workflow-run-id`, `--actor`, `--merge-sha`, `--verify-run`, `--event-time`, `--source-url`, `--branch`, `--base-sha`, `--head-sha`, `--ci-context`, `--reviews`, `--json` |
| `agents-shipgate org status` | `--config`/`-c`, `--workspace`, `--baseline`, `--host-baseline`, `--as-of`, `--json` |
| `agents-shipgate org policy-packs` | `--config`/`-c`, `--workspace`, `--json` |
| `agents-shipgate org bundle` | `--config`/`-c`, `--workspace`, `--from`, `--out`, `--attestation`, `--registry`, `--as-of`, `--json` |
| `agents-shipgate registry ingest` | `--attestation`, `--observation`, `--capability-diff`, `--event-time`, `--workflow-run-id`, `--head-sha`, `--ci-context`, `--registry`, `--repo`, `--json` |
| `agents-shipgate registry query` | `--registry`, `--repo`, `--org-id`, `--service`, `--tier`, `--actor`, `--verdict`, `--capability-id`, `--trust-root-touched`, `--policy-weakened`, `--human-ack-required`/`--human-ack-not-required`, `--human-ack-satisfied`/`--human-ack-not-satisfied`, `--json` |
| `agents-shipgate registry report` | `--registry`, `--bypass`, `--drift`, `--control-map`, `--repo`, `--since`, `--until`, `--expected-interval-days`, `--out`, `--json`, `--fail-on-bypass`, `--fail-on-drift` |
| `agents-shipgate registry summary` | `--registry`, `--json` |
| `agents-shipgate registry verify` | `--registry`, `--json`, `--fail-on-issue` |
| `shipgate audit --host` | `--workspace`, `--host`, `--json`, `--out`, `--save-baseline`, `--baseline-file`, `--drift`, `--fail-on-drift` |

`agents-shipgate feedback export` is introduced in v0.11 for design-partner
feedback loops. Its current flags are `--from`, `--redact`/`--no-redact`,
`--out`, and `--json`. Treat the command and `feedback_schema_version: "0.1"`
payload as provisional during the v0.11 design-partner cycle; the schema file is
published so consumers can validate it, and any incompatible change must bump
`feedback_schema_version`.

### Agent-Native Protocol

`shipgate check --format codex-boundary-json` emits
`shipgate.codex_boundary_result/v2`, the stable local Codex-boundary
control schema generated at
[`docs/codex-boundary-result-schema.v2.json`](docs/codex-boundary-result-schema.v2.json).
Agents act on `control.state` and `control.next_action`; `decision` is a
diagnostic boundary outcome. Human approval, policy
waivers, baselines, severity downgrades, suppressions, and trace evidence are
not agent-repairable authority gaps.

Full PR verification uses `agents-shipgate verify`. The single
agent-controller artifact is
`agents-shipgate-reports/verifier.json`; it leads with
`control.state`, `execution`, `applicability`, `merge_verdict`,
`can_merge_without_human`, and `fix_task`. `verify-run.json` records stable run
identity and input hashes for reproducibility. `report.json` remains the
release-gate artifact.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Success. For `scan` and `verify`: no exit-`20` condition holds. Advisory mode with an empty resolved `fail_on` (the advisory default) therefore exits `0` on every decision, `blocked` included. Exit `0` is not merge permission. |
| `2` | Configuration, usage, catalog lookup or patch-payload error: the manifest is missing or invalid, an option or argument was rejected, a check id or fingerprint is unknown, or a patch is malformed (`config_error`, `config_already_exists`, `unknown_check_id`, `unknown_fingerprint`, `malformed_patch`), or a partial clone is missing the objects `diff` needs (`objects_missing`). Some commands also exit `2` instead of `3` on an input file they cannot read, among them `apply-patches --from`, `evidence-packet --from` (an invalid one too), `init --agent-instructions-kit`, `mcp audit --diff`, `preflight --host-baseline`, `registry report --control-map`, `scan --changed-files`, `scan`/`verify --policy-pack` and `trigger --changed-files`/`--diff`/`--detect-json`. |
| `3` | Input parse error (`input_parse_error`): a referenced input file or output path could not be read, parsed, validated or safely resolved (missing, malformed YAML or JSON, too large, or outside its allowed root, path traversal blocked). |
| `4` | Other Agents Shipgate error (`other_error`, `internal_error`), including a plugin or adapter failure under `--strict-plugins`, or an environment that cannot start Agents Shipgate at all (`environment_error`). |
| `5` | A requested write was refused and nothing was written. Only `apply-patches` exits `5`: when the report names no `manifest_dir`; when a patch target is not the Shipgate manifest inside `manifest_dir` and the workspace; or when a derived declaration meets a row the manifest already answers differently, two equally compatible rows naming the same tool, or a manifest that changed since the scan. Agent mode reports it as `other_error`. |
| `6` | Baseline integrity failure (v0.11+): `baseline verify --strict` reported `SHIP-BASELINE-INTEGRITY-MISMATCH`, so the baseline is not backed by its audit log. No other command exits `6`; `scan` keeps using `20` for a gate failure whatever its integrity mode. |
| `20` | Gate failure. `scan` and `verify` exit `20` when either holds. **(1) Either mode:** a `release_decision.blockers[]` entry or an active finding has a severity in the resolved `fail_on`. **(2) Strict mode only, with or without a `fail_on` match:** the decision is `blocked` or `insufficient_evidence`; the run has a semantic, binding or policy evidence gap (a non-zero `semantic_coverage.gap_count`, `binding_coverage.gap_count` or `policy_gap_count` under `release_decision.evidence_coverage`), even where a named concern makes the decision `review_required`; or an active finding sets `blocks_release`. The resolved `fail_on` is `--fail-on` when given, else the manifest's `ci.fail_on`, else the mode's default: none in advisory, `critical` in strict. With a base, `verify` floors each knob the command line leaves open (#1024): without `--fail-on`, it adds the base manifest's declared `ci.fail_on` to the resolved list for the exit code only, in either mode, even where the change's own list (which still sets the blockers and the verdict) leaves a severity out; without `--ci-mode`, it runs strict when the base declares strict. An active finding is unsuppressed, carries no `support` or a `support` with `policy_eligible: true`, and, when a baseline is loaded, is not baseline-matched. `fixture run` exits with the code of the `scan` or `verify` it runs, and `20` when a replay fixture's verifier result differs from the one it records; `fixture verify` on a replay fixture does the same. Other commands exit `20` only on their own conditions: `skill lint`, `skill security` and `skill review` when an unsuppressed finding has a severity in their `fail_on` (`--fail-on`, else the skill config's `policy.fail_on`, else `critical` and `high` under `--ci-mode strict`, else none); `fixture verify` when a fixture's summary or release decision differs from its checked-in golden; `org status`, an opt-in governance gate, when it reports a violation; and an opt-in gate flag, without which its command is advisory and exits `0`: `baseline status --require-owner`/`--require-expiry`/`--max-age-days` on a violation, `audit --host --drift --fail-on-drift` on host-grant drift or a baseline it cannot compare (both v0.13+), `registry report --fail-on-bypass` when it lists a bypass row, `registry report --drift --fail-on-drift` when a recorded comparison found drift or could not compare or the monitoring has a gap, and `registry verify --fail-on-issue` when the registry has an issue. |

Any other code is outside the contract. Exit `1` means the run ended on an uncaught internal error (a traceback, which is a bug to report) or was interrupted.

### Runtime contract JSON

`agents-shipgate contract --json` emits the installed CLI's local contract.
Only the JSON form is stable; human-readable output is informational and may
change in any minor release. The command is local-only: it does not scan a
workspace, write files, call tools, perform network checks, or look up releases.

Stable JSON fields:

- `contract_version` — version of the contract-command payload shape.
- `minimum_control_contract_version` — minimum contract version whose
  `AgentControl` state is authoritative; currently `"21"`.
- `cli_version` — installed Agents Shipgate version.
- `report_schema_version` — current report schema version from
  `ReadinessReport`.
- `packet_schema_version` — current packet schema version from
  `EvidencePacket`.
- `capability_lock_schema_version` — current stable capability lock schema
  emitted by `agents-shipgate capability export`.
- `capability_lock_diff_schema_version` — current stable semantic diff schema
  emitted by `agents-shipgate capability diff`.
- `capability_diff_schema_version` / `capability_diff_schema_path` —
  version and checked-in JSON Schema path for the advisory host comparison
  emitted by `agents-shipgate diff --json`.
- `application_comparison_schema_version` / `application_comparison_schema_path` —
  version and checked-in JSON Schema path for the advisory source comparison
  emitted by `agents-shipgate diff --application --json`.
- `capability_payload_schema_version` / `capability_payload_schema_path` —
  version and checked-in JSON Schema path of the frozen
  `shipgate.capability_payload/v1`, the payload whose `delta` view the `v1`
  capability delta attestation carries as `predicate.delta`.
- `capability_delta_attestation_schema_version` /
  `capability_delta_attestation_schema_path` /
  `capability_delta_predicate_type` / `capability_delta_attestation_artifact` —
  predicate body version, checked-in JSON Schema path, in-toto `predicateType`,
  and default artifact path of the capability delta attestation `verify`
  writes for a committed-tree subject. It gates nothing; see
  [the attestation specification](docs/capability-delta-attestation.md).
- `capability_payload_v2_schema_version` / `capability_payload_v2_schema_path` /
  `capability_delta_attestation_v2_schema_version` /
  `capability_delta_attestation_v2_schema_path` /
  `capability_delta_predicate_type_v2` / `capability_delta_attestation_v2_artifact`
  — the same six facts for `v2`, whose payload records also publish each tool's
  definition digests. `verify` writes the `v2` attestation beside the unchanged
  `v1` file.
- `preflight_schema_version` — current proactive preflight routing schema.
- `capability_standard_version` — current capability standard version.
- `governance_benchmark_catalog_schema_version` — current benchmark catalog
  schema version.
- `governance_benchmark_result_schema_version` — current benchmark result
  schema version.
- `attestation_schema_version` — schema version of the attestation
  `agents-shipgate attest` derives from `verifier.json`. The key is stable.
  The command's classification is [pending](#provisional-cli-command-surface).
- `registry_schema_version` — schema version of the rows in the local registry
  (`.agents-shipgate/registry.jsonl`) that `registry ingest` writes. Registry
  command results with a `registry_schema_version` field use the same version.
  The key is stable. `registry query` is provisional, and the other registry
  commands await classification. See
  [Provisional CLI command surface](#provisional-cli-command-surface).
- `org_evidence_bundle_schema_version` — schema version of the org evidence
  bundle `agents-shipgate org bundle` writes. The key is stable; the bundle it
  names is [provisional](#provisional-cli-command-surface).
- `host_grants_inventory_schema_version`, `host_grants_baseline_schema_version`,
  and `host_grants_drift_schema_version` — schema versions of the
  `shipgate audit --host` inventory, of the acknowledged baseline that
  `--save-baseline` writes (default `.agents-shipgate/host-grants.json`), and of
  the drift comparison that `--drift` prints and that `preflight` and
  `org status` embed as `host_grant_drift`. The keys are stable. The
  classification of `audit --host` is pending as described under
  [Provisional CLI command surface](#provisional-cli-command-surface).
- `external_integration_surfaces[]` — non-gating integration and research
  surfaces exposed by the contract. The list field is stable. Each surface it
  names keeps its own stability classification.
- `gating_signal` — always `release_decision.decision` in this contract.
- `agent_result_schema_version` — legacy local-agent protocol schema retained
  for compatibility with existing in-repo protocol and MCP surfaces. It is not
  emitted by `agents-shipgate verify`.
- `agent_result_schema_path` — checked-in JSON Schema path for that local
  legacy control object.
- `agent_result_control_fields[]` — ordered fields coding agents must switch on
  when reading the frozen legacy local-agent protocol.
- `agent_control_fields[]`, `agent_control_permissions[]`, and
  `agent_control_states[]` — current discriminated
  control contract vocabulary.
- `verifier_schema_version` — schema version for
  `agents-shipgate-reports/verifier.json`.
- `trigger_catalog_schema_version` — schema version of the published trigger
  catalog (`docs/triggers.json`) and, with it, of the run/skip verdict the
  evaluator emits.
- `verify_run_schema_version` — schema version for
  `agents-shipgate-reports/verify-run.json`.
- `verification_plan_schema_version`, `verification_unit_result_schema_version`,
  `verification_artifact_manifest_schema_version`, and
  `verification_receipt_schema_version` — schema versions of the
  content-addressed artifacts from a full `verify` run:
  `verification-plan.json` (the request), `verification-unit-result.json`
  (decision-free worker output), `verification-artifacts.json` (the manifest of
  emitted artifacts), and
  `verification-receipt.json` (the terminal receipt, written after the
  manifest). See
  [verification identity](docs/verification-reproducibility.md).
- `human_authorization_request_schema_version`,
  `human_authorization_schema_version`,
  `human_authorization_evaluation_schema_version`, and
  `human_authorization_trust_policy_schema_version` — v1 versions for the
  unsigned challenge, externally signed grant, fail-closed verifier result,
  and external trust policy.
- `human_authorization_trust_policy_default_path` — the fixed POSIX
  OS-account-home trust-policy path; `HOME` and `XDG_CONFIG_HOME` do not
  redirect it.
- `human_authorization_schema_path` — checked-in schema family path for those
  four authorization objects.
- `human_review_request_schema_version` / `human_review_request_schema_path` /
  `human_review_request_artifact` — schema version, checked-in JSON Schema path,
  and default artifact path for
  `agents-shipgate-reports/human-review-request.json`, the optional unsigned
  review question `verify` can publish. It grants no permission; see
  [the request contract](docs/human-review-request.md).
- `human_review_decision_schema_version`,
  `human_review_evaluation_schema_version`, and
  `human_review_decision_schema_path` — schema versions for an externally signed
  review decision and its read-only applicability evaluation, and the
  checked-in schema family path for both. They are integration surfaces, not
  CLI outputs; see [the decision contract](docs/human-review-decision.md).
- `agent_handoff_schema_version` — schema version for
  `agents-shipgate-reports/agent-handoff.json`.
- `agent_handoff_schema_path` — checked-in JSON Schema path for the handoff
  artifact.
- `agent_handoff_artifact` — default emitted handoff artifact path.
- `codex_boundary_result_schema_version` — schema version emitted by
  `shipgate check --format codex-boundary-json`, a deprecated format (see
  `deprecated_surfaces{}`).
- `agent_boundary_result_schema_version` / `agent_boundary_result_schema_path`
  — schema version and checked-in JSON Schema path for `shipgate check --format
  agent-boundary-json`, the local-boundary result for Codex, Claude Code, and
  Cursor.
- `deprecated_surfaces{}` — deprecated output formats the contract names, each
  mapped to a one-line deprecation note. It names `codex-boundary-json`, a
  compatibility projection kept through `1.x`; use `agent-boundary-json`. It is
  not a full deprecation registry: deprecated check IDs, for example, are
  published by `list-checks`. A listed format still works, but it is
  deprecated, not informational: do not build a new consumer on it.
- `current_control_schema_version` / `current_control_schema_path` /
  `current_control_artifact` — schema version, checked-in JSON Schema path, and
  default artifact path for `agents-shipgate-reports/current-control.json`, the
  one atomic entry point naming the control identity that is current.
- `agent_control_schema_version` / `agent_control_schema_path` /
  `agent_control_budget_bytes` — schema version, checked-in JSON Schema path,
  and published size budget in bytes for the compact `shipgate.agent_control/v1`
  control envelope. The budget is a target that representative output meets, not
  an enforced maximum: a long `required_reviewers` list or an unusually long
  exact command may exceed it, and neither is truncated to fit. The envelope is stdout only: it is emitted by `verify
  --format control`, `check --format agent-control-json`, and `agents-shipgate
  agent control`, and is never written to the reports directory. It is a
  projection of the authoritative control state and never gates independently
  of `release_decision.decision`.
- `agent_refresh_triggers[]` — the boundaries at which a consumer must re-read
  `current_control_artifact` before acting. A control state cached across any of
  them is not authority.
- `current_control_fallback_read_order[]` — documented read order for consumers
  built before the pointer existed. Its absence is evidence of an older
  producer, never permission to act on a cached decision.
- `agent_read_order[]` — cross-artifact machine read order for coding agents:
  `current-control.json` first (`current_control_id`, `lifecycle_state`,
  `control.state`), then `verification-receipt.json`,
  `agent-handoff.json.control.state`, then `verifier.json.control.state`,
  `verify-run.json`, then
  `report.json.release_decision.decision`.
- `agent_interface_operations[]` — stable verification-operation vocabulary
  for the handoff artifact only. Authorization `request` and `execute` are
  entries in `commands{}`; they are not handoff operation enum values.
- `exit_code_policy{}` — stable machine-readable exit-code meanings for
  agent-facing commands.
- `mcp_tools[]` — read-only MCP tool names exposed by `agents-shipgate
  mcp-serve`.
- `manual_review_signals[]` — stable report/packet fields an agent should read
  when surfacing human review work.
- `primary_commands{}` — the prominent flow map for local boundary checks, PR
  verification, and host-grant audits. Values promote `shipgate check`,
  `agents-shipgate verify`, and `shipgate audit --host`; local verify remains
  available under `commands{}`.
- `commands{}` — compatibility/supporting commands for local `shipgate check`
  control, preview, default local agent workflow install, local verify, PR
  verify, and contract introspection.
- `default_paths{}` — default manifest, report directory, and local contract
  paths used by generated downstream agent instructions.
- `artifacts{}` — stable report artifact paths an agent should inspect first.
- `verifier_read_order[]` — ordered field path list for `verifier.json`.
- `merge_verdicts[]` — stable verifier verdict vocabulary.
- `release_decisions[]` — stable release-gate decision vocabulary.
- `do_not_auto_assert[]` — authority/evidence categories an agent must not
  synthesize to make a gate pass.

Package versions and schema versions are intentionally separate contract
counters. `agents-shipgate` may bump `report_schema_version`,
`baseline_schema_version`, or `packet_schema_version` inside a package release
when the JSON contract changes. Consumers that need a specific report or packet
shape should check `agents-shipgate contract --json` instead of inferring schema
support from the package version alone.

Signal paths use dotted notation; `[]` denotes an array field.

### Preflight JSON fields (stable)

`agents-shipgate preflight --workspace . --plan - --json` is the primary
proactive, static-only planning surface for coding agents. Legacy shorthands
such as `--changed-files`, `--diff`, and `--capability-request` remain
compatible. Preflight does not inspect runtime tool calls, start an MCP server,
or claim merge safety. `release_decision.decision` remains the only release gate.

The stable top-level fields in the v0.3 preflight result are:

- `preflight_schema_version` — currently `"0.6"`.
- `control` — preflight's own operational projection: `planning_only`,
  `agent_action_required` or `human_review_required`, with every permission
  `false`. Through `0.5` it was the shared `AgentControl`; see
  [the migration note](#planning-only-preflight-610).
- `workspace` and `config` — resolved workspace and manifest path context.
- `protected_surfaces[]` — canonical trust-root surfaces with `kind`, `pattern`,
  `scope_type`, `present`, and `present_paths`.
- `forbidden_file_edits[]` — standing whole-file deny-list for autonomous
  agents; this is not a general allow-list.
- `forbidden_actions[]` — shortcuts agents must not take to clear a gate.
- `required_evidence[]` — deterministic evidence requirements for a
  `--capability-request` high-risk action proposal.
- `changed_files[]` and `protected_surface_touches[]` — optional path review
  projection from `--changed-files` and/or `--diff`. A touch's existing
  `requires_human_review` flag may be false only for a resolvable, append-only
  proposal that adds valid built-in `tool_sources` coverage without changing
  any other manifest value or existing source row.
- `requires_human_review` — true when a requested protected touch requires
  pre-edit human routing or the plan lacks high/critical required evidence.
- `policy_snapshot_hash`, `trust_root_graph_hash`, and `trust_root_graph` —
  deterministic hashes/projection for policy and trust-root drift review.
- `policy_drift` and `trust_root_graph_diff` — populated when
  `--base-preflight` is supplied.
- `first_next_action` — compatibility mirror of `control.next_action`.
- `notes[]` — non-gating diagnostics such as missing manifest context.
- `signals[]` — deterministic rows with `id`, `kind`, `severity`, `actor`,
  `subject`, `path`, `reason`, `recommendation`, and `related_command`.
- `requires_verify`, `verification_command`, and `allowed_next_commands[]` —
  verifier routing hints only; they are not merge verdicts.
- `plan_summary` — deterministic counts for the supplied plan and resulting
  signals.
- `host_grant_drift` — optional host-grant drift payload when a host baseline
  is present or explicitly supplied.

Preflight distinguishes proposal authorship from approval. A coding agent may
author the exact coverage-increasing manifest proposal described above and is
then routed to `verify`; path-only plans, custom adapters, `trust`/`optional`
fields, source edits/removals/reordering, non-contained or symlinked paths, and
mixed manifest changes remain human-routed. The exception never asserts
action effect, authority, binding, policy, or approval evidence. The resulting
`shipgate.yaml` diff is still a protected-surface change, and committed
verification continues to require human review before merge or execution.

### JSON report fields (stable)

In `agents-shipgate-reports/report.json`, the following are guaranteed:

- `report_schema_version` — frozen at `1.0`. Bumps minor on additive changes; a breaking change needs a new major, which restarts the freeze. The `0.43 → 1.0` promotion was itself additive-empty: the two schemas are byte-identical apart from `$id`, `title` and this constant. See [`docs/report-1-0-contract.md`](docs/report-1-0-contract.md)
- `release_decision.{decision, reason, blockers, review_items, evidence_coverage, baseline_delta, fail_policy}` (v0.8+)
- `release_decision.evidence_coverage.semantic_coverage.{total_actions, pass_eligible_actions, gap_count, review_concern_count, reason_counts}` (v0.29+) — zero-tolerance semantic pass coverage. It is derived from normalized action assessments and contributes directly to the release decision; it is not suppressible or baseline-able.
- `release_decision.evidence_coverage.semantic_coverage.declaration_questions.{total, answered, open, open_by_dimension, open_questions[]}` (v0.37+) — the same action surface counted as a questionnaire. A *question* is one `(action, dimension)` a reviewed `action_surface.actions` row has to answer; only `effect` and `authority` are counted, and an action whose effect the scan established by itself never enters `total`. `answered` counts dimensions that gap when the same action is re-resolved without its declaration, so it can neither credit a declaration nobody needed nor be raised by restating what the scan already knew. `total == answered + open`, `open_by_dimension` sums to `open`, and `open_questions[]` is the answer order (highest-acting action first, `effect` before `authority`), joining to `evidence_gaps[]` on `(subject_kind, subject_id)`. Purely a projection: no branch of the release decision reads it, and its ordering cannot change a verdict. v0.38 restates the unit as *one blank a reviewer fills*: `open_questions[].answer_path` names the manifest block that answers the question, and actions answered by the same block are one question. `open_questions[].subject_kind` (`action` | `tool_source`) says which id space `subject_id` is in — an authority question every action of a source shares is answered in that source's `tool_sources[].authority` block, so it is asked, counted, and rendered once. v0.41 adds `open_questions[].authorable_by`, the conjunction of the same tag on every `evidence_gaps[]` row the question folds: a block whose effect the scan can propose but whose authority it cannot is still a human's edit.
- `release_decision.evidence_coverage.policy_gap_count` and `policy_evidence_gaps[]` (v0.33+) — zero-tolerance policy-applicability gaps for heuristic-only, mixed, unknown, or conflicting predicates. They remain outside Findings and cannot be suppressed, baselined, acknowledged, severity-overridden, or hidden by `--no-heuristics`.
- `release_decision.{static_analysis_only,runtime_behavior_verified,static_verdict_disclaimer}` (v0.29+) — explicit machine boundary for every verdict. Current emitted values are `true`, `false`, and the canonical disclaimer that the static scan did not execute the agent or prove runtime behavior, tool routing, credential enforcement, or safety.
- `release_decision.evidence_coverage.evidence_gaps[]` (v0.26+; semantic gap kinds added v0.29) — deterministic, human-routed remediation rows. v0.29 adds `incomplete_surface`, `missing_effect_evidence`, `inferred_effect_only`, `conflicting_effect_evidence`, `missing_authority_evidence`, `partial_authority_evidence`, `conflicting_authority_evidence`, and `invalid_semantic_annotation`, plus next-action kinds `declare_action_effect`, `declare_action_authority`, `provide_complete_inventory`, and `resolve_semantic_conflict`. Semantic declaration placeholders always carry `suggested_patch_kind="manual"`, `auto_apply=false`, and `requires_human_review=true`; they never enter `apply-patches`. v0.36 adds `declaration_below_inferred_evidence` — a declaration weaker than the (non-policy-eligible) evidence inferred for the same action. It routes to `resolve_semantic_conflict` and is closed either by raising the declared effect or by adding `action_surface.actions[].override` (`evidence` + `reason`), which keeps the action pass-eligible and records one acknowledged review concern. Each acknowledgement is also emitted as a row in `release_decision.evidence_coverage.semantic_coverage.acknowledged_overrides[]` (v0.36+) naming the action, both readings, the hint source, any source evidence that agrees, and the reviewer's evidence and reason — the packet's §1 and the PR comment render it, because a count is not a review surface. The acknowledgement is consumed by policy applicability as well, so applying it reaches the review route rather than trading one gap for another. v0.37 adds `next_action.observed_readings[]` (`{effect, sources[], observed}`) on effect rows — the distinct readings this scan's non-declaration evidence supports — and, where those readings support one conservative answer, `next_action.declaration_template` carries that answer **pre-filled** instead of a `<REVIEW_REQUIRED>` blank. A pre-filled value is a proposal, not an assertion: it is drawn from the closed `ActionEffect` vocabulary and never from source content, it is never weaker than any reading, and it is offered only where something was observed — a protocol default, or a heuristic reading of `read`, keeps the blank. `suggested_patch_kind`, `auto_apply`, and `requires_human_review` are unchanged, and nothing applies a template: only a reviewed edit to the manifest makes any of it operative. v0.37 also re-routes `partial_authority_evidence`: it is raised when the *source's* authority evidence is ambiguous or incomplete, and the resolver preserves it whatever the manifest declares ("reviewed authority cannot replace ambiguous or incomplete source authority alternatives"). Its `next_action.kind` is therefore `provide_source` with no declaration template, rather than a `declare_action_authority` block that could not close the row it was printed on. It is excluded from `declaration_questions` for the same reason. v0.38 adds `subject_kind` (`action` | `tool_source`, default `action`) to every row: a `missing_authority_evidence` row for actions whose source is configured in `tool_sources[]` is emitted **once for the source**, with `subject_kind: tool_source`, a `why` naming how many actions wait on it, `next_action.path` pointing at `shipgate.yaml#tool_sources[id=…].authority`, and a `declaration_template` that is a `tool_sources` entry (its `scopes` live inside the `authority` mapping, because a source has no sibling permission list). `next_action.kind` stays `declare_action_authority` — it names the claim being asked for, which no agent may assert on a human's behalf, and the contract's `do_not_auto_assert[]` is keyed on exactly that. Conflicts stay per action: `conflicting_authority_evidence` is raised about one action whose published evidence disagrees with the reviewed block, and only a reader of that action can say which of the two is wrong. **v0.41 adds `next_action.authorable_by`** (`coding_agent` | `human`, default `human`) — who may write the *first draft* of the answer. It is `coding_agent` only where the scan filled every blank in `declaration_template` **and** the gap kind is not one that asks a person to look again (`declaration_drift` restates a confirmed answer beside a moved pin and stays `human`, because an agent re-stamping the pin would close the request the row exists for). Such a row also carries `suggested_patch_kind: "declare_action"` and a `next_action.patch` that is *exactly* the template, split into the keys naming the action and the fields written — the schema rejects any other pairing, and `target_path` is relative to `manifest_dir` so the row reads the same in the packet, the SARIF file, and a cached base scan. `auto_apply` stays `false` and `requires_human_review` stays `true` on every row: the manifest is the trust root, so a declaration reaches the gate only through a human merge whoever typed it. The patch is outside `apply-patches --kinds` by default and is applied by the `confirm_declarations` control route that proposes it.
- `release_decision.fail_policy.{ci_mode, fail_on, new_findings_only, would_fail_ci, exit_code}`
- `release_decision.blockers[].{id, fingerprint, check_id, severity, title, baseline_status, blocks_release, capability_refs, capability_trace_refs}` and `release_decision.review_items[].{id, fingerprint, check_id, severity, title, baseline_status, blocks_release, capability_refs, capability_trace_refs}` (reference-only — both arrays share the same item shape; full Finding payload is in `findings[]`; `capability_refs` is v0.24+ audit metadata and is empty when no capability-policy subject matched; `capability_trace_refs` is v0.25+ local trace-evidence audit metadata and is empty when no local trace row matched)
- `capability_facts[].{id, tool_name, source_type, source_ref, capability, risk_tags, auth_scopes, owner, included_reason, control_status, related_findings}` (v0.9+)
- `capability_facts[].semantic_assessment` and `action_surface_facts.actions[].semantic_assessment` (v0.29+) — the normalized static claims, issues, conservative effect, authority mode, and pass-eligibility bit consumed by the gate. The action effect, capability effect, and assessment conservative effect must agree.
- `declared_intentions[].{id, kind, text, source, intent_tags}` (v0.9+)
- `misalignments[].{id, kind, severity, tool_name, capability_refs, intention_refs, finding_refs, policy_requirement, gap, release_implication}` (v0.9+)
- `release_consequence.{decision, summary, blocker_misalignment_count, review_misalignment_count, fail_policy}` (v0.9+)
- `suggested_scenarios[].{id, scenario_type, title, given, expected_control, source_misalignments, source_findings}` (v0.9+)
- `tool_surface_facts.{tools, scopes, controls, policies}` (v0.10+) — deterministic current facts used for static tool-surface comparison
- `tool_surface_diff.{enabled, base, summary, tools, high_risk_effects, scopes, controls, metadata_changes, policy_drift, finding_deltas, notes}` (v0.10+) — lower-level explanatory diff data only; it never changes `release_decision.decision` or exit behavior by itself
- `summary.{critical_count, high_count, medium_count, low_count, info_count, suppressed_count, status, human_review_recommended}`
- `findings[].{id, fingerprint, check_id, severity, category, title, recommendation, suppressed}`
- `findings[].tool_name` (string or null)
- `findings[].source.{type, ref, location}` (when available)
- `findings[].source.{path, start_line, end_line, start_column, pointer}` (v0.11+) — minimal source provenance for the common tool-source loaders (OpenAPI, MCP, OpenAI tool artifacts, Anthropic tool artifacts). Optional and additive: keys are emitted only when the loader populates them. Reviewers can use `path` + `start_line` to jump to evidence; `pointer` is an RFC 6901 JSON pointer into the source file. JSON inputs do not carry line numbers in v0.11.
- `findings[].agent_action` (v0.12+) — deterministic projection of `patches`, `autofix_safe`, and `requires_human_review`. Enum: `auto_apply | propose_patch_for_review | escalate_to_human | suppress_with_reason | informational`. The first four cover the actionable cases; `informational` covers suppressed findings or non-actionable advisories. `suppress_with_reason` is reserved for future check classes that explicitly mark themselves as suppressible — the v0.12 deterministic projection does not emit it. New consumers should read `agent_action` first and treat the underlying flags as advisory.
- `agent_summary.{verdict, headline, blocker_count, review_item_count, auto_appliable_patches, needs_human_review, first_recommended_action}` (v0.12+) — top-level deterministic projection of `release_decision` + per-finding `agent_action`. Lets a coding agent read one block instead of traversing arrays. `first_recommended_action` is `{kind: "command" | "info", command: string | null, why: string}`; the `command` form carries an actual CLI invocation, the `info` form is a "surface this to the user" hint. Same inputs always produce the same output; this block cannot disagree with the underlying `release_decision` and `findings[].agent_action`. Two narrower evidence-gap guarantees (v0.16+), stated at the scope they actually hold: (a) when `release_decision.decision` is `insufficient_evidence` **and** at least one `evidence_coverage.evidence_gaps[]` row is *addressable*, `release_decision.reason`, the short-form `Improve evidence:` line, and `first_recommended_action.why` name the same selected row and the same target or command; (b) on **every** verdict, `first_recommended_action.why` never says "no machine-applicable fix is available" while any gap is addressable. A row is **addressable** when `next_action.path` contains at least one character that actually renders (whitespace, controls, and Unicode Default_Ignorable code points render as nothing) **or** `next_action.command` is publishable exactly as authored — a command carrying any control, bidi, or invisible code point, or any whitespace other than U+0020, is suppressed rather than rewritten. Rendering escapes line-breaking and bidi characters as `<U+XXXX>` and never deletes anything; paths and commands are additionally never whitespace-folded. Outside (a) the three surfaces intentionally differ — on `insufficient_evidence` with no addressable gap the reason keeps threshold wording, and under `review_required` the reason stays severity-driven — so consumers must not infer alignment there; see [`docs/agent-contract-current.md`](docs/agent-contract-current.md#read-these-first-for-release-gating). `evidence_coverage.source_warning_count` stays the raw loader-warning count that feeds the `insufficient_evidence` threshold; rendered surfaces (`report.md`, `packet.md`/`packet.html`, CLI `--verbose`, `verify`'s fix-task remedies) group warnings of a recognized mechanism for readability without changing it.
- `codex_plugin_surface.{plugins, marketplaces, skills, apps, mcp_server_stubs, hook_stubs, mcp_inventory_files, component_path_issues, warnings}` (v0.13+) — static Codex plugin package and marketplace facts. Only explicit MCP inventory tools enter `tool_inventory[]`; apps, hooks, skills, and MCP server declarations stay in this surface block.
- `findings[].provenance_kind` (v0.15+) — records *how a finding was produced*; independent of `confidence`, which records how *sure* we are. It is a reviewer triage/filter signal only: it never changes `release_decision`, severity, fingerprints, baselines, or CI exit behavior. Use `agents-shipgate findings --from agents-shipgate-reports/report.json --provenance-kind keyword_heuristic,regex_heuristic,runtime_trace --json` to filter active findings by provenance class. Enum: `static_declaration | ast_extraction | keyword_heuristic | regex_heuristic | policy_pack | runtime_trace`. `static_declaration` covers manifest, MCP, OpenAPI schema facts, and declarative framework inputs like ADK YAML agent configs or LangChain/CrewAI inventory JSON files — high-trust structural data. `ast_extraction` covers findings against Tools parsed from user Python source by a framework extractor (LangChain function/structured tools, CrewAI function/class tools, ADK Python toolsets); these are subject to extraction error and agents that distrust AST quality can filter them as a class. Framework checks that fire against both AST-extracted and declaratively loaded tools (ADK's per-tool checks) pick the label per tool from `tool.source_type`. `keyword_heuristic` covers token-list matches (broad scope, read-only prompts, free-text parameter names); `regex_heuristic` covers regex matches (secrets, prompt injection); `policy_pack` covers findings emitted by externally loaded policy packs; `runtime_trace` covers findings derived from declared local trace artifacts. Built-in checks set the value via the required kwarg on the `tool_finding`/`agent_finding` helpers; third-party plugin checks that construct `Finding(...)` directly and omit the field are coerced to `static_declaration` by `annotate_remediation` so the wire schema stays satisfied. Required + non-nullable on the wire; the field is Python-Optional only so older v0.12/v0.13 reports loaded by `explain-finding` and minimal synthetic test fixtures keep working.
- `findings[].blocks_release` (v0.16+) — explicit release-policy blocking bit. Starting in v0.33, a policy may set it only when `finding.support.blocking_eligible=true`; rule metadata cannot upgrade underlying evidence.
- `findings[].support` (v0.33+) — typed predicate status, effective confidence, policy/block eligibility, stable claim IDs, evidence bases, predicate rows, and `support_hash`. Finding fingerprints remain unchanged; baseline v0.8 separately requires an equal support hash for supported findings.
- `findings[].capability_refs` and optional `findings[].capability_policy_evidence` (v0.24+) — capability-native policy evidence for built-in policy checks and policy packs. `capability_refs` is required + always present (empty when no capability-policy subject matched). `capability_policy_evidence` is nullable and carries the matched capability identity, effect, authority, controls, hashes, matched predicates, and source provenance when present. These fields are explanatory only: they are not finding fingerprint inputs, do not affect baselines, and do not introduce a second gate.
- `findings[].policy_routing` (v0.28+) — optional policy-pack owner, reviewers, and approval-routing metadata. It is non-enforcing reviewer/audit metadata: it is not part of `Finding.evidence`, does not affect fingerprints, suppressions, baselines, `blocks_release`, or `release_decision`. Policy-pack `match` predicates and `block: true` remain the only policy-pack inputs that affect findings and release gating.
- `findings[].capability_trace_refs` and top-level `capability_runtime_evidence` (v0.25+) — opt-in local trace/provenance evidence linked to `CapabilityFactV1`. Trace refs are required + always present on findings (empty when no local trace row matched). The top-level block carries deterministic summary counts, matched/unmatched trace rows, source provenance, and notes. It is explanatory only: it is not a finding fingerprint input, does not affect baselines or run IDs, does not change capability lock export/diff schemas, and does not introduce a second gate.
- `action_surface_facts.actions[]` (v0.16+) — deterministic current action snapshot: action id, operation, effect, normalized risk tags, scopes, approval policy, safeguards, evidence, input fields, and stable hashes.
- `action_surface_diff.{enabled, base, summary, added, removed, modified, notes}` (v0.16+) — reviewer-facing delta for what the agent can do vs. a prior report or v0.4 baseline. Policy findings derived from this diff can set `findings[].blocks_release=true` and affect `release_decision.decision` and strict-mode exit behavior.
- `release_decision.contribution_rules[].{finding_id, fingerprint, check_id, category, rule, rationale}` (v0.17+) — deterministic per-finding audit of how each finding contributed to the release decision. Required + always present. Exactly one row per `report.findings` entry, including suppressed findings. v0.33 adds `rule="unsupported_evidence"`, always with `category="excluded"`, for typed support that is not policy-eligible.
- `baseline.{matched_count, new_count, resolved_count, path}` (when `--baseline` is used)
- `tool_inventory[].{name, source_type, source_ref, risk_tags, auth_scopes, owner, confidence}`
- `loaded_policy_packs[].{id, name, version, path, source, sha256, sha256_status, owner, rule_count}` (v0.27+) — deterministic policy-pack distribution and ownership metadata for organization audit. `sha256_status` is `"verified"` when a manifest pin matched and `"unpinned"` otherwise. Hash mismatch still fails closed during pack loading, for an `optional: true` pack too (#1030): `optional` tolerates a pack that does not exist, never one that fails its pin or does not load. This metadata never introduces a second release verdict.
- `loaded_plugins[].{name, value, distribution, version, check_id}`
- `loaded_plugins[].{validation_status, validation_errors, runtime_errors}` (v0.17+ / M5; `dynamic_default_not_supported` added v0.18) — plugin validation provenance, required + present on every entry. `validation_status` is one of `valid | load_failed | bad_signature | bad_metadata | dynamic_default_not_supported | id_collision | bad_floor`; the two error lists are always present and empty for clean plugins. Invalid plugins still appear in this array (with `check_id: null` for entries that failed before metadata parsing), so reviewers can see what was skipped without reading scanner logs. Plugin findings whose `check_id` does not match the declared metadata are dropped at runtime and recorded under `runtime_errors`. `dynamic_default_not_supported` (v0.18+) rejects plugins declaring `AGENTS_SHIPGATE_METADATA.dynamic_default=True` — plugins have no path to wire into `core/dynamic_defaults.py`'s aggregator, so a swing check would never receive a manifest-effective default and would be silently bypassable.
- `policy_audit.severity_overrides_applied[].{check_id, default_severity, applied_severity, manifest_path, reason, tier_crossed, direction, expires}` (v0.17+ / M1) — top-of-report audit envelope for severity overrides applied during scan. Always present on emitted scans (empty when no overrides applied); required + non-nullable on the wire. `direction` is one of `downgrade | upgrade | same`. `tier_crossed=true` indicates the override crossed a severity tier boundary (critical / high / medium-low); tier-crossing downgrades require a matching `checks.acknowledge_overrides` entry, which is reflected in `reason`. `expires` is an ISO-8601 date carried from the matching acknowledgement (or the rich-form override entry); on/past this date the manifest fails to load with exit 2. Verify computes the hard-expiry date as the later of its wall-clock date and the content-bound `evaluation_date`; commit timestamps can never extend trust.
- `privacy_audit.{enabled, rules_version, sensitive_field_inventory_version, redacted_occurrence_count, redacted_paths, output_surfaces, notes}` (v0.18+) — top-level audit envelope proving the default-on privacy layer ran before public artifacts were emitted. `redacted_paths[]` contains `{path, count, kinds}` aggregate rows only; it never includes raw values or raw-value hashes. Redaction is best-effort pattern/key based and does not claim complete secret-scanner coverage.
- `reviewer_summary.{verdict, headline, tool_surface_changes, capability_misalignments, action_surface_changes, evidence_matrix_gaps, severity_overrides_applied, severity_overrides_tier_crossed, privacy_redactions, baseline_integrity_issues, first_recommended_surface}` (v0.20+) — top-level deterministic projection of the reviewer lens surfaces and audit envelopes; the reviewer-side parallel to `agent_summary`. Required + always present on emitted scans (mirroring the `agent_summary` contract). `verdict` mirrors `release_decision.decision` and is added/removed in lockstep with `AgentSummary.verdict` and `ReleaseDecisionStatus`. `first_recommended_surface` is `{kind, name, path, why}` where `kind` ∈ `{release_decision, lens, audit, evidence_matrix}` and `name` ∈ `{tool_surface_diff, capability_intent_diff, action_surface_diff, evidence_matrix, policy_audit, privacy_audit, baseline_integrity, release_decision}`; the pointer is `null` only when verdict is `passed` AND every count above is zero. The priority order encoded by `first_recommended_surface` is documented in [`docs/agent-contract-current.md`](docs/agent-contract-current.md). Same inputs always produce the same output; this block cannot disagree with the underlying lens/audit data.
- `heuristics_filter.{enabled, excluded_provenance_kinds, filtered_finding_count, filtered_by_kind}` (v0.21+) — top-level audit envelope describing the `--no-heuristics` CLI filter pass. Required + always present on emitted scans regardless of whether the flag was set (envelope shape is stable). When `enabled` is `False` the count fields are zero and no findings have been mutated by the filter. When `enabled` is `True`, every finding whose `provenance_kind` is in `excluded_provenance_kinds` has been marked `suppressed=True` with `suppression_reason="filtered by --no-heuristics"` BEFORE the release decision is built — those findings remain in `findings[]` for transparency but no longer gate release. `excluded_provenance_kinds` is the stable list `["keyword_heuristic", "regex_heuristic"]` (the only two `ProvenanceKind` values describing token/regex matches; `static_declaration`, `ast_extraction`, `policy_pack`, and `runtime_trace` are never filtered). The filter never un-suppresses a finding; manifest-driven suppression reasons are preserved verbatim when they overlap with the filter (the envelope still counts the overlap so reviewers see the filter's effective scope).
- `verifier_summary.{verdict, by_severity, by_reason_code, capability_delta_summary, protected_surface_touched, policy_weakened, human_ack_required, human_ack_satisfied, top_reason_codes}` (v0.22+) — top-level **composition** for the AI-coding-workflow verifier; the controller-facing one-fetch surface. Required + always present on emitted scans. Derives no independent verdict: `verdict` mirrors `release_decision.decision` and moves in lockstep with `AgentSummary.verdict` / `ReviewerSummary.verdict` / `ReleaseDecisionStatus`. `by_severity` / `by_reason_code` are active-finding histograms (the complete per-code map); `capability_delta_summary` (`{added, removed, broadened, narrowed}`) equals the `capability_change` member-list lengths by construction; `top_reason_codes[]` is the ranked top-five highlight (`{reason_code, count}`, ranked severity desc → count desc → code asc — the full set stays in `by_reason_code`). This block cannot introduce a finding-independent blocker.
- `capability_change.{enabled, added, removed, broadened, narrowed}` (v0.22+; semantic metadata v0.23+) — diff-derived capability delta projected over `action_surface_diff` / `tool_surface_diff`. Required + always present (`enabled: false` with empty lists when no base diff is available). Each member is `{id, direction, subject_kind, tool, action, scope, before_scope, after_scope, before_capability_id, after_capability_id, changed_hashes, semantic_direction, semantic_changes, risk_tags, release_impact, provenance_kind, confidence, rationale, related_finding_ids}`; member lists are sorted by `(subject_kind, tool, action, scope, id)`. A reviewer-facing projection — it never gates on its own.
- `protected_surface_changes[]` (v0.22+) — list of touched release trust roots, each `{path, kind, glob, related_finding_ids}`, sorted by `(kind, path)`. Derived from active `SHIP-VERIFY-*` findings, so every `related_finding_ids` entry resolves to a real `findings[]` id and the rollup cannot disagree with the gate. Always present (empty `[]` on a plain scan or when no trust root is touched).
- `effective_policy.{ci_mode, fail_on, suppressed_check_ids, waiver_scopes, severity_overrides, baseline_integrity_mode, baseline_fingerprints, ci_gate_present}` (v0.22+) — normalized (not text-diff) snapshot of the release-policy surface for base-vs-head weakening comparison. Required + always present. Every list/dict is emitted sorted (`fail_on` by severity tier rank) for byte-stable output; derived from the manifest **as declared on disk** plus accepted-debt fingerprints. `--ci-mode` / `--fail-on` override the run — top-level `ci_mode` / `fail_on` and the exit code — and are deliberately excluded here, so this block is a function of the tree alone and a base-vs-head weakening comparison never reads one side's invocation flags as the other side's policy.
- `human_ack.{required, satisfied, acks, outstanding}` (v0.22+) — declared human-acknowledgement state. Required + always present (default `required=false`, `satisfied=true`, empty lists). Within the static boundary, acknowledgement is declared evidence only — never inferred. A trust-root weakening (`SHIP-VERIFY-POLICY-WEAKENED`, `-POLICY-BASE-ABSENT`, `-CI-GATE-REMOVED`, `-BASELINE-OR-WAIVER-EXPANDED`) makes a surface `required`; `satisfied` only when a matching `human_ack` entry exists in `shipgate.yaml`. `acks[]` are `{owner, reason, affected_surface, expires, source}`; `outstanding[]` lists required-but-unacknowledged surfaces. The ack section lives in `shipgate.yaml` (a trust root) so adding one trips `SHIP-VERIFY-TRUST-ROOT-TOUCHED`.

During `0.x`, secondary projections are supporting/provisional even when their
field shapes are documented for additive compatibility. CI gates on
`report.json.release_decision.decision`; PR controllers use
`verifier.json.control.state`, `execution`, `applicability`, and
`merge_verdict`.
`reviewer_summary`, `verifier_summary`, `capability_review`, runtime
trace/evidence fields, Release Evidence Packets, and non-gating capability diff
projections are explanatory surfaces, not independent policy engines.

### Privacy and redaction

Reports, packets, SARIF, Markdown, GitHub step summaries, `explain-finding`
payloads, and JSON logs are redacted by default. The sanitizer runs locally and
does not upload artifacts. Redaction uses the shared rules in
`agents_shipgate.core.privacy` and the report-field inventory in
[`docs/report-sensitive-fields.json`](docs/report-sensitive-fields.json).
False positives are allowed in favor of privacy; local routing metadata such as
source paths, JSON pointers, and scopes remains structurally present with only
secret-like substrings replaced.

`privacy_audit.rules_version` names the rule set, and moves whenever a rule
starts redacting text an earlier version published. Rules `0.2` (#1026) add
`Basic` credentials, PEM private-key blocks, Google `AIza` keys, unlabeled AWS
secret access keys and `authorization`/`auth` labeled values, and redact the
extra fields of an `extra="allow"` model such as `Finding`. Two of them, the
unlabeled AWS shape and the labeled values, redact only: a rule that also
detects (`SHIP-DOC-SECRET-IN-DESCRIPTION`, `SHIP-N8N-SECRET-IN-WORKFLOW-PARAMETER`,
`SEC-SECRET-001`) needs a prefix or an exact test, such as a `Basic` token
decoding to `user:password`, since a finding is not allowed the false
positives redaction is. Even redaction leaves camelCase names and paths that
read as words alone, so a SARIF location keeps its file. A detected secret or instruction-like
text is always published as a finding with its value redacted, never hidden in
an evidence gap. See [the migration note](#secret-observations-1026).

The capability lock family (`capabilities.lock.json`,
`base.capabilities.lock.json`, `capability-lock-diff.json` and `.md`, and
both capability delta attestations) is redacted by the same rules, where a
lock is assembled and where one is read, and each digest the lock computes is
taken over the redacted text, so a consumer recomputes it from the file. Ids
an adapter derives from source text are not: `tool_id` (`tool_v2_…`) and the
observation ids (`obs_v1_…`), here as in `report.json` and `verifier.json`,
are digests of text the file does not show, so a reader cannot recompute them
and can test a guess for that text against them; so are the identity digests
of two capabilities redaction would merge. Text a reader bounds to a length is
redacted before it is cut. Those read-time redactions are not yet counted in
`privacy_audit` (#586). See [the migration note](#lock-family-redaction-1079).

Changed-file paths are published verbatim, by decision (#742). `check` and
`verify` name each file the change touches exactly as Git names it: in
`changed_files[]`, `trigger.changed_files[]`, `affected_files[].path`,
`violations[].path`, `violated_rules[].path` and `host_coverage[].paths[]` of
`check --format agent-boundary-json` and its text output, and in
`changed_files[]` and `trigger.changed_files[]` of `verifier.json` and
`agent-handoff.json`. These paths are locators: a reviewer, an agent or CI
opens, quotes and reviews the named file, and the pull request's own diff
already shows the same names. A credential-shaped file name is therefore
disclosed by the change itself, and redacting it here would break the locator
without hiding it. The host inventory is the path surface that redacts: `audit
--host`, its saved baseline, drift, `diff` and `verify`'s `host_comparison`
redact each path component with the shared sanitizers and add a short digest of
the exact source (#590). Do not commit a file whose name carries a secret.

v0.18 changes public fingerprints for findings whose identity evidence contains
a recognized secret pattern because the public `findings[].fingerprint` is now
computed from redacted evidence. During `--baseline` scans, Shipgate also checks
the pre-v0.18 raw fingerprint in memory so existing baselines continue matching
without emitting raw hashes. After reviewing the v0.18 report, re-run
`agents-shipgate baseline save` to migrate the baseline to redacted public
fingerprints and remove the compatibility dependency.

### Severity-override floor

`checks.severity_overrides` continues to accept the legacy scalar form
(`SHIP-XYZ: medium`) and additionally accepts a rich form
(`SHIP-XYZ: { severity, reason, expires }`). Reviewers should prefer the
rich form for any tier-crossing or release-critical override.

Some built-in checks declare a per-check **hard floor**
(`CheckMetadata.floor_severity`). When set, a manifest override that
resolves to a weaker severity than the floor is rejected as a config
error (exit 2). The floor is hard — `acknowledge_overrides` does NOT
bypass it. Use `agents-shipgate list-checks --json` to inspect each
check's floor.

`checks.acknowledge_overrides[]` (v0.17+) — required for severity
overrides whose application crosses a severity tier boundary as a
downgrade. Stable shape: `{check_id, reason, expires?}`. Within-tier
downgrades (e.g., medium → low) and any upgrade never require ack.
Tiers (stable within `0.x`): `critical / high / medium-low`. Expired
ack entries are a manifest config error.

**Dynamic-severity check classes** (v0.17+; formalized v0.18). Catalog
checks whose emitted finding severity depends on user-declared
manifest values declare `CheckMetadata.dynamic_default=True`. Today
the only such built-in is `SHIP-ACTION-POLICY-VIOLATION` (emits at
`action_surface.policies[].severity`). Policy-pack rule IDs flow
through the same `extra_known_check_defaults` mechanism but live
outside the catalog. The severity-override resolver uses
`max(catalog default, manifest-effective default)` as the tier-crossing
comparison base — raised to the emitted severity when the override lowers
a finding emitted above it (below) — so a `severity: critical` action
policy with override `high` cannot appear same-tier against the
catalog's `high` default. The
`policy_audit.severity_overrides_applied[].default_severity` row
reports the effective (dynamic-aware) default so reviewers see the
real before/after.

**Per-finding tier gate** (#1030). The emitted severity is the strongest
pre-override severity among this scan's findings that the override
governs — the exact check id, otherwise the first configured legacy alias
or split umbrella that expands to it, the same rule that applies the
override. When the override would lower it, and it is above both
defaults, it is the comparison base. A check can emit above its catalog
default from evidence no manifest declares
(`SHIP-SIDEFX-IDEMPOTENCY-MISSING` is `critical` when a tool's retry
policy is known, against a `high` default), so the gate does not rely on
`dynamic_default` to see it: an override that would lower any finding
across a tier boundary from the severity it was emitted at needs an
`acknowledge_overrides` entry, whatever the catalog says. The base never
drops below the defaults, so the gate only ever asks for more
acknowledgements than the defaults alone would, and an override that
lowers no emitted finding keeps the audit row it had.

Two contract rules pin the design (v0.18):

- Built-in checks marked `dynamic_default=True` MUST also declare
  `floor_severity` — enforced by a `CheckMetadata` model validator.
  A swing check without a floor has no safety net against silent
  downgrade bypass.
- Plugins cannot declare `dynamic_default=True` — the plugin
  validation pipeline rejects them with status
  `dynamic_default_not_supported`. Plugins have no path to wire into
  `core/dynamic_defaults.py`'s aggregator and so would never receive
  the manifest-effective default needed for tier-crossing comparison.

Adding a new built-in dynamic-severity check requires (1) setting
`dynamic_default=True` in `CHECK_METADATA` (forces the floor), and
(2) adding an aggregator overlay branch in
`core/dynamic_defaults.py:dynamic_check_defaults`. The seed loop in
step 1 of that aggregator auto-includes every `dynamic_default=True`
catalog entry, so the resolver's internal-consistency guard cannot
false-positive on user input that overrides a swing check without
declaring the corresponding manifest section.

### Scenario Suggestion YAML

`agents-shipgate scenario suggest --from agents-shipgate-reports/report.json`
projects `report.json.suggested_scenarios[]` into
`suggested-scenarios.yaml`. It is a concrete fan-out of the JSON report's
scenario contract, not a separate scenario engine.

Stable YAML fields:

- `scenarios[].{id, scenario_type, derived_from, finding_id, source_scenario_id, source_misalignment_id, tool, adversarial_goal, expected_control}`

Suppressed findings are omitted. Baseline-matched findings are included because
they represent accepted debt, not resolved risk. `adversarial_goal` text may
evolve in minor releases; the field itself remains stable. Rows follow the
source `suggested_scenarios[]` order, then sort within each source scenario by
severity, check ID, tool, finding ID, and misalignment ID.

#### `release_decision.decision` vs `summary.status`

These are **intentionally different signals**, kept apart for backwards compatibility:

| Field | Baseline-aware? | Recommended for release gating? |
|---|---|---|
| `release_decision.decision` | yes — baseline-matched criticals appear in `review_items`, not `blockers` | **yes (v0.8+)** |
| `summary.status` | no — any unsuppressed critical flips status to `release_blockers_detected` | preserved for v0.7 callers |

#### Release decision truth table

The classification below is the contract for how every active finding lands in `release_decision.{blockers, review_items}[]` and which `contribution_rules[].rule` (v0.17+) fires for it. Starting in v0.33, a finding with typed `support` is considered active for release contribution only when `support.policy_eligible=true`; otherwise it is excluded with `rule="unsupported_evidence"` before severity or `blocks_release` is consulted. Suppressed findings are excluded with `rule="suppressed"` after that evidence-eligibility check, except a mandatory current-surface control (the four dedicated control families and engine-raised control-pack obligations): `checks.ignore` records it but cannot waive it, so it stays a blocker with `rule="policy_block_new"` whatever its baseline status (the last row). Legacy findings without typed support retain the table's established behavior.

Notation: `fail_on` is `release_decision.fail_policy.fail_on` after `ci_mode` resolution (advisory → empty, strict → `["critical"]`, plus any explicit `--fail-on` override). `blocker_severities` = `{critical} ∪ fail_on`. `review_tier` = `{critical, high, medium}` (or any severity when `requires_human_review=true`).

| `blocks_release` | severity | baseline_status | severity in `blocker_severities`? | severity in `review_tier`? | category | `rule` | strict-mode exit |
|---|---|---|---|---|---|---|---|
| true | any | new / null | n/a | n/a | **blocker** | `policy_block_new` | 20 |
| true | any | matched | n/a | yes | review_item | `policy_baseline_accepted` | 0 (with `--baseline-mode new-findings`) |
| true | any | matched | n/a | no | excluded | `policy_baseline_accepted` | 0 (with `--baseline-mode new-findings`) |
| true | any | resolved | n/a | n/a | excluded | (not produced; resolved findings are absent from the active set) | 0 |
| false | any | new / null | yes | n/a | **blocker** | `severity_block_new` | 20 |
| false | any | matched | yes | yes | review_item | `severity_baseline_accepted` | 0 (with `--baseline-mode new-findings`) |
| false | any | matched | yes | no | excluded | `severity_baseline_accepted` | 0 (with `--baseline-mode new-findings`) |
| false | any | new / null | no | yes | review_item | `review_required` | 0 |
| false | any | matched | no | yes | review_item | `review_required` | 0 |
| false | any | new / null / matched | no | no | excluded | `sub_threshold` | 0 |
| suppressed mandatory current-surface control | any | new / null / matched | n/a | n/a | **blocker** | `policy_block_new` | 20 |

**Why baseline-matched policy findings drop to `review_items`, not `blockers`.** `blocks_release=true` represents an explicit *policy* decision (Action Surface Diff rule, `action_surface:` manifest entry, or policy-pack rule with `block: true`) that the finding must block release **on first appearance**. A baseline accepts technical debt that already passed prior review — the project agreed to ship with that finding present. Treating baselined policy debt as a hard blocker would defeat the purpose of `baseline save`. The baseline-aware drop is symmetric for severity-driven blockers and policy blockers: both land in `review_items` once accepted into the baseline, both become hard blockers if newly introduced.

**Why `severity ∈ blocker_severities + matched + below review_tier` lands in `excluded`, not `review_items`.** A finding whose severity isn't in `{critical, high, medium}` (and which doesn't carry `requires_human_review=true`) has nothing for a human reviewer to act on per the v0.8 contract — it's been baselined and isn't severe enough to warrant attention. v0.17 records this in the audit so the (rare) edge case isn't silently invisible, but the `blockers[]`/`review_items[]` lists themselves are unchanged.

**Why exit code 20 depends on `--baseline-mode`.** `release_decision.{blockers, review_items}[]` always include the full set computed against `report.findings` (with suppressed findings excluded, except a mandatory current-surface control, which stays a blocker). The exit code's finding check, however, is computed from `baseline_filtered_active(report, new_findings_only=...)` — when `--baseline-mode new-findings` is set (the default for the GitHub Action when `baseline:` is provided), baseline-matched policy and severity blockers are filtered out before the exit check, so exit is `0`. With `new_findings_only=False`, a matched policy blocker still triggers exit 20. The `release_decision` block remains baseline-aware in all cases; only the exit-code path changes mode.

**The exit code reads the decision's blockers (#1029).** Besides that finding check, the exit code is `20` whenever a `release_decision.blockers[]` entry has a severity in `fail_on`, in either CI mode. Suppression removes a finding from the finding check, so this is what keeps a suppressed mandatory current-surface control failing a configured `fail_on`: advisory mode with `fail_on: [critical]` exits `20` on the blocked decision such a control produces, as strict mode already did through its `blocked` rule. In strict mode the rule adds nothing: a non-empty `blockers[]` is a `blocked` decision, which already exits `20`. A suppression still waives every other finding, in both modes.

**`verify`'s base `fail_on` floor (#1024).** With a base and without `--fail-on`, `verify` passes the base manifest's declared `ci.fail_on` to the exit computation only. The exit column then also reads `20` for any row whose finding is active after the same baseline filtering, or is a blocker, and whose severity is in that list, in either CI mode. The category and `rule` columns do not move, because `blocker_severities` stays `{critical} ∪ fail_policy.fail_on`, the change's own list.

Concretely: a scan with one baseline-matched critical and zero new findings produces `summary.status = "release_blockers_detected"` AND `release_decision.decision = "review_required"`. Both are correct under their respective contracts. New consumers should read `release_decision.decision`.

#### Evidence-only decision states

Finding blockers take precedence over evidence quality. If
`release_decision.blockers[]` is non-empty, the decision is `blocked` even when
the scan also has low-confidence tools or source warnings.

Starting in report v0.29, semantic evidence has zero tolerance. Every action
must carry a pass-eligible normalized effect and authority assessment. One
`unknown`, `inferred`, `protocol_default`, `partial`, `conflicting`, invalid,
or incomplete required dimension prevents `passed`, regardless of the number
of fully described actions. These gaps are recorded under
`evidence_coverage.evidence_gaps[]` and
`evidence_coverage.semantic_coverage`; they are not Findings and therefore
cannot be suppressed, baselined, severity-overridden, waived by
`--no-heuristics`, or satisfied by `human_ack`. A semantic gap routes to
`insufficient_evidence`; a known unscoped or ambient authority concern routes
to `review_required`.

When there are no blockers, `insufficient_evidence` means the static inputs are
not strong enough for Shipgate to gate release confidently. It does **not**
prove the agent is unsafe. The evidence is considered below threshold when
low-confidence tools are at least `max(1, ceil(tool_count × 0.5))`, or when
source-loader warnings exceed `3`. One to three source warnings without
blockers route to `review_required` so a human still sees the degraded source
coverage.

**Active high/critical findings take precedence over the IE label.** When the
evidence is below threshold *and* there is an active (non-baseline-accepted)
high- or critical-severity review finding, the decision is `review_required`
rather than `insufficient_evidence`. Both verdicts are
equally non-mergeable (`can_merge_without_human` is false either way), but
`review_required` points the reviewer at a specific, named finding instead of
the vaguer "we couldn't see enough." The evidence gap is **not** lost: the
underlying counts remain in `release_decision.evidence_coverage`
(`low_confidence_tool_count`, `source_warning_count`, `evidence_gaps[]`), so a
consumer must read those fields rather than the verdict label alone to know
whether evidence was degraded. `insufficient_evidence` still fires when the only
signal is weak evidence with no named high/critical concern; `blocked` still
takes precedence over both. The precedence is therefore:
`blocked` → `review_required` (active high/critical) → `insufficient_evidence`
→ `review_required` (other) → `passed`.

The intended recovery for a degraded-evidence case — whichever of the two
verdicts it lands on — is the structured action on the *selected* row of
`release_decision.evidence_coverage.evidence_gaps[]`: the first row whose
`next_action.path` names a visible target or whose `next_action.command` is
publishable as authored, falling back to the first row when no row offers
either (v0.16+; before that it was always row 0). For supported frameworks,
that action names the generated local inventory artifact and the exact
`<framework>.tool_inventories` manifest route, **including the `source_id` that
binds the inventory to the source the gap is keyed to**. An inventory referenced
without `source_id` is an independent source: its entries are added beside the
extracted tools rather than completing them, so the gap stays open and the
catalog grows — following the route without that field is not the prescribed
recovery. Only unidentified or unsupported source shapes receive generic
MCP/OpenAPI/inventory guidance. Apply the reviewed
evidence route and rerun the scan. When the decision is `review_required`
because of an active high/critical finding, also resolve that finding.
`agents-shipgate verify` keeps both cases human-routed
(`fix_task.actor = "human"`): a degraded-evidence case never opens an automated
coding-agent fix path, regardless of which verdict it carries.

### Check IDs

Once a check ID ships in a tagged release (`SHIP-POLICY-APPROVAL-MISSING`, `SHIP-ADK-GUARDRAIL-EVIDENCE-MISSING`, etc.), it will not be:

- Renamed
- Removed (only deprecated, with at least one minor-version cycle)
- Repurposed (the conditions under which it fires may *narrow* but never broaden in a way that breaks existing suppressions)

New check IDs may be added in any minor release. If your CI pins severities by check ID, expect new checks to surface as new findings.

### Check catalog metadata

`agents-shipgate list-checks --json`, `agents-shipgate explain <CHECK_ID>
--json`, and `docs/checks.json` expose `CheckMetadata.mvp_tier` for
display/triage only. Current values are `core`, `adapter`, `evidence`,
`lifecycle`, and `hygiene`. This field does not affect check execution,
severity, fingerprints, baselines, `release_decision`, or CI exit behavior.

The same surfaces expose `lifecycle`, `deprecated_in` and `replaced_by`
(#1047): additive fields with defaults (`active`, `null`, `[]`), so no schema
or contract version moves (`docs/checks.json` has no versioned schema).
`active` checks emit findings. A `deprecated` ID stays published and
configurable (§ Check IDs), new runs emit no findings for it, `deprecated_in`
names the release whose notes deprecated it, `replaced_by` the active checks
that carry its meaning, and a baseline entry naming it is reported as
`SHIP-BASELINE-ENTRY-STALE` (`deprecated_check_id`):
`SHIP-API-OPERATIONAL-READINESS` (`0.4.0`, its seven atomic `SHIP-API-*`
checks), `SHIP-CODEX-BOUNDARY-AGENTS-SHIPGATE-REQUIREMENT-REMOVED`,
`SHIP-CODEX-BOUNDARY-SKILL-COMMAND-CHANGED` and
`SHIP-VERIFY-AGENT-INSTRUCTIONS-WEAKENED` (`1.1.0`, no replacement). A
`projection` ID is never a finding: it labels a PR annotation
(`SHIP-CAPABILITY-CHANGE`, `SHIP-ACTION-DECLARATION-UNVERIFIED`,
`SHIP-ACTION-EFFECT-OVERRIDE-ACKNOWLEDGED`) or a SARIF semantic-gap result
(`SHIP-SEMANTIC-<KIND>`) and is catalogued so `explain` answers for it.
`checks.severity_overrides` naming one is a configuration error (exit `2`), a
`checks.ignore` entry naming one is reported like an unknown ID. Registered
plugin checks use `active` because they can emit findings. Tools that generate
configuration or count checks from the catalog should skip projection entries.
A projection ID whose emitter is
retired (a semantic gap kind removed, say) is never removed either: it stays
catalogued as `projection`, so it stays non-configurable and `explain` still
answers for reports that printed it.

### Static Python extraction

OpenAI Agents SDK, CrewAI, and LangChain/LangGraph AST extractors share the
same runtime/context parameter skip list: `self`, `cls`, `ctx`, `context`,
`config`, `runtime`, `run_manager`, and `callbacks`. Those names are treated as
framework plumbing and are omitted from normalized tool input schemas. Google
ADK uses its own static extractor skip list: `self`, `ctx`, `context`, and
`tool_context`. For OpenAI Agents SDK sources, file and directory mode both emit
manifest-relative POSIX `source_ref` values; directory mode scans only immediate
`*.py` files in sorted order.

### Fingerprint algorithm

`fingerprint = "fp_" + sha256(check_id | tool_name | canonical_evidence)[:16]`

Where `canonical_evidence`:
- Sorts dict keys recursively
- Sorts list items by JSON repr
- **Excludes** the `default_severity` audit-evidence key (so applying `severity_overrides` does not change identity)
- **Excludes** the `source_provenance` evidence key (so adding local HITL provenance does not rotate existing baselines or suppressions)

Fingerprints are stable across runs on the same input. They are the identity primitive used by suppressions and baselines.

Malformed Codex TOML uses the parser kind and failure type as boundary
evidence across Python versions. Audit IDs written by builds that included
Python 3.14's exception positions may rotate once for those inputs.

### Trust-model invariants

The scanner does not, under any circumstances:

- Execute or import user code (the SDK loaders use `ast.parse` only)
- Make HTTP requests
- Connect to MCP servers
- Invoke LLMs
- Send telemetry

The no-execute / no-import property is enforced by two complementary
tests on every CI run, not by convention:

- **[`tests/test_adapter_static_only.py`](tests/test_adapter_static_only.py)** —
  AST scan of every `.py` file under `src/agents_shipgate/` (v0.18+
  widened scope from `src/agents_shipgate/inputs/` only). The scan
  rejects:
  - Bare-name calls to `exec` / `eval` / `__import__` / `compile`.
  - Attribute calls to `importlib.import_module`,
    `importlib.util.spec_from_file_location`,
    `importlib.util.module_from_spec`,
    `importlib.machinery.SourceFileLoader`,
    `runpy.run_path`, `runpy.run_module`,
    `subprocess.{run, call, Popen, check_call, check_output}`,
    `asyncio.create_subprocess_{exec, shell}`,
    `os.system`, `os.popen`, and every variant under the
    `os.exec*` / `os.spawn*` / `os.posix_spawn*` prefixes.
  - Module imports of `runpy`, `subprocess`, `importlib`,
    `importlib.util`, `importlib.machinery`, and `builtins` — in any
    `import X`, `import X as Y`, `import X.child`, or
    `from X.child import …` form.
  - Wildcard `from os import *`.

  `importlib.metadata` is intentionally allowed: the plugin registry
  uses it for entry-point discovery, and discovery happens against the
  *installed* environment, not user workspace files. `importlib.resources`
  is allowed (v0.18+) at the import line **only** so name-aliases get
  built; every `importlib.resources.<attr>(...)` call site is forbidden
  via the `importlib.resources.` prefix in `FORBIDDEN_ATTR_CALL_PREFIXES`
  and must carry a per-call-site `ALLOWED_EXCEPTIONS` entry with snippet
  pinning. This covers `files`, `read_text`, `read_binary`, `path`,
  `open_text`, `open_binary`, `is_resource`, `contents`, `as_file`, and
  any future addition under the module — all of which take an
  anchor-package argument and could bypass the dynamic-import lint if
  left unrestricted. Aliased re-exports (`import os as oo`,
  `from os import system as sh`, `import os; import pathlib as os`) are
  resolved through union-of-bindings alias maps so a later import
  cannot erase an earlier forbidden binding. The lint runs as a
  dedicated CI step labeled *Trust-model invariant lint* before the
  main test suite so a regression is visible at the top of CI logs.

  **Meta-CLI surfaces (allowlisted, audited).** First-party meta-CLI
  surfaces are pinned **per call site** in
  [`tests/test_adapter_static_only.py::ALLOWED_EXCEPTIONS`](tests/test_adapter_static_only.py).
  Each entry is keyed by `(relative_path, scope, surface)`, where `scope`
  is the qualified name of the enclosing function as Python spells
  `__qualname__` (`Class.method`, `outer.<locals>.inner`), or `<module>`
  at module level, and states how many times the surface occurs there
  (`count`) and the canonical `ast.unparse` of each occurrence
  (`snippet`). Line numbers are not part of the key, so editing code above
  a call does not disturb its entry (#1078). Each entry carries a prose
  rationale; every entry today allows a single call:

  - **`cli/bootstrap.py`** — one `subprocess.run` call shells the
    installed agents-shipgate CLI to chain
    `detect → init → scan → apply-patches`, as
    `<sys.executable> -P -m agents_shipgate` so that the workspace it runs
    in is not on the child's import path. Every `-m agents_shipgate` argv
    in `src/` carries `-P`, which the same test file asserts.
  - **`cli/discovery/artifacts.py`** — one `subprocess.run` call resolves
    the repository root with `git rev-parse`; one `subprocess.Popen`
    boundary incrementally drains the fixed `git ls-files` inventory under
    hard byte and wall-clock limits. Both use a sanitized Git environment,
    read repository metadata only, and never invoke a shell or fetch.
  - **`triggers.py`** — one
    `importlib.resources.files('agents_shipgate')` call resolves the bundled
    trigger catalog. Optional Git-backed trigger input delegates to the
    verifier's audited collector described below; this module has no
    subprocess surface of its own.
  - **`cli/verify/git.py`** — one shared `subprocess.run` boundary invokes
    local Git plumbing for exact base/head and working-tree orchestration,
    plus `pack-objects`, `index-pack`, and `fsck` to materialize an isolated,
    object-ID-validated snapshot, whose blobs it reads through one
    `cat-file --batch-check` and byte-bounded `cat-file --batch` reads rather
    than a process per blob. One shared `subprocess.Popen` boundary
    incrementally drains fixed Git diff, changed-path, attribute, inventory,
    and retained-manifest reads under hard output and wall-clock bounds. The
    bound is fail-closed: timeout, overflow, read/write failure, or an
    unexpected return code yields no trusted result. Neither process boundary
    fetches or executes user code; both use sanitized environments and list
    argv without a shell.
  - **`core/authorization_execution.py`** — one shared `subprocess.run`
    boundary consumes the fixed protected Git argv, and one audited
    `subprocess.Popen` boundary parent-streams `pack-objects` with hard stdout,
    stderr, and wall-clock limits. Both use a host-protected `/usr/bin/git`,
    sanitized environment, isolated/fsck-validated object graph, fixed list
    argv, exact force-with-lease, and no shell. They are explicit operational
    executor surfaces, not part of static tool extraction.
  - **`core/openshell_native.py`** — one `subprocess` import and one
    `subprocess.Popen` call serve only explicit
    `verify --openshell-proof-config` requests. The operator selects an
    external configuration that pins the executable and containment boundary
    by hash. Captured bytes run from a private directory with fixed list argv,
    no shell, a sanitized environment, bounded output and process-group
    lifetime. Linux additionally bounds virtual memory; Darwin does not.
    Default static extraction and verification never invoke this boundary.
    There is no executable discovery, installation, download or network call.
    The result describes modeled containment and grants no merge authority;
    see [the OpenShell trust contract](docs/openshell-support.md).
  - **`cli/fixture.py`** — one `subprocess.run` helper invokes local
    `git init`, `git config`, `git add`, `git commit`, and `git update-ref`
    against a temporary bundled fixture copy so
    `fixture run ai_generated_refund_pr` can produce verifier artifacts.
    This allowlisted meta-CLI surface uses fixed argv, no shell, no network
    fetch, and no user-code execution. It runs with the shared hardened Git
    environment, so the operator's global and system Git configuration is
    not read, and with hooks and signing disabled (#1031).
  - **`fixtures.py`** — one `importlib.resources.files('agents_shipgate')`
    call to resolve the bundled fixture directory.
  - **`cli/discovery/agent_instructions/adoption_kit.py`** — one
    `importlib.resources.files('agents_shipgate')` call to resolve bundled
    first-party adoption-kit files from the installed wheel. Downstream
    customization is explicit repo-local file reading through
    `--agent-instructions-kit`, never dynamic imports or network fetches.
  - **`cli/trigger.py`** — imports `subprocess` only to catch
    `subprocess.CalledProcessError` from the shared
    verifier Git collector reached through `triggers._git_diff_context`. The
    `agents-shipgate trigger` subcommand issues no subprocess call of its own.
  - **`cli/self_check.py`** — one `__import__(module_name)` call
    validates that supplied modules import cleanly. Runs only under
    `agents-shipgate self-check`, never during scan.

  Per-call-site pinning means **adding a second occurrence of an
  already-allowlisted surface in the same file STILL fails the test**:
  in another function it has no entry, and in the same function it
  exceeds the entry's `count`. Moving the call to another function,
  changing the call's argv shape (the `snippet` changes), or removing
  it (the entry goes stale) also fails, forcing a reviewer to confirm
  the change is benign. The literal-anchor invariant for
  `importlib.resources.files('agents_shipgate')` is enforced by
  snippet pinning: a future `files(user_var)` call would not match.

  Three contract tests pin the audit trail:
  `test_allowlist_entry_matches_real_surface` (every entry matches
  exactly `count` real violations of its surface in its scope, each with
  its snippet),
  `test_no_unallowlisted_forbidden_surface_in_scanner` (every
  observed violation has a matching entry with the right count and
  snippet), and
  `test_allowed_exceptions_pin_subprocess_per_call_site` (the
  multi-call files allow exactly one occurrence per call site, regression-
  testing the structural fix from the v0.18 PR #2 review). Self-tests
  run the same matcher over a synthetic module so it cannot go blind,
  and `test_every_allowlist_entry_carries_a_prose_rationale` keeps the
  rationale on every entry.

  Two more tie the allowlist to what a reader is told (#1020).
  `test_trust_model_lists_every_process_boundary` requires
  [`docs/trust-model.md` § Process Boundaries](docs/trust-model.md#process-boundaries)
  to list every spawn site by file and enclosing function — including
  the Claude Code hook runner that `install-hooks` writes — and nothing
  else, and `test_python_children_never_import_from_their_working_directory`
  requires every `-m agents_shipgate` argv in `src/` to carry `-P`.
- **[`tests/test_fixture_no_import.py`](tests/test_fixture_no_import.py)** —
  per-adapter live-load tests. Each adapter (LangChain, CrewAI, OpenAI Agents
  SDK, Google ADK, MCP, OpenAPI, Anthropic, OpenAI API, n8n, Codex plugin) is
  driven against a fixture whose Python content (or a sibling `trap.py`, for
  declarative adapters) raises `RuntimeError` at module load. Each test
  additionally snapshots `sys.modules` and asserts no module whose `__file__`
  resolves under the fixture root ends up cached after the scan — a stronger
  property than relying on the runtime raise alone.

If a contributor introduces a real need for one of the forbidden surfaces,
update this section in the same PR. The intent is not "we tried to forbid X"
— it is that X is *structurally absent* from the scanner's parsing path.

Plugins are off by default. `AGENTS_SHIPGATE_ENABLE_PLUGINS=1` enables loading; `--no-plugins` overrides at the CLI level. When loaded, every plugin is enumerated in `report.loaded_plugins`, and every third-party adapter (v0.20+) is enumerated in `report.loaded_adapters`.

Plugin validation (v0.17+ / M5). Every entry point is checked against five load-time gates before it can run:

1. **load** — `entry_point.load()` must not raise.
2. **signature** — the loaded object must be callable and accept exactly one required positional parameter (`ScanContext`); extra defaulted positional / keyword-only parameters are allowed.
3. **metadata** — `AGENTS_SHIPGATE_METADATA` must be present and parseable as `CheckMetadata`. Both `id` and `check_id` are accepted as the identifier key (v0.17 alias); newer plugins should prefer `check_id` for symmetry with `Finding.check_id`.
4. **id_collision** — the plugin's check ID must not shadow a built-in (including legacy aliases) or a previously-registered plugin.
5. **bad_floor** — `floor_severity` must not exceed `default_severity` on the same metadata block.

Plugins that pass every gate run with the same trust as built-ins. Runtime validation additionally drops findings whose `Finding.check_id` does not match the plugin's declared `id`/`check_id`, drops non-`Finding` items, and captures any exception raised during the plugin call into `loaded_plugins[].runtime_errors`. The scan continues regardless; `--strict-plugins` elevates any non-`valid` plugin or non-empty `runtime_errors` to exit code 4.

#### Third-party adapter discovery (v0.20+)

Third-party adapters register through the `agents_shipgate.adapters` Python entry-point group and provide a class (or instance) satisfying the `ToolSourceAdapter` Protocol — a `source_type: str` ClassVar, a `scope: Literal["per_source", "per_scan"]` ClassVar, an `artifact_class: type | None` ClassVar, and a `load(source, base_dir, manifest)` method returning `LoadedAdapterResult`. Discovery is gated by the same `AGENTS_SHIPGATE_ENABLE_PLUGINS=1` env var as plugin checks; `--no-plugins` forces it off.

Every discovered entry point is checked against four load-time gates before it can register on the scan's adapter registry:

1. **load** — `entry_point.load()` must not raise. Captured as `validation_status="load_failed"`.
2. **bad_protocol** — the loaded value (a class is instantiated with no args; an instance is used directly) must have all three ClassVars (`source_type` non-empty string, `scope`, `artifact_class`) and a callable `load` method that accepts the three positional arguments `(source, base_dir, manifest)`: at least three positional slots (or `*args`), no more than three required positional parameters, and no required keyword-only parameters. Captured as `validation_status="bad_protocol"`.
3. **bad_scope** — `scope` must be exactly `"per_source"` or `"per_scan"`. Out-of-range values would be silently skipped by the dispatcher. Captured as `validation_status="bad_scope"`.
4. **source_type_collision** — the adapter's `source_type` must not shadow a built-in (`mcp`, `openapi`, `langchain`, etc.) or another third-party adapter discovered earlier in the same scan. **This is the load-bearing trust rule** — without it, a malicious plugin could displace a built-in adapter and intercept every scan targeting that source type. Captured as `validation_status="source_type_collision"`.

**Per-scan registry contract.** Adapters that pass every gate register on a **per-scan clone** of the global `REGISTRY` (built at the start of each `run_scan` / `inspect_sources` via `AdapterRegistry.clone()`), NOT on the global itself. The global stays builtin-only across the lifetime of the process. This guarantees two trust invariants:

- **`--no-plugins` is per-scan honest.** A later in-process scan with `plugins_enabled=False` sees a fresh builtin-only clone — no third-party adapters carried over from a prior enabled scan.
- **Collision detection is per-scan honest.** The collision set is the clone's builtins-only state, so two consecutive scans of the same valid third-party adapter both classify as `validation_status="valid"`, never as `source_type_collision` against the adapter's own previous registration.

The dispatcher walks the per-scan registry in the same pass-1 (per-source, in `tool_sources[]` declared order) / pass-2 (per-scan, in canonical registry order) loops it uses for built-ins. Two trust mechanisms protect the dispatch path:

- **Artifact-class smuggling prevention.** The dispatcher's `_absorb` step fires `TypeError` if any adapter (built-in or third-party) declares one `artifact_class` but returns an artifact of another type. This is the structural counterpart to the `Finding.check_id` smuggling rule for plugin checks.
- **Runtime-error capture for third-party adapters.** Third-party adapters that raise at runtime do NOT abort the scan. The dispatcher routes their `load()` call through `run_validated_adapter` (from `inputs/adapter_validation.py`), which catches every exception, captures it into `loaded_adapters[].runtime_errors` on the matching row, and signals the dispatcher to skip absorbing the (None) result. Built-in adapters keep the direct call shape — a built-in raising means the scanner itself is broken and must abort loudly.

`doctor` (`inspect_sources`) uses the same per-scan registry clone + discovery + dispatcher path as `scan`, so manifests referencing third-party `tool_sources[].type` values are introspectable. The doctor payload surfaces `loaded_adapters[]` alongside the existing `policy_packs` field.

`--strict-plugins` (v0.17+) covers BOTH plugin and adapter failures from v0.20+ — any non-`valid` `loaded_plugins[]` row, any non-empty `loaded_plugins[].runtime_errors`, any non-`valid` `loaded_adapters[]` row, OR any non-empty `loaded_adapters[].runtime_errors` elevates the scan to exit code 4. Default behavior remains lenient — failures are recorded in the respective provenance arrays and the scan proceeds.

**Manifest `tool_sources[].type`.** The field is `str` (relaxed from a closed `Literal` in v0.20) so manifests can reference third-party per-source adapters by name. Built-in source types are enumerated in `BUILTIN_TOOL_SOURCE_TYPES` for documentation and tooling; per-scan-only built-ins (`n8n`, `openai_api`, `anthropic_api`, `validation`) are still rejected at manifest-load time with a routable error pointing the user to the dedicated top-level manifest section. Unknown source types — both genuine third-party names with no registered adapter and typos of built-in names — fail with `ConfigError` (exit 2) when the dispatcher's `AdapterRegistry.require` cannot resolve them. The exit-2 contract is unchanged from prior releases; the failure layer (manifest-load vs dispatch) may differ.

### Manifest Schema

The manifest schema version (`version: "0.1"`) is independent of the CLI
version and package version. Manifest schema changes follow their own
deprecation cycle, and the manifest loader is intentionally strict: older CLIs
reject unknown top-level fields instead of silently ignoring release policy.
Manifests that use `action_surface:` require a CLI whose
`agents-shipgate contract --json` reports `report_schema_version >= 0.16`.

`tool_sources[].authority` (`{mode, auth_type, credential_mode, scopes, reason}`)
is additive and requires `report_schema_version >= 0.38`. It declares one
reviewed authority for every action the source contributes; an
`action_surface.actions[]` row that declares its own `authority` overrides it
for that action. Both sites share one set of mode co-requirements and one
conflict rule against published source evidence, and existing manifests are
unaffected — a source with no `authority` block resolves exactly as before.

`tool_sources[].binding` (`{complete: true, reason}`) is additive and changes
no published schema, so there is no `report_schema_version` floor to check for
it. A CLI that predates the field *rejects* it — the manifest loader is strict,
so the run stops with a routable `ConfigError` (exit 2) naming the unknown key
rather than ignoring a reviewed claim. It declares that every tool the source
contributes is part of the surface under review, which is what a tool server
publishing its own `tools/list` asserts; the effect is only ever to widen the
analysed surface, and a source with no `binding` block resolves exactly as
before. It does not replace `agent_bindings.declarations`, which remains the
way an agent declares the subset of a catalog it wires.

`output.directory` is narrowed (Unreleased, #1031): it must be a relative path
inside the manifest's directory. An absolute path, a Windows drive or UNC path,
or any `..` component is a `config_error` (exit 2) at manifest load, and
`docs/manifest-v0.1.json` states the same rule as a `pattern` on
`OutputConfig.directory`, held to the loader by
`tests/test_manifest_schema_parity.py`. Because the value is refused at load,
the recovery is to remove it or make it relative; the manifest is repository
content, so it does not choose where reports are written outside the
repository, and `scan --out` does. See the
[migration note](#write-containment-1031).

`policies.control_pack` (`default` | `financial-strict` | `read-only-agent`)
is additive and changes no published schema, so there is no
`report_schema_version` floor to check for it. A CLI that predates the field
*rejects* it — the manifest loader is strict, so the run stops with a routable
`ConfigError` (exit 2) naming the unknown key rather than ignoring a release
rule. To detect support before writing it, read `control_pack.available` from
`agents-shipgate init --json`; a CLI without control packs emits no
`control_pack` key at all. It selects which controls
each action effect requires. Omitting it means `default`, which is exactly the
rule set every prior release applied, so existing manifests keep their
verdicts. Every built-in pack requires at least what `default` requires — a
pack can add obligations and can never drop one — so a report that passes
under any pack would also have passed under `default`. Selecting a pack does
not change what a *declaration* means: the obligation lattice deciding whether
a declared effect covers an inferred one stays the built-in table.

Obligations for effects with no dedicated control check (`write`,
`privileged_data_access`, `identity_access`) are reported through
`SHIP-ACTION-POLICY-VIOLATION` at `high`, with the rule named in
`findings[].evidence.policy_id` as `control-pack:<effects>` (effects joined by
`+` where one rule covers several). The pack name is deliberately **not** in
that id: `policy_id` is a fingerprint input, and two packs requiring the same
controls for the same effect state one rule, so naming the pack would re-open
a baseline entry on a move that changed nothing. `control-pack:` is a reserved
prefix — `action_surface.policies[].id` rejects it at manifest load, the same
way `SHIP-` is reserved for built-in check ids.

Like the four dedicated control families, these are mandatory current-surface
controls: a `checks.ignore` entry records the exception without waiving the
blocker. That is decided from `findings[].evidence.control_pack`, which only
the engine writes, and never from the `policy_id` string alone.

`effective_policy.control_pack` (v0.40+) publishes the pack in force, so a
base-vs-head comparison can see the gate weakened by a *rule* change and not
only by a severity one. `SHIP-VERIFY-POLICY-WEAKENED` gains
`kind: control_pack_weakened`: one finding per pack move, carrying
`removed_controls[] = {effect, controls}` for every effect the head pack
requires less of. A snapshot with no `control_pack` predates the field and is
compared as `default` — a build without control packs could not have loaded a
manifest naming one. A snapshot naming a pack this build cannot resolve is a
different case and is not read as "no weakening": it routes to
`SHIP-VERIFY-POLICY-BASE-ABSENT` with `kind: control_pack_unrecognized`, the
reason code that says the comparison could not be made.

Control findings carry `findings[].evidence.control_pack` and
`findings[].evidence.control_effects` (the effects the rule actually matched,
not its whole category). Both are excluded from the finding fingerprint, so a
baseline recorded before the fields keeps matching.

`run_id` covers the pack's **id, version, and canonical obligations**: two
manifests selecting different packs enforce different policy and are different
runs, including where neither produces a control finding, and a release that
changes what `default` requires moves it too.

Moving to a stricter pack changes the `missing` list of a control finding
whose requirements grew, and therefore its fingerprint — a baseline entry that
accepted the narrower gap stops matching and the finding re-opens. A move
between two packs that require the *same* controls for an effect re-opens
nothing, because the rule did not change.

### Baseline Integrity (v0.5)

Baseline schema bumps to `0.5`. The wire shape adds an optional
`findings[].provenance` block per entry recording when and by which scanner
the entry was added:

```json
{
  "fingerprint": "fp_…",
  "check_id": "SHIP-…",
  "tool_name": "…",
  "severity": "high",
  "title": "…",
  "provenance": {
    "scanner_version": "0.13.0",
    "run_id": "agents_shipgate_…",
    "recorded_at": "2026-05-15T14:23:00Z",
    "reason": null,
    "expires": null
  }
}
```

`provenance` is optional on the wire so older v0.2/v0.3/v0.4 baselines still
load. The integrity check flags legacy-no-provenance entries as
`SHIP-BASELINE-INTEGRITY-MISMATCH` until they are re-stamped by re-running
`agents-shipgate baseline save`. `provenance.reason` and `provenance.expires`
are reviewer-set and free-form / ISO-8601 date respectively.

Each `agents-shipgate baseline save` appends one JSON line to
`<baseline-dir>/baseline-audit.log`. The log row is **stable**:

- `audit_schema_version: "0.1"`
- `timestamp` — ISO-8601 UTC
- `run_id` — scan's run_id (matches `BaselineProvenance.run_id` for any
  fingerprints added in this save)
- `scanner_version` — Agents Shipgate version that wrote the row
- `baseline_path` — string path saved at the time of the row, spelled as the
  saving command spelled it (relative to its working directory, or absolute)
- `hash_before` — `"sha256:…"` of the prior baseline file content, or `null`
  when this was the first save
- `hash_after` — `"sha256:…"` of the new baseline file content
- `added_fingerprints[]`, `removed_fingerprints[]` — sorted deltas

The audit log is append-only and intentionally co-located with the baseline so
a single `.agents-shipgate/` directory carries both. Commit both files
together; reviewers can `git log .agents-shipgate/baseline-audit.log` to see
when fingerprints joined the baseline.

**Which row vouches for a baseline** (#1030). Every baseline in a directory
appends to that directory's one log. Verification compares a baseline with
the latest row recorded for **that** baseline — the row whose `baseline_path`
has the same final component (file name), with either path separator —
never with a row another baseline wrote. A log with rows but none for the
baseline is `missing_audit_log`; re-run `baseline save --out <it>` to record
it (a renamed or copied baseline has no history under its new name). Two
same-named baselines in different directories can share a log only through
`baseline.audit_log`; they are not told apart, so give them distinct names or
distinct logs.

**What the hash covers.** `hash_before`, `hash_after` and the verified hash
are the SHA-256 of the baseline's UTF-8 text with CRLF and lone CR read as
LF. Every content edit changes it; a line-ending conversion alone does not,
because it cannot change the parsed baseline and Git for Windows' default
`core.autocrlf=true` performs one on checkout of an untouched file.

`manifest.baseline.integrity_mode` controls behavior when `scan --baseline X`
detects an integrity issue. Stable values:

- `off` — no integrity checks. Back-compat escape hatch for repos that have
  not migrated to v0.5 baselines yet.
- `warn` (default in v0.11) — integrity findings emitted but
  `blocks_release: false`; release decision is unaffected.
- `strict` — `SHIP-BASELINE-INTEGRITY-MISMATCH` carries
  `blocks_release: true` and `agents-shipgate baseline verify` exits `6` on
  the same condition.

New stable check IDs (v0.11+):

- `SHIP-BASELINE-INTEGRITY-MISMATCH` (critical) — file hash mismatch, missing
  audit log, audit log empty or malformed or without a row for that baseline,
  entry references unknown `run_id`, or entry loaded from a legacy schema
  without provenance.
- `SHIP-BASELINE-ENTRY-EXPIRED` (high) — `provenance.expires` < today.
- `SHIP-BASELINE-ENTRY-STALE` (low) — deprecated check ID in the entry, or
  the entry matched no active finding (scan-aware; resolved-not-pruned).

Integrity findings bypass `checks.ignore` (suppression) and
`checks.severity_overrides`. Silencing tamper detection would defeat the
trust property the audit log defends. They flow through the regular report
pipeline otherwise (fingerprinting, baseline-status assignment, remediation
annotation).

The audit log is **tamper-evident, not tamper-proof**: a well-resourced
adversary who atomically rewrites both the baseline JSON and the audit log
defeats `verify`. The goal is to make casual or accidental edits observably
wrong in code review.

### Verify Orchestrator

`agents-shipgate verify` is the canonical ongoing-PR command. It evaluates the
published trigger catalog against the local diff, optionally scans a locally
available base tree into an isolated temporary directory, and then runs exactly
one authoritative head scan. When `--head` is provided, the head scan uses an
isolated archive of that ref; when omitted, it scans the checked-out workspace.
`report.json.release_decision.decision` remains the only release gate;
`verifier.json` is an orchestration artifact.

`verify` never fetches. Callers that want base diff enrichment must make the
base ref available before invoking the command, for example with
`actions/checkout` `fetch-depth: 0` or an explicit `git fetch origin <base>` in
CI. If the requested base ref or PR diff context is unavailable, verify records
`base_status` in `verifier.json`, skips a head-only scan, emits
`merge_verdict: "unknown"`, and exits 2. If the base tree is available but the
base manifest or base scan is unavailable, verify records `base_status`, disables
diff enrichment, and leaves the head release decision and exit code unchanged.

With neither `--base` nor `--no-base`, verify detects the base: `origin/HEAD`,
`origin/main` or `origin/master` when one points at a different commit than the
head; otherwise, as `check` does, a default branch already at the head (an
empty comparison) or, in a repository with no remote, a local `main` or
`master`. When nothing resolves, verify runs no scan and exits 2 with
`base_status: "base_unresolved"` (verifier `0.22`; `"ref_missing"` through
`0.21`), a `diff_status` of `unavailable`/`refs_missing` whose `detail` still
begins `base_unresolved` for one cycle, a `fetch_base` next action naming
`--base` and `--no-base`, and every permission denied; it never publishes an
unread change set as complete
([migration note](#verify-base-unresolved-1023),
[typed in `0.22`](#verifier-typed-stops-1071)).

The change under review never supplies its own comparison or exit policy
([migration note](#verify-pr-controlled-inputs-1024)). With a base, an
in-repository `--diff-from` is read as the base commit holds it, and a base
without a regular file there is compared through a base scan instead; an
out-of-repository `--diff-from`, or any `--diff-from` with `--no-base`, is read
where it is. Precedence for `ci.mode` is: `--ci-mode` when given; otherwise,
with a base, the stricter of the base and head manifests'; otherwise the head
manifest's. `ci.fail_on` is `--fail-on` when given, otherwise the head
manifest's, and it alone sets the blocker severities and the verdict; with a
base and without `--fail-on`, the base manifest's declared `ci.fail_on` also
fails CI (exit `20`) for any active finding of those severities. An
in-repository `--diff-from`, `--baseline` or `--policy-pack` file the change
edits is reported by `SHIP-VERIFY-TRUST-ROOT-TOUCHED`, and so are a policy
pack the base or head manifest declares and the audit log of an
in-repository `--baseline`
([migration note](#verify-manifest-bound-trust-roots-1075)).

Before any trigger-skip can return success, non-preview `verify` also requires
the resolved `--config` path to exist. A missing config is a configuration
failure, not a docs-only or no-trigger success: verify writes `verifier.json`,
`verify-run.json`, `agent-handoff.json`, and `pr-comment.md` with
`head_status: "failed"`, `head_exit_code: 2`, `merge_verdict: "unknown"`,
`execution: "failed"`, `applicability: "failed"`,
`control.state: "agent_action_required"`, and
`can_merge_without_human: false`; it writes no
`report.json` and runs no head scan. The first next action directs agents to
fix the config path or run `agents-shipgate verify --preview --json` before
initializing.

That route is for a manifest that never existed. Before taking it, verify
resolves the base as above and asks whether the compared commit — the merge
base with the base, or `HEAD` for a working-tree run without one — holds the
configured manifest. If it does, the change removes the gate: verify exits 2
with `control.state: "human_review_required"`, a human `stop` naming the
removal, `diff_status.reason: "manifest_removed"` (verifier `0.22`;
`"not_attempted"` through `0.21`), and no `configure` or `initialize` action. If base detection finds
nothing, verify fails closed with the base-unresolved stop, and if the base
holds the manifest but its merge base cannot be read, or a named `--base` is
not available locally, with the diff-input stop, instead of routing to setup.
A named base that is not available keeps the setup route only where complete
history from the head (not shallow, no `info/grafts`) shows the manifest never
existed.

The head scan writes `report.md`, `report.json`, `report.sarif`, `packet.json`,
`verifier.json`, `verify-run.json`, `agent-handoff.json`, `pr-comment.md`,
`verification-plan.json`, `verification-unit-result.json`,
`verification-artifacts.json`, and, last, `verification-receipt.json`.
`verify` intentionally requests packet
JSON only, regardless of manifest `output.packet.formats`; `pr-comment.md` is
the human PR surface. Use `agents-shipgate scan` when you want the manifest's
full packet renderer set (`packet.md`, `packet.html`, or `packet.pdf`).

These artifacts go to `--out`, or to `agents-shipgate-reports` under
`--workspace` when it is omitted. A relative `--out` resolves against the
current directory, like `scan --out`, `audit --host --out` and `agent control
--reports-dir`; `verifier.json` names each artifact inside the repository
relative to its `workspace`, and `verify --format json` prints those paths
relative to the current directory when beneath it and absolute otherwise
([migration note](#relative-out-current-directory-818)). That directory is left
out of every working-tree read the run makes so that its own reports are not
part of the change. An output directory inside the repository must therefore hold nothing
else Git would report: `verify`, `--head`, `--preview` and manifest-free
`verify` exit `2` with `config_error`, before writing anything, when it holds a
committed path (at `HEAD`, or one a worktree change removes), a staged or
untracked unignored path that is not a Shipgate artifact, or any trust-root
path, or when it lies inside a trust root Git does not ignore; every reader
refuses a pointer in such a directory as `workspace_unverifiable`. A gitignored
directory, a directory outside the repository, and a directory holding only
uncommitted Shipgate artifacts outside any trust root, with nothing committed
beneath it, are accepted. The directory is judged by physical identity, so a
symlinked or case-variant spelling is classified as the directory it reaches
([migration note](#output-directory-repository-content-804)).

`agents-shipgate verify --preview --json` is a lightweight relevance check: it
runs no scan, requires no manifest, exits 0, and emits a `verifier.json` with
`mode: "preview"`, `execution: "not_run"`,
`applicability: "not_evaluated"`, and
`control.state: "agent_action_required"`; `control.next_action` carries the
next recommended action. The handoff uses `operation: "verify_preview"` and no
release decision. That action may be `detect`/`initialize` for
relevant unconfigured repos, or `verify` for configured repos. Use it as the
first touch on a repo or PR before committing to a full scan.

`verifier.json` is governed by [`docs/verifier-schema.v0.16.json`](docs/verifier-schema.v0.16.json).
Verifier v0.1 through v0.15 remain frozen references — a published schema
identifier never gains an emitted field, so `0.9` carries
`capability_review.policy_weakening_proven` and `0.8` keeps the bytes every
consumer pinned to it already validates against. Artifacts declaring `0.8`
and earlier still read: the field defaults to `false`, which is exactly what
"this artifact recorded no base-vs-head comparison" means. It remains an orchestration artifact: `release_decision.decision` in
`report.json` is still the only release gate. Release and merge fields remain
mirrors or deterministic projections of report data; the v0.6 authorization
evaluation and the v0.7 `diff_status` block are operational overlays that
cannot change them. Stable additive
fields a consumer may read:

- `control` — the schema-enforced `complete | agent_action_required |
  review_publishable |
  human_review_required` operational projection. The same serialized object is
  emitted by verifier, handoff, and verify-run.
- `execution` — `"not_run" | "succeeded" | "skipped" | "failed"`.
- `diff_status` (v0.7+) — how completely the compared change set was read, and
  why not when it was not. `completeness` is `"complete" | "partial" |
  "unavailable"`; `reason` is `null` exactly when `completeness` is
  `"complete"`, and otherwise one of `not_attempted`, `manifest_removed`
  (v0.22: verify stopped at a change that removes the configured
  manifest), `refs_missing`,
  `merge_base_missing`, `unrelated_histories`, `objects_missing`,
  `metadata_limit_exceeded`, `body_limit_exceeded`, `git_timeout`,
  `git_failed`. `merge_base_missing` and `unrelated_histories` are
  deliberately distinct: the first is a shallow checkout that truncated a
  merge base which does exist, and deepening restores it; the second is two
  roots with no common ancestor, which no fetch can create — `fetch_repairable`
  is the field to branch on. `detail` is a bounded, path-redacted excerpt of
  Git's own diagnostic; when base detection found nothing it instead begins
  with the token `base_unresolved`, kept for one cycle. Since v0.22,
  `base_status: "base_unresolved"` is what tells that `refs_missing` stop
  apart from a named ref missing locally (`base_status: "ref_missing"`);
  through v0.21 only the token did
  ([migration note](#verifier-typed-stops-1071)). `remediation` names the
  repair; `fetch_repairable` says whether making refs or objects available
  locally can fix it.
  **`"complete"` is the only value that licenses reading a negative `trigger`
  result.** Anything else means the evidence the verdict would rest on was
  missing — it is never evidence that a PR is unrelated to agent capabilities.
  `null` means the artifact predates v0.7 and carries no input-health
  evidence, which a consumer must treat as unknown, never as complete. New
  `reason` values may be added additively; treat an unrecognized reason as
  "the diff was not read in full".
- `static_analysis_only`, `runtime_behavior_verified`, and
  `static_verdict_disclaimer` — locked to `true`, `false`, and the canonical
  static-only disclaimer. When an embedded release decision is present, the
  verifier model rejects any disagreement.
- `merge_verdict` — `mergeable` / `human_review_required` /
  `insufficient_evidence` / `blocked` / `unknown`. A deterministic projection of
  `release_decision.decision` (`passed`→`mergeable`,
  `review_required`→`human_review_required`,
  `insufficient_evidence`→`insufficient_evidence`, `blocked`→`blocked`, missing
  decision→`unknown`). It cannot disagree with the gate. Switch on the enum with
  an `unknown`/`human_review_required` fallback for unrecognized future values.
- `applicability` — `"not_evaluated"` / `"verified"` /
  `"not_applicable"` / `"failed"`; whether
  Shipgate evaluated the change. Disambiguates a `mergeable` verdict
  (`"not_applicable"` means the head scan was skipped — *not* "verified safe").
  Locked to `"verified"` whenever a `release_decision` is present.
- `can_merge_without_human` — `bool`; whether the PR can merge without human
  review.
- `decision` — mirror of `release_decision.decision` (or `null` when no scan
  ran).
- `headline` — single-sentence, PR-comment-friendly summary (or `null`).
- `authorization` — the
  `shipgate.human_authorization_evaluation/v1` result. `accepted` is possible
  only for a successful `review_required` evaluation and must carry the same
  one exact command as `control.next_action` and
  `control.allowed_next_commands`. `not_requested`, `not_applicable`, and
  `rejected` carry no command authority; rejection reason codes are evidence,
  never instructions.
- `human_review` and `first_next_action` — compatibility mirrors of
  `control.human_review` and `control.next_action` for one cycle.
- `trust_root_touched` — `bool`; `true` when the PR changed a release-gate trust
  root (`shipgate.yaml`, the Shipgate CI workflow, `AGENTS.md`/`CLAUDE.md`,
  policy packs, prompts, baselines, waivers, and the other surfaces listed under
  the trust-root protection design). Backed by the deterministic
  `SHIP-VERIFY-TRUST-ROOT-TOUCHED` check, whose findings flow through the normal
  decision engine.
- `capability_review` — deterministic reviewer-facing projection of
  `capability_change`, with `{trust_root_touched, policy_weakened,
  policy_weakening_proven, capability_changes_added, capability_changes_removed,
  capability_changes_modified, top_changes[]}`. `policy_weakened` is the
  fail-closed routing flag — raised whenever the release policy may have gotten
  weaker, including when no base policy existed to compare against;
  `policy_weakening_proven` (added `0.16`, default `false`) is the narrower
  fact that a base-vs-head comparison actually ran and found the head weaker.
  It is never `true` without `policy_weakened`. Gate on the former; say the
  policy was weakened only on the latter. `top_changes[]` carries the
  highest-signal capability deltas with `{id, title, impact, rationale,
  related_finding_ids}`. `impact` mirrors the gate; this block never introduces a
  finding-independent blocker. Treat it as supporting/provisional reviewer
  context, not as the controller's primary verdict.
- `mode` — `"advisory"` / `"strict"` / `"skipped"` / `"preview"`.

`verifier.json` also carries `trigger` — the run/skip evaluation, catalog
schema `0.3`. Read `trigger.evaluation_status` before `trigger.should_run`:
when it is `"not_evaluated"`, `should_run`, `run_shipgate`, `skip`, and
`skip_reason` are all `null` because the diff was not read in full (see
`diff_status`), and `next_action.kind` is `"input_required"`. `skip_reason` is
one of `stop_conditions`, `skip_rule`, `dry_run_only`, `no_match` — and
`no_match` is never emitted for inputs that were not fully read. A `run`
verdict *is* still published from partial evidence: rule matching is monotone,
so more evidence can only add matches. `matched_rules` says what carried it —
a `force_run` match rests on the manifest being present, not on anything the
diff showed. It also carries `base_status`,
`head_status`, `base_ref`, `head_ref`, `changed_files`, `base_notes`, the full
embedded `release_decision`, and an `artifacts` map
(`{verifier_json, pr_comment, report_json, report_markdown, report_sarif,
packet_json}`). The corresponding GitHub Action outputs are `merge_verdict`,
`can_merge_without_human`, `agent_control_state`, `agent_control_reason`,
`trust_root_touched`, and
`capability_changes_{added,modified,removed}`; the original `decision`,
`blocker_count`, `review_item_count`, `ci_would_fail`, and legacy control
boolean outputs are preserved as exact derived mirrors for one cycle.

Successful base reports are cached under git metadata
(`git rev-parse --git-path agents-shipgate/base-scans/...`), not under the
working tree or report output directory. The cache is a local-iteration
optimization, safe to miss on ephemeral CI, and verify prunes stale entries
best-effort after writes. Cache access never follows a link below the metadata
directory Git selected; a linked, non-directory or unopenable cache component
makes the cache unavailable for that run, and verify regenerates the base from
Git and names the component in `base_notes` (#638; limits in
[`docs/verification-reproducibility.md`](docs/verification-reproducibility.md#base-scan-cache-namespace)).

### Verify Check IDs

New stable check IDs (v0.22+, category `verify` — trust-root protection
for AI coding workflows). All emit **only** when a `VerificationContext`
is present (`scan --changed-files …` or the `verify` command); a plain
`scan` emits nothing. Like `SHIP-VERIFY-TRUST-ROOT-TOUCHED` (v0.21), they
are category `verify`, so they bypass `checks.ignore` suppression and
declare a `floor_severity` (a manifest override below the floor is a
config error, exit 2). They are ordinary `Finding`s routed through
`release_decision` — never a second verdict.

- `SHIP-VERIFY-POLICY-WEAKENED` (high, floor high) — base-vs-head normalized
  effective policy weakened: CI mode downgraded, fail-on severity set
  loosened, or a severity override lowered across a tier. The claim is
  base-relative, so it fires only when a base snapshot exists to compare
  against.
- `SHIP-VERIFY-POLICY-BASE-ABSENT` (medium, floor medium, added `0.16`) — the
  fail-safe for the missing base. A policy/manifest trust root was touched and
  no base effective-policy snapshot was available, so no weakening claim can
  be made in either direction; the change routes to human review rather than
  passing silently. Two evidence kinds: `manifest_introduced` (git proves the
  base carries no manifest at all — a first adoption, and the only case that
  reports `verifier_summary.policy_weakened: false`) and
  `base_snapshot_unavailable` (no base report was obtainable; the direction is
  unprovable, so `policy_weakened` stays raised). Before `0.16` both kinds
  emitted under `SHIP-VERIFY-POLICY-WEAKENED`; that id keeps firing for every
  proven base-relative weakening and is not deprecated. Severity, category,
  the `human_ack` requirement on the `policy` surface, `protected_surface_changes`
  rows, and the resulting release decision are unchanged by the split, and
  three compatibility rules keep it that way:

  - **Configuration written against the pre-split id still reaches this
    check.** `checks.severity_overrides` (and any other configured match) for
    `SHIP-VERIFY-POLICY-WEAKENED` applies to `SHIP-VERIFY-POLICY-BASE-ABSENT`
    as well, so a repository that had raised the no-base fail-safe to
    `critical` still gets `critical` and still blocks. An override written
    against the new id wins over the umbrella. Floor validation is unchanged:
    an override against `SHIP-VERIFY-POLICY-WEAKENED` is still checked against
    its own `high` floor.
  - **Reports written before the split still reproject to what they meant.**
    Every read path (`verifier_summary.policy_weakened`, `capability_review`,
    `protected_surface_changes`, `human_ack`, the adoption fix-task route, and
    the Action's findings fallback) accepts either id with the same evidence
    kinds. Nothing re-emits the old id for a no-base run.
  - **Fail-closed routing and the human-facing claim are separate.**
    `policy_weakened` stays raised whenever the direction could not be
    established; the new `capability_review.policy_weakening_proven` is the
    narrower fact that a base-vs-head comparison actually ran and found the
    head weaker. Copy is selected from the narrower one, so an unprovable
    direction is never reported as a proven weakening while the conservative
    route is preserved.
- `SHIP-VERIFY-BASELINE-OR-WAIVER-EXPANDED` (high, floor high) — a new
  suppression, a widened waiver scope, or a larger accepted-debt baseline
  versus the base report.
- `SHIP-VERIFY-CI-GATE-REMOVED` (critical, floor high) — a Shipgate CI
  workflow path is in the changed files and no longer exists on disk (the PR
  deleted the gate).
- `SHIP-VERIFY-AGENT-INSTRUCTIONS-WEAKENED` (medium, floor medium) —
  **deprecated in 1.1.0 (#516)**. New scans emit no
  findings for this ID. It remains registered with the same metadata for
  historical reports, configured overrides and suppressions, for at least one
  minor-version cycle after the deprecation ships. It is not repurposed as a
  structural check. Existing structured host readers, the skill-command mention heuristic and
  generic trust-root protection remain active; #545 owns the remaining prose-only
  routing boundary. No release decision enum or severity changes.
- `SHIP-VERIFY-TRIGGER-CATALOG-DRIFT` (medium, floor medium) — the trigger
  catalog that decides when Shipgate runs changed; routed to human review to
  rule out gate evasion.

### Tool-Surface Diff

`agents-shipgate scan --diff-from <path>` accepts a prior `report.json` or a
v0.4 baseline JSON with `tool_surface_facts` and `action_surface_facts`. If both `--baseline` and
`--diff-from` are provided, `--baseline` continues to drive finding baseline
status, strict-mode filtering, and `release_decision.baseline_delta`;
`--diff-from` drives `tool_surface_diff` and `action_surface_diff`.

If `--diff-from` is absent and `--baseline` points at a v0.4 baseline with
surface facts, the baseline snapshot is used as the diff reference. v0.3
baselines can still enable `tool_surface_diff` but not `action_surface_diff`.
Older v0.2 baselines still load for accepted-debt gating, but they cannot
enable either surface diff and emit disabled diff notes instead.

The diff is static evidence only. It does not fetch branches in the CLI,
infer runtime routing, or execute tools. Action Surface Diff policy findings
can affect release gating through `findings[].blocks_release`; Tool Surface
Diff remains explanatory only.

### Release Evidence Packet (v0.18)

`agents-shipgate-reports/packet.json` is a supporting/provisional reviewer
artifact governed by [`docs/packet-schema.v0.18.json`](docs/packet-schema.v0.18.json).
v0.12 adds request, subject, input-set, engine-requirement, and decision IDs
while preserving the report release decision as the only gate. v0.11 and
earlier packets validate against their matching frozen schemas. v0.11 added
typed policy support; v0.9 added provider-scoped tool identities; v0.8 added
report v0.29 semantic
coverage and evidence-gap remediation; v0.7 added capability-linked
local trace evidence under `human_in_the_loop`; v0.6 added the top-level
`evidence_matrix` section and the
optional `ReleaseDecisionItem.source` and `ReleaseDecisionItem.policy_evidence_source`
pointers for reviewer-grade dual-source provenance on top of v0.5. Within `0.x`:

- `packet_schema_version` is a real field on every emitted packet; minor bumps are additive.
- `release_decision.{static_analysis_only,runtime_behavior_verified,static_verdict_disclaimer}` mirrors the report release decision exactly; current emitted values are `true`, `false`, and the canonical static-verdict disclaimer.
- The reviewer sections (release_decision, evidence_matrix, capability_intent, high_risk_surface, tool_surface_diff, action_surface_diff, approval_coverage, idempotency_risk, scope_coverage, memory_isolation, human_in_the_loop, dynamic_scenarios, not_proven) are always present.
- `evidence_matrix.rows[]` is a compact, packet-only review summary derived from public `report.json` fields. It never contributes to `release_decision`, CI exit behavior, severity, suppression, baseline matching, or `agent_summary`; its blocker and review-item references are copied from `release_decision`.
- The 13 `evidence_matrix.rows[].domain` identities are stable within `0.x`. Adding source paths or check mappings is additive; removing a row, renaming a domain, or dropping an existing check/source mapping requires a packet schema bump.
- `human_in_the_loop.runtime_control_disclaimer` is always present and applies to covered and gap states: local HITL evidence is not runtime-enforcement proof.
- `human_in_the_loop.source_provenance[]` is deterministic, local-only provenance for validation evidence when available. Packets rebuilt from `report.json` may set `provenance_mode: "unavailable"` when no finding-level provenance survived.
- `human_in_the_loop.capability_trace_summary` and `human_in_the_loop.capability_trace_refs` are deterministic audit metadata for declared local trace artifacts. They do not prove runtime enforcement and never contribute to the packet verdict.
- `release_decision.verdict` always derives from `release_decision.decision`. CI behavior (`fail_policy`) is rendered separately as metadata, never as the verdict.
- `not_proven.unconditional` always lists the four canonical disclaimers verbatim — prompt robustness, runtime behavior, model correctness, adversarial resistance.
- The packet is a local artifact (`agents-shipgate-reports/packet.{md,json,html}`, optionally `packet.pdf` with the `[pdf]` extras). There is no hosted/SaaS surface.

### Fixture names

Fixture names listed by `agents-shipgate fixture list` are stable. Names will not be renamed. New fixtures may be added.

`ai_generated_refund_pr` is the verify-native demo fixture. It creates a
temporary base/head git history and writes `verifier.json`, `verify-run.json`,
`agent-handoff.json`, `verification-receipt.json`, `report.json`, and
`pr-comment.md` for a blocked
refund-capability PR.

### Agent handoff artifact

`agents-shipgate-reports/agent-handoff.json` is the preferred compact
machine-readable handoff object for coding agents and CI agents. The current
schema is
[`docs/agent-handoff-schema.v8.json`](docs/agent-handoff-schema.v8.json) with
`schema_version: "shipgate.agent_handoff/v8"`. v1 through v7 remain frozen
references.

The handoff artifact is derived only from `verifier.json`, `verify-run.json`,
and `report.json`. It mirrors `release_decision.decision`,
`verifier.json.merge_verdict`, and
the byte-identical `verifier.json.control` object. Handoff v8 also mirrors the
verifier's `authorization` evaluation; it cannot upgrade or reinterpret it. Its
`gate.{static_analysis_only,runtime_behavior_verified,static_verdict_disclaimer}`
also mirrors the verifier/report boundary; construction fails if any mirror
disagrees. It never computes a separate release verdict, does not contain
LLM-generated prose, and does not replace
`report.json.release_decision.decision` as the release gate.

Use `agents-shipgate agent handoff --from agents-shipgate-reports/verifier.json
--report agents-shipgate-reports/report.json --verify-run
agents-shipgate-reports/verify-run.json --json` to re-render the same artifact
from existing local outputs. The command exits `0` when a valid handoff is
emitted, `3` for missing or invalid input artifacts, and `4` for internal
errors; it does not mirror the gate result.

### Feedback export

`agents-shipgate feedback export` derives a small local artifact from
`agents-shipgate-reports/verifier.json`. The current schema is
[`docs/feedback-schema.v0.1.json`](docs/feedback-schema.v0.1.json). Current
v0.1 fields:

- `feedback_schema_version`
- `source_verifier`
- `redacted`
- `merge_verdict`
- `can_merge_without_human`
- `decision`
- `mode`
- `trigger`
- `first_next_action`
- `fix_task`
- `capability_review`
- `finding_ids`
- `reviewer_feedback_requested`
- `artifacts`

The export is a design-partner and false-positive triage aid. It is derived
from verifier projections and does not include raw finding evidence. With
`--redact` (the default), local artifact paths are reduced to filenames so the
artifact does not leak usernames or confidential workspace directory names.

### Attestation

`agents-shipgate attest` derives a deterministic, local attestation from
`agents-shipgate-reports/verifier.json` (enriched from the sibling `report.json`
when present). The current schema is
[`docs/attestation-schema.v0.6.json`](docs/attestation-schema.v0.6.json). It
records the verdict, the report-derived capability delta, optional local
organization/CI context, detailed declared `human_ack` entries, the pull
request's approving reviews when the workflow supplies them, a
policy-snapshot hash, content hashes of the verify artifacts, and capability
lock/diff hash bindings and the terminal receipt graph when verify emitted
those artifacts. It carries no
wall-clock timestamp — it is content-addressed by git SHAs and artifact hashes,
so re-deriving from the same inputs is byte-identical. It does not gate;
`release_decision.decision` remains the only gate. Current v0.6 fields:

`org bundle` accepts previously generated attestation files through the frozen
reader path. The emitted bundle projects a current v0.6 attestation and binds
the same request, receipt, decision, and artifact-set IDs.

With `--redact` (the default), `source_verifier`, capability lock/diff paths,
and artifact paths are reduced to filenames. Redaction does not remove explicit
organization/CI identity fields (`org.repo`, `org.actor`, `org.merge_sha`,
`org.workflow_run_id`, etc.); omit the corresponding flags or CI context when
those identities should not be recorded.

- `attestation_schema_version`
- `cli_version`
- `org` (`org_id`, `repo`, `service`, `tier`, `pr_number`, `workflow_run_id`, `actor`, `merge_sha`)
- `source_verifier`
- `redacted`
- `run_id`, `verify_run_sha256`
- `event_time`, `source_url`, `branch`, `base_sha`, `head_sha`
- `base_ref`, `head_ref`, `base_tree_sha`, `head_tree_sha`, `mode`
- `verdict` (`merge_verdict`, `decision`, `applicability`, `can_merge_without_human`)
- `capability` (`added`, `modified`, `removed`, `trust_root_touched`, `policy_weakened`, `change_ids`)
- `capability_lock` (`path`, `sha256`, `capability_lock_schema_version`, `semantic_capability_set_hash`, `evidence_set_hash`, `source_set_hash`, `definition_set_hash`, `capability_count`)
- `capability_diff` (`path`, `sha256`, `capability_lock_diff_schema_version`, base/head semantic hashes, `summary` including `definition_changed`) or `null`
- `human_ack` (`required`, `satisfied`, `outstanding`, `acks`)
- `approval` (`status`, `source`, `source_sha256`, `pr_number`, `pr_author`, `head_sha`, `approvers[]`, `changes_requested_by[]`, `ignored_approvals[]`); `status: not_supplied` and nothing else without `--reviews`
- `policy_snapshot_sha256`
- `policy_packs[]` (`id`, `name`, `version`, `path`, `sha256`, `status`, `rule_count`)
- `artifact_sha256`

### Capability Lock And Diff

`agents-shipgate capability export` writes a stable local static capability
envelope to `.agents-shipgate/capabilities.lock.json` and, by default, a
byte-identical generated mirror at
`agents-shipgate-reports/capabilities.lock.json`. The current lock schema is
[`docs/capability-lock-schema.v0.9.json`](docs/capability-lock-schema.v0.9.json)
and emitted locks carry `capability_lock_schema_version: "0.9"` plus
`experimental: false`. Prior schemas stay frozen; a lock declaring `0.6`,
`0.7` or `0.8` is advanced to `0.9` on read. A `0.8` lock was written under
capability standard `0.5`, without tool-definition digests, so a diff that
pairs it with a `0.9` lock is refused with the re-export command.

`agents-shipgate capability diff` compares two lockfiles and emits added,
removed, `reidentified`, semantic `changed`, and `evidence_changed` rows. The
current diff schema is
[`docs/capability-lock-diff-schema.v0.10.json`](docs/capability-lock-diff-schema.v0.10.json)
and emitted diffs carry `capability_lock_diff_schema_version: "0.10"` plus
`experimental: false`. `definition_changed` rows (capability standard `0.6`)
list paired facts whose tool description, output schema or annotations
digests moved, independent of the semantic buckets. `reidentified` is the scope/resource case: scope is part
of capability identity, so a scope escalation changes the id and is paired by
agent/provider/operation/tool identity instead of being reported as unrelated add/remove
churn.

The lock is an enumerable-tools envelope. Dynamic toolkit scope bounds are
disclosed by `source.toolkit_bound_count` but are not emitted as capability facts
yet. `cli_version` is provenance and may change on scanner upgrades; it is not
part of the semantic capability-set hash. Runtime trace evidence, findings, and
gate verdicts are intentionally excluded from capability locks and semantic lock
hashes.

Capability lock/diff artifacts are deterministic and carry no wall-clock
timestamp. They are stable non-gating artifacts for external integrations and
research; they are not emitted in `report.json` and do not gate.
`release_decision.decision` remains the only gate. Capability standard v0.2
adds each fact's optional normalized `semantic_assessment`; newly emitted v0.3
locks populate it. The v0.2 lock and v0.3 diff schemas remain frozen references
for archived artifacts. Legacy experimental
`capability_lock_schema_version: "0.1"` lock files remain readable by
`agents-shipgate capability diff`; the old combined schema remains a frozen
reference at
[`docs/capability-lock-schema.v0.1.json`](docs/capability-lock-schema.v0.1.json).
The public standard is documented in
[`docs/capability-standard.md`](docs/capability-standard.md).

`agents-shipgate verify` also writes the head static lock to
`agents-shipgate-reports/capabilities.lock.json` after a successful head scan.
When `--base` is provided and the base scan can be materialized, verify writes
`agents-shipgate-reports/base.capabilities.lock.json`,
`agents-shipgate-reports/capability-lock-diff.json`, and
`agents-shipgate-reports/capability-lock-diff.md`, and the PR comment includes a
compact semantic capability diff summary. If the base scan-derived lock is
unavailable, verify falls back to the reviewed committed lock at
`.agents-shipgate/capabilities.lock.json`; if both are unavailable, it records a
note and falls back to the existing `capability_review.top_changes[]` projection
without changing the release gate.

### Capability Payload (`shipgate.capability_payload/v1`)

`shipgate.capability_payload/v1` is the **frozen shared payload** of two planned
surfaces: the exported capability delta published as a standalone attestation,
and the committed capability state. It is published now, ahead of either, so
both serialize one structure instead of two. The schema is
[`docs/capability-payload-schema.v1.json`](docs/capability-payload-schema.v1.json)
and the spec is
[`docs/capability-payload.md`](docs/capability-payload.md).

**`verify` emits the delta view, and the state view is still unemitted.** The
delta view is the `predicate.delta` of the capability delta attestation that
`verify` writes (see
[the attestation specification](docs/capability-delta-attestation.md)). Its
version and schema path are in the runtime contract JSON. The capability lock
and lock diff above are unchanged. It is non-gating;
`release_decision.decision` remains the only gate.

**Validation is two stages, and the schema file is stage one.** Pydantic
cross-field rules do not appear in a generated JSON Schema, so every rule that
needs a *recomputation* is unexpressible there. Everything JSON Schema can
express has been pushed into the published file — required keys, closed enums,
the `view` discriminator, key/id/digest patterns, safe-range integers, strict
scalar types, non-empty and unique lists, the transition/sides/direction
coupling, the presence/transition coupling including which changes each side may
carry, and the permission shapes the classifier can produce. The rest is stage
two, enumerated in the spec page and in the schema's own `description`. A
consumer that runs only stage one does not have the guarantees below.

**The reference parser accepts exactly the schema's language.**
`CapabilityPayloadV1` uses strict scalars, so it does not coerce `"2"` to an
integer or `"false"` to a boolean where the published schema would refuse them.

What a consumer may rely on:

- One document, two views, discriminated on `view` (`state` | `delta`), both
  validated by the one schema file.
- **Every field of every object is required** — in the schema's `required`
  arrays, not merely in prose. A version field or a discriminator a consumer may
  omit and have repaired is not one. Fields are nullable where the evidence may
  not exist; null means "not stated", never "false".
- `subject.key` identifies a row, is unique across `subjects[]`, and is
  **recomputed from the row's own identity** on parse:
  `"capsubj_" + sha256(canonical_json({agent, provider, tool_id}))[:16]`, not
  from the subject kind. Two rows cannot split one logical tool between them.
- **Canonical bytes are fully specified**, because the format is for consumers
  that are not this program: UTF-8 and never escaped, object keys sorted, no
  insignificant whitespace, integers only inside the I-JSON safe range
  (`|n| ≤ 9007199254740991`), no non-finite numbers, and no fallback
  serialization. Every object key is ASCII — enforced, not assumed:
  `capability_id` is the one dynamic key and is constrained to
  `^cap_[0-9a-f]{16}$`, because Python orders keys by code point and RFC 8785 by
  UTF-16 code unit and the two disagree above the BMP. Within those constraints
  this agrees with RFC 8785, and the spec page publishes cross-language vectors.
- `summary`, each `subjects[].transition`, each `changed_dimensions`, each
  `semantic_direction` and `semantic_changes`, and a `state`'s three digests are
  **recomputed on parse**. A payload that disagrees with its own rows is
  rejected, not corrected. In particular `semantic_direction` is *derived from
  the two carried records* — it is the direction of what this payload publishes,
  not a producer's assertion — and `evidence_only` means exactly "the two
  records are equal apart from provenance".
- The two state refs are bound to the membership rows:
  `head.subject_count - base.subject_count` equals added minus removed subjects,
  and the same equation holds for capability counts over `added` / `removed`
  record transitions.
- `transition` is a statement about the subject's presence, carried as
  `present_in_base` / `present_in_head`, not about the kinds of its changes: a
  tool that keeps one operation and loses another is `modified`, because it is
  still there. Presence also bounds the changes — a subject absent from base can
  only carry `added` ones.
- A change entry cannot contradict its records: `changed` requires the same
  `capability_id` and `identity_hash` on both sides and `reidentified` requires
  different ones; `changed_dimensions` must be exactly the digests that differ;
  a membership change carries the matching direction and no dimensions; and
  `evidence_only` requires the two published records to be semantically equal —
  so a published permission expansion can never be labelled provenance-only.
- `permission` publishes the lattice's semantic half from the same classifier as
  `mcp audit`, in a shape the classifier can actually produce (`read` never
  pairs with a side-effecting class, `destructive` always carries `write`,
  unknown side effects always carry `unknown`). An unmeasured profile is
  `unavailable` with side effects unknown — never read-only.
- `capabilities[].capability_id` is the internal `CapabilityFactV1.id`
  verbatim, and is unique across the whole payload — provenance is keyed by it.
- `analysis_coverage` names the subjects the analysed surface left out. A
  `state` carries one coverage block; a **`delta` carries both sides** plus the
  recomputed `newly_outside_analysis` / `no_longer_outside_analysis`, because
  one snapshot cannot tell a newly added unbound tool from one that was already
  unbound — and only the first is something a reviewer of that diff must act on.
  `status` is `not_requested | unavailable | complete`, **neither of the first
  two means zero**, only `complete` may name subjects, and a comparison is only
  as established as its weaker side. The lists are deliberately not disjoint
  from `subjects[]`: a tool that lost its binding belongs to both.
- A state publishes three digests over its own published content —
  `capability_set_digest` (semantics), `evidence_set_digest` (provenance,
  including each record's `evidence_hash`), and `analysis_coverage_digest`.
  Together they bind everything the state publishes, so two payloads with
  matching refs are the same published state. A `state` verifies its own three
  on parse; a `delta`'s `base`/`head` refs name states it does not carry, so
  those are taken on trust — except each side's coverage digest, which the delta
  does carry and does check.
- A `delta` with no subject rows must name two states whose **capability and
  evidence** digests agree and whose counts are equal. `analysis_coverage_digest`
  is deliberately excluded: a change that only moves what could not be analysed
  has no subject rows by construction, and that coverage-only delta must stay
  expressible.
- No wall clock. Two projections of the same static inputs are byte-identical,
  in any process — permission class ordering is total, so nothing inherits
  hash-randomized set iteration.
- Every model forbids unknown properties. The fields the payload deliberately
  does not publish, and the reason for each, are listed in the spec page and in
  `agents_shipgate.core.capability_payload`.

**Evolution: `v1` is closed, and that is the whole policy.** This departs from
the additive-within-a-version rule the `report.json` schema follows, because the
two schemas make opposite promises. `report.json` is open by construction and
its consumers ignore what they do not know. This payload is closed by
construction — `additionalProperties: false` everywhere, closed enums
everywhere — so a `v1` validator *rejects* a new optional field and a new enum
value rather than ignoring them, and promising additivity would be promising
something the shipped validators do not do. Therefore: any addition, removal, or
change of meaning is `/v2`, published as a new schema file beside this one; `v1`
stays committed and readable for at least one minor cycle after `v2` lands
(the deprecation rule applied to a whole version, which is the unit here); and a
producer migrates by emitting both for a cycle rather than bending `v1`.

### Workflow-evidence capture

`agents-shipgate feedback capture` records a deterministic, local, replayable
*scenario* from a verify before/after pair — one real pilot loop turned into
benchmark fuel. The current schema is
[`docs/scenario-schema.v0.1.json`](docs/scenario-schema.v0.1.json). It does not
gate. With `--redact` (the default) it keeps only provenance (sha256, length,
diffstat) of the prompt / diff / transcript — never raw content — so it is safe
to share. Current v0.1 fields:

- `scenario_schema_version`
- `redacted`
- `prompt_class`
- `human_decision` (`merged` / `rejected` / `changes_requested` / `none` / null)
- `before` / `after` — per-side state (`merge_verdict`, `decision`,
  `applicability`, `can_merge_without_human`, `trust_root_touched`,
  `policy_weakened`, `capability`)
- `transition` — `verdict_before`, `verdict_after`, `resolved`,
  `introduced_trust_root_touch`, `introduced_policy_weakening`, and
  `suspected_gate_bypass` (`mergeable` while a trust-root touch or policy
  weakening is present — impossible for a valid verifier)
- `evidence` — `prompt` / `diff` / `transcript` provenance
- `source`

### Agent-skill paths

The following paths are part of the public agent surface and will not move within `0.x`:

- [`prompts/`](prompts/) — task-shaped recipes, individual filenames are stable
- [`.claude/commands/shipgate.md`](.claude/commands/shipgate.md) — Claude Code `/shipgate` slash command
- [`skills/agents-shipgate/SKILL.md`](skills/agents-shipgate/SKILL.md) — Claude Code skill. Frontmatter `name` is fixed at `agents-shipgate` (deliberately distinct from the `/shipgate` command so the skill cannot preempt it). Trigger phrases in `description` may broaden additively but will not narrow.
- [`skills/agents-shipgate/prompts/`](skills/agents-shipgate/prompts/) and [`skills/agents-shipgate/ci-recipes/`](skills/agents-shipgate/ci-recipes/) — bundled supporting files the skill references via relative paths. Filenames listed in `SKILL.md` are stable.

The body content of these files may change to reflect new prompts; the entry-point paths will not.

`agents-shipgate skill lint`, `agents-shipgate skill security`, and
`agents-shipgate skill review` are supporting/provisional review helpers in
`0.x`. They may inform skill and instruction review, but they are not the CI
release gate and should not be treated as a substitute for
`report.json.release_decision.decision`.

---

## What MAY change additively in any minor release

These are not stable — assume they may grow but not shrink:

- **Risk-tag taxonomy.** New tags may appear (e.g. `infrastructure_change`, `code_execution`). Existing tags' meanings will not change.
- **`capability_facts[].capability` vocabulary.** Values are an open vocabulary seeded from risk tags plus review sentinels such as `wildcard_tool_surface` and `unknown`.
- **Report `frameworks.{name}` blocks.** New framework summaries (e.g. `frameworks.langchain`) may appear, and new count keys may be added to an existing summary (e.g. `frameworks.google_adk.tool_binding_count`). Tool counts such as `function_tool_count` count tool *definitions*: one tool bound to three agents is one tool and three bindings, and only the binding count moves with the wiring.
- **Manifest fields.** New optional fields under existing sections.
- **Check default severities.** May tighten over time. To pin a severity for your repo, use `checks.severity_overrides`.
- **`release_decision.decision` enum values.** New states (e.g., `insufficient_evidence` added at `report_schema_version` 0.14) may be added. Consumers that switch on the enum MUST fall back to `review_required` for unrecognized values — that is the safe default. Existing values' meanings will not change. New states do not change CI exit codes: the only states the exit code reads are `blocked` and `insufficient_evidence`, which exit 20 in strict mode with or without a `fail_on` match, and every other exit-20 condition reads `fail_on`, blockers, findings or evidence gaps rather than the state (see [Exit codes](#exit-codes)).
- **`agent_summary.verdict` enum values.** Mirror `release_decision.decision`; same additivity and fallback rule.
- **`reviewer_summary.verdict` enum values.** Mirror `release_decision.decision` and `agent_summary.verdict`; same additivity and fallback rule. The three enums move in lockstep — adding a value to one without the others is a contract violation.
- **`reviewer_summary.first_recommended_surface.{kind, name}` enum values.** New surface kinds and names may be added (e.g., when a sixth reviewer lens or fourth audit envelope ships). Consumers that switch on `name` MUST fall back to "ignore the pointer and read every documented surface" for unrecognized values. The priority order between surfaces may also be revised additively when a new surface is added — the contract is the deterministic projection, not the specific ranking.
- **`verifier_summary.verdict` enum values** (v0.22+). Mirrors `release_decision.decision`; same additivity and fallback rule. It joins `agent_summary.verdict` and `reviewer_summary.verdict` in the lockstep set — adding a value to one without the others is a contract violation.
- **`capability_change` member enum values** (v0.22+; semantic direction v0.23+): `direction` (`added | removed | broadened | narrowed`), `semantic_direction` (`added | removed | broadened | narrowed | mixed | unknown | evidence_only`), `subject_kind` (`tool | action | scope | policy | ci | baseline | agent_instruction | manifest | unknown`), and `release_impact` (`none | informational | review_required | blocks_release | insufficient_evidence`). New values may be added additively; consumers that switch on them MUST fall back to a conservative default (treat unknown `release_impact` as `review_required`, unknown `subject_kind` as `unknown`, unknown `semantic_direction` as `unknown`).
- **`protected_surface_changes[].kind`** (v0.22+) — the trust-root surface bucket (e.g. `manifest`, `policy`, `ci_gate`, `agent_instructions`, `trigger_catalog`). New buckets may be added as new trust-root classes ship; treat unknown kinds as "a protected surface was touched — review it".

---

## What MAY change in any minor release

These are explicitly NOT part of the public contract:

- **Internal module layout** under `src/agents_shipgate/`. Importing from non-public modules will break.
- **Legacy internal schema imports** such as `agents_shipgate.core.models`,
  `agents_shipgate.config.schema`, `agents_shipgate.core.patches`, and
  `agents_shipgate.packet.models`. Public wire-contract models live under
  `agents_shipgate.schemas.*`; internal scan/domain containers live under
  `agents_shipgate.core.*` and are not a stable consumer API.
- **Markdown report layout.** Section ordering, exact wording, and table format may change. Parse the JSON report instead.
- **Risk classifier keyword sets** in `core/risk_hints.py`. False positives are tuned over time. To pin specific behavior, use `risk_overrides.tools.{tool}.{tags,remove_tags}` in your manifest.
- **Default `init` template.** The starter manifest format may grow new sections.
- **`CheckMetadata.evidence_fields`** content. New keys may be added to a check's evidence dict.

If you need stability guarantees beyond what's listed here, please open an issue describing the use case.

---

## Versioning

We follow [SemVer](https://semver.org/) loosely:

- **Patch** (`x.y.Z`): bug fixes only. No new features, no breaking changes.
- **Minor** (`x.Y.0`): new features (new checks, new input loaders, new flags). Adheres to this contract.
- **Major** (`X.0.0`): may break the contract. Will be announced with a migration guide.

Artifact schemas version independently of the package. `report_schema_version`
is frozen at `1.0` and follows the `1.x` rules above; a deprecation cycle is
counted in shipped releases, never in elapsed time on unreleased `main`.

The current version is in [`pyproject.toml`](pyproject.toml). Changelog is in [`CHANGELOG.md`](CHANGELOG.md).

---

## Reporting a contract violation

If you encounter behavior that contradicts this document — for example, an unsuppressed finding for a deprecated check ID, or a stable JSON field that disappeared — please [open an issue](https://github.com/ThreeMoonsLab/agents-shipgate/issues/new) with:

1. The version of `agents-shipgate` (`agents-shipgate --version`)
2. The expected behavior per this document
3. The observed behavior (output, error message, JSON fragment)

Stability bugs are prioritized.
