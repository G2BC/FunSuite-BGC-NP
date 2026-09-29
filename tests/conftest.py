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

import os
from pathlib import Path

import pytest

from funsuite_bgc_np.starfish import REQUIRED_STARFISH_ASSETS
from funsuite_bgc_np.step2_structure_predictor import STACHELHAUS_NN_DIR_VAR

_NON_UNIT_TIERS = ("heuristic", "integration")
#: Where this host's ``funsuite setup`` put the Stachelhaus-NN table, if the variable names it.
_HOST_STACHELHAUS_NN_DIR = os.environ.get(STACHELHAUS_NN_DIR_VAR)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if not any(item.get_closest_marker(tier) for tier in _NON_UNIT_TIERS):
            item.add_marker(pytest.mark.unit)


#: Columns of MASPR's ``adomain_context_training_data.tsv``, the Stachelhaus-NN reference table.
STACHELHAUS_COLUMNS = (
    "adomain_sequence", "large_cluster", "small_cluster", "substrate", "substrate_smiles",
    "stachelhaus_indices", "stachelhaus_code", "signature", "domain", "kingdom", "phylum", "order",
    "has_context", "has_cstarter", "cdomain_left", "cdomain_right", "has_epimerization",
    "has_cyclization", "is_cal", "has_kr", "has_x",
)
#: Synthetic ``(stachelhaus_code, substrate)`` rows, not upstream records: the real table is
#: downloaded by ``funsuite setup`` (T72) and MASPR declares no licence, so no part of it is stored.
STACHELHAUS_SYNTHETIC_ROWS = (
    ("DGWTGAILSK", "Phe"),
    ("DAWTIAAVCK", "Leu"),
    ("DVWHVSLVDK", "Val"),
)


def _stachelhaus_table_text(rows=STACHELHAUS_SYNTHETIC_ROWS) -> str:
    """A 21-column table in the upstream layout holding ``rows`` (every other field ``x``)."""
    lines = ["\t".join(STACHELHAUS_COLUMNS)]
    for code, substrate in rows:
        fields = dict.fromkeys(STACHELHAUS_COLUMNS, "x") | {"stachelhaus_code": code, "substrate": substrate}
        lines.append("\t".join(fields[c] for c in STACHELHAUS_COLUMNS))
    return "\n".join(lines) + "\n"


@pytest.fixture
def stachelhaus_table():
    """Builder of reference tables in the upstream layout: ``stachelhaus_table(rows=...) -> str``."""
    return _stachelhaus_table_text


@pytest.fixture(scope="session")
def synthetic_stachelhaus_dir(tmp_path_factory) -> Path:
    """Directory holding a synthetic ``adomain_context_training_data.tsv`` (see above)."""
    directory = tmp_path_factory.mktemp("stachelhaus_nn")
    (directory / "adomain_context_training_data.tsv").write_text(_stachelhaus_table_text(), encoding="utf-8")
    return directory


@pytest.fixture(autouse=True)
def _synthetic_stachelhaus_table(monkeypatch: pytest.MonkeyPatch, synthetic_stachelhaus_dir: Path) -> None:
    """Every test's Stachelhaus-NN matcher reads the synthetic table above, in every tier.

    Tests run it on synthetic domains; none needs the downloaded table except
    ``host_stachelhaus_table``'s. Its checksum is not the pinned one, so
    ``check_tool_health("stachelhaus_nn")`` reports it not ready, as on a fresh checkout.
    """
    monkeypatch.setenv(STACHELHAUS_NN_DIR_VAR, str(synthetic_stachelhaus_dir))


@pytest.fixture
def host_stachelhaus_table(monkeypatch: pytest.MonkeyPatch) -> Path:
    """The table this host's ``funsuite setup`` downloaded (integration tests only); skips if absent."""
    from funsuite_bgc_np.step2_structure_predictor import stachelhaus_reference_tsv

    if _HOST_STACHELHAUS_NN_DIR:
        monkeypatch.setenv(STACHELHAUS_NN_DIR_VAR, _HOST_STACHELHAUS_NN_DIR)
    else:
        monkeypatch.delenv(STACHELHAUS_NN_DIR_VAR, raising=False)
    table = stachelhaus_reference_tsv()
    if not table.is_file():
        pytest.skip(f"{table} is not installed: run 'funsuite setup --tools stachelhaus_nn'")
    return table


@pytest.fixture(scope="session")
def synthetic_starfish_dir(tmp_path_factory) -> Path:
    """A starfish asset root whose ``db/`` holds placeholder files named like the two assets the
    chain reads (:data:`REQUIRED_STARFISH_ASSETS`), not the upstream profiles.

    The package ships no copy of them since T65 (AGPL-3.0; ``funsuite setup`` copies them from
    the upstream clone), and the unit tests mock every starfish command, so only their presence
    matters. Their sha256 is not the pinned one.
    """
    root = tmp_path_factory.mktemp("starfish_assets")
    (root / "db").mkdir()
    for name in REQUIRED_STARFISH_ASSETS:
        (root / "db" / name).write_text(f"placeholder for starfish db/{name}, not the upstream file\n", encoding="utf-8")
    return root


@pytest.fixture(autouse=True)
def _no_host_tool_envs(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path_factory, synthetic_starfish_dir: Path
):
    """Outside the integration tier, ignore what ``funsuite setup`` stored on this host.

    Setup stores the variables that locate the tool environments (``FUNSUITE_ANTISMASH_ENV``,
    ``FUNSUITE_MEME_DIR``, ...) in the root environment, and fills the antiSMASH database root.
    A unit test must behave as on a fresh checkout: the variables are cleared and the database
    root points at a directory that does not exist. Tests set them explicitly when they need them.
    The starfish asset root is the placeholder one above instead of ``~/.funsuite/starfish``.
    """
    if request.node.get_closest_marker("integration") is not None:
        return
    from funsuite_bgc_np.mining import ANTISMASH_DB_DIR_VAR
    from funsuite_bgc_np.setup_envs import TOOL_ENVS

    for spec in TOOL_ENVS.values():
        if spec.variable:
            monkeypatch.delenv(spec.variable, raising=False)
    monkeypatch.setenv(ANTISMASH_DB_DIR_VAR, str(tmp_path_factory.getbasetemp() / "no-antismash-databases"))
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(synthetic_starfish_dir))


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
