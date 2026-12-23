# Security and privacy

## Login
1. `POST /auth/start` gives the same answer, in about the same time, whether or not the ID exists.
2. Codes: 6 digits from a secure random source, stored hashed, 5 minutes, 5 tries, only the newest works.
3. Activation codes: 10 characters, 24 hours, single use, shown once, audited. A supervisor can make one only for their own team.
4. Limits per employee ID and per device in Redis. A high limit per address, counting failures only.
5. Refresh tokens change on each use. Reuse of an old one ends the whole session, if a newer one was already used. If not, the reply was lost on a weak network: the person stays signed in with a new token, and the unused newer ones are marked as replaced. If a replaced one is used after all, two people hold the login, so the session ends. Within 60 seconds reuse of an old token is fine, but never of a replaced one.
6. Tokens sit in the phone's secure storage; on the web, in HttpOnly cookies with CSRF protection. Never in localStorage.
7. HR and admin need a second step for sensitive actions (roles, exports, month unlock).

## Data access
1. Every query for someone else's data goes through one scope helper (own, team, site, all).
2. Not allowed to see it: answer 404, so its existence isn't revealed.
3. Photos open with links that last 5 minutes. Opening one is audited.
4. Exports are audited with their filters, and their files are deleted after 7 days.
5. Excel cells starting with `=`, `+`, `-` or `@` are escaped.
6. Uploads: check the real content, size and dimensions. Re-encode images and strip metadata.

## Phone
1. Offline punches can be faked by someone who controls the phone. So flags and review matter more than app-side checks. Never call app data "proof".
2. Don't block rooted phones in version 1; mark the punch.
3. No personal data in logs, Sentry or push text. Push says "Your correction was decided", not the details.

## Privacy (India's DPDP Act and Rules)
The Rules were notified in November 2025, and most duties start in May 2027. Sources differ by a day or two on the exact date. This is an engineering list, not legal advice. **A lawyer must confirm it, above all for location and selfies.**

1. Show a plain notice in English, Hindi or Telugu before the first punch: what, why, how long, who sees it, whom to contact.
2. Collect the least: location only at a punch, no contacts, no background location. Face templates only with a clear yes from the person; see `FACE-CHECK.md`. Biometric data needs the lawyer's special attention.
   The second selfie of the head turn is checked and thrown away. The app sends a random number made at installation, no serial number of the phone.
3. A person can see their own data and ask for a correction.
4. Delete photos and exact locations on time, with a daily job and a report that it ran.
5. Know who to call and what to do in a data breach. Write it down before the pilot.
6. If someone refuses location or camera, they can still punch. It is marked for review.
