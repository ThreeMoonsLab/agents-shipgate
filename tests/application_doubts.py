"""What an application row says it does not know, under #1147's D1.

A row with a doubt is either withheld (``change: not_established``, its
reasons in ``uncertainty``) or, when every reason is a whole-program doubt
(constructor identity, caller census, import search), stated with those
reasons as ``caveats``. Either way the doubt is on the row. Tests that pin a
reader's refusal ask this, not for one of the two forms.
"""

from __future__ import annotations


def doubted(row: dict) -> bool:
    """The row carries its doubt: withheld, or stated with caveats."""

    return row["change"] == "not_established" or bool(row.get("caveats"))


def doubts(row: dict) -> list[str]:
    """Every reason on the row, whether it withholds the row or is a caveat."""

    return [reason for items in row["uncertainty"].values() for reason in items] + [
        caveat["reason"] for caveat in row.get("caveats") or []
    ]


def doubts_by_side(row: dict) -> dict[str, list[str]]:
    """``uncertainty``'s shape, whether the reasons withhold the row or are caveats."""

    sides: dict[str, list[str]] = {side: list(items) for side, items in row["uncertainty"].items()}
    for caveat in row.get("caveats") or []:
        sides.setdefault(caveat["side"], []).append(caveat["reason"])
    return sides


def doubted_rows(result: dict) -> list[tuple[str, str]]:
    """``(agent, tool)`` of every row; each must carry its doubt."""

    undoubted = [(row["agent"], row["tool"], row["change"]) for row in result["rows"] if not doubted(row)]
    assert not undoubted, undoubted
    return [(row["agent"], row["tool"]) for row in result["rows"]]


def candidate(row: dict) -> str | None:
    """The change a doubted row names: its candidate if withheld, its change if stated."""

    return row["candidate_change"] if row["change"] == "not_established" else row["change"]
