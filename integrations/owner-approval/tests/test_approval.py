import copy
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from fastapi.testclient import TestClient

from shipgate_owner_approval.evidence import classify
from shipgate_owner_approval.models import Policy, Refused, canonical
from shipgate_owner_approval.service import Service, decode, encode
from shipgate_owner_approval.store import Store
from shipgate_owner_approval.web import create_app


def policy():
    return Policy(repository="example/project", repository_id=10, owner_id=20,
                  owner_login="owner", mode="owner_authorization", allow_author_owner=True,
                  required_checks=[{"name": "test", "app_id": 30}],
                  origin="https://approve.example.com", rp_id="approve.example.com",
                  engine_id="e" * 64)


def evidence():
    return {"identity": {"input_set": "fixed"},
            "report": {"release_decision": {
                "decision": "review_required", "blockers": [], "review_items": [{
                    "check_id": "SHIP-VERIFY-TRUST-ROOT-TOUCHED", "fingerprint": "finding",
                    "title": "Workflow changed", "severity": "medium", "baseline_status": None,
                    "blocks_release": False}],
                "evidence_coverage": {"source_warning_count": 0, "low_confidence_tool_count": 0,
                                      "policy_gap_count": 0, "evidence_gaps": [],
                                      "semantic_coverage": {"gap_count": 0, "total_actions": 0,
                                                            "pass_eligible_actions": 0, "review_concern_count": 0},
                                      "identity_coverage": {"gap_count": 0, "canonical_tools": 0,
                                                            "pass_eligible_tools": 0, "ambiguous_name_count": 0},
                                      "binding_coverage": {"gap_count": 0, "pass_eligible": True}}},
                       "verifier_summary": {"policy_weakened": False}},
            "verifier": {"execution": "succeeded", "decision": "review_required",
                         "control": {"state": "review_publishable"}},
            "boundary": {"control": {"state": "review_publishable"}, "violations": [],
                         "input_coverage": "complete", "issues": []}}


class FakeGitHub:
    def __init__(self):
        self.observed = {"head_sha": "a" * 40, "head_tree": "b" * 40,
                         "base_sha": "c" * 40, "author_id": 20, "rules_id": "d" * 64,
                         "diff": "diff --git a/file b/file\n+safe\n"}
        self.eligible = True
        self.calls = 0
        self.merged = False
        self.lose_response = False
        self.unknown_result = False

    def owner(self):
        if not self.eligible:
            raise Refused("owner_no_longer_eligible")

    def observe(self, pr):
        self.owner()
        return copy.deepcopy(self.observed)

    def merge(self, scope):
        self.calls += 1
        self.merged = not self.unknown_result
        if self.lose_response:
            raise Refused("github_transport_or_payload_error")
        return {"merged": self.merged}

    def result(self, scope):
        return {"merge_sha": "f" * 40, "tree_sha": scope.head_tree} if self.merged else None


class FakeVerifier:
    def __init__(self):
        self.data = evidence()
        self.hook = None

    def check(self, obs):
        if self.hook:
            self.hook()
        return copy.deepcopy(self.data)


class Authenticator:
    """Software authenticator for protocol tests, never a production identity."""
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.identifier = b"test-only-credential"
        self.counter = 0

    def answer(self, opts, register=False, origin="https://approve.example.com", uv=True):
        public = self.key.public_key().public_numbers()
        client = canonical({"type": "webauthn.create" if register else "webauthn.get",
                            "challenge": opts["challenge"], "origin": origin,
                            "crossOrigin": False})
        flags = 1 | (4 if uv else 0) | (64 if register else 0)
        self.counter += 1
        auth = hashlib.sha256(b"approve.example.com").digest() + bytes([flags]) + self.counter.to_bytes(4)
        response = {"clientDataJSON": encode(client)}
        if register:
            cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: public.x.to_bytes(32), -3: public.y.to_bytes(32)})
            auth += b"\0" * 16 + len(self.identifier).to_bytes(2) + self.identifier + cose
            response["attestationObject"] = encode(cbor2.dumps({"fmt": "none", "authData": auth, "attStmt": {}}))
        else:
            signature = self.key.sign(auth + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
            response.update(authenticatorData=encode(auth), signature=encode(signature), userHandle=None)
        return {"id": encode(self.identifier), "rawId": encode(self.identifier),
                "type": "public-key", "response": response, "clientExtensionResults": {}}


@pytest.fixture
def service(tmp_path):
    return Service(policy(), Store(tmp_path / "db"), FakeGitHub(), FakeVerifier(),
                   ed25519.Ed25519PrivateKey.generate(), "test-only-bootstrap", clock=lambda: 1000)


def enrolled(service):
    auth = Authenticator()
    options = service.options("", "register", "test-only-bootstrap")
    assert service.decide(options["challenge_id"], auth.answer(options["options"], register=True))["state"] == "registered"
    return auth


def approve(service, auth, identifier):
    options = service.options(identifier, "approve")
    return service.decide(options["challenge_id"], auth.answer(options["options"]))


def prepared(service):
    return service.prepare(123)["request_id"]


def test_real_passkey_owner_self_approval_and_single_merge(service):
    auth = enrolled(service)
    identifier = prepared(service)
    assert service.store.get(identifier)["scope"]["author_id"] == service.policy.owner_id
    approve(service, auth, identifier)
    result = service.execute(identifier)
    assert result["receipt"]["merge_sha"] == "f" * 40
    assert service.execute(identifier) == result
    assert service.github.calls == 1
    service.key.public_key().verify(decode(result["signature"]),
                                    b"agents-shipgate:owner-merge-receipt:v1\0" + canonical(result["receipt"]))


@pytest.mark.parametrize("change", ["head_sha", "base_sha", "rules_id", "diff", "author_id"])
def test_changed_scope_refuses_merge(service, change):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    original = service.github.observed[change]
    service.github.observed[change] = 55 if isinstance(original, int) else "9" * len(original)
    with pytest.raises(Refused, match="scope_changed"):
        service.execute(identifier)
    assert service.github.calls == 0


@pytest.mark.parametrize("failure", ["origin", "uv", "signature", "challenge"])
def test_invalid_authentication_cannot_approve(service, failure):
    auth = enrolled(service)
    identifier = prepared(service)
    options = service.options(identifier, "approve")
    opts = dict(options["options"])
    if failure == "challenge":
        opts["challenge"] = encode(b"different challenge")
    answer = auth.answer(opts, origin="https://evil.example.com" if failure == "origin" else service.policy.origin,
                         uv=failure != "uv")
    if failure == "signature":
        answer["response"]["signature"] = encode(b"wrong")
    with pytest.raises(Refused, match="passkey_authentication_failed"):
        service.decide(options["challenge_id"], answer)
    assert service.store.get(identifier)["state"] == "pending"


def test_challenge_cannot_replay_or_authorize_other_request(service):
    auth = enrolled(service)
    a, b = prepared(service), prepared(service)
    options = service.options(a, "approve")
    answer = auth.answer(options["options"])
    service.decide(options["challenge_id"], answer)
    with pytest.raises(Refused, match="consumed"):
        service.decide(options["challenge_id"], answer)
    assert service.store.get(b)["state"] == "pending"


def test_revoke_prevents_dispatch(service):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    options = service.options(identifier, "revoke")
    service.decide(options["challenge_id"], auth.answer(options["options"]))
    with pytest.raises(Refused):
        service.execute(identifier)
    assert service.github.calls == 0


@pytest.mark.parametrize("when", ["before", "during"])
def test_expiry_before_or_during_reverification(service, when):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    def advance():
        service.clock = lambda: 2000
    if when == "before":
        advance()
    else:
        service.verifier.hook = advance
    with pytest.raises(Refused):
        service.execute(identifier)
    assert service.github.calls == 0


def test_owner_permission_removed(service):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    service.github.eligible = False
    with pytest.raises(Refused, match="owner_no_longer_eligible"):
        service.execute(identifier)


def test_lost_merge_response_is_reconciled_without_retry(service):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    service.github.lose_response = True
    assert service.execute(identifier)["receipt"]["merge_sha"] == "f" * 40
    assert service.github.calls == 1


def test_unknown_remote_result_blocks_replay_and_other_merges(service):
    auth = enrolled(service)
    first, second = prepared(service), prepared(service)
    approve(service, auth, first)
    approve(service, auth, second)
    service.github.lose_response = service.github.unknown_result = True
    assert service.execute(first)["state"] == "dispatched"
    assert service.execute(first)["state"] == "dispatched"
    with pytest.raises(Refused, match="merge_result_pending"):
        service.execute(second)
    assert service.github.calls == 1


def test_tampered_signed_scope_is_refused(service):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    with service.store.transaction() as db:
        data = json.loads(db.execute("SELECT decision FROM requests WHERE id=?", (identifier,)).fetchone()[0])
        data["scope"]["pr"] = 999
        db.execute("UPDATE requests SET decision=? WHERE id=?", (json.dumps(data), identifier))
    with pytest.raises(Refused, match="decision_signature_invalid"):
        service.execute(identifier)
    assert service.github.calls == 0


def test_atomic_claim_across_connections(service):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    decision = service.store.get(identifier)["decision"]
    def claim(_):
        try:
            service.store.claim(identifier, 1001,
                                (decision["credential_id_sha256"], decision["credential_key_sha256"]))
            return True
        except Refused:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(claim, range(8))) == 1


@pytest.mark.parametrize("case", ["blocked", "gap", "policy", "unknown", "weakening", "boundary", "execution"])
def test_owner_cannot_clear_unsupported_safety_failures(case):
    e = evidence()
    release = e["report"]["release_decision"]
    if case == "blocked":
        release["decision"] = "blocked"
    elif case == "gap":
        release["evidence_coverage"]["evidence_gaps"] = ["missing input"]
    elif case == "policy":
        e["report"]["verifier_summary"]["policy_weakened"] = True
    elif case in {"unknown", "weakening"}:
        release["review_items"][0]["check_id"] = "SHIP-VERIFY-CI-GATE-REMOVED" if case == "weakening" else "UNKNOWN"
    elif case == "boundary":
        e["boundary"]["control"]["state"] = "human_review_required"
    else:
        e["verifier"]["execution"] = "failed"
    with pytest.raises(Refused):
        classify(e["report"], e["verifier"], e["boundary"])


def test_web_separates_agent_and_human_authority(service):
    client = TestClient(create_app(service, "agent-token"), base_url=service.policy.origin)
    assert client.post("/agent/requests", json={"pr": 123}).status_code == 409
    auth = {"Authorization": "Bearer agent-token"}
    identifier = client.post("/agent/requests", headers=auth, json={"pr": 123}).json()["request_id"]
    assert client.post("/human/options", headers={**auth, "Origin": service.policy.origin},
                       json={"request_id": identifier, "action": "approve"}).status_code == 409
    assert client.post("/human/options", headers={"Origin": "https://evil.example.com"},
                       json={"action": "register"}).status_code == 409
    assert client.get("/", headers={"Host": "evil.example.com"}).status_code == 400
    assert "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]


def test_registration_cannot_replace_owner_key(service):
    enrolled(service)
    with pytest.raises(Refused, match="enrollment_disabled"):
        service.options("", "register", "test-only-bootstrap")


def test_only_supported_boundary_review_is_presented_and_signed(service):
    row = {"check_id": "SHIP-AGENT-BOUNDARY-PROTECTED-SURFACE-UNCLASSIFIED",
           "risk_level": "medium", "action": "require_review", "title": "Protected workflow",
           "path": ".github/workflows/ci.yml"}
    service.verifier.data["boundary"]["violations"] = [row]
    request = service.prepare(123)
    assert len(request["scope"]["review_items"]) == 2
    row["risk_level"] = "high"
    with pytest.raises(Refused, match="boundary_review_class_not_supported"):
        service.prepare(123)


def test_status_keeps_static_verdict_and_executor_scope(service):
    auth = enrolled(service)
    identifier = prepared(service)
    assert service.status(identifier)["permissions"]["request_execution"] is False
    approve(service, auth, identifier)
    result = service.status(identifier)
    assert result["static_release_decision"] == "review_required"
    assert result["permissions"] == {"request_execution": True, "direct_merge": False, "report_merged": False}
    service.clock = lambda: 2000
    assert service.status(identifier)["permissions"]["request_execution"] is False


def test_revocation_during_verification_is_honored(service):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    options = service.options(identifier, "revoke")
    answer = auth.answer(options["options"])
    service.verifier.hook = lambda: service.decide(options["challenge_id"], answer)
    with pytest.raises(Refused):
        service.execute(identifier)
    assert service.github.calls == 0


def test_expired_challenge_cannot_register(service):
    auth = Authenticator()
    options = service.options("", "register", "test-only-bootstrap")
    service.clock = lambda: 1400
    with pytest.raises(Refused, match="expired"):
        service.decide(options["challenge_id"], auth.answer(options["options"], register=True))


def test_counter_regression_cannot_approve(service):
    auth = enrolled(service)
    identifier = prepared(service)
    options = service.options(identifier, "approve")
    auth.counter = 0
    with pytest.raises(Refused, match="authentication_failed"):
        service.decide(options["challenge_id"], auth.answer(options["options"]))


def test_definite_github_refusal_is_terminal(service):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    def refuse(scope):
        raise Refused("github_request_refused_409")
    service.github.merge = refuse
    with pytest.raises(Refused, match="409"):
        service.execute(identifier)
    assert service.store.get(identifier)["state"] == "failed"


def test_http_owner_approval_automatically_verifies_and_merges(service):
    client = TestClient(create_app(service, "agent-token"), base_url=service.policy.origin)
    human = {"Origin": service.policy.origin}
    auth = Authenticator()
    options = client.post("/human/options", headers=human,
                          json={"action": "register", "enrollment_secret": "test-only-bootstrap"}).json()
    result = client.post("/human/decision", headers=human,
                         json={"challenge_id": options["challenge_id"],
                               "credential": auth.answer(options["options"], register=True)})
    assert result.json()["state"] == "registered"
    agent = {"Authorization": "Bearer agent-token"}
    identifier = client.post("/agent/requests", headers=agent, json={"pr": 123}).json()["request_id"]
    options = client.post("/human/options", headers=human,
                          json={"action": "approve", "request_id": identifier}).json()
    result = client.post("/human/decision", headers=human,
                         json={"challenge_id": options["challenge_id"], "credential": auth.answer(options["options"])})
    assert result.json()["state"] == "approved"
    status = client.get("/agent/requests/" + identifier, headers=agent).json()
    assert status["state"] == "merged"
    assert status["permissions"]["report_merged"] is True
    assert service.github.calls == 1


def test_http_limits_actual_body_even_with_false_content_length(service):
    client = TestClient(create_app(service, "agent-token"), base_url=service.policy.origin)
    response = client.post("/human/decision", content=b"x" * 65537,
                           headers={"Content-Length": "10", "Content-Type": "application/json",
                                    "Origin": service.policy.origin})
    assert response.status_code == 413


@pytest.mark.parametrize("replace_key", [False, True])
def test_revoked_or_replaced_passkey_invalidates_pending_grant(service, replace_key):
    auth = enrolled(service)
    identifier = prepared(service)
    approve(service, auth, identifier)
    with service.store.transaction() as db:
        if replace_key:
            db.execute("UPDATE credentials SET public_key=?", (b"replacement",))
        else:
            db.execute("DELETE FROM credentials")
    with pytest.raises(Refused, match="approving_credential_revoked"):
        service.execute(identifier)
    assert service.github.calls == 0
