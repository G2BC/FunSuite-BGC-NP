"""The curated BGC reference tables (T596; board decision 68, D-C3 and D-C8; ``docs/data_dictionary.md`` section 15).

``funsuite setup --tools curated_bgc`` builds ``mibig_entries.jsonl`` (every MIBiG 5.0rc1 entry with everything MIBiG curated; retired
entries with their reasons, never donors), ``funbgcs_clusters.jsonl`` (the FBGC entries with genes and GenBank positions) and
``crosswalk.tsv`` (FunBGCs entry <-> MIBiG entry by a DIAMOND search of the two protein sets) in ``FUNSUITE_CURATED_BGC_DIR``.

The unit tier reads no network and runs no tool. The MIBiG side is the real fixture of T491 (six entries of the real archive); the FunBGCs
side is a small synthetic repository written in the layout of the pinned one (``curated_bgc_testkit``); the one thing stood in for is the
DIAMOND process (it finds equal sequences). The real numbers (3,173 entries, 872 FunBGCs entries, 462 crosswalk pairs) are in the card's
Outcome and are checked by ``test_the_real_installation_has_the_numbers_of_the_card`` (integration tier).
"""

from __future__ import annotations

import csv
import dataclasses
import hashlib
import json
import os
import urllib.error
from pathlib import Path

import pytest

from funsuite_bgc_np import curated_bgc as cb
from funsuite_bgc_np import kcb_mibig5
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np import taxonomy as tx
from funsuite_bgc_np.curated_bgc import build, crosswalk, funbgcs, mibig_entries, pubchem as pc, records
from funsuite_bgc_np.curated_bgc import compounds as compounds_module
from funsuite_bgc_np.curated_bgc import retired as retired_module
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.refhits_db import PinMismatch, PinnedFile
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, bootstrap_tool, check_tool_health, setup_plan

import curated_bgc_testkit as kit
from refhits_mibig_testkit import ARCHIVE_SHA, JSON5, REPO_ROOT, build_taxonomy_index

PARAMETERS = dict(TOOL_DEFAULTS["curated_bgc"])


@pytest.fixture(scope="module")
def taxonomy_index(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_taxonomy_index(tmp_path_factory.mktemp("taxonomy"))


@pytest.fixture
def taxonomy(taxonomy_index: Path):
    with tx.Taxonomy(taxonomy_index) as opened:
        yield opened


@pytest.fixture(scope="module")
def repository(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    return kit.synthetic_repository(tmp_path_factory.mktemp("funbgcex-data"))


# --------------------------------------------------------------------------------------------------------------------
# The typed records


class TestTheRecords:
    def test_an_evidence_item_round_trips_and_keeps_a_field_it_has_no_name_for(self):
        data = {"method": "Knock-out studies", "references": ["doi:10.1/x"], "new_field": {"a": 1}}
        evidence = records.Evidence.from_dict(data)
        assert evidence.method == "Knock-out studies" and evidence.references == ("doi:10.1/x",) and evidence.extra == {"new_field": {"a": 1}}
        assert evidence.to_dict() == data
        assert records.Evidence.from_dict(evidence.to_dict()) == evidence

    def test_absent_null_and_empty_mean_the_same_and_are_left_out_of_a_line(self):
        evidence = records.Evidence.from_dict({"method": "NMR", "details": "", "references": []})
        assert evidence.details is None and evidence.references == ()
        assert evidence.to_dict() == {"method": "NMR"}
        compound = records.Compound.from_dict({"name": "x", "structure": None, "classes": [], "evidence": []})
        assert compound.to_dict() == {"name": "x"}

    def test_a_compound_holds_every_field_of_the_schema_and_finds_a_database_id(self):
        data = {
            "name": "Gliotoxin",
            "structure": "CN1C(=O)[C@]23CC4=CC=C[C@@H]([C@@H]4N2C(=O)[C@]1(SS3)CO)O",
            "partial_structure": False,
            "formula": "C13H14N2O4S2",
            "mass": 326.0395,
            "cyclic": True,
            "database_ids": ["npatlas:NPA017485", "pubchem:6223"],
            "synonyms": ["gliotoxine"],
            "classes": ["Epipolythiodioxopiperazine"],
            "moieties": ["Phenylalanine"],
            "bioactivities": [{"name": "Antibiotic (antibacterial)", "observed": True, "references": ["doi:10.1/b"], "assays": [{"x": 1}]}],
            "evidence": [{"method": "Mass spectrometry", "references": ["doi:10.1/c"]}],
        }
        compound = records.Compound.from_dict(data)
        assert compound.to_dict() == data and records.Compound.from_dict(compound.to_dict()) == compound
        assert compound.partial_structure is False and compound.bioactivities[0].observed is True  # False is a value, not absence
        assert compound.database_id("pubchem") == "6223" and compound.database_id("chembl") is None

    def test_a_locus_without_coordinates_is_the_whole_record(self):
        whole = records.Locus.from_dict({"accession": "PV026309"})
        assert whole.whole_record and whole.to_dict() == {"accession": "PV026309"}
        span = records.Locus.from_dict({"accession": "AY838877.1", "start": 1, "end": 27768, "evidence": [{"method": "Knock-out studies"}]})
        assert not span.whole_record and records.Locus.from_dict(span.to_dict()) == span

    def test_an_entry_round_trips_and_only_an_active_entry_is_a_donor(self):
        base = {
            "accession": "BGC0000001",
            "version": "3",
            "status": "retired",
            "taxon": {"name": "Aspergillus fumigatus Af293", "taxid": 330879, "taxid_current": 330879, "fungal": True},
            "retirement_reasons": ["validation failed"],
            "see_also": ["BGC0000002"],
            "loci": [{"accession": "X.1", "start": 5, "end": 9}],
            "compounds": [{"name": "c"}],
            "gene_annotations": [{"id": "g", "functions": [{"name": "Regulation", "evidence": [{"method": "Knock-out studies"}]}]}],
            "unknown_top_level": 7,
        }
        entry = records.MibigEntry.from_dict(base)
        assert entry.donor is False and entry.fungal is True and entry.extra == {"unknown_top_level": 7}
        assert entry.to_dict() == {**base, "donor": False}
        assert records.MibigEntry.from_dict(entry.to_dict()) == entry
        assert dataclasses.replace(entry, status=records.STATUS_ACTIVE).donor is True
        assert dataclasses.replace(entry, status=records.STATUS_PENDING).donor is False

    def test_the_curated_a_domain_substrates_come_with_the_evidence_of_their_domain(self):
        biosynthesis = records.Biosynthesis.from_dict(
            {
                "modules": [
                    {
                        "name": "Module 1",
                        "a_domain": {
                            "gene": "AAQ82561.1",
                            "substrates": [{"name": "para-aminobenzoic acid", "structure": "O=C(O)c1ccc(N)cc1", "proteinogenic": False}],
                            "evidence": [{"method": "Structure-based inference", "references": ["pubmed:14652074"]}],
                        },
                    },
                    {"name": "Module 2", "ks_domain": {"gene": "x"}},
                    {"name": "Module 3", "a_domain": {"gene": "y", "substrates": [{"name": "glutamine"}]}},
                ]
            }
        )
        found = records.a_domain_substrates(biosynthesis)
        assert [(s.module, s.gene, s.name, s.proteinogenic, s.evidence_methods) for s in found] == [
            ("Module 1", "AAQ82561.1", "para-aminobenzoic acid", False, ("Structure-based inference",)),
            ("Module 3", "y", "glutamine", None, ()),
        ]
        assert found[0].references == ("pubmed:14652074",) and found[0].structure == "O=C(O)c1ccc(N)cc1"

    def test_a_funbgcs_gene_and_cluster_round_trip(self):
        gene = records.FunbgcsGene(
            order=1, prot_id="PROT000001", name="x", position_basis="genbank", gene="gliT", start=1, end=1063, strand=-1, exons=((1, 258), (317, 1063)),
            length=250, sequence_key="a" * 64, genbank_sequence_key="a" * 64, translation_agrees=True, pseudogene=None,
        )
        assert records.FunbgcsGene.from_dict(gene.to_dict()) == gene
        cluster = records.FunbgcsCluster("FBGC00058", "Aspergillus fumigatus Af293", "gliotoxin", "genbank", (gene,), taxid=746128, gene_count=1)
        assert records.FunbgcsCluster.from_dict(cluster.to_dict()) == cluster

    def test_a_crosswalk_row_round_trips_through_its_text(self):
        row = records.CrosswalkRow("FBGC00058", "BGC0003307", "active", 1, "same_locus", 12, 12, 12, 1.0, 1.0, 100.0)
        assert records.CrosswalkRow.from_row(row.to_row()) == row
        assert tuple(row.to_row()) == records.CROSSWALK_COLUMNS

    def test_a_line_is_the_same_bytes_for_the_same_record(self):
        assert records.dump_json_line({"b": 1, "a": "é"}) == '{"a":"é","b":1}'


# --------------------------------------------------------------------------------------------------------------------
# MIBiG: the real fixture entries


class TestTheMibigEntries:
    def entries(self, taxonomy, proteins=None):
        return {e.accession: e for e in mibig_entries.build_entries(JSON5, taxonomy, proteins or {}, {})}

    def test_every_entry_of_the_archive_is_kept_whatever_its_status_or_taxon(self, taxonomy):
        entries = self.entries(taxonomy)
        assert sorted(entries) == ["BGC0000016", "BGC0000355", "BGC0001613", "BGC0003024", "BGC0003175", "BGC0003307"]
        assert {a: e.status for a, e in entries.items()} == {
            "BGC0000016": "active", "BGC0000355": "active", "BGC0001613": "retired", "BGC0003024": "pending", "BGC0003175": "active", "BGC0003307": "active",
        }
        assert [a for a, e in entries.items() if e.donor] == ["BGC0000016", "BGC0000355", "BGC0003175", "BGC0003307"]

    def test_a_retired_entry_keeps_its_reasons_and_is_never_a_donor(self, taxonomy):
        retired = self.entries(taxonomy)["BGC0001613"]
        assert retired.retirement_reasons == ("Reference sequence contains only a single gene",)
        assert retired.donor is False and retired.fungal is True
        assert retired.to_dict()["donor"] is False and retired.to_dict()["retirement_reasons"] == ["Reference sequence contains only a single gene"]

    def test_the_taxon_is_resolved_against_the_pinned_taxonomy_and_fungi_is_marked(self, taxonomy):
        entries = self.entries(taxonomy)
        gliotoxin = entries["BGC0003307"].taxon
        assert (gliotoxin.name, gliotoxin.taxid, gliotoxin.taxid_current, gliotoxin.fungal) == ("Aspergillus fumigatus Af293", 330879, 330879, True)
        streptomyces = entries["BGC0000016"].taxon
        assert streptomyces.fungal is False and streptomyces.taxid == 40318
        assert entries["BGC0000016"].fungal is False

    def test_a_merged_taxid_is_resolved_and_an_unknown_one_is_not_fungal(self, taxonomy):
        merged = mibig_entries.resolve_taxon({"name": "n", "ncbiTaxId": 100}, taxonomy)
        assert (merged.taxid, merged.taxid_current, merged.fungal) == (100, 330879, True)
        unknown = mibig_entries.resolve_taxon({"name": "n", "ncbiTaxId": 99999999}, taxonomy)
        assert (unknown.taxid, unknown.taxid_current, unknown.fungal) == (99999999, None, False)
        assert mibig_entries.resolve_taxon({"name": "n"}, taxonomy) == records.MibigTaxon("n", None, None, False)

    def test_compounds_keep_every_field_the_schema_has(self, taxonomy):
        gliotoxin = self.entries(taxonomy)["BGC0003307"]
        (compound,) = gliotoxin.compounds
        assert compound.name == "Gliotoxin" and compound.formula == "C13H14N2O4S2" and compound.mass == 326.0395
        assert compound.structure.startswith("CN1C(=O)") and compound.database_ids == ("npatlas:NPA017485", "pubchem:6223")
        assert [e.method for e in compound.evidence] == ["Other", "Mass spectrometry", "Other"]
        assert compound.evidence[1].references == ("doi:10.1007/s10156-002-0227-1",)
        assert gliotoxin.quality == "questionable" and gliotoxin.completeness == "unknown" and gliotoxin.version == "1"

    def test_loci_keep_their_evidence_and_the_whole_record_has_no_coordinates(self, taxonomy):
        entries = self.entries(taxonomy)
        (locus,) = entries["BGC0003307"].loci
        assert (locus.accession, locus.start, locus.end) == ("AY838877.1", 1, 27768)
        assert [e.method for e in locus.evidence] == ["Gene expression correlated with compound production"]
        assert locus.evidence[0].references == ("doi:10.1016/j.femsle.2005.05.046",)
        (whole,) = entries["BGC0003175"].loci
        assert whole.accession == "PV026309" and whole.whole_record

    def test_gene_annotations_keep_their_functions_and_evidence(self, taxonomy):
        fumiquinazoline = self.entries(taxonomy)["BGC0000355"]
        functions = [(a.id, f.name, [e.method for e in f.evidence]) for a in fumiquinazoline.gene_annotations for f in a.functions]
        assert functions and all(isinstance(name, str) and name for _, name, _ in functions)
        assert any(methods for _, _, methods in functions)

    def test_the_proteins_of_an_entry_come_from_the_installed_refhits_and_say_where_from(self, taxonomy):
        entries = {
            e.accession: e
            for e in mibig_entries.build_entries(JSON5, taxonomy, {"BGC0003307": ["BGC0003307:b", "BGC0003307:a"]}, {"BGC0003307": "ncbi_nuccore"})
        }
        assert entries["BGC0003307"].proteins == ("BGC0003307:a", "BGC0003307:b") and entries["BGC0003307"].protein_source == "ncbi_nuccore"
        assert entries["BGC0003175"].proteins == () and entries["BGC0003175"].protein_source is None

    def test_every_entry_survives_a_round_trip_through_a_line(self, taxonomy):
        for entry in self.entries(taxonomy, {"BGC0003307": ["BGC0003307:a"]}).values():
            line = records.dump_json_line(entry.to_dict())
            assert records.MibigEntry.from_dict(json.loads(line)) == entry
            assert records.dump_json_line(records.MibigEntry.from_dict(json.loads(line)).to_dict()) == line

    def test_a_field_of_a_later_release_is_kept_and_the_changelog_is_not(self, taxonomy):
        raw = {
            "accession": "BGC9999999", "version": 2, "status": "active", "taxonomy": {"name": "x", "ncbiTaxId": 330879}, "loci": [], "compounds": [],
            "biosynthesis": {"classes": [], "new_section": [1]}, "changelog": {"releases": []}, "brand_new": "v", "genes": {"annotations": [], "other": 1},
        }
        entry = mibig_entries.entry_from_mibig(raw, taxonomy)
        assert entry.extra == {"brand_new": "v", "genes_other": {"other": 1}} and entry.biosynthesis.extra == {"new_section": [1]}
        assert "changelog" not in entry.to_dict()

    def test_an_old_style_gene_function_that_is_only_a_name_is_read(self):
        annotation = mibig_entries._gene_annotation({"id": "g", "functions": [{"function": "Regulation", "evidence": []}, {"function": {"name": "Transport", "details": "d"}}]})
        assert [(f.name, f.details) for f in annotation.functions] == [("Regulation", None), ("Transport", "d")]

    def test_a_locus_span_follows_the_rule_of_the_reference_database(self):
        assert mibig_entries.locus_span(0, 0) == (None, None)
        assert mibig_entries.locus_span(0, 500) == (1, 500) and mibig_entries.locus_span(10, 20) == (10, 20)
        for bad in ((5, 2), (-1, 4), (3, -4)):
            with pytest.raises(ValueError, match="not a span"):
                mibig_entries.locus_span(*bad)
        assert refdb._locus_span(0, 500) == mibig_entries.locus_span(0, 500)  # the same rule as refhits'

    def test_the_summary_counts_what_the_card_asks_for(self, taxonomy):
        entries = mibig_entries.build_entries(JSON5, taxonomy, {"BGC0003307": ["x"], "BGC0000355": ["y"], "BGC0003175": ["z"]}, {})
        summary = mibig_entries.fungal_summary(entries)
        assert summary["entries"] == 6 and summary["by_status"] == {"active": 4, "pending": 1, "retired": 1}
        assert summary["fungal_by_status"] == {"active": 3, "pending": 1, "retired": 1}
        assert summary["fungal_active_with_proteins"]["entries"] == 3 and summary["fungal_active"]["compounds"] >= 3
        assert summary["fungal_retired"]["entries"] == 1 and summary["taxon_unresolved"] == 0


# --------------------------------------------------------------------------------------------------------------------
# FunBGCs: the join of proteins.csv, the GenBank records and the spreadsheet


class TestTheFunbgcsClusters:
    def clusters(self, repository, taxonomy, **kwargs):
        rows = funbgcs.read_proteins_csv(repository["proteins"])
        curated = funbgcs.read_curated_table(repository["repo"] / funbgcs.XLSX_PATH)
        built = funbgcs.build_clusters(rows, curated, repository["repo"] / funbgcs.GENBANK_DIR, taxonomy, **kwargs)
        return {c.fbgc_id: c for c in built}

    def test_the_gene_counts_columns_and_the_fprot_exclusion(self, repository, taxonomy):
        clusters = self.clusters(repository, taxonomy, known_divergences=())
        assert sorted(clusters) == ["FBGC00001", "FBGC00002", "FBGC00003", "FBGC00004"]  # FPROT00001 is not a cluster
        assert [c.gene_count for c in clusters.values()] == [3, 2, 2, 2]

    def test_a_gene_takes_its_position_strand_symbol_and_protein_id_from_the_genbank_record(self, repository, taxonomy):
        cluster = self.clusters(repository, taxonomy)["FBGC00001"]
        assert cluster.position_basis == records.POSITION_GENBANK
        t, f, z = cluster.genes
        # complement(join(1..30, 41..90)): 1-based inclusive, the span of the first to the last exon, both exons listed
        assert (t.order, t.prot_id, t.name, t.gene, t.ncbi_protein_id, t.start, t.end, t.strand, t.exons) == (1, "PROT000001", "reductase GliT", "gliT", "AAW00001.1", 1, 90, -1, ((1, 30), (41, 90)))
        assert (f.start, f.end, f.strand, f.exons, f.gene, f.label, f.locus_tag) == (101, 160, 1, (), None, "gliF", "L2")
        assert (z.start, z.end, z.pseudogene, z.gene) == (201, 300, True, "gliZ")
        assert all(g.position_basis == records.POSITION_GENBANK and g.translation_agrees is True for g in cluster.genes)
        assert all(g.sequence_key == g.genbank_sequence_key == kit.sequence_key(s) for g, s in zip(cluster.genes, (kit.PA, kit.PB, kit.PC), strict=True))

    def test_the_taxon_is_the_records_xref_and_is_never_guessed_from_the_name(self, repository, taxonomy):
        clusters = self.clusters(repository, taxonomy)
        assert (clusters["FBGC00001"].taxid, clusters["FBGC00001"].taxid_current, clusters["FBGC00001"].taxon_organism) == (330879, 330879, "Aspergillus fumigatus")
        assert clusters["FBGC00002"].taxid is None and clusters["FBGC00002"].taxon_organism is None  # the record has no xref
        assert clusters["FBGC00003"].taxid is None  # no record at all, although "Otherus gamma" is a name of the taxonomy

    def test_the_spreadsheet_gives_the_representative_metabolite_and_the_primary_reference(self, repository, taxonomy):
        clusters = self.clusters(repository, taxonomy)
        one, two, three = clusters["FBGC00001"], clusters["FBGC00002"], clusters["FBGC00003"]
        assert (one.metabolite, one.representative_metabolite, one.pmid, one.doi, one.curated_table_organism) == ("gliotoxin A", "gliotoxin", "15979823", "10.1016/x", "Aspergillus fumigatus Af293")
        assert two.pmid is None and two.doi == "10.1016/y"  # 'na' is no PubMed id
        assert (three.representative_metabolite, three.pmid, three.doi) == (None, None, None)  # FBGC00003 has no row

    def test_an_entry_without_a_record_has_an_order_and_no_position(self, repository, taxonomy):
        cluster = self.clusters(repository, taxonomy)["FBGC00003"]
        assert cluster.position_basis == records.POSITION_PROTEINS_CSV_ORDER and cluster.record_length is None
        first, second = cluster.genes
        assert (first.order, second.order, first.prot_id) == (1, 2, "PROT000006")
        assert all(g.start is None and g.end is None and g.strand is None and g.gene is None and g.ncbi_protein_id is None for g in cluster.genes)
        assert all(g.position_basis == records.POSITION_PROTEINS_CSV_ORDER and g.translation_agrees is None for g in cluster.genes)

    def test_a_protein_with_an_internal_stop_has_no_key_but_agrees_with_its_record(self, repository, taxonomy):
        stop = self.clusters(repository, taxonomy)["FBGC00004"].genes[1]
        assert stop.sequence_key is None and stop.genbank_sequence_key is None and stop.translation_agrees is True

    def test_a_translation_that_differs_outside_the_known_list_stops_the_build(self, repository, taxonomy, tmp_path):
        other = tmp_path / "other"
        (other / "fungal_BGCs" / "FBGC").mkdir(parents=True)
        kit.write_genbank(other / "fungal_BGCs" / "FBGC" / "FBGC00002.gb", "FBGC00002", 300, [
            {"exons": [(10, 70)], "strand": 1, "translation": kit.PC},
            {"exons": [(90, 150)], "strand": -1, "translation": kit.PQ2},  # not PD
        ])
        rows = [r for r in funbgcs.read_proteins_csv(repository["proteins"]) if r.entry == "FBGC00002"]
        with pytest.raises(funbgcs.FunbgcsInconsistent, match="PROT000005.*not one of the known ones"):
            funbgcs.build_clusters(rows, {}, other / "fungal_BGCs" / "FBGC", taxonomy, known_divergences=())
        cluster = funbgcs.build_clusters(rows, {}, other / "fungal_BGCs" / "FBGC", taxonomy, known_divergences={("FBGC00002", "PROT000005")})[0]
        gene = cluster.genes[1]
        assert gene.translation_agrees is False and gene.sequence_key == kit.sequence_key(kit.PD) and gene.genbank_sequence_key == kit.sequence_key(kit.PQ2)

    def test_a_known_divergence_that_is_not_found_is_an_error_too(self, repository, taxonomy):
        rows = funbgcs.read_proteins_csv(repository["proteins"])
        with pytest.raises(funbgcs.FunbgcsInconsistent, match="did not find divergent"):
            funbgcs.build_clusters(rows, {}, repository["repo"] / funbgcs.GENBANK_DIR, taxonomy, known_divergences={("FBGC00001", "PROT000001")})

    def test_a_record_with_another_number_of_genes_stops_the_build(self, repository, taxonomy, tmp_path):
        other = tmp_path / "other"
        (other).mkdir()
        kit.write_genbank(other / "FBGC00002.gb", "FBGC00002", 300, [{"exons": [(10, 70)], "strand": 1, "translation": kit.PC}])
        rows = [r for r in funbgcs.read_proteins_csv(repository["proteins"]) if r.entry == "FBGC00002"]
        with pytest.raises(funbgcs.FunbgcsInconsistent, match="1 CDS, proteins.csv 2 rows"):
            funbgcs.build_clusters(rows, {}, other, taxonomy, known_divergences=())

    def test_a_record_of_another_entry_stops_the_build(self, repository, taxonomy, tmp_path):
        other = tmp_path / "other"
        other.mkdir()
        kit.write_genbank(other / "FBGC00002.gb", "FBGC00099", 300, [{"exons": [(10, 70)], "strand": 1, "translation": kit.PC}, {"exons": [(90, 150)], "strand": 1, "translation": kit.PD}])
        rows = [r for r in funbgcs.read_proteins_csv(repository["proteins"]) if r.entry == "FBGC00002"]
        with pytest.raises(funbgcs.FunbgcsInconsistent, match="is the record FBGC00099"):
            funbgcs.build_clusters(rows, {}, other, taxonomy, known_divergences=())

    def test_a_gene_number_that_is_not_the_row_count_stops_the_build(self, tmp_path, taxonomy):
        path = tmp_path / "proteins.csv"
        kit.write_proteins_csv(path, [("PROT000001", "a", "o", "FBGC00001", "m", kit.PA), ("PROT000002", "b", "o", "FBGC00001", "m", kit.PB)])
        text = path.read_text(encoding="utf-8").replace("2.0", "3.0", 1)
        path.write_text(text, encoding="utf-8")
        with pytest.raises(funbgcs.FunbgcsInconsistent, match="gene numbers"):
            funbgcs.build_clusters(funbgcs.read_proteins_csv(path), {}, tmp_path / "none", taxonomy)

    def test_proteins_csv_must_have_the_pinned_columns(self, tmp_path):
        path = tmp_path / "proteins.csv"
        path.write_text("a,b\n1,2\n", encoding="utf-8")
        with pytest.raises(funbgcs.FunbgcsInconsistent, match="does not have the columns"):
            funbgcs.read_proteins_csv(path)

    def test_the_spreadsheet_layout_is_checked(self, repository, tmp_path):
        import zipfile

        broken = tmp_path / "broken.xlsx"
        with zipfile.ZipFile(repository["repo"] / funbgcs.XLSX_PATH) as source, zipfile.ZipFile(broken, "w") as target:
            for name in source.namelist():
                data = source.read(name)
                target.writestr(name, data.replace(b"Representative metabolite", b"Something else") if name.endswith("sharedStrings.xml") else data)
        with pytest.raises(funbgcs.FunbgcsInconsistent, match="not the header"):
            funbgcs.read_curated_table(broken)

    def test_the_known_divergences_are_the_six_measured_ones(self):
        assert len(funbgcs.KNOWN_DIVERGENT_PROTEINS) == 6
        assert {entry for entry, _ in funbgcs.KNOWN_DIVERGENT_PROTEINS} == {"FBGC00069", "FBGC00123", "FBGC00307"}

    def test_the_summary_counts(self, repository, taxonomy):
        summary = funbgcs.cluster_summary(list(self.clusters(repository, taxonomy).values()))
        assert (summary["fbgc_entries"], summary["position_basis_genbank"], summary["position_basis_proteins_csv_order"]) == (4, 3, 1)
        assert (summary["genes"], summary["genes_with_position"], summary["genes_with_ncbi_protein_id"], summary["genes_with_symbol"]) == (9, 7, 2, 2)
        assert summary["genes_without_usable_sequence"] == 1 and summary["entries_with_taxid"] == 1 and summary["translation_divergences"] == []


# --------------------------------------------------------------------------------------------------------------------
# The crosswalk


class TestTheCrosswalk:
    def test_the_search_options_are_the_card_s(self):
        options = crosswalk.search_options(PARAMETERS)
        assert options == ("--id", "95", "--query-cover", "90", "--subject-cover", "90", "--max-target-seqs", "0", "--max-hsps", "1")
        assert crosswalk.search_options({**PARAMETERS, "crosswalk_min_identity": 97.5})[:2] == ("--id", "97.5")

    def test_the_matching_is_one_to_one(self):
        # two queries hit the same subject: one shared protein, never two
        assert crosswalk.match_pair([("q1", "s1", 100.0), ("q2", "s1", 99.0)]).shared == 1
        # a query that hits two subjects counts once
        assert crosswalk.match_pair([("q1", "s1", 100.0), ("q1", "s2", 100.0)]).shared == 1
        # a chain needs the best assignment: q1-s1, q1-s2, q2-s1 -> 2 shared
        match = crosswalk.match_pair([("q1", "s1", 100.0), ("q1", "s2", 100.0), ("q2", "s1", 100.0)])
        assert match.shared == 2 and match.identity_sum == 200.0
        # the same pair seen twice keeps its best identity
        assert crosswalk.match_pair([("q", "s", 96.0), ("q", "s", 99.5)]).identity_sum == 99.5

    @pytest.mark.parametrize(
        ("shared", "funbgcs_genes", "mibig_genes", "relation"),
        [
            (12, 12, 12, "same_locus"),
            (10, 12, 12, "same_locus"),  # 0.833 of both
            (9, 12, 12, "overlapping_locus"),  # 0.75: not 0.80 of both
            (12, 21, 15, "overlapping_locus"),  # FBGC00287 and BGC0001067: 0.57 and 0.80
            (5, 21, 5, "overlapping_locus"),  # all of the small one
            (6, 12, 12, "overlapping_locus"),  # exactly 0.50 of either
            (5, 12, 12, "partial_overlap"),
            (1, 30, 40, "partial_overlap"),
        ],
    )
    def test_the_relation_of_a_pair(self, shared, funbgcs_genes, mibig_genes, relation):
        assert crosswalk.relation_of(shared, funbgcs_genes, mibig_genes, PARAMETERS) == relation

    def hits(self, pairs):
        return [{"qseqid": q, "sseqid": s, "pident": 100.0} for q, s in pairs]

    def test_the_rows_are_ranked_within_a_funbgcs_entry(self):
        rows = crosswalk.build_rows(
            self.hits([("P1", "M1:a"), ("P2", "M1:b"), ("P2", "M2:a"), ("P3", "M3:x")]),
            {"P1": "F1", "P2": "F1", "P3": "F2"},
            {"M1:a": "M1", "M1:b": "M1", "M2:a": "M2", "M3:x": "M3"},
            {"F1": 2, "F2": 4},
            {"M1": 2, "M2": 1, "M3": 8},
            PARAMETERS,
        )
        assert [(r.funbgcs_entry, r.mibig_entry, r.rank, r.relation, r.shared_genes) for r in rows] == [
            ("F1", "M1", 1, "same_locus", 2),
            ("F1", "M2", 2, "overlapping_locus", 1),
            ("F2", "M3", 1, "partial_overlap", 1),
        ]
        assert rows[0].fraction_of_funbgcs == 1.0 and rows[1].fraction_of_mibig == 1.0 and rows[0].mean_identity == 100.0
        assert all(r.mibig_status == "active" and r.basis == "protein_search" for r in rows)

    def test_a_tie_goes_to_the_larger_fraction_then_the_accession(self):
        rows = crosswalk.build_rows(
            self.hits([("P1", "MA:a"), ("P1", "MB:a"), ("P1", "MC:a")]),
            {"P1": "F"}, {"MA:a": "MA", "MB:a": "MB", "MC:a": "MC"}, {"F": 2}, {"MA": 3, "MB": 2, "MC": 2}, PARAMETERS,
        )
        assert [r.mibig_entry for r in rows] == ["MB", "MC", "MA"]

    def test_a_pair_under_the_minimum_of_shared_genes_has_no_row(self):
        rows = crosswalk.build_rows(self.hits([("P1", "M:a")]), {"P1": "F"}, {"M:a": "M"}, {"F": 3}, {"M": 3}, {**PARAMETERS, "crosswalk_min_shared_genes": 2})
        assert rows == []

    def test_the_text_of_the_table_has_the_columns_and_reads_back(self, tmp_path):
        row = records.CrosswalkRow("F1", "M1", "active", 1, "same_locus", 2, 2, 2, 1.0, 1.0, 99.456)
        text = crosswalk.crosswalk_text([row])
        assert text.splitlines()[0] == "\t".join(records.CROSSWALK_COLUMNS) and text.endswith("\n")
        path = tmp_path / "crosswalk.tsv"
        path.write_text(text, encoding="utf-8")
        (back,) = crosswalk.read_crosswalk(path)
        assert back.mean_identity == 99.46 and back.relation == "same_locus"
        path.write_text("a\tb\n", encoding="utf-8")
        with pytest.raises(ValueError, match="does not have the columns"):
            crosswalk.read_crosswalk(path)

    def test_the_summary_counts_the_best_partner_of_each_entry(self):
        rows = [
            records.CrosswalkRow("F1", "M1", "active", 1, "same_locus", 3, 3, 3, 1.0, 1.0, 100.0),
            records.CrosswalkRow("F1", "M2", "active", 2, "overlapping_locus", 1, 3, 1, 0.33, 1.0, 100.0),
            records.CrosswalkRow("F2", "M3", "active", 1, "partial_overlap", 1, 9, 9, 0.11, 0.11, 100.0),
        ]
        summary = crosswalk.crosswalk_summary(rows, funbgcs_entries=5, mibig_entries_with_proteins=4)
        assert summary["best_partner_by_relation"] == {"same_locus": 1, "overlapping_locus": 0, "partial_overlap": 1}
        assert summary["pairs_by_relation"] == {"same_locus": 1, "overlapping_locus": 1, "partial_overlap": 1}
        assert (summary["funbgcs_entries_with_a_partner"], summary["funbgcs_entries_without_a_partner"]) == (2, 3)
        assert summary["mibig_entries_with_a_same_locus_or_overlapping_partner"] == 2 and summary["mibig_entries_with_any_partner"] == 3

    def test_the_search_runs_diamond_with_the_card_s_options_and_sorts_its_hits(self, tmp_path, monkeypatch):
        seen = {}

        def fake_run(command, **kwargs):
            seen["command"] = command
            out = Path(command[command.index("--out") + 1])
            row = lambda q, s: "\t".join([q, s, "100", "10", "10", "10", "1", "10", "1", "10", "0", "50", "100", "100"])  # noqa: E731
            out.write_text(row("P2", "M:b") + "\n" + row("P1", "M:a") + "\n", encoding="utf-8")

            class Result:
                returncode, stdout, stderr = 0, "", ""

            return Result()

        monkeypatch.setattr(crosswalk.refhits_db, "diamond_binary", lambda: "diamond")
        monkeypatch.setattr(crosswalk, "run_process", fake_run)
        hits = crosswalk.run_search(tmp_path / "mibig", tmp_path / "q.faa", PARAMETERS, 3, build.TimeLimit.fixed("t", 60, "fixed"))
        command = seen["command"]
        assert command[:2] == ["diamond", "blastp"] and command[command.index("--threads") + 1] == "3"
        assert command[command.index("--db") + 1] == str(tmp_path / "mibig")
        assert command[command.index("--id") + 1] == "95" and command[command.index("--max-target-seqs") + 1] == "0"
        assert [h["qseqid"] for h in hits] == ["P1", "P2"] and hits[0]["pident"] == 100.0


# --------------------------------------------------------------------------------------------------------------------
# The pins and the cached downloads


class TestThePins:
    def test_the_data_repository_pin_file_lists_the_pinned_files(self):
        pins = build.read_data_pins()
        names = [p.name for p in pins]
        assert names == sorted(names) and len(pins) == 802
        assert "LICENSE" in names and funbgcs.XLSX_PATH in names
        assert sum(1 for n in names if n.startswith(funbgcs.GENBANK_DIR + "/FBGC") and n.endswith(".gb")) == 800
        assert all(len(p.sha256) == 64 and p.size > 0 for p in pins)
        assert pins[0].url == f"https://raw.githubusercontent.com/ydmatsd/funbgcex-data/{build.DATA_REPO_COMMIT}/{pins[0].name}"

    def test_the_commit_is_the_one_the_user_decided_and_every_place_agrees(self):
        import importlib.util

        assert build.DATA_REPO_COMMIT == "8f01b4319cb9096a7abbc18bab5a03fe62dc0846"  # board decision 68, D-C8
        assert build.DATA_PINS_FILE == "funbgcex_data_8f01b431.tsv" and build.data_pins_path().is_file()
        script = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "curated_bgc" / "build_funbgcs_data_pins.py"
        spec = importlib.util.spec_from_file_location("build_funbgcs_data_pins", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        assert module.COMMIT == build.DATA_REPO_COMMIT and module.OUTPUT == build.data_pins_path()
        assert module.ARCHIVE_URL == build.DATA_REPO_ARCHIVE_URL

    def test_the_pin_file_has_a_git_blob_id_column_and_the_header_this_reader_wants(self):
        with build.data_pins_path().open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert list(rows[0]) == ["path", "size", "sha256", "git_blob_sha1"] and all(len(r["git_blob_sha1"]) == 40 for r in rows)

    def test_the_pins_of_the_two_files_refhits_downloads_are_refhits_own(self):
        assert build.MIBIG_JSON is refdb.MIBIG_JSON_5 and build.MIBIG_JSON.sha256 == "a808260291d8c7f2b097a2facbd085615cea6db17996eac656306c80bc2316fc"
        assert build.PROTEINS_CSV.name == "proteins.csv" and build.PROTEINS_CSV in refdb.FUNBGCS.files
        assert refdb.FUNBGCS_COMMIT.startswith("654b43f") and refdb.MIBIG_RELEASE_LABEL == "5.0rc1 (pre-release)"

    def test_the_three_funbgcs_releases_are_recorded_apart(self):
        funbgcs_sources = build.expected_sources()["funbgcs"]
        assert set(funbgcs_sources) >= {"refhits", "data_repo", "funbgcex_bundled"}
        assert funbgcs_sources["funbgcex_bundled"]["version"] == "1.0.1" and funbgcs_sources["funbgcex_bundled"]["fbgc_entries"] == 826
        assert funbgcs_sources["refhits"]["commit"] == refdb.FUNBGCS_COMMIT and funbgcs_sources["data_repo"]["commit"] == build.DATA_REPO_COMMIT
        assert funbgcs_sources["data_repo"]["file_pins_sha256"] == hashlib.sha256(build.data_pins_path().read_bytes()).hexdigest()
        assert "pre-release" in build.expected_sources()["mibig"]["release"]

    def test_the_parameters_are_the_defaults_table_and_a_fixed_section(self):
        assert "curated_bgc" in FIXED_SECTIONS and build.expected_parameters() == PARAMETERS
        assert PARAMETERS == {
            "crosswalk_min_identity": 95.0, "crosswalk_min_query_coverage": 90.0, "crosswalk_min_subject_coverage": 90.0, "crosswalk_min_shared_genes": 1,
            "crosswalk_same_locus_min_fraction": 0.80, "crosswalk_overlapping_min_fraction": 0.50, "compound_morgan_radius": 2, "compound_morgan_bits": 2048,
        }


class TestTheCachedDownloads:
    def pin(self, path: Path, name: str = "f.bin") -> PinnedFile:
        data = path.read_bytes()
        return PinnedFile(name, "https://example.invalid/" + name, len(data), hashlib.sha256(data).hexdigest())

    def test_a_pinned_file_in_the_cache_is_kept_and_nothing_is_fetched(self, tmp_path):
        source = tmp_path / "source.bin"
        source.write_bytes(b"pinned bytes")
        pin = self.pin(source)
        cache = tmp_path / "cache"
        fetched = []

        def fetch(url, target):
            fetched.append(url)
            return kit.copy_fetch({pin.url: source})(url, target)

        build.cached_pinned_file(pin, cache, fetch)
        build.cached_pinned_file(pin, cache, fetch)
        assert fetched == [pin.url] and (cache / pin.name).read_bytes() == b"pinned bytes"

    def test_a_changed_cached_file_is_downloaded_again(self, tmp_path):
        source = tmp_path / "source.bin"
        source.write_bytes(b"pinned bytes")
        pin = self.pin(source)
        cache = tmp_path / "cache"
        cache.mkdir()
        (cache / pin.name).write_bytes(b"tampered")
        assert build.cached_pinned_file(pin, cache, kit.copy_fetch({pin.url: source})).read_bytes() == b"pinned bytes"

    def test_a_download_that_is_not_the_pinned_file_is_refused_and_leaves_nothing(self, tmp_path):
        source = tmp_path / "source.bin"
        source.write_bytes(b"pinned bytes")
        pin = self.pin(source)
        source.write_bytes(b"the source moved on")
        cache = tmp_path / "cache"
        with pytest.raises(PinMismatch, match="pinned"):
            build.cached_pinned_file(pin, cache, kit.copy_fetch({pin.url: source}))
        assert list(cache.iterdir()) == []

    def test_the_data_repository_is_taken_from_the_archive_once_and_then_from_the_cache(self, repository, tmp_path):
        pins = kit.data_pins_of(repository["repo"])
        archive = tmp_path / "archive.tar.gz"
        kit.tar_of(repository["repo"], archive)
        asked = []

        def fetch(url, target):
            asked.append(url)
            return kit.copy_fetch({build.DATA_REPO_ARCHIVE_URL: archive})(url, target)

        directory = tmp_path / "cache" / "repo"
        build.cached_data_repo(pins, directory, fetch)
        assert asked == [build.DATA_REPO_ARCHIVE_URL] and (directory / "fungal_BGCs" / "FBGC" / "FBGC00001.gb").is_file()
        build.cached_data_repo(pins, directory, fetch)  # offline now
        assert asked == [build.DATA_REPO_ARCHIVE_URL]
        (directory / "LICENSE").write_text("tampered")
        build.cached_data_repo(pins, directory, fetch)  # one changed file: fetched again, from the archive
        assert len(asked) == 2 and (directory / "LICENSE").read_text(encoding="utf-8") == "MIT License (synthetic)\n"

    def test_a_file_the_archive_holds_with_other_bytes_or_lacks_is_a_pin_mismatch_that_names_it(self, repository, tmp_path):
        pins = kit.data_pins_of(repository["repo"])
        archive = tmp_path / "archive.tar.gz"
        kit.tar_of(repository["repo"], archive)
        wrong = [dataclasses.replace(p, sha256="0" * 64) if p.name == "LICENSE" else p for p in pins]
        with pytest.raises(PinMismatch, match="LICENSE is not the pinned file"):
            build.cached_data_repo(wrong, tmp_path / "c1", kit.copy_fetch({build.DATA_REPO_ARCHIVE_URL: archive}))
        extra = [*pins, PinnedFile("fungal_BGCs/FBGC/FBGC99999.gb", "u", 1, "0" * 64)]
        with pytest.raises(PinMismatch, match="lacks 1 pinned file.*FBGC99999"):
            build.cached_data_repo(extra, tmp_path / "c2", kit.copy_fetch({build.DATA_REPO_ARCHIVE_URL: archive}))


# --------------------------------------------------------------------------------------------------------------------
# The build, the pre-flight and the readers


@pytest.fixture
def world(tmp_path, monkeypatch, repository, taxonomy_index):
    """A complete build in a temporary asset root: the real MIBiG fixture, the synthetic FunBGCs repository, the stand-in refhits."""
    root = tmp_path / "curated_bgc"
    refhits = kit.refhits_for_the_synthetic_world(tmp_path / "refhits", repository)
    archive = tmp_path / "archive.tar.gz"
    kit.tar_of(repository["repo"], archive)
    mibig_pin = PinnedFile(refdb.MIBIG_JSON_5.name, "https://example.invalid/mibig.tar.bz2", JSON5.stat().st_size, hashlib.sha256(JSON5.read_bytes()).hexdigest())
    proteins_pin = PinnedFile("proteins.csv", "https://example.invalid/proteins.csv", repository["proteins"].stat().st_size, hashlib.sha256(repository["proteins"].read_bytes()).hexdigest())
    urls = {mibig_pin.url: JSON5, proteins_pin.url: repository["proteins"], build.DATA_REPO_ARCHIVE_URL: archive}
    monkeypatch.setattr(build, "MIBIG_JSON", mibig_pin)
    monkeypatch.setattr(build, "PROTEINS_CSV", proteins_pin)
    monkeypatch.setattr(build, "read_data_pins", lambda path=None: kit.data_pins_of(repository["repo"]))
    monkeypatch.setattr(refdb, "pinned_taxonomy_sha256", lambda: ARCHIVE_SHA)
    monkeypatch.setenv("FUNSUITE_CURATED_BGC_DIR", str(root))
    monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(refhits))
    monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(tmp_path / "antismash"))
    kcb_dir = kit.kcb_for_the_synthetic_world(tmp_path / "antismash")
    monkeypatch.setattr(kcb_mibig5, "installed_problems", lambda directory: [])  # the real check hashes a 55 MB build against the real pins

    original = build.build_installation  # a test may replace the module's name (the setup step test does)
    # the content manifest of the retired entries' proteins, made from the stand-in NCBI records (the real one is pinned by the maintainer script)
    with tx.Taxonomy(taxonomy_index) as opened:
        pinned = retired_module.translate_all(retired_module.select_retired_fungal(JSON5, opened), lambda accession, start, stop: kit.nuccore_text(accession, kit.RETIRED_RECORDS[accession]))
    pins_file = tmp_path / retired_module.PINS_FILE
    pins_file.write_text(retired_module.pins_text(pinned), encoding="utf-8")
    monkeypatch.setattr(retired_module, "pins_path", lambda: pins_file)
    clients: list[kit.FakeNuccoreClient] = []

    def client() -> kit.FakeNuccoreClient:
        clients.append(kit.FakeNuccoreClient())
        return clients[-1]

    def make(fetch=None, **kwargs):
        kwargs.setdefault("pubchem_client", kit.recorded_client())  # the real client over RECORDED PubChem answers: nothing opens the network
        kwargs.setdefault("nuccore_client", client)  # NCBI's E-utilities are stood in for too
        kwargs.setdefault("makedb", lambda faa, prefix, threads: prefix.with_suffix(".dmnd").write_bytes(b"dmnd"))
        return original(
            root, fetch=fetch or kit.copy_fetch(urls), threads=1, taxonomy_factory=lambda: tx.Taxonomy(taxonomy_index), search=kit.exact_match_search,
            diamond_version=lambda: "2.2.8", **kwargs,
        )

    return {"root": root, "refhits": refhits, "kcb_dir": kcb_dir, "make": make, "urls": urls, "pins_file": pins_file, "clients": clients}


class TestThePositionsOfTheMibigEntriesT625:
    def test_the_proteins_of_an_entry_are_tied_to_its_kcb_genes_by_sequence_and_ordered_by_start(self, world):
        manifest = world["make"]()
        entry = cb.load_mibig_entries(world["root"])["BGC0003307"]
        assert entry.position_basis == "kcb_data" and [p["id"] for p in entry.protein_positions] == ["BGC0003307:AAA1.1", "BGC0003307:AAA2.1", "BGC0003307:AAA3.1"]
        assert [(p["start"], p["end"], p["strand"], p["order"]) for p in entry.protein_positions] == [(3001, 4000, 1, 3), (1501, 2500, -1, 2), (11, 1000, 1, 1)]  # refhits' order PA PB PC is the reverse of the cluster's
        assert cb.load_mibig_entries(world["root"])["BGC0000355"].protein_positions == ()  # no KnownClusterBlast record: no positions, and nothing else changes
        positions = manifest["counts"]["mibig"]["positions"]
        assert positions["entries_with_positions"] == 1 and positions["without_by_reason"] == {"no_kcb_record": ["BGC0000355"]} and positions["genes_with_positions"] == 3
        assert positions["entries_whose_refhits_order_is_not_the_cluster_order"] == 1
        assert manifest["kcb"] == {"release": "5.0rc1 (pre-release)", "database_version": "5.0", "builder_version": "1", "proteins_sha256": hashlib.sha256((world["kcb_dir"] / "proteins.fasta").read_bytes()).hexdigest()}

    def test_the_pre_flight_asks_for_setup_again_when_the_kcb_build_changed_or_is_gone(self, world):
        world["make"]()
        assert check_tool_health("curated_bgc")["ready"] is True
        manifest_file = world["kcb_dir"] / "funsuite_kcb_manifest.json"
        recorded = json.loads(manifest_file.read_text())
        manifest_file.write_text(json.dumps({**recorded, "files": {"proteins.fasta": {"size": 1, "sha256": "0" * 64}}}))
        problems = check_tool_health("curated_bgc")["errors"]
        assert problems and "KnownClusterBlast" in problems[0] and "funsuite setup --tools curated_bgc" in problems[0]
        manifest_file.unlink()
        assert "kcb_mibig5" in check_tool_health("curated_bgc")["errors"][0]

    def test_a_build_without_the_kcb_build_names_the_setup_step_and_writes_nothing(self, world, monkeypatch):
        monkeypatch.undo()  # the real check: the synthetic build is not the pinned one
        monkeypatch.setenv("FUNSUITE_CURATED_BGC_DIR", str(world["root"]))
        monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(world["refhits"]))
        monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(world["kcb_dir"].parents[1]))
        with pytest.raises(RuntimeError, match="kcb_mibig5"):
            world["make"]()
        assert not (world["root"] / "manifest.json").exists()


class TestTheBuild:
    def test_a_build_writes_the_five_tables_and_the_manifest_last(self, world):
        manifest = world["make"]()
        root = world["root"]
        assert sorted(p.name for p in root.iterdir()) == [
            "cache", "compound_conflicts.tsv", "compounds.tsv", "crosswalk.tsv", "funbgcs_clusters.jsonl", "manifest.json", "mibig_entries.jsonl", "mibig_retired.dmnd", "mibig_retired.faa",
        ]
        assert build.TABLES == ("mibig_entries.jsonl", "funbgcs_clusters.jsonl", "crosswalk.tsv", "compounds.tsv", "compound_conflicts.tsv", "mibig_retired.faa")
        assert manifest["tool"] == "curated_bgc" and manifest["builder_version"] == build.BUILDER_VERSION and manifest["schema_version"] == records.SCHEMA_VERSION
        for name in build.TABLES:
            record = manifest["outputs"][name]
            assert record["size"] == (root / name).stat().st_size and record["sha256"] == hashlib.sha256((root / name).read_bytes()).hexdigest()
        assert json.loads((root / "manifest.json").read_text(encoding="utf-8")) == manifest

    def test_the_manifest_records_the_pins_the_parameters_the_taxonomy_and_the_refhits_it_was_built_from(self, world):
        manifest = world["make"]()
        assert manifest["sources"] == build.expected_sources() and manifest["parameters"] == PARAMETERS
        assert manifest["taxonomy"]["source_sha256"] == ARCHIVE_SHA
        assert manifest["diamond_version"] == "2.2.8" and manifest["diamond_options"] == list(crosswalk.search_options(PARAMETERS))
        assert manifest["refhits"]["mibig"]["fasta_sha256"] == hashlib.sha256((world["refhits"] / "mibig.faa").read_bytes()).hexdigest()
        assert manifest["inputs"]["data_repo_files"] == {"genbank": 3, "total": 5}
        assert not any(key in json.dumps(manifest) for key in (str(world["root"]), "build_seconds"))  # no path, no time: the same inputs give the same bytes

    def test_the_counts_are_the_tables_own(self, world):
        counts = world["make"]()["counts"]
        assert counts["mibig"]["entries"] == 6 and counts["mibig"]["by_status"] == {"active": 4, "pending": 1, "retired": 1}
        assert counts["mibig"]["fungal_active_with_proteins"]["entries"] == 2  # the stand-in refhits holds proteins of two entries
        assert counts["funbgcs"]["fbgc_entries"] == 4 and counts["funbgcs"]["position_basis_genbank"] == 3
        assert counts["crosswalk"]["pairs"] == 6 and counts["crosswalk"]["funbgcs_entries_without_a_partner"] == 1  # three active pairs and, since T609, three with the retired entry's proteins
        assert counts["crosswalk"]["query_proteins"] == 8  # the nine proteins of four entries, less the one with an internal stop (refhits left it out)

    def test_the_compound_table_joins_mibig_and_funbgcs_names_and_asks_pubchem_only_for_the_names_that_are_one_compound(self, world):
        manifest = world["make"]()
        compounds = cb.load_compounds(world["root"])
        # MIBiG's fungal active and retired compounds (the pending entry and the Streptomyces one are left out) and the FunBGCs metabolites (the FPROT entry is not a cluster)
        assert sorted(compounds) == [
            "fumiquinazoline a", "fumiquinazoline c", "fumiquinazoline d", "gliotoxin", "gliotoxin a", "harzianum b", "omphalotin", "someotoxin", "someotoxin b", "stopomycin", "xmycin",
        ]
        gliotoxin = compounds[cb.name_key("Gliotoxin")]
        assert (gliotoxin.structure_source, gliotoxin.pubchem_cid, gliotoxin.stereo_discrepancy, gliotoxin.structure_conflict) == ("mibig", 6223, True, False)
        assert gliotoxin.sources == ("funbgcs:FBGC00001", "mibig:BGC0003307")
        assert compounds["harzianum b"].structure_source == "pubchem_name" and compounds["harzianum b"].sources == ("mibig_retired:BGC0001613",)
        assert compounds["xmycin"].structure_source == "none" and compounds["xmycin"].reason == "not_found" and compounds["xmycin"].smiles is None  # invented: PubChem answers 404
        counts = manifest["counts"]["compounds"]
        assert counts["compounds"] == 11 and counts["names"]["ruled_out"] == 0 and counts["by_structure_source"]["none"] == counts["none_by_reason"]["not_found"] == 5
        conflicts = cb.load_compound_conflicts(world["root"])
        assert {(c.compound_key, c.other_source) for c in conflicts if c.compound_key == "gliotoxin"} == {("gliotoxin", "pubchem_cid"), ("gliotoxin", "pubchem_name")}

    def test_the_manifest_records_what_was_asked_of_pubchem_and_every_answer_is_kept_raw_in_the_cache(self, world):
        manifest = world["make"]()
        record = manifest["pubchem"]
        cache = world["root"] / "cache" / "pubchem"
        files = sorted(p.name for p in cache.iterdir())
        assert record["requests"] == len(files) == manifest["counts"]["compounds"]["names"]["asked_by_name"] + 4  # four CIDs of MIBiG's fumiquinazolines and gliotoxin
        assert record["by_kind"] == {"name": record["requests"] - 4, "cid": 4} and set(record["by_http_status"]) == {"200", "404"}
        assert record["retrieved_first"] == record["retrieved_last"] == "2026-10-30" and len(record["responses_sha256"]) == 64 and record["cache"] == "cache/pubchem"
        raw = json.loads((cache / "cid-6223.json").read_text(encoding="utf-8"))
        assert raw["properties"] == ["InChIKey", "SMILES", "MolecularFormula"] and raw["http_status"] == 200 and raw["retrieved"] == "2026-10-30"
        assert "FIVPIPIDMRVLAY-RBJBARPLSA-N" in raw["body"]  # the body as PubChem sent it
        assert manifest["structure_toolkit"] == compounds_module.rdkit_versions() and manifest["sources"]["pubchem"]["service"].startswith("https://pubchem.ncbi.nlm.nih.gov/rest/pug")
        assert manifest["sources"]["pubchem"]["name_rules"]["version"] == "1" and manifest["sources"]["pubchem"]["synonyms"]["rows"] == 1

    def test_a_rebuild_with_an_incomplete_pubchem_cache_may_not_use_the_network_and_says_what_to_run(self, world):
        world["make"]()
        for path in (world["root"] / "cache" / "pubchem").glob("name-*.json"):
            path.unlink()
        with pytest.raises(pc.PubchemError, match="may not use the network.*funsuite setup --tools curated_bgc"):
            world["make"](offline=True)
        assert world["make"]()["pubchem"]["requests"] > 0  # online, the missing answers are asked for again

    def test_a_pubchem_that_is_down_stops_the_build_and_leaves_the_answers_it_had(self, world):
        busy = urllib.error.HTTPError("u", 503, "busy", None, None)

        def opener(http_request, timeout=None):
            raise busy

        client = pc.PubchemClient(opener=opener, sleep=lambda s: None, attempts=2)
        with pytest.raises(pc.PubchemError, match="did not answer"):
            world["make"](pubchem_client=client)
        assert not (world["root"] / "manifest.json").exists() and not [p for p in world["root"].iterdir() if p.name.startswith(".build-")]

    def test_the_crosswalk_finds_the_same_locus_and_the_overlaps(self, world):
        world["make"]()
        rows = cb.load_crosswalk(world["root"])
        assert [(r.funbgcs_entry, r.mibig_entry, r.rank, r.relation, r.shared_genes) for r in rows if r.mibig_status == "active"] == [
            ("FBGC00001", "BGC0003307", 1, "same_locus", 3),
            ("FBGC00002", "BGC0000355", 1, "overlapping_locus", 1),  # a tie on shared genes: the larger fraction of the smaller entry
            ("FBGC00002", "BGC0003307", 3, "overlapping_locus", 1),  # rank 2 is the retired entry's (test_curated_retired.py)
        ]
        partners = cb.crosswalk_partners(rows)
        assert sorted(partners) == ["FBGC00001", "FBGC00002", "FBGC00004"] and partners["FBGC00002"][0].mibig_entry == "BGC0000355"

    def test_the_tables_carry_what_the_entries_and_clusters_are(self, world):
        world["make"]()
        entries = cb.load_mibig_entries(world["root"])
        assert len(entries) == 6 and entries["BGC0003307"].proteins == ("BGC0003307:AAA1.1", "BGC0003307:AAA2.1", "BGC0003307:AAA3.1")
        assert entries["BGC0003307"].protein_source == "mibig_4.0_fasta" and entries["BGC0001613"].donor is False and len(entries["BGC0001613"].proteins) == 3 and entries["BGC0001613"].protein_source == "ncbi_nuccore"
        clusters = cb.load_funbgcs_clusters(world["root"])
        assert sorted(clusters) == ["FBGC00001", "FBGC00002", "FBGC00003", "FBGC00004"] and clusters["FBGC00001"].genes[0].start == 1
        assert [e.accession for e in cb.iter_mibig_entries(world["root"])] == sorted(entries)
        assert [c.fbgc_id for c in cb.iter_funbgcs_clusters(world["root"])] == sorted(clusters)

    def test_an_offline_rebuild_from_the_cache_writes_the_same_bytes(self, world):
        world["make"]()
        names = [*build.TABLES, "manifest.json"]
        before = {n: (world["root"] / n).read_bytes() for n in names}
        for n in names:
            (world["root"] / n).unlink()

        def offline(url, target):
            raise RuntimeError(f"OFFLINE: would download {url}")

        world["make"](fetch=offline, offline=True)  # offline: no download, no PubChem request; the cache holds every answer
        assert {n: (world["root"] / n).read_bytes() for n in names} == before

    def test_a_refhits_whose_funbgcs_sequence_is_not_the_clusters_stops_the_build(self, world):
        refhits = world["refhits"]
        text = (refhits / "funbgcs.faa").read_text(encoding="utf-8").replace(kit.PA, kit.PA[:-1] + "W")
        (refhits / "funbgcs.faa").write_text(text, encoding="utf-8")
        with pytest.raises(RuntimeError, match="PROT000001.*not the proteins.csv sequence"):
            world["make"]()
        assert not (world["root"] / "manifest.json").exists()

    def test_a_build_that_fails_leaves_no_staging_directory(self, world):
        world["make"]()
        refhits = world["refhits"]
        (refhits / "funbgcs.faa").write_text((refhits / "funbgcs.faa").read_text(encoding="utf-8").replace(kit.PA, kit.PA[:-1] + "W"), encoding="utf-8")
        with pytest.raises(RuntimeError):
            world["make"]()
        assert not [p for p in world["root"].iterdir() if p.name.startswith(".build-")]  # the staging directory is gone

    def test_refhits_must_be_installed(self, world, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(tmp_path / "nowhere"))
        with pytest.raises(RuntimeError, match="funsuite setup --tools refhits"):
            world["make"]()

    def test_the_taxonomy_must_be_the_pinned_archive(self, world, monkeypatch):
        monkeypatch.setattr(refdb, "pinned_taxonomy_sha256", lambda: "0" * 64)
        with pytest.raises(RuntimeError, match="not the pinned"):
            world["make"]()


class TestThePreflight:
    def test_a_missing_installation_says_which_command_installs_it(self, world):
        status = build.check_curated_bgc_health()
        assert status["ready"] is False and status["name"] == "curated_bgc"
        assert "funsuite setup --tools curated_bgc" in status["errors"][0] and "nothing is downloaded or built at run time" in status["errors"][0]
        assert "FUNSUITE_CURATED_BGC_DIR names this directory" in status["errors"][0]  # the override is named, never worked around

    def test_a_complete_installation_is_ready(self, world):
        world["make"]()
        status = build.check_curated_bgc_health()
        assert status["ready"] is True and status["errors"] == [] and status["mibig_entries"] == 6 and status["funbgcs_entries"] == 4 and status["crosswalk_pairs"] == 6
        assert status["assets"] == {
            "manifest": True, "mibig_entries.jsonl": True, "funbgcs_clusters.jsonl": True, "crosswalk.tsv": True, "compounds.tsv": True, "compound_conflicts.tsv": True, "mibig_retired.faa": True, "mibig_retired.dmnd": True,
        }
        assert status["compounds"] == 11

    @pytest.mark.parametrize("table", build.TABLES)
    def test_a_changed_table_fails_even_at_the_same_size(self, world, table):
        world["make"]()
        path = world["root"] / table
        data = bytearray(path.read_bytes())
        data[10] = (data[10] + 1) % 256 if data[10] not in (10, 9) else 65
        path.write_bytes(bytes(data))
        status = build.check_curated_bgc_health()
        assert status["ready"] is False and "sha256" in status["errors"][0] and "funsuite setup --tools curated_bgc" in status["errors"][0]

    def test_a_truncated_or_missing_table_fails(self, world):
        world["make"]()
        (world["root"] / "crosswalk.tsv").write_text("x", encoding="utf-8")
        assert "(size)" in build.check_curated_bgc_health()["errors"][0]
        (world["root"] / "crosswalk.tsv").unlink()
        assert "crosswalk.tsv is missing" in build.check_curated_bgc_health()["errors"][0]

    def test_a_manifest_of_another_builder_or_schema_fails(self, world):
        manifest = world["make"]()
        for key in ("builder_version", "schema_version"):
            (world["root"] / "manifest.json").write_text(json.dumps({**manifest, key: "0"}), encoding="utf-8")
            assert "was built by builder" in build.check_curated_bgc_health()["errors"][0]

    def test_other_pins_or_parameters_than_the_packages_fail(self, world, monkeypatch):
        world["make"]()
        monkeypatch.setitem(TOOL_DEFAULTS["curated_bgc"], "crosswalk_min_identity", 90.0)
        assert "built with other parameters" in build.check_curated_bgc_health()["errors"][0]
        monkeypatch.setitem(TOOL_DEFAULTS["curated_bgc"], "crosswalk_min_identity", 95.0)
        monkeypatch.setattr(build, "DATA_REPO_COMMIT", "0" * 40)
        assert "FunBGCs releases" in build.check_curated_bgc_health()["errors"][0]

    def test_other_name_rules_or_another_synonym_table_ask_for_this_step_again(self, world, monkeypatch, tmp_path):
        world["make"]()
        assert build.check_curated_bgc_health()["ready"] is True
        rules = tmp_path / "rules.yaml"
        rules.write_text(compounds_module.resource_path(compounds_module.RULES_FILE).read_text(encoding="utf-8") + "\n# the PI reviewed it\n", encoding="utf-8")
        original = compounds_module.resource_path
        monkeypatch.setattr(compounds_module, "resource_path", lambda name: rules if name == compounds_module.RULES_FILE else original(name))
        status = build.check_curated_bgc_health()
        assert status["ready"] is False and "other name rules or another synonym table" in status["errors"][0] and "funsuite setup --tools curated_bgc" in status["errors"][0]
        monkeypatch.setattr(compounds_module, "resource_path", original)
        synonyms = tmp_path / "synonyms.tsv"
        synonyms.write_text(original(compounds_module.SYNONYMS_FILE).read_text(encoding="utf-8") + "x\tTAFC\t\tn\tapproved\n", encoding="utf-8")
        monkeypatch.setattr(compounds_module, "resource_path", lambda name: synonyms if name == compounds_module.SYNONYMS_FILE else original(name))
        assert "other name rules or another synonym table" in build.check_curated_bgc_health()["errors"][0]

    def test_the_pubchem_cache_is_not_part_of_the_installation_the_preflight_checks(self, world):
        world["make"]()
        for path in (world["root"] / "cache" / "pubchem").iterdir():
            path.unlink()
        assert build.check_curated_bgc_health()["ready"] is True  # the tables are what a run reads; the cache only lets setup rebuild them offline

    def test_a_refhits_rebuilt_with_other_proteins_asks_for_this_step_again(self, world):
        world["make"]()
        refhits = world["refhits"]
        manifest = json.loads((refhits / "manifest.json").read_text(encoding="utf-8"))
        manifest["databases"]["mibig"]["fasta_sha256"] = "1" * 64
        (refhits / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        status = build.check_curated_bgc_health()
        assert status["ready"] is False and "not the ones the tables were built from" in status["errors"][0]
        (refhits / "manifest.json").unlink()
        assert "funsuite setup --tools refhits" in build.check_curated_bgc_health()["errors"][0]

    def test_the_taxonomy_the_taxa_were_resolved_with_must_be_the_pinned_one(self, world, monkeypatch):
        world["make"]()
        monkeypatch.setattr(refdb, "pinned_taxonomy_sha256", lambda: "2" * 64)
        assert "another NCBI Taxonomy" in build.check_curated_bgc_health()["errors"][0]

    def test_the_preflight_runs_nothing_and_downloads_nothing(self, world, monkeypatch):
        world["make"]()
        monkeypatch.setattr(refdb, "download", lambda *a, **k: pytest.fail("a pre-flight downloaded"))
        monkeypatch.setattr(crosswalk, "run_process", lambda *a, **k: pytest.fail("a pre-flight ran a process"))
        assert build.check_curated_bgc_health()["ready"] is True


class TestTheReaders:
    def test_a_missing_table_is_an_error_that_names_the_setup_command(self, tmp_path):
        for loader in (cb.load_mibig_entries, cb.load_funbgcs_clusters, cb.load_crosswalk, cb.load_manifest):
            with pytest.raises(cb.CuratedBgcNotInstalled, match=r"funsuite setup --tools curated_bgc"):
                loader(tmp_path)

    def test_the_manifest_is_readable(self, world):
        manifest = world["make"]()
        assert cb.load_manifest(world["root"]) == manifest

    def test_the_public_names_are_the_ones_the_next_cards_import(self):
        for name in ("load_mibig_entries", "load_funbgcs_clusters", "load_crosswalk", "MibigEntry", "FunbgcsCluster", "FunbgcsGene", "CrosswalkRow", "Compound", "Locus",
                     "a_domain_substrates", "crosswalk_partners", "curated_bgc_root", "check_curated_bgc_health", "bootstrap_curated_bgc",
                     "load_compounds", "load_compound_conflicts", "CuratedCompound", "CompoundConflict", "name_key", "compound_key", "compounds_of_entry", "STRUCTURE_SOURCES"):
            assert name in cb.__all__ and hasattr(cb, name)


# --------------------------------------------------------------------------------------------------------------------
# The setup step


class TestTheSetupStep:
    def test_the_step_requires_refhits_and_taxdump_and_uses_the_diamond_helper(self):
        step = SETUP_STEP_BY_TOOL["curated_bgc"]
        assert step.requires == ("refhits", "taxdump", "kcb_mibig5") and step.helpers == ("mibig_blast",) and step.env is None and step.licensed is False
        assert "curated_bgc" in KNOWN_TOOLS
        assert [s.tool for s in setup_plan(["curated_bgc"])] == ["antismash", "kcb_mibig5", "taxdump", "refhits", "curated_bgc"]

    def test_the_pre_flight_reaches_the_builders_check(self, world):
        status = check_tool_health("curated_bgc")
        assert status["name"] == "curated_bgc" and status["ready"] is False and "funsuite setup --tools curated_bgc" in status["errors"][0]
        world["make"]()
        assert check_tool_health("curated_bgc")["ready"] is True

    def test_setup_keeps_a_complete_installation_and_builds_otherwise(self, world, monkeypatch):
        calls = []
        monkeypatch.setattr(refdb, "check_refhits_health", lambda: {"ready": True, "errors": []})
        monkeypatch.setattr(refdb, "diamond_binary", lambda: "diamond")
        monkeypatch.setattr(build, "build_installation", lambda root, reporter=None, **kw: calls.append(root) or world["make"]())
        assert bootstrap_tool("curated_bgc") is True
        assert calls == [world["root"]]
        assert bootstrap_tool("curated_bgc") is True  # present: not built again
        assert calls == [world["root"]]

    def test_setup_refuses_to_build_from_a_refhits_that_is_not_ready(self, world, monkeypatch):
        monkeypatch.setattr(refdb, "check_refhits_health", lambda: {"ready": False, "errors": ["not installed"]})
        with pytest.raises(RuntimeError, match="funsuite setup --tools refhits"):
            cb.bootstrap_curated_bgc()


def test_only_bgc_annotates_reference_homology_requires_and_reads_the_tables():
    """T598 is the first reader (T600's curated-match decision the second): ``reference_homology`` makes each BGC's similarity to the FunBGCs entries from the curated FunBGCs table, so BGC Annotate's pre-flight
    verifies the tables when that annotator runs and for no other annotator and no other step (T599 and the cards after it will read more: this list moves with them)."""
    from funsuite_bgc_np.setup_tools import required_tools_for_step

    assert "curated_bgc" in required_tools_for_step("bgc_annotate")
    assert "curated_bgc" in required_tools_for_step("bgc_annotate", annotators=["reference_homology"])
    assert "curated_bgc" in required_tools_for_step("bgc_annotate", annotators=["curated_match"])  # T600: the curated-match decision reads the tables too
    for annotator in ("antismash_harvest", "context_ingest", "eggnog_mapper", "kofamscan", "dbcan", "merops", "tcdb"):
        assert "curated_bgc" not in required_tools_for_step("bgc_annotate", annotators=[annotator])
    for step in ("chemical_structure", "chemical_classification", "bioactivity_properties"):
        assert "curated_bgc" not in required_tools_for_step(step)
    readers = sorted(
        p.relative_to(REPO_ROOT / "src" / "funsuite_bgc_np").as_posix()
        for p in (REPO_ROOT / "src" / "funsuite_bgc_np").rglob("*.py")
        if "curated_bgc" not in p.parts and p.name not in ("setup_tools.py", "defaults.py")
        and any(text in p.read_text(encoding="utf-8") for text in ("funsuite_bgc_np.curated_bgc", "from .curated_bgc", "from ..curated_bgc"))
    )
    assert readers == [
        "bgc_annotate/curated_match.py",
        "bgc_annotate/curated_match_annotator.py",
        "bgc_annotate/curated_match_facts.py",  # T601: the curated facts are read from the entries' own records
        "bgc_annotate/funbgcs_entry_similarity.py",
        "bgc_annotate/mibig_entry_similarity.py",  # T615: the entry order and the curated gene names of the MIBiG pairs
        "bgc_annotate/refhits.py",
        "resources/chemical_structure/build_fungal_a_domain_substrates.py",  # T469: a maintainer script that writes a committed table; no step runs it
        "resources/naming/build_compound_stems.py",  # T512: a maintainer script that writes a committed list from the installed tables, run by hand; no pipeline step imports it
    ]  # T600 reads all four tables


# --------------------------------------------------------------------------------------------------------------------
# The real installation (integration tier)


@pytest.mark.integration
def test_the_real_installation_has_the_numbers_of_the_card():
    """Against the installation ``funsuite setup --tools curated_bgc`` made (FUNSUITE_CURATED_BGC_DIR or third_party/curated_bgc): the cards'
    acceptance numbers (T596, T597) and the manifest's agreement with the package's pins."""
    status = build.check_curated_bgc_health()
    if not status["ready"]:
        pytest.skip(f"the curated BGC tables are not installed or not ready: {status['errors']}")
    manifest = cb.load_manifest()
    counts = manifest["counts"]
    assert counts["mibig"]["entries"] == 3173 and counts["mibig"]["by_status"] == {"active": 2598, "pending": 199, "retired": 376}
    fungal = counts["mibig"]["fungal_active_with_proteins"]
    assert (fungal["entries"], fungal["compounds"], fungal["compounds_with_structure"], fungal["entries_with_modules"]) == (451, 900, 806, 102)
    assert counts["funbgcs"]["fbgc_entries"] == 872 and counts["funbgcs"]["position_basis_genbank"] == 800
    entries, clusters, rows = cb.load_mibig_entries(), cb.load_funbgcs_clusters(), cb.load_crosswalk()
    assert len(entries) == 3173 and sum(1 for e in entries.values() if e.donor) == 2598 and all(not e.donor for e in entries.values() if e.status != "active")
    assert all(e.retirement_reasons for e in entries.values() if e.status == "retired")
    gliotoxin = clusters["FBGC00058"]
    assert [g.gene for g in gliotoxin.genes][0] == "gliT" and [g.gene for g in gliotoxin.genes][-1] == "gliZ" and len(gliotoxin.genes) == 12
    assert gliotoxin.genes[0].ncbi_protein_id == "AAW03299.1" and gliotoxin.genes[-1].ncbi_protein_id == "AAW03310.1"
    by_pair = {(r.funbgcs_entry, r.mibig_entry): r for r in rows}
    assert by_pair[("FBGC00058", "BGC0003307")].relation == "same_locus"
    assert by_pair[("FBGC00287", "BGC0001067")].relation == "overlapping_locus" and by_pair[("FBGC00287", "BGC0001037")].relation == "overlapping_locus"
    best = counts["crosswalk"]["best_partner_by_relation"]
    assert best == {"same_locus": 196, "overlapping_locus": 172, "partial_overlap": 14}
    assert os.path.getsize(cb.curated_bgc_root() / "mibig_entries.jsonl") == manifest["outputs"]["mibig_entries.jsonl"]["size"]
    # T597: the compound table. What MIBiG gives is fixed by the pinned archive; what PubChem answered is the cache's (another retrieval day may move a few
    # rows), so those numbers are told by their sums and the named compounds by their facts.
    compounds_counts = counts["compounds"]
    assert compounds_counts["mibig_compounds"] == {
        "mibig_compounds_active": 905, "mibig_compounds_active_with_smiles": 811, "mibig_compounds_retired": 264, "mibig_compounds_retired_with_smiles": 237,
    }
    validation = compounds_counts["name_validation"]
    assert validation["pairs"] == 134 and validation["identical"] + validation["same_skeleton"] + validation["different"] + validation["not_resolved"] == 134
    assert manifest["pubchem"]["requests"] == sum(manifest["pubchem"]["by_kind"].values()) == sum(manifest["pubchem"]["by_http_status"].values())
    assert compounds_counts["pubchem_inchikey_differs_from_rdkit"] == 0
    table, conflicts = cb.load_compounds(), cb.load_compound_conflicts()
    assert len(table) == compounds_counts["compounds"] and all(c.reason for c in table.values() if c.structure_source == "none")
    gliotoxin = table["gliotoxin"]  # MIBiG's SMILES of BGC0003307 and PubChem CID 6223 share the skeleton and differ at one stereocentre
    assert (gliotoxin.structure_source, gliotoxin.skeleton, gliotoxin.pubchem_cid, gliotoxin.structure_conflict) == ("mibig", "FIVPIPIDMRVLAY", 6223, False)
    assert "mibig:BGC0003307" in gliotoxin.sources and "funbgcs:FBGC00058" in gliotoxin.sources
    phomopsin = [c for c in conflicts if c.compound_key == "phomopsin a"]
    assert [(c.chosen_formula, c.other_formula, c.agreement) for c in phomopsin] == [("C18H24O5", "C36H45ClN6O12", "different_structure")]
    assert (table["sphingofungins"].structure_source, table["sphingofungins"].reason) == ("none", "family_plural")
    assert (table["dhn-melanin"].structure_source, table["dhn-melanin"].reason) == ("none", "polymer")
