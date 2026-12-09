ALTER TABLE users ADD COLUMN entry_year INTEGER;
ALTER TABLE users ADD COLUMN gender TEXT;
ALTER TABLE users ADD COLUMN job TEXT;
ALTER TABLE users ADD COLUMN intro TEXT;
ALTER TABLE users ADD COLUMN dual INTEGER NOT NULL DEFAULT 0;
ALTER TABLE activities ADD COLUMN creator_id INTEGER REFERENCES users(id);
ALTER TABLE activities ADD COLUMN unit_id INTEGER;
ALTER TABLE activities ADD COLUMN public_contact TEXT;
ALTER TABLE activities ADD COLUMN wait_enabled INTEGER NOT NULL DEFAULT 0;
ALTER TABLE activities ADD COLUMN archived_at TEXT;
UPDATE activities SET creator_id=owner_id;
ALTER TABLE registrations ADD COLUMN scope_snapshot TEXT;
ALTER TABLE registrations ADD COLUMN version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE checkins ADD COLUMN ticket_id INTEGER;
ALTER TABLE recipients ADD COLUMN last_nudged_at TEXT;
ALTER TABLE notifications ADD COLUMN withdrawn_at TEXT;
ALTER TABLE notifications ADD COLUMN parent_id INTEGER;
ALTER TABLE notifications ADD COLUMN pinned INTEGER DEFAULT 0;
CREATE TABLE settlements(
 id INTEGER PRIMARY KEY,activity_id INTEGER UNIQUE REFERENCES activities(id),
 operator_id INTEGER REFERENCES users(id),settled_at TEXT,source_version INTEGER,
 roster_digest TEXT,count INTEGER,points INTEGER,total INTEGER);
INSERT INTO settlements(activity_id,operator_id,settled_at,source_version,count,points,total)
 SELECT a.id,a.settled_by,a.settled_at,a.version,count(p.id),a.points,coalesce(sum(p.amount),0)
 FROM activities a LEFT JOIN registrations r ON r.activity_id=a.id
 LEFT JOIN checkins c ON c.registration_id=r.id LEFT JOIN point_records p ON p.checkin_id=c.id
 WHERE a.status='settled' GROUP BY a.id;
ALTER TABLE point_records RENAME TO old_credits;
CREATE TABLE point_records(
 id INTEGER PRIMARY KEY AUTOINCREMENT,checkin_id INTEGER REFERENCES checkins(id),
 amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount<>0), credited_at TEXT NOT NULL,
 activity_id INTEGER REFERENCES activities(id),student_id INTEGER REFERENCES users(id),
 settlement_id INTEGER REFERENCES settlements(id),operator_id INTEGER REFERENCES users(id),
 source_record_id INTEGER REFERENCES point_records(id),ticket_id INTEGER UNIQUE,
 kind TEXT NOT NULL DEFAULT 'original',
 CHECK((kind='original' AND checkin_id IS NOT NULL AND amount>0) OR
 (kind='adjustment' AND ticket_id IS NOT NULL AND student_id IS NOT NULL AND activity_id IS NOT NULL)));
INSERT INTO point_records(id,checkin_id,amount,credited_at,activity_id,student_id,settlement_id,operator_id)
 SELECT p.id,p.checkin_id,p.amount,p.credited_at,r.activity_id,r.student_id,s.id,s.operator_id
 FROM old_credits p JOIN checkins c ON p.checkin_id=c.id JOIN registrations r ON c.registration_id=r.id
 LEFT JOIN settlements s ON s.activity_id=r.activity_id;
DROP TABLE old_credits;
CREATE UNIQUE INDEX original_once ON point_records(checkin_id) WHERE kind='original';
CREATE INDEX idx_credits ON point_records(student_id,credited_at,id);
CREATE TABLE IF NOT EXISTS installed_modules(name TEXT PRIMARY KEY);
