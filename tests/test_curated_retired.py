"""The proteins of the retired fungal MIBiG entries and their place in the crosswalk (T609; board decision 68, D-C3).

Unit tier: the NCBI E-utilities are stood in for by recorded-shape answers (synthetic GenBank records whose nucleotides translate to the proteins),
no network, no tool. The only process stood in for is DIAMOND (``curated_bgc_testkit.exact_match_search`` finds equal sequences, a ``makedb`` that
writes a stub index). The real numbers (125 entries, the proteins, FBGC00058 and BGC0000361) are in the card's Outcome.
"""

from __future__ import annotations

import dataclasses
import json

import pytest

from funsuite_bgc_np import curated_bgc as cb
from funsuite_bgc_np import ncbi_nuccore as nn
from funsuite_bgc_np.curated_bgc import build
from funsuite_bgc_np.curated_bgc import retired as retired_module

import curated_bgc_testkit as kit
from test_curated_bgc import world  # noqa: F401  (the fixture: a whole build in a temporary asset root)
from test_curated_bgc import repository, taxonomy_index  # noqa: F401

RAW = {
    "accession": "BGC9999999",
    "version": "1",
    "status": "retired",
    "loci": [{"accession": "AAA00001.1", "location": {"from": 1, "to": 40}}, {"accession": "BBB00002.1", "location": {"from": 0, "to": 0}}],
    "genes": {},
}


def fetch_of(records, calls=None):
    def fetch(accession, start, stop):
        if calls is not None:
            calls.append((accession, start, stop))
        value = records[accession]
        if isinstance(value, Exception):
            raise value
        return value

    return fetch


class TestTranslation:
    def test_an_entry_spread_over_several_loci_has_the_proteins_of_each_and_the_records_they_came_from(self):
        text1 = kit.nuccore_text("AAA00001.1", [("P1.1", kit.PA)], length=None)
        text2 = kit.nuccore_text("BBB00002.1", [("P2.1", kit.PB)])
        raw = {**RAW, "loci": [{"accession": "AAA00001.1", "location": {"from": 1, "to": len(kit.PA) * 3 + 6}}, RAW["loci"][1]]}
        found = retired_module.translate_entry(raw, fetch_of({"AAA00001.1": text1, "BBB00002.1": text2}))
        assert found.records == ("AAA00001.1", "BBB00002.1") and found.protein_source == "ncbi_nuccore"
        assert found.protein_ids == ("BGC9999999:P1.1", "BGC9999999:P2.1") and [s for _, s in found.proteins] == [kit.PA, kit.PB]
        assert found.notes == () and found.row()["note"] == "-" and found.row()["protein_count"] == "2"

    def test_an_entry_whose_locus_cannot_be_translated_is_kept_with_the_reason_and_no_url(self):
        refused = nn.NuccoreError("NCBI answered 404 to https://eutils.example/efetch?id=AAA00001.1&email=me@example.org", 404)
        found = retired_module.translate_entry(RAW, fetch_of({"AAA00001.1": refused, "BBB00002.1": nn.NuccoreError("NCBI returned CCC.1, not BBB00002.1")}))
        assert found.proteins == () and found.protein_source == "none" and found.records == ()
        assert found.notes[0] == "no protein" and "locus AAA00001.1:1-40: NCBI answered 404 to <NCBI request>" in found.notes[1]
        assert "NCBI returned CCC.1" in found.notes[2] and "me@example.org" not in " ".join(found.notes)

    def test_a_server_that_does_not_answer_is_raised_never_recorded_as_a_result_about_the_entry(self):
        with pytest.raises(nn.NuccoreUnavailable):
            retired_module.translate_entry(RAW, fetch_of({"AAA00001.1": nn.NuccoreUnavailable("NCBI did not answer x after 4 attempts")}))

    def test_a_cds_cut_by_the_locus_or_with_a_wrong_translation_is_left_out_and_counted(self):
        text = kit.nuccore_text("BBB00002.1", [("P1.1", kit.PA), ("P2.1", kit.PB)], recorded={"P2.1": kit.PB[:-1] + "W"})  # the record's /translation differs from its bases
        raw = {**RAW, "loci": [RAW["loci"][1]]}
        found = retired_module.translate_entry(raw, fetch_of({"BBB00002.1": text}))
        assert found.protein_ids == ("BGC9999999:P1.1",) and found.notes == ("left out: 1 CDS translation differs from the record's /translation",)

    def test_genes_to_add_is_said(self):
        raw = {**RAW, "loci": [RAW["loci"][1]], "genes": {"to_add": [{"name": "x"}]}}
        found = retired_module.translate_entry(raw, fetch_of({"BBB00002.1": kit.nuccore_text("BBB00002.1", [("P1.1", kit.PA)])}))
        assert found.proteins and found.notes[0].startswith("genes.to_add lists 1 gene(s)")

    def test_a_locus_named_without_a_version_asks_for_the_pinned_version(self):
        calls = []
        raw = {**RAW, "loci": [{"accession": "BBB00002", "location": {"from": 0, "to": 0}}]}
        retired_module.translate_entry(raw, fetch_of({"BBB00002.3": kit.nuccore_text("BBB00002.3", [("P1.1", kit.PA)])}, calls), ["BBB00002.3"])
        assert calls == [("BBB00002.3", None, None)]

    def test_the_proteins_hash_is_refhits_rule(self):
        found = retired_module.translate_entry({**RAW, "loci": [RAW["loci"][1]]}, fetch_of({"BBB00002.1": kit.nuccore_text("BBB00002.1", [("P1.1", kit.PA), ("P2.1", kit.PB)])}))
        import hashlib

        assert found.proteins_sha256 == hashlib.sha256("\n".join(sorted([kit.PA, kit.PB])).encode()).hexdigest()


class TestTheCacheAndThePins:
    def test_a_record_is_fetched_once_and_a_permanent_refusal_is_kept(self, tmp_path):
        client = kit.FakeNuccoreClient()
        fetch = retired_module.cached_fetch(tmp_path, lambda: client)
        first = fetch("MF504019.1", None, None)
        assert fetch("MF504019.1", None, None) == first and client.requests == 1
        for _ in range(2):
            with pytest.raises(nn.NuccoreError) as caught:
                fetch("ZZ000000.1", 1, 10)
            assert caught.value.status == 404 and "someone@example.org" not in str(caught.value)
        assert client.requests == 2  # the refusal is read from its file the second time
        assert json.loads((tmp_path / "ZZ000000.1_1_10.error.json").read_text())["status"] == 404

    def test_an_offline_fetch_refuses_a_record_the_cache_lacks(self, tmp_path):
        with pytest.raises(RuntimeError, match="may not use the network.*funsuite setup --tools curated_bgc"):
            retired_module.cached_fetch(tmp_path, None)("MF504019.1", None, None)

    def test_a_difference_from_the_content_manifest_is_refused_naming_the_entry(self):
        found = retired_module.translate_entry({**RAW, "loci": [RAW["loci"][1]]}, fetch_of({"BBB00002.1": kit.nuccore_text("BBB00002.1", [("P1.1", kit.PA)])}))
        pins = [found.row()]
        retired_module.check_pins([found], pins)
        for column, value in (("proteins_sha256", "0" * 64), ("record", "BBB00002.2"), ("note", "x")):
            with pytest.raises(retired_module.RetiredContentMismatch, match=f"BGC9999999: {column} differs"):
                retired_module.check_pins([found], [{**pins[0], column: value}])
        with pytest.raises(retired_module.RetiredContentMismatch, match="in the content manifest, not built"):
            retired_module.check_pins([], pins)

    def test_the_committed_content_manifest_is_well_formed(self):
        rows = retired_module.read_pins()
        assert len(rows) == len({row["entry"] for row in rows}) and all(row["entry"].startswith("BGC") for row in rows)
        for row in rows:
            assert row["protein_source"] in ("ncbi_nuccore", "none") and (int(row["protein_count"]) > 0) == (row["protein_source"] == "ncbi_nuccore")
            assert row["note"] != "" and "\t" not in row["note"] and "@" not in row["note"]  # never an e-mail address of whoever ran the maintainer script
            if row["protein_source"] == "none":
                assert row["note"].startswith("no protein")


class TestTheBuild:
    def test_the_retired_entry_has_proteins_and_is_still_no_donor(self, world):  # noqa: F811
        world["make"]()
        entries = cb.load_mibig_entries(world["root"])
        entry = entries["BGC0001613"]
        assert entry.status == "retired" and entry.donor is False
        assert entry.proteins == ("BGC0001613:RET1.1", "BGC0001613:RET2.1", "BGC0001613:RET3.1") and entry.protein_source == "ncbi_nuccore"
        assert all(not e.donor for e in entries.values() if e.status != "active")

    def test_the_proteins_are_in_a_database_of_their_own_and_never_in_refhits(self, world):  # noqa: F811
        manifest = world["make"]()
        root = world["root"]
        assert (root / "mibig_retired.faa").read_text(encoding="utf-8") == f">BGC0001613:RET1.1\n{kit.PQ}\n>BGC0001613:RET2.1\n{kit.PD}\n>BGC0001613:RET3.1\n{kit.PA}\n"
        assert (root / "mibig_retired.dmnd").is_file() and manifest["inputs"]["retired_proteins"]["index"] == "mibig_retired.dmnd"
        refhits_text = (world["refhits"] / "mibig.faa").read_text(encoding="utf-8") + (world["refhits"] / "mibig.refs.tsv").read_text(encoding="utf-8")
        assert "BGC0001613" not in refhits_text and not (world["refhits"] / "mibig_retired.faa").exists()
        assert manifest["counts"]["mibig_retired"] == {
            "entries": 1, "entries_with_proteins": 1, "entries_without_proteins": [], "proteins": 3, "entries_with_several_loci": 0, "entries_with_notes": 0,
            "pins_sha256": retired_module.pins_sha256(),
        }

    def test_a_retired_partner_is_a_row_ranked_beside_the_active_ones(self, world):  # noqa: F811
        world["make"]()
        rows = cb.load_crosswalk(world["root"])
        by_entry = {}
        for row in rows:
            by_entry.setdefault(row.funbgcs_entry, []).append((row.mibig_entry, row.mibig_status, row.rank, row.relation, row.shared_genes))
        assert by_entry["FBGC00004"] == [("BGC0001613", "retired", 1, "overlapping_locus", 1)]  # one of the entry's two genes (the other has an internal stop), one of the retired entry's three
        assert by_entry["FBGC00001"] == [("BGC0003307", "active", 1, "same_locus", 3), ("BGC0001613", "retired", 2, "partial_overlap", 1)]
        assert by_entry["FBGC00002"] == [
            ("BGC0000355", "active", 1, "overlapping_locus", 1),
            ("BGC0001613", "retired", 2, "overlapping_locus", 1),
            ("BGC0003307", "active", 3, "overlapping_locus", 1),
        ]
        counts = json.loads((world["root"] / "manifest.json").read_text())["counts"]["crosswalk"]
        assert counts["pairs_by_status"] == {"active": 3, "retired": 3} and counts["retired_entries_with_any_partner"] == 1
        assert counts["mibig_entries_with_a_same_locus_or_overlapping_partner"] == 2  # active entries only: BGC0003307 and BGC0000355

    def test_the_status_of_a_row_is_the_entrys_own(self, world):  # noqa: F811
        world["make"]()
        entries = cb.load_mibig_entries(world["root"])
        assert all(entries[row.mibig_entry].status == row.mibig_status for row in cb.load_crosswalk(world["root"]))

    def test_ncbi_is_asked_once_and_an_offline_rebuild_writes_the_same_bytes(self, world):  # noqa: F811
        world["make"]()
        assert [c.asked for c in world["clients"]] == [[("MF504019.1", None, None)]]
        names = [*build.TABLES, "manifest.json"]
        before = {n: (world["root"] / n).read_bytes() for n in names}
        for n in names:
            (world["root"] / n).unlink()

        def offline(url, target):
            raise RuntimeError(f"OFFLINE: would download {url}")

        world["make"](fetch=offline, offline=True)
        assert {n: (world["root"] / n).read_bytes() for n in names} == before and len(world["clients"]) == 1  # no second client was made
        assert [p.name for p in (world["root"] / "cache" / "ncbi_nuccore").iterdir()] == ["MF504019.1_0_0.gb"]

    def test_a_record_that_changed_stops_setup_and_installs_nothing(self, world):  # noqa: F811
        rows = retired_module.read_pins(world["pins_file"])
        rows[0]["proteins_sha256"] = "0" * 64
        world["pins_file"].write_text("".join("\t".join(r[c] for c in retired_module.PIN_COLUMNS) + "\n" for r in [dict(zip(retired_module.PIN_COLUMNS, retired_module.PIN_COLUMNS, strict=True)), *rows]), encoding="utf-8")
        with pytest.raises(retired_module.RetiredContentMismatch, match="BGC0001613: proteins_sha256 differs"):
            world["make"]()
        assert not (world["root"] / "manifest.json").exists() and not (world["root"] / "mibig_retired.faa").exists()

    def test_a_refhits_that_indexes_a_retired_entry_stops_the_build(self, world):  # noqa: F811
        refs = world["refhits"] / "mibig.refs.tsv"
        refs.write_text(refs.read_text(encoding="utf-8") + 'BGC0001613:X\t{"mibig_accession": "BGC0001613", "source_details": {}}\n', encoding="utf-8")
        with pytest.raises(RuntimeError, match="refhits must never index a retired entry"):
            world["make"]()

    def test_the_preflight_asks_for_setup_again_when_the_index_or_the_faa_is_gone(self, world):  # noqa: F811
        world["make"]()
        assert build.check_curated_bgc_health()["ready"] is True
        (world["root"] / "mibig_retired.dmnd").unlink()
        status = build.check_curated_bgc_health()
        assert status["ready"] is False and "DIAMOND index of the retired" in status["errors"][0] and "funsuite setup --tools curated_bgc" in status["errors"][0]
        world["make"]()
        (world["root"] / "mibig_retired.faa").write_text(">x\nM\n", encoding="utf-8")
        assert build.check_curated_bgc_health()["ready"] is False

    def test_the_builder_version_moved_so_an_older_installation_is_asked_again(self):
        assert int(build.BUILDER_VERSION) >= 3

    def test_a_changed_content_manifest_makes_an_installation_stale(self, world):  # noqa: F811
        world["make"]()
        world["pins_file"].write_text(world["pins_file"].read_text(encoding="utf-8") + "\n", encoding="utf-8")
        status = build.check_curated_bgc_health()
        assert status["ready"] is False and "content manifest" not in "" and build.manifest_problems(json.loads((world["root"] / "manifest.json").read_text()), world["root"])


class TestTheMatchIgnoresRetiredPartners:
    def test_a_retired_partner_never_attaches_a_record_or_makes_a_supercluster(self):
        from curated_match_testkit import crosswalk_row
        from funsuite_bgc_np.bgc_annotate import curated_match as cm

        active = crosswalk_row("FBGC00001", "BGC0000001")
        retired = dataclasses.replace(crosswalk_row("FBGC00001", "BGC0000002"), mibig_status="retired")
        catalog = cm.ReferenceCatalog.__new__(cm.ReferenceCatalog)
        catalog._by_funbgcs = {"FBGC00001": [active, retired]}
        assert [row.mibig_entry for row in catalog.partners_of_funbgcs("FBGC00001")] == ["BGC0000001", "BGC0000002"]
        assert [row.mibig_entry for row in catalog.locus_partners_of_funbgcs("FBGC00001")] == ["BGC0000001"]
