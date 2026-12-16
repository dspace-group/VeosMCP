"""MCP tools for system/osa file build."""

from functools import partial
from threading import Event

import anyio
from anyio import to_thread
from mcp.server.mcpserver import Context
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from veos_mcp.models.cli_command_result import CliCommandResult
from veos_mcp.runtime import (
    CLI_RESULT_DESCRIPTION,
    create_command_result_response_error,
    create_command_result_response_success,
    create_error_response,
    get_cli,
    mcp,
)


@mcp.tool(
    name="veos_get_build_import_config_schema",
    title="Get Build Import Config Schema",
    description="Returns guidance text and the path of the build/import config schema for configuring the build/import of container/model. "
    "The build yaml file has to be placed next to the container (fmu/sic/bsc/ssp). Requires VEOS 26-B or newer, otherwise returns an error.",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_build_import_config_schema() -> CallToolResult:
    cli = get_cli()

    if cli.get_installation().year < 2026 or (cli.get_installation().year == 2026 and cli.get_installation().release == "A"):
        return create_error_response(
            f"Schema support from release VEOS 26-B. For older releases use {cli.get_installation().bin_path / 'veos-build'} --help directly."
        )

    context = TextContent(
        text="The yaml file should be placed next to the container (fmu/sic/bsc/ssp) as a <container>.icfg.yaml file, <container>.icfg.yaml is also accepted. "
        "Naming convention: Controller.fmu Controller.fmu.icfg.yaml"
        "If and only if multiple config build files for same containter are needed, specify a config_identifier for the veos_build_system tool call by following this naming:"
        " <container>.<identifier>.icfg.yaml. If no yaml is provided, the build/import will use the default VEOS configurations, "
        "same for missing properties within the schema. Prefer to only set the necessary properties that are explicitly defined/requested by the user."
    )
    path = TextContent(text=f"{cli.get_installation().schema_path / 'import-config.schema.json'}")

    return CallToolResult(is_error=False, content=[context, path])


@mcp.tool(
    name="veos_get_simulation_targets",
    title="Get all build/import targets for the build, and the currently set default.",
    description="Lists all available simulation targets (compiler, target architecture, OS, ...) for model build and import operations and identifies the currently configured default target. "
    + CLI_RESULT_DESCRIPTION,
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_simulation_targets() -> CallToolResult:
    cli = get_cli()
    command_result = cli.run_target("list")
    if not command_result.success:
        return create_command_result_response_error(command_result, "")
    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_build_system",
    title="Building an osa file describing the simulation system",
    description="Tool for building/importing models into one simulation system, described as an osa file. See veos_get_build_import_config_schema for any non-default build configuration. "
    "Extensions like Qemu or CoSim need to be imported separately with veos_import_extension; HSIL configurations with veos_import_hsil_config. "
    "Overwrites an existing target_osa_path; a repeated call with the same arguments produces the same osa file. "
    "A build can take up to 1 hour and other VEOS tools wait until it finishes. Cancelling the tool call stops the build. "
    + CLI_RESULT_DESCRIPTION,
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def veos_build_system(
    target_osa_path: str,
    models: list[str],
    ctx: Context,
    config_identifier: str | None = None,
    log_file: str | None = None,
    build_directory: str | None = None,
) -> CallToolResult:

    if config_identifier is not None:
        config_name_argument = ["--config-name", config_identifier]
    else:
        config_name_argument = []

    if log_file is not None:
        log_file_argument = ["--log-file-path", log_file]
    else:
        log_file_argument = []

    if build_directory is not None:
        build_directory_argument = ["--build-directory", build_directory]
    else:
        build_directory_argument = []

    build_cli_arguments = (
        "multi",
        *models,
        "--output-file",
        target_osa_path,
        *config_name_argument,
        *log_file_argument,
        *build_directory_argument,
    )

    # builds can take 20 minutes, prevent timeouts by reporting progress to client

    async def report_build_heartbeat(ctx: Context) -> None:
        heartbeat_counter = 0
        while True:
            await ctx.report_progress(progress=heartbeat_counter, message="Build in progress.")
            heartbeat_counter += 1
            await anyio.sleep(15)

    cli = get_cli()

    async def run_build_with_heartbeat() -> CliCommandResult:
        result: CliCommandResult | None = None
        cancel_event = Event()
        async with anyio.create_task_group() as task_group:
            task_group.start_soon(report_build_heartbeat, ctx)
            try:
                # On cancellation, return immediately; the event makes the worker thread kill the build process.
                result = await to_thread.run_sync(
                    partial(cli.run_build, *build_cli_arguments, cancel_event=cancel_event), abandon_on_cancel=True
                )
            finally:
                cancel_event.set()
                task_group.cancel_scope.cancel()
        if result is None:
            raise RuntimeError("VEOS build completed without a command result.")
        return result

    command_result = await run_build_with_heartbeat()

    if not command_result.success:
        return create_command_result_response_error(command_result, f"Failed to build OSA file at {target_osa_path}.")

    return create_command_result_response_success(command_result)
