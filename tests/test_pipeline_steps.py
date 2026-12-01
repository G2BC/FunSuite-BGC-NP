"""The steps are named by function; numbers live only in ``pipeline_steps`` (T251, decision 30).

``docs/pipeline_five_steps.md`` §1 and §3.3-§3.5: the step commands, modules, rule files and rules carry the step's
name, never its number; ``src/funsuite_bgc_np/pipeline_steps.py`` is the one Python place a step's number and title
live, and the reporter, the registry, the pre-flight and the CLI read them from it. Opt-in Step 0, Gene Prediction (T546,
board decision 65), is the sixth entry of the registry: number 0, so the five analysis steps keep their "Step N/5".
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pytest

from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.pipeline_steps import (
    ANALYSIS_STEP_IDS,
    ANALYSIS_STEPS,
    BGC_ANNOTATE,
    BGC_MINING,
    BIOACTIVITY_PROPERTIES,
    CHEMICAL_CLASSIFICATION,
    CHEMICAL_STRUCTURE,
    GENE_PREDICTION,
    STEP_IDS,
    STEPS,
    pipeline_step,
    step_badge,
    step_heading,
    step_number,
    step_position,
    step_title,
)
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.setup_tools import required_tools_for_step

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC = REPO_ROOT / "src" / "funsuite_bgc_np"


def test_the_five_steps_in_their_order() -> None:
    """§1 of the spec: the ids, kebab ids, numbers and titles, and what each step waits for (§5)."""
    assert [(s.id, s.kebab, s.number, s.title, s.after) for s in ANALYSIS_STEPS] == [
        ("bgc_mining", "bgc-mining", 1, "BGC Mining", ()),
        ("bgc_annotate", "bgc-annotate", 2, "BGC Annotate", ("bgc_mining",)),
        ("chemical_structure", "chemical-structure", 3, "Chemical Structure", ("bgc_mining",)),
        # T602: Step 4 runs on the structure of record, which the join of Steps 2 and 3 sets, so it waits for BOTH (the user's decision of 2026-10-31); deliberate
        ("chemical_classification", "chemical-classification", 4, "Chemical Classification", ("chemical_structure", "bgc_annotate")),
        ("bioactivity_properties", "bioactivity-properties", 5, "Bioactivity & Properties", ("chemical_classification",)),
    ]
    assert ANALYSIS_STEP_IDS == (BGC_MINING, BGC_ANNOTATE, CHEMICAL_STRUCTURE, CHEMICAL_CLASSIFICATION, BIOACTIVITY_PROPERTIES)
    assert all(step.kebab == step.id.replace("_", "-") for step in STEPS)
    assert step_heading(CHEMICAL_STRUCTURE) == "Step 3/5 — Chemical Structure"
    # The badge of a stage (the web job's catalogue, T253): the one other place the number is shown.
    assert [step_badge(step.id) for step in ANALYSIS_STEPS] == ["Step 1", "Step 2", "Step 3", "Step 4", "Step 5"]
    assert (step_number(BIOACTIVITY_PROPERTIES), step_title(BGC_MINING)) == (5, "BGC Mining")


def test_opt_in_step_0_is_the_first_entry_and_changes_no_heading() -> None:
    """T546 (board decision 65): Step 0, Gene Prediction, joins the registry with number 0. The five analysis steps keep every
    heading, position and badge they had ("N/5"); Step 0 reads "Step 0/5" because ``step_position`` counts to the highest number,
    not to the length of the registry; BGC Mining waits for nothing, because the edge Step 0 -> Step 1 exists only in a run that
    asks for Step 0 (T552)."""
    assert (GENE_PREDICTION, STEP_IDS[0]) == ("gene_prediction", "gene_prediction")
    assert [(s.id, s.kebab, s.number, s.title, s.after) for s in STEPS[:1]] == [
        ("gene_prediction", "gene-prediction", 0, "Gene Prediction", ())
    ]
    assert STEPS[1:] == ANALYSIS_STEPS and len(STEPS) == 6 and STEP_IDS == (GENE_PREDICTION, *ANALYSIS_STEP_IDS)
    assert step_heading(GENE_PREDICTION) == "Step 0/5 — Gene Prediction"
    assert (step_position(GENE_PREDICTION), step_badge(GENE_PREDICTION), step_number(GENE_PREDICTION)) == ("Step 0/5", "Step 0", 0)
    assert pipeline_step(BGC_MINING).after == ()
    # Every existing heading and position is byte-identical to what it was before Step 0.
    assert [step_heading(step) for step in ANALYSIS_STEP_IDS] == [
        "Step 1/5 — BGC Mining",
        "Step 2/5 — BGC Annotate",
        "Step 3/5 — Chemical Structure",
        "Step 4/5 — Chemical Classification",
        "Step 5/5 — Bioactivity & Properties",
    ]
    assert [step_position(step) for step in ANALYSIS_STEP_IDS] == [f"Step {n}/5" for n in range(1, 6)]
    # No analysis step waits for Step 0.
    assert all(GENE_PREDICTION not in step.after for step in STEPS)


@pytest.mark.parametrize("bad", [1, "1", "step2", "structure", "chemical-structure", None])
def test_a_step_is_named_by_its_snake_case_id_only(bad: object) -> None:
    with pytest.raises(ValueError, match="unknown pipeline step"):
        pipeline_step(bad)  # type: ignore[arg-type]


def test_the_step_commands_are_the_kebab_ids_and_the_old_names_are_gone(capsys: pytest.CaptureFixture[str]) -> None:
    """§3.3: the step commands are named by function (`bgc-annotate` since T265); the old names and aliases are removed
    outright (decision 30): argparse's own `invalid choice`, nothing runs. The tool-level commands keep their names."""
    choices = next(a for a in build_parser()._actions if getattr(a, "choices", None)).choices
    for step in STEPS:
        assert step.kebab in choices, step.kebab
    for kept in ("consolidate", "mine-consolidate", "antismash", "maspr", "paras", "bgc-mac", "admet-ai"):
        assert kept in choices
    removed = ("mine", "step1", "structure", "predict-structure", "step2", "classify", "classify-chemical", "step3",
               "bioactivity", "predict", "predict-bioactivity", "step4", "annotate")  # fmt: skip
    for old in removed:
        assert old not in choices
        with pytest.raises(SystemExit) as stop:
            build_parser().parse_args([old, "--help"])
        assert stop.value.code == 2 and f"invalid choice: '{old}'" in capsys.readouterr().err
    # The --help title of a step command is the catalogue's title, with no number (§3.3).
    subcommands = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    helps = {action.dest: action.help for action in subcommands._choices_actions}
    for step in STEPS:
        if step.kebab in choices:
            assert helps[step.kebab].startswith(f"{step.title}: "), helps[step.kebab][:60]


def test_the_reporter_numbers_a_step_from_the_catalogue(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reporter = PipelineReporter(tmp_path / "logs")
    log = reporter.start_tool(CHEMICAL_STRUCTURE, 1, 1, "toy")
    reporter.complete_step(CHEMICAL_STRUCTURE)
    out = capsys.readouterr().out
    assert "Step 3/5 — Chemical Structure" in out and "✓ Step 3/5 complete — Chemical Structure" in out
    assert "Started tool: toy (Step 3/5, Tool 1/1)" in log.read_text(encoding="utf-8")
    # A command that belongs to no step (a bootstrap-* command) logs in the run directory, with no step heading.
    log = reporter.start_tool(None, 1, 1, "Bootstrap toy")
    assert log.parent == reporter.run_dir and "Step" not in log.read_text(encoding="utf-8")
    # Opt-in Step 0 (T546) is numbered from the same catalogue and logs in a directory named after its id.
    log = reporter.start_tool(GENE_PREDICTION, 1, 1, "toy guard")
    assert "Step 0/5 — Gene Prediction" in capsys.readouterr().out
    assert log.parent == reporter.run_dir / "gene_prediction"
    assert "Started tool: toy guard (Step 0/5, Tool 1/1)" in log.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="unknown pipeline step"):
        reporter.start_tool(2, 1, 1, "a number is not a step")  # type: ignore[arg-type]


def test_the_preflight_lists_are_asked_by_step_id() -> None:
    assert required_tools_for_step(CHEMICAL_STRUCTURE) == ["stachelhaus_nn", "raichu", "bgc_mac_map"]
    # the default annotators: InterProScan and SMIPS (interproscan_ingest, decision 41, T316), reference_homology's
    # characterized-reference databases (T270), eggnog_mapper's env and eggNOG 7 data (T271), dbcan's env and dbCAN
    # databases (T272), merops's MEROPS database (T273), tcdb's TCDB database (T274), transcription_factors's
    # known-regulator search (T276) and
    # catalytic_integrity's pinned Pfam models (T277), p450's MMseqs2 (T278), ec_predictor_hitec's checkpoint, code and env (T471) and phibase's PHI-base partitions (T679, with the taxonomy it already shares);
    # the annotators whose rows carry EC numbers (reference_homology, eggnog_mapper, dbcan, cupp) also need the pinned ENZYME release
    # that checks them (T489); the annotators whose rows carry GO terms (interproscan_ingest, eggnog_mapper) the pinned Gene Ontology
    # release that checks them (T483); reference_homology also needs the pinned NCBI taxonomy index that gives each hit its taxon relation (T437)
    assert required_tools_for_step(BGC_ANNOTATE) == [
        "interproscan", "smips", "go", "refhits", "enzyme", "taxdump", "curated_bgc", "eggnog", "kofamscan", "dbcan", "merops", "tcdb", "tf_known_regulators", "catalytic_integrity", "mmseqs2", "hitec", "contp", "phibase", "effectorp", "localizer", "funvfpred", "busco_lineages"
    ]
    # Opt-in Step 0 (T546) has no predictor installed yet, so nothing to verify; T548 and the cards after it add its tools.
    assert required_tools_for_step(GENE_PREDICTION) == []
    for bad in (2, 3, 4, BGC_MINING):
        with pytest.raises(ValueError):
            required_tools_for_step(bad)  # type: ignore[arg-type]


#: A step number passed where a step id belongs: the reporter, the registry and the pre-flight read ids (§3.4).
NUMBERED_CALL = re.compile(
    r"\b(?:start_tool|complete_tool|complete_step|required_tools_for_step|list_tools|resolve_tools_for_step)"
    r"\(\s*(?:step\s*=\s*)?\d"
)


def test_no_module_passes_a_step_number_and_no_package_name_carries_one() -> None:
    """Done when (T251): no module, rule file, rule, class or CLI name carries a step number, and no call passes one."""
    found = []
    for path in sorted(SRC.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        found += [f"{path.relative_to(REPO_ROOT)}: {m.group(0)}" for m in NUMBERED_CALL.finditer(text)]
        found += [f"{path.relative_to(REPO_ROOT)}: module name" for _ in [0] if re.search(r"step_?\d", path.stem)]
        found += [
            f"{path.relative_to(REPO_ROOT)}: {m.group(1)}"
            for m in re.finditer(r"^(?:class|def)\s+(\w*[Ss]tep_?[1-5]\w*)", text, re.M)
        ]
    rules = REPO_ROOT / "workflow" / "rules"
    found += [f"{p.relative_to(REPO_ROOT)}: rule file name" for p in rules.glob("*.smk") if re.search(r"step", p.stem)]
    for smk in [*rules.glob("*.smk"), REPO_ROOT / "workflow" / "Snakefile"]:
        found += [
            f"{smk.relative_to(REPO_ROOT)}: rule {m.group(1)}"
            for m in re.finditer(r"^rule (\w+):", smk.read_text(encoding="utf-8"), re.M)
            if re.search(r"step_?\d", m.group(1))
        ]
    assert found == []


def test_the_scan_sees_a_numbered_call() -> None:
    for line in ("reporter.start_tool(2, 1, 1, name)", "complete_step(1)", "required_tools_for_step(3, chamois=True)",
                 "registry.list_tools(step=1)"):  # fmt: skip
        assert NUMBERED_CALL.search(line), line
    assert not NUMBERED_CALL.search("reporter.start_tool(CHEMICAL_STRUCTURE, 1, 1, name)")
