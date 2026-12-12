"""An advisory link between two independent comparisons of a mixed change (#1151)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from agents_shipgate.cli.verify.changed_inputs import (
    comparison_changed_inputs,
    comparison_changed_paths,
)
from agents_shipgate.core.boundary_registry import (
    host_config_adapters_for_path,
    is_github_workflow_path,
)
from agents_shipgate.core.errors import ConfigError
from agents_shipgate.core.unread_inputs import ChangedInputs

if TYPE_CHECKING:
    from agents_shipgate.schemas.diff import ApplicationNotice, HostNotice

# Do not turn a host diff into a second application scan. Look for positive
# discovery signals in changed files only. Silence is never a coverage claim.
_MAX_FILES = 64
_MAX_BYTES = 2_000_000


def _host(path: str) -> bool:
    return is_github_workflow_path(path) or bool(host_config_adapters_for_path(path))


def _blobs(inputs: ChangedInputs, side: str, files: list[str]) -> Iterator[tuple[str, bytes]]:
    # The input reader caps each file at 1 MiB. Never materialize a full
    # 64-file batch to answer this hint, and stop at the first signal.
    remaining = _MAX_BYTES
    for start in range(0, min(len(files), _MAX_FILES), 4):
        for path, blob in inputs.read(side, files[start:start + 4]).items():
            remaining -= len(blob)
            if remaining < 0:
                return
            yield path, blob


def _application(inputs: ChangedInputs) -> bool:
    from agents_shipgate.cli.discovery.signals import _is_test_path, application_frameworks
    from agents_shipgate.core.python_source import decode_python_source

    files = [p for p in inputs.paths or () if p.endswith(".py") and not _is_test_path(p)]
    for side in ("head", "base"):
        for path, blob in _blobs(inputs, side, files):
            try:
                source = decode_python_source(blob)
            except UnicodeError:
                continue
            if application_frameworks(path, source) & {"openai_agents_sdk", "google_adk"}:
                return True
    return False


def application_notice(
    workspace: Path, base: str, head: str | None, *, worktree: bool, inputs: ChangedInputs | None = None,
) -> ApplicationNotice | None:
    """Link only to a pair of commits that actually represents the change."""
    try:
        inputs = inputs or comparison_changed_inputs(workspace, base, None if worktree else head)
        if not any(map(_host, inputs.paths or ())) or not _application(inputs):
            return None
        message = "Application code also changed. Host mode does not compare it."
        if worktree and (not head or comparison_changed_paths(workspace, head, None)):
            return {
                "mode": "application",
                "message": message + " Commit the working tree changes before running diff --application.",
                "command": None,
            }
        if head:
            return {
                "mode": "application",
                "message": message,
                "command": f"agents-shipgate diff --application --base {base} --head {head}",
            }
    except (ConfigError, OSError, ValueError, RecursionError):
        # A best-effort advisory must not change the primary result.
        return None
    return None


def host_notice(workspace: Path, base: str, head: str, *, derived: bool) -> HostNotice | None:
    inputs = comparison_changed_inputs(workspace, base, head)
    if not any(map(_host, inputs.paths or ())):
        return None
    try:
        if not derived and not _application(inputs):
            return None
    except (ConfigError, OSError, ValueError, RecursionError):
        return None
    return {
        "mode": "host",
        "message": "Host configuration also changed. Application mode does not compare it.",
        "command": f"agents-shipgate diff --base {base} --head {head}",
    }


def notice_line(notice: Any) -> str:
    if not notice:
        return ""
    command = notice["command"]
    return notice["message"] + (f" `{command}`" if command else "")


def comment_notice(workspace: Path, comparison: Any) -> str:
    if comparison is None or comparison.head_kind != "commit":
        return ""
    if not comparison.base_commit or not comparison.head_commit:
        return ""
    return notice_line(application_notice(
        workspace, comparison.base_commit, comparison.head_commit, worktree=False,
    ))
