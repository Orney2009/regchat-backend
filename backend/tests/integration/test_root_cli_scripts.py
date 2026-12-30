import importlib.util
import sys
from pathlib import Path

import dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_root_chat_cli_imports(monkeypatch):
    # Les scripts racine font `from db import ...` : la racine du dépôt doit être
    # sur sys.path. On charge par chemin, sous un autre nom, car backend/chat_cli.py
    # porte le même nom de module.
    monkeypatch.syspath_prepend(str(REPO_ROOT))
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.delitem(sys.modules, "db", raising=False)

    spec = importlib.util.spec_from_file_location("root_chat_cli", REPO_ROOT / "chat_cli.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert callable(module.main)
    sys.modules.pop("db", None)
