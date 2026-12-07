import json

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from test_approval import policy

from shipgate_owner_approval.github import GitHub
from shipgate_owner_approval.mcp import Adapter
from shipgate_owner_approval.models import Refused, Scope, Settled


@pytest.fixture
def github():
    p = policy()
    head, base = "a" * 40, "c" * 40
    repo = {"id": 10, "private": False}
    responses = {
        "/repos/example/project/collaborators/owner/permission": {"permission": "admin", "user": {"id": 20, "type": "User"}},
        "/repos/example/project/pulls/123": {"state": "open", "draft": False, "mergeable": True,
                                          "base": {"ref": "main", "sha": base, "repo": repo},
                                          "head": {"sha": head, "repo": repo},
                                          "user": {"id": 20}, "changed_files": 1,
                                          "title": "Fix the thing"},
        f"/repos/example/project/compare/{base}...{head}": {"status": "ahead", "behind_by": 0},
        "/repos/example/project/git/ref/heads/main": {"ref": "refs/heads/main", "object": {"sha": base}},
        "/repos/example/project/rules/branches/main": [
            {"type": "pull_request", "parameters": {}, "ruleset_id": 1, "ruleset_source_type": "Repository"},
            {"type": "required_status_checks", "ruleset_id": 1, "ruleset_source_type": "Repository", "parameters": {
                "strict_required_status_checks_policy": True,
                "required_status_checks": [{"context": "test", "integration_id": 30}]}}],
        "/repos/example/project/rulesets/1": {"enforcement": "active", "current_user_can_bypass": "never"},
        f"/repos/example/project/commits/{head}/check-runs": {"check_runs": [
            {"name": "test", "app": {"id": 30}, "head_sha": head,
             "status": "completed", "conclusion": "success"}]},
        "/repos/example/project/pulls/123/files": [{"filename": "README.md"}],
        f"/repos/example/project/git/commits/{head}": {"tree": {"sha": "b" * 40}},
    }
    requests = []
    def handler(request):
        requests.append(request)
        assert request.url.host == "api.github.com"
        if request.headers["Accept"] == "application/vnd.github.diff":
            return httpx.Response(200, text="diff content")
        result = responses[request.url.path]
        return result if isinstance(result, httpx.Response) else httpx.Response(200, json=result)
    pem = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    gh = GitHub(p, 1, 2, pem, client=httpx.Client(transport=httpx.MockTransport(handler)))
    gh.access_token = lambda: "test-only-token"
    return gh, responses, requests


def test_complete_observation(github):
    gh, _, requests = github
    observed = gh.observe(123)
    assert observed["head_tree"] == "b" * 40
    assert observed["author_id"] == gh.policy.owner_id
    assert all(r.method == "GET" for r in requests)


@pytest.mark.parametrize("case", ["fork", "private", "draft", "stale", "rule", "issuer", "check", "missing", "service", "bypass"])
def test_github_preconditions_fail_closed(github, case):
    gh, data, _ = github
    pr = data["/repos/example/project/pulls/123"]
    if case == "fork":
        pr["head"]["repo"] = {"id": 999, "private": False}
    elif case == "private":
        pr["base"]["repo"]["private"] = True
    elif case == "draft":
        pr["draft"] = True
    elif case == "stale":
        data[f"/repos/example/project/compare/{'c'*40}...{'a'*40}"]["behind_by"] = 1
    elif case == "rule":
        data["/repos/example/project/rules/branches/main"][1]["parameters"]["strict_required_status_checks_policy"] = False
    elif case in {"issuer", "check"}:
        run = data[f"/repos/example/project/commits/{'a'*40}/check-runs"]["check_runs"][0]
        if case == "issuer":
            run["app"]["id"] = 99
        else:
            run["conclusion"] = "skipped"
    elif case == "missing":
        pr["changed_files"] = 2
    elif case == "bypass":
        data["/repos/example/project/rulesets/1"]["bypass_actors"] = [{"actor_type": "Integration", "actor_id": 1}]
    else:
        data["/repos/example/project/pulls/123/files"][0]["filename"] = "integrations/owner-approval/pyproject.toml"
    with pytest.raises(Refused):
        gh.observe(123)


def test_redirect_is_not_followed(github):
    gh, data, requests = github
    data["/repos/example/project/collaborators/owner/permission"] = httpx.Response(
        302, headers={"Location": "https://evil.example.com"})
    with pytest.raises(Refused, match="302"):
        gh.owner()
    assert len(requests) == 1


def test_bot_cannot_be_registered_as_human_owner(github):
    gh, data, _ = github
    data["/repos/example/project/collaborators/owner/permission"]["user"]["type"] = "Bot"
    with pytest.raises(Refused, match="owner_no_longer_eligible"):
        gh.owner()


@pytest.mark.parametrize("issuer", [None, 99])
def test_rules_must_enforce_the_expected_check_issuer(github, issuer):
    gh, data, _ = github
    checks = data["/repos/example/project/rules/branches/main"][1]["parameters"]["required_status_checks"]
    checks[0]["integration_id"] = issuer
    with pytest.raises(Refused, match="check_issuer_mismatch"):
        gh.observe(123)


def scope():
    return Scope(repository="example/project", repository_id=10, pr=123, author_id=20,
                 head_sha="a"*40, head_tree="b"*40, base_sha="c"*40,
                 policy_id="d"*64, engine_id="e"*64, evidence_id="f"*64,
                 rules_id="1"*64, diff_sha256="2"*64, commit_title="Fix the thing (#123)",
                 commit_message="Approved text", review_items=())


def test_merge_adapter_pins_head_and_squash_then_validates_result(github):
    gh, data, requests = github
    data["/repos/example/project/pulls/123/merge"] = {"merged": True, "sha": "d"*40}
    assert gh.merge(scope(), "test-only-token")["merged"] is True
    mutation = requests[-1]
    assert mutation.headers["Authorization"] == "Bearer test-only-token"
    assert mutation.method == "PUT"
    assert json.loads(mutation.content) == {
        "sha": "a"*40, "merge_method": "squash", "commit_title": "Fix the thing (#123)",
        "commit_message": "Approved text"}
    pr = data["/repos/example/project/pulls/123"]
    pr.update(merged=True, merge_commit_sha="d"*40, merged_by={"id": 55})
    data[f"/repos/example/project/git/commits/{'d'*40}"] = {
        "tree": {"sha": "b"*40}, "parents": [{"sha": "c"*40}],
        "message": "Fix the thing (#123)\n\nApproved text"}
    data[f"/repos/example/project/compare/{'c'*40}...{'c'*40}"] = {"status": "identical", "behind_by": 0}
    result = gh.result(scope())
    assert result == {"merge_sha": "d"*40, "tree_sha": "b"*40, "pr": 123, "merged_by": 55}
    assert sum(r.method == "PUT" for r in requests) == 1


@pytest.mark.parametrize("changed", ["head", "tree", "base_ref", "parents", "ancestry", "title", "body"])
def test_result_refuses_a_different_merge(github, changed):
    gh, data, _ = github
    pr = data["/repos/example/project/pulls/123"]
    pr.update(merged=True, merge_commit_sha="d"*40)
    commit = {"tree": {"sha": "b"*40}, "parents": [{"sha": "c"*40}],
              "message": "Fix the thing (#123)\n\nApproved text"}
    data[f"/repos/example/project/git/commits/{'d'*40}"] = commit
    data[f"/repos/example/project/compare/{'c'*40}...{'c'*40}"] = {"status": "identical", "behind_by": 0}
    if changed == "head":
        pr["head"]["sha"] = "e"*40
    elif changed == "tree":
        commit["tree"]["sha"] = "e"*40
    elif changed == "base_ref":
        pr["base"]["ref"] = "other"
    elif changed == "parents":
        commit["parents"].append({"sha": "e"*40})
    elif changed == "title":
        commit["message"] = "Fix the thing [skip ci] (#123)\n\nApproved text"
    elif changed == "body":
        commit["message"] += "\n\nskip-checks: true"
    else:
        data[f"/repos/example/project/compare/{'c'*40}...{'a'*40}"]["behind_by"] = 1
    # A successful read of a different merge is final, never a retryable refusal.
    with pytest.raises(Settled):
        gh.result(scope())


@pytest.mark.parametrize("case", ["open", "closed", "pushed"])
def test_result_separates_undecided_from_settled_without_merge(github, case):
    gh, data, _ = github
    pr = data["/repos/example/project/pulls/123"]
    if case == "open":
        assert gh.result(scope()) is None
        return
    if case == "closed":
        pr["state"] = "closed"
    else:
        pr["head"]["sha"] = "e" * 40
    with pytest.raises(Settled, match="without_merge"):
        gh.result(scope())


def test_unreadable_result_is_not_a_settled_outcome(github):
    gh, data, _ = github
    data["/repos/example/project/pulls/123"] = httpx.Response(502)
    with pytest.raises(Refused) as refused:
        gh.result(scope())
    assert not isinstance(refused.value, Settled)


@pytest.mark.parametrize("configuration", [
    {"enforcement": "active"},
    {"enforcement": "active", "current_user_can_bypass": "always"},
    {"enforcement": "active", "current_user_can_bypass": "pull_requests_only"},
    {"enforcement": "active", "current_user_can_bypass": "exempt"},
    {"enforcement": "active", "current_user_can_bypass": "never", "bypass_actors": None},
    {"enforcement": "active", "current_user_can_bypass": "never",
     "bypass_actors": [{"actor_type": "RepositoryRole", "actor_id": 5}]},
    {"enforcement": "active", "current_user_can_bypass": "never",
     "bypass_actors": [{"actor_type": "OrganizationAdmin", "actor_id": 1}]},
    {"enforcement": "active", "current_user_can_bypass": "never",
     "bypass_actors": [{"actor_type": "User", "actor_id": 20}]},
    {"enforcement": "active", "current_user_can_bypass": "never",
     "bypass_actors": [{"actor_type": "Integration", "actor_id": 1}]},
])
def test_ruleset_must_report_no_bypass(github, configuration):
    gh, data, _ = github
    data["/repos/example/project/rulesets/1"] = configuration
    with pytest.raises(Refused):
        gh.observe(123)


def test_ruleset_with_a_visible_empty_bypass_list_is_accepted(github):
    gh, data, _ = github
    data["/repos/example/project/rulesets/1"]["bypass_actors"] = []
    assert gh.observe(123)["title"] == "Fix the thing"


@pytest.mark.parametrize("title", [None, "", "   ", " padded", "x" * 257, "two\nlines", 7])
def test_unsupported_pr_title_is_refused(github, title):
    gh, data, _ = github
    data["/repos/example/project/pulls/123"]["title"] = title
    with pytest.raises(Refused, match="pr_title_not_supported"):
        gh.observe(123)


@pytest.mark.parametrize("case", ["head_repo", "rule", "user", "check"])
def test_malformed_github_payload_is_a_refusal(github, case):
    gh, data, _ = github
    pr = data["/repos/example/project/pulls/123"]
    if case == "head_repo":
        pr["head"]["repo"] = None          # the head repository was deleted
    elif case == "rule":
        del data["/repos/example/project/rules/branches/main"][1]["parameters"]
    elif case == "user":
        pr["user"] = None
    else:
        del data[f"/repos/example/project/commits/{'a'*40}/check-runs"]["check_runs"][0]["app"]
    with pytest.raises(Refused, match="github_payload_invalid"):
        gh.observe(123)


def test_token_failure_surfaces_before_any_merge_request(github):
    gh, data, requests = github
    del gh.access_token
    data["/app/installations/2/access_tokens"] = httpx.Response(500)
    with pytest.raises(Refused, match="github_request_refused_500"):
        gh.ready(scope())
    assert not any(r.method == "PUT" for r in requests)


def test_merge_never_mints_a_token(github):
    gh, data, requests = github
    del gh.access_token
    data["/app/installations/2/access_tokens"] = httpx.Response(500)
    data["/repos/example/project/pulls/123/merge"] = {"merged": True}
    assert gh.merge(scope(), "held-token")["merged"] is True
    assert [r.method for r in requests] == ["PUT"]


@pytest.mark.parametrize("change", [None, "base_ref", "base_sha", "head", "title", "closed"])
def test_last_read_before_dispatch_refuses_an_edited_pr(github, change):
    gh, data, _ = github
    pr = data["/repos/example/project/pulls/123"]
    if change == "base_ref":
        pr["base"]["ref"] = "release"
    elif change == "base_sha":
        data["/repos/example/project/git/ref/heads/main"]["object"]["sha"] = "e" * 40
    elif change == "head":
        pr["head"]["sha"] = "e" * 40
    elif change == "title":
        pr["title"] = "Fix the thing [skip ci]"
    elif change == "closed":
        pr["state"] = "closed"
    if change is None:
        assert gh.ready(scope()) == "test-only-token"
        return
    with pytest.raises(Refused, match="pr_changed_before_dispatch"):
        gh.ready(scope())


def test_inherited_ruleset_is_read_through_the_repository(github):
    gh, data, requests = github
    for rule in data["/repos/example/project/rules/branches/main"]:
        rule["ruleset_source_type"] = "Organization"
    gh.observe(123)
    assert not any(r.url.path.startswith("/orgs/") for r in requests)
    data["/repos/example/project/rules/branches/main"][0]["ruleset_source_type"] = "Enterprise"
    with pytest.raises(Refused, match="ruleset_source_unsupported"):
        gh.observe(123)


def test_branch_rules_are_read_completely(github):
    gh, data, _ = github
    path = "/repos/example/project/rules/branches/main"
    data[path] = data[path] * 50          # one full page, and every page repeats it
    with pytest.raises(Refused, match="list_incomplete"):
        gh.observe(123)


@pytest.mark.parametrize("case", ["owner", "result", "ready"])
def test_malformed_payload_is_never_a_settled_outcome(github, case):
    gh, data, _ = github
    if case == "owner":
        data["/repos/example/project/collaborators/owner/permission"] = ["unexpected"]
        call = gh.owner
    else:
        data["/repos/example/project/pulls/123"] = {"merged": False}      # no state, no head
        call = (lambda: gh.result(scope())) if case == "result" else (lambda: gh.ready(scope()))
    with pytest.raises(Refused, match="github_payload_invalid") as refused:
        call()
    assert not isinstance(refused.value, Settled)


def test_installation_token_is_repository_and_permission_scoped(github):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    from shipgate_owner_approval.service import decode

    gh, data, requests = github
    data["/app/installations/2/access_tokens"] = {"token": "test-only-installation-token"}
    token = GitHub.access_token(gh)
    assert token == "test-only-installation-token"
    request = requests[-1]
    assert request.method == "POST"
    assert json.loads(request.content) == {
        "repository_ids": [10], "permissions": {"contents": "write", "pull_requests": "read",
                                                "checks": "read", "administration": "read"}}
    header, payload, signature = request.headers["Authorization"].removeprefix("Bearer ").split(".")
    gh.key.public_key().verify(decode(signature), (header + "." + payload).encode(),
                               padding.PKCS1v15(), hashes.SHA256())
    claims = json.loads(decode(payload))
    assert claims["iss"] == "1" and claims["exp"] - claims["iat"] == 330
    assert GitHub.access_token(gh) == token
    assert len(requests) == 1


def test_check_pagination_does_not_accept_partial_green_list(github):
    gh, data, _ = github
    path = f"/repos/example/project/commits/{'a'*40}/check-runs"
    data[path]["check_runs"] *= 100
    with pytest.raises(Refused, match="list_incomplete"):
        gh.observe(123)


def test_mcp_adapter_has_no_approval_tool():
    seen = []
    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"state": "pending"})
    adapter = Adapter("https://approve.example.com", "agent-token",
                      httpx.Client(transport=httpx.MockTransport(handler)))
    names = {t["name"] for t in adapter.dispatch({"method": "tools/list"})["tools"]}
    assert names == {"review_prepare", "review_status", "merge_execute", "merge_result"}
    with pytest.raises(ValueError):
        adapter.dispatch({"method": "tools/call", "params": {"name": "review_approve", "arguments": {"request_id": "a"*64}}})
    adapter.dispatch({"method": "tools/call", "params": {"name": "review_prepare", "arguments": {"pr": 123}}})
    assert seen[0].url.path == "/agent/requests"
    assert json.loads(seen[0].content) == {"pr": 123}
    with pytest.raises(ValueError):
        adapter.dispatch({"method": "tools/call", "params": {"name": "merge_execute", "arguments": {"request_id": "../../human/decision"}}})


def test_base_is_the_branch_tip_not_the_pull_requests_recorded_base(github):
    gh, data, _ = github
    pr = data["/repos/example/project/pulls/123"]
    # GitHub leaves a PR's base.sha where it was when main moves on.
    pr["base"]["sha"] = "9" * 40
    assert gh.observe(123)["base_sha"] == "c" * 40
    assert gh.ready(scope()) == "test-only-token"
    moved = "e" * 40
    data["/repos/example/project/git/ref/heads/main"]["object"]["sha"] = moved
    data[f"/repos/example/project/compare/{moved}...{'a'*40}"] = {"status": "diverged", "behind_by": 1}
    with pytest.raises(Refused, match="update_branch_before_approval"):
        gh.observe(123)
    with pytest.raises(Refused, match="pr_changed_before_dispatch"):
        gh.ready(scope())


def test_branch_moving_during_observation_is_refused(github):
    gh, data, requests = github
    tips = iter(["c" * 40, "e" * 40])
    path = "/repos/example/project/git/ref/heads/main"
    class Moving(dict):
        def __getitem__(self, key):
            return {"sha": next(tips)} if key == "object" else super().__getitem__(key)
    real = gh.api
    def api(path_, *args, **kwargs):
        return Moving() if path_ == path else real(path_, *args, **kwargs)
    gh.api = api
    with pytest.raises(Refused, match="pr_changed_during_observation"):
        gh.observe(123)


@pytest.mark.parametrize("case", ["queue", "no_squash", "squash_listed"])
def test_merge_route_must_be_a_synchronous_squash(github, case):
    gh, data, _ = github
    rules = data["/repos/example/project/rules/branches/main"]
    if case == "queue":
        rules.append({"type": "merge_queue", "parameters": {}, "ruleset_id": 1,
                      "ruleset_source_type": "Repository"})
    else:
        rules[0]["parameters"]["allowed_merge_methods"] = (
            ["rebase"] if case == "no_squash" else ["squash", "rebase"])
    if case == "squash_listed":
        assert gh.observe(123)["rules_id"]
        return
    with pytest.raises(Refused, match="merge_queue_not_supported|squash_merge_not_allowed"):
        gh.observe(123)


def test_rule_on_a_later_page_is_honoured(github):
    gh, data, _ = github
    path = "/repos/example/project/rules/branches/main"
    first = data[path]
    filler = {"type": "deletion", "parameters": None, "ruleset_id": 1, "ruleset_source_type": "Repository"}
    pages = {"1": first + [filler] * (100 - len(first)),
             "2": [{"type": "merge_queue", "parameters": {}, "ruleset_id": 1,
                    "ruleset_source_type": "Repository"}]}
    real = gh.api
    def api(path_, *args, **kwargs):
        if path_.startswith(path + "?"):
            return pages[path_.rsplit("page=", 1)[1]]
        return real(path_, *args, **kwargs)
    gh.api = api
    with pytest.raises(Refused, match="merge_queue_not_supported"):
        gh.observe(123)
