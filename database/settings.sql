CREATE TABLE jobs(
 id INTEGER PRIMARY KEY, event_key TEXT UNIQUE NOT NULL, target_type TEXT,
 target_id TEXT, run_at TEXT, state TEXT, lease_until TEXT, attempts INTEGER DEFAULT 0,
 last_error TEXT
);
CREATE TABLE system_settings(
 id INTEGER PRIMARY KEY CHECK(id=1), term_start TEXT, term_end TEXT,
 demo INTEGER NOT NULL DEFAULT 1, version INTEGER DEFAULT 1
);
