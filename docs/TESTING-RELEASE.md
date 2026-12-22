# Testing and release

## Every pull request
1. Allowed, forbidden and break-it tests for each change.
2. CI: lint, types, tests, one Alembic head, `alembic check`, migration up and down, API client up to date, secret scan, dependency audit.
3. The laptop runs lint only. CI runs the tests.

## Break-it list for punches
1. The same batch sent twice, and twice at the same moment.
2. The server saves, but the reply is lost.
3. The app is killed right after the tap.
4. 7 days offline, then 100 punches at once.
5. Phone clock moved forward, moved back, and in another time zone.
6. Phone restarted while offline.
7. Location refused, GPS weak, fake location, on the edge of the site circle.
8. Night shift over midnight, month end and year end.
9. Two people on one phone.
10. Employee left, moved site, or changed supervisor while punches were waiting.
11. Phone storage full.
12. Photo fails, punch succeeds.
13. Old app version against the new server.
14. A punch arrives for a locked month: store it, mark it, don't change the month.

## Real phones
A cheap Android with 3 GB of memory, a Xiaomi or similar with strong battery saving, a recent Samsung, an old supported iPhone, a new iPhone. Test outdoors in sun and on a slow network.

## Load test
2,000 made-up employees. 50 punches a second for 10 minutes while HR opens the dashboard and runs a month report. Save the numbers in the pull request.

## Release
1. Take a backup, run migrations, deploy, run the smoke test, watch Sentry for 30 minutes.
2. Migrations must work with the version before and after them: add first, remove in a later release.
3. Apps: internal, then 5%, then 50%, then all. The server goes first.
4. Over-the-air updates only for JavaScript fixes, never to skip store rules.
5. Every release says how to go back.
