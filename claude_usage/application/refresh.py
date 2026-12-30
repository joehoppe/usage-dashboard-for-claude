"""Refresh use case: run the refresher, then check that the quota is fresh."""

from __future__ import annotations

import logging
from datetime import timedelta

from claude_usage.application.ports import Clock, QuotaRefresher, QuotaSource, RefreshOutcome
from claude_usage.domain.quota import QuotaReading

# `claude` skips the fetch when its cache is very recent. The limit is
# undocumented: measured, it skipped at about 11 s and fetched at 60 s.
_RECENT = timedelta(seconds=60)


class RefreshQuota:
    """Wraps a refresher and reports REFRESHED only if the quota is fresh.

    The strip's refresh worker and `claude-usage --refresh` call it in place
    of the refresher it wraps; it has the same `refresh()` shape. It never
    raises and keeps no state between calls.

    Exit 0 alone isn't trusted: logged out, `claude` exits 0 without fetching
    the quota. So the reading is compared before and after the run:

    - A later fetch time is a success.
    - No reading before and one after is a success: the first fetch after
      logging in.
    - The same reading is a success only if it was already recent before the
      run, because `claude` then skips the fetch even when logged in. Judged
      before the run so that a slow `claude` can't age it past the limit.
    - Anything else is NOT_UPDATED, with one ERROR entry in the log. That
      includes an unreadable file after the run: a false alarm is better than
      a silent miss.
    """

    def __init__(
        self,
        refresher: QuotaRefresher,
        quota_source: QuotaSource,
        clock: Clock,
        log: logging.Logger | None = None,
    ) -> None:
        self._refresher = refresher
        self._quota_source = quota_source
        self._clock = clock
        self._log = log

    def refresh(self) -> RefreshOutcome:
        before = self._quota_source.read_quota()
        started_at = self._clock.now()
        outcome = self._refresher.refresh()
        if outcome is not RefreshOutcome.REFRESHED:
            return outcome

        after = self._quota_source.read_quota()
        if isinstance(after, QuotaReading):
            if not isinstance(before, QuotaReading) or after.measured_at > before.measured_at:
                return RefreshOutcome.REFRESHED
            was_recent = timedelta(0) <= before.age(started_at) <= _RECENT
            if after.measured_at == before.measured_at and was_recent:
                return RefreshOutcome.REFRESHED

        if self._log is not None:
            fetched_at = (
                before.measured_at.isoformat() if isinstance(before, QuotaReading) else "none"
            )
            self._log.error("refresh not_updated: fetchedAt unchanged at %s", fetched_at)
        return RefreshOutcome.NOT_UPDATED
