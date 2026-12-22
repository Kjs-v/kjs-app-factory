# 11. Server, load test and restore drill

    Task: make production ready. Read docs/ARCHITECTURE.md 8 and 9 and docs/TESTING-RELEASE.md. Plan first, then wait.
    Don't touch the live server without my clear yes for that step.

    Build
    1. Production Compose, Nginx, certificates, firewall, SSH keys only, automatic security updates.
    2. Deploy from GitHub Actions: backup, migrate, start, smoke test, go back if it fails.
    3. pgBackRest to R2, and a restore script that stops on the first error and checks row counts at the end.
    4. Sentry, outside uptime check, alerts for disk 80%, memory, queue length, failed jobs and old backups.
    5. Load test script with 2,000 made-up employees.

    Prove it, and paste the output
    - Restore to a clean server. Time it. Compare counts and the newest punch.
    - Give the restore a broken backup: it must fail loudly and leave the current database alone.
    - 50 punches a second for 10 minutes with HR working. Show the slowest 5% and any errors.
    - Stop the API for 10 minutes during the test: no punch is lost.
    - Trigger every alert once.
