"""T535 items 2, 3 and 5: the taxon relation (T437) where it was not yet written.

* item 2: the MIBiG entry a KnownClusterBlast hit names gets ``taxon_relation`` / ``non_independent`` / ``self_match`` / ``conspecific_match`` (``bgc_annotate/kcb_entry_taxon.py``), and
  the BGC's analogue reads them;
* item 3: ``fs_level_independent`` in the GFF3 / GenBank and ``annotation_level_independent_E1..E5`` in the BGC table;
* item 5: ``funsuite refhits`` writes the relation columns when a genome taxon is known (a sample's, or ``--tax-id`` of a FASTA).

The unit tier runs no tool and reads no installation: a SYNTHETIC NCBI taxonomy (``taxon_testkit``: Fictomyces alpha, strains X1 and X2, genus Fictomyces, ...), a synthetic curated MIBiG table
(``curated_match_testkit``) and DIAMOND 2.2.8's real tables of nine A. fumigatus proteins (the fixture of ``test_annotation_refhits.py``) for the standalone command. The expectations are counted
here by hand, from the tree above.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from Bio import SeqIO

import curated_match_testkit as kit
import taxon_testkit
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np import taxon_relation as taxrel
from funsuite_bgc_np import taxonomy as tx
from funsuite_bgc_np.bgc_annotate import kcb_entry_taxon as kcb
from funsuite_bgc_np.bgc_annotate import refhits
from funsuite_bgc_np.bgc_annotate.export import ANNOTATION_FEATURE_COLUMNS
from funsuite_bgc_np.bgc_annotate.curated_match import TaxonomyRelations
from funsuite_bgc_np.bgc_annotate.mibig_entry_similarity import choose_analogue
from funsuite_bgc_np.bgc_annotate.refhits import read_query_fasta, run_refhits
from funsuite_bgc_np.consolidation.models import (
    BGC_ANNOTATION_EXPORT_FIELDS,
    BgcAnnotateReport,
    EVIDENCE_LEVELS,
    GENE_ANNOTATION_EXPORT_FIELDS,
    bgc_annotation_export_facts,
    gene_annotation_export_facts,
)
from funsuite_bgc_np.reporting import TimeLimit
from test_annotation_export import (
    ANNOTATED_GENES_TSV,
    ANNOTATED_GFF3,
    ANNOTATED_TSV,
    BGC_1,
    BGC_2,
    EVIDENCE,
    _bgc,
    _export,
    _first_cds_segments,
    _gene,
    _genes,
    _report,
    _tsv,
    _write_tree,
)
from test_annotation_refhits import FixtureSearch, _fixture_rows, _proteins

REPO_ROOT = Path(__file__).resolve().parents[1]


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


# the tree of ``taxon_testkit``: a genome that is strain X1 (20) of Fictomyces alpha (19), genus Fictomyces (17), family 16, order 15
STRAIN_X1, STRAIN_X2, SPECIES_ALPHA, SPECIES_BETA, SPECIES_EPSILON, SPECIES_DELTA, SPECIES_GAMMA = 20, 26, 19, 21, 54, 52, 43


@pytest.fixture
def taxonomy(tmp_path: Path):
    directory = taxon_testkit.write_taxonomy(tmp_path / "tax")
    with tx.Taxonomy(directory / tx.INDEX_FILE) as opened:
        yield opened


def context(taxonomy, taxid: int | None = STRAIN_X1) -> taxrel.RelationContext:
    return taxrel.RelationContext.build(taxonomy, {"tax_id": taxid} if taxid is not None else {})


# --------------------------------------------------------------------------------------------------------------------
# item 2: the two flags and the relation of a KnownClusterBlast hit's entry


class TestTheFlags:
    @pytest.mark.parametrize(
        "code, basis, expected",
        [
            ("R0", "same_taxid_own_record", (True, True)),
            ("R1", "same_taxid", (True, True)),
            ("R2", "same_taxid_species_level", (True, True)),  # both recorded at the species rank with one taxid: the same taxid
            ("R2", "same_species", (False, True)),  # another strain of the species
            ("R3", "same_genus", (False, False)),
            ("R4", "same_family", (False, False)),
            ("R4", "same_order", (False, False)),
            ("R5", "other_order", (False, False)),
            ("not_assessed", "genome_taxon_not_recorded", (None, None)),  # nothing is said: never False
            ("not_assessed", "reference_taxon_unresolved", (None, None)),
            ("R9", "nonsense", (None, None)),
        ],
    )
    def test_self_is_the_same_taxid_and_conspecific_the_same_species(self, code, basis, expected):
        assert taxrel.match_flags(code, basis) == expected

    def test_the_flags_follow_the_relation_the_taxonomy_gives(self, taxonomy):
        """Counted from the synthetic tree: the genome is strain X1; the entry organism is, in turn, X1 itself, its sister strain X2, its species, a sister species, a species of another genus of the
        family, of another family of the order and of another order."""
        ctx = context(taxonomy)
        seen = {}
        for name, taxid in (("self", STRAIN_X1), ("sister strain", STRAIN_X2), ("species", SPECIES_ALPHA), ("genus", SPECIES_BETA), ("family", SPECIES_EPSILON), ("order", SPECIES_DELTA), ("other", SPECIES_GAMMA)):
            found, _ = ctx.relation({"taxon_id": taxid}, None, None, None)
            seen[name] = (found.code, taxrel.match_flags(found.code, found.basis), found.non_independent)
        assert seen == {
            "self": ("R1", (True, True), True),  # the same strain taxid; a KnownClusterBlast hit has no identity, so R0 cannot be reached
            "sister strain": ("R2", (False, True), True),
            "species": ("R2", (False, True), True),
            "genus": ("R3", (False, False), False),
            "family": ("R4", (False, False), False),
            "order": ("R4", (False, False), False),
            "other": ("R5", (False, False), False),
        }
        # a genome recorded at the species rank meets the entry of the same species taxid: the same taxid
        species_genome = context(taxonomy, SPECIES_ALPHA)
        found, _ = species_genome.relation({"taxon_id": SPECIES_ALPHA}, None, None, None)
        assert (found.code, found.basis, taxrel.match_flags(found.code, found.basis)) == ("R2", "same_taxid_species_level", (True, True))


def _entries():
    """A synthetic curated MIBiG table: the entries of the organisms above, one that records no taxid and one retired."""
    return [
        kit.mibig_entry("BGC0000001", [kit.PKS, kit.OMT], taxid=STRAIN_X1),
        kit.mibig_entry("BGC0000002", [kit.PKS, kit.OMT], taxid=STRAIN_X2),
        kit.mibig_entry("BGC0000003", [kit.PKS, kit.OMT], taxid=SPECIES_GAMMA),
        kit.mibig_entry("BGC0000004", [kit.PKS, kit.OMT], taxid=None),
        kit.mibig_entry("BGC0000005", [kit.PKS, kit.OMT], taxid=SPECIES_BETA, status="retired"),
    ]


def _kcb(accession: str, **extra: Any) -> SimpleNamespace:
    """A ``mibig_hit`` row as ``context_ingest`` writes it (its attributes are the ones the stamp and the analogue read)."""
    q = {"accession": accession, "label_eligible": True, "similarity_one_to_one": 90, "ref_genes_total": 5, "ref_genes_matched": 4, **extra}
    return SimpleNamespace(feature_type="mibig_hit", feature_id=f"MIBiG:{accession.partition('.')[0]}", feature_label="x", db_version="5.0rc1 (pre-release)", evidence_id=f"e-{accession}", qualifiers=q)


class TestTheStampOfAKnownClusterBlastRow:
    def test_each_row_gets_its_entrys_relation_and_the_flags_from_the_curated_table(self, taxonomy):
        ctx = context(taxonomy)
        catalog = kit.catalog(mibig=_entries())
        rows = [_kcb("BGC0000001.5"), _kcb("BGC0000002.3"), _kcb("BGC0000003.1"), _kcb("BGC0000004.2"), _kcb("BGC0000005.1"), _kcb("BGC9999999.1")]
        other = SimpleNamespace(feature_type="mibig_entry_similarity", qualifiers={"mibig_accession": "BGC0000001"})
        tally = kcb.stamp_rows([*rows, other], catalog, TaxonomyRelations(ctx), ctx.provenance.get("snapshot_date"))
        got = {r.qualifiers["accession"]: r.qualifiers for r in rows}
        pick = lambda q: (q["taxon_relation"], q["taxon_relation_basis"], q["non_independent"], q["self_match"], q["conspecific_match"], q["entry_taxid"])  # noqa: E731
        assert pick(got["BGC0000001.5"]) == ("R1", "same_taxid", True, True, True, STRAIN_X1)
        assert pick(got["BGC0000002.3"]) == ("R2", "same_species", True, False, True, STRAIN_X2)
        assert pick(got["BGC0000003.1"]) == ("R5", "other_order", False, False, False, SPECIES_GAMMA)
        assert pick(got["BGC0000004.2"]) == ("not_assessed", "entry_records_no_taxid", None, None, None, None)  # no taxid, no guess from the name
        assert pick(got["BGC0000005.1"]) == ("R3", "same_genus", False, False, False, SPECIES_BETA)  # a retired entry is related too: the status is the label rule's, not the taxon's
        assert pick(got["BGC9999999.1"]) == ("not_assessed", kcb.BASIS_NOT_IN_TABLE, None, None, None, None)
        assert got["BGC0000001.5"]["entry_taxid_source"] == kcb.ENTRY_TAXID_SOURCE and got["BGC0000004.2"]["entry_taxid_source"] is None
        assert got["BGC0000001.5"]["taxon_relation_method"] == "funsuite-heuristic:taxon-relation" and got["BGC0000001.5"]["taxonomy_snapshot"] == "2000-01-01"
        # the other row is untouched, and the tally is counted from the rows above
        assert other.qualifiers == {"mibig_accession": "BGC0000001"}
        assert tally.record() == {
            "stamped": True,
            "rows": 6,
            "rows_by_relation": {"R1": 1, "R2": 1, "R3": 1, "R5": 1, "not_assessed": 2},
            "rows_non_independent": 2,
            "rows_self_match": 1,
            "rows_self_match_same_locus_record": 0,
            "rows_conspecific_match": 2,
            "entries_not_in_curated_table": ["BGC9999999"],
            "method": "funsuite-heuristic:taxon-relation",
            "rule_version": "2",
        }

    def test_a_genome_with_no_taxon_gives_every_row_not_assessed_never_a_false_flag(self, taxonomy):
        ctx = context(taxonomy, None)
        row = _kcb("BGC0000001.5")
        kcb.stamp_rows([row], kit.catalog(mibig=_entries()), TaxonomyRelations(ctx), None)
        q = row.qualifiers
        assert (q["taxon_relation"], q["taxon_relation_basis"], q["non_independent"], q["self_match"], q["conspecific_match"]) == ("not_assessed", "genome_taxon_not_recorded", None, None, None)

    def test_the_analogue_carries_the_relation_the_stamp_wrote(self, taxonomy):
        """The BGC's analogue (T480) reads the row's qualifiers: KnownClusterBlast's hit to the genome's own strain is flagged non-independent, one to another order is not, one unstamped is null."""
        ctx = context(taxonomy)
        catalog = kit.catalog(mibig=_entries())
        own, far, unstamped = _kcb("BGC0000001.5", similarity_one_to_one=95), _kcb("BGC0000003.1", similarity_one_to_one=80), _kcb("BGC0000002.3", similarity_one_to_one=70)
        kcb.stamp_rows([own, far], catalog, TaxonomyRelations(ctx), "2000-01-01")
        analogue = choose_analogue([own, far, unstamped], {"knownclusterblast": True})
        assert analogue.status == "chosen" and analogue.analogue.accession == "BGC0000001.5"
        assert (analogue.analogue.source, analogue.analogue.taxon_relation, analogue.analogue.non_independent) == ("knownclusterblast", "R1", True)
        by_accession = {hit.accession: (hit.taxon_relation, hit.non_independent) for hit in analogue.alternatives}
        assert by_accession == {"BGC0000003.1": ("R5", False), "BGC0000002.3": (None, None)}  # the row with no stamp is "not recorded", read as not assessed

    def test_the_taxid_half_of_self_match_names_its_basis(self, taxonomy):
        row = _kcb("BGC0000001.5")
        kcb.stamp_rows([row], kit.catalog(mibig=_entries()), TaxonomyRelations(context(taxonomy)), None)
        q = row.qualifiers
        assert (q["self_match"], q["self_match_basis"], q["same_locus_record"], q["taxon_relation_by_taxa"]) == (True, "same_taxid", None, None)  # no record ids given: not checked
        sister = _kcb("BGC0000002.3")
        kcb.stamp_rows([sister], kit.catalog(mibig=_entries()), TaxonomyRelations(context(taxonomy)), None, ["scaf1"])
        assert (sister.qualifiers["self_match"], sister.qualifiers["self_match_basis"], sister.qualifiers["same_locus_record"]) == (False, None, [])  # checked, none shared

    def test_bare_accession_takes_the_entry_version_off(self):
        assert [kcb.bare_accession(a) for a in ("BGC0000355.5", "BGC0000355", "BGC0000355.12")] == ["BGC0000355"] * 3

    def test_the_stamp_does_not_move_an_evidence_id(self, taxonomy):
        ctx = context(taxonomy)
        row = _kcb("BGC0000001.5")
        before = row.evidence_id
        kcb.stamp_rows([row], kit.catalog(mibig=_entries()), TaxonomyRelations(ctx), None)
        assert row.evidence_id == before


# --------------------------------------------------------------------------------------------------------------------
# item 3: the exports


def _with_independent(genes, levels: dict[str, str | None]):
    """``genes`` with the ``level_independent`` of ``levels`` (a locus tag without an entry keeps ``None``: not assessed)."""
    return [g.model_copy(update={"level_independent": levels.get(g.locus_tag)}) for g in genes]


def _independent_report():
    """TST_0001 stays E3, TST_0002 is E5 either way and TST_0003 falls from E1 to E2: BGC_1's three genes are all assessed, so it has counts of its own. TST_0004 (BGC_2) is not assessed, so BGC_2 has none."""
    genes = _with_independent(_genes(), {"TST_0001": "E3", "TST_0003": "E2", "TST_0002": "E5"})
    by_tag = {g.locus_tag: g for g in genes}
    first = _bgc(BGC_1, [by_tag[t] for t in ("TST_0001", "TST_0002", "TST_0003")], tailoring_profile={"cytochrome_p450": 1}, level_counts_independent={"E1": 0, "E2": 1, "E3": 1, "E4": 0, "E5": 1})
    second = _bgc(BGC_2, [by_tag[t] for t in ("TST_0003", "TST_0004")], tc_families=["2.A.1"])
    report = _report(genes).model_copy(update={"bgcs": [first, second]})
    return BgcAnnotateReport.model_validate(report.model_dump(mode="json"))  # the contract checks that the counts are the genes' (T437)


class TestTheExports:
    def test_the_field_lists_name_the_new_columns_beside_the_levels(self):
        assert GENE_ANNOTATION_EXPORT_FIELDS[GENE_ANNOTATION_EXPORT_FIELDS.index("fs_level") + 1] == "fs_level_independent"
        columns = list(BGC_ANNOTATION_EXPORT_FIELDS)
        start = columns.index("annotation_level_E5") + 1
        assert columns[start : start + 5] == [f"annotation_level_independent_{level}" for level in EVIDENCE_LEVELS]

    def test_a_gene_writes_its_independent_level_only_when_it_has_one(self):
        assessed = _gene("TST_0001", [BGC_1], role="tailoring", level="E3", level_independent="E5", evidence_ids=list(EVIDENCE[:1]))
        unassessed = _gene("TST_0002", [BGC_1], role="tailoring", level="E3", evidence_ids=list(EVIDENCE[:1]))
        assert gene_annotation_export_facts(assessed)["fs_level_independent"] == "E5" and gene_annotation_export_facts(assessed)["fs_level"] == "E3"
        assert "fs_level_independent" not in gene_annotation_export_facts(unassessed)  # not assessed (or a report from before T437): nothing, never a copy of fs_level
        # the keys keep the order of GENE_ANNOTATION_EXPORT_FIELDS
        order = [name for name in GENE_ANNOTATION_EXPORT_FIELDS if name in gene_annotation_export_facts(assessed)]
        assert list(gene_annotation_export_facts(assessed)) == order

    def test_a_bgc_writes_its_counts_only_when_every_gene_is_assessed(self):
        report = _independent_report()
        first, second = report.bgcs
        assert {k: v for k, v in bgc_annotation_export_facts(first).items() if k.startswith("annotation_level_independent_")} == {
            "annotation_level_independent_E1": "0",
            "annotation_level_independent_E2": "1",
            "annotation_level_independent_E3": "1",
            "annotation_level_independent_E4": "0",
            "annotation_level_independent_E5": "1",
        }
        assert not [k for k in bgc_annotation_export_facts(second) if k.startswith("annotation_level_independent_")]

    def test_the_files_carry_them_beside_the_level(self, tmp_path: Path):
        sample = _write_tree(tmp_path / "results")
        exports, _ = _export(sample, _independent_report())
        # the BGC table: the five columns right after the level counts, filled for BGC_1 and empty for BGC_2
        rows = _tsv(exports / ANNOTATED_TSV)
        header = rows[0]
        assert header[header.index("annotation_level_E5") + 1 : header.index("annotation_level_E5") + 6] == [f"annotation_level_independent_{level}" for level in EVIDENCE_LEVELS]
        cells = [dict(zip(header, row, strict=True)) for row in rows[1:]]
        assert [cells[0][f"annotation_level_independent_{level}"] for level in EVIDENCE_LEVELS] == ["0", "1", "1", "0", "1"]
        assert [cells[1][f"annotation_level_independent_{level}"] for level in EVIDENCE_LEVELS] == [""] * 5
        # the GFF3: the attribute on the CDS line of the genes that have one, none on the others
        cds = _first_cds_segments((exports / ANNOTATED_GFF3).read_text(encoding="utf-8").splitlines())
        assert (cds[f"{BGC_1}_TST_0001.cds"]["fs_level"], cds[f"{BGC_1}_TST_0001.cds"]["fs_level_independent"]) == ("E3", "E3")
        assert (cds[f"{BGC_1}_TST_0003.cds"]["fs_level"], cds[f"{BGC_1}_TST_0003.cds"]["fs_level_independent"]) == ("E1", "E2")
        assert "fs_level_independent" not in cds[f"{BGC_2}_TST_0004.cds"]  # not assessed
        assert [a for a in cds[f"{BGC_1}_TST_0003.cds"] if a.startswith("fs_level")] == ["fs_level", "fs_level_independent"]  # beside, in that order
        # the GenBank of each BGC: the qualifier, matched by locus tag
        record = SeqIO.read(str(exports / "clusters" / f"{BGC_1}.gbk"), "genbank")
        qualifiers = {f.qualifiers["locus_tag"][0]: f.qualifiers for f in record.features if f.type == "CDS"}
        assert qualifiers["TST_0003"]["fs_level"] == ["E1"] and qualifiers["TST_0003"]["fs_level_independent"] == ["E2"]
        assert "fs_level_independent" not in SeqIO.read(str(exports / "clusters" / f"{BGC_2}.gbk"), "genbank").features[-1].qualifiers

    def test_the_gene_table_carries_the_independent_level_right_after_the_level_t731(self, tmp_path: Path):
        sample = _write_tree(tmp_path / "results")
        exports, _ = _export(sample, _independent_report())
        rows = _tsv(exports / ANNOTATED_GENES_TSV)
        header = rows[0]
        assert header[header.index("level") + 1] == "level_independent" and list(header) == list(ANNOTATION_FEATURE_COLUMNS)
        cells = {(row[header.index("bgc_id")], row[header.index("locus_tag")]): row for row in rows[1:]}
        pick = lambda key: (cells[key][header.index("level")], cells[key][header.index("level_independent")])  # noqa: E731
        assert pick((BGC_1, "TST_0001")) == ("E3", "E3") and pick((BGC_1, "TST_0003")) == ("E1", "E2") and pick((BGC_1, "TST_0002"))[1] == "E5"
        assert pick((BGC_2, "TST_0004"))[1] == ""  # not assessed: an empty cell, never a copy of the level
        # a report from before T437 has no value in any row
        older, _ = _export(_write_tree(tmp_path / "older"))
        old_rows = _tsv(older / ANNOTATED_GENES_TSV)
        assert {row[old_rows[0].index("level_independent")] for row in old_rows[1:]} == {""}

    def test_a_report_with_no_independent_level_writes_none_of_it_into_a_gene(self, tmp_path: Path):
        sample = _write_tree(tmp_path / "results")
        exports, _ = _export(sample)
        text = (exports / ANNOTATED_GFF3).read_text(encoding="utf-8")
        assert "fs_level_independent" not in text
        rows = _tsv(exports / ANNOTATED_TSV)
        header = rows[0]
        assert {row[header.index(f"annotation_level_independent_{level}")] for row in rows[1:] for level in EVIDENCE_LEVELS} == {""}

    def test_the_data_dictionary_and_the_web_describe_the_new_names(self):
        dictionary = (REPO_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
        assert "| `fs_level_independent` |" in dictionary and "annotation_level_independent_<level>" in dictionary
        assert re.search(r"annotation_level_independent_", (REPO_ROOT / "docs" / "bgc_annotate.md").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------------------------------------
# item 5: the standalone `funsuite refhits`


def _fasta(tmp_path: Path):
    from funsuite_bgc_np.annotation_contract import sequence_key

    query = tmp_path / "q.faa"
    query.write_text("".join(f">{sequence_key(seq)} {tag}\n{seq}\n" for tag, seq in _proteins().items()), encoding="utf-8")
    proteins, _ = read_query_fasta(query)
    return proteins


# the organisms of the fixture's references and the taxids the synthetic tree below gives them (a copy of the hold-out test's table)
AF293, SPECIES_FUMIGATUS, USTUS, NIDULANS, AETHIOPICUM = 330879, 746128, 40382, 227321, 36650
TAXA = (
    (SPECIES_FUMIGATUS, 17, "species", "Aspergillus fumigatus"),
    (AF293, SPECIES_FUMIGATUS, "strain", "Aspergillus fumigatus Af293"),
    (USTUS, 17, "species", "Aspergillus ustus"),
    (NIDULANS, 17, "species", "Aspergillus nidulans FGSC A4"),
    (AETHIOPICUM, 42, "species", "Penicillium aethiopicum"),
)
NAMES = {
    "Aspergillus fumigatus Af293": AF293,
    "Aspergillus ustus 3.3904": USTUS,
    "Aspergillus nidulans FGSC A4": NIDULANS,
    "Penicillium aethiopicum": AETHIOPICUM,
    "Penicillium aethiopicum IBT 5753": AETHIOPICUM,
}


def _expected_relation(taxid: int | None, identity: float, q_cov: float, t_cov: float) -> str:
    """The relation of a reference of ``taxid`` to a genome that is Af293 (a strain of Aspergillus fumigatus), counted by hand from the tree above."""
    if taxid not in (AF293, SPECIES_FUMIGATUS, USTUS, NIDULANS, AETHIOPICUM):
        return "not_assessed"  # no taxid, or a taxid the synthetic taxonomy does not hold (a real organism of the fixture): it does not resolve, so nothing is said
    if taxid == AF293:
        return "R0" if identity >= 0.98 and min(q_cov, t_cov) >= 0.95 else "R1"
    if taxid == SPECIES_FUMIGATUS:
        return "R2"
    if taxid in (USTUS, NIDULANS):
        return "R3"
    return "R5"  # Penicillium aethiopicum lies under another order of the synthetic tree


class TestTheStandaloneCommandWritesTheRelation:
    def _run(self, tmp_path, monkeypatch, taxid: int | None):
        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
        proteins = _fasta(tmp_path)
        if taxid is None:
            return run_refhits(proteins, tmp_path / "out", 2, fresh_limit(), search=FixtureSearch())
        with tx.Taxonomy.open_installed() as taxonomy:
            return run_refhits(proteins, tmp_path / "out", 2, fresh_limit(), search=FixtureSearch(), relations=taxrel.RelationContext.build(taxonomy, {"tax_id": taxid}))

    def test_with_a_genome_taxon_every_hit_has_its_relation_and_the_record_counts_them(self, tmp_path, monkeypatch):
        record = self._run(tmp_path, monkeypatch, AF293)
        rows = list(csv.DictReader((tmp_path / "out" / refhits.STANDALONE_TABLE).open(encoding="utf-8"), delimiter="\t"))
        assert list(rows[0]) == list(refhits.STANDALONE_COLUMNS) and list(refhits.RELATION_COLUMNS) == list(refhits.STANDALONE_COLUMNS)[-len(refhits.RELATION_COLUMNS) :]
        # counted by hand: each reference's taxid (its record's, else the name MITE and FunBGCs give), its hit's identity and coverages, the tree's lineages
        from test_reference_holdout import _hits, _taxid

        expected: dict[tuple[str, str, str], str] = {}
        for item in _hits():
            hit = item["hit"]
            expected[(item["db"], hit["qseqid"], hit["sseqid"])] = _expected_relation(_taxid(item["meta"]), hit["pident"] / 100.0, hit["qcovhsp"] / 100.0, hit["scovhsp"] / 100.0)
        assert len(rows) == _fixture_rows() == len(expected)
        titles = {source.title: source.key for source in refdb.SOURCES}
        by_key = {}
        for row in rows:
            by_key[(titles[row["database"]], row["query"], row["reference_id"])] = row
        for key, relation in expected.items():
            row = by_key[key]
            assert row["taxon_relation"] == relation, key
            assert row["taxon_relation_name"] == taxrel.RELATION_NAMES[relation]
            assert row["non_independent"] == ("true" if relation in ("R0", "R1", "R2") else "false")  # as the annotator's ref_hit rows write it (T437): a relation not assessed is not non-independent
        assert {r["taxon_relation"] for r in rows} == set(expected.values()) and len(set(expected.values())) >= 4  # the fixture holds the genome's strain, its species, its genus and another order
        block = record["taxon_relation"]
        assert block["assessed"] is True and block["genome_taxon"]["taxid"] == AF293
        assert block["hits_by_relation"] == dict(sorted({r: list(expected.values()).count(r) for r in set(expected.values())}.items()))
        assert block["hits_non_independent"] == sum(1 for relation in expected.values() if relation in ("R0", "R1", "R2"))

    def test_with_no_genome_taxon_the_columns_are_empty_and_the_record_says_why(self, tmp_path, monkeypatch):
        record = self._run(tmp_path, monkeypatch, None)
        rows = list(csv.DictReader((tmp_path / "out" / refhits.STANDALONE_TABLE).open(encoding="utf-8"), delimiter="\t"))
        assert len(rows) == _fixture_rows() and {row[column] for row in rows for column in refhits.RELATION_COLUMNS} == {""}
        assert record["taxon_relation"]["assessed"] is False and "--tax-id" in record["taxon_relation"]["reason"]

    def test_a_hold_out_gives_the_same_relation_columns(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import reference_holdout as rh

        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
        proteins = _fasta(tmp_path)
        with tx.Taxonomy.open_installed() as taxonomy:
            relations = taxrel.RelationContext.build(taxonomy, {"tax_id": AF293})
            flt = rh.HoldoutFilter(rh.HoldoutRequest("species"), relations, taxonomy)
            record = run_refhits(proteins, tmp_path / "out", 2, fresh_limit(), search=FixtureSearch(), holdout=flt)
        rows = list(csv.DictReader((tmp_path / "out" / refhits.STANDALONE_TABLE).open(encoding="utf-8"), delimiter="\t"))
        assert record["taxon_relation"]["assessed"] is True and {r["taxon_relation"] for r in rows}.isdisjoint({"R0", "R1", "R2"})  # the species is held out


class TestTheCommandLine:
    def _main(self, monkeypatch, tmp_path, *argv: str, sample: Path | None = None):
        from funsuite_bgc_np import cli

        seen: dict[str, Any] = {}

        def fake_run(proteins, out_dir, **kwargs):
            seen.update(kwargs)
            return {"hits": 0, "queries_with_hit": 0, "queries": len(proteins), "tool_version": "x", "level_hints": {}, "wall_time_s": 0}

        monkeypatch.setattr(cli, "run_refhits", fake_run)
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
        tmp_path.mkdir(parents=True, exist_ok=True)
        if sample is not None:
            cli.main(["refhits", str(sample), "--log-dir", str(tmp_path / "logs"), *argv])
            return seen
        query = tmp_path / "q.faa"
        query.write_text(">p1\nMKVLAAGIVALLLAAGSQA\n", encoding="utf-8")
        cli.main(["refhits", "--fasta", str(query), "-o", str(tmp_path / "out"), "--log-dir", str(tmp_path / "logs"), *argv])
        return seen

    def test_a_sample_gives_the_relation_from_its_own_taxon_and_one_that_records_none_asks_for_no_taxonomy(self, tmp_path, monkeypatch):
        from test_annotation_refhits import _tree

        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
        with_taxon = _tree(tmp_path / "a", {"tax_id": f"taxon:{AF293}", "organism": "Aspergillus fumigatus Af293", "strain": "Af293"})
        seen = self._main(monkeypatch, tmp_path / "logs_a", sample=with_taxon)
        assert seen["relations"].sample.taxid == AF293 and seen["identities"] is not None
        # a sample that records neither a taxid nor an organism has no genome taxon: no relation, and the taxonomy is not opened (an uninstalled one cannot fail it)
        monkeypatch.delenv("FUNSUITE_TAXDUMP_DIR")
        without = _tree(tmp_path / "b", None)
        assert self._main(monkeypatch, tmp_path / "logs_b", sample=without)["relations"] is None
        with pytest.raises(SystemExit):  # --tax-id names the genome of a FASTA only
            self._main(monkeypatch, tmp_path / "logs_c", "--tax-id", "330879", sample=with_taxon)

    def test_tax_id_builds_the_relation_context_and_no_tax_id_builds_none(self, tmp_path, monkeypatch):
        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
        asked = self._main(monkeypatch, tmp_path / "a", "--tax-id", f"taxon:{AF293}")
        assert asked["relations"].sample.taxid == AF293 and asked["holdout"] is None
        plain = self._main(monkeypatch, tmp_path / "b")
        assert plain["relations"] is None and plain["holdout"] is None

    def test_a_taxid_the_pinned_taxonomy_does_not_know_is_refused_never_run_as_not_assessed(self, tmp_path, monkeypatch, capsys):
        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
        for bad in ("999999999", "abc"):
            with pytest.raises(SystemExit) as stop:
                self._main(monkeypatch, tmp_path / bad, "--tax-id", bad)
            assert stop.value.code == 2
        assert "--tax-id 999999999" in capsys.readouterr().err

    def test_the_help_names_the_columns_and_the_adapter_passes_the_taxid(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        subparsers = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
        text = " ".join(subparsers.choices["refhits"].format_help().split())
        assert "taxon_relation" in text and "non_independent" in text and "empty" in text
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from factory import ToolAdapterFactory
        finally:
            sys.path.remove(str(REPO_ROOT / "workflow" / "scripts"))
        adapter = ToolAdapterFactory.get_adapter("refhits", timeout_min=30)
        seen: list[list[str]] = []
        monkeypatch.setattr(adapter, "_execute_command", lambda cmd, log_file=None: seen.append(cmd))
        adapter.run(tmp_path / "p.faa", tmp_path / "out", config={"tax_id": 330879})
        adapter.run(tmp_path / "S1", tmp_path / "out", config={"tax_id": 330879})  # a sample records its own taxon: --tax-id is for a FASTA
        assert seen[0][:6] == ["funsuite", "refhits", "--fasta", str(tmp_path / "p.faa"), "--tax-id", "330879"]
        assert "--tax-id" not in seen[1]


class TestAHitToAnEntryOnTheGenomesOwnRecordT731:
    """T731 item 3 (board decision 83, the user's decision of 2026-11-07: the same assembly counts as a self-match): an entry whose locus accession is one of the genome's own record ids, the version suffix taken
    off, is the genome's own cluster whatever its taxid says; the relation is R0 (T437's own record; the user confirmed it, "Keep R0", 2026-11-07, board decision 83). Another contig of the same assembly,
    or another assembly of the same BioSample, needs an NCBI assembly lookup at setup and is not built."""

    @staticmethod
    def _catalog():
        return kit.catalog(
            mibig=[
                kit.mibig_entry("BGC0000011", [kit.PKS, kit.OMT], taxid=SPECIES_GAMMA, locus="AY838877.1"),  # curated under another species, on a record of the genome
                kit.mibig_entry("BGC0000012", [kit.PKS, kit.OMT], taxid=STRAIN_X1, locus="CM000169.1"),  # the genome's strain, on a record the genome does not hold
            ]
        )

    def test_a_shared_record_makes_the_hit_the_genomes_own_whatever_the_taxid_says(self, taxonomy):
        ctx = context(taxonomy)
        shared, other = _kcb("BGC0000011.2"), _kcb("BGC0000012.1")
        tally = kcb.stamp_rows([shared, other], self._catalog(), TaxonomyRelations(ctx), "2000-01-01", ["AY838877.1", "NC_000001.1"])
        q = shared.qualifiers
        assert (q["taxon_relation"], q["taxon_relation_name"], q["taxon_relation_basis"], q["non_independent"]) == ("R0", "own_record", "same_locus_record", True)
        assert (q["self_match"], q["self_match_basis"], q["conspecific_match"]) == (True, "same_locus_record", True)
        assert q["same_locus_record"] == [{"entry_locus": "AY838877.1", "genome_record": "AY838877.1"}]
        assert q["taxon_relation_by_taxa"] == {"relation": "R5", "basis": "other_order"}  # what the taxa said stays
        assert q["entry_taxid"] == SPECIES_GAMMA  # the entry's own taxid is recorded as it is
        o = other.qualifiers  # the same strain by taxid, but the entry is not on a record of the genome: the taxid half only
        assert (o["taxon_relation"], o["self_match_basis"], o["same_locus_record"], o["taxon_relation_by_taxa"]) == ("R1", "same_taxid", [], None)
        record = tally.record()
        assert record["rows_self_match"] == 2 and record["rows_self_match_same_locus_record"] == 1 and record["rows_by_relation"] == {"R0": 1, "R1": 1} and record["rule_version"] == "2"

    def test_the_version_suffix_is_taken_off_on_both_sides(self, taxonomy):
        for entry_locus, genome_record in (("AY838877.1", "AY838877.2"), ("AY838877", "AY838877.1"), ("AY838877.3", "AY838877")):
            catalog = kit.catalog(mibig=[kit.mibig_entry("BGC0000011", [kit.PKS, kit.OMT], taxid=SPECIES_GAMMA, locus=entry_locus)])
            row = _kcb("BGC0000011.1")
            kcb.stamp_rows([row], catalog, TaxonomyRelations(context(taxonomy)), None, [genome_record])
            assert row.qualifiers["same_locus_record"] == [{"entry_locus": entry_locus, "genome_record": genome_record}], (entry_locus, genome_record)
        near = kit.catalog(mibig=[kit.mibig_entry("BGC0000011", [kit.PKS, kit.OMT], taxid=SPECIES_GAMMA, locus="AY838878.1")])  # the next accession is another record
        row = _kcb("BGC0000011.1")
        kcb.stamp_rows([row], near, TaxonomyRelations(context(taxonomy)), None, ["AY838877.1"])
        assert row.qualifiers["same_locus_record"] == [] and row.qualifiers["taxon_relation"] == "R5"

    def test_a_shared_record_needs_no_taxonomy_and_a_genome_with_no_taxon_is_r0_too(self, taxonomy):
        row = _kcb("BGC0000011.2")
        kcb.stamp_rows([row], self._catalog(), TaxonomyRelations(context(taxonomy, None)), None, ["AY838877.1"])
        q = row.qualifiers
        assert (q["taxon_relation"], q["taxon_relation_basis"], q["self_match"]) == ("R0", "same_locus_record", True)
        assert q["taxon_relation_by_taxa"] == {"relation": "not_assessed", "basis": "genome_taxon_not_recorded"}

    def test_an_entry_the_table_does_not_hold_is_never_matched_and_the_analogue_reads_r0(self, taxonomy):
        ctx = context(taxonomy)
        missing = _kcb("BGC9999999.1")
        kcb.stamp_rows([missing], self._catalog(), TaxonomyRelations(ctx), None, ["AY838877.1"])
        assert missing.qualifiers["same_locus_record"] is None and missing.qualifiers["taxon_relation"] == "not_assessed"
        shared = _kcb("BGC0000011.2", similarity_one_to_one=95)
        kcb.stamp_rows([shared], self._catalog(), TaxonomyRelations(ctx), None, ["AY838877.1"])
        analogue = choose_analogue([shared], {"knownclusterblast": True})
        assert (analogue.analogue.taxon_relation, analogue.analogue.non_independent) == ("R0", True)

    def test_the_helper_compares_bare_record_ids_and_keeps_both_spellings(self):
        assert kcb.bare_record("NC_007201.1") == "NC_007201" and kcb.bare_record(" AY838877 ") == "AY838877"
        assert kcb.locus_record_matches(["A.1", "B.2", ""], ["B.9", "C.1", ""]) == [{"entry_locus": "B.2", "genome_record": "B.9"}]
        assert kcb.locus_record_matches(["A.1"], []) == [] and kcb.locus_record_matches([], ["A.1"]) == []
        assert taxrel.match_flags("R0", "same_locus_record") == (True, True) and "same_locus_record" in taxrel.SELF_MATCH_BASES
