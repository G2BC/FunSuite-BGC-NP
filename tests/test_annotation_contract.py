"""T263: the BGC Annotate data contract (``docs/bgc_annotate.md`` §2-§5, decisions 31 and 38).

The vocabulary file is checked against the approved spec's tables (which are its authority) and against the models'
``Literal`` types; the sequence key and the evidence id against ``hashlib`` directly; every model rule against a
valid record and the mutant that breaks it; and the merge that brings the summaries into the dataset against a
results tree in ``tmp_path``. Every record here is synthetic: no tool ran and nothing was read from a real sample.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any, get_args

import pytest
import yaml
from pydantic import ValidationError

from funsuite_bgc_np import annotation_contract, step_reports
from funsuite_bgc_np.annotation_contract import (
    BGC_EVIDENCE_COLUMNS,
    GENE_EVIDENCE_COLUMNS,
    NoUsableTranslation,
    VocabularyError,
    evidence_id_for,
    parse_vocabulary,
    sequence_key,
    vocabulary,
)
from funsuite_bgc_np.consolidation import models
from funsuite_bgc_np.consolidation.models import (
    ANNOTATION_RECONCILE_METHOD,
    AnnotationEvidence,
    AnnotationToolRun,
    BgcAnnotateReport,
    BgcAnnotationSummary,
    ConsolidatedBGC,
    GeneAnnotation,
    GeneFeature,
)
from funsuite_bgc_np.server import pipeline_runner

REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = (REPO_ROOT / "docs" / "bgc_annotate.md").read_text(encoding="utf-8")
DICTIONARY = (REPO_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
VOCAB_RAW = yaml.safe_load((REPO_ROOT / "src" / "funsuite_bgc_np" / "annotation_vocab.yaml").read_text(encoding="utf-8"))

# The `function.name` enum of schemas/mibig/gene/function.json at mibig-secmet/schema commit 1af03a0, as read on
# 2026-10-19 (the oracle of the vocabulary's pinned copy).
MIBIG_GENE_FUNCTION_NAMES = (
    "Activation / processing",
    "Maturation",
    "Precursor",
    "Precursor biosynthesis",
    "Regulation",
    "Resistance/immunity",
    "Scaffold biosynthesis",
    "Tailoring",
    "Transport",
    "Other",
)

PROTEIN = "MKVLAAGIVGLLAQ"
KEY = hashlib.sha256(PROTEIN.encode("utf-8")).hexdigest()
OTHER_KEY = hashlib.sha256(b"MSTNPKPQRKTKRNTNRRPQDVKFPGG").hexdigest()


def _spec_section(heading: str) -> str:
    start = SPEC.index(f"\n{heading}\n")
    end = SPEC.find("\n#", start + 1)
    return SPEC[start:end]


def _table_rows(section: str) -> list[list[str]]:
    rows = []
    for line in section.splitlines():
        if line.startswith("| ") and not line.startswith("|---"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows[1:]  # the header


# --------------------------------------------------------------------------- the vocabulary


class TestTheVocabularyIsTheSpec:
    def test_the_file_loads_and_is_versioned(self):
        vocab = vocabulary()
        assert vocab.version == VOCAB_RAW["version"] and vocab.version
        assert vocab.levels == ("E1", "E2", "E3", "E4", "E5")

    def test_the_models_literal_types_are_the_vocabulary(self):
        vocab = vocabulary()
        assert get_args(models.EvidenceLevel) == vocab.levels
        assert set(get_args(models.EvidenceClass)) == set(vocab.evidence_classes)
        assert list(get_args(models.AnnotationRole)) == list(vocab.roles)
        assert list(get_args(models.IntegrityStatus)) == list(vocab.integrity)
        assert list(get_args(models.AnnotationFlagName)) == list(vocab.flags)
        assert models.INTEGRITY_ASSESSED == {name for name, assessed in vocab.integrity.items() if assessed}
        assert set(get_args(models.AnnotationToolRunStatus)) == {"done", "failed", "not_requested"}

    def test_feature_types_owners_and_evidence_classes_are_spec_section_4_1(self):
        expected: dict[str, tuple[set[str], set[tuple[str | None, str]]]] = {}
        for name_cell, owner_cell, class_cell, source_cell in _table_rows(_spec_section("### 4.1 Feature types")):
            names = re.findall(r"`(\w+)`", name_cell)
            # the owners, in the order the cell lists them: an annotator in backticks, or "planned" / "none" for an emitter
            # that no annotator has been named for yet
            owners = [match.group(1) or None for match in re.finditer(r"`(\w+)`|(planned|none)", owner_cell)]
            assert owners, name_cell
            if "**BGC**" in name_cell:
                scope = {"bgc"}
            elif "gene or **BGC** scope" in source_cell:
                scope = {"gene", "bgc"}
            else:
                scope = {"gene"}
            if "(clade)" in class_cell:  # the P450 row: the clade is a model match, the two flags are rules
                by_part = {part: cls for cls, part in re.findall(r"(\w+) \((clade|flags)\)", class_cell)}
                for name in names:
                    cls = by_part["clade" if name.endswith("clade") else "flags"]
                    expected[name] = (scope, {(owner, cls) for owner in owners})
                continue
            classes = re.findall(r"\w+", re.sub(r"\([^)]*\)", "", class_cell))
            if len(classes) == len(owners):  # one class for each owner, in the order of the owners
                pairs = set(zip(owners, classes, strict=True))
            else:
                assert len(classes) == 1, class_cell
                pairs = {(owner, classes[0]) for owner in owners}
            for name in names:
                expected[name] = (scope, pairs)
        vocab = vocabulary()
        assert set(vocab.feature_types) == set(expected)
        for name, (scope, pairs) in expected.items():
            entry = vocab.feature_types[name]
            assert set(entry.scopes) == scope, name
            assert {(e.annotator, e.evidence_class) for e in entry.emitters} == pairs, name

    def test_each_annotator_emits_through_the_annotator_spec_section_8_names(self):
        default_part, opt_in_part = _spec_section("## 8. Tool list").split("**Opt-in**")
        default = [re.search(r"`(\w+)`", row[0]).group(1) for row in _table_rows(default_part)]
        # an opt-in annotator that is built names itself in the opt-in table (`cupp`, `structure_search`); the others are descriptions
        opt_in = [match.group(1) for row in _table_rows(opt_in_part) if (match := re.match(r"`(\w+)`", row[0]))]
        named = {*default, *opt_in}
        vocab = vocabulary()
        assert set(vocab.annotators) == named
        assert {name for name, entry in vocab.annotators.items() if entry["default"]} == set(default)
        assert {name for name, entry in vocab.annotators.items() if not entry["default"]} == set(opt_in) == {"cupp", "structure_search"}
        assert vocab.reconciliation_annotators == {"annotation_reconcile"}
        for entry in vocab.feature_types.values():
            for emitter in entry.emitters:
                if emitter.annotator is not None:
                    assert vocab.annotators[emitter.annotator]["card"] == emitter.card
                else:  # an opt-in annotator that has not been named yet
                    assert int(emitter.card[1:]) >= 283

    def test_evidence_classes_are_spec_section_4_2(self):
        rows = _table_rows(_spec_section("### 4.2 Evidence classes"))
        expected = {row[0].strip("`"): (row[1], row[2]) for row in rows}
        assert vocabulary().evidence_classes == expected
        assert VOCAB_RAW["eco_release"] == "2026-07-10"

    def test_roles_and_their_mibig_categories_are_spec_section_4_3(self):
        rows = _table_rows(_spec_section("### 4.3 Roles"))
        expected = {}
        for role_cell, mibig_cell, _meaning in rows:
            role = role_cell.strip("`")
            expected[role] = () if mibig_cell.startswith("—") else tuple(
                re.sub(r"\s*\(.*\)$", "", part).strip() for part in mibig_cell.split(";")
            )
        assert vocabulary().roles == expected
        assert vocabulary().mibig_names == MIBIG_GENE_FUNCTION_NAMES
        schema = VOCAB_RAW["mibig_gene_function_schema"]
        assert schema["commit"].startswith("1af03a0") and len(schema["commit"]) == 40
        assert re.fullmatch(r"[0-9a-f]{64}", schema["sha256"])

    def test_integrity_and_flags_are_spec_sections_4_4_and_4_5(self):
        integrity = re.findall(r"`(\w+)` \(", _spec_section("### 4.4 Integrity check").split("\n\n")[1])
        assert list(vocabulary().integrity) == integrity
        flags_text = _spec_section("### 4.5 Flags and conflicts")
        flag_sentence = flags_text.split("Flags set by reconciliation")[1].split("A\nconflict")[0].split("A conflict")[0]
        assert set(vocabulary().flags) == set(re.findall(r"`(\w+)`", flag_sentence))
        assert {name: rule for name, rule in vocabulary().flags.items()} == {
            "no_usable_translation": "§1.5",
            "housekeeping_candidate": "P4",
            "dirigent_like_candidate": "P9",
            "core_ml_only": "P10",
            "core_disagreement": "P10",
            "core_or_tailoring_ambiguous": "P10",
            "membership_support_weak": "P13",
            "tm_unchecked": "P7",
            "tf_without_dbd_check_gene_model": "P12",  # T484
            "possible_split_tf": "P12",
            "dbd_motif_noncanonical": "P12",
            "possible_fused_gene_model": "§6.1",
            "tm_topology_not_assessed": "P7",  # T501
            "transport_role_withheld": "P7",  # T522
            "e1_without_integrity_check": "P16",  # T438
            "e1_truncated_integrity": "P16",
            "e1_degraded_as_reference": "P16",  # T820
            "structure_te_like": "P2",  # T785
        }

    @pytest.mark.parametrize(
        "mutate, message",
        [
            (lambda raw: raw["feature_types"]["domain"]["emitters"][0].update(evidence_class="guess"), "unknown evidence class"),
            (lambda raw: raw["feature_types"]["domain"]["emitters"][0].update(annotator="eggnog_mapper"), "is built by T271"),
            (lambda raw: raw["feature_types"]["domain"]["emitters"][0].update(annotator="annotation_reconcile", card="T279"), "reconciliation emits no row"),
            (lambda raw: raw["feature_types"]["domain"].update(scope=["protein"]), "scope"),
            (lambda raw: raw["roles"]["other_enzymatic"].update(mibig=[]), "every MIBiG gene-function category exactly once"),
            (lambda raw: raw["roles"]["tailoring"]["mibig"].append("Transport"), "every MIBiG gene-function category exactly once"),
            (lambda raw: raw.update(levels=["T1", "T2", "T3", "T4", "T5"]), "E1 to E5"),
            (lambda raw: raw["evidence_classes"]["ml_prediction"].update(eco_id="ECO:8004"), "is not an ECO id"),
            (lambda raw: raw["feature_types"]["antismash_tfbs"].update(retired="yesterday"), "retired names the card"),
        ],
    )
    def test_a_broken_vocabulary_is_refused(self, mutate, message):
        raw = copy.deepcopy(VOCAB_RAW)
        mutate(raw)
        with pytest.raises(VocabularyError, match=message):
            parse_vocabulary(raw)


# --------------------------------------------------------------------------- the sequence key and the evidence id


class TestTheSequenceKeyAndTheEvidenceId:
    def test_the_key_is_the_sha256_of_the_normalized_translation(self):
        assert sequence_key(PROTEIN) == KEY
        # whitespace removed, upper-cased, one terminal stop removed, in that order
        assert sequence_key(" mkvla agivg\nllaq* ") == KEY
        assert sequence_key(PROTEIN + "*") == KEY

    @pytest.mark.parametrize(
        "translation, reason",
        [(None, "no translation"), ("", "empty"), ("  *\n", "empty"), ("MK*VL", "internal stop"), ("MKVL**", "internal stop")],
    )
    def test_a_translation_with_no_usable_sequence_has_no_key(self, translation, reason):
        with pytest.raises(NoUsableTranslation, match=reason):
            sequence_key(translation)

    def test_the_evidence_id_hashes_the_fields_of_section_3_1(self):
        text = f"antismash_harvest|{KEY}|antismash_domain|PKS_KS|10|200|8.0.4|"
        expected = hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]
        assert evidence_id_for(
            annotator="antismash_harvest", subject=KEY, feature_type="antismash_domain", feature_id="PKS_KS",
            q_start=10, q_end=200, tool_version="8.0.4", db_version=None,
        ) == expected

    def test_columns_lead_with_the_identity(self):
        assert GENE_EVIDENCE_COLUMNS[:3] == ("locus_tag", "protein_id", "bgc_ids")
        assert BGC_EVIDENCE_COLUMNS == ("bgc_id", *GENE_EVIDENCE_COLUMNS)
        documented = [row[0].strip("`") for row in _table_rows(_spec_section("### 3.1 Gene evidence (`evidence/<annotator>.tsv`)"))]
        flattened = [name for cell in documented for name in re.split(r"`, `", cell)]
        assert tuple(flattened) == GENE_EVIDENCE_COLUMNS
        assert tuple(models.AnnotationEvidence.model_fields) == BGC_EVIDENCE_COLUMNS


# --------------------------------------------------------------------------- records


def gene_row(**overrides: Any) -> AnnotationEvidence:
    fields: dict[str, Any] = dict(
        locus_tag="AFUA_6G08470",
        protein_id="XP_000001.1",
        bgc_ids=["BGC_001_NC_007199.1"],
        seq_key=KEY,
        annotator="antismash_harvest",
        tool="antiSMASH",
        tool_version="8.0.4",
        method="upstream:antiSMASH@8.0.4",
        feature_type="antismash_domain",
        feature_id="PKS_KS",
        feature_label="Ketosynthase",
        q_start=10,
        q_end=200,
        score=312.5,
        score_kind="bitscore",
        evidence_class="imported_tool_output",
        level_hint="E3",
    )
    fields.update(overrides)
    return AnnotationEvidence.create(**fields)


def bgc_row(**overrides: Any) -> AnnotationEvidence:
    fields: dict[str, Any] = dict(
        bgc_id="BGC_001_NC_007199.1",
        bgc_ids=["BGC_001_NC_007199.1"],
        annotator="context_ingest",
        tool="BiG-SCAPE",
        tool_version="2.0.3",
        method="upstream:BiG-SCAPE@2.0.3",
        feature_type="gcf_membership",
        feature_id="FAM_00001",
        evidence_class="imported_tool_output",
        level_hint="E4",
    )
    fields.update(overrides)
    return AnnotationEvidence.create(**fields)


def gene_summary(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = dict(
        locus_tag="AFUA_6G08470",
        protein_id="XP_000001.1",
        bgc_ids=["BGC_001_NC_007199.1"],
        role="scaffold_biosynthesis",
        protein_class="PKS",
        level="E3",
        evidence_ids=[gene_row().evidence_id],
        tools_run=["antismash_harvest"],
        summary="Polyketide synthase (E3, scaffold biosynthesis).",
        method=ANNOTATION_RECONCILE_METHOD,
    )
    fields.update(overrides)
    return fields


def unknown_gene(locus_tag: str = "AFUA_6G08480", **overrides: Any) -> dict[str, Any]:
    return gene_summary(
        locus_tag=locus_tag, protein_id=None, role="unknown", protein_class=None, level="E5", evidence_ids=[],
        summary="No informative evidence (E5).", **overrides,
    )


def counts(keys: tuple[str, ...], **values: int) -> dict[str, int]:
    return {key: values.get(key, 0) for key in keys}


def bgc_summary(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = dict(
        bgc_id="BGC_001_NC_007199.1",
        locus_tags=["AFUA_6G08470", "AFUA_6G08480"],
        role_counts=counts(models.ANNOTATION_ROLES, scaffold_biosynthesis=1, unknown=1),
        level_counts=counts(models.EVIDENCE_LEVELS, E3=1, E5=1),
        unknown_fraction=0.5,
        tools_run=["antismash_harvest"],
        method=ANNOTATION_RECONCILE_METHOD,
    )
    fields.update(overrides)
    return fields


def tool_run(annotator: str = "antismash_harvest", **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = dict(
        annotator=annotator, tool="antiSMASH", tool_version="8.0.4", version_source="live",
        inputs=["antismash/NC_007199.1.json"], keys_searched=2, keys_with_rows=1, wall_time_s=0.4, status="done",
    )
    fields.update(overrides)
    return fields


RECONCILIATION_VERSION = f"{'a' * 64}-{'b' * 64}-{vocabulary().version}"


def report(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = dict(
        sample_id="NC_007199.1",
        created_at="2026-10-19T00:00:00Z",
        status="annotated",
        vocabulary_version=vocabulary().version,
        reconciliation_version=RECONCILIATION_VERSION,
        tool_runs=[tool_run(), tool_run("annotation_reconcile", tool="funsuite", tool_version="0.1.0", inputs=[])],
        genes=[gene_summary(), unknown_gene()],
        bgcs=[bgc_summary()],
    )
    fields.update(overrides)
    return fields


class TestTheEvidenceRow:
    def test_a_gene_row_and_a_bgc_row_are_valid(self):
        row = gene_row()
        assert row.scope == "gene" and row.evidence_id == evidence_id_for(
            annotator="antismash_harvest", subject=KEY, feature_type="antismash_domain", feature_id="PKS_KS",
            q_start=10, q_end=200, tool_version="8.0.4", db_version=None,
        )
        assert bgc_row().scope == "bgc"
        # antismash_other is gene or BGC scope
        gene_row(feature_type="antismash_other", feature_id="lanthipeptides")
        bgc_row(annotator="antismash_harvest", tool="antiSMASH", tool_version="8.0.4", method="upstream:antiSMASH@8.0.4",
                feature_type="antismash_other", feature_id="x")

    def test_rows_of_one_protein_at_two_locus_tags_share_the_id(self):
        assert gene_row().evidence_id == gene_row(locus_tag="AFUA_6G08490", protein_id=None).evidence_id
        assert gene_row().evidence_id != gene_row(seq_key=OTHER_KEY).evidence_id

    def test_the_tsv_cells_are_in_the_column_order_and_reproducible(self):
        row = gene_row(qualifiers={"b": 2, "a": "é"}, bgc_ids=["BGC_001_NC_007199.1", "BGC_002_NC_007199.1"], identity=0.5)
        cells = dict(zip(GENE_EVIDENCE_COLUMNS, row.tsv_values(), strict=True))
        assert cells["locus_tag"] == "AFUA_6G08470" and cells["bgc_ids"] == "BGC_001_NC_007199.1;BGC_002_NC_007199.1"
        assert cells["qualifiers"] == '{"a":"é","b":2}' and cells["db_name"] == "" and cells["identity"] == "0.5"
        assert cells["q_start"] == "10" and cells["score"] == "312.5"
        bgc_cells = dict(zip(BGC_EVIDENCE_COLUMNS, bgc_row().tsv_values(), strict=True))
        assert bgc_cells["bgc_id"] == "BGC_001_NC_007199.1" and bgc_cells["locus_tag"] == "" and bgc_cells["seq_key"] == ""
        assert sorted([gene_row(feature_id="PKS_AT"), gene_row()], key=AnnotationEvidence.sort_key)[0].feature_id == "PKS_AT"

    def test_a_vocabulary_check_names_the_owner(self):
        with pytest.raises(ValidationError, match=r"ref_hit belongs to reference_homology \(T270\), not to antismash_harvest"):
            gene_row(feature_type="ref_hit")

    @pytest.mark.parametrize(
        "overrides, message",
        [
            ({"feature_type": "antismash_kitchen_sink"}, "unknown feature type"),
            ({"feature_type": "ref_hit"}, "belongs to reference_homology"),
            ({"evidence_class": "sequence_model_match"}, "is imported_tool_output evidence"),
            ({"feature_type": "fsm_family", "evidence_class": "sequence_model_match"}, "not yet named"),
            ({"feature_type": "cassis_motif", "evidence_class": "genomic_context"}, "bgc-scope, not a gene row"),
            ({"annotator": "annotation_reconcile", "tool": "funsuite", "method": "funsuite-heuristic:x"}, "no evidence row"),
            ({"annotator": "nobody"}, "unknown annotator"),
            ({"method": "not_computed"}, "never not_computed"),
            ({"method": "funsuite-heuristic:pts1"}, "tool 'funsuite'"),
            ({"method": "upstream:antiSMASH@8.0.1"}, "names version 8.0.1"),
            ({"db_name": "Pfam"}, "db_name and db_version together"),
            ({"q_start": 300}, "must not exceed"),
            ({"q_end": None}, "given together"),
            ({"score_kind": None}, "with its score_kind"),
            ({"seq_key": "ABC"}, "64-digit sha256"),
            ({"locus_tag": None}, "needs its locus_tag"),
            ({"bgc_ids": ["B", "A"]}, "sorted"),  # an empty list is a gene no BGC lists (T614), not a refusal
            ({"identity": 1.5}, "less than or equal to 1"),
            ({"level_hint": "T3"}, "level_hint"),
            ({"qualifiers": {"coord_system": "genome"}}, "on the protein"),
            ({"surprise": 1}, "Extra inputs are not permitted"),
        ],
    )
    def test_a_gene_row_that_breaks_the_contract_is_refused(self, overrides, message):
        with pytest.raises(ValidationError, match=message):
            gene_row(**overrides)

    @pytest.mark.parametrize(
        "overrides, message",
        [
            ({"locus_tag": "AFUA_6G08470"}, "no locus_tag, protein_id or seq_key"),
            ({"seq_key": KEY}, "no locus_tag, protein_id or seq_key"),
            ({"bgc_ids": []}, "its own bgc_id"),
            ({"q_start": 1000, "q_end": 2000}, "coord_system"),
            ({"feature_type": "domain", "annotator": "interproscan_ingest", "evidence_class": "sequence_model_match"}, "gene-scope, not a bgc row"),
        ],
    )
    def test_a_bgc_row_that_breaks_the_contract_is_refused(self, overrides, message):
        with pytest.raises(ValidationError, match=message):
            bgc_row(**overrides)
        bgc_row(q_start=1000, q_end=2000, qualifiers={"coord_system": "genome"})

    def test_a_tampered_evidence_id_is_refused(self):
        data = gene_row().model_dump()
        data["feature_id"] = "PKS_AT"
        with pytest.raises(ValidationError, match="is not the hash of the row"):
            AnnotationEvidence.model_validate(data)


class TestTheTsvLineIsTheRowAgain:
    """T352: ``AnnotationEvidence.from_tsv_values`` is the inverse of ``tsv_values`` (the server reads gene rows from the tables)."""

    @pytest.mark.parametrize(
        "row",
        [
            gene_row(),
            gene_row(
                qualifiers={"b": 2, "a": "é", "nested": {"x": [1, 2.5, None]}, "tab": "a\tb\nc", "quote": '"q"'},
                bgc_ids=["BGC_001_NC_007199.1", "BGC_002_NC_007199.1"],
                identity=0.5, q_coverage=0.25, t_coverage=1.0, evalue=1.5e-12, score=0.1, db_name="Pfam", db_version="38.0",
                feature_label='a "quoted" label, with é',
            ),
            gene_row(protein_id=None, q_start=None, q_end=None, score=None, score_kind=None, feature_label=None, qualifiers={}),
            gene_row(evalue=0.0, score=-3.5, score_kind="log-odds"),
        ],
    )
    def test_a_gene_row_survives_its_line(self, row):
        line = "\t".join(row.tsv_values())
        assert "\n" not in line
        assert AnnotationEvidence.from_tsv_values(line.split("\t")) == row

    def test_a_bgc_row_survives_its_line(self):
        row = bgc_row(q_start=100, q_end=900, qualifiers={"coord_system": "genome", "k": [1]}, score=20.83, score_kind="pwm_score")
        assert AnnotationEvidence.from_tsv_values(row.tsv_values(), bgc=True) == row
        assert AnnotationEvidence.from_tsv_values(bgc_row().tsv_values(), bgc=True) == bgc_row()

    def test_a_line_of_another_shape_is_refused(self):
        cells = list(gene_row().tsv_values())
        with pytest.raises(ValueError, match="expected 25 cells, found 24"):
            AnnotationEvidence.from_tsv_values(cells[:-1])
        with pytest.raises(ValueError, match="expected 26 cells, found 25"):
            AnnotationEvidence.from_tsv_values(cells, bgc=True)

    def test_a_line_that_breaks_the_contract_is_refused_whole(self):
        cells = dict(zip(GENE_EVIDENCE_COLUMNS, gene_row().tsv_values(), strict=True))
        for column, value, message in (
            ("qualifiers", "{not json", "Expecting"),
            ("feature_id", "PKS_AT", "is not the hash of the row"),  # a hand-edited table
            ("q_start", "0", "greater than or equal to 1"),
            ("q_start", "ten", "valid integer"),
            ("level_hint", "E9", "level_hint"),
            ("evidence_id", "", "evidence_id"),
        ):
            with pytest.raises(ValueError, match=message):
                AnnotationEvidence.from_tsv_values([value if c == column else cells[c] for c in GENE_EVIDENCE_COLUMNS])


class TestTheGeneSummary:
    def test_a_valid_gene_summary_and_one_with_no_usable_translation(self):
        GeneAnnotation.model_validate(gene_summary())
        GeneAnnotation.model_validate(unknown_gene(tools_run=[], flags=[{"flag": "no_usable_translation", "reason": "the translation holds an internal stop (*) at residue 4"}]))
        GeneAnnotation.model_validate(gene_summary(
            level="E1", reaction_class="C-methylation", integrity="competent",
            tools_run=["antismash_harvest", "catalytic_integrity", "reference_homology"],
        ))
        # T438: E1 needs no destroyed site, not a positive verdict; a gene no residue check read says so with its flag
        ran = ["antismash_harvest", "catalytic_integrity", "reference_homology"]
        unread = {"flag": "e1_without_integrity_check", "reason": "no residue rule covers its domains"}
        GeneAnnotation.model_validate(gene_summary(level="E1", integrity="not_assessed", integrity_checked=False, flags=[unread], tools_run=ran))
        GeneAnnotation.model_validate(gene_summary(level="E1", integrity="truncated_model", integrity_checked=True, tools_run=ran))
        GeneAnnotation.model_validate(gene_summary(level="E1", integrity="not_applicable", tools_run=ran))
        # T534: antiSMASH's active-site finder (antismash_harvest) writes integrity rows too, so a gene may have a label when catalytic_integrity did not run
        GeneAnnotation.model_validate(gene_summary(integrity="competent", tools_run=["antismash_harvest"]))

    def test_a_gene_no_bgc_lists_has_a_summary_with_no_bgc(self):
        """T614: with Gene Prediction BGC Annotate annotates every protein Gene Prediction kept, so the summary of a gene outside every BGC has ``bgc_ids`` ``[]``."""
        assert GeneAnnotation.model_validate(gene_summary(bgc_ids=[])).bgc_ids == []
        assert GeneAnnotation.model_validate(unknown_gene(bgc_ids=[])).bgc_ids == []

    @pytest.mark.parametrize(
        "overrides, message",
        [
            ({"level": "E5"}, "E5 exactly when its role is unknown"),
            ({"role": "unknown"}, "E5 exactly when its role is unknown"),
            ({"evidence_ids": []}, "no evidence row is at E5"),
            ({"reaction_class": "C-methylation"}, "only from an E1 reference"),
            ({"level": "E1", "integrity": "degraded", "tools_run": ["antismash_harvest", "catalytic_integrity"]}, "E1 needs no degraded"),
            ({"level": "E2", "integrity": "not_applicable", "tools_run": ["antismash_harvest", "catalytic_integrity"]}, "E2 needs integrity competent"),
            ({"integrity_checked": True}, "set only on an E1 gene"),
            ({"level": "E1", "integrity": "not_assessed", "integrity_checked": False, "tools_run": ["antismash_harvest", "catalytic_integrity"]}, "carries the flag e1_without_integrity_check"),
            ({"level": "E1", "integrity": "competent", "integrity_checked": True, "tools_run": ["antismash_harvest", "catalytic_integrity"], "flags": [{"flag": "e1_without_integrity_check", "reason": "x"}]}, "carries the flag e1_without_integrity_check"),
            ({"integrity": "competent", "tools_run": ["reference_homology"]}, "only when catalytic_integrity, antismash_harvest or context_ingest ran"),
            ({"tools_run": ["antismash_harvest", "catalytic_integrity"]}, "integrity is set when catalytic_integrity ran"),
            ({"tm_count": 2}, "from the localization annotator"),
            ({"role": "housekeeping_likely"}, "only to a housekeeping_candidate"),
            ({"subclass": "NR-PKS", "protein_class": None}, "subclass of the gene's protein_class"),
            ({"tools_run": ["eggnog"]}, "not an annotator"),
            ({"tools_run": ["annotation_reconcile"]}, "reconciliation searches nothing"),
            ({"tools_run": ["eggnog_mapper", "antismash_harvest"]}, "sorted"),
            ({"evidence_ids": ["xyz"]}, "not a valid id"),
            ({"method": "upstream:funsuite@0.1.0"}, "funsuite-heuristic"),
            ({"summary": ""}, "template text"),
            ({"flags": [{"flag": "core_ml_only"}, {"flag": "core_ml_only"}]}, "a flag is set once"),
            ({"flags": [{"flag": "no_usable_translation"}]}, "records its reason"),
            ({"flags": [{"flag": "suspicious"}]}, "flag"),
            ({"conflicts": [{"policy": "P18", "evidence_ids": ["a" * 20], "note": "x"}]}, "P1 to P17"),
            ({"conflicts": [{"policy": "P10", "evidence_ids": [], "note": "x"}]}, "names the evidence rows"),
            ({"role": "driver"}, "role"),
        ],
    )
    def test_a_gene_summary_that_breaks_a_rule_is_refused(self, overrides, message):
        with pytest.raises(ValidationError, match=message):
            GeneAnnotation.model_validate(gene_summary(**overrides))

    def test_no_usable_translation_means_nothing_ran(self):
        flag = [{"flag": "no_usable_translation", "reason": "no translation recorded"}]
        with pytest.raises(ValidationError, match="no annotator ran on it"):
            GeneAnnotation.model_validate(unknown_gene(flags=flag))  # tools_run still lists antismash_harvest


class TestTheBgcSummary:
    def test_a_valid_bgc_summary_with_its_context_rows_and_captain(self):
        row = bgc_row()
        summary = BgcAnnotationSummary.model_validate(bgc_summary(
            context_rows={row.evidence_id: row.model_dump()},
            nearest_captain={"gene_id": "cap1", "contig": "NC_007199.1", "distance_bp": 0, "bgc_side": "overlaps",
                             "method": "funsuite-heuristic:captain-proximity"},
            tailoring_profile={}, tf_families=["Zn2Cys6"], tc_families=["2.A.1"],
        ))
        assert summary.context_rows[row.evidence_id].feature_type == "gcf_membership"

    @pytest.mark.parametrize(
        "overrides, message",
        [
            ({"role_counts": {"unknown": 2}}, "every key"),
            ({"level_counts": counts(models.EVIDENCE_LEVELS, E3=2, E5=1)}, "counts each gene"),
            ({"unknown_fraction": 0.25}, "unknown_fraction is"),
            ({"locus_tags": ["A", "A"]}, "each gene of the BGC once"),
            ({"tailoring_profile": {"O-methyltransferase": 1}}, "role tailoring only"),
            ({"tailoring_profile": {"P450": 0}}, "at least 1"),
            ({"tf_families": ["b", "a"]}, "sorted"),
            ({"integrity_fraction": 1.5}, "less than or equal to 1"),
        ],
    )
    def test_a_bgc_summary_that_breaks_a_rule_is_refused(self, overrides, message):
        with pytest.raises(ValidationError, match=message):
            BgcAnnotationSummary.model_validate(bgc_summary(**overrides))

    def test_context_rows_are_this_bgcs_own_bgc_rows_under_their_ids(self):
        row = bgc_row()
        for rows in ({"wrong": row.model_dump()}, {gene_row().evidence_id: gene_row().model_dump()},
                     {bgc_row(bgc_id="BGC_009_X", bgc_ids=["BGC_009_X"]).evidence_id: bgc_row(bgc_id="BGC_009_X", bgc_ids=["BGC_009_X"]).model_dump()}):
            with pytest.raises(ValidationError, match="context_rows holds"):
                BgcAnnotationSummary.model_validate(bgc_summary(context_rows=rows))


class TestTheReport:
    def test_a_report_round_trips_through_json(self):
        parsed = BgcAnnotateReport.model_validate(report())
        again = BgcAnnotateReport.model_validate_json(parsed.model_dump_json())
        assert again == parsed

    def test_a_run_whose_step_2_ran_no_annotator_is_valid_and_says_so(self):
        """Card T263 item 2: every annotator left off or failed, no summary, and the report says no annotator ran."""
        runs = [
            tool_run(status="not_requested", tool_version=None, version_source=None, keys_searched=None, keys_with_rows=None,
                     reason="not requested"),
            tool_run("eggnog_mapper", tool="eggnog-mapper", status="failed", tool_version=None, version_source=None,
                     keys_searched=None, keys_with_rows=None, reason="the eggNOG database is not installed"),
        ]
        parsed = BgcAnnotateReport.model_validate(report(status="no_annotator_run", reconciliation_version=None, tool_runs=runs, genes=[], bgcs=[]))
        assert parsed.status == "no_annotator_run" and not parsed.genes
        assert BgcAnnotateReport.model_validate(report(status="no_annotator_run", reconciliation_version=None, tool_runs=[], genes=[], bgcs=[]))
        # reconciliation alone ran: every gene is E5 / unknown and was searched by nothing
        reconciled = report(
            status="no_annotator_run",
            tool_runs=[tool_run("annotation_reconcile", tool="funsuite", tool_version="0.1.0", inputs=[])],
            genes=[unknown_gene("AFUA_6G08470", tools_run=[]), unknown_gene(tools_run=[])],
            bgcs=[bgc_summary(role_counts=counts(models.ANNOTATION_ROLES, unknown=2), level_counts=counts(models.EVIDENCE_LEVELS, E5=2),
                              unknown_fraction=1.0, tools_run=[])],
        )
        assert BgcAnnotateReport.model_validate(reconciled).status == "no_annotator_run"
        with pytest.raises(ValidationError, match="'annotated' exactly when"):
            BgcAnnotateReport.model_validate(report(status="no_annotator_run"))
        with pytest.raises(ValidationError, match="'annotated' exactly when"):
            BgcAnnotateReport.model_validate({**reconciled, "status": "annotated"})

    @pytest.mark.parametrize(
        "mutate, message",
        [
            (lambda r: r.update(reconciliation_version=None), "records its reconciliation_version"),
            (lambda r: r.update(reconciliation_version="v1"), "<sha256 of policies>"),
            (lambda r: r.update(reconciliation_version=f"{'a' * 64}-{'b' * 64}-0.9"), "ends with the report's vocabulary_version"),
            (lambda r: r["genes"][0].update(tools_run=["antismash_harvest", "eggnog_mapper"]), "did not run"),
            (lambda r: r["tool_runs"].append(tool_run()), "one tool run per annotator and tool"),
            (lambda r: r["genes"].append(unknown_gene()), "one gene summary per locus tag"),
            (lambda r: r["bgcs"][0].update(locus_tags=["AFUA_6G08470"], role_counts=counts(models.ANNOTATION_ROLES, scaffold_biosynthesis=1),
                                            level_counts=counts(models.EVIDENCE_LEVELS, E3=1), unknown_fraction=0.0), "whose summary does not list it"),
            (lambda r: r["genes"][1].update(bgc_ids=["BGC_002_NC_007199.1"]), "BGC_002_NC_007199.1"),
            (lambda r: r["bgcs"][0].update(role_counts=counts(models.ANNOTATION_ROLES, tailoring=1, unknown=1)), "role_counts must count"),
            (lambda r: r["bgcs"][0].update(integrity_fraction=1.0), "integrity_fraction is competent / assessed"),
            (lambda r: r["tool_runs"][0].update(tool_version=None, version_source=None), "records the tool's version"),
            (lambda r: r["tool_runs"][0].update(keys_with_rows=5), "cannot exceed"),
            (lambda r: r["tool_runs"][0].update(status="failed"), "says why"),
            (lambda r: r["tool_runs"][0].update(annotator="blast"), "not an annotator"),
            (lambda r: r["tool_runs"][0].update(databases=[{"name": "MIBiG", "version": "4.0", "sha256": "x", "version_source": "pinned"}]), "sha256"),
        ],
    )
    def test_a_report_that_breaks_a_rule_is_refused(self, mutate, message):
        data = report()
        mutate(data)
        with pytest.raises(ValidationError, match=message):
            BgcAnnotateReport.model_validate(data)

    def test_the_integrity_fraction_counts_competent_over_assessed_genes(self):
        ran = ["antismash_harvest", "catalytic_integrity"]
        data = report(
            tool_runs=[tool_run(), tool_run("catalytic_integrity", tool="funsuite", tool_version="0.1.0"),
                       tool_run("annotation_reconcile", tool="funsuite", tool_version="0.1.0")],
            genes=[gene_summary(integrity="degraded", tools_run=ran), unknown_gene(integrity="not_applicable", tools_run=ran)],
            bgcs=[bgc_summary(integrity_fraction=0.0, tools_run=ran)],
        )
        assert BgcAnnotateReport.model_validate(data).bgcs[0].integrity_fraction == 0.0
        with pytest.raises(ValidationError, match="integrity_fraction"):
            BgcAnnotateReport.model_validate({**data, "bgcs": [bgc_summary(integrity_fraction=None, tools_run=ran)]})

    def test_the_tool_run_model_takes_one_entry_per_tool(self):
        AnnotationToolRun.model_validate(tool_run("localization", tool="DeepLoc", tool_version="2.1", inputs=[]))
        AnnotationToolRun.model_validate(tool_run("localization", tool="Phobius", status="not_requested", tool_version=None,
                                                  version_source=None, keys_searched=None, keys_with_rows=None,
                                                  reason="not installed (licensed, optional)"))


# --------------------------------------------------------------------------- the dataset


class TestTheSummariesReachTheDataset:
    def test_the_contract_places(self):
        assert GeneFeature.model_fields["annotation"].default is None
        assert ConsolidatedBGC.model_fields["annotation"].default is None
        assert step_reports.BGC_ANNOTATE_REPORT == Path("bgc_annotate") / "bgc_annotate.json"
        assert step_reports.bgc_annotate_evidence_table("eggnog_mapper") == Path("bgc_annotate/evidence/eggnog_mapper.tsv")
        assert step_reports.bgc_annotate_evidence_table("context_ingest", bgc=True) == Path("bgc_annotate/evidence/context_ingest.bgc.tsv")
        assert step_reports.BGC_ANNOTATE_RAW_DIR == Path("bgc_annotate/raw")
        assert pipeline_runner.BGC_ANNOTATE_JSON is step_reports.BGC_ANNOTATE_REPORT
        assert annotation_contract.VOCABULARY_FILE == "annotation_vocab.yaml"

    @staticmethod
    def _tree(tmp_path: Path, annotate: dict[str, Any] | str | None) -> Path:
        sample = tmp_path / "NC_007199.1"
        genes = [
            {"locus_tag": tag, "start": start, "end": start + 900, "strand": 1, "origins": []}
            for tag, start in (("AFUA_6G08470", 1000), ("AFUA_6G08480", 2000))
        ]
        dataset = {
            "sample_id": "NC_007199.1",
            "created_at": "2026-10-19T00:00:00Z",
            "bgcs": [{"consolidated_id": "BGC_001_NC_007199.1", "scaffold": "NC_007199.1", "consensus_class": "PKS",
                      "consensus_tier": "Low", "max_start": 1000, "max_end": 2900, "genes": genes, "tool_predictions": [],
                      "mobilome": {"nearest_captain": None}}],
        }
        (sample / "consolidated").mkdir(parents=True)
        (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(dataset), encoding="utf-8")
        if annotate is not None:
            (sample / "bgc_annotate").mkdir()
            text = annotate if isinstance(annotate, str) else json.dumps(annotate)
            (sample / step_reports.BGC_ANNOTATE_REPORT).write_text(text, encoding="utf-8")
        return sample

    def test_the_merge_puts_the_summaries_on_their_genes_and_bgc_and_writes_nothing(self, tmp_path):
        sample = self._tree(tmp_path, report())
        consolidated = sample / step_reports.BGC_MINING_REPORT
        before = consolidated.read_bytes()
        enrichment = pipeline_runner.load_merged_dataset(consolidated)
        assert enrichment.failures == [] and enrichment.warnings == []
        bgc = enrichment.data["bgcs"][0]
        assert bgc["annotation"]["role_counts"]["scaffold_biosynthesis"] == 1
        assert [gene["annotation"]["level"] for gene in bgc["genes"]] == ["E3", "E5"]
        assert consolidated.read_bytes() == before  # BGC Annotate's summaries never rewrite the consolidated report
        # what the web receives validates as the consolidated contract
        assert models.ConsolidatedBGC.model_validate(bgc).genes[0].annotation.role == "scaffold_biosynthesis"

    def test_without_a_report_nothing_is_added(self, tmp_path):
        enrichment = pipeline_runner.load_merged_dataset(self._tree(tmp_path, None) / step_reports.BGC_MINING_REPORT)
        assert "annotation" not in enrichment.data["bgcs"][0] and enrichment.failures == []

    @pytest.mark.parametrize("annotate", ["{ not json", json.dumps({**report(), "status": "no_annotator_run"})])
    def test_a_report_that_breaks_the_contract_is_a_failure_and_merges_nothing(self, tmp_path, annotate):
        enrichment = pipeline_runner.load_merged_dataset(self._tree(tmp_path, annotate) / step_reports.BGC_MINING_REPORT)
        assert len(enrichment.failures) == 1 and "BGC Annotate report" in enrichment.failures[0]
        assert "annotation" not in enrichment.data["bgcs"][0]

    def test_a_summary_the_dataset_does_not_hold_is_a_warning(self, tmp_path):
        data = report()
        data["genes"][1]["locus_tag"] = "AFUA_6G09999"
        data["bgcs"][0]["locus_tags"][1] = "AFUA_6G09999"
        enrichment = pipeline_runner.load_merged_dataset(self._tree(tmp_path, data) / step_reports.BGC_MINING_REPORT)
        assert enrichment.failures == []
        assert len(enrichment.warnings) == 1 and "0 BGC(s) and 1 gene(s)" in enrichment.warnings[0]
        assert "AFUA_6G09999 in BGC_001_NC_007199.1" in enrichment.warnings[0]
        genes = enrichment.data["bgcs"][0]["genes"]
        assert genes[0]["annotation"]["level"] == "E3" and "annotation" not in genes[1]

    def test_the_dataset_records_how_the_run_ended_per_annotator_and_tool(self, tmp_path):
        """T432 (decision 52): the report's tool runs reach the dataset's ``metadata.bgc_annotate`` with the reasons the report
        records, unchanged, so the web names the annotator that failed or was not requested."""
        runs = [
            tool_run(),
            tool_run("eggnog_mapper", tool="eggNOG-mapper", status="failed", tool_version=None, version_source=None,
                     keys_searched=None, keys_with_rows=None, inputs=[], reason="the eggNOG database is not installed"),
            tool_run("cupp", tool="CUPP", status="not_requested", tool_version=None, version_source=None,
                     keys_searched=None, keys_with_rows=None, inputs=[], reason="opt-in, not asked for: funsuite bgc-annotate --cupp"),
            tool_run("annotation_reconcile", tool="funsuite", tool_version="0.1.0", inputs=[]),
        ]
        sample = self._tree(tmp_path, report(tool_runs=runs))
        enrichment = pipeline_runner.load_merged_dataset(sample / step_reports.BGC_MINING_REPORT)
        states = enrichment.data["metadata"][pipeline_runner.BGC_ANNOTATE_STATES_KEY]
        assert pipeline_runner.BGC_ANNOTATE_STATES_KEY == "bgc_annotate"
        assert models.BgcAnnotateStates.model_validate(states).status == "annotated"
        assert [(run["annotator"], run["tool"], run["status"], run["reason"]) for run in states["tool_runs"]] == [
            ("antismash_harvest", "antiSMASH", "done", None),
            ("eggnog_mapper", "eggNOG-mapper", "failed", "the eggNOG database is not installed"),
            ("cupp", "CUPP", "not_requested", "opt-in, not asked for: funsuite bgc-annotate --cupp"),
            ("annotation_reconcile", "funsuite", "done", None),
        ]
        assert states["tool_runs"][0]["tool_version"] == "8.0.4" and states["tool_runs"][0]["keys_searched"] == 2
        assert states["reconciliation_version"] == RECONCILIATION_VERSION and states["not_placed"] is None
        assert set(states) == set(models.BgcAnnotateStates.model_fields)

    def test_the_digest_adds_to_the_datasets_metadata_and_is_absent_without_a_report(self, tmp_path):
        sample = self._tree(tmp_path, report())
        consolidated = sample / step_reports.BGC_MINING_REPORT
        dataset = json.loads(consolidated.read_text(encoding="utf-8"))
        dataset["metadata"] = {"tool_runs": {"antiSMASH_8": {"predictions": 1, "notes": []}}}
        consolidated.write_text(json.dumps(dataset), encoding="utf-8")
        metadata = pipeline_runner.load_merged_dataset(consolidated).data["metadata"]
        assert metadata["tool_runs"] == {"antiSMASH_8": {"predictions": 1, "notes": []}}  # BGC Mining's own record is untouched
        assert "bgc_annotate" in metadata
        bare = pipeline_runner.load_merged_dataset(self._tree(tmp_path / "bare", None) / step_reports.BGC_MINING_REPORT).data
        assert "bgc_annotate" not in (bare.get("metadata") or {})

    def test_the_dataset_carries_the_reports_secretion_record_as_written_and_only_when_it_has_one(self, tmp_path):
        """T505: the page quotes the GPI proxy's calibration and minimum, so the report's own ``metadata.reconciliation.secretion``
        (T481, the record of Af293, trimmed to its keys) reaches ``metadata.reconciliation.secretion`` of the dataset unchanged."""
        secretion = {
            "method": "funsuite-heuristic:classical-secretion",
            "level_hint": "E4",
            "sets_role": False,
            "genes_by_class": {"classical": 68, "sp_retained": 24, "topology_not_assessed": 0, "gpi_not_assessed": 0,
                               "deeploc_extracellular_only": 36, "not_secreted": 938},
            "gpi_proxy": {
                "method": "funsuite-heuristic:gpi-proxy-deeploc-lipid-anchor",
                "minimum_ppv": 0.8,
                "calibration": {"set": "extended", "deeploc_model": "Fast", "deeploc_version": "2.1", "positives": 36, "negatives": 300,
                                "sensitivity": 0.972222, "ppv": 0.824176},
                "genes_by_usability": {"used: the measured PPV 0.82 reaches the minimum 0.80 (gpi_proxy_min_ppv)": 92},
            },
            "localization": {"partial_sequence_min_fraction": 0.5, "partial_sequence_genes": 24, "plastid_only_genes": 0},
        }
        data = report(metadata={"reconciliation": {"secretion": secretion, "ko_evidence": {"not": "copied"}}})
        metadata = pipeline_runner.load_merged_dataset(self._tree(tmp_path, data) / step_reports.BGC_MINING_REPORT).data["metadata"]
        assert pipeline_runner.RECONCILIATION_RECORD_KEY == "reconciliation"
        assert metadata["reconciliation"] == {"secretion": secretion}  # as written, and nothing else of the report's reconciliation record
        # T686: the record of the virulence axis is copied the same way (no gene in it), beside the secretion record and alone
        virulence = {"status": "assessed", "host_context": "plant", "by_association": {"supported": 0, "candidate": 2, "tested_negative": 0, "none": 5, "not_assessed": 0},
                     "release_gate": {"open": False, "missing": ["1", "2"]}, "annotators": {"phibase": {"state": "ran", "not_done": []}}}
        both = report(metadata={"reconciliation": {"secretion": secretion, "virulence": virulence, "ko_evidence": {"not": "copied"}}})
        copied = pipeline_runner.load_merged_dataset(self._tree(tmp_path / "both", both) / step_reports.BGC_MINING_REPORT).data["metadata"]["reconciliation"]
        assert copied == {"secretion": secretion, "virulence": virulence}
        alone = report(metadata={"reconciliation": {"virulence": virulence}})
        assert pipeline_runner.load_merged_dataset(self._tree(tmp_path / "alone", alone) / step_reports.BGC_MINING_REPORT).data["metadata"]["reconciliation"] == {"virulence": virulence}
        bare = pipeline_runner.load_merged_dataset(self._tree(tmp_path / "bare", report()) / step_reports.BGC_MINING_REPORT).data["metadata"]
        assert "reconciliation" not in bare and "bgc_annotate" in bare

    def test_the_dataset_carries_the_names_of_the_families_as_written_and_only_when_the_report_has_them(self, tmp_path):
        """T791: the names of the families the summaries cite (`metadata.reconciliation.family_names`, derived by the runner after reconciliation) reach the dataset unchanged, beside the other records and alone."""
        names = models.FamilyNamesRecord(
            families=[
                models.FamilyNameEntry(id="IPR007087", kind="tf_family", name="Zinc finger, C2H2-type", source="funsuite-heuristic:tf-domain-list", release="110.0", status="deleted"),
                models.FamilyNameEntry(id="PTHR46300:SF2", kind="panther_family", parent="PTHR46300"),
                models.FamilyNameEntry(id="PTHR46300", kind="panther_family", name="P450, PUTATIVE (EUROFUNG)-RELATED-RELATED", source="upstream:InterProScan@6.0.3.0", release="19.0"),
                models.FamilyNameEntry(id="GT", kind="cazy_class", name="Glycosyltransferases", source="cazy.org (CAZy class names)"),
            ]
        ).model_dump(mode="json")
        secretion = {"method": "funsuite-heuristic:classical-secretion", "genes_by_class": {"classical": 1}}
        data = report(metadata={"reconciliation": {"family_names": names, "secretion": secretion, "ko_evidence": {"not": "copied"}}})
        metadata = pipeline_runner.load_merged_dataset(self._tree(tmp_path, data) / step_reports.BGC_MINING_REPORT).data["metadata"]
        assert metadata["reconciliation"] == {"secretion": secretion, "family_names": names}  # as written, beside the other record, and nothing else of the report's reconciliation record
        assert pipeline_runner.FAMILY_NAMES_SUMMARY_KEY == "family_names" and models.FamilyNamesRecord.model_validate(metadata["reconciliation"]["family_names"]).families[0].status == "deleted"
        alone = report(metadata={"reconciliation": {"family_names": names}})
        assert pipeline_runner.load_merged_dataset(self._tree(tmp_path / "alone", alone) / step_reports.BGC_MINING_REPORT).data["metadata"]["reconciliation"] == {"family_names": names}
        older = report(metadata={"reconciliation": {"secretion": secretion}})  # a report written before the card
        assert pipeline_runner.load_merged_dataset(self._tree(tmp_path / "older", older) / step_reports.BGC_MINING_REPORT).data["metadata"]["reconciliation"] == {"secretion": secretion}

    def test_the_dataset_carries_the_go_terms_of_the_genes_as_written_and_only_when_the_report_has_them(self, tmp_path):
        """T792: the GO terms of the genes counted by GO slim and tested (`metadata.reconciliation.go_terms`, derived by the runner after reconciliation) reach the dataset unchanged, beside the other records and alone."""
        parameters = models.GoTermsParameters(alpha=0.05, min_genes=3, slim_subset="goslim_yeast", lowest_listed=6)
        not_assessed = models.GoTermsRecord(status="not_assessed", reason="no annotator that carries GO terms finished in this run", kind="genome", reference_set="cluster_genes", parameters=parameters)
        assessed = models.GoTermsRecord(
            status="assessed",
            kind="starship",
            reference_set="element_genes",
            go_release="2026-08-05",
            sources=["eggnog_mapper"],
            rows=models.GoRowCounts(read={"eggnog_mapper": 3}, not_current=1, tagged=1, used=1),
            genes=4,
            annotated_genes=1,
            parameters=parameters,
            tests=[models.GoGroupTest(group="BGC_001_SSB000001.1", group_kind="cluster", clusters=1, genes=2, annotated=1, terms_tested=0, significant=0)],
            slim=models.GoSlimCounts(subset="goslim_yeast", terms=[models.GoSlimTerm(id="GO:0016787", name="hydrolase activity", namespace="molecular_function", cluster=1, rest=0)]),
        )
        for record in (not_assessed, assessed):
            block = record.model_dump(mode="json")
            names = {"method": "funsuite-heuristic:family-names", "rule_version": "1", "families": []}
            data = report(metadata={"reconciliation": {"go_terms": block, "family_names": names, "ko_evidence": {"not": "copied"}}})
            copied = pipeline_runner.load_merged_dataset(self._tree(tmp_path / record.status, data) / step_reports.BGC_MINING_REPORT).data["metadata"]["reconciliation"]
            assert copied == {"family_names": names, "go_terms": block}  # as written, beside the other record, and nothing else of the report's reconciliation record
            assert models.GoTermsRecord.model_validate(copied["go_terms"]) == record
            alone = report(metadata={"reconciliation": {"go_terms": block}})
            assert pipeline_runner.load_merged_dataset(self._tree(tmp_path / f"{record.status}-alone", alone) / step_reports.BGC_MINING_REPORT).data["metadata"]["reconciliation"] == {"go_terms": block}
        assert pipeline_runner.GO_TERMS_SUMMARY_KEY == "go_terms"
        older = report(metadata={"reconciliation": {"secretion": {"method": "funsuite-heuristic:classical-secretion"}}})  # a report written before the card
        assert "go_terms" not in pipeline_runner.load_merged_dataset(self._tree(tmp_path / "older", older) / step_reports.BGC_MINING_REPORT).data["metadata"]["reconciliation"]

    def test_a_failed_reconciliation_is_a_recorded_state_and_the_dataset_has_no_summary(self, tmp_path):
        runs = [
            tool_run(),
            tool_run("annotation_reconcile", tool="funsuite", tool_version="0.1.0", inputs=[], status="failed",
                     reason="reconciliation failed: ValueError: bad class map"),
        ]
        data = report(tool_runs=runs, reconciliation_version=None, genes=[], bgcs=[])
        enrichment = pipeline_runner.load_merged_dataset(self._tree(tmp_path, data) / step_reports.BGC_MINING_REPORT)
        states = enrichment.data["metadata"]["bgc_annotate"]
        assert "annotation" not in enrichment.data["bgcs"][0] and states["reconciliation_version"] is None
        reconcile = next(run for run in states["tool_runs"] if run["annotator"] == "annotation_reconcile")
        assert reconcile["status"] == "failed" and reconcile["reason"] == "reconciliation failed: ValueError: bad class map"

    def test_a_run_that_ran_no_annotator_records_why_each_was_left_out(self, tmp_path):
        runs = [
            tool_run(status="not_requested", tool_version=None, version_source=None, keys_searched=None, keys_with_rows=None,
                     inputs=[], reason="not in this run's annotator list (tools.bgc_annotate in the config, --annotators on the CLI)"),
            tool_run("annotation_reconcile", tool="funsuite", tool_version="0.1.0", inputs=[]),
        ]
        data = report(status="no_annotator_run", tool_runs=runs,
                      genes=[unknown_gene("AFUA_6G08470", tools_run=[]), unknown_gene(tools_run=[])],
                      bgcs=[bgc_summary(role_counts=counts(models.ANNOTATION_ROLES, unknown=2),
                                        level_counts=counts(models.EVIDENCE_LEVELS, E5=2), unknown_fraction=1.0, tools_run=[])])
        enrichment = pipeline_runner.load_merged_dataset(self._tree(tmp_path, data) / step_reports.BGC_MINING_REPORT)
        states = enrichment.data["metadata"]["bgc_annotate"]
        assert states["status"] == "no_annotator_run"
        assert states["tool_runs"][0]["status"] == "not_requested" and "not in this run's annotator list" in states["tool_runs"][0]["reason"]
        assert enrichment.data["bgcs"][0]["annotation"]["tools_run"] == []

    def test_summaries_the_dataset_does_not_hold_are_counted_in_the_record(self, tmp_path):
        data = report()
        data["genes"][1]["locus_tag"] = "AFUA_6G09999"
        data["bgcs"][0]["locus_tags"][1] = "AFUA_6G09999"
        enrichment = pipeline_runner.load_merged_dataset(self._tree(tmp_path, data) / step_reports.BGC_MINING_REPORT)
        assert enrichment.data["metadata"]["bgc_annotate"]["not_placed"] == {"bgcs": 0, "genes": 1, "first": "AFUA_6G09999 in BGC_001_NC_007199.1"}
        # the warning of the log is unchanged
        assert len(enrichment.warnings) == 1 and "AFUA_6G09999 in BGC_001_NC_007199.1" in enrichment.warnings[0]

    def test_the_digest_is_bounded_and_copies_nothing_else_of_the_report(self):
        parsed = BgcAnnotateReport.model_validate(report())
        states = pipeline_runner.bgc_annotate_states(parsed)
        assert set(models.AnnotationRunState.model_fields) == {"annotator", "tool", "status", "reason", "tool_version", "keys_searched", "keys_with_rows"}
        dumped = json.dumps(states.model_dump(mode="json"))
        for left_out in ("command", "inputs", "databases", "wall_time_s", "genes", "bgcs", "bgc_annotate_warnings", "metadata"):
            assert f'"{left_out}"' not in dumped

    def test_a_gene_two_bgcs_share_gets_its_summary_in_both(self):
        """Spec §1.5: a gene that two overlapping BGCs share is annotated once and reported in each."""
        shared = "AFUA_6G08470"
        data = report(
            genes=[gene_summary(bgc_ids=["BGC_001_NC_007199.1", "BGC_002_NC_007199.1"]), unknown_gene()],
            bgcs=[
                bgc_summary(),
                bgc_summary(bgc_id="BGC_002_NC_007199.1", locus_tags=[shared],
                            role_counts=counts(models.ANNOTATION_ROLES, scaffold_biosynthesis=1),
                            level_counts=counts(models.EVIDENCE_LEVELS, E3=1), unknown_fraction=0.0),
            ],
        )
        parsed = BgcAnnotateReport.model_validate(data)
        bgc_map = {
            bgc_id: {"consolidated_id": bgc_id, "genes": [{"locus_tag": shared}]}
            for bgc_id in ("BGC_001_NC_007199.1", "BGC_002_NC_007199.1")
        }
        bgc_map["BGC_001_NC_007199.1"]["genes"].append({"locus_tag": "AFUA_6G08480"})
        assert pipeline_runner.attach_bgc_annotation(bgc_map, parsed, Path("bgc_annotate.json")) == []
        first, second = (bgc_map[b]["genes"][0]["annotation"] for b in ("BGC_001_NC_007199.1", "BGC_002_NC_007199.1"))
        assert first == second and first["bgc_ids"] == ["BGC_001_NC_007199.1", "BGC_002_NC_007199.1"]
        assert first is not second  # each gene of the dataset holds its own copy
        assert bgc_map["BGC_002_NC_007199.1"]["annotation"]["locus_tags"] == [shared]


# --------------------------------------------------------------------------- a retired feature type (T370)


def tfbs_row_written_before_t370() -> dict[str, Any]:
    """An ``antismash_tfbs`` BGC row as the harvest wrote it before T370 (the shape of T280's NC_007199.1 report)."""
    fields: dict[str, Any] = dict(
        bgc_id="BGC_001_NC_007199.1", bgc_ids=["BGC_001_NC_007199.1"], annotator="antismash_harvest", tool="antiSMASH",
        tool_version="8.0.4", method="upstream:antiSMASH@8.0.4", feature_type="antismash_tfbs", feature_id="DasR(+)",
        feature_label="N-acetylglucosamine dependent repressor", q_start=131871, q_end=131886, score=20.83,
        score_kind="pwm_score", evidence_class="imported_tool_output", level_hint="E5",
        qualifiers={"coord_system": "genome", "species": "Streptomyces coelicolor", "regions": ["region001"],
                    "policy": "P15: a bacterial regulator's PWM; never a role or a level"},
    )
    fields["evidence_id"] = evidence_id_for(
        annotator="antismash_harvest", subject=fields["bgc_id"], feature_type="antismash_tfbs", feature_id="DasR(+)",
        q_start=131871, q_end=131886, tool_version="8.0.4", db_version=None,
    )
    return fields


class TestARetiredFeatureType:
    """T370 (decision 42): antiSMASH's TFBS hits are no longer written (every PWM of its finder is bacterial). The term
    stays in the vocabulary, retired, so a report written before still loads; no annotator writes one again."""

    def test_antismash_tfbs_is_the_one_retired_type_and_the_spec_and_the_dictionary_say_so(self):
        vocab = vocabulary()
        # T689 (decision 79, vocabulary 1.24.0) retired resistance_candidate too: FunARTS is not wrapped and no annotator ever wrote one
        assert {name: entry.retired for name, entry in vocab.feature_types.items() if entry.retired} == {
            "antismash_tfbs": "T370",
            "resistance_candidate": "T689",
        }
        # 1.3.0 retired it (T370); 1.4.0 added cupp_group (T339); 1.5.0 orthology_cazy (T395); 1.6.0 cazy_family_candidate (T399);
        # 1.7.0 ec_prediction and the ec_predictor_hitec annotator (T471)
        # 1.8.0 the kofamscan annotator and kegg_ko_candidate (T492)
        # 1.9.0 er_retention_signal and tm_topology_check (T481)
        # 1.10.0 mibig_entry_similarity (T480; renumbered at merge from 1.11.0); 1.11.0 the flag tm_unchecked (T485; renumbered
        # at merge from 1.12.0); 1.12.0 four review flags (T484); 1.13.0 the flag tm_topology_not_assessed (T501); 1.15.0 the flag transport_role_withheld (T522);
        # a later card moves it on
        assert tuple(int(part) for part in vocab.version.split(".")) >= (1, 13, 0)
        spec_row = next(row for row in _table_rows(_spec_section("### 4.1 Feature types")) if "`antismash_tfbs`" in row[0])
        assert "retired" in spec_row[3].lower() and "vocabulary 1.3.0" in spec_row[3]
        dictionary_row = next(line for line in DICTIONARY.splitlines() if line.startswith("| `antismash_tfbs` |"))
        assert "retired" in dictionary_row.lower() and "vocabulary 1.3.0" in dictionary_row

    def test_a_new_row_of_it_is_refused(self):
        fields = tfbs_row_written_before_t370()
        fields.pop("evidence_id")
        with pytest.raises(ValueError, match="antismash_tfbs was retired by T370"):
            AnnotationEvidence.create(**fields)

    def test_a_report_written_before_still_validates_and_merges(self, tmp_path):
        row = AnnotationEvidence.model_validate(tfbs_row_written_before_t370())
        data = report(bgcs=[bgc_summary(context_rows={row.evidence_id: row.model_dump()})])
        parsed = BgcAnnotateReport.model_validate(data)
        assert parsed.bgcs[0].context_rows[row.evidence_id].feature_type == "antismash_tfbs"
        sample = TestTheSummariesReachTheDataset._tree(tmp_path, json.loads(parsed.model_dump_json()))
        enrichment = pipeline_runner.load_merged_dataset(sample / step_reports.BGC_MINING_REPORT)
        assert enrichment.failures == []
        assert "context_rows" not in enrichment.data["bgcs"][0]["annotation"]  # T350: the dataset carries none, the report keeps them
