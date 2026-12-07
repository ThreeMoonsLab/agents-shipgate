import json

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from test_approval import policy

from shipgate_owner_approval.github import GitHub
from shipgate_owner_approval.mcp import Adapter
from shipgate_owner_approval.models import Refused, Scope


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
                                          "user": {"id": 20}, "changed_files": 1},
        f"/repos/example/project/compare/{base}...{head}": {"status": "ahead", "behind_by": 0},
        "/repos/example/project/rules/branches/main": [
            {"type": "pull_request", "parameters": {}, "ruleset_id": 1, "ruleset_source_type": "Repository"},
            {"type": "required_status_checks", "ruleset_id": 1, "ruleset_source_type": "Repository", "parameters": {
                "strict_required_status_checks_policy": True,
                "required_status_checks": [{"context": "test", "integration_id": 30}]}}],
        "/repos/example/project/rulesets/1": {"enforcement": "active", "bypass_actors": []},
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
                 rules_id="1"*64, diff_sha256="2"*64, review_items=())


def test_merge_adapter_pins_head_and_squash_then_validates_result(github):
    gh, data, requests = github
    data["/repos/example/project/pulls/123/merge"] = {"merged": True, "sha": "d"*40}
    assert gh.merge(scope())["merged"] is True
    mutation = requests[-1]
    assert mutation.method == "PUT"
    assert json.loads(mutation.content) == {"sha": "a"*40, "merge_method": "squash"}
    pr = data["/repos/example/project/pulls/123"]
    pr.update(merged=True, merge_commit_sha="d"*40, merged_by={"id": 55})
    data[f"/repos/example/project/git/commits/{'d'*40}"] = {
        "tree": {"sha": "b"*40}, "parents": [{"sha": "c"*40}]}
    data[f"/repos/example/project/compare/{'c'*40}...{'c'*40}"] = {"status": "identical", "behind_by": 0}
    result = gh.result(scope())
    assert result == {"merge_sha": "d"*40, "tree_sha": "b"*40, "pr": 123, "merged_by": 55}
    assert sum(r.method == "PUT" for r in requests) == 1


@pytest.mark.parametrize("changed", ["head", "tree", "base_ref", "parents", "ancestry"])
def test_result_refuses_a_different_merge(github, changed):
    gh, data, _ = github
    pr = data["/repos/example/project/pulls/123"]
    pr.update(merged=True, merge_commit_sha="d"*40)
    commit = {"tree": {"sha": "b"*40}, "parents": [{"sha": "c"*40}]}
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
    else:
        data[f"/repos/example/project/compare/{'c'*40}...{'a'*40}"]["behind_by"] = 1
    with pytest.raises(Refused):
        gh.result(scope())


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
    assert names == {"review.prepare", "review.status", "merge.execute", "merge.result"}
    with pytest.raises(ValueError):
        adapter.dispatch({"method": "tools/call", "params": {"name": "review.approve", "arguments": {"request_id": "a"*64}}})
    adapter.dispatch({"method": "tools/call", "params": {"name": "review.prepare", "arguments": {"pr": 123}}})
    assert seen[0].url.path == "/agent/requests"
    assert json.loads(seen[0].content) == {"pr": 123}
    with pytest.raises(ValueError):
        adapter.dispatch({"method": "tools/call", "params": {"name": "merge.execute", "arguments": {"request_id": "../../human/decision"}}})
