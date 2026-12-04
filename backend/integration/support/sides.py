"""Load the API code and the worker code side by side in one process.

backend/api and backend/worker are two separate Lambda packages. Both have modules
with the same name (config.py, ports.py, handler.py), but Python keeps only one
module per name. In the real system each Lambda has its own folder, so there is no
clash. Here, each side is imported in turn, its modules are kept in a private
object, and sys.modules is put back as it was. Nothing in the production code is
changed for this.

This works because neither side imports its own modules inside a function (only at
the top of a file). The test in test_sides.py fails if that ever changes.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import ModuleType

BACKEND = Path(__file__).resolve().parents[2]


class Side:
    """The modules of one Lambda folder, kept apart from the other folder's modules."""

    def __init__(self, folder: str, modules: dict[str, ModuleType]) -> None:
        self.folder = folder
        self.modules = modules

    def __getattr__(self, name: str) -> ModuleType:
        modules = self.__dict__.get("modules", {})
        if name in modules:
            return modules[name]
        raise AttributeError(f"{self.__dict__.get('folder')} has no module {name!r}")


def load_side(folder: str, entry_modules: tuple[str, ...]) -> Side:
    path = BACKEND / folder
    names = {file.stem for file in path.glob("*.py")}
    saved = {name: sys.modules.pop(name) for name in list(sys.modules) if name in names}
    sys.path.insert(0, str(path))
    try:
        for entry in entry_modules:
            importlib.import_module(entry)
        loaded = {name: sys.modules[name] for name in names if name in sys.modules}
    finally:
        sys.path.remove(str(path))
        for name in names:
            sys.modules.pop(name, None)
        sys.modules.update(saved)
    return Side(folder, loaded)
