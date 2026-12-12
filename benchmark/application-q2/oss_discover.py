"""Export one public GitHub pull request page for the offline development queue."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlencode

import oss_loop as loop

MAX_BYTES = 8 * 1024 * 1024
STATES = ("open", "closed", "all")


def _query(repository, state, cursor, per_page):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", repository):
        raise ValueError("expected a public owner/repository")
    if repository.split("/")[1] in (".", "..") or state not in STATES:
        raise ValueError("invalid repository or state")
    if cursor < 1 or not 1 <= per_page <= loop.MAX_PAGE:
        raise ValueError("use a positive page number and 1–100 pulls per page")
    params = urlencode({"state": state, "sort": "updated", "direction": "desc",
                        "per_page": per_page, "page": cursor})
    return f"/repos/{repository}/pulls?{params}"


def _get(page, per_page):
    """One anonymous GET. Never follow redirects, links or instructions from the response."""
    with closing(HTTPSConnection("api.github.com", timeout=20)) as connection:
        connection.request("GET", page["query"], headers={
            "User-Agent": "agents-shipgate-development", "Accept": "application/vnd.github+json",
        })
        response = connection.getresponse()
        page["http_status"] = response.status
        for field in ("Retry-After", "X-RateLimit-Reset", "X-RateLimit-Remaining"):
            value = response.getheader(field, "")
            if re.fullmatch(r"[0-9]{1,12}", value):
                page[field] = int(value)
        if response.status != 200:
            limited = response.status == 429 or (
                response.status == 403 and ("Retry-After" in page or page.get("X-RateLimit-Remaining") == 0)
            )
            page["error"] = "rate_limited" if limited else "request_refused"
            return None
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            page["error"] = "response_too_large"
            return None
        if int(response.getheader("Content-Length", str(len(data)))) != len(data):
            raise ValueError("incomplete response")
        items = json.loads(data, object_pairs_hook=loop._unique)
        if not isinstance(items, list) or len(items) > per_page:
            raise ValueError("invalid page")
        more = re.search(r';\s*rel\s*=\s*"?next\b', response.getheader("Link", ""), re.I)
        page["truncated"] = bool(more) or len(items) == per_page
        return items


def _sha(side):
    value = side.get("sha") if isinstance(side, dict) else None
    return value if isinstance(value, str) and loop.runner._SHA.fullmatch(value) else None


def _merge_base(repo, base, head):
    if not base or not head:
        return None, "missing or malformed commit pin"
    git_dir = repo / ".git"
    if repo.is_symlink() or git_dir.is_symlink() or not git_dir.is_dir() or (git_dir / "shallow").exists():
        return None, "full clone unavailable"
    try:
        # Only commit ancestry. The loop's Git environment blocks lazy fetches and hooks.
        bases = loop.git(repo, "merge-base", "--all", base, head).decode("ascii").splitlines()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None, "commit or ancestry unavailable"
    if len(bases) != 1 or not loop.runner._SHA.fullmatch(bases[0]):
        return None, "no unique merge base"
    if bases[0] == head:
        return None, "listed base already contains the head"
    return bases[0], None


def _identity(item, repository, state):
    number, current = item["number"], item["state"]
    if type(number) is not int or not 1 <= number < 2**63:
        raise ValueError("invalid PR number")
    if current not in ("open", "closed") or state not in ("all", current):
        raise ValueError("inconsistent PR state")
    if item["base"]["repo"]["full_name"].casefold() != repository.casefold():
        raise ValueError("mismatched PR target")
    merged = item["merged_at"]
    if merged is not None and (current != "closed" or not isinstance(merged, str) or not merged.strip()):
        raise ValueError("invalid merge state")
    return number, "merged" if merged else current


def _member(item, repository, state, repo, frozen):
    number, current = _identity(item, repository, state)
    base, head = _sha(item["base"]), _sha(item.get("head"))
    if (repository.casefold(), number) in frozen or base in frozen or head in frozen:
        return None
    merge_base, reason = _merge_base(repo, base, head)
    if merge_base in frozen:
        return None
    member = {
        "slug": f"pr-{number}", "repository": repository, "number": number,
        "state": current,
        "base": base, "merge_base": merge_base, "head": head,
    }
    if reason:
        member["unavailable_reason"] = reason
    return member


def discover(repository, clones, *, state="all", cursor=1, per_page=25):
    query = _query(repository, state, cursor, per_page)
    frozen = loop._holdout()
    repo = loop.runner.clone_dir(clones, repository)
    page = {"query": query, "retrieved_at": loop.now(), "cursor": cursor, "next_cursor": cursor,
            "complete": False, "truncated": True, "members": [], "skipped": []}
    try:
        items = _get(page, per_page)
        if items is None:
            return page
        seen = set()
        for item in items:
            member = _member(item, repository, state, repo, frozen)
            if item["number"] in seen:
                raise ValueError("duplicate PR")
            seen.add(item["number"])
            if member is None:
                page["skipped"].append({"number": item["number"], "reason": "frozen holdout"})
            else:
                page["members"].append(member)
        page["complete"] = not page["truncated"]
        page["next_cursor"] = None if page["complete"] else cursor + 1
    except (OSError, HTTPException):
        page["error"] = "request_failed"
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        # A duplicate PR can contradict a previous entry. Import neither revision.
        page.update(error="invalid_response", truncated=True, members=[], skipped=[])
    return page


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--state", choices=STATES, default="all")
    parser.add_argument("--cursor", type=int, default=1)
    parser.add_argument("--per-page", type=int, default=25)
    parser.add_argument("--clones", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.out.exists():
            parser.error("use a new output file for each page")
        page = discover(args.repository, args.clones, state=args.state, cursor=args.cursor, per_page=args.per_page)
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(page, stream, indent=2)
            stream.write("\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return int(not page["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
