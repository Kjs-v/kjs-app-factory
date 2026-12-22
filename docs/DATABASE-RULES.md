# Database rules: how we don't break it

The schema is `database/schema.sql`. `database/check_schema.py` tries to break it on a throwaway PostgreSQL. `docs/DATA-MODEL.md` explains it in words.

Checked on 22 Dec 2026 on a throwaway PostgreSQL 17.12:
1. All 53 checks passed. With six rules removed on purpose, the test failed as it should.
2. A full year (1,246,753 punches for 2,000 people) takes 488 MB. One person's month took 3 ms, a month register for everyone 99 ms.
3. Not checked yet: the real server, Alembic migrations, backup and restore. They don't exist yet; prompts 01 and 11 do that.

## 1. Which database am I on?
1. Three separate databases with different passwords: development, test, production. No laptop has the production password.
2. Every command that writes prints host and database name first.
3. Scripts refuse production unless given `--production`, and Vineet has said yes in that conversation.
4. Test scripts refuse any host that isn't this computer. KJS_v1 once ran a migration check on the wrong database by mistake.
5. This app never connects to the KJS_v1 database. They talk through an API.

## 2. Who may do what
1. `kjs_owner` runs migrations only. `kjs_app` runs the app and owns nothing. `kjs_read` is for looking. Nobody uses the superuser day to day.
2. `kjs_app` cannot edit or delete punches or audit rows, create tables, or switch off a trigger.
3. New table: give `kjs_app` its rights in the same migration, and add a refused case to `check_schema.py`.

## 3. Rules live in the database too
A rule that protects data is a constraint, not only an `if` in Python: unique keys, foreign keys, checks, no overlapping dates, append-only, locked months.

## 4. Changing it safely
1. One change, one migration. Never edit a merged one. One Alembic head.
2. **Add first, remove later.** Release 1 adds the column and writes both. Release 2 reads the new one. Release 3 removes the old one. The old app version must work at every step.
3. Set `lock_timeout = '5s'`, so a migration gives up instead of freezing punches for everyone.
4. On big tables: `CREATE INDEX CONCURRENTLY`; add constraints as `NOT VALID`, then `VALIDATE`. Never rewrite `punches`.
5. Fill data in batches of about 1,000, in a job that can stop and continue. Not inside the migration.
6. Never run migrations between 08:30 and 10:30 or 17:30 and 19:30 (punch hours), or in the night-shift change.
7. Drop a table or column only after a backup, a check that nothing reads it, and Vineet's yes.
8. A downgrade that would lose data must stop and say so. The real way back is a new migration.

## 5. Before every production migration
1. Read the SQL (`alembic upgrade head --sql`).
2. Run it on a fresh restored copy of production and time it.
3. Check that the last backup is good and note the time, for point-in-time restore.
4. Count rows in the affected tables before and after.

## 6. Every month
Restore drill, slow queries, table sizes, unused indexes, rows past their `delete_after`, unsent outbox rows, and a rebuild of one random week that must equal the saved days.

## 7. If something goes wrong
1. Stop writing: switch the API to maintenance. Phones keep saving punches.
2. Don't "fix" by hand. Write down the time and what ran.
3. Restore to a **second** server at the minute before. Compare. Copy back only what is missing.
4. Punches still on phones will arrive by themselves. For punches the server confirmed and then lost, phones keep sent punches for 30 days and can send them again.
