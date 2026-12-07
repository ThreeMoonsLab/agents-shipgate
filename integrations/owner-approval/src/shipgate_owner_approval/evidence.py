"""A narrow owner route. Static reports are preserved, never restamped as passed."""

from .models import Refused, ReviewItem, digest

# Explicit new integration policy. No generic acceptance of human_review_required.
OWNER_REVIEW_CHECKS = frozenset({"SHIP-VERIFY-TRUST-ROOT-TOUCHED"})


def _boundary_items(boundary: dict) -> list[ReviewItem]:
    if (boundary.get("control") or {}).get("state") not in {
        "complete", "review_publishable", "agent_action_required"
    }:
        raise Refused("boundary_incomplete_or_stopped")
    if boundary.get("input_coverage") != "complete" or boundary.get("issues"):
        raise Refused("boundary_incomplete_or_stopped")
    if (boundary["control"]["state"] == "agent_action_required"
            and (boundary["control"].get("next_action") or {}).get("kind") != "verify"):
        raise Refused("boundary_action_unresolved")
    boundary_items = []
    for row in boundary.get("violations", []):
        if (row.get("check_id") != "SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED"
                or row.get("risk_level") not in {"low", "medium"}
                or row.get("action") != "require_review"):
            raise Refused("boundary_review_class_not_supported")
        boundary_items.append(ReviewItem(check_id=row["check_id"], fingerprint=digest(row),
                                        title=row["title"] + " (" + row["path"] + ")"))
    return boundary_items


def _complete_coverage(release: dict):
    coverage = release.get("evidence_coverage") or {}
    if (coverage.get("source_warning_count") != 0
            or coverage.get("low_confidence_tool_count") != 0
            or coverage.get("policy_gap_count") != 0 or coverage.get("evidence_gaps")):
        raise Refused("incomplete_evidence")
    for key in ("semantic_coverage", "identity_coverage", "binding_coverage"):
        dim = coverage.get(key) or {}
        if dim.get("gap_count") != 0:
            raise Refused("incomplete_evidence")
    semantic, identity, binding = (coverage[k] for k in
                                  ("semantic_coverage", "identity_coverage", "binding_coverage"))
    if (semantic.get("pass_eligible_actions") != semantic.get("total_actions")
            or semantic.get("review_concern_count") != 0 or semantic.get("acknowledged_overrides")
            or identity.get("pass_eligible_tools") != identity.get("canonical_tools")
            or identity.get("ambiguous_name_count") != 0 or binding.get("pass_eligible") is not True):
        raise Refused("incomplete_evidence")


def _release_items(release: dict) -> list[ReviewItem]:
    rows = release.get("review_items")
    if not isinstance(rows, list):
        raise Refused("review_set_missing")
    if release["decision"] == "passed" and rows:
        raise Refused("verdict_mismatch")
    if release["decision"] == "review_required" and not rows:
        raise Refused("review_set_missing")
    result = []
    for row in rows:
        if (row.get("check_id") not in OWNER_REVIEW_CHECKS
                or row.get("blocks_release") is not False
                or row.get("baseline_status") is not None
                or row.get("severity") not in {"low", "medium"}):
            raise Refused("review_class_not_supported")
        result.append(ReviewItem(check_id=row["check_id"], fingerprint=row.get("fingerprint")
                                or row.get("id"), title=row["title"]))
    return result


def classify(report: dict, verifier: dict, boundary: dict) -> tuple[ReviewItem, ...]:
    if verifier.get("execution") != "succeeded":
        raise Refused("verification_failed")
    control = verifier.get("control") or {}
    if control.get("state") not in {"complete", "review_publishable"}:
        raise Refused("verification_not_publishable")
    boundary_items = _boundary_items(boundary)
    release = report.get("release_decision") or {}
    if release.get("decision") not in {"passed", "review_required"} or release.get("blockers"):
        raise Refused("release_blocked")
    if verifier.get("decision") != release["decision"]:
        raise Refused("verdict_mismatch")
    _complete_coverage(release)
    if (report.get("verifier_summary") or {}).get("policy_weakened") is not False:
        raise Refused("policy_weakening_or_unknown")
    return tuple(sorted(_release_items(release) + boundary_items,
                        key=lambda r: (r.check_id, r.fingerprint)))
