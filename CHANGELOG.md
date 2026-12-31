# Changelog

## Unreleased

### Security
- Every route except `/`, `/health`, `/signup` and `/login` now needs a login. Loading data, training, usage statistics and the index and query-plan routes need an admin. Routes that are not listed are admin-only.
- Added an admin role, given only with `make_admin.py`.
- Removed the default `SECRET_KEY`. It was published in this repository, so it could be used to forge logins on a server that had not set its own.
- The sign-up page no longer writes the password to the browser console.

### Fixed
- `/explain/query` failed on every call and returned a stack trace. It now returns the plan steps and the index used.

## 2.0.0 — Portfolio release (AI-assisted refactor, reviewed by the author)

### Security
- Removed the hardcoded database connection string. All configuration now comes from environment variables (`backend/config.py`, `.env.example`).
- Replaced unsalted SHA-256 password hashes with salted PBKDF2-HMAC-SHA256 (200k iterations).
- Added HMAC-signed, expiring bearer tokens. The profile, prediction and account-deletion routes now act only on the authenticated user. Previously any caller could pass any `user_id`.
- Restricted CORS to configured origins and stopped returning stack traces to clients.
- Escaped user-supplied values rendered in the profile page.

### Machine learning
- Replaced the original classifier. Its label (`amount > median`) was a deterministic function of its own inputs (`amount = quantity × price`), so the model learned nothing useful.
- The new task is demand forecasting with a chronological hold-out split and a naive baseline. Metrics are stored with every model version.

### Data
- Replaced the private accounting export with a reproducible synthetic dataset generator of the same shape.

### Engineering
- Added a pytest suite running on in-memory MongoDB (`mongomock`).
- Transactions fall back gracefully when the server does not support them.
- Consolidated many setup and troubleshooting guides into a single README.

## 1.0.0 — Original course submission (author's work)
- FastAPI backend with signup/login, dashboard analytics, prediction logging.
- MongoDB aggregation pipelines, index management, query explain endpoint, multi-document transaction for account deletion.
- HTML/CSS/JS frontend and equivalent mongosh scripts.
