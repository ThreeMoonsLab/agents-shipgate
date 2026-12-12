from __future__ import annotations

import json
import re
from collections.abc import Callable

from agents_shipgate.core.declaration_questions import progress_sentence
from agents_shipgate.core.disclaimers import STATIC_VERDICT_DISCLAIMER
from agents_shipgate.core.evidence_actions import display_literal
from agents_shipgate.core.findings.subject_rollup import (
    roll_up_findings,
    top_findings_block,
)
from agents_shipgate.report.capability_lock_diff_markdown import (
    render_capability_lock_diff_markdown,
)
from agents_shipgate.report.declaration_review import declaration_review_lines
from agents_shipgate.report.human_order import (
    CapabilityDeltaSubjectRollup,
    HumanArtifactContext,
    capability_delta_subject_rollup,
    should_render_surface_first,
    surface_lead,
)
from agents_shipgate.report.human_review import human_review_lines
from agents_shipgate.schemas.capabilities import CapabilityLockDiffV1
from agents_shipgate.schemas.human_review_request import HumanReviewRequestV1
from agents_shipgate.schemas.report import ReadinessReport
from agents_shipgate.schemas.verifier import (
    VerifierArtifact,
    VerifierCapabilityChange,
    VerifierCapabilityReview,
    VerifierFixTask,
)

STICKY_MARKER = "<!-- agents-shipgate-pr-comment -->"
TRUST_ROOT_CHECK_ID = "SHIP-VERIFY-TRUST-ROOT-TOUCHED"
_ESCAPE_RE = re.compile(r"([\\\[\]\(\)`*_{}#+\-.!|>])")
_IMPACT_LABELS = {
    "blocks_release": "blocks release",
    "insufficient_evidence": "insufficient evidence",
    "review_required": "review required",
    "informational": "informational",
    "none": "none",
}
_COMMENT_MAX_CHARS = 6000
_COLD_READER_LEAD_MAX_CHARS = 2000
_COLD_READER_OMISSION = "- … additional capability detail omitted; see report.md."

# Budget for the grouped summary inside a comment that is truncated at
# ``_COMMENT_MAX_CHARS``. Narrower than ``report.md`` on purpose: this block
# exists to tell a reviewer which subjects to open, and the report it links to
# carries the rest. One budget for both comment styles — a PR comment is one
# surface however it is laid out.
_COMMENT_SUBJECT_LIMIT = 4
_COMMENT_ROW_LIMIT = 3
_COMMENT_CAPABILITY_SUBJECT_LIMIT = 5
_COMMENT_CAPABILITY_CHANGE_LIMIT = 4
_COMMENT_CAPABILITY_SOURCE_LIMIT = 3
_COMMENT_CAPABILITY_MAX_CHARS = 1200
_COMMENT_PROSE_FIELD_MAX_CHARS = 400
_COMMENT_PROSE_OMISSION = "- … additional human summary detail omitted; see report.md."
# As long as the line it replaces, so a comment cut without a report keeps
# every line 1.1.0's cut kept (#819 review, cycle 6).
_HOST_COMPARISON_OMISSION = "- … more human summary detail omitted; see `verifier.json`."
# Changed declaration exceptions receive their own deterministic block budget.
# Packet §1 remains exhaustive; only the PR surface names a bounded prefix and
# states exactly how many rows live in report.json.
_COMMENT_DECLARATION_ROW_LIMIT = 3
_COMMENT_DECLARATION_BLOCK_MAX_CHARS = 1_000
_COMMENT_DECLARATION_DETAIL_MAX_CHARS = 400


def render_pr_comment(
    verifier: VerifierArtifact,
    *,
    report: ReadinessReport | None,
    style: str = "capability-review",
    capability_lock_diff: CapabilityLockDiffV1 | None = None,
    human_context: HumanArtifactContext | None = None,
    human_review_request: HumanReviewRequestV1 | None = None,
    other_surface: str = "",
) -> str:
    # The producer decides eligibility; this projection only accepts the same
    # current request identity, never a request retained from an earlier run.
    request = human_review_request
    if request is not None and (
        request.verification_request_id != verifier.request_id
        or request.decision_id != verifier.decision_id
        or request.input_set_id != verifier.input_set_id
        or request.head_tree_sha != verifier.head_tree_sha
        or verifier.decision != "review_required"
    ):
        request = None
    if style == "findings":
        comment = _render_findings_comment(
            verifier,
            report=report,
            human_context=human_context,
            human_review_request=request,
            other_surface=other_surface,
        )
    else:
        comment = _render_capability_review_comment(
            verifier,
            report=report,
            capability_lock_diff=capability_lock_diff,
            human_context=human_context,
            human_review_request=request,
            other_surface=other_surface,
        )
    if verifier.host_comparison is not None:
        from agents_shipgate.report.host_comparison import permission_guidance_lines

        # Existing facts, coverage, evidence and current control take their
        # original space first. Advisory choices use only what remains.
        guidance = permission_guidance_lines(
            verifier.host_comparison, markdown=True,
            max_chars=min(2400, _COMMENT_MAX_CHARS - len(comment) - 2),
        )
        if guidance:
            comment += "\n\n" + "\n".join(guidance)
    return comment


def _render_capability_review_comment(
    verifier: VerifierArtifact,
    *,
    report: ReadinessReport | None,
    capability_lock_diff: CapabilityLockDiffV1 | None,
    human_context: HumanArtifactContext | None,
    human_review_request: HumanReviewRequestV1 | None,
    other_surface: str = "",
) -> str:
    def prose(
        coverage_max_chars: int | None = None,
        entry_max_chars: int | None = None,
        entry_note: bool = True,
    ) -> list[str]:
        return [
            STICKY_MARKER,
            "## Agents Shipgate",
            *([other_surface] if other_surface else []),
            *(human_review_lines(human_review_request) if human_review_request else []),
            *_human_summary_lines(
                verifier,
                report=report,
                capability_lock_diff=capability_lock_diff,
                human_context=human_context,
                coverage_max_chars=coverage_max_chars,
                entry_max_chars=entry_max_chars,
                entry_note=entry_note,
            ),
        ]

    agent_block = _agent_instruction_block(verifier)
    compact_agent_block = _agent_instruction_block(verifier, compact=True)
    if verifier.host_comparison is None:
        prose_lines = prose()
    else:
        from agents_shipgate.report.host_comparison import with_entries_in_room

        # The coverage block takes only room the rest of the comment leaves
        # under the agent block it would get without the block (#812), and an
        # entry is shortened only when the comment would otherwise lose a
        # line after it (#819 review, cycles 4 and 6). The agent block is
        # chosen with every entry in its shortest form (bound 0, no note),
        # never longer than 1.1.0's, so a long entry never costs the full
        # block 1.1.0 kept.
        full_room = _COMMENT_MAX_CHARS - len("\n".join(agent_block)) - 1
        room = (
            full_room
            if len("\n".join(prose(0, 0, False))) <= full_room
            else _COMMENT_MAX_CHARS - len("\n".join(compact_agent_block)) - 1
        )
        prose_lines = with_entries_in_room(verifier.host_comparison, prose, room)
    comment = "\n".join([*prose_lines, *agent_block])
    if len(comment) <= _COMMENT_MAX_CHARS:
        return comment

    return _join_with_preserved_agent_block(
        prose_lines,
        compact_agent_block,
        limit=_COMMENT_MAX_CHARS,
        # Without a report there is no `report.md` to point to (#819 review, cycle 4).
        omission=_COMMENT_PROSE_OMISSION if report is not None else _HOST_COMPARISON_OMISSION,
    )


def _human_summary_lines(
    verifier: VerifierArtifact,
    *,
    report: ReadinessReport | None,
    capability_lock_diff: CapabilityLockDiffV1 | None,
    human_context: HumanArtifactContext | None,
    coverage_max_chars: int | None = None,
    entry_max_chars: int | None = None,
    entry_note: bool = True,
) -> list[str]:
    lines = ["", "### Human summary"]
    if verifier.host_comparison is not None:
        from agents_shipgate.report.host_comparison import host_comparison_lines
        lines.extend(
            host_comparison_lines(
                verifier.host_comparison,
                markdown=True,
                coverage_max_chars=coverage_max_chars,
                entry_max_chars=entry_max_chars,
                entry_note=entry_note,
                guidance_max_chars=0,
            )
        )
        lines.append("Advisory: no application release policy configured. This comparison grants no merge authority.")
        if verifier.host_comparison.comparison_status != "comparable":
            lines.extend(_next_actor_lines(verifier))
        lines.append("Evidence: `verifier.json` contains the compared commits, source paths and inventory digests.")
        return lines
    surface_first = bool(
        report is not None and should_render_surface_first(report, context=human_context)
    )
    review = (
        _capability_review(verifier, report)
        if report is not None and report.release_decision is not None
        else None
    )
    capability_lines = (
        _capability_delta_lines(
            capability_delta_subject_rollup(
                report,
                subject_limit=_COMMENT_CAPABILITY_SUBJECT_LIMIT,
            ),
            review=review,
        )
        if report is not None and review is not None
        else []
    )
    if surface_first and report is not None:
        lines.extend(
            _cold_reader_lines(
                report,
                capability_lines=capability_lines,
            )
        )
    lines.append(f"- Merge verdict: `{verifier.merge_verdict}`")
    lines.append(f"- Can merge without human: `{str(verifier.can_merge_without_human).lower()}`")
    lines.append(f"- Agent control state: `{verifier.control.state}`")
    lines.append(f"- Agent must stop: `{str(verifier.control.must_stop).lower()}`")
    # Publishing this pull request and merging it are separate authorities.
    # Say so on the surface a reviewer actually reads, so "the agent updated
    # the PR" is never mistaken for "the gate let it through".
    permissions = verifier.control.permissions
    lines.append(f"- Agent may update this PR: `{str(permissions.update_pr).lower()}`")
    lines.append(f"- Agent may merge: `{str(permissions.merge).lower()}`")
    if verifier.control.stop_reason:
        lines.append(
            f"- Agent stop reason: {_bounded_identity_code(verifier.control.stop_reason)}"
        )

    headline = _headline(verifier, report)
    if headline:
        lines.append(f"- Summary: {_bounded_prose(headline)}")

    if report is None or report.release_decision is None:
        if verifier.head_status == "skipped":
            lines.append("- Release gate: `not_applicable`")
            lines.append("- Reason: No Shipgate scan was required for this diff.")
        else:
            lines.append("- Release gate: `unknown`")
            lines.append(
                f"- Reason: Head scan did not produce a report (exit {verifier.head_exit_code})."
            )
        lines.extend(_next_actor_lines(verifier))
        lines.extend(_trigger_and_base_summary(verifier))
        lines.extend(_artifact_summary_lines(verifier))
        return lines

    decision = report.release_decision
    assert review is not None
    lines.append(f"- Release gate: `{decision.decision}`")
    lines.append(f"- Reason: {_bounded_prose(decision.reason)}")
    lines.extend(_coverage_recovery_lines(report))
    if not surface_first:
        lines.extend(capability_lines)
    if capability_lock_diff is not None:
        summary = capability_lock_diff.summary
        lines.append(
            "- Capability lock diff: "
            f"+{summary.added}, -{summary.removed}, "
            f"{summary.changed} changed, "
            f"{summary.reidentified} reidentified, "
            f"{summary.evidence_changed} evidence-only"
        )
    # How much of the declaration work is left, on the surface a reviewer of an
    # adopting repository reads. A gap tally says what is wrong; this says what
    # remains, which is the only one of the two the author can finish (#410).
    # Omitted entirely when nothing was ever asked, so a repository that owes
    # no declarations gains no line.
    progress = progress_sentence(
        decision.evidence_coverage.semantic_coverage.declaration_questions
    )
    if progress:
        lines.append(f"- {_escape(progress)}")
    for line in declaration_review_lines(
        decision.evidence_coverage.semantic_coverage.declaration_review,
        detail_limit=_COMMENT_DECLARATION_ROW_LIMIT,
        block_char_limit=_COMMENT_DECLARATION_BLOCK_MAX_CHARS,
        row_char_limit=_COMMENT_DECLARATION_DETAIL_MAX_CHARS,
        # Budgets apply to the bytes a reviewer actually sees, including the
        # list prefix and Markdown escaping. A raw 390-character row can grow
        # well past 400 when every character needs a backslash.
        render_for_budget=_render_declaration_comment_line,
    ):
        lines.append(_render_declaration_comment_line(line))
    lines.append(
        "- Fail policy: "
        f"would_fail_ci=`{str(decision.fail_policy.would_fail_ci).lower()}` "
        f"(exit {decision.fail_policy.exit_code})"
    )
    lines.append(f"- Static-verdict boundary: {_escape(STATIC_VERDICT_DISCLAIMER)}")
    lines.extend(_next_actor_lines(verifier))
    if not surface_first:
        lines.extend(_subject_rollup_lines(report))
    if review.trust_root_touched or review.policy_weakened:
        if review.trust_root_touched:
            lines.append("- Trust root touched: `true`")
        if review.policy_weakened:
            lines.extend(_policy_change_lines(review))
    lines.extend(_trigger_and_base_summary(verifier))
    lines.extend(_artifact_summary_lines(verifier))
    return lines


def _coverage_recovery_lines(report: ReadinessReport | None) -> list[str]:
    """Keep typed source remedies visible when the bulky fix task is omitted.

    The existing comment budget can replace fix_task with an artifact pointer.
    A reader should still see why the source needs input or a reader repair.
    This is bounded explanatory prose; the preserved control block is authority.
    """
    if report is None or report.release_decision is None:
        return []
    gaps = [
        gap for gap in report.release_decision.evidence_coverage.evidence_gaps
        if gap.kind == "source_warning" and gap.recovery is not None
    ]
    lines = []
    for gap in gaps[:3]:
        location = (
            f" Source: {_bounded_identity_code(display_literal(gap.source_ref))}."
            if gap.source_ref else ""
        )
        lines.append(f"- Source recovery: {_bounded_prose(gap.next_action.expects)}{location}")
    if len(gaps) > 3:
        lines.append(f"- {len(gaps) - 3} more source recoveries; see report.json evidence gaps.")
    return lines


def _capability_delta_lines(
    rollup: CapabilityDeltaSubjectRollup,
    *,
    review: VerifierCapabilityReview,
) -> list[str]:
    """Render the question a reviewer asks: how many subjects changed?

    The stable ``capability_review`` counts remain change-record counts for
    existing machine consumers.  Human copy instead uses the complete
    canonical report rollup, so a tool/action pair consumes one subject slot
    while both changes remain visible (#439).  The binding-diff axis stays
    separate: a subject newly outside analysis is not proven capability, but
    reporting ``+0`` without naming that fact is equally misleading (#437).
    """

    if rollup.enabled:
        subject_noun = "subject" if rollup.total_subjects == 1 else "subjects"
        change_noun = "change" if rollup.change_count == 1 else "changes"
        summary = (
            "- Capability delta (analysed surface): "
            f"{rollup.total_subjects} {subject_noun} across "
            f"{rollup.change_count} {change_noun} "
            f"(+{rollup.added_subjects} added, "
            f"{rollup.modified_subjects} modified, "
            f"-{rollup.removed_subjects} removed)"
        )
    else:
        summary = "- Capability delta (analysed surface): unavailable"

    outside = rollup.outside_analysis
    if outside.status == "complete" and outside.newly_outside_subjects:
        noun = "subject" if outside.newly_outside_subjects == 1 else "subjects"
        summary += f"; {outside.newly_outside_subjects} {noun} newly outside the analysed surface"
    elif outside.status == "unavailable":
        summary += "; newly outside the analysed surface: unknown (comparison unavailable)"

    if not rollup.subjects:
        lines = [summary]
        if review.notes:
            lines.append(f"- Capability delta note: {_bounded_prose(review.notes[0])}")
        return lines

    group_rows: list[str] = []
    for group in rollup.subjects:
        shown_changes = group.changes[:_COMMENT_CAPABILITY_CHANGE_LIMIT]
        detail = "; ".join(_escape(change) for change in shown_changes)
        hidden_changes = group.change_count - len(shown_changes)
        if hidden_changes:
            shown_types = set(group.change_types[:_COMMENT_CAPABILITY_CHANGE_LIMIT])
            omitted_types = tuple(
                dict.fromkeys(
                    change_type
                    for change_type in group.change_types[_COMMENT_CAPABILITY_CHANGE_LIMIT:]
                    if change_type not in shown_types
                )
            )
            if omitted_types:
                labels = ", ".join(
                    _capability_change_type_label(change_type) for change_type in omitted_types
                )
                detail += f"; omitted change types: {_escape(labels)}"
            change_noun = "change" if hidden_changes == 1 else "changes"
            detail += f"; … and {hidden_changes} more {change_noun}"
        if group.sources:
            shown_sources = group.sources[:_COMMENT_CAPABILITY_SOURCE_LIMIT]
            detail += "; sources: " + ", ".join(
                _source_location_code(source.path, source.start_line)
                for source in shown_sources
            )
            hidden_sources = len(group.sources) - len(shown_sources)
            if hidden_sources:
                noun = "source" if hidden_sources == 1 else "sources"
                detail += f" (+{hidden_sources} more {noun})"
        group_rows.append(f"  - {_identity_code(group.subject)}: {detail}")

    heading = "- Top capability changes by subject:"
    # Choose the largest risk-ranked prefix that fits the capability block's
    # own budget. Counts then include both the subject limit and the character
    # budget; an outer comment bound never turns an exact claim into a lie.
    for shown_count in range(len(group_rows), -1, -1):
        shown_change_count = sum(
            group.change_count for group in rollup.subjects[:shown_count]
        )
        hidden_subjects = rollup.total_subjects - shown_count
        hidden_change_count = rollup.change_count - shown_change_count
        candidate = [summary, heading]
        if hidden_subjects:
            subject_noun = "subject" if hidden_subjects == 1 else "subjects"
            change_noun = "change" if hidden_change_count == 1 else "changes"
            candidate.append(
                "  - … and "
                f"{hidden_subjects} more {subject_noun} "
                f"({hidden_change_count} {change_noun}) not shown."
            )
        candidate.extend(group_rows[:shown_count])
        if len("\n".join(candidate)) <= _COMMENT_CAPABILITY_MAX_CHARS:
            return candidate

    # Summary + heading + exact disclosure are bounded constants; the loop's
    # zero-row candidate always fits. Keep a defensive return for type tools.
    return [summary]


def _cold_reader_lines(
    report: ReadinessReport,
    *,
    capability_lines: list[str] | None = None,
) -> list[str]:
    surface_lines = [f"- {_escape(line)}" for line in surface_lead(report).text_lines()]
    return _bounded_cold_reader_lines(
        surface_lines,
        required_lines=capability_lines or [],
        trailing_lines=_subject_rollup_lines(report),
    )


def _bounded_cold_reader_lines(
    surface_lines: list[str],
    *,
    required_lines: list[str],
    trailing_lines: list[str],
) -> list[str]:
    """Bound a cold lead while preserving its exact capability disclosure."""

    lines = [*surface_lines, *required_lines, *trailing_lines]
    if len("\n".join(lines)) <= _COLD_READER_LEAD_MAX_CHARS:
        return lines
    budget = _COLD_READER_LEAD_MAX_CHARS - len(_COLD_READER_OMISSION) - 1

    required_length = len("\n".join(required_lines))
    if required_length > budget:
        # ``_capability_delta_lines`` has its own stricter 1,200-character
        # budget, so this is defensive for direct/private callers only.
        return [
            *_truncate_markdown_lines(
                required_lines,
                budget,
                omission=_COLD_READER_OMISSION,
            ).splitlines()
        ]

    shown_surface: list[str] = []
    for line in surface_lines:
        candidate = [*shown_surface, line, *required_lines]
        if len("\n".join(candidate)) > budget:
            break
        shown_surface.append(line)

    shown = [*shown_surface, *required_lines]
    for line in trailing_lines:
        if len("\n".join([*shown, line])) > budget:
            break
        shown.append(line)
    return [*shown, _COLD_READER_OMISSION]


def _subject_rollup_lines(report: ReadinessReport) -> list[str]:
    """The grouped findings block, for the renderer a reviewer actually gets.

    ``capability-review`` is the default style and ``findings`` is the legacy
    one being retired, so putting the #364 rollup only in the latter would
    have shipped the change to nobody: what this comment told a reviewer was
    what *moved*, with no view of what is wrong per tool.  Both styles render
    the same projection at the same budget now — a PR comment is one surface
    however it is laid out.

    Nested one level, because everything in this comment is a bullet under
    "Human summary", and omitted entirely when nothing is selected: a
    repository with no critical or high finding and nothing named by the
    decision gains no line.
    """

    groups = roll_up_findings(report)
    if not groups:
        return []
    block = top_findings_block(
        groups,
        group_limit=_COMMENT_SUBJECT_LIMIT,
        row_limit=_COMMENT_ROW_LIMIT,
        escape=_escape,
        heading="Findings by subject",
        bullet="  - ",
        row_prefix="    - ",
    )
    return [f"- {block[0]}", *block[1:]]


def _next_actor_lines(verifier: VerifierArtifact) -> list[str]:
    action = verifier.first_next_action
    if action is None:
        return ["- Next actor: `human`"]
    lines = [f"- Next actor: `{action.actor}`"]
    if action.why:
        lines.append(f"- Next action: {_bounded_prose(action.why)}")
    if action.command:
        lines.append(f"- Next command: {_code(action.command)}")
    return lines


def _trigger_and_base_summary(verifier: VerifierArtifact) -> list[str]:
    # This block follows the capability disclosure in the default layout, so
    # the outer row-aware truncator may consume it without hiding the delta.
    # Retain the full value here for report compatibility; the findings layout
    # places the trigger first and therefore bounds its own copy.
    lines = [f"- Trigger: {_escape(verifier.trigger.get('rationale') or 'not evaluated')}"]
    if verifier.base_status != "not_requested":
        base = verifier.base_ref or "(none)"
        lines.append(f"- Base diff: `{base}` -> `{verifier.base_status}`")
        for note in verifier.base_notes[:2]:
            lines.append(f"  - {_escape(note)}")
    return lines


def _artifact_summary_lines(verifier: VerifierArtifact) -> list[str]:
    if not verifier.artifacts:
        return []
    lines = ["- Artifacts:"]
    for key in (
        "verifier_json",
        "verify_run_json",
        "agent_handoff_json",
        "report_json",
        "report_sarif",
        "packet_json",
        "capability_lock_json",
        "base_capability_lock_json",
        "capability_lock_diff_json",
        "capability_lock_diff_markdown",
        "capability_delta_attestation_json",
        "capability_delta_attestation_v2_json",
    ):
        value = verifier.artifacts.get(key)
        if value:
            label = key.replace("_", ".")
            lines.append(f"  - [{label}]({_escape_link(value)})")
    return lines


def _agent_instruction_block(
    verifier: VerifierArtifact,
    *,
    compact: bool = False,
) -> list[str]:
    payload = _agent_instruction_payload(verifier, compact=compact)
    return [
        "",
        "### Agent instruction block",
        "```json",
        json.dumps(payload, indent=2, sort_keys=True),
        "```",
    ]


def _agent_instruction_payload(
    verifier: VerifierArtifact,
    *,
    compact: bool,
) -> dict[str, object]:
    verifier_json = verifier.artifacts.get("verifier_json")
    handoff_json = verifier.artifacts.get("agent_handoff_json")
    fix_task = verifier.fix_task.model_dump(mode="json") if verifier.fix_task is not None else None
    control = verifier.control.model_dump(mode="json")
    if compact:
        if fix_task is not None:
            fix_task = _artifact_pointer(
                handoff_json or verifier_json,
                "fix_task omitted from PR comment size budget; read agent-handoff.json or verifier.json.fix_task.",
            )
    payload = {
        "agent_handoff": handoff_json,
        "merge_verdict": verifier.merge_verdict,
        "can_merge_without_human": verifier.can_merge_without_human,
        "control": control,
        "fix_task": fix_task,
        "verification_command": (
            verifier.fix_task.verification_command if verifier.fix_task is not None else None
        ),
    }
    return payload


def _artifact_pointer(artifact: str | None, reason: str) -> dict[str, object]:
    return {
        "omitted": True,
        "reason": reason,
        "artifact": artifact,
    }


def _join_with_preserved_agent_block(
    prose_lines: list[str],
    agent_block: list[str],
    *,
    limit: int,
    omission: str = _COMMENT_PROSE_OMISSION,
) -> str:
    block = "\n".join(agent_block)
    budget = limit - len(block) - 1
    if budget > 0:
        prose = _truncate_markdown_lines(
            prose_lines,
            budget,
            omission=omission,
        )
    else:
        prose = "\n".join(
            [
                STICKY_MARKER,
                "## Agents Shipgate",
                "",
                "### Human summary",
                "- Summary: PR comment prose omitted; read verifier.json for the full review.",
            ]
        )
    return f"{prose}\n{block}"


def _source_suffix(path: str | None, line: int | None) -> str:
    if not path:
        return ""
    # Paths are data, not Markdown. A dynamic code fence preserves brackets,
    # emphasis markers, and embedded backticks without allowing them to forge
    # links or formatting in a PR comment.
    return f" ({_source_location_code(path, line)})"


def _source_location_code(path: str, line: int | None) -> str:
    location = f"{path}:{line}" if line is not None else path
    return _identity_code(location)


def _render_findings_comment(
    verifier: VerifierArtifact,
    *,
    report: ReadinessReport | None,
    human_context: HumanArtifactContext | None,
    human_review_request: HumanReviewRequestV1 | None,
    other_surface: str = "",
) -> str:
    surface_first = bool(
        report is not None and should_render_surface_first(report, context=human_context)
    )
    capability_lines = (
        _capability_delta_lines(
            capability_delta_subject_rollup(
                report,
                subject_limit=_COMMENT_CAPABILITY_SUBJECT_LIMIT,
            ),
            review=verifier.capability_review,
        )
        if report is not None and report.release_decision is not None
        else []
    )
    title = (
        "## Agents Shipgate"
        if surface_first or verifier.host_comparison is not None
        else f"## Agents Shipgate result: {verifier.merge_verdict}"
    )
    lines = [STICKY_MARKER, title]
    if verifier.host_comparison is not None:
        from agents_shipgate.report.host_comparison import (
            host_comparison_lines,
            with_entries_in_room,
        )

        comparison = verifier.host_comparison

        def host_lines(
            coverage_max_chars: int, entry_max_chars: int | None, entry_note: bool
        ) -> list[str]:
            return [
                *lines,
                *([other_surface] if other_surface else []),
                *host_comparison_lines(
                    comparison,
                    markdown=True,
                    coverage_max_chars=coverage_max_chars,
                    entry_max_chars=entry_max_chars,
                    entry_note=entry_note,
                    guidance_max_chars=0,
                ),
                "Advisory: no application release policy configured. This comparison grants no merge authority.",
                *(_next_actor_lines(verifier) if comparison.comparison_status != "comparable" else []),
                *_artifact_lines(verifier, links=False),
            ]

        return _truncate_markdown_lines(
            with_entries_in_room(comparison, host_lines, _COMMENT_MAX_CHARS),
            _COMMENT_MAX_CHARS,
            # Without a report there is no `report.md` to point to (#819 review, cycle 4).
            omission=_COMMENT_PROSE_OMISSION if report is not None else _HOST_COMPARISON_OMISSION,
        )
    if human_review_request is not None:
        lines.extend(human_review_lines(human_review_request))
    if surface_first and report is not None:
        lines.extend(
            [
                "",
                *_cold_reader_lines(
                    report,
                    capability_lines=capability_lines,
                ),
            ]
        )
    lines.extend(
        _verifier_lead(
            verifier,
            include_release_gate=report is None or not surface_first,
        )
    )
    lines.extend(_coverage_recovery_lines(report))
    if not surface_first:
        # Keep the exact grouped disclosure ahead of repository-controlled
        # prose. The final row-aware bound may omit later context, but it must
        # never turn a seven-subject delta into a summary with no exact hidden
        # count merely because a trigger or release reason contains Markdown.
        lines.extend(capability_lines)
    lines.append("")
    lines.append(f"Trigger: {_bounded_prose(verifier.trigger.get('rationale') or 'not evaluated')}")
    if verifier.base_status != "not_requested":
        base = verifier.base_ref or "(none)"
        lines.append(f"Base diff: `{base}` -> `{verifier.base_status}`")
        for note in verifier.base_notes[:2]:
            lines.append(f"- {_bounded_prose(note)}")

    if report is None or report.release_decision is None:
        if verifier.head_status == "skipped":
            lines.append("")
            lines.append("No Shipgate scan was required for this diff.")
        else:
            lines.append("")
            lines.append(f"Head scan did not produce a report (exit {verifier.head_exit_code}).")
        lines.extend(_artifact_lines(verifier, links=False))
        return _truncate_markdown_lines(
            lines,
            6000,
            omission=_COMMENT_PROSE_OMISSION,
        )

    decision = report.release_decision
    lines.extend(
        [
            "",
            f"Release gate: `{decision.decision}`",
            f"Reason: {_bounded_prose(decision.reason)}",
            (f"Blockers: {len(decision.blockers)} · Review items: {len(decision.review_items)}"),
            (
                "Fail policy: "
                f"would_fail_ci=`{str(decision.fail_policy.would_fail_ci).lower()}` "
                f"(exit {decision.fail_policy.exit_code})"
            ),
            f"Static-verdict boundary: {_escape(STATIC_VERDICT_DISCLAIMER)}",
        ]
    )
    if report.agent_summary and report.agent_summary.headline:
        lines.append(f"Summary: {_bounded_prose(report.agent_summary.headline)}")
    if report.reviewer_summary and report.reviewer_summary.first_recommended_surface:
        surface = report.reviewer_summary.first_recommended_surface
        lines.append(
            "Reviewer start: "
            f"{_bounded_identity_code(surface.name)} - {_bounded_prose(surface.why)}"
        )

    lines.extend(_diff_lines(report))
    groups = roll_up_findings(report)
    lines.append("")
    if groups and not surface_first:
        # Grouped by subject (#364). A reviewer reads this comment to decide
        # what to look at, and three rows of one check family on three sibling
        # tools names one thing to look at while the other four go unmentioned.
        lines.extend(
            top_findings_block(
                groups,
                group_limit=_COMMENT_SUBJECT_LIMIT,
                row_limit=_COMMENT_ROW_LIMIT,
                escape=_escape,
                bullet="- ",
                row_prefix="  - ",
            )
        )
    elif not surface_first:
        lines.append("No critical or high findings.")
    lines.extend(_artifact_lines(verifier, links=False))
    return _truncate_markdown_lines(
        lines,
        6000,
        omission=_COMMENT_PROSE_OMISSION,
    )


def _verifier_lead(
    verifier: VerifierArtifact,
    *,
    include_release_gate: bool = True,
) -> list[str]:
    lines = [
        "",
        f"Merge verdict: `{verifier.merge_verdict}`",
        f"Can merge without human: `{str(verifier.can_merge_without_human).lower()}`",
    ]
    if include_release_gate and verifier.decision:
        lines.append(f"Release gate: `{verifier.decision}`")
    if verifier.human_review is not None and verifier.human_review.required:
        why = verifier.human_review.why or "Human review required before merge."
        lines.append(f"Human review: {_bounded_identity_code(why)}")
    return lines


def _headline(
    verifier: VerifierArtifact,
    report: ReadinessReport | None,
) -> str | None:
    if verifier.headline:
        return verifier.headline
    if report is not None and report.release_decision is not None:
        return report.release_decision.reason
    return None


def _trigger_and_base_lines(verifier: VerifierArtifact) -> list[str]:
    lines = [
        "",
        f"Trigger: {_bounded_prose(verifier.trigger.get('rationale') or 'not evaluated')}",
    ]
    if verifier.base_status != "not_requested":
        base = verifier.base_ref or "(none)"
        lines.append(f"Base diff: `{base}` -> `{verifier.base_status}`")
        for note in verifier.base_notes[:2]:
            lines.append(f"- {_bounded_prose(note)}")
    return lines


def _capability_review(
    verifier: VerifierArtifact,
    report: ReadinessReport,
) -> VerifierCapabilityReview:
    return verifier.capability_review


def _capability_change_table(review: VerifierCapabilityReview) -> list[str]:
    lines = ["", "### Capability changes"]
    if not review.top_changes:
        lines.append("No capability changes were detected by the enabled diff surfaces.")
        for note in review.notes[:2]:
            lines.append(f"- {_escape(note)}")
        return lines

    lines.extend(
        [
            "| Impact | Change | Subject | Why |",
            "|---|---|---|---|",
        ]
    )
    for change in review.top_changes[:5]:
        lines.append(
            "| "
            f"{_table_cell(_impact(change))} | "
            f"{_table_cell(_humanize_change(change.change_type))} | "
            f"{_table_cell(_code(change.subject))} | "
            f"{_table_cell(change.rationale)} |"
        )
    return lines


def _capability_lock_diff_lines(diff: CapabilityLockDiffV1) -> list[str]:
    rendered = render_capability_lock_diff_markdown(
        diff,
        heading_level=3,
        max_rows=5,
    ).rstrip()
    if not rendered:
        return []
    return ["", *rendered.splitlines()]


def _policy_change_lines(review: VerifierCapabilityReview) -> list[str]:
    """Say what the run established about the policy, not how it routed it.

    ``policy_weakened`` is the fail-closed routing flag: it is raised whenever
    the direction may have moved, including when there was no base policy to
    compare against at all. Printing it as ``Policy weakened: true`` reported a
    proven weakening on every first adoption — the one audience least able to
    tell the difference. The route is unchanged; only the claim is now taken
    from ``policy_weakening_proven``, the narrower fact that a comparison
    actually ran.
    """

    if review.policy_weakening_proven:
        return ["- Policy weakened: `true`"]
    return [
        "- Policy changed, weakening unproven: `true` "
        "(no base policy was available to compare against; "
        "routed to human review as if weakened)"
    ]


def _trust_root_warning_lines(
    review: VerifierCapabilityReview,
    report: ReadinessReport,
) -> list[str]:
    protected_rows = list(report.protected_surface_changes)
    fallback_warnings = []
    if not protected_rows and review.trust_root_touched:
        fallback_warnings = [
            finding
            for finding in report.findings
            if not finding.suppressed and finding.check_id == TRUST_ROOT_CHECK_ID
        ]
    if not protected_rows and not fallback_warnings and not review.policy_weakened:
        return []
    lines = ["", "### Trust-root warnings"]
    for row in protected_rows[:5]:
        lines.append(f"- {_code(row.path)} ({_escape(row.kind)}): human review is required.")
    for finding in fallback_warnings[: max(0, 5 - len(protected_rows))]:
        evidence = finding.evidence or {}
        path = evidence.get("changed_file") or finding.title
        trust_root_class = evidence.get("trust_root_class") or "trust root"
        lines.append(f"- {_code(path)} ({_escape(trust_root_class)}): human review is required.")
    if review.policy_weakened:
        lines.append(
            "- Release policy weakening was detected; a human must approve the change."
            if review.policy_weakening_proven
            else (
                "- The release policy changed and no base policy was available to prove "
                "the change does not weaken the gate; a human must approve it."
            )
        )
    if protected_rows or fallback_warnings or review.policy_weakened:
        lines.append(
            "- Do not suppress findings, lower severity, or edit evidence just to make CI pass."
        )
    return lines


def _required_before_merge_lines(
    report: ReadinessReport,
    review: VerifierCapabilityReview,
    fix_task: VerifierFixTask | None = None,
) -> list[str]:
    lines = ["", "### Required before merge"]
    # When verify produced a fix_task it is the authoritative repair contract;
    # render it verbatim so the human surface and verifier.json never tell
    # different stories about who acts next and whether it is safe.
    if fix_task is not None:
        who = "Coding agent" if fix_task.actor == "coding_agent" else "Human"
        safety = (
            "safe for the coding agent to attempt"
            if fix_task.safe_to_attempt
            else "human authority required — a coding agent must not self-resolve"
        )
        lines.append(f"Actor: {who} ({safety}).")
        for index, instruction in enumerate(fix_task.instructions[:6], start=1):
            lines.append(f"{index}. {_escape(instruction)}")
        if fix_task.verification_command:
            lines.append(f"Then re-verify: {_code(fix_task.verification_command)}")
        return lines
    items: list[str] = []
    if review.trust_root_touched or review.policy_weakened:
        items.append("Human: review the release-gate or policy change before merge.")
    if report.agent_summary and report.agent_summary.first_recommended_action:
        action = report.agent_summary.first_recommended_action
        detail = action.why
        if action.command:
            detail = f"{detail} Command: `{action.command}`"
        actor = "Coding agent" if action.kind == "command" else "Human"
        items.append(f"{actor}: {detail}")
    if not items:
        if report.release_decision.decision == "passed":
            items.append("No Shipgate release action is required.")
        else:
            items.append(report.release_decision.reason)
    for index, item in enumerate(items[:5], start=1):
        lines.append(f"{index}. {_escape(item)}")
    return lines


def _impact(change: VerifierCapabilityChange) -> str:
    return _IMPACT_LABELS.get(change.impact, change.impact)


def _humanize_change(value: str) -> str:
    return value.replace("_", " ")


def _diff_lines(report: ReadinessReport) -> list[str]:
    lines: list[str] = []
    action_diff = report.action_surface_diff
    if action_diff.enabled:
        summary = action_diff.summary
        lines.append("")
        lines.append("### Action Surface Diff")
        lines.append(
            f"Actions: +{summary.actions_added}, "
            f"-{summary.actions_removed}, {summary.actions_modified} modified"
        )
    elif action_diff.notes:
        lines.append(f"Action-surface diff: {_escape(action_diff.notes[0])}")

    tool_diff = report.tool_surface_diff
    if tool_diff.enabled:
        summary = tool_diff.summary
        lines.append("")
        lines.append("### What changed")
        lines.append(
            f"Tools: +{summary.tools_added}, "
            f"-{summary.tools_removed}, {summary.tools_changed} changed"
        )
        lines.append(
            f"Finding identities: {summary.new_findings} added, "
            f"{summary.resolved_findings} absent, {summary.accepted_debt} accepted debt. "
            "Identity differences do not attribute a finding to this change; inspect the evidence comparison notes in report.json."
        )
    elif tool_diff.notes:
        lines.append(f"Tool-surface diff: {_escape(tool_diff.notes[0])}")
    return lines


def _artifact_lines(verifier: VerifierArtifact, *, links: bool = True) -> list[str]:
    artifacts = verifier.artifacts
    if not artifacts:
        return []
    if not links:
        lines = [
            "",
            "Artifacts:",
            "Available in the `agents-shipgate-reports` workflow artifact.",
        ]
        for key in (
            "report_markdown",
            "report_json",
            "report_sarif",
            "packet_json",
            "capability_lock_json",
            "base_capability_lock_json",
            "capability_lock_diff_json",
            "capability_lock_diff_markdown",
            "verifier_json",
            "verify_run_json",
        ):
            if key in artifacts:
                lines.append(f"- `{artifacts[key]}`")
        return lines

    lines = ["", "### Artifacts"]
    lines.append("Available in the `agents-shipgate-reports` workflow artifact.")
    for key in (
        "report_markdown",
        "report_json",
        "report_sarif",
        "packet_json",
        "capability_lock_json",
        "base_capability_lock_json",
        "capability_lock_diff_json",
        "capability_lock_diff_markdown",
        "verifier_json",
        "verify_run_json",
        "pr_comment",
    ):
        if key in artifacts:
            label = key.replace("_", ".")
            lines.append(f"- [{label}]({_escape_link(artifacts[key])})")
    return lines


def _escape(value: object) -> str:
    return _ESCAPE_RE.sub(r"\\\1", str(value or ""))


def _bounded_prose(
    value: object,
    limit: int = _COMMENT_PROSE_FIELD_MAX_CHARS,
) -> str:
    """Escape and bound one repository-controlled value by rendered size."""

    text = _single_line(value)
    rendered = _escape(text)
    if len(rendered) <= limit:
        return rendered
    return _longest_bounded_rendering(text, limit=limit, renderer=_escape)


def _bounded_identity_code(
    value: object,
    limit: int = _COMMENT_PROSE_FIELD_MAX_CHARS,
) -> str:
    """Render one dynamic code span within a complete rendered-size budget."""

    text = _single_line(value)
    rendered = _identity_code(text)
    if len(rendered) <= limit:
        return rendered
    return _longest_bounded_rendering(text, limit=limit, renderer=_identity_code)


def _single_line(value: object) -> str:
    return str(value or "").replace("\r", " ").replace("\n", " ")


def _longest_bounded_rendering(
    text: str,
    *,
    limit: int,
    renderer: Callable[[object], str],
) -> str:
    """Binary-search a raw prefix whose complete Markdown rendering fits."""

    suffix = "…"
    low = 0
    high = len(text)
    best = renderer(suffix)
    while low <= high:
        midpoint = (low + high) // 2
        candidate = renderer(f"{text[:midpoint]}{suffix}")
        if len(candidate) <= limit:
            best = candidate
            low = midpoint + 1
        else:
            high = midpoint - 1
    return best


def _render_declaration_comment_line(line: str) -> str:
    return f"- {_escape(line)}"


def _table_cell(value: object) -> str:
    return str(value or "").replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _code(value: object) -> str:
    text = str(value or "").replace("`", "")
    return f"`{text}`"


def _identity_code(value: object) -> str:
    """Render a visible identity without deleting embedded backticks.

    A fence longer than every run in the value keeps the reader-facing label
    intact. CommonMark removes one space from both edges only when both are
    present, so padding must be symmetric: it is needed for edge backticks and
    for a value that genuinely starts *and* ends with a space. One-sided spaces
    are already preserved without padding.
    """

    text = str(value or "")
    longest_run = max(
        (len(match.group(0)) for match in re.finditer(r"`+", text)),
        default=0,
    )
    fence = "`" * (longest_run + 1)
    needs_padding = (
        text.startswith("`") or text.endswith("`") or (text.startswith(" ") and text.endswith(" "))
    )
    padded = f" {text} " if needs_padding else text
    return f"{fence}{padded}{fence}"


def _capability_change_type_label(change_type: str) -> str:
    """Turn ``action_added`` into compact adopter-facing prose."""

    subject_kind, separator, direction = change_type.rpartition("_")
    if not separator:
        return change_type.replace("_", " ")
    return f"{subject_kind.replace('_', ' ')} {direction}"


def _escape_link(value: object) -> str:
    text = str(value or "")
    return text.replace(")", "%29").replace(" ", "%20")


def _truncate(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    if limit <= 3:
        return "." * max(limit, 0)
    return value[: limit - 3] + "..."


def _truncate_markdown_lines(
    lines: list[str],
    limit: int,
    *,
    omission: str,
) -> str:
    """Bound Markdown without cutting through a row, link, or code fence."""

    rendered = "\n".join(lines)
    if len(rendered) <= limit:
        return rendered
    if limit <= len(omission):
        return _truncate(omission, limit)
    budget = limit - len(omission) - 1
    shown: list[str] = []
    used = 0
    for line in lines:
        added = len(line) + (1 if shown else 0)
        if used + added > budget:
            break
        shown.append(line)
        used += added
    if not shown:
        return omission
    return "\n".join([*shown, omission])


__all__ = ["STICKY_MARKER", "render_pr_comment"]
