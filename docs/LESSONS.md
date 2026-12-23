# What KJS_v1 taught us

References (CR, R) point to `KJS_v1/docs/codeReview.md` and `KJS_v1/docs/backlog.md`.

## Keep: these worked

1. Business logic in services. Routes only read, call and return.
2. A permission check on every route, tested for the allowed and the forbidden person.
3. Audit row in the same transaction as the change. The audit table cannot be edited.
4. UTC stored, India time shown.
5. A row lock and a unique key around punching, so a double tap is safe.
6. One error shape with a request id.
7. Module switches: on, admin only, off.
8. Settings with a default and limits. A bad value is refused and the last good one stays.
9. A file-size limit in CI (400 lines) and folder-boundary tests.
10. Small pull requests, and at most 2 review rounds.

## Do not repeat

1. **The restore script could wipe the database and still print "restore done"** (CR1). Now: a restore drill is a release gate.
2. **The whole office shares one internet address, so login limits would have locked staff out on day one** (CR7). Mobile networks share addresses too. Now: limit by employee ID and device first. The address limit is high and counts only failures.
3. **A stranger could lock someone out** (CR5). Now: wrong codes slow that attempt down; they never lock the person's working phone.
4. **Limits lived in memory and were reset on restart** (R72). Now: Redis.
5. **Live updates and jobs assumed one process** (R87, R88). Now: nothing important in process memory.
6. **Switching a feature off only hid the button** (CR8). Now: the API refuses too, with a test.
7. **Mail server down meant lost emails** (CR10). Now: outbox with retries.
8. **CI used Postgres 16, production 17** (CR36). Now: the same image everywhere.
9. **The API ran with the database superuser password** (CR11). Now: a separate user with only the rights it needs.
10. **A night-shift missed punch could not be corrected** (CR14). Now: a correction has full date and time for in and out.
11. **One query per row** (R5, R89). Now: list endpoints have a test that counts queries.
12. **API types written by hand drifted** (R84). Now: generated from OpenAPI, checked in CI.
13. **Crashes and downtime reached nobody** (R45, R81, R82). Now: Sentry and an outside uptime check before the pilot.
14. **Screens stuck on "Loading..."** (R40, CR27). Now: every screen has loading, empty, error and offline states.
15. **A check command ran on the wrong database** (7 Nov note). Now: commands print the target and refuse production without a flag.
16. **An admin could approve their own leave.** Now: nobody approves their own request.
17. **A disabled person's open work was stuck** (CR9). Now: leaving closes or moves open requests.
18. **Secrets were pasted in chat** (B9, B14). Now: secret scanning, and rotate anything exposed.
19. **Migration numbers clashed between branches** (R148). Now: CI fails unless there is exactly one Alembic head.
20. **Models and migrations drifted** (R56, R79). Now: `alembic check` in CI.
