import os
import sys

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///test.db"
os.environ["SECRET_KEY"] = "test"
os.environ["MINIO_ACCESS_KEY"] = "test"
os.environ["MINIO_SECRET_KEY"] = "test"

sys.path.insert(0, "/root/autodl-tmp/work")
sys.path.insert(0, "/root/autodl-tmp/work/engine")

# Test DFFDG import
from dffdg import DFFDG
print(f"DFFDG loaded: {type(DFFDG)}")

# Test LAS-GAM import
import importlib.util
lasgam_path = "/root/autodl-tmp/work/engine/lasgam-128-6.py"
spec = importlib.util.spec_from_file_location("lasgam_module", lasgam_path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
GMIC = mod.GMIC
print(f"GMIC loaded: {type(GMIC)}")

# Now test full app import
from backend.main import app
print("FastAPI app loaded OK")
