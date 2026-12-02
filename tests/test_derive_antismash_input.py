"""``tests/benchmark/derive_antismash_input.py``: the copy of a GenBank annotation that antiSMASH accepts, and the record of what it leaves out.

Unit tier: two tiny excerpts of the real RefSeq files that antiSMASH 8.0.4 refuses (``tests/fixtures/antismash_input/README.md`` says where they come from) and small synthetic records
for each rule. The expectations are counted here, from the text of the files, by a rule that shares no code with the tool. The last tests read the committed drop records of the two
real assemblies (``tests/benchmark/truth_sets/<assembly>/antismash_input_dropped.tsv.gz``, made from the unmodified RefSeq files) against their draft truth sets.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest
from Bio import SeqIO

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "benchmark" / "derive_antismash_input.py"
FIXTURES = ROOT / "tests" / "fixtures" / "antismash_input"
TRUTH = ROOT / "tests" / "benchmark" / "truth_sets"
BOTRYTIS = FIXTURES / "botrytis_cinerea_repeated_location.gbff"
PENICILLIUM = FIXTURES / "penicillium_rubens_long_translation.gbff"


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("derive_antismash_input_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def feature_blocks(text: str) -> list[tuple[int, list[str]]]:
    """``(index of its first line, its lines)`` of each feature of a one-record file's table, by an independent reading: a line with five spaces and a key starts one, 21 spaces continue it."""
    blocks: list[tuple[int, list[str]]] = []
    in_table = False
    for index, line in enumerate(text.split("\n")):
        if line.startswith("FEATURES"):
            in_table = True
        elif line.startswith(("ORIGIN", "//")):
            in_table = False
        elif in_table and re.match(r" {5}\S", line):
            blocks.append((index, [line]))
        elif in_table and line.startswith(" " * 21):
            blocks[-1][1].append(line)
    return blocks


def text_without(text: str, *, protein: str | None = None, locus: str | None = None) -> str:
    """``text`` with the one CDS block that names ``protein`` (or, with ``locus``, the CDS block of that locus tag) cut out: what the copy must be, written without the tool."""
    lines = text.split("\n")
    for start, block in feature_blocks(text):
        joined = "\n".join(block)
        if block[0].startswith("     CDS ") and ((protein and f'/protein_id="{protein}"' in joined) or (locus and f'/locus_tag="{locus}"' in joined)):
            return "\n".join(lines[:start] + lines[start + len(block) :])
    raise AssertionError("no such CDS block")


class TestTheRealExcerpts:
    def test_a_repeated_location_leaves_out_the_later_feature_and_changes_nothing_else(self, tool, tmp_path):
        text = BOTRYTIS.read_text()
        record = tool.derive(BOTRYTIS, tmp_path / "out" / BOTRYTIS.name)
        assert record is not None
        copy = (tmp_path / "out" / BOTRYTIS.name).read_text()
        assert copy == text_without(text, protein="XP_024545930.1")  # the first in the file is kept, byte for byte what it was
        assert 'protein_id="XP_024545929.1"' in copy and 'protein_id="XP_024545930.1"' not in copy
        assert len(feature_blocks(copy)) == len(feature_blocks(text)) - 1  # only that block is gone
        dropped = record["dropped"]
        assert dropped == {
            "total": 1, "same_location": 1, "translation_longer_than_location": 0, "locations_shared": 1, "kept_feature_translation_differs": 0, "genes_without_a_cds_feature": [],
        }
        rows = list(csv.DictReader((tmp_path / "out" / f"{BOTRYTIS.name}.dropped.tsv").open(newline=""), delimiter="\t"))
        assert rows == [
            {
                "record": "NC_037310.1", "locus_tag": "BCIN_01g00450", "protein_id": "XP_024545930.1", "location": "join{[198917:204108](+), [204158:205270](+)}",
                "reason": "same_location", "detail": "same translation", "kept_locus_tag": "BCIN_01g00450", "kept_protein_id": "XP_024545929.1",
            }
        ]

    def test_a_translation_longer_than_its_location_leaves_out_the_cds_and_keeps_its_gene_and_mrna(self, tool, tmp_path):
        text = PENICILLIUM.read_text()
        record = tool.derive(PENICILLIUM, tmp_path / PENICILLIUM.name)
        copy = (tmp_path / PENICILLIUM.name).read_text()
        assert copy == text_without(text, locus="Pc21g00390")
        kinds = [(b[0].split()[0], b[1].strip()) for _, b in feature_blocks(copy)]
        assert ("gene", '/locus_tag="Pc21g00390"') in kinds and ("mRNA", '/locus_tag="Pc21g00390"') in kinds and ("CDS", '/locus_tag="Pc21g00390"') not in kinds
        assert record["dropped"]["genes_without_a_cds_feature"] == ["Pc21g00390"] and record["dropped"]["translation_longer_than_location"] == 1
        (row,) = csv.DictReader((tmp_path / f"{PENICILLIUM.name}.dropped.tsv").open(newline=""), delimiter="\t")
        assert (row["locus_tag"], row["protein_id"], row["location"], row["reason"]) == ("Pc21g00390", "XP_002567114.1", "[79202:79959](-)", "translation_longer_than_location")
        assert row["detail"] == "translation needs 999 bases, location holds 757; exception: reasons given in citation" and row["kept_locus_tag"] == ""

    def test_the_record_holds_the_sha256_of_the_input_and_the_copy_and_the_same_input_gives_the_same_bytes(self, tool, tmp_path):
        first = tool.derive(BOTRYTIS, tmp_path / "a" / BOTRYTIS.name)
        second = tool.derive(BOTRYTIS, tmp_path / "b" / BOTRYTIS.name)
        assert first == second
        assert first["input"]["sha256"] == sha256(BOTRYTIS) and first["output"]["sha256"] == sha256(tmp_path / "a" / BOTRYTIS.name)
        assert first["output"]["sha256"] == sha256(tmp_path / "b" / BOTRYTIS.name) != first["input"]["sha256"]
        for name in (f"{BOTRYTIS.name}.dropped.tsv", f"{BOTRYTIS.name}.derivation.json"):
            assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
        assert first["dropped_record"] == {"file": f"{BOTRYTIS.name}.dropped.tsv", "sha256": sha256(tmp_path / "a" / f"{BOTRYTIS.name}.dropped.tsv")}
        assert json.loads((tmp_path / "a" / f"{BOTRYTIS.name}.derivation.json").read_text()) == first
        assert first["input"]["cds_features"] == 3 and first["output"]["cds_features"] == 2 and first["input"]["records"] == 1
        assert not list((tmp_path / "a").glob(".*")), "no temporary file is left"

    def test_the_copy_has_neither_a_repeated_location_nor_a_translation_that_does_not_fit(self, tool, tmp_path):
        for source in (BOTRYTIS, PENICILLIUM):
            tool.derive(source, tmp_path / source.name)
            (record,) = SeqIO.parse(tmp_path / source.name, "genbank")
            cds = [f for f in record.features if f.type == "CDS"]
            assert len({str(f.location) for f in cds}) == len(cds)
            assert all(len(f.qualifiers["translation"][0]) * 3 <= len(f.location) for f in cds)

    def test_a_file_that_needs_nothing_gets_no_copy(self, tool, tmp_path, capsys):
        clean = tmp_path / "clean.gbff"
        clean.write_text(text_without(BOTRYTIS.read_text(), protein="XP_024545930.1"))
        assert tool.derive(clean, tmp_path / "out" / "clean.gbff") is None and not (tmp_path / "out").exists()
        assert tool.main([str(clean), str(tmp_path / "out2" / "clean.gbff")]) == 0
        assert "nothing to leave out of clean.gbff" in capsys.readouterr().out and not (tmp_path / "out2").exists()
        with pytest.raises(ValueError, match="another file"):
            tool.derive(BOTRYTIS, BOTRYTIS)

    def test_the_command_line_says_what_it_left_out(self, tool, tmp_path, capsys):
        assert tool.main([str(PENICILLIUM), str(tmp_path / "p.gbff")]) == 0
        said = capsys.readouterr().out
        assert "1 CDS feature(s) left out of 4" in said and "1 with a translation longer than the location allows" in said and "1 gene(s) have no CDS feature left" in said


def record_text(cds: list[tuple[str, str, str]], *, name: str = "TESTREC") -> str:
    """A one-record GenBank file: ``cds`` is ``(location, locus tag, translation)``; each CDS is preceded by its own gene feature."""
    lines = [
        f"LOCUS       {name:<16} {60:>11} bp    DNA     linear   CON 01-JAN-2026",
        f"ACCESSION   {name}",
        f"VERSION     {name}.1",
        "FEATURES             Location/Qualifiers",
        "     source          1..60",
        '                     /organism="Test fungus"',
    ]
    for number, (location, tag, translation) in enumerate(cds, 1):
        lines += [
            f"     gene            {location}",
            f'                     /locus_tag="{tag}"',
            f"     CDS             {location}",
            f'                     /locus_tag="{tag}"',
            f'                     /protein_id="XP_{number:03d}.1"',
            f'                     /translation="{translation}"',
        ]
    lines += ["ORIGIN", "        1 " + "acgt" * 15, "//"]
    return "\n".join(lines) + "\n"


def derive_text(tool, tmp_path: Path, text: str):
    source = tmp_path / "in.gbff"
    source.write_text(text)
    record = tool.derive(source, tmp_path / "out" / "in.gbff")
    rows = []
    if record is not None:
        rows = list(csv.DictReader((tmp_path / "out" / "in.gbff.dropped.tsv").open(newline=""), delimiter="\t"))
    return record, rows


class TestTheRules:
    def test_the_translation_rule_comes_first_so_a_valid_feature_at_the_same_location_is_kept(self, tool, tmp_path):
        """antiSMASH checks a translation when it builds the feature and the location only when it adds it: a CDS it refuses for its translation never takes its location."""
        record, rows = derive_text(tool, tmp_path, record_text([("101..130", "g1", "M" * 20), ("101..130", "g1", "M" * 9)]))
        assert [(r["protein_id"], r["reason"]) for r in rows] == [("XP_001.1", "translation_longer_than_location")]  # 60 bases do not fit 30
        assert record["dropped"]["total"] == 1 and record["dropped"]["genes_without_a_cds_feature"] == []  # the valid feature of the same gene is kept

    def test_the_first_feature_of_a_location_is_kept_and_each_other_says_whether_it_shares_the_translation(self, tool, tmp_path):
        record, rows = derive_text(
            tool, tmp_path, record_text([("101..130", "g1", "M" * 9), ("101..130", "g1", "M" * 9), ("101..130", "g1b", "A" * 9), ("131..160", "g2", "M" * 9)])
        )
        assert [(r["protein_id"], r["detail"], r["kept_protein_id"], r["kept_locus_tag"]) for r in rows] == [
            ("XP_002.1", "same translation", "XP_001.1", "g1"),
            ("XP_003.1", "TRANSLATION DIFFERS", "XP_001.1", "g1"),
        ]
        assert record["dropped"]["same_location"] == 2 and record["dropped"]["locations_shared"] == 1 and record["dropped"]["kept_feature_translation_differs"] == 1
        assert record["dropped"]["genes_without_a_cds_feature"] == ["g1b"]  # the feature that had its own locus tag and another protein: its gene is lost, and the record says so

    def test_a_translation_may_overrun_a_location_with_exactly_one_open_end_and_never_with_none_or_both(self, tool, tmp_path):
        too_long = "M" * 20  # 60 bases against 30 (20 in the spliced cases)
        cases = {
            "101..130": True,
            "<101..130": False,
            "101..>130": False,
            "<101..>130": True,
            "complement(101..130)": True,
            "complement(<101..130)": False,  # the low end of a reverse-strand feature is its end: one open end
            "complement(101..>130)": False,
            "complement(<101..>130)": True,
            # a spliced feature: the open marks are on the first and the last exon of the location as the strand reads it (antiSMASH's own reading)
            "join(101..110,121..130)": True,
            "join(<101..110,121..130)": False,
            "join(101..110,121..>130)": False,
            "join(<101..110,121..>130)": True,
            "complement(join(101..110,121..130))": True,
            "complement(join(<101..110,121..130))": False,
            "complement(join(101..110,121..>130))": False,
            "complement(join(<101..110,121..>130))": True,
        }
        for location, dropped in cases.items():
            record, rows = derive_text(tool, tmp_path, record_text([(location, "g1", too_long)]))
            assert (record is not None) is dropped, location
            assert (not dropped) or rows[0]["reason"] == "translation_longer_than_location"

    def test_a_translation_that_fits_and_a_cds_shorter_than_three_bases_are_never_candidates(self, tool, tmp_path):
        record, _ = derive_text(tool, tmp_path, record_text([("101..130", "g1", "M" * 10), ("201..202", "g2", "M" * 5), ("201..202", "g2", "M" * 5)]))
        assert record is None  # 30 bases fit 30; the two-base CDS features are skipped as antiSMASH skips them

    def test_a_join_is_a_location_of_its_own_and_the_strand_is_part_of_it(self, tool, tmp_path):
        text = record_text(
            [("join(101..110,121..130)", "g1", "M" * 6), ("join(101..110,121..130)", "g1", "M" * 6), ("101..130", "g2", "M" * 6), ("complement(101..130)", "g3", "M" * 6)]
        )
        _, rows = derive_text(tool, tmp_path, text)
        assert [r["protein_id"] for r in rows] == ["XP_002.1"]  # the unspliced and the reverse-strand feature of the same span are other locations

    def test_the_text_and_the_parsed_record_must_agree_or_no_copy_is_kept(self, tool, tmp_path):
        source = tmp_path / "in.gbff"
        source.write_text(record_text([("101..130", "g1", "M" * 9), ("101..130", "g1", "M" * 9)]))
        plan = tool.plan_drops(source)
        plan.expected[0] = [(1, "another_gene")]
        with pytest.raises(RuntimeError, match="the text and the parsed record disagree"):
            tool.copy_without(source, tmp_path / "out.gbff", plan)
        assert not (tmp_path / "out.gbff").exists() and not list(tmp_path.glob(".*"))
        plan = tool.plan_drops(source)
        plan.cds_features += 1
        with pytest.raises(RuntimeError, match="not read the same way twice"):
            tool.copy_without(source, tmp_path / "out.gbff", plan)
        assert not (tmp_path / "out.gbff").exists()

    def test_every_record_is_read_and_a_second_record_is_counted_from_its_own_start(self, tool, tmp_path):
        two = record_text([("101..130", "g1", "M" * 9), ("101..130", "g1", "M" * 9)]) + record_text([("101..130", "h1", "M" * 9), ("101..130", "h1", "M" * 9)], name="SECOND")
        record, rows = derive_text(tool, tmp_path, two)
        assert [(r["record"], r["locus_tag"]) for r in rows] == [("TESTREC.1", "g1"), ("SECOND.1", "h1")] and record["input"]["records"] == 2
        assert (tmp_path / "out" / "in.gbff").read_text().count("/protein_id=") == 2


def committed_record(assembly: str) -> list[dict[str, str]]:
    with gzip.open(TRUTH / assembly / "antismash_input_dropped.tsv.gz", "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def truth_tags(assembly: str) -> set[str]:
    tags: set[str] = set()
    with (TRUTH / assembly / "clusters.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            tags |= {tag for tag in row["locus_tags"].split(";") if tag} | {tag for tag in row["backbone_genes"].split(";") if tag}
    with (TRUTH / assembly / "locus_tag_coordinates.tsv").open(newline="", encoding="utf-8") as handle:
        tags |= {row["locus_tag"] for row in csv.DictReader(handle, delimiter="\t")}
    return tags


def lost_genes(rows: list[dict[str, str]]) -> set[str]:
    """The locus tags of a drop record with no CDS feature left: a left-out feature is no loss when the feature kept at its location carries its locus tag."""
    return {row["locus_tag"] for row in rows if row["locus_tag"] and row["kept_locus_tag"] != row["locus_tag"]}


class TestTheTruthSetsSurvive:
    """The records are made from the unmodified RefSeq files of the two assemblies the calibration campaign cannot give antiSMASH as published
    (``python tests/benchmark/derive_antismash_input.py <the .gbff> <copy>``; the sha256 of the files are in the campaign's fetch manifest)."""

    def test_the_two_records_count_what_antismash_refused(self):
        botrytis, penicillium = committed_record("GCF_000143535.2"), committed_record("GCF_000226395.1")
        assert len(botrytis) == 706 and {r["reason"] for r in botrytis} == {"same_location"} and len({(r["record"], r["location"]) for r in botrytis}) == 555
        assert {r["detail"] for r in botrytis} == {"same translation"}  # the proteome of the copy is the assembly's
        assert len(penicillium) == 84 and {r["reason"] for r in penicillium} == {"translation_longer_than_location"} and len({r["locus_tag"] for r in penicillium}) == 84
        assert sum("reasons given in citation" in r["detail"] for r in penicillium) == 83  # the 84th has no exception

    def test_no_gene_of_a_truth_set_is_lost_from_the_copy(self):
        for assembly in ("GCF_000143535.2", "GCF_000226395.1"):
            tags = truth_tags(assembly)
            assert tags, assembly
            assert not tags & lost_genes(committed_record(assembly)), assembly

    def test_a_truth_set_gene_in_the_record_is_a_repeated_location_and_keeps_its_locus_tag_and_translation(self):
        """B. cinerea's botrydial gene BCIN_12g06420 has an alternative transcript at the same CDS location: the record names it, the copy keeps the other feature, with the same locus tag
        and the same translation; *P. rubens* has no truth-set gene among the 84 genes left out."""
        in_record = [row for row in committed_record("GCF_000143535.2") if row["locus_tag"] in truth_tags("GCF_000143535.2")]
        assert [(r["locus_tag"], r["reason"], r["detail"], r["kept_locus_tag"]) for r in in_record] == [("BCIN_12g06420", "same_location", "same translation", "BCIN_12g06420")]
        assert not {row["locus_tag"] for row in committed_record("GCF_000226395.1")} & truth_tags("GCF_000226395.1")
