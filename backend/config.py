"""Central configuration. All secrets come from environment variables (see .env.example)."""
import logging
import os
import secrets

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "sales_db")

# Secret used to sign auth tokens. Anyone who knows it can log in as any user, so there is no
# built-in default: without a real value, a random key is used and logins end at each restart.
SECRET_KEY = os.getenv("SECRET_KEY", "")
if SECRET_KEY in ("", "dev-only-change-me", "replace-with-a-long-random-string"):
    logging.getLogger("sales_api").warning("SECRET_KEY is not set: using a random key until the next restart")
    SECRET_KEY = secrets.token_hex(32)
TOKEN_TTL_SECONDS = int(os.getenv("TOKEN_TTL_SECONDS", "86400"))

# Comma-separated list of allowed browser origins for CORS.
CORS_ORIGINS = [o.strip() for o in os.getenv(
    "CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500,null").split(",") if o.strip()]
