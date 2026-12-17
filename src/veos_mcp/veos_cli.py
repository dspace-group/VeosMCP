"""VEOS CLI subprocess execution helpers."""

import subprocess
from collections.abc import Iterable
from pathlib import Path
from threading import Lock
from typing import IO

from veos_mcp.models.cli_command_result import CliCommandResult, CommandResultCode
from veos_mcp.veos_installation import VeosInstallation

DEFAULT_COMMAND_TIMEOUT_SECONDS = 40.0
BUILD_COMMAND_TIMEOUT_SECONDS = 3600.0
_COMMAND_GATE = Lock()


def run_process_command(
    executable_path: str | Path,
    arguments: Iterable[str],
    *,
    command_timeout_seconds: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
    stdout_file: IO[bytes] | None = None,
) -> CliCommandResult:
    """Run a VEOS subprocess and normalize its exit state and output."""
    resolved_executable = Path(executable_path)
    command_name = resolved_executable.name or str(executable_path)

    try:
        process = _start_process(resolved_executable, arguments, stdout_file=stdout_file)
    except OSError as exception:
        return CliCommandResult(
            success=False,
            exit_code=None,
            code=CommandResultCode.PROCESS_START_FAILED,
            stdout="",
            stderr=str(exception),
        )

    with process:
        return _collect_process_result(
            process,
            command_name,
            command_timeout_seconds,
        )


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
    )


def _collect_process_result(
    process: subprocess.Popen[bytes],
    command_name: str,
    command_timeout_seconds: float,
) -> CliCommandResult:
    try:
        stdout_bytes, stderr_bytes = process.communicate(timeout=command_timeout_seconds)
    except subprocess.TimeoutExpired:
        return _timeout_result(process, command_name, command_timeout_seconds)
    return _completed_result(process.returncode, stdout_bytes or b"", stderr_bytes or b"")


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

    def run_sim(self, *arguments: str, stdout_file: IO[bytes] | None = None) -> CliCommandResult:
        """Run the VEOS simulator CLI with serialized access."""
        return self._run_locked(self._installation.veos_path, ("sim", *arguments), stdout_file=stdout_file)

    def run_model(self, *arguments: str, stdout_file: IO[bytes] | None = None) -> CliCommandResult:
        """Run the VEOS model CLI with serialized access."""
        return self._run_locked(self._installation.veos_path, ("model", *arguments), stdout_file=stdout_file)

    def run_build(self, *arguments: str) -> CliCommandResult:
        """Run the VEOS build CLI with serialized access."""
        return self._run_locked(self._installation.veos_path, ("build", *arguments), command_timeout_seconds=BUILD_COMMAND_TIMEOUT_SECONDS)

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
        stdout_file: IO[bytes] | None = None,
    ) -> CliCommandResult:
        with _COMMAND_GATE:
            return run_process_command(
                executable_path,
                arguments,
                command_timeout_seconds=command_timeout_seconds,
                stdout_file=stdout_file,
            )
