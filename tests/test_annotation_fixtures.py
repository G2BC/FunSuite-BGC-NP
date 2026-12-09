"""The BGC Annotate gold set and tiny protein set (``tests/fixtures/annotation/``).

The fixtures were written by ``tests/fixtures/annotation/make_gold_set.py`` from pinned MIBiG 4.0 and UniProtKB files and
from two GenBank protein records a paper deposited (its README records them). These tests read only the committed files and the builder's pure rules: no network.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

from funsuite_bgc_np.annotation_contract import SEQUENCE_KEY_PATTERN, normalize_translation, sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate.annotator import ProteinInput, proteins_fasta

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "annotation"
GOLD_DIR = FIXTURE_DIR / "gold"
README = FIXTURE_DIR / "README.md"

#: The classes the tiny set covers, one protein each.
CARD_TINY_CLASSES = {
    "p450",
    "zn2cys6_tf",
    "c2h2_tf",
    "mfs_transporter",
    "abc_g_transporter",
    "gst",
    "s8_peptidase",
    "s9_peptidase",
    "duf3328",
    "pyr4_family_cyclase",
    "nr_pks",
    "hr_pks",
    "nrps",
    "ab_hydrolase",
    "sdr",
    "o_methyltransferase",
    "fad_monooxygenase",
    "multicopper_oxidase",
    "plp_enzyme",
    "cyp51",
    "actin",
}
AMINO_ACIDS = re.compile(r"^[ACDEFGHIKLMNPQRSTVWYBXZUO]+$")
#: The columns that only a MIBiG label fills.
MIBIG_COLUMNS = ("mibig_accession", "compound", "mibig_entry_version", "mibig_gene_id", "mibig_functions",
                 "mibig_function_details", "mibig_evidence")
#: The columns that only a Swiss-Prot label fills (a literature label fills the last two: no curator tagged its sentence with a code).
EVIDENCE_COLUMNS = ("evidence_code", "evidence_references", "evidence_sentence")


def _builder():
    path = FIXTURE_DIR / "make_gold_set.py"
    spec = importlib.util.spec_from_file_location("annotation_make_gold_set", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(module)
    return module


builder = _builder()


def _tsv(name: str) -> tuple[list[str], list[dict[str, str]]]:
    with (GOLD_DIR / name).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def _tiny() -> list[tuple[str, str]]:
    records, header = [], None
    for line in (FIXTURE_DIR / "tiny.faa").read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            header = line[1:]
        else:
            assert header is not None
            records.append((header, line))
            header = None
    return records


def test_tiny_faa_is_small_and_named_by_sequence_key_like_the_runner_writes_it() -> None:
    records = _tiny()
    assert 0 < len(records) <= 30
    assert (FIXTURE_DIR / "tiny.faa").stat().st_size <= 200 * 1024
    for key, sequence in records:
        assert AMINO_ACIDS.match(sequence), key
        assert sequence == normalize_translation(sequence)
        assert key == sequence_key(sequence)
    assert len({key for key, _ in records}) == len(records)
    proteins = [ProteinInput(seq_key=key, translation=sequence, locus_tags=()) for key, sequence in records]
    assert (FIXTURE_DIR / "tiny.faa").read_text(encoding="utf-8") == proteins_fasta(proteins)


def test_every_tiny_key_is_a_gold_row_and_every_card_class_has_one_protein() -> None:
    _, rows = _tsv("gold_expected.tsv")
    tiny_keys = {key for key, _ in _tiny()}
    classed = {row["seq_key"]: row["tiny_class"] for row in rows if row["tiny_class"]}
    assert set(classed) == tiny_keys
    assert Counter(classed.values()) == Counter(CARD_TINY_CLASSES)
    assert {pick.tiny_class for pick in builder.TINY} == CARD_TINY_CLASSES


def test_gold_table_columns_and_values() -> None:
    columns, rows = _tsv("gold_expected.tsv")
    assert tuple(columns) == builder.GOLD_COLUMNS
    assert columns[:7] == ["mibig_accession", "compound", "gene", "protein_accession", "seq_key", "expected_role",
                           "curation_status"]
    roles = set(vocabulary().roles)
    corrections = builder.read_label_corrections()
    corrected = set()
    seen = set()
    for row in rows:
        assert SEQUENCE_KEY_PATTERN.match(row["seq_key"]), row
        assert row["curation_status"] in ("auto", builder.CURATION_READ, builder.CURATION_DOUBTFUL)
        assert row["control"] in builder.CONTROLS
        if row["control"] == "positive" and row["label_source"] == "uniprot":
            assert row["expected_role"] in builder.LABEL_ROLES and row["expected_role"] in roles
            assert row["selection"] == f"uniprot_label:{row['expected_role']}"
            assert not any(row[column] for column in MIBIG_COLUMNS), row
            assert row["uniprot_accession"] == row["protein_accession"] and int(row["uniprot_entry_version"]) > 0
            assert row["role_rule"].startswith("uniprot:") and row["organism"] and row["product"]
            assert all(row[column] for column in EVIDENCE_COLUMNS), row
            identity = (row["uniprot_accession"],)
        elif row["control"] == "positive" and row["label_source"] == "literature":
            assert row["expected_role"] in builder.LABEL_ROLES and row["expected_role"] in roles
            assert row["selection"] == f"literature_label:{row['expected_role']}"
            assert not any(row[column] for column in MIBIG_COLUMNS), row
            assert not row["uniprot_accession"] and not row["uniprot_entry_version"] and not row["evidence_code"], row
            assert row["role_rule"].startswith("literature:") and row["organism"] and row["product"] and int(row["length"]) > 0
            assert row["evidence_references"] and row["evidence_sentence"]
            identity = (row["protein_accession"],)
        elif row["control"] == "positive":
            assert row["label_source"] == "mibig" and not any(row[column] for column in EVIDENCE_COLUMNS), row
            assert re.fullmatch(r"BGC\d{7}", row["mibig_accession"]), row
            assert row["expected_role"] in roles
            assert row["protein_accession"] and row["mibig_gene_id"] and row["mibig_functions"]
            assert not row["uniprot_accession"]
            pairs = [
                (category, row["mibig_function_details"] if category == "Other" else "")
                for category in row["mibig_functions"].split(";")
            ]
            role, rule, why_none = builder.role_for_functions(pairs)
            identity = (row["mibig_accession"], row["mibig_gene_id"])
            if identity in corrections:  # the one way a MIBiG label is not the role its category maps to
                assert why_none == "" and role != corrections[identity].role, row
                role, rule = builder.corrected_label(corrections[identity], row["gene"], row["mibig_functions"].split(";"), rule)
                corrected.add(identity)
            assert (role, why_none) == (row["expected_role"], ""), row
            assert row["role_rule"] == rule
        else:
            assert row["expected_role"] == "", row
            assert row["role_rule"] == (builder.NEGATIVE_CONTROL_RULE if row["control"] == "negative" else ""), row
            assert row["label_source"] == "" and not any(row[column] for column in EVIDENCE_COLUMNS), row
            assert not row["mibig_accession"]
            assert row["uniprot_accession"] == row["protein_accession"]
            assert int(row["uniprot_entry_version"]) > 0
            identity = (row["uniprot_accession"],)
        assert identity not in seen
        seen.add(identity)
        assert int(row["length"]) > 0
    assert corrected == set(corrections)  # every correction names a labelled gene of the table


def test_uniprot_pins_in_the_builder_match_the_table() -> None:
    _, rows = _tsv("gold_expected.tsv")
    by_accession = {
        row["uniprot_accession"]: row for row in rows if row["uniprot_accession"] and row["control"] != "positive"
    }
    picks = [*builder.NEGATIVE_CONTROLS, *builder.CLASS_EXEMPLARS]
    assert set(by_accession) == {pick.accession for pick in picks}
    for pick in picks:
        row = by_accession[pick.accession]
        assert row["seq_key"] == pick.seq_key
        assert int(row["uniprot_entry_version"]) == pick.entry_version
        assert row["control"] == ("negative" if pick in builder.NEGATIVE_CONTROLS else "class_exemplar")
        assert pick.queries and pick.take in ("lowest", "all") and pick.evidence


@pytest.mark.parametrize(
    ("functions", "expected"),
    [
        ([("Scaffold biosynthesis", "")], "scaffold_biosynthesis"),
        ([("Tailoring", ""), ("Tailoring", "hydroxylation")], "tailoring"),
        ([("Maturation", "")], "activation_processing"),  # FunSuite's mapping (approved)
        ([("Precursor", "")], "scaffold_biosynthesis"),  # FunSuite's mapping (approved)
        ([("Other", "O-methyltransferase acting on the scaffold")], "other_enzymatic"),
        ([("Other", "release of the product")], None),
        ([("Other", "")], None),
        ([("Tailoring", ""), ("Transport", "")], None),
        ([("Not a MIBiG category", "")], None),
        ([], None),
    ],
)
def test_role_rule_follows_spec_4_3(functions, expected) -> None:
    role, rule, why_none = builder.role_for_functions(functions)
    assert role == expected
    assert bool(why_none) == (expected is None)
    assert bool(rule) == (expected is not None)


def test_category_map_is_the_vocabulary_and_covers_the_pinned_schema() -> None:
    mapping = builder.category_role_map()
    assert sorted(mapping) == sorted(vocabulary().mibig_names)
    for role, categories in vocabulary().roles.items():
        for category in categories:
            assert mapping[category] == role


def test_leakage_lists_every_gold_protein() -> None:
    columns, leakage = _tsv("leakage.tsv")
    _, rows = _tsv("gold_expected.tsv")
    assert tuple(columns) == builder.LEAKAGE_COLUMNS
    assert {(r["seq_key"], r["protein_accession"]) for r in leakage} == {
        (r["seq_key"], r["protein_accession"]) for r in rows
    }
    assert len(leakage) == len({(r["seq_key"], r["protein_accession"]) for r in leakage})
    for row in leakage:
        assert row["source"] in ("uniprot", "genbank", f"mibig-{builder.MIBIG_RELEASE}")
        assert bool(row["mibig_accession"]) == (row["source"] not in ("uniprot", "genbank"))
        assert bool(row["uniprot_accession"]) == (row["source"] == "uniprot")


def test_summary_is_the_count_of_the_tables() -> None:
    _, rows = _tsv("gold_expected.tsv")
    _, review = _tsv("review.tsv")
    _, selection = _tsv("selection.tsv")
    summary = json.loads((GOLD_DIR / "summary.json").read_text(encoding="utf-8"))
    card_choice = {
        compound.label: next(
            (r["mibig_accession"] for r in selection if r["card_compound"] == compound.label and r["chosen"] == "yes"),
            None,
        )
        for compound in builder.CARD_COMPOUNDS
    }
    assert summary == builder.summarize(rows, card_choice, review, len(_tiny()))
    assert sum(summary["positives_by_role"].values()) == summary["by_control"]["positive"]


def test_selection_records_every_card_compound_and_the_extension() -> None:
    columns, selection = _tsv("selection.tsv")
    assert tuple(columns) == builder.SELECTION_COLUMNS
    _, rows = _tsv("gold_expected.tsv")
    for compound in builder.CARD_COMPOUNDS:
        candidates = [r for r in selection if r["tier"] == "card" and r["card_compound"] == compound.label]
        assert candidates, compound.label
        chosen = [r for r in candidates if r["chosen"] == "yes"]
        assert len(chosen) <= 1
        for row in chosen:
            assert row["status"] == "active" and row["fungal"] == "yes"
    extension = [r for r in selection if r["tier"] == "extension"]
    assert all(r["chosen"] == "yes" and int(r["labelled_genes"]) > 0 for r in extension)
    entries = {r["mibig_accession"] for r in selection if r["chosen"] == "yes"}
    assert {r["mibig_accession"] for r in rows if r["label_source"] == "mibig"} <= entries


def test_review_rows_point_at_gold_rows_or_left_out_genes() -> None:
    columns, review = _tsv("review.tsv")
    assert tuple(columns) == builder.REVIEW_COLUMNS
    _, rows = _tsv("gold_expected.tsv")
    gold = {(r["mibig_accession"], r["gene"]) for r in rows}
    for row in review:
        assert row["kind"] in ("left_out_gene", "conflict", "review_note", "no_evidence_recorded", "label_corrected",
                               "label_read", "label_doubtful")
        if row["kind"] in ("review_note", "no_evidence_recorded", "label_corrected"):
            assert (row["mibig_accession"], row["gene"]) in gold
        if row["kind"] == "left_out_gene":
            assert (row["mibig_accession"], row["gene"]) not in gold


def test_review_hint_is_an_aid_only() -> None:
    assert "suggests scaffold_biosynthesis" in builder.review_hint("non-reducing polyketide synthase",
                                                                   "precursor_biosynthesis")
    assert builder.review_hint("MFS transporter", "transport") == ""
    assert "does not say so" in builder.review_hint("acyl-AMP ligase", "transport")
    assert builder.review_hint("terpene cyclase", "scaffold_biosynthesis") == ""


def test_negative_controls_have_no_role_and_a_biosynthetic_role_given_to_one_is_a_false_positive() -> None:
    _, rows = _tsv("gold_expected.tsv")
    negatives = [row for row in rows if row["control"] == "negative"]
    assert len(negatives) == 8
    for row in negatives:
        assert row["expected_role"] == "" and row["role_rule"] == builder.NEGATIVE_CONTROL_RULE, row
    # The roles that count are the ones that map a MIBiG category other than Other: read from the vocabulary.
    assert builder.biosynthetic_roles() == {
        "scaffold_biosynthesis",
        "tailoring",
        "precursor_biosynthesis",
        "activation_processing",
        "transport",
        "regulation",
        "resistance_immunity",
    }
    assert builder.biosynthetic_roles() <= set(vocabulary().roles)
    assert "housekeeping_likely" not in builder.biosynthetic_roles()  # not expected for a control, not a false positive either
    assert "other_enzymatic" not in builder.biosynthetic_roles()
    assert all(row["role_rule"] == "" for row in rows if row["control"] == "class_exemplar")


def test_the_extension_tier_is_kept_beside_the_card_compounds() -> None:
    _, rows = _tsv("gold_expected.tsv")
    tiers = Counter(row["selection"].split(":")[0] for row in rows if row["label_source"] == "mibig")
    assert tiers == {"extension": 146, "card": 5}
    summary = json.loads((GOLD_DIR / "summary.json").read_text(encoding="utf-8"))
    assert summary["positives_by_tier"]["extension"] == 146 and summary["positive_entries"] == 32


def test_review_notes_and_labels_without_evidence_are_accepted_as_they_stand() -> None:
    _, review = _tsv("review.tsv")
    _, rows = _tsv("gold_expected.tsv")
    accepted = [row for row in review if row["kind"] in ("review_note", "no_evidence_recorded")]
    assert Counter(row["kind"] for row in accepted) == {"review_note": 5, "no_evidence_recorded": 25}
    assert all(row["disposition"] == builder.DISPOSITION_LABEL_KEPT for row in accepted)
    corrected = [row for row in review if row["kind"] == "label_corrected"]
    assert all(row["disposition"] == builder.DISPOSITION_LABEL_CORRECTED for row in corrected)
    was_read = [row for row in review if row["kind"] in ("label_read", "label_doubtful")]
    assert all(row["disposition"] in (builder.DISPOSITION_LABEL_READ, builder.DISPOSITION_LABEL_DOUBTFUL) for row in was_read)
    assert all(row["disposition"] == "" for row in review
               if row not in accepted and row not in corrected and row not in was_read)
    # Accepted as they are: the labelled genes are all still in the table, and each was read (`read`, or `doubtful` where the source does not support it).
    gold = {(row["mibig_accession"], row["gene"]): row for row in rows}
    for row in accepted:
        assert gold[(row["mibig_accession"], row["gene"])]["curation_status"] in (builder.CURATION_READ, builder.CURATION_DOUBTFUL)


def test_the_two_trans_enoyl_reductases_are_labelled_scaffold_genes_with_the_reason() -> None:
    """The reading of the labels corrected the two trans-acting enoyl reductases MIBiG files under Precursor
    biosynthesis: such an enzyme reduces the growing chain on its megasynthase and makes no building block, and MIBiG
    files the same enzyme of the aspyridone cluster under Scaffold biosynthesis."""
    corrections = builder.read_label_corrections()
    trans_er = {key: c for key, c in corrections.items() if c.basis == "correction:trans-enoyl-reductase-of-the-megasynthase"}
    assert sorted((c.accession, c.gene) for c in trans_er.values()) == [("BGC0002066", "KKP04596.1"), ("BGC0002067", "EPS34237.1")]
    _, rows = _tsv("gold_expected.tsv")
    gold = {(row["mibig_accession"], row["mibig_gene_id"]): row for row in rows if row["label_source"] == "mibig"}
    for key in trans_er:
        row = gold[key]
        assert (row["expected_role"], row["mibig_functions"]) == ("scaffold_biosynthesis", "Precursor biosynthesis")
        assert row["role_rule"] == "mibig:Precursor biosynthesis;correction:trans-enoyl-reductase-of-the-megasynthase"
        assert re.search(r"enoyl.?reductase", row["product"], re.IGNORECASE), row["product"]
    # The enzyme of the aspyridone cluster the correction reads: MIBiG files it under Scaffold biosynthesis itself, so it needs no correction.
    aspyridone = [row for row in rows if row["mibig_accession"] == "BGC0000959" and row["gene"] == "apdC"]
    assert [(row["expected_role"], row["mibig_functions"]) for row in aspyridone] == [("scaffold_biosynthesis", "Scaffold biosynthesis")]


def test_every_label_the_reading_names_carries_its_verdict_and_nothing_else_moved() -> None:
    """``label_reading.tsv`` holds one row a label that was read against its own pinned source. A label it names carries
    that verdict in ``curation_status`` and a review row with what was read; a label it does not name stays ``auto``."""
    readings = builder.read_label_reading()
    _, rows = _tsv("gold_expected.tsv")
    _, review = _tsv("review.tsv")
    assert len(readings) == 130
    assert Counter(reading.verdict for reading in readings) == {builder.CURATION_READ: 125, builder.CURATION_DOUBTFUL: 5}
    assert Counter(reading.source for reading in readings) == {"mibig": 78, "uniprot": 42, "control": 8, "literature": 2}
    assert Counter(row["curation_status"] for row in rows) == {builder.CURATION_READ: 125, builder.CURATION_DOUBTFUL: 5, "auto": 120}
    # Every reading names exactly one label of the table, on the label it was read against.
    read_rows = builder.apply_reading(rows, readings)
    assert len(read_rows) == len(readings)
    by_kind = Counter(row["kind"] for row in review)
    assert by_kind["label_read"] == 125 and by_kind["label_doubtful"] == 5
    dispositions = {row["disposition"] for row in review if row["kind"] in ("label_read", "label_doubtful")}
    assert dispositions == {builder.DISPOSITION_LABEL_READ, builder.DISPOSITION_LABEL_DOUBTFUL}
    # The five labels the reading does not support keep the role their source gives them: a reading changes no label.
    doubtful = {reading.gene for reading in readings if reading.verdict == builder.CURATION_DOUBTFUL}
    assert doubtful == {"GLligase", "EED49868.1", "EED57517.1", "tlnJ", "bfR2"}
    gold = {row["gene"]: row for row in rows}
    assert {gold[gene]["expected_role"] for gene in doubtful} == {"transport", "regulation"}
    assert all(gold[gene]["role_rule"].startswith("mibig:") and ";" not in gold[gene]["role_rule"] for gene in doubtful)


def test_the_reading_table_says_who_read_it_and_who_signed_it() -> None:
    """The reading was made by an AI assistant from the pinned sources and signed by a maintainer: the table says both, so
    neither statement can quietly disappear, and the signature covers the 130 rows it was given on (their sha256 is the
    one the header records)."""
    lines = (FIXTURE_DIR / "label_reading.tsv").read_text(encoding="utf-8").splitlines()
    text = " ".join(line for line in lines if line.startswith("#"))
    assert "made by an AI assistant from the pinned sources" in text and "a maintainer signed the reading as it stands" in text
    header = builder.read_reading_header()
    assert header["read_by"] == "assistant" and header["read_on"] == "2026-12-08"
    assert header["signed_by"] == "Alexandre Rafael Lenz" and header["signed_on"] == "2026-12-09"
    assert header["signed_rows_sha256"] == builder.reading_rows_sha256() and len(builder.read_label_reading()) == 130


def test_a_signature_of_the_reading_needs_a_name_its_date_and_the_rows_it_was_given_on(tmp_path: Path) -> None:
    """A signature names a person, never an e-mail address, on a date no earlier than the reading, and it covers the rows
    it was given on: a signature without its date, and a row changed after it, stop the build until the table is signed
    again."""
    text = (FIXTURE_DIR / "label_reading.tsv").read_text(encoding="utf-8")
    broken = {
        "together or not at all": text.replace("# signed_on: 2026-12-09", "# signed_on:"),
        "no earlier than read_on": text.replace("# signed_on: 2026-12-09", "# signed_on: 2026-12-01"),
        "holds a name": text.replace("# signed_by: Alexandre Rafael Lenz", "# signed_by: someone@example.org"),
        "sign the table again": text.replace("Actin, a cytoskeletal protein in no cluster", "Actin, a cytoskeletal protein of no cluster"),
    }
    for message, changed in broken.items():
        assert changed != text, message
        path = tmp_path / "label_reading.tsv"
        path.write_text(changed, encoding="utf-8")
        with pytest.raises(SystemExit, match=message):
            builder.read_label_reading(path)


def test_the_five_megasynthases_mibig_files_as_precursor_genes_are_labelled_scaffold_with_the_reason() -> None:
    """A label differs from the role its MIBiG category maps to only through ``label_corrections.tsv``: the category MIBiG
    records stays in the row, the rule names the correction and the review table holds the reason."""
    corrections = builder.read_label_corrections()
    megasynthases = {key: c for key, c in corrections.items() if c.basis == "correction:megasynthase-builds-the-scaffold"}
    assert sorted((c.accession, c.gene) for c in megasynthases.values()) == [
        ("BGC0001118", "encA"), ("BGC0001865", "elcA"), ("BGC0001866", "vdtA"),
        ("BGC0002066", "KKP04599.1"), ("BGC0002067", "EPS34234.1"),
    ]
    _, rows = _tsv("gold_expected.tsv")
    _, review = _tsv("review.tsv")
    gold = {(row["mibig_accession"], row["mibig_gene_id"]): row for row in rows if row["label_source"] == "mibig"}
    notes = {(row["mibig_accession"], row["gene"]): row for row in review if row["kind"] == "label_corrected"}
    assert len(notes) == len(corrections) == 7 and len(megasynthases) == 5
    for key, correction in megasynthases.items():
        row = gold[key]
        assert (row["expected_role"], row["mibig_functions"]) == ("scaffold_biosynthesis", "Precursor biosynthesis")
        assert row["role_rule"] == "mibig:Precursor biosynthesis;correction:megasynthase-builds-the-scaffold"
        assert row["curation_status"] == builder.CURATION_READ  # each of the five was read with the correction
        assert re.search(r"polyketide synthase", row["product"], re.IGNORECASE), row["product"]
        note = notes[(correction.accession, correction.gene)]
        assert note["protein_accession"] == row["protein_accession"] and note["seq_key"] == row["seq_key"]
        assert note["detail"] == (
            "MIBiG's category Precursor biosynthesis gives precursor_biosynthesis; the label is scaffold_biosynthesis "
            f"({correction.basis}): {correction.reason}"
        )
        # The product-name note said the same thing as a doubt; the correction answers it.
        assert not [r for r in review if r["kind"] == "review_note" and r["seq_key"] == row["seq_key"]]
    summary = json.loads((GOLD_DIR / "summary.json").read_text(encoding="utf-8"))
    # 44 scaffold labels before the reading, and the two trans-acting enoyl reductases it corrected as well.
    assert summary["positives_by_role"]["scaffold_biosynthesis"] == 46
    assert summary["positives_by_role"]["precursor_biosynthesis"] == 6
    assert summary["review"]["label_corrected"] == 7


def test_the_reference_corrections_of_the_policies_are_the_gold_corrections() -> None:
    """The same five genes are references of the MIBiG database: P1's ``role_corrections`` read them as the gold table
    labels them, so a real run and the benchmark's expected answer cannot drift apart."""
    from funsuite_bgc_np.bgc_annotate import reconcile

    policy = reconcile.load_resources().policy("P1")["reference_roles"]["MIBiG"]["role_corrections"]
    from_policy = sorted(
        (row["entry"], row["protein"], row["gene"], tuple(sorted(row["recorded"])), row["role"]) for row in policy
    )
    from_fixture = sorted(
        (c.accession, c.gene_id, c.gene, c.functions, c.role) for c in builder.read_label_corrections().values()
    )
    assert from_policy == from_fixture


def test_a_correction_stops_when_mibig_records_something_else() -> None:
    correction = builder.read_label_corrections()[("BGC0001866", "XP_028481820.1")]
    rule = "mibig:Precursor biosynthesis"
    assert builder.corrected_label(correction, "vdtA", ["Precursor biosynthesis"], rule) == (
        "scaffold_biosynthesis", "mibig:Precursor biosynthesis;correction:megasynthase-builds-the-scaffold")
    with pytest.raises(SystemExit, match="written against Precursor biosynthesis"):
        builder.corrected_label(correction, "vdtA", ["Scaffold biosynthesis"], "mibig:Scaffold biosynthesis")
    with pytest.raises(SystemExit, match="written against"):
        builder.corrected_label(correction, "vdtA", ["Precursor biosynthesis", "Tailoring"], rule)
    with pytest.raises(SystemExit, match="names the gene 'vdtB'"):
        builder.corrected_label(correction, "vdtB", ["Precursor biosynthesis"], rule)


def test_a_malformed_label_correction_is_refused(tmp_path) -> None:
    good = ["BGC0001866", "XP_028481820.1", "vdtA", "Precursor biosynthesis", "scaffold_biosynthesis",
            "correction:megasynthase-builds-the-scaffold", "It assembles the chain."]
    header = "\t".join(builder.CORRECTION_COLUMNS)

    def read(*rows: list[str], head: str = header):
        path = tmp_path / "corrections.tsv"
        path.write_text("\n".join([head, *("\t".join(row) for row in rows)]) + "\n", encoding="utf-8")
        return builder.read_label_corrections(path)

    assert [(c.gene, c.role) for c in read(good).values()] == [("vdtA", "scaffold_biosynthesis")]
    for bad, why in (
        (["BGC18", *good[1:]], "malformed MIBiG accession"),
        ([*good[:3], "Not a category", *good[4:]], "no MIBiG category"),
        ([*good[:4], "not_a_role", *good[5:]], "no role of the vocabulary"),
        ([*good[:4], "precursor_biosynthesis", *good[5:]], "changes nothing"),
        ([*good[:5], "because", good[6]], "needs a basis"),
        ([*good[:6], " "], "needs a basis"),
        (good[:6], "fields"),
    ):
        with pytest.raises(SystemExit, match=why):
            read(bad)
    with pytest.raises(SystemExit, match="corrected twice"):
        read(good, good)
    with pytest.raises(SystemExit, match="columns"):
        read(good, head="mibig_accession\tgene")


def test_a_correction_that_names_no_labelled_gene_stops_the_build() -> None:
    """``label_genes`` on a one-gene entry made here: the correction replaces the role, and one that matches nothing is
    refused instead of being ignored."""
    translation = "MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQVKVKALPDAQFEVV"
    entries = {"BGC9000001": {"genes": {"annotations": [
        {"id": "AAA00001.1", "name": "pksA", "product": "polyketide synthase",
         "functions": [{"function": {"name": "Precursor biosynthesis"}, "evidence": [{"method": "Knock-out"}]}]},
    ]}}}
    summaries = {"BGC9000001": {"compounds": ["examplin"], "version": "1", "organism": "Example fungus"}}
    proteins = {"BGC9000001": [builder.MibigProtein("BGC9000001", "1", "AAA00001.1", "polyketide synthase", "AAA00001.1", translation)]}
    chosen = {"BGC9000001": (builder.TIER_EXTENSION, "")}
    correction = builder.LabelCorrection("BGC9000001", "AAA00001.1", "pksA", ("Precursor biosynthesis",),
                                         "scaffold_biosynthesis", "correction:megasynthase-builds-the-scaffold", "why")

    plain, plain_review = builder.label_genes(chosen, entries, summaries, proteins)
    assert [row["expected_role"] for row in plain] == ["precursor_biosynthesis"]
    assert [row["kind"] for row in plain_review] == ["review_note"]

    rows, review = builder.label_genes(chosen, entries, summaries, proteins, {("BGC9000001", "AAA00001.1"): correction})
    assert [(row["expected_role"], row["role_rule"], row["mibig_functions"]) for row in rows] == [
        ("scaffold_biosynthesis", "mibig:Precursor biosynthesis;correction:megasynthase-builds-the-scaffold",
         "Precursor biosynthesis")]
    assert [(row["kind"], row["disposition"]) for row in review] == [("label_corrected", "label_corrected")]

    with pytest.raises(SystemExit, match="names no labelled gene of the chosen entries: BGC9000001 ZZZ99999.1"):
        builder.label_genes(chosen, entries, summaries, proteins, {("BGC9000001", "ZZZ99999.1"): correction})


def _labels() -> list[dict[str, str]]:
    _, rows = _tsv("gold_expected.tsv")
    return [row for row in rows if row["label_source"] == "uniprot"]


def test_the_policies_read_every_label_whose_basis_is_a_curated_reference_role() -> None:
    """P1's ``curated_roles`` and the label pins are one reading of the same entries: every pin whose basis the policies read is a
    curated row with the same accession, entry version, sentence and role. The policies may name a reference the benchmark has no
    label for (the gliotoxin S-methyltransferase tmtA), never a label the policies read with another sentence or version."""
    from funsuite_bgc_np.bgc_annotate import reconcile as rc  # noqa: PLC0415 (the fixture tests read the shipped policies only here)

    rule = rc.load_resources().policy("P1")["reference_roles"]["Swiss-Prot Fungi"]
    curated = {row["accession"]: row for row in rule["curated_roles"]}
    assert rule["from_accession"] == "accession" and rule["bases"] == {
        "uniprot:self-protection": "resistance_immunity",
        "uniprot:heterokaryon-incompatibility": "nonself_recognition",
    }
    pinned = [pin for pin in builder.read_uniprot_labels() if pin.basis in rule["bases"]]
    assert {pin.accession for pin in pinned} == {"E9RAH5", "O94197", "B2ACC7", "Q03689", "B2AXJ5", "P0DW09", "Q7SBA0", "P0DW10"}
    for pin in pinned:
        row = curated[pin.accession]
        assert (row["entry_version"], row["sentence"], rule["bases"][row["basis"]]) == (pin.entry_version, pin.sentence, pin.role), pin.accession
    assert set(curated) - {pin.accession for pin in pinned} == {"Q4X158"}
    # every label the policies read is in the leakage list, so a measurement never scores a gene against its own reference
    _, leakage = _tsv("leakage.tsv")
    assert {pin.accession for pin in pinned} <= {row["uniprot_accession"] for row in leakage}


def test_swiss_prot_labels_follow_their_pins_and_cover_the_roles_mibig_does_not() -> None:
    labels = _labels()
    pins = builder.read_uniprot_labels()
    assert [(row["expected_role"], row["uniprot_accession"], int(row["uniprot_entry_version"]), row["seq_key"],
             row["role_rule"], row["evidence_sentence"]) for row in labels] == [
        (pin.role, pin.accession, pin.entry_version, pin.seq_key, pin.basis, pin.sentence)
        for pin in sorted(pins, key=lambda pin: (pin.role, pin.accession))
    ]
    by_role = Counter(row["expected_role"] for row in labels)
    assert by_role == {
        "signaling": 10,
        "nonself_recognition": 6,
        "meiotic_drive": 4,
        "virulence": 10,
        "stress_resistance": 9,  # with cmtA, the copper metallothionein of Aspergillus fumigatus: the one label of the role from a filamentous ascomycete that is no plant-toxin enzyme
        "dna_chromatin": 10,
        "other_cellular": 10,
        "other_enzymatic": 10,
        "resistance_immunity": 12,
    }
    assert set(by_role) == set(builder.LABEL_ROLES)
    _, rows = _tsv("gold_expected.tsv")
    mibig_roles = {row["expected_role"] for row in rows if row["label_source"] == "mibig"}
    assert not mibig_roles & set(builder.LABEL_ROLES)  # the two sources label different roles
    assert set(builder.LABEL_QUERIES) == set(builder.LABEL_ROLES)
    assert len({row["uniprot_accession"] for row in labels}) == len({row["seq_key"] for row in labels}) == len(labels)
    # A label is never a control, an exemplar or a MIBiG gene: no other row has its sequence.
    keys = Counter(row["seq_key"] for row in rows)
    assert all(keys[row["seq_key"]] == 1 for row in labels)


def test_swiss_prot_labels_rest_on_an_experimental_statement_that_cites_its_own_reference() -> None:
    reference = re.compile(r"(?:PubMed:\d+|Ref\.\d+)")
    for row in _labels():
        codes = row["evidence_code"].split(";")
        references = row["evidence_references"].split(";")
        assert builder.EXPERIMENTAL_ECO in codes, row
        assert all(reference.fullmatch(ref) for ref in references), row
        assert "by similarity" not in row["evidence_sentence"].lower() and "\t" not in row["evidence_sentence"]
        if codes != [builder.EXPERIMENTAL_ECO]:
            # The statement also carries another code: the sentence must cite the experiment itself.
            assert set(references) <= set(reference.findall(row["evidence_sentence"])), row


def test_swiss_prot_labels_are_in_the_leakage_list_so_benchmark_mode_can_leave_them_out() -> None:
    _, leakage = _tsv("leakage.tsv")
    by_key = {row["seq_key"]: row for row in leakage}
    for row in _labels():
        entry = by_key[row["seq_key"]]
        assert (entry["protein_accession"], entry["uniprot_accession"], entry["control"], entry["source"]) == (
            row["uniprot_accession"], row["uniprot_accession"], "positive", "uniprot")
        assert entry["mibig_accession"] == ""
    assert len(leakage) == 250


def _literature_labels() -> list[dict]:
    _, rows = _tsv("gold_expected.tsv")
    return [row for row in rows if row["label_source"] == "literature"]


def test_literature_labels_follow_their_pins_and_name_the_paper_and_the_deposited_record() -> None:
    """A protein Swiss-Prot does not hold is labelled from the paper that shows its function: pinned by the GenBank protein accession
    its authors deposited and by its sequence key, with the PubMed id, the DOI, the nucleotide record and the paper's own sentence.
    The two spore-killer homologues of *Fusarium poae* are the first drivers of the role outside *Podospora*."""
    labels = _literature_labels()
    pins = sorted(builder.read_literature_labels(), key=lambda pin: (pin.role, pin.accession))
    assert [(row["expected_role"], row["protein_accession"], row["seq_key"], row["role_rule"], row["gene"], row["organism"], row["evidence_sentence"])
            for row in labels] == [(pin.role, pin.accession, pin.seq_key, pin.basis, pin.gene, pin.organism, pin.sentence) for pin in pins]
    assert [(pin.gene, pin.accession, pin.nucleotide) for pin in pins] == [("FuSpok2", "XKR89369.1", "PQ540984.1"), ("FuSpok1", "XKR89370.1", "PQ540985.1")]
    assert {pin.role for pin in pins} == {"meiotic_drive"} and {pin.basis for pin in pins} == {"literature:toxin-antidote-in-yeast"}
    assert [int(row["length"]) for row in labels] == [851, 823]
    for row, pin in zip(labels, pins, strict=True):
        assert row["evidence_references"] == f"PubMed:{pin.pmid};doi:{pin.doi};GenBank:{pin.nucleotide}"
        assert "\t" not in row["evidence_sentence"] and row["curation_status"] == builder.CURATION_READ
    # no other row is the same protein, and both are in the leakage list (so benchmark mode leaves their sequences and near neighbours out)
    _, rows = _tsv("gold_expected.tsv")
    keys = Counter(row["seq_key"] for row in rows)
    assert all(keys[row["seq_key"]] == 1 for row in labels)
    _, leakage = _tsv("leakage.tsv")
    by_key = {row["seq_key"]: row for row in leakage}
    for row in labels:
        entry = by_key[row["seq_key"]]
        assert (entry["protein_accession"], entry["uniprot_accession"], entry["mibig_accession"], entry["control"], entry["source"]) == (
            row["protein_accession"], "", "", "positive", "genbank")
    summary = json.loads((GOLD_DIR / "summary.json").read_text(encoding="utf-8"))
    assert summary["positives_by_source"] == {"literature": 2, "mibig": 151, "uniprot": 81}
    assert set(summary["literature_proteins"]) == {"XKR89369.1", "XKR89370.1"}
    assert summary["positives_by_role"]["meiotic_drive"] == 6 and summary["rows"] == 250


def test_a_malformed_literature_pin_is_refused(tmp_path) -> None:
    good = ["meiotic_drive", "ABC12345.1", "a" * 64, "literature:toxin-antidote-in-yeast", "geneA", "Fusarium sp.", "PQ000001.1", "1", "10.1/x", "A sentence."]
    header = "\t".join(builder.LITERATURE_COLUMNS)

    def read(*rows: list[str], head: str = header):
        path = tmp_path / "pins.tsv"
        path.write_text("\n".join([head, *("\t".join(row) for row in rows)]) + "\n", encoding="utf-8")
        return builder.read_literature_labels(path)

    assert [(label.role, label.accession) for label in read(good)] == [("meiotic_drive", "ABC12345.1")]
    for index, value, why in (
        (0, "not_a_role", "roles"),
        (1, "ABC12345", "malformed"),  # an accession without its version is not a pin
        (2, "short", "malformed"),
        (3, "uniprot:x", "malformed"),
        (7, "PMID1", "names its gene"),
        (8, "doi.org/x", "names its gene"),
        (9, "", "names its gene"),
    ):
        with pytest.raises(SystemExit, match=why):
            read([*good[:index], value, *good[index + 1 :]])
    with pytest.raises(SystemExit, match="fields"):
        read(good[:9])
    with pytest.raises(SystemExit, match="pinned twice"):
        read(good, [*good[:2], "b" * 64, *good[3:]])
    with pytest.raises(SystemExit, match="columns"):
        read(good, head="role\tprotein_accession")


def test_a_literature_protein_is_refused_when_ncbi_sends_another_record(tmp_path) -> None:
    """The builder reads one FASTA record as NCBI writes it and checks it against the pin: a synthetic record, no network."""
    assert builder.parse_ncbi_fasta(">ABC12345.1 spore killer protein 1 [Fusarium sp.]\nMKT\nAYI\n") == ("ABC12345.1", "spore killer protein 1", "Fusarium sp.", "MKTAYI")
    for text in ("", "MKTAYI\n", ">ABC12345.1 no organism\nMKT\n", ">A.1 x [Y]\nMK\n>B.1 x [Y]\nMK\n"):
        with pytest.raises(ValueError):
            builder.parse_ncbi_fasta(text)
    cache = tmp_path / "ncbi"
    cache.mkdir()
    (cache / "ABC12345.1.fasta").write_text(">ABC12345.1 spore killer protein 1 [Fusarium sp.]\nMKTAYI\n", encoding="utf-8")
    pin = builder.LiteratureLabel("meiotic_drive", "ABC12345.1", sequence_key("MKTAYI"), "literature:x", "geneA", "Fusarium sp.", "PQ000001.1", "1", "10.1/x", "A sentence.")
    assert builder.fetch_literature_label(pin, tmp_path) == ("spore killer protein 1", "MKTAYI")
    from dataclasses import replace  # noqa: PLC0415

    for changed, why in (
        (replace(pin, seq_key="b" * 64), "sequence key"),
        (replace(pin, organism="Fusarium poae"), "organism"),
    ):
        with pytest.raises(SystemExit, match=why):
            builder.fetch_literature_label(changed, tmp_path)
    (cache / "ABC12345.1.fasta").write_text(">ABC12345.2 spore killer protein 1 [Fusarium sp.]\nMKTAYI\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="the record is ABC12345.2"):
        builder.fetch_literature_label(pin, tmp_path)


def test_the_package_leakage_list_is_the_gold_tables() -> None:
    package = Path(__file__).parents[1] / "src" / "funsuite_bgc_np" / "resources" / "refhits" / "leakage.tsv"
    assert package.read_bytes() == (GOLD_DIR / "leakage.tsv").read_bytes()


FLATFILE = "\n".join(
    [
        "ID   TEST_ASPFU              Reviewed;          12 AA.",
        "AC   Q00000;",
        "DT   02-SEP-2026, entry version 58.",
        "OC   Eukaryota; Fungi; Dikarya; Ascomycota; Pezizomycotina.",
        "CC   -!- FUNCTION: Catalyzes the first step (PubMed:111). Does not play a role in the",
        "CC       biosynthesis of X, but is involved in self-resistance to X (PubMed:222). Also binds",
        "CC       a ligand (By similarity). {ECO:0000250|UniProtKB:P1, ECO:0000269|PubMed:111,",
        "CC       ECO:0000269|PubMed:222}. A second statement stands alone (PubMed:333).",
        "CC       {ECO:0000269|PubMed:333}.",
        "CC   -!- CATALYTIC ACTIVITY:",
        "CC       Reaction=A = B; Evidence={ECO:0000255};",
        "SQ   SEQUENCE   12 AA;  1 MW;  0 CRC64;",
        "     MIYMAS GTHY",
        "     ES",
        "//",
    ]
)


def test_function_statements_and_their_evidence_are_read_from_a_flat_file() -> None:
    entry = builder.parse_uniprot_flatfile(FLATFILE)
    assert entry.file_version == 58 and entry.sequence == "MIYMASGTHYES"
    assert [text for text, _ in entry.function_blocks] == [
        "Catalyzes the first step (PubMed:111). Does not play a role in the biosynthesis of X, but is involved in "
        "self-resistance to X (PubMed:222). Also binds a ligand (By similarity).",
        "A second statement stands alone (PubMed:333).",
    ]
    # A statement with another code: only the references the sentence cites count.
    sentence = "Does not play a role in the biosynthesis of X, but is involved in self-resistance to X (PubMed:222)."
    assert builder.sentence_evidence(entry, sentence) == (["ECO:0000250", "ECO:0000269"], ["PubMed:222"])
    # A hyphen wrapped over two lines still matches (white space is ignored).
    assert builder.sentence_evidence(entry, "involved in self- resistance to X (PubMed:222)")[1] == ["PubMed:222"]
    # A statement tagged ECO:0000269 only: all its references.
    assert builder.sentence_evidence(entry, "A second statement stands alone (PubMed:333).") == (
        ["ECO:0000269"], ["PubMed:333"])
    # A sentence that is not in the entry, and one that cites nothing of its own next to another code.
    assert builder.sentence_evidence(entry, "Another sentence.") is None
    assert builder.sentence_evidence(entry, "Also binds a ligand (By similarity).") == (
        ["ECO:0000250", "ECO:0000269"], [])


def test_a_malformed_label_pin_is_refused(tmp_path) -> None:
    good = ["signaling", "Q00000", "58", "a" * 64, "uniprot:protein-kinase", "A kinase (PubMed:1)."]
    header = "\t".join(builder.LABEL_COLUMNS)

    def read(*rows: list[str], head: str = header):
        path = tmp_path / "pins.tsv"
        path.write_text("\n".join([head, *("\t".join(row) for row in rows)]) + "\n", encoding="utf-8")
        return builder.read_uniprot_labels(path)

    assert [label.role for label in read(good)] == ["signaling"]
    for bad, why in (
        ([*good[:1][:0], "not_a_role", *good[1:]], "roles"),
        ([*good[:3], "short", *good[4:]], "malformed"),
        ([*good[:4], "no-prefix", good[5]], "malformed"),
        (good[:5], "fields"),
    ):
        with pytest.raises(SystemExit, match=why):
            read(bad)
    with pytest.raises(SystemExit, match="pinned twice"):
        read(good, [*good[:1], "Q00000", *good[2:]])
    with pytest.raises(SystemExit, match="columns"):
        read(good, head="role\tuniprot_accession")


def test_uniprot_flatfile_reader() -> None:
    text = "\n".join(
        [
            "ID   TEST_FUSSP              Reviewed;          12 AA.",
            "AC   Q00000; Q00001;",
            "DE   RecName: Full=Test regulator TST1 {ECO:0000303|PubMed:1};",
            "DE            EC=1.2.3.4 {ECO:0000305};",
            "GN   Name=TST1 {ECO:0000303|PubMed:1}; ORFNames=FSP_1;",
            "OS   Fusarium sporotrichioides.",
            "OC   Eukaryota; Fungi; Dikarya; Ascomycota.",
            "DR   Pfam; PF00096; zf-C2H2; 1.",
            "KW   DNA-binding; Pyridoxal",
            "KW   phosphate {ECO:0000305}; Zinc.",
            "FT   ZN_FING         1..10",
            'FT                   /note="C2H2-type"',
            "SQ   SEQUENCE   12 AA;  1 MW;  0 CRC64;",
            "     MIYMAS GTHY",
            "     ES",
            "//",
        ]
    )
    entry = builder.parse_uniprot_flatfile(text)
    assert (entry.accession, entry.reviewed, entry.name, entry.gene) == ("Q00000", True, "Test regulator TST1", "TST1")
    assert entry.pfam == {"PF00096"} and entry.ec == {"1.2.3.4"} and entry.zinc_fingers == {"C2H2-type"}
    assert "Pyridoxal phosphate" in entry.keywords
    assert builder.is_fungal(entry.lineage) and entry.sequence == "MIYMASGTHYES"
    assert builder.check_evidence(entry, ("pfam:PF00096", "zinc_finger:C2H2-type", "ec:9.9.9.9")) == ["ec:9.9.9.9"]


def test_readme_records_every_pin_and_the_licences() -> None:
    text = README.read_text(encoding="utf-8")
    for pinned in builder.MIBIG_FILES:
        assert pinned.sha256 in text and pinned.md5 in text and pinned.name in text
    for pick in [*builder.NEGATIVE_CONTROLS, *builder.CLASS_EXEMPLARS]:
        assert f"{pick.accession} v{pick.entry_version}" in text, pick.accession
    for label in builder.read_uniprot_labels():
        assert f"{label.accession} v{label.entry_version}" in text, label.accession
    for pin in builder.read_literature_labels():
        assert pin.accession in text and pin.nucleotide in text and pin.seq_key in text and pin.doi in text, pin.accession
    assert builder.MIBIG_DOI in text and "CC BY 4.0" in text
    # UniProt's licence asks for its statement with each copy.
    assert "provided that this copyright statement is reproduced with each copy" in " ".join(text.split())
    # The README says what the labels' status is and that the reading behind it is an AI assistant's, signed by a maintainer.
    assert "curation_status" in text and "which an AI assistant made and a maintainer signed" in text
    assert "label_reading.tsv" in text and "`read`" in text and "`doubtful`" in text
    assert "label_corrections.tsv" in text
    for correction in builder.read_label_corrections().values():
        assert correction.gene in text, correction.gene
