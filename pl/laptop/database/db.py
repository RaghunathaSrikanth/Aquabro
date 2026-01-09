import sqlite3
from datetime import date
import os

# Use absolute path to database file
db_path = os.path.join(os.path.dirname(__file__), "data.db")
db = sqlite3.connect(db_path, check_same_thread=False)
cur = db.cursor()

def ensure_class(name):
    cur.execute("INSERT OR IGNORE INTO classes(name) VALUES(?)", (name,))
    cur.execute("SELECT id FROM classes WHERE name = ?", (name,))
    row = cur.fetchone()
    return row[0]

def insert_detection(cls_name, conf):
    today = date.today()
    # ensure class exists and get id
    class_id = ensure_class(cls_name)

    cur.execute(
        "INSERT INTO detections(class_id, class, confidence, date) VALUES (?,?,?,?)",
        (class_id, cls_name, conf, today)
    )

    cur.execute("""
        INSERT INTO daily_count(date, class_id, class, count)
        VALUES(?,?,?,1)
        ON CONFLICT(date, class_id)
        DO UPDATE SET count = count + 1
    """, (today, class_id, cls_name))

    db.commit()

def get_counts_by_date(target_date):
    cur.execute("SELECT class, count FROM daily_count WHERE date = ?", (target_date,))
    return cur.fetchall()

def get_live_counts():
    cur.execute("SELECT class, SUM(count) as total FROM daily_count GROUP BY class ORDER BY total DESC")
    return cur.fetchall()

