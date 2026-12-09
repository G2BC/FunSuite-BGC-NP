"""`funsuite setup`: installation plan, the four phases, the conda environments it creates.

Everything here is mocked at the subprocess / bootstrap boundary: no environment is created,
nothing is downloaded (unit tier).
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from env_spec_testkit import script_of
from funsuite_bgc_np import setup_envs, tool_envs
from funsuite_bgc_np.bgc_annotate import default_annotator_names
from funsuite_bgc_np.defaults import HEALTH_CHECK_TIMEOUT_S
from funsuite_bgc_np.reporting import TimeLimit, ToolTimeoutError
from funsuite_bgc_np.setup_envs import REPO_ROOT, TOOL_ENVS, CondaEnvSpec
from funsuite_bgc_np.setup_tools import (
    BLOCKED,
    FAILED,
    KNOWN_TOOLS,
    NOT_READY,
    OPTIONAL,
    READY,
    SETUP_STEP_BY_TOOL,
    SETUP_STEPS,
    SetupStep,
    check_tool_health,
    explicit_only_tools,
    ensure_tools_ready_with,
    raichu_env_hint,
    required_tools_for_consolidation,
    required_tools_for_step,
    setup_all_tools,
    setup_plan,
    chemical_structure_python,
    verify_tool,
)

#: The real lookup, bound at import: tests/conftest.py redirects it for every other test.
REAL_STATE_FILE = tool_envs.conda_state_file
RULES_DIR = REPO_ROOT / "workflow" / "rules"
CONDA_RE = re.compile(r'^\s+conda:\s*\n\s+(?:rule_env_file\()?"([^"]+)"', re.MULTILINE)


@pytest.fixture(autouse=True)
def _no_pins(monkeypatch: pytest.MonkeyPatch) -> None:
    """The tests here drive the real specs through ``ensure_tool_env`` and must not depend on which pins (T450) the checkout holds for the platform of the machine
    that runs them: no spec has a pin in this module. The pin path is tested in ``tests/test_env_pins.py``, on specs written for the test."""
    monkeypatch.setattr(setup_envs, "pin_file", lambda spec: None)


def _ready(name: str) -> dict:
    return {"name": name, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}


def _not_ready(name: str, error: str) -> dict:
    return {**_ready(name), "ready": False, "errors": [error]}


# ---------------------------------------------------------------------------
# The dependency graph and the installation order
# ---------------------------------------------------------------------------


def test_every_setup_step_is_a_known_tool_with_known_dependencies() -> None:
    names = [step.tool for step in SETUP_STEPS]
    assert len(names) == len(set(names))
    for step in SETUP_STEPS:
        assert step.tool in KNOWN_TOOLS
        assert set(step.requires) | set(step.after) <= set(names), step.tool
        assert step.tool not in (*step.requires, *step.after)
        for key in (step.env, *step.helpers):
            assert key is None or key in TOOL_ENVS, (step.tool, key)
        if step.env is not None:
            assert TOOL_ENVS[step.env].carries_funsuite, f"{step.tool} is verified inside its env"
        for key in step.helpers:
            assert TOOL_ENVS[key].variable, f"helper env {key} is reached through a variable"


def test_default_plan_installs_every_tool_after_what_it_depends_on() -> None:
    plan = [step.tool for step in setup_plan()]
    # every tool but the explicit-only ones (Baktfold and its label tables: installed only when named, the user's decision of 2026-11-12)
    assert sorted(plan) == sorted(step.tool for step in SETUP_STEPS if not step.explicit_only)
    for step in SETUP_STEPS:
        if step.explicit_only:
            continue
        for dep in (*step.requires, *step.after):
            assert plan.index(dep) < plan.index(step.tool), f"{dep} must come before {step.tool}"
    # The reported case: icsbgc runs cassis.pl, so CASSIS is installed first.
    assert plan.index("cassis") < plan.index("icsbgc")
    # antiSMASH's databases (Pfam-A.hmm, KnownClusterBlast) come before their readers.
    for reader in ("mibig_blast", "bigscape", "icsbgc"):
        assert plan.index("antismash") < plan.index(reader)
    assert plan.index("bgc_mac_map") < plan.index("maspr")


#: Tools whose code is not FunSuite's: each must be installed in a dedicated environment.
THIRD_PARTY_TOOLS = (
    "antismash",
    "mibig_blast",  # DIAMOND
    "bigscape",
    "fbgm",
    "funbgcex",
    "corefinder",
    "cassis",
    "icsbgc",  # cassis.pl
    "smips",
    "interproscan",
    "starfish",
    "raichu",
    "maspr",
    "admet_ai",
    "chamois",
)


def test_every_third_party_tool_is_installed_in_a_dedicated_env() -> None:
    """Either the tool runs inside its env, or its wrapper reaches the env through a variable."""
    for tool in THIRD_PARTY_TOOLS:
        step = SETUP_STEP_BY_TOOL[tool]
        assert step.env is not None or step.helpers, f"{tool} has no dedicated environment"
    # The dedicated envs of the wrapped tools are the ones their Snakemake rules use too; the
    # wrappers reach them through a variable, so the tool is verified from the root env (T86;
    # BGC-MAC/BGC-MAP's batch driver since T85).
    for tool in (
        "antismash", "mibig_blast", "bigscape", "fbgm", "funbgcex", "corefinder", "admet_ai", "bgc_mac_map",
    ):
        step = SETUP_STEP_BY_TOOL[tool]
        # antiSMASH's default profile runs its CASSIS with the one MEME Suite (T258): the MEME env is its helper too.
        assert step.env is None and step.helpers == ((tool, "meme") if tool == "antismash" else (tool,))
        assert Path(TOOL_ENVS[tool].file).name in step.rule_envs


def test_setup_verifies_deeppk_offline_and_never_contacts_the_service() -> None:
    """T95: opt-in governs running. `funsuite setup` still installs and checks Deep-PK, but its
    step and its health check are offline (settings, cache directory, rdkit): no request is sent."""
    from funsuite_bgc_np import deeppk
    from funsuite_bgc_np.setup_tools import bootstrap_tool

    def refuse(*args, **kwargs):
        raise AssertionError("funsuite setup must not contact the Deep-PK service")

    with (
        patch.object(deeppk, "urllib_transport", refuse),
        patch("urllib.request.urlopen", refuse),
    ):
        assert bootstrap_tool("deeppk") is True
        health = check_tool_health("deeppk")
    assert health["name"] == "deeppk" and health["ready"] is True, health["errors"]
    assert "deeppk" in SETUP_STEP_BY_TOOL and "deeppk" in KNOWN_TOOLS


def test_a_selection_pulls_in_what_it_requires_but_not_what_it_only_follows() -> None:
    # icsbgc runs cassis.pl and flags flanking genes from the antiSMASH databases' Pfam-A.hmm (T309).
    assert [s.tool for s in setup_plan(["icsbgc"])] == ["antismash", "cassis", "icsbgc"]
    assert [s.tool for s in setup_plan(["bigscape"])] == ["antismash", "bigscape"]
    assert [s.tool for s in setup_plan(["maspr"])] == ["maspr"]  # `after` only orders
    assert [s.tool for s in setup_plan(["maspr", "bgc_mac_map"])] == ["bgc_mac_map", "maspr"]
    assert [s.tool for s in setup_plan(["icsbgc", "antismash"])] == ["antismash", "cassis", "icsbgc"]
    assert [s.tool for s in setup_plan(["chemical_structure"])] == ["stachelhaus_nn", "raichu", "bgc_mac_map"]
    # Deep-PK is opt-in when running (T95), but installing governs setup, never running: it stays.
    assert [s.tool for s in setup_plan(["BGC_MAP", " bioactivity_properties "])] == ["bgc_mac_map", "admet_ai", "deeppk"]
    # Chemical Classification's tools, CHAMOIS included (T51).
    assert [s.tool for s in setup_plan(["chemical_classification"])] == ["bgc_mac_map", "npclassifier", "classyfire", "chamois"]
    assert [s.tool for s in setup_plan(["chamois"])] == ["chamois"]
    with pytest.raises(ValueError, match="no-such-tool"):
        setup_plan(["no-such-tool"])


def test_a_dependency_cycle_is_refused() -> None:
    cycle = (SetupStep("a", requires=("b",)), SetupStep("b", after=("a",)))
    with (
        patch("funsuite_bgc_np.setup_tools.SETUP_STEPS", cycle),
        patch("funsuite_bgc_np.setup_tools.SETUP_STEP_BY_TOOL", {s.tool: s for s in cycle}),
        pytest.raises(RuntimeError, match="cycle"),
    ):
        setup_plan()


def test_rule_envs_are_exactly_the_envs_the_snakemake_rules_use() -> None:
    """Phase 3 pre-builds what `snakemake --use-conda` would otherwise build on its first run."""
    used = set()
    for smk in RULES_DIR.glob("*.smk"):
        for spec in CONDA_RE.findall(smk.read_text(encoding="utf-8")):
            if spec.endswith((".yaml", ".yml")):
                used.add(Path(spec).name)
    declared = {env for step in SETUP_STEPS for env in step.rule_envs}
    assert declared == used
    assert all((REPO_ROOT / "workflow" / "envs" / env).is_file() for env in declared)


def test_tool_envs_match_their_specs() -> None:
    for spec in TOOL_ENVS.values():
        data = yaml.safe_load(spec.path.read_text(encoding="utf-8"))
        assert data["name"] == spec.name, spec.file
        assert not [d for d in data["dependencies"] if isinstance(d, dict)], f"{spec.file}: no pip: section, the PyPI packages are the post-deploy script's"
        script = script_of(spec.file)
        code = script.read_text(encoding="utf-8") if script.is_file() else ""
        editable = any(" -e " in line and "pip install" in line for line in code.splitlines() if not line.lstrip().startswith("#"))
        assert editable is spec.carries_funsuite, spec.file
    # Envs reached through a variable come first: the helpers, then the dedicated envs of the
    # tools the root environment does not carry (these also carry funsuite, for their rules).
    keys = list(TOOL_ENVS)
    helpers = [k for k in keys if TOOL_ENVS[k].variable]
    assert keys[: len(helpers)] == helpers == [
        "meme",
        "maspr",
        "npclassifier",
        "paras",
        "eggnog",
        "kofamscan",
        "dbcan",
        "kcb",
        "mmseqs2",
        "hitec",
        "contp",
        "effectorp",
        "localizer",
        "funvfpred",
        "baktfold",
        "geneml",
        "tiberius",
        "vipsania",
        "helixer",
        "annevo",
        "metaeuk",
        "minimap2",
        "miniprot",
        "tsebra",
        "evm",
        "interproscan_native",
        "interproscan_signalp",
        "interproscan_deeptmhmm2",
        "deeploc2",
        "starfish_toolkit",
        "chamois",
        "antismash",
        "mibig_blast",
        "bigscape",
        "fbgm",
        "cassis",
        "smips",
        "funbgcex",
        "corefinder",
        "admet_ai",
        "bgc_mac_map",
        "raichu",
    ]
    assert TOOL_ENVS["meme"].variable_value(Path("/p")) == "/p/bin"
    assert TOOL_ENVS["maspr"].variable_value(Path("/p")) == "/p"
    # T191: NP-Classifier's helper env carries no funsuite package and is reached through its variable.
    assert TOOL_ENVS["npclassifier"].variable == "FUNSUITE_NPCLASSIFIER_ENV"
    assert TOOL_ENVS["npclassifier"].variable_value(Path("/p")) == "/p"
    assert TOOL_ENVS["npclassifier"].file == "workflow/envs/npclassifier.yaml"
    assert TOOL_ENVS["npclassifier"].carries_funsuite is False and TOOL_ENVS["npclassifier"].rosetta is False
    # T232: PARAS / PARASECT's helper env carries no funsuite package, builds natively on osx-arm64 (hmmer,
    # hmmer2 and muscle 3.8.1551 all have arm64 builds: no Rosetta) and has the post-deploy script that
    # installs the hash-checked paras 2.0.2.
    assert TOOL_ENVS["paras"].variable == "FUNSUITE_PARAS_ENV"
    assert TOOL_ENVS["paras"].variable_value(Path("/p")) == "/p"
    assert TOOL_ENVS["paras"].name == "funsuite-paras"
    assert TOOL_ENVS["paras"].file == "workflow/envs/paras.yaml"
    assert TOOL_ENVS["paras"].carries_funsuite is False and TOOL_ENVS["paras"].rosetta is False
    assert TOOL_ENVS["paras"].post_deploy == REPO_ROOT / "workflow/envs/paras.post-deploy.sh"
    # T271: eggNOG-mapper's helper env carries no funsuite package, builds natively on osx-arm64 (DIAMOND 2.1.24 has an
    # arm64 build: no Rosetta) and has the post-deploy script that installs the hash-checked v3.0.0-beta6 source archive.
    assert TOOL_ENVS["eggnog"].variable == "FUNSUITE_EGGNOG_ENV"
    assert TOOL_ENVS["eggnog"].name == "funsuite-eggnog" and TOOL_ENVS["eggnog"].file == "workflow/envs/eggnog.yaml"
    assert TOOL_ENVS["eggnog"].carries_funsuite is False and TOOL_ENVS["eggnog"].rosetta is False
    assert TOOL_ENVS["eggnog"].post_deploy == REPO_ROOT / "workflow/envs/eggnog.post-deploy.sh"
    # T492: KofamScan's helper env carries no funsuite package, builds natively on osx-arm64 (bioconda's noarch kofamscan, HMMER 3.4,
    # Ruby 3.4.8 and GNU parallel have arm64 builds: no Rosetta) and has no post-deploy script.
    assert TOOL_ENVS["kofamscan"].variable == "FUNSUITE_KOFAMSCAN_ENV"
    assert TOOL_ENVS["kofamscan"].name == "funsuite-kofamscan" and TOOL_ENVS["kofamscan"].file == "workflow/envs/kofamscan.yaml"
    assert TOOL_ENVS["kofamscan"].carries_funsuite is False and TOOL_ENVS["kofamscan"].rosetta is False
    assert TOOL_ENVS["kofamscan"].post_deploy is None
    # T272: run_dbcan's helper env carries no funsuite package, builds natively on osx-arm64 (bioconda's noarch dbcan,
    # DIAMOND 2.2.6 and pyhmmer 0.11.0 have arm64 builds: no Rosetta) and has no post-deploy script.
    assert TOOL_ENVS["dbcan"].variable == "FUNSUITE_DBCAN_ENV"
    assert TOOL_ENVS["dbcan"].name == "funsuite-dbcan" and TOOL_ENVS["dbcan"].file == "workflow/envs/dbcan.yaml"
    assert TOOL_ENVS["dbcan"].carries_funsuite is False and TOOL_ENVS["dbcan"].rosetta is False
    assert TOOL_ENVS["dbcan"].post_deploy is None
    # T278: MMseqs2's helper env carries no funsuite package and builds natively on osx-arm64 (bioconda's mmseqs2
    # 18.8cc5c has an arm64 build: no Rosetta), with no post-deploy script.
    assert TOOL_ENVS["mmseqs2"].variable == "FUNSUITE_MMSEQS2_ENV"
    assert TOOL_ENVS["mmseqs2"].name == "funsuite-mmseqs2" and TOOL_ENVS["mmseqs2"].file == "workflow/envs/mmseqs2.yaml"
    assert TOOL_ENVS["mmseqs2"].carries_funsuite is False and TOOL_ENVS["mmseqs2"].rosetta is False
    assert TOOL_ENVS["mmseqs2"].post_deploy is None
    # T293: the runtime of the user's own DeepLoc 2.1 copy, a licensed helper env without the funsuite package.
    assert TOOL_ENVS["deeploc2"].variable == "FUNSUITE_DEEPLOC2_ENV"
    assert TOOL_ENVS["deeploc2"].name == "funsuite-deeploc2" and TOOL_ENVS["deeploc2"].licensed
    assert TOOL_ENVS["deeploc2"].carries_funsuite is False and TOOL_ENVS["deeploc2"].rosetta is False
    assert TOOL_ENVS["deeploc2"].post_deploy == REPO_ROOT / "workflow/envs/deeploc2.post-deploy.sh"  # fair-esm, pinned and hash-checked
    assert TOOL_ENVS["antismash"].variable == "FUNSUITE_ANTISMASH_ENV"
    assert TOOL_ENVS["antismash"].variable_value(Path("/p")) == "/p"
    assert TOOL_ENVS["antismash"].file == "workflow/envs/antismash.yaml"
    assert all(TOOL_ENVS[k].carries_funsuite for k in ("antismash", "mibig_blast", "bigscape", "fbgm"))
    # The two perl stacks (cassis.pl >= 5.30, smips.pl < 5.24) are launched from any env.
    assert TOOL_ENVS["cassis"].variable == "FUNSUITE_CASSIS_ENV"
    assert TOOL_ENVS["smips"].variable == "FUNSUITE_SMIPS_ENV"
    assert TOOL_ENVS["smips"].variable_value(Path("/p")) == "/p"
    assert TOOL_ENVS["cassis"].carries_funsuite and TOOL_ENVS["smips"].carries_funsuite
    assert TOOL_ENVS["cassis"].post_deploy == REPO_ROOT / "workflow/envs/cassis.post-deploy.sh"
    assert TOOL_ENVS["meme"].post_deploy is None
    # The three tools whose wrappers already ran a subprocess (T86): prefix variables.
    assert TOOL_ENVS["funbgcex"].variable == "FUNSUITE_FUNBGCEX_ENV"
    assert TOOL_ENVS["corefinder"].variable == "FUNSUITE_COREFINDER_ENV"
    assert TOOL_ENVS["admet_ai"].variable == "FUNSUITE_ADMET_AI_ENV"
    assert TOOL_ENVS["admet_ai"].variable_value(Path("/p")) == "/p"
    assert all(TOOL_ENVS[k].carries_funsuite for k in ("funbgcex", "corefinder", "admet_ai"))
    # BGC-MAC/BGC-MAP (T85): Chemical Structure and Chemical Classification run its batch driver with this env's interpreter.
    assert TOOL_ENVS["bgc_mac_map"].variable == "FUNSUITE_BGC_MAC_MAP_ENV"
    assert TOOL_ENVS["bgc_mac_map"].variable_value(Path("/p")) == "/p"
    assert TOOL_ENVS["bgc_mac_map"].name == "funsuite-bgc-mac-map"
    assert TOOL_ENVS["bgc_mac_map"].carries_funsuite
    # RAIChU runs inside its env; the web runner reaches it through a variable for Chemical Structure (T87).
    assert TOOL_ENVS["raichu"].variable == "FUNSUITE_RAICHU_ENV"
    # CHAMOIS (T51): a helper env without the funsuite package (FunSuite never imports chamois),
    # reached through its prefix from any funsuite environment.
    assert TOOL_ENVS["chamois"].variable == "FUNSUITE_CHAMOIS_ENV"
    assert TOOL_ENVS["chamois"].variable_value(Path("/p")) == "/p"
    assert TOOL_ENVS["chamois"].name == "funsuite-chamois"
    assert not TOOL_ENVS["chamois"].carries_funsuite
    chamois_step = SETUP_STEP_BY_TOOL["chamois"]
    assert chamois_step.env is None and chamois_step.helpers == ("chamois",)
    assert chamois_step.rule_envs == ("bgc_mac_map.yaml",)
    assert TOOL_ENVS["raichu"].variable_value(Path("/p")) == "/p"
    assert SETUP_STEP_BY_TOOL["raichu"].env == "raichu"


# ---------------------------------------------------------------------------
# setup_all_tools: phases, failures, check-only
# ---------------------------------------------------------------------------


@pytest.fixture
def phases(monkeypatch: pytest.MonkeyPatch):
    """Every phase boundary mocked; ``calls`` records what ran, in order."""
    for spec in TOOL_ENVS.values():
        if spec.variable:
            monkeypatch.delenv(spec.variable, raising=False)
    calls: list[tuple[str, str]] = []
    mocks = MagicMock()
    mocks.ensure_tool_env.side_effect = lambda spec, reporter=None: (
        calls.append(("env", spec.key)) or Path(f"/envs/{spec.name}")
    )
    mocks.bootstrap_tool.side_effect = lambda tool, reporter=None, force=False, **kwargs: calls.append(("install", tool))
    mocks.prebuild_snakemake_env.side_effect = lambda env_file, reporter=None: calls.append(
        ("rule_env", env_file)
    )
    mocks.verify_tool.side_effect = lambda step, env_problems=None: (
        calls.append(("verify", step.tool)) or _ready(step.tool)
    )
    mocks.find_env_prefix.return_value = None  # no managed env yet
    # How InterProScan is installed depends on the host (native on Linux x86_64, containers elsewhere: T656): these tests are about the phases, so the
    # container route is fixed; the native route has its own test.
    mocks.resolve_install_engine.return_value = ("container", "docker")
    with (
        patch("funsuite_bgc_np.setup_tools.resolve_install_engine", mocks.resolve_install_engine),
        patch("funsuite_bgc_np.setup_tools.ensure_tool_env", mocks.ensure_tool_env),
        patch("funsuite_bgc_np.setup_tools.find_env_prefix", mocks.find_env_prefix),
        patch("funsuite_bgc_np.setup_tools._store_helper_variables", mocks.store),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool", mocks.bootstrap_tool),
        patch("funsuite_bgc_np.setup_tools.prebuild_snakemake_env", mocks.prebuild_snakemake_env),
        patch("funsuite_bgc_np.setup_tools.verify_tool", mocks.verify_tool),
    ):
        yield calls, mocks


def test_install_runs_envs_then_assets_then_rule_envs_then_verification(phases) -> None:
    calls, mocks = phases
    report = setup_all_tools(licensed=["none"])
    assert report.ok
    kinds = [kind for kind, _ in calls]
    assert kinds == sorted(kinds, key=["env", "install", "rule_env", "verify"].index)
    # The licensed tools (T293) are not chosen (`--licensed none`, T668): "not chosen at setup",
    # skipped in every phase, their environment included.
    plan = [step.tool for step in setup_plan() if not step.licensed]
    assert {t for t, o in report.outcomes.items() if o.state == OPTIONAL} == {"signalp6", "phobius", "deeploc2", "targetp"}
    assert [t for k, t in calls if k == "install"] == plan
    assert [t for k, t in calls if k == "verify"] == plan
    left_out_envs = {key for step in SETUP_STEPS if step.explicit_only for key in (step.env, *step.helpers) if key}
    assert [t for k, t in calls if k == "env"] == [
        k for k, spec in TOOL_ENVS.items() if not spec.licensed and not spec.native_only and k not in left_out_envs
    ]
    rule_envs = [t for k, t in calls if k == "rule_env"]
    assert len(rule_envs) == len(set(rule_envs)) == len({e for s in SETUP_STEPS for e in s.rule_envs})
    stored = mocks.store.call_args.args[0]
    assert stored == {
        "FUNSUITE_MEME_DIR": "/envs/funsuite-meme/bin",
        "FUNSUITE_LOCALIZER_ENV": "/envs/funsuite-localizer",
        "FUNSUITE_MASPR_ENV": "/envs/funsuite-maspr",
        "FUNSUITE_NPCLASSIFIER_ENV": "/envs/funsuite-npclassifier",
        "FUNSUITE_PARAS_ENV": "/envs/funsuite-paras",
        "FUNSUITE_EGGNOG_ENV": "/envs/funsuite-eggnog",
        "FUNSUITE_KOFAMSCAN_ENV": "/envs/funsuite-kofamscan",
        "FUNSUITE_DBCAN_ENV": "/envs/funsuite-dbcan",
        "FUNSUITE_KCB_ENV": "/envs/funsuite-kcb",
        "FUNSUITE_MMSEQS2_ENV": "/envs/funsuite-mmseqs2",
        "FUNSUITE_HITEC_ENV": "/envs/funsuite-hitec",
        "FUNSUITE_CONTP_ENV": "/envs/funsuite-contp",
        "FUNSUITE_EFFECTORP_ENV": "/envs/funsuite-effectorp",
        "FUNSUITE_FUNVFPRED_ENV": "/envs/funsuite-funvfpred",
        "FUNSUITE_GENEML_ENV": "/envs/funsuite-geneml",
        "FUNSUITE_TIBERIUS_ENV": "/envs/funsuite-tiberius",
        "FUNSUITE_VIPSANIA_ENV": "/envs/funsuite-vipsania",
        "FUNSUITE_HELIXER_ENV": "/envs/funsuite-helixer",
        "FUNSUITE_ANNEVO_ENV": "/envs/funsuite-annevo",
        "FUNSUITE_METAEUK_ENV": "/envs/funsuite-metaeuk",
        "FUNSUITE_MINIMAP2_ENV": "/envs/funsuite-minimap2",
        "FUNSUITE_MINIPROT_ENV": "/envs/funsuite-miniprot",
        "FUNSUITE_TSEBRA_ENV": "/envs/funsuite-tsebra",
        "FUNSUITE_EVM_ENV": "/envs/funsuite-evm",
        "FUNSUITE_STARFISH_ENV": "/envs/funsuite-starfish-toolkit",
        "FUNSUITE_CHAMOIS_ENV": "/envs/funsuite-chamois",
        "FUNSUITE_ANTISMASH_ENV": "/envs/funsuite-antismash",
        "FUNSUITE_MIBIG_BLAST_ENV": "/envs/funsuite-mibig-blast",
        "FUNSUITE_BIGSCAPE_ENV": "/envs/funsuite-bigscape",
        "FUNSUITE_FBGM_ENV": "/envs/funsuite-fbgm",
        "FUNSUITE_CASSIS_ENV": "/envs/funsuite-cassis",
        "FUNSUITE_SMIPS_ENV": "/envs/funsuite-smips",
        "FUNSUITE_FUNBGCEX_ENV": "/envs/funsuite-funbgcex",
        "FUNSUITE_COREFINDER_ENV": "/envs/funsuite-corefinder",
        "FUNSUITE_ADMET_AI_ENV": "/envs/funsuite-admet-ai",
        "FUNSUITE_BGC_MAC_MAP_ENV": "/envs/funsuite-bgc-mac-map",
        "FUNSUITE_RAICHU_ENV": "/envs/funsuite-raichu",
    }


def test_a_subset_creates_only_its_envs_and_rule_envs(phases) -> None:
    calls, _ = phases
    assert setup_all_tools(tools=["icsbgc"]).ok
    # icsbgc requires cassis (cassis.pl) and antismash (the Pfam-A.hmm of its databases, T309); nothing else.
    assert [t for k, t in calls if k == "env"] == ["meme", "antismash", "cassis", "icsbgc"]
    assert [t for k, t in calls if k == "install"] == ["antismash", "cassis", "icsbgc"]
    assert [t for k, t in calls if k == "rule_env"] == ["antismash.yaml", "cassis.yaml", "icsbgc.yaml"]


def test_a_native_interproscan_install_creates_its_environments_and_a_container_one_does_not(phases, monkeypatch: pytest.MonkeyPatch) -> None:
    """T656: the member tools of InterProScan without containers are conda environments, created by phase 1 only for a native install
    (`CondaEnvSpec.native_only`); SignalP's runtime only when the user's SignalP copy is installed; DeepTMHMM2's (T657) always, it is no licensed tool."""
    calls, mocks = phases
    mocks.resolve_install_engine.return_value = ("native", None)
    assert setup_all_tools(tools=["interproscan"], interproscan_engine="native").ok
    assert [t for k, t in calls if k == "env"] == ["interproscan_native", "interproscan_deeptmhmm2", "smips"]
    assert [t for k, t in calls if k == "install"] == ["interproscan"]
    assert mocks.store.call_args.args[0] == {
        "FUNSUITE_INTERPROSCAN_NATIVE_ENV": "/envs/funsuite-interproscan-native",
        "FUNSUITE_INTERPROSCAN_DEEPTMHMM2_ENV": "/envs/funsuite-interproscan-deeptmhmm2",
        "FUNSUITE_SMIPS_ENV": "/envs/funsuite-smips",
    }
    assert mocks.bootstrap_tool.call_args.kwargs["interproscan_engine"] == "native"
    # the copy of SignalP 6 is installed: its runtime is created too (phase 1 exports the variables it stores: a second setup starts from a new shell)
    calls.clear()
    for spec in TOOL_ENVS.values():
        monkeypatch.delenv(spec.variable or "FUNSUITE_UNUSED", raising=False)
    with patch("funsuite_bgc_np.setup_tools.licensed_member_settings", return_value={"SignalP-Euk": {}}):
        assert setup_all_tools(tools=["interproscan"]).ok
    assert [t for k, t in calls if k == "env"] == ["interproscan_native", "interproscan_signalp", "interproscan_deeptmhmm2", "smips"]
    # a container install creates neither
    calls.clear()
    for spec in TOOL_ENVS.values():
        monkeypatch.delenv(spec.variable or "FUNSUITE_UNUSED", raising=False)
    mocks.resolve_install_engine.return_value = ("container", "docker")
    assert setup_all_tools(tools=["interproscan"], interproscan_engine="docker").ok
    assert [t for k, t in calls if k == "env"] == ["smips"]


def test_the_interproscan_engine_is_refused_where_it_does_not_apply(phases) -> None:
    calls, mocks = phases
    with pytest.raises(ValueError, match="cannot be combined with --check-only"):
        setup_all_tools(tools=["interproscan"], check_only=True, interproscan_engine="native")
    with pytest.raises(ValueError, match="belongs to the 'interproscan' tool"):
        setup_all_tools(tools=["icsbgc"], interproscan_engine="native")
    # native on a host that cannot run it is refused before anything is installed (the real resolver, macOS)
    mocks.resolve_install_engine.side_effect = ValueError("--interproscan-engine native: InterProScan runs without containers on Linux x86_64 only")
    with pytest.raises(ValueError, match="Linux x86_64 only"):
        setup_all_tools(tools=["interproscan"], interproscan_engine="native")
    assert calls == []


def test_cli_setup_takes_the_interproscan_engine_and_a_value_error_is_a_usage_error(monkeypatch: pytest.MonkeyPatch, capsys, tmp_path: Path) -> None:
    from funsuite_bgc_np import cli

    seen: dict = {}

    def fake_setup(**kwargs):
        seen.update(kwargs)
        raise ValueError("--interproscan-engine native: nothing here")

    monkeypatch.setattr(cli, "setup_all_tools", fake_setup)
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["setup", "--tools", "interproscan", "--interproscan-engine", "native", "--log-dir", str(tmp_path / "a")])
    assert exit_info.value.code == 2 and seen["interproscan_engine"] == "native" and "nothing here" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main(["setup", "--interproscan-engine", "lxc", "--log-dir", str(tmp_path / "b")])
    assert cli.build_parser().parse_args(["setup"]).interproscan_engine is None


def test_npclassifier_creates_its_helper_env_and_stores_its_variable(phases) -> None:
    """T191: `funsuite setup --tools npclassifier` builds funsuite-npclassifier (no Rosetta, no funsuite
    package), installs the clone and the models, pre-builds the Chemical Classification rule env and stores the variable."""
    calls, mocks = phases
    assert setup_all_tools(tools=["npclassifier"]).ok
    assert [t for k, t in calls if k == "env"] == ["npclassifier"]
    assert [t for k, t in calls if k == "install"] == ["npclassifier"]
    assert [t for k, t in calls if k == "rule_env"] == ["bgc_mac_map.yaml"]
    assert mocks.store.call_args.args[0] == {"FUNSUITE_NPCLASSIFIER_ENV": "/envs/funsuite-npclassifier"}


def test_paras_creates_its_helper_env_and_stores_its_variable(phases) -> None:
    """T232: `funsuite setup --tools paras` builds funsuite-paras (no Rosetta, no funsuite package), installs
    the four models and stores the variable; since T243 the Chemical Structure rule runs it when `chemical_structure.paras.enabled` is true, so
    the rule's environment (raichu.yaml) is built too, as MASPR's is."""
    calls, mocks = phases
    assert setup_all_tools(tools=["paras"]).ok
    assert [t for k, t in calls if k == "env"] == ["paras"]
    assert [t for k, t in calls if k == "install"] == ["paras"]
    assert [t for k, t in calls if k == "rule_env"] == ["raichu.yaml"]
    assert mocks.store.call_args.args[0] == {"FUNSUITE_PARAS_ENV": "/envs/funsuite-paras"}
    step = SETUP_STEP_BY_TOOL["paras"]
    assert step.requires == () and step.after == () and step.env is None and step.helpers == ("paras",)
    assert step.rule_envs == ("raichu.yaml",)


def test_eggnog_creates_its_helper_env_and_stores_its_variable(phases) -> None:
    """T271: `funsuite setup --tools eggnog` builds funsuite-eggnog (no Rosetta, no funsuite package), downloads the
    eggNOG 7 data and stores the variable; the bgc_annotate rule runs in the root environment, so no rule env is built."""
    calls, mocks = phases
    assert setup_all_tools(tools=["eggnog"]).ok
    assert [t for k, t in calls if k == "env"] == ["eggnog"]
    assert [t for k, t in calls if k == "install"] == ["eggnog"]
    assert [t for k, t in calls if k == "rule_env"] == []
    assert mocks.store.call_args.args[0] == {"FUNSUITE_EGGNOG_ENV": "/envs/funsuite-eggnog"}
    step = SETUP_STEP_BY_TOOL["eggnog"]
    assert step.requires == () and step.after == () and step.env is None and step.helpers == ("eggnog",)


def test_kofamscan_creates_its_helper_env_and_stores_its_variable(phases) -> None:
    """T492: `funsuite setup --tools kofamscan` builds funsuite-kofamscan (no Rosetta, no funsuite package), downloads and unpacks
    the pinned KOfam release and stores the variable; the bgc_annotate rule runs in the root environment, so no rule env is
    built."""
    calls, mocks = phases
    assert setup_all_tools(tools=["kofamscan"]).ok
    assert [t for k, t in calls if k == "env"] == ["kofamscan"]
    assert [t for k, t in calls if k == "install"] == ["kofamscan"]
    assert [t for k, t in calls if k == "rule_env"] == []
    assert mocks.store.call_args.args[0] == {"FUNSUITE_KOFAMSCAN_ENV": "/envs/funsuite-kofamscan"}
    step = SETUP_STEP_BY_TOOL["kofamscan"]
    assert step.requires == () and step.after == () and step.env is None and step.helpers == ("kofamscan",)


def test_dbcan_creates_its_helper_env_and_stores_its_variable(phases) -> None:
    """T272: `funsuite setup --tools dbcan` builds funsuite-dbcan (no Rosetta, no funsuite package), downloads the dbCAN
    databases with upstream's own command and stores the variable; the bgc_annotate rule runs in the root environment, so
    no rule env is built."""
    calls, mocks = phases
    assert setup_all_tools(tools=["dbcan"]).ok
    assert [t for k, t in calls if k == "env"] == ["dbcan"]
    assert [t for k, t in calls if k == "install"] == ["dbcan"]
    assert [t for k, t in calls if k == "rule_env"] == []
    assert mocks.store.call_args.args[0] == {"FUNSUITE_DBCAN_ENV": "/envs/funsuite-dbcan"}
    step = SETUP_STEP_BY_TOOL["dbcan"]
    assert step.requires == () and step.after == () and step.env is None and step.helpers == ("dbcan",)


def test_bigscape_creates_its_own_env_and_the_antismash_env_it_requires(phases) -> None:
    calls, mocks = phases
    assert setup_all_tools(tools=["bigscape"]).ok
    # antiSMASH's helpers include the MEME env its CASSIS runs (T258), created with it.
    assert sorted(t for k, t in calls if k == "env") == ["antismash", "bigscape", "meme"]
    assert [t for k, t in calls if k == "install"] == ["antismash", "bigscape"]
    stored = mocks.store.call_args.args[0]
    assert stored["FUNSUITE_ANTISMASH_ENV"] == "/envs/funsuite-antismash"
    assert stored["FUNSUITE_BIGSCAPE_ENV"] == "/envs/funsuite-bigscape"
    assert set(stored) == {"FUNSUITE_ANTISMASH_ENV", "FUNSUITE_BIGSCAPE_ENV", "FUNSUITE_MEME_DIR"}


def test_check_only_installs_nothing_and_verifies_every_tool(phases, capsys) -> None:
    calls, _ = phases
    report = setup_all_tools(check_only=True)
    assert report.ok
    assert {kind for kind, _ in calls} == {"verify"}
    assert "Pre-flight audit passed" in capsys.readouterr().out


class TestExplicitOnlyTools:
    """Baktfold (17 GB, run only by the opt-in structure_search annotator of BGC Annotate, T287 split (b)) and the label tables read from its hits (T786) are installed and audited only when named
    (the user, 2026-11-12, and again with the annotator); a run that asks for the annotator verifies both."""

    LEFT_OUT = ["baktfold", "baktfold_labels"]

    def test_baktfold_and_its_label_tables_are_the_tools_a_plain_setup_leaves_out(self) -> None:
        assert explicit_only_tools() == self.LEFT_OUT
        assert [s.tool for s in SETUP_STEPS if s.explicit_only] == self.LEFT_OUT
        for name in self.LEFT_OUT:
            assert name not in [s.tool for s in setup_plan()] and name not in [s.tool for s in setup_plan(None)]

    def test_naming_it_plans_it_with_what_it_requires_and_its_helper_env(self) -> None:
        assert [s.tool for s in setup_plan(["baktfold"])] == ["baktfold"]
        assert sorted(s.tool for s in setup_plan(["BAKTFOLD", "taxdump"])) == ["baktfold", "taxdump"]
        assert SETUP_STEP_BY_TOOL["baktfold"].requires == () and SETUP_STEP_BY_TOOL["baktfold"].after == ()
        # the label tables read baktfold.db, so naming them plans Baktfold first and nothing else; they have no environment of their own
        assert [s.tool for s in setup_plan(["baktfold_labels"])] == ["baktfold", "baktfold_labels"]
        assert SETUP_STEP_BY_TOOL["baktfold_labels"].requires == ("baktfold",) and SETUP_STEP_BY_TOOL["baktfold_labels"].helpers == ()

    def test_no_default_tool_needs_it(self) -> None:
        explicit = set(explicit_only_tools())
        for step in SETUP_STEPS:
            if not step.explicit_only:
                assert not explicit & {*step.requires, *step.after}, step.tool
        # a tool another named tool requires is still planned, so a requirement on an explicit-only tool would bring it in: none exists
        for name in ("chemical_structure", "chemical_classification", "bioactivity_properties"):
            assert not explicit & {s.tool for s in setup_plan([name])}

    def test_a_pipeline_step_lists_it_in_its_pre_flight_only_when_the_structure_search_is_asked_for(self) -> None:
        # the five steps and opt-in Gene Prediction, every option on and the default annotators (BGC Mining's tools are required_tools_for_consolidation)
        for step_id in ("gene_prediction", "bgc_annotate", "chemical_structure", "chemical_classification", "bioactivity_properties"):
            for options in ({}, {"bgc_mac": True, "chamois": True, "deeppk": True, "paras": True, "host_models": True}):
                for name in self.LEFT_OUT:
                    assert name not in required_tools_for_step(step_id, **options), (step_id, name)
        for name in self.LEFT_OUT:
            assert name not in required_tools_for_consolidation()
        # BGC Annotate lists both, and nothing else of the setup's explicit-only tools, when the opt-in annotator is in the run (on every path: the CLI, the web job and the Snakemake gate call this function)
        asked = required_tools_for_step("bgc_annotate", annotators=["structure_search"])
        assert asked == self.LEFT_OUT
        with_defaults = required_tools_for_step("bgc_annotate", annotators=[*default_annotator_names(), "structure_search"])
        assert [name for name in with_defaults if name in self.LEFT_OUT] == self.LEFT_OUT

    def test_a_plain_setup_installs_and_audits_nothing_of_it_and_says_so(self, phases, capsys) -> None:
        calls, mocks = phases
        assert setup_all_tools(licensed=["none"]).ok
        out = capsys.readouterr().out
        assert not set(self.LEFT_OUT) & {t for _, t in calls} and "baktfold" not in {k for k, _ in calls if k == "env"}
        assert "FUNSUITE_BAKTFOLD_ENV" not in mocks.store.call_args.args[0]
        assert (
            "Left out unless named, skipped: baktfold, baktfold_labels (not installed by a plain run; 'funsuite setup --tools baktfold,baktfold_labels' installs them)" in out
        )

    def test_a_plain_check_only_does_not_audit_it_and_says_so(self, phases, capsys) -> None:
        calls, _ = phases
        assert setup_all_tools(check_only=True).ok
        out = capsys.readouterr().out
        assert not set(self.LEFT_OUT) & {t for _, t in calls}
        assert (
            "Left out unless named, skipped: baktfold, baktfold_labels (not audited by a plain run; 'funsuite setup --tools baktfold,baktfold_labels' audits them)" in out
        )

    def test_naming_it_installs_its_env_and_assets_and_prints_no_line(self, phases, capsys) -> None:
        calls, mocks = phases
        assert setup_all_tools(tools=["baktfold"]).ok
        assert [t for k, t in calls if k == "env"] == ["baktfold"] and [t for k, t in calls if k == "install"] == ["baktfold"]
        assert [t for k, t in calls if k == "rule_env"] == []
        assert mocks.store.call_args.args[0] == {"FUNSUITE_BAKTFOLD_ENV": "/envs/funsuite-baktfold"}
        assert "Left out unless named" not in capsys.readouterr().out
        calls.clear()
        assert setup_all_tools(tools=["baktfold"], check_only=True).ok
        assert [t for _, t in calls] == ["baktfold"]

    def test_naming_the_label_tables_installs_baktfold_first_and_audits_both(self, phases, capsys) -> None:
        calls, mocks = phases
        assert setup_all_tools(tools=["baktfold_labels"]).ok
        assert [t for k, t in calls if k == "install"] == ["baktfold", "baktfold_labels"]
        assert [t for k, t in calls if k == "env"] == ["baktfold"]  # the label tables have no environment
        assert [t for k, t in calls if k == "verify"] == ["baktfold", "baktfold_labels"]
        assert "Left out unless named" not in capsys.readouterr().out
        calls.clear()
        assert setup_all_tools(tools=["baktfold_labels"], check_only=True).ok
        assert [t for _, t in calls] == ["baktfold", "baktfold_labels"]

    def test_another_named_tool_does_not_mention_it(self, phases, capsys) -> None:
        assert setup_all_tools(tools=["eggnog"]).ok
        assert "Left out unless named" not in capsys.readouterr().out


def test_a_ready_tool_prints_the_program_versions_its_check_verified(capsys) -> None:
    """T257: `funsuite setup --check-only --tools cassis` says which MEME Suite it verified."""
    from funsuite_bgc_np.setup_tools import _print_health

    meme = {"meme": "4.11.2", "fimo": "4.11.2"}
    _print_health(SETUP_STEP_BY_TOOL["cassis"], {"ready": True, "versions": meme})
    _print_health(SETUP_STEP_BY_TOOL["icsbgc"], {"ready": True, "environment": "funsuite-icsbgc", "versions": meme})
    _print_health(SETUP_STEP_BY_TOOL["smips"], {"ready": True})
    assert capsys.readouterr().out.splitlines() == [
        "  ✓ cassis: ready (meme 4.11.2, fimo 4.11.2)",
        "  ✓ icsbgc: ready (meme 4.11.2, fimo 4.11.2) (checked in conda env 'funsuite-icsbgc')",
        "  ✓ smips: ready",
    ]


def _stored_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stored: dict[str, str]) -> None:
    """This interpreter is the conda env 'funsuite-bgc-np', whose state file holds ``stored``."""
    monkeypatch.setattr(tool_envs, "conda_state_file", REAL_STATE_FILE)
    prefix = tmp_path / "funsuite-bgc-np"
    (prefix / "conda-meta").mkdir(parents=True)
    (prefix / "conda-meta" / "state").write_text(json.dumps({"env_vars": stored}), encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(prefix))


@pytest.mark.parametrize("check_only", [True, False])
def test_the_end_of_a_run_gives_the_step_that_works_when_the_shell_lacks_the_stored_variables(
    phases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys, check_only: bool
) -> None:
    """Setup and --check-only verify each tool inside its own activated environment, so they pass
    while a web server started from THIS shell would report every tool as missing; the run says so
    last, with `conda deactivate && conda activate` (a second plain `conda activate` does nothing)."""
    _stored_state(tmp_path, monkeypatch, {"FUNSUITE_ANTISMASH_ENV": "/a", "FUNSUITE_CASSIS_ENV": "/c", "PATH_X": "y"})
    assert setup_all_tools(check_only=check_only, licensed=None if check_only else ["none"]).ok
    out = capsys.readouterr().out
    tail = out[out.rindex("ACTION NEEDED") :]
    assert "lacks 2 variable(s) stored in conda env 'funsuite-bgc-np' (FUNSUITE_ANTISMASH_ENV, FUNSUITE_CASSIS_ENV)" in tail
    assert "    conda deactivate && conda activate funsuite-bgc-np" in tail
    assert "'conda activate funsuite-bgc-np' in a shell where it is already active changes nothing" in tail
    assert tail.rstrip().endswith("even where the checks above say ready.")
    # Nothing of it once the shell has the variables.
    monkeypatch.setenv("FUNSUITE_ANTISMASH_ENV", "/a")
    monkeypatch.setenv("FUNSUITE_CASSIS_ENV", "/c")
    assert setup_all_tools(check_only=True).ok
    assert "ACTION NEEDED" not in capsys.readouterr().out


def test_no_action_is_asked_when_nothing_was_stored_in_this_environment(
    phases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    _stored_state(tmp_path, monkeypatch, {})
    assert setup_all_tools(check_only=True).ok
    assert "ACTION NEEDED" not in capsys.readouterr().out


def test_skip_snakemake_envs_builds_no_rule_env(phases, capsys) -> None:
    calls, _ = phases
    assert setup_all_tools(licensed=["none"], snakemake_envs=False).ok
    assert "rule_env" not in {kind for kind, _ in calls}
    assert "--skip-snakemake-envs" in capsys.readouterr().out


def test_a_failed_install_blocks_the_tools_that_require_it_and_the_rest_goes_on(phases, capsys) -> None:
    calls, mocks = phases

    def install(tool: str, reporter=None) -> None:
        calls.append(("install", tool))
        if tool == "cassis":
            raise RuntimeError("CASSIS: 'git clone' failed: network down")

    mocks.bootstrap_tool.side_effect = install
    report = setup_all_tools(licensed=["none"])
    assert not report.ok
    assert report.outcomes["cassis"].state == FAILED
    assert "network down" in report.outcomes["cassis"].errors[0]
    assert report.outcomes["icsbgc"].state == BLOCKED
    assert "requires cassis" in report.outcomes["icsbgc"].errors[0]
    installed = [t for k, t in calls if k == "install"]
    assert "icsbgc" not in installed and "smips" in installed and "admet_ai" in installed
    verified = [t for k, t in calls if k == "verify"]
    assert "cassis" not in verified and "icsbgc" not in verified
    out = capsys.readouterr().out
    assert "cassis (installation failed)" in out and "icsbgc (blocked)" in out
    assert "Installation incomplete" in out


def test_an_env_that_cannot_be_created_makes_its_tools_not_ready(phases, capsys) -> None:
    calls, mocks = phases

    def env(spec: CondaEnvSpec, reporter=None) -> Path:
        calls.append(("env", spec.key))
        if spec.key == "meme":
            raise RuntimeError("meme =4.11.2 does not exist")
        return Path(f"/envs/{spec.name}")

    mocks.ensure_tool_env.side_effect = env
    mocks.verify_tool.side_effect = verify_tool  # the real routing, reasons from env_problems
    with (
        patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=_ready),
        patch("funsuite_bgc_np.setup_tools.check_tool_health_in_env", side_effect=lambda t, s: _ready(t)),
    ):
        report = setup_all_tools(licensed=["none"])
    assert "meme" in report.env_problems
    for tool in ("cassis", "icsbgc"):
        assert report.outcomes[tool].state == NOT_READY
        assert "funsuite-meme" in report.outcomes[tool].errors[0]
    assert report.outcomes["smips"].state == READY
    assert "FUNSUITE_MEME_DIR" not in mocks.store.call_args.args[0]


def test_a_helper_variable_already_set_is_used_instead_of_creating_its_env(phases, monkeypatch) -> None:
    calls, mocks = phases
    monkeypatch.setenv("FUNSUITE_MEME_DIR", "/opt/meme-4.11.2/bin")
    assert setup_all_tools(tools=["cassis"]).ok
    assert [t for k, t in calls if k == "env"] == ["cassis"]
    assert mocks.store.call_args.args[0] == {
        "FUNSUITE_MEME_DIR": "/opt/meme-4.11.2/bin",
        "FUNSUITE_CASSIS_ENV": "/envs/funsuite-cassis",
    }


def test_a_helper_variable_stored_by_an_earlier_setup_does_not_skip_its_env(phases, monkeypatch) -> None:
    """A rerun checks (and rebuilds if needed) the managed env its own variable names."""
    calls, mocks = phases
    monkeypatch.setenv("FUNSUITE_ANTISMASH_ENV", "/envs/funsuite-antismash")
    monkeypatch.setenv("FUNSUITE_MEME_DIR", "/envs/funsuite-meme/bin")
    mocks.find_env_prefix.side_effect = lambda spec: Path(f"/envs/{spec.name}")
    assert setup_all_tools(tools=["antismash", "cassis"]).ok
    assert [t for k, t in calls if k == "env"] == ["meme", "antismash", "cassis"]


def test_a_helper_variable_naming_a_removed_managed_env_creates_it_again(phases, monkeypatch, tmp_path, capsys) -> None:
    """A rebuild whose post-deploy script fails removes the env and keeps the variable an earlier run stored: the next run builds it again."""
    calls, mocks = phases
    envs = tmp_path / "miniforge3" / "envs"
    monkeypatch.setenv("FUNSUITE_ANTISMASH_ENV", str(envs / "funsuite-antismash"))
    monkeypatch.setenv("FUNSUITE_MEME_DIR", str(envs / "funsuite-meme" / "bin"))
    (envs / "funsuite-meme").mkdir(parents=True)  # a directory left behind, with no conda-meta: no environment
    assert setup_all_tools(tools=["antismash", "cassis"]).ok
    assert [t for k, t in calls if k == "env"] == ["meme", "antismash", "cassis"]
    assert "is set: used as" not in capsys.readouterr().out


def test_a_helper_variable_naming_an_existing_env_of_the_users_own_is_still_used(phases, monkeypatch, tmp_path) -> None:
    """Only a missing environment under the managed name is created again: an existing one elsewhere is the user's choice."""
    calls, _ = phases
    own = tmp_path / "miniforge3" / "envs" / "funsuite-meme"
    (own / "conda-meta").mkdir(parents=True)
    monkeypatch.setenv("FUNSUITE_MEME_DIR", str(own / "bin"))
    assert setup_all_tools(tools=["cassis"]).ok
    assert [t for k, t in calls if k == "env"] == ["cassis"]


def test_a_failed_command_prints_the_end_of_its_output(phases, capsys) -> None:
    _, mocks = phases

    def install(tool: str, reporter=None, force: bool = False) -> None:
        if tool == "antismash":
            raise subprocess.CalledProcessError(
                1, ["download-antismash-databases"], output="Traceback\nImportError: nrpys.abi3.so\n"
            )

    mocks.bootstrap_tool.side_effect = install
    report = setup_all_tools(tools=["antismash"])
    assert report.outcomes["antismash"].state == FAILED
    out = capsys.readouterr().out
    assert "    ImportError: nrpys.abi3.so" in out


def _forced_installs(mocks) -> list[str]:
    """The tools ``setup_all_tools`` asked ``bootstrap_tool`` to install with ``force=True``."""
    return [call.args[0] for call in mocks.bootstrap_tool.call_args_list if call.kwargs.get("force")]


@pytest.mark.parametrize("name", ["antismash", "AntiSMASH"])
def test_naming_antismash_in_tools_forces_its_database_download(phases, name: str) -> None:
    _, mocks = phases
    assert setup_all_tools(tools=[name]).ok
    assert [c.args[0] for c in mocks.bootstrap_tool.call_args_list] == ["antismash"]
    assert _forced_installs(mocks) == ["antismash"]


@pytest.mark.parametrize("tools", [None, ["mibig_blast"], ["bigscape"]])
def test_antismash_installed_by_default_or_as_a_requirement_is_not_forced(phases, tools) -> None:
    calls, mocks = phases
    assert setup_all_tools(tools=tools, licensed=["none"]).ok
    assert "antismash" in [t for k, t in calls if k == "install"]
    assert _forced_installs(mocks) == []


def test_only_antismash_asks_for_its_download_to_be_forced() -> None:
    from funsuite_bgc_np.setup_tools import FORCEABLE_TOOLS, bootstrap_tool

    assert FORCEABLE_TOOLS == {"antismash"}
    with patch("funsuite_bgc_np.setup_tools.setup_antismash") as download:
        assert bootstrap_tool("antismash") is True
        assert download.call_args.kwargs == {"reporter": None, "force": False}
        assert bootstrap_tool("antismash", force=True) is True
        assert download.call_args.kwargs == {"reporter": None, "force": True}
        assert bootstrap_tool("mibig_blast", force=True) is True  # nothing to force: no download
    assert download.call_count == 2


def test_a_rule_env_that_cannot_be_built_fails_setup(phases, capsys) -> None:
    _, mocks = phases
    mocks.prebuild_snakemake_env.side_effect = lambda env_file, reporter=None: (
        (_ for _ in ()).throw(RuntimeError("solve failed")) if env_file == "cassis.yaml" else None
    )
    report = setup_all_tools(licensed=["none"])
    assert not report.ok and report.rule_env_problems == {"cassis.yaml": "solve failed"}
    assert all(o.ready or o.state == OPTIONAL for o in report.outcomes.values())
    # the file Snakemake builds on this host: cassis_linux.yaml, the Linux twin, on Linux (T662)
    assert f"Snakemake env workflow/envs/{setup_envs.rule_env_file('cassis.yaml')} not built: solve failed" in capsys.readouterr().out


def test_verify_tool_checks_each_tool_where_it_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    with (
        patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=_ready) as here,
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health_in_env",
            side_effect=lambda tool, spec: {**_ready(tool), "environment": spec.name},
        ) as there,
    ):
        assert verify_tool(SETUP_STEP_BY_TOOL["raichu"])["environment"] == "funsuite-raichu"
        there.assert_called_once_with("raichu", TOOL_ENVS["raichu"])
        verify_tool(SETUP_STEP_BY_TOOL["antismash"])
        here.assert_called_once_with("antismash")
        # Reached through FUNSUITE_<TOOL>_ENV: checked here, as the web runner checks them (T86).
        for tool in ("funbgcex", "corefinder", "admet_ai"):
            verify_tool(SETUP_STEP_BY_TOOL[tool])
            here.assert_called_with(tool)
        there.assert_called_once()
        # Inside its own env (e.g. `conda run -n funsuite-raichu funsuite setup --check-only`).
        monkeypatch.setattr(sys, "prefix", "/envs/funsuite-raichu")
        assert "environment" not in verify_tool(SETUP_STEP_BY_TOOL["raichu"])
    problem = verify_tool(SETUP_STEP_BY_TOOL["icsbgc"], {"meme": "meme env failed"})
    assert problem["ready"] is False and problem["errors"] == ["meme env failed"]


def test_store_helper_variables_targets_this_env_and_every_funsuite_tool_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from funsuite_bgc_np.setup_tools import _store_helper_variables

    root = tmp_path / "funsuite-bgc-np"
    (root / "conda-meta").mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(root))
    prefixes = {}
    for name in ("funsuite-cassis", "funsuite-raichu", "funsuite-meme"):
        (tmp_path / name / "conda-meta").mkdir(parents=True)
        prefixes[name] = tmp_path / name
    with (
        patch("funsuite_bgc_np.setup_tools.conda_env_prefixes", return_value=prefixes),
        patch("funsuite_bgc_np.setup_tools.store_env_variables") as store,
    ):
        _store_helper_variables({"FUNSUITE_MEME_DIR": "/m/bin", "FUNSUITE_MASPR_ENV": "/p"}, None)
    targets = [c.args[0] for c in store.call_args_list]
    assert targets == [root, prefixes["funsuite-cassis"], prefixes["funsuite-raichu"]]
    # One summary, not a line per variable and environment.
    out = capsys.readouterr().out
    assert out.count("FUNSUITE_MEME_DIR=/m/bin") == 1 and out.count("FUNSUITE_MASPR_ENV=/p") == 1
    assert "stored in 3 environment(s) (conda env config vars): funsuite-bgc-np, funsuite-cassis, funsuite-raichu" in out
    # conda sets stored variables on activation only and `conda activate` of the active
    # environment changes nothing: the step is deactivate first (fix-e2e-web).
    assert "run 'conda deactivate && conda activate funsuite-bgc-np'" in out
    assert "conda activate funsuite-bgc-np' again" not in out


def test_cli_setup_passes_the_selection_and_exits_1_when_incomplete(tmp_path: Path, capsys) -> None:
    from funsuite_bgc_np.cli import main

    incomplete = MagicMock(ok=False)
    with patch("funsuite_bgc_np.cli.setup_all_tools", return_value=incomplete) as setup:
        ret = main(["setup", "--tools", "icsbgc, cassis", "--skip-snakemake-envs", "--log-dir", str(tmp_path / "a")])
    assert ret == 1
    kwargs = setup.call_args.kwargs
    assert kwargs["tools"] == ["icsbgc", "cassis"] and kwargs["snakemake_envs"] is False
    assert kwargs["check_only"] is False
    out = capsys.readouterr().out
    assert "○ Installation" in out and "✗ Run finished with errors" in out and "Run complete" not in out
    with patch("funsuite_bgc_np.cli.setup_all_tools", return_value=MagicMock(ok=True)):
        assert main(["setup", "--check-only", "--log-dir", str(tmp_path / "b")]) == 0
    out = capsys.readouterr().out
    assert "○ Pre-flight" in out and "✓ Run complete" in out
    with pytest.raises(SystemExit) as excinfo:
        main(["setup", "--tools", "no-such-tool", "--log-dir", str(tmp_path / "c")])
    assert excinfo.value.code == 2


# ---------------------------------------------------------------------------
# bootstrap_tool / ensure_tool_ready under the graph
# ---------------------------------------------------------------------------


def test_each_clone_is_installed_by_its_own_tool() -> None:
    from funsuite_bgc_np.setup_tools import bootstrap_tool

    with (
        patch("funsuite_bgc_np.setup_tools.bootstrap_icsbgc") as ics,
        patch("funsuite_bgc_np.setup_tools.bootstrap_cassis") as clone,
        patch("funsuite_bgc_np.setup_tools.bootstrap_interproscan") as ips,
    ):
        bootstrap_tool("icsbgc")  # the CASSIS clone comes from the `cassis` step it requires
        ics.assert_called_once()
        clone.assert_not_called()
        bootstrap_tool("cassis")
        assert clone.call_args.kwargs["clones"] == ("cassis",)
        ips.assert_not_called()
        bootstrap_tool("smips")  # InterProScan is the `interproscan` step smips requires (T255)
        assert clone.call_args.kwargs["clones"] == ("smips",)
        ips.assert_not_called()
        bootstrap_tool("interproscan")
        ips.assert_called_once()


def test_mibig_blast_does_not_download_the_antismash_databases_again() -> None:
    from funsuite_bgc_np.setup_tools import bootstrap_tool

    with patch("funsuite_bgc_np.setup_tools.setup_antismash") as download:
        assert bootstrap_tool("mibig_blast") is True
    download.assert_not_called()


def test_bootstrap_bigscape_presses_an_unpressed_pfam_once(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import bootstrap_bigscape

    pfam = tmp_path / "Pfam-A.hmm"
    pfam.write_text("HMMER3/f\n", encoding="utf-8")
    with (
        patch("funsuite_bgc_np.bigscape.bigscape_runtime_problem", return_value=None),
        patch("funsuite_bgc_np.bigscape.install_mibig_references"),
        patch("funsuite_bgc_np.bigscape.verify_bigscape_dependencies"),
        patch("funsuite_bgc_np.bigscape.find_pfam_database", return_value=pfam),
        patch("funsuite_bgc_np.bigscape.press_pfam") as press,
    ):
        assert bootstrap_bigscape() is True
        press.assert_called_once_with(pfam)
        for suffix in (".h3f", ".h3i", ".h3m", ".h3p"):
            (tmp_path / f"Pfam-A.hmm{suffix}").write_bytes(b"x")
        press.reset_mock()
        bootstrap_bigscape()
        press.assert_not_called()


def test_bootstrap_bigscape_raises_instead_of_warning_when_pfam_is_missing() -> None:
    from funsuite_bgc_np.setup_tools import bootstrap_bigscape

    with (
        patch("funsuite_bgc_np.bigscape.bigscape_runtime_problem", return_value=None),
        patch("funsuite_bgc_np.bigscape.install_mibig_references"),
        patch("funsuite_bgc_np.bigscape.verify_bigscape_dependencies", side_effect=RuntimeError("no Pfam")),
        pytest.raises(RuntimeError, match="no Pfam"),
    ):
        bootstrap_bigscape()


def test_bigscape_health_requires_a_pressed_pfam(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    pfam = tmp_path / "Pfam-A.hmm"
    pfam.write_text("HMMER3/f\n", encoding="utf-8")
    with (
        # BiG-SCAPE itself lives in its own env; only the Pfam check is under test here.
        patch("funsuite_bgc_np.bigscape.bigscape_runtime_problem", return_value=None),
        patch("funsuite_bgc_np.bigscape.find_pfam_database", return_value=pfam),
    ):
        health = check_tool_health("bigscape")
        assert health["ready"] is False and health["assets"]["pfam_pressed"] is False
        assert any("not pressed" in err for err in health["errors"])
        for suffix in (".h3f", ".h3i", ".h3m", ".h3p"):
            (tmp_path / f"Pfam-A.hmm{suffix}").write_bytes(b"x")
        health = check_tool_health("bigscape")
    assert health["assets"]["pfam_pressed"] is True and health["ready"] is True


def test_ensure_tool_ready_with_auto_download_installs_requirements_first() -> None:
    from funsuite_bgc_np.setup_tools import ensure_tool_ready

    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            side_effect=[_not_ready("icsbgc", "clone missing"), _ready("icsbgc")],
        ),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool") as boot,
    ):
        ensure_tool_ready("icsbgc", auto_download=True)
    assert [c.args[0] for c in boot.call_args_list] == ["antismash", "cassis", "icsbgc"]


# ---------------------------------------------------------------------------
# setup_envs: creating and checking the named environments, pre-building rule envs
# ---------------------------------------------------------------------------

SPEC = TOOL_ENVS["cassis"]


def _prefix(tmp_path: Path, name: str = SPEC.name) -> Path:
    prefix = tmp_path / name
    (prefix / "conda-meta").mkdir(parents=True, exist_ok=True)
    return prefix


def test_ensure_tool_env_creates_the_env_then_runs_its_post_deploy(tmp_path: Path) -> None:
    prefix = _prefix(tmp_path)
    commands: list[list[str]] = []
    with (
        patch("funsuite_bgc_np.setup_envs.find_env_prefix", side_effect=[None, prefix]),
        patch("funsuite_bgc_np.setup_envs.env_creator", return_value="/c/bin/mamba"),
        patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="/c/bin/conda"),
        patch("funsuite_bgc_np.setup_envs.run_logged", side_effect=lambda cmd, **kw: commands.append(cmd)),
    ):
        assert setup_envs.ensure_tool_env(SPEC) == prefix
    create, post = commands
    assert create == ["/c/bin/mamba", "env", "create", "--yes", "--name", "funsuite-cassis", "--file", str(SPEC.path)]
    # Activated exactly as a user would, the env's bin/ first, the script's shebang interpreter.
    assert post[:2] == ["bash", "-c"] and "conda activate" in post[2]
    assert 'export PATH="$CONDA_PREFIX/bin:$PATH"' in post[2]
    assert post[4:] == ["/c/bin/conda", str(prefix), "/bin/sh", str(SPEC.post_deploy)]


def test_ensure_tool_env_reuses_an_existing_env_and_completes_its_post_deploy(tmp_path: Path) -> None:
    prefix = _prefix(tmp_path)
    commands: list[list[str]] = []
    with (
        patch("funsuite_bgc_np.setup_envs.find_env_prefix", return_value=prefix),
        patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="/c/bin/conda"),
        patch("funsuite_bgc_np.setup_envs.run_logged", side_effect=lambda cmd, **kw: commands.append(cmd)),
    ):
        setup_envs.ensure_tool_env(SPEC)
    assert len(commands) == 1 and str(SPEC.post_deploy) in commands[0]


def test_a_failed_post_deploy_removes_only_an_env_this_run_created(tmp_path: Path) -> None:
    prefix = _prefix(tmp_path)

    def run(cmd, **kw):
        if "conda activate" in " ".join(cmd):
            raise RuntimeError("Bio::SeqIO did not install")

    for existing, removed in ((None, True), (prefix, False)):
        with (
            patch("funsuite_bgc_np.setup_envs.find_env_prefix", side_effect=[existing, prefix]),
            patch("funsuite_bgc_np.setup_envs.env_creator", return_value="mamba"),
            patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="conda"),
            patch("funsuite_bgc_np.setup_envs.run_logged", side_effect=run),
            patch("funsuite_bgc_np.setup_envs.subprocess.run") as sub,
            pytest.raises(RuntimeError, match="Bio::SeqIO"),
        ):
            setup_envs.ensure_tool_env(SPEC)
        remove = ["conda", "env", "remove", "--yes", "--name", SPEC.name]
        assert any(c.args[0] == remove for c in sub.call_args_list) is removed


def test_store_env_variables_uses_conda_env_config_vars(tmp_path: Path) -> None:
    with (
        patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="conda"),
        patch("funsuite_bgc_np.setup_envs.run_logged") as run,
    ):
        setup_envs.store_env_variables(tmp_path, {"B": "2", "A": "1"})
    assert run.call_args.args[0] == ["conda", "env", "config", "vars", "set", "--prefix", str(tmp_path), "A=1", "B=2"]


def test_check_tool_health_in_env_reads_the_probe_line(tmp_path: Path) -> None:
    prefix = _prefix(tmp_path)
    out = 'noise\nFUNSUITE_HEALTH {"name": "cassis", "ready": true, "errors": []}\n'
    with (
        patch("funsuite_bgc_np.setup_envs.find_env_prefix", return_value=prefix),
        patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="conda"),
        patch(
            "funsuite_bgc_np.setup_envs.run_process",
            return_value=subprocess.CompletedProcess([], 0, stdout=out, stderr=""),
        ) as run,
    ):
        health = setup_envs.check_tool_health_in_env("cassis", SPEC)
    assert health == {"name": "cassis", "ready": True, "errors": [], "environment": "funsuite-cassis"}
    command = run.call_args.args[0]
    assert command[-2:] == [setup_envs._HEALTH_PROBE, "cassis"] and command[5] == str(prefix)
    # Bounded as a tool run is (T117): its own process group, killed whole past the fixed limit.
    assert run.call_args.kwargs["limit"].minutes == HEALTH_CHECK_TIMEOUT_S / 60

    with (
        patch("funsuite_bgc_np.setup_envs.find_env_prefix", return_value=prefix),
        patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="conda"),
        patch(
            "funsuite_bgc_np.setup_envs.run_process",
            return_value=subprocess.CompletedProcess([], 1, stdout="", stderr="ModuleNotFoundError: funsuite_bgc_np"),
        ),
    ):
        broken = setup_envs.check_tool_health_in_env("cassis", SPEC)
    assert broken["ready"] is False and "ModuleNotFoundError" in broken["errors"][0]

    # A check that outlives its limit is not ready and says so, naming the limit (T117).
    timed_out = ToolTimeoutError(TimeLimit.probe("the health check of cassis", HEALTH_CHECK_TIMEOUT_S), ["python"])
    with (
        patch("funsuite_bgc_np.setup_envs.find_env_prefix", return_value=prefix),
        patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="conda"),
        patch("funsuite_bgc_np.setup_envs.run_process", side_effect=timed_out),
    ):
        hung = setup_envs.check_tool_health_in_env("cassis", SPEC)
    assert hung["ready"] is False and "time limit of 10 min" in hung["errors"][0]

    with patch("funsuite_bgc_np.setup_envs.find_env_prefix", return_value=None):
        missing = setup_envs.check_tool_health_in_env("cassis", SPEC)
    assert missing["ready"] is False and "does not exist" in missing["errors"][0]


def test_env_probes_answer_as_the_other_interpreter_does(tmp_path: Path) -> None:
    """The probes FunBGCeX and ADMET-AI use to check their env from another one (T86) give the
    same answers in a subprocess as in this interpreter; a broken probe is never "all fine"."""
    import json

    from funsuite_bgc_np.tool_envs import module_location, unmet_requirements

    other = tmp_path / "env" / "bin" / "python"  # another path to this interpreter: a subprocess
    other.parent.mkdir(parents=True)
    other.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    other.chmod(0o755)
    here = Path(sys.executable)

    assert module_location(other, "json") == module_location(here, "json") == Path(json.__file__).parent
    assert module_location(other, "no_such_module_t86") is None
    assert unmet_requirements(other, "pydantic") == unmet_requirements(here, "pydantic")

    broken = tmp_path / "broken" / "bin" / "python"
    broken.parent.mkdir(parents=True)
    broken.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
    broken.chmod(0o755)
    assert module_location(broken, "json") is None
    assert unmet_requirements(broken, "funbgcex") == [
        f"the requirements of funbgcex could not be checked with {broken}"
    ]


def test_env_probes_kill_their_process_group_past_the_limit_and_give_no_answer(tmp_path: Path) -> None:
    """T117: the probes of another interpreter run as tool runs do (own process group, closed
    stdin): one that hangs is stopped with the workers it started and answers "nothing" (a
    missing package, an unmet requirement), as the plain ``subprocess.run`` timeout did."""
    import time

    pid_file = tmp_path / "worker.pid"
    hung = tmp_path / "hung" / "bin" / "python"
    hung.parent.mkdir(parents=True)
    hung.write_text(f"#!/bin/sh\nsleep 300 &\necho $! > {pid_file}\nwait\n", encoding="utf-8")
    hung.chmod(0o755)

    def worker_gone() -> bool:
        deadline = time.monotonic() + 10
        while not (pid_file.is_file() and pid_file.read_text().strip()):
            assert time.monotonic() < deadline, "the probe never started its worker"
            time.sleep(0.05)
        pid = int(pid_file.read_text())
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            time.sleep(0.05)
        return False

    short = lambda what, seconds=0: TimeLimit.fixed(what, 1, "nothing")  # noqa: E731
    with patch.object(tool_envs.TimeLimit, "probe", side_effect=short):
        assert tool_envs.module_status(hung, {"json": "json"}) == {"json": False}
        assert worker_gone()
        pid_file.unlink()
        assert tool_envs.unmet_requirements(hung, "funbgcex") == [
            f"the requirements of funbgcex could not be checked with {hung}"
        ]
        assert worker_gone()


def test_env_probes_run_with_a_closed_stdin(tmp_path: Path) -> None:
    """A probe reads no terminal: its interpreter is started with /dev/null as input (T117)."""
    reads = tmp_path / "bin" / "python"
    reads.parent.mkdir(parents=True)
    # Answers like a healthy probe only when its stdin is at end-of-file.
    reads.write_text(
        '#!/bin/sh\nif read -r line; then exit 4; fi\necho \'{"json": true}\'\n', encoding="utf-8"
    )
    reads.chmod(0o755)
    assert tool_envs.module_status(reads, {"json": "json"}) == {"json": True}


def test_check_tools_health_with_runs_one_probe_with_the_named_interpreter(tmp_path: Path) -> None:
    """The web runner's Chemical Structure pre-flight (T87): every tool is checked by the interpreter of the
    environment Chemical Structure runs in, in one subprocess, that env's bin/ first on PATH and without
    PYTHONPATH; a tool the probe never reported is not ready."""
    python = tmp_path / "env" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    out = (
        "noise\n"
        'FUNSUITE_HEALTH {"name": "stachelhaus_nn", "ready": true, "errors": []}\n'
        'FUNSUITE_HEALTH {"name": "raichu", "ready": false, "errors": ["Missing Python package: raichu."]}\n'
    )
    tools = ["stachelhaus_nn", "raichu", "bgc_mac_map"]
    with (
        patch.dict("os.environ", {"PYTHONPATH": "/root/src", "PATH": "/usr/bin", "FUNSUITE_MASPR_ENV": "/m"}),
        patch(
            "funsuite_bgc_np.setup_envs.run_process",
            return_value=subprocess.CompletedProcess([], 1, stdout=out, stderr="Traceback: bgc_mac_map crashed"),
        ) as run,
    ):
        healths = setup_envs.check_tools_health_with(python, tools)
    assert run.call_args.args[0] == [str(python), "-c", setup_envs._HEALTH_PROBE, *tools]
    assert run.call_args.kwargs["limit"].minutes == HEALTH_CHECK_TIMEOUT_S / 60  # bounded as a tool run is (T117)
    env = run.call_args.kwargs["env"]
    assert env["PATH"].split(os.pathsep)[0] == str(python.parent) and "PYTHONPATH" not in env
    assert env["FUNSUITE_MASPR_ENV"] == "/m"  # the other variables reach the check
    assert healths["stachelhaus_nn"] == {"name": "stachelhaus_nn", "ready": True, "errors": [], "interpreter": str(python)}
    assert healths["raichu"]["ready"] is False
    assert healths["bgc_mac_map"]["ready"] is False
    assert "bgc_mac_map crashed" in healths["bgc_mac_map"]["errors"][0]

    missing = setup_envs.check_tools_health_with(tmp_path / "none" / "bin" / "python", ["raichu"])
    assert missing["raichu"]["ready"] is False and "does not exist" in missing["raichu"]["errors"][0]


def test_check_tools_health_with_answers_as_check_tool_health_does(tmp_path: Path) -> None:
    """A real probe in another interpreter: the answers of ``check_tool_health`` there."""
    src = Path(setup_envs.__file__).resolve().parents[1]
    other = tmp_path / "env" / "bin" / "python"
    other.parent.mkdir(parents=True)
    # The probe runs without PYTHONPATH, so the stand-in env puts this checkout's package there.
    other.write_text(f'#!/bin/sh\nPYTHONPATH="{src}" exec "{sys.executable}" "$@"\n', encoding="utf-8")
    other.chmod(0o755)
    healths = setup_envs.check_tools_health_with(other, ["stachelhaus_nn", "no_such_tool_t87"])
    assert healths["stachelhaus_nn"] == {**check_tool_health("stachelhaus_nn"), "interpreter": str(other)}
    # The probe inherits FUNSUITE_STACHELHAUS_NN_DIR (tests/conftest.py): the synthetic table there
    # is not the pinned download, in either interpreter (T72).
    assert healths["stachelhaus_nn"]["ready"] is False
    assert "not the pinned" in healths["stachelhaus_nn"]["errors"][0]
    assert healths["no_such_tool_t87"]["ready"] is False
    assert "Unknown tool" in healths["no_such_tool_t87"]["errors"][0]


def test_ensure_tools_ready_with_fails_naming_the_interpreter_and_the_hint(tmp_path: Path) -> None:
    python = tmp_path / "env" / "bin" / "python"
    answers = {"stachelhaus_nn": _ready("stachelhaus_nn"), "raichu": _not_ready("raichu", "Missing Python package: raichu.")}
    with (
        patch("funsuite_bgc_np.setup_tools.check_tools_health_with", return_value=answers) as probe,
        pytest.raises(RuntimeError) as excinfo,
    ):
        ensure_tools_ready_with(python, ["stachelhaus_nn", "raichu"], hint="HINT LINE")
    probe.assert_called_once_with(python, ["stachelhaus_nn", "raichu"])
    message = str(excinfo.value)
    assert f"Tool 'raichu' failed pre-flight verification with {python}" in message
    assert "Missing Python package: raichu." in message and "HINT LINE" in message
    assert "run 'funsuite setup'" in message and "stachelhaus_nn" not in message
    with patch("funsuite_bgc_np.setup_tools.check_tools_health_with", return_value={"raichu": _ready("raichu")}):
        ensure_tools_ready_with(python, ["raichu"])
    # The running interpreter is checked in-process, with no probe.
    with (
        patch("funsuite_bgc_np.setup_tools.check_tools_health_with") as probe,
        patch("funsuite_bgc_np.setup_tools.check_tool_health", return_value=_ready("raichu")) as here,
    ):
        ensure_tools_ready_with(Path(sys.executable), ["raichu"])
    probe.assert_not_called()
    here.assert_called_once_with("raichu")


def test_chemical_structure_runs_with_the_interpreter_of_funsuite_raichu_env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("FUNSUITE_RAICHU_ENV", raising=False)
    assert chemical_structure_python() == Path(sys.executable)
    assert "FUNSUITE_RAICHU_ENV is not set" in raichu_env_hint()
    prefix = tmp_path / "funsuite-raichu"
    (prefix / "bin").mkdir(parents=True)
    monkeypatch.setenv("FUNSUITE_RAICHU_ENV", str(prefix))
    assert chemical_structure_python() == prefix.resolve() / "bin" / "python"
    hint = raichu_env_hint()
    assert f"FUNSUITE_RAICHU_ENV names {prefix.resolve() / 'bin'}" in hint
    assert "funsuite setup --tools raichu" in hint


def test_prebuild_snakemake_env_builds_the_rule_env_from_the_repository_root() -> None:
    seen: dict[str, str] = {}

    def run(cmd, **kw):
        snakefile = Path(cmd[cmd.index("--snakefile") + 1])
        seen["snakefile"] = snakefile.read_text(encoding="utf-8")
        seen["cmd"] = cmd
        seen["cwd"] = kw["cwd"]
        seen["path"] = kw["env"]["PATH"]

    with (
        patch.dict("os.environ", {"CONDA_PREFIX": "/r", "PATH": "/usr/bin:/bin:/r/bin"}),
        patch("funsuite_bgc_np.setup_envs.shutil.which", return_value="/r/bin/snakemake"),
        patch("funsuite_bgc_np.setup_envs.run_logged", side_effect=run),
    ):
        setup_envs.prebuild_snakemake_env("mibig_blast.yaml")
    # Snakemake's `source activate` swaps the rule env into the active env's PATH slot: first.
    assert seen["path"] == "/r/bin:/usr/bin:/bin"
    cmd = seen["cmd"]
    assert cmd[0] == "/r/bin/snakemake"
    assert cmd[cmd.index("--directory") + 1] == str(REPO_ROOT) and seen["cwd"] == REPO_ROOT
    assert {"--use-conda", "--conda-create-envs-only"} <= set(cmd)
    assert f"'{REPO_ROOT / 'workflow' / 'envs' / 'mibig_blast.yaml'}'" in seen["snakefile"]
    with (
        patch("funsuite_bgc_np.setup_envs.shutil.which", return_value=None),
        pytest.raises(RuntimeError, match="snakemake not found"),
    ):
        setup_envs.prebuild_snakemake_env("mibig_blast.yaml")


def test_run_logged_reports_the_exit_code_and_the_output_tail(tmp_path: Path) -> None:
    command = ["sh", "-c", "echo first; echo boom >&2; exit 3"]
    log = tmp_path / "step.log"
    with pytest.raises(RuntimeError, match=r"exited with 3[\s\S]*boom") as excinfo:
        setup_envs.run_logged(command, log_file=log)
    assert str(log) in str(excinfo.value) and "first" in log.read_text(encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"exited with 3[\s\S]*boom"):
        setup_envs.run_logged(command, log_file=None)
    setup_envs.run_logged(["sh", "-c", "exit 0"], log_file=log)


# ---------------------------------------------------------------------------
# Platforms: osx-64 environments on Apple silicon, the macOS starfish spec, spec fingerprints
# ---------------------------------------------------------------------------

#: Pinned run requirements of egluckthaler::starfish 1.1.0 (info/recipe/meta.yaml of
#: starfish-1.1.0-py38_0), minus its Linux compiler conda-forge::gxx_linux-64, with the three the package pins
#: exactly (bedtools 2.30.0, hmmer 3.3.2, metaeuk 6.a5d39d9) at the latest release (T569, board decision 65, U28).
STARFISH_PACKAGE_RUN_REQUIREMENTS = {
    "python=3.8",
    "bedtools=2.31.1",
    "blast=2.12.0",
    "circos=0.69.8",
    "eggnog-mapper=2.1.12",
    "hmmer=3.4",
    "mafft",
    "mcl=14.137",
    "metaeuk=7.bba0d80",
    "minimap2=2.24",
    "mmseqs2=14.7e284",
    "mummer4=4.0.0",
    "samtools=1.6",
    "sourmash>=4.6",
}


def test_rosetta_envs_are_those_whose_pinned_packages_lack_a_working_osx_arm64_build() -> None:
    rosetta = {key for key, spec in TOOL_ENVS.items() if spec.rosetta}
    assert rosetta == {"meme", "starfish_toolkit", "antismash", "smips"}
    for key in rosetta:
        with patch("funsuite_bgc_np.setup_envs.apple_silicon", return_value=True):
            assert setup_envs.build_platform(TOOL_ENVS[key]) == "osx-64"
        with patch("funsuite_bgc_np.setup_envs.apple_silicon", return_value=False):
            assert setup_envs.build_platform(TOOL_ENVS[key]) is None
    with patch("funsuite_bgc_np.setup_envs.apple_silicon", return_value=True):
        assert setup_envs.build_platform(TOOL_ENVS["cassis"]) is None
    # The rule envs built from the same specs follow their named twins.
    assert setup_envs.rule_env_spec("antismash.yaml") is TOOL_ENVS["antismash"]
    assert setup_envs.rule_env_spec("smips.yaml") is TOOL_ENVS["smips"]
    assert setup_envs.rule_env_spec("starfish.yaml") is None


def test_apple_silicon_is_detected_from_an_x86_64_interpreter_too(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert setup_envs.apple_silicon() is False
    monkeypatch.setattr(sys, "platform", "darwin")
    with patch("funsuite_bgc_np.setup_envs.platform.machine", return_value="arm64"):
        assert setup_envs.apple_silicon() is True
    for answer, expected in (("1\n", True), ("0\n", False), ("", False)):
        with (
            patch("funsuite_bgc_np.setup_envs.platform.machine", return_value="x86_64"),
            patch(
                "funsuite_bgc_np.setup_envs.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0, stdout=answer),
            ) as run,
        ):
            assert setup_envs.apple_silicon() is expected
        assert run.call_args.args[0] == ["sysctl", "-n", "hw.optional.arm64"]


def test_starfish_toolkit_uses_its_macos_spec_only_on_macos() -> None:
    base = next(spec for spec in setup_envs.TOOL_ENV_SPECS if spec.key == "starfish_toolkit")
    linux = setup_envs.for_host(base, "linux")
    macos = setup_envs.for_host(base, "darwin")
    assert linux.file == "workflow/envs/starfish_toolkit.yaml"
    assert linux.post_deploy == REPO_ROOT / "workflow/envs/starfish_toolkit.post-deploy.sh"
    assert macos.file == "workflow/envs/starfish_toolkit_macos.yaml"
    assert macos.post_deploy == REPO_ROOT / "workflow/envs/starfish_toolkit_macos.post-deploy.sh"
    assert TOOL_ENVS["starfish_toolkit"].file == (macos if sys.platform == "darwin" else linux).file
    assert setup_envs.for_host(TOOL_ENVS["cassis"], "darwin") == TOOL_ENVS["cassis"]
    for spec in (linux, macos):
        data = yaml.safe_load(spec.path.read_text(encoding="utf-8"))
        assert data["name"] == "funsuite-starfish-toolkit"
        assert not any(isinstance(d, dict) for d in data["dependencies"]), "no pip section"


def test_the_macos_starfish_spec_replays_the_package_recipe() -> None:
    spec = setup_envs.for_host(TOOL_ENVS["starfish_toolkit"], "darwin")
    deps = set(yaml.safe_load(spec.path.read_text(encoding="utf-8"))["dependencies"])
    assert STARFISH_PACKAGE_RUN_REQUIREMENTS <= deps
    assert not any("gxx_linux" in dep for dep in deps)
    script = spec.post_deploy.read_text(encoding="utf-8")
    # The commit the 1.1.0 package was built from, and the recipe's build.sh steps.
    assert "commit=37a05449a97a1bdf512d4fafe8342df1d5340bbb" in script
    assert "./pre-install.sh" in script and "make -f Makefile" in script and "mv cnef ../bin/" in script
    for directory in ("aux", "main", "bin", "db", "lib"):
        assert f'cp -r {directory}/* "$prefix/{directory}/"' in script


def test_the_linux_starfish_spec_replays_the_same_recipe_with_the_latest_metaeuk_hmmer_and_bedtools() -> None:
    """T569 (U28): the package pins metaeuk, hmmer and bedtools exactly, so the latest of the three needs the replay on Linux too: the same run
    requirements as macOS, Linux's own compiler instead of clang, and the same commit and build steps."""
    base = next(spec for spec in setup_envs.TOOL_ENV_SPECS if spec.key == "starfish_toolkit")
    linux = setup_envs.for_host(base, "linux")
    mac = setup_envs.for_host(base, "darwin")
    deps = set(yaml.safe_load(linux.path.read_text(encoding="utf-8"))["dependencies"])
    assert STARFISH_PACKAGE_RUN_REQUIREMENTS <= deps
    assert {"gxx_linux-64", "make", "unzip", "git"} <= deps  # the recipe's own compiler (CNEFinder's Makefile names x86_64-conda-linux-gnu-g++)
    assert not any(dep.startswith(("clangxx", "libcxx-devel", "llvm-openmp")) for dep in deps)
    assert "egluckthaler" not in yaml.safe_load(linux.path.read_text(encoding="utf-8"))["channels"]  # the exact pins of that package are what this avoids
    assert not any(dep.startswith("starfish") for dep in deps)
    mac_deps = set(yaml.safe_load(mac.path.read_text(encoding="utf-8"))["dependencies"])
    assert deps - {"gxx_linux-64", "make", "unzip", "git"} == STARFISH_PACKAGE_RUN_REQUIREMENTS  # the recipe's run requirements and the compiler's, nothing else
    assert STARFISH_PACKAGE_RUN_REQUIREMENTS <= mac_deps
    script = linux.post_deploy.read_text(encoding="utf-8")
    assert "commit=37a05449a97a1bdf512d4fafe8342df1d5340bbb" in script
    assert "./pre-install.sh" in script and "make -f Makefile" in script and "mv cnef ../bin/" in script
    assert "SDKROOT" not in script and "CC=" not in script  # the recipe's build.sh, nothing Mac-specific
    for directory in ("aux", "main", "bin", "db", "lib"):
        assert f'cp -r {directory}/* "$prefix/{directory}/"' in script
    # the one commit both scripts build
    mac_script = mac.post_deploy.read_text(encoding="utf-8")
    assert re.search(r"^commit=(\w+)$", script, re.M).group(1) == re.search(r"^commit=(\w+)$", mac_script, re.M).group(1)


def test_ensure_tool_env_creates_a_rosetta_env_for_osx_64_and_records_it(tmp_path: Path) -> None:
    spec = TOOL_ENVS["meme"]
    prefix = _prefix(tmp_path, spec.name)
    calls: list[tuple[list[str], dict | None]] = []
    with (
        patch("funsuite_bgc_np.setup_envs.build_platform", return_value="osx-64"),
        patch("funsuite_bgc_np.setup_envs.rosetta_problem", return_value=None),
        patch("funsuite_bgc_np.setup_envs.find_env_prefix", side_effect=[None, prefix]),
        patch("funsuite_bgc_np.setup_envs.env_creator", return_value="mamba"),
        patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="conda"),
        patch(
            "funsuite_bgc_np.setup_envs.run_logged",
            side_effect=lambda cmd, **kw: calls.append((cmd, kw.get("env"))),
        ),
    ):
        assert setup_envs.ensure_tool_env(spec) == prefix
    ((create, create_env),) = calls
    assert create[:3] == ["mamba", "env", "create"] and create_env["CONDA_SUBDIR"] == "osx-64"
    # Later installs into the env stay on osx-64, and nothing else is added to its .condarc.
    assert (prefix / ".condarc").read_text() == "subdir: osx-64\n"
    recorded = setup_envs.fingerprint_file(prefix).read_text(encoding="utf-8")
    assert recorded == f"{setup_envs.spec_fingerprint(spec)}  {spec.file}\n"


def test_ensure_tool_env_refuses_a_rosetta_env_without_rosetta() -> None:
    with (
        patch("funsuite_bgc_np.setup_envs.build_platform", return_value="osx-64"),
        patch("funsuite_bgc_np.setup_envs.rosetta_problem", return_value="Rosetta 2 is not installed"),
        patch("funsuite_bgc_np.setup_envs.run_logged") as run,
        pytest.raises(RuntimeError, match="Rosetta 2 is not installed"),
    ):
        setup_envs.ensure_tool_env(TOOL_ENVS["meme"])
    run.assert_not_called()


def _meta(prefix: Path, name: str, subdir: str) -> None:
    (prefix / "conda-meta" / f"{name}-1-0.json").write_text(f'{{"name": "{name}", "subdir": "{subdir}"}}')


def test_env_platform_reads_the_package_records(tmp_path: Path) -> None:
    prefix = _prefix(tmp_path, "env")
    assert setup_envs.env_platform(prefix) is None
    _meta(prefix, "pip", "noarch")
    assert setup_envs.env_platform(prefix) is None
    _meta(prefix, "python", "osx-arm64")
    assert setup_envs.env_platform(prefix) == "osx-arm64"


def _ensure_existing(spec: CondaEnvSpec, prefix: Path, target: str | None) -> tuple[bool, list[list[str]]]:
    """Run ensure_tool_env on an existing ``prefix``; returns (removed, commands run)."""
    commands: list[list[str]] = []
    with (
        patch("funsuite_bgc_np.setup_envs.build_platform", return_value=target),
        patch("funsuite_bgc_np.setup_envs.rosetta_problem", return_value=None),
        patch("funsuite_bgc_np.setup_envs.find_env_prefix", side_effect=[prefix, prefix]),
        patch("funsuite_bgc_np.setup_envs.env_creator", return_value="mamba"),
        patch("funsuite_bgc_np.setup_envs.conda_executable", return_value="conda"),
        patch("funsuite_bgc_np.setup_envs.run_logged", side_effect=lambda cmd, **kw: commands.append(cmd)),
        patch("funsuite_bgc_np.setup_envs.subprocess.run") as sub,
    ):
        setup_envs.ensure_tool_env(spec)
    removed = any(c.args[0][:3] == ["conda", "env", "remove"] for c in sub.call_args_list)
    return removed, commands


def test_an_env_built_for_another_platform_is_rebuilt(tmp_path: Path) -> None:
    spec = TOOL_ENVS["antismash"]
    prefix = _prefix(tmp_path, spec.name)
    _meta(prefix, "python", "osx-arm64")  # the native env whose noarch nrpys cannot load
    removed, commands = _ensure_existing(spec, prefix, "osx-64")
    assert removed and commands[0][:3] == ["mamba", "env", "create"]
    _meta(prefix, "python", "osx-64")  # rebuilt: reused from now on
    removed, commands = _ensure_existing(spec, prefix, "osx-64")
    assert not removed and not any(c[:3] == ["mamba", "env", "create"] for c in commands)
    # the post-deploy script (the PyPI packages and the editable install) runs again on a reused environment, as it always did for the ones that had one
    assert [c[-2:] for c in commands] == [["/bin/sh", str(spec.post_deploy)]]


def test_an_env_created_from_another_version_of_its_spec_is_rebuilt(tmp_path: Path) -> None:
    spec = TOOL_ENVS["meme"]
    prefix = _prefix(tmp_path, spec.name)
    # No fingerprint (created before funsuite setup recorded one, or by hand): adopted.
    assert _ensure_existing(spec, prefix, None) == (False, [])
    assert setup_envs.fingerprint_file(prefix).read_text().split()[0] == setup_envs.spec_fingerprint(spec)
    # Same spec: reused.
    assert _ensure_existing(spec, prefix, None) == (False, [])
    # The spec changed since (here: meme.yaml moved from MEME 4.12.0 to 4.11.2, T257).
    setup_envs.fingerprint_file(prefix).write_text("0" * 64 + "  workflow/envs/meme.yaml\n")
    removed, commands = _ensure_existing(spec, prefix, None)
    assert removed and commands[0][:3] == ["mamba", "env", "create"]


def test_the_fingerprint_follows_what_the_spec_and_its_post_deploy_install(tmp_path: Path) -> None:
    env_file = tmp_path / "tool.yaml"
    script = tmp_path / "tool.post-deploy.sh"
    spec = CondaEnvSpec("t", str(env_file), "t")
    env_file.write_text("name: t\ndependencies:\n  - meme=4.12.0\n")
    bare = setup_envs.spec_fingerprint(spec)
    # Notes and layout do not count: env specs here carry long, often edited comments.
    env_file.write_text("# verified on 2026-09-25\nname: t\ndependencies: [meme=4.12.0]  # pinned\n")
    assert setup_envs.spec_fingerprint(spec) == bare
    env_file.write_text("name: t\ndependencies:\n  - meme=4.12.0\n  - icu=58\n")
    pinned = setup_envs.spec_fingerprint(spec)
    script.write_text("#!/bin/sh\n# installs a module\necho 1\n")
    with_script = setup_envs.spec_fingerprint(spec)
    script.write_text("#!/bin/sh\n# installs a module, pinned\necho 1\n")
    assert setup_envs.spec_fingerprint(spec) == with_script
    script.write_text("#!/bin/sh\necho 2\n")
    assert len({bare, pinned, with_script, setup_envs.spec_fingerprint(spec)}) == 4


def test_prebuild_builds_the_rule_envs_of_rosetta_specs_for_osx_64(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CONDA_SUBDIR", raising=False)
    subdirs: dict[str, str | None] = {}

    def run(cmd, **kw):
        snakefile = Path(cmd[cmd.index("--snakefile") + 1]).read_text(encoding="utf-8")
        env_file = Path(re.search(r"'([^']+\.yaml)'", snakefile).group(1)).name
        subdirs[env_file] = kw["env"].get("CONDA_SUBDIR")

    for apple in (True, False):
        with (
            patch.dict("os.environ", {"CONDA_PREFIX": "/r", "PATH": "/r/bin"}),
            patch("funsuite_bgc_np.setup_envs.shutil.which", return_value="/r/bin/snakemake"),
            patch("funsuite_bgc_np.setup_envs.apple_silicon", return_value=apple),
            patch("funsuite_bgc_np.setup_envs.rosetta_problem", return_value=None),
            patch("funsuite_bgc_np.setup_envs.run_logged", side_effect=run),
        ):
            for env_file in ("antismash.yaml", "smips.yaml", "cassis.yaml"):
                setup_envs.prebuild_snakemake_env(env_file)
        expected = "osx-64" if apple else None
        # the file Snakemake builds is the Linux twin on Linux (T662): the build platform still follows the rule's logical environment
        host = setup_envs.rule_env_file
        assert subdirs == {host("antismash.yaml"): expected, host("smips.yaml"): expected, host("cassis.yaml"): None}
