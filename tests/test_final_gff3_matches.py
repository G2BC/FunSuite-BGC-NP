"""T622 part 3: InterProScan matches as ``protein_match`` lines in genome coordinates through the CDS segments (synthetic, no tool runs)."""

from __future__ import annotations

from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.final_gff3 import gene_lines, protein_segments, read_interproscan_matches


def test_segments_through_plus_and_minus_strand_exons():
    plus = [(11, 19, 1), (31, 39, 1)]  # 18 nt = 6 residues
    assert protein_segments(plus, 1, 2, 5) == [(14, 19), (31, 36)]
    assert protein_segments(plus, 1, 1, 6) == [(11, 19), (31, 39)]
    minus = [(31, 39, -1), (11, 19, -1)]  # transcription order: high exon first
    assert protein_segments(minus, 1, 2, 5) == [(14, 19), (31, 36)][::-1] or protein_segments(minus, 1, 2, 5) == [(14, 19), (31, 36)]
    assert protein_segments(minus, 1, 1, 2) == [(34, 39)]
    assert protein_segments(plus, 2, 1, 1) == [(12, 14)]


def test_reader_and_lines(tmp_path):
    tsv = tmp_path / "ips.tsv"
    tsv.write_text(
        "p1\tmd5\t6\tPfam\tPF00001\tA domain\t2\t5\t1.0E-5\tPfam\td\tIPR000001\tx\t-\t-\n"
        "p1\tmd5\t6\tMobiDB-lite\tmobidb-lite\tdisorder\t1\t3\t-\tMobiDB\td\t-\t-\t-\t-\n"
    )
    matches = read_interproscan_matches(tsv)
    assert [m["signature"] for m in matches["p1"]] == ["PF00001"]
    assert read_interproscan_matches(tmp_path / "missing.tsv") == {}
    loc = FeatureLocation(10, 19, 1) + FeatureLocation(30, 39, 1)
    record = SeqRecord(Seq("A" * 50), id="s1", features=[
        SeqFeature(FeatureLocation(10, 39, 1), type="gene", qualifiers={"locus_tag": ["p1"]}),
        SeqFeature(loc, type="CDS", qualifiers={"locus_tag": ["p1"], "protein_id": ["p1"]}),
    ])
    lines = [line.split("\t") for line in gene_lines(record, {}, matches)]
    found = [f for f in lines if f[2] == "protein_match"]
    assert [(f[3], f[4]) for f in found] == [("14", "19"), ("31", "36")]
    assert found[0][1] == "Pfam" and found[0][5] == "1.0E-5"
    assert "Target=PF00001 2 5" in found[0][8] and "Dbxref=Pfam:PF00001,InterPro:IPR000001" in found[0][8]
    assert "Parent=p1.t1" in found[0][8]
