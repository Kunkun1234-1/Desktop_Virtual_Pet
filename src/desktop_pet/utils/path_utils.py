import os
import sys
from pathlib import Path


def _find_project_root() -> str:
    if hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS

    here = Path(__file__).resolve()
    for p in (here.parent, *here.parents):
        if (p / "assets").is_dir() and (p / "src").is_dir():
            return str(p)

    return str(here.parents[1])


def get_app_path() -> str:
    return _find_project_root()


def get_resource_path(relative_path: str) -> str:
    rel = (relative_path or "").lstrip("/\\")
    return os.path.join(get_app_path(), rel)
