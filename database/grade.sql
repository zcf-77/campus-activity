CREATE TABLE IF NOT EXISTS unit_aliases (
    unit_id INTEGER NOT NULL REFERENCES units(id),
    old_name TEXT NOT NULL,
    merged_at TEXT NOT NULL,
    PRIMARY KEY(unit_id, old_name)
);
CREATE INDEX IF NOT EXISTS idx_unit_alias_name ON unit_aliases(old_name);
INSERT OR IGNORE INTO units(kind,name,parent_id)
SELECT DISTINCT 'grade', CAST(u.entry_year AS TEXT), m.id
FROM users u JOIN units c ON c.kind='college' AND c.name=u.college AND c.enabled=1
JOIN units m ON m.parent_id=c.id AND m.kind='major' AND m.name=u.major AND m.enabled=1
JOIN units b ON b.parent_id=m.id AND b.kind='class' AND b.name=u.class_name AND b.enabled=1
WHERE u.role='student' AND u.entry_year BETWEEN 1900 AND 9999;
INSERT OR IGNORE INTO units(kind,name,parent_id)
SELECT DISTINCT 'class', b.name, g.id
FROM users u JOIN units c ON c.kind='college' AND c.name=u.college AND c.enabled=1
JOIN units m ON m.parent_id=c.id AND m.kind='major' AND m.name=u.major AND m.enabled=1
JOIN units g ON g.parent_id=m.id AND g.kind='grade' AND g.name=CAST(u.entry_year AS TEXT)
JOIN units b ON b.parent_id=m.id AND b.kind='class' AND b.name=u.class_name AND b.enabled=1
WHERE u.role='student';
