# Backend rules

1. Layout: `app/modules/<name>/` with `router.py`, `service.py`, `models.py`, `schemas.py`, `tests/`. Use another module only through its `service.py`.
2. Routes read the request, check permission, call a service, return a schema. No queries in routes.
3. The service owns the transaction. No network calls (email, push, R2) inside one: write an outbox row.
4. Protect data with the database first: unique keys, foreign keys, checks, exclusion constraints. Then with code.
5. Lock before "read, decide, write". Always lock in the same order: employee, day, then the rest.
6. Lists: cursor paging, a maximum page size, no query per row. Add a query-count test.
7. One change, one migration. Never edit a migration that has been merged. Build indexes on big tables with `CONCURRENTLY`.
8. The time comes from `core/clock.py`, so tests can set it. Never call `datetime.now()` elsewhere.
9. The day calculation is a pure function: data in, result out.
10. Celery jobs take ids, not objects. They can run twice, have a time limit, limited retries and a log line with the job id.
11. Don't share one async database session between tasks.
12. `/v1` only grows. Never remove or change the meaning of a field.
13. Every new route has tests: allowed, no login, no permission, wrong team, bad input, repeated call.
