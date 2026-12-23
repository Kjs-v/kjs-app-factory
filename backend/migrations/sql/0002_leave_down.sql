CREATE FUNCTION leave_is_empty() RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM leave_requests) OR EXISTS (SELECT 1 FROM leave_ledger) THEN
    RAISE EXCEPTION 'leave data exists: restore a backup instead of going back';
  END IF;
END $$;
SELECT leave_is_empty();
DROP FUNCTION leave_is_empty();
DROP TABLE leave_ledger, leave_decisions, leave_days, leave_requests, leave_types;
DROP FUNCTION leave_not_own();
UPDATE roles SET permissions = array_remove(array_remove(array_remove(permissions, 'leave.decide'), 'leave.approve_hr'), 'leave.manage');
ALTER TABLE notifications DROP COLUMN data;
ALTER TABLE attendance_days DROP CONSTRAINT attendance_days_status_check;
ALTER TABLE attendance_days ADD CONSTRAINT attendance_days_status_check CHECK (status IN
  ('working','present','half_day','absent','holiday','weekly_off','punch_missing','needs_review','not_joined'));
