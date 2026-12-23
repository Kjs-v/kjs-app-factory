# Architecture

## 1. Stack

Your recommended stack, with changes marked.

1. **Backend**: FastAPI, Python 3.12, SQLAlchemy 2 (async), Alembic, Pydantic v2.
2. **Database**: PostgreSQL 17. *Changed from 16: see decision 8.*
3. **Jobs**: Redis + Celery + Celery beat.
4. **Web**: Next.js 16 (App Router, TypeScript), Tailwind, shadcn/ui, TanStack Query, next-intl. *Changed from 15: 16 is the active long-term version.*
5. **Mobile**: React Native with Expo, TypeScript, Expo Router. Start on SDK 58, or 59 if it is stable on the day you start.
6. **On the phone**: `expo-sqlite` (queue), `expo-secure-store` (tokens), `expo-location`, `expo-camera`, `expo-notifications`. *`expo-av` is gone: use `expo-audio` when voice notes arrive.*
7. **Login**: employee ID + email code, or activation code. Access token 15 minutes, refresh token 30 days.
8. **Email**: Amazon SES or Brevo.
9. **Files**: Cloudflare R2, private bucket. *Changed from MinIO on the same VPS.*
10. **PDF**: WeasyPrint, only inside Celery.
11. **Server**: Hostinger KVM 4, Ubuntu 24.04, Docker Compose, Nginx, Let's Encrypt.
12. **CI/CD**: GitHub Actions. App builds: EAS Build.
13. **Watching**: Sentry for all three apps, an outside uptime check, alerts for disk, memory, queue length, failed jobs and failed backups.

Check exact versions on the day you start and pin them.

## 2. Picture

    Phone app ──┐                       ┌── PostgreSQL (the truth)
      SQLite    ├─ Nginx ─ FastAPI ─────┤
      queue     │                       ├── Redis ── Celery worker / beat
    HR web  ────┘                       │              │
      Next.js                           └── R2 (photos, exports, backups)
                                                       │
                                               email, push, PDF, Excel

## 3. Folders

    backend/app/
      core/        config, security, errors, clock, permissions, logging
      modules/
        identity/    login, tokens, devices
        employees/   people, import, assignments
        workplace/   sites, shifts, holidays
        attendance/  punches, days, corrections, month lock
        reports/     exports
        notify/      in-app list, push, email, outbox
        audit/
      each module: router.py  service.py  models.py  schemas.py  tests/
    web/src/features/<module>/
    mobile/src/features/<module>/
    packages/api-client/   generated from OpenAPI, never edited by hand

A module uses another module only through its `service.py`. A test fails the build if this is broken.

## 4. The punch path (the most important part)

1. The phone makes a UUID for the punch and saves it in SQLite, in one transaction. Only then it shows success.
2. The sender posts waiting punches in batches of up to 50 to `POST /v1/punches/sync`.
3. The server inserts each with `ON CONFLICT (client_event_id) DO NOTHING`, in the same transaction as the day update and the outbox rows.
4. The server answers for each item: `stored`, `duplicate` or `rejected` with a reason.
5. The phone marks an item sent only after `stored` or `duplicate`. `rejected` is kept and shown; it is never silently dropped. Sent punches stay on the phone for 30 days, in case the server must be restored.
6. The same UUID with different content is `rejected` and logged. The first one stays.
7. Retry waits: 5 s, 30 s, 2 min, 10 min, then on app open or when the network returns. Add a random delay so 2,000 phones don't retry together.
8. The selfie goes with the punch, because the face is checked before the answer (decision 11). If the photo store is down, the punch is still saved and marked.

### Token expiry and shared phones
1. Expired login never deletes the queue. The employee logs in again and it is sent.
2. Each queued punch belongs to one employee. If another person logs in on that phone, the first person's punches stay, hidden and unsent.
3. A punch made before the employee's leaving date but received later is stored and marked for review.

### Which time is right?
1. Store both: the phone's time and the server's time of receipt.
2. At every contact the phone saves the server time together with the phone's time-since-boot. Offline, server time + time passed gives a trusted time even if someone changes the clock.
3. After a restart with no network that link is lost: use the phone time and mark it for review.
4. **Test first**: Android's normal uptime may not count deep sleep. A small native module may be needed. Prompt 06 starts with this experiment.

## 5. Working out a day

`attendance_days` is a saved result, not the truth.

1. Input: punches, approved corrections, the shift and site on that date, holidays, rules on that date.
2. One pure function returns status, minutes and flags. No database inside it, so it is easy to test.
3. Recalculate with a row lock on (employee, date). Two punches at once must wait for each other.
4. A nightly job closes yesterday: absent, punch missing, weekly off. It catches up on missed nights.
5. A locked month is never recalculated.
6. A command rebuilds any range and prints what would change before it saves.

## 6. Main API

All under `/v1`. Errors: `{code, message, details, request_id}`. Lists use a cursor, never "return everything".

1. `POST /auth/start`, `/auth/verify`, `/auth/activate`, `/auth/refresh`, `/auth/logout`
2. `GET /me` (person, permissions, today, app settings, minimum app version)
3. `POST /punches/sync`, `POST /punches/{id}/photo-upload`, `POST /punches/assisted`
4. `GET /attendance/days`, `GET /attendance/days/{date}`
5. `POST /corrections`, `GET /corrections`, `POST /corrections/{id}/decision`
6. `GET /team/today`
7. `/employees`, `/employees/imports`, `/employees/{id}/activation-code`
8. `/sites`, `/shifts`, `/holidays`
9. `/reports` (start), `/reports/{id}` (state, download link)
10. `/audit`, `/roles`, `/settings`
11. `GET /health/live`, `GET /health/ready`

Old app versions stay on phones for months. Only add to `/v1`; never remove or change the meaning of a field. `GET /me` can ask for an update; force one only for a security or data-loss bug, and still let waiting punches be sent.

## 7. Jobs

1. A change and its message are saved together: write an **outbox** row in the same transaction. Celery sends from the outbox. Redis can be emptied and nothing is lost.
2. Every job can run twice safely.
3. Queues: `fast` (codes, push), `slow` (Excel, PDF), so a report never delays a login code.
4. Beat runs once only. Each scheduled job records its last successful run and catches up.

## 8. Growing

1. **Start**: one VPS. Do not share it with KJS_v1 unless memory and disk have been measured under load.
2. **First split**: the database to its own server or a managed service. This protects data more than any other step.
3. **Then**: workers to a second server, then two API servers behind a load balancer.
4. To allow that from day one, the API keeps nothing in its own memory or disk: limits in Redis, files in R2, sessions in Postgres.
5. No table partitions, read replicas or Kubernetes until a measurement asks for them.

## 9. Backups

1. Continuous (WAL) backup with pgBackRest to R2, with a full one weekly. Encrypted. Keep 30 days.
2. Backup credentials cannot delete old backups.
3. Restore to a clean server before the pilot and every month. The script must fail loudly if any step fails.
4. An alert if the last good backup is over 24 hours old.
