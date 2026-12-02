"""API tests against an in-memory MongoDB (mongomock). No network or real database is used."""
import os
import sys
from pathlib import Path

os.environ["MONGODB_URI"] = "mongomock://"
os.environ["SECRET_KEY"] = "test-secret"
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml"), str(ROOT / "data")]

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
from main import app  # noqa: E402

client = TestClient(app)


def _register_and_login(email="ana@example.com", password="s3cure-pass"):
    client.post("/signup", json={"name": "Ana", "email": email, "password": password})
    r = client.post("/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return r.json()["token"]


def test_password_hash_is_salted_and_verifiable():
    h1, h2 = auth.hash_password("pw12345678"), auth.hash_password("pw12345678")
    assert h1 != h2
    assert auth.verify_password("pw12345678", h1)
    assert not auth.verify_password("wrong", h1)


def test_token_tampering_is_rejected():
    token = auth.create_token("abc")
    assert auth.verify_token(token) == "abc"
    payload, sig = token.split(".")
    assert auth.verify_token(payload + "." + sig[::-1]) is None


def test_signup_validation_and_duplicates():
    assert client.post("/signup", json={"name": "A", "email": "bad", "password": "x"}).status_code == 422
    body = {"name": "Bo", "email": "bo@example.com", "password": "longenough1"}
    assert client.post("/signup", json=body).status_code == 201
    assert client.post("/signup", json=body).status_code == 409


def test_protected_routes_require_token():
    assert client.get("/profile").status_code == 401
    assert client.post("/predict", json={"item": "x", "customer_segment": "y", "month": 1}).status_code == 401
    assert client.delete("/account").status_code == 401


def test_train_and_predict_end_to_end():
    r = client.post("/train-model")
    assert r.status_code == 200
    metrics = r.json()["metrics"]
    assert metrics["n_test"] > 0 and metrics["mae"] >= 0
    meta = client.get("/model").json()
    token = _register_and_login("cy@example.com")
    payload = {"item": meta["items"][0], "customer_segment": meta["segments"][0], "month": 11}
    r = client.post("/predict", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    assert r.json()["predicted_units"] > 0
    bad = client.post("/predict", json={**payload, "item": "Nonexistent"}, headers={"Authorization": f"Bearer {token}"})
    assert bad.status_code == 422


def test_delete_account_only_affects_caller():
    token_a = _register_and_login("da@example.com")
    _register_and_login("db@example.com")
    r = client.delete("/account", headers={"Authorization": f"Bearer {token_a}"})
    assert r.status_code == 200 and r.json()["users_deleted"] == 1
    assert client.post("/login", json={"email": "db@example.com", "password": "s3cure-pass"}).status_code == 200
    assert client.post("/login", json={"email": "da@example.com", "password": "s3cure-pass"}).status_code == 401
