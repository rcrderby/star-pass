#!/usr/bin/env python3
""" Tests that the contract package does not import the API service.

    The command line client's local mode uses the contract package
    without the API service.

    These tests use a new process, because the test process has already
    imported the API service.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Local
from _importing import imported_modules

# Constants
# The modules that the contract package must not import.
SERVER_MODULES = ('fastapi', 'starlette', 'uvicorn')


class TestWhatTheContractDragsIn:
    def test_the_shapes_do_not_import_the_web_framework(self) -> None:
        loaded = imported_modules(statement='import star_pass_contract')

        assert not set(loaded) & set(SERVER_MODULES)

    def test_the_shapes_are_usable_on_their_own(self) -> None:
        # Check that the package's name is correct.
        loaded = imported_modules(
            statement=(
                'from star_pass_contract import to_run_view, RunView\n'
                'assert to_run_view is not None and RunView is not None'
            )
        )

        assert 'star_pass_contract' in loaded
        assert 'pydantic' in loaded

    def test_the_service_package_does_import_it(self) -> None:
        # Check that the API service does import these modules.
        loaded = imported_modules(statement='import star_pass_api')

        assert 'fastapi' in loaded
