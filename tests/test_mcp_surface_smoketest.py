"""Surface tests for the MCP server's exposed tools and resources."""

import asyncio
import os
import sys
from importlib.metadata import version
from typing import cast

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, TextContent


def create_server_params() -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "veos_mcp.server"],
        env={**os.environ, "VEOS_MCP_SKIP_CONFIGURE": "1"},
    )


def test_list_all_tools() -> None:
    """Test that all expected tools can be listed from the stdio server."""

    expected_tools = [
        "veos_add_signal_connections",
        "veos_apply_config",
        "veos_build_system",
        "veos_get_all_signals_and_ports",
        "veos_get_docs",
        "veos_get_full_simulation_system_data_model",
        "veos_get_log_file",
        "veos_get_simulation_targets",
        "veos_get_status",
        "veos_import_extension",
        "veos_import_hsil_config",
        "veos_list_all_available_log_files",
        "veos_load",
        "veos_modify_system",
        "veos_remove_signal_connections",
        "veos_start",
        "veos_stop",
    ]

    async def list_tool_names() -> list[str]:
        server_params = create_server_params()

        async with stdio_client(server_params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            return sorted(tool.name for tool in tools.tools)

    actual_tools = asyncio.run(list_tool_names())

    assert actual_tools == expected_tools


def test_list_all_resource_templates() -> None:
    """Test that all expected resource templates can be listed from the stdio server."""

    expected_resource_templates = []

    async def list_resource_templates() -> list[str]:
        server_params = create_server_params()

        async with stdio_client(server_params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            templates = await session.list_resource_templates()
            return sorted(template.uri_template for template in templates.resource_templates)

    actual_resource_templates = asyncio.run(list_resource_templates())

    assert actual_resource_templates == expected_resource_templates


def test_server_version_is_discoverable() -> None:
    """Test that the server reports its package version in serverInfo."""

    async def get_server_version() -> str:
        async with stdio_client(create_server_params()) as (read, write), ClientSession(read, write) as session:
            result = await session.initialize()
            return result.server_info.version

    assert asyncio.run(get_server_version()) == version("veos-mcp")


def test_unknown_tool_argument_is_rejected() -> None:
    """Test that unknown tool arguments are rejected with a tool error naming the parameter."""

    async def call_with_unknown_argument() -> CallToolResult:
        async with stdio_client(create_server_params()) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            return await session.call_tool("veos_get_status", {"unknown_param": "value"})

    result = asyncio.run(call_with_unknown_argument())

    assert result.is_error
    text = cast(TextContent, result.content[0]).text
    assert "unknown_param" in text
    assert "Extra inputs are not permitted" in text


def test_veos_get_docs_exposes_topic_enum_and_rejects_invalid_topic() -> None:
    """Test that veos_get_docs declares the expected topic enum and rejects unknown topics."""

    async def inspect_and_call() -> tuple[list[str], CallToolResult]:
        async with stdio_client(create_server_params()) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            docs_tool = next(tool for tool in tools.tools if tool.name == "veos_get_docs")
            topic_enum = docs_tool.input_schema["properties"]["topic"]["enum"]
            invalid_result = await session.call_tool("veos_get_docs", {"topic": "unknown_topic"})
            return topic_enum, invalid_result

    topic_enum, invalid_result = asyncio.run(inspect_and_call())

    assert topic_enum == ["cosim", "qemu", "hsil", "build_import_config", "data_model"]
    assert invalid_result.is_error
    text = cast(TextContent, invalid_result.content[0]).text
    assert "topic" in text
