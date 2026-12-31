# Sales AI Dashboard — FastAPI · MongoDB · scikit-learn

A full-stack sales analytics application. Users sign in, explore KPIs computed with MongoDB aggregation pipelines, and request demand forecasts from a model that is trained, versioned and served from the database.

Built as the final project for a university Database Systems course (AASTMT, Data Science). Version 2.0 is a security and modelling overhaul of the original submission. See [CHANGELOG.md](CHANGELOG.md).

## What it demonstrates

| Area | Implementation |
|---|---|
| API design | FastAPI with Pydantic validation, proper HTTP status codes, OpenAPI docs at `/docs` |
| Data modelling | MongoDB collections for users, dataset, models and predictions ([Schema.md](Schema.md)) |
| Database engineering | Aggregation pipelines (totals, medians, top-N, distributions), secondary indexes, `explain()` plans, multi-document transactions |
| Security | Salted PBKDF2 password hashing, HMAC-signed expiring tokens, per-user authorisation, admin-only training routes (closed by default), restricted CORS, secrets only from environment variables |
| ML lifecycle | Chronological train/test split, baseline comparison, metrics stored with each model version, model served from MongoDB |
| Testing | pytest suite against an in-memory MongoDB (`mongomock`), with no external services |

## Architecture

```mermaid
flowchart LR
    UI[HTML/JS frontend] -->|REST + Bearer token| API[FastAPI]
    API --> AUTH[auth.py<br/>PBKDF2 + signed tokens]
    API --> AGG[aggregations.py<br/>MongoDB pipelines]
    API --> ML[ml.py<br/>model serving]
    TRAIN[ml/train_model.py] -->|joblib blob + metrics| DB[(MongoDB<br/>users · dataset · models · predictions)]
    AUTH --> DB
    AGG --> DB
    ML --> DB
    GEN[data/generate_synthetic_sales.py] -->|CSV| TRAIN
```

## Forecasting model

- **Task:** predict units per invoice from item, customer segment and month (cyclical encoding).
- **Model:** one-hot encoding plus a `RandomForestRegressor` in a scikit-learn `Pipeline`.
- **Evaluation:** the last 20% of invoices by date are held out.

Results from `python init_project.py`, seed 42:

| Metric (hold-out, 300 invoices) | Model | Naive per-item mean |
|---|---|---|
| MAE (units) | **12.8** | 41.8 |
| RMSE (units) | 20.8 | — |
| R² | 0.95 | — |

> **Read these numbers correctly.** The model is trained on **synthetic data** with deliberately injected segment and seasonality effects, so the high R² shows the pipeline recovers known structure. It is not a claim about real-world accuracy.

## Data

The original course submission used a private accounting export, which is not published here. `data/generate_synthetic_sales.py` produces 1,500 fictional B2B invoices with the same shape: date, customer, segment, item, category, quantity, unit price and amount.

## Quick start

```bash
python -m venv .venv && .venv\Scripts\activate      # Windows (use source .venv/bin/activate on macOS/Linux)
pip install -r requirements-dev.txt
copy .env.example .env                               # then edit values; never commit .env

# Option A - no database needed (in-memory)
set MONGODB_URI=mongomock://
# Option B - local MongoDB or Atlas
set MONGODB_URI=mongodb://localhost:27017

python init_project.py                 # indexes, synthetic dataset, model training
cd backend && uvicorn main:app --reload
```

Open `frontend/login.html` with a static server (e.g. VS Code Live Server on port 5500), create an account and log in.

With `mongomock://` the data lives inside the API process, so the server loads the synthetic dataset and trains the model when it starts.

### Admin account

Loading data, training, and the index and query-plan routes are for admins. Sign up normally, then run this with the same `MONGODB_URI` as the server (Option B only):

```bash
python make_admin.py you@example.com
```

To call protected routes from `/docs`, copy the token from `POST /login` into **Authorize**.

Set `SECRET_KEY` to a long random value. Without one the server uses a random key, so everyone is logged out when it restarts.

## API overview

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/signup`, `/login` | – | Create account / obtain token |
| GET | `/health` | – | Server and database status |
| GET | `/profile` | Bearer | Current user |
| DELETE | `/account` | Bearer | Delete the caller's account and predictions (transactional on replica sets) |
| GET | `/dashboard` | Bearer | KPIs and charts |
| GET | `/model` | Bearer | Current model version, metrics, valid inputs |
| POST | `/predict` | Bearer | Demand forecast for item, segment and month |
| POST | `/load-dataset`, `/train-model` | Admin | Bootstrap data / retrain |
| GET | `/aggregations/*` | Bearer | Sales figures from MongoDB aggregations |
| GET | `/aggregations/predictions-by-model`, `/aggregations/top-users-predictions` | Admin | Usage across all users |
| GET | `/indexes/info`, `/explain/query` | Admin | Index and query-plan demos |

A route that is not listed in `PUBLIC_ROUTES` or `USER_ROUTES` (`backend/main.py`) is admin-only.

## Tests

```bash
pytest -q
```

The suite checks:
- password hashing is salted
- tampered tokens are rejected
- input is validated
- every private route rejects anonymous calls, and every admin route rejects normal users
- a new route is admin-only until it is listed
- sign-up cannot create an admin, and published secret keys are never used
- training and prediction work end to end
- deleting an account only affects the caller

## Project structure

```
backend/   FastAPI app, auth, aggregations, analytics, indexes, transactions, config
ml/        training + evaluation
data/      synthetic data generator
frontend/  static HTML/CSS/JS client
mongodb/   equivalent mongosh scripts (queries, aggregations, indexes, transactions)
tests/     pytest suite
```

## Limitations and next steps

- Tokens are a minimal HMAC scheme from the standard library. A production system would use OAuth2/JWT with refresh tokens.
- Dashboard charts are rendered server-side as images. A JS charting library would give interactivity.
- A Docker Compose file with MongoDB would make setup a single command.
