"""The unit tier ignores what the host exports for the package (T120).

``conftest.py`` (``_no_host_tool_envs``) removes every ``FUNSUITE_*`` variable and the few
unprefixed names of ``UNPREFIXED_HOST_VARIABLES`` before each test outside the integration tier.
Since T99 a wrong ``FUNSUITE_PFAM_PATH`` / ``PFAM_PATH`` / ``FUNSUITE_BIGSCAPE_REFERENCE_DIR`` is a
hard failure, since T130 so is ``FUNSUITE_BIGSCAPE_MIBIG`` (the retired name of the last one, refused
whatever it holds), and every asset root (T89, T73) is strict too, so a variable exported in a
developer's shell would otherwise break tests that assert the fresh-checkout behaviour.

These tests pin that policy: a test starts without any host variable, the clearing does not depend
on a list for the ``FUNSUITE_`` names, and a variable the package starts reading later that the
clearing does not know is reported here instead of failing on one developer's machine.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
#: The tree the scan reads: the package and the Snakemake scripts. ``workflow/Snakefile`` only sets
#: ``FUNSUITE_*`` variables for the run; nothing under ``workflow/rules`` reads one.
SCANNED_ROOTS = ("src", "workflow")
HOSTILE = "/nonexistent-host-value"

#: Variables the package reads that are not a location of an asset, a tool or a database, and so
#: stay as the host has them; the reason for each. A new unprefixed name read in ``src/`` or
#: ``workflow/`` goes either here or in ``UNPREFIXED_HOST_VARIABLES`` (``conftest.py``).
NOT_LOCATIONS = {
    "PATH": "the search path of every subprocess (the wrappers prepend an environment's bin/ to it)",
    "CONDA_PREFIX": "names the environment this session runs in (workflow/scripts/adapters/base.py)",
    "CONDA_DEFAULT_ENV": "names the environment this session runs in (workflow/scripts/adapters/base.py)",
    "CONDA_EXE": "the conda binary `funsuite setup` drives (setup_envs.py); tests never install",
    "CONDA_SUBDIR": "the conda platform (`osx-64` under Rosetta 2), which names the pin of a spec (setup_envs.native_subdir, T450); a platform, not a location, and the pin tests patch it",
    "CPATH": "the compiler's include path: a post-deploy script that compiles perl modules on Linux gets a one-line header put in front of what the host had (setup_envs.perl_xs_build_environment, T658)",
}


def _is_environ(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "environ") or (
        isinstance(node, ast.Name) and node.id == "environ"
    )


def _literal(node: ast.AST) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _variable_reads(tree: ast.AST):
    """The literal names a module reads from the environment.

    ``os.environ.get("X")``, ``os.environ["X"]`` (load), ``os.getenv("X")``, ``"X" in os.environ``,
    and the strings of a module constant called ``*_VAR`` / ``*_VARIABLE`` / ``*_VARIABLES``, which
    is how the package names the variables it looks up through a helper (``bigscape``'s
    ``PFAM_PATH_VARIABLES``, ``ANTISMASH_ENV_VAR``, ...). Writes are not reads: ``MPLBACKEND`` is set,
    never read.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args:
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in ("get", "pop") and _is_environ(func.value):
                yield _literal(node.args[0])
            elif (isinstance(func, ast.Attribute) and func.attr == "getenv") or (
                isinstance(func, ast.Name) and func.id == "getenv"
            ):
                yield _literal(node.args[0])
        elif isinstance(node, ast.Subscript) and _is_environ(node.value) and isinstance(node.ctx, ast.Load):
            yield _literal(node.slice)
        elif isinstance(node, ast.Compare) and any(_is_environ(c) for c in node.comparators):
            yield _literal(node.left)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and re.search(r"_VAR(?:IABLES?)?$", t.id) for t in targets):
                for sub in ast.walk(node.value):
                    value = _literal(sub)
                    if value is not None and re.fullmatch(r"[A-Z][A-Z0-9_]+", value):
                        yield value


def package_variable_reads() -> dict[str, set[str]]:
    """``{name: {files reading it}}`` for the whole scanned tree."""
    found: dict[str, set[str]] = {}
    for root in SCANNED_ROOTS:
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            for name in _variable_reads(ast.parse(path.read_text(encoding="utf-8"))):
                if name:
                    found.setdefault(name, set()).add(str(path.relative_to(REPO_ROOT)))
    return found


def test_a_unit_test_starts_without_any_host_variable(unprefixed_host_variables):
    """Whatever this host exports, the test sees none of it (only the five the fixtures set).

    This is the check that fails when a shell exports ``FUNSUITE_PFAM_PATH=/nonexistent`` and the
    autouse fixture does not clear it; it is vacuous on a clean shell, so run the tier once with
    hostile values exported to see it work (T120).
    """
    from funsuite_bgc_np.mining import ANTISMASH_DB_DIR_VAR
    from funsuite_bgc_np.chemical_structure import STACHELHAUS_NN_DIR_VAR
    from funsuite_bgc_np.tool_assets import asset_dir_variable

    # the synthetic ENZYME release (T489) is the fourth and the small Gene Ontology release (T483) the fifth: the annotators that
    # carry EC numbers or GO terms read them in every unit test
    set_by_fixtures = {
        ANTISMASH_DB_DIR_VAR,
        STACHELHAUS_NN_DIR_VAR,
        asset_dir_variable("starfish"),
        asset_dir_variable("enzyme"),
        asset_dir_variable("go"),
        asset_dir_variable("taxdump"),  # the synthetic NCBI taxonomy (T437): reference_homology reads it in every unit test
        asset_dir_variable("curated_bgc"),  # the synthetic curated FunBGCs table (T598): reference_homology reads it in every unit test
    }
    leaked = [n for n in os.environ if n.startswith("FUNSUITE_") and n not in set_by_fixtures]
    leaked += [n for n in unprefixed_host_variables if n in os.environ]
    assert leaked == [], f"host variables reached a unit test: {leaked} (tests/conftest.py, _no_host_tool_envs)"
    for name in set_by_fixtures:
        assert not os.environ[name].startswith(HOSTILE)


def test_the_clearing_needs_no_list_for_funsuite_variables(clear_host_variables, unprefixed_host_variables):
    """A ``FUNSUITE_*`` name nobody has written yet is cleared too; other variables are left alone."""
    hostile_names = [
        "FUNSUITE_A_FUTURE_ASSET_DIR",  # a variable added by a later card
        "FUNSUITE_BIGSCAPE_REFERENCE_DIR",  # T130's name
        "FUNSUITE_PFAM_PATH",
        "FUNSUITE_BIGSCAPE_MIBIG",  # T130's retired name: a host that still exports it must not trip the refusal
        "FUNSUITE_MIBIG_DIR",
        "FUNSUITE_STARFISH_DIR",
        "FUNSUITE_CHAMOIS_ENV",
        *unprefixed_host_variables,
    ]
    with pytest.MonkeyPatch.context() as mp:
        for name in hostile_names:
            mp.setenv(name, HOSTILE)
        mp.setenv("NOT_A_FUNSUITE_VARIABLE_DIR", "kept")
        path_before = os.environ["PATH"]

        cleared = clear_host_variables(mp)

        assert set(hostile_names) <= set(cleared)
        assert [n for n in hostile_names if n in os.environ] == []
        assert os.environ["NOT_A_FUNSUITE_VARIABLE_DIR"] == "kept"
        assert os.environ["PATH"] == path_before


def test_hostile_values_change_no_lookup_once_cleared(clear_host_variables, tmp_path, monkeypatch):
    """T99's strict lookups see a fresh checkout, not the value a shell exports."""
    from funsuite_bgc_np.bigscape import RetiredVariableError, find_bigscape_reference_dir, find_pfam_database

    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    for name in ("FUNSUITE_PFAM_PATH", "PFAM_PATH", "FUNSUITE_BIGSCAPE_REFERENCE_DIR", "FUNSUITE_BIGSCAPE_ENV"):
        monkeypatch.setenv(name, HOSTILE)
    with pytest.raises(FileNotFoundError, match="named by FUNSUITE_PFAM_PATH"):
        find_pfam_database()  # what the host's value would do without the clearing
    with pytest.raises(FileNotFoundError, match="named by FUNSUITE_BIGSCAPE_REFERENCE_DIR"):
        find_bigscape_reference_dir()
    monkeypatch.setenv("FUNSUITE_BIGSCAPE_MIBIG", HOSTILE)
    with pytest.raises(RetiredVariableError, match="FUNSUITE_BIGSCAPE_MIBIG is no longer read"):
        find_bigscape_reference_dir()  # a host that still exports the old name, without the clearing

    clear_host_variables(monkeypatch)
    monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(tmp_path / "no-antismash-databases"))  # no default Pfam either

    with pytest.raises(FileNotFoundError, match="not found on local disk") as pfam_error:
        find_pfam_database()
    assert HOSTILE not in str(pfam_error.value)
    assert find_bigscape_reference_dir() is None


def test_every_variable_of_the_package_carries_the_prefix_the_clearing_uses():
    """The generic clearing keys on the prefix: a tool env, an asset root and the two BiG-SCAPE
    paths must all have it (the unprefixed exceptions are the tuple in ``conftest.py``)."""
    from funsuite_bgc_np.bigscape import REFERENCE_DIR_VARIABLE, RETIRED_REFERENCE_VARIABLE
    from funsuite_bgc_np.setup_envs import TOOL_ENVS
    from funsuite_bgc_np.tool_assets import asset_dir_variable

    prefixed = [spec.variable for spec in TOOL_ENVS.values() if spec.variable]
    prefixed += [asset_dir_variable("any_tool"), REFERENCE_DIR_VARIABLE, RETIRED_REFERENCE_VARIABLE]
    assert [name for name in prefixed if not name.startswith("FUNSUITE_")] == []


def test_a_variable_the_package_reads_is_cleared_or_declared_not_a_location(unprefixed_host_variables):
    """A new unprefixed variable read in ``src/`` or ``workflow/`` must be a decision, not an accident.

    ``FUNSUITE_*`` names need no entry (cleared by prefix). Any other name read from the
    environment is either a location of an asset, tool, database or model cache, which belongs in
    ``UNPREFIXED_HOST_VARIABLES`` (``tests/conftest.py``) so that a host value cannot reach the
    unit tier, or it belongs in ``NOT_LOCATIONS`` above with the reason it is left alone.
    """
    reads = package_variable_reads()
    unprefixed = {name: files for name, files in reads.items() if not name.startswith("FUNSUITE_")}
    unknown = {
        name: sorted(files)
        for name, files in unprefixed.items()
        if name not in unprefixed_host_variables and name not in NOT_LOCATIONS
    }
    assert unknown == {}, (
        "read from the environment but neither cleared nor declared not a location: add each to "
        "UNPREFIXED_HOST_VARIABLES in tests/conftest.py (a path to an asset, tool, database or cache) "
        "or to NOT_LOCATIONS in tests/test_host_environment.py (with the reason)"
    )
    # The lists stay honest: an entry nobody reads any more is removed, and no name is in both.
    stale = sorted(n for n in (*unprefixed_host_variables, *NOT_LOCATIONS) if n not in unprefixed)
    assert stale == [], f"no longer read by src/ or workflow/, remove from the list: {stale}"
    assert set(unprefixed_host_variables).isdisjoint(NOT_LOCATIONS)
    assert not [n for n in unprefixed_host_variables if n.startswith("FUNSUITE_")], "the prefix already covers these"


def test_the_unit_tier_home_is_an_empty_directory_of_the_tests_own(tmp_path_factory) -> None:
    """T449a (audit C17): ``~`` is under pytest's temporary root, so ``~/.funsuite`` (the REST caches,
    the per-user asset roots) and ``~/.cache/torch`` are neither read from nor written to the
    developer's home by a unit test (``_hermetic_home`` in ``conftest.py``)."""
    from funsuite_bgc_np import classyfire, deeppk, tool_assets

    root = tmp_path_factory.getbasetemp()
    home = Path(os.environ["HOME"])
    assert home.is_relative_to(root) and not any(home.iterdir())
    assert Path.home() == home and Path("~/x").expanduser() == home / "x"
    assert tool_assets.home_assets_dir() == home / ".funsuite"
    for module in (classyfire, deeppk):
        assert module.default_cache_dir() == home / ".funsuite" / module.__name__.rsplit(".", 1)[-1] / "cache"
