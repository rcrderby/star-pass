#!/usr/bin/env python3
""" Tests that the web UI's files exist.

    There is no build step, so a missing module or stylesheet is not
    found until the page is opened. Linters check each file separately,
    so they do not find it.

    There are no JavaScript tests, so this is a Python test.

    It checks only the paths, and not the files' contents.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from pathlib import Path
from re import findall
from typing import List, Tuple

# The path to the web UI's page.
WEB_ROOT = Path(__file__).parent.parent / 'web'
PAGE = WEB_ROOT / 'index.html'

# Finds paths in the page's attributes and in the modules' imports.
REFERENCE = r'(?:href|src)="(/[^"]+)"'
IMPORT = r'from\s+\'(\.[^\']+)\''


def modules() -> List[Path]:
    """ Return every JavaScript module in the web UI. """
    return sorted(WEB_ROOT.glob('js/**/*.js'))


def stated() -> List[str]:
    """ Return every path in the page that has the same origin. """
    return findall(REFERENCE, PAGE.read_text(encoding='utf-8'))


def imports() -> List[Tuple[Path, str]]:
    """ Return every relative import, with its module. """
    found = []

    for module in modules():
        for target in findall(IMPORT, module.read_text(encoding='utf-8')):
            found.append((module, target))

    return found


class TestWhatThePageNames:
    def test_the_page_is_there(self) -> None:
        assert PAGE.is_file()

    def test_every_file_the_page_names_exists(self) -> None:
        for path in stated():
            assert (WEB_ROOT / path.lstrip('/')).is_file(), path

    def test_the_page_names_something_to_load(self) -> None:
        # Check that this is not empty. Otherwise, the test above would
        # always pass.
        assert len(stated()) > 1


class TestWhatTheModulesImport:
    def test_every_import_resolves_to_a_module(self) -> None:
        # The browser uses each import as a URL.
        for module, target in imports():
            assert (module.parent / target).resolve().is_file(), (
                f'{module.name} imports {target}'
            )

    def test_the_modules_import_each_other(self) -> None:
        # Check that this is not empty. Otherwise, the test above would
        # always pass.
        assert len(imports()) > 1

    def test_every_module_is_reachable_from_the_page(self) -> None:
        # Find modules that are never imported.
        entry = {
            WEB_ROOT / path.lstrip('/')
            for path in stated()
            if path.endswith('.js')
        }
        imported = {
            (module.parent / target).resolve()
            for module, target in imports()
        }

        for module in modules():
            assert module in entry | imported, module.name
