"""Common helpers, sample sheet ingestion, and shared workflow functions."""

from pathlib import Path
import pandas as pd

# Load sample sheet if present, with graceful fallback to auto-discovery
samples_file = config.get("samples", "config/samples.tsv")
samples_path = Path(samples_file)

SAMPLES_DF = None
if samples_path.is_file() and samples_path.stat().st_size > 0:
    try:
        SAMPLES_DF = pd.read_csv(samples_path, sep="\t", dtype=str).set_index(
            "sample_id", drop=False
        )
    except Exception:
        SAMPLES_DF = None

if SAMPLES_DF is not None and not SAMPLES_DF.empty:
    GENOMES = sorted(SAMPLES_DF["sample_id"].unique().tolist())
else:
    # Auto-discovery fallback based on data/genomes directory
    GENOMES = sorted(set(glob_wildcards("data/genomes/{sample}/{genome_file}").sample))


def get_genome_input(wildcards):
    """Retrieve authoritative input path for a sample."""
    sample = wildcards.sample
    if SAMPLES_DF is not None and sample in SAMPLES_DF.index:
        row = SAMPLES_DF.loc[sample]
        p = Path(row["path"])
        if p.exists():
            return str(p)
    # Default directory structure
    candidate_dir = Path("data/genomes") / sample
    return str(candidate_dir)


# Optional sample-sheet columns forwarded to consolidation as explicit taxonomic metadata.
SAMPLE_METADATA_COLUMNS = ("organism", "strain", "taxonomy", "tax_id")


def get_sample_metadata(wildcards):
    """Explicit organism/strain/taxonomy/tax_id of a sample from the sample sheet.

    Blank cells are omitted; an empty dict means the consolidation falls back to the GenBank
    ORGANISM/source fields, then to null (nothing is scraped from FASTA or GFF3 headers).
    """
    meta = {}
    if SAMPLES_DF is not None and wildcards.sample in SAMPLES_DF.index:
        row = SAMPLES_DF.loc[wildcards.sample]
        for column in SAMPLE_METADATA_COLUMNS:
            if column not in SAMPLES_DF.columns:
                continue
            value = row[column]
            if pd.notna(value) and str(value).strip():
                meta[column] = str(value).strip()
    return meta


# Step 1 producers. Mining tools read the genome; corefinder, mibig_blast and bigscape
# read the mining outputs (and must therefore never depend on their own directory);
# bgc_consolidation reads all of them.
STEP1_MINING_TOOLS = [
    "antismash",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "toucan",
    "cassis",
    "smips",
    "starfish",
]
STEP1_ANNOTATION_TOOLS = ["corefinder", "mibig_blast", "bigscape"]


def _active_step1_tools():
    return config.get("tools", {}).get("step1", ["antismash", "consolidate"])


def get_primary_mining_dirs(wildcards):
    """Active mining-tool output directories for a sample.

    Inputs of corefinder_annotation, mibig_blast and bigscape_clustering.
    """
    tools = _active_step1_tools()
    deps = [f"results/{wildcards.sample}/{t}" for t in STEP1_MINING_TOOLS if t in tools]
    if not deps:
        deps.append(f"results/{wildcards.sample}/antismash")
    return deps


def get_sample_mining_dirs(wildcards):
    """Every active Step 1 producer for a sample: mining plus corefinder/mibig_blast/bigscape.

    Input of bgc_consolidation, so annotation and GCF clustering run before consolidation.
    """
    tools = _active_step1_tools()
    deps = get_primary_mining_dirs(wildcards)
    deps.extend(
        f"results/{wildcards.sample}/{t}" for t in STEP1_ANNOTATION_TOOLS if t in tools
    )
    return deps
