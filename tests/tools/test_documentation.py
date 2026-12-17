"""Integration-style tests for the VEOS documentation lookup tool."""

from pathlib import Path
from typing import cast

import pytest
from mcp.types import CallToolResult, TextContent

from tests.tool_test_helpers import assert_error_text_content
from veos_mcp import runtime
from veos_mcp.tools.documentation import veos_get_docs
from veos_mcp.veos_installation import VeosInstallation


class _InstallationCliStub:
    def __init__(self, installation: VeosInstallation) -> None:
        self._installation = installation

    def get_installation(self) -> VeosInstallation:
        return self._installation


def _configure_installation(monkeypatch, tmp_path: Path, year: int = 2026, release: str = "B") -> VeosInstallation:
    installation = VeosInstallation(
        year=year,
        release=release,
        bin_path=tmp_path / "veos" / "bin",
        source_name=f"dSPACE VEOS {year}-{release}",
    )
    monkeypatch.setattr(runtime, "_veos_cli", _InstallationCliStub(installation))
    return installation


def test_tool_veos_get_docs_cosim_returns_schema_paths_and_github_link(monkeypatch, tmp_path: Path) -> None:
    installation = _configure_installation(monkeypatch, tmp_path)

    result = cast(CallToolResult, veos_get_docs("cosim"))

    assert result.is_error is False
    text = cast(TextContent, result.content[0]).text
    assert str(installation.schema_path / "DsVeosCoSim.schema.json") in text
    assert str(installation.schema_path / "simulator-extension.base.schema.json") in text
    assert "https://github.com/dspace-group/veos-cosim-client" in text


def test_tool_veos_get_docs_qemu_returns_schema_paths(monkeypatch, tmp_path: Path) -> None:
    installation = _configure_installation(monkeypatch, tmp_path)

    result = cast(CallToolResult, veos_get_docs("qemu"))

    assert result.is_error is False
    text = cast(TextContent, result.content[0]).text
    assert str(installation.schema_path / "DsVeosQemu.schema.json") in text
    assert str(installation.schema_path / "simulator-extension.base.schema.json") in text


def test_tool_veos_get_docs_hsil_returns_schema_path_and_guidance(monkeypatch, tmp_path: Path) -> None:
    installation = _configure_installation(monkeypatch, tmp_path)

    result = cast(CallToolResult, veos_get_docs("hsil"))

    assert result.is_error is False
    text = cast(TextContent, result.content[0]).text
    assert str(installation.schema_path / "hsil-simulation-configuration.schema.json") in text
    assert "$hsil-simulation-configuration-version" in text


@pytest.mark.parametrize(("year", "release"), [(2026, "B"), (2027, "A")])
def test_tool_veos_get_docs_build_import_config_returns_schema_for_supported_versions(
    monkeypatch,
    tmp_path: Path,
    year: int,
    release: str,
) -> None:
    installation = _configure_installation(monkeypatch, tmp_path, year=year, release=release)

    result = cast(CallToolResult, veos_get_docs("build_import_config"))

    assert result.is_error is False
    texts = [cast(TextContent, item).text for item in result.content]
    assert len(texts) == 2
    assert ".icfg.yaml" in texts[0]
    assert texts[1] == str(installation.schema_path / "import-config.schema.json")


@pytest.mark.parametrize(("year", "release"), [(2026, "A"), (2025, "B")])
def test_tool_veos_get_docs_build_import_config_returns_error_for_older_versions(
    monkeypatch,
    tmp_path: Path,
    year: int,
    release: str,
) -> None:
    installation = _configure_installation(monkeypatch, tmp_path, year=year, release=release)

    result = cast(CallToolResult, veos_get_docs("build_import_config"))

    expected_message = (
        f"Schema support from release VEOS 26-B. For older releases use {installation.bin_path / 'veos-build'} --help directly."
    )
    assert result.is_error is True
    assert result.structured_content == {"Type": "PermanentError", "Message": expected_message}
    assert_error_text_content(result, expected_message)


def test_tool_veos_get_docs_data_model_returns_guidance_and_schema_path(monkeypatch, tmp_path: Path) -> None:
    installation = _configure_installation(monkeypatch, tmp_path)

    result = cast(CallToolResult, veos_get_docs("data_model"))

    assert result.is_error is False
    texts = [cast(TextContent, item).text for item in result.content]
    assert len(texts) == 2
    assert "ModifyVerbJsonInput" in texts[0]
    assert texts[1] == str(installation.schema_path / "veos-model.schema.json")
