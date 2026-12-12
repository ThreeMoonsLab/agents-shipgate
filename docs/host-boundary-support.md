# Static Host-Boundary Support

Agents Shipgate's zero-config boundary is a static configuration review. It
does not execute a coding agent, connect to MCP servers, call tools, import user
code, or verify that a host enforced the configuration at runtime.

`shipgate check` always evaluates every recognized changed repository surface.
The `--agent` option identifies the caller for routing and rerun commands; it is
not a host-coverage selector.

## Repository scope

Repository scope is deterministic and is the default for `check`, verification,
and `audit --host`.

Use `shipgate diff --base <ref> --head <ref>` to compare two committed
snapshots. Host mode uses the selected head's merge base with the base ref
and reads the scoped host inputs from both Git trees. This gives large
checkouts a committed comparison when the working-tree inventory exceeds
its limits. The usual invocation without `--head` compares the working tree.

Validate `diff --json` against the [host diff 0.4 JSON Schema](capability-diff-schema.v0.4.json).
Only a committed comparison includes `head_ref` and `head_commit`. The installed
CLI advertises `capability_diff_schema_version` and `capability_diff_schema_path`
in `contract --json`. The [application comparison](application-comparison.md)
has its own schema. Both comparisons are advisory.

| Adapter | Status | Repository surfaces | Static semantics |
|---|---|---|---|
| OpenShell | static inventory | root/nested `.shipgate/openshell.json` selecting arbitrary repository policy files | [Pinned policy schema 1 inventory](openshell-support.md), authored/effective-snapshot roles, explicit/defaulted fields and named read limits; runtime enforcement and freshness remain unverified |
| Codex | first-class | `.codex/config.toml`, `.codex/hooks.json`, a `.mcp.json` a `.codex-plugin/plugin.json` selects | sandbox, approvals, network, MCP/app approvals, hooks |
| Claude Code | first-class | `.claude/settings.json`, `.claude/settings.local.json`, `.mcp.json` (the root one, a Claude Code plugin's, and a nested one nothing else selects), `CLAUDE.md`, Claude skills | permission modes/rules, sandbox/network, additional paths, MCP restrictions, plugins and their marketplaces (`extraKnownMarketplaces`), hooks, [settings it runs as commands and endpoint, trust and loader `env` entries](#claude-code-commands-and-env) |
| Cursor | first-class | `.cursor/cli.json`, `.cursor/mcp.json`, `.cursor/rules/**` | Shell/Read/Write rules, MCP declarations, instruction trust roots |
| VS Code MCP | first-class | `.vscode/mcp.json` | MCP servers; `sandbox` and per-server `sandboxEnabled`; `${input:…}` references by name, never value; `envFile` recorded as a limit; other top-level keys partial |
| Shared/GitHub | first-class | `AGENTS.md`, Shipgate policies/state, skills, `.github/workflows/*.yml` and `*.yaml` (an `AGENTS.md` or `CLAUDE.md` in that directory is an instruction file, #1110) | instruction/gate weakening, workflow permissions and triggers (the event context apart from job token scopes), reusable-call permission ceilings and the permissions of same-repository called workflows, remote step action references, named secret sources passed to reusable workflows, agent launches (documented agent action inputs, `run:` steps that are one plain `claude -p` / `codex exec` command, `run:` steps that mention an agent CLI in shell this audit does not parse, named as a limit) and `actions/checkout` refs |

A registered adapter reports `complete`, `not_applicable`, `partial`, or
`experimental` coverage. A relevant malformed, unreadable, binary, oversized,
external, unresolved-symlink, or unsupported input prevents a complete control
result. An in-tree symlink at a boundary path is read at its target and recorded
in `resolved_through` (#700), and so is a link anywhere that points at an
in-tree file. A limit on a file read that way, such as a skill whose
structure could not be established behind `.claude/skills -> ../.agents/skills`,
is named as unchanged, like one at its own path, only when the link, with the
same text at each link on the way, and the file it lands on are both
unchanged between the compared sides (#822); any change to either keeps it a
blocking limit, as before. A dangling link, a link that leaves the repository,
or a directory link outside the boundary paths refuses the whole comparison, even
when no host file sits behind it (#688). That refusal is deliberate (#659),
and it caused every widening the 1.0 host-config measurement missed. One
exception (#1004): a directory link outside the boundary paths, such as
`.happy/terraform/envs/dev/modules -> ../../modules`, is named as an unchanged
`unreadable` limit, and the rest compared, when Git proves it unchanged
without following it. On both sides it is the same mode `120000` entry and
link text, naming in one hop a directory inside the repository that does not
hold the link, whose Git tree object is the same and holds no link or
submodule; a working tree's copy is read entry by entry, untracked and ignored
files included, except what is untracked beneath a name the walk never enters
(`__pycache__`, `node_modules`, `.venv` and the like). A directory several
links name is examined once. One directory may hold 10,000 files, and each
comparison examines up to 20,000 files and performs up to 1,024 Git lookups
across all its links. When a bound is reached, the link retains its limit
and reports the reason. A link where a host reads agent configuration keeps its
blocking limit however unchanged, so configuration cannot be moved behind a
link: one named like a configuration file (`AGENTS.md`, `pkg/CLAUDE.md`), one
at, under or above `.claude`, `.codex`, `.cursor`, `.vscode`, `.shipgate`,
`.agents`, `.agents-shipgate`, `.github` or `policies` at the repository root
(a nested `docs/.cursor` or `docs/.vscode` is not one, as this entry reads
neither there), one inside a `.claude`, `.codex`, `.github`, `.shipgate` or
`.<name>-plugin` directory at any depth, and one whose directory holds a file
that through the link would be one a host reads, all decided by the boundary
registry's own patterns. Any change to the link or to what it names, and a
dangling, external, escaping, looping or chained link, still refuses. A
configured `verify` scans a committed tree — the base, and the head under
`--head` as the Action runs it — with the links a checkout of that commit
holds: a link that opens a file or directory inside the repository, such as
`CLAUDE.md -> AGENTS.md` or `.claude/skills -> ../.agents/skills`, is recreated
as that link instead of failing the tree. A reader that refuses links refuses
it there too, and a read that follows it reaches only that commit's own files.
A committed link that is absolute, leaves the repository, dangles, loops or
passes more than eight links, a link this system cannot create, a link whose
name collides with a directory's name or that sits in a directory whose name
collides with a file or link name, as a case- or normalization-insensitive
filesystem would fold them (on every platform), and on Windows any committed
link, still refuse that tree before anything is compared (#688).
Path classification is case-insensitive so protected files cannot evade review
on macOS or Windows. A case variant is also read as its lower-case spelling:
`.github/workflows/CI.YML` is parsed and evaluated as a workflow, and
`.codex/CONFIG.TOML` as the Codex config (#1143). Only a `.yml` or `.yaml`
directly in the root `.github/workflows/` is a workflow, for `check` as for
the comparison: a `policies/*.shipgate.yaml` pack is not, whatever keys it
holds. Nested `.codex/**`, `.mcp.json`, and
`.github/workflows/**` copies remain protected for repository-wide drift and
trust-root review, even when the host only loads the root copy. Which host a
nested `.mcp.json` is reported under is decided by what selects it, below.

### Which host a `.mcp.json` belongs to

The registry finds `.mcp.json` by its file name at any depth, and its servers
are read the same way wherever it is. The host they are published under comes
from the declarations that select the file, not from its name (#936):

1. The repository's root `.mcp.json` is Claude Code's project MCP
   configuration.
2. A Claude Code plugin selects the `.mcp.json` at its plugin root, the
   directory of a `.claude-plugin/plugin.json` or a `./` plugin source an
   in-repository `.claude-plugin/marketplace.json` lists, and any `.mcp.json`
   its manifest's or marketplace entry's `mcpServers` names by a `./` path.
3. A Codex plugin selects what its `.codex-plugin/plugin.json` `mcpServers`
   names, a relative path or a list of them inside the plugin directory, and
   the plugin root's `.mcp.json` when the member names no path: the rule the
   Codex plugin reader of `scan` applies.
4. A `.mcp.json` none of those selects, in a directory that holds another
   plugin manifest — a format this entry does not read, such as
   `.grok-plugin/plugin.json`, `.cursor-plugin/plugin.json`, any other
   `.<name>-plugin/plugin.json` or `.github/plugin/plugin.json`, or a Codex
   manifest that cannot be read as a JSON object or names other files — is published under host `unknown`: which host loads its
   servers is not established, and nothing makes them Claude Code's. `diff`,
   `verify` and the PR comment print its rows with no host before the path and
   `host not established: …` in the reason, and its coverage line reads
   `(host not established)`. `audit --host` names the manifests beside it in a
   non-blocking coverage issue. A blocking limit on such a file is published
   under `unknown` too: the inventory is incomplete as before, and no host's
   coverage is marked partial for it.
5. Any other nested `.mcp.json` stays under Claude Code, as the nested copy
   kept under review described above.

Rules 1 to 3 add up: a file a Claude Code plugin and a Codex plugin both
select gives one row per host. Every declaration fact is kept whatever the
host: the server, its command name or redacted URL, its package, the
launch-source note and the `⚠`. A selection is what the repository declares,
never that a plugin is installed or that a host loaded the file; nothing is
fetched, a Codex manifest is the only manifest read for this, and a manifest of
any other format is only noticed by its path. A manifest reference is matched
to a file case-insensitively. A plugin manifest's `mcpServers` that names only
`.mcp.json` files this entry read is no longer named as unread (below), since
it decided their host. `check` routes every `.mcp.json` as before, the root
one through its MCP rule and a nested one as a protected surface, and names in
`affected_hosts` and `host_coverage` the hosts the inventory published it
under on either compared side; one whose host is not established names none.
`detect`'s host-boundary candidates are still listed from file names alone.

An added or changed server launched by a known package runner carries the
[launch-source note](engineering/mcp-launch-source-notes.md) (#825). For
`npx` given a package name with no version specifier, such as
`npx -y @webiny/stdlib serve`, the note states the declaration fact and what
it leaves open apart (#933): `package spec has no exact version; launch
resolution not established: npx may resolve a local project dependency or
fall back to the registry/cache`. npm documents that such a name "will be
matched with whatever version exists in the local project", and is installed
into the npm cache only when the project does not depend on it
([npm exec](https://docs.npmjs.com/cli/v11/commands/npm-exec#description)). No
`package.json`, lockfile, `node_modules` or cache is read to decide which
applies, and the row's direction, `expands` and severity do not move.

<a id="mcp-env-var-names"></a>

An MCP server that passes environment variables through by name declares them
in an `env_vars` list, apart from the `env` map whose keys `env_keys`
publishes. A change confined to that list used to read as `no difference in
the command name …, launch arguments, env key names or header key names; the
change is in a detail this output does not show, such as the command's path or
another setting` (openai/codex-security#1281 added
`CODEX_SECURITY_PLUGIN_ROOT` to it, #795). The grant now publishes
`env_var_names` (host-grants `0.9`), and the row names the names the list
gained and lost, `codex-security: env_vars names +CODEX_SECURITY_PLUGIN_ROOT`,
beside `env keys` and `header keys`: `env keys +API_BASE -DEBUG; env_vars names
+X -Y`. The label is the key the list is declared under, so the row claims no
more for a name than that it is listed there: it does not say a variable is
set, available to the server or read by it, or that either host honours the
field. An entry is published only when it is a plain name,
`[A-Za-z_][A-Za-z0-9_]{0,79}`, that neither the redaction `config_sha256`'s
input applies nor the label redaction rewrites; a `NAME=value` entry, an
object, a token-shaped string and the entry after a credential word such as
`api_key` are not published, and a change confined to them still reads as a
detail this output does not show. The list is digested in order, so the same
names in another order are a row, and it reads `env_vars names in a different
order`. No value is ever published: `env` and `headers` values are redacted
whole in the digest's input, so rotating one is no row, and this entry adds no
per-key value digest. Other fields a host may honour, such as `cwd`, a bearer
token's variable name or a header taken from an environment variable, are not
published. `env_var_names` is display-only: out of grant equality, the
inventory digests and saved baselines, so no row, direction, `expands`,
severity or `check` decision moves.

The boundary is intentionally fail-closed above the adapters' specialized
semantics. Most instruction, policy, skill, and workflow edits therefore route
to human review unless a dedicated rule can prove the change safe. This can be
noisier than the former Codex-only evaluator; it prevents an unclassified
cross-host trust-root edit from being reported as complete.

### Known unread surfaces

These change what runs, or what it can reach, with a host's authority, but no
adapter reads them. Editing any of them produces no row and no coverage limit, and
a file among them that no adapter reads is not listed under `What this run
established` either, which names only sources an inventory observed (#812) and
the changed inputs the candidate rules at the end of this section name (#821):

- **A composite action a workflow invokes** (`uses: ./.github/actions/<name>`).
  It runs inside the calling job, with that job's `permissions` and secrets, so
  adding a `run:` step to `.github/actions/<name>/action.yml` adds a command
  holding the caller's scopes. Only the workflow file is read (#701).
- **A reusable workflow in another repository**
  (`uses: owner/repo/.github/workflows/<file>@ref`). It is never fetched, so
  its jobs, steps and own `permissions` are not read: the calling job's
  ceiling is counted as reaching its jobs, and the row says that is not
  established ([below](#workflow-token-scopes), #921). A same-repository
  reusable workflow is read.
- **A script outside the supported hook reference shapes** (for example a
  relative `.claude/hooks/session-start`, a wrapper's argument, or a dynamic
  shell expression). A filename alone establishes neither selection nor the
  host's working directory. Selected literal references in the
  [bounded script comparison](#hook-script-dependencies) below are read;
  the remaining scripts are still unread, and a selected hook whose script is
  not resolved is named as a `script_not_resolved` coverage item (#702).
- **The path of a remote MCP server's URL.** The host and query are compared
  and the path is not, because a webhook-style path can itself be the secret.
  Changing `/read` to `/admin` on the same host produces no row (#772).
- **Hooks in subagent frontmatter** (`.claude/agents/*.md`). Claude Code runs
  them while that subagent runs; no adapter reads the file. A skill's `hooks`
  frontmatter is type-checked with the skill's instructions, never read as a
  hook grant, so its events get no hook row (#714).
- **Agent launch arguments in a repository script.** A script can start a
  coding agent non-interactively with pre-approved tools, for example a Python
  `subprocess` list running `claude -p --permission-mode acceptEdits
  --allowedTools "Bash(*)"`. No adapter reads a script's launch arguments as
  arguments, so adding, widening or removing those flags is never reported as
  a change in what the agent may do, whether a skill, a workflow step or a
  person runs the script. An edit to such a script gives no row and names no
  limit, unless the script is a selected hook's executable: then the
  [bounded script comparison](#hook-script-dependencies) reports that its bytes
  changed, with authority direction unknown (#702). This stays excluded by
  decision (#828, 2026-10-06): in a 23-PR sample, the repositories behind 7
  already held launchers with pre-approved or skipped permissions, mostly in
  test or evaluation harnesses meant to run sandboxed, that an unscoped script
  reader would flag, and whether a launch runs against untrusted settings
  needs dataflow analysis that is not bounded. It is revisited only if #830's
  targeted stratum shows this class matters.
- **An agent launched any way the workflow reader below does not read**
  (#823): an action outside its table, even one that takes `claude_args`; a
  composite action (#701); a script the step runs; a `run:` that is not one
  line of plain words running `claude -p` or `codex exec` under `bash` or `sh`
  (more than one line or command, quoting, an expansion, a redirection, a
  comment, a here-doc, `npx`, `timeout`, `sudo`, `bash -c`, `codex` with an
  option before `exec`); an agent CLI reached through a variable or a
  function; and a step's `env:` and `if:`.
  A `run:` among these that mentions `claude` or `codex` as a word of its own
  is named as a non-blocking limit (below); editing, adding or removing it
  gives no row. The rest give no row and name no limit. A launch this audit
  read that becomes one of these is a row saying the step no longer declares
  an agent launch this audit reads, and that it may still start one this way;
  it never says the step no longer starts an agent. The one exception is a
  rule that moved between jobs (below): when another job adds the same launch
  while this job keeps no named unread step of that agent and no launch of it
  whose input the rule is read from this audit did not read, and no job but
  the one adding it holds more of them than it did, the row says the launch
  moved there, as a step reference moved between jobs does, so a launch that
  became a script or an action outside the table in the same change reads as
  moved; while the job keeps such a step, or any job but the receiving one
  gains one, it never does.
- **Claude Code settings keys no reader compares** (#1027): `forceLoginMethod`,
  `forceLoginOrgUUID`, `disabledMcpjsonServers`, `model` and every other
  top-level key no grant reader models, a `permissions` key beside the rules
  and modelled settings, and an `env` entry other than the
  [endpoint, trust and loader names](#claude-code-commands-and-env). Unlike
  the surfaces above, they are named: a change to one gives no row, but its
  coverage item names the key and the headline reads `Changed, not compared`.
  Beside a row from the same file, the file's coverage line names it after
  the row count (#1153).
  A change only to such an `env` entry's value is redacted, so it is named as
  a changed file with no key. One shaped as a command Claude Code runs is a
  blocking limit instead.

Review changes to those files and fields as you would a change to the workflow,
hook or server entry that holds them.

A workflow step's remote action reference is read (#771). Each step's
`uses: owner/repo[/path]@ref` or `uses: docker://…` is listed on the workflow
grant with its job and step: the step's `id`, else its `name`, else
`steps[N]`. Adding, removing or changing one, such as moving
`actions/checkout` from a pinned SHA to `@main`, is a `changed` row that names
`job/step` on both sides. The reference is compared as text and never fetched,
so the row says different code runs with that job's token. It does not say a
scope was added, and it never marks the row as widening. Reordering or renaming
steps that declare the same references is quiet. A local `./…` reference is
not part of this read and stays unread (#701). An expression, a string in
neither form, or a non-string value is listed as `unresolved` with its reason:
its text is compared, and what it evaluates to is not. A `steps` value that is
not a list of mappings is listed as `unresolved` as well, and none of its text
is published. A reference containing credential-shaped text — a token such as
`ghp_…` or `AKIA…`, a credential assignment, or registry userinfo such as
`docker://user:password@…`, whose password may itself hold `/`, `:` or `@` —
is published redacted and cannot be compared, so it
makes GitHub coverage partial and a comparison of that changed workflow refuses.

A named secret passed to a reusable workflow is read (#693). For a job that
calls a reusable workflow, each `secrets:` entry whose whole value is
`${{ secrets.NAME }}` is listed on the workflow grant as the called workflow's
secret input and the source name `NAME`; the secret's value is never read.
`${{ github.token }}` is read as the same source as
`${{ secrets.GITHUB_TOKEN }}`, because GitHub documents the two as functionally
equivalent, so moving between the spellings is quiet. Source names are compared
case-insensitively, as GitHub references them; the callee's secret id is
compared as written, because GitHub does not document it as case-insensitive,
so a case-only edit there reads as a removal plus an addition.
Adding or removing a destination, or pointing one at a different source name
(`STAGING_TOKEN` to `PRODUCTION_TOKEN`), is a `changed` row that names
`job/destination`. A name does not establish the secret's privilege, whether
the caller has it, or what the called workflow does with it, so the read
never marks the row as widening; `secrets: inherit` keeps its own widening
row. Reordering the entries or re-spacing or re-quoting the expression is
quiet. Any other value — a literal, another expression such as
`${{ secrets['NAME'] }}`, `${{ inputs.x }}` or `${{ SECRETS.X }}`, a
non-string, or a `secrets:` that is neither `inherit` nor a mapping — publishes
nothing of its value. That entry is a named, non-blocking limit that says which
`job/destination` it is, carried by the host inventory and printed under
`audit --host` → Coverage issues; `diff`, `verify` and `check` carry no limit
for it, exactly as on `1.0.0`. GitHub coverage stays complete, so `check`,
baselines and every other row on the file are unaffected, and adding, removing or
re-forming such an entry is still a row. Only an edit between two values of the
same unreadable form is not reported. A destination or source name, or a job's
reusable `uses:` target, containing credential-shaped text is published
redacted and refuses the same way a step reference does, so two values that
redact alike never compare as unchanged.

<a id="workflow-token-scopes"></a>

A workflow row states three facts apart (#920, #921, #924): the event context,
each job's token scopes, and a calling job's ceiling.

- **The event context.** `pull_request_target` is privileged: the row says
  `uses the privileged pull_request_target event context`, the grant is rated
  `critical`, and a workflow gaining the trigger is a widening
  (`workflow_pull_request_target_<added|changed>`). It is not a token scope.
  GitHub computes a job's `GITHUB_TOKEN` from the repository default, then the
  workflow's `permissions`, then the job's, and a declaration that names any
  scope sets every scope it leaves out to `none`
  ([workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions)).
  So a workflow whose jobs all declare read-only scopes reads `access: read`
  under any trigger, and its row says `every job declares read-only or no token
  permissions`, never that it grants write. A job that declares nothing runs
  under `pull_request_target` with the token GitHub documents as read/write
  "even when it is triggered from a public fork", so it reads `access: write`,
  says so, and gaining the trigger then also widens the token
  (`workflow_write_<added|changed>`), as a write scope does.
- **A calling job's ceiling.** A job that calls a reusable workflow runs no
  step itself. Its `permissions` are a ceiling, printed `job: ceiling scope:
  level`: GitHub passes the token to the called workflow, which "can be only
  downgraded (not elevated)"
  ([reusing workflow configurations](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations)).
  For a call whose ceiling holds a `write` scope and whose target is a
  workflow in the same repository (`./.github/workflows/<file>` or
  `$/.github/workflows/<file>`, both read from the caller's own commit), that
  workflow's declared `permissions` are read on the same side of the
  comparison, through its own same-repository calls, up to GitHub's ten
  levels of workflows and a bound of 4,096 called workflows per inventory.
  The call publishes `callee_permissions` and, when it was read,
  `callee_write_scopes`, the ceiling's write scopes some called job may hold;
  the row prints them beside the call (`(called jobs hold no write scope)`,
  `(called jobs may hold contents: write)`). A called job that declares no
  permissions keeps the whole ceiling. A scope no called job keeps is not a
  write the caller grants, so raising a ceiling that the called workflow
  withholds is a `changed` row that says so, and removing the called
  workflow's restriction widens the unchanged caller too. A call this audit
  does not follow — a workflow in another repository, which is never fetched,
  or a same-repository one that is not among the files read on that side (a
  provided diff reads only changed files), carries a blocking limit, calls back
  into its own chain or is past the bound (`callee_permissions` `not_read`,
  `limited`, `cycle`, `too_deep`) — keeps the whole ceiling, and its row says
  that whether its jobs hold the scopes is not established. That is the
  direction the engine assumes, so a raised ceiling on such a call is still a
  widening. Ordinary jobs keep the inheritance described above, and named
  secret forwarding is unchanged.
- **The called reference.** `secrets: inherit` passes every caller secret to
  the called workflow, so a new inheriting job, a different called workflow, or
  `secrets: inherit` added to a call is a widening
  (`workflow_secrets_inherited_<added|changed>`). Re-pinning an inheriting
  call to another reference of the same workflow (`…/cla.yml@main` →
  `…/cla.yml@<sha>`) is not: it is a `changed` row that says `the called code
  reference changed` and names both references. References are compared as
  text, so the row asserts neither what either reference runs nor that they
  run the same code.

`check`'s workflow rules read declarations and are unchanged: a declared scope
rising to `write`, including a calling job's ceiling, still requires review
(`SHIP-HOST-BOUNDARY-WORKFLOW-PERMISSIONS-EXPANDED`), and so does a gained
`pull_request_target` trigger, whatever the scopes. The rows beside them say
what the declaration reaches.

How a coding agent is launched inside a job is read (#823). Every value is
compared as the text it declares, less what the host readers withhold (below);
no action is fetched, no command is run and no expression is evaluated. Shell
is not parsed: a value is read only in a form every parser involved reads the
same way, a plain list of words, and every other form is named as a limit and
never guessed at. Four things are listed on the workflow grant, each naming its
`job/step` (the step's `id`, else its `name`, else `steps[N]`):

- **A documented agent action** — a step whose `uses:` is one of these
  `owner/repo` references, at any ref and in any letter case — with the inputs
  it declares from this table. Other inputs, such as `prompt` or an API key,
  are not listed.

  | Action | Inputs compared as text | Documented widening |
  |---|---|---|
  | `anthropics/claude-code-action` | `additional_permissions`, `allowed_bots`, `allowed_non_write_users`, `claude_args`, `plugin_marketplaces`, `plugins`, `settings`, and the earlier `allowed_tools`, `disallowed_tools`, `mcp_config` | a plain `claude_args` gains `--dangerously-skip-permissions` or `--permission-mode bypassPermissions` (the last `--permission-mode` counting); `settings`, written as JSON, gains `defaultMode: bypassPermissions` (under `permissions`, else at the top, as the settings reader reads `.claude/settings.json`); `allowed_bots` (any bot) or `allowed_non_write_users` (any user) gains a `*` entry |
  | `anthropics/claude-code-base-action`, also published as `anthropics/claude-code-action/base-action` | `claude_args`, `plugin_marketplaces`, `plugins`, `settings`, `allowed_tools`, `disallowed_tools`, `mcp_config` | `claude_args` and `settings` as above |
  | `openai/codex-action` | `allow-bot-users`, `allow-bots`, `allow-users`, `codex-args`, `permission-profile`, `safety-strategy`, `sandbox` | `sandbox` becomes `danger-full-access`; `permission-profile` becomes `:danger-full-access`, Codex's reserved name for its built-in full-access profile; `safety-strategy` becomes `unsafe`; a plain `codex-args` gains `--dangerously-bypass-approvals-and-sandbox` (`--yolo`) or `--sandbox danger-full-access` (`-s`, attached or not); `allow-users` gains a `*` entry. A sandbox `--config` override in `codex-args` meets none: after `codex-args` the action appends its own `--sandbox`, or its own `default_permissions` override for a `permission-profile`, which takes precedence |

  `claude_args` and `codex-args` are read only when they are a **plain list
  of words**: words made of letters, digits and `_ . / : = , % + - ( )`,
  separated by blanks or newlines, with no `--settings` or `--mcp-config` flag
  in any spelling. The Claude actions (`base-action/src/parse-sdk-options.ts`,
  shell-quote with `()|&;<>` made literal) and `openai/codex-action`
  (string-argv) both split such text at its blanks and nowhere else, so it is
  published as those words, one space apart — `claude_args: |` on several
  lines reads as it would on one, and reformatting it is quiet — and, as the
  Claude actions read it, a word starting with `--` is always a flag, never
  another flag's value. Any other
  value — holding a quote, a `${{ }}` expression, `$`, a backtick, a
  backslash, a `#` comment, `;`, `&`, `|`, `<`, `>`, a glob, JSON, a
  `--settings` or `--mcp-config` flag, or any other character — is **not
  read** (`unresolved_reason: unread_arguments`): none of its text is
  published, its `value` is `<withheld:…>`, a short digest, so an edit to it
  is a `changed` row whose cell shows the digest, no documented widening rule
  is read from it, and it is a non-blocking limit (below). So the
  reproduction's `--allowedTools "Read"` →
  `--permission-mode bypassPermissions --allowedTools "Bash(*)"` is a
  `changed` row saying the input is not read, while the same change written
  `--allowedTools Read` → `--permission-mode bypassPermissions --allowedTools Bash`
  is `widened`.

- **An agent CLI launched by a `run:`** — only when the whole `run:` is **one
  line of plain words**: letters, digits and `_ . / : = , % + -`, separated by
  spaces or tabs, so it holds no quote, `$`, backtick, backslash, `#`, `;`,
  `&`, `|`, `<`, `>`, parenthesis, brace, glob, `~`, `!`, `@` or second line,
  and every POSIX shell runs it as exactly those words. It must run under
  `bash`, `sh` or no declared `shell:` (the step's, else its job's or its
  workflow's `defaults.run.shell`); a template is read only as `bash` or `sh`
  running the script alone — option words it still runs the script under
  (`set` flags, `-l`, `-i`, `-r`, `-o`/`-O` with an option name other than
  `noexec`, `--noprofile`, `--norc`, `--posix`, `--login`, `--restricted`,
  `--noediting`, `--verbose`), then `{0}` last, as in
  `bash --noprofile --norc -eo pipefail {0}` — so one such as
  `bash -c '…' {0}`, which may run a command of its own, or one with `-s`,
  `-n` or `--rcfile`, is not. After any `NAME=value` assignments, which
  are skipped and never published, the program's file name must be `claude`
  with `-p`/`--print` among its arguments, or `codex` followed by `exec`
  (`codex e`): `claude -p …`, `./node_modules/.bin/claude -p …` and
  `CI=1 codex exec …` are read. Its documented permission flags are listed
  under their primary spelling, and every other word — the prompt, `--model`,
  an undocumented flag — is not compared. For `claude`: `--permission-mode`,
  `--dangerously-skip-permissions`, `--allow-dangerously-skip-permissions`,
  `--allowedTools`/`--allowed-tools`, `--disallowedTools`/`--disallowed-tools`,
  `--add-dir` and `--permission-prompt-tool`; gaining
  `--dangerously-skip-permissions` or `--permission-mode bypassPermissions`
  (one rule, so moving between the spellings is not a widening; of a repeated
  `--permission-mode`, the last counts, as the CLI keeps it) widens, and a
  `--settings` or `--mcp-config` flag makes the step unread. For `codex exec`:
  `--sandbox`/`-s`, `--dangerously-bypass-approvals-and-sandbox`/`--yolo`,
  `--approve-for-me`/`--not-so-yolo`, `--dangerously-bypass-hook-trust`,
  `--add-dir`, `--config`/`-c` and `--profile`/`-p`, a short flag's value
  read attached as clap reads it (`-sdanger-full-access`, `-s=…`,
  `-c<override>`, `-c=<override>`); gaining
  `--dangerously-bypass-approvals-and-sandbox` or the full-access sandbox
  widens. The full-access sandbox is `--sandbox danger-full-access` or, when
  the command passes no `--sandbox`, which takes precedence, a `--config`
  override in any of its four spellings that sets `sandbox_mode` to
  `danger-full-access` (the setting `--sandbox` sets) or `default_permissions`
  to `:danger-full-access` (the built-in full-access profile, which the
  action's `permission-profile` input passes the CLI the same way). The last
  override of a key counts, and a `default_permissions` override outranks a
  `sandbox_mode` one. A key under another table, such as
  `profiles.<name>.sandbox_mode`, and a `--profile`, which names a
  configuration this audit does not read, meet none. A flag the CLI reads as
  variadic (`--allowedTools`, `--add-dir`, …) takes every following word up
  to the next word starting with `-`, as the CLI reads it, so a prompt
  written after it is compared as one of its values; the row shows it.

- **An unread agent step** — any other `run:` that mentions `claude` or
  `codex` as a word of its own: more than one line or command, quoting, an
  expansion or a `${{ }}` expression, a redirection or a here-doc, a comment,
  a line continuation, another program such as `npx`, `timeout`, `sudo` or
  `echo`, a subcommand that is not a headless launch (`claude mcp add`,
  `codex login`), `codex` with an option before `exec`, a script named after
  an agent, or a declared `shell:` other than `bash` or `sh` running the
  script alone. It is listed in
  `unread_agent_runs` once for each agent CLI it mentions, with no other
  field, and is a non-blocking limit (below). Nothing more: none of its text
  is published, it is never compared, so adding, removing or editing it gives
  no row, and it never says that the step starts, or does not start, an agent.
  `npm ci && claude -p --dangerously-skip-permissions "Review"`, a
  `# Don't run this on forks` comment above a launch, a PR comment drafted in
  a here-doc that mentions `claude -p` and `gh pr comment --body "$(claude -p …)"`
  are all unread steps.

- **Each `actions/checkout` step's `with.ref`**, or the default when it
  declares none or an empty one. Adding `ref:
  ${{ github.event.pull_request.head.sha }}` is a `changed` row naming the
  step on both sides.

Each job's multiset of launches and of checkout refs is compared, so renaming
or reordering steps is quiet. An added, removed or changed launch or ref is a
`changed` row on the workflow naming `job/step` and the value on each side.
Direction is claimed only by the documented rules above. The rules each launch
meets are decided when the workflow is read, from the declared text before
anything is withheld for publication, and published on the launch as
`widening_rules` (each rule and the setting it was read from), so redaction
never hides one.

Only text this audit reads exactly meets a rule. GitHub substitutes a `${{ }}`
expression into an input before the action reads it, and the substituted text
may be anything, so an argument input holding one is not read at all; a user
gate's entries that hold no expression are read, since the substituted text
may add entries but cannot remove a literal one, so `"${{ vars.USERS }}, *"`
opens the gate; and a `sandbox`, `permission-profile`, `safety-strategy` or
`settings` value holding one meets none. Such a setting is published with
`holds_expression: true`, and a row that changes it says the text the
expression reaches is not read for a rule, rather than that none was gained.

When a job's launches gain a rule, the workflow earns
`workflow_agent_widened_<added|changed>`, the row is `widened` and its `why`
names the rule and step. Three gains are named in the `why` and not claimed:

- where, in the same job, a step that may launch that agent in a form this
  audit does not read (an unread agent step, or an action whose `with:` is
  not a mapping) is gone and a launch this audit reads is added, because the
  added launch may be that step rewritten, which may already have met the
  rule — so rewriting `npm ci && claude -p --dangerously-skip-permissions "Review"`
  as two plain steps is not a widening. An unread step that remains takes no
  gain from another launch: beside it, a new plain
  `claude -p --dangerously-skip-permissions Review` step is a widening;
- where the job's launch of that agent held, before, text this audit did not
  read for the rule in an input the rule is read from (`claude_args` or
  `settings` for bypassed permission checks, `sandbox`, `permission-profile`
  or `codex-args` for a full-access sandbox, the gate for a `*` entry): a
  `${{ }}` expression, or an argument input that was not a plain list of
  words, because it may already have met it — so unquoting
  `--dangerously-skip-permissions --append-system-prompt "Review"` is not a
  widening;
- where the rule moved between jobs: another job met it before and the launch
  that met it left that job — the job no longer exists, as when it is renamed,
  or the same launch now runs in this job while each launch of that agent this
  job had still runs here or in that job, as when an agent step moves or two
  jobs swap launches — as a step reference moved between jobs adds no scope.
  A second job gaining a rule a first job keeps, or a different launch
  gaining it while the first job still exists, is claimed: that job may still
  run its launch in a form this audit does not read (`npx`, quoting), so a
  launch that only becomes a named unread step has not left it, and a launch
  edited in place into the one that job had gains the rule. A launch has not
  left a job that still has any named unread step of that agent — wherever it
  stands and whether or not it was there before, because an unread step
  carries no text that tells which launch it is — or a launch of it holding
  an expression or an unread argument input the rule is read from. So quoting
  the prompt of `claude -p --dangerously-skip-permissions Review` in one job,
  or merging that job's `npm i -g @anthropic-ai/claude-code` step into it,
  while another job adds that plain step is a widening, and so is moving that
  step to another job while the job it left keeps a `claude mcp add` step.
  Nor has it left while any job but the one gaining the rule has more such
  steps and launches of that agent than it had before — a job new at the
  head holding any — because the launch may be one of them, and the job it
  left may be that job under a new name. So renaming the job while quoting
  that launch or running it through `npx`, or removing the job while another
  job gains it quoted, as a third job adds the plain step, is a widening;
  renaming a job with the install step it keeps beside the launch, or beside
  another job that keeps its unread step, is a move. Two jobs renamed at
  once, one of them holding an unread step, cannot be told apart from those,
  so they claim the gain, in the safe direction.

Any other edit — `--allowedTools Read` to `--allowedTools Bash`,
`acceptEdits`, a new plugin, an argument input this audit does not read, a
head-ref checkout — is `changed`; rating a tool rule's reach is a job for
issue #824. `access` and `risk` still describe the token and triggers alone.

A workflow row whose workflow runs an agent ends its `why` with the job facts
beside each agent step, whatever else the row is about: an untrusted-input
trigger (`issue_comment`, `issues`, `pull_request_target`, `workflow_run`), the
job's write scopes, the secrets the job references (`${{ secrets.NAME }}` in the
job, or in the workflow's `env`), and a checkout in the job of pull request
code (`github.event.pull_request.head.sha`, `.head.ref` or `.merge_commit_sha`,
`github.head_ref`, `github.event.workflow_run.head_sha` or `.head_branch`, or
`refs/pull/<n>/head` and `/merge`). It is a note, not a verdict: it moves no
direction, and `if:` conditions and the default checkout of a `pull_request`
event are not read into it. An unread agent step is not an agent step here. A
removed workflow gets no note.

A structured input publishes its shape and none of its free text, so a setting
never publishes what `.claude/settings.json` and `.mcp.json` would withhold
(#823 review). A JSON object — a `settings` or `mcp_config` value — publishes,
in canonical JSON:

- its key names, numbers, booleans and `null`, so reordering keys compares
  as unchanged and adding a key is a change;
- `<redacted>` for `env` and `headers` values (and codex's `http_headers` and
  `env_http_headers`), secret-named values except the top-level
  `apiKeyHelper` command in `settings`, and the
  word after a secret-named argument such as `--token`, as the host readers
  redact them, so rotating one compares as unchanged;
- each other string as `<withheld:…>`, a short digest of what the host
  readers digest for it: the sanitized text, and a URL's query. Editing it is
  a `changed` row, and none of its text is published. So an MCP server's
  `args` — an `mcp-remote --header "Authorization: Bearer …"` included — and a
  hook's command, matcher and type publish only digests. A top-level
  `settings.apiKeyHelper` command uses the same digest projection, with
  credential-shaped arguments redacted before hashing. Saved baselines
  that redacted the entire helper need to be regenerated before comparing
  workflow drift;
- except the strings a host reader publishes: a `permissions.allow`, `ask` or
  `deny` rule, and the value of a documented Claude Code setting
  (`defaultMode`, the switches in [the ratings table](#claude-code-setting-ratings),
  `enabledMcpjsonServers` entries), as the settings reader publishes them; and,
  under `mcpServers` (or `mcp_servers`), a server's command name and its URL's
  scheme and host, as the MCP reader publishes them. Each is followed by the
  digest when it drops something the digest reads: `"command":"npx <withheld:…>"`
  for `npx -y some-server`, a URL's digest for its query. A URL's path is
  neither published nor compared, as an MCP server's is not (#723).

A `settings` or `mcp_config` value that is not a JSON object is published as
written only when it is a plain file path: path characters, and any `${{ }}`
expression in it a plain context reference. Any other value, such as a comment
line before the JSON, publishes only `<withheld:…>`, a digest, so an edit to it
is still a `changed` row and none of its text is published.

JSON passed through `claude_args`, `codex-args` or a `run:` is never read, so
it is never published: the argument input or step is not read at all. A codex
`--config` override in a plain list of words — `-c key=value`,
`--config=key=value`, `-ckey=value` or `-c=key=value` — publishes its key;
its value is `<redacted>` under `env`, `headers` or a secret-named key, so
rotating it is quiet, published as written for `sandbox_mode`,
`default_permissions`, `approval_policy` and `model`, and `<withheld:…>`, a
digest, under any other key, such as an MCP server's `command` or `url` or a
`shell_environment_policy` value. The word after a secret-named word such
as `--token` or `password` is `<redacted>`, as the host readers redact it
among an MCP server's arguments, and the value is then credential-shaped
(below). Other argument text — a prompt word, a
flag's value — is published as written through the label redaction below,
except that a URL in it publishes its scheme, host and port, with
`<redacted-path>` for any path, as an MCP server's URL does (#723); the rest
of the setting is compared, so a change only to such a URL's path — which
repository a `plugin_marketplaces` URL names, for one — is not reported, and
a zero-row result says redacted values are not compared. A `${{ }}`
expression is one word while this is decided, so one inside a URL's userinfo
is withheld with it.

Any other text the #802 label redaction rewrites is credential-shaped: a token
shape, a credential assignment such as `token=…`, a bearer or header value, a
URL's userinfo — and ordinary prose too, such as "never print bearer tokens" in
a system prompt. In a setting, the value is published redacted with
`unresolved_reason: redacted` and compared as published, beside the rules read
from its declared text, so a permission change or a rule gained beside it is
still a row; only an edit inside what is redacted that gains no rule is not
reported, and that is named as a non-blocking limit below. A checkout ref names
the code a job runs, as a step reference does, so a redacted ref refuses the
same way a step reference does (#767), because two refs that redact alike
cannot be compared apart: GitHub coverage is `partial`, a changed workflow's
comparison is refused, and an unchanged one is named in `unchanged_limits`.

An unread agent step; an argument input that is not a plain list of words
(`unread_arguments`); an action whose `with:` is not a mapping; a setting that
is not a string (`not_a_string`), that holds text starting like JSON that does
not parse (`unparsed_json`, whose values cannot be told from its keys), or
that is published redacted (`redacted`); and a checkout ref that is not a
string or whose `with:` is not a mapping record a **non-blocking**
`unsupported` coverage issue naming the `job/step`, printed under
`audit --host` → Coverage issues; none but a redacted setting publishes any of
the value's text. GitHub coverage stays complete, so `check`, baselines and
every other row are unaffected. An unread agent step is never compared, so
adding, removing or editing it gives no row; for the others, adding, removing
or re-forming the entry, or its gaining a documented rule, is still a row, and
only an edit inside it that gains no rule is not reported (an unread argument
input's edit is a `changed` row by its digest). `diff`, `verify` and `check`
carry no limit for any of them, as for an unread secret value (#693): a
`diff` of a change that only adds an unread agent step says
`No static host-grant changes detected`, and `audit --host` is where the step
is named. The workflow's coverage line says so: `… compared; changed, but no
grant this entry compares changed, so no row (text this entry does not read,
such as a step's env or an unread agent step, is not compared; audit --host
names each unread agent step)`, where another file's line names redacted
values, such as env values this entry does not model (#1027).

A workflow's labels are published redacted (#802). A job id, a step's `id` or
`name`, a trigger and a permission scope name go through the same redaction as
step text, and any userinfo after `scheme://` inside one is replaced, so a
job id shaped like `ghp_…` reads `[REDACTED:github_token]` and a step named
`Pull docker://ci:<password>@gcr.io/proj/img` reads
`Pull docker://<redacted>@gcr.io/proj/img`. Each label is computed once, where
the workflow grant is built, and used by every field and row that names it,
and `config_sha256` is computed over it. `check`'s workflow evidence is
derived from the raw declarations, which it still compares, and redacts
`evidence.job` and `evidence.scope` by the same rule. Ordinary names such as
`build`, `deploy-prod`, `secret-scan` or `token-refresh` are unchanged. A name
that only looks like a token, such as `sk-integration-tests-matrix`, is
redacted too, and so is userinfo that holds no credential, such as `git@` in
an `ssh://` URL. A single redacted label still compares and refuses nothing.
A token joined to a name by `_`, a letter or a digit is not recognised by the
redactor's word-boundary patterns, so `deploy_ghp_…` is published as written;
this predates #802.

Two distinct job ids or triggers in one workflow, or two scope names in one
`permissions` mapping that a job's permissions are read from, that publish
alike would compare as one, so they refuse the same way a redacted step
reference does, with a coverage issue that says to rename or remove one. That
limit lasts as long as the workflow holds both names, whether or not a pull
request changes it: `check` refuses on every run, because its boundary result
cannot carry a limit; `audit --host --save-baseline` exits `2`; and drift is
incomparable. Only `diff` and `verify` compare past an unchanged workflow and
name it in `unchanged_limits`. Two ordinary ids such as `sk-integration-tests-matrix` and
`sk-integration-tests-linux-arm` collide this way. Renaming one of them clears
it once the rename is on the base branch; the pull request that renames it
still refuses against its base.

Renaming a lone redacted label to another that redacts alike (`ghp_A…` →
`ghp_B…`) is not a row in `diff`, `check` or `verify`. The workflow file's
artifact `redacted_sha256` is still a digest of the whole parsed file, as on
`1.0.0`, so drift reports that rename, or an edit to only the password in a
step name, once as an artifact change with no grant change, and
`--fail-on-drift` exits `20`. `check` pairs jobs by their raw ids, so a
renamed job is compared with the top-level `permissions` rather than its own
earlier declaration: a `write-all` it declares blocks, and a scope it declares
`write` above a top-level `read` requires review as an expansion, with no row
beside either. A step label is read for userinfo only in a token holding
`scheme://`, so a scheme-less `user:password@host` in a step name is not read
as userinfo.

A hook row names what changed in the hook, and an MCP row a change to the
server's launch arguments (#819), without publishing any command or argument
text. A hook grant publishes each handler under its event: the group's
`matcher`, through the published-label redaction (a matcher longer than 1,024
characters, as `config_sha256`'s input holds it, is `<not-shown>`); its command as the name of its executable — the
last path segment of its first word, only when that is a plain token and the
word is no URL, otherwise `<not-shown>` — and a SHA-256 digest of the whole
command; and its `timeout`. So a matcher, command or timeout edit reads
`PostToolUse: matcher Edit → Edit|Write|Bash`,
`PostToolUse: command changed (lint.sh sha256:… → curl sha256:…)` or
`PostToolUse: timeout 10 → 600` rather than `PostToolUse → PostToolUse`. An
MCP server grant publishes, from its arguments, only a package specification
of a strict shape (npm `name@version`, PyPI `name==version`, an OCI image with
a tag or digest) and a digest of the rest, so a version pin moving to
`@latest` reads `package example-mcp-server@1.2.3 → example-mcp-server@latest`
and any other argument edit `launch arguments changed` with both digests. The
detail is a display of the declaration, never an input to the comparison: the
command is not run, and
the digests are of the configuration as `config_sha256`'s input holds it. A
value that input already redacts, such as the value after `--token`,
`--api-key` or `--password`, a `--password=…` value, an `X-Api-Key:` header
value or a URL's path, moves no digest, so a change confined to it is no row,
as before. A saved baseline holds none of
this detail, so nothing read from a user, managed or git-ignored settings file
reaches the committed file. A hook declaration outside the documented shape
publishes no handlers, and its row says the matcher, command and timeout are
not shown; when only one side is outside it, the row names that side and lists
the other side's handlers.

<a id="hook-args-and-settings"></a>

A handler's exec-form `args` and its documented boolean and enumerated settings
are published too (host-grants `0.9`, #972, #971), so an edit confined to them
is named instead of read as a detail the output does not show. A command
hook's `args` is the argument vector its `command` is spawned with, without a
shell, and `async`, `asyncRewake` and `shell` are command-hook fields; `type`
and `once` are common to every handler
([command hook fields](https://code.claude.com/docs/en/hooks#command-hook-fields),
[common fields](https://code.claude.com/docs/en/hooks#common-fields)). `args`
is published as an MCP server's arguments are: `script`, the first argument
shaped as a relative script path — segments of letters, digits, `.`, `_` and
`-`, optionally led by `./`, `${CLAUDE_PROJECT_DIR}/` or
`${CLAUDE_PLUGIN_ROOT}/`, ending in a script extension such as `.py`, `.sh`,
`.js`, `.mjs` or `.ts`, at most 200 characters — when no redaction rule
rewrites it, alone or read after the three arguments before it (so `Bearer`,
`Authorization:` or `--token` just before it withholds it), and `sha256`, a digest of the
arguments as `config_sha256`'s input holds them with the script's place
marked. No other argument text, no absolute path and no URL is published. So
`command: python3, args: ["guard-readonly.py"]` → `["guard-write.py"]` reads
`PreToolUse: args script guard-readonly.py → guard-write.py`, an edit to the
other arguments `args changed (sha256:… → sha256:…)`, and a handler that gains
`args` `args (none) → guard.py sha256:…`. Reordering the arguments is a change,
since their order is the vector's; writing the same handler with its keys in
another order is not. `type`, `async`, `asyncRewake`, `shell` and `once` are
published only when declared, as a timeout is: a boolean or number as
declared, a plain-token string quoted, anything else `<not-shown>`. So
`"async": true` → `"asyncRewake": true` reads `PostToolUse: async true →
(none); asyncRewake (none) → true`, and a `prompt` handler made an `agent`
handler `type "prompt" → "agent"`. A cell lists them beside the matcher,
command and timeout, except a command handler's `type "command"`, which its
command already says. A value is the declaration, never a claim about when or
how the hook runs or what its script does, and the row's direction stays
unknown. Other handler fields — `if`, `statusMessage`, a prompt, a model, a URL
or headers — are still not published, and a change confined to them, or to a
value published redacted or shortened, reads `no difference in the matcher,
command, args, timeout, type, async, asyncRewake, shell or once; the change is
in a detail this output does not show, such as the if or statusMessage field or
another field not published, or a matcher, timeout or setting published
redacted or shortened`. Like the rest of `handlers`, these fields are left out
of grant equality, the inventory digests and saved baselines, so they add no
row, and a rotation of a value the digest's input redacts (the value after
`--token`, `--api-key` or `--password`, a `--password=…` value, or the
credential in one argument holding `Authorization: Bearer …` or `-u user:…`,
see #987) is still no row. A value no rule redacts, such as a bare positional
token, or a password split from its `-u` into the next argument, moves the
digest, so its rotation is a row of digests that prints neither value.

<a id="hook-command-shape"></a>

An inline hook command is described by its structure, not its text (host-grants
`0.9`, #934). A command that opens with an assignment, pipes through `sed` or
branches on `grep` has no executable name to show, and a digest alone told a
reviewer neither whether the edit added a program nor whether it needs the file
open. Each handler's `command` now carries `shape`, read from the command as
`config_sha256`'s input holds it by a bounded, static reader that never runs it.
The reader accepts simple commands; `|`, `|&`, `&&`, `||`, `;`, `&` and
newlines; `( … )` and `{ … }` groups; `if`/`elif`/`then`/`else`/`fi`,
`while`/`until`/`for`/`do`/`done`, `!` and `[[ … ]]`; `NAME=value` prefixes;
`$( … )` substitutions; quoting; the redirects `>`, `>>`, `<`, `2>&1` and `&>`;
and a literal `bash -c '…'` script, read inside to two levels. It publishes
`commands`, the programs named at command positions in order (at most 12; each
a plain token that no redaction rule rewrites, never a URL or a token that
looks generated; `commands_more` counts the rest and `unnamed` the command
positions whose word is a variable, a substitution, a quoted or glob word);
`statements`, `pipes`, `substitutions`, `control_flow` (the `if`, `elif`,
`while`, `until` and `for` keywords) and `quoted` (quoted strings), as counts;
`redirects`, each `> target`, `>> target` or `< target` (at most 8), the target
only when it is `/dev/null` or a repository-relative path of letters, digits,
`.`, `_` and `-` with no `..` segment that no redaction rule rewrites, and
`<not-shown>` otherwise; and `script`, the path of a command word shaped as a
relative script path, or of the first such argument of an interpreter such as
`python3`, `node` or `bash`, by the rule `args` use (#972). It follows no
wrapper (`env`, `sudo`, `xargs`) and no alias, so a wrapper is named and what it
runs is not. No argument, quoted string, variable, URL or absolute path is
published, and a backslash-continued line is read joined, so a value the string
rule leaves on the next line is withheld too.

The reader refuses what it does not read, whole: a here-document or
here-string, a backquote, `$(( … ))`, `$'…'`, a process substitution, `case`,
`select`, `coproc`, a function definition, an array assignment, an unterminated
quote or group, nesting past 8 levels, more than 2,000 words, or more than
8,192 characters. The handler then carries `shape_limit` (`unsupported_syntax`
or `too_long`) instead, and a `shell` setting other than `bash` or `sh` is
`unsupported_shell`. A changed command's row names how the shapes differ —
`command changed (<not-shown> sha256:f23acba4b10f → <not-shown>
sha256:3f1dc36980b7; same programs (cat, printf, sed, grep, echo, true); simple
commands 15 → 25; pipes 5 → 9; conditionals and loops 4 → 7; quoted strings
18 → 32)`, `programs +sh; pipes 1 → 2`, `redirects +>> logs/x.log`, `script
a.py → b.py` — and says so when they do not: `same programs and structure; the
change is in an argument or in quoted text this output does not show, open the
config to read the change`, or, when either command is not described, `not
described: head command uses shell syntax this output does not describe; the
digest moved, open the config to read the change`. One program replaced by
another is left to the two executables. An added or removed hook's cell lists
what a command of more than one program is made of (`runs cat, jq, sh; 2 pipes;
1 redirect (>> logs/x.log)`) and names a script path beside a single program.
A shape claims nothing about what a command does, whether a host runs it, or
which way an edit moves authority: the row's direction stays unknown. Like the
rest of `handlers` it is left out of grant equality, the inventory digests and
saved baselines, and it is a function of the same text the digest is, so a
value that text redacts (#987) moves neither, and rotating one is still no row.

<a id="hook-matcher-reach"></a>

A Claude Code hook on a tool event — `PreToolUse`, `PostToolUse`,
`PostToolUseFailure`, `PermissionRequest` or `PermissionDenied` — runs only
for a tool whose name its group's matcher matches, and a matcher is compared
with the tool's name, not its arguments
([matcher patterns](https://code.claude.com/docs/en/hooks#matcher-patterns)).
`*`, an empty or an omitted matcher matches every tool; a matcher of only
letters, digits, `_`, `-`, spaces, `,` and `|` is a list of exact names; any
other matcher is an unanchored JavaScript regular expression. So
`Bash(git push*)`, a permission-rule pattern written as a matcher, is a
regular expression every match of which holds `git pus` and its space, and it
matches no tool name; a permission-rule pattern filters a handler through its
[`if` field](https://code.claude.com/docs/en/hooks#common-fields) instead
(#940). Each handler of such an event publishes `matcher_reach`
(host-grants `0.9`): `no_tool_name` when every string its declared matcher
can match holds a character no tool name holds, and `possible` otherwise. A
tool name is a built-in one
([tools reference](https://code.claude.com/docs/en/tools-reference), all
letters) or an MCP tool's `mcp__<server>__<tool>`; every tool name is what
Claude is given the tool as, which the Claude API restricts to letters,
digits, `_` and `-`
([define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)),
and Claude Code rewrites any other character of a plugin MCP tool's name to
`_` ([plugin MCP tool names](https://code.claude.com/docs/en/mcp)). The
reader also counts `.` as a tool-name character, so a decided matcher holds a
character outside letters, digits, `_`, `-` and `.` in every match, and no
built-in or MCP tool, present or added later, can match it.

The matcher is read, never run: a bounded, linear parser decides only ASCII
literals, `.`, classes, groups, lookarounds, anchors, quantifiers and the
escapes whose meaning does not depend on the pattern's flags, which the
documentation does not state. Anything else is `possible`: a pattern
JavaScript would reject (`Edit(*.ts)`, `Bash(git push` — what Claude Code
then does is not documented), a named or modifier group, a backreference, a
`\x`, `\u` or `\c` escape, a non-ASCII character, groups nested more than 32
deep, a matcher published as `<not-shown>`. A matcher with only exact-name
characters is read both as names and as a pattern, and one with surrounding
white space both trimmed and as written; it is `no_tool_name` only when every
reading is. So `Bash git push` is decided, `Bash, Edit` and `Bash|` are not,
and neither is `Bash(git:*)`, which matches the `Bashgit` an MCP tool's name
may hold. `Bash`, `Edit|Write`, `.*`, `Ba.*`, `mcp__.*`,
`mcp__github__.*` and `Bash(git push*)|Edit` are all `possible`.

A hook every one of whose handlers is `no_tool_name` runs for no tool call.
Adding it, or a plugin's selection of it becoming loaded, is still a row, with
no `⚠` and no expansion signal; its `why` is `declares a hook no tool call can
trigger` and names the matcher. Adding a `no_tool_name` handler to an event
that already has hooks is a `changed` row of unknown direction, as any other
hook edit without a gained handler is. A handler past the bound of 16, or one a
saved snapshot recorded without `matcher_reach`, counts as one a tool call may
run. The direction moves both ways: a `no_tool_name` matcher edited into one
that can match a tool name gains a handler a tool call runs, so it is a
widening (`hook_changed`). A row whose hook also has handlers that can run
keeps its `⚠` and names the matchers that cannot. Other events, whose matcher
filters a session source, an agent type or nothing, and other hosts' hooks are
unchanged. `diff`, `verify`'s host comparison, the PR comment, `check`'s rows
and `audit --host --drift` read the one published fact, and `check`'s decision
does not move: it still asks for review of every changed hook declaration.

<a id="hook-script-dependencies"></a>

Selected hook executables have a separate, bounded byte comparison (#702).
For Claude Code, a direct executable anchored by `CLAUDE_PROJECT_DIR`, or by
`CLAUDE_PLUGIN_ROOT` with an independently established selected plugin root,
can name an exact repository file. In a shell command these spellings
resolve, braced or not: the variable alone in double quotes followed by a
plain path (`"$CLAUDE_PROJECT_DIR"/.claude/hooks/check.sh`, the form the hooks
documentation uses), the variable and its path in one pair of double quotes,
and both unquoted when the path holds no shell metacharacter. The documented
argument-list form (`args`) substitutes the braced placeholder in its
executable field only, since no shell expands `$VAR` there. Both Claude Code
and Codex can name an absolute executable inside the original workspace.
Historical trees retain that original path namespace. Relative paths, bare
PATH commands, interpreter wrappers, compound commands, conditional
expansions such as `${VAR:-.}` and unsupported command overrides do not
establish a dependency. No environment variable is read and no command runs.

Only selected repository hooks bind scripts: host configuration or a plugin
the project enables. A declared-only plugin hook does not become selected
because its script exists. Each supported reference reads at most 1 MiB of
raw bytes through the bounded host reader, with at most 256 handlers examined
per event independently of the 16-handler display limit, without following links or
interpreting script behavior. A malformed matcher group is skipped with a
non-blocking issue naming it, and the groups after it are still read.
Changes to captured bytes produce one row on the declaring hook, naming its
event, loading basis and script path, with the before/after digests in its
change. A script-only edit does not assert a permission expansion. A
mode-only change, such as `chmod +x`, is not compared: only the bytes are.
`check` routes the selected file for review on either side of the change,
with separate host attribution, and reads the base's declarations only when
the change touches one. `check`, including a provided diff (`check --diff`),
cannot name a limit: a selected script the change does not touch is left out
of its comparison and its input coverage, as before scripts were read, so an
untouched missing, ignored or linked script changes no decision. A script the
change touches is routed for review, and a provided diff that also touches
the hook's declaring file compares the script's bytes as the diff states
them.

Missing, linked, nonregular, oversized and unreadable inputs retain explicit
limits, each a blocking `unreadable` issue on the script's own path, and cost
that script only. Where both sides carry the same limit and Git proves the
file the host would run unchanged, through any in-tree link on the way, the
limit is named in `unchanged_limits` and the comparison stays comparable. So
is a script both sides report missing when Git proves nothing at its path on
either side, through no gitlink, link or file on the way, and nothing staged
there: a script in neither commit cannot have been changed by the change.
Otherwise the comparison is `partial`: the script's bytes are withheld on both
sides, its `blocking_limit` coverage item names it as `source` and `scope`,
and every hook and other grant is still compared. A script ignored by Git or
untracked on one side only, one inside a submodule or one behind a link
leaving the repository is such a limit. Working-tree bytes that differ from the base only
as an `eol=crlf` attribute or `core.autocrlf` can make them are not a row;
the script is `unchanged_not_proven`.

A selected hook whose script is not resolved is named in coverage as
`script_not_resolved` on its declaring file, with each such handler and its
reason (`interpreter_wrapper`, `working_directory_not_established`,
`dynamic_or_conditional_path` and so on), while the change could touch that
script: the changed files could not be listed, or they hold the declaring
file or a file no reader of this entry read. It is never a row, a widening or
a limit. A bare command with no path- or script-shaped argument
(`path_lookup`) and an absolute path outside the workspace name no repository
script and are never named.

These dependency facts are comparison inputs and survive in a baseline; an
older baseline is incomparable only for a repository hook whose current
reading binds a script, and a hook whose entries hold limits alone compares as
before. They differ from the display-only handler detail above. Worktree
verification binds successful reads and missing-path observations, including
ignored paths, so a later change invalidates current control. An unsafe read
cannot establish current control. This compares declared source bytes, not
installed plugin bytes, session activation, recursive dependencies or runtime
behavior.

A hook row states its loading basis (#714). Parsing a hook file proves the
file exists, not that a host loads it, so hooks are published four ways:

- **Declared by a file the host loads for this scope**: Claude Code
  settings (`.claude/settings.json`, `.claude/settings.local.json`, user or
  managed settings) or Codex `.codex/hooks.json`. `access: execute`,
  `risk: high`, and adding or changing one is an expansion, unless no tool
  call can trigger it ([matcher reach](#hook-matcher-reach)).
- **Selected by a plugin this repository's project settings enable.** A
  project settings file (`.claude/settings.json` or
  `.claude/settings.local.json`) sets `enabledPlugins` `<plugin>@<marketplace>`
  to `true`; a project settings file registers that marketplace in
  `extraKnownMarketplaces` (or its `additionalMarketplaces` alias) as a
  `directory` source whose relative `path` holds a
  `.claude-plugin/marketplace.json`, or a `file` source whose relative `path`
  is one; and that marketplace lists the plugin with a `./` or
  `metadata.pluginRoot` source. `<marketplace>` matches either the
  `extraKnownMarketplaces` key or the registered `marketplace.json`'s own
  `name`, which Claude Code's schema calls the identifier users see after the
  `@`. The settings documentation only shows the two equal, so neither is
  documented as the one `enabledPlugins` matches, and reading both errs toward
  showing a hook. The `name` never registers a marketplace on its own.
  Claude Code leaves only a plugin from an
  external source waiting for a manual install, so this plugin loads once the
  folder is trusted. Its selected hooks are `access: execute`, `risk: high`,
  and adding or changing one is an expansion, as in `1.0.0`. The row says the
  project settings enable the plugin.
- **Selected by a plugin** in the repository, without that enablement. The
  plugin's root is recognised by its `.claude-plugin/plugin.json`, or by a
  `.claude-plugin/marketplace.json` entry whose `source` is a `./` path or a
  bare name (no `/`) under `metadata.pluginRoot`. A plugin selects
  `hooks/hooks.json` at its root, a `./` path or array named by `hooks` in its
  manifest or marketplace entry, or hooks written inline in either, including
  a `strict: false` entry. `access: execute`, `risk: medium`, the event and
  every command change. It is not an expansion, and the row says whether the
  plugin is installed or enabled is not established.
- **Selected by nothing**, such as a standalone or nested
  `.claude/hooks/hooks.json`, which is not a location Claude Code documents.
  `access: unknown`, `risk: unknown`. Every change is still a row; none is an
  expansion.

A removal names no basis, because the grant it describes may come from a
baseline recorded before the basis was published. `1.0.0` recorded every hook
file as `execute`/`high`, the pair an enabled plugin's hook carries now, so a
removal never claims selection or enablement. A hook-file grant with any other
pair claims no selection.

No row is proof that a hook ran. What remains unread:

- Enablement is read only from the repository's project settings, and only
  for a marketplace registered inside the repository. A `github`, `git`,
  `url` or `settings` marketplace source, an absolute or home-relative path, a
  path leaving the repository, a plugin the marketplace does not list, and a
  value other than `true` establish nothing, and the plugin's hooks stay
  `medium`. A `true` in either project settings file counts, even when the
  other sets `false`: a `false` in `.claude/settings.local.json` is one
  machine's opt-out. Installation state, user settings and workspace trust are
  never read. A marketplace entry with a remote `source` names nothing in the
  repository; a change to that source is named under `What this run
  established`, never fetched (#821, see
  [Changed inputs named but not read](#changed-inputs-named-but-not-read)).
- A reference is followed only to a file named `hooks.json`, or
  `<name>-hooks.json` (`_` or `.` also separate). In a plugin manifest, any
  other name, a path outside the plugin directory, a `hooks` member of the
  wrong type, and an unreadable manifest are blocking coverage limits. `diff`
  and `verify` name a parse or shape limit when the manifest is unchanged; in
  a `partial` comparison every plugin-reference limit, an unchanged one
  included, is named instead with the directory it leaves uncompared. A
  read limit is never named as unchanged. When the limit is new, changed or on
  one side only — or is a read limit, such as an untouched plugin hook file
  over the read bound — `diff` and `verify` never compare that plugin: they
  leave its directory uncompared on both sides, name it, and compare the rest,
  as a `partial` comparison, where nothing outside the directory depends on it
  (#808, see [Partial comparisons](#partial-comparisons)). Otherwise they
  refuse the whole comparison, as an oversize settings file already did in
  `1.0.0`.
- The same problems in a marketplace entry are named without blocking, and so
  is a `metadata.pluginRoot` that is not a `./` path inside the marketplace.
  So are a reference to a file that does not exist, a reference into a
  directory the reader never walks (`node_modules`, `.venv` and the like), and
  a selected file with no `hooks` object. A reference beneath a link that
  leaves the workspace is covered by the blocking limit on that link alone.
- A reference matches a file case-insensitively when exactly one file
  matches, erring toward showing a hook a case-insensitive filesystem would
  load.
- `check` routes a changed `.claude/hooks/hooks.json` to protected-surface
  review whatever its basis. It also routes a changed file that declares
  hooks of a plugin the project settings enable, wherever the plugin keeps
  it (#809): a hook file such a plugin selects, such as
  `plugins/demo/cfg/hooks.json`, and a manifest or marketplace whose inline
  hooks it loads. The route takes two facts. The path must be one the plugin
  hook reader opens (a hook-named file, a `.claude-plugin/plugin.json` or a
  `.claude-plugin/marketplace.json`), and the reader must find, in the base
  or the head, that an enabled plugin loads hooks from it. So a hook file
  deleted along with its reference is still routed from the base, and a
  change to one gets `require_review` through
  `SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED`, with evidence
  `hook_loading_basis: project_enabled_plugin`, beside the same expanding row
  as before. A `verify` with a manifest runs the same check from the same
  two-sided evidence, so there the finding moves the release gate to
  `review_required` and the merge verdict to `human_review_required`, and
  the PR comment shows both. A head that leaves such a hook file or plugin
  manifest unreadable is also incomplete input, as at a registry path. A
  marketplace the head makes unparseable is not: a marketplace limit never
  blocks, so the route still gives `require_review` with input `complete`,
  and the comparison shows its inline hooks as `removed`. For a provided
  `--diff`, enablement is read from the workspace tree alone.
- A hook file an enabled plugin selects under a name the reader does not
  follow, such as `./cfg/lifecycle.json`, or inside a directory the walk
  skips, holds hooks the host loads and that nothing read. Its limit, named
  above, counts as `check` and `verify` input when the change touches the
  file, including when only the base still selects it, so the change gets
  `SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` and `human_review_required`. It is
  not routed to protected-surface review, since nothing in it was read.
- A hook a plugin only selects is not routed, and neither is a plugin
  manifest or marketplace that only references hook files: a change that
  makes an enabled plugin load an existing, unchanged file has an `added` or
  `widened` row for that file under an `allow` decision. `check` gives the
  same when that file is `.claude/hooks/hooks.json`, so this limit is not
  specific to plugin paths. Otherwise a plugin-reference limit never changes
  a `check` decision from what `1.0.0` gave. Its host
  comparison leaves out a limit both sides share on an untouched source,
  because its result cannot name a limit. A limit only one side carries, or
  one on a source the change touched, makes that comparison incomparable
  (`base_inventory_incomplete` or `head_inventory_incomplete`), so no added or
  removed row is built from a manifest that could not be read. In `check` that
  refusal stays repository-wide, so an unrelated row is withheld too: its
  boundary result cannot name the directory a `partial` comparison leaves
  uncompared (#808), and its decision comes from its own routing either way.

Skill and command frontmatter is read the way Claude Code documents it (#730).
Frontmatter is optional: a skill without it takes its name from the directory
and its description from the first non-empty line. Documented fields are
type-checked. An undocumented key (`version`, `author`, `category`, …) is
digested as written rather than refused, so changing it is still a change and
none is read as a permission. A Cursor rule still refuses a key outside
`description`, `globs` and `alwaysApply`.

#### Changed inputs named but not read

These shapes are plausibly agent configuration and no adapter reads them
either, but `diff`, `verify` and the manifest-free PR comment name a changed
one under `What this run established`, so a zero-row result is not read as
covering it (#821). Each is found from the comparison's own changed-file set —
the committed `base..head` change, or the working tree's tracked and untracked
changes against the base — never from a walk of the repository, so an
unchanged file is never named. The item is `changed_not_read` with the
`candidate` rule that named it, printed as `<path> (<host>): changed, not read
by this entry: <what it is>; no row, and loading is not established` (`added`
or `removed` for a file or member only one side has). It is never a row, a
widening, a `check` violation or a claim that a host loads the file.

- **A plugin's MCP configuration** (`plugin_mcp_config`): `mcp.json` in a
  directory that holds `.claude-plugin/plugin.json`,
  `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json` or
  `.github/plugin/plugin.json` on the side it exists on, such as a Cursor
  plugin's `plugins/demo/mcp.json` or a root `mcp.json` in a plugin
  repository.
- **A plugin manifest's MCP servers** (`plugin_manifest_mcp_servers`): the
  `mcpServers` member of any of those manifests, inline or a reference, when
  its text differs between the sides. The file a reference names is not
  followed, except that a Claude Code or Codex manifest's member naming only
  `.mcp.json` files an inventory of this comparison read is not named: it
  decided the host those files are published under
  ([Which host a `.mcp.json` belongs to](#which-host-a-mcpjson-belongs-to)).
- **A plugin manifest's hooks** (`plugin_manifest_hooks`): the `hooks` member
  of a Codex, Cursor or Copilot manifest, when its text differs. A Claude Code
  manifest's `hooks` is read, as described under the hook loading basis
  above.
- **A hook file a plugin manifest names** (`plugin_hook_file`): a changed file
  named like a hook declaration (`hooks.json`, `<name>-hooks.json`) that the
  `hooks` member of a Codex, Cursor or Copilot manifest in one of its eight
  nearest ancestor directories names by a relative path inside that plugin,
  such as `p/hooks/hooks.json` referenced by `p/.codex-plugin/plugin.json`.
- **A plugin manifest or marketplace that does not parse**
  (`unparsed_plugin_manifest`): a changed manifest or
  `.claude-plugin/marketplace.json` whose members could not be compared, unless
  an inventory already names it, as a blocking limit names an unreadable Claude
  Code manifest.
- **Cursor project hooks** (`cursor_project_hooks`): `.cursor/hooks.json`, at
  any depth, such as removing a `beforeShellExecution` guard.
- **Host settings below the repository root** (`nested_host_settings`):
  `<dir>/.claude/settings.json`, `<dir>/.claude/settings.local.json`,
  `<dir>/.cursor/cli.json`, `<dir>/.cursor/mcp.json` and
  `<dir>/.vscode/mcp.json`, such as a dotfiles package's
  `claude/.claude/settings.json`. Whether it is a nested project's settings or
  a user-scope package's is not established.
- **An external marketplace plugin source** (`external_plugin_source`): a
  `.claude-plugin/marketplace.json` `plugins[]` entry whose `source` is an
  object (`github`, `git`, `url` and the like) that was added, removed or
  changed — its `repo`, `url`, `ref` or `sha` — compared as text by entry
  name. The item is `<marketplace>#plugins.<name>`, the name redacted and
  bounded (with a digest of the exact name when that changed it), and names
  what the source now points at (`github example/one at <sha>`), redacted; the
  content is never fetched.

A whole file is named only when no inventory published it: a file a reader
read is an item of its own. A member is named whatever else read the file,
because no reader reads that member. Nothing is fetched or run, only a
plugin manifest or marketplace is read, and every read stays inside the
repository within the host reader's own per-file bound. Paths under
`node_modules`, `.venv` and the other directories the host readers never walk
are not considered. At most 32 candidate paths are examined per comparison;
the rest, and any whose rule needed a file it could not use — a manifest a
hook file could be named by that was not read or did not parse, or a changed
manifest or marketplace present but not read, such as a link — are counted
as not examined, never guessed at: one count in
`coverage.unread_candidates_not_examined`, and one line in the block,
`N changed candidate inputs not examined: past the discovery bound, or a file
the rule needed was not read or did not parse`, which names both causes
because the count does not tell them apart. When the changed files cannot be
listed or looked at, the block says so and names none. Ordinary
documentation, an unrelated `*.json`, and a candidate the change did not touch
produce nothing, and a shape outside this list — a root `plugin.json`, a
Codex or Cursor marketplace, a hook file a manifest names under another file
name, a file other than a `.mcp.json` that a `mcpServers` reference names — is
still neither read nor named.
Each shape stays here until a reader exists for it (#663).

Such an item also bounds one row's wording (#929). A removed MCP server's row
reads `an MCP tool surface is no longer offered to the agent` unless the same
comparison names a changed, unread input that may declare MCP servers in the
head — a plugin manifest's `mcpServers` (`added` or `changed`), a manifest that
does not parse, or a plugin's `mcp.json` — in the **same plugin scope** (the
removed server's file is in that input's plugin directory or below it, the
repository root holding every file, compared case-insensitively) and for the
**same host** (its item names the server's host, or the server was published
under `unknown`). Then the row reads `the server is no longer declared in this
source; whether it is still offered through a changed declaration this entry
does not read is not established`. So a `.mcp.json` removed while
`.claude-plugin/plugin.json` moves the same server inline is not reported as a
capability loss, and is not reported as a move either: the unread input is
never read, matched by server name or paired with the row, and stays named as
its own item. Direction, `expands`, severity and `check`'s decision are
unchanged. `check` lists the changed files for this only when a server is
removed and names none of them; a provided diff (`check --diff`) states only
the files it touches, so a plugin's `mcp.json` beside an untouched manifest
does not bound its rows.

## Local-static audit scope

`shipgate audit --host --scope local-static` is an explicit local-machine
inventory. In addition to repository surfaces, it reads supported static user
and file/OS-managed sources such as Codex `$CODEX_HOME` configuration, Claude
Code user and file-based managed settings, the current workspace's static
Claude MCP entry, and Cursor's user CLI/MCP configuration.

Shipgate never runs dynamic policy helpers. Sources that cannot be reconstructed
deterministically are recorded as partial coverage rather than treated as
absent.

Local layers are combined the way the host documents, not listed as though
each applied on its own. For Claude Code, permission rules, additional
directories and hooks merge across layers. A scalar setting keeps the highest
layer that sets it (managed, then project local, shared project and user), and
the remaining grant's `source` names that layer. A same-named MCP server keeps
the current workspace's local-scope entry over `.mcp.json`, and
`allowManagedPermissionRulesOnly` and `allowManagedHooksOnly` restrict rules
and hooks only from managed settings. A `defaultMode` of `auto` or
`bypassPermissions` in a project file is still listed beside the lower layer's
mode, because clients before v2.1.257 honored it. Where the documentation does
not settle a case — disagreeing `sandbox` or `enabledPlugins` values, or a
layer with no documented rank — and for Codex and Cursor layers, coverage stays
partial and the issue names the key and each layer.

Both scopes explicitly exclude:

- transient permission prompts and approvals;
- command-line and environment overrides for a particular host invocation;
- host UI/session state;
- remote/server-delivered managed settings;
- runtime sandbox enforcement and operating-system behavior;
- the behavior or trustworthiness of an MCP server or tool.

The path and precedence fixtures are pinned to the vendor contracts for
[Codex configuration](https://developers.openai.com/codex/config-reference),
[Claude Code settings](https://code.claude.com/docs/en/settings), and
[Cursor CLI permissions](https://docs.cursor.com/cli/reference/permissions).

## Reading the result

For local control, parse `shipgate.agent_boundary_result/v3` and switch on
`control.state`. Review `input_coverage`, `host_coverage[]`, `affected_hosts[]`,
`issues[]`, and `excluded_scopes[]` before relying on the result.

`complete` coverage for a changed host file means the file was read, not that
every key's meaning is modelled. A Claude Code or Cursor settings file that
parses but sets a top-level key outside the host-boundary rule allow-list (for
example `outputStyle`) is complete input; its
`SHIP-HOST-BOUNDARY-CONFIG-PARSE-FAILED` row, with evidence kind
`unknown_host_config_key` and the key's name, records the change and still owes
review. Some keys outside that allow-list are modelled elsewhere: inventory and
diff rows still describe `enabledPlugins` and `extraKnownMarketplaces` as
plugin and marketplace grants, while the boundary rules only record the key.
The Claude Code settings in [the setting table](#claude-code-setting-ratings)
are not unknown keys: `check` rates them by that table. A file that could not
be parsed or resolved is `partial` and never authorizes publication.

**A file the reader did not read is never judged more leniently than the
same file read (#1154).** A host configuration past the 1 MiB per-file bound,
nested more than 64 levels, not parseable, of a structure the reader cannot
interpret (a Claude Code settings or hook file whose shape it refuses, a JSON
file whose top level is not an object, an MCP server map that is not one), a
hook file of an enabled plugin it does not open, or an OpenShell document it
refuses is unread input; the size bound is not raised for a changed file. When the change edits that file,
`verify` records it as a policy evidence gap (`unknown_policy_evidence`,
`source_type: agent_boundary_input`, naming the unread side): `--ci-mode
strict` exits `20` and the control is `human_review_required`, as `check`
says for the same refs with `require_review` and `partial` coverage. The
decision is `insufficient_evidence`, or `blocked` beside a blocker, or
`review_required` when an active high or critical review item outranks the
gap. A gap is not a finding, so `checks.ignore`, a baseline or a severity
override cannot clear it. A base that does not parse is not judged against
a readable head, so no row claims what the change added. Not counted as
unread: a file the reader read whose content it does not model (an
instruction file's structure, an unknown settings key, a workflow text it
does not compare), a row that says only that the diff could not be turned
back into text, and a manifest-declared policy pack (one that does not load
stops the run). The gate's own boundary policies
(`policies/*-boundary.shipgate.yaml`) are counted as unread too, and an
unparseable unified or Codex policy also reads as its rules removed and
blocks with `SHIP-CODEX-BOUNDARY-POLICY-WEAKENED`. A file git reports identical on both
sides adds no gap: readable, it contributes no row, so its unread copy keeps
the `SHIP-AGENT-BOUNDARY-INPUT-INCOMPLETE` review row and does not fail every
pull request in the repository. `check --diff` is bound to no checkout, so it
never reports `allow`, and its coverage is `unknown` (issue
`boundary_diff_unbound`) where it read every file it was given.

### Advisory pull requests without a manifest

On a repository with recognized host configuration, `init --write --ci`
installs the [host-only advisory workflow](../examples/github-actions/14-host-only-advisory-pr.yml).
It leaves an existing workflow intact. `doctor --json` identifies the host
route and reports the command to inspect the declared host configuration.

Advisory `verify` reports `merge_verdict: unknown` and
`can_merge_without_human: false` when the repository has no application
release policy. For a comparable host change, `verify` carries the same
human-review requirement as `check` on the same inputs. When the verifier
routes to a local boundary check, follow `control.next_action` to evaluate
those inputs. Strict verification requires a manifest with a release policy.

### Partial comparisons

A plugin directory `diff` and `verify` could not compare no longer hides the
changes outside it (#808). They publish `comparison_status: partial` — a
status of the comparison, not a host's `partial` coverage — with the same
`incomparable_reasons` the refusal would name, when every blocking limit that
refused the comparison is one of the plugin-reference limits listed under
[Known unread surfaces](#known-unread-surfaces), bounded by the plugin
directory whose references raised it, and every other limit is an unchanged
one. A reference is followed only inside its plugin
directory, so that directory holds everything such a limit can hide. It is
left uncompared on both sides — every host's artifacts, grants and
non-blocking issues under it, not only the plugin's, matched
case-insensitively — and named as `scope` on the limit's coverage
item; a directory inside another is covered by the outer one, and a hook file
another plugin also selects is withheld with it. The rows outside it are
published, led by `Not compared: <directory>, a plugin directory this entry
could not read completely, …`, and a partial result with no row is never a
no-change answer. A changed `.claude/settings.json` or
`.claude/settings.local.json` with no row of its own reads `changed, but no
row is attributed to this path` there, never that no compared grant changed:
those settings decide the loading basis of the hooks in the directory, which
were not compared.

A plain instruction document past the instruction classifier's 256 KiB bound
is withheld the same way (#973). `AGENTS.md`, `AGENTS.override.md` and
`CLAUDE.md` outside a command, subagent or rule directory are read as
guidance: within the bound every such file classifies alike whatever it says,
and no grant is published for it, so no other source's grant can depend on its
text. Past the bound it is `unsupported` (`instruction_text_limit`). When both
sides read it directly at the same path for the same hosts, that limit is its
only blocking issue, no hook runs it as a script, and it is not proven
unchanged, the document is left uncompared on both sides and named as its own
`scope` (`limit: unsupported`; a withheld hook script's own-path `scope` is
`unreadable`), led by `Not compared: <document>, an instruction document
longer than this entry reads (…)`. An unchanged one is still named in
`unchanged_limits` (#721), and a comparison it alone limits stays
`comparable`. Everything else about such a file still refuses: a skill, a
command or a Cursor rule past the bound (they declare `allowed-tools`, `hooks`
or activation), a role this entry does not read, a NUL byte, a document on one
side only (added, removed, grown past or shrunk within the bound), one read
through an in-tree link, and a change where nothing else was read.

A blocking limit both sides carry says whether its file changed: its
coverage `detail` ends with `This file changed in this change.`, `This file is
byte-identical in base and head.` or `Whether this file changed in this change
is not established.` (a link, a redacted path, a checkout conversion, a
provided diff), and its line ends `; it changed in this change` and so on, on
a refusal as on a partial comparison. A side-specific limit carries none; its
side already says the two differ.

Independence is read off the reference graph, never off directory names. The
comparison refuses as before when a limit is neither a bounded plugin
reference, a withheld document nor unchanged (an unreadable settings file, an
instruction file whose structure could not be established for any other
reason, a link that is not read through and not proven unchanged as #1004
proves one),
when a reference names a path outside its plugin, when the plugin is at the
repository root, when its directory holds `.claude/settings.json` or
`.claude/settings.local.json`, which decide every plugin hook's loading basis,
when a marketplace outside the directory declares inline hooks for that
plugin, when the directory does not publish as itself (a redacted or shortened
path), and when nothing outside it was read. A partial comparison is not
comparable: `verify`'s control, `check`'s decision, the control envelope, the
Stop hook, baselines and drift treat it as they treated the refusal.

### Claude Code permission rules

One rule model (`core/claude_permission_rules.py`, on the lattice in
`core/permission_lattice.py`) reads every changed Claude Code `allow`, `ask`
and `deny` rule, and `diff` (text and `--json`), `verify`'s
`host_comparison`, `check` and `audit --host --drift` all read its answer
(#918). It follows Claude Code's permissions page,
<https://code.claude.com/docs/en/permissions> ("Wildcard patterns",
"Tool name wildcards", "Read and Edit"), read 2026-10-06, and "Manage
permissions" and "WebFetch", read 2026-11-08. A rule is compared only with
rules of the same host, settings source and disposition, except that a removed
`ask` rule is also read against the source's `deny` list (below); nothing is
paired by likeness, and a pair it cannot decide stays a widening.

- **Spelling.** A trailing `:*` is a trailing ` *`, and `Bash(*)` is `Bash`, so
  `Bash(git add:*)` → `Bash(git add *)` is one `respelled` change, never a
  widening; a `deny` rewritten that way removes no denial. The space is part
  of the rule: `Bash(pnpm run lint *)` does not cover
  `Bash(pnpm run lint:fix *)`. Nothing else is folded: a differently cased tool
  name or a padded rule is another text, not another spelling.
- **Coverage.** An added `allow` rule that an `allow` rule the same source
  declared at the base already matches entirely is still a row, worded
  `runs without a prompt, but adds nothing: allow: <rule>, declared in this
  source at the base, already matches everything it matches`, and is not a
  widening: an unchanged broad rule (#941), a departed broad rule replaced by
  several proven subsets (#918, whose removed row then names the rules it was
  narrowed to), or a bare tool name over a path-scoped rule
  (`Edit` over `Edit(**/.env.example)`, #969). Coverage is decided only for a
  Bash prefix or exact command, a whole tool, an MCP server or tool, or a path
  prefix whose `*` stays inside one path segment. A command holding shell
  syntax (`&&`, `|`, `;`, quotes, `$`, redirection), an exec wrapper the page
  says a prefix rule does not approve (`watch`, `setsid`, `ionice`, `flock`,
  `find -exec`/`-delete`), a leading assignment, a `**` or a `*` that would
  have to cross a `/` is undecided, so the addition keeps its `⚠`. So does an
  addition beside a deny or ask rule of the same tool the source no longer
  imposes, a rule moved from `deny` or `ask` into `allow`, and anything an
  unanchored allow glob such as `*` would cover: the page says such a glob
  "doesn't auto-approve anything".
- **Path-scoped rules Claude Code does not consult.** "Claude Code checks file
  permissions against `Edit(path)` and `Read(path)` rules only": a path rule for
  `Write`, `NotebookEdit`, `Glob` or `MultiEdit` is accepted and never
  consulted (v2.1.210 and later). Adding or removing one is a row that says so —
  `removes a path-scoped Write rule Claude Code never consulted …, so no
  effective denial is removed` — and never a widening or a removed denial
  (#938). A bare `Write` rule, and a pattern of nothing but stars such as
  `Write(**)`, is still read as the whole tool: removing a bare `Write` deny
  is a widening and raises `SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED`.
- **Scoped file globs are not whole-tool grants.** A file tool's leading `*`
  stays inside the path segments the pattern names, so `Edit(**/.env.example)`
  is a scoped rule (`medium`, `runs without a prompt`, and
  `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` when it is new authority),
  not `matches every target of this kind` and not the blocking wildcard rule.
  Only `*`, `**`, `**/*`, `/**` and the like are every path (#969).
- **Carve-outs.** "A deny or ask pattern that starts with `!` is a gitignore
  negation. It carves the paths it matches out of the `path` or `./path` rules
  listed before it", only within its own settings source, and "A `!` rule
  listed first carves nothing out"; it cannot reach a rule anchored with `/`,
  `~/` or `//`. The host inventory records, on every `Read(!…)` and
  `Edit(!…)` deny or ask grant, the earlier relative-path rules of the same
  tool and list it follows, as `carves_from` (host-grants `0.9`), so an edit
  that only reorders the list but changes what an exception follows is a
  `changed` row naming both lists. A carve-out is described as one —
  `a carve-out: paths it matches are excepted from the earlier deny rules it
  follows in this source (…)`, or `… listed before every deny rule it could
  except paths from in this source, so it excepts nothing` — never as an
  added denial (#974). Whether its pattern overlaps what an earlier rule
  matches is not decided, so it is read as reaching every rule it can reach.
  It widens (`deny_carve_out_added` / `_changed`, `ask_carve_out_…`) when it
  now follows a rule the source already declared at the base that it did not
  follow there, and `check` raises `SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED`
  with evidence kind `permission_deny_carved_out` for a deny list. Removing a
  carve-out restricts more and is never a removed denial; one added together
  with the rules it follows lifts nothing the base declared.
- **Held restrictions.** "Rules are evaluated in order: deny, then ask, then
  allow", so a removed `deny` rule that a `deny` rule the same source still
  declares matches entirely, or a removed `ask` rule that a `deny` or `ask`
  rule of that source matches entirely, lifts nothing (#1036). Replacing
  `deny: Bash(git push *)` with `deny: Bash(git *)`, moving `Bash(git push *)`
  from `ask` to `deny`, or replacing `deny: Read(./.env)` with a bare
  `deny: Read` is a row and no widening, worded `removes this deny rule;
  deny: Bash(git *), which this source still declares, matches everything it
  matched, so no denial is removed` (`… so what needed confirmation is now
  denied` for an ask rule a deny rule holds; `check`'s redacted rows name no
  rule), and `check` raises no `SHIP-HOST-BOUNDARY-PERMISSION-DENY-REMOVED`.
  "Matches entirely" is the same text, the same spelling or a decided cover,
  and never a carve-out, a rule Claude Code never consults, a padded rule,
  another tool's rule, or a rule a `!` rule of its own list could except paths
  from. A deny rule replaced by an `ask` rule, a narrower deny, a cover the
  model cannot decide (`Read(./secrets/**)` over `Read(./secrets/a.txt)`) and a
  cover a carve-out of its list may reach each still lift a restriction. So
  does a rule moved to another settings source: a cloud session reads
  `.claude/settings.json` and not `.claude/settings.local.json`, and a session
  started in a subdirectory reads the local file from the repository root and
  the shared one from where it started
  (<https://code.claude.com/docs/en/settings>, read 2026-11-08), so neither
  file holds a rule everywhere the other did; user and managed settings are one
  machine's.
- **Every domain.** `WebFetch(domain:*)` "matches every domain" and is a
  whole-tool rule: added, it is rated `high`, worded `matches every target of
  this kind, without a prompt`, and raises the blocking
  `SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW`, as a bare `WebFetch` does
  (#1036). It "isn't the same as a bare `WebFetch` rule": only the `domain:`
  form adds its domain to the sandbox's allowed or denied domain list, so a
  bare `WebFetch` and a `domain:` rule do not cover each other. `WebFetch` →
  `WebFetch(domain:*)` is a widening, not a narrowing; an added
  `WebFetch(domain:example.com)` beside an allowed bare `WebFetch` is new; and
  `deny: WebFetch(domain:example.com)` → `deny: WebFetch` lifts a denial.
  `domain:*` covers every other `domain:` rule. Any other domain wildcard is
  undecided: outside a leading `*.` or a bare `*` "the wildcard matches only
  the text between two dots", so `example.*` does not match
  `example.evil.com`.
- **A lifted restriction's severity.** Every deny and ask grant is rated
  `low`, its own authority. A row that lifts one — a removed rule nothing
  holds, or a carve-out that now excepts paths from a rule the base declared —
  is rated by what the rule restricted, as an allow rule of the same text is (a
  carve-out as the paths it excepts), and never below `medium` (#1036): a
  removed `deny: Bash(*)` is `critical` and is read first, `deny: Read(./.env)`
  is `medium`. An added restriction, and a removal that lifts nothing, stay
  `low`. Severity orders the rows and moves no `expands`, signal or `check`
  decision.
- **Additional directories.** Each `additionalDirectories` entry is an
  `additional_path` grant (`write`/`high`). Its row names the directory as the
  reader publishes it (`../shared`, `~/notes`, or `<external-path:…>` for
  another absolute path) and says `makes this directory a working directory:
  the agent reads files in it without a prompt, and edits them as it edits the
  project's` (#1036); every entry used to read `additional_path`.
- **A URL in a rule.** Every route compares a rule as the settings reader
  publishes it (#922). A URL in it keeps its scheme, host and port, the `)` or
  shell separator after it, and the wildcard each part ends with (`/*`, `*`,
  `:*`); its path, query and fragment are published as `<redacted-path>`,
  `<redacted-query>` and `<redacted-fragment>`, and userinfo as `<redacted>@`.
  A part that is nothing but `*` and `/` is scope, not a private path, and is
  published as written. So `Bash(curl -s http://localhost:8000/*)` is published
  as written and `Bash(curl -s http://localhost:8000/api/*)` as
  `Bash(curl -s http://localhost:8000/<redacted-path>~1a2b3c4d5e6f/*)`. Where a
  URL part is withheld, the rule's first marker carries `~` and twelve hex
  digits of the SHA-256 of the rule in its documented spelling with its
  credentials masked, as a redacted host path carries one (#590), so two rules
  that publish alike are two grants, two rows and two changes on every route,
  `…:*` and `… *` stay one respelled grant, and changing only a path is a row.
  The digest does not read userinfo or a secret-named query parameter's value,
  so rotating one is no change, and a rule whose only redaction is a credential
  (`Authorization: <redacted>`) carries none. It is a fingerprint, not
  encryption: a guessable path can be confirmed against it. A marker is shell
  syntax to the rule model, so a rule holding one is never proven covered and
  keeps its `⚠`. `check` redacts every argument and lists each such rule as
  its own `Bash(<redacted-arguments>)` row.

### Claude Code commands and env

Claude Code runs some settings as shell commands with the user's authority,
and some `env` entries redirect its requests or load code into it. Since #1027
the settings reader publishes them as grants (host-grants `0.9`, extended in
place), so `diff` (text and `--json`), `verify`'s host comparison, the PR
comment, `check`'s rows and `audit --host` name a change to one as a row:

- **`command_setting`** — `statusLine`, `subagentStatusLine` and
  `fileSuggestion` (an object whose `command` it runs), and `apiKeyHelper`,
  `otelHeadersHelper`, `awsAuthRefresh` and `awsCredentialExport` (a string it
  runs). Rated `execute`/`high`, as a hook a settings file declares. The
  grant digests the whole value, and publishes its `command` as a hook
  handler's is: the executable's name, a digest and a shape, never the text.
  A row reads `statusLine: curl sha256:… (runs curl, sh; 1 pipe)`; a changed
  command reads `apiKeyHelper command changed (k.sh sha256:… → curl sha256:…)`.
  Host inventory and baseline `0.10` also record direct script dependencies
  from repository settings using the [bounded script reader](#hook-script-dependencies).
  For a launch from the repository root, a literal `./status.sh` names that
  repository file. On POSIX, an absolute path inside the workspace also
  establishes a direct reference. Changes to captured bytes produce a row on
  the declaring setting, with no widening inferred. Coverage names unresolved
  references such as interpreter wrappers that take a repository script. A
  saved baseline created before script capture needs a fresh snapshot when a
  current setting names a direct script.
- **`env`** — an entry whose name sets where Claude Code, or a tool it starts,
  sends requests (any `*_BASE_URL`, an `OTEL_EXPORTER_OTLP_…ENDPOINT`,
  `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY`), which TLS certificates
  it trusts (`NODE_EXTRA_CA_CERTS`, `NODE_TLS_REJECT_UNAUTHORIZED`,
  `SSL_CERT_FILE`, `SSL_CERT_DIR`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE`), or
  what code loads or runs in the processes it starts: `NODE_OPTIONS`,
  `BASH_ENV`, `ENV`, `CLAUDE_CODE_SHELL_PREFIX`, `PROMPT_COMMAND`, `PATH`, the
  loader's and the language runtimes' search paths and preload lists
  (`LD_PRELOAD`, `LD_LIBRARY_PATH`, `DYLD_INSERT_LIBRARIES`,
  `DYLD_LIBRARY_PATH`, `DYLD_FRAMEWORK_PATH`, `NODE_PATH`, `PYTHONPATH`,
  `PYTHONHOME`, `PERL5LIB`, `RUBYLIB`), the option and startup variables the
  runtimes read (`PYTHONSTARTUP`, `PERL5OPT`, `RUBYOPT`, `JAVA_TOOL_OPTIONS`,
  `_JAVA_OPTIONS`, `JDK_JAVA_OPTIONS`), and the commands Git and SSH run
  (`GIT_SSH`, `GIT_SSH_COMMAND`, `GIT_EXEC_PATH`, `GIT_ASKPASS`,
  `SSH_ASKPASS`). A name is read without regard to case, since Windows reads
  `Path` as `PATH`. Rated `high`. The row names the entry,
  `env.ANTHROPIC_BASE_URL (value not shown, sha256:…)`; the value is never
  published, and a value change reads `value changed (sha256:… → sha256:…)`.
  The digest is of the value as every grant's is held, with credential shapes
  and a URL's path withheld, so a change only to a URL's path is not a row
  (#772). The list is of names, not exhaustive: a variable outside it is the
  redacted remainder below.

Adding either is a widening (`⚠`); editing one is a `changed` row whose
direction is unknown; removing one is a removal. Every other `env` entry stays
out of the grants and its value redacted, so rotating a token there is quiet.
Both kinds merge across settings layers: each layer's entry is kept, never
shadowed. `check`'s decision is unchanged: it already routed these files to
review, and its advisory rows now include these.

**Keys no reader compares.** A parsed `.claude/settings.json`,
`.claude/settings.local.json`, user or managed settings file publishes
`unmodelled_keys` on its artifact: every top-level key no grant reader
compares (`model`, `forceLoginMethod`, `disabledMcpjsonServers`, an unknown
key), each `permissions.<key>` beside the rules and modelled settings, and
`env` for the entries above it does not model, each with a digest of the key
and its value as `config_sha256`'s input holds them (an `env` or secret-named
value redacted). It is display-only: out of artifact equality, the inventory
digests and saved baselines. When a comparison finds no row for a settings
file whose such keys changed, its coverage item names them in `detail`
(`keys this entry does not compare: someFutureSetting`), and `diff`, `verify`
and the PR comment lead with `Changed, not compared: .claude/settings.json
(keys this entry does not compare: someFutureSetting). No host-grant row
describes this change. No verdict is implied.` instead of `No static
host-grant changes detected`. The same headline names, without keys, any
other settings, MCP or hook file that changed with no row (an `env` value
this entry does not model, a reordered rule, a plugin manifest's `hooks`
reference). A workflow or instruction document keeps its own coverage line.
When the same file also gives a row, its `compared` coverage item carries the
same `detail` and its line names the keys after the row count:
`.claude/settings.json (claude-code): compared; 1 row; changed, not compared
(keys this entry does not compare: someFutureSetting)` (`not compared (…)`
for a file only one side has). Such an item sorts with the changes no row
describes, so the coverage cap does not count it away; the rows lead, so no
`Changed, not compared` headline is printed (#1153). For a key neither reads
that the head adds, or changes other than in a value this entry redacts,
`check` names the same key as `unknown_host_config_key` evidence. It names
none the head removes, and none on its own list of known settings, which holds
some keys named here, such as `model` and `forceLoginMethod`. `check` also
names `enabledPlugins` and `extraKnownMarketplaces` that way, which the
comparison reads as plugin grants and shows as rows. The Cursor reader
publishes no such keys, so a `.cursor/cli.json` key it does not compare is not
named, with or without a row.

**Command-shaped keys no reader models.** A top-level key no reader compares
whose value is an object holding a string `command`, or a string under a key
ending in `Helper`, is shaped as something Claude Code runs. It records a
blocking `unsupported` issue, as `policyHelper` always has, so `audit --host`
reports Claude Code coverage `partial` while it is present, no baseline can
acknowledge it, and a comparison of a change to that file is refused rather
than shown without it.

### Claude Code setting ratings

One table in the engine (`core/host_settings.py`) rates every Claude Code
setting the host inventory publishes as a `permission_mode` grant, and every
surface reads it (#827). The `audit --host` grant carries the rating as its
`risk`; a `diff`, `verify` or `check` row carries it as its `severity`, names
the setting and its value (`enableAllProjectMcpServers: true`,
`defaultMode: dontAsk`) and states the table's basis as its `why`; and `check`
raises one violation for each value a change sets, at the same rating, which
`verify` reports as a finding of that severity. Before, one value could carry
three answers: `enableAllProjectMcpServers: true` was a `critical` grant and row
but a `medium` "could not be parsed" violation, and `defaultMode: dontAsk` a
`medium` row but a blocking `critical` violation.

Each value is rated by what Claude Code documents it to do:

| Value | Rating | `check` raises |
| --- | --- | --- |
| `defaultMode: bypassPermissions` — skips every permission prompt | critical | `SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW` (blocks) |
| `skipDangerousModePermissionPrompt: true` — skips the confirmation before that mode starts | critical | `SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW` (blocks) |
| `enableAllProjectMcpServers: true` — approves every MCP server the project's `.mcp.json` declares | critical | `SHIP-HOST-BOUNDARY-PERMISSION-WILDCARD-ALLOW` (blocks) |
| `defaultMode: acceptEdits` — accepts file edits without a prompt | high | `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` |
| `defaultMode: auto` — lets Claude Code approve tool calls itself | high | `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` |
| a `defaultMode` Claude Code does not document | high | `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` |
| an `enabledMcpjsonServers` entry — approves that one project server | high | `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` |
| `defaultMode: dontAsk` — denies every tool call no allow rule permits, instead of prompting | medium | `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` |
| `defaultMode: plan` or `default` | medium | `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` |
| `disableBypassPermissionsMode`, `disableAllHooks`, `allowManagedPermissionRulesOnly`, `allowManagedHooksOnly`, and `false` for the two `critical` switches | medium | `SHIP-HOST-BOUNDARY-PERMISSION-ALLOW-EXPANDED` |

`dontAsk` removes prompts, but by refusing what no allow rule permits, not by
running it; this repository's own rater harness sets it to confine a session.
A value is rated the same whichever settings file sets it: `bypassPermissions`,
`auto` and `skipDangerousModePermissionPrompt` in a project file are rated as
though they take effect, as the inventory already lists them, because a static
audit cannot see whether the installed client predates the release that
ignores them there (see [Local-static audit scope](#local-static-audit-scope)).
A `medium` violation stays in the graded review band, so the coding agent is
routed to `verify` and the pull request still goes to a human. A rating is of
the value, not of the change: whether one mode is wider than the one it
replaced is not modelled, so every value a change sets is reviewed, and a
row's `⚠` still marks every added or changed mode. Moving a value between
`permissions` and the top level sets it too, in either direction: the
inventory reads a setting from either place, but Claude Code documents
`defaultMode` under `permissions` and `enableAllProjectMcpServers` at the top
level, so moving a top-level `defaultMode: bypassPermissions` into
`permissions` turns the mode on without changing its value, and `check` blocks
it. Its grant is the same value on both sides, so `diff`, `verify` and the
`check` rows show no row for the move; the violation, and `verify`'s finding,
is its record. Removing a setting raises nothing of its own, as removing
`defaultMode` never did; the file is still a protected surface and the removal
is still a row. A host-boundary policy that raises either rule above its
default raises these violations with it; none can lower them.

`enabledMcpjsonServers` is read as one grant per server name, so approving one
more server is one `high` row. An entry that names no server — an object, a
number, a blank string — is kept whole as its own `high` grant, row and
violation, like a mode Claude Code does not document, rather than dropped. A
violation's evidence carries the value its grant publishes, with credentials
redacted, cut to at most 200 characters. `disabledMcpjsonServers` is not read: a change
to it is still an unknown key. A setting also set under `permissions` is read
there only, so a top-level copy beside it stays an unknown key, exactly as the
inventory ignores it. Codex, Cursor and VS Code settings keep their own
readers' ratings; their rows name the setting and value too.

When host inventory fails, `violations[].evidence.recovery` carries the observed
read phase, reason and source, plus configured limits when a resource bound is
known. The violation title and control explanation name the failed operation;
its recommendation names the input to restore before rerunning. Read failures,
directory inventory failures and final snapshot-validation failures remain
distinct. A final validation failure means the read could not be confirmed as
coherent; it does not by itself establish concurrent modification as the cause.
When the reader typed that failure, the recovery also carries `entry`, the
repository-relative entry it was checking, as a bounded, redacted label of the
spelling the reader already held, and `observation`: `identity_mismatch`,
`entries_changed`, `kind_changed` or `root_changed` when the reader saw that
entry differ from what was read (an entry reported no longer there is
`identity_mismatch`), or `inspection_unavailable` when it could not inspect the
entry, which claims no change. `source` stays the read root, because
the failure discards every read under it. Without a typed failure, neither field
is present.
Existing inventory issue kinds and control permissions are unchanged. Older
snapshots without these private reader facts keep their generic recovery route.

Recovery text and paths are redacted and bounded to 512 characters. Raw
filesystem exception text and source contents are never copied into this
recovery evidence. Configured limits describe the bounds the failed operation
ran under, not a measured amount by which a particular bound was exceeded.
Failed runs never retry automatically or authorize continuation. Only an
explicit new valid run can replace the stop under the current-control protocol.

For inventory and drift, parse host-grants v0.2. An incomplete inventory cannot
be acknowledged as a baseline. A v0.1 baseline, scope mismatch, or incomplete
comparison is `incomparable`; `--fail-on-drift` exits 20 for both drift and
incomparability.
