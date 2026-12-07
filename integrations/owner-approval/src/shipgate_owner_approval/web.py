"""Separate agent and human endpoints. Only WebAuthn can create a human decision."""

from __future__ import annotations

import hmac
import re
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .models import Refused
from .service import Service, encode


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Prepare(Payload):
    pr: int = Field(gt=0)


class Options(Payload):
    request_id: str = ""
    action: str
    enrollment_secret: str = Field(default="", max_length=256)


class Answer(Payload):
    challenge_id: str = Field(max_length=1000)
    credential: dict


async def refused(request, exc):
    return JSONResponse({"error": str(exc)}, status_code=409)


class Routes:
    def __init__(self, service: Service, agent_token: str):
        self.service, self.agent_token = service, agent_token

    async def boundary(self, request: Request, call_next):
        if request.headers.get("host") != self.service.policy.rp_id:
            return JSONResponse({"error": "host_mismatch"}, status_code=400)
        if request.method == "POST":
            # Read before FastAPI parses JSON. Refuse both unbounded and oversized bodies.
            size = request.headers.get("content-length", "")
            if not size.isdigit() or int(size) > 65536:
                return JSONResponse({"error": "body_too_large_or_unbounded"}, status_code=413)
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                return JSONResponse({"error": "json_required"}, status_code=415)
            body = bytearray()
            async for part in request.stream():
                body.extend(part)
                if len(body) > 65536:
                    return JSONResponse({"error": "body_too_large_or_unbounded"}, status_code=413)
            # Starlette's cached request replays _body to the downstream parser.
            request._body = bytes(body)
        response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                 "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; "
                                 "object-src 'none'; base-uri 'none'; form-action 'self'"})
        return response

    def agent(self, request: Request):
        if not hmac.compare_digest(request.headers.get("authorization", "").encode(),
                                   ("Bearer " + self.agent_token).encode()):
            raise Refused("agent_authentication_required")

    def human(self, request: Request):
        if request.headers.get("origin") != self.service.policy.origin:
            raise Refused("origin_mismatch")
        # A bearer credential never substitutes for user verification.
        if request.headers.get("authorization"):
            raise Refused("agent_credentials_not_accepted_here")

    def request_id(self, value):
        if not re.fullmatch(r"[0-9a-f]{64}", value):
            raise Refused("request_unknown")
        return value

    def execute_background(self, identifier):
        try:
            # Only the owner's passkey starts this call, so it may wait its turn.
            self.service.execute(identifier, wait=True)
        except Refused as exc:
            with self.service.store.transaction() as db:
                self.service.store.event(db, identifier, self.service.now(), "execution_refused", {"reason": str(exc)})

    def prepare(self, payload: Prepare):
        return self.service.prepare(payload.pr)

    def status(self, identifier: str):
        return self.service.status(self.request_id(identifier))

    def execute(self, identifier: str):
        return self.service.execute(self.request_id(identifier))

    def review(self, identifier: str):
        # An unguessable link exposes public-repository review material only.
        # Possessing the link carries no approval or execution authority.
        row = self.service.store.get(self.request_id(identifier))
        return {k: row[k] for k in ("id", "scope", "diff", "state", "expires", "result")}

    def options(self, payload: Options):
        return self.service.options(payload.request_id, payload.action, payload.enrollment_secret)

    def decision(self, payload: Answer, tasks: BackgroundTasks):
        result = self.service.decide(payload.challenge_id, payload.credential)
        if result["state"] == "approved":
            tasks.add_task(self.execute_background, result["request_id"])
        return result

    def index(self):
        return FileResponse(Path(__file__).with_name("index.html"))

    def identity(self):
        return {"owner_id": self.service.policy.owner_id, "owner_login": self.service.policy.owner_login,
                "repository": self.service.policy.repository, "mode": self.service.policy.mode,
                "approval_ttl_seconds": self.service.policy.approval_ttl_seconds,
                "issuer": self.service.issuer,
                "public_key_ed25519": encode(self.service.key.public_key().public_bytes_raw())}

    def javascript(self):
        return FileResponse(Path(__file__).with_name("app.js"), media_type="text/javascript")


def create_app(service: Service, agent_token: str):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    routes = Routes(service, agent_token)
    app.add_exception_handler(Refused, refused)
    app.middleware("http")(routes.boundary)
    agent, human = [Depends(routes.agent)], [Depends(routes.human)]
    app.add_api_route("/agent/requests", routes.prepare, methods=["POST"], dependencies=agent)
    app.add_api_route("/agent/requests/{identifier}", routes.status, dependencies=agent)
    app.add_api_route("/agent/requests/{identifier}/execute", routes.execute,
                      methods=["POST"], dependencies=agent)
    app.add_api_route("/review/{identifier}", routes.review)
    app.add_api_route("/human/options", routes.options, methods=["POST"], dependencies=human)
    app.add_api_route("/human/decision", routes.decision, methods=["POST"], dependencies=human)
    app.add_api_route("/", routes.index)
    app.add_api_route("/identity", routes.identity)
    app.add_api_route("/app.js", routes.javascript)
    return app
