"""Multi-document transaction: delete a user and all of their predictions atomically.

MongoDB transactions need a replica set (Atlas provides one). When the server does not support
transactions (standalone mongod or the in-memory mongomock used in tests) we fall back to two
sequential deletes and report that the operation was not transactional.
"""
from bson import ObjectId

from database import client, predictions_col, users_col


def _delete(user_id: str, session=None) -> dict:
    users = users_col.delete_one({"_id": ObjectId(user_id)}, session=session) if session else \
        users_col.delete_one({"_id": ObjectId(user_id)})
    preds = predictions_col.delete_many({"user_id": user_id}, session=session) if session else \
        predictions_col.delete_many({"user_id": user_id})
    return {"users_deleted": users.deleted_count, "predictions_deleted": preds.deleted_count}


def delete_user_and_predictions(user_id: str) -> dict:
    try:
        with client.start_session() as session:
            with session.start_transaction():
                result = _delete(user_id, session)
        return {**result, "transactional": True}
    except Exception:  # NotImplementedError (mongomock) or OperationFailure (standalone server)
        return {**_delete(user_id), "transactional": False}
