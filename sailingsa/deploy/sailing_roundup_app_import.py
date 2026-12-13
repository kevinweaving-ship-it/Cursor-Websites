"""Import helper so tests can load deploy/sailing-roundup-app without a package name."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

_DIR = Path(__file__).resolve().parent / "sailing-roundup-app"


def load(name: str) -> ModuleType:
    path = _DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"sailing_roundup_app_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


live_event_edition = load("live_event_edition")
