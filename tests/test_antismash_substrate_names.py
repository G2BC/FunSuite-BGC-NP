"""T733 (split from T469 part 2): antiSMASH's short substrate codes meet the long names MIBiG writes.

``implausible_for_taxon`` compares substrates by one key per substrate (``substrate_selection.substrate_key``). antiSMASH's NRPSPredictor writes ``4clBza``, MIBiG
``4-chlorobenzoic acid``, and until T733 no key unified them. The pairs are antiSMASH's own ``SubstrateName(long, short, norine)`` list, read with ``ast`` by a
maintainer script into a committed table. These tests need no installation: the script is run over a synthetic ``name_mappings.py``, the committed table is
checked against its record, and the key and the combined reference are checked on a handful of substrates. The check against today's antiSMASH is the one
``integration`` test.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
from pathlib import Path
from types import ModuleType

import pytest

from funsuite_bgc_np import substrate_selection as sel
from funsuite_bgc_np.chemical_structure import RaichuRunner

pytestmark = pytest.mark.heuristic  # the aliases are antiSMASH's pairs, but the matching is FunSuite's: funsuite-heuristic:substrate-selection

DIRECTORY = Path(sel.__file__).resolve().parent / "resources" / "chemical_structure"
SCRIPT = DIRECTORY / "build_antismash_substrate_names.py"
to_raichu = RaichuRunner.map_substrate


def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_antismash_substrate_names", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SOURCE = '''
# License: GNU Affero General Public License v3 or later
from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class SubstrateName:
    long: str
    short: str
    norine: str


KNOWN_SUBSTRATES: list[SubstrateName] = [
    SubstrateName("4-chlorobenzoic acid", "4clBza", "X"),
    SubstrateName("anthranilic acid", "Ant", "X"),
    SubstrateName("ornithine", "Orn", "Orn"),
    SubstrateName("aspartic acid", "Asp", "Asp"),
    SubstrateName("aspartic acid branched", "Asp-br", "Asp"),
    SubstrateName("2,4-diaminobutyric acid", "Dab", "Dab"),
    SubstrateName("hydroxyvaline", "ohVal", "OH-Val"),
]
'''


def rows(*triples: tuple[str, str, str]) -> list[dict[str, str]]:
    return [dict(zip(sel.ANTISMASH_NAMES_COLUMNS, triple, strict=True)) for triple in triples]


class TestTheBuilderReadsTheSourceWithoutImportingIt:
    def test_the_triples_are_read_in_file_order(self) -> None:
        assert builder().read_substrate_names(SOURCE)[:3] == [("4-chlorobenzoic acid", "4clBza", "X"), ("anthranilic acid", "Ant", "X"), ("ornithine", "Orn", "Orn")]
        assert len(builder().read_substrate_names(SOURCE)) == 7

    def test_the_module_is_parsed_not_run(self, tmp_path: Path) -> None:
        marker = tmp_path / "ran"
        source = f"open({str(marker)!r}, 'w').write('x')\nclass SubstrateName: ...\nKNOWN_SUBSTRATES = [SubstrateName('a', 'b', 'X')]\n"
        assert builder().read_substrate_names(source) == [("a", "b", "X")]
        assert not marker.exists()

    @pytest.mark.parametrize(
        "source",
        [
            "x = 1\n",  # no list
            "KNOWN_SUBSTRATES = []\n",  # empty
            "KNOWN_SUBSTRATES = [SubstrateName('a', 'b')]\n",  # two arguments
            "KNOWN_SUBSTRATES = [SubstrateName('a', 'b', 'X', 'c')]\n",  # four
            "KNOWN_SUBSTRATES = [SubstrateName(long='a', short='b', norine='X')]\n",  # keywords
            "KNOWN_SUBSTRATES = [SubstrateName('a', 'b', NORINE)]\n",  # not a literal
            "KNOWN_SUBSTRATES = [Other('a', 'b', 'X')]\n",  # another class
            "KNOWN_SUBSTRATES = [('a', 'b', 'X')]\n",  # not a call
            "KNOWN_SUBSTRATES = [SubstrateName('a', 'b', 'X')]\nKNOWN_SUBSTRATES = []\n",  # assigned twice
            "KNOWN_SUBSTRATES = [SubstrateName('a\\tb', 'b', 'X')]\n",  # a tab would break the table
        ],
    )
    def test_any_other_form_stops_the_script(self, source: str) -> None:
        with pytest.raises(ValueError):
            builder().read_substrate_names(source)

    def test_the_table_and_the_record(self) -> None:
        module = builder()
        triples = module.read_substrate_names(SOURCE)
        table = module.table_text(triples).encode("utf-8")
        assert table.decode().splitlines()[0] == "long\tshort\tnorine" and table.endswith(b"\n") and not table.endswith(b"\n\n")
        record = json.loads(module.record_text(table, triples, SOURCE.encode("utf-8"), "8.0.4"))
        assert record["format"] == sel.ANTISMASH_NAMES_FORMAT and record["source"]["version"] == "8.0.4" and record["source"]["file"].endswith("name_mappings.py")
        # `Orn` and `Dab` are NORINE abbreviations spelled like their short codes (already aliases); `OH-Val` is the one NORINE alias of its own
        assert record["counts"]["substrates"] == 7 and record["counts"]["short_codes"] == 7 and record["counts"]["norine_aliases"] == 1
        assert record["counts"]["norine_ambiguous"] == {"asp": ["aspartic acid", "aspartic acid branched"]}

    def test_locate_reads_the_version_of_the_environment(self, tmp_path: Path) -> None:
        site = tmp_path / "lib" / "python3.11" / "site-packages"
        (site / "antismash" / "modules" / "nrps_pks").mkdir(parents=True)
        (site / "antismash" / "modules" / "nrps_pks" / "name_mappings.py").write_text(SOURCE, encoding="utf-8")
        (site / "antismash-8.0.4.dist-info").mkdir()
        (tmp_path / "lib" / "python3.1").symlink_to("python3.11")  # the real environment has this link, which must not be read as a second copy
        path, version = builder().locate(tmp_path)
        assert path.name == "name_mappings.py" and version == "8.0.4"
        shutil.rmtree(site / "antismash-8.0.4.dist-info")
        with pytest.raises(SystemExit):
            builder().locate(tmp_path)


class TestTheAliasTable:
    def test_a_short_code_and_an_unambiguous_norine_abbreviation_name_their_long_name(self) -> None:
        aliases, details = sel.antismash_alias_table(rows(*builder().read_substrate_names(SOURCE)))
        assert aliases["4clbza"] == "4-chlorobenzoic acid" and aliases["ant"] == "anthranilic acid"
        assert aliases["dab"] == "2,4-diaminobutyric acid" and aliases["orn"] == "ornithine"  # a short code, and a NORINE abbreviation spelled the same
        assert aliases["oh-val"] == "hydroxyvaline" and aliases["ohval"] == "hydroxyvaline"  # a NORINE abbreviation of its own names the same substrate as the short code
        assert aliases["asp"] == "aspartic acid" and aliases["asp-br"] == "aspartic acid branched"  # short codes; the NORINE `Asp` of two substrates adds none
        assert details["norine_ambiguous"] == {"asp": ["aspartic acid", "aspartic acid branched"]} and details["norine_shadowed"] == []

    def test_x_is_no_abbreviation(self) -> None:
        aliases, details = sel.antismash_alias_table(rows(("a long name", "aLong", "X"), ("another long name", "aOther", "X")))
        assert "x" not in aliases and details["norine_aliases"] == 0

    def test_two_long_names_with_one_short_code_are_refused_whatever_the_case(self) -> None:
        with pytest.raises(ValueError, match="names two substrates"):
            sel.antismash_alias_table(rows(("alpha acid", "Abc", "X"), ("beta acid", "ABC", "X")))

    def test_a_short_code_that_is_another_substrate_s_long_name_is_refused(self) -> None:
        with pytest.raises(ValueError, match="also the long name"):
            sel.antismash_alias_table(rows(("alpha acid", "beta acid", "X"), ("beta acid", "Bta", "X")))

    def test_a_norine_abbreviation_that_is_a_short_code_of_another_substrate_is_shadowed_not_guessed(self) -> None:
        aliases, details = sel.antismash_alias_table(rows(("alpha acid", "Alp", "X"), ("beta acid", "Bta", "alp")))
        assert aliases["alp"] == "alpha acid" and details["norine_shadowed"] == ["alp"] and details["norine_aliases"] == 0

    def test_a_row_without_a_name_is_refused(self) -> None:
        with pytest.raises(ValueError):
            sel.antismash_alias_table(rows((" ", "Abc", "X")))


class TestTheCommittedTable:
    def test_it_is_the_table_its_record_pins_and_the_record_counts_what_it_holds(self) -> None:
        table, record = sel.read_antismash_substrate_names()
        assert record["source"]["tool"] == "antiSMASH" and record["source"]["version"] == "8.0.4" and record["format"] == sel.ANTISMASH_NAMES_FORMAT
        aliases, details = sel.antismash_alias_table(table)
        assert {key: record["counts"][key] for key in details} == details and record["counts"]["substrates"] == len(table) == 282
        assert len(aliases) == details["short_codes"] + details["norine_aliases"] and details["short_codes"] == 282
        assert sel.antismash_aliases() == aliases
        summary = sel.antismash_alias_summary()
        assert summary["table_sha256"] == record["table_sha256"] and summary["antismash_version"] == "8.0.4" and summary["short_codes"] == 282

    def test_a_damaged_table_is_refused_never_read(self, tmp_path: Path) -> None:
        for name in (sel.ANTISMASH_NAMES_TABLE, sel.ANTISMASH_NAMES_RECORD):
            shutil.copy(DIRECTORY / name, tmp_path / name)
        sel.read_antismash_substrate_names(tmp_path)
        with (tmp_path / sel.ANTISMASH_NAMES_TABLE).open("a", encoding="utf-8") as handle:
            handle.write("an extra substrate\txtra\tX\n")
        with pytest.raises(ValueError, match="sha256 differs"):
            sel.read_antismash_substrate_names(tmp_path)
        record = json.loads((DIRECTORY / sel.ANTISMASH_NAMES_RECORD).read_text(encoding="utf-8"))
        record["format"] = "something/9"
        (tmp_path / sel.ANTISMASH_NAMES_RECORD).write_text(json.dumps(record), encoding="utf-8")
        with pytest.raises(ValueError, match="format"):
            sel.read_antismash_substrate_names(tmp_path)

    def test_a_record_whose_counts_are_not_the_table_s_is_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        for name in (sel.ANTISMASH_NAMES_TABLE, sel.ANTISMASH_NAMES_RECORD):
            shutil.copy(DIRECTORY / name, tmp_path / name)
        record = json.loads((tmp_path / sel.ANTISMASH_NAMES_RECORD).read_text(encoding="utf-8"))
        record["counts"]["norine_aliases"] += 1
        (tmp_path / sel.ANTISMASH_NAMES_RECORD).write_text(json.dumps(record), encoding="utf-8")
        monkeypatch.setattr(sel, "fungal_substrate_directory", lambda: tmp_path)
        sel._committed_aliases.cache_clear()  # noqa: SLF001
        try:
            with pytest.raises(ValueError, match="counts"):
                sel.antismash_aliases()
        finally:
            sel._committed_aliases.cache_clear()  # noqa: SLF001

    def test_the_license_and_the_pairs_are_antismash_s_own(self) -> None:
        table, record = sel.read_antismash_substrate_names()
        assert "AGPL-3.0-or-later" in record["source"]["licence"] and "never imported" in record["source"]["read_with"]
        by_long = {row["long"]: row for row in table}
        assert (by_long["4-chlorobenzoic acid"]["short"], by_long["anthranilic acid"]["short"], by_long["benzoic acid"]["short"]) == ("4clBza", "Ant", "Bza")


class TestTheKey:
    def test_antismash_s_short_code_meets_the_long_name_mibig_writes(self) -> None:
        assert sel.substrate_key("4clBza", to_raichu) == sel.substrate_key("4-chlorobenzoic acid", to_raichu) == "4-chlorobenzoic acid"
        assert sel.substrate_key("Ant", to_raichu) == sel.substrate_key("anthranilic acid", to_raichu)
        assert sel.substrate_key(" 4CLBZA ", to_raichu) == "4-chlorobenzoic acid"  # blanks and case are not part of a code

    def test_what_the_older_steps_resolve_keeps_its_key(self) -> None:
        names = {"Ala": "ALA", "alanine": "ALA", "valine": "VAL"}  # a stand-in for RAIChU's names: the codes antiSMASH writes for a RAIChU substrate
        for spelling in ("Ala", "alanine", "ALANINE ", "Dab", "Aad", "dHpg", "beta-ala", "Val", "valine", "4clBza", "something nobody names"):
            before = (sel.ABBREVIATIONS.get(spelling.strip().casefold()) or names.get(spelling.strip()) or spelling.strip().casefold()).casefold()
            if spelling.strip() == "4clBza":
                continue  # the one that moves, below
            assert sel.substrate_key(spelling, names.get) == before, spelling

    def test_a_name_raichu_gives_the_code_itself_is_never_replaced_by_the_long_name_s(self) -> None:
        """The alias is the last step: where RAIChU names the code, the key is the one the code always had (the Stachelhaus rows, PARAS's words)."""
        stand_in = {"Orn": "ORN-OF-THE-CODE", "ornithine": "ORN-OF-THE-LONG-NAME"}.get
        assert sel.substrate_key("Orn", stand_in) == "orn-of-the-code" and sel.substrate_key("ornithine", stand_in) == "orn-of-the-long-name"

    def test_an_abbreviation_of_the_stachelhaus_table_wins_over_the_alias(self) -> None:
        assert sel.substrate_key("Dab", to_raichu) == "2,4-diaminobutyric acid" and sel.substrate_key("Aad", to_raichu) == "2-aminoadipic acid"

    def test_the_alias_lands_on_the_key_the_long_name_has_where_raichu_names_it(self) -> None:
        """antiSMASH's `aIle` (allo-isoleucine) is no RAIChU name here; its long name is, so the code gets the long name's key."""
        stand_in = {"allo-isoleucine": "ALLOILE"}.get
        assert sel.substrate_key("aIle", stand_in) == sel.substrate_key("allo-isoleucine", stand_in) == "alloile"

    def test_an_unknown_spelling_is_its_own_key_as_before(self) -> None:
        assert sel.substrate_key("anthranillic acid", to_raichu) == "anthranillic acid"  # a misspelling that no table lists: nothing is guessed by edit distance


class TestTheReferences:
    ROWS = [
        {"substrate": "4-chlorobenzoic acid", "taxon_group": "fungal", "entries": "1", "domains": "1", "accessions": "BGC0000001"},
        {"substrate": "benzoic acid", "taxon_group": "other", "entries": "2", "domains": "3", "accessions": "-"},
    ]
    RECORD = {"table_sha256": "x", "source": {"database": "MIBiG", "release": "5.0rc1 (pre-release)"}, "counts": {}}

    def reference(self) -> sel.FungalSubstrateReference:
        return sel.FungalSubstrateReference.from_mibig_table(self.ROWS, self.RECORD, to_raichu)

    def test_the_short_code_gets_the_verdict_of_the_long_name(self) -> None:
        reference = self.reference()
        assert reference.judge("4clBza") is False and reference.judge("4-chlorobenzoic acid") is False
        assert reference.judge("Bza") is True and reference.judge("benzoic acid") is True  # only other taxa name it
        assert reference.judge("2clBza") is None  # named nowhere, still silent
        assert reference.counts("4clBza") == (1, 0)

    def test_a_stachelhaus_row_written_with_the_code_adds_to_the_same_substrate(self) -> None:
        stachelhaus = sel.FungalSubstrateReference.from_stachelhaus_rows(
            [{"substrate": "4clBza", "kingdom": "Fungi"}, {"substrate": "Bza", "kingdom": "Bacteria"}], to_raichu, "stachelhaus"
        )
        combined = sel.FungalSubstrateReference.combined([self.reference(), stachelhaus])
        assert combined.counts("4-chlorobenzoic acid") == (2, 0) and combined.counts("benzoic acid") == (0, 4)

    def test_the_record_says_the_alias_table_it_matched_through(self) -> None:
        record = self.reference().record()
        assert record["name_aliases"]["table"] == sel.ANTISMASH_NAMES_TABLE and record["name_aliases"]["antismash_version"] == "8.0.4"
        assert "antiSMASH's short code" in record["matching"]

    def test_a_damaged_alias_table_stops_the_build_of_a_reference(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def damaged() -> dict[str, str]:
            raise ValueError("the table is damaged")

        monkeypatch.setattr(sel, "antismash_aliases", damaged)
        with pytest.raises(ValueError, match="damaged"):
            self.reference()  # the orchestrator catches it and says the MIBiG reference could not be read (chemical_structure._fungal_reference)


@pytest.mark.integration
def test_the_committed_table_is_what_the_installed_antismash_gives_today() -> None:
    prefix = os.environ.get("FUNSUITE_ANTISMASH_ENV")
    if not prefix:
        pytest.skip("FUNSUITE_ANTISMASH_ENV names no funsuite-antismash environment (funsuite setup --tools antismash)")
    assert builder().main(["--antismash-env", prefix, "--check"]) == 0
