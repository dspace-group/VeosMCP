"""Tests for VEOS CLI subprocess execution."""

import sys
import time
from threading import Event, Timer

from veos_mcp.models.cli_command_result import CommandResultCode
from veos_mcp.veos_cli import run_process_command


def test_run_process_command_kills_process_when_cancelled() -> None:
    cancel_event = Event()
    Timer(0.2, cancel_event.set).start()

    start = time.monotonic()
    result = run_process_command(
        sys.executable,
        ["-c", "import time; time.sleep(30)"],
        command_timeout_seconds=60,
        cancel_event=cancel_event,
    )

    assert result.code == CommandResultCode.PROCESS_CANCELLED
    assert not result.success
    assert time.monotonic() - start < 10
