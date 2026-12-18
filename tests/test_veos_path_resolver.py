"""Tests for VEOS installation resolution and CLI initialization."""

from pathlib import Path

import pytest

from veos_mcp import veos_path_resolver as path_resolver
from veos_mcp.veos_installation import VeosInstallation


def _installation(year: int, release: str, path: str) -> VeosInstallation:
    return VeosInstallation(
        year=year,
        release=release,
        bin_path=Path(path),
        source_name=f"dSPACE VEOS {year}-{release}",
    )


def test_select_installation_accepts_a_and_b_releases() -> None:
    installations = [
        _installation(2026, "B", "C:/VEOS/2026B/bin"),
        _installation(2026, "A", "C:/VEOS/2026A/bin"),
    ]

    assert path_resolver.get_installation_for_version(installations, "26-A").release == "A"
    assert path_resolver.get_installation_for_version(installations, "2026-A").release == "A"
    assert path_resolver.get_installation_for_version(installations, "26-B").release == "B"
    assert path_resolver.get_installation_for_version(installations, "2026-B").release == "B"


@pytest.mark.parametrize("numeric_version", ["26.1", "26.2", "2026.1", "2026.2"])
def test_select_installation_rejects_numeric_release_suffixes(numeric_version: str) -> None:
    installations = [
        _installation(2026, "A", "C:/VEOS/2026A/bin"),
        _installation(2026, "B", "C:/VEOS/2026B/bin"),
    ]

    with pytest.raises(ValueError, match="Invalid VEOS version format"):
        path_resolver.get_installation_for_version(installations, numeric_version)


def test_select_installation_uses_newest_version_when_unspecified() -> None:
    installations = [
        _installation(2026, "B", "C:/VEOS/2026B/bin"),
        _installation(2027, "B", "C:/VEOS/2027B/bin"),
        _installation(2025, "A", "C:/VEOS/2025A/bin"),
    ]

    selected = path_resolver.get_installation_for_version(installations, None)

    assert selected.year == 2027
    assert selected.release == "B"


def test_select_installation_reports_available_versions() -> None:
    installations = [_installation(2026, "A", "C:/VEOS/2026A/bin")]

    with pytest.raises(RuntimeError) as exc_info:
        path_resolver.get_installation_for_version(installations, "26-B")

    assert "2026-A" in str(exc_info.value)


def test_select_installation_reports_error_when_no_installations_available() -> None:
    installations = []

    with pytest.raises(RuntimeError) as exc_info:
        path_resolver.get_installation_for_version(installations, "26-B")

    assert "Could not find any installed dSPACE VEOS instances on the machine." in str(exc_info.value)
