#!/usr/bin/env python3
""" Loading the commands in 'scripts' from their paths. """

# Imports - Python Standard Library
import sys
from importlib import util
from pathlib import Path
from types import ModuleType


def loaded_script(name: str, path: Path) -> ModuleType:
    """ Load one of the modules in 'scripts' from its path.

        Registers the script by its name, so that other scripts can
        import it.  Load a script's imports first.

        Args:
            name (str):
                What to register the module as.

            path (Path):
                The file to load it from.

        Returns:
            module (ModuleType):
                The module, imported.
    """

    specification = util.spec_from_file_location(name, path)
    module = util.module_from_spec(specification)
    sys.modules[name] = module
    specification.loader.exec_module(module)

    return module
