"""BGC Annotate (Step 2): characterized references, DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs (T270;
spec ``docs/bgc_annotate.md`` §3, §4.1, §5, §6.2 P1, §8, §9 and §17, "The characterized-reference annotator").

The annotator ``reference_homology`` searches every protein of the consolidated BGCs (spec §1; decision 41: the BGC
proteins of every BGC Mining tool) against the four reference databases ``funsuite setup --tools refhits`` installs
(:mod:`funsuite_bgc_np.refhits_db`), one DIAMOND database per source: ``diamond blastp --ultra-sensitive --evalue
1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50`` (the card's options, verified on DIAMOND
2.2.8). Every hit is one ``ref_hit`` row (``upstream:diamond@<version>``: identity, coverages, E-value and bit score are
DIAMOND's own), whose qualifiers carry the reference's metadata as its source records it: database, name, function, EC
numbers, MIBiG accession and gene-function category, MITE reactions, ``taxon_is_fungal`` and ``experimental`` (MIBiG:
a gene function recorded with evidence; MITE: a reaction evidence code other than inference; Swiss-Prot, read per claim
since T445: a FUNCTION sentence of the category ``activity`` or a CATALYTIC ACTIVITY line with ``ECO:0000269``, where an
entry whose experiments only show cluster membership, a phenotype or a localisation, or whose EC number alone has the
evidence, is not experimental and carries ``experimental_claims`` and an ``e1_withheld`` reason instead; FunBGCs: never,
it records no per-protein evidence). Since T490 a Swiss-Prot reference also carries its EC numbers' own evidence
(``ec_evidence``, ``ec_experimental``) and its KEGG Orthology cross-references (``kegg_ko``), which no level reads: they are
for reconciliation's EC consensus and KO support (``null`` for the other sources).

Level hints (spec §5, thresholds in ``TOOL_DEFAULTS["bgc_annotate"]``, calibrated by T282): ``E1`` for a hit to an
experimental reference at identity >= 0.50 with query and target coverage >= 0.80 (an **E1 candidate**: it becomes a
gene's E1 only after reconciliation, T279, which checks class consistency and P1's P450 identity, and integrity, T277);
``E3`` at identity >= 0.30; ``E4`` below. The chunks run through the runner's per-key cache like DeepLoc's in
``localization`` (500 proteins a chunk, each with every CPU), and DIAMOND's own tables are kept in
``raw/reference_homology/<chunk>/``.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..annotation_contract import NoUsableTranslation, normalize_translation, sequence_key, vocabulary
from ..consolidation.models import AnnotationDatabase, upstream_method
from ..defaults import TOOL_DEFAULTS
from .. import ec_nomenclature as ecn
from .. import refhits_db as refdb
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    BgcInput,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)
from . import mibig_entry_similarity as entry_similarity

#: The annotator's id (spec §8) and the tool it runs.
ANNOTATOR = "reference_homology"
TOOL = "DIAMOND"
REF_HIT = "ref_hit"
#: The version of the row rules below (level hints, qualifiers): in the cache key, so a change annotates every protein
#: again.
ROWS_VERSION = "3"  # 3 (T490): the per-EC qualifiers; 2 (T445): the ``e1_withheld`` qualifier and the claim-level ``experimental``
LEVEL_NOTE = (
    "E1 is a candidate until reconciliation (T279: class consistency, the P450 identity of P1) and integrity (T277) "
    "confirm it (spec §5)"
)


#: Said wherever the MIBiG release of the reference search is recorded (T491, decision 56): the KnownClusterBlast route is another
#: reference and keeps antiSMASH's bundled data version on its own rows.
MIBIG_RELEASE_NOTE = (
    "MIBiG 5.0rc1 is a pre-release (the newest MIBiG 5 file; re-pin to 5.0 final when it is published). This is FunSuite's own "
    "reference search; the KnownClusterBlast rows (antiSMASH's bundled MIBiG data, all taxa) record their own data_version."
)


def mibig_release_record() -> dict[str, Any]:
    """The MIBiG release of the reference search, recorded apart from ``kcb_data_version`` (T491): ``refhits_mibig_release`` and
    ``refhits_mibig_release_status`` in the tool run's parameters and the annotator's summary."""
    return {
        "refhits_mibig_release": refdb.MIBIG_RELEASE,
        "refhits_mibig_release_status": "pre-release",
        "refhits_mibig_release_note": MIBIG_RELEASE_NOTE,
    }


def ref_hit_thresholds() -> dict[str, float]:
    """The level-hint thresholds of a ``ref_hit`` (spec §5): ``TOOL_DEFAULTS["bgc_annotate"]``, calibrated by T282."""
    section = TOOL_DEFAULTS["bgc_annotate"]
    return {
        "e1_min_identity": float(section["ref_hit_e1_min_identity"]),
        "e1_min_coverage": float(section["ref_hit_e1_min_coverage"]),
        "e3_min_identity": float(section["ref_hit_e3_min_identity"]),
    }


def level_hint(identity: float, q_coverage: float, t_coverage: float, experimental: bool, thresholds: Mapping[str, float]) -> str:
    """Spec §5: ``E1`` (a candidate) for an experimental reference at the E1 identity and both coverages, ``E3`` at the
    E3 identity, ``E4`` below it."""
    if experimental and identity >= thresholds["e1_min_identity"] and min(q_coverage, t_coverage) >= thresholds["e1_min_coverage"]:
        return "E1"
    if identity >= thresholds["e3_min_identity"]:
        return "E3"
    return "E4"


#: How a claim category reads in the reason a reference is not an E1 reference (T445).
CLAIM_WORDS: Mapping[str, str] = {
    "activity_hedged": "a hedged statement of an activity",
    "pathway_membership": "membership of a pathway or gene cluster",
    "phenotype": "a phenotype",
    "localisation": "its localisation",
    "other": "other statements",
}


def e1_withheld(
    meta: Mapping[str, Any], identity: float, q_coverage: float, t_coverage: float, thresholds: Mapping[str, float]
) -> str | None:
    """T445: why a hit at the E1 identity and coverages is not an E1 candidate although its reference has experimental
    evidence: the evidence is of other claims than an activity (``None`` when there is nothing to say: the reference is
    experimental, has no experimental evidence of any claim, or the hit is under the thresholds)."""
    categories = [c for c in (meta.get("experimental_claims") or ()) if c != "activity"]
    if meta.get("experimental") or not categories:
        return None
    if identity < thresholds["e1_min_identity"] or min(q_coverage, t_coverage) < thresholds["e1_min_coverage"]:
        return None
    named = [c for c in categories if c != "other"] or categories  # "other statements" says nothing where a category is named
    words = [CLAIM_WORDS.get(c, c) for c in named]
    return (
        "its Swiss-Prot entry has experimental evidence of "
        + (words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}")
        + ", not of an activity: E3 (T445)"
    )


def level_rule(thresholds: Mapping[str, float]) -> str:
    return (
        f"E1 candidate: an experimental reference at identity >= {thresholds['e1_min_identity']:g} and query and target "
        f"coverage >= {thresholds['e1_min_coverage']:g}; E3: identity >= {thresholds['e3_min_identity']:g}; E4: below it"
    )


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[REF_HIT].emitters if e.annotator == ANNOTATOR)


def _label(meta: Mapping[str, Any], ref_id: str) -> str:
    name = meta.get("name") or ref_id
    organism = meta.get("organism")
    return f"{name} ({organism})" if organism else str(name)


def hit_rows(
    hits_by_db: Mapping[str, Sequence[Mapping[str, Any]]],
    references_by_db: Mapping[str, Mapping[str, Mapping[str, Any]]],
    databases: Sequence[refdb.InstalledDatabase],
    version: str,
    thresholds: Mapping[str, float],
) -> dict[str, list[dict[str, Any]]]:
    """``ref_hit`` rows by query (sequence key or FASTA id): every DIAMOND hit, database by database in
    :data:`~funsuite_bgc_np.refhits_db.SOURCES` order, best first (bit score, then E-value, then reference id), each
    with its rank in its database and the reference's metadata."""
    method = upstream_method("diamond", version)
    evidence_class = _evidence_class()
    rule = level_rule(thresholds)
    out: dict[str, list[dict[str, Any]]] = {}
    for database in databases:
        by_query: dict[str, list[Mapping[str, Any]]] = {}
        for hit in hits_by_db.get(database.key) or []:
            by_query.setdefault(str(hit["qseqid"]), []).append(hit)
        references = references_by_db.get(database.key) or {}
        for query in sorted(by_query):
            ordered = sorted(by_query[query], key=lambda h: (-float(h["bitscore"]), float(h["evalue"]), str(h["sseqid"])))
            for rank, hit in enumerate(ordered, start=1):
                ref_id = str(hit["sseqid"])
                meta = references.get(ref_id)
                if meta is None:
                    raise ValueError(f"DIAMOND named the subject {ref_id!r}, which is not a reference of {database.key}")
                identity = round(float(hit["pident"]) / 100.0, 6)
                q_coverage = round(float(hit["qcovhsp"]) / 100.0, 6)
                t_coverage = round(float(hit["scovhsp"]) / 100.0, 6)
                level = level_hint(identity, q_coverage, t_coverage, bool(meta.get("experimental")), thresholds)
                qualifiers = {
                    **{key: meta.get(key) for key in refdb.METADATA_KEYS},
                    "rank": rank,
                    "s_start": int(hit["sstart"]),
                    "s_end": int(hit["send"]),
                    "q_length": int(hit["qlen"]),
                    "s_length": int(hit["slen"]),
                    "alignment_length": int(hit["length"]),
                    "e1_candidate": level == "E1",
                    "level_rule": rule,
                    "level_note": LEVEL_NOTE,
                }
                withheld = e1_withheld(meta, identity, q_coverage, t_coverage, thresholds)
                if withheld:
                    qualifiers["e1_withheld"] = withheld
                out.setdefault(query, []).append(
                    {
                        "tool": TOOL,
                        "tool_version": version,
                        "method": method,
                        "db_name": database.key,
                        "db_version": database.release,
                        "feature_type": REF_HIT,
                        "feature_id": f"{database.key}:{ref_id}",
                        "feature_label": _label(meta, ref_id),
                        "q_start": int(hit["qstart"]),
                        "q_end": int(hit["qend"]),
                        "score": float(hit["bitscore"]),
                        "score_kind": "bitscore",
                        "evalue": float(hit["evalue"]),
                        "identity": identity,
                        "q_coverage": q_coverage,
                        "t_coverage": t_coverage,
                        "evidence_class": evidence_class,
                        "level_hint": level,
                        "qualifiers": qualifiers,
                    }
                )
    return out


def search_rows(
    search: refdb.ReferenceSearch,
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    threads: int,
    limit: Any,
    version: str,
) -> tuple[dict[str, list[dict[str, Any]]], int, list[list[str]]]:
    """Search ``proteins`` (``(query id, sequence)``) and build their rows: ``(rows by query, hits, commands)``. The
    query FASTA is written outside ``workdir``, which keeps only DIAMOND's tables."""
    with tempfile.TemporaryDirectory() as tmp:
        query = Path(tmp) / "query.faa"
        query.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
        hits, commands = search.search(query, workdir, threads, limit)
    wanted = {name for name, _ in proteins}
    for key, found in hits.items():
        stray = sorted({str(hit["qseqid"]) for hit in found} - wanted)
        if stray:
            raise ValueError(f"DIAMOND named the query {stray[0]!r} in {key}, which this search did not ask about")
    databases = search.databases()
    references = {db.key: search.references(db.key, {str(hit["sseqid"]) for hit in hits.get(db.key) or []}) for db in databases}
    rows = hit_rows(hits, references, databases, version, ref_hit_thresholds())
    return rows, sum(len(found) for found in hits.values()), commands


@register_annotator
class ReferenceHomology(Annotator):
    """``reference_homology`` (T270, spec §8 and §17): DIAMOND against the four characterized-reference databases."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (refdb.TOOL, ecn.TOOL)  # DIAMOND (funsuite-mibig-blast) and the databases of funsuite setup --tools refhits; the ENZYME release that checks the references' ECs
    ec_fields = {"ref_hit": ("qualifiers.ec",)}  # T489: the reference's EC numbers as its source records them, checked against ENZYME by the runner
    chunk_size = 500
    cpus_per_chunk = None
    #: T480: the BGC rows ``mibig_entry_similarity`` are a function of this annotator's own ``ref_hit`` rows and the scope: the
    #: runner makes them again on every run (never cached), so they can never be older than the rows they are made from.
    derives_bgc_rows = True
    #: The search (a test replaces it) and whether it reads the benchmark databases (benchmark mode, spec §5 rule 5;
    #: T282 drives it, the step itself never sets it).
    search_class = refdb.ReferenceSearch
    benchmark = False

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._search: refdb.ReferenceSearch | None = None
        self._version = ""
        self._seconds = 0.0
        self._searched = 0
        self._hits = 0
        self._entry_summary: dict[str, Any] | None = None

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        search = self.search_class(benchmark=self.benchmark)
        version = search.version(context.limit)
        databases = search.databases()
        manifest = search.manifest
        with self._lock:
            self._search, self._version = search, version
            self._seconds, self._searched, self._hits = 0.0, 0, 0
        thresholds = ref_hit_thresholds()
        records = tuple(
            AnnotationDatabase(
                name=f"{db.key}{refdb.BENCHMARK_SUFFIX}" if self.benchmark else db.key,
                version=db.release,
                sha256=db.fasta_sha256,
                version_source="pinned",
            )
            for db in databases
        )
        context.log(
            f"{ANNOTATOR}: DIAMOND {version} against "
            + ", ".join(f"{db.title} {db.release} ({db.entries} proteins)" for db in databases)
            + (" [benchmark databases]" if self.benchmark else "")
        )
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=records,
            parameters={
                "diamond_options": list(refdb.SEARCH_OPTIONS),
                "databases": {
                    db.key: {"release": db.release, "fasta_sha256": db.fasta_sha256, "refs_sha256": db.refs_sha256, "entries": db.entries}
                    for db in databases
                },
                "benchmark": self.benchmark,
                "builder_version": manifest.get("builder_version"),
                "taxon_scope": {db.key: manifest["databases"][db.key].get("taxon_scope") for db in databases},
                **mibig_release_record(),
                "thresholds": thresholds,
                "rows_version": ROWS_VERSION,
            },
            command=tuple(
                refdb.blastp_command(
                    "diamond",
                    Path("<refhits>/<db>.dmnd"),
                    Path("<query>.faa"),
                    Path("<chunk>/diamond_<db>.tsv"),
                    Path("<tmpdir>"),
                    context.cpus,
                )
            ),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            search, version = self._search, self._version
        assert search is not None, "annotate() before describe()"
        if not proteins:
            return {}
        started = time.monotonic()
        rows, hits, _commands = search_rows(
            search, [(p.seq_key, p.translation) for p in proteins], workdir, context.cpus, context.limit, version
        )
        elapsed = time.monotonic() - started
        with self._lock:
            self._seconds += elapsed
            self._searched += len(proteins)
            self._hits += hits
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def derive_bgc_rows(
        self, rows: Mapping[str, Sequence[Mapping[str, Any]]], bgcs: Sequence[BgcInput], context: AnnotatorContext
    ) -> RowsBySubject:
        """T480: each BGC's similarity to the fungal entries of MIBiG 5.0rc1, from the ``ref_hit`` rows of the ``mibig`` database
        (:mod:`~funsuite_bgc_np.bgc_annotate.mibig_entry_similarity`; no search). Benchmark mode (the gold set's leakage proteins
        are out of the databases) writes none: a BGC-level similarity over references with proteins removed is no similarity."""
        if self.benchmark:
            self._entry_summary = {
                "derived": False,
                "reason": "benchmark mode searches the databases without the gold set's leakage proteins and their neighbours: no BGC-level similarity is made from it",
            }
            return {}
        derived, summary = entry_similarity.derive_rows(
            bgcs, context.proteins, rows, entry_similarity.reference_gene_counts(), entry_similarity.EntryRule.from_defaults()
        )
        self._entry_summary = {"derived": True, **summary}
        return derived

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            seconds, searched, hits, search = self._seconds, self._searched, self._hits, self._search
        assert search is not None, "finish() before describe()"
        databases = search.databases()
        summary = summarize(rows, context.proteins, databases, self.benchmark)
        # T490: the taxonomic scope each database was built for (the manifest's record), as the run read it.
        summary["taxon_scope"] = {db.key: search.manifest["databases"][db.key].get("taxon_scope") for db in databases}
        summary.update(mibig_release_record())
        if self._entry_summary is not None:
            summary["mibig_entry_similarity"] = self._entry_summary
        summary["diamond"] = {
            "version": self._version,
            "options": list(refdb.SEARCH_OPTIONS),
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "hits_now": hits,
            "wall_time_s": round(seconds, 3),
        }
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} ref_hit row(s) on {summary['genes_with_hit']} gene(s); "
            f"{summary['genes_with_experimental_hit']} with an experimental reference, {summary['genes_with_e1_candidate']} "
            f"with an E1 candidate ({summary['genes_with_e1_withheld']} more with an E1 hit withheld: experiments that are not of an activity)"
        )
        entry = self._entry_summary
        if entry and entry.get("derived"):
            floor = entry["floor"]
            context.log(
                f"{ANNOTATOR}: {entry['rows']} mibig_entry_similarity row(s) for {entry['bgcs_with_a_row']} BGC(s); {floor['rows_left_out']} more "
                f"left out because fewer than {floor['mibig_entry_min_matched_genes']} genes of the BGC are matched one to one to the entry's genes"
            )
        return replace(description, summary=summary)


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    databases: Sequence[refdb.InstalledDatabase],
    benchmark: bool,
) -> dict[str, Any]:
    """``metadata.annotator_summaries.reference_homology``: per database the rows and the genes with a hit, the genes
    with a hit to an experimental reference and with an E1 candidate, the genes whose only E1 candidates were withheld
    because the reference's experiments are not of an activity (T445), the level hints and the rows."""
    per_db: dict[str, dict[str, Any]] = {
        db.key: {"title": db.title, "release": db.release, "entries": db.entries, "gene_rows": 0, "genes": set(), "experimental_genes": set()}
        for db in databases
    }
    genes: set[str] = set()
    experimental: set[str] = set()
    e1: set[str] = set()
    withheld: set[str] = set()
    fungal: set[str] = set()
    levels: dict[str, int] = {}
    gene_rows = 0
    for key, protein_rows in rows.items():
        tags = proteins[key].locus_tags if key in proteins else ()
        for row in protein_rows:
            qualifiers = row.get("qualifiers") or {}
            entry = per_db[row["db_name"]]
            entry["gene_rows"] += len(tags)
            entry["genes"].update(tags)
            gene_rows += len(tags)
            genes.update(tags)
            levels[row["level_hint"]] = levels.get(row["level_hint"], 0) + len(tags)
            if qualifiers.get("experimental"):
                experimental.update(tags)
                entry["experimental_genes"].update(tags)
            if qualifiers.get("taxon_is_fungal") is True:
                fungal.update(tags)
            if row["level_hint"] == "E1":
                e1.update(tags)
            if qualifiers.get("e1_withheld"):
                withheld.update(tags)
    return {
        "benchmark": benchmark,
        "databases": {
            key: {
                "title": entry["title"],
                "release": entry["release"],
                "entries": entry["entries"],
                "gene_rows": entry["gene_rows"],
                "genes_with_hit": len(entry["genes"]),
                "genes_with_experimental_hit": len(entry["experimental_genes"]),
            }
            for key, entry in per_db.items()
        },
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_hit": len(genes),
        "genes_with_fungal_hit": len(fungal),
        "genes_with_experimental_hit": len(experimental),
        "genes_with_e1_candidate": len(e1),
        "e1_candidate_genes": sorted(e1),
        "genes_with_e1_withheld": len(withheld - e1),
        "e1_withheld_genes": sorted(withheld - e1),
        "level_hints": dict(sorted(levels.items())),
        "thresholds": ref_hit_thresholds(),
        "rows": {"gene_rows": gene_rows, "genes": len(genes)},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite refhits`)

#: The table `funsuite refhits` writes: one line per hit, the query first.
STANDALONE_TABLE = "refhits.tsv"
STANDALONE_RECORD = "refhits.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "database",
    "release",
    "reference_id",
    "rank",
    "identity",
    "q_coverage",
    "t_coverage",
    "evalue",
    "bitscore",
    "q_start",
    "q_end",
    "level_hint",
    "e1_candidate",
    "experimental",
    "experimental_claims",
    "e1_withheld",
    "taxon_is_fungal",
    "name",
    "function",
    "ec",
    "ec_experimental",
    "organism",
    "mibig_accession",
    "mibig_category",
    "mite_accession",
    "mite_reaction",
)


def read_query_fasta(path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """The proteins of a FASTA as ``(id, normalized sequence)`` (the id is the header's first word), and why any was
    skipped (spec §1.5: a protein with no usable sequence is searched by nothing). A repeated id is a ``ValueError``."""
    proteins: list[tuple[str, str]] = []
    skipped: list[str] = []
    seen: set[str] = set()
    with Path(path).open(encoding="utf-8") as handle:
        for header, sequence in refdb._read_fasta(handle):
            words = header.split()
            if not words:
                raise ValueError(f"{path}: a FASTA record has no identifier")
            name = words[0]
            if name in seen:
                raise ValueError(f"{path}: the identifier {name} is used twice")
            seen.add(name)
            try:
                sequence_key(sequence)
            except NoUsableTranslation as exc:
                skipped.append(f"{name}: {exc}")
                continue
            proteins.append((name, normalize_translation(sequence)))
    if not proteins:
        raise ValueError(f"{path} holds no protein to search")
    return proteins, skipped


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        if not value:
            return ""
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return ";".join(value)
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return str(value).replace("\t", " ").replace("\n", " ")


def run_refhits(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    benchmark: bool = False,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    search: refdb.ReferenceSearch | None = None,
) -> dict[str, Any]:
    """``funsuite refhits``: search ``proteins`` against the four databases (``benchmark``: their benchmark copies) and
    write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and DIAMOND's tables (``raw/``) in ``out_dir``. The
    rows and level hints are the annotator's. ``identities`` maps a query (a sequence key) to its locus tags and BGC
    ids, for a sample's BGC proteins. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir()
    search = search or refdb.ReferenceSearch(benchmark=benchmark)
    version = search.version(limit)
    started = time.monotonic()
    rows, hits, commands = search_rows(search, list(proteins), raw, threads, limit, version)
    seconds = round(time.monotonic() - started, 3)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    levels: dict[str, int] = {}
    for query, _sequence in proteins:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        for row in rows.get(query, []):
            qualifiers = row["qualifiers"]
            levels[row["level_hint"]] = levels.get(row["level_hint"], 0) + 1
            values = {
                "query": query,
                "locus_tags": list(tags),
                "bgc_ids": list(bgcs),
                "database": row["db_name"],
                "release": row["db_version"],
                "reference_id": qualifiers["reference_id"],
                "rank": qualifiers["rank"],
                "identity": row["identity"],
                "q_coverage": row["q_coverage"],
                "t_coverage": row["t_coverage"],
                "evalue": row["evalue"],
                "bitscore": row["score"],
                "q_start": row["q_start"],
                "q_end": row["q_end"],
                "level_hint": row["level_hint"],
                "e1_candidate": qualifiers["e1_candidate"],
                "e1_withheld": qualifiers.get("e1_withheld"),
                **{key: qualifiers.get(key) for key in STANDALONE_COLUMNS if key in refdb.METADATA_KEYS},
            }
            lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    databases = search.databases()
    record = {
        "tool": TOOL,
        "tool_version": version,
        "method": upstream_method("diamond", version),
        "benchmark": benchmark,
        "options": list(refdb.SEARCH_OPTIONS),
        "commands": commands,
        "databases": [
            {"name": db.key, "title": db.title, "release": db.release, "entries": db.entries, "fasta_sha256": db.fasta_sha256}
            for db in databases
        ],
        "thresholds": ref_hit_thresholds(),
        "queries": len(proteins),
        "queries_with_hit": sum(1 for query, _ in proteins if rows.get(query)),
        "hits": hits,
        "level_hints": dict(sorted(levels.items())),
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
