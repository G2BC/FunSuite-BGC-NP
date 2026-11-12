"""Where each tool's installed assets live: one lookup honouring ``FUNSUITE_<TOOL>_DIR`` (T89, T131).

``funsuite setup`` puts a tool's databases, model weights and upstream clones in the tool's asset
root, and every pre-flight and run reads them there: the CLI, the Snakemake ``onstart`` gate, the
rule scripts and the web runner all reach them through the tool modules, which call
:func:`tool_asset_root`. The root is:

* the directory ``FUNSUITE_<TOOL>_DIR`` names, when that variable is set (``~`` expanded, made
  absolute). It is used even when it is missing or incomplete: an explicit directory is never
  replaced by the default one, and the pre-flight names the variable (:func:`asset_root_hint`).
  ``funsuite setup`` installs into it.
* otherwise the tool's default under one of two bases (:data:`THIRD_PARTY`, :data:`HOME`). The
  default is a resolved path, like the override (T138): with ``third_party`` a link (a git
  worktree, a bigger disk) every root is the real directory, so what reaches a container mount
  or a recorded provenance path is the place the files are in, never the link to it.

The two bases (board decision 23, T131: both stay, and this is the rule that tells them apart):

* :data:`THIRD_PARTY`, ``third_party/`` of the checkout the package is installed from (every
  environment installs it editable): what is tied to the checkout, that is the pinned upstream
  code clones and the data, models and databases ``funsuite setup`` downloads for them (antiSMASH
  databases, BGC-MAC/BGC-MAP, CoreFinder, f-BGM, InterProScan, MASPR, NP-Classifier, Stachelhaus-NN,
  BGC Annotate's characterized references (``refhits``, T270), its KOfam profiles (``kofamscan``, T492), its dbCAN databases (``dbcan``, T272), the CUPP release of
  its opt-in ``cupp`` annotator (``cupp``, T339: the binaries and library of a Zenodo archive), the HIT-EC checkpoint and code (``hitec``, T471: a
  release asset and four files of a tag archive), EffectorP 3.0 with WEKA 3.8.4 (``effectorp``, T682: 97 files of a pinned source archive), FunVFPred's code, the authors' forest, the UniRep weights and the training material the forest a run uses is retrained from (``funvfpred``, T683, T715: twelve files, 90 MB, and the retrained forest), the Baktfold structure database and the ProstT5 weights (``baktfold``, T287: 52 files of a Zenodo tarball and a Hugging Face cache layout, 17 GB), the tables of the family and superfamily identifiers of its targets (``baktfold_labels``, T786: InterPro 110.0, 35 MB), its MEROPS database
  (``merops``, T273), its TCDB database (``tcdb``, T274), the PHI-base 4.19 pathogen-host interaction database (``phibase``, T678), the NCBI Taxonomy index (``taxdump``, T458), the ExPASy ENZYME nomenclature (``enzyme``, T489), the Gene Ontology (``go``, T483), the eight BUSCO odb12.2 lineage datasets of the resistance submodule, lean (``busco_lineages``, T691, T701), the curated BGC reference tables (``curated_bgc``, T596), and the CASSIS, SMIPS and starfish
  clones).
* :data:`HOME`, ``~/.funsuite/``: what belongs to the user and is not tied to a checkout, that is
  per-user assets and caches (the ICS BGC assets, starfish's profile HMMs copied from its clone,
  the two REST answer caches, ClassyFire's and Deep-PK's, and the default places of the Pfam, BiG-SCAPE reference and
  KnownClusterBlast candidates). No clone is made there: BGC-MAC/BGC-MAP's clone, the last one
  that fell back to it, is in ``third_party/bgc_mac_map`` only since T292 (the user, 2026-10-19).

Every default location is built here and nowhere else (:func:`default_asset_root`), so no module
spells ``third_party`` or ``.funsuite`` itself (``tests/test_tools.py`` scans for it). Where an
older option or variable of another meaning already names the location, that one stays and only
the default comes from here: the Pfam file (``FUNSUITE_PFAM_PATH``), BiG-SCAPE's reference
directory (``FUNSUITE_BIGSCAPE_REFERENCE_DIR``), the KnownClusterBlast directory
(``FUNSUITE_MIBIG_DIR``) and the REST caches (``--cache-dir``). Torch's own cache, where the ESM-2
weights are looked for (``TORCH_HOME``, else ``XDG_CACHE_HOME``, else ``~/.cache/torch``), follows
torch and is not a FunSuite base. The tables of the final locations are in ``docs/setup_assets.md``
(*Where the assets go*) and ``CLAUDE.md``; ``tests/test_tools.py`` keeps them in step with the
callers of :func:`tool_asset_root`.

Tool environments are located by ``FUNSUITE_<TOOL>_ENV`` instead (:mod:`tool_envs`). This module
only resolves paths: nothing is created, checked or downloaded here.
"""

from __future__ import annotations

import os
from pathlib import Path

#: Default base ``third_party/`` of the checkout (:func:`third_party_dir`).
THIRD_PARTY = "third_party"
#: Default base ``~/.funsuite/`` (:func:`home_assets_dir`).
HOME = "home"


def third_party_dir() -> Path:
    """``third_party/`` of the checkout the package runs from: pinned upstream clones and the data,
    databases and models downloaded for them.

    Resolved, including ``third_party`` itself when it is a link (T138): ``__file__`` alone was.
    Nothing needs the directory to exist.
    """
    return (Path(__file__).resolve().parents[2] / "third_party").resolve()


def home_assets_dir() -> Path:
    """``~/.funsuite/``: per-user assets and caches that are not tied to a checkout (module docstring)."""
    return Path.home() / ".funsuite"


def cache_home_dir() -> Path:
    """``$XDG_CACHE_HOME``, else ``~/.cache``: the per-user cache base that is not a FunSuite base (torch's own cache, and, since T564, Gene Prediction's NCBI cache
    ``<base>/funsuite/ncbi``, ``gene_prediction/ncbi_fetch.py``)."""
    xdg = os.environ.get("XDG_CACHE_HOME")
    return Path(xdg).expanduser() if xdg else Path.home() / ".cache"


def asset_dir_variable(tool: str) -> str:
    """The variable that overrides ``tool``'s asset root (``stachelhaus_nn`` ->
    ``FUNSUITE_STACHELHAUS_NN_DIR``)."""
    return f"FUNSUITE_{tool.upper()}_DIR"


def asset_dir_override(tool: str) -> Path | None:
    """The directory ``FUNSUITE_<TOOL>_DIR`` names (absolute, ``~`` expanded), or ``None`` when
    the variable is unset or empty."""
    raw = os.environ.get(asset_dir_variable(tool))
    return Path(raw).expanduser().resolve() if raw else None


def default_asset_root(tool: str, default: str = THIRD_PARTY, relative: str | None = None) -> Path:
    """``tool``'s default asset root: ``relative`` (else the tool name) under the ``default`` base.

    The path is resolved (symlinks followed, nothing required to exist), exactly as
    :func:`asset_dir_override` resolves a ``FUNSUITE_<TOOL>_DIR`` (T138). An unresolved root broke
    InterProScan in its containers: Nextflow puts ``<install>/pipeline/bin`` on the ``PATH`` by the
    path it is given, and a container mounts the real directory, not the link to it.
    """
    if default == THIRD_PARTY:
        base = third_party_dir()
    elif default == HOME:
        base = home_assets_dir()
    else:
        raise ValueError(f"Unknown asset base {default!r}: use {THIRD_PARTY!r} or {HOME!r}.")
    return (base / (relative or tool)).resolve()


def tool_asset_root(tool: str, default: str = THIRD_PARTY, relative: str | None = None) -> Path:
    """Asset root of ``tool``: ``FUNSUITE_<TOOL>_DIR`` when it is set, else
    :func:`default_asset_root`. The path may not exist; the tool's pre-flight reports it."""
    override = asset_dir_override(tool)
    return override if override is not None else default_asset_root(tool, default, relative)


def asset_root_hint(tool: str) -> str:
    """What a pre-flight failure about ``tool``'s assets adds when ``FUNSUITE_<TOOL>_DIR`` chose
    the directory (empty otherwise), so that a wrong override is named, never worked around."""
    variable = asset_dir_variable(tool)
    if not os.environ.get(variable):
        return ""
    return (
        f" {variable} names this directory: 'funsuite setup' installs there and it is never "
        "replaced by the default location; point it at a complete installation or unset it."
    )
