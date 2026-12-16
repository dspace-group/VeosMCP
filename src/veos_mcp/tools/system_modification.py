"""MCP tools for editing VEOS model signal connections."""

from mcp.types import CallToolResult, TextContent, ToolAnnotations

from veos_mcp.runtime import (
    CLI_RESULT_DESCRIPTION,
    create_command_result_response_error,
    create_command_result_response_success,
    get_cli,
    mcp,
)


@mcp.tool(
    name="veos_get_data_model_schema",
    title="Get general schema file describing the structure of VEOS osa data model and how the JSON modifications work.",
    description=(
        "Returns the schema file path as a short text. No preconditions; this tool does not fail. veos_get_full_simulation_system_data_model returns a JSON confirming "
        "/definitions/ExecutableApplication and veos_modify_system expects a JSON confirming definitions/ModifyVerbJsonInput "
        "Each array for the modify JSON can use one of these general command shapes: "
        "-set- changes an existing element; -add- adds communication packages or bus clusters; "
        "-remove- removes VPUs, elements or signal connections; -connect- creates connections and can enable automatic "
        "connection; -import- imports an OSA and can optionally select VPUs. See the schema for the exact properties "
        "and supported command forms."
    ),
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_data_model_schema() -> CallToolResult:
    cli = get_cli()

    context = TextContent(text="")
    path = TextContent(text=f"{cli.get_installation().schema_path / 'veos-model.schema.json'}")

    return CallToolResult(is_error=False, content=[context, path])


@mcp.tool(
    name="veos_modify_system",
    title="Modify the VEOS simulation system via a JSON file.",
    description=(
        "Applies the modifications from a JSON file to an existing VEOS osa file in place. Get the schema via veos_get_data_model_schema "
        "first. A repeated call applies all modifications again to the already modified osa file. " + CLI_RESULT_DESCRIPTION
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=False,
        open_world_hint=False,
    ),
)
def veos_modify_system(osa_path: str, modification_json_path: str) -> CallToolResult:
    command_result = get_cli().run_model("modify", osa_path, "-c", modification_json_path)
    if not command_result.success:
        return create_command_result_response_error(command_result, f"Failed to perform system modification for {osa_path}.")

    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_add_signal_connections",
    title="Connect signals given a JSON file",
    description=(
        "Adds signal connections that are specified in a list within the JSON file to the given VEOS osa file. "
        "Preconditions: both files exist and the referenced signals exist in the osa file (see veos_get_all_signals_and_ports). "
        "Example JSON that adds two connections, the signal references are the signal paths:\n"
        "{\n"
        '    "CommunicationPackages": [\n'
        "        {\n"
        '            "PackageType": "StandardCommunicationPackage",\n'
        '            "SignalConnections": [\n'
        "                {\n"
        '                    "InSignalReference": "/Consumer/ProducerData/Sc1_ProducerData",\n'
        '                    "OutSignalReference": "/Producer/ProducerData/Sa1_ProducerData"\n'
        "                },\n"
        "                {\n"
        '                    "InSignalReference": "/Consumer/ProducerData/Sc2_ProducerData",\n'
        '                    "OutSignalReference": "/Producer/ProducerData/Sa2_ProducerData"\n'
        "                }\n"
        "            ]\n"
        "        }\n"
        "    ]\n"
        "}\n"
        "If successful, this tool returns a success message. If the tool fails (e.g. due to invalid JSON file or "
        "invalid signal references), the tool returns an error message with details about the failure. Structured "
        "content includes a CommandResultCode value for the execution of the underlying VEOS process: ok, process_failed, "
        "process_start_failed, or process_timed_out. It also includes its exit code, Stdout, and Stderr. Together "
        "with veos_remove_signal_connections a round-trip of signal connections can be performed, e.g. to temporarily "
        "disconnect signals for testing purposes."
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_add_signal_connections(osa_path: str, json_path: str) -> CallToolResult:
    """Add signal connections from a JSON file to an OSA model."""
    command_result = get_cli().run_model("connect", osa_path, "-c", json_path)
    if not command_result.success:
        return create_command_result_response_error(
            command_result, f"Failed to add signal connections from JSON file {json_path} on the VEOS model."
        )

    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_remove_signal_connections",
    title="Disconnect signals given in a JSON file",
    description=(
        "Removes signal connections that are specified in a list within the JSON file from the given VEOS osa file. "
        "Preconditions: both files exist and the referenced signals exist in the osa file (see veos_get_all_signals_and_ports). "
        "Example JSON that removes two connections, the signal references are the signal paths:\n"
        "{\n"
        '    "SignalConnections": [\n'
        "        {\n"
        '            "InSignalReference": "/Consumer/ProducerData/Sc1_ProducerData",\n'
        '            "OutSignalReference": "/Producer/ProducerData/Sa1_ProducerData"\n'
        "        },\n"
        "        {\n"
        '            "InSignalReference": "/Consumer/ProducerData/Sc2_ProducerData",\n'
        '            "OutSignalReference": "/Producer/ProducerData/Sa2_ProducerData"\n'
        "        }\n"
        "    ]\n"
        "}\n"
        "If successful, this tool returns a success message. If the tool fails (e.g. due to invalid JSON file or "
        "invalid signal references), the tool returns an error message with details about the failure. Structured "
        "content includes a CommandResultCode value for the execution of the underlying VEOS process: ok, process_failed, "
        "process_start_failed, or process_timed_out. It also includes its exit code, Stdout, and Stderr. Together "
        "with veos_add_signal_connections a round-trip of signal connections can be performed, e.g. to temporarily "
        "disconnect signals for testing purposes."
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_remove_signal_connections(osa_path: str, json_path: str) -> CallToolResult:
    """Remove signal connections from a JSON file from an OSA model."""
    command_result = get_cli().run_model("remove", osa_path, "-c", json_path)
    if not command_result.success:
        return create_command_result_response_error(
            command_result, f"Failed to remove signal connections from JSON file {json_path} on the VEOS model."
        )

    return create_command_result_response_success(command_result)
