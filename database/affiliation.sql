ALTER TABLE users ADD COLUMN unit_type TEXT CHECK(unit_type IN ('college','department'));
UPDATE users SET unit_type=CASE
    WHEN EXISTS(SELECT 1 FROM units WHERE kind='college' AND name=users.department)
    THEN 'college' ELSE 'department' END
WHERE role='admin' AND department IS NOT NULL;
