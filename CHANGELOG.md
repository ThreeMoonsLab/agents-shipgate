# Changelog

## Unreleased

### Security

- `apply-patches` writes only the Shipgate manifest, and only under the workspace it is given (`--workspace`, new; default: the directory it runs in) and that workspace's git toplevel, when that `.git` is a directory or gitdir file (owned by the user, on POSIX). A patch that would leave the manifest unloadable is refused too. A report's own `manifest_dir` and `target_file` no longer set the boundary; any other target exits `5` and nothing is written. The commands `verify` prints name the repository with `--workspace`. (#1031)
- A patch pointer that does not fit its document, a list pointer ending in `-` included, and a target that is a directory are reported as structured errors instead of a traceback, and no file is written. (#1031)
- `output.directory` in `shipgate.yaml` stays inside the manifest's directory: an absolute or `..` value is a configuration error at load. A reports directory inside the repository — `output.directory`, a typed `scan`/`verify` `--out` such as the GitHub Action's, or `verify`'s default — is refused when any of its components inside the repository is a link or junction, before inputs are read. Every file `scan` writes or clears, and `verify`'s captured inputs, go through one contained writer, which refuses a linked directory, a linked or hard-linked file, or a special file before anything is written or removed. `--out` outside the repository is still the operator's to choose. ([STABILITY](STABILITY.md#write-containment-1031), #1031)
- `attest`, `org bundle` and the Action's output step honour a verifier `0.1`–`0.4` label, which owes no verification receipt, only on a payload that has the legacy shape for that version: every object that version's published schema (`docs/verifier-schema.v0.1.json` to `v0.4.json`) closes holds only keys that schema names, and every value has a type it allows. Any other payload with one of those labels is read as receipt-era, so it owes a receipt whenever it states an outcome, and a missing one exits `3` in `attest` and `org bundle` and fails the Action's output step. `verifier.json` as the `0.1`–`0.4` builds wrote it still owes none; the shapes are frozen in `agents_shipgate.schemas.legacy_verifier_shapes` and tested against the published schemas and against output from those builds. See the [migration note](STABILITY.md#legacy-verifier-shape-1069). (#1069)
- Every Git process Shipgate starts, the Claude Code hook's included, runs with one hardened environment, the union of the copies it replaces: workspace discovery and the zero-install detector gain `GIT_ALLOW_PROTOCOL`, `authorization execute` gains `GIT_ATTR_NOSYSTEM`, `GIT_OPTIONAL_LOCKS` and `GIT_PAGER`, and `fixture run` no longer reads the operator's Git configuration or runs its hooks. (#1031)

### Static input readers

- Read Python source using its UTF-8 BOM or PEP 263 encoding, and report
  undecodable application files as coverage gaps. Static parsing ignores
  interpreter warnings about invalid string escapes. Discovery and scoped
  traversal walk expressions iteratively, including dotted names in chained
  calls. Application comparisons report implementations they cannot read.
  JSON adapter inputs and Codex TOML configuration accept a UTF-8 BOM.
  The `.json` suffix selects JSON parsing. Other suffixes use YAML parsing,
  including files whose contents begin with a flow-style mapping or list.
  Baseline evidence requires its canonical encoding. (#1042)
- **A host inventory whose final snapshot validation fails names the entry it failed on, and no longer says an entry changed when it could only not be inspected (part of #588).** The identity reader typed none of its refusals, so `check`, `audit --host`, `diff` and `verify` could only say `Final snapshot validation could not confirm a coherent read at repository root (.)`, and the reader's own message for an entry it could not inspect at that pass was "path changed while it was read". The reader now raises a typed failure that carries its phase, the root-relative entry it already held, and what it observed there: `identity_mismatch`, `entries_changed`, `kind_changed`, `root_changed`, or `inspection_unavailable`, which claims no change. It is still a `ValueError` with the same message wherever a change was observed, so every caller refuses exactly as before. The host recovery evidence (`evidence.recovery` on the `BOUNDARY-INPUT-INCOMPLETE` row) gains `entry`, bounded and redacted like other published paths, and `observation`, and the summary and recovery text name both, for example `… at repository root (.): an entry no longer had the identity it was read with: .mcp.json.` A long entry is shortened in that text to its trailing whole path components, so what was observed always fits; the evidence keeps the whole bounded label. The failure's `source` stays the read root, because the failure still discards every read under it: the inventory is still cleared and a comparison is still refused. A failure the reader did not type, or one from another phase, publishes only the root, as before. Read refusals for a file that is not one singly-linked regular file, or that is over its byte limit, are typed too, with unchanged messages. The same false claim is gone from two other places: `preflight`, which said `Trust-root graph changed identity while its bounded snapshot was captured.` for any failed final validation, now says that only when the reader observed a change, and otherwise that the graph `could not be inspected during final validation of its bounded snapshot; no change was established.` The single-file identity-bound reader (manifests, configuration and trust-root files that `verify`, `check` and other commands read) said `path changed while it was read` or `path changed identity while it was read` when it only could not inspect the path after reading it; it now says `path could not be inspected after it was read`. The host-grants baseline reader likewise says its baseline `could not be inspected after it was read; no change was established` instead of that it changed. An entry the filesystem reports as no longer there was observed gone, so every one of these readers still reports that as a change (`identity_mismatch` in the typed failure). Every one of these still refuses with the same error type. No verdict, failure reason or schema changes.

### CLI diagnostics

- **Unread attestation, registry and fixture inputs fail with a classified diagnostic.** `attest` rejects unreadable configuration and verification artifacts. `registry verify` and `registry summary` reject an unreadable ledger. `fixture verify` requires golden evidence for the summary and release decision and rejects conflicting expectations. `verification reproduce` returns receipt mismatches as JSON. (#1041)
- **Committed tree content `verify` refuses is no longer reported as a manifest to fix.** A commit holding a submodule, a link that does not open inside the repository, a name that is not portable, names a filesystem merges, or a name that is not UTF-8 made `verify` (as the GitHub Action runs it, with `--head`) and `verification prepare --head` exit `2` with `next: Edit …/shipgate.yaml` and "Fix the manifest in place", though Git accepts the tree and nothing in the manifest is wrong. A name that is not portable did so on every `verify`, with or without `--head`, because the manifest's exact spelling was looked up against every path in the commit. That lookup now skips such names, so `verify` from a checkout reads them as the checkout holds them. The `--head` snapshot still refuses them. The exception is a name holding a backslash, which no route can record, so every `verify` still refuses it. Each refusal is now one `review` naming the entry and the reason, and `details` carries `origin: agents_shipgate` with `failure`:
  - `unsupported_git_tree_entry`, for an entry the snapshot does not support yet: run without `--head` from a checkout, or report it.
  - `uncontained_git_tree_link`, for a link the snapshot refuses by design: run without `--head` from a checkout, or correct the link if it is not meant to leave the repository.
  - `git_tree_listing_unreadable`, for a path listing past its bound or holding a name that is not UTF-8 or holds a backslash: report it.

  A commit holding two spellings of the configured manifest is the repository's to settle: its `review` names both and asks for one to be kept. The three classified refusals are the only `config_error` lines that publish `details`. Committed names these routes echo are shown on one line. Messages and exit codes are unchanged. See the [migration note](STABILITY.md#config-error-routing-328) and [errors.json](docs/errors.json). (#328)
- **An unquoted `: ` in a manifest value is named as the cause.** `- Handle quote-to-cash requests: read opportunities` under `agent.declared_purpose` parses as a mapping, and the loader said only `agent.declared_purpose.0: Input should be a valid string`. When a field that wants one value receives a one-key mapping, the message adds `Hint: agent.declared_purpose.0 is a key-value mapping, not a single value…` and says to quote the value; it names the field, never the value. (#328)
- **Every error exit the CLI handles emits the agent-mode `next_action` line, and an invalid input is described by field.** In agent mode a usage error (an unknown option, a `diff --base` ref that is not available locally) and a failed `agent handoff`, `trigger`, `capability export`, `baseline save`, `org bundle`, `feedback export`, `skill lint`, `fixture run`, `install-hooks`, `mcp audit`, `attest` or `evidence-packet` printed prose only, so an agent following the documented routing rule had nothing to parse. The root command now adds exactly one JSON line to every handled error exit (`2` to `5`) that has none; where the command knows no specific recovery, its one action is `review`. `verify` still reports most failures in the `verifier.json` it prints, with no line, and `verification reproduce` and `self-check` answer on stdout; a `verify` failure before that file can be written (a usage error, a missing workspace, an unwritable `--out`) gets the line. Result exits (`0`, `6`, `20`) and an uncaught traceback (exit `1`) add no line. An invalid preflight request or plan, `packet.json`, `verifier.json` read by `agent handoff`, baseline, baseline audit log entry, skill review config, `scan --diff-from` report or baseline, policy pack, verification plan or current-control artifact was reported in Pydantic's own words, with type codes, the invalid values and `errors.pydantic.dev` links, as were an OpenAPI operation whose declarations no tool could be built from, the reason `detect` gives for excluding such a tool source, the MCP `shipgate.preflight`, `shipgate.handoff` and `shipgate.capabilities` tool errors and an `Internal error:` line; each now names the field and the reason, without the value. `agents-shipgate-mcp` without the `[mcp]` extra exits `2` with one install line instead of a traceback. `AGENTS.md`, `CLAUDE.md`, the README, both skills, the `/shipgate` command and the `CLAUDE.md` block `init --agent-instructions` writes now state this rule instead of citing #1040 as an open gap; an unmodified installed skill or command is refreshed by re-running `init --write --agent-instructions`. No exit code, schema, contract or check ID moves. (#1040)

### Host comparison

- **A tightened deny or ask rule is not a widening, and a lifted denial is rated by what it restricted.** Replacing `deny: Bash(git push *)` with `deny: Bash(git *)`, or moving a rule from `ask` to `deny`, restricts at least as much, yet `diff` printed `low removed deny: Bash(git push *) → gone … 1 widening`, `verify`'s host comparison and drift named `deny_rule_removed`, and `check --format agent-boundary-json` returned `require_review` (with `SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED` for the deny). One predicate in the Claude Code rule model, read by every route, now holds a removed deny rule when a deny rule the same settings source still declares matches everything it matched, and a removed ask rule when a deny or ask rule of that source does: the same text, the same spelling or a decided lattice cover, never a carve-out, a rule Claude Code never consults, a padded rule, another tool's rule or a rule a `!` rule of its list may carve. A held removal is a row worded `… which this source still declares, matches everything it matched, so no denial is removed`, with no widening. A deny turned into an ask rule, a narrower deny, an undecided cover and a rule moved to another settings source still lift a restriction: a cloud session reads `.claude/settings.json` and not `.claude/settings.local.json`, so neither project file holds a rule everywhere the other did. `WebFetch(domain:*)` is read as the whole tool: `WebFetch` → `WebFetch(domain:*)` is a `high` widening instead of a narrowing that `check` allowed, and adding it blocks through `SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW`, as adding `WebFetch` does. A bare `WebFetch` and a `domain:` rule no longer cover each other, since only the `domain:` form changes the sandbox's domain lists, so an added `WebFetch(domain:example.com)` beside an allowed `WebFetch` is a widening; a domain wildcard other than `domain:*` is undecided. A row that lifts a restriction is rated as an allow rule of the same text is, never below `medium`, so a removed `deny: Bash(*)` is `critical` and is read first. An `additionalDirectories` row names its directory in text and `--json`, where every entry read `additional_path`. No schema, contract or check ID moves. See the `a tightened deny or ask rule is not a widening` migration note in `STABILITY.md`. (#1036)
- **A workflow token widened outside every agent job is no longer counted as widening what the agent may do.** A workflow whose agent job (`analyze`, `anthropics/claude-code-action`, `contents: read`, `issues: read`) gained a sibling job that runs no agent (`publish`, `issues: write`) printed `1 change(s), 1 widening what the agent may do (⚠).`, and the Claude Code Stop hook listed it under "These rows widen what the agent can do", while the agent job's token was unchanged. The row still widens: its `direction`, `expands`, severity, the `workflow_write_*` drift signal, `review.summary`, `check` and `verify` are unchanged. Its `why` now says `publish gained the write scope issues, and this audit finds no agent launch or reusable workflow call in that job; analyze (agent launch) kept its token; widens a workflow job's token outside any agent job`, `diff` prints `1 change(s), 1 widening a workflow job's token outside any agent job (⚠).`, and the Stop hook names such rows under their own heading. The engine decides it once and fails closed: a scope gained in or inherited by a job with an agent launch (read or unread), a reusable workflow call or unreadable steps, any change to such a job's token, `write-all`, `pull_request_target`, inherited secrets, a gained agent rule or a step moved between jobs keeps the change the agent's. A workflow in which no job has any of those is labelled the same way. No JSON field or schema changes. ([STABILITY](STABILITY.md#workflow-job-scoped-widening-1011), #1011)
- **An `AGENTS.md` or `CLAUDE.md` under `.github/workflows/` is read as an instruction file, not parsed as a workflow.** The repository reader filed every source the boundary registry finds under `.github/workflows/` as a GitHub workflow, so the `AGENTS.md` Codex reads there and the `CLAUDE.md` Claude Code reads were parsed as workflow documents and recorded as `parse_failed` under host `github`. On `pydantic/pydantic-ai` PR #12653 that refused both inventories: `diff` printed `Cannot compare … base_inventory_incomplete; head_inventory_incomplete` with no row, hiding the PR's changes to `.github/workflows/bots.yml` and `ci.yml`, and `audit --host --save-baseline` refused any such repository. Where the Markdown was unchanged the comparison held, but still listed the file under `Not compared … parse_failed`, and `check` added `BOUNDARY-INPUT-INCOMPLETE`. Only a `.yml` or `.yaml` file directly in the root `.github/workflows/` is now a workflow, decided by one registry predicate that is exactly the shared adapter's root workflow globs, as `check` already decided for these files; case is folded as before. Anything else the registry enumerates there is read by its own adapter, as in any other directory: the instruction files under their adapters' hosts (`claude-code`, `codex` and `cursor` for `AGENTS.md`, `claude-code` for `CLAUDE.md`), so a prose edit is a changed source with no row, and a `.mcp.json`, `.codex/config.toml` or `.claude/hooks/hooks.json` below the directory, which the reader had published as an empty `github` workflow grant, is read as MCP, Codex or hook configuration. The public case is `comparable`, with its two workflow rows. Those sources' artifact host, kind and id change; a nested copy (`samples/x/.github/workflows/ci.yml`), every root workflow's grant id and `config_sha256`, `sources_expected` and the goldens do not. A baseline saved by 1.3.0 compares unchanged unless it holds one of those JSON or TOML files, whose `github` grant now reads as removed and its own grants as added. No schema, contract or check ID moves. (#1110)
- **`check` no longer evaluates a policy pack as a GitHub workflow, and an upper-case workflow or Codex config name is compared instead of refusing the comparison.** `check`'s workflow predicate took any `.yml` or `.yaml` the boundary registry's `shared` adapter enumerates and tested whether what followed its first 18 characters held a `/`, never whether the path began with `.github/workflows/`. That adapter also enumerates `policies/*.shipgate.yaml` and the named boundary policies, so every pack was evaluated as a workflow:
  - A pack with a top-level `permissions: write-all` got `HOST-WORKFLOW-WRITE-ALL` and `block` from `check` (the CLI and the `shipgate.check` MCP tool). Full `verify` published `SHIP-HOST-BOUNDARY-WORKFLOW-WRITE-ALL` with `blocks_release` and a `blocked` release decision.
  - A `permissions` mapping drew `HOST-WORKFLOW-PERMISSIONS-EXPANDED`, and an `on: pull_request_target` key drew `HOST-WORKFLOW-PULL-REQUEST-TARGET-ADDED`.
  - A pack that did not parse got `HOST-CONFIG-PARSE-FAILED` with evidence `workflow_yaml_parse_failed`.
  - Each displaced the pack's own `BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` row.

  `check` now evaluates as a workflow exactly what the host comparison reads as one, the registry's `is_github_workflow_path` (#1110). A pack now gets what any edit to it gets: `require_review` through `BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED`.

  The same predicate compared the extension case-sensitively, and the reader chose its YAML parser by a case-sensitive suffix. So `.github/workflows/CI.YML`, which the registry and the reader classify as a workflow, went to the JSON parser and both inventories recorded a blocking `parse_failed`. `diff` printed `Cannot compare … base_inventory_incomplete; head_inventory_incomplete` with no row, `audit --host --save-baseline` refused the repository, and `check` answered `require_review` (`BOUNDARY-INPUT-INCOMPLETE`) to a `write-all` widening that blocks in `ci.yml`.

  The reader now chooses its parser by the case-folded suffix, as the registry matches names. `CI.YML` compares as `ci.yml` does: a `critical` widened row on `diff` and `verify`, and `block` from `check`. `.codex/CONFIG.TOML`, which `check`'s Codex rules already read, compares as `.codex/config.toml` does, because the Codex grant reader folds the suffix too. GitHub documents only that a workflow file in `.github/workflows` has a `.yml` or `.yaml` extension, so a case variant stays a workflow and is treated conservatively, as every registry name is. No schema, contract, rule ID or check ID moves. See the `a policy pack is not a workflow` migration note in `STABILITY.md`. (#1143)
- **A changed host configuration the reader cannot read holds the verdict at `insufficient_evidence`; it no longer lowers `blocked` to `review_required` (#1154).** A pull request that added `Bash(*)` to `.claude/settings.json` was `blocked` and failed strict CI. The same pull request with the file padded past the reader's 1 MiB bound (still valid JSON), with one value longer than that, with a leading `// widened` line, with its closing braces missing, or with `permissions.allow` written as a string was `review_required`: strict mode exited `0`, `verify`'s control was `review_publishable`, and two medium review rows stood in for the blocking one. An unparseable OpenShell policy or base did the same. `verify` now records each file the change edits that the reader did not read (it could not read or parse it, cannot interpret its structure, does not open it, or refuses it) as a policy evidence gap (`unknown_policy_evidence`, `source_type: agent_boundary_input`, naming the unread side), the path unread tool input already took. Strict mode exits `20` and the control is `human_review_required`, as `check` already said for the same refs; the decision is `insufficient_evidence`, or `blocked` beside a blocker, or `review_required` when an active high or critical review item outranks the gap. A gap is not a finding, so `checks.ignore`, a baseline or a severity override cannot clear it. The 1 MiB bound stays and a file past it is refused. A configuration git reports identical on both sides adds no gap and keeps the review row it raised before. The diff reader now honours `\ No newline at end of file`, so a new host configuration without a final newline is no longer read as unresolved. See the `STABILITY.md` migration note.
- **A host configuration nested more than 64 levels deep, or a JSON one whose top level is not an object, is a refusal that names the file, not a crash (#1154).** A valid 5,000-deep `.claude/settings.json` made `diff`, `check` and `audit --host` exit `1` with a `RecursionError` traceback and `verify` exit `4` with `internal_error`, and a top-level array made `check` fail with a traceback. Every host reader now parses through one nesting bound: the file is reported as one the static parser rejected (`nested more than 64 levels deep`) in `diff`'s limits, `audit --host`'s issues and a `check` row with `max_depth: 64`. A top-level non-object, or an MCP server map that is not an object (read as no servers until now), is a `SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED` row with `parser: NotAnObject`. `verify` holds both at `insufficient_evidence`.
- **`check --diff` and MCP `shipgate.check` no longer report `allow` with `complete` coverage (#1154).** A diff bound to no checkout establishes no change, and its control already stopped for a human, yet an empty diff or one with no finding answered `decision: "allow"`, `input_coverage: "complete"`. Its decision is now `require_review` where it would have been `allow`, and its coverage `unknown` (issue `boundary_diff_unbound`) where every file it named was read; the stop and the rows are unchanged. The result model refuses `allow` with incomplete coverage or beside a control that stops.
- **An unchanged in-tree directory link the reader does not read through is named as an unchanged limit, not a refusal (#1004).** `chanzuckerberg/single-cell-data-portal#7802` changes only `.mcp.json`, yet `diff` printed `Cannot compare … base_inventory_incomplete; head_inventory_incomplete` with no row: four unchanged Terraform links such as `.happy/terraform/envs/dev/modules -> ../../modules` are not at a boundary location, so the reader does not read through them, a `**/` glob such as `**/CLAUDE.md` could match beneath them, and each was a blocking `unreadable` limit under `claude-code`, `codex`, `cursor` and `openshell` that was never named as unchanged. `diff`, `verify`'s host comparison and the PR comment now keep the rows established beside such a link and name it in `unchanged_limits` (`limit: unreadable`) when Git proves it unchanged without following it: the same mode `120000` entry and blob (link text) on both sides, a relative text that names in one hop a directory inside the repository that does not hold the link, the same Git tree object for that directory with no link or submodule beneath it, and, in a working tree, every entry beneath it read by its own entry and unfiltered hash, untracked and ignored files included, except what is untracked beneath a name the repository walk never enters (`__pycache__`, `node_modules`, `.venv`, `.pytest_cache` and the like), so a local test run does not undo it. A directory several links name is examined once, and one comparison examines at most 20,000 files and 128 MiB beneath its links, 10,000 files and 64 MiB beneath one; past a bound the link keeps its limit and its coverage `detail` says so. A link where a host reads agent configuration keeps its blocking limit, so configuration cannot be moved behind a link: one whose name is a configuration file (`AGENTS.md`, `pkg/CLAUDE.md`, `pkg/.mcp.json`), one at, under or above `.claude`, `.codex`, `.cursor`, `.vscode`, `.shipgate`, `.agents`, `.agents-shipgate`, `.github` or `policies` at the repository root (a nested `docs/.cursor`, `docs/.vscode` or `docs/.agents` is not one, as the registry reads none of those there), one inside a `.claude`, `.codex`, `.github`, `.shipgate` or `.<name>-plugin` directory at any depth, and one whose directory holds a file that through the link would be one a host reads, all decided by the boundary registry's own patterns. A retargeted or rewritten link, a file edited, added or made executable beneath it, an added or deleted link, a link replaced by a directory or the reverse, and a dangling, external, escaping, looping or chained link still refuse. `check` cannot name a limit, so it refuses with `unchanged_limits_not_representable` as for every unchanged limit; its rows, decision and control do not move. The inventory, `audit --host`, saved baselines (which still refuse an incomplete inventory) and drift are unchanged, and an unchanged link adds no #1154 evidence gap. Not yet in CI: a configured `verify --head`, which the Action runs, archives the whole head commit and still refuses any committed link there, as before (#688), with `Git tree contains unsupported external binding at <path> (mode 120000, type blob)` and the misleading advice `Fix the manifest in place`; such a repository never reaches this comparison in the Action, while `diff`, `verify` on a checkout and a manifest-free `verify --head` do. No schema, contract, limit kind or check ID moves. On the real pull request `diff` is now `comparable` with its six `.mcp.json` rows, where it was `incomparable` with none. See the `an unchanged in-tree directory link is named` migration note in `STABILITY.md`.
- **A changed Claude Code settings key no reader compares is named beside the file's rows, not only when it is the file's sole change.** Adding `"autoApproveEverything": {"enabled": true}` to `.claude/settings.json` printed `Changed, not compared: .claude/settings.json (keys this entry does not compare: autoApproveEverything)`, but adding it together with `"defaultMode": "bypassPermissions"` printed the `defaultMode` row and `.claude/settings.json (claude-code): compared; 1 row`, and the key appeared nowhere in `diff`'s text or `--json`, `verify`'s host comparison or the PR comment, while `check` on the same change named it (`unknown_host_config_key`). The coverage item of a file with rows now carries the same `detail` whenever such keys changed, and its line reads `.claude/settings.json (claude-code): compared; 1 row; changed, not compared (keys this entry does not compare: autoApproveEverything)` (for an added or deleted file, `read in head only; 1 row; not compared (…)` or `read in base only; …`). Such an item sorts with the changes no row describes, so the coverage cap never counts it away behind sources the rows already name. A change confined to such a key reads as before, the rows are unchanged, and a key unchanged on both sides is not named. `detail` was already an optional string on every coverage item, so the published verifier schema (`0.21`) and `diff --json` (`0.4`) do not change shape. No `check` decision, contract or check ID moves. See the `a changed settings key no reader compares is named beside the file's rows` migration note in `STABILITY.md`. (#1153)

### Changes

- **SARIF locations resolve from the repository root.** Scan and verify link findings from nested projects to the correct repository files and preserve source lines. Semantic gaps link to the referenced source when it resolves to a file, or to the configured manifest for symbolic refs. (Refs #1047)
- **The check catalog records each ID's lifecycle, and `explain` answers for every ID Shipgate prints.** `list-checks --json`, `explain --json` and `docs/checks.json` gain `lifecycle` (`active`, `deprecated` or `projection`), `deprecated_in` and `replaced_by`. `SHIP-API-OPERATIONAL-READINESS` is marked deprecated in `0.4.0` and replaced by its seven atomic `SHIP-API-*` checks; `SHIP-CODEX-BOUNDARY-AGENTS-SHIPGATE-REQUIREMENT-REMOVED`, `SHIP-CODEX-BOUNDARY-SKILL-COMMAND-CHANGED` and `SHIP-VERIFY-AGENT-INSTRUCTIONS-WEAKENED` are marked deprecated in `1.1.0` with no replacement. A baseline entry naming any of the four is reported by `SHIP-BASELINE-ENTRY-STALE` (`deprecated_check_id`); before, only the first was. `scan --baseline` reports each such entry once, as `deprecated_check_id`: for the three `1.1.0` IDs that finding replaces the `resolved_not_pruned` one, and an entry naming `SHIP-API-OPERATIONAL-READINESS`, which got both, loses the `resolved_not_pruned` duplicate. Both are `low` and non-blocking, so no verdict or exit code moves. PR annotations printed `SHIP-CAPABILITY-CHANGE`, `SHIP-ACTION-DECLARATION-UNVERIFIED` and `SHIP-ACTION-EFFECT-OVERRIDE-ACKNOWLEDGED`, and SARIF printed one `SHIP-SEMANTIC-<KIND>` rule per semantic gap kind, and `explain` exited `2` for all of them. They are now catalogued as `projection` IDs with `docs/checks.md` sections, and SARIF semantic-gap rules carry a `helpUri`. A projection ID is never a finding: `checks.severity_overrides` naming one is a configuration error (exit `2`, as for an unknown ID, with a message saying why), a `checks.ignore` entry naming one is still reported as `SHIP-MANIFEST-STALE-SUPPRESSION` and now says it names a projection ID, and a plugin declaring the lifecycle fails validation as `bad_metadata`. Text `list-checks` appends the lifecycle as a sixth column and `explain` prints a `Lifecycle:` line. No schema or contract version moves. (Refs #1047)
- **Unread OpenAPI schema carriers produce incomplete extraction evidence.** Unresolved request body, parameter, response, and media type references mark affected tools as medium confidence. A shared carrier produces one warning naming its pointer and the affected operations. Verification can now route these split specifications to review for insufficient evidence. (#1166)
- **n8n uses the exported `url` and `workflowId` before aliases.** Observation IDs can change for nodes with multiple URL fields. An `mcpClient` action wired as a tool now appears as an ordinary n8n tool and no longer triggers the MCP client toolset warning. An unread Cursor or VS Code MCP file now has a named path and host-audit guidance in its evidence gap. (#1073)
- **The capability lock from `verify` records the effective plugin setting.** The default opt-out now contributes `false` to `source_set_hash`. See the [capability lock plugin opt-in migration note](STABILITY.md#capability-lock-plugin-opt-in-1062). (#1062)
- **Manifest-free verification clears earlier scan artifacts.** Host-only `verify` and manifest-free previews clear reports, packets, capability locks, and remediation suggestions from a reused output directory. A cleanup failure exits `4` before publishing a verifier. See the [manifest-free artifact cleanup migration note](STABILITY.md#manifest-free-artifact-cleanup-1067). (#1067)
- **Portable verification plans bind comparison reports to the base commit.** With `--base`, `verification prepare` reads an in-repository `--diff-from` at that commit. Request IDs can change and a file absent at the base now exits `3`. Commit the report at the base or import a frozen report from outside the repository. Verification also accepts file and directory replacements. (#1076)
- **`check` and the Claude Code hook stop an edit to a declared policy pack before the pull request.** After #1075 only PR-time `verify` knew the packs a manifest declares. `shipgate check --base main --head HEAD` answered `allow` for a change that edited nothing but `vendor/shipgate-policies/org-release.yaml`, while the same edit to `policies/org.yaml` got `require_review`. The installed PreToolUse hook let a coding agent edit the pack without asking, and `verify`'s boundary assessment published `SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` for the `policies/` file and not for the vendored one. `check` (the CLI and the `shipgate.check` MCP tool) and `verify`'s boundary assessment now route every pack the base or head manifest declares as `policies/**` is routed, resolved by one function `verify`'s trust-root classification also uses. The rule is `BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED` with `require_review`, and where the trust-root table does not classify the path the row records `trust_root_class: policy`, so it never takes the graded agent route. The base's declarations come from the manifest as committed at the base ref, so dropping a declaration and editing the pack in one change still needs a human; a provided `--diff` reads the working tree's manifest only, and never runs Git. The hook asks before an Edit, Write or MultiEdit of a pack the manifest declares in the working tree or at the configured `--base`, and its approval memory and Stop-hook test include those packs. It reads a manifest with `agents-shipgate org policy-packs` only when the manifest can name a pack, once for each version (kept in the hook state), and a manifest that names packs but cannot be read protects every file it names. A `policies/**` row is byte-identical; a newly covered pack gets a new row and fingerprint. No schema, contract, rule ID, check ID or severity moves. Re-run `install-hooks --target claude-code --write` to update the hook. See the `check and the hook protect a declared policy pack` migration note in `STABILITY.md`. (#1128)
- Hard trust expiry uses a UTC calendar date. Malformed TOML boundary
  fingerprints are consistent across supported Python versions. Test canary
  expiry dates move with the clock. (Refs #1034)
- Move the published-release pins, examples and adoption prompts to `v1.3.0` (contract 42) now that it is published, re-capture the README and quickstart `diff` answers and the refund fixture excerpts from the published `1.3.0`, and re-measure the pilot ledger's Route H dry run on it. No schema or contract change. (#778)
- Attestations derive acknowledgements and the policy snapshot from a report
  bound by the validated verification receipt. (#1068)
- **A source checkout evaluates the default boundary policies the wheel ships.** A wheel loads `policies/codex-boundary.shipgate.yaml`, `host-boundary.shipgate.yaml` and `mcp-permissions.shipgate.yaml` from `agents_shipgate/_meta/policies/`, which only a wheel carries, so on a workspace with no policy file `./shipgate`, an editable install and the test suite fell back to the in-code rules instead. They reported policies `codex-boundary-default` and `host-boundary-default` and policy set `5ad04b64…` where the 1.1.0 through 1.3.0 wheels report `codex-boundary`, `host-boundary` and `480e1cec…`, and `mcp audit` reported policy version `builtin` where the wheel reports `1`. Source-tree dogfooding and the `codex-boundary-json` goldens never exercised the default a user runs. A checkout now reads the repository file the wheel copies, through the force-include table `verification_identity` already projected, now kept once and checked against `pyproject.toml`. The wheel's default output does not change; the goldens now match the published 1.3.0's. The in-code `CODEX-POLICY-WEAKENED` recommendation, drifted from the shipped one since #196, now reads as the shipped policy does: "Restore the stricter policy or get human approval before weakening the local boundary gate." A run that takes that rule from the in-code rules reports that text, and its codex `policies[].snapshot_sha256`, `policy_set_sha256` and `audit_id` move: an explicit `--policy` that is missing or invalid (policy set `5ad04b64…` → `2b061ec2…`), or a policy file that does not state the rule's recommendation, such as a copy of the unified template, which names rule ids only. No schema, contract, policy id, rule id or check ID moves. See the `a source checkout evaluates the packaged default policies` migration note in `STABILITY.md`. (#1133)
- **A scheduled drift comparison can be recorded in the ledger.** `shipgate audit --host --drift` and `agents-shipgate capability diff` compare the repository with its approved state, but a scheduled run's result lived only in its workflow log, so a team could show its monitoring configuration and not a record that monitoring ran. `registry ingest --observation <audit --host --drift --json output>` (optionally `--capability-diff` from the same run) appends a `drift_observation` row (registry `0.6`) in the same per-repository hash chain as attestation rows: the declared `--event-time` (required, stored in UTC), the commit and run (`--ci-context github-actions` or explicit flags), the baseline and lock identities compared against, `status` (`drift`, `incomparable`, `clean`), and each moved grant, artifact or capability by id, kind and direction. It copies no command, argument, URL, env value, rule text or tool description. `registry report --drift` lists the observations in a `--since`/`--until` window, counts runs with drift, runs that could not compare, and, with `--expected-interval-days`, stretches with no run; `--fail-on-drift` exits `20` on any of them. An observation has no verdict and is never a bypass candidate; `registry summary` counts `by_row_kind` and `by_observation_status` and keeps its release counts to attestations. Existing rows read as `row_kind: attestation` and keep their ids and chain. `docs/post-approval-monitoring.md` has a daily and on-push workflow that keeps the ledger on a `shipgate-ledger` branch and opens one `shipgate:drift` issue, and says what an observation does not establish (runtime behaviour, whether a drift was authorised). Migration: [STABILITY.md](STABILITY.md#drift-observations). (#1119)
- **Organization bundles validate supplied attestation claims.** `org bundle` checks derived fields against the verifier and its artifacts and binds evaluated approvals to the receipt's head commit. See the [organization bundle migration note](STABILITY.md#bundle-attestation-checks-1066). (#1066)
- **One implementation shows a path relative to a root, and one walks a path for symlinks.** A root-relative display path had been copied into seventeen modules and the symlink walk into seven, and the copies differed. Each difference a caller relies on is now an argument of the shared helper, and nothing changes on POSIX. On Windows, a path outside its root, and a scan's `generated_reports` and baseline paths, now print with forward slashes like every other report path. (#1031)
- **The registry can write an audit-window evidence extract for a framework's control items.** `registry report --control-map <map> --since <day> --until <day> [--expected-interval-days N] [--out <dir>]` arranges the window's ledger rows by a control map: per evidence item, the cited row ids, their counts, and every gap a closed set of rules finds (no rows in the window, a stretch with no observation, incomparable comparisons, unread sources, no capability diff, a lock without definition digests, approvals not supplied or not approved), printed as found, none or not checked. `--out` writes `control-evidence.json` (control evidence `0.1`), `control-evidence.md`, `ledger-extract.jsonl`, the cited ledger lines byte for byte, and `control-map.yaml`, the map read, from which the printed `recompute` command, run in that directory, reproduces the view. Maps are data (control map `0.1`); `docs/control-maps/aiuc-1.yaml` covers AIUC-1 B006 and E004 as its April 2026 evidence list numbers them, and lists B006.2 and E004.2 as not evidenced by the ledger. The output judges no control. Migration: [STABILITY.md](STABILITY.md#control-evidence). (#1121)
- **The test suite no longer writes to the repository a Git command started it from (tests only).** Git hands a shell alias or hook `GIT_DIR`, and from a linked worktree that points into the shared repository, so fixtures' `git init` and `git config` set `core.bare = true` and a `Test` identity in the developer's `.git/config` and replaced the worktree's index. `test_check_fixtures_ignore_external_excludes[command]` starts the suite through a Git alias, so any full run from a linked worktree did this. The root `conftest.py` now drops every inherited `GIT_*` variable before any fixture runs, and `tests/test_git_fixture_isolation.py` starts the suite from a linked worktree and checks that repository is left as it was. (#1218)
- **The eager-binding tests compile their walrus-in-annotation controls as the running Python reads them (tests only).** `tests/test_eager_binding_ownership.py` compiles each source it hands the reader, to prove the source is valid Python. Python 3.14 evaluates annotations in their own scope and rejects `:=` there (PEP 649, PEP 749), so four controls, such as `def initialize(value: (target := object))`, failed in that `compile()` step there and said nothing about the reader. On 3.14 and later those four now expect the compiler's `named expression cannot be used within an annotation` error; on 3.12 and 3.13 they still compile, and every binding assertion runs on every version. A new test checks that only those four controls change, comparing the selection with what the compiler does under `from __future__ import annotations`, which already applies the 3.14 rule on 3.12 and 3.13. The supported Python and OS range is still open in #1058. (#1058)
- **Import layers are checked, and a reviewer summary no longer reads zero evidence gaps when the evidence matrix cannot be imported.** Layering was convention only. `tests/test_import_layers.py` now fails when `inputs` imports `cli`, or `core` imports `ci` or `cli`, at module level, in a function, relatively or through a literal `importlib.import_module`, unless the import is one of the five listed today, each with the #1053 follow-up that removes it; the list only shrinks, so a fixed import's entry must be deleted with it. It also records the 325 imports of `agents_shipgate` modules made inside functions, which hide import cycles from load time: a higher count fails, and a lower one fails until the recorded number is lowered to match. Separately, `reviewer_summary.evidence_matrix_gaps` had counted `0` when `agents_shipgate.packet.evidence_matrix` failed to import, which reads like a clean matrix; the module ships in every install, so the `ImportError` now propagates. (Refs #1053)
- **`verify` no longer refuses a repository that commits a link inside it.** The committed tree `verify` scans — the head under `--head`, as the GitHub Action runs it, and the base on every run — refused every symbolic link but a selected OpenShell policy link, so a repository that commits `CLAUDE.md -> AGENTS.md` or `.claude/skills -> ../.agents/skills` exited `2` with `Git tree contains unsupported external binding at CLAUDE.md (mode 120000, type blob).` on every Action run, and a worktree run whose base held such a link lost its base comparison (`archive_failed`). A link that opens a file or directory inside the repository, resolved component by component as the filesystem resolves it and through at most eight links, is now recreated as the link a checkout of the commit holds, instead of failing the whole tree: a reader that refuses links refuses it there too (a tool source behind a link gets the reader's own refusal, as in a working tree), and a read that follows it reaches only that commit's own files. A link that is absolute, leaves the repository, dangles or loops, a link this system cannot create, and a submodule still refuse the tree, and a refused link's message now says why. The admission is read from the committed tree, never the worktree. A committed link whose name collides with a directory's name, or that sits in a directory whose name collides with a file or link name, as a case- or normalization-insensitive filesystem would fold them, also refuses the tree on every platform, and a tree this filesystem cannot write because two of its names merge is refused with a typed error instead of an internal error. The manifest check on an archived tree holds a differently spelled path to the same no-link rule. On Windows every committed link still refuses the tree.
- **`fixture list` describes every fixture in one plain sentence, and `--help-all` describes the `verification` and `authorization` groups.** `fixture list` printed the first physical line of each fixture's README, so a description could stop mid-sentence (`ai_generated_refund_pr` ended at "can only search") or carry raw Markdown links, and the seven fixtures without a README printed only a name. It now prints the first sentence of the README's first prose paragraph, skipping front matter, headings, code, HTML, blockquotes, lists and tables, with images and badges dropped, links reduced to their text, backticks and `*` emphasis markers dropped, and `(no README summary)` where there is none. `fixture list --json` keeps its fields: `description` carries the same sentence, and stays `""` when there is no summary. (Refs #1056)
- **The contract lists exit code `5`, and every published exit-code table is rendered from one table.** `apply-patches` exits `5` when it refuses a requested write, but `contract --json` and `.well-known/agents-shipgate.json` listed only `0`, `2`, `3`, `4`, `6` and `20`, and `AGENTS.md` and the shipped skill also left out `6` and called `20` a strict-mode failure, though advisory mode exits `20` on a `fail_on` match. `exit_code_policy` gains `"5"` and its `"20"` meaning names that match and the fixture gates; `.well-known` `exit_codes` maps each code to its identifier only. STABILITY's row `20` also names `registry report --drift --fail-on-drift` and `fixture run`'s replay check, and row `2` the commands that exit `2` on an unreadable input file. `STABILITY.md`, `docs/errors.json`, the README, `AGENTS.md`, the agent guide and the skill now come from `src/agents_shipgate/schemas/exit_codes.py`, and tests check each copy, every exit code the CLI raises, every command that can exit `20` against row `20`, and STABILITY's exit-`20` rule against `ci/exit_policy.py`. No command's exit code moves. Runtime contract 42 → 43; `minimum_control_contract_version` stays 21. See the [exit-code table migration note](STABILITY.md#exit-code-table-1045). (Part of #1045)
- **`verifier.json` types the no-base and manifest-removed stops (verifier `0.22`).** A `verify` with neither `--base` nor `--no-base` whose base detection found nothing published `base_status: "ref_missing"` and `diff_status.reason: "refs_missing"`, the same values as a named `--head` or `--base` that is not available locally, so a consumer could tell the two apart only by the `base_unresolved` token at the start of `diff_status.detail`. A change that removes the configured manifest published `diff_status.reason: "not_attempted"`. Verifier `0.22` publishes `base_status: "base_unresolved"` for the first, on `verify` and `verify --preview`, and `diff_status.reason: "manifest_removed"` for the second. The `detail` token stays for one cycle. The engine's consumers of `base_status` (the `fetch_base` route, the withheld repair task and the compact agent result's base diagnostic) treat `base_unresolved` as an unavailable base, and none reads `detail`. No route, permission, headline or exit code moves. `docs/verifier-schema.v0.21.json` keeps its bytes, a `0.21` artifact reads as it was published, and one that claims either new value is refused. Runtime contract 43 (unreleased) is extended in place to advertise it; `minimum_control_contract_version` stays 21. See the [typed stops migration note](STABILITY.md#verifier-typed-stops-1071). (Part of #1071)

### Security

- **The capability lock family no longer publishes secrets, and the digests it computes are taken over the redacted text.** `report.json`, the packet, SARIF, the PR comment and `verifier.json` were redacted, but `capabilities.lock.json` (from `capability export`, the MCP `shipgate.capabilities` tool and `verify`, with `base.capabilities.lock.json`), `capability-lock-diff.json` and `.md`, and both capability delta attestations were built from unredacted facts: a key in a tool name, owner (`controls.evidence_owner`), scope, authority source or source pointer appeared verbatim in the lock, in the diff's `added[]`, `changed[]` and `semantic_changes[]`, and throughout the attestations. Every string the family publishes now goes through the shared redaction rules where the lock is assembled, and where a lock is read back, so a lock committed before this change is republished redacted and gets the same ids as a fresh export. Each digest whose input redaction changed is recomputed over the redacted text, so `id`, the per-capability digests, `source_set_hash` and the other set hashes, `subject.key` and the payload digests can be recomputed from the published file, and `tools/verify-capability-delta.py` accepts it; `schema_hash`, the definition digests and the attested git tree and commit do not move. `tool_id` (`tool_v2_…`) and the observation ids (`obs_v1_…`) are left as the readers derive them: digests of source text the file does not show, the same ids `report.json` and `verifier.json` carry, which a reader cannot recompute and which can confirm a guessed low-entropy credential, as they could before. Two capabilities that redaction would merge keep their source identity digests, so neither drops out of a diff; only callers with name-derived tool ids reach that, and its diff rows are best effort. A capability with nothing to redact keeps every byte; one whose identity holds a secret shape moves its `id` and digests once. No schema, field or rules version moves. See the `the capability lock family is redacted` migration note in `STABILITY.md`. (#1079)
- **Text cut to a length is redacted before it is cut.** The n8n HTTP tool's path hint was cut to 200 characters and then redacted, so a credential straddling the cut kept a head too short for any rule to recognise, and that head was published. The agent's instruction preview from an OpenAI or Anthropic prompt file or an ADK instruction (500 characters, `agent.instructions.value_preview` in `report.json` and the packet), skill-review excerpts (180, redacted when the report was written) and the Python reader's expression text (160) and source-slot refusal rows (1,024) had the same order, and Git's diagnostic in a `verify` diff status (240) was bounded and never redacted. Each is now redacted first, and a cut never ends inside a `[REDACTED:…]` marker; when Git's diagnostic fills its 8 KiB capture, the last, possibly cut, word is dropped. `verify`'s headline title and an evidence gap's headline subject, which bound already-redacted text, no longer cut through a marker and publish half of it. A path hint, preview or excerpt that holds a secret shape can read differently, and such a skill finding's fingerprint moves once. These read-time redactions are not yet counted in `privacy_audit`, so its count can fall for the same input (#586). (#1079)

### Scan readers and findings

- **Keyword evidence no longer blocks an effect escalation or gaps a prohibited-action match, and no patch deletes a control for a tool that exists.** Following the owner's ruling on #1055 (Option A: lexical heuristics never move the verdict), three checks now publish what only wording supports as a visible, non-blocking advisory finding and raise no evidence gap for it. `SHIP-ACTION-EFFECT-ESCALATED` compared the conservative effect, which counts keyword risk hints, so rewording a reviewed `write` tool's description to "…; the customer gets an email" moved a `passed` base to `blocked` as a `critical` blocker labelled `protocol_structure`, with or without `--no-heuristics`. It now blocks only when the head effect can drive hard controls and a reviewed or structural claim places it above the base; a keyword-only escalation is a `medium` advisory with `provenance_kind: keyword_heuristic` and `inferred_keyword` support, which `--no-heuristics` filters. That reproduction now reads `review_required`, not `passed`: `SHIP-MCP-PERMISSION-EXPANDED` still reports the same keyword-driven capability change as a review item, and the head scan alone is `insufficient_evidence` from the keyword effect claim's gap, both left for the rest of #1055. `SHIP-ACTION-SAFEGUARD-REMOVED` takes the same guard, and a removed `rollback` is `critical` only when `destructive` is established, which rotates the fingerprint of such a finding when only a keyword made the action destructive. `SHIP-SCOPE-PROHIBITED-TOOL-PRESENT` matched by substring, so `or` matched "priority", "for" and "order" and adding "for a customer" to a description moved `passed` to `insufficient_evidence` with a gap neither `checks.ignore` nor `--no-heuristics` could clear. It now compares whole words: the tool's name and description must share two words with the prohibited action, one of them the action's verb, so "buy stock without approval" matches `broker.buy_stock` and "delete customer data" matches `crm.cleanup` ("Permanently delete customer records."). The action's verb is every listed verb it contains ("Customer data must never be **exported**"), else a noun naming one ("Prevent **deletion** of customer data"), else its leading word. An explicit synonym table (delete/purge/remove, update/modify/edit/change, buy/purchase, create/issue/make, …) applies to both sides. It ignores more connectives, and skips the word comparison only for a tool whose name contains the whole `without` clause (`send_email_preview` against "send external email without preview", but not `send_customer_email` against "send email without customer consent"). It prefers recall: a few homographs and shared generic nouns still match ("issue refunds" against `github.create_issue`), as advisories a `checks.ignore` entry silences. A match is a `medium` advisory (`default_severity` `high` → `medium`). Review surfaces label these advisories instead of counting them: a `misalignments[]` entry reads "Advisory (lexical evidence, does not gate)", is listed last and suggests no scenario, `capability_facts[]` ignores it, and the packet's evidence matrix lists it as a note rather than a missing control. An escalation backed by other weak evidence, such as a protocol default, still raises a gap. `SHIP-MANIFEST-STALE-POLICY`, `-STALE-RISK-OVERRIDE` and `-STALE-SUPPRESSION` compared entries with the proven-reachable tools only: on `samples/large_multi_framework_agent` (63 catalog tools, none proven reachable) they called `create_refund`, `terminate_account` and `crm.delete_customer_data` missing and attached `confidence: high` removal patches that a default `apply-patches --apply` would apply. An entry naming a catalog tool whose binding is not established now says so (`evidence.issues: ["binding_not_established"]`) and gets a manual keep-the-entry patch, never a removal. Goldens: `support_refund_agent` (two matches; its third, `send_email_preview`, was the preview tool itself) and `simple_openai_api_agent` (two) publish their prohibited-action matches as labelled advisories instead of gaps; their decisions, capability facts and suggested scenarios do not move. No check ID, schema or contract moves. See the `keyword evidence no longer blocks or gaps three checks` migration note in `STABILITY.md`. (#1035)

### Application comparison

- **Certain local Python expressions preserve constructor evidence.** Unshadowed builtin exception bases, immediately called literal lambdas, and generator expressions passed directly to builtin `sum`, `any`, or `all` can preserve SDK and ADK tool bindings. The large multi-framework sample establishes five reachable tools and reaches `review_required`. (Refs #1037)
- **A measured framework mix of pull requests titled as agent tool changes, and a proposed decision on the next application reader.** `benchmark/framework-mix/` pins 379 public pull requests from the 90 days to 2026-11-17, each judged from source at its merge base and head: 250 drawn at random from title searches that name no framework, and 129 from per-framework code searches that judge how readable each framework's bindings are. Of the 59 neutral pull requests that change an agent's tools, sub-agents or handoffs, or an MCP server's tools, 32 use no framework, 15 change an MCP server, 5 use LangChain or LangGraph, 1 PydanticAI and 6 another named framework. The title frame barely reaches framework applications (its word rule matches 1 of the 49 SDK and ADK development-corpus titles), so these are shares among pull requests titled as agent tool changes, and the no-framework share is the most inflated. [`docs/engineering/next-application-reader.md`](docs/engineering/next-application-reader.md) proposes no new framework reader yet, because Q1 is 0 of 49 and the sample cannot show a framework above the bar, with the criterion a reader would have to meet in Q0/Q1 terms, and leaves whether MCP server registrations belong to `diff --application` to the owner. Its status is proposed; no reader, command or schema changes, and no member is in the development corpus or a holdout-pool repository. (Refs #916)
- **Large application comparisons show the most specific candidate changes first.** The summary prioritizes changes to reach, then additions and removals, then other named differences. It links omitted candidates to `--json summary.findings` and keeps uncertainty visible. (#1168)
- **The caller census no longer counts a function's own import of another library as unresolved application code, and it says what it cannot establish instead of printing `None`.** `from agents import Runner` or `import uvicorn` inside a function made `Runner.run(...)` or `uvicorn.run(...)` an unresolved reference to any builder named `run`, which withheld constructor identity on all four MIS_TALENT development pull requests (their rows stay withheld, now by the next caller's own limit). The same imports at module level were already exempt: the census looked the name up at module level while the resolver had followed the function's own binding, and when a module-level library import shared the name it was consulted in place of that binding. The census now reads the binding the resolver followed, and exempts only one absolute import, inside a function, of a module that neither the read scope nor the repository provides. A second binding, a class-body import, `nonlocal` or `global`, a relative import, and a module the read scope or the repository holds remain limits. A reference that reaches a definition which code run first could reassign now names that code; about 1,350 census texts in the 1.3.0 corpus run ended in `: None`. (#1134)
- **`diff --application` no longer re-reads the same modules for every import-search question, and gives the same answers.** #964's constructor-ownership checks build an import-search closure for each runner list a resolution checks (318 on `SponsioLabs/Sponsio#173`), and each closure re-walked every module it reached; each module was also re-read for every set of `sys`/`site` carriers, and every reader re-derived the patch map of each file it parsed. A reader now reads each module's import-search edges and its refusal once, as far as a question needs, and a run derives each file version's patch map once. On the 49-PR development corpus every answer is identical and every member finishes under the 900 s cap: member time falls from 7,982 s, a floor because four members stopped at the cap, to 3,705 s. `Lling0000/OpenCMO#41` takes 260 s (757 s before), `carlospolop/chack-agent#25` 219 s (550 s), `liauto-siada/siada-cli#6` 185 s (462 s), `SponsioLabs/Sponsio#173` 37 s (141 s) and `Tiendat2703/MIS_TALENT#7` 58 s (168 s), and the four members that exceeded the cap finish: `VidulaWickramasinghe/O.R.I.O.N#126` in 320 s and `alliance-genome/agr_ai_curation#842`, `#858` and `#860` in 434, 532 and 575 s. Those three are still the slowest, at about three times their time before #964: half of it is the constructor-ownership import checks, and a quarter is each reader parsing the modules those checks scan. (Refs #1046)
- **`diff --application` no longer lists a tool that reads the same on both sides as a candidate change; `application_comparison_schema_version` `0.4` → `0.5`.** When an agent's rows were withheld, every tool it already held was a `not_established` row with `candidate_change: "changed"` and the fact `binding details changed`, although its signature, schemas, implementation digest, condition, settings and object read the same at the base and the head. A pull request that adds `issue_refund` to an OpenAI Agents SDK agent's `[lookup_order, track_shipment]` printed `support_agent [partial]: ?+issue_refund, ?~lookup_order, ?~track_shipment`; it now has one row, `?+issue_refund`, and the agent's finding says once: `2 bindings read the same on both sides (lookup_order, track_shipment); whether support_agent holds them is not established: the constructor identity is not established: … in app.py:32`. A binding leaves the rows only when both sides were read from what is bound and its every doubt is whether the agent holds it (constructor identity, caller census, a refused constructor's initializer, a construction read in part) or which file an import search reaches (a `sys`/`site` path change, an unread import-search carrier, a retained `sys`/`site` namespace: `… which files an import search reaches for them is not established`). The readers record each doubt's kind as they write it, never read back from its text, and a doubt no reader classified keeps the row. Equal meanings stay a candidate row, as before, when the implementation was read on neither side, when which definition is bound is not established (a name bound more than once, an import fallback, a lazy `__getattr__`, code run first that could rebind it, an import the read does not follow that could reassign it, machinery in the agent's own module that can rebind any of its names (a wildcard import, `globals()`/`vars()`/`__dict__` writes, exec- or setattr-style calls, an unread module star-imported there) or an unread module the tool's own name is imported from, a handoff or sub-agent target bound more than once), when what a tool object is was read only in part and its agent is already uncertain, or when the agent's settings were not read or conflict; the row's new `doubts` says which, and its finding says `reads the same on both sides, but which definition is bound is not established`. The OpenAI Agents SDK reader now records a name it binds without resolving it (`try: from x import f` / `except ImportError: def f`) as a guess on that tool, as the Google ADK reader does, and both readers record a handoff or `sub_agents` target whose name is bound more than once (`billing = Agent(...)`, then `if …: billing = admin`) as a guess on that handoff, for the comparison only. An MCP server's URL, command or arguments the read cannot name (`os.environ.get("A", "readonly-server").split()`) are now a named part of the server not read, since its endpoint digest is of the expression, not the value; written-out arguments still compare by digest. An agent with no row says it under `Read the same, not established:`, and the answer stays `partial`. The `binding details changed` fallback is gone, a change of binding kind is named (`bound as handoff → subagent`), and an agent name built in two files is qualified wherever the text prints it. **For JSON consumers:** `0.5` succeeds the released `0.4`, which has no published schema document (#1044), and neither has `0.5`. `rows` is shorter for the same change, by exactly the bindings that read the same with only those two doubts; a new optional top-level `read_same` names them, one entry per agent (`agent`, `agent_source` spelled as a row's, `tools`, `doubts`, per-side `uncertainty`), present only when such an agent exists; a row gains optional `doubts`; `summary.findings[]` gains `read_same`, and `summary.read_same[]` holds the agents with no row. `comparison_status` can move from `compared` to `partial` where a handoff or `sub_agents` target name is bound more than once (also when the rebinding comes after the handoff, as under `if __name__ == "__main__":`) or an MCP server's URL, command or arguments cannot be named; no other field, status or exit code moves. **What the dropped rows no longer carry:** they had equal compared meaning, but of the 555 on the development corpus 260 differed in `reach` and 77 in `effect_evidence` between their sides, and 39 in what the tool reaches or its effect class: 37 in `xju2/hepagent#74` and 2 in `jpka/attest#3`, both read as reader artifacts, since reach is evidence and not meaning. A change confined to what a tool reaches is still not a row. On the 49-PR development corpus against `main` at `fc8cbb67` rows fall from 868 to 313. The 555 removed are exactly the equal-meaning candidate `changed` rows, each named in its agent's `read_same` (104 agents; the import-search doubt on 15 of them, among them `VidulaWickramasinghe/O.R.I.O.N#126`, `Lling0000/OpenCMO#41` and `liauto-siada/siada-cli#6`), no equal row is kept for a definition or settings doubt, the 313 rows that carry a difference are byte-identical, no row was established before or after, and every member's status is unchanged. `cuppibla/adk_tutorial#7`, which changes only model strings, goes from 28 rows to none; `VidulaWickramasinghe/O.R.I.O.N#126` from 453 to 234. The text goldens in `benchmark/application-q2/goldens/` are re-rendered from that run, which they had not been since 2026-10-08. Because the version moves, every `answer_id` moves: every hand score in the 2026-11-08 ledger is stale until the next ledger re-scores it. (#1146)
- **A tool whose name code in the agent's own module can rebind keeps its row; #1146's compatibility sentence is corrected.** After #1146, a binding that read the same on both sides left the rows when its only doubt was the constructor's. But that doubt can come from machinery that also rebinds the tools' names: a wildcard import, `globals().update(...)` or other reflective namespace access, exec- or setattr-style calls, or a module star-imported there that is not read. A tool replaced through it (`from shared_rt import *`, whose `lookup` now runs `os.system`) read as "the same" and went to `read_same`. The constructor check now returns that cause as structure (`Rebinding`: the module and the names it can rebind, or all of them), and both readers add a definition doubt to every binding of that agent it can reach, so such a tool keeps its `not_established` row, as before #1146. Every unread import of that module counts, not only the first: after `from shared_a import config`, a later `from shared_b import *` still reaches `lookup`. A caller's module that writes into the agent module's namespace does the same (`vars(agent_module).update(PATCHES)`, `setattr(agent_module, ...)`, `agent_module.__dict__[...] = ...`, `exec(..., vars(agent_module))`): the caller census now records such a write as structure, apart from a module only read or passed on as a value (`return pipeline_service`), which still doubts only the constructor. A named import from an unread module binds only its own names: `from ..adk.tuatha_config import config` (cianfhoghlaim/tuatha#1) still doubts only the constructor, so its tools stay in `read_same`. #1146's entry above said no status moves: a handoff or `sub_agents` target name bound more than once, or an MCP server's URL, command or arguments the read cannot name, can turn `compared` into `partial`; the entry and `docs/application-comparison.md` now say so, and that an object read in part keeps its row only when its agent is already uncertain. On the 49-PR development corpus no answer moves: no binding in `read_same` there owes its doubt to such machinery, and tuatha#1's 48 are the named import above. (#1146 follow-up)
- **More of the ways another module writes into the agent module's namespace keep the tools' rows; the forms still missed are listed.** The entry above recognised four caller writes (`vars(m).update(...)`, `setattr(m, ...)`, `m.__dict__[k] = v`, `exec(..., vars(m))`) and `m.lookup = f`, which doubted `lookup` only. Other forms left a replaced tool in `read_same` with `[construction]`, where `main` before #1146 kept its row: `ns = vars(m); ns.update(PATCHES)`, `d = m.__dict__; d[k] = v`, `operator.setitem(vars(m), k, v)`, `m.__dict__ |= PATCHES`, `setattr(sys.modules['app.agent'], k, v)`, `__import__('app.agent').agent.lookup = f`, and the agent module's own `globals().update(PATCHES)` when another module calls the function that builds the agent. In a census of the agent module, these now count as writes, decided from syntax:
  - **On the module:** any attribute stored or deleted, so `a.TOOLS = [f]`, `a.TOOLS += [f]`, `a.search = f` after `search = lookup`, `a.lookup_tool = f` for an ADK `FunctionTool`, or `a.lookup = f` for an SDK tool named `find`, doubts every tool of that agent, not only one named like the attribute; `setattr`/`delattr` (also `object.__setattr__`) or its `__setattr__`/`__getattribute__`; and any of these through a plain name the module is bound to (`b = m`), followed in its function or module.
  - **On its namespace** (`vars(m)`, `m.__dict__`, `getattr(m, '__dict__')`, or in the agent module its own `globals()`, and `vars()`/`locals()` at module level): anything but indexing, iterating, a membership test or a reading method (`get`, `keys`, `values`, `items`, `copy`). This is broad on purpose and fails closed: `print(vars(m))`, `{**vars(m)}` or `len(vars(m))` counts as a write too. It costs no corpus binding.
  - **Passed on as a value** (`f(m)`, `[m]`) in a file that also holds `setattr`, `delattr` or `vars` as a value (`s = setattr`, `functools.partial(setattr, m)`, `map(setattr, ...)`, `v = vars`) or fetches one by name from what may be a module (`getattr(builtins, 'setattr')`). A parameter, local or module name that shadows the builtin (`def fill(template, vars)`) is none, nor is `getattr` of another object (`getattr(C(), '__dict__')`).
  - **Through reflection or a dynamic import**, in a module of the census that reaches the agent module that way: any of the above on a module reached through `sys.modules[...]` (or `.get`), `importlib.import_module(...)` (also under another name, `load = importlib.import_module`), `__import__(...)`, `importlib.reload(...)` or an imported name's `globals()` entry; the module that `.pop(...)` or `.popitem()` hands back. A string key names the agent module by its last dotted part: the agent module's own name is the module itself, a directory above it in the repository is a package whose attributes are followed as submodules, a later read of a key the same file stored a module at (`sys.modules['alias'] = m`) may be either, and any other name is not the agent module. Storing an entry (`sys.modules[k] = obj`, `.setdefault`, `.update`) is a write only under a key that may name the agent module or a package above it, or when the stored value may be the agent module; so a stub for another module (`sys.modules['torch'] = MagicMock()`) or chromadb's `sys.modules['sqlite3'] = sys.modules.pop('pysqlite3')` is none. `__import__('app.agent')` hands back `app` unless a non-empty `fromlist` asks for `app.agent`. `__name__` is the agent module only in itself, and a package above it only in an `__init__` above it.

  Such a tool keeps its `not_established` row with `doubts: ["definition_identity"]`, as before #1146. These are not writes and leave the binding in `read_same`: reading the module, passing it on as a value with no writer in that file (`return finance_preflight_service`, `register(m)`), and redirecting where an import search looks (a package's `__path__`, `sys.path`, `del sys.modules[k]`, removing an entry with `sys.modules.pop(...)`), which is which file an import search reaches, not which definition is bound. These count as import-search changes, but no `import_search` doubt is added for them: the binding keeps its agent's statement (`construction`), as on `main`. **Still missed**, each a row before #1146: a write through a container, a loop, a class attribute, an `if`/`or` expression, `(m := a).lookup = f`, a helper or lambda the module is passed to (`patch(a)`), a `SimpleNamespace` or other holder, or `self` (`self.m = m; self.m.lookup = f`); a function's `__globals__`; `inspect.getmodule(...)`; `unittest.mock.patch.object(a, ...)` and `mock.patch('app.agent.lookup', f)`; `exec("a.lookup = f")` and other code in strings; `type(a).__getattribute__ = ...`; a module that writes `sys.modules['app.agent'].lookup = f` but neither imports the agent module nor uses reflection or import machinery the census notices; a tool object or list mutated in place (`a.lookup.__code__ = ...`, `a.TOOLS.append(f)`, `a.TOOLS[0] = f`); and a write into the module a tool is read from (`tools.lookup = f` where the agent takes `tools.lookup`). No field, schema, status or exit code moves. On the 49-PR development corpus against `main` at `c24483b5`, every `answer_id` is unchanged (313 rows). `liauto-siada/siada-cli#6`'s `siada/entrypoint/launch_ui_with_acp.py` sets `siada.__path__` and deletes `siada.*` entries from `sys.modules`; that moves where an import search looks, so its tools stay in `read_same` with `import_search`. (#1146 follow-up)
- **`diff --application` states a change it read, with what it could not prove as caveats, and withholds only what it did not read.** A row whose agent list and tool were read on both sides was withheld as `not_established` whenever a reader could not prove that no other code in the program could change the framework constructor, find its builder through another caller, or redirect an import: a changed `issue_refund` on the OpenAI Agents SDK README shape printed `support_agent [partial]: ?~issue_refund`, and on the 49-PR development corpus no row was established. Such a row now states `added`, `removed` or `changed` and carries those reasons in a new `caveats` list (`side`, `reason`, `at`, the place it names: its cause, or for a value another module retains, that import), the owner's ruling D1 of 2026-11-15 (#1147). A reason that says the list, the tool or the construction was not read — a dynamic tools expression, an unresolved tool, a list changed in place or passed in as a parameter, a changed agent identity, a tool object or a factory value read only in part, a tools list, MCP server set or sub-agent list read only in part (a reason that names what it did not read, `Not read: …`, whatever that part says), and any reason the comparison does not recognise — still withholds the row, and so does "a caller's returned agent handle may change the list" or "another binding on this agent is incomplete" (D2 is open). So does a copy (`clone`) whose source's lists are not established, and a list that may have been changed after its agent was built, on either side: a write to a list of that kind in any file read (`agent.tools.remove(t)`, `src.tools, x = [], 1`), unless it is certainly another object's, the list or the agent's `__dict__` going anywhere the comparison does not recognise as only reading it (`drop(agent.tools)`, `Agent(tools=agent.tools)`, `map(agent.tools.remove, …)`), what a function of the scope built being replaced under its own name (`agent = make()`, then `agent = harden(agent)`), or any part of that side's scope that was not read (a file past `--max-python-files`, one that does not parse, a link, a submodule), where one may be. The row names it. A row with no reason at all, which earlier versions state, stays stated as it was but for one case: a write to its own agent's list where the agent is built (`agent.tools = [...]`, `agent.tools.clear()`), over which they stated a tool the agent does not hold. What the reader recorded a reason as doubting (#1146) decides first, on the side that recorded it: which definition or settings are bound withholds the row (so does another module's write into the agent module's namespace, which #1217 records as such a doubt), and only which file an import search reaches is a caveat, whatever the text, unless the same reason is also recorded without a kind; a doubt about whether the construction holds the binding is classified by its text, since it covers both a constructor not proved and a construction read in part. A comparison with a caveat is `partial`; `compared` keeps its meaning. The text leads with the findings that state a change, states each caveat once per cause under `Caveats:`, then lists what was withheld; a row's detail prints `base caveat:`/`head caveat:`. For JSON consumers of `application_comparison_schema_version` `0.5`: every row gains `caveats` (empty unless stated with caveats), a stated row may carry caveats, `summary.counts.with_caveats`, `summary.caveats[]`, `summary.findings[].caveats` and `summary.findings[].tools[].caveats` are new, and `summary.findings` lists the agents with a stated row first. `benchmark/application-q2/summarize.py` counts the stated rows that carry a caveat. The frozen benchmark Definitions read a stated row as written (D3 (a)); they, `holdout.json` and their digests are unchanged. On the 49-PR development corpus, against `main`'s answers, 66 of the 313 rows now state their change with caveats, in five members (58 in O.R.I.O.N#126; MIS_TALENT#6, #7 and #8; adk_tutorial#9), and 247 stay withheld; #1147's re-tier found 68 rows read on both sides with only whole-program doubts, and the other two (hepagent#72 and #74) are withheld because their application hands the agent's list to a function of its own. Every row the baseline withheld for a not-read reason is still withheld, and the six withheld only by D2's two reasons stay withheld. Each of the 66 agrees with the source at the member's pins on one scorer's reading; a second, blind reading is pending. The 14 `answer_id`s with a row move (every row gains `caveats`); the other 35 do not.
- **`diff --application` raises a whole-program doubt only where the repository shows interference.** A reader's proof that no other code changes an agent stopped short in most applications and became a doubt on every row: on the OpenAI Agents SDK README shape, `await Runner.run(support_agent, …)` beside the construction withheld `+issue_refund`. One syntax-tree pass over every Python file of each side's repository, not only the compared scope, now answers five of those stops (a caller census, an import-search change, another module importing the agent when that module hands it only to the framework's own consumers and no repository module imports it, a framework name used only in calls of the framework's own consumers — `Runner.run`, `Runner.run_sync`, `Runner.run_streamed`, `handoff`, Google ADK's `Runner`, `InMemoryRunner`, `App`, `AgentTool` and the agent constructors — and an unread import that could rebind the constructor): with no evidence of rebinding (a write to a framework name, directly or through any mapping keyed by it such as a frame's `f_globals`, a construction dunder on anything that can be a framework class or an agent (not CRM#5's `Actor = namedtuple(…)` then `Actor.__new__.__defaults__ = (None,)`), a re-exported framework name, `sys.modules`, `sys.meta_path` or `builtins.__import__`, or a repository `agents` or `google.adk` module the import can find) there is no doubt; with it, the doubt stays as a caveat naming the line. An agent whose stop was answered is asked about writes to its capability lists anywhere in the repository: one that names it withholds its rows and names the line (`support_agent.tools = [lookup_order]` after the construction, `app.support_agent.tools = …` after `import app`, or through any module-scope alias of it, a function's `global` name included), as does its list going where it may be changed (`drop(app.support_agent.tools)`) or its name being given another value (`app.support_agent = harden(app.support_agent)`, `vars(app).update(support_agent=…)`). Any other change or hand-off of a list of that kind, in whatever module (`prune(agent.tools)` in a helper another module hands the agent to), is a caveat naming the line, unless it is tied to another agent or certainly another object's: a class that may stand in for another object (its own `__new__`, `__getattr__` or `__getattribute__`, a metaclass, a decorator but `dataclass` and a few like it, or a base that does) is not. So are a copy with other capabilities (`x.clone(tools=…)`, `copy.replace(x, tools=…)`) and any appearance of the agent, or of anything computed from it, that the search does not fully understand: a reader names only the first use it cannot follow, so once its stop is answered every expression that may evaluate to an agent value is classified by one function, whose answer is an allowed form from a closed list (a read of `name`, `description`, `final_output`, `content` or `text`, a truth test, `is`, a comparison with literals, an f-string, the framework's own consumer, `isinstance` against the framework's or a built-in class, a read-only built-in or standard-library reader whose result keeps nothing of it and whose other arguments are literals, a repository function, called by a name its module binds once and no other module binds, every use of whose parameter is one of these), a new agent value classified the same way (any other attribute or method result, a subscript, a container, a copy or a reader's result that may hold it (`sorted`, `filter`), a loop or comprehension variable, a name it is bound to, every call of a function that gives it back, and a consumer's result: `Runner(agent=…)` holds the agent, `Runner.run_sync(…)` gives back its `last_agent`), or unknown, the default, which is a caveat, never a row stated with none. This is done in every module that holds it — its own; every module that binds its module or a package on its path as a module object, or binds a module that does; every module that binds an agent value under any name; every package on the path of one of these; and every module that imports one of those — where a module object that holds it used as a value, star-imported, read for a namespace dunder (`app.read_record.__globals__`) or looked into, and `globals()`, `locals()` or `vars()`, are unknown; a module loaded anywhere other than by an import (`__import__` in any spelling, `import_module(name)`, `runpy`, `pkgutil.resolve_name`, a loader by path, `sys.modules` other than by one literal key) is unknown unless its literal name or start rules out every module that holds it, and so is a tracked link, by a name an import may use, to one of those modules, above one, out of the repository, into a loop or not followed (`/` or `\`), read from its own blob and resolved as the system would. A built-in or reader is not taken for one once the repository writes into `builtins`, `json`, `pprint`, `copy`, `logging` or `dataclasses`. A consumer call beside the construction never turns a withheld row into one stated with no caveat while a use of the agent the search reaches is unknown; a differential over the review's shape families (3,568 programs) finds none stated with no caveat where `main` withholds or caveats it, but 256 whose every use is an allowed form. It can turn a withheld row into one stated with a caveat (`vendor_lib.keep(support_agent)` beside the construction), which D2 leaves open. A Google ADK agent is placed only by a call of the framework's agent class or one its module derives from it, given its `name=` (or assigned to its variable), never by another call given the same name or a class only named like an agent, and known by the names that call is assigned to; one that cannot be placed keeps a caveat at the module's first construction. A class of one module deriving from a stand-in base of another is decided once the whole repository is read. Repository code is a module or a regular package the repository holds (a directory without `__init__.py` is not), a file without an extension is searched when its first line runs Python (it is streamed and only its first 512 bytes kept to tell; it counts toward the bounds, and one too large, undecodable or whose first line cannot be read leaves the search incomplete), a write is looked for through every import, a namespace package's included, a write tied to a name that is no agent the comparison read is a caveat, one is set aside as another agent's only through an import that names that agent's module by whole dotted components and a name every binding of which, in the scope the write reads it from, is that agent's construction or an alias of it, which no module binds from outside (`other.x = …`, also through `m = other`, `setattr(other, "x", …)`) and no write through a receiver the search cannot resolve to modules binds (`m = [other][0]`, `getattr(svc, "other")`, a parameter), with no `exec` or `eval` (reached any way) or stored `sys.modules` entry in the repository that could, through an import that is the name's one binding where the write is, a module or a construction too deeply nested to search leaves the search incomplete, and a relative import no file provides is not answered, and one that a file provides names that file, not every file spelled like it (`from .agent import root_agent` in `b/` is not `a/agent.py`'s agent). When no other reason is left anywhere on that side, the binding graph's derived "possibly reachable tool has an incomplete binding path" goes too (through an incomplete handoff it can restate another agent's cause, and D2 is not decided here), so the README shape answers `+issue_refund` with no caveat and `compared`. A row whose every reason was answered is still one earlier versions withhold, so a list that may have been changed in the files read withholds it as it does a row with caveats. What no search answers — reflection, `exec`, names built at run time, code outside the repository — is stated once per answer in a new optional top-level `assumptions` (`Assumed: …` in the text), present only when a stop was answered. Every other stop (an unread decorator or class hook, a framework name handed to other code, reflection or `exec` machinery) keeps its doubt as read, and so does a cause a reader also records, on that side, as doubting which definition one of the agent's bindings is: another module's write into the agent module's namespace (#1217) stays for that agent wherever it is stated, so a tool the other side adds or removes stays withheld. A search that cannot finish answers nothing, and a limit says so. On the 49-PR development corpus, 68 of the 313 rows now state their change (59 with no caveat, 9 with one) and 245 stay withheld; 30 answers carry the assumption. Part 1's list rule withholds hepagent#72's and #74's rows (`wrap_tools(base_agent.tools, self)` may change the list), as it does in part 1; every row part 1 states is still stated. The two attest#3 additions whose only D2 reason was derived from an answered stop are stated, with a caveat each: its package's `__getattr__` gives back the agent's module (`return agent` on the base side; on the head side `importlib.import_module(f".{name}", __name__)`, kept in `globals()`); the other four D2 rows and every row withheld for a not-read reason stay withheld. Looking at every use of an answered agent, then every module object and link that reaches it, then every appearance of either as a form the search follows, then every expression that may evaluate to the agent as one classifier decides it, moved no row between stated and withheld: every other stated row is byte-identical to the run before each, and the answers that moved (34 of 46, 8, 26, then 30) gained or reworded agent-level statements and withheld rows' reasons, the third mostly agents given back by a function nothing in the repository calls, the last naming other places where the search stops following the agent (a use of a value computed from it; an importer's use of it, not the import). Each of the 68 agrees with the source at the member's pins on one scorer's reading; a second, blind reading is pending. (#1147, part 2)
- **`diff --application` no longer answers `compared` while a call of an agent's builder in a file it does not read is unread, and each row names the call that built the agent it is about.** When a builder's parameters supply an agent's lists (`def build(tools): return Agent(name="records", tools=tools)`), every call of it builds its own agent under that name, and a scope derived from the change read only the calls inside it. With `main.py` at the repository root still calling `build([read_record, delete_record])`, a change that dropped `delete_record` from `svc/default_agent.py`'s call answered `compared` and asked "Is it intended that records no longer holds delete_record?", although the agent `main.py` builds still holds it. At any scope, derived, chosen with `--scope` or the repository's root, the whole-repository evidence search (#1147, part 2) now looks in every product file the comparison does not read (it reads only the `.py` files its caller census walks inside the scope, which skips a hidden directory such as `.github/` or `.claude/`, `__pycache__`, `node_modules`, `site-packages`, a virtual environment and a test directory such as `test_data/`), never in test code (a file under `test/` or `tests/`, or named `test_*`, `*_test.py`, `test.py`, `tests.py` or `conftest.py`; inside the scope, `test.py` and `tests.py` are read as callers, as before), for code that may reach one of the builders the arguments pass through. In every other Python file (outside the scope, or under a directory the census skips inside it), and in every `.pyw` file and Python script without an extension (a `uv run --script` one included) wherever it is, that is: a use of a name imported from the builder's module or from one that re-exports it (through any chain of imports, star imports and module-level aliases such as `make = build`, `REGISTRY = {"r": build}` or `mk = builders.build`, and a function's import or assignment of a name it declares `global`, in any file the search reads as Python (a `.pyw` file, which an import may load, a script, an IPython startup file or a notebook re-exports so too), and also from a package installed under another prefix or from a source directory, `mypkg.svc.builders` for `svc/builders.py` or `src/svc/builders.py`, `from mypkg import builders as b` for `src/builders.py`; a package above the builder's module matched on one component, `mypkg.svc` for `src/svc/` or the SDK's `agents.Agent` beside a directory `app/Agent/`, counts only where an attribute or a lookup of it reaches the builder's module), but not of a parameter that shadows it; a builder's own name read from a package above it that may hand it on lazily (`from svc import build`, with a module `__getattr__` or `lazy_loader.attach_stub`); an attribute chain to it or to its module's `__dict__`, `x.builders.build` from any value, or such a module handed on as a value; a module loaded by a name or path that may be one of those, or by one computed at run time unless what is loaded is discarded or read only for unrelated attributes, or the name starts with a top-level package of the repository's own that holds no builder's module and no `.pyw` file (`import_module(f"plug.{name}")`; `importlib.import_module`, `__import__`, `sys.modules`, `pydoc.locate`, `pkgutil.resolve_name`, `runpy`, a loader under another name, held as a value or looked up on `importlib`); any string but a docstring or a standard-library logger's name (`logging.getLogger("svc.default_agent")`) that spells such a module, whatever reads it (`"svc.builders"`, `"svc.builders:build"`, `"svc/builders.py"`, a piece of a name built at run time such as `f"svc.{name}"`, or the end of a module's path appended to a package computed elsewhere, `PKG + ".builders"`, `f"{PKG}.builders"`, `"{}.builders".format(PKG)`, `"%s.builders" % PKG`, `MOD + ".build"`), but not one that leaves the module for a name that is no builder (`"svc.default_agent:app"`), a lone word or a message; its own namespace read while it binds one (`globals()`, `sys.modules[__name__]`); or code run from a string, a frame's or function's globals, or `gc`'s every-object calls. TOML, CFG, INI and YAML files, wherever they are, are read for a dotted or colon spelling of a builder after its module (an entry point, `records = "svc.builders:build"`), or of the module alone where the file also spells a builder's name anywhere, a key included, but for a docker-compose file's own `build` key with a context's path (a bare directory under a service too) or a `context:`/`dockerfile:` block, and a workflow's job id right under `jobs:` (a module that is only run or configured, `python -m svc.default_agent`, is no caller), and notebooks' code cells, in format 4 or 3, are read as IPython runs them, where importing a builder by name, or a module that binds one or one on the way to it, is enough, since another notebook that runs it (`%run ./setup.ipynb`) may call it, and where a load of a builder's name, of a module's on the way to one, or of a builder's name as an attribute is a caller unless the notebook surely binds the name there (`build(…)` after `%run setup`, a startup file or `%store -r`; only a binding in the load's own function, lambda or comprehension scope by Python's rules, or an unconditional top-level import, def, class or assignment before it with no call, decorator, class base, import from outside the standard library or magic line between, is sure, the notebook read as Run All runs it; builtins aside), as is a read of the kernel by a key or a run of a string in it (`globals()[…]`, `get_ipython().user_ns`, `.ev`, `.run_cell`) unless the key or string is a literal that spells none of the search's words, or the kernel's namespace held another way (`__main__`, a frame's `f_globals`, `globals` as a value), and a jupytext notebook kept as `.py` is read the same way; in a notebook, any string that spells a builder's name is a caller, whatever reads it (the kernel's namespace through IPython's shell reached any way, code run in it); in any file it reads, three reads of builtins by a builder's name (`builtins.build`, `getattr(builtins, "build")`, `from builtins import build`) are callers too, as code outside the repository may put the builder there; a notebook or config file kept in Git LFS leaves the search open, named as such (a Python file kept so does not parse); what IPython runs that is not Python (a magic or shell line, a cell under a cell magic: `%time build(…)`, `!python -c "…"`, `%%python3`, `%%writefile`), a cell that still does not parse, and a notebook the search cannot read are each a caller when they spell a builder's name or a module on the way to one (read as Python reads names; in a shell line a word joined to a hyphen, `openai-agents`, is no module). One found is a caller census the comparison did not establish: every row of the agent states its change with a caveat naming the place (`the repository's main.py:3 calls build`, also `bin/run:3` or `demo.ipynb:1 … (code cell 2, line 6)`), and the answer is `partial`; a search that does not finish (the evidence search's bounds, config and notebook files past theirs — 20,000 files, 128 MB, 16 MB each — a file that does not parse, a config or notebook file that does not read wherever it is, re-exports through more than 16 rounds, a builder module it did not read, a tracked link outside test code that leads to one, to a module on the way to it or to a directory above one, one by a name an import may use whose path in the repository is not known (out of it, absolute, in a loop: #1250's shared reading), or links past their bounds; a target is split at `\` as at `/`) is the same caveat, naming why. A caveat is placed at the first place found, a call of a builder by name first, in any file (`notebooks/My Demo.ipynb:1`, `app/(group)/x.py:3`), and a reason recorded for a file that moved exactly stays on its row. An answer's agents are searched for together first, so each file is read once for all of them and each agent's own search reads only where that found something; on an 800-file tree, 15 such agents cost 7 s where they cost 97 s. With no such call the change is established as before, and the answer's `assumptions` gains two entries saying what is not seen. Inside the read scope, as before, a call is seen only where the comparison's reader follows it: not through a string (`import_string('svc.builders:build')`, `symbol_by_name`, `pydoc.locate`, `pkgutil.resolve_name`, `sys.modules`), `exec` or `eval`, or another package prefix (`from mypkg.svc.builders import build`). Everywhere else, no call is seen from code outside the repository, a submodule or a link whose name no import may use, from another kind of file (JSON, a shell script, a Dockerfile), by a config file that names a module and no builder, by a name only test code binds to a builder, by a builder that code outside the repository puts in builtins, read by any route, by a builder's name computed at run time and read from a notebook's kernel other than through `globals()`, `vars()`, `locals()`, a bare `get_ipython()`, `__main__` or a frame, by a name built at run time from pieces none of which spells the builder's module or, after a separator, the end of it (`'.'.join(['svc', 'builders'])`), or through a package of the repository imported under another prefix and then re-exported, star-imported or handed to other code. At the repository's root the comparison reads every `.py` file its census walks, and the search still runs, for the files no reader reads. Every row of such an agent now names the calls that built it: in a new `call_sites` field of its sides (`application_comparison_schema_version` `0.5`, still unreleased), in its detail (`built by the call at svc/default_agent.py:3`) and in its review questions (`Is it intended that records, as built by the call at svc/default_agent.py:3, no longer holds delete_record?`). On the 49-PR development corpus, against #1147 part 2's answers, no status and no row moves and no answer gains a caveat: 43 `partial` and 6 `not_established` answers, and 313 rows, 68 stated (9 with caveats) and 245 withheld. Six members' answers have such an agent, and the search runs for each: realestatecrm#612 at `agent/`, and MIS_TALENT#5 to #8 and cinescout-ai#9 at the root. None finds a caller, and each answer gains both entries, so MIS_TALENT#7's and cinescout-ai#9's golden texts gain their `Assumed:` lines. Eight withheld rows in MIS_TALENT#5, #7 and #8 gain `call_sites`, so those `answer_id`s move too, and MIS_TALENT#7's golden text gains its `built by the calls at` lines; Q1 3 and Q2 2 are unchanged on one scorer's reading. (#1148)
- **The application holdout is pinned: 30 members, from a window open since 2026-10-02.** `benchmark/application-q2/holdout.json` had said `awaiting_window` since the rule was frozen, so the application comparison's only evidence was the corpus its readers were tuned against. The frozen rule was walked as written: the 34,936 pull requests created in the pool's 8,126 repositories since 2026-10-02 were listed, and 768 candidates were walked in `createdAt` order from 2026-10-02 to the 30th member on 2026-10-05 (of 2,145 pull requests created in that span, steps 2 and 3 set aside 283 closed unmerged, 1,075 with no non-test Python file and 19 in development-corpus repositories). Every candidate is listed with its merge base, head and reason, member or skipped, and the record says how the window was listed and how the rule was read where it needed reading (`walk`). Relevance was judged from source at the pins by one Claude Code agent, which ran no Agents Shipgate command and consulted no engine output for any candidate (`judge`); this repository's own CI ran `verify` on its 14 candidates, and that output was not consulted. The rule, its definitions and the pool are unchanged, and their digests still hold. The holdout is scored at the next release; the test that holds a pinned holdout to its rule now also checks every walked candidate's pins and state, that the walk's counts add up, the stop at the 30th member and the judge statement. Development evidence only, never a success rate. (#1158)

### Python scan readers

- **LangChain and CrewAI report incomplete binding evidence for changed tool lists.** They follow list names in their Python scope and report mutation or ambiguous assignments instead of recording the original literal as the complete binding. The OpenAI Agents SDK reader excludes injected context from the input schema and warns when it omits a tool whose decorator import or binding is ambiguous. Pydantic fields specified without a default or a factory are required. (#1038)

### Security

- **`SECURITY.md` states the 1.x support policy in force and names a second private reporting route.** It still said pre-1.0 releases receive best-effort fixes and that the 1.x policy awaited the owner's acceptance, while 1.0.0 through 1.3.0 were published, so a reader could not tell whether 1.3.0 was supported. The owner accepted the `MAINTAINERS.md` policy on 2026-11-15, and `SECURITY.md` now states it: 1.3.x, the latest 1.x minor, gets best-effort security and correctness fixes in patch releases; older 1.x minors upgrade; 0.x follows the migration route; previews and source checkouts carry no support promise. `MAINTAINERS.md` and the README no longer call the policy proposed. Reports can go through GitHub private vulnerability reporting ([form](https://github.com/ThreeMoonsLab/agents-shipgate/security/advisories/new)) as well as `security@threemoonslab.com`; the form works once the owner turns the setting on. `tests/test_public_surface_contract.py` holds the supported row and the `Latest published release` line to the newest published release. (Refs #1156)
- **`.github/CODEOWNERS` names an owner for the repository's trust roots, and the release runbook records the GitHub security controls as required state.** The file covers the workflows and composite action, `action.yml` and the scripts it runs, the pre-commit hook definitions, the release trust-root and channel records, the scripts the release workflows run (the reusable verification workflows included) and the script modules those import, `constraints/`, `pyproject.toml`, `hatch_build.py`, the Dependabot rules, the manifests behind the required `verify` and `verify-self` checks, `SECURITY.md` and itself; `tests/test_release_pipeline.py` fails when a script a `release*.yml` workflow or an action starts running, or a script module one of those imports, has no owner. It gates nothing until the main ruleset requires code-owner review (#573). `docs/release-runbook.md` § Repository security controls lists secret scanning, push protection, Dependabot security updates and private vulnerability reporting with a read-only `gh api` check for each, and records that all four read off on 2026-11-15. No setting is changed by this entry. (Refs #1156)

### GitHub Action

- **An unknown `check_run_policy` fails the job instead of becoming `advisory`, and the strict policies fail a run with no verdict.** `check_run_policy: require_mergeable`, an underscore typo of the documented `require-mergeable`, fell back to `advisory`, so a `human_review_required` verdict became a passing `neutral` check; `strict` and `blocked_fails` did the same. A value other than `advisory`, `blocked-fails` or `require-mergeable` (letter case and surrounding space aside) now fails a step before the scan, naming the documented spelling, and the payload step refuses it too. Under `blocked-fails` a run that wrote no readable `verifier.json`, or one with no `merge_verdict`, was `neutral`; under both strict policies it is now a failing check whose summary says which. Those two policies read the verdict `verify` writes, so with `verify_mode: scan`, which writes none, they are refused in the same step rather than failing every scan; `scan` with `advisory`, and `advisory` everywhere, are unchanged. (#1032)
- **The PR comment is updated in place only when `github-actions[bot]` posted it.** The step found its earlier comment by the marker the body starts with, from any author, for both the PR comment and the application comment. Anyone who could comment on the pull request, the coding agent that opened it included, could post the marker first: the step then rewrote that person's comment, which its author could edit afterwards, or, refused, posted no review at all. A comment whose author is not the `Bot` `github-actions[bot]` is now ignored and the step posts its own. With a `github_token` for another identity the step adds a new comment on every run. (#1032)
- **The Action installs the engine into a hash-locked environment of its own, and puts only the CLI on `PATH`.** The engine and its dependencies (pydantic, typer, ruamel.yaml, cryptography, and hatchling for the default source build) were installed with plain pip and build isolation into the runner's Python, so two runs of one pinned Action could execute different dependency versions, and `setup-python` left that Python on the `PATH` of the caller's later steps. Every route now recreates a virtual environment at the fixed path `$RUNNER_TEMP/.agents-shipgate-action/venv` (fixed because the path reaches `dependency_set_sha256` through each dependency's console-script `RECORD`, so a per-run path would change `engine_requirement_id` and every identity derived from it on every run; Release Engine Smoke installs its local half at the same path; only a directory the Action marked as its own is removed, and anything else there is refused, never deleted), installs the new `constraints/action-runtime.txt` into it with `--require-hashes` (the runtime half of `constraints/dev.txt`, same versions and hashes), then the engine with `--no-deps`; the source route installs `constraints/build-backend.txt` and builds with `--no-build-isolation`. Nothing goes into the runner's Python, so a package the caller installed there is never moved by the lock's pins. `setup-python` runs with `update-environment: false`, the Action's steps call the environment's interpreter and scripts by path, and only a directory holding `agents-shipgate` and `shipgate` is added to `PATH`, so a later `run: agents-shipgate …` still works while `python` and `pip` do not come from the Action; the new `cli_path` output names the command. `scripts/verify_dependency_lock.py` holds the new lock to `dev.txt` and the backend lock, and `scripts/update_locks.py` compiles it with `dev.txt` as a constraint. `shipgate_version` must name one exact release, `1.0.0` or later: `0.15.0` installed, ran the scan and then failed the outputs step with an `ImportError` and empty outputs, and now fails the install step as a version skew, while a range or wildcard such as `1.*` or `1.3.0,<2`, which pip used to resolve, fails it with "must name one exact release"; an engine whose requirements the lock does not meet is a version skew too. (#1032)
- **The Check Run, PR comment, annotations, attestation and org bundle publish only a result this run validated.** The payload step read the output directory's reports as plain JSON, and both it and the step that creates the check ran under `always()` with no tie to the outputs step. A run whose CLI stopped before it published anything, or whose directory the outputs step refused (a missing or altered receipt, an artifact set from an earlier run), could still post `success` under any policy, `require-mergeable` included. Every step that publishes from the directory now reads it through the outputs step's own validation (`validate_evidence` in `scripts/github_action_outputs.py`, the receipt and control checks of #1022), bound to this run. A run completed when its CLI exited `0` or `20`; after a completed run a receipt must bind a plan naming the workspace's repository and the commit the run step's `--head` resolves to, and after a `verify_mode: scan` run a `verifier.json` in the directory is refused as an earlier run's, since `scan` writes none (a scan of several manifests writes beneath the directory and leaves its top level as it found it). A run that did not complete publishes nothing read from the directory: the outputs step fails with empty outputs when the directory holds a receipt, a report or a `verifier.json` stating an outcome, whatever version it names, and otherwise publishes fixed values (`merge_verdict` `unknown`, `can_merge_without_human` `false`, `agent_control_state` `human_review_required` with `must_stop` `true` and `completion_allowed` `false`, empty identities and artifact paths, and a fixed step summary), so a run that failed on its own, such as a missing manifest or a head scan that could not parse its input, still has outputs and keeps its own reason in the job log. Only a run that completed and validated (the outputs step's new internal `evidence=validated`) gets annotations, an attestation, an org bundle and its PR comment; the run step removes the files the Action's own steps write (attestation, org bundle, host grants, org status, annotations, check-run payload) before the CLI runs, so a second use of the Action never names, uploads or posts an earlier use's, and any other run's PR comment is a short note that it has no validated result, which replaces an earlier review rather than leaving it standing. Its check states no merge verdict: `failure` under `blocked-fails` and `require-mergeable`, `neutral` under `advisory`, with nothing from the directory shown and, for a run that did not complete, a fixed reason naming the exit code. `success` also needs the receipt the outputs step validated and published as `receipt_id` in this job, and the check step now posts only the payload this run built. The uploaded report artifact of a run without a validated result is the directory as found, for diagnosis only. Before it removes or writes anything in `output_dir`, the run step now applies the verifier's own output-directory checks, in `scan` mode too: a directory that is the workspace root or an ancestor of it, is not a directory, is reached through a link inside the checkout, overlaps the manifest, `baseline`, `diff_from`, `registry_path` or a policy pack, lies inside `.git`, or holds repository content by the rule `verify` refuses an output directory by (files committed there, staged or untracked files that are not Shipgate artifacts, a trust root) is refused with `exit_code` `2` before the CLI runs. No later step then reads, writes or uploads it, the outputs step is skipped, so its outputs are empty, and no Check Run is created for that run. `verify` refuses a directory holding repository content itself; `scan` does not, so a `verify_mode: scan` workflow whose `output_dir` holds, say, a committed `.gitkeep` or files of its own, which used to run, now fails. Complete runs keep their conclusions, `blocked`, `review_required` and the gate's exit `20` included. No input, output or schema moves, and no exit code does except the refused `output_dir` above. See the `only a result this run validated is published` migration note in `STABILITY.md`. (#1165)
- **The zero-install detector is fetched from the release tag, not `main`.** The README, the quickstart, `llms.txt`, `.cursorrules`, `.well-known`, `docs/zero-install.md` and `docs/ai-search-summary.md` fetched `tools/shipgate-detect.py` from `main` beside an install of the published release, and the two answered differently while `main` was ahead. They name `v1.3.0`, and the pin sweeps hold the ref to the published release, so it moves with the other pins after each release. (#1032)
- **This repository runs the Action's application mode on one of its own samples, and the quickstart records how long it took.** No workflow here used `application: "true"`, so the route ran only as a step inside the test suite. `.github/workflows/agents-shipgate-application.yml` now runs `uses: ./` with `application: "true"` and `application_scope: samples/openai_agents_sdk_agent`, from a full-history checkout. It runs on pull requests that change a sample, `action.yml`, the scripts the route starts, the installer's locks or the workflow itself. With `shipgate_version` empty the Action installs the CLI from this checkout, so a run tests the Action's wiring and the working tree's comparison together. It is advisory: it holds only `contents: read`, posts no comment and is not a required check. No comparison status fails it: only a refusal or a failed install does. Its first four runs on `ubuntu-latest`, each comparing the sample unchanged, took 24 to 34 s: 10.3 to 12.4 s to install the CLI from source, 4.8 to 6.5 s to compare and 5 to 7 s for the checkout. `tests/test_action_application_dogfood.py` holds the workflow's shape. It also runs the shipped step on that sample with the job's own inputs, so an input that would break the job fails the test. The Action itself is unchanged. (Part of #915)

### Packaging

- **The release workflow's `finalize` waits for PyPI's index to list the upload instead of failing seconds after it.** Every release from 1.0.0 to 1.3.0 read `absent` 16–20 s after the upload and failed `Finalise release` while PyPI already held the verified wheel; each was finished by re-running the job by hand two to seven minutes later. The step now runs `pypi-state --require-published --absent-retry-seconds 300`: while the index reads `absent` it reads again, backing off from 10 s to a minute, for at most five minutes, and logs when the version appeared. Only `absent` is waited out. `published_divergent`, an unreachable index or a malformed answer still fails on the read that sees it, and `published_identical` is as strict as before. `stage` and `publish` do not wait, and the job's 15-minute timeout covers the wait with about 2.5x headroom. (#1132)
- **The wheel's PyPI upload carries a PEP 740 publish attestation, and the release run checks that PyPI serves it.** PyPI's Integrity API answered 404 for every 1.x wheel, so nothing on PyPI tied a file to this repository; the Sigstore bundles existed only on the GitHub Release. The release workflow's `publish` job now signs `<wheel>.publish.attestation` with `pypi-attestations sign`, using its own OIDC identity and no permission beyond `id-token: write`, and passes it to `uv publish` next to the wheel. It refuses to upload without it, because `uv publish` given the wheel alone uploads no attestation and says nothing. A new `provenance` job, with `contents: read` only, runs beside `finalize` and fails unless `https://pypi.org/integrity/agents-shipgate/<version>/<wheel>/provenance` names `ThreeMoonsLab/agents-shipgate`'s `release.yml`, in the `pypi` environment, as the GitHub Trusted Publisher and every attestation names the verified wheel and digest. A publisher naming no environment fails: PyPI fills that field from the publisher it stores, so none means the environment's reviewers did not gate the upload. It waits out a 404 for at most five minutes, as `finalize` waits for the index; any other answer fails at once. Both this read and `pypi-state`'s index read now refuse redirects instead of following them to any host, plain http included. Pull-request CI loads `pypi-attestations sign --help` from the lock, so a signer that cannot import fails before a tag. The publication lock adds `pypi-attestations` 0.0.31 and its new dependencies `packaging` 26.3 and `rfc3986` 2.0.0, with no existing pin moved. It must now be refreshed together with `constraints/build-backend.txt` and `constraints/dev.txt`: the three are installed in overlapping pairs and all pin `packaging`. See [the runbook](docs/release-runbook.md#pypi-provenance-pep-740), which also lists the PyPI publisher settings the owner confirms before tagging. (Refs #573)
- **The release toolchain's allowlist reads the lockfile the way pip does, so an indented requirement no longer passes it unseen.** The guard in `.github/actions/install-release-toolchain`, which `stage`, `publish` and `finalize` run before installing `constraints/release-publish.txt`, skipped every indented line as a hash continuation. pip continues a line only after a trailing backslash, so `    evilpkg==1.0` below a finished requirement was installed while the guard printed "OK: every locked distribution is on the allowlist." The guard also split and decoded the file differently from pip. It now refuses any lockfile whose line boundaries or text encoding pip could read differently, accepts non-ASCII text only in comments, and accepts an indented line only as one `--hash` token on a line that follows ` \`. A requirement must be an exact `name==version` pin, with a normalized public version and an optional marker: pip reads `uv==0.13.6.tar.gz` as a local file, not a pin. Every committed `constraints/release-*.txt` reads the same through the guard as through pip's own parser, and the test that compared the lock with the allowlist now reads the `allowed=` list instead of every word in the step. (#1033)
- **The adoption harness workflow takes dispatch inputs through the environment, holds its API key in one step and installs hash-locked closures.** `matrix_file`, `budget_usd` and `agent_filter` were expanded into the `run:` script of a job that held `ANTHROPIC_API_KEY` in its job environment, so shell syntax in an input ran beside the key. The inputs now reach the script as quoted environment variables, the key is set on the `Run harness` step only, actions are pinned to the same commit SHAs as `ci.yml`, both jobs have a timeout, the checkout keeps no credentials, and both jobs install `constraints/dev.txt`, `constraints/build-backend.txt` and a new `constraints/harness.txt` with `--require-hashes`. The new lock is compiled from `harness/requirements.txt` with the first two as constraints (`LockTarget.constraints`), and `scripts/verify_dependency_lock.py` checks that the three agree. The refresh commands in the headers of `constraints/release-publish.txt` and `constraints/build-backend.txt` now recompile it too, because they recompile `constraints/dev.txt`, whose pins it shares. `tests/test_workflow_hardening.py` holds every workflow to the same rules: no expression inside `run:`, every remote action pinned to a commit, credentials given to single steps, and a timeout on every job. (#1033)
- **A new push to a pull request cancels the CI run still testing its previous head, and a cancelled run fails `coverage`.** `ci.yml`, `agents-shipgate.yml` and `agents-shipgate-self.yml` carry one `concurrency` block: `pull_request` runs share a group per workflow and pull request number, with `cancel-in-progress`, and every other run, a push to `main` included, is alone in a group named by its run id, so nothing cancels it or replaces it while it waits. `coverage`, the required check through which shards 4 to 6 and both `mcp extra` legs gate a merge, now starts under `always()` instead of `!cancelled()`, so a cancelled run fails it by name instead of skipping it, which a required check counts as passing. That matters once runs cancel each other: a re-run of an older run of a pull request, or reopening it, cancels the run for its newest head. `tests/test_workflow_hardening.py` holds each workflow a pull request triggers to the block and evaluates it for each event. It also checks that no other workflow cancels a run, that `release.yml` and `release-preview.yml` keep their groups, and that `coverage` has a gate step for every job it needs. (Part of #1050)
- **A failing `mcp extra` job now fails a required check.** The ruleset requires `coverage` but neither `mcp extra (floor)` nor `mcp extra (newest)`, so a pull request that broke the `[mcp]` extra's server stayed mergeable. `coverage` now waits for both and fails unless both succeeded, including when one was cancelled, timed out or skipped. (#1033)
- **CI and both release verifications audit the exact pins they install, by lock, instead of a fresh resolution of the runtime ranges.** The `Dependency audit` step ran `python -m pip_audit .`, which resolves `[project].dependencies` again in a temporary environment, so a green step covered neither the development and build-backend closure the job tested and built with nor the publishing toolchain. Each pipeline now runs `scripts/audit_dependency_locks.py` in two named steps: `Dependency audit (test and build locks)` for `constraints/dev.txt` with `constraints/build-backend.txt`, with `--check-installed`, and `Dependency audit (publishing lock)` for `constraints/release-publish.txt`. Each fails on a known advisory (exit `1`) and when coverage is incomplete (exit `2`, for example when PyPI's advisory service does not answer). Both evidence directories, with the lock snapshots, audited pins, pip-audit's report and `evidence.json`, are uploaded as `dependency-audit` in CI and `release-dependency-audit` in release verification, also when an audit fails, and the release readiness summary has one row per subject. The audits cover the pins the Linux CPython 3.12 runner's markers select, so the two Windows-only pins in `constraints/dev.txt` are not audited. No fresh-index audit remains. (#1167)

### Structured inputs

- VS Code MCP configuration accepts a leading UTF-8 BOM and comments between a trailing comma and its closing delimiter. JSONL trace and validation readers preserve Unicode separators inside strings. Codex MCP declarations report invalid server arguments as an input error, and manifests that cannot be decoded as UTF-8 report a config error. (Refs #1043)
- The shared YAML reader checks node expansion and nesting before construction. JSON source nesting and YAML path indexing also have limits. (Refs #1043)

### Documentation

- **Every relative link and anchor in the repository's tracked Markdown is checked.** `tests/test_repository_links.py` resolves each inline link, image, reference definition and HTML `href`/`src` in the files `git ls-files` lists against the tracked tree, and each `#fragment` against the heading anchors GitHub gives the target and its explicit `id`s; code and comments are skipped, and a target that exists but is untracked or ignored counts as broken. It found 28 broken links: 25 in the `docs/changelog/` release records, whose prose was moved from `CHANGELOG.md` with root-relative targets and whose targets now start `../../` (the prose is unchanged), the 0.7.0 entry's `STABILITY.md#stability-contract`, which the title's version stamp had renamed and which now points at the `report_schema_version` rule it cites, `samples/README.md`'s link to the cold-start regeneration section, and `docs/upstream-integrations.md`'s link to a `docs/api-trace-evidence.md` that never existed, which now points at the trace-sample shape in `docs/manifest-v0.1.md`. The release runbook says to rewrite those targets when the prose moves. (#1039)
- **STABILITY.md lists every key `agents-shipgate contract --json` emits.** Its *Runtime contract JSON* list named 53 of the 84 keys. It now documents the other 31 as well, among them `deprecated_surfaces{}`, `agent_boundary_result_schema_version`, the four `verification_*` versions, the `human_review_*` and `host_grants_*` versions, and the capability payload and delta attestation keys. A key whose payload belongs to a command in the provisional table (`attest`, `registry`, `org bundle`, `audit --host`) says so, and `external_integration_surfaces[]` no longer calls every surface it names stable. `tests/test_stability_contract_fields.py` holds the list equal to the emitted keys in both directions and checks the `[]`/`{}` suffix against the JSON type. The *Provisional CLI command surface* paragraph now describes `1.x` instead of the `0.14.x` line. It names which rows of its table the report 1.0 contract calls provisional, and leaves the other rows, `attest` and `audit --host` among them, for the owner to classify (#1045). The capability payload section no longer says nothing emits it: `verify` has written its delta view since contract 28. No key, value or command changes. (Refs #1054)

### Tests

- **Every active catalog check ID needs a test that asserts it (tests only).** `tests/test_catalog_coverage.py` reads the test sources and fails when an `active` ID appears at no assertion site: an `assert` condition, a comprehension filter, a literal or `parametrize` value an assertion reads in the same scope, a one-element unpacking, or a `check_id` in a golden a test compares whole. Negative assertions (`not in`, `== []`, `is None`, `is False` and the like), truthiness-only tests, comments, docstrings and the named tests that assert only catalog metadata do not count, and projection and deprecated IDs are exempt through the catalog's `lifecycle` field. Twenty-four of the 142 active IDs had no such site. Fifteen of them, ten high and the critical `SHIP-MCP-AUTO-APPROVE-SIDE-EFFECT` among them, now have a test that runs the check through `scan`, `check`'s boundary evaluator, the action-surface diff or the check's entry point and asserts the ID, most with a nearby case where it stays quiet. So does the critical `SHIP-ACTION-APPROVAL-REMOVED`, which until now only hand-built report fixtures asserted. Eight medium IDs remain on a shrink-only allowlist, which may not hold a critical or high ID as uncovered. `SHIP-AGENT-BOUNDARY-EXPERIMENTAL-SURFACE-CHANGED` is listed as unreachable, with a guard test that fails once a boundary adapter is experimental again: none has been since #738, so nothing emits it. (#1048)
- **A new function over a complexity or length limit fails the suite, and so does a listed one that grows (tests only).** The defect this repository keeps producing is two branches of one long function disagreeing about the same fact (#424, #436, #460), and nothing limited how long a function could grow. `tests/test_lint_baseline.py` now runs `scripts/check_lint_baseline.py`, which runs ruff's `C901` (McCabe complexity over 10) and `PLR0915` (over 50 statements, as ruff counts them) and compares the result with `scripts/lint_baseline.json`, which lists the 620 functions over a limit today in 783 entries (602 over the complexity limit, 181 over the statement limit), keyed by file, qualified name and rule rather than by line, with the value measured. A function over a limit with no entry fails, and so does a listed one that measures more than recorded. One that measures less, or is gone, fails until `python scripts/check_lint_baseline.py --update` rewrites the file, which it does in one command. The limits are recorded in `pyproject.toml`; `ruff check .` does not select the two rules, so it is unchanged and no `# noqa` comment was added. The check runs ruff `--isolated`. It passes only the two limits, `target-version`, and `include` and `extend-include` (which only add files) from the root `pyproject.toml`, and refuses an `extend`. So for every tracked file ruff would select, no `# noqa` comment, `per-file-ignores`, `exclude` or nested `ruff.toml` exempts a function from it. It runs only the ruff `constraints/dev.txt` pins, since `C901` counts can change between ruff versions. It refuses rather than passes when:
  - ruff does not run, fails, prints output it cannot read, or cannot read a file (`E902`);
  - ruff did not lint a file that `git ls-files` lists, as happens when an ignore file or a default exclusion hides it;
  - the root is not the top of a git work tree, `git ls-files` fails, or git tracks nothing there.

  (Part of #495)

## 1.3.0 - 2026-11-08

An advisory-channel minor release. It closes several ways a change could pass
review, or a secret could be published, unseen: `verify` reads an in-repository
`--diff-from` and its exit policy from the base and stops when it has no base,
a suppression no longer turns a blocked decision green, more secret shapes are
redacted and a secret in a tool description is a finding, and `bootstrap` no
longer imports code from the repository it adopts. The capability lock records
each tool's definition, an attestation can record who approved the change,
`audit --host` reads OpenShell policies, and a published schema document keeps
its bytes from one release to the next.

**`diff --application` regressed, and this release says so.** On the 49
pinned development pull requests (main `952a74cfeb`), it establishes no row on
any of them; the 2026-10-05 ledger established 74 rows on 7. It reports every
change it sees as a `not_established` candidate and has reported no wrong row:
the constructor-identity and caller-census gates (#963, #964) withhold what
they cannot prove. Four pull requests exceed the 900 s cap, and several run
about ten times slower than on 2026-10-05. #1001 tracks the gates and #1046 the
speed. Q2: 0/49 development (3/49 at the 2026-10-05 ledger), holdout not yet pinned.

**The full reviewed prose is in
[`docs/changelog/1.3.0.md`](docs/changelog/1.3.0.md).** This section is the
release note; that file is the record.

**Migration notes:** read every `Migration Note: 1.3.0` entry in
[`STABILITY.md`](STABILITY.md) before upgrading from `1.2.0`. Schema versions
move: runtime contract 41 → 42; capability lock `0.8` → `0.9` and its diff
`0.9` → `0.10`; `capability_payload` and the capability-delta attestation `v1`
→ `v2`; attestation `0.5` → `0.6`; preflight `0.5` → `0.6`; registry `0.4` →
`0.5`; host-grants inventory, baseline and drift `0.7` → `0.9`; and
`application_comparison_schema_version` `0.2` → `0.4`. Host-grants `0.8` and
application comparison `0.3` were minted and superseded within this cycle, and
no release emits them. The OpenShell native evidence and trust schemas are new
at `v1`. Verifier `0.21` and agent-boundary-result `v3` keep their versions;
their published documents now declare a capability row closed (#1088).

### Highlights

- **The capability lock records each tool's definition**, so a rewritten MCP tool description, output schema or annotations is a reviewed change. (#1117)
- **An attestation can record who approved the change**, from the pull request reviews the workflow supplies. (#1118)
- **`verify` reads its exit policy and an in-repository `--diff-from` from the base**, stops when it has no base, treats a deleted manifest as a removed gate, and counts every policy pack the manifest declares as a trust root. (#1023, #1024, #1075)
- **More secrets stay out of published output**: four more secret shapes, two credential labels, header tokens and `curl -u` passwords are redacted, and a secret in a tool description is a finding. (#1026, #1082, #987)
- **`bootstrap` no longer runs the adopted repository's code**, and plugins load only on the opt-in. (#1020)
- **Host diff reads Claude Code permission rules the way Claude Code documents them**, and a setting that runs a command is a row. (#918, #1027)
- **OpenShell policies are inventoried, compared, bound to verification and routed**, with an opt-in native containment prover. (#943, #944, #945, #946, #948)
- **Published schema documents keep their bytes across releases.** (#1044)

### Security

- The capability lock records a tool's definition, so a reviewed lock sees a rewritten tool description: capability standard `0.6` adds definition digests to the lock and `definition_changed` rows to its diff. (#1117, #1123)
- A secret or prompt-injection phrase in a tool description is published as a finding, with the value redacted. (#1026)
- Redaction covers four more secret shapes, two more credential labels and a finding's extra fields. (#1026)
- Redaction also covers an AWS secret access key inside a path or URL segment, and a `Basic` credential in URL-safe or unpadded base64. (#1082)
- Two credential shapes are no longer published: the token after an `Authorization:`-style header's scheme, and the password in `curl -u user:password` and its spellings. (#987)
- `bootstrap` no longer runs code committed in the repository it adopts. (#1020)
- `capability export` and the MCP `shipgate.capabilities` tool load plugins only on the opt-in. (#1020)
- `docs/trust-model.md` lists every process Shipgate starts, instead of saying it shells out only for Git discovery. (#1020)

### Verification, attestation and control

- `verify` stops when it has no base, and a deleted manifest is a removed gate. (#1023)
- `verify` reads an in-repository `--diff-from` and the exit policy from the base, not from the change under review. (#1024)
- A policy pack the manifest declares is a trust root wherever it lives. (#1075, #1127)
- `checks.ignore` no longer turns a configured advisory gate green while the decision says `blocked`. (#1029)
- Each baseline verifies against its own audit rows, the override tier gate reads the severity a finding was emitted at, and an optional policy pack's pin is fatal. (#1030)
- `attest`, `org bundle` and the Action validate the verification receipt of current verify output. (#1022)
- An attestation can record who approved the change: `attest --reviews <file>` reads the pull request reviews the workflow fetched and records an `approval` block, which never changes the verdict or an exit code. (#1118, #1124)
- Control completion requires an explicitly evaluated subject: unreadable or irrelevant MCP input and a detached `check` diff deny every permission. (#930)
- An empty preflight plan no longer grants merge or completion. (#610)

### Host comparison

- Host diff reads Claude Code permission rules the way Claude Code documents them. (#918, #941, #969, #974, #938)
- A Claude Code setting that runs a command, or an `env` entry that redirects requests or loads code, is a host-grant row, and a settings change no row shows is no longer "no change". (#1027)
- Host diff names the host whose declaration selects a `.mcp.json`. (#936, #970)
- An MCP row names the `env_vars` entries that changed. (#795)
- Two MCP rows say only what the read declaration establishes. (#929, #933)
- A hook row names a change to its `args` or to a background setting. (#972, #971)
- A hook row describes an inline command's structure, or says the digest moved and the config has to be opened. (#934)
- A hook no tool call can trigger is no longer counted as a widening. (#940)
- A workflow row says the event context, the job tokens and a reusable-call ceiling apart. (#921, #920, #924)
- A URL in a permission rule no longer collapses the rule. (#922)
- A long plain instruction document no longer hides the rest of a host comparison. (#973)
- `diff` classifies a large base tree about eight times faster. (#698)
- `diff` no longer crashes on an unquoted YAML date or timestamp in a host file. (#1100)
- The host support page names agent launch arguments in a repository script as a known unread surface, so a zero-row `diff` is not read as covering them. (#828)

### OpenShell policies

- `audit --host` inventories the OpenShell policies a repository registers in `.shipgate/openshell.json`. (#943)
- A host comparison of a selected OpenShell policy says whether its declared authority widened or narrowed. (#944)
- Verification binds the OpenShell inputs a comparison read. (#945)
- `check`, `preflight`, `trigger` and configured `verify` route a selected OpenShell policy change. (#946)
- A version 2 `.shipgate/openshell.json` composes a policy from local global, saved and image policies and provider profiles. (#947)
- `verify --openshell-proof-config <file>` runs OpenShell's native containment prover against an operator-supplied maximum boundary; no other command, and no default run, executes it. (#948)
- OpenShell link retargets retain supported authority expansions. (#942, #962)
- Configured committed verification reads selected OpenShell file-link chains, up to eight hops, from the same verified Git object store as its application snapshot. (#942, #945)
- An OpenShell policy row names the declarations that changed. (#968)

### Application comparison

- `diff --application` reads tools lists built by an expression. (#909)
- `diff --application` reads tools bound as objects. (#910, #866)
- `diff --application` names what a bound tool reaches beyond HTTP. (#913)
- `diff --application` follows a tools list a builder receives from its caller. (#874, #963)
- `diff --application` keeps the readable tools of an OpenAI Agents SDK list whose constructor or returned agent it cannot prove. (#1001, #1010)
- `diff --application` identifies an OpenAI Agents SDK agent with a computed `name` by where it is built. (#912, #1016)
- `diff --application` reads a builder that constructs its agent inside `if`/`else`, and a capability field of an identified agent. (#874, #1017)
- `diff --application` reads an OpenAI Agents SDK `agent.clone(...)` of a local agent as an agent of its own. (#911, #1018)
- `diff --application` reads the synchronous Google Memory Bank client. (#913, #1019)
- `diff --application` reads bounded local factories returning OpenAI Agents SDK and Google ADK tool lists. (#874, #964)
- What constructor ownership cannot prove is a static coverage limit: readable candidates stay visible, and an incomplete binding graph withholds only what depends on absence. (#964)
- `diff --application` leads with one finding per changed agent. (#914)
- The Action can publish an advisory `diff --application` comparison of a pull request. (#915, #1015)
- Commit the application review benchmark (`benchmark/application-q2/`): 49 pinned development pull requests, the runner, the hand-scoring protocol and the 2026-09-30 ledger. (#908)

### Scan readers and findings

- An n8n MCP Client Tool that exposes every tool of its server is read as doing so. (#1025)
- `SHIP-MCP-ENV-SECRET-PASSTHROUGH` counts a secret an MCP server forwards by name, not only an `env` entry. (#1025)
- A `codex_config` source names the other hosts' MCP config files it does not read. (#1025)
- An OpenAPI operation behind a path-item `$ref` is read, and one that cannot be read is named. (#1021)

### Schemas, the MCP server and documentation

- Published schema documents keep their bytes across releases. (#1044)
- The published verifier `0.21` and agent-boundary-result `v3` schemas now declare a capability row closed. (#1088)
- The five MCP tools describe themselves in `tools/list`. (#800)
- Agent instructions name the schemas `check` and `verify` emit, and say which errors carry a `next_action` line. (#1039, #1040)
- The exit-code docs state the rule the code applies. (#1080, #1045)
- The pre-commit example pin names the published release. (#796, #995)
- Move the published-release pins, examples and adoption prompts to `v1.2.0` (contract 41) now that it is published. (#778)
- `CONTRIBUTING.md` opens with the project's contribution stance, and the README links it. (#502)
- Dependabot groups each week's minor and patch updates into one pull request per ecosystem. (#501)
- Pull-request CI leaves out tests marked `slow`, which run nightly and in release verification. (#1006)

### Packaging

- `pip install agents-shipgate` installs this release beside the older pins agent projects carry, instead of quietly installing 0.15.0. (#1028)
- `doctor --json` reports a runtime dependency below its floor. (#1028)
- The release-signing locks move `rfc3161-client` to 1.0.9, the fix for GHSA-87gx-4x38-2j9q (high); all four locks are then recompiled with uv 0.13.6 (hatchling 1.33.0, sigstore 4.5.1). (#966, #1107)
- The Action's Python setup step uses `actions/setup-python` 7.1.0. (#1095)
- No runtime change: the suite runs in measured, balanced CI shards (#979, #996), the lock tooling reads extras-qualified pins (#1007, #1009), fixture scans stay out of the runner's step summary (#1101), the static-only allowlist is keyed by enclosing function (#1078, #1113), the workflows' `actions/download-artifact` moves (#1013), an interim benchmark ledger is recorded (#961), and the Unreleased section was backfilled (#1111).

## 1.2.0 - 2026-09-30

An advisory-channel minor release. It adds `diff --application`, which compares
the agent wiring of OpenAI Agents SDK and Google ADK applications between two
Git refs, read from source with no manifest, saved baseline or declarations,
and supplies no release verdict or merge permission. The host comparison gains
three readers — hook script bytes, coding-agent launches inside CI workflows,
and a hook's or MCP server's launch detail — names the changed inputs it does
not read, and closes three fail-open comparisons.

Measured, as each entry records: on a pinned corpus of 48 application pull
requests, a scope derived from the change establishes the same 296 rows the
repository root does (#875); on 134 open SDK/ADK pull requests, naming what a
tool reaches left rows, statuses and exit codes unchanged, and 9 of 96 row
sides name an outbound call (#872); a root-scope comparison of
TencentCloud/CubeSandbox went from 412 s to 46 s with identical rows (#686).
The limits are worth stating plainly: `diff --application` reads OpenAI Agents
SDK and Google ADK source wiring only and compares what it observes, not what
runs; every construction, import or call it cannot follow is a named gap or
limit; and a tool's reach is read statically, claiming `read` only when every
outbound call was followed and every one reads.

**The full reviewed prose is in
[`docs/changelog/1.2.0.md`](docs/changelog/1.2.0.md).** This section is the
release note; that file is the record.

**Migration notes:** read every `Migration Note: 1.2.0` entry in
[`STABILITY.md`](STABILITY.md) before upgrading from `1.1.0`. Schema versions
move: runtime contract 40 → 41, verifier `0.20` → `0.21`, capability diff
`0.3` → `0.4`, and host-grants inventory, baseline and drift `0.6` → `0.7`.
`diff --application` publishes `application_comparison_schema_version` `0.2`,
its first published version.

### Highlights

- **`diff --application` compares agent wiring from source**, for OpenAI
  Agents SDK and Google ADK, between exact base and head refs, with scoped
  coverage gaps and explicit uncertain candidates. Without `--scope`, the scope
  is derived from the change. (#871, #875)
- **It follows a tool where it is bound**: from another module, through a
  package re-export, from an ADK local factory or a tools list built in the
  agent's function. An agent it cannot read is a named gap, never "no change".
  (#864, #865, #876)
- **A row names what the bound tool reaches**: the endpoint, the request
  fields, the credential it sends by variable name, and which arguments the
  model chooses, with effect evidence from the engine's own assessment. (#872)
- **A host comparison names the changed inputs it does not read**, so a
  zero-row result is not read as covering them. (#821)
- **New host readers**: hook script bytes (#702), coding-agent launches in CI
  workflows (#823), and a hook's matcher, command and timeout and an MCP
  server's launch arguments (#819).
- **Three fail-open comparisons closed**: a narrowing in one settings file no
  longer hides a grant in another (#858); a plugin hook the project settings
  enable is no longer passed (#809); a plugin directory that cannot be compared
  no longer hides the rest (#808).

### Application comparison without prior setup

- Add `diff --application` for OpenAI Agents SDK and Google ADK source-observed per-agent wiring between exact base and head refs; it needs no manifest, saved baseline or declarations and supplies no release verdict or merge permission. (#871)
- `diff --application` without `--scope` derives the scope from the change instead of comparing the repository root, and reports how it chose. (#875)
- `diff --application` no longer reads another library's `Agent` or `function_tool` as the OpenAI Agents SDK's, and no longer reports an agent it stopped observing as removed. (#871 follow-up)
- `diff --application` no longer reports `compared` with no changes while an agent it could not see gained a tool: an unread construction is a named gap. (#876)
- `diff --application` no longer refuses a repository over a link or submodule its application reader never opens, and reads a Google ADK agent imported from the package root. (#871 follow-up, measured for #868)
- `diff --application` rows name what a bound tool reaches: the endpoint, the request fields, the credential it sends and which arguments the model chooses. (#872, part of #868)
- Follow a tool an agent binds from another module in the repository. (#864)
- Read a Google ADK tool a local factory builds, and a tools list built in the agent's function. (#865)
- Read a materialized Git tree's blobs through a few `git cat-file --batch` processes: a root-scope `diff --application` of TencentCloud/CubeSandbox went from 412 s to 46 s with identical rows. (#686)

### Host comparison and the Action

- Compare exact repository script bytes for supported Claude Code and Codex hook executable references: a script-only edit produces an attributable hook row. (#702)
- A host comparison names the changed inputs it does not read, so a zero-row result is not read as covering them. (#821; slice 2 of #812)
- A hook row names what changed in the hook, and an MCP row names a change to the server's launch arguments. (#819, slice 2 of #795)
- Read how a coding agent is launched inside a CI workflow: a documented agent action's permission inputs, the flags of a plain `claude -p` or `codex exec`, and each `actions/checkout` ref. (#823)
- A plugin directory that cannot be compared no longer hides the host changes outside it. (#808)
- `check` and `verify` no longer pass a change to a Claude Code plugin's hook that the repository's project settings enable. (#809)
- Fix a fail-open comparison where a narrowing in `settings.json` suppressed the expansion signal for the same rule newly allowed in `settings.local.json`. (#858)
- An unrelated permission rule for another tool no longer splits a decided replacement into separate review changes. (#858)
- Correct false widening markers on hook and MCP edits, disabled plugins, more restrictive permission modes and enabled sandboxes; an edit whose direction is not established says so. (#820)
- A Claude Code setting that disables prompts or approves project MCP servers carries one rating on every surface that names it. (#827)
- Rate documented arbitrary-code Bash launcher prefixes with trailing wildcards as critical/admin, so widening a rule cannot lower its rating; `check` no longer reports respelling a Bash rule as a new grant. (#824)
- A changed Claude Code `git push` prefix allow names the documented command forms the narrower deny prefixes in the same source do not cover. (#829)
- Note a literal, unconditional inline `PreToolUse` allow on a broad Claude Code hook matcher. (#826)
- Add factual mutable-source notes to supported MCP launcher changes, including pinned-to-mutable transitions. (#825)
- Add conditional review guidance for supported Claude Code shell-permission changes. (#839)
- An unchanged instruction file or plugin manifest reached through an in-tree link no longer refuses the whole host comparison. (#822)
- Skill frontmatter `metadata` no longer refuses the entire host comparison. (#848)
- `verify --preview` in a repository with a `shipgate.yaml` no longer sends the caller to a human for missing evidence. (#807)
- Workflow comparison values label their aggregate access, so it is not mistaken for an individual token scope. (#859)
- Host-only verifier headlines and `control.reason` label their raw count as rows. (#857)
- Host-only Action summaries no longer invent an empty scan status or zero scan severity counts. (#854)
- The PR-comment fallback renders correctly in the job summary after a 403 or 404. (#856)
- Version-based Action installs log the installed engine content digest. (#855)
- Move the published-release pins, examples and adoption prompts to `v1.1.0` (contract 40) now that it was published. (#778)

## 1.1.0 - 2026-09-22

A legibility and presentation-correctness release on the advisory channel.
Nothing new is analysed: the same files are read by the same readers, and the
same rows come out — bar the three Claude Code permission shapes #816 was
reading in the wrong direction. What changes is what a run says about itself.
A refusal names the files that blocked it, a comparison states what it
established, a permission change carries its direction and its
`allow`/`deny`/`ask` scope, and `--json` says what the text says about the
same run.

Measured by re-running a 23-PR public corpus on `main` before and after this
cycle: `audit --host` output was byte-identical on 12 of 12 pairs diffed and
zero new files are read; rows were byte-identical on 22 of 23 pull requests;
18 of 23 comparisons were comparable in every measurement, before and after;
and the automatic author-actionable yield was 0 of 23 both times. The limits
are unchanged and worth stating plainly: a zero-row result still does not tell
you which relevant file went unread (#821), and hook script bodies,
plugin-package files and marketplace inputs are still not read.

**The full reviewed prose is in
[`docs/changelog/1.1.0.md`](docs/changelog/1.1.0.md).** This section is the
release note; that file is the record.

**Migration notes:** read every `Migration Note: 1.1.0` entry in
[`STABILITY.md`](STABILITY.md) before upgrading from `1.0.0`. Schema versions
move: host-grants inventory `0.5` → `0.6`, runtime contract 39 → 40, capability
diff `0.2` → `0.3` and verifier `0.19` → `0.20`.

### Highlights

- **A refusal names what blocked it.** An incomparable comparison now names the
  files it could not establish, with host, side and reason; 5 of the 5
  previously silent refusals in the corpus now say which input stopped them.
  (#812)
- **Every comparison says what it established**, source by source, including a
  zero-row result — 23 of 23 in the corpus. The block lists only sources the
  run read or tried to read, says so in its first line, and is therefore not an
  account of the whole change: a changed file it does not read is absent.
  (#812)
- **A permission change reads as the change it is.** A `deny` → `allow` move
  and a narrowed rule are told apart from plain additions, and every rule
  carries the list it is declared under. (#795, #816)
- **A fully-qualified single MCP tool rule is no longer reported as a
  whole-server wildcard at high risk**, and an MCP row names the server's
  command or its URL with the path redacted. (#816, #795)
- **The text and the JSON describe one run.** The row semantics the text shows
  and the coverage list are published in `diff --json` and `verifier.json` too.
  (#795, #812)
- **`--out` pointing at a directory refuses with a runnable fix** instead of a
  raw OS error, and a relative `--out` resolves against the current directory,
  so every printed artifact path opens from the caller. (#818)

### Changes

- The `What this run established` block says what it is not, ranks what it
  keeps before the cap of ten and states how many items are past it, and a
  zero-row result or a refusal names its provenance; an instruction file whose
  declared structure could not be established no longer prescribes a repair
  when its own text parses. (#812 follow-up; naming the changed files the block
  does not read is #821)
- Every host comparison says what it established, source by source, so
  "compared, no supported change" can be told from "this input was not
  established" without running `audit --host`, and an incomparable result names
  the files that blocked it. Verifier schema `0.20` adds
  `host_comparison.coverage`; `diff --json` moves to capability diff `0.3`.
  (#812, slice 1; relevant unread candidates are #821, per-scope rows #808)
- The host-diff text names the concrete change, its evidence and one question
  to answer: a permission rule reads with its `allow`, `deny` or `ask`
  disposition, a replacement or move is one change rather than an unrelated
  added and removed pair, and an MCP server names its command or redacted URL.
  No row, row value or row count moves. (#795, slice 1; hook matcher, command
  and timeout and MCP arguments are #819)
- `diff --json` and `verifier.json` state what that text says —
  `rows[].disposition`, the `moved` and `narrowed` directions, and a `review`
  block — so a script and a reader cannot disagree about one run. Rows keep the
  values and the row count they published on `1.0.0`. (#795, follow-up;
  engine-side pairing is #816)
- A relative `--out` resolves against the current directory for `verify`,
  `scan` and `fixture run`, every artifact path these commands print opens from
  the caller, and `audit --host --out <directory>` refuses with a runnable fix
  instead of a raw `Is a directory` error. (#818)
- The host diff reads the direction of three ordinary Claude Code permission
  edits correctly: a trailing `:*` rule, a rule whose identical text moved into
  `allow`, and a single `mcp__<server>__<tool>` grant, which is a scoped grant
  rather than a whole-server one. (#816)
- `diff` no longer exits 1 with a traceback in a partial clone whose base
  objects were never fetched; it exits `2` naming the side it could not read.
  (#817)
- The discovery copy a coding agent or search engine reads first explains
  reviewing a change to coding-agent configuration, with its limits, not only
  tool-surface scanning. (#792)
- A currency refusal says why the workspace could not be read, and `agent
  control` routes by that cause instead of repeating the `verify` that failed
  the same way. (#813)
- `check` no longer exits 1 with a traceback when a changed
  `.claude/settings.json`, `.claude/settings.local.json` or `.cursor/cli.json`
  sets a top-level key outside the host-boundary rule allow-list; the answer is
  `require_review`. (#810)
- `verify` refuses an output directory that holds repository content, and every
  reader refuses a pointer published into one. (#804)
- Read the action reference each workflow step declares: moving
  `uses: actions/checkout@<sha>` to `@main` is a `changed` row naming the job
  and step, with `expands: false`. Host-grants schemas move to `0.6` (runtime
  contract 40). (#771)
- A Claude Code hook row states whether anything selects the hook file; a
  `.claude/hooks/hooks.json` nothing selects is `access: unknown`,
  `risk: unknown`, and is never an expansion. (#714)
- `agent control --workspace <repo>` without `--reports-dir` reads
  `<repo>/agents-shipgate-reports`, where `verify --workspace <repo>` publishes
  by default, and one containment rule decides an output directory for the
  writing run and the refresh alike. (#575, #785)
- Compare the named secrets a job passes to a reusable workflow: repointing
  `secrets: {credential: ${{ secrets.STAGING_TOKEN }}}` at `PRODUCTION_TOKEN`
  is a `changed` row naming the job and destination, with `expands: false`.
  (#693)
- Stop publishing credential-shaped workflow labels verbatim: every job id,
  step `id`/`name`, trigger and permission scope name is published once,
  through the report redactor, where the workflow grant is built. (#802)
- Move the published-release pins, examples and adoption prompts to `v1.0.0`
  (contract 39) now that it is published, and re-measure the pilot ledger's
  Route H dry run on the published build. (#570, #648)
- Fix the optional skill adoption kits in a released wheel naming the previous
  release: a release-stamped wheel renders its own version, immutable Action
  source and contract into every kit pin and contract-floor statement. Already
  published `1.0.0` bytes are unchanged; the fix reaches adopters in 1.1.0.
  (#781)
- Lead the README and quickstart with the manifest-free `agents-shipgate diff`
  on a real permission or MCP change, quoting each of its answers, and
  reconcile the release statements with the advisory `v1.0.0`. (#779, #571)
- Add `examples/github-actions/14-host-only-advisory-pr.yml`, an advisory PR
  recipe for a repository with coding-agent host configuration and no
  `shipgate.yaml` or saved baseline. (#780)
- The Action no longer imports Python code from the pull request's checkout:
  its install step, the local-wheel installer and the merge-verdict step all
  run Python with `-P`. The published `v1.0.0` Action tag still has the old
  behaviour; the fix reaches `v1.1.0`. (#780)
- Evidence readers no longer hang on a FIFO: they refuse a FIFO, directory or
  other non-regular input before reading it instead of waiting for a writer.
  (#577)
- `verify`'s base-scan cache no longer reads, writes or prunes through a link;
  a linked, non-directory or unopenable cache component makes the cache
  unavailable for that run and the base is regenerated from Git. (#638)
- Sequence the post-1.0 adoption roadmap around real reviewer value. (#782)

## 1.0.0 - 2026-09-13

The first published release since `0.15.0`, on the advisory channel. It
publishes `diff`, `check`, `audit --host`, drift and advisory PR comments, and
makes no qualification claim. `0.16.0` was prepared but never published, so
everything in its section below ships here too.

**The full reviewed prose is in
[`docs/changelog/1.0.0.md`](docs/changelog/1.0.0.md), and for the `0.16.0`
line in [`docs/changelog/0.16.0.md`](docs/changelog/0.16.0.md).** This section
is the release note; those files are the record.

**Migration notes:** read every `Migration Note: 1.0.0` and
`Migration Note: 0.16.0b*` entry in [`STABILITY.md`](STABILITY.md) before
upgrading from `0.15.0`. Several change a published schema or a contract
version.

### Highlights

- **`shipgate diff` names what a change does to an agent's authority**: one row
  per host grant, with no manifest and no committed baseline. (#651)
- **Host comparisons reach real repositories.** In-tree links, documented
  frontmatter, JSON with comments, Cursor globs, plugin marketplaces and
  unchanged partial surfaces no longer refuse the comparison. (#700, #720,
  #721, #722, #723, #729, #730, #731)
- **A narrowing is not an expansion.** Tightening a rule no longer reads as a
  widened allowlist, and a settings narrowing finishes without a human review.
  (#657, #661)
- **The Claude Code hooks stay fast and quiet.** The Stop hook compares host
  configuration in under a second and repeats no advisory within a session.
  (#661)
- **The control envelope names the change** in a bounded `capability_rows`
  block, and the generated agent instructions lead with it. (#662)
- **Measured on the 1.0.0 candidate wheel, including where it falls short.**
  On the wheel Release Engine Smoke exercised on `747d6080` (`1b846258…`): ten pinned public
  MCP servers gave 76 findings, 1 false (1.3%, bar under 2%); a fresh clone
  reached a correct comparison in 26 of 30 public repositories (bar 24); on 50
  public host-config PRs, row precision is 70 of 70, while widening recall
  (55 of 65) and the benign zero-row rate (5 of 6) stay below their bars, with
  every miss named in its run. (#658, #660, #659)
- **The report contract is frozen at `1.0`.** (#569)
- **An advisory version publishes through the ordinary release pipeline**,
  declared in `.github/release-channels.json`. (#648)

### Changes

- Re-run the three live measurements on the wheel Release Engine Smoke exercised on `747d6080`, after the last engine changes, as the runs of record; every outcome is unchanged. (#658, #659, #660)
- Build the optional MCP server on the SDK 2.x `MCPServer`, the API the `[mcp]` extra has installed since SDK 2.0, so `mcp-serve` starts again. An SDK without it is named as a version problem, and CI installs the extra at its floor and its newest release. (#713)
- Read Git pathnames that contain spaces in `check`, `verify` and the MCP `check` tool. A change touching `docs/new scope/notes.md` no longer asks for review of an invalid path, and no longer crashes `check` when a manifest is configured. (#581)
- Name step action references, named reusable-workflow secrets and remote MCP URL paths as unread host surfaces, say that a hook row does not prove the host loads the file, and state which symlinks refuse a comparison. (#693, #714, #771, #772)
- Preserve host permission-change semantics when `check` redacts rule arguments; scoped narrowing and widening now agree with `diff` and `verify`. (#767)
- Report incomplete coverage for malformed Claude permission containers and `allow`/`deny`/`ask` arrays instead of a covered no-change comparison. Unknown extension settings remain allowed. (#768)
- Exercise the #659 oracle with positive, narrowing and neutral controls a bad engine fails, and record how its expectations are labelled. (#659)
- Give release verification's correctness suite a budget re-derived for today's suite, which had outgrown its 20 minutes. (#648)
- Re-run the three live measurements on the 1.0.0 candidate wheel as the runs of record, and refuse a committed run with an unmasked local path. (#658, #659, #660)
- Name composite actions and hook-run scripts as unread host surfaces on the support page. (#701, #702)
- Remove the runbook's manual undraft, which skipped every finalisation check; re-running `finalize` is the only recovery. (#618)
- Make the release rehearsal's provenance drill reach the payload it tampers with, after an untouched control copy passes. (#615)
- Name every kind of host expansion in `preflight`'s explanation, with the total and what was folded. (#681)
- Publish as `1.0.0` on the advisory channel, state the `1.x` stability line, and keep `codex-boundary-json` and legacy policy discovery through `1.x`.
- Commit the ten-server MCP findings table: 76 findings, 1 false (1.3%), re-scored in CI against committed labels. (#658)
- Leave eval-harness and mock tools out of an MCP server's source catalog. (#658)
- Stop reading a topic as a contradiction of `readOnlyHint`: only a modifying effect contradicts it, and a keyword inference also needs an action verb. (#658)
- Stop reporting an MCP source description the reader cannot resolve as missing. (#658)
- Read `.vscode/mcp.json` as JSON with comments. (#659)
- Answer the Claude Code Stop hook's host comparison in under a second. (#661)
- Stop repeating hook advisories within a Claude Code session. (#661)
- Let a host settings narrowing finish without a human review. (#661)
- Document that `check` and `verify` publish changed-file paths verbatim. (#742)
- Read through an in-tree link at a boundary path (runtime contract 39, host-grants inventory `0.5`). (#700)
- Read Go MCP servers' literal tool hints for the contradiction check. (#658)
- Stop calling a narrowed allow rule an expanded allowlist in `check` and `verify`. (#661)
- Keep credential-shaped bytes in a directory or file name out of host inventory output. (#590)
- Name the host capability change in the compact control envelope (runtime contract 38). (#662)
- Support `.vscode/mcp.json` as a first-class host surface. (#731)
- Digest undocumented skill and command frontmatter keys, and read a skill without frontmatter by its documented defaults. (#730)
- Stop counting a symlink to an in-tree regular file as a coverage limit. (#700)
- Compare host configuration in the Claude Code Stop hook when no manifest exists. (#661)
- Answer with one human stop when an untracked host baseline and a blocked host-capability expansion share a change. (#694)
- Compare past an unchanged partial or experimental surface instead of refusing every row (runtime contract 37, verifier schema `0.19`). (#721)
- Add 12 scripted route-parity cases for host-capability changes. (#662)
- Name the change first in the generated `AGENTS.md` and `CLAUDE.md` blocks. (#662)
- Read a Cursor rule's globs the way Cursor writes them. (#729)
- Read Claude Code `extraKnownMarketplaces`, so a marketplace change produces a row. (#720)
- Read a FastMCP tool's literal `readOnlyHint` and `destructiveHint` from source, as claims for the contradiction check to challenge. (#658)
- Add the host-config precision harness under `benchmark/host-config/`. (#659)
- Make a URL-based MCP server's query part of its change digest. (#723)
- Resolve documented Claude skill and command frontmatter instead of refusing it. (#722)
- Add the cold-start harness under `benchmark/cold-start/`. (#660)
- Resolve local Claude Code settings layers by the documented precedence instead of refusing them. (#657)
- Publish a version that reviewed code declares advisory through the ordinary release pipeline, with no qualification claim. (#648)
- Run the FastMCP Context-injection SDK cross-checks on the SDK versions the `[mcp]` extra allows. (#716)
- Freeze the report contract at `1.0` (report `0.43` → `1.0`, runtime contract 34). (#569)
- Tell a widened permission rule from a narrowed one, and stop rating reading files as critical. (#657)
- Lead the Cursor instruction surface with `shipgate diff`. (#662)
- Read `.claude/hooks/hooks.json`. (#689)
- Keep a directory at a recognized host configuration path visible as a failed input. (#613)
- Materialize boundary paths from a verified tree in advisory `diff` and manifest-free PR review. (#686)
- Read the Cursor rule format Cursor actually writes, where `globs:` has no value. (#712)
- Name capability changes in manifest-free host PR review across `verify`, PR comments and `check`. (#684)
- Compare workflow permissions rather than whole-file edits in host diffs. (#685)
- Read literal TypeScript MCP tool descriptions from both SDK registration shapes. (#680)
- Detect shallow checkouts before `diff` scans either side, and print a runnable recovery. (#683)
- Read Go MCP tool descriptions from struct `Description` fields and direct description options. (#658)
- Make every emitted next action lead somewhere, and prove it. (#650)
- Split the release into an advisory line and a qualified gate, and measure both. (#648)
- Compare against the detected base by default in `check`. (#649)
- Show six commands in `--help`, and speak to a reader in their own language. (#652)
- Add `shipgate diff`: one row per host grant a change touches, with no manifest and no committed baseline. (#651)
- Stop inventorying machine-written tool caches. (#598)
- Refuse a required tool source whose declared path is unavailable, once, for every reader. (#585)
- Read every counted hunk row, so header-shaped diff content stops being lost. (#611)
- Name what a change did to the bound each finding depends on. (#515)
- Bind reader-selected input directory names and no-follow entry kinds in the verification plan. (#630)
- Reconfirm recorded verification inputs before returning current control. (#627)
- Route host-only repositories from first discovery to the existing host audit, without a placeholder manifest. (#568)
- Compare supported instruction structure across verifier, local control, preflight, host drift and generated edit hooks. (#545)
- Count actual `insufficient_evidence` qualification outcomes per profile, with denominators. (#520)
- Label conservative action-effect projections separately from their static evidence. (#357)
- Retain base finding evidence for the fingerprint comparison, and expose what changed in its support. (#557)
- Show the bounded human review question at the start of existing PR comments and Check Run summaries. (#555)
- Evaluate externally signed decisions on the bounded human review request, without granting authority. (#537)
- Publish an unsigned, content-bound human review request for one documentation-quality class. (#536)
- Deprecate the path-only instruction-weakening check. (#516)
- Require review for test- and template-only agent names. (#533)
- Treat an `init` generator failure as a product defect, not a request to refill a template. (#328)
- Resolve FastMCP's injected `Context` in the signature projection, and say so when a type cannot be read. (#539)
- Carry a changed MCP endpoint or credential reference to the reviewer. (#538)
- Read Python MCP server registration idioms. (#484)
- Add an adopters registry; its first published number is zero. (#475)
- Stop one unreadable application root from rejecting every agent name in the repository. (#398)
- Make the human entry path reach one useful review, and check it like every other distribution surface. (#498)
- Make the zero-install detector refuse an oversized candidate instead of reading it.
- Measure a reviewer's decision and the next eligible change in the design-partner pilot. (#521)
- Name only releases that exist in everything `init` writes. (#506)
- Fix four lexer defects in the MCP registration reader, in both implementations. (#485)
- Read MCP registration sites in the zero-install detector. (#485)
- Register ten distribution surfaces and test that they agree with the engine. (#497)
- Stop grading any corpus case against `insufficient_evidence`. (#520, #508)
- Report one version from a preview wheel. (#491)
- Release on a cadence, and publish work that cannot be tagged through an unqualified preview. (#491)

### Also in this release: the unpublished `0.16.0` line

Two milestones of engine work: the evidence-first declaration workflow, the
capability delta as a standalone attestation, a route for MCP servers whose
tool surface exists only as code, the compact agent-control envelope across
every setup command, and the release-integrity pipeline that binds a published
wheel to the commit it came from.

#### Highlights

- **The capability delta is a standalone, independently verifiable
  attestation.** `verify` writes an in-toto Statement whose subject is the
  reviewed tree, and `tools/verify-capability-delta.py` re-implements its 31
  rules using nothing of ours. (#470, #469)
- **Declarations are evidence-first.** The scanner asks only what it cannot
  prove, pins every answer to the evidence behind it, and a declaration that
  contradicts what was observed is no longer accepted in silence. (#409, #410)
- **MCP servers that ship no tool export now have a route.** The official
  MongoDB and Grafana servers were reported as *not an agent project*; the new
  `mcp_server_source` input reads the tool name at its registration site.
  (#431)
- **One control envelope across the whole adoption walk.** `init`, `detect`,
  `doctor`, `preflight` and `verify` answer "what may I do next?" with one
  compact object instead of four artifacts and a guess. (#322, #323, #333,
  #339)
- **A first adoption no longer blocks itself.** The absent-input class, the
  monorepo manifest routing, the scaffold disclosure and the launcher fixes
  close the loop-breakers found in three adoption walks. (#334, #363, #384,
  #387, #389, #441)
- **Human-facing output names subjects, not identities.** Findings are grouped
  by the thing they are about, every evidence gap labels its tool the way a
  reader can use, and no surface prints a raw digest at a person. (#329, #364,
  #403, #433)
- **The release pipeline proves what it publishes.** Source-to-wheel byte
  binding, separated verification and publication with a recoverable
  transaction, a non-publishing rehearsal path, and a signed SBOM scoped to
  the shipped wheel. (#342, #343, #344, #345, #355, #356)
- **A `0.x` tag has an evidence bar it can meet**, and it is a smaller corpus
  rather than a weaker judgement: zero unsafe auto-passes, the κ floor and the
  holdout fraction are unchanged. (#341)

#### Since `0.16.0b7`

- The capability delta is now a standalone attestation any consumer can verify. (#470)
- An MCP server whose tool surface exists only as code now has a route. (#431)
- External PRs can now be evaluated without mutating tracked project files. (#326)
- Verifier and evidence explanations now preserve the fact that produced them. (#436, #396, #414, #420)
- The pre-1.0 qualification corpus now has a committed sourcing plan. (#456)
- The determinism boundary is now a published specification, generated from the code. (#473)
- One capability schema, frozen before either surface that will ship it. (#469)
- Replayable incident fixtures turn first-contact activation into a verifiable product path. (#471)
- Reviewed risk overrides no longer masquerade as scan observations. (#460)
- Capability delta now answers the reviewer’s question in subjects, without changing its machine contract. (#437, #439)
- Changed action declarations have a compact reviewer attestation. (#428)
- Cold-reader artifacts now lead with what the agent can do. (#463)
- The #424 repair loop is now pinned by a committed artifact. (#424)
- MCP clients can now see when a server's reassuring annotation contradicts the evidence beside it. (#462)
- The declaration questionnaire is now pinned by something committed. (#425)
- A reviewed risk tag is the manifest refining its own row, not source evidence contradicting it. (#424)
- A `0.x` tag now has an evidence bar it can actually meet, and it is not a weaker judgement. (#341)
- One control vocabulary reaches both streams, and the adoption walk composes end to end. (#323)
- The declaration continuation: a drafted proposal can now reach the person it was drafted for. (#429)
- The route is reachable on a first adoption, and states the only order the protocol allows. (#429)
- The declaration route is reachable on a first adoption. (#429)
- `init` no longer writes a source type it guessed, and says when the block it wrote is a scaffold. (#441)
- The same MCP server declared in two files is one capability, reconciled. (#403)
- The report's `Root agent:` line names the agent instead of hashing it. (#329)
- The loader-contract failure now offers a way forward.
- A new evidence gap now says which subject left the analysed surface. (#433)
- A published tool surface is one reviewed declaration, not one row per tool. (#432)
- A coding agent can now answer the declaration questions the scanner already knows the answers to. (#410, #409)
- Control packs: the rules layer, chosen once at `init`. (#410, #413)
- Human-facing findings are grouped by subject, and a recommendation names only what is missing. (#364)
- The questionnaire asks the unread questions first. (#1745, #419)
- A confirmed declaration is pinned to the evidence behind it.
- `environment.target: template`, for a repository that ships to be copied.
- `SHIP-TRUST-MANIFEST-UNPROTECTED` reads the file GitHub would read.
- `SHIP-TRUST-MANIFEST-UNPROTECTED` — who may change the gate.
- `doctor` says which rung of the adoption ladder you are on.
- A pin re-opens when authoritative evidence is replaced, not only when a reading appears. (#357)
- Existing `capabilities.lock.json` files keep loading.
- A merged declaration block reads in manifest field order.
- One action, one permission list, with no reviewed authority either.
- Authority follows credentials, not functions: declare it once per source. (#410)
- Ask only what the scanner cannot prove, and say how much is left. (#1745, #410, #357)
- Adopter-facing output stops naming the internal identity model. (#329, #327)
- A declaration cannot discharge a category it does not cover, and a published schema keeps its bytes. (#409, #411)
- A declaration weaker than the evidence inferred for it is no longer silent. (#409, #410, #357)
- Every evidence gap now labels a tool the way a reader can use, in every gap kind. (#403)
- Every stage that narrows the analysed surface now records what it removed, and the release decision can read it. (#403, #3076, #308)
- `verify --preview` of a head that is not checked out now asks for the checkout, instead of stopping. (#397)
- `detect` now publishes the same per-candidate `init` commands `init` does when a workspace holds several agent projects. (#397)
- The first scan of an agent whose tools are imported symbols now scaffolds both layers it needs, instead of emitting nothing. (#361)
- Every `<REVIEW_REQUIRED>` in `suggested-declarations.yaml` now says what a legal answer is. (#388, #268)
- `display_literal` now escapes Unicode noncharacters alongside the invisible code points it already covered. They are the same hazard — nothing reaches the reader, so two repository objects render identically — and two of them are worse: PyYAML rejects U+FFFE and U+FFFF outright, so an agent name carrying one made the generated declaration scaffold unparseable, because the document quoting that name in a comment could not be loaded at all. The encoding stays injective, so `undisplay_literal` still recovers the name.
- `verify --preview` on a monorepo now names the project the pull request actually changed, instead of a repository root that `init` refuses. (#394)
- `detect`'s glob-based source suggestion re-ran the whole git inventory walk once per pattern — fifteen walks for one pass. `_candidate_files_matching` now accepts an inventory the caller already built, which both fixes that and is what lets the preview evidence probe ask the *same* suggestion rule about a single directory rather than keeping a second copy of it.
- Project discovery no longer presents a truncated candidate list as a complete one. (#395)
- Google ADK extraction confidence is now measured on the module, not hardcoded. (#393)
- A tool inventory now completes the source that asked for it, instead of shadowing it. (#386)
- An input that is not there is no longer reported as an input with the wrong shape, and no command creates the workspace it was asked to inspect. (#389, #384)
- A manifest type mismatch is an edit, not a bug report. (#387)
- A Google ADK sub-agent's tools are part of the analyzed surface, and a tool the gate did not look at can no longer go unmentioned. (#385)
- One command runs Agents Shipgate from this checkout, and `doctor` now says which Shipgate answered. (#334, #338, #322)
- The launcher announces a spelling the operating system will actually start.
- Two virtual environments over one base are no longer one interpreter.
- `PATH` lookup follows the shell's rule, not "a file exists there".
- A trampoline target must be a command, not a mention of one.
- A quoted program token is read before it is judged to be ours.
- A `#!/bin/sh` console-script wrapper reports the interpreter it `exec`s.
- An `insufficient_evidence` verdict now leads with the gap you can close, and the three lines that announce it agree. (#362)
- Verifier schema `0.8 → 0.9`.
- The PR comment reports the proven fact, not the routing flag.
- The policy comparator honors the split check-id aliases.
- Accepted debt survives the split.
- The headline is bounded once, at the end.
- Unicode format controls are stripped from headline material.
- The verifier headline leads with the release blockers, not with the governance notice that outranked them. (#1917, #365)
- A first adoption no longer reports a policy weakening that could not have happened.
- The blocker title quoted into the headline is normalized and bounded.
- `init` ranks agent-name candidates instead of taking the first one it trips over. (#320, #1745, #324)
- First adoption inside a monorepo no longer starts by writing the wrong manifest. (#1, #363)
- One control vocabulary across the adoption walk.
- A manifest declaration a person owes is no longer routed to the agent. (#323)
- The `AgentControl` union is unchanged, and the compatibility floor stays at `21`.
- A completion cannot rest on a negative verdict.
- A manifest that is not UTF-8 is refused, not rewritten.
- The envelope only calls a string a command when something can run it.
- `control.next_action.path` names the file byte for byte.
- Every `doctor --json` payload carries the route, including the earliest failure.
- A dry run that wrote the CI workflow no longer says nothing was written.
- `scan` is outside this rollout, and now says so. (#323)
- The recommended next command now runs where it was recommended. (#322)
- A prompt or policy edit outside the repository root — or spelled `Policies/` — no longer reports as "nothing in this PR signals a tool-surface change.".
- The `on-tool-source-changes` CI recipes are retired.
- One compact object now answers "what may I do next?", instead of four artifacts and a guess. (#333, #323, #338)
- The release pipeline now proves the wheel it publishes came from the tagged commit.
- Verification and publication are now separate jobs, and a partial publish is recoverable.
- The qualification signer identity is reviewed code, and a release candidate must have been rehearsed.
- The signed SBOM now describes the shipped wheel instead of the CI machine.
- A release candidate can be rehearsed without any publication authority.
- Release test selection matches CI, so candidates fail on correctness evidence rather than timing noise.
- The release page carries the changelog, and the release runs the environment CI approved. (#345)
- Insufficient-evidence remediation now stays framework-aware from the decision engine through every primary short-form surface. (#318)
- Human review now blocks merge and completion, not publication of the evidence a human needs in order to review. (#335)
- Local verification now evaluates committed and uncommitted edits as one effective worktree diff. (#336)
- A coding agent can no longer enforce a verifier result the workspace has outgrown. (#339)
- An unreadable PR diff is no longer reported as "nothing here is agent-related.".
- Google ADK repositories that share one tool between agents can be scanned again.
- Standalone scans now retire the complete verifier route as one lifecycle set.
- The trigger catalog now recognizes a Google ADK `tools=[...]` list, and stops calling a bare package token a version bump.
- `input_set_id` now covers every input the adapters actually read. (#299)
- `SHIP-VERIFY-POLICY-WEAKENED` can now actually see a weakened CI gate.
- `init` no longer fails on a repository that names two files the same.
- A protected-surface stop now names the route, and the non-route that looks like one.
- A first adoption no longer reads as a policy weakening.
- The manifest a run actually loaded is a trust root.
- `check` detects which agent is running it.
- `check`, `audit`, and `preflight` honor the agent-mode error contract.
- A rerun command that actually reruns.
- Preflight recovery keeps the request it failed on.
- Detached diffs never authorize checkout-dependent verification.
- A failed baseline is never recovered by overwriting it.
- Host-audit filesystem failures follow the catalog.
- The audit id distinguishes the actor.
- Static control inputs now fail closed on identity and resource ambiguity.
- Portable host instructions are protected consistently.
- Mechanical repair authorization is subject-bound.
- Adoption wording stands down when something was genuinely weakened.
- A way out of `insufficient_evidence` (#292). (#292)
- Unfilled scaffold placeholders are rejected by the manifest.
- The authority template was unfillable.
- Evidence gaps say whether this diff caused them.
- Framework-correct low-confidence remedy.

#### `0.16.0b7`

- Graded local boundary stop (UX P0, contract v19).
- Stop hook follows `control.state`.
- Own-repo CI verify gates on `blocked,unknown` again. (#274)
- Version advances.

#### `0.16.0b6`

- Reproducible verification identity (P0).
- Terminal receipts and portable execution boundary.
- Externally rooted exact-operation authorization (contract v18).
- Identity and authorization contract versions.
- Immutable CI subject.
- Non-forgeable trust decay.
- Agent-authored coverage proposals (contract v18 clarification).
- Codex marketplace coverage and plugin-path containment.

#### `0.16.0b5`

- Evidence-basis policy gate (P0).
- Non-waivable policy applicability gaps.
- Evidence contract versions.

#### `0.16.0b4`

- Complete zero-config multi-host boundary.
- Host-neutral boundary contract.
- Evidence-bearing host inventory.
- Boundary beta hardening.
- Correction to the original host-governance claim.

#### `0.16.0b3`

- Unambiguous agent control contract (P0).
- Control contract versions.
- Execution, applicability, and mergeability are separate.
- Conductor OSS workflow JSON adapter.

#### `0.16.0b2`

- Root-reachable agent binding graph (P0).
- Binding contract versions.
- Provider-scoped canonical tool identity (P0).
- Identity-safe policies, diffs, traces, and debt.
- Identity contract versions.

#### `0.16.0b1`

- Evidence-backed `passed` verdict.
- Normalized semantic evidence contract.
- Machine-readable static-verdict boundary.
- Capability standard v0.2.
- Qualification trust boundary is explicit.

## 0.15.0 - 2026-07-07

- **First real-history accuracy numbers, published.** The 2026-W26 mined
  corpus (120 merged PRs from stripe/agent-toolkit, block/goose, and
  pydantic-ai) is now labeled (two independent AI labelers, disagreement
  0/10, third-pass adjudicated — pending human spot-check) and scored. On the
  10 PRs the gate engaged, it never wrongly passed an authority-bearing change
  (`needs_human_caught` 1.0, `benign_escalation_rate` 0.0) but also never
  cleanly passed a safe one (`ie_rate_on_safe` 0.5, plus a since-fixed scan
  crash). Full confusion matrix and method in
  [`benchmark/miner/README.md`](benchmark/miner/README.md); the README status
  banner now carries the numbers instead of "none published yet". Real history
  contributes no `must_block` rows, so blocked-recall stays with the
  constructed-adversarial stratum.
- **Config-bound dynamic-toolkit capability detection.** New checks
  `SHIP-CAP-CONFIG-BINDING-REMOVED` (high, suppression-immune) and
  `SHIP-CAP-CONFIG-BINDING-CHANGED` (review item) close the pilot blind spot
  where a diff removed or retargeted a factory's config binding — silently
  expanding the effective tool surface — without any capability delta showing
  in the diff. A conservative same-file config tracer (json/yaml/toml loads,
  `os.environ`, in-file pydantic settings) feeds them; `config → unknown`
  never fires, guarding against false positives.
- **Duplicate `action_surface` action_id collisions degrade instead of
  crashing.** A base reference serialized by a pre-#226 engine could still
  crash `scan`/`verify` at diff time with `Config error: Duplicate
  action_surface action_id`; it now degrades to a source warning
  (review_required), matching the OpenAPI fix in #226. This eliminated the
  four `scan_failed` rows in the W26 corpus.
- **Claude Code plugin marketplace.** The repo now doubles as a Claude Code
  plugin marketplace (`/plugin marketplace add ThreeMoonsLab/agents-shipgate`,
  then `/plugin install agents-shipgate@agents-shipgate`) — the symmetric
  counterpart of the existing Codex marketplace. The plugin is skill-only
  (the auto-triggering skill + the namespaced `/agents-shipgate:shipgate`
  command); the scanner stays in the separately installed CLI and hooks stay
  on the explicit `install-hooks` path. Byte-identity with the canonical
  skill/command sources is test-pinned. Fixed in passing (caught by
  `claude plugin validate`): the canonical `SKILL.md` and `/shipgate`
  command shipped YAML frontmatter with an unquoted `:` in `description`,
  which Claude Code loads as silently-empty metadata — breaking
  description-based skill auto-triggering for every existing install. Both
  are now quoted, all byte-identical copies synced, and a regression test
  parses the frontmatter.

- **Contract v10 (additive): machine-readable `verify_required` on the Codex
  boundary result.** `shipgate check` already escalated to `warn` and routed
  to `verify` when a diff touched a tool surface it cannot gate; that deferral
  now also sets a top-level boolean `verify_required` on
  `shipgate.codex_boundary_result/v1`, and `verify_required` joins
  `agent_result_control_fields` in the runtime contract. Agents switch on the
  field instead of parsing warning prose; the observable pair is
  `decision="warn"` with `verify_required=true` — "no boundary rule fired,
  but capability is not yet gated: run verify before completion" (the
  escalation means a plain `allow` always has `verify_required=false`). The
  field lives on the shared `AgentResultV1` base, so the legacy
  `agent-result-schema.v1.json` carries it too and
  `agent_result_control_fields` validates against both schemas. Additive
  over v9: consumers pinned to `contract_version >= 9` keep working.

## 0.14.0 - 2026-06-30

- **Versioning: the `1.0.0-alpha` line is withdrawn; this work ships as
  `0.14.0`.** An earlier draft of this cycle briefly carried `1.0.0a1`. That
  label was withdrawn: the `report.json` schema (`report_schema_version:
  "0.28"`) is still additive-versioned and not yet frozen, the package is still
  `Development Status :: 4 - Beta`, and no real-world detection-accuracy
  baseline has been published — none of which support a `1.0` line. `0.14.0`
  continues the `0.x` contract line from `0.13.0` and carries the same
  agent-controller cleanup (see
  [STABILITY.md](STABILITY.md#migration-note-0-14-0)). A `1.0` line will begin
  only when the report schema reaches `1.0` and holds without a breaking change.
- **Non-preview `verify` now fails closed on a missing `--config`.**
  `agents-shipgate verify --workspace . --config missing.yaml --json` exits
  `2` with `merge_verdict: "unknown"`, `applicability: "unknown"`, and
  `can_merge_without_human: false`; it writes lightweight verifier/controller
  artifacts but no `report.json` and runs no head scan. This replaces the old
  lenient path where a missing config could trigger-skip and exit `0`.
  `verify --preview --config missing.yaml --json` is unchanged and remains the
  setup/relevance path with exit `0`.
- **Shipgate now has a separate self-dogfood PR workflow.** The root
  `shipgate.yaml` remains the public Codex-plugin marketplace self-scan, while
  `shipgate-self.yaml` and `.github/workflows/agents-shipgate-self.yml` run an
  advisory static-only local-action gate on pull requests with
  `fail_on_merge_verdicts: blocked`, artifact upload enabled, and PR comments
  disabled. This does not scan Shipgate's Python scanner implementation; tests,
  coverage, audit, SBOM, and release signing remain that assurance path.
- **A named high concern now routes to review, not `insufficient_evidence`.**
  When a scan turns up an *active* (not baseline-accepted) high/critical review
  finding, the release decision is now `review_required` even if low-confidence
  extraction would otherwise have produced `insufficient_evidence`. Both
  verdicts are equally non-auto-mergeable, but `review_required` points the
  human at a specific, actionable finding (e.g. the new
  `SHIP-SCOPE-TOOLKIT-UNBOUNDED`) instead of the vaguer "we couldn't see
  enough." `blocked` still outranks everything; IE still fires when the only
  signal is thin extraction. The 2026-06-01 Stripe pilot's silent/IE case now
  surfaces as a routed review. `evidence_gaps` are preserved on the report
  either way, so the extraction-coverage signal is not lost.

## 0.13.0 - 2026-06-12

- **Accepted-debt exception workflow (baseline schema 0.6).** `baseline save`
  gains `--owner`, `--reason`, and `--expires` so the approval metadata the
  v0.5 provenance contract documented as "reviewer-set" is finally settable
  without hand-editing the file (which trips the integrity hash). Metadata is
  stamped on newly-accepted entries; `--apply-to-existing` fills the fields
  into existing entries that lack them — never overwriting a previously-set
  value and preserving each entry's original `recorded_at`/`run_id` history.
  Approval is declared, never inferred, matching the `human_ack` contract.
  New `baseline status` reports accepted-debt aging (owner, age, expiry,
  expiring-soon/expired/unowned summary; `--as-of` pins the date for
  reproducible CI output) and turns into an org governance gate with
  `--require-owner` / `--require-expiry` / `--max-age-days N` — exit 20 on
  violations, advisory exit 0 without gate flags. Expired entries violate
  `--require-expiry`, and entries without provenance fail every active gate
  (unknown history is ungoverned debt, not exempt debt). Legacy 0.2–0.5
  baselines still load; re-saving upgrades them to 0.6.
- **Host-grant drift detection.** `audit --host --save-baseline` records the
  current coding-agent host grants (MCP servers, Claude Code permission rules
  and hooks, workflow scopes, Codex config presence) as the acknowledged state
  in `.agents-shipgate/host-grants.json` (content-only and byte-idempotent —
  no timestamps or machine paths; the directory is already a verify trust-root
  surface, so PR edits to the snapshot stay release-visible). `audit --host
  --drift` deterministically diffs current grants against that baseline with
  per-category added/removed/changed buckets plus `expansion_signals` naming
  the authority-broadening shapes (new or **changed** server, wildcard allow
  added, `deny` or `ask` rule **removed**, hook added or **changed**, workflow
  write scope or `pull_request_target` gained). MCP server and hook entries
  carry a `config_sha256` over their full configuration; inside
  `env`/`headers` only values under secret-looking keys (shared sensitive-key
  vocabulary: token, secret, password, api_key, authorization, …) are redacted
  before hashing, so editing what an existing server or hook can do — args,
  commands, matchers, URL, key sets, or a grant-shaping value like
  `READ_ONLY=false` — is drift while credential rotation is not; the
  baseline's stored `inventory_sha256` is verified at load time and
  hand-edited or malformed baselines fail closed with exit 2. Advisory by default; `--fail-on-drift`
  exits 20 for scheduled CI gates — recipe at
  `examples/github-actions/12-host-grant-drift.yml`. Catches authority changes
  that land outside PR review, where the diff-time `SHIP-HOST-BOUNDARY-*`
  checks cannot see them.
- **`check` defers tool-surface changes to `verify` (coverage boundary).**
  `shipgate check` is boundary-scoped and does not compute the capability
  delta, so a clean boundary result over a diff that changes a
  manifest-declared `tool_sources[].path` no longer returns `allow` — it
  returns `decision="warn"` routing `first_next_action` to `verify`, with a
  `diagnostics[].code="capability_change_requires_verify"` marker and a
  `trace[].step="coverage"` event. Completion is still allowed, but `check`
  no longer green-lights a capability change only `verify` gates, so the local
  loop cannot disagree with `release_decision.decision`. Docs/test/boundary-only
  diffs are unaffected (still `allow`); no `agent_result_v1` schema change.
- **Agent-mode auto-detection.** Agent mode now auto-enables when a known
  coding-agent harness environment is detected (Claude Code exports
  `CLAUDECODE=1`, Cursor `CURSOR_TRACE_ID`), so structured `next_action`
  errors no longer require remembering `AGENTS_SHIPGATE_AGENT_MODE=1`. An
  explicit `AGENTS_SHIPGATE_AGENT_MODE=0` still forces it off.
- **Compact agent stdout for `verify`.** `verify --format agent` (new) prints
  the compact `agent_result_v1` payload (the same artifact written to
  `agents-shipgate-reports/agent-result.json`) on stdout, so one `verify`
  call closes the agent loop without a second file read. Bare `verify --json`
  resolves to this agent surface for verify runs (and to the full verifier
  JSON for `--preview`, whose relevance answer lives in the `trigger`
  block); `verify --format json` is unchanged. Inside a detected
  coding-agent environment, zero-flag `verify` defaults to the agent format.
- **Base auto-detection for `verify`.** When `--base` is omitted, verify
  auto-detects the default branch (`origin/HEAD`, `origin/main`,
  `origin/master`, `main`, `master`) and uses it for diff context — but only
  when the detected ref points at a different commit than the head, so a
  clean checkout of the default branch keeps today's working-tree behavior.
  The detection never fetches. `--no-base` disables it; an explicit `--base`
  always wins. The auto-detected ref is recorded in `base_notes`.
- **`init --claude-code` one-shot setup.** A single flag wires the full
  Claude Code surface: the `CLAUDE.md` managed block, the
  `.claude/skills/agents-shipgate/` skill bundle, the Claude Code hooks, and
  an `agents-shipgate verify --json` alias appended to Makefile /
  `package.json` scripts when those files exist. Idempotent, dry-run without
  `--write`, and reported under the additive `claude_code` key in
  `init --json` output.
- **Pre-commit hooks now run the verifier.** The `agents-shipgate` and
  `agents-shipgate-strict` pre-commit hook entries switch from unconditional
  `scan` to the trigger-gated `verify` flow (the `files:` regex pre-gate is
  unchanged), so local commits get the same merge-verdict surface as CI and
  diff-only trigger rules are evaluated once the hook fires.
- **`fix_task.patches[]`.** When `verify --suggest-patches` routes the repair
  to the coding agent, the fix task now carries the machine-applicable
  suggested patches (`{finding_id, check_id, patch}` with the discriminated
  set/append/remove-pointer payloads) so the agent gets concrete edits, not
  just prose instructions. Manual patches stay excluded and the field is
  additive — repair aid, never a gate input.
- **`fix_task` names low-confidence sources on `insufficient_evidence`.** The
  verify fix task for an `insufficient_evidence` verdict no longer dead-ends
  at the threshold sentence: it names each low-confidence source (count,
  source type, ref) with the explicit-inventory remedy and quotes up to
  three source warnings. Complements the report-layer
  `evidence_coverage.evidence_gaps[]` (schema v0.26); the route stays human
  because declaring an inventory asserts authority a coding agent must not
  invent. Deeper adapter-level config-bound toolkit detection is designed in
  `docs/engineering/config-bound-capability-detection.md`.
- **Claude Code adoption surfaces reworked.** The README gains a
  "Use with Claude Code" section, `docs/agents/use-with-claude-code.md` opens
  with the recommended one-command `init --claude-code` setup, and the
  `agents-shipgate` skill description triggers on change artifacts (MCP
  servers/tools, tool decorators, permission scopes, approval policies, agent
  CI) instead of product-name phrases only.
- **Cold-start dead ends now print an executable next action.** Human-mode
  CLI error paths surface the same ranked recovery step that agent mode
  emits as JSON: `scan`/`doctor`/`verify` config errors print a
  `next: …` / `why: …` hint (e.g. `next: agents-shipgate detect …` on a
  missing manifest), and the `init --write` → `scan` CHANGE_ME placeholder
  failure routes to the manifest edit instead of the generic missing-file
  advice — in both human and agent mode. `verify` also gains agent-mode
  structured errors (`AGENTS_SHIPGATE_AGENT_MODE=1`) and scan-parity
  flag-error vs run-error handling, so flag mistakes are never answered
  with manifest diagnostics. Hints are suppressed in agent mode to keep
  the `docs/errors.json` single-JSON-line contract. Driven by the
  2026-06-10 cold-start funnel test
  (`marketing/cold-start-funnel-test-2026-06-10.md`).

- Add the GTM plan of record (`marketing/gtm-strategy.md`), launch kit,
  design-partner outreach kit, and launch blog draft; README shows the
  verifier PR-comment verdict ("What your PR sees") and links the
  coding-agent install path from the quickstart.

- **Agent-native protocol.** `shipgate check --agent
  {codex,claude-code,cursor} --workspace . --format agent-json` is now the
  canonical one-command agent path. It returns the stable
  `agent_result_v1` contract with explicit completion, stop, repair,
  human-review, policy-provenance, source-artifact, and exit-code fields.
- **`agent_result_v1` policy provenance is required in 0.13.0 producers.**
  The schema name stays `agent_result_v1`; all in-tree producers now emit the
  required `policy` object plus `policy_snapshot_sha256`. Consumers validating
  older v0.12.0 objects should treat this as the 0.13.0 schema publication
  point and update together with the package version.
- **MCP server mode narrowed to `shipgate.check`.** The optional
  `[mcp]` server is now a read-only static adapter that accepts caller-provided
  diff text and returns exact `agent_result_v1`. The v0.12.0 preview tools
  (`shipgate_preview`, `shipgate_verify`, `shipgate_explain_finding`) were
  never listed in `STABILITY.md`; they are removed in favor of the single
  agent protocol command/tool.
- Policy weakening detection now compares parsed before/after policy YAML
  from reconstructed file content when available, so quoted scalars, inline
  comments, and hunks that omit the rule id still block.
- `shipgate check --head <ref>` or `--base <ref>` alone now fails closed with
  a structured CLI error. Provide both refs, or omit both to check local
  uncommitted changes.

## 0.12.0 - 2026-06-09

- **Actionable `insufficient_evidence` (report schema v0.26).**
  `release_decision.evidence_coverage.evidence_gaps[]` now lists one
  structured remediation row per low-confidence tool / source warning
  (`{kind, subject, source_type, source_ref, why, next_action}`), and scan
  writes an advisory `suggested-inventory.json` skeleton next to
  `report.json` whenever low-confidence tools exist — in the same
  MCP-export shape every `tool_inventories` manifest key loads. Pure
  projection of the existing coverage counts; thresholds, decisions, and
  fingerprints are unchanged.
- **Local capability-release ledger (`registry` v0.1).**
  `agents-shipgate registry ingest --attestation <file>` appends a
  normalized, content-addressed row to a JSONL ledger (idempotent);
  `registry query` filters by repo / verdict / capability id /
  trust-root flag. The v0 substrate for the cross-repo attestation
  registry; design boundary for any hosted aggregation documented in
  `docs/hosted-plane-design.md`, and the v1.0 report consolidation
  proposal in `docs/report-v1-consolidation-rc.md`.
- **Host capability governance v0 (`SHIP-HOST-BOUNDARY-*`).** New
  diff-aware, suppression-immune check family covering coding-agent host
  grants: MCP server additions/changes in `.mcp.json` /
  `.cursor/mcp.json` / `.vscode/mcp.json`, Claude Code
  `permissions.allow` expansion (wildcard-shaped rules like `Bash(*)`
  **block**; scoped expansions route to human review), `permissions.deny`
  removal, hook changes, GitHub workflow permission expansion
  (`write-all` blocks; read→write routes to review), and new
  `pull_request_target` triggers. Policy mirror at
  `policies/host-boundary.shipgate.yaml`; concepts and reviewer guidance
  in `docs/mcp-governance.md`. Trust-root classification now also covers
  `.claude/settings.json` / `.claude/settings.local.json` /
  `.cursor/mcp.json` / `.vscode/mcp.json`.
- **`audit --host` zero-config inventory.** One read-only command that
  answers "what is my coding agent currently allowed to do in this
  repo?" — MCP servers (env *keys* only, never values), permission rules
  with wildcard flags, hooks, and workflow write scopes /
  `pull_request_target` — as one page of Markdown or `--json`. Works
  without `shipgate.yaml`.
- **Policy packs v0.2: conditional composition + org distribution.**
  `match` gains `all_of` / `any_of` / `none_of` combinators (flat fields
  stay implicitly ANDed — fully backward compatible) and parameter
  predicates gain declared-bound comparisons (`maximum_above`,
  `minimum_below`), so rules like "financial action with amount unbounded
  or above 1000 must declare approval" are now declarative.
  `checks.policy_packs` entries accept an optional `sha256` content pin
  that fails the scan closed when a shared/org pack is tampered with.
  Schema frozen at `docs/policy-pack-schema.v0.2.json`.
- **MCP server mode (optional `[mcp]` extra).** `agents-shipgate
  mcp-serve` exposes `shipgate_preview`, `shipgate_verify`, and
  `shipgate_explain_finding` over stdio so shell-less agents can query
  the verifier in-loop. Pure projection layer: no network, no mutating
  tools, no second gate (`docs/mcp-server.md`).
- **PreToolUse boundary hook for Claude Code.** `install-hooks --target
  claude-code` now also registers a `PreToolUse` hook: editing a
  protected trust-root surface routes the tool call to the human
  (`permissionDecision: "ask"`, or `deny` via
  `AGENTS_SHIPGATE_PRETOOLUSE_DECISION`) with an explanation — the
  authority boundary surfaces in-session, before the edit, instead of at
  PR time. The protected-surface list is rendered at install time from
  the verify check's `TRUST_ROOT_SURFACES`, so hook and gate cannot
  drift.
- **Native GitHub Check Run support.** New Action inputs `check_run` /
  `check_run_name` publish the merge verdict as a Check Run
  (`mergeable` → success, `blocked` → failure, human-routed verdicts →
  neutral) with up to 50 line-level annotations from `report.sarif`
  (`scripts/github_check_run.py`; requires `checks: write`). New recipes:
  `examples/github-actions/09-risk-labels-and-reviewers.yml` (risk labels
  + trust-root reviewer routing from existing outputs) and
  `10-check-run-annotations.yml`.
- **`agent_weakens_gate` fixture.** One-command trust-root demo
  (`agents-shipgate fixture run agent_weakens_gate`): the head commit
  deletes the repo's Shipgate CI workflow — the cheapest reward-hack —
  and the verifier returns `merge_verdict: blocked` with
  `can_merge_without_human: false` via the suppression-immune
  `SHIP-VERIFY-CI-GATE-REMOVED` / `SHIP-CODEX-BOUNDARY-CI-GATE-REMOVED`
  checks.
- **Privacy hardening.** The redaction passthrough for already-redacted
  values now honors only marker kinds Shipgate itself emits, so scanned
  values formatted like `[REDACTED:...]` can no longer smuggle payloads
  past forced sensitive-key redaction. Added symlink-escape regression
  tests for input loading and `apply-patches` containment.
- Add a GitHub/verify `agent-result.json` artifact that uses the existing
  `agent_result_v1` schema instead of introducing a second agent-result
  contract. The Action exposes `agent_decision`, `risk_level`, `audit_id`,
  `required_reviewers`, and `policy_snapshot_sha256`, and the opt-in
  `fail_on_decisions` input now fails closed when configured but no compact
  agent decision is available.
- Phase 7 makes capability diff the default verifier review primitive when a
  reviewed base lock is committed: `verify` emits head capability locks plus
  semantic diff JSON/Markdown review artifacts when available, and attestation
  output moves from schema `0.1` to `0.2` to bind capability lock/diff hashes.
- SARIF results now prefer stable policy rule IDs when a finding carries one,
  while preserving the built-in Shipgate `check_id` in properties. Existing
  GitHub code-scanning alerts keyed by the previous rule ID may close/reopen
  on the first upgrade run.
- Add the repo's advisory self-dogfood Shipgate workflow, product-hardening
  gap-closure docs, Agent Workflow Evidence schemas, and the AgentPR Governance
  case catalog / acceptance spec.

## 0.11.0 - 2026-05-31

- **Verifier adoption-loop release prep.** Public docs and discovery metadata now
  lead with the verify-first adoption path, pinned `v0.11.0` snippets, verifier
  artifacts, merge verdicts, `fix_task`, and explicit Action merge-policy
  examples. Adds the verify-native `ai_generated_refund_pr` fixture for the
  blocked refund PR demo and introduces the provisional
  `agents-shipgate feedback export` command plus
  `docs/feedback-schema.v0.1.json` for redacted design-partner feedback loops.

- **Verifier PR comment v2 + additive Action outputs.** The GitHub Action now
  defaults to the verifier workflow (`verify_mode: verify`) and the
  capability-review PR comment (`pr_comment_style: capability-review`) for the
  next minor release. The comment starts from
  `release_decision.decision`, renders a top capability-change table, surfaces
  trust-root warnings, separates required human/coding-agent work, and links the
  generated artifacts. The v1 findings-oriented comment remains available for
  one minor release cycle with `pr_comment_style: findings`.
  - New Action outputs are additive:
    `should_run`, `trigger_action`, `trigger_rule_ids`, `verifier_verdict`,
    `trust_root_touched`, `policy_weakened`, `capability_changes_added`,
    `capability_changes_modified`, and `capability_changes_removed`.
  - Existing outputs are preserved; `decision` remains the preferred release
    gating output.
  - `verifier.json` now includes a derived `capability_review` projection
    over `report.capability_change` and `report.verifier_summary`. It is
    reviewer-facing only and cannot disagree with the head scan's
    `release_decision`.

- **New large-scale sample + asserted latency budget.**
  Adds `samples/large_multi_framework_agent/` — a production-shape retail-ops
  AI assistant with ~65 tools across five tool sources (payments OpenAPI,
  fulfillment OpenAPI, CRM MCP, internal warehouse MCP, OpenAI Agents SDK).
  Exercises the pipeline (loaders → checks → release decision → reports +
  packet + privacy redaction) at realistic load, well beyond the 5–15 tool
  range covered by the existing samples. The manifest declares *partial*
  governance coverage on purpose so the scan surfaces a realistic mix of
  blockers, review items, and audit-envelope activity (~10 critical
  approval gaps, ~70 review items, severity overrides, suppressions,
  manual risk hints).
  New `tests/test_large_sample.py` (12 cases) asserts:
  - **Latency budget of 10.0 s wall-clock per scan** (typical: 1–2 s on a
    2024 laptop). The release gate lives on the CI critical path; a
    silent regression that doubles scan time would be felt by every
    adopter. The budget is generous to absorb CI variance — if the
    typical time exceeds half the budget, the sample has grown or the
    pipeline has regressed.
  - **Structural shape**: all 5 sources contribute tools; tool count in
    [50, 100]; findings in [40, 200]; decision blocked; at least one
    critical `SHIP-POLICY-APPROVAL-MISSING`; scope-coverage fires;
    severity-override audit envelope populated; contribution rules
    exhaustive over findings; privacy/reviewer/heuristics audit
    envelopes emitted.
  No committed `expected/report.{md,json}` goldens (intentional — pinning
  50+ findings × 20+ report sections through every schema bump is high
  cost, low signal). Auto-discovered as `agents-shipgate fixture run
  large_multi_framework_agent`; NOT added to `self-check`'s default
  fixture set so install verification stays fast.

- **`init --write` now ensures `agents-shipgate-reports/` is gitignored.**
  Closes a long-standing DX gap: the reports directory created by the first
  `scan` would silently appear in `git status` (and could be committed by an
  agent running `git add -A`). On every `init --write` we now also write a
  managed block to `.gitignore`:
  - File missing → created with just the block.
  - File present without our markers and without an existing
    `agents-shipgate-reports/` line → managed block appended (separated by
    one blank line; user content preserved byte-for-byte).
  - File present with our markers → upserted (unchanged / updated / migrated
    on version bump; refused on a newer version).
  - File present with `agents-shipgate-reports/` (or `/agents-shipgate-reports`
    / `agents-shipgate-reports` / `/agents-shipgate-reports/`) already on its
    own line → no-op (`already_present`). Normalization mirrors what
    gitignore itself does: trailing whitespace is stripped (gitignore
    ignores it on patterns), but **leading whitespace is not** — a line
    like ` agents-shipgate-reports/` (one leading space) is a broken
    pattern that git does not honor, so we fall through and append our
    managed block. Mid-line `#` is *not* treated as a comment introducer
    (gitignore only treats line-leading `#` as a comment, so
    `agents-shipgate-reports/  # legacy line` is a literal pattern that
    matches nothing — we again fall through and append). The same
    leading-whitespace rule applies to `!`-negations:
    ` !agents-shipgate-reports/` is not honored by git, so we don't treat
    it as `skipped_negated` either.
  - File present with `!agents-shipgate-reports/` → no-op
    (`skipped_negated`). Explicit user opt-outs are respected.
  - File present with ambiguous markers (e.g. duplicate blocks) → no-op
    (`skipped_ambiguous`).
  Idempotent on both LF and CRLF hosts (CRLF is preserved when writing,
  and the marker regex tolerates a trailing `\r` so the second `init
  --write` recognizes the existing block rather than appending a
  duplicate). Also runs when the manifest already exists so
  repos that adopted Shipgate before this CLI version get the line on their
  next `init --write`. Failure modes (symlinked `.gitignore` chain, path is
  not a regular file, write error) emit an `error`/`skipped_*` outcome but
  never block `init` — exit code is unchanged from prior versions.

  The outcome is surfaced in `--json` output as a new
  `gitignore: {status, path, message, block_version}` field. A human-readable
  one-line message prints to stdout (or stderr for skip/error statuses);
  `unchanged` and `already_present` are quiet so the success path stays
  scannable. New module: `agents_shipgate.cli.discovery.gitignore_block`.
  New tests: `tests/test_init_gitignore.py` (48 cases covering pure
  parsing, upsert, variant detection, CRLF parse + two-run CRLF
  idempotency, mid-line-`#` no-stripping, leading-whitespace rejection
  (space + tab + on negations), trailing-whitespace acceptance, and
  end-to-end through the CLI).

- **MVP readiness polish.** Check metadata now carries public `mvp_tier`
  triage labels; the OpenAI Agents SDK static extractor can scan a directory of
  immediate `*.py` files; and CLI / GitHub summaries lead with the
  baseline-aware decision, headline, evidence coverage, and next action.
  - `mvp_tier` is metadata only. It does not affect check execution, severity,
    fingerprints, baselines, `release_decision`, or CI exit behavior.
  - OpenAI Agents SDK single-file and directory modes now both emit
    manifest-relative POSIX `source_ref` values. The extractor delegates to the
    shared Python static helper, so runtime/context parameters named `self`,
    `cls`, `ctx`, `context`, `config`, `runtime`, `run_manager`, or `callbacks`
    are omitted from normalized input schemas.
  - CLI top findings now show the highest-impact 3 active findings, prioritized
    by release blockers then review items. `list-checks` plain text includes
    `mvp_tier` as a third tab-separated column; use `--json` for stable
    programmatic consumption.

- **v0.21 — `--no-heuristics` CLI flag closes the round-3 / round-4 E5
  carryover.** `Finding.provenance_kind` has shipped on every report since
  v0.15 as required+non-nullable wire metadata but had no consumer for
  four review cycles. v0.21 lands the consumer the field was always
  designed for: a security/GRC-friendly filter that excludes findings
  whose provenance is `keyword_heuristic` or `regex_heuristic` from the
  active release-gating set.
  - New `--no-heuristics` flag on `agents-shipgate scan` (stable in
    0.x). When set, findings whose `provenance_kind` is in
    `NO_HEURISTICS_EXCLUDED_PROVENANCE_KINDS` (today: `keyword_heuristic`
    and `regex_heuristic`) are marked `suppressed=True` with
    `suppression_reason="filtered by --no-heuristics"` BEFORE the
    release decision is built. Filtered findings remain in `findings[]`
    for transparency; they no longer gate release. The KEEP list is
    `static_declaration`, `ast_extraction`, and `policy_pack` —
    declared/parsed-shape findings and explicit external rules stay in
    scope.
  - New top-level `report.heuristics_filter` audit envelope. Required +
    always present on emitted scans regardless of whether the flag was
    set (parallel to `privacy_audit` shape). Fields: `enabled`,
    `excluded_provenance_kinds: list[str]`, `filtered_finding_count`,
    `filtered_by_kind: dict[str, int]`. Earns the contract weight of
    `Finding.provenance_kind` by giving it a first-class consumer.
  - Manifest-driven suppression wins on overlap: a finding the user
    explicitly suppressed via `checks.ignore` keeps the user's reason
    text even when its provenance_kind would have triggered the
    filter. The audit envelope still counts the overlap so reviewers
    see the filter's effective scope.
  - `ReviewerSummary` lens/audit counts already reflect the post-filter
    active set (the filter runs before `build_reviewer_summary`); no
    new field added to `ReviewerSummary` — the dedicated envelope is
    the right audit home.
  - Schema bump: `report_schema_version: "0.20"` → `"0.21"`. v0.20 moves
    to frozen-reference; existing v0.20 consumers ignore the new field.
  - Contract-stamp pin in `docs/architecture.md` bumped to date
    `2026-05-23`, report `v0.21`, packet `v0.6` (unchanged). The
    `test_architecture_doc_contract_stamp_matches_runtime` regression
    test moves in lockstep.
  - 12 new tests in `tests/test_no_heuristics.py` covering: pure-
    function filter semantics (KEEP / FILTER classifications per
    provenance_kind), envelope shape parity across enabled=True/False,
    manifest-suppression preservation, contract-list completeness
    (every value in `NO_HEURISTICS_EXCLUDED_PROVENANCE_KINDS` is a
    real `ProvenanceKind`; KEEP+EXCLUDE partition is exact), end-to-
    end `run_scan(no_heuristics=True)`, CLI subprocess smoke test,
    monotone-non-increasing reviewer-summary lens counts under
    filtering.
  - **Decision recorded.** Round-4 review's E5 carryover offered ship-
    or-retire on `provenance_kind`. We ship. Retiring would have forced
    a deprecation cycle on a stable-contract field used by every
    report since v0.15; shipping the flag earns the weight and serves
    a real audience (security/GRC reviewers triaging declared-only
    findings before promotion).

- **v0.21 — CI coverage gate raised from 75% → 85% (E7 from round-4 review).**
  Both `.github/workflows/ci.yml` and `.github/workflows/release.yml` now
  pass `--cov-fail-under=85`. Aggregate coverage on `main` at the time of
  the bump is ~88%, so the gate is +10pp tighter with ~3pp headroom for
  day-to-day movement. The bump catches the next time a refactor lands
  materially less-covered code without corresponding tests. No source
  change required to land — the gate is simply closer to the actual
  signal. Per-file coverage is not enforced; the aggregate floor only
  rises in step with what's already proven on `main`.

- **v0.21 — decompose `inputs/n8n.py` into `inputs/n8n/` package (E8 from
  round-3 review).** The largest input adapter (1493 lines monolithic)
  is now a 6-module package with per-concern boundaries; the public
  surface (`N8nAdapter`, `load_n8n_artifacts`) is unchanged via
  `__init__.py` re-exports. No behavior change — all 30 `tests/test_n8n.py`
  cases pass byte-identical; M3 trust-lint passes; M5 plugin validation
  passes; adapter-discovery contract test (PR #111) passes.
  - `_common.py` (300 LOC) — constants (`N8N_NODE_TYPE_RE`,
    `FROM_AI_RE`, `N8N_SOURCE_TYPES`, `BUILTIN_N8N_PREFIXES`,
    `HTTP_METHODS`), `_NodeItem` and `_Edge` data classes, leaf string
    / path / hash / redaction helpers, node-kind classification.
  - `_secrets.py` (122 LOC) — secret scanning of parameters / notes /
    `pinData` / `staticData` against the v0.19 global `SECRET_PATTERNS`
    layer.
  - `_auth_risk.py` (148 LOC) — credential references, `AuthInfo`
    synthesis, risk-hint heuristics, HTTP path hint.
  - `_tools.py` (492 LOC) — Tool extraction for the 5 flavours (ai,
    workflow, code, http, mcp_client) + projected `mcp`, schema
    extraction (`$fromAI(...)` macro, `inputSchema`, `outputSchema`,
    `parameters.fields`), MCP Client Tool selection mode, tool-artifact
    recording.
  - `_workflows.py` (464 LOC) — workflow file loading, shape detection,
    `_extract_workflow` orchestrator, connection-graph edges, node-record
    builders, dynamic-surface emission.
  - `_adapter.py` (249 LOC) — `N8nAdapter`, `load_n8n_artifacts`, and
    auxiliary loaders (`_load_inventory_ref`, `_load_credential_stubs`,
    `_load_structured_refs`, `_artifact_paths`, `_credential_entries`).
  - Dependency direction is a DAG at module-load time:
    `_common ← _secrets, _auth_risk ← _tools ← _workflows ← _adapter`.
    `_tools` calls back into `_workflows` for record builders and
    dynamic-surface emission via late imports inside the call sites
    that need them — keeps the static import graph one-way.
  - `tests/test_public_surface_contract.py::test_supported_inputs_match_adapter_class_vars_bidirectionally`
    updated from `glob("*.py")` to `rglob("*.py")` so adapter
    sub-packages are scanned (the contract test was written when n8n
    was a single file).
  - Closes round-3 evolution item E8; brings the largest input adapter
    in line with the typical adapter file size (mcp.py 148, openapi.py
    343, langchain.py 305). Largest sub-module now is `_tools.py` at
    492 LOC.

- **Adoption kit rendering externalized.** Codex and Claude Code
  `--agent-instructions` skill bundles now render from packaged
  `adoption-kits/` files instead of Python string constants. Downstream repos
  can provide `.agents-shipgate/adoption-kit.yaml` or
  `--agent-instructions-kit <path>` for local overrides, and generated skill
  directories now carry `.agents-shipgate-kit.json` sidecars for managed
  migrations.

- **v0.20 — third-party adapter entry-point discovery (E4 from round-3 review).**
  Opens the same extension surface for adapters (input loaders) that M5
  already opened for check plugins. Discovery is gated by the existing
  `AGENTS_SHIPGATE_ENABLE_PLUGINS=1` env var and `--no-plugins` CLI flag.
  - New entry-point group: `agents_shipgate.adapters`. A third-party
    package declares an adapter class (or instance) in its
    `pyproject.toml` under
    `[project.entry-points."agents_shipgate.adapters"]`; the class must
    satisfy the `ToolSourceAdapter` Protocol — `source_type` ClassVar,
    `scope` ClassVar (`per_source` or `per_scan`), `artifact_class`
    ClassVar, and a `load(source, base_dir, manifest)` method.
  - New module `src/agents_shipgate/inputs/adapter_validation.py` with
    four load-time gates: `load_failed`, `bad_protocol`, `bad_scope`,
    and **`source_type_collision`** — the load-bearing trust rule
    rejecting any third-party adapter whose `source_type` shadows a
    built-in or another already-registered third-party adapter.
  - New top-level `discover_third_party_adapters(registry, *,
    plugins_enabled, loaded_adapters)` in `inputs/protocol.py` walks
    `entry_points("agents_shipgate.adapters")`, validates each entry,
    and registers the valid ones onto the supplied registry. Both
    valid and invalid records surface in
    `report.loaded_adapters[]` so reviewers can see what was skipped.
  - New report field `loaded_adapters: list[dict[str, Any]]` parallel
    to `loaded_plugins[]`. Items carry `name`, `value`, `distribution`,
    `version`, `source_type`, `validation_status`,
    `validation_errors[]`, `runtime_errors[]`. Required + present on
    every emitted scan (empty list when `--no-plugins` or no
    third-party adapters are installed). The schema generator marks
    each item's eight fields as required.
  - `--strict-plugins` (v0.17+) extended to cover adapter failures.
    Any non-`valid` `loaded_adapters[]` row OR non-empty
    `loaded_adapters[].runtime_errors` now elevates the scan to exit
    code 4 alongside the existing plugin failures.
  - `--no-plugins` flag help text updated to mention third-party
    adapter discovery is also disabled.
  - `run_validated_adapter` (in `adapter_validation.py`) provides a
    runtime safety wrapper for callers that want to capture
    exceptions into `loaded_adapters[].runtime_errors` instead of
    propagating them. The dispatcher's existing `_absorb` artifact-
    class check already fires `TypeError` for artifact smuggling;
    runtime wrapping is opt-in for future adapter-execution paths.
  - 21 new tests in `tests/test_adapter_entry_point_discovery.py`:
    each of the four gates + valid-class + valid-instance + env-var
    gating + `--no-plugins` overrides + collision-with-each-builtin
    parametrize + collision-between-third-parties + `--strict-plugins`
    end-to-end + runtime safety net (exception capture, wrong return
    type, artifact smuggling).
  - STABILITY.md gains a new "Third-party adapter discovery (v0.20+)"
    subsection under "Trust-model invariants" documenting the four
    gates + the `source_type_collision` load-bearing rule.

- **v0.20 — top-level `reviewer_summary` block.** Adds a deterministic
  projection of the reviewer lens surfaces (`tool_surface_diff`,
  capability/intent diff, `action_surface_diff`, evidence matrix) and
  audit envelopes (`policy_audit`, `privacy_audit`, baseline integrity
  findings). Parallels v0.12's `agent_summary` for the reviewer side:
  `agent_summary` answers "what should an agent do next?" and
  `reviewer_summary` answers "what should a reviewer look at first?".
  - Schema: bumped `report_schema_version` 0.19 → 0.20. The new block
    is required + non-nullable on the wire (Pydantic-Optional only for
    legacy test helpers). v0.19 schema is preserved at
    `docs/report-schema.v0.19.json`.
  - Fields: `verdict` (mirrors `release_decision.decision`), `headline`
    (≤200 chars, PR-comment-friendly), per-lens activity counts
    (`tool_surface_changes`, `capability_misalignments`,
    `action_surface_changes`, `evidence_matrix_gaps`), per-audit
    counts (`severity_overrides_applied`,
    `severity_overrides_tier_crossed`, `privacy_redactions`,
    `baseline_integrity_issues`), and `first_recommended_surface`
    (deterministic pointer or `null` on a clean scan).
  - `first_recommended_surface` priority: blocked → release_decision,
    insufficient_evidence → release_decision, then action_surface_diff
    > baseline_integrity > tier-crossed policy_audit >
    capability_intent_diff > tool_surface_diff > privacy_audit >
    evidence_matrix > null. Encoded in `_pick_first_recommended_surface`
    and pinned by `test_reviewer_summary.py`.
  - Projection invariants: pure (no I/O, no LLM calls), deterministic
    (same inputs → byte-identical output, asserted by
    `test_build_reviewer_summary_is_deterministic`), cannot disagree
    with the underlying lens/audit data.
  - STABILITY.md + docs/agent-contract-current.md: new bullets +
    enum-additivity rule mirroring `agent_summary.verdict`.

- **Docs: refresh `docs/architecture.md` to v0.19 reality.** The doc
  was stuck at pre-v0.6 conceptually — it described `core/models.py`
  as the shared model home (deleted in PR #95), framed adapters as
  free-function `load_<name>_artifacts(...)` (pre-v0.11 pattern), and
  did not mention the `schemas/` layer, the five reviewer lenses
  (tool surface / capability-intent / action surface / policy audit
  / evidence matrix), the three audit envelopes (policy audit,
  privacy audit, baseline audit log), the AST trust lint, plugin
  validation gates, severity-override floor, baseline integrity, or
  the privacy redaction layer. Refresh covers the v0.19 pipeline
  end-to-end, names every module, cross-links to `STABILITY.md` for
  each contract, and pins exit code `6` (strict `baseline verify`
  failure). No code change.

- **v0.18 / PR #1 trust-hardening: `dynamic_default` contract in
  `CheckMetadata`.** Formalizes the M1 dynamic-severity contract closed
  in v0.17.
  - `CheckMetadata.dynamic_default: bool = False` opts a check into the
    swing-severity category — its emitted finding severity depends on
    user-declared manifest values rather than the static catalog
    default. The severity-override resolver must receive the
    manifest-effective default via `extra_known_check_defaults`;
    otherwise tier-crossing comparison runs against the static catalog
    default and an aggressive override can silently bypass the gate.
  - A new model validator rejects `dynamic_default=True` without
    `floor_severity` — a swing check without a floor has no safety net.
  - `SHIP-ACTION-POLICY-VIOLATION` now declares `dynamic_default=True`
    and `floor_severity="medium"`. Two distinct contracts apply to
    existing manifests; both produce loud `ConfigError` (exit 2):
    - **Hard floor (no bypass).** Manifests resolving the check below
      `medium` — i.e., to `low` or `info` — are rejected by the
      `floor_severity` validator. `acknowledge_overrides` does NOT
      bypass the floor; the only remedies are to raise the override to
      `medium` or above, or remove the override entirely.
    - **Tier-crossing requires ack.** Downgrading from the catalog
      default `high` to the floor `medium` crosses the high → normal
      tier boundary. This case is allowed only with an
      `acknowledge_overrides` entry that supplies a reason; without one
      it is rejected with a tier-boundary error (not a floor error).
    Manifests currently overriding `SHIP-ACTION-POLICY-VIOLATION` to
    `low`/`info` cannot fix the regression by adding an ack — they must
    raise the override severity. Manifests overriding to `medium`
    without an ack pass once the ack is added.
  - `cli/scan.py:_dynamic_check_defaults` is the new canonical
    aggregator. It seeds every catalog check carrying
    `dynamic_default=True` with its static default (step 1), overlays
    manifest-effective values for action-surface policies (step 2), and
    adds policy-pack rule IDs (step 3). The seed loop guarantees the
    resolver's internal-consistency guard cannot false-positive on user
    input that overrides a swing check without declaring the
    corresponding manifest section.
  - A contract test `test_dynamic_default_aggregator_completeness`
    fails the moment someone adds a new `dynamic_default=True` catalog
    entry without ensuring the aggregator covers it.
  - Future checks emitting at manifest-declared severity must (A) set
    `dynamic_default=True` in `CHECK_METADATA` and (B) add an aggregator
    overlay branch in `cli/scan.py:_dynamic_check_defaults`. The
    contract test enforces both.
- **v0.18 / PR #1 plugin gate: `dynamic_default_not_supported`.**
  - New plugin-validation status rejects plugins declaring
    `AGENTS_SHIPGATE_METADATA.dynamic_default=True`. Plugins have no
    path into the scan dispatcher's aggregator and so could never
    receive the manifest-effective default needed for tier-crossing
    comparison; emitting at that severity directly is the supported
    path (with the floor contract still applying via
    `CheckMetadata.floor_severity`).
  - The gate runs **before** `_coerce_metadata()` so a plugin declaring
    `dynamic_default=True` without `floor_severity` lands in
    `dynamic_default_not_supported` rather than being mis-classified
    as `bad_floor` by the new `CheckMetadata` model validator.
- **v0.18 / PR #2 review follow-up: per-call-site allowlist pinning.**
  PR #91 review caught two structural holes in the v0.18 trust lint
  extension:
  - **P1**: the allowlist matched on `(relative_path, surface)` only,
    so one entry blanket-permitted every occurrence of a surface in
    a file. A future unreviewed `subprocess.run(...)` added to an
    already-allowlisted file would slip past silently.
  - **P2**: `importlib.resources` was globally exempted, so
    `files(name)` calls produced no violation. The current uses
    pass a literal `'agents_shipgate'` anchor, but a future
    user-controlled anchor would bypass the dynamic-import lint.

  Both are closed by tightening the allowlist contract:
  - `AllowedException` now carries `line: int` and `snippet: str`
    (canonical `ast.unparse` of the offending node) in addition to
    `relative_path` and `surface`. `_violation_allowed` matches on
    all four fields. Adding a new `subprocess.run` call to an
    already-allowlisted file now requires a new entry; changing an
    existing call's argv shape changes the `snippet` and fails the
    contract test.
  - `importlib.resources.` joins `FORBIDDEN_ATTR_CALL_PREFIXES`, and
    `importlib.resources` joins `TRACKED_NON_FORBIDDEN_MODULES`. The
    earlier draft of this PR only forbade `importlib.resources.files`,
    which left `read_text`, `read_binary`, `path`, `open_text`,
    `open_binary`, `is_resource`, `contents`, `as_file`, and any
    future addition under the module as a parallel bypass — each
    takes the same anchor-package argument and would have been
    silently allowed. The prefix entry catches the whole family.
    `from importlib.resources import <attr>; <attr>(...)` and
    `import importlib.resources as res; res.<attr>(...)` both
    resolve to canonical `importlib.resources.<attr>` and trip the
    prefix. Both first-party call sites in `triggers.py` and
    `fixtures.py` (currently `files`-only) are individually pinned
    with the literal `'agents_shipgate'` anchor in the snippet — a
    future `files(some_user_anchor)` or `read_text(some_user_anchor,
    ...)` call would change the snippet and fail the test.
  - `Violation` gains `snippet: str` captured via `ast.unparse(node)`.
  - New regression test
    `test_allowed_exceptions_pin_subprocess_run_per_call_site`
    asserts that multi-call files (triggers.py, artifacts.py) have
    distinct entries per call site, so the P1 bypass cannot
    reappear via consolidation.
  - New regression test `test_allowed_exceptions_have_no_duplicates`
    asserts no two entries cover the same call site.
  - Negative-control: injecting a 4th `subprocess.run` into
    `triggers.py` now fails the contract test with the precise
    `(line, surface, snippet)` triple. Injecting
    `files(user_var)` in place of `files('agents_shipgate')` fails
    similarly.

- **v0.18 / PR #2 trust-hardening: static AST lint widened to entire scanner.**
  Previously `tests/test_adapter_static_only.py` AST-scanned only
  `src/agents_shipgate/inputs/`; the public claim in STABILITY.md and
  README is broader ("the scanner does not execute or import user code").
  The lint now structurally enforces the broader claim.
  - Scope widened: scanner now walks every `.py` file under
    `src/agents_shipgate/` via `rglob`. The legacy
    `test_invariant_lint_covers_every_adapter_module` was paranoid for
    the 18-file `inputs/` case and no longer scales to ~80 files — the
    new contract test
    `test_no_unallowlisted_forbidden_surface_in_scanner` is the
    replacement, asserting a definitive PASS/FAIL signal over the whole
    sweep.
  - Four legitimate first-party meta-CLI surfaces are allowlisted via a
    new `ALLOWED_EXCEPTIONS` tuple of `AllowedException` entries, each
    with prose rationale:
    - `cli/bootstrap.py` `subprocess.run(...)` — chains
      `detect → init → scan → apply-patches` against Shipgate's own CLI.
    - `cli/discovery/artifacts.py` `subprocess.run(["git", ...])` —
      probes the user repo for file inventory.
    - `triggers.py` `subprocess.run(["git", "diff", ...])` — trigger
      evaluation reads diff content.
    - `cli/self_check.py` `__import__(name)` — validates that supplied
      modules are installed. Runs only under
      `agents-shipgate self-check`.
  - Two contract tests prevent allowlist rot:
    `test_allowlist_entry_matches_real_surface` (every entry must
    correspond to a real surface) and
    `test_no_unallowlisted_forbidden_surface_in_scanner` (every forbidden
    surface must be allowlisted or eliminated).
  - `importlib.resources` added to `ALLOWED_FORBIDDEN_MODULE_IMPORTS`
    for bundled-package files (e.g. `fixtures.py`, `triggers.py`).
    `importlib.metadata` remains allowed for plugin/adapter discovery.
  - `_scan_source` now returns structured `Violation` objects
    (`line`, `surface`, `message`) instead of preformatted strings, so
    callers can route by `surface` against `ALLOWED_EXCEPTIONS`.
  - STABILITY.md "Trust-model invariants" widened to cite the entire
    scanner package and adds a "Meta-CLI surfaces (allowlisted,
    audited)" subsection documenting each of the four entries.

- **v0.17 / M1 trust-hardening: severity-override floor + audit.**
  - `core.models.CheckMetadata` gains an optional `floor_severity` field
    (Severity | None). 16 release-critical built-in checks now declare a
    hard floor:
    - `SHIP-POLICY-APPROVAL-MISSING` (critical → floor "high")
    - `SHIP-ACTION-{FINANCIAL-WRITE-CONTROL-MISSING, DESTRUCTIVE-ROLLBACK-MISSING,
      WILDCARD-SCOPE, EFFECT-ESCALATED, APPROVAL-REMOVED}` (critical → floor "high")
    - `SHIP-AUTH-{MISSING-SCOPE, MANIFEST-BROAD-SCOPE, TOOL-BROAD-SCOPE,
      SCOPE-COVERAGE-MISSING}` (high → floor "medium")
    - `SHIP-SCOPE-{TOOL-OUTSIDE-PURPOSE, PROHIBITED-TOOL-PRESENT}` (high → floor "medium")
    - `SHIP-INVENTORY-{WILDCARD-TOOLS, LOW-CONFIDENCE-PRODUCTION-SURFACE}` (high → floor "medium")
    - `SHIP-POLICY-CONFIRMATION-MISSING` (high → floor "medium")
    - `SHIP-SIDEFX-IDEMPOTENCY-MISSING` (high → floor "medium")
  - Any `checks.severity_overrides` entry that resolves below the floor
    is rejected as a manifest config error (exit 2). The floor is hard;
    no acknowledgement bypasses it. **Breaking** for manifests that
    previously downgraded these checks below their new floor — fix by
    raising the override to floor-or-above, or removing the override.
  - `checks.severity_overrides` accepts both the legacy scalar form
    (`SHIP-XYZ: medium`) and a new rich form
    (`SHIP-XYZ: { severity, reason, expires }`). Reason flows into the
    new audit row; expires gives reviewers a time-bounded override.
  - New `checks.acknowledge_overrides[]` block. Required for any
    severity override whose application crosses a severity tier
    boundary (critical ↔ high, high ↔ medium/low/info) as a downgrade.
    Tier-crossing **upgrades** never require ack (strictly more
    conservative). Same-tier downgrades (medium → low) don't require ack.
    For checks emitted with manifest-declared severity (action-surface
    policies via `SHIP-ACTION-POLICY-VIOLATION`, policy-pack rules)
    the resolver compares against the strongest declared severity
    across the manifest, not the static catalog default — so a
    `severity: critical` action policy with override `high` is
    correctly tier-crossing and requires ack.
  - Expired `acknowledge_overrides` entry raises a manifest config error
    (exit 2) — no advisory-mode bypass. Same hard contract applies to
    `expires` on rich-form `severity_overrides` entries.
  - New top-level `report.policy_audit` block surfacing every applied
    override:
    `policy_audit.severity_overrides_applied[].{check_id,
    default_severity, applied_severity, manifest_path, reason,
    tier_crossed, direction, expires}`. Always emitted on scans (empty
    envelope when no overrides applied); required + non-nullable on
    the wire (mirrors the v0.12 `agent_summary` pattern). Lands at
    `report_schema_version: "0.17"` alongside M8's
    `release_decision.contribution_rules[]` — both audits are additive
    and share the same schema bump.
  - Markdown report renders a new "Policy Audit" section between
    Release Decision and Summary when overrides exist. GitHub step
    summary adds a one-liner counting overrides + tier-crossed +
    upgrades/downgrades.
  - New module `core/severity_overrides.py` owns floor/tier/ack/expiry
    resolution as a pure function; `core/findings.py::apply_severity_overrides`
    still consumes a flat `dict[str, Severity]` so existing direct
    callers and tests stay byte-compatible.
  - `AgentsShipgateManifest.severity_overrides()` still returns the
    flat scalar projection for back-compat; new
    `severity_override_entries()` returns the rich shape and
    `acknowledge_overrides()` returns the ack list.
- Added `release_decision.contribution_rules[]` — a deterministic
  per-finding audit of how each finding contributed to the release
  decision (M8 of the Trust Hardening Pass). Bumps
  `report_schema_version` to `0.17` (shared with M1's `policy_audit`).
  Exactly one row per `report.findings` entry (including suppressed)
  with `category` ∈ `{blocker, review_item, excluded}` and `rule` ∈
  `{policy_block_new, severity_block_new, policy_baseline_accepted,
  severity_baseline_accepted, review_required, sub_threshold,
  suppressed}`. The new `STABILITY.md` "Release decision truth table"
  documents which `(rule, category)` pair fires for every
  `(blocks_release, severity, baseline_status, fail_on)` combination.
  Additive only: no semantic change to `decision`, `blockers[]`,
  `review_items[]`, `fail_policy.exit_code`, or strict-mode exit codes —
  the audit reflects existing behavior, it does not modify it. The
  field defaults to `[]` for legacy reports loaded via
  `explain-finding` so consumers never need an existence check.
- Replaced the hardcoded `if/elif` source-dispatch in `cli/scan.py` with a
  real `ToolSourceAdapter` Protocol and `AdapterRegistry`. Every loader
  (MCP, OpenAPI, OpenAI Agents SDK, Google ADK, LangChain, CrewAI, n8n,
  Codex plugin, OpenAI API, Anthropic API) is now an adapter class that
  registers with `agents_shipgate.inputs.protocol.REGISTRY`. The scan
  pipeline returns a typed `ArtifactBag` so framework artifacts retain
  their concrete types into `ScanContext`. Framework adapters now fire
  correctly when configured via top-level manifest sections without a
  matching `tool_sources` entry. Internal refactor — no behavior change
  for users.
- Added minimal source provenance to findings. `agents-shipgate scan` now
  emits `report_schema_version: "0.11"` with optional structured location
  keys on `findings[].source`: `path`, `start_line`, `end_line`,
  `start_column`, and `pointer` (RFC 6901). Populated for the common
  tool-source loaders (OpenAPI, MCP, OpenAI tool artifacts, Anthropic
  tool artifacts) when the source file is YAML; JSON inputs carry `path`
  and `pointer` but no line. SARIF emits the position via
  `physicalLocation.region.startLine` (and `endLine` / `startColumn`
  when present), with the JSON pointer under
  `properties.shipgatePointer`. Capability-Intent Diff markdown appends
  `(at path:line)` to misalignment rows when provenance is available.
  `run_id` explicitly excludes the new provenance fields so YAML line
  drift cannot churn the hash. Reports without populated provenance
  remain byte-identical to v0.10 because `report_json_payload` strips
  unset keys.
- Added JSON-first tool-surface diff for PR review. `agents-shipgate scan`
  now emits `report_schema_version: "0.10"` with always-present
  `tool_surface_facts` and `tool_surface_diff` fields. The diff explains
  added/removed/changed tools, high-risk tag changes, scope drift, enforcement
  control changes, policy drift, finding deltas, and accepted debt without
  changing `release_decision.decision`, strict/advisory exit behavior, or SARIF.
- Added `agents-shipgate scan --diff-from <path>` for comparing against a prior
  `report.json` or v0.3 baseline JSON. `--baseline` still controls finding
  baseline status and strict-mode filtering; `--diff-from` controls only
  `tool_surface_diff`.
- Baseline files now save as schema `0.3` with optional `tool_surface_facts`.
  Schema `0.2` baselines continue to load for accepted-debt matching but cannot
  enable surface diff by themselves.
- GitHub Action adds `diff_from`, `diff_base`, and `diff_enabled`. Setting
  `diff_base: target` performs a best-effort target-branch scan with the
  PR-side installed package and falls back to a disabled diff note on fetch,
  config, schema, or scan failures.
- Release Evidence Packet schema bumped to `0.2` with a compact
  `tool_surface_diff` section derived from the report JSON.
- Added optional manifest-level HITL validation evidence mode under
  `validation:`. The scanner now reads local approval traces, override logs,
  high-risk auto-approval exclusions, and promotion criteria to structure
  evidence gaps for reviewers; it does not generate those runtime artifacts or
  certify readiness.
- Tightened HITL evidence wording and provenance. `SHIP-EVIDENCE-*` findings
  now describe missing or incomplete local review evidence without implying
  runtime controls are absent, and include deterministic
  `evidence.source_provenance[]` entries. `source_provenance` is excluded from
  finding fingerprints, so adding provenance does not rotate existing HITL
  baselines or suppressions.
- Release Evidence Packet schema bumped to `0.3` with
  `human_in_the_loop.runtime_control_disclaimer`,
  `human_in_the_loop.source_provenance[]`, and
  `human_in_the_loop.provenance_mode`.
- Added `samples/hitl_evidence_covered_agent`, a refund-domain fixture with
  local approval trace, override log, high-risk exclusion, and promotion
  criteria evidence.
- Added four `SHIP-EVIDENCE-*` checks. Existing baselines may surface these as
  new findings after upgrade when a manifest opts into `validation:`.
- Add `agents-shipgate scenario suggest` (target: `0.9.1`), a YAML export that
  fans out `report.json.suggested_scenarios[]` into concrete
  per-finding/per-tool dynamic validation steps.
- Added ranked next-action diagnostics: `detect --json` and `doctor --json`
  now emit `diagnostics: [...]` and `next_actions: [...]` blocks alongside
  the existing single-string `next_action` field. Coding-agent callers can
  recover from common first-run failures (missing manifest, zero tools,
  unresolved `CHANGE_ME`, missing source files, MCP/OpenAPI artifact-only
  workspaces, dynamic toolsets, production targets without permissions, and
  three negative-control cases) without consulting human-facing docs. Errors
  emitted under `AGENTS_SHIPGATE_AGENT_MODE=1` carry the same `next_actions`
  array. Diagnostic catalog and schema in [docs/diagnostics.md](docs/diagnostics.md).
- Behavior change: when a required `tool_sources[].path` does not
  resolve (file missing OR resolves outside the manifest directory),
  `agents-shipgate doctor --json` exits **0** with
  `unresolved_sources: [...]` and a `SHIP-DIAG-MISSING-SOURCE-FILE`
  diagnostic so an agent gets a routable next action. The non-JSON
  `agents-shipgate doctor` form prints the same diagnostic in
  human-readable form and exits **3** so interactive users still see a
  loud failure. `agents-shipgate scan` is unchanged — it still raises
  `InputParseError(3)` on the same condition regardless of `--json`.
- `DetectResult` gains a `workspace_signals` block (Python file count,
  `pyproject.toml`/`requirements.txt` presence, conventional dir hits) used
  by the new diagnostic resolvers to discriminate negative-control cases.
  The block is additive; existing fields are unchanged.

## 0.8.0 - 2026-05-05

- Report schema bumped to `v0.8`. New top-level required `release_decision` block:
  `{decision, reason, blockers, review_items, evidence_coverage, baseline_delta, fail_policy}`.
  - `decision` is one of `"blocked" | "review_required" | "passed"` and is the
    recommended release-gate signal for v0.8+ consumers.
  - `blockers` and `review_items` are reference-only entries
    (`id, fingerprint, check_id, severity, title, baseline_status`) — full
    Finding payloads stay in `findings[]`.
  - `release_decision` is **baseline-aware**: matched criticals appear in
    `review_items` (accepted debt), not `blockers`. Critical severity is
    **policy-independent** — even advisory CI surfaces a new critical as a
    blocker (with `would_fail_ci=false`).
  - `release_decision.fail_policy.exit_code` matches the process exit code
    one-for-one across all `ci_mode` × `fail_on` × `--baseline` combinations.
- `summary.status` is preserved byte-for-byte for backwards compatibility
  with v0.7 consumers. It stays baseline-blind (a baseline-matched critical
  still flips status to `release_blockers_detected`). The intentional
  divergence from `release_decision.decision` is documented in
  [STABILITY.md](STABILITY.md#release_decisiondecision-vs-summarystatus).
- `docs/report-schema.v0.8.json` added; `v0.7.json` retained as a frozen
  reference. JSON-schema validation catches missing `release_decision` on
  any emitted report.
- Markdown / GitHub Action / CLI summaries now lead with the Release
  Decision block (Decision → Reason → Blockers → Review items → Evidence
  coverage → Baseline delta → Fail policy). SARIF output is unchanged.
- GitHub Action exposes four new outputs: `decision`, `blocker_count`,
  `review_item_count`, `ci_would_fail`. Existing outputs (`status`,
  `critical_count`, `baseline_*`, `adk_*`, `report_*`, `exit_code`)
  unchanged.
- The release verdict path remains deterministic and LLM-free: no agent
  execution, tool call, model call, MCP connection, network access, or
  telemetry is added for v0.8.
- `exit_code_for_report()` refactored to share `effective_fail_on()` and
  `baseline_filtered_active()` helpers with `build_release_decision()`,
  so the standalone exit code and `release_decision.fail_policy.exit_code`
  cannot drift. New regression test pins this across the matrix.

## 0.7.0 - 2026-05-01

Adoption activation: makes the v0.6 features visible to humans and AI
coding agents on real repos, plus exposes per-check remediation
metadata so agents can route findings without re-walking the catalog.

- Agent-facing docs surface:
  - New "Should I run Shipgate on this PR?" trigger table in
    `AGENTS.md` with the soft-stop rule (don't skip MCP/OpenAPI-only
    repos that surface as `is_agent_project: false`).
  - New `docs/agent-recipes.md` — copy-pasteable AI-agent workflows
    for the canonical 4-call flow.
  - New `docs/autofix-policy.md` — four classes (safe / medium /
    manual / never), catalog-vs-Finding contract, strict derivation
    rule, three patch states, unknown-check-id fallback,
    `apply-patches --confidence` table, decision tree.
  - New `docs/minimal-real-configs.md` — per-framework references to
    runnable `samples/*` fixtures (no inline snippets to drift).
  - `docs/INDEX.md` cleanup: stale `report-schema.v0.5.json` link
    removed; current schema link now `report-schema.v0.7.json`.
  - `docs/quickstart.md` adds a "second 60 seconds" real-repo path.
- `CheckMetadata` extensions:
  - New `autofix_safe`, `requires_human_review`, `suggested_patch_kind`
    fields on every check (45 entries). `docs_url` populated for every
    check pointing at a stable `### SHIP-...` anchor in
    `docs/checks.md`. 7 new per-check sections added to `docs/checks.md`
    so every check has a stable anchor.
  - Catalog-level safety bools stay conservative — even checks whose
    generator usually produces a safe non-manual patch (stale-manifest
    removals, scope coverage) keep `autofix_safe: false` /
    `requires_human_review: true` because the generator can fall back
    to `ManualPatch` in edge cases (ambiguous duplicates, etc.).
    `suggested_patch_kind` is informational — describes what the
    generator targets when conditions are clean.
- `Finding` extensions + derivation:
  - Same four optional fields on every Finding, populated by
    `annotate_remediation` during scan. Three patch states handled
    distinctly:
    - `patches: None` (no `--suggest-patches`) → seed from
      CheckMetadata; safe-closed fallback for unknown check IDs
      (policy packs, third-party plugins).
    - `patches: []` (--suggest-patches ran but generator emitted
      nothing) → safe-closed shape with `suggested_patch_kind: "none"`.
      Does NOT fall back to catalog (the report carries no patches).
    - `patches: [...]` (non-empty) → strict derivation rule:
      `autofix_safe: true` ONLY when EVERY emitted patch is non-manual
      AND high-confidence. Mixed states fall to safe-closed.
  - `docs_url` always sourced from CheckMetadata (patches don't carry
    per-instance documentation URLs).
- Report schema bumped to `v0.7` per
  [STABILITY.md](STABILITY.md#json-report-fields-stable) ("`report_schema_version`
  bumps minor on additive changes"). `docs/report-schema.v0.7.json`
  added; `v0.6.json` retained as a frozen reference.
- `_run_id` excludes the four new derived fields plus `patches` so
  toggling `--suggest-patches` (or future enrichment fields) doesn't
  shift the hash. New regression test pins this.
- Plugin-loading isolation: every code path that reads the catalog
  during scan honors the scan's `plugins_enabled` setting, including
  the `_attach_patches` recommendation lookup.
  `AGENTS_SHIPGATE_ENABLE_PLUGINS=1 agents-shipgate scan --no-plugins`
  no longer loads plugins.
- Onboarding prompt rewrite: `prompts/add-shipgate-to-repo.md` now
  leads with the canonical 4-call flow (`detect → init --write --ci →
  scan --suggest-patches → apply-patches --json`) and includes the
  decision tree from `docs/autofix-policy.md`. Soft-stop rule
  documented inline. `apply-patches --json` flag added so the
  reporting step has structured data to read.
- Dual-copy prompt parity: byte-identical mirror between
  `prompts/` and `skills/agents-shipgate/prompts/` enforced by
  `tests/test_prompt_parity.py` so the two surfaces can't drift.
- Test coverage: 314 tests pass. New test files:
  `tests/test_remediation_metadata.py`,
  `tests/test_finding_remediation.py`,
  `tests/test_docs_links.py`,
  `tests/test_prompt_parity.py`,
  `tests/test_v07_metadata_roundtrip.py`.

## 0.6.0 - 2026-04-30

Agent-friendly adoption: compresses Shipgate setup into a single
tool-using turn for AI coding agents.

- Added `agents-shipgate detect` — read-only command that classifies a
  workspace as an agent project and reports which framework(s) it uses,
  with confidence and per-framework evidence.
- `agents-shipgate init` now auto-detects by default. Generated
  manifests are schema-valid (validated before write) and include
  framework-specific tool sources and config blocks (LangChain, CrewAI,
  Google ADK, OpenAI Agents SDK, Anthropic, OpenAI API). The legacy
  CHANGE_ME-heavy template is preserved under `--minimal`.
- Added `agents-shipgate init --ci` — opt-in flag that writes
  `.github/workflows/agents-shipgate.yml`. Orthogonal to `--write`:
  each gets its own overwrite-refusal check. Detects cross-workflow
  shipgate references and skips with a distinct message.
- Added `agents-shipgate scan --suggest-patches` — attaches Patch
  objects to every active finding (machine-applicable for the safe
  subset; ManualPatch for everything else). `Finding.patches` is
  absent when the flag is not set; non-opting JSON consumers see no
  contract change.
- Added `agents-shipgate apply-patches` — applies patches from a scan
  JSON report. File-grouped, single SHA per file, dry-run by default,
  containment-checked against the report's new `manifest_dir` field.
- v0.6 patch generators (manifest-target only):
  - High-confidence `RemovePointerPatch` for the 3 stale-manifest
    checks (SUPPRESSION, POLICY, RISK-OVERRIDE).
  - Medium-confidence `AppendPointerPatch` for
    `SHIP-AUTH-SCOPE-COVERAGE-MISSING` (NOT applied at default
    `--confidence high` — adding scopes can encode policy choices).
  - Permanent `ManualPatch` (with anti-pattern instructions) for
    `SHIP-API-TRACE-{APPROVAL,CONFIRMATION}-MISSING` — flipping
    approved/confirmed in a trace patches the evidence, not the agent.
- Bumped report schema to v0.6 (additive: optional `Finding.patches`
  array; new top-level `manifest_dir`). v0.5 schema retained for
  reference.
- Anthropic-specific glob coverage in `init`: tools and policies
  matching `tools/anthropic-tools.json` and
  `policies/anthropic-policy.yaml` now populate the `anthropic:` block
  automatically.
- Added end-to-end agent task `02_three_command_flow` exercising the
  full `detect → init → scan → apply-patches` pipeline.
- Added `ruamel.yaml>=0.18` as a dependency for round-trip-preserving
  YAML edits in `apply-patches`.

## 0.5.1 - 2026-04-29

- Polished launch-facing docs after the v0.5.0 release.
- Updated active examples and discovery metadata to the v0.5.1 release tag.
- Added curated launch marketing and presentation assets while excluding them
  from PyPI source distributions.
- Fixed stale baseline-mode CLI help text.

## 0.5.0 - 2026-04-28

- Added static LangChain/LangGraph and CrewAI Python adapters with manifest
  source types, supplemental inventories, framework report blocks, fixtures,
  and self-check coverage.
- Added framework-specific checks for dynamic LangChain/CrewAI tool surfaces
  and missing function-tool metadata.
- Promoted GitLab CI and CircleCI to first-class integration recipes with
  advisory, strict baseline, artifact, multi-config, and tool-source trigger
  examples.
- Added report schema v0.5 for additive LangChain/CrewAI framework fields.
- Added a framework adapter checklist for future static framework support.
- Deduplicated `source_warnings`; baselines from 0.4.x may report a small
  number of resolved warning entries on first run after upgrade.

## 0.4.0 - 2026-04-27

- Added declarative YAML policy packs with manifest, CLI, report, SARIF, and GitHub Action support.
- Split `SHIP-API-OPERATIONAL-READINESS` into atomic OpenAI API operational readiness check IDs.
- Kept `SHIP-API-OPERATIONAL-READINESS` as a deprecated compatibility alias for suppressions, severity overrides, baseline matching, and check metadata.
- Removed the legacy top-level `check_severity_overrides` alias; use `checks.severity_overrides`.
- Added report schema v0.4 with `loaded_policy_packs` and stabilized Google ADK warnings in the framework surface.
- Added an internal framework adapter seam and documented runtime inventory as design-only.

## 0.3.0 - 2026-04-26

- Added static Google ADK support through `tool_sources[].type: google_adk` and supplemental `google_adk` manifest artifacts.
- Added ADK Python AST and Agent Config YAML extraction for agents, function tools, toolsets, callbacks/plugins, sub-agents, eval references, and explicit local inventories.
- Added six ADK readiness checks covering dynamic toolsets, unfiltered MCP toolsets, missing function metadata, long-running contracts, guardrail evidence, and production eval coverage.
- Added SARIF output via `--format sarif` and GitHub Action SARIF/baseline/ADK outputs.
- Added report schema v0.3 with a generic `frameworks.google_adk` surface summary.
- Added reusable local trace normalization for explicit trace/eval artifacts.

## 0.2.0 - 2026-04-26

- Added manifest-aware checks, deterministic report metadata, check severity overrides, `fail_on`, `init`, `doctor`, `explain`, multi-config scan support, and check entry-point hooks.
- Renamed the project to Agents Shipgate and hardened v0.1 release-readiness behavior.

## 0.1.0

- Initial Agents Shipgate MVP.
- Manifest-first scan over local MCP JSON, OpenAPI specs, and optional OpenAI Agents SDK AST metadata.
- Markdown and JSON reports.
- Advisory and strict CI modes.
- GitHub composite action.
