# 90. Add a module (leave, site reports, expenses...)

    New module: <name>. In one sentence it lets <who> do <what>.
    Act as a senior product engineer. First write a one-page mini PRD: problem, users, must-haves, not included,
    rules, what goes wrong, how we measure it. Then ask me at most 3 questions, one at a time. Wait.

    Then plan it
    1. What already exists that it must reuse: employees, permissions and scope, approvals, outbox, audit, files,
       offline queue. Mark exists, extend or new.
    2. Backend module, web feature, mobile feature, with the same name.
    3. Its own permissions, and a switch: on, admin only, off. Off also closes the API and stops its jobs.
    4. Offline: must it work without network? If yes, new records only, or edits too? Who wins a clash?
    5. What it changes in attendance days. Attendance never imports the module; the module goes through
       the attendance service.
    6. Personal data: what is new, who sees it, when it is deleted.
    7. Old app versions must keep working.

    Build in small pull requests: data and rules, API, web, mobile, jobs. Each has allowed, forbidden and
    break-it tests, and is safe to release alone.
