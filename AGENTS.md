# Project Guidelines & Rules for FunSuite-BGC-NP

## Mandatory Rule

**All downloads and configurations must occur during installation and NOT during initialization.**
Always review all dependencies and guarantee that everything is set before starting the pipeline. Everything must be downloaded and installed automatically during installation.

### Requirements:

1. **Installation Phase (`funsuite setup` & installation specs)**:
   - All external source code clones, pre-trained model weights, databases (antiSMASH databases, CoreFinder models, f-BGM Figshare models & Pfam files), and dependencies must be downloaded and fully configured during the installation phase.
   - Running `funsuite setup` must download, install, and configure all required source code, models, and databases across all tools (`antismash`, `f-BGM`, `CoreFinder`, etc.) in a single automated step.
   - Installation specifications (`environment.yml`, `workflow/envs/*.yaml`, `pyproject.toml`) must encompass all tools across all steps.
   - Setup removes the large files that only setup reads. A file that setup downloads or writes only to derive an installed asset (a source database, an archive, an intermediate FASTA) is deleted by setup as soon as the derived asset is installed, verified and recorded in its manifest, which keeps the source's size and checksum. The pre-flight never asks for such a file, and a setup that needs it again fetches only that file.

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

## Frontend Accessibility & Quality Rules (O3 World & WCAG 2.2)

**Always maintain full dark/light mode parity and strictly adhere to O3 World Frontend Guidelines and WCAG 2.2 AA standards.**
Whenever frontend components, pages, styles, or templates are added, modified, or reviewed:

1. **Dual-Mode Parity & High Contrast (WCAG 2.2 AA)**:
   - Every UI component must seamlessly support both light mode and dark mode. Never hardcode single-theme backgrounds or borders (e.g., avoid isolated `bg-dark-900` or `border-slate-800` without light counterparts `bg-white dark:bg-dark-900`, `border-slate-200 dark:border-slate-800`).
   - Normal text must achieve a contrast ratio of at least 4.5:1 against its background. Large text (≥18pt or ≥14pt bold) and user interface components/graphical boundaries must achieve at least 3:1.
   - Strictly avoid low-contrast text combinations: never use bare `text-slate-400` or `text-slate-500` on white/light backgrounds. Always pair secondary text with light/dark classes such as `text-slate-600 dark:text-slate-400` or `text-slate-700 dark:text-slate-300`.
   - Form controls, input borders, and badge borders must maintain at least 3:1 contrast against surrounding surfaces in both themes.

2. **O3 World HTML & CSS Standards (o3w-frontend-guidelines)**:
   - Use meaningful HTML semantic landmarks (`<main id="main-content">`, `<nav>`, `<header>`, `<footer>`, `<section>`).
   - All interactive buttons must have an explicit `type="button"` (or `type="submit"`).
   - All data table headers must declare `<th scope="col">` (or `<th scope="row">`) for accessible tabular presentation.
   - Avoid arbitrary `!important` declarations in styling; structure CSS utility classes predictably and cleanly.
   - Provide a skip-to-content mechanism for keyboard users.

3. **Accessible Form Controls & Focus States (WCAG 2.2)**:
   - Every input, select, textarea, and range slider must have an associated programmatic label (`<label htmlFor="...">` or `aria-label`).
   - Every interactive element must display a clear, non-obscured focus indicator when focused via keyboard (e.g. `focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden`); the ring must reach 3:1 against the surface in both themes.
   - Ensure interactive targets meet minimum target dimensions (≥24x24px).

4. **Unified Typography Scale & Legibility Standards**:
   - A strict minimum font-size floor of **12.33px** (`calc(11px + 1pt)` / `text-caption`) applies across all general UI elements, data tables, badges, form helpers, and SVG/Canvas visualizations (with **12px** / `calc(var(--fs-xs) - 1pt)` / `text-nav` dedicated to core navigation menu tabs).
   - All font sizes must pull from the centralized design tokens defined in `web/src/index.css` and `web/tailwind.config.js` (`nav`: `calc(var(--fs-xs) - 1pt)` / 12px, `caption`: `calc(11px + 1pt)` / 12.33px, `xs`: `calc(12px + 1pt)` / 13.33px, `sm`: `calc(14px + 1pt)` / 15.33px, `base`: `calc(16px + 1pt)` / 17.33px, `lg`: `calc(18px + 1pt)` / 19.33px, `xl`: `calc(20px + 1pt)` / 21.33px, `2xl`: `calc(24px + 1pt)` / 25.33px, `3xl`: `calc(30px + 1pt)` / 31.33px).
   - Never use sub-11px arbitrary classes (such as `text-[9px]` or `text-[10px]`) or dynamic font size calculations that shrink labels below the floor (`minFontSize < 11`).
   - SVG charts and visualizations must maintain visual parity with the UI typography scale: axis tick labels and legends must render at `12.33px` (`--fs-caption`), axis titles at `14.33px`–`15.33px` (`--fs-sm`), and chart headings at `17.33px`–`25.33px`. Never allow SVG text to fall back to unstyled default browser sizes.

## Frontend Testing & Verification Rule

**Always create and perform automated tests to verify frontend changes based on accessibility and frontend guidelines.**
Whenever frontend components, pages, forms, styles, or templates are added, modified, refactored, or fixed:
- Automated tests (`npm --prefix web test` or `node --test web/src/tests/*.test.mjs`) must be executed across the whole frontend to verify compliance before concluding any task.
- Automated tests must cover and enforce the guidelines:
  1. **Button Semantics**: Every `<button>` must declare an explicit `type="button"`, `type="submit"`, or `type="reset"`.
  2. **Tabular Accessibility**: Every data table `<th>` must declare `scope="col"` or `scope="row"`.
  3. **Form Controls**: Every interactive `<input>`, `<select>`, and `<textarea>` must have an associated programmatic label (`<label htmlFor="...">`, `aria-label`, or `aria-labelledby`).
  4. **Focus Indicators**: Every interactive button and control must declare visible keyboard focus indicators (e.g. `focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400`).
  5. **Dual-Theme Contrast**: Dark and light mode parity must be maintained, preventing un-paired low-contrast classes on light mode (e.g. avoiding bare `text-slate-400` on light mode).
  6. **Semantic Landmarks & Navigation**: Verification of root landmark structure (`<main id="main-content">`, `<nav>`, `<header>`, `<footer>`) and skip-to-content mechanism.
  7. **Typography & Legibility Standards**: Automated verification that no sub-11px font sizes (`text-[9px]`, `text-[10px]`, `text-[7px]`, `text-[8px]`, `minFontSize < 11`) or unmapped legacy tokens exist in frontend components.
- When new frontend features, components, or patterns are introduced, the automated test suite (`web/src/tests/frontendGuidelines.test.mjs`) must be maintained and updated to test the new functionality. Never complete a frontend task without running and passing these tests.

## Frontend Data Integrity & Mock Data Rule

**Mock data must be used only for verification and tests. Mock data never should be presented in the running frontend.**
Whenever developing, modifying, or auditing frontend components, pages, or data structures:
- **Exclusivity of Mock Data**: Mock datasets, simulated responses, dummy heuristics, and synthetic test fixtures must reside exclusively in automated test suites (`web/src/tests/*.test.mjs`, unit tests, schema conformance tests, or scratch test scripts) and must be used ONLY for verification and testing.
- **Strict UI Truthfulness**: Running frontend views, visualizations, analytics dashboards, and inspector tabs must never bundle, import, or render mock data, dummy heuristics, fake scores (e.g. `|| 0.88`), or synthetic cluster fallbacks.
- **Accessible Dual-Theme Empty States**: When an active dataset is not loaded (`bgcs.length === 0`), or when specific genomic features (synteny alignments, transposons, predicted structures) are absent, components must display truthful, accessible dual-theme empty state messages explaining the absence of data rather than generating synthetic placeholders.

## Snakemake Best-Practice Workflow Standards

**All Snakemake workflows, rules, environments, and wrappers must strictly adhere to snakemake-workflows best practices and idiomatic Python design patterns.**
Whenever workflows, rules, tools, environments, or pipeline scripts are added, updated, refactored, or fixed:
1. **Canonical Directory Structure**:
   - Organize all workflow components into `workflow/` (`workflow/Snakefile`, `workflow/rules/*.smk`, `workflow/envs/*.yaml`, `workflow/scripts/`).
   - Maintain configuration and sample definitions in `config/` (`config/config.yaml`, `config/samples.tsv`, `config/README.md`).
   - Maintain minimal synthetic integration test data in `.tests/integration/` (`.tests/integration/config/`, `.tests/integration/data/`).
   - Maintain a root `Snakefile` that includes `workflow/Snakefile` for backward compatibility.
2. **Idiomatic Python Design Patterns**:
   - **Adapter Pattern**: External CLI tools must implement the abstract `ToolAdapter` interface (`workflow/scripts/adapters/`) with a uniform `run(input, output, config, threads, log) -> Path` contract.
   - **Strategy Pattern**: Multi-stage pipeline steps (the five steps) must implement swappable strategy classes (`workflow/scripts/strategies/`) selectable via `config/config.yaml`.
   - **Factory Pattern**: Centralized factories (`workflow/scripts/factory.py`) must be used to register and instantiate tool adapters and execution strategies.
3. **Declarative Rules & Dual-Mode Scripts**:
   - Snakemake rules must use declarative directives (`input:`, `output:`, `log:`, `conda:`, `threads:`, `resources:`, `params:`, `script:`).
   - Rule scripts in `workflow/scripts/` must support dual-mode execution (direct Snakemake `script:` invocation and standalone CLI invocation).
4. **Mandatory Preflight Verification**:
   - Workflows must perform strict upfront verification of active tools and dependencies during startup, immediately terminating if any asset is missing, without triggering background downloads.

## Fast & Cheap Tests Rule

**Tests and verification runs use the smallest amount of data that exercises the behaviour, so they stay fast and cheap.**
- **Unit tests**: synthetic records or tiny real excerpts: short contigs (a few hundred bp to a few kb), a handful of proteins (aim for 10 or fewer), small recorded tool outputs and tiny databases built for the test. Never a whole genome, a whole chromosome, a full reference database or a model download.
- **Speed**: a unit test should finish in well under a second; anything slower or needing installed tools, assets or the network is marked `@pytest.mark.integration`.
- **Live checks of real tools**: the smallest real input that shows the behaviour (one short contig, one small Starship, a few proteins), at most 4 CPUs, re-reading kept or cached outputs instead of re-running a tool wherever the code allows it. Never a whole genome, a full pipeline run or a full database search unless the task requires it and the user agrees.
- **Fixtures**: cut real fixtures down to the records a test needs and say in the test or the fixture's README where they come from.

## Public Repository Rule

**This repository is public: no internal material in any tracked file.**
- Never write a task-card id, a decision number, a review or audit code, a branch or pull-request name, or a statement of who decided or asked for something and when, into documentation, configuration comments, messages a program prints, release notes or commit messages. State the rule or the behaviour itself; give a date only for a measurement or a data snapshot.
- Never write a login, a host name, a private file-system path, an e-mail address of a person or a quote of a private conversation. Use placeholders (`<user>@<host>`, `/data/funsuite`).
- One exception: the `signed_by` field of a signed table names the person who signed it (Alexandre Rafael Lenz for the maintainers): the column of a signed row, or the header line of a table signed as a whole. It holds a name, never a login or an e-mail address.
- Task tracking (cards, decisions, plans, design drafts) and the detailed assistant notes are kept outside the repository and are never added back: `docs/remediation/`, `docs/redesign/` and `CLAUDE.md` are ignored on purpose.
- Documentation describes what the software does now. What changed between versions belongs in `CHANGELOG.md`, in the words of a release note.

## Commit Guidelines

**Always print an adequate git commit message whenever files are changed.**
The commit message must follow Conventional Commits standard (`fix(...)`, `feat(...)`, `refactor(...)`, etc.) with a concise title line and bullet points detailing the specific changes made across modified files.


