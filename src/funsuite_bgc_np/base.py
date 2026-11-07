"""Modular tool abstraction and registry for FunSuite-BGC-NP."""

from __future__ import annotations

import inspect
import os
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from .results_layout import FOLDERS
from .pipeline_steps import (
    BGC_MINING,
    BIOACTIVITY_PROPERTIES,
    CHEMICAL_CLASSIFICATION,
    CHEMICAL_STRUCTURE,
    GENE_PREDICTION,
    pipeline_step,
)
from .reporting import PipelineReporter
from .step_reports import GENE_PREDICTION_DIR

#: The keywords ``mining.discover_bgcs`` passes to every BGC Mining ``Tool.run`` itself (the genome,
#: the tool's output directory, the reporter, its log and position): never a tool option.
TOOL_RUN_ARGUMENTS: frozenset[str] = frozenset(
    {"input_path", "genome_folder", "output_dir", "reporter", "log_file", "tool_idx", "total_tools"}
)


def keyword_options(func: Callable[..., Any], *, exclude: Iterable[str] = ()) -> frozenset[str]:
    """The parameters ``func`` takes by name, less ``TOOL_RUN_ARGUMENTS`` and ``exclude``.

    ``*args`` and ``**kwargs`` are not options: a name only a ``**kwargs`` would swallow is not
    one of the tool's (T104).
    """
    skip = TOOL_RUN_ARGUMENTS | frozenset(exclude)
    return frozenset(
        name
        for name, parameter in inspect.signature(func).parameters.items()
        if parameter.kind in (parameter.POSITIONAL_OR_KEYWORD, parameter.KEYWORD_ONLY)
        and name not in skip
    )


def own_options(options: Mapping[str, Any], names: Iterable[str]) -> dict[str, Any]:
    """The entries of ``options`` (every BGC Mining tool's at once) whose key is in ``names``."""
    wanted = frozenset(names)
    return {key: value for key, value in options.items() if key in wanted}


class BaseTool(ABC):
    """Abstract base class for all isolated pipeline tools."""

    name: str
    #: The step id (``pipeline_steps``) the tool belongs to, e.g. ``"bgc_mining"``.
    step: str
    step_name: str
    description: str
    #: The keyword options ``run`` takes out of the ones ``mining.discover_bgcs`` hands to every
    #: BGC Mining tool at once (each tool ignores the others'). ``discover_bgcs`` refuses a key that
    #: no BGC Mining tool it runs and not the consolidation takes, before any tool runs (T104).
    run_options: frozenset[str] = frozenset()

    @abstractmethod
    def check_dependencies(self) -> bool:
        """Verify binaries, Python modules, or environment requirements.

        Returns True if satisfied, or raises RuntimeError explaining what is missing.
        """
        ...

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        """Fetch remote models, weights, or external assets (default is no-op)."""
        return None

    @abstractmethod
    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path,
        reporter: PipelineReporter | None = None,
        **kwargs: Any,
    ) -> Path | list[Path]:
        """Execute the tool on the specified input."""
        ...

    def is_complete(self, result_dir: str | Path) -> bool:
        """Check whether completed results for this tool exist in result_dir.

        Subclasses should inspect artifact files and manifests to determine
        if an earlier run finished successfully, enabling idempotent caching.
        """
        return False


#: The canonical order of each step's registered tools, keyed by the step id (``pipeline_steps``).
STEP_TOOL_ORDER: dict[str, list[str]] = {
    # Gene Prediction (T548, opt-in): the predictors wrapped so far, in the order the strategies list them. The runners (T549 geneML,
    # T550 Tiberius) and the other members (T555-T558) extend it; no BaseTool is registered for them (they are not BGC Mining mining tools).
    GENE_PREDICTION: [
        "geneml",
        "tiberius",
        "vipsania",
        "helixer",
        "annevo",
    ],
    # InterProScan and SMIPS left BGC Mining (decision 41, T316): BGC Annotate runs them on the BGC proteins.
    BGC_MINING: [
        "antismash",
        "fbgm",
        "funbgcex",
        "cassis",
        "icsbgc",
        "starfish",
        "corefinder",
    ],
    CHEMICAL_STRUCTURE: [
        "stachelhaus_nn",
        "maspr",
        "paras",
    ],
    CHEMICAL_CLASSIFICATION: [
        "bgc_mac_map",
        "npclassifier",
        "classyfire",
        "chamois",
    ],
    BIOACTIVITY_PROPERTIES: [
        "bioactivity_properties",
    ],
}


#: Directories of ``results/<sample>/`` that never hold a BGC Mining mining tool's predictions
#: (T108): the results of the steps after BGC Mining (``step_reports``: ``bgc_annotate/``,
#: ``chemical_structure/``, ``chemical_classification/``, ``bioactivity_properties/``) and of opt-in Gene Prediction before it
#: (``gene_prediction/``, T547: its annotated GenBank is BGC Mining's input when asked, never one of the mining tools' outputs, and
#: its predictors' own files, geneML's GFF3 among them, are never read as a mining tool's), the log directory, the MIBiG
#: search, the BiG-SCAPE and CoreFinder rule outputs, the InterProScan and SMIPS runs of the standalone ``funsuite
#: interproscan`` / ``funsuite smips`` commands (protein annotations and anchor genes: since decision 41 neither is a
#: BGC Mining tool, so SMIPS adds no BGC to the consolidation, T316), and what consolidation writes (``consolidated/`` with its own
#: ``predicted_bgcs/``, ``clusters/``, ``bigscape/`` and ``corefinder/``; ``predicted_bgcs/``
#: also sat directly under the sample before T105). Matched by lower-cased name. Consolidation
#: (``extract_predictions``) skips them when it looks for the tools' outputs and the BiG-SCAPE
#: input scope (``bigscape.select_bigscape_inputs``) skips every file below them, so a sample's
#: files are read as the same set whether or not it was consolidated before. ``structures/``,
#: ``classification/`` and ``bioactivity/`` are those steps' directories before the five-step renumbering (T252): a tree
#: re-run in place keeps them on disk, and nothing in them (CHAMOIS's staged ``chamois_input.gbk`` among others) is
#: ever read as a mining tool's output.
NON_MINING_RESULT_DIRS: frozenset[str] = frozenset(
    {
        "consolidated",
        "predicted_bgcs",
        "bigscape",
        "mibig_blast",
        "corefinder",
        "interproscan",
        "smips",
        "logs",
        "gene_prediction",
        "bgc_annotate",
        "chemical_structure",
        "chemical_classification",
        "bioactivity_properties",
        "structures",
        "classification",
        "bioactivity",
    }
)


def declared_directories(
    input_dir: str | Path, only: Iterable[str | Path], label: str = "--only"
) -> list[Path]:
    """The directories below ``input_dir`` that ``only`` names, as absolute paths (T133, T146).

    The one reading of ``--only DIR[,DIR...]`` for ``funsuite bigscape``, ``funsuite consolidate``
    and ``funsuite mibig-blast``, the three commands that read the tools' predictions and to which
    the Snakemake rules give the mining directories they declare (T148):
    each entry is a path relative to ``input_dir`` (a bare name such as ``antismash``) or an
    absolute path below it. A symbolic link is kept as written, like the file listing that is
    matched against it. ``label`` names the option in the error messages (``BiG-SCAPE --only``).

    Raises:
        ValueError: If nothing is named, or an entry lies outside ``input_dir``.
        FileNotFoundError: If an entry is not a directory: a declared input that is missing is
            an error, never a directory that is skipped.
    """
    root = Path(input_dir).expanduser().resolve()
    directories: list[Path] = []
    for entry in only:
        name = str(entry).strip()
        if not name:
            continue
        directory = Path(os.path.normpath(root / name))
        if not directory.is_relative_to(root):
            raise ValueError(f"{label}: {name!r} is not below the input directory {root}.")
        if not directory.is_dir():
            raise FileNotFoundError(f"{label}: {name!r} is not a directory under {root}.")
        if directory not in directories:
            directories.append(directory)
    if not directories:
        raise ValueError(f"{label} names no directory below {root}.")
    return directories


def _tool_sort_key(tool: BaseTool) -> tuple[int, int, str]:
    """Sort key prioritizing step (its place in the order), canonical tool sequence, then name."""
    order_list = STEP_TOOL_ORDER.get(tool.step, [])
    tool_lower = tool.name.lower()
    index = order_list.index(tool_lower) if tool_lower in order_list else 1000
    return (pipeline_step(tool.step).number, index, tool_lower)


GENOME_FILE_EXTENSIONS = {
    ".gbk",
    ".gbff",
    ".gb",
    ".genbank",
    ".fna",
    ".fasta",
    ".fa",
    ".gff",
    ".gff3",
    ".tsv",
    ".csv",
    ".json",
    ".txt",
}


def extract_sample_name(input_path: str | Path) -> str:
    """Extract authoritative sample name from a directory or file path.

    Handles accession numbers with version decimals (e.g. ``NC_007194.1`` or
    ``GCF_000002655.1``) without inadvertently stripping the decimal as a file
    extension. Also extracts sample names from sequence files and antiSMASH
    region files (e.g. ``sample.region001.gbk`` -> ``sample``).

    Args:
        input_path: Path to genome folder, sequence file, or region artifact.

    Returns:
        Authoritative sample name string.
    """
    inp = Path(input_path).expanduser().resolve()
    # The directories of `results/<sample>/` that hold a step's outputs, not a sample: a mining tool's, and Gene Prediction's
    # `gene_prediction/` (T552), whose annotated GenBank is BGC Mining's input when asked (`gene_prediction.hand_off`): the
    # tools are given that folder, and its sample is the directory above it.
    output_directories = set(STEP_TOOL_ORDER.get(BGC_MINING, [])) | {GENE_PREDICTION_DIR.name}
    layout2_names = set(FOLDERS.values())

    # Layout 2 (T612): a step folder (`c_step1_bgc_mining`) or a tool folder under its `tools/` is a place inside the sample.
    if inp.name in layout2_names:
        return inp.parent.name
    if inp.parent.name == "tools" and inp.parent.parent.name in layout2_names:
        return inp.parent.parent.parent.name

    # Real directory on disk -> always directory, keep full name
    if inp.is_dir():
        if inp.name.lower() in output_directories:
            return inp.parent.name
        return inp.name

    # Check if this represents a file (either exists or has known genome/annotation extension)
    is_file = inp.is_file() or (not inp.exists() and inp.suffix.lower() in GENOME_FILE_EXTENSIONS)

    if not is_file:
        if inp.name.lower() in output_directories:
            return inp.parent.name
        return inp.name

    # antiSMASH region files: <sample>.region001.gbk
    if ".region" in inp.name:
        return inp.name.split(".region")[0]

    # If file sits inside an explicit sample directory (e.g. data/genomes/NC_007194.1/sequence.gbk)
    parent_name = inp.parent.name
    if parent_name and parent_name.lower() not in (
        "genomes",
        "data",
        "inputs",
        "raw",
        ".",
        "",
    ):
        return parent_name

    return inp.stem


def sample_root_dir(output_dir: str | Path, sample_name: str) -> Path:
    """``<output_dir>/<sample>``: the sample's results directory of ``discover_bgcs`` (T129).

    ``output_dir`` itself when it is already named after the sample (the Snakemake adapters pass
    ``results/<sample>/<tool>``'s parent), else a ``<sample>`` directory below it. Nothing is
    created.
    """
    out = Path(output_dir).expanduser().resolve()
    return out if out.name == sample_name else out / sample_name


def resolve_tool_output_dir(
    input_path: str | Path,
    output_dir: str | Path,
    tool_name: str,
    sample_name: str | None = None,
) -> Path:
    """Resolve and create the sample-centric output directory: <output_root>/<sample>/<tool>.

    :func:`tool_output_path` computes the path; this function also makes it.
    """
    target = tool_output_path(input_path, output_dir, tool_name, sample_name=sample_name)
    target.mkdir(parents=True, exist_ok=True)
    return target


def tool_output_path(
    input_path: str | Path,
    output_dir: str | Path,
    tool_name: str,
    sample_name: str | None = None,
) -> Path:
    """Resolve sample-centric output directory: <output_root>/<sample>/<tool> (nothing is created).

    Guarantees that results are organized as a single result folder named
    after the input folder (the sample), containing subfolders for each
    individual tool. Prevents duplicate nesting (e.g. <sample>/<sample_stem>/<tool>).

    Args:
        input_path: Path to input genome folder, sequence file, or previous tool artifact.
        output_dir: Target root or subfolder directory passed by caller.
        tool_name: Canonical tool name (e.g. "antismash", "corefinder", "fbgm").
        sample_name: Optional explicit sample name (overrides filename stem inference).

    Returns:
        Resolved Path to `<sample_root>/<tool_name>`; it may not exist yet.
    """
    sample_name = sample_name or extract_sample_name(input_path)
    out = Path(output_dir).expanduser().resolve()
    t_name = tool_name.lower().strip()

    def _matches_sample(val: str) -> bool:
        v = val.lower()
        s = sample_name.lower()
        return (
            v == s
            or v.split(".")[0] == s.split(".")[0]
            or s.startswith(v)
            or v.startswith(s)
        )

    generic_roots = {"results", "output", "out", "build", "dist", "tmp", "temp", "."}

    # Case 1: output_dir ends with tool_name (e.g. <root>/<sample>/<tool> or legacy <root>/<tool>)
    if out.name.lower() == t_name:
        # If parent directory is already the sample folder (not a generic output root), preserve it
        if out.parent.name.lower() not in generic_roots or _matches_sample(out.parent.name):
            # Check if double-nested like <root>/<sample>/<sample_stem>/<tool>
            if (
                out.parent.parent
                and _matches_sample(out.parent.parent.name)
                and out.parent.parent.name != out.parent.name
            ):
                target = out.parent.parent / t_name
            else:
                target = out
        else:
            target = out.parent / sample_name / t_name
    # Case 2: output_dir is <...>/<sample>
    elif _matches_sample(out.name) or (out.name.lower() not in generic_roots and len(out.parts) > 1):
        target = out / t_name
    # Case 3: output_dir is root e.g. results or custom directory
    else:
        target = out / sample_name / t_name

    return _in_tree_layout(target, t_name) if _matches_sample(target.parent.name) else target


def _in_tree_layout(target: Path, tool_name: str) -> Path:
    """A BGC Mining tool's folder in its tree's layout (T623): ``<sample>/<tool>`` becomes ``<sample>/c_step1_bgc_mining/tools/<tool>`` in a layout-2 tree.

    A path that is already the layout-2 folder, and a tool that is no BGC Mining tool (``smips``, ``interproscan``), are returned unchanged.
    """
    from .results_layout import MINING_TOOL_FOLDERS, ResultsLayout, sample_root_of

    if tool_name not in MINING_TOOL_FOLDERS or sample_root_of(target) != target.parent:
        return target
    return ResultsLayout(target.parent).write_path(Path(tool_name))


class ToolRegistry:
    """Central registry of available pipeline tools."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a tool instance."""
        self._tools[tool.name.lower()] = tool

    def get(self, name: str) -> BaseTool:
        """Retrieve a registered tool by name."""
        key = name.lower().strip()
        if key not in self._tools:
            available = ", ".join(sorted(self._tools.keys()))
            raise KeyError(
                f"Tool '{name}' is not registered. Available tools: {available}"
            )
        return self._tools[key]

    def list_tools(self, step: str | None = None) -> list[BaseTool]:
        """List registered tools, optionally filtered by pipeline step (a step id)."""
        tools = list(self._tools.values())
        if step is not None:
            tools = [tool for tool in tools if tool.step == step]
        return sorted(tools, key=_tool_sort_key)

    def resolve_tools_for_step(
        self,
        step: str,
        requested: list[str] | str | None = None,
        default: list[str] | None = None,
    ) -> list[BaseTool]:
        """Resolve a list of tool names for a step into tool instances."""
        if requested is None or requested == []:
            if default is not None:
                tool_names = default
            else:
                return self.list_tools(step=step)
        elif isinstance(requested, str):
            if requested.strip().lower() == "all":
                return self.list_tools(step=step)
            tool_names = [t.strip() for t in requested.split(",") if t.strip()]
        else:
            tool_names = requested

        if len(tool_names) == 1 and str(tool_names[0]).lower() == "all":
            return self.list_tools(step=step)

        tools: list[BaseTool] = []
        for name in tool_names:
            tool = self.get(name)
            if tool.step != step:
                raise ValueError(
                    f"Tool '{tool.name}' belongs to the {pipeline_step(tool.step).title} step, "
                    f"not the {pipeline_step(step).title} step."
                )
            tools.append(tool)
        return sorted(tools, key=_tool_sort_key)


# Global singleton registry
registry = ToolRegistry()

