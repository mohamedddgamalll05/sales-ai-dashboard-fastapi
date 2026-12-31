"""API tests against an in-memory MongoDB (mongomock). No network or real database is used."""
import os
import subprocess
import sys
from pathlib import Path

os.environ["MONGODB_URI"] = "mongomock://"
os.environ["SECRET_KEY"] = "test-secret"
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml"), str(ROOT / "data")]

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
from indexes import plan_stages  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
from main import PUBLIC_ROUTES, USER_ROUTES, app  # noqa: E402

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


def _headers(email, admin=False):
    token = _register_and_login(email)
    if admin:
        assert auth.make_admin(email)
    return {"Authorization": f"Bearer {token}"}


def _answers(routes, headers=None):
    return {(method, path): client.request(method, path, headers=headers).status_code for method, path in routes}


ROUTES = [(m, r.path) for r in app.routes if isinstance(r, APIRoute) for m in sorted(r.methods)]
PRIVATE = [r for r in ROUTES if r[1] not in PUBLIC_ROUTES]
ADMIN = [r for r in PRIVATE if r[1] not in USER_ROUTES]


def test_every_private_route_refuses_visitors():
    assert len(PRIVATE) > 10  # guards against an empty list passing by accident
    assert _answers(PRIVATE) == dict.fromkeys(PRIVATE, 401)


def test_every_admin_route_refuses_normal_users():
    assert {("POST", "/train-model"), ("POST", "/load-dataset"), ("GET", "/explain/query")} <= set(ADMIN)
    assert _answers(ADMIN, _headers("eve@example.com")) == dict.fromkeys(ADMIN, 403)


def test_signup_cannot_create_an_admin():
    body = {"name": "Mal", "email": "mal@example.com", "password": "s3cure-pass", "role": "admin"}
    assert client.post("/signup", json=body).status_code == 201
    r = client.post("/login", json={"email": "mal@example.com", "password": "s3cure-pass"})
    assert r.json()["user"]["role"] == "user"


def test_a_new_route_is_admin_only_until_it_is_listed():
    before = list(app.router.routes)
    app.add_api_route("/brand-new", lambda: {"ok": True})
    try:
        assert client.get("/brand-new").status_code == 401
        assert client.get("/brand-new", headers=_headers("flo@example.com")).status_code == 403
        assert client.get("/brand-new", headers=_headers("gus@example.com", admin=True)).status_code == 200
    finally:
        app.router.routes[:] = before


@pytest.mark.parametrize("value", [None, "dev-only-change-me", "replace-with-a-long-random-string"])
def test_published_secret_keys_are_never_used(value):
    env = {k: v for k, v in os.environ.items() if k != "SECRET_KEY"}
    if value:
        env["SECRET_KEY"] = value
    run = [sys.executable, "-c", "import config; print(config.SECRET_KEY)"]
    keys = [subprocess.run(run, env=env, cwd=ROOT / "backend", capture_output=True, text=True).stdout.strip()
            for _ in range(2)]
    assert len(keys[0]) == 64 and keys[0] != keys[1]


def test_train_and_predict_end_to_end():
    r = client.post("/train-model", headers=_headers("admin@example.com", admin=True))
    assert r.status_code == 200
    metrics = r.json()["metrics"]
    assert metrics["n_test"] > 0 and metrics["mae"] >= 0
    token = _register_and_login("cy@example.com")
    meta = client.get("/model", headers={"Authorization": f"Bearer {token}"}).json()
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


def test_query_plan_finds_the_index_in_an_inner_step():
    plan = {"stage": "FETCH", "inputStage": {"stage": "IXSCAN", "indexName": "email_index"}}
    assert [s["stage"] for s in plan_stages(plan)] == ["FETCH", "IXSCAN"]


def test_query_plan_errors_do_not_expose_internals():
    r = client.get("/explain/query?collection=users", headers=_headers("ivy@example.com", admin=True))
    assert r.status_code == 501  # the in-memory database has no query plans
    assert r.json() == {"detail": "Query plans need a real MongoDB server"}
