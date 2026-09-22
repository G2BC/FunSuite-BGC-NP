"""CASSIS and SMIPS: Promoter-based fungal secondary metabolite gene cluster prediction.

Based on Wolf et al., Bioinformatics (2016) 32(8): 1138–1143 (DOI: 10.1093/bioinformatics/btv713).
Original web portal & repositories: https://sbi.hki-jena.de/cassis and https://github.com/lu-p-us/cassis.

SMIPS (Secondary Metabolites from InterProScan / Domain Profiling):
- Identifies secondary metabolite core megasynthases (PKS, NRPS, DMATS, and hybrids)
  by evaluating minimal sets of enzymatic domains (KS, AT, ACP/PP, A, C, TE, Prenyltransferase).

CASSIS (Cluster Assignment by Islands of Sites):
- Evaluates promoter sequences (-1000/+50 bp from TSS) around detected SMIPS anchors.
- Identifies shared cis-regulatory transcription factor binding site (TFBS) motifs via MEME/FIMO.
- Employs island-gap heuristics (<=2 non-motif promoters) to delimit precise cluster borders.
- Standardizes BGC outputs into BiG-SCAPE compatible GenBank, FASTA, GFF3, TSV, and JSON formats.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, registry, resolve_tool_output_dir
from .reporting import PipelineReporter

logger = logging.getLogger(__name__)

# Default heuristic parameters from Wolf et al. (2016)
DEFAULT_PROMOTER_UPSTREAM = 1000
DEFAULT_PROMOTER_DOWNSTREAM = 50
DEFAULT_GAP_LENGTH = (
    2  # Max consecutive promoters without motif permitted within cluster
)
DEFAULT_MAX_FREQUENCY = 0.14  # Max genome-wide motif occurrence frequency (14%)
DEFAULT_EVALUE_THRESHOLD = 1e-4  # Domain search E-value threshold
DEFAULT_MIN_FLANKING_GENES = 3
DEFAULT_MAX_FLANKING_GENES = 15

# Upstream source repositories
CASSIS_REPO_URL = "https://github.com/lu-p-us/cassis.git"
SMIPS_REPO_URL = "https://github.com/lu-p-us/smips.git"


# ==============================================================================
# Data Structures
# ==============================================================================


class CDSAnnotation:
    """Standardized representation of a protein-coding sequence."""

    def __init__(
        self,
        contig_id: str,
        locus_tag: str,
        protein_id: str,
        gene_name: str,
        product: str,
        start: int,
        end: int,
        strand: int,
        protein_seq: str,
        feature: SeqFeature | None = None,
    ) -> None:
        self.contig_id = contig_id
        self.locus_tag = locus_tag
        self.protein_id = protein_id
        self.gene_name = gene_name
        self.product = product
        self.start = start  # 0-indexed
        self.end = end  # 0-indexed exclusive
        self.strand = strand  # 1 for +, -1 for -
        self.protein_seq = protein_seq
        self.feature = feature


class GenomeData:
    """Parsed genomic assembly contigs and constituent CDS annotations."""

    def __init__(self, sample_name: str) -> None:
        self.sample_name = sample_name
        self.records: dict[str, SeqRecord] = {}
        self.cds_by_contig: dict[str, list[CDSAnnotation]] = {}
        self.all_cds: list[CDSAnnotation] = []


class SMIPSDomainHit:
    """A protein domain hit detected within an anchor gene."""

    def __init__(
        self,
        gene_id: str,
        domain_name: str,
        domain_type: str,
        pfam_acc: str,
        start: int,
        end: int,
        score: float,
        evalue: float,
    ) -> None:
        self.gene_id = gene_id
        self.domain_name = domain_name
        self.domain_type = domain_type
        self.pfam_acc = pfam_acc
        self.start = start
        self.end = end
        self.score = score
        self.evalue = evalue


class SMIPSAnchor:
    """A detected secondary metabolite core anchor enzyme."""

    def __init__(
        self,
        cds: CDSAnnotation,
        backbone_type: str,
        domains: list[str],
        domain_hits: list[SMIPSDomainHit],
        architecture: str,
    ) -> None:
        self.cds = cds
        self.backbone_type = backbone_type
        self.domains = domains
        self.domain_hits = domain_hits
        self.architecture = architecture

    @property
    def evalue(self) -> float:
        """Lowest E-value across detected domain hits."""
        if not self.domain_hits:
            return 0.0
        return min(h.evalue for h in self.domain_hits)


class PromoterInfo:
    """Extracted promoter sequence region for a gene."""

    def __init__(
        self,
        gene_id: str,
        contig_id: str,
        start: int,
        end: int,
        strand: int,
        seq: str,
        is_bidirectional: bool = False,
    ) -> None:
        self.gene_id = gene_id
        self.contig_id = contig_id
        self.start = start
        self.end = end
        self.strand = strand
        self.seq = seq
        self.is_bidirectional = is_bidirectional


class CASSISCluster:
    """Predicted BGC cluster delimited by CASSIS promoter motif islands."""

    def __init__(
        self,
        cluster_id: str,
        sample: str,
        contig: str,
        anchor_gene: str,
        anchor_type: str,
        start: int,
        end: int,
        start_gene: str,
        end_gene: str,
        score: float,
        motif_consensus: str,
        method: str,
        cds_features: list[CDSAnnotation],
    ) -> None:
        self.cluster_id = cluster_id
        self.sample = sample
        self.contig = contig
        self.anchor_gene = anchor_gene
        self.anchor_type = anchor_type
        self.start = start
        self.end = end
        self.start_gene = start_gene
        self.end_gene = end_gene
        self.score = score
        self.motif_consensus = motif_consensus
        self.method = method
        self.cds_features = cds_features

    @property
    def genes(self) -> list[CDSAnnotation]:
        """Alias for cds_features for compatibility with cluster interfaces."""
        return self.cds_features


# ==============================================================================
# Asset Paths & Verification (Strict Zero-Download Rules)
# ==============================================================================


def cassis_assets_dir() -> Path:
    """Directory where managed CASSIS assets are stored."""
    override = os.environ.get("FUNSUITE_CASSIS_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "cassis"


def smips_assets_dir() -> Path:
    """Directory where managed SMIPS assets are stored."""
    override = os.environ.get("FUNSUITE_SMIPS_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "smips"


def get_packaged_cassis_dir() -> Path | None:
    """Directory containing bundled data files for CASSIS/SMIPS."""
    pkg_dir = Path(__file__).parent / "data" / "cassis"
    if pkg_dir.is_dir():
        return pkg_dir
    return None


def get_third_party_cassis_dir() -> Path | None:
    """Path to cloned upstream CASSIS repository in third_party."""
    path = Path(__file__).parent.parent.parent / "third_party" / "cassis"
    if path.is_dir():
        return path
    return None


def get_third_party_smips_dir() -> Path | None:
    """Path to cloned upstream SMIPS repository in third_party."""
    path = Path(__file__).parent.parent.parent / "third_party" / "smips"
    if path.is_dir():
        return path
    return None


def get_smips_domains_path() -> Path | None:
    """Locate the SMIPS domain definitions JSON file."""
    # 1. Managed assets directory
    managed = cassis_assets_dir() / "smips_domains.json"
    if managed.is_file() and managed.stat().st_size > 0:
        return managed

    # 2. Packaged data directory
    pkg = get_packaged_cassis_dir()
    if pkg:
        candidate = pkg / "smips_domains.json"
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate

    return None


def get_smips_hmm_path() -> Path | None:
    """Locate the profile HMM database for SMIPS core domains."""
    # 1. Environment variable override
    env_hmm = os.environ.get("FUNSUITE_SMIPS_HMM")
    if env_hmm and Path(env_hmm).is_file() and Path(env_hmm).stat().st_size > 0:
        return Path(env_hmm).resolve()

    # 2. Managed assets directory
    assets = cassis_assets_dir()
    for fname in ["smips_pfam.hmm", "Pfam-A.hmm"]:
        candidate = assets / fname
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate

    # 3. Packaged data directory
    pkg = get_packaged_cassis_dir()
    if pkg:
        candidate = pkg / "smips_pfam.hmm"
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate

    # 4. antiSMASH databases directory
    try:
        import antismash

        db_dir = Path(antismash.__file__).parent / "databases"
        if db_dir.is_dir():
            for hmm_cand in db_dir.glob("**/Pfam-A.hmm"):
                if hmm_cand.is_file() and hmm_cand.stat().st_size > 0:
                    return hmm_cand
    except (ImportError, OSError, AttributeError, RuntimeError):
        pass

    return None


def check_cassis_assets() -> bool:
    """Verify that domain configuration and HMM database exist."""
    domains_path = get_smips_domains_path()
    hmm_path = get_smips_hmm_path()
    return bool(
        domains_path and hmm_path and domains_path.is_file() and hmm_path.is_file()
    )


def check_smips_assets() -> bool:
    """Verify SMIPS anchor discovery assets exist."""
    return check_cassis_assets()


def verify_cassis_dependencies() -> list[str]:
    """Inspect environment for required packages, binaries, and database assets."""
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
                "from environment.yml or workflow/envs/cassis.yaml; nothing is installed at run time)"
            )

    if not check_cassis_assets():
        missing.append(
            "CASSIS/SMIPS assets missing (smips_domains.json or smips_pfam.hmm). "
            "Run 'funsuite setup' or 'funsuite bootstrap-cassis' during installation."
        )

    return missing


def prepare_cassis(reporter: PipelineReporter | None = None) -> None:
    """Pre-flight verification enforcing the Zero-Download rule before analysis.

    All downloads and configurations must occur during installation and NOT during initialization.
    """
    missing = verify_cassis_dependencies()
    if missing:
        err_str = "\n  - ".join(missing)
        raise RuntimeError(
            f"CASSIS failed pre-flight verification:\n  - {err_str}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-cassis' during installation."
        )

    if reporter:
        domains_p = get_smips_domains_path()
        hmm_p = get_smips_hmm_path()
        meme_found = shutil.which("meme") is not None
        fimo_found = shutil.which("fimo") is not None
        reporter.initialization(
            f"CASSIS/SMIPS ready: domains={domains_p}, HMM={hmm_p}, MEME={'found' if meme_found else 'absent'}, FIMO={'found' if fimo_found else 'absent'}"
        )


def bootstrap_cassis(
    reporter: PipelineReporter | None = None,
    assets_dir: str | Path | None = None,
) -> Path:
    """Download, clone, and configure CASSIS & SMIPS assets during installation.

    Guarantees that after completion, the pipeline runs completely offline.
    """
    target_dir = (
        Path(assets_dir).expanduser().resolve() if assets_dir else cassis_assets_dir()
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.initialization(
            f"Bootstrapping CASSIS & SMIPS assets into {target_dir}"
        )

    # 1. Copy packaged files if available
    pkg_dir = get_packaged_cassis_dir()
    if pkg_dir:
        for fname in ["smips_domains.json", "smips_pfam.hmm"]:
            src = pkg_dir / fname
            dst = target_dir / fname
            if src.is_file() and not dst.is_file():
                shutil.copy2(src, dst)
        if reporter:
            reporter.initialization(f"Copied bundled SMIPS data assets to {target_dir}")

    # 2. Clone upstream git repositories into third_party/ if missing
    project_root = Path(__file__).parent.parent.parent
    tp_dir = project_root / "third_party"
    tp_dir.mkdir(exist_ok=True)

    cassis_tp = tp_dir / "cassis"
    if not cassis_tp.is_dir():
        if reporter:
            reporter.initialization(
                f"Cloning CASSIS upstream repository from {CASSIS_REPO_URL}..."
            )
        try:
            subprocess.run(
                ["git", "clone", "--depth", "1", CASSIS_REPO_URL, str(cassis_tp)],
                check=True,
                capture_output=True,
                text=True,
            )
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning("Could not clone CASSIS repository: %s", e)

    smips_tp = tp_dir / "smips"
    if not smips_tp.is_dir():
        if reporter:
            reporter.initialization(
                f"Cloning SMIPS upstream repository from {SMIPS_REPO_URL}..."
            )
        try:
            subprocess.run(
                ["git", "clone", "--depth", "1", SMIPS_REPO_URL, str(smips_tp)],
                check=True,
                capture_output=True,
                text=True,
            )
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning("Could not clone SMIPS repository: %s", e)

    # 3. Extract SMIPS Pfam HMMs if not already present
    target_hmm = target_dir / "smips_pfam.hmm"
    if not target_hmm.is_file() or target_hmm.stat().st_size == 0:
        existing_pfam = get_smips_hmm_path()
        if existing_pfam and existing_pfam.is_file():
            import pyhmmer

            targets = {
                "PF00109",
                "PF02801",
                "PF00698",
                "PF00550",
                "PF00501",
                "PF00668",
                "PF08659",
                "PF14765",
                "PF04449",
                "PF00975",
                "PF11991",
                "PF02742",
                "PF01222",
                "PF08545",
                "PF13193",
                "PF08241",
                "PF08242",
                "PF04675",
            }
            with (
                pyhmmer.plan7.HMMFile(str(existing_pfam)) as hf,
                open(target_hmm, "wb") as out_f,
            ):
                for hmm in hf:
                    raw_acc = hmm.accession or hmm.name
                    acc_str = (
                        raw_acc.decode("utf-8")
                        if isinstance(raw_acc, bytes)
                        else str(raw_acc)
                    )
                    acc = acc_str.split(".")[0]
                    if acc in targets:
                        hmm.write(out_f)

    if reporter:
        reporter.initialization(f"CASSIS/SMIPS bootstrap complete in {target_dir}")

    return target_dir


# ==============================================================================
# Input Parsing
# ==============================================================================


def _clean_str(val: Any, default: str = "") -> str:
    """Unpack strings safely from Biopython qualifiers."""
    if isinstance(val, (list, tuple)):
        return _clean_str(val[0], default) if val else default
    if val is None:
        return default
    return str(val).strip()


def parse_genome_inputs(input_path: str | Path) -> GenomeData:
    """Parse genome contigs and CDS annotations from GenBank or FASTA + GFF3."""
    path = Path(input_path).expanduser().resolve()
    sample_name = path.name

    if path.is_file():
        files = [path]
    else:
        files = [p for p in path.iterdir() if p.is_file()]

    gbk_files = [p for p in files if p.suffix.lower() in (".gbk", ".gbff", ".genbank")]
    if gbk_files:
        best_gbk = max(gbk_files, key=lambda p: p.stat().st_size)
        return _parse_genbank_file(best_gbk, sample_name=sample_name)

    fna_files = [p for p in files if p.suffix.lower() in (".fna", ".fasta", ".fa")]
    gff_files = [p for p in files if p.suffix.lower() in (".gff3", ".gff")]
    if fna_files and gff_files:
        best_fna = max(fna_files, key=lambda p: p.stat().st_size)
        best_gff = max(gff_files, key=lambda p: p.stat().st_size)
        return _parse_fasta_gff(best_fna, best_gff, sample_name=sample_name)

    raise ValueError(
        f"Could not find valid genome files in {path}. "
        "Provide either a GenBank file (.gbk/.gbff) or a FASTA (.fna) + GFF (.gff3) pair."
    )


def _parse_genbank_file(gbk_path: Path, sample_name: str) -> GenomeData:
    """Extract contigs and ordered CDS annotations from a GenBank file."""
    genome = GenomeData(sample_name=sample_name)
    records = list(SeqIO.parse(str(gbk_path), "genbank"))

    for record in records:
        genome.records[record.id] = record
        genome.cds_by_contig[record.id] = []

        for feature in record.features:
            if feature.type == "CDS":
                quals = feature.qualifiers
                start = int(feature.location.start)
                end = int(feature.location.end)
                strand = int(feature.location.strand) if feature.location.strand else 1

                locus_tag = _clean_str(
                    quals.get("locus_tag")
                    or quals.get("ID")
                    or f"{record.id}_{start}_{end}"
                )
                protein_id = _clean_str(quals.get("protein_id") or locus_tag)
                gene_name = _clean_str(
                    quals.get("gene") or quals.get("Name") or locus_tag
                )
                product = _clean_str(quals.get("product") or "hypothetical protein")

                translation = quals.get("translation", [""])[0]
                if not translation:
                    try:
                        extracted = feature.extract(record.seq)
                        translation = str(
                            extracted.translate(table=1, to_stop=True)
                        ).rstrip("*")
                    except (KeyError, ValueError, TypeError):
                        translation = ""

                cds = CDSAnnotation(
                    contig_id=record.id,
                    locus_tag=locus_tag,
                    protein_id=protein_id,
                    gene_name=gene_name,
                    product=product,
                    start=start,
                    end=end,
                    strand=strand,
                    protein_seq=translation or "",
                    feature=feature,
                )
                genome.cds_by_contig[record.id].append(cds)
                genome.all_cds.append(cds)

        genome.cds_by_contig[record.id].sort(key=lambda c: c.start)

    return genome


def _parse_fasta_gff(fna_path: Path, gff_path: Path, sample_name: str) -> GenomeData:
    """Extract contigs and ordered CDS annotations from a FASTA and GFF3 pair."""
    genome = GenomeData(sample_name=sample_name)
    records = list(SeqIO.parse(str(fna_path), "fasta"))

    for record in records:
        genome.records[record.id] = record
        genome.cds_by_contig[record.id] = []

    with open(gff_path, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.strip().split("\t")
            if len(parts) < 9:
                continue
            seqid, _src, ftype, start_s, end_s, _score, strand_s, _phase, attrs_s = (
                parts
            )
            if ftype != "CDS" or seqid not in genome.records:
                continue

            start = int(start_s) - 1
            end = int(end_s)
            strand = -1 if strand_s == "-" else 1

            attrs: dict[str, str] = {}
            for part in attrs_s.split(";"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    attrs[k.strip()] = v.strip()

            feat_id = attrs.get("ID", attrs.get("Name", f"{seqid}_{start}_{end}"))
            locus_tag = attrs.get("locus_tag", attrs.get("gene", feat_id))
            protein_id = attrs.get("protein_id", feat_id)
            gene_name = attrs.get("gene", locus_tag)
            product = attrs.get("product", "hypothetical protein")

            contig_rec = genome.records[seqid]
            subseq = contig_rec.seq[start:end]
            if strand == -1:
                subseq = subseq.reverse_complement()
            try:
                translation = str(subseq.translate(table=1, to_stop=True)).rstrip("*")
            except (KeyError, ValueError, TypeError):
                translation = ""

            cds = CDSAnnotation(
                contig_id=seqid,
                locus_tag=locus_tag,
                protein_id=protein_id,
                gene_name=gene_name,
                product=product,
                start=start,
                end=end,
                strand=strand,
                protein_seq=translation or "",
            )
            genome.cds_by_contig[seqid].append(cds)
            genome.all_cds.append(cds)

    for c_list in genome.cds_by_contig.values():
        c_list.sort(key=lambda c: c.start)

    return genome


# ==============================================================================
# SMIPS Anchor Gene Discovery Engine
# ==============================================================================


def load_smips_domains() -> dict[str, Any]:
    """Load SMIPS domain specifications and Pfam mappings."""
    dom_path = get_smips_domains_path()
    if not dom_path or not dom_path.is_file():
        raise RuntimeError("SMIPS domains file not found.")
    with open(dom_path, encoding="utf-8") as fh:
        return json.load(fh)


def run_smips_pfam_scan(
    proteins: list[tuple[str, str]],
    hmm_path: Path,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
) -> dict[str, list[SMIPSDomainHit]]:
    """Scan protein sequences against SMIPS domain HMMs using PyHMMER."""
    import pyhmmer

    results: dict[str, list[SMIPSDomainHit]] = {pid: [] for pid, _ in proteins}
    if not proteins or not hmm_path.is_file():
        return results

    smips_meta = load_smips_domains()
    pfam_to_domain: dict[str, tuple[str, str]] = {}
    for dom_name, info in smips_meta["domains"].items():
        for pfam in info["pfams"]:
            pfam_to_domain[pfam] = (dom_name, info["type"])

    alphabet = pyhmmer.easel.Alphabet.amino()
    easel_seqs: list[pyhmmer.easel.DigitalSequence] = []
    for pid, seq_str in proteins:
        clean = seq_str.replace("*", "X").strip().upper()
        if not clean:
            continue
        try:
            dseq = pyhmmer.easel.TextSequence(
                name=pid.encode("utf-8"),
                sequence=clean.encode("ascii"),
            ).digitize(alphabet)
            easel_seqs.append(dseq)
        except (ValueError, TypeError, KeyError, UnicodeEncodeError):
            continue

    if not easel_seqs:
        return results

    block = pyhmmer.easel.DigitalSequenceBlock(alphabet, easel_seqs)

    with pyhmmer.plan7.HMMFile(str(hmm_path)) as hmm_file:
        for hmm in hmm_file:
            raw_acc = hmm.accession or hmm.name
            acc_str = (
                raw_acc.decode("utf-8") if isinstance(raw_acc, bytes) else str(raw_acc)
            )
            pfam_acc = acc_str.split(".")[0].strip()
            if pfam_acc not in pfam_to_domain:
                continue

            dom_name, dom_type = pfam_to_domain[pfam_acc]
            pipeline = pyhmmer.plan7.Pipeline(alphabet=alphabet, E=evalue_threshold)
            top_hits = pipeline.search_hmm(hmm, block)

            for hit in top_hits:
                if hit.evalue <= evalue_threshold:
                    hit_id = (
                        hit.name.decode("utf-8")
                        if isinstance(hit.name, bytes)
                        else str(hit.name)
                    )
                    if hit_id in results:
                        hit_obj = SMIPSDomainHit(
                            gene_id=hit_id,
                            domain_name=dom_name,
                            domain_type=dom_type,
                            pfam_acc=pfam_acc,
                            start=0,
                            end=0,
                            score=float(hit.score),
                            evalue=float(hit.evalue),
                        )
                        results[hit_id].append(hit_obj)

    return results


def classify_smips_anchor(domains: set[str]) -> str | None:
    """Classify protein into SMIPS anchor enzyme type based on official rules.

    Rules from Wolf et al., Bioinformatics (2016) and smips.pl:
    - PKS: KS + AT + PP
      - If also A or C -> NRPS-PKS hybrid
    - NRPS: A + C + PP
      - If also KS or AT or Cyc or KR or DH or ER -> NRPS-PKS hybrid
    - Prenyltransferase -> DMATS
      - If PKS + NRPS -> DMATS-NRPS-PKS hybrid
      - If PKS -> DMATS-PKS hybrid
    - Incomplete/minimal forms:
      - KS-only
      - C-only
      - trans-AT (only AT)
      - PKS-like (>= 2 PKS domains)
      - NRPS-like (>= 2 NRPS domains)
    """
    has_ks = "KS" in domains
    has_at = "AT" in domains
    has_pp = "PP" in domains
    has_a = "A" in domains
    has_c = "C" in domains
    has_dmat = "Prenyltransferase" in domains

    pks_mods = {"KS", "AT", "Cyc", "KR", "DH", "ER"}
    has_any_pks = any(d in domains for d in pks_mods)
    has_any_nrps = "A" in domains or "C" in domains

    # 1. Complete PKS
    if has_ks and has_at and has_pp:
        if has_a or has_c:
            return "NRPS-PKS hybrid"
        return "PKS"

    # 2. Complete NRPS
    if has_a and has_c and has_pp:
        if has_any_pks:
            return "NRPS-PKS hybrid"
        return "NRPS"

    # 3. Prenyltransferase / DMATS
    if has_dmat:
        if has_any_pks and has_any_nrps:
            return "DMATS-NRPS-PKS hybrid"
        if has_any_pks:
            return "DMATS-PKS hybrid"
        if has_any_nrps:
            return "DMATS-NRPS hybrid"
        return "DMATS"

    # 4. Partial forms
    if has_ks and not (has_at or has_pp or has_a or has_c):
        return "KS-only"

    if has_c and not (has_ks or has_at or has_pp or has_a):
        return "C-only"

    if domains == {"AT"}:
        return "trans-AT"

    # Hybrid-like / PKS-like / NRPS-like
    pks_count = sum(
        1 for d in domains if d in {"KS", "AT", "Cyc", "KR", "DH", "ER", "PP"}
    )
    nrps_count = sum(1 for d in domains if d in {"A", "C", "PP"})

    if (
        pks_count >= 1
        and nrps_count >= 1
        and ("A" in domains or "C" in domains)
        and has_any_pks
    ):
        return "NRPS-PKS hybrid-like"
    if pks_count >= 2:
        return "PKS-like"
    if nrps_count >= 2:
        return "NRPS-like"

    return None


def find_smips_anchors(
    genome_data: GenomeData,
    hmm_path: Path | None = None,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
) -> list[SMIPSAnchor]:
    """Scan genome for secondary metabolite anchor genes using SMIPS domain rules."""
    active_hmm = hmm_path or get_smips_hmm_path()
    if not active_hmm or not active_hmm.is_file():
        raise RuntimeError(
            "Cannot run SMIPS anchor discovery without a valid HMM database."
        )

    proteins = [
        (cds.locus_tag, cds.protein_seq)
        for cds in genome_data.all_cds
        if cds.protein_seq
    ]
    domain_hits_by_gene = run_smips_pfam_scan(
        proteins, active_hmm, evalue_threshold=evalue_threshold
    )

    cds_map = {cds.locus_tag: cds for cds in genome_data.all_cds}
    anchors: list[SMIPSAnchor] = []

    for gene_id, hits in domain_hits_by_gene.items():
        if not hits:
            continue
        domain_set = {h.domain_name for h in hits}
        backbone_type = classify_smips_anchor(domain_set)
        if backbone_type:
            arch_str = "-".join(sorted(domain_set))
            cds = cds_map[gene_id]
            anchors.append(
                SMIPSAnchor(
                    cds=cds,
                    backbone_type=backbone_type,
                    domains=sorted(domain_set),
                    domain_hits=hits,
                    architecture=arch_str,
                )
            )

    return anchors


# ==============================================================================
# CASSIS Promoter Extraction & Motif Island Engine
# ==============================================================================


def extract_contig_promoters(
    contig_cds: list[CDSAnnotation],
    contig_rec: SeqRecord,
    upstream: int = DEFAULT_PROMOTER_UPSTREAM,
    downstream: int = DEFAULT_PROMOTER_DOWNSTREAM,
) -> list[PromoterInfo]:
    """Extract promoter sequences (-1000/+50 bp around TSS) respecting gene boundaries."""
    promoters: list[PromoterInfo] = []
    contig_len = len(contig_rec.seq)

    for i, cds in enumerate(contig_cds):
        strand = cds.strand
        is_bidirectional = False

        if strand == 1:
            # Positive strand: TSS is at cds.start
            # Check distance to previous CDS
            prev_cds = contig_cds[i - 1] if i > 0 else None
            max_upstream = upstream
            if prev_cds and prev_cds.end <= cds.start:
                intergenic = cds.start - prev_cds.end
                if intergenic < upstream:
                    max_upstream = max(10, intergenic)
                if prev_cds.strand == -1:
                    is_bidirectional = True

            p_start = max(0, cds.start - max_upstream)
            p_end = min(contig_len, cds.start + downstream)
            p_seq = str(contig_rec.seq[p_start:p_end])
        else:
            # Negative strand: TSS is at cds.end
            next_cds = contig_cds[i + 1] if i < len(contig_cds) - 1 else None
            max_upstream = upstream
            if next_cds and next_cds.start >= cds.end:
                intergenic = next_cds.start - cds.end
                if intergenic < upstream:
                    max_upstream = max(10, intergenic)
                if next_cds.strand == 1:
                    is_bidirectional = True

            p_start = max(0, cds.end - downstream)
            p_end = min(contig_len, cds.end + max_upstream)
            bioseq = contig_rec.seq[p_start:p_end]
            p_seq = str(bioseq.reverse_complement())

        promoters.append(
            PromoterInfo(
                gene_id=cds.locus_tag,
                contig_id=cds.contig_id,
                start=p_start,
                end=p_end,
                strand=strand,
                seq=p_seq,
                is_bidirectional=is_bidirectional,
            )
        )

    return promoters


def count_motif_hits(motif: str, seq: str) -> int:
    """Count non-overlapping occurrences of a DNA sequence motif or regex pattern."""
    if not motif or not seq:
        return 0
    clean_motif = motif.upper()
    clean_seq = seq.upper()
    return clean_seq.count(clean_motif)


def run_meme_motif_discovery(
    promoters: list[PromoterInfo],
    work_dir: Path,
    anchor_id: str,
) -> str | None:
    """Run MEME de novo motif discovery on interim promoter set if binary is available."""
    meme_bin = shutil.which("meme")
    if not meme_bin:
        return None

    run_dir = work_dir / f"meme_{anchor_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    fasta_path = run_dir / "promoters.fasta"

    with open(fasta_path, "w", encoding="utf-8") as fh:
        fh.writelines(f">{p.gene_id}\n{p.seq}\n" for p in promoters if len(p.seq) >= 20)

    out_dir = run_dir / "meme_out"
    cmd = [
        meme_bin,
        str(fasta_path),
        "-oc",
        str(out_dir),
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
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)
        meme_txt = out_dir / "meme.txt"
        if meme_txt.is_file():
            with open(meme_txt, encoding="utf-8") as fh:
                content = fh.read()
                match = re.search(r"Regular Expression\s*\n\s*([A-Za-z]+)", content)
                if match:
                    return match.group(1).strip()
    except (subprocess.SubprocessError, OSError):
        pass

    return None


def run_fimo_motif_scan(
    motif_str: str,
    all_promoters: list[PromoterInfo],
    work_dir: Path,
    pvalue_threshold: float = 0.00006,
) -> list[int] | None:
    """Scan genome-wide promoters using FIMO if available."""
    fimo_bin = shutil.which("fimo")
    if not fimo_bin:
        return None

    run_dir = work_dir / "fimo_scan"
    run_dir.mkdir(parents=True, exist_ok=True)
    fasta_path = run_dir / "all_promoters.fasta"

    with open(fasta_path, "w", encoding="utf-8") as fh:
        fh.writelines(f">{p.gene_id}\n{p.seq}\n" for p in all_promoters)

    # Construct minimal MEME motif file for FIMO
    meme_motif_file = run_dir / "query.meme"
    with open(meme_motif_file, "w", encoding="utf-8") as fh:
        fh.write("MEME version 4\n\nALPHABET= ACGT\n\nstrands: + -\n\n")
        fh.write(f"MOTIF CASSIS_{motif_str}\n")
        fh.write(
            f"letter-probability matrix: alength= 4 w= {len(motif_str)} nsites= 20 E= 1e-4\n"
        )
        for char in motif_str.upper():
            probs = {"A": "0.1", "C": "0.1", "G": "0.1", "T": "0.1"}
            if char in probs:
                probs[char] = "0.7"
            fh.write(f"  {probs['A']}  {probs['C']}  {probs['G']}  {probs['T']}\n")

    out_dir = run_dir / "fimo_out"
    cmd = [
        fimo_bin,
        "--oc",
        str(out_dir),
        "--thresh",
        str(pvalue_threshold),
        "--text",
        str(meme_motif_file),
        str(fasta_path),
    ]
    try:
        proc = subprocess.run(
            cmd, check=True, capture_output=True, text=True, timeout=60
        )
        hits_map: dict[str, int] = {p.gene_id: 0 for p in all_promoters}
        for line in proc.stdout.splitlines():
            if line.startswith("#") or not line.strip():
                continue
            cols = line.split("\t")
            if len(cols) >= 3:
                target_id = cols[2].strip()
                if target_id in hits_map:
                    hits_map[target_id] += 1
        return [hits_map[p.gene_id] for p in all_promoters]
    except (subprocess.SubprocessError, OSError):
        return None


def discover_consensus_kmer_motif(promoters: list[PromoterInfo], k: int = 8) -> str:
    """Lightweight consensus k-mer discovery when MEME suite is not installed."""
    kmer_counts: dict[str, int] = {}
    for p in promoters:
        seen_in_gene: set[str] = set()
        seq = p.seq.upper()
        for i in range(len(seq) - k + 1):
            kmer = seq[i : i + k]
            if "N" not in kmer and kmer not in seen_in_gene:
                seen_in_gene.add(kmer)
                kmer_counts[kmer] = kmer_counts.get(kmer, 0) + 1

    if not kmer_counts:
        return "CASSIS"

    best_kmer = max(kmer_counts.items(), key=lambda item: item[1])[0]
    return best_kmer


def predict_island_borders(
    anchor_idx: int,
    bs_per_promoter: list[int],
    max_gap_length: int = DEFAULT_GAP_LENGTH,
) -> tuple[int, int]:
    """CASSIS island-gap heuristic: scans upstream and downstream until gap limit exceeded."""
    n_promoters = len(bs_per_promoter)
    if n_promoters == 0:
        return (0, 0)

    # 1. Scan upstream
    start_idx = anchor_idx
    i = anchor_idx
    while i > 0:
        if bs_per_promoter[i - 1] > 0:
            start_idx = i - 1
            i -= 1
            continue

        # Check gap rule
        gap_span = 0
        found_island = False
        for gap in range(1, max_gap_length + 1):
            check_pos = (i - 1) - gap
            if check_pos >= 0 and bs_per_promoter[check_pos] > 0:
                gap_span = gap + 1
                found_island = True
                break

        if found_island:
            start_idx -= gap_span
            i -= gap_span
        else:
            break

    # 2. Scan downstream
    end_idx = anchor_idx
    i = anchor_idx
    while i < n_promoters - 1:
        if bs_per_promoter[i + 1] > 0:
            end_idx = i + 1
            i += 1
            continue

        gap_span = 0
        found_island = False
        for gap in range(1, max_gap_length + 1):
            check_pos = (i + 1) + gap
            if check_pos < n_promoters and bs_per_promoter[check_pos] > 0:
                gap_span = gap + 1
                found_island = True
                break

        if found_island:
            end_idx += gap_span
            i += gap_span
        else:
            break

    return (start_idx, end_idx)


def predict_cassis_cluster(
    anchor: SMIPSAnchor,
    contig_cds: list[CDSAnnotation],
    contig_promoters: list[PromoterInfo],
    work_dir: Path,
    gap_length: int = DEFAULT_GAP_LENGTH,
    max_frequency: float = DEFAULT_MAX_FREQUENCY,
) -> CASSISCluster | None:
    """Predict BGC cluster boundaries for an anchor gene using promoter motif islands."""
    anchor_tag = anchor.cds.locus_tag
    anchor_idx = next(
        (i for i, c in enumerate(contig_cds) if c.locus_tag == anchor_tag), -1
    )
    if anchor_idx == -1:
        return None

    # Determine interim promoter set around anchor (default +- 6 genes)
    min_idx = max(0, anchor_idx - DEFAULT_MIN_FLANKING_GENES)
    max_idx = min(len(contig_cds) - 1, anchor_idx + DEFAULT_MIN_FLANKING_GENES)
    interim_promoters = contig_promoters[min_idx : max_idx + 1]

    # De novo motif discovery (MEME or consensus k-mer fallback)
    motif_str = run_meme_motif_discovery(interim_promoters, work_dir, anchor_tag)
    method_name = "MEME+FIMO" if motif_str else "consensus_kmer"
    if not motif_str:
        motif_str = discover_consensus_kmer_motif(interim_promoters)

    # Scan genome-wide promoters
    bs_counts = run_fimo_motif_scan(motif_str, contig_promoters, work_dir)
    if bs_counts is None:
        bs_counts = [count_motif_hits(motif_str, p.seq) for p in contig_promoters]

    # Frequency check: reject motif if it appears in > 14% of genome promoters
    total_promoters = len(contig_promoters)
    hit_promoters = sum(1 for c in bs_counts if c > 0)
    freq = hit_promoters / total_promoters if total_promoters > 0 else 0.0

    if freq > max_frequency and total_promoters >= 20:
        # Fallback to syntenic distance window if motif is non-specific
        method_name = "syntenic_fallback"
        start_idx = max(0, anchor_idx - 3)
        end_idx = min(len(contig_cds) - 1, anchor_idx + 3)
    else:
        start_idx, end_idx = predict_island_borders(
            anchor_idx, bs_counts, max_gap_length=gap_length
        )

    # Ensure anchor is contained within cluster
    start_idx = min(start_idx, anchor_idx)
    end_idx = max(end_idx, anchor_idx)

    cluster_cds = contig_cds[start_idx : end_idx + 1]
    c_start = cluster_cds[0].start
    c_end = cluster_cds[-1].end

    score = 1.0 - min(1.0, freq)

    return CASSISCluster(
        cluster_id=f"{anchor.cds.contig_id}_{anchor_tag}_cassis",
        sample="",
        contig=anchor.cds.contig_id,
        anchor_gene=anchor_tag,
        anchor_type=anchor.backbone_type,
        start=c_start,
        end=c_end,
        start_gene=cluster_cds[0].locus_tag,
        end_gene=cluster_cds[-1].locus_tag,
        score=score,
        motif_consensus=motif_str,
        method=method_name,
        cds_features=cluster_cds,
    )


# ==============================================================================
# Export Cluster Artifacts (BiG-SCAPE Compatibility)
# ==============================================================================


def export_cassis_artifacts(
    clusters: list[CASSISCluster],
    anchors: list[SMIPSAnchor],
    genome_data: GenomeData,
    output_dir: Path,
) -> None:
    """Generate BiG-SCAPE compliant GenBank, FASTA, GFF3, TSV, and JSON files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    sample_name = genome_data.sample_name

    summary_rows: list[dict[str, Any]] = []

    for cluster in clusters:
        cid = cluster.cluster_id
        contig_rec = genome_data.records.get(cluster.contig)
        if not contig_rec:
            continue

        c_len = cluster.end - cluster.start
        cluster_seq = contig_rec.seq[cluster.start : cluster.end]

        # 1. FASTA output
        fna_file = output_dir / f"{cid}.fna"
        with open(fna_file, "w", encoding="utf-8") as fh:
            fh.write(
                f">{cid} {cluster.contig}:{cluster.start + 1}-{cluster.end} anchor={cluster.anchor_gene} type={cluster.anchor_type}\n"
            )
            str_seq = str(cluster_seq)
            fh.writelines(
                str_seq[i : i + 80] + "\n" for i in range(0, len(str_seq), 80)
            )

        # 2. GenBank output (BiG-SCAPE compatible)
        rec = SeqRecord(
            Seq(str(cluster_seq)),
            id=cid,
            name=cid[:16],
            description=f"CASSIS predicted BGC {cid} ({cluster.anchor_type})",
        )
        rec.annotations["molecule_type"] = "DNA"
        rec.annotations["date"] = "01-JAN-2026"
        rec.annotations["topology"] = "linear"

        # Add region feature
        region_feat = SeqFeature(
            FeatureLocation(0, c_len, strand=1),
            type="region",
            qualifiers={
                "tool": ["CASSIS"],
                "anchor": [cluster.anchor_gene],
                "product": [cluster.anchor_type],
                "motif": [cluster.motif_consensus],
                "method": [cluster.method],
                "score": [f"{cluster.score:.4f}"],
            },
        )
        rec.features.append(region_feat)

        # Add CDS features with BiG-SCAPE tags
        for cds in cluster.cds_features:
            rel_start = max(0, cds.start - cluster.start)
            rel_end = min(c_len, cds.end - cluster.start)
            if rel_end <= rel_start:
                continue

            is_anchor = cds.locus_tag == cluster.anchor_gene
            quals = {
                "locus_tag": [cds.locus_tag],
                "protein_id": [cds.protein_id],
                "product": [cds.product or "hypothetical protein"],
                "translation": [cds.protein_seq],
                "gene_kind": ["biosynthetic" if is_anchor else "other"],
                "gene_functions": [
                    f"biosynthetic (rule-based-clusters) CASSIS: {cluster.anchor_type}"
                    if is_anchor
                    else f"biosynthetic-additional CASSIS: {cluster.motif_consensus}"
                ],
            }
            cds_feat = SeqFeature(
                FeatureLocation(rel_start, rel_end, strand=cds.strand),
                type="CDS",
                qualifiers=quals,
            )
            rec.features.append(cds_feat)

        gbk_file = output_dir / f"{cid}.gbk"
        with open(gbk_file, "w", encoding="utf-8") as fh:
            SeqIO.write(rec, fh, "genbank")

        # 3. GFF3 output
        gff_file = output_dir / f"{cid}.gff"
        with open(gff_file, "w", encoding="utf-8") as fh:
            fh.write("##gff-version 3\n")
            fh.write(
                f"{cluster.contig}\tCASSIS\tregion\t{cluster.start + 1}\t{cluster.end}\t{cluster.score:.4f}\t.\t.\tID={cid};anchor={cluster.anchor_gene};product={cluster.anchor_type}\n"
            )
            for cds in cluster.cds_features:
                strand_c = "+" if cds.strand == 1 else "-"
                fh.write(
                    f"{cluster.contig}\tCASSIS\tCDS\t{cds.start + 1}\t{cds.end}\t.\t{strand_c}\t0\tID={cds.locus_tag};Parent={cid}\n"
                )

        genes_str = ",".join(c.locus_tag for c in cluster.cds_features)
        summary_rows.append(
            {
                "sample": sample_name,
                "cluster_id": cid,
                "contig": cluster.contig,
                "start": cluster.start + 1,
                "end": cluster.end,
                "length_bp": c_len,
                "anchor_gene": cluster.anchor_gene,
                "anchor_type": cluster.anchor_type,
                "gene_count": len(cluster.cds_features),
                "genes": genes_str,
                "motif_consensus": cluster.motif_consensus,
                "method": cluster.method,
                "score": f"{cluster.score:.4f}",
                "gbk_file": gbk_file.name,
            }
        )

    # 4. Summary TSV & JSON
    tsv_out = output_dir / f"{sample_name}_cassis_summary.tsv"
    fieldnames = [
        "sample",
        "cluster_id",
        "contig",
        "start",
        "end",
        "length_bp",
        "anchor_gene",
        "anchor_type",
        "gene_count",
        "genes",
        "motif_consensus",
        "method",
        "score",
        "gbk_file",
    ]
    with open(tsv_out, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        for row in summary_rows:
            writer.writerow(row)

    json_out = output_dir / f"{sample_name}_cassis_summary.json"
    with open(json_out, "w", encoding="utf-8") as fh:
        json.dump(summary_rows, fh, indent=2)

    # 5. SMIPS Anchors Summary TSV & JSON
    smips_rows = [
        {
            "sample": sample_name,
            "gene_id": a.cds.locus_tag,
            "contig": a.cds.contig_id,
            "start": a.cds.start + 1,
            "end": a.cds.end,
            "backbone_type": a.backbone_type,
            "domains": ",".join(a.domains),
            "architecture": a.architecture,
        }
        for a in anchors
    ]
    smips_tsv = output_dir / f"{sample_name}_smips_summary.tsv"
    with open(smips_tsv, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "sample",
                "gene_id",
                "contig",
                "start",
                "end",
                "backbone_type",
                "domains",
                "architecture",
            ],
            delimiter="\t",
        )
        writer.writeheader()
        for r in smips_rows:
            writer.writerow(r)

    smips_json = output_dir / f"{sample_name}_smips_summary.json"
    with open(smips_json, "w", encoding="utf-8") as fh:
        json.dump(smips_rows, fh, indent=2)


# ==============================================================================
# Pipeline Runners
# ==============================================================================


def is_cassis_complete(result_dir: Path) -> bool:
    """Check whether CASSIS execution finished and produced summary outputs."""
    res = Path(result_dir)
    if not res.is_dir():
        return False
    tsv_files = list(res.glob("*_cassis_summary.tsv"))
    json_files = list(res.glob("*_cassis_summary.json"))
    return len(tsv_files) > 0 and len(json_files) > 0


def is_smips_complete(result_dir: Path, sample_name: str | None = None) -> bool:
    """Check whether SMIPS execution finished and produced summary outputs."""
    res = Path(result_dir)
    if not res.is_dir():
        return False
    if sample_name:
        return (res / f"{sample_name}_smips_summary.tsv").is_file()
    return len(list(res.glob("*_smips_summary.tsv"))) > 0


def run_smips(
    input_path: str | Path,
    output_dir: str | Path = "results/smips",
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Execute SMIPS secondary metabolite anchor discovery on a genome."""
    sample_out = resolve_tool_output_dir(
        input_path, output_dir, "smips", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_out.parent.name
    display_name = f"SMIPS ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    if is_smips_complete(sample_out, sample_name):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed SMIPS output: {sample_out}",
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

    prepare_cassis(reporter=None)
    genome_data = parse_genome_inputs(input_path)

    if reporter and log_file:
        reporter.progress(
            f"Scanning {len(genome_data.all_cds)} CDS across {len(genome_data.records)} contig(s) (E <= {evalue_threshold})",
            log_file=log_file,
        )

    anchors = find_smips_anchors(genome_data, evalue_threshold=evalue_threshold)

    if reporter and log_file:
        for a in anchors:
            reporter.record(
                log_file,
                f"SMIPS anchor: locus_tag={a.cds.locus_tag}, type={a.backbone_type}, "
                f"contig={a.cds.contig_id}, span={a.cds.start + 1}-{a.cds.end}, "
                f"domains={','.join(a.domains)}, evalue={a.evalue:.2e}",
            )
        reporter.progress(
            f"Detected {len(anchors)} secondary metabolite anchor gene(s)",
            log_file=log_file,
        )

    # Export SMIPS summary
    smips_rows = [
        {
            "sample": genome_data.sample_name,
            "gene_id": a.cds.locus_tag,
            "contig": a.cds.contig_id,
            "start": a.cds.start + 1,
            "end": a.cds.end,
            "backbone_type": a.backbone_type,
            "domains": ",".join(a.domains),
            "architecture": a.architecture,
        }
        for a in anchors
    ]
    smips_tsv = sample_out / f"{genome_data.sample_name}_smips_summary.tsv"
    with open(smips_tsv, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "sample",
                "gene_id",
                "contig",
                "start",
                "end",
                "backbone_type",
                "domains",
                "architecture",
            ],
            delimiter="\t",
        )
        writer.writeheader()
        for r in smips_rows:
            writer.writerow(r)

    if reporter and log_file:
        reporter.progress(
            f"Results exported to {sample_out}",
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


def run_cassis(
    input_path: str | Path,
    output_dir: str | Path = "results/cassis",
    gap_length: int = DEFAULT_GAP_LENGTH,
    max_frequency: float = DEFAULT_MAX_FREQUENCY,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Execute CASSIS promoter-motif BGC prediction on a genome directory.

    Pre-flight verification ensures models and databases exist; zero downloads occur.
    """
    input_p = Path(input_path).expanduser().resolve()
    sample_out = resolve_tool_output_dir(
        input_p, output_dir, "cassis", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_out.parent.name
    display_name = f"CASSIS ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    if is_cassis_complete(sample_out):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed CASSIS output: {sample_out}",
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

    # Pre-flight check (Strictly zero downloads during runtime, verify silently)
    prepare_cassis(reporter=None)

    genome_data = parse_genome_inputs(input_p)

    if reporter and log_file:
        reporter.progress(
            f"Input: {len(genome_data.records)} contig(s), {len(genome_data.all_cds)} CDS features",
            log_file=log_file,
        )

    anchors = find_smips_anchors(genome_data, evalue_threshold=evalue_threshold)

    if reporter and log_file:
        for a in anchors:
            reporter.record(
                log_file,
                f"SMIPS anchor: locus_tag={a.cds.locus_tag}, type={a.backbone_type}, "
                f"contig={a.cds.contig_id}, span={a.cds.start + 1}-{a.cds.end}, "
                f"domains={','.join(a.domains)}, evalue={a.evalue:.2e}",
            )
        reporter.progress(
            f"SMIPS anchor detection: {len(anchors)} anchor gene(s) found",
            log_file=log_file,
        )

    all_clusters: list[CASSISCluster] = []
    work_dir = sample_out / ".cassis_work"
    work_dir.mkdir(parents=True, exist_ok=True)

    # Group anchors by contig
    anchors_by_contig: dict[str, list[SMIPSAnchor]] = {}
    for a in anchors:
        anchors_by_contig.setdefault(a.cds.contig_id, []).append(a)

    for contig_id, contig_anchors in anchors_by_contig.items():
        contig_cds = genome_data.cds_by_contig.get(contig_id, [])
        contig_rec = genome_data.records.get(contig_id)
        if not contig_cds or not contig_rec:
            continue

        contig_promoters = extract_contig_promoters(contig_cds, contig_rec)

        for anchor in contig_anchors:
            cluster = predict_cassis_cluster(
                anchor=anchor,
                contig_cds=contig_cds,
                contig_promoters=contig_promoters,
                work_dir=work_dir,
                gap_length=gap_length,
                max_frequency=max_frequency,
            )
            if cluster:
                cluster.sample = sample_name
                all_clusters.append(cluster)

    # Clean temporary working directory
    shutil.rmtree(work_dir, ignore_errors=True)

    # Renumber cluster IDs sequentially
    for idx, c in enumerate(all_clusters, start=1):
        c.cluster_id = f"{sample_name}_cassis_cluster_{idx:03d}"

    if reporter and log_file:
        for c in all_clusters:
            reporter.record(
                log_file,
                f"CASSIS cluster: id={c.cluster_id}, contig={c.contig}, span={c.start + 1}-{c.end}, "
                f"genes={len(c.cds_features)}, anchor={c.anchor_gene} ({c.anchor_type}), "
                f"motif={c.motif_consensus or 'none'}, score={c.score:.3f}",
            )
        reporter.progress(
            f"CASSIS motif prediction: delimited {len(all_clusters)} BGC cluster(s)",
            log_file=log_file,
        )

    export_cassis_artifacts(
        clusters=all_clusters,
        anchors=anchors,
        genome_data=genome_data,
        output_dir=sample_out,
    )

    if reporter and log_file:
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


# ==============================================================================
# BaseTool Registrations
# ==============================================================================


class CASSISTool(BaseTool):
    """Step 1 tool wrapper for CASSIS promoter-motif BGC discovery."""

    name = "cassis"
    step = 1
    step_name = "BGC Identification"
    description = "Promoter-motif & island-based fungal BGC discovery (CASSIS)"

    def check_dependencies(self) -> bool:
        missing = verify_cassis_dependencies()
        if missing:
            raise RuntimeError(
                "CASSIS dependencies or assets are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_cassis(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_cassis(reporter=reporter)

    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path,
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        tool_idx: int = 1,
        total_tools: int = 1,
        **kwargs: Any,
    ) -> Path:
        cassis_kwargs = dict(kwargs)
        gap_length = cassis_kwargs.pop(
            "cassis_gap_length", cassis_kwargs.pop("gap_length", DEFAULT_GAP_LENGTH)
        )
        max_frequency = cassis_kwargs.pop(
            "cassis_max_frequency",
            cassis_kwargs.pop("max_frequency", DEFAULT_MAX_FREQUENCY),
        )
        evalue_threshold = cassis_kwargs.pop(
            "cassis_evalue",
            cassis_kwargs.pop("evalue_threshold", DEFAULT_EVALUE_THRESHOLD),
        )
        return run_cassis(
            input_path=input_path,
            output_dir=output_dir,
            gap_length=gap_length,
            max_frequency=max_frequency,
            evalue_threshold=evalue_threshold,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **cassis_kwargs,
        )

    def is_complete(self, result_dir: Path) -> bool:
        return is_cassis_complete(result_dir)


class SMIPSTool(BaseTool):
    """Step 1 tool wrapper for SMIPS secondary metabolite anchor discovery."""

    name = "smips"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Secondary metabolite anchor gene & domain architecture predictor (SMIPS)"
    )

    def check_dependencies(self) -> bool:
        missing = verify_cassis_dependencies()
        if missing:
            raise RuntimeError(
                "SMIPS dependencies or assets are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_cassis(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_cassis(reporter=reporter)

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
        smips_kwargs = dict(kwargs)
        evalue_threshold = smips_kwargs.pop(
            "cassis_evalue",
            smips_kwargs.pop(
                "evalue", smips_kwargs.pop("evalue_threshold", DEFAULT_EVALUE_THRESHOLD)
            ),
        )
        return run_smips(
            input_path=input_path,
            output_dir=output_dir,
            evalue_threshold=evalue_threshold,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **smips_kwargs,
        )

    def is_complete(self, result_dir: Path) -> bool:
        res = Path(result_dir)
        return bool(res.is_dir() and list(res.glob("*_smips_summary.tsv")))


# Register tools automatically with ToolRegistry
registry.register(CASSISTool())
registry.register(SMIPSTool())
