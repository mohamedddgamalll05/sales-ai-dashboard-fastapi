"""User accounts and stateless signed tokens (standard library only).

Passwords: PBKDF2-HMAC-SHA256 with a random 16-byte salt and 200k iterations.
Tokens: base64url(payload).base64url(HMAC-SHA256(payload, SECRET_KEY)) with an expiry.
"""
import base64
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timezone

from bson import ObjectId

from config import SECRET_KEY, TOKEN_TTL_SECONDS
from database import users_col

PBKDF2_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    return hmac.compare_digest(digest.hex(), digest_hex)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def create_token(user_id: str) -> str:
    payload = _b64(json.dumps({"sub": user_id, "exp": int(time.time()) + TOKEN_TTL_SECONDS}).encode())
    sig = _b64(hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def verify_token(token: str):
    """Return the user id encoded in a valid, unexpired token, else None."""
    try:
        payload, sig = token.split(".")
    except (ValueError, AttributeError):
        return None
    expected = _b64(hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    data = json.loads(_unb64(payload))
    if data.get("exp", 0) < time.time():
        return None
    return data.get("sub")


def _public(user: dict) -> dict:
    return {"id": str(user["_id"]), "name": user["name"], "email": user["email"],
            "role": user.get("role", "user"), "created_at": user.get("created_at")}


def signup_user(name: str, email: str, password: str) -> bool:
    email = email.strip().lower()
    if users_col.find_one({"email": email}):
        return False
    users_col.insert_one({"name": name.strip(), "email": email, "password": hash_password(password),
                          "role": "user", "created_at": datetime.now(timezone.utc)})
    return True


def make_admin(email: str) -> bool:
    """Used by make_admin.py. There is deliberately no API route for this."""
    result = users_col.update_one({"email": email.strip().lower()}, {"$set": {"role": "admin"}})
    return result.matched_count == 1


def login_user(email: str, password: str):
    user = users_col.find_one({"email": email.strip().lower()})
    if not user or not verify_password(password, user["password"]):
        return None
    return _public(user)


def get_user_by_id(user_id: str):
    try:
        user = users_col.find_one({"_id": ObjectId(user_id)})
    except Exception:
        return None
    return _public(user) if user else None
