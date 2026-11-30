"""Phase 7 end-to-end contract checks for the separated backend branch."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

CONTRACT_PATH = Path(__file__).parent / "contracts" / "frontend_backend_contract.json"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


def _contract():
    return json.loads(CONTRACT_PATH.read_text())


def test_openapi_exposes_every_frontend_contract_endpoint():
    contract = _contract()
    paths = app.openapi()["paths"]

    missing = []
    for endpoint in contract["endpoints"]:
        path = endpoint["path"]
        if endpoint["kind"] == "websocket":
            continue
        if path not in paths:
            missing.append(f"missing path {path}")
            continue
        available = {
            method.upper()
            for method in paths[path]
            if method.lower() in HTTP_METHODS
        }
        for method in endpoint["methods"]:
            if method not in available:
                missing.append(f"missing {method} {path}")

    assert not missing, "\n".join(missing)


def test_websocket_route_matches_frontend_contract():
    contract = _contract()
    websocket_paths = {
        getattr(route, "path", None)
        for route in app.routes
        if getattr(route, "path", None)
    }
    for endpoint in contract["endpoints"]:
        if endpoint["kind"] == "websocket":
            assert endpoint["path"] in websocket_paths


def test_health_and_auth_boundary_are_live():
    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200

    protected = client.get("/api/v1/feed")
    assert protected.status_code == 401
    detail = protected.json()["detail"]
    assert isinstance(detail, str)


def test_openapi_document_is_served():
    response = TestClient(app).get("/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/feed" in response.json()["paths"]
