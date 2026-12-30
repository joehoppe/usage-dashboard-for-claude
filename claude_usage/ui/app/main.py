"""Composition root: config + adapters -> UsageService -> PollerThread ->
QuotaFrame -> wx.MainLoop. Config is read once at startup, not per poll.
"""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

import wx

from claude_usage.application.ports import Config
from claude_usage.application.refresh import RefreshQuota
from claude_usage.application.usage import UsageService
from claude_usage.infrastructure.claude_cli import ClaudeCliRefresher
from claude_usage.infrastructure.claude_json import ClaudeJsonQuotaSource
from claude_usage.infrastructure.clock import SystemClock
from claude_usage.infrastructure.config import TomlConfigSource
from claude_usage.infrastructure.log_file import default_log_path, open_refresh_log
from claude_usage.ui.app.frame import QuotaFrame
from claude_usage.ui.app.icon import attach_app_icon, set_app_user_model_id
from claude_usage.ui.app.poller import PollerThread
from claude_usage.ui.app.refresh import RefreshWorker, outcome_notice

_JOIN_TIMEOUT_SECONDS = 2.0


class _App(wx.App):
    """wx.App that restores the strip on a Dock-icon click (macOS), the way
    back from minimise when a borderless window could only hide."""

    def MacReopenApp(self) -> None:
        frame = self.GetTopWindow()
        if isinstance(frame, QuotaFrame):
            frame.restore()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claude-usage-app",
        description="Always-on-top window showing Claude Code quota usage.",
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=None,
        help="read an alternate .claude.json (fixtures, testing)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="read an alternate config.toml (fixtures, testing)",
    )
    return parser


def _enable_dark_titlebar(app: wx.App) -> bool:
    """Paint the native window chrome dark to match the forced dark content.

    Must run before any window exists. `Appearance.Dark` rather than
    `Appearance.System`: theme.py forces a dark palette whatever the OS theme
    is, so the title bar must not flip to light under a light OS theme.
    SetAppearance is the portable wxWidgets 3.3 API — on MSW it enables dark
    mode, on macOS it sets the NSApplication appearance. Its MSW-only
    predecessor (MSWEnableDarkMode) exists off Windows too but only as a stub
    that raises NotImplementedError, so presence-of-name is not a usable
    feature test there. On wxPython < 4.3 SetAppearance itself is absent;
    report failure rather than raising.
    """
    set_appearance = getattr(app, "SetAppearance", None)
    if set_appearance is None:
        return False
    # wxPython's stubs type Appearance/AppearanceResult as Union aliases and
    # hoist Dark/Ok onto wx.App; at runtime only these nested enums exist.
    return set_appearance(wx.App.Appearance.Dark) == wx.App.AppearanceResult.Ok  # type: ignore[attr-defined]


def _build_refresher(config: Config, path: Path | None, log: logging.Logger) -> RefreshQuota:
    return RefreshQuota(
        ClaudeCliRefresher(
            executable=config.claude_executable,
            timeout_seconds=config.refresh_timeout_seconds,
            log=log,
        ),
        # Its own source, not the poller's: this one runs on the refresh worker
        # thread, and the two threads must not share _last_error_detail.
        ClaudeJsonQuotaSource(path),
        SystemClock(),
        log=log,
    )


def main(argv: list[str] | None = None) -> int:
    # Before anything can create a window: the taskbar button takes its icon
    # from the process AppUserModelID, and that is read once, at creation.
    set_app_user_model_id()

    args = build_parser().parse_args(argv)
    config = TomlConfigSource(args.config).read_config()
    service = UsageService(
        ClaudeJsonQuotaSource(args.path), SystemClock(), stale_after=config.stale_after
    )

    app = _App()
    _enable_dark_titlebar(app)

    def on_refresh() -> None:
        # Closes over `worker`, assigned below — safe because the callback
        # only fires on a ↻ click, after wiring completes. The frame ignores
        # clicks while a run is in flight; if start() is refused anyway, the
        # in-flight run's delivery ends the refreshing state.
        frame.begin_refresh()
        worker.start()

    # `on_close` closes over `poller`, assigned on the next line — safe
    # because the callback only runs after the user closes the window, by
    # which point `poller` is bound.
    frame = QuotaFrame(on_close=lambda: poller.stop(), on_refresh=on_refresh)
    poller = PollerThread(service, config, on_view=frame.show_view)

    def deliver(view, outcome) -> None:
        # Record the outcome first so the new view renders with it in one pass.
        frame.end_refresh(outcome_notice(outcome))
        frame.show_view(view)

    worker = RefreshWorker(
        _build_refresher(
            config, args.path, open_refresh_log(default_log_path(os.environ, Path.home()))
        ),
        read_view=poller.refresh_once,
        deliver=deliver,
    )

    # Held until MainLoop exits: dropping the TaskBarIcon reverts the Dock tile.
    dock_icon = attach_app_icon(frame)

    frame.show_view(poller.refresh_once())  # one synchronous pass first —
    poller.start()  # the window never flashes empty
    frame.Show()
    app.MainLoop()

    if dock_icon is not None:
        dock_icon.Destroy()

    # Joined after MainLoop rather than inside on_close: the close handler
    # runs on the GUI thread, and blocking it there stalls teardown.
    poller.stop()
    poller.join(timeout=_JOIN_TIMEOUT_SECONDS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
