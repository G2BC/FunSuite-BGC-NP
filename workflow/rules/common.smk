"""Common helpers, sample sheet ingestion, and shared workflow functions."""

from pathlib import Path
import pandas as pd
from snakemake.exceptions import WorkflowError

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


# ------------------------------------------------------------------------------
# Threads of a rule (T100, board decision 17): every available core by default
# ------------------------------------------------------------------------------
# No rule carries a thread number of its own. A rule's `threads` is `workflow.cores`, the
# cores Snakemake was given (`--cores N`, `--cores all` or `-j N`; a dry run without `--cores`
# counts 1), which Snakemake caps a rule's threads at anyway, so the tool and the rule run on
# every core the run may use. The `threads:` key of a rule's config section (`antismash:`,
# `fbgm:`, ..., `step2:`) is an optional override, absent by default: set it to run several
# rules side by side, or on a cluster, where `workflow.cores` is the local `--cores` and not
# what a node gives one job. The rule script hands `threads` to the adapter or strategy, which
# passes it to the command's `--cpus`, and the command to the tool's own parallelism option or
# thread pools (config/README.md lists them). A tool that cannot use more than one core
# reserves one (`single_process=True`), so it never blocks the run for cores it leaves idle.
def rule_cpus(section, single_process=False):
    """The `threads` of the rule that runs `section`'s tool.

    `config[section]["threads"]` when set (a positive integer), else `workflow.cores`; 1 when
    `single_process` says the tool cannot use more (FunBGCeX analyses one genome per process
    and upstream pins TensorFlow to one intra-op thread, T74).
    """
    override = (config.get(section) or {}).get("threads")
    if override is not None:
        if isinstance(override, bool) or not isinstance(override, int) or override < 1:
            raise WorkflowError(
                f"'{section}.threads' must be a positive integer (an optional override; leave it "
                f"out to use every core Snakemake was given), not {override!r} (config/README.md)."
            )
        return override
    return 1 if single_process else workflow.cores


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


# ------------------------------------------------------------------------------
# Container for starfish (T06, T81, T103)
# ------------------------------------------------------------------------------
# Optional image for a Linux/HPC host with Apptainer: starfish (`egluckthaler::starfish`,
# linux-64). Without it `starfish_mining` runs on the conda env `funsuite setup` builds, on
# Linux and on macOS (osx-64 under Rosetta 2 on Apple silicon). Every other rule
# always runs on its conda env: CASSIS and icsbgc have no image (T103, board decision 18;
# they run from `funsuite-cassis` / `funsuite-icsbgc` / `funsuite-meme`) and `smips` has
# none (T80): InterProScan 6 is a Nextflow pipeline that starts every member tool in its
# own container itself, so the rule runs on its conda env and drives the host's container
# engine.
#
# `use_container: true` in the config attaches the image configured under `containers:`
# to `starfish_mining`; the default (false) leaves every rule on its conda env alone and the
# workflow behaves exactly as before. The image is built during installation
# (`workflow/containers/starfish.def`, see README) and never downloaded during a run, per the
# AGENTS.md mandatory rule: an active tool's entry must be a local `.sif` that exists
# (checked by `get_container` when the rules are parsed, T81), and the onstart gate
# verifies the programs inside it (`gate_container_images`).
USE_CONTAINER = bool(config.get("use_container", False))
CONTAINER_IMAGES = config.get("containers", {}) or {}

#: `containers:` entries retired in T103 (board decision 18), with the conda env spec each
#: rule runs on instead.
REMOVED_CONTAINER_KEYS = {
    "cassis": "workflow/envs/cassis.yaml + workflow/envs/meme.yaml",
    "icsbgc": "workflow/envs/icsbgc.yaml + workflow/envs/meme.yaml",
}


def _check_removed_container_keys():
    """A `containers.cassis` / `containers.icsbgc` entry stops the workflow when it is parsed,
    with `use_container` on or off: CASSIS and icsbgc have no container route any more, and an
    ignored entry would let a user believe that a job runs in an image it does not."""
    stale = [key for key in REMOVED_CONTAINER_KEYS if key in CONTAINER_IMAGES]
    if stale:
        raise WorkflowError(
            "Removed config key(s): "
            + ", ".join(f"containers.{key}" for key in stale)
            + ". The container route for CASSIS and icsbgc was retired (T103): they run from "
            "their conda envs, which 'funsuite setup' builds, with use_container on or off ("
            + "; ".join(f"{key}_mining: {REMOVED_CONTAINER_KEYS[key]}" for key in stale)
            + "). Delete the entry; use_container now applies to starfish only "
            "(config/README.md)."
        )


_check_removed_container_keys()

#: Rules that accept a `container:` directive, keyed by their `tools.step1` name.
CONTAINERIZED_TOOLS = ("starfish",)


def get_container(tool):
    """Container image of a rule, or None when containers are off.

    Returns the local `.sif` path configured under `containers: <tool>`. An empty entry is
    an explicit "this rule needs no container" (it keeps its conda env); a *missing* entry
    for an active tool is a configuration error, so a forgotten image never silently falls
    back to the host. The image of an active tool must run as configured
    (`_container_image_problems`, T81); the rules call this when they are parsed, so a dry
    run reports it too.
    """
    if not USE_CONTAINER:
        return None
    if tool not in CONTAINER_IMAGES and tool in _active_step1_tools():
        raise WorkflowError(
            f"use_container is enabled but config['containers'] has no entry for the "
            f"active tool '{tool}'. Add containers.{tool} (the definitions in "
            f"workflow/containers/ and config/README.md list the images), set it to an "
            f"empty string to run '{tool}' outside a container, or drop it from "
            f"tools.step1."
        )
    image = str(CONTAINER_IMAGES.get(tool) or "").strip() or None
    if image and tool in _active_step1_tools():
        problems = _container_image_problems(tool, image)
        if problems:
            raise WorkflowError(
                f"use_container is enabled, but {tool}_mining cannot run in its image as "
                "configured:\n  - " + "\n  - ".join(problems)
            )
    return image


def _container_image_problems(tool, image):
    """Why an active tool's image cannot run as configured (T81). A URI is refused, because
    Snakemake pulls it when the run starts, before the onstart gate, which is a download at
    run time; so is a `.sif` that does not exist (`container_image_problem` of the package
    words both).
    """
    try:
        from funsuite_bgc_np.setup_tools import container_image_problem
    except ImportError as exc:
        raise WorkflowError(
            "use_container is enabled, but the 'funsuite_bgc_np' package that verifies the "
            f"images is not importable in this environment ({exc}). Activate the "
            "funsuite-bgc-np environment and run 'funsuite setup' before starting the workflow."
        ) from exc
    problem = container_image_problem(tool, image)
    return [problem] if problem else []


def gate_container_images(use_apptainer):
    """{tool: local image} of the active tools whose rule runs in an image: the onstart gate
    verifies each of them inside its image instead of on the host (T81). `use_apptainer` says
    whether Snakemake runs `container:` directives (--use-apptainer); without it the rules would
    run on the host, whose toolkits the gate did not verify, so that combination stops the run.
    """
    images = {}
    for tool in CONTAINERIZED_TOOLS:
        if tool in _active_step1_tools():
            image = get_container(tool)
            if image:
                images[tool] = image
    if images and not use_apptainer:
        rules = ", ".join(f"{tool}_mining" for tool in images)
        raise WorkflowError(
            f"use_container is true, so {rules} should run in "
            f"{', '.join(sorted(set(images.values())))}, but Snakemake was started without "
            "--use-apptainer and would run these rules on the host instead. Add "
            "--use-apptainer (with --use-conda), or set use_container: false to run them on "
            "their conda envs."
        )
    return images


# Step 1 producers. Mining tools read the genome; corefinder, mibig_blast and bigscape
# read the mining outputs (and must therefore never depend on their own directory);
# bgc_consolidation reads all of them.
STEP1_MINING_TOOLS = [
    "antismash",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "cassis",
    "smips",
    "starfish",
]
STEP1_ANNOTATION_TOOLS = ["corefinder", "mibig_blast", "bigscape"]


def _active_step1_tools():
    return config.get("tools", {}).get("step1", ["antismash", "consolidate"])


def _check_cassis_anchor_source():
    """cassis.pl runs once per anchor gene and has no genome-wide mode: an active cassis needs
    `cassis.anchors`, `cassis.anchors_file` or `cassis.anchors_from_smips`, and the last one
    needs smips listed too, so that the onstart gate verifies it. Checked when the workflow is
    parsed, before any job runs (as `funsuite mine` refuses cassis without anchors)."""
    if "cassis" not in _active_step1_tools():
        return
    cfg = config.get("cassis") or {}
    if cfg.get("anchors_from_smips"):
        if "smips" not in _active_step1_tools():
            raise WorkflowError(
                "cassis.anchors_from_smips reads results/<sample>/smips/<sample>_smips_anchors.txt: "
                "add 'smips' to tools.step1 (the onstart gate verifies only the listed tools)."
            )
    elif not (cfg.get("anchors") or cfg.get("anchors_file")):
        raise WorkflowError(
            "'cassis' is in tools.step1 but has no anchor genes: set cassis.anchors, "
            "cassis.anchors_file or cassis.anchors_from_smips (with 'smips' in tools.step1)."
        )


_check_cassis_anchor_source()


def _check_corefinder_reads_antismash():
    """`corefinder` in tools.step1 needs `antismash` there too (T118). The corefinder_annotation rule
    declares the active mining tools' directories as its input, but its job is handed
    `results/<sample>` and `corefinder.find_corefinder_inputs` reads the region GenBank files of
    antiSMASH by convention (`results/<sample>/antismash/*.region*.gbk`); without that directory
    the job fails with "No GenBank files or antiSMASH regions were found in CoreFinder input",
    after every other tool has run, and neither the dry run nor the onstart gate could tell.
    Declaring `results/{sample}/antismash` as the rule's input instead would add antiSMASH to the
    run without being asked, so the workflow stops when it is parsed, a dry run included.
    """
    tools = _active_step1_tools()
    if "corefinder" in tools and "antismash" not in tools:
        raise WorkflowError(
            "corefinder reads antiSMASH's region GenBank files (results/<sample>/antismash): add "
            "antismash to tools.step1 or drop corefinder (config/README.md)."
        )


_check_corefinder_reads_antismash()

#: Keys of the `consolidation:` section: exactly what the bgc_consolidation rule reads.
CONSOLIDATION_CONFIG_KEYS = (
    "strategy",
    "min_overlap_bp",
    "min_overlap_fraction",
    "skip_bigscape",
    "skip_mibig_blast",
    "skip_corefinder",
    "threads",
    "mem_mb",
    "time_min",
)


def _check_consolidation_keys():
    """Any other `consolidation:` key (a typo, or a setting that was removed, such as the
    Starship element distance cutoff retired in T90) stops the workflow when it is parsed,
    instead of being ignored silently."""
    unknown = sorted(
        set(config.get("consolidation") or {}) - set(CONSOLIDATION_CONFIG_KEYS)
    )
    if unknown:
        raise WorkflowError(
            f"Unknown key(s) in the 'consolidation' config section: {', '.join(unknown)}. "
            f"The bgc_consolidation rule reads only {', '.join(CONSOLIDATION_CONFIG_KEYS)} "
            "(config/README.md); remove the other keys."
        )


_check_consolidation_keys()

#: Values of `consolidation.strategy` (T96): the Step 1 strategies registered in
#: workflow/scripts/factory.py (`StrategyFactory.list_mining_strategies()`), which
#: tests/test_workflow_patterns.py keeps equal to this tuple.
MINING_STRATEGIES = ("consensus",)


def _check_consolidation_strategy():
    """`consolidation.strategy` names the Step 1 strategy the bgc_consolidation rule runs through
    StrategyFactory. A name that is not registered, or a null value, stops the workflow when it is
    parsed, naming the key and the valid choices, instead of failing inside a job."""
    strategy = (config.get("consolidation") or {}).get("strategy", "consensus")
    if (
        not isinstance(strategy, str)
        or strategy.lower().strip() not in MINING_STRATEGIES
    ):
        raise WorkflowError(
            f"Unknown mining strategy {strategy!r} (config key 'consolidation.strategy'). "
            f"Valid choices: [{', '.join(MINING_STRATEGIES)}] (config/README.md)."
        )


_check_consolidation_strategy()

#: Keys of the `timeouts:` section (T88): the tools and steps whose rule script applies one.
#: tests/test_workflow_patterns.py keeps them equal to funsuite_bgc_np.defaults.TOOL_TIMEOUTS_MIN.
TIMEOUT_CONFIG_KEYS = (
    "antismash",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "cassis",
    "smips",
    "starfish",
    "corefinder",
    "mibig_blast",
    "bigscape",
    "consolidation",
    "step2",
    "step3",
    "step4",
    "bgc_mac_map",
    "admet_ai",
    "chamois",
)


def _check_timeouts():
    """A misspelt `timeouts:` key would leave its job without a limit, and a limit that is not a
    positive number of minutes cannot be applied: both stop the workflow when it is parsed.
    """
    timeouts = config.get("timeouts") or {}
    unknown = sorted(set(timeouts) - set(TIMEOUT_CONFIG_KEYS))
    if unknown:
        raise WorkflowError(
            f"Unknown key(s) in the 'timeouts' config section: {', '.join(unknown)}. "
            f"Known keys: {', '.join(TIMEOUT_CONFIG_KEYS)} (config/README.md)."
        )
    bad = sorted(
        key
        for key, value in timeouts.items()
        if value is not None
        and (
            isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0
        )
    )
    if bad:
        raise WorkflowError(
            f"'timeouts' must be positive numbers of minutes; not so for: {', '.join(bad)}."
        )


_check_timeouts()


def get_cassis_smips_input(wildcards):
    """The sample's SMIPS output when `cassis.anchors_from_smips` is set: cassis_mining reads its
    <sample>_smips_anchors.txt (`funsuite cassis --anchors-from-smips`), so smips runs first.
    """
    if (config.get("cassis") or {}).get("anchors_from_smips"):
        return [f"results/{wildcards.sample}/smips"]
    return []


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
