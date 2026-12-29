# Backlog

One line each: what, why it can wait, what would make it urgent.

1. Gate tablet (kiosk): the supervisor punch covers it. Urgent if over 10% of a site has no phone.
2. SMS or WhatsApp codes: activation codes cover it. Urgent if HR spends too long on codes.
3. Leave, what is left: a photo of a sick note; giving a day back by itself when a holiday is added after the approval (HR can give it by hand); charging a day that became a working day after the approval (today it is only marked "not taken from the balance"); giving leave back when a leaving date is taken back; changing the dates of a request (today: take back and ask again).
4. Payroll export: the Excel register covers it.
5. Second server for the database: move up after the pilot, before the full roll-out if the budget allows.
6. Stronger proof that the selfie is a living person: the head turn stops flat prints, not videos or two prepared photos. Urgent if a supervisor finds one. See `FACE-CHECK.md`.
7. Push notifications: messages are inside the app and by email for now. Needs the company's Apple and Google accounts.
8. Searching for the same face under two employee IDs: urgent if ghost employees are suspected.
9. People who work at several sites on one day: HR can move them by date today.
10. Unlocking the app with fingerprint or PIN: the phone's own lock covers it.
11. The website and emails are in English only. The phone app and its messages are in English, Hindi and Telugu. **A native speaker should read the Hindi and Telugu once** (`mobile/src/core/words.ts`, `words.te.ts`).
12. Phones without Google services (some Huawei): not tested.
13. Final look of both apps: today's screens are a clean template, with all colours in `web/src/app/globals.css` and `mobile/src/core/theme.ts`.
14. A phone clock changed while offline is found often, not always (the phone's own counter stands still while it sleeps). That is why offline punches wait for a supervisor. Keep `attendance.offline_needs_review` on.
15. `npm audit` shows warnings for two build tools inside Expo (`plist`, `minimatch`). They are not part of the app. Update with the next Expo version.
16. A forgotten punch-out can be closed by the next day's punch-out when that day's punch-in was forgotten too, up to 20 hours. Overtime approval will show it. Urgent if it happens often before that.
17. Between 19 and 20 hours after the shift started, somebody still at work can get "a punch is missing". It goes away with the punch-out.
18. Without network and without saved data, the big button offers "in" after 16 hours inside. "Out" is one tap below. Not raised on purpose: with 20 hours, people who forgot to punch out would be offered "out" the next morning.
