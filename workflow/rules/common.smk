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
# they run from `funsuite-cassis` / `funsuite-icsbgc` / `funsuite-meme`) and InterProScan
# has none (T80): InterProScan 6 is a Nextflow pipeline that starts every member tool in its
# own container itself, so the bgc_annotate rule that runs it (decision 41) drives the host's
# container engine.
#
# `use_container: true` in the config attaches the image configured under `containers:`
# to `starfish_mining`; the default (false) leaves every rule on its conda env alone and the
# workflow behaves exactly as before. The image is built during installation
# (`workflow/containers/starfish.def`, see docs/snakemake.md) and never downloaded during a run, per the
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
            + ". The container route for CASSIS and icsbgc was retired: they run from "
            "their conda envs, which 'funsuite setup' builds, with use_container on or off ("
            + "; ".join(f"{key}_mining: {REMOVED_CONTAINER_KEYS[key]}" for key in stale)
            + "). Delete the entry; use_container now applies to starfish only "
            "(config/README.md)."
        )


_check_removed_container_keys()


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
        if tool == "starfish" and GENE_PREDICTION_STARFISH:
            continue  # starfish runs in Gene Prediction, not in BGC Mining's rule (T569)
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


# BGC Mining producers. Mining tools read the genome; corefinder, mibig_blast and bigscape
# read the mining outputs (and must therefore never depend on their own directory);
# bgc_consolidation reads all of them.
BGC_MINING_MINING_TOOLS = [
    "antismash",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "cassis",
    "starfish",
]
BGC_MINING_ANNOTATION_TOOLS = ["corefinder", "mibig_blast", "bigscape"]

from funsuite_bgc_np.results_layout import layout1_samples, snakemake_path
from funsuite_bgc_np.setup_envs import rule_env_file

# The spec file a rule environment is built from on this host (T662): `conda: rule_env_file("../envs/cassis.yaml")` is that very path on macOS and
# `../envs/cassis_linux.yaml` on Linux, whose twin spec has a post-deploy script that sets what perl needs to compile its XS modules there. The same
# function picks the file `funsuite setup` pre-builds (setup_envs.prebuild_snakemake_env), so the run finds the environment already built.

# The layout of the results tree (T623): every path of the workflow below `results/<sample>/` is written as its layout-1 relative path
# and `L()` gives the one a fresh run writes (layout 2: `c_step1_bgc_mining/tools/antismash`, `h_final_output/...`), so the targets, the
# rule outputs and the inputs functions are one spelling in one layout. A rule never writes into a layout-1 tree (`_check_results_layout`).
L = snakemake_path


def _check_results_layout():
    """The rules write layout 2 (T623, `L()` above): a sample whose tree under `results/` is a layout-1 tree (`antismash/`, `consolidated/` ...)
    would get a second, layout-2 tree beside it and a mixed tree is never made, so the workflow stops when it is parsed and names the command that
    converts the tree (nothing is moved or deleted here)."""
    if L("results/x/consolidated") == "results/x/consolidated":
        return  # the layout a fresh run writes is layout 1
    old = layout1_samples("results", GENOMES)
    if old:
        raise WorkflowError(
            "These samples hold a layout-1 results tree, and the rules write layout 2: "
            + ", ".join(f"results/{name}" for name in old)
            + ". Convert each with `funsuite results migrate results/<sample>` (nothing is deleted: second copies go to trash_to_review/) "
            "or run the workflow with another --directory."
        )


# BiG-SCAPE is the one of them that gene_prediction.enabled leaves out (T616, below: `get_sample_mining_dirs`, the Snakefile's targets and onstart gate).
#: Rules that accept a `container:` directive (get_container above), keyed by their `tools.bgc_mining`
#: name: the keys of the `containers:` section (CONFIG_SECTION_KEYS below).
CONTAINERIZED_TOOLS = ("starfish",)


def _active_bgc_mining_tools():
    return config.get("tools", {}).get("bgc_mining", ["antismash", "consolidate"])


# ------------------------------------------------------------------------------
# Known config keys (T250, T367): steps are named by their function
# ------------------------------------------------------------------------------
# The workflow reads only the keys below. A key it does not know (a typo, or a key it no longer
# reads) would be ignored silently and the defaults would run in its place, so it stops the
# workflow when it is parsed, a dry run included: at the top level and in `tools:` since T250, and
# inside every section since T367 (decision 42: `chemical_structure.engin` used to run the default
# engine without a word). One generic line per section names the unknown keys and lists the known
# ones, every section is checked before the workflow stops, and the last line names each unknown key
# by its path. There is no alias: a key is renamed in the config, never translated here. A removed
# key keeps its own message, which says what replaced it: its check runs first (`containers.cassis` /
# `containers.icsbgc` above, `chemical_structure.maspr_startup_timeout`, the `npclassifier:` REST
# keys and the `dirs:` section below).
#: Top-level keys of the config: the sections the workflow (Snakefile, rules, rule scripts and the
#: onstart gate) reads. tests/test_config_step_keys.py keeps this equal to what the workflow reads.
CONFIG_TOP_LEVEL_KEYS = (
    "samples",
    "use_container",
    "containers",
    "tools",
    "timeouts",
    "gene_prediction",
    "antismash",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "cassis",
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
    "refhits",
    "eggnog",
    "kofamscan",
    "cazy",
    "cupp",
    "hitec",
    "contp",
    "merops",
    "tcdb",
    "phibase",
    "effectorp",
    "localizer",
    "funvfpred",
    "baktfold",
    "gene_prediction",
    "geneml",
    "tiberius",
    "vipsania",
    "helixer",
    "annevo",
    "metaeuk",
    "miniprot",
)
#: Keys that every rule's own section takes besides its tool's settings: `threads`, the optional
#: override `rule_cpus` reads (T100), and `mem_mb` / `time_min`, the rule's `resources:`.
RULE_CONFIG_KEYS = ("threads", "mem_mb", "time_min")
#: Keys of the `gene_prediction:` section (Gene Prediction, opt-in; T552): exactly what the gene_prediction rule, the parse-time checks and the
#: onstart gate read. `enabled` puts Gene Prediction before BGC Mining (default false), `strategy` is the Gene Prediction strategy (default `combined`, T559) and `max_sequence_bp` the longest sequence
#: the input guard accepts (unset: the command's own default, `TOOL_DEFAULTS["gene_prediction"]`), and `starfish` (T569, default false) asks Gene Prediction for starfish's six gene
#: families and the captain calls on its genes, after which BGC Mining skips starfish and reads that result. T564 adds `offline`, `host_assembly_column`
#: and `host_models_column` with the code that reads them; a key nothing reads is not listed here.
GENE_PREDICTION_CONFIG_KEYS = (
    "enabled",
    "strategy",
    "max_sequence_bp",
    "starfish",
    *RULE_CONFIG_KEYS,
)
#: Keys of the `consolidation:` section: exactly what the bgc_consolidation rule reads.
CONSOLIDATION_CONFIG_KEYS = (
    "strategy",
    "min_overlap_bp",
    "min_overlap_fraction",
    "captain_max_distance_bp",
    "every_gene",
    "skip_bigscape",
    "skip_mibig_blast",
    "skip_corefinder",
    "threads",
    "mem_mb",
    "time_min",
)
#: Keys of the `bgc_annotate:` section: exactly what the bgc_annotate rule reads, the opt-in switch
#: of each opt-in annotator (`bgc_annotate.cupp.enabled`, T339) and the off switch of the HIT-EC annotator
#: (`bgc_annotate.hitec.enabled: false`, T471) and of the ConTP annotator (`bgc_annotate.contp.enabled: false`, T540), and the opt-in
#: sensitive search of the eggNOG-mapper annotator (`bgc_annotate.eggnog_mapper.sensitive`, T594) and the off switch of DeepTMHMM2 in the
#: InterProScan run of the interproscan_ingest annotator (`bgc_annotate.deeptmhmm2.enabled: false`, T655), and the sample's host context
#: (`bgc_annotate.host_context`, T677 D2: a string, `funsuite bgc-annotate --host-context`), and the hold-out of the reference databases
#: (`bgc_annotate.holdout`, a string, and `bgc_annotate.exclude_reference_taxon`, a list of NCBI taxids; T441 part (a): `funsuite bgc-annotate --holdout` and
#: `--exclude-reference-taxon`), and the depth of the search a hold-out reads (`bgc_annotate.reference_search_depth`: a whole number of at least 25 or `all`; `funsuite
#: bgc-annotate --reference-search-depth`).
BGC_ANNOTATE_CONFIG_KEYS = (
    "strategy",
    "cupp",
    "structure_search",
    "hitec",
    "contp",
    "eggnog_mapper",
    "deeptmhmm2",
    "host_context",
    "holdout",
    "exclude_reference_taxon",
    "reference_search_depth",
    "threads",
    "mem_mb",
    "time_min",
)
#: Keys of the `bgc_annotate.cupp:` section: the opt-in switch (T339).
BGC_ANNOTATE_CUPP_KEYS = ("enabled",)
#: Keys of the `bgc_annotate.structure_search:` section (T287 split (b)): the opt-in switch of the structure search (`funsuite bgc-annotate --structure-search`) and its scope
#: (`--structure-search-scope`): `all` (every protein of 100 residues or more, the default) or `dark` (only the proteins the InterProScan rows of the same job leave unnamed).
#: The numbers of the label rule are no key (a constant of the code, `TOOL_DEFAULTS["structure_search"]`).
BGC_ANNOTATE_STRUCTURE_SEARCH_KEYS = ("enabled", "scope")
#: The values of `bgc_annotate.structure_search.scope`, the default first. Kept equal to `funsuite_bgc_np.bgc_annotate.structure_search.SCOPES` by a test.
BGC_ANNOTATE_STRUCTURE_SEARCH_SCOPES = ("all", "dark")
#: Keys of the `bgc_annotate.hitec:` section: the switch of the default-on EC predictor (T471).
BGC_ANNOTATE_HITEC_KEYS = ("enabled",)
#: Keys of the `bgc_annotate.contp:` section: the switch of the default-on transporter annotator (T540).
BGC_ANNOTATE_CONTP_KEYS = ("enabled",)
#: Keys of the `bgc_annotate.eggnog_mapper:` section: the opt-in sensitive search (T594: DIAMOND's sensitive sensitivity with --iterate
#: on the Fungi-only database, in place of its default sensitivity; `funsuite bgc-annotate --eggnog-sensitive`).
BGC_ANNOTATE_EGGNOG_MAPPER_KEYS = ("sensitive",)
#: Keys of the `bgc_annotate.deeptmhmm2:` section: the switch of DeepTMHMM2 in BGC Annotate's InterProScan run (T655: on by default;
#: `false` is `funsuite bgc-annotate --no-deeptmhmm2`).
BGC_ANNOTATE_DEEPTMHMM2_KEYS = ("enabled",)
#: The values of `bgc_annotate.host_context` (T677 D2, decision 79), the default first: where the host of the organism lives. Kept equal to
#: `funsuite_bgc_np.host_context.HOST_CONTEXTS` by tests/test_virulence_resistance_foundation.py.
BGC_ANNOTATE_HOST_CONTEXTS = ("unknown", "plant", "animal", "both")
#: The values of `bgc_annotate.holdout` (T441 part (a)), the default first: the hold-out mode of the characterized-reference databases. Kept equal to
#: `funsuite_bgc_np.bgc_annotate.reference_holdout.HOLDOUT_MODES` by tests/test_reference_holdout.py.
BGC_ANNOTATE_HOLDOUT_MODES = ("none", "species", "genus")
#: The depth of production's reference search (DIAMOND's `--max-target-seqs`) and the default of `bgc_annotate.reference_search_depth`. Kept equal to
#: `funsuite_bgc_np.refhits_db.DEFAULT_SEARCH_DEPTH` by tests/test_reference_holdout.py.
BGC_ANNOTATE_DEFAULT_SEARCH_DEPTH = 25
#: Keys of the `chemical_structure.paras:` section: the on/off switch (on by default since T453) and the model.
CHEMICAL_STRUCTURE_PARAS_KEYS = ("enabled", "model")
#: Keys of every config section that is a mapping, by its path (a nested section such as
#: `chemical_structure.paras` has its own entry): exactly what the workflow reads in it, that is the
#: rule's params, `resources:` and `threads:`, the adapter or strategy its rule script hands the
#: section to, the onstart gate and the helpers it calls, and the checks of this file. A key that only
#: a rule script sets (`antismash_dir` of icsbgc / cassis, from the rule's input; `timeout_min`, from
#: `timeouts:`) is not a config key. tests/test_config_step_keys.py keeps every entry equal to those
#: readers, so a key added to a reader without its entry (or the reverse) fails the unit tier, and
#: checks that it holds every key of the package's `TOOL_DEFAULTS` section of the same name and every
#: key the shipped configs set.
CONFIG_SECTION_KEYS = {
    "containers": CONTAINERIZED_TOOLS,
    "tools": TOOLS_CONFIG_KEYS,
    "timeouts": TIMEOUT_CONFIG_KEYS,
    "gene_prediction": GENE_PREDICTION_CONFIG_KEYS,
    "antismash": ("annotation_profile", "extra_args", *RULE_CONFIG_KEYS),
    "fbgm": (
        "pred_score_top_ratio",
        "pred_score_threshold",
        "n_submodel",
        "fbgm_script",
        *RULE_CONFIG_KEYS,
    ),
    "funbgcex": (
        "mode",
        "gap",
        "bgc_gap",
        "min_length",
        "num_checked",
        "min_identity",
        "additional_genes",
        "funbgcex_script",
        *RULE_CONFIG_KEYS,
    ),
    "icsbgc": ("evalue", "skip_cassis", "meme_bin_dir", *RULE_CONFIG_KEYS),
    "cassis": (
        "anchors",
        "anchors_file",
        "anchors_from_smips",
        "gap_length",
        "frequency",
        "max_frequency",
        "meme_evalue",
        "fimo_pvalue",
        "meme_bin_dir",
        *RULE_CONFIG_KEYS,
    ),
    "starfish": ("sketch_merge_bp", *RULE_CONFIG_KEYS),
    "corefinder": ("corefinder_script", "model_dir", *RULE_CONFIG_KEYS),
    "mibig_blast": ("evalue", "database_dir", *RULE_CONFIG_KEYS),
    "bigscape": ("cutoff", "classify", *RULE_CONFIG_KEYS),
    "consolidation": CONSOLIDATION_CONFIG_KEYS,
    "bgc_annotate": BGC_ANNOTATE_CONFIG_KEYS,
    "bgc_annotate.cupp": BGC_ANNOTATE_CUPP_KEYS,
    "bgc_annotate.structure_search": BGC_ANNOTATE_STRUCTURE_SEARCH_KEYS,
    "bgc_annotate.hitec": BGC_ANNOTATE_HITEC_KEYS,
    "bgc_annotate.contp": BGC_ANNOTATE_CONTP_KEYS,
    "bgc_annotate.eggnog_mapper": BGC_ANNOTATE_EGGNOG_MAPPER_KEYS,
    "bgc_annotate.deeptmhmm2": BGC_ANNOTATE_DEEPTMHMM2_KEYS,
    "chemical_structure": (
        "engine",
        "maspr_env",
        "maspr_k",
        "maspr_flank",
        "paras",
        "gene_scope",
        *RULE_CONFIG_KEYS,
    ),
    "chemical_structure.paras": CHEMICAL_STRUCTURE_PARAS_KEYS,
    "chemical_classification": ("method", "bgc_mac", "chamois", *RULE_CONFIG_KEYS),
    "chemical_classification.bgc_mac": ("enabled",),
    "chemical_classification.chamois": ("enabled",),
    "bioactivity_properties": ("model", "admet_ai", *RULE_CONFIG_KEYS),
    "bioactivity_properties.admet_ai": ("enabled",),
    "npclassifier": ("enabled",),
    "classyfire": (
        "enabled",
        "mirror",
        "endpoint",
        "submit_queries",
        "timeout_s",
        "max_retries",
        "requests_per_second",
        "poll_interval_s",
        "poll_timeout_s",
        "cache_dir",
    ),
    "deeppk": (
        "enabled",
        "endpoint",
        "pred_type",
        "timeout_s",
        "max_retries",
        "poll_interval_s",
        "job_timeout_s",
        "cache_dir",
    ),
}

#: `chemical_structure:` keys that were removed, with what replaced them. A workflow that still
#: sets one stops when it is parsed, naming the replacement: refused, never ignored and never read
#: as an alias (the retired-setting pattern of T130 / T131).
RETIRED_CHEMICAL_STRUCTURE_KEYS = {
    "maspr_startup_timeout": (
        "MASPR no longer runs a server, so there is no start-up to wait for: upstream's "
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
            + ". NP-Classifier no longer runs through the GNPS2 REST service, so there is no "
            "endpoint, request timeout, retry count, request rate or answer cache to set: upstream's "
            "classifier runs locally in the funsuite-npclassifier environment that "
            "'funsuite setup --tools npclassifier' installs, bounded by `timeouts.chemical_classification` "
            "(`timeouts.npclassifier` for the standalone `funsuite npclassifier`). Only "
            "`npclassifier.enabled` is read. Remove the key(s) (config/README.md)."
        )


_check_npclassifier_retired_keys()

#: Top-level sections that were removed, with what replaced them. A workflow that still sets one
#: stops when it is parsed, whatever the section holds, naming the replacement: refused, never
#: ignored and never read as an alias.
RETIRED_TOP_LEVEL_KEYS = {
    # T378 (decision 43): nothing ever read `dirs:` (genomes, results, logs, tmp), so a
    # `dirs.results: /scratch/run1` was accepted and the run still wrote results/ where it ran.
    "dirs": (
        "nothing ever read it. The workflow writes results/, logs/ and tmp/ in the "
        "directory Snakemake runs in and finds the genomes through `samples` (data/genomes/ of "
        "that directory when there is no sheet). To run elsewhere, start Snakemake with "
        "--directory <dir> (-d): results/, logs/, tmp/ and .snakemake/ are made in <dir>, and the "
        "relative paths of the config (`samples`, the sheet's `path` column) are read from it; "
        "with --use-conda, add --conda-prefix <project>/.snakemake/conda to keep the rule "
        "environments 'funsuite setup' built"
    ),
}


def _check_retired_top_level_keys():
    """A removed top-level section (RETIRED_TOP_LEVEL_KEYS) stops the workflow when it is parsed,
    before the key check: its message says what replaced it, not "Unknown key"."""
    lines = []
    for key in RETIRED_TOP_LEVEL_KEYS:
        if key not in config:
            continue
        section = config[key]
        # name the keys it sets, so the message says which settings were never applied
        set_keys = (
            sorted(str(sub) for sub in section) if isinstance(section, dict) else []
        )
        named = (
            f"{key} ({', '.join(key + '.' + sub for sub in set_keys)})"
            if set_keys
            else key
        )
        lines.append(f"{named}: {RETIRED_TOP_LEVEL_KEYS[key]}")
    if lines:
        raise WorkflowError(
            "Removed config section(s): "
            + "; ".join(lines)
            + ". Delete the section (config/README.md)."
        )


_check_retired_top_level_keys()


def _unknown_keys(section, known, where):
    """The line naming the keys of `section` that are not in `known`, or None when there is none."""
    unknown = sorted(str(key) for key in set(section or {}) - set(known))
    if not unknown:
        return None
    return (
        f"Unknown key(s) {where}: {', '.join(unknown)}. Known keys: {', '.join(known)}."
    )


def _config_section(path):
    """The value at the dotted `path` of the config, or None when a level is absent, null or not a
    mapping (a parent that is not a mapping is reported on its own line)."""
    value = config
    for name in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(name)
    return value


def _check_config_keys():
    """An unknown key at the top level of the config (T250) or in any section of CONFIG_SECTION_KEYS
    (T367), and a section that is not a mapping, stop the workflow when it is parsed, every one named
    in one message."""
    problems = []
    paths = []
    line = _unknown_keys(
        config, CONFIG_TOP_LEVEL_KEYS, "at the top level of the config"
    )
    if line:
        problems.append(line)
        paths.extend(
            sorted(str(key) for key in set(config) - set(CONFIG_TOP_LEVEL_KEYS))
        )
    for path, known in CONFIG_SECTION_KEYS.items():
        section = _config_section(path)
        if section is None:
            continue
        if not isinstance(section, dict):
            problems.append(
                f"'{path}' must be a mapping of {', '.join(known)}; got {section!r} "
                "(config/README.md)."
            )
            continue
        line = _unknown_keys(section, known, f"in the '{path}' config section")
        if line:
            problems.append(line)
            paths.extend(
                f"{path}.{key}"
                for key in sorted(str(key) for key in set(section) - set(known))
            )
    if problems:
        if paths:
            problems.append(
                f"Remove or rename them ({', '.join(paths)}): the workflow would not read "
                "them (config/README.md)."
            )
        raise WorkflowError("\n".join(problems))


_check_config_keys()


def _check_bgc_mining_tools_moved():
    """InterProScan and SMIPS are no BGC Mining tools since decision 41 (T316): the bgc_annotate rule
    runs them on the proteins of the consolidated BGCs. Listing them in tools.bgc_mining stops the
    workflow when it is parsed, instead of a list that silently runs neither."""
    moved = sorted({"interproscan", "smips"} & set(_active_bgc_mining_tools()))
    if moved:
        raise WorkflowError(
            f"tools.bgc_mining lists {', '.join(moved)}, which no longer run in BGC Mining: "
            "the bgc_annotate rule runs InterProScan and SMIPS on the proteins of the consolidated BGCs "
            "(interproscan_ingest in tools.bgc_annotate). Remove them from tools.bgc_mining (config/README.md)."
        )


_check_bgc_mining_tools_moved()


def _check_cassis_anchor_source():
    """cassis.pl runs once per anchor gene and has no genome-wide mode: an active cassis needs
    `cassis.anchors` or `cassis.anchors_file`. `cassis.anchors_from_smips` stays false (decision 41,
    T316: SMIPS no longer runs in BGC Mining, so no rule lists its anchors before cassis_mining).
    Checked when the workflow is parsed, before any job runs (as `funsuite bgc-mining` refuses cassis
    without anchors).
    """
    cfg = config.get("cassis") or {}
    if cfg.get("anchors_from_smips"):
        raise WorkflowError(
            "cassis.anchors_from_smips: SMIPS no longer runs in BGC Mining (it runs in "
            "bgc_annotate on the BGC proteins), so no SMIPS anchor exists before cassis_mining. Set "
            "cassis.anchors_from_smips: false and give cassis.anchors or cassis.anchors_file."
        )
    if "cassis" not in _active_bgc_mining_tools():
        return
    if not (cfg.get("anchors") or cfg.get("anchors_file")):
        raise WorkflowError(
            "'cassis' is in tools.bgc_mining but has no anchor genes: set cassis.anchors or "
            "cassis.anchors_file."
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

#: Models `chemical_structure.paras.model` may name (T243): the `funsuite chemical-structure --paras-model` choices,
#: `funsuite_bgc_np.paras.PARAS_MODEL_KEYS`, which tests/test_workflow_patterns.py keeps equal to this tuple.
PARAS_MODEL_KEYS = ("paras", "paras-all-substrates", "parasect", "parasect-bacterial")


def _check_chemical_structure_paras():
    """`chemical_structure.paras` (T243; on by default since T453): the model one of PARAS_MODEL_KEYS. An unknown model stops the
    workflow when it is parsed, instead of a job that fails after BGC Mining; a section that is not a mapping of
    `enabled` and `model`, or holds another key, was refused before (`_check_config_keys`, T367).
    """
    section = (config.get("chemical_structure") or {}).get("paras") or {}
    model = section.get("model")
    if model not in (None, "") and model not in PARAS_MODEL_KEYS:
        raise WorkflowError(
            f"Unknown PARAS model {model!r} (config key 'chemical_structure.paras.model'). Valid choices: "
            f"[{', '.join(PARAS_MODEL_KEYS)}] (config/README.md)."
        )


_check_chemical_structure_paras()

#: Values `chemical_structure.gene_scope` may name (T443 part b): the `funsuite chemical-structure --gene-scope` choices,
#: `funsuite_bgc_np.consolidation.models.GENE_SCOPES`, which tests/test_workflow_patterns.py keeps equal to this tuple.
GENE_SCOPES = ("core", "envelope")


def _check_chemical_structure_gene_scope():
    """`chemical_structure.gene_scope` (T443 part b): the genes of each BGC the structure step reads, one of GENE_SCOPES
    (unset keeps `funsuite chemical-structure`'s default, the core extent). Another value stops the workflow when it is
    parsed, naming the key, instead of a job that fails after BGC Mining.
    """
    scope = (config.get("chemical_structure") or {}).get("gene_scope")
    if scope not in (None, "") and scope not in GENE_SCOPES:
        raise WorkflowError(
            f"Unknown gene scope {scope!r} (config key 'chemical_structure.gene_scope'). Valid choices: "
            f"[{', '.join(GENE_SCOPES)}] (config/README.md)."
        )


_check_chemical_structure_gene_scope()

#: Values of `consolidation.strategy` (T96): the BGC Mining strategies registered in
#: workflow/scripts/factory.py (`StrategyFactory.list_mining_strategies()`), which
#: tests/test_workflow_patterns.py keeps equal to this tuple.
MINING_STRATEGIES = ("consensus",)


def _check_consolidation_strategy():
    """`consolidation.strategy` names the BGC Mining strategy the bgc_consolidation rule runs through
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
#: this tuple). T267 built antismash_harvest, T268 interproscan_ingest, T269 context_ingest, T270
#: reference_homology, T271 eggnog_mapper, T492 kofamscan, T272 dbcan, T273 merops, T274 tcdb, T275 localization, T276
#: transcription_factors, T277 catalytic_integrity, T278 p450, T339 the opt-in cupp and T471 ec_predictor_hitec (HIT-EC
#: 2.0.0, default, `bgc_annotate.hitec.enabled: false` turns it off) and T540 contp (ConTP 1.0.0, a non-commercial licence, default,
#: `bgc_annotate.contp.enabled: false` turns it off) and T600 curated_match (the curated-match decision S1 to S4, default, no switch: it reads the BGC rows of reference_homology and
#: context_ingest) and T679 phibase (DIAMOND against the host-track partitions of PHI-base 4.19: a virulence phenotype, default, needs no BGC Mining tool; the host context
#: `bgc_annotate.host_context` chooses the partition) and T680 virulence_families (the curated effector- and virulence-associated families, default, no switch: it reads the domain, peptidase_family and
#: cazy_family rows of interproscan_ingest, merops and dbcan of the same job and runs no tool) and T682 effector_predict (EffectorP 3.0 with WEKA 3.8.4, default, no switch: it runs only under
#: `bgc_annotate.host_context` plant or both, records itself not requested under any other, and writes an effector_prediction row at E4 at most) and T831 host_localization (LOCALIZER 1.0.5 with WEKA 3.6.12, default, no switch: it runs only under
#: `bgc_annotate.host_context` plant or both, on the proteins the localization annotator found a signal peptide for, cut at the cleavage site, records itself not requested under any other, and writes a
#: host_localization_prediction row at E4 at most: where the protein would go INSIDE A PLANT CELL, never the fungal cell's localization) and T683 funvfpred (FunVFPred, default, no switch: it runs only under
#: `bgc_annotate.host_context` animal or both, records itself not requested under any other, and writes a virulence_prediction row at E5, not locally calibrated) and T692 self_resistance (the two-allele duplicated-core-gene test of the resistance submodule, default, no switch: it needs the BUSCO odb12.2 datasets and the NCBI taxonomy
#: `funsuite setup` installs and reads the whole proteome from the consolidated GenBank). Reconciliation (T279) is
#: no annotator a config lists: it runs last in every BGC Annotate run.
BGC_ANNOTATE_ANNOTATORS = (
    "antismash_harvest",
    "interproscan_ingest",
    "context_ingest",
    "reference_homology",
    "eggnog_mapper",
    "kofamscan",
    "dbcan",
    "cupp",
    "merops",
    "tcdb",
    "localization",
    "transcription_factors",
    "catalytic_integrity",
    "p450",
    "ec_predictor_hitec",
    "contp",
    "phibase",
    "virulence_families",
    "effector_predict",
    "host_localization",
    "funvfpred",
    "self_resistance",
    "structure_search",
    "curated_match",
)
#: The built annotators the specification runs by default (`bgc_annotate.default_annotator_names()`; a
#: test keeps the two equal). A config without `tools.bgc_annotate` runs those whose BGC Mining input
#: tools.bgc_mining makes (`_bgc_annotate_annotators`, as a web job does). interproscan_ingest runs
#: InterProScan and SMIPS on the BGC proteins (decision 41, T316) and needs no BGC Mining tool, nor does
#: reference_homology (T270: DIAMOND against the characterized references on the BGC proteins),
#: eggnog_mapper (T271: eggNOG-mapper v3 with the eggNOG 7 data on the BGC proteins), kofamscan (T492: KofamScan with the KOfam
#: profiles on the BGC proteins), dbcan (T272:
#: run_dbcan on the BGC proteins), merops (T273: DIAMOND against the MEROPS units on the BGC proteins) or
#: tcdb (T274: DIAMOND against the TCDB proteins on the BGC proteins) or ec_predictor_hitec (T471: HIT-EC 2.0.0 on the
#: BGC proteins, off with `bgc_annotate.hitec.enabled: false`) or contp (T540: ConTP 1.0.0 on the BGC proteins, off with
#: `bgc_annotate.contp.enabled: false`) or curated_match (T600: the decision over the BGC rows of reference_homology and context_ingest, needs no BGC Mining tool) or
#: virulence_families (T680: a lookup over the rows of interproscan_ingest, merops and dbcan of the same job, which `_check_bgc_annotate` requires interproscan_ingest for);
#: effector_predict (T682: EffectorP 3.0 on the BGC proteins, needs no BGC Mining tool; host-gated to plant or both);
#: host_localization (T831: LOCALIZER 1.0.5 on the proteins `localization` found a signal peptide for, read from its rows when it runs in the same job (optional: `Annotator.reads_rows`, no refusal, and no run of its own); needs no BGC Mining tool; host-gated to plant or both);
#: funvfpred (T683: FunVFPred on the BGC proteins, needs no BGC Mining tool; host-gated to animal or both);
#: self_resistance (T692: HMMER 3.4 through pyhmmer on the whole proteome of the consolidated GenBank, needs no BGC Mining tool);
#: localization, transcription_factors, catalytic_integrity and p450 (T278: P450 clades, project groups
#: with MMseqs2, housekeeping classes and reductase fusions) read its run, so a list that names one of
#: them names it too (`resolve_annotators` refuses it otherwise, and so does `_check_bgc_annotate`).
#: p450 also reads the rows of reference_homology and eggnog_mapper when they run in the same job
#: (optional: `Annotator.reads_rows`, no refusal).
BGC_ANNOTATE_DEFAULT_ANNOTATORS = (
    "antismash_harvest",
    "interproscan_ingest",
    "context_ingest",
    "reference_homology",
    "eggnog_mapper",
    "kofamscan",
    "dbcan",
    "merops",
    "tcdb",
    "localization",
    "transcription_factors",
    "catalytic_integrity",
    "p450",
    "ec_predictor_hitec",
    "contp",
    "phibase",
    "virulence_families",
    "effector_predict",
    "host_localization",
    "funvfpred",
    "self_resistance",
    "curated_match",
)
#: The BGC Mining tools whose output an annotator reads (`Annotator.reads_bgc_mining_tools`, kept equal
#: by a test): antismash_harvest reads results/<sample>/antismash (T267). context_ingest (T269) reads the
#: consolidated report alone, the rule's own input, reference_homology (T270), eggnog_mapper (T271),
#: dbcan (T272), merops (T273) and tcdb (T274) the BGC proteins of that report, and interproscan_ingest, localization,
#: transcription_factors, catalytic_integrity and p450 read the InterProScan run interproscan_ingest makes in
#: the same job (decision 41, T316): none has an entry.
BGC_ANNOTATE_READS_BGC_MINING = {
    "antismash_harvest": ("antismash",),
}
#: The opt-in annotators (`bgc_annotate.opt_in_annotator_names()`, kept equal by a test; decision 38, following
#: decision 15): none runs unless `bgc_annotate.<name>.enabled` is true (or `tools.bgc_annotate` names it), and
#: the onstart gate then verifies its tools. T339: cupp (CUPP 4.0.0 with its 2023.1 library on the BGC proteins). T287 split (b): structure_search (Baktfold: ProstT5 on the CPU and Foldseek against Swiss-Prot, AFDBClusters, PDB and CATH; the gate then verifies Baktfold and its label tables).
BGC_ANNOTATE_OPT_IN_ANNOTATORS = ("cupp", "structure_search")


def _switched_off(value):
    """A default-on switch as setup_tools._setting_is_false reads it (a test keeps the two equal): `false`, or the
    string `"0"`, `"false"`, `"no"` or `"off"` (case and surrounding space ignored), which `snakemake --config` hands
    over for a YAML false; anything else leaves the annotator on."""
    if isinstance(value, str):
        return value.strip().lower() in ("0", "false", "no", "off")
    return value is False


def _hitec_switched_off():
    """Whether `bgc_annotate.hitec.enabled` turns the HIT-EC annotator off (T471; a section that is not a mapping was
    refused by `_check_config_keys`)."""
    section = config.get("bgc_annotate") or {}
    hitec = section.get("hitec") if isinstance(section, dict) else None
    return isinstance(hitec, dict) and _switched_off(hitec.get("enabled"))


def _contp_switched_off():
    """Whether `bgc_annotate.contp.enabled` turns the ConTP annotator off (T540; a section that is not a mapping was
    refused by `_check_config_keys`)."""
    section = config.get("bgc_annotate") or {}
    contp = section.get("contp") if isinstance(section, dict) else None
    return isinstance(contp, dict) and _switched_off(contp.get("enabled"))


def _deeptmhmm2_switched_off():
    """Whether `bgc_annotate.deeptmhmm2.enabled` leaves DeepTMHMM2 out of BGC Annotate's InterProScan run (T655).

    A default-on switch, read as `_hitec_switched_off` reads one; a section that is not a mapping was refused by
    `_check_config_keys`.
    """
    section = config.get("bgc_annotate") or {}
    deeptmhmm2 = section.get("deeptmhmm2") if isinstance(section, dict) else None
    return isinstance(deeptmhmm2, dict) and _switched_off(deeptmhmm2.get("enabled"))


def _host_context():
    """The sample's host context, `bgc_annotate.host_context` (T677 D2, decision 79): `unknown` when the key is absent; a value that is not one of
    `BGC_ANNOTATE_HOST_CONTEXTS` stopped the parse (`_check_bgc_annotate`)."""
    section = config.get("bgc_annotate") or {}
    value = section.get("host_context") if isinstance(section, dict) else None
    return BGC_ANNOTATE_HOST_CONTEXTS[0] if value is None else value


def _holdout():
    """The hold-out mode of the reference databases, `bgc_annotate.holdout` (T441 part (a)): `none` when the key is absent; a value that is not one of
    `BGC_ANNOTATE_HOLDOUT_MODES` stopped the parse (`_check_bgc_annotate`)."""
    section = config.get("bgc_annotate") or {}
    value = section.get("holdout") if isinstance(section, dict) else None
    return BGC_ANNOTATE_HOLDOUT_MODES[0] if value is None else value


def _exclude_reference_taxon():
    """The NCBI taxids of `bgc_annotate.exclude_reference_taxon` (T441 part (a)), a list (empty when the key is absent). A digit string is read as the number
    (`snakemake --config` hands lists of strings over); anything else that is not a list of positive whole numbers stopped the parse (`_check_bgc_annotate`).
    """
    section = config.get("bgc_annotate") or {}
    value = (
        section.get("exclude_reference_taxon") if isinstance(section, dict) else None
    )
    if value is None:
        return []
    if not isinstance(value, list):
        return value
    return [
        (
            int(item.strip())
            if isinstance(item, str)
            and item.strip().isascii()
            and item.strip().isdigit()
            else item
        )
        for item in value
    ]


def _reference_search_depth():
    """The depth of the reference search a hold-out reads, `bgc_annotate.reference_search_depth`: 25 (production's) when the key is absent; `all` is read as 0 (DIAMOND's
    `--max-target-seqs 0`) and a digit string as the number (`snakemake --config` hands strings over). A value that is not a whole number of at least 25 (or `all`), or that
    asks for more than 25 without a hold-out, stopped the parse (`_check_bgc_annotate`).
    """
    section = config.get("bgc_annotate") or {}
    value = section.get("reference_search_depth") if isinstance(section, dict) else None
    if value is None:
        return BGC_ANNOTATE_DEFAULT_SEARCH_DEPTH
    if isinstance(value, str):
        word = value.strip().lower()
        if word == "all":
            return 0
        if word.isascii() and word.isdigit():
            return int(word)
    return value


def _eggnog_sensitive():
    """Whether `bgc_annotate.eggnog_mapper.sensitive` asks for eggNOG-mapper's sensitive search (T594).

    An opt-in switch read as `_opt_in_enabled` reads one; a section that is not a mapping was
    refused by `_check_config_keys`.
    """
    section = config.get("bgc_annotate") or {}
    eggnog = section.get("eggnog_mapper") if isinstance(section, dict) else None
    return isinstance(eggnog, dict) and _opt_in_enabled(eggnog.get("sensitive"))


def _structure_search_scope():
    """The scope of the structure search, `bgc_annotate.structure_search.scope` (T287 split (b)): `all` when the key is absent; a value that is not one of
    `BGC_ANNOTATE_STRUCTURE_SEARCH_SCOPES` stopped the parse (`_check_bgc_annotate`)."""
    section = config.get("bgc_annotate") or {}
    search = section.get("structure_search") if isinstance(section, dict) else None
    value = search.get("scope") if isinstance(search, dict) else None
    return BGC_ANNOTATE_STRUCTURE_SEARCH_SCOPES[0] if value is None else value


def _opt_in_enabled(value):
    """An opt-in switch as setup_tools._setting_is_true reads it (a test keeps the two equal): `true`, or
    the string `"1"`, `"true"`, `"yes"` or `"on"` (case and surrounding space ignored), which
    `snakemake --config` hands over for a YAML true; anything else is off."""
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return value is True


#: The annotator that makes a run other annotators of the same job read (`Annotator.provides_run`), and
#: its readers (`Annotator.reads_runs`), kept equal by a test (T316).
BGC_ANNOTATE_RUN_MAKERS = {"interproscan": "interproscan_ingest"}
BGC_ANNOTATE_READS_RUNS = {
    "localization": ("interproscan",),
    "transcription_factors": ("interproscan",),
    "catalytic_integrity": ("interproscan",),
    "p450": ("interproscan",),
    # T680: its domain rows are made by the same maker; merops and dbcan are optional
    "virulence_families": ("interproscan",),
}


def _bgc_annotate_annotators():
    """The annotators the bgc_annotate rule runs: `tools.bgc_annotate` as written (a listed annotator whose
    BGC Mining tool does not run stops the parse, `_check_bgc_annotate`), or, when the key is absent, the
    default ones whose BGC Mining input tools.bgc_mining makes (`annotators_for_bgc_mining`, T267); then
    each opt-in annotator whose `bgc_annotate.<name>.enabled` is true and that the list does not name
    (T339: `funsuite bgc-annotate --cupp`'s `with_opt_in`).
    """
    tools = config.get("tools") or {}
    if "bgc_annotate" in tools:
        listed = tools["bgc_annotate"]
    else:
        listed = [
            name
            for name in BGC_ANNOTATE_DEFAULT_ANNOTATORS
            if all(
                tool in _active_bgc_mining_tools()
                for tool in BGC_ANNOTATE_READS_BGC_MINING.get(name, ())
            )
            # T471: the default-on HIT-EC annotator leaves the default list when bgc_annotate.hitec.enabled is false
            and not (name == "ec_predictor_hitec" and _hitec_switched_off())
            # T540: the default-on ConTP annotator leaves the default list when bgc_annotate.contp.enabled is false
            and not (name == "contp" and _contp_switched_off())
        ]
    if not isinstance(listed, list):
        return listed  # `_check_bgc_annotate` refuses it
    # An opt-in annotator asked for by `bgc_annotate.<name>.enabled` joins the list (T339); a section that
    # is not a mapping was refused by `_check_config_keys`.
    section = config.get("bgc_annotate") or {}
    asked = [
        name
        for name in BGC_ANNOTATE_OPT_IN_ANNOTATORS
        if isinstance(section, dict)
        and isinstance(section.get(name), dict)
        and _opt_in_enabled(section[name].get("enabled"))
        and name not in listed
    ]
    return listed + asked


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
    return [L(f"results/{wildcards.sample}/{tool}") for tool in tools]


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
        known = ", ".join(BGC_ANNOTATE_ANNOTATORS) or "none is built yet"
        raise WorkflowError(
            f"Unknown BGC Annotate annotator(s) in tools.bgc_annotate: {', '.join(unknown)}. "
            f"Built annotators: {known} (config/README.md)."
        )
    if len(set(annotators)) != len(annotators):
        raise WorkflowError(
            f"'tools.bgc_annotate' names an annotator twice: {', '.join(map(str, annotators))}."
        )
    if "ec_predictor_hitec" in annotators and _hitec_switched_off():
        raise WorkflowError(
            "'tools.bgc_annotate' names ec_predictor_hitec while 'bgc_annotate.hitec.enabled' is false: drop one of "
            "the two (config/README.md)."
        )
    if "contp" in annotators and _contp_switched_off():
        raise WorkflowError(
            "'tools.bgc_annotate' names contp while 'bgc_annotate.contp.enabled' is false: drop one of "
            "the two (config/README.md)."
        )
    if _eggnog_sensitive() and "eggnog_mapper" not in annotators:
        raise WorkflowError(
            "'bgc_annotate.eggnog_mapper.sensitive' is true but 'tools.bgc_annotate' does not list eggnog_mapper: "
            "list it or drop the setting (config/README.md)."
        )
    scope = _structure_search_scope()
    if not isinstance(scope, str) or scope not in BGC_ANNOTATE_STRUCTURE_SEARCH_SCOPES:
        raise WorkflowError(
            f"Unknown structure search scope {scope!r} (config key 'bgc_annotate.structure_search.scope'). "
            f"Valid choices: [{', '.join(BGC_ANNOTATE_STRUCTURE_SEARCH_SCOPES)}] (config/README.md)."
        )
    if (
        scope != BGC_ANNOTATE_STRUCTURE_SEARCH_SCOPES[0]
        and "structure_search" not in annotators
    ):
        raise WorkflowError(
            "'bgc_annotate.structure_search.scope' is set but the structure_search annotator is not in this run: set 'bgc_annotate.structure_search.enabled' "
            "to true (or list structure_search in 'tools.bgc_annotate') or drop the setting (config/README.md)."
        )
    if scope == "dark" and "interproscan_ingest" not in annotators:
        raise WorkflowError(
            "'bgc_annotate.structure_search.scope' is 'dark', which reads the InterProScan rows of the same job to know which proteins are dark, but "
            "'tools.bgc_annotate' does not list interproscan_ingest: list it or use the scope 'all' (config/README.md)."
        )
    if _deeptmhmm2_switched_off() and "interproscan_ingest" not in annotators:
        raise WorkflowError(
            "'bgc_annotate.deeptmhmm2.enabled' is false but 'tools.bgc_annotate' does not list interproscan_ingest, whose "
            "InterProScan run it leaves DeepTMHMM2 out of: list it or drop the setting (config/README.md)."
        )
    for name in annotators:
        for run in BGC_ANNOTATE_READS_RUNS.get(name, ()):
            maker = BGC_ANNOTATE_RUN_MAKERS[run]
            if maker not in annotators:
                raise WorkflowError(
                    f"The BGC Annotate annotator {name} reads the {run} run that {maker} makes in the same "
                    f"job: add {maker} to tools.bgc_annotate or drop {name} (config/README.md)."
                )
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
    # The section is a mapping of BGC_ANNOTATE_CONFIG_KEYS only: `_check_config_keys` refused anything else (T367).
    section = config.get("bgc_annotate") or {}
    host_context = _host_context()
    if (
        not isinstance(host_context, str)
        or host_context not in BGC_ANNOTATE_HOST_CONTEXTS
    ):
        raise WorkflowError(
            f"Unknown host context {host_context!r} (config key 'bgc_annotate.host_context'). "
            f"Valid choices: [{', '.join(BGC_ANNOTATE_HOST_CONTEXTS)}] (config/README.md)."
        )
    holdout = _holdout()
    if not isinstance(holdout, str) or holdout not in BGC_ANNOTATE_HOLDOUT_MODES:
        raise WorkflowError(
            f"Unknown hold-out mode {holdout!r} (config key 'bgc_annotate.holdout'). "
            f"Valid choices: [{', '.join(BGC_ANNOTATE_HOLDOUT_MODES)}] (config/README.md)."
        )
    excluded = _exclude_reference_taxon()
    if not isinstance(excluded, list) or not all(
        isinstance(taxid, int) and not isinstance(taxid, bool) and taxid > 0
        for taxid in excluded
    ):
        raise WorkflowError(
            f"'bgc_annotate.exclude_reference_taxon' must be a list of NCBI taxids (positive whole numbers); got {excluded!r} (config/README.md)."
        )
    if (
        holdout != BGC_ANNOTATE_HOLDOUT_MODES[0] or excluded
    ) and "reference_homology" not in annotators:
        raise WorkflowError(
            "'bgc_annotate.holdout' / 'bgc_annotate.exclude_reference_taxon' hold references out of the reference_homology annotator, which 'tools.bgc_annotate' does not list: "
            "list it or drop the setting (config/README.md)."
        )
    depth = _reference_search_depth()
    if (
        not isinstance(depth, int)
        or isinstance(depth, bool)
        or (depth != 0 and depth < BGC_ANNOTATE_DEFAULT_SEARCH_DEPTH)
    ):
        raise WorkflowError(
            f"'bgc_annotate.reference_search_depth' must be a whole number of at least {BGC_ANNOTATE_DEFAULT_SEARCH_DEPTH} or 'all'; got {depth!r} (config/README.md)."
        )
    if depth != BGC_ANNOTATE_DEFAULT_SEARCH_DEPTH and (
        holdout == BGC_ANNOTATE_HOLDOUT_MODES[0] and not excluded
    ):
        raise WorkflowError(
            f"'bgc_annotate.reference_search_depth' {'all' if depth == 0 else depth} belongs to a hold-out: the rows of a search are its {BGC_ANNOTATE_DEFAULT_SEARCH_DEPTH} best hits, "
            "so a deeper search changes nothing unless references are left out of them ('bgc_annotate.holdout' or 'bgc_annotate.exclude_reference_taxon', config/README.md)."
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


# ------------------------------------------------------------------------------
# Gene Prediction (T552, board decision 65): opt-in, before BGC Mining
# ------------------------------------------------------------------------------
# `gene_prediction.enabled: true` runs the rule `gene_prediction` (gene_prediction.smk) on every sample and gives BGC Mining its
# annotated GenBank, `results/<sample>/gene_prediction/<sample>.gbk` (the directory is the mining tools' input, the file the consolidation's), as the input of every mining tool and as the assembly of the
# consolidation (`get_mining_input`, `get_gene_prediction_dir`, `get_gene_prediction_sample_input`). The file is named, never found. With the key absent or false nothing
# below changes a job, an input or a target: the default run plans exactly what it planned before Gene Prediction existed.
#: The Gene Prediction strategies that can run: `StrategyFactory.list_gene_prediction_strategies()` (workflow/scripts/factory.py, sorted), which
#: tests/test_workflow_config.py keeps equal to this tuple and to `funsuite_bgc_np.gene_prediction.STRATEGY_TOOLS`. `combined` is the decided default of Gene Prediction
#: (the user's answer U9 of 2026-10-29: the five predictors, the protein evidence, TSEBRA and the rescue; built by T559) and `combined_evm` its twin with
#: EVidenceModeler as the consensus; the single-predictor strategies exist for tests and comparison.
GENE_PREDICTION_STRATEGIES = (
    "annevo",
    "combined",
    "combined_evm",
    "geneml",
    "helixer",
    "tiberius",
    "vipsania",
)
#: The least memory (MB) Gene Prediction is given (T543): its predictors run one after the other, and Vipsania peaked at 13.9 GB in benchmark v1.
GENE_PREDICTION_MIN_MEM_MB = 16000
#: The value of `sample sheet` `format` that only Gene Prediction takes (T542 D5): a sequence with no gene models. BGC Mining without Gene Prediction keeps
#: refusing a FASTA without its GFF3 (`fasta_gff`).
GENE_PREDICTION_SEQUENCE_FORMAT = "fasta"


def _gene_prediction_enabled():
    """Whether `gene_prediction.enabled` asks for Gene Prediction, as an opt-in switch is read everywhere (`_opt_in_enabled`: `true`, or the string
    `"1"`, `"true"`, `"yes"` or `"on"`, which `snakemake --config` hands over for a YAML true). A section that is not a mapping was
    refused by `_check_config_keys`."""
    section = config.get("gene_prediction") or {}
    return isinstance(section, dict) and _opt_in_enabled(section.get("enabled"))


GENE_PREDICTION_ENABLED = _gene_prediction_enabled()


def _gene_prediction_starfish():
    """Whether Gene Prediction runs starfish: always, with Gene Prediction enabled (T628, board decision 72, D1: `gene_prediction.starfish` is implied by `gene_prediction.enabled`).
    Starfish's six gene families and the captain calls run there, and BGC Mining's `starfish_mining` is not planned for any sample
    (`get_primary_mining_dirs`, the targets and the gate of the Snakefile): the consolidation reads Gene Prediction's run instead (`--from-gene-prediction`). `gene_prediction.starfish: false`
    beside `enabled: true` is refused when the workflow is parsed (`_check_gene_prediction`).
    """
    return GENE_PREDICTION_ENABLED


GENE_PREDICTION_STARFISH = _gene_prediction_starfish()

#: The BGC Mining tools the config asks for, as the tokens `funsuite bgc-mining --tools` takes (T627): `tools.bgc_mining` without the
#: consolidation's own entries (`consolidate`, `corefinder`, `mibig_blast`, `bigscape`) and, with `gene_prediction.enabled`, without starfish (Gene Prediction
#: ran it, T569). `funsuite consolidate --asked-tools` records them, so the three entry points write the same `detectors_asked`.
ASKED_MINING_TOOLS = [
    tool
    for tool in BGC_MINING_MINING_TOOLS
    if tool in _active_bgc_mining_tools()
    and not (tool == "starfish" and GENE_PREDICTION_STARFISH)
]


def _check_gene_prediction():
    """Gene Prediction (T552): `gene_prediction.strategy` is a known strategy; `max_sequence_bp` a positive whole number of bp; `mem_mb` at least
    GENE_PREDICTION_MIN_MEM_MB. Anything else stops the workflow when it is parsed, naming the key, instead of a job that fails after BGC
    Mining's inputs were made. The section holds only GENE_PREDICTION_CONFIG_KEYS (`_check_config_keys`).
    """
    section = config.get("gene_prediction") or {}
    if not isinstance(section, dict):
        return  # refused by `_check_config_keys`
    strategy = section.get("strategy", "combined")
    name = strategy.lower().strip() if isinstance(strategy, str) else None
    if name not in GENE_PREDICTION_STRATEGIES:
        raise WorkflowError(
            f"Unknown Gene Prediction strategy {strategy!r} (config key 'gene_prediction.strategy'). Valid choices: "
            f"[{', '.join(GENE_PREDICTION_STRATEGIES)}] (config/README.md)."
        )
    if _opt_in_enabled(section.get("starfish")) and not GENE_PREDICTION_ENABLED:
        raise WorkflowError(
            "'gene_prediction.starfish' is true but Gene Prediction is not enabled: starfish's gene families run inside Gene Prediction. Set gene_prediction.enabled: true, or "
            "leave starfish to BGC Mining (tools.bgc_mining: [starfish]) by dropping gene_prediction.starfish (config/README.md)."
        )
    # starfish always runs with Gene Prediction (T628, board decision 72, D1): the Starship components of every Gene Prediction sequence come from it, and BGC Mining then skips starfish
    if (
        GENE_PREDICTION_ENABLED
        and section.get("starfish") is not None
        and not _opt_in_enabled(section.get("starfish"))
    ):
        raise WorkflowError(
            "'gene_prediction.starfish' is false but Gene Prediction is enabled: starfish's six gene families always run with Gene Prediction (they give the Starship components of the sequence, and "
            "BGC Mining then skips starfish and reads that run). Drop gene_prediction.starfish (it is implied by gene_prediction.enabled), or disable gene_prediction (config/README.md)."
        )
    size = section.get("max_sequence_bp")
    if size is not None and (
        isinstance(size, bool) or not isinstance(size, int) or size < 1
    ):
        raise WorkflowError(
            f"'gene_prediction.max_sequence_bp' must be a whole number of bp, 1 or more; got {size!r} (config/README.md)."
        )
    memory = section.get("mem_mb")
    if memory is not None and (
        isinstance(memory, bool)
        or not isinstance(memory, (int, float))
        or memory < GENE_PREDICTION_MIN_MEM_MB
    ):
        raise WorkflowError(
            f"'gene_prediction.mem_mb' must be a number of MB, {GENE_PREDICTION_MIN_MEM_MB} or more: Gene Prediction runs its predictors one after "
            f"the other and needs 16 GB or more (Vipsania peaked at 13.9 GB in benchmark v1); got {memory!r} (config/README.md)."
        )


_check_gene_prediction()


def _check_gene_prediction_sample_formats():
    """A sample-sheet row with `format: fasta` (a sequence with no gene models) is refused unless `gene_prediction.enabled` is true (T542 D5):
    only Gene Prediction takes it, and BGC Mining without Gene Prediction keeps refusing a FASTA without its GFF3 (`format: fasta_gff`). The sheet is read at the top
    of this file (`SAMPLES_DF`; None without a sheet); the harnesses that execute only the part below it have none, and this check has nothing to
    read there."""
    samples = globals().get("SAMPLES_DF")
    if samples is None or "format" not in samples.columns or GENE_PREDICTION_ENABLED:
        return
    rows = [
        str(sample)
        for sample, value in samples["format"].items()
        if not _blank(value)
        and str(value).strip().lower() == GENE_PREDICTION_SEQUENCE_FORMAT
    ]
    if rows:
        raise WorkflowError(
            f"Sample sheet {globals().get('samples_file')}: sample(s) {', '.join(rows)} have format {GENE_PREDICTION_SEQUENCE_FORMAT!r}, a "
            "sequence with no gene models, which only Gene Prediction takes. Set gene_prediction.enabled: true in the config, or "
            "give BGC Mining a GenBank file or a FASTA with its GFF3 (format genbank or fasta_gff) (config/README.md)."
        )


_check_gene_prediction_sample_formats()


def get_mining_input(wildcards):
    """What every BGC Mining tool reads for a sample: Gene Prediction's directory, `results/<sample>/gene_prediction`, when `gene_prediction.enabled` is
    true (the rule `gene_prediction` makes it, so the mining jobs wait for it), else the sample's own input (`get_genome_input`). The mining
    tools take a genome folder: this one holds Gene Prediction's annotated GenBank `<sample>.gbk` and no other sequence file, and the consolidation
    is given the GenBank itself by name (`--from-gene-prediction`), never found (T552).
    """
    if GENE_PREDICTION_ENABLED:
        return L(f"results/{wildcards.sample}/gene_prediction")
    return get_genome_input(wildcards)


def get_gene_prediction_dir(wildcards):
    """Gene Prediction's directory of a sample when Gene Prediction is enabled, else nothing: the `gene_prediction` input of the `bgc_consolidation` rule, whose
    script then passes `--from-gene-prediction`. An empty list adds no input, so a job of a run without Gene Prediction is what it was.
    """
    if GENE_PREDICTION_ENABLED:
        return [L(f"results/{wildcards.sample}/gene_prediction")]
    return []


def get_gene_prediction_sample_input(wildcards):
    """The sample's own input (what Gene Prediction read) when Gene Prediction is enabled, else nothing: the `sample_input` input of the `bgc_consolidation`
    rule, whose script passes it as `--sample-input` so that the consolidation compares it with the input Gene Prediction's report recorded.
    """
    if GENE_PREDICTION_ENABLED:
        return [get_genome_input(wildcards)]
    return []


def _check_timeouts():
    """A limit that is not a positive number of minutes cannot be applied: it stops the workflow when
    it is parsed. A misspelt `timeouts:` key, which would leave its job without a limit, was refused
    before (TIMEOUT_CONFIG_KEYS, `_check_config_keys`).
    """
    timeouts = config.get("timeouts") or {}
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

#: `TOOL_TIMEOUTS_MIN["bgc_annotate"]`: the limit of BGC Annotate's whole step when the config sets none, which a run over every gene of a genome (10,000 to 14,000
#: genes) cannot keep (tests/test_workflow_patterns.py keeps it equal to the table).
BGC_ANNOTATE_DEFAULT_TIMEOUT_MIN = 1440


def _every_gene_enabled():
    """Whether `consolidation.every_gene` asks BGC Mining to record every gene of a genome (`funsuite consolidate --every-gene`), read as an opt-in switch is
    everywhere (`_opt_in_enabled`). Off when unset."""
    section = config.get("consolidation") or {}
    return isinstance(section, dict) and _opt_in_enabled(section.get("every_gene"))


EVERY_GENE = _every_gene_enabled()


def _check_every_gene():
    """`consolidation.every_gene` (opt-in, off by default): BGC Annotate then annotates every gene of the genome. Two requests that cannot be kept stop the workflow
    when it is parsed, instead of a job that fails after hours: Gene Prediction, whose report already records every gene it kept (the switch is for a genome input), and a
    `timeouts.bgc_annotate` that is unset or not above the production limit (a whole genome is hours to days of InterProScan, DeepTMHMM2 and the other annotators).
    """
    value = (config.get("consolidation") or {}).get("every_gene")
    if value is not None and not (
        isinstance(value, bool)
        or (
            isinstance(value, str)
            and value.strip().lower()
            in ("0", "1", "true", "false", "yes", "no", "on", "off")
        )
    ):
        raise WorkflowError(
            f"'consolidation.every_gene' must be true or false; got {value!r} (config/README.md)."
        )
    if not EVERY_GENE:
        return
    if GENE_PREDICTION_ENABLED:
        raise WorkflowError(
            "'consolidation.every_gene' is true and 'gene_prediction.enabled' is true: an input that came from Gene Prediction already records every gene it kept; "
            "the switch is for a genome input (config/README.md)."
        )
    limit = (config.get("timeouts") or {}).get("bgc_annotate")
    if limit is None or limit <= BGC_ANNOTATE_DEFAULT_TIMEOUT_MIN:
        named = (
            f"'timeouts.bgc_annotate' is {limit} minutes"
            if limit is not None
            else f"'timeouts.bgc_annotate' is not set, so the command's own limit of {BGC_ANNOTATE_DEFAULT_TIMEOUT_MIN} minutes applies"
        )
        raise WorkflowError(
            f"'consolidation.every_gene' is true, which makes BGC Annotate annotate every gene of the genome, and {named}, the limit of a run "
            "over the genes of the BGCs: raise it (a whole-genome InterProScan run took 53 to 80 hours on a laptop; the standalone 'timeouts.interproscan' is 10080) "
            "or the step is stopped hours into the run (config/README.md)."
        )


_check_every_gene()


def get_antismash_cassis_input(wildcards):
    """The sample's antiSMASH output when antiSMASH is in tools.bgc_mining (T260, decision 35): icsbgc_mining and
    cassis_mining read its JSON report (the adapter passes `--antismash-dir`) so that cassis.pl skips the anchors
    antiSMASH's own CASSIS already delimited, its core genes. CASSIS then runs once per anchor gene, and the two rules
    wait for antismash_mining.
    """
    if "antismash" in _active_bgc_mining_tools():
        return [L(f"results/{wildcards.sample}/antismash")]
    return []


def get_standalone_cassis_input(wildcards):
    """The sample's standalone CASSIS output when cassis is in tools.bgc_mining and icsbgc runs cassis.pl (T321,
    decision 42): icsbgc_mining reads it (the adapter passes `--standalone-cassis-dir`) so that an anchor standalone
    CASSIS already gave to cassis.pl with the same cut-offs is not run a second time; icsbgc_mining then waits for
    cassis_mining. With `icsbgc.skip_cassis` icsbgc runs no cassis.pl and does not wait.
    """
    if "cassis" in _active_bgc_mining_tools() and not config.get("icsbgc", {}).get(
        "skip_cassis"
    ):
        return [L(f"results/{wildcards.sample}/cassis")]
    return []


def get_primary_mining_dirs(wildcards):
    """Active mining-tool output directories for a sample.

    Inputs of corefinder_annotation, mibig_blast and bigscape_clustering.
    """
    tools = _active_bgc_mining_tools()
    deps = [
        L(f"results/{wildcards.sample}/{t}")
        for t in BGC_MINING_MINING_TOOLS
        # starfish ran in Gene Prediction (always with gene_prediction.enabled since T628, T569): BGC Mining skips it and the consolidation reads Gene Prediction's run
        if t in tools and not (t == "starfish" and GENE_PREDICTION_STARFISH)
    ]
    if not deps:
        deps.append(L(f"results/{wildcards.sample}/antismash"))
    return deps


def get_sample_mining_dirs(wildcards):
    """Every active BGC Mining producer for a sample: mining plus corefinder/mibig_blast/bigscape.

    Input of bgc_consolidation, so annotation and GCF clustering run before consolidation.
    """
    tools = _active_bgc_mining_tools()
    deps = get_primary_mining_dirs(wildcards)
    deps.extend(
        L(f"results/{wildcards.sample}/{t}")
        for t in BGC_MINING_ANNOTATION_TOOLS
        # With Gene Prediction (gene_prediction.enabled) BiG-SCAPE is never run (T616, decided 2026-10-31): the consolidation records it as skipped
        # (`--from-gene-prediction`), so no `bigscape_clustering` job is planned, whatever tools.bgc_mining lists (as for starfish, T569)
        if t in tools and not (t == "bigscape" and GENE_PREDICTION_ENABLED)
    )
    return deps
