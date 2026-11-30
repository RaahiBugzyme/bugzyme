"""Phase 6 security and performance regression tests."""

import asyncio
import json
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy.pool import QueuePool

from app import database
from app.main import (
    MAX_REQUEST_BYTES,
    REQUEST_TOO_LARGE_DETAIL,
    RequestSizeLimitMiddleware,
    _env_positive_int,
)


def _middleware_app():
    app = FastAPI()
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=MAX_REQUEST_BYTES)

    @app.post("/echo")
    async def echo(payload: dict):
        return payload

    return app


def _scope(headers=None):
    return {
        "type": "http",
        "method": "POST",
        "path": "/echo",
        "raw_path": b"/echo",
        "query_string": b"",
        "scheme": "http",
        "server": ("testserver", 80),
        "client": ("testclient", 123),
        "headers": headers or [],
    }


async def _echo_app(scope, receive, send):
    chunks = []
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return
        chunks.append(message.get("body", b""))
        if not message.get("more_body", False):
            break
    await JSONResponse({"received": len(b"".join(chunks))})(scope, receive, send)


async def _run_middleware(body: bytes, headers=None):
    scope = _scope(headers)
    sent = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    middleware = RequestSizeLimitMiddleware(_echo_app, MAX_REQUEST_BYTES)
    await middleware(scope, receive, send)
    return sent


def _status(sent):
    return next(message["status"] for message in sent if message["type"] == "http.response.start")


def _body(sent):
    return b"".join(
        message.get("body", b"")
        for message in sent
        if message["type"] == "http.response.body"
    )


def test_request_size_limit_allows_normal_body():
    response = TestClient(_middleware_app()).post("/echo", json={"message": "ok"})
    assert response.status_code == 200
    assert response.json() == {"message": "ok"}


def test_request_size_limit_rejects_declared_oversize():
    sent = asyncio.run(_run_middleware(
        b"{}",
        [(b"content-length", str(MAX_REQUEST_BYTES + 1).encode())],
    ))
    assert _status(sent) == 413
    assert REQUEST_TOO_LARGE_DETAIL.encode() in _body(sent)


def test_request_size_limit_rejects_malformed_length():
    sent = asyncio.run(_run_middleware(b"{}", [(b"content-length", b"not-a-number")]))
    assert _status(sent) == 413


def test_request_size_limit_rejects_streamed_oversize_without_length():
    sent = asyncio.run(_run_middleware(b"x" * (MAX_REQUEST_BYTES + 1)))
    assert _status(sent) == 413


def test_request_size_limit_replays_valid_unannounced_body():
    sent = asyncio.run(_run_middleware(b'{"message": "replayed"}'))
    assert _status(sent) == 200
    assert json.loads(_body(sent)) == {"received": len(b'{"message": "replayed"}')}


def test_invalid_request_limit_setting_fails_closed(monkeypatch):
    monkeypatch.setenv("RAAHI_PHASE6_TEST_LIMIT", "not-a-number")
    with pytest.raises(RuntimeError, match="must be an integer"):
        _env_positive_int("RAAHI_PHASE6_TEST_LIMIT", 1024)

    monkeypatch.setenv("RAAHI_PHASE6_TEST_LIMIT", "0")
    with pytest.raises(RuntimeError, match="must be >= 1024"):
        _env_positive_int("RAAHI_PHASE6_TEST_LIMIT", 1024, minimum=1024)

    monkeypatch.delenv("RAAHI_PHASE6_TEST_LIMIT", raising=False)
    assert _env_positive_int("RAAHI_PHASE6_TEST_LIMIT", 4096) == 4096


def test_server_engine_uses_bounded_pool():
    engine = database.create_database_engine(
        "postgresql+psycopg2://user:password@example.invalid/bugzyme"
    )
    try:
        pool = engine.pool
        assert isinstance(pool, QueuePool)
        assert pool.size() == database.DB_POOL_SIZE
        assert pool._max_overflow == database.DB_MAX_OVERFLOW
        assert pool._timeout == database.DB_POOL_TIMEOUT
    finally:
        engine.dispose()


def test_sqlite_engine_avoids_server_pool_arguments():
    engine = database.create_database_engine("sqlite://")
    try:
        assert not isinstance(engine.pool, QueuePool)
    finally:
        engine.dispose()


def test_invalid_database_pool_setting_fails_closed(monkeypatch):
    monkeypatch.setenv("RAAHI_PHASE6_TEST_POOL", "bad")
    with pytest.raises(RuntimeError, match="must be an integer"):
        database._env_int("RAAHI_PHASE6_TEST_POOL", 5)

    monkeypatch.setenv("RAAHI_PHASE6_TEST_POOL", "0")
    with pytest.raises(RuntimeError, match="must be >= 1"):
        database._env_int("RAAHI_PHASE6_TEST_POOL", 5)

    monkeypatch.delenv("RAAHI_PHASE6_TEST_POOL", raising=False)
    assert database._env_int("RAAHI_PHASE6_TEST_POOL", 5) == 5
    assert database._env_int("RAAHI_PHASE6_TEST_POOL", 2, minimum=0) == 2


def test_render_declares_phase6_limits():
    data = yaml.safe_load(Path("render.yaml").read_text())
    backend = next(service for service in data["services"] if service["type"] == "web")
    env = {item["key"]: item.get("value") for item in backend["envVars"]}
    assert env["RAAHI_MAX_REQUEST_BYTES"] == "33554432"
    assert env["RAAHI_DB_POOL_SIZE"] == "5"
    assert env["RAAHI_DB_MAX_OVERFLOW"] == "2"
    assert env["RAAHI_DB_POOL_TIMEOUT"] == "30"
