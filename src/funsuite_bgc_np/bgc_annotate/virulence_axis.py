"""The virulence axis: policy P19 of BGC Annotate's reconciliation (T686, board decision 79; ``docs/bgc_annotate.md`` §6.2 P19 and §32.11).

Effector and virulence status is a **recorded property of a gene beside its role** (T677 D1 = A). Since T826 (the user's decision of 2026-11-20, which REVERSES T677 D1 for one case) a gene whose association
is ``supported`` ALSO takes the role ``virulence`` when its role is one of a list the policy holds as data (:func:`moved_role`); nothing else the axis reads gives a role, and no field but the role changes. This module is the pure part of that decision: from a gene's
rows of the virulence axis (``phi_hit``, ``virulence_family``, ``effector_prediction``, ``virulence_prediction``, ``starship_cargo_position``) it builds the
:class:`~funsuite_bgc_np.consolidation.models.VirulenceAnnotation` of ``GeneAnnotation.virulence``; from a BGC's ``starship_cargo_bgc`` row the
:class:`~funsuite_bgc_np.consolidation.models.BgcStarshipCargo` of ``BgcAnnotationSummary.starship_cargo``; and it words both. It reads no file, runs no tool and writes
no ``protein_class``, ``reaction_class``, ``ec`` or ``level``, and the only role it can write is ``virulence``, only from ``supported``, only over the roles of ``role_move.from_roles`` (every feature type
the axis reads is in the policies' ``never_informs_level``, and ``tests/test_virulence_axis.py`` compares every gene of a real results tree with and without the rows).

**The rule** (the data is ``policies.P19`` of ``resources/annotation_policies.yaml``; :func:`parse_rule` reads and checks it):

* A row makes a claim only when it says so: a ``phi_hit`` or a classifier row by its ``polarity`` qualifier (``positive``; ``negative`` for a tested negative of PHI-base; ``none`` or no
  qualifier: no claim, nothing inferred), a ``virulence_family`` row by its class. The level of a row is its hint, capped by the policies' ``caps``; a family's is read with the gene's
  secretion class (:func:`~funsuite_bgc_np.bgc_annotate.virulence_family_table.family_level`, the one place that rule is written, held by the row's own ceilings).
* ``supported``: one positive row at E1-E3 that is **not a classifier**, and T688's release gate open (:class:`ReleaseGate`). The gate is data: the measurements T688 makes are
  recorded under ``release_gate.measurements``; until they are, a gene that would be supported is a ``candidate`` whose ``association_withheld`` says which measurements are missing.
* ``candidate``: the only positive rows are classifier rows, or non-classifier rows weaker than E3 but not below ``candidate_floor`` (E4). A non-classifier row below the floor (the E5
  of a ``context_only`` family) makes no association; it stays in ``evidence_ids``.
* ``tested_negative``: the only claims are PHI-base tested negatives. ``none``: assessed, nothing. ``None``: no virulence annotator ran for the run.
* **Correlated sources count once** (:func:`independent_supports`): rows tied by a ``correlated_with`` qualifier, or by the same PHI-base protein, are one support.
* **A classifier starts at its cap and rises** (D3 = B) to the measured constant of ``classifier_calibration`` for its feature type and host track once that constant exists and the
  measurements ``classifier_requires`` names are recorded. None exists at this release, so none is applied.
* **Secretion gates strength, never existence**: the secretion class lifts an effector_specific family to E2 and adds the evidence kind ``secretion``; it removes no row.
* The Starship cargo position (T685) is a *position*: ``cargo_position`` is an evidence kind and nothing else. It is never a reason of the association, the level or any decision
  (:func:`starship_sentence` words the conjunction, "lies within Starship element <id> (<family>) and carries <evidence class> at <level>", and no more).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, get_args

from ..consolidation.models import (
    VIRULENCE_AXIS_METHOD,
    VIRULENCE_EVIDENCE_KINDS,
    AnnotationEvidence,
    BgcStarshipCargo,
    VirulenceAnnotation,
    VirulenceHostTrack,
)
from . import virulence_family_table as vt

#: The version of the rule below (``policies.P19.rule_version``); in every block.
POLICY = "P19"
#: The feature type of a BGC's cargo row (T685).
BGC_CARGO_FEATURE_TYPE = "starship_cargo_bgc"
HOST_TRACKS: tuple[str, ...] = get_args(VirulenceHostTrack)
LEVELS = ("E1", "E2", "E3", "E4", "E5")
#: The words of the three polarities a row can have on the axis.
POSITIVE, NEGATIVE, NO_CLAIM = "positive", "negative", "none"
#: The roles a virulence move may NEVER replace (T826, the user's decision of 2026-11-20): a cluster role, transport, regulation, a Starship or transposon role, and the new roles that say what the protein is
#: (meiotic drive, nonself recognition, stress resistance) or that it is the cluster's self-resistance. The loader refuses a ``role_move.from_roles`` that holds one.
NEVER_REPLACED_BY_VIRULENCE = frozenset(
    {
        "scaffold_biosynthesis",
        "tailoring",
        "precursor_biosynthesis",
        "activation_processing",
        "transport",
        "regulation",
        "starship_machinery",
        "te_derived",
        "meiotic_drive",
        "nonself_recognition",
        "stress_resistance",
        "resistance_immunity",
    }
)


def _rank(level: str) -> int:
    return LEVELS.index(level)


def _stronger(*levels: str) -> str:
    return min(levels, key=_rank)


class VirulenceRuleError(ValueError):
    """``policies.P19`` of ``annotation_policies.yaml`` breaks its own rules (the same kind of error as the other policies' resource errors)."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise VirulenceRuleError(f"annotation_policies.yaml P19: {message}")


# --------------------------------------------------------------------------- the rule as data


@dataclass(frozen=True)
class Calibration:
    """One measured constant of a classifier (``classifier_calibration``): the ``level`` the measurement supports from ``min_score`` on (``None``: any score), where and when it was measured."""

    level: str
    min_score: float | None
    measured: str
    source: str


@dataclass(frozen=True)
class ReleaseGate:
    """T688's release gate as data: which of its measurements are recorded, which a host context needs before ``supported`` may be set, which a classifier needs before it may rise."""

    measurements: Mapping[str, Mapping[str, Any]]
    supported_requires: Mapping[str, tuple[str, ...]]
    classifier_requires: Mapping[str, tuple[str, ...]]
    names: Mapping[str, str]
    #: The measurements the secretion gate needs before it may LOWER any level (T688 measurement 4). Nothing lowers a level at this release; the gate is data so a test sees it.
    secretion_lowering_requires: tuple[str, ...] = ()

    def missing_for_supported(self, host: str) -> tuple[str, ...]:
        """The measurements ``host`` needs that are not recorded (an unknown host needs what ``unknown`` needs)."""
        needs = self.supported_requires.get(host) or self.supported_requires.get("unknown", ())
        return tuple(m for m in needs if m not in self.measurements)

    def missing_for_classifier(self, feature_type: str) -> tuple[str, ...]:
        return tuple(m for m in self.classifier_requires.get(feature_type, ()) if m not in self.measurements)

    def missing_for_secretion_lowering(self) -> tuple[str, ...]:
        return tuple(m for m in self.secretion_lowering_requires if m not in self.measurements)

    def words(self, ids: Iterable[str]) -> str:
        return "; ".join(f"{m} ({self.names.get(m, 'a calibration measurement')})" for m in ids)


@dataclass(frozen=True)
class VirulenceRule:
    """Policy P19 as the code reads it (``Resources.virulence``)."""

    rule_version: str
    method: str
    annotators: tuple[str, ...]
    kind_of: Mapping[str, str]
    classifier_kind: str
    polarity_qualifier: str
    positive_values: frozenset[str]
    negative_values: frozenset[str]
    family_class_qualifier: str
    positive_family_classes: frozenset[str]
    supported_max_level: str
    candidate_floor: str
    secretion_classes: frozenset[str]
    effector_family_class: str
    effector_host_tracks: frozenset[str]
    effector_secretion_classes: frozenset[str]
    #: The annotators that write the two kinds of non-classifier rows (``annotator_of_kind``): whether the axis was assessed for a PHI-base tested negative and for an effector-specific family.
    reference_annotator: str
    family_annotator: str
    correlated_qualifier: str
    same_reference_qualifier: str
    classifier_tracks: Mapping[str, str]
    calibration: Mapping[str, Mapping[str, Calibration | None]]
    gate: ReleaseGate
    #: T826: the role a ``supported`` association gives, the association that gives it and the roles it may replace (``policies.P19.role_move``).
    move_role: str = "virulence"
    move_association: str = "supported"
    move_from_roles: frozenset[str] = frozenset()

    def feature_types(self, kind: str) -> tuple[str, ...]:
        return tuple(ft for ft, k in self.kind_of.items() if k == kind)

    @property
    def classifier_types(self) -> frozenset[str]:
        return frozenset(self.feature_types(self.classifier_kind))

    def classifier_track(self, row: Any) -> str | None:
        """The host track a classifier row belongs to: its own ``track`` qualifier when it is a track, else the classifier's."""
        own = row.qualifiers.get("track")
        return own if own in ("plant", "animal") else self.classifier_tracks.get(row.feature_type)


def parse_rule(entry: Mapping[str, Any], *, feature_types: Iterable[str], annotators: Iterable[str], secretion_gate: Mapping[str, Any]) -> VirulenceRule:
    """``policies.P19`` checked against the vocabulary (``feature_types``, ``annotators``), the secretion gate T681 wrote in the ``virulence`` section of the same file (``secretion_gate``:
    P19 reads the classes it raises for from there) and itself; a rule that breaks them is a :class:`VirulenceRuleError`."""
    feature_types, annotators_known = set(feature_types), set(annotators)
    _require(bool(entry.get("rule")) and bool(entry.get("rule_version")), "it states its rule and its rule_version")
    _require(str(entry.get("method", "")).startswith("funsuite-heuristic:"), "its method is a funsuite-heuristic label")
    listed = tuple(str(a) for a in entry.get("annotators") or ())
    _require(bool(listed) and set(listed) <= annotators_known, f"annotators must be annotators of the vocabulary ({listed})")
    kinds = entry.get("kinds") or {}
    _require(set(kinds) == set(VIRULENCE_EVIDENCE_KINDS) - {"secretion"}, f"kinds must name every evidence kind but 'secretion' ({sorted(kinds)})")
    kind_of: dict[str, str] = {}
    for kind, types in kinds.items():
        for feature_type in types or ():
            _require(feature_type in feature_types, f"kinds.{kind} names {feature_type}, which is no feature type")
            _require(feature_type not in kind_of, f"{feature_type} is the evidence of one kind only")
            kind_of[str(feature_type)] = str(kind)
    classifier_kind = str(entry.get("classifier_kind"))
    _require(classifier_kind in kinds, "classifier_kind is one of the kinds")
    levels = {"supported_max_level": entry.get("supported_max_level"), "candidate_floor": entry.get("candidate_floor")}
    _require(all(v in LEVELS for v in levels.values()), f"{sorted(levels)} are evidence levels")
    _require(_rank(levels["candidate_floor"]) >= _rank(levels["supported_max_level"]), "candidate_floor is not stronger than supported_max_level")
    raises = secretion_gate.get("raises") or {}
    secretion_classes = tuple(str(c) for c in raises.get("classes") or ())
    _require(secretion_gate.get("never_decides_existence") is True, "virulence.secretion_gate never decides whether a row exists (T681 item 3)")
    _require(bool(secretion_classes) and raises.get("feature_type") == "virulence_family", "virulence.secretion_gate.raises names the classes it raises a virulence_family row for")
    # the gate's data and the one place T680 wrote the level rule (family_level) say the same thing: a change to one without the other fails here
    _require(
        vt.family_level(str(raises.get("family_class")), None) == raises.get("from")
        and all(vt.family_level(str(raises.get("family_class")), c) == raises.get("to") for c in secretion_classes)
        and all(vt.family_level(str(raises.get("family_class")), other) == raises.get("from") for other in ("sp_retained", "targetp_only", "not_secreted")),
        "virulence.secretion_gate.raises agrees with virulence_family_table.family_level",
    )
    effector = entry.get("effector_candidate") or {}
    _require(set(effector.get("host_tracks") or ()) <= {"plant", "both"} and bool(effector.get("host_tracks")), "effector_candidate is plant-track only: host_tracks are plant and both")
    of_kind = entry.get("annotator_of_kind") or {}
    _require(
        set(of_kind) == {"curated_reference", "family"} and set(of_kind.values()) <= set(listed),
        "annotator_of_kind names the annotator of curated_reference and of family rows, both among the annotators",
    )
    tracks = {str(k): str(v) for k, v in (entry.get("classifier_tracks") or {}).items()}
    classifier_types = {ft for ft, k in kind_of.items() if k == classifier_kind}
    _require(set(tracks) == classifier_types and set(tracks.values()) <= {"plant", "animal"}, "classifier_tracks names the host track of every classifier feature type")
    calibration: dict[str, dict[str, Calibration | None]] = {}
    for feature_type in sorted(classifier_types):
        by_track = (entry.get("classifier_calibration") or {}).get(feature_type)
        _require(isinstance(by_track, Mapping) and set(by_track) == {"plant", "animal"}, f"classifier_calibration.{feature_type} has a plant and an animal constant (null: none measured)")
        calibration[feature_type] = {}
        for track, constant in by_track.items():
            if constant is None:
                calibration[feature_type][track] = None
                continue
            _require(
                isinstance(constant, Mapping)
                and constant.get("level") in LEVELS
                and bool(constant.get("measured"))
                and bool(constant.get("source"))
                and (constant.get("min_score") is None or isinstance(constant["min_score"], (int, float))),
                f"the constant of {feature_type} / {track} is {{level, min_score, measured, source}}",
            )
            calibration[feature_type][track] = Calibration(
                str(constant["level"]), None if constant.get("min_score") is None else float(constant["min_score"]), str(constant["measured"]), str(constant["source"])
            )
    move = entry.get("role_move")
    _require(
        isinstance(move, Mapping) and set(move) == {"role", "association", "from_roles"},
        "role_move is {role, association, from_roles} (T826): the one way the axis gives a role",
    )
    _require(move["role"] == "virulence" and move["association"] == "supported", "role_move gives the role virulence and only from the association supported (T826: a candidate, a tested negative, a classifier row and a position never give it)")
    from_roles = frozenset(str(r) for r in move.get("from_roles") or ())
    _require(bool(from_roles) and not from_roles & NEVER_REPLACED_BY_VIRULENCE, f"role_move.from_roles holds no role the user keeps ({sorted(from_roles & NEVER_REPLACED_BY_VIRULENCE)}): a cluster role, transport, regulation, starship_machinery, te_derived, meiotic_drive, nonself_recognition, stress_resistance and resistance_immunity are never replaced")
    gate = entry.get("release_gate") or {}
    measurements = {str(k): dict(v or {}) for k, v in (gate.get("measurements") or {}).items()}
    names = {str(k): str(v) for k, v in (gate.get("names") or {}).items()}
    requires = {str(k): tuple(str(i) for i in v) for k, v in (gate.get("supported_requires") or {}).items()}
    classifier_requires = {str(k): tuple(str(i) for i in v) for k, v in (gate.get("classifier_requires") or {}).items()}
    _require(set(requires) == set(HOST_TRACKS), f"release_gate.supported_requires names every host track ({sorted(requires)})")
    _require(set(classifier_requires) == classifier_types, "release_gate.classifier_requires names every classifier")
    every = {i for ids in (*requires.values(), *classifier_requires.values(), tuple(str(i) for i in gate.get("secretion_lowering_requires") or ())) for i in ids}
    _require(every <= set(names), f"release_gate.names says what every measurement is ({sorted(every - set(names))})")
    _require(set(measurements) <= set(names), "release_gate.measurements records measurements named in release_gate.names")
    _require(
        all(m.get("date") and m.get("source") for m in measurements.values()),
        "a recorded measurement carries its date and its source (T688: a constant that traces to no measurement is not a constant)",
    )
    return VirulenceRule(
        rule_version=str(entry["rule_version"]),
        method=str(entry["method"]),
        annotators=listed,
        kind_of=kind_of,
        classifier_kind=classifier_kind,
        polarity_qualifier=str(entry["polarity_qualifier"]),
        positive_values=frozenset(str(v) for v in entry["positive_values"]),
        negative_values=frozenset(str(v) for v in entry["negative_values"]),
        family_class_qualifier=str(entry["family_class_qualifier"]),
        positive_family_classes=frozenset(str(v) for v in entry["positive_family_classes"]),
        supported_max_level=levels["supported_max_level"],
        candidate_floor=levels["candidate_floor"],
        secretion_classes=frozenset(secretion_classes),
        effector_family_class=str(effector["family_class"]),
        effector_host_tracks=frozenset(str(v) for v in effector["host_tracks"]),
        effector_secretion_classes=frozenset(secretion_classes),
        reference_annotator=str(of_kind["curated_reference"]),
        family_annotator=str(of_kind["family"]),
        correlated_qualifier=str(entry["correlated_with_qualifier"]),
        same_reference_qualifier=str(entry["same_reference_qualifier"]),
        classifier_tracks=tracks,
        calibration=calibration,
        gate=ReleaseGate(measurements, requires, classifier_requires, names, tuple(str(i) for i in gate.get("secretion_lowering_requires") or ())),
        move_role=str(move["role"]),
        move_association=str(move["association"]),
        move_from_roles=from_roles,
    )


def moved_role(rule: VirulenceRule, role: str, block: VirulenceAnnotation | None) -> str | None:
    """The role the virulence axis gives a gene whose role is ``role`` (T826): ``virulence`` when the axis was assessed and its association is ``supported`` (a gene that would be supported where a release gate is
    open for the measurements it needs; a withheld ``supported`` is a ``candidate`` and gives nothing) and ``role`` is one of ``role_move.from_roles``; ``None`` otherwise. A pure function of the block."""
    if block is None or block.association != rule.move_association or role not in rule.move_from_roles:
        return None
    return rule.move_role


# --------------------------------------------------------------------------- the rows of one gene


@dataclass(frozen=True)
class AxisRow:
    """One row of the axis as P19 reads it: its kind, the level it counts at here, whether it makes a claim (``polarity``) and what ties it to other rows."""

    evidence_id: str
    annotator: str
    feature_type: str
    feature_id: str
    feature_label: str | None
    evidence_class: str
    kind: str
    level: str
    polarity: str
    classifier: bool
    identity: float | None
    family_class: str | None
    correlated: frozenset[str]
    reference_key: str | None
    qualifiers: Mapping[str, Any] = field(default_factory=dict)
    #: True when a calibrated constant of the classifier set this row's level (T688); never at this release.
    calibrated: bool = False
    #: True when the gene's secretion class raised this row's level above the hint (T681's gate: an effector_specific family on a classically secreted gene is E2, not E3).
    secretion_raised: bool = False

    @property
    def sort_key(self) -> tuple[int, float, str]:
        """Strongest first: the level, then the identity, then the evidence id (a deterministic tie-break)."""
        return (_rank(self.level), -(self.identity or 0.0), self.evidence_id)


def _calibrated(rule: VirulenceRule, row: Any, level: str) -> tuple[str, bool]:
    """A classifier row's level after D3 = B: its starting cap, raised to the measured constant of its feature type and track once that exists and the gate lets it."""
    constant = rule.calibration.get(row.feature_type, {}).get(rule.classifier_track(row) or "")
    if constant is None or rule.gate.missing_for_classifier(row.feature_type):
        return level, False
    if constant.min_score is not None and (row.score is None or row.score < constant.min_score):
        return level, False
    raised = _stronger(level, constant.level)
    return raised, raised != level


def _polarity(rule: VirulenceRule, row: Any, kind: str) -> str:
    if kind == "family":
        return POSITIVE  # a family row is a positive claim of its class; its level (E5 for context_only) decides whether it counts
    value = row.qualifiers.get(rule.polarity_qualifier)
    if value in rule.positive_values:
        return POSITIVE
    if value in rule.negative_values and kind == "curated_reference":
        return NEGATIVE
    return NO_CLAIM


def _row_level(rule: VirulenceRule, row: Any, kind: str, secretion_class: str | None, cap: Callable[[Any, str], str]) -> tuple[str, bool, bool]:
    """The level a row counts at on the axis, whether a measured constant of a classifier set it, and whether the gene's secretion class raised it: its hint, a family's read with the secretion
    class and held by the row's own ceilings, then the policies' caps, then (a classifier) D3 = B."""
    level = row.level_hint
    if kind == "family":
        klass = row.qualifiers.get(rule.family_class_qualifier)
        if klass in vt.FAMILY_CLASSES:
            level = vt.family_level(klass, secretion_class)
            ceiling = row.qualifiers.get("level_if_classically_secreted") if secretion_class == vt.CLASSICAL else row.level_hint
            if ceiling in LEVELS:
                level = vt.weaker(level, ceiling)
    level = cap(row, level)
    raised = kind == "family" and _rank(level) < _rank(row.level_hint)  # the row's hint is the level without the secretion class (T680); a stronger level here is the class's doing
    if kind == rule.classifier_kind:
        return (*_calibrated(rule, row, level), False)
    return level, False, raised


def axis_rows(rule: VirulenceRule, rows: Iterable[Any], secretion_class: str | None, cap: Callable[[Any, str], str]) -> list[AxisRow]:
    """The axis rows among ``rows`` (any object with the fields of reconciliation's ``Row``), in evidence-id order. A cargo row is not one: it is a position (:func:`own_cargo_row`)."""
    found = []
    for row in sorted(rows, key=lambda r: r.evidence_id):
        kind = rule.kind_of.get(row.feature_type)
        if kind is None or kind == "cargo_position":
            continue
        level, calibrated, raised = _row_level(rule, row, kind, secretion_class, cap)
        correlated = row.qualifiers.get(rule.correlated_qualifier) or ()
        reference = row.qualifiers.get(rule.same_reference_qualifier) if kind == "curated_reference" else None  # the PHI-base protein the claim is about
        found.append(
            AxisRow(
                evidence_id=row.evidence_id,
                annotator=row.annotator,
                feature_type=row.feature_type,
                feature_id=row.feature_id,
                feature_label=row.feature_label,
                evidence_class=row.evidence_class,
                kind=kind,
                level=level,
                polarity=_polarity(rule, row, kind),
                classifier=kind == rule.classifier_kind,
                identity=row.identity,
                family_class=row.qualifiers.get(rule.family_class_qualifier) if kind == "family" else None,
                correlated=frozenset(str(c) for c in (correlated if isinstance(correlated, (list, tuple)) else (correlated,))),
                reference_key=None if reference in (None, "") else str(reference),
                qualifiers=row.qualifiers,
                calibrated=calibrated,
                secretion_raised=raised,
            )
        )
    return found


def own_cargo_row(rule: VirulenceRule, rows: Iterable[Any], locus_tag: str) -> Any | None:
    """The gene's own ``starship_cargo_position`` row. A row belongs to a PROTEIN (two loci that carry one protein have a row each, and the table lists both at both loci): the gene's own is the
    one whose ``locus_tags`` qualifier holds its locus tag, and a row that names no locus is nobody's (T685, docs §32.8)."""
    own = [
        row
        for row in rows
        if rule.kind_of.get(row.feature_type) == "cargo_position" and locus_tag in (row.qualifiers.get("locus_tags") or ())
    ]
    return min(own, key=lambda r: r.evidence_id) if own else None


# --------------------------------------------------------------------------- independent supports


def independent_supports(rows: Sequence[AxisRow]) -> tuple[int, list[AxisRow]]:
    """The number of independent supports among positive ``rows`` and the rows folded into another (**correlated sources are counted once**, policy P19).

    Two rows are one support when one names the other's annotator (or a token the other names) in its ``correlated_with`` qualifier, or when they hit the same PHI-base protein; support is
    transitive (a connected component). Rows with no ``correlated_with`` from one annotator stay separate: three families a protein carries are three supports. The row of a component that
    is not folded in is its strongest; the others are the second value, in the order of :attr:`AxisRow.sort_key`."""
    ordered = sorted(rows, key=lambda r: r.sort_key)
    parent = list(range(len(ordered)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(ordered):
        for j in range(i + 1, len(ordered)):
            b = ordered[j]
            tied = (
                bool(a.correlated & ({b.annotator} | b.correlated))
                or bool(b.correlated & ({a.annotator} | a.correlated))
                or (a.reference_key is not None and a.reference_key == b.reference_key)
            )
            if tied:
                parent[find(j)] = find(i)
    leaders = {find(i) for i in range(len(ordered))}
    first_of = {leader: min(i for i in range(len(ordered)) if find(i) == leader) for leader in leaders}
    folded = [row for i, row in enumerate(ordered) if first_of[find(i)] != i]
    return len(leaders), folded


# --------------------------------------------------------------------------- the decision


@dataclass(frozen=True)
class AxisDecision:
    """What :func:`assess_gene` decided and the facts the run summary and the sentences need (the model is :attr:`block`; the sentence of the gene's summary is :attr:`starship_sentence`)."""

    block: VirulenceAnnotation
    starship_sentence: str | None
    withheld_by_gate: bool = False
    calibrated_rows: int = 0
    correlated_rows: int = 0
    secretion_raised_rows: int = 0


def _kind_words(row: AxisRow) -> str:
    if row.kind == "curated_reference":
        phenotype = row.qualifiers.get("phenotype") or row.qualifiers.get("phenotype_class") or row.feature_id
        return f"PHI-base {phenotype} ({row.level})"
    if row.kind == "family":
        return f"curated family {row.feature_label or row.feature_id} ({row.level})"
    return f"classifier row {row.feature_type} {row.feature_id} ({row.level})"


def _join(words: Sequence[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + f" and {words[-1]}"


def starship_sentence(element_id: str, element_family: str | None, rows: Sequence[AxisRow]) -> str:
    """The conjunction of T685's item 4, in exactly its shape: ``Lies within Starship element <id> (<family>) and carries <evidence class> at <level>.`` One clause for each evidence class the
    association rests on, strongest first. A position and a class of evidence, never a statement that the gene is an effector or a virulence factor because it is on the element."""
    named = f"{element_id} ({element_family})" if element_family else element_id
    strongest: dict[str, str] = {}
    for row in sorted(rows, key=lambda r: r.sort_key):
        strongest.setdefault(row.evidence_class, row.level)
    carries = _join([f"{evidence_class} at {level}" for evidence_class, level in strongest.items()])
    return f"Lies within Starship element {named} and carries {carries}."


def position_sentence(element_id: str, element_family: str | None) -> str:
    named = f"{element_id} ({element_family})" if element_family else element_id
    return f"Lies within Starship element {named}."


def assess_gene(
    rule: VirulenceRule,
    rows: Sequence[Any],
    *,
    locus_tag: str,
    host: str,
    secretion_class: str | None,
    tools_done: frozenset[str],
    cap: Callable[[Any, str], str],
) -> AxisDecision | None:
    """The virulence axis of one gene from its protein's ``rows`` (reconciliation's ``Row``), or ``None`` when nothing reached it: no virulence annotator finished in this run and the gene has
    no cargo row of its own. ``host`` is the run's ``host_context``, ``secretion_class`` the gene's (T481, read to lift a family and to add the kind ``secretion``), ``cap`` the policies'
    level caps (:func:`reconcile._apply_caps`)."""
    ran = tuple(a for a in rule.annotators if a in tools_done)
    cargo = own_cargo_row(rule, rows, locus_tag)
    if not ran and cargo is None:
        return None
    axis = axis_rows(rule, rows, secretion_class, cap) if ran else []
    host = host if host in HOST_TRACKS else "unknown"
    evidence_ids = sorted({r.evidence_id for r in axis} | ({cargo.evidence_id} if cargo is not None else set()))
    cargo_fields: dict[str, Any] = {}
    if cargo is not None:
        q = cargo.qualifiers
        cargo_fields = {
            "cargo_element_id": str(q.get("element_id") or q.get("assembly_accession") or "unrecorded"),
            "cargo_element_family": q.get("element_family") or None,
            "cargo_assembly_accession": q.get("assembly_accession") or None,
        }
    kinds: set[str] = {"cargo_position"} if cargo is not None else set()
    if not ran:
        # nothing assessed the axis: the block records the position alone and says the rest was not assessed
        sentence = position_sentence(cargo_fields["cargo_element_id"], cargo_fields["cargo_element_family"]) if cargo is not None else ""
        block = VirulenceAnnotation(
            association=None,
            evidence_kinds=[k for k in VIRULENCE_EVIDENCE_KINDS if k in kinds],
            host_track=host,  # type: ignore[arg-type]
            evidence_ids=evidence_ids,
            summary="Virulence axis: not assessed (no virulence annotator finished in this run)." + (f" {sentence}" if sentence else ""),
            rule_version=rule.rule_version,
            method=VIRULENCE_AXIS_METHOD,
            **cargo_fields,
        )
        return AxisDecision(block, None)

    floor, ceiling = _rank(rule.candidate_floor), _rank(rule.supported_max_level)
    positive = [r for r in axis if r.polarity == POSITIVE]
    negatives = [r for r in axis if r.polarity == NEGATIVE]
    supported_rows = [r for r in positive if not r.classifier and _rank(r.level) <= ceiling]
    weak_rows = [r for r in positive if not r.classifier and ceiling < _rank(r.level) <= floor]
    classifier_rows = [r for r in positive if r.classifier]
    counting = sorted([*supported_rows, *weak_rows, *classifier_rows], key=lambda r: r.sort_key)
    withheld: str | None = None
    if supported_rows:
        missing = rule.gate.missing_for_supported(host)
        association = "candidate" if missing else "supported"
        if missing:
            withheld = (
                f"supported is withheld by the release gate: the calibration measurement(s) {rule.gate.words(missing)} are not recorded yet for the {host} host track, "
                "so the gene stays a candidate"
            )
    elif weak_rows or classifier_rows:
        association = "candidate"
    elif negatives:
        association = "tested_negative"
    else:
        association = "none"

    kinds.update(row.kind for row in (*counting, *negatives))  # the kinds of the rows that make a claim here; a row below the floor or with no claim is only in evidence_ids
    secretion_counts = secretion_class in rule.secretion_classes
    if association in ("supported", "candidate") and secretion_counts:
        kinds.add("secretion")

    supports, folded = independent_supports(counting) if counting else (0, [])
    best_family = next((r for r in sorted(counting, key=lambda r: (_rank(r.level), r.feature_id)) if r.kind == "family" and r.family_class in rule.positive_family_classes), None)
    phi = sorted([r for r in axis if r.kind == "curated_reference" and r.polarity in (POSITIVE, NEGATIVE)], key=lambda r: (r.polarity != POSITIVE, *r.sort_key))
    reference = phi[0] if phi else None

    # effector_candidate is plant-track only and is assessed only when the annotator of the families ran: null on the animal track, under an undeclared host and when it did not run
    effector: bool | None = None
    if host in rule.effector_host_tracks and rule.family_annotator in tools_done:
        effector = any(r.family_class == rule.effector_family_class for r in axis if r.kind == "family") and secretion_class in rule.effector_secretion_classes
    reference_ran = rule.reference_annotator in tools_done
    block_kwargs: dict[str, Any] = {
        "association": association,
        "association_level": counting[0].level if association in ("supported", "candidate") else None,
        "evidence_kinds": [k for k in VIRULENCE_EVIDENCE_KINDS if k in kinds],
        "host_track": host,
        "effector_candidate": effector,
        "predicted_virulence_role": (best_family.feature_label or best_family.feature_id) if best_family is not None else None,
        "reference_phenotype": (reference.qualifiers.get("phenotype") or reference.qualifiers.get("phenotype_class")) if reference is not None else None,
        "reference_species": reference.qualifiers.get("pathogen_species") if reference is not None else None,
        "reference_host_kingdom": reference.qualifiers.get("host_kingdom") if reference is not None else None,
        "reference_pubmed": (str(reference.qualifiers["pubmed"]) if reference is not None and reference.qualifiers.get("pubmed") else None),
        "conflicts_with_tested_negative": bool(negatives) if reference_ran else None,
        "independent_supports": supports,
        "correlated_evidence_ids": sorted(r.evidence_id for r in folded),
        "association_withheld": withheld,
        # the class that set the level is recorded beside it (T681 item 3: the gate records what raised a row)
        "level_raised_by_secretion": secretion_class if association in ("supported", "candidate") and counting[0].secretion_raised else None,
        "evidence_ids": evidence_ids,
        "rule_version": rule.rule_version,
        "method": VIRULENCE_AXIS_METHOD,
        **cargo_fields,
    }
    block = VirulenceAnnotation(summary=_summary(rule, association, block_kwargs, counting, negatives, folded, host, ran, withheld), **block_kwargs)
    conjunction: str | None = None
    if cargo is not None:
        if association in ("supported", "candidate"):
            conjunction = starship_sentence(cargo_fields["cargo_element_id"], cargo_fields["cargo_element_family"], counting)
        # the position is said in the block in either case; the gene's own summary carries only the conjunction
        block = block.model_copy(
            update={"summary": f"{block.summary} {conjunction or position_sentence(cargo_fields['cargo_element_id'], cargo_fields['cargo_element_family'])}"}
        )
    return AxisDecision(
        block,
        conjunction,
        withheld_by_gate=withheld is not None,
        calibrated_rows=sum(1 for r in counting if r.calibrated),
        correlated_rows=len(folded),
        secretion_raised_rows=sum(1 for r in axis if r.secretion_raised),
    )


def _summary(
    rule: VirulenceRule,
    association: str,
    values: Mapping[str, Any],
    counting: Sequence[AxisRow],
    negatives: Sequence[AxisRow],
    folded: Sequence[AxisRow],
    host: str,
    ran: Sequence[str],
    withheld: str | None,
) -> str:
    """The template text of the block: the decided values in words, never generated. It names the association, its level, the rows, the host track and what the reader must not conclude."""
    where = f"host track {host}"
    if association in ("supported", "candidate"):
        words = _join([_kind_words(r) for r in counting[:4]]) + (f" and {len(counting) - 4} more row(s)" if len(counting) > 4 else "")
        text = f"Virulence axis: {association} at {values['association_level']} ({where}): {words}."
        if values["level_raised_by_secretion"]:
            text += f" The level is raised by the secretion class ({values['level_raised_by_secretion']}); the row exists whatever the class."
        if withheld:
            text += f" {withheld[0].upper()}{withheld[1:]}."
        if folded:
            text += f" {values['independent_supports']} independent support(s): {len(folded)} correlated row(s) counted once."
        if values["effector_candidate"]:
            text += " Effector candidate: an effector-specific family on a classically secreted protein (plant track)."
    elif association == "tested_negative":
        row = negatives[0]
        phenotype = row.qualifiers.get("phenotype") or row.qualifiers.get("phenotype_class") or row.feature_id
        text = (
            f"Virulence axis: tested negative ({where}): PHI-base records {phenotype}"
            + (f" for {values['reference_species']}" if values["reference_species"] else "")
            + (f" on {values['reference_host_kingdom']}" if values["reference_host_kingdom"] else "")
            + "; no positive row."
        )
    else:
        text = f"Virulence axis: none ({where}): no row of the {len(ran)} virulence annotator(s) that ran ({', '.join(ran)}) makes a claim."
    if association in ("supported", "candidate") and values["conflicts_with_tested_negative"]:
        text += " A PHI-base tested negative also exists (conflicts_with_tested_negative)."
    return text


# --------------------------------------------------------------------------- the BGC


def bgc_cargo(rows: Iterable[AnnotationEvidence]) -> BgcStarshipCargo | None:
    """A BGC's Starship cargo position from its ``starship_cargo_bgc`` row (T685), or ``None`` when it has none: a genome input is not assessable and a BGC the element does not overlap has no
    row, and no row is never "not cargo". The row is copied, never recomputed; the lowest evidence id wins if a run wrote more than one."""
    found = sorted((r for r in rows if r.feature_type == BGC_CARGO_FEATURE_TYPE), key=lambda r: r.evidence_id)
    if not found:
        return None
    row = found[0]
    q = row.qualifiers
    if q.get("containment") not in ("contained", "partial") or not (q.get("element_id") or q.get("assembly_accession")):
        return None
    return BgcStarshipCargo(
        element=str(q.get("element_id") or q.get("assembly_accession")),
        family=q.get("element_family") or None,
        element_source=q.get("element_id_source") or None,
        containment=q["containment"],
        overlap_fraction=q.get("overlap_fraction") if q["containment"] == "partial" or q.get("overlap_fraction") is not None else None,
        whole_sequence=bool(q.get("whole_sequence")),
        assembly_accession=q.get("assembly_accession") or None,
        assembly_accession_basis=q.get("assembly_accession_basis") or None,
        evidence_id=row.evidence_id,
        rule_version=str(q["rule_version"]) if q.get("rule_version") is not None else None,
        method=row.method,
    )


# --------------------------------------------------------------------------- the run


#: How the run summary names the state of an annotator of the axis.
RAN, NOT_REQUESTED, FAILED, NOT_IN_RUN = "ran", "not_requested", "failed", "not_in_run"


def annotator_states(rule: VirulenceRule, tool_runs: Sequence[Any]) -> dict[str, dict[str, Any]]:
    """What became of each annotator of the axis in the run, from its tool runs: ``ran`` (at least one tool run is done; the parts that were not are listed with their reason),
    ``failed``, ``not_requested`` (every part, with the recorded reason: the host-context gate, an unchosen licence ...) or ``not_in_run``. The reasons are the report's words, copied."""
    states: dict[str, dict[str, Any]] = {}
    for annotator in rule.annotators:
        runs = [r for r in tool_runs if r.annotator == annotator]
        done = [r for r in runs if r.status == "done"]
        undone = [{"tool": r.tool, "status": r.status, "reason": r.reason} for r in runs if r.status != "done"]
        if done:
            state = RAN
        elif any(r.status == "failed" for r in runs):
            state = FAILED
        elif runs:
            state = NOT_REQUESTED
        else:
            state = NOT_IN_RUN
        states[annotator] = {"state": state, "not_done": undone}
    return states


def run_summary(
    rule: VirulenceRule,
    genes: Sequence[Any],
    bgcs: Sequence[Any],
    decisions: Mapping[str, AxisDecision],
    tool_runs: Sequence[Any],
    host: str,
) -> dict[str, Any]:
    """``metadata.reconciliation.virulence``: the host context, what became of each annotator of the axis (the reasons of the ones that did not run, so an absence is explainable from the
    report alone), the release gate, and the counts of the genes by association and by evidence kind."""
    host = host if host in HOST_TRACKS else "unknown"
    states = annotator_states(rule, tool_runs)
    ran = [a for a, s in states.items() if s["state"] == RAN]
    blocks = [g.virulence for g in genes if g.virulence is not None]
    by_association = {name: 0 for name in ("supported", "candidate", "tested_negative", "none", "not_assessed")}
    for block in blocks:
        by_association[block.association or "not_assessed"] += 1
    by_kind = {kind: sum(1 for b in blocks if kind in b.evidence_kinds) for kind in VIRULENCE_EVIDENCE_KINDS}
    missing = rule.gate.missing_for_supported(host)
    gated = [
        {"annotator": a, "state": s["state"], "reasons": [p["reason"] for p in s["not_done"] if p["reason"]]}
        for a, s in states.items()
        if s["state"] != RAN or s["not_done"]
    ]
    return {
        "status": "assessed" if ran else "not_assessed",
        "method": VIRULENCE_AXIS_METHOD,
        "rule_version": rule.rule_version,
        "policy": POLICY,
        "host_context": host,
        "annotators": states,
        "annotators_ran": ran,
        "not_run": gated,
        "genes_with_block": len(blocks),
        "by_association": by_association,
        "by_evidence_kind": by_kind,
        "release_gate": {
            "open": not missing,
            "host_track": host,
            "requires": list(rule.gate.supported_requires.get(host) or rule.gate.supported_requires["unknown"]),
            "recorded": sorted(rule.gate.measurements),
            "missing": list(missing),
            "names": dict(rule.gate.names),
            "supported_withheld_genes": sum(1 for d in decisions.values() if d.withheld_by_gate),
            "note": (
                "no gene is supported: the calibration measurements are not recorded, so a gene that would be supported is a candidate and its block says why"
                if missing
                else "the calibration measurements are recorded: supported may be set"
            ),
        },
        "classifier_calibration": {
            "constants": {ft: {track: (None if c is None else {"level": c.level, "min_score": c.min_score, "measured": c.measured, "source": c.source}) for track, c in by_track.items()} for ft, by_track in rule.calibration.items()},
            "rows_raised": sum(d.calibrated_rows for d in decisions.values()),
            "note": "a classifier starts at its cap and rises only to a measured constant (T677 D3 = B); a null constant is none measured, so the cap holds",
        },
        "secretion_gate": {
            "reads": "virulence.secretion_gate",
            "raises_for": sorted(rule.secretion_classes),
            "rows_raised": sum(d.secretion_raised_rows for d in decisions.values()),
            "rows_lowered": 0,
            "lowering_allowed": not rule.gate.missing_for_secretion_lowering(),
            "lowering_requires": list(rule.gate.secretion_lowering_requires),
            "note": "the secretion class raises an effector_specific family to E2 and removes no row; no level is lowered, and none may be until T688's measurement 4 is recorded",
        },
        "correlated_sources": {"genes_with_correlated_rows": sum(1 for d in decisions.values() if d.correlated_rows), "rows_counted_once": sum(d.correlated_rows for d in decisions.values())},
        "effector_candidates": sum(1 for b in blocks if b.effector_candidate),
        "starship": {
            "genes_with_cargo_row": sum(1 for b in blocks if "cargo_position" in b.evidence_kinds),
            "genes_with_cargo_and_a_claim": sum(1 for d in decisions.values() if d.starship_sentence),
            "bgcs_with_cargo_row": sum(1 for b in bgcs if b.starship_cargo is not None),
        },
        "note": "the axis changes no role, protein class, reaction class, EC number or level (policy P19, decision 79 D1)",
    }
