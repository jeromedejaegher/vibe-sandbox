"""Offline tests of install.sh: it runs with a temporary HOME."""

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "install.sh"
LINE = f"alias vibe-sandbox='{SCRIPT.parent}/vibe-sandbox.sh'"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """Provide an empty HOME."""
    return tmp_path


def install(home: Path) -> subprocess.CompletedProcess:
    """Run install.sh with that HOME."""
    return subprocess.run(
        ["bash", str(SCRIPT)], check=False, capture_output=True, text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(home)}, timeout=20,
    )


def test_creates_bashrc_with_the_alias(home: Path) -> None:
    result = install(home=home)
    assert result.returncode == 0, result.stderr
    assert (home / ".bashrc").read_text().splitlines() == [LINE]


def test_is_idempotent(home: Path) -> None:
    (home / ".bashrc").write_text("export A=1\n")
    install(home=home)
    result = install(home=home)
    assert result.returncode == 0, result.stderr
    assert "already" in result.stdout
    assert (home / ".bashrc").read_text().splitlines() == ["export A=1", LINE]


def test_replaces_an_old_alias(home: Path) -> None:
    (home / ".bashrc").write_text("export A=1\nalias vibe-sandbox='/old/vibe-sandbox.sh'\nexport B=2\n")
    result = install(home=home)
    assert result.returncode == 0, result.stderr
    assert (home / ".bashrc").read_text().splitlines() == ["export A=1", "export B=2", LINE]
