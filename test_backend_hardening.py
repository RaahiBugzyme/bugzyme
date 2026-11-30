"""Post-Phase 9 backend hardening regression tests."""

import asyncio
import re

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import main


client = TestClient(main.app)


def test_security_headers_are_present_on_normal_responses():
    response = client.get("/health")
    assert response.status_code == 200
    for name, value in main.SECURITY_HEADERS.items():
        assert response.headers[name] == value
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers[main.REQUEST_ID_HEADER])


def test_valid_request_id_is_echoed():
    response = client.get("/health", headers={"X-Request-ID": "trace-abc123"})
    assert response.status_code == 200
    assert response.headers[main.REQUEST_ID_HEADER] == "trace-abc123"


def test_invalid_request_id_is_replaced():
    response = client.get("/health", headers={"X-Request-ID": "bad id!!!"})
    assert response.status_code == 200
    assert response.headers[main.REQUEST_ID_HEADER] != "bad id!!!"
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers[main.REQUEST_ID_HEADER])


def test_request_context_reaches_route_state():
    app = FastAPI()
    app.add_middleware(main.RequestContextMiddleware)

    @app.get("/state")
    def read_state(request: Request):
        return {"request_id": request.state.request_id}

    response = TestClient(app).get("/state", headers={"X-Request-ID": "state-check"})
    assert response.status_code == 200
    assert response.json() == {"request_id": "state-check"}


def test_liveness_probe_is_dependency_free():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_probe_checks_database():
    response = client.get("/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
    assert set(payload["pool"]) == {"checked_out", "size"}


def test_readiness_probe_fails_closed_with_security_headers(monkeypatch):
    def unavailable_session():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(main, "SessionLocal", unavailable_session)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"detail": "Service not ready"}
    for name, value in main.SECURITY_HEADERS.items():
        assert response.headers[name] == value
    assert main.REQUEST_ID_HEADER in response.headers


def test_security_headers_also_cover_body_size_rejection():
    app = FastAPI()
    app.add_middleware(main.RequestSizeLimitMiddleware, max_bytes=main.MAX_REQUEST_BYTES)
    app.add_middleware(main.RequestContextMiddleware)

    @app.post("/echo")
    async def echo(payload: dict):
        return payload

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/echo",
        "raw_path": b"/echo",
        "query_string": b"",
        "scheme": "http",
        "server": ("testserver", 80),
        "client": ("testclient", 123),
        "headers": [
            (b"content-length", str(main.MAX_REQUEST_BYTES + 1).encode()),
        ],
    }
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"{}", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(app(scope, receive, send))
    status = next(
        message["status"] for message in sent if message["type"] == "http.response.start"
    )
    headers = {
        key.decode("latin-1").lower(): value.decode("latin-1")
        for key, value in next(
            message["headers"] for message in sent if message["type"] == "http.response.start"
        )
    }
    assert status == 413
    for name, value in main.SECURITY_HEADERS.items():
        assert headers[name.lower()] == value
    assert main.REQUEST_ID_HEADER.lower() in headers
