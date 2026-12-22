-- Leave. Balances are never stored as one number: they are the sum of an append-only ledger.

CREATE TABLE leave_types (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE CHECK (code = upper(btrim(code)) AND length(code) BETWEEN 1 AND 10),
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 60),
  paid boolean NOT NULL DEFAULT true,
  half_day boolean NOT NULL DEFAULT true,
  uses_balance boolean NOT NULL DEFAULT true, -- false: as many days as HR approves
  credit_every text NOT NULL DEFAULT 'never' CHECK (credit_every IN ('never','month','year')),
  credit_days numeric(4,1) NOT NULL DEFAULT 0 CHECK (credit_days BETWEEN 0 AND 366 AND credit_days * 2 = trunc(credit_days * 2)),
  credit_from date, -- no automatic days before this
  carry_max numeric(5,1) CHECK (carry_max >= 0 AND carry_max * 2 = trunc(carry_max * 2)), -- days kept at the end of the year. Empty = all
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (paid OR NOT uses_balance),
  CHECK (credit_every = 'never' OR (uses_balance AND credit_days > 0 AND credit_from IS NOT NULL))
);

CREATE TABLE leave_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  type_id uuid NOT NULL REFERENCES leave_types ON DELETE RESTRICT,
  start_day date NOT NULL,
  end_day date NOT NULL,
  half text NOT NULL DEFAULT '' CHECK (half IN ('','first','second')),
  days numeric(5,1) NOT NULL CHECK (days > 0), -- working days only
  paid_days numeric(5,1) CHECK (paid_days BETWEEN 0 AND days), -- empty until HR approves
  extra_as text CHECK (extra_as IN ('unpaid','advance')), -- what HR decided for days above the balance
  reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 3 AND 500),
  state text NOT NULL DEFAULT 'manager' CHECK (state IN ('manager','hr','approved','rejected','cancelled')),
  cancel_from date, -- the person asks to take back this day and all later ones; HR decides
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, employee_id),
  CHECK (end_day >= start_day AND end_day - start_day <= 366),
  CHECK (half = '' OR start_day = end_day),
  CHECK ((state = 'approved') = (paid_days IS NOT NULL)),
  CHECK (cancel_from IS NULL OR (state = 'approved' AND cancel_from BETWEEN start_day AND end_day))
);
CREATE INDEX ix_leave_requests_person ON leave_requests (employee_id, start_day DESC);
CREATE INDEX ix_leave_requests_waiting ON leave_requests (created_at, id) WHERE state IN ('manager','hr') OR cancel_from IS NOT NULL;
CREATE INDEX ix_leave_requests_dates ON leave_requests (start_day, end_day) WHERE state = 'approved';

-- One row for each day of a waiting or approved leave. The primary key makes two leaves on one day impossible.
CREATE TABLE leave_days (
  employee_id uuid NOT NULL,
  day date NOT NULL,
  request_id uuid NOT NULL,
  part numeric(2,1) NOT NULL CHECK (part IN (0.5, 1)),
  paid numeric(2,1) CHECK (paid BETWEEN 0 AND part), -- empty until HR approves
  PRIMARY KEY (employee_id, day),
  FOREIGN KEY (request_id, employee_id) REFERENCES leave_requests (id, employee_id) ON DELETE RESTRICT
);
CREATE INDEX ix_leave_days_request ON leave_days (request_id);

CREATE TABLE leave_decisions ( -- append-only
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  request_id uuid NOT NULL REFERENCES leave_requests ON DELETE RESTRICT,
  step text NOT NULL CHECK (step IN ('manager','hr','cancel')),
  decision text NOT NULL CHECK (decision IN ('approved','rejected','skipped')),
  decided_by uuid REFERENCES employees ON DELETE RESTRICT, -- empty = the system skipped the step
  note text,
  decided_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((decision = 'skipped') = (decided_by IS NULL)),
  CHECK (decision <> 'rejected' OR length(btrim(coalesce(note,''))) >= 3)
);
CREATE INDEX ix_leave_decisions_request ON leave_decisions (request_id, id);
CREATE FUNCTION leave_not_own() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM leave_requests WHERE id = NEW.request_id AND employee_id = NEW.decided_by) THEN
    RAISE EXCEPTION 'nobody decides on their own leave' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER leave_decisions_not_own BEFORE INSERT ON leave_decisions FOR EACH ROW EXECUTE FUNCTION leave_not_own();
CREATE TRIGGER leave_decisions_append_only BEFORE UPDATE OR DELETE ON leave_decisions FOR EACH ROW EXECUTE FUNCTION refuse_change();
CREATE TRIGGER leave_decisions_no_truncate BEFORE TRUNCATE ON leave_decisions FOR EACH STATEMENT EXECUTE FUNCTION refuse_change();

CREATE TABLE leave_ledger ( -- append-only: a mistake is corrected with a new row
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  type_id uuid NOT NULL REFERENCES leave_types ON DELETE RESTRICT,
  days numeric(5,1) NOT NULL CHECK (days <> 0 AND days * 2 = trunc(days * 2)),
  kind text NOT NULL CHECK (kind IN ('credit','manual','used','returned','expired')),
  day date NOT NULL,
  request_id uuid REFERENCES leave_requests ON DELETE RESTRICT,
  note text,
  created_by uuid REFERENCES employees ON DELETE RESTRICT, -- empty = the system
  dedupe_key text NOT NULL UNIQUE, -- the same credit can't be given twice
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (kind NOT IN ('used','expired') OR days < 0),
  CHECK (kind NOT IN ('credit','returned') OR days > 0),
  CHECK ((kind IN ('used','returned')) = (request_id IS NOT NULL)),
  CHECK (kind <> 'manual' OR (created_by IS NOT NULL AND created_by <> employee_id AND length(btrim(coalesce(note,''))) >= 3))
);
CREATE INDEX ix_leave_ledger_person ON leave_ledger (employee_id, type_id, day);
CREATE TRIGGER leave_ledger_append_only BEFORE UPDATE OR DELETE ON leave_ledger FOR EACH ROW EXECUTE FUNCTION refuse_change();
CREATE TRIGGER leave_ledger_no_truncate BEFORE TRUNCATE ON leave_ledger FOR EACH STATEMENT EXECUTE FUNCTION refuse_change();

-- A leave day shows in the attendance
ALTER TABLE attendance_days DROP CONSTRAINT attendance_days_status_check;
ALTER TABLE attendance_days ADD CONSTRAINT attendance_days_status_check CHECK (status IN
  ('working','present','half_day','absent','holiday','weekly_off','punch_missing','needs_review','not_joined','on_leave','half_leave'));

-- Facts of a message, so the phone can say it in the person's own language
ALTER TABLE notifications ADD COLUMN data jsonb NOT NULL DEFAULT '{}';

-- The new rights go to the roles that already do this kind of work
UPDATE roles SET permissions = array_append(permissions, 'leave.decide') WHERE 'corrections.decide' = ANY (permissions);
UPDATE roles SET permissions = permissions || ARRAY['leave.approve_hr','leave.manage'] WHERE 'employees.manage' = ANY (permissions);

-- Ordinary types to start with. No automatic days: HR fills in the company's own numbers
INSERT INTO leave_types (code, name, paid, uses_balance) VALUES
  ('CL', 'Casual leave', true, true), ('SL', 'Sick leave', true, true), ('EL', 'Earned leave', true, true), ('LWP', 'Leave without pay', false, false);

GRANT SELECT, INSERT, UPDATE ON leave_types, leave_requests, leave_days TO kjs_app;
GRANT SELECT, INSERT ON leave_decisions, leave_ledger TO kjs_app;
GRANT DELETE ON leave_days TO kjs_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO kjs_app;
