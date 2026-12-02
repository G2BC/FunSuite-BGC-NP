"""A fixture set up once for a module or a class sees the host as little as a unit test does.

pytest sets up such a fixture before the autouse fixtures of the test that first asks for it, so the isolation those
fixtures give each test (``tests/conftest.py``) did not reach it: a module fixture that ran BGC Annotate found the licensed
tool copies a developer had installed in ``third_party/`` and ran them. ``conftest.pytest_fixture_setup`` applies the same
isolation while such a fixture is made. These checks hold on any machine, with or without licensed copies installed.
"""

from __future__ import annotations

import os

import pytest

from funsuite_bgc_np import licensed_tools, provenance
from funsuite_bgc_np.tool_assets import third_party_dir

#: The home of the process, read when the module is imported (before any fixture changes it).
HOME_AT_IMPORT = os.environ.get("HOME")


def _seen() -> dict:
    return {
        "licensed_roots": {tool: licensed_tools.package_root(tool) for tool in ("signalp6", "phobius", "deeploc2", "targetp")},
        "home": os.environ.get("HOME"),
        "provenance": provenance.current_provenance().commit,
    }


@pytest.fixture(scope="module")
def seen_by_a_module_fixture() -> dict:
    return _seen()


@pytest.fixture(scope="class")
def seen_by_a_class_fixture() -> dict:
    return _seen()


class TestAClassFixture:
    def test_it_sees_no_licensed_copy_of_the_checkout(self, seen_by_a_class_fixture):
        for tool, root in seen_by_a_class_fixture["licensed_roots"].items():
            assert root.parent != third_party_dir(), tool


def test_a_module_fixture_sees_no_licensed_copy_of_the_checkout(seen_by_a_module_fixture):
    for tool, root in seen_by_a_module_fixture["licensed_roots"].items():
        assert root.parent != third_party_dir(), tool


def test_a_module_fixture_has_an_empty_home_of_its_own(seen_by_a_module_fixture):
    assert seen_by_a_module_fixture["home"] != HOME_AT_IMPORT
    assert seen_by_a_module_fixture["home"] != os.environ.get("HOME")  # and not the one this test was given


def test_a_module_fixture_reads_no_git_checkout(seen_by_a_module_fixture):
    assert seen_by_a_module_fixture["provenance"] == provenance.NOT_AVAILABLE


def test_the_isolation_is_lifted_once_the_fixture_is_made(seen_by_a_module_fixture):
    # the test's own isolation is in force here, not the fixture's: the redirected roots are another temporary directory
    assert licensed_tools.package_root("deeploc2") != seen_by_a_module_fixture["licensed_roots"]["deeploc2"]
