"""The join of Chemical Structure and BGC Annotate: the structure of record of each BGC (T602, board decision 68 D-C1 and D-C2).

**Why a join.** The curated match is decided in BGC Annotate (``bgc_annotate/curated_match.py``, T598 to T601) and Chemical Structure predicts structures beside it
(decision 30: the two start after BGC Mining and run side by side, and Chemical Structure never reads BGC Annotate). The user's decision of 2026-10-31 ("join after both")
keeps both unchanged and adds one step that runs when **both** have ended: ``funsuite curated-join`` reads the two reports and writes
``chemical_structure/structure_of_record.json`` (:class:`~funsuite_bgc_np.consolidation.models.StructureOfRecordReport`) and the benchmark ``curated_vs_predicted.tsv``.
Chemical Structure's own report is never opened for writing, so it is byte for byte what Chemical Structure wrote (its prediction is the benchmark). Chemical Classification and
Bioactivity & Properties wait for the join and read it (:func:`superseded_by_curated`): the predicted scaffold of a curated BGC is classified locally as a benchmark and is never
sent to an external service (D-C1: ClassyFire and Deep-PK). The server's merge puts each entry into the dataset (``structure_prediction.structure_of_record`` ...).

**The basis of a BGC** (:func:`decide_structure_of_record`; ``funsuite-heuristic:structure-of-record``, rule version ``TOOL_DEFAULTS["curated_join"]["rule_version"]``):

* ``curated``: the BGC's best curated match record is S1 (``claim`` ``curated_compound_set``) and at least one compound of the records of that label has a structure. The curated
  structures (:class:`~funsuite_bgc_np.consolidation.models.CuratedStructure`, ``structure_origin`` ``curated:<structure_source>:<accession>``) are the chemistry of record; the
  prediction is ``superseded_by_curated``.
* ``curated_analogue`` (D-C2 A): the best record is S2 with the claim ``curated_analogue``: the reference compound as an analogue, not claimed identical. If ``TOOL_DEFAULTS["curated_match"]
  ["s2_claim"]`` is ``analog_of`` (the reversion D-C2 names when T607 measures S2 precision under 0.80) the record's claim is ``analog_of`` and the basis is the prediction's.
* ``predicted`` / ``none``: any other BGC keeps Chemical Structure's structure (``predicted``) or has none (``none``), with the reason: no curated match was looked up, no record, an S3 or S4
  record (names and classes, no structure), or an S1 / S2 record whose compounds have no structure (the compound names are listed; a structure is never made up).

**Curated module substrates** (:func:`curated_substrate_calls`; ``funsuite-heuristic:curated-module-substrates``): for an S1 or S2 NRPS record (S3 stores no module) whose MIBiG A domains,
in module order and each on its mapped gene, are the predicted A domains in number and gene order, each predicted A domain gets MIBiG's substrates as a ``curated:mibig`` call, ``score_type``
``curated``, rank 1. They are recorded beside the predictor calls, never among them (the prediction is the benchmark), and any difference of architecture gives no call and says why.

**The benchmark** (:func:`benchmark_rows`, ``curated_vs_predicted.tsv``): for every BGC that has both a predicted structure and a curated one, the formula agreement, the skeleton agreement
(RDKit's generic Murcko scaffold) and the Morgan fingerprint Tanimoto of the pair (``TOOL_DEFAULTS["curated_bgc"]["compound_morgan_radius"]`` / ``["compound_morgan_bits"]``, the one fingerprint of every
structure comparison). A fragment (a wildcard atom) is listed and not measured. No threshold is claimed: it is a free validation of the structure engine, one row per curated compound.
"""

from __future__ import annotations

import csv
import hashlib
from . import provenance
from .results_layout import locate, write_path
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .consolidation.models import (
    BgcAnnotateReport,
    BgcAnnotationSummary,
    ChemicalStructureReport,
    CuratedArchitecture,
    CuratedMatchCompound,
    CuratedMatchRecord,
    CuratedStructure,
    CuratedSubstrateCall,
    MibigClassOfRecord,
    StructureOfRecord,
    StructureOfRecordEntry,
    StructureOfRecordReport,
    TierAStructurePrediction,
)
from .curated_reassembly import Runner, reassemble as reassemble_entries, subprocess_runner
from .defaults import TOOL_DEFAULTS
from .structure_completeness import count_wildcard_atoms
from .structure_drawing import StructureDrawingError, StructureDrawingUnavailable, draw_smiles_svg, drawing_method
from .step_reports import (
    BGC_ANNOTATE_REPORT,
    BGC_MINING_REPORT,
    CHEMICAL_STRUCTURE_REPORT,
    CURATED_VS_PREDICTED_TABLE,
    STRUCTURE_OF_RECORD_REPORT,
    ReportInputError,
)

METHOD = "funsuite-heuristic:structure-of-record"
CLASS_METHOD = "funsuite-heuristic:mibig-biosynthesis-class"
SUBSTRATE_METHOD = "funsuite-heuristic:curated-module-substrates"
ARCHITECTURE_METHOD = "funsuite-heuristic:curated-module-architecture"

#: The columns of ``curated_vs_predicted.tsv``.
BENCHMARK_COLUMNS: tuple[str, ...] = (
    "sample_id",
    "bgc_id",
    "record_id",
    "basis",
    "structure_route",
    "predicted_smiles",
    "predicted_completeness",
    "predicted_formula",
    "curated_compound",
    "curated_structure_origin",
    "curated_smiles",
    "curated_formula",
    "formula_agreement",
    "skeleton_agreement",
    "tanimoto_morgan",
    "note",
)

#: The database prefix of a compound source (``mibig:BGC0003307``) that goes with each ``structure_source`` of a curated compound.
_SOURCE_PREFIX = {"mibig": "mibig:", "mibig_retired": "mibig_retired:", "pubchem_name": "funbgcs:"}


class StaleJoinError(ReportInputError):
    """``structure_of_record.json`` was made from other reports than the ones in the tree now (T602): it is not read; ``funsuite curated-join`` writes it again."""


def file_sha256(path: Path) -> str:
    """The sha256 of a file's bytes."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------------------------------------------------------------
# The decision
# ---------------------------------------------------------------------------------------------------------------------


def _origin(compound: CuratedMatchCompound) -> str:
    """``curated:<structure_source>:<accession>``: the entry the structure comes with (the source whose database matches ``structure_source``, else the compound's first)."""
    prefix = _SOURCE_PREFIX.get(compound.structure_source)
    sources = list(compound.sources)
    chosen = next((s for s in sources if prefix and s.startswith(prefix)), sources[0] if sources else None)
    accession = chosen.split(":", 1)[1] if chosen and ":" in chosen else (chosen or "unknown")
    return f"curated:{compound.structure_source}:{accession}"


def _records_of(summary: BgcAnnotationSummary) -> list[CuratedMatchRecord]:
    """The curated match records of a BGC's BGC-level rows (best first), else the summary's best record alone (a summary kept without its rows holds only a thin copy)."""
    rows = [row for row in summary.context_rows.values() if row.feature_type == "curated_match"]
    records = [CuratedMatchRecord.model_validate(row.qualifiers["record"]) for row in rows if isinstance(row.qualifiers.get("record"), dict)]
    records.sort(key=lambda r: (r.label, r.record_id))
    best = summary.curated_match.best if summary.curated_match is not None else None
    if best is not None and all(r.record_id != best.record_id for r in records):
        records.insert(0, best)
    return records


def curated_structures_of(records: Iterable[CuratedMatchRecord], label: str) -> tuple[list[CuratedStructure], list[str]]:
    """``(structures, names)`` of the compounds of the records of ``label`` (S1 or S2): the structured ones, de-duplicated by compound key (one compound named by two records is one structure),
    and every compound's name (structured or not, in order)."""
    structures: list[CuratedStructure] = []
    names: list[str] = []
    seen: set[str] = set()
    for record in records:
        if record.label != label or record.claim not in ("curated_compound_set", "curated_analogue"):
            continue
        for compound in record.compounds:
            if compound.key in seen:
                continue
            seen.add(compound.key)
            names.append(compound.name)
            if compound.smiles and compound.smiles.strip():
                structures.append(
                    CuratedStructure(
                        key=compound.key,
                        name=compound.name,
                        inchikey=compound.inchikey,
                        smiles=compound.smiles.strip(),
                        formula=compound.formula,
                        mass=compound.mass,
                        structure_source=compound.structure_source,
                        structure_origin=_origin(compound),
                        sources=list(compound.sources),
                        record_id=record.record_id,
                        label=record.label,  # type: ignore[arg-type]
                        claim=record.claim,  # type: ignore[arg-type]
                        structure_conflict=compound.structure_conflict,
                        stereo_discrepancy=compound.stereo_discrepancy,
                        curated_classes=list(compound.classes),
                        bioactivities=[b.model_copy(deep=True) for b in compound.bioactivities],
                        evidence=[e.model_copy(deep=True) for e in compound.evidence],
                    )
                )
    return structures, names


def _fallback(prediction: TierAStructurePrediction | None, why: str, **record: Any) -> StructureOfRecord:
    """The basis a BGC without a curated structure has: Chemical Structure's structure, or none."""
    has = bool(prediction and (prediction.predicted_structure_smiles or "").strip())
    return StructureOfRecord(
        basis="predicted" if has else "none",
        reason=why + (" The structure of record is Chemical Structure's prediction." if has else " Chemical Structure predicted no structure either."),
        method=METHOD,
        **record,
    )


def decide_structure_of_record(
    prediction: TierAStructurePrediction | None, summary: BgcAnnotationSummary | None
) -> tuple[StructureOfRecord, list[CuratedStructure], CuratedMatchRecord | None]:
    """The structure of record of one BGC, its curated structures and the record they come from (``None`` unless the basis is curated).

    ``prediction`` is Chemical Structure's record of the BGC (``None``: it has none) and ``summary`` BGC Annotate's summary of it (``None``: it has none). Nothing is searched or made up: a
    BGC that BGC Annotate did not search has NO statement about curated chemistry (decision 52), and the reason says so.
    """
    if summary is None:
        return _fallback(prediction, "BGC Annotate holds no summary of this BGC, so no curated match was decided."), [], None
    lookup = summary.curated_match_lookup
    if lookup is None:
        return _fallback(prediction, "BGC Annotate recorded no curated-match lookup for this BGC (a report written before it)."), [], None
    if lookup.state != "searched":
        return _fallback(prediction, f"The curated match was not looked up for this BGC: {lookup.reason}."), [], None
    match = summary.curated_match
    if match is None or match.label is None or match.best is None:
        return _fallback(prediction, "The curated match found no reference that pairs two genes of this BGC."), [], None
    records = _records_of(summary)
    # the summary's own copy of the best record is thin (no facts); the BGC-level row holds the whole record
    best = next((r for r in records if r.record_id == match.best.record_id), match.best)
    names_all = [c.name for r in records if r.label == best.label for c in r.compounds]
    base = {"record_id": best.record_id, "label": best.label, "claim": best.claim}
    if best.label not in ("S1", "S2"):
        what = "names and classes only" if best.label == "S3" else "nothing"
        return _fallback(prediction, f"The best curated match is {best.label} ({best.label_name}, claim {best.claim}): it stores {what}, not a structure.", **base), [], None
    if best.claim not in ("curated_compound_set", "curated_analogue"):
        return (
            _fallback(prediction, f"The best curated match is {best.label} with the claim {best.claim} (D-C2's reversion): no curated structure replaces the prediction.", **base),
            [],
            None,
        )
    structures, names = curated_structures_of(records, best.label)
    if not structures:
        listed = f" ({', '.join(dict.fromkeys(names or names_all))})" if (names or names_all) else ""
        return (
            _fallback(
                prediction,
                f"The best curated match is {best.label} but none of its compounds{listed} has a structure (T597 found none for it), so no curated structure replaces the prediction.",
                compound_names=list(dict.fromkeys(names)),
                **base,
            ),
            [],
            None,
        )
    basis = "curated" if best.label == "S1" else "curated_analogue"
    claim_words = (
        "the curated compound set of the same cluster (D-C1)"
        if basis == "curated"
        else "the reference compound of an orthologous cluster, an analogue and not claimed identical (D-C2)"
    )
    return (
        StructureOfRecord(
            basis=basis,
            reason=f"The best curated match is {best.label} ({best.label_name}): the structure of record is {claim_words}; Chemical Structure's prediction is kept as a benchmark.",
            compound_names=list(dict.fromkeys(names)),
            compound_keys=[s.key for s in structures],
            structure_origins=list(dict.fromkeys(s.structure_origin for s in structures)),
            method=METHOD,
            **base,
        ),
        structures,
        best,
    )


# ---------------------------------------------------------------------------------------------------------------------
# The class of the curated donor (T603)
# ---------------------------------------------------------------------------------------------------------------------


def class_label(entry: dict[str, Any]) -> str | None:
    """``class:subclass`` (``class`` alone where MIBiG records no subclass) of one ``biosynthesis.classes`` item, as MIBiG wrote it; ``None`` for an item with no class."""
    name = str(entry.get("class") or "").strip()
    if not name:
        return None
    sub = str(entry.get("subclass") or "").strip()
    return f"{name}:{sub}" if sub else name


def mibig_class_of_record(summary: BgcAnnotationSummary | None) -> MibigClassOfRecord:
    """The ``mibig_chemical_class`` of a BGC (T603, board decision 68): the ``biosynthesis.classes`` of the MIBiG entry of its best curated match record, when that record is S1 or S2.

    Empty, with the reason, when BGC Annotate holds no summary or looked nothing up, the match found no record, the best record is S3 or S4 (it is not the same cluster), the record has no MIBiG entry
    (FunBGCs only: FunBGCs records no class) or the entry records none. KnownClusterBlast's ``cluster_type`` is never used here (Chemical Classification keeps it as ``kcb_cluster_type``)."""

    def none(reason: str, record: CuratedMatchRecord | None = None) -> MibigClassOfRecord:
        return MibigClassOfRecord(
            reason=reason, label=record.label if record is not None else None, record_id=record.record_id if record is not None else None, method=CLASS_METHOD
        )

    if summary is None:
        return none("BGC Annotate holds no summary of this BGC, so no curated donor is known.")
    lookup = summary.curated_match_lookup
    if lookup is None:
        return none("BGC Annotate recorded no curated-match lookup for this BGC (a report written before it).")
    if lookup.state != "searched":
        return none(f"The curated match was not looked up for this BGC: {lookup.reason}.")
    match = summary.curated_match
    if match is None or match.label is None or match.best is None:
        return none("The curated match found no reference that pairs two genes of this BGC.")
    records = _records_of(summary)
    best = next((r for r in records if r.record_id == match.best.record_id), match.best)
    if best.label not in ("S1", "S2"):
        return none(f"The best curated match is {best.label} ({best.label_name}): only an S1 or S2 donor gives MIBiG's class (decision 68), so the class is left empty.", best)
    if best.mibig is None:
        return none("The curated donor has no MIBiG entry (FunBGCs only), and FunBGCs records no biosynthetic class.", best)
    bio = best.facts.biosynthesis if best.facts is not None else None
    if bio is None:
        return none(f"The curated record of {best.mibig} stores no biosynthesis section.", best)
    labels = list(dict.fromkeys(label for label in (class_label(c) for c in bio.classes) if label))
    if not labels:
        return none(f"The MIBiG entry {bio.entry} records no biosynthesis class.", best)
    return MibigClassOfRecord(classes=labels, entry=bio.entry, label=best.label, record_id=best.record_id, method=CLASS_METHOD)


# ---------------------------------------------------------------------------------------------------------------------
# Curated module substrates
# ---------------------------------------------------------------------------------------------------------------------


def _predicted_a_domains(prediction: TierAStructurePrediction) -> list[Any] | None:
    """The A domains of the prediction in protein order, genes in the order of their first domain; ``None`` when a strand is not recorded (the order along the protein is then unknown)."""
    domains = [d for d in prediction.a_domains if d.domain_type == "A"]
    if any(d.strand not in (1, -1) for d in domains):
        return None
    genes: dict[str, list[Any]] = {}
    for d in domains:
        genes.setdefault(d.locus_tag, []).append(d)
    ordered: list[Any] = []
    for members in genes.values():
        ordered.extend(sorted(members, key=lambda d: d.start if d.strand == 1 else -d.start))
    return ordered


def curated_substrate_calls(prediction: TierAStructurePrediction | None, record: CuratedMatchRecord | None) -> tuple[list[CuratedSubstrateCall], CuratedArchitecture | None]:
    """The curated substrate calls of a record's MIBiG A domains for the predicted A domains, and the architecture check that decides them.

    ``(calls, None)`` when there is nothing to compare (no prediction A domain, no module record); otherwise the architecture says ``matched`` and why. The rule is conservative: the curated
    A domains of the active modules, in module order, each on its mapped gene, must be the predicted A domains in number and in gene order (the genes in the order of their first domain; the
    domains of one gene in protein order), else no substrate is transferred.
    """
    if prediction is None or record is None or record.facts is None or record.facts.biosynthesis is None:
        return [], None
    bio = record.facts.biosynthesis
    curated: list[tuple[str | None, Any]] = []
    for module in bio.modules:
        if module.active is False:
            continue
        for domain in module.domains:
            if domain.kind == "a_domain" and domain.active is not False:
                curated.append((module.name, domain))
    predicted = _predicted_a_domains(prediction)
    if not curated or not [d for d in prediction.a_domains if d.domain_type == "A"]:
        return [], None

    def made(matched: bool, reason: str) -> CuratedArchitecture:
        return CuratedArchitecture(
            entry=bio.entry, matched=matched, reason=reason, curated_a_domains=len(curated),
            predicted_a_domains=len([d for d in prediction.a_domains if d.domain_type == "A"]), method=ARCHITECTURE_METHOD,
        )

    if predicted is None:
        return [], made(False, "A strand of a predicted A domain is not recorded, so their order along the protein is unknown.")
    if any(d.gene is None or not d.gene.mapped or not d.gene.query_locus for _, d in curated):
        return [], made(False, "A curated A domain is on a gene the match does not map to a gene of the BGC.")
    curated_loci = [d.gene.query_locus for _, d in curated if d.gene is not None]
    predicted_loci = [d.locus_tag for d in predicted]
    if curated_loci != predicted_loci:
        return [], made(
            False,
            f"The curated module architecture is {len(curated_loci)} A domain(s) on {len(set(curated_loci))} gene(s) ({', '.join(dict.fromkeys(curated_loci))}); "
            f"the prediction has {len(predicted_loci)} on {len(set(predicted_loci))} ({', '.join(dict.fromkeys(predicted_loci))}): no curated substrate is transferred.",
        )
    calls: list[CuratedSubstrateCall] = []
    for (module_name, domain), predicted_domain in zip(curated, predicted, strict=True):
        if not domain.substrates:
            continue
        calls.append(
            CuratedSubstrateCall(
                domain_id=predicted_domain.domain_id,
                locus_tag=predicted_domain.locus_tag,
                module=module_name,
                substrate=str(domain.substrates[0].get("name") or ""),
                substrates=[dict(s) for s in domain.substrates],
                entry=bio.entry,
                evidence_methods=list(dict.fromkeys(e.method for e in domain.evidence if e.method)),
                method=SUBSTRATE_METHOD,
            )
        )
    return calls, made(True, f"The {len(curated)} curated A domain(s) are the predicted A domains in number and gene order.")


# ---------------------------------------------------------------------------------------------------------------------
# The join
# ---------------------------------------------------------------------------------------------------------------------


def build_join(
    structure_report_path: Path,
    annotate_report_path: Path,
    *,
    sample_id: str | None = None,
    created_at: str | None = None,
) -> tuple[StructureOfRecordReport, ChemicalStructureReport]:
    """Join the two reports: one :class:`StructureOfRecordEntry` per BGC of Chemical Structure's report. Raises :class:`ReportInputError` when a report cannot be read as its contract."""
    try:
        structure = ChemicalStructureReport.model_validate_json(Path(structure_report_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReportInputError(f"Cannot read {structure_report_path} as a Chemical Structure report: {exc}") from exc
    try:
        annotate = BgcAnnotateReport.model_validate_json(Path(annotate_report_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReportInputError(f"Cannot read {annotate_report_path} as a BGC Annotate report: {exc}") from exc
    summaries = {b.bgc_id: b for b in annotate.bgcs}
    entries: list[StructureOfRecordEntry] = []
    for prediction in structure.predictions:
        of_record, structures, record = decide_structure_of_record(prediction, summaries.get(prediction.bgc_id))
        calls, architecture = curated_substrate_calls(prediction, record)
        entries.append(
            StructureOfRecordEntry(
                bgc_id=prediction.bgc_id,
                structure_of_record=of_record,
                curated_structures=structures,
                superseded_by_curated=of_record.basis in ("curated", "curated_analogue"),
                curated_substrate_calls=calls,
                curated_architecture=architecture,
                mibig_class=mibig_class_of_record(summaries.get(prediction.bgc_id)),
            )
        )
    counts = {basis: sum(1 for e in entries if e.structure_of_record.basis == basis) for basis in ("curated", "curated_analogue", "predicted", "none")}
    report = StructureOfRecordReport(
        sample_id=sample_id or structure.sample_id,
        created_at=created_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        structure_report_sha256=file_sha256(structure_report_path),
        annotate_report_sha256=file_sha256(annotate_report_path),
        entries=entries,
        counts=counts,
        rule_version=str(TOOL_DEFAULTS["curated_join"]["rule_version"]),
        method=METHOD,
        metadata=provenance.step_record(),  # T651: the code that wrote this report
    )
    return report, structure


# ---------------------------------------------------------------------------------------------------------------------
# The benchmark
# ---------------------------------------------------------------------------------------------------------------------


def _rdkit() -> Any:
    try:
        from rdkit import Chem, DataStructs, rdBase  # noqa: F401
        from rdkit.Chem import rdFingerprintGenerator, rdMolDescriptors
        from rdkit.Chem.Scaffolds import MurckoScaffold
    except ImportError as exc:  # pragma: no cover - the root environment declares rdkit
        raise RuntimeError(
            "curated-join compares structures with RDKit, which is not installed in this environment: install the root environment (environment.yml) with `funsuite setup`."
        ) from exc
    return Chem, DataStructs, rdFingerprintGenerator, rdMolDescriptors, MurckoScaffold


def _generic_scaffold(mol: Any, Chem: Any, MurckoScaffold: Any) -> str | None:
    try:
        scaffold = MurckoScaffold.GetScaffoldForMol(mol)
        return Chem.MolToSmiles(MurckoScaffold.MakeScaffoldGeneric(scaffold)) if scaffold.GetNumAtoms() else None
    except Exception:  # RDKit raises a bare exception for a molecule it cannot reduce
        return None


def benchmark_rows(report: StructureOfRecordReport, structure: ChemicalStructureReport) -> list[tuple[str, ...]]:
    """The rows of ``curated_vs_predicted.tsv``: one per BGC with a predicted structure and per curated structure of its record, in the BGC order of the report.

    The formula and the skeleton are agreements of the two structures (``true`` / ``false``), the fingerprint is the Morgan fingerprint of the radius and length of
    ``TOOL_DEFAULTS["curated_bgc"]`` and ``tanimoto_morgan`` its Tanimoto similarity (three decimals). A predicted structure that is a fragment (a wildcard atom) is listed with its
    note and no measure; a SMILES RDKit cannot parse is listed with the note and no measure (never dropped).
    """
    by_bgc = {p.bgc_id: p for p in structure.predictions}
    radius = int(TOOL_DEFAULTS["curated_bgc"]["compound_morgan_radius"])
    bits = int(TOOL_DEFAULTS["curated_bgc"]["compound_morgan_bits"])
    Chem, DataStructs, rdFingerprintGenerator, rdMolDescriptors, MurckoScaffold = _rdkit()
    generator = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=bits)
    rows: list[tuple[str, ...]] = []
    for entry in report.entries:
        prediction = by_bgc[entry.bgc_id]
        smiles = (prediction.predicted_structure_smiles or "").strip()
        if not entry.curated_structures or not smiles:
            continue
        fragment = prediction.structure_completeness is not None and prediction.structure_completeness.status == "partial"
        pred_mol = Chem.MolFromSmiles(smiles)
        pred_formula = rdMolDescriptors.CalcMolFormula(pred_mol) if pred_mol is not None else ""
        for structure_of_record in entry.curated_structures:
            cur_mol = Chem.MolFromSmiles(structure_of_record.smiles)
            cur_formula = structure_of_record.formula or (rdMolDescriptors.CalcMolFormula(cur_mol) if cur_mol is not None else "")
            note, agree_formula, agree_skeleton, tanimoto = "", "", "", ""
            if fragment:
                note = "the predicted structure is a fragment (a wildcard atom): not measured"
            elif pred_mol is None or cur_mol is None:
                note = "a SMILES RDKit cannot parse: not measured"
            else:
                agree_formula = str(pred_formula == cur_formula).lower()
                a, b = _generic_scaffold(pred_mol, Chem, MurckoScaffold), _generic_scaffold(cur_mol, Chem, MurckoScaffold)
                agree_skeleton = "" if a is None or b is None else str(a == b).lower()
                fp_a, fp_b = generator.GetFingerprint(pred_mol), generator.GetFingerprint(cur_mol)
                tanimoto = f"{DataStructs.TanimotoSimilarity(fp_a, fp_b):.3f}"
            rows.append(
                (
                    report.sample_id,
                    entry.bgc_id,
                    structure_of_record.record_id,
                    entry.structure_of_record.basis,
                    str(prediction.structure_route or ""),
                    smiles,
                    "partial" if fragment else "complete",
                    pred_formula,
                    structure_of_record.name,
                    structure_of_record.structure_origin,
                    structure_of_record.smiles,
                    cur_formula,
                    agree_formula,
                    agree_skeleton,
                    tanimoto,
                    note,
                )
            )
    return rows


def write_benchmark(rows: Sequence[Sequence[str]], output_file: Path) -> int:
    """Write the benchmark table (``BENCHMARK_COLUMNS``, then the rows; tab-separated, ``\\n`` ends); the number of rows."""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(BENCHMARK_COLUMNS)
        writer.writerows(rows)
    return len(rows)


#: The folder of the curated drawings, beside the join's report (``chemical_structure/curated_structures/<sha256 of the SMILES>.svg``, T618).
CURATED_DRAWINGS_DIR_NAME = "curated_structures"

#: Why a curated structure with a wildcard atom is not drawn (T113: a fragment is not a compound).
WILDCARD_NOT_DRAWN = "the SMILES has a wildcard atom, so it is a fragment and not a compound (T113): it is listed as text and nothing is drawn"


def draw_curated_structures(report: StructureOfRecordReport, report_path: Path) -> tuple[int, int]:
    """Draw each distinct curated SMILES once with PIKAChU (T618) and record the file on every structure that has it; ``(drawn, not drawn)`` structures.

    PIKAChU's ``svg_from_smiles`` draws (:func:`~funsuite_bgc_np.structure_drawing.draw_smiles_svg`, as T245 draws antiSMASH's hint: upstream's drawing, never FunSuite's, byte-reproducible;
    the join runs in the root environment, which carries PIKAChU with the ``structure`` extra, RDKit and the CLI). The file is ``<report dir>/curated_structures/<sha256 of the SMILES, 16 hex>.svg``,
    one per distinct SMILES for the run (two BGCs or records naming one compound share it), recorded relative to the sample's results tree (the parent of the report's directory, T138) in
    whichever layout the report was written in. A SMILES with a wildcard atom is not drawn (T113), one PIKAChU cannot parse or draw says why, and a PIKAChU that cannot be imported says so once
    for every structure; the SMILES stays as text in each case. A drawing decides nothing.
    """
    folder = report_path.parent / CURATED_DRAWINGS_DIR_NAME
    tree_root = report_path.parent.parent
    outcome: dict[str, tuple[str | None, str | None]] = {}  # SMILES -> (relative file, reason)
    unavailable: str | None = None
    method: str | None = None
    drawn = failed = 0
    for entry in report.entries:
        for structure in entry.curated_structures:
            smiles = structure.smiles
            if smiles not in outcome:
                name = hashlib.sha256(smiles.encode("utf-8")).hexdigest()[:16]
                target = folder / f"{name}.svg"
                reason: str | None = None
                if unavailable is not None:
                    reason = unavailable
                elif count_wildcard_atoms(smiles) not in (None, 0):
                    reason = WILDCARD_NOT_DRAWN
                else:
                    folder.mkdir(parents=True, exist_ok=True)  # our own output directory: an OSError is loud
                    try:
                        draw_smiles_svg(smiles, target)
                    except StructureDrawingUnavailable as exc:
                        unavailable = reason = f"PIKAChU cannot be imported, so no curated structure is drawn: {exc}"
                    except StructureDrawingError as exc:
                        reason = f"PIKAChU could not draw it: {exc}"
                outcome[smiles] = (target.relative_to(tree_root).as_posix() if reason is None else None, reason)
                if reason is None:
                    method = method or drawing_method()
            relative, why = outcome[smiles]
            structure.svg = relative
            structure.svg_method = method if relative else None
            structure.svg_error = why
            if relative:
                drawn += 1
            else:
                failed += 1
    return drawn, failed


def run_curated_join(
    sample_dir: Path,
    *,
    output_json: Path | None = None,
    output_table: Path | None = None,
    reassemble: bool = True,
    reassembly_runner: Runner | None = None,
) -> StructureOfRecordReport:
    """Join the two reports of a sample directory and write ``structure_of_record.json`` and ``curated_vs_predicted.tsv`` (the paths of :mod:`~funsuite_bgc_np.step_reports`, or the ones given).

    Raises :class:`~funsuite_bgc_np.step_reports.ReportInputError` naming the missing report and the command that writes it. Chemical Structure's report is only read.

    ``reassemble`` (T617, the user's decision of 2026-10-31: in the curated join) re-assembles the structure of every BGC whose curated module architecture matched with MIBiG's A-domain
    substrates, as a ranked alternative (:mod:`~funsuite_bgc_np.curated_reassembly`): one subprocess in the RAIChU environment (``FUNSUITE_RAICHU_ENV``), started only when a BGC is due and
    checked first, so a missing environment raises :class:`~funsuite_bgc_np.curated_reassembly.ReassemblyError` before anything is written. ``reassembly_runner`` stands in for that subprocess
    (tests); ``reassemble=False`` records ``not_requested``."""
    sample_dir = Path(sample_dir)
    structure_path = locate(sample_dir, CHEMICAL_STRUCTURE_REPORT)
    annotate_path = locate(sample_dir, BGC_ANNOTATE_REPORT)
    if not structure_path.is_file():
        raise ReportInputError(f"No Chemical Structure report in {sample_dir}: {CHEMICAL_STRUCTURE_REPORT.as_posix()} is missing; run `funsuite chemical-structure {sample_dir}` first.")
    if not annotate_path.is_file():
        raise ReportInputError(f"No BGC Annotate report in {sample_dir}: {BGC_ANNOTATE_REPORT.as_posix()} is missing; run `funsuite bgc-annotate {sample_dir}` first.")
    report, structure = build_join(structure_path, annotate_path, sample_id=sample_dir.name)
    runner = reassembly_runner
    if runner is None and reassemble:
        runner = subprocess_runner(locate(sample_dir, BGC_MINING_REPORT), structure_path)
    reassemble_entries(report, structure, runner if reassemble else None)
    rows = benchmark_rows(report, structure)
    table_path = output_table or write_path(sample_dir, CURATED_VS_PREDICTED_TABLE)
    write_benchmark(rows, table_path)
    radius = TOOL_DEFAULTS["curated_bgc"]["compound_morgan_radius"]
    bits = TOOL_DEFAULTS["curated_bgc"]["compound_morgan_bits"]
    report.benchmark = {
        "table": table_path.name,
        "rows": len(rows),
        "fingerprint": f"Morgan radius {radius}, {bits} bits (RDKit)",
        "skeleton": "RDKit generic Murcko scaffold",
    }
    out = output_json or write_path(sample_dir, STRUCTURE_OF_RECORD_REPORT)
    out.parent.mkdir(parents=True, exist_ok=True)
    drawn, not_drawn = draw_curated_structures(report, out)
    report.benchmark["curated_drawings"] = {"drawn": drawn, "not_drawn": not_drawn, "folder": CURATED_DRAWINGS_DIR_NAME}
    out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return report


# ---------------------------------------------------------------------------------------------------------------------
# The readers (Chemical Classification, Bioactivity & Properties, the server's merge)
# ---------------------------------------------------------------------------------------------------------------------


def read_join(sample_dir: Path, *, check: bool = True) -> StructureOfRecordReport | None:
    """The sample's ``structure_of_record.json``, or ``None`` when the join was not made (a tree made before T602, or a run whose steps have not both ended).

    With ``check`` (the default) a file made from other reports than the ones in the tree now is refused (:class:`StaleJoinError`): a stale join would send a predicted scaffold of a curated BGC to an
    external service, or classify a structure that is no longer the BGC's, so the step stops and says to run ``funsuite curated-join`` again. A file that cannot be read is a :class:`ReportInputError`.
    """
    sample_dir = Path(sample_dir)
    path = locate(sample_dir, STRUCTURE_OF_RECORD_REPORT)
    if not path.is_file():
        return None
    try:
        report = StructureOfRecordReport.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReportInputError(f"Cannot read {path} as a structure-of-record report: {exc}") from exc
    if check:
        if report.rule_version != str(TOOL_DEFAULTS["curated_join"]["rule_version"]):
            raise StaleJoinError(
                f"{path} was made by rule version {report.rule_version} of the join, the current one is {TOOL_DEFAULTS['curated_join']['rule_version']}: "
                f"run `funsuite curated-join {sample_dir}` again."
            )
        for name, recorded, relative in (
            ("Chemical Structure", report.structure_report_sha256, CHEMICAL_STRUCTURE_REPORT),
            ("BGC Annotate", report.annotate_report_sha256, BGC_ANNOTATE_REPORT),
        ):
            current = locate(sample_dir, relative)
            if not current.is_file() or file_sha256(current) != recorded:
                raise StaleJoinError(
                    f"{path} was made from another {name} report than {current}: run `funsuite curated-join {sample_dir}` again "
                    "(the join waits for both Chemical Structure and BGC Annotate, and Chemical Classification and Bioactivity & Properties read it)."
                )
    return report


def ensure_join(sample_dir: Path, *, log: Any = None) -> StructureOfRecordReport | None:
    """The join of a sample, made now when it is due: what Chemical Classification and Bioactivity & Properties call before they read the structures (they wait for BGC Annotate, ``docs/pipeline_five_steps.md`` §5.2).

    ``None`` when the tree holds no BGC Annotate report or no Chemical Structure report (no curated match was decided: nothing is superseded and the prediction is the structure). When both
    exist and ``structure_of_record.json`` is missing or was made from other reports (:class:`StaleJoinError`) the join is made again (no tool runs: two JSON reports are read and the
    benchmark table written), so a tree whose steps were run one by one by hand is joined too. A report that cannot be read is a warning of ``log`` and no join: the step goes on without one."""
    sample_dir = Path(sample_dir)
    if not locate(sample_dir, CHEMICAL_STRUCTURE_REPORT).is_file() or not locate(sample_dir, BGC_ANNOTATE_REPORT).is_file():
        return None
    try:
        report = read_join(sample_dir)
    except StaleJoinError:
        report = None
    except ReportInputError as exc:
        if log is not None:
            log.warning("The join of Chemical Structure and BGC Annotate cannot be read and is made again: %s", exc)
        report = None
    if report is not None:
        return report
    try:
        # a step of the root environment: it makes the join without the curated re-assembly (no RAIChU here), which `funsuite curated-join` makes
        report = run_curated_join(sample_dir, reassemble=False)
    except ReportInputError as exc:
        if log is not None:
            log.warning("No join of Chemical Structure and BGC Annotate: %s. The predicted structures are the structures of record.", exc)
        return None
    if log is not None:
        log.info(
            "Joined Chemical Structure and BGC Annotate (structure of record by BGC: %s); written to %s",
            ", ".join(f"{k} {v}" for k, v in report.counts.items() if v), STRUCTURE_OF_RECORD_REPORT.as_posix(),
        )
    return report


#: Why the predicted scaffold of a BGC whose structure of record is curated is not sent to an external service (board decision 68 D-C1).
EXTERNAL_SERVICE_WITHHELD = (
    "curated structure of record ({basis}): the predicted scaffold is kept as a benchmark, classified locally, and is never sent to an external service (board decision 68 D-C1)"
)


def superseded_by_curated(sample_dir: Path, *, check: bool = True) -> dict[str, StructureOfRecordEntry]:
    """``{bgc_id: entry}`` of the BGCs whose prediction the join supersedes by a curated structure (empty when no join was made). A stale join is refused (:func:`read_join`)."""
    report = read_join(sample_dir, check=check)
    if report is None:
        return {}
    return {e.bgc_id: e for e in report.entries if e.superseded_by_curated}


def structure_of_record_by_bgc(sample_dir: Path, *, check: bool = True) -> dict[str, StructureOfRecordEntry]:
    """``{bgc_id: entry}`` for every BGC of the join (empty when no join was made): what Chemical Classification and Bioactivity & Properties record of each BGC's structure of record."""
    report = read_join(sample_dir, check=check)
    return {e.bgc_id: e for e in report.entries} if report is not None else {}


def join_payloads(report: StructureOfRecordReport) -> dict[str, dict[str, Any]]:
    """``{bgc_id: the fields the dataset's structure_prediction gains}`` for the server's merge (JSON values)."""
    return {
        entry.bgc_id: {
            "structure_of_record": entry.structure_of_record.model_dump(mode="json"),
            "curated_structures": [s.model_dump(mode="json") for s in entry.curated_structures],
            "superseded_by_curated": entry.superseded_by_curated,
            "curated_substrate_calls": [c.model_dump(mode="json") for c in entry.curated_substrate_calls],
            "curated_architecture": entry.curated_architecture.model_dump(mode="json") if entry.curated_architecture is not None else None,
            "curated_reassembly": entry.curated_reassembly.model_dump(mode="json") if entry.curated_reassembly is not None else None,
        }
        for entry in report.entries
    }


__all__: Sequence[str] = (
    "BENCHMARK_COLUMNS",
    "CURATED_DRAWINGS_DIR_NAME",
    "WILDCARD_NOT_DRAWN",
    "draw_curated_structures",
    "EXTERNAL_SERVICE_WITHHELD",
    "StaleJoinError",
    "benchmark_rows",
    "build_join",
    "ensure_join",
    "curated_structures_of",
    "curated_substrate_calls",
    "decide_structure_of_record",
    "join_payloads",
    "class_label",
    "mibig_class_of_record",
    "read_join",
    "run_curated_join",
    "structure_of_record_by_bgc",
    "superseded_by_curated",
    "write_benchmark",
)
