"""Roles are data. An admin builds them from the permission list; nobody can give more than they have."""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, bad, conflict, not_found
from app.core.permissions import ALL_ONLY, PERMISSIONS
from app.modules.audit import service as audit
from app.modules.employees.models import Employee
from app.modules.identity.access import Me
from app.modules.identity.models import EmployeeRole, Role
from app.modules.identity.schemas import GrantIn, GrantOut, RoleIn, RoleOut
from app.modules.workplace.models import Site

LOCK = 7_310_001  # one role change at a time, so two admins can't remove each other at the same moment


async def _lock(db: AsyncSession) -> None:
    await db.execute(select(func.pg_advisory_xact_lock(LOCK)))


async def list_roles(db: AsyncSession) -> list[RoleOut]:
    q = (
        select(Role, func.count(func.distinct(EmployeeRole.employee_id)))
        .outerjoin(EmployeeRole, EmployeeRole.role_id == Role.id)
        .group_by(Role.id)
        .order_by(Role.name)
    )
    return [
        RoleOut(id=r.id, name=r.name, permissions=r.permissions, people=n)
        for r, n in (await db.execute(q)).all()
    ]


def _check(me: Me, permissions: list[str], scope: str = "all", site_id: uuid.UUID | None = None) -> list[str]:
    """A role itself counts as "all", because it can be given to anybody."""
    unknown = set(permissions) - set(PERMISSIONS)
    if unknown:
        raise bad("unknown_permission", f"Unknown permission: {', '.join(sorted(unknown))}")
    more = [p for p in permissions if not me.covers([p], scope, site_id)]
    if more:
        raise AppError(403, "too_much", "You can't give more than you have yourself.", more)
    return [p for p in PERMISSIONS if p in permissions]


async def _admin_left(db: AsyncSession) -> None:
    """Somebody must always be able to manage roles."""
    await db.flush()
    q = (
        select(EmployeeRole.id)
        .join(Role, Role.id == EmployeeRole.role_id)
        .join(Employee, Employee.id == EmployeeRole.employee_id)
        .where(
            Role.permissions.contains(["roles.manage"]),
            EmployeeRole.scope == "all",
            Employee.status != "left",
        )
        .limit(1)
    )
    if await db.scalar(q) is None:
        raise conflict("last_admin", "At least one person must be able to manage roles.")


async def save_role(db: AsyncSession, me: Me, role_id: uuid.UUID | None, body: RoleIn) -> uuid.UUID:
    await _lock(db)
    permissions = _check(me, body.permissions)
    if await db.scalar(
        select(Role.id).where(
            func.lower(Role.name) == body.name.lower(), Role.id != (role_id or uuid.uuid4())
        )
    ):
        raise conflict("name_taken", "A role with this name already exists.")
    if role_id is None:
        role = Role(name=body.name, permissions=permissions)
        db.add(role)
        await db.flush()
        audit.record(db, me.id, "role.create", "role", role.id, after=body.model_dump())
    else:
        found = await db.get(Role, role_id, with_for_update=True)
        if found is None:
            raise not_found("Role")
        role = found
        _check(me, role.permissions)  # can't touch a role stronger than your own
        if (
            await db.scalar(
                select(EmployeeRole.id).where(
                    EmployeeRole.role_id == role_id, EmployeeRole.employee_id == me.id
                )
            )
            and "roles.manage" in role.permissions
            and "roles.manage" not in permissions
        ):
            raise conflict("own_role", "You can't remove your own right to manage roles.")
        audit.record(
            db,
            me.id,
            "role.change",
            "role",
            role.id,
            {"name": role.name, "permissions": role.permissions},
            body.model_dump(),
        )
        role.name, role.permissions = body.name, permissions
        await _admin_left(db)
    await db.commit()
    return role.id


async def delete_role(db: AsyncSession, me: Me, role_id: uuid.UUID) -> None:
    await _lock(db)
    role = await db.get(Role, role_id, with_for_update=True)
    if role is None:
        raise not_found("Role")
    if await db.scalar(select(EmployeeRole.id).where(EmployeeRole.role_id == role_id).limit(1)):
        raise conflict("in_use", "People still have this role. Give them another one first.")
    audit.record(
        db, me.id, "role.delete", "role", role.id, {"name": role.name, "permissions": role.permissions}
    )
    await db.delete(role)
    await db.commit()


async def grants_of(db: AsyncSession, employee_id: uuid.UUID) -> list[GrantOut]:
    q = (
        select(EmployeeRole, Role.name, Site.name)
        .join(Role, Role.id == EmployeeRole.role_id)
        .outerjoin(Site, Site.id == EmployeeRole.site_id)
        .where(EmployeeRole.employee_id == employee_id)
        .order_by(Role.name)
    )
    return [
        GrantOut(role_id=g.role_id, scope=g.scope, site_id=g.site_id, role_name=role, site_name=site)
        for g, role, site in (await db.execute(q)).all()
    ]


async def set_grants(db: AsyncSession, me: Me, employee_id: uuid.UUID, grants: list[GrantIn]) -> None:
    await _lock(db)
    if employee_id == me.id:
        raise AppError(403, "own_request", "You can't change your own roles. Ask another admin.")
    person = await db.get(Employee, employee_id)
    if person is None:
        raise not_found("Employee")
    roles = {r.id: r for r in (await db.scalars(select(Role))).all()}
    before = await grants_of(db, employee_id)
    for old in before:
        _check(me, roles[old.role_id].permissions, old.scope, old.site_id)
    for g in grants:
        role = roles.get(g.role_id)
        if role is None:
            raise not_found("Role")
        _check(me, role.permissions, g.scope, g.site_id)
        if (g.scope == "site") != (g.site_id is not None):
            raise bad("bad_scope", "Choose a site for the site scope, and only then.")
        useless = ALL_ONLY & set(role.permissions)
        if g.scope != "all" and useless and useless == set(role.permissions):
            raise bad("bad_scope", "This role only works for the whole company.")
    await db.execute(delete(EmployeeRole).where(EmployeeRole.employee_id == employee_id))
    db.add_all(
        [
            EmployeeRole(employee_id=employee_id, **g)
            for g in {tuple(x.model_dump().items()): x.model_dump() for x in grants}.values()
        ]
    )
    audit.record(
        db,
        me.id,
        "roles.assign",
        "employee",
        employee_id,
        {"roles": [g.model_dump(mode="json") for g in before]},
        {"roles": [g.model_dump(mode="json") for g in grants]},
    )
    await _admin_left(db)
    await db.commit()


async def stronger_than(db: AsyncSession, me: Me, employee_id: uuid.UUID | None = None) -> set[uuid.UUID]:
    """People who may do something the caller may not, or for more people. Changing their email or giving
    them a code would hand over their login."""
    q = select(EmployeeRole.employee_id, Role.permissions, EmployeeRole.scope, EmployeeRole.site_id).join(
        Role, Role.id == EmployeeRole.role_id
    )
    if employee_id is not None:
        q = q.where(EmployeeRole.employee_id == employee_id)
    rows = (await db.execute(q)).all()
    return {
        person
        for person, permissions, scope, site in rows
        if person != me.id and not me.covers(permissions, scope, site)
    }


async def not_stronger(db: AsyncSession, me: Me, employee_id: uuid.UUID) -> None:
    if await stronger_than(db, me, employee_id):
        raise AppError(403, "too_strong", "This person has more rights than you. Ask an admin.")
