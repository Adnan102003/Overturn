"""Domain enumerations for Overturn."""

from enum import Enum


class DefeaterType(str, Enum):
    NEW_VALUE = "NEW_VALUE"
    EXCEPTION = "EXCEPTION"
    SCOPE_CHANGE = "SCOPE_CHANGE"
    NEW_LIST_MEMBER = "NEW_LIST_MEMBER"
    COUNTEREXAMPLE = "COUNTEREXAMPLE"


class Verdict(str, Enum):
    OVERTURNS = "OVERTURNS"
    NARROWS = "NARROWS"
    EXTENDS = "EXTENDS"
    UNRELATED = "UNRELATED"
    UNCERTAIN = "UNCERTAIN"


class ClaimState(str, Enum):
    ACTIVE = "ACTIVE"
    UNDER_REVIEW = "UNDER_REVIEW"
    POTENTIALLY_STALE = "POTENTIALLY_STALE"
    INVALIDATED = "INVALIDATED"
    SUPERSEDED = "SUPERSEDED"
    ARCHIVED = "ARCHIVED"


class UserRole(str, Enum):
    ADMIN = "admin"
    WORKSPACE_MANAGER = "workspace_manager"
    ANALYST = "analyst"
    VIEWER = "viewer"


class OperatingMode(str, Enum):
    REAL_AI = "real_ai"
    LIGHTWEIGHT_DEMO = "lightweight_demo"
    DETERMINISTIC_TEST = "deterministic_test"


class AlertSeverity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class AlertStatus(str, Enum):
    UNREAD = "unread"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"
    RESOLVED = "resolved"


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"
    ARCHIVED = "archived"


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


class AccessLevel(str, Enum):
    PUBLIC = "public"
    WORKSPACE = "workspace"
    RESTRICTED = "restricted"
    CONFIDENTIAL = "confidential"


class RevisionStatus(str, Enum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    RESTORED = "restored"


ROLE_HIERARCHY = {
    UserRole.VIEWER.value: 1,
    UserRole.ANALYST.value: 2,
    UserRole.WORKSPACE_MANAGER.value: 3,
    UserRole.ADMIN.value: 4,
}
