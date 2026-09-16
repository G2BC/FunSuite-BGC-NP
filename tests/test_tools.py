"""Tests for modular tool registry and swappable tool execution."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np.base import BaseTool, ToolRegistry
from funsuite_bgc_np.mining import discover_bgcs


class DummyStep1Tool(BaseTool):
    name = "dummy1"
    step = 1
    step_name = "BGC Mining (Identification and Annotation)"
    description = "Dummy Step 1 tool"

    def check_dependencies(self) -> bool:
        return True

    def run(
        self, input_path: str | Path, output_dir: str | Path, **kwargs: object
    ) -> Path:
        out = Path(output_dir) / Path(input_path).name
        out.mkdir(parents=True, exist_ok=True)
        (out / "dummy1.out").touch()
        return out


class DummyStep2Tool(BaseTool):
    name = "dummy2"
    step = 2
    step_name = "Chemical Structure Prediction"
    description = "Dummy Step 2 tool"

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
    tool1 = DummyStep1Tool()
    tool2 = DummyStep2Tool()

    reg.register(tool1)
    reg.register(tool2)

    assert reg.get("dummy1") is tool1
    assert reg.get("DUMMY1") is tool1
    assert reg.get("dummy2") is tool2

    with pytest.raises(KeyError, match="Tool 'unknown' is not registered"):
        reg.get("unknown")


def test_tool_registry_list_by_step() -> None:
    reg = ToolRegistry()
    t1 = DummyStep1Tool()
    t2 = DummyStep2Tool()
    reg.register(t1)
    reg.register(t2)

    assert reg.list_tools() == [t1, t2]
    assert reg.list_tools(step=1) == [t1]
    assert reg.list_tools(step=2) == [t2]
    assert reg.list_tools(step=3) == []


def test_resolve_tools_for_step() -> None:
    reg = ToolRegistry()
    t1 = DummyStep1Tool()
    t2 = DummyStep2Tool()
    reg.register(t1)
    reg.register(t2)

    # Resolve from comma-separated string
    assert reg.resolve_tools_for_step(step=1, requested="dummy1") == [t1]

    # Resolve 'all' keyword
    assert reg.resolve_tools_for_step(step=1, requested="all") == [t1]
    assert reg.resolve_tools_for_step(step=1, requested=["all"]) == [t1]

    # Wrong step raises ValueError
    with pytest.raises(ValueError, match="belongs to Step 2, not Step 1"):
        reg.resolve_tools_for_step(step=1, requested="dummy2")


def test_step1_canonical_tool_order() -> None:
    """Verify all Step 1 tools are registered and sorted in canonical biological order."""
    import importlib

    for mod in (
        "funsuite_bgc_np.cassis",
        "funsuite_bgc_np.corefinder",
        "funsuite_bgc_np.fbgm",
        "funsuite_bgc_np.funbgcex",
        "funsuite_bgc_np.icsbgc",
        "funsuite_bgc_np.mining",
        "funsuite_bgc_np.starfish",
        "funsuite_bgc_np.toucan",
    ):
        importlib.import_module(mod)

    from funsuite_bgc_np.base import STEP_TOOL_ORDER, registry

    step1_tools = [t for t in registry.list_tools(step=1) if t.name in STEP_TOOL_ORDER[1]]
    tool_names = [t.name for t in step1_tools]

    expected_order = [
        "antismash",
        "fbgm",
        "toucan",
        "funbgcex",
        "smips",
        "cassis",
        "icsbgc",
        "starfish",
        "corefinder",
    ]
    assert tool_names == expected_order
    assert STEP_TOOL_ORDER[1] == expected_order

    # Check resolve_tools_for_step respects canonical ordering even when requested out of order
    resolved = registry.resolve_tools_for_step(
        step=1, requested="starfish,cassis,corefinder,antismash"
    )
    assert [t.name for t in resolved] == [
        "antismash",
        "cassis",
        "starfish",
        "corefinder",
    ]


def test_corefinder_tool_step1_properties() -> None:
    import importlib

    importlib.import_module("funsuite_bgc_np.corefinder")
    from funsuite_bgc_np.base import registry

    tool = registry.get("corefinder")
    assert tool.step == 1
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


def test_check_tool_health_antismash() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    with (
        patch(
            "funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/antismash"
        ),
        patch(
            "funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=True
        ),
    ):
        health = check_tool_health("antismash")
        assert health["ready"] is True
        assert health["binaries"]["antismash"] is True
        assert health["assets"]["databases"] is True

    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=False
        ),
    ):
        health = check_tool_health("antismash")
        assert health["ready"] is False
        assert len(health["errors"]) >= 2


def test_check_tool_health_corefinder(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # Mock incomplete assets
    with (
        patch(
            "funsuite_bgc_np.setup_tools.corefinder_assets_dir", return_value=tmp_path
        ),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
    ):
        health = check_tool_health("corefinder")
        assert health["ready"] is False
        assert health["assets"]["source"] is False
        assert health["assets"]["model"] is False

    # Mock complete assets
    source_file = tmp_path / "source" / "main.py"
    source_file.parent.mkdir(parents=True)
    source_file.touch()
    model_file = tmp_path / "model" / "corefinder_model" / "weights.bin"
    model_file.parent.mkdir(parents=True)
    model_file.touch()

    with (
        patch(
            "funsuite_bgc_np.setup_tools.corefinder_assets_dir", return_value=tmp_path
        ),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
    ):
        health = check_tool_health("corefinder")
        assert health["ready"] is True
        assert health["assets"]["source"] is True
        assert health["assets"]["model"] is True


def test_check_tool_health_fbgm(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    with (
        patch("funsuite_bgc_np.setup_tools.fbgm_assets_dir", return_value=tmp_path),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
    ):
        health = check_tool_health("fbgm")
        assert health["ready"] is False

    # Complete fbgm assets
    (tmp_path / "source" / "f-bgm.py").parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "source" / "f-bgm.py").touch()
    (tmp_path / "model" / "weights.pt").parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "model" / "weights.pt").touch()
    (tmp_path / "external_file" / "pfam.hmm").parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "external_file" / "pfam.hmm").touch()

    with (
        patch("funsuite_bgc_np.setup_tools.fbgm_assets_dir", return_value=tmp_path),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
    ):
        health = check_tool_health("fbgm")
        assert health["ready"] is True


def test_check_tool_health_funbgcex(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing binaries or assets
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.check_funbgcex_assets", return_value=False),
    ):
        health = check_tool_health("funbgcex")
        assert health["ready"] is False
        assert len(health["errors"]) >= 3

    # When all present
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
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

    # When all present
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_icsbgc_assets", return_value=True),
    ):
        health = check_tool_health("icsbgc")
        assert health["ready"] is True


def test_check_tool_health_toucan(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing assets
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.check_toucan_assets", return_value=False),
    ):
        health = check_tool_health("toucan")
        assert health["ready"] is False
        assert len(health["errors"]) >= 1

    # When all present
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_toucan_assets", return_value=True),
    ):
        health = check_tool_health("toucan")
        assert health["ready"] is True


def test_check_tool_health_cassis(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing assets
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.check_cassis_assets", return_value=False),
    ):
        health = check_tool_health("cassis")
        assert health["ready"] is False
        assert len(health["errors"]) >= 1

    # When all present
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_cassis_assets", return_value=True),
    ):
        health = check_tool_health("cassis")
        assert health["ready"] is True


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


def test_setup_all_tools_check_only() -> None:
    from funsuite_bgc_np.setup_tools import setup_all_tools

    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            return_value={"name": "test", "ready": True, "packages": {}, "errors": []},
        ),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool") as mock_boot,
    ):
        setup_all_tools(check_only=True)
        mock_boot.assert_not_called()


def test_setup_all_tools_runs_all_bootstraps() -> None:
    from funsuite_bgc_np.setup_tools import setup_all_tools

    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            return_value={"name": "test", "ready": True, "packages": {}, "errors": []},
        ),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool") as mock_boot,
    ):
        setup_all_tools(check_only=False, auto_install_deps=False)
        assert (
            mock_boot.call_count == 13
        )  # antismash, corefinder, fbgm, funbgcex, icsbgc, toucan, cassis, starfish, bigscape, mibig_blast, maspr, raichu, bgc_mac_map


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
                    "toucan",
                    "cassis",
                    "smips",
                ]
            },
            auto_download=False,
        )
        assert mock_ensure.call_count == 7
        mock_ensure.assert_any_call("antismash", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("fbgm", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("funbgcex", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("icsbgc", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("toucan", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("cassis", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("smips", reporter=None, auto_download=False)


def test_cli_setup_command(tmp_path: Path) -> None:
    from funsuite_bgc_np.cli import main

    with patch("funsuite_bgc_np.cli.setup_all_tools") as mock_setup:
        ret = main(["setup", "--check-only", "--log-dir", str(tmp_path)])
        assert ret == 0
        mock_setup.assert_called_once()


def test_all_step1_tools_implement_is_complete(tmp_path: Path) -> None:
    """Verify that all Step 1 tools implement the is_complete method."""
    import importlib

    from funsuite_bgc_np.base import STEP_TOOL_ORDER, registry

    for mod in (
        "funsuite_bgc_np.mining",
        "funsuite_bgc_np.corefinder",
        "funsuite_bgc_np.fbgm",
        "funsuite_bgc_np.toucan",
        "funsuite_bgc_np.funbgcex",
        "funsuite_bgc_np.cassis",
        "funsuite_bgc_np.icsbgc",
        "funsuite_bgc_np.starfish",
    ):
        importlib.import_module(mod)

    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()

    for tool_name in STEP_TOOL_ORDER[1]:
        tool = registry.get(tool_name)
        assert hasattr(tool, "is_complete"), f"Tool {tool_name} must have an is_complete method"
        assert callable(tool.is_complete), f"Tool {tool_name}.is_complete must be callable"
        # On an empty directory, is_complete should return False
        assert tool.is_complete(empty_dir) is False
