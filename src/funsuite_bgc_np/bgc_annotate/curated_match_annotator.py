"""BGC Annotate: the ``curated_match`` annotator (T600, spec ``docs/bgc_annotate.md`` §31): the curated-match decision S1 to S4 as an annotator of the step.

The decision itself is :mod:`funsuite_bgc_np.bgc_annotate.curated_match` (pure, imported by reconciliation too); this module is the annotator that runs it on every BGC of the scope
and registers it, so that importing the decision (reconciliation does) never registers an annotator out of the vocabulary's order.
"""

from __future__ import annotations

import threading
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from .. import taxon_relation as taxrel
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase
from ..curated_bgc import TOOL as CURATED_BGC_TOOL
from ..taxonomy import TOOL as TAXONOMY_TOOL
from ..taxonomy import Taxonomy
from .annotator import Annotator, AnnotatorContext, AnnotatorDescription, BgcInput, ProteinInput, RowsBySubject, register_annotator
from .kcb_entry_taxon import SOURCE_ANNOTATOR as KCB_SOURCE_ANNOTATOR
from .kcb_entry_taxon import StampTally, hold_out_rows, stamp_rows
from .reference_holdout import REFERENCE_HOLDOUT_OPTION, HoldoutFilter, HoldoutRequest, HoldoutTally
from .curated_match import (
    ANNOTATOR,
    BASIS_OWN_STRAIN,
    BASIS_THRESHOLDS,
    CURATED_MATCH_LABELS,
    FEATURE_TYPE,
    INPUT_ANNOTATORS,
    SPLIT_NOT_SPLIT,
    SPLIT_PART,
    SPLIT_REMAINDER,
    MatchRule,
    ReferenceCatalog,
    TaxonomyRelations,
    decide_bgc,
    listed_records,
    listing_of,
    load_catalog,
    row_of,
    split_state_of,
)


@register_annotator
class CuratedMatchAnnotator(Annotator):
    """``curated_match`` (T600, spec §31): the curated-match decision, S1 to S4, from the BGC rows of ``reference_homology`` and ``context_ingest``.

    It runs no tool and searches no protein: it reads the BGC-level rows of the two annotators earlier in the step run (``reads_bgc_rows``) and the curated tables of ``funsuite setup --tools
    curated_bgc``, and writes one BGC row for each consolidated record of a locus (the S1 to S3 records and the best few S4 ones: :func:`listed_records`). **It is derived on every run and
    never cached** (``derives_bgc_rows``): a new constant, a new gene-role rule or a new curated table changes the labels and costs no search. The shape follows ``context_ingest``'s (a lookup:
    one chunk, no tool) and ``reference_homology``'s derived BGC rows (T480, T598); it is an annotator of its own, not a third derived feature type of ``reference_homology``, because it reads
    ``context_ingest``'s rows too, has its own tool run (so decision 52's states reach the web: a lookup that did not run is said with the recorded reason) and is the one place the labels
    are decided."""

    name = ANNOTATOR
    tool = "funsuite"
    #: The pinned taxonomy that gives each entry's taxid its relation to the genome (T437) and the curated tables (T596, T597); the pre-flight fails upfront naming the setup command.
    required_tools = (TAXONOMY_TOOL, CURATED_BGC_TOOL)
    reads_bgc_rows = INPUT_ANNOTATORS
    chunk_size = 1_000_000  # a lookup: every protein in one chunk, and no row of a protein
    cpus_per_chunk = 1
    derives_bgc_rows = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._catalog: ReferenceCatalog | None = None
        self._rule = MatchRule.from_defaults()
        self._relations: taxrel.RelationContext | None = None
        self._taxonomy: Taxonomy | None = None
        self._summary: dict[str, Any] = {}
        self._holdout = HoldoutRequest()
        self._holdout_filter: HoldoutFilter | None = None

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        rule = MatchRule.from_defaults()
        catalog = load_catalog()
        taxonomy = Taxonomy.open_installed()
        relations = taxrel.RelationContext.build(taxonomy, context.sample_taxon)
        # T441 (a): the hold-out of the run (never one in production). The entry rows it reads are already made from the held-out ref_hit rows of reference_homology; the mode's taxon
        # relations are applied again to the entries themselves (T607's rule, one table), so that no entry of the genome's own species or genus decides a label or corroborates one.
        holdout = (context.options or {}).get(REFERENCE_HOLDOUT_OPTION) or HoldoutRequest()
        # T731 item 4: the KnownClusterBlast rows of context_ingest are held out by the same filter (refused, like reference_homology's, when it cannot be run as asked: a genome with no taxon)
        try:
            holdout_filter = HoldoutFilter(holdout, relations, taxonomy) if holdout.active else None
        except Exception:
            taxonomy.close()
            raise
        with self._lock:
            if self._taxonomy is not None:
                self._taxonomy.close()
            self._taxonomy, self._relations, self._catalog, self._rule, self._holdout = taxonomy, relations, catalog, rule, holdout
            self._holdout_filter = holdout_filter
        genome = relations.sample
        context.log(
            f"{ANNOTATOR}: curated tables of builder {catalog.provenance.get('builder_version')} ({len(catalog.mibig)} MIBiG entries, {len(catalog.funbgcs)} FunBGCs entries, "
            f"{len(catalog.crosswalk)} crosswalk rows); rule version {rule.rule_version}, gene roles {catalog.roles.version}; genome taxon "
            + (f"{genome.name} (taxid {genome.taxid})" if genome.resolved else f"not assessed ({genome.reason})")
        )
        sha = dict(catalog.provenance.get("sha256") or {})
        databases = tuple(
            AnnotationDatabase(
                name=f"curated_bgc/{name}",
                version=f"builder {catalog.provenance.get('builder_version')}",
                sha256=sha.get(name) if isinstance(sha.get(name), str) and len(str(sha.get(name))) == 64 else None,
                version_source="pinned",
            )
            for name in ("mibig_entries.jsonl", "funbgcs_clusters.jsonl", "crosswalk.tsv", "compounds.tsv")
        )
        return AnnotatorDescription(
            tool_version=FUNSUITE_VERSION,
            version_source="live",
            databases=databases,
            parameters={
                "rule": rule.as_record(),
                "gene_roles": catalog.roles.record(),
                "name_rules": {"version": catalog.names.version, "sha256": catalog.names.sha256},
                "curated_tables": dict(catalog.provenance),
                "genome_taxon": relations.record(),
                **({"reference_holdout": holdout.asked()} if holdout.active else {}),
            },
            command=(),
            inputs=(),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Any, context: AnnotatorContext) -> RowsBySubject:
        return {protein.seq_key: [] for protein in proteins}  # no protein is searched: the decision is the BGC rows'

    def derive_bgc_rows(self, rows: Mapping[str, Sequence[Mapping[str, Any]]], bgcs: Sequence[BgcInput], context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            catalog, relations, rule, holdout = self._catalog, self._relations, self._rule, self._holdout
        assert catalog is not None and relations is not None, "derive_bgc_rows() before describe()"
        genome_records = sorted({bgc.scaffold for bgc in bgcs if bgc.scaffold})
        evidence_class = next(e.evidence_class for e in vocabulary().feature_types[FEATURE_TYPE].emitters if e.annotator == ANNOTATOR)
        taxa = TaxonomyRelations(relations)
        ran = {name: name in context.bgc_rows for name in INPUT_ANNOTATORS}
        entry_sources = _entry_sources(context.summaries.get("reference_homology") if ran["reference_homology"] else None)
        out: dict[str, list[dict[str, Any]]] = {}
        by_bgc: dict[str, dict[str, Any]] = {}
        for bgc in bgcs:
            inputs = []
            for name in INPUT_ANNOTATORS:
                found = context.bgc_rows.get(name, {}).get(bgc.bgc_id, ())
                # T731 item 4: the KnownClusterBlast rows of an excluded relation or taxon are not read (the runner removes the same rows from the report afterwards)
                inputs.extend(self.hold_out_kcb_rows(found, genome_records) if name == KCB_SOURCE_ANNOTATOR else found)
            records = decide_bgc(bgc, inputs, catalog=catalog, rule=rule, relations=taxa, excluded_relations=holdout.excluded_relations)
            kept, _ = listed_records(records, rule)
            listing = listing_of(records, rule)
            out[bgc.bgc_id] = [row_of(record, listing, evidence_class=evidence_class) for record in kept]
            by_bgc[bgc.bgc_id] = {
                "records_by_label": listing["records_by_label"],
                "best": records[0].record_id if records else None,
                "label": records[0].label if records else None,
                "own_strain": [record.record_id for record in records if record.label_basis == BASIS_OWN_STRAIN],  # T737: the records the own-strain rule labelled S1
                # T750: the supercluster FunBGCs entries this BGC meets, by what became of each (a part cut along a MIBiG entry, a capped remainder, an entry that could not be cut)
                "supercluster": [
                    {"entry": source.accession, "state": split_state_of(source) or "not_recorded", "mibig_entry": ((source.supercluster or {}).get("split") or {}).get("mibig_entry"), "label": source.label}
                    for record in records
                    for source in record.source_records
                    if source.supercluster is not None
                ],
            }
        with self._lock:
            self._summary = {
                **(
                    {
                        "reference_holdout": {
                            **holdout.asked(),
                            "excluded_taxon_relations": sorted(holdout.excluded_relations),
                            "note": "entries whose organism has one of these taxon relations to the genome decide no label and corroborate none (T607's rule); entries of --exclude-reference-taxon are out through the held-out ref_hit rows; "
                            "the KnownClusterBlast rows of context_ingest it reads are held out by the same rule (T731 item 4, context_ingest's mibig_hit_holdout)",
                        }
                    }
                    if holdout.active
                    else {}
                ),
                "rule": rule.as_record(),
                "gene_roles": catalog.roles.record(),
                "curated_tables": dict(catalog.provenance),
                "inputs": {"reference_homology": ran["reference_homology"], "context_ingest": ran["context_ingest"], **entry_sources},
                "bgcs": len(bgcs),
                "bgcs_with_a_record": sum(1 for item in by_bgc.values() if item["best"]),
                "records": sum(sum(item["records_by_label"].values()) for item in by_bgc.values()),
                "records_by_label": {label: sum(item["records_by_label"][label] for item in by_bgc.values()) for label in CURATED_MATCH_LABELS},
                "best_label_by_bgc": {bgc_id: item["label"] for bgc_id, item in sorted(by_bgc.items())},
                # T737: the records the own-strain rule labelled S1 (an entry of the genome's own strain with near-identical matched genes), by BGC; the thresholds labelled the others
                "records_by_label_basis": {
                    BASIS_THRESHOLDS: sum(sum(item["records_by_label"].values()) - len(item["own_strain"]) for item in by_bgc.values()),
                    BASIS_OWN_STRAIN: sum(len(item["own_strain"]) for item in by_bgc.values()),
                },
                "own_strain_records_by_bgc": {bgc_id: item["own_strain"] for bgc_id, item in sorted(by_bgc.items()) if item["own_strain"]},
                # T750: the supercluster FunBGCs entries (a source record each) by what became of them, and by BGC
                "supercluster_sources_by_split": {
                    state: sum(1 for item in by_bgc.values() for entry in item["supercluster"] if entry["state"] == state) for state in (SPLIT_PART, SPLIT_REMAINDER, SPLIT_NOT_SPLIT, "not_recorded")
                },
                "supercluster_sources_by_bgc": {bgc_id: item["supercluster"] for bgc_id, item in sorted(by_bgc.items()) if item["supercluster"]},
                "genes_outside_bgcs": (
                    "a gene that no BGC lists has no locus to match: no curated match is made for it (T614: BGC Annotate annotates it, a curated match is a BGC's)"
                ),
                "note": (
                    "A record is a BGC's match to one locus of the curated databases and the label of what it may claim (S1 same_cluster, S2 orthologous_cluster, S3 related_partial, "
                    "S4 weak): similarity and a label, never an identification and never a novelty claim. MIBiG's quality and locus evidence are recorded and never change a label "
                    "(board decision 68 D-C7); a retired entry never decides one (D-C3)."
                ),
            }
        return out

    def stamp_kcb_hit_taxa(self, rows: Iterable[Any], genome_records: Collection[str] | None = None) -> StampTally:
        """Write the taxon relation of the MIBiG entry on each KnownClusterBlast row (``mibig_hit``) of ``rows``, in place (T535 item 2, :mod:`.kcb_entry_taxon`): the runner calls it once every
        annotator is done, with ``context_ingest``'s BGC rows and (T731) the genome's own record ids, which make a hit to an entry curated on one of them ``R0``. It uses the curated MIBiG table and
        the genome's taxon this annotator opened in :meth:`describe`, so a run without ``curated_match`` stamps nothing."""
        with self._lock:
            catalog, relations = self._catalog, self._relations
        assert catalog is not None and relations is not None, "stamp_kcb_hit_taxa() before describe()"
        return stamp_rows(rows, catalog, TaxonomyRelations(relations), relations.provenance.get("snapshot_date"), genome_records)

    def hold_out_kcb_rows(self, rows: Iterable[Any], genome_records: Collection[str] | None = None, tally: HoldoutTally | None = None) -> list[Any]:
        """``rows`` without the KnownClusterBlast rows (``mibig_hit``) the run's hold-out leaves out (T731 item 4, :func:`~funsuite_bgc_np.bgc_annotate.kcb_entry_taxon.hold_out_rows`): the rows of an entry
        of an excluded taxon relation or taxon. A production run (no hold-out) gives ``rows`` as they are. The runner calls it on ``context_ingest``'s rows once every annotator is done, and this annotator on the
        rows it reads, so the two agree."""
        with self._lock:
            catalog, relations, holdout_filter = self._catalog, self._relations, self._holdout_filter
        if holdout_filter is None:
            return list(rows)
        assert catalog is not None and relations is not None, "hold_out_kcb_rows() before describe()"
        return hold_out_rows(rows, holdout_filter, catalog, TaxonomyRelations(relations), relations.provenance.get("snapshot_date"), genome_records, tally)

    def kcb_holdout_record(self, tally: HoldoutTally, bgcs_left_without_a_row: int | None = None) -> dict[str, Any] | None:
        """The record of the KnownClusterBlast hold-out for ``context_ingest``'s summary (:meth:`~funsuite_bgc_np.bgc_annotate.reference_holdout.HoldoutFilter.kcb_record`); ``None`` in production."""
        with self._lock:
            holdout_filter = self._holdout_filter
        return None if holdout_filter is None else holdout_filter.kcb_record(tally, bgcs_left_without_a_row)

    def finish(self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext) -> AnnotatorDescription:
        with self._lock:
            summary = dict(self._summary)
        records = summary.get("records_by_label") or {}
        context.log(
            f"{ANNOTATOR}: {summary.get('records', 0)} record(s) for {summary.get('bgcs_with_a_record', 0)} of {summary.get('bgcs', 0)} BGC(s): "
            + ", ".join(f"{label} {records.get(label, 0)}" for label in CURATED_MATCH_LABELS)
        )
        return replace(description, summary=summary)


def _entry_sources(summary: Mapping[str, Any] | None) -> dict[str, bool]:
    """Whether ``reference_homology`` derived the MIBiG entry rows and the FunBGCs entry rows in this step run (its summary's ``derived``): ``{"mibig": ..., "funbgcs": ...}``."""
    if not isinstance(summary, Mapping):
        return {"mibig": False, "funbgcs": False}
    mibig, funbgcs = summary.get("mibig_entry_similarity"), summary.get("funbgcs_entry_similarity")
    return {
        "mibig": bool(isinstance(mibig, Mapping) and mibig.get("derived") is True),
        "funbgcs": bool(isinstance(funbgcs, Mapping) and funbgcs.get("derived") is True),
    }


__all__ = ["CuratedMatchAnnotator"]
