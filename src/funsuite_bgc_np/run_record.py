"""The run record of a sample (T448, T651): what a run was asked for, which code wrote each step, and the tool versions the steps recorded.

A web job has always written what it asked for (``metadata.parameters``, :func:`~funsuite_bgc_np.server.pipeline_runner.job_parameters`, T126).
A CLI or Snakemake run wrote none, so the web could not tell "the run did not ask for starfish" from "it asked and the report holds nothing"
(``utils/toolStates.ts``, T431). This module is the one place that:

* builds the same record for those runs (:func:`command_parameters`): the keys of a web job's ``bgc_mining`` section for the facts the consolidation
  knows (the mining tools asked for, the MIBiG search, BiG-SCAPE, CoreFinder and the consolidation's own numbers), with ``source`` ``funsuite-cli`` or
  ``funsuite-snakemake`` (Snakemake's adapters set :data:`RUN_ENTRY_VARIABLE`; the web runner writes its own record, ``funsuite-web``) and a ``basis``
  that says what the values are. The options of each mining tool are in the tool's own manifest under the sample, not here;
* reads that record, the step statuses, the code that wrote each step and the tool versions out of a dataset that already holds them
  (:func:`run_block`): the ``run`` block of ``results_manifest.json``, the tree's one manifest (``results_layout.refresh_manifest`` calls it). Nothing is run or
  probed to fill it, and a report written before any of it loads unchanged: ``null`` is "not recorded", never inferred.

The environment each tool ran in and the databases it read (T745) are copied the same way: each step stamps them in its report at its pre-flight (:mod:`~funsuite_bgc_np.toolchain`),
and the block lists each environment and database once with the tools and steps that used it.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from . import provenance, toolchain
from .pipeline_steps import STEP_IDS
from .results_layout import ResultsLayout
from .step_reports import BGC_MINING_REPORT, MERGED_DATASET_REPORT

RUN_RECORD_METHOD = "funsuite-heuristic:run-record"

#: The variable Snakemake's adapters and strategies set in the environment of every ``funsuite`` command they start (``workflow/scripts/adapters/base.py``,
#: ``run_logged_command``: the workflow never imports the package, so the name is spelt there too and ``tests/test_run_record.py`` keeps the two equal).
RUN_ENTRY_VARIABLE = "FUNSUITE_RUN_ENTRY"
SNAKEMAKE_ENTRY = "snakemake"

#: ``source`` of a record: who wrote it. The web runner's is ``JOB_PARAMETERS_SOURCE`` of ``server/pipeline_runner.py`` (the same string).
WEB_SOURCE = "funsuite-web"
CLI_SOURCE = "funsuite-cli"
SNAKEMAKE_SOURCE = "funsuite-snakemake"
SOURCES = (WEB_SOURCE, CLI_SOURCE, SNAKEMAKE_SOURCE)

COMMAND_BASIS = (
    "The BGC Mining values this command knew when it consolidated: the mining tools it was told were asked for (absent when the command was not told), the MIBiG search, "
    "BiG-SCAPE and CoreFinder it ran, and the consolidation's own numbers (command-line value or the documented default in force). The options of each mining tool are in "
    "that tool's own manifest under the sample; the later steps record theirs in their own reports."
)


def run_source() -> str:
    """Who is writing the record of a command: Snakemake's adapters mark the commands they start (:data:`RUN_ENTRY_VARIABLE`), every other command is the CLI's."""
    return SNAKEMAKE_SOURCE if os.environ.get(RUN_ENTRY_VARIABLE, "").strip().lower() == SNAKEMAKE_ENTRY else CLI_SOURCE


# ----- the tool labels a dataset records ------------------------------------------------------------------------------------------------


def _get(obj: Any, key: str) -> Any:
    return obj.get(key) if isinstance(obj, Mapping) else getattr(obj, key, None)


def recorded_tool_methods(bgcs: Iterable[Any], metadata: Mapping[str, Any] | None) -> dict[str, list[str]]:
    """The ``method`` labels a report already carries, by tool: those of the BGC Mining evidence (``bgcs[].tool_predictions[]``), CoreFinder's
    evidence-only record (T611) and its Gene Prediction runs (T614) and BiG-SCAPE's. Copied, never composed: a tool whose evidence has no label (antiSMASH's) is absent.

    ``bgcs`` are the BGCs as the report holds them, models or dictionaries (the consolidation calls it before the report is written, the web job and
    the manifest after).
    """
    methods: dict[str, set[str]] = {}
    for bgc in bgcs:
        for evidence in _get(bgc, "tool_predictions") or []:
            name, method = _get(evidence, "tool_name"), _get(evidence, "method")
            if name and method:
                methods.setdefault(str(name), set()).add(str(method))
        # CoreFinder's answer for a BGC no detector called is kept as evidence only, not as a tool prediction (T611)
        kept = (_get(bgc, "metadata") or {}).get("corefinder_evidence") if isinstance(_get(bgc, "metadata"), Mapping) else None
        if isinstance(kept, Mapping) and kept.get("tool_name") and kept.get("method"):
            methods.setdefault(str(kept["tool_name"]), set()).add(str(kept["method"]))
    metadata = metadata or {}
    # CoreFinder's run over a whole Gene Prediction sequence (T614) is recorded once per sequence, not on a BGC
    sequences = (metadata.get("corefinder") or {}).get("sequences") if isinstance(metadata.get("corefinder"), Mapping) else None
    for run in sequences if isinstance(sequences, list) else []:
        if isinstance(run, Mapping) and run.get("status") == "ran" and run.get("method"):
            methods.setdefault("CoreFinder", set()).add(str(run["method"]))
    bigscape = metadata.get("bigscape")
    if isinstance(bigscape, Mapping) and bigscape.get("method"):
        methods.setdefault("BiG-SCAPE", set()).add(str(bigscape["method"]))
    return {tool: sorted(labels) for tool, labels in sorted(methods.items())}


# ----- what a CLI or Snakemake command asked for ------------------------------------------------------------------------------------------


def command_parameters(
    *,
    mining_tools: Sequence[str] | None,
    consolidation: Mapping[str, Any],
    mibig_blast: Mapping[str, Any],
    bigscape: Mapping[str, Any],
    corefinder: Mapping[str, Any],
    cpus: int | None,
    tool_methods: Mapping[str, Sequence[str]],
    source: str | None = None,
) -> dict[str, Any]:
    """``metadata.parameters`` of a CLI or Snakemake consolidation, in the shape of a web job's (``JobParameters``, data dictionary §1.C).

    ``mining_tools`` are the mining tools the command was told were asked for (``funsuite bgc-mining --tools``; ``funsuite consolidate --asked-tools``,
    which Snakemake passes): ``None`` when it was not told (a plain ``funsuite consolidate``), and the key is then absent, so a reader says the report does
    not record whether the run asked, as before. ``consolidation``, ``mibig_blast``, ``bigscape`` and ``corefinder`` are the sections of ``bgc_mining`` of the
    same names, with the same keys as the web job's for the values they share; ``cpus`` is ``None`` when the command used every available CPU or its
    three thread counts differ. Only the BGC Mining section exists: a command records what it was asked, and the later steps record theirs in their own reports.
    """
    mining: dict[str, Any] = {}
    if mining_tools is not None:
        mining["mining_tools"] = list(mining_tools)
    mining.update(consolidation=dict(consolidation), mibig_blast=dict(mibig_blast), bigscape=dict(bigscape), corefinder=dict(corefinder))
    return {
        "source": source or run_source(),
        "basis": COMMAND_BASIS,
        "cpus": cpus,
        "bgc_mining": mining,
        "tool_methods": {tool: list(labels) for tool, labels in tool_methods.items()},
    }


def agreed_cpus(*counts: int | None) -> int | None:
    """The one CPU count the given thread counts agree on, ``None`` when none was given or they differ."""
    given = {count for count in counts if count is not None}
    return given.pop() if len(given) == 1 else None


# ----- the run block of the manifest -------------------------------------------------------------------------------------------------------


def _as_dict(value: Any) -> dict[str, Any] | None:
    return dict(value) if isinstance(value, Mapping) else None


def run_block(data: Mapping[str, Any] | None) -> dict[str, Any]:
    """The ``run`` block of ``results_manifest.json``, read from a dataset (the merged report, or BGC Mining's when no later step has run).

    * ``parameters``: ``metadata.parameters`` as the report holds it (a web job's, a CLI's or Snakemake's; ``null``: the report records none);
    * ``tool_methods``: the ``method`` label of each BGC Mining tool the report records (carries each tool's version when upstream states one);
    * ``annotators``: BGC Annotate's tool runs with their recorded version and state (``null``: no BGC Annotate report was merged);
    * ``steps``: for each step that recorded a status level or the code that wrote its report, by step id: ``level`` and, since T651, ``funsuite_commit``,
      ``funsuite_dirty`` and ``funsuite_dirty_files`` (a key a step did not record is ``null``; ``null`` for the block: none did);
    * ``commits``, ``mixed_commits`` and ``dirty_steps`` (T651, :func:`~funsuite_bgc_np.provenance.commits_summary`): the distinct commits the steps record, whether
      more than one wrote this tree (a resumed run, one step run again alone), and the steps written with uncommitted changes; all ``null`` when no step recorded its code;
    * ``environments`` and ``databases`` (T745, :func:`~funsuite_bgc_np.toolchain.run_block_parts`): each helper environment (variable, prefix, spec fingerprint) and each database
      (root, manifest, manifest sha256, the release the manifest states) the steps' tools were verified with, once, with the ``tools`` and ``steps`` that used it; ``null`` when no step recorded one.

    Everything is copied from ``data``; a key the dataset lacks is ``null``, never a value made up.
    """
    data = data if isinstance(data, Mapping) else {}
    metadata = data.get("metadata") if isinstance(data.get("metadata"), Mapping) else {}
    states = _as_dict(metadata.get("bgc_annotate"))
    runs = states.get("tool_runs") if states else None
    statuses = _as_dict(metadata.get("step_status"))
    if statuses is None and isinstance(data.get("step_status"), Mapping):  # BGC Mining's own report holds its level at the top
        statuses = {"bgc_mining": data["step_status"]}
    code = _as_dict(metadata.get(provenance.STEP_PROVENANCE_KEY))
    if code is None and provenance.step_provenance_of(metadata) is not None:  # BGC Mining's own report holds the code that wrote it in its metadata
        code = {"bgc_mining": provenance.step_provenance_of(metadata)}
    names = sorted({*(statuses or {}), *(code or {})}, key=lambda step: STEP_IDS.index(step) if step in STEP_IDS else len(STEP_IDS))
    steps = None
    if statuses is not None or code is not None:
        steps = {}
        for step in names:
            value = (statuses or {}).get(step)
            steps[step] = {
                "level": (value.get("level") if isinstance(value, Mapping) else value) if step in (statuses or {}) else None,
                **{key: (code or {}).get(step, {}).get(key) for key in provenance.STEP_PROVENANCE_KEYS},
            }
    summary = provenance.commits_summary(code) if code is not None else {"commits": None, "mixed_commits": None, "dirty_steps": None}
    chains = _as_dict(metadata.get(toolchain.STEP_TOOLCHAIN_KEY))
    if chains is None and toolchain.step_toolchain_of(metadata) is not None:  # BGC Mining's own report holds the toolchain of its pre-flight in its metadata
        chains = {"bgc_mining": toolchain.step_toolchain_of(metadata)}
    return {
        "method": RUN_RECORD_METHOD,
        "parameters": _as_dict(metadata.get("parameters")),
        "tool_methods": recorded_tool_methods(data.get("bgcs") or [], metadata) if "bgcs" in data else None,
        "annotators": (
            [
                {key: run.get(key) for key in ("annotator", "tool", "tool_version", "status")}
                for run in runs
                if isinstance(run, Mapping)
            ]
            if isinstance(runs, list)
            else None
        ),
        "steps": steps,
        **summary,
        **toolchain.run_block_parts(chains),
    }


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def dataset_of(sample_root: Path | str) -> dict[str, Any] | None:
    """The dataset the run block is read from: the merged report when the tree has one, else BGC Mining's; ``None`` when neither can be read."""
    layout = ResultsLayout(sample_root)
    for relative in (MERGED_DATASET_REPORT, BGC_MINING_REPORT):
        path = layout.locate(relative)
        if path.is_file():
            data = _read_json(path)
            if data is not None:
                return data
    return None

