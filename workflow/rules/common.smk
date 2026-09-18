"""Common helpers, sample sheet ingestion, and shared workflow functions."""

from pathlib import Path
import pandas as pd

# Load sample sheet if present, with graceful fallback to auto-discovery
samples_file = config.get("samples", "config/samples.tsv")
samples_path = Path(samples_file)

SAMPLES_DF = None
if samples_path.is_file() and samples_path.stat().st_size > 0:
    try:
        SAMPLES_DF = pd.read_csv(samples_path, sep="\t", dtype=str).set_index("sample_id", drop=False)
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


def get_sample_mining_dirs(wildcards):
    """Return all active candidate mining tool output directory dependencies for a sample."""
    sample = wildcards.sample
    tools = config.get("tools", {}).get("step1", ["antismash", "consolidate"])
    candidate_tools = [
        "antismash",
        "fbgm",
        "funbgcex",
        "icsbgc",
        "toucan",
        "cassis",
        "smips",
        "starfish",
    ]
    deps = [f"results/{sample}/{t}" for t in candidate_tools if t in tools]
    if not deps:
        deps.append(f"results/{sample}/antismash")
    return deps

