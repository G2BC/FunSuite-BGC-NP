"""The Linux twins of the cassis and icsbgc rule environments (T662).

Snakemake starts an environment's post-deploy script itself, so the variables that let conda-forge's perl compile XS modules on Linux (T658) can only come from a script of
its own, which Snakemake finds by the spec's name: ``cassis_linux.yaml`` + ``cassis_linux.post-deploy.sh`` (and icsbgc's). The rules pick the twin when Snakemake is parsed on
Linux (``setup_envs.rule_env_file``), ``funsuite setup`` phase 3 builds the same file, and macOS keeps the original files, so every Mac's Snakemake environment hash is unchanged.

Synthetic and fast: the scripts run against stand-ins for ``cpanm`` and ``perl``; nothing is created or compiled. The real builds (a linux/amd64 container) are in the card's outcome.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from funsuite_bgc_np import setup_envs
from funsuite_bgc_np.setup_envs import RULE_ENV_LINUX_TWINS, rule_env_file

REPO_ROOT = Path(__file__).resolve().parents[1]
ENVS = REPO_ROOT / "workflow" / "envs"
RULES = REPO_ROOT / "workflow" / "rules"
NAMES = ("cassis", "icsbgc")


def _code(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]


# --------------------------------------------------------------------------------------------------
# Which file a host takes
# --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("system", ["darwin", "win32", "freebsd14"])
@pytest.mark.parametrize("env_file", ["../envs/cassis.yaml", "../envs/icsbgc.yaml", "cassis.yaml", "../envs/antismash.yaml"])
def test_off_linux_every_rule_environment_is_the_file_it_always_was(system, env_file):
    """macOS: the rule's ``conda:`` path is the very string it was before T662, so Snakemake hashes the same bytes as before."""
    assert rule_env_file(env_file, system) == env_file


@pytest.mark.parametrize("system", ["linux", "linux2"])
def test_on_linux_cassis_and_icsbgc_take_their_twin_and_keep_their_directory(system):
    assert rule_env_file("../envs/cassis.yaml", system) == "../envs/cassis_linux.yaml"
    assert rule_env_file("../envs/icsbgc.yaml", system) == "../envs/icsbgc_linux.yaml"
    assert rule_env_file("cassis.yaml", system) == "cassis_linux.yaml"
    assert rule_env_file("/repo/workflow/envs/icsbgc.yaml", system) == "/repo/workflow/envs/icsbgc_linux.yaml"


@pytest.mark.parametrize("env_file", ["../envs/antismash.yaml", "../envs/raichu.yaml", "../envs/bgc_mac_map.yaml", "funsuite-bgc-np", "../envs/cassis_linux.yaml", "smips.yaml"])
def test_on_linux_every_other_environment_is_left_alone(env_file):
    assert rule_env_file(env_file, "linux") == env_file


def test_the_default_is_the_host_this_runs_on():
    expected = "../envs/cassis_linux.yaml" if sys.platform.startswith("linux") else "../envs/cassis.yaml"
    assert rule_env_file("../envs/cassis.yaml") == expected


# --------------------------------------------------------------------------------------------------
# The rules and the pre-build use that one function
# --------------------------------------------------------------------------------------------------


def test_the_two_rules_resolve_their_environment_through_the_function():
    text = (RULES / "bgc_mining.smk").read_text(encoding="utf-8")
    for name in NAMES:
        block = re.search(rf"rule {name}_mining:\n(.*?)\n\nrule ", text, re.DOTALL).group(1)
        assert re.search(rf'conda:\n\s+rule_env_file\("\.\./envs/{name}\.yaml"\)\n', block), f"{name}_mining: conda: must be rule_env_file(...)"
    assert "from funsuite_bgc_np.setup_envs import rule_env_file" in (RULES / "common.smk").read_text(encoding="utf-8")


def test_the_twins_are_exactly_the_cassis_and_icsbgc_rule_environments():
    assert RULE_ENV_LINUX_TWINS == {"cassis.yaml": "cassis_linux.yaml", "icsbgc.yaml": "icsbgc_linux.yaml"}
    used = set()
    for smk in RULES.glob("*.smk"):
        used.update(Path(spec).name for spec in re.findall(r'conda:\n\s+(?:rule_env_file\()?"([^"]+\.ya?ml)"', smk.read_text(encoding="utf-8")))
    assert set(RULE_ENV_LINUX_TWINS) <= used, "a twin for an environment no rule uses"
    for original, twin in RULE_ENV_LINUX_TWINS.items():
        assert (ENVS / original).is_file() and (ENVS / twin).is_file() and (ENVS / twin.replace(".yaml", ".post-deploy.sh")).is_file()
        assert (ENVS / original.replace(".yaml", ".post-deploy.sh")).is_file()


def test_the_named_environments_are_still_created_from_the_original_spec_on_every_host():
    """The named environments get their variables from ``run_post_deploy`` (T658); their path is unchanged."""
    for name in NAMES:
        for system in ("linux", "darwin"):
            spec = setup_envs.for_host(setup_envs.TOOL_ENVS[name], system)
            assert spec.file == f"workflow/envs/{name}.yaml" and spec.post_deploy == ENVS / f"{name}.post-deploy.sh"


@pytest.mark.parametrize("system", ["linux", "darwin"])
def test_phase_three_builds_the_file_the_rule_resolves_to(system):
    """``prebuild_snakemake_env`` writes a one-rule Snakefile whose ``conda:`` is the spec it builds: the twin on Linux, the original elsewhere."""
    seen: list[str] = []

    def run(cmd, **kwargs):
        snakefile = Path(cmd[cmd.index("--snakefile") + 1]).read_text(encoding="utf-8")
        seen.append(Path(re.search(r"'([^']+\.yaml)'", snakefile).group(1)).name)

    with (
        patch.dict("os.environ", {"CONDA_PREFIX": "/r", "PATH": "/r/bin"}),
        patch("funsuite_bgc_np.setup_envs.shutil.which", return_value="/r/bin/snakemake"),
        patch("funsuite_bgc_np.setup_envs.apple_silicon", return_value=False),
        patch("funsuite_bgc_np.setup_envs.rule_env_file", side_effect=lambda env_file: rule_env_file(env_file, system)),
        patch("funsuite_bgc_np.setup_envs.run_logged", side_effect=run),
    ):
        for env_file in ("cassis.yaml", "icsbgc.yaml", "antismash.yaml"):
            setup_envs.prebuild_snakemake_env(env_file)
    suffix = "_linux" if system == "linux" else ""
    assert seen == [f"cassis{suffix}.yaml", f"icsbgc{suffix}.yaml", "antismash.yaml"]


# --------------------------------------------------------------------------------------------------
# The twin specs and scripts follow the originals
# --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_the_twin_spec_is_the_original_spec_with_a_note_above_it(name):
    original = (ENVS / f"{name}.yaml").read_text(encoding="utf-8")
    twin = (ENVS / f"{name}_linux.yaml").read_text(encoding="utf-8")
    assert twin.endswith(original), "below its note the twin is the original, byte for byte"
    note = twin[: -len(original)]
    assert note.startswith("# THE LINUX TWIN of ") and all(line.startswith("#") for line in note.splitlines())
    assert yaml.safe_load(twin) == yaml.safe_load(original)


#: What the twin script adds after ``set -eu``: the two variables of ``setup_envs.perl_xs_build_environment`` (T658), set by the script because Snakemake runs it.
def _added(name: str) -> list[str]:
    return [
        f'PREFIX="${{CONDA_PREFIX:?run this script in the activated funsuite-{name} environment}}"',
        "export PREFIX",
        "shim=$(mktemp -d)",
        "trap 'rm -rf \"$shim\"' EXIT",
        "printf '#include <locale.h>\\n' > \"$shim/xlocale.h\"",
        'export CPATH="$shim${CPATH:+:$CPATH}"',
    ]


@pytest.mark.parametrize("name", NAMES)
def test_the_twin_script_is_the_original_script_with_the_build_environment_set_first(name):
    original = _code((ENVS / f"{name}.post-deploy.sh").read_text(encoding="utf-8"))
    twin = _code((ENVS / f"{name}_linux.post-deploy.sh").read_text(encoding="utf-8"))
    at = original.index("set -eu") + 1
    expected = [line.replace(f"{name}.post-deploy.sh:", f"{name}_linux.post-deploy.sh:") for line in original]
    assert twin == expected[:at] + _added(name) + expected[at:]
    assert twin[0] == "set -eu", "the originals' modules, pins and verification are the twin's"
    for module in ("List::AllUtils@0.19", "Roman@1.24", "Sys::CpuAffinity@1.12", "Text::Autoformat@1.75"):
        assert any(module in line for line in twin)


@pytest.mark.parametrize("name", NAMES)
def test_the_twin_script_and_the_original_script_start_the_same_way(name):
    """Snakemake reads the interpreter from the shebang (``/bin/sh``), so the twin names the same one."""
    for suffix in (".post-deploy.sh", "_linux.post-deploy.sh"):
        assert (ENVS / f"{name}{suffix}").read_text(encoding="utf-8").startswith("#!/bin/sh\n")


# --------------------------------------------------------------------------------------------------
# What the twin script does when Snakemake runs it
# --------------------------------------------------------------------------------------------------

_FAKE_CPANM = """#!/bin/sh
echo "PREFIX=$PREFIX" > "$RECORD"
echo "CPATH=$CPATH" >> "$RECORD"
first=${CPATH%%:*}
echo "HEADER=$(cat "$first/xlocale.h")" >> "$RECORD"
echo "SHIM=$first" >> "$RECORD"
"""


def _run_twin(tmp_path: Path, name: str, *, conda_prefix: str | None, cpath: str | None = None, keep_path: bool = False) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "cpanm").write_text(_FAKE_CPANM, encoding="utf-8")
    (bin_dir / "perl").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (bin_dir / "python").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")  # the pip steps of the script: its own tests are in test_pip_pins.py
    for stand_in in bin_dir.iterdir():
        stand_in.chmod(0o755)
    record = tmp_path / "record.txt"
    env = {"PATH": f"{bin_dir}{os.pathsep}/usr/bin{os.pathsep}/bin", "RECORD": str(record), "TMPDIR": str(tmp_path)}
    if conda_prefix is not None:
        env["CONDA_PREFIX"] = conda_prefix
    if cpath is not None:
        env["CPATH"] = cpath
    proc = subprocess.run(["sh", str(ENVS / f"{name}_linux.post-deploy.sh")], env=env, capture_output=True, text=True, timeout=30, check=False)
    values = dict(line.split("=", 1) for line in record.read_text(encoding="utf-8").splitlines()) if record.exists() else {}
    return proc, values


@pytest.mark.parametrize("name", NAMES)
def test_the_twin_script_gives_cpanm_the_environment_prefix_and_a_header_that_includes_locale_h(tmp_path, name):
    proc, seen = _run_twin(tmp_path, name, conda_prefix="/envs/funsuite-demo")
    assert proc.returncode == 0, proc.stderr
    assert seen["PREFIX"] == "/envs/funsuite-demo", "perl's Config.pm reads $PREFIX when dash gives it no $_"
    assert seen["HEADER"] == "#include <locale.h>" and seen["CPATH"] == seen["SHIM"]
    assert not Path(seen["SHIM"]).exists(), "the directory of the header lives only while the script runs"


@pytest.mark.parametrize("name", NAMES)
def test_an_existing_cpath_stays_after_the_shim(tmp_path, name):
    proc, seen = _run_twin(tmp_path, name, conda_prefix="/envs/funsuite-demo", cpath="/opt/headers")
    assert proc.returncode == 0, proc.stderr
    assert seen["CPATH"] == f"{seen['SHIM']}:/opt/headers"


@pytest.mark.parametrize("name", NAMES)
def test_the_twin_script_stops_outside_an_activated_environment(tmp_path, name):
    """Nothing compiles against a prefix it was not told: without ``$CONDA_PREFIX`` the script stops, and says which environment it wants."""
    proc, seen = _run_twin(tmp_path, name, conda_prefix=None)
    assert proc.returncode != 0 and f"activated funsuite-{name} environment" in proc.stderr and not seen
