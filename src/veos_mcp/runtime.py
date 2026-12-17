"""Shared FastMCP runtime state and response helpers for the VEOS MCP server."""

import os
import sys
import tempfile
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from threading import Event
from typing import IO

import anyio
from anyio import to_thread
from mcp.server import MCPServer
from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
from mcp.types import CallToolResult, TextContent

from veos_mcp.models.cli_command_result import CliCommandResult
from veos_mcp.models.errors import ErrorType, VeosError
from veos_mcp.veos_cli import VeosCli
from veos_mcp.veos_path_resolver import (
    get_installation_for_bin_path,
    get_installation_for_version,
    get_linux_installations,
    get_windows_installations,
)

# Reject unknown tool arguments. Must be set before any tool is registered.
ArgModelBase.model_config["extra"] = "forbid"

CLI_RESULT_DESCRIPTION = (
    "Structured content includes a CommandResultCode value for the execution of the underlying VEOS process: ok, "
    "process_failed, process_start_failed, or process_timed_out. It also includes its exit code, Stdout, and Stderr."
)
CLI_FAILURE_DESCRIPTION = (
    "If the underlying VEOS process fails, structured content includes its CommandResultCode (process_failed, "
    "process_start_failed, or process_timed_out), exit code, Stdout, and Stderr."
)
PERMANENT_ERROR_DESCRIPTION = "Other failures return structured content with Type PermanentError and a Message."

mcp = MCPServer(
    name="VEOS MCP Server",
    version=version("veos-mcp"),
    instructions="Tools for controlling the dSPACE VEOS simulator.",
    log_level="DEBUG",
)

_veos_cli: VeosCli | None = None


def configure_cli(*, veos_version: str | None, veos_bin_path: str | None) -> None:
    """Configure the server with the VEOS CLI installation directory."""

    veos_installations = get_windows_installations() if sys.platform.startswith("win32") else get_linux_installations()

    if veos_bin_path is not None:
        installation = get_installation_for_bin_path(veos_installations, veos_bin_path)
    else:
        # veos_version can be None as well, will pick newest VEOS installation
        installation = get_installation_for_version(veos_installations, veos_version)

    global _veos_cli
    _veos_cli = VeosCli(installation=installation)


def create_server_temp_file(prefix: str, suffix: str) -> tuple[Path, IO[bytes]]:
    """Create a unique temp file in the server's temp directory and return its path and open binary stream."""
    temp_directory = Path(tempfile.gettempdir()) / "veos_mcp"
    temp_directory.mkdir(parents=True, exist_ok=True)
    file_descriptor, temp_name = tempfile.mkstemp(dir=temp_directory, prefix=prefix, suffix=suffix)
    temp_path = Path(temp_name)
    try:
        temp_file = os.fdopen(file_descriptor, "wb")
    except BaseException:
        os.close(file_descriptor)
        temp_path.unlink(missing_ok=True)
        raise
    return temp_path.resolve(), temp_file


def get_cli() -> VeosCli:
    """Return the configured VEOS CLI facade."""
    if _veos_cli is None:
        raise RuntimeError("VEOS CLI is not configured.")
    return _veos_cli


async def run_cancellable_command(
    command: Callable[..., CliCommandResult],
    *arguments: str,
) -> CliCommandResult:
    """Run a blocking VEOS CLI command in a worker thread and cancel its subprocess on task cancellation."""
    cancel_event = Event()
    started = False
    finished = Event()

    def _run() -> CliCommandResult:
        nonlocal started
        started = True
        try:
            return command(*arguments, cancel_event=cancel_event)
        finally:
            finished.set()

    try:
        return await to_thread.run_sync(_run, abandon_on_cancel=True)
    except anyio.get_cancelled_exc_class():
        cancel_event.set()
        if started:
            with anyio.CancelScope(shield=True):
                await to_thread.run_sync(finished.wait, 5.0)
        raise


def _create_error(
    message: str,
    error_type: ErrorType = ErrorType.PERMANENT_ERROR,
) -> VeosError:
    """Create a typed MCP-facing error payload."""
    return VeosError(Type=error_type, Message=message)


def create_error_response(message: str) -> CallToolResult:
    """Create a typed MCP-facing error result."""
    error = _create_error(message)
    return CallToolResult(
        is_error=True,
        content=[TextContent(type="text", text=error.model_dump_json(by_alias=True))],
        structured_content=error.model_dump(by_alias=True, mode="json"),
    )


def create_command_result_response_error(
    command_result: CliCommandResult,
    error_message: str,
) -> CallToolResult:
    """Convert a VEOS CLI command result into an MCP tool result."""
    error = _create_error(error_message)
    return CallToolResult(
        is_error=not command_result.success,
        content=[TextContent(type="text", text=error.model_dump_json(by_alias=True))],
        structured_content=command_result.to_structured_content(),
    )


def create_command_result_response_success(
    command_result: CliCommandResult,
) -> CallToolResult:
    """Convert a VEOS CLI command result into an MCP tool result."""
    return CallToolResult(
        is_error=not command_result.success,
        content=[TextContent(type="text", text="Tool Call succeeded.")],
        structured_content=command_result.to_structured_content(),
    )
