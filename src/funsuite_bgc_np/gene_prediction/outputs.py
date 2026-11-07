"""The files Gene Prediction writes for the genes it kept (T551, ``docs/gene_prediction.md`` §6): the annotated GenBank, the GFF3, the proteins and the
gate's rejections. BGC Mining reads the GenBank (or the input FASTA and this GFF3); both routes give the same genes (the identity round trip,
``tests/test_gene_prediction_identity_roundtrip.py``).

Decision 34: the identity of a gene is its locus tag, its coordinates, its gene model and its translation, and Gene Prediction writes nothing else of it.
No ``/note``, ``/product``, ``/gene``, ``/function``, ``/EC_number``, ``/db_xref`` or ``Name``: functional annotation is BGC Annotate's.
``/inference`` (and the GFF3 ``inference`` attribute of the ``CDS``) names the predictor, as INSDC asks for a prediction; the identity cut
of the input readers drops it, as designed. A kept model is never ``/pseudo``, and every ``/translation`` is the protein
:func:`~funsuite_bgc_np.consolidation.genome_io.derive_cds_translation` derives from the location, ``/codon_start`` and ``/transl_table`` (a
test reads each one back and compares).

**The GenBank** is the input record read back and written with the genes added: its ``LOCUS`` / ``VERSION``, ``source`` feature, other
features, structured comment and sequence are the input's. For a FASTA input the record is made from the FASTA alone (id, description and
sequence; molecule type DNA, linear); nothing is taken from the header. Each gene is a ``gene``, an ``mRNA`` and a ``CDS`` feature with the
same ``/locus_tag``; the ``mRNA`` has the CDS's location (no UTR is predicted). A model cut by the end of the sequence has ``<`` / ``>`` on
its locations and ``/codon_start`` 1, 2 or 3.

**The GFF3** has a ``gene``, an ``mRNA`` and one ``CDS`` line per segment with one ``ID`` for all the lines of a protein (T409), a
``locus_tag`` on every line, ``phase`` in transcript order and no ``Name`` on the ``mRNA`` or the ``CDS`` (T402). A partial model has
``partial=true`` and NCBI's ``start_range=.,<start>`` / ``end_range=<end>,.`` on the genomic side that is cut. Values are percent-encoded
(:func:`~funsuite_bgc_np.consolidation.genome_io.gff3_attribute_value`).

Every conversion of a 1-based inclusive coordinate to Biopython's is in ``consolidation.genome_io`` (:func:`segments_location`).
"""

from __future__ import annotations

import csv
import hashlib
import re
import shutil
import warnings
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from Bio import BiopythonWarning, SeqIO
from Bio.SeqFeature import SeqFeature
from Bio.SeqRecord import SeqRecord

from ..consolidation.genome_io import gff3_attribute_value, segments_location
from ..consolidation.models import CurationRecord, RejectedModel, UnsupportedCandidate
from ..genbank_writer import write_genbank as write_genbank_records
from .gate import GateModel, implied_phases
from .host_models import HOST_TOOL
from .input_guard import GuardResult

#: GFF3 column 2 of every line Gene Prediction writes.
GFF3_SOURCE = "FunSuite-GenePrediction"
#: The INSDC ``/inference`` type of a model a predictor proposed from the sequence alone.
INFERENCE_AB_INITIO = "ab initio prediction"
#: The INSDC ``/inference`` types of a host-genome model (T565): a model transferred from the host sequence's annotation, and the type for a model whose origin is a file the user gave.
INFERENCE_SIMILAR_DNA = "similar to DNA sequence"
INFERENCE_NO_DETAILS = "non-experimental evidence, no additional details recorded"
#: The INSDC ``/inference`` type of a model projected from the protein of a related species (T566): ``similar to AA sequence:<database>:<protein>``.
INFERENCE_SIMILAR_AA = "similar to AA sequence"
#: The tool id a projected model carries (``related_species.PROJECTED_TOOL``; named here so that writing the files does not import the projection).
PROJECTED_TOOL = "homology_projected"
#: The tool id of a repaired projection (T570): a miniprot alignment of a family reference or evidence protein, extended in frame to a start and a stop codon.
REPAIRED_TOOL = "repaired_projection"
#: The width of a FASTA line in ``<sample>.faa``.
PROTEIN_LINE_WIDTH = 60
#: The columns of ``rejected_models.tsv``, in order (spec §6).
REJECTED_COLUMNS = ("tool", "candidate_id", "start", "end", "strand", "rule", "value", "reason")
#: The columns of ``unsupported_candidates.tsv``, in order (spec §6, T559): a model that passed the intact-model gate and was not kept, the kept model it lost to, and why.
UNSUPPORTED_COLUMNS = ("tool", "candidate_id", "start", "end", "strand", "overlaps_locus_tag", "reason")

TaggedModel = tuple[str, GateModel]


#: The file of the candidates the rescue did not keep (T559); written by the combining strategies only.
UNSUPPORTED_FILE = "unsupported_candidates.tsv"
#: The file of the host models the protein evidence outweighed (T565): possible host annotation errors; written only when there is one.
HOST_CONFLICTS_FILE = "host_model_conflicts.tsv"
#: The columns of ``host_model_conflicts.tsv``: the kept prediction's locus tag, the host model's identifiers in its annotation, both structures on the input and the intact-alignment counts.
HOST_CONFLICT_COLUMNS = (
    "locus_tag", "host_source", "host_locus_tag", "host_protein_id", "host_accession", "host_start", "host_end", "start", "end", "strand",
    "host_structure", "prediction_tool", "prediction_candidate_id", "prediction_structure", "host_alignments", "prediction_alignments", "reason",
)  # fmt: skip


def output_files(output_dir: Path, sample_id: str) -> dict[str, Path]:
    """The files of the step by role, in ``output_dir``: ``genbank``, ``gff3``, ``proteins``, ``rejected``, ``unsupported`` (T559), ``host_conflicts`` (T565) and ``report``."""
    return {
        "genbank": output_dir / f"{sample_id}.gbk",
        "gff3": output_dir / f"{sample_id}.gff3",
        "proteins": output_dir / f"{sample_id}.faa",
        "rejected": output_dir / "rejected_models.tsv",
        "unsupported": output_dir / UNSUPPORTED_FILE,
        "host_conflicts": output_dir / HOST_CONFLICTS_FILE,
        "report": output_dir / "gene_prediction.json",
    }


#: The host-model files of a run (T564): the defects table beside the report and the directory of the lifted models and the placement.
HOST_DEFECTS_FILE = "host_model_defects.tsv"
HOST_DIR = "host_models"


#: starfish's run directory and its family-loci table (T569): the single-genome run BGC Mining reads when it skips starfish, and the evidence table.
STARFISH_DIR = "starfish"
STARFISH_LOCI_FILE = "evidence/starfish_family_loci.tsv"
#: The Pfam domain scan's files (T567): every included domain, then the loci made of them once the genes are final (``domain_loci.tsv`` / ``domain_loci.gff3``).
PFAM_HITS_FILE = "evidence/pfam_domain_hits.tsv"
PFAM_LOCI_TSV_FILE = "evidence/domain_loci.tsv"
PFAM_LOCI_GFF3_FILE = "evidence/domain_loci.gff3"
#: The family-domain choice's table (T570): one row for each site where candidates competed, with the candidates and the coverage.
FAMILY_LOCI_FILE = "evidence/family_loci.tsv"
#: The Starship components table (T628): made by every run that has a gene file and a starfish or Pfam answer, removed first with the other outputs.
STARSHIP_COMPONENTS_FILE = "evidence/starship_components.tsv"


def remove_previous_outputs(
    output_dir: Path, sample_id: str, *, keep_host_files: bool = False, keep_starfish_files: bool = False, keep_pfam_files: bool = False, keep_family_files: bool = False
) -> None:
    """Remove the files an earlier run left (:func:`output_files`), so a run that fails leaves none that could be read as its own.

    The host-model files (:data:`HOST_DEFECTS_FILE`, :data:`HOST_DIR`, T564) of an earlier run go too, unless ``keep_host_files``: the run that
    calls this made its own just before it. So do starfish's run directory and family-loci table (T569), unless ``keep_starfish_files``: a run that
    does not ask for starfish must not leave an earlier run's, which a later BGC Mining would be offered. The Pfam scan's evidence files (T567) go too, unless ``keep_pfam_files``."""
    for path in output_files(output_dir, sample_id).values():
        path.unlink(missing_ok=True)
    (output_dir / STARSHIP_COMPONENTS_FILE).unlink(missing_ok=True)
    if not keep_host_files:
        (output_dir / HOST_DEFECTS_FILE).unlink(missing_ok=True)
        shutil.rmtree(output_dir / HOST_DIR, ignore_errors=True)
    if not keep_starfish_files:
        shutil.rmtree(output_dir / STARFISH_DIR, ignore_errors=True)
        (output_dir / STARFISH_LOCI_FILE).unlink(missing_ok=True)
    if not keep_pfam_files:
        for name in (PFAM_HITS_FILE, PFAM_LOCI_TSV_FILE, PFAM_LOCI_GFF3_FILE):
            (output_dir / name).unlink(missing_ok=True)
    if not keep_family_files:
        (output_dir / FAMILY_LOCI_FILE).unlink(missing_ok=True)
        shutil.rmtree(output_dir / "evidence" / "family_repair", ignore_errors=True)
        shutil.rmtree(output_dir / "raw" / "family_repair", ignore_errors=True)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------------------------
# The records
# ---------------------------------------------------------------------------------------------


def _version_of(method: str) -> str:
    """``1.3.2`` from ``upstream:geneml@1.3.2`` (``unknown`` for a method that names no version)."""
    return method.rsplit("@", 1)[1] if "@" in method else "unknown"


def inference_value(model: GateModel, labels: Mapping[str, str]) -> str:
    """The INSDC ``/inference`` of a model: ``ab initio prediction:geneML:1.3.2``, the predictor's label (else its id) and version. A model projected from a related species' protein (T566) is ``similar to AA sequence:<RefSeq|INSD|OrthoDB>:<protein>``. A host-genome model (T565) is not a prediction: it is
    ``similar to DNA sequence:INSD:<host accession>`` (``RefSeq`` for a RefSeq accession) where the host sequence is known (a model lifted from NCBI's annotation), else ``non-experimental evidence, no additional details recorded``."""
    candidate = model.candidate
    if candidate.tool == HOST_TOOL:
        accession = str(candidate.attributes.get("host_accession") or "")
        database = "RefSeq" if re.match(r"^[A-Z]{2}_", accession) else "INSD"  # a RefSeq accession (NW_019208946.1) is named so, a GenBank one is an INSDC accession
        return f"{INFERENCE_SIMILAR_DNA}:{database}:{accession}" if accession else INFERENCE_NO_DETAILS
    if candidate.tool in (PROJECTED_TOOL, REPAIRED_TOOL):
        protein = str(candidate.attributes.get("protein") or "")
        if not protein:
            return INFERENCE_NO_DETAILS
        # NCBI's own protein accessions are INSDC (a RefSeq one, XP_ / NP_ / WP_ / YP_, is RefSeq's); an OrthoDB id is OrthoDB's own (not an INSDC database, said in the specification);
        # a repaired projection's protein is a starfish family reference ("starfish") or an evidence protein of the OrthoDB light set ("OrthoDB")
        source = candidate.attributes.get("source")
        if source in ("orthodb", "evidence"):
            database = "OrthoDB"
        elif source == "starfish":
            database = "starfish"
        else:
            database = "RefSeq" if re.match(r"^[A-Z]{2}_", protein) else "INSD"
        return f"{INFERENCE_SIMILAR_AA}:{database}:{protein}"
    return f"{INFERENCE_AB_INITIO}:{labels.get(candidate.tool, candidate.tool)}:{_version_of(candidate.method)}"


def _partial_sides(model: GateModel) -> tuple[bool, bool]:
    """``(partial_low, partial_high)``: which genomic end of the model is cut by the sequence's end (the 5' end is the low coordinate on ``+``)."""
    if model.strand == 1:
        return model.partial_5, model.partial_3
    return model.partial_3, model.partial_5


def gene_features(tag: str, model: GateModel, *, labels: Mapping[str, str], transl_table: int) -> list[SeqFeature]:
    """The ``gene``, ``mRNA`` and ``CDS`` features of one kept model: nothing but identity, the translation and the prediction's provenance."""
    low, high = _partial_sides(model)
    cds_location = segments_location(model.segments, model.strand, partial_low=low, partial_high=high)
    gene_location = segments_location([(model.start, model.end)], model.strand, partial_low=low, partial_high=high)
    return [
        SeqFeature(gene_location, type="gene", qualifiers={"locus_tag": [tag]}),
        SeqFeature(cds_location, type="mRNA", qualifiers={"locus_tag": [tag]}),
        SeqFeature(
            cds_location,
            type="CDS",
            qualifiers={
                "locus_tag": [tag],
                "codon_start": [str(model.codon_start)],
                "transl_table": [str(transl_table)],
                "inference": [inference_value(model, labels)],
                "translation": [model.protein],
            },
        ),
    ]


def input_record(guard: GuardResult) -> SeqRecord:
    """The input record as Biopython reads it (a GenBank file whole, a FASTA record with nothing taken from its header but the id and the text after it)."""
    if not guard.accepted or guard.sequence_file is None or guard.file_format is None:
        raise ValueError("only an input the guard accepted is written back with genes")
    record = SeqIO.read(str(guard.sequence_file), guard.file_format)
    if guard.file_format == "fasta":
        record.description = record.description.removeprefix(record.id).strip()
        record.name = record.id
        record.annotations["topology"] = "linear"
    record.annotations["molecule_type"] = record.annotations.get("molecule_type") or "DNA"
    return record


def write_genbank(
    guard: GuardResult, tagged: Sequence[TaggedModel], path: Path, *, labels: Mapping[str, str], transl_table: int, domains: Sequence[Any] = ()
) -> Path:
    """Write ``<sample>.gbk``: the input record with the genes of ``tagged`` (module docstring). ``domains`` are the uncurated domains of starfish's families (T570), each a ``misc_feature``
    (:func:`~funsuite_bgc_np.gene_prediction.family_loci.genbank_feature`): never a gene. Returns ``path``."""
    record = input_record(guard)
    for tag, model in tagged:
        record.features.extend(gene_features(tag, model, labels=labels, transl_table=transl_table))
    if domains:
        from .family_loci import genbank_feature

        record.features.extend(genbank_feature(item) for item in domains)
    path.parent.mkdir(parents=True, exist_ok=True)
    with warnings.catch_warnings():
        # A record id longer than 16 characters widens the LOCUS line (the 2018 GenBank standard allows an identifier of any length): the name stays
        # the id, so LOCUS and VERSION agree for every tool of BGC Mining (docs/bgc_mining.md §4.1.1). Biopython says so with a warning; it is expected.
        warnings.filterwarnings("ignore", message="Increasing length of locus line", category=BiopythonWarning)
        write_genbank_records([record], path)
    return path


# ---------------------------------------------------------------------------------------------
# GFF3, proteins, rejections
# ---------------------------------------------------------------------------------------------


def _partial_attributes(model: GateModel) -> list[str]:
    """NCBI's attributes for a feature cut by the sequence's end: ``partial=true`` and ``start_range=.,N`` / ``end_range=N,.`` on the genomic side that is cut."""
    low, high = _partial_sides(model)
    attributes = []
    if low or high:
        attributes.append("partial=true")
    if low:
        attributes.append(f"start_range=.,{model.start}")
    if high:
        attributes.append(f"end_range={model.end},.")
    return attributes


def gff3_lines(tag: str, model: GateModel, record_id: str, *, labels: Mapping[str, str], notes: Mapping[str, str] | None = None) -> list[str]:
    """The GFF3 lines of one kept model (module docstring): ``gene``, ``mRNA``, then one ``CDS`` line for each segment, ascending. ``notes`` are the provenance attributes of a curated model
    (T565: ``curation`` and ``host_source``), written on every line after ``locus_tag``."""
    seqid = gff3_attribute_value(record_id)
    strand = "+" if model.strand == 1 else "-"
    mrna_id, cds_id = f"{tag}_mRNA", f"{tag}_CDS"
    escaped_tag = gff3_attribute_value(tag)
    provenance = [f"{name}={gff3_attribute_value(value)}" for name, value in (notes or {}).items()]
    partial = _partial_attributes(model)

    def row(feature: str, start: int, end: int, phase: str, attributes: list[str]) -> str:
        return "\t".join([seqid, GFF3_SOURCE, feature, str(start), str(end), ".", strand, phase, ";".join(attributes)])

    lines = [
        row("gene", model.start, model.end, ".", [f"ID={escaped_tag}", f"locus_tag={escaped_tag}", *provenance, *partial]),
        row(
            "mRNA", model.start, model.end, ".",
            [f"ID={gff3_attribute_value(mrna_id)}", f"Parent={escaped_tag}", f"locus_tag={escaped_tag}", *provenance, *partial],
        ),
    ]
    transcript_order = list(model.segments) if model.strand == 1 else list(reversed(model.segments))
    phases = implied_phases([end - start + 1 for start, end in transcript_order], model.codon_start - 1)
    phase_of = dict(zip(transcript_order, phases, strict=True))
    inference = gff3_attribute_value(inference_value(model, labels))
    for start, end in model.segments:
        lines.append(
            row(
                "CDS", start, end, str(phase_of[(start, end)]),
                [
                    f"ID={gff3_attribute_value(cds_id)}",
                    f"Parent={gff3_attribute_value(mrna_id)}",
                    f"locus_tag={escaped_tag}",
                    f"inference={inference}",
                    *provenance,
                    *partial,
                ],
            )
        )
    return lines


def write_gff3(
    guard: GuardResult,
    tagged: Sequence[TaggedModel],
    path: Path,
    *,
    labels: Mapping[str, str],
    notes: Mapping[str, Mapping[str, str]] | None = None,
    domains: Sequence[Any] = (),
) -> Path:
    """Write ``<sample>.gff3`` (module docstring). ``notes`` are the ``curation``, ``host_source`` and family-choice attributes (T570: ``family``, ``family_domain_coverage``, ``choice``) of a model, by
    locus tag; ``domains`` the uncurated domains (T570), each a ``protein_hmm_match`` line with ``status=uncurated``. Returns ``path``."""
    record_id = guard.record_id or ""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write("##gff-version 3\n")
        handle.write(f"##sequence-region {gff3_attribute_value(record_id)} 1 {guard.length}\n")
        for tag, model in tagged:
            for line in gff3_lines(tag, model, record_id, labels=labels, notes=(notes or {}).get(tag)):
                handle.write(line + "\n")
        if domains:
            from .family_loci import gff3_feature_lines

            for line in gff3_feature_lines(domains, record_id):
                handle.write(line + "\n")
    return path


def protein_fasta(tag: str, model: GateModel) -> str:
    """One FASTA record of ``<sample>.faa``: the header is the locus tag and the FunSuite sequence key, the sequence the protein without a stop."""
    body = "\n".join(model.protein[i : i + PROTEIN_LINE_WIDTH] for i in range(0, len(model.protein), PROTEIN_LINE_WIDTH))
    return f">{tag} seq_key={model.protein_key}\n{body}\n"


def write_proteins(tagged: Sequence[TaggedModel], path: Path) -> Path:
    """Write ``<sample>.faa``: every kept protein, with FunSuite's sequence key in its header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(protein_fasta(tag, model) for tag, model in tagged), encoding="utf-8")
    return path


def write_rejected(rejected: Sequence[RejectedModel], path: Path) -> Path:
    """Write ``rejected_models.tsv`` (:data:`REJECTED_COLUMNS`): one row for each candidate the gate rejected, with the rule and the value."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(REJECTED_COLUMNS)
        for item in rejected:
            writer.writerow(
                [item.tool, item.candidate_id or "", item.start, item.end, "+" if item.strand == 1 else "-", item.rule, item.value or "", item.reason]
            )
    return path


def write_unsupported(items: Sequence[UnsupportedCandidate], path: Path) -> Path:
    """Write ``unsupported_candidates.tsv`` (:data:`UNSUPPORTED_COLUMNS`): one row for each candidate that passed the gate and was not kept. The header is written even when there is none."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(UNSUPPORTED_COLUMNS)
        for item in items:
            writer.writerow([item.tool, item.candidate_id or "", item.start, item.end, "+" if item.strand == 1 else "-", item.overlaps_locus_tag or "", item.reason])
    return path


def write_host_conflicts(records: Sequence[CurationRecord], path: Path) -> Path:
    """Write ``host_model_conflicts.tsv`` (:data:`HOST_CONFLICT_COLUMNS`): one row for each host model the protein evidence outweighed, with the prediction that stays, both structures and the
    intact-alignment counts (T565). Written only when there is a conflict: the caller passes the ``host_model_conflict`` records."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def cell(value: object) -> object:
        return "" if value is None else value

    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(HOST_CONFLICT_COLUMNS)
        for item in records:
            writer.writerow(
                [
                    cell(item.locus_tag), cell(item.host_source), cell(item.host_locus_tag), cell(item.host_protein_id), cell(item.host_accession), cell(item.host_start), cell(item.host_end),
                    item.start, item.end, "+" if item.strand == 1 else "-", cell(item.host_structure), cell(item.prediction_tool), cell(item.prediction_candidate_id),
                    cell(item.prediction_structure), cell(item.host_alignments), cell(item.prediction_alignments), cell(item.reason),
                ]
            )  # fmt: skip
    return path
