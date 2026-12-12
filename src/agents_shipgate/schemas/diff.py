"""Wire contracts of the two advisory diff commands.

The commands assemble dictionaries, omitting conditional keys entirely.
TypedDict keeps absent fields distinct from fields explicitly set to null.
Only the schema generator imports these models, keeping the CLI lazy.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, NotRequired, TypedDict

from pydantic import Field, NonNegativeInt, PositiveInt, with_config

from agents_shipgate.schemas.capability_diff import CapabilityDiffRow
from agents_shipgate.schemas.common import ProvenanceKind
from agents_shipgate.schemas.host_comparison import (
    HostComparisonCoverage,
    HostComparisonLimit,
    HostComparisonReview,
)
from agents_shipgate.schemas.semantic import (
    EffectEvidenceStatus,
    EvidenceBasis,
    SemanticActionEffect,
)
from agents_shipgate.schemas.verification_identity import (
    GIT_OBJECT_PATTERN,
    VerificationEngineRequirement,
)

GitObject = Annotated[str, Field(pattern=GIT_OBJECT_PATTERN)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Side = Literal["base", "head"]
Change = Literal["added", "removed", "changed"]


@with_config(extra="forbid")
class _Record(TypedDict):
    pass


class ApplicationNotice(_Record):
    mode: Literal["application"]
    message: str
    command: str | None


class HostNotice(_Record):
    mode: Literal["host"]
    message: str
    command: str | None


class CapabilityDiff(_Record):
    """Advisory host configuration comparison. Only a committed head has head_ref and head_commit."""

    capability_diff_schema_version: Literal["0.4"]
    workspace: str
    base_ref: str
    base_commit: GitObject
    head_ref: NotRequired[str]
    head_commit: NotRequired[GitObject]
    comparison_status: Literal["comparable", "partial", "incomparable"]
    incomparable_reasons: list[str]
    rows: list[CapabilityDiffRow]
    unchanged_limits: list[HostComparisonLimit]
    coverage: HostComparisonCoverage | None
    review: HostComparisonReview | None
    static_analysis_only: Literal[True]
    other_surface: NotRequired[ApplicationNotice]


class ScopeRelation(_Record):
    scope: str
    base_scope: str
    changed: list[str]
    agent_files: list[str]
    via: list[str]
    outside: list[str]


class DerivedScope(_Record):
    mode: Literal["derived"]
    scopes: list[str]
    reason: str
    changed_files: list[str]
    relations: list[ScopeRelation]
    limits: list[str]


class ExplicitScope(_Record):
    mode: Literal["explicit"]
    scopes: Annotated[list[str], Field(min_length=1, max_length=1)]
    base_scope: str
    reason: str


class ApplicationSource(_Record):
    type: Literal["openai_agents_sdk", "google_adk"]
    path: str


class ApplicationAgent(_Record):
    name: str
    source: str
    location: str | None


class CoverageGap(_Record):
    source: str | None
    agent: str | None
    tool: str | None
    affects: Literal["binding_presence", "implementation", "identity_correspondence"]
    reason: str


class HeadSide(_Record):
    requested_ref: str
    compared_commit: GitObject
    tree: GitObject
    scope: str | None
    scopes: NotRequired[list[str]]
    status: Literal["complete", "partial", "absent", "not_selected"]
    sources: list[ApplicationSource]
    agents: list[ApplicationAgent]
    binding_count: NonNegativeInt
    limits: list[str]
    coverage_gaps: list[CoverageGap]
    excluded_tests: list[str]


class BaseSide(HeadSide):
    requested_commit: GitObject


class SourceMove(_Record):
    base_source: str
    head_source: str
    basis: Literal["git_rename_identical_blob"]


class Definition(_Record):
    source: str
    line: PositiveInt | None
    implementation_sha256: Digest | None


class ReachLimit(_Record):
    at: str
    why: str


class ModelInput(_Record):
    param: str
    into: str


class _Reached(_Record):
    library: str
    at: str
    via: list[str]
    credential_sources: NotRequired[list[dict[str, Any]]]
    model_supplied: NotRequired[list[ModelInput]]


class HTTPCall(_Reached):
    method: str | None
    url: str
    effect: SemanticActionEffect | None
    graphql: NotRequired[str]
    fields: NotRequired[list[dict[str, Any]]]


class LibraryEffect(_Reached):
    family: str
    operation: str
    call: str
    service: NotRequired[str]
    target: NotRequired[str]
    statement: NotRequired[str]
    shell: NotRequired[Literal[True]]
    host: NotRequired[list[str]]
    value_sha256: NotRequired[Digest]


class ReachClaim(_Record):
    effect: SemanticActionEffect
    at: str
    method: NotRequired[str | None]
    url: NotRequired[str]
    graphql: NotRequired[str]
    family: NotRequired[str]
    operation: NotRequired[str]
    call: NotRequired[str]
    target: NotRequired[str]
    calls: NotRequired[NonNegativeInt]
    effects: NotRequired[NonNegativeInt]


class Reach(_Record):
    calls: list[HTTPCall]
    effects: NotRequired[list[LibraryEffect]]
    limits: list[ReachLimit]
    more_limits: NotRequired[PositiveInt]
    effect: SemanticActionEffect | None
    effect_claims: list[ReachClaim]


class EffectClaim(_Record):
    value: str
    source: str
    basis: EvidenceBasis
    at: str | None


class EffectEvidence(_Record):
    conservative_effect: SemanticActionEffect
    status: EffectEvidenceStatus
    claims: list[EffectClaim]


class ImportedSource(_Record):
    path: str
    sha256: Digest


class ImportPath(_Record):
    reference: str
    steps: list[dict[str, Any]]
    inputs: list[ImportedSource]
    definition: NotRequired[str]
    reason: NotRequired[str]
    detail: NotRequired[str | None]
    caveats: NotRequired[list[str]]


class _Binding(_Record):
    agent: str
    agent_source: str
    tool: str
    binding_location: str | None
    evidence_basis: ProvenanceKind
    bound_when: NotRequired[list[str]]
    construction_sites: NotRequired[list[str]]
    call_sites: NotRequired[list[str]]
    agent_settings: NotRequired[dict[str, str]]


class CallableBinding(_Binding):
    edge_type: Literal["direct_tool", "tool_node", "toolset", "workflow"]
    definition: Definition
    input_schema: dict[str, Any] | None
    output_schema: dict[str, Any] | None
    signature: str | None
    import_path: NotRequired[list[ImportPath]]
    reach: NotRequired[Reach]
    effect_evidence: EffectEvidence


class ObjectBinding(_Binding):
    edge_type: Literal["object_tool"]
    definition: Definition
    object: dict[str, Any]
    object_evidence: NotRequired[dict[str, Any]]


class HandoffBinding(_Binding):
    edge_type: Literal["handoff", "subagent"]
    target_source: str


Binding = CallableBinding | ObjectBinding | HandoffBinding


class Uncertainty(_Record):
    base: NotRequired[Annotated[list[str], Field(min_length=1)]]
    head: NotRequired[Annotated[list[str], Field(min_length=1)]]


class Caveat(_Record):
    side: Side
    reason: str
    at: str | None


class _Row(_Record):
    agent: str
    agent_source: str
    tool: str
    before: Binding | None
    after: Binding | None
    why: str
    review_question: str


class StatedChange(_Row):
    """The change was observed. Whole-program doubts belong in caveats."""

    change: Change
    candidate_change: None
    uncertainty: Annotated[Uncertainty, Field(json_schema_extra={"maxProperties": 0})]
    caveats: list[Caveat]


class CandidateChange(_Row):
    """At least one named input leaves the proposed change unestablished."""

    change: Literal["not_established"]
    candidate_change: Change
    uncertainty: Annotated[Uncertainty, Field(json_schema_extra={"minProperties": 1})]
    doubts: NotRequired[list[Literal["definition_identity", "settings", "unclassified"]]]
    caveats: Annotated[list[Caveat], Field(max_length=0)]


class ReadSame(_Record):
    agent: str
    agent_source: str
    tools: Annotated[list[str], Field(min_length=1)]
    doubts: list[Literal["construction", "import_search"]]
    uncertainty: Annotated[Uncertainty, Field(json_schema_extra={"minProperties": 1})]


class Counts(_Record):
    added: NonNegativeInt
    removed: NonNegativeInt
    changed: NonNegativeInt
    not_established: NonNegativeInt


class SummaryCounts(Counts):
    total: NonNegativeInt
    with_caveats: NonNegativeInt


class Question(_Record):
    question: str
    rows: list[NonNegativeInt]


class Cause(_Record):
    pattern: str
    example: str
    reasons: PositiveInt
    rows: list[NonNegativeInt]
    sides: list[Side]
    agents: list[str]


class CaveatCause(Cause):
    at: str | None


class AgentLimits(_Record):
    count: PositiveInt
    sides: list[Side]
    first: str


class NotRead(AgentLimits):
    agent: str | None


class SameTools(AgentLimits):
    tools: list[str]
    doubts: list[str]
    reasons: PositiveInt
    at: str | None


class SameAgent(SameTools):
    agent: str
    agent_source: str


class Unresolved(_Record):
    kind: Literal["binding", "agent", "reach"]
    text: str
    row: NonNegativeInt | None
    at: str | None


class ToolFact(_Record):
    kind: Literal["change", "object", "reaches", "reaches_dropped", "reaches_new", "reaches_changed", "reaches_same"]
    text: str
    target: NotRequired[str]
    short: NotRequired[str]
    at: NotRequired[str]
    host: NotRequired[list[str]]
    credentials: NotRequired[list[str]]
    model_supplied: NotRequired[list[str]]
    dropped: NotRequired[dict[str, list[str]]]


class Effect(_Record):
    effect: SemanticActionEffect
    status: EffectEvidenceStatus


class EffectCount(Effect):
    count: PositiveInt


class UnresolvedReach(ReachLimit):
    count: PositiveInt


class ToolEntry(_Record):
    row: NonNegativeInt
    tool: str
    change: Literal["added", "removed", "changed", "not_established"]
    candidate_change: Change | None
    facts: list[ToolFact]
    caveats: list[NonNegativeInt]
    specific_change: NotRequired[Literal[True]]
    unresolved: NotRequired[UnresolvedReach]
    effect: NotRequired[Effect]


class AgentFinding(_Record):
    agent: str
    agent_source: str
    status: Literal["partial", "compared"]
    rows: list[NonNegativeInt]
    counts: Counts
    first_unresolved: Unresolved | None
    capabilities: list[str]
    changed_capabilities: list[str]
    unchanged_capabilities: list[str]
    tools: list[ToolEntry]
    causes: list[NonNegativeInt]
    caveats: list[NonNegativeInt]
    questions: list[Question]
    agent_limits: NotRequired[AgentLimits]
    read_same: NotRequired[SameTools]


class Summary(_Record):
    counts: SummaryCounts
    findings: list[AgentFinding]
    effects: list[EffectCount]
    causes: list[Cause]
    caveats: list[CaveatCause]
    not_read: list[NotRead]
    read_same: NotRequired[list[SameAgent]]
    question: NotRequired[str]


class Options(_Record):
    max_python_files: PositiveInt
    max_python_bytes: PositiveInt


class ScopeComparison(_Record):
    """A single scope has no independent top-level summary, ID or scope selection."""

    application_comparison_schema_version: Literal["0.5"]
    comparison_status: Literal["compared", "partial", "not_established"]
    static_analysis_only: Literal[True]
    comparison_basis: Literal["source_observed_per_agent_wiring"]
    input_origin: Literal["independent_tree_discovery"]
    engine: VerificationEngineRequirement
    base: BaseSide
    head: HeadSide
    options: Options
    source_correspondence: list[SourceMove]
    rows: list[StatedChange | CandidateChange]
    read_same: NotRequired[list[ReadSame]]
    assumptions: NotRequired[list[str]]
    limits: list[str]


class ApplicationComparison(ScopeComparison):
    """Advisory source wiring comparison over exact Git trees, with the limits of the static read."""

    summary: Summary
    comparison_id: Digest
    scope_selection: ExplicitScope | DerivedScope
    comparisons: NotRequired[list[ScopeComparison]]
    other_surface: NotRequired[HostNotice]
