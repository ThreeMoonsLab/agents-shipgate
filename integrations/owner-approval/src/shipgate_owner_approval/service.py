"""Authenticated owner decisions and single-operation execution.

This is an explicit opt-in owner policy, not the independent-reviewer/v1 route.
The host must isolate its state, keys and runtime from the coding agent.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager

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
from .models import Decision, Policy, Refused, Scope, Settled, canonical, digest
from .store import Store

DOMAIN = b"agents-shipgate:owner-merge-decision:v1\x00"
# GitHub ends a REST request it cannot finish within seconds, and the merge call is
# synchronous. A PR still open and unmerged this long after dispatch was not merged
# by that call.
UNOBSERVED_MERGE_SECONDS = 900
# A read made while the dispatched call is still in flight is not final: a closed
# PR can be reopened, a moved head pushed back, and GitHub fills in the merge
# commit a moment after it reports the merge. After this long no call can be.
SETTLE_SECONDS = 120
CHALLENGE_DOMAIN = b"agents-shipgate:owner-challenge:v1\x00"
# Remote refusals that are sent before GitHub performs any merge.
NOT_MERGED = frozenset("github_request_refused_" + str(status)
                       for status in (400, 401, 403, 404, 405, 409, 422, 429))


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
        # Challenges are authenticated, not stored. A restart ends the outstanding ones.
        self.challenge_key = secrets.token_bytes(32)

    @contextmanager
    def _serial(self, wait: bool):
        """One verification or dispatch at a time.

        A caller holding only the agent token is refused while another one runs.
        Waiting callers would otherwise occupy every worker thread, and the
        owner's revocation is served by the same threads.
        """
        if not self.lock.acquire(blocking=wait):
            raise Refused("service_busy")
        try:
            yield
        finally:
            self.lock.release()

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
                      diff_sha256=hashlib.sha256(obs["diff"].encode()).hexdigest(),
                      commit_title=f"{obs['title']} (#{pr})",
                      commit_message=("Merged by Agents Shipgate owner approval.\n\n"
                                      f"Approved-Head: {obs['head_sha']}\n"
                                      f"Approved-Tree: {obs['head_tree']}"),
                      review_items=items)
        return scope, obs["diff"], evidence

    def prepare(self, pr: int):
        with self._serial(wait=False):
            scope, diff, evidence = self.inspect(pr)
            request_id = digest({"scope": scope.model_dump(mode="json"), "nonce": secrets.token_hex(32)})
            self.store.put(request_id, scope, diff, self.now(), evidence)
        return {"request_id": request_id, "approval_url": self.policy.origin + "/#" + request_id,
                "scope": scope.model_dump(mode="json"), "state": "pending"}

    def options(self, request_id: str, action: str, enrollment_secret: str = ""):
        if action not in {"approve", "revoke", "register"}:
            raise Refused("unknown_action")
        now, challenge = self.now(), secrets.token_bytes(32)
        with self.store.transaction() as db:
            credentials = db.execute("SELECT * FROM credentials").fetchall()
            if action == "register":
                if (credentials or not self.enrollment_secret
                        or not hmac.compare_digest(enrollment_secret.encode(),
                                                   self.enrollment_secret.encode())):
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
                # A revocation only removes authority. A changed policy must not keep
                # alive a grant that restoring the policy would make usable again.
                if (action != "revoke"
                        and json.loads(row["scope"])["policy_id"] != digest(self.policy)):
                    raise Refused("policy_changed")
                options = generate_authentication_options(
                    rp_id=self.policy.rp_id, challenge=challenge,
                    allow_credentials=[PublicKeyCredentialDescriptor(id=decode(c["id"]))
                                       for c in credentials],
                    user_verification=UserVerificationRequirement.REQUIRED)
        # Nothing is stored for a caller who has not authenticated. A stored
        # challenge would need a bound, and any bound lets such a caller push out
        # the one the owner is answering, which is how a revocation gets blocked.
        return {"challenge_id": self._issue(request_id, action, challenge, now),
                "options": json.loads(options_to_json(options))}

    def _mac(self, body: bytes) -> bytes:
        return hmac.new(self.challenge_key, CHALLENGE_DOMAIN + body, hashlib.sha256).digest()

    def _issue(self, request_id: str, action: str, challenge: bytes, now: int) -> str:
        body = canonical({"request_id": request_id, "action": action, "nonce": encode(challenge),
                          "expires": now + self.policy.challenge_ttl_seconds})
        return encode(body) + "." + encode(self._mac(body))

    def _challenge(self, challenge_id: str, now: int) -> dict:
        """The claims of an unexpired challenge this process issued."""
        try:
            body, mac = (decode(part) for part in challenge_id.split("."))
            if not hmac.compare_digest(mac, self._mac(body)):
                raise ValueError
            claims = json.loads(body)
        except (AttributeError, TypeError, ValueError):
            raise Refused("challenge_expired_or_consumed") from None
        if claims["expires"] <= now:
            raise Refused("challenge_expired_or_consumed")
        return {**claims, "challenge": decode(claims["nonce"])}

    @staticmethod
    def _unused(db, challenge: dict, now: int):
        db.execute("DELETE FROM consumed WHERE expires<=?", (now,))
        if db.execute("SELECT 1 FROM consumed WHERE nonce=?", (challenge["nonce"],)).fetchone():
            raise Refused("challenge_expired_or_consumed")

    @staticmethod
    def _consume(db, challenge: dict):
        # Recorded only with a decision, so only the owner's passkey adds a row.
        db.execute("INSERT INTO consumed VALUES(?,?)", (challenge["nonce"], challenge["expires"]))

    def _registration(self, db, challenge: dict, credential: dict):
        if db.execute("SELECT 1 FROM credentials").fetchone():
            raise Refused("enrollment_already_completed")
        try:
            return verify_registration_response(
                credential=credential, expected_challenge=challenge["challenge"],
                expected_rp_id=self.policy.rp_id, expected_origin=self.policy.origin,
                require_user_verification=True)
        except Exception:
            raise Refused("passkey_registration_failed") from None

    def _assertion(self, db, challenge: dict, credential: dict):
        """The request row, the stored passkey and its verified assertion."""
        row = db.execute("SELECT * FROM requests WHERE id=?", (challenge["request_id"],)).fetchone()
        if not row or row["state"] not in {"pending", "approved"}:
            raise Refused("request_no_longer_actionable")
        identifier = credential.get("id")
        stored = (isinstance(identifier, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,1024}", identifier)
                  and db.execute("SELECT * FROM credentials WHERE id=?", (identifier,)).fetchone())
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
        return row, stored, verified

    def _authenticated(self, db, challenge: dict, credential: dict, now: int):
        self._unused(db, challenge, now)
        if challenge["action"] == "register":
            return self._registration(db, challenge, credential)
        return self._assertion(db, challenge, credential)

    def decide(self, challenge_id: str, credential: dict):
        now = self.now()
        challenge = self._challenge(challenge_id, now)
        # A revocation only removes authority, so it needs no GitHub read and
        # cannot be stopped by one that fails. For the other two, anyone can post
        # here: the passkey is checked first, and only its holder reaches GitHub.
        if challenge["action"] != "revoke":
            with self.store.transaction() as db:
                self._authenticated(db, challenge, credential, now)
            self.github.owner()
        with self.store.transaction() as db:
            proof = self._authenticated(db, challenge, credential, now)
            self._consume(db, challenge)
            if challenge["action"] == "register":
                db.execute("INSERT INTO credentials VALUES(?,?,?)",
                           (encode(proof.credential_id), proof.credential_public_key, proof.sign_count))
                self.store.event(db, "registration", now, "owner_registered", {"owner_id": self.policy.owner_id})
                return {"state": "registered"}
            return self._record(db, challenge, proof, now)

    def _record(self, db, challenge: dict, proof, now: int):
        row, stored, verified = proof
        request_id = row["id"]
        scope = Scope.model_validate_json(row["scope"])
        action = "approved" if challenge["action"] == "approve" else "revoked"
        if action == "approved" and scope.policy_id != digest(self.policy):
            raise Refused("policy_changed")
        statement = Decision(issuer=self.issuer, subject=self.policy.owner_id,
                             request_id=request_id, scope=scope, outcome=action,
                             credential_id_sha256=hashlib.sha256(verified.credential_id).hexdigest(),
                             credential_key_sha256=hashlib.sha256(stored["public_key"]).hexdigest(),
                             issued_at=now, expires_at=now + self.policy.approval_ttl_seconds)
        signature = encode(self.key.sign(DOMAIN + canonical(statement)))
        db.execute("UPDATE credentials SET counter=? WHERE id=?", (verified.new_sign_count, stored["id"]))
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

    def execute(self, request_id: str, wait: bool = False):
        # A recorded merge is answered without waiting for the work in progress.
        row = self.store.get(request_id)
        if row["state"] == "merged":
            return row["result"]
        with self._serial(wait):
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
                    done = db.execute("UPDATE requests SET state='invalidated' "
                                      "WHERE id=? AND state='approved'", (request_id,))
                    if done.rowcount == 1:
                        self.store.event(db, request_id, self.now(), "invalidated",
                                         {"reason": "scope_changed"})
                raise Refused("scope_changed")
            # Re-read authentication and expiry after potentially lengthy verification.
            latest = self._decision(self.store.get(request_id))
            self._settle_earlier_dispatches()
            # Everything that can fail without reaching the merge endpoint happens
            # before the reservation, so it is never recorded as an unknown outcome.
            token = self.github.ready(current)
            self.store.claim(request_id, self.now(),
                             (latest.credential_id_sha256, latest.credential_key_sha256))
            return self._dispatch(request_id, current, token)

    def _dispatch(self, request_id: str, scope: Scope, token: str):
        try:
            result = self.github.merge(scope, token)
        except Refused as exc:
            if str(exc) in NOT_MERGED:
                self.store.finish(request_id, self.now(), "failed", {"reason": str(exc)})
                raise
            # The remote may have accepted a request whose response was lost.
            # Never replay a dispatched mutation. Only reconciliation is allowed.
            return self.reconcile(request_id)
        if not isinstance(result, dict):
            # An unreadable answer says nothing about the merge. Read the PR instead.
            return self.reconcile(request_id)
        if result.get("merged") is not True:
            self.store.finish(request_id, self.now(), "failed", {"reason": "github_did_not_merge"})
            raise Refused("github_did_not_merge")
        return self.reconcile(request_id)

    def _settle_earlier_dispatches(self):
        """Give an earlier dispatch the chance to reach its recorded outcome.

        One that stays undecided keeps blocking through the reservation below.
        """
        for request_id, _ in self.store.dispatched():
            try:
                self.reconcile(request_id)
            except Refused:
                pass

    def reconcile(self, request_id: str):
        row = self.store.get(request_id)
        if row["state"] == "merged":
            return row["result"]
        if row["state"] != "dispatched":
            raise Refused("not_dispatched")
        # Expiry stops dispatch. An accepted remote request can finish after expiry.
        scope = Scope.model_validate(row["scope"])
        try:
            result = self.github.result(scope)
        except Settled as exc:
            if self._since_dispatch(request_id) <= SETTLE_SECONDS:
                return {"state": "dispatched", "reason": "remote_outcome_unknown_no_retry"}
            # GitHub's own final state. No receipt, and nothing left to wait for.
            self.store.finish(request_id, self.now(), "failed", {"reason": str(exc)})
            raise
        if result is None:
            return self._undecided(request_id)
        receipt = {"schema_version": "shipgate.owner_merge_receipt/v1", "request_id": request_id,
                   "issuer": self.issuer,
                   "scope": scope.model_dump(mode="json"), "observed_at": self.now(), **result}
        signed = {"receipt": receipt, "signature": encode(self.key.sign(
            b"agents-shipgate:owner-merge-receipt:v1\x00" + canonical(receipt)))}
        self.store.finish(request_id, self.now(), "merged", signed)
        return signed

    def _since_dispatch(self, request_id: str) -> int:
        return self.now() - dict(self.store.dispatched())[request_id]

    def _undecided(self, request_id: str):
        """GitHub was just read: the PR is open, unmerged and still at the approved head."""
        if self._since_dispatch(request_id) > UNOBSERVED_MERGE_SECONDS:
            self.store.finish(request_id, self.now(), "failed",
                              {"reason": "merge_not_observed_after_dispatch"})
            raise Refused("merge_not_observed_after_dispatch")
        return {"state": "dispatched", "reason": "remote_outcome_unknown_no_retry"}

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
