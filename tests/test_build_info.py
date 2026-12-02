"""Fail-closed source binding for the public runtime identity route."""
from __future__ import annotations

import os
from unittest.mock import patch

from fastapi.testclient import TestClient

from second_brain.web import app

client = TestClient(app)
VALID = {
    "SZL_SOURCE_COMMIT": "c" * 40,
    "SZL_SOURCE_REPOSITORY": "szl-holdings/szl-second-brain",
    "SZL_TARGET_SPACE": "SZLHOLDINGS/szl-second-brain",
    "SZL_PAYLOAD_MANIFEST_SHA256": "d" * 64,
}


def test_missing_publisher_metadata_fails_closed():
    with patch.dict(os.environ, {}, clear=False):
        for key in VALID:
            os.environ.pop(key, None)
        response = client.get("/api/v1/build-info")
    assert response.status_code == 503
    body = response.json()
    assert body["state"] == "UNAVAILABLE"
    assert body["runtime_authority"] == "OBSERVATION_ONLY"
    assert body["provider_deployment_authorized"] is False
    assert "source_commit" not in body


def test_valid_binding_is_observation_only():
    with patch.dict(os.environ, VALID, clear=False):
        response = client.get("/api/v1/build-info")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "schema": "szl.second-brain.build-info/v1",
        "state": "SOURCE_BOUND_OBSERVATION",
        "source_repository": VALID["SZL_SOURCE_REPOSITORY"],
        "source_commit": VALID["SZL_SOURCE_COMMIT"],
        "payload_manifest_sha256": VALID["SZL_PAYLOAD_MANIFEST_SHA256"],
        "package_version": "1.5.0",
        "target_space": VALID["SZL_TARGET_SPACE"],
        "runtime_authority": "OBSERVATION_ONLY",
        "provider_deployment_authorized": False,
    }


def test_wrong_repository_or_target_is_rejected():
    for key, value in (
        ("SZL_SOURCE_REPOSITORY", "evil/example"),
        ("SZL_TARGET_SPACE", "OTHER/space"),
        ("SZL_SOURCE_COMMIT", "short"),
        ("SZL_PAYLOAD_MANIFEST_SHA256", "not-a-digest"),
    ):
        env = dict(VALID)
        env[key] = value
        with patch.dict(os.environ, env, clear=False):
            response = client.get("/api/v1/build-info")
        assert response.status_code == 503
        assert response.json()["state"] == "UNAVAILABLE"


def test_build_info_never_claims_readiness_or_deployment_proof():
    with patch.dict(os.environ, VALID, clear=False):
        body = client.get("/api/v1/build-info").json()
    assert "ready" not in body
    assert "deployment_revision" not in body
    assert body["provider_deployment_authorized"] is False
    assert body["runtime_authority"] == "OBSERVATION_ONLY"
