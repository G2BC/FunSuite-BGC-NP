"""starfish's six gene families in Gene Prediction and BGC Mining's skip of starfish (T569, ``docs/gene_prediction.md`` §4.9).

Gene Prediction runs one upstream ``starfish annotate`` per family on its one sequence (``funsuite gene-prediction --starfish``), names the candidate captains on its
own genes with BGC Mining's search and parser, and BGC Mining then skips starfish and reads that run. The unit tier runs no tool: ``tests/starfish_step0_testkit.py``
answers the chain with the files the real tool writes. The Gene Prediction trees are made by the step's own writer (``finish_step``) on a synthetic sequence.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import mining
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import (
    STARFISH_FAMILY_KEYS,
    GenePredictionMember,
    GenePredictionReport,
    GenePredictorRun,
    StarfishCaptain,
)
from funsuite_bgc_np.consolidation.parsers.starfish import STARFISH_MANIFEST, StarfishParser, select_family_hits
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import STRATEGY_TOOLS
from funsuite_bgc_np.gene_prediction.hand_off import STARFISH_FROM_STEP, resolve_hand_off, starfish_hand_off
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.starfish_families import (
    FAMILY_BY_KEY,
    LOCI_COLUMNS,
    LOCI_TSV,
    STARFISH_FAMILIES,
    FamilyLocusRaw,
    KeptModel,
    link_loci_to_models,
    parse_family_loci,
    read_captains,
    run_starfish_families,
)
from funsuite_bgc_np.gene_prediction.step import finish_step
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_tools import required_tools_for_step
from funsuite_bgc_np.starfish import (
    STARFISH_ALL_ASSET_SHA256,
    STARFISH_ALL_ASSETS,
    STARFISH_ASSET_SHA256,
    STARFISH_FAMILY_ASSET_SHA256,
    REQUIRED_STARFISH_ASSETS,
    StarfishTool,
    check_starfish_assets,
    verify_starfish_dependencies,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from starfish_step0_testkit import FakeStarfish, Found, starfish_chain  # noqa: E402
from test_bgc_mining_from_gene_prediction import Step0, sha256  # noqa: E402
from test_gene_prediction_outputs import LABELS  # noqa: E402

# With Gene Prediction CoreFinder always runs (T614): the BGC-Finder process is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("corefinder_stand_in")

SAMPLE = "Sample1"


def limit() -> TimeLimit:
    return TimeLimit.start("starfish", None, tool="starfish (test)")


class StarfishStep0(Step0):
    """The Gene Prediction of ``Step0`` with starfish asked for: the family finder runs on the sequence (phase 1) and ``finish_step`` runs the captain calls (phase 2)
    on the genes it keeps. ``found`` makes the loci from the genes (a function of the candidates), so a locus can lie on a kept gene or between them."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch, fake: FakeStarfish | None = None, found=None, **kwargs) -> None:
        self.monkeypatch = monkeypatch
        self.fake = fake or FakeStarfish()
        self.found_for = found
        self.root = root
        self.starfish_families = None
        super().__init__(root, **kwargs)

    def write(self, candidates, *, state: str = "answered"):
        guard = check_single_sequence_input(self.input_dir, 1_192_580)
        assert guard.accepted, guard.messages()
        if self.found_for is not None:
            self.fake.found = self.found_for(candidates)
        run = GenePredictorRun(
            tool="geneml", label="geneML", role="predictor", state="answered", required=True, method="upstream:geneml@1.3.2", version="1.3.2", genes_called=len(candidates)
        )
        with starfish_chain(self.fake, self.root / "starfish_assets", self.monkeypatch):
            self.starfish_families = run_starfish_families(guard, self.directory, cpus=2, limit=limit())
            return finish_step(
                guard,
                self.directory,
                sample_id=self.sample,
                strategy="geneml",
                members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
                runs=[run],
                candidates=candidates,
                labels=LABELS,
                starfish=self.starfish_families,
            )

    def report_model(self) -> GenePredictionReport:
        return GenePredictionReport.model_validate_json(self.report.read_text(encoding="utf-8"))


def loci_of(candidates, *, captain_between: bool = False) -> dict[str, list[Found]]:
    """Where the fake starfish finds each family: a YR locus on the first kept gene (or, ``captain_between``, in the gap between the two genes, where no model lies), an
    NLR locus on the second gene's strand-opposite side (no kept model overlaps it on its strand), and a DUF3723 locus on the second gene."""
    first, second = sorted(candidates, key=lambda c: c.start)
    yr = Found(first.start, first.end, "+" if first.strand == 1 else "-", profile="hephaestusFam", evalue=2e-50, score=140.0)
    if captain_between:
        yr = Found(first.end + 100, first.end + 400, "+", profile="prometheusFam", evalue=3e-9, score=40.0, protein="MQQQQRRRRSSSS")
    return {
        "tyr": [yr],
        "duf3723": [Found(second.start, second.end, "+" if second.strand == 1 else "-", profile="DUF3723", evalue=1e-12, score=44.0)],
        "nlr": [Found(second.start, second.end, "-" if second.strand == 1 else "+", profile="NACHT", evalue=5e-6, score=22.0)],
    }


# --------------------------------------------------------------------------------------------------------------------
# The families and the assets


class TestTheSixFamilies:
    def test_starfish_has_six_families_each_with_a_profile_and_references_pinned_by_sha256(self):
        assert tuple(family.key for family in STARFISH_FAMILIES) == STARFISH_FAMILY_KEYS == ("tyr", "duf3723", "fre", "myb", "nlr", "plp")
        assert [family.key for family in STARFISH_FAMILIES if family.captain] == ["tyr"]
        files = {name for family in STARFISH_FAMILIES for name in (family.profile_file, family.protein_file)}
        assert files == set(STARFISH_ALL_ASSETS) == set(STARFISH_ALL_ASSET_SHA256)  # nothing a family reads is unpinned, and nothing pinned is unread
        assert set(REQUIRED_STARFISH_ASSETS) == {FAMILY_BY_KEY["tyr"].profile_file, FAMILY_BY_KEY["tyr"].protein_file}  # BGC Mining still reads the YR pair alone
        assert set(STARFISH_ASSET_SHA256) | set(STARFISH_FAMILY_ASSET_SHA256) == set(STARFISH_ALL_ASSET_SHA256)
        assert all(len(digest) == 64 for digest in STARFISH_ALL_ASSET_SHA256.values())

    def test_step_1_needs_the_yr_pair_and_step_0_every_pinned_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(tmp_path))
        (tmp_path / "db").mkdir()
        for name in REQUIRED_STARFISH_ASSETS:
            (tmp_path / "db" / name).write_text("x")
        assert check_starfish_assets() is True and check_starfish_assets(families=True) is False
        with pytest.raises(RuntimeError, match="duf3723.hmm") as caught:
            verify_starfish_dependencies(families=True)
        assert "funsuite setup" in str(caught.value) and "Rule: All downloads and configurations must occur during installation" in str(caught.value)

    def test_a_step_0_run_always_asks_for_the_starfish_tool(self):
        # T628 (board decision 72, D1): starfish always runs with Gene Prediction, so a run that names a strategy verifies it; only a run that names none (--check-input) and the standalone
        # single-predictor commands (which run no step and pass starfish=False) leave it out
        assert required_tools_for_step("gene_prediction", strategy="geneml") == ["geneml", "starfish"]
        assert required_tools_for_step("gene_prediction", strategy="geneml", starfish=True) == ["geneml", "starfish"]
        assert required_tools_for_step("gene_prediction", strategy="geneml", starfish=False) == ["geneml"]
        assert required_tools_for_step("gene_prediction") == []
        assert all("starfish" not in tools for tools in STRATEGY_TOOLS.values())  # a family finder, never a predictor: no strategy lists it among its predictors

    def test_the_command_has_the_option_off_by_default(self):
        parser = build_parser()
        assert parser.parse_args(["gene-prediction", "x", "--output-dir", "o"]).starfish is False
        assert parser.parse_args(["gene-prediction", "x", "--output-dir", "o", "--starfish"]).starfish is True

    def test_the_only_number_step_0_owns_is_in_the_table_and_the_policy_version_moved(self):
        assert TOOL_DEFAULTS["gene_prediction"]["starfish_captain_link"] == {"min_overlap_bp": 1}
        major, minor, _patch = (int(part) for part in TOOL_DEFAULTS["gene_prediction"]["policy_version"].split("."))
        assert (major, minor) >= (1, 8)


# --------------------------------------------------------------------------------------------------------------------
# Phase 1: the family loci


class TestFamilyLoci:
    def test_one_annotate_per_family_each_in_its_own_directory_without_g_and_never_consolidate(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        annotates = step.fake.steps("annotate")
        assert [cmd[cmd.index("-i") + 1] for cmd in annotates] == list(STARFISH_FAMILY_KEYS)
        assert all("-g" not in cmd for cmd in annotates)  # no input gene models yet
        outdirs = [cmd[cmd.index("-o") + 1] for cmd in annotates]
        # annotate reads <outdir>/metaeukData/<genome>.fas as "MetaEuk already ran" (main/annotate:101): a shared directory re-uses the first family's output
        assert outdirs[0] == "geneFinder/" and len(set(outdirs)) == 6
        assert outdirs[1:] == [f"families/{family.key}/" for family in STARFISH_FAMILIES[1:]]
        assert step.fake.steps("consolidate") == []
        for cmd in annotates:
            family = FAMILY_BY_KEY[cmd[cmd.index("-i") + 1]]
            assert cmd[cmd.index("-p") + 1].endswith(family.profile_file) and cmd[cmd.index("-P") + 1].endswith(family.protein_file)

    def test_the_loci_carry_the_profile_and_values_of_the_family_hmmsearch_chosen_by_steps_1_parser(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        loci = {locus.family: locus for locus in step.starfish_families.loci}
        assert set(loci) == {"tyr", "duf3723", "nlr"}
        yr = loci["tyr"]
        assert (yr.profile, yr.evalue, yr.bitscore, yr.strand) == ("hephaestusFam", 2e-50, 140.0, 1)
        assert yr.starfish_gene.endswith("_tyr1") and yr.protein
        assert (loci["nlr"].profile, loci["duf3723"].profile) == ("NACHT", "DUF3723")
        report = step.report_model()
        assert report.starfish.families == {"tyr": 1, "duf3723": 1, "fre": 0, "myb": 0, "nlr": 1, "plp": 0}
        assert [(locus.family, locus.profile) for locus in report.starfish.loci] == [(l.family, l.profile) for l in step.starfish_families.loci]

    def test_a_family_with_no_gene_is_a_valid_answer_not_a_failure(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=lambda c: {})
        families = step.starfish_families
        assert families.answered and families.loci == () and set(families.states.values()) == {"none"}
        report = step.report_model()
        assert report.step_status.level == "complete"
        assert report.starfish.captains == 0 and report.starfish_captains == [] and sum(report.starfish.families.values()) == 0
        manifest = json.loads((step.directory / "starfish" / STARFISH_MANIFEST).read_text(encoding="utf-8"))
        assert manifest["candidate_captains"] == 0 and manifest["outputs"]["ids"] is None
        assert {item["step"] for item in manifest["skipped"]} >= {"sketch", "hmmsearch"}

    def test_the_loci_table_lists_every_locus_and_the_kept_models_it_lies_on(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        lines = (step.directory / LOCI_TSV).read_text(encoding="utf-8").splitlines()
        assert lines[0].split("\t") == list(LOCI_COLUMNS)
        rows = [dict(zip(LOCI_COLUMNS, line.split("\t"), strict=False)) for line in lines[1:]]
        assert [row["family"] for row in rows] == [locus.family for locus in step.report_model().starfish.loci]
        tags = {gene.locus_tag for gene in step.report_model().genes}
        for row in rows:
            assert (row["link"] == "kept_model") == bool(row["models"]) and set(filter(None, row["models"].split(","))) <= tags

    def test_a_failed_annotate_is_a_failed_run_the_step_survives_degraded(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, fake=FakeStarfish(fail="annotate"), found=loci_of)
        report = step.report_model()
        run = next(run for run in report.predictors if run.tool == "starfish")
        assert run.state == "failed" and "starfish annotate failed" in run.reasons[0].reason and run.role == "family_finder"
        assert report.starfish is None and report.starfish_captains == []
        assert report.step_status.level == "degraded"  # starfish is never required
        assert len(report.genes) == 2  # the genes are the predictor's, unaffected
        assert step.genbank.is_file()

    def test_missing_assets_are_a_failed_run_naming_funsuite_setup(self, tmp_path, monkeypatch):
        guard = check_single_sequence_input(Step0(tmp_path).input_dir, 1_192_580)
        monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(tmp_path / "nothing"))
        result = run_starfish_families(guard, tmp_path / "out", cpus=1, limit=limit())
        assert not result.answered and result.run.state == "failed"
        assert "funsuite setup" in result.reason

    def test_a_timeout_is_a_failed_run(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.reporting import ToolTimeoutError

        class Timeout(FakeStarfish):
            def __call__(self, cmd, **kwargs):
                if not kwargs.get("capture_output") and str(cmd[1]) == "annotate":
                    raise ToolTimeoutError(limit(), cmd)
                return super().__call__(cmd, **kwargs)

        guard = check_single_sequence_input(Step0(tmp_path).input_dir, 1_192_580)
        with starfish_chain(Timeout(), tmp_path / "assets", monkeypatch):
            result = run_starfish_families(guard, tmp_path / "out", cpus=1, limit=limit())
        assert result.run.state == "failed" and "did not finish within its time limit" in result.reason


class TestParsingTheFamilyFiles:
    def test_a_model_without_a_row_in_the_profile_table_keeps_a_null_profile(self, tmp_path):
        gene_finder = tmp_path / "geneFinder"
        gene_finder.mkdir()
        (gene_finder / "G_nlr.filt.gff").write_text("G_c\tMetaEuk\tmRNA\t10\t90\t55\t-\t.\tTarget_ID=r;Name=G_nlr1\n")
        (gene_finder / "G_nlr.filt.fas").write_text(">G_nlr1\nMAAA\n")
        (gene_finder / "G_nlr.filt.old2new.ids").write_text("ref|G_c|-|9|89\tG_nlr1\n")
        (gene_finder / "G_nlr.hmmout").write_text("# tblout\n# [ok]\n")
        (locus,) = parse_family_loci(FAMILY_BY_KEY["nlr"], gene_finder, "G_nlr", {"G_c": "contig1"})
        assert (locus.contig, locus.start, locus.end, locus.strand, locus.profile, locus.protein, locus.metaeuk_bitscore) == ("contig1", 10, 90, -1, None, "MAAA", 55.0)

    def test_a_strand_that_is_not_plus_or_minus_is_refused(self, tmp_path):
        gene_finder = tmp_path / "geneFinder"
        gene_finder.mkdir()
        (gene_finder / "G_fre.filt.gff").write_text("G_c\tMetaEuk\tmRNA\t10\t90\t55\t.\t.\tName=G_fre1\n")
        for name in ("filt.fas", "filt.old2new.ids", "hmmout"):
            (gene_finder / f"G_fre.{name}").write_text("")
        with pytest.raises(ValueError, match="not '\\+' or '-'"):
            parse_family_loci(FAMILY_BY_KEY["fre"], gene_finder, "G_fre", {})


class TestTheLinkToTheKeptModels:
    def locus(self, start, end, strand=1):
        return FamilyLocusRaw("tyr", f"g_tyr_{start}", "c", start, end, strand, None, None, None, None, "MK")

    def model(self, tag, start, end, strand=1):
        return KeptModel(tag, start, end, strand, "MKVL")

    def test_a_kept_model_that_overlaps_on_the_loci_strand_is_its_gene_the_largest_overlap_first(self):
        links = link_loci_to_models(
            [self.locus(100, 300)],
            [self.model("A", 290, 500), self.model("B", 150, 280), self.model("C", 120, 250, strand=-1)],
        )
        assert links[0].models == ("B", "A") and links[0].model == "B" and links[0].overlaps == (131, 11)  # C is on the other strand

    def test_no_kept_model_on_the_strand_is_an_empty_locus(self):
        (link,) = link_loci_to_models([self.locus(100, 300)], [self.model("A", 100, 300, strand=-1), self.model("B", 301, 400)])
        assert link.models == () and link.model is None  # touching is not overlapping; the other strand is another gene

    def test_equal_overlaps_go_to_the_lowest_start_then_the_lowest_tag(self):
        (link,) = link_loci_to_models([self.locus(100, 199)], [self.model("Z", 100, 149), self.model("Y", 150, 199), self.model("X", 100, 149)])
        assert link.models[:2] == ("X", "Z") and link.models[2] == "Y"

    def test_the_floor_is_the_one_in_the_table(self):
        (link,) = link_loci_to_models([self.locus(100, 110)], [self.model("A", 110, 200)])
        assert link.models == ("A",)  # one base overlaps and TOOL_DEFAULTS says 1
        (link,) = link_loci_to_models([self.locus(100, 110)], [self.model("A", 110, 200)], min_overlap_bp=2)
        assert link.models == ()


# --------------------------------------------------------------------------------------------------------------------
# Phase 2: the captain calls on Gene Prediction's genes


class TestCaptains:
    def test_a_yr_locus_on_a_kept_gene_is_that_gene_with_step_1s_family(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        report = step.report_model()
        tags = sorted(gene.locus_tag for gene in report.genes)
        (captain,) = report.starfish_captains
        assert captain.gene_id == tags[0] == "SSB000001.1_g00010"  # the first kept gene's own locus tag
        assert (captain.gene_origin, captain.captain_family, captain.family_evalue, captain.family_bitscore) == ("existing", "prometheusFam", 1e-30, 100.0)
        gene = next(gene for gene in report.genes if gene.locus_tag == captain.gene_id)
        assert (captain.start, captain.end) == (gene.start, gene.end)  # Gene Prediction's own coordinates, not MetaEuk's
        assert captain.method == "upstream:starfish@1.1.0" and captain.scope == "single-genome" and captain.boundaries is None

    def test_a_yr_locus_no_kept_model_overlaps_is_starfishs_own_protein_and_never_a_gene(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=lambda c: loci_of(c, captain_between=True))
        report = step.report_model()
        (captain,) = report.starfish_captains
        locus = next(locus for locus in report.starfish.loci if locus.family == "tyr")
        assert (captain.gene_origin, captain.gene_id) == ("predicted", "tyr1") and locus.link == "no_kept_model" and locus.models == []
        assert (captain.start, captain.end) == (locus.start, locus.end)
        assert all(gene.end < captain.start or gene.start > captain.end for gene in report.genes)  # no Gene Prediction gene lies there
        # nothing of starfish's was written as a gene: the GenBank holds the two kept genes and no more
        genbank = step.genbank.read_text(encoding="utf-8")
        assert genbank.count("/locus_tag") == 3 * len(report.genes) and "MetaEuk" not in genbank
        assert genbank.count(" CDS ") == len(report.genes)  # the YR call is registered as an uncurated domain feature (T570), never as a gene
        assert genbank.count(" misc_feature ") == 1 and "starfish YR call" in genbank and "uncurated" in genbank
        # the captain's protein is starfish's: it was searched
        assert "MQQQQRRRRSSSS" in (step.directory / "starfish" / "geneFinder" / f"{report.starfish.genome_id}_tyr.filt_intersect.fas").read_text(encoding="utf-8")
        assert captain.captain_family == "prometheusFam"  # the family search ran on starfish's protein

    def test_the_captain_family_is_what_steps_1_parser_picks_from_the_family_table(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        report = step.report_model()
        run = step.directory / "starfish"
        table = next((run / "geneFinder").glob("*_tyr_vs_YRsuperfams.out"))
        with open(table, encoding="utf-8") as handle:
            best = select_family_hits(handle)
        (hit,) = best.values()
        (captain,) = report.starfish_captains
        assert (hit.profile, hit.evalue, hit.bitscore) == (captain.captain_family, captain.family_evalue, captain.family_bitscore)
        assert hit.profile == "prometheusFam"  # the worse hit written first is not chosen
        # the family search is BGC Mining's: its command and options
        (search,) = step.fake.steps("hmmsearch")
        assert search[1:6] == ["--noali", "--notextw", "-E", "0.001", "--max"] and search[search.index("--tblout") + 1].endswith("_tyr_vs_YRsuperfams.out")
        assert search[-2].endswith("YRsuperfams.p1-512.hmm")

    def test_step_0_and_step_1_read_the_same_captain_with_the_same_parser(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        report = step.report_model()
        run = step.directory / "starfish"
        by_step_1_parser = [StarfishCaptain.model_validate(c.model_dump()) for c in StarfishParser().parse_candidate_captains(run, SAMPLE, {"SSB000001.1"})]
        assert by_step_1_parser == report.starfish_captains == read_captains(run, SAMPLE, {"SSB000001.1"})
        assert StarfishParser().can_parse(run)  # the layout of a BGC Mining run, one manifest of scope single-genome

    def test_sketch_is_asked_for_the_captains_with_step_1s_merge_distance(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.starfish import STARFISH_DEFAULT_SKETCH_MERGE_BP

        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        (sketch,) = step.fake.steps("sketch")
        assert sketch[sketch.index("-m") + 1] == str(STARFISH_DEFAULT_SKETCH_MERGE_BP) == str(step.report_model().starfish.sketch_merge_bp)
        assert sketch[sketch.index("-q") + 1].endswith(".filt_intersect.ids") and sketch[sketch.index("-g") + 1] == "input/ome2step0GFF.txt"

    def test_the_gff_given_to_sketch_is_step_0s_models_and_the_empty_loci_yr_model(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=lambda c: loci_of(c, captain_between=True))
        report = step.report_model()
        gff = next((step.directory / "starfish" / "input").glob("*.gff3")).read_text(encoding="utf-8")
        rows = [line.split("\t") for line in gff.splitlines() if line and not line.startswith("#")]
        names = [row[8] for row in rows]
        assert sum(1 for row in rows if row[1] == "input-annotation") == len(report.genes)  # one mRNA per kept gene
        assert sum(1 for row in rows if row[1] == "MetaEuk") == 1 and any("Name=" in name and "_tyr1" in name for name in names)
        starts = [int(row[3]) for row in rows]
        assert starts == sorted(starts)

    def test_a_failing_sketch_turns_the_starfish_run_into_a_failed_one_and_drops_the_block(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, fake=FakeStarfish(fail="sketch"), found=loci_of)
        report = step.report_model()
        run = next(run for run in report.predictors if run.tool == "starfish")
        assert run.state == "failed" and "captain calls failed" in run.reasons[0].reason
        assert report.starfish is None and report.starfish_captains == [] and report.step_status.level == "degraded"
        assert len(report.genes) == 2

    def test_a_run_without_the_option_records_no_starfish_and_removes_an_earlier_runs_files(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        assert (step.directory / "starfish").is_dir() and (step.directory / LOCI_TSV).is_file()
        guard = check_single_sequence_input(step.input_dir, 1_192_580)
        outcome = finish_step(
            guard,
            step.directory,
            sample_id=SAMPLE,
            strategy="geneml",
            members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
            runs=[GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, method="upstream:geneml@1.3.2", version="1.3.2", genes_called=0)],
            candidates=[],
            labels=LABELS,
        )
        assert outcome.report.starfish is None and outcome.report.starfish_captains == []
        assert not (step.directory / "starfish").exists() and not (step.directory / LOCI_TSV).exists()

    def test_the_report_validates_and_an_older_report_without_the_fields_loads(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        raw = json.loads(step.report.read_text(encoding="utf-8"))
        assert raw["policy_version"] == TOOL_DEFAULTS["gene_prediction"]["policy_version"]
        for key in ("starfish", "starfish_captains"):
            raw.pop(key)
        older = GenePredictionReport.model_validate(raw)
        assert older.starfish is None and older.starfish_captains == []


# --------------------------------------------------------------------------------------------------------------------
# BGC Mining skips starfish and reads Gene Prediction's run


class RecordingStarfish:
    """Replaces ``StarfishTool.run``: records what BGC Mining ran starfish on (and makes the empty directory a real run would at least have)."""

    def __init__(self) -> None:
        self.seen: list[Path] = []

    def run(self, _tool, input_path, output_dir, reporter=None, log_file=None, **kwargs):
        self.seen.append(Path(input_path))
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        return out


@pytest.fixture
def mining_starfish(monkeypatch):
    recorder = RecordingStarfish()
    monkeypatch.setattr(StarfishTool, "run", lambda tool, *args, **kwargs: recorder.run(tool, *args, **kwargs))
    return recorder


def consolidated(step: Step0) -> dict:
    return json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))


OPTIONS = {"skip_bigscape": True, "skip_mibig_blast": True}


class TestBgcMiningSkipsStarfish:
    def test_the_hand_off_names_the_run_and_the_report_records_it(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        hand_off = resolve_hand_off(step.sample_dir, sample_input=step.input_dir)
        assert hand_off.starfish is not None and hand_off.starfish_not_reused is None
        assert hand_off.starfish.directory == step.directory / "starfish" and hand_off.starfish.captains == 1
        assert hand_off.starfish.manifest_sha256 == sha256(step.directory / "starfish" / STARFISH_MANIFEST)
        assert hand_off.metadata()["starfish_from_step"] == STARFISH_FROM_STEP == "gene_prediction"
        assert hand_off.metadata()["starfish_run_sha256"] == hand_off.starfish.manifest_sha256

    def test_starfish_does_not_run_in_bgc_mining_and_the_consolidation_reads_step_0s_captains(self, tmp_path, monkeypatch, mining_starfish):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=["starfish"], from_gene_prediction=True, **OPTIONS)
        assert mining_starfish.seen == []  # skipped
        report = consolidated(step)
        assert [(c["gene_id"], c["captain_family"], c["gene_origin"]) for c in report["starfish_captains"]] == [
            (c.gene_id, c.captain_family, c.gene_origin) for c in step.report_model().starfish_captains
        ]
        run = report["metadata"]["tool_runs"]["starfish"]
        assert run["ran_in_step"] == "gene_prediction" and run["run_dir"] == "gene_prediction/starfish" and "skipped in BGC Mining" in run["notes"][0]
        assert report["metadata"]["starfish_from_step"] == "gene_prediction"
        assert report["metadata"]["starfish_run_sha256"] == sha256(step.directory / "starfish" / STARFISH_MANIFEST)
        assert "starfish" in report["tools_detected"]
        starfish_status = next(t for t in report["step_status"]["tools"] if t["tool"] == "starfish")
        assert starfish_status["state"] == "answered" and "ran in Gene Prediction" in starfish_status["note"]
        assert not (step.sample_dir / "starfish").exists()  # no run of its own was made

    def test_the_captains_are_carried_even_when_bgc_mining_was_not_asked_for_starfish(self, tmp_path, monkeypatch, mining_starfish):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert len(consolidated(step)["starfish_captains"]) == 1 and mining_starfish.seen == []

    def test_a_starfish_directory_an_earlier_bgc_mining_run_left_is_not_read(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        shutil.copytree(step.directory / "starfish", step.sample_dir / "starfish")  # an old run of BGC Mining in the sample
        shutil.rmtree(step.sample_dir / "starfish" / "geneFinder")  # unreadable if it were read
        main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert len(consolidated(step)["starfish_captains"]) == 1

    @pytest.mark.parametrize("spoil", ["input", "manifest", "no_block", "no_manifest"])
    def test_a_result_that_does_not_match_is_not_reused_and_starfish_runs_as_before(self, tmp_path, monkeypatch, mining_starfish, spoil):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        manifest = step.directory / "starfish" / STARFISH_MANIFEST
        if spoil == "manifest":
            manifest.write_text(manifest.read_text(encoding="utf-8") + " ", encoding="utf-8")
        elif spoil == "no_manifest":
            manifest.unlink()
        else:
            raw = json.loads(step.report.read_text(encoding="utf-8"))
            if spoil == "input":
                raw["starfish"]["input_sequence_sha256"] = "0" * 64
            else:
                raw["starfish"] = None
                raw["starfish_captains"] = []
                raw["predictors"] = [run for run in raw["predictors"] if run["tool"] != "starfish"]
                raw["strategy_members"] = [m for m in raw["strategy_members"] if m["tool"] != "starfish"]
            step.report.write_text(json.dumps(raw), encoding="utf-8")
            # the GenBank, not the report, is what the hand-off's hash covers; the report is read, not hashed against anything else
        hand_off = resolve_hand_off(step.sample_dir, sample_input=step.input_dir)
        assert hand_off.starfish is None and hand_off.starfish_not_reused
        mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=["starfish"], from_gene_prediction=True, **OPTIONS)
        assert mining_starfish.seen == [step.directory]  # BGC Mining ran starfish itself, on Gene Prediction's folder
        assert "starfish_from_step" not in consolidated(step)["metadata"]

    def test_the_pure_check_reads_the_block_and_the_manifest_only(self, tmp_path, monkeypatch):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        report = step.report_model()
        handed, why = starfish_hand_off(report, step.directory)
        assert handed is not None and why is None
        other = report.model_copy(update={"starfish": None})
        assert starfish_hand_off(other, step.directory) == (None, "Gene Prediction did not run starfish (no starfish record in its report)")

    def test_pre_flight_of_bgc_mining_does_not_verify_starfish_when_step_0_ran_it(self, tmp_path, monkeypatch, capsys):
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        calls: list[str] = []
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda tool, **kw: calls.append(tool))
        monkeypatch.setattr("funsuite_bgc_np.cli.prepare_starfish", lambda **kw: calls.append("prepare_starfish"))
        monkeypatch.setattr("funsuite_bgc_np.cli.discover_bgcs", lambda *a, **kw: [])
        monkeypatch.setattr("funsuite_bgc_np.cli.required_tools_for_consolidation", lambda **kw: [])
        code = main(["bgc-mining", str(step.input_dir), "--output-dir", str(step.results), "--tools", "starfish", "--from-gene-prediction", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None) and "starfish" not in calls and "prepare_starfish" not in calls


class TestTheWebJobsCard:
    def test_the_starfish_card_says_why_it_was_skipped_only_when_the_report_records_it(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.server.pipeline_runner import starfish_skipped_words

        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        path = step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
        words = starfish_skipped_words(path)
        assert words is not None and words.startswith("Skipped: starfish ran in Gene Prediction") and "gene_prediction/starfish" in words
        # a report whose starfish ran in BGC Mining (or that cannot be read) gives no such card
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["metadata"].pop("starfish_from_step")
        path.write_text(json.dumps(raw), encoding="utf-8")
        assert starfish_skipped_words(path) is None
        assert starfish_skipped_words(tmp_path / "missing.json") is None


class TestTheCommandRunsItEndToEnd:
    def test_funsuite_gene_prediction_with_the_option_writes_the_family_loci_and_the_captains(self, tmp_path, monkeypatch):
        from test_gene_prediction_outputs import write_inputs  # noqa: PLC0415
        from gene_prediction_gate_testkit import Genome, orf  # noqa: PLC0415

        genome = Genome(3000)
        placed = genome.gene(200, orf(60), gene_id="G1")
        input_dir = tmp_path / "in" / "SampleX"
        write_inputs(input_dir, genome)
        fake = FakeStarfish(found={"tyr": [Found(placed.candidate.start, placed.candidate.end)]})

        from funsuite_bgc_np.gene_prediction.runner import PredictorResult

        run = GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, method="upstream:geneml@1.3.2", version="1.3.2", genes_called=1, wall_time_s=0.5, note="1 gene model(s) proposed")
        result = PredictorResult(run=run, candidates=(placed.candidate,), transcripts=1, genes=1, files={"candidates_tsv": tmp_path / "c.tsv", "run_json": tmp_path / "r.json"})
        monkeypatch.setattr("funsuite_bgc_np.cli.run_single_predictor_strategy", lambda *a, **kw: result)
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda tool, **kw: None)
        out = tmp_path / "out"
        with starfish_chain(fake, tmp_path / "assets", monkeypatch):
            code = main(["gene-prediction", str(input_dir), "--output-dir", str(out), "--strategy", "geneml", "--starfish", "--cpus", "2", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        report = GenePredictionReport.model_validate_json((out / "gene_prediction.json").read_text(encoding="utf-8"))
        assert report.starfish is not None and report.starfish.captains == 1 and report.starfish_captains[0].gene_origin == "existing"
        assert report.starfish_captains[0].gene_id == report.genes[0].locus_tag
        assert [m.tool for m in report.strategy_members] == ["geneml", "starfish"] and report.step_status.level == "complete"
        assert (out / LOCI_TSV).is_file() and (out / "starfish" / STARFISH_MANIFEST).is_file()
