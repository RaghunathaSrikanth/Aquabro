#!/usr/bin/env python3
"""Simple DB initializer: runs schema.sql and creates data.db next to this file."""
import sqlite3
from pathlib import Path

here = Path(__file__).resolve().parent
schema = here / "schema.sql"
dbfile = here / "data.db"

if not schema.exists():
    print(f"schema.sql not found at {schema}")
    raise SystemExit(1)

s = schema.read_text()
conn = sqlite3.connect(str(dbfile))
conn.executescript(s)
conn.commit()
conn.close()
print(f"Initialized DB at {dbfile}")
