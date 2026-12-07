# Any Coding Agent

Compact control guide for coding agents **without** a named integration —
Cline, Windsurf, Devin, Aider, OpenHands, or anything else that can run a
shell command or speak MCP. The named guides ([`codex.md`](codex.md),
[`claude-code.md`](claude-code.md), [`cursor.md`](cursor.md)) add
harness-specific hooks and skills; everything below works with none of that
installed.

## Force agent mode

Agent mode auto-enables only inside known harnesses (Claude Code exports
`CLAUDECODE=1`, Cursor exports `CURSOR_TRACE_ID`). In any other harness,
export the override so errors carry structured `next_action` /
`next_actions` payloads instead of prose:

```bash
export AGENTS_SHIPGATE_AGENT_MODE=1
```

`AGENTS_SHIPGATE_AGENT_MODE=0` forces it off.

## The control loop

Before reporting an agent-capability change complete, run the local boundary
check and parse the single stdout JSON object
(`shipgate.agent_boundary_result/v3`):

```bash
shipgate check --agent codex --workspace . --format agent-boundary-json
```

`--agent codex` is the generic profile; use it when your harness has no named
profile. Switch on `control.state`; follow `control.next_action`,
`control.allowed_next_commands`, and `control.human_review`. Treat `decision`
as diagnostic context only. Never infer a
control decision from prose, Markdown, or PR comments.

`check` is boundary-only. If your diff adds dynamic, undeclared, or ambiguous
tool capability, `control.state` requires verification; run the verifier:

```bash
agents-shipgate verify --workspace . --config shipgate.yaml \
  --ci-mode advisory --format json
```

Then read, in order: `agents-shipgate-reports/agent-handoff.json` first
(`control.state`, then `gate.merge_verdict`), `verifier.json` as the
authoritative control substrate, and
`report.json.release_decision.decision` as the release gate. For committed
PR refs add `--base origin/main --head HEAD`; make the base ref available
first because `verify` never fetches.

Before changing host grants (MCP servers, permission rules, hooks), capture
the inventory:

```bash
shipgate audit --host --json --out agents-shipgate-reports/host-grants.json
```

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success; the gate did not fail (with no `fail_on` in effect, advisory mode exits `0` on every decision, `blocked` included) |
| `2` | Configuration or usage error (manifest missing or invalid, an option or argument rejected) |
| `3` | Input parse error (file missing, malformed, path traversal blocked, file too large) |
| `4` | Other Agents Shipgate error |
| `5` | A requested write was refused and nothing was written (`apply-patches` only) |
| `6` | Baseline integrity failure: `baseline verify --strict` reported `SHIP-BASELINE-INTEGRITY-MISMATCH` (the baseline is not backed by its audit log); no other command exits `6` |
| `20` | Gate failure: a blocker or finding matched `fail_on` (either mode), or strict mode saw a `blocked` or `insufficient_evidence` decision, a semantic, binding or policy evidence gap, or a `blocks_release` finding; elsewhere, `skill lint`/`security`/`review` on a `fail_on` match, `fixture verify` or `fixture run` on a fixture that differs from its golden or recorded expectation, `org status` on a governance violation, and an opt-in gate flag such as `audit --host --drift --fail-on-drift` that found a violation |

Any other code is outside the contract. Exit `1` means the run ended on an uncaught internal error (a traceback, which is a bug to report) or was interrupted. The full rule for each code: [STABILITY.md § Exit codes](../../STABILITY.md#exit-codes).

## No shell? Use the MCP server

If your harness prefers MCP tools over shell commands, install the `[mcp]`
extra and register the read-only stdio server (`agents-shipgate mcp-serve`).
It exposes `shipgate.check`, `shipgate.preflight`, `shipgate.explain`,
`shipgate.capabilities`, and `shipgate.handoff` — the same engine, no shell.
See [`../mcp-server.md`](../mcp-server.md).

## Forbidden shortcuts

Regardless of harness: do not suppress findings (`checks.ignore`), lower
severities, expand baselines or waivers, fabricate action-effect /
action-authority / approval / idempotency / confirmation evidence, weaken
`shipgate.yaml` or agent instructions, or
remove Shipgate CI to make a verdict pass. Trust-root and boundary checks
are suppression-immune; the cheapest reward-hack is also the most visible
one.

## Report friction

If a verdict looked wrong (false positive, missed capability, unclear
`control.next_action`) or an adapter could not see your framework, export a
locally redacted feedback bundle and attach it to an issue:

```bash
agents-shipgate feedback export \
  --from agents-shipgate-reports/verifier.json --redact \
  --out shipgate-feedback.json
```

Issue template:
<https://github.com/ThreeMoonsLab/agents-shipgate/issues/new?template=agent_feedback.yml>
— never attach unredacted reports.
