"""VEOS CLI subprocess execution helpers."""

import logging
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterable
from pathlib import Path
from threading import Event, Lock
from typing import IO

from veos_mcp.models.cli_command_result import CliCommandResult, CommandResultCode
from veos_mcp.veos_installation import VeosInstallation

DEFAULT_COMMAND_TIMEOUT_SECONDS = 40.0
BUILD_COMMAND_TIMEOUT_SECONDS = 3600.0
CANCEL_POLL_INTERVAL_SECONDS = 0.25
_COMMAND_GATE = Lock()
logger = logging.getLogger(__name__)


def run_process_command(
    executable_path: str | Path,
    arguments: Iterable[str],
    *,
    command_timeout_seconds: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
    stdout_file: IO[bytes] | None = None,
    cancel_event: Event | None = None,
) -> CliCommandResult:
    """Run a VEOS subprocess and normalize its exit state and output."""
    resolved_executable = Path(executable_path)
    command_name = resolved_executable.name or str(executable_path)
    argument_tuple = tuple(arguments)

    if cancel_event is not None and cancel_event.is_set():
        logger.info("Skipping VEOS command %s %s because it was already cancelled.", command_name, argument_tuple)
        return _cancelled_result(command_name)

    try:
        process = _start_process(resolved_executable, argument_tuple, stdout_file=stdout_file)
    except OSError as exception:
        logger.error("Failed to start VEOS command %s %s: %s", command_name, argument_tuple, exception)
        return CliCommandResult(
            success=False,
            exit_code=None,
            code=CommandResultCode.PROCESS_START_FAILED,
            stdout="",
            stderr=str(exception),
        )

    logger.info("Started VEOS command pid=%d: %s %s", process.pid, command_name, argument_tuple)
    with process:
        result = _collect_process_result(
            process,
            command_name,
            command_timeout_seconds,
            cancel_event=cancel_event,
        )
    logger.info(
        "Completed VEOS command pid=%d (%s): code=%s exit_code=%s",
        process.pid,
        command_name,
        result.code.value,
        result.exit_code,
    )
    return result


def _start_process(
    resolved_executable: Path,
    arguments: Iterable[str],
    *,
    stdout_file: IO[bytes] | None = None,
) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [str(resolved_executable), *arguments],
        stdin=subprocess.DEVNULL,
        stdout=stdout_file if stdout_file is not None else subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=not sys.platform.startswith("win32"),
    )


def _collect_process_result(
    process: subprocess.Popen[bytes],
    command_name: str,
    command_timeout_seconds: float,
    *,
    cancel_event: Event | None = None,
) -> CliCommandResult:
    if cancel_event is None:
        try:
            stdout_bytes, stderr_bytes = process.communicate(timeout=command_timeout_seconds)
        except subprocess.TimeoutExpired:
            return _timeout_result(process, command_name, command_timeout_seconds)
        return _completed_result(process.returncode, stdout_bytes or b"", stderr_bytes or b"")

    deadline = time.monotonic() + command_timeout_seconds
    while True:
        if cancel_event.is_set():
            logger.warning("Cancelling VEOS command pid=%d (%s)", process.pid, command_name)
            cleanup_error = _kill_process(process, command_name)
            return _cancelled_result(command_name, cleanup_error=cleanup_error)

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return _timeout_result(process, command_name, command_timeout_seconds)

        try:
            stdout_bytes, stderr_bytes = process.communicate(timeout=min(remaining, CANCEL_POLL_INTERVAL_SECONDS))
        except subprocess.TimeoutExpired:
            continue
        return _completed_result(process.returncode, stdout_bytes or b"", stderr_bytes or b"")


def _cancelled_result(command_name: str, *, cleanup_error: str = "") -> CliCommandResult:
    return CliCommandResult(
        success=False,
        exit_code=None,
        code=CommandResultCode.PROCESS_FAILED,
        stdout="",
        stderr=f"The VEOS command {command_name} was cancelled.{cleanup_error}",
    )


def _timeout_result(
    process: subprocess.Popen[bytes],
    command_name: str,
    command_timeout_seconds: float,
) -> CliCommandResult:
    cleanup_error = _kill_process(process, command_name)
    return CliCommandResult(
        success=False,
        exit_code=None,
        code=CommandResultCode.PROCESS_TIMED_OUT,
        stdout="",
        stderr=(f"The VEOS command {command_name} timed out after {command_timeout_seconds:0.0f} seconds.{cleanup_error}"),
    )


def _kill_process(process: subprocess.Popen[bytes], command_name: str) -> str:
    try:
        _kill_and_wait(process)
    except OSError as exception:
        return f" Failed to terminate process {command_name}: {exception}"
    return ""


def _kill_and_wait(process: subprocess.Popen[bytes]) -> None:
    if sys.platform.startswith("win32"):
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        except OSError:
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    if process.poll() is None:
        process.kill()
    try:
        process.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        process.wait(timeout=5)


def _completed_result(
    exit_code: int,
    stdout_bytes: bytes,
    stderr_bytes: bytes,
) -> CliCommandResult:
    stdout = stdout_bytes.decode("utf-8", errors="replace").strip()
    stderr = stderr_bytes.decode("utf-8", errors="replace").strip()

    if exit_code == 0:
        return CliCommandResult(
            success=True,
            exit_code=exit_code,
            code=CommandResultCode.OK,
            stdout=stdout,
            stderr=stderr,
        )

    return CliCommandResult(
        success=False,
        exit_code=exit_code,
        code=CommandResultCode.PROCESS_FAILED,
        stdout=stdout,
        stderr=stderr,
    )


class VeosCli:
    """Wrapper for serialized VEOS CLI access."""

    def __init__(
        self,
        *,
        installation: VeosInstallation,
    ) -> None:
        self._installation = installation

    def run_sim(
        self,
        *arguments: str,
        stdout_file: IO[bytes] | None = None,
        cancel_event: Event | None = None,
    ) -> CliCommandResult:
        """Run the VEOS simulator CLI with serialized access."""
        return self._run_locked(
            self._installation.veos_path,
            ("sim", *arguments),
            stdout_file=stdout_file,
            cancel_event=cancel_event,
        )

    def run_model(
        self,
        *arguments: str,
        stdout_file: IO[bytes] | None = None,
        cancel_event: Event | None = None,
    ) -> CliCommandResult:
        """Run the VEOS model CLI with serialized access."""
        return self._run_locked(
            self._installation.veos_path,
            ("model", *arguments),
            stdout_file=stdout_file,
            cancel_event=cancel_event,
        )

    def run_build(self, *arguments: str, cancel_event: Event | None = None) -> CliCommandResult:
        """Run the VEOS build CLI with serialized access."""
        return self._run_locked(
            self._installation.veos_path,
            ("build", *arguments),
            command_timeout_seconds=BUILD_COMMAND_TIMEOUT_SECONDS,
            cancel_event=cancel_event,
        )

    def run_target(self, *arguments: str, cancel_event: Event | None = None) -> CliCommandResult:
        """Run the VEOS target CLI with serialized access."""
        return self._run_locked(
            self._installation.veos_path,
            ("target", *arguments),
            cancel_event=cancel_event,
        )

    def get_installation(self) -> VeosInstallation:
        return self._installation

    def _run_locked(
        self,
        executable_path: Path,
        arguments: tuple[str, ...],
        command_timeout_seconds: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
        stdout_file: IO[bytes] | None = None,
        cancel_event: Event | None = None,
    ) -> CliCommandResult:
        logger.debug("Waiting for VEOS command gate for %s %s", executable_path.name, arguments)
        if cancel_event is None:
            _COMMAND_GATE.acquire()
        else:
            while not _COMMAND_GATE.acquire(timeout=CANCEL_POLL_INTERVAL_SECONDS):
                if cancel_event.is_set():
                    logger.info("Cancelled VEOS command while waiting for gate: %s %s", executable_path.name, arguments)
                    return _cancelled_result(executable_path.name)

        logger.debug("Acquired VEOS command gate for %s %s", executable_path.name, arguments)
        try:
            return run_process_command(
                executable_path,
                arguments,
                command_timeout_seconds=command_timeout_seconds,
                stdout_file=stdout_file,
                cancel_event=cancel_event,
            )
        finally:
            _COMMAND_GATE.release()
            logger.debug("Released VEOS command gate for %s %s", executable_path.name, arguments)
