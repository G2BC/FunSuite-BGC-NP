"""The FUNSUITE_* variables ``funsuite setup`` stores in the conda environments (fix-e2e-web).

``conda env config vars set`` only takes effect when an environment is ACTIVATED, and
``conda activate <the environment that is already active>`` changes nothing (conda 26.7: the
variable stays unset), so a shell that ran ``funsuite setup`` and then "activated the environment
again", as the README used to say, has none of the variables. ``setup --check-only`` still passes
(it checks each tool inside its own activated environment), while a web server or Snakemake
started from that shell reports antiSMASH, CASSIS, SMIPS and the rest as missing. These tests pin
the diagnosis and the remedy the messages give: the true cause, and the step that works
(``conda deactivate && conda activate <env>``), never "activate the environment again".
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import setup_envs, tool_envs
from funsuite_bgc_np.tool_envs import (
    conda_state_file,
    conda_stored_variables,
    reactivation_step,
    unset_variable_note,
)

#: The real lookup, bound at import: tests/conftest.py redirects it for every other test.
REAL_STATE_FILE = conda_state_file

ROOT_ENV = "funsuite-bgc-np"
STEP = f"conda deactivate && conda activate {ROOT_ENV}"


def _root_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stored: dict[str, str] | None) -> Path:
    """A conda environment named like the root one, with ``stored`` in its ``conda-meta/state``."""
    monkeypatch.setattr(tool_envs, "conda_state_file", REAL_STATE_FILE)
    prefix = tmp_path / ROOT_ENV
    (prefix / "conda-meta").mkdir(parents=True)
    if stored is not None:
        (prefix / "conda-meta" / "state").write_text(json.dumps({"env_vars": stored}), encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(prefix))
    return prefix


def test_stored_variables_are_read_from_the_state_file(tmp_path, monkeypatch) -> None:
    prefix = _root_env(tmp_path, monkeypatch, {"FUNSUITE_ANTISMASH_ENV": "/envs/funsuite-antismash"})
    assert conda_stored_variables() == {"FUNSUITE_ANTISMASH_ENV": "/envs/funsuite-antismash"}
    assert conda_stored_variables(prefix) == conda_stored_variables()
    # No file, an unreadable one and one without variables all mean "nothing stored".
    assert conda_stored_variables(tmp_path / "not-a-conda-env") == {}
    (prefix / "conda-meta" / "state").write_text("{not json", encoding="utf-8")
    assert conda_stored_variables() == {}
    (prefix / "conda-meta" / "state").write_text(json.dumps({"env_vars": None}), encoding="utf-8")
    assert conda_stored_variables() == {}


def test_the_reactivation_step_deactivates_first(tmp_path, monkeypatch) -> None:
    _root_env(tmp_path, monkeypatch, {})
    assert reactivation_step() == STEP
    assert reactivation_step(tmp_path / "funsuite-other") == "conda deactivate && conda activate funsuite-other"


def test_a_set_variable_needs_no_note(tmp_path, monkeypatch) -> None:
    _root_env(tmp_path, monkeypatch, {"FUNSUITE_ANTISMASH_ENV": "/e"})
    monkeypatch.setenv("FUNSUITE_ANTISMASH_ENV", "/e")
    assert unset_variable_note("FUNSUITE_ANTISMASH_ENV") == ""


def test_a_stored_but_unset_variable_names_the_stale_shell_and_the_working_step(tmp_path, monkeypatch) -> None:
    _root_env(tmp_path, monkeypatch, {"FUNSUITE_ANTISMASH_ENV": "/e"})
    monkeypatch.delenv("FUNSUITE_ANTISMASH_ENV", raising=False)
    note = unset_variable_note("FUNSUITE_ANTISMASH_ENV")
    assert note.startswith(" FUNSUITE_ANTISMASH_ENV is stored in this conda environment")
    assert "activated before 'funsuite setup' stored it" in note
    assert f"'{STEP}'" in note and "Do not run setup again" in note
    # The remedy that does nothing must not be the advice.
    assert "activate the environment again" not in note


def test_a_variable_nothing_stored_points_at_setup(tmp_path, monkeypatch) -> None:
    _root_env(tmp_path, monkeypatch, {})
    monkeypatch.delenv("FUNSUITE_CASSIS_ENV", raising=False)
    note = unset_variable_note("FUNSUITE_CASSIS_ENV")
    assert "not stored in this environment" in note and "run 'funsuite setup'" in note
    assert f"'{STEP}'" in note


def test_missing_variables_are_split_by_cause(tmp_path, monkeypatch) -> None:
    stored = {"FUNSUITE_ANTISMASH_ENV": "/a", "FUNSUITE_CASSIS_ENV": "/c"}
    _root_env(tmp_path, monkeypatch, stored)
    everything = set(setup_envs.managed_variables())
    assert {"FUNSUITE_ANTISMASH_ENV", "FUNSUITE_CASSIS_ENV", "FUNSUITE_SMIPS_ENV", "FUNSUITE_MEME_DIR"} <= everything
    # A shell that has one of the two stored ones, and none of the rest.
    missing = setup_envs.missing_env_variables({"FUNSUITE_ANTISMASH_ENV": "/a"})
    assert missing["stored_not_set"] == ["FUNSUITE_CASSIS_ENV"]
    # The variable of a licensed tool's environment (T293: FUNSUITE_DEEPLOC2_ENV) is missing only once stored.
    licensed = {spec.variable for spec in setup_envs.TOOL_ENV_SPECS if spec.licensed}
    assert licensed == {"FUNSUITE_DEEPLOC2_ENV"}
    # The environments of a native InterProScan install (T656) are created only for that install: their variables are missing only once stored too.
    native = {spec.variable for spec in setup_envs.TOOL_ENV_SPECS if spec.native_only}
    assert native == {"FUNSUITE_INTERPROSCAN_NATIVE_ENV", "FUNSUITE_INTERPROSCAN_SIGNALP_ENV", "FUNSUITE_INTERPROSCAN_DEEPTMHMM2_ENV"}
    assert set(missing["not_stored"]) == everything - set(stored) - licensed - native
    # Every variable set: nothing missing and no warning.
    complete = {name: "/x" for name in everything}
    assert setup_envs.missing_env_variables(complete) == {"stored_not_set": [], "not_stored": []}
    assert setup_envs.env_variables_warning(complete) is None


def test_the_warning_for_a_shell_older_than_setup_names_the_variables_and_the_step(tmp_path, monkeypatch) -> None:
    every = {name: f"/envs/{name.lower()}" for name in setup_envs.managed_variables()}
    _root_env(tmp_path, monkeypatch, every)
    warning = setup_envs.env_variables_warning({})
    assert warning is not None and "\n" not in warning
    assert f"{len(every)} variable(s) that 'funsuite setup' stored" in warning
    assert "FUNSUITE_ANTISMASH_ENV" in warning and "FUNSUITE_MEME_DIR" in warning
    assert f"Run '{STEP}'" in warning and "do not run setup again" in warning
    assert "changes nothing" in warning  # why a second `conda activate` is not the step


def test_the_warning_for_an_environment_setup_never_ran_in_points_at_setup(tmp_path, monkeypatch) -> None:
    _root_env(tmp_path, monkeypatch, None)
    warning = setup_envs.env_variables_warning({})
    assert warning is not None
    assert "neither set nor stored" in warning and "Run 'funsuite setup'" in warning and STEP in warning


HINTS = [
    ("funsuite_bgc_np.mining", "antismash_binaries_problem", "FUNSUITE_ANTISMASH_ENV"),
    ("funsuite_bgc_np.bigscape", "bigscape_runtime_problem", "FUNSUITE_BIGSCAPE_ENV"),
    ("funsuite_bgc_np.funbgcex", "funbgcex_env_hint", "FUNSUITE_FUNBGCEX_ENV"),
    ("funsuite_bgc_np.corefinder", "corefinder_env_hint", "FUNSUITE_COREFINDER_ENV"),
    ("funsuite_bgc_np.admet_ai", "admet_ai_env_hint", "FUNSUITE_ADMET_AI_ENV"),
    ("funsuite_bgc_np.chamois", "chamois_env_hint", "FUNSUITE_CHAMOIS_ENV"),
    ("funsuite_bgc_np.bgc_mac_map", "bgc_mac_map_env_hint", "FUNSUITE_BGC_MAC_MAP_ENV"),
    ("funsuite_bgc_np.setup_tools", "raichu_env_hint", "FUNSUITE_RAICHU_ENV"),
]


@pytest.mark.parametrize(("module", "function", "variable"), HINTS)
def test_a_tool_message_for_an_unset_variable_names_the_working_step(
    module: str, function: str, variable: str, tmp_path, monkeypatch
) -> None:
    """Each pre-flight message that says its variable is not set now says why and what works."""
    import importlib

    _root_env(tmp_path, monkeypatch, {variable: "/e"})
    monkeypatch.delenv(variable, raising=False)
    # Nothing of the tool on PATH, so the "not found" branch is the one measured.
    monkeypatch.setenv("PATH", str(tmp_path / "empty-bin"))
    message = getattr(importlib.import_module(module), function)()
    assert isinstance(message, str)
    assert f"{variable} is stored in this conda environment" in message, message
    assert f"'{STEP}'" in message
    assert "activate the environment again" not in message and "activate the environment " not in message


def test_a_message_whose_variable_is_set_carries_no_note(tmp_path, monkeypatch) -> None:
    from funsuite_bgc_np.funbgcex import funbgcex_env_hint

    _root_env(tmp_path, monkeypatch, {"FUNSUITE_FUNBGCEX_ENV": str(tmp_path)})
    monkeypatch.setenv("FUNSUITE_FUNBGCEX_ENV", str(tmp_path))
    hint = funbgcex_env_hint()
    assert hint.startswith("FUNSUITE_FUNBGCEX_ENV names ")
    assert "stored in this conda environment" not in hint and "conda deactivate" not in hint


def test_perl_hint_and_meme_message_name_the_working_step(tmp_path, monkeypatch) -> None:
    from funsuite_bgc_np.cassis import perl_env_hint

    _root_env(tmp_path, monkeypatch, {"FUNSUITE_CASSIS_ENV": "/c", "FUNSUITE_MEME_DIR": "/m/bin"})
    monkeypatch.delenv("FUNSUITE_CASSIS_ENV", raising=False)
    hint = perl_env_hint("FUNSUITE_CASSIS_ENV", "funsuite-cassis")
    assert "FUNSUITE_CASSIS_ENV is not set, so the perl on PATH was used" in hint
    assert "FUNSUITE_CASSIS_ENV is stored in this conda environment" in hint and f"'{STEP}'" in hint
    assert "and activate the environment again" not in hint


def test_a_preflight_failure_in_a_stale_shell_does_not_tell_the_user_to_run_setup_again(tmp_path, monkeypatch) -> None:
    """The tail of a failed pre-flight said "Please run 'funsuite setup'" even when setup had already
    run and the shell only predated it: the user re-ran setup (19/19 ready) and hit the same failure."""
    from funsuite_bgc_np.setup_tools import ensure_tool_ready

    _root_env(tmp_path, monkeypatch, {name: "/x" for name in setup_envs.managed_variables()})
    monkeypatch.setenv("PATH", str(tmp_path / "empty-bin"))
    with pytest.raises(RuntimeError) as failure:
        ensure_tool_ready("antismash")
    message = str(failure.value)
    assert "FUNSUITE_ANTISMASH_ENV is stored in this conda environment" in message
    assert "Do not run setup again" in message and f"'{STEP}'" in message
    assert "Please run 'funsuite setup'" not in message


def test_a_preflight_failure_where_setup_never_ran_still_says_to_run_setup(tmp_path, monkeypatch) -> None:
    from funsuite_bgc_np.setup_tools import ensure_tool_ready

    _root_env(tmp_path, monkeypatch, {})
    monkeypatch.setenv("PATH", str(tmp_path / "empty-bin"))
    with pytest.raises(RuntimeError) as failure:
        ensure_tool_ready("antismash")
    assert "Please run 'funsuite setup' during installation before starting the pipeline." in str(failure.value)
    assert "Do not run setup again" not in str(failure.value)
