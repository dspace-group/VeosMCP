"""VEOS CLI subprocess execution helpers."""

import subprocess
import time
from collections.abc import Iterable
from pathlib import Path
from threading import Event, Lock

from veos_mcp.models.cli_command_result import CliCommandResult, CommandResultCode
from veos_mcp.veos_installation import VeosInstallation

DEFAULT_COMMAND_TIMEOUT_SECONDS = 40.0
BUILD_COMMAND_TIMEOUT_SECONDS = 3600.0
CANCEL_POLL_INTERVAL_SECONDS = 0.5
_COMMAND_GATE = Lock()


def run_process_command(
    executable_path: str | Path,
    arguments: Iterable[str],
    *,
    command_timeout_seconds: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
    cancel_event: Event | None = None,
) -> CliCommandResult:
    """Run a VEOS subprocess and normalize its exit state and output. Setting cancel_event kills the process."""
    resolved_executable = Path(executable_path)
    command_name = resolved_executable.name or str(executable_path)

    try:
        process = _start_process(resolved_executable, arguments)
    except OSError as exception:
        return CliCommandResult(
            success=False,
            exit_code=None,
            code=CommandResultCode.PROCESS_START_FAILED,
            stdout="",
            stdout_bytes=b"",
            stderr=str(exception),
        )

    with process:
        return _collect_process_result(
            process,
            command_name,
            command_timeout_seconds,
            cancel_event,
        )


def _start_process(
    resolved_executable: Path,
    arguments: Iterable[str],
) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [str(resolved_executable), *arguments],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _collect_process_result(
    process: subprocess.Popen[bytes],
    command_name: str,
    command_timeout_seconds: float,
    cancel_event: Event | None,
) -> CliCommandResult:
    deadline = time.monotonic() + command_timeout_seconds
    while True:
        remaining = max(deadline - time.monotonic(), 0.0)
        try:
            stdout_bytes, stderr_bytes = process.communicate(
                timeout=remaining if cancel_event is None else min(remaining, CANCEL_POLL_INTERVAL_SECONDS)
            )
        except subprocess.TimeoutExpired:
            if cancel_event is not None and cancel_event.is_set():
                return _cancelled_result(process, command_name)
            if time.monotonic() >= deadline:
                return _timeout_result(process, command_name, command_timeout_seconds)
            continue
        return _completed_result(process.returncode, stdout_bytes, stderr_bytes)


def _cancelled_result(process: subprocess.Popen[bytes], command_name: str) -> CliCommandResult:
    cleanup_error = _kill_process(process, command_name)
    return CliCommandResult(
        success=False,
        exit_code=None,
        code=CommandResultCode.PROCESS_CANCELLED,
        stdout="",
        stdout_bytes=b"",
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
        stdout_bytes=b"",
        stderr=(f"The VEOS command {command_name} timed out after {command_timeout_seconds:0.0f} seconds.{cleanup_error}"),
    )


def _kill_process(process: subprocess.Popen[bytes], command_name: str) -> str:
    try:
        _kill_and_wait(process)
    except OSError as exception:
        return f" Failed to terminate timed-out process {command_name}: {exception}"
    return ""


def _kill_and_wait(process: subprocess.Popen[bytes]) -> None:
    process.kill()
    process.communicate()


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
            stdout_bytes=stdout_bytes,
            stderr=stderr,
        )

    return CliCommandResult(
        success=False,
        exit_code=exit_code,
        code=CommandResultCode.PROCESS_FAILED,
        stdout=stdout,
        stdout_bytes=stdout_bytes,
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

    def run_sim(self, *arguments: str) -> CliCommandResult:
        """Run the VEOS simulator CLI with serialized access."""
        return self._run_locked(self._installation.veos_path, ("sim", *arguments))

    def run_model(self, *arguments: str) -> CliCommandResult:
        """Run the VEOS model CLI with serialized access."""
        return self._run_locked(self._installation.veos_path, ("model", *arguments))

    def run_build(self, *arguments: str, cancel_event: Event | None = None) -> CliCommandResult:
        """Run the VEOS build CLI with serialized access."""
        return self._run_locked(
            self._installation.veos_path,
            ("build", *arguments),
            command_timeout_seconds=BUILD_COMMAND_TIMEOUT_SECONDS,
            cancel_event=cancel_event,
        )

    def run_target(self, *arguments: str) -> CliCommandResult:
        """Run the VEOS target CLI with serialized access."""
        return self._run_locked(self._installation.veos_path, ("target", *arguments))

    def get_installation(self) -> VeosInstallation:
        return self._installation

    def _run_locked(
        self,
        executable_path: Path,
        arguments: tuple[str, ...],
        command_timeout_seconds: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
        cancel_event: Event | None = None,
    ) -> CliCommandResult:
        with _COMMAND_GATE:
            return run_process_command(
                executable_path,
                arguments,
                command_timeout_seconds=command_timeout_seconds,
                cancel_event=cancel_event,
            )
