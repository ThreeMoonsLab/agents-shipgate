"""Offline detector and issue planning rules for the development queue (#1169)."""

from __future__ import annotations

import hashlib
import json
import re

TARGET = "ThreeMoonsLab/agents-shipgate"
DETECTOR = "application-development/2"
RELATED = {
    "candidate_noise": [1146],
    "withheld": [1147, 1001],
    "summary_missing": [914, 1168],
    "unexpected_removal": [874, 1147],
}
HEX = re.compile("[0-9a-f]{64}")


def digest(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def _expected(rows, change):
    matches = [
        row for row in rows
        if (row["agent"], row["tool"]) == (change["agent"], change["tool"])
    ]
    if change["change"] == "no_removal":
        # A possible removal is not a statement that the binding was removed.
        return "unexpected_removal" if any(r["change"] == "removed" for r in matches) else None
    if any(row["change"] == change["change"] for row in matches):
        return None
    if any(row["change"] != "not_established" for row in matches):
        return "wrong_direction"
    return "withheld" if matches else "binding_omission"


def _observed(rows, change):
    """A fix requires a stated row and the binding sides its direction entails."""
    kind = change["change"]

    def matches(binding, absent):
        if absent:
            return binding is None
        return isinstance(binding, dict) and all(binding.get(k) == change[k] for k in ("agent", "tool"))

    return any(
        (row["agent"], row["tool"], row["change"]) == (change["agent"], change["tool"], kind)
        and row.get("candidate_change") is None and not row.get("uncertainty")
        and "before" in row and "after" in row
        and matches(row["before"], kind == "added")
        and matches(row["after"], kind == "removed")
        for row in rows
    )


def positive_replay(attempts, review):
    if review["framework"] not in ("openai_agents_sdk", "google_adk"):
        return False
    expected = [c for c in review["expected_changes"] if c["change"] in ("added", "removed", "changed")]
    if not expected:
        return False
    for attempt in attempts:
        answer = json.loads(attempt["stdout"])
        if answer["comparison_status"] not in ("compared", "partial"):
            return False
        if not all(_observed(answer["rows"], change) for change in expected):
            return False
    return True


def _semantic(answer, review):
    rows = answer["rows"]
    if review["framework"] == "unsupported":
        return []
    observations = []
    shown = {
        (finding["agent"], tool["tool"])
        for finding in answer["summary"].get("findings", [])
        for tool in finding["tools"]
    }
    for i, change in enumerate(review["expected_changes"]):
        if reason := _expected(rows, change):
            observations.append((reason, f"expected_changes[{i}] vs rows", False))
        if change.get("in_summary") and any(
            r["agent"] == change["agent"] and r["tool"] == change["tool"] for r in rows
        ) and (change["agent"], change["tool"]) not in shown:
            observations.append(("summary_missing", f"expected_changes[{i}] vs summary", False))
    for i, row in enumerate(rows):
        # Only the exact-equality subset. An equal meaning in a different location
        # needs adjudication because the published binding has already been redacted.
        if row["change"] == "not_established" and row.get("before") and row["before"] == row.get("after"):
            observations.append(("candidate_noise", f"rows[{i}]", False))
    return observations


def _invariants(answer):
    rows = answer["rows"]
    if answer["summary"]["counts"]["total"] != len(rows):
        yield "inconsistent_total", "summary.counts.total vs len(rows)", True
    if answer["comparison_status"] == "compared" and any(
        r["change"] == "not_established" or r.get("caveats") for r in rows
    ):
        yield "false_complete", "comparison_status vs rows", True


def detect(attempts, review):
    """A replay pair separates repeated violations from infrastructure failures."""
    if len(attempts) != 2:
        return []
    first, second = attempts
    if first["status"] != second["status"]:
        return [("unstable_run", "status", False)]
    if first["status"] in {"crash", "invalid_output"}:
        if first["reason"] == second["reason"]:
            return [(first["status"], first["reason"], True)]
        return [("unstable_run", "failure reason", False)]
    if first["status"] != "ok":
        return []
    for key in ("answer_id", "presentation_id"):
        if first[key] != second[key]:
            return [("nondeterministic", key, True)]
    answer = json.loads(first["stdout"])
    return [*_invariants(answer), *_semantic(answer, review)]


def occurrences(job, evidence):
    """One occurrence per rule, minimal source trigger, pinned revision and build."""
    review = job["review"]
    findings = {}
    for kind, location, mechanical in detect(job["attempts"], review):
        trigger = [kind, review["framework"], review["trigger"]]
        if kind in {"crash", "invalid_output", "nondeterministic"}:
            trigger.append(location)
        problem = digest(trigger)
        key = digest([job["case_id"], job["build_id"], DETECTOR, problem])
        finding = findings.setdefault(key, {
            "problem": problem, "occurrence": key, "case_id": job["case_id"],
            "build_id": job["build_id"], "detector": DETECTOR, "kind": kind,
            "mechanical": mechanical, "locations": [], "related": RELATED.get(kind, []),
            "evidence_sha256": evidence,
        })
        finding["locations"].append(location)
    return list(findings.values())


def _check_issue(issue):
    if set(issue) != {"number", "state", "problem", "occurrences"}:
        raise ValueError("unknown issue fields")
    if type(issue["number"]) is not int or issue["number"] < 1 or issue["state"] not in ("open", "closed"):
        raise ValueError("invalid issue identity")
    markers = issue["occurrences"]
    if not isinstance(markers, list) or not all(isinstance(x, str) and HEX.fullmatch(x) for x in markers):
        raise ValueError("invalid occurrence markers")


def issue_index(snapshot):
    """An explicit, complete local snapshot of open AND closed issues is required."""
    if snapshot is None:
        return None
    if not isinstance(snapshot, dict) or snapshot.get("repository") != TARGET:
        raise ValueError("unsupported issue target")
    if set(snapshot) != {"repository", "complete", "issues"}:
        raise ValueError("unsupported issue target or fields")
    if not isinstance(snapshot["issues"], list):
        raise ValueError("missing issue list")
    index = {}
    seen = set()
    for issue in snapshot["issues"]:
        _check_issue(issue)
        if not HEX.fullmatch(issue["problem"]) or issue["problem"] in index:
            raise ValueError("ambiguous problem mapping")
        if seen.intersection(issue["occurrences"]):
            raise ValueError("an occurrence cannot identify multiple problems")
        seen.update(issue["occurrences"])
        index[issue["problem"]] = issue
    return index if snapshot["complete"] is True else None


def plan(finding, index):
    """Plan only. A server-side marker recovered after interruption beats local state."""
    record = {
        **finding, "repository": TARGET, "publish": False,
        "marker": f"<!-- shipgate-oss:{finding['problem']}:{finding['occurrence']} -->",
    }
    if not finding["mechanical"]:
        return {**record, "action": "needs_adjudication"}
    if index is None:
        return {**record, "action": "needs_issue_search"}
    issue = index.get(finding["problem"])
    if not issue:
        return {**record, "action": "would_create"}
    if finding["occurrence"] in issue["occurrences"]:
        action = "duplicate"
    else:
        action = "would_update" if issue["state"] == "open" else "recurrence_review"
    return {**record, "action": action, "issue": issue["number"]}
