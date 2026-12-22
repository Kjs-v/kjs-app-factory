# Decisions

Each one has a default, so work is not blocked. "Needed by" is the last safe moment to change it.

## Open: Vineet or KJS to answer

**D1. Where does attendance count for people already in the KJS_v1 portal?**
Default: a new, separate system. During the pilot each person uses only one of the two. Later, KJS_v1 reads attendance from this one through an API.
Why it matters: KJS_v1 uses attendance for auto-assign, monitoring, breaks and meetings. Two sources would disagree.
Needed by: the pilot.

**D2. Is a selfie needed?**
Answered 22 Dec 2026: yes, and the face must match. Still a setting per site. See decision 10.
Needed by: prompt 06.

**D3. How do people without email get a code?**
Default: activation code from HR or the supervisor. It costs nothing. SMS in India needs DLT registration and a paid provider; WhatsApp needs Meta business verification.
Needed by: prompt 02.

**D4. Track location during the day?**
Default: **no**. Location is read only when punching. All-day tracking drains the battery, needs extra store review, and collects much more personal data.
Needed by: before any store form is filled in.

**D5. How long are selfies and locations kept?**
Default: selfies 90 days, exact location 180 days, attendance itself as long as labour and tax rules need. A lawyer or CA must confirm.
Needed by: the pilot.

**D6. How are the apps given out?**
Default: Android on Google Play. iPhone as an unlisted App Store app or a custom app through Apple Business. Depends on company phones or personal phones.
Needed by: start now. Company developer accounts take time.

**D7. Company rules**: half-day hours, weekly offs by site, night shifts, who approves when the supervisor is away.
Default: half day = under 4.5 hours, Sunday off, HR can always decide.
Needed by: prompt 03.

## Settled

1. **New repo, one codebase in three parts** (backend, web, mobile). KJS_v1 is a source of lessons, not of copied code.
2. **One backend with clear modules**, not microservices. 7 requests a second does not need more.
3. **Punches are never edited or deleted.** Days are worked out from them.
4. **A doubtful punch is accepted and marked**, never refused. Replaced by 9.
5. **Celery**, not RQ: scheduled work and retries.
6. **SQLite (`expo-sqlite`)**, not WatermelonDB: we need a small queue, not a synced database.
7. **Cloudflare R2**, not MinIO. The MinIO community repo is archived, and photos on the app server would fill its disk.
8. **PostgreSQL 17** in development, CI and production. KJS_v1 already runs 17; it once tested on 16 and ran 17 (its CR36).
9. **People can punch only inside the circle the admin sets** (22 Dec 2026, asked for by Vineet). Site setting "outside": refuse (default) or review. Punches made without network can't be tried again, so they are stored and wait for a supervisor (`attendance.offline_needs_review`). Refused tries are kept in `punch_attempts` so HR can see a site with a wrong circle. Rejected: refusing offline punches too, because a day of real work would be lost.
10. **Faces are compared one to one, on our own server** (22 Dec 2026, asked for by Vineet). OpenCV YuNet and SFace: free licences, no photo leaves the company, no cost per punch. The first photo needs a supervisor's approval. Rejected: a cloud face service (sends faces outside, costs per punch), and checking on the phone (a changed app could say yes).
11. **Selfies go through the API**, not straight to R2: the face has to be checked before the answer. About 100 KB each.
12. **Roles are data**: HR can make new roles from the list of permissions, each with a reach (own, team, site, all). Nobody can give a role stronger than their own.
13. **Expo SDK 58, not 59**: 59 is not the stable version yet. Oldest phones: Android 7 and iOS 16.4.
14. **Leave needs two yeses: the supervisor, then HR** (Vineet, 22 Dec 2026). Balances start at 0; old leave is not brought over. Every change of a balance is a row in a ledger, and the balance is their sum. A punch always wins over leave. Days above the balance: HR decides "unpaid" or "advance". Leave in January that was approved before New Year uses up the old days, so those days don't expire. When somebody leaves the company, leave after the last working day is given back.
15. **Phone app in English (default), Hindi and Telugu** (Vineet, 23 Dec 2026). Messages are stored as facts and put into words on the phone.
16. **Head turn against printed photos**, switched on per site, off at first (23 Dec 2026). Rejected: a paid liveness service (photos would leave the company, cost per punch), blinking (needs video; weak phones and networks).
17. **"Look closer" shows hints, never a verdict** (23 Dec 2026). Only for people who may see the whole audit log. Nothing happens to a punch because of a hint.

## Adding a decision
Number, date, what, why, what was rejected. Never delete one; write "replaced by Dn".
