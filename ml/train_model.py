"""Train a demand-forecasting model (units per invoice) and store it in MongoDB.

Task: given item, customer segment and month, predict invoice quantity. This replaces the
original binary label (amount > median), which was a deterministic function of its own inputs
(amount = quantity * price) and therefore not a meaningful ML task.

Evaluation: chronological split (last 20% of invoices by date as test), MAE/RMSE/R^2 compared
with a naive baseline (per-item mean of the training period). Metrics are stored with the model.
"""
import io
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import dump
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "data"))
from database import dataset_col, models_col  # noqa: E402

CSV_PATH = ROOT / "data" / "synthetic_sales.csv"
FEATURES = ["item", "customer_segment", "month_sin", "month_cos"]
MODEL_VERSION = "2.0"


def ensure_dataset_loaded() -> int:
    """Populate the `dataset` collection from the synthetic CSV if it is empty."""
    if dataset_col.count_documents({}) > 0:
        return dataset_col.count_documents({})
    if not CSV_PATH.exists():
        from generate_synthetic_sales import generate
        generate().to_csv(CSV_PATH, index=False)
    df = pd.read_csv(CSV_PATH, parse_dates=["date"])
    df["date"] = df["date"].dt.to_pydatetime()
    dataset_col.insert_many(df.to_dict(orient="records"))
    return len(df)


def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    month = pd.to_datetime(df["date"]).dt.month
    out = df.copy()
    out["month_sin"] = np.sin(2 * np.pi * month / 12)
    out["month_cos"] = np.cos(2 * np.pi * month / 12)
    return out


def build_pipeline() -> Pipeline:
    pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), ["item", "customer_segment"])],
                            remainder="passthrough")
    return Pipeline([("pre", pre), ("model", RandomForestRegressor(n_estimators=200, min_samples_leaf=3,
                                                                  random_state=42, n_jobs=-1))])


def train_and_evaluate(df: pd.DataFrame):
    df = add_time_features(df.sort_values("date").reset_index(drop=True))
    cut = int(len(df) * 0.8)
    train, test = df.iloc[:cut], df.iloc[cut:]
    pipe = build_pipeline().fit(train[FEATURES], train["quantity"])
    pred = pipe.predict(test[FEATURES])
    baseline = test["item"].map(train.groupby("item")["quantity"].mean()).fillna(train["quantity"].mean())
    metrics = {
        "n_train": int(len(train)), "n_test": int(len(test)),
        "mae": float(mean_absolute_error(test["quantity"], pred)),
        "rmse": float(np.sqrt(mean_squared_error(test["quantity"], pred))),
        "r2": float(r2_score(test["quantity"], pred)),
        "baseline_mae_item_mean": float(mean_absolute_error(test["quantity"], baseline)),
    }
    # Refit on all data for serving
    final = build_pipeline().fit(df[FEATURES], df["quantity"])
    return final, metrics


def train_and_save_model() -> dict:
    ensure_dataset_loaded()
    df = pd.DataFrame(list(dataset_col.find({}, {"_id": 0})))
    if df.empty:
        raise RuntimeError("Dataset collection is empty; cannot train model.")
    model, metrics = train_and_evaluate(df)
    buf = io.BytesIO()
    dump(model, buf)
    price_ref = df.groupby(["item", "customer_segment"])["sales_price"].median().reset_index()
    models_col.insert_one({
        "model_name": "demand_forecaster", "version": MODEL_VERSION, "model_binary": buf.getvalue(),
        "metrics": metrics, "items": sorted(df["item"].unique().tolist()),
        "segments": sorted(df["customer_segment"].unique().tolist()),
        "price_reference": price_ref.to_dict(orient="records"),
        "trained_at": datetime.now(timezone.utc),
    })
    return metrics


if __name__ == "__main__":
    m = train_and_save_model()
    print("Model trained. Hold-out metrics:", {k: round(v, 3) if isinstance(v, float) else v for k, v in m.items()})
