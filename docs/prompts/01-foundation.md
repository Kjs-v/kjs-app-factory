# 01. Foundation

    Task: create the base of the KJS People repo. No attendance features yet.
    Read CLAUDE.md, docs/ARCHITECTURE.md (1, 2, 3, 7) and docs/LESSONS.md. Plan first, then wait.

    Build
    1. Folders: backend, web, mobile, packages/api-client, deploy, docs.
    2. Docker Compose for development: PostgreSQL 17, Redis, API, Celery worker, beat.
    3. Backend core: settings from env, database session, clock, error shape, request id, JSON logs,
       permission and scope helpers, audit log, outbox, /health/live and /health/ready.
    4. The first migrations give the same result as database/schema.sql (each prompt adds its own tables).
       CI runs database/check_schema.py on a throwaway server. Separate database users: one for migrations, one for the app. The app user can't change or
       delete rows in punches or audit_log.
    5. Web and mobile: empty shells with English and Hindi, colour tokens, and one page that calls the API.
    6. API client generated from OpenAPI. CI fails if it is out of date.
    7. CI as listed in docs/TESTING-RELEASE.md, plus the 400-line limit and the module-boundary test.
    8. Check today's stable versions in the official docs, pin them, and list them in the pull request.

    Prove it
    - A fresh clone starts with the commands in README.md.
    - An outbox row is still sent after Redis is emptied.
    - The app user gets an error when it tries to update audit_log.
    - CI fails with two Alembic heads.

    Split: (a) backend + CI, (b) web, (c) mobile, (d) API client.
