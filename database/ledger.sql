CREATE VIEW IF NOT EXISTS credit_ledger AS
 SELECT p.id, coalesce(p.activity_id,r.activity_id) activity_id,
        coalesce(p.student_id,r.student_id) student_id,
        p.checkin_id,p.kind,p.ticket_id,p.source_record_id,p.amount,p.credited_at
 FROM point_records p LEFT JOIN checkins c ON c.id=p.checkin_id
 LEFT JOIN registrations r ON r.id=c.registration_id;
