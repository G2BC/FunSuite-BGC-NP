"""Unit tests for Snakemake workflow design patterns (Adapter, Strategy, Factory)."""

from pathlib import Path
import unittest
import sys

# Ensure workflow/scripts is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "workflow" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import yaml
except ImportError:
    yaml = None

from factory import ToolAdapterFactory, StrategyFactory
from adapters.base import ToolAdapter
from strategies.base import (
    MiningStrategy,
    StructurePredictionStrategy,
    ChemicalClassificationStrategy,
    BioactivityPredictionStrategy,
)


class TestWorkflowPatterns(unittest.TestCase):
    """Test suite for adapter, strategy, and factory patterns."""

    def test_tool_adapter_factory_registrations(self):
        """Verify all required tool adapters are registered and instantiate properly."""
        expected_tools = [
            "antismash",
            "bigscape",
            "cassis",
            "smips",
            "corefinder",
            "fbgm",
            "funbgcex",
            "icsbgc",
            "mibig_blast",
            "raichu",
            "starfish",
            "toucan",
        ]
        registered = ToolAdapterFactory.list_adapters()
        for tool in expected_tools:
            self.assertIn(tool, registered)
            adapter = ToolAdapterFactory.get_adapter(tool)
            self.assertIsInstance(adapter, ToolAdapter)
            self.assertEqual(adapter.name, tool)

    def test_tool_adapter_factory_invalid_tool(self):
        """Verify requesting unknown tool raises ValueError with clear message."""
        with self.assertRaises(ValueError) as ctx:
            ToolAdapterFactory.get_adapter("unknown_engine_xyz")
        self.assertIn("unknown_engine_xyz", str(ctx.exception))

    def test_strategy_factory_mining(self):
        """Verify Step 1 mining strategies."""
        strat_consensus = StrategyFactory.get_mining_strategy("consensus")
        self.assertIsInstance(strat_consensus, MiningStrategy)
        self.assertEqual(strat_consensus.name, "consensus")

        strat_single = StrategyFactory.get_mining_strategy("single")
        self.assertIsInstance(strat_single, MiningStrategy)
        self.assertEqual(strat_single.name, "single_tool")

        with self.assertRaises(ValueError):
            StrategyFactory.get_mining_strategy("nonexistent")

    def test_strategy_factory_structure(self):
        """Verify Step 2 structure prediction strategies."""
        for engine in ["ensemble", "raichu", "maspr"]:
            strat = StrategyFactory.get_structure_strategy(engine)
            self.assertIsInstance(strat, StructurePredictionStrategy)
            self.assertEqual(strat.name, engine)

        with self.assertRaises(ValueError):
            StrategyFactory.get_structure_strategy("invalid_engine")

    def test_strategy_factory_classification(self):
        """Verify Step 3 chemical classification strategies."""
        for method in ["bgc_mac", "npclassifier", "chemont"]:
            strat = StrategyFactory.get_classification_strategy(method)
            self.assertIsInstance(strat, ChemicalClassificationStrategy)
            self.assertEqual(strat.name, method)

        with self.assertRaises(ValueError):
            StrategyFactory.get_classification_strategy("invalid_method")

    def test_strategy_factory_bioactivity(self):
        """Verify Step 4 bioactivity prediction strategies."""
        for model in ["ensemble", "chemprop"]:
            strat = StrategyFactory.get_bioactivity_strategy(model)
            self.assertIsInstance(strat, BioactivityPredictionStrategy)
            self.assertEqual(strat.name, model)

        with self.assertRaises(ValueError):
            StrategyFactory.get_bioactivity_strategy("invalid_model")

    def test_config_yaml_validity(self):
        """Verify production and integration config YAML files exist and are well-formed."""
        prod_config_path = REPO_ROOT / "config" / "config.yaml"
        self.assertTrue(prod_config_path.is_file(), f"Missing {prod_config_path}")
        prod_text = prod_config_path.read_text(encoding="utf-8")
        self.assertIn("tools:", prod_text)
        self.assertIn("step1:", prod_text)
        self.assertIn("step2:", prod_text)
        self.assertIn("step3:", prod_text)
        self.assertIn("step4:", prod_text)

        int_config_path = REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml"
        self.assertTrue(int_config_path.is_file(), f"Missing {int_config_path}")
        int_text = int_config_path.read_text(encoding="utf-8")
        self.assertIn("tools:", int_text)
        self.assertIn(".tests/integration/config/samples.tsv", int_text)

        if yaml is not None:
            data = yaml.safe_load(prod_text)
            self.assertIn("tools", data)
            int_data = yaml.safe_load(int_text)
            self.assertIn("tools", int_data)

    def test_synthetic_integration_fixture(self):
        """Verify minimal synthetic test fixture exists and contains valid GenBank records."""
        fixture_path = (
            REPO_ROOT
            / ".tests"
            / "integration"
            / "data"
            / "genomes"
            / "test_sample"
            / "test_sample.gbk"
        )
        self.assertTrue(fixture_path.is_file(), f"Missing fixture at {fixture_path}")
        content = fixture_path.read_text(encoding="utf-8")
        self.assertIn("LOCUS", content)
        self.assertIn("test_locus", content)
        self.assertIn("CDS", content)
        self.assertIn("//", content)


if __name__ == "__main__":
    unittest.main()
