# 09. Reports and notifications

    Task: PRD HR-4, HR-6, NOT-1 to NOT-3. Plan first, then wait.

    Build
    1. Month register, person summary, corrections, supervisor punches. Excel made in Celery, stored in R2,
       link lasts 5 minutes, file deleted after 7 days.
    2. In-app alerts, with push as a copy, through the outbox.
    3. Push tokens that no longer work are removed.
    4. Quiet hours for push: 21:00 to 07:00, except a new phone on your account.

    Prove it
    - The register for 2,000 people and 31 days matches the database, checked by a second calculation.
    - A report running doesn't delay a login code.
    - Stop the worker halfway: the report restarts or fails clearly, never "running" for ever.
    - The same alert is never sent twice.
    - A name starting with "=" is safe in Excel. Hindi names look right in Excel and PDF.
