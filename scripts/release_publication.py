#!/usr/bin/env python3
"""Content-addressed handoff and idempotence guard for the publication jobs.

Standard library only, on purpose — see ``scripts/_release_support``. The jobs
that run this are the ones able to mint a PyPI token, so they install no
project code.

Verification and publication run as separate jobs so that expensive, read-only
checking cannot hold write or OIDC permissions, and so an immutable PyPI upload
is never entangled with the steps that decide whether it should happen. That
split introduces a new obligation: the publication job must prove it is
shipping *exactly* the bytes verification approved, not merely an artifact with
the same name.

``manifest`` records every candidate asset with its SHA-256. The verification
job emits the manifest's own digest as a job output; job outputs travel through
GitHub's trusted channel rather than the artifact store, so
``verify-manifest --expected-sha256`` closes the loop:

    job output digest -> manifest bytes -> per-asset digests -> asset bytes

The check is closed-world. Verifying only the *listed* assets would leave an
intact manifest sitting beside an unlisted sdist or executable that a
subsequent ``dist/*`` upload would happily publish, so the directory contents
must equal the manifest exactly, and every entry must be a regular file.

Each release channel (#648) has its own closed asset set, ``CHANNEL_ASSETS``.
``manifest --channel`` refuses any other set and records the channel, and
``verify-manifest --expected-channel`` requires the manifest's channel and set
to be the declared channel's, so a qualified release cannot drop its
qualification artifact and an advisory release cannot carry one. A manifest
with no ``channel`` predates #648 and was written by the qualified path, the
only one there was. ``--require-signatures`` requires the channel's Sigstore
bundles, derived from the same table rather than listed at each call site.

``pypi-state`` answers the question a retry must ask before re-uploading an
immutable version. PyPI uploads cannot be replaced, so "just re-run the job" is
not a recovery procedure — it either fails confusingly or, worse, succeeds
against a version that already holds different bytes. The three states are:

``absent``
    Version not on the index. Publication proceeds.
``published_identical``
    The index holds exactly one file for this version: an unyanked wheel with
    the expected filename and digest. The upload already succeeded; a re-run is
    completing an interrupted transaction, so the publish step is skipped and
    finalisation continues.
``published_divergent``
    Anything else. Always fatal.

That last classification is deliberately strict about *the whole file set*, not
just "our digest appears somewhere". A release that also carries a divergent
sdist, a second wheel, a renamed file, or a yanked record is not the release
this pipeline verified, and treating it as identical would skip the upload and
finalise over it.

``pypi-state --require-published`` asks finalisation's question instead: did
the upload land as exactly this wheel? Only ``published_identical`` passes. The
index lists an upload only after a lag: every release from 1.0.0 to 1.3.0 read
``absent`` 16-20 s after its upload, so ``--absent-retry-seconds`` waits that
out. While the state is ``absent`` the read is repeated, backing off from 10 s
to at most a minute, until the budget is spent. Nothing else is waited out:
``published_divergent``, an unreachable index or a malformed answer is final
on the first read that sees it, and the answer that ends the wait is
classified exactly as above, so waiting never widens what passes.

``pypi-provenance`` asks the question after that (#573): does PyPI hold PEP 740
provenance for this exact wheel, from this workflow? PyPI accepts a publish
attestation only with the upload, and only when its signing identity is the
Trusted Publisher doing the upload, so a pass means the upload carried one
and PyPI verified it. The check reads PyPI's Integrity API and requires a
version-1 provenance object whose every bundle names the GitHub publisher
``--repository`` / ``--workflow`` and, when given, ``--environment`` — PyPI
fills that field from the Trusted Publisher it stores, so a publisher with no
environment fails a required one — and whose every attestation's statement
names this wheel and digest, with at least one of the publish/v1 type. It does
not re-verify the signatures: PyPI did that at upload. For independent
signature verification, ``pypi-attestations verify pypi`` can fetch the wheel
and provenance from PyPI. Only a 404 is waited out,
with the same budget and backoff as ``--require-published``; any other status,
an unreachable endpoint or a malformed answer is final on the read that sees
it.

Every index read refuses redirects and requires the answer to come from the
URL it asked (``_open_exact``). Requiring ``https://`` of the first URL alone
proved nothing while the opener would follow a redirect to any host, plain
http included.

Run from the repo root:

    python scripts/release_publication.py manifest --tag v0.16.0 \\
        --source-commit "$SOURCE_SHA" --wheel dist/agents_shipgate-0.16.0-py3-none-any.whl \\
        --asset dist/agents-shipgate-sbom.json --output dist/candidate-manifest.json
    python scripts/release_publication.py verify-manifest \\
        --manifest dist/candidate-manifest.json --expected-sha256 "$DIGEST"
    python scripts/release_publication.py pypi-state \\
        --wheel dist/agents_shipgate-0.16.0-py3-none-any.whl
    python scripts/release_publication.py pypi-state \\
        --wheel dist/agents_shipgate-0.16.0-py3-none-any.whl \\
        --require-published --absent-retry-seconds 300
    python scripts/release_publication.py pypi-provenance \\
        --wheel-filename agents_shipgate-0.16.0-py3-none-any.whl \\
        --wheel-sha256 "$WHEEL_SHA256" --repository ThreeMoonsLab/agents-shipgate \\
        --workflow release.yml --environment pypi --absent-retry-seconds 300
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

if __package__:
    from scripts._release_support import (
        DISTRIBUTION_NAME,
        SHA256_PATTERN,
        ReleaseError,
        inspect_wheel,
        parse_wheel_filename,
        sha256_file,
    )
else:  # ``python scripts/release_publication.py``
    from _release_support import (
        DISTRIBUTION_NAME,
        SHA256_PATTERN,
        ReleaseError,
        inspect_wheel,
        parse_wheel_filename,
        sha256_file,
    )

DEFAULT_INDEX = "https://pypi.org/pypi"
_NETWORK_TIMEOUT_SECONDS = 30

#: PyPI's PEP 740 Integrity API. ``<project>/<version>/<filename>/provenance``
#: answers 404 until the file has provenance, which it can only gain with its
#: upload.
DEFAULT_INTEGRITY = "https://pypi.org/integrity"
INTEGRITY_MEDIA_TYPE = "application/vnd.pypi.integrity.v1+json"
PUBLISH_ATTESTATION_TYPE = "https://docs.pypi.org/attestations/publish/v1"
_GITHUB_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")

#: How ``--absent-retry-seconds`` backs off between reads of an index that
#: does not list the upload yet. Doubling from 10 s to a 60 s cap reads a
#: 300 s budget eight times.
ABSENT_RETRY_FIRST_DELAY_SECONDS = 10.0
ABSENT_RETRY_MAX_DELAY_SECONDS = 60.0

# Looked up on every call, so the tests can substitute a clock for waiting.
_sleep = time.sleep
_monotonic = time.monotonic


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """Answer a redirect with its own status instead of following it.

    The default handler follows a redirect to any host and from https down to
    plain http, so asserting the scheme of the URL a read starts from proved
    nothing about where the answer came from. Returning no new request makes
    the opener raise ``HTTPError`` with the 3xx status, which every caller
    here already treats as a failed read.
    """

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


#: Every index read goes through this opener, never ``urllib.request.urlopen``.
#: Looked up on every call, so the tests can serve answers without a network.
_OPENER = urllib.request.build_opener(_RefuseRedirects)


def _open_exact(request: urllib.request.Request) -> Any:
    """Open ``request`` and require the answer to come from exactly its URL."""

    response = _OPENER.open(request, timeout=_NETWORK_TIMEOUT_SECONDS)
    served = response.geturl()
    if served != request.full_url:
        # Unreachable while redirects are refused; kept so that a handler
        # added to the opener later cannot quietly widen where answers come from.
        response.close()
        raise ReleaseError(f"{request.full_url} was answered from {served}; refusing it.")
    return response


def _redirect_refused(url: str, exc: urllib.error.HTTPError) -> ReleaseError:
    location = exc.headers.get("Location") if exc.headers is not None else None
    return ReleaseError(
        f"Unable to query {url}: HTTP {exc.code} redirect to {location or '<no location>'} "
        "refused; an index answer must come from the URL that was asked."
    )


QUALIFIED = "qualified"
ADVISORY = "advisory"

#: Each release channel's closed asset set, besides the wheel and the manifest
#: itself (#648). ``scripts/release_channel.py`` reads this table too; it lives
#: here because ``finalize`` fetches only this module and its support file.
CHANNEL_ASSETS: dict[str, frozenset[str]] = {
    QUALIFIED: frozenset(
        {
            "agents-shipgate-sbom.json",
            "provenance.json",
            "safety-qualification.json",
            "safety-qualification.sigstore.json",
        }
    ),
    ADVISORY: frozenset(
        {
            "advisory-statement.json",
            "agents-shipgate-sbom.json",
            "provenance.json",
        }
    ),
}

#: What the release workflow signs besides the wheel, per channel. A
#: qualification artifact carries its own trust root's signature; the advisory
#: statement has no other signer, so the release signs it.
CHANNEL_SIGNED_ASSETS: dict[str, tuple[str, ...]] = {
    QUALIFIED: ("agents-shipgate-sbom.json",),
    ADVISORY: ("agents-shipgate-sbom.json", "advisory-statement.json"),
}


def _assert_channel_asset_set(channel: str, names: set[str]) -> None:
    if channel not in CHANNEL_ASSETS:
        raise ReleaseError(f"Unknown release channel {channel!r}")
    expected = CHANNEL_ASSETS[channel]
    missing = sorted(expected - names)
    unexpected = sorted(names - expected)
    if missing or unexpected:
        detail = []
        if missing:
            detail.append(f"missing {', '.join(missing)}")
        if unexpected:
            detail.append(f"not permitted {', '.join(unexpected)}")
        raise ReleaseError(f"The {channel} release asset set is wrong ({'; '.join(detail)}).")


def signature_bundles(channel: str, wheel_filename: str) -> set[str]:
    """The Sigstore bundles a finished release on ``channel`` must carry."""

    if channel not in CHANNEL_SIGNED_ASSETS:
        raise ReleaseError(f"Unknown release channel {channel!r}")
    return {
        f"{name}.sigstore.json" for name in (wheel_filename, *CHANNEL_SIGNED_ASSETS[channel])
    }


def build_manifest(
    *,
    tag: str,
    source_commit: str,
    wheel_path: Path,
    asset_paths: list[Path],
    output_path: Path,
    channel: str | None = None,
) -> dict[str, Any]:
    """Write a content-addressed record of every asset the release will ship."""

    wheel_name, wheel_version, wheel_sha256 = inspect_wheel(wheel_path)
    if tag != f"v{wheel_version}":
        raise ReleaseError(f"Release tag {tag} does not match wheel version {wheel_version}")

    assets = []
    for path in sorted({*asset_paths, wheel_path}, key=lambda item: item.name):
        if not path.is_file():
            raise ReleaseError(f"Candidate asset not found: {path}")
        assets.append({"filename": path.name, "sha256": sha256_file(path)})
    if channel is not None:
        _assert_channel_asset_set(
            channel, {asset["filename"] for asset in assets} - {wheel_path.name}
        )

    manifest = {
        "release_tag": tag,
        "source_commit": source_commit,
        "distribution": wheel_name,
        "version": wheel_version,
        "wheel_filename": wheel_path.name,
        "wheel_sha256": wheel_sha256,
        "assets": assets,
    }
    if channel is not None:
        manifest["channel"] = channel
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def _assert_closed_world(
    manifest_path: Path,
    base: Path,
    expected: set[str],
    allowed_extra: set[str],
    required_extra: set[str],
) -> None:
    """Reject anything in the candidate directory the manifest does not name.

    ``allowed_extra`` permits a file; ``required_extra`` demands it. The
    distinction matters at the end of the transaction: the signature bundles
    are produced *after* the manifest is sealed, so they cannot be listed in
    it, but a finished release that is missing one — or that carries arbitrary
    bytes under the expected name — is not complete. Permitting without
    requiring let exactly that pass.
    """

    allowed = expected | {manifest_path.name} | allowed_extra | required_extra
    present: set[str] = set()
    for entry in sorted(base.rglob("*")):
        if entry.is_dir():
            continue
        relative = entry.relative_to(base).as_posix()
        if entry.is_symlink() or not entry.is_file():
            raise ReleaseError(f"Candidate handoff contains a non-regular entry: {relative}")
        present.add(relative)

    unexpected = sorted(present - allowed)
    if unexpected:
        raise ReleaseError(
            "Candidate handoff contains files the manifest does not list "
            f"({', '.join(unexpected)}); publication would upload unverified bytes."
        )
    absent = sorted(required_extra - present)
    if absent:
        raise ReleaseError(
            f"Release is missing required assets ({', '.join(absent)}); "
            "the transaction is not complete."
        )


def verify_manifest(
    *,
    manifest_path: Path,
    expected_sha256: str | None = None,
    directory: Path | None = None,
    allowed_extra: set[str] | None = None,
    required_extra: set[str] | None = None,
    expected_channel: str | None = None,
    require_signatures: bool = False,
) -> dict[str, Any]:
    """Re-derive every digest the verification job recorded.

    ``expected_sha256`` is compared whenever it is supplied, including when it
    is an empty or malformed string. A truthiness test here would fail open:
    a missing or redacted job output arrives as ``""`` and the workflow still
    passes ``--expected-sha256 ""``, silently disabling the one binding that
    does not travel through the artifact store.
    """

    if not manifest_path.is_file():
        raise ReleaseError(f"Candidate manifest not found: {manifest_path}")

    if expected_sha256 is not None:
        if not SHA256_PATTERN.fullmatch(expected_sha256):
            raise ReleaseError(
                "Expected manifest digest is not a 64-character lowercase SHA-256 "
                f"({expected_sha256!r}); the verification job output was missing or redacted."
            )
        actual_sha256 = sha256_file(manifest_path)
        if actual_sha256 != expected_sha256:
            raise ReleaseError(
                "Candidate manifest digest does not match the verification job output "
                f"(expected {expected_sha256}, got {actual_sha256}); the artifact handoff was "
                "modified between verification and publication."
            )

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReleaseError(f"Invalid candidate manifest {manifest_path}: {exc}") from exc

    base = directory or manifest_path.parent
    errors: list[str] = []
    listed: set[str] = set()
    for asset in manifest.get("assets", []):
        filename = str(asset.get("filename", ""))
        listed.add(filename)
        path = base / filename
        if not path.is_file():
            errors.append(f"missing asset {filename}")
            continue
        digest = sha256_file(path)
        if digest != asset.get("sha256"):
            errors.append(
                f"{filename} digest {digest} does not match the verified {asset.get('sha256')}"
            )
    if errors:
        raise ReleaseError("Candidate handoff rejected: " + "; ".join(errors))

    required = set(required_extra or set())
    if expected_channel is not None:
        # A manifest with no channel predates #648 and was written by the
        # qualified path, the only one there was.
        recorded = manifest.get("channel", QUALIFIED)
        if recorded != expected_channel:
            raise ReleaseError(
                f"Candidate manifest records the {recorded} channel, but this release was "
                f"declared {expected_channel}."
            )
        wheel_filename = str(manifest.get("wheel_filename", ""))
        if wheel_filename not in listed:
            raise ReleaseError("Candidate manifest does not list its own wheel.")
        _assert_channel_asset_set(expected_channel, listed - {wheel_filename})
        if require_signatures:
            required |= signature_bundles(expected_channel, wheel_filename)
    elif require_signatures:
        raise ReleaseError("Requiring the release signatures needs the declared channel.")

    _assert_closed_world(manifest_path, base, listed, allowed_extra or set(), required)
    return manifest


def _fetch_release_files(distribution: str, version: str, index: str) -> list[dict[str, Any]]:
    url = f"{index.rstrip('/')}/{distribution}/{version}/json"
    if not url.startswith("https://"):
        raise ReleaseError(f"Index URL must use HTTPS: {url}")
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with _open_exact(request) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return []
        if 300 <= exc.code < 400:
            # Not "absent" either: an answer from elsewhere is no answer.
            raise _redirect_refused(url, exc) from exc
        raise ReleaseError(f"Unable to query {url}: HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeError) as exc:
        # Deliberately not treated as "absent": an unreachable index must not
        # be read as permission to upload.
        raise ReleaseError(f"Unable to query {url}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ReleaseError(f"Malformed index response for {url}")
    files = payload.get("urls", [])
    if not isinstance(files, list) or not all(isinstance(item, dict) for item in files):
        raise ReleaseError(f"Malformed index file list for {url}")
    return files


def _classify_published(
    files: list[dict[str, Any]], *, wheel_filename: str, wheel_sha256: str
) -> str:
    """Require the index to hold exactly the one file this pipeline publishes."""

    if len(files) != 1:
        return "published_divergent"
    record = files[0]
    digests = record.get("digests")
    if not isinstance(digests, dict):
        return "published_divergent"
    matches = (
        str(record.get("filename", "")) == wheel_filename
        and str(record.get("packagetype", "")) == "bdist_wheel"
        and str(digests.get("sha256", "")) == wheel_sha256
        and record.get("yanked") is not True
    )
    return "published_identical" if matches else "published_divergent"


def pypi_state(*, wheel_path: Path, index: str = DEFAULT_INDEX) -> dict[str, Any]:
    """Classify whether this exact wheel — and nothing else — is on the index."""

    distribution, version, wheel_sha256 = inspect_wheel(wheel_path)
    files = _fetch_release_files(distribution, version, index)
    if not files:
        state = "absent"
    else:
        state = _classify_published(
            files, wheel_filename=wheel_path.name, wheel_sha256=wheel_sha256
        )

    if state == "published_divergent":
        raise ReleaseError(
            f"{distribution} {version} is already on the index, but not as the single "
            f"unyanked wheel {wheel_path.name} with digest {wheel_sha256}. PyPI uploads are "
            "immutable, so this tag cannot be republished. Cut a new version; see "
            "docs/release-runbook.md for the recovery procedure."
        )
    return {
        "state": state,
        "distribution": distribution,
        "version": version,
        "wheel_sha256": wheel_sha256,
        "should_publish": state == "absent",
    }


def require_published(
    *, wheel_path: Path, absent_retry_seconds: float, index: str = DEFAULT_INDEX
) -> dict[str, Any]:
    """Require this exact wheel on the index, waiting out a listing that lags.

    For finalisation, after the upload. Every read is ``pypi_state``, so a
    pass is its ``published_identical`` and nothing looser. Only ``absent`` is
    read again, with backoff, until ``absent_retry_seconds`` have passed since
    the first read; with ``0`` there is one read. ``published_divergent``, an
    unreachable index or a malformed answer raises from the read that sees it,
    so none of them waits.
    """

    if not 0 <= absent_retry_seconds < float("inf"):
        raise ReleaseError(
            "The absent retry budget must be a finite, non-negative number of seconds, "
            f"not {absent_retry_seconds!r}."
        )
    started = _monotonic()
    deadline = started + absent_retry_seconds
    delay = ABSENT_RETRY_FIRST_DELAY_SECONDS
    reads = 0
    while True:
        result = pypi_state(wheel_path=wheel_path, index=index)
        reads += 1
        now = _monotonic()
        elapsed = f"{now - started:.0f} s"
        subject = f"{result['distribution']} {result['version']}"
        if result["state"] == "published_identical":
            if reads > 1:
                # Recorded in the log so the budget can be re-derived from
                # measured lag rather than guessed.
                sys.stderr.write(f"The index listed {subject} on read {reads}, at {elapsed}.\n")
            return result
        if result["state"] != "absent":
            # ``pypi_state`` raises on ``published_divergent`` itself; this
            # keeps any other state from being mistaken for one to wait on.
            raise ReleaseError(f"Unexpected index state {result['state']!r} for {subject}.")
        remaining = deadline - now
        if remaining <= 0:
            raise ReleaseError(
                f"{subject} is still absent from the index after {elapsed} and {reads} "
                f"read(s). Finalisation requires the single unyanked wheel {wheel_path.name} "
                f"with digest {result['wheel_sha256']}. The index can lag an upload; see "
                "docs/release-runbook.md § Recovery before re-running."
            )
        pause = min(delay, remaining)
        sys.stderr.write(
            f"{subject} is absent from the index on read {reads}, at {elapsed}; "
            f"reading again in {pause:.0f} s.\n"
        )
        _sleep(pause)
        delay = min(delay * 2, ABSENT_RETRY_MAX_DELAY_SECONDS)


def _fetch_provenance(url: str) -> dict[str, Any] | None:
    """One read of the Integrity API: the provenance object, or ``None`` on 404.

    A 404 is the only answer lag explains — PyPI answers it both before it
    lists the file and for a file with no provenance — so it is the only one
    returned rather than raised. Every other status, including 403 (PyPI has
    attestations switched off), is an error here.
    """

    if not url.startswith("https://"):
        raise ReleaseError(f"Integrity URL must use HTTPS: {url}")
    request = urllib.request.Request(url, headers={"Accept": INTEGRITY_MEDIA_TYPE})
    try:
        with _open_exact(request) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        if 300 <= exc.code < 400:
            raise _redirect_refused(url, exc) from exc
        raise ReleaseError(f"Unable to query {url}: HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeError) as exc:
        raise ReleaseError(f"Unable to query {url}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ReleaseError(f"Malformed provenance response for {url}")
    return payload


def _require_publisher(
    publisher: object,
    *,
    repository: str,
    workflow: str,
    environment: str | None,
    where: str,
) -> dict[str, Any]:
    if not isinstance(publisher, dict):
        raise ReleaseError(f"{where} names no publisher.")
    kind = publisher.get("kind")
    if kind != "GitHub":
        raise ReleaseError(f"{where} was published by a {kind!r} Trusted Publisher, not GitHub.")
    named_repository = publisher.get("repository")
    # GitHub resolves owner and repository names without regard to case.
    if (
        not isinstance(named_repository, str)
        or named_repository.casefold() != repository.casefold()
    ):
        raise ReleaseError(f"{where} names repository {named_repository!r}, not {repository!r}.")
    named_workflow = publisher.get("workflow")
    if named_workflow != workflow:
        raise ReleaseError(f"{where} names workflow {named_workflow!r}, not {workflow!r}.")
    named_environment = publisher.get("environment")
    # PyPI fills this from its Trusted Publisher configuration. Require that
    # the publisher is scoped to the requested environment. The repository
    # owner verifies the environment's GitHub protection rules separately.
    if environment is not None and (
        not isinstance(named_environment, str)
        or named_environment.casefold() != environment.casefold()
    ):
        raise ReleaseError(
            f"{where} names environment {named_environment!r}, not {environment!r}; "
            "PyPI's Trusted Publisher must be scoped to it."
        )
    return publisher


def _attestation_statement(attestation: object, *, where: str) -> dict[str, Any]:
    """The in-toto statement an attestation signs, decoded from its envelope."""

    envelope = attestation.get("envelope") if isinstance(attestation, dict) else None
    encoded = envelope.get("statement") if isinstance(envelope, dict) else None
    if not isinstance(encoded, str):
        raise ReleaseError(f"{where} carries no statement.")
    try:
        statement = json.loads(base64.b64decode(encoded).decode("utf-8"))
    except (binascii.Error, ValueError) as exc:
        # `UnicodeDecodeError` and `json.JSONDecodeError` are `ValueError`s.
        raise ReleaseError(f"{where} carries a statement that does not decode: {exc}") from exc
    if not isinstance(statement, dict):
        raise ReleaseError(f"{where} carries a statement that is not an object.")
    return statement


def _require_attestation_subject(
    statement: dict[str, Any],
    *,
    wheel_filename: str,
    wheel_sha256: str,
    where: str,
) -> None:
    """Require every subject in a statement to identify the verified wheel."""

    subjects = statement.get("subject")
    if not isinstance(subjects, list) or not subjects:
        raise ReleaseError(f"{where} names no subject.")
    for item in subjects:
        digests = item.get("digest") if isinstance(item, dict) else None
        named = item.get("name") if isinstance(item, dict) else None
        digest = digests.get("sha256") if isinstance(digests, dict) else None
        if named != wheel_filename or digest != wheel_sha256:
            raise ReleaseError(
                f"{where} is about {named!r} with sha256 {digest!r}, not "
                f"{wheel_filename} with sha256 {wheel_sha256}."
            )


def _require_environment_name(environment: str | None) -> None:
    """``None`` requires nothing; anything else must name an environment.

    An empty value would otherwise require an *empty* environment, which is
    the one answer meaning no environment gated the upload.
    """

    if environment is not None and not environment.strip():
        raise ReleaseError(
            f"Environment must name a GitHub environment, not {environment!r}; "
            "omit it to require none."
        )


def check_provenance(
    provenance: dict[str, Any],
    *,
    wheel_filename: str,
    wheel_sha256: str,
    repository: str,
    workflow: str,
    environment: str | None = None,
) -> dict[str, Any]:
    """Require provenance that ties exactly this wheel to this workflow.

    Closed over what it reads: every bundle must name the expected publisher
    and every attestation must be about this file. PyPI accepts attestations
    only from the publisher doing the upload, so a bundle naming anything else
    is not lag or noise; it means someone else uploaded this file.
    """

    _require_environment_name(environment)
    subject = f"Provenance for {wheel_filename}"
    version = provenance.get("version")
    if type(version) is not int or version != 1:
        raise ReleaseError(
            f"{subject} has version {version!r}; only version 1 is understood."
        )
    bundles = provenance.get("attestation_bundles")
    if not isinstance(bundles, list) or not bundles:
        raise ReleaseError(f"{subject} lists no attestation bundles.")
    publishers: list[dict[str, Any]] = []
    publish_attestations = 0
    for bundle_number, bundle in enumerate(bundles, start=1):
        where = f"{subject}, bundle {bundle_number},"
        if not isinstance(bundle, dict):
            raise ReleaseError(f"{where} is not an object.")
        publishers.append(
            _require_publisher(
                bundle.get("publisher"),
                repository=repository,
                workflow=workflow,
                environment=environment,
                where=where,
            )
        )
        attestations = bundle.get("attestations")
        if not isinstance(attestations, list) or not attestations:
            raise ReleaseError(f"{where} holds no attestations.")
        for attestation_number, attestation in enumerate(attestations, start=1):
            at = f"{subject}, bundle {bundle_number} attestation {attestation_number},"
            statement = _attestation_statement(attestation, where=at)
            _require_attestation_subject(
                statement,
                wheel_filename=wheel_filename,
                wheel_sha256=wheel_sha256,
                where=at,
            )
            if statement.get("predicateType") == PUBLISH_ATTESTATION_TYPE:
                publish_attestations += 1
    if not publish_attestations:
        raise ReleaseError(f"{subject} holds no {PUBLISH_ATTESTATION_TYPE} attestation.")
    environments = sorted({str(item.get("environment") or "") for item in publishers})
    return {
        "bundles": len(bundles),
        "publish_attestations": publish_attestations,
        "environment": ", ".join(name for name in environments if name) or None,
    }


def require_provenance(
    *,
    wheel_filename: str,
    wheel_sha256: str,
    repository: str,
    workflow: str,
    environment: str | None = None,
    absent_retry_seconds: float = 0,
    integrity: str = DEFAULT_INTEGRITY,
) -> dict[str, Any]:
    """Require PEP 740 provenance for this wheel, waiting out a 404 that lags.

    Shaped like ``require_published``: a 404 is read again, with the same
    backoff, until ``absent_retry_seconds`` have passed since the first read;
    with ``0`` there is one read. Anything else is final on the read that sees
    it — a provenance object that does not pass ``check_provenance``, another
    HTTP status, an unreachable endpoint or a malformed answer.
    """

    # Compared whenever given, as `verify_manifest` compares its digest: a
    # missing or redacted job output arrives as "" and must not pass as one.
    if not SHA256_PATTERN.fullmatch(wheel_sha256):
        raise ReleaseError(
            f"Expected wheel digest is not a 64-character lowercase SHA-256 ({wheel_sha256!r}); "
            "the verification job output was missing or redacted."
        )
    if not _GITHUB_REPOSITORY.fullmatch(repository):
        raise ReleaseError(f"Repository must be owner/name, not {repository!r}.")
    if not workflow or "/" in workflow:
        raise ReleaseError(f"Workflow must be a bare workflow filename, not {workflow!r}.")
    _require_environment_name(environment)
    if not 0 <= absent_retry_seconds < float("inf"):
        raise ReleaseError(
            "The absent retry budget must be a finite, non-negative number of seconds, "
            f"not {absent_retry_seconds!r}."
        )
    distribution, version, _build, _tags = parse_wheel_filename(wheel_filename)
    if distribution != DISTRIBUTION_NAME:
        raise ReleaseError(f"{wheel_filename} is not an {DISTRIBUTION_NAME} wheel.")
    url = f"{integrity.rstrip('/')}/{distribution}/{version}/{wheel_filename}/provenance"

    started = _monotonic()
    deadline = started + absent_retry_seconds
    delay = ABSENT_RETRY_FIRST_DELAY_SECONDS
    reads = 0
    while True:
        provenance = _fetch_provenance(url)
        reads += 1
        now = _monotonic()
        elapsed = f"{now - started:.0f} s"
        if provenance is not None:
            result = check_provenance(
                provenance,
                wheel_filename=wheel_filename,
                wheel_sha256=wheel_sha256,
                repository=repository,
                workflow=workflow,
                environment=environment,
            )
            if reads > 1:
                # Logged so the budget can be re-derived from measured lag.
                sys.stderr.write(
                    f"PyPI served provenance for {wheel_filename} on read {reads}, at {elapsed}.\n"
                )
            return {**result, "url": url, "reads": reads}
        remaining = deadline - now
        if remaining <= 0:
            raise ReleaseError(
                f"PyPI still serves no provenance for {wheel_filename} after {elapsed} and "
                f"{reads} read(s) of {url}. PyPI accepts an attestation only with the upload, "
                "so if the upload carried none this version never will; see "
                "docs/release-runbook.md § Publication succeeded, provenance check failed."
            )
        pause = min(delay, remaining)
        sys.stderr.write(
            f"PyPI serves no provenance for {wheel_filename} on read {reads}, at {elapsed}; "
            f"reading again in {pause:.0f} s.\n"
        )
        _sleep(pause)
        delay = min(delay * 2, ABSENT_RETRY_MAX_DELAY_SECONDS)


def _emit_github_output(values: dict[str, Any], output_path: str | None) -> None:
    if not output_path:
        return
    with Path(output_path).open("a", encoding="utf-8") as handle:
        for key, value in values.items():
            handle.write(f"{key}={value}\n")


def _retry_seconds(value: str) -> int:
    try:
        seconds = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number of seconds: {value!r}") from None
    if seconds < 0:
        raise argparse.ArgumentTypeError(f"must not be negative: {value!r}")
    return seconds


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Content-addressed release handoff and publication idempotence guard."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    manifest = subparsers.add_parser("manifest", help="record candidate assets and digests")
    manifest.add_argument("--tag", required=True)
    manifest.add_argument("--source-commit", required=True)
    manifest.add_argument("--wheel", type=Path, required=True)
    manifest.add_argument("--asset", type=Path, action="append", default=[])
    manifest.add_argument(
        "--channel",
        choices=sorted(CHANNEL_ASSETS),
        help="record the release channel and refuse any asset set but its own",
    )
    manifest.add_argument("--output", type=Path, required=True)

    verify = subparsers.add_parser("verify-manifest", help="re-derive the handoff digests")
    verify.add_argument("--manifest", type=Path, required=True)
    verify.add_argument(
        "--expected-sha256",
        required=True,
        help=(
            "manifest digest from the verification job output; required so a missing "
            "or redacted value cannot silently skip the binding"
        ),
    )
    verify.add_argument(
        "--expected-channel",
        required=True,
        choices=sorted(CHANNEL_ASSETS),
        help=(
            "the channel the release was declared; the manifest must record it and "
            "list exactly its asset set"
        ),
    )
    verify.add_argument(
        "--require-signatures",
        action="store_true",
        help=(
            "require the Sigstore bundles the declared channel signs, for the "
            "final asset set of a finished release"
        ),
    )
    verify.add_argument("--directory", type=Path)
    verify.add_argument(
        "--allow",
        action="append",
        default=[],
        metavar="FILENAME",
        help=(
            "additionally permit this filename in the directory; for signature "
            "bundles produced after the manifest was sealed"
        ),
    )
    verify.add_argument(
        "--require",
        action="append",
        default=[],
        metavar="FILENAME",
        help=(
            "additionally require this filename to be present; use for the "
            "final asset set, where a missing signature bundle means the "
            "transaction did not complete"
        ),
    )

    state = subparsers.add_parser("pypi-state", help="classify the index state for this wheel")
    state.add_argument("--wheel", type=Path, required=True)
    state.add_argument("--index", default=DEFAULT_INDEX)
    state.add_argument("--github-output", help="append should_publish/state here")
    state.add_argument(
        "--require-published",
        action="store_true",
        help=(
            "fail unless the index holds exactly this wheel (published_identical); "
            "for finalisation, after the upload"
        ),
    )
    state.add_argument(
        "--absent-retry-seconds",
        type=_retry_seconds,
        metavar="SECONDS",
        help=(
            "with --require-published, read the index again while it is still absent, "
            "backing off, for at most SECONDS; no other state is waited out"
        ),
    )

    provenance = subparsers.add_parser(
        "pypi-provenance",
        help="require PyPI's PEP 740 provenance for the published wheel",
    )
    provenance.add_argument("--wheel-filename", required=True)
    provenance.add_argument(
        "--wheel-sha256",
        required=True,
        help="the digest verification approved; every attestation must name it",
    )
    provenance.add_argument("--repository", required=True, help="the GitHub repository, owner/name")
    provenance.add_argument(
        "--workflow", required=True, help="the publishing workflow's filename, e.g. release.yml"
    )
    provenance.add_argument(
        "--environment",
        help=(
            "require the publisher to name this GitHub environment; one that names "
            "none fails"
        ),
    )
    provenance.add_argument("--integrity", default=DEFAULT_INTEGRITY)
    provenance.add_argument(
        "--absent-retry-seconds",
        type=_retry_seconds,
        default=0,
        metavar="SECONDS",
        help=(
            "read again while PyPI answers 404, backing off, for at most SECONDS; "
            "no other answer is waited out"
        ),
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if (
        args.command == "pypi-state"
        and args.absent_retry_seconds is not None
        and not args.require_published
    ):
        # Waiting is only meaningful when `absent` is a failure. Where it is
        # the answer that permits an upload (`stage`), a wait would only
        # delay it.
        parser.error("--absent-retry-seconds requires --require-published")
    try:
        if args.command == "manifest":
            manifest = build_manifest(
                tag=args.tag,
                source_commit=args.source_commit,
                wheel_path=args.wheel,
                asset_paths=list(args.asset),
                output_path=args.output,
                channel=args.channel,
            )
            digest = sha256_file(args.output)
            sys.stdout.write(
                f"OK: candidate manifest for {manifest['release_tag']} lists "
                f"{len(manifest['assets'])} assets; manifest sha256 {digest}.\n"
            )
        elif args.command == "verify-manifest":
            manifest = verify_manifest(
                manifest_path=args.manifest,
                expected_sha256=args.expected_sha256,
                directory=args.directory,
                allowed_extra=set(args.allow),
                required_extra=set(args.require),
                expected_channel=args.expected_channel,
                require_signatures=args.require_signatures,
            )
            sys.stdout.write(
                f"OK: all {len(manifest['assets'])} candidate assets match the verified digests.\n"
            )
        elif args.command == "pypi-provenance":
            result = require_provenance(
                wheel_filename=args.wheel_filename,
                wheel_sha256=args.wheel_sha256,
                repository=args.repository,
                workflow=args.workflow,
                environment=args.environment,
                absent_retry_seconds=args.absent_retry_seconds,
                integrity=args.integrity,
            )
            sys.stdout.write(
                f"OK: PyPI holds PEP 740 provenance for {args.wheel_filename}: "
                f"{result['publish_attestations']} publish attestation(s) in "
                f"{result['bundles']} bundle(s) from the GitHub Trusted Publisher "
                f"{args.repository}, workflow {args.workflow}, environment "
                f"{result['environment'] or '(none named)'}; {result['url']}\n"
            )
        else:
            if args.require_published:
                result = require_published(
                    wheel_path=args.wheel,
                    absent_retry_seconds=args.absent_retry_seconds or 0,
                    index=args.index,
                )
            else:
                result = pypi_state(wheel_path=args.wheel, index=args.index)
            _emit_github_output(
                {
                    "state": result["state"],
                    "should_publish": str(result["should_publish"]).lower(),
                },
                args.github_output,
            )
            sys.stdout.write(
                f"OK: {result['distribution']} {result['version']} index state "
                f"is {result['state']}; should_publish={result['should_publish']}.\n"
            )
    except (ReleaseError, OSError, ValueError) as exc:
        sys.stderr.write(f"Release publication error: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
