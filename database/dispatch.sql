CREATE TABLE dispatch_plans(
 id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id), payload TEXT NOT NULL,
 snapshot TEXT, planned_at TEXT, state TEXT NOT NULL, notice_id INTEGER REFERENCES notifications(id));
CREATE INDEX pending_dispatch ON dispatch_plans(state,planned_at);
