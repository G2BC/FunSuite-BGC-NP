"""The steps of the pipeline: the one place a step's number and title live (T251, decision 30).

A step is named by its function everywhere in the code (config keys, modules, rules, commands,
directories): ``bgc_mining``, ``bgc_annotate``, ``chemical_structure``, ``chemical_classification``,
``bioactivity_properties``, written in kebab-case for a CLI command or a web id. Its number is
only its place in the order of the stages: the "Step 3/5" of the terminal, a UI badge, a docs
title. Every other module reads the number and the display title from :data:`STEPS`, so no
other module spells them (``docs/pipeline_five_steps.md`` §1, §3.4).

Two groups. The five **analysis steps** (:data:`ANALYSIS_STEPS`, numbers 1 to 5) are the pipeline every run
makes. **Step 0, Gene Prediction** (T546, board decision 65, ``docs/gene_prediction.md``) is opt-in and runs before
them on a single small sequence; it has the number 0, so the five headings stay "Step N/5" and Step 0 reads
"Step 0/5" (``step_position`` counts to the highest number, not to the length of :data:`STEPS`).
"""

from __future__ import annotations

from dataclasses import dataclass

#: The snake_case step ids (config keys, modules, rules, directories, reporter calls).
GENE_PREDICTION = "gene_prediction"
BGC_MINING = "bgc_mining"
BGC_ANNOTATE = "bgc_annotate"
CHEMICAL_STRUCTURE = "chemical_structure"
CHEMICAL_CLASSIFICATION = "chemical_classification"
BIOACTIVITY_PROPERTIES = "bioactivity_properties"


@dataclass(frozen=True)
class PipelineStep:
    """One step of the pipeline.

    ``id`` is the snake_case name, ``kebab`` the kebab-case one (CLI command, web id), ``number``
    the step's place in the order of the stages, ``title`` its display title and ``after`` the
    ids of the steps it waits for (``docs/pipeline_five_steps.md`` §5).
    """

    id: str
    kebab: str
    number: int
    title: str
    after: tuple[str, ...]


#: Every step, in its order: opt-in Step 0, then the five analysis steps. BGC Annotate (Step 2) and
#: Chemical Structure (Step 3) both start after BGC Mining and run in parallel; Step 4 waits for both (T602: the join) and Step 5 for Step 4. Gene Prediction (Step 0) waits for nothing, and BGC Mining's ``after`` stays ``()``
#: because the edge Step 0 -> Step 1 exists only in a run that asks for Step 0 (T552: the Snakemake rule, `funsuite bgc-mining
#: --from-gene-prediction`).
STEPS: tuple[PipelineStep, ...] = (
    PipelineStep(GENE_PREDICTION, "gene-prediction", 0, "Gene Prediction", ()),
    PipelineStep(BGC_MINING, "bgc-mining", 1, "BGC Mining", ()),
    PipelineStep(BGC_ANNOTATE, "bgc-annotate", 2, "BGC Annotate", (BGC_MINING,)),
    PipelineStep(CHEMICAL_STRUCTURE, "chemical-structure", 3, "Chemical Structure", (BGC_MINING,)),
    # T602: Chemical Classification (and so Bioactivity & Properties) runs on the structure of record, which the join of Chemical Structure and BGC Annotate sets, so it
    # waits for BOTH (the user's decision of 2026-10-31, "join after both"; `curated_join.py`, `docs/pipeline_five_steps.md` §5.2).
    PipelineStep(
        CHEMICAL_CLASSIFICATION, "chemical-classification", 4, "Chemical Classification", (CHEMICAL_STRUCTURE, BGC_ANNOTATE)
    ),
    PipelineStep(
        BIOACTIVITY_PROPERTIES, "bioactivity-properties", 5, "Bioactivity & Properties", (CHEMICAL_CLASSIFICATION,)
    ),
)

#: The snake_case ids of every step, in order.
STEP_IDS: tuple[str, ...] = tuple(step.id for step in STEPS)

#: The five analysis steps (numbers 1 to 5): the steps every run makes, and the ones a web job has a stage for until the
#: web gets Step 0's launcher box and stage (T553, which switches the web's stage catalogue to :data:`STEPS`).
ANALYSIS_STEPS: tuple[PipelineStep, ...] = tuple(step for step in STEPS if step.number >= 1)

#: The snake_case ids of the analysis steps, in order.
ANALYSIS_STEP_IDS: tuple[str, ...] = tuple(step.id for step in ANALYSIS_STEPS)

#: The highest step number: the "5" of "Step 3/5", also in "Step 0/5".
LAST_STEP_NUMBER: int = max(step.number for step in STEPS)

_BY_ID: dict[str, PipelineStep] = {step.id: step for step in STEPS}


def pipeline_step(step_id: str) -> PipelineStep:
    """The step named ``step_id`` (snake_case); an unknown name is a ``ValueError`` naming every step."""
    try:
        return _BY_ID[step_id]
    except (KeyError, TypeError):
        raise ValueError(f"unknown pipeline step {step_id!r}; the steps are {', '.join(STEP_IDS)}") from None


def step_number(step_id: str) -> int:
    """The place of ``step_id`` in the order of the stages (0 for opt-in Gene Prediction, 1 to 5 for the analysis steps)."""
    return pipeline_step(step_id).number


def step_title(step_id: str) -> str:
    """The display title of ``step_id`` ("Chemical Structure", ...)."""
    return pipeline_step(step_id).title


def step_badge(step_id: str) -> str:
    """``"Step 3"``: the badge of a stage, the one place a step number is shown on its own (the web's stage
    catalogue, ``server/job_manager.PIPELINE_STAGES``, T253)."""
    return f"Step {pipeline_step(step_id).number}"


def step_position(step_id: str) -> str:
    """``"Step 3/5"``: the step's place in the order of the stages (opt-in Step 0 reads ``"Step 0/5"``)."""
    return f"Step {pipeline_step(step_id).number}/{LAST_STEP_NUMBER}"


def step_heading(step_id: str) -> str:
    """``"Step 3/5 — Chemical Structure"``: the step's place in the order and its title."""
    return f"{step_position(step_id)} — {step_title(step_id)}"
