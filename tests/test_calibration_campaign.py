"""The runner of the calibration campaign (``tests/benchmark/calibration_campaign.py``): the order of its steps, the stop at the first failure, the re-run and the record.

No pipeline tool runs here: ``--funsuite`` points at a stand-in program that writes down what it was asked and, on request, fails. The last two tests read the pipeline's own
parsers and annotator registry, so the runner's commands cannot drift from the options and the dependencies they name.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import re
import shlex
import sys
from pathlib import Path

import pytest

from test_derive_antismash_input import BOTRYTIS, text_without

SCRIPT = Path(__file__).resolve().parents[1] / "tests" / "benchmark" / "calibration_campaign.py"
GUIDE = Path(__file__).resolve().parents[1] / "docs" / "benchmarks" / "calibration_campaign.md"
SAMPLE = "GCF_000000000.1"
#: The six genomes of the guide's commands: accession and NCBI taxon.
GENOMES = (("GCF_000011425.1", "227321"), ("GCF_000149615.1", "341663"), ("GCF_000240135.3", "229533"), ("GCF_000143535.2", "332648"), ("GCF_000002655.1", "330879"))
#: The *P. rubens* assembly (Wisconsin 54-1255) is an argument of the guide's commands: an accession and its taxon.
PRUB_ASSEMBLY, PRUB_TAXON = "GCF_000226395.1", "500485"
LICENSED_TOOLS = {"signalp6", "phobius", "deeploc2", "targetp"}

#: A GenBank file antiSMASH accepts (a real excerpt of a RefSeq file without its repeated CDS feature), and one it refuses (the excerpt as NCBI publishes it).
CLEAN_GENBANK = text_without(BOTRYTIS.read_text(), protein="XP_024545930.1")
REFUSED_GENBANK = BOTRYTIS.read_text()

#: A program that stands in for ``funsuite``: it appends its arguments to $CAMPAIGN_CALLS, fails when its sub-command is $CAMPAIGN_FAIL_ON, and makes the folder a real
#: ``bgc-mining`` would (the sample's tree), so that the runner has a production tree to copy.
STAND_IN = """
import json, os, sys
with open(os.environ["CAMPAIGN_CALLS"], "a") as handle:
    handle.write(json.dumps(sys.argv[1:]) + "\\n")
command = sys.argv[1]
if command == os.environ.get("CAMPAIGN_FAIL_ON"):
    print("stand-in failure", file=sys.stderr)
    sys.exit(3)
if command == "bgc-mining":
    tree = os.path.join(sys.argv[sys.argv.index("--output-dir") + 1], os.path.basename(sys.argv[2]))
    os.makedirs(os.path.join(tree, "d_step2_bgc_annotate"), exist_ok=True)
    with open(os.path.join(tree, "mined.txt"), "w") as handle:
        handle.write("mined")
if command == "bgc-annotate":
    # what a real run leaves for the measurements: the gene table, PHI-base's evidence table and the report, which says the host context of the run
    step = os.path.join(sys.argv[2], "d_step2_bgc_annotate")
    context = sys.argv[sys.argv.index("--host-context") + 1] if "--host-context" in sys.argv else "unknown"
    for folder, name, text in (("exports", "fungi_bgc_annotated_genes.tsv", "locus_tag\\n"), ("evidence", "phibase.tsv", "locus_tag\\n"), ("", "bgc_annotate.json", json.dumps({"metadata": {"host_context": context}}))):
        os.makedirs(os.path.join(step, folder), exist_ok=True)
        with open(os.path.join(step, folder, name), "w") as handle:
            handle.write(text)
print("stand-in " + command)
"""


@pytest.fixture(scope="module")
def campaign():
    spec = importlib.util.spec_from_file_location("calibration_campaign_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Harness:
    """A genome folder, an output root and the stand-in program, with the helpers that read what a run left."""

    def __init__(self, campaign, tmp_path: Path, monkeypatch) -> None:
        self.campaign = campaign
        self.genome = tmp_path / "genomes" / SAMPLE
        self.genome.mkdir(parents=True)
        (self.genome / f"{SAMPLE}.gbff").write_text(CLEAN_GENBANK)
        self.stand_in = tmp_path / "stand_in.py"
        self.stand_in.write_text(STAND_IN)
        self.calls_file = tmp_path / "calls.jsonl"
        monkeypatch.setenv("CAMPAIGN_CALLS", str(self.calls_file))
        monkeypatch.delenv("CAMPAIGN_FAIL_ON", raising=False)
        self.root = tmp_path / "campaign_root"

    def run(self, *extra: str) -> int:
        tax = [] if {"--tax-id", "--no-holdout"} & set(extra) else ["--tax-id", "330879"]
        stand_in = shlex.join([sys.executable, str(self.stand_in)])
        return self.campaign.main([str(self.genome), str(self.root), "4", "--funsuite", stand_in, "--structure-funsuite", stand_in, *tax, *extra])

    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.calls_file.read_text().splitlines()] if self.calls_file.exists() else []

    def record(self) -> list[dict[str, str]]:
        with (self.root / "campaign" / f"{SAMPLE}.steps.tsv").open(newline="") as handle:
            return list(csv.DictReader(handle, delimiter="\t"))


@pytest.fixture
def setup(campaign, tmp_path, monkeypatch):
    return Harness(campaign, tmp_path, monkeypatch)


def test_the_plan_is_the_profile_in_order(campaign, tmp_path):
    genome, root = tmp_path / SAMPLE, tmp_path / "root"
    plan = campaign.build_plan(genome, root, 6, campaign.Options(tax_id="227321", structure_funsuite=("/raichu/bin/funsuite",)))
    assert [step.name for step in plan] == [
        "00-preflight",
        "00-derive-input",
        "01-bgc-mining",
        "02-bgc-annotate",
        "03-chemical-structure",
        "04-curated-join",
        "05-copy-species",
        "06-bgc-annotate-species",
        "07-curated-join-species",
        "08-copy-genus",
        "09-bgc-annotate-genus",
        "10-curated-join-genus",
    ]
    by_name = {step.name: step for step in plan}
    derive = by_name["00-derive-input"]
    assert (derive.kind, derive.src, derive.dst) == ("derive", genome, root / "input" / SAMPLE)
    mining = by_name["01-bgc-mining"].argv
    assert mining[:3] == ("funsuite", "bgc-mining", str(genome))  # the genome as published: the derive step puts its copy's folder here when it makes one
    assert mining[mining.index("--tools") + 1] == "antismash,fbgm,funbgcex"
    assert mining[mining.index("--output-dir") + 1] == str(root / "production")
    assert mining[mining.index("--cpus") + 1] == "6" and "--skip-bigscape" in mining and mining[mining.index("--tax-id") + 1] == "227321"
    assert "--antismash-annotation-profile" not in mining  # the pipeline's own default is the profile
    structure = by_name["03-chemical-structure"].argv
    assert structure[:2] == ("/raichu/bin/funsuite", "chemical-structure") and "--skip-bgc-map" in structure  # RAIChU's environment runs it, not the one that runs the other steps
    assert "--skip-reassembly" in by_name["04-curated-join"].argv
    production, species, genus = (root / mode / SAMPLE for mode in ("production", "holdout-species", "holdout-genus"))
    assert by_name["02-bgc-annotate"].argv[2] == str(production) and "--holdout" not in by_name["02-bgc-annotate"].argv
    assert by_name["05-copy-species"].src == production and by_name["05-copy-species"].dst == species
    assert by_name["08-copy-genus"].src == production and by_name["08-copy-genus"].dst == genus
    for name, tree, word in (("06-bgc-annotate-species", species, "species"), ("09-bgc-annotate-genus", genus, "genus")):
        argv = by_name[name].argv
        assert argv[2] == str(tree) and argv[argv.index("--holdout") + 1] == word
        assert argv[argv.index("--reference-search-depth") + 1] == "all"  # the hold-out searches every target, so that no table is full once the genome's own references are left out
    assert "--reference-search-depth" not in by_name["02-bgc-annotate"].argv  # production keeps its 25
    for name in ("07-curated-join-species", "10-curated-join-genus"):
        assert by_name[name].argv[1] == "curated-join"


def test_the_holdout_reads_the_same_annotators_as_production(campaign, tmp_path):
    """The other annotators answer from the copy's cache only when the annotator list (and the DeepTMHMM2 switch) are production's: the hold-out commands differ by ``--holdout`` and the search depth alone."""
    plan = campaign.build_plan(tmp_path / SAMPLE, tmp_path / "root", 4, campaign.Options(no_deeptmhmm2=True))
    by_name = {step.name: list(step.argv) for step in plan}

    def without_tree_and_holdout(argv: list[str]) -> list[str]:
        out = argv[:2] + argv[3:]
        for option in ("--holdout", "--reference-search-depth"):
            out = out[: out.index(option)] + out[out.index(option) + 2 :] if option in out else out
        return out

    production = without_tree_and_holdout(by_name["02-bgc-annotate"])
    assert "--no-deeptmhmm2" in production
    assert without_tree_and_holdout(by_name["06-bgc-annotate-species"]) == production
    assert without_tree_and_holdout(by_name["09-bgc-annotate-genus"]) == production


def test_the_search_depth_of_the_holdout_steps_is_chosen_and_checked_before_anything_runs(campaign, setup, tmp_path, capsys):
    """``all`` by default; a number is passed as it is; 25 is production's own depth, so the hold-out is a re-read and names no flag; a bad value stops the run at once."""
    def depth_of(options) -> list[list[str]]:
        plan = campaign.build_plan(tmp_path / SAMPLE, tmp_path / "root", 4, options)
        return [list(step.argv[step.argv.index("--reference-search-depth") :][:2]) if "--reference-search-depth" in step.argv else [] for step in plan if step.name.startswith(("06", "09"))]

    assert depth_of(campaign.Options()) == [["--reference-search-depth", "all"]] * 2
    assert depth_of(campaign.Options(reference_search_depth="300")) == [["--reference-search-depth", "300"]] * 2
    assert depth_of(campaign.Options(reference_search_depth="25")) == [[], []]
    assert setup.run("--dry-run", "--reference-search-depth", "25") == 0 and "--reference-search-depth" not in capsys.readouterr().out
    assert setup.run("--dry-run") == 0 and capsys.readouterr().out.count("--reference-search-depth all") == 2
    for bad in ("24", "many", "1.5", "0"):
        with pytest.raises(SystemExit):
            setup.run("--dry-run", "--reference-search-depth", bad)
        assert "not a search depth" in capsys.readouterr().err, bad
    assert setup.calls() == []


def test_no_holdout_stops_the_plan_at_production(campaign, tmp_path):
    plan = campaign.build_plan(tmp_path / SAMPLE, tmp_path / "root", 4, campaign.Options(holdouts=False, antismash_profile="comprehensive"))
    assert [step.name for step in plan][-1] == "04-curated-join"
    mining = next(step for step in plan if step.name == "01-bgc-mining").argv
    assert mining[mining.index("--antismash-annotation-profile") + 1] == "comprehensive"


def test_a_run_goes_through_the_steps_in_order_and_records_each(setup):
    assert setup.run("--tax-id", "330879") == 0
    assert setup.calls()[1][setup.calls()[1].index("--tax-id") + 1] == "330879"
    assert [call[0] for call in setup.calls()] == ["setup", "bgc-mining", "bgc-annotate", "chemical-structure", "curated-join", "bgc-annotate", "curated-join", "bgc-annotate", "curated-join"]
    rows = setup.record()
    assert [row["step"] for row in rows][:4] == ["00-preflight", "00-derive-input", "01-bgc-mining", "02-bgc-annotate"] and len(rows) == 12
    assert {row["status"] for row in rows} == {"ok", "skipped"} and {row["exit_status"] for row in rows} == {"0"}
    assert [row["step"] for row in rows if row["status"] == "skipped"] == ["00-derive-input"]  # a file antiSMASH accepts is read as published
    assert rows[1]["command"].startswith("derive-input ") and "read as published" in rows[1]["command"] and not (setup.root / "input").exists()
    assert setup.calls()[1][1] == str(setup.genome)  # bgc-mining is given the genome folder itself
    assert all(float(row["minutes"]) >= 0 and row["started_utc"].endswith("Z") and row["sample"] == SAMPLE for row in rows)
    assert rows[2]["command"].startswith(sys.executable) and "bgc-mining" in rows[2]["command"]
    for mode in ("production", "holdout-species", "holdout-genus"):  # the three trees side by side, under the same sample name
        assert (setup.root / mode / SAMPLE / "mined.txt").read_text() == "mined"
    assert (setup.root / "campaign" / SAMPLE / "01-bgc-mining.log").read_text().endswith("stand-in bgc-mining\n")


def test_a_genbank_antismash_refuses_is_given_to_it_as_a_copy_and_the_record_names_the_copy_and_its_drop_record(setup, campaign):
    (setup.genome / f"{SAMPLE}.gbff").write_text(REFUSED_GENBANK)
    assert setup.run() == 0
    copy = setup.root / "input" / SAMPLE
    rows = {row["step"]: row for row in setup.record()}
    assert rows["00-derive-input"]["status"] == "ok"
    named = rows["00-derive-input"]["command"]
    assert "1 CDS feature(s) left out of 3" in named and str(copy / f"{SAMPLE}.gbff") in named and f"{SAMPLE}.gbff.dropped.tsv" in named and f"{SAMPLE}.gbff.derivation.json" in named
    assert (copy / f"{SAMPLE}.gbff").read_text() == CLEAN_GENBANK and (copy / f"{SAMPLE}.gbff.dropped.tsv").is_file()
    assert (setup.genome / f"{SAMPLE}.gbff").read_text() == REFUSED_GENBANK  # the published file is never touched
    mining = setup.calls()[1]
    assert mining[0] == "bgc-mining" and mining[1] == str(copy) and str(setup.genome) not in mining and str(copy) in rows["01-bgc-mining"]["command"]
    assert (setup.root / "production" / SAMPLE / "mined.txt").exists()  # the tree is named after the sample, as the copy's folder is
    # a second run keeps the copy: nothing is made again, and bgc-mining still reads it
    before = (copy / f"{SAMPLE}.gbff").stat().st_mtime_ns
    assert setup.run() == 0
    again = [row for row in setup.record() if row["step"] == "00-derive-input"][-1]
    assert again["status"] == "skipped" and "kept the copy made earlier" in again["command"] and (copy / f"{SAMPLE}.gbff").stat().st_mtime_ns == before
    assert setup.calls()[-8][:2] == ["bgc-mining", str(copy)]
    # an input that changed is derived again
    (setup.genome / f"{SAMPLE}.gbff").write_text(REFUSED_GENBANK.replace("hypothetical protein", "another product", 1))
    assert setup.run() == 0
    assert [row for row in setup.record() if row["step"] == "00-derive-input"][-1]["status"] == "ok"
    assert "another product" in (copy / f"{SAMPLE}.gbff").read_text()


def test_a_folder_with_no_single_genbank_file_is_read_as_published(setup):
    (setup.genome / f"{SAMPLE}.gbff").unlink()
    (setup.genome / "genome.fna").write_text(">x\nACGT\n")
    assert setup.run() == 0
    row = next(row for row in setup.record() if row["step"] == "00-derive-input")
    assert row["status"] == "skipped" and "no single GenBank file" in row["command"] and setup.calls()[1][1] == str(setup.genome)


def test_a_genbank_file_that_cannot_be_read_stops_the_run_before_any_hour_is_spent(setup, capsys):
    (setup.genome / f"{SAMPLE}.gbff").write_text("LOCUS       TESTREC                   60 bp    DNA     linear   CON 01-JAN-2026\nFEATURES             Location/Qualifiers\n     CDS             1..\n//\n")
    assert setup.run() == 1
    assert [call[0] for call in setup.calls()] == ["setup"]  # the pre-flight ran, nothing after the failed step
    rows = setup.record()
    assert [(row["step"], row["status"]) for row in rows][-1] == ("00-derive-input", "failed")
    assert "FAILED" in capsys.readouterr().out


def test_it_stops_at_the_first_failure_and_names_the_command(setup, monkeypatch, capsys):
    monkeypatch.setenv("CAMPAIGN_FAIL_ON", "bgc-annotate")
    assert setup.run() == 1
    assert [call[0] for call in setup.calls()] == ["setup", "bgc-mining", "bgc-annotate"]  # nothing after the failing step
    rows = setup.record()
    assert [(row["step"], row["status"], row["exit_status"]) for row in rows][-1] == ("02-bgc-annotate", "failed", "3")
    assert not (setup.root / "holdout-species").exists()
    out = capsys.readouterr().out
    failed = [line for line in out.splitlines() if line.startswith("FAILED")]
    assert len(failed) == 1 and "02-bgc-annotate" in failed[0] and "exit 3" in failed[0] and " bgc-annotate " in failed[0] and "stand-in failure" in out


def test_a_missing_program_is_a_failure_not_a_crash(campaign, tmp_path):
    genome = tmp_path / SAMPLE
    genome.mkdir()
    assert campaign.main([str(genome), str(tmp_path / "root"), "2", "--tax-id", "1", "--funsuite", str(tmp_path / "no-such-program"), "--structure-funsuite", "x"]) == 1
    rows = list(csv.DictReader((tmp_path / "root" / "campaign" / f"{SAMPLE}.steps.tsv").open(), delimiter="\t"))
    assert [(row["step"], row["status"], row["exit_status"]) for row in rows] == [("00-preflight", "failed", "127")]


def test_a_rerun_runs_the_commands_again_and_keeps_the_holdout_trees(setup):
    assert setup.run() == 0
    kept = setup.root / "holdout-species" / SAMPLE / "kept-by-the-user.txt"
    kept.write_text("made after the copy")
    assert setup.run() == 0
    assert kept.read_text() == "made after the copy"  # a tree that exists is never copied over
    assert len(setup.calls()) == 2 * 9  # every command is run again: the pipeline's caches decide what it redoes
    rows = setup.record()
    assert len(rows) == 24 and [row["status"] for row in rows[12:] if "copy" in row["step"]] == ["skipped", "skipped"]


def test_an_interrupted_copy_is_never_taken_for_a_finished_one(setup):
    partial = setup.root / "holdout-species" / f"{SAMPLE}.partial"
    partial.mkdir(parents=True)
    (partial / "half-written.txt").write_text("x")
    assert setup.run() == 0
    assert not partial.exists() and not (setup.root / "holdout-species" / SAMPLE / "half-written.txt").exists()
    assert (setup.root / "holdout-species" / SAMPLE / "mined.txt").exists()


def test_a_dry_run_prints_the_steps_and_runs_nothing(setup, capsys):
    assert setup.run("--dry-run") == 0
    out = capsys.readouterr().out
    assert "01-bgc-mining:" in out and "--holdout genus" in out
    assert setup.calls() == [] and not setup.root.exists()


def test_the_output_root_may_not_be_inside_the_genome_folder(campaign, setup):
    with pytest.raises(SystemExit):
        campaign.main([str(setup.genome), str(setup.genome / "out"), "2", "--tax-id", "1", "--structure-funsuite", "x"])


def test_a_run_without_the_raichu_environment_is_refused_before_anything_runs(campaign, setup, monkeypatch, capsys):
    monkeypatch.delenv("FUNSUITE_RAICHU_ENV", raising=False)
    with pytest.raises(SystemExit):
        campaign.main([str(setup.genome), str(setup.root), "2", "--tax-id", "1"])
    assert "FUNSUITE_RAICHU_ENV" in capsys.readouterr().err and setup.calls() == []
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", "/envs/funsuite-raichu")
    assert campaign.main([str(setup.genome), str(setup.root), "2", "--tax-id", "1", "--dry-run"]) == 0
    assert "/envs/funsuite-raichu/bin/funsuite chemical-structure" in capsys.readouterr().out


def test_a_holdout_run_without_a_taxon_is_refused_before_anything_runs(campaign, setup, capsys):
    with pytest.raises(SystemExit):
        campaign.main([str(setup.genome), str(setup.root), "2", "--structure-funsuite", "x"])
    assert "--tax-id" in capsys.readouterr().err and setup.calls() == [] and not setup.root.exists()
    assert campaign.main([str(setup.genome), str(setup.root), "2", "--structure-funsuite", "x", "--no-holdout", "--dry-run"]) == 0  # production alone needs no taxon


def test_every_option_of_every_command_is_one_the_pipeline_parses(campaign, tmp_path):
    from funsuite_bgc_np.cli import build_parser

    parser = build_parser()
    plan = campaign.build_plan(tmp_path / SAMPLE, tmp_path / "root", 3, campaign.Options(tax_id="1", antismash_profile="standard", no_deeptmhmm2=True, genome_wide=True, genome_wide_no_deeptmhmm2=True))
    for step in plan:
        if step.kind == "run":
            args = parser.parse_args(list(step.argv[1:]))  # exits (and fails the test) on an unknown option or value
            assert args.command == step.argv[1]
    consolidate = parser.parse_args(list(next(step for step in plan if step.name == "12-consolidate-genome-wide").argv[1:]))
    assert consolidate.every_gene is True and consolidate.skip_bigscape is True and consolidate.tax_id == "1" and consolidate.asked_tools == "antismash,fbgm,funbgcex"
    genome_wide = parser.parse_args(list(next(step for step in plan if step.name == "13-bgc-annotate-genome-wide-both").argv[1:]))
    assert genome_wide.host_context == "both" and genome_wide.timeout_min == campaign.GENOME_WIDE_TIMEOUT_MIN > 1440 and genome_wide.no_deeptmhmm2 is True
    assert genome_wide.annotators == ",".join(campaign.GENOME_WIDE_ANNOTATORS)
    annotate = parser.parse_args(list(next(step for step in plan if step.name == "02-bgc-annotate").argv[1:]))
    assert annotate.annotators == ",".join(campaign.ANNOTATORS) and annotate.no_deeptmhmm2 is True and annotate.reference_search_depth == 25
    holdout = parser.parse_args(list(next(step for step in plan if step.name == "06-bgc-annotate-species").argv[1:]))
    assert holdout.holdout == "species" and holdout.reference_search_depth == 0  # `all` is DIAMOND's --max-target-seqs 0


def test_the_annotators_and_preflight_cover_what_the_commands_need(campaign):
    from funsuite_bgc_np import setup_tools
    from funsuite_bgc_np.bgc_annotate import runner  # noqa: F401 (registers the annotators)
    from funsuite_bgc_np.bgc_annotate.annotator import resolve_annotators

    resolved = resolve_annotators(list(campaign.ANNOTATORS))  # a missing dependency (an annotator that reads another's run) is a ValueError
    # self_resistance reads the InterProScan rows of its curated target panel (without them the panel is "not read" and no gene takes the role resistance_immunity): they are in the profile
    reads = next(a for a in resolved if a.name == "self_resistance").reads_rows
    assert "self_resistance" in campaign.ANNOTATORS and reads and set(reads) <= set(campaign.ANNOTATORS)
    needed = set(setup_tools.required_tools_for_step("bgc_annotate", annotators=list(campaign.ANNOTATORS)))
    needed |= set(setup_tools.required_tools_for_step("chemical_structure", paras=True, skip_bgc_map=True))
    needed |= set(setup_tools.required_tools_for_consolidation(skip_bigscape=True))
    needed |= set(campaign.MINING_TOOLS)
    assert needed - LICENSED_TOOLS <= set(campaign.PREFLIGHT_TOOLS)
    assert {"busco_lineages", "taxdump"} <= needed  # what self_resistance needs, and the pre-flight audits it


def test_the_genome_wide_annotators_and_preflight_cover_what_the_commands_need(campaign):
    from funsuite_bgc_np import setup_tools
    from funsuite_bgc_np.bgc_annotate import runner  # noqa: F401 (registers the annotators)
    from funsuite_bgc_np.bgc_annotate.annotator import ANNOTATORS as REGISTRY
    from funsuite_bgc_np.bgc_annotate.annotator import resolve_annotators

    resolved = resolve_annotators(list(campaign.GENOME_WIDE_ANNOTATORS))  # an annotator that reads another's run or rows is listed with its maker
    assert {annotator.name for annotator in resolved} == set(campaign.GENOME_WIDE_ANNOTATORS) <= set(REGISTRY)
    for context in campaign.GENOME_WIDE_HOST_CONTEXTS:
        needed = set(setup_tools.required_tools_for_step("bgc_annotate", annotators=list(campaign.GENOME_WIDE_ANNOTATORS), host_context=context))
        assert needed <= set(campaign.PREFLIGHT_TOOLS) | set(campaign.GENOME_WIDE_PREFLIGHT_TOOLS), (context, needed)
    assert "host_localization" not in campaign.GENOME_WIDE_ANNOTATORS  # no association, level or secretion class reads its rows
    # the annotators the two measurements read: PHI-base's rows and the classifiers' (the association), the secretion class's sources (the topology and the signal peptide) and the family rows
    assert {"phibase", "virulence_families", "effector_predict", "funvfpred", "localization", "interproscan_ingest", "merops"} == set(campaign.GENOME_WIDE_ANNOTATORS)
    assert set(campaign.GENOME_WIDE_HOST_CONTEXTS) == {"both", "plant", "animal", "unknown"}
    assert set(campaign.GENOME_WIDE_ANNOTATORS) - set(campaign.ANNOTATORS) == {"merops", "localization", "phibase", "virulence_families", "effector_predict", "funvfpred"}


def test_the_guide_quotes_what_the_runner_runs(campaign):
    text = GUIDE.read_text(encoding="utf-8")
    assert ",".join(campaign.ANNOTATORS) in text and ",".join(campaign.MINING_TOOLS) in text
    for accession, taxon in GENOMES:
        assert f"$G/{accession} $O 12 --tax-id {taxon}" in text and f'"{accession}"' in text
    assert "$G/$PRUB $O 12 --tax-id $PRUB_TAXON" in text and "os.environ[\"PRUB\"]" in text
    assert f"PRUB={PRUB_ASSEMBLY}; PRUB_TAXON={PRUB_TAXON}" in text and f"export PRUB={PRUB_ASSEMBLY}" in text
    assert "GCF_028828025.1" not in text  # a different strain (IBT 27055): not one of the six
    for option in ("--skip-bigscape", "--skip-bgc-map", "--skip-reassembly", "--holdout species", "--holdout genus", "--no-deeptmhmm2", "--antismash-profile", "--reference-search-depth all"):
        assert option in text
    assert ",".join(campaign.GENOME_WIDE_ANNOTATORS) in text and "--genome-wide" in text and "--every-gene" in text and "--genome-wide-no-deeptmhmm2" in text


# --------------------------------------------------------------------------- the genome-wide tree (virulence measurements 4 and 5)


def genome_wide_plan(campaign, tmp_path, **options):
    return campaign.build_plan(tmp_path / SAMPLE, tmp_path / "root", 6, campaign.Options(tax_id="227321", genome_wide=True, **options))


def test_the_genome_wide_tree_is_optional_and_the_plan_without_it_is_what_it_was(campaign, tmp_path):
    without = campaign.build_plan(tmp_path / SAMPLE, tmp_path / "root", 6, campaign.Options(tax_id="227321"))
    assert [step.name for step in without][-1] == "10-curated-join-genus" and len(without) == 12 and not any("genome-wide" in step.name for step in without)
    preflight = next(step for step in without if step.name == "00-preflight").argv
    assert preflight[preflight.index("--tools") + 1] == ",".join(campaign.PREFLIGHT_TOOLS)  # the pre-flight of the other trees lists nothing of the genome-wide set
    with_ = genome_wide_plan(campaign, tmp_path)
    assert [step.name for step in with_][:12] == [step.name for step in without] and [step.argv for step in with_][:12][3] == [step.argv for step in without][3]  # the first twelve steps are the same


def test_the_genome_wide_steps_copy_consolidate_annotate_and_keep_each_host_context(campaign, tmp_path):
    plan = genome_wide_plan(campaign, tmp_path)
    names = [step.name for step in plan if int(step.name[:2]) >= 11]
    assert names == [
        "11-copy-genome-wide", "12-consolidate-genome-wide",
        "13-bgc-annotate-genome-wide-both", "14-keep-readings-both",
        "15-bgc-annotate-genome-wide-animal", "16-keep-readings-animal",
        "17-bgc-annotate-genome-wide-plant", "18-keep-readings-plant",
        "19-bgc-annotate-genome-wide-unknown", "20-keep-readings-unknown",
    ]  # fmt: skip
    by_name = {step.name: step for step in plan}
    production, tree = tmp_path / "root" / "production" / SAMPLE, tmp_path / "root" / "genome-wide" / SAMPLE
    assert (by_name["11-copy-genome-wide"].kind, by_name["11-copy-genome-wide"].src, by_name["11-copy-genome-wide"].dst) == ("copy", production, tree)  # no detector runs again
    consolidate = list(by_name["12-consolidate-genome-wide"].argv)
    assert consolidate[:3] == ["funsuite", "consolidate", str(tree)] and consolidate[consolidate.index("--assembly") + 1] == str(tmp_path / SAMPLE)
    assert "--every-gene" in consolidate and "--skip-bigscape" in consolidate and consolidate[consolidate.index("--asked-tools") + 1] == "antismash,fbgm,funbgcex"
    assert consolidate[consolidate.index("--tax-id") + 1] == "227321" and not {"bgc-mining", "--tools", "--run-corefinder"} & set(consolidate)  # the report is written again; no tool runs
    for context in campaign.GENOME_WIDE_HOST_CONTEXTS:
        annotate = next(list(step.argv) for step in plan if step.name.endswith(f"genome-wide-{context}"))
        assert annotate[:3] == ["funsuite", "bgc-annotate", str(tree)] and annotate[annotate.index("--host-context") + 1] == context
        assert annotate[annotate.index("--annotators") + 1] == ",".join(campaign.GENOME_WIDE_ANNOTATORS)
        assert int(annotate[annotate.index("--timeout-min") + 1]) == campaign.GENOME_WIDE_TIMEOUT_MIN and "--no-deeptmhmm2" not in annotate
        keep = by_name[f"{int(next(s.name for s in plan if s.name.endswith(f'genome-wide-{context}'))[:2]) + 1:02d}-keep-readings-{context}"]
        assert (keep.kind, keep.src, keep.dst) == ("keep", tree, tmp_path / "root" / "readings" / context / SAMPLE)
    assert list(campaign.GENOME_WIDE_HOST_CONTEXTS) == ["both", "animal", "plant", "unknown"]  # the long run first (every track's evidence); animal before plant, so that FunVFPred runs once (the cache is one manifest an annotator that a context gates off loses)


def test_the_genome_wide_run_never_leaves_deeptmhmm2_out_unless_asked_and_audits_what_it_needs(campaign, tmp_path):
    plan = genome_wide_plan(campaign, tmp_path, no_deeptmhmm2=True)  # the other trees' switch
    annotate = {step.name: step.argv for step in plan if "annotate" in step.name}
    assert "--no-deeptmhmm2" in annotate["02-bgc-annotate"] and "--no-deeptmhmm2" not in annotate["13-bgc-annotate-genome-wide-both"]  # measurement 4 needs a transmembrane source
    left_out = genome_wide_plan(campaign, tmp_path, genome_wide_no_deeptmhmm2=True, genome_wide_timeout_min=20000)
    both = next(step.argv for step in left_out if step.name == "13-bgc-annotate-genome-wide-both")
    assert "--no-deeptmhmm2" in both and both[both.index("--timeout-min") + 1] == "20000"
    preflight = next(step.argv for step in plan if step.name == "00-preflight")
    tools = preflight[preflight.index("--tools") + 1].split(",")
    assert set(campaign.GENOME_WIDE_PREFLIGHT_TOOLS) <= set(tools) and {"signalp6", "deeploc2"} <= set(tools) and len(tools) == len(set(tools))


def test_a_genome_wide_time_limit_that_bgc_annotate_would_refuse_is_refused_before_anything_runs(campaign, setup, capsys):
    from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

    assert campaign.PRODUCTION_ANNOTATE_TIMEOUT_MIN == TOOL_TIMEOUTS_MIN["bgc_annotate"] < campaign.GENOME_WIDE_TIMEOUT_MIN == TOOL_TIMEOUTS_MIN["interproscan"]
    for limit in ("1440", "60"):
        with pytest.raises(SystemExit):
            setup.run("--genome-wide", "--genome-wide-timeout-min", limit)
        assert "stop the run after the hours" in capsys.readouterr().err
    assert setup.calls() == [] and not setup.root.exists()
    assert setup.run("--dry-run", "--genome-wide", "--genome-wide-timeout-min", "1441") == 0  # the command refuses nothing above its production limit
    assert setup.run("--dry-run", "--no-holdout") == 0  # without --genome-wide the limit is no concern of the runner's


def test_the_genome_wide_options_belong_to_genome_wide(campaign, setup, capsys):
    for option in (["--genome-wide-no-deeptmhmm2"], ["--genome-wide-timeout-min", "20000"]):
        with pytest.raises(SystemExit):
            setup.run("--dry-run", *option)
        assert "belong to --genome-wide" in capsys.readouterr().err
    assert setup.run("--dry-run") == 0 and "genome-wide" not in capsys.readouterr().out
    assert setup.run("--dry-run", "--genome-wide") == 0
    out = capsys.readouterr().out
    assert "12-consolidate-genome-wide: " in out and "--every-gene" in out and "20-keep-readings-unknown" in out and setup.calls() == []


def test_a_genome_wide_run_keeps_the_readings_of_each_host_context_apart(setup):
    assert setup.run("--genome-wide") == 0
    root = setup.root
    assert [call[0] for call in setup.calls()][9:] == ["consolidate", "bgc-annotate", "bgc-annotate", "bgc-annotate", "bgc-annotate"]
    for context in ("both", "animal", "plant", "unknown"):  # the tree was annotated four times, each time over the last; the readings of each are kept
        kept = root / "readings" / context / SAMPLE / "d_step2_bgc_annotate"
        assert json.loads((kept / "bgc_annotate.json").read_text())["metadata"]["host_context"] == context
        assert (kept / "exports" / "fungi_bgc_annotated_genes.tsv").is_file() and (kept / "evidence" / "phibase.tsv").is_file()
        assert sorted(path.name for path in kept.rglob("*") if path.is_file()) == ["bgc_annotate.json", "fungi_bgc_annotated_genes.tsv", "phibase.tsv"]  # three files, nothing else
    assert json.loads((root / "genome-wide" / SAMPLE / "d_step2_bgc_annotate" / "bgc_annotate.json").read_text())["metadata"]["host_context"] == "unknown"  # the tree is the last run's
    rows = setup.record()
    assert len(rows) == 22 and rows[-1]["step"] == "20-keep-readings-unknown" and rows[-1]["status"] == "ok" and {row["status"] for row in rows} <= {"ok", "skipped"}
    assert setup.run("--genome-wide") == 0  # a second run: the tree is kept, every command runs again, the readings are written again
    assert [row["status"] for row in setup.record() if row["step"] == "11-copy-genome-wide"] == ["ok", "skipped"]


def test_a_keep_step_names_the_file_the_annotation_did_not_write(setup, capsys):
    from_stand_in = setup.stand_in.read_text()
    setup.stand_in.write_text(from_stand_in.replace('("", "bgc_annotate.json", ', '("", "not_the_report.json", '))
    assert setup.run("--genome-wide") == 1
    out = capsys.readouterr().out
    failed = [line for line in out.splitlines() if line.startswith("FAILED")]
    assert len(failed) == 1 and "14-keep-readings-both" in failed[0] and "bgc_annotate.json" in out and "did not write it" in out
    assert not list((setup.root / "readings").rglob("*.partial"))  # never a half-written copy


@pytest.mark.layout2  # a fresh tree is layout 2 (the suite makes it layout 1 unless a test says so)
def test_the_files_the_runner_keeps_are_the_files_the_harness_reads(campaign):
    from funsuite_bgc_np.bgc_annotate.export import ANNOTATED_GENES_TSV
    from funsuite_bgc_np.results_layout import ResultsLayout
    from funsuite_bgc_np.step_reports import BGC_ANNOTATE_EXPORTS_DIR, BGC_ANNOTATE_REPORT, bgc_annotate_evidence_table

    logical = (BGC_ANNOTATE_EXPORTS_DIR / ANNOTATED_GENES_TSV, bgc_annotate_evidence_table("phibase"), BGC_ANNOTATE_REPORT)
    fresh = ResultsLayout(Path("/nowhere"))  # a tree with nothing in it is a fresh one: layout 2
    for (v2, v1), path in zip(campaign.READING_FILES, logical, strict=True):
        assert v1 == path.as_posix() and v2 == str(fresh.write_path(path).relative_to("/nowhere"))
    harness = importlib.util.spec_from_file_location("virulence_calibration_script_for_names", SCRIPT.with_name("virulence_calibration.py"))
    module = importlib.util.module_from_spec(harness)
    sys.modules[harness.name] = module  # a dataclass of the script finds its module here
    harness.loader.exec_module(module)
    assert {Path(spellings[0]).name for spellings in campaign.READING_FILES} == set(module.TREE_FILES)


def test_nothing_internal_is_written_in_the_runner_or_the_guide():
    """The repository is public: no task, card or decision number, no host name, login or private path."""
    for path in (SCRIPT, GUIDE):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\bT\d{3}\b|decision \d+|/Users/|/home/\w+", text), path
