"""BGC Annotate: what an annotator is, and the registry of the annotators that are built (T265).

An annotator turns the proteins of the consolidated BGCs (``docs/bgc_annotate.md`` §1) into evidence rows (§3): it
emits evidence, never a role or a level (§3.3). Each card of T267-T279 builds one, as a subclass of :class:`Annotator`
registered with :func:`register_annotator` under its id of the vocabulary (``annotation_vocab.yaml``, §8). The
runner (:mod:`funsuite_bgc_np.bgc_annotate.runner`) does the rest for every annotator alike: the scope, the
translations, one run per distinct sequence key and cache key, the chunks, the cache, the evidence tables and the
tool-run record. The built annotators register themselves when :mod:`funsuite_bgc_np.bgc_annotate` is imported:
``antismash_harvest`` (T267), ``interproscan_ingest`` (T268, T316), ``context_ingest`` (T269), ``reference_homology``
(T270), ``eggnog_mapper`` (T271), ``kofamscan`` (T492), ``dbcan`` (T272), ``merops`` (T273), ``tcdb`` (T274), ``localization`` (T275),
``transcription_factors`` (T276), ``catalytic_integrity`` (T277), ``p450`` (T278) and ``ec_predictor_hitec`` (T471, HIT-EC
2.0.0, which ``--no-hitec`` turns off), run by default (decision 38),
and the opt-in ``cupp`` (T339), run only when asked for (:func:`opt_in_annotator_names`, :func:`with_opt_in`). A run
with none writes a report that says no annotator ran (status ``no_annotator_run``), never placeholder evidence.

**One annotator's run read by others (T316).** An annotator may make a run of an upstream tool that later annotators of
the same step read (``Annotator.provides_run``: ``interproscan_ingest`` makes the InterProScan run of the BGC proteins,
decision 41) and an annotator may read such runs (``Annotator.reads_runs``: ``localization``,
``transcription_factors``, ``catalytic_integrity``). The vocabulary's order runs the maker first, :func:`resolve_annotators` refuses a list that
names a reader without its maker, and the runner hands a reader the run only when its maker finished in the same step
run (``AnnotatorContext.runs``), so a run left on disk by an earlier step run is never read.

**Another annotator's rows read by a later one (T278).** An annotator may read the rows of annotators that run before it
in the vocabulary's order (``Annotator.reads_rows``: ``p450`` reads ``reference_homology``'s and ``eggnog_mapper``'s for
its housekeeping classes, ``localization``'s and ``catalytic_integrity``'s for its candidate table). Such a read is
optional: the runner hands over (``AnnotatorContext.rows``) the rows of each named annotator that finished in the same
step run, by sequence key, from its chunks and its cache alike, and the reader says which it was given; an annotator
the list does not run is absent, never read from an earlier step run's tables.

**A new reading of the same tool run (T333, decision 42).** An annotator whose rows are made from its chunks' kept raw
files alone may split what its rows depend on into what decides the tool run (``AnnotatorDescription.parameters``,
in the cache key) and what decides only the reading of its output (``reading_parameters``, the reading key), and
override :meth:`Annotator.reread`: a change of the reading then re-reads each cached chunk's raw files instead of
running the tool again (``interproscan_ingest``: InterProScan and SMIPS, about an hour on a chromosome's BGC proteins; ``dbcan``,
T399: run_dbcan, a minute or two a chunk).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Literal

from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase
from ..ec_nomenclature import validate_places
from ..licensed_tools import is_requested
from ..reporting import TimeLimit

#: The fields of an evidence row (spec §3.1) an annotator fills. The runner fills the identity of the row
#: (:data:`IDENTITY_FIELDS`) and computes its ``evidence_id``, so an annotator never writes a locus tag.
ROW_FIELDS: frozenset[str] = frozenset(
    {
        "tool",
        "tool_version",
        "db_name",
        "db_version",
        "method",
        "feature_type",
        "feature_id",
        "feature_label",
        "q_start",
        "q_end",
        "score",
        "score_kind",
        "evalue",
        "identity",
        "q_coverage",
        "t_coverage",
        "evidence_class",
        "level_hint",
        "qualifiers",
    }
)
#: The fields of a row the runner sets: who the row is about (spec §3.1, §3.2) and its id.
IDENTITY_FIELDS: frozenset[str] = frozenset(
    {"bgc_id", "locus_tag", "protein_id", "bgc_ids", "evidence_id", "seq_key", "annotator"}
)

#: Rows by subject: by sequence key for gene rows, by ``bgc_id`` for BGC rows. A subject the annotator was given and
#: that is absent, or maps to ``[]``, was searched and gave no row ("no hit"): the runner records it as searched.
RowsBySubject = Mapping[str, Sequence[Mapping[str, Any]]]


@dataclass(frozen=True)
class ProteinInput:
    """One distinct protein of the scope (spec §1.5): its sequence key, its normalized translation and every locus
    tag that carries it (sorted). An annotator runs once per key; its rows are reported at every one of the tags."""

    seq_key: str
    translation: str
    locus_tags: tuple[str, ...]


@dataclass(frozen=True)
class BgcInput:
    """One consolidated BGC of the scope (spec §1.1): its id, its consensus span (1-based inclusive) on its
    scaffold, and its genes' locus tags in the BGC's order.

    ``core_locus_tags`` are its genes the consolidated report marks ``is_core`` (the union of the BGC Mining tools' core
    calls, the ``core_genes`` of the BGC table) and ``core_extent_locus_tags`` the genes of its core extent
    (``ConsolidatedBGC.core``, T443 part b: ``()`` for a core that is empty, ``None`` when the report records none, never
    inferred from the genes). Both are read by the BGC-level similarity to MIBiG 5 (T480), not part of the cache
    fingerprint of the BGC rows (no annotator caches rows that read them).

    **T598** (the BGC-level similarity to FunBGCs, which records its pairs with positions and FunBGCeX's call beside each row; neither is in the
    fingerprint): ``gene_coordinates`` are the genes' coordinates on the scaffold as the consolidated report records them, by locus tag,
    ``(start, end, strand)`` (1-based inclusive, strand ``1`` / ``-1`` or ``0`` where the report records none), and ``funbgcex_similar_bgc`` is FunBGCeX's own "Similar
    BGC" of the BGC as the report records it (``{"accession", "metabolite", "score", "method", "shared_with_other_parts_from"}``; ``None``: the BGC has none), read for
    comparison only, never recomputed."""

    bgc_id: str
    scaffold: str
    start: int
    end: int
    locus_tags: tuple[str, ...]
    core_locus_tags: tuple[str, ...] = ()
    core_extent_locus_tags: tuple[str, ...] | None = None
    gene_coordinates: Mapping[str, tuple[int, int, int | None]] = field(default_factory=dict, hash=False, compare=False)
    funbgcex_similar_bgc: Mapping[str, Any] | None = field(default=None, hash=False, compare=False)
    #: **T792** (the GO terms of the genes tested by group, ``bgc_annotate/go_summary.py``; neither is in any fingerprint, no annotator reads them): the BGC's consensus class as the report records it
    #: and whether it is the BGC a Gene Prediction run made of a whole sequence no detector called (``ConsolidatedBGC.whole_sequence`` is set), which is no cluster.
    consensus_class: str | None = field(default=None, hash=False, compare=False)
    whole_sequence: bool = field(default=False, hash=False, compare=False)


@dataclass(frozen=True)
class ToolRunDescription:
    """One tool of an annotator that runs several (spec §3.4, data dictionary §8.F: one tool run per tool).

    ``tool`` is the name the rows of that tool carry in their ``tool`` column: the runner counts the proteins with a row
    of the tool from them. ``not_run_reason`` set: the tool did not run in this sample (a licensed tool the user has
    not installed, "not installed (licensed, optional)"; a member the InterProScan run left out), recorded as
    ``not_requested`` with that reason. ``wall_time_s`` is the tool's own time in this run, when the annotator measured
    it (``None``: not measured apart)."""

    tool: str
    tool_version: str | None = None
    version_source: Literal["live", "pinned"] | None = None
    databases: tuple[AnnotationDatabase, ...] = ()
    command: tuple[str, ...] = ()
    inputs: tuple[str, ...] = ()
    not_run_reason: str | None = None
    wall_time_s: float | None = None


@dataclass(frozen=True)
class AnnotatorDescription:
    """What an annotator runs and on what (spec §3.4), read once per run before any chunk.

    ``tool_version`` is captured from the running tool (``version_source`` ``live``), or is the version pinned at
    setup when the tool exposes none (``pinned``); a FunSuite rule records the package's version. ``databases`` are
    the databases searched, with their release and the sha256 ``funsuite setup`` pinned. ``parameters`` is
    everything else the rows depend on: options, thresholds and, for an ingest annotator, the sha256 of each BGC
    Mining file it reads. The tool, its version, the databases and the parameters make the cache key, so a change in
    any of them runs the annotator again on every protein. ``command`` is the command line (``()`` for an annotator
    that runs no tool) and ``inputs`` the BGC Mining files an ingest annotator reads (relative to the results tree).
    ``notes`` are the problems of the run worth a reader's attention (the report's ``bgc_annotate_warnings``) and
    ``summary`` what the annotator says of its run (``metadata.annotator_summaries.<annotator>`` of the report, e.g. the
    coverage of an ingest annotator's input, T267); neither is in the cache key, and both are made on every run, from
    the cache too. ``tool_runs``: an annotator that runs several tools (``localization``, T275: the InterProScan members
    it reads, DeepLoc 2.1, FunSuite's rules) names each, and the report records one tool run per tool instead of one
    under the annotator's ``tool`` (:class:`ToolRunDescription`); not in the cache key either (``parameters`` holds
    what the rows depend on). ``tables``: derived tables the annotator writes beside its evidence, by file name
    (``<annotator>.<table>.tsv``, written under ``bgc_annotate/tables/``; ``transcription_factors``, T276: the family
    counts in the PI's workbook layout), made by :meth:`Annotator.finish` on every run, from the cache too; not in the
    cache key either. ``protein_digests``: by sequence key, a digest of what a protein's rows read besides its sequence
    and what the cache key holds, for an annotator whose rows read something of each protein that changes with the
    scope (``localization``, T345: the rows the protein's own result in the step's InterProScan run gives, a run that a
    scope change rewrites); not in the cache key either. The runner keeps each protein's digest with its chunk and
    serves a cached protein only while its digest is the current one, so a protein whose digest changed is searched
    again, alone, and the others are served (empty: a protein's rows depend on its sequence and the cache key only).

    ``reading_parameters`` (T333, decision 42): what decides only how the annotator reads its tool's output, never how
    the tool runs (its module's reading version, a FunSuite rule, a pinned table, the vocabulary), for an annotator that
    can make its rows again from a chunk's kept raw files (:meth:`Annotator.reread`: ``interproscan_ingest``, ``dbcan``, ``kofamscan``). They make
    the **reading key**, apart from the cache key, which ``parameters`` and the rest still make: a cached chunk of the
    cache key whose reading key is another is re-read from its raw files, the tool not run, and a chunk whose raw files
    are gone runs again. A value is in one of the two, never both. Empty (every other annotator): there is no reading
    key, and the cache key alone decides, as before T333.
    """

    tool_version: str
    version_source: Literal["live", "pinned"]
    databases: tuple[AnnotationDatabase, ...] = ()
    parameters: Mapping[str, Any] = field(default_factory=dict)
    reading_parameters: Mapping[str, Any] = field(default_factory=dict)
    command: tuple[str, ...] = ()
    inputs: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    summary: Mapping[str, Any] = field(default_factory=dict)
    tool_runs: tuple[ToolRunDescription, ...] = ()
    tables: Mapping[str, str] = field(default_factory=dict)
    protein_digests: Mapping[str, str] = field(default_factory=dict)
    #: The version as a person reads it, for a tool whose release is a pre-release (``3.0.0-beta6 (pre-release)``, T457): what the report's tool run records as ``tool_version``.
    #: Not in the cache key, which holds ``tool_version``, and not in an evidence row, whose ``method`` must name the row's own ``tool_version``.
    tool_version_label: str | None = None

    @property
    def recorded_version(self) -> str:
        """The version the report's tool run records: the label where the tool has one, else ``tool_version``."""
        return self.tool_version_label or self.tool_version


@dataclass(frozen=True)
class AnnotatorContext:
    """What an annotator is given besides its proteins: the sample, the consolidated report the scope was read from,
    the CPUs of its chunk, the step's time limit (every subprocess goes through ``reporting.run_process`` /
    ``run_command`` with it), ``log``, a line for the run's log, and the whole scope (``proteins`` by sequence key,
    ``bgcs``), which an ingest annotator reads to tie its BGC Mining file to the genes and to count what lies outside
    them (T267).

    ``step_dir`` is the step's directory (``bgc_annotate/``), where a maker of a run writes it
    (``<step_dir>/<provides_run>/``); ``runs`` the runs made earlier in this step run, by name (``{"interproscan":
    <step_dir>/interproscan}``), which a reader reads (``reads_runs``); ``chunk_dirs``, given to :meth:`Annotator.finish`
    only, the raw directories of the annotator's chunks that hold the scope's proteins, in a fixed order (T316);
    ``rows`` the rows of the annotators named in ``Annotator.reads_rows`` that finished earlier in this step run, by
    annotator and sequence key (:data:`ROW_FIELDS` only; ``[]`` for a protein searched with no row; T278); ``sample_taxon`` the genome's
    taxon as the report records it (T437); ``options`` the options the caller asked of THIS annotator
    (``run_bgc_annotate(annotator_options={name: {...}})``, T594: ``eggnog_mapper``'s ``{"sensitive": True}``), empty for an
    annotator that was asked for nothing but for the run's host context (T677 D2, decision 79: ``options["host_context"]``, always
    present, ``plant`` | ``animal`` | ``both`` | ``unknown``; read it with :func:`~funsuite_bgc_np.host_context.host_context_of`);
    what an annotator reads from it that changes its rows is in its ``parameters``, so in its cache key (or in its ``reading_parameters`` when it only changes how kept output is read).
    ``options["reference_holdout"]`` (T441 part (a)) is present only when the run asked for a hold-out of the reference databases
    (:class:`~funsuite_bgc_np.bgc_annotate.reference_holdout.HoldoutRequest`); ``reference_homology`` and ``curated_match`` read it."""

    sample_id: str
    sample_dir: Path
    consolidated_report: Path
    cpus: int
    limit: TimeLimit
    log: Callable[[str], None]
    proteins: Mapping[str, ProteinInput] = field(default_factory=dict)
    bgcs: tuple[BgcInput, ...] = ()
    step_dir: Path | None = None
    runs: Mapping[str, Path] = field(default_factory=dict)
    chunk_dirs: tuple[Path, ...] = ()
    rows: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]] = field(default_factory=dict)
    #: The BGC rows (:class:`~funsuite_bgc_np.consolidation.models.AnnotationEvidence`) and the summaries of the annotators named in ``Annotator.reads_bgc_rows`` that finished earlier in
    #: this step run, by annotator and ``bgc_id`` (T600: ``curated_match`` decides from the entry rows of ``reference_homology`` and the ``mibig_hit`` rows of ``context_ingest``); an
    #: annotator that did not finish is not a key, so "did not run" and "ran and found nothing" stay apart.
    bgc_rows: Mapping[str, Mapping[str, Sequence[Any]]] = field(default_factory=dict)
    summaries: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    #: The genome's taxon as the consolidated report records it (``tax_id``, ``organism``, ``strain``; T437): what ``reference_homology``
    #: resolves to give each reference hit its taxon relation. Empty: nothing is recorded (an annotator that does not read it ignores it).
    sample_taxon: Mapping[str, Any] = field(default_factory=dict)
    options: Mapping[str, Any] = field(default_factory=dict)
    #: The flags Gene Prediction recorded on each gene of the scope, by locus tag, as the consolidated report carries them (``GeneFeature.gene_prediction_flags``, T783: ``weak_gene_model``); a gene
    #: whose flags are not recorded (the input did not come from Gene Prediction, or the report was written before them) is ``None``. Read by ``structure_search`` (T287 split (b): every row carries the
    #: flag, D3) and by no other annotator; never recomputed.
    gene_prediction_flags: Mapping[str, tuple[str, ...] | None] = field(default_factory=dict, hash=False, compare=False)
    #: ``metadata.input_from_step`` of the consolidated report (``gene_prediction`` for a Gene Prediction input), ``None`` for any other input or a report that records none (T692:
    #: ``self_resistance`` is not assessable on a single Gene Prediction sequence, which holds no second allele).
    input_from_step: str | None = None


@dataclass(frozen=True)
class AnnotatorSwitch:
    """The switches that leave a default annotator out of a run, on each of the three execution paths (T527, with T436 item 2): ``cli`` is the
    command-line flag, ``config`` the Snakemake key, ``web`` the web job's option with the launcher's box. The runner words them in the annotator's
    ``not_requested`` reason (:func:`~funsuite_bgc_np.bgc_annotate.runner.not_requested_reason`), because the three paths arrive at the runner as one
    annotator list and it cannot tell them apart: the reason names all three, and the person who used one finds theirs. A test keeps each equal to the
    option, the config key and the job argument it names."""

    cli: str
    config: str
    web: str

    def words(self) -> str:
        return f"{self.cli}, {self.config} in the config, or {self.web}"


class Annotator(ABC):
    """One annotator of BGC Annotate (spec §8).

    ``name`` is its id in the vocabulary (snake_case, the ``annotator`` column of its rows) and ``tool`` the upstream
    tool it runs or ingests (``funsuite`` for a FunSuite rule). ``required_tools`` are the names the pre-flight
    verifies with ``setup_tools.ensure_tool_ready`` before any work (``required_tools_for_step("bgc_annotate")``).
    The runner hands it the distinct proteins in chunks of at most ``chunk_size``; ``cpus_per_chunk`` ``None`` gives
    each chunk every CPU of the run (a tool with its own threads: chunks run one after the other), a number lets
    ``cpus // cpus_per_chunk`` chunks run side by side (a single-threaded tool). ``bgc_rows`` says the annotator also
    writes BGC rows (spec §3.2, :meth:`annotate_bgcs`). ``reads_bgc_mining_tools`` are the BGC Mining tools whose
    output an ingest annotator reads (``antismash_harvest``: ``antismash``): a run whose BGC Mining did not run them
    has nothing for it (:func:`annotators_for_bgc_mining`, the Snakemake parse-time check, the web job).
    ``context_ingest`` reads the consolidated report alone and lists none: every run has it. ``optional_licensed_tools``
    are licensed tools the annotator runs only when the user chose them at ``funsuite setup`` (T668, decisions 40 and 77;
    ``localization``: ``deeploc2``; ``interproscan_ingest``: ``signalp6`` and ``phobius``, the members of its InterProScan run): the pre-flight
    verifies one only when the user chose it (:func:`annotator_tools`: a chosen tool that is missing or broken fails it) and
    says "not chosen at setup" of the others (:func:`unrequested_licensed_tools`); the annotator records the
    tool as ``not_requested`` with that reason, never a row in its place. ``provides_run`` names the run of an upstream tool the annotator makes in
    the step for the annotators after it, written by :meth:`finish` to ``<step_dir>/<provides_run>/`` from its chunks'
    raw files (a cached chunk whose raw files are gone is run again); ``reads_runs`` names the runs it reads, which
    :func:`resolve_annotators` requires the list to make and the runner hands over in ``AnnotatorContext.runs`` (T316:
    ``interproscan_ingest`` makes ``interproscan``, the InterProScan run of the BGC proteins; ``localization``,
    ``transcription_factors``, ``catalytic_integrity`` and ``p450`` read it). ``reads_rows`` names annotators earlier
    in the vocabulary's order whose rows of the same step run it reads when they ran (optional: the runner hands over
    those that finished, ``AnnotatorContext.rows``; T278's ``p450``). ``ec_fields`` (T489) says where the annotator's rows
    carry EC numbers, by feature type: ``feature_id`` (the row *is* one EC, eggNOG-mapper's ``ec_number``) or
    ``qualifiers.<name>`` (a list of them, dbCAN-sub's, CUPP's and the references'). The runner checks every EC of those rows
    against the pinned ENZYME release each time it assembles the rows, cached chunks included, and adds ``ec_status``,
    ``ec_normalised`` and ``enzyme_release`` to the row's qualifiers without changing the cache
    (:func:`funsuite_bgc_np.ec_nomenclature.stamp_row`); an annotator that declares some requires ``enzyme``.
    ``go_terms`` (T483) names the feature types whose rows *are* one GO term (``feature_id`` the GO id: ``go_term``); the runner
    checks each against the pinned Gene Ontology release the same way (``go_primary_id``, ``go_status``, ``go_release`` and the
    over-propagation tags in the qualifiers, :func:`funsuite_bgc_np.go_ontology.stamp_rows`), and an annotator that declares
    some requires ``go``. ``go_bulk_transfer`` says the annotator transfers GO terms by orthology (eggNOG-mapper): a protein
    with more non-redundant terms from it than ``TOOL_DEFAULTS["bgc_annotate"]["go_bulk_transfer_max_terms"]`` has all of its
    rows tagged ``go_bulk_transfer``. ``derives_bgc_rows`` (T480) says the annotator also writes BGC rows that are a function of its own
    gene rows and the scope (:meth:`derive_bgc_rows`: ``reference_homology``'s BGC-level similarity to the fungal entries of MIBiG 5.0rc1,
    made from its ``ref_hit`` rows); the runner makes them again each time it assembles the annotator's rows, the cache included, and
    never caches them, so a cached chunk, a new rule or a new scope can never leave BGC rows made from other rows than the ones in the
    report. It is not ``bgc_rows``, whose rows are the annotator's own search of the BGCs (:meth:`annotate_bgcs`, cached by the BGC list).
    """

    name: ClassVar[str]
    tool: ClassVar[str]
    required_tools: ClassVar[tuple[str, ...]] = ()
    optional_licensed_tools: ClassVar[tuple[str, ...]] = ()
    reads_bgc_mining_tools: ClassVar[tuple[str, ...]] = ()
    #: T527: the switches of a default annotator that has its own (``ec_predictor_hitec``, ``contp``); ``None``: only the annotator list leaves it out.
    switch: ClassVar[AnnotatorSwitch | None] = None
    provides_run: ClassVar[str | None] = None
    reads_runs: ClassVar[tuple[str, ...]] = ()
    reads_rows: ClassVar[tuple[str, ...]] = ()
    #: T600: annotators earlier in the vocabulary's order whose BGC-level rows and summary of the same step run it reads when they finished (optional, like ``reads_rows``; the runner hands
    #: them over in ``AnnotatorContext.bgc_rows`` and ``summaries``, by annotator and ``bgc_id``): the curated-match decision is made from rows other annotators wrote.
    reads_bgc_rows: ClassVar[tuple[str, ...]] = ()
    chunk_size: ClassVar[int] = 1000
    cpus_per_chunk: ClassVar[int | None] = None
    bgc_rows: ClassVar[bool] = False
    derives_bgc_rows: ClassVar[bool] = False
    ec_fields: ClassVar[Mapping[str, tuple[str, ...]]] = {}
    go_terms: ClassVar[tuple[str, ...]] = ()
    go_bulk_transfer: ClassVar[bool] = False

    @classmethod
    def required_tools_for(cls, input_from_step: str | None, host_context: str | None = None) -> tuple[str, ...]:
        """The tools the pre-flight verifies for a run whose BGC Mining input came from ``input_from_step`` (``metadata.input_from_step`` of the consolidated
        report: ``gene_prediction`` for a Gene Prediction single-sequence input, ``None`` for a genome or a report that records none) and whose host context is
        ``host_context`` (``plant``, ``animal``, ``both`` or ``unknown``; ``None``: the caller names none, so the host narrows nothing). :attr:`required_tools`
        unless the annotator reads nothing of an asset for such an input (T701 made ``self_resistance`` the one such annotator; since T698 it searches a Gene Prediction element's
        own proteome, so no annotator leaves a tool out for a Gene Prediction input today) or does not run under such a host context (T683: ``effector_predict`` runs under plant or both,
        ``funvfpred`` under animal or both, and each records ``not_requested`` with the reason under any other, so a run that never uses one needs none
        installed: the curated-Starship batch declares no host). :func:`annotator_tools` asks this, so the CLI, the web job and the Snakemake gate agree."""
        return cls.required_tools

    @classmethod
    def host_gate_note(cls, host_context: str) -> str | None:
        """Why this annotator does not run under ``host_context`` (the reason it records itself ``not_requested`` with), or ``None`` when the host context lets it run
        or it is not host-gated (T683). The pre-flight names it for a tool it leaves out (:func:`tools_left_out_for_host`)."""
        return None

    @abstractmethod
    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        """The versions, databases and parameters of this run (spec §3.4); may run the tool's version command."""

    @abstractmethod
    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The gene rows of ``proteins``, by sequence key: the fields of :data:`ROW_FIELDS` only.

        ``workdir`` is an empty directory for the tool's own output files, kept unchanged under
        ``bgc_annotate/raw/<annotator>/`` when the chunk succeeds (spec §2.1) and removed when it fails. An exception
        fails the chunk: nothing of it is kept, and the next run asks for it again.
        """

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The gene rows of ``proteins`` made again, with this run's reading, from the raw files a cached chunk kept
        (``raw_dir``: ``bgc_annotate/raw/<annotator>/<chunk>/``, the tool's own output for those proteins, read and left
        as it is), the tool not run (T333, decision 42). The runner calls it for a chunk whose cache key is this run's
        and whose reading key (``AnnotatorDescription.reading_parameters``) is not, and the rows must be those
        :meth:`annotate` makes when the tool writes those files. An annotator that does not override it has such a chunk
        run again, as before T333. An exception fails the annotator's run and keeps the chunk and its raw files, so the
        next run reads them again."""
        raise NotImplementedError(f"{self.name} cannot make its rows again from a chunk's raw files")

    def annotate_bgcs(self, bgcs: Sequence[BgcInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The BGC rows of ``bgcs``, by ``bgc_id`` (spec §3.2), for an annotator with ``bgc_rows``."""
        raise NotImplementedError(f"{self.name} writes no BGC rows")

    def derive_bgc_rows(
        self, rows: Mapping[str, Sequence[Mapping[str, Any]]], bgcs: Sequence[BgcInput], context: AnnotatorContext
    ) -> RowsBySubject:
        """The BGC rows of ``bgcs``, by ``bgc_id``, made from this annotator's own gene ``rows`` (by sequence key, every protein of the
        scope, from this run's chunks and the cache alike) for an annotator with ``derives_bgc_rows`` (T480). Called once per run,
        after every chunk succeeded and before :meth:`finish`; an exception fails the annotator's run. The fields of
        :data:`ROW_FIELDS` only, a FunSuite rule's rows carrying ``funsuite-heuristic:`` methods."""
        raise NotImplementedError(f"{self.name} derives no BGC rows")

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        """What to record of a run whose chunks all succeeded, once its rows are known.

        ``rows`` are the gene rows of every protein of the scope by sequence key, from this run's chunks and from the
        cache alike (:data:`ROW_FIELDS` only). Only ``notes``, ``summary``, ``tool_runs`` and ``tables`` of the
        description returned are read: the cache key was taken from ``description`` before any chunk. The default returns
        ``description``; an annotator whose summary counts its rows (``localization``, T275, whose tool runs some
        chunks only when they are not cached) overrides it. An exception fails the annotator's run.
        """
        return description


#: The annotators that are built, by id. Each card of T267-T279 registers its own (``antismash_harvest``, T267).
ANNOTATORS: dict[str, type[Annotator]] = {}


def register_annotator(cls: type[Annotator]) -> type[Annotator]:
    """Register ``cls`` under its ``name`` (a class decorator). The name must be an annotator of the vocabulary that
    writes evidence (not reconciliation), registered once."""
    vocab = vocabulary()
    name = getattr(cls, "name", None)
    if name not in vocab.annotators:
        raise ValueError(f"{name!r} is not an annotator of the vocabulary ({', '.join(vocab.annotators)})")
    if name in vocab.reconciliation_annotators:
        raise ValueError(f"{name} is reconciliation (spec §6), not an annotator that writes evidence")
    if name in ANNOTATORS and ANNOTATORS[name] is not cls:
        raise ValueError(f"annotator {name} is registered twice")
    if not getattr(cls, "tool", None):
        raise ValueError(f"annotator {name} names the tool it runs ('funsuite' for a FunSuite rule)")
    order = list(vocab.annotators)
    for read in getattr(cls, "reads_rows", ()) or ():
        if read not in vocab.annotators or read in vocab.reconciliation_annotators:
            raise ValueError(f"annotator {name} reads the rows of {read!r}, which is no annotator that writes evidence")
        if order.index(read) >= order.index(name):
            raise ValueError(f"annotator {name} reads the rows of {read}, which runs after it in the vocabulary's order")
    for read in getattr(cls, "reads_bgc_rows", ()) or ():
        if read not in vocab.annotators or read in vocab.reconciliation_annotators:
            raise ValueError(f"annotator {name} reads the BGC rows of {read!r}, which is no annotator that writes evidence")
        if order.index(read) >= order.index(name):
            raise ValueError(f"annotator {name} reads the BGC rows of {read}, which runs after it in the vocabulary's order")
    if getattr(cls, "derives_bgc_rows", False) and getattr(cls, "bgc_rows", False):
        raise ValueError(f"annotator {name} both searches the BGCs (bgc_rows) and derives BGC rows from its gene rows (derives_bgc_rows, T480)")
    ec_fields = getattr(cls, "ec_fields", {}) or {}
    if ec_fields:
        if "enzyme" not in cls.required_tools:
            raise ValueError(f"annotator {name} carries EC numbers (ec_fields) and must require the 'enzyme' tool (T489)")
        for feature_type, places in ec_fields.items():
            if feature_type not in vocab.feature_types:
                raise ValueError(f"annotator {name} names {feature_type!r} in ec_fields, which is no feature type of the vocabulary")
            validate_places(places)
    go_terms = tuple(getattr(cls, "go_terms", ()) or ())
    if go_terms:
        if "go" not in cls.required_tools:
            raise ValueError(f"annotator {name} carries GO terms (go_terms) and must require the 'go' tool (T483)")
        for feature_type in go_terms:
            if feature_type not in vocab.feature_types:
                raise ValueError(f"annotator {name} names {feature_type!r} in go_terms, which is no feature type of the vocabulary")
    elif getattr(cls, "go_bulk_transfer", False):
        raise ValueError(f"annotator {name} sets go_bulk_transfer and names no go_terms feature type (T483)")
    ANNOTATORS[name] = cls
    return cls


def _vocabulary_order(names: Sequence[str]) -> list[str]:
    order = {name: index for index, name in enumerate(vocabulary().annotators)}
    return sorted(names, key=lambda name: order[name])


def default_annotator_names() -> list[str]:
    """The annotators a run uses when none are named: the built ones the vocabulary marks ``default`` (decision 38),
    in the vocabulary's order."""
    vocab = vocabulary()
    return [name for name in vocab.annotators if vocab.annotators[name].get("default") and name in ANNOTATORS]


def opt_in_annotator_names() -> list[str]:
    """The built annotators the vocabulary marks ``default: false``, in its order: opt-in (decision 38, following
    decision 15), run only when asked for (``funsuite bgc-annotate --<name>``, ``bgc_annotate.<name>.enabled: true``,
    a web job's ``<name>`` option) or named in an explicit list. T339's ``cupp`` is the first."""
    vocab = vocabulary()
    return [
        name
        for name in vocab.annotators
        if name in ANNOTATORS and not vocab.annotators[name].get("default") and name not in vocab.reconciliation_annotators
    ]


def with_opt_in(names: Sequence[str] | None, asked: Iterable[str]) -> list[str] | None:
    """``names`` (``None``: the defaults) with each opt-in annotator of ``asked`` added once, in the vocabulary's order;
    ``names`` unchanged (``None`` stays ``None``) when nothing is asked. A name of ``asked`` that is not a built opt-in
    annotator is a ``ValueError``."""
    wanted = [str(name).strip() for name in asked if str(name).strip()]
    if not wanted:
        return None if names is None else list(names)
    opt_in = opt_in_annotator_names()
    unknown = [name for name in wanted if name not in opt_in]
    if unknown:
        raise ValueError(f"{', '.join(unknown)} is no opt-in annotator (opt-in: {', '.join(opt_in) or 'none'})")
    chosen = default_annotator_names() if names is None else [str(name).strip() for name in names if str(name).strip()]
    chosen += [name for name in wanted if name not in chosen]
    return _vocabulary_order(chosen) if all(name in vocabulary().annotators for name in chosen) else chosen


def resolve_annotators(names: Sequence[str] | None) -> list[Annotator]:
    """The annotators named (``None``: :func:`default_annotator_names`), in the vocabulary's order.

    A name that is not a built annotator is a ``ValueError`` saying why: an annotator of the specification whose card
    has not built it yet, reconciliation, or no annotator at all. A name given twice is refused too.
    """
    chosen = default_annotator_names() if names is None else [str(name).strip() for name in names if str(name).strip()]
    if len(chosen) != len(set(chosen)):
        raise ValueError(f"an annotator is named twice: {', '.join(chosen)}")
    vocab = vocabulary()
    built = ", ".join(_vocabulary_order(list(ANNOTATORS))) or "none"
    for name in chosen:
        if name in ANNOTATORS:
            continue
        if name in vocab.reconciliation_annotators:
            raise ValueError(f"{name} is reconciliation (spec §6), not an annotator a run lists. Built annotators: {built}.")
        if name in vocab.annotators:
            card = vocab.annotators[name].get("card")
            raise ValueError(
                f"{name} is an annotator of the BGC Annotate specification that is not built yet (card {card}). "
                f"Built annotators: {built}."
            )
        raise ValueError(f"unknown annotator {name!r}. Built annotators: {built}.")
    ordered = _vocabulary_order(chosen)
    made: set[str] = set()
    for name in ordered:
        for run in ANNOTATORS[name].reads_runs:
            if run not in made:
                maker = run_maker(run)
                raise ValueError(
                    f"{name} reads the {run} run that {maker or 'no built annotator'} makes earlier in the same BGC Annotate "
                    f"run: list {maker} too" + (" (decision 41: InterProScan runs on the BGC proteins in this step)" if maker else "")
                    + "."
                )
        if ANNOTATORS[name].provides_run:
            made.add(str(ANNOTATORS[name].provides_run))
    return [ANNOTATORS[name]() for name in ordered]


def run_maker(run: str) -> str | None:
    """The built annotator that makes the run ``run`` (``Annotator.provides_run``), or ``None``."""
    return next((name for name, cls in ANNOTATORS.items() if cls.provides_run == run), None)


def rereads(annotator: Annotator) -> bool:
    """Whether ``annotator`` makes its rows again from a chunk's kept raw files (it overrides :meth:`Annotator.reread`,
    T333: ``interproscan_ingest``; T399: ``dbcan``; T492: ``kofamscan``)."""
    return type(annotator).reread is not Annotator.reread


def annotators_for_bgc_mining(bgc_mining_tools: Iterable[str], names: Sequence[str] | None = None) -> list[str]:
    """The annotators named (``None``: the defaults) whose BGC Mining input the run has: those whose
    ``reads_bgc_mining_tools`` are all in ``bgc_mining_tools``. A web job runs these (T267: ``antismash_harvest`` only
    when antiSMASH is among its BGC Mining tools; since T316 the InterProScan annotators read no BGC Mining tool's output
    and always run); a name that is not a built annotator is a ``ValueError``."""
    tools = {str(tool).strip().lower() for tool in bgc_mining_tools}
    return [
        annotator.name
        for annotator in resolve_annotators(names)
        if all(tool in tools for tool in annotator.reads_bgc_mining_tools)
    ]


def annotator_tools(names: Sequence[str] | None, input_from_step: str | None = None, host_context: str | None = None) -> list[str]:
    """The tool names the pre-flight verifies for the annotators named (``None``: the defaults), each once, in the
    order of the annotators: their required tools for this input and host context (:meth:`Annotator.required_tools_for`: ``input_from_step`` is
    ``gene_prediction`` for a Gene Prediction single-sequence input, which leaves out what an annotator reads of no asset for it, T701;
    ``host_context`` leaves out the tools of a host-gated annotator that does not run under it, T683; ``None``, the default, narrows nothing, and every
    execution path names its own: the CLI's ``--host-context``, the web job's, Snakemake's ``bgc_annotate.host_context``),
    and their optional licensed tools the user chose at setup (a tool
    the user chose must work, T668; one a pre-T668 installation holds a copy of counts as chosen)."""
    tools: list[str] = []
    for annotator in resolve_annotators(names):
        tools.extend(tool for tool in annotator.required_tools_for(input_from_step, host_context) if tool not in tools)
        tools.extend(
            tool for tool in annotator.optional_licensed_tools if tool not in tools and is_requested(tool)
        )
    return tools


def tools_left_out_for_input(names: Sequence[str] | None, input_from_step: str | None) -> list[str]:
    """The tools an annotator lists in ``required_tools`` that the pre-flight does not verify for this input (:meth:`Annotator.required_tools_for`; T701), each once and
    not counting a tool another annotator of the list still needs: the CLI and the web job say each in their pre-flight log."""
    verified = set(annotator_tools(names, input_from_step))
    left: list[str] = []
    for annotator in resolve_annotators(names):
        left.extend(tool for tool in annotator.required_tools if tool not in verified and tool not in left)
    return left


def tools_left_out_for_host(names: Sequence[str] | None, host_context: str | None, input_from_step: str | None = None) -> list[tuple[str, str]]:
    """``(tool, why)`` for each tool the pre-flight does not verify because of the host context (T683): the tools of a host-gated annotator
    (:meth:`Annotator.host_gate_note`) that the host context stops, each once and not counting a tool another annotator of the list still needs. ``why`` is the
    annotator and the reason it records itself ``not_requested`` with. The CLI, the web job and the Snakemake gate say it where they say a tool was left out for the
    input (a tool left out because of the input, T701, is :func:`tools_left_out_for_input`'s). ``host_context`` ``None`` (not told) leaves nothing out."""
    if host_context is None:
        return []
    verified = set(annotator_tools(names, input_from_step, host_context))
    found: dict[str, str] = {}
    for annotator in resolve_annotators(names):
        note = annotator.host_gate_note(host_context)
        if note is None:
            continue
        for tool in annotator.required_tools_for(input_from_step, None):
            if tool not in verified and tool not in found:
                found[tool] = f"{annotator.name} does not run: {note}"
    return list(found.items())


def unrequested_licensed_tools(names: Sequence[str] | None) -> list[str]:
    """The optional licensed tools of the annotators named (``None``: the defaults) that the user did not choose at
    setup, each once: the pre-flight reports each as "not chosen at setup" and the run goes on without it (T668,
    decision 77; it replaces decision 39's "not installed")."""
    absent: list[str] = []
    for annotator in resolve_annotators(names):
        absent.extend(
            tool for tool in annotator.optional_licensed_tools if tool not in absent and not is_requested(tool)
        )
    return absent


def proteins_fasta(proteins: Sequence[ProteinInput]) -> str:
    """``proteins`` as FASTA, each named by its sequence key (a tool's hits then name the key directly)."""
    return "".join(f">{protein.seq_key}\n{protein.translation}\n" for protein in proteins)
