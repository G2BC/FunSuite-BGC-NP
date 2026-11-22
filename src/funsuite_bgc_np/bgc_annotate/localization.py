"""BGC Annotate: localization and topology (T275; spec ``docs/bgc_annotate.md`` §3, §4.1, §5, §8, §9 and §14,
"The localization annotator").

The annotator ``localization`` says where a protein of the consolidated BGCs goes, never what it does: its rows are hints,
never a role, and never raise a gene's level on their own (spec §5 rule 1, P3). It has three sources, each recorded as a
tool run of its own (data dictionary §8.F):

* **The InterProScan run of the BGC proteins** that ``interproscan_ingest`` makes earlier in the same BGC Annotate run
  (decision 41, T316; read, never run again: ``AnnotatorContext.runs``): the matches of the localization members spec
  §4.1 names, SignalP 6 (``SignalP-Euk``, fast; only when the user's licensed copy is installed,
  decisions 39 and 40), DeepTMHMM2 (the default set, decision 40) and Phobius (only from the user's licensed copy, decisions 39 and 77, card T306). One
  ``signal_peptide`` or ``tm_topology`` row per location, ``method`` the member's own (``upstream:signalp@6.0i`` ...),
  level hint E3. The JSON is streamed one result at a time (:class:`~funsuite_bgc_np.interproscan.RunJsonStream`), as
  ``interproscan_ingest`` reads it (T268). TMbed, InterProScan's other topology member, is not run (decision 41, card
  T329: measured against DeepTMHMM2, it added nothing material; spec §14.8); a TMbed match in a run's JSON would be
  counted in the summary and give no row. A member the run did not have (a licensed member not installed: the run's
  record says why) is a ``not_requested`` tool run with that reason, and no row is made up for it.
* **FunSuite's peroxisomal-signal rules** (``tool`` ``funsuite``, ``funsuite-heuristic:pts1`` / ``pts2``, level hint
  E4): PTS1, the C-terminal tripeptide ``[SAC][KRH]L`` (Gould et al. 1989), and PTS2, the nonapeptide
  ``[RK][LVI].{5}[HQ][LA]`` within the first 30 residues (the canonical consensus, Glover et al. 1994 as Kunze et al.
  2011 cite it). Only the classical consensus: the Met at the last position of PTS1 and the Phe at the last position of
  PTS2 are not written (card T330, option B, the user's decision of 2026-11-07, board decision 84).
* **DeepLoc 2.1** (Fast model, ESM-1b), from the user's licensed copy when it is installed (decision 40, T293): run on
  the proteins of the scope through :class:`~funsuite_bgc_np.deeploc2.DeepLoc2Driver` (one driver process per chunk of
  the runner, bounded by the step's time limit, ``timeouts.bgc_annotate``), upstream's own table kept unchanged under
  ``bgc_annotate/raw/localization/<chunk>/``. One ``subcellular_location`` row per localization and per membrane type
  upstream called, with its probability, every probability and the sorting signals upstream called in the qualifiers,
  level hint E4 (ML only, spec §5). DeepLoc is a eukaryotic predictor: a "Plastid" call is kept as upstream wrote it,
  marked not applicable on fungi, level hint E5 (it never informs anything), and so are its chloroplast and thylakoid
  transit-peptide signals. Not installed: the tool run says "not installed (licensed, optional)" and no row is made.

* **TargetP 2.0**, from the user's licensed copy when they chose it at ``funsuite setup`` (decision 79, T681; ``targetp.py``): run on the
  proteins of the scope as its own process (``targetp -fasta ... -org non-pl -format short``, one process per runner chunk, the step's
  time limit), its summary kept unchanged beside the chunk (``targetp_summary.targetp2``). One ``signal_peptide`` row for each protein it
  calls ``SP`` (``TargetP:SP``, residues 1 to the cleavage site, its probability, level hint E4: an ML predictor alone); a protein it calls
  ``mTP`` (a mitochondrial transit peptide) or ``noTP`` has no row, and the summary counts them. The secretion class reads the ``SP`` rows as a second
  opinion beside SignalP 6 (reconciliation, ``targetp_only`` and ``targetp_disagrees_with_signalp``). Not chosen: the tool run says "not chosen at
  setup" and no row is made. Since T706 (decision 80) the Linux build runs natively on a Linux x86-64 host and in a pinned ``linux/amd64`` container
  elsewhere (macOS); the pre-flight loads it (``targetp -version``) on that route, each chunk keeps the route that made it (``targetp_run.json``)
  and the route is not in the cache key (the build is the same file and its output is identical).

Two more kinds of rows are FunSuite's, made from the protein and from the InterProScan run alone (T481, spec §14.9), so they ride
with the run's rows and follow the protein's digest like them (a change of the rule annotates only the proteins whose rows
change, and DeepLoc is not run again for the others):

* **ER retention** (``er_retention_signal``, ``funsuite-heuristic:er-retention``): the C-terminal tetrapeptide ``[HKR]DEL``
  (KDEL in animals, Munro and Pelham 1987; HDEL in yeast, Pelham et al. 1988), E4; a protein that ends in PROSITE PS00014's
  broader pattern ``[KRHQSA][DENQ]EL`` without being ``[HKR]DEL`` gets a row too, level E5 and ``ps00014_broad`` only (a
  reporting flag: it decides nothing).
* **A topology DeepTMHMM2 did not give** (``tm_topology_check``, ``funsuite-heuristic:deeptmhmm2-full-length-check``): T482's
  full-length check names the proteins DeepTMHMM2 returned no full-length topology for; DeepTMHMM2 writes a record only for
  membrane proteins, so such a protein would otherwise read as having no transmembrane segment. One row per such protein
  (E5), the problem in the qualifiers; reconciliation reads it as "not assessed" (T501: the gene's ``tm_count`` is ``null``
  where no other transmembrane source answers, it carries the flag ``tm_topology_not_assessed``, no P7 mismatch is made of it, and
  the classical-secretion class, ``secretion_class``, does not count it as having no helix). The run's record names every such
  protein (``not_full_length`` and ``not_full_length_rest``), however many.

The runner caches every protein's rows under one cache key (the InterProScan release and members, DeepLoc's installed
copy and the FunSuite version) and, per protein, a digest of the rows its own result in the run gives
(``AnnotatorDescription.protein_digests``, T345): a re-run with nothing changed runs no DeepLoc, and neither does a
change of the scope for the proteins it keeps (the run of the scope is rewritten, their own results are not), so
DeepLoc reads only the proteins it has not read, while the rows from the run follow the run (a protein whose own result
changed is annotated again).

The peroxisomal-signal rules are the annotator's reading, not part of its tool run (T330, ``AnnotatorDescription.reading_parameters``): the
rule texts and :data:`PTS_ROWS_VERSION` give the reading key, kept in each chunk beside the cache key, and :meth:`Localization.reread` makes
a cached chunk's rows again from what it kept (the protein sequences, DeepLoc's ``deeploc2_results.csv`` and TargetP's summary), so a new rule
runs neither DeepLoc nor TargetP on the proteins of a tree annotated before; InterProScan, whose SignalP 6 matches this annotator reads, is
never run here.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from ..annotation_contract import NoUsableTranslation, sequence_key, vocabulary
from ..consolidation.models import heuristic_method, upstream_method
from ..deeploc2 import (
    DEEPLOC2_DRIVER_NAME,
    DEEPLOC2_ESM_MODEL,
    DEEPLOC2_METHOD,
    DEEPLOC2_MODEL,
    DEEPLOC2_PINS,
    DEEPLOC2_VERSION,
    ESM1B_FILES,
    FAST_MAX_RESIDUES,
    RESULTS_CSV as DEEPLOC_TABLE_FILE,
    DeepLoc2Driver,
    DeepLoc2Input,
    check_deeploc2_health,
    deeploc2_root,
    parse_results,
)
from ..interproscan import (
    RUN_JSON,
    RunJsonError,
    RunJsonStream,
    _application_key,
    sequence_md5,
)
from ..defaults import TOOL_DEFAULTS
from ..licensed_tools import DEEPLOC2, NOT_CHOSEN, TARGETP, is_requested, manifest_sha256, not_chosen_note, package_version
from ..targetp import (
    ROUTE_NATIVE,
    RUN_RECORD_NAME as TARGETP_RUN_RECORD,
    SIGNAL_PEPTIDE_CALL as TARGETP_SP_CALL,
    SUMMARY_SUFFIX as TARGETP_SUMMARY_SUFFIX,
    TARGETP_FORMAT,
    TARGETP_ORGANISM,
    TARGETP_ROWS_VERSION,
    TARGETP_TOOL,
    TARGETP_VERSION,
    CALLS as TARGETP_CALLS,
    TargetPCall,
    TargetPError,
    TargetPRoute,
    check_targetp_health,
    command_words as targetp_command_words,
    count_calls,
    parse_summary as parse_targetp_summary,
    run_targetp,
    targetp_program,
    targetp_root,
)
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
    NOT_A_LOCALIZATION_SOURCE,
    InterProScanRunUnusable,
    missing_proteins_error,
    readable_run,
    _clean,
    _float,
    _int,
    _jsonable,
    _record_path,
    _tree_path,
    UNKNOWN_MEMBER_USE as UNKNOWN_USE,
    member_use,
)

#: The annotator's id (spec §8) and the tool its not-requested record names: the run it reads first.
ANNOTATOR = "localization"
TOOL = "InterProScan"
#: The version of this module's tool runs' reading: it is in the cache key, so a change annotates every protein again (DeepLoc included). The
#: peroxisomal-signal rules are not in it: they are the reading key (:data:`PTS_ROWS_VERSION`, T330), so a new rule re-reads the cached chunks.
LOCALIZATION_VERSION = "1"
#: What the qualifiers of an InterProScan row say of where it comes from (the card's ``source: interproscan6``).
INTERPROSCAN_SOURCE = "interproscan6"
#: The level hints (spec §5 rule 1): the InterProScan members' rows E3 (the pack's A08 hints), the PTS rules and
#: DeepLoc 2.1 E4 (a heuristic; an ML predictor alone), a call that does not apply to a fungus E5.
MEMBER_LEVEL = "E3"
PTS_LEVEL = "E4"
DEEPLOC_LEVEL = "E4"
#: TargetP 2.0's ``signal_peptide`` rows: an ML predictor alone (E4, as DeepLoc 2.1's), below the E3 of the InterProScan members' rows.
TARGETP_LEVEL = "E4"
NOT_APPLICABLE_LEVEL = "E5"


# --------------------------------------------------------------------------- the InterProScan members


@dataclass(frozen=True)
class MemberSource:
    """One localization member of the InterProScan run that spec §4.1 names as a source: the run's member name (its
    record's ``members``), the library name of its matches in the JSON, the tool its rows name, the name of the image
    whose tag gives its version when the JSON names none (no match in the whole run), and the feature type of each signature
    accession (InterProScan 6.0.3.0's own parsers: ``modules/signalp``, ``modules/deeptmhmm2``, ``modules/phobius``).
    ``accession_prefix`` maps every accession that starts with it (SignalP's ``SignalP-<type>``)."""

    member: str
    library: str
    tool: str
    image: str
    feature_types: Mapping[str, str] = field(default_factory=dict)
    accession_prefix: tuple[str, str] | None = None

    def feature_type(self, accession: str) -> str | None:
        if accession in self.feature_types:
            return self.feature_types[accession]
        if self.accession_prefix and accession.startswith(self.accession_prefix[0]):
            return self.accession_prefix[1]
        return None


SIGNAL_PEPTIDE = "signal_peptide"
TM_TOPOLOGY = "tm_topology"
SUBCELLULAR_LOCATION = "subcellular_location"
PEROXISOMAL_SIGNAL = "peroxisomal_signal"
ER_RETENTION_SIGNAL = "er_retention_signal"
TM_TOPOLOGY_CHECK = "tm_topology_check"

#: Spec §4.1's three sources, in the order of their tool runs. SignalP 6 writes one signature per signal-peptide type
#: (``SignalP-Sec-SPI`` ... : PARSE_SIGNALP). DeepTMHMM2 writes one per segment kind (PARSE_DEEPTMHMM2, ``--simplify-io``):
#: its signal peptide is a ``signal_peptide`` row, every other segment (helices, beta strands, re-entrant and
#: interfacial regions, the inside and outside regions of a membrane protein, and its transit peptide, whose organelle
#: its README does not name) a ``tm_topology`` row. Phobius (PARSE_PHOBIUS) writes its signal peptide and the peptide's
#: N-, H- and C-regions (``signal_peptide``), its helices and its cytoplasmic and non-cytoplasmic domains
#: (``tm_topology``).
MEMBER_SOURCES: tuple[MemberSource, ...] = (
    MemberSource("SignalP-Euk", "SignalP", "SignalP", "interpro/signalp", accession_prefix=("SignalP-", SIGNAL_PEPTIDE)),
    MemberSource(
        "DeepTMHMM2",
        "DeepTMHMM2",
        "DeepTMHMM2",
        "interpro/deeptmhmm2",
        {
            "SIGNAL_PEPTIDE": SIGNAL_PEPTIDE,
            "TRANSIT_PEPTIDE": TM_TOPOLOGY,
            "TM_HELIX": TM_TOPOLOGY,
            "TM_BETA": TM_TOPOLOGY,
            "REENTRANT": TM_TOPOLOGY,
            "INTERFACIAL": TM_TOPOLOGY,
            "INSIDE": TM_TOPOLOGY,
            "OUTSIDE": TM_TOPOLOGY,
        },
    ),
    MemberSource(
        "Phobius",
        "Phobius",
        "Phobius",
        "interpro/phobius",
        {
            "SIGNAL_PEPTIDE": SIGNAL_PEPTIDE,
            "SIGNAL_PEPTIDE_N_REGION": SIGNAL_PEPTIDE,
            "SIGNAL_PEPTIDE_H_REGION": SIGNAL_PEPTIDE,
            "SIGNAL_PEPTIDE_C_REGION": SIGNAL_PEPTIDE,
            "TRANSMEMBRANE": TM_TOPOLOGY,
            "CYTOPLASMIC_DOMAIN": TM_TOPOLOGY,
            "NON_CYTOPLASMIC_DOMAIN": TM_TOPOLOGY,
        },
    ),
)
_SOURCE_BY_LIBRARY = {_application_key(source.library): source for source in MEMBER_SOURCES}
_SOURCE_NAMES = {_application_key(name) for source in MEMBER_SOURCES for name in (source.library, source.member)}


def _is_source(name: str) -> bool:
    """A library name of the JSON (``SignalP``) or a member name of the record (``SignalP-Euk``) of a source member."""
    return _application_key(name) in _SOURCE_NAMES
#: Why a localization member found in the run that spec §4.1 does not name gives no row (TMbed, DeepTMHMM 1.0 and
#: SignalP-Prok, which FunSuite never runs: TMbed since card T329): one sentence with the InterProScan ingest's summary.
NOT_A_SOURCE = NOT_A_LOCALIZATION_SOURCE


# --------------------------------------------------------------------------- the peroxisomal-signal rules

#: PTS1: the C-terminal tripeptide (Gould et al. 1989, J. Cell Biol. 108:1657, read for T275: the consensus they state is
#: Ser/Ala/Cys, Lys/His/Arg, Leu). Card T330, option B (the user's decision of 2026-11-07, board decision 84): the Met at the last position
#: T275 had added has no verified source (Gould et al. did not test it), so it is no longer written.
PTS1_RULE = re.compile(r"[SAC][KRH]L$")
PTS1_RULE_TEXT = "C-terminal tripeptide [SAC][KRH]L"
PTS1_METHOD = heuristic_method("pts1")
#: PTS2: the canonical nonapeptide (R/K)(L/V/I)X5(H/Q)(L/A) (Glover et al. 1994, as Kunze et al. 2011 cite it; the signal Swinkels et al.
#: 1991 found in rat thiolase), wholly within the first 30 residues (spec §9 and §14). The Phe at the last position (Petriv et al. 2004's
#: wider consensus, Kechasov et al. 2020's screen) is no longer written (card T330, option B).
PTS2_RULE = re.compile(r"(?=([RK][LVI].{5}[HQ][LA]))")
PTS2_WINDOW = 30
PTS2_RULE_TEXT = "nonapeptide [RK][LVI].{5}[HQ][LA] wholly within the first 30 residues"
PTS2_METHOD = heuristic_method("pts2")
#: The version of the peroxisomal-signal rows (T330): in the reading key, so a new rule re-reads every cached chunk and runs no tool. "1" wrote
#: PTS1 ``[SAC][KRH][LM]`` and PTS2 ``...[HQ][LAF]`` with a ``classical_consensus`` qualifier; "2" writes the classical consensus alone.
PTS_ROWS_VERSION = "2"
PTS_CONSENSUS_NOTE = {
    "PTS1": "Gould et al. 1989 (J. Cell Biol. 108:1657, PMID 2654139) state the consensus Ser/Ala/Cys, Lys/His/Arg, Leu at the C terminus",
    "PTS2": (
        "the canonical consensus (R/K)(L/V/I)X5(H/Q)(L/A) (Glover et al. 1994, J. Biol. Chem. 269:7558, as Kunze et "
        "al. 2011, J. Biol. Chem. 286:45048, cite it; the rat thiolase signal of Swinkels et al. 1991, EMBO J. 10:3255)"
    ),
}


def peroxisomal_signal_rows(translation: str) -> list[dict[str, Any]]:
    """The ``peroxisomal_signal`` rows of one protein: one for a PTS1 tripeptide at its C terminus and one per PTS2
    nonapeptide wholly within its first 30 residues (positions 1-based inclusive on the protein)."""
    rows: list[dict[str, Any]] = []
    sequence = translation.upper()
    found = PTS1_RULE.search(sequence)
    if found:
        motif = found.group(0)
        rows.append(
            _rule_row(
                "PTS1",
                motif,
                len(sequence) - 2,
                len(sequence),
                PTS1_METHOD,
                {
                    "rule": PTS1_RULE_TEXT,
                    "motif": motif,
                    "consensus": PTS_CONSENSUS_NOTE["PTS1"],
                },
            )
        )
    # The search runs on the first 30 residues only, so a motif found lies wholly within them; the lookahead finds
    # overlapping motifs too.
    for match in PTS2_RULE.finditer(sequence[:PTS2_WINDOW]):
        motif = match.group(1)
        start = match.start() + 1
        rows.append(
            _rule_row(
                "PTS2",
                motif,
                start,
                start + len(motif) - 1,
                PTS2_METHOD,
                {
                    "rule": PTS2_RULE_TEXT,
                    "motif": motif,
                    "window": PTS2_WINDOW,
                    "consensus": PTS_CONSENSUS_NOTE["PTS2"],
                },
            )
        )
    return rows


def _rule_row(kind: str, motif: str, start: int, end: int, method: str, qualifiers: dict[str, Any]) -> dict[str, Any]:
    return {
        "tool": "funsuite",
        "tool_version": FUNSUITE_VERSION,
        "method": method,
        "db_name": None,
        "db_version": None,
        "feature_type": PEROXISOMAL_SIGNAL,
        "feature_id": f"{kind}:{motif}",
        "feature_label": f"peroxisomal targeting signal type {kind[-1]} ({motif})",
        "q_start": start,
        "q_end": end,
        "score": None,
        "score_kind": None,
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(PEROXISOMAL_SIGNAL),
        "level_hint": PTS_LEVEL,
        "qualifiers": _jsonable(qualifiers),
    }


# --------------------------------------------------------------------------- the ER-retention rule (T481)

#: The classical ER-retention tetrapeptide, at the C terminus: HDEL (yeast and other fungi, Pelham, Hardwick and Lewis 1988, EMBO J.
#: 7:1757) and KDEL (Munro and Pelham 1987, Cell 48:899); RDEL is the arginine variant the card's rule includes. Level E4.
ER_RETENTION_RULE = re.compile(r"[HKR]DEL$")
ER_RETENTION_RULE_TEXT = "C-terminal tetrapeptide [HKR]DEL"
#: PROSITE PS00014 (ER_TARGET, "Endoplasmic reticulum targeting sequence"): ``[KRHQSA]-[DENQ]-E-L>``, a broader pattern than the
#: classical one. A protein it matches without the classical rule gets a row at E5 and ``ps00014_broad`` only; it decides nothing.
PS00014_BROAD = re.compile(r"[KRHQSA][DENQ]EL$")
PS00014_BROAD_TEXT = "PROSITE PS00014 [KRHQSA]-[DENQ]-E-L>"
ER_RETENTION_METHOD = heuristic_method("er-retention")
ER_RETENTION_NOTE = (
    "Munro and Pelham 1987 (Cell 48:899, PMID 3545499: KDEL keeps luminal proteins in the ER) and Pelham, Hardwick and Lewis 1988 "
    "(EMBO J. 7:1757, PMID 3049072: HDEL in yeast); PS00014 is PROSITE's broader [KRHQSA]-[DENQ]-E-L> pattern (spec §14.9)"
)


def er_retention_rows(translation: str) -> list[dict[str, Any]]:
    """The ``er_retention_signal`` row of one protein, if it has one: its last four residues match PROSITE PS00014's broad
    pattern. ``classical_basis`` says whether they are also the classical ``[HKR]DEL`` (E4, the only one the secretion class
    reads); a broad-only match is E5 and a reporting flag (``ps00014_broad`` true on every row). A terminal ``*`` is dropped."""
    sequence = translation.upper().rstrip("*")
    broad = PS00014_BROAD.search(sequence)
    if not broad:
        return []
    motif = broad.group(0)
    classical = bool(ER_RETENTION_RULE.search(sequence))
    return [
        {
            "tool": "funsuite",
            "tool_version": FUNSUITE_VERSION,
            "method": ER_RETENTION_METHOD,
            "db_name": None,
            "db_version": None,
            "feature_type": ER_RETENTION_SIGNAL,
            "feature_id": f"ER_retention:{motif}",
            "feature_label": f"ER retention signal ({motif})" if classical else f"PS00014 broad pattern only ({motif})",
            "q_start": len(sequence) - 3,
            "q_end": len(sequence),
            "score": None,
            "score_kind": None,
            "evalue": None,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": _evidence_class(ER_RETENTION_SIGNAL),
            "level_hint": PTS_LEVEL if classical else NOT_APPLICABLE_LEVEL,
            "qualifiers": _jsonable(
                {
                    "rule": ER_RETENTION_RULE_TEXT,
                    "motif": motif,
                    "classical_basis": classical,
                    "ps00014_broad": True,
                    "ps00014_pattern": PS00014_BROAD_TEXT,
                    "consensus": ER_RETENTION_NOTE,
                }
            ),
        }
    ]


# --------------------------------------------------------------------------- a topology DeepTMHMM2 did not give (T481)

TOPOLOGY_CHECK_FEATURE_ID = "funsuite:DEEPTMHMM2_NO_FULL_LENGTH_TOPOLOGY"
TOPOLOGY_CHECK_METHOD = heuristic_method("deeptmhmm2-full-length-check")


def topology_check_row(problem: str | None, length: int | None, md5: str | None) -> dict[str, Any]:
    """The ``tm_topology_check`` row of a protein DeepTMHMM2 gave no full-length topology (T482's check, spec §14.9): E5, the
    problem the check found in the qualifiers. It is not a prediction of the protein."""
    return {
        "tool": "funsuite",
        "tool_version": FUNSUITE_VERSION,
        "method": TOPOLOGY_CHECK_METHOD,
        "db_name": None,
        "db_version": None,
        "feature_type": TM_TOPOLOGY_CHECK,
        "feature_id": TOPOLOGY_CHECK_FEATURE_ID,
        "feature_label": "no full-length DeepTMHMM2 topology",
        "q_start": None,
        "q_end": None,
        "score": None,
        "score_kind": None,
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(TM_TOPOLOGY_CHECK),
        "level_hint": NOT_APPLICABLE_LEVEL,
        "qualifiers": _jsonable(
            {
                "member": "DeepTMHMM2",
                "source": INTERPROSCAN_SOURCE,
                "problem": problem,
                "sequence_length": length,
                "sequence_md5": md5,
                "meaning": (
                    "DeepTMHMM2 writes a record only for the proteins it calls membrane proteins; this protein's prediction is not "
                    "a full-length topology (the full-length check), so its transmembrane segments are not assessed"
                ),
            }
        ),
    }


def topology_failures(record: Mapping[str, Any]) -> tuple[dict[str, dict[str, Any]], int]:
    """The proteins the run's full-length check names (the sequence md5 with its length and problem) and how many the check
    counted in all. The run of the scope names every one: ``results.deeptmhmm2.not_full_length`` holds the first 200 and
    ``not_full_length_rest`` the others (T501, from the kept predictions of each chunk). A record made before that card has
    the first 200 only, so a larger count is told to the reader by :func:`topology_notes`."""
    check = (record.get("results") or {}).get("deeptmhmm2")
    if not isinstance(check, Mapping):
        return {}, 0
    named = {
        str(item["md5"]).upper(): {"problem": item.get("problem"), "length": item.get("length")}
        for item in [*(check.get("not_full_length") or []), *(check.get("not_full_length_rest") or [])]
        if isinstance(item, Mapping) and item.get("md5")
    }
    return named, int(check.get("not_full_length_total") or 0)


# --------------------------------------------------------------------------- DeepLoc 2.1

#: What DeepLoc 2.1 can call that does not exist in a fungal cell: the plastid and the chloroplast and thylakoid transit
#: peptides (spec §9, §14). Kept as upstream wrote them, marked, and hinted E5.
NOT_FUNGAL_LOCALIZATIONS = frozenset({"Plastid"})
NOT_FUNGAL_SIGNALS = frozenset({"Chloroplast transit peptide", "Thylakoid luminal transit peptide"})
NOT_APPLICABLE_NOTE = "not applicable on fungi: fungal cells have no plastid (spec §14); recorded as DeepLoc 2.1 called it"
DEEPLOC_TOOL = "DeepLoc"


def _label_id(label: str) -> str:
    """A DeepLoc label as an identifier: its words joined by ``_`` (``Cell membrane`` -> ``Cell_membrane``)."""
    return "_".join(label.split())


def deeploc_rows(record: Mapping[str, Any], version: str) -> list[dict[str, Any]]:
    """The ``subcellular_location`` rows of one protein from DeepLoc 2.1's answer (:func:`deeploc2.parse_results`): one
    per localization and one per membrane type upstream called (upstream's own thresholds, and its fallback to the
    label with the largest margin when none passes), each with its probability; every probability, the sorting signals
    upstream called and how much of the protein the Fast model read in the qualifiers."""
    length = int(record["sequence_length"])
    signals = list(record.get("signals") or [])
    common: dict[str, Any] = {
        "model": DEEPLOC2_MODEL,
        "embedding": DEEPLOC2_ESM_MODEL,
        "localizations_called": list(record.get("localizations") or []),
        "membrane_types_called": list(record.get("membrane_types") or []),
        "signals": signals,
        "localization_probabilities": dict(record["localization_probabilities"]),
        "membrane_type_probabilities": dict(record["membrane_type_probabilities"]),
        "sequence_length": length,
        "residues_read": min(length, FAST_MAX_RESIDUES),
    }
    if length > FAST_MAX_RESIDUES:
        common["clipped"] = f"the Fast model read the first and last {FAST_MAX_RESIDUES // 2} residues (upstream's clip_middle)"
    not_fungal = [signal for signal in signals if signal in NOT_FUNGAL_SIGNALS]
    if not_fungal:
        common["signals_not_applicable_on_fungi"] = not_fungal
    rows = []
    for call, labels, probabilities, prefix in (
        ("localization", record.get("localizations") or [], record["localization_probabilities"], "DeepLoc:"),
        ("membrane_type", record.get("membrane_types") or [], record["membrane_type_probabilities"], "DeepLoc:membrane_type:"),
    ):
        for label in labels:
            not_applicable = call == "localization" and label in NOT_FUNGAL_LOCALIZATIONS
            qualifiers = {**common, "call": call}
            if not_applicable:
                qualifiers["fungal_applicability"] = NOT_APPLICABLE_NOTE
            probability = probabilities.get(label)
            rows.append(
                {
                    "tool": DEEPLOC_TOOL,
                    "tool_version": version,
                    "method": upstream_method("deeploc", version),
                    "db_name": None,
                    "db_version": None,
                    "feature_type": SUBCELLULAR_LOCATION,
                    "feature_id": f"{prefix}{_label_id(label)}",
                    "feature_label": label if call == "localization" else f"membrane type: {label}",
                    "q_start": None,
                    "q_end": None,
                    "score": probability,
                    "score_kind": "probability" if probability is not None else None,
                    "evalue": None,
                    "identity": None,
                    "q_coverage": None,
                    "t_coverage": None,
                    "evidence_class": _evidence_class(SUBCELLULAR_LOCATION),
                    "level_hint": NOT_APPLICABLE_LEVEL if not_applicable else DEEPLOC_LEVEL,
                    "qualifiers": _jsonable(qualifiers),
                }
            )
    return rows


@dataclass
class DeepLocSetup:
    """DeepLoc 2.1 in this sample: used (``installed``: the user chose it at ``funsuite setup`` and the copy is ready) or not ("not chosen
    at setup", T668, which replaces decision 39's "not installed"), and when used its copy, version and the answer of every driver
    process this run started."""

    installed: bool
    note: str | None = None
    root: Path | None = None
    version: str | None = None
    manifest_sha256: str | None = None
    python: str | None = None


def deeploc_setup() -> DeepLocSetup:
    """Whether DeepLoc 2.1 runs in this sample: a tool the user did not choose at setup gives a setup that says why; one the user
    chose (or a pre-T668 installation holds a copy of) that is not ready is a ``RuntimeError`` naming what is wrong (the pre-flight
    stops before this)."""
    if not is_requested(DEEPLOC2.tool):
        return DeepLocSetup(installed=False, note=not_chosen_note(DEEPLOC2.tool))
    health = check_deeploc2_health()
    if not health.get("ready"):
        raise RuntimeError(
            "DeepLoc 2.1 was chosen at setup but is not ready: " + "; ".join(health.get("errors") or ["no detail"])
            + ". Run 'funsuite setup --tools deeploc2' (nothing is installed at run time)."
        )
    root = deeploc2_root()
    return DeepLocSetup(
        installed=True,
        root=root,
        version=package_version(DEEPLOC2.tool, root) or DEEPLOC2_VERSION,
        manifest_sha256=manifest_sha256(DEEPLOC2.tool, root),
    )


# --------------------------------------------------------------------------- TargetP 2.0 (T681)

#: The ``feature_id`` of the row a ``SP`` call makes, and the file the chunk keeps TargetP's summary in.
TARGETP_SP_FEATURE_ID = f"{TARGETP_TOOL}:{TARGETP_SP_CALL}"
TARGETP_SUMMARY_FILE = f"targetp{TARGETP_SUMMARY_SUFFIX}"


def targetp_rows(call: TargetPCall, version: str) -> list[dict[str, Any]]:
    """The ``signal_peptide`` row of one protein from TargetP 2.0's answer: one row when TargetP called ``SP``, none when it called ``mTP`` or
    ``noTP`` (a mitochondrial presequence is not a signal peptide, and "no presequence" is not a prediction of one). The row spans residues 1
    to the residue before the cleavage site (``CS pos: 23-24`` is a presequence of 23 residues); a call with no cleavage site (TargetP says the
    sequence is probably a protein fragment) has no span. ``score`` is the probability of ``SP``; the probability of each class, the cleavage site
    as TargetP wrote it and the label the summary used are in the qualifiers."""
    if call.prediction != TARGETP_SP_CALL:
        return []
    cleavage = call.cleavage
    qualifiers: dict[str, Any] = {
        "source": "targetp",
        "organism_group": TARGETP_ORGANISM,
        "output_format": TARGETP_FORMAT,
        "prediction": call.prediction,
        "label_in_summary": call.label,
        "probabilities": dict(call.probabilities),
        "cleavage_site": (
            {"presequence_ends": cleavage.left, "mature_starts": cleavage.right, "residues": cleavage.motif, "probability": cleavage.probability}
            if cleavage is not None
            else None
        ),
        "cleavage_position_text": call.cleavage_text or None,
        "protein_fragment": call.fragment,
        "rows_version": TARGETP_ROWS_VERSION,
    }
    return [
        {
            "tool": TARGETP_TOOL,
            "tool_version": version,
            "method": upstream_method("targetp", version),
            "db_name": None,
            "db_version": None,
            "feature_type": SIGNAL_PEPTIDE,
            "feature_id": TARGETP_SP_FEATURE_ID,
            "feature_label": "signal peptide (TargetP 2.0)",
            "q_start": 1 if cleavage is not None else None,
            "q_end": cleavage.left if cleavage is not None else None,
            "score": call.probabilities[TARGETP_SP_CALL],
            "score_kind": "probability",
            "evalue": None,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": _evidence_class(SIGNAL_PEPTIDE),
            "level_hint": TARGETP_LEVEL,
            "qualifiers": _jsonable(qualifiers),
        }
    ]


@dataclass
class TargetPSetup:
    """TargetP 2.0 in this sample: used (``installed``: the user chose it at ``funsuite setup`` and the copy is ready) or not ("not chosen at
    setup", T668), and when used its copy, program, version (the one the installed directory's name states) and what ``-version`` printed."""

    installed: bool
    note: str | None = None
    root: Path | None = None
    program: Path | None = None
    version: str | None = None
    manifest_sha256: str | None = None
    version_output: dict[str, Any] | None = None
    #: How TargetP starts on this host (T706): ``None`` is the native route (a setup made by hand, as the tests do).
    route: TargetPRoute | None = None


def targetp_setup(limit: Any = None) -> TargetPSetup:
    """Whether TargetP 2.0 runs in this sample: a tool the user did not choose at setup gives a setup that says why; one the user chose that is
    not ready (the copy, or the program does not load on its route: T706) is a ``RuntimeError`` naming what is wrong (the pre-flight stops before this).
    The ``-version`` text the load check read is recorded as ``version_output``, with the route it ran on; ``limit`` is unused (the load check has its own
    probe limit) and kept for the callers that pass the step's."""
    if not is_requested(TARGETP.tool):
        return TargetPSetup(installed=False, note=not_chosen_note(TARGETP.tool))
    health = check_targetp_health()
    if not health.get("ready"):
        raise RuntimeError(
            "TargetP 2.0 was chosen at setup but is not ready: " + "; ".join(health.get("errors") or ["no detail"])
            + ". Run 'funsuite setup --tools targetp' (nothing is installed at run time)."
        )
    root = targetp_root()
    program = targetp_program(root)
    check = health.get("load_check") or {}
    return TargetPSetup(
        installed=True,
        root=root,
        program=program,
        version=package_version(TARGETP.tool, root) or TARGETP_VERSION,
        manifest_sha256=manifest_sha256(TARGETP.tool, root),
        version_output={key: check.get(key) for key in ("text", "returncode", "problem")},
        route=TargetPRoute.from_record(check.get("route")),
    )


# --------------------------------------------------------------------------- reading the InterProScan run


def _evidence_class(feature_type: str) -> str:
    """The evidence class the vocabulary gives ``feature_type`` from this annotator (spec §4.1)."""
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


@dataclass
class _RunReading:
    """What one pass over the run's JSON gave: the rows of the scope's proteins, the release of every localization
    library met anywhere in the run, what each localization library matched on the scope, and the accessions of a
    source this module does not map."""

    rows_by_key: dict[str, list[dict[str, Any]]]
    version: str
    releases: dict[str, str]
    locations_on_scope: dict[str, int]
    proteins_on_scope: dict[str, set[str]]
    unknown_accessions: dict[str, set[str]]
    keys_found: set[str]
    json_bytes: int
    results: int
    md5_by_key: dict[str, str] = field(default_factory=dict)


def _member_rows(
    source: MemberSource, match: Mapping[str, Any], release: str, version: str, unknown: dict[str, set[str]]
) -> list[dict[str, Any]]:
    """The rows of one match of a source member: one per location, keyed by its signature's feature type."""
    signature = match.get("signature") or {}
    accession = _clean(signature.get("accession"))
    feature_type = source.feature_type(accession)
    if feature_type is None:
        unknown.setdefault(source.member, set()).add(accession or "?")
        return []
    rows = []
    for location in match.get("locations") or []:
        start, end = _int(location.get("start")), _int(location.get("end"))
        if start is None or end is None or start < 1 or end < start:
            continue
        score = _float(location.get("score"))
        qualifiers: dict[str, Any] = {
            "source": INTERPROSCAN_SOURCE,
            "interproscan_version": version,
            "member": source.member,
            "library": source.library,
            "signature_name": signature.get("name"),
            "signature_description": signature.get("description"),
            "model": match.get("model-ac"),
        }
        if score is not None and source.library != "SignalP":
            qualifiers["score"] = score  # a score this module does not name: kept, never given a kind
            score = None
        fragments = location.get("location-fragments") or []
        if len(fragments) > 1:
            qualifiers["fragments"] = [
                {"start": f.get("start"), "end": f.get("end"), "dc_status": f.get("dc-status")} for f in fragments
            ]
        rows.append(
            {
                "tool": source.tool,
                "tool_version": release,
                "method": upstream_method(source.tool.lower(), release),
                "db_name": None,
                "db_version": None,
                "feature_type": feature_type,
                "feature_id": f"{source.tool}:{accession}",
                "feature_label": _clean(signature.get("name") or signature.get("description")) or None,
                "q_start": start,
                "q_end": end,
                # SignalP 6 writes the probability of the signal peptide it predicts (its GFF3 score column, which
                # InterProScan's PARSE_SIGNALP keeps as the location's score).
                "score": score,
                "score_kind": "probability" if score is not None else None,
                "evalue": None,
                "identity": None,
                "q_coverage": None,
                "t_coverage": None,
                "evidence_class": _evidence_class(feature_type),
                "level_hint": MEMBER_LEVEL,
                "qualifiers": _jsonable({k: v for k, v in qualifiers.items() if v is not None}),
            }
        )
    return rows


def read_run(run_dir: Path, record: Mapping[str, Any], scope: Mapping[str, ProteinInput]) -> _RunReading:
    """Stream the run's JSON once: every identifier's sequence key, the release of every localization library, and
    the localization rows of the scope's proteins."""
    json_file = run_dir / RUN_JSON
    stream = RunJsonStream(json_file)
    recorded_version = str((record.get("tool_version") or {}).get("interproscan") or "")
    pending: dict[str, list[tuple[MemberSource, Mapping[str, Any], str]]] = {}
    releases: dict[str, str] = {}
    locations: dict[str, int] = {}
    proteins: dict[str, set[str]] = {}
    found: set[str] = set()
    md5s: dict[str, str] = {}
    try:
        for result in stream:
            try:
                key = sequence_key(str(result.get("sequence") or ""))
            except NoUsableTranslation:
                continue
            in_scope = key in scope
            if in_scope:
                found.add(key)
                md5s[key] = str(result.get("md5") or sequence_md5(str(result.get("sequence") or ""))).upper()
            for match in result.get("matches") or []:
                signature = match.get("signature") or {}
                release = signature.get("signatureLibraryRelease") or {}
                library = str(release.get("library") or match.get("source") or "")
                use = member_use(library)
                if use is None or use.kind != "localization":
                    continue
                if release.get("version"):
                    releases.setdefault(library, str(release["version"]))
                if not in_scope:
                    continue
                locations[library] = locations.get(library, 0) + len(match.get("locations") or [])
                proteins.setdefault(library, set()).add(key)
                source = _SOURCE_BY_LIBRARY.get(_application_key(library))
                if source is not None:
                    pending.setdefault(key, []).append((source, match, library))
    except (OSError, RunJsonError) as exc:
        raise InterProScanRunUnusable(f"The run's JSON {json_file} cannot be read: {exc}") from exc
    version = stream.header.get("interproscan-version") or recorded_version
    if recorded_version and version != recorded_version:
        raise InterProScanRunUnusable(
            f"{json_file} was written by InterProScan {version or '?'}, but the run's record says {recorded_version}: the "
            "JSON is not this run's."
        )
    unknown: dict[str, set[str]] = {}
    rows_by_key: dict[str, list[dict[str, Any]]] = {}
    for key, matches in pending.items():
        rows: dict[tuple[str, int, int], dict[str, Any]] = {}
        for source, match, library in matches:
            release = releases.get(library) or _image_version(record, source) or "unknown"
            for row in _member_rows(source, match, release, version, unknown):
                rows.setdefault((row["feature_id"], row["q_start"], row["q_end"]), row)
        rows_by_key[key] = [rows[k] for k in sorted(rows, key=lambda k: (k[1], k[2], k[0]))]
    return _RunReading(
        rows_by_key=rows_by_key,
        version=version,
        releases=releases,
        locations_on_scope=locations,
        proteins_on_scope=proteins,
        unknown_accessions=unknown,
        keys_found=found,
        json_bytes=stream.bytes,
        results=stream.results,
        md5_by_key=md5s,
    )


def run_rows_digest(rows: Sequence[Mapping[str, Any]]) -> str:
    """The sha256 of a protein's rows from the InterProScan run (:func:`read_run`): what those rows read of the run,
    the protein's own matches, release and InterProScan version, folded through this module's reading. The runner serves
    the protein's cached rows only while it is the same (T345), so they follow the run, and a change of the scope (which
    rewrites the run of the scope, never a kept protein's own result) annotates only the proteins it adds."""
    text = json.dumps(list(rows), sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _image_version(record: Mapping[str, Any], source: MemberSource) -> str | None:
    """The version in the tag of the member's image the run's record pinned (``interpro/signalp:6.0i`` -> ``6.0i``)."""
    for image in (record.get("tool_version") or {}).get("images") or {}:
        name, _, tag = str(image).partition(":")
        if name == source.image and tag:
            return tag.split("-", 1)[0]  # interpro/deeptmhmm2:0.1.0-ffccb76: the release before the build
    return None


def _image_reference(record: Mapping[str, Any], source: MemberSource) -> str | None:
    """The member's image as the run's record pinned it (``interpro/deeptmhmm2:0.1.0-ffccb76``), or ``None``."""
    for image in (record.get("tool_version") or {}).get("images") or {}:
        if str(image).partition(":")[0] == source.image:
            return str(image)
    return None


def container_facts(record: Mapping[str, Any]) -> dict[str, Any]:
    """What the InterProScan run's record says of the container engine the members ran in (card T482, comparison row
    C03): the engine, its architecture and memory, the executor's memory and whether it was raised above the engine's, the
    memory the pre-flight required of the engine, and whether the member images ran emulated. ``recorded`` is false for a run
    made before the card, whose values are then all ``None``: not recorded, which is neither emulated nor native."""
    scheduling = record.get("scheduling") or {}
    return {
        "recorded": "emulated" in scheduling,
        # card T656: "native" for a run without containers (then there is no engine), "container" otherwise, None for a record without the key
        "execution": (record.get("tool_version") or {}).get("execution"),
        "engine": (record.get("tool_version") or {}).get("container_engine"),
        "engine_architecture": scheduling.get("engine_architecture"),
        "engine_memory_bytes": scheduling.get("engine_memory_bytes"),
        "executor_memory_mb": scheduling.get("executor_memory_mb"),
        "executor_memory_floored": scheduling.get("executor_memory_floored"),
        "engine_memory_required_mb": scheduling.get("engine_memory_required_mb"),
        "emulated": scheduling.get("emulated"),
        "emulated_images": list(scheduling.get("emulated_images") or []),
    }


def signalp_mode(record: Mapping[str, Any]) -> str | None:
    """The SignalP 6 model mode the run used (``tool_version.licensed`` of its record, written by the run), or ``None``
    when SignalP-Euk did not run."""
    entry = ((record.get("tool_version") or {}).get("licensed") or {}).get("SignalP-Euk")
    return str(entry.get("mode")) if isinstance(entry, Mapping) and entry.get("mode") else None


def member_command(source: MemberSource, record: Mapping[str, Any]) -> tuple[str, ...]:
    """The command InterProScan 6.0.3.0's own module runs in the member's container, as ``modules/signalp/main.nf`` and
    ``modules/deeptmhmm2/main.nf`` write it (``<chunk>`` stands for the batch FASTA of each task): what the tool run of the
    member records (card T482), with the SignalP mode and the thread count of the run that was read. Phobius: ``()``."""
    if source.member == "SignalP-Euk":
        mode = signalp_mode(record) or "unknown"
        return (
            "python", "-m", "signalp.predict", "--fastafile", "<chunk>", "--output_dir", "outdir", "--format", "none",
            "--organism", "eukarya", "--mode", mode, "--torch_num_threads", "1", "--write_procs", "1",
            "--model_dir", "<signalp6>/signalp-6-package/models",
        )  # fmt: skip
    if source.member == "DeepTMHMM2":
        threads = str((record.get("parameters") or {}).get("cpus") or "<cpus>")
        return ("dtm2", "--model-dir", "/opt/deeptmhmm2", "--device", "cpu", "--threads", threads, "--simplify-io", "<chunk>", "outdir")
    return ()


#: How many proteins and genes the summary and the note name when DeepTMHMM2 gave no full-length topology (the counts are complete).
_TOPOLOGY_NAMED = 20


def _topology_summary(check: Mapping[str, Any] | None) -> dict[str, Any]:
    """The full-length check of DeepTMHMM2's topologies (the run record's ``results.deeptmhmm2``, assembled by
    ``interproscan_ingest.assemble_run``) as the summary states it: the status and counts, the longest protein and the
    first proteins and genes that fail. ``status`` ``not_recorded`` for a run made before card T482."""
    if check is None:
        return {"status": "not_recorded", "why": "the run's record has no results.deeptmhmm2: it was made before that check was recorded"}
    failing = [item for item in check.get("not_full_length") or [] if isinstance(item, Mapping)]
    return {
        "status": check.get("status"),
        "checked_sequences": check.get("checked_sequences"),
        "unchecked_sequences": check.get("unchecked_sequences"),
        "full_length": check.get("full_length"),
        "not_full_length_total": check.get("not_full_length_total"),
        "longest": check.get("longest"),
        "not_full_length": [
            {"length": item.get("length"), "genes": list(item.get("genes") or []), "problem": item.get("problem")}
            for item in failing[:_TOPOLOGY_NAMED]
        ],
        "chunks": check.get("chunks"),
    }


def topology_notes(check: Mapping[str, Any] | None) -> list[str]:
    """The notes of a run whose DeepTMHMM2 topologies are not all full-length (the report's ``bgc_annotate_warnings``):
    never silent, because DeepTMHMM2 gives a protein it calls no membrane protein no record, so a protein without a topology
    would read, downstream, as one with no transmembrane segment. Each such protein has a ``tm_topology_check`` row (T481),
    which reconciliation reads as "not assessed" (card T501): its ``tm_count`` is ``null`` (Phobius's count where Phobius
    ran), it carries the flag ``tm_topology_not_assessed``, and the secretion class does not count it as having no
    transmembrane helix after the signal peptide."""
    if check is None:
        return []
    notes = []
    failing = [item for item in check.get("not_full_length") or [] if isinstance(item, Mapping)]
    if check.get("status") == "not_full_length":
        genes = sorted({gene for item in failing for gene in item.get("genes") or []})
        notes.append(
            f"DeepTMHMM2 gave no full-length topology for {check.get('not_full_length_total')} protein(s) of the scope "
            f"(longest {max((int(item.get('length') or 0) for item in failing), default=0)} residues; genes "
            f"{', '.join(genes[:_TOPOLOGY_NAMED])}{', ...' if len(genes) > _TOPOLOGY_NAMED else ''}): their transmembrane "
            "segments are unknown; each has a tm_topology_check row, so reconciliation leaves its transmembrane count "
            "not assessed (null, or Phobius's where Phobius ran), flags the gene tm_topology_not_assessed and does not "
            "count it as having no transmembrane helix after the signal peptide"
        )
        named = len(failing) + len(check.get("not_full_length_rest") or [])
        if int(check.get("not_full_length_total") or 0) > named:
            notes.append(
                f"the run's record names {named} of the {check.get('not_full_length_total')} proteins DeepTMHMM2 gave no "
                "full-length topology (a record made before every failing protein was listed names at most 200); the others have no "
                "tm_topology_check row and their transmembrane count is not marked as not assessed"
            )
    for state in check.get("chunks") or []:
        if isinstance(state, Mapping) and state.get("state") == "could_not_check":
            notes.append(
                f"DeepTMHMM2's full-length topology check could not be made for the InterProScan chunk {state.get('chunk')}: "
                f"{state.get('reason')}"
            )
    return notes


# --------------------------------------------------------------------------- the annotator


@register_annotator
class Localization(Annotator):
    """``localization`` (T275, spec §8 and §14): signal peptides and topology from the InterProScan run, FunSuite's
    peroxisomal-signal rules and, when the user's licensed copy is installed, DeepLoc 2.1. :meth:`describe` streams the
    run's JSON once and reads DeepLoc's installation; :meth:`annotate` adds the rule rows and runs DeepLoc on its chunk;
    :meth:`finish` counts what the rows say."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = ()  # reads interproscan_ingest's run; DeepLoc 2.1 and TargetP 2.0 are verified only when the user chose them (optional_licensed_tools)
    optional_licensed_tools = (DEEPLOC2.tool, TARGETP.tool)
    reads_runs = (INTERPROSCAN_RUN,)
    # One DeepLoc driver process per chunk (ESM-1b loads once per process): a chunk is also what a failed run keeps
    # (the chunks that succeeded are cached). Chunks run one after the other, each with every CPU of the run.
    chunk_size = 500
    cpus_per_chunk = None
    #: The driver class (a test replaces it).
    driver_class = DeepLoc2Driver

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rows: dict[str, list[dict[str, Any]]] = {}
        self._deeploc = DeepLocSetup(installed=False)
        self._targetp = TargetPSetup(installed=False)
        self._targetp_seconds = 0.0
        self._targetp_proteins = 0
        self._targetp_runs = 0
        self._reading: _RunReading | None = None
        self._record: Mapping[str, Any] = {}
        self._run_dir: Path | None = None
        self._deeploc_seconds = 0.0
        self._deeploc_proteins = 0
        self._deeploc_runs = 0
        self._deeploc_answers: list[dict[str, Any]] = []
        self._rule_seconds = 0.0

    # ------------------------------------------------------------------ describe

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        run_dir, record = readable_run(context.runs.get(INTERPROSCAN_RUN), ANNOTATOR)
        json_file = run_dir / RUN_JSON
        started = time.monotonic()
        reading = read_run(run_dir, record, context.proteins)
        read_seconds = round(time.monotonic() - started, 3)
        missing = sorted(set(context.proteins) - reading.keys_found)
        if missing:
            raise missing_proteins_error(missing, context.proteins, run_dir, context.sample_dir, reading.results)
        deeploc = deeploc_setup()
        targetp = targetp_setup(context.limit)
        run_rows = self._rows_of_the_run(reading, record, context)
        with self._lock:
            self._rows = run_rows
            self._reading = reading
            self._record = record
            self._run_dir = run_dir
            self._deeploc = deeploc
            self._targetp = targetp
            self._targetp_seconds, self._targetp_proteins, self._targetp_runs = 0.0, 0, 0
            self._deeploc_seconds, self._deeploc_proteins, self._deeploc_runs = 0.0, 0, 0
            self._deeploc_answers = []
            self._rule_seconds = 0.0
        members = record.get("members") or {}
        record_file = _record_path(run_dir)
        inputs = (
            *([_tree_path(record_file, context.sample_dir)] if record_file else []),
            _tree_path(json_file, context.sample_dir),
        )
        tool_runs = [
            self._member_run(source, record, reading, inputs, read_seconds) for source in MEMBER_SOURCES
        ]
        tool_runs.append(
            ToolRunDescription(tool="funsuite", tool_version=FUNSUITE_VERSION, version_source="live")
        )
        tool_runs.append(self._deeploc_run(deeploc))
        tool_runs.append(self._targetp_run(targetp))
        context.log(
            f"{ANNOTATOR}: InterProScan {reading.version} run of {reading.results} sequence(s), localization member(s) "
            + ", ".join(
                f"{source.member} {'run' if source.member in (members.get('run') or []) else 'not run'}"
                for source in MEMBER_SOURCES
            )
            + f"; container {self._container_words(record)}"
            + "; PTS1/PTS2 rules; "
            + (
                f"DeepLoc {deeploc.version} (Fast model) on every protein not in the cache"
                if deeploc.installed
                else f"DeepLoc 2.1 {NOT_CHOSEN}"
            )
            + "; "
            + (
                f"TargetP {targetp.version} (non-plant, {(targetp.route or TargetPRoute(ROUTE_NATIVE)).words}) on every protein not in the cache"
                if targetp.installed
                else f"TargetP 2.0 {NOT_CHOSEN}"
            )
        )
        # What the key holds is what every protein's rows depend on and no change of the scope changes: the run's
        # JSON (rewritten for every scope, T316) and the releases met in it (a member's release is met only while a
        # protein of the scope matches it) are not in it. What a protein's rows read of the run is its digest (T345).
        return AnnotatorDescription(
            tool_version=reading.version,
            version_source="live",
            parameters={
                "members": {
                    "run": list(members.get("run") or []),
                    "not_run": sorted(members.get("not_run") or {}),
                    "deep_learning": list(members.get("deep_learning") or []),
                },
                "sources": [source.member for source in MEMBER_SOURCES],
                "deeploc": self._deeploc_parameters(deeploc),
                # T681: a key only when the user chose TargetP, so a tree annotated without it keeps its cache key (DeepLoc is not run again)
                **({"targetp": self._targetp_parameters(targetp)} if targetp.installed else {}),
                "localization_version": LOCALIZATION_VERSION,
                "funsuite_version": FUNSUITE_VERSION,
            },
            # T330: the peroxisomal-signal rules are the reading, so a new rule re-reads the cached chunks (`reread`) and runs no DeepLoc or TargetP
            reading_parameters={"pts_rules": {"PTS1": PTS1_RULE_TEXT, "PTS2": PTS2_RULE_TEXT}, "pts_rows_version": PTS_ROWS_VERSION},
            command=(),
            inputs=inputs,
            tool_runs=tuple(tool_runs),
            protein_digests={key: run_rows_digest(run_rows.get(key, [])) for key in context.proteins},
        )

    @staticmethod
    def _rows_of_the_run(
        reading: _RunReading, record: Mapping[str, Any], context: AnnotatorContext
    ) -> dict[str, list[dict[str, Any]]]:
        """The rows a protein gets from the InterProScan run and its own sequence, whatever DeepLoc says (T481): the run's
        localization rows, then the ER-retention row of a protein whose last four residues match PS00014, then the
        ``tm_topology_check`` row of a protein T482's full-length check names. They are one set: the protein's digest
        (:func:`run_rows_digest`) holds all of them, so a rule that changes a protein's rows annotates that protein again and
        no other (DeepLoc is not run for the rest)."""
        failures, _ = topology_failures(record)
        rows: dict[str, list[dict[str, Any]]] = {}
        for key, protein in context.proteins.items():
            made = list(reading.rows_by_key.get(key, []))
            made.extend(er_retention_rows(protein.translation))
            md5 = reading.md5_by_key.get(key)
            failure = failures.get(md5) if md5 else None
            if failure is not None:
                made.append(topology_check_row(failure.get("problem"), failure.get("length"), md5))
            if made:
                rows[key] = made
        return rows

    @staticmethod
    def _container_words(record: Mapping[str, Any]) -> str:
        """The run's container engine in one phrase for the log: ``docker, 7934 MiB, arm64, images emulated``."""
        facts = container_facts(record)
        if not facts["recorded"]:
            return "engine not recorded (the run predates the engine record)"
        if facts["execution"] == "native":
            return ", ".join(["native, no containers", str(facts["engine_architecture"] or "architecture not reported"), "nothing emulated"])
        memory = facts["engine_memory_bytes"]
        emulated = {True: "images emulated", False: "images native", None: "image platform not determined"}[facts["emulated"]]
        return ", ".join(
            [
                str(facts["engine"]),
                f"{memory // 1024**2} MiB" if isinstance(memory, int) else "memory not reported",
                str(facts["engine_architecture"] or "architecture not reported"),
                emulated,
            ]
        )

    @staticmethod
    def _member_run(
        source: MemberSource, record: Mapping[str, Any], reading: _RunReading, inputs: tuple[str, ...], seconds: float
    ) -> ToolRunDescription:
        """The tool run of one InterProScan member: done when the run had it (version from its matches, else from its
        pinned image), else not requested with the reason the run's record gives."""
        members = record.get("members") or {}
        version = reading.releases.get(source.library)
        source_of_version = "live"
        if version is None:
            version, source_of_version = _image_version(record, source), "pinned"
        if source.member in (members.get("run") or []):
            return ToolRunDescription(
                tool=source.tool,
                tool_version=version or "unknown",
                version_source=source_of_version if version else "pinned",
                command=member_command(source, record),
                inputs=inputs,
                wall_time_s=seconds,
            )
        why = (members.get("not_run") or {}).get(source.member) or (
            f"the InterProScan run's record names no {source.member} among its members"
        )
        return ToolRunDescription(
            tool=source.tool,
            tool_version=version,
            version_source=source_of_version if version else None,
            inputs=inputs,
            not_run_reason=f"{source.member} was not part of the InterProScan run: {why}",
        )

    @staticmethod
    def _deeploc_run(deeploc: DeepLocSetup) -> ToolRunDescription:
        if not deeploc.installed:
            return ToolRunDescription(tool=DEEPLOC_TOOL, not_run_reason=deeploc.note or NOT_CHOSEN)
        return ToolRunDescription(
            tool=DEEPLOC_TOOL,
            # DeepLoc 2.1 prints no version: the one its installed copy states (README.md), which setup checked.
            tool_version=deeploc.version,
            version_source="pinned",
            command=("<funsuite-deeploc2>/bin/python", "-I", "-B", DEEPLOC2_DRIVER_NAME, "<request.json>", "<response.json>"),
        )

    @staticmethod
    def _deeploc_parameters(deeploc: DeepLocSetup) -> dict[str, Any]:
        if not deeploc.installed:
            return {"status": NOT_CHOSEN}
        return {
            "status": "installed",
            "version": deeploc.version,
            "method": DEEPLOC2_METHOD,
            "model": DEEPLOC2_MODEL,
            "embedding": DEEPLOC2_ESM_MODEL,
            "package_manifest_sha256": deeploc.manifest_sha256,
            "esm1b_files": {name: list(pin) for name, pin in sorted(ESM1B_FILES.items())},
            "environment_pins": dict(sorted(DEEPLOC2_PINS.items())),
        }

    @staticmethod
    def _targetp_run(targetp: TargetPSetup) -> ToolRunDescription:
        if not targetp.installed:
            return ToolRunDescription(tool=TARGETP_TOOL, not_run_reason=targetp.note or NOT_CHOSEN)
        return ToolRunDescription(
            tool=TARGETP_TOOL,
            # the version the installed directory's name states (targetp-2.0); what `targetp -version` printed is in the summary
            tool_version=targetp.version,
            version_source="pinned",
            # the process as it starts on this host's route (T706): the program by its path, or the container engine's command with the image's digest
            command=targetp_command_words(targetp.route or TargetPRoute(ROUTE_NATIVE)),
        )

    @staticmethod
    def _targetp_parameters(targetp: TargetPSetup) -> dict[str, Any]:
        return {
            "status": "installed",
            "version": targetp.version,
            "method": upstream_method("targetp", targetp.version or TARGETP_VERSION),
            "organism_group": TARGETP_ORGANISM,
            "output_format": TARGETP_FORMAT,
            "package_manifest_sha256": targetp.manifest_sha256,
            "rows_version": TARGETP_ROWS_VERSION,
        }

    # ------------------------------------------------------------------ annotate

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            rows = {protein.seq_key: list(self._rows.get(protein.seq_key, [])) for protein in proteins}
            deeploc = self._deeploc
            targetp = self._targetp
        started = time.monotonic()
        for protein in proteins:
            rows[protein.seq_key].extend(peroxisomal_signal_rows(protein.translation))
        with self._lock:
            self._rule_seconds += time.monotonic() - started
        if deeploc.installed and proteins:
            request = DeepLoc2Input(proteins=[(protein.seq_key, protein.translation) for protein in proteins])
            driver = self.driver_class(
                root=deeploc.root,
                threads=context.cpus,
                time_limit=context.limit,
                on_line=lambda line: context.log(f"{ANNOTATOR}: [deeploc2 driver] {line}"),
            )
            started = time.monotonic()
            table = driver.predict(request)
            elapsed = time.monotonic() - started
            # Upstream's own table, unchanged, beside the chunk (spec §2.1: raw/<annotator>/<chunk>/).
            (workdir / DEEPLOC_TABLE_FILE).write_text(table, encoding="utf-8")
            for record in parse_results(table, request):
                rows[record["protein"]].extend(deeploc_rows(record, deeploc.version or DEEPLOC2_VERSION))
            with self._lock:
                self._deeploc_seconds += elapsed
                self._deeploc_proteins += len(proteins)
                self._deeploc_runs += driver.runs
                self._deeploc_answers.append(dict(driver.answer))
        if targetp.installed and proteins:
            started = time.monotonic()
            run = run_targetp(
                [(protein.seq_key, protein.translation) for protein in proteins],
                program=targetp.program,
                limit=context.limit,
                cpus=context.cpus,
                log=lambda line: context.log(f"{ANNOTATOR}: {line}"),
                route=targetp.route,
            )
            elapsed = time.monotonic() - started
            # Upstream's own summary, unchanged, beside the chunk (spec §2.1: raw/<annotator>/<chunk>/); `finish` counts the calls from it.
            (workdir / TARGETP_SUMMARY_FILE).write_text(run.summary, encoding="utf-8")
            # How it ran (T706): the route is not in the cache key, so the chunk keeps its own and `finish` counts the chunks by route, cache included.
            (workdir / TARGETP_RUN_RECORD).write_text(json.dumps({"route": run.route.record()}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            for call in run.calls:
                rows[call.protein].extend(targetp_rows(call, targetp.version or TARGETP_VERSION))
            with self._lock:
                self._targetp_seconds += elapsed
                self._targetp_proteins += len(proteins)
                self._targetp_runs += 1
        return rows

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows :meth:`annotate` makes, made again from what a cached chunk of this tool run kept (T330, the reading key): the rows from the
        run (this run's, as ever), the peroxisomal-signal rules on the protein sequences (so a new rule is read here), DeepLoc's rows from the
        table the chunk kept unchanged (``deeploc2_results.csv``) and TargetP's from its kept summary. No DeepLoc or TargetP process is started and
        InterProScan is not read again: a tree annotated under another reading of the rules costs a read of these files. A chunk whose DeepLoc or
        TargetP file is gone raises (the cache key says that tool ran for it), and the runner keeps the chunk and names the directory."""
        with self._lock:
            rows = {protein.seq_key: list(self._rows.get(protein.seq_key, [])) for protein in proteins}
            deeploc = self._deeploc
            targetp = self._targetp
        wanted = {protein.seq_key for protein in proteins}
        for protein in proteins:
            rows[protein.seq_key].extend(peroxisomal_signal_rows(protein.translation))
        if deeploc.installed and proteins:
            kept = raw_dir / DEEPLOC_TABLE_FILE
            if not kept.is_file():
                raise FileNotFoundError(f"DeepLoc's table {DEEPLOC_TABLE_FILE} is not in the chunk's raw files {raw_dir}")
            lines = list(csv.reader(io.StringIO(kept.read_text(encoding="utf-8"))))
            subset = io.StringIO()
            writer = csv.writer(subset, lineterminator="\n")
            writer.writerows([row for number, row in enumerate(lines) if row and (number == 0 or row[0] in wanted)])
            request = DeepLoc2Input(proteins=[(protein.seq_key, protein.translation) for protein in proteins])
            for record in parse_results(subset.getvalue(), request):
                rows[record["protein"]].extend(deeploc_rows(record, deeploc.version or DEEPLOC2_VERSION))
        if targetp.installed and proteins:
            kept = raw_dir / TARGETP_SUMMARY_FILE
            if not kept.is_file():
                raise FileNotFoundError(f"TargetP's summary {TARGETP_SUMMARY_FILE} is not in the chunk's raw files {raw_dir}")
            text = kept.read_text(encoding="utf-8", errors="replace")
            ids = [line.split("\t", 1)[0].strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
            for call in parse_targetp_summary(text, ids):
                if call.protein in wanted:
                    rows[call.protein].extend(targetp_rows(call, targetp.version or TARGETP_VERSION))
        return rows

    # ------------------------------------------------------------------ finish

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            reading, record, deeploc, targetp = self._reading, self._record, self._deeploc, self._targetp
            seconds, searched, runs, answers, rule_seconds = (
                self._deeploc_seconds,
                self._deeploc_proteins,
                self._deeploc_runs,
                list(self._deeploc_answers),
                self._rule_seconds,
            )
            targetp_seconds, targetp_searched, targetp_runs = self._targetp_seconds, self._targetp_proteins, self._targetp_runs
        assert reading is not None, "finish() before describe()"
        # This run's own time of each tool: DeepLoc's driver processes and the rules (0 when every chunk came from the
        # cache); the InterProScan members' runs carry the time of reading the run (describe).
        own = {DEEPLOC_TOOL: seconds, "funsuite": rule_seconds, TARGETP_TOOL: targetp_seconds}
        tool_runs = tuple(
            replace(entry, wall_time_s=round(own[entry.tool], 3))
            if entry.tool in own and entry.not_run_reason is None
            else entry
            for entry in description.tool_runs
        )
        summary = self._summary(record, reading, deeploc, rows, context, seconds, searched, runs, answers)
        summary["targetp"] = self._targetp_summary(targetp, context, targetp_seconds, targetp_searched, targetp_runs)
        notes = topology_notes((record.get("results") or {}).get("deeptmhmm2"))
        for member, accessions in sorted(reading.unknown_accessions.items()):
            notes.append(
                f"{member} matches with signature(s) {', '.join(sorted(accessions))}, which FunSuite's table of InterProScan "
                "6.0.3.0's localization members does not map, give no row"
            )
        context.log(
            f"{ANNOTATOR}: "
            + ", ".join(f"{name} {entry['gene_rows']}" for name, entry in summary["rows_by_feature_type"].items())
            + f" gene row(s) on {summary['rows']['genes']} gene(s); DeepLoc 2.1 {summary['deeploc']['status']}; "
            f"TargetP 2.0 {summary['targetp']['status']}"
        )
        return replace(description, tool_runs=tool_runs, summary=summary, notes=tuple(notes))

    @staticmethod
    def _targetp_summary(
        targetp: TargetPSetup, context: AnnotatorContext, seconds: float, searched: int, runs: int
    ) -> dict[str, Any]:
        """``metadata.annotator_summaries.localization.targetp`` (T681): not chosen at setup and why, or the version, the proteins run now and
        served from the cache, and the calls TargetP made on the proteins of the scope, counted from the summaries the chunks keep (the cache
        included): ``SP`` (the rows), ``mTP`` and ``noTP`` (no row), and the proteins it says are probably fragments."""
        if not targetp.installed:
            return {"status": NOT_CHOSEN, "why": targetp.note}
        calls: list[TargetPCall] = []
        unreadable: list[str] = []
        scope = set(context.proteins)
        for chunk in context.chunk_dirs:
            kept = chunk / TARGETP_SUMMARY_FILE
            if not kept.is_file():
                continue
            text = kept.read_text(encoding="utf-8", errors="replace")
            ids = [line.split("\t", 1)[0].strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
            try:
                calls.extend(call for call in parse_targetp_summary(text, ids) if call.protein in scope)
            except TargetPError as exc:
                unreadable.append(f"{chunk.name}: {exc}")
        genes = {name: sum(len(context.proteins[call.protein].locus_tags) for call in calls if call.prediction == name) for name in TARGETP_CALLS}
        by_route: dict[str, int] = {}
        for chunk in context.chunk_dirs:
            kept_route = chunk / TARGETP_RUN_RECORD
            if kept_route.is_file():
                try:
                    kind = str(json.loads(kept_route.read_text(encoding="utf-8"))["route"]["kind"])
                except (OSError, ValueError, KeyError, TypeError):
                    kind = "unreadable"
            elif (chunk / TARGETP_SUMMARY_FILE).is_file():
                kind = "not recorded"  # a chunk made before T706 (the native route, the only one there was)
            else:
                continue
            by_route[kind] = by_route.get(kind, 0) + 1
        return {
            "status": "run",
            "route": (targetp.route or TargetPRoute(ROUTE_NATIVE)).record(),
            "chunks_by_route": dict(sorted(by_route.items())),
            "version": targetp.version,
            "method": upstream_method("targetp", targetp.version or TARGETP_VERSION),
            "organism_group": TARGETP_ORGANISM,
            "output_format": TARGETP_FORMAT,
            "package_manifest_sha256": targetp.manifest_sha256,
            "version_output": targetp.version_output,
            "proteins_predicted_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "process_runs": runs,
            "wall_time_s": round(seconds, 3),
            "proteins_answered": len(calls),
            "calls": count_calls(calls),
            "genes_by_call": genes,
            "probable_fragments": sum(1 for call in calls if call.fragment),
            "unreadable_summaries": unreadable,
            "note": (
                "SP calls are signal_peptide rows (TargetP:SP, E4); mTP and noTP calls make no row and are counted here from the summaries "
                "the chunks keep. The secretion class reads the SP rows beside SignalP 6's (reconciliation, docs/bgc_annotate.md §14.12)."
            ),
        }

    @staticmethod
    def _source_environment(source: MemberSource, record: Mapping[str, Any]) -> dict[str, Any]:
        """What the run's record says of how one member ran (card T482): the image it ran in, that image's platform and
        whether it ran emulated (``None``: not recorded), SignalP's model mode, and for DeepTMHMM2 whether every protein
        of the scope has a full-length topology (comparison row C21: it writes a record only for the proteins it calls
        membrane proteins, so a protein it predicted no topology for would otherwise read as having no transmembrane
        segment)."""
        scheduling = record.get("scheduling") or {}
        image = _image_reference(record, source)
        platform = (scheduling.get("image_platforms") or {}).get(image) if image else None
        extra: dict[str, Any] = {
            "image": image,
            "image_platform": platform,
            "emulated": (image in (scheduling.get("emulated_images") or [])) if "emulated" in scheduling and platform else None,
        }
        if source.member == "SignalP-Euk":
            extra["mode"] = signalp_mode(record)
        if source.member == "DeepTMHMM2":
            check = (record.get("results") or {}).get("deeptmhmm2")
            extra["full_length_check"] = _topology_summary(check if isinstance(check, Mapping) else None)
        return extra

    @staticmethod
    def _partial_sequence(read_fraction: Mapping[str, float]) -> dict[str, Any]:
        """How much of each gene's protein DeepLoc's Fast model read (residues read / length, from the rows' qualifiers) and the
        genes under ``localization_partial_min_fraction`` (reconciliation flags those, comparison row C04)."""
        floor = float(TOOL_DEFAULTS["bgc_annotate"]["localization_partial_min_fraction"])
        partial = sorted(tag for tag, fraction in read_fraction.items() if fraction < floor)
        fractions = sorted(read_fraction.values())
        return {
            "partial_sequence_min_fraction": floor,
            "partial_sequence_genes": len(partial),
            "least_fraction_read": round(fractions[0], 3) if fractions else None,
            "median_fraction_read": round(fractions[len(fractions) // 2], 3) if fractions else None,
        }

    @staticmethod
    def _pts_concordance(pts: Mapping[str, Mapping[str, Any]], deeploc_peroxisome: set[str], deeploc_ran: bool) -> dict[str, Any]:
        """Genes with a PTS1 or PTS2 rule row against genes DeepLoc called ``Peroxisome``: the rule alone, DeepLoc alone and both
        (comparison row C08). Without DeepLoc only the rule's genes are known and the other two are ``None``."""
        rule = set(pts["PTS1"]["genes"]) | set(pts["PTS2"]["genes"])
        if not deeploc_ran:
            return {"deeploc": NOT_CHOSEN, "rule_only": len(rule), "deeploc_only": None, "both": None}
        return {
            "deeploc": "run",
            "rule_only": len(rule - deeploc_peroxisome),
            "deeploc_only": len(deeploc_peroxisome - rule),
            "both": len(rule & deeploc_peroxisome),
            "note": "genes by locus tag: a PTS1 or PTS2 rule row against DeepLoc 2.1's Peroxisome localization call",
        }

    def _summary(
        self,
        record: Mapping[str, Any],
        reading: _RunReading,
        deeploc: DeepLocSetup,
        rows: Mapping[str, Sequence[Mapping[str, Any]]],
        context: AnnotatorContext,
        seconds: float,
        searched: int,
        runs: int,
        answers: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """``metadata.annotator_summaries.localization``: per source what the run had and what became rows, the rules'
        hits, DeepLoc 2.1's calls (or why it did not run), and the rows per feature type and tool as the table holds them
        (once per locus tag that carries the protein)."""
        members = record.get("members") or {}
        ran = list(members.get("run") or [])
        not_run = dict(members.get("not_run") or {})
        deep = set(members.get("deep_learning") or [])
        by_type: dict[str, dict[str, Any]] = {}
        by_tool: dict[str, dict[str, Any]] = {}
        genes_by_type: dict[str, set[str]] = {}
        genes_by_tool: dict[str, set[str]] = {}
        pts: dict[str, dict[str, Any]] = {"PTS1": {"genes": set(), "rows": 0}, "PTS2": {"genes": set(), "rows": 0}}
        calls: dict[str, dict[str, set[str]]] = {"localization": {}, "membrane_type": {}, "signal": {}}
        not_fungal: dict[str, set[str]] = {}
        clipped: set[str] = set()
        read_fraction: dict[str, float] = {}
        er: dict[str, set[str]] = {"classical": set(), "broad_only": set()}
        unchecked: set[str] = set()
        for key, protein_rows in rows.items():
            tags = context.proteins[key].locus_tags if key in context.proteins else ()
            signals_seen = False
            for row in protein_rows:
                feature_type, tool = row["feature_type"], row["tool"]
                by_type.setdefault(feature_type, {"gene_rows": 0, "genes": 0})["gene_rows"] += len(tags)
                by_tool.setdefault(tool, {"gene_rows": 0, "genes": 0})["gene_rows"] += len(tags)
                genes_by_type.setdefault(feature_type, set()).update(tags)
                genes_by_tool.setdefault(tool, set()).update(tags)
                qualifiers = row.get("qualifiers") or {}
                if feature_type == PEROXISOMAL_SIGNAL:
                    kind = str(row["feature_id"]).split(":", 1)[0]
                    pts[kind]["genes"].update(tags)
                    pts[kind]["rows"] += len(tags)
                elif feature_type == ER_RETENTION_SIGNAL:
                    er["classical" if qualifiers.get("classical_basis") else "broad_only"].update(tags)
                elif feature_type == TM_TOPOLOGY_CHECK:
                    unchecked.update(tags)
                elif feature_type == SUBCELLULAR_LOCATION:
                    label = row["feature_label"] if qualifiers.get("call") == "localization" else str(row["feature_label"]).split(": ", 1)[-1]
                    calls[str(qualifiers.get("call"))].setdefault(label, set()).update(tags)
                    if qualifiers.get("fungal_applicability"):
                        not_fungal.setdefault(label, set()).update(tags)
                    if qualifiers.get("clipped"):
                        clipped.update(tags)
                    length, read = qualifiers.get("sequence_length"), qualifiers.get("residues_read")
                    if isinstance(length, int) and length > 0 and isinstance(read, int):
                        for tag in tags:
                            read_fraction[tag] = read / length
                    if not signals_seen:
                        for signal in qualifiers.get("signals") or []:
                            calls["signal"].setdefault(signal, set()).update(tags)
                            if signal in NOT_FUNGAL_SIGNALS:
                                not_fungal.setdefault(signal, set()).update(tags)
                        signals_seen = True
        for feature_type, tags in genes_by_type.items():
            by_type[feature_type]["genes"] = len(tags)
        for tool, tags in genes_by_tool.items():
            by_tool[tool]["genes"] = len(tags)
        sources: dict[str, Any] = {}
        for source in MEMBER_SOURCES:
            entry: dict[str, Any] = {
                "tool": source.tool,
                "status": "run" if source.member in ran else "not_run",
                "deep_learning": source.member in deep,
            }
            if source.member not in ran:
                entry["why"] = not_run.get(source.member) or "the run's record names no such member"
            entry["version"] = reading.releases.get(source.library) or _image_version(record, source)
            entry["locations_on_scope_proteins"] = reading.locations_on_scope.get(source.library, 0)
            entry["scope_proteins_matched"] = len(reading.proteins_on_scope.get(source.library, ()))
            entry["genes_with_rows"] = len(genes_by_tool.get(source.tool, ()))
            if source.member in ran:
                entry.update(self._source_environment(source, record))
            sources[source.member] = entry
        others: dict[str, Any] = {}
        localization_members = {name for name in ran if (member_use(name) or UNKNOWN_USE).kind == "localization"}
        for library in sorted(set(reading.locations_on_scope) | localization_members):
            if _is_source(library):
                continue
            others[library] = {
                "status": "run" if library in ran else "in the JSON",
                "deep_learning": library in deep,
                "locations_on_scope_proteins": reading.locations_on_scope.get(library, 0),
                "scope_proteins_matched": len(reading.proteins_on_scope.get(library, ())),
                "rows": NOT_A_SOURCE,
            }
        parameters = record.get("parameters") or {}
        deeploc_summary: dict[str, Any] = {"status": "run" if deeploc.installed else NOT_CHOSEN}
        if not deeploc.installed:
            deeploc_summary["why"] = deeploc.note
        else:
            versions = next((answer.get("versions") for answer in answers if answer.get("versions")), None)
            deeploc_summary.update(
                {
                    "version": deeploc.version,
                    "method": upstream_method("deeploc", deeploc.version or DEEPLOC2_VERSION),
                    "model": DEEPLOC2_MODEL,
                    "embedding": DEEPLOC2_ESM_MODEL,
                    "package_manifest_sha256": deeploc.manifest_sha256,
                    "proteins_predicted_now": searched,
                    "proteins_from_cache": len(context.proteins) - searched,
                    "driver_runs": runs,
                    "wall_time_s": round(seconds, 3),
                    "versions": versions,
                    "localization_calls": {label: len(tags) for label, tags in sorted(calls["localization"].items())},
                    "membrane_type_calls": {label: len(tags) for label, tags in sorted(calls["membrane_type"].items())},
                    "signal_calls": {label: len(tags) for label, tags in sorted(calls["signal"].items())},
                    "not_applicable_on_fungi": {label: sorted(tags) for label, tags in sorted(not_fungal.items())},
                    "clipped_genes": len(clipped),
                    **self._partial_sequence(read_fraction),
                }
            )
        return {
            "interproscan": {
                "version": reading.version,
                "run_dir": _tree_path(self._run_dir, context.sample_dir) if self._run_dir else None,
                "json_results": reading.results,
                "json_bytes": reading.json_bytes,
                "read": "interproscan.json, streamed one result at a time (the TSV is not read)",
                "skip_deep_learning": bool(parameters.get("skip_deep_learning")),
                "members_run": ran,
                "deep_learning_members_run": sorted(deep),
                "container": container_facts(record),
            },
            "sources": sources,
            "other_localization_members": others,
            "unknown_accessions": {member: sorted(acc) for member, acc in sorted(reading.unknown_accessions.items())},
            "peroxisomal_signals": {
                "rules": {"PTS1": PTS1_RULE_TEXT, "PTS2": PTS2_RULE_TEXT},
                "consensus": PTS_CONSENSUS_NOTE,
                **{
                    kind: {"genes": sorted(entry["genes"]), "rows": entry["rows"]}
                    for kind, entry in pts.items()
                },
                "concordance": self._pts_concordance(pts, calls["localization"].get("Peroxisome", set()), deeploc.installed),
            },
            "er_retention": {
                "rule": ER_RETENTION_RULE_TEXT,
                "broad_pattern": PS00014_BROAD_TEXT,
                "classical_genes": sorted(er["classical"]),
                "broad_only_genes": sorted(er["broad_only"]),
                "note": (
                    "classical = the C-terminal [HKR]DEL (E4, read by the secretion class); broad_only = PROSITE PS00014's wider "
                    "pattern without it (E5, a reporting flag that decides nothing); InterProScan gives no PS00014 row on these "
                    "proteins (comparison row C07)"
                ),
            },
            "topology_check": {
                "genes": sorted(unchecked),
                "note": "genes whose protein the full-length check found no DeepTMHMM2 topology for (tm_topology_check rows)",
            },
            "deeploc": deeploc_summary,
            "scope": {
                "proteins": len(context.proteins),
                "with_a_row": sum(1 for key in rows if rows[key]),
            },
            "rows_by_feature_type": dict(sorted(by_type.items())),
            "rows_by_tool": dict(sorted(by_tool.items())),
            "rows": {
                "gene_rows": sum(entry["gene_rows"] for entry in by_type.values()),
                "genes": len({tag for tags in genes_by_type.values() for tag in tags}),
            },
        }
