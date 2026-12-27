import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"

MODULES = [
    "meteormind",
    "meteormind.__main__",
    "meteormind.api",
    "meteormind.cli",
    "meteormind.cache",
    "meteormind.config",
    "meteormind.console",
    "meteormind.demo",
    "meteormind.gui",
    "meteormind.gui.app",
    "meteormind.gui.theme",
    "meteormind.gui.widgets",
    "meteormind.gui.worker",
    "meteormind.history",
    "meteormind.jsonio",
    "meteormind.menu",
    "meteormind.models",
    "meteormind.paths",
    "meteormind.preferences",
    "meteormind.reporting",
    "meteormind.service",
    "meteormind.storage",
    "meteormind.units",
    "meteormind.validation",
]


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name: str) -> None:
    importlib.import_module(name)


def _modules_after(code: str, home: Path) -> set[str]:
    """The modules a fresh interpreter has loaded after running ``code``."""
    env = {**os.environ, "PYTHONPATH": str(SRC), "METEORMIND_HOME": str(home)}
    script = f"import sys\n{code}\nprint(' '.join(sys.modules))"
    result = subprocess.run(
        [sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True
    )
    return set(result.stdout.split())


def test_commands_without_network_access_do_not_import_requests(tmp_path: Path) -> None:
    # requests takes longer to import than the rest of the app; it is only
    # loaded when a request is actually sent.
    code = (
        "import contextlib, io\n"
        "from meteormind.cli import main\n"
        "with contextlib.redirect_stdout(io.StringIO()):\n"
        "    for argv in (['--demo', 'current', 'London'], ['favorites'], ['history'],\n"
        "                 ['config'], ['--demo', 'report', 'compare']):\n"
        "        assert main(argv) == 0, argv\n"
    )
    loaded = _modules_after(code, tmp_path / "home")
    assert "meteormind.api" in loaded
    assert "requests" not in loaded
    assert "urllib3" not in loaded
