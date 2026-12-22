# 10. Security and privacy check

    Act as a strict security reviewer of our own app. Compare the code with docs/SECURITY-PRIVACY.md line by line.
    Mark each line: done (file and test), partly, or missing. Report first. Don't fix yet.

    Also check
    1. Every route: permission, scope and a forbidden test. Print the list from the router, not from memory.
    2. Logs, Sentry, push text and audit rows from a full test run: search for codes, tokens, phones, locations.
    3. The deletion job for photos and locations really deletes from R2 and the database, and backups expire.
    4. Dependencies with known problems. Secrets in git history.
    5. Store forms (Google Data safety, Apple privacy labels) say exactly what the app collects.

    After my go-ahead: fix what can leak or lose data, one pull request per topic, failing test first.
