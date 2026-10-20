"""BGC Annotate (Step 2): ingest the genome-wide InterProScan run and the SMIPS anchors of BGC Mining (T268; spec §3,
§4.1, §5, §7 and §12, "The InterProScan ingest").

The annotator ``interproscan_ingest`` runs no tool. BGC Mining ran InterProScan 6 once over every protein of the genome
(decision 32, T256: ``results/<sample>/interproscan/``, the record ``<sample>_interproscan_run.json`` beside
InterProScan's own JSON and TSV), and SMIPS classified its anchor genes from that run (``results/<sample>/smips/``). This
module reads both for the proteins of the consolidated BGCs (spec §1) and writes gene rows:

* ``domain``: one row per location of every member's signature match (``feature_id`` the member's accession; the member,
  its release, the InterPro entry, the signature's type, the model coverage, discontinuous fragments, sites and
  InterProScan's own ``representative`` flag in the qualifiers);
* ``domain_architecture``: one row per protein with a Pfam or NCBIfam match, the ordered non-overlapping Pfam and NCBIfam
  matches (a FunSuite rule, :data:`ARCHITECTURE_METHOD`: Pfam first, NCBIfam where no Pfam location lies, the lowest
  E-value first within a member, ordered by start);
* ``go_term``: one row per GO term and source of the protein (InterPro2GO through the matched InterPro entries; PANTHER's
  own terms when its TreeGrafter step assigned a subfamily);
* ``pathway``: one row per MetaCyc or Reactome pathway the matched InterPro entries cross-reference;
* ``miner_core_call``: SMIPS's anchor type of an anchor gene (``SMIPS:<anchor type>``), read from ``smips.pl``'s own
  table through ``consolidation.parsers.smips``.

The localization and topology members (SignalP, DeepTMHMM2, TMbed, Phobius) are the localization annotator's (T275,
spec §4.1 ``signal_peptide`` / ``tm_topology``; it writes the rows of SignalP, DeepTMHMM2 and Phobius, the sources spec
§4.1 names, and counts TMbed's): their matches are counted here, per member, and written as no row, so a
run without them (``--skip-deep-learning``, the user's choice of decision card T316) and a run with them give the same
rows here and no localization row is ever made up. Which members the run had, and why the others did not run, is the
record's (``members``), repeated in the run's summary.

A protein of the scope is found in the run by its sequence key (spec §1.5), computed from the sequence InterProScan
read: one set of rows per sequence, reported by the runner at every locus tag that carries it. A protein of the scope that
is not in the run is a BGC Mining defect: the annotator fails, naming its genes, and the step exits with an error;
BGC Annotate never runs InterProScan (decision 32). InterProScan's JSON is read one result at a time
(:class:`~funsuite_bgc_np.interproscan.RunJsonStream`), so a genome-wide JSON of several GB is never held in memory;
the TSV is not read (the JSON has every value the TSV has, and the scores, E-values, model bounds, sites, entry types
and pathway names the TSV does not).
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO

from .. import __version__ as FUNSUITE_VERSION
from ..annotation_contract import NoUsableTranslation, sequence_key, vocabulary
from ..consolidation.models import AnnotationDatabase, ConsolidatedSampleReport, heuristic_method, upstream_method
from ..consolidation.parsers.base import safe_read_json
from ..consolidation.parsers.smips import (
    SMIPS_ANCHOR_GENES_SUFFIX,
    SMIPS_MANIFEST_SUFFIX,
    SMIPSParser,
    SmipsAnchor,
    read_smips_anchor_genes,
    smips_method_label,
)
from ..interproscan import (
    INTERPROSCAN_TOOL,
    RUN_JSON,
    RUN_MANIFEST_SUFFIX,
    RunJsonError,
    RunJsonStream,
    _application_key,
    interproscan_run_problems,
    load_interproscan_run,
)
from ..step_reports import read_report
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)

#: The annotator's id (spec §8) and the upstream tool whose run it reads.
ANNOTATOR = "interproscan_ingest"
TOOL = "InterProScan"
SMIPS_TOOL = "SMIPS"
#: Where BGC Mining writes the run and SMIPS's tables, relative to the sample's results tree (T256).
INTERPROSCAN_DIR = INTERPROSCAN_TOOL
SMIPS_DIR = "smips"
#: The protein FASTA SMIPS read, beside its tables (``cassis.SMIPS_PROTEINS_FILE``).
SMIPS_PROTEINS = "proteins.fasta"
#: The version of this module's reading of the run: it is in the cache key, so a change ingests every protein again.
INGEST_VERSION = "1"
#: The FunSuite rule that makes ``domain_architecture`` rows.
ARCHITECTURE_RULE = "domain-architecture"
ARCHITECTURE_METHOD = heuristic_method(ARCHITECTURE_RULE)
ARCHITECTURE_RULE_TEXT = (
    "Pfam locations first, then NCBIFAM locations that overlap no location kept; within a member the lowest E-value "
    "first (then the highest score, the start, the accession); a location that shares a residue with one kept (its "
    "fragments, for a discontinuous domain) is left out; the kept ones ordered by start"
)
#: The members whose locations make the architecture (InterProScan's library names), in the order they are taken.
ARCHITECTURE_MEMBERS = ("Pfam", "NCBIFAM")
#: The localization annotator owns these members' facts (spec §4.1, §8: ``signal_peptide``, ``tm_topology``).
LOCALIZATION_CARD = "T275"
#: The localization members spec §4.1 names as the sources of those facts; the localization annotator writes their rows.
#: Another localization member of the run (TMbed) gives no row there either: it is counted (card T329).
LOCALIZATION_SOURCE_MEMBERS = ("SignalP-Euk", "DeepTMHMM2", "Phobius")
NOT_A_LOCALIZATION_SOURCE = (
    "none: not a localization source of spec §4.1 (SignalP 6, DeepTMHMM2 and Phobius); the localization annotator "
    f"({LOCALIZATION_CARD}) counts it and writes no row (card T329)"
)


@dataclass(frozen=True)
class MemberUse:
    """How the matches of one InterProScan analysis become rows: ``domain`` rows at ``level_hint``, or none
    (``localization``: T275's). ``score_kind`` names what the location's ``score`` is (``None``: the member writes none,
    or a value this module does not name, kept in the qualifiers)."""

    kind: str
    level_hint: str | None
    score_kind: str | None


_MODEL = "sequence_model"
_ML_MODEL = "ml_model"
_NOT_A_FAMILY = "not_a_family"
_LOCALIZATION = "localization"
#: Every analysis of InterProScan 6.0.3.0 (``docs/analyses.md`` of the release), keyed by InterProScan's own name
#: normalisation (``interproscan._application_key``: ``PROSITE patterns`` and ``PROSITE-patterns`` are one key).
#: Spec §5: a domain or family assignment from a sequence model is E3; one from an ML-based member is E4 (card T268);
#: a region that is no domain or family assignment (a coiled coil, a disordered region, AntiFam's "likely spurious
#: ORF") never informs a role, E5. The scores: HMMER's and RPS-BLAST's domain bit score (``modules/hmmer``,
#: ``modules/cdd``), pfsearch's normalised score (``modules/pftools``, ``-o 7`` column 8) and FingerPRINTScan's
#: motif identity score (``modules/prints``, ``3TBH`` ``IdScore``).
MEMBER_USES: dict[str, MemberUse] = {
    "antifam": MemberUse(_NOT_A_FAMILY, "E5", "bitscore"),
    "cathgene3d": MemberUse(_MODEL, "E3", "bitscore"),
    "cathfunfam": MemberUse(_MODEL, "E3", "bitscore"),
    "cdd": MemberUse(_MODEL, "E3", "bitscore"),
    "coils": MemberUse(_NOT_A_FAMILY, "E5", None),
    "hamap": MemberUse(_MODEL, "E3", "normalized_score"),
    "mobidblite": MemberUse(_NOT_A_FAMILY, "E5", None),
    "ncbifam": MemberUse(_MODEL, "E3", "bitscore"),
    "panther": MemberUse(_MODEL, "E3", "bitscore"),
    "pfam": MemberUse(_MODEL, "E3", "bitscore"),
    "pirsf": MemberUse(_MODEL, "E3", "bitscore"),
    "pirsr": MemberUse(_MODEL, "E3", "bitscore"),
    "prints": MemberUse(_MODEL, "E3", "motif_id_score"),
    "prositepatterns": MemberUse(_MODEL, "E3", None),
    "prositeprofiles": MemberUse(_MODEL, "E3", "normalized_score"),
    "sfld": MemberUse(_MODEL, "E3", "bitscore"),
    "smart": MemberUse(_MODEL, "E3", "bitscore"),
    "superfamily": MemberUse(_MODEL, "E3", None),
    # InterPro-N: InterProScan's deep-learning domain predictor; FunSuite never runs it (interproscan.NOT_OFFERED).
    "interpron": MemberUse(_ML_MODEL, "E4", None),
    # The localization and topology predictors (InterProScan's library names; SignalP writes "SignalP").
    "signalp": MemberUse(_LOCALIZATION, None, None),
    "signalpeuk": MemberUse(_LOCALIZATION, None, None),
    "signalpprok": MemberUse(_LOCALIZATION, None, None),
    "deeptmhmm": MemberUse(_LOCALIZATION, None, None),
    "deeptmhmm2": MemberUse(_LOCALIZATION, None, None),
    "tmbed": MemberUse(_LOCALIZATION, None, None),
    "phobius": MemberUse(_LOCALIZATION, None, None),
}
#: A member this table does not know (a later release's): its matches are ``domain`` rows at E3, with a warning.
UNKNOWN_MEMBER_USE = MemberUse(_MODEL, "E3", None)


class InterProScanRunMissing(FileNotFoundError):
    """The sample's results tree holds no genome-wide InterProScan run to ingest: BGC Mining did not run the
    ``interproscan`` tool, or its record is gone. The message says which and what to do."""


class InterProScanRunUnusable(ValueError):
    """The run cannot be ingested as it is (unfinished, changed after it ran, or missing a protein of the scope). The
    message names the problem; it is a BGC Mining defect, and BGC Annotate never runs InterProScan (decision 32)."""


def _evidence_class(feature_type: str) -> str:
    """The evidence class the vocabulary gives ``feature_type`` from this annotator (spec §4.1)."""
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def member_use(library: str) -> MemberUse | None:
    """The use of an InterProScan library name (``None``: one :data:`MEMBER_USES` does not know)."""
    return MEMBER_USES.get(_application_key(library))


# --------------------------------------------------------------------------- small helpers


def _clean(text: Any) -> str:
    """One line of text: a run of whitespace (tabs and line breaks included) is one space."""
    return " ".join(str(text if text is not None else "").split())


def _float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def _overlap(a: Sequence[tuple[int, int]], b: Sequence[tuple[int, int]]) -> bool:
    """Two sets of 1-based inclusive spans overlap when two of their spans share a residue (``min(ends) -
    max(starts) + 1 > 0``): a discontinuous domain (InterProScan's location fragments) and a domain inserted in its
    gap do not overlap."""
    return any(min(x[1], y[1]) - max(x[0], y[0]) + 1 > 0 for x in a for y in b)


# --------------------------------------------------------------------------- one protein's rows


@dataclass
class _Location:
    """One location of a member match, as the architecture rule reads it."""

    library: str
    accession: str
    name: str | None
    start: int
    end: int
    evalue: float | None
    score: float | None
    fragments: tuple[tuple[int, int], ...] = ()

    @property
    def spans(self) -> tuple[tuple[int, int], ...]:
        """The residues the location covers: its fragments, else its span."""
        return self.fragments or ((self.start, self.end),)


@dataclass
class _Term:
    """A GO term or a pathway of one protein, with what carries it (``release``: the release of the source's data)."""

    label: str | None
    release: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    entries: set[str] = field(default_factory=set)
    signatures: set[str] = field(default_factory=set)


@dataclass
class ProteinRows:
    """What one result of the run gives: the rows, the locations per library (for the summary) and the libraries
    whose matches were left to another annotator."""

    rows: list[dict[str, Any]]
    locations: dict[str, int]
    unknown_libraries: set[str]


class _RowMaker:
    """Turns one InterProScan result object into the rows of :data:`~funsuite_bgc_np.bgc_annotate.annotator.ROW_FIELDS`."""

    def __init__(self, version: str, interpro_version: str, member_data: Mapping[str, Any] | None = None) -> None:
        self.version = version
        self.method = upstream_method(TOOL, version)
        self.interpro_version = interpro_version
        #: The member releases the run's record names (``tool_version.member_data``), for a match whose JSON gives none.
        self.member_data = {_application_key(str(k)): str(v) for k, v in (member_data or {}).items() if v}
        self.evidence_class = {
            name: _evidence_class(name) for name in ("domain", "domain_architecture", "go_term", "pathway")
        }

    def _row(self, feature_type: str, **fields: Any) -> dict[str, Any]:
        row = {
            "tool": TOOL,
            "tool_version": self.version,
            "method": self.method,
            "db_name": None,
            "db_version": None,
            "feature_type": feature_type,
            "feature_label": None,
            "q_start": None,
            "q_end": None,
            "score": None,
            "score_kind": None,
            "evalue": None,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": self.evidence_class[feature_type],
            "qualifiers": {},
        }
        row.update(fields)
        row["qualifiers"] = _jsonable(row["qualifiers"])
        return row

    def rows(self, result: Mapping[str, Any]) -> ProteinRows:
        """Every row of one result: its ``domain`` rows, its architecture, its GO terms and pathways."""
        domains: dict[tuple[str, str, int, int], dict[str, Any]] = {}
        architecture: list[_Location] = []
        go_terms: dict[tuple[str, str], _Term] = {}
        pathways: dict[str, _Term] = {}
        locations: dict[str, int] = {}
        unknown: set[str] = set()
        for match in result.get("matches") or []:
            signature = match.get("signature") or {}
            release = signature.get("signatureLibraryRelease") or {}
            library = str(release.get("library") or match.get("source") or "")
            library_version = str(release.get("version") or "")
            accession = _clean(signature.get("accession"))
            match_locations = match.get("locations") or []
            locations[library] = locations.get(library, 0) + len(match_locations)
            use = member_use(library)
            if use is None:
                unknown.add(library)
                use = UNKNOWN_MEMBER_USE
            if use.kind == _LOCALIZATION or not accession:
                continue
            entry = signature.get("entry") or None
            signature_ref = f"{library}:{accession}"
            if entry:
                self._terms(entry, signature_ref, go_terms, pathways, source="InterPro")
            if _application_key(library) == "panther" and match.get("goXRefs"):
                subfamily = _clean(match.get("model-ac")) or accession
                self._go(
                    match.get("goXRefs") or [],
                    f"PANTHER:{subfamily}",
                    go_terms,
                    source="PANTHER",
                    entry=None,
                    release=self._release(library, library_version),
                )
            for location in match_locations:
                row = self._domain_row(match, signature, entry, library, library_version, accession, location, use)
                if row is None:
                    continue
                key = (library, accession, row["q_start"], row["q_end"])
                if key in domains:
                    self._fold(domains[key], row)
                else:
                    domains[key] = row
                if library in ARCHITECTURE_MEMBERS:
                    architecture.append(
                        _Location(
                            library,
                            accession,
                            _clean(signature.get("name")) or None,
                            row["q_start"],
                            row["q_end"],
                            row["evalue"],
                            row["score"],
                            tuple(
                                (fragment["start"], fragment["end"])
                                for fragment in row["qualifiers"].get("fragments", [])
                                if isinstance(fragment.get("start"), int) and isinstance(fragment.get("end"), int)
                            ),
                        )
                    )
        rows = [domains[key] for key in sorted(domains, key=lambda k: (k[2], k[3], k[0], k[1]))]
        arch = self._architecture(architecture, result)
        if arch is not None:
            rows.append(arch)
        rows.extend(self._go_rows(go_terms))
        rows.extend(self._pathway_rows(pathways))
        return ProteinRows(rows, locations, unknown)

    def _domain_row(
        self,
        match: Mapping[str, Any],
        signature: Mapping[str, Any],
        entry: Mapping[str, Any] | None,
        library: str,
        library_version: str,
        accession: str,
        location: Mapping[str, Any],
        use: MemberUse,
    ) -> dict[str, Any] | None:
        start, end = _int(location.get("start")), _int(location.get("end"))
        if start is None or end is None or start < 1 or end < start:
            return None
        score = _float(location.get("score"))
        score_kind = use.score_kind if score is not None else None
        qualifiers: dict[str, Any] = {
            "member": library,
            "signature_type": signature.get("type"),
            "representative": bool(location.get("representative")),
            "interproscan_model": match.get("model-ac"),
        }
        if score is not None and score_kind is None:
            qualifiers["score"] = score  # a score whose kind this module does not name: kept, never guessed
            score = None
        if signature.get("name"):
            qualifiers["signature_name"] = signature.get("name")
        if entry:
            qualifiers.update(
                {
                    "interpro": entry.get("accession"),
                    "interpro_name": entry.get("name"),
                    "interpro_description": entry.get("description"),
                    "interpro_type": entry.get("type"),
                }
            )
        for source, target in (("evalue", "match_evalue"), ("score", "match_score"), ("graphscan", "graphscan")):
            if match.get(source) is not None:
                qualifiers[target] = match.get(source)
        model = _clean(match.get("model-ac"))
        if _application_key(library) == "panther" and model and model != accession:
            qualifiers["subfamily"] = model  # TreeGrafter's subfamily (InterProScan writes the family otherwise)
            if match.get("name"):
                qualifiers["subfamily_name"] = match.get("name")
        for source, target in (("proteinClass", "protein_class"), ("graftPoint", "graft_point"), ("ancestralNode", "ancestral_node")):
            if match.get(source):
                qualifiers[target] = match.get(source)
        hmm_start, hmm_end, hmm_length = (_int(location.get(k)) for k in ("hmmStart", "hmmEnd", "hmmLength"))
        t_coverage = None
        if hmm_start is not None and hmm_end is not None and hmm_length:
            t_coverage = round(min(1.0, max(0.0, (hmm_end - hmm_start + 1) / hmm_length)), 6)
        for source, target in (
            ("hmmStart", "hmm_start"),
            ("hmmEnd", "hmm_end"),
            ("hmmLength", "hmm_length"),
            ("hmmBounds", "hmm_bounds"),
            ("envelopeStart", "envelope_start"),
            ("envelopeEnd", "envelope_end"),
            ("pvalue", "pvalue"),
            ("motifNumber", "motif_number"),
            ("level", "level"),
        ):
            if location.get(source) is not None:
                qualifiers[target] = location.get(source)
        fragments = location.get("location-fragments") or []
        if len(fragments) > 1:
            qualifiers["fragments"] = [
                {"start": f.get("start"), "end": f.get("end"), "dc_status": f.get("dc-status")} for f in fragments
            ]
        if location.get("sequence-feature"):
            qualifiers["sequence_features"] = [location.get("sequence-feature")]
        sites = location.get("sites") or []
        if sites:
            qualifiers["sites"] = [
                {
                    "description": site.get("description"),
                    "residues": [
                        {"start": s.get("start"), "end": s.get("end"), "residue": s.get("residue")}
                        for s in site.get("siteLocations") or []
                    ],
                }
                for site in sites
            ]
        release = self._release(library, library_version)
        return self._row(
            "domain",
            db_name=library if release else None,
            db_version=release,
            feature_id=accession,
            feature_label=_clean(signature.get("description") or signature.get("name")) or None,
            q_start=start,
            q_end=end,
            score=score,
            score_kind=score_kind,
            evalue=_float(location.get("evalue")),
            t_coverage=t_coverage,
            level_hint=use.level_hint,
            qualifiers={k: v for k, v in qualifiers.items() if v is not None},
        )

    def _release(self, library: str, library_version: str) -> str | None:
        """The release of a member's data: the JSON's ``signatureLibraryRelease``, else the run's record."""
        return library_version or self.member_data.get(_application_key(library)) or None

    @staticmethod
    def _fold(kept: dict[str, Any], other: dict[str, Any]) -> None:
        """Two locations of one signature at the same positions are one row (MobiDB-lite writes its consensus region and
        a sub-feature of the same span): the sub-features become a sorted list, the counts add up, the rest is the
        first's."""
        mine = kept["qualifiers"]
        theirs = other["qualifiers"]
        features = sorted({*mine.get("sequence_features", []), *theirs.get("sequence_features", [])})
        if features:
            mine["sequence_features"] = features
        mine["locations"] = int(mine.get("locations", 1)) + int(theirs.get("locations", 1))

    def _terms(
        self,
        entry: Mapping[str, Any],
        signature_ref: str,
        go_terms: dict[tuple[str, str], _Term],
        pathways: dict[str, _Term],
        *,
        source: str,
    ) -> None:
        accession = _clean(entry.get("accession"))
        self._go(
            entry.get("goXRefs") or [], signature_ref, go_terms, source=source, entry=accession or None, release=self.interpro_version
        )
        for xref in entry.get("pathwayXRefs") or []:
            database, identifier = _clean(xref.get("databaseName")), _clean(xref.get("id"))
            if not database or not identifier:
                continue
            term = pathways.setdefault(
                f"{database}:{identifier}", _Term(_clean(xref.get("name")) or None, self.interpro_version, {"database": database})
            )
            if accession:
                term.entries.add(accession)
            term.signatures.add(signature_ref)

    @staticmethod
    def _go(
        xrefs: Iterable[Mapping[str, Any]],
        signature_ref: str,
        go_terms: dict[tuple[str, str], _Term],
        *,
        source: str,
        entry: str | None,
        release: str | None,
    ) -> None:
        for xref in xrefs:
            identifier = _clean(xref.get("id"))
            if not identifier:
                continue
            term = go_terms.setdefault(
                (source, identifier),
                _Term(_clean(xref.get("name")) or None, release, {"category": xref.get("category"), "source": source}),
            )
            if entry:
                term.entries.add(entry)
            term.signatures.add(signature_ref)

    def _go_rows(self, go_terms: Mapping[tuple[str, str], _Term]) -> list[dict[str, Any]]:
        rows = []
        for (source, identifier), term in sorted(go_terms.items()):
            qualifiers = {**term.extra, "signatures": sorted(term.signatures)}
            if term.entries:
                qualifiers["interpro"] = sorted(term.entries)
            rows.append(
                self._row(
                    "go_term",
                    db_name=source if term.release else None,
                    db_version=term.release or None,
                    feature_id=identifier,
                    feature_label=term.label,
                    level_hint="E3",
                    qualifiers={k: v for k, v in qualifiers.items() if v is not None},
                )
            )
        return rows

    def _pathway_rows(self, pathways: Mapping[str, _Term]) -> list[dict[str, Any]]:
        return [
            self._row(
                "pathway",
                db_name="InterPro",
                db_version=self.interpro_version,
                feature_id=identifier,
                feature_label=term.label,
                level_hint="E3",
                qualifiers={**term.extra, "interpro": sorted(term.entries), "signatures": sorted(term.signatures)},
            )
            for identifier, term in sorted(pathways.items())
        ]

    def _architecture(self, locations: Sequence[_Location], result: Mapping[str, Any]) -> dict[str, Any] | None:
        """The ``domain_architecture`` row (:data:`ARCHITECTURE_RULE_TEXT`), or ``None`` without a Pfam or NCBIfam
        location."""
        if not locations:
            return None
        kept: list[_Location] = []
        left_out: list[dict[str, Any]] = []
        for library in ARCHITECTURE_MEMBERS:
            candidates = sorted(
                (loc for loc in locations if loc.library == library),
                key=lambda loc: (
                    loc.evalue if loc.evalue is not None else math.inf,
                    -(loc.score if loc.score is not None else -math.inf),
                    loc.start,
                    loc.end,
                    loc.accession,
                ),
            )
            for loc in candidates:
                blocker = next((other for other in kept if _overlap(loc.spans, other.spans)), None)
                if blocker is None:
                    kept.append(loc)
                else:
                    left_out.append(
                        {"member": loc.library, "accession": loc.accession, "start": loc.start, "end": loc.end, "overlaps": blocker.accession}
                    )
        kept.sort(key=lambda loc: (loc.start, loc.end, loc.accession))
        releases = {}
        for match in result.get("matches") or []:
            release = (match.get("signature") or {}).get("signatureLibraryRelease") or {}
            if release.get("library") in ARCHITECTURE_MEMBERS:
                releases[str(release.get("library"))] = str(release.get("version"))
        return {
            "tool": "funsuite",
            "tool_version": FUNSUITE_VERSION,
            "method": ARCHITECTURE_METHOD,
            "db_name": None,
            "db_version": None,
            "feature_type": "domain_architecture",
            "feature_id": "-".join(loc.accession for loc in kept),
            "feature_label": ", ".join(loc.name or loc.accession for loc in kept),
            "q_start": None,
            "q_end": None,
            "score": None,
            "score_kind": None,
            "evalue": None,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": self.evidence_class["domain_architecture"],
            "level_hint": "E3",
            "qualifiers": _jsonable(
                {
                    "domains": [
                        {
                            "member": loc.library,
                            "accession": loc.accession,
                            "name": loc.name,
                            "start": loc.start,
                            "end": loc.end,
                            "evalue": loc.evalue,
                            **({"fragments": [list(span) for span in loc.fragments]} if loc.fragments else {}),
                        }
                        for loc in kept
                    ],
                    "left_out": sorted(left_out, key=lambda d: (d["start"], d["end"], d["accession"])),
                    "rule": ARCHITECTURE_RULE_TEXT,
                    "releases": dict(sorted(releases.items())),
                    "interproscan_version": self.version,
                }
            ),
        }


# --------------------------------------------------------------------------- SMIPS


@dataclass
class SmipsReading:
    """What BGC Mining's SMIPS output gives: the anchors by sequence key, and what the summary says of it."""

    status: str
    rows_by_key: dict[str, list[dict[str, Any]]]
    summary: dict[str, Any]
    inputs: list[str]
    parameters: dict[str, Any]
    notes: list[str]


def _fasta_keys(path: Path) -> dict[str, str]:
    """``identifier -> sequence key`` of a protein FASTA (a sequence that gives no key is left out)."""
    keys: dict[str, str] = {}
    for record in SeqIO.parse(str(path), "fasta"):
        try:
            keys[record.id] = sequence_key(str(record.seq))
        except NoUsableTranslation:
            continue
    return keys


def read_smips(
    sample_dir: Path,
    consolidated_report: ConsolidatedSampleReport,
    run_keys: Mapping[str, str],
    run_tsv_sha256: str | None,
    scope: Mapping[str, ProteinInput],
) -> SmipsReading:
    """SMIPS's anchors (``smips.pl``'s ``*.anchor_genes.csv``, ``consolidation.parsers.smips``) as ``miner_core_call``
    rows by sequence key. A gene id of the table is tied to its sequence through the FASTA SMIPS read
    (``smips/proteins.fasta``), else through the identifiers of the InterProScan run (``run_keys``). No SMIPS output
    and no SMIPS run in the consolidated report: status ``not_run``. A SMIPS run the consolidated report records with no
    table: :class:`InterProScanRunUnusable`."""
    smips_dir = sample_dir / SMIPS_DIR
    recorded = SMIPSParser.tool_name in ((consolidated_report.metadata or {}).get("tool_runs") or {})
    tables = sorted(p for p in smips_dir.iterdir() if p.name.endswith(SMIPS_ANCHOR_GENES_SUFFIX)) if smips_dir.is_dir() else []
    if not tables:
        if recorded:
            raise InterProScanRunUnusable(
                f"The consolidated report records a SMIPS run, but {smips_dir} holds no *{SMIPS_ANCHOR_GENES_SUFFIX} table: "
                "BGC Mining's SMIPS output is incomplete; re-run smips (funsuite bgc-mining) on this sample."
            )
        return SmipsReading(
            "not_run",
            {},
            {"status": "not_run", "why": "SMIPS was not part of this sample's BGC Mining run: no SMIPS anchor is ingested"},
            [],
            {},
            [],
        )
    manifests = sorted(smips_dir.glob(f"*{SMIPS_MANIFEST_SUFFIX}"))
    manifest = (safe_read_json(manifests[0]) if manifests else None) or {}
    method = smips_method_label(manifest)
    version = method.split("@", 1)[1]
    notes: list[str] = []
    if not manifest:
        notes.append(f"{smips_dir} holds no *{SMIPS_MANIFEST_SUFFIX}: the SMIPS rows carry no clone commit ({method})")
    read_run = ((manifest.get("parameters") or {}).get("interproscan") or {}).get("tsv_sha256")
    if read_run and run_tsv_sha256 and read_run != run_tsv_sha256:
        notes.append(
            "SMIPS read another InterProScan TSV than the genome-wide run's (sha256 "
            f"{read_run[:12]}... against {run_tsv_sha256[:12]}...): its anchors are ingested as SMIPS wrote them"
        )
    proteins = smips_dir / SMIPS_PROTEINS
    id_keys = _fasta_keys(proteins) if proteins.is_file() else dict(run_keys)
    anchors: list[tuple[Path, SmipsAnchor]] = []
    for table in tables:
        try:
            anchors.extend((table, anchor) for anchor in read_smips_anchor_genes(table))
        except (OSError, ValueError) as exc:
            raise InterProScanRunUnusable(f"SMIPS's table {table} cannot be read: {exc}") from exc
    facts: dict[str, dict[tuple[str, str], dict[str, Any]]] = {}
    unmapped: list[str] = []
    types: dict[str, int] = {}
    in_scope = 0
    for table, anchor in anchors:
        types[anchor.anchor_type] = types.get(anchor.anchor_type, 0) + 1
        key = id_keys.get(anchor.gene_id)
        if key is None:
            unmapped.append(anchor.gene_id)
            continue
        if key not in scope:
            continue
        in_scope += 1
        feature_id = f"{SMIPS_TOOL}:{anchor.anchor_type}"
        fact = facts.setdefault(key, {}).get((feature_id, anchor.domain_arrangement))
        if fact is not None:
            fact["qualifiers"]["smips_genes"] = sorted({*fact["qualifiers"]["smips_genes"], anchor.gene_id})
            continue
        facts[key][(feature_id, anchor.domain_arrangement)] = {
            "tool": SMIPS_TOOL,
            "tool_version": version,
            "method": method,
            "db_name": None,
            "db_version": None,
            "feature_type": "miner_core_call",
            "feature_id": feature_id,
            "feature_label": _clean(f"{anchor.anchor_type} ({anchor.domain_arrangement})"),
            "q_start": None,
            "q_end": None,
            "score": None,
            "score_kind": None,
            "evalue": None,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": _evidence_class("miner_core_call"),
            "level_hint": "E3",
            "qualifiers": _jsonable(
                {
                    "anchor_type": anchor.anchor_type,
                    "domain_arrangement": anchor.domain_arrangement,
                    "domains": [domain.to_dict() for domain in anchor.domains],
                    "cassis_anchor_candidate": anchor.cassis_candidate,
                    "smips_genes": [anchor.gene_id],
                    "source_file": table.name,
                }
            ),
        }
    if unmapped:
        notes.append(
            f"{len(unmapped)} SMIPS anchor gene(s) are in neither the FASTA SMIPS read nor the InterProScan run, so no row "
            f"is written for them: {', '.join(sorted(unmapped)[:20])}"
        )
    rows_by_key = {key: [facts[key][k] for k in sorted(facts[key])] for key in facts}
    inputs = [f"{SMIPS_DIR}/{table.name}" for table in tables]
    if proteins.is_file():
        inputs.append(f"{SMIPS_DIR}/{SMIPS_PROTEINS}")
    parameters = {
        "tables": [{"file": f"{SMIPS_DIR}/{t.name}", "sha256": _sha256_file(t)} for t in tables],
        "proteins_sha256": _sha256_file(proteins) if proteins.is_file() else None,
        "method": method,
    }
    summary = {
        "status": "ingested",
        "method": method,
        "anchor_genes": len(anchors),
        "anchor_types": dict(sorted(types.items())),
        "anchors_in_scope": in_scope,
        "genes_with_rows": sorted({tag for key in rows_by_key for tag in scope[key].locus_tags}),
        "anchors_unmapped": sorted(unmapped),
        "ids_from": f"{SMIPS_DIR}/{SMIPS_PROTEINS}" if proteins.is_file() else "the InterProScan run's identifiers",
        "interproscan_tsv_read": read_run,
        "in_the_consolidated_report": recorded,
    }
    return SmipsReading("ingested", rows_by_key, summary, inputs, parameters, notes)


# --------------------------------------------------------------------------- the annotator


@dataclass
class _Ingest:
    """What :func:`ingest_run` read."""

    rows_by_key: dict[str, list[dict[str, Any]]]
    version: str
    interpro_version: str
    json_sha256: str
    json_bytes: int
    results: int
    largest_result_chars: int
    run_keys: dict[str, str]
    locations_on_scope: dict[str, int]
    proteins_on_scope: dict[str, set[str]]
    unknown_libraries: set[str]
    keys_found: set[str]
    keys_with_matches: set[str]


def ingest_run(run_dir: Path, record: Mapping[str, Any], scope: Mapping[str, ProteinInput]) -> _Ingest:
    """Stream the run's JSON once: its sha256, every identifier's sequence key, and the rows of the scope's proteins."""
    json_file = run_dir / RUN_JSON
    stream = RunJsonStream(json_file)
    maker: _RowMaker | None = None
    rows_by_key: dict[str, list[dict[str, Any]]] = {}
    run_keys: dict[str, str] = {}
    locations_on_scope: dict[str, int] = {}
    proteins_on_scope: dict[str, set[str]] = {}
    unknown: set[str] = set()
    found: set[str] = set()
    matched: set[str] = set()
    recorded_version = str((record.get("tool_version") or {}).get("interproscan") or "")
    recorded_interpro = str((record.get("tool_version") or {}).get("interpro") or "")
    try:
        for result in stream:
            try:
                key = sequence_key(str(result.get("sequence") or ""))
            except NoUsableTranslation:
                continue
            for xref in result.get("xref") or []:
                if xref.get("id"):
                    run_keys[str(xref["id"])] = key
            if key not in scope:
                continue
            if maker is None:
                version = stream.header.get("interproscan-version") or recorded_version
                interpro = stream.header.get("interpro-version") or recorded_interpro
                maker = _RowMaker(version, interpro, (record.get("tool_version") or {}).get("member_data"))
            made = maker.rows(result)
            found.add(key)
            if any(made.locations.values()):
                matched.add(key)
            rows_by_key[key] = made.rows
            unknown |= made.unknown_libraries
            for library, count in made.locations.items():
                locations_on_scope[library] = locations_on_scope.get(library, 0) + count
                proteins_on_scope.setdefault(library, set()).add(key)
    except (OSError, RunJsonError) as exc:
        raise InterProScanRunUnusable(f"The run's JSON {json_file} cannot be read: {exc}") from exc
    version = stream.header.get("interproscan-version") or ""
    interpro = stream.header.get("interpro-version") or ""
    if (recorded_version and version != recorded_version) or (recorded_interpro and interpro != recorded_interpro):
        raise InterProScanRunUnusable(
            f"{json_file} was written by InterProScan {version or '?'} on InterPro {interpro or '?'}, but the run's record "
            f"says {recorded_version} on {recorded_interpro}: the JSON is not this run's. Re-run interproscan (BGC Mining)."
        )
    return _Ingest(
        rows_by_key=rows_by_key,
        version=version or recorded_version,
        interpro_version=interpro or recorded_interpro,
        json_sha256=stream.sha256 or "",
        json_bytes=stream.bytes,
        results=stream.results,
        largest_result_chars=stream.largest_result_chars,
        run_keys=run_keys,
        locations_on_scope=locations_on_scope,
        proteins_on_scope=proteins_on_scope,
        unknown_libraries=unknown,
        keys_found=found,
        keys_with_matches=matched,
    )


def _tree_path(path: Path, sample_dir: Path) -> str:
    try:
        return path.resolve().relative_to(sample_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def _record_path(run_dir: Path) -> Path | None:
    """The record :func:`~funsuite_bgc_np.interproscan.load_interproscan_run` reads (the first that parses)."""
    for candidate in sorted(run_dir.glob(f"*{RUN_MANIFEST_SUFFIX}")):
        data = safe_read_json(candidate)
        if isinstance(data, dict) and data.get("tool") == INTERPROSCAN_TOOL:
            return candidate
    return None


def _members(record: Mapping[str, Any], ingest: _Ingest) -> dict[str, Any]:
    """Per analysis: whether the run had it (and why not, from the record), whether it is a deep-learning member, what
    this annotator makes of its matches, and the locations and proteins of the scope it matched."""
    members = record.get("members") or {}
    ran = [str(name) for name in members.get("run") or []]
    deep = {str(name) for name in members.get("deep_learning") or []}
    not_run = {str(name): str(why) for name, why in (members.get("not_run") or {}).items()}
    by_key: dict[str, str] = {}
    for library in ingest.locations_on_scope:
        by_key.setdefault(_application_key(library), library)
    entries: dict[str, Any] = {}
    for name in [*ran, *sorted(not_run)]:
        use = member_use(name) or UNKNOWN_MEMBER_USE
        library = by_key.pop(_application_key(name), None)
        if library is None and _application_key(name).startswith("signalp"):
            library = by_key.pop("signalp", None)  # InterProScan writes SignalP-Euk's matches as library "SignalP"
        entry: dict[str, Any] = {"status": "run" if name in ran else "not_run"}
        if name in not_run:
            entry["why"] = not_run[name]
        entry["deep_learning"] = name in deep
        if name not in ran:
            entry["rows"] = "none: the run did not have this member"
        elif use.kind == _LOCALIZATION:
            entry["rows"] = (
                f"none here: left to the localization annotator ({LOCALIZATION_CARD})"
                if _application_key(name) in {_application_key(m) for m in LOCALIZATION_SOURCE_MEMBERS}
                else NOT_A_LOCALIZATION_SOURCE
            )
        else:
            entry["rows"] = f"domain rows at {use.level_hint}"
            if _application_key(name) in {_application_key(m) for m in ARCHITECTURE_MEMBERS}:
                entry["rows"] += ", and the domain architecture"
        entry["locations_on_scope_proteins"] = ingest.locations_on_scope.get(library, 0) if library else 0
        entry["scope_proteins_matched"] = len(ingest.proteins_on_scope.get(library, ())) if library else 0
        if library and library != name:
            entry["library_in_the_json"] = library
        entries[name] = entry
    for library in sorted(by_key.values()):
        entries[library] = {
            "status": "in the JSON, not in the run's record",
            "locations_on_scope_proteins": ingest.locations_on_scope[library],
            "scope_proteins_matched": len(ingest.proteins_on_scope[library]),
        }
    return entries


@register_annotator
class InterProScanIngest(Annotator):
    """``interproscan_ingest`` (T268, spec §8): the genome-wide InterProScan run of BGC Mining and SMIPS's anchors, as
    evidence rows. Runs no tool: :meth:`describe` streams the run's JSON once (its sha256 is in the cache key) and reads
    SMIPS's table, :meth:`annotate` hands out the rows."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = ()  # reads BGC Mining's files; nothing to verify at pre-flight beyond them
    reads_bgc_mining_tools = (INTERPROSCAN_TOOL,)
    chunk_size = 1_000_000  # a lookup: every protein in one chunk
    cpus_per_chunk = 1

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rows: dict[str, list[dict[str, Any]]] = {}

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        run_dir = context.sample_dir / INTERPROSCAN_DIR
        record = load_interproscan_run(run_dir)
        if record is None:
            raise InterProScanRunMissing(
                f"BGC Mining wrote no genome-wide InterProScan run for this sample ({run_dir} holds no "
                f"*{RUN_MANIFEST_SUFFIX}): there is nothing to ingest. Run BGC Mining with the interproscan tool "
                "(funsuite interproscan, or interproscan in tools.bgc_mining), or leave interproscan_ingest out of the "
                "annotators. BGC Annotate never runs InterProScan (decision 32)."
            )
        problems = interproscan_run_problems(run_dir)
        if problems:
            raise InterProScanRunUnusable(" ".join(problems))
        results = record.get("results") or {}
        json_file = run_dir / RUN_JSON
        recorded_bytes = results.get("json_bytes")
        if isinstance(recorded_bytes, int) and json_file.stat().st_size != recorded_bytes:
            raise InterProScanRunUnusable(
                f"{json_file} holds {json_file.stat().st_size} bytes, the run's record {recorded_bytes}: the JSON was "
                "changed after the run. Re-run interproscan (BGC Mining)."
            )
        ingest = ingest_run(run_dir, record, context.proteins)
        missing = sorted(set(context.proteins) - ingest.keys_found)
        if missing:
            tags = sorted(tag for key in missing for tag in context.proteins[key].locus_tags)
            other = sorted(tag for tag in tags if tag in ingest.run_keys)
            detail = (
                f" ({len(other)} of them are in the run under the same identifier with another sequence, e.g. another "
                f"isoform: {', '.join(other[:10])})"
                if other
                else ""
            )
            raise InterProScanRunUnusable(
                f"{len(tags)} gene(s) of the consolidated BGCs have no result in the genome-wide InterProScan run "
                f"{_tree_path(run_dir, context.sample_dir)}: their translation is not among the run's "
                f"{ingest.results} sequences{detail}: {', '.join(tags[:30])}. This is a BGC Mining defect: re-run "
                "interproscan on this sample's genome (funsuite interproscan / BGC Mining). BGC Annotate never runs "
                "InterProScan (decision 32)."
            )
        report = ConsolidatedSampleReport.model_validate(read_report(context.consolidated_report))
        smips = read_smips(context.sample_dir, report, ingest.run_keys, results.get("tsv_sha256"), context.proteins)
        rows: dict[str, list[dict[str, Any]]] = {}
        for key in context.proteins:
            rows[key] = [*ingest.rows_by_key.get(key, []), *smips.rows_by_key.get(key, [])]
        notes = list(smips.notes)
        if ingest.unknown_libraries:
            notes.append(
                f"InterProScan matches of {', '.join(sorted(ingest.unknown_libraries))}, a member FunSuite's table of "
                "InterProScan 6.0.3.0 does not know, are domain rows at E3"
            )
        with self._lock:
            self._rows = rows
        summary = self._summary(record, ingest, smips, rows, context, run_dir)
        context.log(
            f"{ANNOTATOR}: InterProScan {ingest.version} (InterPro {ingest.interpro_version}) run of "
            f"{summary['run']['proteome_proteins']} proteins, {len(summary['run']['members_run'])} member(s) "
            f"({'with' if summary['run']['deep_learning_members_run'] else 'without'} its deep-learning members); "
            f"{summary['rows']['gene_rows']} gene row(s) on {summary['rows']['genes']} gene(s); SMIPS {smips.status}"
            + (f" ({smips.summary['anchors_in_scope']} anchor(s) of the scope)" if smips.status == "ingested" else "")
        )
        record_file = _record_path(run_dir)
        inputs = [
            *([_tree_path(record_file, context.sample_dir)] if record_file else []),
            _tree_path(json_file, context.sample_dir),
            *smips.inputs,
        ]
        databases = [AnnotationDatabase(name="InterPro", version=ingest.interpro_version, version_source="live")]
        member_data = (record.get("tool_version") or {}).get("member_data") or {}
        databases.extend(
            AnnotationDatabase(name=str(name), version=str(version), version_source="live")
            for name, version in sorted(member_data.items())
            if version
        )
        return AnnotatorDescription(
            tool_version=ingest.version,
            version_source="live",
            databases=tuple(databases),
            parameters={
                "interproscan_json_sha256": ingest.json_sha256,
                "interproscan_tsv_sha256": results.get("tsv_sha256"),
                "proteome_sha256": (record.get("proteome") or {}).get("sha256"),
                "members": {
                    "run": list((record.get("members") or {}).get("run") or []),
                    "not_run": sorted((record.get("members") or {}).get("not_run") or {}),
                },
                "smips": smips.parameters,
                "ingest_version": INGEST_VERSION,
                "architecture_rule": ARCHITECTURE_RULE_TEXT,
                "funsuite_version": FUNSUITE_VERSION,
            },
            command=(),
            inputs=tuple(inputs),
            notes=tuple(notes),
            summary=summary,
        )

    def _summary(
        self,
        record: Mapping[str, Any],
        ingest: _Ingest,
        smips: SmipsReading,
        rows: Mapping[str, list[dict[str, Any]]],
        context: AnnotatorContext,
        run_dir: Path,
    ) -> dict[str, Any]:
        """The run's summary (``metadata.annotator_summaries.interproscan_ingest``): the run and its members, the
        coverage of the scope, the rows per feature type and per member as the tables hold them (once per locus tag that
        carries the protein), and SMIPS's anchors."""
        by_type: dict[str, dict[str, int]] = {}
        by_member: dict[str, int] = {}
        genes_with: dict[str, set[str]] = {}
        for key, protein_rows in rows.items():
            tags = context.proteins[key].locus_tags
            for row in protein_rows:
                entry = by_type.setdefault(row["feature_type"], {"gene_rows": 0, "genes": 0})
                entry["gene_rows"] += len(tags)
                genes_with.setdefault(row["feature_type"], set()).update(tags)
                if row["feature_type"] == "domain":
                    member = row["qualifiers"].get("member") or "?"
                    by_member[member] = by_member.get(member, 0) + len(tags)
        for feature_type, tags in genes_with.items():
            by_type[feature_type]["genes"] = len(tags)
        members = record.get("members") or {}
        parameters = record.get("parameters") or {}
        with_rows = sum(1 for key in context.proteins if ingest.rows_by_key.get(key))
        return {
            "interproscan_version": ingest.version,
            "interpro_version": ingest.interpro_version,
            "run": {
                "record": _tree_path(run_dir, context.sample_dir),
                "proteome_proteins": (record.get("proteome") or {}).get("proteins"),
                "json_results": ingest.results,
                "json_bytes": ingest.json_bytes,
                "largest_result_chars": ingest.largest_result_chars,
                "read": "interproscan.json, streamed one result at a time (the TSV is not read)",
                "skip_deep_learning": bool(parameters.get("skip_deep_learning")),
                "members_run": list(members.get("run") or []),
                "deep_learning_members_run": list(members.get("deep_learning") or []),
            },
            "members": _members(record, ingest),
            "scope": {
                "proteins": len(context.proteins),
                "found_in_the_run": len(ingest.keys_found),
                "with_a_match": len(ingest.keys_with_matches),
                "with_interproscan_rows": with_rows,
                "no_match": len(ingest.keys_found) - len(ingest.keys_with_matches),
                "proteins_of_the_run_outside_the_scope": max(0, ingest.results - len(ingest.keys_found)),
            },
            "rows_by_feature_type": dict(sorted(by_type.items())),
            "domain_rows_by_member": dict(sorted(by_member.items())),
            "rows": {
                "gene_rows": sum(entry["gene_rows"] for entry in by_type.values()),
                "genes": len({tag for tags in genes_with.values() for tag in tags}),
            },
            "smips": smips.summary,
        }

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            return {protein.seq_key: list(self._rows.get(protein.seq_key, [])) for protein in proteins}
