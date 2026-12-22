# KJS People

Attendance app for about 2,000 people: phone app (Expo), HR web (Next.js), backend (FastAPI).

Read first: `README.md`, `docs/PRD.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`. Then the `CLAUDE.md` in the folder you are changing. For past mistakes: `docs/LESSONS.md`.

## Never break these

1. A punch is saved on the phone before the screen says it worked.
2. Punches and audit rows are never edited or deleted. Corrections are added.
3. The same punch sent twice is stored once.
4. Place and face follow the site's own rule: refuse (default) or accept and mark. A punch made without network is never refused for its place: it is stored and a supervisor decides. A broken face check never blocks anybody.
5. Nobody approves their own request.
6. Every route checks a permission and a scope (own, team, site, all) on the server.
7. The audit row and the outbox row are saved in the same transaction as the change.
8. Store UTC, show India time.
9. Location is read only at a punch.
10. The API keeps nothing important in memory or on its own disk.
11. No codes, tokens, exact locations or photos in logs, Sentry, push text or the audit log.
12. A face is used only with the person's consent, and is compared only with that person's own photo. See `docs/FACE-CHECK.md`.

## How to work

1. Plan first for anything bigger than a small fix: files, migrations, routes, screens, tests. Wait for the go-ahead.
2. Search the repo before adding something. Mark each plan item exists, extend or new.
3. Small pull requests, one topic each. Finish a feature end to end.
4. No new package without asking. Say why, its size and who maintains it.
5. Bug: write the failing test first, then the fix.
6. Lint locally, tests in CI. Never say "done" without the CI result. Say what was not run.
7. Review: fix data loss, security, blocked users and failing CI. The rest goes to `docs/BACKLOG.md`. At most 2 rounds.
8. Never merge, deploy or force-push unless Vineet asks.
9. No mention of AI tools in commits, pull requests or comments.
10. Explain new ideas in 2 or 3 plain lines.
11. Company rules (half-day hours, radius) are settings with a start date, not numbers in code. Security limits stay in code.
12. A code file stays under 400 lines.

## Before any database command
Read `docs/DATABASE-RULES.md`. For a model or migration change, run `prompts/93-database-check.md`.
Print the host and database name first. Never run against production without Vineet's clear yes in that conversation.
