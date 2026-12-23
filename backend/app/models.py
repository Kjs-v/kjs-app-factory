"""Every table in one place, so Alembic and the tests see them all."""

from app.modules.attendance import models as attendance
from app.modules.audit import models as audit
from app.modules.company import models as company
from app.modules.employees import models as employees
from app.modules.faces import models as faces
from app.modules.identity import models as identity
from app.modules.leave import models as leave
from app.modules.notify import models as notify
from app.modules.reports import models as reports
from app.modules.workplace import models as workplace

ALL_MODELS = [attendance, audit, company, employees, faces, identity, leave, notify, reports, workplace]
