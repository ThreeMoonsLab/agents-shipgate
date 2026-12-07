from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agents_shipgate.schemas.agent_control import AgentControl, normalize_legacy_agent_control
from agents_shipgate.schemas.common import ReleaseDecisionStatus
from agents_shipgate.schemas.disclaimers import STATIC_VERDICT_DISCLAIMER
from agents_shipgate.schemas.host_comparison import HostComparison
from agents_shipgate.schemas.human_authorization import AuthorizationEvaluationV1
from agents_shipgate.schemas.instruction_structure import ConditionalInstructionEditRule
from agents_shipgate.schemas.report import ReleaseDecision
from agents_shipgate.schemas.verification_identity import CONTENT_ID_PATTERN

VerifierBaseStatus = Literal[
    "not_requested",
    "skipped",
    "diff_from_provided",
    "ref_missing",
    # v0.22 (#1071): neither ``--base`` nor ``--no-base`` was given and base
    # detection found nothing to compare against, so no committed change was
    # read. ``ref_missing`` stays the state for a named ref (a ``--base``, or
    # the head) that is not available locally. Through v0.21 this stop
    # published ``ref_missing`` and a consumer could tell the two apart only by
    # the ``base_unresolved`` token that ``diff_status.detail`` begins with.
    "base_unresolved",
    "archive_failed",
    "missing_manifest",
    "scan_failed",
    "cache_hit",
    "succeeded",
]
#: The base states in which a comparison was asked for and its input was not
#: available: the run carries its own recovery (``fetch_base``) and no base
#: evidence. One set, so each consumer that routes on it reads the same class
#: and a new state joins every consumer at once.
UNAVAILABLE_BASE_STATUSES: frozenset[str] = frozenset(
    {"ref_missing", "base_unresolved", "archive_failed"}
)
VerifierExecution = Literal["not_run", "succeeded", "skipped", "failed"]
VerifierHeadStatus = VerifierExecution
# How completely the compared change set was read, and — when it was not read
# in full — why. This is an input-acquisition fact, never a verdict: an
# unreadable diff says nothing about what the PR contains, so a consumer must
# not read anything but ``complete`` as evidence that a PR is unrelated to
# agent capabilities. A stop reason (``not_attempted``, ``manifest_removed``)
# may name what the change did that stopped the read; it is still why the diff
# was not read, never a verdict on the change.
# ``unknown`` is reachable only through legacy normalization: a pre-v0.7
# artifact recorded no input health at all, and saying so is the one honest
# answer. Current emitters never produce it. Like every value other than
# ``complete`` it withholds permission to read a negative trigger verdict.
DiffCompleteness = Literal["complete", "partial", "unavailable", "unknown"]
DiffInputReason = Literal[
    # Verification stopped before it read any diff (e.g. no manifest to gate
    # against). Nothing failed in Git; nothing about the change set is known.
    "not_attempted",
    # v0.22 (#1071): verification stopped before it read any diff because the
    # change removes the configured manifest that the compared commit holds.
    # Like ``not_attempted``, nothing failed in Git and nothing else about the
    # change set is known; no fetch repairs it, and a human decides whether
    # Shipgate may be removed. Through v0.21 this stop published
    # ``not_attempted``.
    "manifest_removed",
    "refs_missing",
    # A shallow checkout truncated a merge base that does exist (deepen), as
    # against ``unrelated_histories``, where no common ancestor exists at all
    # and no fetch can create one.
    "merge_base_missing",
    "unrelated_histories",
    "objects_missing",
    "metadata_limit_exceeded",
    "body_limit_exceeded",
    "git_timeout",
    "git_failed",
]
MergeVerdict = Literal[
    "mergeable",
    "human_review_required",
    "insufficient_evidence",
    "blocked",
    "unknown",
]
# Whether Shipgate actually evaluated the change — orthogonal to the verdict.
# Disambiguates a ``mergeable`` verdict: "verified" (Shipgate ran and reached a
# determination) vs "not_applicable" (skipped — nothing to gate) vs "unknown"
# (scan could not complete). Never read "mergeable" alone as "verified safe".
Applicability = Literal["not_evaluated", "verified", "not_applicable", "failed"]
CapabilityChangeBucket = Literal["added", "modified", "removed"]
CapabilityReleaseImpact = Literal[
    "blocks_release",
    "review_required",
    "insufficient_evidence",
    "informational",
    "none",
]

# The projection from the canonical release verdict (``ReleaseDecisionStatus``,
# the ONE thing ``build_release_decision`` computes) onto the agent-facing
# ``MergeVerdict``. Keyed with ``ReleaseDecisionStatus`` so a key that is not a
# real release status is a type error, and covered by a totality test
# (tests/test_verdict_contract.py) so adding a release status without a mapping
# fails CI rather than silently falling back. This dict is the only bridge
# between the two vocabularies.
_DECISION_TO_VERDICT: dict[ReleaseDecisionStatus, MergeVerdict] = {
    "passed": "mergeable",
    "review_required": "human_review_required",
    "insufficient_evidence": "insufficient_evidence",
    "blocked": "blocked",
}


def map_merge_verdict(decision: str | None) -> MergeVerdict:
    """Project ``release_decision.decision`` onto a merge verdict.

    ``None`` (no head scan / no decision) is ``unknown``. A decision string
    outside the canonical vocabulary fails safe to ``human_review_required``
    rather than ``mergeable`` — an unrecognized verdict must never auto-pass.
    """
    if decision is None:
        return "unknown"
    return _DECISION_TO_VERDICT.get(decision, "human_review_required")  # type: ignore[arg-type]


def merge_verdict_for(
    *,
    decision: str | None,
    execution: str | None = None,
    head_status: str | None = None,
) -> MergeVerdict:
    """Single authority for deriving a ``MergeVerdict`` for a verify run.

    When the head scan produced a ``release_decision`` the verdict is a pure
    projection of it (``map_merge_verdict``). With no decision the verdict
    reflects *why*: a skipped head (Shipgate had nothing to gate) is
    ``mergeable``; any other no-decision state (scan failed, or not yet run)
    is ``unknown``. Centralized here so the orchestrator — or any future
    caller — cannot invent a second, inconsistent rule.
    """
    if decision is not None:
        return map_merge_verdict(decision)
    resolved = execution or head_status or "not_run"
    return "mergeable" if resolved == "skipped" else "unknown"


def applicability_for(
    *,
    decision: str | None,
    execution: str | None = None,
    head_status: str | None = None,
) -> Applicability:
    """Whether Shipgate actually evaluated this change — orthogonal to the verdict.

    A produced ``decision`` means Shipgate was applicable and reached a
    determination (``"verified"`` — regardless of pass/block). A *skipped* head
    means there was nothing to gate (``"not_applicable"``). Anything else — scan
    failed, or not yet run — is ``"unknown"``. This is the field that keeps a
    ``merge_verdict`` of ``"mergeable"`` from being read as "verified safe" when
    Shipgate in fact did not need to run. Mirrors ``merge_verdict_for`` so the
    two stay in lock-step.
    """
    if decision is not None:
        return "verified"
    resolved = execution or head_status or "not_run"
    if resolved == "skipped":
        return "not_applicable"
    if resolved == "failed":
        return "failed"
    return "not_evaluated"


class VerifierNextAction(BaseModel):
    """Deprecated v0.1/v0.2 reader model; current artifacts use AgentControl."""

    model_config = ConfigDict(extra="forbid")

    actor: Literal["coding_agent", "human"] = "human"
    kind: str = "review"
    command: str | None = None
    why: str = ""


class VerifierHumanReview(BaseModel):
    """Deprecated v0.1/v0.2 reader model; current artifacts use AgentControl."""

    model_config = ConfigDict(extra="forbid")

    required: bool = False
    why: str | None = None


class VerifierRepair(BaseModel):
    """One deterministic repair affordance or prohibition.

    The verifier owns the actor and safety boundary. These rows are not model
    suggestions: they are a structured projection of remediation metadata and
    trust-root rules so coding agents can distinguish mechanical fixes from
    human-only authority decisions.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    actor: Literal["coding_agent", "human"]
    kind: str
    target: str | None = None
    finding_id: str | None = None
    check_id: str | None = None
    command: str | None = None
    reason: str


class VerifierFixTaskPatch(BaseModel):
    """A machine-applicable patch projected into the fix task.

    Repair aid only — never a gate input. ``patch`` carries the
    discriminated Patch payload (``set_pointer`` / ``append_pointer`` /
    ``remove_pointer``) exactly as the head scan emitted it; ``manual``
    patches are intentionally excluded because their guidance already
    appears in ``instructions``.
    """

    model_config = ConfigDict(extra="forbid")

    finding_id: str | None = None
    check_id: str = ""
    patch: dict[str, Any] = Field(default_factory=dict)


class VerifierDeclarationQuestion(BaseModel):
    """One declaration question, as the coding-agent route publishes it.

    The same row ``semantic_coverage.declaration_questions.open_questions[]``
    carries, restated here because the route has to be readable on its own: an
    agent holding only the control envelope has no report to join against, and
    "some questions remain" is the generic stop this design exists to replace.
    """

    model_config = ConfigDict(extra="forbid")

    subject: str
    subject_id: str | None = None
    subject_kind: Literal["action", "tool_source"] = "action"
    dimension: str
    answer_path: str
    authorable_by: Literal["coding_agent", "human"]


class VerifierDeclarationConfirmation(BaseModel):
    """The declarations this run can have an agent write, and what is left.

    Present only when at least one open question is the agent's to draft, and
    only beside a published patch that writes it — a route naming a step the
    report does not carry would loop the agent against an unchanged manifest.

    ``questions`` carries *every* open question, not only the agent-authorable
    ones. The agent needs both halves in one payload: what to write now, and
    what to hand to a human when it has, with the exact blocks named rather
    than a count (#410 §D).
    """

    model_config = ConfigDict(extra="forbid")

    #: The exact ``apply-patches`` invocation that writes the drafts.
    command: str = Field(min_length=1)
    questions: list[VerifierDeclarationQuestion] = Field(min_length=1)

    @model_validator(mode="after")
    def _has_something_for_the_agent(self) -> VerifierDeclarationConfirmation:
        if not any(item.authorable_by == "coding_agent" for item in self.questions):
            raise ValueError(
                "a declaration confirmation routes to the coding agent, so at "
                "least one question must be one it may draft"
            )
        return self


class VerifierFixTask(BaseModel):
    """The single repair task a verify run hands to whoever acts next.

    Routing is deterministic and projected from the head scan — never an LLM
    judgment. ``coding_agent`` + ``safe_to_attempt=True`` means the gating
    gaps are mechanical (every gating finding is ``autofix_safe``): the agent
    may fix them and re-run ``verification_command``. ``human`` +
    ``safe_to_attempt=False`` means an authority gap a coding agent must not
    invent its way past — missing approval/idempotency evidence, a weakened
    policy, or a touched trust root. ``forbidden_shortcuts`` are the
    reward-hacking moves that are never acceptable for either actor.
    ``patches`` (v0.12+) carries the machine-applicable suggested patches for
    the gating findings when verify ran with ``--suggest-patches`` and the
    task routes to the coding agent.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "allOf": [
                {
                    "if": {
                        "properties": {"actor": {"const": "human"}},
                        "required": ["actor"],
                    },
                    "then": {"properties": {"safe_to_attempt": {"const": False}}},
                },
                {
                    "if": {
                        "properties": {
                            "actor": {"const": "coding_agent"},
                            "safe_to_attempt": {"const": True},
                        },
                        "required": ["actor", "safe_to_attempt"],
                    },
                    "then": {
                        "properties": {
                            "verification_command": {
                                "type": "string",
                                "minLength": 1,
                                "pattern": "\\S",
                            }
                        },
                        "required": ["verification_command"],
                    },
                },
            ]
        },
    )

    actor: Literal["coding_agent", "human"]
    safe_to_attempt: bool
    instructions: list[str] = Field(default_factory=list)
    allowed_repairs: list[VerifierRepair] = Field(default_factory=list)
    forbidden_repairs: list[VerifierRepair] = Field(default_factory=list)
    forbidden_shortcuts: list[str] = Field(default_factory=list)
    verification_command: str | None = None
    patches: list[VerifierFixTaskPatch] = Field(default_factory=list)
    # v0.14: the declaration questions this run can have the agent answer, and
    # the ones it cannot. Set only on the coding-agent route that proposes
    # them; ``None`` everywhere else, including on a human task that happens to
    # owe declarations — a human reads the questionnaire, not a patch command.
    declaration_confirmation: VerifierDeclarationConfirmation | None = None

    @model_validator(mode="after")
    def _a_confirmation_belongs_to_the_agent_route(self) -> VerifierFixTask:
        """Only the route that proposes the drafts may carry them.

        A human reads the questionnaire, not a patch command, so a human task
        holding a confirmation block would be advertising a step to an actor
        the same object says must not take it.
        """

        if self.declaration_confirmation is None:
            return self
        if self.actor != "coding_agent" or not self.safe_to_attempt:
            raise ValueError(
                "a declaration confirmation is published only on the "
                "agent-safe coding-agent route"
            )
        return self

    @model_validator(mode="after")
    def _routing_is_consistent(self) -> VerifierFixTask:
        # The anti-reward-hacking guarantee: an authority gap routed to a
        # human can never be marked safe for a coding agent to attempt.
        if self.actor == "human" and self.safe_to_attempt:
            raise ValueError(
                "VerifierFixTask with actor='human' must have "
                "safe_to_attempt=False (authority gaps are not agent-safe)."
            )
        if self.actor == "coding_agent" and self.safe_to_attempt:
            if not self.verification_command or not self.verification_command.strip():
                raise ValueError(
                    "An agent-safe VerifierFixTask must provide an exact verification_command."
                )
        return self


class VerifierCapabilityChange(BaseModel):
    """One reviewer-facing capability change projected for verifier output."""

    model_config = ConfigDict(extra="forbid")

    id: str
    change_type: str
    change_bucket: CapabilityChangeBucket
    subject_kind: str
    subject: str
    impact: CapabilityReleaseImpact = "informational"
    rationale: str
    source_path: str | None = None
    source_start_line: int | None = None
    related_finding_ids: list[str] = Field(default_factory=list)


class VerifierCapabilityReview(BaseModel):
    """Derived capability-review rollup for PR comments and Action outputs.

    This is a projection only. It never gates independently of
    ``report.json.release_decision.decision``.
    """

    model_config = ConfigDict(extra="forbid")

    added: int = 0
    modified: int = 0
    removed: int = 0
    trust_root_touched: bool = False
    # Fail-closed routing: true whenever the release policy may have gotten
    # weaker, including when the direction could not be established at all
    # (no base snapshot). Consumers gate on this.
    policy_weakened: bool = False
    # The narrower, honest fact: a base-vs-head comparison actually ran and
    # found the head weaker. Never true without ``policy_weakened``. Copy is
    # selected from this one, so an unprovable direction is not reported to a
    # human as a proven weakening while the conservative route is preserved.
    policy_weakening_proven: bool = False
    top_changes: list[VerifierCapabilityChange] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _proven_implies_weakened(self) -> VerifierCapabilityReview:
        """``policy_weakening_proven`` is a refinement, never an escape hatch.

        A payload claiming a *proven* weakening while the fail-closed routing
        flag is clear would be read by the two consumer classes in opposite
        directions: a gate reading ``policy_weakened`` would let it through
        while a human read "this PR weakens the release policy". The narrower
        fact is only ever a subset of the broader one, so the contradiction is
        rejected at construction rather than published.
        """

        if self.policy_weakening_proven and not self.policy_weakened:
            raise ValueError(
                "policy_weakening_proven=True requires policy_weakened=True"
            )
        return self


# Only these three describe history or objects that a fetch can make local.
# The rest are deterministic failures that another fetch cannot touch, so a
# ``fetch_repairable`` claim about them is rejected at construction rather than
# published as an instruction that loops.
_FETCH_REPAIRABLE_REASONS = frozenset(
    {"refs_missing", "merge_base_missing", "objects_missing"}
)


class VerifierDiffStatus(BaseModel):
    """Whether the compared change set was actually read, and why not.

    Emitted on every verifier artifact so automation never has to infer input
    health from a verdict. ``completeness: "complete"`` is the only value that
    licenses reading a negative trigger result — anything else means the
    evidence the verdict would rest on was missing, and the artifact says so
    instead of reporting "nothing in this PR signals a tool-surface change".
    """

    model_config = ConfigDict(extra="forbid")

    completeness: DiffCompleteness = "complete"
    # Present exactly when the diff was read neither completely nor not-at-all:
    # ``complete`` has nothing to explain, and ``unknown`` has no record to
    # explain it with.
    reason: DiffInputReason | None = None
    # Bounded, path-redacted excerpt of Git's own diagnostic. Diagnostics only.
    detail: str | None = None
    # The precise repair, e.g. deepen history or hydrate partial-clone objects.
    remediation: str | None = None
    # Whether making refs/objects available locally can repair the failure.
    # ``False`` routes to a human instead of another fetch attempt.
    fetch_repairable: bool = False

    @model_validator(mode="after")
    def _reason_tracks_completeness(self) -> VerifierDiffStatus:
        explainable = self.completeness in {"partial", "unavailable"}
        if explainable != (self.reason is not None):
            raise ValueError(
                "VerifierDiffStatus.reason must be present exactly when the "
                "diff was partially read or unavailable"
            )
        if self.completeness != "complete" and self.fetch_repairable and (
            self.reason not in _FETCH_REPAIRABLE_REASONS
        ):
            raise ValueError(
                f"VerifierDiffStatus.fetch_repairable is not true for "
                f"{self.reason!r}: fetching cannot repair it"
            )
        return self

    @classmethod
    def unknown(cls) -> VerifierDiffStatus:
        """The input health of an artifact that predates v0.7 reporting."""

        return cls(
            completeness="unknown",
            detail="This artifact predates verifier v0.7 input-health reporting.",
        )


AgentStopReason = Literal[
    "self_approval_prohibited",
    "blocked_findings",
    "insufficient_evidence",
    "human_review_required",
    "scan_incomplete",
]


class AgentController(BaseModel):
    """Deprecated v0.1/v0.2 reader model; never emitted by verifier v0.3.

    Historically this re-shaped ``merge_verdict``,
    ``can_merge_without_human``, ``fix_task``, ``capability_review`` — into the
    four questions an agent must answer without human interpretation: may I claim
    the task done (``completion_allowed``), must I stop for a human
    (``must_stop`` / ``stop_reason``), what may I run next
    (``allowed_next_commands``), and what must I never edit or do to get past the
    gate (``forbidden_file_edits`` / ``forbidden_actions``).

    It introduces NO new decision: ``completion_allowed`` is locked to
    ``can_merge_without_human`` by ``VerifierArtifact``, and every other field is
    a deterministic projection of the head scan. ``forbidden_file_edits`` and
    ``forbidden_actions`` are a STANDING negative affordance — present on every
    verdict, including ``mergeable`` — so a passing run never reads as "anything
    goes".
    """

    model_config = ConfigDict(extra="forbid")

    completion_allowed: bool = False
    must_stop: bool = True
    stop_reason: AgentStopReason | None = None
    allowed_next_commands: list[str] = Field(default_factory=list)
    forbidden_file_edits: list[str] = Field(default_factory=list)
    forbidden_actions: list[str] = Field(default_factory=list)
    user_message_template: str | None = None


#: Every frozen verifier version this model reads forward. None of them could
#: publish the typed stops `0.22` added (#1071), so a payload claiming one
#: under any of these versions is not that build's output.
_PRE_TYPED_STOP_VERSIONS = frozenset(f"0.{minor}" for minor in range(1, 22))


def _refuse_typed_stop_claims(payload: dict[str, Any]) -> None:
    diff_status = payload.get("diff_status")
    if payload.get("base_status") == "base_unresolved":
        raise ValueError("Legacy verifier cannot claim base_status base_unresolved")
    if isinstance(diff_status, dict) and diff_status.get("reason") == "manifest_removed":
        raise ValueError("Legacy verifier cannot claim diff_status reason manifest_removed")


def _read_typed_stops_forward(payload: dict[str, Any]) -> dict[str, Any]:
    """Refuse a typed stop under a frozen version, and read `0.21` as `0.22` (#1071).

    `0.22` adds only the two typed stop values. A `0.21` artifact reads as it
    was published: its no-base stop keeps `ref_missing`, which every consumer
    already routes as an unavailable base, and its manifest-removal stop keeps
    `not_attempted`. Neither is upgraded by reading `detail`. Relabelled, it
    passes through the rest of the legacy reader as a current artifact does.
    """

    version = payload.get("verifier_schema_version")
    if version in _PRE_TYPED_STOP_VERSIONS:
        _refuse_typed_stop_claims(payload)
    if version == "0.21":
        return {**payload, "verifier_schema_version": "0.22"}
    return payload


class VerifierArtifact(BaseModel):
    """Machine-readable artifact emitted by ``agents-shipgate verify``.

    This is an orchestration record only. The release gate remains
    ``report.json.release_decision.decision`` from the head scan.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "allOf": [
                {
                    "if": {
                        "properties": {"decision": {"const": "passed"}},
                        "required": ["decision"],
                    },
                    "then": {
                        "properties": {
                            "execution": {"const": "succeeded"},
                            "head_status": {"const": "succeeded"},
                            "merge_verdict": {"const": "mergeable"},
                            "applicability": {"const": "verified"},
                            "can_merge_without_human": {"const": True},
                            "control": {
                                "properties": {"state": {"const": "complete"}},
                                "required": ["state"],
                            },
                            "fix_task": {"type": "null"},
                            "capability_review": {
                                "properties": {
                                    "trust_root_touched": {"const": False},
                                    "policy_weakened": {"const": False},
                                }
                            },
                            "release_decision": {
                                "type": "object",
                                "properties": {
                                    "decision": {"const": "passed"},
                                    "blockers": {"maxItems": 0},
                                    "review_items": {"maxItems": 0},
                                    "evidence_coverage": {
                                        "properties": {
                                            "human_review_recommended": {"const": False},
                                            "evidence_gaps": {"maxItems": 0},
                                        }
                                    },
                                }
                            },
                        }
                    },
                },
                {
                    "if": {
                        "properties": {"can_merge_without_human": {"const": True}},
                        "required": ["can_merge_without_human"],
                    },
                    "then": {
                        "oneOf": [
                            {
                                "properties": {
                                    "execution": {"const": "succeeded"},
                                    "decision": {"const": "passed"},
                                    "applicability": {"const": "verified"},
                                }
                            },
                            {
                                "properties": {
                                    "execution": {"const": "skipped"},
                                    "decision": {"type": "null"},
                                    "applicability": {"const": "not_applicable"},
                                }
                            },
                        ],
                        "properties": {
                            "control": {
                                "properties": {"state": {"const": "complete"}},
                                "required": ["state"],
                            }
                        },
                    },
                    "else": {
                        "properties": {
                            "control": {
                                "properties": {
                                    "state": {
                                        "enum": [
                                            "agent_action_required",
                                            "review_publishable",
                                            "human_review_required",
                                        ]
                                    }
                                },
                                "required": ["state"],
                            }
                        }
                    },
                },
                {
                    # Keyed on the permission vector, not on the state: an
                    # agent repair route asserts exactly the same thing about
                    # the change as a publishable review does. The four
                    # progress booleans are Literal-pinned to move together, so
                    # testing one is testing all four.
                    # The declaration continuation is part of the *condition*,
                    # not an exception bolted onto the consequent: a run that
                    # carries one is simply not the shape this rule is about.
                    # Written as ``not: {const: true}`` so an artifact that
                    # omits the field — every pre-v0.15 payload — still matches
                    # and is still held to the original requirement (#429).
                    "if": {
                        "properties": {
                            "declaration_continuation": {"not": {"const": True}},
                            "control": {
                                "properties": {
                                    "completion_allowed": {"const": False},
                                    "permissions": {
                                        "properties": {"update_pr": {"const": True}},
                                        "required": ["update_pr"],
                                    },
                                },
                                "required": ["completion_allowed", "permissions"],
                            },
                        },
                        "required": ["control"],
                    },
                    "then": {
                        "required": ["execution", "diff_status", "release_decision"],
                        "properties": {
                            "execution": {"const": "succeeded"},
                            "diff_status": {
                                "properties": {"completeness": {"const": "complete"}},
                                "required": ["completeness"],
                            },
                            "release_decision": {
                                "type": "object",
                                "properties": {
                                    "decision": {"type": "string", "not": {"const": "blocked"}}
                                },
                                "required": ["decision"],
                            },
                        },
                    },
                },
                {
                    "if": {
                        "properties": {
                            "authorization": {
                                "properties": {"status": {"const": "accepted"}},
                                "required": ["status"],
                            }
                        },
                        "required": ["authorization"],
                    },
                    "then": {
                        "required": [
                            "execution",
                            "head_status",
                            "release_decision",
                            "decision",
                            "merge_verdict",
                            "applicability",
                            "can_merge_without_human",
                            "control",
                            "fix_task",
                        ],
                        "properties": {
                            "execution": {"const": "succeeded"},
                            "head_status": {"const": "succeeded"},
                            "decision": {"const": "review_required"},
                            "merge_verdict": {"const": "human_review_required"},
                            "applicability": {"const": "verified"},
                            "can_merge_without_human": {"const": False},
                            "control": {
                                "properties": {
                                    "state": {"const": "agent_action_required"},
                                    "completion_allowed": {"const": False},
                                    "next_action": {
                                        "properties": {"kind": {"const": "repair"}},
                                        "required": ["kind"],
                                    },
                                    "allowed_next_commands": {
                                        "minItems": 1,
                                        "maxItems": 1,
                                    },
                                },
                                "required": [
                                    "state",
                                    "completion_allowed",
                                    "next_action",
                                    "allowed_next_commands",
                                ],
                            },
                            "fix_task": {"type": "null"},
                            "release_decision": {
                                "type": "object",
                                "properties": {
                                    "decision": {"const": "review_required"}
                                },
                                "required": ["decision"],
                            },
                        }
                    },
                },
            ]
        },
    )

    verifier_schema_version: Literal["0.22"] = "0.22"
    static_analysis_only: Literal[True] = True
    runtime_behavior_verified: Literal[False] = False
    static_verdict_disclaimer: str = STATIC_VERDICT_DISCLAIMER
    workspace: str
    request_id: str | None = Field(default=None, pattern=CONTENT_ID_PATTERN)
    subject_id: str | None = Field(default=None, pattern=CONTENT_ID_PATTERN)
    input_set_id: str | None = Field(default=None, pattern=CONTENT_ID_PATTERN)
    engine_requirement_id: str | None = Field(default=None, pattern=CONTENT_ID_PATTERN)
    executor_id: str | None = Field(default=None, pattern=CONTENT_ID_PATTERN)
    decision_id: str | None = Field(default=None, pattern=CONTENT_ID_PATTERN)
    config: str
    base_ref: str | None = None
    head_ref: str = "HEAD"
    changed_files: list[str] = Field(default_factory=list)
    diff_text_available: bool = False
    # Required, so a current artifact cannot omit the input-health contract:
    # a payload with no ``diff_status`` would be indistinguishable from one
    # that read its diff cleanly. Pre-v0.7 artifacts are normalized to
    # ``VerifierDiffStatus.unknown()`` on the legacy path instead.
    diff_status: VerifierDiffStatus
    #: Set when this run's trust-root delta is a declaration continuation:
    #: ``apply-patches`` left a receipt, its two byte digests pin the manifest
    #: on both sides of the write, and the delta parses as additions to
    #: ``action_surface.actions`` and nothing else. It is the one fact that
    #: lets a *blocked* decision authorize publication — putting the proposal
    #: in front of a person — while ``merge`` and ``report_complete`` stay
    #: denied. False everywhere else, so nothing about publication changes for
    #: any other run (#429).
    declaration_continuation: bool = False
    trigger: dict[str, Any] = Field(default_factory=dict)
    base_status: VerifierBaseStatus = "not_requested"
    base_tree_sha: str | None = None
    head_tree_sha: str | None = None
    base_report_json: str | None = None
    base_notes: list[str] = Field(default_factory=list)
    execution: VerifierExecution = "not_run"
    # One-cycle compatibility mirror.  It is locked byte-for-byte to
    # ``execution`` and is not an independent state machine.
    head_status: VerifierHeadStatus = "not_run"
    head_report_json: str | None = None
    head_exit_code: int = 0
    release_decision: ReleaseDecision | None = None
    agent_summary: dict[str, Any] | None = None
    reviewer_summary: dict[str, Any] | None = None
    capability_review: VerifierCapabilityReview = Field(default_factory=VerifierCapabilityReview)
    host_comparison: HostComparison | None = None
    mode: str = "advisory"
    decision: str | None = None
    merge_verdict: MergeVerdict = "unknown"
    applicability: Applicability = "not_evaluated"
    can_merge_without_human: bool = False
    control: AgentControl
    authorization: AuthorizationEvaluationV1
    headline: str | None = None
    fix_task: VerifierFixTask | None = None
    forbidden_file_edits: list[str] = Field(default_factory=list)
    forbidden_actions: list[str] = Field(default_factory=list)
    conditional_file_edits: list[ConditionalInstructionEditRule] = Field(default_factory=list)
    artifacts: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_control(cls, data: Any) -> Any:
        """Read v0.2 artifacts fail-closed while emitting only the v0.3 shape."""

        if not isinstance(data, dict):
            return data
        normalized = _read_typed_stops_forward(dict(data))
        legacy_version = normalized.get("verifier_schema_version")
        if legacy_version == "0.20":
            comparison = normalized.get("host_comparison")
            review = comparison.get("review") if isinstance(comparison, dict) else None
            if isinstance(review, dict) and any(
                isinstance(change, dict) and "guidance" in change
                for change in review.get("changes") or []
            ):
                raise ValueError("Legacy verifier cannot claim permission review guidance")
            coverage = comparison.get("coverage") if isinstance(comparison, dict) else None
            if isinstance(coverage, dict) and (
                coverage.get("read_sources_only") is False
                or "unread_candidates" in coverage
                or "unread_candidates_not_examined" in coverage
                or any(
                    isinstance(item, dict)
                    and (item.get("status") == "changed_not_read" or "candidate" in item)
                    for item in coverage.get("items") or []
                )
            ):
                # `0.20` named only sources an inventory read, and never
                # looked for changed inputs no reader reads (#821), so a
                # payload claiming either under that version is not that
                # build's output.
                raise ValueError("Legacy verifier cannot claim unread changed inputs")
            if isinstance(comparison, dict) and (
                comparison.get("comparison_status") == "partial"
                or (
                    isinstance(coverage, dict)
                    and any(
                        isinstance(item, dict) and item.get("scope") is not None
                        for item in coverage.get("items") or []
                    )
                )
            ):
                # `0.20` reserved `scope` as always `null` and refused any
                # comparison it could not complete (#808), so a partial one,
                # or a limit naming a scope, is not that build's output.
                raise ValueError("Legacy verifier cannot claim a partial host comparison")
            if isinstance(comparison, dict) and (
                any(key.startswith("input_script_") for key in comparison)
                or any(
                    isinstance(limit, dict) and limit.get("limit") == "unreadable"
                    for limit in comparison.get("unchanged_limits") or []
                )
                or (
                    isinstance(coverage, dict)
                    and any(
                        isinstance(item, dict) and item.get("status") == "script_not_resolved"
                        for item in coverage.get("items") or []
                    )
                )
            ):
                # `0.20` never read a hook's script (#702).
                raise ValueError("Legacy verifier cannot claim hook script dependencies")
            # Its coverage reads as it was published: every item a read
            # source, and the search for unread inputs not recorded.
            return {**normalized, "verifier_schema_version": "0.22"}
        if legacy_version in {"0.18", "0.19"}:
            comparison = normalized.get("host_comparison")
            if (
                legacy_version == "0.18"
                and isinstance(comparison, dict)
                and "unchanged_limits" in comparison
            ):
                raise ValueError("Legacy verifier cannot claim unchanged comparison limits")
            if isinstance(comparison, dict) and "coverage" in comparison:
                raise ValueError("Legacy verifier cannot claim host comparison coverage")
            if isinstance(comparison, dict) and (
                "review" in comparison
                or any(
                    isinstance(row, dict) and "disposition" in row
                    for row in comparison.get("rows") or []
                )
            ):
                # Neither build presented its rows: it published no `review`
                # block and no rule's disposition, so a payload that claims one
                # under a `0.18`/`0.19` version is not that build's output (#795).
                raise ValueError("Legacy verifier cannot claim how its rows were presented")
            # v0.18 compared only complete inventories, so it named no limit: an
            # empty list is exactly what that build knew (#721). Neither
            # recorded what a comparison established per source, so coverage
            # reads as not recorded, never as an empty list (#812).
            return {**normalized, "verifier_schema_version": "0.22"}
        if legacy_version == "0.17":
            if "host_comparison" in normalized:
                raise ValueError("Legacy verifier cannot claim host comparison evidence")
            return {**normalized, "verifier_schema_version": "0.22", "host_comparison": None}
        if legacy_version == "0.16":
            if "host_comparison" in normalized:
                raise ValueError("Legacy verifier cannot claim host comparison evidence")
            # v0.16 already required current control, diff health and
            # authorization. A discriminator migration cannot fill any of
            # those blanks or synthesize permission from a diagnostic verdict.
            if "conditional_file_edits" in normalized:
                raise ValueError("Legacy verifier artifacts cannot carry conditional edit rules")
            return {**normalized, "verifier_schema_version": "0.22", "conditional_file_edits": []}
        legacy = legacy_version in {
            "0.1",
            "0.2",
            "0.3",
            "0.4",
            "0.5",
            "0.6",
            "0.7",
            # v0.8 froze without ``capability_review.policy_weakening_proven``.
            # Reading one is safe — the field defaults to ``false``, which is
            # what "no comparison was recorded" means — but emitting the field
            # under the v0.8 identifier would break every consumer validating
            # against the published strict schema.
            "0.8",
            # v0.9 froze without ``semantic_coverage.acknowledged_overrides``.
            # Absent on a v0.9 artifact, and an empty list is the honest
            # reading: that build could not have recorded a reviewed exception.
            "0.9",
            # v0.10 froze without
            # ``semantic_coverage.declaration_questions`` and without the
            # readings an evidence-gap row publishes. Both default empty, and
            # empty is the honest reading: a v0.10 build never counted
            # questions, so "0 of 0 answered" is what it knew rather than a
            # claim that nothing was owed.
            "0.10",
            # v0.11 froze without ``subject_kind``/``answer_path`` on
            # declaration questions and evidence gaps. Both default to the
            # action-scoped reading, which is exactly what a v0.11 build could
            # produce: it had no way to route a question to a ``tool_sources``
            # block, so every row it wrote was about one action.
            "0.11",
            # v0.12 froze without ``declaration_drift`` in the evidence-gap
            # and semantic-issue vocabularies. A v0.12 build had no ``basis``
            # to compare against, so it could not have raised one; the absence
            # is what that build knew.
            "0.12",
            # v0.13 froze without ``authorable_by`` on declaration questions and
            # evidence gaps, and without ``fix_task.declaration_confirmation``.
            # All three default to the human reading, which is exactly what a
            # v0.13 build could produce: it had no way to tell an agent it may
            # draft an answer, so every question it wrote was one a human owed.
            "0.13",
            # v0.14 froze without ``declaration_continuation``. A v0.14 build
            # could not mint or read the receipt, so ``false`` — publication is
            # refused on a blocked decision — is exactly what that build meant.
            "0.14",
            # v0.15 froze before declaration review was embedded in the
            # release-decision semantic coverage.
            "0.15",
        }
        if not legacy:
            # Current artifacts must already carry the authoritative control
            # union.  Silently synthesizing a missing or malformed current
            # control would turn an internal consistency failure into a trusted
            # handoff.  Only frozen prior readers are normalized.
            return normalized
        if "host_comparison" in normalized:
            raise ValueError("Legacy verifier cannot claim host comparison evidence")
        if "conditional_file_edits" in normalized:
            raise ValueError("Legacy verifier artifacts cannot carry conditional edit rules")
        normalized["verifier_schema_version"] = "0.22"
        # Preserve the historical standing deny-list; never infer the new proof.
        normalized.setdefault("conditional_file_edits", [])
        # A pre-v0.7 artifact recorded nothing about whether its diff was
        # readable. Defaulting that to ``complete`` would manufacture the one
        # claim the whole field exists to stop.
        normalized.setdefault(
            "diff_status", VerifierDiffStatus.unknown().model_dump(mode="json")
        )
        normalized.setdefault(
            "authorization",
            AuthorizationEvaluationV1.not_requested().model_dump(mode="json"),
        )

        execution = normalized.get("execution") or normalized.get("head_status")
        execution = execution or "not_run"
        if legacy and normalized.get("mode") == "preview":
            execution = "not_run"
            normalized["merge_verdict"] = "unknown"
            normalized["can_merge_without_human"] = False
        normalized.setdefault("execution", execution)
        if legacy and normalized.get("mode") == "preview":
            normalized["execution"] = execution
            normalized["head_status"] = execution
        else:
            normalized.setdefault("head_status", execution)
        release = normalized.get("release_decision")
        substrate_decision = release.get("decision") if isinstance(release, dict) else None
        normalized.setdefault("decision", substrate_decision)
        normalized.setdefault(
            "merge_verdict",
            merge_verdict_for(
                decision=substrate_decision,
                execution=str(execution),
            ),
        )
        normalized.setdefault(
            "can_merge_without_human",
            bool(
                substrate_decision == "passed"
                or (substrate_decision is None and execution == "skipped")
            ),
        )
        expected_applicability = applicability_for(
            decision=substrate_decision,
            execution=str(execution),
        )
        if legacy and normalized.get("applicability") == "unknown":
            normalized["applicability"] = expected_applicability
        else:
            normalized.setdefault("applicability", expected_applicability)

        legacy_controller = normalized.get("agent_controller")
        legacy_payload: dict[str, Any] = (
            dict(legacy_controller) if isinstance(legacy_controller, dict) else {}
        )
        if "completion_allowed" not in legacy_payload:
            legacy_payload["completion_allowed"] = bool(normalized.get("can_merge_without_human"))
        for key in ("first_next_action", "human_review"):
            if key in normalized:
                legacy_payload[key] = normalized[key]
        fix_task = normalized.get("fix_task")
        verification_command = (
            fix_task.get("verification_command") if isinstance(fix_task, dict) else None
        )
        if (
            isinstance(fix_task, dict)
            and fix_task.get("actor") == "coding_agent"
            and fix_task.get("safe_to_attempt") is True
            and verification_command
        ):
            legacy_payload["first_next_action"] = {
                "actor": "coding_agent",
                "kind": "repair",
                "command": verification_command,
                "why": (
                    (fix_task.get("instructions") or [None])[0]
                    or "Apply the mechanical repair and rerun verification."
                ),
            }
            legacy_payload["verify_required"] = True
        if "control" not in normalized:
            normalized["control"] = normalize_legacy_agent_control(
                legacy_payload,
                verification_command=verification_command,
            )
        if isinstance(legacy_controller, dict):
            normalized.setdefault(
                "forbidden_file_edits",
                list(legacy_controller.get("forbidden_file_edits") or []),
            )
            normalized.setdefault(
                "forbidden_actions",
                list(legacy_controller.get("forbidden_actions") or []),
            )
        for legacy_key in ("agent_controller", "first_next_action", "human_review"):
            normalized.pop(legacy_key, None)
        return normalized

    @model_validator(mode="after")
    def _verdict_projects_release_decision(self) -> VerifierArtifact:
        """Lock the one-decision-engine contract structurally.

        Whenever a head ``release_decision`` is present, the agent-facing
        ``merge_verdict`` and the convenience ``decision`` copy MUST be exact
        projections of it — never an independently computed second opinion.
        Construction-time enforcement makes an inconsistent artifact
        impossible to emit. (No release_decision — skipped / failed / preview
        — is left unconstrained: there is no substrate to project.)
        """
        if self.static_verdict_disclaimer != STATIC_VERDICT_DISCLAIMER:
            raise ValueError("VerifierArtifact must preserve the static-verdict disclaimer")
        if self.release_decision is None:
            if self.decision is not None:
                raise ValueError("decision requires a release_decision substrate")
            expected = merge_verdict_for(decision=None, execution=self.execution)
            if self.merge_verdict != expected:
                raise ValueError(
                    "merge_verdict must project from execution when no release "
                    f"decision exists (expected {expected!r})"
                )
            return self
        if self.release_decision.static_analysis_only is not True:
            raise ValueError("VerifierArtifact release_decision must be static-analysis-only")
        if self.release_decision.runtime_behavior_verified is not False:
            raise ValueError("VerifierArtifact cannot claim runtime behavior was verified")
        release_disclaimer = self.release_decision.static_verdict_disclaimer
        if release_disclaimer != self.static_verdict_disclaimer:
            raise ValueError(
                "VerifierArtifact static-verdict disclaimer must match release_decision"
            )
        substrate = self.release_decision.decision
        if self.decision != substrate:
            raise ValueError(
                "VerifierArtifact.decision must equal "
                "release_decision['decision'] (one decision engine): "
                f"{self.decision!r} != {substrate!r}"
            )
        expected = map_merge_verdict(substrate)
        if self.merge_verdict != expected:
            raise ValueError(
                "VerifierArtifact.merge_verdict must be the projection of "
                f"release_decision['decision']={substrate!r} via "
                f"map_merge_verdict (expected {expected!r}, got "
                f"{self.merge_verdict!r})"
            )
        return self

    @model_validator(mode="after")
    def _applicability_projects_release_decision(self) -> VerifierArtifact:
        """Lock applicability to the substrate, mirroring the verdict lock.

        A present head ``release_decision`` means Shipgate evaluated the change
        and produced a determination, so ``applicability`` MUST be
        ``"verified"``. An *absent* value was already backfilled by
        ``_derive_absent_applicability``; this lock therefore only rejects an
        *explicit* contradiction (e.g. ``"not_applicable"`` passed alongside a
        release decision). Skipped / failed / preview runs have no
        ``release_decision`` substrate and are left unconstrained, exactly like
        ``merge_verdict``.
        """
        if self.execution != self.head_status:
            raise ValueError("head_status must exactly mirror execution")
        expected = applicability_for(
            decision=self.decision,
            execution=self.execution,
        )
        if self.applicability != expected:
            raise ValueError(
                "VerifierArtifact.applicability must project from execution and "
                f"release decision (expected {expected!r}, got {self.applicability!r})"
            )
        if self.release_decision is not None and self.execution != "succeeded":
            raise ValueError("a release decision requires execution='succeeded'")
        return self

    @model_validator(mode="after")
    def _control_projects_gate(self) -> VerifierArtifact:
        expected_can_merge = bool(
            (self.execution == "skipped" and self.release_decision is None)
            or (
                self.execution == "succeeded"
                and self.decision == "passed"
                and self.release_decision is not None
            )
        )
        if self.can_merge_without_human != expected_can_merge:
            raise ValueError(
                "can_merge_without_human must be the pure passed/not-applicable "
                f"projection (expected {expected_can_merge!r})"
            )
        if self.control.completion_allowed != expected_can_merge:
            raise ValueError("control.completion_allowed must equal can_merge_without_human")
        if expected_can_merge and self.control.state != "complete":
            raise ValueError("mergeable artifacts require control.state='complete'")
        if not expected_can_merge and self.control.state == "complete":
            raise ValueError("non-mergeable artifacts cannot authorize completion")
        if self.control.state == "complete" and self.fix_task is not None:
            raise ValueError("complete control cannot carry a pending fix task")
        authorization_accepted = self.authorization.status == "accepted"
        if authorization_accepted:
            if self.execution != "succeeded" or self.decision != "review_required":
                raise ValueError(
                    "accepted human authorization requires a succeeded review_required result"
                )
            if self.merge_verdict != "human_review_required" or self.can_merge_without_human:
                raise ValueError(
                    "human authorization is operational evidence and cannot change merge authority"
                )
            if self.control.state != "agent_action_required":
                raise ValueError(
                    "accepted human authorization must route one exact coding-agent action"
                )
            action = self.control.next_action
            if action.kind != "repair" or getattr(action, "command", None) != self.authorization.command:
                raise ValueError(
                    "authorized control must expose the exact signed operation command"
                )
            if self.control.allowed_next_commands != [self.authorization.command]:
                raise ValueError(
                    "authorized control may expose only the exact signed operation command"
                )
            if self.fix_task is not None:
                raise ValueError(
                    "authorized operational control must not relabel a human review task as agent-safe"
                )
        if self.control.state == "agent_action_required":
            action = self.control.next_action
            if action.kind == "repair":
                if self.fix_task is None and not authorization_accepted:
                    raise ValueError("agent repair control requires a verifier fix task")
                if (
                    self.fix_task is not None
                    and (self.fix_task.actor != "coding_agent" or not self.fix_task.safe_to_attempt)
                ):
                    raise ValueError("agent repair control requires an agent-safe fix task")
                if self.fix_task is not None and getattr(
                    action, "command", None
                ) not in self._authorized_repair_commands():
                    raise ValueError(
                        "agent repair control command must be one the fix task authorizes"
                    )
            elif self.fix_task is not None:
                raise ValueError("non-repair agent control cannot carry a pending fix task")
            if self.release_decision is not None and action.kind != "repair":
                raise ValueError(
                    "a non-passing release decision can route to an agent only through "
                    "an evidence-backed repair task"
                )
        elif self.control.state in {"human_review_required", "review_publishable"}:
            if self.fix_task is not None and (
                self.fix_task.actor != "human" or self.fix_task.safe_to_attempt
            ):
                raise ValueError("human control requires a human-owned, non-safe fix task")
            if self.control.state == "review_publishable":
                # Publishing evidence is authority over the pull request, not
                # over Shipgate. Besides the exact evidence rerun, a provisional
                # local-review result may name one human-owned durable-adoption
                # route. That route changes the provenance question; it does
                # not approve the resulting repository trust root.
                rerun = self.fix_task.verification_command if self.fix_task is not None else None
                permitted = {rerun} if rerun else set()
                if self.fix_task is not None:
                    permitted.update(
                        repair.command
                        for repair in self.fix_task.allowed_repairs
                        if repair.actor == "human"
                        and repair.kind == "durable_adoption"
                        and repair.command
                    )
                if not set(self.control.allowed_next_commands) <= permitted:
                    raise ValueError(
                        "a publishable review may authorize only an exact fix-task "
                        "rerun or human-owned durable-adoption command"
                    )
        self._assert_publication_rests_on_an_evaluated_change()
        self._assert_passed_substrate_is_consistent()
        return self

    def _authorized_repair_commands(self) -> set[str]:
        """Every command a repair route may name: the task's own, and no others.

        The rule this replaces demanded equality with ``verification_command``
        alone — the *rerun*, not the repair. Read literally it forbade the one
        thing an agent route exists to publish: ``_verifier_control`` routes the
        first ``allowed_repairs[].command`` (the ``apply-patches`` invocation),
        and ``test_control_next_action_follows_agent_safe_fix_task`` has always
        asserted that it differs from the rerun. Nothing caught the
        contradiction because no verify run had yet reached the mechanical route
        and built an artifact from it; the declaration route (#410 §D) is the
        first that does, and it failed validation on a payload the control layer
        had produced correctly.

        What the invariant is actually for is unchanged and still enforced: a
        control route may not invent a command the fix task does not authorize.
        """

        if self.fix_task is None:
            return set()
        commands = {
            repair.command
            for repair in self.fix_task.allowed_repairs
            if repair.command
        }
        if self.fix_task.verification_command:
            commands.add(self.fix_task.verification_command)
        return commands

    def _assert_publication_rests_on_an_evaluated_change(self) -> None:
        """Bind progress authority to the substrate, on every state.

        The control variant cannot see ``execution``, ``diff_status``, or the
        release decision, so this is the only layer that can tell whether the
        change being published was read at all. Keyed on ``permissions``, not
        on ``state``: an ``agent_action_required`` repair route asserts exactly
        the same thing about the change as a publishable review does.

        ``complete`` is excluded because it is governed by the stricter
        ``can_merge_without_human`` projection above — that is the one state
        where a deterministic *not-applicable* skip legitimately authorizes
        everything without a release decision.
        """

        if self.control.completion_allowed or not self.control.permissions.publishes:
            return
        if self.execution != "succeeded":
            raise ValueError("publication authority requires execution='succeeded'")
        if self.diff_status.completeness != "complete":
            raise ValueError(
                "publication authority requires a completely read diff "
                f"(diff_status.completeness={self.diff_status.completeness!r})"
            )
        if self.release_decision is None:
            raise ValueError("publication authority requires a release decision substrate")
        if self.release_decision.decision == "blocked" and not (
            self.declaration_continuation
        ):
            raise ValueError("a blocked release decision cannot authorize publication")

    def _assert_passed_substrate_is_consistent(self) -> None:
        if self.decision != "passed" or self.release_decision is None:
            return
        if self.release_decision.blockers or self.release_decision.review_items:
            raise ValueError("passed cannot carry blockers or review items")
        coverage = self.release_decision.evidence_coverage
        if coverage.human_review_recommended:
            raise ValueError("passed cannot recommend human review")
        if coverage.evidence_gaps:
            raise ValueError("passed cannot carry evidence gaps")
        if self.capability_review.trust_root_touched:
            raise ValueError("passed cannot carry a touched release trust root")
        if self.capability_review.policy_weakened:
            raise ValueError("passed cannot carry a weakened release policy")

    @property
    def human_review(self):
        """Compatibility accessor; the serialized authority is ``control``."""

        return self.control.human_review

    @property
    def first_next_action(self):
        """Compatibility accessor; the serialized authority is ``control``."""

        return self.control.next_action


__all__ = [
    "AgentController",
    "AgentStopReason",
    "Applicability",
    "CapabilityChangeBucket",
    "CapabilityReleaseImpact",
    "MergeVerdict",
    "VerifierArtifact",
    "VerifierBaseStatus",
    "VerifierCapabilityChange",
    "VerifierCapabilityReview",
    "VerifierFixTask",
    "VerifierFixTaskPatch",
    "VerifierHeadStatus",
    "VerifierHumanReview",
    "VerifierNextAction",
    "VerifierRepair",
    "applicability_for",
    "map_merge_verdict",
    "merge_verdict_for",
]
