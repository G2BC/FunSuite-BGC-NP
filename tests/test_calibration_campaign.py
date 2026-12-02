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
    plan = campaign.build_plan(tmp_path / SAMPLE, tmp_path / "root", 3, campaign.Options(tax_id="1", antismash_profile="standard", no_deeptmhmm2=True))
    for step in plan:
        if step.kind == "run":
            args = parser.parse_args(list(step.argv[1:]))  # exits (and fails the test) on an unknown option or value
            assert args.command == step.argv[1]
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


def test_nothing_internal_is_written_in_the_runner_or_the_guide():
    """The repository is public: no task, card or decision number, no host name, login or private path."""
    for path in (SCRIPT, GUIDE):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\bT\d{3}\b|decision \d+|/Users/|/home/\w+", text), path
