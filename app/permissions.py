from __future__ import annotations

from enum import Enum

from app.models.enums import Role


class Permission(str, Enum):
    FAMILY_MANAGE = "family.manage"
    INVITE_CREATE = "invite.create"
    ROLES_MANAGE = "roles.manage"
    MEMBERS_MANAGE = "members.manage"
    AUDIT_VIEW = "audit.view"
    CHAT_READ = "chat.read"
    CHAT_WRITE = "chat.write"
    STATUS_SET = "status.set"
    SOS_CREATE = "sos.create"
    SOS_VIEW = "sos.view"
    SOS_ACK = "sos.ack"
    SOS_RESOLVE = "sos.resolve"
    SOS_CANCEL_OWN = "sos.cancel_own"
    CALL = "call"


# Базовые права взрослого участника.
_ADULT_PERMS: set[Permission] = {
    Permission.CHAT_READ,
    Permission.CHAT_WRITE,
    Permission.STATUS_SET,
    Permission.SOS_CREATE,
    Permission.SOS_VIEW,
    Permission.SOS_ACK,
    Permission.SOS_RESOLVE,
    Permission.CALL,
}

# CHILD/ELDER: чат, статусы, SOS, просмотр SOS, отмена своего SOS, звонок.
# Без управления, без ack/resolve.
_DEPENDENT_PERMS: set[Permission] = {
    Permission.CHAT_READ,
    Permission.CHAT_WRITE,
    Permission.STATUS_SET,
    Permission.SOS_CREATE,
    Permission.SOS_VIEW,
    Permission.SOS_CANCEL_OWN,
    Permission.CALL,
}

# OWNER: управление + всё, что у ADULT.
_OWNER_PERMS: set[Permission] = {
    Permission.FAMILY_MANAGE,
    Permission.INVITE_CREATE,
    Permission.ROLES_MANAGE,
    Permission.MEMBERS_MANAGE,
    Permission.AUDIT_VIEW,
} | _ADULT_PERMS

# Матрица прав. Deny by default: всё, чего нет в множестве роли, запрещено.
ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.OWNER: _OWNER_PERMS,
    Role.ADULT: _ADULT_PERMS,
    Role.CHILD: _DEPENDENT_PERMS,
    Role.ELDER: _DEPENDENT_PERMS,
}


def has_permission(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())
