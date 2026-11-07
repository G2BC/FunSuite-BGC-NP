"""Re-assemble a BGC's A-domain structure with the curated substrates, as a ranked alternative (T617, the user's decision of 2026-10-31: **in the curated join**).

**Why here.** T602 recorded MIBiG's A-domain substrates beside Chemical Structure's predictor calls (``curated_substrate_calls``) where the curated module architecture equals the predicted A
domains. Assembling a structure with them needs RAIChU, which is importable only in ``funsuite-raichu``, while the join (``curated_join.py``) runs in the root environment and reads both
reports. Chemical Structure must not read BGC Annotate and its report is the benchmark, so the re-assembly is a step of the join: the join (root environment) writes a request and starts
**one subprocess of the RAIChU environment** (``FUNSUITE_RAICHU_ENV``, :func:`~funsuite_bgc_np.setup_tools.chemical_structure_python`: the way the web runner starts ``funsuite chemical-structure``),
which runs ``python -m funsuite_bgc_np.curated_reassembly <request> <result>`` (:func:`worker_main`) and assembles every due BGC with RAIChU's own assembly, the call that makes the headline and
its alternatives (:meth:`RaichuRunner.predict_structure` with ``forced_domains``, T234/T238). FunSuite builds no chemistry.

**What is assembled** (:func:`plan_choices`, :func:`due`): an entry whose architecture check matched and whose route is ``A_ASSEMBLE`` with a structure assembled by RAIChU; each predicted A domain is
told MIBiG's first substrate for it. A substrate RAIChU has no name for at its module (MIBiG's own spelling is never corrected: ``anthanillic acid`` in BGC0000355; an acid that RAIChU draws only
as a starter, away from the first module) is **named** (``undrawable``) and its module is drawn as RAIChU's wildcard: a partial structure, flagged (T113), never another substrate. An assembly
RAIChU drew with other substrates than the ones asked for is an error, not a structure (:func:`check_modules`, as T234's ``_unrealised_choices``).

**What it is not.** A :class:`~funsuite_bgc_np.consolidation.models.CuratedReassembly` is a ranked alternative (``rank`` 1, ``score_type`` ``curated``) recorded in the join's entry and in the dataset's
``structure_prediction.curated_reassembly``; ``predicted_structure_smiles`` and every other field Chemical Structure wrote are untouched, and the SMILES is withheld from every scorer and service
(T113, T230, decision D-C1). A missing RAIChU environment is a loud failure before anything is written (:func:`preflight`), never a silent skip; a join asked for no re-assembly records
``not_requested`` with the reason.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from .consolidation.models import (
    ChemicalStructureReport,
    CuratedReassembly,
    CuratedReassemblyChoice,
    CuratedSubstrateCall,
    StructureCompleteness,
    StructureOfRecordEntry,
    StructureOfRecordReport,
    TierAStructurePrediction,
)
from .reporting import TimeLimit, run_process
from .structure_routing import structure_scope_for

logger = logging.getLogger(__name__)

METHOD = "funsuite-heuristic:curated-reassembly"
#: The producer of a curated substrate the worker tells RAIChU (a ``tool`` of the domain copy; the call is MIBiG's).
CURATED_TOOL = "curated:mibig"

#: Why no scorer or service reads a re-assembly: the same consumers and the same rule as an alternative assembly of T234 (``assembly_alternatives.ALTERNATIVE_WITHHELD_CONSUMERS``).
WITHHELD_REASON = (
    "a structure re-assembled with curated A-domain substrates is a ranked alternative, not the predicted structure: no scorer or service runs on it "
    "(BGC-MAP, NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI, Deep-PK; T113, T230, board decision 68 D-C1)"
)

#: The ``reassembly`` record of the join's report when the join was asked to run none.
NOT_REQUESTED_REASON = "the join was asked to make no re-assembly (funsuite curated-join --skip-reassembly)"

#: A runner of the re-assembly: the request in, the result out. The default starts the subprocess of the RAIChU environment; a test stands one in.
Runner = Callable[[dict[str, Any]], dict[str, Any]]


class ReassemblyError(RuntimeError):
    """The re-assembly could not run at all (RAIChU's environment is missing or not ready, the worker crashed, its result is unreadable): the join stops and says so."""


# ---------------------------------------------------------------------------------------------------------------------
# The plan (root environment, pure)
# ---------------------------------------------------------------------------------------------------------------------


def _headline_substrate(prediction: TierAStructurePrediction, domain_id: str) -> str | None:
    for domain in prediction.a_domains:
        if domain.domain_id == domain_id and domain.substrate_drawn is not None:
            return domain.substrate_drawn.raichu_substrate
    return None


def plan_choices(prediction: TierAStructurePrediction, calls: Sequence[CuratedSubstrateCall]) -> list[CuratedReassemblyChoice]:
    """One choice per curated substrate call: what RAIChU is told for it at the domain's module (the first A domain of the line opens it) and whether it can draw it."""
    from .chemical_structure import RaichuRunner, order_domain_features

    ordered = order_domain_features(list(prediction.a_domains))
    starter_id = next((d.domain_id for d in ordered if d.domain_type == "A"), None)
    choices: list[CuratedReassemblyChoice] = []
    for call in calls:
        starter = call.domain_id == starter_id
        mapped = RaichuRunner.map_substrate_at(call.substrate, starter)
        first = call.substrates[0] if call.substrates else {}
        choices.append(
            CuratedReassemblyChoice(
                domain_id=call.domain_id,
                locus_tag=call.locus_tag,
                module=call.module,
                substrate=call.substrate,
                smiles=first.get("smiles"),
                raichu_substrate=mapped,
                drawable=mapped is not None,
                reason=None if mapped is not None else RaichuRunner.why_not_drawable(call.substrate, starter),
                headline_substrate=_headline_substrate(prediction, call.domain_id),
            )
        )
    return choices


def _not_assembled(entry: StructureOfRecordEntry, choices: Sequence[CuratedReassemblyChoice], reason: str, *, status: str = "not_assembled", error: str | None = None) -> CuratedReassembly:
    architecture = entry.curated_architecture
    return CuratedReassembly(
        entry=architecture.entry if architecture is not None else "",
        status=status,  # type: ignore[arg-type]
        choices=list(choices),
        undrawable=[c.substrate for c in choices if not c.drawable],
        reason=reason,
        error=error,
        withheld={},
        method=METHOD,
    )


def due(entry: StructureOfRecordEntry, prediction: TierAStructurePrediction | None) -> tuple[bool, str | None]:
    """``(True, None)`` when ``entry`` is to be re-assembled, else ``(False, why)`` (``(False, None)``: nothing is due, no record is made).

    Due: the architecture check matched and gave substrate calls. Then the record needs a structure RAIChU assembled (route ``A_ASSEMBLE``): any other route runs no RAIChU, and a record
    with no assembled structure (``--skip-raichu``, a failed assembly) has no assembly to vary."""
    architecture = entry.curated_architecture
    if architecture is None or not architecture.matched or not entry.curated_substrate_calls:
        return False, None
    if prediction is None:
        return False, "Chemical Structure has no record of this BGC"
    if prediction.structure_route != "A_ASSEMBLE":
        return False, f"the structure route is {prediction.structure_route or 'not recorded'}: only an A_ASSEMBLE locus runs RAIChU, so none is assembled with the curated substrates"
    if prediction.structure_source != "assembled" or not (prediction.predicted_structure_smiles or "").strip():
        return False, "Chemical Structure's record holds no structure assembled by RAIChU (it was skipped or assembled none), so no assembly is made with the curated substrates"
    return True, None


# ---------------------------------------------------------------------------------------------------------------------
# The answer of the worker (root environment)
# ---------------------------------------------------------------------------------------------------------------------


def check_modules(choices: Sequence[CuratedReassemblyChoice], modules: Sequence[Mapping[str, Any]]) -> str | None:
    """Why RAIChU's assembly is not the one ``choices`` asked for, or ``None`` when it is: its record of each module names the ``domain_id`` and the substrate it drew."""
    from .chemical_structure import RAICHU_SENTINELS

    drawn = {m.get("domain_id"): m for m in modules if isinstance(m, Mapping) and m.get("domain_id")}
    if not drawn:
        return "RAIChU recorded no module for the assembly, so the substrates it used cannot be checked"
    for choice in choices:
        module = drawn.get(choice.domain_id)
        if module is None:
            return f"RAIChU's assembly has no module for {choice.domain_id}, so the curated substrate {choice.substrate} was not applied"
        used = module.get("raichu_substrate")
        if choice.drawable and used != choice.raichu_substrate:
            return f"RAIChU drew {choice.domain_id} with {used!r}, not {choice.raichu_substrate!r}"
        if not choice.drawable and used not in RAICHU_SENTINELS:
            return f"RAIChU drew {choice.domain_id} with {used!r}, but it has no name for {choice.substrate!r} and should have left a wildcard"
    return None


def reassembly_from_result(
    entry: StructureOfRecordEntry, prediction: TierAStructurePrediction, choices: Sequence[CuratedReassemblyChoice], item: Mapping[str, Any] | None
) -> CuratedReassembly:
    """The :class:`CuratedReassembly` of one BGC from the worker's answer ``item`` (``None``: the worker answered nothing for it)."""
    if item is None:
        return _not_assembled(entry, choices, "the RAIChU worker gave no answer for this BGC", error="no answer")
    smiles = (item.get("smiles") or None) if isinstance(item, Mapping) else None
    error = item.get("error")
    if smiles and not error:
        error = check_modules(choices, item.get("modules") or [])
    if not smiles or error:
        return _not_assembled(entry, choices, f"RAIChU assembled no structure with the curated substrates: {error or 'no SMILES'}", error=str(error or "RAIChU produced no SMILES"))
    completeness = item.get("structure_completeness")
    architecture = entry.curated_architecture
    undrawable = [c.substrate for c in choices if not c.drawable]
    return CuratedReassembly(
        entry=architecture.entry if architecture is not None else "",
        status="assembled",
        choices=list(choices),
        undrawable=undrawable,
        smiles=smiles,
        cyclic_smiles=[str(s) for s in item.get("cyclic_smiles") or []],
        structure_completeness=StructureCompleteness.model_validate(completeness) if completeness else None,
        structure_scope=structure_scope_for(smiles),  # T454: RAIChU models no tailoring here either
        same_as_headline=smiles == (prediction.predicted_structure_smiles or "").strip(),
        reason=(
            f"RAIChU left {len(undrawable)} module(s) as wildcard atoms: it has no name for {', '.join(undrawable)}" if undrawable else None
        ),
        structure_method=item.get("structure_method"),
        withheld={consumer: WITHHELD_REASON for consumer in _consumers()},
        method=METHOD,
    )


def _consumers() -> tuple[str, ...]:
    from .assembly_alternatives import ALTERNATIVE_WITHHELD_CONSUMERS

    return tuple(ALTERNATIVE_WITHHELD_CONSUMERS)


def preflight(python: Path | None = None) -> Path:
    """Verify RAIChU where the worker will run (``FUNSUITE_RAICHU_ENV``); a failure raises :class:`ReassemblyError` naming the setup command. Downloads nothing. Returns the interpreter."""
    from .setup_tools import chemical_structure_python, ensure_tools_ready_with, raichu_env_hint

    interpreter = python or chemical_structure_python()
    try:
        ensure_tools_ready_with(interpreter, ["raichu"], hint=raichu_env_hint())
    except RuntimeError as exc:
        raise ReassemblyError(f"The curated re-assembly needs RAIChU (it runs in funsuite-raichu): {exc}") from exc
    return interpreter


def subprocess_runner(consolidated_json: Path, structure_report: Path, *, python: Path | None = None, cpus: int | None = None) -> Runner:
    """The default :data:`Runner`: pre-flight RAIChU's environment, then run :func:`worker_main` there as one subprocess bounded by ``TOOL_TIMEOUTS_MIN["chemical_structure"]``."""

    def run(request: dict[str, Any]) -> dict[str, Any]:
        interpreter = preflight(python)
        with tempfile.TemporaryDirectory(prefix="funsuite-reassembly-") as tmp:
            request_path, result_path = Path(tmp) / "request.json", Path(tmp) / "result.json"
            request_path.write_text(json.dumps({**request, "consolidated_json": str(consolidated_json), "structure_report": str(structure_report)}), encoding="utf-8")
            limit = TimeLimit.start("chemical_structure", tool=f"the curated re-assembly (funsuite_bgc_np.curated_reassembly with {interpreter})")
            done = run_process(
                [str(interpreter), "-m", "funsuite_bgc_np.curated_reassembly", str(request_path), str(result_path)],
                limit=limit,
                capture_output=True,
                text=True,
                env=dict(os.environ),
            )
            if done.returncode != 0:
                tail = "\n".join((done.stderr or done.stdout or "").strip().splitlines()[-12:])
                raise ReassemblyError(f"The curated re-assembly (RAIChU, {interpreter}) exited with {done.returncode}:\n{tail}")
            try:
                return json.loads(result_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ReassemblyError(f"The curated re-assembly wrote no readable result ({result_path}): {exc}") from exc

    return run


def reassemble(
    report: StructureOfRecordReport,
    structure: ChemicalStructureReport,
    runner: Runner | None,
    *,
    consolidated_json: Path | None = None,
    structure_report: Path | None = None,
) -> StructureOfRecordReport:
    """Put a :class:`CuratedReassembly` on every due entry of ``report`` (in place) and the report's ``reassembly`` record.

    ``runner`` ``None``: the join was asked for none; each due entry is ``not_requested``. Otherwise one request carries every BGC that is due, in one worker run; the worker's own answer
    never changes an entry's headline or basis. Entries that are not due keep ``curated_reassembly`` ``None`` unless a matched architecture has a reason to say (route, no assembled structure)."""
    predictions = {p.bgc_id: p for p in structure.predictions}
    items: list[dict[str, Any]] = []
    plans: dict[str, list[CuratedReassemblyChoice]] = {}
    counts = {"assembled": 0, "not_assembled": 0, "not_requested": 0}
    for entry in report.entries:
        prediction = predictions.get(entry.bgc_id)
        ok, why = due(entry, prediction)
        if not ok and why is None:
            continue
        assert prediction is not None or not ok
        choices = plan_choices(prediction, entry.curated_substrate_calls) if prediction is not None else []
        if not ok:
            entry.curated_reassembly = _not_assembled(entry, choices, why or "")
        elif runner is None:
            entry.curated_reassembly = _not_assembled(entry, choices, NOT_REQUESTED_REASON, status="not_requested")
        else:
            plans[entry.bgc_id] = choices
            items.append({"bgc_id": entry.bgc_id, "choices": [c.model_dump(mode="json") for c in choices]})
    status = "not_requested" if runner is None else "no_candidates"
    answer: Mapping[str, Any] = {}
    if items and runner is not None:
        answer = runner({"items": items})
        results = {r.get("bgc_id"): r for r in answer.get("results") or [] if isinstance(r, Mapping)}
        for entry in report.entries:
            if entry.bgc_id in plans:
                entry.curated_reassembly = reassembly_from_result(entry, predictions[entry.bgc_id], plans[entry.bgc_id], results.get(entry.bgc_id))
        status = "ran"
    for entry in report.entries:
        if entry.curated_reassembly is not None:
            counts[entry.curated_reassembly.status] += 1
    report.reassembly = {
        "status": status,
        "interpreter": answer.get("python"),
        "raichu": answer.get("raichu_version"),
        "due": len(items),
        **counts,
        "method": METHOD,
    }
    return report


# ---------------------------------------------------------------------------------------------------------------------
# The worker (RAIChU environment)
# ---------------------------------------------------------------------------------------------------------------------


def assemble_item(predictor: Any, bgc: Any, prediction: TierAStructurePrediction, choices: Sequence[CuratedReassemblyChoice], antismash_dir: Path | None) -> dict[str, Any]:
    """Assemble one BGC with RAIChU: ``prediction``'s domains with every curated substrate forced, nothing else changed. ``predictor`` is a ``ChemicalStructurePredictor``."""
    from .chemical_structure import order_domain_features
    from .consolidation.core_extent import gene_scope_view
    from .chemical_structure import RaichuRunner

    wanted = {c.domain_id: c for c in choices}
    domains = []
    for domain in order_domain_features(list(prediction.a_domains)):
        choice = wanted.get(domain.domain_id)
        if choice is None:
            domains.append(domain)
            continue
        domains.append(
            domain.model_copy(update={"predicted_substrate": choice.substrate, "confidence": None, "tool": CURATED_TOOL, "method": "funsuite-heuristic:curated-module-substrates"})
        )
    scope = (prediction.metadata.get("gene_scope") or {}).get("used") or "envelope"
    runner: RaichuRunner = predictor._raichu
    result = runner.predict_structure(
        bgc=bgc, domains=domains, antismash_dir=antismash_dir, output_svg_dir=None, forced_domains=list(wanted), gene_loci=gene_scope_view(bgc, scope).loci
    )
    details = result.get("details") or {}
    smiles = result.get("smiles")
    completeness = predictor.assess_structure_completeness(smiles, details) if smiles else None
    return {
        "bgc_id": prediction.bgc_id,
        "smiles": smiles,
        "cyclic_smiles": list(result.get("cyclic_smiles") or []),
        "structure_completeness": completeness.model_dump(mode="json") if completeness is not None else None,
        "modules": [{"domain_id": m.get("domain_id"), "raichu_substrate": m.get("raichu_substrate")} for m in details.get("modules", []) if isinstance(m, dict)],
        "error": None if smiles else (details.get("error") or "RAIChU produced no SMILES"),
        "structure_method": f"upstream:raichu@{runner.version}" if smiles else None,
        "warnings": [w for w in result.get("warnings", []) if isinstance(w, dict)],
    }


def worker_main(argv: Sequence[str] | None = None) -> int:
    """``python -m funsuite_bgc_np.curated_reassembly <request.json> <result.json>``: run in ``funsuite-raichu``; reads the consolidated report and Chemical Structure's, writes the result."""
    parser = argparse.ArgumentParser(prog="funsuite_bgc_np.curated_reassembly", description=__doc__.split("\n\n")[0])
    parser.add_argument("request")
    parser.add_argument("result")
    args = parser.parse_args(argv)
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))

    import funsuite_bgc_np
    from .chemical_structure import ChemicalStructurePredictor, _default_antismash_dir
    from .consolidation.models import ConsolidatedSampleReport

    consolidated = Path(request["consolidated_json"])
    structure = ChemicalStructureReport.model_validate_json(Path(request["structure_report"]).read_text(encoding="utf-8"))
    sample = ConsolidatedSampleReport.model_validate_json(consolidated.read_text(encoding="utf-8"))
    bgcs = {b.consolidated_id: b for b in sample.bgcs}
    predictions = {p.bgc_id: p for p in structure.predictions}
    antismash_dir = _default_antismash_dir(consolidated)
    predictor = ChemicalStructurePredictor()
    results: list[dict[str, Any]] = []
    for item in request["items"]:
        bgc_id = item["bgc_id"]
        choices = [CuratedReassemblyChoice.model_validate(c) for c in item["choices"]]
        try:
            results.append(assemble_item(predictor, bgcs[bgc_id], predictions[bgc_id], choices, antismash_dir))
        except Exception as exc:  # RAIChU has no exception contract (see predict_structure): the failure is recorded for this BGC, never swallowed
            logger.warning("curated re-assembly of %s failed: %s: %s", bgc_id, type(exc).__name__, exc)
            results.append({"bgc_id": bgc_id, "smiles": None, "error": f"{type(exc).__name__}: {exc}", "modules": []})
    out = {
        "python": sys.executable,
        "funsuite_bgc_np": str(Path(funsuite_bgc_np.__file__).parent),
        "raichu_version": predictor._raichu.version,
        "results": results,
    }
    Path(args.result).write_text(json.dumps(out), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(worker_main())
