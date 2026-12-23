# Data model, version 1

The exact rules are in `database/schema.sql`; if the two differ, that file wins. How to change it: `docs/DATABASE-RULES.md`.

Ids are UUID, except the outbox and audit log, which use a running number. All times are `timestamptz` in UTC. Dates are India dates.

## People
1. **employees**: `employee_code` (unique, stored upper-case, never reused), `name`, `phone`, `email`, `department`, `job_title`, `joined_on`, `left_on`, `status` (invited, active, left).
2. **employee_assignments**: `employee_id`, `site_id`, `shift_id`, `supervisor_id`, `valid` (date range). No overlapping ranges for one person (database exclusion constraint).
3. **employee_imports**: file fingerprint, who, state, counts, rejected rows.
4. **notice_acceptances**: which privacy notice version a person accepted, in which language, when.

## Login
1. **devices**: `employee_id`, `platform`, `model`, `app_version`, `push_token`, `active`. One active row per employee (partial unique index).
2. **login_codes**: `employee_id`, `code_hash`, `kind` (email, activation), `expires_at`, `tries` (5 at most), `used_at`, `replaced_at`. One open code of each kind per person.
3. **sessions**: one per login, on a phone or on the web. Ending a session ends all its tokens.
4. **refresh_tokens**: `session_id`, `token_hash`, `expires_at`, `used_at`, `replaced_at` (migration 0004).

## Access
1. **roles**: `name`, `permissions`. **employee_roles**: `employee_id`, `role_id`, `scope` (own, team, site, all), `site_id`.

## Workplace
1. **sites**: `name`, `code`, `lat`, `lng`, `radius_m`, `gps_tolerance_m`, `max_accuracy_m`, `outside_policy` (block, review), `face_policy` (off, photo, review, block), `active`.
2. **shifts**: `name`. **shift_versions**: times, weekly offs and half-day minutes for a date range. A change adds a version; old days keep theirs.
3. **holidays**: `date`, `name`, `site_id` (empty = all). Unique on date + site, treating empty as a value.

## Attendance
1. **punches** (append-only: a trigger refuses update and delete)
   `client_event_id` (unique), `employee_id`, `kind` (in, out), `phone_time`, `trusted_time`, `received_at`, `site_id`, `distance_m`, `flags`, `source` (phone, supervisor, correction), `entered_by`, `reason`, `device_id`, `correction_id`. The phone must belong to the same person.
   Index: (`employee_id`, `trusted_time`).
2. **punch_reviews**: the decision on a punch marked "Needs review": accepted or rejected, by whom, why. One per punch, never your own.
3. **punch_photos**: `punch_id`, `r2_key`, `uploaded_at`, `delete_after`. Separate, so a photo can be removed without touching the punch.
4. **attendance_days**: `employee_id`, `day` (unique together), `status`, `worked_minutes`, `first_in`, `last_out`, `flags`, `site_id`, `shift_version_id`, `rules_version`, `calculated_at`. Index: (`day`, `site_id`, `status`).
5. **corrections**: `employee_id`, `day`, asked in and out times, `reason`, `state`, `decided_by`, `decided_at`, `decision_note`. One pending per person per date (partial unique index).
6. **month_locks**: `month`, `site_id`, `locked_by`, `locked_at`. A trigger refuses any change to a day in a locked month.
7. **punch_locations**: `punch_id`, `lat`, `lng`, `accuracy_m`, `delete_after`. Separate, so the exact location can expire while the punch stays.

## Shared
1. **outbox**: `kind`, `payload`, `dedupe_key` (unique), `send_after`, `tries`, `sent_at`, `failed_at`, `last_error`.
2. **notifications**: `employee_id`, `kind`, `title`, `link`, `read_at`.
3. **audit_log** (append-only): `actor_id`, `action`, `entity`, `entity_id`, `before`, `after`, `request_id`. Never holds codes, tokens, photos or exact locations.
4. **settings**: `key`, `value`, `from_date`, `changed_by`.
5. **report_runs**: `kind`, `filters`, `state`, `r2_key`, `asked_by`.

## Added while building
The migration `backend/migrations/sql/0001_initial.sql` is the exact truth. New since the plan:
1. **face_enrolments**: one approved and one waiting face per person. The template is encrypted with `KJS_DATA_KEY`. Photo and template are deleted when the person takes back consent or leaves.
2. **punch_attempts**: refused tries, with the reason and distance. Deleted after 90 days.
3. **punches.face_result, face_score**: what the face check said.
4. **leave_types, leave_requests, leave_days, leave_decisions, leave_ledger** (migration 0002). `leave_days` has one row per person and day, so nobody can be on leave twice. `leave_decisions` and `leave_ledger` are append-only.
5. **notifications.data**: the facts of a message, so the phone can say it in the person's language.
6. **sites.head_turn, devices.install_id** (migration 0003): the second selfie, and a random number per installed app, to see one phone used for several people.
