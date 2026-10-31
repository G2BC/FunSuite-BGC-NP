"""Adapter for starfish: the single-genome Gene Finder chain of the upstream toolkit (T30)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, sample_root_of

#: Keys of ``config/config.yaml`` -> ``starfish:``. Nothing may name comparison genomes, a
#: BLAST database or element-finder parameters: insert/flank/summarize are out of scope.
ALLOWED_CONFIG_KEYS = frozenset({"sketch_merge_bp", "threads", "mem_mb", "time_min"})


class StarfishAdapter(ToolAdapter):
    """Shell out to ``funsuite starfish``, which runs ``annotate → consolidate → sketch`` plus
    the captain-family ``hmmsearch`` on the sample's one genome.

    Config keys: ``sketch_merge_bp`` (``starfish sketch -m``, default 10000, the tutorial
    value); ``threads`` becomes ``--threads``. Any other key is refused, so a leftover key of
    the removed heuristic engine (``evalue``, ``window_size``, ``min_dr``, ``max_dr``) fails
    instead of being ignored. The adapter never imports the package.
    """

    name: str = "starfish"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        unknown = sorted(set(cfg) - ALLOWED_CONFIG_KEYS)
        if unknown:
            raise ValueError(
                f"Unknown starfish config key(s): {', '.join(unknown)}. The single-genome "
                f"wrapper accepts only {', '.join(sorted(ALLOWED_CONFIG_KEYS))}."
            )

        cmd = [
            "funsuite",
            "starfish",
            str(input_path),
            "--output-dir",
            str(sample_root_of(output_dir)),
            *self.cpus_options(threads, "--threads"),
        ]
        if cfg.get("sketch_merge_bp") is not None:
            cmd += ["--sketch-merge-bp", str(cfg["sketch_merge_bp"])]

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir
