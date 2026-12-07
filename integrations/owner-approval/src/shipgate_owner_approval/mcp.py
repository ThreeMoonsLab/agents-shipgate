"""Small stdio MCP adapter. Its credential cannot invoke human decision endpoints."""

from __future__ import annotations

import argparse
import json
import sys
from urllib.parse import urlsplit

import httpx

from .main import private_file

TOOLS = (
    ("review_prepare", "Prepare an immutable owner review for a ready PR", "pr", "integer"),
    ("review_status", "Read the current request state and authorization scope", "request_id", "string"),
    ("merge_execute", "Execute an existing owner authorization, after fresh verification", "request_id", "string"),
    ("merge_result", "Read execution state and any signed merge receipt", "request_id", "string"),
)


class Adapter:
    def __init__(self, origin, token, client=None):
        u = urlsplit(origin)
        if (u.scheme != "https" or not u.hostname or u.username or u.password
                or u.path or u.query or u.fragment):
            raise ValueError("expected a trusted HTTPS service origin")
        self.origin, self.token = origin, token
        self.client = client or httpx.Client(timeout=600, follow_redirects=False, trust_env=False)

    def dispatch(self, message):
        method = message.get("method")
        if method == "initialize":
            return {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}},
                    "serverInfo": {"name": "agents-shipgate-owner-approval", "version": "0.1.0"}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": [{"name": name, "description": description,
                               "inputSchema": {"type": "object", "properties": {key: {"type": kind}},
                                               "required": [key], "additionalProperties": False}}
                              for name, description, key, kind in TOOLS]}
        if method != "tools/call":
            raise ValueError("unsupported method")
        return self.call(message.get("params") or {})

    def call(self, params):
        name, args = params.get("name"), params.get("arguments") or {}
        spec = next((t for t in TOOLS if t[0] == name), None)
        if spec is None or set(args) != {spec[2]}:
            raise ValueError("unknown tool or invalid arguments")
        import re
        value = args[spec[2]]
        if name == "review_prepare":
            if type(value) is not int or value <= 0:
                raise ValueError("invalid PR")
            path, method, body = "/agent/requests", "POST", {"pr": value}
        else:
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError("invalid request ID")
            path, method, body = "/agent/requests/" + value, "GET", None
            if name == "merge_execute":
                path, method, body = path + "/execute", "POST", {}
        response = self.client.request(method, self.origin + path, json=body,
                                       headers={"Authorization": "Bearer " + self.token})
        if response.status_code not in {200, 409}:
            raise ValueError("approval service unavailable")
        return {"content": [{"type": "text", "text": json.dumps(response.json())}],
                "isError": response.status_code != 200}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--agent-token-file", required=True)
    args = parser.parse_args()
    adapter = Adapter(args.origin, private_file(args.agent_token_file).decode().strip())
    while True:
        line = sys.stdin.buffer.readline(65537)
        if not line:
            return
        if len(line) > 65536:
            return  # Framing is lost. Close the session without parsing an unbounded input.
        identifier = None
        try:
            message = json.loads(line)
            identifier = message.get("id")
            if identifier is None:
                continue
            result = adapter.dispatch(message)
            reply = {"jsonrpc": "2.0", "id": identifier, "result": result}
        except Exception:
            reply = {"jsonrpc": "2.0", "id": identifier,
                     "error": {"code": -32602, "message": "Request invalid or service unavailable"}}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
