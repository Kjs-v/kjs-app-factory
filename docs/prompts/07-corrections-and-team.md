# 07. Corrections and supervisor screens

    Task: PRD 5.4, 5.5, COR-1 to COR-3, SUP-1, SUP-2. Backend, then mobile. Plan first, then wait.

    Build
    1. My days: month view and day detail, with the reason for every status.
    2. Correction request with full date and time for in and out, so night shifts work.
    3. Approve or reject with a reason. HR can decide when the supervisor is away.
    4. Approved: new punches with source "correction". Old ones stay visible.
    5. Team today with search, and the supervisor punch.
    6. Month lock and unlock with a permission and a reason.

    Prove it
    - Nobody can approve their own correction, admins included.
    - Two people decide at the same moment: the first wins, the second gets a clear message.
    - The supervisor changes while a request waits: the new one gets it.
    - A correction overlapping another shift, in the future or over 16 hours is refused.
    - Locked month: refused, with the right message.
    - A supervisor can't open a person from another team by changing the address.
