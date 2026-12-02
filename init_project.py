"""One-shot initialisation: verify MongoDB, create indexes, load the synthetic dataset, train the model."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml"), str(ROOT / "data")]

from database import client  # noqa: E402
from indexes import create_indexes  # noqa: E402
from train_model import ensure_dataset_loaded, train_and_save_model  # noqa: E402


def main() -> int:
    try:
        client.admin.command("ping")
    except Exception as exc:
        print(f"MongoDB not reachable ({exc}). Set MONGODB_URI or start mongod.")
        return 1
    create_indexes()
    print(f"Dataset records: {ensure_dataset_loaded()}")
    metrics = train_and_save_model()
    print("Model hold-out metrics:", {k: round(v, 3) if isinstance(v, float) else v for k, v in metrics.items()})
    print("Done. Start the API with: cd backend && uvicorn main:app --reload")
    return 0


if __name__ == "__main__":
    sys.exit(main())
