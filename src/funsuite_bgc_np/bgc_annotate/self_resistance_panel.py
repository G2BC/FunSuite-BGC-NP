"""BGC Annotate: the curated fungal self-resistance target panel and the rules that read it (T693, board decision 79; ``docs/bgc_annotate.md`` §33.8).

The panel ``resources/resistance/self_resistance_targets.yaml`` is an INTERPRETATION layer for the rows of ``self_resistance`` (T692), not a detector. The annotator finds a
``self_resistance_candidate`` by the two-allele test (a BUSCO marker in a BGC with a further copy outside every BGC) and the panel then adds to that row, when the gene's
protein belongs to a protein family the panel lists, the configurations documented elsewhere for that family: which compound, which species, what kind of evidence
(``experimental_self_resistance``, ``inferred_from_cluster_content``, ``target_only``) and which primary references. Four rules bind it (T689 D1 = A, T693 items 3 and 4):

* **It never creates a candidate.** A panel match on a gene that is not a ``self_resistance_candidate`` (no second allele, or not a BUSCO marker at all) produces nothing, not
  even a qualifier on a ``bgc_colocation`` row: it is an ordinary gene of that family (a test builds exactly that).
* **It never changes a level.** The row stays at E3 (``level_hint`` is not read here) and ``self_resistance_candidate`` stays in ``never_informs_level``.
* **It never says what THIS cluster's product does.** R3 (the target of this cluster's product) is not computable. A match says *a copy of family X lies in clusters whose products
  are documented inhibitors of X, in these species* (:func:`documented_words`), nothing else.
* **It never needs a new scan.** The protein is assigned to a family from the InterProScan ``domain`` rows of the same BGC Annotate run (``Annotator.reads_rows``, as T680 does):
  a row whose ``qualifiers.interpro`` is an InterPro entry the panel lists, or a Pfam row whose accession the panel lists. The panel lists InterPro FAMILY entries, so a match says
  "the protein belongs to InterPro family X", not "it carries a domain of X". When ``interproscan_ingest`` did not finish in the step run, the rows say ``not_read`` (told apart
  from ``no_match``), never "no match".

This module is pure (the table, its checks, the matching, the qualifiers and the sentence), so reconciliation (T694) and the web can read the panel without importing an annotator.
The CYP51 entries are REFERENCED from ``resources/p450/housekeeping.yaml`` (T278, role ``bgc_self_resistance``), not copied: the panel names the accession, the organism and gene
come from that file at load time, and the loader refuses an accession the file does not hold with that role or a PubMed id the file does not cite.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

from ..annotation_contract import evidence_id_for

ANNOTATOR = "self_resistance"
#: The rule's version: it moves with the matching, the qualifiers or the wording, never with the panel (the panel has its own ``version`` and sha256). 2 (T827): the standing sentence ``PANEL_CLAIM`` no longer says the row sets no role.
RULE_VERSION = "2"
RESOURCE_PACKAGE = "funsuite_bgc_np.resources"
RESOURCE_DIR = "resistance"
TABLE_FILE = "self_resistance_targets.yaml"
VERIFICATION_FILE = "self_resistance_targets.verification.json"
HOUSEKEEPING_DIR = "p450"
HOUSEKEEPING_FILE = "housekeeping.yaml"
#: The annotator whose ``domain`` rows the panel reads (``Annotator.reads_rows``) and the row type it matches.
SOURCE_ANNOTATOR = "interproscan_ingest"
SOURCE_FEATURE_TYPE = "domain"

#: The three kinds of evidence a documented case can have, strongest first.
EVIDENCE_TYPES: tuple[str, ...] = ("experimental_self_resistance", "inferred_from_cluster_content", "target_only")
TEXT_SOURCES: tuple[str, ...] = ("abstract", "full_text")
#: The status of the panel on a candidate row.
MATCHED, NO_MATCH, NOT_READ = "matched", "no_match", "not_read"

#: What a reader of a matched row must not conclude. In every row and every summary; T694 and the web quote it, they do not reword it.
PANEL_CLAIM = (
    "A configuration documented elsewhere: a copy of this protein family lies in a biosynthetic gene cluster whose product is a documented inhibitor of the family. "
    "It does not say that the product of this cluster acts on the family (R3, the target of this cluster's product, is not computable), and it does not raise the candidate's level. The role resistance / immunity it can give the gene (P6) rests on the family, not on this cluster's product."
)
EVIDENCE_WORDS: dict[str, str] = {
    "experimental_self_resistance": "resistance shown experimentally",
    "inferred_from_cluster_content": "inferred from the cluster's content, not tested",
    "target_only": "the compound's target is documented and no cluster copy is",
}

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$")
PMID_PATTERN = re.compile(r"^\d{1,9}$")
INTERPRO_PATTERN = re.compile(r"^IPR\d{6}$")
PFAM_PATTERN = re.compile(r"^PF\d{5}$")
EC_PATTERN = re.compile(r"^\d+\.\d+\.\d+\.\d+$")
UNIPROT_PATTERN = re.compile(r"^[A-Z0-9]{6,10}$")

_TOP_KEYS = {"resource", "version", "curation_status", "claim", "evidence_types", "families", "not_in_panel"}
_FAMILY_KEYS = {"id", "family", "enzyme", "ec", "interpro", "pfam", "cases", "caveats", "target_note", "housekeeping"}
_CASE_KEYS = {"compound", "species", "gene", "evidence_type", "references", "housekeeping_accession"}
_REFERENCE_KEYS = {"doi", "pmid", "first_author", "year", "title", "journal", "supports", "check"}
_CHECK_KEYS = {"text_source", "must_mention"}
_CAVEAT_KEYS = {"text", "references"}
_NOT_IN_PANEL_KEYS = {"target", "compounds", "reason"}


class PanelError(ValueError):
    """The curated panel (or its link to the P450 housekeeping table) breaks its own contract: the message names the entry."""


@dataclass(frozen=True)
class Reference:
    doi: str
    pmid: str
    first_author: str
    year: int
    title: str
    journal: str
    supports: str
    text_source: str
    must_mention: tuple[str, ...]

    def short(self) -> dict[str, Any]:
        """The reference as a row's qualifiers carry it."""
        return {"doi": self.doi, "pmid": self.pmid, "first_author": self.first_author, "year": self.year}


@dataclass(frozen=True)
class Case:
    """One documented configuration: a compound, the species whose cluster carries the copy, the evidence and the references."""

    compound: str
    species: str
    gene: str | None
    evidence_type: str
    references: tuple[Reference, ...]
    housekeeping_accession: str | None = None

    def record(self) -> dict[str, Any]:
        return {
            "compound": self.compound,
            "species": self.species,
            "gene": self.gene,
            "evidence_type": self.evidence_type,
            "evidence_words": EVIDENCE_WORDS[self.evidence_type],
            "references": [reference.short() for reference in self.references],
            **({"housekeeping_accession": self.housekeeping_accession} if self.housekeeping_accession else {}),
        }


@dataclass(frozen=True)
class Caveat:
    text: str
    references: tuple[Reference, ...]


@dataclass(frozen=True)
class Family:
    """One target family of the panel: how a protein is assigned to it and the cases documented for it."""

    id: str
    family: str
    enzyme: str
    ec: tuple[str, ...]
    interpro: tuple[str, ...]
    pfam: tuple[str, ...]
    cases: tuple[Case, ...]
    caveats: tuple[Caveat, ...] = ()
    target_note: str | None = None
    housekeeping: Mapping[str, str] | None = None

    def evidence_types(self) -> list[str]:
        """The distinct evidence types of its cases, strongest first."""
        present = {case.evidence_type for case in self.cases}
        return [kind for kind in EVIDENCE_TYPES if kind in present]

    def references(self) -> list[Reference]:
        """Every reference of its cases, once each (by DOI), in order."""
        seen: dict[str, Reference] = {}
        for case in self.cases:
            for reference in case.references:
                seen.setdefault(reference.doi, reference)
        return list(seen.values())


@dataclass(frozen=True)
class Panel:
    version: str
    curation_status: str
    sha256: str
    families: tuple[Family, ...]
    not_in_panel: tuple[Mapping[str, Any], ...] = ()

    def record(self) -> dict[str, Any]:
        """The panel as a row, a summary and a cache key name it."""
        return {"version": self.version, "sha256": self.sha256, "curation_status": self.curation_status, "rule_version": RULE_VERSION, "families": len(self.families)}

    def all_references(self) -> list[Reference]:
        seen: dict[str, Reference] = {}
        for family in self.families:
            for reference in family.references():
                seen.setdefault(reference.doi, reference)
            for caveat in family.caveats:
                for reference in caveat.references:
                    seen.setdefault(reference.doi, reference)
        return list(seen.values())


@dataclass(frozen=True)
class PanelIndex:
    """The families by the accessions a source row carries, so a protein's rows are read once, not once for each family."""

    by_interpro: Mapping[str, Family]
    by_pfam: Mapping[str, Family]
    order: Mapping[str, int]

    @classmethod
    def of(cls, panel: Panel) -> PanelIndex:
        return cls(
            by_interpro={accession: family for family in panel.families for accession in family.interpro},
            by_pfam={accession: family for family in panel.families for accession in family.pfam},
            order={family.id: position for position, family in enumerate(panel.families)},
        )


# --------------------------------------------------------------------------------------------------------------------
# The table


def _check(condition: bool, where: str, message: str) -> None:
    if not condition:
        raise PanelError(f"{where}: {message}")


def _reference(raw: Mapping[str, Any], where: str) -> Reference:
    _check(set(raw) == _REFERENCE_KEYS, where, f"reference keys {sorted(raw)}")
    doi, pmid = str(raw["doi"]), str(raw["pmid"])
    _check(DOI_PATTERN.match(doi) is not None, where, f"DOI {doi!r} is not well formed")
    _check(PMID_PATTERN.match(pmid) is not None, where, f"PubMed id {pmid!r} is not a PubMed id: a reference without one is not in the panel")
    check = raw["check"]
    _check(isinstance(check, Mapping) and set(check) == _CHECK_KEYS, where, f"check keys {sorted(check) if isinstance(check, Mapping) else check!r}")
    _check(check["text_source"] in TEXT_SOURCES, where, f"check.text_source {check['text_source']!r} is one of {', '.join(TEXT_SOURCES)}")
    terms = check["must_mention"]
    _check(isinstance(terms, list) and len(terms) >= 2 and all(isinstance(t, str) and t.strip() for t in terms), where, "check.must_mention lists at least two terms the reference text must contain")
    for key in ("title", "supports", "first_author", "journal"):
        _check(bool(str(raw[key]).strip()), where, f"{key} is empty")
    return Reference(doi, pmid, str(raw["first_author"]), int(raw["year"]), str(raw["title"]), str(raw["journal"]), str(raw["supports"]), str(check["text_source"]), tuple(str(t) for t in terms))


def housekeeping_text() -> str:
    return resources.files(RESOURCE_PACKAGE).joinpath(HOUSEKEEPING_DIR).joinpath(HOUSEKEEPING_FILE).read_text(encoding="utf-8")


@cache
def load_housekeeping() -> Mapping[str, Any]:
    """``resources/p450/housekeeping.yaml`` (T278), parsed."""
    import yaml

    return yaml.safe_load(housekeeping_text())


def _housekeeping_entry(housekeeping: Mapping[str, Any], spec: Mapping[str, Any], accession: str, where: str) -> Mapping[str, Any]:
    _check(set(spec) == {"class", "role"}, where, "housekeeping is {class, role}")
    references = ((housekeeping.get("classes") or {}).get(spec["class"]) or {}).get("references")
    _check(references is not None, where, f"housekeeping.yaml has no class {spec['class']!r}")
    entry = next((item for item in references if item.get("accession") == accession), None)
    _check(entry is not None, where, f"housekeeping.yaml holds no {spec['class']} entry {accession}")
    _check(entry.get("role") == spec["role"], where, f"housekeeping.yaml entry {accession} has role {entry.get('role')!r}, not {spec['role']!r}")
    return entry


def parse_panel(raw: Mapping[str, Any], sha256: str = "", housekeeping: Mapping[str, Any] | None = None) -> Panel:
    """The panel of a parsed YAML document, every entry checked: no unknown key, an evidence type of the three, accessions of their shapes, at least one case on a family and
    at least one reference (DOI and PubMed id) on a case, no duplicate family, and, for a case that points at the P450 housekeeping table, an accession that table holds with the
    role named and PubMed ids it cites. A DOI or PubMed id that resolves, and a reference text that supports its case, are the maintainer script's checks
    (``build_self_resistance_targets.py``), whose recorded outcome the unit tests read."""
    _check(set(raw) <= _TOP_KEYS and {"resource", "version", "curation_status", "families"} <= set(raw), "panel", f"keys {sorted(raw)}")
    _check(raw["resource"] == "self_resistance_targets", "panel", "resource is not self_resistance_targets")
    _check(raw["curation_status"] in ("proposed", "reviewed"), "panel", "curation_status is proposed or reviewed")
    _check(set(raw.get("evidence_types") or EVIDENCE_TYPES) == set(EVIDENCE_TYPES), "panel", "evidence_types must define exactly the three types")
    families: list[Family] = []
    seen: set[str] = set()
    for item in raw["families"]:
        where = f"family {item.get('id')!r}"
        _check(set(item) <= _FAMILY_KEYS and {"id", "family", "enzyme", "interpro", "cases"} <= set(item), where, f"keys {sorted(item)}")
        _check(item["id"] not in seen, where, "listed twice")
        seen.add(item["id"])
        interpro, pfam, ec = tuple(item["interpro"]), tuple(item.get("pfam") or ()), tuple(item.get("ec") or ())
        _check(len(interpro) >= 1 and all(INTERPRO_PATTERN.match(str(a)) for a in interpro), where, f"InterPro accessions {interpro}: at least one, each IPR + 6 digits")
        _check(all(PFAM_PATTERN.match(str(a)) for a in pfam), where, f"Pfam accessions {pfam}")
        _check(all(EC_PATTERN.match(str(e)) for e in ec), where, f"EC numbers {ec}")
        _check(isinstance(item["cases"], list) and len(item["cases"]) >= 1, where, "no family without a documented case")
        spec = item.get("housekeeping")
        cases: list[Case] = []
        for number, case in enumerate(item["cases"], 1):
            at = f"{where} case {number}"
            _check(set(case) <= _CASE_KEYS and {"compound", "evidence_type", "references"} <= set(case), at, f"keys {sorted(case)}")
            _check(case["evidence_type"] in EVIDENCE_TYPES, at, f"evidence_type {case['evidence_type']!r} is one of {', '.join(EVIDENCE_TYPES)}")
            _check(isinstance(case["references"], list) and len(case["references"]) >= 1, at, "no case without a reference")
            references = tuple(_reference(ref, at) for ref in case["references"])
            accession = case.get("housekeeping_accession")
            species, gene = case.get("species"), case.get("gene")
            if accession is not None:
                _check(spec is not None, at, "housekeeping_accession needs the family's housekeeping {class, role}")
                _check(UNIPROT_PATTERN.match(str(accession)) is not None, at, f"UniProt accession {accession!r}")
                _check(species is None and gene is None, at, "a case that points at housekeeping.yaml takes its organism and gene from it: it names neither")
                entry = _housekeeping_entry(housekeeping if housekeeping is not None else load_housekeeping(), spec, str(accession), at)
                cited = {str(p) for p in entry.get("pubmed") or ()}
                panel_ids = {ref.pmid for ref in references}
                _check(bool(cited) and cited <= panel_ids, at, f"housekeeping.yaml cites PubMed {sorted(cited)} for {accession}; the case's references are {sorted(panel_ids)}")
                species, gene = str(entry["organism"]), str(entry.get("genes") or "") or None
            else:
                _check(isinstance(species, str) and species.strip() != "", at, "a case names its species")
            cases.append(Case(str(case["compound"]), str(species), gene, str(case["evidence_type"]), references, str(accession) if accession else None))
        for c in item.get("caveats") or ():
            _check(set(c) <= _CAVEAT_KEYS and "text" in c, where, f"caveat keys {sorted(c)}")
        caveats = tuple(Caveat(str(c["text"]), tuple(_reference(ref, f"{where} caveat") for ref in c.get("references") or ())) for c in item.get("caveats") or ())
        families.append(Family(str(item["id"]), str(item["family"]), str(item["enzyme"]), ec, interpro, pfam, tuple(cases), caveats, item.get("target_note"), spec))
    not_in_panel = tuple(raw.get("not_in_panel") or ())
    for entry in not_in_panel:
        _check(set(entry) == _NOT_IN_PANEL_KEYS and bool(str(entry["reason"]).strip()), "not_in_panel", f"entry keys {sorted(entry)}: a target, its compounds and why it is not here")
    _check(len({f.family for f in families}) == len(families), "panel", "two families share the words of target_family")
    return Panel(str(raw["version"]), str(raw["curation_status"]), sha256, tuple(families), not_in_panel)


@cache
def table_text() -> str:
    return resources.files(RESOURCE_PACKAGE).joinpath(RESOURCE_DIR).joinpath(TABLE_FILE).read_text(encoding="utf-8")


def table_sha256() -> str:
    return hashlib.sha256(table_text().encode("utf-8")).hexdigest()


@cache
def load_panel() -> Panel:
    """``resources/resistance/self_resistance_targets.yaml``, parsed and checked (and its link to ``resources/p450/housekeeping.yaml`` resolved)."""
    import yaml

    return parse_panel(yaml.safe_load(table_text()), table_sha256())


@cache
def load_verification() -> Mapping[str, Any]:
    """The record the maintainer script wrote of its last check of the panel (``self_resistance_targets.verification.json``)."""
    return json.loads(resources.files(RESOURCE_PACKAGE).joinpath(RESOURCE_DIR).joinpath(VERIFICATION_FILE).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------------------------------------
# Matching the domain rows of one protein


@dataclass(frozen=True)
class Basis:
    """Why a protein is in a family: the accession that matched and the source rows (by signature) that carried it."""

    accession: str
    kind: str  # interpro_family | pfam
    signatures: tuple[str, ...]
    rows: tuple[Mapping[str, Any], ...] = field(compare=False, default=())


@dataclass(frozen=True)
class Match:
    family: Family
    basis: tuple[Basis, ...]


def source_evidence_id(seq_key: str, row: Mapping[str, Any]) -> str:
    """The evidence id of a source row, from its fields (the row dicts the runner hands over carry no id; spec §3.1)."""
    return evidence_id_for(
        annotator=SOURCE_ANNOTATOR,
        subject=seq_key,
        feature_type=str(row.get("feature_type")),
        feature_id=str(row.get("feature_id")),
        q_start=row.get("q_start"),
        q_end=row.get("q_end"),
        tool_version=str(row.get("tool_version")),
        db_version=row.get("db_version"),
    )


def protein_matches(index: PanelIndex, rows_read: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]], seq_key: str) -> list[Match]:
    """The families of the panel one protein belongs to, from the ``domain`` rows of ``interproscan_ingest`` (``AnnotatorContext.rows``: annotator -> sequence key -> rows):
    a row whose ``qualifiers.interpro`` is a listed InterPro entry, or a Pfam row whose accession is listed. In the panel's order."""
    found: dict[tuple[str, str, str], list[Mapping[str, Any]]] = {}
    families: dict[str, Family] = {}
    for row in rows_read.get(SOURCE_ANNOTATOR, {}).get(seq_key, ()) or ():
        if row.get("feature_type") != SOURCE_FEATURE_TYPE:
            continue
        qualifiers = row.get("qualifiers") or {}
        entry = qualifiers.get("interpro")
        family = index.by_interpro.get(str(entry)) if entry else None
        if family is not None:
            found.setdefault((family.id, "interpro_family", str(entry)), []).append(row)
            families[family.id] = family
        if qualifiers.get("member") == "Pfam":
            family = index.by_pfam.get(str(row.get("feature_id")))
            if family is not None:
                found.setdefault((family.id, "pfam", str(row.get("feature_id"))), []).append(row)
                families[family.id] = family
    matches = []
    for family_id in sorted(families, key=index.order.__getitem__):
        basis = tuple(
            Basis(accession, kind, tuple(sorted({str(r.get("feature_id")) for r in rows})), tuple(rows))
            for (fid, kind, accession), rows in sorted(found.items())
            if fid == family_id
        )
        matches.append(Match(families[family_id], basis))
    return matches


def match_facts(matches: Iterable[Match], seq_key: str) -> list[dict[str, Any]]:
    """What a match rests on, for the reading key: the family and the accessions and source rows' ids."""
    return [
        {"family": m.family.id, "basis": [[b.accession, b.kind, sorted(source_evidence_id(seq_key, row) for row in b.rows)] for b in m.basis]}
        for m in matches
    ]


def facts_sha256(facts: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(facts, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------------------------------------------------
# The qualifiers and the sentence


def binomial(species: str) -> str:
    """The genus and species of an organism string (UniProt's carries the strain: ``Aspergillus nomiae NRRL (strain ...)``)."""
    return " ".join(species.split()[:2])


def documented_words(family: Family) -> str:
    """The one sentence a view may quote: the configuration documented elsewhere, never a mode of action of this cluster."""
    parts = [f"{case.compound} ({binomial(case.species)}; {EVIDENCE_WORDS[case.evidence_type]})" for case in family.cases]
    listed = "; ".join(parts)
    return (
        f"A configuration documented elsewhere: a copy of {family.family} in the cluster of {listed}. "
        f"It does not say that the product of this cluster acts on {family.family}."
    )


def match_record(match: Match) -> dict[str, Any]:
    """One matched family as a row's ``target_matches`` carries it."""
    family = match.family
    record: dict[str, Any] = {
        "target_family": family.family,
        "target_family_id": family.id,
        "target_enzyme": family.enzyme,
        "target_ec": list(family.ec),
        "documented_compounds": list(dict.fromkeys(case.compound for case in family.cases)),
        "documented_species": list(dict.fromkeys(case.species for case in family.cases)),
        "evidence_type": family.evidence_types()[0],
        "evidence_types": family.evidence_types(),
        "documented_cases": [case.record() for case in family.cases],
        "references": [reference.short() for reference in family.references()],
        "match_basis": [{"accession": b.accession, "kind": b.kind, "signatures": list(b.signatures)} for b in match.basis],
        "documented_words": documented_words(family),
    }
    if family.target_note:
        record["target_note"] = family.target_note
    if family.caveats:
        record["caveats"] = [{"text": c.text, "references": [r.short() for r in c.references]} for c in family.caveats]
    return record


def row_qualifiers(panel: Panel, matches: Sequence[Match] | None, seq_key: str, *, rows_read: bool) -> dict[str, Any]:
    """The qualifiers the panel adds to a ``self_resistance_candidate`` row. ``rows_read`` false (``interproscan_ingest`` did not finish in this step run): ``not_read``, with the
    reason. Otherwise ``no_match`` or ``matched``, the first family's fields at the top level (``target_family`` ...), ``target_matches`` the full records and ``target_family_matches`` the count."""
    base: dict[str, Any] = {"target_panel_version": panel.version, "target_panel_sha256": panel.sha256, "target_panel_rule_version": RULE_VERSION}
    if not rows_read:
        return {
            **base,
            "target_panel_status": NOT_READ,
            "target_panel_reason": f"{SOURCE_ANNOTATOR} did not finish in this BGC Annotate run, so the InterPro entries the panel matches by were not read; this is not a finding of no match",
        }
    if not matches:
        return {**base, "target_panel_status": NO_MATCH, "target_family_matches": 0}
    records = [match_record(match) for match in matches]
    first = records[0]
    return {
        **base,
        "target_panel_status": MATCHED,
        "target_panel_claim": PANEL_CLAIM,
        "target_family_matches": len(records),
        **first,
        "target_matches": records,
    }


def panel_summary(panel: Panel, *, rows_read: bool, matched: Mapping[str, int], candidates: int) -> dict[str, Any]:
    """The panel's part of the annotator's summary."""
    return {
        **panel.record(),
        "status": "applied" if rows_read else NOT_READ,
        "source": SOURCE_ANNOTATOR,
        "claim": PANEL_CLAIM,
        "candidates": candidates,
        "candidates_with_a_family": sum(matched.values()),
        "by_family": dict(sorted(matched.items())),
        **({} if rows_read else {"reason": f"{SOURCE_ANNOTATOR} did not finish in this BGC Annotate run: the panel was not applied (this is not a finding of no match)"}),
    }
