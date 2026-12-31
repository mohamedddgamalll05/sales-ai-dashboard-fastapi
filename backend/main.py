"""Sales AI Dashboard API (FastAPI + MongoDB)."""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field

from aggregations import (
    get_average_quantity, get_category_frequencies, get_distribution_stats, get_median_amount,
    get_predictions_by_model_version, get_top_items_by_amount, get_total_sales,
    get_users_with_most_predictions,
)
from analytics import get_dashboard_data
from auth import create_token, get_user_by_id, login_user, signup_user, verify_token
from config import CORS_ORIGINS, MONGODB_URI
from database import client, dataset_col, models_col, predictions_col, users_col
from indexes import create_indexes, plan_stages
from ml import log_prediction, make_prediction, model_metadata
from transactions import delete_user_and_predictions

log = logging.getLogger("sales_api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
executor = ThreadPoolExecutor(max_workers=2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        client.admin.command("ping")
        create_indexes()
        log.info("MongoDB reachable; indexes ensured")
        if MONGODB_URI.startswith("mongomock://"):  # the in-memory demo starts empty and has no admin to fill it
            await _run(_train_model_sync)
    except Exception as exc:  # app still starts so /health can report the problem
        log.warning("MongoDB not reachable at startup: %s", exc)
    yield
    executor.shutdown(wait=False)


# ---------------- ACCESS RULES ----------------
# Checked before every route. A route that is in neither list is for admins only.
PUBLIC_ROUTES = {"/", "/health", "/signup", "/login"}
USER_ROUTES = {
    "/dashboard", "/profile", "/account", "/model", "/predict",
    "/aggregations/total-sales", "/aggregations/average-quantity", "/aggregations/median-amount",
    "/aggregations/top-items", "/aggregations/category-frequencies", "/aggregations/distribution-stats",
}
bearer = HTTPBearer(auto_error=False, description="The token returned by POST /login")


def check_access(request: Request, credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer)):
    path = request.scope["route"].path
    if path in PUBLIC_ROUTES:
        return
    if not credentials:
        raise HTTPException(status_code=401, detail="Missing bearer token")
    user_id = verify_token(credentials.credentials)
    user = get_user_by_id(user_id) if user_id else None
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if path not in USER_ROUTES and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only an admin can do this")
    request.state.user = user


def current_user(request: Request) -> dict:
    return request.state.user


app = FastAPI(title="Sales AI Dashboard API", version="2.0.0", lifespan=lifespan,
              dependencies=[Depends(check_access)])
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["GET", "POST", "DELETE"],
                   allow_headers=["Authorization", "Content-Type"])


# ---------------- SCHEMAS ----------------
class Signup(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Login(BaseModel):
    email: EmailStr
    password: str


class PredictionInput(BaseModel):
    item: str = Field(min_length=1, max_length=100)
    customer_segment: str = Field(min_length=1, max_length=60)
    month: int = Field(ge=1, le=12)


async def _run(fn, *args):
    return await asyncio.get_running_loop().run_in_executor(executor, fn, *args)


# ---------------- ROUTES ----------------
@app.get("/")
def root():
    return {"message": "Sales AI Dashboard API", "version": app.version, "docs": "/docs"}


@app.post("/signup", status_code=201)
def signup(data: Signup):
    if not signup_user(data.name, data.email, data.password):
        raise HTTPException(status_code=409, detail="User already exists")
    return {"success": True, "message": "Account created successfully"}


@app.post("/login")
def login(data: Login):
    user = login_user(data.email, data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {"success": True, "user": user, "token": create_token(user["id"])}


@app.get("/dashboard")
async def dashboard():
    try:
        return await _run(get_dashboard_data)
    except Exception:
        log.exception("dashboard failed")
        raise HTTPException(status_code=500, detail="Dashboard data unavailable")


@app.get("/profile")
def profile(user: dict = Depends(current_user)):
    return {"success": True, "user": user}


@app.get("/model")
def model_info():
    try:
        return {"success": True, **model_metadata()}
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/predict")
async def predict(data: PredictionInput, user: dict = Depends(current_user)):
    try:
        units, revenue, version = await _run(make_prediction, data.item, data.customer_segment, data.month)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    log_prediction(user["id"], data.model_dump(), units, revenue, version)
    return {"success": True, "predicted_units": units, "expected_revenue": revenue, "model_version": version}


@app.delete("/account")
def delete_account(user: dict = Depends(current_user)):
    result = delete_user_and_predictions(user["id"])
    return {"success": True, **result}


@app.get("/health")
def health_check():
    try:
        client.admin.command("ping")
        return {"status": "healthy", "mongodb": "connected",
                "dataset_count": dataset_col.count_documents({}), "model_count": models_col.count_documents({})}
    except Exception:
        return {"status": "unhealthy", "mongodb": "disconnected"}


def _load_dataset_sync():
    import train_model  # noqa: E402  (ml/ is on sys.path, see bottom of module)
    return train_model.ensure_dataset_loaded()


def _train_model_sync():
    import train_model  # noqa: E402
    return train_model.train_and_save_model()


@app.post("/load-dataset")
async def load_dataset():
    count = await _run(_load_dataset_sync)
    return {"success": True, "count": count}


@app.post("/train-model")
async def train_model_endpoint():
    metrics = await _run(_train_model_sync)
    return {"success": True, "metrics": metrics}


# ---------------- AGGREGATION ENDPOINTS (BONUS) ----------------
@app.get("/aggregations/total-sales")
def aggregation_total_sales():
    """
    MongoDB Aggregation: Total sales (equivalent to pandas df['amount'].sum())
    """
    try:
        result = get_total_sales()
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/aggregations/average-quantity")
def aggregation_average_quantity():
    """
    MongoDB Aggregation: Average quantity (equivalent to pandas df['quantity'].mean())
    """
    try:
        result = get_average_quantity()
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/aggregations/median-amount")
def aggregation_median_amount():
    """
    MongoDB Aggregation: Median amount (equivalent to pandas df['amount'].median())
    """
    try:
        result = get_median_amount()
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/aggregations/top-items")
def aggregation_top_items(limit: int = 10):
    """
    MongoDB Aggregation: Top items by total amount
    """
    try:
        result = get_top_items_by_amount(limit)
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/aggregations/category-frequencies")
def aggregation_category_frequencies():
    """
    MongoDB Aggregation: Category frequencies (equivalent to pandas value_counts())
    """
    try:
        result = get_category_frequencies()
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/aggregations/distribution-stats")
def aggregation_distribution_stats():
    """
    MongoDB Aggregation: Distribution statistics (equivalent to pandas describe())
    """
    try:
        result = get_distribution_stats()
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/aggregations/predictions-by-model")
def aggregation_predictions_by_model():
    """
    MongoDB Aggregation: Count predictions by model version
    """
    try:
        result = get_predictions_by_model_version()
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/aggregations/top-users-predictions")
def aggregation_top_users_predictions(limit: int = 10):
    """
    MongoDB Aggregation: Users with most predictions
    """
    try:
        result = get_users_with_most_predictions(limit)
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ---------------- INDEXING & EXPLAIN ENDPOINTS ----------------
@app.get("/indexes/info")
def indexes_info():
    """
    Get information about all indexes in the database.
    """
    try:
        from indexes import get_index_info
        indexes = get_index_info()
        return {"success": True, "indexes": indexes}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/explain/query")
def explain_query(
    collection: str,
    query_field: str = "email",
    query_value: str = "test@test.com"
):
    """
    Demonstrate explain() for query performance analysis.
    Shows execution stats including index usage.
    
    Parameters:
    - collection: users, predictions, or dataset
    - query_field: Field to query on
    - query_value: Value to search for
    """
    if MONGODB_URI.startswith("mongomock://"):
        raise HTTPException(status_code=501, detail="Query plans need a real MongoDB server")
    try:
        # Select collection
        if collection == "users":
            col = users_col
        elif collection == "predictions":
            col = predictions_col
        elif collection == "dataset":
            col = dataset_col
        else:
            return {"success": False, "error": "Invalid collection. Use: users, predictions, or dataset"}
        
        # Build query
        query = {query_field: query_value}
        
        # Cursor.explain() has no way to ask for execution stats, so run the command itself
        plan = col.database.command("explain", {"find": col.name, "filter": query}, verbosity="executionStats")
        stats = plan["executionStats"]
        stages = plan_stages(stats["executionStages"])

        result = {
            "collection": collection,
            "query": query,
            "execution_time_ms": stats["executionTimeMillis"],
            "total_docs_examined": stats["totalDocsExamined"],
            "total_docs_returned": stats["nReturned"],
            "stages": [stage["stage"] for stage in stages],
            "index_used": next((stage["indexName"] for stage in stages if "indexName" in stage), None),
        }

        return {"success": True, "data": result}
    except Exception:
        log.exception("explain failed")
        raise HTTPException(status_code=500, detail="Query plan unavailable")


# Make ml/ importable for the training endpoints
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent / "ml"))
