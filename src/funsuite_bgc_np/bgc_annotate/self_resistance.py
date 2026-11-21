"""BGC Annotate: the ``self_resistance`` annotator, the two-allele duplicated-core-gene test (T692, board decision 79; ``docs/bgc_annotate.md`` §33.7).

**What it claims, and what it does not (T689 D1, D3).** This is the R2 criterion of the resistance submodule: a gene of a consolidated BGC that matches a
conserved single-copy BUSCO marker of the sample's lineage above that marker's own score cutoff, **plus at least one further copy of the same marker outside every
BGC of the same assembly**. It is the one half of the ARTS / FunARTS method with a fungal track record (the two-allele formulation of Jenkinson 2023, restated by
FRIGG, ``docs/bgc_annotate.md`` §9.1) that FunSuite can build from assets it controls: HMMER 3.4 (pyhmmer, in process), the BUSCO odb12.2 class-level datasets
``funsuite setup --tools busco_lineages`` installs (T691, T701: the eight fungal datasets, lean) and arithmetic. **It is not the reimplementation of a wrapped tool's algorithm** (the copy counting and the
interval test are FunSuite's, not BUSCO's), so every row carries ``method`` ``funsuite-heuristic:two-allele-core-duplication``. A row **flags the cluster** and never
sets a role, a level or a class: ``self_resistance_candidate`` is E3 at most and ``bgc_colocation`` E4, both in the policies' ``never_informs_level`` (T689 D3 = A). A
BUSCO marker is a proxy for essentiality, not essentiality, and a hit is a hypothesis: duplication is background in fungi (lineage-specific expansions of CYP51, SDH,
HMG-CoA reductase and the transporter families cross any copy-number threshold for reasons unconnected to chemistry), which is why the test is the two-allele
condition and not a copy number, and why every row records the family (the marker), every copy and its distance to the BGC boundary.

**Decided exclusions (T692 items 7 and 8, ``docs/bgc_annotate.md`` §33.6).** No horizontal-gene-transfer / phylogenetic-incongruence criterion (FunARTS does not
implement one; in Pezizomycotina, and especially in Starship-bearing genomes, incongruence indicates mobility rather than resistance; it would add RAxML, MAFFT,
trimAl, ASTRAL and RANGER-DTL for a signal with no fungal validation), and no domain-of-unknown-function mode (FunARTS's 369 MB of models that produce candidates
with no resistance evidence of any kind).

**How BUSCO's own cutoffs are applied (read from the source on 2026-11-04, BUSCO 6.1.0, ``src/busco/busco_tools/hmmer.py`` of GitLab ezlab/busco at commit
``2494e27634``; the file at tag ``6.1.0`` and at the head of the repository are the same bytes).** BUSCO runs ``hmmsearch --domtblout <out> --cpu 1 <marker>.hmm
<proteins>`` once per marker with HMMER's own defaults (``-E 10``, ``--domE 10``, ``--incE 0.01``, ``--incdomE 0.01``; no ``--cut_*``), reads the domain table and takes,
for each target, the **full-sequence bit score** (column 8) and the target length (``tlen``) and the profile length (``qlen``). ``parse_hmmer_output``: a target whose score
is **below** the marker's ``scores_cutoff`` is discarded, so a hit counts at or above it. ``_sort_matches``, for a dataset that has a ``lengths_cutoff`` file (odb12.2 and
later: its two columns are a median and a scaled MAD, not a mean and a standard deviation), with ``size = tlen``: ``margin = min(25, 2 * smad)``, ``lower = min(0.9 *
median, median - margin, 0.8 * qlen)``, ``upper = 1.5 * median``; ``lower <= size <= upper`` is a *complete* match, ``size > upper`` a *very large* one and anything shorter a
*fragmented* one. ``_remove_duplicates``: a gene that matches several markers is kept for one: the marker of the best-ranked class (complete, then very large, then
fragmented) and, within a class, the highest score. ``consolidate_busco_lists``: complete and very large matches are the copies BUSCO counts (single-copy or multi-copy); a
fragmented match is listed apart and is no duplicate. This module applies exactly those: the score cutoff, the class by the odb12.2 length rule, the one-marker-per-gene
assignment, and counts complete and very large matches as copies (``count_fragmented_matches`` is a constant, False). **It does not apply BUSCO's last filter**
(``_remove_low_scoring_matches``: a match scoring under 85 % of the best match of its marker is dropped), because that filter exists to keep a distant paralog from being
called a duplicate, and a diverged second allele is exactly what this test looks for; each copy's ``score_fraction_of_top`` is recorded so T696 can measure the effect.

**The proteome.** The out-of-cluster allele is the point, so the whole proteome is searched, not the BGC scope. BGC Annotate's scope is the genes of the consolidated BGCs; the
proteins of the assembly are read from ``consolidated/fungi_bgc_consolidated.gbk``, which BGC Mining writes beside its report as the complete assembly the consolidation read
(the input's records and gene models cut to their identity, ``/translation`` kept), with the same rules BGC Annotate's scope uses (a ``/translation`` as written, one derived from
the sequence when the input has none, none for a pseudogene or a translation with an internal stop; the first CDS of a locus tag, so alternative isoforms of one gene are not
copies). Its size and source are recorded in the tool run (``command``, ``inputs``) and in ``metadata.annotator_summaries.self_resistance.proteome``.

**A Gene Prediction single-sequence input (T689 D5, narrowed by the user on 2026-11-06, card T698).** The element's own proteome is searched as a genome's is. The test needs a copy of a
marker in a gene of a BGC before it looks for a second one, so **when no gene of a BGC carries a copy the test cannot fire whatever the host assembly holds: the element is
``assessed``** with no row, as a genome with no such gene is. **When one does, its second allele would be in the host assembly, which is not in the input: the test is
*undefined*, not negative** (D5's reason): no candidate and no co-location is written and the tool run says ``not_assessable: single_sequence_input`` with the genes that carry a
copy in the summary (card T698 holds the test against the host assembly). Either way the datasets and the taxonomy are read, so the pre-flight of a Gene Prediction run verifies them as a
genome's does (T701's exemption is gone).

**The curated target panel (T693, ``docs/bgc_annotate.md`` §33.8).** A candidate whose protein belongs to a family of ``resources/resistance/self_resistance_targets.yaml`` (assigned from the
``domain`` rows of ``interproscan_ingest`` of the same step run: ``Annotator.reads_rows``, no new scan) gains ``target_family`` and the configurations documented elsewhere for it (compound, species,
evidence type, references). It **interprets and never strengthens**: the row stays E3, the panel creates no candidate (a match on a ``bgc_colocation`` gene or on a gene that is no BUSCO marker
produces nothing) and its wording is "a configuration documented elsewhere", never a mode of action of this cluster (R3 is not computable). The panel and the matched domain rows are in the
*reading key*, so a new panel or a new InterProScan run re-reads the kept hits and runs no search.

**Cache.** The rows are made from three things: the raw output of the search (``proteome.tsv``, the proteome with its coordinates; ``hmmsearch_hits.tsv``, every hit at or above
BUSCO's cutoff; ``search.json``), kept under ``raw/self_resistance/<chunk>/``, the BGC membership of the genes and the rule. The cache key is the dataset (its pinned version, md5 and
content digest, the sha256 of its ``scores_cutoff``), pyhmmer and the proteome's source file; the *reading key* (T333) is the length rule's file, the rule's constants, the
lineage choice and the BGCs, so a new constant or a re-consolidated BGC set re-reads the kept hits and runs no search (:meth:`SelfResistance.reread`).
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from Bio import SeqIO

from .. import __version__ as FUNSUITE_VERSION
from .. import busco_lineages as busco
from .. import taxon_relation as taxrel
from ..annotation_contract import NoUsableTranslation, normalize_translation
from ..annotation_contract import sequence_key as protein_sequence_key
from ..annotation_contract import vocabulary
from ..captain_words import STEP_0_INPUT
from ..consolidation.genome_io import derive_cds_translation, feature_has_translation, feature_is_pseudo
from ..consolidation.models import AnnotationDatabase
from ..consolidation.ontology import scaffold_version_stem
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit
from ..taxonomy import TOOL as TAXONOMY_TOOL
from ..taxonomy import Taxonomy
from . import self_resistance_panel as target_panel
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    BgcInput,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    register_annotator,
)

ANNOTATOR = "self_resistance"
TOOL = "funsuite"  # a FunSuite rule: HMMER's hits are an input, the decision is FunSuite's
METHOD = "funsuite-heuristic:two-allele-core-duplication"
CANDIDATE = "self_resistance_candidate"
COLOCATION = "bgc_colocation"
#: The code a Gene Prediction single-sequence input records when a gene of a BGC carries a marker copy (T689 D5, narrowed by T698); the tool run's reason is ``not_assessable: <this key>: <sentence>``.
NOT_ASSESSABLE = "single_sequence_input"
NOT_ASSESSABLE_SENTENCE = (
    "the input is a single Gene Prediction sequence and a gene of its BGCs carries a copy of a conserved single-copy BUSCO marker, whose second allele would be in the host "
    "assembly, which is not in the input: the two-allele test is undefined for it, not negative; no candidate and no co-location is written, and a test against the host assembly "
    "is not built yet (card T698)"
)
#: The code of a sample with no BGC (T823: a BGC exists only when a BGC Mining detector called it, so a Starship no detector called has none): the test needs a gene of a BGC, so it is
#: undefined, not negative; the tool run's reason is ``not_assessable: <this key>: <sentence>``, the same shape as the single-sequence code above, so the resistance blocks read it the same way.
NOT_ASSESSABLE_NO_BGC = "no_bgc"
NOT_ASSESSABLE_NO_BGC_SENTENCE = (
    "the sample has no BGC (no BGC Mining detector called one), so there is no gene of a BGC to test for a second allele: the two-allele test is undefined for it, not negative; "
    "no candidate and no co-location is written"
)
#: The rule of a Gene Prediction input, recorded in its summary and reading key (the user's narrowing of T689 D5 on 2026-11-06, card T698).
SINGLE_SEQUENCE_RULE = (
    "T698 (the user's narrowing of T689 D5, 2026-11-06): a Gene Prediction single sequence is assessed when no gene of its BGCs carries a marker copy (the test cannot fire "
    "whatever the host assembly holds) and not assessable when one does (the second allele would be in the host assembly)"
)
#: What the summary of an assessed Gene Prediction input says.
SINGLE_SEQUENCE_ASSESSED_NOTE = (
    "No gene of a BGC of this Gene Prediction sequence carries a copy of a marker, so the two-allele test cannot fire on it whatever its host assembly holds: assessed, no candidate."
)
#: What the rows and the summary say a marker is (never "essential").
ESSENTIALITY_NOTE = "A BUSCO marker is a conserved single-copy gene, a proxy for essentiality and not essentiality; a duplicated one in a BGC is a hypothesis about the cluster, never a gene role."
CLAIM = "R2 (T689): a copy of a conserved single-copy BUSCO marker inside a BGC with a further copy outside every BGC; it flags the cluster and never sets a role, a level or a class"
RAW_VERSION = "1"  # the layout of the kept files below; in the cache key

PROTEOME_FILE = "proteome.tsv"
HITS_FILE = "hmmsearch_hits.tsv"
SEARCH_FILE = "search.json"

#: HMMER's own defaults, which BUSCO runs ``hmmsearch`` with (its ``configure_job`` passes no threshold option); pyhmmer's ``hmmsearch`` takes the same defaults.
HMMER_OPTIONS = {"E": 10.0, "domE": 10.0, "incE": 0.01, "incdomE": 0.01}
#: BUSCO's rule, as this module applies it (the sentence the cache key and the report hold).
CUTOFF_RULE = (
    "BUSCO 6.1.0 hmmer.py: a hit counts at a full-sequence bit score at or above the marker's scores_cutoff; its class is complete, very_large or fragmented by the odb12.2 "
    "length rule on the protein length (lengths_cutoff: median and scaled MAD); a protein is assigned to one marker (best class, then best score); complete and very_large "
    "matches are copies; BUSCO's 85 %-of-the-top filter is not applied (score_fraction_of_top is recorded)"
)
BUSCO_SOURCE = "https://gitlab.com/ezlab/busco/-/blob/6.1.0/src/busco/busco_tools/hmmer.py (commit 2494e27634eb96a57178cedd60fbafd9f274b36a, read 2026-11-04)"
#: How many markers one pass of pyhmmer takes before the step's time limit is looked at again.
SEARCH_BATCH = 256

COMPLETE, VERY_LARGE, FRAGMENTED = "complete", "very_large", "fragmented"
_CLASS_RANK = {COMPLETE: 0, VERY_LARGE: 1, FRAGMENTED: 2}


# --------------------------------------------------------------------------------------------------------------------
# The rule and the data it works on


@dataclass(frozen=True)
class Rule:
    """The constants of the test (``TOOL_DEFAULTS["self_resistance"]``, provisional until T696)."""

    version: str
    min_outside_copies: int
    count_fragmented_matches: bool

    @classmethod
    def from_defaults(cls) -> Rule:
        values = TOOL_DEFAULTS[ANNOTATOR]
        return cls(str(values["rule_version"]), int(values["min_outside_copies"]), bool(values["count_fragmented_matches"]))

    def record(self) -> dict[str, Any]:
        return {
            "rule_version": self.version,
            "method": METHOD,
            "min_outside_copies": self.min_outside_copies,
            "count_fragmented_matches": self.count_fragmented_matches,
            "cutoff_rule": CUTOFF_RULE,
            "busco_source": BUSCO_SOURCE,
            "hmmer_options": dict(HMMER_OPTIONS),
        }


@dataclass(frozen=True)
class ProteomeEntry:
    """One protein of the assembly: its locus tag, coordinates (1-based inclusive) and sequence key. The sequence itself is not kept."""

    locus_tag: str
    protein_id: str | None
    scaffold: str
    start: int
    end: int
    strand: int
    length: int
    seq_key: str


@dataclass(frozen=True)
class MarkerHit:
    """One protein's best match to one marker at or above the marker's score cutoff: the full-sequence bit score and E-value, the target and profile lengths, the span of
    the reported domains on the protein (``env_from`` .. ``env_to``) and the number of profile positions they cover."""

    marker: str
    locus_tag: str
    score: float
    evalue: float
    protein_length: int
    profile_length: int
    env_from: int
    env_to: int
    hmm_matched: int


@dataclass(frozen=True)
class Copy:
    """A counted copy of a marker: the protein, its hit, its length class and the BGCs that list the gene (empty: outside every BGC)."""

    marker: str
    entry: ProteomeEntry
    hit: MarkerHit
    length_class: str
    bgc_ids: tuple[str, ...]


@dataclass(frozen=True)
class Call:
    """The decision about one gene inside a BGC: ``feature_type`` (candidate or co-location), the marker, the gene's copy and every counted copy of the marker."""

    feature_type: str
    marker: str
    gene: Copy
    copies: tuple[Copy, ...]
    fragmented_matches: int

    @property
    def inside(self) -> tuple[Copy, ...]:
        return tuple(copy for copy in self.copies if copy.bgc_ids)

    @property
    def outside(self) -> tuple[Copy, ...]:
        return tuple(copy for copy in self.copies if not copy.bgc_ids)


def length_class(protein_length: int, profile_length: int, median: float, smad: float) -> str:
    """BUSCO's odb12.2 length rule (``_sort_matches``): complete when ``lower <= protein_length <= upper``, very large above ``upper``, fragmented below ``lower``."""
    margin = min(25.0, 2 * smad)
    lower = min(0.9 * median, median - margin, 0.8 * profile_length)
    upper = 1.5 * median
    if lower <= protein_length <= upper:
        return COMPLETE
    return VERY_LARGE if protein_length > upper else FRAGMENTED


def assigned_matches(hits: Iterable[MarkerHit], lengths: Mapping[str, tuple[float, float]]) -> dict[str, tuple[MarkerHit, str]]:
    """Each protein's one marker (BUSCO's ``_remove_duplicates``): of the markers it matches at or above the cutoff, the one of the best class (complete, very large, fragmented)
    and, within a class, the highest score (ties go to the marker id, for a stable result). ``{locus tag: (hit, length class)}``."""
    best: dict[str, tuple[tuple[int, float, str], MarkerHit, str]] = {}
    for hit in hits:
        if hit.marker not in lengths:
            raise KeyError(f"the dataset's lengths_cutoff has no row for the marker {hit.marker}")
        median, smad = lengths[hit.marker]
        cls = length_class(hit.protein_length, hit.profile_length, median, smad)
        rank = (_CLASS_RANK[cls], -hit.score, hit.marker)
        if hit.locus_tag not in best or rank < best[hit.locus_tag][0]:
            best[hit.locus_tag] = (rank, hit, cls)
    return {tag: (hit, cls) for tag, (_, hit, cls) in best.items()}


def decide(
    entries: Mapping[str, ProteomeEntry],
    matches: Mapping[str, tuple[MarkerHit, str]],
    membership: Mapping[str, tuple[str, ...]],
    rule: Rule,
) -> list[Call]:
    """The calls of the test, one per gene inside a BGC that matches a marker: a ``self_resistance_candidate`` when the genome holds at least ``rule.min_outside_copies``
    counted copies of the marker outside every BGC, else a ``bgc_colocation``. ``membership`` is ``{locus tag: BGC ids}`` for the genes the consolidated BGCs list."""
    by_marker: dict[str, list[Copy]] = defaultdict(list)
    fragmented: dict[str, int] = defaultdict(int)
    for tag, (hit, cls) in matches.items():
        if cls == FRAGMENTED and not rule.count_fragmented_matches:
            fragmented[hit.marker] += 1
            continue
        by_marker[hit.marker].append(Copy(hit.marker, entries[tag], hit, cls, tuple(membership.get(tag, ()))))
    calls: list[Call] = []
    for marker in sorted(by_marker):
        copies = tuple(sorted(by_marker[marker], key=lambda copy: (-copy.hit.score, copy.entry.locus_tag)))
        outside = [copy for copy in copies if not copy.bgc_ids]
        kind = CANDIDATE if len(outside) >= rule.min_outside_copies else COLOCATION
        for copy in copies:
            if copy.bgc_ids:
                calls.append(Call(kind, marker, copy, copies, fragmented[marker]))
    return calls


def boundary_context(bgc: BgcInput, locus_tag: str) -> dict[str, Any]:
    """Where a gene lies in the BGC that lists it: the distance in bp from the gene to the nearer boundary of the BGC's consensus span (0 when it touches or overruns it), which
    boundary, how many of the BGC's genes lie between it and that end, and whether it is in the BGC's core extent (``None``: the report records no core). ARTS found undefined
    cluster boundaries a principal source of spurious proximity hits, so this is recorded on every row (T696 measurement 4 is computable from the output alone)."""
    coordinates = bgc.gene_coordinates.get(locus_tag)
    if coordinates is None:
        return {"bgc_id": bgc.bgc_id, "bgc_start": bgc.start, "bgc_end": bgc.end, "locus_tag": locus_tag, "boundary_distance_bp": None}
    start, end, strand = coordinates
    left, right = max(0, start - bgc.start), max(0, bgc.end - end)
    ordered = sorted(bgc.gene_coordinates, key=lambda tag: (bgc.gene_coordinates[tag][0], bgc.gene_coordinates[tag][1], tag))
    index = ordered.index(locus_tag)
    core = bgc.core_extent_locus_tags
    return {
        "bgc_id": bgc.bgc_id,
        "scaffold": bgc.scaffold,
        "bgc_start": bgc.start,
        "bgc_end": bgc.end,
        "locus_tag": locus_tag,
        "gene_start": start,
        "gene_end": end,
        "strand": strand,
        "boundary_distance_bp": min(left, right),
        "boundary_side": "start" if left <= right else "end",
        "genes_from_boundary": min(index, len(ordered) - 1 - index),
        "bgc_gene_count": len(ordered),
        "in_core_extent": None if core is None else locus_tag in core,
    }


def _gap_bp(start: int, end: int, span_start: int, span_end: int) -> int:
    """The bp between a gene and a span (0 when they touch or overlap)."""
    return max(0, span_start - end, start - span_end)


def copy_record(copy: Copy, top: float, bgcs: Mapping[str, BgcInput], anchor: Copy) -> dict[str, Any]:
    """One copy as a row's qualifiers record it: the place, the score, the class, the BGCs and (for a copy outside every BGC on the scaffold of the row's gene) its distance to the
    BGC of that gene, the tandem-duplicate and boundary-overrun cases T696 looks at."""
    entry = copy.entry
    record: dict[str, Any] = {
        "role": "in_bgc" if copy.bgc_ids else "outside_bgcs",
        "locus_tag": entry.locus_tag,
        "protein_id": entry.protein_id,
        "scaffold": entry.scaffold,
        "start": entry.start,
        "end": entry.end,
        "strand": entry.strand,
        "protein_length": entry.length,
        "bitscore": round(copy.hit.score, 2),
        "evalue": copy.hit.evalue,
        "score_fraction_of_top": round(copy.hit.score / top, 4) if top > 0 else None,
        "length_class": copy.length_class,
        "identical_to_row_gene": entry.seq_key == anchor.entry.seq_key,
    }
    if copy.bgc_ids:
        record["bgc_ids"] = list(copy.bgc_ids)
    else:
        near = [
            _gap_bp(entry.start, entry.end, bgc.start, bgc.end)
            for bgc_id in anchor.bgc_ids
            if (bgc := bgcs.get(bgc_id)) is not None and _same_scaffold(entry.scaffold, bgc.scaffold)
        ]
        record["distance_to_row_bgc_bp"] = min(near) if near else None
    return record


def _same_scaffold(record_id: str, scaffold: str) -> bool:
    return record_id == scaffold or scaffold_version_stem(record_id) == scaffold_version_stem(scaffold)


# --------------------------------------------------------------------------------------------------------------------
# The proteome of the assembly


def _first(feature: Any, key: str) -> str | None:
    values = feature.qualifiers.get(key) or []
    return str(values[0]).strip() if values and values[0] is not None else None


def read_proteome(genbank: Path, wanted: Mapping[str, tuple[str, int, int]]) -> tuple[list[tuple[ProteomeEntry, str]], dict[str, Any]]:
    """The proteins of the assembly in ``genbank`` (the consolidation's export of its input): ``[(entry, normalized translation)]`` and the account of the reading.

    The rules are BGC Annotate's scope's (``runner._read_translations``): a ``/translation`` as written, one derived from the sequence when the CDS has none, none for a pseudogene or for
    a translation with an internal stop or nothing in it. ``wanted`` is ``{locus tag: (scaffold, start, end)}`` for the genes the consolidated BGCs list: for those the CDS is the one
    at those coordinates (as the scope takes it), for every other locus tag the first CDS is the protein, so an alternative isoform of one gene is never a second copy."""
    entries: list[tuple[ProteomeEntry, str]] = []
    excluded: dict[str, int] = defaultdict(int)
    seen: set[str] = set()
    cds = 0
    scaffolds: set[str] = set()
    for record in SeqIO.parse(str(genbank), "genbank"):
        scaffolds.add(record.id)
        for feature in record.features:
            if feature.type != "CDS" or feature.location is None:
                continue
            cds += 1
            tag = _first(feature, "locus_tag")
            if tag is None:
                excluded["no_locus_tag"] += 1
                continue
            start, end = int(feature.location.start) + 1, int(feature.location.end)
            if tag in wanted:
                scaffold, wanted_start, wanted_end = wanted[tag]
                if (start, end) != (wanted_start, wanted_end) or not _same_scaffold(record.id, scaffold):
                    continue
            if tag in seen:
                excluded["further_cds_of_a_locus_tag"] += 1
                continue
            translation: str | None
            if feature_has_translation(feature):
                translation = _first(feature, "translation")
            elif feature_is_pseudo(feature):
                excluded["pseudogene_or_no_translation"] += 1
                seen.add(tag)
                continue
            else:
                translation, _why = derive_cds_translation(feature, record.seq)
                if translation is None:
                    excluded["no_translation_derived"] += 1
                    seen.add(tag)
                    continue
            try:
                key = protein_sequence_key(translation)
            except NoUsableTranslation:
                excluded["no_usable_translation"] += 1
                seen.add(tag)
                continue
            seen.add(tag)
            sequence = normalize_translation(translation or "")
            entries.append((ProteomeEntry(tag, _first(feature, "protein_id"), record.id, start, end, feature.location.strand or 0, len(sequence), key), sequence))
    if not scaffolds:
        raise ValueError(f"{genbank} holds no GenBank record")
    return entries, {"cds_seen": cds, "proteins": len(entries), "scaffolds": len(scaffolds), "excluded": dict(sorted(excluded.items()))}


# --------------------------------------------------------------------------------------------------------------------
# The search (pyhmmer = HMMER 3.4's own code, in process; the profiles and the cutoffs are BUSCO's files)


def pyhmmer_version() -> str:
    import pyhmmer

    return str(pyhmmer.__version__)


def _peak_rss_mb() -> float | None:
    """The process's peak resident set in MB (``None`` where the platform has no ``resource`` module)."""
    try:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except (ImportError, ValueError, OSError):
        return None
    return round(peak / (1 << 20 if sys.platform == "darwin" else 1 << 10), 1)  # bytes on macOS, KB on Linux


def search_proteome(
    sequences: Sequence[tuple[str, str]],
    dataset: Path,
    cutoffs: Mapping[str, float],
    *,
    cpus: int,
    limit: TimeLimit | None = None,
    log: Callable[[str], None] | None = None,
) -> tuple[list[MarkerHit], dict[str, Any]]:
    """``hmmsearch`` of every profile of ``dataset`` against ``sequences`` (``[(locus tag, protein)]``), keeping each protein that scores **at or above the marker's cutoff**
    (BUSCO's ``parse_hmmer_output``). One pass per marker, HMMER's own thresholds (:data:`HMMER_OPTIONS`); a hit is the target's full-sequence score, and its domains are the reported
    ones. Returns the hits sorted by (marker, -score, locus tag) and the account of the run (time, peak memory, counts). The step's time limit is looked at between batches."""
    import pyhmmer
    from pyhmmer.easel import Alphabet, DigitalSequenceBlock, TextSequence
    from pyhmmer.plan7 import HMMFile

    started = time.monotonic()
    alphabet = Alphabet.amino()
    digital = []
    undigestible = 0
    for tag, protein in sequences:
        try:
            digital.append(TextSequence(name=tag.encode(), sequence=protein).digitize(alphabet))
        except ValueError:  # a residue Easel's amino alphabet does not know: left out and counted, never altered
            undigestible += 1
    block = DigitalSequenceBlock(alphabet, digital)
    markers = busco.marker_ids(dataset)
    missing = [marker for marker in markers if marker not in cutoffs]
    if missing:
        raise ValueError(f"{dataset / busco.SCORES_FILE} has no cutoff for {len(missing)} marker(s), e.g. {missing[0]}")

    def profiles(group: Sequence[str]) -> Iterable[Any]:
        for marker in group:
            with HMMFile(busco.hmm_path(dataset, marker)) as handle:
                yield handle.read()

    hits: list[MarkerHit] = []
    for offset in range(0, len(markers), SEARCH_BATCH):
        if limit is not None and limit.remaining_s() <= 0:
            raise TimeoutError(f"the time limit of {limit.tool} was reached after {offset} of {len(markers)} profile(s)")
        group = markers[offset : offset + SEARCH_BATCH]
        for marker, top in zip(group, pyhmmer.hmmsearch(profiles(group), block, cpus=cpus), strict=True):
            cutoff = cutoffs[marker]
            for hit in top:
                if not hit.reported or hit.score < cutoff:
                    continue
                domains = [domain for domain in hit.domains if domain.reported]
                if not domains:
                    continue
                spans = sorted((domain.alignment.hmm_from, domain.alignment.hmm_to) for domain in domains)
                merged: list[list[int]] = []
                for begin, finish in spans:
                    if merged and begin <= merged[-1][1]:
                        merged[-1][1] = max(merged[-1][1], finish)
                    else:
                        merged.append([begin, finish])
                hits.append(
                    MarkerHit(
                        marker,
                        hit.name.decode() if isinstance(hit.name, bytes) else str(hit.name),  # pyhmmer 0.12 gives text; older releases gave bytes
                        float(hit.score),
                        float(hit.evalue),
                        int(domains[0].alignment.target_length),
                        int(domains[0].alignment.hmm_length),
                        min(domain.env_from for domain in domains),
                        max(domain.env_to for domain in domains),
                        sum(finish - begin + 1 for begin, finish in merged),
                    )
                )
        if log is not None and offset + SEARCH_BATCH < len(markers):
            log(f"{ANNOTATOR}: {offset + len(group)} of {len(markers)} profile(s) searched ({round(time.monotonic() - started)} s)")
    hits.sort(key=lambda hit: (hit.marker, -hit.score, hit.locus_tag))
    stats = {
        "engine": f"pyhmmer {pyhmmer.__version__}",
        "hmmer": busco.HMMER_VERSION,
        "markers_searched": len(markers),
        "proteins_searched": len(digital),
        "proteins_not_digitised": undigestible,
        "hits_at_cutoff": len(hits),
        "proteins_with_a_hit": len({hit.locus_tag for hit in hits}),
        "cpus": cpus,
        "wall_time_s": round(time.monotonic() - started, 3),
        "peak_rss_mb": _peak_rss_mb(),
    }
    return hits, stats


# --------------------------------------------------------------------------------------------------------------------
# The kept files


def write_raw(directory: Path, entries: Sequence[ProteomeEntry], hits: Sequence[MarkerHit], stats: Mapping[str, Any]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / PROTEOME_FILE).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["locus_tag", "protein_id", "scaffold", "start", "end", "strand", "length", "seq_key"])
        for e in entries:
            writer.writerow([e.locus_tag, e.protein_id or "", e.scaffold, e.start, e.end, e.strand, e.length, e.seq_key])
    with (directory / HITS_FILE).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["marker", "locus_tag", "score", "evalue", "protein_length", "profile_length", "env_from", "env_to", "hmm_matched"])
        for h in hits:
            writer.writerow([h.marker, h.locus_tag, repr(h.score), repr(h.evalue), h.protein_length, h.profile_length, h.env_from, h.env_to, h.hmm_matched])
    (directory / SEARCH_FILE).write_text(json.dumps(dict(stats), sort_keys=True, indent=1) + "\n", encoding="utf-8")


def read_raw(directory: Path) -> tuple[dict[str, ProteomeEntry], list[MarkerHit], dict[str, Any]]:
    entries: dict[str, ProteomeEntry] = {}
    with (directory / PROTEOME_FILE).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            entries[row["locus_tag"]] = ProteomeEntry(
                row["locus_tag"], row["protein_id"] or None, row["scaffold"], int(row["start"]), int(row["end"]), int(row["strand"]), int(row["length"]), row["seq_key"]
            )
    hits: list[MarkerHit] = []
    with (directory / HITS_FILE).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            hits.append(
                MarkerHit(
                    row["marker"], row["locus_tag"], float(row["score"]), float(row["evalue"]), int(row["protein_length"]), int(row["profile_length"]),
                    int(row["env_from"]), int(row["env_to"]), int(row["hmm_matched"]),
                )
            )
    stats = json.loads((directory / SEARCH_FILE).read_text(encoding="utf-8"))
    return entries, hits, stats


# --------------------------------------------------------------------------------------------------------------------
# The annotator


@dataclass
class _Run:
    """What :meth:`SelfResistance.describe` decided and :meth:`annotate` / :meth:`finish` need (one annotator instance serves one run)."""

    no_bgcs: bool = False
    single_sequence: bool = False  # a Gene Prediction input: T698's narrowed rule
    rule: Rule = field(default_factory=Rule.from_defaults)
    choice: busco.LineageChoice | None = None
    pin: busco.LineagePin | None = None
    release: str = ""
    dataset: Path | None = None
    cutoffs: dict[str, float] = field(default_factory=dict)
    lengths: dict[str, tuple[float, float]] = field(default_factory=dict)
    descriptions: dict[str, str] = field(default_factory=dict)
    genbank: Path | None = None
    source: str = ""
    sample_taxon: dict[str, Any] = field(default_factory=dict)


@register_annotator
class SelfResistance(Annotator):
    """``self_resistance`` (T692, spec §33.7): the two-allele duplicated-core-gene test, R2 of the resistance submodule. :meth:`describe` picks the lineage dataset and reads its cutoffs;
    :meth:`annotate` reads the whole proteome, searches it with the dataset's profiles and decides; :meth:`reread` decides again from the kept hits."""

    name = ANNOTATOR
    tool = TOOL
    #: pyhmmer, the manifest and the datasets (T691); the pinned NCBI taxonomy that picks the dataset of the sample's lineage. The pre-flight fails upfront naming the setup command.
    required_tools = (busco.TOOL, TAXONOMY_TOOL)
    #: T693: the domain rows of interproscan_ingest assign a candidate's protein to a family of the curated target panel; optional (the runner hands them over when that annotator finished in the same step run).
    reads_rows = (target_panel.SOURCE_ANNOTATOR,)
    chunk_size = 10_000_000  # the rows are a function of the whole proteome: one chunk, and one search
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._run = _Run()
        self._searched: tuple[list[ProteomeEntry], list[MarkerHit], dict[str, Any]] | None = None

    # ---- describe

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        rule = Rule.from_defaults()
        if not context.bgcs:
            # a sample with no BGC has no gene to test (and, as the scope reads it, may have no GenBank): nothing is read, searched or written, and the run says so
            with self._lock:
                self._run = _Run(no_bgcs=True, rule=rule)
                self._searched = None
            context.log(f"{ANNOTATOR}: the sample has no consolidated BGC: the two-allele test is not assessable (no gene of a BGC to test)")
            return AnnotatorDescription(tool_version=FUNSUITE_VERSION, version_source="live", parameters={"no_bgcs": True, "rule_version": rule.version, "raw_version": RAW_VERSION})
        pins = busco.load_pins()
        taxonomy = Taxonomy.open_installed()
        try:
            taxon = taxrel.TaxonResolver(taxonomy).sample(
                context.sample_taxon.get("tax_id"), context.sample_taxon.get("organism"), context.sample_taxon.get("strain")
            )
            choice = busco.select_lineage_for_taxid(taxon.taxid, taxonomy, pins=pins)
        finally:
            taxonomy.close()
        if taxon.taxid is None and taxon.reason:
            choice = replace(choice, reason=f"{choice.reason} The sample's taxon: {taxon.reason}.")
        pin = next(p for p in pins.lineages if p.name == choice.dataset)
        dataset = busco.lineage_dir(choice.dataset)
        if not (dataset / busco.SCORES_FILE).is_file() or not (dataset / busco.LENGTHS_FILE).is_file():
            raise RuntimeError(f"the BUSCO dataset {choice.dataset} is not installed in {dataset.parent} ({busco.SETUP_HINT})")
        genbank = context.consolidated_report.with_suffix(".gbk")
        if not genbank.is_file():
            raise RuntimeError(f"{genbank} is missing: the whole proteome is read from the GenBank BGC Mining writes beside its report")
        source = _tree_path(genbank, context.sample_dir)
        scores_sha, lengths_sha = busco.sha256_file(dataset / busco.SCORES_FILE), busco.sha256_file(dataset / busco.LENGTHS_FILE)
        genbank_sha = busco.sha256_file(genbank)
        state = _Run(
            rule=rule,
            choice=choice,
            pin=pin,
            release=pins.release,
            dataset=dataset,
            cutoffs=busco.read_scores_cutoff(dataset),
            lengths=busco.read_lengths_cutoff(dataset),
            descriptions=busco.read_marker_descriptions(dataset),
            genbank=genbank,
            source=source,
            sample_taxon=taxon.record(),
            single_sequence=context.input_from_step == STEP_0_INPUT,
        )
        with self._lock:
            self._run = state
            self._searched = None
        context.log(
            f"{ANNOTATOR}: {choice.dataset} ({pin.markers} markers, BUSCO {pins.release} {pin.version}): {choice.reason} Proteome: {source}; pyhmmer {pyhmmer_version()} "
            f"(HMMER {busco.HMMER_VERSION}); rule {rule.version}"
        )
        database = AnnotationDatabase(name=pin.name, version=f"{pins.release} {pin.version}", sha256=pin.sha256, version_source="pinned")
        parameters = {
            "dataset": {"name": pin.name, "release": pins.release, "version": pin.version, "md5": pin.md5, "sha256": pin.sha256, "content_sha256": pin.content_sha256, "markers": pin.markers},
            "scores_cutoff_sha256": scores_sha,
            "engine": f"pyhmmer {pyhmmer_version()}",
            "hmmer_options": dict(HMMER_OPTIONS),
            "cutoff_rule": CUTOFF_RULE,
            "proteome": {"source": source, "sha256": genbank_sha},
            "raw_version": RAW_VERSION,
        }
        panel = target_panel.load_panel()
        panel_rows_read = target_panel.SOURCE_ANNOTATOR in context.rows
        panel_index = target_panel.PanelIndex.of(panel)
        panel_facts: dict[str, Any] = {}
        if panel_rows_read:
            for protein_key in context.proteins:
                found = target_panel.match_facts(target_panel.protein_matches(panel_index, context.rows, protein_key), protein_key)
                if found:
                    panel_facts[protein_key] = found
        context.log(
            f"{ANNOTATOR}: target panel {panel.version} ({len(panel.families)} families, {panel.curation_status}): "
            + (f"{len(panel_facts)} of {len(context.proteins)} protein(s) belong to a listed family" if panel_rows_read else f"{target_panel.SOURCE_ANNOTATOR} did not finish in this run, so the panel is not applied")
        )
        reading = {
            "target_panel": {**panel.record(), "domain_rows_read": panel_rows_read, "matched_rows_sha256": target_panel.facts_sha256(panel_facts)},
            "rule": rule.record(),
            "lengths_cutoff_sha256": lengths_sha,
            "lineage": choice.record(),
            "bgcs": _bgc_fingerprint(context.bgcs),
            "scope_sha256": hashlib.sha256("\n".join(sorted(context.proteins)).encode("utf-8")).hexdigest(),
            "feature_types": [CANDIDATE, COLOCATION],
        }
        if state.single_sequence:
            reading["single_sequence_rule"] = SINGLE_SEQUENCE_RULE  # a genome's reading key is unchanged
            context.log(f"{ANNOTATOR}: Gene Prediction single sequence: {SINGLE_SEQUENCE_RULE}")
        return AnnotatorDescription(
            tool_version=FUNSUITE_VERSION,
            version_source="live",
            databases=(database,),
            parameters=parameters,
            reading_parameters=reading,
            command=("pyhmmer.hmmsearch", f"pyhmmer {pyhmmer_version()} (HMMER {busco.HMMER_VERSION})", f"{pin.markers} profiles of {pin.name}"),
            inputs=(source,),
        )

    # ---- annotate / reread

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            state = self._run
        if state.no_bgcs:
            return {protein.seq_key: [] for protein in proteins}
        assert state.dataset is not None and state.genbank is not None, "annotate() before describe()"
        with self._lock:
            searched = self._searched
        if searched is None:
            wanted = {tag: (bgc.scaffold, *bgc.gene_coordinates[tag][:2]) for bgc in context.bgcs for tag in bgc.locus_tags if tag in bgc.gene_coordinates}
            started = time.monotonic()
            read, account = read_proteome(state.genbank, wanted)
            context.log(
                f"{ANNOTATOR}: proteome of {account['proteins']} protein(s) from {state.source} ({account['cds_seen']} CDS, {account['scaffolds']} sequence(s); left out: "
                f"{account['excluded'] or 'none'}) read in {round(time.monotonic() - started, 1)} s; searching {len(state.cutoffs)} profile(s) with {context.cpus} CPU(s)"
            )
            hits, stats = search_proteome([(e.locus_tag, sequence) for e, sequence in read], state.dataset, state.cutoffs, cpus=context.cpus, limit=context.limit, log=context.log)
            stats = {**stats, "proteome": {**account, "source": state.source}, "dataset": state.choice.dataset if state.choice else None}
            searched = ([e for e, _ in read], hits, stats)
            context.log(
                f"{ANNOTATOR}: {stats['hits_at_cutoff']} hit(s) of {stats['proteins_with_a_hit']} protein(s) at or above BUSCO's cutoffs in {stats['wall_time_s']} s "
                f"(peak {stats['peak_rss_mb']} MB)"
            )
            with self._lock:
                self._searched = searched
        write_raw(workdir, searched[0], searched[1], searched[2])
        return self._rows(workdir, proteins, context, state)

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            state = self._run
        if state.no_bgcs:
            return {protein.seq_key: [] for protein in proteins}
        return self._rows(raw_dir, proteins, context, state)

    @staticmethod
    def _calls(raw_dir: Path, context: AnnotatorContext, state: _Run) -> list[Call]:
        """The test's calls from the kept hits: one per gene of a BGC that carries a marker copy (:func:`decide`)."""
        entries, hits, _ = read_raw(raw_dir)
        matches = assigned_matches(hits, state.lengths)
        membership: dict[str, list[str]] = defaultdict(list)
        for bgc in context.bgcs:
            for tag in bgc.locus_tags:
                membership[tag].append(bgc.bgc_id)
        return decide(entries, matches, {tag: tuple(ids) for tag, ids in membership.items()}, state.rule)

    def _rows(self, raw_dir: Path, proteins: Sequence[ProteinInput], context: AnnotatorContext, state: _Run) -> RowsBySubject:
        calls = self._calls(raw_dir, context, state)
        if state.single_sequence and calls:
            # T698: a gene of a BGC of a Gene Prediction sequence carries a marker copy, so its second allele would be in the host assembly: the test is undefined for the input and
            # nothing is written (finish() records the genes and the not-assessable tool run).
            return {protein.seq_key: [] for protein in proteins}
        bgcs = {bgc.bgc_id: bgc for bgc in context.bgcs}
        evidence_class = next(e.evidence_class for e in vocabulary().feature_types[CANDIDATE].emitters if e.annotator == ANNOTATOR)
        by_key: dict[tuple[str, str, str], list[Call]] = defaultdict(list)
        for call in calls:
            by_key[(call.gene.entry.seq_key, call.feature_type, call.marker)].append(call)
        wanted = {protein.seq_key for protein in proteins}
        rows: dict[str, list[dict[str, Any]]] = {protein.seq_key: [] for protein in proteins}
        panel = target_panel.load_panel()
        panel_index = target_panel.PanelIndex.of(panel)
        panel_rows_read = target_panel.SOURCE_ANNOTATOR in context.rows
        for (seq_key, feature_type, marker), group in sorted(by_key.items()):
            if seq_key not in wanted:
                continue
            # The panel interprets a CANDIDATE and nothing else: a co-location (no second allele) gets no qualifier, and no row is made from a panel match alone.
            panel_qualifiers = (
                target_panel.row_qualifiers(
                    panel, target_panel.protein_matches(panel_index, context.rows, seq_key) if panel_rows_read else None, seq_key, rows_read=panel_rows_read
                )
                if feature_type == CANDIDATE
                else {}
            )
            rows[seq_key].append(self._row(feature_type, marker, group, bgcs, state, evidence_class, panel_qualifiers))
        return rows

    def _row(
        self, feature_type: str, marker: str, group: Sequence[Call], bgcs: Mapping[str, BgcInput], state: _Run, evidence_class: str, panel_qualifiers: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        first = group[0]
        hit, entry = first.gene.hit, first.gene.entry
        assert state.choice is not None and state.pin is not None
        top = max(copy.hit.score for copy in first.copies)
        contexts = [boundary_context(bgcs[bgc_id], call.gene.entry.locus_tag) for call in group for bgc_id in call.gene.bgc_ids]
        distances = [c["boundary_distance_bp"] for c in contexts if c.get("boundary_distance_bp") is not None]
        median, smad = state.lengths[marker]
        qualifiers: dict[str, Any] = {
            "rule": "two_allele_core_duplication",
            "rule_version": state.rule.version,
            "claim": CLAIM,
            "essentiality_note": ESSENTIALITY_NOTE,
            "busco_marker": marker,
            "orthodb_group_description": state.descriptions.get(marker),
            "busco_dataset": state.pin.name,
            "busco_release": state.release,
            "busco_dataset_version": state.pin.version,
            "busco_dataset_md5": state.pin.md5,
            "lineage_status": state.choice.status,
            "lineage_fallback": state.choice.fallback,
            "score_cutoff": state.cutoffs[marker],
            "length_class": first.gene.length_class,
            "length_median": median,
            "length_smad": smad,
            "genome_copy_count": len(first.copies),
            "in_bgc_copy_count": len(first.inside),
            "out_of_bgc_copy_count": len(first.outside),
            "min_outside_copies": state.rule.min_outside_copies,
            "fragmented_matches": first.fragmented_matches,
            "copies": [copy_record(copy, top, bgcs, first.gene) for copy in first.copies],
            "contexts": contexts,
            "boundary_distance_bp": min(distances) if distances else None,
            **(panel_qualifiers or {}),
        }
        return {
            "tool": TOOL,
            "tool_version": FUNSUITE_VERSION,
            "db_name": state.pin.name,
            "db_version": f"{state.release} {state.pin.version}",
            "method": METHOD,
            "feature_type": feature_type,
            "feature_id": marker,
            "feature_label": _label(marker, state.descriptions.get(marker)),
            "q_start": hit.env_from,
            "q_end": hit.env_to,
            "score": round(hit.score, 2),
            "score_kind": "bitscore",
            "evalue": hit.evalue,
            "q_coverage": round(min(1.0, (hit.env_to - hit.env_from + 1) / entry.length), 4) if entry.length else None,
            "t_coverage": round(min(1.0, hit.hmm_matched / hit.profile_length), 4) if hit.profile_length else None,
            "evidence_class": evidence_class,
            "level_hint": "E3" if feature_type == CANDIDATE else "E4",
            "qualifiers": qualifiers,
        }

    # ---- finish

    def finish(self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext) -> AnnotatorDescription:
        with self._lock:
            state = self._run
        rule = state.rule.record()
        if state.no_bgcs:
            # T823: a sample with no BGC has no gene of a BGC to test. The test is undefined, not negative: the tool run is ``not_requested`` with ``not_assessable: no_bgc: ...`` (the shape of the
            # single-sequence code), never ``done``, so the resistance blocks and the run's record read "not assessable" and never "assessed, none".
            reason = f"not_assessable: {NOT_ASSESSABLE_NO_BGC}: {NOT_ASSESSABLE_NO_BGC_SENTENCE}"
            summary = {
                "status": "not_assessable",
                "not_assessable": NOT_ASSESSABLE_NO_BGC,
                "reason": NOT_ASSESSABLE_NO_BGC_SENTENCE,
                "rule": rule,
                "claim": CLAIM,
                "counts": {"candidates": 0, "colocation": 0, "bgcs": 0},
            }
            run = ToolRunDescription(
                tool=TOOL, tool_version=FUNSUITE_VERSION, version_source="live", databases=description.databases, inputs=description.inputs, not_run_reason=reason
            )
            return replace(description, summary=summary, tool_runs=(run,))
        stats: dict[str, Any] | None = None
        for directory in context.chunk_dirs:
            if (directory / SEARCH_FILE).is_file():
                stats = json.loads((directory / SEARCH_FILE).read_text(encoding="utf-8"))
                break
        assert state.choice is not None and state.pin is not None
        if state.single_sequence and stats is not None:
            searched = next(directory for directory in context.chunk_dirs if (directory / SEARCH_FILE).is_file())
            carriers = self._calls(searched, context, state)
            if carriers:
                return self._not_assessable(description, carriers, state, stats, rule, context)
        tags_of = {key: protein.locus_tags for key, protein in context.proteins.items()}
        bgc_of: dict[str, list[str]] = defaultdict(list)
        for bgc in context.bgcs:
            for tag in bgc.locus_tags:
                bgc_of[tag].append(bgc.bgc_id)
        by_bgc: dict[str, dict[str, list[str]]] = {}
        markers: dict[str, set[str]] = {CANDIDATE: set(), COLOCATION: set()}
        genes = {CANDIDATE: 0, COLOCATION: 0}
        for key, key_rows in rows.items():
            for row in key_rows:
                kind = str(row["feature_type"])
                markers[kind].add(str(row["feature_id"]))
                for tag in tags_of.get(key, ()):
                    genes[kind] += 1
                    for bgc_id in bgc_of.get(tag, ()):
                        by_bgc.setdefault(bgc_id, {CANDIDATE: [], COLOCATION: []})[kind].append(tag)
        proteome = (stats or {}).get("proteome")
        panel = target_panel.load_panel()
        panel_rows_read = target_panel.SOURCE_ANNOTATOR in context.rows
        panel_by_family: dict[str, int] = defaultdict(int)
        panel_candidates = 0
        for key_rows in rows.values():
            for row in key_rows:
                if row["feature_type"] != CANDIDATE:
                    continue
                panel_candidates += 1
                family = (row.get("qualifiers") or {}).get("target_family")
                if family:
                    panel_by_family[str(family)] += 1
        summary = {
            "target_panel": target_panel.panel_summary(panel, rows_read=panel_rows_read, matched=panel_by_family, candidates=panel_candidates),
            "status": "assessed" if stats is not None else "nothing_to_assess",
            "rule": rule,
            "claim": CLAIM,
            "essentiality_note": ESSENTIALITY_NOTE,
            "lineage": {**state.choice.record(), "ancestors": [list(pair) for pair in state.choice.ancestors]},
            "sample_taxon": state.sample_taxon,
            "dataset": {"name": state.pin.name, "release": state.release, "version": state.pin.version, "md5": state.pin.md5, "markers": state.pin.markers},
            "proteome": proteome,
            "search": ({key: value for key, value in stats.items() if key != "proteome"} if stats else None),
            "counts": {
                "candidates": genes[CANDIDATE],
                "colocation": genes[COLOCATION],
                "candidate_markers": len(markers[CANDIDATE]),
                "colocation_markers": len(markers[COLOCATION]),
                "bgcs_with_a_candidate": sum(1 for item in by_bgc.values() if item[CANDIDATE]),
                "bgcs": len(context.bgcs),
            },
            "candidates_by_bgc": {bgc_id: sorted(set(item[CANDIDATE])) for bgc_id, item in sorted(by_bgc.items()) if item[CANDIDATE]},
            **({"single_sequence_rule": SINGLE_SEQUENCE_RULE, "single_sequence_note": SINGLE_SEQUENCE_ASSESSED_NOTE} if state.single_sequence else {}),
            "note": (
                "A candidate is a gene of a BGC that matches a conserved single-copy BUSCO marker of the sample's lineage above the marker's score cutoff with a further copy outside every BGC; "
                "it flags the cluster and is never a role, a level or a class. Duplication is background in fungi: the family (the marker), every copy and the distance to the BGC boundary are "
                "recorded on each row. Decided exclusions: no horizontal-gene-transfer or phylogenetic-incongruence criterion and no domain-of-unknown-function mode."
            ),
        }
        command = description.command
        if stats is not None and proteome:
            command = (
                *description.command[:3],
                f"proteome of {proteome['proteins']} protein(s) from {proteome['source']}",
                f"{stats['hits_at_cutoff']} hit(s) at or above the dataset's scores_cutoff",
            )
        notes = []
        left_out = (proteome or {}).get("excluded") or {}
        if stats is not None and stats.get("proteins_not_digitised"):
            notes.append(f"{stats['proteins_not_digitised']} protein(s) of the proteome have a residue HMMER's amino alphabet does not know and were not searched")
        context.log(
            f"{ANNOTATOR}: {genes[CANDIDATE]} candidate gene(s) ({len(markers[CANDIDATE])} marker(s)) and {genes[COLOCATION]} co-location gene(s) in {len(context.bgcs)} BGC(s)"
            + (f"; proteome left out: {left_out}" if left_out else "")
        )
        return replace(description, summary=summary, command=command, notes=tuple(notes))

    def _not_assessable(
        self, description: AnnotatorDescription, carriers: Sequence[Call], state: _Run, stats: Mapping[str, Any], rule: Mapping[str, Any], context: AnnotatorContext
    ) -> AnnotatorDescription:
        """A Gene Prediction sequence whose BGC genes carry a marker copy (T698): the search ran, the test is undefined. The tool run is ``not_requested`` with
        ``not_assessable: single_sequence_input: ...`` (what T694's block and the web read) and the summary names the genes and their markers."""
        assert state.choice is not None and state.pin is not None
        reason = f"not_assessable: {NOT_ASSESSABLE}: {NOT_ASSESSABLE_SENTENCE}"
        genes = [
            {"locus_tag": call.gene.entry.locus_tag, "busco_marker": call.marker, "length_class": call.gene.length_class, "bgc_ids": list(call.gene.bgc_ids)}
            for call in sorted(carriers, key=lambda call: (call.gene.entry.locus_tag, call.marker))
        ]
        summary = {
            "status": "not_assessable",
            "not_assessable": NOT_ASSESSABLE,
            "reason": NOT_ASSESSABLE_SENTENCE,
            "rule": rule,
            "claim": CLAIM,
            "single_sequence_rule": SINGLE_SEQUENCE_RULE,
            "marker_carriers": genes,
            "lineage": {**state.choice.record(), "ancestors": [list(pair) for pair in state.choice.ancestors]},
            "sample_taxon": state.sample_taxon,
            "dataset": {"name": state.pin.name, "release": state.release, "version": state.pin.version, "md5": state.pin.md5, "markers": state.pin.markers},
            "proteome": stats.get("proteome"),
            "search": {key: value for key, value in stats.items() if key != "proteome"},
            "counts": {"candidates": 0, "colocation": 0},
        }
        context.log(f"{ANNOTATOR}: {reason} ({len(genes)} gene(s): " + ", ".join(f"{g['locus_tag']} {g['busco_marker']}" for g in genes) + ")")
        run = ToolRunDescription(
            tool=TOOL, tool_version=FUNSUITE_VERSION, version_source="live", databases=description.databases, inputs=description.inputs, not_run_reason=reason
        )
        return replace(description, summary=summary, tool_runs=(run,))


def _label(marker: str, description: str | None) -> str:
    """A row's label: the marker, and OrthoDB's description of its group *as the group's name*, which does not describe each member (measured on Af293: marker 320901at147545 is named
    "Large ribosomal subunit protein uL2" and its profile matches the gamma-glutamylcyclotransferase gliK, E-value 7e-46)."""
    return f"BUSCO marker {marker} (OrthoDB group: {description})" if description else f"BUSCO marker {marker}"


def _bgc_fingerprint(bgcs: Sequence[BgcInput]) -> str:
    """What the rows read of the BGCs: ids, scaffold, span, the genes with their coordinates, and the core extent."""
    payload = [
        [b.bgc_id, b.scaffold, b.start, b.end, sorted((tag, list(c)) for tag, c in b.gene_coordinates.items()), list(b.locus_tags), None if b.core_extent_locus_tags is None else list(b.core_extent_locus_tags)]
        for b in sorted(bgcs, key=lambda b: b.bgc_id)
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _tree_path(path: Path, sample_dir: Path) -> str:
    """``path`` relative to the sample's results tree when it is inside it (a relocatable tree), else as is."""
    try:
        return path.resolve().relative_to(sample_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


__all__ = ["SelfResistance", "Rule", "decide", "length_class", "assigned_matches", "read_proteome", "search_proteome", "boundary_context", "ANNOTATOR", "METHOD", "CANDIDATE", "COLOCATION"]
