"""Tests for VEOS system build tool and subprocess cancellation."""

import ctypes
import os
import sys
import time
from pathlib import Path
from threading import Event
from typing import cast

import anyio
import pytest
from mcp.server.mcpserver import Context

from tests.tool_test_helpers import assert_command_result_structured_content
from veos_mcp import runtime, veos_cli
from veos_mcp.models.cli_command_result import CliCommandResult, CommandResultCode
from veos_mcp.tools.system_build import veos_build_system
from veos_mcp.veos_cli import VeosCli
from veos_mcp.veos_installation import VeosInstallation


class _DummyContext:
    def __init__(self) -> None:
        self.progress_calls: list[tuple[float, str | None]] = []

    async def report_progress(self, progress: float, total: float | None = None, message: str | None = None) -> None:
        self.progress_calls.append((progress, message))


def _is_process_alive(pid: int) -> bool:
    if sys.platform.startswith("win32"):
        process_query_limited_information = 0x1000
        still_active = 259
        handle = ctypes.windll.kernel32.OpenProcess(process_query_limited_information, False, pid)
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            if not ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return exit_code.value == still_active
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_veos_build_system_cancellation_terminates_process_tree_and_releases_gate(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Cancelling veos_build_system kills the spawned process and its child process and releases _COMMAND_GATE."""
    pid_file = tmp_path / "pids.txt"
    fake_veos_script = tmp_path / "fake_veos.py"
    fake_veos_script.write_text(
        "\n".join(
            [
                "import os, subprocess, sys, time",
                "from pathlib import Path",
                f"pid_file = Path({str(pid_file)!r})",
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])",
                "pid_file.write_text(f'{os.getpid()}\\n{child.pid}\\n', encoding='utf-8')",
                "time.sleep(60)",
            ]
        ),
        encoding="utf-8",
    )

    class _FakeProcessCli:
        def run_build(self, *arguments: str, cancel_event: Event | None = None) -> CliCommandResult:
            cli = VeosCli(installation=VeosInstallation(year=2026, release="B", bin_path=tmp_path, source_name="test"))
            return cli._run_locked(
                Path(sys.executable),
                (str(fake_veos_script), *arguments),
                command_timeout_seconds=60.0,
                cancel_event=cancel_event,
            )

    monkeypatch.setattr(runtime, "_veos_cli", _FakeProcessCli())
    ctx = _DummyContext()

    async def _run_and_cancel() -> None:
        with anyio.CancelScope() as scope:

            async def _cancel_once_started() -> None:
                deadline = time.monotonic() + 10.0
                while not pid_file.exists() or len(pid_file.read_text(encoding="utf-8").splitlines()) < 2:
                    assert time.monotonic() < deadline, "Timed out waiting for fake veos process tree to start."
                    await anyio.sleep(0.05)
                scope.cancel()

            async with anyio.create_task_group() as tg:
                tg.start_soon(_cancel_once_started)
                await veos_build_system(
                    target_osa_path=str(tmp_path / "out.osa"),
                    models=["model.fmu"],
                    ctx=cast(Context, ctx),
                )

        assert scope.cancelled_caught

    started_at = time.monotonic()
    anyio.run(_run_and_cancel)
    elapsed = time.monotonic() - started_at

    assert elapsed < 10.0, f"Cancellation took too long ({elapsed:.2f}s)."

    parent_pid, child_pid = (int(line) for line in pid_file.read_text(encoding="utf-8").splitlines()[:2])
    assert not _is_process_alive(parent_pid), f"Parent process {parent_pid} should have been terminated."
    assert not _is_process_alive(child_pid), f"Child process {child_pid} (simulated veos-build) should have been terminated."

    assert veos_cli._COMMAND_GATE.acquire(blocking=False), "_COMMAND_GATE should be released after cancellation."
    veos_cli._COMMAND_GATE.release()


def test_veos_build_system_cancellation_while_waiting_for_command_gate(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Cancelling veos_build_system while waiting for _COMMAND_GATE exits promptly without starting a process."""
    start_called = False

    def _fail_if_started(*args: object, **kwargs: object) -> object:
        nonlocal start_called
        start_called = True
        raise AssertionError("Process should not have been started while gate was held and task cancelled.")

    monkeypatch.setattr(veos_cli, "_start_process", _fail_if_started)
    cli = VeosCli(installation=VeosInstallation(year=2026, release="B", bin_path=tmp_path, source_name="test"))
    monkeypatch.setattr(runtime, "_veos_cli", cli)
    ctx = _DummyContext()

    async def _run_and_cancel() -> None:
        with anyio.CancelScope() as scope:

            async def _cancel_soon() -> None:
                await anyio.sleep(0.1)
                scope.cancel()

            async with anyio.create_task_group() as tg:
                tg.start_soon(_cancel_soon)
                await veos_build_system(
                    target_osa_path=str(tmp_path / "out.osa"),
                    models=["model.fmu"],
                    ctx=cast(Context, ctx),
                )

        assert scope.cancelled_caught

    assert veos_cli._COMMAND_GATE.acquire(blocking=False)
    try:
        started_at = time.monotonic()
        anyio.run(_run_and_cancel)
        elapsed = time.monotonic() - started_at
    finally:
        veos_cli._COMMAND_GATE.release()

    assert elapsed < 5.0
    assert not start_called


def test_veos_build_system_succeeds_and_returns_structured_content(monkeypatch: pytest.MonkeyPatch) -> None:
    """Normal build execution passes arguments and returns structured content."""
    recorded_calls: list[tuple[str, ...]] = []

    class _SuccessBuildCli:
        def run_build(self, *arguments: str, cancel_event: Event | None = None) -> CliCommandResult:
            assert cancel_event is not None
            recorded_calls.append(arguments)
            return CliCommandResult(
                success=True,
                exit_code=0,
                code=CommandResultCode.OK,
                stdout="build ok",
                stderr="",
            )

    monkeypatch.setattr(runtime, "_veos_cli", _SuccessBuildCli())
    ctx = _DummyContext()

    result = anyio.run(
        lambda: veos_build_system(
            target_osa_path="out.osa",
            models=["a.fmu", "b.fmu"],
            ctx=cast(Context, ctx),
            config_identifier="cfg",
            log_file="build.log",
            build_directory="build_dir",
        )
    )

    assert result.is_error is False
    assert recorded_calls == [
        (
            "multi",
            "a.fmu",
            "b.fmu",
            "--output-file",
            "out.osa",
            "--config-name",
            "cfg",
            "--log-file-path",
            "build.log",
            "--build-directory",
            "build_dir",
        )
    ]
    assert result.structured_content is not None
    assert_command_result_structured_content("veos_build_system", result.structured_content)
