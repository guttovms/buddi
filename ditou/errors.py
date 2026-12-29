from enum import StrEnum


class NotFound(Exception):
    """Also raised for what belongs to another account, so that nobody learns that it exists."""


class Reason(StrEnum):
    CHANGED = "changed"
    NOT_DRAFT = "not_draft"
    EMPTY = "empty"
    ALREADY_SENT = "already_sent"
    CUSTOMER_FIXED = "customer_fixed"


class Refused(Exception):
    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason = reason
