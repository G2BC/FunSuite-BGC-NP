"""setup_envs on Linux (T658): the perl build environment of the post-deploy scripts and the platform twin of a spec.

Synthetic and fast: ``run_logged`` is replaced by a recorder, and nothing is created or compiled. The real builds (cassis, icsbgc, helixer in a
linux/amd64 container) are in the card's outcome and ``docs/linux_host.md``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from funsuite_bgc_np import setup_envs
from funsuite_bgc_np.setup_envs import CondaEnvSpec, for_host, perl_xs_build_environment

REPO_ROOT = Path(__file__).resolve().parents[1]
PREFIX = Path("/envs/funsuite-demo")


def test_on_linux_the_prefix_names_the_compiler_root_and_a_header_includes_locale_h_until_the_script_ends(monkeypatch):
    monkeypatch.delenv("CPATH", raising=False)
    with perl_xs_build_environment(PREFIX, "linux") as extra:
        shim_dir = Path(extra["CPATH"])
        assert extra["PREFIX"] == str(PREFIX), "conda-forge's perl finds its sysroot through $PREFIX when dash gives it no $_"
        assert (shim_dir / "xlocale.h").read_text(encoding="utf-8") == "#include <locale.h>\n"
    assert not shim_dir.exists()


def test_an_existing_cpath_is_kept_after_the_shim(monkeypatch):
    monkeypatch.setenv("CPATH", "/opt/headers")
    with perl_xs_build_environment(PREFIX, "linux") as extra:
        assert extra["CPATH"].endswith(os.pathsep + "/opt/headers") and extra["CPATH"].split(os.pathsep)[0] != "/opt/headers"


@pytest.mark.parametrize("system", ["darwin", "win32"])
def test_off_linux_nothing_is_set(system):
    with perl_xs_build_environment(PREFIX, system) as extra:
        assert extra == {}


def _spec(tmp_path: Path, script: str) -> CondaEnvSpec:
    envs = tmp_path / "workflow" / "envs"
    envs.mkdir(parents=True)
    (envs / "demo.yaml").write_text("name: demo\n", encoding="utf-8")
    (envs / "demo.post-deploy.sh").write_text(script, encoding="utf-8")
    return CondaEnvSpec("demo", "workflow/envs/demo.yaml", "funsuite-demo", carries_funsuite=False)


def _recorded_calls(monkeypatch, tmp_path: Path, script: str, system: str) -> list[dict]:
    monkeypatch.setattr(setup_envs, "REPO_ROOT", tmp_path)
    calls: list[dict] = []
    monkeypatch.setattr(setup_envs, "run_logged", lambda command, **kwargs: calls.append(kwargs))
    monkeypatch.setattr(setup_envs, "_activated", lambda prefix, command: ["activated", *command])
    real = setup_envs.perl_xs_build_environment
    monkeypatch.setattr(setup_envs, "perl_xs_build_environment", lambda prefix: real(prefix, system))
    setup_envs.run_post_deploy(_spec(tmp_path, script), PREFIX, None)
    return calls


def test_a_script_that_runs_cpanm_gets_the_build_environment_on_linux(tmp_path, monkeypatch):
    calls = _recorded_calls(monkeypatch, tmp_path, "#!/bin/sh\ncpanm --notest Roman@1.24\n", "linux")
    env = calls[-1]["env"]
    assert env["PREFIX"] == str(PREFIX) and Path(env["CPATH"].split(os.pathsep)[0]).name.startswith("funsuite-headers-")
    assert env["PATH"] == os.environ["PATH"], "the rest of the environment is passed on"


def test_a_script_that_runs_cpanm_is_run_as_before_elsewhere(tmp_path, monkeypatch):
    calls = _recorded_calls(monkeypatch, tmp_path, "#!/bin/sh\ncpanm --notest Roman@1.24\n", "darwin")
    assert calls[-1]["env"] is None, "macOS: the command inherits the environment exactly as it did before T658"


def test_a_script_that_compiles_nothing_through_cpanm_is_run_as_before_on_linux_too(tmp_path, monkeypatch):
    calls = _recorded_calls(monkeypatch, tmp_path, "#!/bin/sh\npython -m pip install --require-hashes -r r.txt\n", "linux")
    assert calls[-1]["env"] is None, "PREFIX would reach make and cargo: only the perl scripts get it"


def test_the_shipped_perl_scripts_are_the_ones_that_run_cpanm():
    scripts = {p.name for p in (REPO_ROOT / "workflow" / "envs").glob("*.post-deploy.sh") if "cpanm" in p.read_text(encoding="utf-8")}
    # the two Linux twins (T662) are what Snakemake runs on Linux for the rule environments: they set the variables themselves
    assert scripts == {"cassis.post-deploy.sh", "icsbgc.post-deploy.sh", "smips.post-deploy.sh", "cassis_linux.post-deploy.sh", "icsbgc_linux.post-deploy.sh"}


def test_the_linux_spec_replaces_the_shared_one_on_linux_only():
    spec = CondaEnvSpec("demo", "workflow/envs/demo.yaml", "funsuite-demo", linux_file="workflow/envs/demo_linux.yaml", macos_file="workflow/envs/demo_macos.yaml")
    assert for_host(spec, "linux").file == "workflow/envs/demo_linux.yaml"
    assert for_host(spec, "darwin").file == "workflow/envs/demo_macos.yaml"
    assert for_host(spec, "win32").file == "workflow/envs/demo.yaml"
    assert for_host(CondaEnvSpec("demo", "workflow/envs/demo.yaml", "funsuite-demo"), "linux").file == "workflow/envs/demo.yaml"


def test_the_cassis_and_icsbgc_scripts_still_compile_nothing_themselves():
    """The fix is in the runner, not in the scripts: their bytes (and every macOS fingerprint, every Snakemake environment hash) are unchanged."""
    for name in ("cassis", "icsbgc"):
        script = (REPO_ROOT / "workflow" / "envs" / f"{name}.post-deploy.sh").read_text(encoding="utf-8")
        assert "CPATH" not in script and "xlocale" not in script and "PREFIX" not in script
