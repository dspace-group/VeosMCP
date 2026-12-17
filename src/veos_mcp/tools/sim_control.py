"""MCP tools for VEOS simulator state, loading, and configuration."""

from mcp.types import CallToolResult, ToolAnnotations

from veos_mcp.runtime import (
    create_command_result_response_error,
    create_command_result_response_success,
    get_cli,
    mcp,
)


@mcp.tool(
    name="veos_get_status",
    title="Get Simulator Status",
    description=(
        "Queries the configured VEOS simulator (the implicit simulator used by veos_load, veos_start, "
        "veos_stop, veos_apply_config, and the log file tools) and returns its live status information in Stdout as "
        "key-value properties. Returned details include simulator host info (Host_IpAddress, Host_HostName, "
        "Host_Version, Host_InstallationPath), current configuration (Config_PauseTime, Config_StopTime, "
        "Config_StepTime, Config_AccelerationFactor, Config_BusLog, Config_SimLog, Config_XcpLog, "
        "Config_EventTracing), simulator State, timing (SimulationTime, ElapsedTime), and, when a simulation model is "
        "loaded, the loaded application details including Application_Name, Application_FilePath (the loaded .osa file "
        "path), and loaded component metadata. State can be one "
        "of: Unloaded, Stopped, Running, Paused, Terminated. This also resembles the typical VEOS workflow. "
        "VEOS starts in Unloaded state. From there, you can load a model (.osa file), which transitions it to state "
        "Stopped. From Stopped, you can start the simulation, which transitions it to Running. If no pause or stop time is "
        "configured or no explicit pause or stop command is issued, the simulation will continue running forever. The "
        "Terminated state is only reached when the simulator runs into an unrecoverable error. No preconditions. Structured content "
        "includes a CommandResultCode value for the execution of the underlying VEOS process: ok, process_failed, "
        "process_start_failed, or process_timed_out. It also includes its exit "
        "code, Stdout, and Stderr."
    ),
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_status() -> CallToolResult:
    """Get the current VEOS simulator status information."""
    command_result = get_cli().run_sim("info")
    if not command_result.success:
        return create_command_result_response_error(command_result, "Failed to get VEOS status info.")
    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_load",
    title="Load Simulation Model",
    description=(
        "Loads a simulation model specified by an osa file as the single active simulation system on the configured "
        "VEOS simulator (replacing any previously loaded system). Call veos_get_status to query the simulator host, "
        "loaded .osa model, configuration, and state. If successful, this transitions "
        "the simulator to the Stopped state. If the simulation is already loaded and in Stopped state, the state "
        "remains unchanged. If load fails, the simulator switches to the Terminated state. "
        "Precondition: osa_path points to an existing osa file, e.g. built with veos_build_system. "
        "The tool takes the path to the osa file as input and returns the result of the "
        "load operation. If the load fails (e.g. due to invalid osa path or file), the tool returns an error message "
        "with details about the failure. Structured content includes a CommandResultCode value for the execution of "
        "the underlying VEOS process: ok, process_failed, process_start_failed, or process_timed_out. "
        "It also includes its exit code, Stdout, and Stderr."
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_load(osa_path: str) -> CallToolResult:
    """Load an OSA model into the VEOS simulator."""
    command_result = get_cli().run_sim("load", osa_path)
    if not command_result.success:
        return create_command_result_response_error(command_result, "Failed to load osa file onto the VEOS.")
    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_start",
    title="Start Simulation",
    description=(
        "Starts the simulation system currently loaded on the configured VEOS simulator. "
        "Acts implicitly on the currently loaded simulation system; call veos_get_status to inspect the simulator "
        "host, loaded .osa model, configuration, and state. "
        "This transitions the simulator from Stopped or Paused state to Running state. "
        "An osa file must have been successfully loaded beforehand by calling the veos_load tool. If the simulator "
        "state is already Running, the state remains unchanged. Structured content "
        "includes a CommandResultCode value for the execution of the underlying VEOS process: ok, process_failed, "
        "process_start_failed, or process_timed_out. It also includes its exit code, Stdout, and Stderr."
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_start() -> CallToolResult:
    """Start the loaded VEOS simulation."""
    command_result = get_cli().run_sim("start")
    if not command_result.success:
        return create_command_result_response_error(command_result, "Failed to start the VEOS simulation.")
    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_stop",
    title="Stop Simulation",
    description=(
        "Stops the simulation system currently loaded on the configured VEOS simulator. "
        "Acts implicitly on the currently loaded simulation system; call veos_get_status to inspect the simulator "
        "host, loaded .osa model, configuration, and state. "
        "This transitions the simulator from Running or Paused state to Stopped state. "
        "If the simulator is already Stopped, the state remains unchanged. If the simulator is not in a valid state "
        "for stopping the simulation, this tool returns an error message "
        "with details about the failure. Necessary operation to access the simulation log and bus log files, as these "
        "are only finalized and accessible after the simulation is stopped. Structured content includes a "
        "CommandResultCode value for the execution of the underlying VEOS process: ok, process_failed, "
        "process_start_failed, or process_timed_out. It also includes its exit code, Stdout, and Stderr."
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_stop() -> CallToolResult:
    """Stop the running VEOS simulation."""
    command_result = get_cli().run_sim("stop")
    if not command_result.success:
        return create_command_result_response_error(command_result, "Failed to stop the VEOS simulation.")
    return create_command_result_response_success(command_result)


@mcp.tool(
    name="veos_apply_config",
    title="Configure Simulator",
    description=(
        "Sets up and configures the active VEOS simulator without starting the simulation. "
        "Acts implicitly on the configured VEOS simulator; call veos_get_status to inspect the simulator host, "
        "loaded .osa model, configuration, and state. "
        "The tool takes configuration parameters such "
        "as stop_time, acceleration_factor, and logging options as input, and returns the result of the operation. "
        "Changes in bus_log and sim_log only take effect if the veos_load tool is executed after this tool call. "
        "Only two values of acceleration_factor are meaningful in most contexts: Infinity (also equals 0 in integer "
        "representation) means as fast as possible, '1' means real-time speed. stop_time is a string representing the "
        "desired stop time for the simulation given in seconds of SimulationTime. bus_log and sim_log are boolean flags"
        " indicating whether to enable bus logging and simulation logging, respectively. ip_address is a string "
        "representing the IP address of the VEOS simulator, defaulting to localhost 127.0.0.1 if not specified. "
        "Any parameter omitted from the tool call is left unchanged in the VEOS configuration. If successful, this "
        "tool returns the newly applied configuration, equivalent to calling the tool veos_get_status. "
        "If the tool fails (e.g. due to invalid configuration parameters), the tool returns an error message with "
        "details about the failure. Structured content includes a CommandResultCode value for "
        "the execution of the underlying VEOS process: ok, process_failed, process_start_failed, or process_timed_out. "
        "It also includes its exit code, Stdout, and Stderr."
    ),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_apply_config(
    stop_time: str | None = None,
    acceleration_factor: str | None = None,
    ip_address: str | None = None,
    bus_log: bool | None = None,
    sim_log: bool | None = None,
) -> CallToolResult:
    """Apply VEOS simulator configuration without starting the simulation."""
    arguments = ["config"]
    if stop_time:
        arguments.extend(["-o", stop_time])
    if ip_address:
        arguments.extend(["-h", ip_address])
    if acceleration_factor:
        arguments.extend(["-a", acceleration_factor])
    if bus_log is not None:
        arguments.append("--enable-bus-log" if bus_log else "--disable-bus-log")
    if sim_log is not None:
        arguments.append("--enable-sim-log" if sim_log else "--disable-sim-log")

    command_result = get_cli().run_sim(*arguments)
    if not command_result.success:
        return create_command_result_response_error(command_result, "Failed to apply the VEOS simulation configuration.")
    return create_command_result_response_success(command_result)
