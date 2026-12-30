import logging
from datetime import UTC, datetime, timedelta

import pytest

from claude_usage.application.ports import RefreshOutcome
from claude_usage.application.refresh import RefreshQuota
from claude_usage.domain.quota import QuotaReading, QuotaUnavailable

T0 = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
LOG = logging.getLogger("test.refresh_quota")


def reading(at):
    return QuotaReading(measured_at=at, limits=(), promo_notices=())


OLD = reading(T0)
NEW = reading(T0 + timedelta(seconds=1))
OLDER = reading(T0 - timedelta(seconds=1))


class FrozenClock:
    def __init__(self, now):
        self._now = now

    def now(self):
        return self._now


LATER = FrozenClock(T0 + timedelta(hours=1))  # OLD is no longer recent


class FakeRefresher:
    def __init__(self, outcome=RefreshOutcome.REFRESHED):
        self._outcome = outcome

    def refresh(self):
        return self._outcome


class ScriptedSource:
    def __init__(self, *results):
        self.remaining = list(results)

    def read_quota(self):
        return self.remaining.pop(0)

    def read_error_detail(self):
        return None


def test_advanced_fetch_time_is_refreshed(caplog):
    use_case = RefreshQuota(FakeRefresher(), ScriptedSource(OLD, NEW), LATER, log=LOG)
    assert use_case.refresh() is RefreshOutcome.REFRESHED
    assert caplog.records == []


@pytest.mark.parametrize("before", list(QuotaUnavailable))
def test_first_reading_is_refreshed(before):
    use_case = RefreshQuota(FakeRefresher(), ScriptedSource(before, OLD), LATER)
    assert use_case.refresh() is RefreshOutcome.REFRESHED


@pytest.mark.parametrize(
    ("before", "after", "logged_time"),
    [
        (OLD, OLD, T0.isoformat()),
        (OLD, OLDER, T0.isoformat()),
        (OLD, QuotaUnavailable.READ_ERROR, T0.isoformat()),
        (QuotaUnavailable.NO_QUOTA_KEY, QuotaUnavailable.NO_QUOTA_KEY, "none"),
    ],
)
def test_no_newer_reading_is_not_updated_and_logged_once(before, after, logged_time, caplog):
    use_case = RefreshQuota(FakeRefresher(), ScriptedSource(before, after), LATER, log=LOG)
    assert use_case.refresh() is RefreshOutcome.NOT_UPDATED
    assert [(r.levelname, r.getMessage()) for r in caplog.records] == [
        ("ERROR", f"refresh not_updated: fetchedAt unchanged at {logged_time}")
    ]


@pytest.mark.parametrize(
    "outcome", [RefreshOutcome.NOT_FOUND, RefreshOutcome.TIMED_OUT, RefreshOutcome.FAILED]
)
def test_runner_failure_passes_through_after_one_read(outcome, caplog):
    source = ScriptedSource(OLD, NEW)
    assert RefreshQuota(FakeRefresher(outcome), source, LATER, log=LOG).refresh() is outcome
    assert source.remaining == [NEW]
    assert caplog.records == []


def test_retry_after_not_updated_can_succeed_and_log_is_optional():
    use_case = RefreshQuota(FakeRefresher(), ScriptedSource(OLD, OLD, OLD, NEW), LATER)
    assert use_case.refresh() is RefreshOutcome.NOT_UPDATED
    assert use_case.refresh() is RefreshOutcome.REFRESHED


@pytest.mark.parametrize(
    ("age_seconds", "after", "expected"),
    [
        (0, OLD, RefreshOutcome.REFRESHED),
        (60, OLD, RefreshOutcome.REFRESHED),
        (61, OLD, RefreshOutcome.NOT_UPDATED),
        (-1, OLD, RefreshOutcome.NOT_UPDATED),  # fetch time in the future
        (0, OLDER, RefreshOutcome.NOT_UPDATED),
        (0, QuotaUnavailable.READ_ERROR, RefreshOutcome.NOT_UPDATED),
    ],
)
def test_unchanged_reading_is_refreshed_only_if_it_was_recent(age_seconds, after, expected):
    # claude skips the fetch when its cache is very recent.
    clock = FrozenClock(T0 + timedelta(seconds=age_seconds))
    use_case = RefreshQuota(FakeRefresher(), ScriptedSource(OLD, after), clock)
    assert use_case.refresh() is expected
