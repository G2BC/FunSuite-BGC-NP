"""PIKAChU's own SVG drawing of a SMILES: the picture of antiSMASH's core structure on the Chemical Structure tab (T245).

antiSMASH's HTML output draws the core structure it predicts for an NRPS/PKS region; FunSuite records that SMILES as a
hint (T229, decision D15) and, since T245, draws it once in Chemical Structure so that the web page can show it as a picture. The
drawing is upstream's, never FunSuite's: this module wraps **one call**, PIKAChU's
``pikachu.general.svg_from_smiles(smiles, svg_out)`` (pikachu-chem 1.1.6, ``pikachu/general.py``; documented in the
PIKAChU wiki, "Getting started", section "Drawing SMILES strings": ``svg_from_smiles(smiles, 'benzene.svg')`` "save[s]
the .svg ... image"), which parses the SMILES with ``read_smiles``, positions the atoms with PIKAChU's ``Drawer`` and
writes the SVG with ``Drawer.write_svg`` (its own SVG writer, not matplotlib's, so the file carries no date and no random
id: the same SMILES gives the same bytes, whatever ``PYTHONHASHSEED``). RAIChU draws its structures with the same
``Drawer`` (``raichu.drawing.drawer.RaichuDrawer`` subclasses it). PIKAChU writes a wildcard atom (``[*]``, a module whose
substrate nobody called) as a ``*`` label, so a fragment is drawn as the fragment it is.

Nothing here computes, scores or classifies a structure and nothing is drawn by FunSuite: the only checks are around
the call, because PIKAChU's parser is lenient (``"C1CC("`` parses as propane, ``"C["`` gives a structure with no atom,
``"not-a-smiles"`` raises a ``KeyError``): a SMILES it cannot parse, a structure with no atom and an SVG with nothing
drawn in it are a :class:`StructureDrawingError` with the reason, never a picture. PIKAChU is imported, never
installed: it comes with the ``structure`` extra (``workflow/envs/raichu.yaml`` and the root ``environment.yml``); a
missing one is a :class:`StructureDrawingUnavailable`.
"""

from __future__ import annotations

import os
import re
from importlib import metadata as importlib_metadata
from pathlib import Path

from .consolidation.models import upstream_method

#: The distribution whose call draws the picture (the ``upstream:<tool>@<version>`` label of the drawing).
DRAWING_TOOL = "pikachu-chem"
#: The one upstream call this module wraps, named in the error messages and the docs.
DRAWING_CALL = "pikachu.general.svg_from_smiles"
#: A drawn element of PIKAChU's SVG writer: a bond line or an atom label. An SVG with neither drew nothing.
_DRAWN_ELEMENT = re.compile(r"<(?:line|text|polygon|path)\b")


class StructureDrawingError(ValueError):
    """PIKAChU could not draw this SMILES; the message says why (the record keeps the SMILES as text)."""


class StructureDrawingUnavailable(RuntimeError):
    """PIKAChU cannot be imported: no SMILES of the run can be drawn (nothing is installed at run time)."""


def drawing_method() -> str:
    """``upstream:pikachu-chem@<installed version>``: the provenance of a drawing (``svg_method`` of the hint)."""
    try:
        version = importlib_metadata.version(DRAWING_TOOL)
    except importlib_metadata.PackageNotFoundError:
        version = "unknown"
    return upstream_method(DRAWING_TOOL, version)


def draw_smiles_svg(smiles: str, out_file: Path | str) -> str:
    """Draw ``smiles`` into ``out_file`` with :data:`DRAWING_CALL` and return the SVG text PIKAChU wrote.

    Raises :class:`StructureDrawingError` for an empty SMILES, one PIKAChU cannot parse, a structure with no atom (its
    lenient parser accepts some malformed strings), a drawing call that raises and an SVG with nothing drawn in it; the
    file is then removed, so no half drawing is left beside the report. Raises :class:`StructureDrawingUnavailable` when
    PIKAChU cannot be imported. The parent directory of ``out_file`` must exist.
    """
    text = smiles.strip()
    if not text:
        raise StructureDrawingError("the SMILES is empty")
    os.environ.setdefault("MPLBACKEND", "Agg")  # PIKAChU's drawing module imports pyplot; nothing opens a window
    try:
        from pikachu.general import read_smiles, svg_from_smiles
    except ImportError as exc:  # pragma: no cover - guarded by the pre-flight of the Chemical Structure environment
        raise StructureDrawingUnavailable(
            f"the drawing needs PIKAChU (`{DRAWING_TOOL}`, {DRAWING_CALL}); it comes with the `structure` extra in "
            f"workflow/envs/raichu.yaml and environment.yml. Nothing is installed at run time ({exc})"
        ) from exc
    try:
        structure = read_smiles(text)
    except Exception as exc:  # noqa: BLE001 - PIKAChU raises assorted types (KeyError, IndexError, its own errors)
        raise StructureDrawingError(f"PIKAChU could not parse it ({type(exc).__name__}: {exc})") from exc
    if structure is None or not structure.atoms:
        raise StructureDrawingError("PIKAChU parsed no atom from it")
    target = Path(out_file)
    try:
        svg_from_smiles(text, str(target))
        svg = target.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - the drawer raises assorted types; an OSError of our own file is one too
        target.unlink(missing_ok=True)
        raise StructureDrawingError(f"{DRAWING_CALL} raised {type(exc).__name__}: {exc}") from exc
    if "<svg" not in svg or not _DRAWN_ELEMENT.search(svg):
        target.unlink(missing_ok=True)
        raise StructureDrawingError(f"{DRAWING_CALL} wrote an SVG with nothing drawn in it")
    return svg
