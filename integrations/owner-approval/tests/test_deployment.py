"""Load the deployed service configuration without external credentials or effects."""

import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from fastapi.testclient import TestClient
from test_approval import policy

from shipgate_owner_approval.main import load, private_file


def private(path, content):
    path.write_bytes(content)
    path.chmod(0o600)
    return str(path)


def test_deployed_configuration_starts_with_only_agent_request_authority(tmp_path):
    signing = ed25519.Ed25519PrivateKey.generate()
    github = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    def pem(key):
        return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption())
    config = {
        "policy": policy().model_dump(mode="json"), "data_directory": str(tmp_path / "state"),
        "engine_python": "/opt/trusted-engine/bin/python", "git": "/usr/bin/git",
        "github_app_id": 1, "installation_id": 2,
        "github_app_key_file": private(tmp_path / "app.pem", pem(github)),
        "signing_key_file": private(tmp_path / "signing.pem", pem(signing)),
        "agent_token_file": private(tmp_path / "agent-token", b"test-only-token-" + b"x"*43),
    }
    path = private(tmp_path / "config.json", json.dumps(config).encode())
    with TestClient(load(path), base_url=policy().origin) as client:
        assert client.get("/identity").json()["owner_id"] == policy().owner_id
        assert client.get("/identity").json()["approval_ttl_seconds"] == policy().approval_ttl_seconds
        assert client.get("/").status_code == 200
        assert client.get("/app.js").status_code == 200
        assert client.post("/agent/requests", json={"pr": 1}).status_code == 409
        assert client.post("/human/options", headers={"Origin": policy().origin},
                           json={"action": "register", "enrollment_secret": "wrong"}).status_code == 409
    assert (tmp_path / "state").stat().st_mode & 0o077 == 0
    config["agent_token_file"] = private(tmp_path / "short-token", b"too-short")
    private(Path(path), json.dumps(config).encode())
    with pytest.raises(ValueError, match="256 bits"):
        load(path)


def test_secret_reader_refuses_public_or_redirected_files(tmp_path):
    secret = tmp_path / "secret"
    private(secret, b"fixture-only")
    assert private_file(str(secret)) == b"fixture-only"
    secret.chmod(0o644)
    with pytest.raises(ValueError, match="service-owned"):
        private_file(str(secret))
    secret.chmod(0o600)
    link = tmp_path / "link"
    link.symlink_to(secret)
    with pytest.raises(ValueError, match="absolute regular-file"):
        private_file(str(link))
    with pytest.raises(ValueError, match="absolute regular-file"):
        private_file("relative-secret")
