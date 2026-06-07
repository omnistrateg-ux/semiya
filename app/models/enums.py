from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    OWNER = "OWNER"
    ADULT = "ADULT"
    CHILD = "CHILD"
    ELDER = "ELDER"


class MemberStatus(str, Enum):
    ACTIVE = "ACTIVE"
    REMOVED = "REMOVED"


class InviteStatus(str, Enum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


class ConversationKind(str, Enum):
    MAIN = "MAIN"


class MessageType(str, Enum):
    TEXT = "TEXT"
    SYSTEM = "SYSTEM"


class SafetyType(str, Enum):
    SOS = "SOS"
    HOME = "HOME"
    OK = "OK"


class SafetyStatus(str, Enum):
    ACTIVE = "ACTIVE"
    ACKED = "ACKED"
    RESOLVED = "RESOLVED"
    CANCELLED = "CANCELLED"


class NotificationType(str, Enum):
    SOS = "SOS"
    SOS_ACKED = "SOS_ACKED"
    SOS_RESOLVED = "SOS_RESOLVED"
    SAFETY_STATUS = "SAFETY_STATUS"
    GENERIC = "GENERIC"
