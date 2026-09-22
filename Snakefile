"""Root Snakefile delegating to canonical workflow/Snakefile.

Maintained for backward compatibility with existing command-line invocations.

Snakemake restores the default target after a nested ``include:``, so ``rule all`` of
``workflow/Snakefile`` is not the default target here. Without ``rule root_all`` a bare
``snakemake -n`` from the repository root would report nothing to be done.
"""


include: "workflow/Snakefile"


rule root_all:
    """Default target of the root shim: the same targets as ``rule all`` in workflow/Snakefile."""
    default_target: True
    input:
        TARGETS,
