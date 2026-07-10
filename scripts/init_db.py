import os
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:////tmp/mammo_test.db"
os.environ["SECRET_KEY"] = "test"
os.environ["MINIO_ACCESS_KEY"] = "test"
os.environ["MINIO_SECRET_KEY"] = "test"

import sqlite3
conn = sqlite3.connect("/tmp/mammo_test.db")
conn.execute("CREATE TABLE IF NOT EXISTS dummy (id integer)")
conn.close()
print("SQLite OK, db created at /tmp/mammo_test.db")
