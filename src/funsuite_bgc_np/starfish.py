"""Starfish: Giant fungal mobile element (Starship) & cargo BGC identification.

Based on Gluck-Thaler & Vogan, Nucleic Acids Research, 2024, 52(10): 5496–5513
(DOI: 10.1093/nar/gkae327; https://github.com/egluckthaler/starfish).

Starships are giant fungal transposable elements (20 kb to >500 kb, up to 700 kb)
that mobilize entire secondary metabolite biosynthetic gene clusters (BGCs),
pathogenicity factors, and resistance determinants across species.

Conserved Starship Architecture:
1. Captain: Core tyrosine recombinase (YR) containing the DUF3435 domain,
   categorized across 14 canonical superfamilies/clades (hephaestusFam, tardisFam,
   voyagerFam, enterpriseFam, phoenixFam, galacticaFam, prometheusFam, serenityFam,
   moyaFam, arwingFam, family11, clade1, clade2, clade3).
2. Accessory Genes: Highly conserved Starship-associated loci:
   - DUF3723 (conserved uncharacterized domain)
   - FRE (ferric reductase-like transmembrane domain)
   - NLR (NOD-like / NACHT immune receptors)
   - PLP (patatin-like phospholipases)
   - Myb (Myb-like DNA-binding transcription factors)
3. Direct Repeats (DR) & Inverted Repeats (TIR):
   Flank element boundaries (target site duplications, typically 4–40 bp).
4. Cargo:
   Downstream secondary metabolite BGCs (NRPS, PKS, Terpenes, DMATS, hybrid clusters).

Mandatory Rule:
All downloads and configurations must occur during installation (funsuite setup /
bootstrap_starfish) and NOT during initialization. At initialization/runtime, only
pre-flight verification is performed; strictly zero background downloads occur.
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
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, registry, resolve_tool_output_dir
from .reporting import PipelineReporter

logger = logging.getLogger(__name__)

# Constants
DEFAULT_EVALUE_THRESHOLD = 1e-4
DEFAULT_CARGO_WINDOW = 100_000  # 100 kb default cargo search window
DEFAULT_MIN_DR_LEN = 4
DEFAULT_MAX_DR_LEN = 40
DEFAULT_FLANK_SEARCH_WINDOW = 4000
DEFAULT_MIN_CARGO_GENES = 1

UPSTREAM_STARFISH_REPO = "https://github.com/egluckthaler/starfish.git"

# Biosynthetic product keywords for fungal secondary metabolism cargo
BIOSYNTHETIC_KEYWORDS = [
    "polyketide synthase",
    "nonribosomal peptide synthetase",
    "non-ribosomal peptide synthetase",
    "pks",
    "nrps",
    "terpene synthase",
    "terpene cyclase",
    "prenyltransferase",
    "dimethylallyltryptophan synthase",
    "dmats",
    "isocyanide synthase",
    "lanthipeptide",
    "cyclopeptide",
    "cytochrome p450",
    "methyltransferase",
    "acyltransferase",
    "halogenase",
    "oxidoreductase",
    "dioxygenase",
    "monooxygenase",
    "dehydrogenase",
    "thioesterase",
    "condensation domain",
    "adenylation domain",
    "ketosynthase",
]

__all__ = [
    "CDSAnnotation",
    "GenomeData",
    "StarfishTool",
    "StarshipAccessory",
    "StarshipCaptain",
    "StarshipElement",
    "StarshipRepeat",
    "bootstrap_starfish",
    "check_starfish_assets",
    "classify_biosynthetic_cargo",
    "detect_accessory_genes",
    "detect_flanking_repeats",
    "detect_starship_captains",
    "export_starship_clusters",
    "get_packaged_starfish_dir",
    "get_starfish_db_dir",
    "parse_genome_inputs",
    "predict_starships",
    "prepare_starfish",
    "run_starfish",
    "starfish_assets_dir",
    "verify_starfish_dependencies",
]


# ==============================================================================
# Data Structures
# ==============================================================================


@dataclass
class CDSAnnotation:
    """Standardized representation of a protein-coding sequence."""

    contig_id: str
    locus_tag: str
    protein_id: str
    gene_name: str
    product: str
    start: int  # 0-indexed start
    end: int  # 0-indexed end
    strand: int  # 1 for +, -1 for -
    protein_seq: str
    feature: SeqFeature | None = None


@dataclass
class GenomeData:
    """Parsed genomic assembly contigs and constituent CDS annotations."""

    sample_name: str
    records: dict[str, SeqRecord] = field(default_factory=dict)
    cds_by_contig: dict[str, list[CDSAnnotation]] = field(default_factory=dict)
    all_cds: list[CDSAnnotation] = field(default_factory=list)


@dataclass
class StarshipCaptain:
    """Predicted Starship Captain tyrosine recombinase (YR / DUF3435)."""

    locus_tag: str
    contig_id: str
    start: int
    end: int
    strand: int
    family: str  # e.g. hephaestusFam, tardisFam, voyagerFam, etc.
    evalue: float
    score: float
    protein_seq: str


@dataclass
class StarshipAccessory:
    """Predicted Starship accessory gene (DUF3723, FRE, NLR, PLP, Myb)."""

    locus_tag: str
    contig_id: str
    start: int
    end: int
    strand: int
    domain_type: str  # duf3723, fre, nlr, plp, myb
    domain_name: str
    evalue: float
    score: float


@dataclass
class StarshipRepeat:
    """Predicted flanking direct repeat (DR) and optional terminal inverted repeat (TIR)."""

    dr_sequence: str
    dr_length: int
    upstream_coord: tuple[int, int]
    downstream_coord: tuple[int, int]
    mismatches: int = 0
    tir_sequence: str | None = None
    tir_length: int | None = None


@dataclass
class StarshipElement:
    """Complete predicted fungal Starship mobile element and cargo BGC."""

    element_id: str
    sample: str
    contig_id: str
    start: int  # 0-indexed start
    end: int  # 0-indexed end
    strand: int
    length: int
    captain: StarshipCaptain
    accessory_genes: list[StarshipAccessory] = field(default_factory=list)
    cargo_genes: list[CDSAnnotation] = field(default_factory=list)
    flanking_repeat: StarshipRepeat | None = None
    biosynthetic_genes: list[CDSAnnotation] = field(default_factory=list)
    bgc_classes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation for JSON serialization."""
        d = asdict(self)
        # Drop feature objects in cargo_genes
        for g in d.get("cargo_genes", []):
            g.pop("feature", None)
        for g in d.get("biosynthetic_genes", []):
            g.pop("feature", None)
        return d

    @property
    def contig(self) -> str:
        """Alias for contig_id."""
        return self.contig_id

    @property
    def captain_locus_tag(self) -> str:
        """Locus tag of the tyrosine recombinase captain."""
        return self.captain.locus_tag

    @property
    def cargo_cds(self) -> list[CDSAnnotation]:
        """Alias for cargo_genes."""
        return self.cargo_genes

    @property
    def target_site_dr(self) -> str | None:
        """Flanking direct repeat sequence, if identified."""
        return self.flanking_repeat.dr_sequence if self.flanking_repeat else None


# ==============================================================================
# Asset Management & Pre-Flight Verification (Mandatory Zero-Download Rule)
# ==============================================================================


def starfish_assets_dir() -> Path:
    """Directory where managed Starfish assets (HMMs, indices) are stored."""
    override = os.environ.get("FUNSUITE_STARFISH_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "starfish"


def get_packaged_starfish_dir() -> Path | None:
    """Return the packaged Starfish data directory inside funsuite_bgc_np, if present."""
    pkg_dir = Path(__file__).parent / "data" / "starfish"
    if (pkg_dir / "YRsuperfams.p1-512.hmm").is_file():
        return pkg_dir.resolve()
    return None


def get_starfish_db_dir() -> Path:
    """Return the directory containing Starfish HMM databases.

    Checks:
    1. FUNSUITE_STARFISH_DIR environment variable
    2. Bundled package data in funsuite_bgc_np/data/starfish
    3. Managed assets directory in ~/.funsuite/starfish/db
    """
    pkg_dir = get_packaged_starfish_dir()
    if pkg_dir and (pkg_dir / "YRsuperfams.p1-512.hmm").is_file():
        return pkg_dir

    managed = starfish_assets_dir() / "db"
    if (managed / "YRsuperfams.p1-512.hmm").is_file():
        return managed

    root_managed = starfish_assets_dir()
    if (root_managed / "YRsuperfams.p1-512.hmm").is_file():
        return root_managed

    return pkg_dir or managed


def check_starfish_assets() -> bool:
    """Check whether required Starfish HMM profiles and references are present on disk."""
    db_dir = get_starfish_db_dir()
    if not db_dir.is_dir():
        return False

    required_files = [
        "YRsuperfams.p1-512.hmm",
        "duf3723.hmm",
        "fre.hmm",
        "nlr.hmm",
        "plp.hmm",
        "myb.hmm",
    ]

    for fname in required_files:
        fpath = db_dir / fname
        if not (fpath.is_file() and fpath.stat().st_size > 0):
            return False

    return True


def verify_starfish_dependencies() -> None:
    """Pre-flight check: ensure required Python modules and asset files are ready.

    Mandatory Rule:
    All downloads and configurations must occur during installation and NOT during initialization.
    If any dependency or asset is missing, halts immediately with instructions to run 'funsuite setup'.
    """
    required_modules = {
        "pyhmmer": "pyhmmer",
        "Bio": "biopython",
        "pandas": "pandas",
        "numpy": "numpy",
    }
    missing_pkgs: list[str] = []
    for mod, pkg in required_modules.items():
        if importlib.util.find_spec(mod) is None:
            missing_pkgs.append(pkg)

    if missing_pkgs:
        raise RuntimeError(
            f"Starfish requires the following missing Python packages: {', '.join(missing_pkgs)}\n"
            "They are installed when the environment is created from environment.yml or "
            "workflow/envs/starfish.yaml; nothing is installed at run time."
        )

    if not check_starfish_assets():
        db_dir = get_starfish_db_dir()
        raise RuntimeError(
            f"Starfish HMM database assets (YRsuperfams.p1-512.hmm, duf3723.hmm, fre.hmm, nlr.hmm, plp.hmm, myb.hmm) "
            f"were not found in {db_dir}.\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-starfish' during installation."
        )


def bootstrap_starfish(
    reporter: PipelineReporter | None = None,
    assets_dir: str | Path | None = None,
) -> Path:
    """Download, clone, and configure Starfish assets during installation.

    Guarantees that after completion, the pipeline runs completely offline.
    """
    target_dir = (
        Path(assets_dir).expanduser().resolve() if assets_dir else starfish_assets_dir()
    )
    db_target = target_dir / "db"
    db_target.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.initialization(f"Bootstrapping Starfish assets into {target_dir}")

    # 1. Copy bundled HMM databases if present
    pkg_dir = get_packaged_starfish_dir()
    if pkg_dir and pkg_dir.is_dir():
        for item in pkg_dir.iterdir():
            if item.is_file():
                dst = db_target / item.name
                if not dst.is_file():
                    shutil.copy2(item, dst)
        if reporter:
            reporter.initialization(
                f"Copied bundled Starfish HMM databases to {db_target}"
            )

    # 2. Clone upstream Starfish repository into third_party/ if missing
    project_root = Path(__file__).parent.parent.parent
    tp_dir = project_root / "third_party"
    tp_dir.mkdir(exist_ok=True)

    starfish_tp = tp_dir / "starfish"
    if not starfish_tp.is_dir():
        if reporter:
            reporter.initialization(
                f"Cloning Starfish upstream repository from {UPSTREAM_STARFISH_REPO}..."
            )
        try:
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    UPSTREAM_STARFISH_REPO,
                    str(starfish_tp),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            if reporter:
                reporter.initialization(
                    f"Successfully cloned Starfish into {starfish_tp}"
                )
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning("Could not clone Starfish repository: %s", e)

    # 3. If upstream repo has db files and db_target is missing any, copy them
    if starfish_tp.is_dir() and (starfish_tp / "db").is_dir():
        for item in (starfish_tp / "db").iterdir():
            if item.is_file():
                dst = db_target / item.name
                if not dst.is_file():
                    shutil.copy2(item, dst)

    # 4. Attempt compiling CNEFinder (cnef) if make is available and cnef not yet built
    cnef_bin = starfish_tp / "bin" / "cnef"
    cnef_src = starfish_tp / "CNEFinder"
    if (
        starfish_tp.is_dir()
        and cnef_src.is_dir()
        and not cnef_bin.is_file()
        and shutil.which("make")
    ):
        try:
            if reporter:
                reporter.initialization("Attempting to compile CNEFinder (cnef)...")
            pre_sh = cnef_src / "pre-install.sh"
            if pre_sh.is_file():
                subprocess.run(
                    ["bash", str(pre_sh)],
                    cwd=str(cnef_src),
                    check=True,
                    capture_output=True,
                )
            subprocess.run(["make"], cwd=str(cnef_src), check=True, capture_output=True)
            (starfish_tp / "bin").mkdir(exist_ok=True)
            if (cnef_src / "cnef").is_file():
                shutil.move(str(cnef_src / "cnef"), str(cnef_bin))
                if reporter:
                    reporter.initialization("Successfully compiled CNEFinder (cnef)")
        except (subprocess.CalledProcessError, OSError, shutil.Error) as exc:
            logger.debug("CNEFinder compilation skipped or failed: %s", exc)

    return target_dir


def prepare_starfish(reporter: PipelineReporter | None = None) -> None:
    """Verify that Starfish is configured and ready for offline execution."""
    verify_starfish_dependencies()
    if reporter:
        reporter.initialization(
            "Starfish pre-flight verification: verified ready (offline mode)."
        )


# ==============================================================================
# Genome Input Parsing
# ==============================================================================


def parse_genome_inputs(input_path: str | Path) -> GenomeData:
    """Parse input genome files (GenBank or FASTA+GFF3) into GenomeData."""
    p = Path(input_path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"Input path does not exist: {p}")

    sample_name = p.stem if p.is_file() else p.name
    genome_data = GenomeData(sample_name=sample_name)

    gbk_files: list[Path] = []
    fasta_files: list[Path] = []
    gff_files: list[Path] = []

    if p.is_file():
        suffix = p.suffix.lower()
        if suffix in (".gbk", ".gbff", ".genbank"):
            gbk_files.append(p)
        elif suffix in (".fna", ".fasta", ".fa"):
            fasta_files.append(p)
        elif suffix in (".gff", ".gff3"):
            gff_files.append(p)
    else:
        for f in p.iterdir():
            if f.is_file():
                s = f.suffix.lower()
                if s in (".gbk", ".gbff", ".genbank"):
                    gbk_files.append(f)
                elif s in (".fna", ".fasta", ".fa"):
                    fasta_files.append(f)
                elif s in (".gff", ".gff3"):
                    gff_files.append(f)

    # 1. Prefer GenBank
    if gbk_files:
        chosen_gbk = min(gbk_files)
        for rec in SeqIO.parse(chosen_gbk, "genbank"):
            genome_data.records[rec.id] = rec
            genome_data.cds_by_contig[rec.id] = []
            for feat in rec.features:
                if feat.type == "CDS":
                    locus = feat.qualifiers.get(
                        "locus_tag", [feat.qualifiers.get("gene", [""])[0]]
                    )[0]
                    prot_id = feat.qualifiers.get("protein_id", [locus])[0]
                    gene_name = feat.qualifiers.get("gene", [locus])[0]
                    product = feat.qualifiers.get("product", ["hypothetical protein"])[
                        0
                    ]
                    trans = feat.qualifiers.get("translation", [""])[0]

                    if not trans:
                        # Translate from nucleotide sequence if missing
                        try:
                            nt_seq = feat.extract(rec.seq)
                            trans = str(nt_seq.translate(to_stop=False)).rstrip("*")
                        except (ValueError, KeyError, IndexError, TypeError):
                            trans = ""

                    start = int(feat.location.start)
                    end = int(feat.location.end)
                    strand = int(feat.location.strand or 1)

                    cds = CDSAnnotation(
                        contig_id=rec.id,
                        locus_tag=locus or f"{rec.id}_{start}_{end}",
                        protein_id=prot_id or locus,
                        gene_name=gene_name,
                        product=product,
                        start=start,
                        end=end,
                        strand=strand,
                        protein_seq=trans,
                        feature=feat,
                    )
                    genome_data.cds_by_contig[rec.id].append(cds)
                    genome_data.all_cds.append(cds)

        return genome_data

    # 2. FASTA + GFF3 fallback
    if fasta_files:
        chosen_fa = min(fasta_files)
        for rec in SeqIO.parse(chosen_fa, "fasta"):
            genome_data.records[rec.id] = rec
            genome_data.cds_by_contig[rec.id] = []

        if gff_files:
            chosen_gff = min(gff_files)
            with open(chosen_gff, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split("\t")
                    if len(parts) < 9:
                        continue
                    seqid, _, ftype, fstart, fend, _, fstrand, _, fannot = parts
                    if ftype != "CDS":
                        continue
                    start = int(fstart) - 1
                    end = int(fend)
                    strand = 1 if fstrand == "+" else -1

                    attrs: dict[str, str] = {}
                    for item in fannot.split(";"):
                        if "=" in item:
                            k, v = item.split("=", 1)
                            attrs[k.strip()] = v.strip()

                    locus = attrs.get(
                        "ID",
                        attrs.get(
                            "Name", attrs.get("locus_tag", f"{seqid}_{start}_{end}")
                        ),
                    )
                    prod = attrs.get(
                        "product", attrs.get("description", "hypothetical protein")
                    )

                    # Extract translation
                    trans = ""
                    if seqid in genome_data.records:
                        contig_rec = genome_data.records[seqid]
                        if 0 <= start < len(contig_rec) and end <= len(contig_rec):
                            nt_chunk = contig_rec.seq[start:end]
                            if strand == -1:
                                nt_chunk = nt_chunk.reverse_complement()
                            try:
                                trans = str(nt_chunk.translate(to_stop=False)).rstrip(
                                    "*"
                                )
                            except (ValueError, KeyError, IndexError, TypeError):
                                trans = ""

                    feat = SeqFeature(
                        FeatureLocation(start, end, strand=strand),
                        type="CDS",
                        qualifiers={
                            "locus_tag": [locus],
                            "product": [prod],
                            "translation": [trans],
                        },
                    )

                    cds = CDSAnnotation(
                        contig_id=seqid,
                        locus_tag=locus,
                        protein_id=locus,
                        gene_name=locus,
                        product=prod,
                        start=start,
                        end=end,
                        strand=strand,
                        protein_seq=trans,
                        feature=feat,
                    )
                    if seqid not in genome_data.cds_by_contig:
                        genome_data.cds_by_contig[seqid] = []
                    genome_data.cds_by_contig[seqid].append(cds)
                    genome_data.all_cds.append(cds)

        return genome_data

    raise ValueError(
        f"No valid GenBank (.gbk/.gbff) or FASTA (.fna/.fa) files found in {input_path}"
    )


# ==============================================================================
# HMM Screening (Captains & Accessory Genes)
# ==============================================================================


def detect_starship_captains(
    cds_list: list[CDSAnnotation],
    yr_hmm_file: str | Path,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
) -> list[StarshipCaptain]:
    """Screen CDS proteins against Starfish YR superfamily profile HMMs."""
    import pyhmmer

    yr_hmm_path = Path(yr_hmm_file).resolve()
    if not yr_hmm_path.is_file():
        raise FileNotFoundError(f"Starfish YR HMM file not found: {yr_hmm_path}")

    # Build easel digital sequences
    alphabet = pyhmmer.easel.Alphabet.amino()
    easel_seqs: list[Any] = []
    cds_by_locus: dict[str, CDSAnnotation] = {}

    for cds in cds_list:
        if not cds.protein_seq:
            continue
        cds_by_locus[cds.locus_tag] = cds
        clean_seq = re.sub(r"[^A-Za-z]", "", cds.protein_seq)
        if clean_seq:
            easel_seq = pyhmmer.easel.TextSequence(
                name=cds.locus_tag.encode("utf-8"),
                sequence=clean_seq,
            ).digitize(alphabet)
            easel_seqs.append(easel_seq)

    if not easel_seqs:
        return []

    # Load YR HMMs
    with pyhmmer.plan7.HMMFile(yr_hmm_path) as hf:
        hmms = list(hf)

    # Track best hit per locus: {locus_tag: (family, evalue, score)}
    best_hits: dict[str, tuple[str, float, float]] = {}

    for hmm in hmms:
        hmm_name = hmm.name if isinstance(hmm.name, str) else hmm.name.decode("utf-8")
        for top_hits in pyhmmer.hmmsearch([hmm], easel_seqs, E=evalue_threshold):
            for hit in top_hits:
                if hit.included and hit.evalue <= evalue_threshold:
                    locus = (
                        hit.name.decode("utf-8")
                        if isinstance(hit.name, (bytes, bytearray))
                        else str(hit.name)
                    )
                    current = best_hits.get(locus)
                    if current is None or hit.score > current[2]:
                        best_hits[locus] = (hmm_name, hit.evalue, hit.score)

    captains: list[StarshipCaptain] = []
    for locus, (family, evalue, score) in best_hits.items():
        cds = cds_by_locus[locus]
        captains.append(
            StarshipCaptain(
                locus_tag=locus,
                contig_id=cds.contig_id,
                start=cds.start,
                end=cds.end,
                strand=cds.strand,
                family=family,
                evalue=evalue,
                score=score,
                protein_seq=cds.protein_seq,
            )
        )

    return sorted(captains, key=lambda c: (c.contig_id, c.start))


def detect_accessory_genes(
    cds_list: list[CDSAnnotation],
    db_dir: str | Path,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
) -> dict[str, list[StarshipAccessory]]:
    """Screen CDS proteins against Starfish accessory profile HMMs (duf3723, fre, nlr, plp, myb)."""
    import pyhmmer

    db_path = Path(db_dir).resolve()
    accessory_files = {
        "duf3723": "duf3723.hmm",
        "fre": "fre.hmm",
        "nlr": "nlr.hmm",
        "plp": "plp.hmm",
        "myb": "myb.hmm",
    }

    alphabet = pyhmmer.easel.Alphabet.amino()
    easel_seqs: list[Any] = []
    cds_by_locus: dict[str, CDSAnnotation] = {}

    for cds in cds_list:
        if not cds.protein_seq:
            continue
        cds_by_locus[cds.locus_tag] = cds
        clean_seq = re.sub(r"[^A-Za-z]", "", cds.protein_seq)
        if clean_seq:
            easel_seq = pyhmmer.easel.TextSequence(
                name=cds.locus_tag.encode("utf-8"),
                sequence=clean_seq,
            ).digitize(alphabet)
            easel_seqs.append(easel_seq)

    if not easel_seqs:
        return {}

    accessories_by_locus: dict[str, list[StarshipAccessory]] = {}

    for domain_type, fname in accessory_files.items():
        hmm_file = db_path / fname
        if not hmm_file.is_file():
            continue

        with pyhmmer.plan7.HMMFile(hmm_file) as hf:
            hmms = list(hf)

        for hmm in hmms:
            hmm_name = (
                hmm.name if isinstance(hmm.name, str) else hmm.name.decode("utf-8")
            )
            for top_hits in pyhmmer.hmmsearch([hmm], easel_seqs, E=evalue_threshold):
                for hit in top_hits:
                    if hit.included and hit.evalue <= evalue_threshold:
                        locus = (
                            hit.name.decode("utf-8")
                            if isinstance(hit.name, (bytes, bytearray))
                            else str(hit.name)
                        )
                        cds = cds_by_locus.get(locus)
                        if not cds:
                            continue
                        acc = StarshipAccessory(
                            locus_tag=locus,
                            contig_id=cds.contig_id,
                            start=cds.start,
                            end=cds.end,
                            strand=cds.strand,
                            domain_type=domain_type,
                            domain_name=hmm_name,
                            evalue=hit.evalue,
                            score=hit.score,
                        )
                        accessories_by_locus.setdefault(locus, []).append(acc)

    return accessories_by_locus


# ==============================================================================
# Flanking Repeat Detection (DR / TIR)
# ==============================================================================


def detect_flanking_repeats(
    contig_seq: str,
    upstream_search_coord: tuple[int, int],
    downstream_search_coord: tuple[int, int],
    min_dr: int = DEFAULT_MIN_DR_LEN,
    max_dr: int = DEFAULT_MAX_DR_LEN,
    max_mismatches: int = 1,
) -> StarshipRepeat | None:
    """Detect Direct Repeats (DRs) flanking element boundaries.

    Searches for exact or near-exact shared k-mers between the upstream flank of
    the Captain and the downstream flank of the cargo region.
    """
    up_s, up_e = upstream_search_coord
    down_s, down_e = downstream_search_coord

    contig_len = len(contig_seq)
    up_s = max(0, min(up_s, contig_len))
    up_e = max(0, min(up_e, contig_len))
    down_s = max(0, min(down_s, contig_len))
    down_e = max(0, min(down_e, contig_len))

    if up_e <= up_s or down_e <= down_s:
        return None

    up_region = contig_seq[up_s:up_e].upper()
    down_region = contig_seq[down_s:down_e].upper()

    best_dr: StarshipRepeat | None = None
    best_score = -1

    # Search descending from longest k-mer to shortest
    for k in range(min(max_dr, len(up_region), len(down_region)), min_dr - 1, -1):
        up_kmers: dict[str, int] = {}
        for i in range(len(up_region) - k + 1):
            kmer = up_region[i : i + k]
            # Avoid simple homopolymers (e.g. AAAA, TTTT)
            if len(set(kmer)) > 1 and kmer not in up_kmers:
                up_kmers[kmer] = i

        for j in range(len(down_region) - k + 1):
            target = down_region[j : j + k]
            if len(set(target)) <= 1:
                continue

            # Exact match
            if target in up_kmers:
                up_pos = up_kmers[target]
                score = k * 10
                if score > best_score:
                    best_score = score
                    best_dr = StarshipRepeat(
                        dr_sequence=target,
                        dr_length=k,
                        upstream_coord=(up_s + up_pos, up_s + up_pos + k),
                        downstream_coord=(down_s + j, down_s + j + k),
                        mismatches=0,
                    )
                    return best_dr

    return best_dr


# ==============================================================================
# Biosynthetic Cargo Classification
# ==============================================================================


def classify_biosynthetic_cargo(
    cargo_cds: list[CDSAnnotation],
) -> tuple[list[CDSAnnotation], list[str]]:
    """Identify secondary metabolism biosynthetic genes and predict cluster class."""
    biosynthetic_genes: list[CDSAnnotation] = []
    classes: set[str] = set()

    for cds in cargo_cds:
        prod_lower = (cds.product or "").lower()
        is_biosyn = any(kw in prod_lower for kw in BIOSYNTHETIC_KEYWORDS)

        if is_biosyn:
            biosynthetic_genes.append(cds)
            if "terpene" in prod_lower:
                classes.add("Terpene")
            elif (
                "polyketide" in prod_lower
                or "pks" in prod_lower
                or "ketosynthase" in prod_lower
            ):
                classes.add("PKS")
            elif (
                "nonribosomal" in prod_lower
                or "non-ribosomal" in prod_lower
                or "nrps" in prod_lower
            ):
                classes.add("NRPS")
            elif (
                "prenyltransferase" in prod_lower
                or "dimethylallyl" in prod_lower
                or "dmats" in prod_lower
            ):
                classes.add("DMATS")
            elif "isocyanide" in prod_lower:
                classes.add("ICS")
            elif "lanthipeptide" in prod_lower:
                classes.add("RiPP")
            else:
                classes.add("Biosynthetic-Tailoring")

    if not classes and biosynthetic_genes:
        classes.add("Starship-Cargo")
    elif not classes:
        classes.add("Starship-Unclassified")

    return biosynthetic_genes, sorted(classes)


# ==============================================================================
# Starship Element Prediction Engine
# ==============================================================================


def predict_starships(
    genome_data: GenomeData,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
    cargo_window: int = DEFAULT_CARGO_WINDOW,
    min_dr_len: int = DEFAULT_MIN_DR_LEN,
    max_dr_len: int = DEFAULT_MAX_DR_LEN,
    db_dir: str | Path | None = None,
) -> list[StarshipElement]:
    """Predict Starships and associated cargo BGCs across all contigs in a genome."""
    if db_dir is None:
        db_dir = get_starfish_db_dir()
    db_path = Path(db_dir).resolve()

    # 1. Screen for Captains
    yr_hmm = db_path / "YRsuperfams.p1-512.hmm"
    captains = detect_starship_captains(
        genome_data.all_cds, yr_hmm_file=yr_hmm, evalue_threshold=evalue_threshold
    )
    if not captains:
        logger.info("No Starship Captains detected in %s", genome_data.sample_name)
        return []

    # 2. Screen for Accessory genes
    accessories_by_locus = detect_accessory_genes(
        genome_data.all_cds, db_dir=db_path, evalue_threshold=evalue_threshold
    )

    # 3. Predict element boundaries for each Captain
    elements: list[StarshipElement] = []
    element_counter = 1

    for captain in captains:
        contig_id = captain.contig_id
        contig_rec = genome_data.records.get(contig_id)
        contig_len = len(contig_rec) if contig_rec else captain.end + cargo_window

        # Determine element orientation and cargo span
        # Starship cargo is downstream of the Captain's 3' end
        if captain.strand == 1:
            elem_start = max(0, captain.start - 500)
            elem_end = min(contig_len, captain.end + cargo_window)
            up_search = (
                max(0, captain.start - DEFAULT_FLANK_SEARCH_WINDOW),
                captain.start + 500,
            )
            down_search = (
                max(0, elem_end - DEFAULT_FLANK_SEARCH_WINDOW),
                min(contig_len, elem_end + DEFAULT_FLANK_SEARCH_WINDOW),
            )
        else:
            # On negative strand, transcription is right-to-left: cargo is located upstream in coords
            elem_start = max(0, captain.start - cargo_window)
            elem_end = min(contig_len, captain.end + 500)
            up_search = (
                captain.end - 500,
                min(contig_len, captain.end + DEFAULT_FLANK_SEARCH_WINDOW),
            )
            down_search = (
                max(0, elem_start - DEFAULT_FLANK_SEARCH_WINDOW),
                elem_start + DEFAULT_FLANK_SEARCH_WINDOW,
            )

        # Flanking repeat detection
        flanking_rep: StarshipRepeat | None = None
        if contig_rec:
            contig_seq_str = str(contig_rec.seq)
            flanking_rep = detect_flanking_repeats(
                contig_seq_str,
                upstream_search_coord=up_search,
                downstream_search_coord=down_search,
                min_dr=min_dr_len,
                max_dr=max_dr_len,
            )

        if flanking_rep:
            # Refine element boundaries using DR coordinates
            if captain.strand == 1:
                elem_start = flanking_rep.upstream_coord[0]
                elem_end = flanking_rep.downstream_coord[1]
            else:
                elem_start = flanking_rep.downstream_coord[0]
                elem_end = flanking_rep.upstream_coord[1]

        # Ensure start < end
        if elem_start > elem_end:
            elem_start, elem_end = elem_end, elem_start

        # Collect CDS features within boundaries
        all_contig_cds = genome_data.cds_by_contig.get(contig_id, [])
        cargo_cds: list[CDSAnnotation] = []
        element_accessories: list[StarshipAccessory] = []

        for cds in all_contig_cds:
            if cds.start >= elem_start and cds.end <= elem_end:
                cargo_cds.append(cds)
                accs = accessories_by_locus.get(cds.locus_tag, [])
                element_accessories.extend(accs)

        # Classify secondary metabolism cargo
        biosyn_genes, bgc_classes = classify_biosynthetic_cargo(cargo_cds)

        element_id = f"{genome_data.sample_name}_starship_{element_counter:03d}"
        element_counter += 1

        elem = StarshipElement(
            element_id=element_id,
            sample=genome_data.sample_name,
            contig_id=contig_id,
            start=elem_start,
            end=elem_end,
            strand=captain.strand,
            length=elem_end - elem_start,
            captain=captain,
            accessory_genes=element_accessories,
            cargo_genes=cargo_cds,
            flanking_repeat=flanking_rep,
            biosynthetic_genes=biosyn_genes,
            bgc_classes=bgc_classes,
        )
        elements.append(elem)

    return elements


# ==============================================================================
# Cluster Export (BiG-SCAPE GenBank, GFF3, TSV, JSON, FASTA)
# ==============================================================================


def export_starship_clusters(
    elements: list[StarshipElement],
    genome_data: GenomeData,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Export predicted Starship clusters into BiG-SCAPE compatible GenBank and summary files."""
    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    exported_gbks: list[Path] = []
    summary_rows: list[dict[str, Any]] = []
    fasta_element_records: list[SeqRecord] = []
    captain_faa_records: list[SeqRecord] = []

    gff3_path = out / "starfish_elements.gff3"
    tsv_path = out / "starfish_elements.tsv"
    json_path = out / "starfish_summary.json"
    elements_fna = out / "starfish_elements.fna"
    captains_faa = out / "starfish_captains.faa"

    with open(gff3_path, "w", encoding="utf-8") as gff_out:
        gff_out.write("##gff-version 3\n")

        for elem in elements:
            contig_rec = genome_data.records.get(elem.contig_id)
            elem_seq = (
                contig_rec.seq[elem.start : elem.end]
                if contig_rec
                else Seq("N" * elem.length)
            )

            # 1. Multi-FASTA records
            fasta_element_records.append(
                SeqRecord(
                    elem_seq,
                    id=elem.element_id,
                    description=(
                        f"Starship element on {elem.contig_id}:{elem.start}-{elem.end} "
                        f"captain={elem.captain.family} length={elem.length}bp"
                    ),
                )
            )

            captain_faa_records.append(
                SeqRecord(
                    Seq(elem.captain.protein_seq),
                    id=f"{elem.element_id}_captain",
                    description=(
                        f"Starship Captain {elem.captain.locus_tag} ({elem.captain.family}) "
                        f"E={elem.captain.evalue:.2e} bitscore={elem.captain.score:.1f}"
                    ),
                )
            )

            # 2. GFF3 write
            strand_char = "+" if elem.strand == 1 else "-"
            dr_attr = (
                f";DR={elem.flanking_repeat.dr_sequence}"
                if elem.flanking_repeat
                else ""
            )
            acc_str = ",".join(a.domain_type for a in elem.accessory_genes) or "none"
            classes_str = ",".join(elem.bgc_classes)
            gff_out.write(
                f"{elem.contig_id}\tStarfish\tmobile_genetic_element\t{elem.start + 1}\t{elem.end}\t"
                f"{elem.captain.score:.1f}\t{strand_char}\t.\tID={elem.element_id};"
                f"captain_family={elem.captain.family};captain_locus={elem.captain.locus_tag};"
                f"bgc_classes={classes_str};accessory_domains={acc_str}{dr_attr}\n"
            )

            # 3. BiG-SCAPE Compatible GenBank Record
            gbk_rec = SeqRecord(
                elem_seq,
                id=elem.element_id,
                name=elem.element_id[:16],
                description=(
                    f"{elem.sample} Starship mobile element {elem.element_id} "
                    f"captain={elem.captain.family} cargo_bgc={classes_str}"
                ),
            )
            gbk_rec.annotations["molecule_type"] = "DNA"
            gbk_rec.annotations["topology"] = "linear"
            gbk_rec.annotations["organism"] = elem.sample

            # source feature
            source_feat = SeqFeature(
                FeatureLocation(0, len(elem_seq)),
                type="source",
                qualifiers={
                    "organism": [elem.sample],
                    "mol_type": ["genomic DNA"],
                    "note": [f"Contig: {elem.contig_id} ({elem.start}..{elem.end})"],
                },
            )
            gbk_rec.features.append(source_feat)

            # cluster feature
            cluster_qualifiers: dict[str, list[str]] = {
                "product": ["Starship"],
                "tool": ["starfish"],
                "captain_family": [elem.captain.family],
                "captain_locus": [elem.captain.locus_tag],
                "starship_length": [f"{elem.length} bp"],
                "bgc_classes": elem.bgc_classes,
                "contig_edge": [
                    "True"
                    if elem.start == 0 or (contig_rec and elem.end >= len(contig_rec))
                    else "False"
                ],
            }
            if elem.flanking_repeat:
                cluster_qualifiers["dr_motif"] = [elem.flanking_repeat.dr_sequence]
                cluster_qualifiers["dr_length"] = [str(elem.flanking_repeat.dr_length)]

            cluster_feat = SeqFeature(
                FeatureLocation(0, len(elem_seq)),
                type="cluster",
                qualifiers=cluster_qualifiers,
            )
            gbk_rec.features.append(cluster_feat)

            # Optional repeat_region feature
            if elem.flanking_repeat:
                up_s_rel = max(0, elem.flanking_repeat.upstream_coord[0] - elem.start)
                up_e_rel = min(
                    len(elem_seq), elem.flanking_repeat.upstream_coord[1] - elem.start
                )
                if up_s_rel < up_e_rel:
                    gbk_rec.features.append(
                        SeqFeature(
                            FeatureLocation(up_s_rel, up_e_rel),
                            type="repeat_region",
                            qualifiers={
                                "rpt_type": ["direct"],
                                "rpt_unit_seq": [elem.flanking_repeat.dr_sequence],
                                "note": ["Starship 5' flanking direct repeat (DR)"],
                            },
                        )
                    )

                down_s_rel = max(
                    0, elem.flanking_repeat.downstream_coord[0] - elem.start
                )
                down_e_rel = min(
                    len(elem_seq), elem.flanking_repeat.downstream_coord[1] - elem.start
                )
                if down_s_rel < down_e_rel:
                    gbk_rec.features.append(
                        SeqFeature(
                            FeatureLocation(down_s_rel, down_e_rel),
                            type="repeat_region",
                            qualifiers={
                                "rpt_type": ["direct"],
                                "rpt_unit_seq": [elem.flanking_repeat.dr_sequence],
                                "note": ["Starship 3' flanking direct repeat (DR)"],
                            },
                        )
                    )

            # Add CDS and gene features
            biosyn_loci = {b.locus_tag for b in elem.biosynthetic_genes}
            acc_by_locus = {a.locus_tag: a for a in elem.accessory_genes}

            for cds in elem.cargo_genes:
                rel_start = max(0, cds.start - elem.start)
                rel_end = min(len(elem_seq), cds.end - elem.start)
                if rel_start >= rel_end:
                    continue

                loc = FeatureLocation(rel_start, rel_end, strand=cds.strand)
                gene_feat = SeqFeature(
                    loc,
                    type="gene",
                    qualifiers={
                        "locus_tag": [cds.locus_tag],
                        "gene": [cds.gene_name or cds.locus_tag],
                    },
                )
                gbk_rec.features.append(gene_feat)

                cds_qualifiers: dict[str, list[str]] = {
                    "locus_tag": [cds.locus_tag],
                    "protein_id": [cds.protein_id or cds.locus_tag],
                    "product": [cds.product or "hypothetical protein"],
                    "translation": [cds.protein_seq],
                }

                # Determine gene kind & functions for BiG-SCAPE compatibility
                if cds.locus_tag == elem.captain.locus_tag:
                    cds_qualifiers["gene_kind"] = ["biosynthetic"]
                    cds_qualifiers["gene_functions"] = [
                        f"biosynthetic (rule-based-clusters) Starship Captain: {elem.captain.family}"
                    ]
                    cds_qualifiers["starship_role"] = ["captain"]
                    cds_qualifiers["captain_family"] = [elem.captain.family]
                elif cds.locus_tag in acc_by_locus:
                    acc = acc_by_locus[cds.locus_tag]
                    cds_qualifiers["gene_kind"] = ["biosynthetic-additional"]
                    cds_qualifiers["gene_functions"] = [
                        f"biosynthetic-additional Starship Accessory: {acc.domain_type} ({acc.domain_name})"
                    ]
                    cds_qualifiers["starship_role"] = [f"accessory_{acc.domain_type}"]
                elif cds.locus_tag in biosyn_loci:
                    cds_qualifiers["gene_kind"] = ["biosynthetic"]
                    cds_qualifiers["gene_functions"] = [
                        f"biosynthetic (rule-based-clusters) Starship Cargo: {', '.join(elem.bgc_classes)}"
                    ]
                    cds_qualifiers["starship_role"] = ["cargo_biosynthetic"]
                else:
                    cds_qualifiers["gene_kind"] = ["other"]
                    cds_qualifiers["starship_role"] = ["cargo"]

                cds_feat = SeqFeature(loc, type="CDS", qualifiers=cds_qualifiers)
                gbk_rec.features.append(cds_feat)

            gbk_file = out / f"{elem.element_id}.gbk"
            SeqIO.write(gbk_rec, gbk_file, "genbank")
            exported_gbks.append(gbk_file)

            # TSV summary row
            summary_rows.append(
                {
                    "sample": elem.sample,
                    "element_id": elem.element_id,
                    "contig": elem.contig_id,
                    "start": elem.start,
                    "end": elem.end,
                    "length": elem.length,
                    "strand": elem.strand,
                    "captain_locus": elem.captain.locus_tag,
                    "captain_family": elem.captain.family,
                    "captain_evalue": elem.captain.evalue,
                    "captain_score": elem.captain.score,
                    "has_dr": elem.flanking_repeat is not None,
                    "dr_sequence": elem.flanking_repeat.dr_sequence
                    if elem.flanking_repeat
                    else "",
                    "num_genes": len(elem.cargo_genes),
                    "num_biosynthetic": len(elem.biosynthetic_genes),
                    "num_accessory": len(elem.accessory_genes),
                    "accessory_types": acc_str,
                    "bgc_classes": classes_str,
                    "genbank_file": gbk_file.name,
                }
            )

    # Write multi-FASTA files
    if fasta_element_records:
        SeqIO.write(fasta_element_records, elements_fna, "fasta")
    if captain_faa_records:
        SeqIO.write(captain_faa_records, captains_faa, "fasta")

    # Write TSV
    fieldnames = [
        "sample",
        "element_id",
        "contig",
        "start",
        "end",
        "length",
        "strand",
        "captain_locus",
        "captain_family",
        "captain_evalue",
        "captain_score",
        "has_dr",
        "dr_sequence",
        "num_genes",
        "num_biosynthetic",
        "num_accessory",
        "accessory_types",
        "bgc_classes",
        "genbank_file",
    ]
    with open(tsv_path, "w", newline="", encoding="utf-8") as f_tsv:
        writer = csv.DictWriter(f_tsv, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        for r in summary_rows:
            writer.writerow(r)

    # Write JSON summary
    summary_data = {
        "sample": genome_data.sample_name,
        "total_elements": len(elements),
        "elements": [e.to_dict() for e in elements],
    }
    with open(json_path, "w", encoding="utf-8") as f_json:
        json.dump(summary_data, f_json, indent=2)

    return {
        "output_dir": str(out),
        "elements": elements,
        "genbank_files": exported_gbks,
        "gff3": str(gff3_path),
        "tsv": str(tsv_path),
        "json": str(json_path),
        "elements_fna": str(elements_fna),
        "captains_faa": str(captains_faa),
    }


# ==============================================================================
# Pipeline Execution Entry Point
# ==============================================================================


def is_starfish_complete(output_dir: Path, sample_name: str | None = None) -> bool:
    """Check whether Starfish execution finished and produced summary outputs."""
    res = Path(output_dir)
    if not res.is_dir():
        return False
    tsv_exists = (res / "starfish_elements.tsv").is_file() or len(list(res.glob("*starfish*.tsv"))) > 0
    json_exists = (res / "starfish_summary.json").is_file() or len(list(res.glob("*starfish*.json"))) > 0
    return tsv_exists and json_exists


def run_starfish(
    input_path: str | Path,
    output_dir: str | Path = "results/starfish",
    evalue: float = DEFAULT_EVALUE_THRESHOLD,
    cargo_window: int = DEFAULT_CARGO_WINDOW,
    min_dr: int = DEFAULT_MIN_DR_LEN,
    max_dr: int = DEFAULT_MAX_DR_LEN,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Execute Starfish giant mobile element & cargo BGC mining."""
    in_path = Path(input_path).expanduser().resolve()
    sample_out = resolve_tool_output_dir(
        in_path, output_dir, "starfish", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_out.parent.name
    display_name = f"Starfish ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    if is_starfish_complete(sample_out, sample_name):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed Starfish output: {sample_out}",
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

    verify_starfish_dependencies()

    if reporter and log_file:
        reporter.progress(
            f"Scanning {sample_name}: evalue={evalue}, cargo_window={cargo_window}bp",
            log_file=log_file,
        )

    genome_data = parse_genome_inputs(in_path)
    if reporter and log_file:
        reporter.progress(
            f"Input: {len(genome_data.records)} contig(s), {len(genome_data.all_cds)} CDS features",
            log_file=log_file,
        )

    elements = predict_starships(
        genome_data=genome_data,
        evalue_threshold=evalue,
        cargo_window=cargo_window,
        min_dr_len=min_dr,
        max_dr_len=max_dr,
    )

    if reporter and log_file:
        for el in elements:
            reporter.record(
                log_file,
                f"Starship element: id={el.element_id}, contig={el.contig}, span={el.start + 1}-{el.end}, "
                f"captain={el.captain_locus_tag}, cargo_genes={len(el.cargo_cds)}, DR={el.target_site_dr or 'none'}",
            )

    export_starship_clusters(
        elements=elements,
        genome_data=genome_data,
        output_dir=sample_out,
    )

    if reporter and log_file:
        reporter.progress(
            f"Starfish: identified {len(elements)} Starship element(s) with cargo BGCs",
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
    else:
        print(
            f"  ➜ Starfish completed: identified {len(elements)} Starship elements & cargo BGCs in {sample_name}"
        )

    return sample_out


# ==============================================================================
# BaseTool Registry Integration
# ==============================================================================


class StarfishTool(BaseTool):
    """Giant fungal mobile element (Starship) & cargo BGC mining with Starfish."""

    name = "starfish"
    step = 1
    step_name = "BGC Identification"
    description = "Giant fungal mobile element (Starship) & cargo BGC mining with Starfish profile HMMs and repeat heuristics"

    def check_dependencies(self) -> bool:
        verify_starfish_dependencies()
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> None:
        bootstrap_starfish(reporter=reporter)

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
        starfish_kwargs = dict(kwargs)
        evalue = float(starfish_kwargs.pop("evalue", DEFAULT_EVALUE_THRESHOLD))
        cargo_window = int(
            starfish_kwargs.pop(
                "cargo_window",
                starfish_kwargs.pop("window_size", DEFAULT_CARGO_WINDOW),
            )
        )
        min_dr = int(starfish_kwargs.pop("min_dr", DEFAULT_MIN_DR_LEN))
        max_dr = int(starfish_kwargs.pop("max_dr", DEFAULT_MAX_DR_LEN))

        return run_starfish(
            input_path=input_path,
            output_dir=output_dir,
            evalue=evalue,
            cargo_window=cargo_window,
            min_dr=min_dr,
            max_dr=max_dr,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **starfish_kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_starfish_complete(Path(result_dir))


registry.register(StarfishTool())
