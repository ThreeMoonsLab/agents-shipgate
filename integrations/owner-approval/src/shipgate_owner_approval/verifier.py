"""Trusted installed engine over service-owned checkouts. Never run PR code or hooks."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from .models import Policy, Refused


class Verifier:
    def __init__(self, policy: Policy, python: Path, data: Path, git: Path):
        self.policy, self.python, self.data, self.git = policy, python, data, git
        self.helper = Path(__file__).with_name("engine_reader.py")
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(data), "LANG": "C.UTF-8",
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "https",
                    "GIT_NO_REPLACE_OBJECTS": "1", "AGENTS_SHIPGATE_AGENT_MODE": "1"}

    def run(self, argv, cwd, timeout=180):
        try:
            result = subprocess.run([str(x) for x in argv], cwd=cwd, env=self.env,
                                    capture_output=True, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise Refused("trusted_command_failed") from None
        if result.returncode != 0:
            raise Refused("trusted_command_failed")
        return result.stdout.decode()

    def _checkout_root(self, observed: dict) -> Path:
        root = self.data / "checkouts" / (observed["head_sha"] + "-" + observed["base_sha"])
        root.mkdir(parents=True, exist_ok=True)
        # One checkout serves a request's preparation and its execution. Every
        # other one is a finished or abandoned range, and each holds a full fetch.
        for other in root.parent.iterdir():
            if other != root:
                shutil.rmtree(other, ignore_errors=True)
        return root

    def check(self, observed: dict) -> dict:
        if not all(re.fullmatch(r"[0-9a-f]{40}", observed.get(k, ""))
                   for k in ("head_sha", "head_tree", "base_sha")):
            raise Refused("invalid_verification_subject")
        if self.run([self.python, "-I", self.helper, "identity"], self.data).strip() != self.policy.engine_id:
            raise Refused("trusted_engine_changed")
        root = self._checkout_root(observed)
        if self.python.resolve().is_relative_to(root):
            raise Refused("engine_inside_candidate")
        git = [self.git, "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=never"]
        url = "https://github.com/" + self.policy.repository + ".git"
        if not (root / ".git").exists():
            self.run([*git, "init", "--quiet"], root)
            self.run([*git, "remote", "add", "origin", url], root)
        self.run([*git, "fetch", "--no-tags", "origin", observed["base_sha"], observed["head_sha"]], root)
        # V1 has no safe interpretation for a candidate link to service-owned
        # files, or for an unmaterialized submodule. Refuse before any checkout
        # or parser sees candidate bytes. Inspect both comparison sides.
        for commit in (observed["base_sha"], observed["head_sha"]):
            listing = self.run([*git, "ls-tree", "-r", "-z", commit], root)
            if any(record.split(" ", 1)[0] in {"120000", "160000"}
                   for record in listing.split("\0") if record):
                raise Refused("symlinks_or_submodules_not_supported")
        self.run([*git, "checkout", "--detach", "--force", observed["head_sha"]], root)
        # Only our installed interpreter and engine are executed, never ./shipgate from the PR.
        common = [self.python, "-I", "-m", "agents_shipgate"]
        flags = ["--workspace", root, "--base", observed["base_sha"], "--head", observed["head_sha"]]
        boundary = self.run([*common, "check", "--agent", "codex", *flags,
                             "--format", "agent-boundary-json"], self.data)
        self.run([*common, "verify", *flags, "--config", root / "shipgate.yaml",
                  "--ci-mode", "advisory", "--format", "json", "--no-plugins"], self.data)
        evidence = json.loads(self.run([self.python, "-I", self.helper, root], self.data))
        evidence["boundary"] = json.loads(boundary)
        subject = evidence["identity"]["subject"]["git"]
        if (subject["snapshot_kind"] != "committed_tree"
                or subject["source_head_commit_sha"] != observed["head_sha"]
                or subject["head_tree_sha"] != observed["head_tree"]
                or subject["base_commit_sha"] != observed["base_sha"]
                or subject["worktree_overlay_sha256"] is not None
                or subject["repository_id"].lower() != ("github.com/" + self.policy.repository).lower()):
            raise Refused("verifier_subject_mismatch")
        if evidence["identity"]["inputs"]["options"].get("plugins_enabled") is not False:
            raise Refused("plugins_must_be_disabled")
        # Guard against deployment updates while checks were running.
        if self.run([self.python, "-I", self.helper, "identity"], self.data).strip() != self.policy.engine_id:
            raise Refused("trusted_engine_changed")
        return evidence
