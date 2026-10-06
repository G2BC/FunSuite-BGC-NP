"""Parser for the anchor-gene tables written by the upstream ``smips.pl`` (T35).

SMIPS (Secondary Metabolites from InterProScan; Wolf T, Shelest V, Nath N, Shelest E,
*Bioinformatics* 2016, 32(8):1138-1143, DOI 10.1093/bioinformatics/btv713; GPL-3.0,
https://github.com/lu-p-us/smips) classifies secondary-metabolite anchor genes (PKS, NRPS,
DMATS and their hybrids) from the InterPro domains InterProScan assigns to a proteome. FunSuite
runs InterProScan and then ``smips.pl`` on its TSV (``funsuite_bgc_np.cassis.run_smips``);
this module reads what ``smips.pl`` wrote and turns every anchor gene into one single-gene
:class:`RawBGC`. Nothing here assigns a domain or decides an anchor type: every value is copied
from the two files below, whose layout is pinned to the writer code of clone ``cfbd7fc`` of
``smips.pl`` (both are written with ``Text::CSV``, TAB-separated, ``eol`` ``\\n``; any field
that contains a space, a TAB or a quote is double-quoted, lines 57-65).

* ``<input>.anchor_gene_domains.csv`` (lines 509-532): every anchor-domain instance found in
  the InterProScan input, one row per hit, header ``# ID, Domain, Start, Stop, IPR, Type,
  Annotation`` (line 511; the first cell is written as the quoted ``"# ID"``). ``Domain`` is
  the upstream label (``KS``, ``AT``, ``PP``, ``A``, ``C``, ``TE``, ``MT``, ``KR``, ``DH``,
  ``ER``, ``Cyc``, ``xPKS``, ``xNRPS``, ``Prenyltransferase``; ``%iprs``, lines 72-142),
  ``Type`` its class (``PKS``, ``NRPS``, ``PKS/NRPS``, ``DMATS``; ``%domains``, 144-163),
  ``Start`` / ``Stop`` the 1-based amino-acid positions InterProScan reported, ``IPR`` the
  InterPro accession and ``Annotation`` its description (InterProScan TSV columns 7, 8, 12 and
  13; lines 383-391). Genes that carry anchor domains but never reach an anchor type appear
  only here.
* ``<input>.anchor_genes.csv`` (lines 790-913): the anchor genes. A ``#`` legend block first
  (counts per type, the domain abbreviations, and ``'X-Y'`` distinct vs ``'X:Y'`` overlapping
  domains), then the table head ``## Gene ID, Anchor gene type, Domain arrangement, Domains``
  (line 853) and one *ragged* row per anchor gene (line 911): the gene ID, the anchor type
  (``PKS``, ``NRPS``, ``NRPS-PKS hybrid``, ``DMATS``, ``PKS-like``, ``NRPS-like``, ``NRPS-PKS
  hybrid-like``, ``PKS-like*``, ``NRPS-like*``, ``NRPS-PKS hybrid-like*``, ``KS-only``,
  ``C-only``, ``trans-AT`` and the DMATS hybrids; lines 544-711), the domain arrangement
  (labels joined by ``-``, or ``:`` when two neighbouring domains overlap, lines 876-905) and
  then one cell per domain of the form ``name=<label>, type=<class>, start=<aa>, stop=<aa>,
  ipr=<IPR|IPR...>, annotation=<text | text...>`` (lines 866-872). Overlapping or adjacent
  instances of the same label are merged upstream into one domain that lists every IPR and
  annotation (lines 743-783), so the domains here are fewer than the rows of the first file.
  The annotation text may itself contain commas, which is why the cell is parsed with the
  fixed ``name= … , type= … , start= … , stop= … , ipr= … , annotation=`` key order rather than
  split on commas. Rows are sorted by gene ID with ``Sort::Naturally`` (line 857).

Neither file carries genomic coordinates: ``smips.pl`` only knows protein IDs and amino-acid
positions. The wrapper therefore writes ``annotation.tsv`` (``gene, contig, start, stop,
strand``; 1-based inclusive; the CDS outer span of every protein it sent to InterProScan) next
to the tables, and the parser joins on the gene ID. Each anchor becomes a :class:`RawBGC` that
spans exactly that gene (SMIPS predicts anchor genes, not cluster borders, so ``metadata
["boundary_method"]`` is ``not_computed`` and the cluster around it is CASSIS's job),
``raw_class`` is the upstream anchor type verbatim, ``core_genes`` and ``all_genes`` hold the
gene, ``domains`` the merged domains of the row, ``method`` is ``upstream:smips@<clone
commit>`` read from ``<sample>_smips_runs.json`` and ``score`` is ``None`` (SMIPS reports no
score). A directory that holds the tables but no ``annotation.tsv``, or an anchor absent from
it, is an inconsistent run and raises instead of guessing a position.

Verified against a real ``smips.pl`` run: ``tests/fixtures/smips`` (README there).
"""

from __future__ import annotations

import csv
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..models import upstream_method
from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, safe_read_json

logger = logging.getLogger(__name__)

#: Upstream tool name used in ``method`` labels (``upstream:smips@<commit>``).
SMIPS_TOOL = "smips"
#: Suffixes ``smips.pl`` appends to the name of its InterProScan input (lines 790 and 509).
SMIPS_ANCHOR_GENES_SUFFIX = ".anchor_genes.csv"
SMIPS_ANCHOR_DOMAINS_SUFFIX = ".anchor_gene_domains.csv"
#: Suffixes of the files written by ``smips.pl`` next to its InterProScan input.
SMIPS_OUTPUT_SUFFIXES: tuple[str, ...] = (SMIPS_ANCHOR_GENES_SUFFIX, SMIPS_ANCHOR_DOMAINS_SUFFIX)
#: Gene coordinates the wrapper writes next to the tables (five columns, as for CASSIS).
SMIPS_ANNOTATION_FILE = "annotation.tsv"
SMIPS_ANNOTATION_COLUMNS = ("gene", "contig", "start", "stop", "strand")
#: Run manifest of the wrapper (``<sample>_smips_runs.json``).
SMIPS_MANIFEST_SUFFIX = "_smips_runs.json"
#: Header of ``.anchor_gene_domains.csv`` (line 511).
SMIPS_ANCHOR_DOMAINS_HEADER = ("# ID", "Domain", "Start", "Stop", "IPR", "Type", "Annotation")
#: Table head of ``.anchor_genes.csv`` (line 853, written as one ``## ``-prefixed line).
SMIPS_ANCHOR_GENES_HEADER = ("Gene ID", "Anchor gene type", "Domain arrangement", "Domains")
#: Separators inside a domain cell (line 871).
SMIPS_IPR_SEPARATOR = "|"
SMIPS_ANNOTATION_SEPARATOR = " | "
#: Domain-arrangement joiners (lines 880 and 894).
SMIPS_DISTINCT_JOINER = "-"
SMIPS_OVERLAP_JOINER = ":"
#: One domain cell of ``.anchor_genes.csv`` (lines 866-872). ``annotation`` is last and may
#: contain commas, so it takes the rest of the cell.
SMIPS_DOMAIN_CELL_RE = re.compile(
    r"^name=(?P<name>[^,]+), type=(?P<domain_type>[^,]+), start=(?P<start>\d+), "
    r"stop=(?P<stop>\d+), ipr=(?P<ipr>[^,]*), annotation=(?P<annotation>.*)$",
    re.DOTALL,
)
#: SMIPS predicts anchor genes only; the cluster around them is not delimited here.
SMIPS_BOUNDARY_METHOD = "not_computed"
#: Anchor types the upstream batch script ``smips2cassis.pl`` (lines 33-43) forwards to
#: ``cassis.pl`` as anchors; the wrapper lists these genes in ``<sample>_smips_anchors.txt``.
SMIPS_CASSIS_ANCHOR_TYPES: tuple[str, ...] = (
    "PKS",
    "NRPS",
    "DMATS",
    "NRPS-like",
    "NRPS-like*",
    "PKS-like",
    "PKS-like*",
    "NRPS-PKS hybrid",
    "NRPS-PKS hybrid-like*",
)


@dataclass(frozen=True)
class SmipsDomain:
    """One (merged) domain of an anchor gene, as written in ``.anchor_genes.csv``."""

    name: str
    domain_type: str
    start: int
    stop: int
    iprs: tuple[str, ...]
    annotations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": self.domain_type,
            "start": self.start,
            "stop": self.stop,
            "ipr": list(self.iprs),
            "annotation": list(self.annotations),
        }


@dataclass(frozen=True)
class SmipsAnchor:
    """One row of ``.anchor_genes.csv``."""

    gene_id: str
    anchor_type: str
    domain_arrangement: str
    domains: tuple[SmipsDomain, ...]

    @property
    def cassis_candidate(self) -> bool:
        """True when ``smips2cassis.pl`` would hand this gene to ``cassis.pl`` as an anchor."""
        return self.anchor_type in SMIPS_CASSIS_ANCHOR_TYPES


def _raw_rows(path: Path) -> list[list[str]]:
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return list(csv.reader(handle, delimiter="\t", quotechar='"'))


def _data_rows(rows: list[list[str]]) -> list[list[str]]:
    """Drop empty rows and comment rows, the way ``smips.pl`` reads its own input (line 353)."""
    return [row for row in rows if row and "".join(row).strip() and not row[0].startswith("#")]


def parse_smips_domain_cell(cell: str) -> SmipsDomain:
    """Parse one ``name=…, type=…, start=…, stop=…, ipr=…, annotation=…`` cell."""
    match = SMIPS_DOMAIN_CELL_RE.match(cell.strip())
    if match is None:
        raise ValueError(f"unrecognised smips.pl domain cell: {cell!r}")
    iprs = tuple(p for p in match.group("ipr").split(SMIPS_IPR_SEPARATOR) if p)
    annotations = tuple(
        p.strip() for p in match.group("annotation").split(SMIPS_ANNOTATION_SEPARATOR) if p.strip()
    )
    return SmipsDomain(
        name=match.group("name"),
        domain_type=match.group("domain_type"),
        start=int(match.group("start")),
        stop=int(match.group("stop")),
        iprs=iprs,
        annotations=annotations,
    )


def read_smips_anchor_genes(path: str | Path) -> list[SmipsAnchor]:
    """Read ``<input>.anchor_genes.csv`` in file order (``smips.pl`` lines 790-913)."""
    path = Path(path)
    anchors: list[SmipsAnchor] = []
    for row in _data_rows(_raw_rows(path)):
        if len(row) < 4:
            raise ValueError(
                f"{path.name}: expected 'gene, anchor type, arrangement, domain...' but got "
                f"{len(row)} cell(s): {row!r}"
            )
        gene_id, anchor_type, arrangement, *cells = (c.strip() for c in row)
        domains = tuple(parse_smips_domain_cell(cell) for cell in cells if cell)
        anchors.append(SmipsAnchor(gene_id, anchor_type, arrangement, domains))
    return anchors


def read_smips_anchor_domains(path: str | Path) -> dict[str, list[dict[str, Any]]]:
    """Read ``<input>.anchor_gene_domains.csv`` into ``{gene id: [instance, ...]}``.

    The header is verified against ``smips.pl`` line 511 so that a file of another layout is
    rejected instead of misread.
    """
    path = Path(path)
    rows = _raw_rows(path)
    if not rows or tuple(rows[0]) != SMIPS_ANCHOR_DOMAINS_HEADER:
        raise ValueError(
            f"{path.name}: header {rows[0] if rows else []!r} is not the smips.pl header "
            f"{list(SMIPS_ANCHOR_DOMAINS_HEADER)!r}"
        )
    instances: dict[str, list[dict[str, Any]]] = {}
    for row in _data_rows(rows[1:]):
        if len(row) != len(SMIPS_ANCHOR_DOMAINS_HEADER):
            raise ValueError(f"{path.name}: expected 7 cells, got {len(row)}: {row!r}")
        gene_id, domain, start, stop, ipr, domain_type, annotation = (c.strip() for c in row)
        instances.setdefault(gene_id, []).append(
            {
                "domain": domain,
                "start": int(start),
                "stop": int(stop),
                "ipr": ipr,
                "type": domain_type,
                "annotation": annotation,
            }
        )
    return instances


def read_smips_annotation(path: str | Path) -> dict[str, tuple[str, int, int, str]]:
    """Read the wrapper's ``annotation.tsv`` into ``{gene: (contig, start, end, strand)}``."""
    path = Path(path)
    genes: dict[str, tuple[str, int, int, str]] = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) != len(SMIPS_ANNOTATION_COLUMNS):
                raise ValueError(f"{path.name}: expected 5 columns, got {len(parts)}: {line!r}")
            gene, contig, start, stop, strand = parts
            genes[gene] = (contig, int(start), int(stop), strand)
    return genes


def _load_manifest(tool_dir: Path) -> dict[str, Any]:
    for candidate in sorted(tool_dir.glob(f"*{SMIPS_MANIFEST_SUFFIX}")):
        data = safe_read_json(candidate)
        if isinstance(data, dict):
            return data
    return {}


def smips_method_label(manifest: dict[str, Any]) -> str:
    """``upstream:smips@<clone commit>`` (``unknown`` when the manifest lacks the commit)."""
    version = manifest.get("tool_version") or {}
    commit = version.get("smips_commit") if isinstance(version, dict) else None
    return upstream_method(SMIPS_TOOL, str(commit)[:7] if commit else "unknown")


class SMIPSParser(BaseParser):
    """Reads the ``smips.pl`` anchor tables of ``results/<sample>/smips/``."""

    tool_name = "SMIPS"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return any(
            entry.is_file() and entry.name.endswith(SMIPS_ANCHOR_GENES_SUFFIX)
            for entry in tool_dir.iterdir()
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        if not self.can_parse(tool_dir):
            return []

        annotation_path = tool_dir / SMIPS_ANNOTATION_FILE
        if not annotation_path.is_file():
            raise FileNotFoundError(
                f"SMIPS output in {tool_dir} has no {SMIPS_ANNOTATION_FILE}: smips.pl reports "
                "protein IDs only, and the gene coordinates come from the annotation the "
                "wrapper writes (funsuite smips). Re-run the wrapper instead of copying the "
                "smips.pl tables by hand."
            )
        annotation = read_smips_annotation(annotation_path)
        manifest = _load_manifest(tool_dir)
        method = smips_method_label(manifest)
        if not manifest:
            logger.warning(
                "%s: no %s manifest found; the method label carries no clone commit",
                tool_dir,
                SMIPS_MANIFEST_SUFFIX,
            )
        parameters = manifest.get("parameters") if isinstance(manifest.get("parameters"), dict) else {}

        results: list[RawBGC] = []
        for genes_file in sorted(p for p in tool_dir.iterdir() if p.name.endswith(SMIPS_ANCHOR_GENES_SUFFIX)):
            prefix = genes_file.name[: -len(SMIPS_ANCHOR_GENES_SUFFIX)]
            domains_file = tool_dir / f"{prefix}{SMIPS_ANCHOR_DOMAINS_SUFFIX}"
            instances = read_smips_anchor_domains(domains_file) if domains_file.is_file() else {}
            for anchor in read_smips_anchor_genes(genes_file):
                located = annotation.get(anchor.gene_id)
                if located is None:
                    raise ValueError(
                        f"SMIPS anchor '{anchor.gene_id}' ({genes_file.name}) is not listed in "
                        f"{SMIPS_ANNOTATION_FILE}; the tables and the annotation come from "
                        "different runs."
                    )
                contig, start, end, strand = located
                metadata: dict[str, Any] = {
                    "anchor": anchor.gene_id,
                    "anchor_type": anchor.anchor_type,
                    "domain_arrangement": anchor.domain_arrangement,
                    # the wrapper writes '+' or '-' only; any other column is "not recorded" (0), never forward (T183)
                    "strand": {"+": 1, "-": -1}.get(strand, 0),
                    "domain_count": len(anchor.domains),
                    "domain_instances": instances.get(anchor.gene_id, []),
                    "boundary_method": SMIPS_BOUNDARY_METHOD,
                    "cassis_anchor_candidate": anchor.cassis_candidate,
                    "source_file": genes_file.name,
                    "interproscan": parameters.get("interproscan"),
                    "tool_version": manifest.get("tool_version"),
                    "citation": manifest.get("citation"),
                }
                results.append(
                    RawBGC(
                        tool_name=self.tool_name,
                        original_id=anchor.gene_id,
                        scaffold=standardize_scaffold_name(contig, known_scaffolds),
                        start=start,
                        end=end,
                        raw_class=anchor.anchor_type,
                        score=None,
                        method=method,
                        core_genes=[anchor.gene_id],
                        all_genes=[anchor.gene_id],
                        domains=[domain.to_dict() for domain in anchor.domains],
                        metadata=metadata,
                    )
                )
        return results
