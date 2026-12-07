# Docs Index

A single entry point for human readers and AI agents walking the `docs/` tree.

**Start here.** A human evaluating one change wants
[`quickstart.md`](quickstart.md) — one review end to end on a committed sample,
including which build provides which commands. A coding agent wants
[`../AGENTS.md`](../AGENTS.md) and [`agents/README.md`](agents/README.md). The
repository [`README.md`](../README.md) is the landing page that routes to both.

[Three constructed host-review examples](examples/host-review/README.md) show
shell permissions, a remote MCP declaration and workflow token permissions,
with exact Git histories and captured output from released 1.1.0. The asset
bundle includes a short demo and transcript; publication and reader observations
remain separate, pending work.

## Concepts

- [`overview.md`](overview.md) — one-page summary for developers, reviewers, and AI agents
- [`concepts.md`](concepts.md) — tool-use readiness in depth (the seven dimensions)
- [`mental-model.md`](mental-model.md) — the 5-minute model: one engine, one verdict, every artifact a projection; who reads what and what agents cannot cheat
- [`report-v1-consolidation-rc.md`](report-v1-consolidation-rc.md) — proposal to regroup the report's top level by reader and freeze v1.0 (no behavior change yet)
- [`hosted-plane-design.md`](hosted-plane-design.md) — design boundary for a future optional hosted product over local attestations/registry rows; the gate stays local
- [`mcp-governance.md`](mcp-governance.md) — the two MCP surfaces (agent tool exports vs coding-agent host grants) and the `SHIP-HOST-BOUNDARY-*` checks
- [`host-boundary-support.md`](host-boundary-support.md) — exact static Codex/Claude Code/Cursor/VS Code/GitHub support and scope matrix
- [`mcp-server.md`](mcp-server.md) — optional local MCP server mode (`mcp-serve`): read-only `shipgate.check`, `shipgate.preflight`, `shipgate.explain`, and `shipgate.capabilities`
- [`organization.md`](organization.md) — local-first organizational governance: policy-pack pins, exception hygiene, host-grant drift, attestations, and registry reporting
- [`control-evidence.md`](control-evidence.md) — `registry report --control-map`: an audit-window evidence extract per framework item (rows, counts, gaps) with the ledger lines that recompute it; [`control-maps/aiuc-1.yaml`](control-maps/aiuc-1.yaml) is the first map
- [`post-approval-monitoring.md`](post-approval-monitoring.md) — record each scheduled `audit --host --drift` and `capability diff` comparison as a ledger row, report drift and gaps with `registry report --drift`, and what one observation does not establish
- [`category.md`](category.md) — what an "agent release gate" is, in product terms
- [`glossary.md`](glossary.md) — category vocabulary
- [`ai-search-summary.md`](ai-search-summary.md) — human-readable summary for AI search and coding agents
- [`design-partners.md`](design-partners.md) — early design partner criteria and contact path
- [`design-partner-verifier-pilot.md`](design-partner-verifier-pilot.md) — runbook for the design-partner cohort: the two routes under test, the denominators, what counts as reviewer-understood first value, and the pre-registered continue/narrow/stop rule
- [`design-partner-pilot-results.md`](design-partner-pilot-results.md) — the public aggregate ledger for that experiment: denominators, dated enrollment shortfall, reproduced blockers, and the standing decision
- [`architecture.md`](architecture.md) — codebase layout for new contributors
- [`decisions.md`](decisions.md) — current accepted-decision index, superseded v0.1 defaults and explicit implementation obligations before the v1.0 freeze
- [`engineering/ai-coding-workflow-verifier.md`](engineering/ai-coding-workflow-verifier.md) — canonical engineering guide and roadmap for making Agents Shipgate the deterministic verifier inside AI coding workflows
- [`engineering/insufficient-evidence-cold-start.md`](engineering/insufficient-evidence-cold-start.md) — proposed design for getting first-adoption repos out of a standing `insufficient_evidence` verdict on every turn
- [`engineering/host-authenticated-approval-receipts.md`](engineering/host-authenticated-approval-receipts.md) — proposed design for in-session approval receipts a host attests, and the record of why the unsigned version was rejected
- [`engineering/next-application-reader.md`](engineering/next-application-reader.md) — proposed decision on the next `diff --application` reader after the OpenAI Agents SDK and Google ADK, from a judged sample of which frameworks pull requests titled as agent tool changes use
- [`agent-native-merge-contract.md`](agent-native-merge-contract.md) — the agent-native protocol map: the eight merge contracts, each mapped to the artifact that implements it
- [`product-hardening-gap-closure.md`](product-hardening-gap-closure.md) — closure map for the root dogfood gate, governance case catalog, policy-pack tests, trace contract, and runtime-inventory boundary
- [`agent-workflow-evidence.md`](agent-workflow-evidence.md) — local Agent Workflow Evidence and AgentTraceEvent contract for replayable verifier scenarios
- [`capability-standard.md`](capability-standard.md) — stable static capability lock/diff standard for external integrations and research
- [`capability-payload.md`](capability-payload.md) — the frozen `shipgate.capability_payload/v1` payload shared by the exported capability delta and the committed capability state, and `v2`, which adds each tool's definition digests; one payload, two views, one subject per row
- [`capability-delta-attestation.md`](capability-delta-attestation.md) — the capability delta published as a standalone in-toto attestation any consumer can verify without running Agents Shipgate; predicate type, subject binding, and the reference verifier
- [`passed-verdict-contract.md`](passed-verdict-contract.md) — evidence-backed static meaning of `passed`, semantic gap routing, and 0.15 migration
- [`governance-benchmark.md`](governance-benchmark.md) — stable research benchmark for evaluating agent governance behavior
- [`manifest-v0.1.md`](manifest-v0.1.md) — manifest schema in prose form
- [`trust-model.md`](trust-model.md) — what the scanner does and doesn't do
- [`baseline.md`](baseline.md) — baseline workflow
- [`framework-adapter-checklist.md`](framework-adapter-checklist.md) — checklist for adding static framework adapters
- [`mcp-registration-idioms.md`](mcp-registration-idioms.md) — the 30-server survey behind the built-in MCP registration-idiom registry: which shapes ship, what the reader excludes, and why an export still wins
- [`distribution-surfaces.md`](distribution-surfaces.md) — every surface this engine is published through, what each one claims, and the test that proves it; the registry a new surface has to be added to
- [`determinism-boundary.md`](determinism-boundary.md) — generated coverage matrix: what each input can establish per declaration shape, the extraction-confidence ceiling it reaches, and what that ceiling means for a verdict

## Reference

- [JSON Schema index](schemas.md) — current generated schemas, their producers, and documentation
- [`checks.md`](checks.md) — full check catalog (human-readable)
- [`checks.json`](checks.json) — machine-readable check catalog (regenerated each release)
- [`determinism-boundary.json`](determinism-boundary.json) — machine-readable determinism boundary (`shipgate.determinism_boundary/v1`; regenerated from the adapter registry, drift-checked in CI)
- [`manifest-v0.1.json`](manifest-v0.1.json) — JSON Schema for `shipgate.yaml`
- [`report-schema.v1.0.json`](report-schema.v1.0.json) — JSON Schema for `report.json` (current, frozen at `1.0`, superseding `0.43`; emitted reports carry `report_schema_version: "1.0"`. `1.x` is additive-only — see [`report-1-0-contract.md`](report-1-0-contract.md))
- [`report-schema.v0.43.json`](report-schema.v0.43.json) — frozen reference; the last pre-freeze version (privacy-safe `declaration_review` projection for PR verification)
- [`report-schema.v0.42.json`](report-schema.v0.42.json) — frozen reference (`effective_policy.control_pack` names the control pack in force)
- [`report-schema.v0.41.json`](report-schema.v0.41.json) — frozen reference
- [`report-schema.v0.39.json`](report-schema.v0.39.json) — frozen reference (a confirmed declaration whose evidence has since moved re-opens as a `declaration_drift` gap)
- [`report-schema.v0.38.json`](report-schema.v0.38.json) — frozen v0.38 reference; pre-v0.39 reports validate against this
- [`report-schema.v0.37.json`](report-schema.v0.37.json) — frozen reference (added `semantic_coverage.declaration_questions`, the questionnaire projection that says how many declarations a repository still owes)
- [`report-schema.v0.36.json`](report-schema.v0.36.json) — frozen reference (added the `declaration_below_inferred_evidence` gap kind that records a declaration weaker than the evidence observed for it)
- [`report-schema.v0.35.json`](report-schema.v0.35.json) — frozen v0.35 surface-exclusion-ledger reference; pre-v0.36 reports validate against this
- [`report-schema.v0.33.json`](report-schema.v0.33.json) — frozen v0.33 typed policy-evidence reference
- [`report-schema.v0.32.json`](report-schema.v0.32.json) — frozen v0.32 Conductor OSS summary reference; pre-v0.33 reports validate against this
- [`report-schema.v0.31.json`](report-schema.v0.31.json) — frozen v0.31 root-reachable binding reference; pre-v0.32 reports validate against this
- [`report-schema.v0.30.json`](report-schema.v0.30.json) — frozen v0.30 provider-scoped identity reference; pre-v0.31 reports validate against this
- [`report-schema.v0.29.json`](report-schema.v0.29.json) — frozen v0.29 reference schema; pre-v0.30 reports validate against this
- [`report-schema.v0.28.json`](report-schema.v0.28.json) — frozen v0.28 reference schema; pre-v0.29 reports validate against this
- [`report-schema.v0.27.json`](report-schema.v0.27.json) — frozen v0.27 reference schema; pre-v0.28 reports validate against this
- [`report-schema.v0.26.json`](report-schema.v0.26.json) — frozen v0.26 reference schema; pre-v0.27 reports validate against this
- [`report-schema.v0.25.json`](report-schema.v0.25.json) — frozen v0.25 reference schema; pre-v0.26 reports validate against this
- [`verifier-schema.v0.22.json`](verifier-schema.v0.22.json) — current JSON Schema for `verifier.json`, including declaration review in the embedded release decision, the unchanged limits a host comparison names, what each host comparison established, the changed inputs it does not read, and the typed no-base (`base_status: base_unresolved`) and manifest-removed (`diff_status.reason: manifest_removed`) stops
- [`verifier-schema.v0.21.json`](verifier-schema.v0.21.json) — frozen prior reference; the changed inputs a host comparison does not read, without the typed no-base and manifest-removed stops
- [`verifier-schema.v0.20.json`](verifier-schema.v0.20.json) — frozen prior reference; what each host comparison established, without the changed inputs it does not read
- [`verifier-schema.v0.19.json`](verifier-schema.v0.19.json) — frozen prior reference; published by `1.0.0`, without host comparison coverage
- [`verifier-schema.v0.16.json`](verifier-schema.v0.16.json) — frozen prior reference; no inferred structural comparison
- [`verifier-schema.v0.15.json`](verifier-schema.v0.15.json) — frozen verifier reference
- [`verifier-schema.v0.12.json`](verifier-schema.v0.12.json) — frozen v0.12 reference; pre-v0.13 verifier artifacts validate against this
- [`verifier-schema.v0.11.json`](verifier-schema.v0.11.json) — frozen v0.11 reference; pre-v0.12 verifier artifacts validate against this
- [`verifier-schema.v0.8.json`](verifier-schema.v0.8.json) — frozen prior JSON Schema for `verifier.json`
- [`verifier-schema.v0.6.json`](verifier-schema.v0.6.json) — frozen v0.6 reference schema
- [`verifier-schema.v0.5.json`](verifier-schema.v0.5.json) — frozen v0.5 verifier reference
- [`verifier-schema.v0.4.json`](verifier-schema.v0.4.json) — frozen v0.4 verifier reference
- [`verifier-schema.v0.3.json`](verifier-schema.v0.3.json) — frozen v0.3 verifier reference
- [`verifier-schema.v0.2.json`](verifier-schema.v0.2.json) — frozen v0.2 verifier reference
- [`verifier-schema.v0.1.json`](verifier-schema.v0.1.json) — frozen v0.1 verifier reference
- [`verify-run-schema.v5.json`](verify-run-schema.v5.json) — JSON Schema for `verify-run.json`, the deterministic verify-run reproducibility artifact
- [`verify-run-schema.v2.json`](verify-run-schema.v2.json) — frozen verify-run v2 reference
- [`verify-run-schema.v1.json`](verify-run-schema.v1.json) — frozen verify-run v1 reference
- [`human-authorization-schema.v1.json`](human-authorization-schema.v1.json) — current schema family for unsigned requests, externally signed grants, evaluations, and external trust policies
- [`human-authorization-signature-v1.json`](human-authorization-signature-v1.json) — canonical Ed25519 signature interoperability vector
- [`agent-handoff-schema.v9.json`](agent-handoff-schema.v9.json) — current compact verifier handoff schema with authorization provenance
- [`agent-handoff-schema.v8.json`](agent-handoff-schema.v8.json) — frozen prior reference; no inferred structural comparison
- [`agent-handoff-schema.v5.json`](agent-handoff-schema.v5.json) — frozen handoff v5 reference
- [`verification-plan-schema.v1.json`](verification-plan-schema.v1.json) — content-addressed verification subject, inputs, engine requirement, and task plan
- [`verification-unit-result-schema.v1.json`](verification-unit-result-schema.v1.json) — decision-free worker result contract
- [`verification-artifact-manifest-schema.v1.json`](verification-artifact-manifest-schema.v1.json) — content-addressed terminal artifact set
- [`verification-receipt-schema.v1.json`](verification-receipt-schema.v1.json) — terminal request, decision, executor, and artifact closure
- [`current-control-schema.v1.json`](current-control-schema.v1.json) — the atomic pointer naming which control identity is current
- [`agent-control-schema.v1.json`](agent-control-schema.v1.json) — the compact `shipgate.agent_control/v1` control envelope emitted on stdout
- [`agent-handoff-schema.v4.json`](agent-handoff-schema.v4.json) — frozen handoff v4 reference
- [`agent-handoff-schema.v3.json`](agent-handoff-schema.v3.json) — frozen handoff v3 reference
- [`agent-handoff-schema.v2.json`](agent-handoff-schema.v2.json) — frozen handoff v2 reference
- [`agent-result-schema.v3.json`](agent-result-schema.v3.json) — current shared local-check and MCP result schema
- [`agent-boundary-result-schema.v3.json`](agent-boundary-result-schema.v3.json) — current host-neutral JSON Schema for `shipgate check --format agent-boundary-json`
- [`codex-boundary-result-schema.v2.json`](codex-boundary-result-schema.v2.json) — frozen deprecated compatibility projection for `--format codex-boundary-json`
- [`codex-boundary-result-schema.v1.json`](codex-boundary-result-schema.v1.json) — frozen boundary v1 reference
- [`agent-result-schema.v1.json`](agent-result-schema.v1.json) — legacy JSON Schema retained for existing local-agent protocol and MCP surfaces; not emitted by `agents-shipgate verify`
- [`preflight-schema.v0.6.json`](preflight-schema.v0.6.json) — current proactive preflight control schema; `planning_only`, and no permission on any route
- [`preflight-schema.v0.5.json`](preflight-schema.v0.5.json) — frozen prior reference; an empty plan returned the shared `complete`
- [`preflight-schema.v0.4.json`](preflight-schema.v0.4.json) — frozen reference; no inferred structural comparison
- [`policy-pack-schema.v0.4.json`](policy-pack-schema.v0.4.json) — JSON Schema for local policy-pack YAML files (current; selectors are evaluated against typed predicate evidence)
- [`policy-pack-schema.v0.3.json`](policy-pack-schema.v0.3.json) — frozen v0.3 policy-pack reference
- [`policy-pack-schema.v0.2.json`](policy-pack-schema.v0.2.json) — frozen v0.2 policy-pack reference
- [`policy-pack-schema.v0.1.json`](policy-pack-schema.v0.1.json) — frozen v0.1 reference schema for the flat match syntax
- [`attestation-schema.v0.6.json`](attestation-schema.v0.6.json) — JSON Schema for `attestation.json` emitted by `agents-shipgate attest`; verify-run binding, explicit CI event facts, capability-lock/diff summaries with tool-definition digests, policy-pack pin records, and the pull request's approving reviews (`approval`) for cross-repo ledgers
- [`attestation-schema.v0.5.json`](attestation-schema.v0.5.json) — frozen v0.5 attestation reference
- [`attestation-schema.v0.4.json`](attestation-schema.v0.4.json) — frozen v0.4 attestation reference
- [`org-governance-schema.v0.1.json`](org-governance-schema.v0.1.json) — JSON Schema for `agents-shipgate org status --json`; local governance projection, not a release verdict
- [`org-evidence-bundle-schema.v2.json`](org-evidence-bundle-schema.v2.json) — JSON Schema for `agents-shipgate org bundle`; compact CI/ledger ingestion artifact over verifier/report/attestation/org/host-grant evidence, not a release verdict
- [`registry-schema.v0.6.json`](registry-schema.v0.6.json) — JSON Schema for `agents-shipgate registry query --json`, `registry summary --json`, `registry verify --json`, `registry report --bypass --json` and `registry report --drift --json`; rows carry `row_kind`, the attested `approval`, and a drift observation's `observation`
- [`registry-schema.v0.5.json`](registry-schema.v0.5.json) — frozen v0.5 registry reference
- [`control-map-schema.v0.1.json`](control-map-schema.v0.1.json) — JSON Schema for a control map read by `registry report --control-map`
- [`control-evidence-schema.v0.1.json`](control-evidence-schema.v0.1.json) — JSON Schema for `control-evidence.json`, the evidence extract `registry report --control-map` writes; judges no control
- [`registry-schema.v0.4.json`](registry-schema.v0.4.json) — frozen v0.4 registry reference
- [`registry-schema.v0.3.json`](registry-schema.v0.3.json) — frozen v0.3 registry reference
- [`host-grants-inventory-schema.v0.7.json`](host-grants-inventory-schema.v0.7.json) — current typed, redacted, scope-aware host inventory; records the in-tree links a read followed, each workflow step's action reference, and each agent launch and checkout ref a workflow declares, plus hook handlers and MCP package/argument digests
- [`host-grants-inventory-schema.v0.6.json`](host-grants-inventory-schema.v0.6.json) — frozen v0.6 reference
- [`host-grants-inventory-schema.v0.5.json`](host-grants-inventory-schema.v0.5.json) — frozen v0.5 reference
- [`host-grants-inventory-schema.v0.4.json`](host-grants-inventory-schema.v0.4.json) — frozen v0.4 reference
- [`host-grants-inventory-schema.v0.2.json`](host-grants-inventory-schema.v0.2.json) — frozen prior reference; no inferred structural comparison
- [`host-grants-baseline-schema.v0.7.json`](host-grants-baseline-schema.v0.7.json) — current acknowledged host-grant baseline
- [`host-grants-baseline-schema.v0.6.json`](host-grants-baseline-schema.v0.6.json) — frozen v0.6 reference; compared by drift only when it holds no workflow grant
- [`host-grants-baseline-schema.v0.5.json`](host-grants-baseline-schema.v0.5.json) — frozen v0.5 reference; compared by drift only when it holds no workflow grant
- [`host-grants-baseline-schema.v0.4.json`](host-grants-baseline-schema.v0.4.json) — frozen v0.4 reference; compared by drift only when it holds no workflow grant
- [`host-grants-baseline-schema.v0.2.json`](host-grants-baseline-schema.v0.2.json) — frozen prior reference; no inferred structural comparison
- [`host-grants-drift-schema.v0.7.json`](host-grants-drift-schema.v0.7.json) — current comparable/incomparable host-grant drift result
- [`host-grants-drift-schema.v0.6.json`](host-grants-drift-schema.v0.6.json) — frozen v0.6 reference
- [`host-grants-drift-schema.v0.5.json`](host-grants-drift-schema.v0.5.json) — frozen v0.5 reference
- [`host-grants-drift-schema.v0.4.json`](host-grants-drift-schema.v0.4.json) — frozen v0.4 reference
- [`host-grants-drift-schema.v0.2.json`](host-grants-drift-schema.v0.2.json) — frozen prior reference; no inferred structural comparison
- [`host-grants-inventory-schema.v0.1.json`](host-grants-inventory-schema.v0.1.json) — frozen legacy host inventory reference
- [`attestation-schema.v0.3.json`](attestation-schema.v0.3.json) — frozen v0.3 attestation reference
- [`attestation-schema.v0.2.json`](attestation-schema.v0.2.json) — frozen v0.2 attestation reference
- [`attestation-schema.v0.1.json`](attestation-schema.v0.1.json) — frozen v0.1 attestation reference
- [`registry-schema.v0.2.json`](registry-schema.v0.2.json) — frozen v0.2 registry reference
- [`capability-payload-schema.v1.json`](capability-payload-schema.v1.json) — frozen JSON Schema for `shipgate.capability_payload/v1`; the shared payload of the exported delta and the committed state, non-gating
- [`capability-delta-attestation-schema.v1.json`](capability-delta-attestation-schema.v1.json) — frozen JSON Schema for the in-toto statement `verify` writes as `capability-delta-attestation.json`, non-gating
- [`capability-payload-schema.v2.json`](capability-payload-schema.v2.json) — JSON Schema for `shipgate.capability_payload/v2`: v1 plus each tool's definition digests (description, output schema, annotations), non-gating
- [`capability-delta-attestation-schema.v2.json`](capability-delta-attestation-schema.v2.json) — JSON Schema for the v2 statement `verify` writes beside v1 as `capability-delta-attestation.v2.json`, non-gating
- [`capability-lock-schema.v0.9.json`](capability-lock-schema.v0.9.json) — current JSON Schema for `capabilities.lock.json`; carries typed semantic evidence and tool-definition digests, and remains non-gating
- [`capability-lock-schema.v0.8.json`](capability-lock-schema.v0.8.json) — frozen v0.8 reference; a v0.8 lock still loads, and is re-exported before it is compared
- [`capability-lock-schema.v0.7.json`](capability-lock-schema.v0.7.json) — frozen v0.7 reference
- [`capability-lock-schema.v0.6.json`](capability-lock-schema.v0.6.json) — frozen v0.6 reference; a v0.6 lock still loads and is advanced on read
- [`capability-lock-diff-schema.v0.10.json`](capability-lock-diff-schema.v0.10.json) — current JSON Schema for semantic capability-lock diff artifacts, with `definition_changed` rows; remains non-gating
- [`capability-lock-diff-schema.v0.9.json`](capability-lock-diff-schema.v0.9.json) — frozen v0.9 reference
- [`capability-lock-diff-schema.v0.8.json`](capability-lock-diff-schema.v0.8.json) — frozen v0.8 reference
- [`capability-lock-diff-schema.v0.7.json`](capability-lock-diff-schema.v0.7.json) — frozen v0.7 reference
- [`capability-lock-schema.v0.5.json`](capability-lock-schema.v0.5.json) — frozen v0.5 binding-hash reference
- [`capability-lock-diff-schema.v0.6.json`](capability-lock-diff-schema.v0.6.json) — frozen v0.6 diff reference
- [`capability-lock-schema.v0.2.json`](capability-lock-schema.v0.2.json) — frozen v0.2 capability-lock reference
- [`capability-lock-diff-schema.v0.3.json`](capability-lock-diff-schema.v0.3.json) — frozen v0.3 capability-lock-diff reference
- [`capability-lock-schema.v0.1.json`](capability-lock-schema.v0.1.json) — frozen experimental reference for old capability lock and diff artifacts; `capability diff` still accepts old lock inputs
- [`governance-benchmark-catalog-schema.v0.2.json`](governance-benchmark-catalog-schema.v0.2.json) — stable JSON Schema for `benchmark/agent-pr-governance/cases.yaml`; an eval substrate, not a release gate
- [`governance-benchmark-result-schema.v0.2.json`](governance-benchmark-result-schema.v0.2.json) — stable JSON Schema for governance benchmark result artifacts emitted by `scripts/run_governance_benchmark.py`; non-gating and not part of `report.json`
- [`governance-benchmark-result-schema.v0.1.json`](governance-benchmark-result-schema.v0.1.json) — frozen experimental benchmark result reference
- [`agent-trace-event-schema.v0.1.json`](agent-trace-event-schema.v0.1.json) — JSON Schema for local, opt-in AgentTraceEvent records used by Agent Workflow Evidence
- [`agent-workflow-evidence-bundle-schema.v0.1.json`](agent-workflow-evidence-bundle-schema.v0.1.json) — JSON Schema for local, opt-in replay bundles that combine verifier artifacts, trace files, and expected governance outcomes
- [`scenario-schema.v0.1.json`](scenario-schema.v0.1.json) — JSON Schema for the workflow-evidence `scenario.json` emitted by `agents-shipgate feedback capture`
- [`privacy.md`](privacy.md), [`terms.md`](terms.md), and [`report-sensitive-fields.json`](report-sensitive-fields.json) — Codex plugin privacy/terms, redaction behavior, and report sensitive-field inventory
- [`agent-action-guide.md`](agent-action-guide.md) — per-category recipe for what to do with a finding (canonical fix per check category, last-resort suppression rules)
- [`upstream-integrations.md`](upstream-integrations.md) — per-framework 60-second drop-in for adding Shipgate to an existing project (OpenAI Agents SDK, LangChain, CrewAI, ADK, MCP-only, OpenAPI-only, OpenAI Messages API, Anthropic Messages API)
- [`report-schema.v0.24.json`](report-schema.v0.24.json) — frozen v0.24 reference schema; pre-v0.25 reports validate against this
- [`report-schema.v0.23.json`](report-schema.v0.23.json) — frozen v0.23 reference schema; pre-v0.24 reports validate against this
- [`report-schema.v0.22.json`](report-schema.v0.22.json) — frozen v0.22 reference schema; pre-v0.23 reports validate against this
- [`report-schema.v0.21.json`](report-schema.v0.21.json) — frozen v0.21 reference schema; pre-v0.22 reports validate against this
- [`report-schema.v0.20.json`](report-schema.v0.20.json) — frozen v0.20 reference schema; pre-v0.21 reports validate against this
- [`report-schema.v0.19.json`](report-schema.v0.19.json) — frozen v0.19 reference schema; pre-v0.20 reports validate against this
- [`report-schema.v0.18.json`](report-schema.v0.18.json) — frozen v0.18 reference schema; pre-v0.19 reports validate against this
- [`report-schema.v0.17.json`](report-schema.v0.17.json) — frozen v0.17 reference schema; pre-v0.18 reports validate against this
- [`report-schema.v0.16.json`](report-schema.v0.16.json) — frozen v0.16 reference schema; pre-v0.17 reports validate against this
- [`report-schema.v0.15.json`](report-schema.v0.15.json) — frozen v0.15 reference schema; pre-v0.16 reports validate against this
- [`report-schema.v0.14.json`](report-schema.v0.14.json) — frozen v0.14 reference schema; pre-v0.15 reports validate against this
- [`report-schema.v0.13.json`](report-schema.v0.13.json) — frozen v0.13 reference schema; pre-v0.14 reports validate against this
- [`report-schema.v0.12.json`](report-schema.v0.12.json) — frozen v0.12 reference schema; pre-v0.13 reports validate against this
- [`report-schema.v0.11.json`](report-schema.v0.11.json) — frozen v0.11 reference schema; pre-v0.12 reports validate against this
- [`report-schema.v0.10.json`](report-schema.v0.10.json) — frozen v0.10 reference schema; pre-v0.11 reports validate against this
- [`report-schema.v0.9.json`](report-schema.v0.9.json) — frozen v0.9 reference schema; pre-v0.10 reports validate against this
- [`report-schema.v0.8.json`](report-schema.v0.8.json) — frozen v0.8 reference schema; pre-v0.9 reports validate against this
- [`report-schema.v0.7.json`](report-schema.v0.7.json) — frozen v0.7 reference schema; pre-v0.8 reports validate against this
- [`report-schema.v0.6.json`](report-schema.v0.6.json) — frozen v0.6 reference schema; pre-v0.7 reports validate against this
- [`packet-schema.v0.18.json`](packet-schema.v0.18.json) — JSON Schema for the Release Evidence Packet (current; emitted packets add exhaustive base-vs-head declaration review while the PR comment remains attention-only)
- [`packet-schema.v0.17.json`](packet-schema.v0.17.json) — frozen packet reference
- [`packet-schema.v0.15.json`](packet-schema.v0.15.json) — frozen v0.15 reference; pre-v0.16 packets validate against this
- [`packet-schema.v0.14.json`](packet-schema.v0.14.json) — frozen v0.14 declaration-questionnaire packet reference; pre-v0.15 packets validate against this
- [`packet-schema.v0.11.json`](packet-schema.v0.11.json) — frozen v0.11 typed policy-evidence packet reference
- [`packet-schema.v0.10.json`](packet-schema.v0.10.json) — frozen v0.10 binding-aware packet reference
- [`packet-schema.v0.9.json`](packet-schema.v0.9.json) — frozen v0.9 reference packet schema; pre-v0.10 packets validate against this
- [`packet-schema.v0.8.json`](packet-schema.v0.8.json) — frozen v0.8 reference packet schema; pre-v0.9 packets validate against this
- [`packet-schema.v0.7.json`](packet-schema.v0.7.json) — frozen v0.7 reference packet schema; pre-v0.8 packets validate against this
- [`packet-schema.v0.6.json`](packet-schema.v0.6.json) — frozen v0.6 reference packet schema; pre-v0.7 packets validate against this
- [`packet-schema.v0.5.json`](packet-schema.v0.5.json) — frozen v0.5 reference packet schema; pre-v0.6 packets validate against this
- [`packet-schema.v0.4.json`](packet-schema.v0.4.json) — frozen v0.4 reference packet schema
- [`packet-schema.v0.3.json`](packet-schema.v0.3.json) — frozen v0.3 reference packet schema
- [`category.md`](category.md) — what an "agent release gate" is, in product terms

## Examples

- [`examples.md`](examples.md) — narrative tour of sample agents and CI recipes
- [`../examples/golden-prs/`](../examples/golden-prs/) — end-to-end advisory PR examples for humans and coding agents
- [`incidents/`](incidents/) — three replayable public-incident shapes, an honest expected-fail, and the response-article template
- [`manifest-v0.1.example.minimal.yaml`](manifest-v0.1.example.minimal.yaml) — smallest valid manifest
- [`manifest-v0.1.example.full.yaml`](manifest-v0.1.example.full.yaml) — every section populated
- [`examples/capability-fact.v0.2.example.json`](examples/capability-fact.v0.2.example.json) — capability-standard v0.2 fact with normalized semantic evidence
- [`examples/capability-payload.v1.state.example.json`](examples/capability-payload.v1.state.example.json) — worked `view: state` capability payload, generated from `samples/ai_generated_refund_pr`
- [`examples/capability-payload.v1.delta.example.json`](examples/capability-payload.v1.delta.example.json) — worked `view: delta` capability payload for the same sample's one-added-tool PR
- [`examples/capability-delta-attestation.v1.example.json`](examples/capability-delta-attestation.v1.example.json) — the same delta wrapped as an in-toto statement; the file `tools/verify-capability-delta.py` is demonstrated against
- [`examples/capability-payload.v2.state.example.json`](examples/capability-payload.v2.state.example.json), [`examples/capability-payload.v2.delta.example.json`](examples/capability-payload.v2.delta.example.json) and [`examples/capability-delta-attestation.v2.example.json`](examples/capability-delta-attestation.v2.example.json) — the same three, in v2
- [`examples/capability-lock.v0.5.example.json`](examples/capability-lock.v0.5.example.json) — current deterministic capability lock example
- [`examples/capability-lock-diff.v0.6.example.json`](examples/capability-lock-diff.v0.6.example.json) — current semantic capability-lock diff example
- [`../samples/`](../samples/) — runnable fixtures
- [`../samples/_anti_patterns/`](../samples/_anti_patterns/) — manifests that intentionally fail validation

## Workflows

- [`quickstart.md`](quickstart.md) — **the human entry path**: one review end to end on a committed sample — which build you get, what the change added, why the top result matters, what was not established, and who owns the next action; then the two adoption routes, advisory CI, and the second PR
- [`faq.md`](faq.md) — common questions, AI-search-friendly
- [`integrations.md`](integrations.md) — CI/CD integration recipes (GitHub Actions, GitLab CI, CircleCI, Jenkins snippet)
- [`troubleshooting.md`](troubleshooting.md) — error messages → fixes
- [`distribution.md`](distribution.md) — release process and SBOM/signature verification
- [`release-runbook.md`](release-runbook.md) — cutting a tag: mandatory rehearsal, the two-job publication transaction, provenance bindings, and the recovery path when PyPI succeeds but finalization fails
- [`release-evidence-policy-decision.md`](release-evidence-policy-decision.md) — the approved release evidence bar: the 38-case `pre_1_0` policy for `0.x` tags, the 80-case `beta` policy from 1.0 on, and the promotion path between them (decided 2026-08-29, #341; amended 2026-09-04, #520)
- [`release-evidence-policy-decision.md`](release-evidence-policy-decision.md) § Amendment 2 — the unqualified preview channel: the admissibility finding, the five conditions it holds under, and what would have made it inadmissible (decided 2026-09-02, #491)
- [`changelog/1.3.0.md`](changelog/1.3.0.md) — the full reviewed prose for every 1.3.0 change, and the release's application review count; `CHANGELOG.md` carries the one-line-per-change release note
- [`changelog/1.2.0.md`](changelog/1.2.0.md) — the full reviewed prose for every 1.2.0 change; `CHANGELOG.md` carries the one-line-per-change release note
- [`changelog/1.1.0.md`](changelog/1.1.0.md) — the full reviewed prose for every 1.1.0 change; `CHANGELOG.md` carries the one-line-per-change release note
- [`changelog/1.0.0.md`](changelog/1.0.0.md) — the full reviewed prose for every 1.0.0 change made after the `0.16.0` section was cut; `CHANGELOG.md` carries the one-line-per-change release note
- [`changelog/0.16.0.md`](changelog/0.16.0.md) — the full reviewed prose for every 0.16.0 change; `CHANGELOG.md` carries the one-line-per-change release note
- [`decisions.md`](decisions.md) — architectural decisions

## For agents

- [`agents/README.md`](agents/README.md) — compact entry point for coding agents: discovery, local control, PR verify, and redacted feedback
- [`agents/protocol.md`](agents/protocol.md) — normative local control protocol for `shipgate check --format agent-boundary-json`
- [`agent-recipes.md`](agent-recipes.md) — copy-pasteable AI-agent workflows for verify-first PRs and first adoption (`detect → init → scan → apply-patches`)
- [`agent-contract-current.md`](agent-contract-current.md) — current statement of which `report.json` fields agents and CI integrations should read
- [`report-reading-for-agents.md`](report-reading-for-agents.md) — reader's primer for `report.json`; walks the file in the order a new consumer should read it
- [`agent-autofix-boundary.md`](agent-autofix-boundary.md) — what an agent may do mechanically vs. what must defer to a human reviewer
- [`autofix-policy.md`](autofix-policy.md) — which findings are safe to apply, which need review, and how `apply-patches --confidence` filters them
- [`diagnostics.md`](diagnostics.md) — ranked next-action diagnostics surfaced by `detect`, `doctor`, and structured-error JSON
- [`target-repo-agent-snippets.md`](target-repo-agent-snippets.md) — copyable `AGENTS.md`, Codex skill, `CLAUDE.md`, Cursor, PR template, and advisory workflow snippets for downstream repos
- [`agents/use-with-claude-code.md`](agents/use-with-claude-code.md) — install the `/shipgate` slash command and `agents-shipgate` skill in your agent project
- [`agents/use-with-codex.md`](agents/use-with-codex.md) — install the canonical `AGENTS.md` snippet and repo-scoped Codex skill
- [`agents/use-with-cursor.md`](agents/use-with-cursor.md) — drop the auto-attach `.cursor/rules/agents-shipgate.mdc` rule in for Cursor
- [`agent-adoption-harness.md`](agent-adoption-harness.md) — manual protocol for measuring whether coding agents discover and use Shipgate
- [`minimal-real-configs.md`](minimal-real-configs.md) — framework-by-framework references to the smallest working manifest
- [`../AGENTS.md`](../AGENTS.md) — agent-facing instructions
- [`../CLAUDE.md`](../CLAUDE.md) — Claude Code-specific notes
- [`../STABILITY.md`](../STABILITY.md) — what won't break across `0.x`
- [`../prompts/`](../prompts/) — reusable prompts
- [`../llms.txt`](../llms.txt) — AI-readable project summary
- [`ai-search-summary.md`](ai-search-summary.md) — prose companion to `llms.txt`
- [`../.well-known/agents-shipgate.json`](../.well-known/agents-shipgate.json) — discovery metadata

- [Instruction structure and review routing](engineering/instruction-structure-boundary.md) — supported profiles, edit-hook behavior and legacy evidence migration.
