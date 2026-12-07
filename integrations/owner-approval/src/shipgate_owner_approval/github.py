"""GitHub App adapter. Fixed API host, bounded reads, no redirect or mutation retries."""

from __future__ import annotations

import base64
import functools
import re
import time
from collections.abc import Callable

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from .models import Policy, Refused, Scope, Settled, canonical, digest


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def shaped(method):
    """Refuse a response whose shape differs from the documented one."""
    @functools.wraps(method)
    def call(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except (AttributeError, IndexError, KeyError, TypeError):
            raise Refused("github_payload_invalid") from None
    return call


class GitHub:
    def __init__(self, policy: Policy, app_id: int, installation_id: int, private_key: bytes,
                 client: httpx.Client | None = None, clock: Callable = time.time):
        self.policy, self.app_id, self.installation_id = policy, app_id, installation_id
        self.key = serialization.load_pem_private_key(private_key, password=None)
        self.clock = clock
        self.client = client or httpx.Client(timeout=30, follow_redirects=False, trust_env=False)
        self.token = ""
        self.token_until = 0

    def _request(self, method: str, path: str, token: str, body=None, diff=False):
        if (not path.startswith("/") or "#" in path or "\\" in path
                or any(p in {".", ".."} for p in path.split("?", 1)[0].split("/"))):
            raise Refused("invalid_github_path")
        headers = {"Authorization": "Bearer " + token,
                   "Accept": "application/vnd.github.diff" if diff else "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28"}
        try:
            with self.client.stream(method, "https://api.github.com" + path,
                                    headers=headers, json=body) as response:
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 8 * 1024 * 1024:
                        raise Refused("github_response_too_large")
                if response.status_code not in {200, 201}:
                    raise Refused("github_request_refused_" + str(response.status_code))
                if diff:
                    return data.decode("utf-8", errors="strict")
                import json
                return json.loads(data)
        except (httpx.HTTPError, UnicodeError, ValueError) as exc:
            if isinstance(exc, Refused):
                raise
            raise Refused("github_transport_or_payload_error") from None

    def access_token(self):
        now = int(self.clock())
        if self.token and now < self.token_until:
            return self.token
        head = b64(canonical({"alg": "RS256", "typ": "JWT"}))
        claims = b64(canonical({"iat": now - 30, "exp": now + 300, "iss": str(self.app_id)}))
        unsigned = (head + "." + claims).encode()
        signed = unsigned.decode() + "." + b64(self.key.sign(unsigned, padding.PKCS1v15(), hashes.SHA256()))
        data = self._request("POST", f"/app/installations/{self.installation_id}/access_tokens",
                             signed, {"repository_ids": [self.policy.repository_id],
                                      "permissions": {"contents": "write", "pull_requests": "read",
                                                      "checks": "read", "administration": "read"}})
        self.token, self.token_until = data["token"], now + 3000
        return self.token

    @shaped
    def ready(self, scope: Scope) -> str:
        """Return the token for one merge call, after a last read of the PR.

        Everything here happens before the dispatch is reserved, so a failure is
        never recorded as an uncertain remote outcome. The merge call pins the
        head only. Reading the base branch and title this late leaves a PR edit
        the time of one request, and the readback refuses what slips through.
        """
        token = self.access_token()
        pr = self._request("GET", self.root + f"/pulls/{scope.pr}", token)
        tip = self._request("GET", self.root + "/git/ref/heads/" + scope.base_ref, token)
        if (pr["state"] != "open" or pr["base"]["ref"] != scope.base_ref
                or tip["object"]["sha"] != scope.base_sha or pr["head"]["sha"] != scope.head_sha
                or f"{pr['title']} (#{scope.pr})" != scope.commit_title):
            raise Refused("pr_changed_before_dispatch")
        return token

    def api(self, path, method="GET", body=None, diff=False):
        return self._request(method, path, self.access_token(), body, diff)

    @property
    def root(self):
        return "/repos/" + self.policy.repository

    @shaped
    def owner(self):
        data = self.api(self.root + f"/collaborators/{self.policy.owner_login}/permission")
        user = data.get("user") or {}
        if (data.get("permission") != "admin" or user.get("id") != self.policy.owner_id
                or user.get("type") != "User"):
            raise Refused("owner_no_longer_eligible")

    def _pages(self, path, field=None, maximum=30):
        result = []
        for page in range(1, maximum + 1):
            separator = "&" if "?" in path else "?"
            data = self.api(path + f"{separator}per_page=100&page={page}")
            rows = data[field] if field else data
            if not isinstance(rows, list):
                raise Refused("github_list_invalid")
            result.extend(rows)
            if len(rows) < 100:
                return result
        raise Refused("github_list_incomplete")

    def _ruleset_configurations(self, rules):
        rule_sets = {}
        for rule in rules:
            identifier = rule.get("ruleset_id")
            if type(identifier) is not int or identifier <= 0:
                raise Refused("ruleset_identity_missing")
            if identifier in rule_sets:
                continue
            # The repository endpoint also serves a ruleset inherited from the
            # organization, and answers the bypass question for this repository.
            # The organization endpoint needs a permission this App does not hold.
            if rule.get("ruleset_source_type") not in {"Repository", "Organization"}:
                raise Refused("ruleset_source_unsupported")
            configuration = self.api(self.root + f"/rulesets/{identifier}")
            if configuration.get("enforcement") != "active":
                raise Refused("ruleset_not_active")
            self._no_bypass(configuration)
            rule_sets[identifier] = configuration
        return rule_sets

    def _no_bypass(self, configuration):
        # GitHub answers this for the token that asks, here the merge App itself.
        # A missing answer is not an answer of "never".
        if configuration.get("current_user_can_bypass") != "never":
            raise Refused("merge_app_must_not_bypass_rules")
        # GitHub returns the actor list only to a caller that can write the
        # ruleset, so its absence proves nothing and the check above carries the
        # App's own case. When the list is returned, V1 supports no bypass actor.
        actors = configuration.get("bypass_actors", [])
        if not isinstance(actors, list):
            raise Refused("github_payload_invalid")
        if any(actor.get("actor_type") == "Integration" and actor.get("actor_id") == self.app_id
               for actor in actors):
            raise Refused("merge_app_must_not_bypass_rules")
        if actors:
            raise Refused("ruleset_bypass_actors_not_supported")

    def _check_policy(self, rules):
        required = [r["parameters"] for r in rules if r["type"] == "required_status_checks"]
        if (not any(r.get("strict_required_status_checks_policy") is True for r in required)
                or not any(r["type"] == "pull_request" for r in rules)):
            raise Refused("strict_pr_rules_required")
        # A queue merges later and writes its own commit, which the synchronous
        # call and its readback do not cover.
        if any(r["type"] == "merge_queue" for r in rules):
            raise Refused("merge_queue_not_supported")
        for r in rules:
            allowed = (r.get("parameters") or {}).get("allowed_merge_methods")
            if r["type"] == "pull_request" and allowed is not None and "squash" not in allowed:
                raise Refused("squash_merge_not_allowed")
        configured = {r.name: r.app_id for r in self.policy.required_checks}
        live_checks = [c for r in required for c in r["required_status_checks"]]
        if not live_checks or {c["context"] for c in live_checks} != set(configured):
            raise Refused("unconfigured_required_check")
        for c in live_checks:
            if c.get("integration_id") != configured[c["context"]]:
                raise Refused("check_issuer_mismatch")
        return configured

    def _checks(self, head, configured):
        runs = self._pages(self.root + f"/commits/{head}/check-runs?filter=latest", "check_runs")
        for name, app_id in configured.items():
            matching = [r for r in runs if r["name"] == name and r["app"]["id"] == app_id]
            if (not matching or any(r.get("head_sha") != head or r.get("status") != "completed"
                                   or r.get("conclusion") != "success" for r in matching)):
                raise Refused("required_check_not_successful")

    def _rules_and_checks(self, head):
        rules = self._pages(self.root + "/rules/branches/" + self.policy.base_ref)
        rule_sets = self._ruleset_configurations(rules)
        self._checks(head, self._check_policy(rules))
        return digest({"rules": rules, "configurations": rule_sets})

    def _tip(self) -> str:
        return self.api(self.root + "/git/ref/heads/" + self.policy.base_ref)["object"]["sha"]

    @staticmethod
    def _title(info):
        title = info.get("title")
        # Git trims a commit's subject line, so only a trimmed title can be compared
        # with the merge commit afterwards.
        if (not isinstance(title, str) or not title or title != title.strip() or len(title) > 256
                or re.search(r"[\x00-\x1f\x7f]", title)):
            raise Refused("pr_title_not_supported")
        return title

    @shaped
    def observe(self, pr: int) -> dict:
        if type(pr) is not int or pr <= 0:
            raise Refused("invalid_pr")
        self.owner()
        info = self.api(self.root + f"/pulls/{pr}")
        if (info.get("state") != "open" or info.get("draft") is not False
                or info.get("mergeable") is not True
                or info["base"]["ref"] != self.policy.base_ref
                or info["base"]["repo"]["id"] != self.policy.repository_id
                or info["base"]["repo"].get("private") is not False
                or info["head"]["repo"]["id"] != self.policy.repository_id):
            raise Refused("pr_not_eligible")
        # A PR's own `base.sha` is the base as of its last update and stays there
        # when the branch moves. The branch itself is read.
        head, base, title = info["head"]["sha"], self._tip(), self._title(info)
        if not all(isinstance(s, str) and re.fullmatch(r"[0-9a-f]{40}", s) for s in (head, base)):
            raise Refused("github_commit_identity_invalid")
        compare = self.api(self.root + f"/compare/{base}...{head}")
        if compare.get("status") != "ahead" or compare.get("behind_by") != 0:
            raise Refused("update_branch_before_approval")
        rules_id = self._rules_and_checks(head)
        files = self._pages(self.root + f"/pulls/{pr}/files")
        if len(files) != info["changed_files"]:
            raise Refused("changed_files_incomplete")
        paths = [p for f in files for p in (f["filename"], f.get("previous_filename")) if p]
        # Updating this authorization runtime requires an external deployment review.
        if any(p.startswith("integrations/owner-approval/") for p in paths):
            raise Refused("authorization_service_change_requires_external_review")
        diff = self.api(self.root + f"/pulls/{pr}", diff=True)
        commit = self.api(self.root + f"/git/commits/{head}")
        after = self.api(self.root + f"/pulls/{pr}")
        if (after["head"]["sha"] != head or after["base"]["ref"] != self.policy.base_ref
                or after.get("title") != title or self._tip() != base):
            raise Refused("pr_changed_during_observation")
        return {"head_sha": head, "head_tree": commit["tree"]["sha"], "base_sha": base,
                "author_id": info["user"]["id"], "rules_id": rules_id,
                "title": title, "diff": diff}

    def merge(self, scope: Scope, token: str):
        # Synchronous API only. No stacked-PR expansion, force, admin bypass or auto-merge.
        # The commit text is sent explicitly, so GitHub never derives it from a
        # PR title or body edited after approval.
        # The token comes from `ready`, so this is the only request made here.
        return self._request("PUT", self.root + f"/pulls/{scope.pr}/merge", token,
                             {"sha": scope.head_sha, "merge_method": scope.merge_method,
                              "commit_title": scope.commit_title,
                              "commit_message": scope.commit_message})

    @staticmethod
    def _commit_text(scope: Scope) -> str:
        return (scope.commit_title + "\n\n" + scope.commit_message).rstrip()

    @shaped
    def result(self, scope: Scope) -> dict | None:
        """Return the approved merge, None while undecided, or raise Settled."""
        pr = self.api(self.root + f"/pulls/{scope.pr}")
        if pr.get("merged") is not True:
            # The merge call pins the approved head and needs an open PR.
            if pr["state"] != "open":
                raise Settled("pr_closed_without_merge")
            if pr["head"]["sha"] != scope.head_sha:
                raise Settled("pr_head_changed_without_merge")
            return None
        sha = pr["merge_commit_sha"]
        commit = self.api(self.root + f"/git/commits/{sha}")
        if (pr["head"]["sha"] != scope.head_sha or pr["base"]["ref"] != scope.base_ref
                or commit["tree"]["sha"] != scope.head_tree
                or commit["message"].rstrip() != self._commit_text(scope)):
            raise Settled("merged_result_differs_from_approved_tree")
        if len(commit["parents"]) != 1:
            raise Settled("unexpected_merge_method")
        parent = commit["parents"][0]["sha"]
        for base, head in ((scope.base_sha, parent), (parent, scope.head_sha)):
            comparison = self.api(self.root + f"/compare/{base}...{head}")
            if comparison["status"] not in {"ahead", "identical"} or comparison["behind_by"] != 0:
                raise Settled("merged_base_outside_approved_history")
        return {"merge_sha": sha, "tree_sha": commit["tree"]["sha"], "pr": scope.pr,
                "merged_by": (pr.get("merged_by") or {}).get("id")}
