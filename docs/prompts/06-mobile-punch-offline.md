# 06. Mobile: punch and offline

    Task: PRD 5.2 and 5.3. Read mobile/CLAUDE.md and docs/ARCHITECTURE.md section 4. Check decision D2.

    Step 1: experiment first, before the real code
    Find a clock that keeps counting while the phone sleeps, on Android and iPhone. Test on real phones:
    sleep for 2 hours, change the clock, restart. Report what works and whether a native module is needed.
    Stop and show me.

    Step 2: build, after my go-ahead
    1. SQLite queue with migrations. Each row belongs to one employee.
    2. Punch: save first, then show success. Location for at most 8 seconds. Selfie if the site asks.
    3. One sender with retry waits and a random delay.
    4. "Saved on this phone", "Sent", and "n waiting" with Send now.
    5. A rejected punch is shown with its reason and what to do.
    6. Photos upload separately and are deleted from the phone afterwards.

    Prove it (on real phones; list the models)
    - Kill the app right after the tap: the punch is there when it opens again.
    - 7 days and 100 punches offline: all arrive once.
    - Log out with punches waiting, log in again: they are sent.
    - A second person logs in on that phone: they don't see or send the first person's punches.
    - Storage full: a clear message, and never a false "Punched in".
    - Refused location and camera: the punch works and is marked.
