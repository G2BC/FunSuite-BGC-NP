"""T469 part 2 (board decision 56, Q7; board review of 2026-11-04): ``implausible_for_taxon`` is also read from the A-domain substrates
MIBiG 5.0rc1 records for the active entries of fungi and of other taxa.

The table is a committed resource (``resources/chemical_structure/fungal_a_domain_substrates.tsv``) made by a maintainer script from the
installed ``curated_bgc`` tables, so these tests need no installation: the builder is run over a handful of synthetic MIBiG entries, the
committed table is checked against its record, and the combined reference over the table and Stachelhaus-shaped rows. The check against
today's installation is the one ``integration`` test.
"""

from __future__ import annotations

import importlib.util
import json
import os
import random
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from test_substrate_selection import AS, NN, PARAS, call, paras_domain

from funsuite_bgc_np import substrate_selection as sel
from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor, RaichuRunner, StachelhausNnRunner
from funsuite_bgc_np.curated_bgc import MibigEntry

pytestmark = pytest.mark.heuristic  # the marker is FunSuite's reading of MIBiG's words: funsuite-heuristic:substrate-selection

DIRECTORY = Path(sel.__file__).resolve().parent / "resources" / "chemical_structure"
SCRIPT = DIRECTORY / "build_fungal_a_domain_substrates.py"
to_raichu = RaichuRunner.map_substrate


def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_fungal_a_domain_substrates", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def entry(accession: str, modules: list[list[str]], *, status: str = "active", fungal: bool = True, taxid_current: int | None = 5) -> MibigEntry:
    """A MIBiG entry with one NRPS module per list of substrate names (the shape ``curated_bgc`` stores)."""
    return MibigEntry.from_dict(
        {
            "accession": accession,
            "version": "5",
            "status": status,
            "taxon": {"name": "an organism", "taxid": 5, "taxid_current": taxid_current, "fungal": fungal},
            "biosynthesis": {
                "modules": [
                    {
                        "name": f"M{index}",
                        "type": "nrps-type1",
                        "a_domain": {
                            "gene": f"g{index}",
                            "type": "adenylation",
                            "substrates": [{"name": name, "proteinogenic": True, "structure": "C"} for name in names],
                        },
                    }
                    for index, names in enumerate(modules, start=1)
                ]
            },
        }
    )


ENTRIES = [
    entry("BGC0000002", [["anthranilic acid"], ["tryptophan", " Alanine "]]),
    entry("BGC0000001", [["anthranilic acid"], ["ornithine"]]),
    entry("BGC0000003", [["alanine"]], fungal=False),
    entry("BGC0000004", [["4-hydroxyphenylglycine", "alanine"], ["alanine"]], fungal=False),
    entry("BGC0000005", [["2,3-dihydroxybenzoic acid"]], status="retired"),  # a retired fungal entry decides nothing
    entry("BGC0000006", [["pyruvic acid"]], status="pending", fungal=False),
    entry("BGC0000007", [["glycine"]], taxid_current=None),  # a taxon the pinned Taxonomy cannot place is neither fungal nor other
    entry("BGC0000008", []),  # no module
    entry("BGC0000009", [[]]),  # a module whose A domain names no substrate
    entry("BGC0000010", [["  "]]),  # a blank name is counted and not tabulated
]


class TestTheBuilder:
    def test_only_active_entries_with_a_placed_taxon_are_counted_by_the_group_of_their_taxon(self) -> None:
        rows, counts = builder().build(ENTRIES)
        table = {(r["taxon_group"], r["substrate"]): (r["entries"], r["domains"], r["accessions"]) for r in rows}
        assert table[("fungal", "anthranilic acid")] == ("2", "2", "BGC0000001,BGC0000002")
        assert table[("fungal", "ornithine")] == ("1", "1", "BGC0000001")
        assert table[("fungal", "tryptophan")] == ("1", "1", "BGC0000002")
        assert table[("fungal", "Alanine")] == ("1", "1", "BGC0000002")  # as MIBiG writes it, stripped of the blanks around it
        assert table[("other", "alanine")] == ("2", "3", "-")  # three A-domain records in two entries, and no accession list for them
        assert table[("other", "4-hydroxyphenylglycine")] == ("1", "1", "-")
        assert not any(name in {"2,3-dihydroxybenzoic acid", "pyruvic acid", "glycine"} for _, name in table)
        assert counts["active_entries_with_substrates"] == {"fungal": 2, "other": 2} and counts["domains"] == {"fungal": 5, "other": 4}
        assert counts["substrate_names"] == {"fungal": 4, "other": 2}

    def test_what_is_left_out_is_counted_apart(self) -> None:
        _, counts = builder().build(ENTRIES)
        assert counts["left_out"] == {
            "pending": {"domains": 1, "entries_fungal": 0, "entries_other": 1},
            "retired": {"domains": 1, "entries_fungal": 1, "entries_other": 0},
        }
        assert counts["unresolved_taxon_entries"] == ["BGC0000007"] and counts["unnamed_substrates"] == 1

    def test_the_table_is_the_same_whatever_the_order_of_the_entries(self) -> None:
        module = builder()
        shuffled = list(ENTRIES)
        random.Random(7).shuffle(shuffled)
        assert module.table_text(module.build(shuffled)[0]) == module.table_text(module.build(ENTRIES)[0])

    def test_the_rows_are_fungal_first_then_by_name_and_read_back_by_the_runtime_parser(self) -> None:
        module = builder()
        rows, _ = module.build(ENTRIES)
        assert [r["taxon_group"] for r in rows] == ["fungal"] * 4 + ["other"] * 2
        assert [r["substrate"] for r in rows if r["taxon_group"] == "fungal"] == ["Alanine", "anthranilic acid", "ornithine", "tryptophan"]
        assert sel.parse_fungal_substrate_table(module.table_text(rows).encode()) == rows

    def test_a_name_with_a_tab_is_refused(self) -> None:
        with pytest.raises(ValueError, match="tab or a line break"):
            builder().build([entry("BGC0000011", [["a\tb"]])])

    def test_the_reference_made_from_the_table_judges_the_substrates_by_the_group_of_their_entries(self) -> None:
        module = builder()
        rows, counts = module.build(ENTRIES)
        table = module.table_text(rows).encode()
        record = json.loads(module.record_text(table, counts, {"sources": {"mibig": {"release": "5.0rc1 (pre-release)"}}}, "0" * 64))
        reference = sel.FungalSubstrateReference.from_mibig_table(rows, record, to_raichu)
        assert reference.judge("anthranilic acid") is False and reference.judge("Orn") is False  # a fungal entry names it
        assert reference.judge("alanine") is False and reference.counts("Ala") == (1, 3)  # the fungal 'Alanine' and the others' 'alanine' are one key each side
        assert reference.judge("4-hydroxyphenylglycine") is True and reference.judge("Hpg") is True  # only other taxa name it
        assert reference.judge("2,3-dihydroxybenzoic acid") is None  # only a retired entry names it: nothing is said
        assert reference.judge("4clBza") is None
        assert record["source"]["release"] == "5.0rc1 (pre-release)" and record["table_sha256"] == sel.sha256_of(table)


def stachelhaus_rows() -> list[dict[str, str]]:
    """The shape of the Stachelhaus table: ``Orn`` and ``Hpg`` met only in bacteria, ``Ala`` in a fungus and a bacterium."""
    return [
        {"substrate": "Ala", "kingdom": "Fungi"},
        {"substrate": "Ala", "kingdom": "Bacteria"},
        {"substrate": "Orn", "kingdom": "Bacteria"},
        {"substrate": "Hpg", "kingdom": "Bacteria"},
        {"substrate": "Dhpg", "kingdom": "Bacteria"},
    ]


def committed() -> sel.FungalSubstrateReference:
    rows, record = sel.read_fungal_substrate_table()
    return sel.FungalSubstrateReference.from_mibig_table(rows, record, to_raichu)


class TestTheCommittedTable:
    def test_it_is_the_table_its_record_pins_and_the_record_counts_what_the_table_holds(self) -> None:
        rows, record = sel.read_fungal_substrate_table()
        assert record["format"] == sel.FUNGAL_SUBSTRATE_FORMAT and record["columns"] == list(sel.FUNGAL_SUBSTRATE_COLUMNS)
        counts = record["counts"]
        for group in sel.FUNGAL_SUBSTRATE_GROUPS:
            mine = [r for r in rows if r["taxon_group"] == group]
            assert counts["substrate_names"][group] == len(mine) and counts["domains"][group] == sum(int(r["domains"]) for r in mine)
        assert len({(r["taxon_group"], r["substrate"]) for r in rows}) == len(rows)

    def test_the_fungal_rows_list_their_entries_and_the_others_do_not(self) -> None:
        rows, _ = sel.read_fungal_substrate_table()
        for row in rows:
            if row["taxon_group"] == sel.GROUP_FUNGAL:
                accessions = row["accessions"].split(",")
                assert len(accessions) == int(row["entries"]) and all(re.fullmatch(r"BGC\d{7}", a) for a in accessions)
            else:
                assert row["accessions"] == "-"

    def test_the_record_names_the_source_and_what_was_left_out(self) -> None:
        _, record = sel.read_fungal_substrate_table()
        source = record["source"]
        assert source["database"] == "MIBiG" and source["release"] == "5.0rc1 (pre-release)" and source["installed_table"] == "mibig_entries.jsonl"
        assert re.fullmatch(r"[0-9a-f]{64}", source["archive_sha256"]) and re.fullmatch(r"[0-9a-f]{64}", source["installed_table_sha256"])
        assert set(record["counts"]["left_out"]) == {"pending", "retired"}  # retired and pending entries decide nothing (decision 68, D-C3)
        assert record["counts"]["unresolved_taxon_entries"] == [] and "no synonym is added here" in record["rule"]
        assert record["method"] == "funsuite-heuristic:substrate-selection"

    def test_a_table_that_is_not_the_one_the_record_pins_is_refused(self, tmp_path: Path) -> None:
        for name in (sel.FUNGAL_SUBSTRATE_TABLE, sel.FUNGAL_SUBSTRATE_RECORD):
            (tmp_path / name).write_bytes((DIRECTORY / name).read_bytes())
        assert sel.read_fungal_substrate_table(tmp_path)[1]["table_sha256"]
        with (tmp_path / sel.FUNGAL_SUBSTRATE_TABLE).open("ab") as handle:
            handle.write(b"valine\tfungal\t1\t1\tBGC0000001\n")
        with pytest.raises(ValueError, match="not the table"):
            sel.read_fungal_substrate_table(tmp_path)

    @pytest.mark.parametrize(
        ("raw", "message"),
        [
            (b"name\tgroup\n", "the columns are"),
            (b"substrate\ttaxon_group\tentries\tdomains\taccessions\nvaline\tbacterial\t1\t1\t-\n", "neither fungal nor other"),
            (b"substrate\ttaxon_group\tentries\tdomains\taccessions\nvaline\tfungal\tmany\t1\tBGC0000001\n", "not a whole number"),
            (b"substrate\ttaxon_group\tentries\tdomains\taccessions\n \tfungal\t1\t1\tBGC0000001\n", "no substrate"),
            (b"substrate\ttaxon_group\tentries\tdomains\taccessions\nvaline\tfungal\t1\n", "not 5 tab-separated fields"),
            (b"substrate\ttaxon_group\tentries\tdomains\taccessions\nvaline\tfungal\t1\t1\tBGC0000001\textra\n", "not 5 tab-separated fields"),
        ],
    )
    def test_a_table_the_parser_cannot_read_is_refused(self, raw: bytes, message: str) -> None:
        with pytest.raises(ValueError, match=message):
            sel.parse_fungal_substrate_table(raw)

    def test_a_record_of_another_format_is_refused(self, tmp_path: Path) -> None:
        (tmp_path / sel.FUNGAL_SUBSTRATE_TABLE).write_bytes((DIRECTORY / sel.FUNGAL_SUBSTRATE_TABLE).read_bytes())
        record = json.loads((DIRECTORY / sel.FUNGAL_SUBSTRATE_RECORD).read_text(encoding="utf-8"))
        record["format"] = "funsuite-fungal-a-domain-substrates/2"
        (tmp_path / sel.FUNGAL_SUBSTRATE_RECORD).write_text(json.dumps(record), encoding="utf-8")
        with pytest.raises(ValueError, match="format"):
            sel.read_fungal_substrate_table(tmp_path)


class TestTheCardsAcceptance:
    """What the card asked of part 2, on the committed table."""

    def test_anthranilic_acid_and_ornithine_are_met_in_fungal_entries_of_mibig(self) -> None:
        mibig = committed()
        assert mibig.judge("anthranilic acid") is False and mibig.counts("anthranilic acid")[0] >= 1
        assert mibig.judge("Orn") is False and mibig.judge("ornithine") is False

    def test_the_stachelhaus_table_alone_marked_orn_and_said_nothing_of_anthranilic_acid(self) -> None:
        alone = sel.FungalSubstrateReference.from_stachelhaus_rows(stachelhaus_rows(), to_raichu, "test")
        assert alone.judge("Orn") is True and alone.judge("anthranilic acid") is None
        both = sel.FungalSubstrateReference.combined([committed(), alone])
        assert both.judge("Orn") is False and both.judge("anthranilic acid") is False  # a fungal entry of either source is enough

    def test_a_halogenated_benzoate_is_null_or_true_by_what_mibig_records(self) -> None:
        both = sel.FungalSubstrateReference.combined([committed(), sel.FungalSubstrateReference.from_stachelhaus_rows(stachelhaus_rows(), to_raichu, "t")])
        assert both.judge("4-chlorobenzoic acid") is False and both.judge("2-chlorobenzoic acid") is False  # fungal entries name them
        assert both.judge("3,5-dichlorobenzoic acid") is None  # named nowhere: nothing is said
        assert both.judge("4clBza") is False  # antiSMASH's short code for 4-chlorobenzoic acid is the same substrate (card T733; it was null before)

    def test_a_substrate_only_other_taxa_name_stays_marked(self) -> None:
        both = sel.FungalSubstrateReference.combined([committed(), sel.FungalSubstrateReference.from_stachelhaus_rows(stachelhaus_rows(), to_raichu, "t")])
        assert both.judge("dHpg") is True and both.judge("Hpg") is True
        assert both.judge("alanine") is False

    def test_every_substrate_of_paras_standard_model_that_the_table_names_has_a_verdict(self) -> None:
        # the substrates of PARAS's standard model that matter most for a fungal NRPS (parasect/data/included_substrates/paras.txt)
        mibig = committed()
        for name in ("valine", "leucine", "phenylalanine", "tryptophan", "alanine", "tyrosine", "serine", "isoleucine", "threonine",
                     "proline", "glycine", "glutamine", "lysine", "ornithine", "beta-alanine", "pipecolic acid", "D-alanine",
                     "4R-hydroxyproline", "2-aminoisobutyric acid", "anthranilic acid"):  # fmt: skip
            assert mibig.judge(name) is False, name


class TestTheCombinedReference:
    def parts(self) -> list[sel.FungalSubstrateReference]:
        return [committed(), sel.FungalSubstrateReference.from_stachelhaus_rows(stachelhaus_rows(), to_raichu, "the Stachelhaus table")]

    def test_a_single_reference_is_returned_as_it_is(self) -> None:
        (only,) = self.parts()[:1]
        assert sel.FungalSubstrateReference.combined([only]) is only

    def test_the_record_adds_the_counts_and_lists_each_source(self) -> None:
        mibig, stachelhaus = self.parts()
        record = sel.FungalSubstrateReference.combined([mibig, stachelhaus]).record()
        assert record["fungal_entries"] == mibig.record()["fungal_entries"] + stachelhaus.record()["fungal_entries"]
        assert record["other_entries"] == mibig.record()["other_entries"] + stachelhaus.record()["other_entries"]
        first, second = record["sources"]
        assert first["table"] == sel.FUNGAL_SUBSTRATE_TABLE and first["release"] == "5.0rc1 (pre-release)" and "sources" not in first
        assert "rule" not in first and "rule" not in second  # the rule is said once, at the top
        assert re.fullmatch(r"[0-9a-f]{64}", first["table_sha256"]) and first["builder_version"] and first["table_counts"]["domains"]["fungal"] > 0
        assert second["source"] == "the Stachelhaus table" and (second["fungal_entries"], second["other_entries"]) == (1, 4)
        assert record["source"].startswith(sel.FUNGAL_SUBSTRATE_TABLE) and "; the Stachelhaus table" in record["source"]
        assert record["method"] == "funsuite-heuristic:substrate-selection" and "never a veto" in record["rule"] and record["matching"]

    def test_the_marker_changes_no_call_and_no_order(self) -> None:
        reference = sel.FungalSubstrateReference.combined(self.parts())
        calls = [call(AS, "dHpg", 1.0, 1), call(NN, "Orn", 0.4, 2), call(PARAS, "anthranilic acid", 0.915, 3)]
        marked = [c.model_copy(update={"implausible_for_taxon": reference.judge(c.substrate)}) for c in calls]
        assert [c.implausible_for_taxon for c in marked] == [True, False, False]
        params = sel.SelectionParameters.from_defaults()
        chosen = sel.select_substrate(marked, RaichuRunner.map_substrate, params)
        plain = sel.select_substrate(calls, RaichuRunner.map_substrate, params)
        assert [c.tool for c in chosen.ordered] == [c.tool for c in plain.ordered] == [PARAS, AS, NN]
        assert chosen.called is not None and chosen.called.substrate == "anthranilic acid"
        assert (chosen.drawn.substrate if chosen.drawn else None) == (plain.drawn.substrate if plain.drawn else None)


class FakeMatcher:
    reference_sha256 = "f" * 64
    reference_rows = stachelhaus_rows()


class TestThePredictorReadsIt:
    def test_without_a_stachelhaus_runner_the_marker_is_read_from_mibig_alone_and_the_report_says_so(self) -> None:
        predictor = ChemicalStructurePredictor()
        predictor._tools = []  # noqa: SLF001  an engine that does not use the matcher registers no Stachelhaus-NN runner
        reference = predictor._fungal_reference()  # noqa: SLF001
        assert reference is not None and not reference.parts and reference.judge("anthranilic acid") is False
        (out,) = predictor._select_substrates([paras_domain("N1", 1, [(AS, "dHpg", 1.0), (PARAS, "anthranilic acid", 0.4)])])  # noqa: SLF001
        calls = {c.tool: c.implausible_for_taxon for c in out.predictor_calls}
        assert calls == {AS: True, PARAS: False}  # dHpg: only bacterial entries of MIBiG name it
        assert out.selection_basis is not None and "implausible_for_taxon" in out.selection_basis.warnings  # antiSMASH's dHpg is the called one
        meta = predictor.substrate_selection_metadata([])
        assert meta["taxon_reference"]["table"] == sel.FUNGAL_SUBSTRATE_TABLE
        assert meta["taxon_reference_note"] == "no Stachelhaus-NN runner is registered, so the Stachelhaus table was not read"

    def test_a_stachelhaus_table_that_cannot_be_read_is_said_and_the_other_source_still_speaks(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def unreadable(self: StachelhausNnRunner) -> None:
            raise ValueError("a row has 20 fields, not 21")

        monkeypatch.setattr(StachelhausNnRunner, "matcher", property(unreadable))
        predictor = ChemicalStructurePredictor()
        reference = predictor._fungal_reference()  # noqa: SLF001
        assert reference is not None and reference.judge("ornithine") is False
        assert predictor._taxon_reference_note is not None and "Stachelhaus-NN reference table could not be read" in predictor._taxon_reference_note  # noqa: SLF001

    def test_with_the_stachelhaus_table_both_sources_are_recorded_and_either_one_clears_a_marker(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(StachelhausNnRunner, "matcher", property(lambda self: FakeMatcher()))
        predictor = ChemicalStructurePredictor()
        reference = predictor._fungal_reference()  # noqa: SLF001
        assert reference is not None and len(reference.parts) == 2 and predictor._taxon_reference_note is None  # noqa: SLF001
        record = predictor.substrate_selection_metadata([])["taxon_reference"]
        assert [s["fungal_entries"] for s in record["sources"]][1] == 1
        assert reference.judge("Orn") is False and reference.judge("Dhpg") is True

    def test_a_damaged_table_is_said_in_the_report_and_never_read(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def damaged(*_args: Any, **_kwargs: Any) -> None:
            raise ValueError("fungal_a_domain_substrates.tsv is not the table the record pins (sha256 differs)")

        monkeypatch.setattr("funsuite_bgc_np.chemical_structure.read_fungal_substrate_table", damaged)
        predictor = ChemicalStructurePredictor()
        predictor._tools = []  # noqa: SLF001
        assert predictor._fungal_reference() is None  # noqa: SLF001
        note = predictor._taxon_reference_note  # noqa: SLF001
        assert note is not None and note.startswith("the A-domain substrates of MIBiG could not be read (ValueError: ")
        (out,) = predictor._select_substrates([paras_domain("N1", 1, [(PARAS, "anthranilic acid", 0.9)])])  # noqa: SLF001
        assert [c.implausible_for_taxon for c in out.predictor_calls] == [None]  # no reference, no marker: never a guess

    def test_the_marker_is_written_on_the_called_and_the_drawn_substrate(self) -> None:
        predictor = ChemicalStructurePredictor()
        (out,) = predictor._select_substrates([paras_domain("N1", 1, [(PARAS, "ornithine", 0.9)])])  # noqa: SLF001
        assert out.substrate_called is not None and out.substrate_called.implausible_for_taxon is False
        assert out.substrate_drawn is not None and out.substrate_drawn.implausible_for_taxon is False


@pytest.mark.integration
def test_the_committed_files_are_what_the_installed_curated_tables_give_today() -> None:
    """``build_fungal_a_domain_substrates.py --check``: the installation of ``funsuite setup --tools curated_bgc`` and the committed
    table agree (skips naming the variable when the tables are not installed)."""
    root = os.environ.get("FUNSUITE_CURATED_BGC_DIR")
    if not root or not (Path(root) / "manifest.json").is_file():
        pytest.skip("FUNSUITE_CURATED_BGC_DIR does not name an installation of funsuite setup --tools curated_bgc")
    assert builder().main(["--curated-bgc-dir", root, "--check"]) == 0
