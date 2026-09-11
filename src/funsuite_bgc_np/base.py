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
        return sorted(tools, key=lambda t: (t.step, t.name))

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
        return tools


# Global singleton registry
registry = ToolRegistry()
