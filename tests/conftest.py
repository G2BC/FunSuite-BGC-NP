"""Test tiers of the FunSuite-BGC-NP suite (T60); the marks are registered in pyproject.toml.

* ``unit``: every test without another tier gets this mark here. It runs on a fresh checkout
  inside the root ``funsuite-bgc-np`` environment (``environment.yml``) with git and perl on
  PATH: no ``funsuite setup`` assets, no ``third_party/`` clones, no per-tool environment, no
  network, nothing under ``results/`` or ``data/``.
* ``heuristic``: the same requirements as ``unit``, for tests that pin a FunSuite heuristic
  (values carrying ``method: funsuite-heuristic:<name>``), so they stay apart from the tests
  of wrapped upstream tools.
* ``integration``: needs something the unit tier lacks (an upstream clone, weights or
  databases from ``funsuite setup``, a per-tool env such as RAIChU's, the network, real genomes
  or results, or an opt-in variable for a run of minutes). These tests keep their skip-guards,
  which name what is missing.

CI runs ``pytest -m "not integration"``. A skip in that selection would hide lost coverage
behind a green run, so a skip outside the integration tier is reported as a failure.
"""

from __future__ import annotations

import pytest

_NON_UNIT_TIERS = ("heuristic", "integration")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if not any(item.get_closest_marker(tier) for tier in _NON_UNIT_TIERS):
            item.add_marker(pytest.mark.unit)


@pytest.fixture(autouse=True)
def _no_host_tool_envs(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path_factory):
    """Outside the integration tier, ignore what ``funsuite setup`` stored on this host.

    Setup stores the variables that locate the tool environments (``FUNSUITE_ANTISMASH_ENV``,
    ``FUNSUITE_MEME_DIR``, ...) in the root environment, and fills the antiSMASH database root.
    A unit test must behave as on a fresh checkout: the variables are cleared and the database
    root points at a directory that does not exist. Tests set them explicitly when they need them.
    """
    if request.node.get_closest_marker("integration") is not None:
        return
    from funsuite_bgc_np.mining import ANTISMASH_DB_DIR_VAR
    from funsuite_bgc_np.setup_envs import TOOL_ENVS

    for spec in TOOL_ENVS.values():
        if spec.variable:
            monkeypatch.delenv(spec.variable, raising=False)
    monkeypatch.setenv(ANTISMASH_DB_DIR_VAR, str(tmp_path_factory.getbasetemp() / "no-antismash-databases"))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> pytest.TestReport:
    report = yield
    if report.skipped and not hasattr(report, "wasxfail") and item.get_closest_marker("integration") is None:
        reason = report.longrepr[2] if isinstance(report.longrepr, tuple) else str(report.longrepr)
        reason = reason.removeprefix("Skipped: ")
        report.outcome = "failed"
        report.longrepr = (
            f"{item.nodeid} skipped ({reason}), but only integration tests may skip: provide what it "
            "needs in the root environment or mark it @pytest.mark.integration (tests/conftest.py)"
        )
    return report
