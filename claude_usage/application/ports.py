"""Ports the application ring declares; infrastructure conforms structurally."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Protocol

from claude_usage.domain.quota import STALE_AFTER, QuotaReading, QuotaUnavailable


class QuotaSource(Protocol):
    def read_quota(self) -> QuotaReading | QuotaUnavailable: ...
    def read_error_detail(self) -> str | None: ...


class RefreshOutcome(Enum):
    # The trailing comments are a column: each outcome against what produced it.
    # fmt: off
    REFRESHED = "refreshed"      # process exited 0
    NOT_FOUND = "not_found"      # no claude executable resolved
    TIMED_OUT = "timed_out"      # exceeded refresh_timeout_seconds
    FAILED = "failed"            # non-zero exit, or the spawn itself failed
    NOT_UPDATED = "not_updated"  # exited 0 but fetchedAtMs did not advance
    # fmt: on


class QuotaRefresher(Protocol):
    def refresh(self) -> RefreshOutcome: ...


class Clock(Protocol):
    def now(self) -> datetime: ...


@dataclass(frozen=True)
class Config:
    poll_seconds: int = 10
    stale_after: timedelta = STALE_AFTER
    refresh_timeout_seconds: int = 60
    claude_executable: str | None = None
    warnings: tuple[str, ...] = ()


class ConfigSource(Protocol):
    def read_config(self) -> Config: ...
