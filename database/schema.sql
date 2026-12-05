PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account TEXT NOT NULL UNIQUE CHECK(length(account) BETWEEN 1 AND 32),
    password_hash TEXT NOT NULL,
    student_no TEXT UNIQUE, college TEXT, major TEXT, class_name TEXT, department TEXT,
    mobile TEXT, email TEXT, avatar_key TEXT,
    enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
    hide_time_help INTEGER NOT NULL DEFAULT 0 CHECK(hide_time_help IN (0,1)),
    must_change INTEGER NOT NULL DEFAULT 0 CHECK(must_change IN (0,1)),
    temp_claimed INTEGER NOT NULL DEFAULT 0 CHECK(temp_claimed IN (0,1)),
    temp_expires_at TEXT,
    version INTEGER NOT NULL DEFAULT 1, session_version INTEGER NOT NULL DEFAULT 1,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 50),
    role TEXT NOT NULL CHECK(role IN ('admin', 'student'))
);

CREATE TABLE IF NOT EXISTS activities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 100),
    location TEXT CHECK(length(trim(location)) BETWEEN 1 AND 100),
    description TEXT CHECK(length(trim(description)) BETWEEN 1 AND 2000),
    capacity INTEGER CHECK(capacity IS NULL OR (typeof(capacity)='integer' AND capacity > 0)),
    points INTEGER CHECK(points IS NULL OR (typeof(points)='integer' AND points > 0)),
    reg_start TEXT,
    reg_end TEXT,
    start_at TEXT,
    end_at TEXT,
    checkin_start TEXT,
    checkin_end TEXT,
    checkin_code TEXT,
    category TEXT DEFAULT '其他活动', organizer TEXT, cover_key TEXT,
    published_at TEXT, cancelled_at TEXT, cancel_reason TEXT, settled_by INTEGER REFERENCES users(id),
    version INTEGER NOT NULL DEFAULT 1, schedule_mode TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft', 'published', 'settled', 'cancelled')),
    settled_at TEXT,
    CHECK((status='cancelled' AND cancelled_at IS NOT NULL AND length(trim(cancel_reason))>0
           AND cancel_reason IS NOT NULL AND checkin_code IS NULL) OR (status='draft' AND checkin_code IS NULL) OR
          (status IN ('published','settled') AND location IS NOT NULL AND description IS NOT NULL
           AND capacity IS NOT NULL AND points IS NOT NULL
           AND reg_start IS NOT NULL AND reg_end IS NOT NULL
           AND start_at IS NOT NULL AND end_at IS NOT NULL
           AND checkin_start IS NOT NULL AND checkin_end IS NOT NULL
           AND reg_start < reg_end AND reg_end <= start_at
           AND start_at <= checkin_start AND checkin_start < checkin_end
           AND checkin_end <= end_at AND checkin_code IS NOT NULL
           AND checkin_code GLOB '[0-9][0-9][0-9][0-9][0-9][0-9]')),
    CHECK((status='settled' AND settled_at IS NOT NULL AND settled_at >= end_at)
          OR (status!='settled' AND settled_at IS NULL))
);
CREATE INDEX IF NOT EXISTS idx_owner_status ON activities(owner_id, status, start_at);

CREATE TABLE IF NOT EXISTS registrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id INTEGER NOT NULL REFERENCES activities(id),
    student_id INTEGER NOT NULL REFERENCES users(id),
    registered_at TEXT NOT NULL,
    withdrawn_at TEXT, change_exit INTEGER NOT NULL DEFAULT 0 CHECK(change_exit IN (0,1))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_active ON registrations(activity_id,student_id) WHERE withdrawn_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_student ON registrations(student_id);
CREATE INDEX IF NOT EXISTS idx_roster ON registrations(activity_id, registered_at, id);

CREATE TABLE IF NOT EXISTS checkins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    registration_id INTEGER NOT NULL UNIQUE REFERENCES registrations(id),
    checked_at TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'code', operator_id INTEGER REFERENCES users(id), reason TEXT,
    CHECK ((method='code' AND operator_id IS NULL AND reason IS NULL) OR
           (method='manual' AND operator_id IS NOT NULL AND reason IS NOT NULL AND length(trim(reason)) BETWEEN 1 AND 500))
);

CREATE TABLE IF NOT EXISTS point_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    checkin_id INTEGER NOT NULL UNIQUE REFERENCES checkins(id),
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount > 0),
    credited_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_credits ON point_records(credited_at,id);
CREATE TABLE IF NOT EXISTS admin_grants (
    admin_id INTEGER NOT NULL REFERENCES users(id), permission TEXT NOT NULL
        CHECK(permission IN ('student_manage','campus_publish')),
    granted_at TEXT NOT NULL, PRIMARY KEY(admin_id,permission)
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER REFERENCES users(id),
    activity_id INTEGER REFERENCES activities(id),
    kind TEXT NOT NULL CHECK(kind IN ('system','activity','campus')),
    title TEXT NOT NULL, body TEXT NOT NULL, scope TEXT NOT NULL,
    sent_at TEXT NOT NULL, event_key TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_dispatch ON notifications(sender_id,activity_id,sent_at);
CREATE TABLE IF NOT EXISTS recipients (
    notice_id INTEGER NOT NULL REFERENCES notifications(id),
    user_id INTEGER NOT NULL REFERENCES users(id), read_at TEXT,
    PRIMARY KEY(notice_id,user_id)
);
CREATE INDEX IF NOT EXISTS idx_inbox ON recipients(user_id,read_at,notice_id);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL, target_type TEXT NOT NULL, target_id TEXT NOT NULL,
    outcome TEXT NOT NULL, summary TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit ON audit_logs(target_type,target_id,created_at);
CREATE TABLE IF NOT EXISTS request_receipts (
    user_id INTEGER NOT NULL REFERENCES users(id), request_key TEXT NOT NULL,
    operation TEXT NOT NULL, fingerprint TEXT NOT NULL, result TEXT NOT NULL,
    created_at TEXT NOT NULL, PRIMARY KEY(user_id,request_key)
);
