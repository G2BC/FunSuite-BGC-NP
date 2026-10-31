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


def test_antismash_domains_become_protein_match_lines(tmp_path):
    from funsuite_bgc_np.final_gff3 import read_antismash_domains

    antismash = tmp_path / "antismash"
    antismash.mkdir()
    gbk = (
        "LOCUS       s1                        60 bp    DNA     linear   UNK 01-JAN-1980\nFEATURES             Location/Qualifiers\n"
        "     PFAM_domain     join(14..19,31..36)\n                     /aSDomain=\"Ketoacyl-synt\"\n                     /aSTool=\"fullhmmer\"\n"
        "                     /db_xref=\"PF00109.30\"\n                     /description=\"Beta-ketoacyl synthase\"\n                     /evalue=\"3.4E-32\"\n"
        "                     /locus_tag=\"p1\"\n                     /protein_start=\"2\"\n                     /protein_end=\"5\"\n"
        "ORIGIN\n        1 aaaaaaaaaa aaaaaaaaaa aaaaaaaaaa aaaaaaaaaa aaaaaaaaaa aaaaaaaaaa\n//\n"
    )
    (antismash / "s1.gbk").write_text(gbk, encoding="utf-8")
    (antismash / "s1.region001.gbk").write_text(gbk.replace("PF00109", "PF99999"), encoding="utf-8")  # region files hold the same features: left out
    domains = read_antismash_domains(antismash)
    assert list(domains) == ["p1"] and [d["signature"] for d in domains["p1"]] == ["PF00109"] and domains["p1"][0]["score"] == "3.4E-32"
    assert read_antismash_domains(tmp_path / "missing") == {}
    loc = FeatureLocation(10, 19, 1) + FeatureLocation(30, 39, 1)
    record = SeqRecord(Seq("A" * 50), id="s1", features=[
        SeqFeature(FeatureLocation(10, 39, 1), type="gene", qualifiers={"locus_tag": ["p1"]}),
        SeqFeature(loc, type="CDS", qualifiers={"locus_tag": ["p1"], "protein_id": ["p1"]}),
    ])
    found = [f.split("\t") for f in gene_lines(record, {}, None, domains) if "\tprotein_match\t" in f]
    assert [(f[1], f[3], f[4], f[5]) for f in found] == [("antiSMASH", "14", "19", "3.4E-32"), ("antiSMASH", "31", "36", "3.4E-32")]
    assert "Target=PF00109 2 5" in found[0][8] and "Dbxref=Pfam:PF00109" in found[0][8] and "e_value=3.4E-32" in found[0][8]


def test_the_gff3_type_names_are_the_terms_of_the_pinned_so_release():
    from importlib import resources

    from funsuite_bgc_np import final_gff3, starship
    from funsuite_bgc_np.consolidation.etl import BGC_GFF3_TYPE

    text = resources.files("funsuite_bgc_np").joinpath("resources/schema/so_terms.tsv").read_text(encoding="utf-8")
    rows = [line.split("\t") for line in text.splitlines() if line.strip() and not line.startswith("#")]
    assert rows[0] == ["name", "id"]
    pinned = dict(rows[1:])
    assert "2026-08-07" in text and final_gff3.SO_RELEASE == "2026-08-07" and pinned["protein_match"] == "SO:0000349"
    used = {final_gff3.PROTEIN_MATCH, BGC_GFF3_TYPE, "gene", "mRNA", "exon", "CDS", *(name for name, _ in starship.SO_TERMS.values())}
    assert used <= set(pinned), sorted(used - set(pinned))
    assert {name: so_id for name, so_id in starship.SO_TERMS.values()} == {name: pinned[name] for name, _ in starship.SO_TERMS.values()}
