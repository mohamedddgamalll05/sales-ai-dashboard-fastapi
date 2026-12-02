"""Central configuration. All secrets come from environment variables (see .env.example)."""
import os

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "sales_db")

# Secret used to sign auth tokens. MUST be overridden in any shared deployment.
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
TOKEN_TTL_SECONDS = int(os.getenv("TOKEN_TTL_SECONDS", "86400"))

# Comma-separated list of allowed browser origins for CORS.
CORS_ORIGINS = [o.strip() for o in os.getenv(
    "CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500,null").split(",") if o.strip()]
