# Decisions

Each one has a default, so work is not blocked. "Needed by" is the last safe moment to change it.

## Open: Vineet or KJS to answer

**D1. Where does attendance count for people already in the KJS_v1 portal?**
Default: a new, separate system. During the pilot each person uses only one of the two. Later, KJS_v1 reads attendance from this one through an API.
Why it matters: KJS_v1 uses attendance for auto-assign, monitoring, breaks and meetings. Two sources would disagree.
Needed by: the pilot.

**D2. Is a selfie needed?**
Default: a setting per site, off for offices and on for sites.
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
4. **A doubtful punch is accepted and marked**, never refused.
5. **Celery**, not RQ: scheduled work and retries.
6. **SQLite (`expo-sqlite`)**, not WatermelonDB: we need a small queue, not a synced database.
7. **Cloudflare R2**, not MinIO. The MinIO community repo is archived, and photos on the app server would fill its disk.
8. **PostgreSQL 17** in development, CI and production. KJS_v1 already runs 17; it once tested on 16 and ran 17 (its CR36).

## Adding a decision
Number, date, what, why, what was rejected. Never delete one; write "replaced by Dn".
