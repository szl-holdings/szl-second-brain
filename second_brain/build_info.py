"""Fail-closed, source-bound runtime identity for the public Space.

The deployment surface must provide its source binding explicitly.  This module
never infers a commit from a working tree (Hugging Face images do not contain
one), and it never claims provider deployment parity or readiness.
"""
from __future__ import annotations

import os
import re
from typing import Final

from second_brain import __version__

SOURCE_REPOSITORY: Final[str] = "szl-holdings/szl-second-brain"
TARGET_SPACE: Final[str] = "SZLHOLDINGS/szl-second-brain"
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class BuildInfoUnavailable(ValueError):
    """Raised when the publisher did not provide a valid source binding."""


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise BuildInfoUnavailable(f"{name} missing")
    return value


def build_info() -> dict[str, object]:
    """Return an observation-only source binding or fail closed.

    SZL_SOURCE_COMMIT, SZL_SOURCE_REPOSITORY and SZL_TARGET_SPACE are injected
    by the exact-source publisher.  The manifest digest is optional while the
    publisher migration is in progress, but malformed values are rejected.
    """
    source_commit = _required("SZL_SOURCE_COMMIT")
    repository = _required("SZL_SOURCE_REPOSITORY")
    target_space = _required("SZL_TARGET_SPACE")
    manifest_digest = os.environ.get("SZL_PAYLOAD_MANIFEST_SHA256", "").strip() or None

    if not _SHA40.fullmatch(source_commit):
        raise BuildInfoUnavailable("SZL_SOURCE_COMMIT invalid")
    if repository != SOURCE_REPOSITORY:
        raise BuildInfoUnavailable("SZL_SOURCE_REPOSITORY invalid")
    if target_space != TARGET_SPACE:
        raise BuildInfoUnavailable("SZL_TARGET_SPACE invalid")
    if manifest_digest is not None and not _SHA256.fullmatch(manifest_digest):
        raise BuildInfoUnavailable("SZL_PAYLOAD_MANIFEST_SHA256 invalid")

    return {
        "schema": "szl.second-brain.build-info/v1",
        "state": "SOURCE_BOUND_OBSERVATION",
        "source_repository": repository,
        "source_commit": source_commit,
        "payload_manifest_sha256": manifest_digest,
        "package_version": __version__,
        "target_space": target_space,
        "runtime_authority": "OBSERVATION_ONLY",
        "provider_deployment_authorized": False,
    }
