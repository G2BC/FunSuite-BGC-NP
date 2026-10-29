"""BGC Annotate (Step 2): what a KEGG ortholog says about a protein, and what supports it (T493; spec
``docs/bgc_annotate.md`` §6.2 P4, §18.8 and §27.9; board decisions 58 and 59, comparison rows A08 and A09).

eggNOG-mapper transfers a KEGG ortholog (KO) from the seed ortholog's group, with no score of the KO's own, so a
pathway- or compound-specific KO lands on every enzyme of the family (the *R. edulis* audit: four helvolic-acid P450 KOs on
each of 20 P450s, compound-specific PKS KOs on 19 PKS). Two facts are read about each ``kegg_ko`` row before reconciliation
uses it:

* **Specificity** (:class:`SpecificityTable`, ``resources/kegg/ko_specificity.tsv``, written once by
  ``build_ko_specificity.py`` from KEGG's REST API): the flags ``R1`` (every non-overview KEGG map of the KO is a
  secondary-metabolite map), ``R2`` (member of BRITE ko01008), ``R3`` (the definition names the compound one pathway makes:
  a proposed pattern list) and ``R4`` (every KEGG module of the KO is a secondary-metabolite module). A KO the table lacks
  carries none. Every ``kegg_ko`` row (eggNOG-mapper's and KofamScan's) gets the qualifier ``ko_specificity``.
* **Support** (S1 alone, decision 59: UniProt writes no KO cross-references, so a characterized reference corroborates
  nothing): a KofamScan row of the same KO on the same protein, that is an assigned ``kegg_ko`` row, or a
  ``kegg_ko_candidate`` whose ``score_ratio`` (score over the KO's threshold) is at least
  ``TOOL_DEFAULTS["bgc_annotate"]["ko_support_min_score_ratio"]`` (0.5, the *R. edulis* audit's F20: under half it is no
  support). A KofamScan row stands for itself, so only the other annotators' ``kegg_ko`` rows (eggNOG-mapper's) are checked
  and get ``ko_support`` (``kofamscan_assigned``, ``kofamscan_score_ratio`` or ``none``), ``ko_support_reason`` (the
  sentence that says which) and ``ko_withheld``. **A KO KofamScan cannot judge is unsupported** (T492's follow-up: KOfam
  gives 1,866 of its 28,453 KOs no threshold, LovB's K20981 among them, so KofamScan never assigns them and a hit has no
  ratio; the conservative reading, decided in T493): the reason says so. The same holds when KofamScan did not run.

An eggNOG-mapper KO that carries a flag and has no support is **withheld** (:attr:`KoAssessment.withheld`): reconciliation
does not let it inform the gene's level, and the orthology vote (P17, T474) and the naming (T476) must not read it either.
The row stays in the evidence table, with the reason. The same support decides P4 (the card's "corroborated"): a
primary-metabolism KO moves an edge gene's role to ``housekeeping_likely`` only when it is supported
(``P4.require_ko_support``); otherwise the gene keeps its role and gets the flag, "uncorroborated eggNOG KO".

One function, :func:`assess`, decides all of it from a protein's rows; reconciliation calls it for each protein, and the runner
calls :func:`stamp_qualifiers` (the same function) on the rows it writes to the evidence tables, so the tables and the
summaries cannot differ. The qualifiers are written when the rows are assembled and are never stored in the annotators'
caches, so a new table or a new ratio costs no tool run.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

#: The table inside ``resources/`` and the line that ends its prose header and opens its YAML header.
SPECIFICITY_PATH = ("kegg", "ko_specificity.tsv")
YAML_MARKER = "#---"
FLAGS: tuple[str, ...] = ("R1", "R2", "R3", "R4")
COLUMNS: tuple[str, ...] = ("ko", "definition", *FLAGS)

#: The qualifiers written on a ``kegg_ko`` row.
SPECIFICITY_QUALIFIER = "ko_specificity"
SUPPORT_QUALIFIER = "ko_support"
SUPPORT_REASON_QUALIFIER = "ko_support_reason"
SUPPORT_EVIDENCE_QUALIFIER = "ko_support_evidence_id"
WITHHELD_QUALIFIER = "ko_withheld"

#: The values of ``ko_support``.
SUPPORT_ASSIGNED = "kofamscan_assigned"
SUPPORT_RATIO = "kofamscan_score_ratio"
SUPPORT_NONE = "none"
SUPPORT_VALUES: tuple[str, ...] = (SUPPORT_ASSIGNED, SUPPORT_RATIO, SUPPORT_NONE)

_KO = re.compile(r"K\d{5}")
#: The ``[EC:...]`` of a KEGG definition: one or more numbers, space-separated, each possibly incomplete (``1.1.1.-``).
_DEFINITION_EC = re.compile(r"\[EC:([^\]]+)\]")


def definition_ecs(definition: str | None) -> tuple[str, ...]:
    """The EC numbers a KEGG definition writes in its ``[EC:...]`` brackets, as KEGG writes them, each once and in order
    (``"lovastatin nonaketide synthase [EC:2.3.1.161]"`` gives ``("2.3.1.161",)``): what ties an EC to a KEGG ortholog (P17's
    orthology vote, T474). A definition with no bracket names none."""
    seen: dict[str, None] = {}
    for found in _DEFINITION_EC.finditer(definition or ""):
        for token in found.group(1).split():
            seen.setdefault(token.strip(), None)
    return tuple(seen)


class KoEvidenceError(ValueError):
    """The KO specificity table or the policy that reads it breaks its own rules."""


# --------------------------------------------------------------------------- the specificity table


@dataclass(frozen=True)
class SpecificityTable:
    """``ko_specificity.tsv``: the KOs with at least one flag, their KEGG definitions and the provenance header."""

    flags: Mapping[str, tuple[str, ...]]
    definitions: Mapping[str, str]
    header: Mapping[str, Any]
    sha256: str

    @property
    def version(self) -> str:
        return str(self.header.get("version"))

    def flags_of(self, ko: str) -> tuple[str, ...]:
        """The flags of ``ko`` (``R1`` .. ``R4``, in that order); empty for a KO the table does not list."""
        return self.flags.get(ko, ())

    def ecs_of(self, ko: str) -> tuple[str, ...]:
        """The EC numbers in the KEGG definition of ``ko`` (``definition_ecs``); empty for a KO the table does not list (it holds
        the flagged KOs only) and for one whose definition names none."""
        return definition_ecs(self.definitions.get(ko))


def parse_specificity(text: str | bytes) -> SpecificityTable:
    """The table of ``text`` (checked: the YAML header after the ``#---`` line, the exact columns, ``K#####`` KOs once and in
    order, ``0`` or ``1`` flags, at least one flag on every row)."""
    import yaml  # PyYAML is a base dependency; imported here so importing the module reads nothing

    raw = text if isinstance(text, bytes) else text.encode("utf-8")
    lines = raw.decode("utf-8").splitlines()
    comments = [line for line in lines if line.startswith("#")]
    if YAML_MARKER not in comments:
        raise KoEvidenceError(f"ko_specificity.tsv: the header has no {YAML_MARKER!r} line before its YAML")
    yaml_lines = [line[1:].removeprefix(" ") for line in comments[comments.index(YAML_MARKER) + 1 :]]
    header = yaml.safe_load("\n".join(yaml_lines))
    if not isinstance(header, Mapping) or not header.get("version"):
        raise KoEvidenceError("ko_specificity.tsv: the YAML header states no version")
    body = [line for line in lines if not line.startswith("#") and line.strip()]
    if not body or tuple(body[0].split("\t")) != COLUMNS:
        raise KoEvidenceError(f"ko_specificity.tsv: the columns must be {', '.join(COLUMNS)}")
    flags: dict[str, tuple[str, ...]] = {}
    definitions: dict[str, str] = {}
    previous = ""
    for line in body[1:]:
        cells = line.split("\t")
        if len(cells) != len(COLUMNS):
            raise KoEvidenceError(f"ko_specificity.tsv: a row has {len(cells)} cells, not {len(COLUMNS)}: {line[:60]!r}")
        ko, definition, *marks = cells
        if not _KO.fullmatch(ko) or ko <= previous or ko in flags:
            raise KoEvidenceError(f"ko_specificity.tsv: {ko!r} is no K##### in order, once")
        if any(mark not in ("0", "1") for mark in marks):
            raise KoEvidenceError(f"ko_specificity.tsv: {ko}: the flags are 0 or 1")
        found = tuple(flag for flag, mark in zip(FLAGS, marks, strict=True) if mark == "1")
        if not found:
            raise KoEvidenceError(f"ko_specificity.tsv: {ko} is listed with no flag")
        flags[ko], definitions[ko], previous = found, definition, ko
    return SpecificityTable(flags=flags, definitions=definitions, header=header, sha256=hashlib.sha256(raw).hexdigest())


def load_specificity() -> SpecificityTable:
    """The package's table, read and checked (callers cache it: :func:`.reconcile.load_resources`)."""
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in SPECIFICITY_PATH:  # chained: Traversable.joinpath takes several arguments only from Python 3.11 (T449a)
        node = node.joinpath(part)
    return parse_specificity(node.read_bytes())


@cache
def primary_metabolism_kos() -> frozenset[str]:
    """P4's KEGG orthologs (``resources/primary_metabolism_kos.yaml``, card T346): read here so an annotator's summary can say how
    many of its KO rows are on the list (T487). Reconciliation reads and checks the file itself and alone decides P4; this
    loader only lists the ``kos`` of the committed file."""
    import yaml  # PyYAML is a base dependency; imported here so importing the module reads nothing

    node = resources.files("funsuite_bgc_np").joinpath("resources").joinpath("primary_metabolism_kos.yaml")
    document = yaml.safe_load(node.read_bytes())
    kos = document.get("kos") if isinstance(document, Mapping) else None
    if not isinstance(kos, list) or not all(isinstance(ko, str) and _KO.fullmatch(ko) for ko in kos):
        raise KoEvidenceError("primary_metabolism_kos.yaml: kos is a list of K##### ids")
    return frozenset(kos)


# --------------------------------------------------------------------------- the rule (the policies' ``ko_evidence``)


@dataclass(frozen=True)
class KoRule:
    """The policies' ``ko_evidence`` section: which rows are KO rows, which annotator supports them and how."""

    feature_type: str
    support_annotator: str
    assigned_feature_type: str
    candidate_feature_type: str
    ratio_qualifier: str
    min_ratio_key: str
    withhold_unsupported_flagged: bool


def parse_rule(raw: Any, vocab_feature_types: Iterable[str], vocab_annotators: Iterable[str], defaults: Mapping[str, Any]) -> KoRule:
    """The ``ko_evidence`` section of the policies, checked against the vocabulary and ``TOOL_DEFAULTS["bgc_annotate"]``."""
    if not isinstance(raw, Mapping):
        raise KoEvidenceError("the policies have no ko_evidence section")
    support = raw.get("support")
    if not isinstance(support, Mapping):
        raise KoEvidenceError("ko_evidence.support is a table (annotator, assigned_feature_type, candidate_feature_type, ...)")
    feature_types, annotators = set(vocab_feature_types), set(vocab_annotators)
    rule = KoRule(
        feature_type=str(raw.get("feature_type") or ""),
        support_annotator=str(support.get("annotator") or ""),
        assigned_feature_type=str(support.get("assigned_feature_type") or ""),
        candidate_feature_type=str(support.get("candidate_feature_type") or ""),
        ratio_qualifier=str(support.get("score_ratio_qualifier") or ""),
        min_ratio_key=str(support.get("min_score_ratio") or ""),
        withhold_unsupported_flagged=raw.get("withhold_unsupported_flagged") is True,
    )
    for name in (rule.feature_type, rule.assigned_feature_type, rule.candidate_feature_type):
        if name not in feature_types:
            raise KoEvidenceError(f"ko_evidence: {name!r} is no feature type of the vocabulary")
    if rule.support_annotator not in annotators:
        raise KoEvidenceError(f"ko_evidence: {rule.support_annotator!r} is no annotator of the vocabulary")
    if not rule.ratio_qualifier:
        raise KoEvidenceError("ko_evidence.support names the qualifier that holds the score ratio")
    if rule.min_ratio_key not in defaults:
        raise KoEvidenceError(f"ko_evidence.support.min_score_ratio {rule.min_ratio_key!r} names no threshold")
    if not isinstance(raw.get("withhold_unsupported_flagged"), bool):
        raise KoEvidenceError("ko_evidence.withhold_unsupported_flagged is true or false")
    return rule


# --------------------------------------------------------------------------- one protein's KO rows


@dataclass(frozen=True)
class KoAssessment:
    """What is known about one ``kegg_ko`` row: its specificity flags and, for a row that is checked, its support.

    ``support`` is ``None`` for the support annotator's own row (KofamScan's assigned KO stands for itself)."""

    evidence_id: str
    ko: str
    annotator: str
    flags: tuple[str, ...]
    support: str | None = None
    reason: str | None = None
    support_evidence_id: str | None = None
    withheld: bool = False

    @property
    def supported(self) -> bool:
        """Whether a KofamScan row backs the KO (S1: an assigned row, or a hit at ``min_ratio`` of the threshold; its own row
        does)."""
        return self.support is None or self.support != SUPPORT_NONE

    def words(self) -> str:
        """The assessment in a sentence (a summary's note and a flag's reason)."""
        flagged = f"specific to one pathway or compound ({', '.join(self.flags)})" if self.flags else "not pathway-specific"
        if self.support is None:
            return f"{self.ko} is a KofamScan assignment, {flagged}"
        return f"KEGG ortholog {self.ko} ({self.annotator}) is {flagged}; {self.reason}"


def _score_words(row: Any) -> str:
    threshold = row.qualifiers.get("threshold")
    score = row.score
    if score is None or threshold is None:
        return ""
    return f"score {score:g}, threshold {threshold:g}"


def _support(ko: str, own: Sequence[Any], rule: KoRule, min_ratio: float) -> tuple[str, str, str | None]:
    """``(support, reason, evidence id of the supporting row)`` of one KO of a protein, from KofamScan's rows of that KO."""
    assigned = [row for row in own if row.feature_type == rule.assigned_feature_type]
    if assigned:
        best = max(assigned, key=lambda r: (r.score or 0.0, r.evidence_id))
        detail = _score_words(best)
        return SUPPORT_ASSIGNED, f"KofamScan assigns {ko}" + (f" ({detail})" if detail else ""), best.evidence_id
    candidates = [row for row in own if row.feature_type == rule.candidate_feature_type]
    ratios = [(row.qualifiers.get(rule.ratio_qualifier), row) for row in candidates]
    near = [(ratio, row) for ratio, row in ratios if isinstance(ratio, (int, float)) and ratio >= min_ratio]
    if near:
        ratio, best = max(near, key=lambda item: (item[0], item[1].evidence_id))
        detail = _score_words(best)
        return (
            SUPPORT_RATIO,
            f"KofamScan has a hit for {ko} at {ratio:.2f} of its threshold"
            + (f" ({detail})" if detail else "")
            + f", under the threshold but at least {min_ratio:g}",
            best.evidence_id,
        )
    if any(ratio is None for ratio, _ in ratios):
        return SUPPORT_NONE, f"KofamScan has a hit for {ko}, but KOfam gives the KO no threshold, so KofamScan cannot judge it", None
    if ratios:
        top = max(ratio for ratio, _ in ratios if isinstance(ratio, (int, float)))
        return SUPPORT_NONE, f"KofamScan's best hit for {ko} is at {top:.2f} of its threshold, under {min_ratio:g}", None
    return SUPPORT_NONE, f"KofamScan has no hit for {ko}", None


def assess(
    rows: Iterable[Any],
    rule: KoRule,
    table: SpecificityTable,
    *,
    min_ratio: float,
    support_ran: bool,
) -> dict[str, KoAssessment]:
    """The assessment of every ``kegg_ko`` row of ONE protein, by evidence id.

    ``rows`` are the protein's evidence rows as reconciliation reads them (any object with ``evidence_id``,
    ``annotator``, ``feature_type``, ``feature_id``, ``qualifiers`` and ``score``); ``support_ran`` says whether the support
    annotator finished in this step run (a row it would have written does not exist otherwise: the reason says so). A row
    of the support annotator is its own support; any other ``kegg_ko`` row is checked against the support annotator's rows of
    the same KO."""
    rows = list(rows)
    support_rows: dict[str, list[Any]] = {}
    for row in rows:
        if row.annotator == rule.support_annotator and row.feature_type in (rule.assigned_feature_type, rule.candidate_feature_type):
            support_rows.setdefault(row.feature_id, []).append(row)
    found: dict[str, KoAssessment] = {}
    for row in rows:
        if row.feature_type != rule.feature_type:
            continue
        flags = table.flags_of(row.feature_id)
        if row.annotator == rule.support_annotator:
            found[row.evidence_id] = KoAssessment(row.evidence_id, row.feature_id, row.annotator, flags)
            continue
        if not support_ran:
            support, reason, backing = SUPPORT_NONE, f"{rule.support_annotator} did not run in this step run, so no KO is supported", None
        else:
            support, reason, backing = _support(row.feature_id, support_rows.get(row.feature_id, []), rule, min_ratio)
        found[row.evidence_id] = KoAssessment(
            row.evidence_id,
            row.feature_id,
            row.annotator,
            flags,
            support,
            reason,
            backing,
            withheld=rule.withhold_unsupported_flagged and bool(flags) and support == SUPPORT_NONE,
        )
    return found


# --------------------------------------------------------------------------- the evidence tables


@dataclass
class StampSummary:
    """What :func:`stamp_qualifiers` wrote."""

    ko_rows: int = 0
    checked_rows: int = 0
    flagged_rows: int = 0
    withheld_rows: int = 0
    by_support: dict[str, int] = field(default_factory=lambda: {value: 0 for value in SUPPORT_VALUES})

    def line(self) -> str:
        return (
            f"KO evidence: {self.ko_rows} kegg_ko row(s), {self.flagged_rows} on a pathway-specific KO; {self.checked_rows} "
            f"eggNOG-mapper row(s) checked against KofamScan ({self.by_support[SUPPORT_ASSIGNED]} assigned, "
            f"{self.by_support[SUPPORT_RATIO]} at or above the score ratio, {self.by_support[SUPPORT_NONE]} unsupported), "
            f"{self.withheld_rows} withheld from the level"
        )


def stamp_qualifiers(
    rows: Iterable[Any], rule: KoRule, table: SpecificityTable, *, min_ratio: float, support_ran: bool
) -> StampSummary:
    """Write the KO qualifiers on the ``kegg_ko`` rows of ``rows`` (``AnnotationEvidence`` objects of any number of proteins and
    locus tags), in place: ``ko_specificity`` on all of them and, on the rows that are checked, ``ko_support``,
    ``ko_support_reason``, ``ko_support_evidence_id`` (when a row backs the KO) and ``ko_withheld``. The evidence id does not
    hash the qualifiers, so no id changes. Reconciliation computes the same facts from the same rows."""
    by_key: dict[str, list[Any]] = {}
    ordered = list(rows)
    for row in ordered:
        by_key.setdefault(str(row.seq_key), []).append(row)
    summary = StampSummary()
    for protein_rows in by_key.values():
        assessments = assess(protein_rows, rule, table, min_ratio=min_ratio, support_ran=support_ran)
        for row in protein_rows:
            assessment = assessments.get(row.evidence_id) if row.feature_type == rule.feature_type else None
            if assessment is None:
                continue
            qualifiers = row.qualifiers
            qualifiers[SPECIFICITY_QUALIFIER] = list(assessment.flags)
            summary.ko_rows += 1
            summary.flagged_rows += 1 if assessment.flags else 0
            if assessment.support is None:
                continue
            qualifiers[SUPPORT_QUALIFIER] = assessment.support
            qualifiers[SUPPORT_REASON_QUALIFIER] = assessment.reason
            if assessment.support_evidence_id:
                qualifiers[SUPPORT_EVIDENCE_QUALIFIER] = assessment.support_evidence_id
            qualifiers[WITHHELD_QUALIFIER] = assessment.withheld
            summary.checked_rows += 1
            summary.by_support[assessment.support] += 1
            summary.withheld_rows += 1 if assessment.withheld else 0
    return summary
