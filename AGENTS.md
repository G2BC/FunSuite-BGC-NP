# Project Guidelines & Rules for FunSuite-BGC-NP

## Mandatory Rule

**All downloads and configurations must occur during installation and NOT during initialization.**
Always review all dependencies and guarantee that everything is set before starting the pipeline. Everything must be downloaded and installed automatically during installation.

### Requirements:

1. **Installation Phase (`funsuite setup` & installation specs)**:
   - All external source code clones, pre-trained model weights, databases (antiSMASH databases, CoreFinder models, f-BGM Figshare models & Pfam files), and dependencies must be downloaded and fully configured during the installation phase.
   - Running `funsuite setup` must download, install, and configure all required source code, models, and databases across all tools (`antismash`, `f-BGM`, `CoreFinder`, etc.) in a single automated step.
   - Installation specifications (`envs/mamba_env.yaml`, `envs/*.yaml`, `pyproject.toml`) must encompass all tools across all steps.

2. **Initialization & Pipeline Execution Phase (Pre-flight Verification Only - NO Downloads)**:
   - Before executing any pipeline step (via CLI or Snakemake), the suite must verify that all required binaries, Python packages, model weights, and databases for the active tools are present and valid.
   - **NO downloads or configurations may occur during initialization or pipeline execution.**
   - If any required asset, model, database, binary, or Python dependency is missing at initialization, the workflow must NOT trigger downloads in the background; it must fail upfront immediately with a clear, actionable diagnostic message instructing the user to run `funsuite setup` or install the missing dependencies.

## Documentation Review & Maintenance Rule

**Always review and update documentation whenever code or features change.**
Whenever a feature, pipeline step, tool, or schema is added, updated, refactored, or fixed:
- Review and update all relevant documentation across the project (e.g., `docs/`, `README.md`, data dictionaries, architecture guides, and walkthroughs).
- Ensure documentation strictly reflects current schemas, arguments, supported tools, file formats, and architectural decisions.
- Never leave documentation obsolete or out of sync with the codebase.

## Feature Execution Command Rule

**Always deliver the exact command to execute the feature under development.**
Whenever a feature, pipeline step, or tool is developed, modified, or verified:
- Always provide the user with the exact, copy-pasteable command-line invocation(s) to run and test the feature.
- Include realistic arguments, flags, file paths, and environment settings so the user can immediately execute and validate the functionality on real or test datasets.

## Commit Guidelines

**Always print an adequate git commit message whenever files are changed.**
The commit message must follow Conventional Commits standard (`fix(...)`, `feat(...)`, `refactor(...)`, etc.) with a concise title line and bullet points detailing the specific changes made across modified files.
