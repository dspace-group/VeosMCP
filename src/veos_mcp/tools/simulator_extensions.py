"""MCP tools for importing VEOS simulator extensions and HSIL configurations."""

from mcp.types import CallToolResult, ToolAnnotations

from veos_mcp.runtime import (
    CLI_RESULT_DESCRIPTION,
    create_command_result_response_error,
    create_command_result_response_success,
    get_cli,
    mcp,
)


@mcp.tool(
    name="veos_import_extension",
    title="Import Simulator Extension",
    description=(
        "Imports a VEOS extension (VEOS CoSim, Qemu) from a JSON file into an existing OSA file in place. For standard HSIL JSON, use "
        'veos_import_hsil_config. Get the JSON schema via veos_get_docs(topic="cosim") or veos_get_docs(topic="qemu") first. A repeated call imports the '
        "extension again and may replace the same-named extension. " + CLI_RESULT_DESCRIPTION
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=False,
        open_world_hint=False,
    ),
)
def veos_import_extension(osa_path: str, json_path: str) -> CallToolResult:
    cli = get_cli()

    command_result = cli.run_model("import", osa_path, "-p", json_path)
    if not command_result.success:
        return create_command_result_response_error(command_result, "Failed to import simulator extension.")
    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_import_hsil_config",
    title="Import HSIL Configuration",
    description=(
        'Imports an HSIL configuration JSON file into an existing OSA file. Get the schema via veos_get_docs(topic="hsil") first. '
        "Modifies the OSA in place and may replace an existing same-named extension; copy the OSA first if it must be preserved. "
        "Does not verify connections or load or start a simulation. " + CLI_RESULT_DESCRIPTION
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=False,
        open_world_hint=False,
    ),
)
def veos_import_hsil_config(osa_path: str, hsil_json_path: str) -> CallToolResult:
    """Import standard HSIL JSON using the VEOS specialized importer."""
    command_result = get_cli().run_model("import", osa_path, "--path", hsil_json_path)
    if not command_result.success:
        return create_command_result_response_error(command_result, f"Failed to import HSIL configuration into '{osa_path}'.")

    return create_command_result_response_success(command_result)
