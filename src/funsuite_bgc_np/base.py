"""Modular tool abstraction and registry for FunSuite-BGC-NP."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .reporting import PipelineReporter


class BaseTool(ABC):
    """Abstract base class for all isolated pipeline tools."""

    name: str
    step: int
    step_name: str
    description: str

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


STEP_TOOL_ORDER: dict[int, list[str]] = {
    1: [
        "antismash",
        "corefinder",
        "fbgm",
        "toucan",
        "funbgcex",
        "smips",
        "cassis",
        "icsbgc",
        "starfish",
    ],
}


def _tool_sort_key(tool: BaseTool) -> tuple[int, int, str]:
    """Sort key prioritizing step, canonical tool sequence, then name."""
    order_list = STEP_TOOL_ORDER.get(tool.step, [])
    tool_lower = tool.name.lower()
    index = order_list.index(tool_lower) if tool_lower in order_list else 1000
    return (tool.step, index, tool_lower)


def resolve_tool_output_dir(
    input_path: str | Path,
    output_dir: str | Path,
    tool_name: str,
) -> Path:
    """Resolve sample-centric output directory: <output_root>/<sample>/<tool>.

    Guarantees that results are organized as a single result folder named
    after the input folder, containing subfolders for each individual tool.
    """
    inp = Path(input_path).expanduser().resolve()
    if inp.suffix or inp.is_file():
        stem = inp.stem
        sample_name = stem.split(".region")[0] if ".region" in stem else stem
    else:
        if inp.name.lower() in (
            "antismash",
            "corefinder",
            "fbgm",
            "toucan",
            "funbgcex",
            "smips",
            "cassis",
            "icsbgc",
            "starfish",
        ):
            sample_name = inp.parent.name
        else:
            sample_name = inp.name

    out = Path(output_dir).expanduser().resolve()
    t_name = tool_name.lower().strip()

    # Case 1: output_dir is already <...>/<sample>/<tool>
    if out.name.lower() == t_name and out.parent.name == sample_name:
        target = out
    # Case 2: output_dir is <...>/<sample>
    elif out.name == sample_name:
        target = out / t_name
    # Case 3: output_dir ends with tool name e.g. results/antismash
    elif out.name.lower() == t_name:
        target = out.parent / sample_name / t_name
    # Case 4: output_dir is root e.g. results or custom dir
    else:
        target = out / sample_name / t_name

    target.mkdir(parents=True, exist_ok=True)
    return target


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

    def list_tools(self, step: int | None = None) -> list[BaseTool]:
        """List registered tools, optionally filtered by pipeline step."""
        tools = list(self._tools.values())
        if step is not None:
            tools = [tool for tool in tools if tool.step == step]
        return sorted(tools, key=_tool_sort_key)

    def resolve_tools_for_step(
        self,
        step: int,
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
                    f"Tool '{tool.name}' belongs to Step {tool.step}, not Step {step}."
                )
            tools.append(tool)
        return sorted(tools, key=_tool_sort_key)


# Global singleton registry
registry = ToolRegistry()

