"""BGC Annotate: the annotators' interface and registry, and the runner (T265).

``docs/bgc_annotate.md`` is the specification. ``funsuite bgc-annotate`` (CLI) and the Snakemake rule ``bgc_annotate``
run :func:`run_bgc_annotate` on the scope :func:`load_scope` reads from the BGC Mining report; a web job runs the command beside
Chemical Structure (T266, ``server/pipeline_runner.py``).
"""

from __future__ import annotations

from .annotator import (
    ANNOTATORS,
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    BgcInput,
    ProteinInput,
    ToolRunDescription,
    annotator_tools,
    annotators_for_bgc_mining,
    default_annotator_names,
    opt_in_annotator_names,
    proteins_fasta,
    register_annotator,
    resolve_annotators,
    tools_left_out_for_host,
    tools_left_out_for_input,
    unrequested_licensed_tools,
    with_opt_in,
)
from .runner import AnnotationScope, GeneInScope, cache_key_of, load_scope, reading_key_of, run_bgc_annotate

# The built annotators register themselves on import (``register_annotator``).
from . import antismash_harvest  # noqa: E402,F401  (T267)
from . import interproscan_ingest  # noqa: E402,F401  (T268)
from . import context_ingest  # noqa: E402,F401  (T269)
from . import refhits  # noqa: E402,F401  (T270)
from . import eggnog  # noqa: E402,F401  (T271)
from . import kofamscan  # noqa: E402,F401  (T492)
from . import cazy  # noqa: E402,F401  (T272)
from . import cupp_groups  # noqa: E402,F401  (T339, opt-in)
from . import merops  # noqa: E402,F401  (T273)
from . import tcdb  # noqa: E402,F401  (T274)
from . import localization  # noqa: E402,F401  (T275)
from . import tf  # noqa: E402,F401  (T276)
from . import catalytic  # noqa: E402,F401  (T277)
from . import p450  # noqa: E402,F401  (T278)
from . import hitec  # noqa: E402,F401  (T471)
from . import contp  # noqa: E402,F401  (T540)
from . import phibase  # noqa: E402,F401  (T679)
from . import virulence_families  # noqa: E402,F401  (T680)
from . import effector_predict  # noqa: E402,F401  (T682)
from . import host_localization  # noqa: E402,F401  (T831)
from . import funvfpred  # noqa: E402,F401  (T683)
from . import self_resistance  # noqa: E402,F401  (T692)
from . import structure_search  # noqa: E402,F401  (T287 split (b), opt-in)
from . import curated_match_annotator  # noqa: E402,F401  (T600)

__all__ = [
    "ANNOTATORS",
    "AnnotationScope",
    "Annotator",
    "AnnotatorContext",
    "AnnotatorDescription",
    "BgcInput",
    "GeneInScope",
    "ProteinInput",
    "ToolRunDescription",
    "annotator_tools",
    "tools_left_out_for_host",
    "tools_left_out_for_input",
    "annotators_for_bgc_mining",
    "cache_key_of",
    "default_annotator_names",
    "load_scope",
    "opt_in_annotator_names",
    "proteins_fasta",
    "reading_key_of",
    "register_annotator",
    "resolve_annotators",
    "run_bgc_annotate",
    "unrequested_licensed_tools",
    "with_opt_in",
]
