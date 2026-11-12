"""Tests for modular tool registry and swappable tool execution."""

import itertools
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np.base import BaseTool, ToolRegistry
from funsuite_bgc_np.mining import discover_bgcs


class DummyBgcMiningTool(BaseTool):
    name = "dummy1"
    step = "bgc_mining"
    step_name = "BGC Mining (Identification and Annotation)"
    description = "Dummy BGC Mining tool"

    def check_dependencies(self) -> bool:
        return True

    def run(
        self, input_path: str | Path, output_dir: str | Path, **kwargs: object
    ) -> Path:
        out = Path(output_dir) / Path(input_path).name
        out.mkdir(parents=True, exist_ok=True)
        (out / "dummy1.out").touch()
        return out


class DummyChemicalStructureTool(BaseTool):
    name = "dummy2"
    step = "chemical_structure"
    step_name = "Chemical Structure Prediction"
    description = "Dummy Chemical Structure tool"

    def check_dependencies(self) -> bool:
        return True

    def run(
        self, input_path: str | Path, output_dir: str | Path, **kwargs: object
    ) -> Path:
        out = Path(output_dir) / Path(input_path).name
        out.mkdir(parents=True, exist_ok=True)
        (out / "dummy2.out").touch()
        return out


def test_tool_registry_registration_and_lookup() -> None:
    reg = ToolRegistry()
    tool1 = DummyBgcMiningTool()
    tool2 = DummyChemicalStructureTool()

    reg.register(tool1)
    reg.register(tool2)

    assert reg.get("dummy1") is tool1
    assert reg.get("DUMMY1") is tool1
    assert reg.get("dummy2") is tool2

    with pytest.raises(KeyError, match="Tool 'unknown' is not registered"):
        reg.get("unknown")


def test_tool_registry_list_by_step() -> None:
    reg = ToolRegistry()
    t1 = DummyBgcMiningTool()
    t2 = DummyChemicalStructureTool()
    reg.register(t1)
    reg.register(t2)

    assert reg.list_tools() == [t1, t2]
    assert reg.list_tools(step="bgc_mining") == [t1]
    assert reg.list_tools(step="chemical_structure") == [t2]
    assert reg.list_tools(step="chemical_classification") == []


def test_resolve_tools_for_step() -> None:
    reg = ToolRegistry()
    t1 = DummyBgcMiningTool()
    t2 = DummyChemicalStructureTool()
    reg.register(t1)
    reg.register(t2)

    # Resolve from comma-separated string
    assert reg.resolve_tools_for_step(step="bgc_mining", requested="dummy1") == [t1]

    # Resolve 'all' keyword
    assert reg.resolve_tools_for_step(step="bgc_mining", requested="all") == [t1]
    assert reg.resolve_tools_for_step(step="bgc_mining", requested=["all"]) == [t1]

    # Wrong step raises ValueError
    with pytest.raises(ValueError, match="belongs to the Chemical Structure step, not the BGC Mining step"):
        reg.resolve_tools_for_step(step="bgc_mining", requested="dummy2")


def test_bgc_mining_canonical_tool_order() -> None:
    """Verify all BGC Mining tools are registered and sorted in canonical biological order."""
    import importlib

    for mod in (
        "funsuite_bgc_np.cassis",
        "funsuite_bgc_np.corefinder",
        "funsuite_bgc_np.fbgm",
        "funsuite_bgc_np.funbgcex",
        "funsuite_bgc_np.icsbgc",
        "funsuite_bgc_np.mining",
        "funsuite_bgc_np.starfish",
    ):
        importlib.import_module(mod)

    from funsuite_bgc_np.base import STEP_TOOL_ORDER, registry

    bgc_mining_tools = [t for t in registry.list_tools(step="bgc_mining") if t.name in STEP_TOOL_ORDER["bgc_mining"]]
    tool_names = [t.name for t in bgc_mining_tools]

    # InterProScan and SMIPS left BGC Mining (decision 41, T316): BGC Annotate runs them on the BGC proteins
    expected_order = [
        "antismash",
        "fbgm",
        "funbgcex",
        "cassis",
        "icsbgc",
        "starfish",
        "corefinder",
    ]
    assert tool_names == expected_order
    assert STEP_TOOL_ORDER["bgc_mining"] == expected_order

    # Check resolve_tools_for_step respects canonical ordering even when requested out of order
    resolved = registry.resolve_tools_for_step(
        step="bgc_mining", requested="starfish,cassis,corefinder,antismash"
    )
    assert [t.name for t in resolved] == [
        "antismash",
        "cassis",
        "starfish",
        "corefinder",
    ]


def test_corefinder_tool_bgc_mining_properties() -> None:
    import importlib

    importlib.import_module("funsuite_bgc_np.corefinder")
    from funsuite_bgc_np.base import registry

    tool = registry.get("corefinder")
    assert tool.step == "bgc_mining"
    assert tool.step_name == "BGC Identification"
    assert "corefinder" in tool.name.lower()



def test_resolve_tool_output_dir() -> None:
    from funsuite_bgc_np.base import resolve_tool_output_dir

    # Case 1: already <root>/<sample>/<tool>
    res1 = resolve_tool_output_dir("data/sample_01", "results/sample_01/antismash", "antismash")
    assert res1 == Path("results/sample_01/antismash").resolve()

    # Case 2: output_dir is <root>/<sample>
    res2 = resolve_tool_output_dir("data/sample_01", "results/sample_01", "antismash")
    assert res2 == Path("results/sample_01/antismash").resolve()

    # Case 3: output_dir ends with tool name e.g. results/antismash
    res3 = resolve_tool_output_dir("data/sample_01", "results/antismash", "antismash")
    assert res3 == Path("results/sample_01/antismash").resolve()

    # Case 4: output_dir is generic root e.g. results
    res4 = resolve_tool_output_dir("data/sample_01", "results", "antismash")
    assert res4 == Path("results/sample_01/antismash").resolve()

    # Case 5: input is region file
    res5 = resolve_tool_output_dir("sample_01.region001.gbk", "results", "corefinder")
    assert res5 == Path("results/sample_01/corefinder").resolve()

    # Case 6: input is previous tool output dir
    res6 = resolve_tool_output_dir("results/sample_01/antismash", "results", "corefinder")
    assert res6 == Path("results/sample_01/corefinder").resolve()

    # Case 7: input is dotted accession folder (e.g. NC_007194.1)
    res7 = resolve_tool_output_dir("data/genomes/NC_007194.1", "results", "antismash")
    assert res7 == Path("results/NC_007194.1/antismash").resolve()

    # Case 8: input is dotted accession folder with explicit tool output dir (must not double nest)
    res8 = resolve_tool_output_dir(
        "data/genomes/NC_007194.1", "results/NC_007194.1/antismash", "antismash"
    )
    assert res8 == Path("results/NC_007194.1/antismash").resolve()

    res9 = resolve_tool_output_dir(
        "data/genomes/NC_007194.1", "results/NC_007194.1/corefinder", "corefinder"
    )
    assert res9 == Path("results/NC_007194.1/corefinder").resolve()


def test_discover_bgcs_with_single_and_multiple_tools(tmp_path: Path) -> None:
    sample = tmp_path / "sample_01"
    sample.mkdir()
    (sample / "sample.gbk").touch()

    out_root = tmp_path / "results"

    with (
        patch(
            "funsuite_bgc_np.mining.run_antismash",
            return_value=out_root / "sample_01" / "antismash",
        ) as mock_as,
        patch(
            "funsuite_bgc_np.fbgm.run_fbgm",
            return_value=out_root / "sample_01" / "fbgm",
        ) as mock_fbgm,
        patch(
            "funsuite_bgc_np.funbgcex.run_funbgcex",
            return_value=out_root / "sample_01" / "funbgcex",
        ) as mock_funbgcex,
        patch(
            "funsuite_bgc_np.icsbgc.run_icsbgc",
            return_value=out_root / "sample_01" / "icsbgc",
        ) as mock_icsbgc,
    ):
        # 1. Run antismash only
        single_res = discover_bgcs([sample], output_dir=out_root, tools="antismash")
        assert single_res == [out_root / "sample_01" / "antismash"]
        mock_as.assert_called_once()
        mock_fbgm.assert_not_called()
        mock_funbgcex.assert_not_called()
        mock_icsbgc.assert_not_called()

        mock_as.reset_mock()
        mock_fbgm.reset_mock()
        mock_funbgcex.reset_mock()
        mock_icsbgc.reset_mock()

        # 2. Run both antismash and fbgm
        multi_res = discover_bgcs([sample], output_dir=out_root, tools="antismash,fbgm")
        assert isinstance(multi_res, dict)
        assert "antismash" in multi_res
        assert "fbgm" in multi_res
        mock_as.assert_called_once()
        mock_fbgm.assert_called_once()
        mock_funbgcex.assert_not_called()
        mock_icsbgc.assert_not_called()

        mock_as.reset_mock()
        mock_fbgm.reset_mock()
        mock_funbgcex.reset_mock()
        mock_icsbgc.reset_mock()

        # 3. Run funbgcex
        funbgcex_res = discover_bgcs([sample], output_dir=out_root, tools="funbgcex")
        assert funbgcex_res == [out_root / "sample_01" / "funbgcex"]
        mock_as.assert_not_called()
        mock_fbgm.assert_not_called()
        mock_funbgcex.assert_called_once()
        mock_icsbgc.assert_not_called()

        mock_as.reset_mock()
        mock_fbgm.reset_mock()
        mock_funbgcex.reset_mock()
        mock_icsbgc.reset_mock()

        # 4. Run icsbgc
        icsbgc_res = discover_bgcs([sample], output_dir=out_root, tools="icsbgc")
        assert icsbgc_res == [out_root / "sample_01" / "icsbgc"]
        mock_as.assert_not_called()
        mock_fbgm.assert_not_called()
        mock_funbgcex.assert_not_called()
        mock_icsbgc.assert_called_once()


def test_discover_bgcs_gives_its_cpus_to_the_consolidation_searches(tmp_path: Path) -> None:
    """`mine --cpus` and a web job's cpus also size the DIAMOND and BiG-SCAPE runs made inside
    consolidation (T88; they were a fixed 4 before)."""
    sample = tmp_path / "sample_01"
    sample.mkdir()
    (sample / "sample.gbk").touch()
    out_root = tmp_path / "results"
    (out_root / "sample_01").mkdir(parents=True)
    with (
        patch("funsuite_bgc_np.mining.run_antismash", return_value=out_root / "sample_01" / "antismash") as run,
        patch("funsuite_bgc_np.consolidation.consolidate_sample") as consolidate,
    ):
        discover_bgcs([sample], output_dir=out_root, cpus=6, tools="antismash", consolidate=True)
    assert run.call_args.kwargs["cpus"] == 6
    assert consolidate.call_args.kwargs["mibig_threads"] == 6
    assert consolidate.call_args.kwargs["bigscape_cores"] == 6
    # No time limit is passed: each tool and the consolidation apply their table default.
    assert "timeout_min" not in consolidate.call_args.kwargs


@pytest.mark.parametrize(
    ("module", "function", "key", "setup"),
    [
        ("mining", "run_antismash", "antismash", "genome.gbff"),
        ("fbgm", "run_fbgm", "fbgm", "genome.gbff"),
        ("funbgcex", "run_funbgcex", "funbgcex", "genome.gbk"),
    ],
)
def test_tool_runs_are_bounded_by_their_time_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module: str, function: str, key: str, setup: str
) -> None:
    """The package default is TOOL_TIMEOUTS_MIN[key]; `timeout_min` (`--timeout-min`) replaces
    it, and the limit reaches the run of the upstream command (T88)."""
    import importlib

    from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

    mod = importlib.import_module(f"funsuite_bgc_np.{module}")
    genome = tmp_path / "genome"
    genome.mkdir()
    (genome / setup).write_text("LOCUS       g 10 bp DNA linear\n//\n")
    if module == "mining":
        monkeypatch.setattr(mod, "find_antismash_binaries", lambda: {"antismash": "/env/bin/antismash"})
        # The default profile (`full`, T258) gives antiSMASH's CASSIS the MEME Suite of FUNSUITE_MEME_DIR.
        monkeypatch.setattr(mod, "antismash_meme_binaries", lambda: {"meme": "/meme/bin/meme", "fimo": "/meme/bin/fimo"})
    elif module == "fbgm":
        monkeypatch.setattr(mod, "find_fbgm_script", lambda script=None: tmp_path / "f-bgm.py")
        monkeypatch.setattr(mod, "fbgm_python", lambda: Path("/env/bin/python"))
        monkeypatch.setattr(mod, "fbgm_esm_problems", lambda *_a, **_k: [])  # the 593 MB weights f-bgm.py loads (T589)
    else:
        monkeypatch.setattr(mod, "prepare_funbgcex", lambda **kw: ["funbgcex"])
    limits = []

    def fake_run(cmd, **kwargs):
        limits.append(kwargs["limit"])
        raise RuntimeError("stop after the command")

    monkeypatch.setattr(mod, "run_process", fake_run)
    for timeout_min, expected in ((None, TOOL_TIMEOUTS_MIN[key]), (7.5, 7.5)):
        with pytest.raises(RuntimeError, match="stop after the command"):
            getattr(mod, function)(genome, output_dir=tmp_path / f"results-{timeout_min}", timeout_min=timeout_min)
        assert limits[-1].minutes == expected
        assert f"timeouts.{key}" in limits[-1].setting


_ANTISMASH_FOUND = {
    "antismash": "/envs/funsuite-antismash/bin/antismash",
    "download-antismash-databases": "/envs/funsuite-antismash/bin/download-antismash-databases",
}


def _fake_meme_bin(root: Path, meme: str = "4.11.2", fimo: str = "4.11.2") -> Path:
    """A MEME Suite bin/ whose programs print ``meme`` / ``fimo`` as their version (T257, T258)."""
    bin_dir = root / "funsuite-meme" / "bin"
    bin_dir.mkdir(parents=True)
    for name, version in (("meme", meme), ("fimo", fimo)):
        (bin_dir / name).write_text(f"#!/bin/sh\necho {version}\n")
        (bin_dir / name).chmod(0o755)
    return bin_dir


def test_check_tool_health_antismash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # The default profile (`full`, T258) runs antiSMASH's CASSIS: its MEME Suite is part of antiSMASH's health.
    monkeypatch.setenv("FUNSUITE_MEME_DIR", str(_fake_meme_bin(tmp_path)))
    with (
        patch("funsuite_bgc_np.setup_tools.find_antismash_binaries", return_value=_ANTISMASH_FOUND),
        patch("funsuite_bgc_np.setup_tools.antismash_binaries_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.antismash_python", return_value=Path("/envs/funsuite-antismash/bin/python")),
        patch(
            "funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=True
        ),
        patch("funsuite_bgc_np.kcb_mibig5.newest_database_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_nrpys_import", return_value=None) as nrpys,
    ):
        health = check_tool_health("antismash")
        assert health["ready"] is True
        assert health["assets"]["knownclusterblast_mibig5"] is True
        assert health["binaries"]["antismash"] is True
        assert health["assets"]["databases"] is True
        assert health["packages"]["nrpys"] is True
        assert health["binaries"]["meme"] is True and health["binaries"]["fimo"] is True
        assert health["versions"] == {"meme": "4.11.2", "fimo": "4.11.2"}
        # nrpys is probed in antiSMASH's own interpreter, not in this environment.
        nrpys.assert_called_once_with(Path("/envs/funsuite-antismash/bin/python"))

    missing = dict.fromkeys(_ANTISMASH_FOUND)
    with (
        patch("funsuite_bgc_np.setup_tools.find_antismash_binaries", return_value=missing),
        patch(
            "funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=False
        ),
        patch("funsuite_bgc_np.setup_tools.check_nrpys_import", return_value=None) as nrpys,
    ):
        health = check_tool_health("antismash")
        assert health["ready"] is False
        assert len(health["errors"]) >= 2
        assert any("funsuite-antismash" in err for err in health["errors"])
        assert health["binaries"]["antismash"] is False
        nrpys.assert_not_called()  # nothing to probe without antiSMASH


@pytest.mark.parametrize("meme", [None, "4.12.0"])
def test_check_tool_health_antismash_verifies_the_meme_of_its_cassis_for_the_profile_that_runs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, meme: str | None
) -> None:
    """T258: `full` (the default, also of setup, --check-only and a web job) needs the MEME Suite 4.11.2 of
    FUNSUITE_MEME_DIR; comprehensive, standard and minimal run no CASSIS and do not; an unknown profile is not ready."""
    from funsuite_bgc_np.setup_tools import check_tool_health, ensure_tool_ready

    if meme is None:
        monkeypatch.setenv("PATH", str(tmp_path / "nothing-here"))
    else:
        monkeypatch.setenv("FUNSUITE_MEME_DIR", str(_fake_meme_bin(tmp_path, meme=meme)))
    with (
        patch("funsuite_bgc_np.setup_tools.find_antismash_binaries", return_value=_ANTISMASH_FOUND),
        patch("funsuite_bgc_np.setup_tools.antismash_binaries_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.antismash_python", return_value=Path("/envs/funsuite-antismash/bin/python")),
        patch("funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=True),
        patch("funsuite_bgc_np.kcb_mibig5.newest_database_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_nrpys_import", return_value=None),
    ):
        for profile in (None, "full"):
            health = check_tool_health("antismash", annotation_profile=profile)
            assert health["ready"] is False
            expected = "not on PATH or in FUNSUITE_MEME_DIR" if meme is None else "is MEME 4.12.0"
            assert any(expected in error for error in health["errors"]), health["errors"]
        with pytest.raises(RuntimeError, match="Tool 'antismash' failed pre-flight verification"):
            ensure_tool_ready("antismash")
        for profile in ("comprehensive", "standard", "minimal"):
            health = check_tool_health("antismash", annotation_profile=profile)
            assert health["ready"] is True, health["errors"]
            assert "meme" not in health["binaries"] and "versions" not in health
            ensure_tool_ready("antismash", annotation_profile=profile)
        unknown = check_tool_health("antismash", annotation_profile="everything")
        assert unknown["ready"] is False and any("Unknown antiSMASH annotation profile" in e for e in unknown["errors"])
    with pytest.raises(ValueError, match="annotation_profile does not apply"):
        check_tool_health("fbgm", annotation_profile="full")


def test_check_tool_health_antismash_reports_broken_nrpys_without_installing() -> None:
    """A broken nrpys build is a pre-flight failure, never repaired with pip (T05)."""
    from funsuite_bgc_np.setup_tools import check_tool_health

    with (
        patch("funsuite_bgc_np.setup_tools.find_antismash_binaries", return_value=_ANTISMASH_FOUND),
        patch("funsuite_bgc_np.setup_tools.antismash_binaries_problem", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=True
        ),
        patch(
            "funsuite_bgc_np.setup_tools.check_nrpys_import",
            return_value="nrpys (antiSMASH NRPS/PKS predictor) cannot be imported: dlopen",
        ),
        patch("subprocess.run") as run,
    ):
        health = check_tool_health("antismash")

    assert health["ready"] is False
    assert health["packages"]["nrpys"] is False
    assert any("nrpys" in err for err in health["errors"])
    run.assert_not_called()


def test_check_tool_health_corefinder(tmp_path: Path) -> None:
    from funsuite_bgc_np.corefinder import ESM_FILES, esm_snapshot_dir
    from funsuite_bgc_np.setup_tools import check_tool_health

    packages_present = patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=MagicMock()
    )
    assets_here = patch(
        "funsuite_bgc_np.setup_tools.corefinder_assets_dir", return_value=tmp_path
    )
    pin_ok = patch("funsuite_bgc_np.setup_tools.transformers_pin_error", return_value=None)

    # Incomplete assets: source, classifier and ESM-2 snapshot are all reported
    with assets_here, packages_present, pin_ok:
        health = check_tool_health("corefinder")
        assert health["ready"] is False
        assert health["assets"] == {"source": False, "model": False, "esm2": False}
        assert any("ESM-2 embedder snapshot missing" in err for err in health["errors"])

    # Complete assets (the layout funsuite setup produces)
    (tmp_path / "source").mkdir(parents=True)
    (tmp_path / "source" / "main.py").touch()
    classifier = tmp_path / "model" / "corefinder_model"
    classifier.mkdir(parents=True)
    (classifier / "config.json").touch()
    (classifier / "pytorch_model.bin").touch()
    snapshot = esm_snapshot_dir(tmp_path)
    snapshot.mkdir(parents=True)
    for name in ESM_FILES:
        (snapshot / name).touch()

    with assets_here, packages_present, pin_ok:
        health = check_tool_health("corefinder")
        assert health["ready"] is True
        assert health["assets"] == {"source": True, "model": True, "esm2": True}
        assert health["packages"]["pandas"] is True
        assert health["packages"]["setuptools<81"] is True

    # An unpinned transformers (>=5) is a pre-flight failure even with every asset present
    with (
        assets_here,
        packages_present,
        patch(
            "funsuite_bgc_np.setup_tools.transformers_pin_error",
            return_value="transformers 5.16.1 is installed, but CoreFinder is pinned to transformers<5",
        ),
    ):
        health = check_tool_health("corefinder")
        assert health["ready"] is False
        assert any("pinned to transformers<5" in err for err in health["errors"])


def test_check_tool_health_fbgm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import funsuite_bgc_np.fbgm as fbgm_module
    from funsuite_bgc_np.setup_tools import check_tool_health

    monkeypatch.setenv("FUNSUITE_FBGM_DIR", str(tmp_path))
    monkeypatch.delenv("FBGM_SCRIPT", raising=False)
    monkeypatch.setattr(fbgm_module, "_find_augustus_config_path", lambda: "/aug/config")
    find_spec = patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=MagicMock()
    )

    with find_spec:
        health = check_tool_health("fbgm")
    assert health["ready"] is False
    assert health["assets"]["source"] is False

    # The layout `funsuite bootstrap-fbgm` leaves: pinned clone with the compatibility edits,
    # Figshare model and Pfam files linked beside f-bgm.py.
    source = tmp_path / "source"
    (source / "src" / "input_processing").mkdir(parents=True)
    (source / "f-bgm.py").touch()
    for relative, _old, new in fbgm_module.FBGM_COMPAT_PATCHES:
        (source / relative).write_text(new, encoding="utf-8")
    model = source / "model" / "f-BGM"
    model.mkdir(parents=True)
    for name in fbgm_module.FBGM_MODEL_FILES:
        (model / name).touch()
    for index in range(fbgm_module.FBGM_SUBMODELS):
        (model / str(index)).mkdir()
    (source / "external_file").mkdir()
    for name in fbgm_module.FBGM_EXTERNAL_FILES:
        (source / "external_file" / name).touch()

    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: "0" * 40)
    with find_spec:
        health = check_tool_health("fbgm")
    assert health["ready"] is False  # clone not at the pinned commit
    assert health["assets"]["model"] is True
    assert any("not the pinned" in error for error in health["errors"])

    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: fbgm_module.FBGM_COMMIT)
    # f-bgm.py loads the ESM-2 150M weights from torch's hub cache and would download them during a run: no weights, not ready (T589)
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "torch"))
    with find_spec:
        health = check_tool_health("fbgm")
    assert health["ready"] is False and health["assets"]["esm2_150M"] is False
    assert health["assets"]["source"] is True and health["assets"]["model"] is True
    assert any("funsuite setup --tools fbgm" in error for error in health["errors"])

    hub = tmp_path / "torch" / "hub" / "checkpoints"
    hub.mkdir(parents=True)
    for name, (_url, size, _digest) in fbgm_module.FBGM_ESM_FILES.items():
        with (hub / name).open("wb") as handle:
            handle.truncate(size)  # sparse: the right size, not 593 MB of disk
    (model / "esm_config.json").write_text(f'{{"pretrained_model_name": "{fbgm_module.FBGM_ESM_MODEL}"}}')
    with find_spec:
        health = check_tool_health("fbgm")
    assert health["ready"] is True and health["assets"]["esm2_150M"] is True


def test_check_tool_health_funbgcex(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing binaries or assets
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.funbgcex_package_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_funbgcex_assets", return_value=False),
    ):
        health = check_tool_health("funbgcex")
        assert health["ready"] is False
        assert len(health["errors"]) >= 3
        assert health["assets"]["databases"] is False

    # Package absent (root env): its wheel carries the databases, so only the package is
    # reported; `funsuite setup` verifies the tool inside workflow/envs/funbgcex.yaml (T47).
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.funbgcex_package_problem",
            return_value="FunBGCeX package (funbgcex==1.0.1) is not installed.",
        ),
        patch("funsuite_bgc_np.setup_tools.check_funbgcex_assets") as assets_check,
    ):
        health = check_tool_health("funbgcex")
        assert health["ready"] is False
        assert health["packages"]["funbgcex"] is False
        assert "databases" not in health["assets"]
        assets_check.assert_not_called()

    # When all present
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.funbgcex_package_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_funbgcex_assets", return_value=True),
    ):
        health = check_tool_health("funbgcex")
        assert health["ready"] is True


def test_check_tool_health_icsbgc(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing assets
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.check_icsbgc_assets", return_value=False),
    ):
        health = check_tool_health("icsbgc")
        assert health["ready"] is False
        assert len(health["errors"]) >= 1

    # Assets present, nothing on PATH: NOT ready. cassis.pl delimits every anchor (T36), so
    # the CASSIS stack (clone, perl + modules, meme/fimo) is part of the gate, like for
    # `cassis`; `hmmpress` stays informational.
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_icsbgc_assets", return_value=True),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_meme_script", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.find_meme_binaries",
            return_value={"meme": None, "fimo": None},
        ),
    ):
        health = check_tool_health("icsbgc")
        assert health["ready"] is False
        assert health["binaries"] == {"perl": False, "meme": False, "fimo": False, "hmmpress": False}
        assert health["assets"]["models_and_databases"] is False
        assert any("CASSIS clone" in e for e in health["errors"])
        assert any("'perl'" in e for e in health["errors"])
        assert any("'meme'" in e for e in health["errors"]) and any("'fimo'" in e for e in health["errors"])

    # When all present
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_icsbgc_assets", return_value=True),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_script",
            return_value=Path("/repo/third_party/cassis/cassis.pl"),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_meme_script",
            return_value=Path("/repo/third_party/cassis/cassis_meme.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch(
            "funsuite_bgc_np.setup_tools.find_meme_binaries",
            return_value={"meme": "/bin/meme", "fimo": "/bin/fimo"},
        ),
        patch(
            "funsuite_bgc_np.setup_tools.meme_suite_versions",
            return_value={"meme": "4.11.2", "fimo": "4.11.2"},
        ),
    ):
        # The antiSMASH databases' pressed Pfam-A.hmm flags the flanking genes (T309): the unit tier has none.
        health = check_tool_health("icsbgc")
        assert health["ready"] is False and health["assets"]["antismash_pfam"] is False
        assert [e for e in health["errors"] if e.startswith("Flanking-gene flags:")] == health["errors"]
        with patch("funsuite_bgc_np.setup_tools.flank_pfam_problem", return_value=None):
            health = check_tool_health("icsbgc")
        assert health["ready"] is True
        assert health["errors"] == []
        assert health["binaries"] == {"perl": True, "meme": True, "fimo": True, "hmmpress": True}
        assert health["assets"]["perl_modules"] is True
        assert health["assets"]["antismash_pfam"] is True


def test_check_tool_health_cassis(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing assets
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_meme_script", return_value=None),
    ):
        health = check_tool_health("cassis")
        assert health["ready"] is False
        assert len(health["errors"]) >= 1

    # Assets present but MEME/FIMO absent: not ready
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_script",
            return_value=Path("/opt/cassis/cassis.pl"),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_meme_script",
            return_value=Path("/opt/cassis/cassis_meme.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
    ):
        health = check_tool_health("cassis")
        assert health["ready"] is False
        # T32: the CASSIS gate needs perl (cassis.pl) and the MEME Suite.
        assert health["binaries"] == {"perl": False, "meme": False, "fimo": False}
        assert any("'fimo'" in err for err in health["errors"])

    # When all present (T32: clone with both scripts, perl with every module, meme/fimo)
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_script",
            return_value=Path("/opt/cassis/cassis.pl"),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_meme_script",
            return_value=Path("/opt/cassis/cassis_meme.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
        patch(
            "funsuite_bgc_np.setup_tools.meme_suite_versions",
            return_value={"meme": "4.11.2", "fimo": "4.11.2"},
        ),
    ):
        health = check_tool_health("cassis")
        assert health["ready"] is True
        assert health["binaries"] == {"perl": True, "meme": True, "fimo": True}


#: ``check_interproscan`` results for the SMIPS gate tests (the checks themselves are covered in
#: tests/test_interproscan.py).
_IPR_READY: dict[str, list[str]] = {
    "interproscan_pipeline": [],
    "interproscan_data": [],
    "interproscan_containers": [],
    "interproscan_licensed": [],
    "nextflow": [],
}
_IPR_MISSING: dict[str, list[str]] = {
    **_IPR_READY,
    "interproscan_pipeline": [
        (
            "InterProScan 6.0.3.0 not installed in /repo/third_party/interproscan-6.0.3.0 ... "
            "(--interproscan-tsv)"
        )
    ],
}


def test_check_tool_health_smips_requires_perl_smips_pl_and_interproscan() -> None:
    """T35/T80: the SMIPS gate is perl (< 5.24) loading and compiling smips.pl, plus InterProScan 6."""
    from funsuite_bgc_np.setup_tools import check_tool_health

    # Nothing on PATH, no clone: every piece reported, none silently skipped
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.upstream_smips_script", return_value=None),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_interproscan", return_value=_IPR_MISSING),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": False, "nextflow": True}
    assert health["assets"]["models_and_databases"] is False
    assert health["assets"]["interproscan_pipeline"] is False
    assert "interproscan_data" not in health["assets"]  # not evaluated without an install
    assert any("third_party/smips/smips.pl" in err for err in health["errors"])
    assert any("'perl'" in err and "smips.yaml" in err for err in health["errors"])
    assert any("InterProScan 6.0.3.0 not installed" in err and "--interproscan-tsv" in err for err in health["errors"])

    # perl present but too new for smips.pl: the compile diagnostic is the error
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_smips_script",
            return_value=Path("/opt/smips/smips.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/opt/perl5.34/bin/perl"),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch(
            "funsuite_bgc_np.setup_tools.smips_pl_compile_error",
            return_value="Experimental keys on scalar is now forbidden at smips.pl line 515.",
        ),
        patch("funsuite_bgc_np.setup_tools.check_interproscan", return_value=_IPR_READY),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": True, "nextflow": True}
    assert health["assets"]["smips_pl_compiles"] is False
    assert any("keys on scalar" in err and "5.24" in err for err in health["errors"])

    # Missing modules are named, and InterProScan is required for readiness
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_smips_script",
            return_value=Path("/opt/smips/smips.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/opt/perl/bin/perl"),
        patch(
            "funsuite_bgc_np.setup_tools.check_cassis_perl_modules",
            return_value=["Sort::Naturally", "Text::Autoformat"],
        ),
        patch("funsuite_bgc_np.setup_tools.check_interproscan", return_value=_IPR_MISSING),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert health["assets"]["perl_modules"] is False
    assert any("Sort::Naturally, Text::Autoformat" in err for err in health["errors"])

    # Everything present
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_smips_script",
            return_value=Path("/opt/smips/smips.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/opt/perl/bin/perl"),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch("funsuite_bgc_np.setup_tools.smips_pl_compile_error", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_interproscan", return_value=_IPR_READY),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is True
    assert health["errors"] == []
    assert health["binaries"] == {"perl": True, "nextflow": True}
    assert health["assets"] == {
        "models_and_databases": True,
        "perl_modules": True,
        "smips_pl_compiles": True,
        "interproscan_pipeline": True,
        "interproscan_data": True,
        "interproscan_containers": True,
    }

    # T80: the release, the data, the images and Nextflow are each part of the gate
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_smips_script",
            return_value=Path("/opt/smips/smips.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/opt/perl/bin/perl"),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch("funsuite_bgc_np.setup_tools.smips_pl_compile_error", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.check_interproscan",
            return_value={
                "interproscan_pipeline": ["The InterProScan pipeline in /opt/ipr has release 6.0.1"],
                "interproscan_data": ["InterPro 110.0 data missing (/opt/ipr/data/...)"],
                "interproscan_containers": ["InterProScan images missing: interpro/hmmer:3.3"],
                "nextflow": ["'/usr/bin/nextflow' is Nextflow 24.10.5"],
            },
        ),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": True, "nextflow": False}
    assert health["assets"]["interproscan_pipeline"] is False
    assert health["assets"]["interproscan_data"] is False
    assert health["assets"]["interproscan_containers"] is False
    assert health["errors"] == [
        "The InterProScan pipeline in /opt/ipr has release 6.0.1",
        "InterPro 110.0 data missing (/opt/ipr/data/...)",
        "InterProScan images missing: interpro/hmmer:3.3",
        "'/usr/bin/nextflow' is Nextflow 24.10.5",
    ]


def test_check_tool_health_starfish_requires_toolkit_binaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    monkeypatch.delenv("FUNSUITE_STARFISH_ENV", raising=False)  # PATH lookup (T79)
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_starfish_assets", return_value=True),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
    ):
        health = check_tool_health("starfish")
        assert health["ready"] is False
        assert health["binaries"]["starfish"] is False
        # T30: the binaries starfish annotate checks for (main/annotate:85) all gate;
        # cnef (flank) and blastn (insert/extend) are out of the single-genome scope.
        assert set(health["binaries"]) == {"starfish", "metaeuk", "hmmsearch", "bedtools"}
        assert [err.split(". ", 1)[0] for err in health["errors"]] == [
            "starfish requires starfish, metaeuk, hmmsearch, bedtools on PATH"
        ]

    # Only the out-of-scope binaries missing: still ready
    def which_core_only(binary: str) -> str | None:
        return "/bin/" + binary if binary in ("starfish", "metaeuk", "hmmsearch", "bedtools") else None

    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_starfish_assets", return_value=True),
        patch("funsuite_bgc_np.setup_tools.shutil.which", side_effect=which_core_only),
    ):
        health = check_tool_health("starfish")
        assert health["ready"] is True
        assert "cnef" not in health["binaries"] and "blastn" not in health["binaries"]


def test_check_tool_health_mibig_blast_requires_diamond(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    dmnd = tmp_path / "proteins.dmnd"
    clusters = tmp_path / "clusters.txt"
    dmnd.touch()
    clusters.touch()

    def which_blastp_only(binary: str) -> str | None:
        return "/bin/blastp" if binary == "blastp" else None

    with (
        patch(
            "funsuite_bgc_np.mibig_blast.find_mibig_database",
            return_value=(dmnd, None, clusters),
        ),
        patch("funsuite_bgc_np.mibig_blast.resolve_binary", side_effect=which_blastp_only),
    ):
        health = check_tool_health("mibig_blast")
        assert health["ready"] is False
        assert health["binaries"] == {"diamond": False, "blastp": True}
        assert any("'diamond'" in err for err in health["errors"])

    with (
        patch(
            "funsuite_bgc_np.mibig_blast.find_mibig_database",
            return_value=(dmnd, None, clusters),
        ),
        patch("funsuite_bgc_np.mibig_blast.resolve_binary", return_value="/bin/tool"),
        patch("funsuite_bgc_np.kcb_mibig5.resolved_database_problem", return_value=None),
    ):
        health = check_tool_health("mibig_blast")
        assert health["ready"] is True


def test_check_tool_health_stachelhaus_nn_requires_the_pinned_reference_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stachelhaus_table
) -> None:
    """The ``stachelhaus_nn`` id is the FunSuite matcher: its only asset is MASPR's reference table,
    downloaded at setup (T72), which must carry the pinned sha256 and 21 fields per row.

    (``maspr`` is the upstream predictor since T37; see tests/test_maspr.py.)
    """
    from funsuite_bgc_np import chemical_structure
    from funsuite_bgc_np.setup_tools import check_tool_health

    monkeypatch.setenv(chemical_structure.STACHELHAUS_NN_DIR_VAR, str(tmp_path))
    table = tmp_path / "adomain_context_training_data.tsv"

    health = check_tool_health("stachelhaus_nn")  # nothing installed
    assert health["ready"] is False
    assert health["assets"] == {"reference_tsv": False}
    assert health["packages"] == {}  # no torch / fair-esm / weights are required
    assert "not found" in health["errors"][0]
    assert "funsuite setup --tools stachelhaus_nn" in health["errors"][0]

    table.write_text(stachelhaus_table(), encoding="utf-8")  # well-formed, but not the published table
    health = check_tool_health("stachelhaus_nn")
    assert health["ready"] is False
    assert f"not the pinned {chemical_structure.STACHELHAUS_REFERENCE_SHA256}" in health["errors"][0]
    assert "funsuite setup --tools stachelhaus_nn" in health["errors"][0]

    monkeypatch.setattr(chemical_structure, "STACHELHAUS_REFERENCE_SHA256", chemical_structure.file_sha256(table))
    health = check_tool_health("stachelhaus_nn")
    assert health["ready"] is True
    assert health["assets"] == {"reference_tsv": True}

    table.write_text(stachelhaus_table() + "PLSAVPILSESERQQ\n", encoding="utf-8")  # a truncated row
    monkeypatch.setattr(chemical_structure, "STACHELHAUS_REFERENCE_SHA256", chemical_structure.file_sha256(table))
    health = check_tool_health("stachelhaus_nn")
    assert health["ready"] is False
    assert "line 5 has 1 fields; expected 21" in health["errors"][0]


def test_check_tool_health_raichu_requires_packages() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    with patch("funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None):
        health = check_tool_health("raichu")
        assert health["ready"] is False
        assert set(health["packages"]) == {"raichu", "pikachu-chem", "timeout-decorator"}

    with patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=MagicMock()
    ):
        assert check_tool_health("raichu")["ready"] is True


def test_check_tool_health_unknown_tool_is_not_ready() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("no-such-tool")
    assert health["ready"] is False
    assert "Unknown tool" in health["errors"][0]


def test_npclassifier_is_a_known_chemical_classification_tool_gated_on_its_local_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T191: NP-Classifier runs locally, so its gate is the clone, the models and the helper
    environment (no settings, no network); a host without them is not ready and is told to run
    `funsuite setup --tools npclassifier`."""
    from funsuite_bgc_np.setup_tools import (
        KNOWN_TOOLS,
        REST_SETTINGS_TOOLS,
        check_tool_health,
        required_tools_for_step,
    )

    assert "npclassifier" in KNOWN_TOOLS and "npclassifier" not in REST_SETTINGS_TOOLS
    # CHAMOIS (T51) is opt-in (decision 15, T101) and BGC-MAC is opt-in too (decision 55, T455): Chemical Classification verifies each only
    # when the run asks for it.
    assert required_tools_for_step("chemical_classification") == ["npclassifier", "classyfire"]
    assert required_tools_for_step("chemical_classification", bgc_mac=True) == ["bgc_mac_map", "npclassifier", "classyfire"]
    assert required_tools_for_step("chemical_classification", chamois=True) == ["npclassifier", "classyfire", "chamois"]
    assert required_tools_for_step("chemical_classification", bgc_mac=True, chamois=True) == [
        "bgc_mac_map", "npclassifier", "classyfire", "chamois"
    ]
    assert required_tools_for_step("chemical_classification", bgc_mac=True, skip_npclassifier=True) == ["bgc_mac_map", "classyfire"]
    assert required_tools_for_step("chemical_classification", skip_npclassifier=True) == ["classyfire"]
    assert required_tools_for_step("chemical_classification", skip_npclassifier=True, skip_classyfire=True) == []
    with pytest.raises(TypeError):
        required_tools_for_step("chemical_classification", skip_bgc_mac=True)  # the pre-decision-55 spelling is gone
    with pytest.raises(TypeError):
        required_tools_for_step("chemical_classification", skip_chamois=True)  # the old spelling is gone

    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_DIR", str(empty))
    monkeypatch.delenv("FUNSUITE_NPCLASSIFIER_ENV", raising=False)
    with patch("funsuite_bgc_np.npclassifier.importlib.util.find_spec", return_value=None):  # not inside the helper env
        health = check_tool_health("npclassifier")
    assert health["ready"] is False
    assert health["assets"] == {"upstream_clone": False, "models": False}
    assert health["binaries"] == {"npclassifier_env_python": False}
    errors = "\n".join(health["errors"])
    assert "funsuite setup --tools npclassifier" in errors
    assert "FUNSUITE_NPCLASSIFIER_DIR names this directory" in errors  # a wrong override is named, never replaced
    assert "FUNSUITE_NPCLASSIFIER_ENV is not set here" in errors


def test_classyfire_is_a_known_chemical_classification_tool_with_a_local_only_gate(tmp_path) -> None:
    """The ClassyFire adapter is gated on rdkit, the host URLs and a writable cache, never on the network."""
    pytest.importorskip("rdkit")
    from funsuite_bgc_np.classyfire import ClassyFireConfig, check_classyfire_health
    from funsuite_bgc_np.setup_tools import (
        KNOWN_TOOLS,
        bootstrap_tool,
        check_tool_health,
    )

    assert "classyfire" in KNOWN_TOOLS
    with patch("funsuite_bgc_np.classyfire.urllib_transport", side_effect=AssertionError("no network in pre-flight")):
        ok = check_tool_health("classyfire")
        assert ok["ready"] is True, ok["errors"]
        assert ok["packages"] == {"rdkit": True}
        assert ok["assets"] == {"mirror": True, "endpoint": True, "cache_dir": True}
        bad_url = check_classyfire_health(ClassyFireConfig(endpoint="ftp://nowhere", cache_dir=tmp_path))
        assert bad_url["ready"] is False
        assert "classyfire.endpoint" in bad_url["errors"][0]
        no_mirror = check_classyfire_health(ClassyFireConfig(mirror="", cache_dir=tmp_path))
        assert no_mirror["ready"] is True and no_mirror["assets"]["mirror"] is None
        blocker = tmp_path / "not-a-dir"
        blocker.write_text("x")
        bad_cache = check_classyfire_health(ClassyFireConfig(cache_dir=blocker / "cache"))
        assert bad_cache["ready"] is False
        assert "cache directory" in bad_cache["errors"][0]
        with patch("funsuite_bgc_np.classyfire.importlib.util.find_spec", return_value=None):
            no_rdkit = check_classyfire_health(ClassyFireConfig(cache_dir=tmp_path))
        assert no_rdkit["ready"] is False and no_rdkit["packages"] == {"rdkit": False}
        assert "rdkit" in no_rdkit["errors"][0]

    # Setup probes reachability once (network allowed at installation); nothing is downloaded.
    probe_calls: list[str] = []

    def fake_probe(config=None, *, transport=None, timeout_s=15.0):
        probe_calls.append("probe")
        return {"https://cfb.fiehnlab.ucdavis.edu": {"reachable": False, "status": None, "message": "unreachable: offline"}}

    with patch("funsuite_bgc_np.classyfire.check_classyfire_reachability", side_effect=fake_probe):
        assert bootstrap_tool("classyfire") is True
    assert probe_calls == ["probe"]


def test_pipeline_step_names_are_known_and_checkable() -> None:
    from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, check_tool_health

    for name in ("chemical_structure", "chemical_classification", "bioactivity_properties", "consolidate", "maspr", "stachelhaus_nn"):
        assert name in KNOWN_TOOLS

    with patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
    ):
        bio = check_tool_health("bioactivity_properties")
        assert bio["ready"] is False
        assert bio["packages"] == {"pikachu-chem": False, "rdkit": False}
        cons = check_tool_health("consolidate")
        assert cons["ready"] is False
        assert set(cons["packages"]) == {"biopython", "pydantic"}

    with patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=MagicMock()
    ):
        assert check_tool_health("bioactivity_properties")["ready"] is True
        assert check_tool_health("consolidate")["ready"] is True


def test_composite_step_health_fails_when_any_component_fails() -> None:
    from funsuite_bgc_np.setup_tools import _composite_health

    def fake_health(name: str) -> dict:
        ready = name != "maspr"
        return {
            "name": name,
            "ready": ready,
            "binaries": {},
            "packages": {name: True},
            "assets": {},
            "errors": [] if ready else ["reference table missing"],
        }

    with patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=fake_health):
        health = _composite_health("chemical_structure", ["maspr", "raichu", "bgc_mac_map"])
        assert health["ready"] is False
        assert health["components"] == {"maspr": False, "raichu": True, "bgc_mac_map": True}
        assert health["errors"] == ["[maspr] reference table missing"]
        assert set(health["packages"]) == {"maspr", "raichu", "bgc_mac_map"}

        health = _composite_health("chemical_classification", ["bgc_mac_map"])
        assert health["ready"] is True


def test_required_tools_for_step() -> None:
    from funsuite_bgc_np.setup_tools import required_tools_for_step

    assert required_tools_for_step("chemical_structure") == ["stachelhaus_nn", "raichu", "bgc_mac_map"]
    # MASPR alone: no RAIChU, hence no SMILES for BGC-MAP (T37)
    assert required_tools_for_step("chemical_structure", engine="maspr") == ["maspr"]
    assert required_tools_for_step("chemical_structure", engine="maspr", skip_raichu=True) == ["maspr"]
    assert required_tools_for_step("chemical_structure", engine="raichu") == ["raichu", "bgc_mac_map"]
    assert required_tools_for_step("chemical_structure", engine="antismash", skip_bgc_map=True) == []
    assert required_tools_for_step("chemical_structure", skip_raichu=True, skip_bgc_map=True) == ["stachelhaus_nn"]
    # CHAMOIS (T51) joins Chemical Classification only when the run asks for it (opt-in, decision 15, T101).
    assert required_tools_for_step("chemical_classification") == ["npclassifier", "classyfire"]
    assert required_tools_for_step("chemical_classification", bgc_mac=True, chamois=True) == ["bgc_mac_map", "npclassifier", "classyfire", "chamois"]
    assert required_tools_for_step("chemical_classification", chamois=True) == ["npclassifier", "classyfire", "chamois"]
    assert required_tools_for_step("chemical_classification", skip_npclassifier=True, chamois=True) == ["classyfire", "chamois"]
    assert required_tools_for_step(
        "chemical_classification", skip_npclassifier=True, skip_classyfire=True, chamois=True
    ) == ["chamois"]
    assert required_tools_for_step("chemical_classification", skip_npclassifier=True, skip_classyfire=True) == []
    # Deep-PK is opt-in (decision 15, T95): a run that sends nothing has nothing to verify.
    assert required_tools_for_step("bioactivity_properties") == ["bioactivity_properties", "admet_ai"]
    assert required_tools_for_step("bioactivity_properties", skip_admet_ai=True) == ["bioactivity_properties"]
    assert required_tools_for_step("bioactivity_properties", deeppk=True) == ["bioactivity_properties", "admet_ai", "deeppk"]
    assert required_tools_for_step("bioactivity_properties", skip_admet_ai=True, deeppk=True) == ["bioactivity_properties", "deeppk"]
    with pytest.raises(TypeError):
        required_tools_for_step("bioactivity_properties", skip_deeppk=True)  # the old spelling is gone
    with pytest.raises(ValueError):
        required_tools_for_step("bgc_mining")


def test_bootstrap_tool_has_explicit_branches_and_no_fallthrough() -> None:
    from funsuite_bgc_np.setup_tools import bootstrap_tool

    with patch("funsuite_bgc_np.setup_tools.bootstrap_maspr") as mock_maspr:
        assert bootstrap_tool("maspr") is True
        mock_maspr.assert_called_once_with(reporter=None)

    with patch("funsuite_bgc_np.setup_tools.bootstrap_stachelhaus_nn") as mock_nn:
        assert bootstrap_tool("stachelhaus_nn") is True
        mock_nn.assert_called_once_with(reporter=None)

    with patch("funsuite_bgc_np.setup_tools.bootstrap_raichu") as mock_raichu:
        assert bootstrap_tool("raichu") is True
        mock_raichu.assert_called_once_with(reporter=None)

    with (
        patch("funsuite_bgc_np.setup_tools.bootstrap_maspr") as mock_maspr,
        patch("funsuite_bgc_np.setup_tools.bootstrap_stachelhaus_nn") as mock_nn,
        patch("funsuite_bgc_np.setup_tools.bootstrap_raichu") as mock_raichu,
        patch("funsuite_bgc_np.bgc_mac_map.bootstrap_bgc_mac_map") as mock_mac,
    ):
        assert bootstrap_tool("chemical_structure") is True
        mock_nn.assert_called_once()
        mock_raichu.assert_called_once()
        mock_mac.assert_called_once()
        mock_maspr.assert_not_called()  # the ensemble engine never needs the MASPR server

    with pytest.raises(ValueError, match="Cannot bootstrap unknown tool 'no-such-tool'"):
        bootstrap_tool("no-such-tool")


def test_stachelhaus_reference_is_pinned_to_the_published_maspr_table() -> None:
    """URL, commit, checksum and size of the table setup downloads (T72, decision 8)."""
    from funsuite_bgc_np import chemical_structure
    from funsuite_bgc_np.setup_tools import SETUP_STEP_BY_TOOL

    assert chemical_structure.STACHELHAUS_REFERENCE_URL == (
        "https://raw.githubusercontent.com/abhinadduri/MASPR/"
        "bf975f77b379245e0a98dbe17079389da80dbe99/adomain_context_training_data.tsv"
    )
    assert chemical_structure.STACHELHAUS_REFERENCE_SHA256 == "412e2879d9d92ecf40d08372176acc07b96927349e0cc129f63a7aeb3ed93b31"
    assert chemical_structure.STACHELHAUS_REFERENCE_RECORDS == 2293
    # The default engine's table needs nothing of the heavy `maspr` step (clone, ESM-2, helper env).
    assert SETUP_STEP_BY_TOOL["stachelhaus_nn"].requires == ()
    assert SETUP_STEP_BY_TOOL["stachelhaus_nn"].after == ()
    # No part of the table ships in the package any more.
    package = Path(chemical_structure.__file__).parent
    assert not (package / "data" / "maspr").exists()
    assert not list(package.rglob("adomain_*.tsv"))


def test_bootstrap_stachelhaus_nn_downloads_the_pinned_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stachelhaus_table
) -> None:
    """Setup fetches the table through a ``.part`` file and keeps it with the pinned sha256."""
    import hashlib
    import io

    from funsuite_bgc_np import chemical_structure
    from funsuite_bgc_np.setup_tools import bootstrap_stachelhaus_nn, check_tool_health

    published = stachelhaus_table().encode()
    monkeypatch.setenv(chemical_structure.STACHELHAUS_NN_DIR_VAR, str(tmp_path / "assets"))
    monkeypatch.setattr(chemical_structure, "STACHELHAUS_REFERENCE_SHA256", hashlib.sha256(published).hexdigest())
    target = tmp_path / "assets" / "adomain_context_training_data.tsv"

    reporter = MagicMock()
    with patch("funsuite_bgc_np.setup_tools.urllib.request.urlopen", return_value=io.BytesIO(published)) as urlopen:
        assert bootstrap_stachelhaus_nn(reporter=reporter) == target
    assert urlopen.call_args.args[0].full_url == chemical_structure.STACHELHAUS_REFERENCE_URL
    assert target.read_bytes() == published
    assert sorted(p.name for p in target.parent.iterdir()) == [target.name]  # no .part left
    assert "table downloaded" in reporter.initialization.call_args.args[0]
    assert "(3 records" in reporter.initialization.call_args.args[0]
    assert check_tool_health("stachelhaus_nn")["ready"] is True

    # Installed with the pinned checksum: kept, no network.
    with patch("funsuite_bgc_np.setup_tools.urllib.request.urlopen") as urlopen:
        bootstrap_stachelhaus_nn()
    urlopen.assert_not_called()

    # An edited copy (the truncated table FunSuite used to ship, say) is replaced by a verified download.
    target.write_text(stachelhaus_table(rows=[("DGWTGAILSK", "Phe")]), encoding="utf-8")
    with patch("funsuite_bgc_np.setup_tools.urllib.request.urlopen", return_value=io.BytesIO(published)) as urlopen:
        bootstrap_stachelhaus_nn()
    urlopen.assert_called_once()
    assert target.read_bytes() == published


def test_bootstrap_stachelhaus_nn_refuses_a_download_with_another_checksum(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stachelhaus_table
) -> None:
    """A download whose sha256 is not the pinned one is deleted and fails setup; so does no network."""
    import io
    import urllib.error

    from funsuite_bgc_np import chemical_structure
    from funsuite_bgc_np.setup_tools import bootstrap_stachelhaus_nn

    assets = tmp_path / "assets"
    monkeypatch.setenv(chemical_structure.STACHELHAUS_NN_DIR_VAR, str(assets))
    served = io.BytesIO(stachelhaus_table().encode())  # not the published bytes
    with (
        patch("funsuite_bgc_np.setup_tools.urllib.request.urlopen", return_value=served),
        pytest.raises(RuntimeError, match="the download was deleted") as excinfo,
    ):
        bootstrap_stachelhaus_nn()
    assert chemical_structure.STACHELHAUS_REFERENCE_SHA256 in str(excinfo.value)
    assert list(assets.iterdir()) == []  # neither the table nor its .part

    with (
        patch(
            "funsuite_bgc_np.setup_tools.urllib.request.urlopen",
            side_effect=urllib.error.URLError("offline"),
        ),
        pytest.raises(RuntimeError, match="Failed to download .*offline.*funsuite setup --tools stachelhaus_nn"),
    ):
        bootstrap_stachelhaus_nn()
    assert list(assets.iterdir()) == []


def test_register_bgc_mining_tools_records_import_failures() -> None:
    from funsuite_bgc_np import mining

    real_import = mining.importlib.import_module

    def failing_import(name: str, package: str | None = None):
        if name == ".cassis":
            raise ImportError("No module named 'pyhmmer'")
        return real_import(name, package=package)

    try:
        with patch.object(mining.importlib, "import_module", side_effect=failing_import):
            unavailable = mining.register_bgc_mining_tools()
        assert unavailable == {"cassis": "ImportError: No module named 'pyhmmer'"}
        assert mining.TOOL_UNAVAILABLE == unavailable
        # A later successful import clears the recorded status
        assert mining.register_bgc_mining_tools() == {}
    finally:
        mining.TOOL_UNAVAILABLE.clear()


def test_discover_bgcs_refuses_unavailable_tools(tmp_path: Path) -> None:
    sample = tmp_path / "sample_01"
    sample.mkdir()
    (sample / "sample.gbk").touch()
    out_root = tmp_path / "results"

    with (
        patch(
            "funsuite_bgc_np.mining.register_bgc_mining_tools",
            return_value={"starfish": "ImportError: No module named 'pyhmmer'"},
        ),
        patch(
            "funsuite_bgc_np.mining.run_antismash",
            return_value=out_root / "sample_01" / "antismash",
        ) as mock_as,
    ):
        # tools="all" must not silently run a shorter list
        with pytest.raises(RuntimeError, match=r"tool_unavailable[\s\S]*starfish"):
            discover_bgcs([sample], output_dir=out_root, tools="all", consolidate=False)
        with pytest.raises(RuntimeError, match="starfish"):
            discover_bgcs([sample], output_dir=out_root, tools=["all"], consolidate=False)
        # An explicit request for the unavailable tool fails with the recorded reason
        with pytest.raises(RuntimeError, match="No module named 'pyhmmer'"):
            discover_bgcs([sample], output_dir=out_root, tools="antismash,starfish", consolidate=False)
        mock_as.assert_not_called()

        # Available tools still run
        res = discover_bgcs([sample], output_dir=out_root, tools="antismash", consolidate=False)
        assert res == [out_root / "sample_01" / "antismash"]
        mock_as.assert_called_once()


def test_ensure_tool_ready_rejects_missing_assets_at_initialization() -> None:
    from funsuite_bgc_np.setup_tools import ensure_tool_ready

    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            return_value={"name": "fbgm", "ready": False, "errors": ["Missing models"]},
        ),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation and NOT during initialization",
        ),
    ):
        # auto_download=False (default for initialization)
        ensure_tool_ready("fbgm", auto_download=False)


def test_ensure_tool_ready_bootstraps_during_installation() -> None:
    from funsuite_bgc_np.setup_tools import ensure_tool_ready

    # First check: not ready; second check after bootstrap: ready
    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            side_effect=[
                {"name": "corefinder", "ready": False, "errors": ["Missing model"]},
                {"name": "corefinder", "ready": True, "errors": []},
            ],
        ),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool") as mock_boot,
    ):
        ensure_tool_ready("corefinder", auto_download=True)
        mock_boot.assert_called_once_with("corefinder", reporter=None)


def test_missing_package_errors_name_the_environment_that_provides_them() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    with patch("funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None):
        raichu = check_tool_health("raichu")
        bioactivity = check_tool_health("bioactivity_properties")

    assert raichu["ready"] is False
    assert any("workflow/envs/raichu.yaml" in err for err in raichu["errors"])
    assert bioactivity["ready"] is False
    assert any("environment.yml" in err for err in bioactivity["errors"])


def test_no_pip_install_code_path_remains() -> None:
    """T05: no module pip-installs anything (setup or run time) or tells the user to."""
    import funsuite_bgc_np

    package_dir = Path(funsuite_bgc_np.__file__).parent
    for source_file in sorted(package_dir.rglob("*.py")):
        source = source_file.read_text(encoding="utf-8")
        assert '"-m", "pip"' not in source, source_file.name  # subprocess argv form
        assert '"pip", "install"' not in source, source_file.name
        assert "pip install" not in source, source_file.name  # user-facing hints


def test_preflight_check_tools_verifies_enabled() -> None:
    from funsuite_bgc_np.setup_tools import preflight_check_tools

    with patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as mock_ensure:
        preflight_check_tools(
            tools={
                "step1": [
                    "antismash",
                    "fbgm",
                    "funbgcex",
                    "icsbgc",
                    "cassis",
                    "smips",
                ]
            },
            auto_download=False,
        )
        assert mock_ensure.call_count == 6
        # antiSMASH is verified for the profile its rule runs (T258): None, the default, here.
        mock_ensure.assert_any_call("antismash", reporter=None, auto_download=False, annotation_profile=None)
        mock_ensure.assert_any_call("fbgm", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("funbgcex", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("icsbgc", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("cassis", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("smips", reporter=None, auto_download=False)

    # Pipeline step names (config/config.yaml defaults) are verified, not skipped
    with patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as mock_ensure:
        preflight_check_tools(
            tools={
                "bgc_mining": ["antismash", "consolidate"],
                "chemical_structure": ["chemical_structure"],
                "chemical_classification": ["chemical_classification"],
                "bioactivity_properties": ["bioactivity_properties"],
            },
            auto_download=False,
        )
        assert mock_ensure.call_count == 5
        for name in ("consolidate", "chemical_structure", "chemical_classification", "bioactivity_properties"):
            mock_ensure.assert_any_call(name, reporter=None, auto_download=False)

    # An unknown name is a configuration error, not a silent skip
    with (
        patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as mock_ensure,
        pytest.raises(RuntimeError, match="Unknown tool name.*typo_tool"),
    ):
        preflight_check_tools(tools={"step1": ["antismash", "typo_tool"]})
    mock_ensure.assert_not_called()


def test_removed_pfam_window_classifier_is_refused_everywhere() -> None:
    """The Pfam-window classifier (`toucan`) was removed: an old config naming it fails loudly."""
    from funsuite_bgc_np.base import STEP_TOOL_ORDER, registry
    from funsuite_bgc_np.cli import main
    from funsuite_bgc_np.mining import register_bgc_mining_tools
    from funsuite_bgc_np.setup_tools import (
        KNOWN_TOOLS,
        preflight_check_tools,
        setup_plan,
    )

    register_bgc_mining_tools()
    assert "toucan" not in KNOWN_TOOLS
    assert "toucan" not in STEP_TOOL_ORDER["bgc_mining"]
    assert "toucan" not in {t.name for t in registry.list_tools(step="bgc_mining")}
    with pytest.raises(ValueError, match="toucan"):
        setup_plan(["toucan"])
    with (
        patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as mock_ensure,
        pytest.raises(RuntimeError, match="Unknown tool name.*toucan"),
    ):
        preflight_check_tools(tools={"step1": ["antismash", "toucan"]})
    mock_ensure.assert_not_called()
    for command in ("toucan", "bootstrap-toucan"):
        with pytest.raises(SystemExit) as excinfo:
            main([command, "--help"])
        assert excinfo.value.code == 2


def test_cli_setup_command(tmp_path: Path) -> None:
    from funsuite_bgc_np.cli import main

    with patch("funsuite_bgc_np.cli.setup_all_tools") as mock_setup:
        ret = main(["setup", "--check-only", "--log-dir", str(tmp_path)])
        assert ret == 0
        mock_setup.assert_called_once()


def test_all_bgc_mining_tools_implement_is_complete(tmp_path: Path) -> None:
    """Verify that all BGC Mining tools implement the is_complete method."""
    import importlib

    from funsuite_bgc_np.base import STEP_TOOL_ORDER, registry

    for mod in (
        "funsuite_bgc_np.mining",
        "funsuite_bgc_np.corefinder",
        "funsuite_bgc_np.fbgm",
        "funsuite_bgc_np.funbgcex",
        "funsuite_bgc_np.cassis",
        "funsuite_bgc_np.icsbgc",
        "funsuite_bgc_np.starfish",
    ):
        importlib.import_module(mod)

    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()

    for tool_name in STEP_TOOL_ORDER["bgc_mining"]:
        tool = registry.get(tool_name)
        assert hasattr(tool, "is_complete"), f"Tool {tool_name} must have an is_complete method"
        assert callable(tool.is_complete), f"Tool {tool_name}.is_complete must be callable"
        # On an empty directory, is_complete should return False
        assert tool.is_complete(empty_dir) is False


# ---------------------------------------------------------------------------------------------
# Asset roots (T89): one helper, FUNSUITE_<TOOL>_DIR honoured the same way for every tool
# ---------------------------------------------------------------------------------------------

#: (variable, accessor, default base, default directory under that base): the pre-T89 defaults, and
#: since T131 the three clones (CASSIS, SMIPS, starfish) that had no override.
ASSET_ROOTS = [
    ("FUNSUITE_ANTISMASH_DIR", "mining:antismash_database_dir", "third_party", "antismash/databases"),
    ("FUNSUITE_BGC_MAC_MAP_DIR", "bgc_mac_map:bgc_mac_map_root", "third_party", "bgc_mac_map"),
    ("FUNSUITE_CASSIS_CLONE_DIR", "cassis:upstream_cassis_dir", "third_party", "cassis"),
    ("FUNSUITE_COREFINDER_DIR", "corefinder:corefinder_assets_dir", "third_party", "corefinder"),
    ("FUNSUITE_FBGM_DIR", "fbgm:fbgm_assets_dir", "third_party", "fbgm"),
    ("FUNSUITE_ICSBGC_DIR", "icsbgc:icsbgc_assets_dir", "home", "icsbgc"),
    ("FUNSUITE_INTERPROSCAN_DIR", "interproscan:interproscan_dir", "third_party", "interproscan-6.0.3.0"),
    ("FUNSUITE_MASPR_DIR", "maspr:maspr_root", "third_party", "maspr"),
    (
        "FUNSUITE_STACHELHAUS_NN_DIR",
        "chemical_structure:stachelhaus_nn_assets_dir",
        "third_party",
        "stachelhaus_nn",
    ),
    ("FUNSUITE_SMIPS_CLONE_DIR", "cassis:upstream_smips_dir", "third_party", "smips"),
    ("FUNSUITE_STARFISH_CLONE_DIR", "starfish:starfish_clone_dir", "third_party", "starfish"),
    ("FUNSUITE_STARFISH_DIR", "starfish:starfish_assets_dir", "home", "starfish"),
    ("FUNSUITE_TF_KNOWN_REGULATORS_DIR", "tf_known_regulators:known_regulators_root", "third_party", "tf_known_regulators"),
    ("FUNSUITE_CATALYTIC_INTEGRITY_DIR", "catalytic_rules:catalytic_models_root", "third_party", "catalytic_integrity"),
    ("FUNSUITE_REFHITS_DIR", "refhits_db:refhits_root", "third_party", "refhits"),
    ("FUNSUITE_EGGNOG_DIR", "eggnog:eggnog_root", "third_party", "eggnog"),
    ("FUNSUITE_DBCAN_DIR", "dbcan:dbcan_root", "third_party", "dbcan"),
    ("FUNSUITE_KOFAMSCAN_DIR", "kofamscan:kofamscan_root", "third_party", "kofamscan"),
    ("FUNSUITE_MEROPS_DIR", "merops_db:merops_root", "third_party", "merops"),
    ("FUNSUITE_TCDB_DIR", "tcdb_db:tcdb_root", "third_party", "tcdb"),
    ("FUNSUITE_PHIBASE_DIR", "phibase_db:phibase_root", "third_party", "phibase"),
    ("FUNSUITE_TAXDUMP_DIR", "taxonomy:taxdump_root", "third_party", "taxdump"),
    ("FUNSUITE_ENZYME_DIR", "ec_nomenclature:enzyme_root", "third_party", "enzyme"),
    ("FUNSUITE_GO_DIR", "go_ontology:go_root", "third_party", "go"),
    ("FUNSUITE_BUSCO_LINEAGES_DIR", "busco_lineages:busco_lineages_root", "third_party", "busco_lineages"),
    ("FUNSUITE_PFAM_DIR", "pfam_db:pfam_root", "third_party", "pfam"),
    ("FUNSUITE_CURATED_BGC_DIR", "curated_bgc:curated_bgc_root", "third_party", "curated_bgc"),
    ("FUNSUITE_BAKTFOLD_LABELS_DIR", "baktfold_labels:labels_root", "third_party", "baktfold_labels"),
]


def _accessor(spec: str):
    import importlib

    module, name = spec.split(":")
    return getattr(importlib.import_module(f"funsuite_bgc_np.{module}"), name)


@pytest.fixture
def asset_bases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """Both default bases moved into ``tmp_path``, and ``~`` pointing there too."""
    import funsuite_bgc_np.tool_assets as tool_assets

    bases = {"third_party": tmp_path / "third_party", "home": tmp_path / "home" / ".funsuite"}
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: bases["third_party"])
    monkeypatch.setattr(tool_assets, "home_assets_dir", lambda: bases["home"])
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return bases


@pytest.mark.parametrize(("variable", "accessor", "base", "relative"), ASSET_ROOTS)
def test_every_asset_root_resolves_through_the_helper(
    variable: str,
    accessor: str,
    base: str,
    relative: str,
    asset_bases: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from funsuite_bgc_np.tool_assets import asset_dir_variable

    tool = variable.removeprefix("FUNSUITE_").removesuffix("_DIR").lower()
    assert asset_dir_variable(tool) == variable
    root = _accessor(accessor)

    # Unset: the tool's default location (bgc_mac_map: third_party when present).
    monkeypatch.delenv(variable, raising=False)
    default = asset_bases[base] / relative
    default.mkdir(parents=True)
    assert root() == default

    # Set: the named directory, "~" expanded and made absolute, used even though it does not
    # exist and the default does (an explicit directory is never replaced by the default).
    monkeypatch.setenv(variable, f"~/elsewhere/{tool}")
    expected = (asset_bases["home"].parent / "elsewhere" / tool).resolve()
    assert not expected.exists()
    assert root() == expected

    # Empty is unset.
    monkeypatch.setenv(variable, "")
    assert root() == default


def test_asset_dir_variables_keep_their_names() -> None:
    from funsuite_bgc_np.bgc_mac_map import BGC_MAC_MAP_DIR_VAR, BGC_MAC_MAP_ENV_VAR
    from funsuite_bgc_np.maspr import MASPR_DIR_VAR
    from funsuite_bgc_np.mining import ANTISMASH_DB_DIR_VAR
    from funsuite_bgc_np.chemical_structure import STACHELHAUS_NN_DIR_VAR

    assert ANTISMASH_DB_DIR_VAR == "FUNSUITE_ANTISMASH_DIR"
    assert MASPR_DIR_VAR == "FUNSUITE_MASPR_DIR"
    assert STACHELHAUS_NN_DIR_VAR == "FUNSUITE_STACHELHAUS_NN_DIR"
    # New in T89, named after the tool like its environment variable.
    assert (BGC_MAC_MAP_DIR_VAR, BGC_MAC_MAP_ENV_VAR) == (
        "FUNSUITE_BGC_MAC_MAP_DIR",
        "FUNSUITE_BGC_MAC_MAP_ENV",
    )


#: The earlier default clone directories (T292): (base, directory name). Upstream's repository
#: name under both bases until T292, and the per-user fallback T292 dropped the same day.
RETIRED_BGC_MAC_MAP_ROOTS = [("third_party", "bgc_annotation"), ("home", "bgc_annotation"), ("home", "bgc_mac_map")]


def test_bgc_mac_map_root_is_third_party_only(
    asset_bases: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """T292 (the user, 2026-10-19): the clone's one default is ``third_party/bgc_mac_map``, like every
    other upstream clone; nothing under ``~/.funsuite/`` is read for it, whatever exists there."""
    from funsuite_bgc_np.bgc_mac_map import bgc_mac_map_root

    monkeypatch.delenv("FUNSUITE_BGC_MAC_MAP_DIR", raising=False)
    default = asset_bases["third_party"] / "bgc_mac_map"
    assert bgc_mac_map_root() == default and not default.exists()
    for base, name in RETIRED_BGC_MAC_MAP_ROOTS:
        (asset_bases[base] / name / "experiment").mkdir(parents=True)
        (asset_bases[base] / name / "experiment" / "predict_new.py").write_text("# upstream\n")
    assert bgc_mac_map_root() == default and not default.exists()


@pytest.mark.parametrize(("base", "name"), RETIRED_BGC_MAC_MAP_ROOTS)
def test_an_earlier_default_clone_directory_is_named_by_the_preflight(
    base: str, name: str, asset_bases: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """T292: a clone left in an earlier default directory is not read; the pre-flight of a missing
    clone names it, the command that installs the clone in ``third_party/bgc_mac_map`` and the move
    that keeps its files. Nothing is moved, deleted or created."""
    import funsuite_bgc_np.bgc_mac_map as bgc_mac_map

    monkeypatch.delenv("FUNSUITE_BGC_MAC_MAP_DIR", raising=False)
    monkeypatch.setattr(bgc_mac_map, "bgc_mac_map_package_status", lambda: {})

    def clone_error() -> str:
        status = bgc_mac_map.check_bgc_mac_map_assets()
        assert status["ready"] is False and status["assets"]["upstream_clone"] is False
        return next(e for e in status["errors"] if "clone incomplete" in e)

    root = asset_bases["third_party"] / "bgc_mac_map"
    assert "no longer read" not in clone_error()  # no earlier directory

    old = asset_bases[base] / name
    (old / "experiment").mkdir(parents=True)
    (old / "experiment" / "predict_new.py").write_text("# upstream\n")
    error = clone_error()
    assert f"clone incomplete at {root} " in error
    assert "Run 'funsuite setup --tools bgc_mac_map' during installation." in error
    assert f" {old} is no longer read (since T292 the clone's one default directory is {root})" in error
    assert f"installs the clone there, or 'mv {old} {root}' keeps its files." in error
    assert old.is_dir() and not root.exists()

    # A move is offered only while the default directory is free.
    root.mkdir(parents=True)
    error = clone_error()
    assert f"{old} is no longer read" in error and "'mv " not in error

    # A directory the variable names is the user's choice: the earlier defaults are not mentioned.
    monkeypatch.setenv("FUNSUITE_BGC_MAC_MAP_DIR", str(asset_bases["home"].parent / "chosen"))
    assert "no longer read" not in clone_error()


def test_every_earlier_default_clone_directory_is_named_and_the_checkout_one_is_moved(
    asset_bases: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    import funsuite_bgc_np.bgc_mac_map as bgc_mac_map

    monkeypatch.delenv("FUNSUITE_BGC_MAC_MAP_DIR", raising=False)
    olds = [asset_bases[base] / name for base, name in RETIRED_BGC_MAC_MAP_ROOTS]
    for old in olds:
        old.mkdir(parents=True)
    assert bgc_mac_map.retired_default_roots() == olds
    root = asset_bases["third_party"] / "bgc_mac_map"
    note = bgc_mac_map.retired_root_note(root)
    assert f" {olds[0]}, {olds[1]} and {olds[2]} are no longer read" in note
    assert note.endswith(f", or 'mv {olds[0]} {root}' keeps its files.")


def test_default_asset_roots_do_not_depend_on_the_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np import tool_assets
    from funsuite_bgc_np.corefinder import corefinder_assets_dir
    from funsuite_bgc_np.fbgm import fbgm_assets_dir

    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'another-project'\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FUNSUITE_COREFINDER_DIR", raising=False)
    monkeypatch.delenv("FUNSUITE_FBGM_DIR", raising=False)

    # Resolved (T138): a checkout whose third_party/ is a link (a worktree) reports the real one.
    checkout = Path(tool_assets.__file__).resolve().parents[2]
    third_party = (checkout / "third_party").resolve()
    assert tool_assets.third_party_dir() == third_party
    assert corefinder_assets_dir() == third_party / "corefinder"
    assert fbgm_assets_dir() == third_party / "fbgm"


def test_a_symlinked_default_base_gives_the_asset_root_of_its_real_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A default root is resolved like FUNSUITE_<TOOL>_DIR is (T138): InterProScan's Nextflow
    pipeline failed in its containers (exit 127) when it was reached through a link."""
    from funsuite_bgc_np import tool_assets
    from funsuite_bgc_np.interproscan import interproscan_dir, managed_interproscan_dir
    from funsuite_bgc_np.corefinder import corefinder_assets_dir
    from funsuite_bgc_np.mining import antismash_database_dir

    real = tmp_path / "bigger-disk" / "third_party"
    (real / "interproscan-6.0.3.0" / "pipeline").mkdir(parents=True)
    (real / "corefinder").mkdir()
    link = tmp_path / "checkout" / "third_party"
    link.parent.mkdir()
    link.symlink_to(real, target_is_directory=True)
    # A link inside the base, and a base that does not exist yet: both resolve.
    (tmp_path / "home" / ".funsuite").mkdir(parents=True)
    (tmp_path / "elsewhere" / "icsbgc").mkdir(parents=True)
    (tmp_path / "home" / ".funsuite" / "icsbgc").symlink_to(tmp_path / "elsewhere" / "icsbgc")
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: link)
    monkeypatch.setattr(tool_assets, "home_assets_dir", lambda: tmp_path / "home" / ".funsuite")
    for variable in ("FUNSUITE_INTERPROSCAN_DIR", "FUNSUITE_COREFINDER_DIR", "FUNSUITE_ANTISMASH_DIR", "FUNSUITE_ICSBGC_DIR"):
        monkeypatch.delenv(variable, raising=False)

    assert interproscan_dir() == real / "interproscan-6.0.3.0"
    assert managed_interproscan_dir() == real / "interproscan-6.0.3.0"
    assert (interproscan_dir() / "pipeline").is_dir()
    assert corefinder_assets_dir() == real / "corefinder"
    assert antismash_database_dir() == real / "antismash" / "databases"  # absent: still the real place
    assert tool_assets.tool_asset_root("icsbgc", tool_assets.HOME) == (tmp_path / "elsewhere" / "icsbgc")
    for path in (interproscan_dir(), corefinder_assets_dir(), antismash_database_dir()):
        assert path == path.resolve()

    # An override is what it was: resolved, strict, and never replaced by the default.
    named = tmp_path / "named" / "interproscan"
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(named))
    assert interproscan_dir() == named.resolve()
    (tmp_path / "named-link").symlink_to(tmp_path / "named", target_is_directory=True)
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(tmp_path / "named-link" / "interproscan"))
    assert interproscan_dir() == named.resolve() == (tmp_path / "named").resolve() / "interproscan"


def test_third_party_dir_resolves_a_linked_third_party_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``third_party_dir`` resolved ``__file__`` only: a ``third_party`` link was returned as it is."""
    from funsuite_bgc_np import tool_assets

    checkout = tmp_path / "checkout"
    (checkout / "src" / "funsuite_bgc_np").mkdir(parents=True)
    (tmp_path / "real-third-party").mkdir()
    (checkout / "third_party").symlink_to(tmp_path / "real-third-party", target_is_directory=True)
    monkeypatch.setattr(tool_assets, "__file__", str(checkout / "src" / "funsuite_bgc_np" / "tool_assets.py"))

    assert tool_assets.third_party_dir() == tmp_path / "real-third-party"


def test_starfish_dir_override_is_the_only_profile_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.starfish import (
        REQUIRED_STARFISH_ASSETS,
        check_starfish_assets,
        get_starfish_db_dir,
    )

    # Unset: ~/.funsuite/starfish/db. The package ships no copy that could win (T65), as the
    # bundled one did before T89 whatever the variable said.
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FUNSUITE_STARFISH_DIR", raising=False)
    assert get_starfish_db_dir() == tmp_path / "home" / ".funsuite" / "starfish" / "db"
    assert check_starfish_assets() is False

    named = tmp_path / "starfish-assets"
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(named))
    assert get_starfish_db_dir() == named.resolve() / "db"
    assert check_starfish_assets() is False

    (named / "db").mkdir(parents=True)
    for name in REQUIRED_STARFISH_ASSETS:
        (named / "db" / name).write_text("profile\n", encoding="utf-8")
    assert get_starfish_db_dir() == named.resolve() / "db"
    assert check_starfish_assets() is True


@pytest.mark.parametrize(
    ("tool", "asset_tool"),
    [
        ("antismash", "antismash"),
        ("bgc_mac_map", "bgc_mac_map"),
        ("corefinder", "corefinder"),
        ("fbgm", "fbgm"),
        ("cassis", "cassis_clone"),
        ("icsbgc", "icsbgc"),
        ("icsbgc", "cassis_clone"),  # cassis.pl delimits every ICS BGC anchor (T36)
        ("maspr", "maspr"),
        ("interproscan", "interproscan"),
        ("smips", "interproscan"),
        ("smips", "smips_clone"),
        ("stachelhaus_nn", "stachelhaus_nn"),
        ("starfish", "starfish"),
    ],
)
def test_a_wrong_asset_dir_override_fails_the_preflight_naming_it(
    tool: str, asset_tool: str, asset_bases: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health
    from funsuite_bgc_np.tool_assets import asset_dir_variable

    variable = asset_dir_variable(asset_tool)
    wrong = asset_bases["home"].parent / "not-an-installation"
    monkeypatch.setenv(variable, str(wrong))
    health = check_tool_health(tool)
    assert health["ready"] is False
    assert any(
        str(wrong) in error and f"{variable} names this directory" in error
        for error in health["errors"]
    ), health["errors"]

    # Unset, the failure (if any) does not blame that variable. (Another tool's assets it reads may still name theirs:
    # icsbgc reads the antiSMASH databases' Pfam-A.hmm, T309, and the unit tier points FUNSUITE_ANTISMASH_DIR at a
    # missing directory.)
    monkeypatch.delenv(variable, raising=False)
    health = check_tool_health(tool)
    assert not any(f"{variable} names this directory" in error for error in health["errors"])


@pytest.mark.parametrize("tool", ["cassis", "icsbgc", "smips"])
def test_the_retired_cassis_directory_variable_fails_the_preflight(
    tool: str, asset_bases: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """T131: ``FUNSUITE_CASSIS_DIR`` named a directory nothing read. Every tool that needs the CASSIS
    or SMIPS clone refuses it, naming what replaces it; an empty value is unset."""
    from funsuite_bgc_np.setup_tools import check_tool_health

    monkeypatch.setenv("FUNSUITE_CASSIS_DIR", str(asset_bases["home"] / "cassis"))
    health = check_tool_health(tool)
    assert health["ready"] is False
    assert any(
        error.startswith("FUNSUITE_CASSIS_DIR is no longer read") and "FUNSUITE_CASSIS_CLONE_DIR" in error
        and "FUNSUITE_SMIPS_CLONE_DIR" in error
        for error in health["errors"]
    ), health["errors"]

    for unset in ("", None):
        if unset is None:
            monkeypatch.delenv("FUNSUITE_CASSIS_DIR")
        else:
            monkeypatch.setenv("FUNSUITE_CASSIS_DIR", unset)
        assert not any("no longer read" in error for error in check_tool_health(tool)["errors"])


def test_the_defaults_that_were_hard_coded_come_from_the_asset_bases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T131: the Pfam, BiG-SCAPE reference, KnownClusterBlast and REST-cache defaults used to spell
    ``~/.funsuite``; they are now built by ``tool_assets``, so moving that base moves them (only
    ``home_assets_dir`` is patched: ``Path.home`` stays the real one)."""
    from funsuite_bgc_np import tool_assets
    from funsuite_bgc_np.bigscape import default_pfam_candidates, default_reference_dir_candidates
    from funsuite_bgc_np.classyfire import default_cache_dir as classyfire_cache
    from funsuite_bgc_np.deeppk import default_cache_dir as deeppk_cache
    from funsuite_bgc_np.mibig_blast import default_database_candidates

    home = tmp_path / "moved-home" / ".funsuite"
    with pytest.MonkeyPatch.context() as moved:
        moved.setattr(tool_assets, "home_assets_dir", lambda: home)
        moved.setenv("FUNSUITE_ANTISMASH_DIR", str(tmp_path / "databases"))

        assert default_pfam_candidates() == [home / "pfam" / "Pfam-A.hmm"]
        assert default_reference_dir_candidates()[0] == home / "bigscape" / "mibig"
        assert default_database_candidates() == [home / "mibig", (tmp_path / "databases").resolve()]
        assert deeppk_cache() == home / "deeppk" / "cache"
        assert classyfire_cache() == home / "classyfire" / "cache"

    # The locations themselves are the ones every earlier version used (nothing moves on a host
    # that has them): ~/.funsuite/<what>, exactly.
    real = (Path.home() / ".funsuite").resolve()
    assert default_pfam_candidates()[0] == real / "pfam" / "Pfam-A.hmm"
    assert default_reference_dir_candidates()[0] == real / "bigscape" / "mibig"
    assert default_database_candidates()[0] == real / "mibig"
    assert deeppk_cache() == real / "deeppk" / "cache"
    assert classyfire_cache() == real / "classyfire" / "cache"


# The one place the two bases are spelled, and the two modules that follow torch's own cache rule.
_BASE_LITERALS = {".funsuite", "third_party"}
_TORCH_CACHE_MODULES = {"maspr.py", "bgc_mac_map.py"}


def test_no_module_spells_an_asset_base_outside_tool_assets() -> None:
    """T131 (decision 23): every asset path is resolved by ``tool_assets``. A module that builds
    ``Path.home() / ".funsuite" / ...`` or ``... / "third_party"`` itself is how the two bases drifted
    apart, so the string literals and the home-directory lookups are confined to ``tool_assets.py``
    (``maspr.py`` and ``bgc_mac_map.py`` read ``~/.cache`` only, torch's own cache for the ESM-2
    weights, which is not a FunSuite base)."""
    import ast

    root = Path(__file__).resolve().parents[1]
    offenders: list[str] = []
    for path in sorted((root / "src").rglob("*.py")):
        if path.name == "tool_assets.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            where = f"{path.relative_to(root)}:{getattr(node, 'lineno', '?')}"
            if isinstance(node, ast.Constant) and node.value in _BASE_LITERALS:
                offenders.append(f"{where}: the literal {node.value!r}")
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("~/.funsuite"):
                offenders.append(f"{where}: {node.value!r}")
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "home"
                and path.name not in _TORCH_CACHE_MODULES
            ):
                offenders.append(f"{where}: a home-directory lookup")
    assert offenders == [], "resolve these through tool_assets (default_asset_root / tool_asset_root): " + "; ".join(offenders)


def test_the_asset_root_tables_list_every_variable_the_code_reads() -> None:
    """The rule and the table of final locations live in docs/setup_assets.md and CLAUDE.md (and the
    ``tool_assets`` docstring); a tool added to ``tool_asset_root`` without a row there fails here,
    and the removed ``FUNSUITE_CASSIS_DIR`` is mentioned only as removed."""
    import ast

    from funsuite_bgc_np.tool_assets import asset_dir_variable

    root = Path(__file__).resolve().parents[1]
    tools: set[str] = set()
    for path in sorted((root / "src").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tool_asset_root"
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                tools.add(node.args[0].value)
    assert {"antismash", "bgc_mac_map", "cassis_clone", "smips_clone", "starfish_clone", "starfish"} <= tools
    variables = sorted(asset_dir_variable(tool) for tool in tools)
    for document in ("docs/setup_assets.md", "CLAUDE.md"):
        text = (root / document).read_text(encoding="utf-8")
        assert [v for v in variables if f"`{v}`" not in text] == [], f"{document} lacks a row for these variables"
        for line in text.splitlines():
            if "FUNSUITE_CASSIS_DIR" in line:
                assert any(word in line for word in ("removed", "refused", "no longer")), (document, line[:120])


@pytest.fixture
def bigscape_health_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """BiG-SCAPE itself present, a pressed antiSMASH Pfam-A.hmm, no Pfam/reference variable set.

    Returns the pressed antiSMASH Pfam-A.hmm, the default a wrong variable must not fall back to.
    """
    for variable in ("FUNSUITE_PFAM_PATH", "PFAM_PATH", "FUNSUITE_BIGSCAPE_REFERENCE_DIR", "FUNSUITE_BIGSCAPE_MIBIG"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(tmp_path / "db"))
    monkeypatch.setenv("FUNSUITE_BIGSCAPE_ENV", str(tmp_path / "funsuite-bigscape"))
    monkeypatch.setattr("funsuite_bgc_np.bigscape.bigscape_runtime_problem", lambda: None)
    pfam = tmp_path / "db" / "pfam" / "35.0" / "Pfam-A.hmm"
    pfam.parent.mkdir(parents=True)
    for name in ("Pfam-A.hmm", *(f"Pfam-A.hmm{suffix}" for suffix in (".h3f", ".h3i", ".h3m", ".h3p"))):
        (pfam.parent / name).write_text("HMMER3/f\n")
    return pfam


@pytest.mark.parametrize("variable", ["FUNSUITE_PFAM_PATH", "PFAM_PATH"])
def test_bigscape_health_names_a_wrong_pfam_variable(
    variable: str, bigscape_health_host: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T99: before, a wrong variable was skipped and the antiSMASH copy reported ready."""
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("bigscape")
    assert health["ready"] is True and health["assets"]["pfam_pressed"] is True
    assert "reference_dir" not in health["assets"]  # the reference set is optional

    monkeypatch.setenv(variable, str(tmp_path / "nonexistent" / "Pfam-A.hmm"))
    health = check_tool_health("bigscape")
    assert health["ready"] is False and health["assets"]["pfam"] is False
    (error,) = health["errors"]
    assert f"the file named by {variable}" in error
    assert f"would otherwise read {bigscape_health_host}" in error

    # The named file itself is then the one checked, pressed or not.
    named = tmp_path / "pfam38" / "Pfam-A.hmm"
    named.parent.mkdir()
    named.write_text("HMMER3/f\n")
    monkeypatch.setenv(variable, str(named))
    health = check_tool_health("bigscape")
    assert health["ready"] is False
    assert any(str(named) in e and "not pressed" in e for e in health["errors"]), health["errors"]


@pytest.mark.parametrize("kind", ["missing", "empty", "valid"])
def test_bigscape_health_checks_a_named_reference_directory(
    kind: str, bigscape_health_host: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    named = tmp_path / "references"
    if kind != "missing":
        named.mkdir()
    if kind == "valid":
        (named / "BGC0000001.gbk").write_text("LOCUS BGC0000001\n//\n")
    monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(named))
    health = check_tool_health("bigscape")
    if kind == "valid":
        assert health["ready"] is True and health["assets"]["reference_dir"] is True
        return
    assert health["ready"] is False and health["assets"]["reference_dir"] is False
    (error,) = health["errors"]
    assert "named by FUNSUITE_BIGSCAPE_REFERENCE_DIR" in error and str(named) in error


@pytest.mark.parametrize("kind", ["missing", "valid"])
def test_bigscape_health_refuses_the_retired_reference_variable(
    kind: str, bigscape_health_host: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T130: ``FUNSUITE_BIGSCAPE_MIBIG`` is not read as an alias; the check names its replacement.

    The same message reaches ``funsuite setup --check-only``, ``funsuite bigscape``, the Snakemake
    ``onstart`` gate and the web runner, which all call ``check_tool_health("bigscape")``.
    """
    from funsuite_bgc_np.setup_tools import check_tool_health, ensure_tool_ready

    named = tmp_path / "references"
    if kind == "valid":
        named.mkdir()
        (named / "BGC0000001.gbk").write_text("LOCUS BGC0000001\n//\n")
    monkeypatch.setenv("FUNSUITE_BIGSCAPE_MIBIG", str(named))

    health = check_tool_health("bigscape")
    assert health["ready"] is False and health["assets"]["reference_dir"] is False
    assert health["assets"]["pfam"] is True  # the rest of the check still ran
    (error,) = health["errors"]
    assert error.startswith("FUNSUITE_BIGSCAPE_MIBIG is no longer read: it was renamed FUNSUITE_BIGSCAPE_REFERENCE_DIR")
    with pytest.raises(RuntimeError, match=r"failed pre-flight verification:\n  - FUNSUITE_BIGSCAPE_MIBIG is no longer read"):
        ensure_tool_ready("bigscape")

    # Renamed, the same directory is what the check reads.
    monkeypatch.delenv("FUNSUITE_BIGSCAPE_MIBIG")
    monkeypatch.setenv("FUNSUITE_BIGSCAPE_REFERENCE_DIR", str(named))
    assert check_tool_health("bigscape")["ready"] is (kind == "valid")


def test_bigscape_pfam_path_flag_is_what_the_preflight_checks(
    bigscape_health_host: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``funsuite bigscape --pfam-path`` is exported as FUNSUITE_PFAM_PATH, so the gate checks it."""
    from funsuite_bgc_np.cli import _apply_pfam_path
    from funsuite_bgc_np.setup_tools import check_tool_health

    monkeypatch.setenv("FUNSUITE_PFAM_PATH", str(tmp_path / "wrong.hmm"))
    _apply_pfam_path(str(bigscape_health_host))
    assert check_tool_health("bigscape")["ready"] is True
    _apply_pfam_path(str(tmp_path / "missing.hmm"))
    assert check_tool_health("bigscape")["ready"] is False
    _apply_pfam_path(None)  # no flag: the variable is left as it was
    assert Path(os.environ["FUNSUITE_PFAM_PATH"]) == (tmp_path / "missing.hmm").resolve()


def test_asset_roots_are_resolved_only_by_the_helper() -> None:
    """No module reads a FUNSUITE_<TOOL>_DIR or builds a third_party/ or ~/.funsuite/<tool> asset
    root itself (T89). FUNSUITE_MEME_DIR (a bin/ directory), FUNSUITE_MIBIG_DIR (T73) and the
    run-time caches of the REST adapters are other mechanisms."""
    import re

    package = Path(__file__).resolve().parents[1] / "src" / "funsuite_bgc_np"
    scripts = Path(__file__).resolve().parents[1] / "workflow" / "scripts"
    reads_variable = re.compile(r"""(?:environ\.get|getenv)\(\s*["'](FUNSUITE_\w+_DIR)["']""")
    third_party = re.compile(r"""["']third_party["']\s*\)?\s*/|/\s*["']third_party["']""")
    home_root = re.compile(r"""\.funsuite["']\s*/\s*["'](\w+)["']""")
    other_mechanisms = {"FUNSUITE_MEME_DIR", "FUNSUITE_MIBIG_DIR"}
    home_caches = {"classyfire", "deeppk", "pfam", "bigscape", "mibig"}

    offenders = []
    for path in [*package.rglob("*.py"), *scripts.rglob("*.py")]:
        if path.name == "tool_assets.py":
            continue
        text = path.read_text(encoding="utf-8")
        offenders += [
            f"{path.name}: reads {var}"
            for var in reads_variable.findall(text)
            if var not in other_mechanisms
        ]
        if third_party.search(text):
            offenders.append(f"{path.name}: builds a third_party/ path")
        offenders += [
            f"{path.name}: builds ~/.funsuite/{name}"
            for name in home_root.findall(text)
            if name not in home_caches
        ]
    assert offenders == []


# ---------------------------------------------------------------------------
# Container-aware Snakemake gate (T81): with `use_container: true` the tools whose rule runs in
# an image are verified on the host for their assets and inside the image for their programs.
# A stand-in `apptainer` on PATH replays the probe with /bin/sh; no Apptainer is needed.
# ---------------------------------------------------------------------------

_FAKE_APPTAINER = """#!/bin/sh
# Stand-in for `apptainer exec --home <dir> [args] <image> sh -c <probe>`: records its argv, then
# runs the probe with this process's environment plus the image's own ($FAKE_IMAGE_ENV), which
# wins as an image's %environment does.
printf '%s\\n' "$@" > "$FAKE_APPTAINER_LOG"
if [ -n "${FAKE_APPTAINER_FAIL:-}" ]; then echo "FATAL: could not open image file" >&2; exit 255; fi
for probe; do :; done
exec env $FAKE_IMAGE_ENV /bin/sh -c "$probe"
"""


def _executables(directory: Path, *names: str, body: str = "exit 0") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in names:
        program = directory / name
        program.write_text(f"#!/bin/sh\n{body}\n")
        program.chmod(0o755)
    return directory


#: What each toolkit program prints for its version probe (the real first lines, T583: checked in the image built from starfish.def).
_VERSION_OUTPUT = {
    "starfish": "starfish version 1.1.0",
    "metaeuk": "7.bba0d80",
    "hmmsearch": "# hmmsearch :: search profile(s) against a sequence database\n# HMMER 3.4 (Aug 2023); http://hmmer.org/",
    "bedtools": "bedtools v2.31.1",
}


def _toolkit_stand_in(directory: Path, **versions: str) -> Path:
    """The four toolkit programs, each printing its version line (``versions`` replaces a program's whole output)."""
    for name, output in {**_VERSION_OUTPUT, **versions}.items():
        _executables(directory, name, body=f"cat <<'EOF'\n{output}\nEOF")
    return directory


@pytest.fixture
def fake_apptainer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An `apptainer` first on PATH; returns the file its argv is written to."""
    engine_bin = tmp_path / "engine"
    engine_bin.mkdir()
    (engine_bin / "apptainer").write_text(_FAKE_APPTAINER)
    (engine_bin / "apptainer").chmod(0o755)
    log = tmp_path / "apptainer.argv"
    monkeypatch.setenv("PATH", f"{engine_bin}:/usr/bin:/bin")
    monkeypatch.setenv("FAKE_APPTAINER_LOG", str(log))
    monkeypatch.setenv("FAKE_IMAGE_ENV", "")
    monkeypatch.delenv("FAKE_APPTAINER_FAIL", raising=False)
    return log


def test_containerized_starfish_is_verified_inside_its_image(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_apptainer: Path
) -> None:
    """T81: a host without the starfish toolkit passes when the image carries it, and fails naming
    the image and the binary when the image lacks one."""
    from funsuite_bgc_np.setup_tools import check_tool_health, preflight_check_tools

    image = tmp_path / "starfish.sif"
    image.write_bytes(b"SIF")
    toolkit = _toolkit_stand_in(tmp_path / "image" / "opt" / "starfish" / "bin")
    # The host's FUNSUITE_STARFISH_ENV (as `funsuite setup` stores it) names an empty env; the
    # image's %environment replaces it inside the job, as starfish.def does.
    monkeypatch.setenv("FUNSUITE_STARFISH_ENV", str(_executables(tmp_path / "host-env" / "bin")))
    monkeypatch.setenv("FAKE_IMAGE_ENV", f"FUNSUITE_STARFISH_ENV={toolkit.parent}")

    with patch("funsuite_bgc_np.setup_tools.check_starfish_assets", return_value=True):
        assert check_tool_health("starfish")["ready"] is False  # the host lacks all four binaries
        preflight_check_tools(tools={"step1": ["starfish"]}, container_images={"starfish": str(image)})

        argv = fake_apptainer.read_text().splitlines()
        assert argv[:3] == ["exec", "--home", str(Path.cwd())]
        assert argv[3:6] == [str(image), "sh", "-c"]

        (toolkit / "metaeuk").unlink()
        with pytest.raises(RuntimeError) as failure:
            preflight_check_tools(
                tools={"step1": ["starfish"]}, container_images={"starfish": str(image)}
            )
    message = str(failure.value)
    assert f"runs in the image {image}" in message
    assert f"metaeuk not found in {toolkit}" in message and "starfish, metaeuk" in message
    assert "apptainer build" in message and "workflow/containers/starfish.def" in message


@pytest.mark.parametrize(
    ("binary", "printed", "found"),
    [
        ("metaeuk", "6.a5d39d9", "6.a5d39d9"),
        ("hmmsearch", "# HMMER 3.3.2 (Nov 2020); http://hmmer.org/", "3.3.2"),
        ("bedtools", "bedtools v2.30.0", "2.30.0"),
        ("starfish", "starfish version 1.0.0", "1.0.0"),
    ],
)
def test_image_with_another_toolkit_version_fails_the_gate(
    binary: str, printed: str, found: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_apptainer: Path
) -> None:
    """T583 (board decision 65, U28): an image built on the package's older MetaEuk, HMMER or bedtools would mix versions with the
    host toolkit; the gate runs the four programs inside the image and names the program, the version found and the pin."""
    from funsuite_bgc_np.setup_tools import check_image_health, preflight_check_tools

    image = tmp_path / "starfish.sif"
    image.write_bytes(b"SIF")
    toolkit = _toolkit_stand_in(tmp_path / "image" / "bin", **{binary: printed})
    monkeypatch.setenv("FAKE_IMAGE_ENV", f"FUNSUITE_STARFISH_ENV={toolkit.parent}")
    health = check_image_health("starfish", str(image))
    assert health["ready"] is False
    assert health["binaries"][binary] is False
    assert sum(health["binaries"].values()) == 3
    assert health["errors"][0].startswith(f"{binary} inside {image} is {found}, but the toolkit pins ")
    assert "7.bba0d80" in health["errors"][0] and "2.31.1" in health["errors"][0]
    with (
        patch("funsuite_bgc_np.setup_tools.check_starfish_assets", return_value=True),
        pytest.raises(RuntimeError, match=f"{binary} inside {image} is {found}"),
    ):
        preflight_check_tools(tools={"step1": ["starfish"]}, container_images={"starfish": str(image)})


def test_image_whose_version_cannot_be_read_fails_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_apptainer: Path
) -> None:
    from funsuite_bgc_np.setup_tools import check_image_health

    image = tmp_path / "starfish.sif"
    image.write_bytes(b"SIF")
    toolkit = _toolkit_stand_in(tmp_path / "image" / "bin", metaeuk="usage: metaeuk <command>")
    monkeypatch.setenv("FAKE_IMAGE_ENV", f"FUNSUITE_STARFISH_ENV={toolkit.parent}")
    health = check_image_health("starfish", str(image))
    assert health["ready"] is False
    assert f"metaeuk inside {image} is a version FunSuite could not read" in health["errors"][0]


def test_image_with_the_pinned_toolkit_passes_and_a_missing_binary_is_not_a_version_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_apptainer: Path
) -> None:
    from funsuite_bgc_np.setup_tools import check_image_health

    image = tmp_path / "starfish.sif"
    image.write_bytes(b"SIF")
    toolkit = _toolkit_stand_in(tmp_path / "image" / "bin")
    monkeypatch.setenv("FAKE_IMAGE_ENV", f"FUNSUITE_STARFISH_ENV={toolkit.parent}")
    health = check_image_health("starfish", str(image))
    assert health["ready"] is True and health["errors"] == []
    assert set(health["binaries"].values()) == {True}
    (toolkit / "bedtools").unlink()
    health = check_image_health("starfish", str(image))
    assert health["ready"] is False
    assert [e for e in health["errors"] if "inside" in e and " is " in e] == []  # reported as missing, not as a version
    assert f"bedtools not found in {toolkit}" in health["errors"][0]


def test_image_that_keeps_the_host_starfish_env_fails_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_apptainer: Path
) -> None:
    """Without its own FUNSUITE_STARFISH_ENV the image sees the host value, as the job would, and
    an image that sets none at all is refused: the adapter's PATH rebuild would hide the toolkit."""
    from funsuite_bgc_np.setup_tools import check_image_health

    image = tmp_path / "starfish.sif"
    image.write_bytes(b"SIF")
    host_env = tmp_path / "host-env"
    monkeypatch.setenv("FUNSUITE_STARFISH_ENV", str(host_env))
    health = check_image_health("starfish", str(image))
    assert health["ready"] is False
    assert f"not found in {host_env}" in health["errors"][0]

    monkeypatch.delenv("FUNSUITE_STARFISH_ENV")
    health = check_image_health("starfish", str(image))
    assert health["ready"] is False
    assert health["errors"][0].startswith(f"FUNSUITE_STARFISH_ENV is not set inside {image}")
    assert set(health["binaries"]) == {"starfish", "metaeuk", "hmmsearch", "bedtools"}


@pytest.mark.parametrize("entry", ["docker://egluckthaler/starfish:1.1.0", "containers/absent.sif"])
def test_uri_or_missing_image_fails_before_any_probe(
    entry: str, fake_apptainer: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from funsuite_bgc_np.setup_tools import preflight_check_tools

    monkeypatch.chdir(tmp_path)
    with patch("funsuite_bgc_np.setup_tools.check_tool_health") as host_health:
        with pytest.raises(RuntimeError) as failure:
            preflight_check_tools(tools={"step1": ["starfish"]}, container_images={"starfish": entry})
    assert not fake_apptainer.exists()  # the engine never ran
    host_health.assert_not_called()
    message = str(failure.value)
    assert "containers.starfish" in message and entry in message
    assert "apptainer build" in message and "workflow/containers/starfish.def" in message
    if entry.startswith("docker://"):
        assert "would pull at run time" in message


def test_no_container_engine_is_a_failure_not_a_host_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.setup_tools import preflight_check_tools

    image = tmp_path / "starfish.sif"
    image.write_bytes(b"SIF")
    monkeypatch.setenv("PATH", str(_executables(tmp_path / "empty-bin")))
    with (
        patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as host_gate,
        patch("funsuite_bgc_np.setup_tools.check_starfish_assets", return_value=True),
        pytest.raises(RuntimeError) as failure,
    ):
        preflight_check_tools(tools={"step1": ["starfish"]}, container_images={"starfish": str(image)})
    host_gate.assert_not_called()
    assert "neither 'apptainer' nor 'singularity' is on PATH" in str(failure.value)
    assert "use_container: false" in str(failure.value)


@pytest.mark.parametrize("tool", ["cassis", "icsbgc"])
def test_cassis_and_icsbgc_have_no_image_part(
    tool: str, tmp_path: Path, fake_apptainer: Path
) -> None:
    """T103 (board decision 18): only starfish runs in an image. An image named for cassis or
    icsbgc is refused before any probe, and their health check has no host-only mode."""
    from funsuite_bgc_np.setup_tools import (
        CONTAINER_DEFINITIONS,
        check_image_health,
        check_tool_health,
        preflight_check_tools,
    )

    assert set(CONTAINER_DEFINITIONS) == {"starfish"}
    image = tmp_path / "some-image.sif"
    image.write_bytes(b"SIF")
    with patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as host_gate:
        with pytest.raises(RuntimeError, match=f"No image part is defined for: {tool}. Only starfish"):
            preflight_check_tools(tools={"step1": [tool]}, container_images={tool: str(image)})
    host_gate.assert_not_called()
    assert not fake_apptainer.exists()  # the engine never ran
    with pytest.raises(ValueError, match="has no image part"):
        check_tool_health(tool, host_only=True)
    with pytest.raises(ValueError, match="has no image part"):
        check_image_health(tool, str(image))


def test_image_that_does_not_start_fails_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_apptainer: Path
) -> None:
    from funsuite_bgc_np.setup_tools import check_image_health

    image = tmp_path / "starfish.sif"
    image.write_bytes(b"not an image")
    monkeypatch.setenv("FAKE_APPTAINER_FAIL", "1")
    health = check_image_health("starfish", str(image), apptainer_args="--bind /data")
    assert health["ready"] is False
    assert "failed (exit 255) before the probe finished: FATAL: could not open image file" in health["errors"][0]
    argv = fake_apptainer.read_text().splitlines()
    assert argv[3:5] == ["--bind", "/data"]  # --apptainer-args reach the probe as they reach the job


def test_gate_without_containers_calls_check_tool_health_unchanged() -> None:
    """use_container: false (no images): every tool is verified on the host, as before T81."""
    from funsuite_bgc_np.setup_tools import check_tool_health, preflight_check_tools

    with patch(
        "funsuite_bgc_np.setup_tools.check_tool_health", return_value={"ready": True, "errors": []}
    ) as health:
        preflight_check_tools(tools={"step1": ["starfish", "cassis"]})
    assert [c.args for c in health.call_args_list] == [("cassis",), ("starfish",)]
    assert all(c.kwargs == {} for c in health.call_args_list)
    with pytest.raises(ValueError, match="has no image part"):
        check_tool_health("antismash", host_only=True)


# ---------------------------------------------------------------------------------------------
# T118: the searches consolidation makes are verified before anything runs
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({}, ["mibig_blast", "bigscape"]),  # the etl order: the MIBiG search, then BiG-SCAPE
        ({"skip_mibig_blast": True}, ["bigscape"]),
        ({"skip_bigscape": True}, ["mibig_blast"]),
        ({"skip_mibig_blast": True, "skip_bigscape": True}, []),  # a skipped search is not verified
        ({"run_corefinder": True}, ["mibig_blast", "bigscape", "corefinder"]),
        ({"run_corefinder": True, "skip_mibig_blast": True, "skip_bigscape": True}, ["corefinder"]),
    ],
)
def test_required_tools_for_consolidation_follow_the_options_the_run_gets(options: dict, expected: list[str]) -> None:
    from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, required_tools_for_consolidation

    assert required_tools_for_consolidation(**options) == expected
    assert set(expected) <= KNOWN_TOOLS  # each name passes ensure_tool_ready


def test_the_helper_lists_what_the_consolidation_engine_runs() -> None:
    """The helper and ``consolidate_sample`` take the same three switches, named alike; the helper's fourth argument is Gene Prediction's input (T616),
    which ``consolidate_sample`` reads as ``input_from_step``."""
    import inspect

    from funsuite_bgc_np.consolidation import consolidate_sample
    from funsuite_bgc_np.setup_tools import required_tools_for_consolidation

    engine = inspect.signature(consolidate_sample).parameters
    helper = inspect.signature(required_tools_for_consolidation).parameters
    assert {"skip_mibig_blast", "skip_bigscape", "run_corefinder", "input_from_step"} <= set(engine)
    assert set(helper) == {"skip_mibig_blast", "skip_bigscape", "run_corefinder", "from_gene_prediction"}


class TestConsolidateVerifiesItsSearches:
    """`funsuite consolidate` / `funsuite bgc-mining` check the MIBiG search and BiG-SCAPE up front (T118);
    before, a missing DIAMOND or BiG-SCAPE env surfaced mid-run, after the first search had run."""

    @pytest.fixture
    def sample(self, tmp_path: Path) -> Path:
        sample = tmp_path / "S1"
        (sample / "antismash").mkdir(parents=True)
        return sample

    @pytest.fixture
    def database(self, tmp_path: Path) -> Path:
        """A KnownClusterBlast database that resolves, so only DIAMOND and BiG-SCAPE can fail."""
        database = tmp_path / "knownclusterblast" / "4.0"
        database.mkdir(parents=True)
        (database / "proteins.dmnd").touch()
        (database / "clusters.txt").touch()
        return database

    def test_a_missing_diamond_stops_consolidate_before_any_prediction_is_read(
        self, sample: Path, database: Path, tmp_path: Path
    ) -> None:
        from funsuite_bgc_np import cli

        with (
            patch("funsuite_bgc_np.mibig_blast.resolve_binary", return_value=None),
            patch.object(cli, "consolidate_sample", side_effect=AssertionError("extraction started")) as extraction,
            pytest.raises(RuntimeError, match="Tool 'mibig_blast' failed pre-flight verification") as failure,
        ):
            cli.main(["consolidate", str(sample), "--mibig-dir", str(database), "--log-dir", str(tmp_path / "logs")])
        assert "DIAMOND ('diamond') was not found" in str(failure.value)
        extraction.assert_not_called()
        assert not (sample / "consolidated").exists()

    def test_the_database_the_flag_names_is_the_one_verified(self, sample: Path, tmp_path: Path) -> None:
        from funsuite_bgc_np import cli

        with (
            patch("funsuite_bgc_np.mibig_blast.resolve_binary", return_value="/bin/tool"),
            patch.object(cli, "consolidate_sample", side_effect=AssertionError("extraction started")),
            pytest.raises(RuntimeError, match="Tool 'mibig_blast' failed pre-flight verification") as failure,
        ):
            cli.main(
                ["consolidate", str(sample), "--mibig-dir", str(tmp_path / "no-such-db"), "--log-dir", str(tmp_path / "logs")]
            )
        assert "no-such-db" in str(failure.value)

    def test_bigscape_is_verified_too_and_a_skipped_search_is_not(self, sample: Path, tmp_path: Path) -> None:
        from funsuite_bgc_np import cli

        ran: dict = {}
        problem = "BiG-SCAPE 2 is not installed (FUNSUITE_BIGSCAPE_ENV is not set)"
        with (
            patch("funsuite_bgc_np.bigscape.bigscape_runtime_problem", return_value=problem),
            patch.object(cli, "consolidate_sample", side_effect=lambda **kw: ran.update(kw) or SimpleNamespace(bgcs=[], tools_detected=[])),
        ):
            with pytest.raises(RuntimeError, match="Tool 'bigscape' failed pre-flight verification") as failure:
                cli.main(["consolidate", str(sample), "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs1")])
            assert problem in str(failure.value) and not ran
            # both searches skipped: nothing to verify, and the consolidation runs
            cli.main(
                ["consolidate", str(sample), "--skip-mibig-blast", "--skip-bigscape", "--log-dir", str(tmp_path / "logs2")]
            )
        assert ran["skip_bigscape"] is True and ran["skip_mibig_blast"] is True

    def test_mine_verifies_the_searches_after_the_mining_tools_and_only_when_it_consolidates(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from funsuite_bgc_np import cli

        verified: list[str] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **k: verified.append(tool))
        monkeypatch.setattr(cli, "prepare_antismash", lambda *a, **k: None)
        monkeypatch.setattr(cli, "prepare_corefinder", lambda *a, **k: None)
        monkeypatch.setattr(cli, "discover_bgcs", lambda *a, **k: None)
        genome = tmp_path / "genome"
        genome.mkdir()
        runs = itertools.count()

        def mine(*extra: str) -> list[str]:
            verified.clear()
            cli.main(["bgc-mining", str(genome), "--tools", "antismash", "--log-dir", str(tmp_path / f"logs{next(runs)}"), *extra])
            return list(verified)

        assert mine() == ["antismash", "mibig_blast", "bigscape"]
        assert mine("--skip-bigscape") == ["antismash", "mibig_blast"]
        assert mine("--skip-mibig-blast") == ["antismash", "bigscape"]
        assert mine("--skip-mibig-blast", "--skip-bigscape") == ["antismash"]
        assert mine("--no-consolidate") == ["antismash"]  # no consolidation, no search
        assert mine("--corefinder") == ["antismash", "mibig_blast", "bigscape", "corefinder"]
        assert mine("--corefinder", "--no-consolidate") == ["antismash"]

    def test_mine_verifies_the_database_the_flag_names(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from funsuite_bgc_np import cli

        seen: list[tuple[str, str | None]] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **k: seen.append((tool, os.environ.get("FUNSUITE_MIBIG_DIR"))))
        monkeypatch.setattr(cli, "prepare_antismash", lambda *a, **k: None)
        monkeypatch.setattr(cli, "discover_bgcs", lambda *a, **k: None)
        genome = tmp_path / "genome"
        genome.mkdir()
        database = tmp_path / "db"
        cli.main(["bgc-mining", str(genome), "--tools", "antismash", "--mibig-dir", str(database), "--log-dir", str(tmp_path / "logs")])
        assert ("mibig_blast", str(database.resolve())) in seen


# ---------------------------------------------------------------------------------------------
# T160: a sample directory that does not exist is a usage error
# ---------------------------------------------------------------------------------------------


class TestSampleDirectoryMustExist:
    """`funsuite consolidate`, `bigscape` and `mibig-blast` refuse a sample directory that is not
    there (a mistyped sample name) as `chemical-structure`, `chemical-classification` and `bioactivity-properties` refuse a missing
    input (T136): exit 2, one line naming the path, before the reporter, the pre-flight and any
    work, so nothing is made. Before, `consolidate` made `<sample>/consolidated/`, reported
    "Consolidated 0 BGC(s) across 0 tool(s)." and exited 0; `bigscape` and `mibig-blast` ran their
    pre-flight and failed with a traceback, each after making a `logs/` of its own."""

    COMMANDS = ("consolidate", "mine-consolidate", "bigscape", "mibig-blast")

    @pytest.fixture
    def started_here(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        """The directory the command is started in (empty); anything the command makes lands in it."""
        from funsuite_bgc_np import cli

        monkeypatch.delenv("FUNSUITE_LOG_DIR", raising=False)
        here = tmp_path / "started-here"
        here.mkdir()
        monkeypatch.chdir(here)
        # No reporter and no pre-flight: the refusal comes first, so neither may be reached.
        monkeypatch.setattr(cli, "_reporter", lambda *a, **k: pytest.fail("the reporter was made"))
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: pytest.fail("the pre-flight ran"))
        monkeypatch.setattr(cli, "consolidate_sample", lambda *a, **k: pytest.fail("consolidation ran"))
        return here

    @pytest.mark.parametrize("command", COMMANDS)
    def test_a_missing_directory_is_a_usage_error_naming_the_path_that_makes_nothing(
        self, command: str, started_here: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from funsuite_bgc_np import cli

        missing = tmp_path / "results" / "NC_0071991"  # the results directory is not there either
        with pytest.raises(SystemExit) as exit_info:
            cli.main([command, str(missing)])
        assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert f"funsuite: error: Input path does not exist: {missing.resolve()}\n" in err
        assert "Traceback" not in err
        assert not (tmp_path / "results").exists()  # no sample directory, no consolidated/, no logs/ beside it
        assert os.listdir(started_here) == []  # and no logs/ where the command was started

    @pytest.mark.parametrize("command", COMMANDS)
    def test_a_relative_path_is_named_by_its_absolute_form(
        self, command: str, started_here: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from funsuite_bgc_np import cli

        with pytest.raises(SystemExit) as exit_info:
            cli.main([command, "./no-such-sample"])
        assert exit_info.value.code == 2
        assert f"Input path does not exist: {(started_here / 'no-such-sample').resolve()}" in capsys.readouterr().err
        assert os.listdir(started_here) == []

    @pytest.mark.parametrize("command", COMMANDS)
    def test_a_file_is_not_a_sample_directory(
        self, command: str, started_here: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from funsuite_bgc_np import cli

        report = tmp_path / "fungi_bgc_consolidated.json"
        report.write_text("{}", encoding="utf-8")
        with pytest.raises(SystemExit) as exit_info:
            cli.main([command, str(report)])
        assert exit_info.value.code == 2
        assert f"funsuite: error: Input path is not a directory: {report.resolve()}\n" in capsys.readouterr().err
        assert os.listdir(started_here) == [] and report.read_text(encoding="utf-8") == "{}"

    @pytest.mark.parametrize("command", COMMANDS)
    def test_the_missing_directory_is_named_before_a_wrong_only_is(
        self, command: str, started_here: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """`--only DIR` names directories below the sample: with no sample, that is the problem to
        report, not "'antismash' is not a directory under <missing>". Their own messages are
        unchanged for a sample that exists (T133, T146, T148: their tests)."""
        from funsuite_bgc_np import cli

        missing = tmp_path / "NC_0071991"
        with pytest.raises(SystemExit) as exit_info:
            cli.main([command, str(missing), "--only", "antismash"])
        assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert f"Input path does not exist: {missing.resolve()}" in err and "--only" not in err.split("error:")[1]
        assert os.listdir(started_here) == []

    @pytest.mark.parametrize(
        ("command", "message"),
        [
            ("consolidate", "consolidate --only: 'fbgm' is not a directory under"),
            ("bigscape", "BiG-SCAPE --only: 'fbgm' is not a directory under"),
            ("mibig-blast", "mibig-blast --only: 'fbgm' is not a directory under"),
        ],
    )
    def test_a_directory_that_exists_still_reaches_the_only_check(
        self, command: str, message: str, started_here: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from funsuite_bgc_np import cli

        sample = tmp_path / "S1"
        (sample / "antismash").mkdir(parents=True)
        with pytest.raises(SystemExit) as exit_info:
            cli.main([command, str(sample), "--only", "fbgm"])
        assert exit_info.value.code == 2
        assert message in capsys.readouterr().err
        assert os.listdir(started_here) == [] and sorted(p.name for p in sample.iterdir()) == ["antismash"]
