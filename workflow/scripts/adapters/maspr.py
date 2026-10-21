"""Adapter for MASPR (Adduri et al. 2025), the upstream deep-learning NRPS A-domain predictor (T37)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class MasprAdapter(ToolAdapter):
    """Shell out to ``funsuite maspr``, which runs upstream's predictor in a local batch driver.

    ``funsuite maspr`` starts a driver process with the interpreter of the ``funsuite-maspr``
    helper environment (``workflow/envs/maspr.yaml``) that loads ESM-2 650M once and answers every
    gene holding A domains by calling the route function of the upstream ``maspr_server.py``
    in-process (T190: no server, no port), and writes the calls as the predictions JSON that
    ``funsuite chemical-structure --maspr-output`` consumes. Nothing is downloaded at run time: the pinned
    clone, ``maspr_model.pt``, the ``aden_predict`` binary and the ESM-2 650M files must have
    been installed by ``funsuite setup``.

    ``config`` keys: ``k`` (ranked labels per A-domain, upstream default 5), ``flank`` (residues added
    after an antiSMASH AMP-binding feature so upstream sees a complete adenylation domain), ``maspr_env``
    (prefix or ``bin/`` of the helper env; default ``$FUNSUITE_MASPR_ENV``), ``antismash_dir``
    (default ``<sample>/antismash``) and ``output_name`` (default ``maspr_predictions.json``). The
    run is bounded by ``timeouts.maspr`` (``--timeout-min``). ``startup_timeout`` (the seconds to
    wait for the server that no longer exists) was removed in T190 and is refused. The adapter
    never imports the package: validation happens in the CLI.
    """

    name: str = "maspr"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        if cfg.get("startup_timeout") is not None:
            raise ValueError(
                "the maspr config key startup_timeout was removed in T190: MASPR no longer runs a "
                "server, so there is no start-up to wait for; upstream's predictor is called by a "
                "batch driver process in the funsuite-maspr environment. Drop the key: the driver "
                "run is bounded by timeouts.maspr (--timeout-min)."
            )
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / str(cfg.get("output_name", "maspr_predictions.json"))

        cmd: list[str] = ["funsuite", "maspr", str(input_path), "--output", str(output_path)]
        if cfg.get("k") is not None:
            cmd += ["--k", str(cfg["k"])]
        if cfg.get("flank") is not None:
            cmd += ["--maspr-flank", str(cfg["flank"])]
        if cfg.get("maspr_env"):
            cmd += ["--maspr-env", str(cfg["maspr_env"])]
        if cfg.get("antismash_dir"):
            cmd += ["--antismash-dir", str(cfg["antismash_dir"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)

        self._execute_command(cmd, log_file=log_file)
        return output_path
