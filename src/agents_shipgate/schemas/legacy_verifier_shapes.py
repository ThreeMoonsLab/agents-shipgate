"""The published shapes of verifier ``0.1``-``0.4``, frozen for the receipt predicate.

Verifier ``0.1``-``0.4`` predate terminal verification receipts, so
:func:`~agents_shipgate.schemas.verification_identity.requires_verification_receipt`
owes no receipt for them. A payload is honoured as one of them only when it
has the legacy shape for its labelled version (#1069): every value has a JSON
type that version's published schema allows where it sits, and every object
the schema closes holds only keys the schema names. Any other payload carrying
one of those labels is read as receipt-era.

Each shape is a published schema, ``docs/verifier-schema.v0.1.json`` to
``docs/verifier-schema.v0.4.json``, reduced to the keywords that say which
keys an object may hold and which JSON types a value may have: ``type``,
``properties``, ``additionalProperties``, ``items``, ``anyOf``, ``oneOf``
and ``$ref``. The wheel does not carry ``docs/``, so the reduced shapes are
frozen here. Those schema files are pinned by sha256 in
``scripts/published_schema_pins.json``. ``_shape_of`` in
``tests/test_verification_receipt_consumers.py`` reduces each one again, and
``test_the_frozen_legacy_shapes_are_the_published_schemas`` requires the
result to equal the shape frozen here.

This module imports only the standard library, because the GitHub Action's
output step imports the predicate that reads it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

#: JSON Schema's types over parsed JSON. A boolean is no number, and a number
#: with no fractional part is an integer, as the schemas' draft 2020-12 reads it.
_JSON_TYPES: dict[str, Callable[[Any], bool]] = {
    "object": lambda value: isinstance(value, Mapping),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: (
        (isinstance(value, int) and not isinstance(value, bool))
        or (isinstance(value, float) and value.is_integer())
    ),
    "number": lambda value: isinstance(value, int | float) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "null": lambda value: value is None,
}


def has_legacy_verifier_shape(payload: Any, version: Any) -> bool:
    """Whether ``payload`` has the published shape of verifier ``version``.

    ``False`` for any version without a frozen shape. A parsed JSON value is
    read, never raised on, however malformed it is.
    """

    if not isinstance(version, str) or version not in LEGACY_VERIFIER_SHAPES:
        return False
    shape = LEGACY_VERIFIER_SHAPES[version]
    return _conforms(payload, shape["root"], shape["defs"])


def _conforms(value: Any, node: Any, defs: Mapping[str, Any]) -> bool:
    if isinstance(node, bool):
        return node
    if "$ref" in node:
        return _conforms(value, defs[node["$ref"]], defs)
    if "anyOf" in node:
        return any(_conforms(value, branch, defs) for branch in node["anyOf"])
    kind = node.get("type")
    if kind is not None:
        kinds = (kind,) if isinstance(kind, str) else kind
        if not any(_JSON_TYPES[name](value) for name in kinds):
            return False
    if isinstance(value, Mapping):
        properties = node.get("properties", {})
        others = node.get("additionalProperties", True)
        return all(
            _conforms(item, properties.get(key, others), defs) for key, item in value.items()
        )
    if isinstance(value, list):
        items = node.get("items", True)
        return all(_conforms(item, items, defs) for item in value)
    return True


# --- the frozen shapes -------------------------------------------------------
# Each published schema as ``_shape_of`` in
# tests/test_verification_receipt_consumers.py reduces it;
# ``test_the_frozen_legacy_shapes_are_the_published_schemas`` pins the two equal.


_V0_1_DEFS: dict[str, Any] = {
    "AgentController": {
        "type": "object",
        "properties": {
            "allowed_next_commands": {"type": "array", "items": {"type": "string"}},
            "completion_allowed": {"type": "boolean"},
            "forbidden_actions": {"type": "array", "items": {"type": "string"}},
            "forbidden_file_edits": {"type": "array", "items": {"type": "string"}},
            "must_stop": {"type": "boolean"},
            "stop_reason": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "user_message_template": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "additionalProperties": False,
    },
    "VerifierCapabilityChange": {
        "type": "object",
        "properties": {
            "change_bucket": {"type": "string"},
            "change_type": {"type": "string"},
            "id": {"type": "string"},
            "impact": {"type": "string"},
            "rationale": {"type": "string"},
            "related_finding_ids": {"type": "array", "items": {"type": "string"}},
            "source_path": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "source_start_line": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "subject": {"type": "string"},
            "subject_kind": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "VerifierCapabilityReview": {
        "type": "object",
        "properties": {
            "added": {"type": "integer"},
            "modified": {"type": "integer"},
            "notes": {"type": "array", "items": {"type": "string"}},
            "policy_weakened": {"type": "boolean"},
            "removed": {"type": "integer"},
            "top_changes": {"type": "array", "items": {"$ref": "VerifierCapabilityChange"}},
            "trust_root_touched": {"type": "boolean"},
        },
        "additionalProperties": False,
    },
    "VerifierFixTask": {
        "type": "object",
        "properties": {
            "actor": {"type": "string"},
            "allowed_repairs": {"type": "array", "items": {"$ref": "VerifierRepair"}},
            "forbidden_repairs": {"type": "array", "items": {"$ref": "VerifierRepair"}},
            "forbidden_shortcuts": {"type": "array", "items": {"type": "string"}},
            "instructions": {"type": "array", "items": {"type": "string"}},
            "patches": {"type": "array", "items": {"$ref": "VerifierFixTaskPatch"}},
            "safe_to_attempt": {"type": "boolean"},
            "verification_command": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "additionalProperties": False,
    },
    "VerifierFixTaskPatch": {
        "type": "object",
        "properties": {
            "check_id": {"type": "string"},
            "finding_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "patch": {"type": "object", "additionalProperties": True},
        },
        "additionalProperties": False,
    },
    "VerifierHumanReview": {
        "type": "object",
        "properties": {
            "required": {"type": "boolean"},
            "why": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "additionalProperties": False,
    },
    "VerifierNextAction": {
        "type": "object",
        "properties": {
            "actor": {"type": "string"},
            "command": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "kind": {"type": "string"},
            "why": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "VerifierRepair": {
        "type": "object",
        "properties": {
            "actor": {"type": "string"},
            "check_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "command": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "finding_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "id": {"type": "string"},
            "kind": {"type": "string"},
            "reason": {"type": "string"},
            "target": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "additionalProperties": False,
    },
}

_V0_1_ROOT: dict[str, Any] = {
    "type": "object",
    "properties": {
        "agent_controller": {"anyOf": [{"$ref": "AgentController"}, {"type": "null"}]},
        "agent_summary": {
            "anyOf": [{"type": "object", "additionalProperties": True}, {"type": "null"}]
        },
        "applicability": {"type": "string"},
        "artifacts": {"type": "object", "additionalProperties": {"type": "string"}},
        "base_notes": {"type": "array", "items": {"type": "string"}},
        "base_ref": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "base_report_json": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "base_status": {"type": "string"},
        "base_tree_sha": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "can_merge_without_human": {"type": "boolean"},
        "capability_review": {"$ref": "VerifierCapabilityReview"},
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "config": {"type": "string"},
        "decision": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "diff_text_available": {"type": "boolean"},
        "first_next_action": {"anyOf": [{"$ref": "VerifierNextAction"}, {"type": "null"}]},
        "fix_task": {"anyOf": [{"$ref": "VerifierFixTask"}, {"type": "null"}]},
        "head_exit_code": {"type": "integer"},
        "head_ref": {"type": "string"},
        "head_report_json": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "head_status": {"type": "string"},
        "head_tree_sha": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "headline": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "human_review": {"anyOf": [{"$ref": "VerifierHumanReview"}, {"type": "null"}]},
        "merge_verdict": {"type": "string"},
        "mode": {"type": "string"},
        "release_decision": {
            "anyOf": [{"type": "object", "additionalProperties": True}, {"type": "null"}]
        },
        "reviewer_summary": {
            "anyOf": [{"type": "object", "additionalProperties": True}, {"type": "null"}]
        },
        "runtime_behavior_verified": {"type": "boolean"},
        "static_analysis_only": {"type": "boolean"},
        "static_verdict_disclaimer": {"type": "string"},
        "trigger": {"type": "object", "additionalProperties": True},
        "verifier_schema_version": {"type": "string"},
        "workspace": {"type": "string"},
    },
    "additionalProperties": False,
}

_V0_3_DEFS: dict[str, Any] = {
    "AgentActionRequiredControl": {
        "type": "object",
        "properties": {
            "allowed_next_commands": {"type": "array", "items": {"type": "string"}},
            "completion_allowed": {"type": "boolean"},
            "human_review": {"$ref": "NoHumanReview"},
            "must_stop": {"type": "boolean"},
            "next_action": {"$ref": "CodingAgentAction"},
            "reason": {"type": "string"},
            "state": {"type": "string"},
            "stop_reason": {"type": "null"},
            "verify_required": {"type": "boolean"},
        },
        "additionalProperties": False,
    },
    "AgentControl": {
        "anyOf": [
            {"$ref": "CompleteAgentControl"},
            {"$ref": "AgentActionRequiredControl"},
            {"$ref": "HumanReviewRequiredControl"},
        ]
    },
    "BaselineDelta": {
        "type": "object",
        "properties": {
            "enabled": {"type": "boolean"},
            "matched_count": {"type": "integer"},
            "new_count": {"type": "integer"},
            "path": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "resolved_count": {"type": "integer"},
        },
    },
    "BindingCoverageDecision": {
        "type": "object",
        "properties": {
            "gap_count": {"type": "integer"},
            "pass_eligible": {"type": "boolean"},
            "possible_tools": {"type": "integer"},
            "reachable_tools": {"type": "integer"},
            "reason_counts": {"type": "object", "additionalProperties": {"type": "integer"}},
            "total_catalog_tools": {"type": "integer"},
            "unbound_tools": {"type": "integer"},
        },
    },
    "CodingAgentAction": {
        "anyOf": [{"$ref": "CodingAgentCommandAction"}, {"$ref": "CodingAgentFetchBaseAction"}]
    },
    "CodingAgentCommandAction": {
        "type": "object",
        "properties": {
            "actor": {"type": "string"},
            "command": {"type": "string"},
            "expects": {"type": "null"},
            "kind": {"type": "string"},
            "why": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "CodingAgentFetchBaseAction": {
        "type": "object",
        "properties": {
            "actor": {"type": "string"},
            "command": {"type": "null"},
            "expects": {"type": "string"},
            "kind": {"type": "string"},
            "why": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "CompleteAgentControl": {
        "type": "object",
        "properties": {
            "allowed_next_commands": {"type": "array", "items": {"type": "string"}},
            "completion_allowed": {"type": "boolean"},
            "human_review": {"$ref": "NoHumanReview"},
            "must_stop": {"type": "boolean"},
            "next_action": {"type": "null"},
            "reason": {"type": "string"},
            "state": {"type": "string"},
            "stop_reason": {"type": "null"},
            "verify_required": {"type": "boolean"},
        },
        "additionalProperties": False,
    },
    "ContributionRule": {
        "type": "object",
        "properties": {
            "category": {"type": "string"},
            "check_id": {"type": "string"},
            "finding_id": {"type": "string"},
            "fingerprint": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "rationale": {"type": "string"},
            "rule": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "EvidenceCoverageDecision": {
        "type": "object",
        "properties": {
            "binding_coverage": {"$ref": "BindingCoverageDecision"},
            "evidence_gaps": {"type": "array", "items": {"$ref": "EvidenceGap"}},
            "human_review_recommended": {"type": "boolean"},
            "identity_coverage": {"$ref": "IdentityCoverageDecision"},
            "level": {"type": "string"},
            "low_confidence_tool_count": {"type": "integer"},
            "semantic_coverage": {"$ref": "SemanticCoverageDecision"},
            "source_warning_count": {"type": "integer"},
        },
    },
    "EvidenceGap": {
        "type": "object",
        "properties": {
            "kind": {"type": "string"},
            "next_action": {"$ref": "EvidenceGapAction"},
            "source_ref": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "source_type": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "subject": {"type": "string"},
            "why": {"type": "string"},
        },
    },
    "EvidenceGapAction": {
        "type": "object",
        "properties": {
            "accepted_values": {"type": "array", "items": {"type": "string"}},
            "auto_apply": {"type": "boolean"},
            "command": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "declaration_template": {
                "anyOf": [{"type": "object", "additionalProperties": True}, {"type": "null"}]
            },
            "expects": {"type": "string"},
            "kind": {"type": "string"},
            "path": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "requires_human_review": {"type": "boolean"},
            "suggested_patch_kind": {"type": "string"},
            "why": {"type": "string"},
        },
    },
    "FailPolicy": {
        "type": "object",
        "properties": {
            "ci_mode": {"type": "string"},
            "exit_code": {"type": "integer"},
            "fail_on": {"type": "array", "items": {"type": "string"}},
            "new_findings_only": {"type": "boolean"},
            "would_fail_ci": {"type": "boolean"},
        },
    },
    "HumanControlAction": {
        "type": "object",
        "properties": {
            "actor": {"type": "string"},
            "command": {"type": "null"},
            "expects": {"type": "null"},
            "kind": {"type": "string"},
            "why": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "HumanReviewRequiredControl": {
        "type": "object",
        "properties": {
            "allowed_next_commands": {"type": "array", "items": {"type": "string"}},
            "completion_allowed": {"type": "boolean"},
            "human_review": {"$ref": "RequiredHumanReview"},
            "must_stop": {"type": "boolean"},
            "next_action": {"$ref": "HumanControlAction"},
            "reason": {"type": "string"},
            "state": {"type": "string"},
            "stop_reason": {"type": "string"},
            "verify_required": {"type": "boolean"},
        },
        "additionalProperties": False,
    },
    "IdentityCoverageDecision": {
        "type": "object",
        "properties": {
            "ambiguous_name_count": {"type": "integer"},
            "bound_tools": {"type": "integer"},
            "canonical_tools": {"type": "integer"},
            "gap_count": {"type": "integer"},
            "pass_eligible_tools": {"type": "integer"},
            "reason_counts": {"type": "object", "additionalProperties": {"type": "integer"}},
            "total_observations": {"type": "integer"},
        },
    },
    "NoHumanReview": {
        "type": "object",
        "properties": {
            "required": {"type": "boolean"},
            "required_reviewers": {"type": "array", "items": {"type": "string"}},
            "why": {"type": "null"},
        },
        "additionalProperties": False,
    },
    "ReleaseDecision": {
        "type": "object",
        "properties": {
            "baseline_delta": {"$ref": "BaselineDelta"},
            "blockers": {"type": "array", "items": {"$ref": "ReleaseDecisionItem"}},
            "contribution_rules": {"type": "array", "items": {"$ref": "ContributionRule"}},
            "decision": {"type": "string"},
            "evidence_coverage": {"$ref": "EvidenceCoverageDecision"},
            "fail_policy": {"$ref": "FailPolicy"},
            "reason": {"type": "string"},
            "review_items": {"type": "array", "items": {"$ref": "ReleaseDecisionItem"}},
            "runtime_behavior_verified": {"type": "boolean"},
            "static_analysis_only": {"type": "boolean"},
            "static_verdict_disclaimer": {"type": "string"},
        },
    },
    "ReleaseDecisionItem": {
        "type": "object",
        "properties": {
            "baseline_status": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "blocks_release": {"type": "boolean"},
            "capability_refs": {"type": "array", "items": {"type": "string"}},
            "capability_trace_refs": {"type": "array", "items": {"type": "string"}},
            "check_id": {"type": "string"},
            "fingerprint": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "policy_evidence_source": {"anyOf": [{"$ref": "SourceReference"}, {"type": "null"}]},
            "severity": {"type": "string"},
            "source": {"anyOf": [{"$ref": "SourceReference"}, {"type": "null"}]},
            "title": {"type": "string"},
        },
    },
    "RequiredHumanReview": {
        "type": "object",
        "properties": {
            "required": {"type": "boolean"},
            "required_reviewers": {"type": "array", "items": {"type": "string"}},
            "why": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "SemanticCoverageDecision": {
        "type": "object",
        "properties": {
            "gap_count": {"type": "integer"},
            "pass_eligible_actions": {"type": "integer"},
            "reason_counts": {"type": "object", "additionalProperties": {"type": "integer"}},
            "review_concern_count": {"type": "integer"},
            "total_actions": {"type": "integer"},
        },
    },
    "SourceReference": {
        "type": "object",
        "properties": {
            "end_line": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "location": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "path": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "pointer": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "ref": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "start_column": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "start_line": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "type": {"type": "string"},
        },
        "additionalProperties": True,
    },
    "VerifierCapabilityChange": {
        "type": "object",
        "properties": {
            "change_bucket": {"type": "string"},
            "change_type": {"type": "string"},
            "id": {"type": "string"},
            "impact": {"type": "string"},
            "rationale": {"type": "string"},
            "related_finding_ids": {"type": "array", "items": {"type": "string"}},
            "source_path": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "source_start_line": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "subject": {"type": "string"},
            "subject_kind": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "VerifierCapabilityReview": {
        "type": "object",
        "properties": {
            "added": {"type": "integer"},
            "modified": {"type": "integer"},
            "notes": {"type": "array", "items": {"type": "string"}},
            "policy_weakened": {"type": "boolean"},
            "removed": {"type": "integer"},
            "top_changes": {"type": "array", "items": {"$ref": "VerifierCapabilityChange"}},
            "trust_root_touched": {"type": "boolean"},
        },
        "additionalProperties": False,
    },
    "VerifierFixTask": {
        "type": "object",
        "properties": {
            "actor": {"type": "string"},
            "allowed_repairs": {"type": "array", "items": {"$ref": "VerifierRepair"}},
            "forbidden_repairs": {"type": "array", "items": {"$ref": "VerifierRepair"}},
            "forbidden_shortcuts": {"type": "array", "items": {"type": "string"}},
            "instructions": {"type": "array", "items": {"type": "string"}},
            "patches": {"type": "array", "items": {"$ref": "VerifierFixTaskPatch"}},
            "safe_to_attempt": {"type": "boolean"},
            "verification_command": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "additionalProperties": False,
    },
    "VerifierFixTaskPatch": {
        "type": "object",
        "properties": {
            "check_id": {"type": "string"},
            "finding_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "patch": {"type": "object", "additionalProperties": True},
        },
        "additionalProperties": False,
    },
    "VerifierRepair": {
        "type": "object",
        "properties": {
            "actor": {"type": "string"},
            "check_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "command": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "finding_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "id": {"type": "string"},
            "kind": {"type": "string"},
            "reason": {"type": "string"},
            "target": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "additionalProperties": False,
    },
}

_V0_3_ROOT: dict[str, Any] = {
    "type": "object",
    "properties": {
        "agent_summary": {
            "anyOf": [{"type": "object", "additionalProperties": True}, {"type": "null"}]
        },
        "applicability": {"type": "string"},
        "artifacts": {"type": "object", "additionalProperties": {"type": "string"}},
        "base_notes": {"type": "array", "items": {"type": "string"}},
        "base_ref": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "base_report_json": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "base_status": {"type": "string"},
        "base_tree_sha": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "can_merge_without_human": {"type": "boolean"},
        "capability_review": {"$ref": "VerifierCapabilityReview"},
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "config": {"type": "string"},
        "control": {"$ref": "AgentControl"},
        "decision": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "diff_text_available": {"type": "boolean"},
        "execution": {"type": "string"},
        "fix_task": {"anyOf": [{"$ref": "VerifierFixTask"}, {"type": "null"}]},
        "forbidden_actions": {"type": "array", "items": {"type": "string"}},
        "forbidden_file_edits": {"type": "array", "items": {"type": "string"}},
        "head_exit_code": {"type": "integer"},
        "head_ref": {"type": "string"},
        "head_report_json": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "head_status": {"type": "string"},
        "head_tree_sha": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "headline": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "merge_verdict": {"type": "string"},
        "mode": {"type": "string"},
        "release_decision": {"anyOf": [{"$ref": "ReleaseDecision"}, {"type": "null"}]},
        "reviewer_summary": {
            "anyOf": [{"type": "object", "additionalProperties": True}, {"type": "null"}]
        },
        "runtime_behavior_verified": {"type": "boolean"},
        "static_analysis_only": {"type": "boolean"},
        "static_verdict_disclaimer": {"type": "string"},
        "trigger": {"type": "object", "additionalProperties": True},
        "verifier_schema_version": {"type": "string"},
        "workspace": {"type": "string"},
    },
    "additionalProperties": False,
}

_V0_4_DEFS: dict[str, Any] = {
    **_V0_3_DEFS,
    "EvidenceCoverageDecision": {
        "type": "object",
        "properties": {
            "binding_coverage": {"$ref": "BindingCoverageDecision"},
            "evidence_gaps": {"type": "array", "items": {"$ref": "EvidenceGap"}},
            "human_review_recommended": {"type": "boolean"},
            "identity_coverage": {"$ref": "IdentityCoverageDecision"},
            "level": {"type": "string"},
            "low_confidence_tool_count": {"type": "integer"},
            "policy_gap_count": {"type": "integer"},
            "semantic_coverage": {"$ref": "SemanticCoverageDecision"},
            "source_warning_count": {"type": "integer"},
        },
    },
    "FindingSupport": {
        "type": "object",
        "properties": {
            "blocking_eligible": {"type": "boolean"},
            "claim_ids": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": "string"},
            "evidence_bases": {"type": "array", "items": {"type": "string"}},
            "policy_eligible": {"type": "boolean"},
            "predicates": {"type": "array", "items": {"$ref": "PolicyPredicateEvidence"}},
            "status": {"type": "string"},
            "support_hash": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "PolicyPredicateEvidence": {
        "type": "object",
        "properties": {
            "claim_ids": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": "string"},
            "evidence_bases": {"type": "array", "items": {"type": "string"}},
            "expected": {},
            "observed": {},
            "policy_eligible": {"type": "boolean"},
            "predicate": {"type": "string"},
            "status": {"type": "string"},
            "why": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "additionalProperties": False,
    },
    "ReleaseDecisionItem": {
        "type": "object",
        "properties": {
            "baseline_status": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "blocks_release": {"type": "boolean"},
            "capability_refs": {"type": "array", "items": {"type": "string"}},
            "capability_trace_refs": {"type": "array", "items": {"type": "string"}},
            "check_id": {"type": "string"},
            "fingerprint": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "policy_evidence_source": {"anyOf": [{"$ref": "SourceReference"}, {"type": "null"}]},
            "severity": {"type": "string"},
            "source": {"anyOf": [{"$ref": "SourceReference"}, {"type": "null"}]},
            "support": {"anyOf": [{"$ref": "FindingSupport"}, {"type": "null"}]},
            "title": {"type": "string"},
        },
    },
}


#: Verifier version -> its published shape: the reduced top-level schema
#: (``root``) and its reduced ``$defs`` (``defs``), referenced by name.
LEGACY_VERIFIER_SHAPES: Mapping[str, Mapping[str, Any]] = {
    "0.1": {"root": _V0_1_ROOT, "defs": _V0_1_DEFS},
    # 0.2 changed no key and no type of 0.1 (#265).
    "0.2": {"root": _V0_1_ROOT, "defs": _V0_1_DEFS},
    "0.3": {"root": _V0_3_ROOT, "defs": _V0_3_DEFS},
    # 0.4 kept the 0.3 top level and added policy-finding evidence (#272).
    "0.4": {"root": _V0_3_ROOT, "defs": _V0_4_DEFS},
}

__all__ = ["LEGACY_VERIFIER_SHAPES", "has_legacy_verifier_shape"]
