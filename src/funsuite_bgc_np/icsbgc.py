"""Promoter-motif-based pipeline for isocyanide synthase (ICS) BGCs.

Based on Fungal_ICSBGCs (Nicholas et al., Nucleic Acids Research, 2023, DOI: 10.1093/nar/gkad513).
Isocyanide synthases represent a chemically distinct natural product family whose core catalytic
enzyme contains the PF05141 domain (DIT1_PvcA / isocyanide synthase). Because antiSMASH does not
detect isocyanide synthases as a core rule, this purpose-built pipeline identifies ICS anchor genes
and predicts cluster boundaries using promoter motifs and syntenic gene architectures.

Mandatory Rule:
All downloads and configurations must occur during installation and NOT during initialization.
At runtime/initialization, only pre-flight verification is performed; zero downloads occur.
"""

from __future__ import annotations

import csv
import gzip
import importlib.util
import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, registry, resolve_tool_output_dir
from .reporting import PipelineReporter

# Standard constants
PF05141_ACCESSION = "PF05141"
DEFAULT_EVALUE_THRESHOLD = 1e-4
DEFAULT_PROMOTER_UPSTREAM = 1000
DEFAULT_PROMOTER_DOWNSTREAM = 50
DEFAULT_FLANKING_GENES = 10
DEFAULT_MAX_GAP_LENGTH = 2


def icsbgc_assets_dir() -> Path:
    """Directory where managed assets (PF05141.hmm, indices) are stored."""
    override = os.environ.get("FUNSUITE_ICSBGC_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "icsbgc"


def check_icsbgc_assets() -> bool:
    """Check whether required assets (PF05141.hmm, pfam_biosynthetic.txt) are present on disk."""
    assets = icsbgc_assets_dir()
    hmm_file = assets / "PF05141.hmm"
    biosyn_file = assets / "pfam_biosynthetic.txt"

    pkg_biosyn = get_packaged_biosynthetic_file()

    has_hmm = hmm_file.is_file() and hmm_file.stat().st_size > 0
    has_biosyn = (biosyn_file.is_file() and biosyn_file.stat().st_size > 0) or (
        pkg_biosyn is not None
        and pkg_biosyn.is_file()
        and pkg_biosyn.stat().st_size > 0
    )
    return has_hmm and has_biosyn


def get_packaged_biosynthetic_file() -> Path | None:
    """Locate the packaged pfam_biosynthetic.txt file if present."""
    try:
        data_path = Path(__file__).parent / "data" / "pfam_biosynthetic.txt"
        if data_path.is_file() and data_path.stat().st_size > 0:
            return data_path
    except (OSError, ValueError):
        return None
    return None


def verify_icsbgc_dependencies() -> list[str]:
    """Inspect environment for required Python modules and asset files.

    Returns a list of error strings; empty if fully satisfied.
    """
    missing: list[str] = []
    required_modules = {
        "pyhmmer": "pyhmmer",
        "Bio": "biopython",
        "pandas": "pandas",
        "numpy": "numpy",
    }
    for mod, pkg in required_modules.items():
        if importlib.util.find_spec(mod) is None:
            missing.append(
                f"Missing Python package '{pkg}' (installed when the environment is created "
                "from environment.yml or workflow/envs/icsbgc.yaml; nothing is installed at run time)"
            )

    if not check_icsbgc_assets():
        assets = icsbgc_assets_dir()
        missing.append(
            f"ICS BGC assets (PF05141.hmm / pfam_biosynthetic.txt) are missing in {assets}.\n"
            "Run 'funsuite setup' or 'funsuite bootstrap-icsbgc' during installation."
        )

    return missing


def prepare_icsbgc(reporter: PipelineReporter | None = None) -> None:
    """Pre-flight verification for ICS BGC miner.

    Strict rule: no background downloads during initialization or runtime.
    """
    missing = verify_icsbgc_dependencies()
    if missing:
        errors = "\n  - ".join(missing)
        raise RuntimeError(
            f"Tool 'icsbgc' failed pre-flight verification:\n  - {errors}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-icsbgc' before starting the pipeline."
        )

    if reporter:
        reporter.initialization(f"icsbgc: verified assets at {icsbgc_assets_dir()}")
        meme_path = shutil.which("meme")
        fimo_path = shutil.which("fimo")
        if meme_path and fimo_path:
            reporter.initialization(
                f"icsbgc: MEME ({meme_path}) and FIMO ({fimo_path}) available for motif discovery"
            )
        else:
            reporter.initialization(
                "icsbgc: using native synteny-anchored cluster boundary heuristic"
            )


def bootstrap_icsbgc(
    reporter: PipelineReporter | None = None,
    assets_dir: Path | None = None,
) -> Path:
    """Download and configure ICS BGC assets during the installation phase.

    Extracts PF05141.hmm from local antiSMASH databases if present, or downloads
    from InterPro/EBI, and sets up pfam_biosynthetic.txt.
    """
    assets = assets_dir or icsbgc_assets_dir()
    assets.mkdir(parents=True, exist_ok=True)
    target_hmm = assets / "PF05141.hmm"
    target_biosyn = assets / "pfam_biosynthetic.txt"

    msg = f"Configuring ICS BGC assets in {assets}"
    if reporter:
        reporter.initialization(msg)
    else:
        print(f"  ➜ {msg}")

    # 1. Setup pfam_biosynthetic.txt
    pkg_biosyn = get_packaged_biosynthetic_file()
    if pkg_biosyn and pkg_biosyn.is_file():
        shutil.copyfile(pkg_biosyn, target_biosyn)
    elif not target_biosyn.is_file():
        # Fallback: fetch from GitHub repository raw
        import urllib.request

        url = "https://raw.githubusercontent.com/gnick18/Fungal_ICSBGCs/main/BiosyntheticDomains_List/pfam_biosynthetic.txt"
        urllib.request.urlretrieve(url, target_biosyn)

    # 2. Setup PF05141.hmm
    if not (target_hmm.is_file() and target_hmm.stat().st_size > 0):
        extracted = False
        # Try extracting from local antiSMASH Pfam database if configured
        try:
            import antismash
            import pyhmmer

            db_root = Path(antismash.__file__).parent / "databases" / "pfam"
            pfam_hmm_files = list(db_root.glob("**/Pfam-A.hmm"))
            if pfam_hmm_files:
                source_hmm = pfam_hmm_files[0]
                if reporter:
                    reporter.initialization(
                        f"Extracting PF05141 from local antiSMASH database: {source_hmm}"
                    )
                with pyhmmer.plan7.HMMFile(source_hmm) as hmm_file:
                    for hmm in hmm_file:
                        if hmm.accession and PF05141_ACCESSION in hmm.accession:
                            with open(target_hmm, "wb") as out_f:
                                hmm.write(out_f)
                            extracted = True
                            break
        except (ImportError, OSError, ValueError, RuntimeError):
            extracted = False

        if not extracted:
            # Download PF05141 HMM directly from InterPro / EBI API
            import urllib.request

            url = f"https://www.ebi.ac.uk/interpro/wwwapi//entry/pfam/{PF05141_ACCESSION}?annotation=hmm"
            if reporter:
                reporter.initialization(
                    f"Downloading {PF05141_ACCESSION}.hmm from InterPro API"
                )
            req = urllib.request.Request(
                url, headers={"User-Agent": "FunSuite-BGC-NP/1.0"}
            )
            with urllib.request.urlopen(req) as resp:
                data = resp.read()
                # InterPro returns gzip compressed content
                if data[:2] == b"\x1f\x8b":
                    data = gzip.decompress(data)
                with open(target_hmm, "wb") as out_f:
                    out_f.write(data)

    # 3. Optionally run hmmpress if hmmpress binary is available
    hmmpress_bin = shutil.which("hmmpress")
    if hmmpress_bin and target_hmm.is_file():
        for ext in [".h3i", ".h3f", ".h3m", ".h3p"]:
            idx_file = target_hmm.with_suffix(".hmm" + ext)
            if idx_file.is_file():
                idx_file.unlink()
        try:
            subprocess.run(
                [hmmpress_bin, "-f", str(target_hmm)], check=True, capture_output=True
            )
        except (subprocess.SubprocessError, OSError):
            pass

    if not check_icsbgc_assets():
        raise RuntimeError(
            f"ICS BGC asset bootstrap failed. Assets in {assets} are incomplete."
        )

    return assets


def load_biosynthetic_pfams() -> set[str]:
    """Load the set of curated biosynthetic Pfam accessions from disk."""
    biosyn_file = icsbgc_assets_dir() / "pfam_biosynthetic.txt"
    if not biosyn_file.is_file():
        pkg_file = get_packaged_biosynthetic_file()
        if pkg_file and pkg_file.is_file():
            biosyn_file = pkg_file
        else:
            return set()

    accessions: set[str] = set()
    with open(biosyn_file, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and line.lower() != "accession":
                base_acc = line.split(".")[0].strip()
                accessions.add(base_acc)
    return accessions


@dataclass
class CDSAnnotation:
    """Container for parsed CDS feature information."""

    contig_id: str
    locus_tag: str
    protein_id: str
    gene_name: str
    product: str
    start: int  # 0-based inclusive
    end: int  # 0-based exclusive
    strand: int  # 1 for forward, -1 for reverse
    protein_seq: str
    feature: SeqFeature


@dataclass
class GenomeData:
    """Parsed contig sequences and CDS annotations for an input genome."""

    sample_name: str
    records: dict[str, SeqRecord]
    cds_by_contig: dict[str, list[CDSAnnotation]]
    all_cds: list[CDSAnnotation]


@dataclass
class ICSAnchorHit:
    """An isocyanide synthase anchor gene hit."""

    cds: CDSAnnotation
    score: float
    evalue: float
    domain: str = PF05141_ACCESSION


@dataclass
class PredictedCluster:
    """Predicted ICS biosynthetic gene cluster."""

    cluster_id: str
    anchor: ICSAnchorHit
    contig_id: str
    cluster_start: int  # 0-based coordinate on contig
    cluster_end: int  # 0-based coordinate on contig
    start_gene: str
    end_gene: str
    method: str
    genes: list[CDSAnnotation] = field(default_factory=list)

    @property
    def contig(self) -> str:
        """Alias for contig_id."""
        return self.contig_id

    @property
    def start(self) -> int:
        """Alias for cluster_start."""
        return self.cluster_start

    @property
    def end(self) -> int:
        """Alias for cluster_end."""
        return self.cluster_end

    @property
    def cds_features(self) -> list[CDSAnnotation]:
        """Alias for genes."""
        return self.genes


def _clean_str(val: Any, default: str = "") -> str:
    """Recursively unpack and sanitize string from qualifiers."""
    if isinstance(val, (list, tuple)):
        return _clean_str(val[0], default) if val else default
    if val is None:
        return default
    return str(val).strip()


def parse_genome_inputs(input_path: Path) -> GenomeData:
    """Parse genome files (GenBank or FASTA + GFF) into standardized GenomeData."""
    input_path = input_path.resolve()
    target_files: list[Path] = []
    if input_path.is_file():
        target_files = [input_path]
        sample_name = input_path.stem
    else:
        target_files = [
            f
            for f in input_path.iterdir()
            if f.is_file() and not f.name.startswith(".")
        ]
        sample_name = input_path.name

    gbk_files = [
        f for f in target_files if f.suffix.lower() in [".gbk", ".gbff", ".genbank"]
    ]
    fasta_files = [
        f for f in target_files if f.suffix.lower() in [".fna", ".fa", ".fasta"]
    ]
    gff_files = [f for f in target_files if f.suffix.lower() in [".gff", ".gff3"]]

    records: dict[str, SeqRecord] = {}
    cds_by_contig: dict[str, list[CDSAnnotation]] = {}
    all_cds: list[CDSAnnotation] = []

    if gbk_files:
        gbk_file = gbk_files[0]
        if not sample_name:
            sample_name = gbk_file.stem
        for rec in SeqIO.parse(gbk_file, "genbank"):
            records[rec.id] = rec
            cds_by_contig[rec.id] = []
            for feat in rec.features:
                if feat.type == "CDS":
                    quals = feat.qualifiers
                    locus_tag = _clean_str(
                        quals.get("locus_tag") or quals.get("ID") or f"{rec.id}_cds"
                    )
                    protein_id = _clean_str(quals.get("protein_id") or locus_tag)
                    gene_name = _clean_str(
                        quals.get("gene") or quals.get("Name") or locus_tag
                    )
                    product = _clean_str(quals.get("product") or "hypothetical protein")
                    strand = int(feat.location.strand) if feat.location.strand else 1
                    start = int(feat.location.start)
                    end = int(feat.location.end)

                    translation = quals.get("translation", [None])[0]
                    if not translation:
                        try:
                            sub_seq = feat.extract(rec.seq)
                            translation = str(sub_seq.translate(table=1, to_stop=True))
                        except (ValueError, KeyError, AttributeError):
                            translation = ""

                    cds_item = CDSAnnotation(
                        contig_id=rec.id,
                        locus_tag=locus_tag,
                        protein_id=protein_id,
                        gene_name=gene_name,
                        product=product,
                        start=start,
                        end=end,
                        strand=strand,
                        protein_seq=translation or "",
                        feature=feat,
                    )
                    cds_by_contig[rec.id].append(cds_item)
                    all_cds.append(cds_item)
    elif fasta_files and gff_files:
        fasta_file = fasta_files[0]
        gff_file = gff_files[0]
        if not sample_name:
            sample_name = fasta_file.stem

        for rec in SeqIO.parse(fasta_file, "fasta"):
            records[rec.id] = rec
            cds_by_contig[rec.id] = []

        with open(gff_file, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("#") or not line.strip():
                    continue
                parts = line.strip().split("\t")
                if len(parts) < 9:
                    continue
                (
                    seq_id,
                    _source,
                    ftype,
                    start_s,
                    end_s,
                    _score,
                    strand_s,
                    _phase,
                    attr_s,
                ) = parts
                if ftype != "CDS":
                    continue
                if seq_id not in records:
                    continue

                start = int(start_s) - 1
                end = int(end_s)
                strand = -1 if strand_s == "-" else 1

                attrs: dict[str, str] = {}
                for item in attr_s.split(";"):
                    if "=" in item:
                        k, v = item.split("=", 1)
                        attrs[k.strip()] = v.strip()

                locus_tag = attrs.get(
                    "locus_tag",
                    attrs.get("ID", attrs.get("Name", f"{seq_id}_{start}_{end}")),
                )
                protein_id = attrs.get("protein_id", locus_tag)
                gene_name = attrs.get("gene", attrs.get("Name", locus_tag))
                product = attrs.get("product", "hypothetical protein")

                rec = records[seq_id]
                loc = FeatureLocation(start, end, strand=strand)
                feat = SeqFeature(loc, type="CDS")
                feat.qualifiers["locus_tag"] = [locus_tag]
                feat.qualifiers["protein_id"] = [protein_id]
                feat.qualifiers["product"] = [product]

                try:
                    sub_seq = feat.extract(rec.seq)
                    translation = str(sub_seq.translate(table=1, to_stop=True))
                except (ValueError, KeyError, AttributeError):
                    translation = ""

                cds_item = CDSAnnotation(
                    contig_id=seq_id,
                    locus_tag=locus_tag,
                    protein_id=protein_id,
                    gene_name=gene_name,
                    product=product,
                    start=start,
                    end=end,
                    strand=strand,
                    protein_seq=translation,
                    feature=feat,
                )
                cds_by_contig[seq_id].append(cds_item)
                all_cds.append(cds_item)
    else:
        raise ValueError(
            f"Directory '{input_path}' must contain either a GenBank (.gbk/.gbff) file, "
            "or a FASTA (.fna/.fa) and GFF3 (.gff/.gff3) file."
        )

    for cds_list in cds_by_contig.values():
        cds_list.sort(key=lambda x: x.start)

    return GenomeData(
        sample_name=sample_name,
        records=records,
        cds_by_contig=cds_by_contig,
        all_cds=all_cds,
    )


def find_ics_anchors(
    genome_data: GenomeData,
    hmm_path: Path,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
) -> list[ICSAnchorHit]:
    """Scan all genome protein translations against PF05141 HMM to find ICS anchor genes."""
    import pyhmmer

    digitized_proteins: list[pyhmmer.easel.DigitalSequence] = []
    cds_map: dict[str, CDSAnnotation] = {}
    alphabet = pyhmmer.easel.Alphabet.amino()

    for idx, cds in enumerate(genome_data.all_cds):
        if not cds.protein_seq:
            continue
        key = f"seq_{idx}_{cds.locus_tag}"
        cds_map[key] = cds
        clean_seq = cds.protein_seq.rstrip("*").replace("*", "X")
        if not clean_seq:
            continue
        try:
            dseq = pyhmmer.easel.TextSequence(
                name=key.encode("utf-8"),
                sequence=clean_seq,
            ).digitize(alphabet)
            digitized_proteins.append(dseq)
        except (ValueError, TypeError, AttributeError):
            continue

    if not digitized_proteins:
        return []

    block = pyhmmer.easel.DigitalSequenceBlock(alphabet, digitized_proteins)
    hits: list[ICSAnchorHit] = []
    with pyhmmer.plan7.HMMFile(hmm_path) as hmm_file:
        hmm = hmm_file.read()
        pipeline = pyhmmer.plan7.Pipeline(alphabet=alphabet, E=evalue_threshold)
        search_results = pipeline.search_hmm(hmm, block)

        for top_hit in search_results:
            if top_hit.evalue <= evalue_threshold:
                target_key = (
                    top_hit.name
                    if isinstance(top_hit.name, str)
                    else top_hit.name.decode("utf-8")
                )
                if target_key in cds_map:
                    hits.append(
                        ICSAnchorHit(
                            cds=cds_map[target_key],
                            score=float(top_hit.score),
                            evalue=float(top_hit.evalue),
                        )
                    )

    hits.sort(key=lambda h: h.evalue)
    return hits


def extract_promoter_sequences(
    cds_list: list[CDSAnnotation],
    contig_rec: SeqRecord,
    upstream: int = DEFAULT_PROMOTER_UPSTREAM,
    downstream: int = DEFAULT_PROMOTER_DOWNSTREAM,
) -> dict[str, str]:
    """Extract promoter sequences for a list of CDS features (default: 1000 bp upstream of TSS)."""
    promoters: dict[str, str] = {}
    contig_len = len(contig_rec.seq)

    for cds in cds_list:
        if cds.strand == 1:
            p_start = max(0, cds.start - upstream)
            p_end = min(contig_len, cds.start + downstream)
            seq_slice = contig_rec.seq[p_start:p_end]
        else:
            p_start = max(0, cds.end - downstream)
            p_end = min(contig_len, cds.end + upstream)
            seq_slice = contig_rec.seq[p_start:p_end].reverse_complement()
        promoters[cds.locus_tag] = str(seq_slice)

    return promoters


def run_cassis_motif_boundary(
    anchor: ICSAnchorHit,
    flanking_cds: list[CDSAnnotation],
    contig_rec: SeqRecord,
    work_dir: Path,
) -> tuple[str, str, str]:
    """Attempt MEME and FIMO de novo motif boundary prediction on flanking promoters.

    Returns (start_gene_locus, end_gene_locus, method_name).
    Falls back to syntenic boundary heuristic if MEME/FIMO are missing or yield 0 islands.
    """
    meme_bin = shutil.which("meme")
    fimo_bin = shutil.which("fimo")

    if not meme_bin or not fimo_bin:
        return predict_syntenic_boundary(anchor, flanking_cds)

    promoters = extract_promoter_sequences(flanking_cds, contig_rec)
    anchor_tag = anchor.cds.locus_tag
    anchor_idx = next(
        (i for i, c in enumerate(flanking_cds) if c.locus_tag == anchor_tag), -1
    )
    if anchor_idx == -1 or len(flanking_cds) < 3:
        return predict_syntenic_boundary(anchor, flanking_cds)

    run_dir = work_dir / f"meme_{anchor_tag}"
    run_dir.mkdir(parents=True, exist_ok=True)
    promoters_fasta = run_dir / "promoters.fasta"

    with open(promoters_fasta, "w", encoding="utf-8") as fh:
        fh.writelines(f">{tag}\n{pseq}\n" for tag, pseq in promoters.items())

    meme_out = run_dir / "meme_out"
    meme_cmd = [
        meme_bin,
        str(promoters_fasta),
        "-oc",
        str(meme_out),
        "-dna",
        "-nostatus",
        "-mod",
        "anr",
        "-nmotifs",
        "1",
        "-minw",
        "6",
        "-maxw",
        "12",
        "-revcomp",
        "-evt",
        "1.0e+005",
    ]

    try:
        subprocess.run(meme_cmd, check=True, capture_output=True, timeout=60)
        meme_xml = meme_out / "meme.xml"
        if not meme_xml.is_file() or meme_xml.stat().st_size == 0:
            return predict_syntenic_boundary(anchor, flanking_cds)

        fimo_out = run_dir / "fimo_out"
        fimo_cmd = [
            fimo_bin,
            "-thresh",
            "0.00006",
            "-oc",
            str(fimo_out),
            str(meme_xml),
            str(promoters_fasta),
        ]
        subprocess.run(fimo_cmd, check=True, capture_output=True, timeout=60)
        fimo_tsv = fimo_out / "fimo.tsv"

        hit_promoters: set[str] = set()
        if fimo_tsv.is_file():
            with open(fimo_tsv, encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("#") or not line.strip():
                        continue
                    cols = line.strip().split("\t")
                    if len(cols) >= 3:
                        hit_promoters.add(cols[2].strip())

        left_idx = anchor_idx
        gap = 0
        for i in range(anchor_idx - 1, -1, -1):
            tag = flanking_cds[i].locus_tag
            if tag in hit_promoters:
                left_idx = i
                gap = 0
            else:
                gap += 1
                if gap > DEFAULT_MAX_GAP_LENGTH:
                    break

        right_idx = anchor_idx
        gap = 0
        for i in range(anchor_idx + 1, len(flanking_cds)):
            tag = flanking_cds[i].locus_tag
            if tag in hit_promoters:
                right_idx = i
                gap = 0
            else:
                gap += 1
                if gap > DEFAULT_MAX_GAP_LENGTH:
                    break

        start_gene = flanking_cds[left_idx].locus_tag
        end_gene = flanking_cds[right_idx].locus_tag
        return start_gene, end_gene, "cassis_motif"

    except (subprocess.SubprocessError, OSError, ValueError):
        return predict_syntenic_boundary(anchor, flanking_cds)


def predict_syntenic_boundary(
    anchor: ICSAnchorHit,
    flanking_cds: list[CDSAnnotation],
    max_genes: int = 6,
    max_intergenic_gap: int = 8000,
) -> tuple[str, str, str]:
    """Pure-Python syntenic heuristic boundary predictor.

    Extends cluster boundaries from the anchor gene while intergenic spacing
    remains within typical fungal BGC thresholds (default: max 6 genes each side, max gap 8 kb).
    """
    anchor_tag = anchor.cds.locus_tag
    anchor_idx = next(
        (i for i, c in enumerate(flanking_cds) if c.locus_tag == anchor_tag), 0
    )

    left_idx = anchor_idx
    for i in range(anchor_idx - 1, max(-1, anchor_idx - max_genes - 1), -1):
        prev_cds = flanking_cds[i + 1]
        curr_cds = flanking_cds[i]
        gap = prev_cds.start - curr_cds.end
        if gap > max_intergenic_gap:
            break
        left_idx = i

    right_idx = anchor_idx
    for i in range(anchor_idx + 1, min(len(flanking_cds), anchor_idx + max_genes + 1)):
        prev_cds = flanking_cds[i - 1]
        curr_cds = flanking_cds[i]
        gap = curr_cds.start - prev_cds.end
        if gap > max_intergenic_gap:
            break
        right_idx = i

    start_gene = flanking_cds[left_idx].locus_tag
    end_gene = flanking_cds[right_idx].locus_tag
    return start_gene, end_gene, "synteny_heuristic"


def predict_ics_clusters(
    genome_data: GenomeData,
    hits: list[ICSAnchorHit],
    output_dir: Path,
) -> list[PredictedCluster]:
    """Form cluster boundaries around each ICS anchor gene hit."""
    clusters: list[PredictedCluster] = []
    seen_anchors: set[str] = set()
    cluster_counter = 1

    for hit in hits:
        anchor_tag = hit.cds.locus_tag
        if anchor_tag in seen_anchors:
            continue
        seen_anchors.add(anchor_tag)

        contig_id = hit.cds.contig_id
        contig_cds = genome_data.cds_by_contig.get(contig_id, [])
        contig_rec = genome_data.records.get(contig_id)
        if not contig_cds or not contig_rec:
            continue

        anchor_idx = next(
            (i for i, c in enumerate(contig_cds) if c.locus_tag == anchor_tag), -1
        )
        if anchor_idx == -1:
            continue

        start_scan = max(0, anchor_idx - DEFAULT_FLANKING_GENES)
        end_scan = min(len(contig_cds), anchor_idx + DEFAULT_FLANKING_GENES + 1)
        candidate_cds = contig_cds[start_scan:end_scan]

        work_dir = output_dir / "_temp_work"
        start_gene, end_gene, method = run_cassis_motif_boundary(
            hit,
            candidate_cds,
            contig_rec,
            work_dir=work_dir,
        )

        cluster_cds_sub: list[CDSAnnotation] = []
        in_cluster = False
        for cds in contig_cds:
            if cds.locus_tag == start_gene:
                in_cluster = True
            if in_cluster:
                cluster_cds_sub.append(cds)
            if cds.locus_tag == end_gene:
                break

        if not cluster_cds_sub:
            cluster_cds_sub = [hit.cds]

        c_start = min(c.start for c in cluster_cds_sub)
        c_end = max(c.end for c in cluster_cds_sub)

        cluster_id = f"ics_cluster_{cluster_counter:02d}"
        clusters.append(
            PredictedCluster(
                cluster_id=cluster_id,
                anchor=hit,
                contig_id=contig_id,
                cluster_start=c_start,
                cluster_end=c_end,
                start_gene=start_gene,
                end_gene=end_gene,
                method=method,
                genes=cluster_cds_sub,
            )
        )
        cluster_counter += 1

    temp_work = output_dir / "_temp_work"
    if temp_work.is_dir():
        shutil.rmtree(temp_work, ignore_errors=True)

    return clusters


def export_cluster_artifacts(
    clusters: list[PredictedCluster],
    genome_data: GenomeData,
    output_dir: Path,
    biosynthetic_pfams: set[str],
) -> list[Path]:
    """Export standard GenBank (.gbk), FASTA (.fna), GFF3 (.gff), and summary TSV/JSON for clusters."""
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_files: list[Path] = []
    summary_rows: list[dict[str, Any]] = []

    for cluster in clusters:
        contig_rec = genome_data.records[cluster.contig_id]
        cluster_slice_seq = contig_rec.seq[cluster.cluster_start : cluster.cluster_end]
        record_id = f"{genome_data.sample_name}_{cluster.cluster_id}"

        cluster_gbk_rec = SeqRecord(
            cluster_slice_seq,
            id=record_id,
            name=cluster.cluster_id[:16],
            description=f"{genome_data.sample_name} ICS BGC ({cluster.cluster_id}) around anchor {cluster.anchor.cds.locus_tag}",
        )
        cluster_gbk_rec.annotations["molecule_type"] = "DNA"
        cluster_gbk_rec.annotations["topology"] = "linear"
        cluster_gbk_rec.annotations["source"] = (
            "FunSuite-BGC-NP icsbgc (Nicholas et al., 2023)"
        )
        cluster_gbk_rec.annotations["organism"] = genome_data.sample_name

        src_feat = SeqFeature(
            FeatureLocation(0, len(cluster_slice_seq), strand=1),
            type="source",
            qualifiers={
                "organism": [genome_data.sample_name],
                "mol_type": ["genomic DNA"],
            },
        )
        cluster_gbk_rec.features.append(src_feat)

        region_feat = SeqFeature(
            FeatureLocation(0, len(cluster_slice_seq), strand=1),
            type="region",
            qualifiers={
                "product": ["isocyanide"],
                "region_number": [str(cluster.cluster_id)],
                "tool": ["icsbgc"],
                "rules": [f"isocyanide:{PF05141_ACCESSION}"],
            },
        )
        cluster_gbk_rec.features.append(region_feat)

        for cds in cluster.genes:
            rel_start = cds.start - cluster.cluster_start
            rel_end = cds.end - cluster.cluster_start

            loc = FeatureLocation(rel_start, rel_end, strand=cds.strand)
            gene_feat = SeqFeature(
                loc,
                type="gene",
                qualifiers={
                    "locus_tag": [cds.locus_tag],
                    "gene": [cds.gene_name],
                },
            )
            cluster_gbk_rec.features.append(gene_feat)

            cds_quals: dict[str, list[str]] = {
                "locus_tag": [cds.locus_tag],
                "protein_id": [cds.protein_id],
                "product": [cds.product],
                "translation": [cds.protein_seq],
            }

            if cds.locus_tag == cluster.anchor.cds.locus_tag:
                cds_quals["gene_kind"] = ["biosynthetic"]
                cds_quals["gene_functions"] = [
                    f"biosynthetic (rule-based-clusters) isocyanide: {PF05141_ACCESSION}"
                ]
                cds_quals["sec_met_domain"] = [
                    f"{PF05141_ACCESSION} (E-value: {cluster.anchor.evalue:.2e}, bitscore: {cluster.anchor.score:.1f})"
                ]
                cds_quals["product"] = ["isocyanide synthase"]
            else:
                prod_lower = cds.product.lower()
                is_biosyn = any(
                    kw in prod_lower
                    for kw in [
                        "synthase",
                        "synthetase",
                        "transferase",
                        "oxygenase",
                        "p450",
                        "cytochrome",
                        "methyltransferase",
                        "reductase",
                        "dehydrogenase",
                        "hydrolase",
                        "cyclase",
                    ]
                )
                if not is_biosyn and biosynthetic_pfams and cds.feature:
                    feat_quals_str = " ".join(
                        str(v)
                        for vals in cds.feature.qualifiers.values()
                        for v in (vals if isinstance(vals, (list, tuple)) else [vals])
                    )
                    for pfam_acc in biosynthetic_pfams:
                        if pfam_acc in feat_quals_str:
                            is_biosyn = True
                            break

                if is_biosyn:
                    cds_quals["gene_kind"] = ["biosynthetic"]
                    cds_quals["gene_functions"] = [
                        "biosynthetic-additional (rule-based-clusters)"
                    ]

            cds_feat = SeqFeature(loc, type="CDS", qualifiers=cds_quals)
            cluster_gbk_rec.features.append(cds_feat)

        gbk_out = output_dir / f"{record_id}.gbk"
        with open(gbk_out, "w", encoding="utf-8") as fh:
            SeqIO.write(cluster_gbk_rec, fh, "genbank")
        generated_files.append(gbk_out)

        fna_out = output_dir / f"{record_id}.fna"
        with open(fna_out, "w", encoding="utf-8") as fh:
            SeqIO.write(cluster_gbk_rec, fh, "fasta")
        generated_files.append(fna_out)

        gff_out = output_dir / f"{record_id}.gff"
        with open(gff_out, "w", encoding="utf-8") as fh:
            fh.write("##gff-version 3\n")
            fh.write(f"##sequence-region {record_id} 1 {len(cluster_slice_seq)}\n")
            for feat in cluster_gbk_rec.features:
                if feat.type in ["source", "region"]:
                    continue
                start_1 = int(feat.location.start) + 1
                end_1 = int(feat.location.end)
                strand_c = "+" if feat.location.strand == 1 else "-"
                attr_tokens: list[str] = []
                for k, v in feat.qualifiers.items():
                    if isinstance(v, (list, tuple)):
                        flat_v = ",".join(
                            str(item).replace(";", "%3B").replace("=", "%3D")
                            for item in v
                        )
                    else:
                        flat_v = str(v).replace(";", "%3B").replace("=", "%3D")
                    attr_tokens.append(f"{k}={flat_v}")
                attrs_str = ";".join(attr_tokens)
                fh.write(
                    f"{record_id}\ticsbgc\t{feat.type}\t{start_1}\t{end_1}\t.\t{strand_c}\t0\t{attrs_str}\n"
                )
        generated_files.append(gff_out)

        summary_rows.append(
            {
                "sample": genome_data.sample_name,
                "cluster_id": cluster.cluster_id,
                "contig": cluster.contig_id,
                "start": cluster.cluster_start,
                "end": cluster.cluster_end,
                "length_bp": cluster.cluster_end - cluster.cluster_start,
                "anchor_locus_tag": cluster.anchor.cds.locus_tag,
                "anchor_protein_id": cluster.anchor.cds.protein_id,
                "anchor_score": cluster.anchor.score,
                "anchor_evalue": cluster.anchor.evalue,
                "boundary_start_gene": cluster.start_gene,
                "boundary_end_gene": cluster.end_gene,
                "prediction_method": cluster.method,
                "gene_count": len(cluster.genes),
                "gbk_file": gbk_out.name,
            }
        )

    tsv_out = output_dir / f"{genome_data.sample_name}_ics_summary.tsv"
    fieldnames = [
        "sample",
        "cluster_id",
        "contig",
        "start",
        "end",
        "length_bp",
        "anchor_locus_tag",
        "anchor_protein_id",
        "anchor_score",
        "anchor_evalue",
        "boundary_start_gene",
        "boundary_end_gene",
        "prediction_method",
        "gene_count",
        "gbk_file",
    ]
    with open(tsv_out, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(summary_rows)
    generated_files.append(tsv_out)

    json_out = output_dir / f"{genome_data.sample_name}_ics_summary.json"
    with open(json_out, "w", encoding="utf-8") as fh:
        json.dump(summary_rows, fh, indent=2)
    generated_files.append(json_out)

    return generated_files


def is_icsbgc_complete(output_dir: Path, sample_name: str | None = None) -> bool:
    """Check if ICS BGC output directory contains complete results.

    Returns True if the output directory exists and contains a non-empty summary TSV file.
    """
    if not output_dir.is_dir():
        return False
    if sample_name:
        tsv = output_dir / f"{sample_name}_ics_summary.tsv"
        return tsv.is_file() and tsv.stat().st_size > 0
    tsv_files = list(output_dir.glob("*_ics_summary.tsv"))
    return bool(tsv_files and any(f.stat().st_size > 0 for f in tsv_files))


def run_icsbgc(
    genome_folder: str | Path,
    output_dir: str | Path = "results/icsbgc",
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Execute the ICS BGC mining pipeline on an input genome folder.

    1. Checks if complete results already exist and reuses them if available.
    2. Performs pre-flight verification (zero network downloads).
    3. Parses genome contigs and annotations.
    4. Detects PF05141 isocyanide synthase core enzymes.
    5. Predicts promoter-motif / syntenic cluster boundaries.
    6. Exports standard GenBank (.gbk), FASTA (.fna), GFF3, and summary files.
    """
    genome_path = Path(genome_folder).expanduser().resolve()
    sample_out = resolve_tool_output_dir(
        genome_path, output_dir, "icsbgc", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_out.parent.name
    display_name = f"ICS-BGC ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    # Idempotent re-run guard: reuse existing completed results
    if is_icsbgc_complete(sample_out, sample_name):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed ICS-BGC output: {sample_out}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    1,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_out),
                )
        return sample_out

    sample_out.mkdir(parents=True, exist_ok=True)
    prepare_icsbgc(reporter=None)

    assets = icsbgc_assets_dir()
    hmm_path = assets / "PF05141.hmm"
    biosyn_set = load_biosynthetic_pfams()

    genome_data = parse_genome_inputs(genome_path)

    if reporter and log_file:
        reporter.progress(
            f"Input: {len(genome_data.records)} contig(s), {len(genome_data.all_cds)} CDS features",
            log_file=log_file,
        )
        reporter.progress(
            f"Scanning against {PF05141_ACCESSION} HMM (E <= {evalue_threshold})...",
            log_file=log_file,
        )

    hits = find_ics_anchors(
        genome_data, hmm_path=hmm_path, evalue_threshold=evalue_threshold
    )

    if not hits:
        if reporter and log_file:
            reporter.progress(
                "0 isocyanide synthase (ICS) BGCs detected",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    1,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_out),
                )
        tsv_out = sample_out / f"{sample_name}_ics_summary.tsv"
        with open(tsv_out, "w", encoding="utf-8") as fh:
            fh.write(
                "sample\tcluster_id\tcontig\tstart\tend\tlength_bp\tanchor_locus_tag\tanchor_protein_id\tanchor_score\tanchor_evalue\tboundary_start_gene\tboundary_end_gene\tprediction_method\tgene_count\tgbk_file\n"
            )
        json_out = sample_out / f"{sample_name}_ics_summary.json"
        with open(json_out, "w", encoding="utf-8") as fh:
            json.dump([], fh, indent=2)
        return sample_out

    if reporter and log_file:
        for h in hits:
            reporter.record(
                log_file,
                f"ICS anchor hit: locus_tag={h.cds.locus_tag}, protein_id={h.cds.protein_id}, "
                f"contig={h.cds.contig_id}, score={h.score:.1f}, evalue={h.evalue:.2e}",
            )
        reporter.progress(
            f"Detected {len(hits)} candidate ICS anchor enzyme(s). Predicting cluster boundaries...",
            log_file=log_file,
        )

    clusters = predict_ics_clusters(genome_data, hits=hits, output_dir=sample_out)

    export_cluster_artifacts(
        clusters=clusters,
        genome_data=genome_data,
        output_dir=sample_out,
        biosynthetic_pfams=biosyn_set,
    )

    if reporter and log_file:
        for c in clusters:
            reporter.record(
                log_file,
                f"ICS cluster: id={c.cluster_id}, contig={c.contig}, span={c.start + 1}-{c.end}, "
                f"method={c.method}, genes={len(c.cds_features)}",
            )
        reporter.progress(
            f"ICS-BGC: successfully generated {len(clusters)} ICS BGC cluster artifact(s)",
            log_file=log_file,
        )
        reporter.progress(
            f"Exported cluster artifacts to {sample_out}",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                1,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_out),
            )

    return sample_out


class ICSBGCTool(BaseTool):
    """Step 1 tool wrapper for promoter-motif-based isocyanide synthase (ICS) BGC discovery."""

    name = "icsbgc"
    step = 1
    step_name = "BGC Identification"
    description = "Promoter-motif-based BGC mining purpose-built for isocyanide synthases (PF05141)"

    def check_dependencies(self) -> bool:
        missing = verify_icsbgc_dependencies()
        if missing:
            raise RuntimeError(
                "ICS BGC tool dependencies or assets are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_icsbgc(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_icsbgc(reporter=reporter)

    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path = "results",
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        tool_idx: int = 1,
        total_tools: int = 1,
        **kwargs: Any,
    ) -> Path:
        ics_kwargs = dict(kwargs)
        evalue = ics_kwargs.pop(
            "evalue_threshold",
            ics_kwargs.pop("evalue", DEFAULT_EVALUE_THRESHOLD),
        )
        return run_icsbgc(
            input_path,
            output_dir=output_dir,
            evalue_threshold=evalue,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **ics_kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_icsbgc_complete(Path(result_dir))


registry.register(ICSBGCTool())
