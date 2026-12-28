# PRD: KJS People (working name)

Status: draft for Vineet to approve. Date: 22 Dec 2026.
One app for iPhone and Android, plus a web dashboard for HR. It starts with employee IDs and attendance for about 2,000 people. Other modules are added later.

Read next: `docs/ARCHITECTURE.md` (how it is built), `docs/DECISIONS.md` (what you still need to decide).

---

## 1. The problem

1. KJS needs one reliable record of who worked, where and when, for about 2,000 people.
2. The current portal (KJS_v1) records attendance in a browser. It has no phone app, no work-site check and no offline punch.
3. People at sites may have weak network, an old phone, no work email, or no smartphone at all.
4. More modules will follow (leave, site reports, expenses). The base must take them without a rewrite.

## 2. Goals for version 1

1. Every employee has one employee ID and one record.
2. An employee can punch in or out in under 10 seconds, with or without network.
3. No punch is ever lost or counted twice.
4. A supervisor sees their team's day without phoning anyone.
5. HR exports a correct month without fixing it in Excel first.

### How we measure it (check at the end of the pilot)

1. 99.5% of punches succeed on the first try. An offline punch saved on the phone counts as a success.
2. Middle (median) time from opening the app to "Punched in": 10 seconds or less.
3. Lost punches: 0. Double-counted punches: 0.
4. 95% of offline punches reach the server within 24 hours.
5. Less than 3% of days need a correction by the third month.

## 3. Not in version 1

Payroll, searching for a person by face, live or background location tracking, chat, tasks, expenses, site reports, offline work on the HR web dashboard, a website in other languages than English. (Leave, Telugu, the head turn and the page "Look closer" were added on 23 Dec 2026: decisions 14 to 17.)

Say no to these until version 1 is stable. Section 11 has the order for later.

## 4. Who uses it

1. **Employee** (about 2,000): punches, sees their own days, asks for a correction. Phone only.
2. **Supervisor / manager**: does everything an employee does, plus sees their team, approves corrections, and punches for someone without a phone.
3. **HR**: manages employees, sites, shifts, holidays, corrections and reports. Web dashboard.
4. **Admin**: roles, permissions, settings, audit log. Web dashboard.

A person has one account. What they see depends on permissions and on whose data they may see (own, team, site, all).

## 5. Main journeys

### 5.1 First login
1. HR adds the employee or imports a CSV. No self sign-up.
2. The employee opens the app and types their employee ID.
3. They get a 6-digit code on their registered email. No email: HR or the supervisor gives them a one-time activation code.
4. They read a short privacy notice (what is collected, why, for how long) and continue.
5. The phone is now their registered phone. Next time, the phone's fingerprint, face or PIN opens the app.

### 5.2 Punch in
1. Home shows one large button, the shift, and the site.
2. Tap. The app takes the location once, and a selfie if that site needs one.
3. The phone saves the punch first. Only then does it show "Punched in at 09:24".
4. It sends the punch in the background. The employee sees "Saved on this phone" and then "Sent".

### 5.3 No network
The same steps and the same speed. A small line says how many punches are waiting. They send themselves when the network returns. The employee never has to press "sync", but a "Send now" button exists.

### 5.4 Forgot to punch
1. The day shows "Punch missing". Tap it, type the right time and a reason, and send.
2. The supervisor approves or rejects with a reason. HR can also decide.
3. The original punches stay in the record. An approved correction is added next to them.

### 5.5 No phone, broken phone or flat battery
The supervisor picks the person and punches for them, with a reason. It is marked "By supervisor" everywhere.

## 6. Requirements

M = must be in version 1. S = should, if time allows.

### Employees and access
1. EMP-1 (M) Employee record: ID (unique, never reused), name, phone, email, department, job title, site, shift, supervisor, joining date, status.
2. EMP-2 (M) CSV import with a preview: new, changed, and rejected rows with the reason. Nothing is saved until HR confirms. Importing the same file twice changes nothing.
3. EMP-3 (M) Leaving date closes access on that day and signs out every device. History stays.
4. EMP-4 (M) A person can move site, shift or supervisor from a date. Old days keep the old values.
5. AUTH-1 (M) Login with employee ID + 6-digit email code: 5-minute expiry, 5 tries.
6. AUTH-2 (M) One-time activation code from HR or the supervisor: 24-hour expiry, used once, audited.
7. AUTH-3 (M) One registered phone per person. A new phone replaces the old one and tells the supervisor.
8. AUTH-4 (M) The login screen never shows whether an employee ID exists.
9. AUTH-5 (S) SMS or WhatsApp codes. Decision D3.

### Punching
1. PUN-1 (M) Punch in and out, several times a day if needed.
2. PUN-2 (M) Each punch stores: time on the phone, time the server got it, location and its accuracy, site match, phone, source (own phone, supervisor, correction).
3. PUN-3 (M) Works with no network for at least 7 days and 100 punches.
4. PUN-4 (M) The same punch sent many times is stored once.
5. PUN-5 (M) Outside the site, weak GPS, location refused, fake location or a changed phone clock: each site chooses: **refuse the punch** (default) or accept it and mark it "Needs review". A refusal says what to do. The supervisor can always punch for a person, so nobody is stuck at the gate. A punch without network is stored and waits for the supervisor. (Changed 22 Dec 2026, decision 9.)
6. PUN-6 (M) Selfie, for each site: off, photo only, face compared and doubtful ones reviewed, or face must match (default). The face is compared with the person's own approved photo, on our own server. (Changed 22 Dec 2026, decision 10.)
7. PUN-7 (M) Location is read only at the moment of a punch.
8. PUN-8 (M) Night shifts: a punch belongs to the day the shift started.
9. PUN-9 (M) Supervisor punch for a team member, with a reason.
10. PUN-10 (S) Shared tablet at a gate (kiosk).

### Days and corrections
1. DAY-1 (M) Each day has one status: present, half day, absent, holiday, weekly off, punch missing, needs review, not joined yet.
2. DAY-2 (M) The day is worked out from the punches and can be rebuilt at any time with the same result.
3. DAY-3 (M) "Late" is not a status. KJS removed late marks in the current portal; HR may switch on "show late minutes" as information.
4. COR-1 (M) Correction request with a reason. Only one open request per person per day.
5. COR-2 (M) Nobody approves their own correction, admins included.
6. COR-3 (M) HR can lock a month. After that, changes need a permission and a reason.

### Supervisor
1. SUP-1 (M) Team today: in, not in yet, out, needs review, with search.
2. SUP-2 (M) Approvals with a clear reason for each.
3. SUP-3 (S) One message after shift start listing who is not in yet.

### HR web dashboard
1. HR-1 (M) Today, for all sites, with filters for site, department, shift and status.
2. HR-2 (M) Employees: list, add, edit, import, activation codes.
3. HR-3 (M) Sites (location and radius), shifts, weekly offs, holidays by site.
4. HR-4 (M) Reports: month register, person summary, corrections, supervisor punches. Excel. Large ones run in the background and send a bell when ready.
5. HR-5 (M) Audit log with search.
6. HR-6 (S) PDF of the month register.

### Notifications
1. NOT-1 (M) In-app list for everything. Push is a copy, never the only record.
2. NOT-2 (M) Sent for: correction decided, new correction to decide, punch missing yesterday, new phone registered.
3. NOT-3 (S) Reminder to punch, at a time the employee can switch off.

## 7. Business rules

1. Working days default to Monday to Saturday. The weekly off can differ by shift.
2. Times are stored in UTC and shown in India time.
3. Worked time = each punch-in to the next punch-out. Longest single shift, overtime included: 20 hours (a setting), then the day becomes "punch missing".
4. An in with no out never guesses an end time.
5. Two punches of the same kind within 60 seconds count as one. Both stay in the record.
6. If the phone clock looks wrong, use the best time available and mark "Needs review". Show both times to the reviewer.
7. Changing a rule (half-day hours, radius) takes effect from a date. It never changes old days silently.
8. Someone with an account in both KJS_v1 and this app must have **one** place where their attendance counts. Decision D1.

## 8. Quality targets

1. Speed: 95% of punch requests answered in under 500 ms, dashboards in under 1.5 s with 2,000 people.
2. Load: hold 50 punch requests a second for 10 minutes. The normal peak is about 7 a second (section 9).
3. Uptime: 99.5% a month for the server. Punching itself keeps working while the server is down.
4. Data loss after a disaster: at most 5 minutes on the server. Time to restore: 2 hours. Tested, not assumed.
5. Phones: Android 10 or later and iOS 17 or later, to be confirmed against the Expo version and a survey of real staff phones. Must be usable on a phone with 3 GB of memory.
6. Access: text at least 16 px, touch targets at least 44 px, readable outdoors, works with larger system text, never colour alone.
7. English and Hindi from the first screen.

## 9. How big is 2,000 people really?

1. 2,000 people x 2 punches = **4,000 punches a day**, about 1.25 million a year (312 days).
2. If all 2,000 punch in within 5 minutes: 2,000 / 300 = **about 7 a second**. One server handles that easily.
3. Selfies at 100 KB: 400 MB a day. Kept for 90 days (about 78 working days): **about 31 GB**.
4. So the hard part is not speed. It is **no lost punches, correct days, weak networks and one server being a single point of failure**. The design puts its effort there.

## 10. Risks

1. **People share codes or punch for a friend.** One phone per person, selfie, site check, and a report of unusual patterns. This reduces cheating; it does not end it.
2. **Phones stop background work to save battery.** Send when the app opens and right after a punch. Background sending is a bonus.
3. **Wrong phone clock.** Section 7.6. Needs a small experiment early (prompt 06).
4. **Store approval takes time.** Company developer accounts for Apple and Google are the first task, before code.
5. **Privacy law (DPDP).** Most duties start in May 2027. See `docs/SECURITY-PRIVACY.md`. A lawyer must confirm the wording.
6. **Two attendance systems.** Decision D1 before the pilot.
7. **Scope growth.** Section 3 is the answer.

## 11. Order of work

Move to the next step only when its gate is passed.

1. **Base**: repo, CI, login, employees, import. Gate: 2,000 test employees imported, twice, with no change the second time.
2. **Punch**: server, phone, offline. Gate: aeroplane-mode, wrong-clock and repeat-send tests pass on real phones.
3. **Supervisor and HR**: team, corrections, dashboard, reports. Gate: one month of test data matches a hand-made register.
4. **Hardening**: security check, load test, restore drill. Gate: targets in section 8 met, with the output saved.
5. **Pilot**: one site, 30 to 50 people, Android and iPhone, next to the current method. Gate: section 2 numbers met for two full weeks.
6. **Roll out**: site by site, up to 2,000.

After that, one module at a time: leave, gate tablet, payroll export, site reports with photos and voice notes, expenses. Each uses `prompts/90-add-a-module.md`.

## 12. Done means

1. Every M item has an allowed test, a forbidden test and a break-it test.
2. Both apps are installed from the real stores or company channels, not from a cable.
3. A restore from backup has been done on a clean server.
4. HR ran one real month without a developer's help.
