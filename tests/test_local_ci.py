"""`scripts/local_ci.py` reproduces `.github/workflows/ci.yml` and refuses what it would not reproduce (T753).

GitHub Actions ran out of minutes for November 2026, so pull requests are checked with this runner. These tests read the
real workflow: a change to `ci.yml` that the runner cannot reproduce fails here, before anyone trusts a local result.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("local_ci", ROOT / "scripts" / "local_ci.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["local_ci"] = module  # dataclasses read their module's namespace
    spec.loader.exec_module(module)
    return module


local_ci = _load()


def _workflow():
    return yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))


def _job(**extra):
    spec = {"runs-on": "ubuntu-latest", "steps": [{"uses": "actions/checkout@v7"}, {"run": "true"}]}
    spec.update(extra)
    return spec


class TestTheRealWorkflow:
    def test_every_job_and_step_of_ci_yml_is_reproduced(self):
        jobs = {job.job_id: job for job in local_ci.plan_workflow(_workflow())}
        assert set(jobs) == {"python", "python310", "web"}
        for job in jobs.values():
            assert job.steps[0].kind == "checkout"
            assert job.timeout_minutes > 0

    def test_the_python_jobs_build_their_environment_before_any_test(self):
        for job in local_ci.plan_workflow(_workflow()):
            if job.job_id == "web":
                continue
            kinds = [step.kind for step in job.steps]
            assert kinds.count("environment") == 1
            first_test = next(i for i, step in enumerate(job.steps) if step.script.lstrip().startswith("python -m pytest"))
            assert kinds.index("environment") < first_test
            assert job.steps[kinds.index("environment")].environment_file == "environment.yml"

    def test_the_python_310_job_rewrites_the_file_before_its_environment(self):
        (job,) = [job for job in local_ci.plan_workflow(_workflow()) if job.job_id == "python310"]
        kinds = [step.kind for step in job.steps]
        rewrite = next(i for i, step in enumerate(job.steps) if "environment.yml" in step.script and "python=3.10" in step.script)
        assert rewrite < kinds.index("environment")

    def test_the_web_job_checks_node_and_runs_in_web(self):
        (job,) = [job for job in local_ci.plan_workflow(_workflow()) if job.job_id == "web"]
        (node,) = [step for step in job.steps if step.kind == "node"]
        assert node.node_version == "24"
        runs = [step for step in job.steps if step.kind == "run"]
        assert [step.script.strip() for step in runs] == ["npm ci", "npm test", "npm run build"]
        assert {step.working_directory for step in runs} == {"web"}

    def test_only_the_isolated_ruff_step_is_advisory(self):
        advisory = [step.name for job in local_ci.plan_workflow(_workflow()) for step in job.steps if step.advisory]
        assert advisory == ["ruff (built-in default rules; advisory)"]


class TestWhatIsRefused:
    @pytest.mark.parametrize(
        "extra",
        [{"needs": "python"}, {"strategy": {"matrix": {"python": ["3.10"]}}}, {"env": {"A": "1"}}, {"if": "always()"}],
    )
    def test_a_job_key_that_is_not_reproduced(self, extra):
        with pytest.raises(local_ci.UnsupportedWorkflow, match="keys not reproduced"):
            local_ci.plan_job("j", _job(**extra))

    @pytest.mark.parametrize("key", ["if", "env", "id", "timeout-minutes"])
    def test_a_step_key_that_is_not_reproduced(self, key):
        spec = _job(steps=[{"run": "true", key: "x"}])
        with pytest.raises(local_ci.UnsupportedWorkflow, match="keys not reproduced"):
            local_ci.plan_job("j", spec)

    def test_an_unknown_action(self):
        with pytest.raises(local_ci.UnsupportedWorkflow, match="not reproduced"):
            local_ci.plan_job("j", _job(steps=[{"uses": "actions/cache@v4"}]))

    def test_an_action_input_that_is_not_reproduced(self):
        spec = _job(steps=[{"uses": "mamba-org/setup-micromamba@v3", "with": {"environment-file": "e.yml", "create-args": "x"}}])
        with pytest.raises(local_ci.UnsupportedWorkflow, match="inputs of"):
            local_ci.plan_job("j", spec)

    def test_a_micromamba_step_without_a_file(self):
        with pytest.raises(local_ci.UnsupportedWorkflow, match="environment-file"):
            local_ci.plan_job("j", _job(steps=[{"uses": "mamba-org/setup-micromamba@v3"}]))

    def test_two_environment_steps(self):
        step = {"uses": "mamba-org/setup-micromamba@v3", "with": {"environment-file": "e.yml"}}
        with pytest.raises(local_ci.UnsupportedWorkflow, match="more than one"):
            local_ci.plan_job("j", _job(steps=[step, step]))

    def test_a_step_with_both_uses_and_run(self):
        with pytest.raises(local_ci.UnsupportedWorkflow, match="exactly one"):
            local_ci.plan_job("j", _job(steps=[{"uses": "actions/checkout@v7", "run": "true"}]))

    @pytest.mark.parametrize("shell", ["pwsh", "sh -e {0}", "bash -e", "python {0}"])
    def test_a_shell_other_than_bash_with_a_script(self, shell):
        with pytest.raises(local_ci.UnsupportedWorkflow, match="shell"):
            local_ci.shell_argv(shell)


class TestTheShell:
    def test_github_s_two_bash_defaults(self):
        assert local_ci.shell_argv(None) == ("bash", "--noprofile", "--norc", "-e", "{0}")
        assert local_ci.shell_argv("bash") == ("bash", "--noprofile", "--norc", "-eo", "pipefail", "{0}")

    def test_a_login_shell_reads_no_profile_and_keeps_its_other_options(self):
        assert local_ci.shell_argv("bash -leo pipefail {0}") == ("bash", "--noprofile", "--norc", "-eo", "pipefail", "{0}")
        assert local_ci.shell_argv("bash -l {0}") == ("bash", "--noprofile", "--norc", "{0}")


class TestTheEnvironment:
    def test_nothing_of_funsuite_python_or_conda_reaches_a_step(self):
        environ = {
            "HOME": "/h", "LANG": "C.UTF-8", "PATH": "/opt/x/bin:/usr/bin", "FUNSUITE_PFAM_PATH": "/p",
            "PYTHONPATH": "/w/src", "CONDA_PREFIX": "/c", "VIRTUAL_ENV": "/v", "PFAM_PATH": "/q",
        }
        env = local_ci.clean_environment(environ, ("/node/bin",))
        assert env == {"HOME": "/h", "LANG": "C.UTF-8", "PATH": "/node/bin:/usr/bin:/bin:/usr/sbin:/sbin", "CI": "true"}

    def test_the_cache_key_follows_the_file_and_the_platform(self):
        key = local_ci.environment_key("name: a\n", "darwin-arm64")
        assert key == local_ci.environment_key("name: a\n", "darwin-arm64")
        assert key != local_ci.environment_key("name: b\n", "darwin-arm64")
        assert key != local_ci.environment_key("name: a\n", "linux-x86_64")
        assert len(key) == 16

    @pytest.mark.parametrize("text, major", [("v24.18.0\n", "24"), ("24", "24"), ("v9.1.0", "9")])
    def test_the_node_major_version(self, text, major):
        assert local_ci.node_major(text) == major
