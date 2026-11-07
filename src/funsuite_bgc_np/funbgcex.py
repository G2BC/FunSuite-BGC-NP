"""FunBGCeX (Fungal Biosynthetic Gene Cluster eXtractor) orchestration.

Runs only the pinned ``funbgcex`` release (:data:`FUNBGCEX_VERSION`) that
``workflow/envs/funbgcex.post-deploy.sh`` installs, hash-checked and with its declared
requirements resolved against ``workflow/envs/funbgcex.yaml``. The wheel ships its DIAMOND
databases, HMMs and signal-peptide model in ``funbgcex/data``, so installation downloads
nothing else and no source clone is made (T74). The run path downloads, patches and rewrites
nothing: its only runtime guards live in ``funbgcex_launcher``.

The package, TensorFlow, DIAMOND and HMMER live only in ``workflow/envs/funbgcex.yaml`` (conda
env ``funsuite-funbgcex``). ``funsuite setup`` stores its prefix as ``FUNSUITE_FUNBGCEX_ENV``
(T86): when it is set, the launcher runs with that environment's interpreter, its ``bin/``
leads ``PATH`` (upstream calls ``diamond`` / ``hmmscan`` by name) and every check probes that
environment, so the root environment (``funsuite bgc-mining``, the web runner, the Snakemake
``onstart`` gate) runs FunBGCeX. Unset, the running environment must carry it, as inside
``funsuite-funbgcex`` or the ``funbgcex_mining`` rule environment.
"""

from __future__ import annotations

import difflib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .base import BaseTool, keyword_options, own_options, registry, resolve_tool_output_dir
from .results_layout import sample_root_of
from .pipeline_steps import BGC_MINING
from .consolidation.parsers.funbgcex import FUNBGCEX_MANIFEST_NAME, FUNBGCEX_TOOL
from .defaults import TOOL_DEFAULTS
from .mining import GENBANK_EXTENSIONS, resolve_genome_inputs
from .reporting import PipelineReporter, TimeLimit, run_process
from .toolchain import write_tool_record
from .tool_envs import (
    distribution_version,
    env_bin_dir,
    env_python,
    module_location,
    module_status,
    tool_subprocess_env,
    unmet_requirements,
    unset_variable_note,
)

#: The dedicated FunBGCeX environment and the variable naming its prefix (or ``bin/``).
FUNBGCEX_ENV_FILE = "workflow/envs/funbgcex.yaml"
FUNBGCEX_ENV_NAME = "funsuite-funbgcex"
FUNBGCEX_ENV_VAR = "FUNSUITE_FUNBGCEX_ENV"

#: The only FunBGCeX release the wrapper runs (pinned in funbgcex.post-deploy.sh).
FUNBGCEX_VERSION = "1.0.1"
FUNBGCEX_LAUNCHER_MODULE = "funsuite_bgc_np.funbgcex_launcher"
#: Directory, inside the output directory, holding the one staged GenBank file (the input
#: directory upstream scans); upstream names its main log after it (``_staged_gbk.log``).
FUNBGCEX_STAGE_DIR = "_staged_gbk"
#: What a run leaves in the output directory: upstream 1.0.1's ``BGCeXtractorMain`` and
#: ``HTMLgenerator`` (``temp/``, ``results/<stem>_results/``, ``all_clusters/``, ``data/``,
#: ``allBGCs.html``, ``allBGCs.csv``, the main log) plus this wrapper's staging directory and
#: manifest. Upstream merges every ``**/BGCs.csv`` below the output directory into
#: ``allBGCs.csv`` and appends rows to an existing ``allBGCs.html``, so an interrupted run's
#: entries are removed before a rerun (T74).
FUNBGCEX_RUN_ENTRIES = (
    "allBGCs.csv",
    "allBGCs.html",
    "all_clusters",
    "data",
    "results",
    "temp",
    FUNBGCEX_STAGE_DIR,
    f"{FUNBGCEX_STAGE_DIR}.log",
    FUNBGCEX_MANIFEST_NAME,
)
#: The folder of a run that is a second copy of ``results/<stem>_results/BGCs/`` (T624): working data.
FUNBGCEX_TOOL_DIR_NAME = "funbgcex"
#: Databases the pinned wheel ships under ``funbgcex/data`` and the run modes read.
FUNBGCEX_DATA_FILES = (
    "proteins.csv",
    "signal_peptide_model.keras",
    "DIAMOND/fungal_SM_proteins.dmnd",
    "DIAMOND/AspfumDB.dmnd",
    "DIAMOND/HumanDB.dmnd",
    "hmm/core/core.hmm",
    "hmm/fungalSM/fungalSM.hmm",
)

FUNBGCEX_RUNTIME_MODULES = {
    "Bio": "biopython",
    "pandas": "pandas",
    "natsort": "natsort",
    "tensorflow": "tensorflow",
    # The launcher module the interpreter runs (`-m funsuite_bgc_np.funbgcex_launcher`).
    "funsuite_bgc_np": "funsuite-bgc-np",
}

FUNBGCEX_RUNTIME_BINARIES = [
    "diamond",
    "hmmscan",
    "hmmfetch",
    "hmmpress",
]


def funbgcex_python() -> Path:
    """Interpreter that runs FunBGCeX: the ``funsuite-funbgcex`` environment's when
    ``FUNSUITE_FUNBGCEX_ENV`` is set (strict), else this one (inside that environment or its
    Snakemake rule environment). The path may not exist; the checks report it."""
    return env_python(FUNBGCEX_ENV_VAR) or Path(sys.executable)


def funbgcex_binaries() -> dict[str, str | None]:
    """:data:`FUNBGCEX_RUNTIME_BINARIES` in the ``bin/`` of ``FUNSUITE_FUNBGCEX_ENV`` only when it
    is set, else on ``PATH``; ``None`` for a binary not found."""
    bin_dir = env_bin_dir(FUNBGCEX_ENV_VAR)
    return {
        binary: shutil.which(binary, path=str(bin_dir)) if bin_dir else shutil.which(binary)
        for binary in FUNBGCEX_RUNTIME_BINARIES
    }


def funbgcex_package_status() -> dict[str, bool]:
    """``{pip name: importable}`` of :data:`FUNBGCEX_RUNTIME_MODULES` in :func:`funbgcex_python`."""
    python = funbgcex_python()
    if not python.is_file():
        return {pip: False for pip in FUNBGCEX_RUNTIME_MODULES.values()}
    return module_status(python, FUNBGCEX_RUNTIME_MODULES)


def funbgcex_env_hint() -> str:
    """Where FunBGCeX's stack was looked up and where it lives: the one line the pre-flight adds
    after what it found missing."""
    bin_dir = env_bin_dir(FUNBGCEX_ENV_VAR)
    where = (
        f"{FUNBGCEX_ENV_VAR} names {bin_dir}"
        if bin_dir is not None
        else f"{FUNBGCEX_ENV_VAR} is not set, so this environment ({sys.prefix}) was checked"
    )
    return (
        f"{where}. FunBGCeX lives only in conda env '{FUNBGCEX_ENV_NAME}' ({FUNBGCEX_ENV_FILE} + "
        f"funbgcex.post-deploy.sh), which 'funsuite setup --tools funbgcex' creates and stores in "
        f"{FUNBGCEX_ENV_VAR}.{unset_variable_note(FUNBGCEX_ENV_VAR)}"
    )


def funbgcex_binaries_problem(found: dict[str, str | None] | None = None) -> str | None:
    """The binaries :func:`funbgcex_binaries` did not find, where they were looked up, or ``None``."""
    found = funbgcex_binaries() if found is None else found
    missing = [binary for binary, path in found.items() if path is None]
    if not missing:
        return None
    bin_dir = env_bin_dir(FUNBGCEX_ENV_VAR)
    where = f"in {bin_dir} (${FUNBGCEX_ENV_VAR})" if bin_dir is not None else "on PATH"
    return f"Binaries not found {where}: {', '.join(missing)}."


def find_funbgcex_executable(explicit_path: str | Path | None = None) -> list[str]:
    """Locate the FunBGCeX entrypoint.

    Search order:
    1. Explicit path parameter or FUNSUITE_FUNBGCEX_SCRIPT env var: a user-supplied script
       whose version is not verified, so its output is labelled ``upstream:funbgcex@unknown``.
       A ``.py`` script runs with :func:`funbgcex_python`.
    2. The installed ``funbgcex`` package, run through ``funsuite_bgc_np.funbgcex_launcher``
       by :func:`funbgcex_python` (runtime guards only, see that module). There is no other
       fallback: no source clone is made or run (T74).
    """
    python = funbgcex_python()
    if explicit_path:
        path = Path(explicit_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"FunBGCeX script does not exist: {path}")
        if path.suffix == ".py":
            return [str(python), str(path)]
        return [str(path)]

    env_path = os.environ.get("FUNSUITE_FUNBGCEX_SCRIPT")
    if env_path:
        path = Path(env_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"FUNSUITE_FUNBGCEX_SCRIPT does not exist: {path}")
        if path.suffix == ".py":
            return [str(python), str(path)]
        return [str(path)]

    if python.is_file() and module_status(python, {"funbgcex": "funbgcex"})["funbgcex"]:
        return [str(python), "-m", FUNBGCEX_LAUNCHER_MODULE]

    raise FileNotFoundError(
        "Could not locate FunBGCeX executable: the funbgcex package is not installed for "
        f"{python}. {funbgcex_env_hint()}"
    )


def installed_funbgcex_version() -> str | None:
    """Version of ``funbgcex`` in :func:`funbgcex_python`, or ``None`` when it is absent."""
    python = funbgcex_python()
    return distribution_version(python, "funbgcex") if python.is_file() else None


def funbgcex_package_problem() -> str | None:
    """Why the pinned FunBGCeX package cannot run in :func:`funbgcex_python`, or ``None``."""
    version = installed_funbgcex_version()
    if version is None:
        return (
            f"FunBGCeX package (funbgcex=={FUNBGCEX_VERSION}) is not installed for "
            f"{funbgcex_python()}."
        )
    if version != FUNBGCEX_VERSION:
        return (
            f"FunBGCeX {version} is installed ({funbgcex_python()}), but the wrapper runs only "
            f"the pinned funbgcex=={FUNBGCEX_VERSION}. Recreate {FUNBGCEX_ENV_FILE} and run "
            "workflow/envs/funbgcex.post-deploy.sh."
        )
    unmet = unmet_funbgcex_requirements()
    if unmet:
        return (
            f"funbgcex=={FUNBGCEX_VERSION} is installed ({funbgcex_python()}), but requirements "
            f"it declares are not met there: {'; '.join(unmet)}. It runs only in "
            f"{FUNBGCEX_ENV_FILE} (conda env '{FUNBGCEX_ENV_NAME}')."
        )
    return None


def unmet_funbgcex_requirements() -> list[str]:
    """Requirements of the installed ``funbgcex`` that :func:`funbgcex_python` does not satisfy.

    The run-time counterpart of the ``pip check`` in funbgcex.post-deploy.sh. ``packaging``
    is present wherever funbgcex is properly installed (tensorflow requires it).
    """
    return unmet_requirements(funbgcex_python(), "funbgcex")


def check_funbgcex_assets() -> bool:
    """True when the ``funbgcex`` package of :func:`funbgcex_python` carries every file of
    ``FUNBGCEX_DATA_FILES``."""
    python = funbgcex_python()
    package = module_location(python, "funbgcex") if python.is_file() else None
    if package is None:
        return False
    return all((package / "data" / relative).is_file() for relative in FUNBGCEX_DATA_FILES)


def verify_funbgcex_dependencies() -> list[str]:
    """Verify the binaries, Python packages and package data FunBGCeX needs, where it runs."""
    missing: list[str] = []

    binaries_problem = funbgcex_binaries_problem()
    if binaries_problem:
        missing.append(binaries_problem)

    python = funbgcex_python()
    if not python.is_file():
        missing.append(f"No Python interpreter at {python}.")
    else:
        absent = [pkg for pkg, present in funbgcex_package_status().items() if not present]
        if absent:
            missing.append(
                f"Python packages missing for {python}: {', '.join(absent)} "
                f"({FUNBGCEX_ENV_FILE} installs them when that environment is created)."
            )

    # The pinned package, and the databases its wheel ships
    package_problem = funbgcex_package_problem()
    if package_problem:
        missing.append(package_problem)
    elif not check_funbgcex_assets():
        missing.append(
            f"FunBGCeX package data incomplete (funbgcex/data lacks one of "
            f"{', '.join(FUNBGCEX_DATA_FILES)}). Recreate workflow/envs/funbgcex.yaml."
        )

    if missing:
        missing.append(funbgcex_env_hint())
    return missing


def prepare_funbgcex(
    reporter: PipelineReporter | None = None,
    explicit_path: str | Path | None = None,
) -> list[str]:
    """Verify FunBGCeX before execution (NO downloads during initialization)."""
    missing = verify_funbgcex_dependencies()
    if missing:
        errors = "\n  - ".join(missing)
        raise RuntimeError(
            f"FunBGCeX dependencies or assets are missing:\n  - {errors}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup --tools funbgcex' during installation: it creates "
            f"{FUNBGCEX_ENV_FILE} (conda env '{FUNBGCEX_ENV_NAME}') and stores "
            f"{FUNBGCEX_ENV_VAR}, through which every funsuite environment runs FunBGCeX."
        )

    cmd = find_funbgcex_executable(explicit_path=explicit_path)
    if reporter:
        reporter.initialization(f"FunBGCeX entrypoint: {' '.join(cmd)}")
    return cmd


#: Upstream's own list of protein family names for ``-m pfam -p``: the ``NAME`` lines of this file
#: of the package (``funbgcex/main.py`` reads the same ones).
FUNBGCEX_PFAM_HMM = "hmm/fungalSM/fungalSM.hmm"


def funbgcex_launches_package(cmd: list[str]) -> bool:
    """True when ``cmd`` (from :func:`find_funbgcex_executable`) runs the installed package through
    the launcher, not a user-supplied script (whose own databases are unknown here)."""
    return cmd[1:] == ["-m", FUNBGCEX_LAUNCHER_MODULE]


def funbgcex_pfam_names() -> tuple[Path, list[str]]:
    """The ``fungalSM.hmm`` of the ``funbgcex`` package of :func:`funbgcex_python` and the ``NAME``
    of each of its profiles, in file order: the protein families ``-m pfam -p`` accepts.

    The file is read, never the package imported (it lives in another environment) and nothing is
    downloaded. Raises ``FileNotFoundError`` when the package or the file is absent: a pre-flight
    failure that names ``funsuite setup``.
    """
    python = funbgcex_python()
    package = module_location(python, "funbgcex") if python.is_file() else None
    hmm = None if package is None else package / "data" / FUNBGCEX_PFAM_HMM
    if hmm is None or not hmm.is_file():
        raise FileNotFoundError(
            f"FunBGCeX's protein family list ({FUNBGCEX_PFAM_HMM} of the funbgcex package for "
            f"{python}) is missing, so a --pfam name cannot be checked. {funbgcex_env_hint()}"
        )
    names: list[str] = []
    with hmm.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("NAME"):  # upstream's own test; the name is the last word
                names.append(line.split()[-1])
    return hmm, names


def check_funbgcex_query(
    mode: str,
    *,
    fasta: str | Path | None = None,
    pfam: str | None = None,
    check_pfam_names: bool = True,
) -> None:
    """Refuse, before FunBGCeX starts, a ``target`` or ``pfam`` run that upstream would end on its own.

    Upstream 1.0.1 (``funbgcex/main.py``) exits at once when ``-m target`` has no FASTA file, and
    when ``-m pfam`` has no ``-p`` name; for a ``-p`` name that is not a ``NAME`` of
    ``fungalSM.hmm`` it prints "does not exist in the database." and then asks
    ``input("Do you want to check the available protein family names? y/n: ")`` in a loop until
    it reads ``y`` or ``n`` (an ``EOFError`` from a closed input). This reads the same list
    (:func:`funbgcex_pfam_names`, pre-flight only) and raises ``ValueError`` naming the value and
    the closest names, so the message is actionable and nothing is launched.
    ``check_pfam_names=False`` skips the name check (a user-supplied script has its own list).
    """
    if mode == "target":
        if not fasta:
            raise ValueError(
                "FunBGCeX mode 'target' needs the FASTA file of the proteins whose homologues to "
                "look for (--fasta)."
            )
        if not Path(fasta).resolve().is_file():
            raise ValueError(f"FunBGCeX mode 'target': the FASTA file does not exist: {Path(fasta).resolve()}")
    elif mode == "pfam":
        if not pfam:
            raise ValueError(
                "FunBGCeX mode 'pfam' needs the name of a protein family to extract BGCs for (--pfam NAME)."
            )
        if not check_pfam_names:
            return
        hmm, names = funbgcex_pfam_names()
        if pfam in names:
            return
        by_lower = {name.lower(): name for name in names}
        close = [by_lower[key] for key in difflib.get_close_matches(pfam.lower(), by_lower, n=5, cutoff=0.5)]
        hint = f"Closest names: {', '.join(close)}." if close else "No name resembles it."
        raise ValueError(
            f"FunBGCeX mode 'pfam': {pfam!r} is not a protein family of its database ({len(names)} "
            f"names, the NAME lines of {hmm}). FunBGCeX would ask 'Do you want to check the "
            f"available protein family names? y/n' and wait for an answer. {hint} "
            f"List them all with: grep '^NAME' {hmm}"
        )


def is_funbgcex_complete(output_dir: Path) -> bool:
    """True when FunBGCeX wrote its final ``allBGCs.csv``.

    Upstream writes ``allBGCs.csv`` once, after every genome is processed (a header-only
    file when no BGC was found). ``all_clusters/`` fills up earlier, so it never proves
    completion.
    """
    summary_csv = output_dir / "allBGCs.csv"
    return summary_csv.is_file() and summary_csv.stat().st_size > 0


def clear_incomplete_funbgcex_run(output_dir: Path) -> None:
    """Remove what an interrupted run left (:data:`FUNBGCEX_RUN_ENTRIES`), and nothing else.

    Otherwise upstream would merge the stale per-genome ``results/<stem>_results/BGCs.csv``
    of an earlier input into the new ``allBGCs.csv``.
    """
    for name in FUNBGCEX_RUN_ENTRIES:
        entry = output_dir / name
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink(missing_ok=True)


@contextmanager
def stage_genbank_inputs(genome_folder: Path, stage_dir: Path) -> Iterator[Path]:
    """Stage only the resolved GenBank file in an isolated directory.

    FunBGCeX scans all files in the input directory with BioPython GenBank parser.
    Non-GenBank files (.fna, .gff, .DS_Store) cause crashes. Staging isolates the GenBank file.
    """
    stage_dir.mkdir(parents=True, exist_ok=True)
    try:
        resolved = resolve_genome_inputs(genome_folder)
        genome_file = resolved.genome
        if genome_file.suffix.lower() not in GENBANK_EXTENSIONS:
            raise ValueError(
                f"FunBGCeX requires an annotated GenBank file (.gbff, .gbk, or .genbank) with CDS features, "
                f"but resolved: {genome_file.name}. "
                "Provide an annotated GenBank file in the genome directory to use FunBGCeX."
            )

        staged_file = stage_dir / genome_file.name
        if not staged_file.exists():
            try:
                staged_file.symlink_to(genome_file.resolve())
            except OSError:
                shutil.copy2(genome_file, staged_file)

        yield stage_dir
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)


def run_funbgcex(
    genome_folder: str | Path,
    output_dir: str | Path = "results",
    funbgcex_script: str | Path | None = None,
    mode: str = TOOL_DEFAULTS["funbgcex"]["mode"],
    fasta: str | Path | None = None,
    pfam: str | None = None,
    gap: int = TOOL_DEFAULTS["funbgcex"]["gap"],
    bgc_gap: int = TOOL_DEFAULTS["funbgcex"]["bgc_gap"],
    min_length: int = TOOL_DEFAULTS["funbgcex"]["min_length"],
    num_checked: int = TOOL_DEFAULTS["funbgcex"]["num_checked"],
    min_identity: int = TOOL_DEFAULTS["funbgcex"]["min_identity"],
    additional_genes: int = TOOL_DEFAULTS["funbgcex"]["additional_genes"],
    no_core: bool = False,
    no_usty: bool = False,
    no_kexb: bool = False,
    csv: bool = True,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    timeout_min: float | None = None,
    **kwargs: Any,
) -> Path:
    """Run FunBGCeX on a genome input directory.

    ``mode="target"`` needs ``fasta`` and ``mode="pfam"`` a ``pfam`` name of FunBGCeX's own
    list; both are checked before anything runs (:func:`check_funbgcex_query`, ``ValueError``),
    and the command starts with a closed standard input, so upstream's "check the available
    protein family names? y/n" prompt can never wait for a terminal (T117). Nothing is downloaded:
    there is no ``auto_download`` option (installation is ``funsuite setup``).

    ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["funbgcex"]``) stops the run
    past that many minutes, killing FunBGCeX and its DIAMOND/HMMER children (T88).

    FunBGCeX extracts fungal secondary metabolite BGCs by searching for core enzymes
    and cluster-correlated genes using profile HMMs and DIAMOND alignments against the
    manually curated FunBGCs database.

    Upstream always runs with ``-w 1`` (T74). ``-w`` is "Number of concurrently analyzed
    genomes" and only one GenBank file is staged, so more workers gain nothing; and upstream
    1.0.1 hands ``-w > 1`` to ``ProcessPoolExecutor.map`` without reading its results, so a
    genome whose analysis raises is dropped silently and the header-only ``allBGCs.csv``
    written afterwards reads as "no BGC found" (``-w < 1`` analyses nothing at all). With one
    worker the exception propagates and the run fails.
    """
    genome_path = Path(genome_folder).expanduser().resolve()
    sample_out = resolve_tool_output_dir(
        genome_path, output_dir, "funbgcex", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_root_of(sample_out).name
    display_name = f"FunBGCeX ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    # Pre-flight check first, so a reused output never skips it (verification only)
    cmd_base = prepare_funbgcex(reporter=None, explicit_path=funbgcex_script)
    launched_package = funbgcex_launches_package(cmd_base)
    check_funbgcex_query(mode, fasta=fasta, pfam=pfam, check_pfam_names=launched_package)

    if is_funbgcex_complete(sample_out):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed FunBGCeX output: {sample_out}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    BGC_MINING,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_out),
                )
        return sample_out

    clear_incomplete_funbgcex_run(sample_out)
    sample_out.mkdir(parents=True, exist_ok=True)
    staging_dir = sample_out / FUNBGCEX_STAGE_DIR

    with stage_genbank_inputs(genome_path, staging_dir) as clean_input_dir:
        command = [
            *cmd_base,
            str(clean_input_dir),
            str(sample_out),
            "-m",
            str(mode),
            "-g",
            str(gap),
            "-bg",
            str(bgc_gap),
            "-ml",
            str(min_length),
            "-n",
            str(num_checked),
            "-mi",
            str(min_identity),
            "-ag",
            str(additional_genes),
            "-w",
            "1",  # see the docstring: more workers would hide a crashed genome
        ]

        if fasta:
            command.extend(["-f", str(Path(fasta).resolve())])
        if pfam:
            command.extend(["-p", str(pfam)])
        if no_core:
            command.append("--no_core")
        if no_usty:
            command.append("--no_usty")
        if no_kexb:
            command.append("--no_kexb")
        if csv:
            command.append("--csv")

        cmd_log = log_file or (sample_out / f"{sample_name}.log")
        # From another environment, the FunBGCeX env's bin/ leads PATH: upstream runs diamond,
        # hmmscan, hmmfetch and hmmpress by name. Inside it, the environment is inherited.
        env_bin = env_bin_dir(FUNBGCEX_ENV_VAR)
        run_env = tool_subprocess_env(env_bin) if env_bin is not None else None
        limit = TimeLimit.start("funbgcex", timeout_min, tool=f"FunBGCeX ({sample_name})")
        if reporter and log_file:
            reporter.progress(
                f"Mode: {mode} | Staged input: {clean_input_dir.name}",
                log_file=log_file,
            )
            reporter.run_command(command, log_file=cmd_log, cwd=sample_out, env=run_env, limit=limit)
        else:
            with cmd_log.open("w", encoding="utf-8") as fh:
                run_process(
                    command,
                    stdout=fh,
                    stderr=subprocess.STDOUT,
                    check=True,
                    cwd=sample_out,
                    env=run_env,
                    limit=limit,
                )

    csv_file = sample_out / "allBGCs.csv"
    if not is_funbgcex_complete(sample_out):
        raise RuntimeError(
            f"FunBGCeX exited without writing {csv_file}: the run is incomplete (see {cmd_log})."
        )
    with open(csv_file, encoding="utf-8") as fh:
        bgc_count = max(0, sum(1 for line in fh if line.strip()) - 1)

    manifest = {
        "tool": FUNBGCEX_TOOL,
        # A user-supplied script is not version-checked, so it records no version.
        "version": installed_funbgcex_version() if launched_package else None,
        "pinned_version": FUNBGCEX_VERSION,
        "command": command,
        "bgc_count": bgc_count,
    }
    # ``all_clusters/`` holds a second copy of each BGC GenBank file that ``results/<stem>_results/BGCs/`` holds (upstream pools the clusters of every genome in it; a run
    # here has one genome): working data, moved to z_work/ in a layout-2 tree (T624). The parser reads allBGCs.csv and ``results/*/CSVs/*_analysis.csv``, never it.
    # The per-genome ``results/<stem>_results/BGCs.csv`` of a one-genome run is byte-identical to ``allBGCs.csv`` (upstream merges the first into the second;
    # the viewer pages link no CSV): a second copy, moved too (T626). ``data/`` against ``HTMLs/{js,img,css}`` stay: each upstream page reads its own.
    from .results_layout import FUNBGCEX_WORKING_NAMES, stash_tool_copies, stash_tool_working_data

    manifest["working_data"] = {
        **stash_tool_working_data(sample_out, FUNBGCEX_TOOL_DIR_NAME, FUNBGCEX_WORKING_NAMES),
        **stash_tool_copies(sample_out, FUNBGCEX_TOOL_DIR_NAME),
    }
    (sample_out / FUNBGCEX_MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    write_tool_record(sample_out, "funbgcex")  # T748: what this run's pre-flight verified, for the consolidation to record

    if reporter and log_file:
        reporter.progress(
            f"FunBGCeX: identified {bgc_count} BGC cluster(s)",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                BGC_MINING,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_out),
            )

    return sample_out


class FunBGCeXTool(BaseTool):
    """BGC Mining tool wrapper for FunBGCeX."""

    name = "funbgcex"
    step = BGC_MINING
    step_name = "BGC Identification"
    description = (
        "Fungal BGC identification using profile HMMs and the curated FunBGCs database"
    )

    def check_dependencies(self) -> bool:
        missing = verify_funbgcex_dependencies()
        if missing:
            raise RuntimeError(
                "FunBGCeX dependencies or assets are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_funbgcex(reporter=reporter)

    # run_funbgcex reads ``sample_name`` from its **kwargs; it takes no thread count (upstream
    # always runs with -w 1, T74), so discover_bgcs's ``cpus`` is not one of its options.
    run_options = keyword_options(run_funbgcex) | {"sample_name"}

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
        return run_funbgcex(
            genome_folder=input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **own_options(kwargs, self.run_options),
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_funbgcex_complete(Path(result_dir))


# Register FunBGCeX with global registry
registry.register(FunBGCeXTool())
