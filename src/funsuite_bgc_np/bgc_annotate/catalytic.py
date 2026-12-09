"""BGC Annotate: the integrity check, residue rules on HMM alignments (T277, T820; spec ``docs/bgc_annotate.md``
§3, §4.1, §4.4, §5, §7, §8, §9 and §16, "The integrity check").

A family label is not a working protein: homology and EC predictors keep the original function on proteins whose
catalytic residues are gone (spec §9 quotes the EnzymARC benchmark). The annotator ``catalytic_integrity`` (the
identifier it has had since every rule was catalytic; the feature is the **integrity check**) checks, on the proteins
in scope, the residues a cited source makes essential for a family, and labels each domain's integrity. A rule is of
one of two kinds (T820, ``catalytic_rules.INTEGRITY_KINDS``): **catalytic integrity** for an enzyme's catalytic
residues and active-site ligands, **domain integrity** for the residues a non-enzyme domain needs (the zinc ligands
of the Zn2Cys6 DNA-binding domain); every row carries its rule's kind (``integrity_kind``). It writes evidence, never
a role or a level (spec §3.3); reconciliation (T279) reads the labels (P9, P16; E2 needs integrity ``competent`` for
the family).

* **Which domains.** The Pfam matches of the InterProScan run of the BGC proteins that ``interproscan_ingest`` makes
  earlier in the same BGC Annotate run (decision 41, T316; read, never run again: ``AnnotatorContext.runs``), streamed
  one result at a time and tied to the scope's proteins by sequence key, as ``transcription_factors`` reads it. §7 makes
  InterProScan the domain source, so the domains assessed are the ones its ``domain`` rows report: a match of a model
  an active rule of ``resources/catalytic_rules.yaml`` names (:mod:`funsuite_bgc_np.catalytic_rules`). Locations of one
  model that follow each other along the model (a domain HMMER split in two) are one domain; a location that starts
  the model again is another copy (two nucleotide-binding domains of an ABC transporter).
* **The alignment.** Each domain's stretch of the protein (from the protein's start, or halfway from the previous copy,
  to halfway to the next copy, or the protein's end) is aligned to the pinned Pfam model with HMMER's own ``hmmalign``
  (pyhmmer, in process; :func:`align_to_model`), the alignment kept in ``bgc_annotate/raw/catalytic_integrity/<chunk>/``.
  The rule's sites are match states of the model, so each site reads the residue aligned to its state.
* **The labels** (spec §4.4, :func:`assess`): ``truncated_model`` when the aligned match states span less than
  ``TOOL_DEFAULTS["bgc_annotate"]["integrity_min_model_coverage"]`` (0.70) of the model, or do not reach an essential
  site; else ``degraded`` when an essential site holds another residue or a deletion; else ``competent``;
  ``not_assessed`` when the stretch does not align to the model at all, or when a **marker site** of the rule (a residue that
  selects the members of a Pfam model the rule is written for, for instance the structural zinc cysteines that set the
  zinc-dependent alcohol dehydrogenases apart from the zinc-free enoyl reductases of the same model) holds none of its residues:
  the domain is outside the rule, whatever else it holds. ``degraded`` is not "nonfunctional"
  (non-catalytic partners exist, P9). ``not_applicable`` (a gene with no enzyme family) is reconciliation's to say: a
  protein with no domain of a rule gets no row (a row exists only when something was computed, §3.3).

Rows (``tool`` ``funsuite``, ``rule_based_inference``, ``db_name`` ``catalytic_rules`` and the rules file's sha256's
first 16 digits as ``db_version``, level hint E3, the card's):

* ``catalytic_site`` (``funsuite-heuristic:catalytic-site-check``): one per site of a domain whose state holds a residue
  of the protein (``q_start`` = ``q_end`` = that residue), ``feature_id`` ``<rule>:<site>``; the expected and observed
  residue, the state (``present`` / ``substituted``), whether it is essential, HMMER's posterior probability of the
  aligned residue, and the sites InterProScan's PIRSR, CDD and SFLD members annotated at the same residue; the heme-thiolate
  Cys of the P450 rule also says whether the ten residues around it are the canonical signature ``FxxGxRxCxG``
  (``motif_canonical``, ``motif_window``: evidence beside the label, T488);
* ``integrity_status`` (``funsuite-heuristic:enzyme-integrity``): one per domain, ``feature_id`` ``<Pfam accession>:
  <label>`` (it ties to the ``domain`` row of the same model), ``q_start`` / ``q_end`` the residues aligned to the model;
  every site's call, the coverage, the lost and uncovered essential sites and the reason in the qualifiers.

A site that two models of one rule place on the same residue is one ``catalytic_site`` row, the one of the model first
in accession order; the other model's call of it is in the row's ``also_read_by`` (:func:`add_domain_rows`). A
short-chain dehydrogenase whose N-terminal half matches PF00106 and whose C-terminal half matches PF13561 (two matches
InterProScan keeps because they do not overlap) reads its triad through both models of ``sdr_tyr_lys``.

antiSMASH ``--asf`` checks NRPS/PKS active sites (harvested as ``antismash_active_site`` by T267, §7): no rule here
covers an NRPS or PKS domain but the thioester reductase (R) domain, PF07993, which ``--asf`` does not check and the
user's decision 43 gave a rule (T365).
"""

from __future__ import annotations

import io
import re
import threading
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from .. import catalytic_rules as cr
from ..annotation_contract import NoUsableTranslation, sequence_key, vocabulary
from ..consolidation.models import AnnotationDatabase, heuristic_method
from ..defaults import TOOL_DEFAULTS
from ..interproscan import RUN_JSON, RunJsonError, RunJsonStream
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    register_annotator,
)
from .interproscan_ingest import (
    INTERPROSCAN_RUN,
    InterProScanRunUnusable,
    _clean,
    _float,
    _int,
    _jsonable,
    _record_path,
    _tree_path,
    missing_proteins_error,
    readable_run,
)

#: The annotator's id (spec §8) and the tool its rules name.
ANNOTATOR = "catalytic_integrity"
TOOL = "funsuite"
#: The version of this module's reading, alignment and labels: it is in the cache key, so a change assesses every
#: protein again (2: the ``motif_canonical`` qualifier of the heme-thiolate Cys row, T488; 3: the ``integrity_kind``
#: qualifier of every row, T820; 4: the ``copies`` qualifier, T821; 5: the positive-only rows of InterProScan's PIRSR, T824; 6: the marker sites of a rule; 7: the flanks of an alignment are read, and a site no alignment reaches is unread, never lost).
#: One ``catalytic_site`` row for a site two models of one rule place on one residue (``also_read_by``) kept 7: such a
#: protein made two rows with one evidence id, which failed its chunk, so no cached chunk holds one and every cached
#: chunk is what this module writes now.
CATALYTIC_VERSION = "7"
#: The qualifier of a ``catalytic_site`` row that lists the calls of the same site on the same residue by the rule's other models.
ALSO_READ_BY = "also_read_by"
#: The parts of such a call that ``also_read_by`` keeps: the model and what its alignment read there.
_ALSO_READ_BY_FIELDS = ("model", "model_version", "model_name", "aligned_region", "match_state", "expected", "observed", "state", "posterior_probability", "read_by_flank_alignment")

CATALYTIC_SITE = "catalytic_site"
INTEGRITY_STATUS = "integrity_status"
SITE_METHOD = heuristic_method("catalytic-site-check")
INTEGRITY_METHOD = heuristic_method("enzyme-integrity")
#: The card's level hint for both feature types (spec §5: E2 needs integrity competent for the family; the rows
#: themselves are family-level sequence-model evidence).
LEVEL = "E3"

COMPETENT = "competent"
DEGRADED = "degraded"
TRUNCATED_MODEL = "truncated_model"
NOT_ASSESSED = "not_assessed"
#: The labels this annotator writes, most severe first (``not_applicable`` is reconciliation's, spec §4.4).
STATUSES = (DEGRADED, TRUNCATED_MODEL, NOT_ASSESSED, COMPETENT)

PRESENT = "present"
SUBSTITUTED = "substituted"
DELETED = "deleted"
NOT_COVERED = "not_covered"
#: The protein has sequence that could hold the site's match state, but no alignment placed a residue on it: nothing is known about the site (never a loss).
UNREAD = "unread"
#: HMMER's posterior-probability symbol for a residue placed on its state with a probability of at least 0.95 (its own ``*``): a residue that a flank alignment places on a
#: state counts only with it.
CONFIDENT = "*"

#: A location of a model continues the domain before it when it starts at most this many match states before the
#: previous location's end (HMMER splits a divergent domain into pieces that follow each other along the model); one
#: that starts earlier is another copy of the domain.
CHAIN_TOLERANCE_STATES = 10
#: The InterProScan members whose site annotations are cross-referenced in a ``catalytic_site`` row.
SITE_MEMBERS = ("PIRSR", "CDD", "SFLD")
#: T824 (the user's option A of 2026-11-21): InterProScan reports a group of a PIRSR rule's sites only when every residue of the group meets its
#: condition, and drops a location with no such group (``pipeline/modules/pirsr/main.nf``, ``PARSE_PIRSR``). A reported group whose sites carry one of
#: these labels (a catalytic residue, a metal ligand) is positive evidence of catalytic integrity; it can never show a loss.
PIRSR = "PIRSR"
PIRSR_CATALYTIC_LABELS = ("ACT_SITE", "METAL")
PIRSR_SOURCE = "pirsr"
PIRSR_METHOD = heuristic_method("pirsr-integrity")
PIRSR_RULE = (
    "competent when InterProScan reports a group of the PIRSR rule whose sites include an active-site residue (ACT_SITE) or a metal ligand (METAL): "
    "InterProScan reports a group only when every residue of the group meets the rule's condition (pipeline/modules/pirsr/main.nf), so a "
    "reported group shows its residues are there; a lost residue is not reported, so this source never gives degraded"
)
STATUS_RULE = (
    "an essential site no alignment places a residue on while the protein has sequence there (the alignment stopped; the residues before and after what it aligned are aligned once more, each alone, "
    "and a residue placed with a posterior probability of at least 0.95 counts) is not read: not_assessed, never degraded; "
    "not_assessed when a marker site of the rule (a residue that selects the members of the model the rule is written for) holds none of its residues: the domain is outside the rule; "
    "truncated_model when the aligned match states cover less than the coverage threshold of the model's extent (the "
    "match states the rule's references align to) or do not reach an essential site; else degraded when an essential site holds another residue or a deletion; else competent; "
    "not_assessed when the protein's stretch does not align to the model"
)
ALIGNER = "hmmalign"
#: What each kind of integrity check is (T820, spec §4.4): the words of a row's ``integrity_kind_means``.
INTEGRITY_KIND_MEANS = {
    cr.CATALYTIC_KIND: "catalytic integrity: the residues an enzyme's catalysis needs (a catalytic residue, a cofactor or metal ligand of the active site)",
    cr.DOMAIN_KIND: "domain integrity: the residues a domain that is no enzyme needs to fold or bind (the zinc ligands of a DNA-binding domain)",
}


@dataclass(frozen=True)
class SiteMotif:
    """The residues around a site that a family's literature names as its signature (T488, comparison row B22). It is
    evidence beside the site, never a rule of the integrity label: the label rests on the cited residue alone."""

    name: str
    pattern: re.Pattern[str]
    before: int  # residues of the window before the site
    after: int  # residues of the window after the site
    source: str

    def window(self, sequence: str, position: int) -> str | None:
        """The ``before + 1 + after`` residues around ``position`` (1-based), ``None`` when the protein ends first."""
        start = position - 1 - self.before
        stop = position + self.after
        return sequence[start:stop] if start >= 0 and stop <= len(sequence) else None

    def qualifiers(self, sequence: str, position: int) -> dict[str, Any]:
        window = self.window(sequence, position)
        return {
            "motif": self.name,
            "motif_window": window,
            "motif_canonical": None if window is None else self.pattern.fullmatch(window.upper()) is not None,
            "motif_source": self.source,
            "motif_note": "evidence only: the integrity label rests on the cited residue, not on this motif; a non-canonical "
            "motif with the residue present is common among fungal P450s",
        }


#: The P450 heme-binding signature F-x-x-G-x-R-x-C-x-G: the heme-thiolate Cys is its eighth residue. It is the motif the
#: *R. edulis* Methods Report v2 counts (canonical in 45 of 59 P450s with the Cys at HMM state 411 in 57); PROSITE PS00086
#: ([FW]-[SGNH]-x-[GD]-{F}-[RKHPT]-{P}-C-[LIVMFAP]-[GAD]) is the looser pattern of the same region.
HEME_MOTIF = SiteMotif(
    "FxxGxRxCxG",
    re.compile(r"F..G.R.C.G"),
    7,
    2,
    "the P450 heme-binding signature F-x-x-G-x-R-x-C-x-G (the R. edulis Methods Report v2); PROSITE PS00086 is the looser pattern",
)
#: The motif of a site, by ``<rule id>:<site id>`` (the ``feature_id`` of its ``catalytic_site`` row).
SITE_MOTIFS: dict[str, SiteMotif] = {"p450_heme_thiolate:heme_cys": HEME_MOTIF}


def min_model_coverage() -> float:
    """The coverage under which a domain is ``truncated_model`` (``TOOL_DEFAULTS["bgc_annotate"]``; spec §4.4: the
    pack's number, calibrated by T282)."""
    return float(TOOL_DEFAULTS["bgc_annotate"]["integrity_min_model_coverage"])


def aligner_version() -> str:
    import pyhmmer

    return f"pyhmmer {pyhmmer.__version__}"


# --------------------------------------------------------------------------------------------------------------------
# One alignment to a model


@dataclass(frozen=True)
class Alignment:
    """A protein stretch aligned to a model by ``hmmalign``: for each match state, the residue on it (1-based position
    on the protein and the residue, with HMMER's posterior-probability symbol) or ``None`` for a deletion. ``first`` /
    ``last`` are the outermost match states that hold a residue (``None``: none does)."""

    model: str
    length: int
    states: Mapping[int, tuple[int, str, str] | None]
    first: int | None
    last: int | None
    stockholm: str = ""
    region: tuple[int, int] = (0, 0)
    #: The match states the first alignment of the whole stretch spans (``first`` and ``last`` span every state read, the flanks' too); ``None``: ``first`` and ``last``.
    main: tuple[int, int] | None = None
    #: The spans of match states that hold a residue read with confidence, one per alignment that read any (the whole stretch's, then each flank's).
    spans: tuple[tuple[int, int], ...] = ()
    #: The states a second, local alignment of a flank of the stretch (the residues before or after the first alignment's) placed a residue on, and its alignments.
    flank_states: frozenset[int] = frozenset()
    flank_stockholm: tuple[str, ...] = ()

    @property
    def main_span(self) -> tuple[int, int] | None:
        return self.main if self.main is not None else (None if self.first is None or self.last is None else (self.first, self.last))

    @property
    def blocks(self) -> tuple[tuple[int, int], ...]:
        if self.spans:
            return self.spans
        return () if self.first is None or self.last is None else ((self.first, self.last),)

    @property
    def coverage(self) -> float:
        """The span of the aligned match states over the model's length (0 when nothing aligned)."""
        if self.first is None or self.last is None:
            return 0.0
        return (self.last - self.first + 1) / self.length

    def extent_coverage(self, extent: tuple[int, int]) -> float:
        """The part of ``extent`` (a span of match states) the aligned span covers (0 when nothing aligned)."""
        shared = sum(max(0, min(hi, extent[1]) - max(lo, extent[0]) + 1) for lo, hi in self.blocks)
        return shared / (extent[1] - extent[0] + 1)

    @property
    def residues(self) -> tuple[int, int] | None:
        """The first and last residue aligned to a match state."""
        held = [value[0] for value in self.states.values() if value]
        return (min(held), max(held)) if held else None


def align_to_model(hmm: Any, sequence: str, start: int = 1, name: str = "query", flanks: bool = True) -> Alignment:
    """Align ``sequence`` (a stretch of a protein whose first residue is residue ``start``) to ``hmm`` with HMMER's ``hmmalign`` (pyhmmer; every consensus column kept,
    nothing trimmed) and read the residue on each match state. A local alignment stops where the protein stops matching the model (a deletion it does not bridge, a
    divergent start), so with ``flanks`` the residues before and after what it aligned are aligned to the model once more, each alone (:func:`read_flanks`)."""
    first = _align_once(hmm, sequence, start, name)
    return read_flanks(hmm, sequence, start, name, first) if flanks else first


def read_flanks(hmm: Any, sequence: str, start: int, name: str, aligned: Alignment) -> Alignment:
    """The alignment of a stretch with its flanks read: the residues before the first aligned residue and after the last are each aligned to ``hmm`` alone (a second,
    local ``hmmalign``), and a residue that alignment places on a state the first one did not reach, with HMMER's posterior probability of at least 0.95 (``*``), is
    added to the states read. Nothing else of a flank alignment is kept: a state it leaves empty or places with less confidence stays unread."""
    if aligned.first is None or aligned.last is None:
        return aligned
    head_end, tail_start = aligned.states[aligned.first][0], aligned.states[aligned.last][0] + 1
    flanks = []
    if aligned.first > 1 and head_end > start:
        flanks.append(("head", sequence[: head_end - start], start, lambda state: state < aligned.first))
    if aligned.last < aligned.length and tail_start <= start + len(sequence) - 1:
        flanks.append(("tail", sequence[tail_start - start :], tail_start, lambda state: state > aligned.last))
    states = dict(aligned.states)
    spans = [(aligned.first, aligned.last)]
    read: set[int] = set()
    stockholm: list[str] = []
    for side, piece, offset, wanted in flanks:
        other = _align_once(hmm, piece, offset, f"{name}/{side}")
        accepted = {state: value for state, value in other.states.items() if value and wanted(state) and value[2] == CONFIDENT}
        if accepted:
            states.update(accepted)
            read.update(accepted)
            spans.append((min(accepted), max(accepted)))
            stockholm.append(other.stockholm)
    if not read:
        return aligned
    held = [state for state, value in states.items() if value]
    return replace(
        aligned,
        states=states,
        first=min(held),
        last=max(held),
        main=(aligned.first, aligned.last),
        spans=tuple(sorted(spans)),
        flank_states=frozenset(read),
        flank_stockholm=tuple(stockholm),
    )


def _align_once(hmm: Any, sequence: str, start: int = 1, name: str = "query") -> Alignment:
    import pyhmmer
    from pyhmmer.easel import Alphabet, DigitalSequenceBlock, TextSequence

    alphabet = Alphabet.amino()
    digital = TextSequence(name=name.encode(), sequence=sequence).digitize(alphabet)
    msa = pyhmmer.hmmer.hmmalign(hmm, DigitalSequenceBlock(alphabet, [digital]), trim=False, digitize=False, all_consensus_cols=True)
    reference = msa.reference
    row = msa.alignment[0]
    # The alignment's posterior-probability line (``PP_cons``): with one sequence it is that sequence's own on every
    # match column (``*`` >= 0.95, a digit d for d/10 to (d+1)/10).
    posterior = str(msa.posterior_probabilities or "")
    states: dict[int, tuple[int, str, str] | None] = {}
    state = 0
    position = start - 1
    for column, (rf, residue) in enumerate(zip(reference, row, strict=True)):
        gap = residue in "-."
        if not gap:
            position += 1
        if rf in ".~-":
            continue
        state += 1
        states[state] = None if gap else (position, residue.upper(), posterior[column] if column < len(posterior) else "")
    held = [s for s, value in states.items() if value]
    buffer = io.BytesIO()
    msa.write(buffer, "stockholm")
    return Alignment(
        model=str(hmm.accession).split(".")[0],
        length=int(hmm.M),
        states=states,
        first=min(held) if held else None,
        last=max(held) if held else None,
        stockholm=buffer.getvalue().decode("utf-8"),
        region=(start, start + len(sequence) - 1),
    )


# --------------------------------------------------------------------------------------------------------------------
# The labels


@dataclass(frozen=True)
class SiteCall:
    """What a domain has at one site of the rule."""

    site: cr.Site
    state: str
    residue: str | None
    position: int | None
    posterior: str | None
    #: The residue was placed on the state by the second alignment of a flank, not by the alignment of the whole stretch.
    flank: bool = False

    def as_json(self) -> dict[str, Any]:
        return {
            "site": self.site.id,
            "label": self.site.label,
            "essential": self.site.essential,
            "marker": self.site.marker,
            "match_state": self.site.match_state,
            "expected": list(self.site.residues),
            "observed": self.residue,
            "position": self.position,
            "state": self.state,
            "posterior_probability": self.posterior or None,
            "read_by_flank_alignment": self.flank,
        }


@dataclass(frozen=True)
class Assessment:
    """The label of one domain and why."""

    status: str
    reason: str
    coverage: float
    calls: tuple[SiteCall, ...]

    @property
    def lost(self) -> list[str]:
        return [call.site.id for call in self.calls if call.site.essential and call.state in (SUBSTITUTED, DELETED)]

    @property
    def not_covered(self) -> list[str]:
        return [call.site.id for call in self.calls if call.site.essential and call.state == NOT_COVERED]

    @property
    def unread(self) -> list[str]:
        return [call.site.id for call in self.calls if call.site.essential and call.state == UNREAD]

    @property
    def outside(self) -> list[str]:
        """The marker sites the domain does not hold (a domain with any is outside the rule)."""
        return [call.site.id for call in self.calls if call.site.marker and call.state != PRESENT]


def _outside_state(alignment: Alignment, state: int) -> str:
    """A site whose match state no alignment of the stretch placed a residue on and that lies outside the span of the first alignment: :data:`NOT_COVERED` when
    the stretch ends before it (no residue is left to hold it: a truncation), :data:`UNREAD` when the stretch still has the residues to reach it (the alignment
    stopped there, which is no sign that the site is lost) or when it lies between two alignments."""
    if alignment.first is None or alignment.last is None:
        return NOT_COVERED
    if state > alignment.last:
        last = alignment.states[alignment.last]
        room = alignment.region[1] - last[0] if last else 0
        return UNREAD if room >= state - alignment.last else NOT_COVERED
    if state < alignment.first:
        first = alignment.states[alignment.first]
        room = first[0] - alignment.region[0] if first else 0
        return UNREAD if room >= alignment.first - state else NOT_COVERED
    return UNREAD


def call_sites(model: cr.ModelRule, alignment: Alignment) -> tuple[SiteCall, ...]:
    """Read each site of ``model`` on ``alignment``: the residue on its match state (``present`` or ``substituted``), a deletion of the first alignment
    (``deleted``: the state lies inside its span and holds no residue), ``not_covered`` (no residue is left on that side of the stretch to hold the state) or
    ``unread`` (no alignment placed a residue on it although the stretch has sequence there: nothing is known of the site)."""
    calls = []
    main = alignment.main_span
    for site in model.sites:
        held = alignment.states.get(site.match_state)
        if held is not None:
            position, residue, posterior = held
            calls.append(SiteCall(site, PRESENT if residue in site.residues else SUBSTITUTED, residue, position, posterior, site.match_state in alignment.flank_states))
        elif main is not None and main[0] <= site.match_state <= main[1]:
            calls.append(SiteCall(site, DELETED, None, None, None))
        else:
            calls.append(SiteCall(site, _outside_state(alignment, site.match_state), None, None, None))
    return tuple(calls)


def assess(model: cr.ModelRule, alignment: Alignment, min_coverage: float | None = None) -> Assessment:
    """The integrity label of one domain (spec §4.4, :data:`STATUS_RULE`)."""
    threshold = min_model_coverage() if min_coverage is None else float(min_coverage)
    if alignment.first is None:
        return Assessment(NOT_ASSESSED, "the protein's stretch does not align to the model", 0.0, ())
    calls = call_sites(model, alignment)
    coverage = round(alignment.extent_coverage(model.extent), 4)
    outside = [call for call in calls if call.site.marker and call.state != PRESENT]
    if outside:
        reason = (
            "the domain is outside the rule: it does not hold the marker residue(s) of the members the rule is written for ("
            + "; ".join(f"{call.site.id}: {'/'.join(call.site.residues)} expected, " + (f"{call.residue} found" if call.residue else "none found") for call in outside)
            + ")"
        )
        return Assessment(NOT_ASSESSED, reason, coverage, calls)
    lost = [call for call in calls if call.site.essential and call.state in (SUBSTITUTED, DELETED)]
    uncovered = [call for call in calls if call.site.essential and call.state == NOT_COVERED]
    unread = [call for call in calls if call.site.essential and call.state == UNREAD]
    if coverage < threshold:
        reason = (
            f"the alignment spans {coverage:.0%} of the model's extent (match states {alignment.first}-{alignment.last}; "
            f"the extent the references align to is {model.extent[0]}-{model.extent[1]} of {model.length}), under {threshold:.0%}"
        )
        return Assessment(TRUNCATED_MODEL, reason, coverage, calls)
    if lost:
        words = [
            f"{call.site.id} ({'/'.join(call.site.residues)} expected, "
            + (f"{call.residue} at {call.position}" if call.state == SUBSTITUTED else "deleted")
            + ")"
            for call in lost
        ]
        return Assessment(DEGRADED, "essential residue(s) lost: " + "; ".join(words), coverage, calls)
    if uncovered:
        reason = "the alignment does not reach the essential site(s) " + ", ".join(
            f"{call.site.id} (match state {call.site.match_state})" for call in uncovered
        )
        return Assessment(TRUNCATED_MODEL, reason, coverage, calls)
    if unread:
        reason = (
            "no alignment places a residue on the essential site(s) "
            + ", ".join(f"{call.site.id} (match state {call.site.match_state})" for call in unread)
            + " although the protein has sequence there: the site is not read, and no loss is shown"
        )
        return Assessment(NOT_ASSESSED, reason, coverage, calls)
    return Assessment(COMPETENT, "every essential residue of the rule is present", coverage, calls)


def mutated(sequence: str, position: int, residue: str = "A") -> str:
    """``sequence`` with residue ``position`` (1-based) replaced by ``residue`` (a point mutation, for the rules' tests)."""
    if not 1 <= position <= len(sequence):
        raise ValueError(f"position {position} is outside the sequence (1-{len(sequence)})")
    return sequence[: position - 1] + residue + sequence[position:]


# --------------------------------------------------------------------------------------------------------------------
# Domains from the InterProScan run


@dataclass(frozen=True)
class Location:
    """One location of a Pfam match in the InterProScan run (1-based inclusive)."""

    start: int
    end: int
    hmm_start: int | None
    hmm_end: int | None
    envelope_start: int
    envelope_end: int
    score: float | None
    evalue: float | None

    def as_json(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "hmm_start": self.hmm_start,
            "hmm_end": self.hmm_end,
            "envelope_start": self.envelope_start,
            "envelope_end": self.envelope_end,
            "score": self.score,
            "evalue": self.evalue,
        }


@dataclass(frozen=True)
class Domain:
    """One copy of a model on a protein: its locations and the stretch of the protein aligned for it."""

    model: str
    locations: tuple[Location, ...]
    region: tuple[int, int]

    @property
    def span(self) -> tuple[int, int]:
        return min(loc.envelope_start for loc in self.locations), max(loc.envelope_end for loc in self.locations)


def domains_of(model: str, locations: Iterable[Location], length: int) -> list[Domain]:
    """The copies of ``model`` on a protein of ``length`` residues, from its InterProScan locations (module docstring)."""
    ordered = sorted(locations, key=lambda loc: (loc.start, loc.end))
    groups: list[list[Location]] = []
    for loc in ordered:
        previous = groups[-1][-1] if groups else None
        continues = (
            previous is not None
            and loc.hmm_start is not None
            and previous.hmm_end is not None
            and loc.hmm_start > previous.hmm_end - CHAIN_TOLERANCE_STATES
            and loc.start > previous.start
        )
        if continues:
            groups[-1].append(loc)
        else:
            groups.append([loc])
    spans = [(min(l.envelope_start for l in g), max(l.envelope_end for l in g)) for g in groups]
    domains = []
    for index, group in enumerate(groups):
        begin = 1 if index == 0 else (spans[index - 1][1] + spans[index][0]) // 2 + 1
        finish = length if index == len(groups) - 1 else (spans[index][1] + spans[index + 1][0]) // 2
        begin, finish = max(1, min(begin, spans[index][0])), min(length, max(finish, spans[index][1]))
        domains.append(Domain(model, tuple(group), (begin, finish)))
    return domains


@dataclass
class _ProteinReading:
    length: int
    locations: dict[str, list[Location]] = field(default_factory=dict)
    sites: list[dict[str, Any]] = field(default_factory=list)
    #: T824: each location of a PIRSR match InterProScan reported, with its sites (a location exists only with a passing group)
    pirsr: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _RunReading:
    by_key: dict[str, _ProteinReading]
    keys_found: set[str]
    pfam_releases: set[str]
    version: str
    interpro_version: str
    json_sha256: str
    json_bytes: int
    results: int


def read_run(run_dir: Path, record: Mapping[str, Any], scope: Mapping[str, ProteinInput], models: Iterable[str]) -> _RunReading:
    """Stream the run's JSON once: for every protein of the scope, the Pfam locations of the rules' models and the
    sites InterProScan's site-annotating members wrote; the Pfam releases the run's matches name."""
    wanted = set(models)
    json_file = run_dir / RUN_JSON
    stream = RunJsonStream(json_file)
    by_key: dict[str, _ProteinReading] = {}
    found: set[str] = set()
    releases: set[str] = set()
    try:
        for result in stream:
            sequence = str(result.get("sequence") or "")
            try:
                key = sequence_key(sequence)
            except NoUsableTranslation:
                continue
            if key not in scope:
                continue
            found.add(key)
            reading = _ProteinReading(length=len(sequence.rstrip("*")))
            for match in result.get("matches") or []:
                signature = match.get("signature") or {}
                library_release = signature.get("signatureLibraryRelease") or {}
                library = str(library_release.get("library") or match.get("source") or "")
                accession = _clean(signature.get("accession"))
                if library.casefold() == "pfam":
                    releases.add(str(library_release.get("version") or ""))
                for location in match.get("locations") or []:
                    if library.upper() == PIRSR:  # T824
                        loc_start, loc_end = _int(location.get("start")), _int(location.get("end"))
                        reported = [
                            {"description": _clean(site.get("description")), "residue": _clean(where.get("residue")), "start": _int(where.get("start")), "end": _int(where.get("end"))}
                            for site in location.get("sites") or []
                            for where in site.get("siteLocations") or []
                        ]
                        if loc_start is not None and loc_end is not None and reported:
                            reading.pirsr.append(
                                {"signature": accession, "release": str(library_release.get("version") or ""), "start": loc_start, "end": loc_end,
                                 "evalue": _float(location.get("evalue")), "score": _float(location.get("score")), "sites": reported}
                            )
                    if library.upper() in SITE_MEMBERS:
                        for site in location.get("sites") or []:
                            for where in site.get("siteLocations") or []:
                                start, end = _int(where.get("start")), _int(where.get("end"))
                                if start is not None and end is not None:
                                    reading.sites.append(
                                        {
                                            "member": library,
                                            "signature": accession,
                                            "description": _clean(site.get("description")),
                                            "residue": _clean(where.get("residue")),
                                            "start": start,
                                            "end": end,
                                        }
                                    )
                    if library.casefold() != "pfam" or accession not in wanted:
                        continue
                    start, end = _int(location.get("start")), _int(location.get("end"))
                    if start is None or end is None or not 1 <= start <= end:
                        continue
                    env_start = _int(location.get("envelopeStart")) or start
                    env_end = _int(location.get("envelopeEnd")) or end
                    reading.locations.setdefault(accession, []).append(
                        Location(
                            start=start,
                            end=end,
                            hmm_start=_int(location.get("hmmStart")),
                            hmm_end=_int(location.get("hmmEnd")),
                            envelope_start=min(env_start, start),
                            envelope_end=max(env_end, end),
                            score=_float(location.get("score")),
                            evalue=_float(location.get("evalue")),
                        )
                    )
            by_key[key] = reading
    except (OSError, RunJsonError) as exc:
        raise InterProScanRunUnusable(f"The run's JSON {json_file} cannot be read: {exc}") from exc
    recorded = record.get("tool_version") or {}
    version = stream.header.get("interproscan-version") or str(recorded.get("interproscan") or "")
    interpro = stream.header.get("interpro-version") or str(recorded.get("interpro") or "")
    return _RunReading(
        by_key=by_key,
        keys_found=found,
        pfam_releases={release for release in releases if release},
        version=version,
        interpro_version=interpro,
        json_sha256=stream.sha256 or "",
        json_bytes=stream.bytes,
        results=stream.results,
    )


# --------------------------------------------------------------------------------------------------------------------
# Rows


def _evidence_class(feature_type: str) -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def _row(feature_type: str, method: str, **fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "tool": TOOL,
        "tool_version": FUNSUITE_VERSION,
        "method": method,
        "db_name": cr.DATABASE_NAME,
        "db_version": cr.rules_sha256()[:16],
        "feature_type": feature_type,
        "feature_id": "",
        "feature_label": None,
        "q_start": None,
        "q_end": None,
        "score": None,
        "score_kind": None,
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(feature_type),
        "level_hint": LEVEL,
        "qualifiers": {},
    }
    row.update(fields)
    row["qualifiers"] = _jsonable(row["qualifiers"])
    return row


def domain_rows(
    rule: cr.Rule,
    model: cr.ModelRule,
    domain: Domain,
    alignment: Alignment | None,
    assessment: Assessment,
    sites: Sequence[Mapping[str, Any]],
    pfam_release: str,
    threshold: float,
    sequence: str = "",
) -> list[dict[str, Any]]:
    """The ``catalytic_site`` rows and the ``integrity_status`` row of one domain. ``sequence`` is the protein's, for the
    motif a site names (:data:`SITE_MOTIFS`)."""
    common = {
        "rule": rule.id,
        "family": rule.family,
        "kind": rule.kind,
        "integrity_kind": rule.integrity_kind,
        "copies": rule.copies,
        "model": model.accession,
        "model_version": model.version,
        "model_name": model.name,
        "pfam_release": pfam_release,
        "interproscan_locations": [loc.as_json() for loc in domain.locations],
        "aligned_region": list(domain.region),
        "aligner": f"{ALIGNER} ({aligner_version()})",
    }
    rows = []
    for call in assessment.calls:
        if call.position is None:
            continue
        upstream = [site for site in sites if site["start"] <= call.position <= site["end"]]
        motif = SITE_MOTIFS.get(f"{rule.id}:{call.site.id}")
        rows.append(
            _row(
                CATALYTIC_SITE,
                SITE_METHOD,
                feature_id=f"{rule.id}:{call.site.id}",
                feature_label=f"{call.site.label} ({rule.family})",
                q_start=call.position,
                q_end=call.position,
                qualifiers={
                    **common,
                    **call.as_json(),
                    "residues_source": call.site.residues_source,
                    "upstream_sites": upstream,
                    **(motif.qualifiers(sequence, call.position) if motif is not None and sequence else {}),
                },
            )
        )
    aligned = alignment.residues if alignment is not None else None
    start, end = aligned if aligned else domain.span
    rows.append(
        _row(
            INTEGRITY_STATUS,
            INTEGRITY_METHOD,
            feature_id=f"{model.accession}:{assessment.status}",
            feature_label=f"{rule.family} ({model.name}, {model.version}): {assessment.status}",
            q_start=start,
            q_end=end,
            t_coverage=round(min(1.0, assessment.coverage), 6) if alignment is not None else None,
            qualifiers={
                **common,
                "status": assessment.status,
                "reason": assessment.reason,
                "status_rule": STATUS_RULE,
                "coverage": assessment.coverage,
                "coverage_of": "the model's extent: the match states the rule's cited references align to",
                "model_extent": list(model.extent),
                "model_coverage": round(alignment.coverage, 4) if alignment is not None else None,
                "min_model_coverage": threshold,
                "aligned_match_states": [alignment.first, alignment.last] if alignment is not None else None,
                "model_length": model.length,
                "sites": [call.as_json() for call in assessment.calls],
                "lost_essential_sites": assessment.lost,
                "uncovered_essential_sites": assessment.not_covered,
                "unread_essential_sites": assessment.unread,
                "aligned_blocks": [list(block) for block in alignment.blocks] if alignment is not None else None,
                "flank_alignments": len(alignment.flank_stockholm) if alignment is not None else None,
                "degraded_means": "an essential residue of the family is not there; not a call that the protein is nonfunctional (spec §4.4, P9)",
                "integrity_kind_means": INTEGRITY_KIND_MEANS[rule.integrity_kind],
                # T820: the characterized proteins the rule's curation found without the residue; reconciliation keeps the E1 of a gene whose reference is one (P16)
                **({"members_without": list(model.members_without)} if assessment.status == DEGRADED and model.members_without else {}),
            },
        )
    )
    return rows


def pirsr_rows(locations: Sequence[Mapping[str, Any]], interproscan_version: str) -> list[dict[str, Any]]:
    """T824 (option A): one ``integrity_status`` row ``<PIRSR rule>:competent`` per PIRSR location InterProScan reported with a site labelled
    :data:`PIRSR_CATALYTIC_LABELS`; positive only (``positive_only``, ``integrity_source`` ``pirsr``). Two locations of one rule are one row (the first)."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for location in locations:
        labels = sorted({str(site.get("description") or "").split(":", 1)[0].strip() for site in location["sites"]})
        if not set(labels) & set(PIRSR_CATALYTIC_LABELS) or location["signature"] in seen:
            continue
        seen.add(location["signature"])
        rows.append(
            _row(
                INTEGRITY_STATUS,
                PIRSR_METHOD,
                feature_id=f"{location['signature']}:{COMPETENT}",
                feature_label=f"InterProScan PIRSR rule {location['signature']}: its {', '.join(label for label in labels if label in PIRSR_CATALYTIC_LABELS)} group holds its residues",
                q_start=location["start"],
                q_end=location["end"],
                db_name=PIRSR,  # the rule's database and release, as InterProScan names them, not FunSuite's rules file
                db_version=location["release"] or None,
                score=location["score"],
                score_kind="hmmsearch_bits" if location["score"] is not None else None,
                evalue=location["evalue"],
                qualifiers={
                    "rule": PIRSR_SOURCE,
                    "integrity_source": PIRSR_SOURCE,
                    "positive_only": True,
                    "integrity_kind": cr.CATALYTIC_KIND,
                    "status": COMPETENT,
                    "signature": location["signature"],
                    "pirsr_release": location["release"],
                    "interproscan_version": interproscan_version,
                    "site_labels": labels,
                    "sites": list(location["sites"]),
                    "evalue": location["evalue"],
                    "score": location["score"],
                    "status_rule": PIRSR_RULE,
                    "integrity_kind_means": INTEGRITY_KIND_MEANS[cr.CATALYTIC_KIND],
                },
            )
        )
    return rows


def add_domain_rows(rows: list[dict[str, Any]], domain: Sequence[Mapping[str, Any]]) -> None:
    """Add the rows of one domain (:func:`domain_rows`) to ``rows``, the rows of its protein so far. A ``catalytic_site`` row
    that one already holds (the same ``<rule>:<site>`` on the same residue, so the same evidence id: another model of the
    rule placed the site there) is not added again: its model's call is appended to the held row's :data:`ALSO_READ_BY`.
    The held row, its state and its label are the first model's."""
    held = {
        (row["feature_id"], row["q_start"], row["q_end"], row["db_version"]): row for row in rows if row["feature_type"] == CATALYTIC_SITE
    }
    for row in domain:
        key = (row["feature_id"], row["q_start"], row["q_end"], row["db_version"])
        if row["feature_type"] == CATALYTIC_SITE and key in held:
            qualifiers = row["qualifiers"]
            held[key]["qualifiers"].setdefault(ALSO_READ_BY, []).append({name: qualifiers.get(name) for name in _ALSO_READ_BY_FIELDS})
            continue
        rows.append(dict(row))
        if row["feature_type"] == CATALYTIC_SITE:
            held[key] = rows[-1]


# --------------------------------------------------------------------------------------------------------------------
# The annotator


@register_annotator
class CatalyticIntegrity(Annotator):
    """``catalytic_integrity`` (T277, spec §8 and §16): the cited residue rules on HMM alignments of the domains the
    InterProScan run reports. :meth:`describe` streams the run once and reads the installed models; :meth:`annotate`
    aligns and labels each domain of its chunk; :meth:`finish` makes the summary."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (cr.TOOL,)  # the pinned Pfam models (funsuite setup --tools catalytic_integrity) and pyhmmer
    reads_runs = (INTERPROSCAN_RUN,)
    chunk_size = 1000
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reading: _RunReading | None = None
        self._run_dir: Path | None = None
        self._models: dict[str, Any] = {}
        self._rule_set: cr.RuleSet | None = None
        self._manifest: Mapping[str, Any] = {}
        self._seconds = 0.0
        self._domains = 0
        self._outside = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        rule_set = cr.load_rules()
        problems, manifest = cr.installed_models_problems(rule_set=rule_set)
        if problems:
            raise RuntimeError("; ".join(problems) + f". {cr.SETUP_HINT}")
        active = rule_set.active_models()
        run_dir, record = readable_run(context.runs.get(INTERPROSCAN_RUN), ANNOTATOR)
        started = time.monotonic()
        reading = read_run(run_dir, record, context.proteins, active)
        read_seconds = round(time.monotonic() - started, 3)
        missing = sorted(set(context.proteins) - reading.keys_found)
        if missing:
            raise missing_proteins_error(missing, context.proteins, run_dir, context.sample_dir, reading.results)
        other = sorted(reading.pfam_releases - {rule_set.pfam_release})
        if other:
            raise InterProScanRunUnusable(
                f"The InterProScan run {_tree_path(run_dir, context.sample_dir)} matched Pfam {', '.join(other)}; the catalytic "
                f"rules are written on the match states of Pfam {rule_set.pfam_release} (src/funsuite_bgc_np/resources/"
                f"{cr.RULES_FILE}): rebuild them with resources/build_catalytic_rules.py for that release."
            )
        models = cr.load_models(accessions=list(active))
        with self._lock:
            self._reading, self._run_dir, self._models, self._rule_set, self._manifest = reading, run_dir, models, rule_set, manifest
            self._seconds, self._domains, self._outside = 0.0, 0, 0
        record_file = _record_path(run_dir)
        inputs = (
            *([_tree_path(record_file, context.sample_dir)] if record_file else []),
            _tree_path(run_dir / RUN_JSON, context.sample_dir),
        )
        databases = (
            AnnotationDatabase(name=cr.DATABASE_NAME, version=cr.rules_sha256()[:16], sha256=cr.rules_sha256(), version_source="pinned"),
            AnnotationDatabase(name="Pfam", version=rule_set.pfam_release, sha256=str(manifest.get("models_sha256") or "") or None, version_source="pinned"),
        )
        context.log(
            f"{ANNOTATOR}: InterProScan {reading.version} run ({reading.results} sequence(s)) read in {read_seconds} s; "
            f"{len(rule_set.active_rules())} active rule(s) on {len(active)} Pfam {rule_set.pfam_release} model(s), "
            f"aligned with {ALIGNER} ({aligner_version()})"
        )
        threshold = min_model_coverage()
        return AnnotatorDescription(
            tool_version=FUNSUITE_VERSION,
            version_source="live",
            databases=databases,
            parameters={
                "interproscan_json_sha256": reading.json_sha256,
                "rules_sha256": cr.rules_sha256(),
                "models_sha256": manifest.get("models_sha256"),
                "pfam_release": rule_set.pfam_release,
                "aligner": aligner_version(),
                "min_model_coverage": threshold,
                "chain_tolerance_states": CHAIN_TOLERANCE_STATES,
                "status_rule": STATUS_RULE,
                "catalytic_version": CATALYTIC_VERSION,
                "funsuite_version": FUNSUITE_VERSION,
            },
            command=(),
            inputs=inputs,
            tool_runs=(
                ToolRunDescription(tool=TOOL, tool_version=FUNSUITE_VERSION, version_source="live", databases=databases, inputs=inputs, wall_time_s=read_seconds),
            ),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            reading, models, rule_set = self._reading, self._models, self._rule_set
        assert reading is not None and rule_set is not None, "annotate() before describe()"
        active = rule_set.active_models()
        threshold = min_model_coverage()
        started = time.monotonic()
        rows: dict[str, list[dict[str, Any]]] = {}
        stockholm: list[str] = []
        domains = 0
        outside = 0
        for protein in proteins:
            rows[protein.seq_key] = []
            protein_reading = reading.by_key.get(protein.seq_key)
            if protein_reading is None:
                continue
            for accession in sorted(protein_reading.locations):
                rule, model = active[accession]
                for domain in domains_of(accession, protein_reading.locations[accession], len(protein.translation)):
                    domains += 1
                    begin, finish = domain.region
                    name = f"{protein.seq_key}/{begin}-{finish}"
                    alignment = align_to_model(models[accession], protein.translation[begin - 1 : finish], begin, name)
                    assessment = assess(model, alignment, threshold)
                    for block in (alignment.stockholm, *alignment.flank_stockholm):
                        stockholm.append(block.replace("# STOCKHOLM 1.0\n", f"# STOCKHOLM 1.0\n#=GF ID {model.version}\n#=GF DE {rule.id}\n", 1))
                    if assessment.outside:
                        # the domain is outside the rule (it holds none of the marker residues of the members the rule is written for): it is no finding about the protein, so it
                        # makes no row and never lowers the label another domain of the gene gave; the alignment is kept and the summary counts it
                        outside += 1
                        continue
                    add_domain_rows(
                        rows[protein.seq_key],
                        domain_rows(
                            rule,
                            model,
                            domain,
                            alignment if assessment.status != NOT_ASSESSED else None,
                            assessment,
                            protein_reading.sites,
                            rule_set.pfam_release,
                            threshold,
                            protein.translation,
                        ),
                    )
            # T824: InterProScan's PIRSR as a positive-only source; reconciliation reads these rows only for a gene no rule of FunSuite's read
            rows[protein.seq_key].extend(pirsr_rows(protein_reading.pirsr, reading.version))
        (workdir / "alignments.sto").write_text("".join(block for block in stockholm if block), encoding="utf-8")
        with self._lock:
            self._seconds += time.monotonic() - started
            self._domains += domains
            self._outside += outside
        return rows

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            reading, rule_set, seconds, domains, outside = self._reading, self._rule_set, self._seconds, self._domains, self._outside
        assert reading is not None and rule_set is not None, "finish() before describe()"
        tool_runs = tuple(replace(entry, wall_time_s=round((entry.wall_time_s or 0.0) + seconds, 3)) for entry in description.tool_runs)
        summary = self._summary(reading, rule_set, rows, context, seconds, domains, outside)
        context.log(
            f"{ANNOTATOR}: {summary['domains']['assessed']} domain(s) on {summary['domains']['genes']} gene(s): "
            + ", ".join(f"{status} {count}" for status, count in summary["domains"]["by_status"].items())
        )
        return replace(description, tool_runs=tool_runs, summary=summary)

    def _summary(
        self,
        reading: _RunReading,
        rule_set: cr.RuleSet,
        rows: Mapping[str, Sequence[Mapping[str, Any]]],
        context: AnnotatorContext,
        seconds: float,
        domains_now: int,
        outside_now: int = 0,
    ) -> dict[str, Any]:
        """``metadata.annotator_summaries.catalytic_integrity``: the run read, the rules and models, the domains by label
        and by rule, the genes behind each label, and the rows per feature type."""
        by_status: dict[str, int] = {status: 0 for status in STATUSES}
        by_kind: dict[str, dict[str, int]] = {kind: {} for kind in cr.INTEGRITY_KINDS}
        by_rule: dict[str, dict[str, int]] = {}
        genes_by_status: dict[str, set[str]] = {status: set() for status in STATUSES}
        gene_worst: dict[str, str] = {}
        flagged: dict[str, list[dict[str, Any]]] = {DEGRADED: [], TRUNCATED_MODEL: [], NOT_ASSESSED: []}
        by_type: dict[str, dict[str, int]] = {}
        genes_by_type: dict[str, set[str]] = {}
        assessed = 0
        pirsr: dict[str, Any] = {"rows": 0, "genes": set(), "rules": set()}  # T824: InterProScan's PIRSR rows, apart from the residue rules' domains
        sites: dict[str, Any] = {"gene_rows": 0, "essential": 0, "by_state": {PRESENT: 0, SUBSTITUTED: 0}, "with_an_upstream_site": 0}
        for key, protein_rows in rows.items():
            tags = context.proteins[key].locus_tags if key in context.proteins else ()
            for row in protein_rows:
                feature_type = row["feature_type"]
                by_type.setdefault(feature_type, {"gene_rows": 0, "genes": 0})["gene_rows"] += len(tags)
                genes_by_type.setdefault(feature_type, set()).update(tags)
                qualifiers = row.get("qualifiers") or {}
                if feature_type == CATALYTIC_SITE:
                    sites["gene_rows"] += len(tags)
                    sites["essential"] += len(tags) if qualifiers.get("essential") else 0
                    sites["by_state"][str(qualifiers.get("state"))] = sites["by_state"].get(str(qualifiers.get("state")), 0) + len(tags)
                    sites["with_an_upstream_site"] += len(tags) if qualifiers.get("upstream_sites") else 0
                if feature_type != INTEGRITY_STATUS:
                    continue
                if qualifiers.get("integrity_source") == PIRSR_SOURCE:
                    pirsr["rows"] += len(tags)
                    pirsr["genes"].update(tags)
                    pirsr["rules"].add(str(qualifiers.get("signature")))
                    continue
                status = str(qualifiers.get("status"))
                rule = str(qualifiers.get("rule"))
                assessed += len(tags)
                by_status[status] = by_status.get(status, 0) + len(tags)
                by_rule.setdefault(rule, {}).setdefault(status, 0)
                by_rule[rule][status] += len(tags)
                kind = str(qualifiers.get("integrity_kind") or cr.CATALYTIC_KIND)
                by_kind.setdefault(kind, {}).setdefault(status, 0)
                by_kind[kind][status] += len(tags)
                genes_by_status.setdefault(status, set()).update(tags)
                for tag in tags:
                    previous = gene_worst.get(tag)
                    if previous is None or STATUSES.index(status) < STATUSES.index(previous):
                        gene_worst[tag] = status
                if status in flagged:
                    for tag in tags:
                        flagged[status].append(
                            {
                                "locus_tag": tag,
                                "rule": rule,
                                "model": qualifiers.get("model"),
                                "span": [row.get("q_start"), row.get("q_end")],
                                "reason": qualifiers.get("reason"),
                            }
                        )
        for feature_type, tags in genes_by_type.items():
            by_type[feature_type]["genes"] = len(tags)
        worst_counts = {status: sum(1 for value in gene_worst.values() if value == status) for status in STATUSES}
        scope_genes = {tag for protein in context.proteins.values() for tag in protein.locus_tags}
        return {
            "interproscan": {
                "version": reading.version,
                "interpro_version": reading.interpro_version,
                "pfam_releases": sorted(reading.pfam_releases),
                "run_dir": _tree_path(self._run_dir, context.sample_dir) if self._run_dir else None,
                "json_results": reading.results,
                "json_bytes": reading.json_bytes,
                "read": "interproscan.json, streamed one result at a time: the Pfam matches of the rules' models and the sites of PIRSR, CDD and SFLD",
            },
            "rules": {
                "file": f"resources/{cr.RULES_FILE}",
                "sha256": cr.rules_sha256(),
                "version": rule_set.version,
                "curation_status": rule_set.curation_status,
                "pfam_release": rule_set.pfam_release,
                "active": [rule.id for rule in rule_set.active_rules()],
                "by_integrity_kind": {kind: [rule.id for rule in rule_set.active_rules() if rule.integrity_kind == kind] for kind in cr.INTEGRITY_KINDS},
                "draft": [rule.id for rule in rule_set.rules if not rule.active],
                "left_out": [str(entry.get("rule") or entry.get("what") or "") for entry in rule_set.left_out],
                "models": sorted(rule_set.active_models()),
            },
            "models": {
                "root": str(cr.catalytic_models_root()),
                "sha256": self._manifest.get("models_sha256"),
                "pfam_release": self._manifest.get("pfam_release"),
            },
            "aligner": f"{ALIGNER} ({aligner_version()})",
            "min_model_coverage": min_model_coverage(),
            "status_rule": STATUS_RULE,
            "domains": {
                "assessed": assessed,
                "genes": len(gene_worst),
                "by_status": dict(by_status),
                "by_integrity_kind": {kind: dict(sorted(counts.items())) for kind, counts in by_kind.items()},
                "by_rule": {rule: dict(sorted(counts.items())) for rule, counts in sorted(by_rule.items())},
                "aligned_now": domains_now,
                "outside_the_rule": outside_now,
                "wall_time_s": round(seconds, 3),
            },
            "genes": {
                "in_scope": len(scope_genes),
                "with_a_rule_domain": len(gene_worst),
                "without_a_rule_domain": len(scope_genes) - len(gene_worst),
                "by_most_severe_label": worst_counts,
                "most_severe_label_order": list(STATUSES),
                "by_status": {status: sorted(tags) for status, tags in genes_by_status.items() if tags},
            },
            # T824: InterProScan's PIRSR as a positive-only source (reconciliation reads a row only for a gene no other source reads)
            "pirsr": {"rows": pirsr["rows"], "genes": len(pirsr["genes"]), "rules": sorted(pirsr["rules"]), "labels": list(PIRSR_CATALYTIC_LABELS), "rule": PIRSR_RULE},
            "flagged": {status: sorted(entries, key=lambda e: (e["locus_tag"], str(e["model"]), e["span"])) for status, entries in flagged.items() if entries},
            # a site whose residue InterProScan's PIRSR, CDD or SFLD member also annotates (an upstream corroboration of
            # the rule's position, never an input of the label)
            "catalytic_sites": sites,
            "rows_by_feature_type": dict(sorted(by_type.items())),
            "rows": {
                "gene_rows": sum(entry["gene_rows"] for entry in by_type.values()),
                "genes": len({tag for tags in genes_by_type.values() for tag in tags}),
            },
        }
