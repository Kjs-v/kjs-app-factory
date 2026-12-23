-- KJS People: first schema (PostgreSQL 17). Run by Alembic as the owner role (kjs_owner).
-- The app connects as kjs_app, which owns nothing. Never edit this file once it is on a shared server:
-- add a new migration instead. Rules in words: docs/DATA-MODEL.md
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE FUNCTION refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'append-only: % on % is not allowed', TG_OP, TG_TABLE_NAME USING ERRCODE = 'restrict_violation'; END $$;

-- ---------- Workplace ----------
CREATE TABLE sites (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE CHECK (code = upper(btrim(code)) AND code <> ''),
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  lat numeric(9,6) NOT NULL CHECK (lat BETWEEN -90 AND 90),
  lng numeric(9,6) NOT NULL CHECK (lng BETWEEN -180 AND 180),
  address text NOT NULL DEFAULT '',
  radius_m int NOT NULL DEFAULT 150 CHECK (radius_m BETWEEN 20 AND 5000),
  -- What happens to a punch outside the circle
  outside_policy text NOT NULL DEFAULT 'block' CHECK (outside_policy IN ('block','review')),
  -- off: no selfie. photo: selfie kept, not matched. review: a mismatch is accepted and marked. block: a mismatch is refused
  face_policy text NOT NULL DEFAULT 'block' CHECK (face_policy IN ('off','photo','review','block')),
  gps_tolerance_m int NOT NULL DEFAULT 30 CHECK (gps_tolerance_m BETWEEN 0 AND 100), -- GPS error forgiven at the edge
  max_accuracy_m int NOT NULL DEFAULT 100 CHECK (max_accuracy_m BETWEEN 20 AND 500), -- a worse reading is refused or marked
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE shifts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL UNIQUE,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);
-- Times and rules of a shift, by date. Changing a shift adds a row; it never edits an old one that was in use.
CREATE TABLE shift_versions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  shift_id uuid NOT NULL REFERENCES shifts ON DELETE RESTRICT,
  valid daterange NOT NULL CHECK (NOT isempty(valid) AND NOT lower_inf(valid) AND lower_inc(valid)),
  start_time time NOT NULL,
  end_time time NOT NULL CHECK (end_time <> start_time),
  crosses_midnight boolean GENERATED ALWAYS AS (end_time < start_time) STORED,
  weekly_offs smallint[] NOT NULL DEFAULT '{7}' CHECK (weekly_offs <@ ARRAY[1,2,3,4,5,6,7]::smallint[]),
  half_day_minutes int NOT NULL CHECK (half_day_minutes BETWEEN 1 AND 960),
  created_at timestamptz NOT NULL DEFAULT now(),
  EXCLUDE USING gist (shift_id WITH =, valid WITH &&)
);
CREATE TABLE holidays (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  day date NOT NULL,
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  site_id uuid REFERENCES sites ON DELETE RESTRICT, -- empty = all sites
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE NULLS NOT DISTINCT (day, site_id)
);

-- ---------- People ----------
CREATE TABLE employees (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_code text NOT NULL UNIQUE CHECK (employee_code = upper(btrim(employee_code)) AND employee_code <> ''),
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  phone text,
  email text CHECK (email = lower(btrim(email)) AND email <> ''),
  department text NOT NULL DEFAULT '',
  job_title text NOT NULL DEFAULT '',
  joined_on date NOT NULL,
  left_on date,
  status text NOT NULL DEFAULT 'invited' CHECK (status IN ('invited','active','left')),
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (left_on >= joined_on),
  CHECK (status <> 'left' OR left_on IS NOT NULL)
);
CREATE UNIQUE INDEX uq_employees_email ON employees (email) WHERE email IS NOT NULL AND status <> 'left';
CREATE TABLE employee_assignments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  site_id uuid NOT NULL REFERENCES sites ON DELETE RESTRICT,
  shift_id uuid NOT NULL REFERENCES shifts ON DELETE RESTRICT,
  supervisor_id uuid REFERENCES employees ON DELETE RESTRICT CHECK (supervisor_id <> employee_id),
  valid daterange NOT NULL CHECK (NOT isempty(valid) AND NOT lower_inf(valid) AND lower_inc(valid)),
  created_at timestamptz NOT NULL DEFAULT now(),
  EXCLUDE USING gist (employee_id WITH =, valid WITH &&)
);
CREATE INDEX ix_assignments_supervisor ON employee_assignments (supervisor_id);
CREATE INDEX ix_assignments_site ON employee_assignments (site_id);
-- Face used for matching. Personal data: the template is encrypted by the app and deleted on request or on leaving.
CREATE TABLE face_enrolments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  template bytea,
  model text NOT NULL,
  photo_key text,
  state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','approved','rejected','removed')),
  consent_at timestamptz NOT NULL,
  decided_by uuid REFERENCES employees ON DELETE RESTRICT,
  decided_at timestamptz,
  note text,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (decided_by <> employee_id), -- nobody approves their own face
  CHECK (state <> 'approved' OR decided_by IS NOT NULL),
  CHECK (state <> 'rejected' OR (decided_by IS NOT NULL AND length(btrim(coalesce(note,''))) >= 3)),
  CHECK ((state IN ('pending','approved')) = (template IS NOT NULL)) -- a face no longer in use keeps no template
);
CREATE UNIQUE INDEX uq_face_one_pending ON face_enrolments (employee_id) WHERE state = 'pending';
CREATE UNIQUE INDEX uq_face_one_approved ON face_enrolments (employee_id) WHERE state = 'approved';
CREATE TABLE notice_acceptances ( -- which privacy notice a person accepted, and when
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  notice_version text NOT NULL,
  language text NOT NULL,
  accepted_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (employee_id, notice_version)
);

-- ---------- Login and access ----------
CREATE TABLE devices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  platform text NOT NULL CHECK (platform IN ('android','ios')),
  model text NOT NULL DEFAULT '',
  app_version text NOT NULL DEFAULT '',
  push_token text,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, employee_id)
);
CREATE UNIQUE INDEX uq_devices_one_active ON devices (employee_id) WHERE active;
CREATE TABLE login_codes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  kind text NOT NULL CHECK (kind IN ('email','activation')),
  code_hash text NOT NULL,
  tries smallint NOT NULL DEFAULT 0 CHECK (tries BETWEEN 0 AND 5),
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  replaced_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_login_codes_one_open ON login_codes (employee_id, kind) WHERE used_at IS NULL AND replaced_at IS NULL;
-- One row per login: phone (device_id) or web (device_id empty)
CREATE TABLE sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  device_id uuid,
  revoked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (device_id, employee_id) REFERENCES devices (id, employee_id)
);
CREATE INDEX ix_sessions_open ON sessions (employee_id) WHERE revoked_at IS NULL;
CREATE TABLE refresh_tokens (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id uuid NOT NULL REFERENCES sessions ON DELETE CASCADE,
  token_hash text NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_refresh_tokens_session ON refresh_tokens (session_id);
CREATE TABLE roles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL UNIQUE,
  permissions text[] NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE employee_roles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  role_id uuid NOT NULL REFERENCES roles ON DELETE RESTRICT,
  scope text NOT NULL CHECK (scope IN ('own','team','site','all')),
  site_id uuid REFERENCES sites ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((scope = 'site') = (site_id IS NOT NULL)),
  UNIQUE NULLS NOT DISTINCT (employee_id, role_id, scope, site_id)
);

-- ---------- Attendance ----------
CREATE TABLE corrections (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  day date NOT NULL,
  asked_in timestamptz NOT NULL,
  asked_out timestamptz,
  reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 3 AND 300),
  state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','approved','rejected','cancelled')),
  decided_by uuid REFERENCES employees ON DELETE RESTRICT,
  decided_at timestamptz,
  decision_note text,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, employee_id),
  CHECK (asked_out > asked_in AND asked_out <= asked_in + interval '16 hours'),
  CHECK (decided_by <> employee_id), -- nobody decides their own
  CHECK ((state IN ('approved','rejected')) = (decided_by IS NOT NULL AND decided_at IS NOT NULL)),
  CHECK (state <> 'rejected' OR length(btrim(coalesce(decision_note,''))) >= 3)
);
CREATE UNIQUE INDEX uq_corrections_one_pending ON corrections (employee_id, day) WHERE state = 'pending';
CREATE INDEX ix_corrections_pending ON corrections (created_at) WHERE state = 'pending';

CREATE TABLE punches ( -- append-only: the truth
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  client_event_id uuid NOT NULL UNIQUE,
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  payload_hash text NOT NULL, -- same event id with other content is refused, not merged
  kind text NOT NULL CHECK (kind IN ('in','out')),
  work_day date NOT NULL, -- the day the shift started, so a night shift stays on one day
  phone_time timestamptz,
  trusted_time timestamptz NOT NULL,
  received_at timestamptz NOT NULL DEFAULT now(),
  site_id uuid REFERENCES sites ON DELETE RESTRICT,
  distance_m int CHECK (distance_m >= 0),
  flags text[] NOT NULL DEFAULT '{}',
  needs_review boolean NOT NULL DEFAULT false,
  face_result text NOT NULL DEFAULT 'not_checked' CHECK (face_result IN
    ('not_checked','match','mismatch','no_face','many_faces', 'too_small','not_enrolled','unavailable')),
  face_score real,
  source text NOT NULL CHECK (source IN ('phone','supervisor','correction')),
  device_id uuid,
  entered_by uuid REFERENCES employees ON DELETE RESTRICT,
  correction_id uuid,
  reason text,
  FOREIGN KEY (device_id, employee_id) REFERENCES devices (id, employee_id),
  FOREIGN KEY (correction_id, employee_id) REFERENCES corrections (id, employee_id),
  UNIQUE (correction_id, kind), -- approving twice can't add the punches twice
  CHECK ((source = 'phone') = (device_id IS NOT NULL)),
  CHECK (source <> 'phone' OR phone_time IS NOT NULL),
  CHECK ((source = 'correction') = (correction_id IS NOT NULL)),
  CHECK (source <> 'supervisor' OR (entered_by IS NOT NULL AND length(btrim(coalesce(reason,''))) >= 3)),
  CHECK (entered_by <> employee_id)
);
CREATE INDEX ix_punches_person_day ON punches (employee_id, work_day);
CREATE INDEX ix_punches_review ON punches (trusted_time) WHERE needs_review;
CREATE TRIGGER punches_append_only BEFORE UPDATE OR DELETE ON punches FOR EACH ROW EXECUTE FUNCTION refuse_change();
CREATE TRIGGER punches_no_truncate BEFORE TRUNCATE ON punches FOR EACH STATEMENT EXECUTE FUNCTION refuse_change();

-- The decision on a punch marked "Needs review". Separate, because a punch can't be edited.
CREATE TABLE punch_reviews (
  punch_id uuid PRIMARY KEY REFERENCES punches ON DELETE RESTRICT, -- one decision per punch
  decision text NOT NULL CHECK (decision IN ('accepted','rejected')),
  decided_by uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  note text,
  decided_at timestamptz NOT NULL DEFAULT now(),
  CHECK (decision <> 'rejected' OR length(btrim(coalesce(note,''))) >= 3)
);
CREATE FUNCTION review_not_own() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM punches WHERE id = NEW.punch_id AND employee_id = NEW.decided_by) THEN
    RAISE EXCEPTION 'nobody reviews their own punch' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER punch_reviews_not_own BEFORE INSERT OR UPDATE ON punch_reviews FOR EACH ROW EXECUTE FUNCTION review_not_own();

-- Refused punches, so HR can see who was stopped and why. No exact location here.
CREATE TABLE punch_attempts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  client_event_id uuid NOT NULL,
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  site_id uuid REFERENCES sites ON DELETE RESTRICT,
  kind text NOT NULL CHECK (kind IN ('in','out')),
  code text NOT NULL,
  distance_m int,
  accuracy_m int,
  face_score real,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_attempts_time ON punch_attempts (created_at, id);
CREATE INDEX ix_attempts_event ON punch_attempts (client_event_id);
CREATE INDEX ix_attempts_person ON punch_attempts (employee_id, created_at);

-- Personal data that expires. Deleting a row here never touches the punch.
CREATE TABLE punch_locations (
  punch_id uuid PRIMARY KEY REFERENCES punches ON DELETE RESTRICT,
  lat numeric(9,6) NOT NULL CHECK (lat BETWEEN -90 AND 90),
  lng numeric(9,6) NOT NULL CHECK (lng BETWEEN -180 AND 180),
  accuracy_m int CHECK (accuracy_m >= 0),
  delete_after date NOT NULL
);
CREATE INDEX ix_punch_locations_expiry ON punch_locations (delete_after);
CREATE TABLE punch_photos (
  punch_id uuid PRIMARY KEY REFERENCES punches ON DELETE RESTRICT,
  file_key text NOT NULL UNIQUE,
  uploaded_at timestamptz,
  delete_after date NOT NULL
);
CREATE INDEX ix_punch_photos_expiry ON punch_photos (delete_after);

CREATE TABLE attendance_days ( -- worked out from the punches; can be rebuilt
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  day date NOT NULL,
  status text NOT NULL CHECK (status IN ('working','present','half_day','absent','holiday','weekly_off','punch_missing','needs_review','not_joined')),
  worked_minutes int NOT NULL DEFAULT 0 CHECK (worked_minutes BETWEEN 0 AND 1440),
  late_minutes int NOT NULL DEFAULT 0 CHECK (late_minutes >= 0), -- information only, never a status
  first_in timestamptz,
  last_out timestamptz CHECK (last_out >= first_in),
  flags text[] NOT NULL DEFAULT '{}',
  site_id uuid REFERENCES sites ON DELETE RESTRICT,
  shift_version_id uuid REFERENCES shift_versions ON DELETE RESTRICT,
  calculated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (employee_id, day)
);
CREATE INDEX ix_days_day_site_status ON attendance_days (day, site_id, status);
CREATE TABLE month_locks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  month date NOT NULL CHECK (extract(day FROM month) = 1),
  site_id uuid NOT NULL REFERENCES sites ON DELETE RESTRICT, -- "all sites" = one row per site
  locked_by uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  locked_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (month, site_id)
);
-- The last line of defence: a day in a locked month can't change, whatever the code does.
CREATE FUNCTION refuse_locked_day() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r attendance_days;
BEGIN
  IF TG_OP <> 'INSERT' AND EXISTS (SELECT 1 FROM month_locks WHERE site_id = OLD.site_id AND month = date_trunc('month', OLD.day)::date) THEN
    RAISE EXCEPTION 'month is locked' USING ERRCODE = 'restrict_violation';
  END IF;
  IF TG_OP <> 'DELETE' AND EXISTS (SELECT 1 FROM month_locks WHERE site_id = NEW.site_id AND month = date_trunc('month', NEW.day)::date) THEN
    RAISE EXCEPTION 'month is locked' USING ERRCODE = 'restrict_violation';
  END IF;
  r := CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
  RETURN r;
END $$;
CREATE TRIGGER days_locked BEFORE INSERT OR UPDATE OR DELETE ON attendance_days FOR EACH ROW EXECUTE FUNCTION refuse_locked_day();

-- ---------- Shared ----------
CREATE TABLE outbox (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind text NOT NULL,
  payload jsonb NOT NULL,
  dedupe_key text NOT NULL UNIQUE,
  send_after timestamptz NOT NULL DEFAULT now(),
  tries smallint NOT NULL DEFAULT 0,
  sent_at timestamptz,
  failed_at timestamptz,
  last_error text,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_outbox_waiting ON outbox (send_after) WHERE sent_at IS NULL AND failed_at IS NULL;
CREATE TABLE notifications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  kind text NOT NULL, title text NOT NULL, link text NOT NULL DEFAULT '',
  read_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_notifications_person ON notifications (employee_id, created_at DESC);
CREATE TABLE audit_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  actor_id uuid REFERENCES employees ON DELETE RESTRICT, -- empty = the system
  action text NOT NULL, entity text NOT NULL, entity_id text,
  before jsonb, after jsonb, request_id text
);
CREATE INDEX ix_audit_entity ON audit_log (entity, entity_id, id);
CREATE INDEX ix_audit_actor ON audit_log (actor_id, id);
CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION refuse_change();
CREATE TRIGGER audit_no_truncate BEFORE TRUNCATE ON audit_log FOR EACH STATEMENT EXECUTE FUNCTION refuse_change();
CREATE TABLE settings (
  key text NOT NULL, from_date date NOT NULL, value jsonb NOT NULL,
  changed_by uuid REFERENCES employees ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (key, from_date)
);
CREATE TABLE job_runs ( -- which day a scheduled job has finished, so a missed night is caught up
  name text NOT NULL, run_for date NOT NULL,
  finished_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (name, run_for)
);
CREATE TABLE employee_imports (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  file_sha256 text NOT NULL,
  state text NOT NULL CHECK (state IN ('preview','saved','cancelled')),
  counts jsonb NOT NULL DEFAULT '{}', rejected jsonb NOT NULL DEFAULT '[]',
  created_by uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  rows jsonb NOT NULL DEFAULT '[]', -- what the preview showed; emptied after saving
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE report_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind text NOT NULL, filters jsonb NOT NULL DEFAULT '{}',
  state text NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting','running','ready','failed','expired')),
  file_key text, error text, asked_by uuid NOT NULL REFERENCES employees ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_reports_person ON report_runs (asked_by, created_at DESC);

-- ---------- What the app may do ----------
GRANT USAGE ON SCHEMA public TO kjs_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO kjs_app;
REVOKE UPDATE ON punches, punch_attempts, audit_log, punch_reviews, notice_acceptances FROM kjs_app;
-- Deleting is allowed only where rows are meant to go
-- Assignments: only a planned move after somebody's last working day
GRANT DELETE ON attendance_days, employee_assignments, punch_attempts, punch_locations, punch_photos, refresh_tokens, sessions, login_codes, outbox, notifications,
  employee_roles, roles, month_locks, holidays, report_runs TO kjs_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO kjs_app;
