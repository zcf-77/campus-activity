CREATE TABLE IF NOT EXISTS units(
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, parent_id INTEGER REFERENCES units(id),
 enabled INTEGER NOT NULL DEFAULT 1, version INTEGER NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS units_distinct ON units(kind,name,coalesce(parent_id,0));
CREATE TABLE IF NOT EXISTS grants(
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), capability TEXT NOT NULL,
 scope TEXT NOT NULL DEFAULT '', valid_from TEXT NOT NULL, valid_to TEXT, revoked_at TEXT,
 granted_by INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS grants_user ON grants(user_id,capability);
CREATE TABLE IF NOT EXISTS identifiers(
 normalized TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), token_hash TEXT UNIQUE NOT NULL,
 device TEXT, issued_at TEXT, last_seen TEXT, expires_at TEXT, revoked_at TEXT,session_version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS login_events(
 id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),source_key TEXT,device TEXT,result TEXT,occurred_at TEXT
);
CREATE INDEX IF NOT EXISTS login_limit ON login_events(source_key,occurred_at);
CREATE TABLE IF NOT EXISTS preferences(
 user_id INTEGER REFERENCES users(id),channel TEXT,enabled INTEGER,PRIMARY KEY(user_id,channel)
);
CREATE TABLE IF NOT EXISTS challenges(
 id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),session_ref TEXT,purpose TEXT,channel TEXT,
 code_hash TEXT,attempts INTEGER DEFAULT 0,sent_at TEXT,expires_at TEXT,consumed_at TEXT,status TEXT
);
CREATE TABLE IF NOT EXISTS tickets(
 id INTEGER PRIMARY KEY,kind TEXT NOT NULL,applicant_id INTEGER REFERENCES users(id),recovery_ref TEXT UNIQUE,
 activity_id INTEGER REFERENCES activities(id),registration_id INTEGER REFERENCES registrations(id),
 record_id INTEGER REFERENCES point_records(id),assignee_id INTEGER REFERENCES users(id),
 scope TEXT,capability TEXT,state TEXT DEFAULT 'pending',reason TEXT,comment TEXT,media_key TEXT,
 due_at TEXT,submitted_at TEXT,closed_at TEXT,version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ticket_list ON tickets(kind,state,activity_id);
CREATE TABLE IF NOT EXISTS ticket_events(
 id INTEGER PRIMARY KEY,ticket_id INTEGER REFERENCES tickets(id),actor_id INTEGER REFERENCES users(id),
 action TEXT,from_state TEXT,to_state TEXT,comment TEXT,created_at TEXT
);
INSERT OR IGNORE INTO units(kind,name) VALUES
 ('college','计算机与信息工程学院'),('college','经济与金融学院'),('college','管理学院'),('college','会计学院'),
 ('college','外国语学院'),('college','法学院'),('college','人文学院'),('college','艺术与设计学院'),
 ('college','体育学院'),('college','国际教育学院'),
 ('department','学校办公室'),('department','教务处'),('department','学生工作处'),('department','校团委'),
 ('department','信息化管理中心'),('department','图书馆'),('department','科研处'),('department','招生就业处'),
 ('department','后勤服务处'),('department','校园文化中心');
INSERT OR IGNORE INTO units(kind,name,parent_id) SELECT 'major',column1,id FROM units,
 (VALUES ('软件工程'),('计算机科学与技术'),('网络工程'),('人工智能'),('数据科学与大数据技术'))
 WHERE units.kind='college' AND units.name='计算机与信息工程学院';
