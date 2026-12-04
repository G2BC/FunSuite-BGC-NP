"""The reference survey of the self-resistance error rate (``tests/benchmark/resistance_reference_survey.py``, command ``resistance_calibration.py survey``).

Synthetic records only: no installed database, no DIAMOND, no kept run, no network. What is tested: the rule that makes a reference sequence the entry of a candidate gene (a homologue never
counts), the verdict each kind of reference returns (error, confirmation, undetermined) and which it can return at all, the counts and the interval over the genes with a verdict, and that the
command stops loudly, naming what to do, when the work directory, a reference or an output path is wrong.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BENCHMARK = REPO / "tests" / "benchmark"
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources"


@pytest.fixture(scope="module")
def sv():
    sys.path.insert(0, str(BENCHMARK))
    spec = importlib.util.spec_from_file_location("resistance_reference_survey_module", BENCHMARK / "resistance_reference_survey.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def script():
    sys.path.insert(0, str(BENCHMARK))
    spec = importlib.util.spec_from_file_location("resistance_calibration_script_for_survey", BENCHMARK / "resistance_calibration.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def hit(sseqid="E1", pident=100.0, qcov=100.0, scov=100.0, evalue=1e-50, bitscore=500.0, qseqid="g1"):
    return {"qseqid": qseqid, "sseqid": sseqid, "pident": pident, "qcovhsp": qcov, "scovhsp": scov, "evalue": evalue, "bitscore": bitscore}


# --------------------------------------------------------------------------- the entry of this very gene


class TestSameGene:
    @pytest.mark.parametrize(
        ("pident", "qcov", "scov", "expected"),
        [(95.0, 90.0, 90.0, True), (94.9, 100.0, 100.0, False), (100.0, 89.9, 100.0, False), (100.0, 100.0, 89.9, False), (100.0, 100.0, 100.0, True)],
    )
    def test_the_thresholds_are_those_of_measurement_one(self, sv, pident, qcov, scov, expected):
        assert sv.is_same_gene_hit(hit(pident=pident, qcov=qcov, scov=scov)) is expected

    def test_the_thresholds_are_the_ones_measurement_one_uses_to_say_a_curated_protein_is_present(self, sv, script):
        assert (sv.SAME_GENE_IDENTITY, sv.SAME_GENE_COVERAGE) == (script.LOCUS_IDENTITY, script.LOCUS_COVERAGE)

    def test_a_distant_alignment_is_a_homologue_and_a_poor_one_is_nothing(self, sv):
        assert sv.is_homologue_hit(hit(pident=40.0, qcov=60.0, scov=55.0, evalue=1e-8))
        assert not sv.is_homologue_hit(hit(pident=40.0, qcov=49.0, scov=100.0, evalue=1e-8))
        assert not sv.is_homologue_hit(hit(pident=40.0, qcov=100.0, scov=100.0, evalue=1e-3))

    def test_the_species_comes_from_the_taxon_id_and_falls_back_on_the_binomial(self, sv):
        species_of = {10: 100, 11: 100, 20: 200}.get
        assert sv.same_species([11], "Aspergillus nidulans FGSC A4", 100, "aspergillus nidulans", species_of)
        assert not sv.same_species([20], "Aspergillus nidulans", 100, "aspergillus nidulans", species_of)  # a taxon id that resolves decides, whatever the name says
        assert sv.same_species([None], "Aspergillus nidulans (strain FGSC A4)", 100, "aspergillus nidulans", species_of)
        assert sv.same_species([999], "Aspergillus nidulans", 100, "aspergillus nidulans", species_of)  # an id the taxonomy does not know falls back on the name
        assert not sv.same_species([], "Penicillium chrysogenum", 100, "penicillium rubens", species_of)
        assert not sv.same_species([], None, 100, "aspergillus nidulans", species_of)
        assert sv.binomial("Zymoseptoria tritici IPO323") == "zymoseptoria tritici"
        assert sv.binomial("Fusarium") is None

    def test_an_entry_is_the_best_same_species_hit_and_the_rest_are_reported_apart(self, sv):
        rows = [hit("E2", 97.0, 95.0, 96.0, bitscore=400.0), hit("E1", 100.0, bitscore=500.0), hit("X1", 99.0, bitscore=450.0), hit("H1", 45.0, 70.0, 70.0, 1e-9, 90.0)]
        state = sv.entries_of(rows, lambda sseqid: sseqid.startswith("E"), has_paralogue=False)
        assert state["state"] == sv.ENTRY
        assert state["entries"] == ["E1", "E2"]  # by bit score
        assert state["cross_species"] == ["X1"]  # near-identical but another species: never counted
        assert state["homologues"] == 1

    def test_a_candidate_with_a_paralogue_as_close_has_no_entry(self, sv):
        state = sv.entries_of([hit("E1")], lambda _s: True, has_paralogue=True)
        assert state["state"] == sv.AMBIGUOUS
        assert state["entries"] == []
        assert state["ambiguous_entries"] == ["E1"]

    def test_a_homologue_alone_returns_no_entry_and_no_hit_is_none(self, sv):
        assert sv.entries_of([hit("H1", 45.0, 70.0, 70.0, 1e-9)], lambda _s: True, has_paralogue=False)["state"] == sv.HOMOLOGUE_ONLY
        assert sv.entries_of([hit("X1")], lambda _s: False, has_paralogue=False)["state"] == sv.HOMOLOGUE_ONLY  # the same sequence of another species is a homologue here
        assert sv.entries_of([], lambda _s: True, has_paralogue=False)["state"] == sv.NONE


# --------------------------------------------------------------------------- the verdicts


class TestVerdicts:
    def test_mibig_returns_an_error_for_a_pathway_function_and_a_confirmation_for_resistance(self, sv):
        assert sv.mibig_verdict(["Tailoring"]).kind == sv.ERROR
        assert sv.mibig_verdict(["Tailoring"]).subkind == sv.PATHWAY
        assert sv.mibig_verdict(["Scaffold biosynthesis", "Regulation"]).kind == sv.ERROR
        assert sv.mibig_verdict(["Precursor biosynthesis"]).kind == sv.ERROR
        assert sv.mibig_verdict(["Resistance/immunity"]).kind == sv.CONFIRMATION
        assert sv.mibig_verdict(["Tailoring", "Resistance/immunity"]).kind == sv.UNDETERMINED  # it contradicts itself

    def test_mibig_says_nothing_about_a_gene_it_lists_without_a_function_or_with_a_function_that_is_neither(self, sv):
        assert sv.mibig_verdict([]).kind == sv.UNDETERMINED
        assert sv.mibig_verdict(["Regulation"]).kind == sv.UNDETERMINED
        assert sv.mibig_verdict(["Transport"]).kind == sv.UNDETERMINED

    def test_mite_returns_an_error_and_never_a_confirmation(self, sv):
        verdict = sv.mite_verdict({"experimental": True, "mite_reaction": [{"tailoring": ["Methylation"]}]})
        assert (verdict.kind, verdict.subkind, verdict.experimental) == (sv.ERROR, sv.PATHWAY, True)
        assert "Methylation" in verdict.reason

    def test_a_documented_pair_confirms_only_when_an_experiment_shows_it(self, sv):
        assert sv.documented_pair_verdict("experimental_self_resistance").kind == sv.CONFIRMATION
        assert sv.documented_pair_verdict("inferred_from_cluster_content").kind == sv.UNDETERMINED
        assert sv.documented_pair_verdict(None).kind == sv.UNDETERMINED

    CLUSTER = "part of the gene cluster that mediates the biosynthesis of fellutamide B, a mycotoxin that acts as a proteasome inhibitor (PubMed:1)."

    def entry(self, text, *, name="Esterase inpF", genes=("inpF",), ec=("3.1.2.-",), claims=("pathway_membership",)):
        return {"name": name, "function": text, "ec": list(ec), "experimental_claims": list(claims), "source_details": {"gene_names": list(genes)}}

    def test_swissprot_says_error_for_an_enzyme_of_a_biosynthetic_gene_cluster(self, sv):
        verdict = sv.swissprot_verdict(self.entry("Esterase; " + self.CLUSTER))
        assert (verdict.kind, verdict.subkind, verdict.experimental) == (sv.ERROR, sv.PATHWAY, True)
        assert sv.swissprot_verdict(self.entry("Esterase; " + self.CLUSTER, claims=())).experimental is False  # no experiment on the statement

    def test_swissprot_does_not_call_a_member_that_is_no_enzyme_a_pathway_step(self, sv):
        assert sv.swissprot_verdict(self.entry("ABC-type transporter; " + self.CLUSTER, ec=())).kind == sv.UNDETERMINED
        regulator = self.entry("Transcription factor that may participate in the regulation of the gene cluster that mediates the biosynthesis of aurofusarin.", ec=())
        assert sv.swissprot_verdict(regulator).kind == sv.UNDETERMINED
        denied = self.entry("Ankyrin repeat protein; " + self.CLUSTER + " FtmI is unlikely to be involved in the biosynthesis of the pathway intermediates.", ec=())
        assert sv.swissprot_verdict(denied).kind == sv.UNDETERMINED

    def test_swissprot_confirms_a_sentence_that_is_about_this_gene(self, sv):
        mpaf = self.entry(
            "Catalyzes the conversion of IMP to XMP. Part of the gene cluster that mediates the biosynthesis of mycophenolic acid. Does not play a role in the biosynthesis of MPA, but is involved in self resistance to MPA (PubMed:2).",
            name="Inosine-5'-monophosphate dehydrogenase", genes=("mpaF",), ec=("1.1.1.205",),
        )
        assert sv.swissprot_verdict(mpaf).kind == sv.CONFIRMATION
        own = self.entry("Proteasome subunit; " + self.CLUSTER + " The inp cluster-encoded proteasome subunit inpE confers resistance to internally produced fellutamides (PubMed:3).", name="Proteasome subunit beta inpE", genes=("inpE",), ec=("3.4.25.1",))
        assert sv.swissprot_verdict(own).kind == sv.CONFIRMATION

    def test_a_cluster_narrative_does_not_give_every_member_the_resistance_of_one(self, sv):
        """Every entry of a cluster repeats the narrative: the sentence about inpE is no statement about inpF."""
        text = "Esterase; " + self.CLUSTER + " The inp cluster-encoded proteasome subunit inpE confers resistance to internally produced fellutamides (PubMed:3)."
        verdict = sv.swissprot_verdict(self.entry(text))
        assert verdict.kind == sv.ERROR

    def test_a_hedged_sentence_is_a_hypothesis_not_a_confirmation(self, sv):
        text = "ABC-type transporter; " + self.CLUSTER + " FsqE possibly plays a role of self- protection (Probable)."
        assert sv.swissprot_verdict(self.entry(text, name="ABC-type transporter fsqE", genes=("fsqE",), ec=())).kind == sv.UNDETERMINED

    def test_a_generic_function_returns_nothing_because_a_target_copy_and_a_bystander_share_it(self, sv):
        generic = sv.swissprot_verdict(self.entry("Tubulin is the major constituent of microtubules.", name="Tubulin beta chain", genes=(), ec=()))
        assert generic.kind == sv.UNDETERMINED
        assert "bystander" in generic.reason
        primary = sv.swissprot_verdict(self.entry("HMG-CoA reductase; part of the first module of ergosterol biosynthesis pathway.", name="HMG-CoA reductase", genes=(), ec=("1.1.1.34",)))
        assert primary.kind == sv.UNDETERMINED  # a pathway of primary metabolism is not the cluster's pathway
        assert sv.swissprot_verdict(self.entry("")).kind == sv.UNDETERMINED
        assert sv.swissprot_verdict(self.entry("Multidrug efflux pump that confers resistance to azoles.", ec=())).kind == sv.UNDETERMINED  # resistance to what is not the cluster's compound

    def test_two_entries_of_one_gene_that_contradict_each_other_return_nothing(self, sv):
        error = sv.Verdict(sv.ERROR, "e", sv.PATHWAY, True)
        confirmation = sv.Verdict(sv.CONFIRMATION, "c", None, True)
        assert sv.merge_verdicts([error, confirmation]).kind == sv.UNDETERMINED
        assert sv.merge_verdicts([sv.Verdict(sv.UNDETERMINED, "u"), confirmation]).kind == sv.CONFIRMATION
        assert sv.merge_verdicts([sv.Verdict(sv.UNDETERMINED, "u"), sv.Verdict(sv.ERROR, "e", sv.PATHWAY, False), error]).experimental is True
        assert sv.merge_verdicts([]).kind == sv.UNDETERMINED

    def test_phibase_chemistry_phenotypes_are_listed_but_name_no_chemical(self, sv):
        entry = {"interactions": [{"phenotype": "chemistry target: resistance to chemical"}, {"phenotype": "reduced virulence"}, {"phenotype": "chemistry target: sensitivity to chemical"}]}
        assert sv.chemistry_phenotypes(entry) == ["chemistry target: resistance to chemical", "chemistry target: sensitivity to chemical"]

    def test_the_verdicts_each_reference_can_return_at_all(self, sv):
        returns = {name: set(meta["can_return"]) for name, meta in sv.REFERENCES.items()}
        assert returns["mibig"] == {sv.ERROR, sv.CONFIRMATION}
        assert returns["swissprot_fungi"] == {sv.ERROR, sv.CONFIRMATION}
        assert returns["mite"] == {sv.ERROR}
        assert returns["documented_pairs"] == {sv.CONFIRMATION}  # a list of positives holds no negative
        for name in ("funbgcs", "phibase", "tcdb", "external", "orthogonal"):
            assert returns[name] == set(), name
        assert "agreement of two rules of this pipeline" in sv.REFERENCES["orthogonal"]["rule"]
        assert sv.reference_meta("external:card")["title"].endswith("card")


# --------------------------------------------------------------------------- the counts


class TestCounts:
    def test_the_rate_is_over_the_genes_with_a_verdict_and_unbounded_over_none(self, sv):
        seven_of_eight = sv.rate_among_determined(7, 1)
        assert (seven_of_eight["k"], seven_of_eight["n"], seven_of_eight["rate"]) == (7, 8, 0.875)
        assert seven_of_eight["wilson95"][0] < 0.875 < seven_of_eight["wilson95"][1]
        nothing = sv.rate_among_determined(0, 0)
        assert nothing["rate"] is None
        assert nothing["wilson95"] == [0.0, 1.0]

    def test_an_undetermined_gene_is_in_no_denominator(self, sv):
        rows = [
            {"state": sv.ENTRY, "verdict": sv.Verdict(sv.ERROR, "e", sv.PATHWAY, True).as_dict()},
            {"state": sv.ENTRY, "verdict": sv.Verdict(sv.CONFIRMATION, "c", None, False).as_dict()},
            {"state": sv.ENTRY, "verdict": sv.Verdict(sv.UNDETERMINED, "u").as_dict()},
            {"state": sv.HOMOLOGUE_ONLY, "verdict": None},
            {"state": sv.AMBIGUOUS, "verdict": None},
            {"state": sv.NONE, "verdict": None},
        ]
        counts = sv.tally(rows)
        assert (counts["genes"], counts["entries"], counts["ambiguous"], counts["homologue_only"], counts["no_hit"]) == (6, 3, 1, 1, 1)
        assert (counts["error"], counts["confirmation"], counts["undetermined"], counts["determined"]) == (1, 1, 1, 2)
        assert counts["error_pathway"] == 1
        assert counts["determined_experimental"] == 1
        assert counts["error_rate_among_determined"]["n"] == 2

    def test_the_table_counts_the_candidates_and_the_flagged_genes_apart(self, sv):
        def gene(state, kind=None, candidate=True):
            verdict = None if kind is None else sv.Verdict(kind, "r", sv.PATHWAY if kind == sv.ERROR else None, True).as_dict()
            return {"candidate": candidate, "references": {"swissprot_fungi": {"state": state, "verdict": verdict}}}

        genes = {
            "a|1": gene(sv.ENTRY, sv.ERROR),
            "a|2": gene(sv.ENTRY, sv.CONFIRMATION),
            "a|3": gene(sv.NONE),
            "a|4": gene(sv.ENTRY, sv.ERROR, candidate=False),  # searched only because it is a flagged gene
        }
        table = sv.survey_table(genes, ["a|1", "a|4"], ["swissprot_fungi"])["swissprot_fungi"]
        assert table["candidates"]["genes"] == 3
        assert (table["candidates"]["error"], table["candidates"]["confirmation"]) == (1, 1)
        assert table["flagged"]["genes"] == 2
        assert (table["flagged"]["error"], table["flagged"]["confirmation"]) == (2, 0)
        assert table["can_return"] == [sv.ERROR, sv.CONFIRMATION]


# --------------------------------------------------------------------------- the command stops loudly


class TestCommand:
    def arguments(self, tmp_path, **changes):
        base = {"work": tmp_path / "work", "threads": 2, "write_record": False, "json": None, "refhits_dir": None, "phibase_dir": None, "tcdb_dir": None, "external": None, "scratch": None}
        base.update(changes)
        return argparse.Namespace(**base)

    def test_a_work_directory_without_runs_is_refused_with_what_it_should_be(self, script, tmp_path):
        (tmp_path / "work").mkdir()
        with pytest.raises(SystemExit, match=r"holds no runs/"):
            script.cmd_survey(self.arguments(tmp_path))

    def test_a_missing_aligner_or_reference_is_refused_naming_the_command_that_installs_it(self, script, tmp_path, monkeypatch):
        (tmp_path / "work" / "runs").mkdir(parents=True)
        monkeypatch.delenv("FUNSUITE_MIBIG_BLAST_ENV", raising=False)
        with pytest.raises(SystemExit, match=r"FUNSUITE_MIBIG_BLAST_ENV"):
            script.cmd_survey(self.arguments(tmp_path))
        env = tmp_path / "env"
        (env / "bin").mkdir(parents=True)
        (env / "bin" / "diamond").write_text("", encoding="utf-8")
        monkeypatch.setenv("FUNSUITE_MIBIG_BLAST_ENV", str(env))
        monkeypatch.delenv("FUNSUITE_REFHITS_DIR", raising=False)
        with pytest.raises(SystemExit, match=r"refhits.*FUNSUITE_REFHITS_DIR"):
            script.cmd_survey(self.arguments(tmp_path))
        refhits = tmp_path / "refhits"
        refhits.mkdir()
        monkeypatch.delenv("FUNSUITE_PHIBASE_DIR", raising=False)
        with pytest.raises(SystemExit, match=r"funsuite setup --tools phibase"):
            script.cmd_survey(self.arguments(tmp_path, refhits_dir=refhits, tcdb_dir=refhits, phibase_dir=tmp_path / "absent"))

    def test_an_output_inside_the_package_resources_or_the_work_directory_is_refused(self, script, tmp_path, monkeypatch):
        (tmp_path / "work" / "runs").mkdir(parents=True)
        env = tmp_path / "env"
        (env / "bin").mkdir(parents=True)
        (env / "bin" / "diamond").write_text("", encoding="utf-8")
        monkeypatch.setenv("FUNSUITE_MIBIG_BLAST_ENV", str(env))
        directory = tmp_path / "refs"
        directory.mkdir()
        common = {"refhits_dir": directory, "phibase_dir": directory, "tcdb_dir": directory}
        with pytest.raises(SystemExit, match=r"writes no record"):
            script.cmd_survey(self.arguments(tmp_path, json=RESOURCES / "resistance" / "survey.json", **common))
        with pytest.raises(SystemExit, match=r"writes no record"):
            script.cmd_survey(self.arguments(tmp_path, json=tmp_path / "work" / "survey.json", **common))
        with pytest.raises(SystemExit, match=r"only reads"):
            script.cmd_survey(self.arguments(tmp_path, scratch=tmp_path / "work" / "scratch", **common))
        with pytest.raises(SystemExit, match=r"existing FASTA"):
            script.cmd_survey(self.arguments(tmp_path, external=["card=" + str(tmp_path / "absent.faa")], **common))

    def test_the_survey_is_a_command_of_the_script(self, script):
        parser_help = script.cmd_survey.__doc__
        assert parser_help.startswith("``survey --work W")
        assert "writes no record" in parser_help
