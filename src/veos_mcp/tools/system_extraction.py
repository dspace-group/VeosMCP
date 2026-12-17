"""MCP tools and helpers for VEOS model signal inspection."""

from pathlib import Path

from mcp.types import CallToolResult, TextContent, ToolAnnotations

from veos_mcp.parsers import model_parser as model_inspection_service
from veos_mcp.runtime import (
    CLI_FAILURE_DESCRIPTION,
    PERMANENT_ERROR_DESCRIPTION,
    create_command_result_response_error,
    create_error_response,
    create_server_temp_file,
    get_cli,
    mcp,
)


@mcp.tool(
    name="veos_get_full_simulation_system_data_model",
    title="Export the full VEOS simulation system data model to a JSON file",
    description=(
        "Exports the complete data model of the given VEOS osa simulation system (VPUs, ports, signals, "
        "bus clusters, signals/bus connections, etc.) as a pretty-printed JSON file. You can get the schema with "
        'veos_get_docs(topic="data_model"). The data model can be very large, '
        "so it is written to a new unique file in the VEOS MCP server's temp directory instead of being returned. "
        "Read or search the file in parts afterwards. Precondition: osa_path points to an existing osa file. "
        "On success, structured content contains the JsonFilePath of the "
        "written file and its SizeBytes. " + CLI_FAILURE_DESCRIPTION + " " + PERMANENT_ERROR_DESCRIPTION
    ),
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_full_simulation_system_data_model(osa_path: str) -> CallToolResult:
    """Write the full VEOS model data of an OSA file as JSON to a server temp file and return its path."""
    try:
        json_file_path, temp_file = create_server_temp_file(prefix=f"{Path(osa_path).stem or 'model'}_data_model_", suffix=".json")
    except OSError as exception:
        return create_error_response(f"Failed to create the data model file in the server temp directory: {exception}")

    try:
        with temp_file:
            command_result = get_cli().run_model("get", osa_path, stdout_file=temp_file)
    except BaseException:
        json_file_path.unlink(missing_ok=True)
        raise

    if not command_result.success:
        json_file_path.unlink(missing_ok=True)
        return create_command_result_response_error(command_result, "Failed to get the data model from the VEOS model.")

    size_bytes = json_file_path.stat().st_size
    return CallToolResult(
        is_error=False,
        content=[TextContent(type="text", text=f"Wrote the VEOS data model ({size_bytes} bytes) to '{json_file_path}'.")],
        structured_content={
            "Success": True,
            "JsonFilePath": str(json_file_path),
            "SizeBytes": size_bytes,
        },
    )


@mcp.tool(
    name="veos_get_all_signals_and_ports",
    title="Get a list of signals/ports from the VEOS osa simulation system",
    description=(
        "Gets the list of available signals/ports from the given osa file and existing connections between them."
        "This is a short-cut tool instead of needing to parse the full data-model via veos_get_full_simulation_system_data_model."
        "Signals and ports are often used interchangeably in the context of the VEOS simulation system. "
        "Signals are either output or input ports, and each port has a specific data type. An output port/signal "
        "represents a signal that is produced by a component in the simulation and can be connected to multiple input "
        "ports/signals of other components. Signal paths are structured hierarchically. Interpret the first path "
        "element as the VPU/model/ECU and the last path element as the signal name. Precondition: osa_path points to an "
        "existing osa file. On success, it returns the list of signals/ports and their connections in a structured format. "
        + CLI_FAILURE_DESCRIPTION
        + " "
        + PERMANENT_ERROR_DESCRIPTION
    ),
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_all_signals_and_ports(osa_path: str) -> CallToolResult:
    """Return the available signals, ports, and connections for an OSA model."""
    command_result = get_cli().run_model("get", osa_path)
    if not command_result.success:
        return create_command_result_response_error(command_result, "Failed to get the list of signals from the VEOS model.")

    try:
        signal_summary = model_inspection_service.extract_signal_summary(command_result.stdout)
    except (KeyError, TypeError, ValueError) as exception:
        return create_error_response(f"Failed to parse the signal summary from the VEOS model output: {exception}")

    return CallToolResult(
        is_error=False,
        content=[],
        structured_content=signal_summary.model_dump(by_alias=True, mode="json"),
    )
