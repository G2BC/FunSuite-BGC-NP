"""Target Pydantic data schemas for the FungiBGC Consolidated Database."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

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


class GeneFeature(BaseModel):
    """Consolidated gene feature inside a biosynthetic gene cluster."""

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
    ec_numbers: list[str] = Field(default_factory=list)
    busco: list[str] = Field(default_factory=list)
    pfam: list[str] = Field(default_factory=list)
    interpro: list[str] = Field(default_factory=list)
    kegg: list[str] = Field(default_factory=list)
    eggnog: list[str] = Field(default_factory=list)
    cog: list[str] = Field(default_factory=list)
    go_terms: list[str] = Field(default_factory=list)
    secreted: list[str] = Field(default_factory=list)
    membrane: list[str] = Field(default_factory=list)
    protease: list[str] = Field(default_factory=list)
    cazyme: list[str] = Field(default_factory=list)
    db_xrefs: list[str] = Field(default_factory=list)
    annotations: dict[str, Any] = Field(default_factory=dict)
    domains: list[dict[str, Any]] = Field(default_factory=list)
    origins: list[ToolEvidence] = Field(default_factory=list)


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


class MobilomeContext(BaseModel):
    """Mobilome context of a BGC: ``nearest_captain`` and nothing else.

    It is a distance to a candidate captain, not a Starship link. A Starship *element* call (its
    id, captain, boundaries and distance) needs at least two genomes, so a single-genome run
    delimits no element and the model has no field for one (T127). A report written before T127
    carries five constant element keys here (docs/remediation/tasks/T127-*.md names them);
    ``extra="ignore"`` drops them on load, and a report written back no longer has them.
    """

    model_config = ConfigDict(extra="ignore")

    nearest_captain: CaptainProximity | None = None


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


class PredictorCall(BaseModel):
    """One predictor's call on a catalytic domain (T227, decision D17): who called it, with what, how sure.

    ``ADomainFeature.tool`` / ``method`` stay the single producer of the headline call
    (``predicted_substrate``); ``ADomainFeature.predictor_calls`` lists every predictor that called the domain,
    the headline's included, so that the routing can tell a domain no predictor called from one that two
    predictors called differently. ``confidence`` is as the predictor gave it (``None`` when it gives none: MASPR
    returns a ranking, no probability); the antiSMASH harvest records a constant ``1.0`` for any non-``X``
    consensus, and the Stachelhaus-NN similarity is not a calibrated probability, so a consumer never reads
    either as one. ``rank`` is the position of the call in the order of preference the engine applies: ``1`` is
    the call that became the headline.

    ``score_kind`` and ``alternatives`` (T243) are written only by a predictor that records them, PARAS / PARASECT
    today: ``score_kind`` says what ``confidence`` is (``vote_fraction``: the share of PARAS's 1000 trees that vote for
    the substrate; ``interaction_probability``: PARASECT's probability that the domain and the substrate interact), and
    ``alternatives`` holds the predictor's own next-ranked substrates (PARAS's top 5 after the call, D19 reads them).
    Both are left out of the serialised call when they are not set, so a call of the other predictors, and a report
    written before T243, is byte for byte what it was.
    """

    model_config = ConfigDict(extra="ignore")

    tool: str  # antiSMASH_NRPSPredictor, antiSMASH_PKSPredictor, Stachelhaus-NN, MASPR, PARAS, PARASECT, or an external file's tool
    method: MethodLabel | None = None
    substrate: str
    confidence: float | None = None
    rank: int = Field(ge=1)
    score_kind: str | None = None  # T243: what `confidence` is (vote_fraction, interaction_probability); None = not recorded
    alternatives: list[PredictorAlternative] = Field(default_factory=list)  # T243: the predictor's next-ranked substrates

    @model_serializer(mode="wrap")
    def _leave_out_unset(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """The T243 fields only when a predictor recorded them: every other call serialises as before T243."""
        data = handler(self)
        if isinstance(data, dict):
            if data.get("score_kind") is None:
                data.pop("score_kind", None)
            if not data.get("alternatives"):
                data.pop("alternatives", None)
        return data


class ADomainFeature(BaseModel):
    """Extracted catalytic domain feature (Adenylation or Acyltransferase) for substrate specificity prediction."""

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
    metadata: dict[str, Any] = Field(default_factory=dict)


class StructureCompleteness(BaseModel):
    """FunSuite's own check of whether a predicted SMILES is a whole molecule (T113, decision 19).

    Step 2 keeps RAIChU's ``**Unknown**`` / ``WILDCARD`` sentinel for a module no predictor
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
    Step 3 or Step 4 reading a report without the flag).
    """

    model_config = ConfigDict(extra="ignore")

    status: Literal["complete", "partial"]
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


#: The six structure routes (T228, ``docs/chemical_structure_routing.md`` section 3): what Step 2 does with a core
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
    tool's silence is not a conflict). Everything here is read from the files Step 1 already wrote, by Step 2,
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
    """Which table and which parameters routed a Step 2 report (``ChemicalStructureReport.routing``, T228).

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

    A separate object, never a structure: ``funsuite setup`` downloads no MIBiG structures and FunBGCs holds none, so
    an analog hit is a reference cluster's accession, compound **name** and similarity, nothing more. ``structure`` is
    always ``None`` (a later card may add one). Two sources, told apart by the accession and never by the field they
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
    a ``routing-evidence`` entry of ``chemical_structure_warnings``), when Step 2 wrote no report to draw beside, and in a report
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
    method: MethodLabel | None = None  # upstream:raichu@<version> when RAIChU produced the SMILES
    error: str | None = None
    withheld: dict[str, str] = Field(default_factory=dict)


class AlternativesSearch(BaseModel):
    """What Step 2 did about the A domains whose predictors disagree (``alternatives_search``, T234, decision D17).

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
    structure_alternatives: list[StructureAlternative] = Field(default_factory=list)  # other assemblies where predictors disagree (T234); never scored
    alternatives_search: AlternativesSearch | None = None  # the disagreeing domains, the combinations and the cap (T234); None = no assembly to vary
    metadata: dict[str, Any] = Field(default_factory=dict)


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


class ConsolidatedBGC(BaseModel):
    """Unified consensus BGC synthesizing predictions from across the tool ensemble."""

    model_config = ConfigDict(extra="ignore")

    consolidated_id: str
    scaffold: str
    consensus_class: str
    consensus_tier: str  # "High", "Medium", "Low"
    max_start: int
    max_end: int
    organism: str | None = None
    strain: str | None = None
    cassis_boundaries: tuple[int, int] | None = None
    genes: list[GeneFeature] = Field(default_factory=list)
    tool_predictions: list[ToolEvidence] = Field(default_factory=list)
    mobilome: MobilomeContext
    gcf_id: str | None = None
    # Free-form ``MibigHit`` record (see docs/data_dictionary.md §5); its optional
    # ``method`` key follows the same vocabulary as ``MethodLabel``. Only a MIBiG reference
    # cluster (antiSMASH's KnownClusterBlast or FunSuite's search) is written here since T134;
    # a report written before it may hold FunBGCeX's FunBGCs entry (``FBGC#####``) in this field
    # and still loads unchanged (``is_funbgcs_accession`` tells one apart).
    mibig_top_hit: dict[str, Any] | None = None
    # FunBGCeX's own "Similar BGC": an entry of the FunBGCs database, not of MIBiG (T134).
    funbgcs_similar_bgc: FunbgcsSimilarBgc | None = None
    structure_prediction: TierAStructurePrediction | None = None
    chemical_classification: ChemicalClassification | None = None
    bioactivity_properties: BioactivityProperties | None = None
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


class BigscapeMetadata(BaseModel):
    """``ConsolidatedSampleReport.metadata["bigscape"]``: the consolidation's BiG-SCAPE run.

    ``status: "completed"`` carries the run (``method``, ``run_label``, ``cutoff``, ...) and its
    below-cutoff ``edges``; ``status: "skipped"`` carries only a ``reason``. A BiG-SCAPE failure
    fails the consolidation, so there is no ``failed`` status. Absent with ``--skip-bigscape``.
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
    starfish_captains: list[StarfishCaptain] = Field(default_factory=list)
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
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("metadata")
    @classmethod
    def _validate_bigscape_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        if value.get("bigscape") is not None:
            BigscapeMetadata.model_validate(value["bigscape"])
        return value


class ChemicalStructureReport(BaseModel):
    """Top-level database container for Step 2 Structure Prediction results."""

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
    the Step 2 SMILES. ``classes`` holds every class whose probability is above
    ``probability_threshold`` (upstream's own positive call, ``p > 0.5``), in the order of the
    model's classes; ``information_content`` is upstream's ``ic`` of those classes. The whole
    probability matrix stays in the run's HDF5 file (``metadata.chamois`` of the report).
    """

    model_config = ConfigDict(extra="ignore")

    method: MethodLabel  # upstream:chamois@<version>
    genbank_file: str  # the region GenBank file the prediction was made from
    record_name: str  # the LOCUS name of that record
    genes: int | None = None  # CDS features CHAMOIS took as genes (`chamois predict --cds`)
    information_content: float | None = None
    probability_threshold: float = Field(gt=0.0, lt=1.0)
    classes: list[ChamoisClass] = Field(default_factory=list)


class ChemicalClassification(BaseModel):
    """Step 3: per-BGC class labels (BGC-MAC, CHAMOIS, MIBiG hit, FunSuite rule) and taxonomy slots.

    The ``classyfire_*`` and ``npclassifier_*`` slots are only ever filled by the tool's own answer
    (upstream NP-Classifier run locally, T38/T191, and the ClassyFire REST adapter, T39); FunSuite
    never derives them. Whenever a tool was not run or gave no answer they are ``None`` and
    ``metadata["provenance"]`` marks them ``not_computed``; a filled ClassyFire slot always has
    its ``chemont_id`` in ``metadata["classyfire"]``. ``chamois`` holds the ChemOnt classes
    CHAMOIS predicts from the BGC's genes (T51), with its own provenance; it never fills the
    ``classyfire_*`` slots. CHAMOIS is opt-in (T101): the block is ``None`` when the run did not
    ask for it (``metadata["chamois_requested"]`` is ``False``; nothing ran), or when it was
    requested and gave this BGC no prediction (``metadata["chamois_error"]`` says why: no region
    GenBank file, a run that failed, ...); reports older than T101 have no ``chamois_requested``.

    ``metadata["classyfire_error"]`` / ``metadata["npclassifier_error"]`` (T141), with an optional
    ``classyfire_http_status`` (``int``; NP-Classifier has no HTTP status since T191, and a report
    written before it may still carry one, read as written), say why a tool has no
    answer for this record when the run asked for it and the structure was not withheld: the
    matching ``*_warnings`` message of the report, ``skipped (--skip-<service>, or
    <service>.enabled: false in the config)`` or ``no predicted SMILES``. Absent when the service
    answered, for a withheld structure (``metadata["withheld"]`` holds that reason) and in reports
    written before T141.

    ``structure_completeness`` (T113) is the flag of ``predicted_structure_smiles``, copied from
    the Step 2 record or, when that record has none (a report older than T113), set by Step 3's own
    check of the SMILES. For a ``partial`` structure (a wildcard atom: an unassigned module) neither
    tool is asked: the ``classyfire_*`` and ``npclassifier_*`` slots stay ``None`` and
    ``metadata["withheld"]["classyfire"|"npclassifier"]`` holds the reason; ``bgc_mac_*`` and
    ``chamois`` read the region GenBank file, not the SMILES, and are unaffected.

    ``structure_route``, ``structure_source`` and ``structure_route_reason`` (T230) are the Step 2 record's, **copied,
    not judged** (``tool_scope.carried_route``): its locus route, where its SMILES came from and the reason that decided
    the route (T240: the first of its ``route_reasons`` that explains the route). All three are ``None`` for a Step 2 report written before the route existed (T228, T233): a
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
    structure_route: StructureRoute | None = None  # Step 2's locus route (T230); None = a Step 2 report written before it
    structure_source: Literal["assembled", "none"] | None = None  # Step 2's structure_source (T230); None = idem
    structure_route_reason: RouteReason | None = None  # the Step 2 route_reasons entry that decided the route, unchanged (T230, T240); None = none recorded
    classyfire_kingdom: str | None = None
    classyfire_superclass: str | None = None
    classyfire_class: str | None = None
    classyfire_subclass: str | None = None
    npclassifier_pathway: str | None = None
    npclassifier_superclass: str | None = None
    npclassifier_class: str | None = None
    mibig_chemical_class: str | None = None  # Step 1 MIBiG top hit's cluster_type (biosynthetic class), verbatim; never inferred
    funsuite_rule_based_class: str | None = None  # Consensus-class string rule (funsuite-heuristic:class-rule)
    scaffold_family: str | None = None
    bgc_mac_prediction: str | None = None  # Top BGC-MAC attention class (e.g. NRP, Polyketide, Terpene)
    bgc_mac_probabilities: dict[str, float] | None = None  # Probabilities across 6 BGC-MAC classes
    chamois: ChamoisPrediction | None = None  # ChemOnt classes CHAMOIS predicts from the genes (T51)
    confidence: float | None = None
    method: MethodLabel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChemicalClassificationReport(BaseModel):
    """Top-level database container for Step 3 Chemical Classification results."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    created_at: str
    total_classified_bgcs: int = 0
    classifications: list[ChemicalClassification] = Field(default_factory=list)
    classification_tsv_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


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


class BioactivityProperties(BaseModel):
    """Step 4 record for one BGC.

    ``molecular_weight`` comes from PIKAChU (average mass of the predicted SMILES,
    ``upstream:pikachu-chem@<version>``); ``logp``, ``tpsa``, ``hbd``, ``hba``, ``qed`` and
    ``lipinski_violations`` from ADMET-AI (the upstream ``admet_predict`` command,
    ``upstream:admet-ai@<version>``, T40; the rest of its row is kept in
    ``metadata["admet_ai"]``). ``deeppk`` holds the Deep-PK service's own endpoints with their
    own provenance (T91); it never fills or overrides an ADMET-AI field. Deep-PK is opt-in (T95):
    the block is ``None`` when the run did not ask for it (``metadata["deeppk_requested"]`` is
    ``False``; nothing was sent), when there is no SMILES, or when the service did not predict the
    SMILES (reason in ``metadata["deeppk_error"]``); reports older than T95 have no
    ``deeppk_requested`` key.
    ``structure_completeness`` (T113) is the flag of ``predicted_structure_smiles`` (copied from the
    record Step 4 reads, or set by Step 4's own check when it has none). For a ``partial``
    structure (a wildcard atom: an unassigned module) the molecular weight, the ADMET-AI fields and
    ``deeppk`` stay ``None`` and ``metadata["withheld"]["molecular_weight"|"admet_ai"|"deeppk"]``
    holds the reason: a mass, a QED or a toxicity endpoint of a fragment is not a property of any
    compound, and nothing is sent to Deep-PK for it.
    ``structure_route``, ``structure_source`` and ``structure_route_reason`` (T230) are the Step 2 record's, **copied, not
    judged** (``tool_scope.carried_route``), through the Step 3 record when that is the report Step 4 reads: its locus
    route, where its SMILES came from and the reason that decided the route (T240: the first of its ``route_reasons`` that
    explains the route); ``None`` for a report written before the
    route existed. A record whose route is known and is not ``A_ASSEMBLE`` holds no SMILES, so the molecular weight, the
    ADMET-AI fields and ``deeppk`` stay ``None`` and ``metadata["withheld"]["molecular_weight"|"admet_ai"|"deeppk"]``
    holds ``route <name>: no structure is predicted for this route``. Step 4 has no BGC-level tool today.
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
    structure_route: StructureRoute | None = None  # Step 2's locus route (T230); None = a report written before it
    structure_source: Literal["assembled", "none"] | None = None  # Step 2's structure_source (T230); None = idem
    structure_route_reason: RouteReason | None = None  # the Step 2 route_reasons entry that decided the route, unchanged (T230, T240); None = none recorded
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
    method: MethodLabel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class BioactivityPropertiesReport(BaseModel):
    """Top-level database container for Step 4 Bioactivity and Properties results."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    created_at: str
    total_evaluated_bgcs: int = 0
    predictions: list[BioactivityProperties] = Field(default_factory=list)
    bioactivity_tsv_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

