"""T620 part (d), first slice: the curated Starbase record, the captain-family candidates with their Pfam evidence and the element summary (synthetic records)."""

from __future__ import annotations

from funsuite_bgc_np.starship import (
    SUMMARY_COLUMNS,
    captain_candidates,
    genbank_features,
    gff3_lines,
    parse_starbase_comment,
    summary_row,
)

COMMENT = {
    "Accession": "SSB1.1", "StarshipID": "x_s1", "Captain-ID": "x_s1", "Family": "Enterprise", "Evidence": "starfish", "Starbase-Release": "0.4.0-pre",
    "Element-Feature-001": "row 178: ctg:29320-57722(+); boundaryType=flank; upDR=ttaagccacac; downDR=tttaagccacac; upTIR=gggttgccgcttt; downTIR=aaagcggcctcaccc",
    "Element-Feature-002": "row 9: ctg:29330-57712(+); boundaryType=alt; upDR=a; downDR=b; upTIR=c; downTIR=d",
}
REPORT = {
    "input": {"length_bp": 28403},
    "genes": [
        {"locus_tag": "S_g00010", "start": 318, "end": 2967, "strand": 1, "family": {"families": ["tyr"], "domain_coverage": 0.823, "profile": "DUF3435"}},
        {"locus_tag": "S_g00020", "start": 3307, "end": 4637, "strand": 1},
    ],
    "starfish_captains": [], "rejected": [{}], "unsupported_candidates": [],
}
HITS = [
    {"accession": "PF11917.14", "name": "DUF3435", "frame": "1", "start": "1357", "end": "1668", "bitscore": "31.0", "i_evalue": "4.06e-09", "c_evalue": "1e-11"},
    {"accession": "PF11917.14", "name": "DUF3435", "frame": "2", "start": "1685", "end": "2218", "bitscore": "39.9", "i_evalue": "7.69e-12", "c_evalue": "2e-14"},
    {"accession": "PF00001.1", "name": "other", "frame": "1", "start": "4000", "end": "4100", "bitscore": "20", "i_evalue": "1", "c_evalue": "1"},
]


def test_the_starbase_comment_is_parsed_and_no_boundary_row_is_chosen():
    record = parse_starbase_comment(COMMENT, 28403)
    assert record["family"] == "Enterprise" and record["release"] == "0.4.0-pre"
    rows = record["element_features"]
    assert [r["row"] for r in rows] == [178, 9]
    assert [r["equals_record_length"] for r in rows] == [True, False]  # only the row whose span equals the record is placed on it
    assert parse_starbase_comment(None) is None


def test_a_pfam_only_tyr_gene_is_a_captain_family_domain_not_a_captain():
    (candidate,) = captain_candidates(REPORT, HITS)
    assert candidate["locus_tag"] == "S_g00010" and candidate["source"] == "family_domain"
    assert "split_across_frames" not in candidate and len(candidate["pfam_hits"]) == 2  # a six-frame scan crosses introns by nature: no longer evidence (T628); the unrelated Pfam hit is not the gene's
    assert "not a captain call" in candidate["label"]
    both = captain_candidates({**REPORT, "starfish_captains": [{"gene_id": "S_g00010"}]}, HITS)[0]
    assert both["source"] == "both" and "not a captain" not in both["label"]


def test_the_summary_row_and_the_final_features():
    block = {
        "starbase": parse_starbase_comment(COMMENT, 28403), "captain_candidates": captain_candidates(REPORT, HITS), "element_length_bp": 28403,
        "genes": {"kept": 2, "rejected": 1, "unsupported": 0}, "bgcs": [{"id": "BGC_1", "class": "Other", "whole_sequence": True}], "mobile_element_like_pfam_loci": 3,
    }
    row = summary_row("S", block, "complete")
    assert set(row) == set(SUMMARY_COLUMNS)
    assert (row["family"], row["boundary_row_matching_record"], row["direct_repeats"]) == ("Enterprise", "row 178 flank", "ttaagccacac/tttaagccacac")
    assert row["captain_agrees_with_curated_id"] == "not_comparable" and "split_across_frames" not in row["captain_candidate_details"]
    features = genbank_features(block, "S", 28403)
    assert [f.type for f in features] == ["mobile_element", "misc_feature", "misc_feature"]
    assert features[1].qualifiers["db_xref"] == ["PFAM:PF11917"]
    lines = gff3_lines(block, "S", 28403)
    assert lines[0].split("\t")[2] == "transposable_element" and [ln.split("\t")[2] for ln in lines[1:]] == ["protein_hmm_match"] * 2


def test_the_repeats_of_the_row_that_spans_the_record_are_placed_where_the_sequence_holds_them_and_nowhere_else():
    """T621: DR and TIR as repeat_region (GenBank) and direct_repeat / inverted_repeat (GFF3); a repeat that does not occur exactly once near its end is not placed."""
    from funsuite_bgc_np.starship import place_repeats

    sequence = "ttaagccacac" + "a" * 35 + "gggttgccgcttt" + "c" * 400 + "aaagcggcctcaccc" + "g" * 35 + "tttaagccacac"
    block = {"starbase": parse_starbase_comment(COMMENT, len(sequence) + 1)}
    assert place_repeats(block, sequence) == []  # the row of the comment does not equal this record
    block = {"starbase": parse_starbase_comment(COMMENT, 28403)}
    block["starbase"]["element_features"][0]["equals_record_length"] = True
    placed = {r["key"]: r for r in place_repeats(block, sequence)}
    assert placed["up_dr"]["start"] == 1 and placed["up_dr"]["end"] == 11 and placed["up_tir"]["start"] == 47
    assert placed["down_tir"]["strand"] == "-" and placed["down_dr"]["end"] == len(sequence)
    features = genbank_features(block, "ctg", len(sequence), sequence)
    assert sorted(f.qualifiers["rpt_type"][0] for f in features if f.type == "repeat_region") == ["direct", "direct", "inverted", "inverted"]
    lines = gff3_lines(block, "ctg", len(sequence), sequence)
    assert sum("\tdirect_repeat\t" in l for l in lines) == 2 and sum("\tinverted_repeat\t" in l for l in lines) == 2 and any("SO:0000294" in l for l in lines)
    assert not any("repeat" in l for l in gff3_lines(block, "ctg", len(sequence)))  # no sequence, no placement
