# 91. Review a pull request

    Review this pull request as a strict senior who didn't write it. Read the changed files whole, and what calls them.

    Look for, in this order
    1. Can a punch or other data be lost, doubled or changed silently?
    2. Can someone see or do something they shouldn't? Try another team's ID.
    3. Can it block people from punching or logging in?
    4. Two at once, repeated, late, out of order, offline, old app version.
    5. Slow with 2,000 people.
    6. Tests that would still pass if the code were wrong.

    For each finding: file and line, what someone does, what goes wrong. No style remarks.
    Mark it crucial (1 to 3, or CI fails) or later. I fix crucial ones now; the rest goes to docs/BACKLOG.md.
