"""Host-administered service entry point. Configuration never comes from a PR."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import uvicorn
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .github import GitHub
from .models import Policy
from .service import Service
from .store import Store
from .verifier import Verifier
from .web import create_app


def private_file(path: str) -> bytes:
    p = Path(path)
    if not p.is_absolute() or p.is_symlink():
        raise ValueError("configuration and secrets require absolute regular-file paths")
    metadata = p.stat()
    if not p.is_file() or metadata.st_mode & 0o077 or metadata.st_uid != os.getuid():
        raise ValueError("configuration and secrets must be service-owned with mode 0600")
    return p.read_bytes()


def load(config_path: str):
    config = json.loads(private_file(config_path))
    policy = Policy.model_validate(config["policy"])
    data = Path(config["data_directory"])
    if not data.is_absolute() or data.is_symlink():
        raise ValueError("data directory must be an absolute service-owned path")
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    if data.stat().st_mode & 0o077 or data.stat().st_uid != os.getuid():
        raise ValueError("data directory must be private to the service account")
    key = serialization.load_pem_private_key(private_file(config["signing_key_file"]), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("decision signing requires Ed25519")
    token = private_file(config["agent_token_file"]).decode().strip()
    if len(token) < 43:
        raise ValueError("agent token needs at least 256 bits of random entropy")
    secret = private_file(config["enrollment_secret_file"]).decode().strip() if config.get("enrollment_secret_file") else None
    if secret is not None and len(secret) < 43:
        raise ValueError("enrollment secret needs at least 256 bits of random entropy")
    python, git = Path(config["engine_python"]), Path(config.get("git", "/usr/bin/git"))
    if not python.is_absolute() or not git.is_absolute():
        raise ValueError("trusted executables need absolute paths")
    github = GitHub(policy, config["github_app_id"], config["installation_id"],
                    private_file(config["github_app_key_file"]))
    service = Service(policy, Store(data / "ledger.sqlite"), github,
                      Verifier(policy, python, data, git), key, secret)
    return create_app(service, token)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    os.umask(0o077)
    # TLS terminates at the administrator's HTTPS proxy. One service process per ledger.
    uvicorn.run(load(args.config), host="127.0.0.1", port=args.port,
                proxy_headers=False, access_log=False, workers=1)


if __name__ == "__main__":
    main()
