"""BGC Annotate and the Starship components (T628, board decision 72, D4 to D7; ``docs/bgc_annotate.md`` §6.2 P5 and P18, §29).

Gene Prediction's Starship components reach BGC Annotate through the consolidated report (``starship_components``, carried like the captain candidates of T621): ``context_ingest`` writes a
``starship_captain`` row for a starfish YR call and a ``starship_family_gene`` row for a gene of one of starfish's other five families, **inside or outside a BGC** (D7: every Gene Prediction
protein is annotated); reconciliation (P5) gives every such gene the role ``starship_machinery`` over any other class; the top rung of P18 names it (D4 to D6) and a disrupted or truncated
component keeps its name and says its state in the gene's summary (D5). The tests build synthetic rows and reports (no tool runs).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import product_names
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.annotator import ProteinInput
from funsuite_bgc_np.bgc_annotate.context_ingest import read_context
from funsuite_bgc_np.consolidation.models import (
    AnnotationEvidence,
    ConsolidatedSampleReport,
    OutsideBgcGene,
    StarfishCaptain,
    StarshipComponent,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_product_name_rungs import ev, gene_of, named, pfam, run  # noqa: E402

FLOOR = TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]


def captain_row(family: str | None = "prometheusFam", source: str = "starfish", gene: str = "G1", **extra: Any) -> AnnotationEvidence:
    """A ``starship_captain`` row as ``context_ingest`` writes it: starfish's YR call (the family is the label) or a Gene Prediction Pfam captain-family call."""
    qualifiers = {"captain_source": source, "captain_family": family if source == "starfish" else None, **extra}
    return ev("context_ingest", "starship_captain", f"captain:{family or 'no_family_hit'}" if source == "starfish" else "captain:pfam:DUF3435", feature_label=family if source == "starfish" else "DUF3435", gene=gene, qualifiers=qualifiers)


def family_row(family: str = "fre", source: str = "starfish", gene: str = "G1", **extra: Any) -> AnnotationEvidence:
    """A ``starship_family_gene`` row: a gene of one of starfish's other five families, called by starfish's profile or by a Pfam entry of the family."""
    return ev("context_ingest", "starship_family_gene", f"{family}:{source}", feature_label=family.upper(), gene=gene, qualifiers={"component_source": source, "component_family": family, **extra})


class TestTheRoleAndTheName:
    def test_a_starfish_captain_is_starship_machinery_named_by_its_family(self):
        gene = gene_of(run([captain_row("prometheusFam")]))
        assert (gene.role, gene.protein_class, gene.level) == ("starship_machinery", "starship_captain", "E3")
        assert (gene.predicted_product, gene.predicted_product_source) == ("Starship captain prometheusFam (tyrosine recombinase)", "funsuite:N0_starship_component")
        assert (gene.product, gene.product_source) == ("Starship captain prometheusFam (tyrosine recombinase)", "funsuite:N0_starship_component")

    def test_a_captain_with_no_family_hit_is_named_without_one(self):
        assert named([captain_row(None)]) == ("Starship captain (tyrosine recombinase)", "N0_starship_component")

    def test_two_captains_each_have_their_own_family_in_the_name(self):
        result = run([captain_row("phoenixFam", gene="G1"), captain_row("prometheusFam", gene="G2")], genes=["G1", "G2"])
        assert gene_of(result, "G1").predicted_product == "Starship captain phoenixFam (tyrosine recombinase)"
        assert gene_of(result, "G2").predicted_product == "Starship captain prometheusFam (tyrosine recombinase)"

    @pytest.mark.parametrize(
        "family,name",
        [
            ("duf3723", "Starship DUF3723 (DUF3723 domain protein)"),
            ("fre", "Starship FRE (ferric reductase)"),
            ("myb", "Starship MYB (Myb DNA-binding protein)"),
            ("nlr", "Starship NLR (NACHT/HET domain protein)"),
            ("plp", "Starship PLP (patatin-like phospholipase)"),
        ],
    )
    def test_a_gene_of_each_of_the_other_five_families_is_starship_machinery_named_in_the_captains_pattern(self, family, name):
        gene = gene_of(run([family_row(family)]))
        assert (gene.role, gene.protein_class, gene.level) == ("starship_machinery", "starship_family_component", "E3")
        assert (gene.predicted_product, gene.predicted_product_source) == (name, "funsuite:N0_starship_component")

    def test_the_role_takes_precedence_over_another_class_and_the_precedence_is_a_recorded_conflict(self):
        gene = gene_of(run([family_row("plp"), pfam("PF00067", start=10, end=450)]))  # a P450 domain beside the family call
        assert gene.role == "starship_machinery" and [c.policy for c in gene.conflicts] == ["P5"]
        assert gene.predicted_product == "Starship PLP (patatin-like phospholipase)"  # N0 is the top rung

    def test_two_sources_on_the_gene_make_the_level_e2_and_one_source_stays_e3(self):
        both = gene_of(run([family_row("fre", "starfish"), family_row("fre", "pfam")]))
        assert both.level == "E2"
        assert gene_of(run([family_row("fre", "starfish")])).level == "E3"
        captains = gene_of(run([captain_row("prometheusFam", "starfish"), captain_row("prometheusFam", "pfam")]))
        assert captains.level == "E2"

    def test_a_pfam_only_captain_family_gene_has_the_role_and_no_captain_name(self):
        gene = gene_of(run([captain_row(source="pfam", domain_coverage=0.8), pfam("PF11917")]))
        assert gene.role == "starship_machinery"
        assert gene.predicted_product_source != "funsuite:N0_starship_component"  # a Pfam call is no captain call (T621); the rungs below name it

    def test_a_gene_with_no_component_row_is_never_named_by_the_rung(self):
        assert named([pfam("PF00067", start=10, end=450)])[1] != "N0_starship_component"

    def test_the_state_of_a_degraded_component_is_in_the_summary_and_never_in_the_name(self):
        reasons = ["called lesion LC027: an in-frame stop at 36086-36088, inside the intron 36048-36197 of G1 (flagged by 12 protein alignments)"]
        gene = gene_of(run([captain_row("prometheusFam", component_id="SC002", component_family="tyr", component_state="disrupted", component_reasons=reasons)]))
        assert gene.predicted_product == "Starship captain prometheusFam (tyrosine recombinase)" and "disrupted" not in gene.predicted_product and "truncated" not in gene.predicted_product
        assert "Starship component tyr (SC002) is disrupted: called lesion LC027" in gene.summary
        intact = gene_of(run([captain_row("prometheusFam", component_id="SC001", component_family="tyr", component_state="intact", component_reasons=["covers 100%"])]))
        assert "Starship component" not in intact.summary  # an intact component says nothing of a state

    def test_a_truncated_family_gene_says_so_once_for_the_component(self):
        gene = gene_of(run([family_row("myb", "starfish", component_id="SC003", component_family="myb", component_state="truncated", component_reasons=["covers 30%"]),
                            family_row("myb", "pfam", component_id="SC003", component_family="myb", component_state="truncated", component_reasons=["covers 30%"])]))
        assert gene.summary.count("is truncated") == 1


class TestACaptainOnAStarshipSequenceIsACaptainNotACandidate:
    """T634 (board decision 74, 2026-11-01): the words follow the run's input. On a Starship sequence (Gene Prediction's output) a starfish YR call is a captain; on a whole genome it stays a
    candidate captain. One input flag (`step_0`), the class map's `label_step_0` and `Resources.captain_words`; only words change."""

    def test_the_class_label_follows_the_input_and_nothing_else_moves(self):
        genome, sequence = rc.load_resources(), rc.load_resources().for_input(True)
        assert genome.klass("starship_captain").label == "candidate Starship captain (tyrosine recombinase)"
        assert sequence.klass("starship_captain").label == "Starship captain (tyrosine recombinase)"
        assert rc.load_resources().for_input(False) is genome, "a genome input is the resources as they are"
        assert [c.label for c in genome.classes if c.id != "starship_captain"] == [c.label for c in sequence.classes if c.id != "starship_captain"]
        assert (genome.class_map_sha256, genome.policies_sha256) == (sequence.class_map_sha256, sequence.policies_sha256)
        assert [(c.id, c.role, c.precedence) for c in genome.classes] == [(c.id, c.role, c.precedence) for c in sequence.classes]
        assert (genome.captain_words.singular, sequence.captain_words.singular) == ("candidate captain", "captain")

    def test_the_summary_and_the_p4_words_say_captain_on_a_starship_sequence_and_candidate_captain_on_a_genome(self):
        from test_annotation_reconcile import assigned_ko, core

        rows = [captain_row("prometheusFam"), *assigned_ko("K01638"), pfam("PF00668", "G2"), core("antiSMASH", "G2")]
        for step_0, said, not_said in ((False, "P4 keeps the candidate captain's role (P5)", "P4 keeps the captain's role"), (True, "P4 keeps the captain's role (P5)", "candidate captain")):
            gene = gene_of(run(rows, genes=["G1", "G2"], step_0=step_0))
            assert gene.role == "starship_machinery" and said in gene.summary and not_said not in gene.summary, (step_0, gene.summary)
            assert ("Class: Starship captain (tyrosine recombinase)" in gene.summary) is step_0
            assert ("Class: candidate Starship captain (tyrosine recombinase)" in gene.summary) is not step_0

    def test_the_precedence_conflict_says_it_in_the_input_s_word(self):
        rows = [captain_row("prometheusFam"), pfam("PF00067", start=10, end=450)]
        genome = gene_of(run(rows))
        sequence = gene_of(run(rows, step_0=True))
        assert [c.policy for c in genome.conflicts] == [c.policy for c in sequence.conflicts] == ["P5"]
        assert genome.conflicts[0].note.startswith("the candidate captain's role starship_machinery takes precedence over")
        assert sequence.conflicts[0].note.startswith("the captain's role starship_machinery takes precedence over")
        assert "candidate" not in sequence.conflicts[0].note
        assert (genome.role, genome.level, genome.protein_class, genome.predicted_product) == (sequence.role, sequence.level, sequence.protein_class, sequence.predicted_product)

    def test_the_helper_decides_from_the_report_s_input_alone(self):
        from funsuite_bgc_np.captain_words import CAPTAIN, CANDIDATE_CAPTAIN, captain_words, reads_step_zero

        assert reads_step_zero({"input_from_step": "gene_prediction"}) is True
        for metadata in (None, {}, {"input_from_step": None}, {"input_from_step": "bgc_mining"}, {"starfish_from_step": "gene_prediction"}, {"gene_prediction": {}}):
            assert reads_step_zero(metadata) is False, metadata
        assert captain_words(True) is CAPTAIN and captain_words(False) is CANDIDATE_CAPTAIN
        assert (CAPTAIN.singular, CAPTAIN.plural, CAPTAIN.possessive) == ("captain", "captains", "captain's")
        assert (CANDIDATE_CAPTAIN.singular, CANDIDATE_CAPTAIN.plural, CANDIDATE_CAPTAIN.possessive) == ("candidate captain", "candidate captains", "candidate captain's")

    def test_the_class_map_documents_the_label_and_the_two_labels_differ_only_by_the_word(self):
        text = (Path(rc.__file__).resolve().parents[1] / "resources" / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
        assert "label_step_0: Starship captain (tyrosine recombinase)" in text
        klass = rc.load_resources().klass("starship_captain")
        assert klass.label.replace("candidate Starship", "Starship") == klass.label_step_0


class TestTheTables:
    def test_the_names_are_a_table_of_data_with_the_users_pattern(self):
        names = product_names.load_rules().starship
        assert names.captain_name("prometheusFam") == "Starship captain prometheusFam (tyrosine recombinase)"
        assert names.captain_name(None) == "Starship captain (tyrosine recombinase)"  # decided by the user on 2026-11-01 (board decision 74; T628 left it open)
        assert [names.family_name(k) for k in ("duf3723", "fre", "myb", "nlr", "plp")] == [
            "Starship DUF3723 (DUF3723 domain protein)", "Starship FRE (ferric reductase)", "Starship MYB (Myb DNA-binding protein)",
            "Starship NLR (NACHT/HET domain protein)", "Starship PLP (patatin-like phospholipase)",
        ]
        assert names.family_name("tyr") is None and names.curation_status == "decided"
        assert product_names.RUNGS[0] == "N0_starship_component" and rc.load_resources().product_policy.rungs[0][0] == "N0_starship_component"

    def test_every_name_passes_the_hard_qc_of_the_cleaning_rules(self):
        rules = product_names.load_rules()
        for name in rules.starship.names():
            assert ":" not in name and name.count("(") == name.count(")") == 1 and name == name.strip()

    def test_the_vocabulary_and_the_policy_name_the_six_families(self):
        vocab = vocabulary()
        assert "starship_family_gene" in vocab.feature_types and "starship_machinery" in vocab.roles
        res = rc.load_resources()
        assert res.policy("P5")["feature_types"] == ["starship_captain", "starship_family_gene"]
        assert [k.id for k in res.classes if k.role == "starship_machinery"] == ["starship_captain", "starship_family_component"]


# ---- context_ingest

SEQ = "MKVLAAGIVGLLATMKVLAAGIVGLLAT"


def component(family: str, tag: str | None, state: str = "intact", **kw: Any) -> StarshipComponent:
    profiles = kw.pop("profiles", [{"source": "starfish", "name": f"{family}.hmm", "bitscore": 50.0, "evalue": 1e-9, "hits": 1, "method": "upstream:starfish@1.1.0"}])
    data = {
        "component_id": kw.pop("component_id", "SC001"), "family": family, "contig": "S1", "locus_id": "FL001", "start": 100, "end": 900, "strand": 1, "locus_tag": tag,
        "gene_start": 100 if tag else None, "gene_end": 900 if tag else None, "profiles": profiles, "domain_coverage": kw.pop("coverage", 0.9 if tag else None),
        "coverage_profile": "x", "coverage_floor": FLOOR, "captain_call": "called" if family == "tyr" else "not_applicable", "captain_family": "prometheusFam" if family == "tyr" else None,
        "state": state if tag else "remnant", "state_reasons": kw.pop("reasons", ["covers 90%"]), "lesions": kw.pop("lesions", []), "lesions_assessed": True,
    }
    if state == "disrupted" and tag:
        data["lesions"] = [{"call": "LC027", "signal": "internal_stop", "start": 480, "end": 482, "where": "intron", "intron_start": 401, "intron_end": 550, "alignments": 12}]
    return StarshipComponent.model_validate(data)


def captain_call(tag: str, family: str | None = "prometheusFam") -> StarfishCaptain:
    return StarfishCaptain(
        gene_id=tag, contig="S1", start=100, end=900, strand=1, neighbourhood_id="s00001", neighbourhood_start=1, neighbourhood_end=4000, gene_origin="existing", captain_family=family,
        family_evalue=1e-30, family_bitscore=100.0, method="upstream:starfish@1.1.0",
    )


def outside_gene(tag: str) -> OutsideBgcGene:
    return OutsideBgcGene(locus_tag=tag, start=100, end=900, strand=1, scaffold="S1")


def reading(components: list[StarshipComponent] | None, *, captains=(), outside=("T1",), candidates=()):
    report = ConsolidatedSampleReport(
        sample_id="S", created_at="now", genes_outside_bgcs=[outside_gene(t) for t in outside], starfish_captains=list(captains), starship_components=components,
        starship_captain_candidates=list(candidates), metadata={"starfish_from_step": "gene_prediction"},
    )
    proteins = {f"key{n}": ProteinInput(f"key{n}", SEQ, (tag,)) for n, tag in enumerate(outside)}
    return read_context(report, proteins), {tag: f"key{n}" for n, tag in enumerate(outside)}


def rows_of(result, key: str, feature_type: str) -> list[dict[str, Any]]:
    return [row for row in result.gene_rows.get(key, []) if row["feature_type"] == feature_type]


class TestContextIngestReadsTheComponents:
    def test_a_captain_on_a_gene_outside_every_bgc_gets_its_row_with_the_component_state(self):
        result, keys = reading([component("tyr", "T1", "disrupted", component_id="SC002")], captains=[captain_call("T1")])
        (row,) = rows_of(result, keys["T1"], "starship_captain")
        assert (row["feature_id"], row["feature_label"], row["level_hint"], row["qualifiers"]["captain_source"]) == ("captain:prometheusFam", "prometheusFam", "E3", "starfish")
        assert (row["qualifiers"]["component_id"], row["qualifiers"]["component_state"], row["qualifiers"]["component_lesions"]) == ("SC002", "disrupted", ["LC027"])
        summary = result.summary["starfish"]
        assert summary["captains_on_genes_outside_bgcs"] == ["T1"] and summary["captains_outside_every_bgc"] == []

    def test_a_captain_on_no_gene_of_the_scope_still_has_no_row(self):
        result, keys = reading([], captains=[captain_call("ELSEWHERE")])
        assert rows_of(result, keys["T1"], "starship_captain") == [] and result.summary["starfish"]["captains_outside_every_bgc"] == ["ELSEWHERE"]

    def test_a_report_with_no_components_writes_the_captain_row_as_before(self):
        result, keys = reading(None, captains=[captain_call("T1")])
        (row,) = rows_of(result, keys["T1"], "starship_captain")
        assert not any(name.startswith("component_") for name in row["qualifiers"])

    def test_a_gene_of_another_family_gets_a_row_for_a_starfish_profile_and_none_for_a_remnant(self):
        result, keys = reading([component("fre", "T1"), component("myb", None, component_id="SC002")])
        (row,) = rows_of(result, keys["T1"], "starship_family_gene")
        assert (row["feature_id"], row["level_hint"], row["qualifiers"]["component_source"], row["qualifiers"]["component_family"], row["qualifiers"]["component_state"]) == ("fre:starfish", "E3", "starfish", "fre", "intact")
        assert result.summary["starfish"]["starship_family_genes"] == {"fre": ["T1"]}

    @pytest.mark.parametrize("coverage,rows_expected", [(0.82, 1), (0.30, 0)])
    def test_a_pfam_only_call_of_another_family_gives_a_row_only_at_the_coverage_floor(self, coverage, rows_expected):
        pfam_only = [{"source": "pfam", "name": "Ferric_reduct", "accession": "PF01794.26", "bitscore": 60.0, "evalue": 1e-12, "hits": 1, "method": "upstream:pyhmmer@0.11.0"}]
        result, keys = reading([component("fre", "T1", profiles=pfam_only, coverage=coverage)])
        rows = rows_of(result, keys["T1"], "starship_family_gene")
        assert len(rows) == rows_expected
        if rows:
            assert rows[0]["qualifiers"]["component_source"] == "pfam" and rows[0]["qualifiers"]["domain_coverage_floor"] == FLOOR
        else:
            assert result.summary["starfish"]["starship_family_genes_below_coverage_floor"]["genes"] == ["T1"]

    def test_both_sources_are_two_rows_and_a_tyr_component_never_makes_a_family_row(self):
        both = [
            {"source": "starfish", "name": "duf3723.hmm", "bitscore": 50.0, "evalue": 1e-9, "hits": 1, "method": "upstream:starfish@1.1.0"},
            {"source": "pfam", "name": "DUF3723", "accession": "PF12520.15", "bitscore": 60.0, "evalue": 1e-12, "hits": 1, "method": "upstream:pyhmmer@0.11.0"},
        ]
        result, keys = reading([component("duf3723", "T1", profiles=both), component("tyr", "T1", component_id="SC002")])
        assert sorted(row["feature_id"] for row in rows_of(result, keys["T1"], "starship_family_gene")) == ["duf3723:pfam", "duf3723:starfish"]
