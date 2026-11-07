"""T620 part (d), first slice: the curated Starbase record, the captain-family candidates with their Pfam evidence and the element summary (synthetic records)."""

from __future__ import annotations

from funsuite_bgc_np.starship import (
    COMPONENT_COLUMNS,
    FAMILY_LABELS,
    SUMMARY_COLUMNS,
    captain_calls,
    captain_candidates,
    captains_of,
    component_counts,
    component_records,
    component_rows,
    gene_attributes,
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


# ---- T628 (board decision 72): every starfish captain is listed, the components are carried and written, a remnant is an uncurated feature


def _component(family: str, tag: str | None, state: str, number: int, **kw) -> dict:
    return {
        "component_id": f"SC{number:03d}", "family": family, "contig": "S", "locus_id": f"FL{number:03d}", "start": kw.get("start", 100 * number), "end": kw.get("end", 100 * number + 50), "strand": 1,
        "locus_tag": tag, "gene_start": 1 if tag else None, "gene_end": 2 if tag else None, "other_models": [], "profiles": kw.get("profiles", []), "domain_coverage": kw.get("coverage", 0.9 if tag else None),
        "coverage_profile": "x", "coverage_floor": 0.5, "captain_call": "called" if family == "tyr" else "not_applicable", "captain_family": "prometheusFam" if family == "tyr" else None,
        "captain_bitscore": 100.0 if family == "tyr" else None, "captain_evalue": 1e-30 if family == "tyr" else None, "state": state, "state_reasons": kw.get("reasons", [f"{state} because"]),
        "lesions": [], "lesions_assessed": True, "state_rule_version": "1", "method": "funsuite-heuristic:starship-component-state",
    }


COMPONENTS = [
    _component("tyr", "S_g00010", "intact", 1, profiles=[{"source": "starfish", "name": "prometheusFam", "accession": None, "bitscore": 566.2, "evalue": 5.9e-174, "hits": 1, "method": "upstream:starfish@1.1.0"}]),
    _component("tyr", "S_g00020", "disrupted", 2),
    _component("fre", None, "remnant", 3, reasons=["a domain with no gene"]),
    _component("myb", "S_g00030", "truncated", 4, reasons=["covers 30%"]),
]
CAPTAINS = [
    {"gene_id": "S_g00010", "contig": "S", "start": 318, "end": 2967, "strand": 1, "gene_origin": "existing", "captain_family": "prometheusFam", "family_bitscore": 566.2, "family_evalue": 5.9e-174},
    {"gene_id": "S_g00020", "contig": "S", "start": 3307, "end": 4637, "strand": 1, "gene_origin": "existing", "captain_family": None, "family_bitscore": None, "family_evalue": None},
]


def test_every_starfish_captain_is_listed_from_step_0_or_else_from_bgc_mining_and_none_is_the_captain():
    own = {**REPORT, "starfish": {"captains": 2}, "starfish_captains": CAPTAINS}
    assert captains_of(own, [{"gene_id": "other"}]) == (CAPTAINS, "step0")  # Gene Prediction ran starfish: its calls are the calls
    assert captains_of({**REPORT, "starfish": {"captains": 0}, "starfish_captains": []}, [{"gene_id": "other"}]) == ([], "step0")  # ran, called none: BGC Mining's are not mixed in
    mined = captains_of(REPORT, [{"gene_id": "S_g00010"}])  # a Gene Prediction report written before starfish ran there: BGC Mining's
    assert mined == ([{"gene_id": "S_g00010"}], "bgc_mining") and captains_of(REPORT, []) == ([], None)


def test_the_candidates_carry_the_captain_family_the_score_the_coverage_and_the_state_and_split_across_frames_is_gone():
    candidates = captain_candidates({**REPORT, "starfish": {"captains": 1}}, HITS, CAPTAINS[:1], COMPONENTS)
    (candidate,) = candidates
    assert (candidate["source"], candidate["captain_family"], candidate["captain_bitscore"], candidate["state"], candidate["component_id"]) == ("both", "prometheusFam", 566.2, "intact", "SC001")
    assert "split_across_frames" not in candidate and "not a captain" not in candidate["label"]
    only_pfam = captain_candidates(REPORT, HITS, [], COMPONENTS)[0]
    assert only_pfam["source"] == "family_domain" and only_pfam["captain_family"] is None and "not a captain call" in only_pfam["label"]


def test_the_captain_calls_name_the_component_each_is_and_a_captain_with_no_family_has_none():
    calls = captain_calls(CAPTAINS, COMPONENTS)
    assert [(c["gene_id"], c["captain_family"], c["state"], c["component_id"]) for c in calls] == [("S_g00010", "prometheusFam", "intact", "SC001"), ("S_g00020", None, "disrupted", "SC002")]
    assert captain_calls(CAPTAINS, [])[0]["state"] is None  # a report that records no component: "not recorded", never a state made up


def test_the_components_are_counted_by_family_and_state_in_one_cell():
    assert component_counts(COMPONENTS) == "tyr:intact=1,disrupted=1;fre:remnant=1;myb:truncated=1"
    assert component_counts([]) == "" and component_counts(None) == ""


def test_the_summary_row_lists_every_captain_with_its_details_and_the_components():
    block = {
        "captain_candidates": captain_candidates({**REPORT, "starfish": {}}, HITS, CAPTAINS, COMPONENTS), "starfish_captains": captain_calls(CAPTAINS, COMPONENTS), "components": COMPONENTS,
        "component_counts": component_counts(COMPONENTS), "genes": {"kept": 2, "rejected": 0, "unsupported": 0}, "bgcs": [],
    }
    row = summary_row("S", block)
    assert set(row) == set(SUMMARY_COLUMNS) and SUMMARY_COLUMNS[-3:] == ("starfish_captains", "starfish_captain_details", "components")
    assert row["starfish_captains"] == "S_g00010;S_g00020" and row["components"] == "tyr:intact=1,disrupted=1;fre:remnant=1;myb:truncated=1"
    assert "S_g00010(family=prometheusFam;score=566.2;evalue=5.9e-174;coverage=0.9;state=intact;318-2967+)" in row["starfish_captain_details"]
    assert "S_g00020(family=no_family_hit;" in row["starfish_captain_details"] and "state=disrupted" in row["starfish_captain_details"]


def test_the_components_table_has_one_row_a_component_in_step_0s_formats():
    rows = component_rows("S", {"components": COMPONENTS})
    assert COMPONENT_COLUMNS[0] == "sample" and [r["component_id"] for r in rows] == ["SC001", "SC002", "SC003", "SC004"]
    assert rows[0]["profiles"] == "starfish:prometheusFam:566.2:5.9e-174" and rows[2]["state_reasons"] == "a domain with no gene" and rows[2]["strand"] == "+"


def test_a_gene_that_is_a_component_says_its_family_and_state_and_a_degraded_one_its_note():
    said = gene_attributes({"components": COMPONENTS})
    assert said["S_g00010"] == {"starship_component": "tyr:SC001", "starship_component_state": "intact"}
    assert said["S_g00020"]["starship_component_note"].startswith("Starship component tyr (SC002) is disrupted: disrupted because")
    assert said["S_g00030"]["starship_component_note"].endswith("covers 30%") and "S_g00010" in said and None not in said  # a remnant has no gene: no entry
    assert gene_attributes(None) == {} and gene_attributes({"components": None}) == {}


def test_a_remnant_is_an_uncurated_domain_feature_with_its_state_never_a_gene():
    block = {"components": COMPONENTS, "captain_candidates": [], "starbase": None}
    (feature,) = [f for f in genbank_features(block, "S", 1000) if f.qualifiers.get("starship_component_state") == ["remnant"]]
    assert feature.type == "misc_feature" and "locus_tag" not in feature.qualifiers and (int(feature.location.start) + 1, int(feature.location.end)) == (300, 350)  # 1-based inclusive in the report, Biopython's 0-based start
    assert feature.qualifiers["standard_name"] == [FAMILY_LABELS["fre"]] and "remnant, uncurated: a domain with no gene" in feature.qualifiers["note"][0]
    (line,) = [ln for ln in gff3_lines(block, "S", 1000) if "starship_component_state=remnant" in ln]
    fields = line.split("\t")
    assert fields[2] == "protein_hmm_match" and fields[3:5] == ["300", "350"] and "status=uncurated" in fields[8] and "locus_tag" not in fields[8]


def test_the_components_a_step_0_report_holds_are_carried_and_none_means_not_recorded(tmp_path):
    import json

    from funsuite_bgc_np.results_layout import ResultsLayout
    from funsuite_bgc_np.step_reports import GENE_PREDICTION_REPORT

    sample = tmp_path / "S"
    path = ResultsLayout(sample).write_path(GENE_PREDICTION_REPORT)
    path.parent.mkdir(parents=True, exist_ok=True)
    assert component_records(sample) is None  # no Gene Prediction report
    path.write_text(json.dumps(REPORT), encoding="utf-8")
    assert component_records(sample) is None  # a report written before T628 records none
    path.write_text(json.dumps({**REPORT, "starship_components": []}), encoding="utf-8")
    assert component_records(sample) == []
    path.write_text(json.dumps({**REPORT, "starship_components": COMPONENTS}), encoding="utf-8")
    assert component_records(sample) == COMPONENTS
