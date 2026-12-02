"""Model loading and inference for the demand forecaster.

The model is stored as a joblib blob in MongoDB by ml/train_model.py, which this application
itself produced. Never load model blobs from untrusted sources: joblib/pickle executes code.
"""
import io
import math
from datetime import datetime, timezone

import joblib
import pandas as pd

from database import models_col, predictions_col

_cache = {"id": None, "model": None, "doc": None}


def load_latest_model():
    doc = models_col.find_one(sort=[("trained_at", -1)])
    if not doc or "model_binary" not in doc:
        raise RuntimeError("No trained model found. Call POST /train-model first.")
    if _cache["id"] != doc["_id"]:
        _cache.update(id=doc["_id"], model=joblib.load(io.BytesIO(doc["model_binary"])), doc=doc)
    return _cache["model"], _cache["doc"]


def model_metadata() -> dict:
    _, doc = load_latest_model()
    return {"version": doc.get("version"), "metrics": doc.get("metrics", {}),
            "items": doc.get("items", []), "segments": doc.get("segments", [])}


def make_prediction(item: str, customer_segment: str, month: int):
    model, doc = load_latest_model()
    if item not in doc.get("items", []) or customer_segment not in doc.get("segments", []):
        raise ValueError("Unknown item or customer segment")
    x = pd.DataFrame([{"item": item, "customer_segment": customer_segment,
                       "month_sin": math.sin(2 * math.pi * month / 12),
                       "month_cos": math.cos(2 * math.pi * month / 12)}])
    units = float(model.predict(x)[0])
    price = next((r["sales_price"] for r in doc.get("price_reference", [])
                  if r["item"] == item and r["customer_segment"] == customer_segment), None)
    revenue = round(units * price, 2) if price is not None else None
    return round(units, 1), revenue, doc.get("version", "?")


def log_prediction(user_id, input_data: dict, predicted_units: float, expected_revenue, model_version: str):
    predictions_col.insert_one({"user_id": user_id, "input_data": input_data,
                                "prediction": predicted_units, "expected_revenue": expected_revenue,
                                "model_version": model_version, "created_at": datetime.now(timezone.utc)})
