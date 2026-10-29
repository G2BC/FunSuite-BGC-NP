"""T490 (board decision 58, annotation pack comparison rows A11, A08, A09): the Swiss-Prot Fungi build records the evidence of
each EC number on its own, the entry's KEGG Orthology cross-references and the taxonomic scope of the references.

Real data throughout. ``tests/fixtures/annotation/ec_evidence/entries.dat.gz`` holds five whole entries of the pinned
UniProt release 2026_03 fungal division (CC BY 4.0), byte for byte; ``P00330.release_2019_05.dat`` is entry version 203 of the
same ADH1_YEAST (UniSave, release 2019_05), the last releases that still carried a ``DR   KO;`` line. What the per-EC reading
builds on is T445's claim parser (``tests/test_refhits_claims.py``).
"""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from funsuite_bgc_np import refhits_claims as rc
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np.bgc_annotate import refhits

FIXTURES = Path(__file__).parent / "fixtures" / "annotation"
EC_FIXTURE = FIXTURES / "ec_evidence"
EXPERIMENTAL = "ECO:0000269"


def _read(path: Path) -> list[dict[str, list[str]]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return list(refdb._swissprot_entries(handle))


def _by_mnemonic(path: Path) -> dict[str, dict[str, list[str]]]:
    return {entry["ID"][0].split()[0]: entry for entry in _read(path)}


ENTRIES = _by_mnemonic(EC_FIXTURE / "entries.dat.gz")
T445_ENTRIES = _by_mnemonic(FIXTURES / "claims" / "entries.dat.gz")


def _meta(mnemonic: str, entries: dict[str, dict[str, list[str]]] = ENTRIES) -> dict:
    reference = refdb.swissprot_reference(entries[mnemonic])
    assert reference is not None
    return dict(reference.meta)


class TestEvidencePerEc:
    def test_each_ec_of_an_entry_has_its_own_codes(self):
        # ADH1: three ECs in the description, each tagged for itself ("1.1.1.54 {ECO:0000305|PubMed:6985717}"), and CATALYTIC
        # ACTIVITY lines that name 1.1.1.1 three times (probable, mixed, experimental evidence)
        meta = _meta("ADH1_YEAST")
        assert meta["ec"] == ["1.1.1.1", "1.1.1.54", "1.1.1.78"]
        assert meta["ec_evidence"] == {
            "1.1.1.1": ["ECO:0000269", "ECO:0000305"],
            "1.1.1.54": ["ECO:0000305"],
            "1.1.1.78": ["ECO:0000269"],
        }
        assert meta["ec_experimental"] == ["1.1.1.1", "1.1.1.78"]  # the probable EC is not experimental

    def test_an_ec_is_experimental_through_its_catalytic_activity_line_alone(self):
        # 2-nitropropane dioxygenase: the description EC has no tag, the CATALYTIC ACTIVITY line has ECO:0000269
        meta = _meta("2NPD_NEUCR")
        assert meta["ec_evidence"] == {"1.13.12.16": ["ECO:0000269"]} and meta["ec_experimental"] == ["1.13.12.16"]
        assert meta["source_details"]["ec_with_experimental_evidence"] is False  # the description's tag, as T445 recorded it

    def test_an_ec_with_no_tag_has_no_code_and_is_not_experimental(self):
        meta = _meta("1A1D_CRYD1")
        assert meta["ec"] == ["3.5.99.7"] and meta["ec_evidence"] == {"3.5.99.7": []} and meta["ec_experimental"] == []

    def test_a_similarity_code_is_a_code_and_never_the_experimental_one(self):
        meta = _meta("ACAC_YEAST")
        assert meta["ec_evidence"] == {"6.4.1.2": ["ECO:0000269"], "6.3.4.14": ["ECO:0000250"]}
        assert meta["ec_experimental"] == ["6.4.1.2"]

    def test_the_description_s_incomplete_ec_and_the_catalytic_ecs_are_each_read(self):
        meta = _meta("AAAD_PSICU")
        assert meta["ec"] == ["4.1.1.-", "4.1.1.105", "4.1.1.25", "4.1.1.53"]
        assert set(meta["ec_experimental"]) == set(meta["ec"]) and meta["ec_evidence"]["4.1.1.-"] == ["ECO:0000269"]

    def test_the_entry_flag_keeps_the_meaning_t445_gave_it(self):
        # An EC with ECO:0000269 is experimental for that EC; it is still no claim of an activity, so the entry is not
        # experimental (E1 reads the entry flag, never the per-EC lists)
        meta = _meta("SCPY_MOLSC", T445_ENTRIES)
        assert meta["ec_experimental"] == ["5.-.-.-"] and meta["experimental"] is False and meta["experimental_basis"] == []
        assert meta["source_details"]["ec_with_experimental_evidence"] is True
        assert _meta("ADH1_YEAST")["experimental"] is True  # an activity claim of its own

    def test_it_is_the_claim_parser_of_t445_that_reads_the_catalytic_lines(self):
        entry = ENTRIES["ADH1_YEAST"]
        claims = rc.claims_of_entry(entry)
        found = rc.ec_evidence(entry, claims)
        by_claim = {ec: set() for ec in found.evidence}
        for claim in claims:
            if claim.section == rc.CATALYTIC_ACTIVITY:
                for ec in claim.ec:
                    by_claim[ec] |= set(claim.eco)
        assert by_claim["1.1.1.1"] <= set(found.evidence["1.1.1.1"]) and EXPERIMENTAL in by_claim["1.1.1.1"]
        assert found.description_experimental == ("1.1.1.1", "1.1.1.78")

    def test_a_tag_belongs_to_the_ec_it_follows_and_a_multi_code_group_is_split(self):
        entry = {
            "DE": [
                "RecName: Full=X;",
                "         EC=1.1.1.1 {ECO:0000269|PubMed:1, ECO:0000305|PubMed:2};",
                "         EC=2.2.2.2 {ECO:0000255|HAMAP-Rule:MF_1};",
                "         EC=3.3.3.3;",
            ]
        }
        found = rc.ec_evidence(entry, [])
        assert dict(found.evidence) == {"1.1.1.1": ("ECO:0000269", "ECO:0000305"), "2.2.2.2": ("ECO:0000255",), "3.3.3.3": ()}
        assert found.experimental == ("1.1.1.1",) and found.description_experimental == ("1.1.1.1",)

    def test_an_ec_named_by_both_places_takes_the_union_in_the_description_order(self):
        text = "Reaction=a = b; Xref=Rhea:RHEA:1; EC=1.1.1.1; Evidence={ECO:0000269|PubMed:3};"
        claims = rc.catalytic_claims(text, rc.load_patterns())
        entry = {"DE": ["RecName: Full=X;", "         EC=1.1.1.1 {ECO:0000305};"]}
        found = rc.ec_evidence(entry, claims)
        assert dict(found.evidence) == {"1.1.1.1": ("ECO:0000269", "ECO:0000305")}
        assert found.experimental == ("1.1.1.1",) and found.description_experimental == ()

    @pytest.mark.parametrize("source", ["entries", "claims", "build_sources"])
    def test_the_keys_are_the_ec_list_and_the_experimental_ecs_are_among_them(self, source):
        path = {
            "entries": EC_FIXTURE / "entries.dat.gz",
            "claims": FIXTURES / "claims" / "entries.dat.gz",
            "build_sources": FIXTURES / "reference_homology" / "sources" / "uniprot_sprot_fungi.dat.gz",
        }[source]
        references = [r for r in (refdb.swissprot_reference(entry) for entry in _read(path)) if r is not None]
        assert references
        for reference in references:
            meta = reference.meta
            assert list(meta["ec_evidence"]) == meta["ec"]
            assert set(meta["ec_experimental"]) <= set(meta["ec"])
            assert all(isinstance(code, str) and code.startswith("ECO:") for codes in meta["ec_evidence"].values() for code in codes)
            assert meta["ec_experimental"] == [ec for ec, codes in meta["ec_evidence"].items() if EXPERIMENTAL in codes]
            assert isinstance(meta["kegg_ko"], list)


class TestKeggOrthology:
    def test_a_ko_line_is_read_as_uniprot_wrote_it(self):
        # ADH1_YEAST as release 2019_05 wrote it: "DR   KO; K13953; -."
        (entry,) = _read(EC_FIXTURE / "P00330.release_2019_05.dat")
        assert [line for line in entry["DR"] if line.startswith("KO;")] == ["KO; K13953; -."]
        reference = refdb.swissprot_reference(entry)
        assert reference is not None and reference.meta["kegg_ko"] == ["K13953"] and reference.ref_id == "P00330"

    def test_release_2026_03_has_no_ko_line_so_the_list_is_empty(self):
        # the same protein in the pinned release: UniProt stopped writing KO cross-references with release 2020_06
        assert _meta("ADH1_YEAST")["kegg_ko"] == []
        for entries in (ENTRIES, T445_ENTRIES):
            for entry in entries.values():
                assert not [line for line in entry.get("DR", []) if line.startswith("KO;")]
                assert refdb.swissprot_reference(entry).meta["kegg_ko"] == []

    def test_several_ko_lines_are_kept_in_order_and_once(self):
        entry = {"DR": ["KEGG; sce:YOL086C; -.", "KO; K13953; -.", "KO; K00001; -.", "KO; K13953; -.", "BRENDA; 1.1.1.1; 984."]}
        assert refdb._kegg_orthology(entry) == ["K13953", "K00001"]

    @pytest.mark.parametrize("line", ["KO; -.", "KO; 13953; -.", "KO; K1395; -.", "KO; K139533; -.", "KO;"])
    def test_a_ko_line_without_an_id_fails_the_build(self, line):
        with pytest.raises(ValueError, match="KEGG Orthology id"):
            refdb._kegg_orthology({"DR": [line]})

    def test_a_kegg_gene_line_is_not_a_ko(self):
        assert refdb._kegg_orthology({"DR": ["KEGG; sce:YOL086C; -."]}) == []


class TestTheRecordsOfTheBuild:
    def test_every_source_has_the_keys_and_only_swiss_prot_reads_them(self):
        assert {"ec_evidence", "ec_experimental", "kegg_ko"} <= set(refdb.METADATA_KEYS)
        for source in (refdb.MIBIG, refdb.MITE, refdb.FUNBGCS):
            meta = refdb._meta(source, "x", experimental=False)
            assert meta["ec_evidence"] is None and meta["ec_experimental"] is None and meta["kegg_ko"] is None
        for mnemonic in ENTRIES:
            meta = _meta(mnemonic)
            assert isinstance(meta["ec_evidence"], dict) and isinstance(meta["ec_experimental"], list) and meta["kegg_ko"] == []

    def test_the_builder_and_the_rows_have_new_versions(self):
        # T491 moved the builder to 4; T468 changed the row rules (the level and the function that transfers) and not the builder: the
        # databases are the ones builder 4 makes
        assert int(refdb.BUILDER_VERSION) >= 4 and int(refhits.ROWS_VERSION) >= 4

    def test_the_manifest_counts_what_the_references_carry(self):
        references = [refdb.swissprot_reference(entry) for entry in ENTRIES.values()]
        references += [refdb.swissprot_reference(entry) for entry in T445_ENTRIES.values()]
        record = refdb.ec_and_ko_record([r for r in references if r is not None])
        metas = [r.meta for r in references if r is not None]
        assert record["entries_with_ec"] == sum(1 for m in metas if m["ec"])
        assert record["entries_with_experimental_ec"] == sum(1 for m in metas if m["ec_experimental"])
        # an EC with ECO:0000269 and no activity claim: the 3SHD_NEUCR-like entries are experimental, SCPY_MOLSC is not
        assert record["entries_with_experimental_ec_and_no_experimental_activity"] >= 1
        assert record["entries_with_kegg_ko"] == 0 and record["kegg_ko_ids"] == 0 and "2020_06" in record["kegg_ko_note"]
        (old,) = _read(EC_FIXTURE / "P00330.release_2019_05.dat")
        assert refdb.ec_and_ko_record([refdb.swissprot_reference(old)])["entries_with_kegg_ko"] == 1

    def test_the_scope_is_fungi_for_swiss_prot_and_for_the_mibig_5_set(self):
        assert refdb.REFERENCE_TAXON_SCOPE == {"swissprot": "fungi_division", "mibig": [4751]}
        assert refdb.TAXON_SCOPE_RECORD["swissprot_fungi"] == "Fungi (UniProtKB taxonomic division; NCBI taxid 4751)"
        assert set(refdb.TAXON_SCOPE_RECORD) == {source.key for source in refdb.SOURCES}
        # T491: the MIBiG set is the fungal one of MIBiG 5.0rc1, and the record says it is a pre-release
        assert refdb.TAXON_SCOPE_RECORD["mibig"].startswith("Fungi (NCBI taxid 4751") and "pre-release" in refdb.TAXON_SCOPE_RECORD["mibig"]

    def test_a_manifest_of_another_scope_is_refused_and_the_pre_flight_asks_for_a_rebuild(self, tmp_path):
        databases = {source.key: {"taxon_scope": refdb.TAXON_SCOPE_RECORD[source.key]} for source in refdb.SOURCES}
        manifest = {
            "builder_version": refdb.BUILDER_VERSION,
            "reference_taxon_scope": dict(refdb.REFERENCE_TAXON_SCOPE),
            "databases": databases,
        }
        assert not [p for p in refdb.manifest_problems(manifest, tmp_path) if "scope" in p]
        databases["swissprot_fungi"] = {"taxon_scope": "Ascomycota"}
        assert any("another taxonomic scope" in p for p in refdb.manifest_problems(manifest, tmp_path))
        databases["swissprot_fungi"] = {"taxon_scope": refdb.TAXON_SCOPE_RECORD["swissprot_fungi"]}
        manifest["reference_taxon_scope"] = {"swissprot": "ascomycota", "mibig": [4890]}
        assert any("reference taxon scope" in p for p in refdb.manifest_problems(manifest, tmp_path))
        old = {"builder_version": "2", "databases": {}}
        assert any("builder version 2" in p for p in refdb.manifest_problems(old, tmp_path))
