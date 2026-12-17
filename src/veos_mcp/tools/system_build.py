"""MCP tools for system/osa file build."""

import logging
from typing import Annotated

import anyio
from mcp.server.mcpserver import Context
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from veos_mcp.models.cli_command_result import CliCommandResult
from veos_mcp.runtime import (
    CLI_RESULT_DESCRIPTION,
    create_command_result_response_error,
    create_command_result_response_success,
    create_error_response,
    get_cli,
    mcp,
    run_cancellable_command,
)

logger = logging.getLogger(__name__)


@mcp.tool(
    name="veos_get_build_import_config_schema",
    title="Get Build Import Config Schema",
    description="Returns guidance text and the path of the build/import config schema for configuring the build/import of container/model. "
    "The build yaml file has to be placed next to the container (fmu/sic/bsc/ssp). Requires VEOS 26-B or newer, "
    "otherwise returns structured content with Type PermanentError and a Message.",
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
    description="Lists all available simulation targets (compiler, target architecture, OS, ...) for model build and import operations and identifies the currently configured default target. No preconditions. "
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
    "Preconditions: all model/container files exist; an optional <container>.icfg.yaml lies next to its container. "
    "If target_osa_path already exists, the models are built into the existing osa file; a repeated call builds them into it again. "
    + CLI_RESULT_DESCRIPTION,
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=False,
        open_world_hint=False,
    ),
)
async def veos_build_system(
    target_osa_path: str,
    models: Annotated[list[str], Field(description="Paths of the model/container files (fmu, sic, bsc, ssp) to build or import.")],
    ctx: Context,
    config_identifier: Annotated[
        str | None,
        Field(description="Selects the build configuration file <container>.<identifier>.icfg.yaml next to each container."),
    ] = None,
    log_file: Annotated[str | None, Field(description="Path of the build log file to create. If omitted, no log file is created.")] = None,
    build_directory: Annotated[
        str | None,
        Field(description="Directory for intermediate build files. If omitted, a temporary directory is used."),
    ] = None,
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
        try:
            while True:
                logger.debug("Reporting build progress heartbeat #%d for %s", heartbeat_counter, target_osa_path)
                await ctx.report_progress(progress=heartbeat_counter, message="Build in progress.")
                heartbeat_counter += 1
                await anyio.sleep(15)
        except anyio.get_cancelled_exc_class():
            logger.debug("Stopped build progress heartbeat for %s after %d heartbeats", target_osa_path, heartbeat_counter)
            raise

    cli = get_cli()

    async def run_build_with_heartbeat() -> CliCommandResult:
        result: CliCommandResult | None = None
        logger.info("Starting veos_build_system for %s with models=%s", target_osa_path, models)
        async with anyio.create_task_group() as task_group:
            task_group.start_soon(report_build_heartbeat, ctx)
            try:
                result = await run_cancellable_command(cli.run_build, *build_cli_arguments)
            except anyio.get_cancelled_exc_class():
                logger.warning("veos_build_system cancelled for %s", target_osa_path)
                raise
            finally:
                task_group.cancel_scope.cancel()
        if result is None:
            raise RuntimeError("VEOS build completed without a command result.")
        logger.info(
            "Finished veos_build_system for %s (success=%s, exit_code=%s)",
            target_osa_path,
            result.success,
            result.exit_code,
        )
        return result

    command_result = await run_build_with_heartbeat()

    if not command_result.success:
        return create_command_result_response_error(command_result, f"Failed to build OSA file at {target_osa_path}.")

    return create_command_result_response_success(command_result)
