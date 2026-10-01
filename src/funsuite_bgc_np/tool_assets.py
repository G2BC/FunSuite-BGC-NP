"""Where each tool's installed assets live: one lookup honouring ``FUNSUITE_<TOOL>_DIR`` (T89).

``funsuite setup`` puts a tool's databases, model weights and upstream clones in the tool's asset
root, and every pre-flight and run reads them there: the CLI, the Snakemake ``onstart`` gate, the
rule scripts and the web runner all reach them through the tool modules, which call
:func:`tool_asset_root`. The root is:

* the directory ``FUNSUITE_<TOOL>_DIR`` names, when that variable is set (``~`` expanded, made
  absolute). It is used even when it is missing or incomplete: an explicit directory is never
  replaced by the default one, and the pre-flight names the variable (:func:`asset_root_hint`).
  ``funsuite setup`` installs into it.
* otherwise the tool's default under one of two bases, each tool keeping the one it had before
  T89 so that existing installations keep working: :data:`THIRD_PARTY` (``third_party/`` of the
  checkout the package is installed from; every environment installs it editable) or
  :data:`HOME` (``~/.funsuite/``). Moving every tool to one base is a separate decision. The
  default is a resolved path, like the override (T138): with ``third_party`` a link (a git
  worktree, a bigger disk) every root is the real directory, so what reaches a container mount
  or a recorded provenance path is the place the files are in, never the link to it.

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
    """``third_party/`` of the checkout the package runs from: upstream clones, databases, models.

    Resolved, including ``third_party`` itself when it is a link (T138): ``__file__`` alone was.
    Nothing needs the directory to exist.
    """
    return (Path(__file__).resolve().parents[2] / "third_party").resolve()


def home_assets_dir() -> Path:
    """``~/.funsuite/``, the base of the tools whose default asset root was already there."""
    return Path.home() / ".funsuite"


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
