"""
`python -m aistack.cli.vigil` — the vigil: watch health and the dock, notify Gotify of changes.

    python -m aistack.cli.vigil                one pass
    python -m aistack.cli.vigil --every 900    a pass every 15 minutes, for ever
    python -m aistack.cli.vigil --dry-run      one pass, the message printed, not sent
    python -m aistack.cli.vigil --test         send a test message to Gotify

A pass assesses security (`aistack.cli.security_assess`, ADR-0028 T4a),
renders the health cockpit and the console again (so their score
is never older than one pass), records the declarations edited by hand
(`aistack.cli.declarations_observe`), compares health and the dock's proposals
with the previous pass, and sends what changed to Gotify in one message
(`aistack.vigil.notify`); security has its own rules (`aistack.vigil.security_notify`: at once from "to fix", one message a day for "to watch", a maintenance window for the owner's own work). In Docker it is the `vigil` service, run every
15 minutes.
"""

from __future__ import annotations

import argparse
import dataclasses
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from aistack import arrivals
from aistack.api_keys import apply_to_environ
from aistack.boot_checks.load import load_boot_checks_yaml
from aistack.boot_checks.usage import read_samples as read_disk_samples
from aistack.config import configured
from aistack.data_budget.budget import compact_if_due, human_size, load_data_budget
from aistack.declaration.validate import read_invalid
from aistack.dock import proposals as store
from aistack.hosts.records import load_hosts_declaration
from aistack.i18n import default_languages, translator_for
from aistack.instance.yaml import load_instance_config_yaml
from aistack.security import series, window
from aistack.security.definition import SecurityDefinition
from aistack.security.yaml import load_security_yaml
from aistack.vigil import (
    boot_notify,
    disk_notify,
    notify,
    security_notify,
    self_monitoring,
    snapshot,
)
from aistack.web.decided import (
    decided_indicator,
    hidden_boot_controls,
    hidden_cockpit_keys,
    hidden_security_keys,
)

GENERATED_DIR = Path("reports/generated")
# One start-up check pass, the wait for the AI engine included (`boot_checks.choice.ASK_SECONDS`, 300 s, is the engine's share).
BOOT_CHECK_SECONDS = 420
INSTANCE_CONFIG = configured(Path(__file__).resolve().parents[1] / "instance" / "definitions" / "instance_config.yml")
ARRIVALS = configured(Path(__file__).resolve().parents[1] / "arrivals" / "definitions" / "arrivals.yml")
BOOT_CHECKS = configured(Path(__file__).resolve().parents[1] / "boot_checks" / "definitions" / "boot_checks.yml")
SECURITY = configured(Path(__file__).resolve().parents[1] / "security" / "definitions" / "security.yml")
RENDERS = (
    "aistack.cli.health_render",
    "aistack.cli.console_render",
    "aistack.cli.declarations_observe",
    # The quality loop (CADRAGE 2026-11-29): judges every subject's pending
    # reasoning-history round and retries the ones found wanting. Pure
    # logic over `reports/generated/ai-reasoning/` — nothing else in
    # `_render` depends on it, so its own order among the others does not matter.
    "aistack.cli.ai_quality_loop",
)


# Rendered once, when missing: on a new installation nothing else renders
# the Architecture page or builds the Time Machine's graph. Afterwards each
# is rebuilt on demand.
FIRST_RENDERS = (
    ("aistack.cli.architecture_render", Path("architecture.html")),
    ("aistack.cli.timemachine_rebuild", Path("timemachine") / "graph"),
)


def _run(module: str) -> None:
    done = subprocess.run([sys.executable, "-m", module], capture_output=True, text=True, timeout=900)
    if done.returncode != 0:
        print(f"{module}: exit {done.returncode}: {(done.stderr or done.stdout).strip()[-400:]}", flush=True)


def _run_watched(module: str) -> tuple[bool, str]:
    """Like `_run`, but returns the outcome instead of only printing it: the
    self-monitoring watch (CADRAGE 2026-11-29, point 7) needs to know, for
    `console_render` and `health_render`, not just that a pass failed but
    that it did, durably, past this one `print`. A hang counts as a failure
    too — the previous verdict standing (`_boot_check`'s own choice) is
    right for a start-up check, but a render that never finishes is exactly
    the "no page produced" this watch exists to catch."""

    try:
        done = subprocess.run([sys.executable, "-m", module], capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        detail = "no answer within 900 s"
        print(f"{module}: {detail}", flush=True)
        return False, detail

    detail = (done.stderr or done.stdout).strip()[-400:]
    if done.returncode != 0:
        print(f"{module}: exit {done.returncode}: {detail}", flush=True)

    return done.returncode == 0, detail


def first_renders(generated: Path, run: Callable[[str], None] = _run) -> list[str]:
    """Render what a new installation does not have yet; returns the modules run."""

    missing = [module for module, made in FIRST_RENDERS if not (generated / made).exists()]
    for module in missing:
        run(module)
    return missing


def _assess(generated: Path) -> None:
    """
    The security assessment (ADR-0028 T4a). It exits with 1 when a finding is to
    fix: that is its answer, not a failure. Any other exit 1 (the module is not
    in the image, say) is no answer, and says so.
    """

    done = subprocess.run(
        [sys.executable, "-m", "aistack.cli.security_assess", str(generated)], capture_output=True, text=True, timeout=900
    )
    answered = done.returncode == 0 or (done.returncode == 1 and done.stdout.startswith("Security assessment:"))

    if not answered:
        print(f"aistack.cli.security_assess: exit {done.returncode}: {(done.stderr or done.stdout).strip()[-400:]}", flush=True)


def _boot_check(generated: Path) -> None:
    """
    How the host started (ADR-0032, slice B3). The verdict is the answer, in the exit
    code: 0 to 2 say how the start looks, 3 that the facts are missing or old. Anything
    else (the module is not in the image, say) is no answer, and says so.
    """

    try:
        done = subprocess.run(
            [sys.executable, "-m", "aistack.cli.boot_check", "--once", "--ai", "--output", str(generated)],
            capture_output=True,
            text=True,
            timeout=BOOT_CHECK_SECONDS,
        )
    except subprocess.TimeoutExpired:
        print(f"aistack.cli.boot_check: no answer within {BOOT_CHECK_SECONDS} s; the verdict of the previous pass stands", flush=True)

        return

    if done.returncode not in (0, 1, 2, 3):
        print(f"aistack.cli.boot_check: exit {done.returncode}: {(done.stderr or done.stdout).strip()[-400:]}", flush=True)


def _security_definition() -> SecurityDefinition:
    """`security.yml`; a declaration that cannot be read must not stop the vigil."""

    try:
        return load_security_yaml(SECURITY)
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"vigil: security.yml not read ({error}); defaults used", flush=True)
        return SecurityDefinition()


def _render(generated: Path = GENERATED_DIR) -> None:
    first_renders(generated)
    _assess(generated)
    _boot_check(generated)
    now = datetime.now(timezone.utc).isoformat()
    for module in RENDERS:
        if module in self_monitoring.WATCHED:
            ok, detail = _run_watched(module)
            self_monitoring.record(module, ok, detail, now, generated / "self-monitoring.json")
        else:
            _run(module)


def _compact(generated: Path) -> None:
    """Compress observations older than the data budget's window, once a day (ADR-0021)."""

    try:
        done = compact_if_due(generated, load_data_budget())
    except (OSError, ValueError) as error:
        print(f"vigil: compaction skipped ({error})", flush=True)
        return
    if done is not None and (done.files or done.problems):
        print(
            f"vigil: {done.files} old observation(s) compressed "
            f"({human_size(done.before)} → {human_size(done.after)})"
            + (f", {len(done.problems)} problem(s): {done.problems[0]}" if done.problems else ""),
            flush=True,
        )


def _scan() -> None:
    """The network discovery, when `arrivals.yml` asks the vigil to run it (ADR-0026)."""

    _run("aistack.cli.network_docker_discover")


def _arrivals(generated: Path, now: datetime | None = None) -> tuple[list[arrivals.Arrival], dict[str, Any] | None]:
    """What appeared since the last pass, and the state to keep once it was said; never stops the vigil."""

    try:
        return arrivals.run(
            generated,
            arrivals.load_arrivals_yaml(ARRIVALS),
            snapshot.read(generated),
            {host.address for host in load_hosts_declaration(generated).hosts if host.address},
            now=now or datetime.now(timezone.utc),
            scan=_scan,
        )
    except (OSError, ValueError) as error:
        print(f"vigil: arrivals skipped ({error})", flush=True)
        return [], None


def _boot_summary(t: Callable[..., str], previous: notify.State, generated: Path, now: datetime, timezone_name: str) -> tuple[list[notify.Event], str]:
    """The morning summary of the start-up checks (ADR-0032, B6); a declaration that cannot be read must not stop the vigil."""

    try:
        return boot_notify.events(
            t,
            previous,
            generated,
            load_boot_checks_yaml(BOOT_CHECKS),
            now,
            timezone_name,
            hidden_boot_controls(generated, now),
            lambda shown: decided_indicator(generated, shown, now),
        )
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"vigil: boot_checks.yml not read ({error}); no morning summary", flush=True)
        return [], previous.boot_summary_day


def _disk_alerts(t: Callable[..., str], previous: notify.State, now: datetime) -> disk_notify.Outcome:
    """The data disks as they are now, told at once when one crosses a level (ADR-0032, D1); never stops the vigil."""

    try:
        definition = load_boot_checks_yaml(BOOT_CHECKS)
        samples = read_disk_samples(definition.usage_points, now)
        return disk_notify.events(t, previous, samples, now, definition)
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"vigil: disk alerts skipped ({error})", flush=True)
        return disk_notify.Outcome([], previous.disk_levels, previous.disk_recent)


def _console_url() -> str:
    try:
        return load_instance_config_yaml(INSTANCE_CONFIG).service_url("web_lan") + "/console.html"
    except (OSError, ValueError):
        return ""


def one_pass(generated: Path, gotify: notify.Gotify | None, dry_run: bool, render: bool = True) -> int:
    _compact(generated)
    if render:
        _render(generated)
    t = translator_for(default_languages().reference)
    previous = notify.read_state(generated)
    now = datetime.now(timezone.utc)
    taken = snapshot.read(generated)
    found, current = notify.events(
        t,
        previous,
        taken,
        store.all_proposals(generated),
        read_invalid(generated),
        hidden_cockpit_keys(generated, [finding.key for finding in taken.findings] if taken is not None else [], now),
    )
    appeared, following = _arrivals(generated)
    found += [notify.arrival_event(t, arrival) for arrival in appeared]
    definition = _security_definition()
    expired = None if dry_run else window.close_if_expired(generated, now)
    opened = window.current(generated, now)
    told = security_notify.events(
        t, previous, series.read_report(generated), opened, expired, now, definition, hidden_security_keys(generated, now)
    )
    found += told.events
    summary, summary_day = _boot_summary(t, previous, generated, now, definition.digest_timezone)
    found += summary
    disks = _disk_alerts(t, previous, now)
    found += disks.events
    current = dataclasses.replace(
        current,
        security_known=told.known,
        security_told=told.told,
        watch_since=told.watch_since,
        digest_day=told.digest_day,
        boot_summary_day=summary_day,
        disk_levels=disks.levels,
        disk_recent=disks.recent,
    )
    if not dry_run:
        # Before the send: a Gotify that does not answer must not leave a gap in the graphs.
        series.append(generated, now, opened is not None, definition.series_days)
    message = notify.compose(t, found)
    if message is None:
        print("vigil: nothing new" + ("" if previous.known else " (first pass: what is there is noted)"), flush=True)
    elif dry_run or gotify is None:
        print(f"vigil: {message.title}\n{message.body}", flush=True)
        if gotify is None and not dry_run:
            print(f"vigil: notifications off ({notify.URL_VARIABLE} / {notify.TOKEN_VARIABLE} not set)", flush=True)
    else:
        try:
            gotify.send(message, click=_console_url())
            print(f"vigil: sent — {message.title}", flush=True)
        except OSError as error:
            # Not noted: the same events are tried again at the next pass.
            print(f"vigil: Gotify did not answer ({error}); tried again next pass", flush=True)
            return 1
    if not dry_run:
        notify.write_state(generated, current)
        if following is not None:
            arrivals.remember(generated, following)
    return 0


def main(argv: list[str] | None = None, generated: Path = GENERATED_DIR) -> int:
    parser = argparse.ArgumentParser(prog="python -m aistack.cli.vigil", description=__doc__.split("\n\n")[0])
    parser.add_argument("--every", type=int, default=0, help="seconds between passes; one pass when absent")
    parser.add_argument("--dry-run", action="store_true", help="print the message instead of sending it")
    parser.add_argument("--test", action="store_true", help="send a test message")
    parser.add_argument("--no-render", action="store_true", help="compare only, without rendering again")
    args = parser.parse_args(argv)

    # Apply the keys entered from Settings now, then again at each pass.
    apply_to_environ(generated)
    gotify = notify.Gotify.from_environment()
    if args.test:
        if gotify is None:
            print(f"{notify.URL_VARIABLE} and {notify.TOKEN_VARIABLE} are not set (.env.web).")
            return 2
        t = translator_for(default_languages().reference)
        try:
            gotify.send(notify.Message("AIStack", t("notify.test"), notify.NORMAL), click=_console_url())
        except OSError as error:
            print(f"Gotify did not take the message: {error}")
            return 1
        print("Test message sent.")
        return 0

    if not args.every:
        return one_pass(generated, gotify, args.dry_run, render=not args.no_render)
    while True:
        apply_to_environ(generated)
        one_pass(generated, notify.Gotify.from_environment(), args.dry_run, render=not args.no_render)
        time.sleep(args.every)


if __name__ == "__main__":
    sys.exit(main())
