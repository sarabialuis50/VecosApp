"""Pruebas de las utilidades de seguridad."""

import os
import sys

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from security import (  # noqa: E402
    enforce_rate_limit,
    generate_otp,
    hash_otp,
    reset_rate_limits,
    validate_mercadopago_signature,
)

app = FastAPI()


@app.get("/limited")
def limited(request: Request):
    enforce_rate_limit(request, "test:bucket", limit=2, window_seconds=60)
    return {"ok": True}


client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean_limits():
    reset_rate_limits()
    yield
    reset_rate_limits()


def test_otp_is_six_digits():
    for _ in range(100):
        otp = generate_otp()
        assert len(otp) == 6
        assert otp.isdigit()


def test_hash_otp_is_deterministic_and_hides_plaintext():
    otp = "123456"
    assert hash_otp(otp) == hash_otp(" 123456 ")
    assert otp not in hash_otp(otp)


def test_rate_limit_blocks_after_limit():
    assert client.get("/limited").status_code == 200
    assert client.get("/limited").status_code == 200
    response = client.get("/limited")
    assert response.status_code == 429
    assert "Retry-After" in response.headers


def test_rate_limit_uses_identity():
    enforce_rate_limit(_fake_request(), "id", limit=1, window_seconds=60, identity="a")
    enforce_rate_limit(_fake_request(), "id", limit=1, window_seconds=60, identity="b")
    with pytest.raises(Exception) as exc:
        enforce_rate_limit(_fake_request(), "id", limit=1, window_seconds=60, identity="a")
    assert getattr(exc.value, "status_code", None) == 429


def test_mercadopago_signature_is_skipped_without_secret(monkeypatch):
    monkeypatch.delenv("MP_WEBHOOK_SECRET", raising=False)
    assert validate_mercadopago_signature(_fake_request(), {}) is True


def _fake_request():
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [],
        "client": ("127.0.0.1", 1234),
        "query_string": b"",
    }
    return Request(scope)
