CREATE TABLE registration_snapshots (
    registration_id INTEGER PRIMARY KEY REFERENCES registrations(id) ON DELETE CASCADE,
    college TEXT NOT NULL,
    major TEXT,
    entry_year INTEGER,
    class_name TEXT,
    source TEXT NOT NULL CHECK(source IN ('migration','registration','first_profile'))
);
INSERT INTO registration_snapshots
SELECT r.id,u.college,u.major,u.entry_year,u.class_name,'migration'
FROM registrations r JOIN users u ON u.id=r.student_id
WHERE trim(u.college)<>'';

CREATE TRIGGER registration_profile AFTER INSERT ON registrations
BEGIN
    INSERT INTO registration_snapshots
    SELECT NEW.id,college,major,entry_year,class_name,'registration'
    FROM users WHERE id=NEW.student_id AND trim(college)<>'';
END;

CREATE TRIGGER complete_first_profile AFTER UPDATE OF college ON users
WHEN coalesce(trim(OLD.college),'')='' AND trim(NEW.college)<>''
BEGIN
    INSERT OR IGNORE INTO registration_snapshots
    SELECT id,NEW.college,NEW.major,NEW.entry_year,NEW.class_name,'first_profile'
    FROM registrations WHERE student_id=NEW.id;
END;
