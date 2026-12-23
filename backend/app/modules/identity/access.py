"""Who is calling and what they may do. Checked on every request, so a role change or sign-out works at once."""

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import ColumnElement, Date, false, func, literal, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_db
from app.core.errors import AppError, not_found
from app.core.permissions import ALL_ONLY, PERMISSIONS
from app.core.security import read_access_token
from app.modules.employees.models import Assignment, Employee
from app.modules.identity.models import EmployeeRole, Role, Session


@dataclass(frozen=True)
class Grant:
    permissions: frozenset[str]
    scope: str
    site_id: uuid.UUID | None


@dataclass
class Me:
    id: uuid.UUID
    employee: Employee
    session_id: uuid.UUID
    device_id: uuid.UUID | None
    grants: list[Grant] = field(default_factory=list)

    def can(self, permission: str) -> bool:
        return any(self._counts(g, permission) for g in self.grants)

    @staticmethod
    def _counts(grant: Grant, permission: str) -> bool:
        return permission in grant.permissions and (permission not in ALL_ONLY or grant.scope == "all")

    def covers(self, permissions: Iterable[str], scope: str, site_id: uuid.UUID | None) -> bool:
        """Could the caller do all this as well, for at least as many people?"""
        for p in permissions:
            if p in ALL_ONLY and scope != "all":
                continue  # has no effect with this scope
            mine = [g for g in self.grants if self._counts(g, p)]
            if any(g.scope == "all" for g in mine) or (scope == "own" and mine):
                continue
            if scope == "site" and any(g.scope == "site" and g.site_id == site_id for g in mine):
                continue
            return False
        return True

    @property
    def permissions(self) -> list[str]:
        return [p for p in PERMISSIONS if self.can(p)]

    def reach(self, permission: str, employee_id: Any) -> ColumnElement[bool]:
        """The one place that turns a scope into a filter. `employee_id` is the column to filter on."""
        parts: list[ColumnElement[bool]] = []
        for grant in self.grants:
            if not self._counts(grant, permission):
                continue
            if grant.scope == "all":
                return true()
            if grant.scope == "own":
                parts.append(employee_id == self.id)
                continue
            # Somebody who left still belongs to their last team, so open punches can be decided there
            today = literal(clock.today(), Date)
            on = func.least(today, func.coalesce(Employee.left_on, today), type_=Date)
            now = (
                select(Assignment.employee_id)
                .join(Employee, Employee.id == Assignment.employee_id)
                .where(Assignment.valid.contains(on))
            )
            where = (
                Assignment.supervisor_id == self.id
                if grant.scope == "team"
                else Assignment.site_id == grant.site_id
            )
            parts.append(employee_id.in_(now.where(where)))
        return or_(*parts) if parts else false()


UNAUTHORISED = AppError(401, "signed_out", "Please sign in again.")


async def current(request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Me:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    ids = read_access_token(token) if scheme.lower() == "bearer" else None
    if ids is None:
        raise UNAUTHORISED
    session_id, employee_id = ids
    q = (
        select(Employee, Session.device_id)
        .join(Session, Session.employee_id == Employee.id)
        .where(
            Session.id == session_id,
            Employee.id == employee_id,
            Session.revoked_at.is_(None),
            Employee.status != "left",
        )
    )
    row = (await db.execute(q)).one_or_none()
    if row is None:
        raise UNAUTHORISED
    employee, device_id = row
    if employee.left_on is not None and employee.left_on < clock.today():
        raise UNAUTHORISED
    grants = (
        await db.execute(
            select(Role.permissions, EmployeeRole.scope, EmployeeRole.site_id)
            .join(Role, Role.id == EmployeeRole.role_id)
            .where(EmployeeRole.employee_id == employee_id)
        )
    ).all()
    return Me(
        employee.id, employee, session_id, device_id, [Grant(frozenset(p), s, site) for p, s, site in grants]
    )


def require(permission: str) -> Callable:
    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission: {permission}")

    async def check(me: Annotated[Me, Depends(current)]) -> Me:
        if not me.can(permission):
            raise AppError(403, "not_allowed", "You don't have permission for this.")
        return me

    return check


async def reachable(
    db: AsyncSession,
    me: Me,
    permission: str | tuple[str, ...],
    employee_id: uuid.UUID,
    *,
    not_self: bool = False,
) -> Employee:
    """Load one person (several permissions: any of them), or answer 404 if they are outside the caller's scope: that hides whether they exist."""
    names = (permission,) if isinstance(permission, str) else permission
    person = await db.scalar(
        select(Employee).where(
            Employee.id == employee_id, or_(false(), *(me.reach(p, Employee.id) for p in names))
        )
    )
    if person is None:
        raise not_found("Employee")
    if not_self and person.id == me.id:
        raise AppError(
            403, "own_request", "You can't do this for yourself. Ask another person who has the permission."
        )
    return person
