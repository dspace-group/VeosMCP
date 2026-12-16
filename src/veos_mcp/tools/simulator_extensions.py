"""MCP tools for system/osa file build."""

from mcp.types import CallToolResult, TextContent, ToolAnnotations

from veos_mcp.runtime import (
    CLI_RESULT_DESCRIPTION,
    create_command_result_response_error,
    create_command_result_response_success,
    get_cli,
    mcp,
)


@mcp.tool(
    name="veos_import_extension",
    title="Import VEOS extension",
    description=(
        "Imports a VEOS extension (VEOS CoSim, Qemu) from a JSON file into an existing OSA file in place. For standard HSIL JSON, use "
        "veos_import_hsil_config. Get the JSON schema via veos_get_cosim_docs or veos_get_qemu_docs first. A repeated call imports the "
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
        return create_command_result_response_error(command_result, "Failed to apply the VEOS simulation configuration.")
    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_get_cosim_docs",
    title="Get VEOS CoSim documentation",
    description="Returns VEOS CoSimulation interface documentation. DsVeosCoSim instances are imported from JSON as part of a veos_import_extension. "
    "This tool returns the JSON schema files and the link to the GitHub documentation as a short text. No preconditions.",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_cosim_docs() -> CallToolResult:
    cli = get_cli()

    base_schema_path = f"{cli.get_installation().schema_path / 'simulator-extension.base.schema.json'}"
    cosim_schema_path = f"{cli.get_installation().schema_path / 'DsVeosCoSim.schema.json'}"

    response = TextContent(
        text=f"{cosim_schema_path}; {base_schema_path}; veos-cosim-client github doc: https://github.com/dspace-group/veos-cosim-client"
    )

    return CallToolResult(is_error=False, content=[response])


@mcp.tool(
    name="veos_get_qemu_docs",
    title="Get VEOS Qemu extension documentation",
    description="Returns VEOS Qemu extension documentation. DsVeosQemu instances are imported from JSON as part of a veos_import_extension. "
    "This tool returns the JSON schema files as a short text. No preconditions.",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_qemu_docs() -> CallToolResult:
    cli = get_cli()

    base_schema_path = f"{cli.get_installation().schema_path / 'simulator-extension.base.schema.json'}"
    cosim_schema_path = f"{cli.get_installation().schema_path / 'DsVeosCoSim.schema.json'}"

    response = TextContent(
        text=f"{cosim_schema_path}; {base_schema_path}; veos-cosim-client github doc: https://github.com/dspace-group/veos-cosim-client"
    )

    return CallToolResult(is_error=False, content=[response])


@mcp.tool(
    name="veos_get_hsil_docs",
    title="Get VEOS HSIL CoSim documentation",
    description=(
        "Returns the installed HSIL configuration schema path and concise guidance on the standard JSON structure as a short text, "
        "for use with veos_import_hsil_config. No preconditions."
    ),
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_hsil_docs() -> CallToolResult:
    cli = get_cli()

    hsil_schema_path = f"{cli.get_installation().schema_path / 'hsil-simulation-configuration.schema.json'}"

    # Other links might be needed: https://github.com/dspace-group/hsil-lib
    response = TextContent(
        text=(
            f"HSIL configuration schema: {hsil_schema_path} "
            "Standard HSIL JSON guidance: "
            "- Include `$hsil-simulation-configuration-version` and `communication`. "
            "- Omit the top-level `Type` property. "
            "- Include one `qos` block per topic, not per signal or bus entry. "
            "- Bus `customKey` is optional; when used, it can reflect the bus type (e.g. `CAN`, `ETH`). Signals do not use `customKey`. "
            '- For signal topics, default QoS to `{"priority": "normal", "reliability": "fast", "queueLength": 1}`. '
            '- For bus topics, default QoS to `{"priority": "normal", "reliability": "fast", "queueLength": 10}`. '
            "- Get `accessPoint` values from the model (see veos_get_full_simulation_system_data_model): use a signal's `ElementPath` or a bus's `ShortElementPath`. "
            "- Put model outputs in `published` groups and model inputs in `subscribed` groups."
        )
    )

    return CallToolResult(is_error=False, content=[response])


@mcp.tool(
    name="veos_import_hsil_config",
    title="Import an HSIL configuration",
    description=(
        "Imports an HSIL configuration JSON file into an existing OSA file. Get the schema via veos_get_hsil_docs first. "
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
