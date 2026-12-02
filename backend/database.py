"""MongoDB connection. Set MONGODB_URI=mongomock:// to run fully in-memory (demo/tests)."""
from config import MONGODB_DB, MONGODB_URI

if MONGODB_URI.startswith("mongomock://"):
    import mongomock  # optional dev dependency

    client = mongomock.MongoClient()
else:
    from pymongo import MongoClient

    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)

db = client[MONGODB_DB]

users_col = db["users"]
dataset_col = db["dataset"]
transactions_col = db["transactions"]
predictions_col = db["predictions"]
models_col = db["models"]
