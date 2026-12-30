import importlib
import sys
from pathlib import Path

import dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_root_chat_cli_imports(monkeypatch):
    # Les scripts racine font `from db import ...` : la racine du dépôt doit être sur sys.path.
    monkeypatch.syspath_prepend(str(REPO_ROOT))
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    for name in ("chat_cli", "db"):
        monkeypatch.delitem(sys.modules, name, raising=False)

    module = importlib.import_module("chat_cli")

    assert Path(module.__file__) == REPO_ROOT / "chat_cli.py"
    assert callable(module.main)
