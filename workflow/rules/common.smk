"""Common helpers, sample sheet ingestion, and shared workflow functions."""

from pathlib import Path
import pandas as pd
from snakemake.exceptions import WorkflowError
from snakemake.logging import logger

# ------------------------------------------------------------------------------
# Sample sheet (T145)
# ------------------------------------------------------------------------------
# `config["samples"]` (default config/samples.tsv) is the tab-separated sheet that lists the
# samples to run. It is the user's own copy of config/samples.example.tsv and is git-ignored
# (`*.tsv`), so a fresh clone has none. Three outcomes, never a silent one:
#   - no file at that path: every folder under data/genomes/ is a sample, and the line logged
#     when the workflow is parsed (a dry run shows it) names them, or says that there are none;
#   - a file that is unreadable, empty, lacks `sample_id` or `path`, or holds a row that cannot
#     be run (no sample_id, a repeated sample_id, no path, a path that does not exist): the
#     workflow stops when it is parsed, naming the file and every problem, never falling back
#     to discovery or to `data/genomes/<sample>` in its place;
#   - a valid sheet: its samples run, and the line logged names them and the file.
#: The columns a sheet cannot do without; `format`, `organism`, `strain`, `taxonomy` and
#: `tax_id` are optional (SAMPLE_METADATA_COLUMNS below; config/README.md).
SAMPLE_SHEET_REQUIRED_COLUMNS = ("sample_id", "path")
#: Where the samples come from when there is no sheet at all.
GENOMES_DIR = "data/genomes"


def _blank(value):
    """True for a sample-sheet cell that holds nothing (missing, or only whitespace)."""
    return pd.isna(value) or not str(value).strip()


def read_sample_sheet(sheet):
    """The sample sheet at `sheet` as a DataFrame indexed by `sample_id`; None when no file
    exists there (discovery of data/genomes/* then applies).

    A file that exists must be usable: anything else raises a WorkflowError that names the file
    and the problem, so the workflow stops when it is parsed (`snakemake -n` included) instead
    of running on other samples than the sheet lists. `format` and the metadata columns are not
    checked here; a `path` is relative to the directory Snakemake runs in.
    """
    sheet = Path(sheet)
    if not sheet.exists():
        return None
    if not sheet.is_file():
        raise WorkflowError(
            f"Sample sheet {sheet} is not a file (config key 'samples', config/README.md)."
        )
    layout = (
        "a tab-separated table: a header row with the columns "
        + " and ".join(SAMPLE_SHEET_REQUIRED_COLUMNS)
        + ", then one row per sample (config/samples.example.tsv, config/README.md)"
    )
    try:
        # utf-8-sig: a spreadsheet's "UTF-8" export starts with a byte order mark that would
        # otherwise become part of the first column's name.
        table = pd.read_csv(sheet, sep="\t", dtype=str, encoding="utf-8-sig")
    except pd.errors.EmptyDataError as exc:
        raise WorkflowError(
            f"Sample sheet {sheet} is empty. It must be {layout}."
        ) from exc
    except Exception as exc:
        raise WorkflowError(
            f"Sample sheet {sheet} cannot be read ({type(exc).__name__}: "
            f"{str(exc).strip()}). It must be {layout}."
        ) from exc
    missing = [c for c in SAMPLE_SHEET_REQUIRED_COLUMNS if c not in table.columns]
    if missing:
        raise WorkflowError(
            f"Sample sheet {sheet} lacks the required column(s): {', '.join(missing)}. Its "
            f"header row has: {', '.join(str(c) for c in table.columns)}. It must be {layout}."
        )
    table = table.dropna(how="all")
    if table.empty:
        raise WorkflowError(
            f"Sample sheet {sheet} has a header row but no sample. It must be {layout}."
        )
    problems = []
    seen = set()
    for row in table.to_dict("records"):
        sample, path = row["sample_id"], row["path"]
        if _blank(sample):
            given = ", ".join(f"{k}={v!r}" for k, v in row.items() if not _blank(v))
            problems.append(f"a row has no sample_id ({given})")
            continue
        if sample in seen:
            problems.append(f"sample_id {sample!r} is listed more than once")
        seen.add(sample)
        if _blank(path):
            problems.append(f"sample {sample!r} has no path")
        elif not Path(path).exists():
            where = "" if Path(path).is_absolute() else f" (read from {Path.cwd()})"
            fallback = Path(GENOMES_DIR) / sample
            problems.append(
                f"sample {sample!r}: path {path!r} does not exist{where}"
                + (
                    f"; {fallback} does, set the path to it"
                    if fallback.exists()
                    else ""
                )
            )
    if problems:
        raise WorkflowError(
            f"Sample sheet {sheet} cannot be used:\n  - "
            + "\n  - ".join(dict.fromkeys(problems))
            + "\nFix the sheet (config/README.md, config/samples.example.tsv); the workflow "
            f"never falls back to {GENOMES_DIR}/ for a sheet that exists."
        )
    return table.set_index("sample_id", drop=False)


samples_file = config.get("samples", "config/samples.tsv")
if not isinstance(samples_file, str) or not samples_file.strip():
    raise WorkflowError(
        f"The config key 'samples' must be the path of the sample sheet, not {samples_file!r} "
        "(default config/samples.tsv; config/README.md)."
    )

SAMPLES_DF = read_sample_sheet(samples_file)

if SAMPLES_DF is not None:
    GENOMES = sorted(SAMPLES_DF["sample_id"].tolist())
    logger.info(f"Samples ({len(GENOMES)}): {', '.join(GENOMES)} (from {samples_file})")
else:
    GENOMES = sorted(
        set(glob_wildcards(GENOMES_DIR + "/{sample}/{genome_file}").sample)
    )
    if GENOMES:
        logger.info(
            f"No sample sheet at {samples_file}: processing every genome folder under "
            f"{GENOMES_DIR}/: {', '.join(GENOMES)}"
        )
    else:
        logger.info(
            f"No sample sheet at {samples_file} and no genome folder under {GENOMES_DIR}/: "
            "no sample to process (copy config/samples.example.tsv to config/samples.tsv and "
            "list your genomes)"
        )


def get_genome_input(wildcards):
    """Retrieve authoritative input path for a sample.

    A sample of the sheet reads the `path` of its row, which exists (read_sample_sheet checked
    it when the workflow was parsed). Any other sample (discovery without a sheet, or a target
    named on the command line that the sheet does not list) reads its folder under
    data/genomes/, which Snakemake reports as a missing input when it is absent.
    """
    sample = wildcards.sample
    if SAMPLES_DF is not None and sample in SAMPLES_DF.index:
        return str(Path(SAMPLES_DF.loc[sample, "path"]))
    return str(Path(GENOMES_DIR) / sample)


# ------------------------------------------------------------------------------
# Threads of a rule (T100, board decision 17): every available core by default
# ------------------------------------------------------------------------------
# No rule carries a thread number of its own. A rule's `threads` is `workflow.cores`, the
# cores Snakemake was given (`--cores N`, `--cores all` or `-j N`; a dry run without `--cores`
# counts 1), which Snakemake caps a rule's threads at anyway, so the tool and the rule run on
# every core the run may use. The `threads:` key of a rule's config section (`antismash:`,
# `fbgm:`, ..., `chemical_structure:`) is an optional override, absent by default: set it to run several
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

#: Rules that accept a `container:` directive, keyed by their `tools.bgc_mining` name.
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
    if tool not in CONTAINER_IMAGES and tool in _active_bgc_mining_tools():
        raise WorkflowError(
            f"use_container is enabled but config['containers'] has no entry for the "
            f"active tool '{tool}'. Add containers.{tool} (the definitions in "
            f"workflow/containers/ and config/README.md list the images), set it to an "
            f"empty string to run '{tool}' outside a container, or drop it from "
            f"tools.bgc_mining."
        )
    image = str(CONTAINER_IMAGES.get(tool) or "").strip() or None
    if image and tool in _active_bgc_mining_tools():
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
        if tool in _active_bgc_mining_tools():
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
BGC_MINING_MINING_TOOLS = [
    "antismash",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "cassis",
    "smips",
    "starfish",
]
BGC_MINING_ANNOTATION_TOOLS = ["corefinder", "mibig_blast", "bigscape"]


def _active_bgc_mining_tools():
    return config.get("tools", {}).get("bgc_mining", ["antismash", "consolidate"])


# ------------------------------------------------------------------------------
# Known config keys (T250): steps are named by their function
# ------------------------------------------------------------------------------
# The workflow reads only the keys below. A key it does not know (a typo, or a key it no longer
# reads) would be ignored silently and the defaults would run in its place, so it stops the
# workflow when it is parsed, a dry run included, with one generic message per section that lists
# the known keys (the `timeouts:` section has its own check, `_check_timeouts` below). There is
# no alias: a key is renamed in the config, never translated here.
#: Top-level keys of the config: the sections the workflow (Snakefile, rules, rule scripts and the
#: onstart gate) reads. tests/test_config_step_keys.py keeps this equal to what the workflow reads.
CONFIG_TOP_LEVEL_KEYS = (
    "samples",
    "dirs",
    "use_container",
    "containers",
    "tools",
    "timeouts",
    "antismash",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "cassis",
    "interproscan",
    "smips",
    "starfish",
    "corefinder",
    "mibig_blast",
    "bigscape",
    "consolidation",
    "bgc_annotate",
    "chemical_structure",
    "chemical_classification",
    "bioactivity_properties",
    "npclassifier",
    "classyfire",
    "deeppk",
)
#: Keys of the `tools:` section: one tool list per step, named by the step's function.
#: `bgc_annotate` lists BGC Annotate's annotators (T265; antismash_harvest since T267).
TOOLS_CONFIG_KEYS = (
    "bgc_mining",
    "bgc_annotate",
    "chemical_structure",
    "chemical_classification",
    "bioactivity_properties",
)


def _unknown_keys(section, known, where):
    """The line naming the keys of `section` that are not in `known`, or None when there is none."""
    unknown = sorted(str(key) for key in set(section or {}) - set(known))
    if not unknown:
        return None
    return (
        f"Unknown key(s) {where}: {', '.join(unknown)}. Known keys: {', '.join(known)}."
    )


def _check_config_keys():
    """An unknown top-level key or `tools:` key stops the workflow when it is parsed (T250)."""
    problems = [
        line
        for line in (
            _unknown_keys(
                config, CONFIG_TOP_LEVEL_KEYS, "at the top level of the config"
            ),
            _unknown_keys(
                config.get("tools"), TOOLS_CONFIG_KEYS, "in the 'tools' config section"
            ),
        )
        if line
    ]
    if problems:
        raise WorkflowError(
            "\n".join(problems)
            + "\nRemove or rename them: the workflow would not read them (config/README.md)."
        )


_check_config_keys()


def _check_cassis_anchor_source():
    """cassis.pl runs once per anchor gene and has no genome-wide mode: an active cassis needs
    `cassis.anchors`, `cassis.anchors_file` or `cassis.anchors_from_smips`, and the last one
    needs smips listed too, so that the onstart gate verifies it. Checked when the workflow is
    parsed, before any job runs (as `funsuite bgc-mining` refuses cassis without anchors).
    """
    if "cassis" not in _active_bgc_mining_tools():
        return
    cfg = config.get("cassis") or {}
    if cfg.get("anchors_from_smips"):
        if "smips" not in _active_bgc_mining_tools():
            raise WorkflowError(
                "cassis.anchors_from_smips reads results/<sample>/smips/<sample>_smips_anchors.txt: "
                "add 'smips' to tools.bgc_mining (the onstart gate verifies only the listed tools), or set "
                "cassis.anchors_from_smips: false and give cassis.anchors or cassis.anchors_file."
            )
    elif not (cfg.get("anchors") or cfg.get("anchors_file")):
        raise WorkflowError(
            "'cassis' is in tools.bgc_mining but has no anchor genes: set cassis.anchors, "
            "cassis.anchors_file or cassis.anchors_from_smips (with 'smips' in tools.bgc_mining)."
        )


_check_cassis_anchor_source()


def _check_corefinder_reads_antismash():
    """`corefinder` in tools.bgc_mining needs `antismash` there too (T118). The corefinder_annotation rule
    declares the active mining tools' directories as its input, but its job is handed
    `results/<sample>` and `corefinder.find_corefinder_inputs` reads the region GenBank files of
    antiSMASH by convention (`results/<sample>/antismash/*.region*.gbk`); without that directory
    the job fails with "No GenBank files or antiSMASH regions were found in CoreFinder input",
    after every other tool has run, and neither the dry run nor the onstart gate could tell.
    Declaring `results/{sample}/antismash` as the rule's input instead would add antiSMASH to the
    run without being asked, so the workflow stops when it is parsed, a dry run included.
    """
    tools = _active_bgc_mining_tools()
    if "corefinder" in tools and "antismash" not in tools:
        raise WorkflowError(
            "corefinder reads antiSMASH's region GenBank files (results/<sample>/antismash): add "
            "antismash to tools.bgc_mining or drop corefinder (config/README.md)."
        )


_check_corefinder_reads_antismash()

#: Keys of the `consolidation:` section: exactly what the bgc_consolidation rule reads.
CONSOLIDATION_CONFIG_KEYS = (
    "strategy",
    "min_overlap_bp",
    "min_overlap_fraction",
    "captain_max_distance_bp",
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


def _check_captain_max_distance():
    """`consolidation.captain_max_distance_bp` is a whole number of bp, 0 or more (T192): the
    farthest a starfish candidate captain may lie from a BGC to be reported as its nearest one.
    Anything else (a negative number, a float, a string such as YAML's `1e3`, a bool) stops the
    workflow when it is parsed, naming the key, instead of failing inside the consolidation job
    or reporting every captain or none. Unset (or null) keeps `funsuite consolidate`'s default.
    """
    value = (config.get("consolidation") or {}).get("captain_max_distance_bp")
    if value is not None and (
        isinstance(value, bool) or not isinstance(value, int) or value < 0
    ):
        raise WorkflowError(
            f"'consolidation.captain_max_distance_bp' must be a whole number of bp, 0 or more; "
            f"got {value!r} (config/README.md)."
        )


_check_captain_max_distance()

#: `chemical_structure:` keys that were removed, with what replaced them. A workflow that still
#: sets one stops when it is parsed, naming the replacement: refused, never ignored and never read
#: as an alias (the retired-setting pattern of T130 / T131).
RETIRED_CHEMICAL_STRUCTURE_KEYS = {
    "maspr_startup_timeout": (
        "MASPR no longer runs a server (T190), so there is no start-up to wait for: upstream's "
        "predictor is called by a batch driver process in the funsuite-maspr environment. The "
        "driver run is bounded by `timeouts.chemical_structure` (`funsuite chemical-structure --timeout-min`), and "
        "`timeouts.maspr` for the standalone `funsuite maspr`"
    ),
}


def _check_chemical_structure_retired_keys():
    """A removed `chemical_structure:` key (see RETIRED_CHEMICAL_STRUCTURE_KEYS) stops the workflow when it is parsed."""
    retired = sorted(
        set(config.get("chemical_structure") or {})
        & set(RETIRED_CHEMICAL_STRUCTURE_KEYS)
    )
    if retired:
        raise WorkflowError(
            "Removed key(s) in the 'chemical_structure' config section: "
            + "; ".join(
                f"chemical_structure.{key}: {RETIRED_CHEMICAL_STRUCTURE_KEYS[key]}"
                for key in retired
            )
            + ". Remove the key (config/README.md)."
        )


_check_chemical_structure_retired_keys()

#: Models `chemical_structure.paras.model` may name (T243): the `funsuite chemical-structure --paras-model` choices,
#: `funsuite_bgc_np.paras.PARAS_MODEL_KEYS`, which tests/test_workflow_patterns.py keeps equal to this tuple.
PARAS_MODEL_KEYS = ("paras", "paras-all-substrates", "parasect", "parasect-bacterial")
#: Keys of the `chemical_structure.paras:` section: the opt-in switch and the model.
CHEMICAL_STRUCTURE_PARAS_KEYS = ("enabled", "model")


def _check_chemical_structure_paras():
    """`chemical_structure.paras` (T243, opt-in): a mapping of `enabled` and `model`, the model one of PARAS_MODEL_KEYS.
    A misspelt key or an unknown model stops the workflow when it is parsed, instead of a job that runs
    without PARAS or fails after Steps 1."""
    section = (config.get("chemical_structure") or {}).get("paras")
    if section is None:
        return
    if not isinstance(section, dict):
        raise WorkflowError(
            f"'chemical_structure.paras' must be a mapping of {', '.join(CHEMICAL_STRUCTURE_PARAS_KEYS)}; got {section!r} (config/README.md)."
        )
    unknown = sorted(set(section) - set(CHEMICAL_STRUCTURE_PARAS_KEYS))
    if unknown:
        raise WorkflowError(
            f"Unknown key(s) in 'chemical_structure.paras': {', '.join(unknown)}. Known: {', '.join(CHEMICAL_STRUCTURE_PARAS_KEYS)} "
            "(config/README.md)."
        )
    model = section.get("model")
    if model not in (None, "") and model not in PARAS_MODEL_KEYS:
        raise WorkflowError(
            f"Unknown PARAS model {model!r} (config key 'chemical_structure.paras.model'). Valid choices: "
            f"[{', '.join(PARAS_MODEL_KEYS)}] (config/README.md)."
        )


_check_chemical_structure_paras()

#: `npclassifier:` keys of the REST call NP-Classifier no longer makes (T191): the endpoint, request
#: timeout, retries, request rate and answer cache. Only `enabled` is left. A workflow that still sets
#: one stops when it is parsed, naming the new behaviour (refused, never ignored and never an alias).
#: tests/test_workflow_patterns.py keeps this tuple equal to
#: funsuite_bgc_np.npclassifier.RETIRED_REST_SETTINGS.
RETIRED_NPCLASSIFIER_KEYS = (
    "endpoint",
    "timeout_s",
    "max_retries",
    "requests_per_second",
    "cache_dir",
)


def _check_npclassifier_retired_keys():
    """A removed `npclassifier:` key (see RETIRED_NPCLASSIFIER_KEYS) stops the workflow when it is parsed."""
    section = config.get("npclassifier") or {}
    retired = [key for key in RETIRED_NPCLASSIFIER_KEYS if key in section]
    if retired:
        raise WorkflowError(
            "Removed key(s) in the 'npclassifier' config section: "
            + ", ".join(f"npclassifier.{key}" for key in retired)
            + ". NP-Classifier no longer runs through the GNPS2 REST service (T191), so there is no "
            "endpoint, request timeout, retry count, request rate or answer cache to set: upstream's "
            "classifier runs locally in the funsuite-npclassifier environment that "
            "'funsuite setup --tools npclassifier' installs, bounded by `timeouts.chemical_classification` "
            "(`timeouts.npclassifier` for the standalone `funsuite npclassifier`). Only "
            "`npclassifier.enabled` is read. Remove the key(s) (config/README.md)."
        )


_check_npclassifier_retired_keys()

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

#: Values of `bgc_annotate.strategy` (T265): the BGC Annotate strategies registered in
#: workflow/scripts/factory.py (`StrategyFactory.list_annotate_strategies()`), which
#: tests/test_workflow_patterns.py keeps equal to this tuple.
BGC_ANNOTATE_STRATEGIES = ("ensemble",)
#: The annotators `tools.bgc_annotate` may list: the ones that are built
#: (`funsuite_bgc_np.bgc_annotate.ANNOTATORS`, which tests/test_annotation_runner.py keeps equal to
#: this tuple). T267 built antismash_harvest, T268 interproscan_ingest, T269 context_ingest, T275
#: localization, T276 transcription_factors; cards T270-T279 add the others.
BGC_ANNOTATE_ANNOTATORS = (
    "antismash_harvest",
    "interproscan_ingest",
    "context_ingest",
    "localization",
    "transcription_factors",
)
#: The built annotators the specification runs by default (`bgc_annotate.default_annotator_names()`; a
#: test keeps the two equal). A config without `tools.bgc_annotate` runs those whose BGC Mining input
#: tools.bgc_mining makes (`_bgc_annotate_annotators`, as a web job does).
BGC_ANNOTATE_DEFAULT_ANNOTATORS = (
    "antismash_harvest",
    "interproscan_ingest",
    "context_ingest",
    "localization",
    "transcription_factors",
)
#: The BGC Mining tools whose output an annotator reads (`Annotator.reads_bgc_mining_tools`, kept equal
#: by a test): antismash_harvest reads results/<sample>/antismash (T267), interproscan_ingest the
#: genome-wide run in results/<sample>/interproscan (T268; it also reads SMIPS's tables when smips ran,
#: which the consolidated report the rule waits for already depends on). context_ingest (T269) reads the
#: consolidated report alone, the rule's own input, so it has no entry: it needs no BGC Mining tool.
#: localization (T275) reads the signal-peptide and topology members of the same run, and
#: transcription_factors (T276) its domain matches.
BGC_ANNOTATE_READS_BGC_MINING = {
    "antismash_harvest": ("antismash",),
    "interproscan_ingest": ("interproscan",),
    "localization": ("interproscan",),
    "transcription_factors": ("interproscan",),
}


def _bgc_annotate_annotators():
    """The annotators the bgc_annotate rule runs: `tools.bgc_annotate` as written (a listed annotator whose
    BGC Mining tool does not run stops the parse, `_check_bgc_annotate`), or, when the key is absent, the
    default ones whose BGC Mining input tools.bgc_mining makes (`annotators_for_bgc_mining`, T267).
    """
    tools = config.get("tools") or {}
    if "bgc_annotate" in tools:
        return tools["bgc_annotate"]
    return [
        name
        for name in BGC_ANNOTATE_DEFAULT_ANNOTATORS
        if all(
            tool in _active_bgc_mining_tools()
            for tool in BGC_ANNOTATE_READS_BGC_MINING.get(name, ())
        )
    ]


def get_bgc_annotate_bgc_mining_inputs(wildcards):
    """The BGC Mining outputs the listed annotators read beside the consolidated report (T267):
    results/{sample}/antismash for antismash_harvest. Declared so that the rule waits for them and is
    re-run when they change; `_check_bgc_annotate` has already refused a list whose BGC Mining tool is
    not in tools.bgc_mining."""
    tools = sorted(
        {
            tool
            for name in _bgc_annotate_annotators()
            for tool in BGC_ANNOTATE_READS_BGC_MINING.get(name, ())
        }
    )
    return [f"results/{wildcards.sample}/{tool}" for tool in tools]


#: Keys of the `bgc_annotate:` section: exactly what the bgc_annotate rule reads.
BGC_ANNOTATE_CONFIG_KEYS = ("strategy", "threads", "mem_mb", "time_min")


def _check_bgc_annotate():
    """BGC Annotate (T265): `tools.bgc_annotate` is a list of built annotators, `bgc_annotate.strategy` a
    registered strategy and the `bgc_annotate:` section holds only the keys the rule reads. Anything else
    stops the workflow when it is parsed, naming the key, instead of a job that runs other annotators than
    the ones asked for or fails after BGC Mining."""
    annotators = _bgc_annotate_annotators()
    if not isinstance(annotators, list):
        raise WorkflowError(
            f"'tools.bgc_annotate' must be a list of annotators (empty: none runs); got {annotators!r} "
            "(config/README.md)."
        )
    unknown = [str(name) for name in annotators if name not in BGC_ANNOTATE_ANNOTATORS]
    if unknown:
        known = (
            ", ".join(BGC_ANNOTATE_ANNOTATORS)
            or "none is built yet (cards T267-T279 build them)"
        )
        raise WorkflowError(
            f"Unknown BGC Annotate annotator(s) in tools.bgc_annotate: {', '.join(unknown)}. "
            f"Built annotators: {known} (config/README.md)."
        )
    if len(set(annotators)) != len(annotators):
        raise WorkflowError(
            f"'tools.bgc_annotate' names an annotator twice: {', '.join(map(str, annotators))}."
        )
    for name in annotators:
        missing = [
            tool
            for tool in BGC_ANNOTATE_READS_BGC_MINING.get(name, ())
            if tool not in _active_bgc_mining_tools()
        ]
        if missing:
            raise WorkflowError(
                f"The BGC Annotate annotator {name} reads the output of {', '.join(missing)} "
                f"(results/<sample>/{missing[0]}), which tools.bgc_mining does not run: add "
                f"{', '.join(missing)} to tools.bgc_mining or drop {name} from tools.bgc_annotate "
                "(config/README.md)."
            )
    section = config.get("bgc_annotate") or {}
    if not isinstance(section, dict):
        raise WorkflowError(
            f"'bgc_annotate' must be a mapping of {', '.join(BGC_ANNOTATE_CONFIG_KEYS)}; got {section!r} "
            "(config/README.md)."
        )
    unknown = sorted(str(key) for key in set(section) - set(BGC_ANNOTATE_CONFIG_KEYS))
    if unknown:
        raise WorkflowError(
            f"Unknown key(s) in the 'bgc_annotate' config section: {', '.join(unknown)}. "
            f"The bgc_annotate rule reads only {', '.join(BGC_ANNOTATE_CONFIG_KEYS)} (config/README.md); "
            "remove the other keys."
        )
    strategy = section.get("strategy", "ensemble")
    if (
        not isinstance(strategy, str)
        or strategy.lower().strip() not in BGC_ANNOTATE_STRATEGIES
    ):
        raise WorkflowError(
            f"Unknown BGC Annotate strategy {strategy!r} (config key 'bgc_annotate.strategy'). "
            f"Valid choices: [{', '.join(BGC_ANNOTATE_STRATEGIES)}] (config/README.md)."
        )


_check_bgc_annotate()

#: Keys of the `timeouts:` section (T88): the tools and steps whose rule script applies one.
#: tests/test_workflow_patterns.py keeps them equal to funsuite_bgc_np.defaults.TOOL_TIMEOUTS_MIN.
TIMEOUT_CONFIG_KEYS = (
    "antismash",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "cassis",
    "interproscan",
    "smips",
    "starfish",
    "corefinder",
    "mibig_blast",
    "bigscape",
    "consolidation",
    "bgc_annotate",
    "chemical_structure",
    "chemical_classification",
    "bioactivity_properties",
    "bgc_mac_map",
    "admet_ai",
    "chamois",
    "maspr",
    "npclassifier",
    "paras",
    "deeploc2",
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


# ------------------------------------------------------------------------------
# The genome-wide InterProScan run and SMIPS (T256, decisions 32 and 35)
# ------------------------------------------------------------------------------
#: `smips:` keys of the time when SMIPS ran InterProScan itself; the genome-wide run took them over.
RETIRED_SMIPS_KEYS = {
    "interproscan": "interproscan.install_dir",
    "precalc_lookup": "interproscan.precalc_lookup",
}


def smips_reads_interproscan_run():
    """True when smips_mining reads the genome-wide run of the interproscan rule: `smips` is a BGC
    Mining tool and `smips.interproscan_tsv` names no TSV computed elsewhere."""
    return "smips" in _active_bgc_mining_tools() and not (
        config.get("smips") or {}
    ).get("interproscan_tsv")


def _check_smips_reads_interproscan():
    """SMIPS runs once, on the one InterProScan run (decision 35): `smips` without `interproscan` in
    tools.bgc_mining and without `smips.interproscan_tsv` stops the workflow when it is parsed, as
    `funsuite bgc-mining` refuses it; so does a `smips:` key the genome-wide run took over.
    """
    smips_config = config.get("smips") or {}
    retired = sorted(set(smips_config) & set(RETIRED_SMIPS_KEYS))
    if retired:
        raise WorkflowError(
            "SMIPS no longer runs InterProScan in the workflow: it reads the genome-wide run of the "
            "interproscan rule (T256). Move "
            + ", ".join(f"smips.{key} to {RETIRED_SMIPS_KEYS[key]}" for key in retired)
            + " (config/README.md)."
        )
    if (
        smips_reads_interproscan_run()
        and "interproscan" not in _active_bgc_mining_tools()
    ):
        raise WorkflowError(
            "smips reads the genome-wide InterProScan run (decision 35): add 'interproscan' to "
            "tools.bgc_mining, or set smips.interproscan_tsv to an InterProScan TSV computed "
            "elsewhere for the sample's proteins (config/README.md)."
        )


_check_smips_reads_interproscan()


def get_smips_interproscan_input(wildcards):
    """The sample's genome-wide InterProScan run when SMIPS reads it (an input of smips_mining)."""
    if smips_reads_interproscan_run():
        return [f"results/{wildcards.sample}/interproscan"]
    return []


def get_smips_config(wildcards):
    """The `smips:` section the adapter receives, plus `interproscan_run` (passed as
    `funsuite smips --interproscan-run`) when SMIPS reads the genome-wide run."""
    smips_config = dict(config.get("smips") or {})
    if smips_reads_interproscan_run():
        smips_config["interproscan_run"] = True
    return smips_config


def get_cassis_smips_input(wildcards):
    """The sample's SMIPS output when `cassis.anchors_from_smips` is set: cassis_mining reads its
    <sample>_smips_anchors.txt (`funsuite cassis --anchors-from-smips`), so smips runs first.
    """
    if (config.get("cassis") or {}).get("anchors_from_smips"):
        return [f"results/{wildcards.sample}/smips"]
    return []


def get_antismash_cassis_input(wildcards):
    """The sample's antiSMASH output when antiSMASH is in tools.bgc_mining (T260, decision 35): icsbgc_mining and
    cassis_mining read its JSON report (the adapter passes `--antismash-dir`) so that cassis.pl skips the anchors
    antiSMASH's own CASSIS already delimited, its core genes. CASSIS then runs once per anchor gene, and the two rules
    wait for antismash_mining.
    """
    if "antismash" in _active_bgc_mining_tools():
        return [f"results/{wildcards.sample}/antismash"]
    return []


def get_primary_mining_dirs(wildcards):
    """Active mining-tool output directories for a sample.

    Inputs of corefinder_annotation, mibig_blast and bigscape_clustering.
    """
    tools = _active_bgc_mining_tools()
    deps = [
        f"results/{wildcards.sample}/{t}" for t in BGC_MINING_MINING_TOOLS if t in tools
    ]
    if not deps:
        deps.append(f"results/{wildcards.sample}/antismash")
    return deps


def get_sample_mining_dirs(wildcards):
    """Every active Step 1 producer for a sample: mining plus corefinder/mibig_blast/bigscape.

    Input of bgc_consolidation, so annotation and GCF clustering run before consolidation.
    """
    tools = _active_bgc_mining_tools()
    deps = get_primary_mining_dirs(wildcards)
    deps.extend(
        f"results/{wildcards.sample}/{t}"
        for t in BGC_MINING_ANNOTATION_TOOLS
        if t in tools
    )
    return deps
