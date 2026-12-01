PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    account TEXT NOT NULL UNIQUE CHECK(length(account) BETWEEN 1 AND 32),
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 50),
    role TEXT NOT NULL CHECK(role IN ('admin', 'student'))
);

CREATE TABLE IF NOT EXISTS activities (
    id INTEGER PRIMARY KEY,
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
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft', 'published', 'settled')),
    settled_at TEXT,
    CHECK((status='draft' AND checkin_code IS NULL) OR
          (status!='draft' AND location IS NOT NULL AND description IS NOT NULL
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
    id INTEGER PRIMARY KEY,
    activity_id INTEGER NOT NULL REFERENCES activities(id),
    student_id INTEGER NOT NULL REFERENCES users(id),
    registered_at TEXT NOT NULL,
    UNIQUE(activity_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_student ON registrations(student_id);
CREATE INDEX IF NOT EXISTS idx_roster ON registrations(activity_id, registered_at, id);

CREATE TABLE IF NOT EXISTS checkins (
    id INTEGER PRIMARY KEY,
    registration_id INTEGER NOT NULL UNIQUE REFERENCES registrations(id),
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS point_records (
    id INTEGER PRIMARY KEY,
    checkin_id INTEGER NOT NULL UNIQUE REFERENCES checkins(id),
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount > 0),
    credited_at TEXT NOT NULL
);
