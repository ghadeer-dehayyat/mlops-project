import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]

MODEL_PATH = Path(
    os.getenv("MODEL_PATH", str(ROOT_DIR / "models" / "model.joblib"))
)