"""Startup script: sets env and launches FastAPI on port 6006."""
import os
import sys

# Load .env from work directory (for API keys etc.)
_ENV_PATH = "/root/autodl-tmp/work/.env"
if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k not in os.environ:
                    os.environ[k] = v

# MUST set env BEFORE importing any backend modules
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:////root/autodl-tmp/work/data/mammocopilot.db")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("MINIO_ACCESS_KEY", "test")
os.environ.setdefault("MINIO_SECRET_KEY", "test")
os.environ["LASGAM_CHECKPOINT"] = "/root/autodl-tmp/work/checkpoints/lasgam_best.pth"
os.environ["DFFDG_CHECKPOINT"] = "/root/autodl-tmp/work/checkpoints/dffdg_best.pth"

sys.path.insert(0, "/root/autodl-tmp/work")
from backend.main import app
import uvicorn
uvicorn.run(app, host="0.0.0.0", port=6006)
