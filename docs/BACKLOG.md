# Backlog

One line each: what, why it can wait, what would make it urgent.

1. Gate tablet (kiosk): the supervisor punch covers it. Urgent if over 10% of a site has no phone.
2. SMS or WhatsApp codes: activation codes cover it. Urgent if HR spends too long on codes.
3. Leave module: first module after the roll-out.
4. Payroll export: the Excel register covers it.
5. Second server for the database: move up after the pilot, before the full roll-out if the budget allows.
6. Proof that the selfie is a living person: a good printed photo can pass today. Urgent if a supervisor finds one. Until then: supervisors look at a few selfies each week.
7. Push notifications: messages are inside the app and by email for now. Needs the company's Apple and Google accounts.
8. Searching for the same face under two employee IDs: urgent if ghost employees are suspected.
9. People who work at several sites on one day: HR can move them by date today.
10. Unlocking the app with fingerprint or PIN: the phone's own lock covers it.
11. Messages from the server are in English only. The app itself is in Hindi too.
12. Phones without Google services (some Huawei): not tested.
13. Final look of both apps: today's screens are a clean template, with all colours in `web/src/app/globals.css` and `mobile/src/core/theme.ts`.
14. A phone clock changed while offline is found often, not always (the phone's own counter stands still while it sleeps). That is why offline punches wait for a supervisor. Keep `attendance.offline_needs_review` on.
15. `npm audit` shows warnings for two build tools inside Expo (`plist`, `minimatch`). They are not part of the app. Update with the next Expo version.
