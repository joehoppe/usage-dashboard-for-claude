# Usage Dashboard for Claude

Claude Code quota usage from the local `~/.claude.json` cache, shown in a
small always-on-top desktop window that refreshes in the background. Runs on
macOS and Windows.

**Requires [Claude Code](https://claude.com/claude-code).** The dashboard
reads the local cache Claude Code maintains and shells out to the `claude`
CLI for manual refreshes — without Claude Code installed it has nothing to
show.

> This is an unofficial community project and is not affiliated with,
> endorsed by, or sponsored by Anthropic. Claude is a trademark of
> Anthropic, PBC.

<!-- markdownlint-disable-next-line MD033 -->
<img src="docs/images/app-window.png" width="310" alt="Usage Dashboard for Claude strip: a header reading 66% used, 5m ago, with refresh and help buttons, above one line each for the session, weekly and weekly Fable limits, showing a coloured bar, percent used and time to reset">

## Install

The Refresh button needs the Claude Code CLI. Install it with the native
installer, which puts `claude` in `~/.local/bin`
(`%USERPROFILE%\.local\bin` on Windows), where the app finds it even when
that folder is not on its `PATH`:

```bash
# macOS
curl -fsSL https://claude.ai/install.sh | bash
```

```powershell
# Windows (PowerShell)
irm https://claude.ai/install.ps1 | iex
```

The copy of `claude` bundled inside the VS Code extension is not found:
with only the extension installed, the window still shows quota data, but
Refresh reports "claude not found".

Then install the dashboard:

```bash
pip install -e .
```

This puts `claude-usage-app` (desktop window) and `claude-usage` (CLI) on
your `PATH`. You can also run the app without installing, from the repo root:

```bash
python -m claude_usage.ui.app.main
```

## The window

The window is a compact, frameless strip: a header line, then one line per
limit with a bar, the percent used and the time until it resets. Bar colours
are the severity Claude Code reports — teal, amber, red — and nothing else;
when the data is stale the bars turn hatched and grey. The strip grows to fit
its content but never shrinks below a size you chose. It stays above other
windows and never steals focus when it refreshes — a refresh only repaints.

Drag anywhere on the strip to move it. Hover over it to show **–** (minimise
to the taskbar or Dock), **×** (close) and a resize grip in the bottom-right
corner; right-click for the same Minimise and Close. Closing it stops the
background poller and exits.

The **↻** button invokes `claude -p "/usage"` to refresh Claude Code's quota
cache on demand. This is useful when the strip shows "No quota data cached
yet". While the refresh runs, ↻ dims and the header says "refreshing…". If the
refresh fails, an amber line at the bottom of the strip says why: "Refresh
failed: claude not found", "Refresh failed: timed out", "Refresh failed:
claude exited with an error", or "Refresh failed: quota not updated (logged
out?)". The last one means `claude` ran but fetched nothing, most often because
it is logged out. The line stays until a refresh succeeds; background updates
do not clear it.
To find `claude`, the app looks on its `PATH` and then in `~/.local/bin`
(`%USERPROFILE%\.local\bin` on Windows), where the native installer puts it;
`claude_executable` in config.toml overrides both. Each failure is also
written to a log file: `~/Library/Logs/claude-usage/claude-usage.log` on macOS,
`%LOCALAPPDATA%\claude-usage\Logs\claude-usage.log` on Windows.

The **?** button next to ↻ explains the cost: the refresh spawns a real
(tiny) Claude session, so each click consumes a small amount of your usage
quota. Hover it for the short version, or click it for the full explanation.

The window draws its own text, so the console-encoding caveat that applies to
the CLI on Windows does not apply here.

## Flags

| Flag       | Effect                                               |
|------------|------------------------------------------------------|
| `--path`   | read an alternate `.claude.json` (fixtures, testing) |
| `--config` | read an alternate `config.toml` (fixtures, testing)  |

## Configuration

Optional, read once at startup from
`~/.config/claude-usage/config.toml` (on Windows,
`C:\Users\<you>\.config\claude-usage\config.toml`). No file means defaults,
silently. An unreadable or malformed file, or an out-of-range value, also
falls back to defaults but adds a warning line to the window rather than
failing.

| Key                       | Default | Range  | Effect                                    |
|---------------------------|---------|--------|-------------------------------------------|
| `poll_seconds`            | 10      | 1–600  | seconds between background refreshes      |
| `stale_after_minutes`     | 15      | 1–1440 | reading age at which the view marks STALE |
| `refresh_timeout_seconds` | 60      | 5–600  | timeout in seconds for the Refresh button's `claude -p "/usage"` subprocess |
| `claude_executable`       | absent  | string | explicit path to the `claude` executable for the Refresh button; if unset, resolved from `PATH`, then `~/.local/bin` |

```toml
poll_seconds = 30
stale_after_minutes = 20
refresh_timeout_seconds = 60
# claude_executable = "/path/to/claude"
```

## CLI

`claude-usage` is a one-shot terminal view of the same reading:

<!-- markdownlint-disable-next-line MD033 -->
<img src="docs/images/cli.png" width="532" alt="claude-usage CLI output showing session, weekly, and weekly Fable quota bars with reset times and a promo line">

Pass `--refresh` to refresh Claude Code's quota cache before rendering, like
the window's Refresh button. It spawns a real (tiny) Claude session, so each
refresh consumes a small amount of your usage quota.

See [docs/CLI.md](docs/CLI.md) for the full flags table and Windows console
encoding notes.

## Development

```bash
pip install -e ".[test]"
pytest
```

Linting and formatting use [ruff](https://docs.astral.sh/ruff/):

```bash
pip install -e ".[dev]"
ruff check .
ruff format .
```
