from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agents_shipgate.core.heuristics import is_broad_scope
from agents_shipgate.schemas.common import Confidence, ProvenanceKind, parse_confidence
from agents_shipgate.schemas.coverage_recovery import SourceRecoveryEvidence
from agents_shipgate.schemas.guard_dependencies import GuardDependencyEvidence
from agents_shipgate.schemas.operation_attribution import DeclaredOperation
from agents_shipgate.schemas.surfaces import ActionEffect

SemanticDimension = Literal["identity", "binding", "effect", "authority"]
EvidenceBasis = Literal[
    "reviewed_declaration",
    "protocol_structure",
    "typed_provider_fact",
    "structural_scope",
    "inferred_keyword",
    "inferred_regex",
    "protocol_default",
    "unknown",
]
POLICY_ELIGIBLE_EVIDENCE_BASES = frozenset(
    {
        "reviewed_declaration",
        "protocol_structure",
        "typed_provider_fact",
        "structural_scope",
    }
)

#: Claim source for a reviewed acknowledgement that a declared effect sits
#: below inferred (non-policy-eligible) evidence — the manifest's
#: ``action_surface.actions[].override`` block. Written by the resolver and
#: read by the release-decision projection, so both sides share one spelling
#: rather than two string literals that have to agree (#409).
#: Claim source for the manifest's own ``action_surface.actions[].effect``.
DECLARED_EFFECT_SOURCE = "action_surface_declaration"

DECLARATION_OVERRIDE_SOURCE = "action_surface_declaration_override"

#: Effect-claim sources that restate the manifest action row itself — the
#: declared effect, its ``risk_tags``, its ``scopes``, and an acknowledged
#: override. They may still *contradict* the declared effect (a manifest
#: disagreeing with itself is a real defect), but they can never *corroborate*
#: it: a declaration confirming itself is not evidence. One spelling, because
#: the resolver and the action-surface lens both have to exclude exactly this
#: set and a second copy is a drift waiting to happen.
DECLARATION_CLAIM_SOURCES = frozenset(
    {
        DECLARED_EFFECT_SOURCE,
        "action_risk_tag_declaration",
        "action_scope",
        DECLARATION_OVERRIDE_SOURCE,
    }
)

#: The two spellings of "this risk category is reviewed and applies here" —
#: the action row's ``risk_tags`` and the ``risk_overrides.tags`` hint, which
#: says the same thing once for a whole selector. Both are policy-eligible, so
#: both make that category's built-in controls apply; neither is a second
#: opinion about the action, and neither may be read as *source* evidence
#: contradicting the ``effect`` the same person wrote (#424).
#:
#: Deliberately narrower than :data:`DECLARATION_CLAIM_SOURCES`, which also
#: covers ``action_scope``. A declared permission list is a different kind of
#: statement: a declared ``crm.delete`` grant asserts an independent fact that
#: bounds the action's effect (#417), so it must keep contradicting a weaker
#: declaration.
REVIEWED_RISK_TAG_CLAIM_SOURCES = frozenset(
    {
        "action_risk_tag_declaration",
        "risk_hint:manual",
    }
)

#: Claim source for ``tool_sources[].authority`` — one reviewed authority for
#: every action a source contributes (#410 increment 3). A separate spelling
#: from ``DECLARED_EFFECT_SOURCE`` because an audit reading the claims has to
#: be able to say *where* the answer was written; the resolver treats the two
#: identically in every other respect.
DECLARED_SOURCE_AUTHORITY_SOURCE = "tool_source_authority_declaration"

#: Claim source for the authority ``environment.target: template`` supplies to
#: every action that declares none of its own (#410 §G). A reviewed claim like
#: the other two — a human wrote the line, in the trust root — and spelled
#: separately for the same reason: an audit reading the claims has to be able
#: to say *where* the answer came from, and this one came from a statement
#: about the repository rather than about the action or its source.
ENVIRONMENT_TEMPLATE_AUTHORITY_SOURCE = "environment_template_authority"

#: Every claim source that restates something a human wrote in the manifest.
#: ``DECLARATION_CLAIM_SOURCES`` is the *effect*-dimension set — the one the
#: resolver excludes from source-evidence comparison — so it cannot simply be
#: widened; this is the union both dimensions need, for the one question
#: "did a reviewed declaration produce this claim?".
REVIEWED_DECLARATION_CLAIM_SOURCES = DECLARATION_CLAIM_SOURCES | {
    DECLARED_SOURCE_AUTHORITY_SOURCE,
    ENVIRONMENT_TEMPLATE_AUTHORITY_SOURCE,
}


def provenance_for_evidence_basis(
    basis: EvidenceBasis,
    fallback: ProvenanceKind = "static_declaration",
) -> ProvenanceKind:
    if basis == "inferred_keyword":
        return "keyword_heuristic"
    if basis == "inferred_regex":
        return "regex_heuristic"
    if basis == "typed_provider_fact":
        return "ast_extraction"
    if basis in POLICY_ELIGIBLE_EVIDENCE_BASES or basis == "protocol_default":
        return "static_declaration"
    return fallback
IdentityEvidenceStatus = Literal[
    "declared",
    "structural",
    "partial",
    "unknown",
    "conflicting",
]
EffectEvidenceStatus = Literal[
    "declared",
    "structural",
    "protocol_default",
    "inferred",
    "unknown",
    "conflicting",
]
AuthorityEvidenceStatus = Literal[
    "declared",
    "structural",
    "partial",
    "unknown",
    "conflicting",
]
AuthorityMode = Literal["none", "scoped", "unscoped", "ambient", "unknown"]
SemanticIssueKind = Literal[
    "incomplete_tool_identity",
    "conflicting_tool_identity",
    "unresolved_tool_selector",
    "ambiguous_tool_selector",
    "ambiguous_legacy_tool_identity",
    "invalid_tool_binding",
    "incomplete_surface",
    "unattested_surface",
    "missing_effect_evidence",
    "inferred_effect_only",
    "conflicting_effect_evidence",
    "declaration_below_inferred_evidence",
    "declaration_drift",
    "missing_authority_evidence",
    "partial_authority_evidence",
    "conflicting_authority_evidence",
    "invalid_semantic_annotation",
    "missing_binding_evidence",
    "partial_binding_evidence",
    "conflicting_binding_evidence",
    "ambiguous_root_agent",
    "unresolved_agent_binding",
    "unresolved_bound_tool",
    "incomplete_handoff_graph",
    "invalid_binding_annotation",
    "invalid_evidence_provenance",
]


class SemanticClaim(BaseModel):
    """One deterministic piece of evidence used by semantic resolution."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    claim_id: str | None = None
    dimension: SemanticDimension
    value: str
    confidence: Confidence
    provenance_kind: ProvenanceKind
    basis: EvidenceBasis = "unknown"
    policy_eligible: bool = False
    source: str
    source_pointer: str | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def derive_evidence_contract(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        payload = dict(value)
        basis = payload.get("basis", "unknown")
        confidence = payload.get("confidence", "low")
        payload["provenance_kind"] = provenance_for_evidence_basis(
            basis,
            payload.get("provenance_kind", "static_declaration"),
        )
        eligible = basis in POLICY_ELIGIBLE_EVIDENCE_BASES and confidence == "high"
        payload["policy_eligible"] = eligible
        if not payload.get("claim_id"):
            identity = {
                "dimension": payload.get("dimension"),
                "value": payload.get("value"),
                "confidence": confidence,
                "basis": basis,
                "source": payload.get("source"),
                "source_pointer": payload.get("source_pointer"),
                "evidence": payload.get("evidence") or {},
            }
            rendered = json.dumps(
                identity,
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            )
            payload["claim_id"] = "clm_" + hashlib.sha256(rendered.encode()).hexdigest()[:20]
        return payload


class SemanticIssue(BaseModel):
    """An unsatisfied evidence condition that prevents an evidence-backed pass."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: SemanticIssueKind
    dimension: SemanticDimension
    message: str
    source: str | None = None
    source_pointer: str | None = None


class EffectSemanticAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: EffectEvidenceStatus
    confidence: Confidence
    claims: list[SemanticClaim] = Field(default_factory=list)
    issues: list[SemanticIssue] = Field(default_factory=list)
    #: The action row's complete reviewed ``risk_tags`` value, in manifest
    #: order and spelling. Proposal rendering needs it only when it publishes a
    #: replacement for that YAML key: reconstructing the list from effect
    #: claims drops unmapped tags and rewrites aliases. Routing state rather
    #: than semantic evidence, so it is excluded from every published dump.
    declared_risk_tags: tuple[str, ...] = Field(default=(), exclude=True)
    #: Whether the action row explicitly carried the ``risk_tags`` key. An
    #: absent key and ``risk_tags: []`` resolve to the same effects but differ
    #: at the patch boundary: the latter is an existing reviewed answer that a
    #: coding-agent proposal may not replace. Excluded for the same reason as
    #: :attr:`declared_risk_tags`.
    risk_tags_declared: bool = Field(default=False, exclude=True)


class AuthoritySemanticAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: AuthorityEvidenceStatus
    mode: AuthorityMode
    auth_type: str | None = None
    credential_mode: str | None = None
    scopes: list[str] = Field(default_factory=list)
    claims: list[SemanticClaim] = Field(default_factory=list)
    issues: list[SemanticIssue] = Field(default_factory=list)
    #: The ``tool_sources[].id`` whose ``authority`` block is where this
    #: action's authority answer belongs, or ``None`` when it belongs on the
    #: action row — because a per-action declaration already claims it, or
    #: because the action came from a surface no ``tool_sources`` entry
    #: configures (#410 increment 3).
    #:
    #: Routing, not evidence: it says where a blank is filled, never what is
    #: true about the action. Excluded from every dump for exactly that reason
    #: — ``AuthoritySemanticEvidence`` is the published projection and it
    #: forbids extras, so a routing hint leaking into it would both widen the
    #: wire and invite a consumer to read it as a claim.
    answerable_source_id: str | None = Field(default=None, exclude=True)


class ToolIdentityAssessment(BaseModel):
    """Canonical identity and provenance for one capability."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tool_id: str
    status: IdentityEvidenceStatus
    provider: str
    binding_id: str | None = None
    primary_observation_id: str
    observation_ids: list[str] = Field(default_factory=list)
    claims: list[SemanticClaim] = Field(default_factory=list)
    issues: list[SemanticIssue] = Field(default_factory=list)
    pass_eligible: bool


class BindingSemanticAssessment(BaseModel):
    """Static proof that a tool is reachable from the configured root agent."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["declared", "structural", "partial", "unknown", "conflicting"]
    confidence: Confidence
    root_agent_id: str | None = None
    reachable_path: list[str] = Field(default_factory=list)
    claims: list[SemanticClaim] = Field(default_factory=list)
    issues: list[SemanticIssue] = Field(default_factory=list)
    pass_eligible: bool = False


def _legacy_direct_binding() -> BindingSemanticAssessment:
    return BindingSemanticAssessment(
        status="structural",
        confidence="high",
        root_agent_id="legacy_direct",
        reachable_path=["legacy_direct"],
        pass_eligible=True,
    )


def _legacy_direct_identity() -> ToolIdentityAssessment:
    return ToolIdentityAssessment(
        tool_id="legacy_direct",
        status="structural",
        provider="legacy_direct",
        primary_observation_id="legacy_direct",
        observation_ids=["legacy_direct"],
        pass_eligible=True,
    )


class ToolSemanticAssessment(BaseModel):
    """Pass-eligibility result for one statically extracted tool/action."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    conservative_effect: ActionEffect
    identity: ToolIdentityAssessment = Field(default_factory=_legacy_direct_identity)
    binding: BindingSemanticAssessment = Field(default_factory=_legacy_direct_binding)
    effect: EffectSemanticAssessment
    authority: AuthoritySemanticAssessment
    pass_eligible: bool


class AuthSchemeRequirement(BaseModel):
    """One OpenAPI security-scheme requirement inside an OR alternative."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    type: str | None = None
    scopes: list[str] = Field(default_factory=list)


class AuthAlternative(BaseModel):
    """One OpenAPI security requirement object (OR across alternatives)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schemes: list[AuthSchemeRequirement] = Field(default_factory=list)
    anonymous: bool = False


class AuthInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str | None = None
    scopes: list[str] = Field(default_factory=list)
    credential_mode: str | None = None
    source: str | None = None
    mode: AuthorityMode = "unknown"
    explicit: bool = False
    inherited: bool = False
    alternatives: list[AuthAlternative] = Field(default_factory=list)
    # Source adapters preserve malformed annotations here so the semantic
    # resolver can fail closed without losing the rest of the tool inventory.
    invalid_annotations: list[str] = Field(default_factory=list)


#: ``Tool.extraction["surface"]`` — an adapter's answer to "did you read the
#: whole tool surface, or only report what you could see?".
#:
#: Only an adapter writes ``extraction``; no loader copies it out of a parsed
#: input file, so unlike ``annotations`` this claim cannot be self-declared by
#: an untrusted artifact. Absence of the key is *not* ``SURFACE_PARTIAL`` with
#: extra steps — it means the adapter has no answer, which every consumer must
#: treat as incomplete. Defined here so the producers (``inputs/*``) and the
#: consumer (``core.semantic_assessment``) share one spelling rather than two
#: string literals that have to agree (#393).
SURFACE_ENUMERATED = "enumerated"
SURFACE_PARTIAL = "partial"

#: Source types whose MCP hints were read out of the tool server's own source
#: code rather than out of the contract it publishes to clients (#658).
SOURCE_READ_ANNOTATION_SOURCE_TYPES = frozenset({"mcp_server_source"})
#: The MCP hints that route reads, and the only annotation keys the gate governs.
ANNOTATION_HINT_KEYS = frozenset({"readOnlyHint", "destructiveHint"})


def annotation_hints_are_effect_evidence(tool: Tool) -> bool:
    """Whether this tool's ``readOnlyHint``/``destructiveHint`` may count as evidence.

    ``False`` for a hint read from source. The route reads it so the one check
    built to doubt it has something to doubt; every effect reading ignores it.
    Measured before this gate existed, a FastMCP ``readOnlyHint: true`` read
    from source moved ``transfer_funds`` from ``write`` to ``read`` with no
    finding and closed three of eight open effect questions — the server
    answering, about itself, what a reviewer had been asked. That is the #268
    shape, and the medium extraction ceiling does not prevent it: it only keeps
    the action from passing, not its effect from being lowered.
    """

    return tool.source_type not in SOURCE_READ_ANNOTATION_SOURCE_TYPES


class ToolParameter(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    type: str | None = None
    required: bool = False
    description: str | None = None
    enum: list[Any] | None = None
    minimum: float | int | None = None
    maximum: float | int | None = None
    format: str | None = None
    default: Any = None
    risk_hints: list[str] = Field(default_factory=list)


class ToolRiskHint(BaseModel):
    model_config = ConfigDict(extra="allow")

    tag: str
    source: str
    confidence: Confidence
    basis: EvidenceBasis = "unknown"
    provenance_kind: ProvenanceKind = "static_declaration"
    evidence: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def bind_provenance_to_basis(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        payload = dict(value)
        basis = payload.get("basis", "unknown")
        payload["provenance_kind"] = provenance_for_evidence_basis(
            basis,
            payload.get("provenance_kind", "static_declaration"),
        )
        return payload


class Tool(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    provider: str | None = None
    native_locator: str | None = None
    observation_id: str | None = None
    observation_ids: list[str] = Field(default_factory=list)
    description: str | None = None
    source_type: str
    source_id: str | None = None
    source_ref: str | None = None
    source_location: str | None = None
    source_path: str | None = None
    source_start_line: int | None = None
    source_end_line: int | None = None
    source_start_column: int | None = None
    source_pointer: str | None = None
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    parameters: list[ToolParameter] = Field(default_factory=list)
    function_signature: str | None = None
    annotations: dict[str, Any] = Field(default_factory=dict)
    auth: AuthInfo = Field(default_factory=AuthInfo)
    risk_hints: list[ToolRiskHint] = Field(default_factory=list)
    owner: str | None = None
    extraction_confidence: Confidence = "low"
    extraction: dict[str, Any] = Field(default_factory=dict)
    # Per-field donor provenance for evidence a reviewed binding preserved from
    # a *member* observation rather than the primary one. Backfilling keeps the
    # evidence but the row keeps the primary's locators, so a finding raised on
    # a backfilled field would cite an artifact that does not contain it — the
    # restored free-form-output finding pointed at an inventory JSON with no
    # output schema at all (#386 review). Keyed by Tool field name
    # (``output_schema``, ``auth.source``, …); values are ``SourceReference``
    # kwargs for the observation that actually supplied the value.
    #
    # In-memory only, like the assessments below: report schemas expose
    # provenance through their own versioned models, and ``tool_finding``
    # consumes this to point a finding at its real source.
    evidence_provenance: dict[str, dict[str, Any]] = Field(
        default_factory=dict,
        exclude=True,
    )
    # In-memory semantic resolution. Excluded from generic Tool dumps because
    # report schemas expose this evidence through their own versioned models.
    semantic_assessment: ToolSemanticAssessment | None = Field(
        default=None,
        exclude=True,
    )
    identity_assessment: ToolIdentityAssessment | None = Field(
        default=None,
        exclude=True,
    )
    binding_assessment: BindingSemanticAssessment | None = Field(
        default=None,
        exclude=True,
    )
    resolved_controls: list[str] = Field(default_factory=list, exclude=True)
    # The ``tool_sources[].id`` values whose loaded results contributed an
    # observation to this canonical action — a *list* because a reviewed
    # ``tool_identity`` binding can merge observations from several configured
    # sources, and a declaration on one of them does not speak for the others.
    #
    # In-memory, like the assessments: it is a join between the manifest and
    # the catalog, not a fact about the tool that any report publishes.
    configured_source_ids: list[str] = Field(default_factory=list, exclude=True)

    @model_validator(mode="after")
    def normalize_extraction_confidence(self) -> Tool:
        raw_confidence = self.extraction.get("confidence")
        if isinstance(raw_confidence, str) and raw_confidence in get_args(Confidence):
            self.extraction_confidence = parse_confidence(raw_confidence)
        else:
            self.extraction["confidence"] = self.extraction_confidence
        return self


class Agent(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    source: dict[str, Any] = Field(default_factory=dict)
    instructions: dict[str, Any] = Field(default_factory=dict)
    declared_purpose: list[str] = Field(default_factory=list)
    prohibited_actions: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    tool_ids: list[str] = Field(default_factory=list)
    handoffs: list[str] = Field(default_factory=list)
    guardrails: dict[str, Any] = Field(default_factory=dict)
    extraction: dict[str, Any] = Field(default_factory=dict)


class ToolkitScopeBound(BaseModel):
    """Statically-parsed least-privilege bound on a dynamically-loaded agent toolkit.

    Some agent toolkits (e.g. ``stripe_agent_toolkit``) expose their tools
    through a runtime factory (``*toolkit.get_tools()``) that the static
    extractor cannot enumerate. What IS statically parseable is the
    *configuration* passed to the toolkit constructor — an explicit
    allowlist of ``resource:verb`` permissions. Capturing that bound lets
    the verifier diff it base-vs-head and catch a silent broadening (the
    allowlist removed or widened) even though the individual tools stay
    opaque.

    ``bounded`` is ``True`` when the constructor declared an explicit
    permission allowlist; ``scopes`` is that allowlist (sorted, normalized
    to ``resource:verb``). ``bounded=False`` means no configuration was
    supplied, so the full toolkit surface is mounted (the broadest state) —
    ``scopes`` is empty in that case and is NOT a least-privilege grant.
    """

    model_config = ConfigDict(extra="allow")

    provider: str
    constructor: str
    bounded: bool
    scopes: list[str] = Field(default_factory=list)
    binding: str | None = None
    source_ref: str | None = None
    source_line: int | None = None
    # Config-bound capability detection
    # (docs/engineering/config-bound-capability-detection.md): how the
    # constructor's authority-bearing argument was bound.
    #
    # - ``"literal"`` — parsed to an explicit allowlist (``scopes`` above).
    # - ``"absent"``  — no authority argument; the framework defaults mount.
    # - ``"config"``  — statically traceable to a config read (json/yaml/toml
    #   load, ``os.environ``, pydantic settings); the effective surface is
    #   configuration-defined and NOT statically enumerable.
    # - ``"unknown"`` — present but not statically readable. Never fires the
    #   removal check (the design doc's false-positive guard).
    # - ``None``      — legacy fact (pre-feature report round-trip); treated
    #   per ``bounded`` by the decoders.
    config_binding: Literal["literal", "config", "absent", "unknown"] | None = None
    # Repo-relative path of the config file feeding a ``"config"`` binding
    # when the read named a literal path; ``None`` for env/settings reads.
    config_path: str | None = None


#: How much a static reader established about one argument of a remote
#: binding. Every axis of :class:`AgentRemoteBinding` carries one of these
#: beside its value, so "nothing was read" and "nothing is there" can never
#: collapse into the same claim.
#:
#: - ``"literal"``                — a literal value was read from source.
#: - ``"environment_reference"``  — one or more ``os.environ`` / ``os.getenv``
#:   *names* were read. The name, never a value: nothing reads the process
#:   environment and a name establishes no privilege level.
#: - ``"redacted"``               — a value was read and is deliberately
#:   withheld (credential material written literally into source or into a
#:   URL). See the module note on why the withheld bytes are also excluded
#:   from the comparison hash.
#: - ``"unresolved"``             — the argument is present and is not
#:   statically readable (a dynamic expression, a shadowed or rebound name).
#: - ``"absent"``                 — the argument is not present at all.
#: - ``"not_read"``               — this adapter path does not read the
#:   argument. Distinct from ``"absent"``: it is a statement about the
#:   reader, so a coverage gap stays visible instead of reading as a
#:   connection that carries nothing.
RemoteBindingStatus = Literal[
    "literal",
    "environment_reference",
    "redacted",
    "unresolved",
    "absent",
    "not_read",
]


class AgentRemoteBinding(BaseModel):
    """One agent -> remote tool-surface binding, read statically.

    A remote binding is a capability in its own right, independent of whether
    the leaves behind it were enumerated: *this agent will call whatever
    ``<endpoint>`` advertises, under ``<credential reference>``, restricted to
    ``<filter>``*. The three are separate axes on purpose — supplying a leaf
    inventory completes a different claim and must never clear a change to any
    of them (#538).

    Identity is ``agent`` + ``source_id`` + ``slot`` and nothing else — see
    ``core.remote_bindings.policy_key_for`` for why each component is there.
    ``source_ref`` carries the file and line for reviewer evidence and is
    deliberately excluded from every key and hash, so line movement,
    reformatting and comments produce no delta.

    Nothing here is executed, imported, connected to, or looked up in the
    process environment.
    """

    model_config = ConfigDict(extra="allow")

    agent: str
    source_id: str
    #: Stable discriminator between several bindings of one agent: the
    #: module-level variable the toolset was assigned to, else ``"#<n>"`` for
    #: the n-th inline construction in that agent's tool list. Never a line
    #: number.
    slot: str
    provider: str
    transport: str | None = None
    transport_status: RemoteBindingStatus = "not_read"
    #: The literal endpoint, already redacted. Never carries userinfo or a
    #: sensitive query value.
    endpoint: str | None = None
    endpoint_status: RemoteBindingStatus = "not_read"
    #: The environment variable *name* the endpoint is read from, when the
    #: endpoint is an environment reference.
    endpoint_env_ref: str | None = None
    #: ``"<where>=<ENV_NAME>"`` entries, sorted. ``where`` names the argument
    #: the reference was found in (``headers.Authorization``, ``env.API_KEY``,
    #: ``url``), so a reviewer can open the line.
    credential_refs: list[str] = Field(default_factory=list)
    credential_status: RemoteBindingStatus = "not_read"
    tool_filter: list[str] = Field(default_factory=list)
    filter_status: RemoteBindingStatus = "not_read"
    #: Leaf coverage for this binding, kept out of every connection axis: a
    #: supplied inventory supplements the binding and cannot conceal a change
    #: to it.
    inventory_path: str | None = None
    #: Machine reason codes for what this reader could not establish.
    limitations: list[str] = Field(default_factory=list)
    #: ``file:line`` — reviewer evidence only, never identity.
    source_ref: str | None = None


#: A ``tool_issues`` key for a guess whose real binding could be any of the
#: agent's tools, not one this reader can name (#879 review).
ANY_TOOL = "*"

#: What a ``tool_issues`` reason doubts (#1146), recorded by the reader that
#: writes it, never read back from its text. Which definition the name is
#: bound to: a same-named definition bound more than once, an import
#: fallback, a lazy ``__getattr__``, code run first that could rebind it.
DOUBT_DEFINITION_IDENTITY = "definition_identity"
#: Which file an import search reaches: ``sys.path`` or an import-search
#: carrier the read does not follow. A whole-program doubt (#1147 D1).
DOUBT_IMPORT_SEARCH = "import_search"
#: Whether the agent's construction holds the binding: its constructor or
#: callers were not proved, or the binding is a refused constructor's
#: initializer member.
DOUBT_CONSTRUCTION = "construction"
#: The agent's declared settings were not read or conflict.
DOUBT_SETTINGS = "settings"


def joined_doubts(
    issues: dict[str, str], doubts: dict[str, list[str]], names: Iterable[str], doubt: str
) -> dict[str, list[str]]:
    """``doubts`` after one more reason of kind ``doubt`` is joined to each of ``names``.

    A reason already there without a recorded kind stays unclassified: the
    joined reason is then left without one too, never classified by its last
    part alone (#1146).
    """

    joined = dict(doubts)
    for name in names:
        if name in issues and name not in doubts:
            continue
        joined[name] = list(dict.fromkeys((*doubts.get(name, ()), doubt)))
    return joined


class AgentBindingObservation(BaseModel):
    """One framework parser's normalized, agent-level binding observation."""

    model_config = ConfigDict(extra="forbid")

    agent: str
    source_id: str | None = None
    source: str
    source_pointer: str | None = None
    tool_names: list[str] = Field(default_factory=list)
    #: ``tool_name -> native locator`` of the definition the reader resolved
    #: the name to (#864). Two definitions may share a tool name in one source
    #: — ``lookup`` in two modules, bound to two agents — and a name alone
    #: cannot say which one this agent binds.
    tool_locators: dict[str, str] = Field(default_factory=dict)
    #: ``tool_name -> why`` for a tool bound on a guess: the reader named a
    #: definition for it but could not establish that it is the one bound
    #: (#879 review). The binding is reported, never as established.
    tool_issues: dict[str, str] = Field(default_factory=dict)
    #: ``tool_name -> [DOUBT_*, ...]``: what each ``tool_issues`` reason
    #: doubts, one entry per part the reason joins (#1146). A reason without
    #: an entry doubts something this field does not classify.
    tool_issue_doubts: dict[str, list[str]] = Field(default_factory=dict)
    #: ``handoff_name -> why`` for a handoff whose target agent the reader
    #: named on a guess or could not identify: which agent it is is not
    #: established (#1146 review). Always a definition-identity doubt.
    handoff_issues: dict[str, str] = Field(default_factory=dict)
    #: ``tool_name -> ["file:line", ...]``: the constructions of this agent
    #: that list the tool, when one name is constructed more than once in the
    #: source (#872). Where each binding is, not which one runs.
    tool_sites: dict[str, list[str]] = Field(default_factory=dict)
    #: ``tool_name -> [condition, ...]`` for a tool the agent's list holds only
    #: under a condition -- a branch of ``a if c else b`` or ``a or b``, or a
    #: comprehension's filter (#909). Each entry is one alternative, its
    #: conditions joined with "and"; a tool the list also holds unconditionally
    #: has no entry. Source text, never evaluated.
    tool_conditions: dict[str, list[str]] = Field(default_factory=dict)
    handoff_names: list[str] = Field(default_factory=list)
    #: Caller and construction locations for a resolved handoff/sub-agent.
    handoff_sites: dict[str, list[str]] = Field(default_factory=dict)
    #: ``handoff_name -> [condition, ...]``: the same, for a handoff target.
    handoff_conditions: dict[str, list[str]] = Field(default_factory=dict)
    #: ``binding name -> {identity, location, unread}`` for each tool the agent
    #: binds as an object (#910): an MCP server or toolset, an agent exposed as
    #: a tool, a hosted or built-in tool. Read only for ``diff --application``
    #: (``inputs/object_tools.py``); never a catalog tool, so ``scan`` and the
    #: binding graph see nothing new.
    object_bindings: dict[str, dict[str, Any]] = Field(default_factory=dict)
    tools_complete: bool = True
    handoffs_complete: bool = True
    issues: list[str] = Field(default_factory=list)
    #: Reader-owned constructor causes by construction pointer. Internal
    #: routing provenance, never inferred from warning prose or annotations.
    constructor_issues: dict[str, str] = Field(default_factory=dict, exclude=True)
    #: Whether the constructor cause is code that can rebind any name in the
    #: agent's own module (``python_imports.Rebinding`` with no names): a doubt
    #: about every definition the agent binds, the ones a list read at the other
    #: side adds or removes included (#1147 review). Internal, like the above.
    constructor_rebinds_any: bool = Field(default=False, exclude=True)
    #: When a builder's parameters supply this agent's capability lists: the
    #: builder functions they pass through, innermost first, as ``(path,
    #: line, name)`` (scope-relative), and the calls that supplied them
    #: (#1148). Any other call of one of those builders constructs another
    #: agent under this name. Internal, like the above.
    supplying_builders: list[tuple[str, int, str]] = Field(default_factory=list, exclude=True)
    supplying_calls: list[str] = Field(default_factory=list, exclude=True)
    #: Internal source-label provenance; never a deployed agent-name assertion.
    source_identity_fallback: bool = Field(default=False, exclude=True)
    #: Qualified construction labels, independent of a clone's display identity.
    source_construction_labels: list[str] = Field(default_factory=list, exclude=True)
    #: Source-read clone settings; not bindings or runtime behavior assertions.
    agent_settings: dict[str, str] = Field(default_factory=dict, exclude=True)
    agent_settings_issues: list[str] = Field(default_factory=list, exclude=True)


class SourceSurfaceOmission(BaseModel):
    """A subject an adapter read and could not carry into the catalog.

    The typed counterpart to a warning string. Adapters already *say* when
    they drop an entry — ``Skipping non-object MCP tool entry`` — but only in
    prose, and prose cannot be told apart from the many warnings that report
    degraded confidence about a tool that *did* enter the catalog. The
    exclusion ledger needs the difference: it once mapped every warning to
    "part of that input never entered the catalog", which was false of most of
    them (PR #404 review).

    ``warning`` is the exact text the adapter appended alongside, so the row
    joins to the ``source_warning`` evidence gap that carries it. Populate this
    only where an entry is genuinely dropped.
    """

    model_config = ConfigDict(extra="forbid")

    #: What was omitted, in a form that names it without quoting file content
    #: (``tools[3]``). The reader locates it through ``source_id`` + this.
    subject: str
    #: Stable token for the kind of omission.
    reason: str
    #: One sentence a reviewer can act on.
    detail: str
    #: The source warning reporting this omission — the gap subject it joins to.
    warning: str


class LoadedToolSource(BaseModel):
    source_id: str
    source_type: str
    # The ``tool_sources[].id`` this result was produced *for*, when the
    # dispatcher can prove one. **Not** ``source_id``: that is minted by the
    # adapter, and the two namespaces overlap. A per-scan adapter with no
    # configured entry at all mints a fixed id (``openai_api``), which a
    # configured MCP row is free to reuse as its own ``id`` — and a
    # ``codex_config`` entry emits one id per MCP server it read, under any of
    # ``mcp_json:``, ``codex_config_mcp:``, or
    # ``codex_plugin_config_mcp:<plugin>:``, so it is never one-to-one with the
    # entry and is a server name rather than one an adopter wrote. Joining
    # declarations on ``source_id`` therefore applied one source's reviewed
    # authority to another's actions, and failed to apply it to the source it
    # was written for (#410 review).
    #
    # ``None`` when nothing in ``tool_sources`` configures this result.
    configured_source_id: str | None = None
    tools: list[Tool] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    # Explanatory loader evidence, separate from actual surface omissions.
    recovery_evidence: list[SourceRecoveryEvidence] = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    # Entries this source dropped. Empty for every adapter that has not been
    # taught to record them, which is why the exclusion ledger reports what it
    # can prove rather than guessing from `warnings`.
    omissions: list[SourceSurfaceOmission] = Field(default_factory=list)
    # Statically-parsed least-privilege bounds on dynamically-loaded
    # toolkits found in this source (e.g. ``stripe_agent_toolkit``). Empty
    # for sources that declare no recognized agent-toolkit constructor.
    toolkit_bounds: list[ToolkitScopeBound] = Field(default_factory=list)
    # Agent -> remote tool-surface bindings read from this source (#538).
    # Carried beside ``toolkit_bounds`` because it answers the same shape of
    # question — what did the constructor bound, when the leaves behind it are
    # not enumerable — for a remote endpoint rather than a local factory.
    # Empty for every source that declares no recognized remote binding.
    remote_bindings: list[AgentRemoteBinding] = Field(default_factory=list)
    # Framework-owned observations about Agent(...) wiring. These are kept
    # separate from Tool.annotations so catalog-controlled metadata can never
    # become authority-bearing binding evidence.
    binding_observations: list[AgentBindingObservation] = Field(default_factory=list)
    # Reader-owned observations, never derived from catalog annotations.
    guard_dependencies: list[GuardDependencyEvidence] = Field(default_factory=list)
    operation_evidence: list[DeclaredOperation] = Field(default_factory=list)
    # For a reviewed tool inventory declared with
    # ``<framework>.tool_inventories[].source_id``: the id of the source whose
    # surface this file enumerates. ``build_tool_identity_catalog`` turns it
    # into reviewed identity bindings, so an inventory *completes* the source
    # that raised ``incomplete_surface`` instead of shadowing it with
    # same-named duplicates (#386). ``None`` for every other source, including
    # an inventory declared without the field.
    completes_source_id: str | None = None
    # True for a source loaded from a ``<framework>.tool_inventories`` entry.
    # Kept separate from ``completes_source_id`` because the *unbound* case is
    # the one that needs naming: an inventory that completes nothing while
    # duplicating names the extracted sources already produced is the exact
    # degraded shape #386 reported, and it has to be distinguishable from an
    # ordinary source to be reported at all.
    is_tool_inventory: bool = False


# ---------------------------------------------------------------------------
# Typed Action / Scope / SideEffect domain types.
#
# These are *in-memory* representations used by the action-surface and
# risk-hint machinery. The canonical wire shapes remain:
#
# - ``schemas.surfaces.ActionFact`` for action snapshots (extra="forbid").
# - ``AuthInfo.scopes: list[str]`` and ``ActionFact.required_scopes:
#   list[str]`` for scope serialization.
# - ``ActionFact.effect: ActionEffect`` + ``risk_tags: list[str]`` for
#   side-effect serialization.
#
# Adding these types is purely additive — no field on any wire model
# changes, and ``report_schema_version`` does not bump.
# ---------------------------------------------------------------------------


# Verb tokens recognized when parsing a scope's verb position. Read/write
# subsets drive ``Scope.is_read`` / ``Scope.is_write`` without forcing a
# strict format on user scope strings — unknown verbs leave both as False.
_SCOPE_VERB_TOKENS: frozenset[str] = frozenset(
    {
        "*",
        "admin",
        "all",
        "create",
        "delete",
        "destroy",
        "execute",
        "get",
        "list",
        "manage",
        "read",
        "run",
        "send",
        "update",
        "view",
        "write",
    }
)
_SCOPE_READ_VERBS: frozenset[str] = frozenset({"get", "list", "read", "view"})
_SCOPE_WRITE_VERBS: frozenset[str] = frozenset(
    {
        "admin",
        "create",
        "delete",
        "destroy",
        "execute",
        "manage",
        "run",
        "send",
        "update",
        "write",
    }
)


class Scope(BaseModel):
    """Typed view of a permission scope string.

    The canonical wire form is the original ``raw`` string — this type
    is the in-memory derivation used for matching and least-privilege
    reasoning. The parser is permissive: it never raises, and unknown
    shapes fall back to a single-``provider`` form.

    Supported shapes:

    - ``provider:resource:verb``    — Stripe-, AWS-, K8s-style triples.
    - ``provider:resource``         — GitHub-style ``repo:status``.
    - ``provider.resource.verb``    — OpenAI / dot-separated APIs.
    - ``provider:*``                — broad on resource (``Scope.is_broad`` is True).
    - ``provider:resource:*``       — broad on verb (AWS-style; ``Scope.is_broad`` is True).
    - ``admin``, ``*``              — broad tokens (no structural parts).

    Wildcard slotting is **position-dependent** — the wildcard occupies
    whatever slot it would naturally fill by position. ``is_broad()``
    returns True regardless of which slot it ended up in, and
    ``is_read()`` / ``is_write()`` always return False for a wildcard
    verb because ``"*"`` is not a canonical action verb.
    """

    model_config = ConfigDict(frozen=True)

    raw: str
    provider: str | None = None
    resource: str | None = None
    verb: str | None = None

    @classmethod
    def parse(cls, raw: str) -> Scope:
        """Parse a scope string into typed parts. Never raises."""
        raw_str = (raw or "").strip()
        if not raw_str:
            return cls(raw="")
        normalized = raw_str.lower()
        # Broad single-token short-circuits — keep structural parts empty
        # so least-privilege checks don't try to match by provider.
        if normalized in {"*", "admin"}:
            return cls(raw=raw_str)
        if ":" in raw_str:
            return cls._from_parts(raw_str, raw_str.split(":"))
        if "." in raw_str:
            return cls._from_parts(raw_str, raw_str.split("."))
        if "/" in raw_str:
            return cls._from_parts(raw_str, raw_str.split("/"))
        return cls(raw=raw_str, provider=raw_str)

    @classmethod
    def _from_parts(cls, raw: str, parts: list[str]) -> Scope:
        cleaned = [part.strip() for part in parts if part.strip()]
        if not cleaned:
            return cls(raw=raw)
        if len(cleaned) == 1:
            if cleaned[0] == "*":
                return cls(raw=raw)
            return cls(raw=raw, provider=cleaned[0])
        # Wildcard slotting is position-dependent — the wildcard always
        # occupies the slot that part would naturally occupy by position:
        #
        # - 2-part ``provider:*`` → resource is ``"*"``, verb is ``None``.
        #   2-part scopes have no canonical verb position, so the trailing
        #   token is treated as a resource regardless of value.
        # - 3+-part ``provider:resource:*`` → resource is concrete, verb is
        #   ``"*"``. This matches AWS IAM / GCP-style wildcards where the
        #   action axis is the rightmost position (``s3:bucket:*`` means
        #   "all actions on the bucket").
        #
        # In every case ``is_broad()`` returns True via
        # ``core.heuristics.is_broad_scope`` regardless of which slot the
        # wildcard ended up in, so least-privilege gating is unaffected
        # by the slot choice. ``is_read()``/``is_write()`` always return
        # False for ``verb="*"`` because ``"*"`` is not in the
        # _SCOPE_READ_VERBS / _SCOPE_WRITE_VERBS sets.
        if len(cleaned) == 2:
            if cleaned[-1] == "*":
                return cls(raw=raw, provider=cleaned[0], resource="*")
            tail = cleaned[-1].lower()
            if tail in _SCOPE_VERB_TOKENS:
                return cls(raw=raw, provider=cleaned[0], verb=cleaned[-1])
            return cls(raw=raw, provider=cleaned[0], resource=cleaned[-1])
        # 3+ parts.
        provider = cleaned[0]
        if cleaned[-1] == "*":
            resource = ":".join(cleaned[1:-1]) if len(cleaned) > 2 else None
            return cls(raw=raw, provider=provider, resource=resource, verb="*")
        tail = cleaned[-1].lower()
        if tail in _SCOPE_VERB_TOKENS:
            resource = ":".join(cleaned[1:-1]) if len(cleaned) > 2 else None
            return cls(raw=raw, provider=provider, resource=resource, verb=cleaned[-1])
        return cls(raw=raw, provider=provider, resource=":".join(cleaned[1:]))

    def is_broad(self) -> bool:
        """True for wildcard / admin-equivalent scope strings.

        Delegates to ``core.heuristics.is_broad_scope`` so manifest-level
        broad-scope checks and per-scope checks agree on the rule.
        """
        return is_broad_scope(self.raw)

    def is_write(self) -> bool:
        verb = (self.verb or "").lower()
        return verb in _SCOPE_WRITE_VERBS

    def is_read(self) -> bool:
        verb = (self.verb or "").lower()
        return verb in _SCOPE_READ_VERBS

    def __str__(self) -> str:
        return self.raw


# Effect tiers that always count as high-risk regardless of risk-tag set.
# Mirrors the catalog used by ``core/lenses/action_surface.py`` for
# severity classification AND the legacy ``core.risk_hints.HIGH_RISK_TAGS``
# set (the canonical-mapped versions) so the typed ``SideEffect.is_high_risk``
# never under-reports relative to the legacy ``is_high_risk_tool``
# predicate. The mapping back to legacy tags:
#
# - destructive             ← destructive
# - external_communication  ← external_write / customer_communication
# - financial_write         ← financial_action
# - production_operation    ← infrastructure_change → production_ops
# - code_execution          ← code_execution
# - privileged_data_access  ← sensitive_data_access → privileged_data
# - identity_access         ← (not in legacy HIGH_RISK_TAGS; typed-only
#                              escalation, strictly more conservative)
_HIGH_RISK_EFFECTS: frozenset[str] = frozenset(
    {
        "code_execution",
        "destructive",
        "external_communication",
        "financial_write",
        "identity_access",
        "privileged_data_access",
        "production_operation",
    }
)


class SideEffect(BaseModel):
    """Typed side-effect profile of an Action / Tool.

    Replaces the ``risk_tags: list[str]`` string-bag pattern by capturing
    each independently-derivable side-effect property in its own field.
    The flat ``risk_tags`` list remains the wire representation; this
    type is the in-memory view used by checks and the diff machinery.

    ``effect`` is the canonical effect tier (matches
    ``schemas.surfaces.ActionEffect``). The remaining boolean fields are
    structural facts that are independent of the effect tier — a tool
    can be both ``effect="write"`` and ``handles_sensitive_data=True``.
    """

    model_config = ConfigDict(frozen=True)

    effect: ActionEffect
    externally_visible: bool = False
    handles_sensitive_data: bool = False
    financial: bool = False
    code_execution: bool = False
    reversibility: Literal["reversible", "irreversible", "unknown"] = "unknown"
    idempotency_known: bool | None = None

    @property
    def is_high_risk(self) -> bool:
        """Canonical high-risk classifier for severity / gating.

        Maintains the invariant that
        ``tool_side_effect(tool).is_high_risk`` is True whenever the
        legacy ``core.risk_hints.is_high_risk_tool(tool)`` is True.
        Both ``effect`` and the structural fields contribute so that a
        tool whose declared effect tier is lower than its
        ``handles_sensitive_data`` / ``financial`` / ``code_execution``
        signals still classifies as high-risk.
        """
        if self.effect in _HIGH_RISK_EFFECTS:
            return True
        return self.financial or self.code_execution or self.handles_sensitive_data


class Action(BaseModel):
    """Typed runtime representation of an Action.

    Mirror of ``schemas.surfaces.ActionFact`` with two upgrades:

    - ``scopes: list[Scope]`` instead of ``list[str]`` — typed view for
      least-privilege reasoning and broad-scope detection.
    - ``side_effect: SideEffect`` instead of a string-bag mix of
      ``effect`` + ``risk_tags`` — typed view for severity logic.

    ``risk_tags`` is retained as a parallel ``list[str]`` so the typed
    Action serializes cleanly back to the wire ``ActionFact`` shape via
    ``core.lenses.action_surface.action_to_fact``. Outside the action-
    surface pipeline, code should prefer ``side_effect`` for branching.
    """

    model_config = ConfigDict(extra="forbid")

    action_id: str
    agent_id: str
    tool_id: str
    tool_name: str
    provider: str
    source_type: str
    source_id: str | None = None
    source_ref: str | None = None
    source_location: str | None = None
    source_path: str | None = None
    source_start_line: int | None = None
    source_end_line: int | None = None
    source_start_column: int | None = None
    source_pointer: str | None = None
    operation: str
    side_effect: SideEffect
    risk_tags: list[str] = Field(default_factory=list)
    scopes: list[Scope] = Field(default_factory=list)
    approval_required: bool | None = None
    approval_threshold: str | None = None
    safeguard_idempotency: bool | None = None
    safeguard_audit_log: bool | None = None
    safeguard_rollback: bool | None = None
    safeguard_dry_run: bool | None = None
    evidence_owner: str | None = None
    evidence_runbook: str | None = None
    evidence_approval_ticket: str | None = None
    input_fields: list[str] = Field(default_factory=list)
    required_input_fields: list[str] = Field(default_factory=list)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    parameters_for_hash: list[dict[str, Any]] = Field(default_factory=list)
    semantic_assessment: ToolSemanticAssessment | None = None

    @property
    def scope_strings(self) -> list[str]:
        """Wire-format projection of ``scopes`` — preserves user input order."""
        return [scope.raw for scope in self.scopes]

    @property
    def has_broad_scope(self) -> bool:
        return any(scope.is_broad() for scope in self.scopes)

    @property
    def effect(self) -> ActionEffect:
        """Convenience alias — matches ``ActionFact.effect``."""
        return self.side_effect.effect
