from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ClaimedJob:
    id: UUID
    type: str
    payload: dict
    number: int
    token: UUID


class LeaseLost(Exception):
    pass


def retry_delay(attempts, base_seconds):
    return min(base_seconds * 2 ** min(max(attempts - 1, 0), 16), 300)
