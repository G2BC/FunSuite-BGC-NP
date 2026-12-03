"""eggNOG-mapper v3 with the eggNOG 7 data: the helper environment, the data ``funsuite setup`` installs, the
pre-flight and the run (T271, decision 33; spec ``docs/bgc_annotate.md`` §3-§5, §8, §9 and §18).

Decision 33 asks for the latest eggNOG-mapper and eggNOG database. On 2026-10-20 that is the tag ``v3.0.0-beta6`` of
https://github.com/eggnogdb/eggnog-mapper (2026-08-13, commit ``b3757a6``, the head of ``main``; AGPL-3.0 per its
``LICENSE.txt``), whose data release is ``emapper-3.0`` (eggNOG 7, ``__DB_VERSION__`` 7.0.0) on
https://data.cgmlab.org/eggnog-mapper/emapper-3.0/data/. Upstream calls v3 a pre-release and points production users to
2.1.15 with eggNOG 5; the user chose the latest (decision 33). Neither PyPI nor bioconda carries v3: the conda env
``funsuite-eggnog`` (``workflow/envs/eggnog.yaml``: Python 3.12.15 and DIAMOND 2.1.24, the two of upstream's own
Apptainer image) installs the tag's source archive, hash-checked, in ``eggnog.post-deploy.sh``.

* **Setup** (:func:`bootstrap_eggnog`, ``funsuite setup --tools eggnog``) runs upstream's own
  ``download_eggnog_data.py -y --data_dir <root>`` in that env, into the asset root ``FUNSUITE_EGGNOG_DIR`` (default
  ``third_party/eggnog``), then checks every file against its pinned size and sha256 (:data:`DATA_FILES`): the server
  publishes no checksum (``manifest.json`` answers 404, so upstream's downloader verifies nothing and says so), so the
  pins are those of the files downloaded on 2026-10-20, the sizes the server's own. A file that does not match is
  deleted and setup fails; a file left short by an interrupted download is deleted before the downloader runs (it
  skips any file that exists). ``funsuite_eggnog_manifest.json`` is written once those files are checked. **Then it derives
  the Fungi-only DIAMOND database** (:mod:`funsuite_bgc_np.eggnog_fungi`, T594) from the downloaded ``eggnog_proteins.dmnd``,
  ``eggnog.db`` and ``eggnog.taxa.db``, in about 3 minutes, adds it to the manifest (its ``fungi_database`` block) **and
  deletes the whole ``eggnog_proteins.dmnd``** (:data:`SETUP_ONLY_FILES`, 23 of the 46 GB): setup reads it once and no run
  reads it, so an installation does not keep it. Its pin stays in the manifest, the record of what the Fungi-only database
  was derived from. An installation that still holds it loses it at the next setup; one whose Fungi-only database has to be
  made again downloads that one file again (with the other files kept and not checked again), and one that lost another
  file fetches that file without the whole database (upstream's ``-D``). The Fungi-only database is part of this tool, not
  a tool of its own, because it is the only protein database the annotator searches: one name for every caller (the
  pre-flight, the web job's availability, the Snakemake gate) and no state in which the data are ready and the annotator
  cannot run.
* **Pre-flight** (:func:`check_eggnog_health`): the env's interpreter, ``emapper.py`` and ``diamond`` in its ``bin/``,
  eggNOG-mapper :data:`EMAPPER_VERSION` and DIAMOND :data:`DIAMOND_VERSION` there, and an installation whose manifest
  records these pins with every file a run reads at its pinned size (:func:`installed_files`), the Fungi-only database
  among them (a missing one fails naming ``funsuite setup --tools eggnog``). The whole ``eggnog_proteins.dmnd`` is not
  asked for. Nothing is downloaded, nothing runs but two version probes.
* **Run** (:func:`run_emapper`): ``emapper.py -m diamond --itype proteins`` on a protein FASTA with the options of
  ``TOOL_DEFAULTS["eggnog_mapper"]`` (upstream's defaults, written out, but ``--dmnd_sensmode default`` and the Fungi-only
  database named by ``--dmnd_db``, T594; ``sensitive=True``, the opt-in, adds ``TOOL_DEFAULTS["eggnog_mapper_sensitive"]``: DIAMOND's
  ``sensitive`` with ``--iterate``, still on that database; and a fixed DIAMOND block size (2) and number of index chunks (1, T593),
  so a run does not depend on the host's memory, which upstream would read to choose them), offline: the only
  network code of eggNOG-mapper is ``--selftest``, never called. No path searches the whole ``eggnog_proteins.dmnd``.
  :func:`read_annotations` and :func:`read_seed_orthologs` read its two tables.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import urllib.request
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import eggnog_fungi as fungi
from .defaults import TOOL_DEFAULTS, available_cpus
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_installation, run_process
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import distribution_version, env_bin_dir, module_status, tool_subprocess_env, unset_variable_note

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_EGGNOG_DIR``).
TOOL = "eggnog"
#: The tool name rows and records carry, and the name of the provenance label (``upstream:eggnog-mapper@<version>``).
TOOL_NAME = "eggNOG-mapper"
METHOD_TOOL = "eggnog-mapper"
#: Where ``funsuite eggnog`` writes in a sample's results tree when it is given a sample.
EGGNOG_DIR = "eggnog"

EGGNOG_ENV_VAR = "FUNSUITE_EGGNOG_ENV"
EGGNOG_ENV_FILE = "workflow/envs/eggnog.yaml"
EGGNOG_ENV_NAME = "funsuite-eggnog"

# ---------------------------------------------------------------------------------------------
# Upstream pins (read on 2026-10-20 from the GitHub API, the tag's sources and the data server)
# ---------------------------------------------------------------------------------------------

EMAPPER_REPO_URL = "https://github.com/eggnogdb/eggnog-mapper"
#: The newest tag on 2026-10-20 (``eggnogmapper/version.py``: ``__VERSION__``), the distribution version pip records
#: for it (PEP 440 spelling) and its commit.
EMAPPER_VERSION = "3.0.0-beta6"
EMAPPER_DISTRIBUTION_VERSION = "3.0.0b6"
EMAPPER_TAG = "v3.0.0-beta6"
#: Upstream's own word (T457, audit C18): the tag is a beta, its release notes call it "For testing" and its README says v3 "has not been officially released" (the user chose
#: it all the same, decision 33). Every place that shows or records the version says so, as MIBiG 5.0rc1 is (``kcb_mibig5.release_label``, ``5.0rc1 (pre-release)``).
EMAPPER_PRE_RELEASE = True
EMAPPER_COMMIT = "b3757a6d226047527a729546e58ff530d76a5d7d"


def release_label(version: str | None = None) -> str:
    """The version as a person reads it: ``3.0.0-beta6 (pre-release)`` for the pinned pre-release (:data:`EMAPPER_PRE_RELEASE`), any other version unchanged.

    Only for display and for the run record's ``tool_version``. The machine-readable strings keep the bare version: an evidence row's ``method`` (``upstream:eggnog-mapper@3.0.0-beta6``)
    must name its ``tool_version`` and the evidence id hashes it, the cache key and the chunk manifests hold it, and the annotator summary's ``version`` stays beside its ``version_label``."""
    shown = EMAPPER_VERSION if version is None else version
    return f"{shown} (pre-release)" if EMAPPER_PRE_RELEASE and shown == EMAPPER_VERSION else shown


#: The tag's source archive ``eggnog.post-deploy.sh`` installs, and its sha256 (a test keeps the script equal to it).
EMAPPER_SOURCE_URL = f"{EMAPPER_REPO_URL}/archive/refs/tags/{EMAPPER_TAG}.tar.gz"
EMAPPER_SOURCE_SHA256 = "dd01913f7790b2342b7a94b3695254d537986c7226fdb6a42a13e1b3589f5b38"
#: DIAMOND of upstream's Apptainer image for this tag (``apptainer/eggnog-mapper.def``), pinned in the env file.
DIAMOND_VERSION = "2.1.24"
#: T487 (annotation pack of 2026-10-28, comparison row A16): the one DIAMOND that is not the newest release, recorded as a
#: justified exception to the newest-release rule (decisions 33 and 37) in every summary of the annotator
#: (``metadata.annotator_summaries.eggnog_mapper.eggnog_mapper.diamond_pin``) and in ``docs/bgc_annotate.md`` §18 item 2. The
#: reason is upstream's own pin, read on 2026-10-29 from the tag's sources (the file's sha256 is the one of the raw file at that
#: tag, git blob ``9181ad0``): the container image eggNOG-mapper's authors build for ``v3.0.0-beta6`` installs DIAMOND 2.1.24
#: (``%arguments`` line 8 ``DIAMOND_VERSION=2.1.24``, downloaded from DIAMOND's own release ``v2.1.24``); the tag's README and
#: ``setup.cfg`` state no DIAMOND version and its code (``eggnogmapper/common.py`` ``get_diamond_version``) only prints the one it finds.
#: What is *not* known is whether a later DIAMOND would change eggNOG-mapper's output: the 40-minute search of the 23 GB eggNOG
#: database was not repeated with one (for ``run_dbcan``, DIAMOND 2.2.8 wrote the same bytes as the pinned 2.2.6 on the 177
#: BGC proteins of NC_007199.1, ``docs/bgc_annotate.md`` §19), so the exception rests on upstream's pin and nothing more.
DIAMOND_PIN_EXCEPTION: dict[str, str] = {
    "exception_to": "the newest release of every tool",
    "diamond_version": DIAMOND_VERSION,
    "newest_diamond_when_recorded": "2.2.8 (2026-09-20)",
    "reason": (
        f"the container image upstream builds for eggNOG-mapper {EMAPPER_VERSION} installs DIAMOND {DIAMOND_VERSION}; this "
        "helper env uses the same release, the one upstream built and published the tag with"
    ),
    "source": f"{EMAPPER_REPO_URL}/blob/{EMAPPER_TAG}/apptainer/eggnog-mapper.def",
    "source_detail": f"%arguments, line 8: DIAMOND_VERSION={DIAMOND_VERSION}",
    "source_sha256": "dc8da6e8d55de087c3a1f0f94f3ea3ea04996a9faaa769099817ad1b5ae5a8e6",
    "read_on": "2026-10-29",
    "not_measured": (
        "whether a later DIAMOND changes eggNOG-mapper's output: the search of the eggNOG database was not repeated with one"
    ),
}

#: The eggNOG release the tag targets (``__DB_VERSION__``) and the data release it downloads (``MAJOR.MINOR``:
#: every 3.0.x reuses it), on upstream's data server.
EGGNOG_DB_VERSION = "7.0.0"
DATA_RELEASE = "3.0"
DATA_URL = f"https://data.cgmlab.org/eggnog-mapper/emapper-{DATA_RELEASE}/data"

#: Every file ``download_eggnog_data.py -y`` installs (its default set: the annotation database and its two prebuilt
#: caches, the GO namespace OBO, the taxonomy and its traversal cache, the DIAMOND database; no MMseqs2, no Pfam):
#: ``name -> (size in bytes, sha256)``. The sizes are the server's ``Content-Length`` on 2026-10-20; the sha256 were
#: computed on the files downloaded that day (the server publishes none).
DATA_FILES: dict[str, tuple[int, str]] = {
    "eggnog.db": (22_862_725_120, "a7e9a76c023983c07ba8ca38df4e4635688e20a848fd757b920b01226ef22073"),
    "eggnog.db.taxids.bin": (237_556_580, "5ffff76e71cd7c54f33f92f6d35dc570d241ab39f7ca4e73476fc7673483031b"),
    "eggnog.db.fieldpresence.bin": (118_621_114, "b3e885c1b51b75a20355d28bdb1b3dcb10084b0bad978062e5e909ae3be5fff8"),
    "go-basic.obo": (32_126_692, "a77e356737dab39a4f620dce35fc4d6eb531c4b6153af6cacaaa322b49b804bd"),
    "eggnog.taxa.db": (3_989_504, "bbbcfe175f132d800015bd125483053e983ec23e313ee979acafebc945a1c0c3"),
    "eggnog.taxa.db.traverse.pkl": (86_222, "25f06909caf7f3c26081431673ab346fbd36658d98cdffdfd92089f0b43d7c2f"),
    "eggnog_proteins.dmnd": (23_174_399_623, "2e3c3f855b948841f656d8410e72736013ba7e7b6b76bbeb6094fc0b5b5b7252"),
}
#: The database files a run reads (the annotation database, its version table, and the DIAMOND database), recorded with
#: their pinned sha256 in every tool run.
ANNOTATION_DB = "eggnog.db"
#: The whole eggNOG 7 protein database: the file the Fungi-only one is derived from (T594). No run searches it.
DIAMOND_DB = "eggnog_proteins.dmnd"
#: The downloaded files that only setup reads: the whole protein database (23 of the 46 GB), read once to derive the Fungi-only
#: one and deleted as soon as that one is installed and recorded in the manifest. No pre-flight asks for them. Their pins stay in
#: :data:`DATA_FILES` and in the manifest (``files``, and ``source`` of the ``fungi_database`` block), which say what was
#: downloaded and what the Fungi-only database was derived from.
SETUP_ONLY_FILES: tuple[str, ...] = (DIAMOND_DB,)
#: The DIAMOND database every run searches (T594): the Fungi-only one derived at setup (:mod:`funsuite_bgc_np.eggnog_fungi`).
SEARCH_DB = fungi.DATABASE_FILE
GO_OBO = "go-basic.obo"
#: eggNOG's copy of NCBI's taxonomy (ete's ``species`` table: ``taxid``, ``spname``, ``rank``, ``track`` = the lineage),
#: which names the level of an orthologous group and tells the narrowest one.
TAXA_DB = "eggnog.taxa.db"
MANIFEST_FILE = "funsuite_eggnog_manifest.json"
#: The version of the manifest's layout and of the checks below.
INSTALLER_VERSION = "1"

#: NCBI's COG 2024 tables (https://ftp.ncbi.nlm.nih.gov/pub/COG/COG2024/data/, read 2026-10-20; NCBI places no
#: restriction on their use), which setup downloads beside the eggNOG data, in ``ncbi_cog/``: ``cog-24.def.tab`` (each
#: COG's functional categories, in order of importance, and its name) and ``cog-24.fun.tab`` (each category's
#: description). eggNOG 7 gives an orthologous group's ``COG_category`` as a COG accession (``COG0439``) for the groups it
#: maps to a COG and as ``S`` for every other one (measured in ``eggnog.db``, spec §18.5), so a COG accession's categories
#: are read from NCBI's own definition of that COG. ``name -> (url, size, sha256, md5)``: the md5 are NCBI's own
#: (``checksums.md5`` of the directory), the sha256 FunSuite's of the files of 2026-10-20.
NCBI_COG_DIR = "ncbi_cog"
COG_DEFINITIONS = "cog-24.def.tab"
COG_FUNCTIONS = "cog-24.fun.tab"
COG_RELEASE = "COG2024"
COG_FILES: dict[str, tuple[str, int, str, str]] = {
    COG_DEFINITIONS: (
        "https://ftp.ncbi.nlm.nih.gov/pub/COG/COG2024/data/cog-24.def.tab",
        409_510,
        "f4f0007b356e81dac2afc46d062411bc65dce4de6d3c5d6ce4779687a7193de3",
        "1df3d05b4ca26144bc9a975f21ccd695",
    ),
    COG_FUNCTIONS: (
        "https://ftp.ncbi.nlm.nih.gov/pub/COG/COG2024/data/cog-24.fun.tab",
        1_284,
        "26416055f827bb1dc6a766c3800f37260155030d23a7fbbb583feb5240c25c8b",
        "47e95258577aa11b5840f4431e8ce66e",
    ),
}

SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded at run time)."
#: What a missing Fungi-only database asks for (T594): the same command, which fetches only the file setup deleted.
FUNGI_SETUP_HINT = (
    f"Run 'funsuite setup --tools {TOOL}': it derives the database in about 3 minutes from the whole eggNOG protein database, which it "
    "downloads again (23 GB) when it is no longer there and deletes afterwards; the other installed data are kept and not checked "
    "again (nothing is built or downloaded at run time)."
)
HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {EGGNOG_ENV_FILE} (conda env '{EGGNOG_ENV_NAME}', with "
    f"eggnog.post-deploy.sh) and stores {EGGNOG_ENV_VAR} in the funsuite environments; otherwise point "
    f"{EGGNOG_ENV_VAR} at that environment's prefix or bin/ directory; nothing is installed at run time"
)

#: The programs the env's ``bin/`` must hold: the two scripts of the package and the DIAMOND it searches with.
ENV_PROGRAMS: tuple[str, ...] = ("emapper.py", "download_eggnog_data.py", "diamond")
#: Import names probed in the env -> distribution names (``setup.cfg``'s ``install_requires`` and the package).
ENV_PACKAGES: dict[str, str] = {"eggnogmapper": "eggnog-mapper", "Bio": "biopython", "psutil": "psutil", "xlsxwriter": "xlsxwriter"}
#: Variables of upstream's data lookup that FunSuite never lets a run inherit: every run names ``--data_dir``.
UPSTREAM_DATA_VARIABLES: tuple[str, ...] = ("EGGNOG_DATA_DIR", "EGGNOG_DATA_ROOT", "EGGNOG_SELFTEST_URL")


class EggnogError(RuntimeError):
    """eggNOG-mapper could not run or answered something FunSuite cannot read."""


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def eggnog_root() -> Path:
    """The data directory (``FUNSUITE_EGGNOG_DIR``, else ``third_party/eggnog``)."""
    return tool_asset_root(TOOL)


def eggnog_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_EGGNOG_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(EGGNOG_ENV_VAR)


def eggnog_env_python() -> Path | None:
    """The interpreter of the helper env, or ``None`` when ``FUNSUITE_EGGNOG_ENV`` is unset. The path is returned even
    when it does not exist (the pre-flight reports it)."""
    bin_dir = eggnog_env_bin()
    return None if bin_dir is None else bin_dir / "python"


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): unset, or its interpreter or a program missing."""
    bin_dir = eggnog_env_bin()
    if bin_dir is None:
        return f"The eggNOG-mapper environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(EGGNOG_ENV_VAR)}"
    missing = [name for name in ("python", *ENV_PROGRAMS) if not (bin_dir / name).is_file()]
    if missing:
        return f"{EGGNOG_ENV_VAR} names {bin_dir}, which lacks {', '.join(missing)}: {HELPER_ENV_HINT}."
    return None


def _env_or_raise() -> tuple[Path, Path]:
    problem = env_problem()
    if problem:
        raise EggnogError(problem)
    bin_dir = eggnog_env_bin()
    assert bin_dir is not None
    return bin_dir / "python", bin_dir


def run_environment(bin_dir: Path, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of an eggNOG-mapper process: its env's ``bin/`` first on ``PATH`` (upstream finds ``diamond`` with
    ``shutil.which``), without ``PYTHONPATH`` / ``PYTHONHOME`` and without upstream's data variables (every run names
    its data directory)."""
    env = tool_subprocess_env(bin_dir, base)
    for key in UPSTREAM_DATA_VARIABLES:
        env.pop(key, None)
    return env


# ---------------------------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------------------------

_VERSION_SCRIPT = "from eggnogmapper.version import __VERSION__, __DB_VERSION__; print(__VERSION__); print(__DB_VERSION__)"


def emapper_version(python: Path, bin_dir: Path, limit: TimeLimit) -> tuple[str, str]:
    """``(eggNOG-mapper version, eggNOG release it targets)`` as the installed package states them
    (``eggnogmapper/version.py``). ``emapper.py --version`` is not used: it reads the version of the annotation database
    before it reads ``--data_dir``, so it cannot name the installed data."""
    result = run_process(
        [str(python), "-c", _VERSION_SCRIPT], limit=limit, capture_output=True, text=True, env=run_environment(bin_dir)
    )
    lines = (result.stdout or "").split()
    if result.returncode != 0 or len(lines) != 2:
        raise EggnogError(f"eggNOG-mapper's version could not be read with {python}: {(result.stderr or '').strip()[-300:]}")
    return lines[0], lines[1]


def diamond_version(bin_dir: Path, limit: TimeLimit) -> str:
    """The DIAMOND of the env, as ``diamond version`` prints it (``diamond version 2.1.24`` -> ``2.1.24``)."""
    result = run_process([str(bin_dir / "diamond"), "version"], limit=limit, capture_output=True, text=True)
    found = re.search(r"diamond version (\S+)", f"{result.stdout}\n{result.stderr}")
    if result.returncode != 0 or not found:
        raise EggnogError(f"'diamond version' of {bin_dir} gave no version (exit {result.returncode})")
    return found.group(1)


def database_version(root: Path) -> str:
    """The release the installed annotation database states (``SELECT * FROM version LIMIT 1`` of ``eggnog.db``, the
    query of upstream's ``AnnotDB.get_db_version``), read without writing anything (``mode=ro``, ``immutable``)."""
    path = root / ANNOTATION_DB
    uri = f"{path.resolve().as_uri()}?mode=ro&immutable=1"
    try:
        connection = sqlite3.connect(uri, uri=True)
        try:
            row = connection.execute("SELECT * FROM version LIMIT 1").fetchone()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise EggnogError(f"{path}: the release of the eggNOG annotation database cannot be read ({exc}). {SETUP_HINT}") from exc
    if not row or row[0] in (None, ""):
        raise EggnogError(f"{path} states no release in its version table. {SETUP_HINT}")
    return str(row[0])


# ---------------------------------------------------------------------------------------------
# The installation and its pre-flight
# ---------------------------------------------------------------------------------------------


def sha256_of(path: Path, chunk_size: int = 16 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def pinned_manifest() -> dict[str, Any]:
    """What the manifest of an installation made from these pins records (without the measured release)."""
    return {
        "installer_version": INSTALLER_VERSION,
        "eggnog_mapper": EMAPPER_VERSION,
        "eggnog_db_version": EGGNOG_DB_VERSION,
        "data_release": DATA_RELEASE,
        "data_url": DATA_URL,
        "files": {name: {"size": size, "sha256": digest} for name, (size, digest) in DATA_FILES.items()},
        "ncbi_cog": {
            name: {"url": url, "size": size, "sha256": digest, "md5": md5} for name, (url, size, digest, md5) in COG_FILES.items()
        },
    }


def installed_files() -> dict[str, tuple[int, str]]:
    """The pinned files an installation keeps and every pre-flight asks for: :data:`DATA_FILES` without
    :data:`SETUP_ONLY_FILES` (``name -> (size, sha256)``)."""
    return {name: pin for name, pin in DATA_FILES.items() if name not in SETUP_ONLY_FILES}


def data_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes the downloaded data of ``root`` not the ones these pins install (empty: they are): the manifest's pins,
    and every file an installation keeps (:func:`installed_files`, NCBI's two tables) at its pinned size. The whole protein
    database is not asked for: setup deletes it once the Fungi-only one is derived (:data:`SETUP_ONLY_FILES`)."""
    errors: list[str] = []
    expected = pinned_manifest()
    for key in ("installer_version", "eggnog_mapper", "eggnog_db_version", "data_release", "data_url", "files", "ncbi_cog"):
        if manifest.get(key) != expected[key]:
            shown = {"files": "the files of DATA_FILES", "ncbi_cog": "the files of COG_FILES"}.get(key, expected[key])
            errors.append(f"{root} was installed for another {key.replace('_', ' ')} than this package pins ({shown})")
    sizes = {
        **{name: size for name, (size, _) in installed_files().items()},
        **{f"{NCBI_COG_DIR}/{name}": size for name, (_, size, _, _) in COG_FILES.items()},
    }
    for name, size in sizes.items():
        path = root / name
        if not path.is_file():
            errors.append(f"{path} is missing")
        elif path.stat().st_size != size:
            errors.append(f"{path} has {path.stat().st_size} bytes, not the pinned {size}")
    return errors


def manifest_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes the installation in ``root`` not the one these pins make (empty: it is): the downloaded data
    (:func:`data_problems`), then the Fungi-only database (T594: its block of the manifest, the pinned files it was
    derived from and its file at the size recorded). The sha256 are computed at setup only (23 GB, and 3.3 GB)."""
    return data_problems(manifest, root) + fungi_problems(manifest, root)


def fungi_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """Why the Fungi-only database of ``root`` is not the pinned one (empty: it is). Its sha256 is checked by setup only."""
    return fungi.block_problems(
        manifest.get(fungi.MANIFEST_KEY), root, {name: {"size": DATA_FILES[name][0], "sha256": DATA_FILES[name][1]} for name in fungi.SOURCE_FILES}
    )


def asset_problems(root: Path | None = None) -> list[str]:
    """The data problems the pre-flight reports (empty: the data is ready)."""
    root = root or eggnog_root()
    manifest_file = root / MANIFEST_FILE
    if not manifest_file.is_file():
        return [f"The eggNOG 7 data is not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}"]
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}{asset_root_hint(TOOL)}"]
    errors = manifest_problems(manifest, root)
    if not errors:
        return []
    if errors == fungi_problems(manifest, root):
        # The data are the pinned ones and only the Fungi-only database is missing or is not the pinned one: the one step that builds
        # it, which fetches again the whole database it is derived from when setup deleted it.
        return ["The Fungi-only DIAMOND database eggNOG-mapper searches is not installed: " + "; ".join(errors) + f". {FUNGI_SETUP_HINT}{asset_root_hint(TOOL)}"]
    return ["; ".join(errors) + f". {SETUP_HINT}{asset_root_hint(TOOL)}"]


def fungi_database_record(root: Path | None = None) -> dict[str, Any]:
    """The ``fungi_database`` block of the installation's manifest (what the Fungi-only database is and was derived from): its scope,
    taxid, counts, the sha256 of its FASTA and of the file, the DIAMOND that built it and the files it was derived from. Call it
    after :func:`asset_problems` found nothing; a manifest that cannot be read or has no block is :class:`EggnogError`."""
    root = root or eggnog_root()
    try:
        manifest = json.loads((root / MANIFEST_FILE).read_text(encoding="utf-8"))
        block = manifest[fungi.MANIFEST_KEY]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise EggnogError(f"{root / MANIFEST_FILE} holds no record of the Fungi-only database ({exc}). {FUNGI_SETUP_HINT}") from exc
    if not isinstance(block, dict):
        raise EggnogError(f"{root / MANIFEST_FILE} holds no record of the Fungi-only database. {FUNGI_SETUP_HINT}")
    return block


def check_eggnog_health() -> dict[str, Any]:
    """Health record of the ``eggnog`` tool id (the ``check_tool_health`` shape): the helper env (its interpreter,
    ``emapper.py``, ``download_eggnog_data.py`` and ``diamond`` in its ``bin/``, the packages, eggNOG-mapper
    :data:`EMAPPER_DISTRIBUTION_VERSION` and DIAMOND :data:`DIAMOND_VERSION`) and the installed data
    (:func:`asset_problems`). Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = asset_problems()
    status["assets"]["eggnog_data"] = not problems
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)

    bin_dir = eggnog_env_bin()
    python = None if bin_dir is None else bin_dir / "python"
    status["binaries"]["eggnog_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for name in ENV_PROGRAMS:
            status["binaries"][name] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"eggNOG-mapper helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(EGGNOG_ENV_VAR)}"
        )
        return status
    assert bin_dir is not None
    for name in ENV_PROGRAMS:
        found = (bin_dir / name).is_file() and os.access(bin_dir / name, os.X_OK)
        status["binaries"][name] = found
        if not found:
            status["ready"] = False
            status["errors"].append(f"'{name}' not found in {bin_dir}: {HELPER_ENV_HINT}.")
    status["packages"].update(module_status(python, ENV_PACKAGES))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the eggNOG-mapper environment {python}: {', '.join(missing)}. They are installed "
            f"when {EGGNOG_ENV_FILE} is created and eggnog.post-deploy.sh has run; nothing is installed at run time."
        )
        return status
    found_version = distribution_version(python, "eggnog-mapper")
    status["version"] = found_version
    if found_version != EMAPPER_DISTRIBUTION_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"eggnog-mapper {found_version or '(not installed)'} in {python}, but {EMAPPER_DISTRIBUTION_VERSION} "
            f"({EMAPPER_TAG}) is pinned. Recreate the environment from {EGGNOG_ENV_FILE} and run "
            "eggnog.post-deploy.sh; nothing is installed at run time."
        )
    if status["binaries"].get("diamond"):
        try:
            dmnd = diamond_version(bin_dir, TimeLimit.probe(f"'diamond version' of {bin_dir}"))
        except (EggnogError, OSError, ToolTimeoutError) as exc:
            dmnd = None
            status["errors"].append(str(exc))
            status["ready"] = False
        status["versions"] = {"eggNOG-mapper": release_label(), "DIAMOND": dmnd}
        if dmnd is not None and dmnd != DIAMOND_VERSION:
            status["ready"] = False
            status["errors"].append(
                f"DIAMOND {dmnd} in {bin_dir}, but {DIAMOND_VERSION} (the DIAMOND of eggNOG-mapper {EMAPPER_VERSION}'s own "
                f"image) is pinned. Recreate the environment from {EGGNOG_ENV_FILE}."
            )
    return status


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _at_pinned_size(root: Path, name: str) -> bool:
    path = root / name
    return path.is_file() and path.stat().st_size == DATA_FILES[name][0]


def _remove_unpinned(root: Path, reporter: PipelineReporter | None) -> None:
    """Delete a data file whose size is not its pin (a download cut short, or another release): upstream's downloader
    skips any file that exists, so it would never fetch it again."""
    for name, (size, _digest) in DATA_FILES.items():
        path = root / name
        if path.is_file() and path.stat().st_size != size:
            _say(f"{path} has {path.stat().st_size} bytes, not the pinned {size}: deleted, to be downloaded again", reporter)
            path.unlink()


def verify_files(root: Path, reporter: PipelineReporter | None = None, names: Iterable[str] | None = None) -> dict[str, dict[str, Any]]:
    """Check the size and sha256 of the pinned files (every one of :data:`DATA_FILES`, or only ``names``: the ones a setup
    fetched); a file that does not match is deleted and the setup fails."""
    checked: dict[str, dict[str, Any]] = {}
    for name in DATA_FILES if names is None else names:
        size, digest = DATA_FILES[name]
        path = root / name
        if not path.is_file():
            raise EggnogError(f"upstream's downloader left no {path}. {SETUP_HINT}")
        found_size = path.stat().st_size
        found = sha256_of(path) if found_size == size else None
        if found != digest:
            path.unlink()
            what = f"sha256 {found}" if found is not None else f"{found_size} bytes"
            raise EggnogError(
                f"{path} has {what}, not the pinned {digest if found is not None else size}: it was deleted. The data server's "
                f"file is not the one pinned on 2026-10-20 (upstream publishes no checksum): review DATA_FILES in "
                "src/funsuite_bgc_np/eggnog.py before installing another release."
            )
        _say(f"{name}: {size} bytes, sha256 {digest[:12]}... as pinned", reporter)
        checked[name] = {"size": size, "sha256": digest}
    return checked


def fetch_cog_files(root: Path, reporter: PipelineReporter | None = None) -> dict[str, dict[str, Any]]:
    """Download NCBI's two COG 2024 tables into ``<root>/ncbi_cog/`` (a file already there with its pinned sha256 is
    kept), each checked against NCBI's md5 and the pinned sha256 before it replaces anything."""
    directory = root / NCBI_COG_DIR
    directory.mkdir(parents=True, exist_ok=True)
    checked: dict[str, dict[str, Any]] = {}
    for name, (url, size, digest, md5) in COG_FILES.items():
        target = directory / name
        if not (target.is_file() and target.stat().st_size == size and sha256_of(target) == digest):
            part = directory / f".{name}.part"
            _say(f"{TOOL}: downloading {url} ({size} bytes)", reporter)
            request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
            try:
                with urllib.request.urlopen(request, timeout=120) as response, part.open("wb") as out:
                    shutil.copyfileobj(response, out, length=1 << 20)
            except OSError as exc:
                part.unlink(missing_ok=True)
                raise EggnogError(f"the download of {url} failed: {exc}") from exc
            data = part.read_bytes()
            found = (len(data), hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest())  # md5: NCBI's checksum
            if found != (size, digest, md5):
                part.unlink()
                raise EggnogError(
                    f"{url} gave {found[0]} bytes, sha256 {found[1]}, md5 {found[2]}, not the pinned {size}, {digest}, {md5} "
                    "(NCBI's checksums.md5): nothing was installed; review COG_FILES in src/funsuite_bgc_np/eggnog.py"
                )
            os.replace(part, target)
        checked[name] = {"url": url, "size": size, "sha256": digest, "md5": md5}
    return checked


def _write_manifest(root: Path, manifest: Mapping[str, Any]) -> None:
    part = root / f".{MANIFEST_FILE}.part"
    part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(part, root / MANIFEST_FILE)


def _source_pins() -> dict[str, dict[str, Any]]:
    """The installed files the Fungi-only database is derived from, as the manifest pins them."""
    return {name: {"size": DATA_FILES[name][0], "sha256": DATA_FILES[name][1]} for name in fungi.SOURCE_FILES}


def derive_fungi_database(root: Path, manifest: Mapping[str, Any], reporter: PipelineReporter | None = None) -> dict[str, Any]:
    """Derive the Fungi-only DIAMOND database in ``root`` from the downloaded, pinned eggNOG 7 data (T594) and return ``manifest``
    with its ``fungi_database`` block; a database already there that is the pinned one is kept. The DIAMOND is the helper
    env's, the one eggNOG-mapper searches with. Raises :class:`EggnogError` (nothing is left half-built, and the whole database
    it reads is left in place, so a rerun does not download it again)."""
    if not fungi_problems(manifest, root):
        _say(f"{TOOL}: the Fungi-only database {SEARCH_DB} is present in {root}", reporter)
        return dict(manifest)
    _python, bin_dir = _env_or_raise()
    (root / SEARCH_DB).unlink(missing_ok=True)
    try:
        version = diamond_version(bin_dir, TimeLimit.probe(f"'diamond version' of {bin_dir}"))
        block = fungi.build_database(
            root,
            bin_dir / "diamond",
            version,
            _source_pins(),
            threads=available_cpus(),
            say=lambda message: _say(message, reporter),
        )
    except (fungi.FungiDatabaseError, ToolTimeoutError, OSError) as exc:
        (root / SEARCH_DB).unlink(missing_ok=True)
        raise EggnogError(f"the Fungi-only database could not be derived: {exc}. Rerun 'funsuite setup --tools {TOOL}'.") from exc
    return {**manifest, fungi.MANIFEST_KEY: block}


def remove_setup_only_files(root: Path, reporter: PipelineReporter | None = None) -> list[str]:
    """Delete the files only setup reads (:data:`SETUP_ONLY_FILES`: the whole protein database) from an installation whose
    Fungi-only database is installed and recorded, and return the names deleted. Called last by setup, and on an installation
    an earlier setup left complete with the file still there. A file that cannot be deleted does not fail the setup (the
    installation is complete without it): the message names it."""
    removed: list[str] = []
    for name in SETUP_ONLY_FILES:
        path = root / name
        if not path.is_file():
            continue
        size = path.stat().st_size
        try:
            path.unlink()
        except OSError as exc:
            _say(f"{TOOL}: {path} ({size / 1e9:.1f} GB) is no longer needed and could not be deleted ({exc}): delete it by hand", reporter)
            continue
        removed.append(name)
        _say(
            f"{TOOL}: {path} deleted ({size / 1e9:.1f} GB freed): setup read it to derive {SEARCH_DB}, and no run reads it",
            reporter,
        )
    return removed


def bootstrap_eggnog(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools eggnog``: download the eggNOG 7 data with upstream's ``download_eggnog_data.py`` (run in
    the helper env), check every file against its pin, write the manifest, derive the Fungi-only DIAMOND database the
    search uses (T594, :func:`derive_fungi_database`) and delete the whole protein database it was derived from
    (:func:`remove_setup_only_files`). What a setup fetches and checks is only what is not there:

    * an installation complete for these pins is kept, and the whole database an earlier setup left in it is deleted;
    * a partial download is completed (the files present at their pinned size are not downloaded again);
    * pinned data whose Fungi-only database is missing or is not the pinned one get that database: from the whole database
      when it is there, else that one file is downloaded and checked again, and the other files are not;
    * a lost or changed file beside a Fungi-only database that is the pinned one is fetched without the whole database
      (upstream's ``-D``), and the Fungi-only database is kept."""
    root = eggnog_root()
    if not asset_problems(root):
        _say(f"{TOOL}: eggNOG {EGGNOG_DB_VERSION} data ({DATA_RELEASE}) and the Fungi-only database present in {root}", reporter)
        remove_setup_only_files(root, reporter)
        return root
    manifest_file = root / MANIFEST_FILE
    recorded: dict[str, Any] | None = None
    if manifest_file.is_file():
        try:
            loaded = json.loads(manifest_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = None
        recorded = loaded if isinstance(loaded, dict) else None
    data_ready = recorded is not None and not data_problems(recorded, root)  # the kept files are the pinned ones
    fungi_ready = recorded is not None and not fungi_problems(recorded, root)  # the Fungi-only database is, and was derived from them
    names: list[str] = [] if data_ready else list(installed_files())
    if not fungi_ready and (not data_ready or any(not _at_pinned_size(root, name) for name in SETUP_ONLY_FILES)):
        names += list(SETUP_ONLY_FILES)  # the whole database: fetched only for a Fungi-only database that has to be derived
    whole = [name for name in names if name in SETUP_ONLY_FILES]
    options = ["-y"] if whole else ["-y", "-D"]  # -D: "Do not install the diamond database"
    if names:
        python, bin_dir = _env_or_raise()
        root.mkdir(parents=True, exist_ok=True)
        if not data_ready and not fungi_ready:
            manifest_file.unlink(missing_ok=True)  # it records nothing to keep: not installed until the files are checked again
        _remove_unpinned(root, reporter)
        total = sum(DATA_FILES[name][0] for name in names)
        missing = sum(DATA_FILES[name][0] for name in names if not (root / name).is_file())
        _say(
            f"{TOOL}: downloading the eggNOG {EGGNOG_DB_VERSION} data of eggNOG-mapper {release_label()} ({DATA_URL}) into {root} "
            f"with upstream's download_eggnog_data.py: {missing / 1e9:.1f} of {total / 1e9:.1f} GB to fetch"
            + (
                f"; {', '.join(whole)} ({sum(DATA_FILES[name][0] for name in whole) / 1e9:.1f} GB) is deleted once the Fungi-only database is derived from it"
                if whole
                else f"; the whole protein database is not fetched ({SEARCH_DB} is installed)"
            ),
            reporter,
        )
        command = [str(python), str(bin_dir / "download_eggnog_data.py"), *options, "--data_dir", str(root)]
        result = run_installation(command, what="the eggNOG 7 data download", env=run_environment(bin_dir), check=False)
        if result.returncode != 0:
            raise EggnogError(f"upstream's download_eggnog_data.py failed (exit {result.returncode}); rerun 'funsuite setup --tools {TOOL}'")
        _remove_unpinned(root, reporter)
        verify_files(root, reporter, names)
    if data_ready:
        assert recorded is not None
        manifest = recorded  # the kept files are the pinned ones: only the Fungi-only database is to be made
    else:
        cog = fetch_cog_files(root, reporter)
        manifest = {
            **pinned_manifest(),
            "ncbi_cog": cog,
            "database_release": database_version(root),
            "command": ["download_eggnog_data.py", *options, "--data_dir", "<root>"],
        }
        if fungi_ready:
            assert recorded is not None
            manifest[fungi.MANIFEST_KEY] = recorded[fungi.MANIFEST_KEY]  # derived from the same pinned files: kept
        _write_manifest(root, manifest)  # the files are verified: a failure of the next step does not ask for them again
        kept = sum(size for size, _ in installed_files().values())
        _say(f"{TOOL}: eggNOG {manifest['database_release']} data installed in {root} ({kept / 1e9:.1f} GB kept)", reporter)
    manifest = derive_fungi_database(root, manifest, reporter)
    _write_manifest(root, manifest)
    remove_setup_only_files(root, reporter)  # last: the Fungi-only database is installed and recorded
    block = manifest[fungi.MANIFEST_KEY]
    _say(
        f"{TOOL}: the Fungi-only database {SEARCH_DB} is ready in {root} ({block['proteins']:,} proteins, {block['size'] / 1e9:.1f} GB)",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# A run
# ---------------------------------------------------------------------------------------------

#: The output prefix of every run (``<workdir>/emapper.emapper.annotations`` ...).
OUTPUT_PREFIX = "emapper"
ANNOTATIONS_SUFFIX = ".emapper.annotations"
SEED_ORTHOLOGS_SUFFIX = ".emapper.seed_orthologs"
DROPPED_SUFFIX = ".emapper.dropped"
#: The columns of ``.emapper.annotations`` in eggNOG-mapper 3.0.0-beta6 (``ANNOTATIONS_WHOLE_HEADER`` of
#: ``eggnogmapper/annotation/output.py``; USAGE.md "The .annotations columns"): checked against the file's header line.
ANNOTATION_COLUMNS: tuple[str, ...] = (
    "query",
    "seed_ortholog",
    "evalue",
    "score",
    "eggNOG_OGs",
    "tax_ceiling",
    "farthest_donor_lineage",
    "COG_category",
    "Preferred_name",
    "GOs",
    "EC",
    "KEGG_ko",
    "KEGG_Pathway",
    "KEGG_Module",
    "KEGG_Reaction",
    "KEGG_rclass",
    "BRITE",
    "KEGG_TC",
    "CAZy",
    "BiGG_Reaction",
    "PFAMs",
    "annotation_confidence",
)
#: The documented order of ``annotation_confidence`` (USAGE.md), used only when the file has no legend line.
CONFIDENCE_ORDER: tuple[str, ...] = ANNOTATION_COLUMNS[8:21]
CONFIDENCE_CODES: dict[str, str | None] = {"h": "high", "m": "medium", "l": "low", "-": None}
#: The columns of ``.emapper.seed_orthologs`` (``eggnogmapper/search/hits_io.py``).
SEED_COLUMNS: tuple[str, ...] = ("qseqid", "sseqid", "evalue", "bitscore", "qstart", "qend", "sstart", "send", "pident", "qcov", "scov")


def options(sensitive: bool = False) -> dict[str, Any]:
    """The eggNOG-mapper options of a run: ``TOOL_DEFAULTS["eggnog_mapper"]`` (a constant of the code: DIAMOND's ``default``
    sensitivity on the Fungi-only database, T594), or, with ``sensitive`` (the opt-in), those with
    ``TOOL_DEFAULTS["eggnog_mapper_sensitive"]`` laid over them (T593's ``sensitive`` search, still on the Fungi-only database).
    The default's dictionary is exactly the table's, so the cache key of a run that asks for nothing has no other source."""
    settings = dict(TOOL_DEFAULTS["eggnog_mapper"])
    if sensitive:
        settings.update(TOOL_DEFAULTS["eggnog_mapper_sensitive"])
    return settings


def search_mode(settings: Mapping[str, Any]) -> str:
    """The name of the search a run's options make: ``sensitive`` (the opt-in, DIAMOND's ``sensitive`` sensitivity) or ``default``."""
    return "sensitive" if settings.get("dmnd_sensmode") == TOOL_DEFAULTS["eggnog_mapper_sensitive"]["dmnd_sensmode"] else "default"


def option_arguments(settings: Mapping[str, Any] | None = None) -> list[str]:
    """The options as ``emapper.py`` arguments (each flag of the pinned ``emapper.py`` argument parser); ``--dmnd_db`` is named
    by :func:`emapper_command`, which knows the data directory."""
    s = dict(options() if settings is None else settings)
    return [
        "-m", str(s["mode"]),
        "--itype", str(s["itype"]),
        "--tax_scope", str(s["tax_scope"]),
        "--target_orthologs", str(s["target_orthologs"]),
        "--donor_pool", str(s["donor_pool"]),
        "--evalue", f"{float(s['evalue']):g}",
        "--annot_evalue", f"{float(s['annot_evalue']):g}",
        "--dmnd_sensmode", str(s["dmnd_sensmode"]),
        "--dmnd_iterate", str(s["dmnd_iterate"]),
        "--dmnd_algo", str(s["dmnd_algo"]),
        "--dmnd_block_size", f"{float(s['dmnd_block_size']):g}",
        "--dmnd_index_chunks", str(int(s["dmnd_index_chunks"])),
        "--report_dropped",
    ]


def emapper_command(
    python: str | Path,
    emapper: str | Path,
    fasta: str | Path,
    out_dir: str | Path,
    tmp_dir: str | Path,
    data_dir: str | Path,
    cpus: int,
    settings: Mapping[str, Any] | None = None,
) -> list[str]:
    """``emapper.py`` on a protein FASTA, writing ``<out_dir>/emapper.emapper.*``. It always names the Fungi-only database
    (``--dmnd_db <data_dir>/eggnog_proteins.fungi.dmnd``, T594): without it emapper would search the whole one."""
    return [
        str(python),
        str(emapper),
        "-i", str(fasta),
        *option_arguments(settings),
        "--data_dir", str(data_dir),
        "--dmnd_db", str(Path(data_dir) / SEARCH_DB),
        "--output_dir", str(out_dir),
        "--temp_dir", str(tmp_dir),
        "-o", OUTPUT_PREFIX,
        "--cpu", str(max(1, int(cpus))),
        "--override",
    ]


def display_command(cpus: int, settings: Mapping[str, Any] | None = None) -> list[str]:
    """A run's command line as a record shows it: the data directory and the run's files under placeholders."""
    return emapper_command("python", "emapper.py", "<query>.faa", "<chunk>", "<tmpdir>", "<eggnog>", cpus, settings)


@dataclass(frozen=True)
class Annotation:
    """One row of ``.emapper.annotations``: the column values as eggNOG-mapper wrote them (``-``: none) and the
    per-field confidence it encodes in ``annotation_confidence``."""

    query: str
    values: Mapping[str, str]
    confidence: Mapping[str, str] = field(default_factory=dict)

    def items(self, column: str) -> list[str]:
        """The comma-separated values of ``column`` (none for ``-``), in the file's order."""
        raw = (self.values.get(column) or "-").strip()
        if raw in ("", "-"):
            return []
        return [item.strip() for item in raw.split(",") if item.strip() and item.strip() != "-"]


def read_annotations(path: Path) -> dict[str, Annotation]:
    """The rows of an ``.emapper.annotations`` file by query, with the confidence of each annotated field decoded from
    the order the file's own legend line gives (``## confidence field order:``; USAGE.md's documented order without
    it). A header that is not :data:`ANNOTATION_COLUMNS`, a row of another width or a query twice is an error."""
    order: list[str] | None = None
    header_seen = False
    found: dict[str, Annotation] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            text = line.rstrip("\n")
            if text.startswith("## confidence field order:"):
                order = text.split(":", 1)[1].split()
                continue
            if text.startswith("##") or not text.strip():
                continue
            if text.startswith("#"):
                columns = tuple(text[1:].split("\t"))
                if columns != ANNOTATION_COLUMNS:
                    raise EggnogError(f"{path}: the header {columns!r} is not eggNOG-mapper {EMAPPER_VERSION}'s ({len(ANNOTATION_COLUMNS)} columns)")
                header_seen = True
                continue
            parts = text.split("\t")
            if not header_seen or len(parts) != len(ANNOTATION_COLUMNS):
                raise EggnogError(f"{path}: a row of {len(parts)} columns where {len(ANNOTATION_COLUMNS)} are expected: {text[:200]!r}")
            values = dict(zip(ANNOTATION_COLUMNS, parts, strict=True))
            fields = list(order or CONFIDENCE_ORDER)
            code = values["annotation_confidence"]
            if code not in ("", "-") and len(code) != len(fields):
                raise EggnogError(f"{path}: annotation_confidence {code!r} does not have one letter per field of {fields}")
            confidence = {
                name: CONFIDENCE_CODES[letter]
                for name, letter in zip(fields, code if len(code) == len(fields) else "", strict=False)
                if CONFIDENCE_CODES.get(letter)
            }
            query = values["query"]
            if query in found:
                raise EggnogError(f"{path}: the query {query} has two rows")
            found[query] = Annotation(query=query, values=values, confidence=confidence)
    return found


def read_seed_orthologs(path: Path) -> dict[str, dict[str, Any]]:
    """The seed hit of each query in ``.emapper.seed_orthologs`` (:data:`SEED_COLUMNS`, typed)."""
    hits: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return hits
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) != len(SEED_COLUMNS):
                raise EggnogError(f"{path}: a seed row of {len(parts)} columns, not {len(SEED_COLUMNS)}: {line[:200]!r}")
            hit: dict[str, Any] = dict(zip(SEED_COLUMNS, parts, strict=True))
            for key in ("qstart", "qend", "sstart", "send"):
                hit[key] = int(hit[key])
            for key in ("evalue", "bitscore", "pident", "qcov", "scov"):
                hit[key] = float(hit[key])
            hits[hit["qseqid"]] = hit
    return hits


def read_dropped(path: Path) -> dict[str, str]:
    """The queries ``--report_dropped`` lists in ``.emapper.dropped`` and why (its second column)."""
    dropped: dict[str, str] = {}
    if not path.is_file():
        return dropped
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2:
                dropped[parts[0]] = parts[1]
    return dropped


@dataclass(frozen=True)
class EmapperRun:
    """What one run read back: the annotations and seed hits by query, the dropped queries and the command."""

    annotations: dict[str, Annotation]
    seeds: dict[str, dict[str, Any]]
    dropped: dict[str, str]
    command: list[str]


def run_emapper(
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    cpus: int,
    limit: TimeLimit,
    root: Path | None = None,
    settings: Mapping[str, Any] | None = None,
) -> EmapperRun:
    """Run eggNOG-mapper on ``proteins`` (``(query id, sequence)``) with ``settings`` (:func:`options`; none: the default search)
    on the Fungi-only database: its own files are written to ``workdir``, the query FASTA and DIAMOND's temporary files to a
    directory beside it that is removed afterwards. Raises on any failure."""
    python, bin_dir = _env_or_raise()
    root = root or eggnog_root()
    problems = asset_problems(root)
    if problems:
        raise EggnogError(problems[0])
    workdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".eggnog-", dir=workdir.parent) as tmp:
        query = Path(tmp) / "query.faa"
        query.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
        scratch = Path(tmp) / "tmp"
        scratch.mkdir()
        command = emapper_command(python, bin_dir / "emapper.py", query, workdir, scratch, root, cpus, settings)
        result = run_process(command, limit=limit, capture_output=True, text=True, cwd=tmp, env=run_environment(bin_dir))
    if result.returncode != 0:
        tail = "\n".join(((result.stdout or "") + "\n" + (result.stderr or "")).strip().splitlines()[-12:])
        raise EggnogError(f"eggNOG-mapper failed (exit {result.returncode}): {tail}")
    run = read_run(workdir, cpus, settings)
    stray = sorted((set(run.annotations) | set(run.seeds)) - {name for name, _ in proteins})
    if stray:
        raise EggnogError(f"eggNOG-mapper named the query {stray[0]!r}, which this run did not ask about")
    return run


def read_run(workdir: Path, cpus: int, settings: Mapping[str, Any] | None = None) -> EmapperRun:
    """What a finished run left in ``workdir``: its three files read back (``.emapper.annotations``,
    ``.emapper.seed_orthologs``, ``.emapper.dropped``). A run's rows are made from these alone, so the annotator makes
    them again from a cached chunk's kept files without running eggNOG-mapper (T478, the reading key of T333)."""
    annotations_file = workdir / f"{OUTPUT_PREFIX}{ANNOTATIONS_SUFFIX}"
    if not annotations_file.is_file():
        raise EggnogError(f"eggNOG-mapper wrote no {annotations_file.name}")
    return EmapperRun(
        annotations=read_annotations(annotations_file),
        seeds=read_seed_orthologs(workdir / f"{OUTPUT_PREFIX}{SEED_ORTHOLOGS_SUFFIX}"),
        dropped=read_dropped(workdir / f"{OUTPUT_PREFIX}{DROPPED_SUFFIX}"),
        command=display_command(cpus, settings),
    )


# ---------------------------------------------------------------------------------------------
# Labels: GO (the release's own go-basic.obo) and COG categories (NCBI)
# ---------------------------------------------------------------------------------------------

def read_cog_tables(root: Path, wanted: Iterable[str]) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    """``(category letter -> description, COG id -> {"categories", "name", "gene"})`` from the installed NCBI tables, the
    COG ids ``wanted`` only (``cog-24.fun.tab``: letter, group, colour, description, the colour missing on one line;
    ``cog-24.def.tab``: COG id, its categories in order of importance, name, gene, pathway, PubMed, PDB)."""
    directory = root / NCBI_COG_DIR
    categories: dict[str, str] = {}
    for line in (directory / COG_FUNCTIONS).read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and len(parts[0]) == 1 and parts[0].isalpha():
            categories[parts[0]] = parts[-1].strip()
    want = set(wanted)
    cogs: dict[str, dict[str, Any]] = {}
    if want:
        for line in (directory / COG_DEFINITIONS).read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if parts and parts[0] in want:
                cogs[parts[0]] = {
                    "categories": list(parts[1]) if len(parts) > 1 else [],
                    "name": parts[2] if len(parts) > 2 and parts[2] else None,
                    "gene": parts[3] if len(parts) > 3 and parts[3] else None,
                }
    return categories, cogs


def read_levels(root: Path, taxids: Iterable[str]) -> dict[str, dict[str, Any]]:
    """``taxid -> {"name", "rank", "depth"}`` from eggNOG's taxonomy (``eggnog.taxa.db``, read without writing): the
    depth is the length of the taxid's lineage (``track``), so the deeper of two levels is the narrower."""
    wanted = sorted({str(taxid) for taxid in taxids if str(taxid).isdigit()}, key=int)
    if not wanted:
        return {}
    uri = f"{(root / TAXA_DB).resolve().as_uri()}?mode=ro&immutable=1"
    try:
        connection = sqlite3.connect(uri, uri=True)
        try:
            marks = ",".join("?" * len(wanted))
            rows = connection.execute(f"SELECT taxid, spname, rank, track FROM species WHERE taxid IN ({marks})", [int(t) for t in wanted]).fetchall()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise EggnogError(f"{root / TAXA_DB}: eggNOG's taxonomy cannot be read ({exc}). {SETUP_HINT}") from exc
    return {str(taxid): {"name": name, "rank": rank, "depth": len(str(track).split(","))} for taxid, name, rank, track in rows}


def read_go_terms(path: Path, wanted: Iterable[str]) -> dict[str, dict[str, str]]:
    """``{GO id: {"name", "namespace", "id"}}`` for the ids ``wanted`` in an OBO file (a term's ``alt_id`` maps to it,
    ``id`` then naming the primary term). Ids the file does not hold are left out."""
    want = set(wanted)
    found: dict[str, dict[str, str]] = {}
    if not want or not path.is_file():
        return found
    term: dict[str, Any] = {}

    def keep(current: Mapping[str, Any]) -> None:
        primary = current.get("id")
        if not primary:
            return
        for identifier in (primary, *current.get("alt_ids", ())):
            if identifier in want:
                found[identifier] = {"id": primary, "name": current.get("name", ""), "namespace": current.get("namespace", "")}

    in_term = False
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            text = line.rstrip("\n")
            if text.startswith("["):
                if in_term:
                    keep(term)
                in_term = text == "[Term]"
                term = {"alt_ids": []}
                continue
            if not in_term or ": " not in text:
                continue
            key, _, value = text.partition(": ")
            if key == "id":
                term["id"] = value.strip()
            elif key == "name":
                term["name"] = value.strip()
            elif key == "namespace":
                term["namespace"] = value.strip()
            elif key == "alt_id":
                term["alt_ids"].append(value.strip())
    if in_term:
        keep(term)
    return found


def remove_tree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
