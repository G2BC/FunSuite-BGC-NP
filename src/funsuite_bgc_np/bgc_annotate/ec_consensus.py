"""BGC Annotate (Step 2): the EC consensus, policy P17 (T474; spec ``docs/bgc_annotate.md`` §5 rule 3, §6.2 P17 and §23.12;
board decision 58, the user's answer U2; comparison rows A10, A12 and A19).

Before this card ``GeneAnnotation.ec`` was the union of eggNOG-mapper's EC numbers, so a compound-specific or wrong EC reached every
export (four HR-PKS carried 2.3.1.161, lovastatin nonaketide synthase; gliI carried 4.4.1.14, ACC synthase). EC transfer is
unreliable at moderate identity (Rost 2002; Tian & Skolnick 2003), and homology and learned predictors both assign ECs to proteins
whose active site is destroyed (EnzymARC, Sartori et al. 2026). So an EC is reported only when **at least two independent method
families** support it, as the *R. edulis* annotation did (Table S-F3: 2 of 3 votes, orthology counted once). The module is pure: it
reads the rows of ONE protein, the classes reconciliation chose and the integrity labels, and returns the votes. It runs no tool,
reads no file and writes nothing; the policies (``resources/annotation_policies.yaml`` P17) say which rows vote for which family, and
``TOOL_DEFAULTS["bgc_annotate"]`` holds every number.

**The families** (each votes once, whatever the number of its members; the policies list them in this order):

* ``ORTH`` (orthology): eggNOG-mapper's ``ec_number`` rows and the ECs in the KEGG definition of a KO KofamScan assigns
  (``kegg_ko`` ``ec_from_definition``). **An eggNOG EC that rests only on a pathway-specific KEGG ortholog nothing supports is left
  out** (card T493, ``ko_evidence``). eggNOG-mapper writes its ``EC`` and ``KEGG_ko`` columns from the same orthologs and says
  nothing of which KO an EC came from, so the tie is made from KEGG's own definition and never guessed: an eggNOG EC *rests on* a
  withheld KO exactly when that KO's definition (``resources/kegg/ko_specificity.tsv``, or a KofamScan row of the KO on the protein)
  lists the EC, and it rests *only* on it when no other KO the protein is asserted to have (a KO that is not withheld) lists it in a
  definition that is known. A KO whose definition is not known neither ties nor excludes an EC.
* ``REF`` (characterised reference): the best Swiss-Prot Fungi ``ref_hit`` with both coverages at least ``ec_ref_min_coverage``; its
  ECs, each cut to the number of fields decision 56's table (``ec_depth_by_relation``) gives for the hit's taxon relation and
  identity. The taxon relation is the hit's ``taxon_relation`` qualifier (T437: the pinned NCBI taxonomy, ``taxon_relation.py``); a hit whose
  relation is ``not_assessed`` (the genome records no taxon, or the reference's does not resolve, or a row written before T437) takes the row
  ``ec_depth_default_relation`` (R4, the most conservative), so a hit to a reference of an unassessed taxon at identity 1.0 gives three
  fields, not four, and a hit to the genome's own record (R0) gives four. **Since T468 (board decision 61) only the ECs that
  transfer**: the hit's ``ec_transferable`` qualifier lists them (all the ECs of a reference with a shown activity), so a reference
  that gives the level E1 on a phenotype or a pathway claim, or whose ECs rest on similarity, proposes none
  (``ec_ref_require_shown_activity``; **false since T526**, the user's answer of 2026-10-29 "Any experimental entry": every EC of the best
  hit proposes, as T474 built it, and the qualifier is only recorded).
* ``ML`` (learned): HIT-EC's ``ec_prediction`` rows whose probability reaches ``ec_ml_min_probability``.
* ``FAM`` (specialised family classifier): the EC qualifiers of CUPP groups and dbCAN-sub subfamilies (CAZymes only).

**Support.** After ENZYME's normalisation (T489: a transfer is followed to its single target; a deleted, ambiguous or unknown EC
is not a proposal, it is a *rejected* vote) a family supports the EC node X, of any depth from ``ec_consensus_min_depth`` to 4,
when it proposes X or a descendant of X. A node is **accepted** when ``ec_consensus_min_families`` families support it.
``GeneAnnotation.ec`` receives the accepted complete ECs and the accepted partial ECs that have no accepted EC below them (a partial
EC under ``ec_consensus_min_depth`` fields is never reported). Example: ORTH proposes 2.3.1.161, ML 2.3.1.86 and REF 2.3.1.- (R4);
the accepted EC is 2.3.1.-, and the compound-specific 2.3.1.161 is a single-family vote.

**Vetoes**, on an accepted EC (it becomes ``rejected`` with its reason and leaves ``ec``): (a) its class prefix is consistent with
no class the gene's rows reach at E3 or stronger (a multi-domain synthase counts each of its classes; a class that states no prefix
cannot contradict, a class that is no enzyme family contradicts every EC), recorded as a P17 conflict; (b) T277 reads the catalytic
domain of every class that carries the prefix as ``degraded`` (``ec_consensus_block_on_degraded``). An EC never raises a level and
never gives a role (§5 rule 3); ``reaction_class`` stays the E1 claim of P1.

Rows are deterministic functions of the gene's rows, the pinned ENZYME release (names only) and the settings, so a re-run gives the
same bytes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .. import ec_nomenclature as ecn
from .. import taxon_relation as taxrel
from ..consolidation.models import EC_CONSENSUS_METHOD, AnnotationConflict, EcVote, EcVoteSource
from . import ko_evidence as ko_ev

#: The kinds of family (how a family's members are turned into proposals); the policies name one for each family.
KIND_ORTHOLOGY = "orthology"
KIND_REFERENCE = "reference"
KIND_PREDICTION = "prediction"
KIND_FAMILY = "family"
KINDS = (KIND_ORTHOLOGY, KIND_REFERENCE, KIND_PREDICTION, KIND_FAMILY)
#: The taxon relation of a reference hit that has none (T437's relation not recorded or not resolved): the default row decides.
RELATION_NOT_ASSESSED = "not_assessed"
#: The order the levels are compared in (a class is read at E3 or stronger).
_LEVELS = ("E1", "E2", "E3", "E4", "E5")


class EcConsensusError(ValueError):
    """P17 (the policies' ``P17`` block) breaks its own rules."""


class RowLike(Protocol):
    """What the consensus reads of an evidence row (reconciliation's ``Row``)."""

    evidence_id: str
    annotator: str
    feature_type: str
    feature_id: str
    qualifiers: Mapping[str, Any]
    score: float | None
    identity: float | None
    q_coverage: float | None
    t_coverage: float | None
    db_name: str | None


# --------------------------------------------------------------------------- the rule (the policies' P17)


@dataclass(frozen=True)
class Member:
    """Rows of ``feature_type`` an ``annotator`` writes, the ``places`` of each row that hold ECs (the annotator's
    ``ec_fields``), and what the family kind needs of them."""

    annotator: str
    feature_type: str
    places: tuple[str, ...]
    #: ``reference``: the database (``db_name``) whose best hit votes.
    database: str | None = None
    #: ``prediction``: the name of the ``TOOL_DEFAULTS`` entry a row's score must reach.
    min_score_key: str | None = None
    #: ``orthology``: whether an EC of this member is left out when it rests only on a withheld KEGG ortholog (T493).
    ko_check: bool = False


@dataclass(frozen=True)
class Family:
    id: str
    label: str
    kind: str
    members: tuple[Member, ...]

    def member_of(self, row: RowLike) -> Member | None:
        return next((m for m in self.members if m.annotator == row.annotator and m.feature_type == row.feature_type), None)


@dataclass(frozen=True)
class EcRule:
    """The policies' P17 block, checked: the families in their order, the names of the settings it reads and the vetoes."""

    method: str
    rule_version: str
    families: tuple[Family, ...]
    min_families_key: str
    min_depth_key: str
    block_on_degraded_key: str
    ref_min_coverage_key: str
    #: T468: the setting (a boolean) that makes the REF family propose only the ECs the hit's ``transferable_qualifier`` lists, and that qualifier.
    ref_require_activity_key: str
    transferable_qualifier: str
    depth_table_key: str
    default_relation_key: str
    #: A class counts for the vetoes when its level is this or stronger.
    veto_class_level: str
    rule_text: str = ""

    def family(self, family_id: str) -> Family:
        return next(f for f in self.families if f.id == family_id)

    @property
    def annotators(self) -> frozenset[str]:
        return frozenset(m.annotator for f in self.families for m in f.members)


def parse_rule(raw: Any, vocab: Any, defaults: Mapping[str, Any]) -> EcRule:
    """The ``P17`` block of the policies, checked against the vocabulary (each member is an annotator that emits its feature type,
    the places are the shapes :func:`ecn.validate_places` accepts) and against ``TOOL_DEFAULTS["bgc_annotate"]`` (each key it names
    exists, the depth table is a table of ``[minimum identity, fields]`` rows from the strictest down)."""
    if not isinstance(raw, Mapping):
        raise EcConsensusError("P17 is a table")
    method = str(raw.get("method") or "")
    if method != EC_CONSENSUS_METHOD:
        raise EcConsensusError(f"P17 method is {EC_CONSENSUS_METHOD}, not {method!r}")
    version = raw.get("rule_version")
    if not isinstance(version, (int, str)) or isinstance(version, bool) or not str(version):
        raise EcConsensusError("P17 states its rule_version")
    for key_name in (
        "min_families",
        "min_depth",
        "block_on_degraded",
        "ref_min_coverage",
        "ref_requires_shown_activity",
        "depth_table",
        "default_relation",
    ):
        name = raw.get(key_name)
        if not isinstance(name, str) or name not in defaults:
            raise EcConsensusError(f"P17 {key_name} names no setting of TOOL_DEFAULTS['bgc_annotate'] ({name!r})")
    veto_level = str((raw.get("vetoes") or {}).get("class_level") or "")
    if veto_level not in _LEVELS:
        raise EcConsensusError(f"P17 vetoes.class_level is a level, not {veto_level!r}")
    listed = raw.get("families")
    if not isinstance(listed, Mapping) or not listed:
        raise EcConsensusError("P17 lists its families")
    families: list[Family] = []
    for family_id, entry in listed.items():
        where = f"P17 family {family_id}"
        if not isinstance(family_id, str) or not (2 <= len(family_id) <= 8 and family_id.isalpha() and family_id.isupper()):
            raise EcConsensusError(f"{where}: an id of 2 to 8 capital letters")
        if not isinstance(entry, Mapping) or entry.get("kind") not in KINDS:
            raise EcConsensusError(f"{where}: kind is one of {', '.join(KINDS)}")
        members: list[Member] = []
        for member in entry.get("members") or ():
            annotator, feature_type = member.get("annotator"), member.get("feature_type")
            if annotator not in vocab.annotators or feature_type not in vocab.feature_types:
                raise EcConsensusError(f"{where}: {annotator!r}/{feature_type!r} is no annotator and feature type of the vocabulary")
            if not any(emitter.annotator == annotator for emitter in vocab.feature_types[feature_type].emitters):
                raise EcConsensusError(f"{where}: {annotator} does not emit {feature_type}")
            try:
                places = ecn.validate_places(member.get("ec_places") or ())
            except ValueError as exc:
                raise EcConsensusError(f"{where}: {annotator}: {exc}") from exc
            database, min_score = member.get("database"), member.get("min_score")
            if entry["kind"] == KIND_REFERENCE and not database:
                raise EcConsensusError(f"{where}: a reference member names its database")
            if entry["kind"] == KIND_PREDICTION and (not isinstance(min_score, str) or min_score not in defaults):
                raise EcConsensusError(f"{where}: a prediction member names the setting its score must reach")
            ko_check = bool(member.get("ko_check", False))
            if ko_check and entry["kind"] != KIND_ORTHOLOGY:
                raise EcConsensusError(f"{where}: only an orthology member is checked against KEGG orthologs")
            members.append(
                Member(
                    annotator=annotator,
                    feature_type=feature_type,
                    places=places,
                    database=str(database) if database else None,
                    min_score_key=str(min_score) if min_score else None,
                    ko_check=ko_check,
                )
            )
        if not members:
            raise EcConsensusError(f"{where}: lists its members")
        families.append(Family(family_id, str(entry.get("label") or family_id), str(entry["kind"]), tuple(members)))
    if len({f.id for f in families}) != len(families):
        raise EcConsensusError("P17: a family is listed once")
    claimed = [(m.annotator, m.feature_type) for f in families for m in f.members]
    if len(set(claimed)) != len(claimed):
        raise EcConsensusError("P17: a row type votes for one family only (each family votes once)")
    minimum = defaults[raw["min_families"]]
    if not isinstance(minimum, int) or isinstance(minimum, bool) or not 2 <= minimum <= len(families):
        raise EcConsensusError(f"P17: at least 2 families and at most the {len(families)} listed, not {minimum!r}")
    min_depth = defaults[raw["min_depth"]]
    if not isinstance(min_depth, int) or isinstance(min_depth, bool) or not 1 <= min_depth <= 4:
        raise EcConsensusError(f"P17: the minimum depth is 1 to 4, not {min_depth!r}")
    if not isinstance(defaults[raw["block_on_degraded"]], bool):
        raise EcConsensusError("P17: block_on_degraded is true or false")
    if not isinstance(defaults[raw["ref_requires_shown_activity"]], bool):
        raise EcConsensusError("P17: ref_requires_shown_activity is true or false")
    transferable = raw.get("transferable_ec_qualifier")
    if not isinstance(transferable, str) or not transferable:
        raise EcConsensusError("P17 names the qualifier that lists the ECs of a reference that transfer (transferable_ec_qualifier)")
    coverage = defaults[raw["ref_min_coverage"]]
    if not isinstance(coverage, (int, float)) or isinstance(coverage, bool) or not 0.0 < float(coverage) <= 1.0:
        raise EcConsensusError(f"P17: the reference coverage is above 0 and at most 1, not {coverage!r}")
    table = defaults[raw["depth_table"]]
    if not isinstance(table, Mapping) or not table:
        raise EcConsensusError("P17: the depth table is a table (relation -> [[minimum identity, fields], ...])")
    for relation, rows in table.items():
        minima = [row[0] for row in rows] if isinstance(rows, (list, tuple)) and all(len(row) == 2 for row in rows) else None
        if not minima or minima != sorted(minima, reverse=True) or any(not 1 <= row[1] <= 4 for row in rows):
            raise EcConsensusError(f"P17: depth table {relation}: rows [minimum identity, fields 1-4] from the strictest down")
    if defaults[raw["default_relation"]] not in table:
        raise EcConsensusError("P17: the default relation has a row in the depth table")
    return EcRule(
        method=method,
        rule_version=str(version),
        families=tuple(families),
        min_families_key=raw["min_families"],
        min_depth_key=raw["min_depth"],
        block_on_degraded_key=raw["block_on_degraded"],
        ref_min_coverage_key=raw["ref_min_coverage"],
        ref_require_activity_key=raw["ref_requires_shown_activity"],
        transferable_qualifier=transferable,
        depth_table_key=raw["depth_table"],
        default_relation_key=raw["default_relation"],
        veto_class_level=veto_level,
        rule_text=str(raw.get("rule") or ""),
    )


# --------------------------------------------------------------------------- the inputs reconciliation hands over


@dataclass(frozen=True)
class ClassView:
    """A protein class the gene's rows reach (reconciliation's ``ClassMatch``), as the vetoes read it: its prefixes (the class
    map's ``ec_prefixes``), whether it is an enzyme family, the level it reaches, the Pfam accessions of its rows and its
    evidence ids."""

    id: str
    label: str
    enzyme: bool
    ec_prefixes: tuple[str, ...]
    level: str
    pfams: frozenset[str] = frozenset()
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Proposal:
    """One EC a family proposes through one row: ``ec`` is canonical (no ``EC:``), after normalisation and, for a reference, cut
    to the depth its identity allows; ``written`` is the EC as the source wrote it."""

    family: str
    annotator: str
    evidence_id: str
    ec: str
    written: str
    note: str | None = None


@dataclass(frozen=True)
class Dropped:
    """An EC a source wrote that ENZYME does not allow (deleted, ambiguous transfer, unknown), or that the orthology vote left
    out: it is a rejected vote, never a proposal."""

    family: str
    annotator: str
    evidence_id: str
    ec: str
    reason: str
    #: ``enzyme`` (ENZYME does not allow the number) or ``orth_ko`` (the orthology vote left it out, card T493).
    kind: str = "enzyme"


@dataclass
class EcDecision:
    """What the consensus decided for one protein."""

    ec: list[str] = field(default_factory=list)
    votes: list[EcVote] = field(default_factory=list)
    #: The sentences the gene's summary adds (accepted ECs with their families, single-family ECs, rejected ECs).
    words: list[str] = field(default_factory=list)
    conflicts: list[AnnotationConflict] = field(default_factory=list)
    #: The evidence ids behind every vote.
    evidence_ids: set[str] = field(default_factory=set)
    #: Proposals of fewer than ``ec_consensus_min_depth`` fields (never reported) and ECs the orthology vote left out.
    below_min_depth: int = 0
    #: Texts a source wrote as an EC that are none (nothing to vote on).
    not_an_ec: int = 0
    orth_withheld: list[tuple[str, str]] = field(default_factory=list)  # (EC, KO)
    #: Why each rejected vote is rejected, by EC (``EC:..``): ``class`` (veto a), ``degraded`` (veto b), ``enzyme`` (veto c),
    #: ``orth_ko`` (left out of the orthology vote, T493).
    rejection_kinds: dict[str, str] = field(default_factory=dict)


# --------------------------------------------------------------------------- one row's ECs


@dataclass(frozen=True)
class Checked:
    """One EC of a row after the runner's ENZYME check: as written, normalised (``None``: dropped), status, reason."""

    written: str
    normalised: str | None
    status: str
    reason: str | None


def row_checks(row: RowLike, places: Sequence[str]) -> list[Checked]:
    """The ECs of ``row`` in ``places`` with what the runner's check (T489) stamped on them. A row written before the check (no
    ``ec_status``) gives each EC as written when it parses (status ``unchecked``) and none otherwise. Mirrors
    :func:`ecn.stamp_row`: a row that *is* one EC (``feature_id``) has scalar stamps, any other has stamps keyed by the EC as
    written."""
    mapping = {"feature_id": row.feature_id, "qualifiers": row.qualifiers}
    written_ecs = ecn.row_ecs(mapping, places)
    q = row.qualifiers
    out: list[Checked] = []
    scalar = tuple(places) == ("feature_id",)
    for written in written_ecs:
        if ecn.STATUS_QUALIFIER not in q:
            canonical = ecn.canonical(written)
            out.append(Checked(written, canonical, "unchecked" if canonical else ecn.UNKNOWN, None if canonical else ecn.UNKNOWN))
            continue
        if scalar:
            status, normalised, reason = q.get(ecn.STATUS_QUALIFIER), q.get(ecn.NORMALISED_QUALIFIER), q.get(ecn.REASON_QUALIFIER)
        else:
            statuses = q.get(ecn.STATUS_QUALIFIER)
            norms = q.get(ecn.NORMALISED_QUALIFIER)
            reasons = q.get(ecn.REASON_QUALIFIER)
            if not isinstance(statuses, Mapping) or written not in statuses:
                canonical = ecn.canonical(written)  # a stamp that does not list this EC: as written
                out.append(Checked(written, canonical, "unchecked" if canonical else ecn.UNKNOWN, None))
                continue
            status = statuses.get(written)
            normalised = norms.get(written) if isinstance(norms, Mapping) else None
            reason = reasons.get(written) if isinstance(reasons, Mapping) else None
        canonical = ecn.canonical(normalised) if isinstance(normalised, str) and normalised else None
        out.append(Checked(written, canonical, str(status), str(reason) if reason else None))
    return out


def _dropped_reason(check: Checked, row: RowLike) -> str:
    release = row.qualifiers.get(ecn.RELEASE_QUALIFIER) or "unrecorded"
    why = (check.reason or check.status or "not normalised").replace("_", " ")
    return f"ENZYME release {release} lists {check.written} as {why}, so it is not an EC number a family can propose (policy P17, card T489)"


# --------------------------------------------------------------------------- the decision


def ec_sort_key(ec: str) -> tuple[int, ...]:
    """A numeric order for ``EC:x.x.x.x`` (a partial EC before the numbers below it, a preliminary serial after the numbered)."""
    fields = ecn.parse_ec(ec.removeprefix("EC:"))
    if fields is None:
        return (10**9,)
    out: list[int] = []
    for part in fields:
        if part == "-":
            out.append(-1)
        elif part.startswith("n"):
            out.append(10**6 + int(part[1:]))
        else:
            out.append(int(part))
    return tuple(out)


def reference_digits(identity: float | None, relation: str, table: Mapping[str, Any], default_relation: str) -> int:
    """How many EC fields a reference hit supports (decision 56's table, ``ec_depth_by_relation``): the first row of the
    relation's rows (the default relation's for ``not_assessed`` and for a relation the table does not list) the identity
    reaches; ``0`` (no EC) when it reaches none."""
    rows = table.get(relation) or table[default_relation]
    for minimum, digits in rows:
        if identity is not None and identity >= float(minimum):
            return int(digits)
    return 0


def reference_ec_depth(row: RowLike, rule: EcRule, values: Mapping[str, Any]) -> tuple[int, str]:
    """The EC fields a reference hit supports and the words for the row of decision 56's table that decided it (card T438): the one place
    P17's REF family and P1's reaction class (``reconcile._reaction_class``) read the depth from, so the two never disagree."""
    table = values[rule.depth_table_key]
    default_relation = str(values[rule.default_relation_key])
    relation = reference_relation(row)
    digits = reference_digits(row.identity, relation, table, default_relation)
    applied = relation if relation in table else default_relation
    if relation == RELATION_NOT_ASSESSED:
        return digits, f"{applied} row (taxon relation not assessed)"
    if relation in table:
        return digits, f"{applied} row ({taxrel.RELATION_NAMES[relation].replace('_', ' ')})"
    return digits, f"{applied} row (relation {relation}, {taxrel.RELATION_NAMES[relation].replace('_', ' ')}, has no row of its own)"


def cut_ec(ec: str, digits: int) -> str | None:
    """``ec`` cut to its first ``digits`` fields (``2.1.1.293`` to ``2.1.1.-``); ``ec`` as written when it has no more fields; ``None`` when
    ``digits`` is zero. An EC that does not parse is returned as written: it cannot be cut, and the caller says what it transfers."""
    canonical = ecn.canonical(ec)
    if digits <= 0:
        return None
    if canonical is None or ecn.depth(canonical) <= digits:
        return ec
    return ecn.parent(canonical, digits)


def reference_relation(row: RowLike) -> str:
    """A reference hit's taxon relation (R0 to R5, T437: the row's ``taxon_relation`` qualifier). A row with none (written before T437, or the
    standalone search of a FASTA) or with a value no relation is called is ``not_assessed`` and the policies' default relation row decides
    (the most conservative)."""
    relation = row.qualifiers.get("taxon_relation")
    return relation if relation in taxrel.RELATIONS else RELATION_NOT_ASSESSED


def prefix_consistent(ec: str, prefix: str) -> bool:
    """Whether the EC ``ec`` (canonical) is not contradicted by a class prefix (``2.3.1.``, ``6.``): every field both give must be
    equal, so ``2.-.-.-`` agrees with ``2.3.1.`` and ``2.3.1.-`` agrees with ``2.``; fields the EC does not give say nothing."""
    fields = ecn.parse_ec(ec)
    if fields is None:
        return False
    given = ecn.depth(ec)
    for index, wanted in enumerate(part for part in prefix.split(".") if part):
        if index >= given:
            break
        if fields[index] != wanted:
            return False
    return True


def _class_allows(klass: ClassView, ec: str) -> bool:
    """Whether a class leaves room for ``ec``: it states no prefix and is an enzyme family (nothing to contradict), or states a
    prefix the EC agrees with. A class that is no enzyme family states no EC and contradicts every EC (as P1's check)."""
    if not klass.ec_prefixes:
        return klass.enzyme
    return any(prefix_consistent(ec, prefix) for prefix in klass.ec_prefixes)


def _enzyme_name(ec: str, nomenclature: ecn.Nomenclature | None) -> str | None:
    if nomenclature is None:
        return None
    return nomenclature.accepted_name(ec) if ecn.depth(ec) == 4 else nomenclature.class_name(ec)


def _words(vote: EcVote) -> str:
    return f"{vote.ec} ({'+'.join(vote.families)})"


def _listed(items: Sequence[str], limit: int) -> str:
    shown = ", ".join(items[:limit])
    return shown + (f" and {len(items) - limit} more" if len(items) > limit else "")


def ko_definition_ecs(rows: Iterable[RowLike], table: ko_ev.SpecificityTable | None) -> dict[str, set[str]]:
    """The ECs in the KEGG definition of each KO the protein's rows name: from the ``ec_from_definition`` KofamScan writes on its
    rows (assigned or candidate: the definition is the KO's, not the hit's) and, for a KO the specificity table lists, from its
    KEGG definition. A KO whose definition is in neither is absent: nothing is known of it."""
    out: dict[str, set[str]] = {}
    for row in rows:
        if row.feature_type not in ("kegg_ko", "kegg_ko_candidate"):
            continue
        found = out.setdefault(row.feature_id, set())
        for written in row.qualifiers.get("ec_from_definition") or ():
            canonical = ecn.canonical(written)
            if canonical:
                found.add(canonical)
        if table is not None:
            found.update(c for c in (ecn.canonical(e) for e in table.ecs_of(row.feature_id)) if c)
    return {ko: ecs for ko, ecs in out.items() if ecs}


def decide(
    rows: Sequence[RowLike],
    rule: EcRule,
    values: Mapping[str, Any],
    *,
    classes: Sequence[ClassView] = (),
    integrity_by_pfam: Mapping[str, str] | None = None,
    ko_assessments: Mapping[str, ko_ev.KoAssessment] | None = None,
    ko_table: ko_ev.SpecificityTable | None = None,
    nomenclature: ecn.Nomenclature | None = None,
) -> EcDecision:
    """The EC votes of one protein from its rows (``rows``: every row reconciliation reads, ignored sources already removed).

    ``classes`` are the classes the rows reach, ``integrity_by_pfam`` T277's label per Pfam, ``ko_assessments`` T493's
    assessment of each ``kegg_ko`` row (what is withheld) and ``ko_table`` the KEGG definitions of the specific KOs;
    ``nomenclature`` names the ECs (``None``: no name)."""
    min_families = int(values[rule.min_families_key])
    min_depth = int(values[rule.min_depth_key])
    block_on_degraded = bool(values[rule.block_on_degraded_key])
    decision = EcDecision()
    proposals: list[Proposal] = []
    dropped: list[Dropped] = []

    assessments = ko_assessments or {}
    withheld_kos = {a.ko for a in assessments.values() if a.withheld}
    asserted_kos = {a.ko for a in assessments.values() if not a.withheld}
    ko_ecs = ko_definition_ecs(rows, ko_table)
    reasons_of_ko = {a.ko: a for a in assessments.values() if a.withheld}

    for family in rule.families:
        family_rows = [(row, member) for row in rows if (member := family.member_of(row)) is not None]
        if not family_rows:
            continue
        if family.kind == KIND_REFERENCE:
            _reference_proposals(family, family_rows, rule, values, proposals, dropped, decision)
            continue
        for row, member in family_rows:
            if family.kind == KIND_PREDICTION:
                floor = float(values[member.min_score_key]) if member.min_score_key else 0.0
                if row.score is None or row.score < floor:
                    continue
            for check in row_checks(row, member.places):
                if check.normalised is None:
                    dropped.append(Dropped(family.id, row.annotator, row.evidence_id, check.written, _dropped_reason(check, row)))
                    continue
                if member.ko_check:
                    tied = _tied_withheld_ko(check, withheld_kos, asserted_kos, ko_ecs)
                    if tied is not None:
                        assessed = reasons_of_ko[tied]
                        decision.orth_withheld.append((check.normalised, tied))
                        dropped.append(
                            Dropped(
                                family.id,
                                row.annotator,
                                row.evidence_id,
                                check.normalised,
                                f"left out of the orthology vote: {check.normalised} rests only on the eggNOG KEGG ortholog {tied}, "
                                f"specific to one pathway or compound ({', '.join(assessed.flags)}), which no KofamScan row supports: {assessed.reason} (card T493)",
                                kind="orth_ko",
                            )
                        )
                        continue
                proposals.append(Proposal(family.id, row.annotator, row.evidence_id, check.normalised, check.written, _note_for(check)))

    # nodes: every EC a family proposes and each ancestor down to the minimum depth, with the families that support it
    nodes: dict[str, dict[str, list[Proposal]]] = {}
    for proposal in proposals:
        depth = ecn.depth(proposal.ec)
        if depth < min_depth:
            decision.below_min_depth += 1
            continue
        for at in range(min_depth, depth + 1):
            node = ecn.parent(proposal.ec, at)
            assert node is not None
            bucket = nodes.setdefault(node, {}).setdefault(proposal.family, [])
            if not any(p.evidence_id == proposal.evidence_id and p.ec == proposal.ec for p in bucket):
                bucket.append(proposal)
    accepted_by_count = {node for node, by_family in nodes.items() if len(by_family) >= min_families}

    strong = [c for c in classes if _LEVELS.index(c.level) <= _LEVELS.index(rule.veto_class_level)]
    vetoes: dict[str, tuple[str, str]] = {}  # node -> (veto, reason)
    for node in sorted(accepted_by_count, key=ec_sort_key):
        reason = _veto_class(node, strong)
        if reason is not None:
            vetoes[node] = ("class", reason)
        elif block_on_degraded and (reason := _veto_degraded(node, strong, integrity_by_pfam or {})) is not None:
            vetoes[node] = ("degraded", reason)

    def has_descendant(node: str, among: Iterable[str]) -> bool:
        return any(ecn.is_ancestor(node, other) for other in among)

    live = {node for node in accepted_by_count if node not in vetoes}
    votes: list[EcVote] = []
    for node in sorted(nodes, key=ec_sort_key):
        by_family = nodes[node]
        if node in live:
            if has_descendant(node, live):
                continue  # covered by an accepted EC below it: that one is reported
            status, reason = "accepted", None
        elif node in vetoes:
            if has_descendant(node, accepted_by_count):
                continue
            status, reason = "rejected", vetoes[node][1]
            decision.rejection_kinds[f"EC:{node}"] = vetoes[node][0]
            if vetoes[node][0] == "class":
                decision.conflicts.append(_veto_conflict(by_family, strong, reason))
        elif node in accepted_by_count:
            continue
        else:
            if has_descendant(node, nodes):
                continue  # implied by a deeper proposal of the same family
            status, reason = "single_family", None
        votes.append(_vote(node, status, reason, by_family, rule, nomenclature))

    # ECs a source wrote that cannot count (deleted, ambiguous, unknown) or the orthology vote left out: one rejected vote each.
    # An EC that is also a node of the votes keeps its vote and gains the reason; a text that is no EC number has no vote.
    extra: dict[str, list[Dropped]] = {}
    for item in dropped:
        canonical = ecn.canonical(item.ec)
        if canonical is None:
            decision.not_an_ec += 1
            continue
        extra.setdefault(canonical, []).append(item)
    for ec, items in sorted(extra.items(), key=lambda kv: ec_sort_key(kv[0])):
        label = f"EC:{ec}"
        reason = "; ".join(sorted({item.reason for item in items}))
        existing = next((i for i, vote in enumerate(votes) if vote.ec == label), None)
        if existing is not None:
            votes[existing] = votes[existing].model_copy(update={"reason": "; ".join(filter(None, [votes[existing].reason, reason]))})
            continue
        if ec in nodes:
            decision.words.append(f"{label}: {reason}.")  # a node an accepted EC below it covers: said, not voted twice
            continue
        families = [f.id for f in rule.families if any(item.family == f.id for item in items)]
        sources = _unique_sources(
            [
                EcVoteSource(family=item.family, annotator=item.annotator, evidence_id=item.evidence_id, ec=label)
                for item in sorted(items, key=lambda i: (families.index(i.family), i.annotator, i.evidence_id))
            ]
        )
        votes.append(EcVote(ec=label, depth=ecn.depth(ec), families=families, sources=sources, status="rejected", reason=reason))
        decision.rejection_kinds[label] = "orth_ko" if all(item.kind == "orth_ko" for item in items) else "enzyme"

    order = {"accepted": 0, "single_family": 1, "rejected": 2}
    votes.sort(key=lambda v: (order[v.status], ec_sort_key(v.ec)))
    decision.votes = votes
    decision.ec = [v.ec for v in votes if v.status == "accepted"]
    decision.evidence_ids = {s.evidence_id for v in votes for s in v.sources}
    decision.words = _summary_words(votes, min_families) + decision.words
    return decision


def _note_for(check: Checked) -> str | None:
    if check.status == ecn.TRANSFERRED and check.normalised and check.written != check.normalised:
        return f"{check.written} was transferred to {check.normalised} (ENZYME)"
    return None


def _tied_withheld_ko(check: Checked, withheld: set[str], asserted: set[str], ko_ecs: Mapping[str, set[str]]) -> str | None:
    """The withheld KEGG ortholog an eggNOG EC rests only on, or ``None``. The EC rests on a withheld KO when that KO's KEGG
    definition lists it (as normalised or as written), and rests only on it when no other KO the protein is asserted to have
    lists it in a definition that is known. A KO whose definition is not known neither ties nor excludes (never guessed)."""
    spellings = {s for s in (check.normalised, ecn.canonical(check.written)) if s}
    tied = sorted(ko for ko in withheld if spellings & ko_ecs.get(ko, set()))
    if not tied:
        return None
    if any(spellings & ko_ecs.get(ko, set()) for ko in asserted):
        return None
    return tied[0]


def _reference_proposals(
    family: Family,
    family_rows: Sequence[tuple[RowLike, Member]],
    rule: EcRule,
    values: Mapping[str, Any],
    proposals: list[Proposal],
    dropped: list[Dropped],
    decision: EcDecision,
) -> None:
    """The REF family: for each member database, the best hit with both coverages at the floor votes with its ECs, each cut to
    the fields the depth table gives for its relation and identity (zero fields: the hit proposes nothing)."""
    floor = float(values[rule.ref_min_coverage_key])
    require_activity = bool(values[rule.ref_require_activity_key])
    for database in sorted({m.database for _, m in family_rows if m.database}):
        eligible = [
            (row, member)
            for row, member in family_rows
            if member.database == database
            and row.db_name == database
            and (row.q_coverage or 0.0) >= floor
            and (row.t_coverage or 0.0) >= floor
        ]
        if not eligible:
            continue
        best, member = max(eligible, key=lambda item: (item[0].identity or 0.0, item[0].score or 0.0, item[0].evidence_id))
        digits, basis = reference_ec_depth(best, rule, values)
        name = best.qualifiers.get("name") or best.feature_id
        listed = best.qualifiers.get(rule.transferable_qualifier)
        transfers = {str(item) for item in listed} if isinstance(listed, (list, tuple)) else None  # None: a row that records no such list
        withheld: list[str] = []
        for check in row_checks(best, member.places):
            if check.normalised is None:
                dropped.append(Dropped(family.id, best.annotator, best.evidence_id, check.written, _dropped_reason(check, best)))
                continue
            if digits == 0:
                continue
            if require_activity and transfers is not None and check.written not in transfers:
                withheld.append(check.written)  # T468: the reference shows no activity for this EC: it votes for nothing
                continue
            ec = check.normalised if ecn.depth(check.normalised) <= digits else ecn.parent(check.normalised, digits)
            assert ec is not None
            codes = best.qualifiers.get("ec_evidence")
            evidence_codes = codes.get(check.written) if isinstance(codes, Mapping) else None
            note = (
                f"{name} at identity {best.identity:.2f}: {digits} EC field(s) by decision 56's {basis}"
                + (f"; {check.normalised} cut to {ec}" if ec != check.normalised else "")
                + ("; experimental in Swiss-Prot" if check.written in (best.qualifiers.get("ec_experimental") or ()) else "")
                + (f"; evidence {', '.join(evidence_codes)}" if evidence_codes else "")
            )
            proposals.append(Proposal(family.id, best.annotator, best.evidence_id, ec, check.written, note))
        if withheld and best.qualifiers.get("experimental"):  # a reference with no experimental evidence at all is not remarked on: nothing was expected of it
            decision.words.append(
                f"{name} ({best.feature_id}, identity {best.identity:.2f}) states {', '.join(f'EC {w}' for w in withheld)}, which the "
                f"characterised-reference family does not propose: " + _not_transferred_reason(best) + " (policy P17, decision 61)."
            )


def _not_transferred_reason(row: RowLike) -> str:
    """Why the ECs of a reference that has experimental evidence do not transfer (T468): it shows no activity, in the annotator's own words
    where it wrote them (``function_withheld``, on a hit at the E1 thresholds)."""
    written = row.qualifiers.get("function_withheld")
    return str(written) if written else "its experimental evidence is not of an activity and no EC number of it has experimental evidence of its own"


def _veto_class(node: str, strong: Sequence[ClassView]) -> str | None:
    """Veto (a): the EC's class prefix agrees with no class the gene's rows reach at E3 or stronger. A gene with no such class
    has nothing to contradict the EC."""
    if not strong or any(_class_allows(klass, node) for klass in strong):
        return None
    described = "; ".join(
        f"{klass.label} ({'EC ' + ', '.join(klass.ec_prefixes) if klass.ec_prefixes else 'no EC number: it is no enzyme family'})"
        for klass in strong
    )
    return f"EC:{node} is inconsistent with every class the gene's rows reach at E3 or stronger: {described} (policy P17, veto a)"


def _veto_degraded(node: str, strong: Sequence[ClassView], integrity_by_pfam: Mapping[str, str]) -> str | None:
    """Veto (b): every class that carries the EC's prefix has a catalytic domain T277 reads as degraded. Homology and learned
    predictors cannot see a destroyed active site (EnzymARC)."""
    carrying = [klass for klass in strong if klass.ec_prefixes and any(prefix_consistent(node, p) for p in klass.ec_prefixes)]
    if not carrying:
        return None
    degraded = [(klass, sorted(p for p in klass.pfams if integrity_by_pfam.get(p) == "degraded")) for klass in carrying]
    if any(not pfams for _, pfams in degraded):
        return None
    described = "; ".join(f"{klass.label} ({', '.join(pfams)})" for klass, pfams in degraded)
    return f"EC:{node} is carried only by classes whose catalytic domain is degraded: {described}; homology and a learned predictor cannot see a destroyed active site (policy P17, veto b, card T277)"


def _veto_conflict(by_family: Mapping[str, Sequence[Proposal]], strong: Sequence[ClassView], reason: str) -> AnnotationConflict:
    ids = {p.evidence_id for proposals in by_family.values() for p in proposals}
    ids.update(evidence_id for klass in strong for evidence_id in klass.evidence_ids)
    return AnnotationConflict(policy="P17", evidence_ids=sorted(ids), note=reason)


def _unique_sources(sources: Sequence[EcVoteSource]) -> list[EcVoteSource]:
    seen: set[tuple[str, str, str]] = set()
    out: list[EcVoteSource] = []
    for source in sources:
        identity = (source.family, source.evidence_id, source.ec)
        if identity not in seen:
            seen.add(identity)
            out.append(source)
    return out


def _vote(
    node: str,
    status: str,
    reason: str | None,
    by_family: Mapping[str, Sequence[Proposal]],
    rule: EcRule,
    nomenclature: ecn.Nomenclature | None,
) -> EcVote:
    families = [f.id for f in rule.families if f.id in by_family]
    sources = [
        EcVoteSource(family=f, annotator=p.annotator, evidence_id=p.evidence_id, ec=f"EC:{p.ec}", note=p.note)
        for f in families
        for p in sorted(by_family[f], key=lambda p: (p.annotator, p.evidence_id, ec_sort_key(p.ec)))
    ]
    return EcVote(
        ec=f"EC:{node}",
        depth=ecn.depth(node),
        families=families,
        sources=_unique_sources(sources),
        status=status,  # type: ignore[arg-type]
        reason=reason,
        enzyme_name=_enzyme_name(node, nomenclature),
    )


def _summary_words(votes: Sequence[EcVote], min_families: int = 2, limit: int = 5) -> list[str]:
    """The sentences a gene's summary adds: the accepted ECs with their families, the single-family ECs as not accepted, and
    the rejected ones with their reasons (each list capped; the votes hold the rest)."""
    accepted = [_words(v) for v in votes if v.status == "accepted"]
    single = [_words(v) for v in votes if v.status == "single_family"]
    rejected = [v for v in votes if v.status == "rejected"]
    words: list[str] = []
    if accepted:
        words.append(f"EC numbers (P17 consensus): {_listed(accepted, 8)}.")
    if single:
        words.append(f"Not accepted ({'one family' if min_families == 2 else f'fewer than {min_families} families'}): {_listed(single, limit)}.")
    if rejected:
        words.append(f"Rejected: {_listed([f'{v.ec} ({v.reason})' for v in rejected], 2)}.")
    return words


def family_pattern(vote: EcVote) -> str:
    """The families that support a vote as ``ORTH+REF+ML`` (the pattern of Table S-F3)."""
    return "+".join(vote.families)


__all__ = [
    "ClassView",
    "EcConsensusError",
    "EcDecision",
    "EcRule",
    "Family",
    "Member",
    "Proposal",
    "cut_ec",
    "decide",
    "family_pattern",
    "ko_definition_ecs",
    "parse_rule",
    "prefix_consistent",
    "reference_digits",
    "reference_ec_depth",
    "reference_relation",
]
