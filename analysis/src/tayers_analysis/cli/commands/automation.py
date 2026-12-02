"""Otomatik güncelleme komutları (D-083).

* ``scheduler``: sürekli çalışır; vakti gelen işi yürütür (Docker'da ``scheduler`` servisi).
* ``jobs``: işlerin son durumu ve bir sonraki vakti.
* ``run-job``: bir işi vaktini beklemeden çalıştırır; ``--approve`` kalite kapısını bu kez atlar
  (bekletilen sonucu inceleyip yayımlamak için).
"""

from __future__ import annotations

import argparse
import signal
import time
from datetime import UTC, datetime
from types import FrameType

from tayers_analysis.automation.application.ports import OutcomeKind
from tayers_analysis.automation.application.scheduler import JobStatus, RunResult
from tayers_analysis.automation.domain.schedule import RunRecord, RunStatus
from tayers_analysis.cli.command import Command, CommandContext, ExitCode
from tayers_analysis.cli.commands.setup import report_schema

_STATUS_LABELS = {
    RunStatus.SUCCEEDED: "başarılı",
    RunStatus.FAILED: "hatalı",
    RunStatus.HELD: "bekletildi",
    RunStatus.RUNNING: "sürüyor",
}


class _Log:
    """Zaman damgalı satırlar (``docker compose logs scheduler``)."""

    def __init__(self, context: CommandContext) -> None:
        self._out = context.out

    def __call__(self, message: str) -> None:
        stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%SZ")
        self._out.write(f"[{stamp}] {message}\n")
        self._out.flush()


class _StopFlag:
    """SIGTERM/SIGINT gelince döngü o turdaki işi bitirip durur."""

    def __init__(self) -> None:
        self.requested = False

    def __call__(self, signum: int, frame: FrameType | None) -> None:
        self.requested = True


def _serve(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    log = _Log(context)
    scheduler = context.services.scheduler(progress=log)
    tick_s = context.services.config().automation.tick_s
    stop = _StopFlag()
    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        log(f"Zamanlayıcı başladı: {', '.join(scheduler.job_names)} (her {tick_s} sn kontrol)")
        scheduler.serve(tick_s, lambda: stop.requested, time.sleep)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    log("Zamanlayıcı durdu.")
    return ExitCode.OK


def _jobs(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    scheduler = context.services.scheduler(progress=lambda _: None)
    minimum = context.services.config().automation.min_free_disk_gb
    for usage in scheduler.disk_usage():
        warning = "  ⚠ iş başlatılmıyor" if usage.free_gb < minimum else ""
        context.out.write(f"{usage.describe()}{warning}\n")
    for status in scheduler.status():
        _write_status(context, status)
    return ExitCode.OK


def _write_status(context: CommandContext, status: JobStatus) -> None:
    write = context.out.write
    write(f"\n» {status.name}\n")
    running = status.records.running
    if running is not None and status.abandoned:
        write(
            f"  Şu an        : yarım kaldı ({_format(running.started_at)} başlamıştı; süreç "
            "durdu, sonraki turda kaldığı yerden sürer)\n"
        )
        running = None
    elif running is not None:
        write(f"  Şu an        : sürüyor ({_format(running.started_at)} başladı)\n")
    write(f"  Son başarılı : {_when(status.records.last_success)}\n")
    last = status.records.last_finished
    if last is not None and last != status.records.last_success:
        write(f"  Son çalışma  : {_when(last)} — {_STATUS_LABELS[last.status]}\n")
        if last.message:
            write(f"  Gerekçe      : {last.message}\n")
    due = status.next_due
    if running is None:
        write(f"  Sonraki vakit: {'hemen' if due is None else _format(due)}\n")


def _when(record: RunRecord | None) -> str:
    if record is None:
        return "hiç"
    return _format(record.finished_at or record.started_at)


def _format(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _configure_run(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("job", metavar="İŞ", help="Çalıştırılacak iş (ör. fire-update).")
    parser.add_argument(
        "--approve",
        action="store_true",
        help="Kalite kapısını bu kez atla (bekletilen sonucu inceledikten sonra yayımlamak için).",
    )


def _run(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    log = _Log(context)
    result = context.services.scheduler(progress=log).run(
        context.args.job, approve=context.args.approve
    )
    return _exit_code(result)


def _exit_code(result: RunResult) -> ExitCode:
    if result.error is not None or result.skipped:
        return ExitCode.ERROR
    if result.outcome is not None and result.outcome.kind is OutcomeKind.HELD:
        return ExitCode.HELD
    return ExitCode.OK


AUTOMATION_COMMANDS: tuple[Command, ...] = (
    Command(
        "scheduler",
        "Otomatik güncellemeyi başlatır: vakti gelen işleri sürekli çalıştırır.",
        _serve,
    ),
    Command("jobs", "Zamanlanmış işlerin son durumu ve sonraki vakti.", _jobs),
    Command("run-job", "Bir işi vaktini beklemeden çalıştırır.", _run, _configure_run),
)
