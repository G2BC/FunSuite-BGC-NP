"""Genome mining utilities and antiSMASH orchestration."""

from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .base import BaseTool, extract_sample_name, registry, resolve_tool_output_dir
from .reporting import PipelineReporter

# Ordered from the preferred format to the fallback format when several files exist.
GENBANK_EXTENSIONS = (".gbff", ".gbk", ".genbank")
FASTA_EXTENSIONS = (".fna", ".fasta", ".fa")
GFF_EXTENSIONS = (".gff3", ".gff")


def resolve_binary(binary_name: str) -> str | None:
    """Resolve executable in PATH or sys.prefix/bin."""
    found = shutil.which(binary_name)
    if found:
        return found
    bin_dir = Path(sys.prefix) / "bin"
    candidate = bin_dir / binary_name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return None


def check_nrpys_import() -> str | None:
    """Return an actionable error when ``nrpys`` (antiSMASH's NRPS/PKS predictor) is unusable.

    Verification only, nothing is installed (AGENTS.md Mandatory Rule). Two known
    installation problems are reported: bioconda's noarch ``nrpys`` build ships a Linux
    x86_64 binary, so on macOS arm64 the import fails with a dlopen error; and an empty
    ``nrpys/`` directory on ``sys.path`` shadows the package with an empty namespace
    module. Both are fixed while creating the environment (a native ``nrpys`` build for
    the platform, or removing the stray directory), never at run time.
    """
    try:
        import nrpys
    except (ImportError, OSError) as exc:
        return (
            f"nrpys (antiSMASH NRPS/PKS predictor) cannot be imported: {exc}. Reinstall a "
            "native nrpys build for this platform while creating the environment "
            "(environment.yml or workflow/envs/antismash.yaml); nothing is installed at run time."
        )
    if getattr(nrpys, "__file__", None) is None or not hasattr(nrpys, "run"):
        return (
            "nrpys resolved to an empty namespace package: an empty 'nrpys/' directory on "
            "sys.path shadows the real module. Remove that directory or reinstall nrpys in "
            "the environment; nothing is installed at run time."
        )
    return None


def check_antismash_databases(required_dbs: tuple[str, ...] | None = None) -> bool:
    """Check if antiSMASH databases are configured and present on disk."""
    try:
        import antismash

        db_dir = Path(antismash.__file__).parent / "databases"
        if not db_dir.is_dir():
            return False
        # antiSMASH 7/8 requires pfam, resfams, tigrfam, etc.
        targets = required_dbs or (
            "pfam",
            "knownclusterblast",
            "clusterblast",
            "tigrfam",
            "nrps_pks",
        )
        for db in targets:
            sub = db_dir / db
            if not sub.is_dir():
                return False
        return any(db_dir.iterdir())
    except (ImportError, OSError, AttributeError):
        return False
    return False


def setup_antismash(reporter: PipelineReporter | None = None) -> None:
    """Download and configure antiSMASH databases during the installation phase."""
    antismash_path = resolve_binary("antismash")
    downloader_path = resolve_binary("download-antismash-databases")
    if not antismash_path or not downloader_path:
        raise RuntimeError(
            "antiSMASH is not fully installed. Create the environment from environment.yml "
            "or workflow/envs/antismash.yaml."
        )
    command = [downloader_path]
    env = os.environ.copy()
    bin_dir = str(Path(downloader_path).parent)
    if bin_dir not in env.get("PATH", "").split(os.pathsep):
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    if reporter:
        reporter.initialization(f"antiSMASH database setup: {antismash_path}")
        reporter.run_command(command, log_file=reporter.initialization_log, env=env)
    else:
        subprocess.run(command, env=env, check=True)


def prepare_antismash(
    reporter: PipelineReporter | None = None,
    download_databases: bool = False,
) -> None:
    """Verify antiSMASH and its databases before analysis.

    All downloads and configurations must occur during installation and not during initialization.
    During initialization, this function only verifies that antiSMASH and its databases exist.
    """
    antismash_path = resolve_binary("antismash")
    downloader_path = resolve_binary("download-antismash-databases")
    if not antismash_path or not downloader_path:
        raise RuntimeError(
            "antiSMASH is not fully installed. Create the environment from environment.yml "
            "or workflow/envs/antismash.yaml."
        )

    if download_databases:
        setup_antismash(reporter=reporter)
        return

    if not check_antismash_databases():
        raise RuntimeError(
            "antiSMASH databases are not configured.\n"
            "All downloads and configurations must occur during installation and not during initialization.\n"
            "Please run 'funsuite setup' during installation to download and configure antiSMASH databases."
        )

    if reporter:
        reporter.initialization(f"antiSMASH: {antismash_path}")
        reporter.version("antiSMASH", [antismash_path, "--version"])


@dataclass(frozen=True)
class GenomeInputs:
    """Files selected from one genome folder for antiSMASH."""

    genome: Path
    annotation: Path | None = None


def _choose_best_file(paths: list[Path], preferred: tuple[str, ...]) -> Path:
    if not paths:
        raise FileNotFoundError("No matching input files were found.")

    for ext in preferred:
        matches = [path for path in paths if path.suffix.lower() == ext]
        if matches:
            return min(matches, key=lambda path: path.name.lower())

    return min(paths, key=lambda path: path.name.lower())


def resolve_genome_inputs(input_path: str | Path) -> GenomeInputs:
    """Resolve one genome folder into an antiSMASH-compatible input pair.

    A GenBank-family file is authoritative because it contains both sequence and
    annotations. FASTA and GFF files are selected only when no GenBank file exists.
    """
    path = Path(input_path).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(f"Input genome folder does not exist: {path}")
    if not path.is_dir():
        raise ValueError(f"The antiSMASH input must be a folder: {path}")

    files = [item for item in path.iterdir() if item.is_file()]
    genbank_files = [
        item for item in files if item.suffix.lower() in GENBANK_EXTENSIONS
    ]
    if genbank_files:
        # Never mix a lower-priority FASTA/GFF pair with an annotated GenBank input.
        return GenomeInputs(genome=_choose_best_file(genbank_files, GENBANK_EXTENSIONS))

    fasta_files = [item for item in files if item.suffix.lower() in FASTA_EXTENSIONS]
    gff_files = [item for item in files if item.suffix.lower() in GFF_EXTENSIONS]
    if not fasta_files or not gff_files:
        raise FileNotFoundError(
            f"{path} must contain either a GenBank/GBFF/GBK file or one FASTA/FNA file and one GFF/GFF3 file."
        )
    return GenomeInputs(
        genome=_choose_best_file(fasta_files, FASTA_EXTENSIONS),
        annotation=_choose_best_file(gff_files, GFF_EXTENSIONS),
    )


def is_antismash_complete(output_dir: str | Path) -> bool:
    """Check whether antiSMASH output directory contains complete results."""
    out = Path(output_dir)
    return out.is_dir() and (out / "index.html").is_file() and any(out.glob("*.region*.gbk"))


def run_antismash(
    input_path: str | Path,
    output_dir: str | Path = "results",
    cpus: int = 8,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    annotation_profile: str = "comprehensive",
    fullhmmer: bool = False,
    clusterblast: bool = True,
    subclusters: bool = True,
    knownclusters: bool = True,
    smcog_trees: bool = True,
    asf: bool = True,
    tigrfam: bool = True,
    pfam2go: bool = True,
    cc_mibig: bool = True,
    extra_args: list[str] | None = None,
    **kwargs: Any,
) -> Path:
    """Run antiSMASH from the active Bioconda environment with automated annotation.

    The input folder contains either a GenBank-family file or a FASTA/FNA plus GFF/GFF3 pair.

    Annotation profiles:
    - comprehensive (default): activates --clusterhmmer, --asf, --cb-knownclusters,
      --cb-subclusters, --cb-general, --pfam2go, --smcog-trees, --tigrfam, --cc-mibig.
    - standard: same as comprehensive but omits --cb-general (skips 4.7 GB clusterblast
      search while retaining all gene-level, domain-level, and MIBiG annotations).
    - minimal: basic cluster detection only without automated annotation flags.
    """
    resolved_input = Path(input_path).expanduser().resolve()
    genome_info = resolve_genome_inputs(resolved_input)
    genome_file = genome_info.genome
    annotation_file = genome_info.annotation

    sample_name = kwargs.get("sample_name") or extract_sample_name(resolved_input)
    sample_output = resolve_tool_output_dir(resolved_input, output_dir, "antismash", sample_name=sample_name)
    display_name = f"antiSMASH ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    # antiSMASH refuses to overwrite non-empty result directories, so completed
    # results are reused to make repeated pipeline commands idempotent.
    if is_antismash_complete(sample_output):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed antiSMASH output: {sample_output}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    1,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_output),
                )
        return sample_output
    if sample_output.exists() and any(sample_output.iterdir()):
        raise RuntimeError(
            f"antiSMASH output directory is not empty but does not contain a complete result: {sample_output}. "
            "Remove the incomplete directory before retrying."
        )

    antismash_path = shutil.which("antismash")
    if not antismash_path:
        raise RuntimeError(
            "antiSMASH is required. Install it with Bioconda and activate the environment before running FunSuite."
        )

    sample_output.mkdir(parents=True, exist_ok=True)
    command = [
        antismash_path,
        str(genome_file),
        "--taxon",
        "fungi",
        "--output-dir",
        str(sample_output),
        "--cpus",
        str(cpus),
    ]

    # Automated annotation flags based on profile
    profile = (annotation_profile or "comprehensive").lower().strip()
    if profile in ("comprehensive", "standard"):
        if fullhmmer:
            command.append("--fullhmmer")
        else:
            command.append("--clusterhmmer")

        if asf:
            command.append("--asf")
        if knownclusters:
            command.append("--cb-knownclusters")
        if subclusters:
            command.append("--cb-subclusters")
        if profile == "comprehensive" and clusterblast:
            command.append("--cb-general")
        if pfam2go:
            command.append("--pfam2go")
        if smcog_trees:
            command.append("--smcog-trees")
        if tigrfam:
            command.append("--tigrfam")
        if cc_mibig:
            command.append("--cc-mibig")
    elif profile == "minimal":
        if fullhmmer:
            command.append("--fullhmmer")
    else:
        raise ValueError(
            f"Unknown antiSMASH annotation profile: {annotation_profile}. "
            "Choose from: 'comprehensive', 'standard', 'minimal'."
        )

    if extra_args:
        command.extend(extra_args)

    if annotation_file is None:
        # GenBank already contains the annotations, so antiSMASH must not rerun gene finding.
        command.extend(["--genefinding-tool", "none"])
    else:
        # Keep FASTA and GFF3 separate; antiSMASH reads the native GFF3 annotations directly.
        command.extend(["--genefinding-gff3", str(annotation_file)])

    env = os.environ.copy()
    bin_dir = str(Path(antismash_path).parent)
    if bin_dir not in env.get("PATH", "").split(os.pathsep):
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"

    if reporter and log_file:
        reporter.progress(
            f"Profile: {profile} | Input: {genome_file.name}",
            log_file=log_file,
        )
        reporter.run_command(command, log_file=log_file, env=env)

        region_files = sorted(sample_output.glob("*.region*.gbk"))
        reporter.progress(
            f"Identified {len(region_files)} BGC region(s) with automated annotations",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                1,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_output),
            )
    else:
        subprocess.run(command, env=env, check=True)
    return sample_output


class AntiSMASHTool(BaseTool):
    """antiSMASH BGC identification tool."""

    name = "antismash"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Fungal BGC identification using rule-based profile HMMs and ClusterBlast"
    )

    def check_dependencies(self) -> bool:
        antismash_path = shutil.which("antismash")
        downloader_path = shutil.which("download-antismash-databases")
        if not antismash_path or not downloader_path:
            raise RuntimeError(
                "antiSMASH is not fully installed. Create the environment from "
                "environment.yml or workflow/envs/antismash.yaml."
            )
        if not check_antismash_databases():
            raise RuntimeError(
                "antiSMASH databases are not configured.\n"
                "All downloads and configurations must occur during installation and not during initialization.\n"
                "Please run 'funsuite setup' during installation to download and configure antiSMASH databases."
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> None:
        setup_antismash(reporter=reporter)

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
        cpus = kwargs.pop("cpus", 8)
        return run_antismash(
            input_path,
            output_dir=output_dir,
            cpus=cpus,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_antismash_complete(result_dir)


registry.register(AntiSMASHTool())

#: Step 1 tool modules that register themselves with ``registry`` when imported.
STEP1_TOOL_MODULES: tuple[str, ...] = (
    "corefinder",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "toucan",
    "cassis",
    "starfish",
)

#: ``tool_unavailable`` status: tool name -> why its module could not be imported.
#: A tool listed here is never run; ``discover_bgcs`` refuses ``tools="all"`` and any
#: explicit request for it instead of silently dropping it.
TOOL_UNAVAILABLE: dict[str, str] = {}


def register_step1_tools() -> dict[str, str]:
    """Import every Step 1 tool module so it registers itself; record import failures.

    Returns a copy of ``TOOL_UNAVAILABLE``. Import errors are recorded, never swallowed:
    a missing dependency is a pre-flight failure, not a silently shorter tool list.
    """
    for mod_name in STEP1_TOOL_MODULES:
        try:
            importlib.import_module(f".{mod_name}", package=__package__)
        except ImportError as exc:
            TOOL_UNAVAILABLE[mod_name] = f"{type(exc).__name__}: {exc}"
        else:
            TOOL_UNAVAILABLE.pop(mod_name, None)
    return dict(TOOL_UNAVAILABLE)


def _tool_unavailable_error(unavailable: dict[str, str]) -> RuntimeError:
    lines = "\n  - ".join(f"{name}: {reason}" for name, reason in sorted(unavailable.items()))
    return RuntimeError(
        f"Step 1 tool(s) unavailable in this environment (tool_unavailable):\n  - {lines}\n\n"
        "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
        "Run 'funsuite setup' or install the missing dependencies, or request only available tools."
    )


def discover_bgcs(
    genomes: list[str] | list[Path],
    output_dir: str | Path = "results",
    cpus: int = 8,
    tools: list[str] | str | None = None,
    reporter: PipelineReporter | None = None,
    consolidate: bool = True,
    sample_name: str | None = None,
    **kwargs: Any,
) -> list[Path] | dict[str, list[Path]]:
    """Run Step 1 BGC mining tools for a collection of genome folders.

    Outputs are organized in a sample-centric hierarchy:
    <output_dir>/<sample>/<tool>/

    With ``consolidate=True`` a consolidation error (BiG-SCAPE, MIBiG BLAST, a parser)
    for any genome raises ``RuntimeError`` naming every failed sample.
    """
    output_path = Path(output_dir).expanduser().resolve()
    output_path.mkdir(parents=True, exist_ok=True)

    # Register Step 1 tools; an import failure is recorded, not hidden.
    unavailable = register_step1_tools()

    corefinder_requested = False
    if tools == "all" or (isinstance(tools, list) and "all" in tools):
        # "all" means every Step 1 tool: refuse to run a silently shorter list.
        if unavailable:
            raise _tool_unavailable_error(unavailable)
        # Initial pre-consolidation mining runs cluster detection tools;
        # CoreFinder is an optional post-consolidation token classifier (not run by default).
        requested_tools = [
            t.name for t in registry.list_tools(step=1) if t.name != "corefinder"
        ]
    elif tools is not None:
        raw_requested = [t.strip() for t in tools.split(",")] if isinstance(tools, str) else list(tools)
        # Normalize iscbgc alias to icsbgc
        raw_requested = ["icsbgc" if t.lower() == "iscbgc" else t for t in raw_requested]
        blocked = {t: unavailable[t.lower()] for t in raw_requested if t.lower() in unavailable}
        if blocked:
            raise _tool_unavailable_error(blocked)
        if "corefinder" in raw_requested:
            corefinder_requested = True
            if reporter:
                reporter.initialization(
                    "Notice: CoreFinder is an optional post-consolidation token classifier. "
                    "It will execute post-consolidation across all consolidated BGCs."
                )
            raw_requested = [t for t in raw_requested if t != "corefinder"]

        # Filter out post-consensus and consolidation tools that are not candidate mining tools
        non_mining_tools = {"bigscape", "consensus", "consolidate", "consolidation", "mibig_blast"}
        raw_requested = [t for t in raw_requested if t.lower() not in non_mining_tools]

        requested_tools = raw_requested or ["antismash"]
    else:
        requested_tools = ["antismash"]

    tool_objects = registry.resolve_tools_for_step(
        step=1, requested=requested_tools, default=["antismash"]
    )
    total_tools = len(tool_objects) * len(genomes)
    tool_counter = 0
    results: dict[str, list[Path]] = {tool.name: [] for tool in tool_objects}

    for tool in tool_objects:
        for genome in genomes:
            tool_counter += 1
            s_name = (
                sample_name
                if (sample_name and len(genomes) == 1)
                else extract_sample_name(genome)
            )
            display_name = (
                f"{tool.name.upper()} ({s_name})"
                if len(genomes) > 1 or len(tool_objects) > 1
                else tool.name.upper()
            )

            # Sample-centric output directory: <output_root>/<sample>/<tool>
            sample_root = (
                output_path if output_path.name == s_name else output_path / s_name
            )
            tool_out = sample_root / tool.name
            tool_out.mkdir(parents=True, exist_ok=True)

            log_file = None
            if reporter:
                log_file = reporter.start_tool(
                    step=1,
                    tool=tool_counter,
                    tool_count=total_tools,
                    name=display_name,
                )

            result_dir = tool.run(
                Path(genome).expanduser(),
                output_dir=tool_out,
                reporter=reporter,
                log_file=log_file,
                tool_idx=tool_counter,
                total_tools=total_tools,
                cpus=cpus,
                **kwargs,
            )
            results[tool.name].append(result_dir)

            if reporter and log_file:
                reporter.complete_tool(
                    step=1,
                    tool=tool_counter,
                    tool_count=total_tools,
                    name=display_name,
                    details=str(result_dir),
                )

    # Automatic Step 1 Consensus Merging (Consolidate Stage)
    if consolidate:
        from .consolidation import consolidate_sample

        # A failed consolidation fails the run: every genome is still attempted, then all
        # failures are raised together, so no caller can carry on with a stale dataset.
        failures: list[tuple[str, Exception]] = []
        for genome in genomes:
            s_name = (
                sample_name
                if (sample_name and len(genomes) == 1)
                else extract_sample_name(genome)
            )
            sample_root = (
                output_path if output_path.name == s_name else output_path / s_name
            )
            if sample_root.is_dir():
                try:
                    cons_kwargs = dict(kwargs)
                    run_mibig = cons_kwargs.pop(
                        "run_mibig_blast", not cons_kwargs.pop("skip_mibig_blast", False)
                    )
                    skip_mibig = not run_mibig
                    run_bs = cons_kwargs.pop(
                        "run_bigscape", not cons_kwargs.pop("skip_bigscape", False)
                    )
                    skip_bs = not run_bs
                    # CoreFinder is optional, not run by default unless explicitly requested
                    if "run_corefinder" in cons_kwargs:
                        run_cf = bool(cons_kwargs.pop("run_corefinder"))
                    elif "skip_corefinder" in cons_kwargs:
                        run_cf = not bool(cons_kwargs.pop("skip_corefinder"))
                    else:
                        run_cf = corefinder_requested
                    skip_cf = not run_cf

                    # Remove parameters passed explicitly
                    cons_kwargs.pop("sample_dir", None)
                    cons_kwargs.pop("assembly_path", None)
                    cons_kwargs.pop("reporter", None)

                    consolidate_sample(
                        sample_dir=sample_root,
                        assembly_path=genome,
                        reporter=reporter,
                        run_mibig_blast=run_mibig,
                        skip_mibig_blast=skip_mibig,
                        run_bigscape=run_bs,
                        skip_bigscape=skip_bs,
                        run_corefinder=run_cf,
                        skip_corefinder=skip_cf,
                        **cons_kwargs,
                    )
                except (RuntimeError, ValueError, KeyError, OSError) as exc:
                    if reporter:
                        reporter.warn(f"Consolidation failed for sample {s_name}: {exc}")
                    failures.append((s_name, exc))

        if failures:
            raise RuntimeError(
                "Consolidation failed for "
                + "; ".join(f"sample {name}: {exc}" for name, exc in failures)
            ) from failures[0][1]

    if len(tool_objects) == 1:
        return results[tool_objects[0].name]
    return results
