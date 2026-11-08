"""Gene Prediction's strategies (``docs/gene_prediction.md`` §4): which of them can run, the single-predictor strategies and the combining ones (T559).

A strategy is selected by name (``funsuite gene-prediction --strategy``, ``gene_prediction.strategy``). The **single-predictor** strategies run one predictor and stop at its
candidates: they exist for tests and comparison (T549 ``geneml``, T550 ``tiberius``, T555 ``vipsania``, T556 ``helixer``, T557 ``annevo``). The **combining** strategies are the decided
default ``combined`` (T545 D2, T561 N7: TSEBRA is the consensus) and ``combined_evm`` (EVidenceModeler 2.1.0 with the weights of T561 N6). :data:`PREDICTOR_RUNNERS` maps a
predictor's id to its runner (:mod:`.runner` describes the shape every runner has); a card that wraps another predictor adds its runner here.

**The order of the stages of a combining strategy** (T561, "The strategy ``combined`` runs in this order"; everything runs one tool after the other, never two at once):

1. the five ab initio predictors (geneML, Tiberius, Vipsania, Helixer, ANNEVO unless the user opted out at setup), each a ``required=False`` run: one that fails is
   recorded and the step is ``degraded``;
2. MetaEuk's search of the protein evidence, then miniprot's alignment of the light set and of the OrthoDB proteins MetaEuk selected (T563, T558; protein evidence, never genes);
2b. two supporting scans of the DNA, neither of which ever makes a gene: starfish's gene families when asked for (T569), and **the Pfam domain scan** (T567, :mod:`.pfam_scan`: six-frame pyhmmer
   ``hmmsearch`` of Pfam-A 38.2 at the gathering thresholds; its hits become domain loci in ``finish_step``, and an empty locus of a starfish family is registered ``uncurated``);
3. the intact-model gate on each predictor's candidates, one predictor at a time (:func:`~funsuite_bgc_np.gene_prediction.gate.apply_gate`): the consensus and the rescue choose among
   intact models only, so a locus is never lost to a model the final gate would reject. Every rejection is kept and reported;
4. **the consensus**: TSEBRA on the five gene sets with hints from miniprot's intact alignments (:mod:`.combine_tsebra`), or, for ``combined_evm``, EVidenceModeler on the same
   gene sets and the two protein tracks (:mod:`.combine_evm`, whose models go through the gate too). It is the one tool the strategy cannot do without (``required``);
5. **host-model curation** (T565, :mod:`.curation`) when the run asks for host-genome models: the host models are fetched, lifted, judged and recorded (T564); the intact ones retrieve the genes the consensus
   missed, correct the predictions the protein evidence does not defend and are recorded as errors where it does, and what the curation decides is protected from the rescue that follows;
6. **the rescue** (:mod:`.rescue`, T561 N3 relaxed): in the loci the consensus left empty a model from one predictor that no other predictor's model overlaps is kept, flagged
   ``single_source``; where models overlap, two agreeing predictors or intact protein support win, then the higher support, the longer CDS and the lower start;
7. **related-species projection** (T566, :mod:`.related_species`): intact miniprot alignments of the proteins of related species, closest relative first, are adopted as ``homology_projected`` genes in the loci that
   are still empty (and, only when the OrthoDB partition holds no organism of the input's genus, the proteins of the nearest annotated NCBI assemblies are fetched and searched too);
8. the intact-model gate on what remains, the locus tags and the files (:func:`~funsuite_bgc_np.gene_prediction.step.finish_step`, T551), with the lesion calls of miniprot.

Slot 7 says ``not_requested`` (a caller that gives no ``related_species`` options) or ``skipped`` (the consensus failed) in ``metadata.combination.slots``. Slot 5 says ``not_requested`` (the run did not ask for host models) or ``skipped`` (it did and none could be used) in
``metadata.combination.curation``.
"""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

from ..consolidation.models import (
    FAMILY_DOMAIN_CHOICE_METHOD,
    GENE_PREDICTION_PROJECTION_METHOD as METHOD,
    GenePredictionMember,
    GenePredictorRun,
    PredictedGeneFamily,
    PredictedGeneSource,
    PredictedGeneSupport,
    StepStatusReason,
)
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit
from .annevo import annevo_opted_out, run_annevo
from .candidates import GeneCandidate
from .combine_evm import EvmResult, run_evm
from .combine_tsebra import TsebraResult, hints_from_alignments, run_tsebra
from .curation import (
    KIND_CONFIRMED,
    KIND_CONFLICT,
    KIND_DEFECT,
    CURATION_METHOD,
    CurationAction,
    CurationOutcome,
    CurationParameters,
    HostModel,
    HostSelection,
    candidate_facts,
    curate,
    host_defects,
    select_host_models,
    structure_text,
)
from .gate import GateModel, GateParameters, LesionAlignment, apply_gate
from .geneml import run_geneml
from .helixer import run_helixer
from .host_models import HOST_TOOL
from .host_lookup import read_hints
from .host_step import HostModelsResult, not_requested_result
from .input_guard import GuardResult
from .metaeuk import SearchResult, run_metaeuk_search
from .miniprot import MiniprotResult, run_miniprot
from .related_species import (
    PROJECTED_TOOL,
    PROJECTION_TABLE,
    PROJECTION_TOOL,
    RelatedSpeciesOptions,
    TAXON_SOURCE_RECORD,
    not_requested_outcome,
    project_related_species,
)
from .rescue import (
    KIND_HOST_CORRECTED,
    KIND_HOST_RECOVERED,
    RESCUE_METHOD,
    STAGE_CONSENSUS,
    STAGE_CURATION,
    STAGE_RESCUE,
    Assessment,
    CombinationOutcome,
    Contender,
    Footprint,
    KeptModel,
    RescueParameters,
    assess,
    combine,
    contender_of,
    make_footprint,
    overlaps,
)
from .runner import PredictorResult, safe_file_name, candidates_directory
from .family_loci import REPAIRED_TOOL, FamilyChoiceResult, SiteResult, run_family_choice
from .pfam_scan import PfamScanResult
from .starfish_families import StarfishFamiliesResult
from .step import CombinationRecord, CurationSeed, GeneExtra, UnsupportedEntry
from .tiberius import run_tiberius
from .vipsania import run_vipsania

#: A predictor's runner: ``run_<tool>(guard, output_dir, *, cpus, limit, required) -> PredictorResult``.
PredictorRunner = Callable[..., PredictorResult]

#: The runners of the predictors wrapped so far, by the predictor's id (which is also the name of its single-predictor strategy).
PREDICTOR_RUNNERS: dict[str, PredictorRunner] = {
    "geneml": run_geneml,
    "tiberius": run_tiberius,
    "vipsania": run_vipsania,
    "helixer": run_helixer,
    "annevo": run_annevo,
}

#: The name a person reads for each predictor (the run record's ``label``), and for EVidenceModeler's models.
PREDICTOR_LABELS: dict[str, str] = {
    "geneml": "geneML",
    "tiberius": "Tiberius",
    "vipsania": "Vipsania",
    "helixer": "Helixer",
    "annevo": "ANNEVO",
    "evm": "EVidenceModeler",
}

#: The combining strategies and the consensus tool of each.
COMBINED_STRATEGIES: dict[str, str] = {"combined": "tsebra", "combined_evm": "evm"}

CONSENSUS_LABELS = {"tsebra": "TSEBRA", "evm": "EVidenceModeler"}
COMBINATION_TABLE = "combination.tsv"


def runnable_strategies() -> tuple[str, ...]:
    """The strategies that can run now: the combining ones, then the single-predictor strategies of the wrapped predictors, in the order they were built."""
    return (*COMBINED_STRATEGIES, *PREDICTOR_RUNNERS)


def is_combining(strategy: str) -> bool:
    return strategy in COMBINED_STRATEGIES


def run_single_predictor_strategy(
    name: str, guard: GuardResult, output_dir: Path, *, cpus: int, limit: TimeLimit
) -> PredictorResult:
    """Run the single-predictor strategy ``name`` (a predictor's id) on an accepted input and return its result.

    The predictor is the one required tool of the strategy: when it fails the step fails (``step_status.gene_prediction_status``), so the
    run record says ``required``. An unknown name is a ``ValueError`` naming the strategies that can run.
    """
    try:
        runner = PREDICTOR_RUNNERS[name]
    except KeyError:
        raise ValueError(
            f"The gene-prediction strategy {name!r} has no runner yet. Strategies that can run: {', '.join(runnable_strategies())}"
        ) from None
    return runner(guard, output_dir, cpus=cpus, limit=limit, required=True)


# ---------------------------------------------------------------------------------------------
# The combining strategies
# ---------------------------------------------------------------------------------------------


class StageProgress(Protocol):
    """What a caller shows while the stages run: ``begin`` a stage by name, ``note`` a line of detail, ``end`` it with the result in words."""

    def begin(self, name: str) -> None: ...
    def note(self, message: str) -> None: ...
    def end(self, details: str) -> None: ...


class SilentProgress:
    def begin(self, name: str) -> None:
        pass

    def note(self, message: str) -> None:
        pass

    def end(self, details: str) -> None:
        pass


LimitFactory = Callable[[str], TimeLimit]


@dataclass(frozen=True)
class CombinedRun:
    """What :func:`run_combined_strategy` made: the strategy's members and run records (in stage order), the candidates the combination chose (for the final gate), miniprot's
    lesion alignments, what the report records of the combination, and the results of the tools (by tool id) for a caller that prints their files."""

    strategy: str
    members: tuple[GenePredictionMember, ...]
    runs: tuple[GenePredictorRun, ...]
    candidates: tuple[GeneCandidate, ...]
    lesions: tuple[LesionAlignment, ...]
    combination: CombinationRecord
    host: HostModelsResult | None
    metadata: Mapping[str, Any]
    starfish: StarfishFamiliesResult | None = None
    pfam: PfamScanResult | None = None
    results: Mapping[str, Any] = field(default_factory=dict)
    #: True when miniprot answered, so the lesion calls exist (possibly none): a Starship component is then judged ``disrupted`` or not (T628).
    lesions_assessed: bool = False


def combined_settings() -> dict[str, Any]:
    return TOOL_DEFAULTS["gene_prediction"]["combined"]


def stage_count(strategy: str, *, host_requested: bool, starfish_requested: bool = False, projection_requested: bool = True, pfam_requested: bool = True) -> int:
    """How many stages :func:`run_combined_strategy` reports (a caller adds the input guard and the final gate): the predictors that will run, MetaEuk, miniprot, the consensus,
    the host-model step when asked for, the selection with the rescue and, when the caller gives ``related_species`` options (the command always does), the related-species projection; the
    Pfam domain scan (T567) is one more stage, which the command always runs."""
    predictors = [tool for tool in combined_settings()["predictors"] if not (tool == "annevo" and annevo_opted_out())]
    if strategy not in COMBINED_STRATEGIES:
        raise ValueError(f"{strategy!r} is not a combining strategy")
    return len(predictors) + 2 + int(starfish_requested) + 1 + int(pfam_requested) + int(host_requested) + 1 + int(projection_requested)


def _secs(run: GenePredictorRun, digits: int = 1) -> str:
    """A run's wall time as text (``?`` for a record that has none)."""
    return "?" if run.wall_time_s is None else f"{run.wall_time_s:.{digits}f}"


def _failed_dependency(tool: str, label: str, reason: str) -> GenePredictorRun:
    return GenePredictorRun(tool=tool, label=label, role="protein_evidence", state="failed", required=False, reasons=[StepStatusReason(reason=reason, count=1)])


def _footprint_of_alignment(alignment: Any) -> Footprint:
    """The footprint of a miniprot alignment: its exons (CDS lines) and the phase of the first exon in transcript order."""
    exons = sorted(alignment.exons, key=lambda exon: exon.start)
    first = exons[0] if alignment.strand == 1 else exons[-1]
    return make_footprint([(exon.start, exon.end) for exon in exons], alignment.strand, first.phase)


def _structure_index(pool: Sequence[Contender]) -> dict[tuple[int, tuple[tuple[int, int], ...]], list[Contender]]:
    index: dict[tuple[int, tuple[tuple[int, int], ...]], list[Contender]] = {}
    for item in pool:
        index.setdefault((item.strand, item.footprint.segments), []).append(item)
    return index


def _sources_of(kept: KeptModel, index: Mapping[tuple[int, tuple[tuple[int, int], ...]], Sequence[Contender]]) -> tuple[PredictedGeneSource, ...]:
    """The tools that proposed this very CDS structure: the model's own proposal first, then every other predictor's model with the same parts."""
    own = kept.assessment.contender
    sources = [PredictedGeneSource(tool=own.tool, method=own.model.candidate.method, candidate_id=own.candidate_id)]
    for other in index.get((own.strand, own.footprint.segments), ()):
        if other.key != own.key:
            sources.append(PredictedGeneSource(tool=other.tool, method=other.model.candidate.method, candidate_id=other.candidate_id))
    return tuple(sources)


def _assessment_of(
    contender: Contender,
    assessments: dict[tuple[str, str], Assessment],
    pool: Sequence[Contender],
    alignments: Sequence[Footprint],
    lesions: Sequence[Footprint],
    params: RescueParameters,
) -> Assessment:
    """The assessment of ``contender`` by the one function every kept gene's ``support`` comes from (T767, :func:`~funsuite_bgc_np.gene_prediction.rescue.assess`): the combination's own
    where it assessed the model, else made now against the same pool of predictors' models and the same miniprot alignments (a model the family-domain choice put in place that the
    combination never held: a host model, a projection, a repaired projection). The result is kept in ``assessments`` so a model is assessed once."""
    found = assessments.get(contender.key)
    if found is None:
        found = assessments[contender.key] = assess([contender], pool, alignments, lesions, params)[contender.key]
    return found


def _support_of(assessment: Assessment, *, protein_evidence: bool, at_least: int = 0) -> PredictedGeneSupport:
    """The ``support`` a kept gene records (``funsuite-heuristic:gene-prediction-support``), made the same way whatever stage kept it: the predictors whose model has this very CDS structure, and the
    intact and lesion-called miniprot alignments of the run that bear on it (T767).

    ``protein_evidence`` is whether miniprot answered: when it did not, the two alignment counts cannot be made, so they are ``None`` (not recorded), never ``0``. ``at_least`` is the number of
    intact miniprot alignments a model is known to rest on beyond the run's own list: a projected model's ``references`` (its alignments include the NCBI fallback's, a separate miniprot search
    of the same step) and ``1`` for a repaired projection (the alignment it was made from), so the count is the larger of the two."""
    if protein_evidence:
        intact: int | None = max(assessment.protein_alignments, at_least)
        lesion: int | None = assessment.lesion_alignments
    else:
        intact, lesion = (at_least or None), None
    return PredictedGeneSupport(predictors_agreeing=len(assessment.identical_tools), protein_alignments_intact=intact, protein_alignments_lesion=lesion)


def _reason_for(kept: KeptModel) -> str:
    a = kept.assessment
    evidence = f"{len(a.agreeing_tools)} predictor(s) agree on it ({', '.join(a.agreeing_tools) or 'none'})"
    protein = f"{a.protein_alignments} intact protein alignment(s) support it" if a.protein_alignments else "no intact protein alignment supports it"
    if kept.displaced:
        names = ", ".join(f"{tool} {cid}" for tool, cid in kept.displaced)
        return (
            f"It replaces the consensus model {names}: it ranks higher by support ({evidence}; {protein}; CDS {a.contender.footprint.cds_length} nt), "
            f"the preference rule of the rescue (T584 option B). {RESCUE_METHOD}"
        )
    if kept.kind == "single_source":
        return f"The consensus left the locus empty; {a.contender.tool} is the only predictor with a model there, and it is kept ({protein}). {RESCUE_METHOD}"
    return f"The consensus left the locus empty; adopted by the rescue: {evidence}; {protein}; CDS {a.contender.footprint.cds_length} nt. {RESCUE_METHOD}"


def write_combination_table(
    path: Path,
    outcome: CombinationOutcome,
    consensus_keys: set[tuple[str, str]],
    tsebra_scores: Mapping[tuple[str, str], Mapping[str, float]],
    family: FamilyChoiceResult | None = None,
) -> Path:
    """``candidates/combination.tsv``: one row for each model the combination judged (every predictor's gate-kept model and every EVidenceModeler model), with what backs it and
    what became of it: ``kept_consensus``, ``kept_rescue_single_source``, ``kept_rescue_supported``, ``same_as_kept`` (another predictor's copy of a kept gene), ``lost_consensus`` or
    ``lost_rescue`` (an intact model that overlaps a kept one and ranks below it: it is in ``unsupported_candidates.tsv``), ``kept_curation_host_recovered`` / ``kept_curation_host_corrected`` (a host
    model the curation adopted, T565) and ``lost_curation`` (a consensus model a host model replaced)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    kept = {item.assessment.key: item for item in outcome.kept}
    lost = {item.lost.assessment.key: item for item in outcome.lost}
    family_lost = {key: winner.key for key, winner in family.replaced.items()} if family is not None else {}
    family_won = {winner.key for winner in family.replaced.values()} if family is not None else set()
    columns = (
        "tool", "candidate_id", "start", "end", "strand", "cds_nt", "selected_by_consensus", "agreeing_predictors", "overlapping_predictors",
        "identical_predictors", "protein_alignments", "lesion_alignments", "supported", "support", "tsebra_intron_support", "tsebra_stasto_support",
        "decision", "lost_to", "reason",
    )  # fmt: skip
    rows = []
    for key, assessment in outcome.assessments.items():
        c = assessment.contender
        if key in family_lost:
            decision, winner, reason = "lost_family_domain_choice", " ".join(family_lost[key]), "replaced at a family locus by the model whose family domain is the most complete (funsuite-heuristic:family-domain-choice)"
        elif key in family_won:
            decision, winner, reason = "kept_family_domain_choice", "", ""
        elif key in kept:
            decision = {
                "consensus": "kept_consensus",
                "single_source": "kept_rescue_single_source",
                "supported_rescue": "kept_rescue_supported",
                KIND_HOST_RECOVERED: "kept_curation_host_recovered",
                KIND_HOST_CORRECTED: "kept_curation_host_corrected",
            }[kept[key].kind]
            winner, reason = "", ""
        elif key not in lost:
            decision, winner, reason = "undecided", "", "the consensus failed, so no model was chosen"
        else:
            entry = lost[key]
            decision = "same_as_kept" if entry.lost.identical else f"lost_{entry.stage}"
            winner, reason = f"{entry.lost.winner.tool} {entry.lost.winner.candidate_id}", entry.lost.reason
        score = tsebra_scores.get(key, {})
        rows.append(
            [
                c.tool, c.candidate_id, c.start, c.end, "+" if c.strand == 1 else "-", c.footprint.cds_length, "yes" if key in consensus_keys else "no",
                ",".join(assessment.agreeing_tools), ",".join(assessment.overlapping_tools), ",".join(assessment.identical_tools),
                assessment.protein_alignments, assessment.lesion_alignments, "yes" if assessment.supported else "no", assessment.support,
                "" if "intron_support" not in score else f"{score['intron_support']:.3f}", "" if "stasto_support" not in score else f"{score['stasto_support']:.3f}",
                decision, winner, reason,
            ]
        )  # fmt: skip
    rows.sort(key=lambda row: (row[2], row[3], row[4], row[0], row[1]))
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)
    return path


def run_combined_strategy(
    strategy: str,
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit_for: LimitFactory,
    progress: StageProgress | None = None,
    host_stage: Callable[[], HostModelsResult] | None = None,
    starfish_stage: Callable[[], StarfishFamiliesResult] | None = None,
    pfam_stage: Callable[[], PfamScanResult] | None = None,
    related_species: RelatedSpeciesOptions | None = None,
    family_scorer: Any | None = None,
    family_aligner: Any | None = None,
) -> CombinedRun:
    """Run the stages of a combining strategy (module docstring) on an accepted input and return what the final gate needs.

    ``limit_for(tool)`` makes the time limit of one stage (each stage gets its own budget: a limit starts counting when it is made); ``progress`` is told of each stage; ``host_stage``
    (T564) runs the host-model step at its place in the order and returns its result (``None``: the run did not ask for host models, and the report says so). ``related_species`` (T566)
    holds what the projection needs (``--offline``, the cache directory); ``None``: the caller did not ask for the projection, and the report says so. ``family_scorer`` and ``family_aligner`` stand in for
    the family-domain choice's HMM search and miniprot in a test (T570).
    A tool that fails is recorded, never raised: a failed predictor or evidence tool degrades the step, a failed consensus fails it. The files are those of §6.
    """
    if strategy not in COMBINED_STRATEGIES:
        raise ValueError(f"{strategy!r} is not a combining strategy; they are {', '.join(COMBINED_STRATEGIES)}")
    if not guard.accepted or guard.sequence is None or guard.record_id is None:
        raise ValueError("only an input the guard accepted is predicted")
    progress = progress or SilentProgress()
    settings = combined_settings()
    consensus_tool = COMBINED_STRATEGIES[strategy]
    consensus_label = CONSENSUS_LABELS[consensus_tool]
    rescue_params = RescueParameters.from_defaults()
    gate_params = GateParameters.from_defaults()
    sequence, seqid = guard.sequence, guard.record_id
    members: list[GenePredictionMember] = []
    runs: list[GenePredictorRun] = []
    results: dict[str, Any] = {}

    # 1. the predictors
    pool_models: dict[str, list[GateModel]] = {}
    rejected_before: list[Any] = []
    pregate: dict[str, Any] = {}
    for tool in settings["predictors"]:
        label = PREDICTOR_LABELS[tool]
        if tool == "annevo" and annevo_opted_out():
            members.append(GenePredictionMember(tool=tool, label=label, role="predictor", installed=False, run=False, opted_out=True))
            progress.note(f"{label} is opted out at setup (funsuite setup --skip annevo): it is not part of this run")
            continue
        progress.begin(f"{label} gene prediction (upstream predictor, own process)")
        result = PREDICTOR_RUNNERS[tool](guard, output_dir, cpus=cpus, limit=limit_for(tool), required=False)
        results[tool] = result
        members.append(GenePredictionMember(tool=tool, label=label, role="predictor", installed=True, run=True))
        runs.append(result.run)
        if result.answered:
            gated = apply_gate(result.candidates, sequence, gate_params)
            pool_models[tool] = list(gated.kept)
            rejected_before.extend(gated.rejected)
            pregate[tool] = {"candidates": gated.candidates, "genes": gated.genes, "kept": len(gated.kept), "rejected": len(gated.rejected), "rejected_by_rule": gated.rejected_by_rule()}
            progress.end(
                f"{result.transcripts} candidate transcript(s) in {result.genes} gene(s); {len(gated.kept)} intact after the gate, {len(gated.rejected)} rejected ({_secs(result.run, 1)} s)"
            )
        else:
            progress.end(f"FAILED: {result.reason.splitlines()[0] if result.reason else 'no reason recorded'}")

    # 2. the protein evidence
    progress.begin("MetaEuk protein search (upstream tool, own process)")
    metaeuk: SearchResult = run_metaeuk_search(guard, output_dir, cpus=cpus, limit=limit_for("metaeuk"), required=False)
    results["metaeuk"] = metaeuk
    members.append(GenePredictionMember(tool="metaeuk", label="MetaEuk", role="protein_evidence", installed=True, run=True))
    runs.append(metaeuk.run)
    if metaeuk.answered:
        progress.end(f"{metaeuk.run.parameters['calls']} call(s), {metaeuk.run.parameters['predictions']} prediction(s), {metaeuk.run.parameters['preselected_orthodb_proteins']} OrthoDB protein(s) pre-selected ({_secs(metaeuk.run, 0)} s)")
    else:
        progress.end(f"FAILED: {metaeuk.reason.splitlines()[0] if metaeuk.reason else 'no reason recorded'}")
    progress.begin("miniprot protein alignment (upstream tool, own process)")
    if metaeuk.answered:
        miniprot: MiniprotResult | None = run_miniprot(guard, output_dir, cpus=cpus, limit=limit_for("miniprot"), required=False)
        runs.append(miniprot.run)
    else:
        miniprot = None
        runs.append(_failed_dependency("miniprot", "miniprot", "MetaEuk did not answer: its pre-selection of the OrthoDB proteins is miniprot's input"))
    results["miniprot"] = miniprot
    members.append(GenePredictionMember(tool="miniprot", label="miniprot", role="protein_evidence", installed=True, run=True))
    if miniprot is not None and miniprot.answered:
        by_class = miniprot.run.parameters["alignments_by_class"]
        progress.end(f"{miniprot.run.parameters['alignments']} alignment(s): {by_class['intact']} intact, {len(miniprot.run.parameters['lesions']['calls'])} lesion call(s) ({_secs(miniprot.run, 1)} s)")
    else:
        progress.end("FAILED: " + (miniprot.reason.splitlines()[0] if miniprot is not None and miniprot.reason else runs[-1].reasons[0].reason))
    miniprot_ok = miniprot is not None and miniprot.answered
    alignments = list(miniprot.alignments) if miniprot_ok else []
    classes = dict(miniprot.classes) if miniprot_ok else {}

    # 2b. starfish's gene families (T569; always run since T628, `--starfish` is a no-op): evidence on the sequence, run before the combination and never a source of genes. Its failure is recorded
    # (the step is degraded: starfish is never required); `finish_step` makes the captain calls once the genes are final.
    starfish: StarfishFamiliesResult | None = starfish_stage() if starfish_stage is not None else None

    # 2c. the Pfam domain scan of the DNA (T567; every combined run): evidence on the sequence, run before the combination and never a source of genes. Its failure is recorded
    # (the step is degraded: the scan is never required); `finish_step` merges the hits into domain loci once the genes are final.
    pfam: PfamScanResult | None = pfam_stage() if pfam_stage is not None else None

    # 3. the consensus
    order = {tool: index for index, tool in enumerate(settings["predictors"])}
    pool = [contender_of(model, order[tool]) for tool, models in pool_models.items() for model in models]
    consensus_contenders: list[Contender] = []
    tsebra_scores: Mapping[tuple[str, str], Mapping[str, float]] = {}
    progress.begin(f"{consensus_label} consensus (upstream tool, own process)")
    if not pool:
        reason = "no predictor gave an intact model: there is nothing to combine"
        members.append(GenePredictionMember(tool=consensus_tool, label=consensus_label, role="consensus", installed=True, run=False))
        runs.append(GenePredictorRun(tool=consensus_tool, label=consensus_label, role="consensus", state="not_requested", reasons=[StepStatusReason(reason=reason, count=1)]))
        progress.end(f"not run: {reason}")
        consensus_result: TsebraResult | EvmResult | None = None
    elif consensus_tool == "tsebra":
        hints = hints_from_alignments(alignments, classes) if miniprot_ok else []
        consensus_result = run_tsebra(pool_models, hints, seqid=seqid, output_dir=output_dir, cpus=cpus, limit=limit_for("tsebra"), required=True)
        members.append(GenePredictionMember(tool=consensus_tool, label=consensus_label, role="consensus", installed=True, run=True))
        runs.append(consensus_result.run)
        if consensus_result.answered:
            wanted = {(item.tool, item.candidate_id) for item in consensus_result.selected}
            consensus_contenders = [item for item in pool if item.key in wanted]
            tsebra_scores = consensus_result.scores
            progress.end(consensus_result.run.note or "")
        else:
            progress.end(f"FAILED: {consensus_result.reason.splitlines()[0] if consensus_result.reason else 'no reason recorded'}")
    else:
        tracks = [path for source in (metaeuk, miniprot) if source is not None and source.answered for role, path in source.files.items() if role == "evm_track_gff3"]
        consensus_result = run_evm(
            pool_models,
            tracks,
            sequence_file=output_dir / "input" / f"{safe_file_name(seqid)}.fa",
            seqid=seqid,
            length=guard.length or 0,
            output_dir=output_dir,
            cpus=cpus,
            limit=limit_for("evm"),
            required=True,
        )
        members.append(GenePredictionMember(tool=consensus_tool, label=consensus_label, role="consensus", installed=True, run=True))
        runs.append(consensus_result.run)
        if consensus_result.answered:
            gated = apply_gate(consensus_result.candidates, sequence, gate_params)
            rejected_before.extend(gated.rejected)
            pregate["evm"] = {"candidates": gated.candidates, "genes": gated.genes, "kept": len(gated.kept), "rejected": len(gated.rejected), "rejected_by_rule": gated.rejected_by_rule()}
            consensus_contenders = [contender_of(model, 100) for model in gated.kept]
            progress.end((consensus_result.run.note or "") + f"; {len(gated.kept)} intact after the gate")
        else:
            progress.end(f"FAILED: {consensus_result.reason.splitlines()[0] if consensus_result.reason else 'no reason recorded'}")
    consensus_failed = consensus_result is not None and not consensus_result.answered
    results[consensus_tool] = consensus_result

    # 4. the host-model step (T564)
    host: HostModelsResult | None = None
    if host_stage is not None:
        host = host_stage()
    else:
        placeholder = not_requested_result()
        members.append(placeholder.member)
        runs.append(placeholder.run)

    # 5. the curation of the consensus with the host models (T565), then the rescue (and the reduction of the consensus to one model per locus)
    progress.begin("Selection and rescue (FunSuite rules: funsuite-heuristic:host-curation, funsuite-heuristic:supported-rescue)")
    alignment_prints = [_footprint_of_alignment(a) for a in alignments if classes.get(a.alignment_id) == "intact"]
    lesion_prints = [_footprint_of_alignment(a) for a in alignments if classes.get(a.alignment_id) == "lesion_called"]
    curation_params = CurationParameters.from_defaults()
    curation_state, curation_reason = _curation_state(host, consensus_failed)
    selection = HostSelection(())
    curated = CurationOutcome(consensus=tuple(consensus_contenders), protected=(), replaced=(), actions=())
    if curation_state == "applied":
        assert host is not None
        selection = select_host_models(host.candidates, sequence, curation_params, gate_params)
        curated = curate(consensus_contenders, selection.models, alignment_prints, curation_params)
        progress.note(
            f"host-model curation: {len(selection.models)} intact host model(s) take part; "
            + (", ".join(f"{count} {kind}" for kind, count in sorted(curated.count_by_kind().items())) or "no change")
        )
    outcome = combine(pool, [] if consensus_failed else list(curated.consensus), alignment_prints, lesion_prints, rescue_params, protected=curated.protected, replaced=curated.replaced)
    if consensus_failed:
        # a failed consensus fails the step (it is required): nothing is rescued in its place, and no gene is written
        outcome = CombinationOutcome(kept=(), lost=(), assessments=outcome.assessments, parameters=rescue_params)
    by_stage, by_kind = outcome.kept_by_stage(), outcome.kept_by_kind()
    progress.end(
        f"{len(outcome.kept)} model(s) kept: {by_stage[STAGE_CONSENSUS]} by the consensus, {by_stage.get(STAGE_CURATION, 0)} by the host-model curation, {by_kind['single_source']} single-source and {by_kind['supported_rescue']} supported by the rescue; "
        f"{sum(1 for item in outcome.lost if not item.lost.identical)} intact model(s) not kept (unsupported_candidates.tsv), {sum(1 for item in outcome.lost if item.lost.identical)} copy(ies) of a kept gene"
    )

    # 6. the related-species projection (T566): intact projected models in the loci that are still empty
    if related_species is None:
        projection = not_requested_outcome("the caller did not ask for the related-species projection")
    elif consensus_failed:
        projection = not_requested_outcome("the consensus failed: nothing is projected", state="skipped")
    else:
        progress.begin("Related-species projection (miniprot alignments of related species' proteins; NCBI proteomes only when the partition lacks the genus)")
        hints = read_hints(guard.sequence_file, guard.file_format, guard.organism)
        projection = project_related_species(
            guard,
            output_dir,
            kept=[item.assessment.contender for item in outcome.kept],
            alignments=alignments,
            classes=classes,
            options=related_species,
            cpus=cpus,
            limit=limit_for("projection"),
            tax_id=hints.tax_id,
            taxon_source=TAXON_SOURCE_RECORD,
            organism_name=hints.organism,
            progress=progress.note,
        )
        failed = projection.run.state == "failed"
        record = projection.record
        progress.end(
            ("FAILED: " + projection.run.reasons[0].reason)
            if failed and projection.run.reasons
            else f"{record.adopted} gene(s) adopted from {record.candidates} projected model(s); closeness {record.closeness}; NCBI fallback {record.ncbi_fallback} ({_secs(projection.run, 1)} s)"
        )
    members.append(projection.member)
    runs.append(projection.run)
    rejected_before.extend(projection.rejected)

    # 6b. the family-domain choice at the loci of starfish's families (T570): among the gate-passing candidates the most complete family domain; never a gene from a domain
    family: FamilyChoiceResult | None = None
    host_by_key: dict[tuple[str, str], HostModel] = {item.key: item for item in selection.models} if curation_state == "applied" else {}
    star_ok, pfam_ok = bool(getattr(starfish, "answered", False)), bool(getattr(pfam, "answered", False))
    if not consensus_failed and (star_ok or pfam_ok):
        outweighed = {action.host.key for action in curated.actions if action.kind == KIND_CONFLICT}
        kept_now = [item.assessment.contender for item in outcome.kept] + projection.contenders
        family = run_family_choice(
            guard,
            output_dir,
            cpus=cpus,
            limit_for=limit_for,
            starfish_loci=starfish.loci if star_ok else (),
            pfam_hits=pfam.hits if pfam_ok else (),
            kept=kept_now,
            pool=pool,
            host_models=[item.contender for item in selection.models if item.key not in outweighed],
            projections=_projection_contenders(projection, guard.sequence, gate_params),
            alignments=alignments,
            classes=classes,
            starfish_answered=star_ok,
            scorer=family_scorer,
            aligner=family_aligner,
            progress=progress.note,
        )
        if family.state == "failed":
            progress.note(f"family-domain choice FAILED, the combination's models stay: {family.reason}")
    replaced_keys = set(family.replaced) if family is not None else set()

    # what the final gate and the report need
    index = _structure_index(pool)
    assessments = dict(outcome.assessments)  # T767: every kept model's support is made by `rescue.assess`; a model the combination never held (the family-domain choice's) is assessed on demand
    extras: dict[tuple[str, str], GeneExtra] = {}
    curation: list[CurationSeed] = []
    action_of: dict[tuple[str, str], CurationAction] = {}
    for action in curated.actions:
        if action.kind in (KIND_HOST_RECOVERED, KIND_HOST_CORRECTED, KIND_CONFIRMED):
            action_of.setdefault(action.kept.key, action)
        elif action.kind == KIND_CONFLICT:
            for prediction in action.predictions:
                action_of.setdefault(prediction.key, action)
    for item in outcome.kept:
        a = item.assessment
        if a.key in replaced_keys:
            continue  # a model chosen by the family-domain choice takes its place (below)
        action = action_of.get(a.key)
        sources = _sources_of(item, index)
        if action is not None and action.kind == KIND_CONFIRMED:
            sources = (*sources, PredictedGeneSource(tool=HOST_TOOL, method=action.host.candidate.method, candidate_id=action.host.candidate.candidate_id))
        support = _support_of(a, protein_evidence=miniprot_ok)
        extras[a.key] = GeneExtra(
            sources=sources,
            support=support,
            flags=("single_source",) if a.single_source and item.stage != STAGE_CURATION else (),
            curation=action.kind if action is not None else item.kind if item.stage == STAGE_RESCUE else None,  # type: ignore[arg-type]
            host_source=action.host.source if action is not None else None,  # type: ignore[arg-type]
        )
        if item.stage == STAGE_RESCUE:
            curation.append(CurationSeed(key=a.key, kind=item.kind, reason=_reason_for(item), intact_alignments=support.protein_alignments_intact))  # type: ignore[arg-type]
    for decision in projection.adopted:
        adopted_model = decision.gated  # T652: its own name; `gated` is the outcome of `apply_gate` (a predictor's or the consensus's candidates) everywhere else in this function
        assert adopted_model is not None
        key = (adopted_model.candidate.tool, adopted_model.candidate.candidate_id)
        if key in replaced_keys:
            continue
        origin = decision.model.provenance()
        support = _support_of(
            _assessment_of(contender_of(adopted_model, 200), assessments, pool, alignment_prints, lesion_prints, rescue_params), protein_evidence=miniprot_ok, at_least=decision.model.references
        )
        extras[key] = GeneExtra(
            sources=(PredictedGeneSource(tool=PROJECTED_TOOL, method=adopted_model.candidate.method, candidate_id=adopted_model.candidate.candidate_id),),
            support=support,
            curation="homology_projected",
            projected_from=origin,
        )
        curation.append(
            CurationSeed(
                key=key,
                kind="homology_projected",
                reason=_projection_reason(decision.model),
                intact_alignments=support.protein_alignments_intact,
                details={"projected_from": origin, "method": METHOD},
            )
        )
    kept_contenders = [item.assessment.contender for item in outcome.kept]
    unsupported_family: list[UnsupportedEntry] = []
    if family is not None:
        projected_origin = {f"{PROJECTED_TOOL}|{d.model.candidate.candidate_id}": d.model.provenance() for d in projection.decisions}
        for site in family.sites:
            if site.chosen is None:
                continue
            chosen = site.chosen
            info = PredictedGeneFamily(
                families=list(site.choice.families),
                domain_coverage=site.choice.chosen_coverage,
                profile=site.coverage.profile if site.coverage else None,
                choice=site.choice.outcome,  # type: ignore[arg-type]
                site=site.choice.site,
            )
            if chosen.key in extras and site.choice.outcome == "kept":
                extras[chosen.key] = replace(extras[chosen.key], family=info)
                continue
            if chosen.key in extras:
                continue
            support = _support_of(
                _assessment_of(chosen, assessments, pool, alignment_prints, lesion_prints, rescue_params),
                protein_evidence=miniprot_ok,
                at_least=_alignments_behind(chosen, projected_origin),
            )
            extras[chosen.key] = _family_extra(chosen, index, host_by_key, projected_origin, info, support)
            curation.append(
                CurationSeed(
                    key=chosen.key,
                    kind="family_domain_choice",
                    reason=f"{site.choice.reason}. {FAMILY_DOMAIN_CHOICE_METHOD}",
                    intact_alignments=support.protein_alignments_intact,
                    host_source=host_by_key[chosen.key].source if chosen.key in host_by_key else None,  # type: ignore[arg-type]
                    details={"method": FAMILY_DOMAIN_CHOICE_METHOD},
                )
            )
            if site.kept is not None:
                unsupported_family.append(
                    UnsupportedEntry(
                        tool=site.kept.tool, candidate_id=site.kept.candidate_id, start=site.kept.start, end=site.kept.end, strand=site.kept.strand,
                        reason=f"replaced at a family locus by {chosen.tool} {chosen.candidate_id}: {site.choice.reason}", winner=chosen.key,
                    )
                )
        curation.extend(seed for site in family.sites if (seed := _host_conflict_seed(site, host_by_key)) is not None)
    for action in curated.actions:
        recorded = outcome.assessments[action.kept.key].protein_alignments if miniprot_ok and action.kept.key in outcome.assessments else None  # not 0 when miniprot gave no alignments to count
        curation.append(_seed_of_action(action, recorded))
    if curation_state == "applied" and host is not None:
        curation.extend(_seed_of_defect(item, kept_contenders) for item in host_defects(host.lifted))
    unsupported = [
        UnsupportedEntry(
            tool=lost.lost.assessment.contender.tool,
            candidate_id=lost.lost.assessment.contender.candidate_id,
            start=lost.lost.assessment.contender.start,
            end=lost.lost.assessment.contender.end,
            strand=lost.lost.assessment.contender.strand,
            reason=lost.lost.reason,
            winner=lost.lost.winner.key,
        )
        for lost in outcome.lost
        if not lost.lost.identical
    ]
    if family is not None:
        # a model the family-domain choice chose is kept, not unsupported; a model that lost to a replaced model lost to the one that replaced it
        chosen_keys = {winner.key for winner in family.replaced.values()} | {item.key for item in family.adopted}
        successor = {key: winner.key for key, winner in family.replaced.items()}
        unsupported = [replace(entry, winner=successor.get(entry.winner, entry.winner)) for entry in unsupported if (entry.tool, entry.candidate_id) not in chosen_keys]
        unsupported += unsupported_family
    consensus_keys = {item.key for item in consensus_contenders}
    table = write_combination_table(candidates_directory(output_dir) / COMBINATION_TABLE, outcome, consensus_keys, tsebra_scores, family)

    complete_unused = sum(
        1
        for candidate in (miniprot.candidates if miniprot_ok else ())
        if not any(
            other.strand == candidate.strand and other.start <= candidate.end and other.end >= candidate.start and _shares_coding(candidate, other)
            for other in (item.assessment.contender for item in outcome.kept)
        )
    )
    metadata = {
        "strategy": strategy,
        "method": RESCUE_METHOD,
        "stages": [*(m.tool for m in members if m.role == "predictor" and m.run), "metaeuk", "miniprot", consensus_tool, "host_models", "rescue", PROJECTION_TOOL, "gate"],
        "consensus": {"tool": consensus_tool, "label": consensus_label, "state": runs[[r.tool for r in runs].index(consensus_tool)].state},
        "rescue": rescue_params.as_record(),
        "pool_models": {tool: len(models) for tool, models in pool_models.items()},
        "pregate": pregate,
        "selected_by_consensus": len(consensus_contenders),
        "kept_by_stage": by_stage,
        "kept_by_kind": by_kind,
        "single_source_genes": sum(1 for item in outcome.kept if item.assessment.single_source),
        "not_kept": dict(Counter(item.stage for item in outcome.lost if not item.lost.identical)),
        "same_as_kept": sum(1 for item in outcome.lost if item.lost.identical),
        "protein_evidence": {
            "intact_alignments": len(alignment_prints),
            "lesion_called_alignments": len(lesion_prints),
            "complete_miniprot_models_in_no_kept_gene": complete_unused,
        },
        "table": f"candidates/{COMBINATION_TABLE}",
        "curation": _curation_metadata(curation_state, curation_reason, curation_params, selection, curated, host, curation),
        "slots": {"host_curation": curation_state, PROJECTION_TOOL: projection.record.state, "family_domain_choice": "not_requested" if family is None else family.state},
        **(
            {"family_domain_choice": {"state": family.state, "loci": len(family.loci), "sites": len(family.sites), "replaced": len(family.replaced), "adopted": len(family.adopted), "method": FAMILY_DOMAIN_CHOICE_METHOD}}
            if family is not None
            else {}
        ),
        "projection": {"state": projection.record.state, "adopted": projection.record.adopted, "candidates": projection.record.candidates, "table": f"candidates/{PROJECTION_TABLE}"},
    }
    record = CombinationRecord(
        extras=extras,
        curation=curation,
        unsupported=unsupported,
        rejected_before=tuple(rejected_before),
        metadata=metadata,
        extra_files={"combination": table, **projection.files},
        related_species=projection.record if related_species is not None else None,
        family_choice=family,
    )
    return CombinedRun(
        strategy=strategy,
        members=tuple(members),
        runs=tuple(runs),
        candidates=tuple(item.model.candidate for item in _final_kept(outcome, projection, family)),
        lesions=tuple(miniprot.lesion_alignments) if miniprot_ok else (),
        lesions_assessed=miniprot_ok,
        combination=record,
        host=host,
        metadata=metadata,
        starfish=starfish,
        pfam=pfam,
        results=results,
    )


def _final_kept(outcome: CombinationOutcome, projection: Any, family: FamilyChoiceResult | None) -> list[Contender]:
    """The models the run keeps before the final gate: the combination's and the projection's, with the family-domain choice's replacements and adoptions (T570)."""
    kept = [item.assessment.contender for item in outcome.kept] + projection.contenders
    return family.final_kept(kept) if family is not None else kept


def _projection_contenders(projection: Any, sequence: str, params: GateParameters) -> list[Contender]:
    """Every gate-passing related-species projection (adopted or not): a candidate of the family-domain choice. The adopted ones are gated already; the others are gated here, one at a time."""
    found: list[Contender] = []
    for decision in projection.decisions:
        gated = decision.gated
        if gated is None:
            result = apply_gate([decision.model.candidate], sequence, params)
            gated = result.kept[0] if result.kept else None
        if gated is not None:
            found.append(contender_of(gated, 200))
    return found


def _host_of_site(site: SiteResult, host_by_key: Mapping[tuple[str, str], HostModel]) -> HostModel | None:
    """The host model the family-domain choice outweighed at ``site`` (T652): ``SiteResult.host``, the contender :func:`~funsuite_bgc_np.gene_prediction.family_loci.pick` named (the host model
    with the highest domain coverage of a site whose host models all lie more than the tolerance below the best), looked up among the host models of the step. ``None`` when the site is no host
    conflict or the step has no such host model. It is not read from the choice record's listing, which is in position order and holds at most ``max_listed_candidates`` candidates."""
    if site.host is None:
        return None
    return host_by_key.get(site.host.key)


def _host_conflict_seed(site: SiteResult, host_by_key: Mapping[tuple[str, str], HostModel]) -> CurationSeed | None:
    """The ``host_model_conflict`` record of a family site whose host model was outweighed by domain coverage (T570): ``None`` for a site that is no host conflict, has no chosen model, or whose
    outweighed host model the host-model step does not hold."""
    if not site.choice.host_conflict or site.chosen is None:
        return None
    site_host = _host_of_site(site, host_by_key)
    if site_host is None:
        return None
    return CurationSeed(
        key=site.chosen.key,
        kind=KIND_CONFLICT,  # type: ignore[arg-type]
        reason=(
            f"The host model {site_host.candidate.candidate_id} lies at a family locus ({', '.join(site.choice.families)}) and its domain coverage is more than the tolerance below the best "
            f"candidate's (domain_incomplete): {site.choice.reason}. {FAMILY_DOMAIN_CHOICE_METHOD}"
        ),
        start=site_host.contender.start, end=site_host.contender.end, strand=site_host.contender.strand, host_source=site_host.source,  # type: ignore[arg-type]
        details={**_host_details(site_host), "method": FAMILY_DOMAIN_CHOICE_METHOD},
    )  # fmt: skip


def _alignments_behind(chosen: Contender, origins: Mapping[str, Any]) -> int:
    """How many intact miniprot alignments a model the family-domain choice chose is known to rest on beyond the run's own list (T767): a projected model's ``references`` (its
    ``ProjectedFrom`` in ``origins``), ``1`` for a repaired projection (made from one intact alignment, which may be of the family references' separate miniprot search), else ``0``."""
    if chosen.tool == PROJECTED_TOOL:
        origin = origins.get(f"{chosen.tool}|{chosen.candidate_id}")
        return int(origin.references or 0) if origin is not None else 0
    return 1 if chosen.tool == REPAIRED_TOOL else 0


def _family_extra(
    chosen: Contender,
    index: Mapping[Any, Sequence[Contender]],
    host_by_key: Mapping[tuple[str, str], HostModel],
    origins: Mapping[str, Any],
    info: PredictedGeneFamily,
    support: PredictedGeneSupport,
) -> GeneExtra:
    """What the report records of a model the family-domain choice put in place of the combination's (or in an empty locus). ``support`` is made by :func:`_support_of`, as for every kept gene."""
    candidate = chosen.model.candidate
    same = [other for other in index.get((chosen.strand, chosen.footprint.segments), ()) if other.key != chosen.key]
    sources = [PredictedGeneSource(tool=candidate.tool, method=candidate.method, candidate_id=candidate.candidate_id)]
    sources += [PredictedGeneSource(tool=o.tool, method=o.model.candidate.method, candidate_id=o.candidate_id) for o in same]
    return GeneExtra(
        sources=tuple(sources),
        support=support,
        curation="family_domain_choice",
        host_source=host_by_key[chosen.key].source if chosen.key in host_by_key else None,  # type: ignore[arg-type]
        projected_from=origins.get(f"{chosen.tool}|{chosen.candidate_id}") if chosen.tool == PROJECTED_TOOL else None,
        family=info,
    )


def _projection_reason(model: Any) -> str:
    """The sentence of a ``homology_projected`` record: the protein, its organism and rank, the alignment and the rule."""
    origin = model.origin
    where = {"same_species": "the same species", "same_genus": "the same genus", "same_family": "the same family", "other": "another species of the partition", "unknown": "a species of the partition (the input's taxon is not recorded, so no species is closer)"}[
        origin.rank
    ]
    return (
        f"A locus that no model of the run holds. The protein {origin.protein} of {origin.organism or 'an organism the source does not name'} ({where}; {origin.source}) aligns over "
        f"{model.query_coverage:.0%} of its length at {model.identity:.1%} identity as a complete intact model of {model.cds_length} nt ({model.references} aligned protein(s) give this structure); "
        f"adopted by the related-species projection, closest relative first. {METHOD}"
    )


def _shares_coding(candidate: GeneCandidate, contender: Contender) -> bool:
    """Whether a candidate's CDS shares a coding base with a kept model (the same strand; frame ignored)."""
    return overlaps(make_footprint([(part.start, part.end) for part in candidate.segments], candidate.strand, 0), contender.footprint)


# ---------------------------------------------------------------------------------------------
# The host-model curation's records (T565)
# ---------------------------------------------------------------------------------------------


def _curation_state(host: HostModelsResult | None, consensus_failed: bool) -> tuple[str, str | None]:
    """``(state, reason)`` of the curation slot: ``not_requested`` (the run did not ask for host models), ``skipped`` (it did, and none can be used, or the consensus failed) or ``applied``."""
    if host is None or host.record.status == "not_requested":
        return "not_requested", "the run did not ask for host-genome models"
    if host.record.status != "used":
        return "skipped", f"host models: {host.record.status}" + (f" ({host.record.reason})" if host.record.reason else "")
    if consensus_failed:
        return "skipped", "the consensus failed: nothing is curated"
    return "applied", None


def _host_details(action_host: Any) -> dict[str, Any]:
    return {**candidate_facts(action_host.candidate), "host_structure": structure_text(action_host.contender.footprint), "method": CURATION_METHOD}


def _seed_of_action(action: CurationAction, support: int | None) -> CurationSeed:
    """The curation record of one decision about a host model (:class:`~funsuite_bgc_np.gene_prediction.curation.CurationAction`)."""
    host = action.host
    details = _host_details(host)
    if action.predictions:
        first = action.predictions[0]
        details.update(
            prediction_tool=first.tool,
            prediction_candidate_id=first.candidate_id,
            prediction_structure=structure_text(first.footprint),
            host_alignments=action.host_alignments,
            prediction_alignments=action.prediction_alignments,
        )
        if action.kind == KIND_HOST_CORRECTED:
            details["replaced"] = [f"{item.tool} {item.candidate_id}" for item in action.predictions]
    return CurationSeed(
        key=action.kept.key,
        kind=action.kind,  # type: ignore[arg-type]
        reason=action.reason,
        intact_alignments=support,
        start=host.contender.start,
        end=host.contender.end,
        strand=host.contender.strand,
        host_source=host.source,  # type: ignore[arg-type]
        details=details,
    )


def _seed_of_defect(lifted: Any, kept: Sequence[Contender]) -> CurationSeed:
    """The record of a host model that fails the gate on the host sequence itself: the host annotation is incomplete or wrong. ``kept`` are the models the step kept; the one that lies at the locus, if any, is named."""
    candidate = lifted.candidate
    names = "/".join(part for part in (candidate.attributes.get("locus_tag"), candidate.attributes.get("protein_id")) if part) or candidate.candidate_id
    source = str(candidate.attributes.get("host_source") or "user_supplied")
    footprint = make_footprint([(part.start, part.end) for part in candidate.segments], candidate.strand, 0)
    at_locus = next((item for item in kept if item.strand == candidate.strand and overlaps(footprint, item.footprint)), None)
    where = (
        f"The kept model {at_locus.tool} {at_locus.candidate_id} ({at_locus.start}-{at_locus.end}) lies at this locus."
        if at_locus is not None
        else "No kept model lies at this locus."
    )
    reason = (
        f"The {source} host model {names} fails the intact-model gate on the host sequence itself ({lifted.rule}: {lifted.reason}): the host annotation is incomplete or wrong here. "
        f"It is never adopted. {where} {CURATION_METHOD}"
    )
    details = {
        **candidate_facts(candidate),
        "host_structure": ",".join(f"{part.start}-{part.end}" for part in candidate.segments),
        "rule": lifted.rule,
        "value": lifted.value,
        "method": CURATION_METHOD,
    }
    return CurationSeed(
        key=at_locus.key if at_locus is not None else None,
        kind=KIND_DEFECT,  # type: ignore[arg-type]
        reason=reason,
        start=candidate.start,
        end=candidate.end,
        strand=candidate.strand,
        host_source=source,  # type: ignore[arg-type]
        details=details,
    )


def _curation_metadata(
    state: str,
    reason: str | None,
    params: CurationParameters,
    selection: HostSelection,
    curated: CurationOutcome,
    host: HostModelsResult | None,
    seeds: Sequence[CurationSeed],
) -> dict[str, Any]:
    """``metadata.combination.curation``: the state, the numbers of the rules and what the curation decided (counts by kind, the host models that did not take part and why)."""
    record: dict[str, Any] = {"state": state, "method": CURATION_METHOD, "parameters": params.as_record()}
    if reason:
        record["reason"] = reason
    if state != "applied":
        return record
    kinds = Counter(seed.kind for seed in seeds if seed.kind in (KIND_HOST_RECOVERED, KIND_HOST_CORRECTED, KIND_CONFIRMED, KIND_CONFLICT, KIND_DEFECT))
    record.update(
        host_models_intact=len(host.candidates) if host is not None else 0,
        host_models_used=len(selection.models),
        host_models_not_used=dict(Counter(item.reason for item in selection.not_used)),
        by_kind={kind: kinds[kind] for kind in (KIND_HOST_RECOVERED, KIND_HOST_CORRECTED, KIND_CONFIRMED, KIND_CONFLICT, KIND_DEFECT) if kinds[kind]},
        predictions_replaced=len(curated.replaced),
        protected=len(curated.protected),
    )
    return record
