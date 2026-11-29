#!/usr/bin/env python3
""" Load the modules in 'scripts' from their paths. """

# Imports - Python Standard Library
import sys
from importlib import util
from pathlib import Path
from types import ModuleType


def loaded_script(name: str, path: Path) -> ModuleType:
    """ Load a module in 'scripts' from its path.

        Registers the script by its name, so that other scripts can
        import it. Load a script's imports first.

        Args:
            name (str):
                The name to give the module.

            path (Path):
                The module's path.

        Returns:
            module (ModuleType):
                The module.
    """

    specification = util.spec_from_file_location(name, path)
    module = util.module_from_spec(specification)
    sys.modules[name] = module
    specification.loader.exec_module(module)

    return module
