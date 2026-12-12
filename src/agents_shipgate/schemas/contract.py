"""Runtime contract metadata for local agent consumers."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from agents_shipgate import __version__
from agents_shipgate.schemas.agent_boundary import (
    AGENT_BOUNDARY_RESULT_SCHEMA_VERSION,
)
from agents_shipgate.schemas.agent_control_envelope import (
    AGENT_CONTROL_ENVELOPE_BUDGET_BYTES,
    AGENT_CONTROL_ENVELOPE_SCHEMA_PATH,
    AGENT_CONTROL_ENVELOPE_SCHEMA_VERSION,
)
from agents_shipgate.schemas.agent_handoff import (
    AGENT_HANDOFF_SCHEMA_PATH,
    AGENT_HANDOFF_SCHEMA_VERSION,
)
from agents_shipgate.schemas.attestation import ATTESTATION_SCHEMA_VERSION
from agents_shipgate.schemas.capabilities import (
    CAPABILITY_LOCK_DIFF_SCHEMA_VERSION,
    CAPABILITY_LOCK_SCHEMA_VERSION,
    CAPABILITY_STANDARD_VERSION,
)
from agents_shipgate.schemas.capability_attestation import (
    CAPABILITY_DELTA_ATTESTATION_SCHEMA_PATH,
    CAPABILITY_DELTA_ATTESTATION_SCHEMA_VERSION,
    CAPABILITY_DELTA_PREDICATE_TYPE,
)
from agents_shipgate.schemas.capability_attestation_v2 import (
    CAPABILITY_DELTA_ATTESTATION_V2_SCHEMA_PATH,
    CAPABILITY_DELTA_ATTESTATION_V2_SCHEMA_VERSION,
    CAPABILITY_DELTA_PREDICATE_TYPE_V2,
)
from agents_shipgate.schemas.capability_payload import (
    CAPABILITY_PAYLOAD_SCHEMA_PATH,
    CAPABILITY_PAYLOAD_SCHEMA_VERSION,
)
from agents_shipgate.schemas.capability_payload_v2 import (
    CAPABILITY_PAYLOAD_V2_SCHEMA_PATH,
    CAPABILITY_PAYLOAD_V2_SCHEMA_VERSION,
)
from agents_shipgate.schemas.codex_boundary_result import (
    CODEX_BOUNDARY_RESULT_SCHEMA_VERSION,
)
from agents_shipgate.schemas.current_control import (
    CURRENT_CONTROL_SCHEMA_PATH,
    CURRENT_CONTROL_SCHEMA_VERSION,
)
from agents_shipgate.schemas.diff_versions import (
    APPLICATION_COMPARISON_SCHEMA_PATH,
    APPLICATION_COMPARISON_SCHEMA_VERSION,
    CAPABILITY_DIFF_SCHEMA_PATH,
    CAPABILITY_DIFF_SCHEMA_VERSION,
)
from agents_shipgate.schemas.exit_codes import exit_code_policy
from agents_shipgate.schemas.governance_benchmark import (
    GOVERNANCE_BENCHMARK_CATALOG_SCHEMA_VERSION,
    GOVERNANCE_BENCHMARK_RESULT_SCHEMA_VERSION,
)
from agents_shipgate.schemas.host_grants import (
    HOST_GRANTS_BASELINE_SCHEMA_VERSION,
    HOST_GRANTS_DRIFT_SCHEMA_VERSION,
    HOST_GRANTS_INVENTORY_SCHEMA_VERSION,
)
from agents_shipgate.schemas.human_authorization import (
    HUMAN_AUTHORIZATION_EVALUATION_SCHEMA_VERSION,
    HUMAN_AUTHORIZATION_REQUEST_SCHEMA_VERSION,
    HUMAN_AUTHORIZATION_SCHEMA_PATH,
    HUMAN_AUTHORIZATION_SCHEMA_VERSION,
    HUMAN_AUTHORIZATION_TRUST_POLICY_ACCOUNT_PATH,
    HUMAN_AUTHORIZATION_TRUST_POLICY_SCHEMA_VERSION,
)
from agents_shipgate.schemas.human_review_decision import (
    HUMAN_REVIEW_DECISION_SCHEMA_PATH,
    HUMAN_REVIEW_DECISION_SCHEMA_VERSION,
    HUMAN_REVIEW_EVALUATION_SCHEMA_VERSION,
)
from agents_shipgate.schemas.human_review_request import (
    HUMAN_REVIEW_REQUEST_SCHEMA_PATH,
    HUMAN_REVIEW_REQUEST_SCHEMA_VERSION,
)
from agents_shipgate.schemas.org_evidence_bundle import ORG_EVIDENCE_BUNDLE_SCHEMA_VERSION
from agents_shipgate.schemas.packet import EvidencePacket
from agents_shipgate.schemas.preflight import PREFLIGHT_SCHEMA_VERSION
from agents_shipgate.schemas.registry import REGISTRY_SCHEMA_VERSION
from agents_shipgate.schemas.report import ReadinessReport
from agents_shipgate.schemas.verification_identity import (
    VERIFICATION_ARTIFACT_MANIFEST_SCHEMA_VERSION,
    VERIFICATION_PLAN_SCHEMA_VERSION,
    VERIFICATION_RECEIPT_SCHEMA_VERSION,
    VERIFICATION_UNIT_RESULT_SCHEMA_VERSION,
)
from agents_shipgate.schemas.verifier import VerifierArtifact
from agents_shipgate.schemas.verify_run import VERIFY_RUN_SCHEMA_VERSION

# v20 published the current-control pointer and the refresh protocol; v21 adds
# action-scoped ``control.permissions`` and the ``review_publishable`` state;
# v22 publishes the compact ``shipgate.agent_control/v1`` control envelope;
# v23 spells every emitted command for the invocation that produced it and adds
# the ``executable``/``args`` pair to ``next_actions[]``.
#
# v23 carries a version because ``NextAction`` is published with
# ``extra="forbid"``: two new properties are *not* additive for a consumer
# validating against the v22 shape, even though they are optional. They are
# omitted rather than emitted as ``null``, so an action that cannot carry an
# argv is unchanged on the wire.
#
# v24 rolls the control envelope across the setup commands (#323): ``detect``,
# ``init``, and ``doctor`` publish ``shipgate.agent_control/v1`` under
# ``decision_source: "setup"``, with new ``operation`` values and closed
# per-source ``decision`` vocabularies.
#
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21, and this time the argument is
# about the type rather than about which code paths run. The ``AgentControl``
# union is byte-identical to v21: a typed ``edit`` action was added and then
# removed, because that union is embedded by six durable published schemas —
# verifier, agent-handoff, preflight, agent-result, agent-boundary-result, and
# verify-run — so widening it widened all six under unchanged identifiers, and
# five of those artifacts carry no ``contract_version`` for a consumer holding a
# stored payload to disambiguate with.
#
# What v24 does widen is ``shipgate.agent_control/v1`` itself, which is emitted
# on stdout and never written as an artifact. There are no stored envelopes to
# disambiguate, and its new operations cannot appear in any artifact a v21
# consumer holds.
#
# v25 adds one route to that same envelope: ``next_action.kind:
# confirm_declarations`` on ``verify``'s coding-agent route, carrying the
# declaration questions this run can have an agent draft and the ones it
# cannot, each tagged ``authorable_by`` (#410 §D). The underlying
# ``AgentControl`` is again byte-identical — the control holds the step as the
# ``repair`` command it truthfully is, and the envelope publishes the richer
# form, exactly as ``edit`` does for setup — so
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21 for the third time and for
# the same reason.
#
# v27 finishes the v24 rollout on the stream v24 left out. ``detect``, ``init``
# and ``doctor`` publish ``shipgate.agent_control/v1`` on **every** agent-mode
# error line, not only the two ``doctor`` routes that already carried one — so
# whether an envelope-only caller can route no longer depends on which setup
# command failed and on which of its failures. Nothing is removed:
# ``next_action`` and ``next_actions[]`` are unchanged on those lines. The one
# stated exception is the shared ``--workspace`` refusal, which fires before a
# workspace exists and therefore has no setup subject to compute an identity
# against.
#
# ``AgentControl`` and ``shipgate.agent_control/v1`` are both byte-identical to
# v26 — the same envelope reaches one more place — so
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21 for the fourth time.
#
# v28 publishes the capability delta as a standalone, versioned attestation
# (#470). ``verify`` writes
# ``agents-shipgate-reports/capability-delta-attestation.json`` — an in-toto
# Statement whose predicate carries the frozen
# ``shipgate.capability_payload/v1`` delta — and the contract now names the
# predicate type, the two schema versions and the artifact, so a consumer can
# discover the format without reading our source. The payload schema was frozen
# in v27's cycle but deliberately left unregistered while nothing emitted it;
# this is the increment that ships both halves together.
#
# Additive on the agent side: ``AgentControl`` and
# ``shipgate.agent_control/v1`` are byte-identical to v27, so
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21 for the fifth time. The
# attestation gates nothing — ``release_decision.decision`` remains the only
# release gate — and is absent, with a note on the run, whenever the evaluated
# subject is a worktree snapshot rather than a committed tree.
#
# v29 publishes action-declaration review as a first-class reviewer surface
# (#428). The contract advertises report 0.43, packet 0.18, and verifier 0.16
# so consumers can discover the declaration comparison without guessing from
# prose. Runtime v28 is already the capability-delta contract;
# reusing that number here would give one version two incompatible meanings.
#
# The operational control shapes remain byte-identical to v28, so
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21 for the sixth time.
# v30 publishes a separately bound human review question (#536). No shared
# control type or historical grammar changes; the control floor stays at 21.
# v31 advertises the separate, host-neutral decision evaluator. It does not
# add a CLI command, widen operational control or create a trust context.
# v32 adds conditional instruction-edit routing (verifier 0.17/handoff v9),
# preflight 0.5 and host inventories/baselines/drift 0.3. Old readers retain
# their conservative boundary; structural comparison never grants authority.
# v33 routes recognized host-only configuration from discovery to audit,
# without inventing a manifest. The new detect fields are filename evidence
# and incomplete traversal, not grants. Operational control is unchanged.
# v34 advertises host inventories/baselines/drift 0.4: workflow permission
# projections and reusable secret recipients. Operational control is unchanged.
# v35 carries manifest-free advisory host comparison evidence and named check rows.
# v36 freezes the report contract at ``1.0`` (#569). No field is added,
# renamed, retyped or removed: the emitted shape is the one v35 advertised as
# report ``0.43``. The bump exists because what the runtime *promises* about
# that shape changed -- 1.x is additive-only, a breaking change needs 2.0, and
# a deprecation cycle is counted in shipped releases -- and a consumer must be
# able to discover that from ``contract --json`` rather than from prose. The
# operational control shapes remain byte-identical, so
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21.
# v37 names the unchanged limits a host comparison compared past (#721).
# v38 widens ``shipgate.agent_control/v1`` in place with an optional, bounded
# ``capability_rows`` block (#662): the host capability rows the control was
# decided beside, a count of rows cut by the cap, the comparison status and
# reasons. It is omitted when no comparison ran, so those envelopes are
# byte-identical. The object is closed, so a reader validating against the
# v37 schema rejects an envelope that carries rows; that break is deliberate
# and documented. ``AgentControl`` is unchanged, so
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21, as it did for v23-v25.
# v39 reads through an in-tree link at a boundary path (#700). Host-grants
# inventory, baseline and drift move to 0.5 with an optional
# ``artifacts[].resolved_through``. A 0.4 baseline stays comparable, and
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21: operational control is unchanged.
# v40 reads the action reference each workflow step declares (#771). Host-grants
# inventory, baseline and drift move to 0.6 with ``step_actions[]`` on a
# workflow grant, omitted when no step declares a listed reference. A 0.4/0.5 baseline holding a workflow
# grant is incomparable, since it never read step references; one without a
# workflow stays comparable. ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21.
# v40 also reads the named secrets a job passes to a reusable workflow (#693),
# extended in place because neither v40 nor host-grants 0.6 had shipped before
# 1.1.0, which publishes both: a
# reusable call adds ``secret_mappings[]`` and ``uses_redacted``, both omitted
# when unset. ``${{ github.token }}`` reads as the ``GITHUB_TOKEN`` source and
# source names compare case-insensitively. An unreadable value is a named
# non-blocking limit, so coverage stays complete; only a redacting name or
# target blocks. A 0.4/0.5 baseline holding a reusable call also names
# ``baseline_reusable_workflow_secret_mappings_unavailable``.
# v40 also says what each host comparison established (#812), extended in
# place because v40 had not shipped before 1.1.0: verifier 0.20 adds an optional
# ``host_comparison.coverage`` and ``shipgate diff --json`` (capability diff
# 0.3) the same block. It is evidence beside the rows and moves no state,
# permission, route or row. A 0.19 verifier reads with coverage not recorded.
# v41, shipped in 1.2.0, carries three changes. It names the changed inputs a host
# comparison does not read (#821): verifier 0.21 and ``shipgate diff --json``
# (capability diff 0.4) add a ``changed_not_read`` coverage item with its
# ``candidate`` rule, a ``read_sources_only`` that is ``false`` while one is
# named, and whether the comparison's changed files were examined. A name is
# never a row, a widening or a ``check`` violation. The one route it moves, on
# ``verify`` and ``verify --preview`` alike: a manifest-free comparison whose
# only host-relevant change is such an input, or a changed candidate it counts
# as not examined, is now published, on the host route's ``audit --host`` next
# action, instead of the setup route (``verify``) or the ``initialize`` next
# action (``verify --preview``). A 0.20 verifier reads with the search not
# recorded. And it reads how a coding agent is launched inside a workflow job
# (#823). Host-grants 0.6 shipped in 1.1.0, so this mints host-grants
# inventory, baseline and drift 0.7: a workflow grant adds ``agent_launches[]``
# (a documented agent action's permission inputs, or the permission flags of a
# ``run:`` that is one plain ``claude -p`` / ``codex exec`` command, compared as
# text), ``unread_agent_runs[]`` (any other ``run:`` that mentions an agent CLI:
# a named limit, never compared) and ``checkout_refs[]`` (each
# ``actions/checkout`` step's ``with.ref``), each omitted when empty. Shell is
# not parsed; an argument input that is not a plain list of words is compared by
# a digest and read for no rule. Only a documented rule gained by a job's agent
# launches widens; every other edit is a ``changed`` row, and a workflow row
# that runs an agent names the job facts beside it. A 0.4-0.6 baseline holding a
# workflow grant is incomparable
# (``baseline_workflow_agent_launches_unavailable``); one without a workflow
# stays comparable. #823 moves neither verifier 0.21 nor capability diff 0.4:
# its rows keep their shape. ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21.
# And v41 keeps what a comparison established outside a plugin directory it
# could not compare (#808), extended in place because v41 was then unreleased: where
# every blocking limit is a plugin-reference limit that its plugin directory
# bounds, and no compared source depends on that directory, verifier 0.21 and
# capability diff 0.4 publish ``comparison_status: partial`` with the rows
# outside it, the same ``incomparable_reasons``, and the directory as the
# reserved ``coverage.items[].scope`` on those limits. A partial comparison is
# not comparable: every control state, permission, route and ``check``
# decision is the refusal's, and the control envelope projects it as
# ``incomparable`` with no rows. A 0.20 verifier claiming either is refused.
# v41 also publishes what changed in a hook and in an MCP server's launch
# (#819). Host-grants inventory, baseline and drift move to 0.7: a hook grant
# adds ``handlers[]`` (each group's matcher, the handler's command as its
# executable's name and a digest, and its timeout) and ``omitted_handlers``,
# and an MCP server grant adds ``package`` and ``args_sha256``. No command or
# argument text is published.
# They display what ``config_sha256`` already binds, so grant equality and the
# inventory digests leave them out: a 0.6 baseline stays comparable with no new
# row or reason, and ``audit --host --save-baseline`` may replace it. It moves
# no row value, row count, verifier or capability-diff schema; the field
# difference reaches the text and ``review.changes[].change``.
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21.
# v42, shipped in 1.3.0, stops an empty preflight plan from minting authority
# (#610). Through
# preflight 0.5 a plan that named nothing returned the shared ``complete``,
# whose vector grants ``merge`` and ``report_complete``, with no verifier
# identity behind it. Preflight 0.6 carries its own control union instead:
# ``planning_only`` (new: nothing to route, only planning finished),
# ``agent_action_required`` and ``human_review_required``. ``complete`` and
# ``review_publishable`` cannot appear, and every permission is false on every
# route, in the model and in the generated schema. 0.5 stays frozen and
# readable as a ``--base-preflight``. The shared ``AgentControl`` union is
# byte-identical, so ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21: a
# reader that does not know ``planning_only`` cannot mistake it for
# ``complete``, and it authorizes nothing either way.
#
# v42 also publishes ``shipgate.capability_payload/v2`` and the
# ``capability-delta/v2`` predicate (#1117): v1 plus each tool's
# definition digests, so a rewritten tool description is a delta row. ``verify``
# writes ``capability-delta-attestation.v2.json`` beside the unchanged v1 file,
# and the contract names the v2 versions, schema paths, predicate type and
# artifact in six fields beside v1's. Additive; nothing v1 names moves.
#
# v43 publishes exit code ``5`` in ``exit_code_policy`` (#1045). ``apply-patches``
# has exited ``5`` when it refuses a requested write since before 1.0, but the
# contract listed only ``0``, ``2``, ``3``, ``4``, ``6`` and ``20``, so a caller
# built from it had no row for a real code. The map is now projected from the
# one exit-code table in ``schemas.exit_codes``, which every other rendering is
# tested against, and the ``20`` meaning names the advisory ``fail_on`` match it
# left out. Additive: no exit code a command returns moves.
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21.
#
# v43 also advertises verifier 0.22 (#1071), extended in place because v43 is
# unreleased. Verifier 0.22 types the two stops #1023 added: a run with
# neither ``--base`` nor ``--no-base`` whose detection finds no base
# publishes ``base_status: base_unresolved`` instead of ``ref_missing``, so it
# is no longer told from a missing named ref only by the ``base_unresolved``
# token ``diff_status.detail`` begins with; the token stays for one cycle. A
# change that removes the configured manifest publishes ``diff_status.reason:
# manifest_removed`` instead of ``not_attempted``. Every route, permission,
# headline and exit code is unchanged, and a 0.21 verifier reads as it was
# published. If this ships after a tag that carries v43, it needs v44.
# ``MINIMUM_CONTROL_CONTRACT_VERSION`` stays at 21.
# v43 also names the two advisory diff JSON Schemas (#1044). They describe
# the CLI responses and leave all control and release contracts unchanged.
CONTRACT_VERSION: Literal["43"] = "43"
MINIMUM_CONTROL_CONTRACT_VERSION: Literal["21"] = "21"
GATING_SIGNAL: Literal["release_decision.decision"] = "release_decision.decision"
AGENT_RESULT_SCHEMA_VERSION: Literal["agent_result_v3"] = "agent_result_v3"
AGENT_RESULT_SCHEMA_PATH: Literal["docs/agent-result-schema.v3.json"] = (
    "docs/agent-result-schema.v3.json"
)
AGENT_BOUNDARY_RESULT_SCHEMA_PATH: Literal["docs/agent-boundary-result-schema.v3.json"] = (
    "docs/agent-boundary-result-schema.v3.json"
)
TRIGGER_CATALOG_SCHEMA_VERSION: Literal["0.4"] = "0.4"
# Fields of the SHARED agent result (``agent_result_schema_path``). The graded
# ``pending_review[]`` obligation is deliberately absent: it exists only on
# ``shipgate.agent_boundary_result/v1``, because adding it to the shared base
# would change the frozen deprecated codex projection. Consumers learn it from
# the boundary-result schema and docs/agents/protocol.md.
AGENT_RESULT_CONTROL_FIELDS: tuple[str, ...] = (
    "decision",
    "control",
    "repair",
    "policy",
)
AGENT_CONTROL_FIELDS: tuple[str, ...] = (
    "state",
    "reason",
    "completion_allowed",
    "must_stop",
    "verify_required",
    "next_action",
    "allowed_next_commands",
    "permissions",
    "human_review",
    "stop_reason",
)
# Action-scoped authority (contract v20). ``merge`` and ``report_complete``
# are the terminal pair and track ``completion_allowed``; the rest are the
# progress actions a change needs in order to become reviewable at all.
AGENT_CONTROL_PERMISSIONS: tuple[str, ...] = (
    "edit",
    "commit",
    "push",
    "update_pr",
    "merge",
    "report_complete",
)
AGENT_CONTROL_STATES: tuple[str, ...] = (
    "complete",
    "agent_action_required",
    "review_publishable",
    "human_review_required",
)
# v20: the boundaries at which a coding agent must re-read
# ``current_control_artifact`` before it acts.  A control state remembered from
# earlier in a conversation is never authority: the pointer is.  These are
# obligations on the consumer, so they are published as contract data rather
# than left to prose in the generated instructions.
AGENT_REFRESH_TRIGGERS: tuple[str, ...] = (
    "after any human action or external tool action",
    "after commit, rebase, checkout, pull, or any other worktree mutation",
    "after any agents-shipgate command returns",
    "before enforcing a cached must_stop",
    "before commit, push, or PR update when permission depends on Shipgate",
    "before merge or release",
    "before declaring the task complete",
    "whenever the observed request_id, HEAD, worktree identity, or "
    "current_control_id changes",
)
# The fallback order for a consumer built before ``current-control.json``
# existed, or reading a directory produced by an older release.  Absence of the
# pointer is not permission: such a consumer must treat the artifacts below as
# evidence of some run, never as evidence that the run is current.
CURRENT_CONTROL_FALLBACK_READ_ORDER: tuple[str, ...] = (
    "current-control.json",
    "verification-receipt.json",
    "agent-handoff.json",
    "verifier.json",
    "report.json",
)
EXTERNAL_INTEGRATION_SURFACES: tuple[str, ...] = (
    "current_control",
    "agent_handoff",
    "preflight",
    "capability_lock",
    "capability_lock_diff",
    "capability_payload",
    "capability_delta_attestation",
    "capability_standard",
    "attestation",
    "registry",
    "org_governance",
    "org_evidence_bundle",
    "verification_plan",
    "verification_unit_result",
    "verification_artifact_manifest",
    "verification_receipt",
    "human_authorization",
    "human_review_request",
    "human_review_decision",
    "human_review_evaluation",
    "host_grants_inventory",
    "host_grants_baseline",
    "host_grants_drift",
    "agent_boundary_result",
    "governance_benchmark_catalog",
    "governance_benchmark_result",
)
# Wire-stable enum-id -> display-alias tuple. Enum-ids match adapter
# `source_type` ClassVars on inputs/*.py and the `inputs[]` array in
# .well-known/agents-shipgate.json. Alias tuples are ordered
# longest-first so substring resolution prefers more specific names
# (e.g. "Anthropic Messages API" wins over "Anthropic"). Iteration
# order is the canonical public order; the wire array in .well-known
# is pinned to list(SUPPORTED_INPUTS).
SUPPORTED_INPUTS: dict[str, tuple[str, ...]] = {
    "mcp": ("Model Context Protocol (MCP)", "Model Context Protocol", "MCP"),
    "openapi": ("OpenAPI 3.x", "OpenAPI"),
    "openai_agents_sdk": ("OpenAI Agents SDK",),
    "anthropic_api": ("Anthropic Messages API", "Anthropic"),
    "google_adk": ("Google ADK",),
    "langchain": ("LangChain and LangGraph", "LangChain/LangGraph", "LangChain"),
    "crewai": ("CrewAI",),
    "openai_api": ("OpenAI API",),
    "codex_config": ("Codex repo config", "Codex config"),
    "codex_plugin": ("Codex plugin packages and marketplaces", "Codex plugin"),
    "n8n": ("n8n",),
    "conductor": (
        "Conductor OSS workflow JSON",
        "Netflix Conductor",
        "Conductor OSS",
        "Conductor",
    ),
}
MANUAL_REVIEW_SIGNALS: tuple[str, ...] = (
    "release_decision.review_items",
    # v0.17: per-finding decision audit. Reviewers triaging
    # `release_decision.review_items` use the corresponding
    # `contribution_rules[]` row to see WHY each item was classified
    # as a review item (`policy_baseline_accepted`,
    # `severity_baseline_accepted`, or `review_required`).
    "release_decision.contribution_rules",
    "findings[].requires_human_review",
    "findings[].blocks_release",
    # v0.15: provenance is a reviewer triage/filter axis only. It
    # never changes release_decision, severity, fingerprints,
    # baselines, or CI exit behavior.
    "findings[].provenance_kind",
    "summary.human_review_recommended",
    "action_surface_diff",
    "codex_plugin_surface",
    "packet.evidence_matrix.rows",
    "packet.capability_intent.divergence_findings",
    "packet.approval_coverage.gap_findings",
    "packet.idempotency_risk.gap_findings",
    "packet.scope_coverage.gap_findings",
    "packet.human_in_the_loop.trace_findings",
    "packet.dynamic_scenarios.scenarios",
)
DEFAULT_PATHS: dict[str, str] = {
    "manifest": "shipgate.yaml",
    "reports_dir": "agents-shipgate-reports",
    "local_contract": ".shipgate/agent-contract.json",
}
AGENT_INTERFACE_OPERATIONS: tuple[str, ...] = (
    "verify_pr",
    "verify_local",
    "verify_preview",
)
#: Projected from the one exit-code table in ``schemas.exit_codes`` (#1045).
EXIT_CODE_POLICY: dict[str, str] = exit_code_policy()
MCP_TOOLS: tuple[str, ...] = (
    "shipgate.check",
    "shipgate.preflight",
    "shipgate.explain",
    "shipgate.capabilities",
    "shipgate.handoff",
)
COMMANDS: dict[str, str] = {
    "agent_check_codex": (
        "shipgate check --agent codex --workspace . --format agent-boundary-json"
    ),
    "agent_check_claude_code": (
        "shipgate check --agent claude-code --workspace . --format agent-boundary-json"
    ),
    "agent_check_cursor": (
        "shipgate check --agent cursor --workspace . --format agent-boundary-json"
    ),
    "preflight": ("agents-shipgate preflight --workspace . --config shipgate.yaml --plan - --json"),
    "preview": "agents-shipgate verify --preview --json",
    "install_agent_workflow": "agents-shipgate init --workspace . --write --json",
    "verify_local": (
        "agents-shipgate verify --workspace . --config shipgate.yaml --ci-mode advisory --json"
    ),
    "verify_pr": (
        "agents-shipgate verify --workspace . --config shipgate.yaml "
        "--base origin/main --head HEAD --ci-mode advisory --json"
    ),
    "verification_prepare": (
        "agents-shipgate verification prepare --workspace . --config shipgate.yaml "
        "--base origin/main --head HEAD --out "
        "agents-shipgate-reports/verification-plan.json"
    ),
    "verification_worker": (
        "agents-shipgate verification worker --plan "
        "agents-shipgate-reports/verification-plan.json --workspace . --out "
        "agents-shipgate-reports/verification-unit-result.json"
    ),
    "verification_assemble": (
        "agents-shipgate verification assemble --plan "
        "agents-shipgate-reports/verification-plan.json --unit-result "
        "agents-shipgate-reports/verification-unit-result.json --verifier "
        "agents-shipgate-reports/verifier.json --artifacts-root "
        "agents-shipgate-reports --out "
        "agents-shipgate-reports/verification-receipt.json"
    ),
    "verification_reproduce": (
        "agents-shipgate verification reproduce --receipt "
        "agents-shipgate-reports/verification-receipt.json --artifacts-root "
        "agents-shipgate-reports"
    ),
    "authorization_request": (
        "agents-shipgate authorization request --receipt "
        "agents-shipgate-reports/verification-receipt.json --artifacts-root "
        "agents-shipgate-reports --remote origin --destination-ref "
        "refs/heads/<branch> --expected-lease-oid <oid> --out "
        "agents-shipgate-reports/human-authorization-request.json"
    ),
    "authorization_execute": (
        "agents-shipgate authorization execute --workspace . --receipt "
        "agents-shipgate-reports/verification-receipt.json --artifacts-root "
        "agents-shipgate-reports"
    ),
    "agent_control": (
        "agents-shipgate agent control --workspace . "
        "--reports-dir agents-shipgate-reports"
    ),
    "agent_handoff": (
        "agents-shipgate agent handoff --from agents-shipgate-reports/verifier.json --json"
    ),
    "attest": (
        "agents-shipgate attest --from agents-shipgate-reports/verifier.json "
        "--out agents-shipgate-reports/attestation.json"
    ),
    "org_bundle": (
        "agents-shipgate org bundle --config shipgate.yaml "
        "--from agents-shipgate-reports/verifier.json "
        "--out agents-shipgate-reports/org-evidence-bundle.json --json"
    ),
    "org_policy_packs": "agents-shipgate org policy-packs --config shipgate.yaml --json",
    "registry_summary": "agents-shipgate registry summary --registry .agents-shipgate/registry.jsonl --json",
    "registry_verify": "agents-shipgate registry verify --registry .agents-shipgate/registry.jsonl --json",
    "host_audit": ("shipgate audit --host --json --out agents-shipgate-reports/host-grants.json"),
    "contract": "agents-shipgate contract --json",
}
PRIMARY_COMMANDS: dict[str, str] = {
    "check_codex": ("shipgate check --agent codex --workspace . --format agent-boundary-json"),
    "check_claude_code": (
        "shipgate check --agent claude-code --workspace . --format agent-boundary-json"
    ),
    "check_cursor": ("shipgate check --agent cursor --workspace . --format agent-boundary-json"),
    "verify_pr": (
        "agents-shipgate verify --workspace . --config shipgate.yaml "
        "--base origin/main --head HEAD --ci-mode advisory --json"
    ),
    "host_audit": ("shipgate audit --host --json --out agents-shipgate-reports/host-grants.json"),
}
ARTIFACTS: dict[str, str] = {
    "current_control": "agents-shipgate-reports/current-control.json",
    "verifier": "agents-shipgate-reports/verifier.json",
    "verify_run": "agents-shipgate-reports/verify-run.json",
    "agent_handoff": "agents-shipgate-reports/agent-handoff.json",
    "verification_plan": "agents-shipgate-reports/verification-plan.json",
    "verification_unit_result": "agents-shipgate-reports/verification-unit-result.json",
    "verification_artifact_manifest": "agents-shipgate-reports/verification-artifacts.json",
    "verification_receipt": "agents-shipgate-reports/verification-receipt.json",
    "human_authorization_request": (
        "agents-shipgate-reports/human-authorization-request.json"
    ),
    "human_authorization": "agents-shipgate-reports/human-authorization.json",
    "human_review_request": "agents-shipgate-reports/human-review-request.json",
    "report": "agents-shipgate-reports/report.json",
    "pr_comment": "agents-shipgate-reports/pr-comment.md",
    "packet": "agents-shipgate-reports/packet.json",
    "attestation": "agents-shipgate-reports/attestation.json",
    "capability_delta_attestation": (
        "agents-shipgate-reports/capability-delta-attestation.json"
    ),
    "capability_delta_attestation_v2": (
        "agents-shipgate-reports/capability-delta-attestation.v2.json"
    ),
    "org_evidence_bundle": "agents-shipgate-reports/org-evidence-bundle.json",
    "host_grants": "agents-shipgate-reports/host-grants.json",
    "org_status": "agents-shipgate-reports/org-status.json",
    "registry": ".agents-shipgate/registry.jsonl",
}
AGENT_READ_ORDER: tuple[str, ...] = (
    # v20: the pointer is read first and re-read at every decision boundary in
    # AGENT_REFRESH_TRIGGERS. Everything below it describes a run; only the
    # pointer says which run is current.
    "current-control.json",
    "current-control.json.current_control_id",
    "current-control.json.lifecycle_state",
    "current-control.json.control.state",
    "verification-receipt.json",
    "verification-receipt.json.request_id",
    "verification-receipt.json.receipt_id",
    "agent-handoff.json",
    "agent-handoff.json.control.state",
    "agent-handoff.json.authorization",
    "verifier.json.control.state",
    "verify-run.json",
    "report.json.release_decision.decision",
)
VERIFIER_READ_ORDER: tuple[str, ...] = (
    "control.state",
    "authorization",
    "execution",
    "merge_verdict",
    "applicability",
    "can_merge_without_human",
    "control.next_action",
    "fix_task",
    "capability_review.top_changes",
    "release_decision.decision",
    "request_id",
    "decision_id",
)
MERGE_VERDICTS: tuple[str, ...] = (
    "mergeable",
    "human_review_required",
    "insufficient_evidence",
    "blocked",
    "unknown",
)
RELEASE_DECISIONS: tuple[str, ...] = (
    "passed",
    "review_required",
    "insufficient_evidence",
    "blocked",
)
DO_NOT_AUTO_ASSERT: tuple[str, ...] = (
    # v11: these close semantic evidence gaps and therefore remain reviewed
    # human assertions. Agents may route the structured next action, but must
    # never invent or auto-fill either declaration.
    "action_effect",
    "action_authority",
    "agent_binding",
    "approval",
    "confirmation",
    "idempotency",
    "broad-scope",
    "prohibited-action",
    "runtime-trace",
    "human-ack",
    "human-authorization",
    "suppression",
    "waiver",
    "baseline",
    "policy-weakening",
)


class ContractPayload(BaseModel):
    """Stable JSON payload emitted by ``agents-shipgate contract --json``."""

    # New fields must be deliberate contract changes with a version bump.
    model_config = ConfigDict(extra="forbid")

    contract_version: str
    minimum_control_contract_version: str
    cli_version: str
    report_schema_version: str
    packet_schema_version: str
    verifier_schema_version: str
    verify_run_schema_version: str
    verification_plan_schema_version: str
    verification_unit_result_schema_version: str
    verification_artifact_manifest_schema_version: str
    verification_receipt_schema_version: str
    current_control_schema_version: str
    current_control_schema_path: str
    current_control_artifact: str
    agent_refresh_triggers: list[str]
    current_control_fallback_read_order: list[str]
    agent_control_schema_version: str
    agent_control_schema_path: str
    agent_control_budget_bytes: int
    human_authorization_request_schema_version: str
    human_authorization_schema_version: str
    human_authorization_evaluation_schema_version: str
    human_authorization_trust_policy_schema_version: str
    human_authorization_trust_policy_default_path: str
    human_authorization_schema_path: str
    human_review_request_schema_version: str
    human_review_request_schema_path: str
    human_review_request_artifact: str
    human_review_decision_schema_version: str
    human_review_evaluation_schema_version: str
    human_review_decision_schema_path: str
    agent_handoff_schema_version: str
    agent_handoff_schema_path: str
    agent_handoff_artifact: str
    codex_boundary_result_schema_version: str
    agent_boundary_result_schema_version: str
    agent_boundary_result_schema_path: str
    capability_lock_schema_version: str
    capability_lock_diff_schema_version: str
    capability_diff_schema_version: str
    capability_diff_schema_path: str
    application_comparison_schema_version: str
    application_comparison_schema_path: str
    capability_payload_schema_version: str
    capability_payload_schema_path: str
    capability_delta_attestation_schema_version: str
    capability_delta_attestation_schema_path: str
    capability_delta_predicate_type: str
    capability_delta_attestation_artifact: str
    capability_payload_v2_schema_version: str
    capability_payload_v2_schema_path: str
    capability_delta_attestation_v2_schema_version: str
    capability_delta_attestation_v2_schema_path: str
    capability_delta_predicate_type_v2: str
    capability_delta_attestation_v2_artifact: str
    preflight_schema_version: str
    capability_standard_version: str
    governance_benchmark_catalog_schema_version: str
    governance_benchmark_result_schema_version: str
    attestation_schema_version: str
    registry_schema_version: str
    org_evidence_bundle_schema_version: str
    host_grants_inventory_schema_version: str
    host_grants_baseline_schema_version: str
    host_grants_drift_schema_version: str
    trigger_catalog_schema_version: str
    deprecated_surfaces: dict[str, str]
    external_integration_surfaces: list[str]
    gating_signal: str
    agent_result_schema_version: str
    agent_result_schema_path: str
    agent_result_control_fields: list[str]
    agent_control_fields: list[str]
    agent_control_permissions: list[str]
    agent_control_states: list[str]
    manual_review_signals: list[str]
    agent_interface_operations: list[str]
    exit_code_policy: dict[str, str]
    mcp_tools: list[str]
    primary_commands: dict[str, str]
    commands: dict[str, str]
    default_paths: dict[str, str]
    artifacts: dict[str, str]
    agent_read_order: list[str]
    verifier_read_order: list[str]
    merge_verdicts: list[str]
    release_decisions: list[str]
    do_not_auto_assert: list[str]


def build_contract_payload() -> ContractPayload:
    """Build the local CLI contract from runtime constants."""

    report_schema_version = ReadinessReport.model_fields["report_schema_version"].default
    packet_schema_version = EvidencePacket.model_fields["packet_schema_version"].default
    verifier_schema_version = VerifierArtifact.model_fields["verifier_schema_version"].default
    return ContractPayload(
        contract_version=CONTRACT_VERSION,
        minimum_control_contract_version=MINIMUM_CONTROL_CONTRACT_VERSION,
        cli_version=__version__,
        report_schema_version=str(report_schema_version),
        packet_schema_version=str(packet_schema_version),
        verifier_schema_version=str(verifier_schema_version),
        verify_run_schema_version=VERIFY_RUN_SCHEMA_VERSION,
        verification_plan_schema_version=VERIFICATION_PLAN_SCHEMA_VERSION,
        verification_unit_result_schema_version=VERIFICATION_UNIT_RESULT_SCHEMA_VERSION,
        verification_artifact_manifest_schema_version=(
            VERIFICATION_ARTIFACT_MANIFEST_SCHEMA_VERSION
        ),
        verification_receipt_schema_version=VERIFICATION_RECEIPT_SCHEMA_VERSION,
        current_control_schema_version=CURRENT_CONTROL_SCHEMA_VERSION,
        current_control_schema_path=CURRENT_CONTROL_SCHEMA_PATH,
        current_control_artifact=ARTIFACTS["current_control"],
        agent_control_schema_version=AGENT_CONTROL_ENVELOPE_SCHEMA_VERSION,
        agent_control_schema_path=AGENT_CONTROL_ENVELOPE_SCHEMA_PATH,
        agent_control_budget_bytes=AGENT_CONTROL_ENVELOPE_BUDGET_BYTES,
        agent_refresh_triggers=list(AGENT_REFRESH_TRIGGERS),
        current_control_fallback_read_order=list(CURRENT_CONTROL_FALLBACK_READ_ORDER),
        human_authorization_request_schema_version=(
            HUMAN_AUTHORIZATION_REQUEST_SCHEMA_VERSION
        ),
        human_authorization_schema_version=HUMAN_AUTHORIZATION_SCHEMA_VERSION,
        human_authorization_evaluation_schema_version=(
            HUMAN_AUTHORIZATION_EVALUATION_SCHEMA_VERSION
        ),
        human_authorization_trust_policy_schema_version=(
            HUMAN_AUTHORIZATION_TRUST_POLICY_SCHEMA_VERSION
        ),
        human_authorization_trust_policy_default_path=(
            HUMAN_AUTHORIZATION_TRUST_POLICY_ACCOUNT_PATH
        ),
        human_authorization_schema_path=HUMAN_AUTHORIZATION_SCHEMA_PATH,
        human_review_request_schema_version=HUMAN_REVIEW_REQUEST_SCHEMA_VERSION,
        human_review_request_schema_path=HUMAN_REVIEW_REQUEST_SCHEMA_PATH,
        human_review_request_artifact=ARTIFACTS["human_review_request"],
        human_review_decision_schema_version=HUMAN_REVIEW_DECISION_SCHEMA_VERSION,
        human_review_evaluation_schema_version=HUMAN_REVIEW_EVALUATION_SCHEMA_VERSION,
        human_review_decision_schema_path=HUMAN_REVIEW_DECISION_SCHEMA_PATH,
        agent_handoff_schema_version=AGENT_HANDOFF_SCHEMA_VERSION,
        agent_handoff_schema_path=AGENT_HANDOFF_SCHEMA_PATH,
        agent_handoff_artifact=ARTIFACTS["agent_handoff"],
        codex_boundary_result_schema_version=CODEX_BOUNDARY_RESULT_SCHEMA_VERSION,
        agent_boundary_result_schema_version=AGENT_BOUNDARY_RESULT_SCHEMA_VERSION,
        agent_boundary_result_schema_path=AGENT_BOUNDARY_RESULT_SCHEMA_PATH,
        capability_lock_schema_version=CAPABILITY_LOCK_SCHEMA_VERSION,
        capability_lock_diff_schema_version=CAPABILITY_LOCK_DIFF_SCHEMA_VERSION,
        capability_diff_schema_version=CAPABILITY_DIFF_SCHEMA_VERSION,
        capability_diff_schema_path=CAPABILITY_DIFF_SCHEMA_PATH,
        application_comparison_schema_version=APPLICATION_COMPARISON_SCHEMA_VERSION,
        application_comparison_schema_path=APPLICATION_COMPARISON_SCHEMA_PATH,
        capability_payload_schema_version=CAPABILITY_PAYLOAD_SCHEMA_VERSION,
        capability_payload_schema_path=CAPABILITY_PAYLOAD_SCHEMA_PATH,
        capability_delta_attestation_schema_version=(
            CAPABILITY_DELTA_ATTESTATION_SCHEMA_VERSION
        ),
        capability_delta_attestation_schema_path=(
            CAPABILITY_DELTA_ATTESTATION_SCHEMA_PATH
        ),
        capability_delta_predicate_type=CAPABILITY_DELTA_PREDICATE_TYPE,
        capability_delta_attestation_artifact=ARTIFACTS[
            "capability_delta_attestation"
        ],
        capability_payload_v2_schema_version=CAPABILITY_PAYLOAD_V2_SCHEMA_VERSION,
        capability_payload_v2_schema_path=CAPABILITY_PAYLOAD_V2_SCHEMA_PATH,
        capability_delta_attestation_v2_schema_version=(
            CAPABILITY_DELTA_ATTESTATION_V2_SCHEMA_VERSION
        ),
        capability_delta_attestation_v2_schema_path=(
            CAPABILITY_DELTA_ATTESTATION_V2_SCHEMA_PATH
        ),
        capability_delta_predicate_type_v2=CAPABILITY_DELTA_PREDICATE_TYPE_V2,
        capability_delta_attestation_v2_artifact=ARTIFACTS[
            "capability_delta_attestation_v2"
        ],
        preflight_schema_version=PREFLIGHT_SCHEMA_VERSION,
        capability_standard_version=CAPABILITY_STANDARD_VERSION,
        governance_benchmark_catalog_schema_version=(GOVERNANCE_BENCHMARK_CATALOG_SCHEMA_VERSION),
        governance_benchmark_result_schema_version=(GOVERNANCE_BENCHMARK_RESULT_SCHEMA_VERSION),
        attestation_schema_version=ATTESTATION_SCHEMA_VERSION,
        registry_schema_version=REGISTRY_SCHEMA_VERSION,
        org_evidence_bundle_schema_version=ORG_EVIDENCE_BUNDLE_SCHEMA_VERSION,
        host_grants_inventory_schema_version=HOST_GRANTS_INVENTORY_SCHEMA_VERSION,
        host_grants_baseline_schema_version=HOST_GRANTS_BASELINE_SCHEMA_VERSION,
        host_grants_drift_schema_version=HOST_GRANTS_DRIFT_SCHEMA_VERSION,
        trigger_catalog_schema_version=TRIGGER_CATALOG_SCHEMA_VERSION,
        deprecated_surfaces={
            "codex-boundary-json": (
                "Deprecated compatibility projection through 1.x; use agent-boundary-json."
            )
        },
        external_integration_surfaces=list(EXTERNAL_INTEGRATION_SURFACES),
        gating_signal=GATING_SIGNAL,
        agent_result_schema_version=AGENT_RESULT_SCHEMA_VERSION,
        agent_result_schema_path=AGENT_RESULT_SCHEMA_PATH,
        agent_result_control_fields=list(AGENT_RESULT_CONTROL_FIELDS),
        agent_control_fields=list(AGENT_CONTROL_FIELDS),
        agent_control_permissions=list(AGENT_CONTROL_PERMISSIONS),
        agent_control_states=list(AGENT_CONTROL_STATES),
        manual_review_signals=list(MANUAL_REVIEW_SIGNALS),
        agent_interface_operations=list(AGENT_INTERFACE_OPERATIONS),
        exit_code_policy=dict(EXIT_CODE_POLICY),
        mcp_tools=list(MCP_TOOLS),
        primary_commands=dict(PRIMARY_COMMANDS),
        commands=dict(COMMANDS),
        default_paths=dict(DEFAULT_PATHS),
        artifacts=dict(ARTIFACTS),
        agent_read_order=list(AGENT_READ_ORDER),
        verifier_read_order=list(VERIFIER_READ_ORDER),
        merge_verdicts=list(MERGE_VERDICTS),
        release_decisions=list(RELEASE_DECISIONS),
        do_not_auto_assert=list(DO_NOT_AUTO_ASSERT),
    )


__all__ = [
    "CONTRACT_VERSION",
    "MINIMUM_CONTROL_CONTRACT_VERSION",
    "AGENT_CONTROL_FIELDS",
    "AGENT_CONTROL_PERMISSIONS",
    "AGENT_CONTROL_STATES",
    "AGENT_BOUNDARY_RESULT_SCHEMA_PATH",
    "AGENT_BOUNDARY_RESULT_SCHEMA_VERSION",
    "AGENT_RESULT_CONTROL_FIELDS",
    "AGENT_RESULT_SCHEMA_PATH",
    "AGENT_RESULT_SCHEMA_VERSION",
    "AGENT_READ_ORDER",
    "AGENT_REFRESH_TRIGGERS",
    "CURRENT_CONTROL_FALLBACK_READ_ORDER",
    "AGENT_CONTROL_ENVELOPE_SCHEMA_PATH",
    "AGENT_CONTROL_ENVELOPE_SCHEMA_VERSION",
    "CURRENT_CONTROL_SCHEMA_PATH",
    "CURRENT_CONTROL_SCHEMA_VERSION",
    "AGENT_CONTROL_ENVELOPE_BUDGET_BYTES",
    "AGENT_HANDOFF_SCHEMA_PATH",
    "AGENT_HANDOFF_SCHEMA_VERSION",
    "AGENT_INTERFACE_OPERATIONS",
    "ARTIFACTS",
    "ATTESTATION_SCHEMA_VERSION",
    "CODEX_BOUNDARY_RESULT_SCHEMA_VERSION",
    "COMMANDS",
    "DEFAULT_PATHS",
    "DO_NOT_AUTO_ASSERT",
    "EXIT_CODE_POLICY",
    "EXTERNAL_INTEGRATION_SURFACES",
    "GATING_SIGNAL",
    "HOST_GRANTS_INVENTORY_SCHEMA_VERSION",
    "HOST_GRANTS_BASELINE_SCHEMA_VERSION",
    "HOST_GRANTS_DRIFT_SCHEMA_VERSION",
    "HUMAN_AUTHORIZATION_EVALUATION_SCHEMA_VERSION",
    "HUMAN_AUTHORIZATION_REQUEST_SCHEMA_VERSION",
    "HUMAN_AUTHORIZATION_SCHEMA_PATH",
    "HUMAN_AUTHORIZATION_SCHEMA_VERSION",
    "HUMAN_AUTHORIZATION_TRUST_POLICY_ACCOUNT_PATH",
    "HUMAN_AUTHORIZATION_TRUST_POLICY_SCHEMA_VERSION",
    "MANUAL_REVIEW_SIGNALS",
    "MERGE_VERDICTS",
    "MCP_TOOLS",
    "ORG_EVIDENCE_BUNDLE_SCHEMA_VERSION",
    "PRIMARY_COMMANDS",
    "REGISTRY_SCHEMA_VERSION",
    "RELEASE_DECISIONS",
    "SUPPORTED_INPUTS",
    "TRIGGER_CATALOG_SCHEMA_VERSION",
    "VERIFY_RUN_SCHEMA_VERSION",
    "VERIFICATION_ARTIFACT_MANIFEST_SCHEMA_VERSION",
    "VERIFICATION_PLAN_SCHEMA_VERSION",
    "VERIFICATION_RECEIPT_SCHEMA_VERSION",
    "VERIFICATION_UNIT_RESULT_SCHEMA_VERSION",
    "VERIFIER_READ_ORDER",
    "ContractPayload",
    "build_contract_payload",
]
