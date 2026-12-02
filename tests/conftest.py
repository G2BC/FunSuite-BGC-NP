"""Test tiers of the FunSuite-BGC-NP suite (T60); the marks are registered in pyproject.toml.

* ``unit``: every test without another tier gets this mark here. It runs on a fresh checkout
  inside the root ``funsuite-bgc-np`` environment (``environment.yml``) with git and perl on
  PATH: no ``funsuite setup`` assets, no ``third_party/`` clones, no per-tool environment, no
  network, nothing under ``results/`` or ``data/``, and none of the variables the host exports
  for the package (every ``FUNSUITE_*`` variable and ``UNPREFIXED_HOST_VARIABLES``, T120).
* ``heuristic``: the same requirements as ``unit``, for tests that pin a FunSuite heuristic
  (values carrying ``method: funsuite-heuristic:<name>``), so they stay apart from the tests
  of wrapped upstream tools.
* ``integration``: needs something the unit tier lacks (an upstream clone, weights or
  databases from ``funsuite setup``, a per-tool env such as RAIChU's, the network, real genomes
  or results, or an opt-in variable for a run of minutes). These tests keep their skip-guards,
  which name what is missing. The Af293 ones read a real results tree
  (``FUNSUITE_AF293_RESULTS``, ``test_af293_regression.py``, T449) or the RefSeq GFF3
  (``FUNSUITE_AF293_GFF3``): ``tests/fixtures/af293/README.md``.

CI runs ``pytest -m "not integration"``. A skip in that selection would hide lost coverage
behind a green run, so a skip outside the integration tier is reported as a failure.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

import pytest

from funsuite_bgc_np.starfish import REQUIRED_STARFISH_ASSETS
from funsuite_bgc_np.chemical_structure import STACHELHAUS_NN_DIR_VAR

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
def _synthetic_stachelhaus_table(
    monkeypatch: pytest.MonkeyPatch, synthetic_stachelhaus_dir: Path, _no_host_tool_envs: None
) -> None:
    """Every test's Stachelhaus-NN matcher reads the synthetic table above, in every tier.

    Tests run it on synthetic domains; none needs the downloaded table except
    ``host_stachelhaus_table``'s. Its checksum is not the pinned one, so
    ``check_tool_health("stachelhaus_nn")`` reports it not ready, as on a fresh checkout.
    It depends on ``_no_host_tool_envs`` so that the host variables are cleared first (autouse
    fixtures otherwise run in name order, which this must not rely on).
    """
    monkeypatch.setenv(STACHELHAUS_NN_DIR_VAR, str(synthetic_stachelhaus_dir))


@pytest.fixture(scope="session")
def synthetic_enzyme_dir(tmp_path_factory) -> Path:
    """Directory holding a synthetic ENZYME release (``tests/enzyme_testkit.py``: ``enzyme.dat`` and ``enzclass.txt``)."""
    from enzyme_testkit import write_release

    return write_release(tmp_path_factory.mktemp("enzyme"))


@pytest.fixture(autouse=True)
def _synthetic_enzyme_release(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, synthetic_enzyme_dir: Path, _no_host_tool_envs: None
) -> None:
    """The annotators whose rows carry EC numbers (T489) check them against the ENZYME release ``funsuite setup --tools enzyme``
    installs; a unit test has none, so every test of the runner reads the synthetic release above (as every test reads the
    synthetic Stachelhaus table), in every tier but ``integration``, which keeps the host's. Its sha256 is not the pinned one, so
    ``check_tool_health("enzyme")`` reports it not ready unless the test installs its own (``enzyme_testkit.install_for_unit_tests``)."""
    if request.node.get_closest_marker("integration") is not None:
        return
    monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(synthetic_enzyme_dir))


@pytest.fixture(scope="session")
def synthetic_taxonomy_dir(tmp_path_factory) -> Path:
    """Directory holding a synthetic NCBI taxonomy index (``tests/taxon_testkit.py``: invented ``Fict...`` taxa in NCBI's line format)."""
    from taxon_testkit import write_taxonomy

    return write_taxonomy(tmp_path_factory.mktemp("taxdump"))


@pytest.fixture(autouse=True)
def _synthetic_taxonomy(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, synthetic_taxonomy_dir: Path, _no_host_tool_envs: None
) -> None:
    """``reference_homology`` gives every reference hit its taxon relation to the genome (T437) from the NCBI taxonomy index ``funsuite setup
    --tools taxdump`` installs; a unit test has none, so every test reads the small synthetic index above, in every tier but ``integration``,
    which keeps the host's. It is not the pinned archive's, so ``check_tool_health("taxdump")`` reports it not ready unless the test says
    otherwise."""
    if request.node.get_closest_marker("integration") is not None:
        return
    monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(synthetic_taxonomy_dir))


@pytest.fixture(scope="session")
def synthetic_curated_bgc_dir(tmp_path_factory) -> Path:
    """Directory holding a small synthetic curated FunBGCs table (``tests/curated_funbgcs_testkit.py``: the entries of the ``reference_homology`` fixture's FunBGCs proteins)."""
    from curated_funbgcs_testkit import write_table

    return write_table(tmp_path_factory.mktemp("curated_bgc"))


@pytest.fixture(autouse=True)
def _synthetic_curated_funbgcs(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, synthetic_curated_bgc_dir: Path, _no_host_tool_envs: None
) -> None:
    """``reference_homology`` makes each BGC's similarity to the entries of FunBGCs (T598) from the curated FunBGCs table ``funsuite setup --tools curated_bgc``
    installs; a unit test has none, so every test of the runner reads the small synthetic table above, in every tier but ``integration``, which keeps the host's. It
    has no manifest, so ``check_tool_health("curated_bgc")`` reports it not ready unless the test says otherwise."""
    if request.node.get_closest_marker("integration") is not None:
        return
    monkeypatch.setenv("FUNSUITE_CURATED_BGC_DIR", str(synthetic_curated_bgc_dir))


@pytest.fixture(scope="session")
def synthetic_go_dir(tmp_path_factory) -> Path:
    """Directory holding a small Gene Ontology release (``tests/go_testkit.py``: 160 verbatim stanzas of the pinned ``go-basic.obo``)
    and the manifest the installer writes."""
    from go_testkit import write_release

    root = write_release(tmp_path_factory.mktemp("go"))
    (root / "manifest.json").write_text('{"tool": "go", "release": "2026-08-05", "data_version": "releases/2026-07-26"}', encoding="utf-8")
    return root


@pytest.fixture(autouse=True)
def _synthetic_go_release(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, synthetic_go_dir: Path, _no_host_tool_envs: None
) -> None:
    """The annotators whose rows carry GO terms (T483) check them against the Gene Ontology release ``funsuite setup --tools go``
    installs; a unit test has none, so every test reads the small release above (as every test reads the synthetic ENZYME release),
    in every tier but ``integration``, which keeps the host's. Its sha256 is not the pinned one, so ``check_tool_health("go")``
    reports it not ready unless the test installs its own (``go_testkit.install_for_unit_tests``)."""
    if request.node.get_closest_marker("integration") is not None:
        return
    monkeypatch.setenv("FUNSUITE_GO_DIR", str(synthetic_go_dir))


@pytest.fixture
def corefinder_stand_in(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """A stand-in for the BGC-Finder process of CoreFinder (``tests/corefinder_testkit.py``, T614): CoreFinder runs over the cluster GenBank of a BGC a detector called, when asked for
    (T823: never forced on with Gene Prediction), so a test that consolidates a Gene Prediction input and asks for it needs it (``pytestmark = pytest.mark.usefixtures("corefinder_stand_in")`` for a module). The real consolidation,
    export, checks, summary and integration run; only the process and the asset and package checks are replaced. Returns what it was asked (``commands``,
    ``inputs``) and its ``product`` / ``labels`` to change."""
    from corefinder_testkit import install_corefinder_stand_in

    return install_corefinder_stand_in(monkeypatch, tmp_path)


@pytest.fixture
def starfish_stand_in(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory):
    """The starfish chain of Gene Prediction, stood in for (``tests/starfish_step0_testkit.py``, T569): since T628 (board decision 72) Gene Prediction always runs starfish's six gene families, so a test that runs
    ``funsuite gene-prediction`` or the web job's Gene Prediction asks for it (``pytestmark = pytest.mark.usefixtures("starfish_stand_in")`` for a module). The pre-flight is a no-op and the family
    finder runs its real code with the chain's commands answered by the stand-in (patched for the length of that one call only, so nothing else in the command sees it): every binary is
    "on PATH", every asset of ``db/`` is there and no locus is found in any family. Returns the stand-in (``found`` to change what it finds, ``chain`` for the commands)."""
    from starfish_step0_testkit import FakeStarfish, starfish_chain

    from funsuite_bgc_np import cli
    from funsuite_bgc_np.server import pipeline_runner

    fake = FakeStarfish()
    assets = tmp_path_factory.mktemp("starfish_assets")
    real = cli.run_starfish_families

    def run_with_the_chain(*args, **kwargs):
        with starfish_chain(fake, assets, monkeypatch):
            return real(*args, **kwargs)

    monkeypatch.setattr(cli, "run_starfish_families", run_with_the_chain)
    monkeypatch.setattr(cli, "verify_starfish_dependencies", lambda families=False: None)
    monkeypatch.setattr(pipeline_runner, "verify_starfish_dependencies", lambda families=False: None)
    return fake


@pytest.fixture
def host_stachelhaus_table(monkeypatch: pytest.MonkeyPatch) -> Path:
    """The table this host's ``funsuite setup`` downloaded (integration tests only); skips if absent."""
    from funsuite_bgc_np.chemical_structure import stachelhaus_reference_tsv

    if _HOST_STACHELHAUS_NN_DIR:
        monkeypatch.setenv(STACHELHAUS_NN_DIR_VAR, _HOST_STACHELHAUS_NN_DIR)
    else:
        monkeypatch.delenv(STACHELHAUS_NN_DIR_VAR, raising=False)
    table = stachelhaus_reference_tsv()
    if not table.is_file():
        pytest.skip(f"{table} is not installed: run 'funsuite setup --tools stachelhaus_nn'")
    return table


#: The real InterProScan 6 run of the SMIPS fixture (T80). Its TSV and tables are git-ignored and
#: stay untracked on purpose (T121): the reduced TSV carries PROSITE patterns (CC BY-NC-ND 4.0) and
#: SMART matches (academic use), which an AGPL repository must not redistribute. A fresh checkout
#: therefore lacks them, and every test that reads them is an integration test.
INTERPROSCAN6_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "smips" / "interproscan6"
INTERPROSCAN6_UNTRACKED_FILES = (
    "proteins.fasta.tsv",
    "proteins.fasta.tsv.anchor_gene_domains.csv",
    "proteins.fasta.tsv.anchor_genes.csv",
    "annotation.tsv",
)


@pytest.fixture
def interproscan6_fixture() -> Path:
    """The ``smips/interproscan6`` fixture directory (integration tests only); skips naming the
    untracked files it lacks, so a run on a host that has them is the only one that counts."""
    missing = [name for name in INTERPROSCAN6_UNTRACKED_FILES if not (INTERPROSCAN6_FIXTURE_DIR / name).is_file()]
    if missing:
        readme = (INTERPROSCAN6_FIXTURE_DIR / "README.md").relative_to(Path(__file__).parents[1])
        pytest.skip(
            f"tests/fixtures/smips/interproscan6 lacks the untracked file(s) {', '.join(missing)}: they are "
            f"not tracked (PROSITE and SMART terms); regenerate them with `funsuite smips`, see {readme}"
        )
    return INTERPROSCAN6_FIXTURE_DIR


@pytest.fixture(scope="session")
def synthetic_starfish_dir(tmp_path_factory) -> Path:
    """A starfish asset root whose ``db/`` holds placeholder files named like the two assets the
    chain reads (:data:`REQUIRED_STARFISH_ASSETS`), not the upstream profiles.

    The package ships no copy of them since T65 (AGPL-3.0; ``funsuite setup`` copies them from
    the upstream clone), and the unit tests mock every starfish command, so only their presence
    matters. Their sha256 is not the pinned one.
    """
    return _starfish_placeholder_root(tmp_path_factory)


_STARFISH_PLACEHOLDER_ROOTS: dict[int, Path] = {}


def _starfish_placeholder_root(tmp_path_factory) -> Path:
    """The one placeholder starfish root of this session (see ``synthetic_starfish_dir``)."""
    key = id(tmp_path_factory)
    if key not in _STARFISH_PLACEHOLDER_ROOTS:
        root = tmp_path_factory.mktemp("starfish_assets")
        (root / "db").mkdir()
        for name in REQUIRED_STARFISH_ASSETS:
            (root / "db" / name).write_text(f"placeholder for starfish db/{name}, not the upstream file\n", encoding="utf-8")
        _STARFISH_PLACEHOLDER_ROOTS[key] = root
    return _STARFISH_PLACEHOLDER_ROOTS[key]


#: Every variable of the package starts with this prefix (tool environments ``FUNSUITE_<TOOL>_ENV``,
#: asset roots ``FUNSUITE_<TOOL>_DIR``, the Pfam and BiG-SCAPE reference paths, ...), so the unit
#: tier clears whatever of that shape the host exports instead of a list of names: a variable added
#: or renamed later is covered without touching this file (T120).
HOST_VARIABLE_PREFIX = "FUNSUITE_"
#: The variables the package reads that do not start with the prefix and name an asset, a tool or a
#: model cache. The one list to extend for a new such name; ``test_host_environment.py`` scans
#: ``src/`` and ``workflow/`` and fails for a variable read there that is in neither this tuple nor
#: its own list of variables that are not locations.
UNPREFIXED_HOST_VARIABLES = (
    "PFAM_PATH",  # bigscape.PFAM_PATH_VARIABLES (also imported below)
    "MIBIG_DB_DIR",  # mibig_blast.py: the MIBiG DIAMOND database directory
    "AUGUSTUS_CONFIG_PATH",  # fbgm.py: the Augustus config tree
    "FBGM_SCRIPT",  # fbgm.py: an f-BGM script other than the clone's
    "COREFINDER_SCRIPT",  # corefinder.py: a CoreFinder script other than the clone's
    "TORCH_HOME",  # maspr.py, bgc_mac_map.py: where the ESM-2 weights are looked for
    "XDG_CACHE_HOME",  # the same lookup, when TORCH_HOME is unset
    "DOCKER_HOST",  # cassis.py: the daemon `docker info` reaches; named in the remedy of a failed probe
    "EGGNOG_DATA_DIR",  # eggnog.py: eggNOG-mapper's own data directory, dropped from every run (FunSuite names --data_dir)
    "EGGNOG_DATA_ROOT",  # eggnog.py: eggNOG-mapper's backend root, dropped from every run likewise
    "EGGNOG_SELFTEST_URL",  # eggnog.py: where eggNOG-mapper's --selftest downloads from, dropped from every run likewise
    "NCBI_API_KEY",  # gene_prediction/ncbi_fetch.py: the key NCBI's own tools read, sent when FUNSUITE_NCBI_API_KEY is unset (T564)
)


def host_variables_to_clear(environ: Mapping[str, str] | None = None) -> list[str]:
    """The names, set in ``environ`` (default: the process's), that an environment-independent test
    must not see: every ``FUNSUITE_*`` variable and :data:`UNPREFIXED_HOST_VARIABLES`, plus the
    Pfam variables of :mod:`bigscape` and its reference-directory variable and the retired name
    of that one (T130, which the package refuses when set), whatever they are called."""
    from funsuite_bgc_np.bigscape import PFAM_PATH_VARIABLES, REFERENCE_DIR_VARIABLE, RETIRED_REFERENCE_VARIABLE

    environ = os.environ if environ is None else environ
    named = {*UNPREFIXED_HOST_VARIABLES, *PFAM_PATH_VARIABLES, REFERENCE_DIR_VARIABLE, RETIRED_REFERENCE_VARIABLE}
    return sorted(name for name in environ if name.startswith(HOST_VARIABLE_PREFIX) or name in named)


@pytest.fixture
def clear_host_variables():
    """``clear_host_variables(monkeypatch) -> list[str]``: what ``_no_host_tool_envs`` does, for
    the tests of that policy (``test_host_environment.py``)."""

    def clear(monkeypatch: pytest.MonkeyPatch) -> list[str]:
        cleared = host_variables_to_clear()
        for name in cleared:
            monkeypatch.delenv(name, raising=False)
        return cleared

    return clear


@pytest.fixture
def unprefixed_host_variables() -> tuple[str, ...]:
    """:data:`UNPREFIXED_HOST_VARIABLES`, for ``test_host_environment.py``."""
    return UNPREFIXED_HOST_VARIABLES


@pytest.fixture(autouse=True)
def _no_host_tool_envs(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory,
    synthetic_starfish_dir: Path,
    clear_host_variables,
) -> None:
    """Outside the integration tier, ignore what this host exports for the package (T60, T120).

    ``funsuite setup`` stores the variables that locate the tool environments
    (``FUNSUITE_ANTISMASH_ENV``, ``FUNSUITE_MEME_DIR``, ...) in the root environment, and a
    developer may export others: an asset root (``FUNSUITE_<TOOL>_DIR``), the Pfam and BiG-SCAPE
    reference paths that T99 made strict (``FUNSUITE_PFAM_PATH``, ``PFAM_PATH``,
    ``FUNSUITE_BIGSCAPE_REFERENCE_DIR``, and its retired name ``FUNSUITE_BIGSCAPE_MIBIG``, which T130
    refuses), ``FUNSUITE_MIBIG_DIR``, ... A unit test must behave as on a fresh
    checkout, so every variable of :func:`host_variables_to_clear` is removed, the state file of the
    conda environment (its stored variables) is redirected to a missing one and the antiSMASH
    database root points at a directory that does not exist. Tests set what they need explicitly.
    The starfish asset root is the placeholder one above instead of ``~/.funsuite/starfish``.
    Integration tests keep the host's values.
    """
    if request.node.get_closest_marker("integration") is not None:
        return
    clear_host_variables(monkeypatch)
    _hide_host_tool_state(monkeypatch, tmp_path_factory, synthetic_starfish_dir)


def _hide_host_tool_state(monkeypatch: pytest.MonkeyPatch, tmp_path_factory, starfish_dir: Path) -> None:
    """What ``_no_host_tool_envs`` does once the host variables are cleared."""
    from funsuite_bgc_np.mining import ANTISMASH_DB_DIR_VAR
    from funsuite_bgc_np.tool_assets import asset_dir_variable

    # What `funsuite setup` stored in the running conda environment (conda-meta/state) is host
    # state too: messages and the startup warning read it, so it is redirected to a missing file.
    monkeypatch.setattr(
        "funsuite_bgc_np.tool_envs.conda_state_file",
        lambda prefix=None: tmp_path_factory.getbasetemp() / "no-conda-state",
    )
    monkeypatch.setenv(ANTISMASH_DB_DIR_VAR, str(tmp_path_factory.getbasetemp() / "no-antismash-databases"))
    monkeypatch.setenv(asset_dir_variable("starfish"), str(starfish_dir))
    # The licensed packages (T293) are copies the user installed into this checkout's third_party/: a unit
    # test sees them as on a fresh checkout, not installed. A test that names a directory (FUNSUITE_<TOOL>_DIR)
    # or moves the asset bases (tool_assets.third_party_dir) gets its own location, unchanged.
    from funsuite_bgc_np import licensed_tools
    from funsuite_bgc_np.tool_assets import third_party_dir

    checkout_third_party = third_party_dir()
    installed_root = licensed_tools.package_root
    # one directory for each test (T668): setup records the user's choice for a licensed tool in its asset root, and a record left by one test
    # must not decide the next
    fresh = tmp_path_factory.mktemp("no-licensed-packages")
    monkeypatch.setattr(
        licensed_tools,
        "package_root",
        lambda tool: fresh / tool if installed_root(tool).parent == checkout_third_party else installed_root(tool),
    )


@pytest.fixture(autouse=True)
def _fresh_tree_layout(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The layout of a tree a test leaves empty is the test's own choice (T623): layout 2, as a fresh run writes it, for a test marked ``layout2``, layout 1 for the
    others (they were written for it and test the tools, not the layout). Neither changes how an existing tree is read or written."""
    from funsuite_bgc_np import results_layout

    monkeypatch.setattr(results_layout, "FRESH_TREE_LAYOUT", 2 if request.node.get_closest_marker("layout2") is not None else 1)


@pytest.fixture(autouse=True)
def _hermetic_home(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path_factory, _no_host_tool_envs: None
) -> None:
    """Outside the integration tier, ``~`` is an empty directory of the test's own (T449a, audit C17).

    ``~/.funsuite`` holds the REST caches (``classyfire.default_cache_dir()``, ``deeppk``), the
    per-user asset roots (``tool_assets.home_assets_dir``) and the BGC-MAC fallback, and ``~/.cache/torch``
    is where the ESM-2 weights are looked for: a unit test must neither read the developer's copy of
    them (the result would depend on the host) nor write there (a run would leave files in the home
    of whoever ran it). ``HOME`` / ``USERPROFILE`` point at a fresh directory, which every
    ``Path.home()`` / ``expanduser()`` follows (``tool_assets.home_assets_dir`` is not patched: the
    tests of ``bigscape`` and ``starfish`` replace ``Path.home`` or that function themselves, and a
    second patch under theirs would defeat them). A test that wants another home sets it itself.
    Integration tests keep the host's home.
    """
    if request.node.get_closest_marker("integration") is not None:
        return
    _empty_home(monkeypatch, tmp_path_factory)


def _empty_home(monkeypatch: pytest.MonkeyPatch, tmp_path_factory) -> None:
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))


@pytest.fixture(autouse=True)
def _mibig_references_installed(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """BiG-SCAPE's MIBiG reference set is a ``funsuite setup`` asset (T451): a unit test has none, so the pre-flight's answer
    (``bigscape.mibig_references_problem``) is "installed" unless the test is about that check itself
    (``@pytest.mark.real_mibig_check``), which sets up its own small set. Integration tests keep the host's.
    """
    if request.node.get_closest_marker("integration") is not None or request.node.get_closest_marker("real_mibig_check"):
        return
    _mibig_references_answer_installed(monkeypatch)


def _mibig_references_answer_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("funsuite_bgc_np.bigscape.mibig_references_problem", lambda *args, **kwargs: None)


@pytest.fixture(autouse=True)
def _no_host_container_engine_facts(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """What the host's container engine says of itself (T482: its memory, its architecture, the platform of an image) and what a native run reads
    of the host (T657: its memory) is not read by a unit test: a developer's Docker Desktop (7.75 GiB here, an arm64 VM running amd64 images emulated) would change
    the run records and the memory pre-flight of every test that reaches ``interproscan.run_interproscan_on_proteins`` or
    ``check_interproscan``, and each probe is a ``docker`` call. Each answers "not reported" (``None``) unless the test sets
    the one it is about (``monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", ...)``). Integration tests
    keep the host's."""
    if request.node.get_closest_marker("integration") is not None:
        return
    _no_container_engine_facts(monkeypatch)


def _no_container_engine_facts(monkeypatch: pytest.MonkeyPatch) -> None:
    for probe in ("engine_memory_bytes", "engine_architecture", "engine_cpus", "host_memory"):  # host_memory: the native route's counterpart (T657)
        monkeypatch.setattr(f"funsuite_bgc_np.interproscan.{probe}", lambda *args, **kwargs: None)
    monkeypatch.setattr("funsuite_bgc_np.interproscan.image_platform", lambda *args, **kwargs: None)


@pytest.fixture(autouse=True)
def _targetp_starts_by_its_path(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """TargetP's route (T706) is the host's: native on Linux x86-64, a container elsewhere (macOS). A unit test runs a stand-in program and
    never a container, so it starts it by its path whatever machine the suite runs on; the tests of the container route set
    ``targetp.host_route`` and a stand-in engine themselves. Integration tests keep the host's."""
    if request.node.get_closest_marker("integration") is not None:
        return
    _targetp_by_its_path(monkeypatch)


def _targetp_by_its_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("funsuite_bgc_np.targetp.host_route", lambda: "native")


@pytest.fixture(autouse=True)
def _no_host_git_provenance(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The code a run records (T645: ``provenance.current_provenance``, the commit of the checkout the package is imported from) is not read from the host by a unit
    test: the unit tier runs on a checkout, on a git-less copy of it and in a worktree, and a test's output must not depend on which, nor on whether the tree was dirty
    (the reporter prints a line for one). It answers "not available" (the git-less case) unless the test patches it with the answer it is about
    (``monkeypatch.setattr("funsuite_bgc_np.provenance.current_provenance", lambda: ...)``); the module's own tests call ``read_provenance`` on a repository
    they make. Integration tests keep the host's."""
    if request.node.get_closest_marker("integration") is not None:
        return
    _no_git_provenance(monkeypatch)


def _no_git_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    from funsuite_bgc_np import __version__, provenance

    unavailable = provenance.Provenance(
        provenance.NOT_AVAILABLE, None, None, __version__, provenance.NOT_AVAILABLE, "unit tests do not read the git checkout they run from"
    )
    monkeypatch.setattr(provenance, "current_provenance", lambda: unavailable)


@pytest.fixture(autouse=True)
def _no_inherited_preflight() -> None:
    """What the pre-flight verified in this process (T745: ``toolchain.note_verified``) is stamped in the next step report; a test starts from nothing and leaves nothing for the next."""
    from funsuite_bgc_np import toolchain

    toolchain.reset()
    yield
    toolchain.reset()


#: The test whose setup is running: a fixture of a broader scope is set up for the first test that asks for it.
_ITEM_BEING_SET_UP: list[pytest.Item] = []
_TESTS_DIR = Path(__file__).resolve().parent


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    _ITEM_BEING_SET_UP[:] = [item]


def isolate_from_host(monkeypatch: pytest.MonkeyPatch, tmp_path_factory, *, real_mibig_check: bool = False) -> None:
    """Everything the autouse fixtures above do for one unit test, in one call."""
    for name in host_variables_to_clear():
        monkeypatch.delenv(name, raising=False)
    _hide_host_tool_state(monkeypatch, tmp_path_factory, _starfish_placeholder_root(tmp_path_factory))
    _empty_home(monkeypatch, tmp_path_factory)
    if not real_mibig_check:
        _mibig_references_answer_installed(monkeypatch)
    _no_container_engine_facts(monkeypatch)
    _targetp_by_its_path(monkeypatch)
    _no_git_provenance(monkeypatch)


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(fixturedef: pytest.FixtureDef, request: pytest.FixtureRequest):
    """A fixture of the tests with a scope broader than one test is set up before the autouse fixtures of the test that first asks
    for it, so it would see the host: the licensed tool copies in ``third_party/``, the variables ``funsuite setup`` stored, the
    developer's home. For a unit test it is set up under the same isolation (:func:`isolate_from_host`), which is lifted again once
    the fixture's value is made; for an integration test it sees the host, as that test does."""
    item = _ITEM_BEING_SET_UP[0] if _ITEM_BEING_SET_UP else None
    code = getattr(fixturedef.func, "__code__", None)
    defined_here = code is not None and _TESTS_DIR in Path(code.co_filename).resolve().parents
    if (
        fixturedef.scope == "function"
        or not defined_here
        or item is None
        or item.get_closest_marker("integration") is not None
    ):
        return (yield)
    tmp_path_factory = request.getfixturevalue("tmp_path_factory")
    with pytest.MonkeyPatch.context() as monkeypatch:
        isolate_from_host(monkeypatch, tmp_path_factory, real_mibig_check=item.get_closest_marker("real_mibig_check") is not None)
        return (yield)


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
