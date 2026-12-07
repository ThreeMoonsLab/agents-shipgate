"""Versioned operation scope, separate from the frozen review-decision/v1 protocol."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

SHA = Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
DIGEST = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


def canonical(value: BaseModel | dict) -> bytes:
    data = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def digest(value: BaseModel | dict) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Check(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    app_id: int = Field(gt=0)


class Policy(StrictModel):
    schema_version: Literal["shipgate.owner_policy/v1"] = "shipgate.owner_policy/v1"
    repository: str = Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    repository_id: int = Field(gt=0)
    owner_id: int = Field(gt=0)
    owner_login: str = Field(pattern=r"^[A-Za-z0-9-]+$")
    mode: Literal["owner_authorization"]
    # Deliberate operator opt-in. Never inferred from a GitHub User account.
    allow_author_owner: Literal[True]
    base_ref: Literal["main"] = "main"
    merge_method: Literal["squash"] = "squash"
    required_checks: tuple[Check, ...] = Field(min_length=1)
    approval_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    challenge_ttl_seconds: int = Field(default=180, ge=30, le=300)
    origin: str
    rp_id: str
    engine_id: DIGEST

    @model_validator(mode="after")
    def constraints(self):
        u = urlsplit(self.origin)
        if (u.scheme != "https" or u.hostname != self.rp_id or u.username or u.password
                or u.port not in (None, 443) or u.path or u.query or u.fragment):
            raise ValueError("origin must be the exact HTTPS relying-party origin")
        if len({c.name for c in self.required_checks}) != len(self.required_checks):
            raise ValueError("duplicate required check name")
        return self


class ReviewItem(StrictModel):
    check_id: str
    fingerprint: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=4000)


class Scope(StrictModel):
    schema_version: Literal["shipgate.owner_merge_request/v1"] = "shipgate.owner_merge_request/v1"
    repository_id: int = Field(gt=0)
    repository: str
    pr: int = Field(gt=0)
    author_id: int = Field(gt=0)
    head_sha: SHA
    head_tree: SHA
    base_sha: SHA
    # The REST API pins head, not base. Strict GitHub checks protect the final tree.
    base_policy: Literal["up_to_date_approved_tree"] = "up_to_date_approved_tree"
    base_ref: Literal["main"] = "main"
    merge_method: Literal["squash"] = "squash"
    policy_id: DIGEST
    engine_id: DIGEST
    evidence_id: DIGEST
    rules_id: DIGEST
    diff_sha256: DIGEST
    # The service fixes the squash commit text. GitHub's default takes it from
    # the PR title, which can change after the owner has approved.
    commit_title: str = Field(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f\x7f]+$")
    commit_message: str = Field(min_length=1, max_length=1000)
    review_items: tuple[ReviewItem, ...]


class Decision(StrictModel):
    schema_version: Literal["shipgate.owner_merge_decision/v1"] = "shipgate.owner_merge_decision/v1"
    issuer: str
    subject: int
    audience: Literal["shipgate-owner-merge-executor"] = "shipgate-owner-merge-executor"
    request_id: DIGEST
    scope: Scope
    outcome: Literal["approved", "revoked"]
    authentication: Literal["webauthn_uv"] = "webauthn_uv"
    credential_id_sha256: DIGEST
    credential_key_sha256: DIGEST
    issued_at: int
    expires_at: int


class Refused(ValueError):
    """A safe reason code suitable for clients. Never carry upstream response bodies."""


class Settled(Refused):
    """GitHub's final answer for a dispatched merge, and it is not the approved merge.

    Raised only from a successful read of the PR. A transport or payload failure
    stays a plain refusal, because it says nothing about the remote outcome.
    """


class Unmerged(Settled):
    """The PR is closed or at another head, and it is not merged.

    A call still in flight when this was read could yet see the PR reopened or
    the head restored, so the service lets a short period pass before it records it.
    """
