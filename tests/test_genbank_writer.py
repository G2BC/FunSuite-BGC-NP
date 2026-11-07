"""T217 (board decision 84, option A): FunSuite's GenBank writer leaves a long token whole, so a qualifier value reads back as written.

Biopython 1.81's ``GenBankWriter`` cuts a qualifier value at column 80 even in the middle of a token when no blank lies in the window, and
every reader joins the pieces with a blank. :class:`~funsuite_bgc_np.genbank_writer.FunSuiteGenBankWriter` breaks only at a blank (or
not at all) and is Biopython's writer in every other case. The corpora are synthetic.
"""

from __future__ import annotations

import io
import random
import string
from pathlib import Path

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.genbank_writer import FunSuiteGenBankWriter, write_genbank

ALPHABET = string.ascii_letters + string.digits + "_.-:"


def _record(**qualifiers: list[str | int]) -> SeqRecord:
    record = SeqRecord(Seq("ACGT" * 30), id="X", name="X", description="d")
    record.annotations["molecule_type"] = "DNA"
    record.features.append(SeqFeature(FeatureLocation(0, 60, strand=1), type="region", qualifiers=dict(qualifiers)))
    return record


def _biopython(record: SeqRecord) -> str:
    out = io.StringIO()
    SeqIO.write([record], out, "genbank")
    return out.getvalue()


def _ours(record: SeqRecord) -> str:
    out = io.StringIO()
    write_genbank([record], out)
    return out.getvalue()


def _back(text: str) -> dict[str, list[str]]:
    [record] = list(SeqIO.parse(io.StringIO(text), "genbank"))
    return dict(record.features[0].qualifiers)


def _token(rng: random.Random, low: int, high: int) -> str:
    return "".join(rng.choice(ALPHABET) for _ in range(rng.randint(low, high)))


class TestAUnbrokenValueReadsBackAsWritten:
    @pytest.mark.parametrize("length", [20, 41, 43, 58, 59, 60, 120, 400])
    def test_a_value_with_no_blank_is_on_one_line_at_any_length(self, length):
        value = "BGC_001_" + "N" * (length - 8)
        text = _ours(_record(standard_name=[value], region_id=[value], note=[value]))
        assert _back(text) == {"standard_name": [value], "region_id": [value], "note": [value]}
        assert f'/standard_name="{value}"\n' in text  # one line, wherever it ends

    def test_the_scaffold_of_the_card(self):
        value = "BGC_001_NODE_12_length_123456_cov_45.678901"  # 43 characters: /standard_name broke at column 80
        record = _record(standard_name=[value], region_id=[value])
        assert _back(_biopython(record))["standard_name"] != [value]  # the base: it reads back with a blank (when Biopython fixes this the subclass can go)
        assert _back(_ours(record)) == {"standard_name": [value], "region_id": [value]}

    def test_a_long_token_inside_a_value_with_blanks_stays_whole_and_the_line_breaks_at_the_next_blank(self):
        token = "X" * 100
        value = f"{token} and some words after it"
        text = _ours(_record(note=[value]))
        assert _back(text) == {"note": [value]}
        assert f'/note="{token}\n' in text and "and some words after it" in text

    def test_a_long_token_in_the_middle_of_a_value(self):
        value = "first words " + "Y" * 150 + " last words " + "Z" * 75 + " the end"
        assert _back(_ours(_record(note=[value]))) == {"note": [value]}

    def test_a_double_quote_is_escaped_as_biopython_does(self):
        value = 'BGC_001_NODE_12_length_123456_cov_45.678901_"quoted"_' + "q" * 30
        assert _back(_ours(_record(standard_name=[value]))) == {"standard_name": [value]}

    def test_every_random_value_reads_back_as_written(self):
        rng = random.Random(217)
        for _ in range(400):
            value = " ".join(_token(rng, 1, 150) for _ in range(rng.randint(1, 6)))
            key = rng.choice(["note", "standard_name", "region_id", "product", "inference"])
            assert _back(_ours(_record(**{key: [value]}))) == {key: [value]}, value

    def test_it_is_the_same_for_a_path_and_a_handle(self, tmp_path: Path):
        record = _record(standard_name=["BGC_001_" + "N" * 112])
        target = tmp_path / "x.gbk"
        assert write_genbank([record], target) == 1
        assert target.read_text() == _ours(record)
        assert write_genbank(record, tmp_path / "y.gbk") == 1  # a single record, as SeqIO.write takes it


class TestEverythingElseIsBiopythons:
    def test_a_value_with_a_blank_in_the_break_window_wraps_byte_for_byte_as_before(self):
        rng = random.Random(8)
        for _ in range(300):
            # tokens of at most 25 characters: every 58-column window holds a blank, so Biopython never cuts a token
            value = " ".join(_token(rng, 1, 25) for _ in range(rng.randint(1, 40)))
            key = rng.choice(["note", "product", "gene", "inference", "fs_summary"])
            record = _record(**{key: [value], "locus_tag": ["G1"], "codon_start": [1]})
            assert _ours(record) == _biopython(record), value

    def test_translation_keeps_biopythons_wrapping(self):
        protein = "".join(random.Random(3).choice("ACDEFGHIKLMNPQRSTVWY") for _ in range(900))
        record = _record(translation=[protein], note=["a"])
        assert _ours(record) == _biopython(record)
        assert _back(_ours(record))["translation"] == [protein]  # the reader removes the blanks of a translation
        assert "\n" + " " * 21 + "/translation=" in _ours(record)

    def test_an_integer_a_valueless_qualifier_and_a_short_value(self):
        record = _record(codon_start=[1], pseudo=[None], note=["short"], transl_table=[11])
        assert _ours(record) == _biopython(record)

    def test_the_rest_of_the_file_is_untouched(self):
        record = _record(note=["a" * 200])
        ours, theirs = _ours(record), _biopython(record)
        assert ours.split("FEATURES")[0] == theirs.split("FEATURES")[0]
        assert ours.split("ORIGIN")[1] == theirs.split("ORIGIN")[1]

    def test_the_writer_replaces_one_method_only(self):
        from Bio.SeqIO.InsdcIO import GenBankWriter

        changed = {name for name, member in vars(FunSuiteGenBankWriter).items() if callable(member)}
        assert changed == {"_write_feature_qualifier"}
        assert FunSuiteGenBankWriter.MAX_WIDTH == GenBankWriter.MAX_WIDTH == 80 and FunSuiteGenBankWriter.QUALIFIER_INDENT == 21
