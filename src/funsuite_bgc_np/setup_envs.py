"""Conda environments that ``funsuite setup`` creates during installation, never at run time.

AGENTS.md Mandatory Rule: everything a run needs is installed by ``funsuite setup``. Besides the
tool assets (``setup_tools.bootstrap_tool``), that means two kinds of environment, both built
here from the pinned specs in ``workflow/envs/``:

- the named tool environments of the CLI and web paths (:data:`TOOL_ENVS`): every third-party
  tool is installed in one of them, never in the root environment. The tools whose wrapper runs
  inside them (RAIChU, FunBGCeX, CoreFinder, ADMET-AI, and the perl of ``cassis.pl`` and
  ``smips.pl`` with Nextflow), and the environments a wrapper reaches through a
  ``FUNSUITE_<TOOL>_ENV`` variable from any funsuite environment: antiSMASH, DIAMOND
  (KnownClusterBlast), BiG-SCAPE and f-BGM, plus the helper environments without the funsuite
  package (MEME 4.12.0, the MASPR server, the starfish toolkit). Each is created with
  ``conda env create`` (mamba when available), its ``<name>.post-deploy.sh`` runs inside it as
  Snakemake runs it, and the variables are stored with ``conda env config vars`` so every
  later activation sets them;
- Snakemake's own copy of every rule environment (``<repo>/.snakemake/conda/<hash>``), built with
  ``snakemake --use-conda --conda-create-envs-only`` so that a workflow run creates nothing.

Python packages still come only from those specs: nothing here pip-installs a package itself.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .bigscape import BIGSCAPE_ENV_FILE, BIGSCAPE_ENV_NAME, BIGSCAPE_ENV_VAR
from .fbgm import FBGM_ENV_FILE, FBGM_ENV_NAME, FBGM_ENV_VAR
from .maspr import MASPR_ENV_VAR
from .mibig_blast import MIBIG_BLAST_ENV_FILE, MIBIG_BLAST_ENV_NAME, MIBIG_BLAST_ENV_VAR
from .mining import ANTISMASH_ENV_FILE, ANTISMASH_ENV_NAME, ANTISMASH_ENV_VAR
from .reporting import PipelineReporter
from .starfish import (
    STARFISH_ENV_VAR,
    STARFISH_TOOLKIT_ENV_FILE,
    STARFISH_TOOLKIT_ENV_NAME,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

#: The variable the CASSIS wrappers read for the MEME Suite ``bin/`` (``cassis.meme_bin_dir``).
MEME_DIR_VAR = "FUNSUITE_MEME_DIR"


@dataclass(frozen=True)
class CondaEnvSpec:
    """A named conda environment ``funsuite setup`` creates from a spec in ``workflow/envs/``."""

    key: str
    file: str
    name: str
    #: ``True`` when the spec installs the funsuite package (``-e ../..``), so the tools that
    #: run in it are verified inside it with ``check_tool_health``.
    carries_funsuite: bool = True
    #: Environments reached from elsewhere (the dedicated tool environments and the helpers):
    #: the variable the wrappers read to reach the environment, and whether it names the
    #: ``bin/`` directory (``FUNSUITE_MEME_DIR``) or the prefix.
    variable: str | None = None
    variable_names_bin: bool = False

    @property
    def path(self) -> Path:
        return REPO_ROOT / self.file

    @property
    def post_deploy(self) -> Path | None:
        """``<spec>.post-deploy.sh`` next to the spec, which Snakemake also runs after creation."""
        script = self.path.with_name(f"{self.path.stem}.post-deploy.sh")
        return script if script.is_file() else None

    def variable_value(self, prefix: Path) -> str:
        return str(prefix / "bin" if self.variable_names_bin else prefix)


#: Every named environment of the CLI and web paths, those reached through a variable first
#: (the helpers, then the dedicated environments of the wrapped tools), then the environments
#: whose tools run inside them. All the variables are stored at the end of phase 1.
TOOL_ENVS: dict[str, CondaEnvSpec] = {
    spec.key: spec
    for spec in (
        # MEME Suite 4.12.0 for cassis.pl (T32): bioconda builds it for linux-64 only.
        CondaEnvSpec(
            "meme",
            "workflow/envs/meme.yaml",
            "funsuite-meme",
            carries_funsuite=False,
            variable=MEME_DIR_VAR,
            variable_names_bin=True,
        ),
        # The upstream maspr_server.py runtime (T37).
        CondaEnvSpec(
            "maspr",
            "workflow/envs/maspr.yaml",
            "funsuite-maspr",
            carries_funsuite=False,
            variable=MASPR_ENV_VAR,
        ),
        # egluckthaler::starfish 1.1.0 with metaeuk, hmmsearch and bedtools (T79): linux-64 only.
        CondaEnvSpec(
            "starfish_toolkit",
            STARFISH_TOOLKIT_ENV_FILE,
            STARFISH_TOOLKIT_ENV_NAME,
            carries_funsuite=False,
            variable=STARFISH_ENV_VAR,
        ),
        # The dedicated environments of the tools the root environment no longer carries; each
        # also serves its Snakemake rule and carries the funsuite package.
        CondaEnvSpec("antismash", ANTISMASH_ENV_FILE, ANTISMASH_ENV_NAME, variable=ANTISMASH_ENV_VAR),
        CondaEnvSpec(
            "mibig_blast", MIBIG_BLAST_ENV_FILE, MIBIG_BLAST_ENV_NAME, variable=MIBIG_BLAST_ENV_VAR
        ),
        CondaEnvSpec("bigscape", BIGSCAPE_ENV_FILE, BIGSCAPE_ENV_NAME, variable=BIGSCAPE_ENV_VAR),
        CondaEnvSpec("fbgm", FBGM_ENV_FILE, FBGM_ENV_NAME, variable=FBGM_ENV_VAR),
        CondaEnvSpec("cassis", "workflow/envs/cassis.yaml", "funsuite-cassis"),
        CondaEnvSpec("icsbgc", "workflow/envs/icsbgc.yaml", "funsuite-icsbgc"),
        CondaEnvSpec("smips", "workflow/envs/smips.yaml", "funsuite-smips"),
        CondaEnvSpec("corefinder", "workflow/envs/corefinder.yaml", "funsuite-corefinder"),
        CondaEnvSpec("funbgcex", "workflow/envs/funbgcex.yaml", "funsuite-funbgcex"),
        CondaEnvSpec("raichu", "workflow/envs/raichu.yaml", "funsuite-raichu"),
        CondaEnvSpec("admet_ai", "workflow/envs/admet_ai.yaml", "funsuite-admet-ai"),
    )
}

#: Marker of the JSON line the in-environment health probe prints.
_HEALTH_MARKER = "FUNSUITE_HEALTH "
_HEALTH_PROBE = (
    "import json, sys\n"
    "from funsuite_bgc_np.setup_tools import check_tool_health\n"
    f"print({_HEALTH_MARKER!r} + json.dumps(check_tool_health(sys.argv[1])))\n"
)

#: One throwaway rule whose only purpose is its ``conda:`` directive. Snakemake names a rule
#: environment after the conda prefix directory and the contents of the env file and its
#: post-deploy script (``snakemake.deployment.conda.Env._get_hash``), not after the Snakefile,
#: so the environment built from this rule is the one the real rule uses.
_PREBUILD_SNAKEFILE = """\
rule funsuite_setup_rule_env:
    output:
        {marker!r},
    conda:
        {env_file!r}
    shell:
        "touch {{output}}"
"""


# ---------------------------------------------------------------------------
# conda itself
# ---------------------------------------------------------------------------


def conda_executable() -> str | None:
    """The ``conda`` of the running installation (``$CONDA_EXE``), else the one on PATH."""
    exe = os.environ.get("CONDA_EXE")
    if exe and Path(exe).is_file():
        return exe
    return shutil.which("conda")


def env_creator() -> str | None:
    """``mamba`` when available (the README installs with it), else ``conda``."""
    return shutil.which("mamba") or conda_executable()


def conda_env_prefixes() -> dict[str, Path]:
    """Name -> prefix of every environment conda knows (``conda env list --json``)."""
    conda = conda_executable()
    if conda is None:
        return {}
    try:
        proc = subprocess.run(
            [conda, "env", "list", "--json"], capture_output=True, text=True, check=False
        )
        envs = json.loads(proc.stdout).get("envs", []) if proc.returncode == 0 else []
    except (OSError, ValueError, AttributeError):
        return {}
    return {Path(prefix).name: Path(prefix) for prefix in envs}


def find_env_prefix(spec: CondaEnvSpec, prefixes: Mapping[str, Path] | None = None) -> Path | None:
    """Prefix of the named environment ``spec``, or ``None`` when it does not exist."""
    prefix = (conda_env_prefixes() if prefixes is None else prefixes).get(spec.name)
    return prefix if prefix is not None and (prefix / "conda-meta").is_dir() else None


def running_in(spec: CondaEnvSpec) -> bool:
    """True when this interpreter belongs to the named environment ``spec``."""
    return Path(sys.prefix).name == spec.name


def _activated(prefix: Path, command: Sequence[str]) -> list[str]:
    """``command`` run in ``prefix`` activated exactly as a user activates it.

    ``conda activate`` sets what a plain ``PATH`` prefix misses: the ``activate.d`` scripts
    (``JAVA_HOME`` of openjdk, which Nextflow needs) and the variables stored with
    ``conda env config vars``. ``conda activate`` swaps the new ``bin/`` into the PATH slot of
    the environment it replaces, which on some shells sits after ``/usr/bin`` (the system perl
    then wins), so the prefix's ``bin/`` is put first explicitly afterwards. ``conda run`` is
    not used: it does not put an osx-64 prefix's ``bin/`` first under Rosetta (T80).
    """
    conda = conda_executable()
    if conda is None:
        raise RuntimeError(
            "conda not found ($CONDA_EXE unset and no conda on PATH): 'funsuite setup' must run "
            "from a conda installation (see README, Installation)."
        )
    script = (
        'eval "$("$1" shell.bash hook)" && conda activate "$2" '
        '&& export PATH="$CONDA_PREFIX/bin:$PATH" && shift 2 && exec "$@"'
    )
    return ["bash", "-c", script, "funsuite-setup", conda, str(prefix), *command]


def conda_prefix_first(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """A copy of the environment whose PATH starts with the active environment's ``bin/``.

    Snakemake activates a rule environment with ``source <conda>/bin/activate <env>``, which
    swaps the env's ``bin/`` into the PATH slot of the active one. With that slot first, the
    rule environment's binaries win over the system ones (``/usr/bin/perl`` in the post-deploy
    scripts), as they do in a shell set up by ``conda init``.
    """
    env = dict(os.environ if base is None else base)
    prefix = env.get("CONDA_PREFIX")
    if prefix:
        bin_dir = str(Path(prefix) / "bin")
        rest = [part for part in env.get("PATH", "").split(os.pathsep) if part and part != bin_dir]
        env["PATH"] = os.pathsep.join([bin_dir, *rest])
    return env


# ---------------------------------------------------------------------------
# Running installation commands with their output in a log
# ---------------------------------------------------------------------------


def _log_file(reporter: PipelineReporter | None, stem: str) -> Path | None:
    return reporter.run_dir / f"{stem}.log" if reporter is not None else None


def _tail(text: str, lines: int = 15) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


def run_logged(
    command: Sequence[str],
    *,
    log_file: Path | None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> None:
    """Run an installation command, its output kept in ``log_file`` (or captured).

    Raises ``RuntimeError`` naming the command, its exit code and the last lines of its output.
    """
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with log_file.open("a", encoding="utf-8") as handle:
            handle.write("$ " + " ".join(command) + "\n")
            handle.flush()
            try:
                proc = subprocess.run(
                    list(command), cwd=cwd, env=env, stdout=handle, stderr=subprocess.STDOUT, check=False
                )
            except OSError as exc:
                raise RuntimeError(f"cannot run {command[0]}: {exc}") from exc
        if proc.returncode:
            output = log_file.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(
                f"'{' '.join(command[:4])} ...' exited with {proc.returncode} "
                f"(full log: {log_file}):\n{_tail(output)}"
            )
        return
    try:
        proc = subprocess.run(
            list(command), cwd=cwd, env=env, capture_output=True, text=True, check=False
        )
    except OSError as exc:
        raise RuntimeError(f"cannot run {command[0]}: {exc}") from exc
    if proc.returncode:
        raise RuntimeError(
            f"'{' '.join(command[:4])} ...' exited with {proc.returncode}:\n"
            f"{_tail((proc.stdout or '') + (proc.stderr or ''))}"
        )


# ---------------------------------------------------------------------------
# Named tool environments
# ---------------------------------------------------------------------------


def run_post_deploy(spec: CondaEnvSpec, prefix: Path, log_file: Path | None) -> None:
    """Run ``spec``'s post-deploy script inside ``prefix``, as Snakemake does after creating it
    (the shebang's interpreter, else ``sh``). The scripts are pinned and idempotent."""
    script = spec.post_deploy
    if script is None:
        return
    first = script.read_text(encoding="utf-8").splitlines()[:1]
    interpreter = first[0][2:].strip() if first and first[0].startswith("#!") else "sh"
    run_logged(
        _activated(prefix, [*interpreter.split(), str(script)]),
        log_file=log_file,
        cwd=script.parent,
    )


def ensure_tool_env(spec: CondaEnvSpec, reporter: PipelineReporter | None = None) -> Path:
    """Create the named environment ``spec`` unless it exists, then run its post-deploy script.

    An existing environment is reused (remove it to rebuild it from an updated spec); its
    post-deploy script runs again, so an environment created by hand without it is completed.
    A post-deploy failure removes an environment created by this call, so a rerun starts clean.
    """
    log_file = _log_file(reporter, f"env-{spec.name}")
    prefix = find_env_prefix(spec)
    created = False
    if prefix is None:
        creator = env_creator()
        if creator is None:
            raise RuntimeError(
                "neither mamba nor conda was found: 'funsuite setup' creates the tool "
                "environments with them (see README, Installation)."
            )
        _say(reporter, f"Creating conda env '{spec.name}' from {spec.file} (log: {log_file or 'captured'})")
        run_logged(
            [creator, "env", "create", "--yes", "--name", spec.name, "--file", str(spec.path)],
            log_file=log_file,
            cwd=REPO_ROOT,
        )
        prefix = find_env_prefix(spec)
        if prefix is None:
            raise RuntimeError(f"{creator} reported success but conda does not list '{spec.name}'.")
        created = True
    else:
        _say(reporter, f"Reusing conda env '{spec.name}' ({prefix})")
    if spec.post_deploy is not None:
        _say(reporter, f"Running {spec.post_deploy.relative_to(REPO_ROOT)} in '{spec.name}'")
        try:
            run_post_deploy(spec, prefix, log_file)
        except RuntimeError:
            if created:
                conda = conda_executable()
                if conda is not None:
                    subprocess.run(
                        [conda, "env", "remove", "--yes", "--name", spec.name],
                        capture_output=True,
                        check=False,
                    )
            raise
    return prefix


def store_env_variables(
    prefix: Path, variables: Mapping[str, str], reporter: PipelineReporter | None = None
) -> None:
    """Record ``variables`` in ``prefix`` (``conda env config vars set``): every later
    ``conda activate`` / ``conda run`` of it sets them, so no manual ``export`` is needed."""
    if not variables:
        return
    conda = conda_executable()
    if conda is None:
        raise RuntimeError("conda not found: cannot store the helper variables in the environments.")
    pairs = [f"{key}={value}" for key, value in sorted(variables.items())]
    run_logged(
        [conda, "env", "config", "vars", "set", "--prefix", str(prefix), *pairs],
        log_file=_log_file(reporter, "env-variables"),
    )
    _say(reporter, f"Stored {', '.join(pairs)} in {prefix}")


def check_tool_health_in_env(tool: str, spec: CondaEnvSpec) -> dict[str, Any]:
    """``check_tool_health(tool)`` evaluated inside the named environment ``spec``.

    The environment is activated (its perl, Nextflow, ``JAVA_HOME`` and stored variables), and
    the current variables are passed on, so the helper variables set by ``funsuite setup`` in
    this process reach the check. A missing environment or a failing probe is not ready.
    """
    prefix = find_env_prefix(spec)
    if prefix is None:
        return _not_ready(
            tool,
            f"conda env '{spec.name}' does not exist: 'funsuite setup' creates it from {spec.file}.",
        )
    try:
        proc = subprocess.run(
            _activated(prefix, ["python", "-c", _HEALTH_PROBE, tool]),
            capture_output=True,
            text=True,
            check=False,
            timeout=600,
        )
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        return _not_ready(tool, f"cannot run the check inside conda env '{spec.name}': {exc}")
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith(_HEALTH_MARKER):
            try:
                health = json.loads(line[len(_HEALTH_MARKER) :])
            except ValueError:
                break
            health["environment"] = spec.name
            return health
    return _not_ready(
        tool,
        f"the check inside conda env '{spec.name}' failed (exit {proc.returncode}); recreate it "
        f"from {spec.file}:\n{_tail(proc.stderr or proc.stdout)}",
    )


def _not_ready(tool: str, error: str) -> dict[str, Any]:
    return {
        "name": tool,
        "ready": False,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [error],
    }


# ---------------------------------------------------------------------------
# Snakemake rule environments
# ---------------------------------------------------------------------------


def prebuild_snakemake_env(env_file: str, reporter: PipelineReporter | None = None) -> None:
    """Build Snakemake's copy of the rule environment ``workflow/envs/<env_file>`` now.

    ``snakemake --use-conda`` creates rule environments (and runs their post-deploy scripts)
    before the ``onstart`` pre-flight, so they have to exist before the first run. They are
    built under ``<repo>/.snakemake/conda``, where a run from the repository root with the
    default ``--conda-prefix`` finds them (README: run Snakemake from the repository root).
    """
    snakemake = shutil.which("snakemake")
    if snakemake is None:
        raise RuntimeError(
            "snakemake not found on PATH: it comes with environment.yml (snakemake-minimal)."
        )
    spec = REPO_ROOT / "workflow" / "envs" / env_file
    if not spec.is_file():
        raise RuntimeError(f"rule environment spec {spec} does not exist.")
    with tempfile.TemporaryDirectory(prefix="funsuite-setup-") as tmp:
        snakefile = Path(tmp) / "Snakefile"
        snakefile.write_text(
            _PREBUILD_SNAKEFILE.format(marker=str(Path(tmp) / "built"), env_file=str(spec)),
            encoding="utf-8",
        )
        run_logged(
            [
                snakemake,
                "--snakefile",
                str(snakefile),
                "--directory",
                str(REPO_ROOT),
                "--use-conda",
                "--conda-create-envs-only",
                "--cores",
                "1",
            ],
            log_file=_log_file(reporter, "snakemake-envs"),
            cwd=REPO_ROOT,
            env=conda_prefix_first(),
        )


def _say(reporter: PipelineReporter | None, message: str) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")
