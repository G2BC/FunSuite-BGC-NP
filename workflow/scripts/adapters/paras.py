"""Adapter for PARAS / PARASECT (Terlouw et al. 2026), the upstream A-domain substrate predictors (T232).

Shells out to ``funsuite paras``, which runs upstream's predictor in a local batch driver: one process of
the ``funsuite-paras`` helper environment (``workflow/envs/paras.yaml``, reached through
``FUNSUITE_PARAS_ENV``) loads the published model once from ``third_party/paras`` (``FUNSUITE_PARAS_DIR``)
and answers every protein by calling upstream's own ``parasect.api.run_paras`` / ``run_parasect``, which find
the A domains with their HMMs, extract the active-site signature and score it. Nothing is downloaded or
re-trained at run time: the four models and their metadata file are installed and checksummed by
``funsuite setup --tools paras``. The output JSON lists, per A domain, the coordinates, the signatures and the
ranked substrates with upstream's own numbers (``src/funsuite_bgc_np/paras.py`` for the contract).

This adapter is the standalone tool (any sample, GenBank file or protein FASTA); the Chemical Structure rule does not call
it yet (T243).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: ``funsuite paras --model`` choices (``funsuite_bgc_np.paras.PARAS_MODEL_KEYS``; the adapters never import the
#: package, so ``tests/test_workflow_patterns.py`` keeps this equal to it).
PARAS_MODELS: tuple[str, ...] = ("paras", "paras-all-substrates", "parasect", "parasect-bacterial")


class ParasAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite paras`` command.

    ``input_path`` is a sample's results directory (its ``antismash/*.region*.gbk`` files), a GenBank file or a
    protein FASTA. ``config`` keys: ``model`` (one of :data:`PARAS_MODELS`; default ``paras``), ``top_n``
    (ranked substrates per A domain; default 5), ``profile_alignment`` (upstream's structure-guided signature
    extraction; default false) and ``output_name`` (default ``paras_predictions.json``). The run is bounded by
    ``timeouts.paras`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports
    the package: validation of the input happens in the CLI.
    """

    name: str = "paras"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        model = cfg.get("model")
        if model is not None and model not in PARAS_MODELS:
            raise ValueError(f"paras.model must be one of {', '.join(PARAS_MODELS)}, got {model!r}")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / str(cfg.get("output_name", "paras_predictions.json"))

        cmd: list[str] = ["funsuite", "paras", str(input_path), "--output", str(output_path)]
        if model is not None:
            cmd += ["--model", str(model)]
        if cfg.get("top_n") is not None:
            cmd += ["--top-n", str(cfg["top_n"])]
        if cfg.get("profile_alignment") is True:
            cmd += ["--profile-alignment"]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)

        self._execute_command(cmd, log_file=log_file)
        return output_path
