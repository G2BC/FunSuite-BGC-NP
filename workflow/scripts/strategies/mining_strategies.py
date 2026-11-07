"""BGC Mining strategies."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .base import MiningStrategy, run_step_command

try:
    from ..adapters.base import config_options, cpus_options, only_options
except (ImportError, ValueError):
    from adapters.base import config_options, cpus_options, only_options

logger = logging.getLogger(__name__)

#: ``config`` key -> ``funsuite consolidate`` option, forwarded only when the key is set (not
#: ``None``): an unset value leaves the command's own default, which reads
#: ``funsuite_bgc_np.defaults.TOOL_DEFAULTS`` (T62), so no threshold is repeated here.
_VALUE_OPTIONS: dict[str, str] = {
    "min_overlap_bp": "--min-overlap-bp",
    "min_overlap_fraction": "--min-overlap-fraction",
    "captain_max_distance_bp": "--captain-max-distance-bp",
    "bigscape_cutoff": "--bigscape-cutoff",
    "bigscape_classify": "--bigscape-classify",
    "mibig_evalue": "--mibig-evalue",
    "mibig_db_dir": "--mibig-dir",
}

#: ``config`` key -> ``funsuite consolidate`` switch, added when the key is truthy.
_SWITCH_OPTIONS: dict[str, str] = {
    "skip_bigscape": "--skip-bigscape",
    "skip_mibig_blast": "--skip-mibig-blast",
    "skip_corefinder": "--skip-corefinder",
}

#: ``sample_metadata`` key -> ``funsuite consolidate`` option (the sample sheet's optional columns).
_METADATA_OPTIONS: dict[str, str] = {
    "organism": "--organism",
    "strain": "--strain",
    "taxonomy": "--taxonomy",
    "tax_id": "--tax-id",
}


class ConsensusMiningStrategy(MiningStrategy):
    """Consensus consolidation of the mining tools' outputs, run through ``funsuite consolidate``.

    The default BGC Mining strategy (``consolidation.strategy: consensus``): the ``bgc_consolidation``
    rule reaches the package through this class, the way Chemical Structure, Chemical Classification and Bioactivity & Properties do through theirs, so the
    rule's log, the process-group time limit and the command line are the same for both.

    ``mine`` runs ``funsuite consolidate <sample_dir> --output-dir <output_dir>`` and forwards
    every option the rule passes, only when it is set: ``config["min_overlap_bp"]``,
    ``["min_overlap_fraction"]``, ``["captain_max_distance_bp"]`` (``--captain-max-distance-bp``),
    ``["bigscape_cutoff"]``, ``["bigscape_classify"]``,
    ``["mibig_evalue"]`` and ``["mibig_db_dir"]`` (``--mibig-dir``), the ``skip_bigscape`` /
    ``skip_mibig_blast`` / ``skip_corefinder`` switches, ``assembly`` / ``gff`` (``--assembly`` /
    ``--gff``) and the ``organism`` / ``strain`` / ``taxonomy`` / ``tax_id`` entries of
    ``sample_metadata``. ``config["only"]``, a list of directory names below ``sample_dir``,
    becomes ``--only``: the ``bgc_consolidation`` rule passes the directories it declares (its
    ``input:``), so a tool directory an earlier run left under the sample is not read as a current
    result (T146); without it the command reads every tool directory present, as it does by hand.
    ``config["asked_tools"]`` (``tools.bgc_mining``'s mining tools, T627) becomes ``--asked-tools``.
    ``threads`` becomes ``--cpus`` (the cores of the BiG-SCAPE run, the
    DIAMOND threads of the MIBiG search and CoreFinder made inside consolidation; ``None`` adds no
    flag, so the command uses every available CPU) and ``config["timeout_min"]``
    (``timeouts.consolidation``) its ``--timeout-min``, which also stops the command past it (T88).
    CoreFinder runs only with ``--run-corefinder``, which this strategy never passes: the
    ``corefinder_annotation`` rule's output is what consolidation reads. ``config["from_gene_prediction"]`` (Gene Prediction is part of the run,
    T552) becomes ``--from-gene-prediction`` and ``config["sample_input"]`` ``--sample-input``; the command reads Gene Prediction's GenBank as the
    assembly, so ``assembly`` is not given with it. **With Gene Prediction CoreFinder always runs** (T614, decided 2026-10-31): ``funsuite consolidate
    --from-gene-prediction`` runs it over each whole sequence inside the consolidation, whatever ``tools.bgc_mining`` says, so the strategy needs no flag
    for it and ``common.smk`` refuses ``consolidation.skip_corefinder`` beside ``gene_prediction.enabled``. **With Gene Prediction BiG-SCAPE is
    never run** (T616, decided 2026-10-31): the same command records ``metadata.bigscape`` as ``skipped`` with the rule's reason and verifies no
    BiG-SCAPE environment, whatever ``skip_bigscape`` says, and the workflow plans no ``bigscape_clustering`` job.
    """

    name: str = "consensus"

    def mine(
        self,
        sample_dir: Path,
        output_dir: Path,
        assembly: Path | None = None,
        gff: Path | None = None,
        sample_metadata: Mapping[str, str] | None = None,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        cmd = [
            "funsuite",
            "consolidate",
            str(sample_dir),
            "--output-dir",
            str(output_dir),
            *cpus_options(threads),
        ]
        if assembly is not None:
            cmd += ["--assembly", str(assembly)]
        if gff is not None:
            cmd += ["--gff", str(gff)]
        cmd += config_options(cfg, _VALUE_OPTIONS)
        cmd += only_options(cfg)
        # the BGC Mining tools the run asked for, as tokens (T627): `whole_sequence.detectors_asked` then reads as the CLI's and the web job's
        if cfg.get("asked_tools"):
            cmd += ["--asked-tools", ",".join(str(name) for name in cfg["asked_tools"])]
        # Gene Prediction (T552, opt-in): its annotated GenBank is the assembly, named by the command and checked there; `sample_input` is the file
        # Gene Prediction read, whose sha256 the command compares with its report's. Neither is passed unless the rule asks (gene_prediction.enabled).
        if cfg.get("from_gene_prediction"):
            cmd += ["--from-gene-prediction"]
            if cfg.get("sample_input"):
                cmd += ["--sample-input", str(cfg["sample_input"])]
        cmd += [flag for key, flag in _SWITCH_OPTIONS.items() if cfg.get(key)]
        cmd += self._metadata_options(sample_metadata)

        run_step_command(
            cmd, name="ConsensusMiningStrategy", timeout_key="consolidation", config=cfg, log_file=log_file
        )

        # layout 2 names the folder `c_step1_bgc_mining` and the report `bgc_mining.json` (T623); the adapters never import the package
        consolidated_json = output_dir / ("bgc_mining.json" if output_dir.name == "c_step1_bgc_mining" else "fungi_bgc_consolidated.json")
        if not consolidated_json.is_file():
            raise FileNotFoundError(
                f"'funsuite consolidate' finished but wrote no {consolidated_json}: pass the "
                "sample's 'consolidated' (layout 2: 'c_step1_bgc_mining') directory as output_dir (the command writes into "
                "<output-dir>/consolidated unless the directory is already named that)."
            )
        return consolidated_json

    @staticmethod
    def _metadata_options(sample_metadata: Mapping[str, str] | None) -> list[str]:
        """``--organism=<v>`` ... for the non-empty ``sample_metadata`` entries.

        The ``--flag=value`` form keeps a value that starts with ``-`` from being read as an
        option. A key with no ``funsuite consolidate`` flag is an error, never dropped silently.
        """
        meta = dict(sample_metadata or {})
        unknown = sorted(set(meta) - set(_METADATA_OPTIONS))
        if unknown:
            raise ValueError(
                f"Unknown sample metadata key(s): {', '.join(unknown)}. "
                f"Known keys: {', '.join(_METADATA_OPTIONS)}."
            )
        options = []
        for key, flag in _METADATA_OPTIONS.items():
            value = "" if meta.get(key) is None else str(meta[key]).strip()
            if value:
                options.append(f"{flag}={value}")
        return options
