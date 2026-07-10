import os
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///test.db"
os.environ["SECRET_KEY"] = "test"
os.environ["MINIO_ACCESS_KEY"] = "test"
os.environ["MINIO_SECRET_KEY"] = "test"

import sys
sys.path.insert(0, "/root/autodl-tmp/work")
from backend.main import app
print("FastAPI app loaded OK")
