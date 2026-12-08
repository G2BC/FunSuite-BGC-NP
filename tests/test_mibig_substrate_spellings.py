"""The reviewed spellings of MIBiG's A-domain substrate names that stand for a substrate antiSMASH names in other words.

``implausible_for_taxon`` compares substrates by one key per substrate (``substrate_selection.substrate_key``). MIBiG writes a substrate as free text
(``anthanillic acid``, ``D-allo-threonine``, ``L-Ala``), and such a spelling was a substrate of its own until the reviewed table
``resources/chemical_structure/mibig_substrate_spellings.tsv`` listed it. These tests read the committed tables alone (a few kilobytes): the table and
its rules, the key, and the three substrates antiSMASH can call whose verdict the table changes.
"""

from __future__ import annotations

import pytest

from funsuite_bgc_np import substrate_selection as sel
from funsuite_bgc_np.chemical_structure import RaichuRunner

pytestmark = pytest.mark.heuristic  # the matching is FunSuite's: funsuite-heuristic:substrate-selection

to_raichu = RaichuRunner.map_substrate
ANTISMASH = [
    {"long": "anthranilic acid", "short": "Ant", "norine": "X"},
    {"long": "alanine", "short": "Ala", "norine": "Ala"},
    {"long": "allo-threonine", "short": "aThr", "norine": "aThr"},
    {"long": "2,4-diaminobutyric acid", "short": "Dab", "norine": "Dab"},
]
HEAD = "# version: 1.0.0\n# curation_status: reviewed\nmibig_spelling\tsubstrate\tkind\treason\n"


def table(*rows: str, head: str = HEAD) -> str:
    return head + "".join(row + "\n" for row in rows)


class TestTheCommittedTable:
    def test_it_is_reviewed_and_holds_the_twenty_three_spellings_by_kind(self) -> None:
        summary = sel.mibig_spelling_summary()
        assert summary["table"] == sel.MIBIG_SPELLINGS_TABLE and summary["version"] == "1.0.0" and summary["curation_status"] == "reviewed"
        assert summary["spellings"] == 23 and summary["by_kind"] == {"typo": 1, "descriptor": 4, "d_form": 6, "l_form": 12}
        raw = (sel.fungal_substrate_directory() / sel.MIBIG_SPELLINGS_TABLE).read_bytes()
        assert summary["table_sha256"] == sel.sha256_of(raw)

    def test_every_spelling_is_a_name_of_the_mibig_table_that_no_older_step_reads(self) -> None:
        """A row whose spelling MIBiG does not write, or that RAIChU already names, would never act."""
        rows, _record = sel.read_fungal_substrate_table()
        written = {row["substrate"].strip().casefold() for row in rows}
        for spelling in sel.mibig_spellings():
            assert spelling in written, spelling
            assert to_raichu(spelling) is None and spelling not in sel.ABBREVIATIONS and spelling not in sel.antismash_aliases(), spelling

    def test_every_substrate_is_a_long_name_as_antismash_writes_it(self) -> None:
        names, _record = sel.read_antismash_substrate_names()
        long_names = {row["long"] for row in names}
        assert set(sel.mibig_spellings().values()) <= long_names
        assert sel.mibig_spellings()["anthanillic acid"] == "anthranilic acid" and sel.mibig_spellings()["l-ala"] == "alanine"

    def test_no_header_comment_is_read_as_a_statement_of_the_table(self) -> None:
        text = (sel.fungal_substrate_directory() / sel.MIBIG_SPELLINGS_TABLE).read_text(encoding="utf-8")
        stated = [line for line in text.splitlines() if line.startswith("#") and sel._SPELLINGS_HEADER_LINE.match(line)]  # noqa: SLF001
        assert stated == ["# version: 1.0.0", "# curation_status: reviewed"]


class TestTheRulesOfTheTable:
    def test_a_table_is_read_into_its_spellings_and_its_summary(self) -> None:
        spellings, summary = sel.parse_mibig_spellings(
            table("anthanillic acid\tAnthranilic Acid\ttypo\ta misspelling", "D-allo-threonine\tallo-threonine\td_form\tthe D-form"), ANTISMASH
        )
        assert spellings == {"anthanillic acid": "anthranilic acid", "d-allo-threonine": "allo-threonine"}  # the long name as antiSMASH writes it
        assert summary["spellings"] == 2 and summary["by_kind"] == {"typo": 1, "descriptor": 0, "d_form": 1, "l_form": 0}
        assert summary["curation_status"] == "reviewed" and summary["version"] == "1.0.0"

    def test_a_proposed_table_is_read_and_says_so(self) -> None:
        head = HEAD.replace("reviewed", "proposed")
        spellings, summary = sel.parse_mibig_spellings(table("L-Ala\talanine\tl_form\tthe prefix", head=head), ANTISMASH)
        assert spellings == {"l-ala": "alanine"} and summary["curation_status"] == "proposed"

    @pytest.mark.parametrize(
        ("text", "says"),
        [
            (table("L-Ala\talanine\tl_form\tr", head="# curation_status: reviewed\nmibig_spelling\tsubstrate\tkind\treason\n"), "no '# version:' line"),
            (table("L-Ala\talanine\tl_form\tr", head="# version: 1.0.0\nmibig_spelling\tsubstrate\tkind\treason\n"), "no '# curation_status:' line"),
            (table("L-Ala\talanine\tl_form\tr", head=HEAD.replace("reviewed", "signed")), "curation_status is one of proposed, reviewed"),
            (table("L-Ala\talanine\tl_form\tr", head="# version: 1.0.0\n# curation_status: reviewed\nspelling\tsubstrate\tkind\treason\n"), "the columns are not"),
            (table("L-Ala\talanine\tl_form\t"), "a reason for every row"),
            (table("L-Ala\talanine\tl_form"), "a reason for every row"),
            (table("L-Ala\talanine\tsynonym\tr"), "the kind 'synonym' is none of"),
            (table("L-Ala\talanine\tl_form\tr", "l-ala\talanine\tl_form\tr"), "listed twice"),
            (table("L-Ala\talanin\tl_form\tr"), "'alanin' is no long name"),
            (table("L-Ala\tAla\tl_form\tr"), "'Ala' is no long name"),  # a short code is not the name a spelling stands for
            (table("alanine\tallo-threonine\ttypo\tr"), "already a name, a code or an abbreviation"),  # a long name of antiSMASH is never renamed
            (table("aThr\talanine\ttypo\tr"), "already a name, a code or an abbreviation"),  # nor one of its short codes
            (table("Dab\talanine\ttypo\tr"), "already a name, a code or an abbreviation"),  # nor an abbreviation the key reads first
        ],
    )
    def test_a_table_that_breaks_its_rules_is_refused(self, text: str, says: str) -> None:
        with pytest.raises(ValueError, match=says):
            sel.parse_mibig_spellings(text, ANTISMASH)


class TestTheKey:
    def test_each_listed_spelling_has_the_key_of_the_substrate_it_stands_for(self) -> None:
        for spelling, substrate in sel.mibig_spellings().items():
            assert sel.substrate_key(spelling, to_raichu) == sel.substrate_key(substrate, to_raichu), spelling
        assert sel.substrate_key(" Anthanillic Acid ", to_raichu) == "anthranilic acid"  # blanks and case are not part of a spelling
        assert sel.substrate_key("D-tyrosine", to_raichu) == sel.substrate_key("Tyr", to_raichu) == sel.substrate_key("L-Tyr", to_raichu)

    def test_a_spelling_that_is_not_listed_stays_a_substrate_of_its_own(self) -> None:
        """Nothing is matched by likeness: MIBiG's hyphenated name of an amino acid antiSMASH names without the hyphen is not in the reviewed table."""
        assert sel.substrate_key("2S-amino-decanoic acid", to_raichu) == "2s-amino-decanoic acid" != sel.substrate_key("2S-aminodecanoic acid", to_raichu)
        assert sel.substrate_key("D-alanine", to_raichu) != sel.substrate_key("alanine", to_raichu)  # a D-form antiSMASH names itself is its own substrate

    def test_the_step_is_the_last_before_the_bare_spelling(self) -> None:
        """Where RAIChU names the spelling itself, the key is RAIChU's, as it always was; the table is read only for a spelling nothing else resolves."""
        stand_in = {"anthanillic acid": "NAMED-BY-RAICHU", "tyrosine": "TYR-OF-RAICHU"}.get
        assert sel.substrate_key("anthanillic acid", stand_in) == "named-by-raichu"
        assert sel.substrate_key("D-tyrosine", stand_in) == "tyr-of-raichu"  # the substrate's own RAIChU name where RAIChU has one


@pytest.fixture(scope="module")
def reference() -> sel.FungalSubstrateReference:
    rows, record = sel.read_fungal_substrate_table()
    return sel.FungalSubstrateReference.from_mibig_table(rows, record, to_raichu)


class TestTheMarker:
    """The committed MIBiG table alone (the Stachelhaus table is installed by setup and writes none of these spellings)."""

    def test_the_three_substrates_antismash_can_call_whose_verdict_changes(self, reference: sel.FungalSubstrateReference) -> None:
        # a fungal entry writes "2S-amino-octanoic-acid": named nowhere before, met in fungi now
        assert reference.judge("2S-aminooctanoic acid") is False and reference.judge("nOct") is False and reference.counts("nOct") == (1, 0)
        # a fungal entry writes "D-allo-threonine" (BGC0001515): only other taxa named allo-threonine before
        assert reference.judge("allo-threonine") is False and reference.judge("aThr") is False and reference.counts("aThr") == (1, 7)
        # only an entry of another taxon writes "3-methylleucine": named nowhere before, not met in fungi now
        assert reference.judge("3S-methylleucine") is True and reference.judge("meLeu") is True and reference.counts("meLeu") == (0, 1)

    def test_the_verdicts_of_the_substrates_antismash_can_call(self, reference: sel.FungalSubstrateReference) -> None:
        names, _record = sel.read_antismash_substrate_names()
        verdicts = [reference.judge(row["long"]) for row in names]
        assert (verdicts.count(True), verdicts.count(False), verdicts.count(None)) == (132, 76, 74)  # 132, 74 and 76 before the table
        assert [reference.judge(row["short"]) for row in names] == verdicts  # a short code has the verdict of its long name

    def test_a_listed_spelling_adds_to_the_counts_of_its_substrate(self, reference: sel.FungalSubstrateReference) -> None:
        assert reference.counts("anthranilic acid") == reference.counts("anthanillic acid") == (4, 4)  # (2, 0) under its own spelling alone
        assert reference.judge("L-Ala") is False and reference.judge("D-tyrosine") is False  # the verdict of alanine and of tyrosine

    def test_the_record_names_the_table_it_matched_through(self, reference: sel.FungalSubstrateReference) -> None:
        record = reference.record()
        assert record["spelling_variants"] == sel.mibig_spelling_summary() and record["spelling_variants"]["curation_status"] == "reviewed"
        assert "a reviewed spelling variant of MIBiG" in record["matching"]

    def test_a_damaged_table_stops_the_build_of_a_reference(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def damaged() -> dict[str, str]:
            raise ValueError("the table is damaged")

        monkeypatch.setattr(sel, "mibig_spellings", damaged)
        rows, record = sel.read_fungal_substrate_table()
        with pytest.raises(ValueError, match="damaged"):
            sel.FungalSubstrateReference.from_mibig_table(rows, record, to_raichu)
