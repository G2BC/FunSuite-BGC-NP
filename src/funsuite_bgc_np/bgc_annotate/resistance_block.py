"""The resistance track beside the role: policy P6 of BGC Annotate's reconciliation (T694, board decisions 79 and 80; ``docs/bgc_annotate.md`` §6.2 P6 and §33.10).

The rows of the resistance track are evidence about a CLUSTER and sit BESIDE the role (T689 D1 = A): ``bacterial_amr_model_hit`` (R1, a resemblance to a bacterial determinant, E5),
``self_resistance_candidate`` (R2, a conserved single-copy BUSCO gene of the BGC with a second allele outside every BGC, E3) and ``bgc_colocation`` (the same gene without a second allele, E4). This
module is the pure part of that decision: from the rows of a gene it builds the :class:`~funsuite_bgc_np.consolidation.models.SelfResistanceAnnotation` of ``GeneAnnotation.self_resistance``,
from the genes of a BGC the :class:`~funsuite_bgc_np.consolidation.models.BgcResistanceCandidates` of ``BgcAnnotationSummary.resistance_candidates``, and it words both. It reads no file, runs
no tool and writes no ``role``, ``protein_class``, ``reaction_class``, ``ec`` or ``level``: those are reconciliation's, decided before and independently of everything here.

**The central guarantee (card T694 item 4): no row of the three types can produce ``role: resistance_immunity`` -- but ONE case, since T826.** ``resistance_immunity`` comes from P1's reference votes, and only from a
confirmed E1 reference whose own role is resistance (P6, as T689 rewrote it), and, since T826 (the user's decision of 2026-11-20, which NARROWS the guarantee), from exactly one resistance-track row: a
``self_resistance_candidate`` whose documented-target panel MATCHED (:func:`resistance_role`; the data is ``policies.P6.candidate_role``, which :func:`parse_rule` refuses to read in any other shape: not the
co-location, not the bacterial AMR hit, not a candidate the panel did not match or did not read). :func:`parse_rule` makes the guarantee a property of the DATA, checked every time the resources are loaded, so a future edit that breaks it
fails loudly there instead of silently changing a role: each of the three types must be (1) in the policies' ``never_informs_level`` (it raises no level), (2) capped by a ``caps`` row no stronger than
the level P6 declares for it, (3) named by no class of the class map (no class, so no class vote), and (4) never the feature type P1 reads for a reference vote. ``tests/test_resistance_block.py``
proves the behaviour on the rows themselves, at their strongest hint, and runs mutants of this module and of the data.

**What the blocks copy, and what they do not do.** The candidate's copy counts and boundary distance are T692's row qualifiers, the panel's reading T693's (``target_panel_status`` and the
``target_matches`` records, lifted VERBATIM into :class:`~funsuite_bgc_np.consolidation.models.PredictedTarget`: a configuration documented elsewhere, never this cluster's mode of action, never a family
inferred from the BUSCO marker or its OrthoDB description). Nothing is recomputed and nothing is decided: a candidate stays E3 and a co-location E4. The test being **not assessable** (a Gene Prediction
single-sequence input holds no second allele, T689 D5) is told apart from "assessed, none": undefined is not negative.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..consolidation.models import (
    RESISTANCE_CANDIDATES_METHOD,
    BgcResistanceCandidates,
    PredictedTarget,
    PredictedTargetFamily,
    ResistanceCandidate,
    SelfResistanceAnnotation,
)
from . import antismash_resfams as resfams
from . import resistance_calibration as calibration

POLICY = "P6"
#: The roles a self-resistance candidate with a matched panel never replaces (T826): the loader refuses a policy whose ``candidate_role.except_roles`` leaves one out.
NEVER_OVERRIDDEN = frozenset({"starship_machinery", "te_derived", "scaffold_biosynthesis"})
LEVELS = ("E1", "E2", "E3", "E4", "E5")
#: Where a gene's R2 row names the BGCs that list it (T692's ``contexts``), and the copies it counted.
CONTEXTS, COPIES = "contexts", "copies"


def _rank(level: str) -> int:
    return LEVELS.index(level)


class ResistanceRuleError(ValueError):
    """``policies.P6.candidate_block`` of ``annotation_policies.yaml`` breaks its own rules, or the policies / class map let a row of the resistance track raise a level or name a class."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ResistanceRuleError(f"annotation_policies.yaml P6: {message}")


# --------------------------------------------------------------------------- the rule as data


@dataclass(frozen=True)
class ResistanceRule:
    """``policies.P6.candidate_block`` as the code reads it."""

    rule_version: str
    method: str
    annotator: str
    #: ``{feature type: the strongest level a row of it may count for}`` for the three types of the track.
    max_levels: Mapping[str, str]
    candidate_type: str
    colocation_type: str
    amr_type: str
    not_assessable_prefix: str
    panel_status_qualifier: str
    panel_statuses: tuple[str, ...]
    #: The role P6 guards (``resistance_immunity``).
    role: str
    #: T826: the one case in which a row of the track gives the role (``policies.P6.candidate_role``): the feature type, the panel status and the roles it never replaces.
    candidate_role_type: str
    candidate_role_panel_status: str
    candidate_role_except: frozenset[str]
    #: T696's release gate (``policies.P6.release_gate``): the measurements recorded, those the BGC-level block needs before it is surfaced as a prioritisation signal, and the approval of the error rate.
    release_gate: Mapping[str, Any]

    @property
    def types(self) -> tuple[str, ...]:
        return tuple(self.max_levels)


def parse_rule(
    policy: Mapping[str, Any],
    *,
    feature_types: Iterable[str],
    annotators: Iterable[str],
    roles: Iterable[str],
    never_informs_level: Iterable[str],
    caps: Sequence[Mapping[str, Any]],
    class_feature_types: Iterable[str],
    reference_feature_type: str,
) -> ResistanceRule:
    """``policies.P6`` checked against the vocabulary, the policies' guard list and caps, the feature types the class map names and itself. Every violation is a :class:`ResistanceRuleError`.

    This is the contract test's other half: the three types can neither raise a level (guard list, caps) nor name a class (the class map) nor be a reference vote (P1), so none can give a role."""
    feature_types, never, named_by_classes = set(feature_types), set(never_informs_level), set(class_feature_types)
    roles = set(roles)
    _require(bool(policy.get("rule")) and policy.get("role") in roles, "it states its rule and the role it guards (a role of the vocabulary)")
    entry = policy.get("candidate_block")
    _require(isinstance(entry, Mapping), "candidate_block is a mapping (T694)")
    _require(bool(entry.get("rule_version")), "candidate_block has a rule_version")
    _require(str(entry.get("method", "")).startswith("funsuite-heuristic:"), "candidate_block's method is a funsuite-heuristic label")
    _require(entry.get("annotator") in set(annotators), "candidate_block's annotator is an annotator of the vocabulary")
    declared = entry.get("types")
    _require(isinstance(declared, Mapping) and len(declared) == 3, "candidate_block.types names the three types of the resistance track with the strongest level each may count for")
    max_levels = {str(t): str(level) for t, level in declared.items()}
    candidate, colocation, amr = (str(entry.get(key)) for key in ("candidate_type", "colocation_type", "amr_type"))
    _require({candidate, colocation, amr} == set(max_levels) and len(set(max_levels)) == 3, "candidate_type, colocation_type and amr_type are the three types, once each")
    for feature_type, level in max_levels.items():
        _require(feature_type in feature_types, f"{feature_type} is no feature type of the vocabulary")
        _require(level in LEVELS, f"{feature_type}: {level!r} is no evidence level")
        # (1) it raises no level
        _require(feature_type in never, f"{feature_type} is not in never_informs_level: a resistance-track row would raise the level of its gene")
        # (2) a cap holds it where P6 says (a general cap: no qualifier, id or prefix narrows it away from the rows that matter)
        held = [
            cap
            for cap in caps
            if cap.get("feature_type") == feature_type and not cap.get("qualifier") and not cap.get("feature_ids") and not cap.get("feature_id_prefixes") and not cap.get("evidence_class")
        ]
        _require(
            any(cap.get("max") in LEVELS and _rank(str(cap["max"])) >= _rank(level) for cap in held),
            f"{feature_type} has no cap in caps at {level} or weaker: its hint could count for more than P6 allows",
        )
        # (3) it names no class
        _require(feature_type not in named_by_classes, f"a class of the class map names {feature_type}: a resistance-track row would give a protein class, and through it a role")
        # (4) it is no reference vote
        _require(feature_type != reference_feature_type, f"{feature_type} is the feature type of P1's reference votes")
    status_qualifier = str(entry.get("panel_status_qualifier") or "")
    statuses = tuple(str(s) for s in entry.get("panel_statuses") or ())
    _require(bool(status_qualifier) and set(statuses) == {"matched", "no_match", "not_read"}, "panel_status_qualifier and the three panel statuses (matched, no_match, not_read) of T693")
    given = policy.get("candidate_role")
    _require(
        isinstance(given, Mapping) and set(given) == {"role", "feature_type", "panel_status", "except_roles"},
        "candidate_role is {role, feature_type, panel_status, except_roles} (T826): the ONE case in which a row of the resistance track gives the role",
    )
    _require(given["role"] == policy.get("role"), f"candidate_role gives {policy.get('role')}, the role P6 guards")
    _require(given["feature_type"] == candidate, f"candidate_role names {candidate} alone: a co-location or a bacterial AMR hit never gives the role (T826)")
    _require(given["panel_status"] == "matched" and "matched" in statuses, "candidate_role needs the documented-target panel to have matched (a candidate the panel did not match or did not read never gives the role)")
    never = frozenset(str(r) for r in given.get("except_roles") or ())
    _require(NEVER_OVERRIDDEN <= never and never <= set(roles), f"candidate_role.except_roles holds {sorted(NEVER_OVERRIDDEN)} (a Starship or transposon gene and a scaffold enzyme keep their role) and only roles of the vocabulary")
    gate = policy.get("release_gate")
    _require(isinstance(gate, Mapping), "release_gate is a mapping (T696)")
    _require(isinstance(gate.get("recorded"), Mapping) and set(gate["recorded"]) <= set(calibration.MEASUREMENTS), "release_gate.recorded records measurements T696 defines")
    _require(
        [str(m) for m in gate.get("surface_requires") or ()] == list(calibration.SURFACE_REQUIRES),
        f"release_gate.surface_requires is {list(calibration.SURFACE_REQUIRES)}: the card's gate (measurements 1, 2 and 3) is not a thing a policies edit weakens",
    )
    _require(isinstance(gate.get("error_rate"), Mapping) and str(gate["error_rate"].get("measurement")) == calibration.ERROR_RATE_MEASUREMENT, "release_gate.error_rate names measurement 1 and holds its approval (null until given)")
    prefix = str(entry.get("not_assessable_prefix") or "")
    _require(prefix.startswith("not_assessable"), "not_assessable_prefix starts with not_assessable (the word the annotator's tool run begins its reason with)")
    return ResistanceRule(
        rule_version=str(entry["rule_version"]),
        method=str(entry["method"]),
        annotator=str(entry["annotator"]),
        max_levels=max_levels,
        candidate_type=candidate,
        colocation_type=colocation,
        amr_type=amr,
        not_assessable_prefix=prefix,
        panel_status_qualifier=status_qualifier,
        panel_statuses=statuses,
        role=str(policy["role"]),
        candidate_role_type=str(given["feature_type"]),
        candidate_role_panel_status=str(given["panel_status"]),
        candidate_role_except=never,
        release_gate=gate,
    )


def resistance_role(rule: ResistanceRule, role: str, block: SelfResistanceAnnotation | None) -> str | None:
    """The role a self-resistance candidate gives a gene whose role is ``role`` (T826): ``resistance_immunity`` when the gene's block is a CANDIDATE (R2, ``candidate`` true: a co-location and a bacterial AMR hit
    are never one) whose documented-target panel ``matched``, over every role but ``candidate_role.except_roles``; ``None`` otherwise. A pure function of the block."""
    if block is None or block.candidate is not True or block.target_panel_status != rule.candidate_role_panel_status or role in rule.candidate_role_except:
        return None
    return rule.role


# --------------------------------------------------------------------------- the run


@dataclass(frozen=True)
class RunState:
    """What became of the test (R2) in the run: ``assessed``, or ``not_assessable`` with the annotator's own code and sentence (T689 D5)."""

    status: str
    code: str | None = None
    reason: str | None = None


def run_state(rule: ResistanceRule, tool_runs: Sequence[Any]) -> RunState | None:
    """The state of the two-allele test from the annotator's tool runs, or ``None``: the annotator did not run, failed or was left out (the block is then "not recorded", and the web's
    annotator states say why). ``done`` is ``assessed``; a ``not_requested`` run whose reason begins ``not_assessable: <code>: <sentence>`` is ``not_assessable`` (the test is undefined for the input)."""
    runs = [run for run in tool_runs if run.annotator == rule.annotator]
    if any(run.status == "done" for run in runs):
        return RunState("assessed")
    for run in runs:
        reason = run.reason or ""
        if run.status == "not_requested" and reason.startswith(rule.not_assessable_prefix):
            code, _, sentence = reason[len(rule.not_assessable_prefix) :].partition(": ")
            if code:
                return RunState("not_assessable", code, sentence or reason)
    return None


# --------------------------------------------------------------------------- the rows of one gene


@dataclass(frozen=True)
class GeneFacts:
    """The rows of the resistance track of one gene: its R2 row (a candidate, else a co-location; the lowest evidence id wins if a run wrote more than one) and its R1 rows."""

    r2: Any | None
    amr: tuple[Any, ...]

    @property
    def empty(self) -> bool:
        return self.r2 is None and not self.amr


def gene_facts(rule: ResistanceRule, rows: Iterable[Any], locus_tag: str) -> GeneFacts:
    """The resistance-track rows among ``rows`` (a gene's rows). An R2 row counts for the gene only when its ``contexts`` list this gene (a row belongs to a protein, and the test reads genes of BGCs)."""
    rows = list(rows)
    r2 = sorted(
        (row for row in rows if row.feature_type in (rule.candidate_type, rule.colocation_type) and _own_contexts(row, locus_tag)),
        key=lambda row: (row.feature_type != rule.candidate_type, row.evidence_id),
    )
    amr = tuple(sorted((row for row in rows if row.feature_type == rule.amr_type), key=lambda row: row.evidence_id))
    return GeneFacts(r2[0] if r2 else None, amr)


def _own_contexts(row: Any, locus_tag: str, bgc_id: str | None = None) -> list[Mapping[str, Any]]:
    return [
        context
        for context in row.qualifiers.get(CONTEXTS) or ()
        if isinstance(context, Mapping) and context.get("locus_tag") == locus_tag and (bgc_id is None or context.get("bgc_id") == bgc_id)
    ]


def _distance(contexts: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """The context of the smallest recorded distance to a boundary (``None``: none recorded, "not recorded", never 0)."""
    recorded = [context for context in contexts if context.get("boundary_distance_bp") is not None]
    return min(recorded, key=lambda context: (int(context["boundary_distance_bp"]), str(context.get("bgc_id")))) if recorded else None


def _count(row: Any, key: str) -> int | None:
    value = row.qualifiers.get(key)
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else None


def panel_status(rule: ResistanceRule, row: Any) -> str | None:
    """T693's reading of a candidate's protein (``matched`` / ``no_match`` / ``not_read``), or ``None``: the row records none (a row written before T693; "not recorded", never "no match")."""
    value = row.qualifiers.get(rule.panel_status_qualifier)
    return str(value) if value in rule.panel_statuses else None


#: The panel's record keys as the contract names them (T693's ``match_record``: ``target_family`` ... are ``family`` ... here); every other key is the same.
_FAMILY_KEYS = {"target_family": "family", "target_family_id": "family_id", "target_enzyme": "enzyme", "target_ec": "ec"}


def predicted_target(rule: ResistanceRule, row: Any) -> PredictedTarget | None:
    """The documented target families of a candidate, lifted VERBATIM from the row's ``target_matches`` (T693), or ``None`` unless the panel ``matched``.

    Nothing is added, reworded or inferred: ``documented_words`` and the panel's constant claim are the row's strings, the evidence type of each case stays beside its family, and a family is never taken
    from the BUSCO marker or its OrthoDB description. A matched row that carries no ``target_matches`` is a contract error (the model refuses it)."""
    if panel_status(rule, row) != "matched":
        return None
    q = row.qualifiers
    families = [PredictedTargetFamily.model_validate({_FAMILY_KEYS.get(key, key): value for key, value in match.items()}) for match in q.get("target_matches") or ()]
    return PredictedTarget(
        families=families,
        claim=str(q.get("target_panel_claim") or ""),
        panel_version=str(q.get("target_panel_version") or ""),
        panel_sha256=str(q.get("target_panel_sha256") or ""),
        panel_rule_version=str(q.get("target_panel_rule_version") or ""),
    )


def _level(rule: ResistanceRule, row: Any) -> str:
    """The row's hint held to the level P6 allows for its type: a hint that drifts upward never shows."""
    ceiling = rule.max_levels[row.feature_type]
    return ceiling if _rank(row.level_hint) < _rank(ceiling) else row.level_hint


# --------------------------------------------------------------------------- the words


def candidate_words(marker: str, total: int, outside: int, distance: int | None, bgc_id: str | None, family: str | None) -> str:
    """The sentence of a candidate (R2): it flags the cluster and decides nothing. No claim about resistance, essentiality or the product's target (R3 is not computable)."""
    where = f"; {distance:,} bp from the nearer boundary of {bgc_id}" if distance is not None and bgc_id else ""
    # T827: since T826 a candidate whose protein belongs to a documented target family also gives the gene the role resistance_immunity (P6 candidate_role), except on a Starship, transposon or scaffold gene; the sentence of a
    # candidate with no matched family is what it always was
    effect = "It flags the cluster and sets no role, level or class" if not family else "It flags the cluster and sets no level or class; its documented target family also gives the gene the role resistance / immunity, except on a Starship, transposon or scaffold-biosynthesis gene"
    text = (
        f"Duplicated conserved gene in this cluster (self-resistance candidate, R2): BUSCO marker {marker}, {total} counted copies in the assembly, {outside} outside every BGC{where}. "
        f"{effect} ({POLICY})."
    )
    if family:
        text += f" Its protein belongs to the family {family}, which has a configuration documented elsewhere (not this cluster's mode of action)."
    return text


def colocation_words(marker: str, total: int) -> str:
    return (
        f"Conserved single-copy gene in this cluster (BUSCO marker {marker}, {total} counted copies in the assembly, none outside the BGCs): recorded as a co-location, "
        f"never a candidate and never a role ({POLICY})."
    )


def not_assessable_words(code: str) -> str:
    return f"The two-allele self-resistance test is not assessable for this input ({code}): it is undefined, not negative ({POLICY})."


def amr_words(profile: str) -> str:
    """R1 in the words T690 fixed: what the hit IS (``matches bacterial AMR profile <name>``), a resemblance that informs no level and sets no role."""
    return f"{resfams.hit_words(profile)} (Resfams, a bacterial model set): a resemblance that informs no level and sets no role (R1, {POLICY})."


# --------------------------------------------------------------------------- one gene


def gene_block(rule: ResistanceRule, facts: GeneFacts, *, locus_tag: str, in_bgc: bool, state: RunState | None) -> SelfResistanceAnnotation | None:
    """The gene's ``self_resistance`` block, or ``None`` when no resistance annotator has anything to say of it: no R2 row, no R1 row and a test that was not (un)assessable for it.

    A block exists for (a) a gene with an R2 row (``candidate`` ``true`` or ``false``), (b) a gene of a BGC when the test is not assessable for the input (``candidate`` ``null`` with
    ``not_assessable_reason``: undefined, not negative) and (c) a gene with a bacterial AMR profile (R1). An assessed gene with none of these has no block: ``null`` is "no row", and the BGC's block says
    that the test ran. It never decides a role, level, class, EC or flag."""
    row = facts.r2
    sentences: list[str] = []
    evidence_ids = {item.evidence_id for item in facts.amr}
    fields: dict[str, Any] = {}
    if row is not None:
        is_candidate = row.feature_type == rule.candidate_type
        contexts = _own_contexts(row, locus_tag)
        nearest = _distance(contexts)
        marker, total, outside = str(row.feature_id), _count(row, "genome_copy_count"), _count(row, "out_of_bgc_copy_count")
        assert total is not None and outside is not None, "a self_resistance row records its copy counts (T692)"
        fields.update(
            candidate=is_candidate,
            busco_model=marker,
            copies_total=total,
            copies_outside_bgc=outside,
            nearest_boundary_distance=None if nearest is None else int(nearest["boundary_distance_bp"]),
            in_core_extent=None if nearest is None else nearest.get("in_core_extent"),
        )
        evidence_ids.add(row.evidence_id)
        if is_candidate:
            status = panel_status(rule, row)
            family = str(row.qualifiers.get("target_family")) if status == "matched" else None
            fields.update(target_panel_status=status, target_family=family)
            sentences.append(candidate_words(marker, total, outside, fields["nearest_boundary_distance"], None if nearest is None else str(nearest.get("bgc_id")), family))
        else:
            sentences.append(colocation_words(marker, total))
    elif state is not None and state.status == "not_assessable" and in_bgc:
        fields["not_assessable_reason"] = state.code
        sentences.append(not_assessable_words(str(state.code)))
    if facts.amr:
        profile = str(facts.amr[0].qualifiers.get("profile") or facts.amr[0].feature_id)
        fields["bacterial_amr_profile"] = profile
        sentences.append(amr_words(profile))
    if not sentences:
        return None
    return SelfResistanceAnnotation(evidence_ids=sorted(evidence_ids), summary=" ".join(sentences), rule_version=rule.rule_version, method=RESISTANCE_CANDIDATES_METHOD, **fields)


# --------------------------------------------------------------------------- one BGC


def _candidate(rule: ResistanceRule, row: Any, locus_tag: str, bgc_id: str) -> ResistanceCandidate | None:
    contexts = _own_contexts(row, locus_tag, bgc_id)
    if not contexts:
        return None  # the gene is in the BGC but the row's contexts do not say so: never an invented distance
    nearest = _distance(contexts)
    status = panel_status(rule, row)
    outside = sorted(str(copy.get("locus_tag")) for copy in row.qualifiers.get(COPIES) or () if isinstance(copy, Mapping) and copy.get("role") == "outside_bgcs" and copy.get("locus_tag"))
    total, in_bgc, out = _count(row, "genome_copy_count"), _count(row, "in_bgc_copy_count"), _count(row, "out_of_bgc_copy_count")
    assert total is not None and in_bgc is not None and out is not None, "a self_resistance row records its copy counts (T692)"
    return ResistanceCandidate(
        locus_tag=locus_tag,
        evidence_id=row.evidence_id,
        busco_model=str(row.feature_id),
        busco_dataset=row.qualifiers.get("busco_dataset") or None,
        level=_level(rule, row),  # type: ignore[arg-type]
        copies_total=total,
        copies_in_bgc=in_bgc,
        copies_outside_bgc=out,
        outside_copy_locus_tags=outside,
        nearest_boundary_distance=None if nearest is None else int(nearest["boundary_distance_bp"]),
        boundary_side=None if nearest is None else nearest.get("boundary_side"),
        genes_from_boundary=None if nearest is None else nearest.get("genes_from_boundary"),
        in_core_extent=None if nearest is None else nearest.get("in_core_extent"),
        target_panel_status=status,  # type: ignore[arg-type]
        predicted_target=predicted_target(rule, row),
    )


def bgc_words(bgc_id: str, state: RunState, candidates: Sequence[ResistanceCandidate], colocated: int, tested: int) -> str:
    if state.status == "not_assessable":
        return f"Self-resistance candidates of {bgc_id} (R2, {POLICY}): not assessable ({state.code}). {state.reason} Undefined is not negative."
    if not candidates:
        return (
            f"Self-resistance candidates of {bgc_id} (R2, {POLICY}): none among the {tested} gene(s) tested"
            + (f"; {colocated} conserved single-copy gene(s) lie in the cluster with no second allele." if colocated else ".")
        )
    listed = "; ".join(
        f"{c.locus_tag} (BUSCO marker {c.busco_model}, {c.copies_total} counted copies, {c.copies_outside_bgc} outside every BGC"
        + (f", {c.nearest_boundary_distance:,} bp from the nearer boundary" if c.nearest_boundary_distance is not None else "")
        + (f", family {c.predicted_target.families[0].family} (a configuration documented elsewhere)" if c.predicted_target is not None else "")
        + ")"
        for c in candidates
    )
    # T827: a candidate with a matched family also gives its gene the role resistance / immunity (T826); without one the sentence is what it always was
    effect = "They flag the cluster and set no level or class of any gene, and a candidate with a documented target family also gives its gene the role resistance / immunity" if any(c.predicted_target is not None for c in candidates) else "They flag the cluster and set no role, level or class of any gene"
    return f"Self-resistance candidates of {bgc_id} (R2, {POLICY}): {len(candidates)} duplicated conserved gene(s): {listed}. {effect}."


def bgc_block(rule: ResistanceRule, bgc_id: str, tags: Sequence[str], facts: Mapping[str, GeneFacts], state: RunState | None) -> BgcResistanceCandidates | None:
    """The BGC's resistance-candidate block, or ``None``: the test was neither made nor declared undefined in this run ("not recorded", never "no candidate")."""
    if state is None:
        return None
    if state.status == "not_assessable":
        return BgcResistanceCandidates(
            status="not_assessable",
            not_assessable_reason=state.code,
            reason=state.reason,
            candidate_count=0,
            colocated_gene_count=0,
            candidates=[],
            summary=bgc_words(bgc_id, state, [], 0, 0),
            rule_version=rule.rule_version,
            method=RESISTANCE_CANDIDATES_METHOD,
        )
    candidates: list[ResistanceCandidate] = []
    colocated = 0
    for tag in dict.fromkeys(tags):
        found = facts.get(tag)
        row = None if found is None else found.r2
        if row is None:
            continue
        if row.feature_type == rule.colocation_type:
            colocated += 1
            continue
        candidate = _candidate(rule, row, tag, bgc_id)
        if candidate is not None:
            candidates.append(candidate)
    return BgcResistanceCandidates(
        status="assessed",
        candidate_count=len(candidates),
        colocated_gene_count=colocated,
        candidates=candidates,
        summary=bgc_words(bgc_id, state, candidates, colocated, len(set(tags))),
        rule_version=rule.rule_version,
        method=RESISTANCE_CANDIDATES_METHOD,
    )


# --------------------------------------------------------------------------- the run


def run_summary(
    rule: ResistanceRule,
    state: RunState | None,
    tool_runs: Sequence[Any],
    genes: Sequence[Any],
    bgcs: Sequence[Any],
    never_informs_level: Iterable[str],
    caps: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """``metadata.reconciliation.resistance``: what became of the test in the run (with the annotator's own reason), the counts of genes and BGCs, the panel's readings and the contract as applied
    (the types that set no role: their guard and cap), so a reader of the report alone can see the guarantee and its absence of a signal."""
    runs = [run for run in tool_runs if run.annotator == rule.annotator]
    annotator_state = "ran" if any(run.status == "done" for run in runs) else "failed" if any(run.status == "failed" for run in runs) else "not_requested" if runs else "not_in_run"
    blocks = [g.self_resistance for g in genes if g.self_resistance is not None]
    bgc_blocks = [b.resistance_candidates for b in bgcs if b.resistance_candidates is not None]
    candidates = [c for b in bgc_blocks for c in b.candidates]
    by_panel = {name: 0 for name in (*rule.panel_statuses, "not_recorded")}
    for candidate in candidates:
        by_panel[candidate.target_panel_status or "not_recorded"] += 1
    never = set(never_informs_level)
    return {
        "status": state.status if state is not None else "not_recorded",
        "method": rule.method,
        "rule_version": rule.rule_version,
        "policy": POLICY,
        "annotator": {
            "name": rule.annotator,
            "state": annotator_state,
            "reasons": [run.reason for run in runs if run.status != "done" and run.reason],
        },
        **({"not_assessable_reason": state.code, "reason": state.reason} if state is not None and state.status == "not_assessable" else {}),
        "genes_with_block": len(blocks),
        "bgcs_with_block": len(bgc_blocks),
        "bgcs_with_candidates": sum(1 for b in bgc_blocks if b.candidates),
        "candidate_genes": sum(1 for b in blocks if b.candidate is True),
        "colocated_genes": sum(1 for b in blocks if b.candidate is False),
        "genes_with_bacterial_amr_profile": sum(1 for b in blocks if b.bacterial_amr_profile),
        "candidates_by_target_panel_status": by_panel,
        # T696: the release gate as the policies state it now (open only when measurements 1, 2 and 3 are recorded AND the error rate of measurement 1 is approved): the web surfaces the BGC-level
        # block as a prioritisation signal only when it is open. It has no effect on any role, level or class, open or closed.
        "release_gate": calibration.gate_state(rule.release_gate),
        "contract": {
            "types": {
                feature_type: {
                    "max_level": level,
                    "never_informs_level": feature_type in never,
                    "capped_at": min((cap["max"] for cap in caps if cap.get("feature_type") == feature_type and not cap.get("qualifier")), key=_rank, default=None),
                    "named_by_a_class": False,
                }
                for feature_type, level in rule.max_levels.items()
            },
            "role_guarded": rule.role,
            "note": f"no row of these types can give {rule.role}: it needs a confirmed E1 reference whose own role is resistance (P6); they populate the blocks and never a role",
        },
        "note": "the resistance-candidate blocks copy the rows of the resistance track and change no role, protein class, reaction class, EC number or level (policy P6, decision 79)",
    }
