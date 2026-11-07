"""scripts/linux_host/ (T658): the profile of a Linux host whose home and /tmp are small, and the Miniforge installer.

Synthetic and fast: the profile is sourced by ``bash`` in a temporary work root with stand-ins for ``uname`` (it says Linux, so the unit tier runs on a
Mac too), and the installer is only asked to refuse (a stand-in ``curl`` fails if anything is downloaded). The real thing is proved in a read-only
linux/amd64 container, ``docs/linux_host.md`` section 7.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HOST_DIR = REPO_ROOT / "scripts" / "linux_host"
PROFILE = HOST_DIR / "funsuite-host.sh"
INSTALLER = HOST_DIR / "install_miniforge.sh"
BASH = shutil.which("bash") or "/bin/bash"

#: What the profile must redirect: every location that otherwise defaults under HOME or /tmp for a tool FunSuite runs. A variable may be
#: added to the profile freely; one of these may not be taken out of it.
REQUIRED = {
    "HOME": "the one setting that also catches the tools with no variable of their own (~/.conda, ~/.cpanm, ~/.parallel, ~/.nextflow, ~/.funsuite)",
    "TMPDIR": "every temporary directory of Python, the shell and the conda post-deploy scripts",
    "XDG_CACHE_HOME": "torch's and the NCBI cache's base",
    "CONDA_PKGS_DIRS": "conda's package cache, the largest cache of the installation",
    "PIP_CACHE_DIR": "pip's wheel cache",
    "TORCH_HOME": "the ESM-2 weights (about 10 GB)",
    "HF_HOME": "CoreFinder's Hugging Face cache",
    "NXF_HOME": "Nextflow's framework and plugin cache",
    "FUNSUITE_NCBI_CACHE_DIR": "Gene Prediction's NCBI retrieval cache",
}


@pytest.fixture
def work(tmp_path_factory):
    """A work root with a SHORT path: the profile refuses one over 56 characters (ANNEVO's socket), which pytest's own temporary paths are."""
    root = Path(tempfile.mkdtemp(prefix="t658-", dir="/tmp"))
    yield root
    shutil.rmtree(root, ignore_errors=True)


def _table() -> dict[str, str]:
    text = PROFILE.read_text(encoding="utf-8")
    match = re.search(r'^FUNSUITE_HOST_VARIABLES="\n(.*?)^"', text, re.DOTALL | re.MULTILINE)
    assert match, "the profile has lost its FUNSUITE_HOST_VARIABLES table"
    rows = [line.split("=", 1) for line in match.group(1).splitlines() if line.strip()]
    names = [name for name, _ in rows]
    assert len(names) == len(set(names)), "a variable is set twice"
    return dict(rows)


def _shims(tmp_path: Path, *, fake_user: bool = True) -> Path:
    """Stand-ins that make the scripts believe this is the Linux x86_64 workstation, as an ordinary user, with a failing ``curl``.

    The profile compares the owner of private.env with ``id -u``, so its tests keep the real ``id`` (``fake_user=False``); the installer only asks "not root".
    """
    shim = tmp_path / ("shim" if fake_user else "shim-real-id")
    shim.mkdir(exist_ok=True)
    stand_ins = {
        "uname": 'if [ "$1" = "-s" ]; then echo Linux; else echo x86_64; fi',
        "sha256sum": "echo 0000",
        "curl": 'echo "curl must not run" >&2; exit 99',
    }
    if fake_user:
        stand_ins["id"] = 'if [ "$1" = "-u" ]; then echo 1029; else echo tester; fi'
    for name, body in stand_ins.items():
        (shim / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        (shim / name).chmod(0o755)
    return shim


def _source(work_root: str | Path, tmp_path: Path, *, times: int = 1, argument: bool = True) -> tuple[int, dict[str, str], str]:
    """Source the profile ``times`` times in a fresh bash; return the last sourcing's return code, the environment afterwards and stderr."""
    real_home = tmp_path / "real-home"
    real_home.mkdir(exist_ok=True)
    env = {"PATH": f"{_shims(tmp_path, fake_user=False)}:/usr/bin:/bin", "HOME": str(real_home), "FUNSUITE_HOST_QUIET": "1"}
    if not argument:
        env["FUNSUITE_WORK_ROOT"] = str(work_root)
    sourcing = "; ".join(f'. "{PROFILE}"' + (f' "{work_root}"' if argument else "") + "; rc=$?" for _ in range(times))
    proc = subprocess.run([BASH, "-c", f'{sourcing}; echo "RC=$rc"; env'], env=env, capture_output=True, text=True, check=False, timeout=30)
    lines = proc.stdout.splitlines()
    rc = int(next(line for line in lines if line.startswith("RC="))[3:])
    return rc, dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("RC=")), proc.stderr


#: A stand-in for a key: the tests never hold a real one.
FAKE_KEY = "placeholder-not-a-key-0123456789"
FAKE_EMAIL = "someone@example.invalid"
MARK = "---ENV---"


def _run(work_root: Path, tmp_path: Path, *, quiet: bool = False, extra_path: Path | None = None) -> tuple[str, dict[str, str], str]:
    """Source the profile once with its summary on; return the summary, the environment afterwards and stderr."""
    real_home = tmp_path / "real-home"
    real_home.mkdir(exist_ok=True)
    path = f"{extra_path}:" if extra_path else ""
    env = {"PATH": f"{path}{_shims(tmp_path, fake_user=False)}:/usr/bin:/bin", "HOME": str(real_home), "FUNSUITE_HOST_QUIET": "1" if quiet else "0"}
    proc = subprocess.run([BASH, "-c", f'. "{PROFILE}" "{work_root}"; echo {MARK}; env'], env=env, capture_output=True, text=True, check=False, timeout=30)
    summary, _, rest = proc.stdout.partition(MARK + "\n")
    return summary, dict(line.split("=", 1) for line in rest.splitlines() if "=" in line), proc.stderr


def _private_env(work: Path, mode: int, body: str | None = None) -> Path:
    path = work / "private.env"
    path.write_text(body if body is not None else f"export FUNSUITE_NCBI_API_KEY={FAKE_KEY}\nexport FUNSUITE_NCBI_EMAIL={FAKE_EMAIL}\n", encoding="utf-8")
    path.chmod(mode)
    return path


def test_private_env_at_mode_600_is_sourced_and_no_value_is_ever_printed(tmp_path, work):
    _private_env(work, 0o600)
    summary, env, stderr = _run(work, tmp_path)
    assert env["FUNSUITE_NCBI_API_KEY"] == FAKE_KEY and env["FUNSUITE_NCBI_EMAIL"] == FAKE_EMAIL  # exported: the children of the shell read them
    assert "loaded FUNSUITE_NCBI_API_KEY from private.env" in summary and "not set" not in summary
    assert FAKE_KEY not in summary + stderr and FAKE_EMAIL not in summary + stderr


@pytest.mark.parametrize("mode", [0o644, 0o640, 0o660, 0o604, 0o666, 0o777])
def test_private_env_readable_by_group_or_others_is_refused_and_says_how_to_fix_it(tmp_path, work, mode):
    path = _private_env(work, mode)
    summary, env, stderr = _run(work, tmp_path)
    assert "FUNSUITE_NCBI_API_KEY" not in env and "FUNSUITE_NCBI_EMAIL" not in env
    assert "FUNSUITE_NCBI_API_KEY not set" in summary and "loaded" not in summary
    assert f"chmod 600 {path}" in stderr and "NOT loaded" in stderr
    assert FAKE_KEY not in summary + stderr


def test_private_env_that_is_a_link_is_refused_even_when_its_target_is_mode_600(tmp_path, work):
    target = work / "elsewhere.env"
    target.write_text(f"export FUNSUITE_NCBI_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    target.chmod(0o600)
    (work / "private.env").symlink_to(target)
    summary, env, stderr = _run(work, tmp_path)
    assert "FUNSUITE_NCBI_API_KEY" not in env and "NOT loaded" in stderr and FAKE_KEY not in summary + stderr


def test_private_env_owned_by_someone_else_is_refused(tmp_path, work):
    _private_env(work, 0o600)
    fake = tmp_path / "fake-ls"
    fake.mkdir()
    (fake / "ls").write_text("#!/bin/sh\necho '-rw------- 1 0 0 120 Nov  2 12:00 private.env'\n", encoding="utf-8")  # root's file, as `ls -ldn` would list it
    (fake / "ls").chmod(0o755)
    summary, env, stderr = _run(work, tmp_path, extra_path=fake)
    assert "FUNSUITE_NCBI_API_KEY" not in env and "NOT loaded" in stderr


def test_without_a_private_env_the_summary_says_the_key_is_not_set_and_a_key_already_in_the_environment_is_not_called_loaded(tmp_path, work):
    summary, env, stderr = _run(work, tmp_path)
    assert "FUNSUITE_NCBI_API_KEY not set" in summary and "private.env" not in stderr
    proc = subprocess.run([BASH, "-c", f'. "{PROFILE}" "{work}"'], env={"PATH": f"{_shims(tmp_path, fake_user=False)}:/usr/bin:/bin", "HOME": str(tmp_path), "FUNSUITE_NCBI_API_KEY": FAKE_KEY, "FUNSUITE_HOST_QUIET": "0"}, capture_output=True, text=True, check=False, timeout=30)
    assert "FUNSUITE_NCBI_API_KEY is set in the environment" in proc.stdout and FAKE_KEY not in proc.stdout + proc.stderr


def test_the_quiet_profile_prints_no_key_line_but_still_refuses_loudly(tmp_path, work):
    _private_env(work, 0o644)
    summary, _env, stderr = _run(work, tmp_path, quiet=True)
    assert summary.strip() == "" and "NOT loaded" in stderr


def test_the_table_names_every_required_location_under_the_work_root():
    table = _table()
    assert set(REQUIRED) <= set(table), f"left out of the profile: {sorted(set(REQUIRED) - set(table))}"
    for name, rel in table.items():
        assert rel and not rel.startswith("/") and ".." not in Path(rel).parts, f"{name}={rel} must be a path inside the work root"


def test_sourcing_sets_every_location_under_the_work_root_and_touches_nothing_else(tmp_path, work):
    rc, env, stderr = _source(work, tmp_path)
    assert rc == 0, stderr
    for name, rel in _table().items():
        assert env[name] == f"{work}/{rel}", name
        assert (work / rel).is_dir(), f"{name}: {rel} was not created"
    assert env["FUNSUITE_WORK_ROOT"] == str(work)
    assert env["FUNSUITE_REAL_HOME"] == str(tmp_path / "real-home")
    # Rosetta, which runs the linux/amd64 container this was developed in, keeps its translation cache in $HOME/.cache/rosetta: not the profile's.
    written = [p for p in (tmp_path / "real-home").rglob("*") if ".cache" not in p.relative_to(tmp_path / "real-home").parts[:1] or "rosetta" not in str(p)]
    assert [p for p in written if p != tmp_path / "real-home" / ".cache"] == [], "the profile wrote into the real home"
    assert stat.S_IMODE((work / "tmp").stat().st_mode) == 0o700


def test_sourcing_twice_gives_the_same_shell_and_keeps_the_real_home(tmp_path, work):
    _, once, _ = _source(work, tmp_path)
    rc, twice, _ = _source(work, tmp_path, times=2)
    assert rc == 0
    for name in (*_table(), "FUNSUITE_WORK_ROOT", "FUNSUITE_REAL_HOME"):
        assert once[name] == twice[name], name
    assert twice["FUNSUITE_REAL_HOME"] == str(tmp_path / "real-home")


def test_the_work_root_may_come_from_the_environment_instead_of_the_argument(tmp_path, work):
    rc, env, stderr = _source(work, tmp_path, argument=False)
    assert rc == 0, stderr
    assert env["TMPDIR"] == f"{work}/tmp"


@pytest.mark.parametrize(
    ("work_root", "message"),
    [("relative/path", "absolute path"), ("/nonexistent-work-root-t658", "not a writable directory")],
)
def test_a_bad_work_root_is_refused_with_its_reason_and_sets_nothing(tmp_path, work_root, message):
    rc, env, stderr = _source(work_root, tmp_path)
    assert rc == 1 and message in stderr
    assert "TMPDIR" not in env and "FUNSUITE_WORK_ROOT" not in env


def test_a_work_root_too_long_for_annevo_s_socket_is_refused(tmp_path):
    long_root = tmp_path / ("w" * 60)
    long_root.mkdir()
    rc, env, stderr = _source(long_root, tmp_path)
    assert rc == 1 and "ANNEVO" in stderr and "TMPDIR" not in env


def test_running_the_profile_instead_of_sourcing_it_changes_nothing_and_says_so(tmp_path):
    proc = subprocess.run([BASH, str(PROFILE), str(tmp_path)], capture_output=True, text=True, check=False, timeout=30, env={"PATH": f"{_shims(tmp_path, fake_user=False)}:/usr/bin:/bin"})
    assert proc.returncode == 1 and "source it" in proc.stderr
    assert not (tmp_path / "tmp").exists()


def test_the_scripts_pass_the_bash_syntax_check_and_the_installer_is_executable():
    assert os.access(INSTALLER, os.X_OK), "install_miniforge.sh must be executable"
    for script in (PROFILE, INSTALLER):
        proc = subprocess.run([BASH, "-n", str(script)], capture_output=True, text=True, check=False, timeout=30)
        assert proc.returncode == 0, f"{script.name}: {proc.stderr}"


def test_the_miniforge_pin_is_one_release_with_its_size_and_sha256():
    text = INSTALLER.read_text(encoding="utf-8")
    assert re.search(r'^MINIFORGE_VERSION="\d+\.\d+\.\d+-\d+"', text, re.MULTILINE)
    assert re.search(r'^MINIFORGE_SHA256="[0-9a-f]{64}"', text, re.MULTILINE)
    assert int(re.search(r"^MINIFORGE_SIZE=(\d+)", text, re.MULTILINE).group(1)) > 100_000_000
    assert 'MINIFORGE_FILE="Miniforge3-${MINIFORGE_VERSION}-Linux-x86_64.sh"' in text
    assert "/releases/download/${MINIFORGE_VERSION}/${MINIFORGE_FILE}" in text
    assert "conda init" not in text.replace("no shell initialisation", "")


def test_the_installer_refuses_a_disk_with_too_little_free_space_before_it_downloads_or_creates_anything(tmp_path, work):
    proc = subprocess.run(
        [BASH, str(INSTALLER), str(work), "--min-free-gb", "999999999"],
        env={"PATH": f"{_shims(tmp_path)}:/usr/bin:/bin", "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert proc.returncode == 1, proc.stderr
    assert "GB free" in proc.stderr and "curl must not run" not in proc.stderr
    assert list(work.iterdir()) == [], "the installer created something before the free-space check"


def test_the_installer_refuses_a_host_that_is_not_linux_x86_64(tmp_path):
    shim = _shims(tmp_path)
    (shim / "uname").write_text('#!/bin/sh\nif [ "$1" = "-s" ]; then echo Darwin; else echo arm64; fi\n', encoding="utf-8")
    proc = subprocess.run([BASH, str(INSTALLER), str(tmp_path / "w")], env={"PATH": f"{shim}:/usr/bin:/bin", "HOME": str(tmp_path)}, capture_output=True, text=True, check=False, timeout=30)
    assert proc.returncode == 1 and "Linux x86_64" in proc.stderr
    assert not (tmp_path / "w").exists()
