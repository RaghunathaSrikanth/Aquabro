CREATE TABLE IF NOT EXISTS detections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id INTEGER,
    class TEXT,
    confidence REAL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    date DATE
);

CREATE TABLE IF NOT EXISTS daily_count (
    date DATE,
    class_id INTEGER,
    class TEXT,
    count INTEGER,
    UNIQUE(date, class_id)
);

CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE
);
