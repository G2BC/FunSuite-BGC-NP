"""Supervised machine learning framework for fungal BGC discovery (TOUCAN).

Based on TOUCAN (Almeida et al., NAR Genomics and Bioinformatics, 2020, DOI: 10.1093/nargab/lqaa098).
TOUCAN predicts fungal Biosynthetic Gene Clusters using sliding amino acid windows,
heterogeneous biological features (Pfam protein domains, k-mers), and supervised classifiers
(Random Forest, Multilayer Perceptron, Logistic Regression) coupled with successive merge and
majority vote post-processing heuristics.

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
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, registry, resolve_tool_output_dir
from .reporting import PipelineReporter

# Default parameters matching Almeida et al. (2020)
DEFAULT_WINDOW_LENGTH = 7000  # amino acids
DEFAULT_WINDOW_OVERLAP = 0.50  # 50% overlap
DEFAULT_THRESHOLD = 0.50  # positive prediction confidence cutoff
DEFAULT_SUCCESSIVE = 1  # successive positive propagation distance
DEFAULT_CLASSIFIER = "randomforest"
DEFAULT_EVALUE_THRESHOLD = 1e-4
DEFAULT_MIN_GENES_PER_CLUSTER = 2

BENCHMARK_DATASET_URL = (
    "https://raw.githubusercontent.com/bioinfoUQAM/fungalbgcdata/master/pos50neg50.zip"
)


@dataclass(frozen=True)
class CDSFeature:
    """Represents a coding sequence (CDS) feature."""

    id: str
    contig: str
    start: int
    end: int
    strand: int  # 1 for +, -1 for -
    protein_id: str
    locus_tag: str
    product: str
    translation: str


@dataclass
class ContigData:
    """Holds contig sequence and its ordered list of CDS features."""

    contig_id: str
    sequence: str
    cds_list: list[CDSFeature] = field(default_factory=list)


@dataclass
class GenomeData:
    """Collection of contigs and annotations for an input sample."""

    sample_name: str
    contigs: dict[str, ContigData] = field(default_factory=dict)


@dataclass
class SlidingWindow:
    """A sliding window of contiguous genes across a contig."""

    window_id: str
    contig: str
    start_bp: int
    end_bp: int
    start_gene_idx: int
    end_gene_idx: int
    cds_features: list[CDSFeature]
    total_aa: int


@dataclass
class WindowPrediction:
    """Prediction result for a single sliding window."""

    window: SlidingWindow
    score: float
    is_positive: bool
    domains: list[str] = field(default_factory=list)


@dataclass
class TOUCANCluster:
    """Predicted Biosynthetic Gene Cluster."""

    cluster_id: str
    sample: str
    contig: str
    start: int
    end: int
    score: float
    cds_features: list[CDSFeature]
    pfam_domains: list[str]
    prediction_method: str

    @property
    def genes(self) -> list[CDSFeature]:
        """Alias for cds_features for compatibility with cluster interfaces."""
        return self.cds_features


def toucan_assets_dir() -> Path:
    """Directory where managed TOUCAN assets (models, vocabs, HMMs) are stored."""
    override = os.environ.get("FUNSUITE_TOUCAN_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "toucan"


def get_packaged_toucan_dir() -> Path | None:
    """Directory containing bundled pre-trained models and vocabs."""
    pkg_dir = Path(__file__).parent / "data" / "toucan"
    if pkg_dir.is_dir() and (pkg_dir / "toucan_vocab.json").is_file():
        return pkg_dir
    return None


def get_toucan_model_path(classifier: str = DEFAULT_CLASSIFIER) -> Path | None:
    """Locate the serialized model file (.joblib) for the specified classifier."""
    clf = classifier.lower().strip()
    if "mlp" in clf:
        model_name = "toucan_mlp.joblib"
    elif "logit" in clf or "logistic" in clf:
        model_name = "toucan_logit.joblib"
    else:
        model_name = "toucan_rf.joblib"

    # 1. Managed assets directory
    managed_path = toucan_assets_dir() / model_name
    if managed_path.is_file() and managed_path.stat().st_size > 0:
        return managed_path

    # 2. Packaged data directory
    pkg_dir = get_packaged_toucan_dir()
    if pkg_dir:
        pkg_path = pkg_dir / model_name
        if pkg_path.is_file() and pkg_path.stat().st_size > 0:
            return pkg_path

    return None


def get_toucan_vocab_path() -> Path | None:
    """Locate the feature vocabulary file (toucan_vocab.json)."""
    # 1. Managed assets directory
    managed_path = toucan_assets_dir() / "toucan_vocab.json"
    if managed_path.is_file() and managed_path.stat().st_size > 0:
        return managed_path

    # 2. Packaged data directory
    pkg_dir = get_packaged_toucan_dir()
    if pkg_dir:
        pkg_path = pkg_dir / "toucan_vocab.json"
        if pkg_path.is_file() and pkg_path.stat().st_size > 0:
            return pkg_path

    return None


def get_pfam_hmm_path() -> Path | None:
    """Locate a valid Pfam HMM database file on the local system."""
    # 1. Environment variable override
    env_hmm = os.environ.get("FUNSUITE_PFAM_HMM")
    if env_hmm and Path(env_hmm).is_file() and Path(env_hmm).stat().st_size > 0:
        return Path(env_hmm).resolve()

    # 2. TOUCAN managed assets directory
    assets = toucan_assets_dir()
    for candidate in [assets / "toucan_pfam.hmm", assets / "Pfam-A.hmm"]:
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate

    # 3. f-BGM assets directory
    fbgm_pfam = Path.home() / ".funsuite" / "fbgm" / "external_file" / "Pfam-A.hmm"
    if fbgm_pfam.is_file() and fbgm_pfam.stat().st_size > 0:
        return fbgm_pfam

    # 4. antiSMASH databases directory
    try:
        import antismash

        db_dir = Path(antismash.__file__).parent / "databases"
        if db_dir.is_dir():
            for hmm_candidate in db_dir.glob("**/Pfam-A.hmm"):
                if hmm_candidate.is_file() and hmm_candidate.stat().st_size > 0:
                    return hmm_candidate
    except (ImportError, OSError, AttributeError, RuntimeError):
        pass

    return None


def check_toucan_assets(classifier: str = DEFAULT_CLASSIFIER) -> bool:
    """Verify that model weights, vocabulary, and Pfam database exist locally."""
    model_path = get_toucan_model_path(classifier)
    vocab_path = get_toucan_vocab_path()
    pfam_path = get_pfam_hmm_path()

    has_model = model_path is not None and model_path.is_file()
    has_vocab = vocab_path is not None and vocab_path.is_file()
    has_pfam = pfam_path is not None and pfam_path.is_file()

    return has_model and has_vocab and has_pfam


def verify_toucan_dependencies(classifier: str = DEFAULT_CLASSIFIER) -> list[str]:
    """Inspect environment for required Python modules and asset files.

    Returns a list of error strings; empty if fully satisfied.
    """
    missing: list[str] = []
    required_modules = {
        "sklearn": "scikit-learn",
        "joblib": "joblib",
        "pyhmmer": "pyhmmer",
        "Bio": "biopython",
        "pandas": "pandas",
        "numpy": "numpy",
    }
    for mod, pkg in required_modules.items():
        if importlib.util.find_spec(mod) is None:
            missing.append(
                f"Missing Python package '{pkg}' (installed when the environment is created "
                "from environment.yml or workflow/envs/toucan.yaml; nothing is installed at run time)"
            )

    if not check_toucan_assets(classifier):
        assets = toucan_assets_dir()
        model_p = get_toucan_model_path(classifier)
        vocab_p = get_toucan_vocab_path()
        pfam_p = get_pfam_hmm_path()
        missing.append(
            f"TOUCAN assets missing in {assets} or package data:\n"
            f"  - Model ({classifier}): {'Found (' + str(model_p) + ')' if model_p else 'MISSING'}\n"
            f"  - Vocabulary: {'Found (' + str(vocab_p) + ')' if vocab_p else 'MISSING'}\n"
            f"  - Pfam HMM: {'Found (' + str(pfam_p) + ')' if pfam_p else 'MISSING'}\n"
            "Run 'funsuite setup' or 'funsuite bootstrap-toucan' during installation."
        )

    return missing


def prepare_toucan(
    reporter: PipelineReporter | None = None,
    classifier: str = DEFAULT_CLASSIFIER,
) -> None:
    """Pre-flight verification enforcing the Zero-Download rule before analysis.

    All downloads and configurations must occur during installation and NOT during initialization.
    If any dependency or asset is missing, halts immediately with an actionable error message.
    """
    missing = verify_toucan_dependencies(classifier)
    if missing:
        errors_str = "\n  - ".join(missing)
        raise RuntimeError(
            f"TOUCAN failed pre-flight verification:\n  - {errors_str}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-toucan' during installation."
        )

    if reporter:
        model_path = get_toucan_model_path(classifier)
        pfam_path = get_pfam_hmm_path()
        reporter.initialization(
            f"TOUCAN: classifier={classifier}, model={model_path}, pfam={pfam_path}"
        )


def bootstrap_toucan(
    reporter: PipelineReporter | None = None,
    assets_dir: str | Path | None = None,
    force_retrain: bool = False,
) -> Path:
    """Download, train, and configure TOUCAN models and database assets during installation.

    This function represents the INSTALLATION step. It guarantees that after completion,
    the pipeline will run completely offline without requiring downloads at initialization.
    """
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier

    target_dir = (
        Path(assets_dir).expanduser().resolve() if assets_dir else toucan_assets_dir()
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.initialization(f"Bootstrapping TOUCAN assets into {target_dir}")

    # 1. Copy bundled models and vocabulary if available and not forcing retrain
    pkg_dir = get_packaged_toucan_dir()
    if pkg_dir and not force_retrain:
        for fname in [
            "toucan_rf.joblib",
            "toucan_mlp.joblib",
            "toucan_logit.joblib",
            "toucan_vocab.json",
        ]:
            src = pkg_dir / fname
            dst = target_dir / fname
            if src.is_file() and not dst.is_file():
                shutil.copy2(src, dst)
        if reporter:
            reporter.initialization(
                f"Copied bundled TOUCAN model assets to {target_dir}"
            )

    # 2. If models or vocabulary are missing (or force_retrain requested), train from benchmark corpus
    vocab_file = target_dir / "toucan_vocab.json"
    rf_file = target_dir / "toucan_rf.joblib"
    if force_retrain or not vocab_file.is_file() or not rf_file.is_file():
        import zipfile

        zip_dest = target_dir / "pos50neg50.zip"
        if not zip_dest.is_file():
            msg = f"Downloading TOUCAN benchmark training dataset from {BENCHMARK_DATASET_URL}..."
            if reporter:
                reporter.initialization(msg)
            else:
                print(f"  ➜ {msg}")
            urllib.request.urlretrieve(BENCHMARK_DATASET_URL, zip_dest)

        if reporter:
            reporter.initialization(
                "Training TOUCAN classifiers on benchmark dataset..."
            )

        train_instances: list[tuple[str, int, Counter[str]]] = []
        with zipfile.ZipFile(zip_dest, "r") as z:
            for name in z.namelist():
                if name.startswith(
                    ("pos50neg50/train/", "pos50neg50/validation/")
                ) and name.endswith(".domains"):
                    label = 0 if "negative" in name else 1
                    lines = z.read(name).decode("utf-8").strip().split("\n")
                    inst_domains: Counter[str] = Counter()
                    for line in lines:
                        if line.startswith(">"):
                            continue
                        dom = line.split(".")[0].strip()
                        if dom:
                            inst_domains[dom] += 1
                    train_instances.append((name, label, inst_domains))

        all_domains = sorted({d for _, _, counts in train_instances for d in counts})
        import numpy as np

        X = np.zeros((len(train_instances), len(all_domains)), dtype=np.float32)
        y = np.array([label for _, label, _ in train_instances], dtype=np.int32)
        for i, (_, _, counts) in enumerate(train_instances):
            for j, dom in enumerate(all_domains):
                if dom in counts:
                    X[i, j] = counts[dom]

        # Train Random Forest
        rf = RandomForestClassifier(n_estimators=100, random_state=42)
        rf.fit(X, y)
        joblib.dump(rf, target_dir / "toucan_rf.joblib", compress=3)

        # Train MLP
        mlp = MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=500, random_state=42)
        mlp.fit(X, y)
        joblib.dump(mlp, target_dir / "toucan_mlp.joblib", compress=3)

        # Train Logit
        logit = LogisticRegression(max_iter=500, random_state=42)
        logit.fit(X, y)
        joblib.dump(logit, target_dir / "toucan_logit.joblib", compress=3)

        vocab_meta = {
            "feature_type": "domains",
            "domain_count": len(all_domains),
            "domains": all_domains,
            "source": "bioinfoUQAM/fungalbgcdata pos50neg50",
            "trained_instances": len(train_instances),
        }
        with open(vocab_file, "w", encoding="utf-8") as f:
            json.dump(vocab_meta, f, indent=2)

    # 3. Configure Pfam HMM database
    existing_pfam = get_pfam_hmm_path()
    target_hmm = target_dir / "toucan_pfam.hmm"
    if not target_hmm.is_file() and not (target_dir / "Pfam-A.hmm").is_file():
        if existing_pfam and existing_pfam.is_file():
            # Extract subset of TOUCAN Pfams from existing Pfam-A.hmm for fast scanning
            try:
                import pyhmmer

                with open(target_dir / "toucan_vocab.json", encoding="utf-8") as vf:
                    vocab_set = set(json.load(vf)["domains"])

                if reporter:
                    reporter.initialization(
                        f"Extracting {len(vocab_set)} TOUCAN Pfam profiles from {existing_pfam}..."
                    )

                with (
                    pyhmmer.plan7.HMMFile(existing_pfam) as hmm_file,
                    open(target_hmm, "wb") as out_f,
                ):
                    for hmm in hmm_file:
                        raw_acc = hmm.accession
                        acc_str = (
                            raw_acc.decode("utf-8")
                            if isinstance(raw_acc, bytes)
                            else str(raw_acc)
                        )
                        acc = acc_str.split(".")[0]
                        if acc in vocab_set:
                            hmm.write(out_f)
            except (OSError, ValueError, RuntimeError) as e:
                if reporter:
                    reporter.initialization(
                        f"Symlinking Pfam database {existing_pfam} as fallback: {e}"
                    )
                try:
                    os.symlink(existing_pfam, target_dir / "Pfam-A.hmm")
                except OSError:
                    shutil.copy2(existing_pfam, target_dir / "Pfam-A.hmm")
        else:
            # Download Pfam-A.hmm during setup if not present
            pfam_url = (
                "https://ftp.ebi.ac.uk/pub/databases/Pfam/current_release/Pfam-A.hmm.gz"
            )
            gz_path = target_dir / "Pfam-A.hmm.gz"
            msg = f"Downloading Pfam-A.hmm database from {pfam_url}..."
            if reporter:
                reporter.initialization(msg)
            else:
                print(f"  ➜ {msg}")
            urllib.request.urlretrieve(pfam_url, gz_path)
            with (
                gzip.open(gz_path, "rb") as gz_in,
                open(target_dir / "Pfam-A.hmm", "wb") as f_out,
            ):
                shutil.copyfileobj(gz_in, f_out)
            if gz_path.is_file():
                gz_path.unlink()

    if reporter:
        reporter.initialization(f"TOUCAN bootstrap complete in {target_dir}")

    return target_dir


def parse_genome_inputs(input_path: str | Path) -> GenomeData:
    """Parse genome contigs and CDS features from GenBank, or FASTA + GFF3."""
    path = Path(input_path).expanduser().resolve()
    sample_name = path.name

    if path.is_file():
        genome_folder = path.parent
        files = [path]
    else:
        genome_folder = path
        files = [p for p in genome_folder.iterdir() if p.is_file()]

    # 1. Search for GenBank files
    gbk_files = [p for p in files if p.suffix.lower() in (".gbff", ".gbk", ".genbank")]
    if gbk_files:
        best_gbk = max(gbk_files, key=lambda p: p.stat().st_size)
        return _parse_genbank_file(best_gbk, sample_name=sample_name)

    # 2. Search for FASTA + GFF
    fna_files = [p for p in files if p.suffix.lower() in (".fna", ".fasta", ".fa")]
    gff_files = [p for p in files if p.suffix.lower() in (".gff3", ".gff")]

    if fna_files and gff_files:
        best_fna = max(fna_files, key=lambda p: p.stat().st_size)
        best_gff = max(gff_files, key=lambda p: p.stat().st_size)
        return _parse_fasta_gff(best_fna, best_gff, sample_name=sample_name)

    raise ValueError(
        f"Could not find valid genome files in {genome_folder}. "
        "Provide either a GenBank file (.gbff/.gbk) or a FASTA (.fna) and GFF (.gff3) file."
    )


def _parse_genbank_file(gbk_path: Path, sample_name: str) -> GenomeData:
    """Extract contigs and CDS annotations from a GenBank file."""
    genome = GenomeData(sample_name=sample_name)

    records = list(SeqIO.parse(str(gbk_path), "genbank"))
    for record in records:
        contig_id = str(record.id)
        contig_seq = str(record.seq)
        cds_list: list[CDSFeature] = []

        for feature in record.features:
            if feature.type == "CDS":
                start = int(feature.location.start)
                end = int(feature.location.end)
                strand = int(feature.location.strand) if feature.location.strand else 1
                qualifiers = feature.qualifiers

                protein_id = qualifiers.get("protein_id", [""])[0]
                locus_tag = qualifiers.get("locus_tag", [qualifiers.get("gene", [""])])[
                    0
                ]
                if isinstance(locus_tag, list):
                    locus_tag = locus_tag[0] if locus_tag else ""
                product = qualifiers.get("product", [""])[0]
                translation = qualifiers.get("translation", [""])[0]

                if not translation:
                    # Translate from contig sequence
                    try:
                        extracted = feature.extract(record.seq)
                        translation = str(extracted.translate(to_stop=False)).rstrip(
                            "*"
                        )
                    except (KeyError, ValueError, TypeError):
                        translation = ""

                feat_id = locus_tag or protein_id or f"{contig_id}_{start}_{end}"
                cds = CDSFeature(
                    id=feat_id,
                    contig=contig_id,
                    start=start,
                    end=end,
                    strand=strand,
                    protein_id=protein_id or feat_id,
                    locus_tag=locus_tag or feat_id,
                    product=product,
                    translation=translation,
                )
                cds_list.append(cds)

        # Sort CDS features by genomic start coordinate
        cds_list.sort(key=lambda c: c.start)
        genome.contigs[contig_id] = ContigData(
            contig_id=contig_id,
            sequence=contig_seq,
            cds_list=cds_list,
        )

    return genome


def _parse_fasta_gff(fna_path: Path, gff_path: Path, sample_name: str) -> GenomeData:
    """Extract contigs and CDS annotations from FASTA and GFF3 files."""
    genome = GenomeData(sample_name=sample_name)

    for record in SeqIO.parse(str(fna_path), "fasta"):
        genome.contigs[str(record.id)] = ContigData(
            contig_id=str(record.id),
            sequence=str(record.seq),
            cds_list=[],
        )

    open_fn = gzip.open if gff_path.suffix == ".gz" else open
    with open_fn(gff_path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            cols = line.split("\t")
            if len(cols) < 9:
                continue
            seqid, _, ftype, start_s, end_s, _, strand_s, _, attrs_s = cols
            if ftype.lower() != "cds":
                continue

            contig_data = genome.contigs.get(seqid)
            if not contig_data:
                continue

            start = int(start_s) - 1  # 0-indexed
            end = int(end_s)
            strand = -1 if strand_s == "-" else 1

            attrs = {}
            for part in attrs_s.split(";"):
                part = part.strip()
                if "=" in part:
                    k, v = part.split("=", 1)
                    attrs[k.strip()] = v.strip()

            feat_id = attrs.get("ID", attrs.get("Name", f"{seqid}_{start}_{end}"))
            protein_id = attrs.get("protein_id", feat_id)
            locus_tag = attrs.get("locus_tag", attrs.get("gene", feat_id))
            product = attrs.get("product", "")

            # Extract and translate CDS sequence
            subseq = contig_data.sequence[start:end]
            from Bio.Seq import Seq

            bioseq = Seq(subseq)
            if strand == -1:
                bioseq = bioseq.reverse_complement()
            try:
                translation = str(bioseq.translate(to_stop=False)).rstrip("*")
            except (KeyError, ValueError, TypeError):
                translation = ""

            cds = CDSFeature(
                id=feat_id,
                contig=seqid,
                start=start,
                end=end,
                strand=strand,
                protein_id=protein_id,
                locus_tag=locus_tag,
                product=product,
                translation=translation,
            )
            contig_data.cds_list.append(cds)

    for cdata in genome.contigs.values():
        cdata.cds_list.sort(key=lambda c: c.start)

    return genome


def run_pfam_annotation(
    proteins: list[tuple[str, str]],
    hmm_path: Path,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
) -> dict[str, list[str]]:
    """Scan protein sequences against Pfam HMMs using PyHMMER."""
    import pyhmmer

    protein_domains: dict[str, list[str]] = {pid: [] for pid, _ in proteins}
    if not proteins or not hmm_path.is_file():
        return protein_domains

    # Build pyhmmer DigitalSequence records
    alphabet = pyhmmer.easel.Alphabet.amino()
    easel_seqs = []
    for pid, seq_str in proteins:
        clean_seq = seq_str.replace("*", "").strip().upper()
        if not clean_seq:
            continue
        try:
            seq_bytes = clean_seq.encode("ascii")
            easel_seq = pyhmmer.easel.TextSequence(
                name=pid.encode("utf-8"),
                sequence=seq_bytes,
            ).digitize(alphabet)
            easel_seqs.append(easel_seq)
        except (ValueError, TypeError, KeyError, UnicodeEncodeError):
            continue

    if not easel_seqs:
        return protein_domains

    vocab_set: set[str] | None = None
    vocab_p = get_toucan_vocab_path()
    if vocab_p and vocab_p.is_file():
        try:
            with open(vocab_p, encoding="utf-8") as vf:
                vocab_set = set(json.load(vf).get("domains", []))
        except (OSError, ValueError, json.JSONDecodeError, KeyError):
            vocab_set = None

    def _iter_hmms(hmm_f: Any):
        for hmm in hmm_f:
            if vocab_set:
                raw_acc = hmm.accession or hmm.name
                acc_str = (
                    raw_acc.decode("utf-8")
                    if isinstance(raw_acc, bytes)
                    else str(raw_acc)
                )
                if acc_str.split(".")[0] not in vocab_set:
                    continue
            yield hmm

    with pyhmmer.plan7.HMMFile(str(hmm_path)) as hmm_file:
        for top_hits in pyhmmer.hmmsearch(_iter_hmms(hmm_file), easel_seqs, cpus=4):
            query = getattr(top_hits, "query", None)
            raw_acc = None
            if query is not None:
                raw_acc = getattr(query, "accession", None) or getattr(
                    query, "name", None
                )
            if not raw_acc:
                raw_acc = getattr(top_hits, "query_accession", None) or getattr(
                    top_hits, "query_name", None
                )
            acc_str = (
                raw_acc.decode("utf-8") if isinstance(raw_acc, bytes) else str(raw_acc)
            )
            pfam_acc = acc_str.split(".")[0].strip()

            for hit in top_hits:
                if hit.evalue <= evalue_threshold:
                    hit_id = (
                        hit.name.decode("utf-8")
                        if isinstance(hit.name, bytes)
                        else str(hit.name)
                    )
                    if hit_id in protein_domains:
                        protein_domains[hit_id].append(pfam_acc)

    return protein_domains


def generate_sliding_windows(
    cds_list: list[CDSFeature],
    window_length_aa: int = DEFAULT_WINDOW_LENGTH,
    overlap_fraction: float = DEFAULT_WINDOW_OVERLAP,
) -> list[SlidingWindow]:
    """Generate overlapping sliding windows across an ordered list of CDS features."""
    windows: list[SlidingWindow] = []
    if not cds_list:
        return windows

    total_genes = len(cds_list)
    step_aa = max(1, int(window_length_aa * (1.0 - overlap_fraction)))

    curr_start_idx = 0
    window_num = 1

    while curr_start_idx < total_genes:
        accum_aa = 0
        end_idx = curr_start_idx

        while end_idx < total_genes:
            gene_len = len(cds_list[end_idx].translation)
            accum_aa += max(1, gene_len)
            end_idx += 1
            if accum_aa >= window_length_aa:
                break

        window_cds = cds_list[curr_start_idx:end_idx]
        start_bp = min(c.start for c in window_cds)
        end_bp = max(c.end for c in window_cds)
        contig = window_cds[0].contig

        win = SlidingWindow(
            window_id=f"{contig}_win_{window_num:04d}",
            contig=contig,
            start_bp=start_bp,
            end_bp=end_bp,
            start_gene_idx=curr_start_idx,
            end_gene_idx=end_idx - 1,
            cds_features=window_cds,
            total_aa=accum_aa,
        )
        windows.append(win)
        window_num += 1

        # Calculate next starting index based on step_aa
        stepped_aa = 0
        next_start_idx = curr_start_idx + 1
        for idx in range(curr_start_idx, end_idx):
            stepped_aa += max(1, len(cds_list[idx].translation))
            if stepped_aa >= step_aa:
                next_start_idx = idx + 1
                break

        if next_start_idx <= curr_start_idx:
            curr_start_idx += 1
        else:
            curr_start_idx = next_start_idx

    return windows


def predict_sliding_windows(
    windows: list[SlidingWindow],
    protein_domains: dict[str, list[str]],
    model_path: Path,
    vocab_path: Path,
    threshold: float = DEFAULT_THRESHOLD,
) -> list[WindowPrediction]:
    """Score each sliding window using the loaded TOUCAN model."""
    import joblib
    import numpy as np

    with open(vocab_path, encoding="utf-8") as f:
        vocab_meta = json.load(f)
    vocab_domains = vocab_meta["domains"]
    dom_to_idx = {dom: i for i, dom in enumerate(vocab_domains)}

    model = joblib.load(model_path)

    # Build feature matrix
    X = np.zeros((len(windows), len(vocab_domains)), dtype=np.float32)
    window_domains_list: list[list[str]] = []

    for i, win in enumerate(windows):
        win_doms: list[str] = []
        for cds in win.cds_features:
            doms = protein_domains.get(cds.id, [])
            win_doms.extend(doms)
            for dom in doms:
                idx = dom_to_idx.get(dom)
                if idx is not None:
                    X[i, idx] += 1.0
        window_domains_list.append(win_doms)

    # Predict probabilities
    if hasattr(model, "predict_proba"):
        probs = model.predict_proba(X)[:, 1]
    elif hasattr(model, "decision_function"):
        raw = model.decision_function(X)
        probs = 1.0 / (1.0 + np.exp(-raw))
    else:
        preds = model.predict(X)
        probs = preds.astype(np.float32)

    predictions: list[WindowPrediction] = []
    for i, win in enumerate(windows):
        score = float(probs[i])
        is_pos = score >= threshold
        predictions.append(
            WindowPrediction(
                window=win,
                score=score,
                is_positive=is_pos,
                domains=window_domains_list[i],
            )
        )

    return predictions


def apply_successive_merge(
    predictions: list[WindowPrediction],
    threshold: float = DEFAULT_THRESHOLD,
    successive: int = DEFAULT_SUCCESSIVE,
) -> list[WindowPrediction]:
    """Propagate positive confidence to successive windows per Almeida et al. (2020)."""
    if successive <= 0 or not predictions:
        return predictions

    results: list[WindowPrediction] = []
    succ_remaining = 0

    for pred in predictions:
        if pred.score >= threshold:
            results.append(pred)
            succ_remaining = successive
        elif succ_remaining > 0:
            last_score = results[-1].score if results else pred.score
            results.append(
                WindowPrediction(
                    window=pred.window,
                    score=last_score,
                    is_positive=True,
                    domains=pred.domains,
                )
            )
            succ_remaining -= 1
        else:
            results.append(pred)

    return results


def apply_majority_vote(
    predictions: list[WindowPrediction],
    contig_cds: list[CDSFeature],
    threshold: float = DEFAULT_THRESHOLD,
    min_genes: int = DEFAULT_MIN_GENES_PER_CLUSTER,
    sample_name: str = "sample",
) -> list[TOUCANCluster]:
    """Compute per-gene majority score across overlapping windows and identify BGC clusters."""
    clusters: list[TOUCANCluster] = []
    if not predictions or not contig_cds:
        return clusters

    # Map gene ID to list of scores from windows covering it
    gene_scores: dict[str, list[float]] = {cds.id: [] for cds in contig_cds}
    gene_domains: dict[str, set[str]] = {cds.id: set() for cds in contig_cds}

    for pred in predictions:
        for cds in pred.window.cds_features:
            if cds.id in gene_scores:
                gene_scores[cds.id].append(pred.score)
                gene_domains[cds.id].update(pred.domains)

    # Average score per gene
    gene_avg: dict[str, float] = {}
    for gid, scores in gene_scores.items():
        gene_avg[gid] = sum(scores) / len(scores) if scores else 0.0

    # Group consecutive positive genes
    curr_cluster_cds: list[CDSFeature] = []
    curr_scores: list[float] = []

    cluster_idx = 1
    contig_id = contig_cds[0].contig

    for cds in contig_cds:
        score = gene_avg.get(cds.id, 0.0)
        if score >= threshold:
            curr_cluster_cds.append(cds)
            curr_scores.append(score)
        else:
            if len(curr_cluster_cds) >= min_genes:
                c_start = min(c.start for c in curr_cluster_cds)
                c_end = max(c.end for c in curr_cluster_cds)
                c_score = sum(curr_scores) / len(curr_scores)
                all_doms = sorted(
                    {d for c in curr_cluster_cds for d in gene_domains.get(c.id, set())}
                )

                cid = f"{sample_name}_toucan_cluster_{cluster_idx:03d}"
                clusters.append(
                    TOUCANCluster(
                        cluster_id=cid,
                        sample=sample_name,
                        contig=contig_id,
                        start=c_start,
                        end=c_end,
                        score=c_score,
                        cds_features=list(curr_cluster_cds),
                        pfam_domains=all_doms,
                        prediction_method="majority_vote",
                    )
                )
                cluster_idx += 1

            curr_cluster_cds = []
            curr_scores = []

    # Final trailing cluster
    if len(curr_cluster_cds) >= min_genes:
        c_start = min(c.start for c in curr_cluster_cds)
        c_end = max(c.end for c in curr_cluster_cds)
        c_score = sum(curr_scores) / len(curr_scores)
        all_doms = sorted(
            {d for c in curr_cluster_cds for d in gene_domains.get(c.id, set())}
        )

        cid = f"{sample_name}_toucan_cluster_{cluster_idx:03d}"
        clusters.append(
            TOUCANCluster(
                cluster_id=cid,
                sample=sample_name,
                contig=contig_id,
                start=c_start,
                end=c_end,
                score=c_score,
                cds_features=list(curr_cluster_cds),
                pfam_domains=all_doms,
                prediction_method="majority_vote",
            )
        )

    return clusters


def export_toucan_clusters(
    clusters: list[TOUCANCluster],
    genome_data: GenomeData,
    output_dir: Path,
) -> None:
    """Export standardized cluster GenBank (.gbk), FASTA (.fna), GFF3 (.gff), and summaries."""
    output_dir.mkdir(parents=True, exist_ok=True)
    sample_name = genome_data.sample_name

    summary_rows = []

    for cluster in clusters:
        cid = cluster.cluster_id
        contig_data = genome_data.contigs.get(cluster.contig)
        if not contig_data:
            continue

        c_start = cluster.start
        c_end = cluster.end
        length_bp = c_end - c_start

        # 1. FASTA output
        cluster_seq = contig_data.sequence[c_start:c_end]
        fna_path = output_dir / f"{cid}.fna"
        with open(fna_path, "w", encoding="utf-8") as fh:
            fh.write(
                f">{cid} {cluster.contig}:{c_start + 1}-{c_end} length={length_bp} score={cluster.score:.4f}\n"
            )
            fh.writelines(
                cluster_seq[i : i + 80] + "\n" for i in range(0, len(cluster_seq), 80)
            )

        # 2. GenBank output (BiG-SCAPE compatible)
        rec = SeqRecord(
            from_string_to_seq(cluster_seq),
            id=cid,
            name=cid[:16],
            description=f"TOUCAN predicted BGC {cid} on {cluster.contig}:{c_start + 1}-{c_end}",
        )
        rec.annotations["molecule_type"] = "DNA"
        rec.annotations["date"] = "01-JAN-2026"
        rec.annotations["topology"] = "linear"

        # Add region feature
        region_feat = SeqFeature(
            FeatureLocation(0, length_bp, strand=1),
            type="region",
            qualifiers={
                "tool": ["TOUCAN"],
                "score": [f"{cluster.score:.4f}"],
                "product": ["biosynthetic gene cluster"],
            },
        )
        rec.features.append(region_feat)

        # Add CDS features with BiG-SCAPE tags
        for cds in cluster.cds_features:
            rel_start = max(0, cds.start - c_start)
            rel_end = min(length_bp, cds.end - c_start)
            if rel_end <= rel_start:
                continue

            cds_feat = SeqFeature(
                FeatureLocation(rel_start, rel_end, strand=cds.strand),
                type="CDS",
                qualifiers={
                    "locus_tag": [cds.locus_tag or cds.id],
                    "protein_id": [cds.protein_id or cds.id],
                    "product": [cds.product or "hypothetical protein"],
                    "translation": [cds.translation],
                    "gene_kind": ["biosynthetic"],
                    "gene_functions": [
                        f"biosynthetic (rule-based-clusters) TOUCAN: score={cluster.score:.4f}"
                    ],
                },
            )
            rec.features.append(cds_feat)

        gbk_path = output_dir / f"{cid}.gbk"
        with open(gbk_path, "w", encoding="utf-8") as fh:
            SeqIO.write(rec, fh, "genbank")

        # 3. GFF3 output
        gff_path = output_dir / f"{cid}.gff"
        with open(gff_path, "w", encoding="utf-8") as fh:
            fh.write("##gff-version 3\n")
            fh.write(
                f"{cluster.contig}\tTOUCAN\tregion\t{c_start + 1}\t{c_end}\t{cluster.score:.4f}\t.\t.\tID={cid};Name={cid}\n"
            )
            for cds in cluster.cds_features:
                strand_char = "+" if cds.strand == 1 else "-"
                fh.write(
                    f"{cluster.contig}\tTOUCAN\tCDS\t{cds.start + 1}\t{cds.end}\t.\t{strand_char}\t0\tID={cds.id};Parent={cid};locus_tag={cds.locus_tag}\n"
                )

        gene_ids = ",".join(c.id for c in cluster.cds_features)
        doms_str = ",".join(cluster.pfam_domains)

        summary_rows.append(
            {
                "sample": sample_name,
                "cluster_id": cid,
                "contig": cluster.contig,
                "start": c_start + 1,
                "end": c_end,
                "length_bp": length_bp,
                "score": f"{cluster.score:.4f}",
                "gene_count": len(cluster.cds_features),
                "genes": gene_ids,
                "pfam_domains": doms_str,
                "gbk_file": str(gbk_path.name),
            }
        )

    # 4. Summary TSV
    tsv_out = output_dir / f"{sample_name}_toucan_summary.tsv"
    fieldnames = [
        "sample",
        "cluster_id",
        "contig",
        "start",
        "end",
        "length_bp",
        "score",
        "gene_count",
        "genes",
        "pfam_domains",
        "gbk_file",
    ]
    with open(tsv_out, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        for row in summary_rows:
            writer.writerow(row)

    # 5. Summary JSON
    json_out = output_dir / f"{sample_name}_toucan_summary.json"
    with open(json_out, "w", encoding="utf-8") as fh:
        json.dump(summary_rows, fh, indent=2)


def from_string_to_seq(seq_str: str) -> Any:
    """Helper to instantiate Bio.Seq.Seq."""
    from Bio.Seq import Seq

    return Seq(seq_str)


def is_toucan_complete(result_dir: Path) -> bool:
    """Check whether TOUCAN execution finished and produced summary outputs."""
    res = Path(result_dir)
    if not res.is_dir():
        return False
    tsv_files = list(res.glob("*_toucan_summary.tsv"))
    json_files = list(res.glob("*_toucan_summary.json"))
    return len(tsv_files) > 0 and len(json_files) > 0


def run_toucan(
    input_path: str | Path,
    output_dir: str | Path = "results/toucan",
    classifier: str = DEFAULT_CLASSIFIER,
    threshold: float = DEFAULT_THRESHOLD,
    window_length: int = DEFAULT_WINDOW_LENGTH,
    overlap: float = DEFAULT_WINDOW_OVERLAP,
    successive: int = DEFAULT_SUCCESSIVE,
    min_genes: int = DEFAULT_MIN_GENES_PER_CLUSTER,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Execute TOUCAN supervised BGC discovery on a genome directory.

    Pre-flight verification ensures models and databases exist; zero downloads occur.
    """
    input_p = Path(input_path).expanduser().resolve()
    sample_out = resolve_tool_output_dir(
        input_p, output_dir, "toucan", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_out.parent.name
    display_name = f"TOUCAN ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    if is_toucan_complete(sample_out):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed TOUCAN output: {sample_out}",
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
    prepare_toucan(reporter=None, classifier=classifier)

    model_path = get_toucan_model_path(classifier)
    vocab_path = get_toucan_vocab_path()
    pfam_path = get_pfam_hmm_path()

    if not model_path or not vocab_path or not pfam_path:
        raise RuntimeError("TOUCAN assets missing after prepare_toucan check.")

    genome_data = parse_genome_inputs(input_p)

    # Collect all protein sequences across contigs
    all_proteins: list[tuple[str, str]] = []
    for cdata in genome_data.contigs.values():
        for cds in cdata.cds_list:
            if cds.translation:
                all_proteins.append((cds.id, cds.translation))

    if reporter and log_file:
        reporter.progress(
            f"Input: {len(genome_data.contigs)} contig(s), {len(all_proteins)} protein(s)",
            log_file=log_file,
        )
        reporter.progress(
            f"Pfam profiling with PyHMMER against {pfam_path.name}...",
            log_file=log_file,
        )

    protein_domains = run_pfam_annotation(
        proteins=all_proteins,
        hmm_path=pfam_path,
        evalue_threshold=kwargs.get("evalue_threshold", DEFAULT_EVALUE_THRESHOLD),
    )

    if reporter and log_file:
        reporter.record(
            log_file,
            f"Pfam annotation completed: {len(protein_domains)} proteins mapped to domain architectures",
        )

    # Process each contig with sliding windows and scoring
    all_clusters: list[TOUCANCluster] = []

    for cdata in genome_data.contigs.values():
        if not cdata.cds_list:
            continue

        windows = generate_sliding_windows(
            cds_list=cdata.cds_list,
            window_length_aa=window_length,
            overlap_fraction=overlap,
        )
        if not windows:
            continue

        predictions = predict_sliding_windows(
            windows=windows,
            protein_domains=protein_domains,
            model_path=model_path,
            vocab_path=vocab_path,
            threshold=threshold,
        )

        # Apply successive merge post-processing
        if successive > 0:
            predictions = apply_successive_merge(
                predictions=predictions,
                threshold=threshold,
                successive=successive,
            )

        # Apply majority voting across overlapping windows
        contig_clusters = apply_majority_vote(
            predictions=predictions,
            contig_cds=cdata.cds_list,
            threshold=threshold,
            min_genes=min_genes,
            sample_name=sample_name,
        )
        all_clusters.extend(contig_clusters)

    # Renumber cluster IDs sequentially across contigs
    for i, cluster in enumerate(all_clusters, start=1):
        cluster.cluster_id = f"{sample_name}_toucan_cluster_{i:03d}"

    if reporter and log_file:
        for c in all_clusters:
            reporter.record(
                log_file,
                f"TOUCAN cluster: id={c.cluster_id}, contig={c.contig}, span={c.start + 1}-{c.end}, "
                f"genes={len(c.cds_features)}, score={c.score:.3f}",
            )
        reporter.progress(
            f"TOUCAN: detected {len(all_clusters)} BGC cluster(s) ({classifier})",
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

    export_toucan_clusters(
        clusters=all_clusters,
        genome_data=genome_data,
        output_dir=sample_out,
    )

    return sample_out


class TOUCANTool(BaseTool):
    """Step 1 tool wrapper for TOUCAN supervised fungal BGC discovery."""

    name = "toucan"
    step = 1
    step_name = "BGC Identification"
    description = "Supervised machine learning framework for fungal BGC discovery (Almeida et al., 2020)"

    def check_dependencies(self) -> bool:
        missing = verify_toucan_dependencies()
        if missing:
            raise RuntimeError(
                "TOUCAN tool dependencies or assets are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_toucan(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_toucan(reporter=reporter)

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
        toucan_kwargs = dict(kwargs)
        classifier = toucan_kwargs.pop("classifier", DEFAULT_CLASSIFIER)
        threshold = toucan_kwargs.pop("threshold", DEFAULT_THRESHOLD)
        window_length = toucan_kwargs.pop("window_length", DEFAULT_WINDOW_LENGTH)
        overlap = toucan_kwargs.pop("overlap", DEFAULT_WINDOW_OVERLAP)
        successive = toucan_kwargs.pop("successive", DEFAULT_SUCCESSIVE)
        min_genes = toucan_kwargs.pop("min_genes", DEFAULT_MIN_GENES_PER_CLUSTER)
        return run_toucan(
            input_path=input_path,
            output_dir=output_dir,
            classifier=classifier,
            threshold=threshold,
            window_length=window_length,
            overlap=overlap,
            successive=successive,
            min_genes=min_genes,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **toucan_kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_toucan_complete(Path(result_dir))


registry.register(TOUCANTool())
