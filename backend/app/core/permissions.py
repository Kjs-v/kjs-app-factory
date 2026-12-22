"""Every permission in one list. Roles are data: an admin builds them from these on the web.

New module: add its permissions here, use require("...") on its routes, done.
"""

PERMISSIONS: dict[str, str] = {
    "attendance.view": "See attendance",
    "attendance.assist": "Punch for someone else",
    "punches.review": "Decide on marked punches",
    "corrections.decide": "Approve corrections",
    "faces.review": "Approve enrolled faces",
    "employees.view": "See employees",
    "employees.manage": "Add and change employees",
    "employees.codes": "Create activation codes",
    "sites.manage": "Set up sites and their radius",
    "shifts.manage": "Set up shifts and holidays",
    "leave.decide": "Approve leave as the supervisor (first step)",
    "leave.approve_hr": "Approve leave as HR (last step)",
    "leave.manage": "Set up leave types and balances",
    "reports.run": "Download reports",
    "months.lock": "Lock and unlock months",
    "settings.manage": "Change settings",
    "roles.manage": "Change roles and who has them",
    "audit.view": "See the audit log",
}
SCOPES = ("own", "team", "site", "all")
# These act on the whole company, so a team or site scope makes no sense for them
ALL_ONLY = {
    "sites.manage",
    "shifts.manage",
    "settings.manage",
    "roles.manage",
    "audit.view",
    "months.lock",
    "employees.manage",
    "leave.manage",
}

SUPERVISOR = [
    "attendance.view",
    "attendance.assist",
    "punches.review",
    "corrections.decide",
    "leave.decide",
    "faces.review",
    "employees.view",
    "employees.codes",
]
HR = [p for p in PERMISSIONS if p not in ("roles.manage", "settings.manage")]
DEFAULT_ROLES: dict[str, list[str]] = {"Supervisor": SUPERVISOR, "HR": HR, "Admin": list(PERMISSIONS)}
