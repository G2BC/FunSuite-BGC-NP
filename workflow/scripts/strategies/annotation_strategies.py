"""BGC Annotate strategies (T265)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .base import BgcAnnotateStrategy, run_step_command

logger = logging.getLogger(__name__)


class EnsembleAnnotationStrategy(BgcAnnotateStrategy):
    """BGC Annotate via ``funsuite bgc-annotate``: every listed annotator on the genes of the consolidated BGCs, each
    run once per distinct protein and cached (``docs/bgc_annotate.md`` §1-§3, §8), into one report.

    ``annotators`` is the ``tools.bgc_annotate`` list, passed as ``--annotators`` even when empty, so the command runs
    exactly the configured annotators and never its own default list; with none the report says no annotator ran.
    ``config["eggnog_sensitive"]`` (T594, ``bgc_annotate.eggnog_mapper.sensitive``) adds ``--eggnog-sensitive``: eggNOG-mapper's opt-in
    sensitive search (still on the Fungi-only database).
    """

    name: str = "ensemble"

    def annotate(
        self,
        consolidated_json: Path,
        output_json: Path,
        annotators: Sequence[str],
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> Path:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "bgc-annotate",
            str(consolidated_json),
            "--output",
            str(output_json),
            f"--annotators={','.join(str(name) for name in annotators)}",
            *(["--eggnog-sensitive"] if (config or {}).get("eggnog_sensitive") else []),
        ]
        run_step_command(
            cmd,
            name="EnsembleAnnotationStrategy",
            timeout_key="bgc_annotate",
            config=config,
            log_file=log_file,
            threads=threads,
        )
        return output_json
