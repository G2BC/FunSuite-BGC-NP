"""Target Pydantic data schemas for the FungiBGC Consolidated Database."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from typing import Annotated, Any, Literal, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from ..annotation_contract import (
    BGC_EVIDENCE_COLUMNS,
    EVIDENCE_ID_PATTERN,
    GENE_EVIDENCE_COLUMNS,
    POLICY_PATTERN,
    RECONCILIATION_VERSION_PATTERN,
    SCOPE_BGC,
    SCOPE_GENE,
    SEQUENCE_KEY_PATTERN,
    check_feature_type,
    check_not_retired,
    evidence_id_for,
)
from ..annotation_contract import vocabulary as annotation_vocabulary
from ..toolchain import TOOLCHAIN_METHOD

# ---------------------------------------------------------------------------
# Provenance (`method`) vocabulary
#
# Every record that can carry a value not produced by an upstream tool exposes an
# optional ``method`` label so consumers can tell real tool output from FunSuite
# heuristics and from fields that were never computed. Allowed forms:
#
#   upstream:<tool>@<version>   value produced by the named upstream tool/version
#   funsuite-heuristic:<name>   value produced by a FunSuite-internal heuristic
#   not_computed                the producer ran but did not compute this value
#
# ``None`` (the default) means the producer did not declare provenance, which is
# how outputs written before this field existed load unchanged.
# ---------------------------------------------------------------------------

METHOD_NOT_COMPUTED = "not_computed"
METHOD_LABEL_PATTERN = re.compile(r"^(?:upstream:[^\s@]+@\S+|funsuite-heuristic:\S+|not_computed)$")


def upstream_method(tool: str, version: str) -> str:
    """Build an ``upstream:<tool>@<version>`` provenance label."""
    return validate_method_label(f"upstream:{tool}@{version}")


def heuristic_method(name: str) -> str:
    """Build a ``funsuite-heuristic:<name>`` provenance label."""
    return validate_method_label(f"funsuite-heuristic:{name}")


def validate_method_label(value: str) -> str:
    """Return ``value`` if it follows the ``method`` vocabulary, else raise ``ValueError``."""
    if not METHOD_LABEL_PATTERN.match(value):
        raise ValueError(
            f"invalid method label {value!r}: expected 'upstream:<tool>@<version>', "
            "'funsuite-heuristic:<name>' or 'not_computed'"
        )
    return value


MethodLabel = Annotated[str, AfterValidator(validate_method_label)]

#: The tools that annotate a BGC after the detectors placed it and are never counted as detecting it (T447, audit C10):
#: CoreFinder (gene roles, run on the consolidated BGCs), BiG-SCAPE (families) and the MIBiG search (hits). Their
#: evidence stays in ``tool_predictions`` / ``metadata`` as an annotation; they add nothing to ``metadata.tool_count``,
#: ``metadata.tools`` or the consensus tier, in the JSON and in every export. Compared by :func:`tool_key`.
ANNOTATOR_TOOL_KEYS: frozenset[str] = frozenset({"corefinder", "bigscape", "mibig", "mibigblast"})


def tool_key(tool_name: str) -> str:
    """``tool_name`` lower-cased with everything but letters and digits dropped (``BiG-SCAPE`` is ``bigscape``)."""
    return re.sub(r"[^a-z0-9]", "", str(tool_name).lower())


def is_annotator_tool(tool_name: str) -> bool:
    """True for a tool of :data:`ANNOTATOR_TOOL_KEYS`: it annotates a BGC, it does not detect one."""
    return tool_key(tool_name) in ANNOTATOR_TOOL_KEYS


def detector_tool_names(tool_names: Iterable[str]) -> list[str]:
    """The distinct names of the tools that predicted the BGC, sorted: ``tool_names`` without the annotators.

    The one place the count and list of ``metadata.tool_count`` / ``metadata.tools``, the consensus tier, the TSV,
    the GFF3 and the GenBank ``tool_count`` / ``tools`` come from.
    """
    return sorted({name for name in tool_names if not is_annotator_tool(name)})


def annotator_tool_names(tool_names: Iterable[str]) -> list[str]:
    """The distinct names of the annotators among ``tool_names``, sorted (shown apart from the detecting tools)."""
    return sorted({name for name in tool_names if is_annotator_tool(name)})


class ToolEvidence(BaseModel):
    """Lossless provenance tracking of an individual tool's prediction."""

    model_config = ConfigDict(extra="ignore")

    tool_name: str
    original_id: str
    raw_class: str
    start: int
    end: int
    score: float | None = None
    method: MethodLabel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# BGC Annotate: the evidence row and the per-gene summary (T263)
#
# docs/bgc_annotate.md §2-§5 and docs/data_dictionary.md §8. The vocabulary (feature types and the annotator that
# owns each, evidence classes, roles, integrity values, flags, levels) is ``annotation_vocab.yaml``, read through
# :mod:`funsuite_bgc_np.annotation_contract`; the ``Literal`` types below are the same lists, kept equal to the
# file by ``tests/test_annotation_contract.py``. Unlike the older models, these refuse an unknown key
# (``extra="forbid"``): the contract is new, so a key it does not declare is a writer's mistake, never an older
# report. The per-gene and per-BGC summaries are written by BGC Annotate in its own report and reach the dataset
# through the server's merge (``merge_step_reports``): BGC Annotate never rewrites the consolidated report, which
# Chemical Structure reads while it runs (``docs/pipeline_five_steps.md`` §5).
# ---------------------------------------------------------------------------

#: The evidence levels (spec §5, decision 38). Only reconciliation sets a gene's level; an annotator writes a hint.
EvidenceLevel = Literal["E1", "E2", "E3", "E4", "E5"]
#: The evidence classes (spec §4.2), each mapped to an ECO term in ``annotation_vocab.yaml``.
EvidenceClass = Literal[
    "sequence_model_match",
    "sequence_similarity",
    "orthology_transfer",
    "structural_similarity",
    "ml_prediction",
    "rule_based_inference",
    "imported_tool_output",
    "genomic_context",
]
#: The approved roles (spec §4.3, decision 38). Only reconciliation assigns one.
AnnotationRole = Literal[
    "scaffold_biosynthesis",
    "tailoring",
    "precursor_biosynthesis",
    "activation_processing",
    "transport",
    "regulation",
    "resistance_immunity",
    "other_enzymatic",
    # T826 (the user's decisions of 2026-11-20): roles for genes whose function is known and is not biosynthetic. Roles are only added: a report written before has none of them.
    "signaling",
    "nonself_recognition",
    "meiotic_drive",
    "virulence",
    "stress_resistance",
    "dna_chromatin",
    "other_cellular",
    "starship_machinery",
    "te_derived",
    "housekeeping_likely",
    "unknown_conserved",
    "unknown",
]
#: The verdict of the integrity check (spec §4.4, T277). Since T820 ``not_assessed`` is a gene whose protein class is known and
#: whose domains no rule covers, and ``not_applicable`` a gene with no protein class and no domain a rule covers (no check
#: applies); a report written before T820 (vocabulary below 1.27.0) says ``not_applicable`` for a class that is no enzyme
#: family and ``not_assessed`` for every other gene without a verdict.
IntegrityStatus = Literal["competent", "degraded", "truncated_model", "not_assessed", "not_applicable"]
#: Which integrity check the verdict is of (T820, spec §4.4): ``catalytic`` (an enzyme: its catalytic residues and the
#: ligands of its active site) or ``domain`` (a protein that is no enzyme: the residues a binding domain needs, or the
#: completeness of a Starship component's domain).
IntegrityKind = Literal["catalytic", "domain"]
#: Where a verdict of the integrity check comes from (T824, spec §4.4), in the order that decides when several give the gene's label: one of FunSuite's
#: residue rules, antiSMASH's active-site finder, the state Gene Prediction recorded for a Starship component, or InterProScan's PIRSR (positive only:
#: InterProScan reports a PIRSR group only when all its residues pass, so this source gives competent and never a loss).
IntegrityVerdictSource = Literal["residue_rule", "antismash_asf", "starship_component", "pirsr"]
#: The flags reconciliation sets (spec §4.5).
AnnotationFlagName = Literal[
    "no_usable_translation",
    "housekeeping_candidate",
    "dirigent_like_candidate",
    "core_ml_only",
    "core_disagreement",
    "core_or_tailoring_ambiguous",
    "membership_support_weak",
    "tm_unchecked",
    "tf_without_dbd_check_gene_model",
    "possible_split_tf",
    "dbd_motif_noncanonical",
    "possible_fused_gene_model",
    "tm_topology_not_assessed",
    "transport_role_withheld",
    "e1_without_integrity_check",
    "e1_truncated_integrity",
    "e1_degraded_as_reference",
    "structure_te_like",
]
#: The classical-secretion class of a gene (T481, decision 58; spec §14.10; ``funsuite-heuristic:classical-secretion``): where the
#: *R. edulis* comparison's definition A (a SignalP Sec/SPI signal peptide, no transmembrane helix after it, no GPI anchor, no
#: ER-retention signal) is read from the rows. ``classical``: all of it holds and was assessed. ``sp_retained``: a signal
#: peptide, and a reason it is not classical (``secretion_reasons``). ``topology_not_assessed``: a signal peptide, no reason
#: against, and "no helix after it" not assessed (DeepTMHMM2 gave the protein no full-length topology, or no TM source ran).
#: ``gpi_not_assessed``: the same, with the GPI proxy unusable (never measured, measured under another DeepLoc model or release,
#: or its PPV under ``gpi_proxy_min_ppv``) or DeepLoc not run. ``targetp_only`` (T681, decision 79): SignalP found no signal peptide and TargetP 2.0
#: (the user's licensed copy, when they chose it) calls one; a second opinion, never ``classical`` (the transmembrane, ER-retention and GPI checks
#: are not made of a signal peptide SignalP did not find), with the reason ``targetp_disagrees_with_signalp``.
#: ``deeploc_extracellular_only``: no SignalP signal peptide, DeepLoc
#: called Extracellular (definition B, reported and never merged). ``not_secreted``: neither. ``None``: SignalP did not run.
SecretionClass = Literal[
    "classical",
    "sp_retained",
    "topology_not_assessed",
    "gpi_not_assessed",
    "targetp_only",
    "deeploc_extracellular_only",
    "not_secreted",
]
#: Why a gene's secretion class is what it is (``GeneAnnotation.secretion_reasons``): the reasons of ``sp_retained`` are the
#: first three; the others say what was not assessed. ``targetp_disagrees_with_signalp`` (T681) is recorded whenever TargetP 2.0 ran and the two
#: tools differ on whether the protein has a signal peptide: it is the reason of ``targetp_only``, and it is added to the reasons of a gene with a
#: SignalP signal peptide that TargetP does not call SP, whatever that gene's class (``classical`` included).
SecretionReason = Literal[
    "tm_helix_after_signal_peptide",
    "er_retention_signal",
    "gpi_anchor_proxy",
    "no_tm_source_run",
    "deeptmhmm2_no_full_length_topology",
    "deeploc_not_run",
    "gpi_proxy_not_used",
    "targetp_disagrees_with_signalp",
]
#: The reading of the GPI proxy on a gene with a SignalP signal peptide that DeepLoc ran on: ``positive`` (DeepLoc called the
#: membrane type "Lipid anchor") or ``negative``. Recorded whether or not the proxy is used.
GpiProxyReading = Literal["positive", "negative"]
#: The status of one annotator's tool run (spec §3.4).
AnnotationToolRunStatus = Literal["done", "failed", "not_requested"]
#: The status of a BGC Annotate run: ``no_annotator_run`` is a valid report of a run in which no annotator ran.
BgcAnnotateStatus = Literal["annotated", "no_annotator_run"]

#: The values of the four lists above, in their order (``typing.get_args`` of each).
EVIDENCE_LEVELS: tuple[str, ...] = get_args(EvidenceLevel)
ANNOTATION_ROLES: tuple[str, ...] = get_args(AnnotationRole)
#: The roles a gene can have at level E5 besides ``unknown`` (T826): the roles given by rows that inform no level (the virulence axis, a self-resistance candidate), which may reach a gene no other row informs.
ROLES_WITHOUT_A_LEVEL: tuple[str, ...] = ("virulence", "resistance_immunity")
#: The roles T826 added: a BGC summary written before it has no key for them in ``role_counts``, which reads as 0 (no gene of an older report has such a role).
ROLES_ADDED_LATER: tuple[str, ...] = (
    "signaling",
    "nonself_recognition",
    "meiotic_drive",
    "virulence",
    "stress_resistance",
    "dna_chromatin",
    "other_cellular",
)
INTEGRITY_STATUSES: tuple[str, ...] = get_args(IntegrityStatus)
INTEGRITY_KINDS: tuple[str, ...] = get_args(IntegrityKind)
INTEGRITY_SOURCES: tuple[str, ...] = get_args(IntegrityVerdictSource)
#: The integrity values that are a verdict on the family's residues: the denominator of a BGC's integrity fraction.
INTEGRITY_ASSESSED = frozenset({"competent", "degraded", "truncated_model"})

#: The provenance of every summary: reconciliation (T279) is a FunSuite rule, not an upstream tool.
ANNOTATION_RECONCILE_METHOD = heuristic_method("annotation-reconcile")
#: The annotator whose run fills ``GeneAnnotation.integrity`` (spec §4.4) and the one that fills
#: ``localization`` / ``tm_count`` (T275).
INTEGRITY_ANNOTATOR = "catalytic_integrity"
#: The annotator whose rows of antiSMASH's active-site finder are integrity evidence too (T534): a gene may have an ``integrity`` from them alone.
ASF_INTEGRITY_ANNOTATOR = "antismash_harvest"
#: The annotator whose Starship component rows carry the state Gene Prediction recorded (intact, truncated, disrupted), which is the
#: domain integrity of the component's gene (T820): a gene may have an ``integrity`` from them alone.
COMPONENT_INTEGRITY_ANNOTATOR = "context_ingest"
LOCALIZATION_ANNOTATOR = "localization"


def _require_ids(values: list[str], where: str, pattern: re.Pattern[str] | None = None) -> None:
    """``values`` is sorted, without duplicates, and (with ``pattern``) every entry matches it: lists of ids are
    written in one order so that a re-run writes the same bytes (spec §2.6)."""
    if any(not isinstance(value, str) or not value for value in values):
        raise ValueError(f"{where} must hold non-empty strings")
    if pattern is not None:
        bad = [value for value in values if not pattern.match(value)]
        if bad:
            raise ValueError(f"{where}: {bad[0]!r} is not a valid id")
    if values != sorted(set(values)):
        raise ValueError(f"{where} must be sorted and hold each value once")


def _require_annotators(values: list[str], where: str) -> None:
    """Each of ``values`` is an annotator of the vocabulary that writes evidence (not reconciliation)."""
    _require_ids(values, where)
    vocab = annotation_vocabulary()
    unknown = [value for value in values if value not in vocab.annotators]
    if unknown:
        raise ValueError(f"{where}: {unknown[0]!r} is not an annotator of the vocabulary")
    if any(value in vocab.reconciliation_annotators for value in values):
        raise ValueError(f"{where} lists the annotators that searched; reconciliation searches nothing")


def _upstream_version(method: str) -> str | None:
    """The ``<version>`` of an ``upstream:<tool>@<version>`` label, else ``None``."""
    return method.split("@", 1)[1] if method.startswith("upstream:") else None


class AnnotationEvidence(BaseModel):
    """One row of an evidence table of BGC Annotate (spec §3.1, §3.2): one feature an annotator found.

    A gene row (``evidence/<annotator>.tsv``, ``locus_tag`` first) is written once per locus tag that carries the
    protein's sequence key; a BGC row (``evidence/<annotator>.bgc.tsv``) has ``bgc_id`` first and no
    ``locus_tag`` / ``protein_id`` / ``seq_key``. A value that is not recorded is ``null`` (empty in the TSV), never
    an invented default, and a row exists only when something was computed (§3.3): its ``method`` is never
    ``not_computed``. The feature type must be in the vocabulary, have the row's scope and belong to the annotator
    (``annotation_contract.check_feature_type``); ``evidence_id`` is the hash of §3.1 over the row's own fields.
    """

    model_config = ConfigDict(extra="forbid")

    bgc_id: str | None = None  # a BGC row's BGC (§3.2); null on a gene row
    locus_tag: str | None = None  # a gene row's identity; null on a BGC row
    protein_id: str | None = None
    #: The BGCs that list the gene (a BGC row: its own id). ``[]`` on the row of a gene no BGC lists: with Gene Prediction BGC Annotate also annotates the
    #: genes outside every BGC (T614).
    bgc_ids: list[str] = Field(default_factory=list)
    evidence_id: str
    seq_key: str | None = None
    annotator: str
    tool: str
    tool_version: str
    db_name: str | None = None
    db_version: str | None = None
    method: MethodLabel
    feature_type: str
    feature_id: str
    feature_label: str | None = None
    q_start: int | None = Field(default=None, ge=1)
    q_end: int | None = Field(default=None, ge=1)
    score: float | None = None
    score_kind: str | None = None
    evalue: float | None = Field(default=None, ge=0.0)
    identity: float | None = Field(default=None, ge=0.0, le=1.0)
    q_coverage: float | None = Field(default=None, ge=0.0, le=1.0)
    t_coverage: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_class: EvidenceClass
    level_hint: EvidenceLevel
    qualifiers: dict[str, Any] = Field(default_factory=dict)

    @property
    def scope(self) -> str:
        """``bgc`` for a BGC row, ``gene`` for a gene row."""
        return SCOPE_BGC if self.bgc_id is not None else SCOPE_GENE

    @model_validator(mode="after")
    def _check_row(self) -> AnnotationEvidence:
        for name in ("evidence_id", "annotator", "tool", "tool_version", "feature_type", "feature_id"):
            if not getattr(self, name):
                raise ValueError(f"an evidence row needs a non-empty {name}")
        if self.bgc_id is not None:
            if not self.bgc_id:
                raise ValueError("a BGC row needs a non-empty bgc_id")
            if self.locus_tag is not None or self.protein_id is not None or self.seq_key is not None:
                raise ValueError("a BGC row has no locus_tag, protein_id or seq_key (spec §3.2)")
            if self.bgc_ids != [self.bgc_id]:
                raise ValueError("a BGC row's bgc_ids is its own bgc_id")
            if self.q_start is not None and self.qualifiers.get("coord_system") != "genome":
                raise ValueError('a BGC row with a position carries the qualifier "coord_system": "genome" (spec §3.2)')
            subject = self.bgc_id
        else:
            if not self.locus_tag:
                raise ValueError("a gene row needs its locus_tag (spec §3.1)")
            if self.seq_key is None or not SEQUENCE_KEY_PATTERN.match(self.seq_key):
                raise ValueError("a gene row needs its seq_key, the 64-digit sha256 of spec §1.5")
            # the BGCs that list the gene: empty for a gene of a Gene Prediction sequence that no BGC lists (T614)
            _require_ids(self.bgc_ids, "bgc_ids")
            if self.qualifiers.get("coord_system") == "genome":
                raise ValueError("a gene row's positions are on the protein, not the genome")
            subject = self.seq_key
        if (self.q_start is None) != (self.q_end is None):
            raise ValueError("q_start and q_end are given together")
        if self.q_start is not None and self.q_end is not None and self.q_start > self.q_end:
            raise ValueError("q_start must not exceed q_end (1-based inclusive)")
        if (self.db_name is None) != (self.db_version is None):
            raise ValueError("a database search records db_name and db_version together (spec §3.3)")
        if (self.score is None) != (self.score_kind is None):
            raise ValueError("a score is recorded with its score_kind")
        if self.method == METHOD_NOT_COMPUTED:
            raise ValueError("a row exists only when something was computed (spec §3.3): method is never not_computed")
        if self.method.startswith("funsuite-heuristic:") != (self.tool == "funsuite"):
            raise ValueError("a FunSuite rule's row has tool 'funsuite' and a funsuite-heuristic method, and only it")
        version = _upstream_version(self.method)
        if version is not None and version != self.tool_version:
            raise ValueError(f"method {self.method} names version {version}, the row's tool_version is {self.tool_version}")
        check_feature_type(
            annotator=self.annotator, feature_type=self.feature_type, evidence_class=self.evidence_class, scope=self.scope
        )
        expected = evidence_id_for(
            annotator=self.annotator,
            subject=subject,
            feature_type=self.feature_type,
            feature_id=self.feature_id,
            q_start=self.q_start,
            q_end=self.q_end,
            tool_version=self.tool_version,
            db_version=self.db_version,
        )
        if self.evidence_id != expected:
            raise ValueError(f"evidence_id {self.evidence_id!r} is not the hash of the row (spec §3.1): {expected!r}")
        return self

    @classmethod
    def create(cls, **fields: Any) -> AnnotationEvidence:
        """A new row with its ``evidence_id`` computed from ``fields`` (spec §3.1). A retired feature type is refused
        here, where rows are written, and only here: a report written before keeps its rows and still validates."""
        check_not_retired(str(fields.get("feature_type") or ""))
        subject = fields.get("bgc_id") if fields.get("bgc_id") is not None else fields.get("seq_key")
        fields["evidence_id"] = evidence_id_for(
            annotator=fields.get("annotator", ""),
            subject=subject or "",
            feature_type=fields.get("feature_type", ""),
            feature_id=fields.get("feature_id", ""),
            q_start=fields.get("q_start"),
            q_end=fields.get("q_end"),
            tool_version=fields.get("tool_version", ""),
            db_version=fields.get("db_version"),
        )
        return cls(**fields)

    def tsv_values(self) -> tuple[str, ...]:
        """The row as the cells of its table, in the order of ``GENE_EVIDENCE_COLUMNS`` (a gene row) or
        ``BGC_EVIDENCE_COLUMNS`` (a BGC row): ``null`` is the empty cell, ``bgc_ids`` is ``;``-joined, a number is
        Python's shortest repr and ``qualifiers`` is compact JSON with sorted keys, so a re-run writes the same bytes
        (spec §2.6)."""
        columns = BGC_EVIDENCE_COLUMNS if self.scope == SCOPE_BGC else GENE_EVIDENCE_COLUMNS
        cells = []
        for column in columns:
            value = getattr(self, column)
            if value is None:
                cells.append("")
            elif column == "bgc_ids":
                cells.append(";".join(value))
            elif column == "qualifiers":
                cells.append(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
            else:
                cells.append(str(value))
        return tuple(cells)

    @classmethod
    def from_tsv_values(cls, cells: Sequence[str], *, bgc: bool = False) -> AnnotationEvidence:
        """The row of one line of an evidence table: the inverse of :meth:`tsv_values` (T352).

        ``cells`` are the tab-split cells of a line of ``evidence/<annotator>.tsv`` (``bgc=False``, the columns of
        ``GENE_EVIDENCE_COLUMNS``) or ``evidence/<annotator>.bgc.tsv`` (``bgc=True``, ``BGC_EVIDENCE_COLUMNS``): the empty
        cell is ``null``, ``bgc_ids`` is split on ``;`` and ``qualifiers`` is read as JSON; every other cell is given to
        the model as text, which reads the numbers the writer wrote with ``str``. The row is validated whole (the hash of
        its ``evidence_id`` included), so a table that was edited, or written by a different contract, is refused here and
        never served. ``ValueError`` (pydantic's ``ValidationError`` is one) says why.
        """
        columns = BGC_EVIDENCE_COLUMNS if bgc else GENE_EVIDENCE_COLUMNS
        if len(cells) != len(columns):
            raise ValueError(f"expected {len(columns)} cells, found {len(cells)}")
        fields: dict[str, Any] = {}
        for column, cell in zip(columns, cells, strict=True):
            if cell == "":
                continue
            if column == "bgc_ids":
                fields[column] = cell.split(";")
            elif column == "qualifiers":
                fields[column] = json.loads(cell)
            else:
                fields[column] = cell
        return cls.model_validate(fields)

    def sort_key(self) -> tuple[Any, ...]:
        """The order of spec §2.6: ``locus_tag``, ``annotator``, ``feature_type``, ``feature_id``, ``q_start``
        (BGC rows: ``bgc_id`` first); a row with no position sorts before the positioned ones of the same feature."""
        return (
            self.bgc_id or "",
            self.locus_tag or "",
            self.annotator,
            self.feature_type,
            self.feature_id,
            -1 if self.q_start is None else self.q_start,
        )


class AnnotationFlag(BaseModel):
    """A flag reconciliation set on a gene (spec §4.5), with the reason (required for ``no_usable_translation``,
    spec §1.5) and the evidence rows it rests on."""

    model_config = ConfigDict(extra="forbid")

    flag: AnnotationFlagName
    reason: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_flag(self) -> AnnotationFlag:
        if self.flag == "no_usable_translation" and not self.reason:
            raise ValueError("the flag no_usable_translation records its reason (spec §1.5)")
        _require_ids(self.evidence_ids, "flag evidence_ids", EVIDENCE_ID_PATTERN)
        return self


class AnnotationConflict(BaseModel):
    """Two sources that disagree, recorded by the policy that met them and never resolved by overriding one
    silently (spec §4.5)."""

    model_config = ConfigDict(extra="forbid")

    policy: str
    evidence_ids: list[str]
    note: str

    @model_validator(mode="after")
    def _check_conflict(self) -> AnnotationConflict:
        if not POLICY_PATTERN.match(self.policy):
            raise ValueError(f"policy {self.policy!r} is not one of P1 to P17 (spec §6.2)")
        if not self.evidence_ids:
            raise ValueError("a conflict names the evidence rows that disagree")
        _require_ids(self.evidence_ids, "conflict evidence_ids", EVIDENCE_ID_PATTERN)
        if not self.note:
            raise ValueError("a conflict carries a note")
        return self


#: An EC number as ``GeneAnnotation.ec`` and ``EcVote.ec`` write it: ``EC:`` and four fields, ``-`` for a level not given and an
#: ``n`` serial for a preliminary EC (``EC:3.2.1.4``, ``EC:2.3.1.-``, ``EC:1.1.1.n1``). A partial EC is ``-`` from some field on.
EC_VOTE_PATTERN = re.compile(r"^EC:(?:0|[1-9]\d*)\.(?:(?:0|[1-9]\d*)|-)\.(?:(?:0|[1-9]\d*)|-)\.(?:n[1-9]\d*|0|[1-9]\d*|-)$")
#: The statuses of an EC vote (policy P17, T474): ``accepted`` (at least ``ec_consensus_min_families`` independent method families
#: support the EC: it is in ``GeneAnnotation.ec``), ``single_family`` (fewer families than that, one at the default of two: a
#: vote, never in ``ec``) and ``rejected``
#: (an EC the consensus would not accept, with the reason: deleted or unknown in ENZYME, inconsistent with the gene's class,
#: a degraded catalytic domain, or resting only on a pathway-specific KEGG ortholog nothing supports).
EC_VOTE_STATUSES = ("accepted", "single_family", "rejected")
#: The method label of the EC consensus (the rule of ``GeneAnnotation.ec_rule_version``).
EC_CONSENSUS_METHOD = "funsuite-heuristic:ec-consensus"


def _ec_depth(ec: str) -> int:
    """How many fields of an ``EC:...`` string are given (``EC:2.3.1.-`` is 3)."""
    return sum(1 for part in ec.removeprefix("EC:").split(".") if part != "-")


class EcVoteSource(BaseModel):
    """One evidence row behind an EC vote (``EcVote.sources``): the method family it votes for, the annotator that wrote it,
    its evidence id, the EC it proposed after ENZYME's normalisation (a Swiss-Prot reference's EC is cut to the depth its
    identity allows, so this can be the vote's EC or one of its descendants) and what is worth saying about it."""

    model_config = ConfigDict(extra="forbid")

    family: str = Field(pattern=r"^[A-Z]{2,8}$")
    annotator: str
    evidence_id: str
    ec: str
    note: str | None = None

    @model_validator(mode="after")
    def _check_source(self) -> EcVoteSource:
        if not EC_VOTE_PATTERN.match(self.ec):
            raise ValueError(f"source ec {self.ec!r} is not an EC number (EC:x.x.x.x)")
        if not EVIDENCE_ID_PATTERN.match(self.evidence_id):
            raise ValueError(f"source evidence id {self.evidence_id!r} is not a valid id")
        _require_annotators([self.annotator], "source annotator")
        return self


class EcVote(BaseModel):
    """What the EC consensus (policy P17, T474) found for one EC of one gene: ``GeneAnnotation.ec_votes``.

    ``ec`` is a complete EC or a partial one of at least ``ec_consensus_min_depth`` fields (``depth``); ``families`` are the
    independent method families that support it (a family supports an EC when it proposes the EC or a descendant of it), each
    once, in the policy's order; ``sources`` the rows behind them. ``status`` ``accepted`` means ``ec`` is in
    ``GeneAnnotation.ec``; ``single_family`` an EC that fewer families than the minimum support (one family at the default of two),
    which stays visible and is never in ``ec``;
    ``rejected`` an EC that cannot count, with its ``reason``. ``enzyme_name`` is ENZYME's accepted name of a complete EC
    (the class name of a partial one) in the pinned release, ``null`` for an EC ENZYME holds no name for.
    """

    model_config = ConfigDict(extra="forbid")

    ec: str
    depth: int = Field(ge=1, le=4)
    families: list[str]
    sources: list[EcVoteSource] = Field(default_factory=list)
    status: Literal["accepted", "single_family", "rejected"]
    reason: str | None = None
    enzyme_name: str | None = None

    @model_validator(mode="after")
    def _check_vote(self) -> EcVote:
        if not EC_VOTE_PATTERN.match(self.ec):
            raise ValueError(f"vote ec {self.ec!r} is not an EC number (EC:x.x.x.x)")
        if self.depth != _ec_depth(self.ec):
            raise ValueError(f"vote {self.ec} has depth {_ec_depth(self.ec)}, not {self.depth}")
        if not self.families or len(set(self.families)) != len(self.families):
            raise ValueError("a vote names the families that support it, each once")
        if not self.sources:
            raise ValueError("a vote names the evidence rows behind it")
        if self.status == "accepted" and len(self.families) < 2:
            raise ValueError("an accepted EC is supported by at least two independent families (P17)")
        if self.status == "rejected" and not self.reason:
            raise ValueError("a rejected EC carries the reason (P17)")
        return self


#: The product names of a gene (T475, decision 58 U3; ``docs/bgc_annotate.md`` §29). ``GeneAnnotation.product_source``: the
#: input file's own annotation kept as it was (``input_annotation``), a name FunSuite predicted (``funsuite:<rule>``) or no name at
#: all (``none``: the product is :data:`NO_NAME_PRODUCT`). The input ``gene`` and ``product`` stay identity labels (decisions 34
#: and 38): the only test applied to an input product decides whether it is kept, never what the protein does.
PRODUCT_SOURCE_INPUT = "input_annotation"
PRODUCT_SOURCE_NONE = "none"
PRODUCT_SOURCE_FUNSUITE_PREFIX = "funsuite:"
PRODUCT_SOURCE_PATTERN = re.compile(rf"^(?:{PRODUCT_SOURCE_INPUT}|{PRODUCT_SOURCE_NONE}|{re.escape(PRODUCT_SOURCE_FUNSUITE_PREFIX)}[A-Za-z0-9][A-Za-z0-9_.\-]*)$")
#: The product of a gene that has no informative input product and no predicted name.
NO_NAME_PRODUCT = "hypothetical protein"
#: INSDC's ``/inference`` types (Feature Table, qualifier ``/inference``): a FunSuite-named CDS cites its evidence with one of
#: them and a basis (``similar to AA sequence:UniProtKB:P12345``, ``protein motif:InterPro:IPR001128``).
INFERENCE_TYPES: tuple[str, ...] = (
    "similar to AA sequence",
    "similar to DNA sequence",
    "similar to RNA sequence, mRNA",
    "similar to RNA sequence, EST",
    "similar to RNA sequence, other RNA",
    "similar to RNA sequence",
    "profile",
    "nucleotide motif",
    "protein motif",
    "ab initio prediction",
    "alignment",
)
INFERENCE_PATTERN = re.compile(
    r"^(?:(?:COORDINATES|DESCRIPTION|EXISTENCE): )?(?:"
    + "|".join(re.escape(kind) for kind in INFERENCE_TYPES)
    + r")(?: \(same species\))?:\S.*$"
)


# ---------------------------------------------------------------------------
# The virulence axis (T686, board decision 79, T677 D1 = A; docs/bgc_annotate.md §32.11, docs/data_dictionary.md §8.B1)
#
# Effector and virulence status is a recorded property of a gene BESIDE its role, never a role: the block below follows the ``secretion_class`` precedent (T481) and sets no
# ``role``, ``protein_class``, ``reaction_class``, ``ec`` or ``level``. Every field is nullable and the whole block is absent from a report written before the card ("not
# recorded", never inferred). T694's resistance block (decision 79's other track) is a separate block beside it.
# ---------------------------------------------------------------------------

#: What the virulence axis says of a gene (policy P19). ``supported``: at least one non-classifier row of the E1-E3 grade (a PHI-base hit that transfers a virulence phenotype, or a curated
#: effector- or virulence-associated family) and the release gate of T688 open. ``candidate``: a classifier call, an E4 non-classifier row, or a ``supported`` that the release gate withheld
#: (``VirulenceAnnotation.association_withheld`` says so). ``tested_negative``: the only PHI-base evidence is a gene tested and found not to matter for virulence. ``none``: assessed, nothing
#: on the axis. ``None``: the axis was not assessed for the gene (no virulence annotator ran).
VirulenceAssociation = Literal["supported", "candidate", "tested_negative", "none"]
#: The kinds of evidence behind an association, in this order (``VirulenceAnnotation.evidence_kinds``). A list, not booleans: the later 3D package adds ``structure`` (T684 is withdrawn).
VirulenceEvidenceKind = Literal["curated_reference", "family", "classifier", "secretion", "cargo_position"]
VIRULENCE_EVIDENCE_KINDS: tuple[str, ...] = get_args(VirulenceEvidenceKind)
#: The host track of the run (``host_context``, T677 D2): copied onto the block, never inferred from the organism.
VirulenceHostTrack = Literal["plant", "animal", "both", "unknown"]
#: The ``method`` of the virulence block and of the BGC cargo summary (policy P19).
VIRULENCE_AXIS_METHOD = heuristic_method("virulence-axis")


class VirulenceAnnotation(BaseModel):
    """The virulence axis of one gene (policy P19, T686): ``GeneAnnotation.virulence``.

    A recorded property beside the role, never a role (decision 79, T677 D1 = A): it changes no ``role``, ``protein_class``, ``reaction_class``, ``ec`` or ``level`` of the gene (a contract
    test asserts it on a real results tree). ``association`` is the verdict (:data:`VirulenceAssociation`; ``null`` = not assessed) and ``association_level`` the E-level of the strongest
    positive row behind it (``null`` for ``tested_negative``, ``none`` and not assessed); ``evidence_kinds`` the kinds of evidence that count; ``independent_supports`` how many independent
    sources the positive rows make once correlated sources are counted as one (``correlated_evidence_ids`` are the rows folded into another); ``host_track`` the run's ``host_context``;
    ``effector_candidate`` is plant-track only (``null`` elsewhere: the concept has no reference material on the animal track); ``predicted_virulence_role`` the display name of the strongest
    curated family; ``reference_*`` the strongest PHI-base hit's phenotype, species, host kingdom and PubMed id; ``conflicts_with_tested_negative`` a tested-negative PHI-base row exists.
    ``association_withheld`` is the reason a ``supported`` was not set (the release gate of T688: its measurements do not exist yet). ``level_raised_by_secretion`` is the secretion class that
    raised the association's level (T681's gate: an effector-specific family on a classically secreted gene is E2, not E3; the class gates strength and never existence). ``cargo_*`` is the gene's own Starship cargo row (T685):
    a position, never a virulence claim. ``evidence_ids`` are the rows behind the block (a cargo row is not among the gene's own ``evidence_ids``: it decides nothing).
    """

    model_config = ConfigDict(extra="forbid")

    association: VirulenceAssociation | None = None
    association_level: EvidenceLevel | None = None
    evidence_kinds: list[VirulenceEvidenceKind] = Field(default_factory=list)
    host_track: VirulenceHostTrack | None = None
    effector_candidate: bool | None = None
    predicted_virulence_role: str | None = None
    reference_phenotype: str | None = None
    reference_species: str | None = None
    reference_host_kingdom: str | None = None
    reference_pubmed: str | None = None
    conflicts_with_tested_negative: bool | None = None
    independent_supports: int | None = Field(default=None, ge=0)
    correlated_evidence_ids: list[str] = Field(default_factory=list)
    association_withheld: str | None = None
    level_raised_by_secretion: SecretionClass | None = None
    cargo_element_id: str | None = None
    cargo_element_family: str | None = None
    cargo_assembly_accession: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    summary: str
    rule_version: str
    method: MethodLabel

    @model_validator(mode="after")
    def _check_virulence(self) -> VirulenceAnnotation:
        _require_ids(self.evidence_ids, "virulence evidence_ids", EVIDENCE_ID_PATTERN)
        _require_ids(self.correlated_evidence_ids, "correlated_evidence_ids", EVIDENCE_ID_PATTERN)
        if not set(self.correlated_evidence_ids) <= set(self.evidence_ids):
            raise ValueError("correlated_evidence_ids are rows of the block's evidence_ids")
        order = [VIRULENCE_EVIDENCE_KINDS.index(kind) for kind in self.evidence_kinds]
        if order != sorted(set(order)):
            raise ValueError(f"evidence_kinds are listed once each in the order {VIRULENCE_EVIDENCE_KINDS}")
        positive = self.association in ("supported", "candidate")
        if (self.association_level is not None) != positive:
            raise ValueError("association_level is the level of the strongest positive row: set exactly for supported and candidate")
        if self.association == "supported" and not {"curated_reference", "family"} & set(self.evidence_kinds):
            raise ValueError("supported needs a row that is not a classifier: a curated reference or a family (P19)")
        if self.level_raised_by_secretion is not None and not positive:
            raise ValueError("level_raised_by_secretion records the class that raised the level of a supported or candidate association")
        if self.association_withheld is not None and self.association != "candidate":
            raise ValueError("association_withheld says why a supported was not set: it comes with candidate (P19)")
        if self.association is None and (self.independent_supports or self.effector_candidate is not None or self.predicted_virulence_role or self.reference_phenotype):
            raise ValueError("a gene whose axis was not assessed carries no support, effector candidate or reference (P19)")
        if self.effector_candidate is not None and self.host_track not in ("plant", "both"):
            raise ValueError("effector_candidate is plant-track only: null on the animal track and under an undeclared host")
        if (self.cargo_element_id is None) != ("cargo_position" not in self.evidence_kinds):
            raise ValueError("cargo_element_id is set exactly when cargo_position is among the evidence kinds")
        if not self.summary:
            raise ValueError("the virulence block carries its template text (spec §6.1)")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("the virulence block is reconciliation's, a FunSuite rule: its method is funsuite-heuristic")
        return self


# ---------------------------------------------------------------------------
# The resistance track (T694, board decisions 79 and 80, T689 D1 = A; docs/bgc_annotate.md §6.2 P6 and §33.10, docs/data_dictionary.md §8.B4 and §8.E23)
#
# The rows of the resistance track (R1 ``bacterial_amr_model_hit``, R2 ``self_resistance_candidate``, the co-location ``bgc_colocation``) flag a CLUSTER and sit BESIDE the role: nothing below sets a
# ``role``, ``protein_class``, ``reaction_class``, ``ec`` or ``level`` (policy P6: ``resistance_immunity`` needs a confirmed E1 reference whose own role is resistance). Every field is nullable and the
# blocks are absent from a report written before the card ("not recorded", never inferred). The virulence axis (:class:`VirulenceAnnotation`) is a separate block beside them.
# ---------------------------------------------------------------------------

#: Whether the two-allele test (R2) could be made for the BGC: ``assessed`` (the annotator finished; an empty ``candidates`` is then "assessed, none") or ``not_assessable`` (the test is UNDEFINED for the
#: input, T689 D5: a Gene Prediction single-sequence input holds no second allele; undefined is not negative).
ResistanceStatus = Literal["assessed", "not_assessable"]
#: What the curated target panel (T693) said of a candidate's protein: ``matched`` (it belongs to a family the panel lists), ``no_match`` (InterProScan's rows were read and it is in none) or
#: ``not_read`` (``interproscan_ingest`` did not finish in the run: NOT a finding of no match).
TargetPanelStatus = Literal["matched", "no_match", "not_read"]
#: The kind of evidence a documented case of the panel has, strongest first (T693).
TargetEvidenceType = Literal["experimental_self_resistance", "inferred_from_cluster_content", "target_only"]
#: The ``method`` of the resistance blocks (policy P6).
RESISTANCE_CANDIDATES_METHOD = heuristic_method("resistance-candidates")


class PanelReference(BaseModel):
    """One reference of a documented configuration (T693's ``Reference.short()``): ``doi`` and ``pmid`` (both required by the panel), the first author and the year."""

    model_config = ConfigDict(extra="forbid")

    doi: str
    pmid: str
    first_author: str
    year: int


class PanelCase(BaseModel):
    """One documented configuration of a target family (T693's ``Case.record()``): the compound, the species whose cluster carries the copy, the kind of evidence and the references. A CYP51 case names
    its ``housekeeping_accession`` (T278's table) and the species and gene are read from there."""

    model_config = ConfigDict(extra="forbid")

    compound: str
    species: str
    gene: str | None = None
    evidence_type: TargetEvidenceType
    evidence_words: str
    references: list[PanelReference] = Field(default_factory=list)
    housekeeping_accession: str | None = None


class PanelBasis(BaseModel):
    """Why a protein is in a family of the panel (T693's ``match_basis``): the accession that matched, its kind (``interpro_family`` or ``pfam``) and the InterProScan signatures that carried it."""

    model_config = ConfigDict(extra="forbid")

    accession: str
    kind: str
    signatures: list[str] = Field(default_factory=list)


class PanelCaveat(BaseModel):
    """What a reader of a family must not conclude (T693), with the references that say so."""

    model_config = ConfigDict(extra="forbid")

    text: str
    references: list[PanelReference] = Field(default_factory=list)


class PredictedTargetFamily(BaseModel):
    """One family of the curated target panel a candidate's protein belongs to, lifted VERBATIM from the row's ``target_matches`` (T693; T694 adds nothing and rewords nothing).

    ``documented_words`` is the one sentence a view may quote ("A configuration documented elsewhere: a copy of <family> in the cluster of <compound> (<species>; <evidence>) ..."): a configuration
    documented elsewhere, never this cluster's mode of action (R3 is not computable). ``evidence_type`` is the strongest among the cases and ``evidence_types`` all of them, strongest first: it sits
    beside every family because half of the panel's cases are only inferred, not tested."""

    model_config = ConfigDict(extra="forbid")

    family: str
    family_id: str
    enzyme: str
    ec: list[str] = Field(default_factory=list)
    documented_compounds: list[str] = Field(default_factory=list)
    documented_species: list[str] = Field(default_factory=list)
    evidence_type: TargetEvidenceType
    evidence_types: list[TargetEvidenceType] = Field(min_length=1)
    documented_cases: list[PanelCase] = Field(min_length=1)
    references: list[PanelReference] = Field(min_length=1)
    match_basis: list[PanelBasis] = Field(min_length=1)
    documented_words: str
    target_note: str | None = None
    caveats: list[PanelCaveat] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_family(self) -> PredictedTargetFamily:
        if self.evidence_type != self.evidence_types[0] or len(set(self.evidence_types)) != len(self.evidence_types):
            raise ValueError("evidence_type is the strongest of evidence_types, which lists each kind once, strongest first")
        if not self.documented_words.startswith("A configuration documented elsewhere"):
            raise ValueError("documented_words is a configuration documented elsewhere, never a mode of action of this cluster")
        return self


class PredictedTarget(BaseModel):
    """The documented target family or families of a candidate gene (T693's panel, lifted by T694): ``ResistanceCandidate.predicted_target``.

    **A configuration documented elsewhere and nothing more.** ``families`` are the panel's families the candidate's protein belongs to, in the panel's order (the first is the gene's
    ``target_family``); ``claim`` is the panel's constant sentence (R3, the target of THIS cluster's product, is not computable; it sets no role and does not raise the candidate's level). ``null`` on a
    candidate whose panel status is ``no_match`` or ``not_read`` (two different statements, kept apart by ``target_panel_status``), never a family inferred from the BUSCO marker."""

    model_config = ConfigDict(extra="forbid")

    families: list[PredictedTargetFamily] = Field(min_length=1)
    claim: str
    panel_version: str
    panel_sha256: str
    panel_rule_version: str


class ResistanceCandidate(BaseModel):
    """One candidate gene of a BGC (R2, the two-allele duplicated-core-gene test of ``self_resistance``, T692), copied from its ``self_resistance_candidate`` row: ``BgcResistanceCandidates.candidates``.

    A conserved single-copy BUSCO marker of the sample's lineage (``busco_model``) with ``copies_total`` counted copies in the assembly, ``copies_outside_bgc`` of them outside every BGC (at least one:
    the second allele), and the distance in bp from the gene to the nearer boundary of the BGC's consensus span (``nearest_boundary_distance``; 0 when it touches or overruns it: ARTS found undefined
    boundaries a principal source of spurious hits). ``level`` is the row's (E3 at most). **The candidate flags the cluster; it sets no role, level or class of the gene** (policy P6). The panel's reading
    is ``target_panel_status`` and, when ``matched``, ``predicted_target``."""

    model_config = ConfigDict(extra="forbid")

    locus_tag: str
    evidence_id: str
    busco_model: str
    busco_dataset: str | None = None
    level: EvidenceLevel
    copies_total: int = Field(ge=2)
    copies_in_bgc: int = Field(ge=1)
    copies_outside_bgc: int = Field(ge=1)
    outside_copy_locus_tags: list[str] = Field(default_factory=list)
    nearest_boundary_distance: int | None = Field(default=None, ge=0)
    boundary_side: Literal["start", "end"] | None = None
    genes_from_boundary: int | None = Field(default=None, ge=0)
    in_core_extent: bool | None = None
    target_panel_status: TargetPanelStatus | None = None
    predicted_target: PredictedTarget | None = None

    @model_validator(mode="after")
    def _check_candidate(self) -> ResistanceCandidate:
        if not EVIDENCE_ID_PATTERN.match(self.evidence_id):
            raise ValueError("evidence_id is the id of the self_resistance_candidate row")
        if not self.locus_tag or not self.busco_model:
            raise ValueError("a candidate names its gene and its BUSCO model")
        if self.copies_outside_bgc > self.copies_total:
            raise ValueError("copies_outside_bgc is part of copies_total")
        if (self.target_panel_status == "matched") != (self.predicted_target is not None):
            raise ValueError("predicted_target is set exactly when the panel matched (no_match and not_read have none, and are told apart by target_panel_status)")
        return self


class BgcResistanceCandidates(BaseModel):
    """The resistance-candidate block of one BGC (policy P6, T694): ``BgcAnnotationSummary.resistance_candidates``.

    **A statement about the CLUSTER that sets no role.** ``status`` says whether the two-allele test could be made: ``assessed`` (``candidates`` may be empty: assessed, none) or ``not_assessable``
    (the test is undefined for the input, ``not_assessable_reason`` is the code, ``reason`` the recorded sentence: undefined is not negative, T689 D5). ``colocated_gene_count`` counts the conserved
    single-copy genes of the cluster with no second allele (recorded, never a candidate). ``null`` (the block absent) is "not recorded": a report written before the card, or a run in which
    ``self_resistance`` did not run or failed. The block copies the rows; it changes no class, tier, detector, role or level."""

    model_config = ConfigDict(extra="forbid")

    status: ResistanceStatus
    not_assessable_reason: str | None = None
    reason: str | None = None
    candidate_count: int = Field(ge=0)
    colocated_gene_count: int = Field(default=0, ge=0)
    candidates: list[ResistanceCandidate] = Field(default_factory=list)
    summary: str
    rule_version: str
    method: MethodLabel

    @model_validator(mode="after")
    def _check_block(self) -> BgcResistanceCandidates:
        if self.candidate_count != len(self.candidates):
            raise ValueError("candidate_count is the number of candidates")
        tags = [candidate.locus_tag for candidate in self.candidates]
        if len(tags) != len(set(tags)):
            raise ValueError("a gene is a candidate of the BGC once")
        if self.status == "not_assessable":
            if self.candidates or self.colocated_gene_count or not self.not_assessable_reason or not self.reason:
                raise ValueError("a BGC whose test is not assessable has no candidate and no co-location (undefined is not negative) and says why (code and reason)")
        elif self.not_assessable_reason is not None or self.reason is not None:
            raise ValueError("not_assessable_reason and reason belong to a test that is not assessable")
        if not self.summary:
            raise ValueError("the resistance-candidate block carries its template text (spec §6.1)")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("the resistance-candidate block is reconciliation's, a FunSuite rule: its method is funsuite-heuristic")
        return self


class SelfResistanceAnnotation(BaseModel):
    """The resistance-track record of one gene (policy P6, T694): ``GeneAnnotation.self_resistance``. A recorded property BESIDE the role; it changes no ``role``, ``protein_class``,
    ``reaction_class``, ``ec`` or ``level`` of the gene (a contract test asserts it).

    ``candidate``: ``true`` for a ``self_resistance_candidate`` row (a conserved single-copy BUSCO gene of the BGC with a second allele outside every BGC), ``false`` for a ``bgc_colocation`` row (conserved
    and single-copy, with fewer copies outside every BGC than the rule asks for (none under the default): recorded and never a candidate), ``null`` for a gene with no R2 row. ``busco_model`` is the marker; ``copies_total`` / ``copies_outside_bgc`` the counted copies;
    ``nearest_boundary_distance`` the bp from the gene to the nearer boundary of the nearest BGC that lists it and ``in_core_extent`` whether the gene lies inside that BGC's core extent (T718 item 3, board decision 82: lifted from the row's contexts, never recomputed; ``null``: the report records no core, which is not "outside"; a gene outside the core is the same candidate at the same level, not a weaker one). ``target_family`` is the first family the curated panel (T693) assigned to a candidate's
    protein (a configuration documented elsewhere, never this cluster's mode of action); ``target_panel_status`` says ``matched`` / ``no_match`` / ``not_read``. ``not_assessable_reason`` is set, with
    ``candidate`` ``null``, when the test is UNDEFINED for the input (a Gene Prediction single sequence: the second allele is not in it, T689 D5; undefined is not negative).
    ``bacterial_amr_profile`` is the name of the bacterial Resfams profile antiSMASH matched (R1: a resemblance that informs no level and sets no role). ``evidence_ids`` are the rows behind the block (none is
    among the gene's own ``evidence_ids``: these rows decide nothing)."""

    model_config = ConfigDict(extra="forbid")

    candidate: bool | None = None
    busco_model: str | None = None
    copies_total: int | None = Field(default=None, ge=1)
    copies_outside_bgc: int | None = Field(default=None, ge=0)
    nearest_boundary_distance: int | None = Field(default=None, ge=0)
    in_core_extent: bool | None = None
    target_family: str | None = None
    target_panel_status: TargetPanelStatus | None = None
    not_assessable_reason: str | None = None
    bacterial_amr_profile: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    summary: str
    rule_version: str
    method: MethodLabel

    @model_validator(mode="after")
    def _check_self_resistance(self) -> SelfResistanceAnnotation:
        _require_ids(self.evidence_ids, "self_resistance evidence_ids", EVIDENCE_ID_PATTERN)
        if self.candidate is not None:
            if not self.busco_model or self.copies_total is None or self.copies_outside_bgc is None:
                raise ValueError("a gene with an R2 row names its BUSCO model and its copy counts")
            if self.copies_outside_bgc > self.copies_total:
                raise ValueError("copies_outside_bgc is part of copies_total")
            if self.candidate and self.copies_outside_bgc < 1:
                raise ValueError("a candidate has a second allele outside every BGC (the two-allele test)")
        elif self.busco_model or self.copies_total is not None or self.copies_outside_bgc is not None or self.nearest_boundary_distance is not None or self.in_core_extent is not None:
            raise ValueError("a gene with no R2 row carries no BUSCO model, copy count, boundary distance or core position")
        if self.target_family is not None and self.target_panel_status != "matched":
            raise ValueError("target_family is set exactly when the panel matched")
        if self.target_panel_status is not None and self.candidate is not True:
            raise ValueError("the target panel interprets a candidate and nothing else: a co-location or a gene with no R2 row has no panel status")
        if self.target_panel_status == "matched" and self.target_family is None:
            raise ValueError("a matched panel status names the family")
        if self.not_assessable_reason is not None and self.candidate is not None:
            raise ValueError("a gene whose test is not assessable has no R2 row (undefined is not negative)")
        if self.candidate is None and self.not_assessable_reason is None and self.bacterial_amr_profile is None:
            raise ValueError("a block that says nothing is not written: an R2 row, a reason the test is not assessable, or a bacterial AMR profile")
        if not self.summary:
            raise ValueError("the self_resistance block carries its template text (spec §6.1)")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("the self_resistance block is reconciliation's, a FunSuite rule: its method is funsuite-heuristic")
        return self


# ---------------------------------------------------------------------------
# Where a secreted protein would go once it is INSIDE A PLANT CELL (T831, the LOCALIZER annotator `host_localization`;
# docs/bgc_annotate.md §32.16, docs/data_dictionary.md §8.J10). This is NOT the fungal cell's localization, which is
# `GeneAnnotation.localization_top` / `localization_set` / `secretion_class` (T481): fungi have no chloroplast.
# ---------------------------------------------------------------------------

#: The compartments of the HOST PLANT cell LOCALIZER can name. ``mitochondrion`` here is the plant's, not the fungus's.
HostCompartment = Literal["chloroplast", "mitochondrion", "nucleus"]
#: Whether LOCALIZER was asked about the protein: ``assessed`` (it ran on the mature sequence) or ``not_assessed`` (it was not asked,
#: and ``reason`` says why: no signal peptide of SignalP 6 or TargetP 2.0, or an ambiguous residue it would replace at random). A run the host gate
#: stopped writes no row and so no block at all (``host_localization`` ``null``), and the annotator's summary records the gate.
HostLocalizationStatus = Literal["assessed", "not_assessed"]


class HostLocalizationCall(BaseModel):
    """One compartment of the host plant cell LOCALIZER called for a gene, exactly as it printed it (T831).

    ``probability`` and the window are the transit-peptide classifier's; the **nucleus has neither** (upstream finds an NLS with a
    motif search and NLStradamus and prints no probability), so for it ``probability``, ``start`` and ``end`` are ``null`` -- never
    ``0`` -- and ``motifs`` names the NLS motifs. ``start`` and ``end`` are 1-based inclusive **in the full protein**: LOCALIZER
    reports them in the mature sequence it was given and the annotator adds the signal peptide's length back, keeping its own
    positions in ``mature_start`` / ``mature_end``.
    """

    model_config = ConfigDict(extra="forbid")

    compartment: HostCompartment
    probability: float | None = Field(default=None, ge=0.0, le=1.0)
    start: int | None = Field(default=None, ge=1)
    end: int | None = Field(default=None, ge=1)
    mature_start: int | None = Field(default=None, ge=1)
    mature_end: int | None = Field(default=None, ge=1)
    motifs: list[str] = Field(default_factory=list)
    evidence_id: str

    @model_validator(mode="after")
    def _check_host_call(self) -> HostLocalizationCall:
        _require_ids([self.evidence_id], "host_localization evidence_id", EVIDENCE_ID_PATTERN)
        if self.compartment == "nucleus":
            if self.probability is not None or self.start is not None or self.end is not None:
                raise ValueError("LOCALIZER prints no probability and no window for the nucleus: it names NLS motifs")
            if not self.motifs:
                raise ValueError("a nucleus call names its NLS motif(s)")
        else:
            if self.probability is None or self.start is None or self.end is None:
                raise ValueError("a transit-peptide call carries its probability and its window")
            if self.end < self.start or (self.mature_end is not None and self.mature_start is not None and self.mature_end < self.mature_start):
                raise ValueError("a window ends at or after it starts")
            if self.motifs:
                raise ValueError("NLS motifs belong to the nucleus call alone")
        return self


class HostLocalizationGene(BaseModel):
    """One gene of a BGC for which LOCALIZER called a compartment of the host plant cell (T831): ``BgcHostLocalization.genes``."""

    model_config = ConfigDict(extra="forbid")

    locus_tag: str
    compartments: list[HostCompartment] = Field(min_length=1)
    chloroplast_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    mitochondrion_probability: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check_host_gene(self) -> HostLocalizationGene:
        if len(set(self.compartments)) != len(self.compartments):
            raise ValueError("a compartment is called at most once for a gene")
        if self.chloroplast_probability is not None and "chloroplast" not in self.compartments:
            raise ValueError("a chloroplast probability belongs to a gene with a chloroplast call")
        if self.mitochondrion_probability is not None and "mitochondrion" not in self.compartments:
            raise ValueError("a mitochondrion probability belongs to a gene with a mitochondrion call")
        return self


class BgcHostLocalization(BaseModel):
    """What LOCALIZER found among the genes of one BGC (T831): ``BgcAnnotationSummary.host_localization``.

    **A statement about proteins inside the HOST PLANT cell that sets no role, class, tier or level.** ``genes_assessed`` counts the
    genes LOCALIZER was asked about (those with a recorded signal peptide) and ``genes_not_assessed`` the rest, with
    ``not_assessed_reasons`` naming why; ``by_compartment`` counts the genes called per compartment, and ``genes`` lists the genes
    with a call. An empty ``genes`` with ``genes_assessed`` above 0 is a result: the cluster's secreted proteins were asked about and
    none was called. ``null`` (the block absent) is "not recorded": a report written before the card, or a run in which
    ``host_localization`` did not run (the host gate, or a failure), which the annotator's summary states.
    """

    model_config = ConfigDict(extra="forbid")

    genes_assessed: int = Field(ge=0)
    genes_not_assessed: int = Field(default=0, ge=0)
    by_compartment: dict[str, int] = Field(default_factory=dict)
    not_assessed_reasons: dict[str, int] = Field(default_factory=dict)
    genes: list[HostLocalizationGene] = Field(default_factory=list)
    summary: str
    rule_version: str
    method: MethodLabel

    @model_validator(mode="after")
    def _check_bgc_host_block(self) -> BgcHostLocalization:
        tags = [gene.locus_tag for gene in self.genes]
        if len(tags) != len(set(tags)):
            raise ValueError("a gene is listed once")
        if len(self.genes) > self.genes_assessed:
            raise ValueError("a gene with a call was assessed")
        for compartment, count in self.by_compartment.items():
            if compartment not in ("chloroplast", "mitochondrion", "nucleus"):
                raise ValueError(f"{compartment} is no compartment of the host plant cell")
            if count != sum(1 for gene in self.genes if compartment in gene.compartments):
                raise ValueError("by_compartment counts the genes of `genes` that carry the compartment")
        if not self.summary:
            raise ValueError("the host_localization block carries its template text (spec §6.1)")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("the host_localization block is reconciliation's, a FunSuite rule: its method is funsuite-heuristic")
        return self


class HostLocalizationAnnotation(BaseModel):
    """Where a gene's protein would go once it is inside the HOST PLANT cell (T831): ``GeneAnnotation.host_localization``.

    **It is not the fungal cell's localization** (``localization_top``, ``localization_set``, ``secretion_class``): fungi have no
    chloroplast, and a call here says only what LOCALIZER predicts for the protein after it has entered a plant cell. A recorded
    property BESIDE the role: it changes no ``role``, ``protein_class``, ``reaction_class``, ``ec`` or ``level`` of the gene, and no
    policy reads it (a contract test asserts it).

    ``status`` is ``assessed`` (LOCALIZER ran on the mature sequence) or ``not_assessed`` (it was not asked: ``reason`` says why -- no
    signal peptide is recorded for the protein, or its mature sequence carries an ambiguous residue LOCALIZER would replace at
    random). A run the host gate stopped writes no row and so no block at all. ``compartments`` are the compartments called, in
    the order chloroplast, mitochondrion, nucleus; ``[]`` with ``status`` ``assessed`` means LOCALIZER was asked and called none,
    which is a result. ``signal_peptide_end`` is the residue the signal peptide ends at, the site the mature sequence was cut at,
    and ``signal_peptide_source`` the tool that recorded it.
    """

    model_config = ConfigDict(extra="forbid")

    status: HostLocalizationStatus
    reason: str | None = None
    #: Deliberately not a status of its own: a run the host gate stopped has no block at all. See :data:`HostLocalizationStatus`.
    compartments: list[HostCompartment] = Field(default_factory=list)
    calls: list[HostLocalizationCall] = Field(default_factory=list)
    signal_peptide_end: int | None = Field(default=None, ge=1)
    signal_peptide_source: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    summary: str
    rule_version: str
    method: MethodLabel

    @model_validator(mode="after")
    def _check_host_localization(self) -> HostLocalizationAnnotation:
        _require_ids(self.evidence_ids, "host_localization evidence_ids", EVIDENCE_ID_PATTERN)
        if self.compartments != [call.compartment for call in self.calls]:
            raise ValueError("compartments lists the compartments of calls, in the same order")
        if len(set(self.compartments)) != len(self.compartments):
            raise ValueError("a compartment is called at most once for a gene")
        if self.status != "assessed" and self.calls:
            raise ValueError("a gene LOCALIZER was not asked about has no call (undefined is not negative)")
        if self.status != "assessed" and self.reason is None:
            raise ValueError("a status that is not assessed says why, in the producer's words")
        if self.status == "assessed" and self.signal_peptide_end is None:
            raise ValueError("an assessed gene records the site its mature sequence was cut at")
        if not self.summary:
            raise ValueError("the host_localization block carries its template text (spec §6.1)")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("the host_localization block is reconciliation's, a FunSuite rule: its method is funsuite-heuristic")
        return self


# ---------------------------------------------------------------------------
# A characterized gene takes its gene symbol and product from the source that records it (T782; policy P18 rung N0b_characterized_gene,
# docs/bgc_annotate.md §29 item 16, docs/data_dictionary.md §8.B5). A gene that is the same protein as a characterized gene of the same
# species is that gene (or an allele of it): its name and symbol are its identity, not a function inferred from homology.
# ---------------------------------------------------------------------------

#: The sources a characterized gene's symbol and product come from, in the order they are taken (decision of 2026-11-11, D2): Swiss-Prot Fungi first (reviewed, a pinned release), then FunBGCs (the authors' curated protein name).
CharacterizedSource = Literal["swissprot_fungi", "funbgcs"]
CHARACTERIZED_SOURCES: tuple[str, ...] = get_args(CharacterizedSource)
#: ``GeneAnnotation.gene_symbol_source``: the source and the accession of the entry the symbol was taken from (``swissprot_fungi:B0Y565``, ``funbgcs:PROT003686``).
GENE_SYMBOL_SOURCE_PATTERN = re.compile(rf"^(?:{'|'.join(CHARACTERIZED_SOURCES)}):[A-Za-z0-9][A-Za-z0-9_.\-]*$")


class CharacterizedReference(BaseModel):
    """One source that records a gene the genome shares with a characterized gene of the same species (T782).

    ``source`` and ``accession`` name the entry (a UniProt accession of Swiss-Prot Fungi, a ``PROT######`` id of FunBGCs, whose ``entry`` is the ``FBGC#####`` cluster and ``curated_record`` the S1 record that
    pairs the gene); ``release`` is the database release the row was read from. ``identity`` and the two coverages are the hit's and ``taxon_relation`` its relation to the genome (R0 to R2 for a reference
    that counts). ``symbol`` is the gene symbol the source records (Swiss-Prot's ``GN Name=``, FunBGCs' curated label: never an ORF name, never made up); ``product`` is the protein name the source records,
    verbatim; ``name`` is that name with the reference genome's locus tag removed (``reference_locus_tags``) and ``None`` when nothing informative is left. ``evidence_ids`` are the rows it rests on and
    ``inference`` the INSDC ``/inference`` value that cites it. Nothing here is read by a role, class, level, flag or conflict."""

    model_config = ConfigDict(extra="forbid")

    source: CharacterizedSource
    accession: str
    entry: str | None = None
    curated_record: str | None = None
    release: str | None = None
    organism: str | None = None
    identity: float | None = Field(default=None, ge=0, le=1)
    q_coverage: float | None = Field(default=None, ge=0, le=1)
    t_coverage: float | None = Field(default=None, ge=0, le=1)
    taxon_relation: str | None = None
    symbol: str | None = None
    product: str | None = None
    name: str | None = None
    reference_locus_tags: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    inference: str | None = None

    @model_validator(mode="after")
    def _check_reference(self) -> CharacterizedReference:
        if not self.accession.strip():
            raise ValueError("a characterized reference names its accession")
        for where, value in (("symbol", self.symbol), ("product", self.product), ("name", self.name)):
            if value is not None and not value.strip():
                raise ValueError(f"a characterized reference's {where} is a text or null, never blank")
        if self.name is not None and self.product is None:
            raise ValueError("a characterized reference's name is made from its product")
        _require_ids(self.evidence_ids, "evidence_ids", EVIDENCE_ID_PATTERN)
        if self.inference is not None and not INFERENCE_PATTERN.match(self.inference):
            raise ValueError(f"inference: {self.inference!r} is not an INSDC /inference value (type:basis)")
        return self


class GeneAnnotation(BaseModel):
    """The summary of one gene that reconciliation (T279) decided: ``GeneFeature.annotation`` (spec §2.2).

    It holds only what reconciliation decides, each value traceable to the rows in ``evidence_ids``.
    ``tools_run`` lists the annotators that searched the gene's protein, so "searched, no hit" (the annotator is
    listed, no row) differs from "not run" (not listed). ``integrity`` is ``null`` when no integrity check ran on the
    gene (the ``catalytic_integrity`` annotator did not run and no other source gave a verdict), ``localization`` /
    ``tm_count`` when nothing set them.
    """

    model_config = ConfigDict(extra="forbid")

    locus_tag: str
    protein_id: str | None = None
    #: The BGCs that list the gene. ``[]`` for a gene of a Gene Prediction sequence that no BGC lists (T614: with Gene Prediction BGC Annotate annotates every protein
    #: Gene Prediction kept, so such a gene has a summary like any other, with no BGC context).
    bgc_ids: list[str]
    role: AnnotationRole
    protein_class: str | None = None
    subclass: str | None = None
    #: T810 (class map 1.16.0, the user's decision of 2026-11-18: "both catalytic family (GH, CE, PL or AA) AND CBM are important to be presented"): every CAZy family the gene
    #: carries, from dbCAN's ``cazy_family`` rows and the families of the CAZy consensus (P8, T395), each once: the catalytic families first (``AA``, ``CE``, ``GH``, ``GT``, ``PL``;
    #: by the letters and the number), then the carbohydrate-binding modules (``CBM``). Whatever the gene's class (an auxiliary-activity family on an SM oxidoreductase is listed
    #: too; P8 keeps its class). ``[]``: assessed, none. ``null``: not assessed (dbCAN did not run on the run and no family reached the consensus), or the report was written before
    #: T810 ("not recorded", never inferred from ``subclass``). For a gene of a CAZyme class ``subclass`` is its catalytic family, or its module when it has no catalytic family.
    cazy_families: list[str] | None = None
    reaction_class: str | None = None
    #: T468 (policies 1.23.0, board decision 61): why a gene at the level E1 has no ``reaction_class`` (and its references no EC number or
    #: name to give): every E1 reference it rests on has experimental evidence of its function and none shows an activity (the
    #: evidence is of a phenotype, membership of a pathway, a localisation, a knock-out ...). ``null``: the function transfers from
    #: an E1 reference, the gene is not E1, or the report was written before T468 ("not recorded", never inferred).
    function_withheld: str | None = None
    #: The ACCEPTED EC numbers only (policy P17, T474, decision 58 U2): an EC at least two independent method families support.
    #: A report written before T474 holds the union of eggNOG-mapper's ECs instead (``ec_rule_version`` ``null``).
    ec: list[str] = Field(default_factory=list)
    #: The EC consensus behind ``ec`` (T474): every EC node the families proposed, accepted, single-family or rejected.
    ec_votes: list[EcVote] = Field(default_factory=list)
    #: The version of the P17 rule that decided ``ec`` and ``ec_votes``; ``null`` for a gene the consensus did not run on and
    #: for a report written before T474.
    ec_rule_version: str | None = None
    level: EvidenceLevel
    #: T437 (policies 1.27.0, board decision 56, audit C03: "E1: 72 (29 with non-self donors)"): the level this gene would have if every
    #: reference hit from a donor of the same strain or the same species (``ref_hit`` rows flagged ``non_independent``: relations R0, R1, R2
    #: of the pinned NCBI taxonomy) were left out; reconciliation reads the gene's rows a second time without them. Equal to ``level``
    #: when the gene rests on no such hit. ``null``: not assessed (no reference search ran on the gene, the genome records no taxon, a hit's
    #: relation is not assessed, or the report was written before T437: "not recorded", never inferred as equal to ``level``).
    level_independent: EvidenceLevel | None = None
    integrity: IntegrityStatus | None = None
    #: T820 (policies 1.51.0, vocabulary 1.27.0): which integrity check ``integrity`` is the verdict of. ``catalytic``: the residues an
    #: enzyme's catalysis needs (a residue rule of that kind or antiSMASH's active-site finder read the gene, or, with no verdict, its
    #: class is an enzyme family); ``domain``: the residues a non-enzyme domain needs, or a Starship component's state (a rule of that
    #: kind or the component's state gave the verdict, or, with no verdict, its class is no enzyme family). When checks of both kinds
    #: give the gene's label it is ``catalytic``. ``null``: no check applies (``integrity`` ``not_applicable``: no protein class and
    #: no domain a rule covers), no check ran (``integrity`` ``null``) or a report written before T820 (not recorded, never inferred).
    integrity_kind: IntegrityKind | None = None
    #: T824 (policies 1.54.0): where the verdict comes from (:data:`IntegrityVerdictSource`); ``pirsr`` is positive only (InterProScan's PIRSR reports a group
    #: only when all its residues pass, so it gives ``competent`` and never a loss, and only to a gene no other source reads). ``null``: no verdict
    #: (``integrity`` ``not_assessed``, ``not_applicable`` or ``null``) or a report written before T824 (not recorded, never inferred).
    integrity_source: IntegrityVerdictSource | None = None
    #: T438 (policies 1.26.0, board decision 56): whether a residue check of the integrity check read the gene of an E1 call. Set only on a gene at the
    #: level E1: ``True`` when at least one of its domains was assessed (competent, truncated_model or, were it allowed, degraded: a degraded
    #: domain blocks E1), ``False`` when no residue rule covers it or ``catalytic_integrity`` did not run (``integrity`` ``not_assessed`` or ``null``:
    #: the flag ``e1_without_integrity_check`` says it), ``null`` for a gene that is not E1, whose class is no enzyme family, that is no enzyme at all (policies
    #: 1.63.0: no enzyme class, accepted EC number, reaction class or enzymatic role, so no catalytic residue to check; a report written before was flagged
    #: and still reads as it was written) or a report written before T438 (not recorded, never inferred).
    integrity_checked: bool | None = None
    localization: str | None = None
    #: The transmembrane segments of the first TM source that assessed the protein (P7): ``None`` is NOT ASSESSED, never zero helices:
    #: the gene was not searched by ``localization``, no TM source ran (an older report: ``null`` as well), or (T501, policies
    #: 1.22.0, flag ``tm_topology_not_assessed``) DeepTMHMM2 gave the protein no full-length topology and no other TM source did.
    #: An integer is a count, ``0`` included; a report written before T501 loads unchanged.
    tm_count: int | None = Field(default=None, ge=0)
    #: T481 (policies 1.13.0). ``localization_top``: the called label of the highest probability; ``localization_set``: the called
    #: labels sorted alphabetically, ``; ``-joined (the same labels give the same string, which ``localization`` does not: it
    #: follows the probabilities). ``localization_fraction_read``: the share of the protein DeepLoc's Fast model read
    #: (``residues_read / sequence_length``, at most 1,022 residues) and ``localization_partial_sequence`` whether it is under
    #: ``localization_partial_min_fraction``. All ``None`` when DeepLoc made no call for the gene (not run, or an older report).
    localization_top: str | None = None
    localization_set: str | None = None
    localization_fraction_read: float | None = Field(default=None, ge=0, le=1)
    localization_partial_sequence: bool | None = None
    #: T481: the GPI proxy's reading (``None``: the gene has no SignalP signal peptide, or SignalP or DeepLoc did not run on it)
    #: and the gene's classical-secretion class with its reasons; ``None``/``[]`` in a report written before the card.
    gpi_proxy: GpiProxyReading | None = None
    secretion_class: SecretionClass | None = None
    secretion_reasons: list[SecretionReason] = Field(default_factory=list)
    flags: list[AnnotationFlag] = Field(default_factory=list)
    conflicts: list[AnnotationConflict] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    tools_run: list[str] = Field(default_factory=list)
    #: T475 (policies 1.17.0, decision 58 U3, comparison row A15). ``gene_name`` is the INPUT file's gene name, as the consolidation
    #: recorded it (``GeneFeature.gene_name``): FunSuite assigns none. ``product`` is the gene's final name: the input product
    #: verbatim when it is informative (``product_source`` ``input_annotation``), else ``predicted_product`` (``funsuite:<rule>``),
    #: else :data:`NO_NAME_PRODUCT` (``none``). ``product`` and ``product_source`` are ``null`` together in a report written
    #: before T475 ("not recorded", never inferred). The input product is an identity label, never evidence: no role, class,
    #: level, flag or conflict reads it.
    gene_name: str | None = None
    product: str | None = None
    product_source: str | None = None
    #: The name FunSuite predicts for the gene (policy P18, T476), computed for every gene and shown beside the input product;
    #: it never replaces an informative input product. ``null`` for a gene no rung of P18 (T476) names. ``predicted_product_source`` is
    #: ``funsuite:<rung>``; ``predicted_product_rule_version`` the version of the naming rule; ``predicted_product_inferences`` the
    #: INSDC ``/inference`` strings that cite its evidence in the GenBank export.
    predicted_product: str | None = None
    predicted_product_source: str | None = None
    predicted_product_evidence_ids: list[str] = Field(default_factory=list)
    predicted_product_rule_version: str | None = None
    predicted_product_inferences: list[str] = Field(default_factory=list)
    #: T782 (policies 1.47.0, the user's decision of 2026-11-11, D1-D5): a gene that is the SAME PROTEIN as a characterized gene of the SAME SPECIES (a Swiss-Prot Fungi hit at an identity of at least
    #: ``characterized_min_identity`` with both coverages of at least ``characterized_min_coverage`` and a taxon relation of R0 to R2, or a FunBGCs gene that an S1 curated match pairs with it) takes the gene
    #: symbol the source records: ``gene_symbol``, from Swiss-Prot's ``GN Name=`` first, then FunBGCs' curated label (never an ORF name, never made up), with ``gene_symbol_source`` (``swissprot_fungi:<accession>``
    #: or ``funbgcs:<protein id>``), the rows it rests on and the INSDC ``/inference`` values that cite them. It is FunSuite's and it sits BESIDE ``gene_name``, which stays the input's; the exports write it as the
    #: gene's name only where the input gave none. ``characterized_references`` records every source that qualifies with its own symbol and product, whatever rung named the gene (an N0 Starship component keeps
    #: its N0 name and the reference's values are recorded beside it). No role, class, level, flag or conflict reads any of it. ``null`` / ``[]`` in a report written before the card: "not recorded", never inferred.
    gene_symbol: str | None = None
    gene_symbol_source: str | None = None
    gene_symbol_evidence_ids: list[str] = Field(default_factory=list)
    gene_symbol_inferences: list[str] = Field(default_factory=list)
    characterized_references: list[CharacterizedReference] = Field(default_factory=list)
    #: T686 (policies 1.36.0, decision 79, T677 D1 = A): the virulence axis, a recorded property BESIDE the role that changes no role, class, reaction class, EC or level of the gene
    #: (:class:`VirulenceAnnotation`, policy P19). ``null`` in a report written before the card ("not recorded", never inferred) and for a gene no virulence annotator or cargo row
    #: reached; a block whose ``association`` is ``null`` records the gene's Starship cargo position alone.
    virulence: VirulenceAnnotation | None = None
    #: T694 (policies 1.37.0, decision 79, T689 D1 = A): the resistance-track record of the gene (:class:`SelfResistanceAnnotation`, policy P6), a property BESIDE the role that changes no role, class,
    #: reaction class, EC or level. ``null`` in a report written before the card ("not recorded", never inferred) and for a gene the resistance annotators wrote no row for.
    self_resistance: SelfResistanceAnnotation | None = None
    #: T831: where this gene's protein would go once it is INSIDE A PLANT CELL (:class:`HostLocalizationAnnotation`, LOCALIZER), a property
    #: BESIDE the role that changes no role, class, reaction class, EC or level and that no policy reads. It is NOT the fungal cell's
    #: localization (``localization_top``, ``secretion_class``): fungi have no chloroplast. ``null`` in a report written before the card
    #: ("not recorded", never inferred) and in a run whose host context is not ``plant`` or ``both``.
    host_localization: HostLocalizationAnnotation | None = None
    summary: str
    method: MethodLabel

    @property
    def flag_names(self) -> frozenset[str]:
        return frozenset(flag.flag for flag in self.flags)

    @model_validator(mode="after")
    def _check_product(self) -> GeneAnnotation:
        """The product fields agree (T475): the source says where the product comes from and the product is what it says."""
        if (self.product is None) != (self.product_source is None):
            raise ValueError("product and product_source are recorded together or not at all")
        if self.gene_name is not None and not self.gene_name.strip():
            raise ValueError("gene_name is the input's gene name or null, never blank")
        if self.product is not None:
            if not self.product.strip():
                raise ValueError("a product is never blank: a gene with no name is 'hypothetical protein' (source none)")
            assert self.product_source is not None
            if not PRODUCT_SOURCE_PATTERN.match(self.product_source):
                raise ValueError(
                    f"product_source {self.product_source!r} is not 'input_annotation', 'none' or 'funsuite:<rule>'"
                )
            if self.product_source == PRODUCT_SOURCE_NONE and self.product != NO_NAME_PRODUCT:
                raise ValueError(f"a gene with product_source none is named {NO_NAME_PRODUCT!r}")
            if self.product_source.startswith(PRODUCT_SOURCE_FUNSUITE_PREFIX):
                if self.predicted_product is None or self.product != self.predicted_product:
                    raise ValueError("a FunSuite-named gene has the predicted_product as its product")
                if self.product_source != self.predicted_product_source:
                    raise ValueError("a FunSuite-named gene has the predicted_product_source as its product_source")
        if self.predicted_product is None:
            if (
                self.predicted_product_source is not None
                or self.predicted_product_evidence_ids
                or self.predicted_product_rule_version is not None
                or self.predicted_product_inferences
            ):
                raise ValueError("predicted_product_* values come with a predicted_product")
        else:
            if not self.predicted_product.strip():
                raise ValueError("a predicted_product is never blank")
            if self.predicted_product_source is None or not self.predicted_product_source.startswith(PRODUCT_SOURCE_FUNSUITE_PREFIX):
                raise ValueError("a predicted_product comes with its source, 'funsuite:<rule>'")
            if not PRODUCT_SOURCE_PATTERN.match(self.predicted_product_source):
                raise ValueError(f"predicted_product_source {self.predicted_product_source!r} is not 'funsuite:<rule>'")
            if not self.predicted_product_rule_version:
                raise ValueError("a predicted_product comes with the version of the rule that named it")
            _require_ids(self.predicted_product_evidence_ids, "predicted_product_evidence_ids", EVIDENCE_ID_PATTERN)
            bad = [value for value in self.predicted_product_inferences if not INFERENCE_PATTERN.match(value)]
            if bad:
                raise ValueError(f"predicted_product_inferences: {bad[0]!r} is not an INSDC /inference value (type:basis)")
        self._check_gene_symbol()
        return self

    def _check_gene_symbol(self) -> None:
        """The gene symbol of a characterized gene (T782): the symbol, its source and its evidence come together, and the source is one of the gene's characterized references."""
        if self.gene_symbol is None:
            if self.gene_symbol_source is not None or self.gene_symbol_evidence_ids or self.gene_symbol_inferences:
                raise ValueError("gene_symbol_* values come with a gene_symbol")
            return
        if not self.gene_symbol.strip():
            raise ValueError("a gene_symbol is never blank")
        if self.gene_symbol_source is None or not GENE_SYMBOL_SOURCE_PATTERN.match(self.gene_symbol_source):
            raise ValueError("a gene_symbol comes with its source, 'swissprot_fungi:<accession>' or 'funbgcs:<protein id>'")
        source, _, accession = self.gene_symbol_source.partition(":")
        if not any(ref.source == source and ref.accession == accession and ref.symbol == self.gene_symbol for ref in self.characterized_references):
            raise ValueError("a gene_symbol is the symbol of one of the gene's characterized_references")
        _require_ids(self.gene_symbol_evidence_ids, "gene_symbol_evidence_ids", EVIDENCE_ID_PATTERN)
        bad = [value for value in self.gene_symbol_inferences if not INFERENCE_PATTERN.match(value)]
        if bad:
            raise ValueError(f"gene_symbol_inferences: {bad[0]!r} is not an INSDC /inference value (type:basis)")

    @model_validator(mode="after")
    def _check_gene(self) -> GeneAnnotation:
        if not self.locus_tag:
            raise ValueError("a gene summary needs its locus_tag")
        # the BGCs that list the gene (spec §1.1): empty for a gene of a Gene Prediction sequence that no BGC lists (T614)
        _require_ids(self.bgc_ids, "bgc_ids")
        _require_ids(self.evidence_ids, "evidence_ids", EVIDENCE_ID_PATTERN)
        _require_annotators(self.tools_run, "tools_run")
        if any(not value for value in self.ec):
            raise ValueError("ec must hold non-empty EC numbers")
        if self.ec_rule_version is None:
            if self.ec_votes:
                raise ValueError("ec_votes come with the ec_rule_version that decided them (P17)")
        else:
            accepted = sorted(vote.ec for vote in self.ec_votes if vote.status == "accepted")
            if sorted(self.ec) != accepted:
                raise ValueError("ec holds exactly the accepted EC votes (P17)")
            if len({vote.ec for vote in self.ec_votes}) != len(self.ec_votes):
                raise ValueError("an EC is voted on once")
        if not self.summary:
            raise ValueError("a gene summary carries its template text (spec §6.1)")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("a gene summary is reconciliation's, a FunSuite rule: its method is funsuite-heuristic")
        names = [flag.flag for flag in self.flags]
        if len(names) != len(set(names)):
            raise ValueError("a flag is set once")
        # §5 and §6.1: a gene at E5 is unknown, and an unknown gene has nothing informative (E5); a gene with no
        # evidence row is E5.
        # T826: the two roles that rows which inform no level can give (the virulence axis and a self-resistance candidate: policies P19 role_move and P6 candidate_role) may stand at E5.
        if self.role == "unknown" and self.level != "E5":
            raise ValueError("a gene is at E5 exactly when its role is unknown (spec §5, §6.1)")
        if self.level == "E5" and self.role not in ("unknown", *ROLES_WITHOUT_A_LEVEL):
            raise ValueError("a gene is at E5 exactly when its role is unknown (spec §5, §6.1)")
        if not self.evidence_ids and self.level != "E5":
            raise ValueError("a gene with no evidence row is at E5 (spec §5)")
        if self.reaction_class is not None and self.level != "E1":
            raise ValueError("a reaction_class is set only from an E1 reference (P1)")
        if self.function_withheld is not None and (self.level != "E1" or self.reaction_class is not None):
            raise ValueError("function_withheld says why an E1 gene has no reaction class: it is set only on an E1 gene without one (P1)")
        if self.subclass is not None and self.protein_class is None:
            raise ValueError("a subclass is a subclass of the gene's protein_class")
        if self.cazy_families is not None and (len(set(self.cazy_families)) != len(self.cazy_families) or any(not family.strip() for family in self.cazy_families)):
            raise ValueError("cazy_families lists each CAZy family once, none blank")
        if self.level == "E1" and self.integrity == "degraded" and "e1_degraded_as_reference" not in names:
            raise ValueError(
                "E1 needs no degraded catalytic domain (P16: a gene no residue rule read keeps its E1 and carries a flag), unless its characterized "
                "reference lacks the same residue and the gene carries the flag e1_degraded_as_reference"
            )
        if "e1_degraded_as_reference" in names and (self.level != "E1" or self.integrity != "degraded"):
            raise ValueError("the flag e1_degraded_as_reference is of an E1 gene whose integrity is degraded (P16)")
        if self.integrity_checked is not None and self.level != "E1":
            raise ValueError("integrity_checked says whether a residue check read the gene of an E1 call: it is set only on an E1 gene (P16)")
        if (self.integrity_checked is False) != ("e1_without_integrity_check" in names):
            raise ValueError("an E1 gene no residue check read carries the flag e1_without_integrity_check, and only that one (P16)")
        # The Starship captain role is E2 when two independent searches (a Pfam call and starfish's YR profiles) agree (T621, board decision 70, D-O5): a recombinase has no
        # catalytic-site rule of the kind spec §5 means, so its integrity stays as assessed.
        if self.level == "E2" and self.integrity != "competent" and self.role != "starship_machinery":
            raise ValueError("E2 needs integrity competent (spec §5)")
        if INTEGRITY_ANNOTATOR in self.tools_run and self.integrity is None:
            raise ValueError(f"integrity is set when {INTEGRITY_ANNOTATOR} ran on the gene (spec §4.4)")
        if self.integrity is not None and not {INTEGRITY_ANNOTATOR, ASF_INTEGRITY_ANNOTATOR, COMPONENT_INTEGRITY_ANNOTATOR} & set(self.tools_run):
            raise ValueError(
                f"integrity is set only when {INTEGRITY_ANNOTATOR}, {ASF_INTEGRITY_ANNOTATOR} or {COMPONENT_INTEGRITY_ANNOTATOR} ran on the gene (spec §4.4)"
            )
        if self.integrity_source is not None and self.integrity not in INTEGRITY_ASSESSED:
            raise ValueError("integrity_source names where a verdict (competent, degraded, truncated_model) comes from: it is null without one (spec §4.4)")
        if self.integrity_source == "pirsr" and self.integrity != "competent":
            raise ValueError("InterProScan's PIRSR is a positive-only source: it gives competent and never a loss (spec §4.4)")
        if self.integrity_kind is not None and self.integrity in (None, "not_applicable"):
            raise ValueError("integrity_kind names the check a verdict or a not_assessed is of: it is null when no check ran or none applies (spec §4.4)")
        if (self.localization is not None or self.tm_count is not None) and LOCALIZATION_ANNOTATOR not in self.tools_run:
            raise ValueError(f"localization and tm_count come from the {LOCALIZATION_ANNOTATOR} annotator")
        localized = (
            self.localization_top,
            self.localization_set,
            self.localization_fraction_read,
            self.localization_partial_sequence,
            self.gpi_proxy,
            self.secretion_class,
        )
        if (any(value is not None for value in localized) or self.secretion_reasons) and LOCALIZATION_ANNOTATOR not in self.tools_run:
            raise ValueError(f"the localization and secretion values come from the {LOCALIZATION_ANNOTATOR} annotator")
        if (self.localization_fraction_read is None) != (self.localization_partial_sequence is None):
            raise ValueError("localization_partial_sequence is set exactly when localization_fraction_read is")
        if self.secretion_class is None and self.secretion_reasons:
            raise ValueError("secretion_reasons explain a secretion_class")
        # T681: the disagreement with TargetP is the one reason a classical gene may carry; a gene with no SignalP signal peptide has it only as targetp_only
        other_reasons = [reason for reason in self.secretion_reasons if reason != "targetp_disagrees_with_signalp"]
        if self.secretion_class in ("classical", "deeploc_extracellular_only", "not_secreted") and other_reasons:
            raise ValueError(f"a {self.secretion_class} gene has no secretion reason")
        if self.secretion_class in ("deeploc_extracellular_only", "not_secreted") and self.secretion_reasons:
            raise ValueError(f"a {self.secretion_class} gene has no secretion reason")
        if self.secretion_class in ("sp_retained", "topology_not_assessed", "gpi_not_assessed") and not other_reasons:
            raise ValueError(f"a {self.secretion_class} gene says why")
        if self.secretion_class == "targetp_only" and self.secretion_reasons != ["targetp_disagrees_with_signalp"]:
            raise ValueError("a targetp_only gene's one reason is targetp_disagrees_with_signalp")
        if self.role == "housekeeping_likely" and "housekeeping_candidate" not in names:
            raise ValueError("housekeeping_likely is given only to a housekeeping_candidate (P4)")
        if "no_usable_translation" in names:
            if self.level != "E5" or self.tools_run or self.evidence_ids:
                raise ValueError("a gene with no usable translation is E5 / unknown and no annotator ran on it (spec §1.5)")
        return self


#: The types of BGC Mining detector (T443 part a, board decision 56): the five kinds of evidence a tool gives for a gene
#: being in a cluster. ``rule_hmm`` antiSMASH, ``curated_homology`` FunBGCeX, ``learned`` f-BGM, ``promoter`` CASSIS
#: (``cassis.pl`` and antiSMASH's own ``--cassis``), ``anchor`` icsbgc. The table of tools is
#: :data:`funsuite_bgc_np.consolidation.detector_support.DETECTOR_TYPE_BY_TOOL_KEY`.
DetectorType = Literal["rule_hmm", "curated_homology", "learned", "promoter", "anchor"]
DETECTOR_TYPES: tuple[str, ...] = get_args(DetectorType)
#: ``method`` of every per-gene support vector and of ``metadata["gene_support"]``: FunSuite's own reading of the tools' outputs.
GENE_SUPPORT_METHOD = heuristic_method("gene-detector-support")


class GeneDetector(BaseModel):
    """One detector that put a gene inside one of its predictions (``GeneSupport.detectors``, T443 a).

    ``tool_name`` is the name ``ConsolidatedBGC.tool_predictions`` uses (``antiSMASH_8``, ``f-BGM``, ``FunBGCeX``,
    ``CASSIS``, ``icsbgc``) and ``detector_type`` its type; one tool can appear twice, with two types (antiSMASH's region
    is ``rule_hmm``, a CASSIS subregion it kept is ``promoter``). ``detector_type`` is ``null`` for a tool the
    support rule does not classify, which counts nowhere. ``prediction_ids`` are the ``original_id`` of the tool's
    predictions that contain the gene (a CASSIS subregion of antiSMASH is ``<region>:cassis:<anchor>``) and
    ``membership`` says how: ``listed`` (the tool names the gene), ``span`` (the gene lies wholly inside the
    prediction's span), or both.
    """

    model_config = ConfigDict(extra="ignore")

    tool_name: str
    detector_type: DetectorType | None = None
    prediction_ids: list[str] = Field(default_factory=list)
    membership: list[Literal["listed", "span"]] = Field(default_factory=list)


#: Why a gene is in the core extent of its BGC (T443 part b, board decisions 56 and 57), the words of ``GeneSupport.core_basis``:
#: ``detector_types`` (it has the fewest distinct detector types the rule asks, ``TOOL_DEFAULTS["core_extent"]``, CASSIS
#: folded into antiSMASH's type as a tier folds it), ``funbgcex_prediction`` / ``antismash_cassis`` / ``cassis_pl`` (it lies
#: inside the tightest prediction of that source that holds a backbone gene), ``backbone_gene`` (a detector calls it a core
#: gene), ``gap_bridge`` (it lies between two core genes of one run with no more unsupported genes than the run gap).
#: Each word's meaning is :data:`funsuite_bgc_np.consolidation.core_extent.CORE_BASIS_MEANINGS`.
CoreBasis = Literal[
    "detector_types", "funbgcex_prediction", "antismash_cassis", "cassis_pl", "backbone_gene", "gap_bridge"
]
CORE_BASES: tuple[str, ...] = get_args(CoreBasis)
#: The sources a core can be extended from, in the order they are tried (the first that holds the backbone gene wins).
CoreSource = Literal["funbgcex_prediction", "antismash_cassis", "cassis_pl"]
#: The steps' gene scopes (T443 part b): the genes of a BGC a step reads, the core extent or the whole envelope.
GeneScope = Literal["core", "envelope"]
GENE_SCOPES: tuple[str, ...] = get_args(GeneScope)
#: ``method`` of every core extent and of ``metadata["core_extent"]``: FunSuite's own rule over the tools' predictions.
CORE_EXTENT_METHOD = heuristic_method("core-extent")


class GeneSupport(BaseModel):
    """Which BGC Mining detectors put a gene inside one of their predictions (T443 part a, decision 56).

    A FunSuite heuristic over the tools' own predictions (``method``), recorded for every gene of a consensus BGC and
    changing nothing else: the envelope, the tier, ``is_core`` and the genes of a BGC are what they were. ``support_types``
    are the distinct detector types in the canonical order of :data:`DETECTOR_TYPES` (``promoter`` counted: the types of a
    boundary); ``tier_types`` are the types a tier would count (``promoter`` folded into ``rule_hmm``,
    ``metadata.gene_support.tier_fold``). Both are empty for a gene of the envelope that no detector predicts (a gene that
    only overlaps the envelope's edge).

    ``in_core`` and ``core_basis`` are part (b)'s (T443): whether the gene is in the core extent of its BGC and why
    (:data:`CoreBasis`, in the canonical order of :data:`CORE_BASES`; ``[]`` for a gene outside the core). Both are ``null``
    in a report written before part (b), which says nothing about a core (never "outside it"); a recorded gene always has both.
    """

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel = GENE_SUPPORT_METHOD
    support_types: list[DetectorType] = Field(default_factory=list)
    tier_types: list[DetectorType] = Field(default_factory=list)
    detectors: list[GeneDetector] = Field(default_factory=list)
    in_core: bool | None = None
    core_basis: list[CoreBasis] | None = None

    @model_validator(mode="after")
    def _core_fields_agree(self) -> GeneSupport:
        if (self.in_core is None) != (self.core_basis is None):
            raise ValueError("in_core and core_basis are recorded together or not at all")
        if self.in_core is not None and self.in_core != bool(self.core_basis):
            raise ValueError("a gene is in the core exactly when it has a core_basis")
        return self


class GeneSupportMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["gene_support"]`` (T443 a): the rule the per-gene vectors followed.

    ``rule_version`` is :data:`~funsuite_bgc_np.consolidation.detector_support.GENE_SUPPORT_RULE_VERSION`;
    ``detector_types`` has one entry for every detector whose predictions the consolidation merged, its type or ``null``
    for a tool the rule does not classify (counted nowhere, never guessed); ``tier_fold`` maps the types a tier counts
    in place of another; ``membership`` says what "inside a prediction" meant. Absent in a report written before T443.
    """

    model_config = ConfigDict(extra="ignore")

    rule_version: str
    method: MethodLabel
    detector_types: dict[str, DetectorType | None] = Field(default_factory=dict)
    tier_fold: dict[str, DetectorType] = Field(default_factory=dict)
    membership: str


class EnvelopeExtent(BaseModel):
    """The envelope of a consensus BGC: today's union of every prediction of the component (T443 part b).

    It is ``ConsolidatedBGC.max_start`` / ``max_end`` and the BGC's genes, said as an extent: ``gene_count`` is the number of
    genes the BGC holds, ``contig_edge`` is ``true`` when the span touches an end of its contig (it starts at base 1 or ends
    at the contig's last base), ``false`` when the contig is known and it touches neither, ``null`` when it starts after
    base 1 and no assembly told the contig's length. ``null`` for the whole record is "not recorded" (a report written
    before part (b)).
    """

    model_config = ConfigDict(extra="ignore")

    start: int = Field(ge=1)
    end: int = Field(ge=1)
    gene_count: int = Field(ge=0)
    contig_edge: bool | None = None


class CoreRun(BaseModel):
    """One contiguous run of a core extent (T443 part b): consecutive genes of the BGC with no more than the run gap
    (``TOOL_DEFAULTS["core_extent"]["run_gap_genes"]``) of unsupported genes between two core genes.

    ``genes`` are the locus tags of the run in coordinate order, ``start`` / ``end`` the span from the first gene's start to
    the last gene's end (1-based inclusive), ``contig_edge`` as for :class:`EnvelopeExtent`.
    """

    model_config = ConfigDict(extra="ignore")

    start: int = Field(ge=1)
    end: int = Field(ge=1)
    genes: list[str] = Field(min_length=1)
    contig_edge: bool | None = None


class CoreBoundarySource(BaseModel):
    """The prediction that extended the core around one backbone gene (T443 part b): the tightest prediction of the first
    source, in the order of :data:`CoreSource`, that holds the gene.

    ``tool_name`` and ``prediction_id`` name it as ``ConsolidatedBGC.tool_predictions`` and ``cassis_boundary_evidence`` do
    (antiSMASH's CASSIS subregion is ``<region>:cassis:<anchor>``, as in ``GeneDetector.prediction_ids``), ``start`` / ``end``
    are its span and ``gene_count`` the genes of the BGC inside it, ``candidates`` how many predictions of that source held the
    backbone gene (the one recorded is the tightest of them, ties to the shorter span), and ``method`` is the label the tool gave
    the prediction (``upstream:funbgcex@<version>``, ``upstream:antismash-cassis@<version>``, ``upstream:cassis@<commit>``), ``null``
    when it gave none.
    """

    model_config = ConfigDict(extra="ignore")

    backbone_gene: str
    basis: CoreSource
    tool_name: str
    prediction_id: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    gene_count: int = Field(ge=0)
    candidates: int = Field(ge=1)
    method: MethodLabel | None = None


class CoreExtent(BaseModel):
    """The core extent of a consensus BGC (T443 part b, board decisions 56 and 57; ``method`` ``funsuite-heuristic:core-extent``).

    The genes the detectors agree on, as the union of three rules (spec: ``consolidation/core_extent.py``): the genes with at
    least ``TOOL_DEFAULTS["core_extent"]["min_detector_types"]`` distinct detector types counted as a tier counts them, the
    genes inside the tightest prediction that holds a backbone gene (FunBGCeX's, else antiSMASH's kept CASSIS subregion
    around the backbone gene, else the best ``cassis.pl`` prediction as upstream's ``CassisToClusters.py`` reads it), and
    the backbone genes themselves (a detector's own core-gene call); then applied per contiguous run. ``runs`` are the
    contiguous runs, in coordinate order; the extent's own ``start`` / ``end`` are the hull from the first run's start to the
    last run's end, ``gene_count`` the genes of all the runs and ``contig_edge`` is true when any run touches a contig end.
    A BGC whose core has several runs stays one BGC here (splitting is part (c)).

    ``status`` is ``defined``, or ``empty`` with a ``reason`` when no gene of the BGC qualifies: an empty core is never the
    envelope. ``backbone_genes`` are the locus tags a detector called a core gene; ``boundary_sources`` the predictions the core
    was extended from; ``starship_captain_genes`` the genes of the BGC (core or not) starfish called candidate captains, flagged
    and never excluded; ``notes`` what the rule could not place. ``rule_version`` is
    :func:`~funsuite_bgc_np.consolidation.core_extent.core_rule_version` (the rule and the constants it ran with).
    """

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel = CORE_EXTENT_METHOD
    rule_version: str
    status: Literal["defined", "empty"]
    reason: str | None = None
    start: int | None = Field(default=None, ge=1)
    end: int | None = Field(default=None, ge=1)
    gene_count: int = Field(default=0, ge=0)
    contig_edge: bool | None = None
    runs: list[CoreRun] = Field(default_factory=list)
    backbone_genes: list[str] = Field(default_factory=list)
    boundary_sources: list[CoreBoundarySource] = Field(default_factory=list)
    starship_captain_genes: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _status_agrees(self) -> CoreExtent:
        if self.status == "empty":
            if not self.reason or self.runs or self.start is not None or self.end is not None or self.gene_count:
                raise ValueError("an empty core has a reason and no run, extent or gene")
        else:
            if not self.runs or self.start is None or self.end is None:
                raise ValueError("a defined core has runs and an extent")
            if self.gene_count != sum(len(run.genes) for run in self.runs):
                raise ValueError("a core's gene_count is the number of genes of its runs")
        return self


class CoreExtentMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["core_extent"]`` (T443 part b): the rule every core of the report followed.

    ``rule_version`` is :func:`~funsuite_bgc_np.consolidation.core_extent.core_rule_version`; ``parameters`` are the
    constants of ``TOOL_DEFAULTS["core_extent"]`` (``min_detector_types``, ``run_gap_genes``, ``backbone_in_core``) the cores were
    made with;
    ``source_order`` the sources a core is extended from, tried in this order; ``bases`` what each :data:`CoreBasis`
    word means; ``rule`` the rule in words, so a reader of a report never has to know the code that wrote it. Absent in a
    report written before part (b).
    """

    model_config = ConfigDict(extra="ignore")

    rule_version: str
    method: MethodLabel
    parameters: dict[str, int | bool]
    source_order: list[CoreSource]
    bases: dict[str, str]
    rule: str


# ---------------------------------------------------------------------------
# The evidence tier of a consensus BGC (T443 part d, board decisions 56 and 77)
# ---------------------------------------------------------------------------

#: The tiers of a BGC a detector called (``ConsolidatedBGC.consensus_tier``), by the detector types that support the genes of its core:
#: ``multi_evidence`` (two or more types, counted as a tier counts them: CASSIS folded into antiSMASH), ``single_evidence`` (one type),
#: ``anchor_only`` (every type is an anchor or a promoter one: the BGC is a located anchor gene or a CASSIS window and nothing else). A BGC exists only because a
#: detector called it (T823), so every BGC has at least one type. The meanings are :data:`funsuite_bgc_np.consolidation.evidence_tier.TIER_MEANINGS`. The tool-count words an
#: older report holds (``High`` / ``Medium`` / ``Low``) are :data:`LEGACY_TIER_WORDS`: they load, and are drawn as recorded.
EvidenceTier = Literal["multi_evidence", "single_evidence", "anchor_only"]
EVIDENCE_TIERS: tuple[str, ...] = get_args(EvidenceTier)
#: The three words of the tool-count tier a report written before T443 part d holds in ``consensus_tier`` (``High`` from four tools, which
#: no consolidation reached on Af293). Read as recorded; no consolidation writes one any more.
LEGACY_TIER_WORDS: tuple[str, ...] = ("High", "Medium", "Low")
#: ``method`` of every tier basis and of ``metadata["tier_rule"]``: FunSuite's own reading of the detector support of a BGC's genes.
EVIDENCE_TIER_METHOD = heuristic_method("evidence-tier")
#: Where a tier's detector types were read: the genes of the BGC's ``core``; the genes of the ``envelope`` when the core is empty; the
#: detectors of the BGC's ``predictions`` when it records no gene that a detector supports (an assembly that gave no gene).
TierScope = Literal["core", "envelope", "predictions"]
TIER_SCOPES: tuple[str, ...] = get_args(TierScope)


class TierBasis(BaseModel):
    """What a BGC's tier rests on (``ConsolidatedBGC.tier_basis``, T443 part d; ``method`` ``funsuite-heuristic:evidence-tier``).

    ``scope`` says where the detector types were read (:data:`TierScope`; ``reason`` says why it is not the core). ``support_types`` are the
    distinct types the genes of that scope carry as a boundary counts them (``GeneSupport.support_types``: ``promoter`` counted) and
    ``types`` the same as a tier counts them (``GeneSupport.tier_types``: ``promoter`` folded into ``rule_hmm``); both in the canonical order
    of :data:`DETECTOR_TYPES`. ``genes`` is how many genes of the scope were read and ``genes_per_type`` how many of them carry each tier type
    (``{}`` for the ``predictions`` scope, which reads no gene).
    """

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel = EVIDENCE_TIER_METHOD
    scope: TierScope
    reason: str | None = None
    genes: int = Field(default=0, ge=0)
    support_types: list[DetectorType] = Field(default_factory=list)
    types: list[DetectorType] = Field(default_factory=list)
    genes_per_type: dict[str, int] = Field(default_factory=dict)


class TierRuleMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["tier_rule"]`` (T443 part d): the rule every BGC's tier followed.

    ``rule_version`` is :func:`~funsuite_bgc_np.consolidation.evidence_tier.evidence_tier_version` (the rule and the numbers it ran with);
    ``parameters`` are the constants of ``TOOL_DEFAULTS["evidence_tier"]`` (``multi_evidence_min_types``, ``anchor_only_types``);
    ``tiers`` what each :data:`EvidenceTier` word means; ``tier_fold`` the types a tier counts in place of another (the same table as
    ``metadata.gene_support.tier_fold``); ``rule`` the rule in words, so a reader of a report never has to know the code that wrote it.
    Absent in a report written before part (d), whose ``consensus_tier`` is a tool-count word (:data:`LEGACY_TIER_WORDS`).
    """

    model_config = ConfigDict(extra="ignore")

    rule_version: str
    method: MethodLabel
    parameters: dict[str, Any]
    tiers: dict[str, str]
    tier_fold: dict[str, DetectorType] = Field(default_factory=dict)
    rule: str


# ---------------------------------------------------------------------------
# Splitting a consensus BGC that holds several independent core anchors (T443 part c, board decisions 56 and 57)
# ---------------------------------------------------------------------------

#: ``method`` of every split record (``ConsolidatedBGC.anchors``, ``split_from``, ``metadata["split_rule"]``): FunSuite's own rule
#: over the tools' predictions and antiSMASH's own protoclusters, candidate clusters and KnownClusterBlast pairings.
SPLIT_METHOD = heuristic_method("split-independent-anchors")


class AntismashProtocluster(BaseModel):
    """One protocluster of an antiSMASH region (T443 part c), as the JSON writes it in ``areas[].protoclusters``.

    ``region`` is the id of the antiSMASH prediction (``region004``), ``index`` the key of the protocluster in its area (0-based,
    the number ``AntismashCandidate.protoclusters`` uses), ``product`` the rule that detected it (``NRPS``, ``T1PKS``, ``terpene``,
    ``indole``), ``category`` antiSMASH's category. ``start`` / ``end`` are the neighbourhood and ``core_start`` / ``core_end`` the
    core, 1-based inclusive (antiSMASH's JSON is 0-based with an exclusive end; the one conversion is the parser's).
    """

    model_config = ConfigDict(extra="ignore")

    region: str
    index: int = Field(ge=0)
    product: str
    category: str | None = None
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    core_start: int = Field(ge=1)
    core_end: int = Field(ge=1)


#: antiSMASH 8.0.4's candidate cluster kinds (``antismash/common/secmet/features/candidate_cluster/structures.py``).
ANTISMASH_CANDIDATE_KINDS: tuple[str, ...] = ("single", "chemical_hybrid", "interleaved", "neighbouring")


class AntismashCandidate(BaseModel):
    """One candidate cluster of an antiSMASH region (T443 part c): ``kind`` and the protoclusters (``AntismashProtocluster.index``)
    it holds. ``chemical_hybrid``: the protoclusters share a cluster-defining CDS; ``interleaved``: their core locations overlap
    with no shared defining CDS; ``neighbouring``: only their neighbourhoods overlap; ``single``: one protocluster."""

    model_config = ConfigDict(extra="ignore")

    region: str
    kind: str
    protoclusters: list[int]
    start: int = Field(ge=1)
    end: int = Field(ge=1)


class AntismashDonor(BaseModel):
    """One curated reference entry (MIBiG, by antiSMASH's KnownClusterBlast) that antiSMASH paired genes of a region with
    (T443 part c). ``genes`` are the region's genes it paired (their CDS names, the locus tags), ``similarity`` the percentage
    antiSMASH gives the entry, ``data_version`` the MIBiG release of the search. ``hit`` is the ranking entry as a ``MibigHit``
    record (T473; the one the parser makes of rank 1 for ``RawBGC.mibig_top_hit``, with its ``synteny_genes``): a part of a split
    BGC chooses its own MIBiG hit among them, because the region's rank-1 entry names one of the parts."""

    model_config = ConfigDict(extra="ignore")

    region: str
    accession: str
    description: str | None = None
    similarity: float | None = None
    genes: list[str] = Field(default_factory=list)
    data_version: str | None = None
    hit: dict[str, Any] | None = None


class AntismashStructure(BaseModel):
    """What an antiSMASH JSON says about the structure of one region (T443 part c): its protoclusters, its candidate clusters
    and the curated entries its KnownClusterBlast paired genes with. Read by the parser, carried on the prediction
    (``RawBGC.antismash_structure``) and never copied into ``ToolEvidence``; ``method`` is ``upstream:antiSMASH@<version>``."""

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel | None = None
    protoclusters: list[AntismashProtocluster] = Field(default_factory=list)
    candidates: list[AntismashCandidate] = Field(default_factory=list)
    donors: list[AntismashDonor] = Field(default_factory=list)


class AnchorDonor(BaseModel):
    """A curated entry that holds an anchor gene (``BgcAnchor.donors``): :class:`AntismashDonor` without the gene list."""

    model_config = ConfigDict(extra="ignore")

    region: str
    accession: str
    description: str | None = None
    similarity: float | None = None
    data_version: str | None = None


#: Why a core gene is an anchor (:class:`BgcAnchor`): ``scaffold`` (one of its classes forms the product's scaffold in the approved
#: routing mapping: NRPS, PKS, terpene synthase, isocyanide synthase, ...) or ``sole_core`` (a DMATS, which is no scaffold, in a BGC
#: whose every core gene is of a class that forms none).
AnchorBasis = Literal["scaffold", "sole_core"]


class BgcAnchor(BaseModel):
    """A scaffold-forming core gene of a BGC (T443 part c): the unit the split rule counts.

    ``classes`` are the canonical classes of the approved routing mapping (``routing_mapping.py``) its detectors' own labels give
    (never guessed: a label the table does not have gives none), ``detectors`` the BGC Mining tools that call it a core gene,
    ``protoclusters`` the antiSMASH protoclusters whose core holds it, ``candidates`` the candidate clusters of antiSMASH's that
    hold those protoclusters and are of a hybrid kind (``chemical_hybrid``, ``interleaved``), ``donors`` the curated entries
    antiSMASH's KnownClusterBlast paired it with.
    """

    model_config = ConfigDict(extra="ignore")

    locus_tag: str
    basis: AnchorBasis
    classes: list[str] = Field(default_factory=list)
    detectors: list[str] = Field(default_factory=list)
    protoclusters: list[AntismashProtocluster] = Field(default_factory=list)
    candidates: list[AntismashCandidate] = Field(default_factory=list)
    donors: list[AnchorDonor] = Field(default_factory=list)


#: What joins two anchors into one BGC (:class:`SplitJoin`): ``protocluster`` (one antiSMASH protocluster holds both),
#: ``hybrid_candidate`` (one antiSMASH candidate cluster of a hybrid kind holds both their protoclusters), ``donor`` (one curated
#: entry antiSMASH paired both with), ``adjacent`` (fewer than ``min_anchor_gene_distance`` genes apart), ``interleaved`` (the
#: gene ranges of two anchor groups overlap, so no cut separates them), ``spanning_prediction`` (a prediction of a detector type the
#: rule lets prevent a split holds both) or ``no_antismash_protocluster`` (no anchor of the pair is placed in an antiSMASH
#: protocluster: antiSMASH's protoclusters are the rule's candidate split points).
SplitJoinBasis = Literal[
    "protocluster", "hybrid_candidate", "donor", "adjacent", "interleaved", "spanning_prediction", "no_antismash_protocluster"
]
SPLIT_JOIN_BASES: tuple[str, ...] = get_args(SplitJoinBasis)


class SplitJoin(BaseModel):
    """Two anchors the rule kept in one BGC, and why (``detail`` names the protocluster, candidate kind, entry or prediction)."""

    model_config = ConfigDict(extra="ignore")

    anchors: list[str] = Field(min_length=2, max_length=2)
    basis: SplitJoinBasis
    detail: str | None = None


class SplitCut(BaseModel):
    """Where one cut falls (T443 part c): between the last anchor gene of the left group and the first anchor gene of the right
    one, ``index_distance`` genes apart (``intervening_genes`` between them), at ``cut_bp``, the midpoint between the left anchor
    gene's end and the right anchor gene's start; a gene goes to the side of its own midpoint."""

    model_config = ConfigDict(extra="ignore")

    left_anchor: str
    right_anchor: str
    index_distance: int = Field(ge=1)
    intervening_genes: int = Field(ge=0)
    cut_bp: int = Field(ge=1)
    left_gene: str
    right_gene: str


class SplitDecision(BaseModel):
    """What the split rule decided for one consensus BGC that holds two or more anchors (T443 part c).

    ``bgc`` is the id the component has unsplit (``split_from`` of its parts); ``anchors`` are its anchor genes in coordinate
    order, ``groups`` the anchors grouped by what joins them (groups in coordinate order), ``joins`` every pair of anchors the rule
    joined and why, ``cuts`` the cuts made, ``parts`` the ids of the BGCs it became (``[]`` when it stays one BGC) and ``reason``
    the sentence that says why it was not split.
    """

    model_config = ConfigDict(extra="ignore")

    bgc: str
    anchors: list[str]
    groups: list[list[str]]
    joins: list[SplitJoin] = Field(default_factory=list)
    cuts: list[SplitCut] = Field(default_factory=list)
    parts: list[str] = Field(default_factory=list)
    reason: str | None = None


class SplitRuleMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["split_rule"]`` (T443 part c): the rule every BGC of the report followed.

    ``rule_version`` is :func:`~funsuite_bgc_np.consolidation.split.split_rule_version` (the rule and its numbers),
    ``parameters`` the constants of ``TOOL_DEFAULTS["split_rule"]``, ``rule`` the rule in words, ``decisions`` one entry for
    every BGC that held two or more anchors. Absent in a report written before part (c).
    """

    model_config = ConfigDict(extra="ignore")

    rule_version: str
    method: MethodLabel
    parameters: dict[str, Any]
    rule: str
    decisions: list[SplitDecision] = Field(default_factory=list)


class GeneFeature(BaseModel):
    """Consolidated gene feature inside a biosynthetic gene cluster.

    Its identity is the input file's (decision 34, T261): ``locus_tag``, the ``gene_name`` and ``product``
    labels (identity, never evidence: decision 38), the coordinates and the strand. No functional annotation
    of the input file is read into it; BGC Annotate's ``annotation`` is the pipeline's own.
    """

    model_config = ConfigDict(extra="ignore")

    locus_tag: str
    gene_name: str | None = None
    product: str | None = None
    start: int
    end: int
    strand: int
    function: str = "biosynthetic"
    is_core: bool = False
    is_tailoring: bool = False
    # What CoreFinder recorded about the gene (``corefinder_role``, ``corefinder_function``); nothing of the input file.
    annotations: dict[str, Any] = Field(default_factory=dict)
    domains: list[dict[str, Any]] = Field(default_factory=list)
    origins: list[ToolEvidence] = Field(default_factory=list)
    # Which BGC Mining detectors put the gene inside one of their predictions, by type (T443 part a, decision 56): written
    # by the consolidation for every gene it makes; ``null`` is "not recorded" (a report written before it), never "no
    # detector" (that is a ``GeneSupport`` with empty lists).
    detector_support: GeneSupport | None = None
    # BGC Annotate's summary of the gene (T263, spec §2.2): never written by the consolidation (``null`` in
    # ``fungi_bgc_consolidated.json``); the server's merge puts it here from ``bgc_annotate/bgc_annotate.json``.
    annotation: GeneAnnotation | None = None
    # The flags Gene Prediction recorded on the gene (T783; ``PredictedGene.flags``: ``boundary_partial``, ``ambiguous_residues``, ``possible_truncation_at_lesion``, ``single_source``, ``lesion_in_intron``,
    # ``weak_gene_model``), carried by the consolidation for every gene of a Gene Prediction input, in a BGC or not, from ``gene_prediction.json`` (a report written before ``weak_gene_model``
    # gets it derived from the support counts it records, ``funsuite_bgc_np.weak_gene_model``). ``[]`` = recorded, no flag; ``None`` = not recorded (an input that did not come from Gene
    # Prediction, a report written before it, or a gene Gene Prediction's report does not list), never "no flag". The key is left out of every dump when ``None``, so such a report's JSON keeps its bytes.
    gene_prediction_flags: list[GenePredictionGeneFlag] | None = None

    @model_serializer(mode="wrap")
    def _omit_gene_prediction_flags_when_not_recorded(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        if isinstance(data, dict) and data.get("gene_prediction_flags") is None:
            data.pop("gene_prediction_flags", None)
        return data


#: The key of ``ConsolidatedSampleReport.metadata`` (and of BGC Annotate's ``metadata.scope``) that says a genome was consolidated, and annotated, over every gene
#: (``funsuite consolidate --every-gene``): ``{"sequences": <records of the input>, "length_bp": <their lengths added>, "genes": <distinct locus tags>}``. Absent otherwise.
EVERY_GENE_KEY = "every_gene"


class OutsideBgcGene(GeneFeature):
    """A gene of a Gene Prediction sequence, or of a genome consolidated over every gene, that no consolidated BGC lists (``ConsolidatedSampleReport.genes_outside_bgcs``).

    With Gene Prediction BGC Annotate annotates **every protein Gene Prediction kept**, the BGC genes and the rest, and so it does for a genome consolidated with ``--every-gene``.
    A BGC lists its genes (``ConsolidatedBGC.genes``); the genes
    no BGC lists are recorded here, once, each with the same identity as a gene of a BGC (locus tag, the input's ``gene_name`` / ``product`` labels,
    1-based inclusive coordinates, strand) and the ``scaffold`` (record) it lies on. ``annotations`` holds CoreFinder's labels (``corefinder_role``,
    ``corefinder_function``), ``function`` / ``is_core`` / ``is_tailoring`` the gene kind they give (``other`` when it labelled none), exactly as for a gene of
    a BGC. ``detector_support`` and ``origins`` hold no detector (no BGC Mining tool called a BGC around the gene). BGC Annotate's summary
    (``annotation``, with ``bgc_ids`` ``[]``) is put here by the server's merge, as for a gene of a BGC.
    """

    scaffold: str


class StarfishCaptain(BaseModel):
    """Candidate Starship captain from a single-genome ``starfish`` run (T31, T77).

    A tyrosine-recombinase gene that metaeuk predicted and the starfish YR profiles confirmed,
    one per ``tyr`` row of the ``sketch`` BED. It is not an element: starfish delimits elements
    only against empty sites in other genomes, so ``boundaries`` can only be ``None`` and the
    ``sketch`` neighbourhood span is never an element boundary. Every value is upstream's
    (``method: upstream:starfish@<version>``). Coordinates are 1-based inclusive.
    """

    model_config = ConfigDict(extra="ignore")

    tool_name: Literal["starfish"] = "starfish"
    gene_id: str
    contig: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    #: ``sketch`` neighbourhood (BED column 7) without the genomeID prefix, e.g. ``s00001``.
    neighbourhood_id: str
    #: Span of every BED row of that neighbourhood: sketch neighbourhood, not element boundaries.
    neighbourhood_start: int = Field(ge=1)
    neighbourhood_end: int = Field(ge=1)
    #: ``predicted``: a new metaeuk gene; ``existing``: the input gene model it was lifted over to.
    gene_origin: Literal["predicted", "existing"]
    #: Profile name of the best ``YRsuperfams.p1-512.hmm`` hit, verbatim; ``None`` without a hit.
    captain_family: str | None = None
    family_evalue: float | None = None
    family_bitscore: float | None = None
    method: MethodLabel
    boundaries: None = None
    boundary_method: Literal["not_computed"] = "not_computed"
    scope: Literal["single-genome"] = "single-genome"

    @model_validator(mode="after")
    def _check_spans(self) -> StarfishCaptain:
        if self.start > self.end:
            raise ValueError(f"{self.gene_id}: start {self.start} > end {self.end}")
        if not self.neighbourhood_start <= self.start <= self.end <= self.neighbourhood_end:
            raise ValueError(
                f"{self.gene_id}: {self.start}-{self.end} lies outside its neighbourhood "
                f"{self.neighbourhood_id} ({self.neighbourhood_start}-{self.neighbourhood_end})"
            )
        return self


class StarshipCaptainCandidate(BaseModel):
    """A ``tyr``-family gene of a Gene Prediction sequence with its evidence (T621, board decision 70, D-O5): a captain *candidate*, never a captain call.

    ``source`` is ``family_domain`` (a Pfam domain at the gathering cut-off, DUF3435 or another YR family), ``starfish`` (starfish's YR profiles) or ``both``. ``domain_coverage``
    is the share of the family model the gene's protein covers (Gene Prediction's own value); ``pfam_hits`` are the Pfam hits inside the gene (genome coordinates, 1-based inclusive),
    ``split_across_frames`` (no longer written since T628, board decision 72: a six-frame scan crosses introns by nature, so it measured introns and not damage; the Starship component's state is the
    measure of damage) stays an optional field so a report written before loads. ``method`` is the Pfam scan's (``upstream:pyhmmer@<version>``).
    The BGC Annotate role ``starship_machinery`` reads it (``context_ingest``): a candidate with ``domain_coverage`` at or above ``TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]``.
    """

    model_config = ConfigDict(extra="forbid")

    locus_tag: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    source: Literal["family_domain", "starfish", "both"]
    label: str
    profile: str | None = None
    domain_coverage: float | None = Field(default=None, ge=0, le=1)
    split_across_frames: bool = False
    pfam_release: str | None = None
    method: MethodLabel | None = None
    pfam_hits: list[dict[str, Any]] = Field(default_factory=list)


class CaptainProximity(BaseModel):
    """Nearest candidate captain within ``captain_max_distance_bp`` of a BGC, and its orientation (T77, T192).

    A FunSuite heuristic (``method: funsuite-heuristic:captain-proximity``), never a Starship
    link: the element's extent is unknown in a single-genome run, so there is no verdict. A captain
    is reported only when ``distance_bp`` is within the report's ``metadata.captain_max_distance_bp``
    (default 1000 bp, inclusive); a BGC with none within it has ``nearest_captain: null``.
    ``distance_bp`` is ``0`` on overlap, else the gap between the two 1-based inclusive intervals
    (``max(starts) - min(ends) - 1``). ``bgc_side`` is taken from the captain's strand:
    ``"3prime"`` is downstream of the captain, where starfish expects cargo if an element existed.

    The orientation is the captain's strand against the BGC's FIRST gene: the gene of the BGC the
    captain meets first walking from the captain into the BGC (the consolidated gene nearest the
    captain, ties to the lower start then the locus tag; the captain's own gene is never the first
    gene; ``consolidator.first_bgc_gene``). ``strand_relation`` is ``"same"`` / ``"opposite"`` from
    the recorded strands, and ``"undetermined"`` when the BGC has no gene record or the first gene's
    strand is not recorded (0): never read as forward. A record written before T192 has none of the
    four fields: ``captain_strand`` and ``first_gene_*`` load as ``None`` and ``strand_relation`` as
    ``"undetermined"``, so an older report is never shown as oriented the same.
    """

    model_config = ConfigDict(extra="ignore")

    gene_id: str
    captain_family: str | None = None
    contig: str
    distance_bp: int = Field(ge=0)
    bgc_side: Literal["overlaps", "3prime", "5prime"]
    #: The captain's own strand (``StarfishCaptain.strand``); ``None`` in a report written before T192.
    captain_strand: Literal[1, -1] | None = None
    #: Locus tag of the BGC's first gene as this captain meets it; ``None`` when the BGC has no gene record.
    first_gene_id: str | None = None
    #: That gene's strand; ``None`` when there is no first gene or its strand is not recorded.
    first_gene_strand: Literal[1, -1] | None = None
    strand_relation: Literal["same", "opposite", "undetermined"] = "undetermined"
    method: MethodLabel


#: The facts about a BGC's nearest candidate captain that the consolidated TSV, GFF3 and GenBank exports
#: carry (T195), under one name in all three: the TSV columns (appended after the original 17, in this
#: order), the attributes of the GFF3 ``gene_cluster`` line and the qualifiers of the GenBank ``region``
#: feature. Data dictionary §4.C.
CAPTAIN_EXPORT_FIELDS = (
    "nearest_captain",
    "captain_distance_bp",
    "captain_side",
    "captain_strand_relation",
    "captain_first_gene",
)


def captain_export_facts(proximity: CaptainProximity | None) -> dict[str, str]:
    """What a BGC's ``mobilome.nearest_captain`` says, as the export values of ``CAPTAIN_EXPORT_FIELDS``.

    Exactly the recorded values, as text, and only the ones the record holds: no captain within the
    report's ``captain_max_distance_bp`` gives ``{}``, so no export shows a ``0`` or a placeholder for a
    captain that is not there. ``captain_strand_relation`` is left out of a record written before T192
    (``captain_strand`` is ``None`` only there: the default ``undetermined`` of such a record is not a
    recorded orientation, and the web words it "not recorded" too), and ``captain_first_gene`` when the
    record names no first gene (the BGC has no gene record, or no gene but the captain's own).
    """
    if proximity is None:
        return {}
    facts = {
        "nearest_captain": proximity.gene_id,
        "captain_distance_bp": str(proximity.distance_bp),
        "captain_side": proximity.bgc_side,
    }
    if proximity.captain_strand is not None:
        facts["captain_strand_relation"] = proximity.strand_relation
    if proximity.first_gene_id is not None:
        facts["captain_first_gene"] = proximity.first_gene_id
    return facts


#: The columns the consolidated TSV (and BGC Annotate's annotated TSV) add for the core extent, after the captain's five and before BGC
#: Annotate's, so the annotated TSV stays the consolidated one with the summary's columns appended (T443 part b), written only for a report whose BGCs record a core: ``core_status`` ``defined`` or ``empty``, ``core_start`` /
#: ``core_end`` (the hull of the runs, 1-based inclusive), ``core_gene_count``, ``core_runs`` (the number of contiguous runs) and
#: ``core_rule_version``. A BGC with no core record has empty cells, never ``0``.
CORE_EXPORT_FIELDS = ("core_status", "core_start", "core_end", "core_gene_count", "core_runs", "core_rule_version")


def core_export_facts(core: CoreExtent | None) -> dict[str, str]:
    """The cells of :data:`CORE_EXPORT_FIELDS` for one BGC: empty strings for a BGC that records no core (a report written
    before part (b)), the status and rule version alone for an empty core."""
    if core is None:
        return {}
    facts = {"core_status": core.status, "core_rule_version": core.rule_version}
    if core.status == "defined":
        facts.update(
            core_start=str(core.start),
            core_end=str(core.end),
            core_gene_count=str(core.gene_count),
            core_runs=str(len(core.runs)),
        )
    return facts


#: The columns the consolidated TSV (and BGC Annotate's annotated TSV) add for the evidence tier (T443 part d), after the core's and before the
#: MIBiG ``known_cluster`` column's, written only for a report whose BGCs record a tier basis: ``tier_types`` (the detector types the tier counted,
#: as a tier counts them, joined by commas) and ``tier_rule_version``. ``consensus_tier`` itself is the column it always was, with the new words. A
#: BGC with no basis (a report written before part (d)) has empty cells.
TIER_EXPORT_FIELDS = ("tier_types", "tier_rule_version")


def tier_export_facts(tier_basis: TierBasis | None, tier_rule_version: str | None) -> dict[str, str]:
    """The cells of :data:`TIER_EXPORT_FIELDS` for one BGC: empty for a BGC that records no basis."""
    if tier_basis is None:
        return {}
    facts = {"tier_types": ",".join(tier_basis.types)}
    if tier_rule_version:
        facts["tier_rule_version"] = tier_rule_version
    return facts


class MobilomeContext(BaseModel):
    """Mobilome context of a BGC: ``nearest_captain`` and ``captains``, and nothing else.

    It is a distance to a candidate captain, not a Starship link. A Starship *element* call (its
    id, captain, boundaries and distance) needs at least two genomes, so a single-genome run
    delimits no element and the model has no field for one (T127). A report written before T127
    carries five constant element keys here (docs/remediation/tasks/T127-*.md names them);
    ``extra="ignore"`` drops them on load, and a report written back no longer has them.

    ``nearest_captain`` is the nearest captain within ``captain_max_distance_bp`` (a filter);
    ``captains`` (T632, board decision 74) is the distance, side and orientation to the BGC of
    EVERY starfish captain on the BGC's contig, in coordinate order, whatever its distance. ``None``
    is "not recorded" (a report written before T632: the web shows no distance for a captain that
    is not the nearest one, never one it computed), ``[]`` is "recorded: no captain on this contig".
    """

    model_config = ConfigDict(extra="ignore")

    nearest_captain: CaptainProximity | None = None
    captains: list[CaptainProximity] | None = None


#: T599 (curated pack 2026-10-30, board decision 68): the shape of a synteny pair of a curated match, for MIBiG (KnownClusterBlast's ``MibigHit.synteny_genes``, T164) and for FunBGCs
#: (the ``pairs`` of a ``funbgcs_entry_similarity`` row, T598's draft ``funsuite-curated-synteny-pair/0-t598-draft`` made final). ``consolidation/curated_synteny.py`` holds the functions.
CURATED_SYNTENY_PAIR_SCHEMA = "funsuite-curated-synteny-pair/1"
#: Where a reference gene's place comes from (``CuratedSyntenyPair.position_basis``): the entry's own GenBank record (``genbank``), KnownClusterBlast's database, whose frame rebases each
#: reference cluster to its MIBiG locus, position 1 being the locus start (the first gene starts there in most entries, not all: BGC0003307's starts at 1211) (``kcb_data``), or no place at all, only the gene's order in the entry (``proteins_csv_order``: FunBGCs entries FBGC00801 onward;
#: ``mibig_protein_order`` (T615): a MIBiG 5.0rc1 entry's proteins in the order the pinned ``refhits`` MIBiG database and the curated MIBiG table list them, which is the order of
#: MIBiG's own FASTA or of the NCBI record's CDS: used for an entry whose curated-table row has no ``protein_positions``; since T625 an entry that has them gives ``kcb_data`` pairs, the
#: KnownClusterBlast 5.0rc1 positions the table pins at setup).
CURATED_POSITION_BASES = ("genbank", "proteins_csv_order", "kcb_data", "mibig_protein_order")
#: The bases that carry no position, only ``target_order``.
CURATED_ORDER_ONLY_BASES = ("proteins_csv_order", "mibig_protein_order")


class CuratedSyntenyPair(BaseModel):
    """One pair of a curated match: a gene of the BGC and the reference gene it matches (T599; ``funsuite-curated-synteny-pair/1``).

    ``source_locus`` is the BGC's gene (its locus tag), ``target_locus`` the reference gene (a FunBGCs gene's NCBI protein id, else its ``PROT######`` id; KnownClusterBlast's
    own locus tag for MIBiG), ``target_name`` the curated protein name (FunBGCs: ``proteins.csv``), ``identity`` DIAMOND's percent identity (0 to 100).
    ``target_start`` / ``target_end`` (1-based inclusive) and ``target_strand`` (``1`` / ``-1``) are the reference gene's place, ``null`` where there is none
    (``position_basis`` ``proteins_csv_order``: only ``target_order`` is known) and ``position_basis`` says what they are (``CURATED_POSITION_BASES``). The other fields
    belong to FunBGCs pairs: the reference gene's order in its entry (``target_order``, 1-based), its symbol (``target_gene``), the database's own id (``target_id``, the
    ``PROT######``) and NCBI protein id, the BGC gene's place in the BGC (``query_index``, 1-based, and ``query_start`` / ``query_end`` / ``query_strand``, the consolidated
    report's, ``null`` where the scope records none) and DIAMOND's coverages of the query and of the reference (percent) and bit score. A KnownClusterBlast pair
    keeps exactly the fields it was stored with and reads as a pair of this model with ``position_basis`` ``kcb_data`` (``curated_synteny.kcb_pair_view``).
    """

    model_config = ConfigDict(extra="forbid")

    source_locus: str
    target_locus: str
    target_name: str | None = None
    identity: float | None = Field(default=None, ge=0, le=100)
    target_start: int | None = Field(default=None, ge=1)
    target_end: int | None = Field(default=None, ge=1)
    target_strand: Literal[1, -1] | None = None
    position_basis: Literal["genbank", "proteins_csv_order", "kcb_data", "mibig_protein_order"] | None = None
    target_order: int | None = Field(default=None, ge=1)
    target_gene: str | None = None
    target_id: str | None = None
    target_ncbi_protein_id: str | None = None
    query_index: int | None = Field(default=None, ge=1)
    query_start: int | None = Field(default=None, ge=1)
    query_end: int | None = Field(default=None, ge=1)
    query_strand: Literal[1, -1, 0] | None = None
    q_coverage: float | None = Field(default=None, ge=0, le=100)
    t_coverage: float | None = Field(default=None, ge=0, le=100)
    bitscore: float | None = None

    @model_validator(mode="after")
    def _position_is_whole(self) -> CuratedSyntenyPair:
        if (self.target_start is None) != (self.target_end is None):
            raise ValueError("target_start and target_end are both given or both null")
        if self.target_start is not None and self.target_end is not None and self.target_end < self.target_start:
            raise ValueError("target_end is before target_start")
        if self.position_basis in CURATED_ORDER_ONLY_BASES and self.target_start is not None:
            raise ValueError(f"a pair of position_basis {self.position_basis!r} has no position: only target_order")
        return self


class CuratedCollinearity(BaseModel):
    """How well a curated match's pairs keep the gene order of the BGC (T599; ``funsuite-heuristic:curated-collinearity``, ``curated_synteny.collinearity``).

    ``pairs`` are the matched pairs the metrics are about, ``pairs_positioned`` those with a place in the BGC and a place in the reference (the reference's start, else its order
    in the entry: ``reference_order_basis``). The order metrics need ``min_pairs`` (``curated_collinearity_min_pairs``, 3) positioned pairs and are ``null`` below, with ``reason``:
    ``kendall_tau`` (tau-b of the BGC order and the reference order, -1 to 1) and its absolute value, ``reference_direction`` (``same`` / ``reverse``), ``inversions`` (the smaller of
    the concordant and discordant pairs of genes), ``collinear_blocks`` (maximal runs of consecutive pairs that keep one direction in the reference and one relative orientation),
    their ``block_sizes`` in BGC order and ``largest_block_pairs``. ``query_extra_genes`` (the BGC's genes between the first and the last paired one with no pair) and ``query_span_genes``
    need no reference place. Similarity of gene order, never a claim of orthology.
    """

    model_config = ConfigDict(extra="forbid")

    method: str
    rule_version: str
    min_pairs: int = Field(ge=2)
    pairs: int = Field(ge=0)
    pairs_positioned: int = Field(ge=0)
    reference_order_basis: Literal["target_start", "target_order"] | None = None
    kendall_tau: float | None = Field(default=None, ge=-1, le=1)
    kendall_tau_abs: float | None = Field(default=None, ge=0, le=1)
    reference_direction: Literal["same", "reverse"] | None = None
    inversions: int | None = Field(default=None, ge=0)
    collinear_blocks: int | None = Field(default=None, ge=1)
    largest_block_pairs: int | None = Field(default=None, ge=1)
    block_sizes: list[int] | None = None
    query_extra_genes: int | None = Field(default=None, ge=0)
    query_span_genes: int | None = Field(default=None, ge=1)
    reason: str | None = None

    @field_validator("method")
    @classmethod
    def _method_label(cls, value: str) -> str:
        return validate_method_label(value)


#: The sources of a BGC's analogue (``MibigAnalogue``; the field keeps its name, ``mibig_analogue``, as a data-contract name): KnownClusterBlast on antiSMASH's KnownClusterBlast data (MIBiG 4.0, or 5.0rc1 since T536; all taxa; the ``mibig_hit`` rows of
#: ``context_ingest``), FunSuite's own reference search of MIBiG 5.0rc1's fungal entries (T480: the ``mibig_entry_similarity`` rows of ``reference_homology``) and, since
#: T598 (curated pack 2026-10-30, board decision 68), of the entries of FunBGCs (the ``funbgcs_entry_similarity`` rows of ``reference_homology``, from the same
#: ``ref_hit`` rows and the curated FunBGCs table of ``funsuite setup --tools curated_bgc``). **The order is the order of a tie** (``analogue_order``): KnownClusterBlast
#: (a final release when it reads MIBiG 4.0), then MIBiG 5.0rc1 (a pre-release), then FunBGCs (a pinned snapshot of a collection with no numbered release).
MIBIG_ANALOGUE_SOURCES = ("knownclusterblast", "reference_homology", "funbgcs_entry")
#: The two sources of a summary written before T598 (every per-source dict of such a ``MibigAnalogue`` has exactly these keys; it loads unchanged, and says nothing of FunBGCs).
MIBIG_ANALOGUE_SOURCES_BEFORE_FUNBGCS = ("knownclusterblast", "reference_homology")
MIBIG_ANALOGUE_STATUSES = ("chosen", "none_eligible", "not_assessed")
MIBIG_ANALOGUE_KNOWN_CLUSTER = ("curated_match", "weak_similarity")


class MibigAnalogueHit(BaseModel):
    """One curated reference that may name a BGC (T480, T598): an eligible ``mibig_hit``, ``mibig_entry_similarity`` or ``funbgcs_entry_similarity`` row of the BGC.

    ``accession`` is the reference as its source writes it (KnownClusterBlast's carries the entry version, ``BGC0000355.5``; a FunBGCs
    entry is ``FBGC00426``), ``source`` says which database it is of (``funbgcs_entry`` is FunBGCs, not MIBiG: its ``release`` is FunBGCs' own,
    ``2026-10-02+654b43f``), ``release`` the release of the source (``4.0``; ``5.0rc1 (pre-release)``; FunBGCs'
    pinned data) and ``release_status`` ``pre-release`` for a
    release that says so, else ``final``. ``similarity_one_to_one`` is the percentage of the reference's genes a maximum one-to-one
    matching pairs (``funsuite-heuristic:mibig-one-to-one``, whole percent as KnownClusterBlast truncates it), ``ref_genes_total``
    the reference's gene count and ``ref_genes_matched`` the matched genes. ``label_eligible`` is ``true`` or ``"borderline"`` (a
    hit exactly at the floor); ``evidence_id`` the BGC-level row it was read from. Similarity, never an identification or a
    novelty claim.
    """

    model_config = ConfigDict(extra="forbid")

    accession: str
    name: str | None = None
    source: Literal["knownclusterblast", "reference_homology", "funbgcs_entry"]
    release: str
    release_status: Literal["final", "pre-release"]
    similarity_one_to_one: int | None = Field(default=None, ge=0, le=100)
    ref_genes_total: int | None = Field(default=None, ge=1)
    ref_genes_matched: int | None = Field(default=None, ge=0)
    label_eligible: bool | Literal["borderline"]
    #: T437 (policies 1.27.0, decision 56): the relation of the entry's organism to the genome (``R0`` to ``R5``, :mod:`taxon_relation`) and
    #: whether the entry is of the same strain or species (``non_independent``: R0-R2; the gliotoxin cluster BGC0003307 is Af293's own).
    #: ``null``: not assessed (the genome records no taxon, the entry's taxon does not resolve, a KnownClusterBlast hit, which T444 reads, or
    #: a summary written before the card): "not recorded", never inferred.
    taxon_relation: str | None = None
    non_independent: bool | None = None
    evidence_id: str


class MibigAnalogue(BaseModel):
    """A BGC's analogue across the curated reference sources (T480, T598, ``funsuite-heuristic:mibig-analogue``; absent in a summary written before T480).

    The field keeps its name, ``mibig_analogue``: it is a data-contract name, and a reader that knows MIBiG's two sources reads FunBGCs' as another ``source``.
    ``status`` is ``chosen`` (``analogue`` is the eligible hit with the highest one-to-one similarity, then the larger reference,
    then KnownClusterBlast before ``reference_homology`` before ``funbgcs_entry`` and the accession; ``alternatives`` are the other eligible hits in that
    order), ``none_eligible`` (a source ran, and no hit of any source may name the BGC) or ``not_assessed`` (no source ran in
    this run: nothing is said). ``sources`` says, for each source, whether it ran in this BGC Annotate run, ``judged`` how many hits
    of the BGC it wrote and ``eligible`` how many of them may name the BGC. ``judged_below_floor`` (T523, board decision 61) counts,
    for each source, the hits the source judged and did not write because fewer than ``mibig_entry_min_matched_genes`` (``funbgcs_entry_min_matched_genes``
    for FunBGCs) genes of the BGC were matched to the entry (only the two searches of ``reference_homology`` have any); none of them could be eligible, but they were hits, so they
    count for ``known_cluster``; ``null`` in a summary written before it (not recorded). ``known_cluster`` is ``curated_match`` for a
    chosen analogue, ``weak_similarity`` when hits were judged (written or below the floor) and none may name the BGC, and ``null``
    otherwise: ``no_reference_match`` stays the statement of ``context_ingest``'s summary, which knows whether the MIBiG search
    ran, and no status is a novelty claim. A summary written before T598 has the first two sources only (every per-source dict then has exactly
    those two keys: it loads unchanged and says nothing of FunBGCs, "not recorded", never "did not run").
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["chosen", "none_eligible", "not_assessed"]
    analogue: MibigAnalogueHit | None = None
    alternatives: list[MibigAnalogueHit] = Field(default_factory=list)
    sources: dict[str, bool]
    judged: dict[str, int]
    judged_below_floor: dict[str, int] | None = None
    eligible: dict[str, int]
    known_cluster: Literal["curated_match", "weak_similarity"] | None = None
    method: MethodLabel
    rule: str

    @model_validator(mode="after")
    def _check_analogue(self) -> MibigAnalogue:
        allowed = (set(MIBIG_ANALOGUE_SOURCES), set(MIBIG_ANALOGUE_SOURCES_BEFORE_FUNBGCS))
        for name, values in (("sources", self.sources), ("judged", self.judged), ("eligible", self.eligible)):
            if set(values) not in allowed:
                raise ValueError(f"{name} has one entry for each source: {', '.join(MIBIG_ANALOGUE_SOURCES)} (a summary written before FunBGCs: the first two)")
        if len({frozenset(self.sources), frozenset(self.judged), frozenset(self.eligible)}) != 1:
            raise ValueError("sources, judged and eligible name the same sources")
        names = tuple(self.judged)
        if any(count < 0 for count in (*self.judged.values(), *self.eligible.values())):
            raise ValueError("judged and eligible are counts")
        below = self.judged_below_floor
        if below is not None:
            if set(below) != set(names):
                raise ValueError(f"judged_below_floor has one entry for each source: {', '.join(names)}")
            if any(count < 0 for count in below.values()):
                raise ValueError("judged_below_floor is a count")
            if below["knownclusterblast"] != 0:
                raise ValueError("only the searches of reference_homology have hits below a floor on matched genes")
        if any(self.eligible[name] > self.judged[name] for name in names):
            raise ValueError("a source cannot have more eligible hits than hits judged")
        if (self.status == "chosen") != (self.analogue is not None):
            raise ValueError("a chosen analogue is the hit, and only a chosen analogue has one")
        if self.status != "chosen" and self.alternatives:
            raise ValueError("alternatives are the other eligible hits of a chosen analogue")
        if self.status == "not_assessed" and any(self.sources.values()):
            raise ValueError("not_assessed means no source ran")
        if self.status == "none_eligible" and (not any(self.sources.values()) or any(self.eligible.values())):
            raise ValueError("none_eligible means a source ran and none of its hits may name the BGC")
        if self.status == "chosen" and sum(self.eligible.values()) != 1 + len(self.alternatives):
            raise ValueError("the analogue and its alternatives are the eligible hits")
        any_hit = any(self.judged.values()) or any((self.judged_below_floor or {}).values())
        expected = {"chosen": "curated_match", "none_eligible": "weak_similarity" if any_hit else None}.get(self.status)
        if self.known_cluster != expected:
            raise ValueError(f"known_cluster is {expected!r} for this status and these counts")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("an analogue is a FunSuite rule: its method is funsuite-heuristic")
        return self


#: The labels of a curated match (T600, board decisions 56 and 68; ``funsuite-heuristic:curated-match``, ``TOOL_DEFAULTS["curated_match"]``): S1 ``same_cluster``, S2
#: ``orthologous_cluster``, S3 ``related_partial``, S4 ``weak``. A smaller number is a stronger claim.
CURATED_MATCH_LABELS = ("S1", "S2", "S3", "S4")
CURATED_MATCH_LABEL_NAMES = {"S1": "same_cluster", "S2": "orthologous_cluster", "S3": "related_partial", "S4": "weak"}
#: The two curated databases a match is judged in (the ``source`` of a ``CuratedMatchSourceRecord``).
CURATED_MATCH_SOURCES = ("mibig", "funbgcs")
#: The role of a gene of the reference cluster (``funsuite-heuristic:reference-gene-role``).
CURATED_GENE_ROLES = ("backbone", "tailoring", "transport", "regulation", "unknown")
#: What a label may claim (``CuratedMatchRecord.claim``): S1 the curated compound set (the chemistry of record, decision 68 D-C1), S2 the reference compound as a
#: ``curated_analogue`` (not claimed identical; D-C2) or, after the reversion D-C2 names, ``analog_of``; S3 ``analog_of`` (name and class); S4 nothing.
CURATED_MATCH_CLAIMS = ("curated_compound_set", "curated_analogue", "analog_of", "none")
#: How a match is worded for ``known_cluster`` (T503): S1 and S2 ``curated_match``, S3 and S4 ``weak_similarity``, a lookup that searched and found nothing
#: ``no_reference_match`` (never a novelty claim).
CURATED_MATCH_KNOWN_CLUSTER = ("curated_match", "weak_similarity", "no_reference_match")
CURATED_ENTRY_STATUSES = ("active", "retired", "pending", "not_in_table")
CURATED_NAME_AGREEMENTS = ("agree", "substring", "differ", "one_source", "no_name")


class CuratedReferenceGene(BaseModel):
    """A gene of a curated reference cluster with its role (T600, ``funsuite-heuristic:reference-gene-role``): ``reference`` its protein id (MIBiG: ``BGC0003307:AAW03299.1``;
    FunBGCs: ``PROT000626``), ``name`` the curated protein name where one exists, ``role`` the role (``unknown``: the record says nothing a rule can read), ``role_basis`` where the role
    comes from (``mibig_function``: MIBiG's own function category, ``mibig_biosynthesis``: the gene is named in a module or a terpene class, ``name_keyword``: the curated name,
    ``none``: nothing) and ``rule`` the rule or category that gave it. ``order`` is the gene's place in the entry and ``searchable`` ``false`` for a gene no search could match (its
    protein holds an internal stop): it is listed and never counted as missing."""

    model_config = ConfigDict(extra="forbid")

    reference: str
    name: str | None = None
    role: Literal["backbone", "tailoring", "transport", "regulation", "unknown"]
    role_basis: Literal["mibig_function", "mibig_biosynthesis", "name_keyword", "none"]
    rule: str | None = None
    order: int | None = None
    searchable: bool = True


class CuratedMatchTaxon(BaseModel):
    """The reference entry's organism and its relation to the genome (T437, NCBI taxids only: a name never decides): ``relation`` ``R0`` to ``R5`` or ``not_assessed``
    (``basis`` says what the two taxa share, or why it was not assessed); ``taxid`` ``null`` when the entry records none."""

    model_config = ConfigDict(extra="forbid")

    taxid: int | None = None
    name: str | None = None
    relation: str
    relation_name: str
    basis: str | None = None
    non_independent: bool | None = None


class CuratedMatchBackbone(BaseModel):
    """The backbone of a match: ``basis`` ``reference_role`` (the reference's own backbone genes, by role), ``query_core_gene`` (the reference records no backbone gene: the genes of the
    BGC the BGC Mining tools call core and a pair reaches stand in) or ``none``. ``hit`` says the backbone is matched, ``missing`` how many backbone genes of the reference no pair reaches.
    ``ripp_exempt`` (T510) says the reference is a RiPP (its MIBiG class ``ribosomal``) whose backbone no pair reached, so the check that the backbone be matched was waived (``missing`` is then 0,
    ``hit`` stays false): T479's RiPP adaptation, ``ripp_core_rule_exempt``; ``false`` also in a record written before T510."""

    model_config = ConfigDict(extra="forbid")

    basis: Literal["reference_role", "query_core_gene", "none"]
    reference_genes: int = Field(ge=0)
    matched: int = Field(ge=0)
    missing: int = Field(ge=0)
    hit: bool
    ripp_exempt: bool = False
    identity_min: float | None = Field(default=None, ge=0.0, le=1.0)
    identity_mean: float | None = Field(default=None, ge=0.0, le=1.0)


class CuratedMatchSourceRecord(BaseModel):
    """One database's account of a match (T600): the reference entry, how it was judged and the label it earns ALONE.

    ``label`` is the label this source gives, ``label_failed`` says, for S1 and S2 (and S3), which checks it missed (so a reader sees why it is not better); ``decides`` ``false`` for an entry the
    curated table does not hold as ``active`` (retired or pending: board decision 68 D-C3: such an entry corroborates and never decides, ``not_deciding_reason``). ``reference_coverage``
    is the one-to-one matched genes over the reference's genes (over the contiguous matched sub-span for a supercluster reference, ``supercluster``), ``mean_identity`` the mean identity
    of the matched pairs (0 to 1). ``missing_genes`` are the reference's genes no pair reaches, with their roles; ``query_genes_unpaired`` the BGC's genes with no pair (the "extra" genes).
    ``collinearity`` is the match's order record (T599, ``funsuite-heuristic:curated-collinearity``) where the source has positions, ``collinearity_basis`` says whose pairs made it
    (``funbgcs_pairs``, ``knownclusterblast_pairs``, ``not_available``). ``curated`` records what the curated tables say of the entry and never changes the label (D-C7: MIBiG's
    quality, completeness and locus evidence; FunBGCs' publication). ``evidence_ids`` are the BGC-level rows it was judged from.

    ``label_basis`` (T737, the user's rule of 2026-11-07, board decision 83) says which rule gave the label: ``thresholds`` (the S1 to S4 thresholds, and the value of a report written before T737)
    or ``own_strain_near_identical`` (an entry of the genome's own strain, R0 or R1, whose matched genes are near-identical: S1 whatever the coverage, the missing genes and the gene order);
    ``label_waived`` lists the S1 checks the thresholds would have failed and that rule waived (``reference_coverage``, ``tailoring_missing``, ``collinearity`` ...), ``[]`` for the thresholds.

    ``supercluster`` (T600; ``split`` since T750, the user's rule of 2026-11-07, board decision 84) is present for a FunBGCs entry that holds several clusters. ``split.state`` says what the decision did
    with it: ``part`` (the entry's genes that pair, through the BGC's genes, with the MIBiG entry ``split.mibig_entry``: judged as a reference of its own, no cap, ``supercluster.max_label`` null),
    ``remainder`` (the genes no MIBiG entry pairs, from the reference floor's number of them: capped) or ``not_split`` (the entry could not be cut along MIBiG entries: capped); ``split.reason``
    says why for the capped states. A report written before T750 has no ``split`` and was judged whole and capped.
    """

    model_config = ConfigDict(extra="forbid")

    source: Literal["mibig", "funbgcs"]
    accession: str
    entry_label: str | None = None
    release: str | None = None
    entry_status: Literal["active", "retired", "pending", "not_in_table"]
    decides: bool
    not_deciding_reason: str | None = None
    label: Literal["S1", "S2", "S3", "S4"]
    label_failed: dict[str, list[str]] = Field(default_factory=dict)
    label_basis: Literal["thresholds", "own_strain_near_identical"] = "thresholds"
    label_waived: list[str] = Field(default_factory=list)
    supercluster: dict[str, Any] | None = None
    taxon: CuratedMatchTaxon
    reference_genes: int | None = Field(default=None, ge=0)
    reference_genes_matched: int = Field(ge=0)
    reference_coverage: float | None = Field(default=None, ge=0.0, le=1.0)
    mean_identity: float | None = Field(default=None, ge=0.0, le=1.0)
    backbone: CuratedMatchBackbone
    missing_genes: list[CuratedReferenceGene] = Field(default_factory=list)
    missing_by_role: dict[str, int] = Field(default_factory=dict)
    query_genes_paired: list[str] = Field(default_factory=list)
    query_genes_unpaired: list[str] = Field(default_factory=list)
    collinearity: dict[str, Any] | None = None
    collinearity_basis: Literal["funbgcs_pairs", "knownclusterblast_pairs", "not_available"] = "not_available"
    curated: dict[str, Any] = Field(default_factory=dict)
    corroboration: list[dict[str, Any]] = Field(default_factory=list)
    t479_label_eligible: bool | Literal["borderline"] | None = None
    evidence_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_source(self) -> CuratedMatchSourceRecord:
        if self.decides != (self.entry_status == "active"):
            raise ValueError("an entry decides exactly when the curated table holds it as active (a retired or pending entry never decides)")
        if not self.decides and not self.not_deciding_reason:
            raise ValueError("an entry that does not decide says why")
        if self.label_basis == "own_strain_near_identical" and self.label != "S1":
            raise ValueError("the own-strain rule labels S1 and nothing else")
        if self.label_waived and self.label_basis != "own_strain_near_identical":
            raise ValueError("only the own-strain rule waives S1 checks")
        return self


class CuratedEvidenceItem(BaseModel):
    """One piece of curated evidence as the source records it (T601): ``method`` the source's own words (MIBiG: ``Knock-out``, ``Activity assay``, ``NMR`` ...), ``details`` its free text,
    ``references`` its references (``doi:...``, ``pubmed:...``)."""

    model_config = ConfigDict(extra="forbid")

    method: str | None = None
    details: str | None = None
    references: list[str] = Field(default_factory=list)


class CuratedBioactivity(BaseModel):
    """A bioactivity MIBiG curated for a compound (T601): ``name`` as MIBiG's list words it, ``observed`` false for a tested and absent activity."""

    model_config = ConfigDict(extra="forbid")

    name: str
    observed: bool | None = None
    references: list[str] = Field(default_factory=list)


class CuratedMatchCompound(BaseModel):
    """One compound of a record's merged compound set (T597's table, merged by InChIKey): ``key`` its ``compound_key``, ``inchikey`` its structure's key (``null``: no structure, the
    ``structure_source`` says why), ``sources`` the entries that name it (``mibig:BGC0003307``, ``mibig_retired:BGC0000361``, ``funbgcs:FBGC00058``).

    T601 (board decision 68 D-C5: every compound is a record, none is a headline): of an S1 or S2 record the entry also keeps the compound's curated facts, every field optional and
    ``null`` where the sources record none: ``synonyms``, ``smiles`` (RDKit's canonical isomeric SMILES of the structure T597 chose, ``structure_source`` says whose), ``formula`` and
    ``mass`` (RDKit's), ``structure_conflict`` and ``stereo_discrepancy`` (T597: another source's structure differs; the structure kept is shown with the disagreement, never
    resolved silently), ``reason`` (why there is no structure), ``database_ids`` (``npatlas:...``, ``pubchem:...``), ``classes``, ``bioactivities`` and ``evidence`` (the methods that
    establish the structure: NMR, mass spectrometry, X-ray ...) of the MIBiG entries that list it. An S3 record keeps names and classes only (``classes``), an S4 record stores no compound.
    """

    model_config = ConfigDict(extra="forbid")

    key: str
    name: str
    inchikey: str | None = None
    structure_source: str
    sources: list[str] = Field(default_factory=list)
    synonyms: list[str] = Field(default_factory=list)
    smiles: str | None = None
    formula: str | None = None
    mass: float | None = None
    structure_conflict: bool | None = None
    stereo_discrepancy: bool | None = None
    reason: str | None = None
    database_ids: list[str] = Field(default_factory=list)
    classes: list[str] = Field(default_factory=list)
    bioactivities: list[CuratedBioactivity] = Field(default_factory=list)
    evidence: list[CuratedEvidenceItem] = Field(default_factory=list)


class CuratedMappedGene(BaseModel):
    """A gene of the reference entry mapped to the BGC through the match's one-to-one pairs (T601): ``gene`` the entry's own id (MIBiG: the protein accession a module or a gene
    annotation names; FunBGCs: the ``PROT`` id), ``query_locus`` the BGC's gene paired with it (``null`` and ``mapped`` ``false``: ``unpaired``, no pair reaches it)."""

    model_config = ConfigDict(extra="forbid")

    gene: str
    query_locus: str | None = None
    mapped: bool
    identity: float | None = Field(default=None, ge=0.0, le=1.0)


class CuratedModuleDomain(BaseModel):
    """A domain MIBiG curated in a biosynthesis module (T601): ``kind`` the module's own key (``a_domain``, ``c_domain``, ``at_domain``, ``ks_domain``, ``modification_domain``,
    ``carrier``), ``type`` and ``subtype`` as MIBiG words them (``adenylation``, ``condensation`` ``LCL``, ``epimerase`` ...), ``gene`` the mapped gene, ``active`` ``false`` for an
    inactive domain, ``substrates`` the curated substrates of an A or AT domain (name, SMILES, proteinogenic), ``evidence`` the domain's evidence and ``references`` its own."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    type: str | None = None
    subtype: str | None = None
    gene: CuratedMappedGene | None = None
    active: bool | None = None
    substrates: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[CuratedEvidenceItem] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)


class CuratedModule(BaseModel):
    """A biosynthesis module of a MIBiG entry (T601): ``name``, ``type`` (``nrps-type1``, ``pks-modular`` ...), ``active``, the genes it spans (each mapped to the BGC) and its domains in
    the order MIBiG writes them."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    type: str | None = None
    active: bool | None = None
    genes: list[CuratedMappedGene] = Field(default_factory=list)
    domains: list[CuratedModuleDomain] = Field(default_factory=list)


class CuratedBiosynthesis(BaseModel):
    """The biosynthesis section of the MIBiG entry of a record (T601, S1 and S2; S3 keeps ``classes`` only): ``classes`` as MIBiG writes them, ``modules``, ``paths``
    (``steps``, ``products``, ``references`` as written) and ``entry`` the MIBiG accession it is read from."""

    model_config = ConfigDict(extra="forbid")

    entry: str
    classes: list[dict[str, Any]] = Field(default_factory=list)
    modules: list[CuratedModule] = Field(default_factory=list)
    paths: list[dict[str, Any]] = Field(default_factory=list)


class CuratedGeneFunction(BaseModel):
    """What a source records of one gene of the reference entry that the match pairs with a gene of the BGC (T601): MIBiG's function category and its evidence, or the FunBGCs curated
    protein name. ``scope`` is always ``reference_gene``: it is a fact about the reference's gene, never a function of the BGC's gene (the gene-level use is T605, which decides it)."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["mibig", "funbgcs"]
    accession: str
    gene: CuratedMappedGene
    name: str | None = None
    product: str | None = None
    functions: list[str] = Field(default_factory=list)
    evidence: list[CuratedEvidenceItem] = Field(default_factory=list)
    scope: Literal["reference_gene"] = "reference_gene"


class CuratedLocusEvidence(BaseModel):
    """The evidence that one locus of a MIBiG entry makes the compound (T601): the nucleotide record (``accession``), the span in it (1-based inclusive, ``null``: the whole record) and the
    methods. Most fungal loci record none: a curation gap, never a veto (D-C7)."""

    model_config = ConfigDict(extra="forbid")

    accession: str
    start: int | None = None
    end: int | None = None
    evidence: list[CuratedEvidenceItem] = Field(default_factory=list)


class CuratedSourceFacts(BaseModel):
    """What a curated source says of the entry behind a record, for citation (T601): ``source``, ``accession``, ``version``, ``status`` and ``retirement_reasons``, the ``organism`` and
    ``taxid``, the ``locus_evidence`` (MIBiG), ``references`` (MIBiG: every ``doi:`` and ``pubmed:`` the entry cites, de-duplicated; FunBGCs: the primary reference) and the ``url``
    of the entry. ``quality`` and ``completeness`` are MIBiG's own words, recorded and never used (D-C7)."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["mibig", "funbgcs"]
    accession: str
    version: str | None = None
    status: str
    retirement_reasons: list[str] = Field(default_factory=list)
    organism: str | None = None
    taxid: int | None = None
    quality: str | None = None
    completeness: str | None = None
    locus_evidence: list[CuratedLocusEvidence] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    pmid: str | None = None
    doi: str | None = None
    url: str | None = None


class CuratedMatchFacts(BaseModel):
    """Every curated fact a record's entries hold beyond the compounds (T601, board decision 68 D-C5; pack 2026-10-30): retrieved from the installed curated tables and stored, never
    searched for and never invented. ``level`` is ``full`` (S1, S2) or ``names_classes`` (S3: the compounds' names and classes and MIBiG's classes, nothing else); an S4 record has no
    ``facts``. ``method`` is ``funsuite-heuristic:curated-facts`` (a retrieval by accession, not an upstream tool's answer)."""

    model_config = ConfigDict(extra="forbid")

    level: Literal["full", "names_classes"]
    biosynthesis: CuratedBiosynthesis | None = None
    gene_functions: list[CuratedGeneFunction] = Field(default_factory=list)
    source_facts: list[CuratedSourceFacts] = Field(default_factory=list)
    method: MethodLabel

    @model_validator(mode="after")
    def _check_facts(self) -> CuratedMatchFacts:
        if self.level != "full" and self.gene_functions:
            raise ValueError("only a full record stores gene functions")
        if self.level != "full" and self.biosynthesis is not None and (self.biosynthesis.modules or self.biosynthesis.paths):
            raise ValueError("only a full record stores modules and paths")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("curated facts are a FunSuite retrieval: its method is funsuite-heuristic")
        return self


class CuratedMatchRecord(BaseModel):
    """ONE consolidated record of a locus (T600): the MIBiG entry and the FunBGCs entry the crosswalk puts at the same locus are one record, never two votes (the databases share
    literature and f-BGM was trained on FunBGCs).

    ``label`` is the better of the DECIDING sources' labels (``source_labels`` keeps both: ``null`` for a source the locus has no entry in), ``label_name`` its name, ``label_source`` the
    source(s) that gave it (``both`` when the two agree). ``claim`` is what the label may claim and ``propagates`` the list of what a later step may take from it (``compound_set``,
    ``name``, ``class``, ``analog_of``, ``curated_analogue``); ``flags`` the notes that change no label (``compound_name_disagreement``, ``supercluster_reference``,
    ``supercluster_part`` (T750), ``non_independent``, ``collinearity_low``, ``taxon_not_assessed``, ``retired_entry_listed`` ...). ``compounds`` is the merged compound set of the entries, ``name_agreement`` how the
    sources' compound names compare (``agree``, ``substring``, ``differ``). ``crosswalk`` is the crosswalk row that joined the two entries (``null`` when the locus has one source).
    ``rule_version`` is ``TOOL_DEFAULTS["curated_match"]["rule_version"]``, ``roles_version`` the gene-role table's. ``label_basis`` (T737) is the rule that gave the label:
    ``thresholds`` when any source that gave it did so by the S1 to S4 thresholds, else ``own_strain_near_identical`` (every such source is an entry of the genome's own strain with near-identical
    matched genes; the source records say what each waived). A report written before T737 has ``thresholds``.
    """

    model_config = ConfigDict(extra="forbid")

    record_id: str
    mibig: str | None = None
    funbgcs: str | None = None
    crosswalk: dict[str, Any] | None = None
    label: Literal["S1", "S2", "S3", "S4"]
    label_name: Literal["same_cluster", "orthologous_cluster", "related_partial", "weak"]
    label_source: Literal["mibig", "funbgcs", "both", "none"]
    label_basis: Literal["thresholds", "own_strain_near_identical"] = "thresholds"
    source_labels: dict[str, str | None]
    deciding_sources: list[str] = Field(default_factory=list)
    claim: Literal["curated_compound_set", "curated_analogue", "analog_of", "none"]
    propagates: list[str] = Field(default_factory=list)
    source_records: list[CuratedMatchSourceRecord]
    compounds: list[CuratedMatchCompound] = Field(default_factory=list)
    facts: CuratedMatchFacts | None = None
    detail: Literal["full", "summary"] = "full"
    name_agreement: Literal["agree", "substring", "differ", "one_source", "no_name"] = "no_name"
    flags: list[str] = Field(default_factory=list)
    non_independent: bool | None = None
    rule_version: str
    roles_version: str
    method: MethodLabel

    @model_validator(mode="after")
    def _check_record(self) -> CuratedMatchRecord:
        if CURATED_MATCH_LABEL_NAMES[self.label] != self.label_name:
            raise ValueError("label_name is the name of the label")
        if self.label_basis == "own_strain_near_identical" and self.label != "S1":
            raise ValueError("the own-strain rule labels S1 and nothing else")
        if set(self.source_labels) != set(CURATED_MATCH_SOURCES):
            raise ValueError(f"source_labels has one entry for each source: {', '.join(CURATED_MATCH_SOURCES)}")
        if not self.source_records:
            raise ValueError("a record has at least one source record")
        if self.label == "S4" and (self.compounds or self.facts is not None):
            raise ValueError("an S4 record stores no compound and no curated fact")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("a curated match is a FunSuite rule: its method is funsuite-heuristic")
        return self


class CuratedMatchBrief(BaseModel):
    """A record of a BGC in brief (T600): what the BGC's summary lists besides its best record (the full record is the BGC-level row ``curated_match:<record_id>``)."""

    model_config = ConfigDict(extra="forbid")

    record_id: str
    mibig: str | None = None
    funbgcs: str | None = None
    label: Literal["S1", "S2", "S3", "S4"]
    reference_coverage: float | None = Field(default=None, ge=0.0, le=1.0)
    names: list[str] = Field(default_factory=list)
    evidence_id: str | None = None


class CuratedMatchLookup(BaseModel):
    """Whether the curated match was looked up for a BGC (T600, decision 52): ``searched`` (the annotator ran and at least one of its inputs, the MIBiG or the FunBGCs entry rows
    of ``reference_homology``, was made in the run) or ``not_searched`` with the recorded ``reason``: a BGC that was not searched has NO statement about curated matches, which is
    never ``no_reference_match``. ``inputs`` says which inputs ran (``mibig``: ``mibig_entry_similarity``; ``funbgcs``: ``funbgcs_entry_similarity``; ``knownclusterblast``:
    the ``mibig_hit`` rows kept for corroboration and collinearity), ``entries_judged`` how many (BGC, entry) rows were judged and ``entries_below_floor`` how many hits the two entry
    searches judged and left below their floor on matched genes (they are hits, so they count for ``weak_similarity``)."""

    model_config = ConfigDict(extra="forbid")

    state: Literal["searched", "not_searched"]
    reason: str
    inputs: dict[str, bool] = Field(default_factory=dict)
    entries_judged: int = Field(default=0, ge=0)
    entries_below_floor: int = Field(default=0, ge=0)


class CuratedMatch(BaseModel):
    """A BGC's curated match (T600, ``funsuite-heuristic:curated-match``; absent in a summary written before it, which says nothing).

    ``label`` is the best record's label (``null``: the BGC was searched and no entry paired two of its genes with a gene of the entry), ``best`` the best record whole, ``others`` the
    BGC's other records in brief (best first), ``records_by_label`` every record counted by label (the rows list every S1 to S3 record and the best ``s4_listed_max`` S4 ones;
    ``weak_not_listed`` counts the S4 records left out of the rows). ``known_cluster`` follows the label (T503): S1 and S2 ``curated_match``, S3 and S4 ``weak_similarity`` (a hit that
    may not name the BGC), no record and no hit ``no_reference_match`` (only for a BGC that was searched; never a novelty claim). Similarity and a label of what it may claim, never an
    identification.
    """

    model_config = ConfigDict(extra="forbid")

    label: Literal["S1", "S2", "S3", "S4"] | None = None
    label_name: Literal["same_cluster", "orthologous_cluster", "related_partial", "weak"] | None = None
    known_cluster: Literal["curated_match", "weak_similarity", "no_reference_match"] | None = None
    best: CuratedMatchRecord | None = None
    best_evidence_id: str | None = None
    others: list[CuratedMatchBrief] = Field(default_factory=list)
    records_by_label: dict[str, int] = Field(default_factory=dict)
    weak_not_listed: int = Field(default=0, ge=0)
    rule_version: str
    method: MethodLabel

    @model_validator(mode="after")
    def _check_match(self) -> CuratedMatch:
        if (self.label is None) != (self.best is None):
            raise ValueError("a BGC has a label exactly when it has a best record")
        if self.label is not None:
            if CURATED_MATCH_LABEL_NAMES[self.label] != self.label_name:
                raise ValueError("label_name is the name of the label")
            if self.best is not None and self.best.label != self.label:
                raise ValueError("the label is the best record's")
        elif self.label_name is not None:
            raise ValueError("no label, no label name")
        if self.known_cluster == "curated_match" and self.label not in ("S1", "S2"):
            raise ValueError("curated_match is for S1 and S2")
        if self.label in ("S1", "S2") and self.known_cluster != "curated_match":
            raise ValueError("S1 and S2 are a curated_match")
        if self.label in ("S3", "S4") and self.known_cluster != "weak_similarity":
            raise ValueError("S3 and S4 are weak_similarity")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("a curated match is a FunSuite rule: its method is funsuite-heuristic")
        return self


#: How a predicted BGC lies in the Starship element (T685): wholly inside it, or overlapping it.
StarshipContainment = Literal["contained", "partial"]


class BgcStarshipCargo(BaseModel):
    """Where a predicted BGC lies in the Starship element it is on (T686 reads T685's ``starship_cargo_bgc`` row): ``BgcAnnotationSummary.starship_cargo``.

    A POSITION and nothing else, so the BGC page can state it: it changes no class, tier, detector or role of the BGC, and says nothing about how the cluster arrived or what it does
    (``docs/bgc_annotate.md`` §13.10, §32.8). ``element`` is Starbase's accession from the input's ``##Starbase-Data##`` comment, else the input record (``element_source``);
    ``family`` is the comment's family (``null`` without it; starfish's captain profile is never written as the element's family). ``containment`` is ``contained`` (all of the
    BGC's envelope lies in the element) or ``partial`` with ``overlap_fraction``; it is reported and never rounded to "inside". Only a BGC a detector called has one (T823: a Starship no detector called
    has no BGC). ``assembly_accession`` is the sequence analysed (``assembly_accession_basis`` ``input_record``; the
    assembly a Starship was cut from is Starbase's ``host_assembly``, not analysed). ``evidence_id`` is the BGC-level row, in ``context_rows``.
    """

    model_config = ConfigDict(extra="ignore")

    element: str
    family: str | None = None
    element_source: str | None = None
    containment: StarshipContainment
    overlap_fraction: float | None = Field(default=None, ge=0.0, le=1.0)
    assembly_accession: str | None = None
    assembly_accession_basis: str | None = None
    evidence_id: str
    rule_version: str | None = None
    method: MethodLabel

    @model_validator(mode="after")
    def _check_cargo(self) -> BgcStarshipCargo:
        if not self.element:
            raise ValueError("a BGC's cargo position names its element")
        if not EVIDENCE_ID_PATTERN.match(self.evidence_id):
            raise ValueError("evidence_id is the id of the BGC-level starship_cargo_bgc row")
        if self.containment == "partial" and self.overlap_fraction is None:
            raise ValueError("a partial containment records the overlapping fraction (reported, never rounded to inside)")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("a cargo position is a FunSuite rule: its method is funsuite-heuristic")
        return self


class BgcAnnotationSummary(BaseModel):
    """The summary of one BGC that reconciliation (T279) decided: ``ConsolidatedBGC.annotation`` (spec §2.2).

    ``locus_tags`` are the BGC's genes (``ConsolidatedBGC.genes``, in their order); ``role_counts`` and
    ``level_counts`` count them by role and by level, every key present (``0`` for none); ``tailoring_profile``
    counts the genes of role ``tailoring`` by their protein class; ``tf_families`` and ``tc_families`` are the TF
    families and transporter TC families of its genes. ``integrity_fraction`` is the genes ``competent`` over the
    genes assessed (``competent``, ``degraded``, ``truncated_model``), ``null`` when none was assessed;
    ``unknown_fraction`` is the genes ``unknown`` or ``unknown_conserved`` over all its genes, ``null`` for a BGC
    with no gene. ``context_rows`` holds the BGC-level evidence rows (§3.2) by evidence id, and ``nearest_captain``
    is the BGC's ``mobilome.nearest_captain`` as the consolidation recorded it (read, never recomputed; decision 36).
    ``tools_run`` lists the annotators that searched the BGC or any of its genes, as ``GeneAnnotation.tools_run``
    does for a gene: ``[]`` when the run ran no annotator. ``mibig_analogue`` (T480) is the BGC's MIBiG analogue across
    KnownClusterBlast and the fungal entries of MIBiG 5.0rc1 (:class:`MibigAnalogue`); ``null`` in a summary written before it,
    which says nothing. ``curated_match_lookup`` and ``curated_match`` (T600) are whether the curated match was looked up for the BGC and its result, S1 to S4
    (:class:`CuratedMatchLookup`, :class:`CuratedMatch`); the analogue above is unchanged beside them. ``starship_cargo`` (T686, T685's row) is where the BGC lies in its Starship
    element, a position that changes no class, tier, detector or role (:class:`BgcStarshipCargo`); ``null`` when there is no row, never "not cargo".
    """

    model_config = ConfigDict(extra="forbid")

    bgc_id: str
    locus_tags: list[str] = Field(default_factory=list)
    role_counts: dict[AnnotationRole, int]
    level_counts: dict[EvidenceLevel, int]
    #: T437 (policies 1.27.0): ``level_counts`` of the genes' ``level_independent`` (the levels without the same-strain and same-species
    #: donors), every key present; ``null`` when any gene of the BGC has no ``level_independent`` (not assessed, or a report from before the card).
    level_counts_independent: dict[EvidenceLevel, int] | None = None
    tailoring_profile: dict[str, int] = Field(default_factory=dict)
    tf_families: list[str] = Field(default_factory=list)
    tc_families: list[str] = Field(default_factory=list)
    integrity_fraction: float | None = Field(default=None, ge=0.0, le=1.0)
    unknown_fraction: float | None = Field(default=None, ge=0.0, le=1.0)
    context_rows: dict[str, AnnotationEvidence] = Field(default_factory=dict)
    nearest_captain: CaptainProximity | None = None
    tools_run: list[str] = Field(default_factory=list)
    mibig_analogue: MibigAnalogue | None = None
    #: T600: whether the curated match was looked up for this BGC (decision 52) and the BGC's curated match (S1 to S4, one consolidated record per locus).
    #: ``null`` in a summary written before the card: nothing is said, never "not searched" and never "no match".
    curated_match_lookup: CuratedMatchLookup | None = None
    curated_match: CuratedMatch | None = None
    #: T686 (decision 79, T685's ``starship_cargo_bgc`` row): where the BGC lies in its Starship element (:class:`BgcStarshipCargo`), a position that changes no class, tier,
    #: detector or role. ``null``: no row (a genome input is not assessable; a BGC the element does not overlap) or a summary written before the card: never "not cargo".
    starship_cargo: BgcStarshipCargo | None = None
    #: T694 (policies 1.37.0, decision 79): the BGC's resistance-candidate block (:class:`BgcResistanceCandidates`, policy P6): the genes that pass the two-allele test with their copy counts and boundary
    #: distance and, where the curated panel matched, the documented target family. A statement about the cluster that sets no role. ``null``: not recorded (a summary written before the card, or
    #: ``self_resistance`` did not run), never "no candidate".
    resistance_candidates: BgcResistanceCandidates | None = None
    #: T831: what LOCALIZER found among the BGC's genes (:class:`BgcHostLocalization`): the secreted proteins that would reach a compartment of the HOST PLANT cell. A statement about
    #: proteins inside a plant cell that sets no role, class, tier or level, and that no policy reads. ``null``: not recorded (a summary written before the card, or
    #: ``host_localization`` did not run, which under a host context that is not ``plant`` or ``both`` is every run), never "nothing is targeted".
    host_localization: BgcHostLocalization | None = None
    method: MethodLabel

    @field_validator("role_counts", mode="before")
    @classmethod
    def _older_role_counts(cls, counts: Any) -> Any:
        """A summary written before T826 has no key for the seven roles it added: they read as 0 (roles are only added, so no gene of that report has one)."""
        if isinstance(counts, dict) and any(role in counts for role in ANNOTATION_ROLES) and not set(ROLES_ADDED_LATER) & set(counts):
            return {**counts, **dict.fromkeys(ROLES_ADDED_LATER, 0)}
        return counts

    @model_validator(mode="after")
    def _check_bgc(self) -> BgcAnnotationSummary:
        if not self.bgc_id:
            raise ValueError("a BGC summary needs its bgc_id")
        if any(not tag for tag in self.locus_tags) or len(self.locus_tags) != len(set(self.locus_tags)):
            raise ValueError("locus_tags lists each gene of the BGC once")
        for name, counts, keys in (
            ("role_counts", self.role_counts, ANNOTATION_ROLES),
            ("level_counts", self.level_counts, EVIDENCE_LEVELS),
        ):
            if set(counts) != set(keys):
                raise ValueError(f"{name} has every key, 0 for none")
            if any(count < 0 for count in counts.values()) or sum(counts.values()) != len(self.locus_tags):
                raise ValueError(f"{name} counts each gene of the BGC once")
        independent = self.level_counts_independent
        if independent is not None and (
            set(independent) != set(EVIDENCE_LEVELS)
            or any(count < 0 for count in independent.values())
            or sum(independent.values()) != len(self.locus_tags)
        ):
            raise ValueError("level_counts_independent has every key and counts each gene of the BGC once")
        if any(count < 1 for count in self.tailoring_profile.values()):
            raise ValueError("tailoring_profile counts the classes present (each at least 1)")
        if sum(self.tailoring_profile.values()) > self.role_counts["tailoring"]:
            raise ValueError("tailoring_profile counts genes of role tailoring only")
        _require_ids(self.tf_families, "tf_families")
        _require_ids(self.tc_families, "tc_families")
        unknown = self.role_counts["unknown"] + self.role_counts["unknown_conserved"]
        expected_unknown = unknown / len(self.locus_tags) if self.locus_tags else None
        if self.unknown_fraction != expected_unknown:
            raise ValueError(f"unknown_fraction is (unknown + unknown_conserved) / genes: {expected_unknown}")
        for key, row in self.context_rows.items():
            if key != row.evidence_id or row.scope != SCOPE_BGC or row.bgc_id != self.bgc_id:
                raise ValueError("context_rows holds this BGC's own BGC-level rows, each under its evidence_id")
        _require_annotators(self.tools_run, "tools_run")
        if self.starship_cargo is not None and self.context_rows and self.starship_cargo.evidence_id not in self.context_rows:
            raise ValueError("starship_cargo names a BGC-level row of this BGC: its evidence_id is among the context_rows")
        if self.curated_match is not None and (self.curated_match_lookup is None or self.curated_match_lookup.state != "searched"):
            raise ValueError("a curated match is the result of a lookup that searched: a BGC that was not searched has no statement about curated matches")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("a BGC summary is reconciliation's, a FunSuite rule: its method is funsuite-heuristic")
        return self


#: The fields of a BGC's summary that the dataset the web loads (``GET /api/results``, ``merge_step_reports``) does NOT
#: carry (T350, decision 42): the BGC-level evidence rows were 70 % of the NC_007199.1 dataset (1.24 of 1.78 MB) and, by
#: proportion, about 9 MB of a whole genome's. The report (``bgc_annotate/bgc_annotate.json``) keeps them, the server gives
#: one BGC's through ``GET /api/results/annotation-context?sample=<s>&bgc=<id>`` (``server/annotation_rows.py``) and a
#: web job's write of the merged dataset into ``consolidated/fungi_bgc_consolidated.json`` leaves them out too. A
#: ``BgcAnnotationSummary`` loaded from such a dataset therefore has ``context_rows == {}``, which there means "not carried",
#: never "recorded none" (nothing reads them from that file). ``web/src/types/bgc.ts`` types the dataset's block as
#: ``Omit<BgcAnnotationSummary, ...these>``; ``dataIngestion.test.mjs`` keeps the two equal.
BGC_ANNOTATION_NOT_IN_DATASET = frozenset({"context_rows"})


class BgcContextRows(BaseModel):
    """The body of ``GET /api/results/annotation-context?sample=<sample>&bgc=<bgc id>`` (T350, ``server/annotation_rows.py``).

    One BGC's BGC-level evidence rows, read from the sample's ``bgc_annotate/bgc_annotate.json`` (``source``, relative to the
    sample's results tree): ``context_rows`` is the summary's own, by evidence id and in the report's order, and ``count``
    its length. ``sample`` is the results directory the server answered for, which is not always the report's ``sample_id``
    (a copied or renamed tree, T122).
    """

    model_config = ConfigDict(extra="forbid")

    sample: str
    bgc_id: str
    count: int = Field(ge=0)
    context_rows: dict[str, AnnotationEvidence]
    source: str

    @model_validator(mode="after")
    def _check_count(self) -> BgcContextRows:
        if self.count != len(self.context_rows):
            raise ValueError("count is the number of context_rows")
        return self


#: The ``bgc`` a request names to ask for the rows behind the genes no BGC lists (T614: with Gene Prediction BGC Annotate annotates every protein Gene Prediction kept, and those genes
#: have no BGC): ``GET /api/results/annotation-evidence?sample=<s>&bgc=outside-bgcs`` (``server/annotation_rows.py``). A reserved key, never an id a BGC can have (ids are
#: ``BGC_<number>...``); ``web/src/utils/annotationRecord.ts`` ``OUTSIDE_BGCS_ID`` is the same string.
OUTSIDE_BGCS_KEY = "outside-bgcs"


class BgcGeneEvidenceRows(BaseModel):
    """The body of ``GET /api/results/annotation-evidence?sample=<sample>&bgc=<bgc id>`` (T352, ``server/annotation_rows.py``).

    The gene evidence rows behind the summaries of one BGC's genes, read from the sample's evidence tables
    (``bgc_annotate/evidence/<annotator>.tsv``, ``tables`` lists those read, relative to the sample's results tree):
    ``gene_rows`` is, for each gene of the BGC that has a row, its rows by ``evidence_id``. A gene's rows are the ones its
    summary cites (``GeneAnnotation.evidence_ids``, which holds the ids of its flags and conflicts too) that the tables hold
    for the gene, in the order the summary lists them; the annotators' other rows for the gene are in the tables and not here, which
    is what keeps the body to the rows a page can show (NC_007199.1: 223 rows, 0.30 MB, for the largest of 9 BGCs, against
    3,524 rows, 5.0 MB, for every row of its genes). An id the summary cites that the tables hold no row for is left out,
    not invented: the page lists it as not found. ``count`` is the number of rows in all. ``sample`` is the results
    directory the server answered for, which is not always the report's ``sample_id`` (a copied or renamed tree, T122).
    With ``bgc_id`` :data:`OUTSIDE_BGCS_KEY` (T614) the rows are those of the genes no BGC lists: each row's ``bgc_ids`` is empty.
    """

    model_config = ConfigDict(extra="forbid")

    sample: str
    bgc_id: str
    count: int = Field(ge=0)
    gene_rows: dict[str, dict[str, AnnotationEvidence]]
    tables: list[str]

    @model_validator(mode="after")
    def _check_gene_rows(self) -> BgcGeneEvidenceRows:
        total = 0
        for locus_tag, rows in self.gene_rows.items():
            if not rows:
                raise ValueError("gene_rows lists a gene only when it has a row")
            for key, row in rows.items():
                lists_the_scope = (not row.bgc_ids) if self.bgc_id == OUTSIDE_BGCS_KEY else (self.bgc_id in row.bgc_ids)
                if key != row.evidence_id or row.scope != SCOPE_GENE or row.locus_tag != locus_tag or not lists_the_scope:
                    raise ValueError("gene_rows holds this BGC's genes' own gene rows, each under its evidence_id and its locus_tag")
            total += len(rows)
        if self.count != total:
            raise ValueError("count is the number of rows in gene_rows")
        return self


class AnnotationExportFile(BaseModel):
    """One flat export in the listing of ``GET /api/results/annotation-exports`` (T368): its ``name`` in
    ``bgc_annotate/exports/``, what it is (``kind``) and its size in bytes."""

    model_config = ConfigDict(extra="forbid")

    name: str
    kind: Literal["bgc_table", "gff3", "gene_table", "compound_table"]
    size_bytes: int = Field(ge=0)


class AnnotationExportGenbank(BaseModel):
    """One per-BGC GenBank in the listing of ``GET /api/results/annotation-exports`` (T368): ``name`` is
    ``clusters/<bgc_id>.gbk`` under ``bgc_annotate/exports/`` and ``bgc_id`` the consolidated id it was cut for."""

    model_config = ConfigDict(extra="forbid")

    name: str
    bgc_id: str
    size_bytes: int = Field(ge=0)


class AnnotationExports(BaseModel):
    """The body of ``GET /api/results/annotation-exports?sample=<sample>`` (T368, board decision 51; ``server/annotation_exports.py``).

    BGC Annotate's exports of the summaries in the flat formats of the consolidation, which are the outputs that carry them
    (``consolidated/`` stays as BGC Mining wrote it): ``files`` the BGC table, the GFF3 and the gene table that the directory
    holds, ``genbank`` one GenBank per BGC, ``archive`` the name that asks for all of them in one ZIP. ``dir`` is the
    exports directory relative to the sample's results tree and ``sample`` the results directory the server answered for. The
    listing is read from the directory, never from the report: a file is listed because it is there.
    """

    model_config = ConfigDict(extra="forbid")

    sample: str
    dir: str
    files: list[AnnotationExportFile]
    genbank: list[AnnotationExportGenbank]
    archive: str


class GenePredictionFile(BaseModel):
    """One file of Gene Prediction the web offers as a download (``GenePredictionFiles.files``, T553): the role (``genbank``, ``gff3``, ``proteins``, ``rejected`` or
    ``report``), the file's name as the sample's tree holds it, what it is (``kind``, the words of the page) and its size."""

    model_config = ConfigDict(extra="forbid")

    role: str
    name: str
    kind: str
    size_bytes: int = Field(ge=0)


class GenePredictionFiles(BaseModel):
    """The body of ``GET /api/results/gene-prediction-files?sample=<sample>`` (T553; ``server/gene_prediction_files.py``): the files of the sample's
    ``gene_prediction/`` directory that the allow-list names and that are there, in a fixed order. ``dir`` is the directory relative to the sample's
    results tree and ``sample`` the results directory the server answered for. The listing is read from the directory, never from the report: a file is
    listed because it is there. The file is asked for by its role."""

    model_config = ConfigDict(extra="forbid")

    sample: str
    dir: str
    files: list[GenePredictionFile]


# The BGC Annotate summaries in the flat exports (T280, docs/data_dictionary.md §8.K). A gene's summary is the attribute
# of its ``CDS`` line in the GFF3 and the qualifier of its CDS in the GenBank, under the same names; a BGC's summary is
# a column of the BGC table (TSV). Every value is the report's, as text, and only the ones it records: a gene with no
# summary, or a value the summary does not hold (no class, integrity not assessed by the annotator), writes nothing.

#: The names of a gene's virulence axis in the GFF3 (``CDS`` line), the GenBank (CDS qualifier) and the final output (T686, P19), in this order; the gene table's columns are the same
#: names without ``fs_`` (``virulence_association`` ...). A value the block does not hold writes nothing: an axis that was not assessed is never written as ``none``.
VIRULENCE_GENE_EXPORT_FIELDS = (
    "fs_virulence_association",
    "fs_virulence_level",
    "fs_virulence_evidence_kinds",
    "fs_effector_candidate",
    "fs_predicted_virulence_role",
)
#: The names of a gene's resistance-track record in the GFF3 (``CDS`` line), the GenBank (CDS qualifier) and the final output (T694, policy P6), in this order; the gene table's columns are the same names
#: without ``fs_`` (``self_resistance_candidate``, ``busco_model``, ``target_family``). ``fs_self_resistance_candidate`` is ``true`` (a candidate: R2), ``false`` (a co-located single-copy gene) or
#: ``not_assessable`` (the test is undefined for the input: undefined is not negative); a gene with no record writes nothing, never ``false``.
RESISTANCE_GENE_EXPORT_FIELDS = (
    "fs_self_resistance_candidate",
    "fs_busco_model",
    "fs_target_family",
)
#: What ``fs_self_resistance_candidate`` says when the test could not be made for the gene's input.
SELF_RESISTANCE_NOT_ASSESSABLE = "not_assessable"
#: The names of a gene's host-localization record in the GFF3 (``CDS`` line), the GenBank (CDS qualifier) and the final output (T831), in this order; the gene table's columns are the same
#: names without ``fs_`` (``host_localization``, ``host_localization_window``). ``fs_host_localization`` names the compartments of the HOST PLANT cell LOCALIZER called, with each transit
#: peptide's probability (``chloroplast(0.999);nucleus``), or :data:`HOST_LOCALIZATION_NONE` when it was asked and called none, or :data:`HOST_LOCALIZATION_NOT_ASSESSED` when it was not
#: asked; a gene with no record writes nothing, never "none". ``fs_host_localization_window`` is the transit peptide's 1-based window in the full protein.
HOST_LOCALIZATION_GENE_EXPORT_FIELDS = (
    "fs_host_localization",
    "fs_host_localization_window",
)
#: What ``fs_host_localization`` says for a gene LOCALIZER was asked about and called no compartment for (a result), and for one it was not asked about (undefined is not negative).
HOST_LOCALIZATION_NONE = "none"
HOST_LOCALIZATION_NOT_ASSESSED = "not_assessed"
#: How several compartments of one gene are written in an export: the ids in the order chloroplast, mitochondrion, nucleus, semicolon separated, as the other lists of those tables are.
HOST_LOCALIZATION_SEPARATOR = ";"


def host_localization_text(annotation: HostLocalizationAnnotation | None) -> str:
    """The compartments of a gene's host-localization block as one export value (T831).

    ``chloroplast(0.999)`` for a transit peptide with its probability, ``nucleus`` for an NLS (LOCALIZER prints no probability for
    it), several joined by ``;`` in the recorded order; :data:`HOST_LOCALIZATION_NONE` when LOCALIZER was asked and called none and
    :data:`HOST_LOCALIZATION_NOT_ASSESSED` when it was not asked; ``""`` for a gene with no block, which writes no value at all.
    """
    if annotation is None:
        return ""
    if annotation.status != "assessed":
        return HOST_LOCALIZATION_NOT_ASSESSED
    if not annotation.calls:
        return HOST_LOCALIZATION_NONE
    parts = [call.compartment if call.probability is None else f"{call.compartment}({call.probability})" for call in annotation.calls]
    return HOST_LOCALIZATION_SEPARATOR.join(parts)


def host_localization_window_text(annotation: HostLocalizationAnnotation | None) -> str:
    """The transit-peptide windows of a gene's block, 1-based in the full protein (``chloroplast:62-130``), semicolon separated.

    The nucleus has no window (LOCALIZER names NLS motifs for it), so it is left out; ``""`` when there is none to write.
    """
    if annotation is None or annotation.status != "assessed":
        return ""
    parts = [f"{call.compartment}:{call.start}-{call.end}" for call in annotation.calls if call.start is not None and call.end is not None]
    return HOST_LOCALIZATION_SEPARATOR.join(parts)
#: How the CAZy families of a gene are written in an export (T811): the ids in the recorded order, comma separated (``GH55,CBM50``). The gene table, the annotated and the final
#: ``genes.tsv`` use it too, so the one value reads the same in every file; ``;`` stays the separator of the other lists of those tables.
CAZY_FAMILIES_SEPARATOR = ","


def cazy_families_text(families: Sequence[str] | None) -> str:
    """The CAZy families of a gene as one export value (T811): ``GeneAnnotation.cazy_families`` in the recorded order (catalytic families first, then the carbohydrate-binding modules),
    comma separated; ``""`` for ``[]`` (assessed, none) and for ``None`` (not assessed, or a report written before T810): an export writes no value for either."""
    return CAZY_FAMILIES_SEPARATOR.join(families or ())


#: The names of a gene's summary in the GFF3 (``CDS`` line) and the GenBank (CDS qualifier), in this order.
GENE_ANNOTATION_EXPORT_FIELDS = (
    "fs_role",
    "fs_class",
    "fs_subclass",
    "fs_cazy_families",
    "fs_level",
    "fs_level_independent",
    "fs_integrity",
    "fs_integrity_kind",
    "fs_integrity_source",
    "fs_ec",
    "fs_ec_support",
    *VIRULENCE_GENE_EXPORT_FIELDS,
    *RESISTANCE_GENE_EXPORT_FIELDS,
    *HOST_LOCALIZATION_GENE_EXPORT_FIELDS,
    "fs_method",
)
#: What starts the ``Note`` (GFF3) / ``/note`` (GenBank) that carries a gene's template summary.
GENE_ANNOTATION_NOTE_PREFIX = "BGC Annotate: "
#: The columns of a BGC's Starship cargo position in the BGC table (T686, from T685's ``starship_cargo_bgc`` row): the element's id and family and how the BGC lies in it (``contained`` or ``partial``).
#: A position, never a detection or a function; empty for a BGC with no row (a genome input is not assessable).
BGC_STARSHIP_EXPORT_FIELDS = ("starship_element", "starship_family", "starship_containment")
#: The same facts as attributes of a BGC's ``gene_cluster`` line in the annotated GFF3 (the attribute, the column it is read from).
BGC_STARSHIP_GFF3_FIELDS = tuple((name, name) for name in BGC_STARSHIP_EXPORT_FIELDS)
#: The columns of a BGC's resistance-candidate block in the BGC table (T694, policy P6): whether the two-allele test could be made (``assessed`` or ``not_assessable``: undefined is not negative; empty =
#: not recorded), the number of candidate genes and their locus tags (``;``-joined; empty when none). A statement about the cluster that sets no role.
BGC_RESISTANCE_EXPORT_FIELDS = ("resistance_candidate_state", "resistance_candidate_count", "resistance_candidate_genes")
#: The same facts as attributes of a BGC's ``gene_cluster`` line in the annotated GFF3.
BGC_RESISTANCE_GFF3_FIELDS = tuple((name, name) for name in BGC_RESISTANCE_EXPORT_FIELDS)
#: The columns of a BGC's host-localization block in the BGC table, the final output and the GFF3 (T831): the secreted proteins of the
#: cluster LOCALIZER was asked about, the compartments of the HOST PLANT cell it called with the genes counted per compartment, and the
#: genes with a call. A BGC with no block (not recorded, or the host gate) writes nothing, never a zero.
BGC_HOST_LOCALIZATION_EXPORT_FIELDS = (
    "host_localization_assessed",
    "host_localization_compartments",
    "host_localization_genes",
)
#: The same facts as attributes of a BGC's ``gene_cluster`` line in the annotated GFF3.
BGC_HOST_LOCALIZATION_GFF3_FIELDS = tuple((name, name) for name in BGC_HOST_LOCALIZATION_EXPORT_FIELDS)
#: The columns of a BGC's summary in the BGC table, appended after the consolidated ones: its genes counted per role
#: and per level (every role and level, ``0`` for none) and, since T535, per level without the hits to references of the same strain or species (``annotation_level_independent_<level>``,
#: empty when any gene of the BGC is not assessed), the two fractions, the tailoring profile, the TF and TC
#: families, the MIBiG analogue (accession, source, release, one-to-one similarity; T480) and its ``known_cluster`` status, the curated
#: match (T600: the best record's id, its label S1 to S4 and the ``known_cluster`` status that follows the label), and the method.
BGC_ANNOTATION_EXPORT_FIELDS = (
    *(f"annotation_role_{role}" for role in ANNOTATION_ROLES),
    *(f"annotation_level_{level}" for level in EVIDENCE_LEVELS),
    *(f"annotation_level_independent_{level}" for level in EVIDENCE_LEVELS),
    "annotation_integrity_fraction",
    "annotation_unknown_fraction",
    "annotation_tailoring_profile",
    "annotation_tf_families",
    "annotation_tc_families",
    "annotation_mibig_analogue",
    "annotation_mibig_analogue_source",
    "annotation_mibig_analogue_release",
    "annotation_mibig_analogue_similarity",
    "annotation_mibig_known_cluster",
    "annotation_curated_match",
    "annotation_curated_match_label",
    "annotation_curated_match_known_cluster",
    "annotation_curated_compounds",
    *BGC_STARSHIP_EXPORT_FIELDS,
    *BGC_RESISTANCE_EXPORT_FIELDS,
    *BGC_HOST_LOCALIZATION_EXPORT_FIELDS,
    "annotation_method",
)


#: The attributes of a BGC's ``gene_cluster`` line in the annotated GFF3 (T601): the best curated record, its label and the names of its compounds (every compound, none a headline);
#: the facts behind them are in ``exports/fungi_bgc_curated_compounds.tsv`` and the BGC-level row ``curated_match:<record id>``.
BGC_CURATED_GFF3_FIELDS = (
    ("curated_match", "annotation_curated_match"),
    ("curated_match_label", "annotation_curated_match_label"),
    ("curated_compounds", "annotation_curated_compounds"),
)


def ec_support_words(annotation: GeneAnnotation) -> list[str]:
    """The accepted ECs of a gene with the method families that support each, in ``ec`` order: ``EC:1.14.14.-[ORTH+ML]`` (policy
    P17, T474). ``[]`` for a gene with no accepted EC and for a summary written before the consensus."""
    accepted = {vote.ec: vote for vote in annotation.ec_votes if vote.status == "accepted"}
    return [f"{ec}[{'+'.join(accepted[ec].families)}]" for ec in annotation.ec if ec in accepted]


def gene_annotation_export_facts(annotation: GeneAnnotation | None) -> dict[str, str]:
    """A gene's summary as the export values of ``GENE_ANNOTATION_EXPORT_FIELDS``, in their order.

    Exactly the report's values and only the ones it holds: ``fs_class`` / ``fs_subclass`` are left out when
    reconciliation gave no class, ``fs_cazy_families`` when the gene carries no CAZy family (``[]``) or none was assessed (``null``), ``fs_integrity`` when no integrity check ran on the gene
    (``integrity`` ``null``: "not run" is never written as a verdict), ``fs_integrity_kind`` when no check applies or the report records no kind (T820). ``{}`` for a gene with no summary.
    """
    if annotation is None:
        return {}
    facts = {"fs_role": annotation.role}
    if annotation.protein_class is not None:
        facts["fs_class"] = annotation.protein_class
    if annotation.subclass is not None:
        facts["fs_subclass"] = annotation.subclass
    if annotation.cazy_families:
        # T811: every CAZy family of the gene, the carbohydrate-binding modules too, where ``fs_subclass`` holds the catalytic family alone; ``[]`` (none) and ``null`` (not assessed) write nothing
        facts["fs_cazy_families"] = cazy_families_text(annotation.cazy_families)
    facts["fs_level"] = annotation.level
    if annotation.level_independent is not None:
        # T535: the level without the hits to references of the same strain or species (T437, decision 56: both numbers are shown); "not assessed" and a report written before
        # T437 (``null``) write nothing, never a level equal to ``fs_level``
        facts["fs_level_independent"] = annotation.level_independent
    if annotation.integrity is not None:
        facts["fs_integrity"] = annotation.integrity
    if annotation.integrity_kind is not None:
        # T820: which integrity check the verdict is of (catalytic or domain); a gene no check applies to, and a report written before T820, write nothing
        facts["fs_integrity_kind"] = annotation.integrity_kind
    if annotation.integrity_source is not None:
        # T824: where the verdict comes from (pirsr: InterProScan's PIRSR, positive only); no verdict, and a report written before T824, write nothing
        facts["fs_integrity_source"] = annotation.integrity_source
    if annotation.ec and annotation.ec_rule_version is not None:
        # The accepted ECs, comma-separated (GFF3's separator for several values), and the families behind each (T474). A summary
        # written before the consensus holds the union of eggNOG's ECs, which no export calls accepted: it writes none.
        facts["fs_ec"] = ",".join(annotation.ec)
        support = ec_support_words(annotation)
        if support:
            facts["fs_ec_support"] = ",".join(support)
    facts.update(virulence_export_facts(annotation))
    facts.update(self_resistance_export_facts(annotation))
    facts.update(host_localization_export_facts(annotation))  # T831: where the protein would go inside a plant cell
    facts["fs_method"] = annotation.method
    return facts


def virulence_export_facts(annotation: GeneAnnotation | None) -> dict[str, str]:
    """A gene's virulence axis as the export values of :data:`VIRULENCE_GENE_EXPORT_FIELDS` (T686, policy P19), in their order.

    Exactly the report's values and only the ones it holds: ``{}`` for a gene with no summary, a summary written before the card and an axis that was not assessed
    (``association`` ``null``: "not assessed" is never written as ``none``). The evidence kinds are comma-separated (GFF3's separator for several values)."""
    block = None if annotation is None else annotation.virulence
    if block is None:
        return {}
    facts: dict[str, str] = {}
    if block.association is not None:
        facts["fs_virulence_association"] = block.association
    if block.association_level is not None:
        facts["fs_virulence_level"] = block.association_level
    if block.evidence_kinds:
        facts["fs_virulence_evidence_kinds"] = ",".join(block.evidence_kinds)
    if block.effector_candidate is not None:
        facts["fs_effector_candidate"] = str(block.effector_candidate).lower()
    if block.predicted_virulence_role:
        facts["fs_predicted_virulence_role"] = block.predicted_virulence_role
    return facts


def self_resistance_export_facts(annotation: GeneAnnotation | None) -> dict[str, str]:
    """A gene's resistance-track record as the export values of :data:`RESISTANCE_GENE_EXPORT_FIELDS` (T694, policy P6), in their order.

    Exactly the report's values and only the ones it holds: ``{}`` for a gene with no summary and for a summary written before the card (``self_resistance`` ``null``: "not recorded" writes nothing).
    ``fs_self_resistance_candidate`` is ``true`` / ``false`` for a gene with an R2 row and :data:`SELF_RESISTANCE_NOT_ASSESSABLE` when the test is undefined for the input (never ``false`` for it)."""
    block = None if annotation is None else annotation.self_resistance
    if block is None:
        return {}
    facts: dict[str, str] = {}
    if block.candidate is not None:
        facts["fs_self_resistance_candidate"] = str(block.candidate).lower()
    elif block.not_assessable_reason is not None:
        facts["fs_self_resistance_candidate"] = SELF_RESISTANCE_NOT_ASSESSABLE
    if block.busco_model:
        facts["fs_busco_model"] = block.busco_model
    if block.target_family:
        facts["fs_target_family"] = block.target_family
    return facts


def host_localization_export_facts(annotation: GeneAnnotation | None) -> dict[str, str]:
    """A gene's host-localization record as the export values of :data:`HOST_LOCALIZATION_GENE_EXPORT_FIELDS` (T831), in their order.

    Exactly the report's values and only the ones it holds: ``{}`` for a gene with no summary and for a summary written before the
    card (``host_localization`` ``null``: "not recorded" writes nothing, and so does a run the host gate stopped).
    """
    block = None if annotation is None else annotation.host_localization
    if block is None:
        return {}
    facts: dict[str, str] = {"fs_host_localization": host_localization_text(block)}
    window = host_localization_window_text(block)
    if window:
        facts["fs_host_localization_window"] = window
    return facts


#: The names of a gene's product in the GFF3 (``CDS`` line) beside the ``fs_`` values (T475): the INSDC and NCBI GFF3 name for the
#: protein name, and where it comes from. The GenBank carries the product as ``/product`` and not under these names.
GENE_PRODUCT_EXPORT_FIELDS = ("product", "product_source")
#: The FunSuite-named CDS's ``/note`` (T475): the naming rule that gave the name, and its version.
PRODUCT_NAME_NOTE_PREFIX = "product name: FunSuite "


def gene_product_export_facts(annotation: GeneAnnotation | None) -> dict[str, str]:
    """A gene's ``product`` and ``product_source`` as the export values of :data:`GENE_PRODUCT_EXPORT_FIELDS` (T475).

    Exactly the report's values: ``{}`` for a gene with no summary and for a summary written before T475 (``product``
    ``null``: "not recorded" writes nothing, and the GenBank keeps the product the input wrote)."""
    if annotation is None or annotation.product is None or annotation.product_source is None:
        return {}
    return {"product": annotation.product, "product_source": annotation.product_source}


#: The names of a characterized gene's symbol in the annotated GFF3 (``CDS`` line, T782): the INSDC and NCBI GFF3 name for the gene symbol, and where FunSuite took it from. The GenBank carries it as ``/gene``,
#: ``/inference`` and ``/note``, and the final GFF3 as the ``Name`` of the ``gene`` line.
GENE_SYMBOL_EXPORT_FIELDS = ("gene", "gene_source")
#: What starts the ``/note`` that says where a transferred gene symbol comes from.
GENE_SYMBOL_NOTE_PREFIX = "gene symbol: FunSuite took it from "
#: The tag of the source in the note and in the final output's ``gene_name_source`` column.
SOURCE_WORDS = {"swissprot_fungi": "Swiss-Prot Fungi", "funbgcs": "FunBGCs"}


def exported_gene_symbol(annotation: GeneAnnotation | None) -> str | None:
    """The gene symbol FunSuite transferred (T782) when the exports write it as the gene's name: only where the INPUT gave the gene none and the gene has a summary of a characterized gene
    (``None`` otherwise, for a summary written before the card included)."""
    if annotation is None or annotation.gene_symbol is None or annotation.gene_name:
        return None
    return annotation.gene_symbol


def gene_name_and_source(annotation: GeneAnnotation | None, input_gene_name: str | None = None) -> tuple[str | None, str | None]:
    """A gene's name and where it comes from, for the tables (T782): the input's gene name (``input_annotation``) when the input gave one, else the transferred symbol with its source
    (``swissprot_fungi:<accession>`` or ``funbgcs:<protein id>``), else ``(None, None)``."""
    name = (annotation.gene_name if annotation is not None else None) or input_gene_name
    if name:
        return name, PRODUCT_SOURCE_INPUT
    if annotation is not None and annotation.gene_symbol:
        return annotation.gene_symbol, annotation.gene_symbol_source
    return None, None


def gene_symbol_export_facts(annotation: GeneAnnotation | None) -> dict[str, str]:
    """The ``gene`` and ``gene_source`` attributes of a characterized gene's ``CDS`` line in the annotated GFF3 (:data:`GENE_SYMBOL_EXPORT_FIELDS`), only where the input gave the gene no name."""
    symbol = exported_gene_symbol(annotation)
    if symbol is None or annotation is None or annotation.gene_symbol_source is None:
        return {}
    return {"gene": symbol, "gene_source": annotation.gene_symbol_source}


def gene_symbol_notes(annotation: GeneAnnotation) -> list[str]:
    """The ``/note`` a transferred gene symbol adds to its CDS in the GenBank (T782): the source, its release, the entry, the identity, the coverages and the taxon relation, as recorded."""
    if exported_gene_symbol(annotation) is None or annotation.gene_symbol_source is None:
        return []
    source, _, accession = annotation.gene_symbol_source.partition(":")
    reference = next((ref for ref in annotation.characterized_references if ref.source == source and ref.accession == accession), None)
    if reference is None:
        return []
    facts = [f"entry {accession}" + (f" ({reference.entry})" if reference.entry else "")]
    if reference.identity is not None:
        facts.append(f"identity {reference.identity * 100:.1f} %")
    if reference.q_coverage is not None and reference.t_coverage is not None:
        facts.append(f"coverage {reference.q_coverage * 100:.1f} % / {reference.t_coverage * 100:.1f} %")
    if reference.taxon_relation:
        facts.append(f"taxon relation {reference.taxon_relation}")
    release = f" {reference.release}" if reference.release else ""
    return [f"{GENE_SYMBOL_NOTE_PREFIX}{SOURCE_WORDS[source]}{release}: {', '.join(facts)}"]


def gene_symbol_inferences(annotation: GeneAnnotation) -> list[str]:
    """The ``/inference`` values that cite a transferred gene symbol (T782); ``[]`` where the exports write no symbol."""
    return list(annotation.gene_symbol_inferences) if exported_gene_symbol(annotation) is not None else []


def gene_product_notes(annotation: GeneAnnotation) -> list[str]:
    """The ``/note`` lines a gene's product adds to its CDS in the GenBank (T475), after the summary's note.

    A product the input annotated adds nothing (the input's product is kept as it is, and says nothing of FunSuite). A name
    FunSuite predicted (``product_source`` ``funsuite:<rule>``) adds ``product name: FunSuite <rule> (<rule version>)``. A gene
    whose product is :data:`NO_NAME_PRODUCT` and that has accepted EC numbers (the EC consensus, P17) gets them in a note:
    table2asn refuses an ``/EC_number`` on a hypothetical protein (``SEQ_FEAT.BadProteinName``), and FunSuite writes no
    ``/EC_number`` (the accepted ECs are ``/fs_ec``)."""
    notes: list[str] = []
    source = annotation.product_source
    if source is not None and source.startswith(PRODUCT_SOURCE_FUNSUITE_PREFIX):
        rule = source[len(PRODUCT_SOURCE_FUNSUITE_PREFIX) :]
        notes.append(f"{PRODUCT_NAME_NOTE_PREFIX}{rule} ({annotation.predicted_product_rule_version})")
    if annotation.product == NO_NAME_PRODUCT and annotation.ec and annotation.ec_rule_version is not None:
        notes.append(
            f'accepted EC number(s) {", ".join(annotation.ec)}, kept in this note and not in /EC_number because the product is '
            f'"{NO_NAME_PRODUCT}"'
        )
    return notes


def gene_product_inferences(annotation: GeneAnnotation) -> list[str]:
    """The ``/inference`` values of a FunSuite-named CDS (T475): INSDC-valid strings citing the evidence of the name; ``[]``
    for a product the input annotated, for :data:`NO_NAME_PRODUCT` and for a summary written before T475."""
    source = annotation.product_source
    if source is None or not source.startswith(PRODUCT_SOURCE_FUNSUITE_PREFIX):
        return []
    return list(annotation.predicted_product_inferences)


def gene_annotation_note(annotation: GeneAnnotation) -> str:
    """The ``Note`` / ``/note`` text of a gene's summary: :data:`GENE_ANNOTATION_NOTE_PREFIX` and its template summary."""
    return f"{GENE_ANNOTATION_NOTE_PREFIX}{annotation.summary}"


def bgc_annotation_export_facts(summary: BgcAnnotationSummary | None) -> dict[str, str]:
    """A BGC's summary as the cells of ``BGC_ANNOTATION_EXPORT_FIELDS`` (``{}`` for a BGC with no summary).

    The counts are the report's (every key present); a fraction the report leaves ``null`` (no gene assessed, no gene)
    is left out, so its cell is empty, never ``0``. The tailoring profile is ``<class>=<count>`` pairs and the TF and TC
    families their ids, each list ``;``-joined in sorted order; a number is Python's shortest repr.
    """
    if summary is None:
        return {}
    facts = {f"annotation_role_{role}": str(summary.role_counts[role]) for role in ANNOTATION_ROLES}
    facts.update({f"annotation_level_{level}": str(summary.level_counts[level]) for level in EVIDENCE_LEVELS})
    if summary.level_counts_independent is not None:
        # T535: the same counts without the hits to references of the same strain or species (T437); empty cells when any gene of the BGC is not assessed, never a copy of the counts above
        facts.update({f"annotation_level_independent_{level}": str(summary.level_counts_independent[level]) for level in EVIDENCE_LEVELS})
    if summary.integrity_fraction is not None:
        facts["annotation_integrity_fraction"] = str(summary.integrity_fraction)
    if summary.unknown_fraction is not None:
        facts["annotation_unknown_fraction"] = str(summary.unknown_fraction)
    facts["annotation_tailoring_profile"] = ";".join(
        f"{name}={count}" for name, count in sorted(summary.tailoring_profile.items())
    )
    facts["annotation_tf_families"] = ";".join(summary.tf_families)
    facts["annotation_tc_families"] = ";".join(summary.tc_families)
    # T480: the MIBiG analogue (similarity, never an identification), left empty for a BGC with none chosen and for a summary written before.
    analogue = summary.mibig_analogue
    if analogue is not None and analogue.analogue is not None:
        facts["annotation_mibig_analogue"] = analogue.analogue.accession
        facts["annotation_mibig_analogue_source"] = analogue.analogue.source
        facts["annotation_mibig_analogue_release"] = analogue.analogue.release
        if analogue.analogue.similarity_one_to_one is not None:
            facts["annotation_mibig_analogue_similarity"] = str(analogue.analogue.similarity_one_to_one)
    if analogue is not None and analogue.known_cluster is not None:
        facts["annotation_mibig_known_cluster"] = analogue.known_cluster
    # T600: the curated match (S1 to S4), left empty for a BGC that was not searched, has no record and for a summary written before the card
    curated = summary.curated_match
    if curated is not None:
        if curated.best is not None:
            facts["annotation_curated_match"] = curated.best.record_id
            facts["annotation_curated_match_label"] = curated.best.label
        if curated.known_cluster is not None:
            facts["annotation_curated_match_known_cluster"] = curated.known_cluster
        # T601: the names of every compound of the best record (S1 to S3 store compounds; no compound is a headline), the table of them is exports/fungi_bgc_curated_compounds.tsv
        if curated.best is not None and curated.best.compounds:
            facts["annotation_curated_compounds"] = ";".join(c.name for c in curated.best.compounds)
    # T686: the BGC's Starship cargo position (a position only), left empty for a BGC with no row and for a summary written before the card
    cargo = summary.starship_cargo
    if cargo is not None:
        facts["starship_element"] = cargo.element
        if cargo.family:
            facts["starship_family"] = cargo.family
        facts["starship_containment"] = cargo.containment
    # T694: the BGC's resistance-candidate block (a statement about the cluster, no role): whether the test could be made, how many candidates and which genes; empty for a BGC with no block
    resistance = summary.resistance_candidates
    if resistance is not None:
        facts["resistance_candidate_state"] = resistance.status
        if resistance.status == "assessed":
            facts["resistance_candidate_count"] = str(resistance.candidate_count)
            facts["resistance_candidate_genes"] = ";".join(candidate.locus_tag for candidate in resistance.candidates)
    # T831: what LOCALIZER found among the cluster's secreted proteins, inside a PLANT cell (no role, no class); empty for a BGC with no block
    host = summary.host_localization
    if host is not None:
        facts["host_localization_assessed"] = str(host.genes_assessed)
        facts["host_localization_compartments"] = ";".join(f"{compartment}:{count}" for compartment, count in sorted(host.by_compartment.items()))
        facts["host_localization_genes"] = ";".join(gene.locus_tag for gene in host.genes)
    facts["annotation_method"] = summary.method
    return facts


class PredictorAlternative(BaseModel):
    """One substrate a predictor ranked below its call (T243): ``PredictorCall.alternatives``.

    ``confidence`` is the predictor's own number for that substrate (the same quantity as the call's, named by the
    call's ``score_kind``), never rescaled; ``rank`` is its place in the predictor's own ranking (the call is rank 1,
    so the first alternative is rank 2).
    """

    model_config = ConfigDict(extra="ignore")

    substrate: str
    confidence: float | None = None
    rank: int = Field(ge=2)


#: What a predictor's ``confidence`` is (T453, board decision 56): ``PredictorCall.score_type``. Two scores of different types are
#: never compared (``substrate_selection`` reads only a ``vote_fraction``, against its floor).
SCORE_TYPE_NONE = "none"  # a FunSuite constant or no number at all: antiSMASH's 1.0 for any non-X consensus, MASPR's ranking
SCORE_TYPE_MATCH_RANK = "match_rank"  # Stachelhaus-NN: 1 - mismatches / 10 of the nearest reference code, a rank, no probability
SCORE_TYPE_VOTE_FRACTION = "vote_fraction"  # PARAS: the share of its 1000 trees that vote for the substrate (monotone, not calibrated)
SCORE_TYPE_INTERACTION_PROBABILITY = "interaction_probability"  # PARASECT: P(domain and substrate interact), one per substrate
SCORE_TYPES = (
    SCORE_TYPE_NONE,
    SCORE_TYPE_MATCH_RANK,
    SCORE_TYPE_VOTE_FRACTION,
    SCORE_TYPE_INTERACTION_PROBABILITY,
)


class PredictorCall(BaseModel):
    """One predictor's call on a catalytic domain (T227, decision D17): who called it, with what, how sure.

    ``ADomainFeature.tool`` / ``method`` stay the single producer of the specificity runner's headline call
    (``predicted_substrate``); ``ADomainFeature.predictor_calls`` lists every predictor that called the domain,
    the headline's included, so that the routing can tell a domain no predictor called from one that two
    predictors called differently. ``confidence`` is as the predictor gave it (``None`` when it gives none: MASPR
    returns a ranking, no probability), never rescaled. ``rank`` is the position of the call in the order of
    preference the specificity runner applies (``1`` is the call that became ``predicted_substrate``); the call the
    structure uses is chosen by ``ADomainFeature.substrate_called`` / ``substrate_drawn`` (T453), not by this rank.

    ``score_type`` (T453) says what ``confidence`` is, on **every** call a run makes: ``none`` (antiSMASH's constant ``1.0`` for a
    non-``X`` consensus, MASPR's ranking), ``match_rank`` (the Stachelhaus-NN similarity), ``vote_fraction`` (PARAS: the share
    of its 1000 trees that vote for the substrate, a monotone score and not a calibrated probability) or
    ``interaction_probability`` (PARASECT). A consumer never compares two types. ``None`` is a call of a report written before
    T453 (a PARAS call of T243 carried the same word as ``score_kind``, read into ``score_type``) or of an external file that names
    none. ``implausible_for_taxon`` (T453) is a **review marker, never a veto**: ``True`` when the substrate is named by the
    fungal-reference entries of no pinned reference while at least one other entry names it, ``False`` when a fungal entry names it,
    ``None`` when the references name it nowhere (nothing can be said) or were not read; it never changes which call is used.

    ``join_method`` (T765, T774) is written only on a PARAS / PARASECT or MASPR call that was joined to its domain without the domain's
    residues: ``funsuite-heuristic:paras-single-a-domain-join`` or ``funsuite-heuristic:maspr-single-a-domain-join``, a protein with
    exactly one A domain for the predictor and for Chemical Structure whose source wrote no sequence for the domain (f-BGM, FunBGCeX),
    so that the usual join (PARAS's ``(locus_tag, domain_nr)`` and overlapping residues, MASPR's position and window) could not place it.
    Absent from every other call, so a call of an older report is byte for byte what it was.

    ``alternatives`` (T243) is written only by a predictor that records them, PARAS / PARASECT today: its own next-ranked
    substrates (PARAS's, since T453, only those with a vote fraction of 0.05 or more and at most 3: the full top 5 stays in
    ``ADomainFeature.metadata["paras_domain"]``). It is left out of the serialised call when empty, as ``score_type`` and
    ``implausible_for_taxon`` are when unset, so a call of a report written before them is byte for byte what it was.
    """

    model_config = ConfigDict(extra="ignore")

    tool: str  # antiSMASH_NRPSPredictor, antiSMASH_PKSPredictor, Stachelhaus-NN, MASPR, PARAS, PARASECT, or an external file's tool
    method: MethodLabel | None = None
    substrate: str
    confidence: float | None = None
    rank: int = Field(ge=1)
    score_type: str | None = None  # T453: what `confidence` is (SCORE_TYPES); None = not recorded (a report before T453)
    implausible_for_taxon: bool | None = None  # T453: a review marker against the fungal references, never a veto
    alternatives: list[PredictorAlternative] = Field(default_factory=list)  # T243: the predictor's next-ranked substrates
    join_method: MethodLabel | None = None  # T765, T774: how a PARAS or MASPR call was joined to the domain when not by its residues; None = the predictor's usual join

    @model_validator(mode="before")
    @classmethod
    def _read_score_kind(cls, data: Any) -> Any:
        """A call written by T243 names its number ``score_kind`` (``vote_fraction`` / ``interaction_probability``): it is
        ``score_type`` from T453 on, and an old report is read into the new name here, once."""
        if isinstance(data, dict) and "score_kind" in data:
            legacy = data["score_kind"]
            data = {key: value for key, value in data.items() if key != "score_kind"}
            if data.get("score_type") is None and legacy is not None:
                data["score_type"] = legacy
        return data

    @model_serializer(mode="wrap")
    def _leave_out_unset(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """The T243 and T453 fields only when a predictor recorded them: a call of an older report serialises as before."""
        data = handler(self)
        if isinstance(data, dict):
            for key in ("score_type", "implausible_for_taxon", "join_method"):
                if data.get(key) is None:
                    data.pop(key, None)
            if not data.get("alternatives"):
                data.pop("alternatives", None)
        return data


#: ``SubstrateSelectionBasis.method``: FunSuite's choice of which of an A domain's calls the structure uses (T453). The calls
#: and their numbers are the predictors'; the choice among them is FunSuite's.
SUBSTRATE_SELECTION_METHOD = heuristic_method("substrate-selection")

#: ``SubstrateSelectionBasis.called_rule``: why the called substrate is the one it is.
CALLED_RULE_NO_CALL = "no_call"  # no predictor called a substrate
CALLED_RULE_PARAS_ABOVE_FLOOR = "paras_vote_fraction_at_or_above_floor"  # PARAS's vote fraction reached the floor: its call is first
CALLED_RULE_PREDICTOR_ORDER = "predictor_order"  # the first call of the order of preference (PARAS under the floor or absent)
CALLED_RULES = (CALLED_RULE_NO_CALL, CALLED_RULE_PARAS_ABOVE_FLOOR, CALLED_RULE_PREDICTOR_ORDER)

#: ``SubstrateSelectionBasis.drawn_rule``: why the drawn substrate is the one it is (or why none is).
DRAWN_RULE_CALLED = "called_is_drawn"  # RAIChU drew the called substrate
DRAWN_RULE_FIRST_DRAWABLE = "first_drawable_call"  # the called substrate has no RAIChU name: the first call in order that has one
DRAWN_RULE_REGION_FILE = "antismash_region_file"  # RAIChU kept the substrate antiSMASH's region file resolved (no call is drawable)
DRAWN_RULE_NONE_DRAWABLE = "no_drawable_call"  # no call has a RAIChU name: the module is drawn as RAIChU's wildcard
DRAWN_RULE_NOT_DRAWN = "not_drawn"  # this record holds no structure (its route, or RAIChU not run): nothing was drawn
DRAWN_RULES = (
    DRAWN_RULE_CALLED,
    DRAWN_RULE_FIRST_DRAWABLE,
    DRAWN_RULE_REGION_FILE,
    DRAWN_RULE_NONE_DRAWABLE,
    DRAWN_RULE_NOT_DRAWN,
)

#: ``SubstrateSelectionBasis.warnings``: what the selection says a reader must look at (one ``substrate-selection`` entry of
#: ``chemical_structure_warnings`` each, per BGC).
SELECTION_WARNING_DRAWN_DIFFERS = "drawn_differs_from_called"  # the substrate used in the assembly is not the called one
SELECTION_WARNING_UNDRAWABLE_OUTRANKS = "non_drawable_call_outranks_drawable"  # the called substrate has no RAIChU name, a lower call has
SELECTION_WARNING_IMPLAUSIBLE = "implausible_for_taxon"  # the called or drawn substrate is not in the fungal references


class SubstrateChoice(BaseModel):
    """One substrate an A domain's selection names (T453): ``ADomainFeature.substrate_called`` or ``substrate_drawn``.

    ``substrate`` is the predictor's own word (``anthranilic acid`` for PARAS, ``Ala`` for Stachelhaus-NN), ``tool`` / ``method`` /
    ``confidence`` / ``score_type`` are that call's (never rescaled, never compared across types). ``rank`` is the call's place in
    the order of preference the selection applied (1 is the first; ``None`` for a substrate that is no call, the one antiSMASH's
    region file gave RAIChU). ``raichu_substrate`` is what RAIChU is told for it, ``None`` when RAIChU has no name for it (the
    module is then drawn as its wildcard). ``implausible_for_taxon`` is the call's marker (:class:`PredictorCall`).
    """

    model_config = ConfigDict(extra="ignore")

    substrate: str
    tool: str
    method: MethodLabel | None = None
    confidence: float | None = None
    score_type: str | None = None
    rank: int | None = Field(default=None, ge=1)
    raichu_substrate: str | None = None
    implausible_for_taxon: bool | None = None


class SubstrateSelectionBasis(BaseModel):
    """Why an A domain's structure uses the substrate it does (T453, board decision 56): ``ADomainFeature.selection_basis``.

    The calls of the domain are put in an order of preference (``order``, tool names): PARAS's call first when its vote fraction
    reaches ``floor``, then antiSMASH's, the Stachelhaus-NN match, MASPR's, then a PARAS call under the floor and PARASECT's (the
    order and the floor are ``TOOL_DEFAULTS["substrate_selection"]`` at ``version``; the floor is provisional until T441's curve
    replaces it). The first call is **called** (``called_rule``); the first call in the order that RAIChU has a name for is
    **drawn** (``drawn_rule``). ``reason`` says both in words, built from the calls (T125: no sentence of a page's own).
    ``paras_vote_fraction`` is PARAS's number for the domain, ``None`` when PARAS did not call it. ``warnings`` are the codes of
    what a reader must look at. Only a vote fraction is ever compared with the floor; two scores of different types never meet.
    """

    model_config = ConfigDict(extra="ignore")

    called_rule: str
    drawn_rule: str
    order: list[str] = Field(default_factory=list)
    floor: float | None = None
    version: str
    paras_vote_fraction: float | None = None
    reason: str
    warnings: list[str] = Field(default_factory=list)
    method: MethodLabel


class ADomainFeature(BaseModel):
    """Extracted catalytic domain feature (Adenylation or Acyltransferase) for substrate specificity prediction.

    ``predicted_substrate`` / ``confidence`` / ``tool`` / ``method`` / ``alternative_substrates`` are the specificity runner's
    headline (antiSMASH's consensus, else the Stachelhaus-NN match, else MASPR's or PARAS's call: T227) and are **not** the
    substrate the structure uses. Since T453 an A domain also records, apart, ``substrate_called`` (the call the selection prefers
    among every call), ``substrate_drawn`` (the substrate RAIChU used in the module of the assembled structure; ``None`` when the
    record holds no structure, or no call can be drawn) and ``selection_basis`` (why). They are left out of an AT domain and of a
    report written before T453, which load unchanged.
    """

    model_config = ConfigDict(extra="ignore")

    domain_id: str
    locus_tag: str
    domain_type: str = "A"  # "A" for Adenylation (NRPS), "AT" for Acyltransferase (PKS)
    gene_name: str | None = None
    start: int = 0  # 1-based inclusive, on the scaffold (T150); a report written before T150 may hold region-relative numbers
    end: int = 0  # as start
    strand: int = 0  # 1 or -1; 0 = not recorded (T176, T183): never read as forward, and the default of a record with none
    sequence: str | None = None
    predicted_substrate: str | None = None
    confidence: float | None = None
    signature_code: str | None = None  # Stachelhaus 10-residue code for A, ATSignature for AT
    alternative_substrates: list[dict[str, Any]] = Field(default_factory=list)
    tool: str  # producer of the values (e.g. antiSMASH_NRPSPredictor, antiSMASH_PKSPredictor, Stachelhaus-NN)
    method: MethodLabel | None = None
    predictor_calls: list[PredictorCall] = Field(default_factory=list)  # every predictor that called it (T227); [] in an older report
    substrate_called: SubstrateChoice | None = None  # T453: the call the selection prefers; absent in an older report and an AT domain
    substrate_drawn: SubstrateChoice | None = None  # T453: what RAIChU used; absent when nothing was drawn
    selection_basis: SubstrateSelectionBasis | None = None  # T453: why
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_serializer(mode="wrap")
    def _leave_out_unselected(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """The three T453 fields only when the selection ran: an AT domain and an older report serialise as before."""
        data = handler(self)
        if isinstance(data, dict):
            for key in ("substrate_called", "substrate_drawn", "selection_basis"):
                if data.get(key) is None:
                    data.pop(key, None)
        return data


#: ``StructureCompleteness.status`` (``complete`` / ``partial``) in its precise words (T454, board decision 56 Q9.2): a SMILES with no wildcard atom is ``no_wildcards``, one with at least one is
#: ``has_wildcards``. "Complete" never meant more than that.
WildcardStatus = Literal["no_wildcards", "has_wildcards"]

#: What a predicted structure is (T454, board decision 56 Q9.2): a ``core_scaffold`` is the product of the scaffold-forming enzymes alone, with no tailoring reaction modelled (RAIChU performs
#: only the reactions it is given and FunSuite declares none: ``tailoring_modelled`` is ``False`` on every record), a ``tailored_product`` one for which tailoring was modelled. No FunSuite
#: version writes the second today; it is in the contract so a future engine that models tailoring has the word.
StructureScope = Literal["core_scaffold", "tailored_product"]


class StructureGeneScope(BaseModel):
    """The genes the Chemical Structure step read to make a BGC's structure: its record's ``metadata.gene_scope`` (T443 part b), carried by Chemical Classification and Bioactivity & Properties
    (T470, board decision 84, option B: the scope is carried, never chosen again by these steps).

    ``requested`` is what Chemical Structure was asked to read (``core`` or ``envelope``), ``used`` what it read, ``genes`` the number of genes of the BGC it read, ``core_rule_version`` the
    rule that made the core it read (``None`` when it read the envelope), ``core_status`` ``defined`` or ``empty`` for a core read (an empty core is read as empty, never as the envelope) and
    ``reason`` why ``used`` is not ``requested`` (the BGC records no core) or why the core is empty. It describes the SMILES and nothing else: BGC-MAC and CHAMOIS read the region GenBank of the
    envelope whatever it says (``docs/chemical_classification.md`` section 2.4e).
    """

    model_config = ConfigDict(extra="ignore")

    requested: GeneScope
    used: GeneScope
    genes: int
    core_rule_version: str | None = None
    core_status: Literal["defined", "empty"] | None = None
    reason: str | None = None


class StructureCompleteness(BaseModel):
    """FunSuite's own check of whether a predicted SMILES is a whole molecule (T113, decision 19).

    Chemical Structure keeps RAIChU's ``**Unknown**`` / ``WILDCARD`` sentinel for a module no predictor
    called, and RAIChU draws a wildcard (dummy) atom, ``[*]``, there: the SMILES is a fragment,
    not a compound. ``status`` is ``partial`` when the SMILES has at least one atom of atomic
    number 0 (counted by ``toolkit``, never by looking for ``*`` in the string) and ``complete``
    when it has none. The check is FunSuite's, not RAIChU's: ``method`` is
    ``funsuite-heuristic:wildcard-atom`` and RAIChU's own output is untouched. A ``partial``
    structure stays visible (``predicted_structure_smiles`` keeps the fragment) but no scorer or
    service is run on it (BGC-MAP, NPClassifier, ClassyFire, PIKAChU's mass, ADMET-AI, Deep-PK):
    each consumer's record says so under ``metadata["withheld"]``. ``unassigned_modules`` holds
    the ``module_index`` of the ``raichu_details.modules`` whose substrate stayed a sentinel;
    it is empty when the flag was set by a consumer that sees only the SMILES (an older report,
    Chemical Classification or Bioactivity & Properties reading a report without the flag).

    ``complete`` says ONLY that the SMILES has no wildcard atom, never that it is the whole natural product: a structure RAIChU assembled models no tailoring (``TierAStructurePrediction.structure_scope``,
    T454). ``wildcard_status`` (T454, board decision 56 Q9.2) is ``status`` in that precise word, ``no_wildcards`` or ``has_wildcards``; ``status`` is kept for older readers until the next minor version. A flag written
    before T454 has no ``wildcard_status``: it is read from ``status`` (the same fact, nothing outside the flag is used), and a flag that contradicts its own ``status`` is refused.
    """

    model_config = ConfigDict(extra="ignore")

    status: Literal["complete", "partial"]
    wildcard_status: WildcardStatus | None = None
    wildcard_atoms: int = Field(ge=0)
    reason: str | None = None  # why the structure is partial; None when complete
    unassigned_modules: list[int] = Field(default_factory=list)
    toolkit: str  # the parser that counted the atoms: rdkit@<version> or pikachu-chem@<version>
    method: MethodLabel  # funsuite-heuristic:wildcard-atom

    @model_validator(mode="after")
    def _status_matches_atoms(self) -> StructureCompleteness:
        if (self.status == "partial") != (self.wildcard_atoms > 0):
            raise ValueError(
                f"structure_completeness {self.status!r} contradicts wildcard_atoms={self.wildcard_atoms}"
            )
        if self.status == "partial" and not self.reason:
            raise ValueError("a partial structure_completeness carries the reason")
        stated = "has_wildcards" if self.status == "partial" else "no_wildcards"
        if self.wildcard_status is None:
            self.wildcard_status = stated
        elif self.wildcard_status != stated:
            raise ValueError(f"structure_completeness {self.status!r} contradicts wildcard_status={self.wildcard_status!r}")
        return self


class IterativePksEvidence(BaseModel):
    """One tool's raw class that names an iterative fungal PKS (T204): why a ``PKS`` cluster has no structure.

    T204's Tractability Gate bypassed a cluster when ANY of the ``tool_predictions`` of the consolidated BGC had a
    label of its raw class that is ``HR-PKS`` or ``NR-PKS``; the consolidation's ontology folds both into the
    canonical class ``PKS``, so the consolidated ``consensus_class`` cannot tell: the raw class of the tool can. Since
    T233 that rule is retired as a gate (the structure route sends an iterative PKS to ``B_HOMOLOGY`` through the
    approved label mapping) and the entries are **derived from the route evidence**
    (``structure_routing.iterative_pks_evidence``): one per tool prediction that a routed core of class ``PKS_HR``,
    ``PKS_NR`` or ``PKS_PR`` was nominated by, stored as the entries of
    ``TierAStructurePrediction.metadata["iterative_pks_evidence"]`` so that the web's bypass note (T188, T204) keeps
    saying who named the enzyme until phase 3 replaces it. ``raw_class`` is the tool's string unchanged
    (``ToolEvidence.raw_class``, e.g. FunBGCeX's ``HR-PKS, TC (Pyr4), PT (UbiA)``); ``iterative_pks_classes`` are the
    labels of it read as iterative, in the order written, each once, upper case (``HR-PKS`` / ``NR-PKS`` /
    ``PR-PKS``). The reading of the label is FunSuite's (``funsuite-heuristic:structure-routing``,
    ``metadata["gate_rule"]``), the string is the tool's. A report written before T233 holds the T204 form.
    """

    model_config = ConfigDict(extra="ignore")

    tool_name: str
    original_id: str
    raw_class: str
    iterative_pks_classes: list[str] = Field(min_length=1)


class CoreSourceLabel(BaseModel):
    """One routing tool's nomination of a core protein (``CoreEvidence.source_labels``, T227).

    ``tool`` is ``antiSMASH``, ``FunBGCeX`` or ``f-BGM`` (the three routing tools; CoreFinder's and BGC-MAC's
    product classes, icsbgc's and SMIPS's anchors and CASSIS's boundaries nominate no core). ``label`` is the
    tool's own word, unchanged: for antiSMASH the **rule** that nominated the protein (``gene_functions`` of the
    region GenBank: ``biosynthetic (rule-based-clusters) NRPS: Condensation`` gives ``NRPS``), for FunBGCeX one
    class of the protein's ``core`` (``ICS,NRPS-like`` is two labels), for f-BGM one family of
    ``putative_core_enzyme``. ``original_id`` is the tool's id of the prediction the label came from
    (``ToolEvidence.original_id``: ``region004``, ``BGC7``, ``BGC_1``).
    """

    model_config = ConfigDict(extra="ignore")

    tool: str
    label: str
    original_id: str | None = None


class CoreDomain(BaseModel):
    """One domain of a core protein, in the order the protein reads (``CoreEvidence.domain_architecture``, T227).

    ``source`` is ``antiSMASH`` (an NRPS/PKS ``aSDomain`` of the region GenBank: ``name`` is its ``aSDomain``
    qualifier, ``start`` / ``end`` 1-based inclusive **on the scaffold** (the region file's numbers shifted by its
    ``Orig. start``, T150), ``strand`` ``1`` / ``-1`` or ``0`` when the feature has no single strand, ``subtype``
    its ``domain_subtypes`` qualifier such as ``Iterative-KS``, ``domain_id`` its ``domain_id``) or ``FunBGCeX``
    (one token of the protein's ``domain_organization``: the order only, so ``start``, ``end``, ``strand``,
    ``subtype`` and ``domain_id`` are ``None``).
    """

    model_config = ConfigDict(extra="ignore")

    source: str
    name: str
    start: int | None = None
    end: int | None = None
    strand: int | None = None
    subtype: str | None = None
    domain_id: str | None = None


class CoreModule(BaseModel):
    """An antiSMASH ``aSModule`` of a core protein (``CoreEvidence.modules``, T227), as the region GenBank wrote it.

    ``type`` is antiSMASH's (``nrps``, ``pks`` or ``unknown``); ``complete`` is ``True`` for its ``complete`` flag,
    ``False`` for ``incomplete`` and ``None`` when it wrote neither; ``starter``, ``final`` and ``iterative`` are
    the presence of ``starter_module``, ``final_module`` and ``iterative``. ``domains`` are the names of the
    module's domains in protein order. A module belongs to the protein that carries its first domain
    (``locus_tags`` lists every protein it names, so a module split between two genes is listed once and its
    other protein stays traceable). ``start`` / ``end`` / ``strand`` as for :class:`CoreDomain`.
    """

    model_config = ConfigDict(extra="ignore")

    type: str
    complete: bool | None = None
    starter: bool = False
    final: bool = False
    iterative: bool = False
    domains: list[str] = Field(default_factory=list)
    locus_tags: list[str] = Field(default_factory=list)
    start: int = 0
    end: int = 0
    strand: int = 0


class CoreModuleCounts(BaseModel):
    """The A-T modules of a core protein, counted by two sources (``CoreEvidence.module_counts``, T227).

    An antiSMASH A-T module is an ``aSModule`` of type ``nrps`` whose domains hold an adenylation domain
    (``AMP-binding`` or ``A-OX``) and a carrier protein (``PCP``, ``PP-binding``, ``ACP``, ``ACP_beta`` or
    ``PKS_PP``: antiSMASH's own ``ADENYLATIONS`` and ``CARRIER_PROTEINS``); the initiation module counts. The FunBGCeX count is
    the number of adjacent ``A``, ``T`` tokens in the protein's ``domain_organization``. A count is ``None`` when
    its source did not see the protein (no region, a protein outside the region, no FunBGCeX domain order), ``0``
    when it did and found none. ``agree`` is ``None`` unless both counts exist. The counts are FunSuite's reading of
    the two files (``CoreEvidence.method``); the routing sums the NRPS proteins of a locus.
    """

    model_config = ConfigDict(extra="ignore")

    antismash: int | None = Field(default=None, ge=0)
    funbgcex: int | None = Field(default=None, ge=0)
    agree: bool | None = None


class CoreIntegrityCheck(BaseModel):
    """What antiSMASH's ``active_site_finder`` wrote for one domain of a core (``CoreIntegrity.checks``, T227)."""

    model_config = ConfigDict(extra="ignore")

    domain_id: str
    domain: str | None = None  # the aSDomain name (PKS_KS, PKS_AT, ACP, Thioesterase, ...)
    findings: list[str] = Field(default_factory=list)  # antiSMASH's own sentences, unchanged


class CoreIntegrity(BaseModel):
    """Are the catalytic domains of a core intact? (``CoreEvidence.integrity``, T227, decision D16).

    ``checks`` are antiSMASH's ``active_site_finder`` sentences for the protein's domains (that module covers PKS
    domains, thioesterases and p450s only: **no check exists for the NRPS A, T and C domains**). ``flag`` is
    FunSuite's reading of the ``PKS_*`` domains' checks (``CoreEvidence.method``): ``failed`` when any
    ``<what>: False`` sentence is there, ``passed`` when there is a ``<what>: True`` one and no ``False``, else
    ``not_assessed``, which is what an NRPS or any protein without a PKS check gets. The flag never gates a route
    by itself.
    """

    model_config = ConfigDict(extra="ignore")

    flag: Literal["passed", "failed", "not_assessed"] = "not_assessed"
    checks: list[CoreIntegrityCheck] = Field(default_factory=list)


#: The six structure routes (T228, ``docs/chemical_structure_routing.md`` section 3): what Chemical Structure does with a core
#: enzyme and, rolled up, with a BGC. The interface says them in plain words (Assembled, Partial, Homology analog,
#: Class only, Needs review, Skipped); the code values are fixed by decision D3.
StructureRoute = Literal["A_ASSEMBLE", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP"]


class RouteReason(BaseModel):
    """One reason behind a route (``route_reasons`` of a core or of a record, T228).

    ``code`` is the reason code (``module_count_below_min``, ``iterative_nrps_signature``, ``integrity_not_assessed``,
    ``unclassified_label`` ...; the list is in ``docs/data_dictionary.md``), ``gate`` the gate it comes from
    (``G1`` to ``G6``) or ``None``, ``core`` the locus tag it is about (``None``: the locus, or the NRPS assembly
    line as a whole) and ``message`` the sentence a reader sees. A reason that explains a failure and one that
    only records a fact (``integrity_not_assessed``, ``iterative_risk_unknown``, ``class_vote_conflict`` on a
    route that is not ``A_ASSEMBLE``) look the same: the route says which was decisive. Reasons are FunSuite's
    (``route_method``).
    """

    model_config = ConfigDict(extra="ignore")

    code: str
    gate: str | None = None
    core: str | None = None
    message: str = ""


class RouteContribution(BaseModel):
    """One route a core adds to the locus (``CoreEvidence.contributions``, T228).

    A protein usually adds one (its class and the route of that class). It adds two when it carries two classes
    (``A1O5_05364`` of ``GCF_000585535.1``: an isocyanide synthase and an NRPS-like enzyme) or when it is one fused
    PKS-NRPS protein, whose PKS part is ``B_HOMOLOGY`` and whose NRPS module is an ``A_PARTIAL`` contribution
    (``part`` ``nrps_module``; it never raises the locus and never makes it mixed). ``scaffold_forming`` is the
    class's flag in the approved mapping: a contribution that is not scaffold-forming (a DMATS, a prenyltransferase,
    a prenyl diphosphate synthase) is left out of the roll-up whenever a scaffold-forming one exists.
    """

    model_config = ConfigDict(extra="ignore")

    canonical_class: str
    structure_route: StructureRoute
    part: Literal["protein", "nrps_module"] = "protein"
    scaffold_forming: bool = True


class CoreEvidence(BaseModel):
    """The routing evidence of one core protein of a BGC (``TierAStructurePrediction.cores``, T227), and its route (T228).

    A core is a protein that at least one routing tool nominated (antiSMASH, FunBGCeX, f-BGM: the union rule; a
    tool's silence is not a conflict). Everything here is read from the files BGC Mining already wrote, by Chemical Structure,
    when it starts (``routing_evidence.py``): no tool is run and nothing is downloaded. ``start`` / ``end`` / ``strand``
    are the consolidated gene's (1-based inclusive; ``0`` for a strand nobody recorded, never forward). A source
    that is not there leaves its fields empty: ``region_file`` and ``contig_edge`` are ``None`` for a BGC with no
    antiSMASH region (the routing cannot assess a contig edge there), ``module_counts`` holds ``None`` for a
    source that did not see the protein.

    What is parsed unchanged (``source_labels``, ``domain_architecture``, ``modules``, ``ks_subtype``,
    ``contig_edge``, ``integrity.checks``) is the tool's. What FunSuite reads from it (``module_counts``,
    ``has_sat``, ``has_pt``, ``release_domain``, ``integrity.flag``) is a heuristic of this repository, and
    ``method`` says so: ``funsuite-heuristic:core-evidence``.

    The route fields (T228) are what ``structure_routing.py`` made of the evidence, recorded beside the old
    Tractability Gate (shadow: no engine reads them yet) and ``None`` / empty in a report written before them.
    ``canonical_class`` is the class that decided the core's route (``None`` for a siderophore-enzyme *component*
    that antiSMASH's ``NRP-metallophore`` rule named and that is no core: no route), ``structure_route`` the core's
    route (the worst of its scaffold-forming ``contributions``), ``iterative_risk`` the outcome of gate G3 for an NRPS
    core (``signature``: a curated iterative NRPS or the ``NRP-metallophore`` label; ``unknown``: no match;
    ``None``: not an NRPS core). ``tailoring_modelled`` is always ``False``: no tailoring reaction is declared.
    ``route_method`` is ``funsuite-heuristic:structure-routing``.
    """

    model_config = ConfigDict(extra="ignore")

    locus_tag: str
    start: int = 0
    end: int = 0
    strand: int = 0
    source_labels: list[CoreSourceLabel] = Field(default_factory=list)
    domain_architecture: list[CoreDomain] = Field(default_factory=list)
    modules: list[CoreModule] = Field(default_factory=list)
    module_counts: CoreModuleCounts = Field(default_factory=CoreModuleCounts)
    ks_subtype: str | None = None
    has_sat: bool | None = None
    has_pt: bool | None = None
    release_domain: str | None = None
    integrity: CoreIntegrity = Field(default_factory=CoreIntegrity)
    contig_edge: bool | None = None
    region_file: str | None = None
    method: MethodLabel | None = None
    canonical_class: str | None = None  # the class that decided the route (T228)
    structure_route: StructureRoute | None = None
    route_reasons: list[RouteReason] = Field(default_factory=list)
    contributions: list[RouteContribution] = Field(default_factory=list)
    iterative_risk: Literal["unknown", "signature"] | None = None
    tailoring_modelled: bool = False
    route_method: MethodLabel | None = None


class RoutingProvenance(BaseModel):
    """Which table and which parameters routed a Chemical Structure report (``ChemicalStructureReport.routing``, T228).

    ``mapping_sha256`` and ``iterative_list_sha256`` are digests of the code data that classified the labels
    (``routing_mapping.MAPPING_SHA256``) and of the iterative-NRPS lists of gate G3
    (``routing_mapping.ITERATIVE_LIST_SHA256``); ``mapping_source`` names the approved file those tables were
    taken from. ``min_at_modules`` and ``assembly_cap`` are the two constants of
    ``TOOL_DEFAULTS["structure_routing"]`` (no command-line option): gate G1's least number of A-T modules, and the
    most RAIChU assemblies one BGC may cost where its A-domain predictors disagree, the headline's included (T234,
    :class:`AlternativesSearch`). ``method`` is ``funsuite-heuristic:structure-routing``.
    """

    model_config = ConfigDict(extra="ignore")

    mapping_sha256: str
    iterative_list_sha256: str
    mapping_source: str
    min_at_modules: int = Field(ge=1)
    assembly_cap: int = Field(ge=1)
    method: MethodLabel


#: Where an analog hit comes from (:attr:`AnalogHit.source`): antiSMASH's KnownClusterBlast (or FunSuite's search with
#: the same algorithm) against MIBiG, and FunBGCeX's "Similar BGC" against the FunBGCs database. The two numbers
#: ``similarity`` are not comparable (:attr:`AnalogHit.similarity_basis`).
ANALOG_SOURCE_MIBIG = "mibig_knownclusterblast"
ANALOG_SOURCE_FUNBGCS = "funbgcex_similar_bgc"
SIMILARITY_BASIS_KCB = "knownclusterblast_cluster_similarity"
SIMILARITY_BASIS_FUNBGCEX = "funbgcex_similarity_score"

#: ``HintSmiles.source``: the antiSMASH JSON key the structure is read from.
HINT_SOURCE = "antismash.modules.nrps_pks.region_predictions"


class AnalogHit(BaseModel):
    """The closest characterised cluster of a BGC, by name only (``TierAStructurePrediction.analog_hit``, T229, decision D4).

    A separate object, never a structure: Chemical Structure reads no curated table and never BGC Annotate (decision 30) and FunBGCs holds no structure, so an analog hit is a reference cluster's
    accession, compound **name** and similarity, nothing more. ``structure`` is always ``None``: the curated compounds of a reliable match and their structures (T597 to T601, BGC Annotate's)
    reach the record through the join of the two steps (T602: ``TierAStructurePrediction.structure_of_record`` and ``curated_structures``), never through this object. Two sources, told apart by the accession and never by the field they
    were stored in (a report written before T134 holds a FunBGCs entry in ``ConsolidatedBGC.mibig_top_hit``,
    :func:`is_funbgcs_accession`):

    * ``mibig_knownclusterblast``: the MIBiG top hit (antiSMASH's KnownClusterBlast, or FunSuite's search with the same
      algorithm). ``accession`` keeps its version (``BGC0002162.3``), ``name`` is the compound name, ``cluster_type``
      the MIBiG class the KnownClusterBlast database writes, ``similarity`` its cluster similarity.
    * ``funbgcex_similar_bgc``: FunBGCeX's "Similar BGC", an id of the FunBGCs database (``FBGC#####`` /
      ``FPROT#####``, not a MIBiG accession), the metabolite name and FunBGCeX's own similarity score.

    ``similarity`` is the tool's number unchanged; ``similarity_basis`` says which number it is (the two are never
    compared) and is ``None`` when there is no number. ``scope`` is ``cluster``: neither source is per core enzyme.
    ``method`` is the source record's provenance label. An analog hit is a pointer to the literature, not evidence that
    this BGC makes that compound: the route it belongs to says what the record does with it.
    """

    model_config = ConfigDict(extra="ignore")

    source: Literal["mibig_knownclusterblast", "funbgcex_similar_bgc"]
    accession: str
    name: str = ""
    cluster_type: str | None = None
    similarity: int | float | None = None
    similarity_basis: Literal["knownclusterblast_cluster_similarity", "funbgcex_similarity_score"] | None = None
    scope: Literal["cluster"] = "cluster"
    structure: None = None
    method: MethodLabel | None = None
    # T479 (decisions 56 and 58): the consolidation's verdict on a MIBiG hit (``consolidation.mibig_label``), copied from the
    # hit unchanged. Only a hit that may name its BGC is an analog hit, so the value is ``true`` or ``"borderline"`` (exactly at
    # the one-to-one floor); ``None`` for a FunBGCs entry, and for a hit of a report written before T479, whose eligibility was
    # never recorded and is not inferred. ``label_reason`` is the rule's reason (``eligible``, ``eligible_at_the_one_to_one_floor``).
    label_eligible: bool | Literal["borderline"] | None = None
    label_reason: str | None = None


class HintSmiles(BaseModel):
    """antiSMASH's own core structure for a BGC's region, recorded and never used (``TierAStructurePrediction.hint_smiles``, T229, decision D15).

    antiSMASH's ``nrps_pks`` module writes, for each region of an NRPS/PKS candidate cluster, a SMILES it builds by
    chaining the consensus substrates of the modules in the order it found (``polymer`` is that chain,
    ``(Phe - Ser) + (D-Trp)``; ``ordering`` the genes in that order; ``docking_used`` whether docking domains settled the
    order; ``sc_number`` of the JSON is ``candidate_cluster``). Every module is used exactly once, in order: the
    structure **assumes collinearity** (``collinearity_assumed`` is always ``True``), so for an iterative or
    hybrid cluster it is a fragment of a guess. A module whose substrate nobody called is a wildcard atom
    (``[*]``); ``structure_completeness`` is FunSuite's count of them on the **parsed** structure (T113, PIKAChU in
    ``funsuite-raichu``, never a search for ``*``), ``None`` when the structure cannot be parsed or the toolkit is missing.

    A hint is **not a prediction**: it never fills ``predicted_structure_smiles`` and no scorer or service is run on it
    (BGC-MAP, NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI, Deep-PK): ``withheld`` states that per consumer
    (``{consumer: reason}``, the shape of ``metadata.withheld``; it lives here because the record's own
    ``metadata.withheld`` speaks of its predicted SMILES). The SMILES is antiSMASH's value read from its JSON, never from
    the GenBank qualifier (Biopython cuts a long one); ``method`` is ``upstream:antiSMASH@<version>``. A region whose
    prediction is empty (antiSMASH writes ``""``) has no hint.

    ``svg`` (T245) is PIKAChU's drawing of ``smiles`` (``pikachu.general.svg_from_smiles``, upstream's call, never a
    depiction of FunSuite's), drawn once per distinct SMILES of the BGC beside the report and recorded as a POSIX path
    relative to the sample's results tree (the parent of the report's directory: ``chemical_structure/hints/<bgc>_hint_<n>.svg``,
    T138); ``svg_method`` is ``upstream:pikachu-chem@<version>``. Both are ``None`` when the drawing failed (the reason is
    a ``routing-evidence`` entry of ``chemical_structure_warnings``), when Chemical Structure wrote no report to draw beside, and in a report
    written before T245 (where the keys are absent). Drawing is not scoring: the hint stays withheld from every consumer.
    """

    model_config = ConfigDict(extra="ignore")

    smiles: str
    polymer: str = ""
    region: str  # region004: the region GenBank's number, the key of region_predictions
    candidate_cluster: int  # the JSON's sc_number
    ordering: list[str] = Field(default_factory=list)
    docking_used: bool = False
    source: Literal["antismash.modules.nrps_pks.region_predictions"] = HINT_SOURCE
    collinearity_assumed: Literal[True] = True
    structure_completeness: StructureCompleteness | None = None
    withheld: dict[str, str] = Field(default_factory=dict)
    method: MethodLabel
    svg: str | None = None  # chemical_structure/hints/<bgc>_hint_<n>.svg, relative to the sample's results tree (T245)
    svg_method: MethodLabel | None = None  # upstream:pikachu-chem@<version>: who drew it


class FunbgcexHomologue(BaseModel):
    """FunBGCeX's closest FunBGCs protein of one protein (T372): ``BGfinder.AddHomologue`` of FunBGCeX 1.0.1, a DIAMOND
    search against the FunBGCs proteins the package ships, as its ``<genome>_analysis.csv`` writes it. Its cluster
    GenBank joins the same three values into the ``/homologue`` qualifier (``<name>|<accession>; <identity>%``).
    """

    model_config = ConfigDict(extra="ignore")

    name: str  # `known_homologue full name`: "DUF3328 protein ApgYe"
    accession: str | None = None  # `known_homologue FBGC or FPROT ID`: FBGC00813 (a FunBGCs id, not a MIBiG accession)
    identity: float | None = None  # `known_homologue_identity`: percent identity, as FunBGCeX rounds it (30.0)


class FunbgcexRippPrecursor(BaseModel):
    """One protein FunBGCeX called a RiPP precursor (``core`` ``RiPP PP``, T372), with what its analysis file writes of it.

    ``BGfinder.RiPPppFinder`` of FunBGCeX 1.0.1 calls a protein ``RiPP PP`` when its signal-peptide model predicts a
    signal peptide in the first 40 residues and ``RepeatSeqFinder`` splits its first 299 residues at a KexB site (``KR``,
    ``KK``, ``RK``, ``RR``) into fragments of which one (at least 8 residues, at least 3 distinct) recurs at least twice
    (``difflib`` similarity above 0.7). ``repeated_sequence`` is the representative fragment FunBGCeX writes, followed by
    the KexB site it split at (``…YKR``), and ``repeat_count`` the number of fragments it counted as that repeat, both
    unchanged. FunBGCeX writes no signal-peptide boundary, core peptide, family or cleavage position, and FunSuite
    computes none. A value the file does not hold is ``None`` and ``not_recorded[<field>]`` says why.
    """

    model_config = ConfigDict(extra="ignore")

    locus_tag: str
    length: int | None = None  # `length`: residues of the CDS's /translation as FunBGCeX read it
    repeated_sequence: str | None = None  # `repeated_sequence`: the repeat and the KexB site it was split at, unchanged
    repeat_count: int | None = None  # `repeat_count`: how many fragments FunBGCeX counted as that repeat
    not_recorded: dict[str, str] = Field(default_factory=dict)  # {field: why it is None}


class FunbgcexUstyHomologue(BaseModel):
    """A protein of the same FunBGCeX cluster that FunBGCeX's own test calls a UstY homologue (T372).

    ``BGfinder.DefineBoundary`` keeps a ``RiPP PP`` call only when a protein of its cluster has ``UstYa``, ``PhomB`` or
    ``VicY`` in its ``Pfam`` (the ``withUstY`` test; ``--no_usty`` drops it, and FunSuite does not pass it): the DUF3328
    oxidases that process dikaritin precursors. ``funbgcex_pfam`` is that protein's ``Pfam`` value, the names of FunBGCeX's own
    ``fungalSM.hmm`` profiles ``AddPfam`` kept for it, in FunBGCeX's order; ``homologue`` its FunBGCs hit, ``None`` (with
    the reason in ``not_recorded``) when FunBGCeX wrote ``none``.
    """

    model_config = ConfigDict(extra="ignore")

    locus_tag: str
    funbgcex_pfam: list[str] = Field(default_factory=list)  # FunBGCeX's `Pfam`, split where it joined it (", "): ["UstYa"]
    homologue: FunbgcexHomologue | None = None
    not_recorded: dict[str, str] = Field(default_factory=dict)  # {field: why it is None}


class FunbgcexRippCall(BaseModel):
    """FunBGCeX's own RiPP precursor call for one of its clusters (``TierAStructurePrediction.funbgcex_ripp_calls``, T372).

    Read from FunBGCeX 1.0.1's ``results/<genome>_results/CSVs/<genome>_analysis.csv`` (``source_file``), the file
    consolidation reads its core calls from (T327), never from its cluster GenBank, which carries the input file's own
    qualifiers beside FunBGCeX's (decision 34). ``funbgcex_bgc`` is the cluster (``allBGCs.csv``'s ``BGC no.``),
    ``precursors`` its ``RiPP PP`` proteins and ``usty_homologues`` the proteins of its span that pass FunBGCeX's UstY
    test, both in the file's order. ``method`` is ``upstream:funbgcex@<version>``: every value is FunBGCeX's, none is
    FunSuite's. ``not_recorded`` names what the file could not give for the cluster as a whole (no ``Pfam`` column).
    """

    model_config = ConfigDict(extra="ignore")

    funbgcex_bgc: str
    precursors: list[FunbgcexRippPrecursor] = Field(default_factory=list)
    usty_homologues: list[FunbgcexUstyHomologue] = Field(default_factory=list)
    not_recorded: dict[str, str] = Field(default_factory=dict)  # {field: why it is empty}
    source_file: str
    method: MethodLabel


#: ``AlternativesSearch.method``: FunSuite's choice of which substrate combinations to assemble. The SMILES of each
#: alternative is RAIChU's (``StructureAlternative.method`` is ``upstream:raichu@<version>``).
ASSEMBLY_ALTERNATIVES_METHOD = heuristic_method("assembly-alternatives")

#: ``raichu_details.modules[].selection_method`` of a module whose headline substrate is the **first call RAIChU can draw**
#: (T238, decision D19) and not the top call of its predictors: FunSuite's choice of the call; the SMILES stays RAIChU's.
FIRST_DRAWABLE_CALL_METHOD = heuristic_method("first-drawable-call")


class SubstrateOption(BaseModel):
    """One substrate an A domain whose predictors disagree may take in an alternative assembly (T234, decision D17).

    ``AlternativesSearch.domains[].options`` lists them in a fixed order: the substrate the **headline structure** uses
    comes first (option ``0``), then the other predictors' calls in the order of preference the engine applied
    (``ADomainFeature.predictor_calls``, rank 1 first), then the substrates of the headline tool's recorded top-k
    (``ADomainFeature.alternative_substrates``) that still fit the assembly cap (T238, decision D19: the predictors' own calls
    come first and a recorded top-k substrate is added only while the combinations stay within the cap; the ones that would
    not are in ``DisagreeingDomain.top_k_skipped``). Two substrates that RAIChU is told the same thing for are **one option**
    (``substrate`` is the first spelling met, the others are in ``also_spelled``): both unmapped spellings
    (``4clBza`` and ``2clBza``, for which RAIChU has no substrate) are drawn as the same wildcard atom, and two spellings
    of one amino acid (``Ala`` and ``alanine``) are one amino acid, so assembling them twice would repeat one structure.
    ``raichu_substrate`` is what RAIChU is told: its own substrate name, or its sentinel (``**Unknown**``) when it has none.
    ``predictors`` are the ``predictor_calls`` whose substrate belongs to the option; ``[]`` means the option comes from the
    headline tool's recorded top-k alone, no predictor made it its top call.
    """

    model_config = ConfigDict(extra="ignore")

    substrate: str
    raichu_substrate: str
    also_spelled: list[str] = Field(default_factory=list)
    predictors: list[PredictorCall] = Field(default_factory=list)


class DisagreeingDomain(BaseModel):
    """An A domain on which two or more predictors gave different substrates, and the options it offers (T234).

    ``options`` has at least two entries (a domain RAIChU would be told the same thing for is not listed); option ``0`` is
    what the headline structure uses, which is the first call RAIChU can draw where the top call is one it cannot (T238,
    decision D19: ``raichu_details.modules[].substrate_source`` says so). ``top_k_skipped`` (T238) lists, in the order they
    were recorded, the substrates of the headline tool's recorded top-k that were **not** added as options because the
    combinations would then have exceeded ``AlternativesSearch.cap``: the predictors' own calls are always options, and a
    recorded top-k substrate is added one by one only while the product of the option counts still fits. ``[]`` when every
    recorded substrate was either an option already (folded in) or added, and in a report written before T238.
    """

    model_config = ConfigDict(extra="ignore")

    domain_id: str
    locus_tag: str
    options: list[SubstrateOption] = Field(min_length=2)
    top_k_skipped: list[str] = Field(default_factory=list)


class AlternativeChoice(BaseModel):
    """The substrate one alternative assembly gives one disagreeing domain (T234): ``option`` indexes
    ``AlternativesSearch.domains[<this domain>].options`` (``0`` = the headline's), the other fields repeat it so that an
    alternative reads on its own."""

    model_config = ConfigDict(extra="ignore")

    domain_id: str
    locus_tag: str
    option: int = Field(ge=0)
    substrate: str
    raichu_substrate: str
    predictors: list[PredictorCall] = Field(default_factory=list)


class StructureAlternative(BaseModel):
    """One alternative assembly of an ``A_ASSEMBLE`` locus whose predictors disagree (``structure_alternatives``, T234).

    The headline structure (``predicted_structure_smiles``) is rank 1 and is not repeated here; the alternatives are ranked
    from 2 in a deterministic order: the fewest domains changed from the headline first, then by the option index of each
    disagreeing domain in genomic and protein order. ``choices`` has one entry per disagreeing domain (the headline's
    option for a domain this alternative leaves alone). ``smiles`` is RAIChU's output for those substrates (cyclic product
    first, else linear, as the headline); ``None`` with ``error`` when RAIChU could not assemble that combination
    (recorded as a ``raichu-alternative`` entry of ``chemical_structure_warnings``, T115). ``structure_completeness`` is the T113 flag of
    this SMILES, counted on the structure PIKAChU parses; a fragment is kept and flagged. An alternative is **not the
    predicted structure**: ``withheld`` states, per consumer, that no scorer or service is run on it (BGC-MAP,
    NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI, Deep-PK), and it draws no SVG.
    """

    model_config = ConfigDict(extra="ignore")

    rank: int = Field(ge=2)
    choices: list[AlternativeChoice]
    smiles: str | None = None
    cyclic_smiles: list[str] = Field(default_factory=list)
    structure_completeness: StructureCompleteness | None = None
    structure_scope: StructureScope | None = None  # T454: a core scaffold, like the headline; None = no SMILES or a report written before it
    method: MethodLabel | None = None  # upstream:raichu@<version> when RAIChU produced the SMILES
    error: str | None = None
    withheld: dict[str, str] = Field(default_factory=dict)


class AlternativesSearch(BaseModel):
    """What Chemical Structure did about the A domains whose predictors disagree (``alternatives_search``, T234, decision D17).

    ``None`` on a record that has no assembly to vary: every route but ``A_ASSEMBLE``, an assembly skipped (``--skip-raichu``,
    ``--engine maspr|antismash``) or RAIChU not having assembled the headline, and in a report written before T234. A record
    where the predictors agree on every A domain has ``domains: []`` and ``combinations: 1``.

    ``combinations`` is the number of distinct substrate combinations the disagreeing domains allow (the product of their
    option counts, the headline's own included). ``cap`` is ``TOOL_DEFAULTS["structure_routing"]["assembly_cap"]`` (8, no
    command-line option). Up to the cap every combination is assembled, the headline's being rank 1, so a BGC costs at most
    ``cap`` RAIChU assemblies; above it **no alternative is assembled**, the headline stands alone and
    ``combinatorial_cap_exceeded`` is true. Since T238 (decision D19) the options are the predictors' own calls first and a
    recorded top-k substrate is added only while the product still fits the cap (``DisagreeingDomain.top_k_skipped`` names the
    ones that did not), so ``combinatorial_cap_exceeded`` is true only when the predictors' own calls alone make more
    combinations than the cap. ``attempted`` is the number of RAIChU runs made for the alternatives,
    ``not_tried`` the combinations that were not assembled (``combinations - 1 - attempted``), ``duplicates_dropped`` the
    attempted ones whose SMILES equals the headline's or an earlier alternative's and so are not listed again.
    """

    model_config = ConfigDict(extra="ignore")

    cap: int = Field(ge=1)
    domains: list[DisagreeingDomain] = Field(default_factory=list)
    combinations: int = Field(ge=1)
    combinatorial_cap_exceeded: bool
    attempted: int = Field(ge=0)
    not_tried: int = Field(ge=0)
    duplicates_dropped: int = Field(ge=0)
    method: MethodLabel  # funsuite-heuristic:assembly-alternatives

    @model_validator(mode="after")
    def _counts_add_up(self) -> AlternativesSearch:
        if (self.combinations > self.cap) != self.combinatorial_cap_exceeded:
            raise ValueError("combinatorial_cap_exceeded must say whether combinations exceeds cap")
        if self.attempted + self.not_tried != self.combinations - 1:
            raise ValueError("attempted + not_tried must equal combinations - 1 (the headline is the other one)")
        if self.combinatorial_cap_exceeded and self.attempted:
            raise ValueError("above the cap no alternative is assembled")
        return self


#: T602 (board decision 68 D-C1, D-C2; the architecture decision of the user, 2026-10-31, "join after both"): what the structure of a BGC is, once BGC Annotate's curated
#: match and Chemical Structure's prediction are both known. ``curated`` (an S1 match: the curated compound set), ``curated_analogue`` (an S2 match: the reference compound, not
#: claimed identical), ``predicted`` (Chemical Structure's assembled structure) or ``none``. The join (``curated_join.py``, ``funsuite curated-join``) writes it; Chemical Structure's
#: own report never holds it.
STRUCTURE_OF_RECORD_BASES = ("curated", "curated_analogue", "predicted", "none")


class CuratedStructure(BaseModel):
    """One curated compound that has a structure, as a structure of record (T602): ``key`` / ``name`` / ``inchikey`` / ``smiles`` / ``formula`` / ``mass`` are T601's compound, ``structure_source``
    says whose structure it is (``mibig``, ``mibig_retired``, ``pubchem_name``), ``structure_origin`` is ``curated:<structure_source>:<accession>`` (the entry the structure comes with: the
    compound's source whose database matches ``structure_source``, else its first) and ``sources`` every entry that names the compound. ``record_id`` / ``label`` / ``claim`` are those of the
    curated match record the compound belongs to. ``structure_conflict`` / ``stereo_discrepancy`` are T597's: another source's structure differs, shown and never resolved silently."""

    model_config = ConfigDict(extra="forbid")

    key: str
    name: str
    inchikey: str | None = None
    smiles: str
    formula: str | None = None
    mass: float | None = None
    structure_source: str
    structure_origin: str
    sources: list[str] = Field(default_factory=list)
    record_id: str
    label: Literal["S1", "S2"]
    claim: Literal["curated_compound_set", "curated_analogue"]
    structure_conflict: bool | None = None
    stereo_discrepancy: bool | None = None
    curated_classes: list[str] = Field(default_factory=list)  # MIBiG's own ``classes`` of the compound (T603), as recorded; ``[]`` = none recorded (or a join made before T603)
    bioactivities: list[CuratedBioactivity] = Field(default_factory=list)  # MIBiG's curated bioactivities of the compound (T601, carried by the join since T604); ``[]`` = none recorded
    evidence: list[CuratedEvidenceItem] = Field(default_factory=list)  # the methods that establish the structure (T601: NMR, mass spectrometry, X-ray ...), carried by the join since T618; ``[]`` = none recorded
    svg: str | None = None  # PIKAChU's drawing of ``smiles`` beside the join (``chemical_structure/curated_structures/<hash>.svg``), relative to the results tree (T618); ``None``: not drawn (``svg_error``) or a join made before T618
    svg_method: MethodLabel | None = None  # ``upstream:pikachu-chem@<version>``: who drew it; ``None`` with ``svg``
    svg_error: str | None = None  # why no drawing was made (a wildcard atom, T113; a SMILES PIKAChU cannot parse or draw; PIKAChU not importable); ``None`` when drawn

    @model_validator(mode="before")
    @classmethod
    def _drop_embedded_drawing(cls, data: Any) -> Any:
        """``svg_content`` is not in the report: the server's merge embeds the text of the ``svg`` file into the merged dataset (T618, ``_embed_curated_svgs``), and a merged dataset
        read back (``funsuite export``) is validated with this model (T721). It is dropped here, so every other unknown key is still refused."""
        if isinstance(data, dict) and "svg_content" in data:
            data = {key: value for key, value in data.items() if key != "svg_content"}
        return data


class StructureOfRecord(BaseModel):
    """The structure of record of one BGC and why (T602): ``basis`` is one of :data:`STRUCTURE_OF_RECORD_BASES`, ``reason`` the sentence that says why (never empty: a basis other than
    ``curated`` says what the curated match did not give), ``record_id`` / ``label`` / ``claim`` the BGC's best curated match record (``null`` where it has none), ``compound_names`` the
    compounds of the record's set (all of them, structured or not) and ``compound_keys`` / ``structure_origins`` those that have a structure. For ``predicted`` the structure is Chemical
    Structure's ``predicted_structure_smiles`` and for ``none`` there is none. ``method`` is ``funsuite-heuristic:structure-of-record`` (the rule is FunSuite's, not a tool's)."""

    model_config = ConfigDict(extra="forbid")

    basis: Literal["curated", "curated_analogue", "predicted", "none"]
    reason: str
    record_id: str | None = None
    label: Literal["S1", "S2", "S3", "S4"] | None = None
    claim: Literal["curated_compound_set", "curated_analogue", "analog_of", "none"] | None = None
    compound_names: list[str] = Field(default_factory=list)
    compound_keys: list[str] = Field(default_factory=list)
    structure_origins: list[str] = Field(default_factory=list)
    method: MethodLabel

    @model_validator(mode="after")
    def _check_basis(self) -> StructureOfRecord:
        if not self.reason:
            raise ValueError("a structure of record says why")
        if self.basis in ("curated", "curated_analogue") and not self.compound_keys:
            raise ValueError("a curated structure of record names the compounds that have a structure")
        if self.basis in ("predicted", "none") and (self.compound_keys or self.structure_origins):
            raise ValueError("only a curated structure of record names curated compounds")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("the structure of record is a FunSuite rule: its method is funsuite-heuristic")
        return self


class CuratedSubstrateCall(BaseModel):
    """A curated A-domain substrate of one predicted A domain (T602 task 4): ``tool`` is ``curated:mibig``, ``score_type`` is ``curated`` (a curated record, no number), ``rank`` is 1 (a curated
    call is placed before every predictor's), ``module`` the curated module's name, ``substrates`` the substrates MIBiG lists for the domain (name, SMILES, ``proteinogenic``) and ``substrate``
    the first of them. A call exists only where the curated module architecture matches the paired genes (:class:`CuratedArchitecture`). It is recorded beside the predictor calls and never
    among them: Chemical Structure's own calls are the benchmark."""

    model_config = ConfigDict(extra="forbid")

    domain_id: str
    locus_tag: str
    module: str | None = None
    substrate: str
    substrates: list[dict[str, Any]] = Field(default_factory=list)
    tool: Literal["curated:mibig"] = "curated:mibig"
    score_type: Literal["curated"] = "curated"
    rank: int = Field(default=1, ge=1)
    entry: str
    evidence_methods: list[str] = Field(default_factory=list)
    method: MethodLabel


class CuratedArchitecture(BaseModel):
    """Whether a record's curated NRPS module architecture matches the predicted A domains (T602 task 4): ``matched`` only when the curated A domains, in module order and each on its mapped gene,
    are the predicted A domains in number and gene order (a conservative rule: any difference gives no substrate call). ``reason`` says why in words, ``curated_a_domains`` and
    ``predicted_a_domains`` count the two sides, ``entry`` is the MIBiG accession read."""

    model_config = ConfigDict(extra="forbid")

    entry: str
    matched: bool
    reason: str
    curated_a_domains: int = Field(ge=0)
    predicted_a_domains: int = Field(ge=0)
    method: MethodLabel


class CuratedReassemblyChoice(BaseModel):
    """One A domain of a curated re-assembly (T617): ``substrate`` is MIBiG's own word for the domain's first substrate (never corrected), ``raichu_substrate`` what RAIChU is told for it at this
    module (``None`` when RAIChU has no name for it: ``drawable`` is then false and ``reason`` says why, and the module is drawn as RAIChU's wildcard, never as another substrate), and
    ``headline_substrate`` the substrate the headline structure used in the same module (``None`` where the record holds no structure)."""

    model_config = ConfigDict(extra="forbid")

    domain_id: str
    locus_tag: str
    module: str | None = None
    substrate: str
    smiles: str | None = None
    raichu_substrate: str | None = None
    drawable: bool
    reason: str | None = None
    headline_substrate: str | None = None


class CuratedReassembly(BaseModel):
    """Chemical Structure's A-domain structure re-assembled with the curated substrates of an S1 or S2 NRPS match (T617, the user's decision of 2026-10-31: in the curated join).

    RAIChU (``funsuite-raichu``) assembled it from the BGC's own antiSMASH region and the predicted A domains, each A domain told MIBiG's substrate (``choices``), with the same call of
    ``RaichuRunner.predict_structure`` that makes the headline and its alternatives (T234): FunSuite builds no chemistry. It is a ranked alternative (``rank`` 1: the first option, ``score_type``
    ``curated``), **never the headline** (``predicted_structure_smiles`` is untouched) and never scored or sent to a service (``withheld``). ``status``: ``assembled`` (``smiles``),
    ``not_assembled`` (``reason``: the route runs no RAIChU, RAIChU drew nothing or not the substrates asked for) or ``not_requested`` (the join was asked to run no re-assembly).
    ``undrawable`` names the MIBiG substrates RAIChU has no name for: their modules are wildcard atoms and ``structure_completeness`` says the structure is partial. ``same_as_headline`` is
    true when RAIChU drew the headline's own molecule."""

    model_config = ConfigDict(extra="forbid")

    entry: str
    status: Literal["assembled", "not_assembled", "not_requested"]
    rank: int = Field(default=1, ge=1)
    score_type: Literal["curated"] = "curated"
    choices: list[CuratedReassemblyChoice] = Field(default_factory=list)
    undrawable: list[str] = Field(default_factory=list)
    smiles: str | None = None
    cyclic_smiles: list[str] = Field(default_factory=list)
    structure_completeness: StructureCompleteness | None = None
    structure_scope: StructureScope | None = None  # T454: a core scaffold, like the headline; None = no SMILES or a report written before it
    same_as_headline: bool | None = None
    reason: str | None = None
    error: str | None = None
    structure_method: MethodLabel | None = None  # upstream:raichu@<version> when RAIChU produced the SMILES
    withheld: dict[str, str] = Field(default_factory=dict)
    method: MethodLabel


class MibigClassOfRecord(BaseModel):
    """The biosynthetic class MIBiG gives the BGC's curated donor (T603, board decision 68): ``classes`` are the ``class:subclass`` strings of ``biosynthesis.classes`` of the MIBiG entry of the BGC's best
    curated match record when that record is S1 or S2 (``entry`` is that entry's accession, ``label`` the record's label). ``classes`` is empty, with the ``reason``, when the best record is S3 or S4, has no
    MIBiG entry (FunBGCs only) or the entry records no class: nothing is inferred from KnownClusterBlast's ``cluster_type``, which Chemical Classification keeps as ``kcb_cluster_type``.
    ``method`` is ``funsuite-heuristic:mibig-biosynthesis-class`` (a retrieval of what the entry records)."""

    model_config = ConfigDict(extra="forbid")

    classes: list[str] = Field(default_factory=list)
    entry: str | None = None
    label: Literal["S1", "S2", "S3", "S4"] | None = None
    record_id: str | None = None
    reason: str | None = None
    method: MethodLabel

    @model_validator(mode="after")
    def _check_class(self) -> MibigClassOfRecord:
        if not self.classes and not self.reason:
            raise ValueError("an empty MIBiG class says why")
        if self.classes and not self.entry:
            raise ValueError("a MIBiG class names the entry it is read from")
        if not self.method.startswith("funsuite-heuristic:"):
            raise ValueError("the MIBiG class is a FunSuite retrieval: its method is funsuite-heuristic")
        return self


class StructureOfRecordEntry(BaseModel):
    """What the join says of one BGC (T602): its :class:`StructureOfRecord`, the :class:`CuratedStructure` list, ``superseded_by_curated`` (Chemical Structure's prediction of the BGC
    is kept for benchmarking and is not its chemistry: ``true`` exactly when the basis is ``curated`` or ``curated_analogue``), the curated substrate calls and the architecture check."""

    model_config = ConfigDict(extra="forbid")

    bgc_id: str
    structure_of_record: StructureOfRecord
    curated_structures: list[CuratedStructure] = Field(default_factory=list)
    superseded_by_curated: bool
    curated_substrate_calls: list[CuratedSubstrateCall] = Field(default_factory=list)
    curated_architecture: CuratedArchitecture | None = None
    curated_reassembly: CuratedReassembly | None = None  # T617: the structure re-assembled with the curated substrates, a ranked alternative; None = none was due
    mibig_class: MibigClassOfRecord | None = None  # the class of the S1/S2 donor (T603); None = a join made before T603

    @model_validator(mode="after")
    def _check_entry(self) -> StructureOfRecordEntry:
        curated = self.structure_of_record.basis in ("curated", "curated_analogue")
        if self.superseded_by_curated != curated:
            raise ValueError("superseded_by_curated is true exactly when the basis is curated or curated_analogue")
        if curated != bool(self.curated_structures):
            raise ValueError("curated_structures are listed exactly for a curated basis")
        return self


class StructureOfRecordReport(BaseModel):
    """``chemical_structure/structure_of_record.json`` (T602): the join of Chemical Structure's report and BGC Annotate's, written by ``funsuite curated-join`` once both have ended. It is
    a file of its own: Chemical Structure's report is byte for byte what Chemical Structure wrote, and the join never rewrites it. ``structure_report_sha256`` and
    ``annotate_report_sha256`` are the digests of the two inputs it was made from: a reader refuses the file when either input has changed since (``stale``). ``counts`` is the number of BGCs
    by basis, ``benchmark`` says what ``curated_vs_predicted.tsv`` holds (rows, the fingerprint used)."""

    model_config = ConfigDict(extra="forbid")

    sample_id: str
    created_at: str
    structure_report_sha256: str
    annotate_report_sha256: str
    entries: list[StructureOfRecordEntry] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    benchmark: dict[str, Any] = Field(default_factory=dict)
    reassembly: dict[str, Any] = Field(default_factory=dict)  # T617: what the join did about the curated re-assemblies (status, interpreter, counts); {} = a join made before it
    rule_version: str
    method: MethodLabel
    metadata: dict[str, Any] = Field(default_factory=dict)  # T651: the code that wrote it (funsuite_commit, funsuite_dirty, funsuite_dirty_files); {} = a join made before it


class TierAStructurePrediction(BaseModel):
    """Tier A (Tractable Assembly Line) chemical structure prediction for a BGC.

    ``structure_completeness`` (T113) says whether ``predicted_structure_smiles`` is a whole
    molecule; ``None`` for a BGC without a SMILES and for reports written before T113. For a
    ``partial`` structure ``bgc_map_match_score`` stays ``None`` and
    ``metadata["withheld"]["bgc_map"]`` holds the reason (BGC-MAP was not run on it).

    ``cores`` (T227) is the routing evidence of the BGC's core proteins, one :class:`CoreEvidence` each: ``None``
    in a report written before it (the evidence was not harvested), a list (empty when no routing tool named a
    core) in one written after.

    ``structure_route``, ``route_reasons``, ``mixed_locus``, ``tailoring_modelled`` and ``route_method`` (T228) are
    the structure routing of the BGC (``structure_routing.py``): each core's route rolled up to the locus
    (``REVIEW`` > ``B_CLASS`` > ``B_HOMOLOGY`` > ``A_PARTIAL`` > ``A_ASSEMBLE``, tailoring cores left out),
    why, and whether the scaffold-forming cores' routes differ. Since T233 the route **drives the engines**
    (``structure_routing.plan_engines``): RAIChU runs only when the locus route is ``A_ASSEMBLE``, the A-domain
    predictors' calls are recorded for an ``A_ASSEMBLE`` locus and for the NRPS-like cores of an ``A_PARTIAL`` one, the
    RiPP precursor hunter runs for an ``A_PARTIAL`` RiPP, and nothing runs for ``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW``
    and ``SKIP``. ``tractability_tier`` is a **derived alias** of the route (``"Tier A"`` for ``A_ASSEMBLE`` and
    ``A_PARTIAL``, ``"Bypassed"`` for the rest), kept until the next minor version (0.2.0): it is never set on its own,
    and an older report keeps the tier it was stored with. ``structure_source`` says where the SMILES came from:
    ``assembled`` (RAIChU assembled it, which only an ``A_ASSEMBLE`` locus allows) or ``none``; ``None`` in a report
    written before T233. ``None`` / empty route fields in a report written before T228: a consumer never infers a route
    from a missing one.

    ``structure_scope`` (T454, board decision 56 Q9.2) says what ``predicted_structure_smiles`` is: a ``core_scaffold`` while ``tailoring_modelled`` is ``False`` (always: RAIChU performs only the reactions it is given and
    FunSuite declares none), a ``tailored_product`` for a structure whose tailoring was modelled (no version writes one). ``structure_completeness`` says only that the SMILES has no wildcard atom, so "complete" never
    meant "the final metabolite"; Chemical Classification and Bioactivity & Properties copy the scope into their records (``tool_scope.carried_route``) and their classes and properties are of the scaffold. ``structure_scope``
    is ``None`` for a record that holds no SMILES and for a report written before T454 (never inferred from ``tailoring_modelled``, whose ``False`` default a report without the key also carries);
    ``structure_scope_method`` is ``funsuite-heuristic:structure-scope`` when it is set. A record without a scope leaves both keys out of its serialised form.

    ``analog_hit`` and ``hint_smiles`` (T229) are two separate records of what a BGC offers in place of a structure:
    the closest characterised cluster **by name** (:class:`AnalogHit`: MIBiG's KnownClusterBlast top hit and FunBGCeX's
    Similar BGC, no structure) and antiSMASH's own core structure (:class:`HintSmiles`: collinearity assumed, never
    scored). Both are recorded for every route that has one, and neither ever fills ``predicted_structure_smiles`` or
    reaches a scorer. ``[]`` when the BGC has none and in a report written before T229.

    ``structure_alternatives`` and ``alternatives_search`` (T234, decision D17) are what an ``A_ASSEMBLE`` locus records where
    its predictors **disagree** about a substrate: the other assemblies RAIChU makes from the options each disagreeing A domain
    offers, up to ``assembly_cap`` assemblies in all (``[]`` when the predictors agree, above the cap, on every other route and
    in a report written before T234), and the search itself (the disagreeing domains and their options, the number of
    combinations, whether the cap was exceeded, how many were assembled; ``None`` when there is no assembly to vary). The
    headline ``predicted_structure_smiles`` is unchanged and is rank 1; an alternative is never scored, classified or
    sent to a service (:class:`StructureAlternative`).

    ``funbgcex_ripp_calls`` (T372, decision 42) is FunBGCeX's own RiPP precursor call (:class:`FunbgcexRippCall`: its
    ``RiPP PP`` protein, the repeat and the count it wrote, the UstY homologues of the cluster), carried by the record of
    an ``A_PARTIAL`` RiPP for which no antiSMASH region GenBank was found, so the precursor hunter had nothing to read
    (T355's ``ripp-hunter`` warning says so). Read from FunBGCeX's analysis file, never computed: no core peptide, family
    or cleavage position comes with it. ``None`` on every other record (the hunter read a region, or the route planned
    no hunter) and in a report written before T372; ``[]`` when the BGC holds no FunBGCeX cluster with a ``RiPP PP``.

    Why a tool gave the record nothing (T430, decision 52) is in ``metadata``, only when the tool was meant to run for the
    record and did not, in the way of Chemical Classification's ``<tool>_error`` keys: ``metadata["bgc_map_error"]`` (an
    ``A_ASSEMBLE`` record that holds a SMILES and has no BGC-MAP score: ``skipped (--skip-bgc-map)``, or the report's
    ``bgc_map_warnings`` text for the BGC and the run-wide ones), ``metadata["raichu_error"]`` (RAIChU did not run for an
    ``A_ASSEMBLE`` record: ``skipped (--skip-raichu)`` or ``skipped (--engine <engine> runs no RAIChU)``; a RAIChU that ran
    and failed says so in ``raichu_details["error"]``), ``metadata["ripp_hunter_error"]`` (the precursor hunter did not run
    for a RiPP the route sent to it: ``skipped (--skip-ripp)`` or the ``ripp-hunter`` warning's text) and
    ``metadata["paras_requested"]`` (``True`` on every record of a run that asked for PARAS, absent otherwise). All four are
    absent from a report written before T430, and the web then says the record gives no reason.
    """

    model_config = ConfigDict(extra="ignore")

    bgc_id: str
    consensus_class: str
    tractability_tier: str = "Tier A"  # "Tier A" or "Bypassed": since T233 a derived alias of structure_route (kept until 0.2.0)
    status: (
        str  # "Eligible - Processed", "Bypassed - Non-tractable assembly line", etc.
    )
    a_domains: list[ADomainFeature] = Field(default_factory=list)
    predicted_monomer_sequence: list[str] = Field(default_factory=list)
    predicted_structure_smiles: str | None = None
    predicted_structure_cyclic_smiles: list[str] = Field(default_factory=list)
    structure_completeness: StructureCompleteness | None = None
    raichu_pathway_svg: str | None = None
    raichu_product_svg: str | None = None
    raichu_details: dict[str, Any] = Field(default_factory=dict)
    bgc_map_match_score: float | None = None  # Cross-attention matching probability P(SMILES | BGC)
    method: MethodLabel | None = None
    cores: list[CoreEvidence] | None = None  # routing evidence per core protein (T227); None = a report written before it
    structure_route: StructureRoute | None = None  # the locus route (T228); None = a report written before it
    route_reasons: list[RouteReason] = Field(default_factory=list)
    mixed_locus: bool | None = None  # the scaffold-forming cores' routes differ (T228)
    tailoring_modelled: bool = False  # always False: no tailoring reaction is declared (T228)
    route_method: MethodLabel | None = None  # funsuite-heuristic:structure-routing
    analog_hit: list[AnalogHit] = Field(default_factory=list)  # the closest characterised cluster, names only (T229)
    hint_smiles: list[HintSmiles] = Field(default_factory=list)  # antiSMASH's core structure, never used (T229)
    structure_source: Literal["assembled", "none"] | None = None  # where predicted_structure_smiles came from (T233); None = a report written before it
    structure_scope: StructureScope | None = None  # what predicted_structure_smiles is (T454): a core_scaffold while no tailoring is modelled; None = no SMILES, or a report written before it (never inferred)
    structure_scope_method: MethodLabel | None = None  # funsuite-heuristic:structure-scope when structure_scope is set (T454)
    structure_alternatives: list[StructureAlternative] = Field(default_factory=list)  # other assemblies where predictors disagree (T234); never scored
    alternatives_search: AlternativesSearch | None = None  # the disagreeing domains, the combinations and the cap (T234); None = no assembly to vary
    funbgcex_ripp_calls: list[FunbgcexRippCall] | None = None  # FunBGCeX's own RiPP precursor call where the hunter had no region (T372); None = not read
    # T602: the join's answer (`curated_join.py`), put into the DATASET by the server's merge and never written by Chemical Structure: the structure of record of the BGC, its curated
    # structures, whether this prediction is superseded (a benchmark only), the curated substrate calls and the architecture check. None = no join was made (a report as Chemical Structure
    # wrote it, an older tree): left out of the serialised record, so Chemical Structure's report is byte for byte what it was.
    structure_of_record: StructureOfRecord | None = None
    curated_structures: list[CuratedStructure] | None = None
    superseded_by_curated: bool | None = None
    curated_substrate_calls: list[CuratedSubstrateCall] | None = None
    curated_architecture: CuratedArchitecture | None = None
    # T617: the structure re-assembled with the curated substrates (a ranked alternative, never the headline)
    curated_reassembly: CuratedReassembly | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_serializer(mode="wrap")
    def _leave_out_the_join(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """The six T602/T617 fields only when the join was made, and the two T454 fields only when the record holds a SMILES: Chemical Structure's own report serialises as before for every record that holds none."""
        data = handler(self)
        if isinstance(data, dict):
            for key in ("structure_of_record", "curated_structures", "superseded_by_curated", "curated_substrate_calls", "curated_architecture", "curated_reassembly"):
                if data.get(key) is None:
                    data.pop(key, None)
            for key in ("structure_scope", "structure_scope_method"):  # T454: only a record that holds a SMILES has a scope
                if data.get(key) is None:
                    data.pop(key, None)
        return data


#: The ids FunBGCeX writes in its ``Similar BGC`` column: entries of the FunBGCs database it ships
#: (``FBGC#####`` for a cluster, ``FPROT#####`` for a protein), which FunBGCeX's own report links to
#: ``http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/<id>.html``. Neither is a MIBiG accession.
FUNBGCS_ACCESSION_PATTERN = re.compile(r"^(?:FBGC|FPROT)\d+$")


def is_funbgcs_accession(accession: object) -> bool:
    """True when ``accession`` is an id of the FunBGCs database (``FBGC#####`` / ``FPROT#####``).

    Reports written before T134 stored FunBGCeX's entry in ``mibig_top_hit``; this is how a reader
    recognises one there (it is never a MIBiG accession, ``BGC#######.<version>``).
    """
    return isinstance(accession, str) and FUNBGCS_ACCESSION_PATTERN.match(accession) is not None


class FunbgcsSimilarBgc(BaseModel):
    """FunBGCeX's own "Similar BGC" of one BGC: an entry of the FunBGCs database (T134).

    The three ``allBGCs.csv`` columns ``Similar BGC``, ``Metabolite from similar BGC`` and
    ``Similarity score``, unchanged. It is not a MIBiG hit and never enters ``mibig_top_hit``.
    """

    model_config = ConfigDict(extra="ignore")

    accession: str
    description: str = ""
    similarity: float | None = None
    method: MethodLabel | None = None


#: The ``<tool>`` of the ``method`` of a CASSIS prediction antiSMASH made itself (``--cassis``, T258, T259):
#: ``upstream:antismash-cassis@<antiSMASH version>``. Named apart from the standalone ``cassis.pl``
#: (``upstream:cassis@<clone commit>``, T33): both implement CASSIS (Wolf et al. 2016), and they do not always agree.
ANTISMASH_CASSIS_TOOL = "antismash-cassis"
#: The ``<tool>`` of the standalone ``cassis.pl`` (``upstream:cassis@<clone commit>``, ``parsers/cassis.py``).
CASSIS_PL_TOOL = "cassis"
#: The two ``<tool>`` parts a ``CassisBoundaryEvidence.method`` may carry.
CASSIS_BOUNDARY_TOOLS = (ANTISMASH_CASSIS_TOOL, CASSIS_PL_TOOL)


class CassisBoundaryEvidence(BaseModel):
    """One CASSIS prediction of a gene cluster's borders around one anchor gene (T259).

    Two implementations write it, told apart by ``method``: antiSMASH's own CASSIS module (``--cassis``, the
    ``full`` profile, T258), which takes every antiSMASH core gene as an anchor
    (``upstream:antismash-cassis@<antiSMASH version>``, read from ``records[].modules["antismash.detection.cassis"]``),
    and the standalone ``cassis.pl`` (``upstream:cassis@<clone commit>``, T33), run for the anchors given to
    ``funsuite cassis``. ``source_tool`` and ``source_id`` name the tool prediction of ``ConsolidatedBGC.tool_predictions``
    the record came with: the antiSMASH region that holds the subregion, or the ``CASSIS`` cluster itself.

    It is boundary evidence, not a tool prediction: it adds no BGC, counts toward no consensus tier and moves no border
    (an antiSMASH region already spans the subregions antiSMASH kept, and of the clusters ``cassis.pl`` reports for one
    anchor the one with the most genes is a ``CASSIS`` tool prediction in its own right, T369). Nothing is dropped here:
    where the two implementations, or two predictions of one, delimit the same anchor, every one is listed, the
    ``cassis.pl`` clusters that are not the anchor's ``CASSIS`` prediction with that prediction's ``source_id``. Every
    value is the tool's; coordinates are 1-based inclusive (antiSMASH's 0-based, end-exclusive location is converted in
    its parser). Unknown keys are refused (``extra="forbid"``): the record is new with T259, and reports written before
    it need not load (decision 30).
    """

    model_config = ConfigDict(extra="forbid")

    #: Locus tag of the anchor gene: antiSMASH's ``label`` qualifier, ``cassis.pl``'s ``--anchor``.
    anchor: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    #: Outer gene of each border: antiSMASH's ``gene_left`` / ``gene_right``; ``cassis.pl``'s ``<first>`` / ``<last>``
    #: (a promoter shared by two divergent genes cut to its outer gene, cassis.pl lines 2027-2028).
    first_gene: str
    last_gene: str
    method: MethodLabel
    #: ``tool_name`` of the tool prediction it came with: ``antiSMASH_8`` or ``CASSIS``.
    source_tool: Literal["antiSMASH_8", "CASSIS"]
    #: ``original_id`` of that prediction: the antiSMASH region (``region004``) or the anchor's ``CASSIS`` prediction
    #: (``<anchor>:<first>_to_<last>``, the cluster with the most genes, T369; for that cluster its own name).
    source_id: str
    #: antiSMASH only: ``True`` when antiSMASH kept the prediction as a subregion of its region (it is in
    #: ``areas[].subregions`` and carries ``subregion_number``), ``False`` when its containment filter dropped it
    #: (``filter_subregions``: a prediction lying wholly inside a larger one for the same anchor); ``None`` for a
    #: ``cassis.pl`` prediction, which belongs to no antiSMASH region.
    in_antismash_region: bool | None = None
    #: What the tool wrote beyond the fields above, unchanged: antiSMASH's qualifiers (``abundance``, ``motif_score``,
    #: ``note``, ...) and its serialised ``location``; ``cassis.pl``'s promoter numbers and border motifs.
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("method")
    @classmethod
    def _cassis_method(cls, value: str) -> str:
        tool = value.split("@", 1)[0].removeprefix("upstream:")
        if not value.startswith("upstream:") or tool not in CASSIS_BOUNDARY_TOOLS:
            raise ValueError(
                f"a CASSIS boundary's method is upstream:{ANTISMASH_CASSIS_TOOL}@<version> or "
                f"upstream:{CASSIS_PL_TOOL}@<commit>, not {value!r}"
            )
        return value

    @model_validator(mode="after")
    def _check_span(self) -> CassisBoundaryEvidence:
        if self.start > self.end:
            raise ValueError(f"CASSIS boundary of anchor {self.anchor}: start {self.start} > end {self.end}")
        return self


class ReferenceFamilyMember(BaseModel):
    """One MIBiG entry in the BiG-SCAPE family of a consolidated BGC (T451, audit C12, decision 56).

    Every value is BiG-SCAPE's: ``family_id`` is the family BiG-SCAPE put a staged record of the BGC and this entry in
    (``FAM_xxxxx``, a number that repeats only for the same input in the same order), ``distance`` / ``jaccard`` /
    ``adjacency`` / ``dss`` are the pair BiG-SCAPE wrote between that record and the entry (``distance < cutoff``), and
    are ``None`` when the entry is in the family through another record (BiG-SCAPE's families are not cliques).
    ``via_records`` are the staged records (``<tool>_<scaffold>_<original id>``) of the BGC's tool predictions whose
    family holds the entry, ``via_tools`` their tools.
    """

    model_config = ConfigDict(extra="ignore")

    accession: str = Field(pattern=r"^BGC\d{7}$")
    family_id: str
    distance: float | None = Field(default=None, ge=0.0)
    jaccard: float | None = None
    adjacency: float | None = None
    dss: float | None = None
    via_records: list[str] = Field(default_factory=list)
    via_tools: list[str] = Field(default_factory=list)


class ReferenceFamily(BaseModel):
    """The MIBiG entries in the BiG-SCAPE family of a consolidated BGC's tool predictions, at the run's cutoff (T451).

    What a single genome reports where a cohort reports a ``gcf_id``: BiG-SCAPE compared the genome's candidates with the
    antiSMASH-processed MIBiG set (``mibig_version``) and the BGC's family holds these entries. It is evidence of
    similarity in BiG-SCAPE's own terms (domain content, order, adjacency, sequence similarity), not an identification.
    ``None`` on the BGC means no entry shares a family with it at ``cutoff`` or the run did not compare with references
    (``metadata.bigscape.mibig_version`` says which).
    """

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel
    mibig_version: str
    cutoff: float = Field(gt=0.0)
    family_ids: list[str] = Field(default_factory=list)
    references: list[ReferenceFamilyMember] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_members(self) -> ReferenceFamily:
        if not self.references:
            raise ValueError("a reference family holds at least one MIBiG entry (a BGC with none has reference_family null)")
        return self


# ---------------------------------------------------------------------------
# An f-BGM call that nothing supports is evidence, not a BGC, on a Gene Prediction Starship (T641)
# ---------------------------------------------------------------------------

#: ``method`` of the rule that keeps a lone f-BGM call as evidence only (T641) and of the records it makes: FunSuite's own decision, never f-BGM's.
FBGM_EVIDENCE_ONLY_METHOD = heuristic_method("fbgm-step0-evidence-only")


class FbgmEvidenceOnly(BaseModel):
    """One f-BGM prediction kept as **evidence only** on a Gene Prediction sequence (T641, the user's decision of 2026-11-01, "Rule now, calibrate later").

    f-BGM keeps the peptides whose score reaches the 0.99 quantile of the scores of **its own input** (``pred_score_top_ratio`` 0.01), so on a Starship of
    a few dozen genes the bar sits at the best-scoring gene whatever its absolute score: SSB000756.1's call was one transposase peptide (confidence 0.0006)
    and SSB000352.1's one ankyrin-repeat peptide (0.0022). For an input that came from Gene Prediction (``metadata.input_from_step`` ``gene_prediction``), an f-BGM call
    that **no other BGC Mining detector's prediction overlaps** and that names **no putative core enzyme** is therefore not made a consensus BGC; it is kept
    here, with everything f-BGM wrote for it. It is never a detection FunSuite reports as a BGC; no gene origin, tool prediction, class, tier or count carries it.
    ``start`` / ``end`` are 1-based inclusive. The record is f-BGM's own output read as it was (``method`` of the call: ``tool_method``); ``method`` and
    ``rule_version`` are the FunSuite rule that set it aside.
    """

    model_config = ConfigDict(extra="ignore")

    tool_name: str = "f-BGM"
    original_id: str
    scaffold: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    genes: list[str] = Field(default_factory=list)
    pep_count: int | None = None
    confidence_score_mean: float | None = None
    confidence_score_max: float | None = None
    putative_core_enzyme: dict[str, list[str]] = Field(default_factory=dict)
    pfam_domains: dict[str, list[str]] = Field(default_factory=dict)
    raw_class: str
    tool_method: MethodLabel | None = None
    run_dir: str | None = None
    method: MethodLabel = FBGM_EVIDENCE_ONLY_METHOD
    rule_version: str
    reason: str


class FbgmEvidenceOnlyMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["fbgm_evidence_only"]`` (T641): the rule and the f-BGM calls it kept as evidence, written for every consolidation of a Gene Prediction input.

    ``enabled`` is ``TOOL_DEFAULTS["fbgm_step0_evidence_only"]["enabled"]``; ``records`` is empty when the rule set nothing aside (every f-BGM call was supported
    by another detector or named a core enzyme, f-BGM called nothing, or the rule is off). Absent: the input was not Gene Prediction's output (the rule never applies to
    it: f-BGM and every genome input are unchanged) or the report was written before T641.
    """

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel = FBGM_EVIDENCE_ONLY_METHOD
    rule_version: str
    enabled: bool
    rule: str
    records: list[FbgmEvidenceOnly] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# How the MIBiG search covered each BGC (T444)
# ---------------------------------------------------------------------------

#: ``method`` of the per-BGC MIBiG search status (T444): FunSuite's own account of what its search sent to DIAMOND for the BGC, never a tool's output.
MIBIG_SEARCH_STATUS_METHOD = heuristic_method("mibig-search-status")

#: What the MIBiG search did for one tool prediction (and, rolled up, for one BGC): ``searched`` (at least one protein of it was sent to DIAMOND; a BGC with no
#: ranked hit is then "searched, no hit"), ``no_query_proteins`` (no protein could be sent: nothing was searched, so no hit is not an answer) or
#: ``skipped_parser_hit`` (the prediction already carried a MIBiG hit of its own tool, antiSMASH's KnownClusterBlast, and was not searched again).
MibigSearchState = Literal["searched", "no_query_proteins", "skipped_parser_hit"]


class MibigUntranslatableCds(BaseModel):
    """A CDS the MIBiG search could not send to DIAMOND for lack of a protein (``MibigPredictionSearch.untranslatable_cds``, T444).

    ``cds`` is the CDS's name (``/locus_tag``, else ``/gene``, ``/protein_id``), ``source`` where it was read (``region_gbk`` or ``assembly``) and ``reason`` why
    it has no protein, in the producer's words: the CDS has no ``/translation`` and ``consolidation.genome_io.derive_cds_translation`` (the package's one
    translator: Biopython's own translation of the CDS in transcript order, with its ``/codon_start`` and ``/transl_table``) gave none either.
    """

    model_config = ConfigDict(extra="ignore")

    cds: str
    source: str
    reason: str


class MibigPredictionSearch(BaseModel):
    """What the MIBiG search did for one tool prediction of a BGC (``MibigBgcSearch.predictions``, T444).

    The counts are those of ``search.diagnostics.per_bgc`` of ``consolidated/<sample>_mibig_blast.json``: ``query_proteins`` were sent to DIAMOND, the others
    were not (``dropped_no_translation`` CDS with no protein, listed in ``untranslatable_cds`` with why; ``dropped_too_short`` under the 10-residue floor;
    ``dropped_duplicate_name`` a name seen twice). They are ``None`` for ``skipped_parser_hit``, where nothing was extracted. ``reason`` says why nothing was
    sent when ``status`` is ``no_query_proteins``. ``bgc_key`` is the key of the prediction in the search's query ids and in that summary.
    """

    model_config = ConfigDict(extra="ignore")

    bgc_key: str
    tool_name: str
    original_id: str
    status: MibigSearchState
    reason: str | None = None
    protein_source: str | None = None
    query_proteins: int | None = None
    dropped_no_translation: int | None = None
    dropped_too_short: int | None = None
    dropped_duplicate_name: int | None = None
    untranslatable_cds: list[MibigUntranslatableCds] = Field(default_factory=list)
    region_gbk_problem: str | None = None
    parser_hit_accession: str | None = None


class MibigBgcSearch(BaseModel):
    """``ConsolidatedBGC.mibig_search`` (T444): whether the MIBiG search covered the BGC, so "no hit" is told apart from "not searched".

    The BGC's ``status`` rolls up its tool predictions' (``predictions``): ``searched`` when at least one was searched, else ``skipped_parser_hit`` when one
    kept its own tool's MIBiG hit, else ``no_query_proteins`` (the BGC's ``reason`` is then the first prediction's). A BGC with no ``mibig_top_hit`` and the
    status ``searched`` is "searched, no hit"; with ``no_query_proteins`` it was not searched, and that is no answer. ``null`` on the BGC is "not recorded":
    a report written before T444, a search that was skipped or one of a BGC with no tool prediction; it is never
    inferred from the hit.
    """

    model_config = ConfigDict(extra="ignore")

    status: MibigSearchState
    reason: str | None = None
    method: MethodLabel = MIBIG_SEARCH_STATUS_METHOD
    predictions: list[MibigPredictionSearch] = Field(default_factory=list)


class ConsolidatedBGC(BaseModel):
    """Unified consensus BGC synthesizing predictions from across the tool ensemble."""

    model_config = ConfigDict(extra="ignore")

    consolidated_id: str
    scaffold: str
    consensus_class: str
    # The evidence tier (T443 part d, board decisions 56 and 77): ``multi_evidence``, ``single_evidence`` or ``anchor_only``
    # (:data:`EvidenceTier`), from the detector types of the genes of the BGC's core. A report written before part (d) holds the
    # tool-count words ``High`` / ``Medium`` / ``Low`` (:data:`LEGACY_TIER_WORDS`) and no ``tier_rule_version``: read as recorded.
    consensus_tier: str
    max_start: int
    max_end: int
    organism: str | None = None
    strain: str | None = None
    # The span of the first ``cassis.pl`` (``CASSIS``) prediction of the BGC (T33; an anchor's one prediction is its
    # cluster with the most genes, T369); antiSMASH's own CASSIS
    # predictions are not copied here: every CASSIS prediction, of either implementation, is in
    # ``cassis_boundary_evidence`` (T259).
    cassis_boundaries: tuple[int, int] | None = None
    # Every CASSIS prediction that came with the BGC's tool predictions, sorted by start, end, anchor and method (T259).
    cassis_boundary_evidence: list[CassisBoundaryEvidence] = Field(default_factory=list)
    genes: list[GeneFeature] = Field(default_factory=list)
    # The two nested extents of the BGC (T443 part b): ``max_start`` / ``max_end`` and ``genes`` are the envelope, as ever;
    # ``envelope`` says it as an extent and ``core`` is the core extent. ``null`` is "not recorded" (a report written before
    # part (b)): a step then reads the envelope, as it always did, and says so. Never inferred from the genes.
    envelope: EnvelopeExtent | None = None
    core: CoreExtent | None = None
    # Splitting (T443 part c, board decisions 56 and 57): a consensus BGC that holds two or more independent core anchors becomes
    # several BGCs; each part names the id the whole would have had (``split_from``). ``split_rule_version`` is recorded on every
    # BGC the rule ran on (an unsplit one has ``split_from`` ``null``), ``anchors`` are the BGC's scaffold-forming core genes with
    # their antiSMASH protoclusters, hybrid candidates and curated entries. ``null`` is "not recorded" (a report written before
    # part (c)); ``[]`` is "the BGC has no anchor".
    split_from: str | None = None
    split_rule_version: str | None = None
    anchors: list[BgcAnchor] | None = None
    # How ``consensus_tier`` was made (T443 part d): the version of the tier rule and the detector types it counted. ``null`` is "not recorded"
    # (a report written before part (d), whose tier is a tool-count word): never inferred from the genes.
    tier_rule_version: str | None = None
    tier_basis: TierBasis | None = None
    tool_predictions: list[ToolEvidence] = Field(default_factory=list)
    mobilome: MobilomeContext
    # BiG-SCAPE's gene cluster family of one of the BGC's tool predictions. Written only for a cohort run of two or more
    # genomes (T451, decision 56): one genome's families are made of its own candidates, so a single genome reports
    # ``reference_family`` instead. A report written before T451 may hold a ``gcf_id`` from one genome and loads unchanged.
    gcf_id: str | None = None
    # The MIBiG entries in the BiG-SCAPE family of the BGC (T451); ``null``: none, or the run compared with no references.
    reference_family: ReferenceFamily | None = None
    # Free-form ``MibigHit`` record (see docs/data_dictionary.md §5); its optional
    # ``method`` key follows the same vocabulary as ``MethodLabel``. Only a MIBiG reference
    # cluster (antiSMASH's KnownClusterBlast or FunSuite's search) is written here since T134;
    # a report written before it may hold FunBGCeX's FunBGCs entry (``FBGC#####``) in this field
    # and still loads unchanged (``is_funbgcs_accession`` tells one apart).
    mibig_top_hit: dict[str, Any] | None = None
    # Whether the MIBiG search covered this BGC (T444): ``searched``, ``no_query_proteins`` (nothing was sent to DIAMOND, so no ``mibig_top_hit`` is no
    # answer) or ``skipped_parser_hit``, with each tool prediction's own status. ``null`` is "not recorded" (a report written before T444, a skipped
    # search): never inferred from ``mibig_top_hit``.
    mibig_search: MibigBgcSearch | None = None
    # FunBGCeX's own "Similar BGC": an entry of the FunBGCs database, not of MIBiG (T134).
    funbgcs_similar_bgc: FunbgcsSimilarBgc | None = None
    structure_prediction: TierAStructurePrediction | None = None
    chemical_classification: ChemicalClassification | None = None
    bioactivity_properties: BioactivityProperties | None = None
    # BGC Annotate's summary of the BGC (T263, spec §2.2): never written by the consolidation (``null`` in
    # ``fungi_bgc_consolidated.json``); the server's merge puts it here from ``bgc_annotate/bgc_annotate.json``.
    annotation: BgcAnnotationSummary | None = None
    method: MethodLabel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("mibig_top_hit")
    @classmethod
    def _validate_mibig_hit_method(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is not None and value.get("method") is not None:
            validate_method_label(value["method"])
        return value


class BigscapeEdge(BaseModel):
    """One pair of the BiG-SCAPE run's ``<bin>_c<cutoff>.network`` files (T48).

    Every value is upstream's: BiG-SCAPE writes only the pairs whose ``distance`` is below the
    run's cutoff (``distance < cutoff``). ``source`` / ``target`` are staged records
    (``<tool>_<scaffold>_<original id>``); ``source_bgc`` / ``target_bgc`` name the
    ``consolidated_id`` holding each record, or ``None`` when no consolidated BGC does.
    """

    model_config = ConfigDict(extra="ignore")

    source: str
    target: str
    distance: float = Field(ge=0.0)
    jaccard: float
    adjacency: float
    dss: float
    bin: str
    source_bgc: str | None = None
    target_bgc: str | None = None


# ---------------------------------------------------------------------------
# Step status levels (T452, audit C19, Claude Science Q9.4)
#
# Each of the five steps writes ONE word for itself in its own report (``step_status``): ``complete`` (every asked tool returned
# a result for every eligible item), ``degraded`` (the output was made, but at least one eligible item lacks a result from an
# asked tool: the counts and the reasons the step recorded say which) or ``failed`` (no output was made, or a required tool
# failed). A tool the run did not ask for is ``not_requested`` and never degrades the step. The level and its counts are read
# from what the step already records (``metadata.<tool>_error``, ``metadata.withheld``, the tool runs); nothing is inferred, and a
# report written before the field has ``step_status`` ``None``, which is "not recorded" (never ``complete``).
# ---------------------------------------------------------------------------

STEP_STATUS_LEVELS: tuple[str, ...] = ("complete", "degraded", "failed")
StepStatusLevel = Literal["complete", "degraded", "failed"]

#: How one tool fared over the items it was asked about: ``answered`` (a result for every eligible item), ``degraded`` (for some),
#: ``failed`` (for none), ``no_items`` (asked, but no item was eligible: nothing to give it) and ``not_requested`` (the run did not
#: ask for it: an opt-in tool left off, or ``--skip-<tool>``).
StepToolState = Literal["answered", "degraded", "failed", "no_items", "not_requested"]

#: What one item of a step's tools is: a BGC (Chemical Structure, Chemical Classification, Bioactivity & Properties), one run of an
#: annotator or a mining tool (BGC Annotate, BGC Mining: no per-item counts).
StepStatusUnit = Literal["bgc", "tool_run"]

#: ``method`` of a ``StepStatus``: the level is a FunSuite rule over what the step recorded, never a tool's output.
STEP_STATUS_METHOD = "funsuite-heuristic:step-status"

#: The label a REST answer carries: the answer depends on what the server held when it was asked, so it cannot be repeated.
REST_NOT_REPRODUCIBLE_NOTE = (
    "REST service: the answer depends on the server's data at the time of the request and cannot be reproduced; "
    "response_sha256 identifies the response FunSuite received."
)

_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

#: How a ClassyFire answer was matched to the structure FunSuite asked about (T462, board decision 57), the value of ``matched_on`` in
#: ``metadata.classyfire`` of a Chemical Classification record: ``exact_inchikey`` (the entity answered is the one of the InChIKey asked
#: for) or ``stereo_free_inchikey`` (the service answered the entity of the structure WITHOUT its stereochemistry: the first block of the
#: InChIKey is the same and the second is the standard stereo-free ``UHFFFAOYSA``). A record written before T462 has no ``matched_on``:
#: that is "not recorded" and is never inferred.
CLASSYFIRE_MATCHED_ON: tuple[str, ...] = ("exact_inchikey", "stereo_free_inchikey")
ClassyFireMatchedOn = Literal["exact_inchikey", "stereo_free_inchikey"]

#: The one sentence every view and export says about a ClassyFire class that is of the compound without stereochemistry (the web's
#: ``STEREO_FREE_CLASS_TEXT`` is this text; ``dataIngestion.test.mjs`` compares them).
CLASSYFIRE_STEREO_FREE_TEXT = (
    "ClassyFire's class of the compound without stereochemistry (the service has no entry for this stereoisomer)"
)


class RestResponse(BaseModel):
    """The provenance of one answer of a REST service (ClassyFire, Deep-PK): ``reproducible`` is always ``False``.

    ``response_sha256`` is the SHA-256 of the response body exactly as received (the body of the HTTP answer that held the result: for
    ClassyFire the entity answer, or the finished query answer; for Deep-PK the final poll of the job, shared by the molecules of
    one job), ``response_bytes`` its size, ``server_header`` the HTTP ``Server`` header verbatim when the service sent one and
    ``service_version`` the version the service itself states in its answer (ClassyFire: ``classification_version``; Deep-PK states
    none, so ``None``, never the retrieval date). An answer served from a cache entry written before T452 has no hash: it is ``None``
    and ``note`` says why. Nothing here is computed by FunSuite but the hash.
    """

    model_config = ConfigDict(extra="ignore")

    reproducible: Literal[False] = False
    service: str
    source: str | None = None
    http_status: int | None = None
    response_sha256: str | None = None
    response_bytes: int | None = Field(default=None, ge=0)
    server_header: str | None = None
    service_version: str | None = None
    retrieved_at: str | None = None
    note: str | None = None

    @field_validator("response_sha256")
    @classmethod
    def _check_sha256(cls, value: str | None) -> str | None:
        if value is not None and not _SHA256_PATTERN.match(value):
            raise ValueError("response_sha256 is 64 lower-case hexadecimal digits")
        return value


class RestServiceSummary(BaseModel):
    """What a step says about the REST service one of its tools used (``StepToolStatus.rest``): the answers it received, how many of
    them carry a response hash, the distinct versions and ``Server`` headers the service stated, and the non-reproducibility label."""

    model_config = ConfigDict(extra="forbid")

    reproducible: Literal[False] = False
    service: str
    answers: int = Field(ge=0)
    answers_with_hash: int = Field(ge=0)
    service_versions: list[str] = Field(default_factory=list)
    server_headers: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    note: str = REST_NOT_REPRODUCIBLE_NOTE

    @model_validator(mode="after")
    def _check_counts(self) -> RestServiceSummary:
        if self.answers_with_hash > self.answers:
            raise ValueError("answers_with_hash cannot exceed answers")
        return self


class StepStatusReason(BaseModel):
    """One distinct reason the step recorded for items that lack a result, and how many items carry it (``reason`` ``None``: the record
    names none, which the web says as "The record gives no reason."). ``http_status`` is the failure's, when the record has one."""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = None
    http_status: int | None = None
    count: int = Field(ge=1)


class StepToolStatus(BaseModel):
    """How one tool of a step fared (``StepStatus.tools``).

    ``eligible`` is how many items the tool was asked about, ``answered`` how many it returned a result for and ``missing`` the rest;
    all three are ``None`` for a tool whose run is one item (a BGC Annotate annotator, a BGC Mining tool), whose ``state`` is then read
    from the run's own record and ``note`` says what it produced. ``reasons`` are the distinct reasons recorded for the missing items
    (verbatim, most common first) or, for ``not_requested``, the reason the run did not ask. ``required`` marks a tool the step cannot do
    its job without (see :func:`level_for_tools`); ``supporting`` one that works on the output of the others (BGC Annotate's reconciliation),
    which never counts as the step having made something. ``rest`` is set for a REST service. ``caveat`` is a sentence the step says
    about answers it counted as answered (T462: ClassyFire's class of N BGCs is of the compound without stereochemistry); it never
    changes the level and ``None`` is "nothing to say".
    """

    model_config = ConfigDict(extra="forbid")

    tool: str
    label: str
    state: StepToolState
    required: bool = False
    supporting: bool = False
    eligible: int | None = Field(default=None, ge=0)
    answered: int | None = Field(default=None, ge=0)
    missing: int | None = Field(default=None, ge=0)
    reasons: list[StepStatusReason] = Field(default_factory=list)
    note: str | None = None
    caveat: str | None = None
    rest: RestServiceSummary | None = None

    @model_validator(mode="after")
    def _check_counts(self) -> StepToolStatus:
        counts = (self.eligible, self.answered, self.missing)
        if any(value is None for value in counts) and not all(value is None for value in counts):
            raise ValueError("eligible, answered and missing are recorded together")
        if self.eligible is not None and self.answered + self.missing != self.eligible:  # type: ignore[operator]
            raise ValueError("answered + missing must equal eligible")
        if self.eligible is not None and self.state != "not_requested":
            expected = (
                "no_items"
                if self.eligible == 0
                else "answered"
                if self.missing == 0
                else "failed"
                if self.answered == 0
                else "degraded"
            )
            if self.state != expected:
                raise ValueError(f"a tool with {self.answered} of {self.eligible} answered is {expected}, not {self.state}")
        return self


def level_for_tools(tools: Sequence[StepToolStatus]) -> StepStatusLevel:
    """The level of a step from its tools (the one rule, T452).

    ``failed`` when a required tool failed (asked, eligible items, none answered) or when not one asked tool answered any item it was
    asked about (the step's output holds nothing of what it was asked to make; a ``supporting`` tool, which only works on the others'
    output, does not count as making something); ``degraded`` when otherwise some asked tool lacks a
    result for some eligible item; ``complete`` otherwise, a step with nothing eligible included. ``not_requested`` and ``no_items``
    tools never degrade a step.
    """
    asked = [tool for tool in tools if tool.state in ("answered", "degraded", "failed")]
    if any(tool.required and tool.state == "failed" for tool in asked):
        return "failed"
    makers = [tool for tool in asked if not tool.supporting]
    if makers and not any(tool.state in ("answered", "degraded") for tool in makers):
        return "failed"
    if any(tool.state in ("degraded", "failed") for tool in asked):
        return "degraded"
    return "complete"


class StepStatus(BaseModel):
    """The status level of one step, written by the step in its own report (``step_status``, T452).

    ``level`` is ``complete``, ``degraded`` or ``failed`` (:func:`level_for_tools`); ``unit`` says what an item of ``tools`` is;
    ``summary`` is the one sentence the run log, the CLI and the web print, composed from ``tools`` by ``step_status.describe`` and
    never anything else. A report written before the field has ``step_status`` ``None``: "not recorded", never inferred. The web
    job's own record of a step that stopped before it wrote a report is the same model with ``level`` ``failed`` and no ``tools``.
    """

    model_config = ConfigDict(extra="forbid")

    level: StepStatusLevel
    method: MethodLabel = STEP_STATUS_METHOD
    unit: StepStatusUnit = "bgc"
    summary: str
    tools: list[StepToolStatus] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_level(self) -> StepStatus:
        if self.tools and self.level != level_for_tools(self.tools):
            raise ValueError(f"level {self.level!r} does not follow from the tools: {level_for_tools(self.tools)!r}")
        if not self.summary.strip():
            raise ValueError("a step status says it in one sentence (summary)")
        return self


class StepProvenance(BaseModel):
    """The FunSuite code that wrote one step's report (T651): the three keys the step stamps in its report's ``metadata`` (``provenance.stamp_step``).

    The merge copies them into ``metadata.step_provenance`` of the dataset, by step id, so a tree whose steps ran at different commits says which code wrote which
    step. ``funsuite_commit`` is the 40 (or 64) hex digits or ``not_available``; ``funsuite_dirty`` and ``funsuite_dirty_files`` are ``None`` where git cannot say.
    A report written before T651 has none: the step has no entry ("not recorded", never inferred).
    """

    model_config = ConfigDict(extra="forbid")

    funsuite_commit: str
    funsuite_dirty: bool | None = None
    funsuite_dirty_files: int | None = Field(default=None, ge=0)


class ToolchainEnvironment(BaseModel):
    """One helper environment a tool ran in (T745): the variable that names it, the prefix it named when the step's pre-flight ran and the spec fingerprint ``funsuite setup`` recorded in it.

    ``prefix`` is ``None`` where the variable was not set (the tool then ran in the running environment); ``spec_sha256`` and ``spec_file`` are ``None`` for an environment created before
    setup recorded fingerprints. Read at the pre-flight from the variable and ``<prefix>/share/funsuite/env-spec.sha256`` (``toolchain.environment_records``), never probed again."""

    model_config = ConfigDict(extra="forbid")

    variable: str
    prefix: str | None = None
    spec_sha256: str | None = None
    spec_file: str | None = None


class ToolchainDatabase(BaseModel):
    """One database (or model set) a tool read (T745): its asset root, manifest file, the manifest's sha256 and the release / version values the manifest states.

    ``manifest_sha256`` is ``None`` where the manifest could not be read; ``versions`` holds only keys the manifest states, verbatim (``{}``: it states none of the keys looked for)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    root: str
    manifest: str
    manifest_sha256: str | None = None
    versions: dict[str, str | int | float | bool] = Field(default_factory=dict)


class ToolchainTool(BaseModel):
    """What the pre-flight of one tool verified (T745): the environments it runs in, the databases it reads and the versions its health check probed (``None``: it probed none).

    ``problems`` names a read that failed (never a failed pre-flight)."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    environments: list[ToolchainEnvironment] = Field(default_factory=list)
    databases: list[ToolchainDatabase] = Field(default_factory=list)
    versions: dict[str, str] | None = None
    problems: list[str] = Field(default_factory=list)


class StepToolchain(BaseModel):
    """The environments and databases a step's tools ran with (T745): the record a step stamps in the ``metadata`` of its report (``toolchain.stamp_step_toolchain``) and the merge copies
    into ``metadata.step_toolchain`` of the dataset, by step id. A report written before T745 has none ("not recorded", never inferred)."""

    model_config = ConfigDict(extra="forbid")

    method: MethodLabel = TOOLCHAIN_METHOD
    tools: list[ToolchainTool]


class BigscapeMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["bigscape"]``: the consolidation's BiG-SCAPE run.

    ``status: "completed"`` carries the run (``method``, ``run_label``, ``cutoff``, ...) and its
    below-cutoff ``edges``; ``status: "skipped"`` carries only a ``reason``. A BiG-SCAPE failure
    fails the consolidation, so there is no ``failed`` status. Since T431 ``--skip-bigscape`` is
    recorded too (``skipped`` with the reason); the key is absent only in a report written before
    T48, or before T431 for a skipped run. An input that came from Gene Prediction is always ``skipped`` since T616
    (``etl.BIGSCAPE_STEP_0_REASON``: BGC Mining never runs BiG-SCAPE on Gene Prediction's output).
    """

    model_config = ConfigDict(extra="ignore")

    status: Literal["completed", "skipped"]
    reason: str | None = None
    method: MethodLabel | None = None
    reused: bool | None = None
    output_dir: str | None = None
    run_label: str | None = None
    cutoff: float | None = Field(default=None, gt=0.0)
    classify: str | None = None
    mix: bool | None = None
    records_staged: int | None = None
    cds_skipped: int | None = None
    records_in_gcfs: int | None = None
    gcf_count: int | None = None
    edges: list[BigscapeEdge] = Field(default_factory=list)
    # T451 (all absent in a report written before it, which a view reads as "not recorded"): how many genomes the run
    # compared, whether the BGCs carry a ``gcf_id`` (``False`` for one genome, with ``gcf_reason`` saying why), the MIBiG
    # release the run compared with (``null``: no references) and how many BGCs have a ``reference_family``.
    genomes: int | None = Field(default=None, ge=1)
    gcf_reported: bool | None = None
    gcf_reason: str | None = None
    mibig_version: str | None = None
    reference_set: str | None = None
    bgcs_with_reference_family: int | None = Field(default=None, ge=0)
    reference_entries: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _check_status(self) -> BigscapeMetadata:
        if self.status == "completed":
            missing = [name for name in ("method", "run_label", "cutoff") if getattr(self, name) is None]
            if missing:
                raise ValueError(f"a completed BiG-SCAPE run needs {', '.join(missing)}")
        elif not self.reason:
            raise ValueError("a skipped BiG-SCAPE run needs a reason")
        elif self.edges:
            raise ValueError("a skipped BiG-SCAPE run has no edges")
        return self


class MibigBlastMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["mibig_blast"]`` (T431): what the consolidation's MIBiG search did.

    Before it a BGC with no ``mibig_top_hit`` read the same whether the search ran and found nothing, was
    skipped (``--skip-mibig-blast``), or had nothing to search, so a view could not tell "novel" from "not
    searched". ``status: "completed"`` carries the search's own sentence (``summary``, the one the run log
    prints: :func:`~funsuite_bgc_np.mibig_blast.describe_mibig_search`) and the counts behind it;
    ``status: "skipped"`` carries only a ``reason``. A failed search fails the consolidation (there is no
    ``failed`` status). Absent in a report written before T431.
    """

    model_config = ConfigDict(extra="ignore")

    status: Literal["completed", "skipped"]
    reason: str | None = None
    method: MethodLabel | None = None
    summary: str | None = None
    outcome: str | None = None
    bgcs_seen: int | None = None
    bgcs_searched: int | None = None
    bgcs_ranked: int | None = None
    bgcs_skipped_parser_hit: int | None = None
    bgcs_no_query_proteins: int | None = None
    query_proteins: int | None = None

    @model_validator(mode="after")
    def _check_status(self) -> MibigBlastMetadata:
        if self.status == "completed":
            missing = [name for name in ("method", "summary", "outcome") if getattr(self, name) is None]
            if missing:
                raise ValueError(f"a completed MIBiG search needs {', '.join(missing)}")
        elif not self.reason:
            raise ValueError("a skipped MIBiG search needs a reason")
        return self


class CorefinderMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["corefinder"]`` (typed in T431): the consolidation's CoreFinder run.

    Written by :meth:`~funsuite_bgc_np.consolidation.etl.ConsolidationEngine.run_and_integrate_corefinder`, which keeps the
    record it always wrote: ``completed`` (``reused``, ``reused_from``, ``output_dir``, ``bgcs_enriched``), ``skipped``
    (``reason``: no cluster GenBank carries a translated CDS) or ``failed`` (``output_dir``, ``error``: the upstream run or its
    output contract failed; the report then carries no CoreFinder evidence). Absent when CoreFinder was not asked for, and
    when it ran by the Snakemake ``corefinder_annotation`` route (that route writes no record here).
    """

    model_config = ConfigDict(extra="ignore")

    status: Literal["completed", "skipped", "failed"]
    reason: str | None = None
    error: str | None = None
    reused: bool | None = None
    reused_from: str | None = None
    output_dir: str | None = None
    bgcs_enriched: int | None = None
    # How many of the BGCs it enriched are ones no detector called (T611's guard; none is made today): their CoreFinder answer is kept as evidence only
    # (``ConsolidatedBGC.metadata["corefinder_evidence"]``). Written only when above 0.
    bgcs_evidence_only: int | None = None


#: ``rule`` of :class:`CorefinderEvidenceOnly`: FunSuite's own decision that CoreFinder's answer for a BGC no detector called is evidence only.
COREFINDER_EVIDENCE_ONLY_METHOD = heuristic_method("corefinder-evidence-only")


class CorefinderEvidenceOnly(BaseModel):
    """``ConsolidatedBGC.metadata["corefinder_evidence"]`` (T611): CoreFinder's answer for a BGC no BGC Mining detector called.

    CoreFinder annotates (:data:`ANNOTATOR_TOOL_KEYS`): it labels the genes of a BGC and names a product class for the input it read.
    For a BGC a detector called, that class is one more entry of ``tool_predictions`` and may name a BGC whose detectors said ``Other``. For
    a BGC **no detector called** (none is made since T823: a BGC exists only because a detector called it, so this is a guard) CoreFinder's answer
    must not turn it into a prediction or give it a class, so it is kept **as evidence only**: this record, the genes' own CoreFinder labels (``GeneFeature.annotations``, ``function``, ``is_core``,
    ``is_tailoring``) and nothing in ``tool_predictions``, ``consensus_class`` or ``consensus_tier``. BGC Annotate's ``context_ingest``
    reads the record (``corefinder_product_class`` row, E4) and the labels (``corefinder_gene_role`` rows).

    ``raw_class`` is CoreFinder's product class as it answered, ``mapped_class`` the canonical class it maps to (the class the BGC would
    have taken without the rule), ``core_genes`` / ``tailoring_genes`` the locus tags it labelled ``biosynthetic`` /
    ``biosynthetic-additional``; ``method`` is CoreFinder's (``upstream:bgc-finder@<commit>``, ``null`` when its summary has none) and
    ``rule`` the FunSuite decision. Absent on a BGC a detector called and in every report written before T611.
    """

    model_config = ConfigDict(extra="ignore")

    tool_name: Literal["CoreFinder"] = "CoreFinder"
    role: Literal["evidence_only"] = "evidence_only"
    bgc_id: str
    original_id: str
    raw_class: str
    mapped_class: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    core_genes: list[str] = Field(default_factory=list)
    tailoring_genes: list[str] = Field(default_factory=list)
    method: MethodLabel | None = None
    rule: MethodLabel = COREFINDER_EVIDENCE_ONLY_METHOD
    rule_version: str
    reason: str


class ConsolidatedSampleReport(BaseModel):
    """Top-level database container for a consolidated sample.

    Unknown keys are ignored on load, so a report written before a field was retired still
    loads; the retired key is not written back (T90 retired the always-empty Starship element
    list, which a single-genome starfish run never fills).
    """

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    assembly_id: str | None = None
    organism: str | None = None
    taxonomy: list[str] = Field(default_factory=list)
    strain: str | None = None
    tax_id: str | None = None
    created_at: str
    # The mining tools whose output the consolidation found and parsed (and CoreFinder when its gene
    # roles reached a BGC). A tool that ran and predicted nothing is in the list, so it does not
    # mean "contributed a prediction": ``metadata["tool_runs"]`` holds each tool's count (T141).
    tools_detected: list[str] = Field(default_factory=list)
    total_consolidated_bgcs: int = 0
    tier_summary: dict[str, int] = Field(default_factory=dict)
    class_summary: dict[str, int] = Field(default_factory=dict)
    bgcs: list[ConsolidatedBGC] = Field(default_factory=list)
    # The genes of a Gene Prediction sequence that no BGC lists: the rest of "every protein Gene Prediction kept", which BGC Annotate also annotates. A genome
    # consolidated with ``--every-gene`` records them too (and ``metadata["every_gene"]``, EVERY_GENE_KEY).
    # ``null`` is "not recorded": an input that did not come from Gene Prediction and was not consolidated over every gene (BGC Annotate annotates the genes of the BGCs alone, as
    # always) and a report written before the genes outside the BGCs were recorded (never inferred); ``[]`` is an input whose every gene a BGC lists.
    genes_outside_bgcs: list[OutsideBgcGene] | None = None
    starfish_captains: list[StarfishCaptain] = Field(default_factory=list)
    # The ``tyr``-family genes of a Gene Prediction sequence with their Pfam / starfish evidence (T621); ``[]`` for any other input and in a report written before it.
    # Beside ``starfish_captains``, whose meaning is unchanged: a candidate is not a captain call.
    starship_captain_candidates: list[StarshipCaptainCandidate] = Field(default_factory=list)
    # The Starship components of Gene Prediction (T628): one per family locus of starfish's six families, carried from Gene Prediction's report the way the captain candidates are; ``None`` = not recorded (an input that did not
    # come from Gene Prediction, or a Gene Prediction report written before T628), ``[]`` = recorded, none.
    starship_components: list[StarshipComponent] | None = None
    # Free-form provenance; ``metadata["bigscape"]``, when present, must follow
    # ``BigscapeMetadata`` (checked here, kept as written). ``metadata["tool_runs"]`` (T141) is
    # ``{<tool name>: {"predictions": <int>, "notes": [<str>, ...]}}``, one entry for each parser
    # that found its output, by the name ``tools_detected`` lists: ``predictions`` is the number of
    # raw predictions the parser returned (0 for a tool that ran and called nothing, and always 0
    # for starfish, which calls no BGC), ``notes`` is what the parser or the consolidation says about
    # input it did not turn into a prediction (CASSIS: each anchor that gave no cluster and each
    # cluster skipped for spanning contigs; icsbgc: a scan that found no anchor gene; starfish: how
    # many candidate captains it read). Absent
    # in a report written before T141, which therefore says nothing about a tool's count; ``{}``
    # when no parser found any output. A tool that only annotates (CoreFinder) has no entry.
    # ``metadata["mibig_blast"]`` (T431) follows ``MibigBlastMetadata`` (the MIBiG search ran or was skipped, and why) and
    # ``metadata["corefinder"]`` is ``{"status": "completed" | "skipped" | "failed", ...}`` (written by
    # ``ConsolidationEngine.run_and_integrate_corefinder``; absent when CoreFinder was not asked for or ran by the
    # Snakemake ``corefinder_annotation`` route) and ``metadata["gene_support"]`` (T443 a) follows ``GeneSupportMetadata``
    # (the rule version of the per-gene detector support; absent in a report written before it) and ``metadata["core_extent"]``
    # (T443 b) follows ``CoreExtentMetadata`` (the rule and the numbers every core followed; absent in a report written before it) and
    # ``metadata["split_rule"]`` (T443 c) follows ``SplitRuleMetadata`` (the rule every split followed and its decisions; absent before it).
    # ``metadata["tier_rule"]`` (T443 d) follows ``TierRuleMetadata`` (the rule every tier followed and the numbers it ran with; absent before it).
    metadata: dict[str, Any] = Field(default_factory=dict)
    # BGC Mining's status level (T452); ``None`` = a report written before it ("not recorded", never inferred).
    step_status: StepStatus | None = None

    @model_serializer(mode="wrap")
    def _omit_genes_outside_bgcs_when_not_recorded(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """``genes_outside_bgcs`` is written only for an input that came from Gene Prediction or was consolidated over every gene: for any other input, and for a report
        written before they were recorded, the key is left out of every dump, so such a report's JSON keeps its bytes (``null`` is "not recorded" on load, as an absent key is)."""
        data = handler(self)
        if self.genes_outside_bgcs is None:
            data.pop("genes_outside_bgcs", None)
        return data

    @field_validator("metadata")
    @classmethod
    def _validate_bigscape_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        if value.get("bigscape") is not None:
            BigscapeMetadata.model_validate(value["bigscape"])
        if value.get("mibig_blast") is not None:
            MibigBlastMetadata.model_validate(value["mibig_blast"])
        if value.get("corefinder") is not None:
            CorefinderMetadata.model_validate(value["corefinder"])
        if value.get("gene_support") is not None:
            GeneSupportMetadata.model_validate(value["gene_support"])
        if value.get("core_extent") is not None:
            CoreExtentMetadata.model_validate(value["core_extent"])
        if value.get("tier_rule") is not None:
            TierRuleMetadata.model_validate(value["tier_rule"])
        if value.get("fbgm_evidence_only") is not None:  # the f-BGM calls of a Gene Prediction input kept as evidence (T641)
            FbgmEvidenceOnlyMetadata.model_validate(value["fbgm_evidence_only"])
        if value.get("split_rule") is not None:
            SplitRuleMetadata.model_validate(value["split_rule"])
        return value


class AnnotationDatabase(BaseModel):
    """A database an annotator searched (spec §3.4): its release as installed by ``funsuite setup`` and the sha256
    that setup pinned. ``version_source`` is ``live`` when the version was read from the database's own release
    file, ``pinned`` when the database exposes none and the version pinned at setup is recorded."""

    model_config = ConfigDict(extra="forbid")

    name: str
    version: str
    sha256: str | None = None
    version_source: Literal["live", "pinned"]

    @field_validator("sha256")
    @classmethod
    def _check_sha256(cls, value: str | None) -> str | None:
        if value is not None and not SEQUENCE_KEY_PATTERN.match(value):
            raise ValueError("sha256 is 64 lower-case hexadecimal digits")
        return value


class AnnotationToolRun(BaseModel):
    """One annotator's run on a sample (spec §3.4): what ran, on what, with which versions, and how it ended.

    ``status`` is ``done``, ``failed`` (``reason`` says why) or ``not_requested`` (an opt-in tool left off;
    ``reason`` says so). ``tool_version`` is captured from the running tool (``version_source`` ``live``), or the
    version pinned at setup when the tool exposes none (``pinned``). ``command`` is the command line (``[]`` for an
    annotator that runs no tool), ``inputs`` the BGC Mining files an ingest annotator read (relative to the sample's
    results tree), ``keys_searched`` the distinct sequence keys searched and ``keys_with_rows`` those with at least
    one row. An annotator that runs several tools records one entry per tool.
    """

    model_config = ConfigDict(extra="forbid")

    annotator: str
    tool: str
    tool_version: str | None = None
    version_source: Literal["live", "pinned"] | None = None
    databases: list[AnnotationDatabase] = Field(default_factory=list)
    command: list[str] = Field(default_factory=list)
    inputs: list[str] = Field(default_factory=list)
    keys_searched: int | None = Field(default=None, ge=0)
    keys_with_rows: int | None = Field(default=None, ge=0)
    wall_time_s: float | None = Field(default=None, ge=0.0)
    status: AnnotationToolRunStatus
    reason: str | None = None

    @model_validator(mode="after")
    def _check_run(self) -> AnnotationToolRun:
        if self.annotator not in annotation_vocabulary().annotators:
            raise ValueError(f"{self.annotator!r} is not an annotator of the vocabulary")
        if not self.tool:
            raise ValueError("a tool run names its tool ('funsuite' for a FunSuite rule)")
        if (self.tool_version is None) != (self.version_source is None):
            raise ValueError("tool_version and version_source are recorded together")
        if self.status == "done":
            if self.tool_version is None:
                raise ValueError("a run that is done records the tool's version (spec §3.4)")
            if self.keys_searched is None or self.keys_with_rows is None:
                raise ValueError("a run that is done records the keys searched and the keys with rows")
            if self.keys_with_rows > self.keys_searched:
                raise ValueError("keys_with_rows cannot exceed keys_searched")
        else:
            if not self.reason:
                raise ValueError(f"a {self.status} run says why (reason)")
            if self.status == "not_requested" and (self.keys_searched or self.keys_with_rows):
                raise ValueError("a run that was not requested searched nothing")
        return self


class AnnotationWarning(BaseModel):
    """A problem of a BGC Annotate run, named by the annotator it concerns (``null``: the step itself)."""

    model_config = ConfigDict(extra="forbid")

    annotator: str | None = None
    message: str


class BgcAnnotateReport(BaseModel):
    """The report of BGC Annotate, ``bgc_annotate/bgc_annotate.json`` (spec §2.1).

    It carries the per-gene and per-BGC summaries (spec §2.2), the tool runs (§3.4), the vocabulary and
    reconciliation versions (§6.1) and the step's warnings. The evidence rows are the tables under
    ``bgc_annotate/evidence/``; a BGC's own BGC-level rows are also in its summary's ``context_rows``. The summaries
    reach the dataset the web reads (``GeneFeature.annotation``, ``ConsolidatedBGC.annotation``) through the
    server's merge; the consolidated report on disk is never rewritten by this step.

    ``status`` says whether any annotator that writes evidence ran: ``no_annotator_run`` is a valid report of a run
    in which none did (every run ``not_requested`` or ``failed``, or none at all); its genes, if reconciliation
    summarised them, are all ``E5`` / ``unknown`` with ``tools_run`` ``[]``. ``reconciliation_version`` is ``null``
    when reconciliation did not run, and then there is no summary.
    """

    model_config = ConfigDict(extra="forbid")

    sample_id: str
    created_at: str
    status: BgcAnnotateStatus
    vocabulary_version: str
    reconciliation_version: str | None = None
    tool_runs: list[AnnotationToolRun] = Field(default_factory=list)
    genes: list[GeneAnnotation] = Field(default_factory=list)
    bgcs: list[BgcAnnotationSummary] = Field(default_factory=list)
    bgc_annotate_warnings: list[AnnotationWarning] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    # BGC Annotate's status level (T452); ``None`` = a report written before it ("not recorded").
    step_status: StepStatus | None = None

    @model_validator(mode="after")
    def _check_report(self) -> BgcAnnotateReport:
        if not self.vocabulary_version:
            raise ValueError("a BGC Annotate report records its vocabulary version")
        runs = [(run.annotator, run.tool) for run in self.tool_runs]
        if len(runs) != len(set(runs)):
            raise ValueError("one tool run per annotator and tool")
        reconciliation = annotation_vocabulary().reconciliation_annotators
        searched = {run.annotator for run in self.tool_runs if run.status == "done" and run.annotator not in reconciliation}
        if (self.status == "annotated") != bool(searched):
            raise ValueError("status is 'annotated' exactly when an annotator that writes evidence is done")
        if self.reconciliation_version is not None:
            if not RECONCILIATION_VERSION_PATTERN.match(self.reconciliation_version):
                raise ValueError("reconciliation_version is <sha256 of policies>-<sha256 of class map>-<vocabulary version>")
            if not self.reconciliation_version.endswith(f"-{self.vocabulary_version}"):
                raise ValueError("reconciliation_version ends with the report's vocabulary_version")
        elif self.genes or self.bgcs:
            raise ValueError("summaries are reconciliation's: a report with summaries records its reconciliation_version")
        genes = {gene.locus_tag: gene for gene in self.genes}
        if len(genes) != len(self.genes):
            raise ValueError("one gene summary per locus tag")
        bgcs = {bgc.bgc_id: bgc for bgc in self.bgcs}
        if len(bgcs) != len(self.bgcs):
            raise ValueError("one BGC summary per bgc_id")
        for summary in (*self.genes, *self.bgcs):
            ran = set(summary.tools_run) - searched
            if ran:
                raise ValueError(f"{sorted(ran)[0]} is in a tools_run but did not run (no tool run 'done')")
        for gene in self.genes:
            for bgc_id in gene.bgc_ids:
                if bgc_id not in bgcs or gene.locus_tag not in bgcs[bgc_id].locus_tags:
                    raise ValueError(f"gene {gene.locus_tag} names BGC {bgc_id}, whose summary does not list it")
        for bgc in self.bgcs:
            members = []
            for tag in bgc.locus_tags:
                if tag not in genes or bgc.bgc_id not in genes[tag].bgc_ids:
                    raise ValueError(f"BGC {bgc.bgc_id} lists gene {tag}, which has no summary naming the BGC")
                members.append(genes[tag])
            for name, counts, values in (
                ("role_counts", bgc.role_counts, [gene.role for gene in members]),
                ("level_counts", bgc.level_counts, [gene.level for gene in members]),
            ):
                if any(counts[key] != values.count(key) for key in counts):
                    raise ValueError(f"BGC {bgc.bgc_id}: {name} must count its gene summaries")
            if bgc.level_counts_independent is not None:
                levels = [gene.level_independent for gene in members]
                if None in levels or any(bgc.level_counts_independent[key] != levels.count(key) for key in bgc.level_counts_independent):
                    raise ValueError(f"BGC {bgc.bgc_id}: level_counts_independent must count its genes' level_independent")
            assessed = [gene.integrity for gene in members if gene.integrity in INTEGRITY_ASSESSED]
            expected = assessed.count("competent") / len(assessed) if assessed else None
            if bgc.integrity_fraction != expected:
                raise ValueError(f"BGC {bgc.bgc_id}: integrity_fraction is competent / assessed genes: {expected}")
        return self


class AnnotationRunState(BaseModel):
    """One tool run of BGC Annotate as the dataset the web loads records it (``BgcAnnotateStates.tool_runs``, T432).

    The report's own ``AnnotationToolRun``, cut down to what a view needs to say how the run ended: the annotator and tool, the
    ``status`` (``done``, ``failed`` or ``not_requested``) and the ``reason`` the producer recorded for the last two, copied
    unchanged, the tool's version and the proteins searched and with a row. Nothing is added or inferred.
    """

    model_config = ConfigDict(extra="forbid")

    annotator: str
    tool: str
    status: AnnotationToolRunStatus
    reason: str | None = None
    tool_version: str | None = None
    keys_searched: int | None = Field(default=None, ge=0)
    keys_with_rows: int | None = Field(default=None, ge=0)


class AnnotationSummariesNotPlaced(BaseModel):
    """The summaries the merge could not place in the dataset (``BgcAnnotateStates.not_placed``, T432): the report names BGCs
    or genes the dataset does not hold, so it was written for another BGC Mining result of the sample."""

    model_config = ConfigDict(extra="forbid")

    bgcs: int = Field(ge=0)
    genes: int = Field(ge=0)
    first: str


class BgcAnnotateStates(BaseModel):
    """How BGC Annotate's run ended, in the dataset the web loads (``metadata.bgc_annotate`` of the consolidated dataset, T432,
    board decision 52): the web names the annotator that failed or was not requested, with the reason the report records.

    The server's merge (``merge_step_reports``) puts it in ``metadata`` when it merges a BGC Annotate report, because
    ``attach_bgc_annotation`` copies only the gene and BGC summaries and the report's ``tool_runs`` never reached the web
    (so a failed, a skipped and an opt-in annotator could not be told apart). It is derived from the report and nothing
    else, bounded (one entry per annotator and tool, about 25) and absent when the sample has no BGC Annotate report or the
    dataset was opened from a file written before it. ``tool_runs`` is the report's, in its order, reconciliation's
    (``annotation_reconcile``) run included: a failed one leaves the dataset with no summary, and its ``reason`` is why.
    ``not_placed`` is ``null`` when every summary found its place.
    """

    model_config = ConfigDict(extra="forbid")

    status: BgcAnnotateStatus
    reconciliation_version: str | None = None
    tool_runs: list[AnnotationRunState] = Field(default_factory=list)
    not_placed: AnnotationSummariesNotPlaced | None = None


#: The method of ``metadata.reconciliation.family_names`` (T791): a reading of the evidence rows of the run and of two package tables, no upstream tool.
FAMILY_NAMES_METHOD = "funsuite-heuristic:family-names"
#: The version of the rule that makes it (``bgc_annotate/family_names.py``).
FAMILY_NAMES_RULE_VERSION = "1"

#: The kinds of family the block names: a regulator's family (``tf_family``: an InterPro, Pfam, PANTHER or CDD accession of the PI's list), a TCDB family or subfamily (``tc_family``), a
#: PANTHER family or subfamily of a P450 (``panther_family``), a MEROPS family (``merops_family``), a CAZy family (``cazy_family``) and one of the six CAZy classes (``cazy_class``).
FamilyNameKind = Literal["tf_family", "tc_family", "panther_family", "merops_family", "cazy_family", "cazy_class"]


class FamilyNameEntry(BaseModel):
    """The name of one family id that a gene or BGC summary of the report cites (``FamilyNamesRecord.families``, T791).

    ``id`` is the id as the summary writes it (``IPR001138``, ``2.A.1``, ``PTHR46300:SF2``, ``S08``, ``GT2``, ``GH``) and ``kind`` says which of the six namespaces it is in. ``name`` is the name a row of
    the run records for it (a regulator's ``feature_label``, a TCDB row's ``tc_family_name``, a P450 row's ``family_name``, a MEROPS row's ``family_name``) or, for a regulator's family, the package's list of
    transcription-factor families (``current_name``, else ``name_user``); ``null`` where nothing records one (never made up, never read from the network). ``source`` is the method of the row the facts
    were read from, or the package table (``resources/tf/tf_domains.tsv``, the CAZy class names of ``bgc_annotate/cazy_families.py``); ``null`` where the entry records nothing beyond its id. ``release`` is
    the release of the database the source states (a TCDB snapshot, PANTHER 19.0, MEROPS 12.5, the InterPro release the PI's list was checked against). ``parent`` is the id of the entry this one is a part of
    (a PANTHER or TCDB subfamily of its family, a CAZy family of its class) and is written only where that entry is in the block too: a subfamily has no name of its own. ``status`` is the family list's own
    word for a regulator's accession (``current``, ``deleted``: InterPro has deleted it since the list was made), ``catalytic_type`` and ``clan`` are a MEROPS family's, as the MEROPS row records them.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    kind: FamilyNameKind
    name: str | None = Field(default=None, min_length=1)
    source: str | None = None
    release: str | None = None
    parent: str | None = None
    status: str | None = None
    catalytic_type: str | None = None
    clan: str | None = None


class FamilyNamesRecord(BaseModel):
    """The names of the families a report cites (``metadata.reconciliation.family_names`` of BGC Annotate's report, copied into the dataset by the merge, T791; data dictionary §8.O).

    One :class:`FamilyNameEntry` for every family id that a gene summary (``subclass`` of a class whose subclass is a family) or a BGC summary (``tf_families``, ``tc_families``) names, the parent of a
    subfamily, and the six CAZy classes; in the order of ``kind``, then ``id``. Derived on every run from the evidence rows of the run (every row, cited or not) and two package tables, never cached; no
    gene is in it. Absent from a report written before T791: a view then shows the id alone.
    """

    model_config = ConfigDict(extra="forbid")

    method: MethodLabel = FAMILY_NAMES_METHOD
    rule_version: str = FAMILY_NAMES_RULE_VERSION
    families: list[FamilyNameEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def _once_each(self) -> FamilyNamesRecord:
        seen: set[tuple[str, str]] = set()
        for entry in self.families:
            if (entry.kind, entry.id) in seen:
                raise ValueError(f"{entry.kind} {entry.id} is listed twice")
            seen.add((entry.kind, entry.id))
        return self


#: The method of ``metadata.reconciliation.go_terms`` (T792): FunSuite's own counting and test over the stamped ``go_term`` rows of the run and the pinned Gene Ontology release, no upstream tool.
GO_TERMS_METHOD = "funsuite-heuristic:go-over-representation"
#: The version of the rule that makes it (``bgc_annotate/go_summary.py``).
GO_TERMS_RULE_VERSION = "1"

#: ``assessed``: the counts and the tests were made; ``not_assessed``: they were not, and ``reason`` says why (no GO source finished in the run; the pinned ontology cannot be read).
GoTermsStatus = Literal["assessed", "not_assessed"]
#: ``genome``: a whole genome (the clusters are the genes BGC Annotate annotates); ``starship``: a Gene Prediction input (the element is the sequence, every gene of it is annotated).
GoInputKind = Literal["genome", "starship"]
#: The genes the test is made against: the genes of the clusters that carry a term (``cluster_genes``, a genome) or the genes of the element that carry one (``element_genes``, a Gene Prediction input).
GoReferenceSet = Literal["cluster_genes", "element_genes"]
#: A group of genes tested: the clusters of one consensus class (``class``, a genome) or one detected cluster (``cluster``, a Gene Prediction input).
GoGroupKind = Literal["class", "cluster"]
#: The three aspects of the Gene Ontology, the unit within which the correction is made.
GoNamespace = Literal["biological_process", "molecular_function", "cellular_component"]


class GoRowCounts(BaseModel):
    """The ``go_term`` rows the counts were made from (``GoTermsRecord.rows``), each counted once for every gene that carries the protein it belongs to (the rows of the evidence tables).

    ``read`` is the rows of each annotator that finished; of those, ``not_current`` are the rows whose id the pinned release does not hold as a current term (obsolete, not for annotation,
    not in the release), ``tagged`` the current ones the over-propagation rules tagged (``go_tags``) and ``used`` the rest: ``read`` adds up to ``not_current + tagged + used``.
    """

    model_config = ConfigDict(extra="forbid")

    read: dict[str, int] = Field(default_factory=dict)
    not_current: int = Field(ge=0)
    tagged: int = Field(ge=0)
    used: int = Field(ge=0)

    @model_validator(mode="after")
    def _adds_up(self) -> GoRowCounts:
        if any(count < 0 for count in self.read.values()):
            raise ValueError("a count of rows is not negative")
        if sum(self.read.values()) != self.not_current + self.tagged + self.used:
            raise ValueError("the rows read are the rows left out for their status, the rows left out for their tags and the rows used")
        return self


class GoTermsParameters(BaseModel):
    """The numbers and choices the block was made with, as applied (``TOOL_DEFAULTS["bgc_annotate"]["go_enrichment"]``, no option and no config key; provisional until calibrated).

    ``min_genes`` is the fewest genes of a group that must carry a term for it to be tested (``min_genes_genome`` for a genome, ``min_genes_sequence`` for a Gene Prediction input); ``alpha`` the
    adjusted p-value below which a term is kept; ``slim_subset`` the GO slim of ``go-basic.obo`` whose terms are counted; ``lowest_listed`` how many of the lowest p-values of a group with
    no significant term are kept in ``GoGroupTest.lowest``.
    """

    model_config = ConfigDict(extra="forbid")

    alpha: float = Field(gt=0.0, lt=1.0)
    min_genes: int = Field(ge=1)
    slim_subset: str = Field(min_length=1)
    lowest_listed: int = Field(ge=0)
    test: Literal["hypergeometric_upper_tail"] = "hypergeometric_upper_tail"
    correction: Literal["benjamini_hochberg_within_group_and_namespace"] = "benjamini_hochberg_within_group_and_namespace"


class GoTermTest(BaseModel):
    """One GO term tested for one group (``GoGroupTest.terms`` and ``lowest``): the counts and both p-values.

    ``group_genes`` of the ``group_size`` annotated genes of the group carry the term (with every ancestor of the terms they were given), ``set_genes`` of the ``set_size`` annotated genes of the
    reference set do. ``p`` is the upper tail of the hypergeometric distribution (Fisher's exact test, one-sided: ``group_genes`` or more of the ``group_size`` genes drawn from the
    ``set_size`` genes of which ``set_genes`` carry the term) and ``p_adjusted`` its Benjamini and Hochberg correction among the terms tested in the same group and aspect. ``lead``: of the terms
    below ``alpha`` of the group, in the order of the p-value, the first of each line of descent (a term that is neither an ancestor nor a descendant of a lead before it); ``false`` for every
    term of ``lowest``.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^GO:\d{7}$")
    name: str = Field(min_length=1)
    namespace: GoNamespace
    group_genes: int = Field(ge=1)
    group_size: int = Field(ge=1)
    set_genes: int = Field(ge=1)
    set_size: int = Field(ge=1)
    p: float = Field(ge=0.0, le=1.0)
    p_adjusted: float = Field(ge=0.0, le=1.0)
    lead: bool = False

    @model_validator(mode="after")
    def _counts(self) -> GoTermTest:
        if not self.group_genes <= self.group_size <= self.set_size or not self.group_genes <= self.set_genes <= self.set_size:
            raise ValueError(f"{self.id}: the counts of a test fit group_genes <= group_size <= set_size and group_genes <= set_genes <= set_size")
        return self


class GoGroupTest(BaseModel):
    """The test of one group of genes (``GoTermsRecord.tests``): the clusters of one consensus class of a genome, or one detected cluster of a Gene Prediction input.

    ``genes`` are the genes of the group, ``annotated`` those of them that carry at least one usable GO term (the genes the test is made on), ``clusters`` how many clusters the group holds (a
    cluster for a Gene Prediction input), ``terms_tested`` the terms at least ``min_genes`` of them carry and ``significant`` those below ``alpha`` once adjusted, which ``terms`` lists, by
    p-value then id, each with its counts. ``lowest`` is the ``lowest_listed`` lowest p-values of the group when ``terms`` is empty and ``terms_tested`` is not (so that a result of none is
    seen with its p-values); empty otherwise.
    """

    model_config = ConfigDict(extra="forbid")

    group: str = Field(min_length=1)
    group_kind: GoGroupKind
    clusters: int = Field(ge=0)
    genes: int = Field(ge=0)
    annotated: int = Field(ge=0)
    terms_tested: int = Field(ge=0)
    significant: int = Field(ge=0)
    terms: list[GoTermTest] = Field(default_factory=list)
    lowest: list[GoTermTest] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_group(self) -> GoGroupTest:
        if self.annotated > self.genes:
            raise ValueError(f"{self.group}: more annotated genes than genes")
        if self.significant != len(self.terms) or self.significant > self.terms_tested:
            raise ValueError(f"{self.group}: significant is the number of terms listed, never more than the terms tested")
        if self.lowest and (self.terms or len(self.lowest) > self.terms_tested):
            raise ValueError(f"{self.group}: lowest is listed only for a group with no significant term, and holds tested terms")
        return self


class GoSlimTerm(BaseModel):
    """One term of the GO slim and the genes that carry it (``GoSlimCounts.terms``): ``cluster`` of them lie in a detected cluster, ``rest`` do not (a gene is counted once for a term,
    whatever the number of its own terms the term is an ancestor of)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^GO:\d{7}$")
    name: str = Field(min_length=1)
    namespace: GoNamespace
    cluster: int = Field(ge=0)
    rest: int = Field(ge=0)

    @model_validator(mode="after")
    def _some_gene(self) -> GoSlimTerm:
        if self.cluster + self.rest < 1:
            raise ValueError(f"{self.id}: a term of the slim is listed for the genes that carry it")
        return self


class GoSlimCounts(BaseModel):
    """The genes by term of one GO slim, in the clusters and outside them (``GoTermsRecord.slim``): the terms of ``subset`` (a ``subset:`` of the pinned ``go-basic.obo``, the three roots and
    the obsolete terms left out) that at least one annotated gene carries, by aspect, then by number of genes (descending), then by id."""

    model_config = ConfigDict(extra="forbid")

    subset: str = Field(min_length=1)
    terms: list[GoSlimTerm] = Field(default_factory=list)


class GoTermsRecord(BaseModel):
    """The GO terms of the genes of a report, counted by GO slim and tested for over-representation (``metadata.reconciliation.go_terms`` of BGC Annotate's report, copied into the dataset by the
    merge, T792; data dictionary §8.Q).

    Derived after reconciliation, on every run, from the stamped ``go_term`` rows of the annotators that finished (eggNOG-mapper and InterProScan) and the pinned Gene Ontology release, never cached.
    **It informs nothing**: no role, class, level, EC, flag, conflict or product reads it. ``status`` ``not_assessed`` (``reason`` says why: no GO source finished, the ontology cannot be read) has no counts;
    ``assessed`` has them, even when no gene carries a term (``annotated_genes`` ``0``: the sources ran and found none, which is not "not assessed").

    ``kind`` and ``reference_set`` say what the test is made against (a genome: the genes of the clusters, because BGC Annotate annotates no other gene of a genome; a Gene Prediction input: the genes
    of the element). ``sources`` are the annotators that finished and carry GO terms, ``rows`` the rows read and left out, ``genes`` the genes of the scope and ``annotated_genes`` those with at
    least one usable term (a current id, not tagged by the over-propagation rules; every ancestor by ``is_a`` and ``part_of`` is added and the three roots left out).
    """

    model_config = ConfigDict(extra="forbid")

    method: MethodLabel = GO_TERMS_METHOD
    rule_version: str = GO_TERMS_RULE_VERSION
    status: GoTermsStatus
    reason: str | None = None
    kind: GoInputKind
    reference_set: GoReferenceSet
    go_release: str | None = None
    go_data_version: str | None = None
    ontology_sha256: str | None = None
    sources: list[str] = Field(default_factory=list)
    rows: GoRowCounts | None = None
    genes: int | None = Field(default=None, ge=0)
    annotated_genes: int | None = Field(default=None, ge=0)
    parameters: GoTermsParameters
    tests: list[GoGroupTest] = Field(default_factory=list)
    slim: GoSlimCounts | None = None

    @model_validator(mode="after")
    def _check_record(self) -> GoTermsRecord:
        if self.status == "not_assessed":
            if not self.reason:
                raise ValueError("a block that was not assessed says why (reason)")
            if self.rows is not None or self.tests or self.slim is not None or self.genes is not None or self.annotated_genes is not None:
                raise ValueError("a block that was not assessed holds no count")
            return self
        if self.reason is not None:
            raise ValueError("a block that was assessed has no reason")
        if self.rows is None or self.genes is None or self.annotated_genes is None or self.slim is None:
            raise ValueError("a block that was assessed holds its rows, genes, annotated genes and slim")
        if self.annotated_genes > self.genes:
            raise ValueError("more annotated genes than genes")
        if len({test.group for test in self.tests}) != len(self.tests):
            raise ValueError("a group is tested once")
        return self


class ChemicalStructureReport(BaseModel):
    """Top-level database container for Chemical Structure results."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    created_at: str
    total_bgcs: int = 0
    tier_a_eligible_count: int = 0  # BGCs whose derived alias is "Tier A" (A_ASSEMBLE or A_PARTIAL, T233)
    tier_a_bypassed_count: int = 0  # the others
    predictions: list[TierAStructurePrediction] = Field(default_factory=list)
    specificity_tsv_path: str | None = None
    route_counts: dict[str, int] | None = None  # BGCs per structure route (T228); None = a report written before it
    routing: RoutingProvenance | None = None  # the table and parameters that routed the report (T228)
    metadata: dict[str, Any] = Field(default_factory=dict)
    step_status: StepStatus | None = None  # Chemical Structure's status level (T452); None = a report written before it


class ChamoisClass(BaseModel):
    """One ChemOnt class CHAMOIS predicts for a BGC (``ChamoisPrediction.classes``, T51)."""

    model_config = ConfigDict(extra="ignore")

    chemont_id: str  # e.g. CHEMONTID:0000323, the class id of CHAMOIS' model
    name: str  # the class name CHAMOIS' model carries (e.g. "Organooxygen compounds")
    probability: float = Field(ge=0.0, le=1.0)


class ChamoisPrediction(BaseModel):
    """CHAMOIS' answer for the region GenBank of one BGC (``ChemicalClassification.chamois``, T51).

    CHAMOIS (Larralde & Zeller 2025) predicts ChemOnt classes from the genes of a BGC, so it
    needs no predicted structure; it is a producer separate from ClassyFire, which classifies
    the Chemical Structure SMILES. ``classes`` holds every class whose probability is at least
    ``probability_threshold`` (FunSuite's floor, ``TOOL_DEFAULTS["chamois"]["min_probability"]``, 0.9
    since 2026-11-08, above upstream's own positive call ``p > 0.5``; a report written before it holds
    0.5 and the classes above it), in the order of the model's classes; ``information_content`` is
    upstream's ``ic`` over its own call (``p > 0.5``). The whole probability matrix stays in the run's
    HDF5 file (``metadata.chamois`` of the report).
    """

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel  # upstream:chamois@<version>
    genbank_file: str  # the region GenBank file the prediction was made from
    record_name: str  # the LOCUS name of that record
    genes: int | None = None  # CDS features CHAMOIS took as genes (`chamois predict --cds`)
    information_content: float | None = None
    probability_threshold: float = Field(gt=0.0, lt=1.0)
    classes: list[ChamoisClass] = Field(default_factory=list)


class CuratedCompoundClassification(BaseModel):
    """The classification of ONE curated compound of a BGC (T603, board decision 68 D-C5: every compound is a record, none is a headline).

    ``key`` / ``name`` / ``smiles`` / ``structure_source`` / ``structure_origin`` / ``record_id`` / ``label`` / ``claim`` are the join's :class:`CuratedStructure`; ``curated_classes`` are MIBiG's own
    ``classes`` of the compound, recorded beside the tools' answers and never overwritten by them (``curated_class``). The ``npclassifier_*`` fields are NP-Classifier's answer (run locally), the
    ``classyfire_*`` fields ClassyFire's (T462: an entity without stereochemistry may answer a stereo SMILES, ``metadata.classyfire.matched_on`` says so), each ``None`` where the tool gave no
    answer (``metadata`` says why: ``npclassifier_error`` / ``classyfire_error``, ``withheld`` for a fragment). A curated compound is a known, published compound, so its structure may be sent to
    ClassyFire (the predicted scaffold of a curated BGC may not: D-C1). ``funsuite_rule_based_class`` is the BGC's backbone rule class (the rule reads the BGC's consensus class, not a structure), repeated
    here so a compound record is read alone; ``method`` is ``funsuite-heuristic:curated-compound-classification``."""

    model_config = ConfigDict(extra="ignore")

    key: str
    name: str
    smiles: str
    structure_origin: str
    structure_source: str
    record_id: str
    label: Literal["S1", "S2"]
    claim: Literal["curated_compound_set", "curated_analogue"]
    curated_classes: list[str] = Field(default_factory=list)
    structure_completeness: StructureCompleteness | None = None
    npclassifier_pathway: str | None = None
    npclassifier_superclass: str | None = None
    npclassifier_class: str | None = None
    classyfire_kingdom: str | None = None
    classyfire_superclass: str | None = None
    classyfire_class: str | None = None
    classyfire_subclass: str | None = None
    funsuite_rule_based_class: str | None = None
    method: MethodLabel
    metadata: dict[str, Any] = Field(default_factory=dict)


class CuratedClassSet(BaseModel):
    """The class of a BGC whose structure of record is curated (T603, decision 68 D-C5 A): the SET of its compounds' classes, no single headline. ``classes`` maps each vocabulary
    (``npclassifier_pathway``, ``npclassifier_class``, ``classyfire_class``, ``curated_class``) to the sorted distinct labels over the compounds that have an answer in it; ``compounds_answered`` counts those
    compounds per vocabulary; ``class_disagreement`` is true when, in some vocabulary, two answering compounds have different label sets, and ``disagreement_in`` names those vocabularies. A vocabulary no
    compound answers is absent from ``classes``. ``method`` is ``funsuite-heuristic:curated-class-set``."""

    model_config = ConfigDict(extra="ignore")

    basis: Literal["curated", "curated_analogue"]
    compounds: int
    classes: dict[str, list[str]] = Field(default_factory=dict)
    compounds_answered: dict[str, int] = Field(default_factory=dict)
    class_disagreement: bool = False
    disagreement_in: list[str] = Field(default_factory=list)
    method: MethodLabel


class PredictedBenchmark(BaseModel):
    """What the tools say of the superseded prediction of a curated BGC (T603, task 4): the predicted scaffold Chemical Structure made, classified locally (NP-Classifier) for the benchmark of the
    structure engine and never as the BGC's class. ``classyfire`` is ``None`` because the scaffold is never sent to an external service (D-C1; ``withheld`` says so). ``note`` is the fixed sentence
    ``PREDICTED_BENCHMARK_NOTE`` (a benchmark, not the chemistry of the cluster)."""

    model_config = ConfigDict(extra="ignore")

    smiles: str
    structure_completeness: StructureCompleteness | None = None
    structure_scope: StructureScope | None = None  # T454: the scope of the predicted scaffold, carried; None = not recorded
    npclassifier_pathway: str | None = None
    npclassifier_superclass: str | None = None
    npclassifier_class: str | None = None
    npclassifier: dict[str, Any] | None = None
    withheld: dict[str, str] = Field(default_factory=dict)
    note: str
    method: MethodLabel


#: The sentence of :class:`PredictedBenchmark` (T603).
PREDICTED_BENCHMARK_NOTE = (
    "Benchmark only: the prediction of Chemical Structure for a BGC whose structure of record is curated. Its class is not the class of the BGC; it is kept to compare the structure engine with the curated compounds."
)


class ChemicalClassification(BaseModel):
    """Chemical Classification: per-BGC class labels (BGC-MAC, CHAMOIS, MIBiG hit, FunSuite rule) and taxonomy slots.

    The ``classyfire_*`` and ``npclassifier_*`` slots are only ever filled by the tool's own answer
    (upstream NP-Classifier run locally, T38/T191, and the ClassyFire REST adapter, T39); FunSuite
    never derives them. Whenever a tool was not run or gave no answer they are ``None`` and
    ``metadata["provenance"]`` marks them ``not_computed``; a filled ClassyFire slot always has
    its ``chemont_id`` in ``metadata["classyfire"]``. ``chamois`` holds the ChemOnt classes
    CHAMOIS predicts from the BGC's genes (T51), with its own provenance; it never fills the
    ``classyfire_*`` slots. CHAMOIS is opt-in (T101): the block is ``None`` when the run did not
    ask for it (``metadata["chamois_requested"]`` is ``False``; nothing ran), or when it was
    requested and gave this BGC no prediction (``metadata["chamois_error"]`` says why: no region
    GenBank file, a run that failed, ...); reports older than T101 have no ``chamois_requested``. A BGC antiSMASH
    did not predict is not run for (T631, board decision 73): its ``chamois_error`` is the producer's
    ``skipped (no antiSMASH region: ...)``, which is no failure (the status counts only the BGCs with an antiSMASH region).

    ``metadata["classyfire_error"]`` / ``metadata["npclassifier_error"]`` (T141), with an optional
    ``classyfire_http_status`` (``int``; NP-Classifier has no HTTP status since T191, and a report
    written before it may still carry one, read as written), say why a tool has no
    answer for this record when the run asked for it and the structure was not withheld: the
    matching ``*_warnings`` message of the report, ``skipped (--skip-<service>, or
    <service>.enabled: false in the config)`` or ``no predicted SMILES``. Absent when the service
    answered, for a withheld structure (``metadata["withheld"]`` holds that reason) and in reports
    written before T141. ``metadata["bgc_mac_requested"]`` and ``metadata["bgc_mac_error"]`` (T429, T455) are
    BGC-MAC's, a BGC-level tool that runs for every route: BGC-MAC is opt-in (decision 55,
    ``funsuite chemical-classification --bgc-mac``), so ``bgc_mac_requested`` is ``False`` for a run that did not
    ask for it (nothing ran), and ``bgc_mac_error`` is then the producer's own word for a tool the run did not run,
    which starts ``skipped (``: ``skipped (BGC-MAC is opt-in: --bgc-mac not given)``, or ``skipped (--skip-bgc-mac)``
    for a run given that accepted no-op flag (a reader tells "not asked" from "failed" by that prefix alone). For a run
    that asked and gave this BGC no prediction it is the report's own ``bgc_mac_warnings`` text for this BGC (or the
    run-wide one); absent when BGC-MAC classified the BGC, and in reports written before T429.

    BGC-MAC is a **secondary opinion** (decision 55, T455): when it ran for a BGC, ``bgc_mac_prediction`` and
    ``bgc_mac_probabilities`` are upstream's, ``bgc_mac_top_probability`` is the probability of the top class
    (upstream's ``confidence``), ``bgc_mac_role`` is ``secondary_opinion`` and ``bgc_mac_correctness_note`` is the
    measured correctness (``bgc_mac_map.BGC_MAC_CORRECTNESS_NOTE``); all five are ``None`` when it did not run.
    It never sets or overrides a class: ``funsuite_rule_based_class``, ``mibig_chemical_class`` and the route read
    nothing of it. The web shows none of the five (older reports that carry them load unchanged).

    ``structure_completeness`` (T113) is the flag of ``predicted_structure_smiles``, copied from
    the Chemical Structure record or, when that record has none (a report older than T113), set by Chemical Classification's own
    check of the SMILES. For a ``partial`` structure (a wildcard atom: an unassigned module) neither
    tool is asked: the ``classyfire_*`` and ``npclassifier_*`` slots stay ``None`` and
    ``metadata["withheld"]["classyfire"|"npclassifier"]`` holds the reason; ``bgc_mac_*`` and
    ``chamois`` read the region GenBank file, not the SMILES, and are unaffected.

    ``structure_scope`` (T454) is the Chemical Structure record's, copied (``tool_scope.carried_route``): ``core_scaffold`` says the classes below are of the predicted core scaffold (no tailoring is modelled), not of the final
    metabolite; ``None`` for a record with no SMILES and for a Chemical Structure report written before T454.

    ``structure_gene_scope`` (T470, board decision 84) is the Chemical Structure record's ``metadata.gene_scope``, carried (``tool_scope.carried_route``): the genes the SMILES was made from, the core extent or the
    envelope. It is carried and not chosen: Chemical Classification has no scope option, ClassyFire and NP-Classifier classify that SMILES, and BGC-MAC and CHAMOIS read the envelope's region GenBank whatever it says.
    ``None`` for a Chemical Structure report written before T443 part b (never inferred).

    ``structure_route``, ``structure_source`` and ``structure_route_reason`` (T230) are the Chemical Structure record's, **copied,
    not judged** (``tool_scope.carried_route``): its locus route, where its SMILES came from and the reason that decided
    the route (T240: the first of its ``route_reasons`` that explains the route). All three are ``None`` for a Chemical Structure report written before the route existed (T228, T233): a
    route is never inferred from a missing one. A record whose route is known and is not ``A_ASSEMBLE`` holds no SMILES,
    so NP-Classifier and ClassyFire were not asked: the ``classyfire_*`` and ``npclassifier_*`` slots are ``None`` and
    ``metadata["withheld"]["classyfire"|"npclassifier"]`` holds ``route <name>: no structure is predicted for this
    route``. The BGC-level producers (BGC-MAC, CHAMOIS, the MIBiG class, the rule-based class) run for every route,
    ``SKIP`` included.
    """

    model_config = ConfigDict(extra="ignore")

    bgc_id: str
    predicted_structure_smiles: str | None = None
    structure_completeness: StructureCompleteness | None = None
    structure_route: StructureRoute | None = None  # Chemical Structure's locus route (T230); None = a Chemical Structure report written before it
    structure_source: Literal["assembled", "none"] | None = None  # Chemical Structure's structure_source (T230); None = idem
    structure_route_reason: RouteReason | None = None  # the Chemical Structure route_reasons entry that decided the route, unchanged (T230, T240); None = none recorded
    structure_scope: StructureScope | None = None  # Chemical Structure's structure_scope (T454): the classes below are of a core scaffold, not of the final metabolite; None = no SMILES or a Chemical Structure report written before it
    structure_gene_scope: StructureGeneScope | None = None  # the genes Chemical Structure read for the SMILES (its metadata.gene_scope, T470), carried; None = a Chemical Structure report written before T443 part b
    classyfire_kingdom: str | None = None
    classyfire_superclass: str | None = None
    classyfire_class: str | None = None
    classyfire_subclass: str | None = None
    npclassifier_pathway: str | None = None
    npclassifier_superclass: str | None = None
    npclassifier_class: str | None = None
    mibig_chemical_class: str | None = None  # T603: the ``class:subclass`` of the S1/S2 donor's MIBiG biosynthesis.classes ("; "-joined) when the run was joined; before T603 (and a run with no join): the KCB top hit's cluster_type, verbatim. metadata.mibig_chemical_class_source says which
    kcb_cluster_type: str | None = None  # T603: KnownClusterBlast's own cluster_type of the MIBiG top hit, kept as evidence; None = no hit, none recorded, or a report written before T603
    curated_compounds: list[CuratedCompoundClassification] | None = None  # T603: one record per curated compound (structure of record curated); None = not curated or a report written before T603
    class_set: CuratedClassSet | None = None  # T603: the BGC's class as the set of its curated compounds' classes; None = no curated compounds
    predicted_benchmark: PredictedBenchmark | None = None  # T603: the superseded prediction's classes, for the benchmark only; None = the prediction is not superseded
    funsuite_rule_based_class: str | None = None  # Consensus-class string rule (funsuite-heuristic:class-rule)
    scaffold_family: str | None = None
    bgc_mac_prediction: str | None = None  # Top BGC-MAC attention class (e.g. NRP, Polyketide, Terpene)
    bgc_mac_probabilities: dict[str, float] | None = None  # Probabilities across 6 BGC-MAC classes
    bgc_mac_top_probability: float | None = None  # Probability of the top BGC-MAC class (upstream's confidence); None = BGC-MAC did not run (T455)
    bgc_mac_role: Literal["secondary_opinion"] | None = None  # BGC-MAC never sets a class (decision 55); None = BGC-MAC did not run
    bgc_mac_correctness_note: str | None = None  # What was measured about BGC-MAC's correctness (bgc_mac_map.BGC_MAC_CORRECTNESS_NOTE); None = did not run
    chamois: ChamoisPrediction | None = None  # ChemOnt classes CHAMOIS predicts from the genes (T51)
    confidence: float | None = None
    method: MethodLabel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChemicalClassificationReport(BaseModel):
    """Top-level database container for Chemical Classification results."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    created_at: str
    total_classified_bgcs: int = 0
    classifications: list[ChemicalClassification] = Field(default_factory=list)
    classification_tsv_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    step_status: StepStatus | None = None  # Chemical Classification's status level (T452); None = a report written before it


class DeepPKEndpointPrediction(BaseModel):
    """One Deep-PK endpoint for one SMILES, as the Deep-PK service returned it (T91).

    ``prediction`` is the service's value (a number, or a label such as ``Safe``); ``probability``
    its ``Probability`` (classification endpoints only); ``interpretation`` its text verbatim.
    The API returns no task field: ``task`` is ``classification`` when it returned a probability
    for the endpoint and ``regression`` otherwise. It returns no unit either.
    """

    model_config = ConfigDict(extra="ignore")

    category: str
    name: str
    task: Literal["classification", "regression"]
    prediction: float | str
    probability: float | None = None
    interpretation: str | None = None


class DeepPKProfile(BaseModel):
    """Deep-PK's answer for the predicted SMILES of one BGC (``BioactivityProperties.deeppk``, T91).

    ``method`` is ``upstream:deep-pk@<retrieval date>`` (the API exposes no version);
    ``submitted_smiles`` is the SMILES the service predicted (another spelling of the BGC's own
    when the molecule came from the cache or was sent once for several spellings), ``job_id`` its job.
    """

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel
    submitted_smiles: str
    pred_type: str
    job_id: str
    retrieved_at: str
    endpoints: list[DeepPKEndpointPrediction] = Field(default_factory=list)
    response: RestResponse | None = None  # the provenance of the answer, with its response hash (T452); None = written before it


#: The label of every curated bioactivity of a compound profile (T604): MIBiG's own curation, an observation, never a prediction.
CURATED_OBSERVATION_LABEL = "observed (curated)"

#: The sentence of :class:`PredictedProfileBenchmark` (T604).
PREDICTED_PROFILE_BENCHMARK_NOTE = (
    "Benchmark only: the properties of the structure Chemical Structure predicted for a BGC whose structure of record is curated, computed locally and never sent to an external service. "
    "They are not the properties of the compounds of the cluster; those are in curated_compounds."
)


class CuratedBioactivityObservation(BaseModel):
    """A bioactivity MIBiG curated for a compound, shown beside the predictions (T604, board decision 68 D-C6 A): ``name`` as MIBiG's list words it, ``observed`` false for a tested and absent
    activity, ``references`` MIBiG's. ``label`` is always :data:`CURATED_OBSERVATION_LABEL`: it is an observation recorded by a curator, not a prediction and not FunSuite's result."""

    model_config = ConfigDict(extra="ignore")

    name: str
    observed: bool | None = None
    references: list[str] = Field(default_factory=list)
    label: Literal["observed (curated)"] = CURATED_OBSERVATION_LABEL


class PredictedActivityContradiction(BaseModel):
    """One predicted endpoint that contradicts one curated observation (T604): ``rule`` is the entry of ``TOOL_DEFAULTS["curated_bioactivity"]["contradiction_rules"]`` that maps the two (the
    mapping is data, ``funsuite-heuristic:curated-activity-contradiction``), ``predicted`` the service's value."""

    model_config = ConfigDict(extra="ignore")

    curated_name: str
    curated_observed: bool
    source: Literal["deeppk"]
    endpoint: str
    predicted: str
    rule: str


class CuratedActivityComparison(BaseModel):
    """What the comparison of a compound's predictions with its curated observations did (T604): ``rules`` the mapping rules in force, ``compared`` the (observation, endpoint) pairs a rule
    let it compare and ``reason`` why none was compared when ``compared`` is 0 (no rule maps a MIBiG bioactivity name to a Deep-PK endpoint: none is invented)."""

    model_config = ConfigDict(extra="ignore")

    rules: int = 0
    compared: int = 0
    reason: str | None = None
    method: MethodLabel


class CuratedCompoundProfile(BaseModel):
    """The properties of ONE curated compound of a BGC (T604, board decision 68 D-C1 and D-C6: every compound is a record, none is a headline).

    ``key`` / ``name`` / ``smiles`` / ``structure_source`` / ``structure_origin`` / ``record_id`` / ``label`` / ``claim`` are the join's :class:`CuratedStructure`. ``molecular_weight`` (PIKAChU),
    ``logp`` ... ``lipinski_violations`` (ADMET-AI) and ``deeppk`` (Deep-PK, opt-in; a curated compound is a known, published compound, so its structure may be sent) are PREDICTIONS computed on
    the curated structure, with the provenance of the tool in ``metadata.provenance``; ``curated_bioactivities`` are MIBiG's own observations, labelled ``observed (curated)``, listed whether or
    not any prediction exists. ``contradicts_curated`` is ``true`` when a predicted endpoint contradicts an observation under a mapping rule, ``false`` when pairs were compared and none
    contradicts, and ``null`` when none could be compared (``activity_comparison`` says why: that is not agreement)."""

    model_config = ConfigDict(extra="ignore")

    key: str
    name: str
    smiles: str
    structure_origin: str
    structure_source: str
    record_id: str
    label: Literal["S1", "S2"]
    claim: Literal["curated_compound_set", "curated_analogue"]
    structure_completeness: StructureCompleteness | None = None
    molecular_weight: float | None = None
    logp: float | None = None
    tpsa: float | None = None
    hbd: int | None = None
    hba: int | None = None
    qed: float | None = None
    lipinski_violations: int | None = None
    deeppk: DeepPKProfile | None = None
    curated_bioactivities: list[CuratedBioactivityObservation] = Field(default_factory=list)
    contradicts_curated: bool | None = None
    contradictions: list[PredictedActivityContradiction] = Field(default_factory=list)
    activity_comparison: CuratedActivityComparison | None = None
    method: MethodLabel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class PredictedProfileBenchmark(BaseModel):
    """The properties of the superseded prediction of a curated BGC (T604, task 1): the predicted scaffold's mass and ADMET-AI profile computed LOCALLY for the benchmark of the structure engine,
    never as a property of the cluster and never sent to Deep-PK (``withheld`` says so). ``note`` is the fixed sentence :data:`PREDICTED_PROFILE_BENCHMARK_NOTE`."""

    model_config = ConfigDict(extra="ignore")

    smiles: str
    structure_completeness: StructureCompleteness | None = None
    structure_scope: StructureScope | None = None  # T454: the scope of the predicted scaffold, carried; None = not recorded
    molecular_weight: float | None = None
    logp: float | None = None
    tpsa: float | None = None
    hbd: int | None = None
    hba: int | None = None
    qed: float | None = None
    lipinski_violations: int | None = None
    admet_ai: dict[str, Any] | None = None
    withheld: dict[str, str] = Field(default_factory=dict)
    note: str
    method: MethodLabel | None = None


class BioactivityProperties(BaseModel):
    """Bioactivity & Properties record for one BGC.

    ``molecular_weight`` comes from PIKAChU (average mass of the predicted SMILES,
    ``upstream:pikachu-chem@<version>``); ``logp``, ``tpsa``, ``hbd``, ``hba``, ``qed`` and
    ``lipinski_violations`` from ADMET-AI (the upstream ``admet_predict`` command,
    ``upstream:admet-ai@<version>``, T40; the rest of its row is kept in
    ``metadata["admet_ai"]``). ``deeppk`` holds the Deep-PK service's own endpoints with their
    own provenance (T91); it never fills or overrides an ADMET-AI field. Deep-PK is opt-in (T95):
    the block is ``None`` when the run did not ask for it (``metadata["deeppk_requested"]`` is
    ``False``; nothing was sent), when there is no SMILES, or when the service did not predict the
    SMILES (reason in ``metadata["deeppk_error"]``); reports older than T95 have no
    ``deeppk_requested`` key. ADMET-AI's six fields are ``None`` with their reason in
    ``metadata["admet_ai_error"]`` when ADMET-AI could not profile the SMILES or (T429) when the run
    skipped it (``skipped (--skip-admet-ai / ...)``, written on each record that would have reached it).
    ``structure_completeness`` (T113) is the flag of ``predicted_structure_smiles`` (copied from the
    record Bioactivity & Properties reads, or set by Bioactivity & Properties' own check when it has none). For a ``partial``
    structure (a wildcard atom: an unassigned module) the molecular weight, the ADMET-AI fields and
    ``deeppk`` stay ``None`` and ``metadata["withheld"]["molecular_weight"|"admet_ai"|"deeppk"]``
    holds the reason: a mass, a QED or a toxicity endpoint of a fragment is not a property of any
    compound, and nothing is sent to Deep-PK for it.
    ``structure_scope`` (T454) is the Chemical Structure record's, copied through the Chemical Classification record when that is the report Bioactivity & Properties reads: ``core_scaffold`` says the molecular weight, logP, TPSA, QED and every ADMET-AI and Deep-PK value
    are of the predicted core scaffold, not of the final metabolite; ``None`` for a record with no SMILES and for a report written before T454.

    ``structure_gene_scope`` (T470, board decision 84) is the Chemical Structure record's ``metadata.gene_scope``, carried the same way: the genes the SMILES was made from (the core extent or the envelope). Bioactivity &
    Properties reads no gene and has no scope option; ``None`` for a Chemical Structure report written before T443 part b (never inferred).

    ``structure_route``, ``structure_source`` and ``structure_route_reason`` (T230) are the Chemical Structure record's, **copied, not
    judged** (``tool_scope.carried_route``), through the Chemical Classification record when that is the report Bioactivity & Properties reads: its locus
    route, where its SMILES came from and the reason that decided the route (T240: the first of its ``route_reasons`` that
    explains the route); ``None`` for a report written before the
    route existed. A record whose route is known and is not ``A_ASSEMBLE`` holds no SMILES, so the molecular weight, the
    ADMET-AI fields and ``deeppk`` stay ``None`` and ``metadata["withheld"]["molecular_weight"|"admet_ai"|"deeppk"]``
    holds ``route <name>: no structure is predicted for this route``. Bioactivity & Properties has no BGC-level tool today.
    ``rotatable_bonds``, the five bioactivity scores and
    ``predicted_targets`` stay ``None`` / empty and are declared ``not_computed`` in
    ``metadata["provenance"]``, as are the ADMET-AI fields when it is skipped or cannot
    parse the SMILES. ``method`` names the tool behind the drug-likeness profile (ADMET-AI
    when it ran for the SMILES, else PIKAChU when only the mass was computed, else
    ``not_computed``); ``metadata["provenance"]`` gives the source of every field.
    """

    model_config = ConfigDict(extra="ignore")

    bgc_id: str
    predicted_structure_smiles: str | None = None
    structure_completeness: StructureCompleteness | None = None
    structure_route: StructureRoute | None = None  # Chemical Structure's locus route (T230); None = a report written before it
    structure_source: Literal["assembled", "none"] | None = None  # Chemical Structure's structure_source (T230); None = idem
    structure_route_reason: RouteReason | None = None  # the Chemical Structure route_reasons entry that decided the route, unchanged (T230, T240); None = none recorded
    structure_scope: StructureScope | None = None  # Chemical Structure's structure_scope (T454): the values below are of a core scaffold, not of the final metabolite; None = no SMILES or a Chemical Structure report written before it
    structure_gene_scope: StructureGeneScope | None = None  # the genes Chemical Structure read for the SMILES (its metadata.gene_scope, T470), carried through Chemical Classification; None = not recorded
    # Physicochemical & drug-likeness properties
    molecular_weight: float | None = None
    logp: float | None = None
    tpsa: float | None = None
    hbd: int | None = None
    hba: int | None = None
    rotatable_bonds: int | None = None
    qed: float | None = None
    lipinski_violations: int | None = None
    # Bioactivity propensity scores
    antibacterial_score: float | None = None
    antifungal_score: float | None = None
    cytotoxic_anticancer_score: float | None = None
    antiviral_score: float | None = None
    immunosuppressive_score: float | None = None
    predicted_targets: list[str] = Field(default_factory=list)
    # Deep-PK pharmacokinetic and toxicity endpoints (T91), kept apart from ADMET-AI's fields
    deeppk: DeepPKProfile | None = None
    # T604 (board decision 68 D-C1, D-C6): a BGC whose structure of record is curated has one profile per curated compound; its own physchem and Deep-PK fields above are then null
    # (the prediction is superseded) and what Bioactivity & Properties computed locally for the predicted scaffold is in ``predicted_benchmark``. ``None`` = a report written before T604 or a BGC without a curated structure.
    curated_compounds: list[CuratedCompoundProfile] | None = None
    predicted_benchmark: PredictedProfileBenchmark | None = None
    method: MethodLabel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class BioactivityPropertiesReport(BaseModel):
    """Top-level database container for Bioactivity & Properties results."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    created_at: str
    total_evaluated_bgcs: int = 0
    predictions: list[BioactivityProperties] = Field(default_factory=list)
    bioactivity_tsv_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    step_status: StepStatus | None = None  # Bioactivity & Properties' status level (T452); None = a report written before it



# ---------------------------------------------------------------------------
# Gene Prediction (T547, board decision 65, ``docs/gene_prediction.md`` §7, ``docs/data_dictionary.md`` §14)
#
# The report of the opt-in step that predicts the protein-coding genes of ONE small genomic sequence before BGC Mining:
# ``gene_prediction/gene_prediction.json`` (``step_reports.GENE_PREDICTION_REPORT``). It records what the step was given (the
# input the guard accepted), how it was asked to work (the limit applied, the strategy, the policy version), what ran (the
# tools of the strategy, each with the facts of its run) and what it made (the intact gene models, the candidates it
# rejected, the lesion loci it set aside). Coordinates are 1-based inclusive, strand ``1`` / ``-1``. Nothing is inferred: a
# value a tool did not give is ``None``. The server's merge puts a summary (``GenePredictionSummary``) into the dataset the
# web loads (``metadata.gene_prediction``) and the step's status level into ``metadata.step_status.gene_prediction``.
# ---------------------------------------------------------------------------

#: What a tool of Gene Prediction's strategy does (``GenePredictorRun.role``): the gene predictors make the models; the others work on
#: their output or beside it (spec §4). Only a ``predictor`` counts as the step having made something (``step_status``).
GENE_PREDICTION_ROLES: tuple[str, ...] = (
    "predictor",
    "protein_evidence",
    "consensus",
    "host_curation",
    "projection",
    "domain_scan",
    "family_finder",
)
GenePredictionRole = Literal[
    "predictor", "protein_evidence", "consensus", "host_curation", "projection", "domain_scan", "family_finder"
]

#: How one tool of the strategy fared in this report: ``answered``, ``failed``, or ``not_requested`` (the strategy did not ask for it
#: in this run: no host to curate with, a tool the user opted out of at setup).
GenePredictorState = Literal["answered", "failed", "not_requested"]

#: The stage of the strategy that decided a kept gene (T815, ``GenePredictionSummary.genes_by_stage``; ``gene_prediction/genes_per_tool.py`` ``GENE_STAGES`` is the order).
GeneStage = Literal["consensus", "host_model", "rescue", "projection", "family_domain_choice"]

#: The formats of the input the guard reads.
GenePredictionInputFormat = Literal["genbank", "fasta"]

#: The flags a kept gene model can carry (spec §5, the intact-model gate): ``boundary_partial`` (the ORF runs off the end of the sequence at one end
#: or both: T544 D2, T551; the model's ``partial_5`` / ``partial_3`` say which), ``ambiguous_residues`` (a codon holds an IUPAC ambiguity code),
#: ``possible_truncation_at_lesion`` (an intact-looking model that a called lesion puts in doubt, T544 D6 and T581: the lesion lies outside the model's CDS but inside a consensus of
#: lesion-flagged alignments that spans it, or the model's terminal stop codon is the site of a called in-frame stop, or the model holds a called frameshift inside its CDS), ``single_source``
#: (T559, the strategies ``combined`` and ``combined_evm``: exactly one predictor has a model there, no other predictor's model overlaps it; the user's relaxed rule of 2026-10-29, spec §5a).
#: T628 (board decision 72) adds ``lesion_in_intron``: the model holds a *called* frameshift or in-frame stop inside one of its own introns (the predictor spliced around the lesion). No model is
#: dropped for it (decision 65, D6 and D7); the flag is set on every kept gene, not only on a Starship component.
#: T783 adds ``weak_gene_model``: no intact protein alignment supports the model (``support.protein_alignments_intact`` is 0), exactly one predictor proposed it
#: (``support.predictors_agreeing`` is 1), both counts recorded, and no host-genome model backs the gene (``curation``); derived by ``funsuite_bgc_np.weak_gene_model`` and nothing else. It is not ``single_source`` (the relaxed rescue's
#: flag: no other predictor's model overlaps the model).
GENE_PREDICTION_GENE_FLAGS: tuple[str, ...] = (
    "boundary_partial", "ambiguous_residues", "possible_truncation_at_lesion", "single_source", "lesion_in_intron", "weak_gene_model"
)
GenePredictionGeneFlag = Literal[
    "boundary_partial", "ambiguous_residues", "possible_truncation_at_lesion", "single_source", "lesion_in_intron", "weak_gene_model"
]

#: The flag of a report with zero kept genes that is a result, not a failure (spec §7).
GENE_PREDICTION_NO_GENE_FLAG = "no_gene_predicted"
GenePredictionReportFlag = Literal["no_gene_predicted"]

#: Where the host-genome models of a run came from (spec §1.6): fetched from NCBI at run time, read from a given file, or none.
HostModelsSource = Literal["ncbi", "file", "none"]
#: How the host-model step ended: ``used``; ``not_requested`` (the run did not ask for host models); ``no_host`` (no host found);
#: ``no_annotation`` (a host assembly was found and carries no annotation: T564); ``unavailable`` (the fetch failed or ``--offline`` found the
#: cache without it, with the reason); ``placement_failed`` (the sequence did not place on the host assembly at the accepted identity).
HostModelsStatus = Literal["used", "not_requested", "no_host", "no_annotation", "unavailable", "placement_failed"]
#: Where a host assembly was named, in the order the lookup tries them (T564, spec §2): the option ``--host-assembly``, the sample sheet's
#: ``host_assembly`` column (T552), the GenBank ``DBLINK Assembly:`` line, the Starbase structured comment's ``Host-Assembly``, the organism
#: (and strain) name searched at NCBI, or a ``--host-models`` file.
HostLookupSource = Literal["option", "sample_sheet", "dblink", "starbase_comment", "organism_name", "file"]
#: What one step of the lookup found: ``used`` (the host the run went on with), ``not_given`` (nothing there), ``not_an_accession`` (a name that
#: is not an INSDC assembly accession, e.g. a JGI portal id), ``not_found`` (NCBI has no such assembly), ``no_annotation``, ``placement_failed``
#: (the sequence did not place on that assembly), ``unavailable`` (the fetch failed) or, since T587 (board decision 84), ``not_same_strain`` (the assembly is not of the same species AND the same strain as
#: the input, or the check could not be made: it counts as no host assembly found; ``HostLookupAttempt.identity`` says why).
HostLookupOutcome = Literal["used", "not_given", "not_an_accession", "not_found", "no_annotation", "placement_failed", "unavailable", "not_same_strain"]
#: What the check of a host assembly's identity found (T587): ``same_species_and_strain`` (the only verdict that lets an assembly be a host), ``different_species``, ``species_not_assessed`` (the input's or the
#: assembly's taxon has no species in the pinned NCBI Taxonomy), ``different_strain`` (both record a strain and no recorded name of the assembly is the input's) or ``strain_not_recorded`` (the input, the assembly or
#: both record none: ``HostIdentityCheck.strain_missing_on`` says which).
HostIdentityVerdict = Literal["same_species_and_strain", "different_species", "species_not_assessed", "different_strain", "strain_not_recorded"]
HOST_IDENTITY_METHOD = heuristic_method("host-same-strain")
#: The annotation a host model comes from, in the order of precedence (spec §5a): RefSeq > GenBank > a file the user gave.
HostAnnotationSource = Literal["refseq", "genbank", "user_supplied"]
#: What a curation record says happened to a locus (spec §5a): an intact host model adopted where the consensus had none
#: (``host_recovered``) or in place of a differently structured prediction (``host_corrected``); a host model the prediction
#: outweighed (``host_model_conflict``, the prediction stays); a host model that failed the gate (``host_model_defect``); a model
#: kept from one predictor in an empty locus (``single_source``); a model the rescue adopted where the consensus left none and two predictors agree on it or a protein alignment
#: supports it (``supported_rescue``, T559); an intact projection from a related species (``homology_projected``). T565 adds ``host_confirmed``: an intact host model whose CDS structure is exactly
#: that of a prediction (the prediction stays, tagged with the host annotation that agrees with it).
#: T570 adds ``family_domain_choice``: a model chosen at a family locus because its family domain is the most complete among the gate-passing candidates (spec §5a).
CurationKind = Literal[
    "host_recovered", "host_corrected", "host_confirmed", "host_model_conflict", "host_model_defect", "single_source", "supported_rescue", "homology_projected", "family_domain_choice"
]
GENE_PREDICTION_CURATION_METHOD = heuristic_method("host-curation")
GENE_PREDICTION_PROJECTION_METHOD = heuristic_method("related-species-projection")
#: How close a related species is to the input's organism (T566, spec §5a): the same species, the same genus, the same family or any other species of the partition; ``unknown`` when the
#: input records no taxon (the order is then not used: every organism is equal).
RelatedSpeciesRank = Literal["same_species", "same_genus", "same_family", "other", "unknown"]
#: Where a projecting protein comes from: the OrthoDB v13.0 Pezizomycotina partition installed by ``funsuite setup`` or, when the partition holds no organism of the input's genus, the protein
#: set of an annotated NCBI assembly fetched at run time.
RelatedSpeciesSource = Literal["orthodb", "ncbi"]
#: How the related-species projection ended: ``applied`` (it ran), ``not_requested`` (the caller did not ask for it) or ``skipped`` (it could not run, with the reason).
RelatedSpeciesState = Literal["applied", "not_requested", "skipped"]
#: What became of the NCBI fallback (T561 N8): ``not_needed`` (the partition holds an organism of the input's genus), ``not_applicable`` (the input's genus is not known),
#: ``used`` (the proteomes of the nearest annotated assemblies were fetched and searched), ``no_assemblies`` (NCBI lists no annotated assembly of the genus or family) or ``unavailable``
#: (the fetch failed, or ``--offline`` found the cache without it: recorded, never a failure of the step on its own).
RelatedSpeciesFallbackState = Literal["not_needed", "not_applicable", "used", "no_assemblies", "unavailable"]

GENE_PREDICTION_INPUT_METHOD = heuristic_method("gene-prediction-input-guard")
GENE_PREDICTION_SUPPORT_METHOD = heuristic_method("gene-prediction-support")

_SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
_RULE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")

#: A sha256 as 64 lower-case hexadecimal digits.
Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class GenePredictionInput(BaseModel):
    """The input the guard accepted (``GenePredictionReport.input``): one record of one file.

    ``path`` is the sequence file (a pointer, absolute: data dictionary §0b), ``file_sha256`` the sha256 of its bytes (what BGC
    Mining compares to refuse a Gene Prediction output made from another input) and ``sequence_sha256`` that of the uppercased sequence
    the predictors received. ``organism``, ``strain``, ``taxonomy`` and ``tax_id`` are the fields
    ``consolidation.genome_io.extract_taxonomic_metadata`` reads (a FASTA gives none: nothing is taken from a header).
    ``non_acgt_bp`` counts the N and ambiguity-code bases. ``method`` is the guard's.
    """

    model_config = ConfigDict(extra="forbid")

    path: str
    file_format: GenePredictionInputFormat
    record_id: str
    length_bp: int = Field(ge=1)
    file_sha256: Sha256Hex
    sequence_sha256: Sha256Hex
    non_acgt_bp: int | None = Field(default=None, ge=0)
    organism: str | None = None
    strain: str | None = None
    taxonomy: list[str] = Field(default_factory=list)
    tax_id: str | None = None
    method: MethodLabel = GENE_PREDICTION_INPUT_METHOD

    @model_validator(mode="after")
    def _check_input(self) -> GenePredictionInput:
        if not self.record_id.strip():
            raise ValueError("the input names its record")
        if self.non_acgt_bp is not None and self.non_acgt_bp > self.length_bp:
            raise ValueError("non_acgt_bp cannot exceed length_bp")
        return self


class GenePredictionMember(BaseModel):
    """One tool the strategy is made of (``GenePredictionReport.strategy_members``): whether setup installed it, whether it ran in
    this report and whether the user opted out of it at setup (ANNEVO, decision T543 D3).

    An opted-out member is not installed and does not run, and is never a failure. A member that ran is installed.
    """

    model_config = ConfigDict(extra="forbid")

    tool: str
    label: str
    role: GenePredictionRole
    installed: bool
    run: bool
    opted_out: bool = False

    @model_validator(mode="after")
    def _check_member(self) -> GenePredictionMember:
        if self.run and not self.installed:
            raise ValueError(f"{self.tool}: a member that ran is installed")
        if self.opted_out and (self.installed or self.run):
            raise ValueError(f"{self.tool}: a member the user opted out of is neither installed nor run")
        return self


class GenePredictorRun(BaseModel):
    """One tool of the strategy as this report records it (``GenePredictionReport.predictors``): how it fared and the facts of its run.

    ``state`` is ``answered`` (the tool ran and gave its output, possibly no gene), ``failed`` (with the ``reasons`` recorded) or
    ``not_requested`` (the strategy did not ask for it in this run, with the reason). ``required`` marks a tool the strategy cannot
    do without: when it fails the step is ``failed`` (``step_status.gene_prediction_status``). ``method`` is
    ``upstream:<tool>@<version>`` for a tool's own output and ``funsuite-heuristic:<name>`` for a FunSuite rule. ``version``,
    ``commit``, ``model_name`` and ``model_sha256`` identify the code and weights; ``argv`` is the command line the tool was
    started with; ``parameters`` holds the facts of the run that decide its output (geneML's threshold mode and value, Tiberius'
    chunk length) as the tool or FunSuite recorded them. ``genes_called`` is how many gene models the tool proposed, before the
    gate; ``raw_dir`` its own files, kept unchanged (relative to the step's directory).

    T766 adds the two counts of the KEPT genes (``None`` = not recorded, a report written before it, and for a tool that has nothing to
    count; never ``0`` for either), by ONE rule per role (``gene_prediction/genes_per_tool.py``, ``funsuite-heuristic:genes-per-tool``,
    ``docs/gene_prediction.md`` §7): ``genes_kept`` is how many kept genes resulted from the tool (a predictor: the genes whose ``sources``
    name it; the consensus: the genes that came out of its consensus; the projection: the projected genes; host-genome models: the genes
    that came from a host model) and ``genes_supported`` how many kept genes its evidence supports without its having proposed them
    (miniprot: the genes an intact alignment supports, ``PredictedGeneSupport``; host-genome models: the genes whose CDS structure a lifted
    host model has).
    """

    model_config = ConfigDict(extra="forbid")

    tool: str
    label: str
    role: GenePredictionRole
    state: GenePredictorState
    required: bool = False
    reasons: list[StepStatusReason] = Field(default_factory=list)
    note: str | None = None
    method: MethodLabel | None = None
    version: str | None = None
    commit: str | None = None
    model_name: str | None = None
    model_sha256: Sha256Hex | None = None
    argv: list[str] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)
    genes_called: int | None = Field(default=None, ge=0)
    genes_kept: int | None = Field(default=None, ge=0)
    genes_supported: int | None = Field(default=None, ge=0)
    wall_time_s: float | None = Field(default=None, ge=0)
    raw_dir: str | None = None

    @model_validator(mode="after")
    def _check_run(self) -> GenePredictorRun:
        if self.state == "answered" and self.reasons:
            raise ValueError(f"{self.tool}: a tool that answered gives no failure reason")
        if self.state != "answered" and self.genes_called:
            raise ValueError(f"{self.tool}: only a tool that answered proposes gene models")
        if self.state != "answered" and (self.genes_kept or self.genes_supported):
            raise ValueError(f"{self.tool}: only a tool that answered has kept genes")
        return self


class GenePredictionSegment(BaseModel):
    """One CDS segment of a gene model: 1-based inclusive coordinates on the input sequence, in ascending order whatever the
    strand. ``phase`` is the GFF3 phase (0, 1 or 2) of the segment, ``None`` where the producer does not record it."""

    model_config = ConfigDict(extra="forbid")

    start: int = Field(ge=1)
    end: int = Field(ge=1)
    phase: Literal[0, 1, 2] | None = None

    @model_validator(mode="after")
    def _check_span(self) -> GenePredictionSegment:
        if self.start > self.end:
            raise ValueError(f"segment start {self.start} > end {self.end}")
        return self


class PredictedGeneSource(BaseModel):
    """A tool that proposed the gene model as it stands (``PredictedGene.sources``): its id, the provenance of its proposal
    (``upstream:<tool>@<version>``) and the id the tool's own output gave the candidate."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    method: MethodLabel
    candidate_id: str | None = None


class PredictedGeneSupport(BaseModel):
    """What backs a gene model (``PredictedGene.support``): how many predictors proposed this very CDS structure, and how many protein
    alignments support it (``protein_alignments_intact``) or flag a lesion over it (``protein_alignments_lesion``), all made by one function whatever stage kept the gene
    (``gene_prediction/strategies.py`` ``_support_of``, T767). A count the step
    did not make is ``None`` (not recorded), never ``0``. ``method`` is ``funsuite-heuristic:gene-prediction-support``."""

    model_config = ConfigDict(extra="forbid")

    method: MethodLabel = GENE_PREDICTION_SUPPORT_METHOD
    predictors_agreeing: int | None = Field(default=None, ge=0)
    protein_alignments_intact: int | None = Field(default=None, ge=0)
    protein_alignments_lesion: int | None = Field(default=None, ge=0)


class ProjectedFrom(BaseModel):
    """Where a ``homology_projected`` gene comes from (``PredictedGene.projected_from`` and ``CurationRecord.projected_from``, T566): the protein of a related species that miniprot
    aligned to the input and whose alignment became the gene's CDS.

    ``protein`` is the projecting protein's accession (an OrthoDB id such as ``330879_0:000157``, or an NCBI protein accession), ``organism`` its organism's name and ``taxon_id`` the
    organism's NCBI taxon id (``None`` where the source records none). ``source`` is ``orthodb`` or ``ncbi``; ``assembly_accession`` the assembly the organism's proteome was built from (the
    OrthoDB organism table's, or the fetched assembly's). ``rank`` is how close the organism is to the input's (``unknown``: the input records no taxon, so every organism is equal);
    ``identity`` and ``query_coverage`` are miniprot's own numbers for the alignment (the fraction of identical positions, and the fraction of the protein it covers);
    ``references`` is how many aligned proteins gave this very CDS structure, ``alignment_id`` miniprot's name for the alignment and ``method`` the rule that adopted it
    (``funsuite-heuristic:related-species-projection``; the alignment itself is ``upstream:miniprot@<version>``)."""

    model_config = ConfigDict(extra="forbid")

    protein: str
    organism: str | None = None
    taxon_id: str | None = None
    source: RelatedSpeciesSource
    assembly_accession: str | None = None
    rank: RelatedSpeciesRank
    identity: float | None = Field(default=None, ge=0, le=1)
    query_coverage: float | None = Field(default=None, ge=0, le=1)
    references: int | None = Field(default=None, ge=1)
    alignment_id: str | None = None
    method: MethodLabel = GENE_PREDICTION_PROJECTION_METHOD


#: What a kept gene at a family locus records of the family-domain choice (T570, ``PredictedGene.family``): the families of the locus, the coverage of the family HMM by the chosen
#: protein and what the choice did (``kept``: the model the combination had is the chosen one; ``replaced``: it replaced the combination's model; ``adopted``: a gene where the locus was empty).
FamilyChoiceKind = Literal["kept", "replaced", "adopted"]
FAMILY_DOMAIN_CHOICE_METHOD = heuristic_method("family-domain-choice")
UNCURATED_DOMAIN_METHOD = heuristic_method("uncurated-domain-registration")
FAMILY_LOCUS_MERGE_METHOD = heuristic_method("family-locus-merge")


class PredictedGeneFamily(BaseModel):
    """The family-domain choice behind a kept gene that lies at a family locus (``PredictedGene.family``, T570, spec §5a, data dictionary §14.AD).

    ``families`` are starfish's gene families the locus carries, ``domain_coverage`` is the share of the family HMM (starfish's or Pfam's: ``profile``) that the gene's protein covers
    (0 to 1; ``hmmsearch --max`` semantics, fixed Z), ``choice`` what the choice did, ``site`` the choice record's id (``GenePredictionReport.family_domain.choices``). ``method`` is
    ``funsuite-heuristic:family-domain-choice``; the HMM search itself is ``upstream:pyhmmer@<version>``."""

    model_config = ConfigDict(extra="forbid")

    families: list[StarfishFamilyKey] = Field(min_length=1)
    domain_coverage: float | None = Field(default=None, ge=0, le=1)
    profile: str | None = None
    choice: FamilyChoiceKind
    site: str
    method: MethodLabel = FAMILY_DOMAIN_CHOICE_METHOD


class PredictedGene(BaseModel):
    """One intact protein-coding gene model Gene Prediction kept (``GenePredictionReport.genes``).

    ``locus_tag`` is the gene's identity from here on (decision 34). ``start`` and ``end`` span the CDS (1-based inclusive) and
    ``segments`` are its parts, ascending (one for a gene with no intron). ``codon_start`` is the GenBank ``/codon_start``: 2 or 3
    only where the model is cut at the 5' end. ``partial_5`` and ``partial_3`` mark an ORF that runs off the sequence end (the 5' end
    in transcript orientation: the low coordinate on the ``+`` strand, the high one on the ``-`` strand); a model that is partial
    anywhere else is not intact and is not kept (spec §5). ``protein_key`` is FunSuite's sequence key of the translation (the
    sha256 of the normalised protein, ``bgc_annotate.md`` §1.5), the key BGC Annotate searches by. ``sources`` are the tools that
    proposed this model, ``support`` what backs it and ``flags`` what a reader should know.
    """

    model_config = ConfigDict(extra="forbid")

    locus_tag: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    segments: list[GenePredictionSegment] = Field(min_length=1)
    codon_start: Literal[1, 2, 3] = 1
    partial_5: bool = False
    partial_3: bool = False
    protein_key: str
    sources: list[PredictedGeneSource] = Field(default_factory=list)
    support: PredictedGeneSupport | None = None
    flags: list[GenePredictionGeneFlag] = Field(default_factory=list)
    curation: CurationKind | None = None
    host_source: HostAnnotationSource | None = None
    projected_from: ProjectedFrom | None = None
    family: PredictedGeneFamily | None = None

    @field_validator("protein_key")
    @classmethod
    def _protein_key(cls, value: str) -> str:
        if not SEQUENCE_KEY_PATTERN.match(value):
            raise ValueError("protein_key is the sequence key: 64 lower-case hexadecimal digits")
        return value

    @model_validator(mode="after")
    def _check_gene(self) -> PredictedGene:
        if not self.locus_tag.strip() or any(ch.isspace() for ch in self.locus_tag):
            raise ValueError("a locus tag is not empty and holds no whitespace")
        if self.start > self.end:
            raise ValueError(f"{self.locus_tag}: start {self.start} > end {self.end}")
        parts = self.segments
        if parts[0].start != self.start or parts[-1].end != self.end:
            raise ValueError(f"{self.locus_tag}: the segments span {parts[0].start}-{parts[-1].end}, not {self.start}-{self.end}")
        for before, after in zip(parts, parts[1:], strict=False):
            if after.start <= before.end:
                raise ValueError(f"{self.locus_tag}: segments are ascending and do not overlap")
        if self.codon_start != 1 and not self.partial_5:
            raise ValueError(f"{self.locus_tag}: codon_start {self.codon_start} is only for a model cut at its 5' end (partial_5)")
        if len(set(self.flags)) != len(self.flags):
            raise ValueError(f"{self.locus_tag}: a flag is listed once")
        if ("boundary_partial" in self.flags) != (self.partial_5 or self.partial_3):
            raise ValueError(f"{self.locus_tag}: the flag boundary_partial is set exactly when partial_5 or partial_3 is")
        return self


class RejectedModel(BaseModel):
    """A candidate gene model the intact-model gate rejected (``GenePredictionReport.rejected``, ``rejected_models.tsv``): the tool
    that proposed it, where it lies, the gate rule it broke (``rule``, an id of the gate), the value measured and the reason."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    rule: str
    reason: str
    value: str | None = None
    candidate_id: str | None = None

    @model_validator(mode="after")
    def _check_rejection(self) -> RejectedModel:
        if self.start > self.end:
            raise ValueError(f"rejected candidate start {self.start} > end {self.end}")
        if not _RULE_ID_PATTERN.match(self.rule):
            raise ValueError("rule is a lower-case id of the gate (letters, digits, underscore)")
        return self


class LesionLocus(BaseModel):
    """A locus where protein alignments signal a lesion (a frameshift or an internal stop in the reference's frame) and no intact
    model exists (``GenePredictionReport.deferred_lesion_loci``, spec §5): it is listed here, never written as a feature. ``tool`` is
    the aligner, ``alignments`` how many flagged alignments overlap the locus and ``signals`` what they flagged."""

    model_config = ConfigDict(extra="forbid")

    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    alignments: int = Field(ge=1)
    signals: list[str] = Field(default_factory=list)
    tool: str | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def _check_locus(self) -> LesionLocus:
        if self.start > self.end:
            raise ValueError(f"lesion locus start {self.start} > end {self.end}")
        return self


class UnsupportedCandidate(BaseModel):
    """A candidate that passed the gate but was not kept (``GenePredictionReport.unsupported_candidates``,
    ``unsupported_candidates.tsv``): a loser of the rescue rule (spec §5a). ``overlaps_locus_tag`` names the kept gene it lost to."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    reason: str
    overlaps_locus_tag: str | None = None
    candidate_id: str | None = None

    @model_validator(mode="after")
    def _check_candidate(self) -> UnsupportedCandidate:
        if self.start > self.end:
            raise ValueError(f"candidate start {self.start} > end {self.end}")
        return self


class EvidenceFile(BaseModel):
    """One file of an evidence set with the checksums its provenance rests on (``EvidenceSetRecord.files``)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    md5: str | None = None
    sha256: Sha256Hex | None = None
    size_bytes: int | None = Field(default=None, ge=0)


class EvidenceSetRecord(BaseModel):
    """The provenance of one protein-evidence set the run used (``GenePredictionReport.evidence``, T562): the OrthoDB partition, the
    light set, the MetaEuk database. ``release`` is the set's own version, ``filter`` the rule that cut it, ``files`` the files
    with their checksums and ``record_count`` how many proteins it holds. ``details`` holds tool-specific build facts (a database's
    bytes and build time), as recorded."""

    model_config = ConfigDict(extra="forbid")

    name: str
    release: str | None = None
    source: str | None = None
    licence: str | None = None
    filter: str | None = None
    record_count: int | None = Field(default=None, ge=0)
    files: list[EvidenceFile] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class HostFetch(BaseModel):
    """One fetch of host-genome data at run time (``HostModelsRecord.fetches``): the URL, when, the bytes received and their sha256.
    ``cached`` is ``True`` when the answer came from the run's cache and no request was made (``retrieved_at`` is then the date of the original
    retrieval). ``accession`` is the accession.version the cache is keyed by and ``kind`` what the answer is (``dataset_report``,
    ``sequence_report``, ``taxon_reports``, ``genome_package``, ``protein_package`` (T566), ``contig_fasta``, ``region_fasta``, ``region_genbank``); both are ``None`` in a record written before T564."""

    model_config = ConfigDict(extra="forbid")

    url: str
    retrieved_at: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    sha256: Sha256Hex | None = None
    cached: bool = False
    accession: str | None = None
    kind: str | None = None


class HostPlacement(BaseModel):
    """Where the input sequence lies on the host assembly (``HostModelsRecord.placement``, T564): the route that found it, the full-length
    identity of the placement, the host sequence accession and the span on it (1-based inclusive) and the strand of the input on it.

    ``route`` is ``coordinates`` (the Starbase element coordinates named an NCBI contig: only that region was fetched), ``contig`` (a contig was
    named without coordinates: the contig was fetched whole) or ``assembly`` (the assembly's genomic FASTA and GFF3 from the NCBI Datasets
    package). ``identity`` is the number of input bases identical to the host at an aligned position divided by the input's length
    (``funsuite_bgc_np.gene_prediction.lift``). ``alternate_placements`` counts the other chains (another contig, or the other strand) that also
    reach the accepted identity (copies of the element elsewhere in the genome). ``method`` is ``upstream:minimap2@<version>``, ``parameters`` its
    options and ``aligner`` the release it printed; ``mismatches``, ``inserted_bp`` and ``deleted_bp`` are the chain's substitutions and the input
    bases the host lacks and the host bases the input lacks. All the fields after ``strand`` are ``None`` / empty in a record written before T564."""

    model_config = ConfigDict(extra="forbid")

    route: str
    identity: float | None = Field(default=None, ge=0, le=1)
    accession: str | None = None
    start: int | None = Field(default=None, ge=1)
    end: int | None = Field(default=None, ge=1)
    strand: Literal[1, -1] | None = None
    alternate_placements: int | None = Field(default=None, ge=0)
    method: MethodLabel | None = None
    aligner: str | None = None
    parameters: list[str] = Field(default_factory=list)
    mismatches: int | None = Field(default=None, ge=0)
    inserted_bp: int | None = Field(default=None, ge=0)
    deleted_bp: int | None = Field(default=None, ge=0)


class HostIdentityCheck(BaseModel):
    """Whether an assembly may be the host of the input (``HostLookupAttempt.identity``, T587, board decision 84 of 2026-11-07): Gene Prediction uses a host assembly's gene models only when it is of the **same species AND
    the same strain** as the input; any other assembly counts as no host assembly found, and a strain recorded on one side only (or on neither) cannot show it.

    The species is the NCBI taxon, compared at the species rank of the pinned NCBI Taxonomy (``funsuite setup --tools taxdump``): the input's ``tax_id`` (``input_taxon_source`` ``record``), else its organism name looked
    up exactly as a scientific name when that names one taxon (``name_lookup``, T595's rule); the assembly's ``organism.tax_id`` from the Datasets report. A name is never compared with a name when a taxon id exists.
    The strain is compared through one normalising function (case, blanks and punctuation removed: ``CBS 506.65`` is ``CBS:506.65``); the input's is its ``/strain`` (or the Starbase comment's
    ``Taxonomy-Strain``), the assembly's are every strain, isolate and culture-collection name its Datasets report and BioSample state (``assembly_strains``, verbatim), so a culture-collection synonym matches only
    where a record states it (``matched_strain``). ``verdict`` is :data:`HostIdentityVerdict`, ``reason`` the sentence, ``method`` ``funsuite-heuristic:host-same-strain``."""

    model_config = ConfigDict(extra="forbid")

    verdict: HostIdentityVerdict
    reason: str
    input_organism: str | None = None
    input_taxon_id: int | None = Field(default=None, ge=1)
    input_taxon_source: Literal["record", "name_lookup"] | None = None
    input_species_taxid: int | None = Field(default=None, ge=1)
    input_strain: str | None = None
    assembly_organism: str | None = None
    assembly_taxon_id: int | None = Field(default=None, ge=1)
    assembly_species_taxid: int | None = Field(default=None, ge=1)
    assembly_strains: list[str] = Field(default_factory=list)
    matched_strain: str | None = None
    strain_missing_on: list[Literal["input", "assembly"]] = Field(default_factory=list)
    method: MethodLabel = HOST_IDENTITY_METHOD

    @model_validator(mode="after")
    def _check_identity(self) -> HostIdentityCheck:
        if self.verdict == "same_species_and_strain" and not self.matched_strain:
            raise ValueError("a host of the same species and strain names the strain that matched")
        if self.verdict == "strain_not_recorded" and not self.strain_missing_on:
            raise ValueError("strain_not_recorded says on which side(s) the strain is missing")
        return self


class HostLookupAttempt(BaseModel):
    """One step of the host lookup (``HostModelsRecord.lookup``, T564): where a host was looked for, what was found there (``value``: an
    accession or a name; ``None`` when the source gave nothing) and what came of it (``outcome``, with a ``reason`` in words).
    ``identity`` (T587) is the check of the assembly against the input's species and strain, recorded for every assembly that was examined (``null`` in a record written before it)."""

    model_config = ConfigDict(extra="forbid")

    source: HostLookupSource
    value: str | None = None
    outcome: HostLookupOutcome
    reason: str | None = None
    identity: HostIdentityCheck | None = None


class HostAnnotation(BaseModel):
    """The annotation the host models come from, as NCBI states it (``HostModelsRecord.annotation``, T564): the fields of the Datasets assembly
    report's ``annotation_info``, verbatim (``None``: NCBI gives none), the assembly that carries it and, for a GenBank assembly with a current
    paired RefSeq assembly, the pairing. ``source`` is ``refseq`` for a GCF assembly and ``genbank`` for a GCA one."""

    model_config = ConfigDict(extra="forbid")

    source: HostAnnotationSource
    assembly_accession: str
    assembly_name: str | None = None
    organism: str | None = None
    strain: str | None = None
    name: str | None = None
    provider: str | None = None
    pipeline: str | None = None
    status: str | None = None
    release_date: str | None = None
    paired_accession: str | None = None


class HostValidation(BaseModel):
    """The check of the lifted models' GFF3 by ``gt gff3validator`` (``HostModelsRecord.validation``, T564): ``ok`` is the validator's exit
    status 0, ``message`` what it printed when it did not accept the file, ``method`` ``upstream:genometools@<version>``."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    version: str | None = None
    ok: bool
    message: str | None = None
    method: MethodLabel | None = None


class HostModelsRecord(BaseModel):
    """The host-genome models of a run (``GenePredictionReport.host_models``, T564): where they came from, how the step ended and
    what was fetched. ``reason`` says why when ``status`` is not ``used`` (an unavailable fetch is loud: step status ``degraded``).
    ``annotation_source`` is the annotation the models come from; ``defects_by_reason`` counts the host models that failed the gate.

    Added by T564 (``None`` / empty in a record written before it): ``requested`` and ``identified_by`` (what named the host and where),
    ``lookup`` (every step of the lookup, in order), ``annotation`` (NCBI's own words about the annotation), ``offline`` (the run could not
    use the network), the counts ``models_in_span`` (host CDS transcripts overlapping the placed span), ``models_clipped``,
    ``models_indel_affected`` and ``translations_checked`` / ``translation_mismatches`` (an unclipped, unflagged lifted CDS must translate to its
    NCBI protein), and ``validation`` (``gt gff3validator``). ``defects_by_reason`` is keyed by the gate's rule, ``lift_indel`` (the model passes
    the gate on the host sequence and fails on the input: a lift artefact, kept apart from the host annotation's errors) or
    ``ncbi_translation_mismatch`` / ``lift_translation_mismatch``."""

    model_config = ConfigDict(extra="forbid")

    source: HostModelsSource
    status: HostModelsStatus
    reason: str | None = None
    annotation_source: HostAnnotationSource | None = None
    assembly_accession: str | None = None
    annotation_release: str | None = None
    accessions: list[str] = Field(default_factory=list)
    placement: HostPlacement | None = None
    fetches: list[HostFetch] = Field(default_factory=list)
    models_lifted: int | None = Field(default=None, ge=0)
    models_intact: int | None = Field(default=None, ge=0)
    defects_by_reason: dict[str, int] = Field(default_factory=dict)
    requested: str | None = None
    identified_by: HostLookupSource | None = None
    lookup: list[HostLookupAttempt] = Field(default_factory=list)
    annotation: HostAnnotation | None = None
    offline: bool = False
    models_in_span: int | None = Field(default=None, ge=0)
    models_clipped: int | None = Field(default=None, ge=0)
    models_indel_affected: int | None = Field(default=None, ge=0)
    translations_checked: int | None = Field(default=None, ge=0)
    translation_mismatches: int | None = Field(default=None, ge=0)
    validation: HostValidation | None = None

    @model_validator(mode="after")
    def _check_host_models(self) -> HostModelsRecord:
        if self.models_lifted is not None and self.models_intact is not None and self.models_intact > self.models_lifted:
            raise ValueError(f"models_intact {self.models_intact} exceeds models_lifted {self.models_lifted}")
        if self.status != "used" and self.models_intact:
            raise ValueError(f"a host-model step that is {self.status!r} has no intact model")
        return self

    def no_sequenced_host(self) -> bool:
        """``True`` when the lookup found assemblies by the organism's name alone and none holds the sequence (``placement_failed`` on every
        candidate, none named by the option, the sample sheet, the record's DBLINK or the Starbase comment): the host of a strain-specific element
        is not sequenced, which is an answer of the step, not a failure (T653, the user's decision of 2026-11-01). A host named anywhere that does
        not place is still a failure. An assembly the identity check turned away (``not_same_strain``, T587) was never placed, so it is not a named host that failed to place."""
        tried = [attempt for attempt in self.lookup if attempt.value and attempt.outcome != "not_same_strain"]
        return self.status == "placement_failed" and bool(tried) and all(attempt.source == "organism_name" for attempt in tried)


class CurationRecord(BaseModel):
    """What happened to a locus when the consensus was curated (``GenePredictionReport.curation``, T565, spec §5a): the kind of event,
    where it lies, the annotation source of the host model involved and the reason. ``locus_tag`` is the kept gene it concerns: the host model
    adopted (``host_recovered``, ``host_corrected``), the prediction a host model confirms (``host_confirmed``) or the prediction that stays against a host
    model it outweighed (``host_model_conflict``); ``None`` for a ``host_model_defect`` that no kept gene overlaps. ``start`` / ``end`` / ``strand`` are
    the host model's own span on the input (the kept gene's for a rescue record).

    Added by T565 for the host kinds (all ``None`` / empty in a record of the rescue and in a report written before it): ``host_locus_tag``,
    ``host_protein_id``, ``host_accession``, ``host_start`` and ``host_end`` name the model in the host annotation (what a correction goes back to Starbase
    with); ``host_structure`` and ``prediction_structure`` are the CDS parts on the input (``"a-b,c-d"``, ascending); ``prediction_tool`` and
    ``prediction_candidate_id`` name the prediction involved; ``replaced`` lists the predictions a ``host_corrected`` model replaced (``"<tool> <candidate id>"``);
    ``host_alignments`` and ``prediction_alignments`` are the intact protein alignments whose intron chain is exactly the host model's and the prediction's
    (for a record that replaces or outweighs several predictions, the largest count of the one that decided it); ``rule`` and ``value`` are the gate's rule and measurement
    for a ``host_model_defect``; ``method`` is ``funsuite-heuristic:host-curation``."""

    model_config = ConfigDict(extra="forbid")

    kind: CurationKind
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    locus_tag: str | None = None
    host_source: HostAnnotationSource | None = None
    reason: str | None = None
    intact_alignments: int | None = Field(default=None, ge=0)
    host_locus_tag: str | None = None
    host_protein_id: str | None = None
    host_accession: str | None = None
    host_start: int | None = Field(default=None, ge=1)
    host_end: int | None = Field(default=None, ge=1)
    host_structure: str | None = None
    prediction_structure: str | None = None
    prediction_tool: str | None = None
    prediction_candidate_id: str | None = None
    replaced: list[str] = Field(default_factory=list)
    host_alignments: int | None = Field(default=None, ge=0)
    prediction_alignments: int | None = Field(default=None, ge=0)
    rule: str | None = None
    value: str | None = None
    method: MethodLabel | None = None
    projected_from: ProjectedFrom | None = None

    @model_validator(mode="after")
    def _check_record(self) -> CurationRecord:
        if self.start > self.end:
            raise ValueError(f"curation record start {self.start} > end {self.end}")
        return self


class RelatedSpeciesFallback(BaseModel):
    """One annotated NCBI assembly whose protein set the related-species projection fetched because the partition held no organism of the input's genus
    (``RelatedSpeciesRecord.fallbacks``, T566): the accession.version, the organism and its taxon id, the annotation source (``refseq`` for a GCF assembly) and release, how close the
    organism is to the input's and how many proteins the set holds (``duplicates`` of them were left out: the same accession in an earlier set)."""

    model_config = ConfigDict(extra="forbid")

    accession: str
    organism: str | None = None
    taxon_id: str | None = None
    annotation_source: HostAnnotationSource
    annotation_release: str | None = None
    refseq_category: str | None = None
    rank: RelatedSpeciesRank
    proteins: int = Field(ge=0)
    duplicates: int = Field(default=0, ge=0)


class RelatedSpeciesRecord(BaseModel):
    """What the related-species projection did (``GenePredictionReport.related_species``, T566, spec §5a).

    ``input_taxon_id`` is the taxon of the input (``None``: none, so ``closeness`` is ``unknown`` and every organism is equal), ``taxon_source`` how it was found (T595: ``record_taxid``, the id the
    input records; ``name_lookup``, the exact scientific-name lookup of its organism name in the pinned NCBI Taxonomy; ``none``; a report written before holds ``the input record``),
    ``taxon_name`` the organism name that was looked up (``None`` when it was not), ``taxon_note`` why the order is ``unknown`` when the lookup or the lineage failed, and
    ``input_species`` / ``input_genus`` / ``input_family`` its lineage (from the OrthoDB organism table when it holds the taxon, else the pinned NCBI Taxonomy). ``partition_by_rank`` counts the
    organisms of the OrthoDB partition at each rank and ``partition_genus_present`` says whether it holds an organism of the input's genus (``None``: the genus is not known); only when it
    does not is the NCBI fallback tried (``ncbi_fallback``; ``fallbacks`` and ``fetches`` say what was fetched, ``fallback_reason`` why it did not happen).
    ``candidates`` counts the complete intact projected models (one for each distinct CDS structure), ``candidates_by_rank`` by the rank of the organism that gave them;
    ``evidence_only`` those that overlap a kept model (protein evidence, never a gene), ``gate_rejected`` those in an empty locus that the intact-model gate rejected (listed in
    ``rejected_models.tsv``), ``adopted`` the genes made (``adopted_by_rank``) and ``lost_to_adopted`` the candidates that overlap a better adopted one. ``empty_loci`` is how many
    loci with a candidate no kept model overlapped. ``method`` is ``funsuite-heuristic:related-species-projection``; ``parameters`` holds the numbers read (``TOOL_DEFAULTS``)."""

    model_config = ConfigDict(extra="forbid")

    state: RelatedSpeciesState
    reason: str | None = None
    method: MethodLabel = GENE_PREDICTION_PROJECTION_METHOD
    input_taxon_id: int | None = Field(default=None, ge=1)
    taxon_source: str | None = None
    taxon_name: str | None = None
    taxon_note: str | None = None
    closeness: Literal["ranked", "unknown"] = "unknown"
    input_species: str | None = None
    input_genus: str | None = None
    input_family: str | None = None
    partition_by_rank: dict[str, int] = Field(default_factory=dict)
    partition_genus_present: bool | None = None
    ncbi_fallback: RelatedSpeciesFallbackState = "not_needed"
    fallback_reason: str | None = None
    fallbacks: list[RelatedSpeciesFallback] = Field(default_factory=list)
    fetches: list[HostFetch] = Field(default_factory=list)
    candidates: int = Field(default=0, ge=0)
    candidates_by_rank: dict[str, int] = Field(default_factory=dict)
    evidence_only: int = Field(default=0, ge=0)
    gate_rejected: int = Field(default=0, ge=0)
    empty_loci: int = Field(default=0, ge=0)
    adopted: int = Field(default=0, ge=0)
    adopted_by_rank: dict[str, int] = Field(default_factory=dict)
    lost_to_adopted: int = Field(default=0, ge=0)
    offline: bool = False
    parameters: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_record(self) -> RelatedSpeciesRecord:
        if self.adopted != sum(self.adopted_by_rank.values()):
            raise ValueError(f"adopted = {self.adopted} but adopted_by_rank counts {sum(self.adopted_by_rank.values())}")
        if self.candidates != sum(self.candidates_by_rank.values()):
            raise ValueError(f"candidates = {self.candidates} but candidates_by_rank counts {sum(self.candidates_by_rank.values())}")
        if self.state != "applied" and (self.candidates or self.adopted):
            raise ValueError(f"a projection that is {self.state!r} adopted nothing")
        return self


#: starfish's six gene families as Gene Prediction runs them (T569, T568 S5): ``tyr`` is the tyrosine-recombinase (YR) family of the Starship captains,
#: the others are DUF3723, the ferric reductases (FRE), the Myb DNA-binding domain (MYB), the NLRs (NACHT/HET) and the patatin-like
#: phospholipases (PLP). The word is the ``annotate -i`` tag.
StarfishFamilyKey = Literal["tyr", "duf3723", "fre", "myb", "nlr", "plp"]
STARFISH_FAMILY_KEYS: tuple[str, ...] = ("tyr", "duf3723", "fre", "myb", "nlr", "plp")
#: How a family locus found by starfish relates to the models Gene Prediction kept (``StarfishFamilyLocus.link``): ``kept_model`` (a kept model overlaps it on
#: its strand: the model is the locus' gene) or ``no_kept_model`` (none does: an empty locus, only a starfish model of a family; never a gene).
StarfishLocusLink = Literal["kept_model", "no_kept_model"]
#: The ``method`` of a family locus' link to a kept model: a FunSuite rule (the locus is starfish's, the overlap with Gene Prediction's models is not).
STARFISH_LOCUS_LINK_METHOD = heuristic_method("starfish-locus-overlap")


class StarfishFamilyLocus(BaseModel):
    """One locus ``starfish annotate`` found for a family on the guarded sequence (``GenePredictionReport.starfish.loci``, T569, spec §5a, data
    dictionary §14.AA): a MetaEuk model of the family's reference proteins that the family's profile HMM confirmed.

    **It is evidence for a locus, never a gene:** starfish's MetaEuk models are not written (3.2% of them pass the intact-model gate, T568) and ``starfish
    consolidate`` is never run. ``profile`` is the family profile with the lowest full-sequence E-value in ``annotate``'s own ``hmmsearch --tblout`` and
    ``evalue`` / ``bitscore`` its values (``None``: no row of that table names the model); ``metaeuk_bitscore`` is MetaEuk's score of the model (the GFF
    column 6). ``models`` are the locus tags of the kept Gene Prediction models that overlap the locus on its strand (``link`` ``kept_model``), else ``[]``
    (``no_kept_model``); the link is a FunSuite rule (``link_method``), the locus is upstream's (``method``). Coordinates are 1-based inclusive.
    """

    model_config = ConfigDict(extra="forbid")

    family: StarfishFamilyKey
    starfish_gene: str
    contig: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    metaeuk_bitscore: float | None = None
    profile: str | None = None
    evalue: float | None = Field(default=None, ge=0)
    bitscore: float | None = None
    models: list[str] = Field(default_factory=list)
    link: StarfishLocusLink = "no_kept_model"
    link_method: MethodLabel = STARFISH_LOCUS_LINK_METHOD
    method: MethodLabel

    @model_validator(mode="after")
    def _check_locus(self) -> StarfishFamilyLocus:
        if self.start > self.end:
            raise ValueError(f"{self.starfish_gene}: start {self.start} > end {self.end}")
        if (self.link == "kept_model") != bool(self.models):
            raise ValueError(f"{self.starfish_gene}: link {self.link!r} and models {self.models!r} disagree")
        return self


class StarfishStepRecord(BaseModel):
    """What starfish did in Gene Prediction (``GenePredictionReport.starfish``, T569, spec §5a, data dictionary §14.AA): the single-genome run directory
    (``<run_dir>/funsuite_starfish_run.json`` and the files BGC Mining's own ``StarfishParser`` reads), the family loci, the captain calls and the
    toolkit that made them.

    BGC Mining reads this record to skip starfish: BGC Mining ran on the same input when ``input_file_sha256`` / ``input_sequence_sha256`` equal the sample's
    and ``manifest_sha256`` is the manifest it reads. ``families`` counts the loci of all six families (a family with none has ``0``); ``loci`` lists them.
    ``captains`` is how many candidate captains the calls produced (also ``GenePredictionReport.starfish_captains``). ``tool_version`` is what the chain's
    programs reported. ``scope`` is ``single-genome``: no Starship element is delimited (``boundaries`` stays ``None``). ``models_written`` is ``0``: no
    starfish model is ever written as a gene. ``captain_linking`` is the FunSuite rule that names the kept Gene Prediction model a YR locus' captain is.
    """

    model_config = ConfigDict(extra="forbid")

    scope: Literal["single-genome"] = "single-genome"
    genome_id: str
    run_dir: str
    manifest_sha256: Sha256Hex
    input_file_sha256: Sha256Hex
    input_sequence_sha256: Sha256Hex
    families: dict[str, int]
    loci: list[StarfishFamilyLocus] = Field(default_factory=list)
    captains: int = Field(ge=0)
    sketch_merge_bp: int = Field(ge=0)
    family_hmmsearch_options: list[str] = Field(default_factory=list)
    tool_version: dict[str, str | None] = Field(default_factory=dict)
    models_written: Literal[0] = 0
    captain_linking: MethodLabel = STARFISH_LOCUS_LINK_METHOD
    method: MethodLabel
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_record(self) -> StarfishStepRecord:
        if set(self.families) != set(STARFISH_FAMILY_KEYS):
            raise ValueError(f"families counts exactly the six families {', '.join(STARFISH_FAMILY_KEYS)}")
        for key in STARFISH_FAMILY_KEYS:
            if self.families[key] != sum(1 for locus in self.loci if locus.family == key):
                raise ValueError(f"families[{key!r}] = {self.families[key]} does not count the {key} loci listed")
        return self


#: The ``method`` of the merge of one family's hits on one strand into a domain locus, of a locus' link to the kept models and of its two classes (T567): FunSuite rules
#: over HMMER's hits (the hits themselves are ``upstream:pyhmmer@<version>``).
PFAM_DOMAIN_LOCUS_MERGE_METHOD = heuristic_method("domain-locus-merge")
PFAM_DOMAIN_LOCUS_LINK_METHOD = heuristic_method("domain-locus-link")
PFAM_LIST_CLASS_METHOD = heuristic_method("pfam-list-class")
#: How a domain locus relates to the kept models (``PfamDomainLocus.status``): ``covered`` (a kept model overlaps it on its strand), ``uncurated`` (no kept model does, and the family
#: is one of starfish's: registered as a domain feature, never a gene) or ``domain_only`` (no kept model does and it is another family: reported only).
PfamLocusStatus = Literal["covered", "uncurated", "domain_only"]


class PfamDomainLocus(BaseModel):
    """One domain locus of the Pfam scan (``GenePredictionReport.pfam.loci_list``, T567, spec §5a, data dictionary §14.AC): the hits of one Pfam family on one strand that overlap
    or lie within ``merge_gap_bp`` of each other, on the guarded sequence (1-based inclusive).

    **It is evidence for a locus, never a gene.** ``accession`` is the family's versioned Pfam accession (``PF05699.20``), ``hits`` how many included domains it merges, ``frames`` the
    frames they were found in (1, 2, 3 forward; -1, -2, -3 reverse), ``best_bitscore`` and ``best_i_evalue`` HMMER's own numbers (the best domain's score and the smallest independent
    E-value). ``mobile_element_like`` is the class of the committed Pfam list of mobile-element families (``class_method``), ``starfish_family`` the starfish gene family the Pfam
    entry belongs to (``tyr``: DUF3435; ``duf3723``: DUF3723 and DUF3723_N; ``fre``: Ferric_reduct; ``myb``; ``nlr``: NACHT and HET; ``plp``: Patatin), else ``None``. ``models`` are the
    locus tags of the kept models that overlap it on its strand (``link_method``), the largest overlap first. ``status``: ``covered`` when there is one, else ``uncurated`` for a locus
    of a starfish family (the user's decision of 2026-10-29: registered at its location, tagged uncurated) and ``domain_only`` otherwise.
    """

    model_config = ConfigDict(extra="forbid")

    locus_id: str
    accession: str
    name: str
    description: str | None = None
    strand: Literal[1, -1]
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    hits: int = Field(ge=1)
    frames: list[int] = Field(default_factory=list)
    best_bitscore: float
    best_i_evalue: float = Field(ge=0)
    mobile_element_like: bool = False
    starfish_family: StarfishFamilyKey | None = None
    models: list[str] = Field(default_factory=list)
    status: PfamLocusStatus
    method: MethodLabel
    merge_method: MethodLabel = PFAM_DOMAIN_LOCUS_MERGE_METHOD
    link_method: MethodLabel = PFAM_DOMAIN_LOCUS_LINK_METHOD
    class_method: MethodLabel = PFAM_LIST_CLASS_METHOD

    @model_validator(mode="after")
    def _check_locus(self) -> PfamDomainLocus:
        if self.start > self.end:
            raise ValueError(f"{self.locus_id}: start {self.start} > end {self.end}")
        if (self.status == "covered") != bool(self.models):
            raise ValueError(f"{self.locus_id}: status {self.status!r} and models {self.models!r} disagree")
        if self.status == "uncurated" and self.starfish_family is None:
            raise ValueError(f"{self.locus_id}: only a locus of a starfish family is uncurated")
        if self.status == "domain_only" and self.starfish_family is not None:
            raise ValueError(f"{self.locus_id}: an empty locus of a starfish family is uncurated, not domain_only")
        return self


class PfamScanRecord(BaseModel):
    """What the Pfam domain scan did (``GenePredictionReport.pfam_scan``, T567, spec §5a, data dictionary §14.AC): the release and the file it searched, the numbers and the loci.

    ``release`` is the Pfam release (``38.2``), ``database_file`` / ``database_size`` / ``database_sha256`` the pinned ``Pfam-A.hmm`` (``funsuite setup --tools pfam``), ``method``
    ``upstream:pyhmmer@<version>`` (HMMER 3.4). ``segments`` and ``residues`` are the six-frame stop-to-stop segments of at least ``min_segment_aa`` residues that were searched, ``hits``
    the included domains (at each family's gathering thresholds), ``loci`` the loci they merge into and ``covered`` / ``uncurated`` / ``domain_only`` how many of them have each
    status; ``mobile_element_like`` counts the loci of the committed mobile-element list and ``uncurated_by_family`` the uncurated loci of each starfish family. ``mobile_list`` and
    ``starfish_list`` name the two committed Pfam lists with their sha256 and size. **No gene was made from a domain** (``genes_from_domains`` is always ``0``).
    """

    model_config = ConfigDict(extra="forbid")

    state: Literal["applied"]
    release: str
    database_file: str
    database_size: int = Field(ge=1)
    database_sha256: Sha256Hex
    method: MethodLabel
    parameters: dict[str, Any] = Field(default_factory=dict)
    segments: int = Field(ge=0)
    residues: int = Field(ge=0)
    hits: int = Field(ge=0)
    loci: int = Field(ge=0)
    covered: int = Field(ge=0)
    uncurated: int = Field(ge=0)
    domain_only: int = Field(ge=0)
    mobile_element_like: int = Field(ge=0)
    uncurated_by_family: dict[str, int] = Field(default_factory=dict)
    mobile_list: dict[str, Any] = Field(default_factory=dict)
    starfish_list: dict[str, Any] = Field(default_factory=dict)
    genes_from_domains: Literal[0] = 0
    cpus: int = Field(ge=1)
    wall_time_s: float = Field(ge=0)
    loci_list: list[PfamDomainLocus] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_record(self) -> PfamScanRecord:
        if self.loci != len(self.loci_list):
            raise ValueError(f"loci = {self.loci} but {len(self.loci_list)} are listed")
        for status in ("covered", "uncurated", "domain_only"):
            if getattr(self, status) != sum(1 for locus in self.loci_list if locus.status == status):
                raise ValueError(f"{status} = {getattr(self, status)} does not count the {status} loci listed")
        return self


#: Where a candidate of the family-domain choice comes from (T570): ``predictor`` (any of the five, including a model the consensus dropped), ``host`` (an intact host-genome model),
#: ``related_species`` (an intact projection of a related species' protein, T566) or ``repaired_projection`` (a miniprot alignment of a family reference or of an evidence protein,
#: extended in frame to a start and a stop codon: ``funsuite-heuristic:orf-extension``).
FamilyCandidateSource = Literal["predictor", "host", "related_species", "repaired_projection"]
#: What the choice at one site did: ``kept`` (the combination's model is the chosen one), ``replaced`` (another candidate replaced it), ``adopted`` (a gene where the locus had none) or
#: ``left_empty`` (no candidate reaches ``min_adopt_coverage``: the locus stays empty and its domains are registered ``uncurated``).
FamilyChoiceOutcome = Literal["kept", "replaced", "adopted", "left_empty"]
#: How an uncurated domain feature was found (T570): a Pfam 38.2 hit of a starfish family (``pfam_domain``) or a starfish YR call with no DUF3435 hit over it (``starfish_yr_call``).
UncuratedDomainKind = Literal["pfam_domain", "starfish_yr_call"]
#: The state of a registered feature's captain family (T570): ``starfish_family`` (starfish's YR protein at the locus has a family at E <= 0.001), ``no_family_hit`` (there is no starfish YR
#: call, or no profile hit at E <= 0.001: ``captain_family`` is null, as BGC Mining labels a captain with no family), ``starfish_not_run`` (the run did not ask for starfish) or ``not_applicable`` (a family
#: other than the YR / captain one).
CaptainFamilyState = Literal["starfish_family", "no_family_hit", "starfish_not_run", "not_applicable"]


class FamilyLocusRecord(BaseModel):
    """One family locus (``GenePredictionReport.family_domain.loci``, T570): the union of starfish's family loci (T569) and the hits of starfish's Pfam families (T567) on one strand, merged
    when they overlap or lie within ``merge_gap_bp`` of each other (``funsuite-heuristic:family-locus-merge``). ``families`` are the starfish families it carries, ``starfish_genes`` the
    starfish loci in it, ``pfam_accessions`` the versioned Pfam accessions of the hits in it. ``state`` is ``covered`` when a kept gene overlaps it on its strand, else ``empty``;
    ``models`` are the locus tags of the kept genes that overlap it. 1-based inclusive."""

    model_config = ConfigDict(extra="forbid")

    locus_id: str
    strand: Literal[1, -1]
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    families: list[StarfishFamilyKey] = Field(min_length=1)
    starfish_genes: list[str] = Field(default_factory=list)
    pfam_accessions: list[str] = Field(default_factory=list)
    pfam_hits: int = Field(default=0, ge=0)
    state: Literal["covered", "empty"]
    models: list[str] = Field(default_factory=list)
    method: MethodLabel = FAMILY_LOCUS_MERGE_METHOD

    @model_validator(mode="after")
    def _check_locus(self) -> FamilyLocusRecord:
        if self.start > self.end:
            raise ValueError(f"{self.locus_id}: start {self.start} > end {self.end}")
        if (self.state == "covered") != bool(self.models):
            raise ValueError(f"{self.locus_id}: state {self.state!r} and models {self.models!r} disagree")
        return self


class FamilyCandidateScore(BaseModel):
    """One candidate of a family-domain choice (``FamilyChoice.candidates``): where it comes from, its span, the share of the family HMM its protein covers (``None``: no HMM matched at
    the fixed E-value), the HMM that covered most (``profile``) and how many predictors proposed this very CDS structure (``predictors_sharing``)."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    candidate_id: str
    source: FamilyCandidateSource
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    coverage: float | None = Field(default=None, ge=0, le=1)
    profile: str | None = None
    predictors_sharing: int = Field(default=0, ge=0)
    chosen: bool = False


class FamilyChoice(BaseModel):
    """What the family-domain choice decided at one site (``GenePredictionReport.family_domain.choices``, T570, spec §5a, ``funsuite-heuristic:family-domain-choice``).

    A site is a kept gene that overlaps a family locus, or a group of candidates in an empty one. ``candidates`` are the gate-passing models that compete there (at most ``max_listed_candidates``: the chosen and the kept model, then the best by the rule; ``candidates_total`` is how many competed), ``best_coverage``
    the best share of the family HMM any of them covers and ``chosen`` the one the rule picks: the candidates within ``coverage_tolerance`` of the best, a host model first (it wins
    unless its coverage is more than the tolerance below the best: ``host_conflict`` true, ``host_model_conflict`` in ``curation``), then the structure most predictors share, then
    predictors before projections. ``locus_tag`` is the kept gene (``None``: ``left_empty``)."""

    model_config = ConfigDict(extra="forbid")

    site: str
    locus_id: str
    families: list[StarfishFamilyKey] = Field(min_length=1)
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    outcome: FamilyChoiceOutcome
    kept_tool: str | None = None
    kept_candidate_id: str | None = None
    chosen_tool: str | None = None
    chosen_candidate_id: str | None = None
    chosen_source: FamilyCandidateSource | None = None
    locus_tag: str | None = None
    best_coverage: float | None = Field(default=None, ge=0, le=1)
    chosen_coverage: float | None = Field(default=None, ge=0, le=1)
    host_conflict: bool = False
    reason: str
    candidates_total: int = Field(default=0, ge=0)
    candidates: list[FamilyCandidateScore] = Field(default_factory=list)
    method: MethodLabel = FAMILY_DOMAIN_CHOICE_METHOD

    @model_validator(mode="after")
    def _check_choice(self) -> FamilyChoice:
        if self.candidates_total < len(self.candidates):
            raise ValueError(f"{self.site}: candidates_total {self.candidates_total} is less than the {len(self.candidates)} candidates listed")
        return self


class UncuratedDomain(BaseModel):
    """A domain of a starfish family registered at its location in a locus with no kept gene (``GenePredictionReport.family_domain.uncurated``, T570, board decision 67; the feature in
    ``<sample>.gbk`` and ``<sample>.gff3``). **It is never a gene: no CDS, no translation, no locus tag.**

    ``kind`` ``pfam_domain``: one Pfam 38.2 hit (``accession``, ``name``, envelope ``start``-``end``, ``frame``, ``bitscore``, ``i_evalue``) of a starfish family, in a family locus no kept gene
    overlaps on its strand; ``starfish_yr_call``: a starfish YR call (starfish's own profiles) with no DUF3435 hit over it, written over its span with the family profile as its domain.
    ``captain_family`` / ``family_evalue`` / ``family_bitscore`` are BGC Mining's own family search on starfish's YR protein at the locus (T569), null with ``captain_family_state``
    ``no_family_hit`` (as BGC Mining labels a captain with no family). ``genbank_key`` / ``gff3_type`` are the feature key and the Sequence Ontology term it is written with."""

    model_config = ConfigDict(extra="forbid")

    feature_id: str
    kind: UncuratedDomainKind
    family: StarfishFamilyKey
    accession: str | None = None
    name: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    frame: int | None = None
    bitscore: float | None = None
    i_evalue: float | None = Field(default=None, ge=0)
    pfam_locus_id: str | None = None
    starfish_gene: str | None = None
    captain_family: str | None = None
    family_evalue: float | None = None
    family_bitscore: float | None = None
    captain_family_state: CaptainFamilyState
    status: Literal["uncurated"] = "uncurated"
    genbank_key: Literal["misc_feature"] = "misc_feature"
    gff3_type: Literal["protein_hmm_match"] = "protein_hmm_match"
    method: MethodLabel
    registration_method: MethodLabel = UNCURATED_DOMAIN_METHOD

    @model_validator(mode="after")
    def _check_feature(self) -> UncuratedDomain:
        if self.start > self.end:
            raise ValueError(f"{self.feature_id}: start {self.start} > end {self.end}")
        if (self.captain_family is not None) != (self.captain_family_state == "starfish_family"):
            raise ValueError(f"{self.feature_id}: captain_family {self.captain_family!r} and captain_family_state {self.captain_family_state!r} disagree")
        if self.family != "tyr" and self.captain_family_state != "not_applicable":
            raise ValueError(f"{self.feature_id}: only the YR family has a captain family")
        return self


class FamilyDomainRecord(BaseModel):
    """What Gene Prediction did with starfish's families beyond the gene models (``GenePredictionReport.family_domain``, T570, spec §5a, data dictionary §14.AD).

    ``loci`` are the family loci (``method`` ``funsuite-heuristic:family-locus-merge``), ``choices`` the family-domain choices at them, ``uncurated`` the domains registered where no kept gene
    lies. ``repair`` counts the repaired projections (``funsuite-heuristic:orf-extension``): the references aligned, the alignments extended, the models the gate kept. ``hmm`` names the profile
    sets the coverage was measured with (``starfish`` db directory files, ``pfam`` release) and the fixed search settings. **No gene is ever made from a domain** (``genes_from_domains`` 0): a gene
    adopted at an empty locus is a gate-passing model of a predictor, a host, a related species or a repaired alignment."""

    model_config = ConfigDict(extra="forbid")

    state: Literal["applied", "failed"]
    reason: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    hmm: dict[str, Any] = Field(default_factory=dict)
    loci: list[FamilyLocusRecord] = Field(default_factory=list)
    choices: list[FamilyChoice] = Field(default_factory=list)
    uncurated: list[UncuratedDomain] = Field(default_factory=list)
    repair: dict[str, Any] = Field(default_factory=dict)
    replaced: int = Field(default=0, ge=0)
    adopted: int = Field(default=0, ge=0)
    host_conflicts: int = Field(default=0, ge=0)
    genes_from_domains: Literal[0] = 0
    method: MethodLabel = FAMILY_DOMAIN_CHOICE_METHOD

    @model_validator(mode="after")
    def _check_record(self) -> FamilyDomainRecord:
        for name in ("replaced", "adopted"):
            if getattr(self, name) != sum(1 for choice in self.choices if choice.outcome == name):
                raise ValueError(f"{name} = {getattr(self, name)} does not count the {name} choices listed")
        if self.host_conflicts != sum(1 for choice in self.choices if choice.host_conflict):
            raise ValueError("host_conflicts does not count the choices that flag one")
        ids = [feature.feature_id for feature in self.uncurated]
        if len(ids) != len(set(ids)):
            raise ValueError("one feature id per uncurated domain")
        return self


#: How a Starship component's gene stands (T628, board decision 72, D3; ``StarshipComponent.state``): ``remnant`` (family domain hits and no kept gene on the strand), ``disrupted`` (a
#: *called* lesion, a frameshift or an in-frame stop, in the gene's CDS, in one of its introns or at its terminal stop codon), ``truncated`` (the protein covers too little of the family
#: profile) or ``intact``. One ordered rule, ``funsuite-heuristic:starship-component-state``.
StarshipComponentState = Literal["intact", "disrupted", "truncated", "remnant"]
STARSHIP_COMPONENT_STATES: tuple[str, ...] = ("intact", "disrupted", "truncated", "remnant")
STARSHIP_COMPONENT_STATE_METHOD = heuristic_method("starship-component-state")
STARSHIP_COMPONENT_RULE_VERSION = "1"
#: Where a called lesion lies on a gene (``StarshipComponentLesion.where``): in a coding segment, inside an intron of the model, or at the terminal stop codon.
LesionWhere = Literal["cds", "intron", "terminal_stop"]
#: Whether starfish's YR search called a captain at a ``tyr`` component (``StarshipComponent.captain_call``): ``called`` (the locus is a starfish candidate captain), ``not_called`` (starfish ran and
#: called none there: the Pfam DUF3435 hit alone, a captain-family domain, never a captain call), ``starfish_not_run`` (the report holds no starfish run) or ``not_applicable`` (a family other than YR).
StarshipCaptainCall = Literal["called", "not_called", "starfish_not_run", "not_applicable"]


class StarshipComponentProfile(BaseModel):
    """One profile that hit a Starship component's family locus (``StarshipComponent.profiles``): starfish's own profile (``source`` ``starfish``: the best profile of ``starfish annotate``'s
    ``hmmsearch --tblout``, its full-sequence E-value and score) or a Pfam 38.2 entry of the family (``source`` ``pfam``: the best domain's score and independent E-value, ``hits`` domains merged)."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["starfish", "pfam"]
    name: str
    accession: str | None = None
    bitscore: float | None = None
    evalue: float | None = Field(default=None, ge=0)
    hits: int = Field(default=1, ge=1)
    method: MethodLabel


class StarshipComponentLesion(BaseModel):
    """A called lesion on a component's gene (``StarshipComponent.lesions``, T628): the call id of Gene Prediction's miniprot lesion calls (``LC027``; ``None`` when the report cannot name it), the signal,
    the site (1-based inclusive) and where it lies. ``intron_start`` / ``intron_end`` are the model's intron it lies in (``where`` ``intron``). ``alignments`` is how many protein alignments flagged this site."""

    model_config = ConfigDict(extra="forbid")

    call: str | None = None
    signal: Literal["frameshift", "internal_stop"]
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    where: LesionWhere
    intron_start: int | None = Field(default=None, ge=1)
    intron_end: int | None = Field(default=None, ge=1)
    alignments: int = Field(default=1, ge=1)


class StarshipComponent(BaseModel):
    """One component of a Starship sequence (``GenePredictionReport.starship_components``, ``evidence/starship_components.tsv``, T628, board decision 72, data dictionary §14.AJ): a locus of one of
    starfish's six gene families (the YR / captain family and DUF3723, FRE, MYB, NLR and PLP), joined from what Gene Prediction already computes, never re-derived.

    The locus is T570's family locus (starfish's loci and the Pfam hits of the family, merged per strand): ``locus_id`` ``FLnnn`` (the numbering of ``family_domain.loci``), ``start``-``end``
    (1-based inclusive) and ``strand``; ``profiles`` are the profiles that hit it. ``locus_tag`` is the kept gene that overlaps the locus on its strand (``None``: no gene model, a ``remnant``;
    ``other_models`` are further kept genes that overlap it), ``domain_coverage`` the share of the family HMM its protein covers (``coverage_profile`` the best HMM; hmmsearch ``--max`` at a fixed Z, T570's
    measure) and ``coverage_floor`` the floor the ``truncated`` test used (``TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]``, one number for Gene Prediction and BGC Annotate).
    For ``tyr`` the captain call is phase 2's (``captain_call``; ``captain_family`` is BGC Mining's family search on the protein, ``None`` with ``captain_call`` ``called`` = no family at E <= 0.001).

    ``state`` is the ordered rule ``funsuite-heuristic:starship-component-state`` (rule version 1): ``remnant``, then ``disrupted``, then ``truncated``, else ``intact``; ``state_reasons`` say why in
    words and ids and ``lesions`` list the called lesions that decided ``disrupted``. ``lesions_assessed`` is false when no protein-evidence lesion calls exist (the run's miniprot did not answer): a
    gene is then never ``disrupted``, and the reasons say so. The name of a component's gene never carries its state (D5): the state is in this record, a note and the components table."""

    model_config = ConfigDict(extra="forbid")

    component_id: str
    family: StarfishFamilyKey
    contig: str
    locus_id: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    locus_tag: str | None = None
    gene_start: int | None = Field(default=None, ge=1)
    gene_end: int | None = Field(default=None, ge=1)
    other_models: list[str] = Field(default_factory=list)
    profiles: list[StarshipComponentProfile] = Field(default_factory=list)
    domain_coverage: float | None = Field(default=None, ge=0, le=1)
    coverage_profile: str | None = None
    coverage_floor: float = Field(ge=0, le=1)
    captain_call: StarshipCaptainCall = "not_applicable"
    captain_family: str | None = None
    captain_bitscore: float | None = None
    captain_evalue: float | None = Field(default=None, ge=0)
    state: StarshipComponentState
    state_reasons: list[str] = Field(default_factory=list)
    lesions: list[StarshipComponentLesion] = Field(default_factory=list)
    lesions_assessed: bool = False
    state_rule_version: str = STARSHIP_COMPONENT_RULE_VERSION
    method: MethodLabel = STARSHIP_COMPONENT_STATE_METHOD

    @model_validator(mode="after")
    def _check_component(self) -> StarshipComponent:
        if self.start > self.end:
            raise ValueError(f"{self.component_id}: start {self.start} > end {self.end}")
        if (self.state == "remnant") != (self.locus_tag is None):
            raise ValueError(f"{self.component_id}: a remnant has no gene and every other state has one")
        if self.state == "disrupted" and not self.lesions:
            raise ValueError(f"{self.component_id}: a disrupted component lists the called lesion(s) that decided it")
        if self.family != "tyr" and self.captain_call != "not_applicable":
            raise ValueError(f"{self.component_id}: only the YR family has a captain call")
        if self.family == "tyr" and self.captain_call == "not_applicable":
            raise ValueError(f"{self.component_id}: a YR component says whether starfish called a captain")
        if self.captain_family is not None and self.captain_call != "called":
            raise ValueError(f"{self.component_id}: a captain family needs a called captain")
        return self


class GenePredictionReport(BaseModel):
    """The report of Gene Prediction, ``gene_prediction/gene_prediction.json`` (spec §7).

    ``input`` is the sequence the guard accepted and ``max_sequence_bp_used`` the size limit it was held to (the input is within it);
    ``strategy`` names the strategy, ``strategy_members`` the tools it is made of (installed, run, opted out) and ``predictors`` how
    each tool that was asked fared, with the facts of its run; ``policy_version`` is ``TOOL_DEFAULTS["gene_prediction"]
    ["policy_version"]`` when the step ran. ``genes`` are the intact models it kept; ``rejected``, ``deferred_lesion_loci`` and
    ``unsupported_candidates`` what it did not keep and why; ``evidence``, ``host_models`` and ``curation`` the provenance of the
    protein evidence and of the host-model curation (``None`` / ``[]``: not recorded, or the run did not use them).

    Zero kept genes is a result, not a failure: the report is then flagged ``no_gene_predicted`` (and only then, and not when the
    step ``failed``). ``step_status`` is the step's status level (``step_status.gene_prediction_status``); ``None`` = not recorded.
    """

    model_config = ConfigDict(extra="forbid")

    sample_id: str
    created_at: str
    input: GenePredictionInput
    max_sequence_bp_used: int = Field(ge=1)
    strategy: str
    strategy_members: list[GenePredictionMember] = Field(default_factory=list)
    policy_version: str
    predictors: list[GenePredictorRun] = Field(default_factory=list)
    genes: list[PredictedGene] = Field(default_factory=list)
    rejected: list[RejectedModel] = Field(default_factory=list)
    deferred_lesion_loci: list[LesionLocus] = Field(default_factory=list)
    unsupported_candidates: list[UnsupportedCandidate] = Field(default_factory=list)
    evidence: list[EvidenceSetRecord] = Field(default_factory=list)
    host_models: HostModelsRecord | None = None
    curation: list[CurationRecord] = Field(default_factory=list)
    # the related-species projection (T566): ``None`` = not recorded (a report written before it, or a strategy without it)
    related_species: RelatedSpeciesRecord | None = None
    # starfish's gene families (T569, §14.AA): ``None`` = the run did not ask for starfish (or the report was written before it). ``starfish_captains``
    # are the candidate captains on Gene Prediction's genes, in the shape BGC Mining's starfish run writes (``StarfishCaptain``), and ``[]`` otherwise.
    starfish: StarfishStepRecord | None = None
    starfish_captains: list[StarfishCaptain] = Field(default_factory=list)
    # the Pfam domain scan of the DNA (T567, §14.AC): ``None`` = not recorded (a report written before it, a strategy without it, or a scan that failed: the run record says so)
    pfam_scan: PfamScanRecord | None = None
    # the family-domain choice and the uncurated starfish-family domains (T570, §14.AD): ``None`` = not recorded (a report written before it, or a run with neither starfish nor the Pfam scan)
    family_domain: FamilyDomainRecord | None = None
    # The Starship components, one record per family locus of starfish's six families (T628, §14.AJ): ``None`` = not recorded (a report written before T628, or a run whose starfish and Pfam
    # scan did not answer: a state, not a list), ``[]`` = the step looked and no family locus exists.
    starship_components: list[StarshipComponent] | None = None
    flags: list[GenePredictionReportFlag] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    # Gene Prediction's status level; ``None`` = not recorded (never inferred).
    step_status: StepStatus | None = None

    @model_validator(mode="after")
    def _check_report(self) -> GenePredictionReport:
        if not self.strategy.strip():
            raise ValueError("a Gene Prediction report names its strategy")
        if not _SEMVER_PATTERN.match(self.policy_version):
            raise ValueError("policy_version is <major>.<minor>.<patch>")
        if self.input.length_bp > self.max_sequence_bp_used:
            raise ValueError(
                f"the input is {self.input.length_bp:,} bp, over the limit {self.max_sequence_bp_used:,} bp the report says was applied"
            )
        members = [member.tool for member in self.strategy_members]
        if len(members) != len(set(members)):
            raise ValueError("one strategy member per tool")
        runs = [run.tool for run in self.predictors]
        if len(runs) != len(set(runs)):
            raise ValueError("one run record per tool")
        by_member = {member.tool: member for member in self.strategy_members}
        for run in self.predictors:
            member = by_member.get(run.tool)
            if member is None:
                raise ValueError(f"{run.tool} has a run record but is not a member of the strategy")
            if member.opted_out:
                raise ValueError(f"{run.tool}: a member the user opted out of has no run record")
            if member.role != run.role:
                raise ValueError(f"{run.tool}: the member's role {member.role!r} and the run's {run.role!r} differ")
            if (run.state != "not_requested") != member.run:
                raise ValueError(f"{run.tool}: the member says run={member.run} but the run record's state is {run.state!r}")
        for member in self.strategy_members:
            if member.run and member.tool not in runs:
                raise ValueError(f"{member.tool}: a member that ran has a run record")
        if self.starfish is None and self.starfish_captains:
            raise ValueError("starfish_captains need the starfish record that made them")
        if self.starfish is not None:
            run = next((run for run in self.predictors if run.tool == "starfish"), None)
            if run is None or run.state != "answered":
                raise ValueError("a starfish record needs a starfish run record that answered")
            if self.starfish.captains != len(self.starfish_captains):
                raise ValueError(
                    f"starfish.captains = {self.starfish.captains} but {len(self.starfish_captains)} candidate captain(s) are listed"
                )
        tags = [gene.locus_tag for gene in self.genes]
        if len(tags) != len(set(tags)):
            raise ValueError("one gene per locus tag")
        for gene in self.genes:
            if gene.end > self.input.length_bp:
                raise ValueError(f"{gene.locus_tag}: ends at {gene.end}, past the input's {self.input.length_bp:,} bp")
        failed = self.step_status is not None and self.step_status.level == "failed"
        has_flag = GENE_PREDICTION_NO_GENE_FLAG in self.flags
        if len(set(self.flags)) != len(self.flags):
            raise ValueError("a report flag is listed once")
        if self.genes and has_flag:
            raise ValueError(f"{GENE_PREDICTION_NO_GENE_FLAG} is for a report with no kept gene")
        if has_flag and failed:
            raise ValueError(f"{GENE_PREDICTION_NO_GENE_FLAG} is a result: a failed step has none")
        if not self.genes and not has_flag and self.step_status is not None and not failed:
            raise ValueError(f"a report with no kept gene that did not fail is flagged {GENE_PREDICTION_NO_GENE_FLAG}")
        return self


class GenePredictorSummary(BaseModel):
    """One tool of the strategy as the dataset the web loads summarises it (``GenePredictionSummary.predictors``): the run record cut
    down to what a view says (the tool, its role, how it fared and the version it ran).

    Added by T553 (``None`` in a summary written before it): ``genes_called`` (the gene models the tool proposed, before the gate), ``method``
    (``upstream:<tool>@<version>`` or ``funsuite-heuristic:<name>``, the run record's) and ``note`` (the run record's own sentence).

    Added by T766 (``None`` in a summary written before it, and where a tool has nothing to count): ``genes_kept`` and ``genes_supported``, the
    two counts of the kept genes of :class:`GenePredictorRun`, counted by the one rule of ``gene_prediction/genes_per_tool.py`` (the run
    record's own values; for a report written before T766 the summary derives them from the report's kept genes by the same rule).

    Added by T790 (``None`` in a summary written before it): ``evidence_models``, for a tool of role ``protein_evidence`` the number of models its run
    record holds (MetaEuk's ``predictions``, miniprot's ``candidates``: ``gene_prediction/genes_per_tool.py`` ``EVIDENCE_MODEL_KEYS``, the one table).
    Those models are never genes; ``None`` for every other tool and where the run record holds no such count, never ``0``.

    Added by T815 (``None`` in a summary written before it): ``evidence_loci``, for a tool of role ``family_finder`` or ``domain_scan`` the loci its run found
    (starfish's family loci, ``GenePredictionReport.starfish.loci``; the Pfam scan's domain loci, ``GenePredictionReport.pfam_scan.loci``: ``gene_prediction/genes_per_tool.py``
    ``evidence_loci``). A locus is evidence and never a gene; ``None`` for every other tool and where the report holds no record of the run, never ``0``."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    label: str
    role: GenePredictionRole
    state: GenePredictorState
    version: str | None = None
    genes_called: int | None = Field(default=None, ge=0)
    genes_kept: int | None = Field(default=None, ge=0)
    genes_supported: int | None = Field(default=None, ge=0)
    evidence_models: int | None = Field(default=None, ge=0)
    evidence_loci: int | None = Field(default=None, ge=0)
    method: MethodLabel | None = None
    note: str | None = None


#: Whether the flag ``weak_gene_model`` of a summary is the producer's (the report's metadata carries ``weak_gene_model``: Gene Prediction stamped it) or derived from the recorded counts when the summary was made
#: (a report written before policy 1.21.0: ``weak_gene_model.flags_of_gene``).
WeakFlagSource = Literal["recorded", "derived"]


class GeneModelSupport(BaseModel):
    """What backs one kept gene model, as the dataset summarises it (``GenePredictionSummary.gene_support``, T790): the facts of the report's gene record that the Starship dashboard's
    support figure reads, in the report's order, and the verdict of the one function that reads them (``weak_gene_model.py``).

    ``locus_tag``, ``start`` and ``end`` (1-based inclusive) place the gene; ``sources`` are the tool ids of the models that became the gene (a predictor, ``host_models``,
    ``homology_projected``); ``predictors_agreeing`` and ``protein_alignments_intact`` are the two counts of ``PredictedGeneSupport``, each ``None`` where the report records none (not
    assessed, never ``0``); ``curation`` is the gene's own curation kind; ``host_supported`` says whether a lifted host-genome model backs the gene
    (``weak_gene_model.host_supports``: the reading of that module, not a copy of it) and ``projected`` whether a related species' protein gave the gene. ``flags`` are the gene's flags with
    ``weak_gene_model`` derived (``weak_gene_model.flags_of_gene``) for a report written before the flag existed, so they equal the producer's where the report records them. ``weak`` is the
    verdict of :func:`~funsuite_bgc_np.weak_gene_model.weak_gene_model`: ``True`` weak, ``False`` assessed and supported (or proposed by no predictor), ``None`` not assessed (a count is ``None``)."""

    model_config = ConfigDict(extra="forbid")

    locus_tag: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    sources: list[str] = Field(default_factory=list)
    predictors_agreeing: int | None = Field(default=None, ge=0)
    protein_alignments_intact: int | None = Field(default=None, ge=0)
    curation: CurationKind | None = None
    host_supported: bool = False
    projected: bool = False
    flags: list[GenePredictionGeneFlag] = Field(default_factory=list)
    weak: bool | None = None


class GeneRejectionSummary(BaseModel):
    """The candidate gene models one gate rule rejected, as the dataset summarises them (``GenePredictionSummary.rejected_by_rule``, T553):
    the rule's id, how many models it rejected and the sentence the report gives the first of them (``reason``, the producer's words, which
    name that model's gene: a view quotes it as an example, never as the rule's definition)."""

    model_config = ConfigDict(extra="forbid")

    rule: str
    count: int = Field(ge=1)
    reason: str | None = None


class GenePredictionHostSummary(BaseModel):
    """The host-genome models of a run as the dataset summarises them (``GenePredictionSummary.host_models``, T553): what ``HostModelsRecord``
    says, cut down to the host found, the annotation it came from, where the sequence lies on it, the counts and how many requests went to
    NCBI. ``requests_made`` counts the fetches that reached the network and ``answered_from_cache`` those the run's cache answered (the
    sum is ``len(HostModelsRecord.fetches)``). A field the record does not hold is ``None`` (not recorded), never ``0``."""

    model_config = ConfigDict(extra="forbid")

    source: HostModelsSource
    status: HostModelsStatus
    reason: str | None = None
    requested: str | None = None
    identified_by: HostLookupSource | None = None
    offline: bool = False
    annotation_source: HostAnnotationSource | None = None
    assembly_accession: str | None = None
    assembly_name: str | None = None
    annotation_name: str | None = None
    annotation_provider: str | None = None
    annotation_pipeline: str | None = None
    annotation_release: str | None = None
    organism: str | None = None
    strain: str | None = None
    placement_route: str | None = None
    placement_identity: float | None = Field(default=None, ge=0, le=1)
    placement_accession: str | None = None
    placement_start: int | None = Field(default=None, ge=1)
    placement_end: int | None = Field(default=None, ge=1)
    placement_strand: Literal[1, -1] | None = None
    models_in_span: int | None = Field(default=None, ge=0)
    models_lifted: int | None = Field(default=None, ge=0)
    models_intact: int | None = Field(default=None, ge=0)
    defects_by_reason: dict[str, int] = Field(default_factory=dict)
    requests_made: int = Field(default=0, ge=0)
    answered_from_cache: int = Field(default=0, ge=0)


class GenePredictionSummary(BaseModel):
    """Gene Prediction as the dataset the web loads records it (``metadata.gene_prediction`` of the consolidated dataset, T547): put there by the
    server's merge when the sample has a Gene Prediction report, derived from that report and nothing else (``read_by_bgc_mining`` apart: it is
    the merge's own comparison with the BGC Mining report).

    It carries the strategy and policy version, the limit applied, the input's record and length, the number of kept genes, the
    tools with their versions and the report's flags. ``status_level`` is the level the report records (``None``: not recorded); the
    level with its tools and reasons is ``metadata.step_status.gene_prediction``.

    Added by T553, for the web's Gene Prediction views (every field has a default, so a summary written before it loads): the input's format,
    organism and strain, the bases that are N or an ambiguity code and the locus-tag scheme; ``gene_flags`` (how many kept genes carry each
    flag); ``rejected_count`` and ``rejected_by_rule`` (the gate's rejections by rule), the counts of ``deferred_lesion_loci`` and
    ``unsupported_candidates``; ``host_models`` (``None``: the report holds no host-model record); ``curation_by_kind`` (the curation
    records by kind: empty when the report holds none); and ``read_by_bgc_mining`` (``True`` when the dataset's BGC Mining report records
    that it read this very Gene Prediction output - ``metadata.input_from_step`` and the sha256 of this report -, ``False`` when it records
    something else, ``None`` when the merge did not compare).

    Added by T790, for the Starship dashboard (``None`` in a summary written before it): ``gene_support`` (one :class:`GeneModelSupport` for each kept gene, in the report's order;
    ``None`` as well when the report holds no kept gene) and ``weak_flag_source`` (``recorded`` when the report's metadata carries the flag's key, so Gene Prediction stamped
    ``weak_gene_model`` itself; ``derived`` when the flag was derived from the recorded counts as the summary was made, a report written before policy 1.21.0). Both are made from the report
    as the server merges it, so a results tree written before T790 gets them with no step run again.

    Added by T815 (``None`` in a summary written before it): ``genes_by_stage``, the kept genes by the stage of the strategy that decided each (``consensus``, ``host_model``, ``rescue``,
    ``projection``, ``family_domain_choice``, in that order, ``0`` included: ``gene_prediction/genes_per_tool.py`` ``genes_by_stage``, the predicates of the per-tool counts), so the
    stages add up to ``gene_count``. Made from the report as the server merges it, like ``gene_support``.
    """

    model_config = ConfigDict(extra="forbid")

    strategy: str
    policy_version: str
    max_sequence_bp_used: int = Field(ge=1)
    input_record_id: str
    input_length_bp: int = Field(ge=1)
    gene_count: int = Field(ge=0)
    predictors: list[GenePredictorSummary] = Field(default_factory=list)
    flags: list[GenePredictionReportFlag] = Field(default_factory=list)
    status_level: StepStatusLevel | None = None
    input_format: GenePredictionInputFormat | None = None
    input_organism: str | None = None
    input_strain: str | None = None
    non_acgt_bp: int | None = Field(default=None, ge=0)
    locus_tag_scheme: str | None = None
    gene_flags: dict[str, int] = Field(default_factory=dict)
    rejected_count: int = Field(default=0, ge=0)
    rejected_by_rule: list[GeneRejectionSummary] = Field(default_factory=list)
    deferred_lesion_loci: int = Field(default=0, ge=0)
    unsupported_candidates: int = Field(default=0, ge=0)
    host_models: GenePredictionHostSummary | None = None
    curation_by_kind: dict[str, int] = Field(default_factory=dict)
    read_by_bgc_mining: bool | None = None
    # T628 (board decision 72): the report's Starship components, one per family locus of starfish's six families (``None`` = not recorded: a report written before T628, or components that could not be
    # built, whose reason is ``starship_components_error``; ``[]`` = recorded, none), carried unchanged so the Gene Prediction page can list them and every captain with its family.
    starship_components: list[StarshipComponent] | None = None
    starship_components_error: str | None = None
    gene_support: list[GeneModelSupport] | None = None
    weak_flag_source: WeakFlagSource | None = None
    genes_by_stage: dict[GeneStage, int] | None = None
