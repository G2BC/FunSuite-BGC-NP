"""Parser for a single-genome ``starfish`` run (T31): candidate captains, never elements.

starfish (Gluck-Thaler & Vogan, *Nucleic Acids Research* 2024, 52(10):5496-5513, DOI
10.1093/nar/gkae327; https://github.com/egluckthaler/starfish; AGPL-3.0) delimits a Starship
by aligning its flanks against the same site left empty in *another* genome. FunSuite has one
genome per sample, so the wrapper (``funsuite_bgc_np.starfish``, T30) runs only ``annotate →
consolidate → sketch`` and the tutorial's captain-family ``hmmsearch``. This module reads those
outputs and returns one :class:`RawStarfishCaptain` per candidate captain. Nothing here predicts
a gene, assigns a family or places a boundary: every value is copied from the files below.

Every path comes from ``funsuite_starfish_run.json`` (relative to the run directory); the
layouts are pinned against the real run in ``tests/fixtures/starfish`` (starfish 1.1.0 on
*A. fumigatus* Af293) and the writer code of clone ``37a0544``:

* ``geneFinder/<ome>.bed`` (``sketch``, ``Print_bed`` in ``main/sketch``): 8 TAB-separated
  columns, no header: contig, begin, end, gene ID, query tags (``tyr``, or ``.`` for a
  non-captain gene inside a neighbourhood), strand (``+``/``-``), neighbourhood ID
  (``<ome>_s<NNNNN>``) and functional annotations (``.``; filled only by ``sketch -a``, which
  FunSuite never passes). Begin and end are the GFF columns 4 and 5 copied verbatim, so this
  BED is **1-based inclusive**, unlike UCSC BED. Each ``tyr`` row is a candidate captain. Its
  neighbourhood span is the lowest begin to the highest end over every row with that ID, as
  ``sketch`` measures ``size.bp`` in ``<ome>.mat``. It is a *sketch neighbourhood, not element
  boundaries*.
* ``geneFinder/<ome>_tyr.<set>.ids`` (``annotate``; ``<set>`` is ``filt_intersect``, or ``filt``
  for a genome without gene models): ``gene ID<TAB>tyr``, the candidate captains given to
  ``sketch``. Each one must appear exactly once as a ``tyr`` row of the BED.
* Gene origin: ``<ome>_tyr.filt.old2new.ids`` (``metaeuk ID<TAB><ome>_tyr<N>``) lists every gene
  metaeuk predicted, and ``<ome>_tyr.filt_intersect.new2overlap.ids`` (``<ome>_tyr<N><TAB><ome>_
  <existing gene>``) the ones renamed to an input gene model they overlap. The first give
  ``gene_origin: "predicted"``, the second ``"existing"`` (their coordinates stay metaeuk's).
* ``geneFinder/<ome>_tyr_vs_YRsuperfams.out`` (``hmmsearch --tblout``): whitespace-aligned;
  column 1 is the captain, 3 the ``YRsuperfams.p1-512.hmm`` profile, 5 and 6 the full-sequence
  E-value and bit score. The family is the tutorial's selection,
  ``perl -p -e 's/ +/\\t/g' | cut -f1,3,5 | grep -v '#' | sort -k3,3g | awk '!x[$1]++'``: the
  lowest full-sequence E-value per captain, ties broken as ``LC_ALL=C sort`` does, by a byte
  comparison of the cut line (so by profile name). See :func:`select_family_hits`.
* ``input/contig_map.tsv`` and ``input/gene_map.tsv`` (T30): the starfish IDs mapped back to the
  input's. A metaeuk-predicted gene is not in ``gene_map.tsv`` and keeps its upstream name
  without the ``<genomeID>_`` prefix (``tyr11``). Neighbourhood IDs lose that prefix too.

Fields that stay ``null``: ``captain_family``, ``family_evalue`` and ``family_bitscore`` when a
captain has no profile hit at E ≤ 0.001; ``boundaries`` always (``boundary_method:
"not_computed"``, ``scope: "single-genome"``). ``method`` is ``upstream:starfish@<version>``
from the manifest.

Never read: the element files of ``summarize``, ``insert`` and ``flank`` (``.elements.*``,
``.insert.*``, ``.flank.*``) need at least two genomes. A directory holding them without a
single-genome manifest raises :class:`StarfishScopeError`. The files of the Python engine
deleted in T17 (``starfish_elements.tsv``, ``starfish_summary.json``) are not recognised.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any, NamedTuple

from ..models import upstream_method
from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, RawStarfishCaptain, RawStarship, safe_read_json

#: Upstream tool name used in ``method`` labels (``upstream:starfish@<version>``).
STARFISH_TOOL = "starfish"
#: Run manifest the wrapper writes last (``funsuite_bgc_np.starfish.STARFISH_MANIFEST``).
STARFISH_MANIFEST = "funsuite_starfish_run.json"
#: The only scope the wrapper runs (``funsuite_bgc_np.starfish.STARFISH_SCOPE``).
STARFISH_SCOPE = "single-genome"
#: ``annotate -i`` tag of the candidate captains, in the ``.ids`` file and BED column 5.
STARFISH_CAPTAIN_TAG = "tyr"
#: ``hmmsearch -E`` of the family search: a hit above this E-value is not a family.
STARFISH_FAMILY_MAX_EVALUE = 0.001
#: Name parts of the element-finder files (``summarize``, ``insert``, ``flank``).
STARFISH_MULTI_GENOME_MARKERS: tuple[str, ...] = (".elements.", ".insert.", ".flank.")
STARFISH_OUT_OF_SCOPE = (
    "multi-genome starfish element calls are outside FunSuite's single-genome scope"
)

_SPACE_RUN = re.compile(r" +")
_STRANDS = {"+": 1, "-": -1}


class StarfishScopeError(ValueError):
    """Element-finder output found where FunSuite expects a single-genome run."""


class StarfishFamilyHit(NamedTuple):
    """Best ``YRsuperfams.p1-512.hmm`` hit of one captain (full-sequence values)."""

    profile: str
    evalue: float
    bitscore: float


def select_family_hits(
    lines: Iterable[str], max_evalue: float = STARFISH_FAMILY_MAX_EVALUE
) -> dict[str, StarfishFamilyHit]:
    """The tutorial's best family hit per target of an ``hmmsearch --tblout`` table.

    Reproduces ``perl -p -e 's/ +/\\t/g' | cut -f1,3,5 | grep -v '#' | LC_ALL=C sort -k3,3g |
    awk '!x[$1]++'``: runs of spaces become TABs, fields 1, 3 and 5 are kept, any cut line
    holding ``#`` is dropped, rows are ordered by E-value and then, as ``sort`` does for equal
    keys, by the bytes of the whole cut line, and the first row of each target wins. Hits above
    ``max_evalue`` are not families (the search already ran with ``-E 0.001``).
    """
    rows: list[tuple[float, bytes, str, str, float]] = []
    for line in lines:
        fields = _SPACE_RUN.sub("\t", line.rstrip("\r\n")).split("\t")
        cut = "\t".join(fields[i] for i in (0, 2, 4) if i < len(fields))
        if not cut.strip() or "#" in cut:
            continue
        if len(fields) < 6:
            raise ValueError(f"hmmsearch --tblout row with fewer than 6 columns: {line!r}")
        target, profile, evalue_text, score_text = fields[0], fields[2], fields[4], fields[5]
        try:
            evalue, score = float(evalue_text), float(score_text)
        except ValueError as exc:
            raise ValueError(f"hmmsearch --tblout row with a non-numeric E-value or score: {line!r}") from exc
        if evalue <= max_evalue:
            rows.append((evalue, cut.encode("utf-8"), target, profile, score))
    rows.sort(key=lambda row: (row[0], row[1]))
    best: dict[str, StarfishFamilyHit] = {}
    for evalue, _, target, profile, score in rows:
        best.setdefault(target, StarfishFamilyHit(profile, evalue, score))
    return best


def load_single_genome_manifest(tool_dir: Path) -> dict[str, Any] | None:
    """The wrapper's run manifest when it records ``scope: "single-genome"``, else ``None``."""
    data = safe_read_json(tool_dir / STARFISH_MANIFEST)
    if isinstance(data, dict) and data.get("scope") == STARFISH_SCOPE:
        return data
    return None


def _multi_genome_files(tool_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in tool_dir.rglob("*")
        if path.is_file() and any(marker in path.name for marker in STARFISH_MULTI_GENOME_MARKERS)
    )


def _read_rows(path: Path, columns: int) -> list[list[str]]:
    """TAB-separated rows with exactly ``columns`` fields; blank lines are skipped."""
    if not path.is_file():
        raise FileNotFoundError(f"starfish output named by the run manifest is missing: {path}")
    rows = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            fields = line.split("\t")
            if len(fields) != columns:
                raise ValueError(f"{path}:{number}: expected {columns} TAB-separated columns, got {len(fields)}")
            rows.append(fields)
    return rows


def _read_map(path: Path, key: str, value: str) -> dict[str, str]:
    """One column of a T30 ID map (``contig_map.tsv`` / ``gene_map.tsv``) keyed by another."""
    if not path.is_file():
        raise FileNotFoundError(f"starfish ID map named by the run manifest is missing: {path}")
    with open(path, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None or key not in reader.fieldnames or value not in reader.fieldnames:
            raise ValueError(f"{path} lacks the {key!r} / {value!r} columns")
        return {row[key]: row[value] for row in reader}


def _gene_origins(run_dir: Path, ids_file: str, gene_set: str) -> dict[str, str]:
    """``predicted`` for the IDs of ``.filt.old2new.ids``, ``existing`` for renamed ones."""
    stem = ids_file.removesuffix(f".{gene_set}.ids")
    origins = {new_id: "predicted" for _, new_id in _read_rows(run_dir / f"{stem}.filt.old2new.ids", 2)}
    if gene_set == "filt_intersect":
        for renamed, existing in _read_rows(run_dir / f"{stem}.filt_intersect.new2overlap.ids", 2):
            origins.pop(renamed, None)
            origins[existing] = "existing"
    return origins


def _manifest_method(manifest: dict[str, Any]) -> str:
    label = manifest.get("method")
    prefix = f"upstream:{STARFISH_TOOL}@"
    if not isinstance(label, str) or not label.startswith(prefix):
        raise ValueError(f"starfish run manifest has no '{prefix}<version>' method: {label!r}")
    return upstream_method(STARFISH_TOOL, label.removeprefix(prefix))


class StarfishParser(BaseParser):
    """Reads the candidate captains of a single-genome ``starfish`` run; calls no BGC."""

    tool_name = "starfish"

    def can_parse(self, tool_dir: Path) -> bool:
        """True for a run directory with a single-genome manifest.

        Raises :class:`StarfishScopeError` for element-finder output without that manifest,
        so consolidation stops instead of skipping it silently.
        """
        if not tool_dir.is_dir():
            return False
        if load_single_genome_manifest(tool_dir) is not None:
            return True
        found = _multi_genome_files(tool_dir)
        if found:
            names = ", ".join(str(p.relative_to(tool_dir)) for p in found[:5])
            raise StarfishScopeError(
                f"{STARFISH_OUT_OF_SCOPE}: {tool_dir} holds {names}"
                f"{' …' if len(found) > 5 else ''} and no {STARFISH_MANIFEST} with scope "
                f"{STARFISH_SCOPE!r}. starfish delimits elements only against other genomes; "
                "FunSuite reads the candidate captains of 'funsuite starfish' runs only."
            )
        return False

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        """starfish calls no BGC: always ``[]`` (out-of-scope directories still raise)."""
        self.can_parse(tool_dir)
        return []

    def parse_starships(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawStarship]:
        """Always ``[]``: element records need at least two genomes (T77 decides ``RawStarship``)."""
        self.can_parse(tool_dir)
        return []

    def parse_candidate_captains(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawStarfishCaptain]:
        """One record per ``tyr`` row of the ``sketch`` BED, in BED order."""
        if not self.can_parse(tool_dir):
            return []
        manifest = load_single_genome_manifest(tool_dir)
        assert manifest is not None
        outputs, files = manifest.get("outputs") or {}, manifest.get("files") or {}
        genome_id, separator = manifest.get("genome_id"), manifest.get("separator")
        if not genome_id or not separator:
            raise ValueError(f"{tool_dir / STARFISH_MANIFEST} lacks genome_id or separator")
        prefix = f"{genome_id}{separator}"
        method = _manifest_method(manifest)

        ids_file, gene_set = outputs.get("ids"), outputs.get("annotate_set")
        if not ids_file or gene_set not in ("filt_intersect", "filt"):
            raise ValueError(f"{tool_dir / STARFISH_MANIFEST} names no annotate .ids file")
        captain_ids = [gene for gene, _ in _read_rows(tool_dir / ids_file, 2)]
        if not captain_ids:
            return []
        if not outputs.get("sketch_bed") or not outputs.get("family_tblout"):
            raise ValueError(
                f"{tool_dir / STARFISH_MANIFEST}: {len(captain_ids)} candidate captain(s) but no "
                "sketch BED or family hmmsearch table"
            )

        bed = _read_rows(tool_dir / outputs["sketch_bed"], 8)
        spans: dict[str, tuple[str, int, int]] = {}
        for contig, begin, end, _gene, _tags, _strand, hood, _ann in bed:
            seen = spans.get(hood)
            if seen is None:
                spans[hood] = (contig, int(begin), int(end))
            elif seen[0] != contig:
                raise ValueError(f"sketch neighbourhood {hood} spans contigs {seen[0]} and {contig}")
            else:
                spans[hood] = (contig, min(seen[1], int(begin)), max(seen[2], int(end)))
        captain_rows = [row for row in bed if STARFISH_CAPTAIN_TAG in row[4].split(",")]
        bed_ids = [row[3] for row in captain_rows]
        if sorted(bed_ids) != sorted(set(captain_ids)) or len(captain_ids) != len(set(captain_ids)):
            raise ValueError(
                f"the {STARFISH_CAPTAIN_TAG} rows of {outputs['sketch_bed']} ({len(bed_ids)}) do not "
                f"match the candidate captains of {ids_file} ({len(captain_ids)}) one to one"
            )

        with open(tool_dir / outputs["family_tblout"], encoding="utf-8") as handle:
            families = select_family_hits(handle)
        origins = _gene_origins(tool_dir, ids_file, gene_set)
        contigs = _read_map(tool_dir / files["contig_map"], "starfish_contig", "contig")
        genes = _read_map(tool_dir / files["gene_map"], "starfish_gene", "gene_id")

        def _strip(starfish_id: str, what: str) -> str:
            if not starfish_id.startswith(prefix):
                raise ValueError(f"starfish {what} {starfish_id!r} lacks the genomeID prefix {prefix!r}")
            return starfish_id.removeprefix(prefix)

        captains = []
        for contig, begin, end, gene, _tags, strand, hood, _ann in captain_rows:
            if contig not in contigs:
                raise ValueError(f"contig {contig!r} of {gene} is not in {files['contig_map']}")
            if strand not in _STRANDS:
                raise ValueError(f"candidate captain {gene} has strand {strand!r}, not '+' or '-'")
            if gene not in origins:
                raise ValueError(f"candidate captain {gene} is in neither .old2new.ids nor .new2overlap.ids")
            family = families.get(gene)
            _, hood_start, hood_end = spans[hood]
            captains.append(
                RawStarfishCaptain(
                    gene_id=genes.get(gene) or _strip(gene, "gene"),
                    contig=standardize_scaffold_name(contigs[contig], known_scaffolds),
                    start=int(begin),
                    end=int(end),
                    strand=_STRANDS[strand],
                    neighbourhood_id=_strip(hood, "neighbourhood"),
                    neighbourhood_start=hood_start,
                    neighbourhood_end=hood_end,
                    gene_origin=origins[gene],
                    captain_family=family.profile if family else None,
                    family_evalue=family.evalue if family else None,
                    family_bitscore=family.bitscore if family else None,
                    method=method,
                )
            )
        return captains
