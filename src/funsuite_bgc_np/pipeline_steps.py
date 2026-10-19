"""The five steps of the pipeline: the one place a step's number and title live (T251, decision 30).

A step is named by its function everywhere in the code (config keys, modules, rules, commands,
directories): ``bgc_mining``, ``bgc_annotate``, ``chemical_structure``, ``chemical_classification``,
``bioactivity_properties``, written in kebab-case for a CLI command or a web id. Its number is
only its place in the order of the stages: the "Step 3/5" of the terminal, a UI badge, a docs
title. Every other module reads the number and the display title from :data:`STEPS`, so no
other module spells them (``docs/pipeline_five_steps.md`` §1, §3.4).
"""

from __future__ import annotations

from dataclasses import dataclass

#: The snake_case step ids (config keys, modules, rules, directories, reporter calls).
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


#: The five steps, in their order. BGC Annotate (Step 2) and Chemical Structure (Step 3) both
#: start after BGC Mining and run in parallel; Steps 4 and 5 keep their inputs.
STEPS: tuple[PipelineStep, ...] = (
    PipelineStep(BGC_MINING, "bgc-mining", 1, "BGC Mining", ()),
    PipelineStep(BGC_ANNOTATE, "bgc-annotate", 2, "BGC Annotate", (BGC_MINING,)),
    PipelineStep(CHEMICAL_STRUCTURE, "chemical-structure", 3, "Chemical Structure", (BGC_MINING,)),
    PipelineStep(
        CHEMICAL_CLASSIFICATION, "chemical-classification", 4, "Chemical Classification", (CHEMICAL_STRUCTURE,)
    ),
    PipelineStep(
        BIOACTIVITY_PROPERTIES, "bioactivity-properties", 5, "Bioactivity & Properties", (CHEMICAL_CLASSIFICATION,)
    ),
)

#: The snake_case ids, in order.
STEP_IDS: tuple[str, ...] = tuple(step.id for step in STEPS)

_BY_ID: dict[str, PipelineStep] = {step.id: step for step in STEPS}


def pipeline_step(step_id: str) -> PipelineStep:
    """The step named ``step_id`` (snake_case); an unknown name is a ``ValueError`` naming the five."""
    try:
        return _BY_ID[step_id]
    except (KeyError, TypeError):
        raise ValueError(f"unknown pipeline step {step_id!r}; the steps are {', '.join(STEP_IDS)}") from None


def step_number(step_id: str) -> int:
    """The place of ``step_id`` in the order of the stages (1 to 5)."""
    return pipeline_step(step_id).number


def step_title(step_id: str) -> str:
    """The display title of ``step_id`` ("Chemical Structure", ...)."""
    return pipeline_step(step_id).title


def step_badge(step_id: str) -> str:
    """``"Step 3"``: the badge of a stage, the one place a step number is shown on its own (the web's stage
    catalogue, ``server/job_manager.PIPELINE_STAGES``, T253)."""
    return f"Step {pipeline_step(step_id).number}"


def step_position(step_id: str) -> str:
    """``"Step 3/5"``: the step's place in the order of the stages."""
    return f"Step {pipeline_step(step_id).number}/{len(STEPS)}"


def step_heading(step_id: str) -> str:
    """``"Step 3/5 — Chemical Structure"``: the step's place in the order and its title."""
    return f"{step_position(step_id)} — {step_title(step_id)}"
