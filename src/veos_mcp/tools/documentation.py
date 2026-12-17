"""MCP tool for retrieving VEOS documentation and JSON schema paths."""

from typing import Annotated, Literal

from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from veos_mcp.runtime import (
    PERMANENT_ERROR_DESCRIPTION,
    create_error_response,
    get_cli,
    mcp,
)

DocTopic = Literal["cosim", "qemu", "hsil", "build_import_config", "data_model"]


@mcp.tool(
    name="veos_get_docs",
    title="Get VEOS Documentation and JSON Schemas",
    description=(
        "Returns installed VEOS JSON schema file paths and concise format guidance for the requested topic: "
        "'cosim' (DsVeosCoSim extension for veos_import_extension), "
        "'qemu' (DsVeosQemu extension for veos_import_extension), "
        "'hsil' (HSIL configuration for veos_import_hsil_config), "
        "'build_import_config' (.icfg.yaml build/import config for veos_build_system; requires VEOS 26-B or newer), "
        "'data_model' (OSA data model from veos_get_full_simulation_system_data_model and modification JSON for veos_modify_system). "
        "No preconditions. " + PERMANENT_ERROR_DESCRIPTION
    ),
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
def veos_get_docs(
    topic: Annotated[
        DocTopic,
        Field(description="Documentation topic to retrieve: cosim, qemu, hsil, build_import_config, or data_model."),
    ],
) -> CallToolResult:
    """Return schema paths and format guidance for a VEOS documentation topic."""
    installation = get_cli().get_installation()
    schema_path = installation.schema_path

    if topic == "cosim":
        base_schema_path = schema_path / "simulator-extension.base.schema.json"
        cosim_schema_path = schema_path / "DsVeosCoSim.schema.json"
        response = TextContent(
            type="text",
            text=f"{cosim_schema_path}; {base_schema_path}; veos-cosim-client github doc: https://github.com/dspace-group/veos-cosim-client",
        )
        return CallToolResult(is_error=False, content=[response])

    if topic == "qemu":
        base_schema_path = schema_path / "simulator-extension.base.schema.json"
        qemu_schema_path = schema_path / "DsVeosQemu.schema.json"
        response = TextContent(type="text", text=f"{qemu_schema_path}; {base_schema_path}")
        return CallToolResult(is_error=False, content=[response])

    if topic == "hsil":
        hsil_schema_path = schema_path / "hsil-simulation-configuration.schema.json"
        response = TextContent(
            type="text",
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
            ),
        )
        return CallToolResult(is_error=False, content=[response])

    if topic == "build_import_config":
        if installation.year < 2026 or (installation.year == 2026 and installation.release == "A"):
            return create_error_response(
                f"Schema support from release VEOS 26-B. For older releases use {installation.bin_path / 'veos-build'} --help directly."
            )

        context = TextContent(
            type="text",
            text="The yaml file should be placed next to the container (fmu/sic/bsc/ssp) as a <container>.icfg.yaml file, <container>.icfg.yaml is also accepted. "
            "Naming convention: Controller.fmu Controller.fmu.icfg.yaml. "
            "If and only if multiple config build files for same container are needed, specify a config_identifier for the veos_build_system tool call by following this naming:"
            " <container>.<identifier>.icfg.yaml. If no yaml is provided, the build/import will use the default VEOS configurations, "
            "same for missing properties within the schema. Prefer to only set the necessary properties that are explicitly defined/requested by the user.",
        )
        path = TextContent(type="text", text=f"{schema_path / 'import-config.schema.json'}")
        return CallToolResult(is_error=False, content=[context, path])

    if topic == "data_model":
        context = TextContent(
            type="text",
            text=(
                "veos_get_full_simulation_system_data_model returns a JSON conforming to /definitions/ExecutableApplication "
                "and veos_modify_system expects a JSON conforming to /definitions/ModifyVerbJsonInput. "
                "Each array for the modify JSON can use one of these general command shapes: "
                "-set- changes an existing element; -add- adds communication packages or bus clusters; "
                "-remove- removes VPUs, elements or signal connections; -connect- creates connections and can enable automatic "
                "connection; -import- imports an OSA and can optionally select VPUs. See the schema for the exact properties "
                "and supported command forms."
            ),
        )
        path = TextContent(type="text", text=f"{schema_path / 'veos-model.schema.json'}")
        return CallToolResult(is_error=False, content=[context, path])

    return create_error_response(f"Unsupported documentation topic: {topic}")
