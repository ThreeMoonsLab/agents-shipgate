"""Authenticated owner decisions and single-operation execution.

This is an explicit opt-in owner policy, not the independent-reviewer/v1 route.
The host must isolate its state, keys and runtime from the coding agent.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections.abc import Callable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    UserVerificationRequirement,
)

from .evidence import classify
from .models import Decision, Policy, Refused, Scope, canonical, digest
from .store import Store

DOMAIN = b"agents-shipgate:owner-merge-decision:v1\x00"


def decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


class Service:
    def __init__(self, policy: Policy, store: Store, github, verifier,
                 signing_key: Ed25519PrivateKey, enrollment_secret: str | None = None,
                 clock: Callable = time.time):
        self.policy, self.store, self.github, self.verifier = policy, store, github, verifier
        self.key, self.enrollment_secret, self.clock = signing_key, enrollment_secret, clock
        self.issuer = hashlib.sha256(signing_key.public_key().public_bytes_raw()).hexdigest()
        self.lock = threading.Lock()

    def now(self):
        return int(self.clock())

    def inspect(self, pr: int):
        obs = self.github.observe(pr)
        evidence = self.verifier.check(obs)
        items = classify(evidence["report"], evidence["verifier"], evidence["boundary"])
        if self.github.observe(pr) != obs:
            raise Refused("pr_changed_during_verification")
        scope = Scope(repository=self.policy.repository, repository_id=self.policy.repository_id,
                      pr=pr, author_id=obs["author_id"], head_sha=obs["head_sha"],
                      head_tree=obs["head_tree"], base_sha=obs["base_sha"],
                      policy_id=digest(self.policy), engine_id=self.policy.engine_id,
                      evidence_id=digest(evidence["identity"]), rules_id=obs["rules_id"],
                      diff_sha256=hashlib.sha256(obs["diff"].encode()).hexdigest(), review_items=items)
        return scope, obs["diff"], evidence

    def prepare(self, pr: int):
        with self.lock:
            scope, diff, evidence = self.inspect(pr)
            request_id = digest({"scope": scope.model_dump(mode="json"), "nonce": secrets.token_hex(32)})
            self.store.put(request_id, scope, diff, self.now(), evidence)
        return {"request_id": request_id, "approval_url": self.policy.origin + "/#" + request_id,
                "scope": scope.model_dump(mode="json"), "state": "pending"}

    def options(self, request_id: str, action: str, enrollment_secret: str = ""):
        if action not in {"approve", "revoke", "register"}:
            raise Refused("unknown_action")
        now, challenge_id = self.now(), secrets.token_urlsafe(32)
        challenge = secrets.token_bytes(32)
        with self.store.transaction() as db:
            credentials = db.execute("SELECT * FROM credentials").fetchall()
            if action == "register":
                if (credentials or not self.enrollment_secret
                        or not hmac.compare_digest(enrollment_secret, self.enrollment_secret)):
                    raise Refused("enrollment_disabled_or_invalid")
                request_id = "registration"
                options = generate_registration_options(
                    rp_id=self.policy.rp_id, rp_name="Agents Shipgate owner approval",
                    user_id=str(self.policy.owner_id).encode(), user_name=self.policy.owner_login,
                    challenge=challenge, authenticator_selection=AuthenticatorSelectionCriteria(
                        user_verification=UserVerificationRequirement.REQUIRED))
            else:
                row = db.execute("SELECT state,scope FROM requests WHERE id=?", (request_id,)).fetchone()
                if not row or not credentials:
                    raise Refused("request_or_credential_missing")
                if row["state"] not in {"pending", "approved"}:
                    raise Refused("request_no_longer_actionable")
                if json.loads(row["scope"])["policy_id"] != digest(self.policy):
                    raise Refused("policy_changed")
                options = generate_authentication_options(
                    rp_id=self.policy.rp_id, challenge=challenge,
                    allow_credentials=[PublicKeyCredentialDescriptor(id=decode(c["id"]))
                                       for c in credentials],
                    user_verification=UserVerificationRequirement.REQUIRED)
            db.execute("DELETE FROM challenges WHERE expires<=?", (now,))
            # Bound both expiry and outstanding storage. New options supersede old ones
            # for the same operation, with no effect on an existing signed decision.
            db.execute("DELETE FROM challenges WHERE request_id=? AND action=?", (request_id, action))
            db.execute("INSERT INTO challenges VALUES(?,?,?,?,?)",
                       (challenge_id, request_id, action, challenge,
                        now + self.policy.challenge_ttl_seconds))
        return {"challenge_id": challenge_id, "options": json.loads(options_to_json(options))}

    def decide(self, challenge_id: str, credential: dict):
        now = self.now()
        self.github.owner()
        with self.store.transaction() as db:
            challenge = db.execute("SELECT * FROM challenges WHERE id=?", (challenge_id,)).fetchone()
            if not challenge or challenge["expires"] <= now:
                raise Refused("challenge_expired_or_consumed")
            if challenge["action"] == "register":
                if db.execute("SELECT 1 FROM credentials").fetchone():
                    raise Refused("enrollment_already_completed")
                try:
                    checked = verify_registration_response(
                        credential=credential, expected_challenge=challenge["challenge"],
                        expected_rp_id=self.policy.rp_id, expected_origin=self.policy.origin,
                        require_user_verification=True)
                except Exception:
                    raise Refused("passkey_registration_failed") from None
                db.execute("INSERT INTO credentials VALUES(?,?,?)",
                           (encode(checked.credential_id), checked.credential_public_key, checked.sign_count))
                db.execute("DELETE FROM challenges WHERE action='register'")
                self.store.event(db, "registration", now, "owner_registered", {"owner_id": self.policy.owner_id})
                return {"state": "registered"}
            request_id = challenge["request_id"]
            row = db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
            if not row or row["state"] not in {"pending", "approved"}:
                raise Refused("request_no_longer_actionable")
            stored = db.execute("SELECT * FROM credentials WHERE id=?", (credential.get("id"),)).fetchone()
            if not stored:
                raise Refused("unknown_credential")
            try:
                verified = verify_authentication_response(
                    credential=credential, expected_challenge=challenge["challenge"],
                    expected_rp_id=self.policy.rp_id, expected_origin=self.policy.origin,
                    credential_public_key=stored["public_key"],
                    credential_current_sign_count=stored["counter"], require_user_verification=True)
            except Exception:
                raise Refused("passkey_authentication_failed") from None
            scope = Scope.model_validate_json(row["scope"])
            if scope.policy_id != digest(self.policy):
                raise Refused("policy_changed")
            action = "approved" if challenge["action"] == "approve" else "revoked"
            statement = Decision(issuer=self.issuer, subject=self.policy.owner_id,
                                 request_id=request_id, scope=scope, outcome=action,
                                 credential_id_sha256=hashlib.sha256(verified.credential_id).hexdigest(),
                                 credential_key_sha256=hashlib.sha256(stored["public_key"]).hexdigest(),
                                 issued_at=now, expires_at=now + self.policy.approval_ttl_seconds)
            signature = encode(self.key.sign(DOMAIN + canonical(statement)))
            db.execute("UPDATE credentials SET counter=? WHERE id=?", (verified.new_sign_count, stored["id"]))
            db.execute("DELETE FROM challenges WHERE request_id=?", (request_id,))
            db.execute("UPDATE requests SET state=?,decision=?,signature=?,expires=? WHERE id=?",
                       (action, statement.model_dump_json(), signature, statement.expires_at, request_id))
            self.store.event(db, request_id, now, action,
                             {"decision": statement.model_dump(mode="json"), "signature": signature})
        return {"request_id": request_id, "state": action}

    def _decision(self, row: dict):
        decision = Decision.model_validate(row["decision"] if isinstance(row["decision"], dict)
                                           else json.loads(row["decision"]))
        try:
            self.key.public_key().verify(decode(row["signature"]), DOMAIN + canonical(decision))
        except (InvalidSignature, ValueError):
            raise Refused("decision_signature_invalid") from None
        if (decision.request_id != row["id"] or decision.issuer != self.issuer
                or decision.subject != self.policy.owner_id or decision.outcome != "approved"
                or decision.scope.policy_id != digest(self.policy)
                or not decision.issued_at <= self.now() < decision.expires_at
                or decision.expires_at - decision.issued_at > self.policy.approval_ttl_seconds):
            raise Refused("decision_not_current")
        if decision.scope != Scope.model_validate(row["scope"] if isinstance(row["scope"], dict)
                                                  else json.loads(row["scope"])):
            raise Refused("decision_scope_mismatch")
        with self.store.transaction() as db:
            current = db.execute("SELECT id,public_key FROM credentials").fetchall()
            if not any(hashlib.sha256(decode(c["id"])).hexdigest() == decision.credential_id_sha256
                       and hashlib.sha256(c["public_key"]).hexdigest() == decision.credential_key_sha256
                       for c in current):
                raise Refused("approving_credential_revoked")
        return decision

    def execute(self, request_id: str):
        with self.lock:
            row = self.store.get(request_id)
            if row["state"] == "merged":
                return row["result"]
            if row["state"] == "dispatched":
                return self.reconcile(request_id)
            if row["state"] != "approved":
                raise Refused("approval_required")
            decision = self._decision(row)
            current, _, _ = self.inspect(decision.scope.pr)
            if current != decision.scope:
                with self.store.transaction() as db:
                    db.execute("UPDATE requests SET state='invalidated' WHERE id=? AND state='approved'",
                               (request_id,))
                    self.store.event(db, request_id, self.now(), "invalidated", {"reason": "scope_changed"})
                raise Refused("scope_changed")
            # Re-read authentication and expiry after potentially lengthy verification.
            latest = self._decision(self.store.get(request_id))
            self.store.claim(request_id, self.now(),
                             (latest.credential_id_sha256, latest.credential_key_sha256))
            try:
                result = self.github.merge(current)
            except Refused as exc:
                if str(exc) in {"github_request_refused_" + str(status)
                                for status in (400, 403, 404, 405, 409, 422)}:
                    self.store.finish(request_id, self.now(), "failed", {"reason": str(exc)})
                    raise
                # The remote may have accepted a request whose response was lost.
                # Never replay a dispatched mutation. Only reconciliation is allowed.
                return self.reconcile(request_id)
            if result.get("merged") is not True:
                self.store.finish(request_id, self.now(), "failed", {"reason": "github_did_not_merge"})
                raise Refused("github_did_not_merge")
            return self.reconcile(request_id)

    def reconcile(self, request_id: str):
        row = self.store.get(request_id)
        if row["state"] == "merged":
            return row["result"]
        if row["state"] != "dispatched":
            raise Refused("not_dispatched")
        # Expiry stops dispatch. An accepted remote request can finish after expiry.
        scope = Scope.model_validate(row["scope"])
        result = self.github.result(scope)
        if result is None:
            return {"state": "dispatched", "reason": "remote_outcome_unknown_no_retry"}
        receipt = {"schema_version": "shipgate.owner_merge_receipt/v1", "request_id": request_id,
                   "issuer": self.issuer,
                   "scope": scope.model_dump(mode="json"), "observed_at": self.now(), **result}
        signed = {"receipt": receipt, "signature": encode(self.key.sign(
            b"agents-shipgate:owner-merge-receipt:v1\x00" + canonical(receipt)))}
        self.store.finish(request_id, self.now(), "merged", signed)
        return signed

    def status(self, request_id: str):
        row = self.store.get(request_id)
        valid = False
        if row["state"] == "approved":
            try:
                self._decision(row)
                valid = True
            except Refused:
                pass
        return {"schema_version": "shipgate.owner_operation_control/v1",
                "request_id": request_id, "scope": row["scope"], "state": row["state"],
                "permissions": {"request_execution": valid, "direct_merge": False,
                                "report_merged": row["state"] == "merged"},
                "revalidation_required": row["state"] != "merged",
                "static_release_decision": json.loads(row["evidence"])["report"]["release_decision"]["decision"],
                "decision": row["decision"], "signature": row["signature"], "result": row["result"]}
