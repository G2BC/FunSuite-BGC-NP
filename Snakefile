"""Root Snakefile delegating to canonical workflow/Snakefile.

Maintained for backward compatibility with existing command-line invocations.
"""

include: "workflow/Snakefile"
