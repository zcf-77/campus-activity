CREATE TABLE IF NOT EXISTS activity_scopes (
    activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    college TEXT NOT NULL DEFAULT '',major TEXT NOT NULL DEFAULT '',
    entry_year TEXT NOT NULL DEFAULT '',class_name TEXT NOT NULL DEFAULT '',
    PRIMARY KEY(activity_id,college,major,entry_year,class_name)
);
CREATE TABLE IF NOT EXISTS revisions (
    activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    editor_id INTEGER NOT NULL REFERENCES users(id),base_version INTEGER NOT NULL,
    draft_json TEXT NOT NULL,saved_at TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY(activity_id,editor_id)
);
CREATE TABLE IF NOT EXISTS collaborators (
    activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),task TEXT CHECK(task IN ('roster','checkin','notice')),
    expires_at TEXT NOT NULL,PRIMARY KEY(activity_id,user_id,task)
);
CREATE TABLE IF NOT EXISTS transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    sender_id INTEGER NOT NULL REFERENCES users(id),receiver_id INTEGER NOT NULL REFERENCES users(id),
    state TEXT NOT NULL DEFAULT 'pending',reason TEXT NOT NULL,created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,closed_at TEXT,version INTEGER NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS transfer_once ON transfers(activity_id) WHERE state='pending';
CREATE TABLE IF NOT EXISTS waitlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,activity_id INTEGER NOT NULL REFERENCES activities(id),
    student_id INTEGER NOT NULL REFERENCES users(id),joined_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('waiting','held','left','expired','confirmed','cancelled','invalid')),
    held_until TEXT,registration_id INTEGER UNIQUE REFERENCES registrations(id),
    closed_at TEXT,version INTEGER NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS queue_active ON waitlist(activity_id,student_id) WHERE state IN ('waiting','held');
CREATE INDEX IF NOT EXISTS queue_order ON waitlist(activity_id,state,joined_at,id);
