# 04. Punches: server

    Task: receive punches and work out days. PRD PUN-1 to PUN-9 and DAY-1 to DAY-3.
    This is the most important part. Read docs/ARCHITECTURE.md sections 4 and 5 twice. Plan first, then wait.

    Build
    1. punches (append-only), punch_locations, punch_photos, attendance_days.
    2. POST /v1/punches/sync: up to 50 items, one answer per item (stored, duplicate, rejected).
       One bad item never fails the others.
    3. Flags: outside_site, weak_gps, no_location, fake_location, clock_changed, clock_unsure,
       late_arrival, after_leaving, locked_month.
    4. The day calculation as a pure function, saved with a row lock.
    5. Supervisor punch with a reason.
    6. Photo upload link for R2. The server checks the real file afterwards.
    7. Nightly job that closes yesterday and catches up on missed nights.
    8. Rebuild command with a preview.

    Prove it
    - The same batch 20 times at once: one row per punch.
    - Same UUID, different content: rejected, the first one stays.
    - In and out arrive in the wrong order: same day result.
    - Rebuild gives exactly the saved result for a made-up month of 2,000 people.
    - Everything in "Break-it list for punches" that the server decides.
    - A person can't send a punch for someone else by changing an ID in the request.

    Split: (a) store punches, (b) day calculation, (c) nightly job and rebuild, (d) photos, (e) supervisor punch.
