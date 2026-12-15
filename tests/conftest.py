import pytest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# tests must never touch the real desktop keyring
os.environ["PYTHON_KEYRING_BACKEND"] = "keyring.backends.fail.Keyring"


@pytest.fixture(autouse=True)
def _a_repository_to_check(monkeypatch):
    """GITHUB_REPO is empty until the project is published; the update tests need one."""
    from transia.core import updater
    old = updater.REPO
    updater.set_repo("FarjadShp/Transia")
    yield
    updater.set_repo(old)
