# T757 — A concise README and focused reference documents

**Status:** done (branch `t757-concise-readme`, this commit; verified: `ruff check src workflow tests` 0 findings, the full unit tier 13,180 passed and 2 failed (the two Ctrl-C tests of `tests/test_starbase_batch.py`, a known timing flake under load: they pass alone), both Snakemake dry runs, `snakefmt --check`, `npm --prefix web ci` and the web tests that read the docs (`frontendGuidelines` 567, `virulenceRender` and `resistanceRender` 26); unverified: `docs/features_and_rules.md`, which another agent writes in parallel, is linked from the README and the development guide and is a missing file on this branch alone, so `tests/test_docs_layout.py` fails here until that file is merged (it passes with the file present); the web app's *Open a results folder* feature is documented from the orchestrator's description and was not run).

The user's request (2026-11-07): "make a deep review and update of ... Readme.md. Readme.md must be clear and concise. Today is too big. ... Don't mention Cards/tasks numbers in these documents and pages."

## Outcome

`README.md` went from 2,245 lines (736 KB, 516 lines naming a card) to 116 lines: what FunSuite-BGC-NP is and never claims, the steps in one table, requirements, install, how to run it (web app including *Open a results folder*, command line, Snakemake), what you get, a documentation index, tests, and the licence. Everything else moved to focused documents under `docs/`, with every task-card, board-decision and card number removed from the moved text (the facts stay). Nine new documents:

| Old README section | Now in |
| --- | --- |
| Overview (releases, batch runs) | `README.md` (summary); `docs/development.md` (Releases, Batch runs) |
| Project Structure, AI Assistant Configuration | `docs/development.md` |
| Pipeline Architecture & Modular Tools, Tool integration status & references | `docs/tools.md` |
| Results Directory Hierarchy & Idempotent Reuse (layout 1, logs, step status, caching, relocation) | `docs/results.md` (layout 2 stays in `docs/results_layout.md`) |
| Installation: Quick Start, What `funsuite setup` does (plan, phase 1 environments, locked environments, phases 3 and 4), Licensed tools, Readiness gates, Optional dependency groups, Isolated Tool Environments, External Tool Bootstrapping | `docs/installation.md` |
| Installation: phase 2 (every asset `funsuite setup` downloads) and "Where the assets go" (the asset-root and variable tables) | `docs/setup_assets.md` |
| CLI Usage (Gene Prediction, BGC Mining, consolidation, data flow, running the consolidation alone, BGC Annotate, Chemical Structure, Chemical Classification, Bioactivity & Properties) | `docs/cli.md` |
| Client-Server Web Platform & REST API, results storage during `funsuite serve` | `docs/web_app.md` (also the new *Open a results folder* description and its security note) |
| Documentation & Specifications | the documentation index of `README.md` |
| Step 1, 3, 4 and 5 tool sections | `docs/tool_notes.md` |
| Snakemake Workflow, Centralized Configuration | `docs/snakemake.md` |
| Running Tests, CI, Local CI | `docs/development.md` |
| License | `README.md` (short); the AGPL network-use paragraph is in `docs/web_app.md` |

## What was dropped, and why

Text that no longer describes the code, or that told how something used to be, was dropped or rewritten from the code's current state:

- The Gene Prediction rows and CLI paragraphs were a build log ("being built", "so far only `geneml` has a runner", "the default strategy `combined` has none, so a run with it stops after the guard"). The default `combined` strategy is built; the pipeline table row and the two introductory paragraphs of the Gene Prediction section were rewritten from `funsuite gene-prediction --help` and the specification.
- The BGC Annotate row of the pipeline table ("Built so far: ... the others are cards ...") now lists the default annotators (`default_annotator_names()`), the opt-in `cupp` and the licensed tools.
- The host-context paragraph said the other annotators were "not built yet" and the usage-error paragraph named `--annotators p450` as unbuilt: every annotator of the vocabulary is built. Both were rewritten.
- The PARAS row said "standalone `funsuite paras` for now" and "opt-in": PARAS is on by default in Chemical Structure. DeepLoc's "standalone ... for now" and the taxonomy's "No step requires the taxonomy yet" were corrected the same way; `funsuite setup --tools` takes the step names `chemical_structure`, `chemical_classification` and `bioactivity_properties`, not the retired `structure`, `classify`, `bioactivity`.
- Sentences about what a card changed, with nothing left to do: the removal of `scripts/run_step1_etl.py`, of `interproscan.def` and the older container route, the "Snakemake preamble" `SyntaxError` of an early starfish run, the clones that "had no variable before", the earlier default of the BGC-MAC/BGC-MAP root, "before ... such a client held its server thread for ever", "an open rewrote `fungi_bgc_consolidated.json`", the names of web runs of the four-step layout, the dialog that "said RAIChU structures were synthesized for every job", the old tab labels in a keyboard-focus measurement, "Left for ..." and "the card that follows" remarks, and the paragraph saying that tool integrations of the README were "under remediation".
- A stray code fence at the end of the configuration example, and the duplicate headings that splitting the sections would have left.
- Not dropped, but kept as engineering reference in `docs/web_app.md` with their card numbers removed: the accessibility and rendering notes of the web app (focus rings, sizes of SVG text, export frames). `CLAUDE.md` holds the same notes for contributors.

## Other changes

- Tests that read `README.md` now read the document that holds the content: the asset-root and variable rows (`tests/test_tools.py`, `test_annevo_runner.py`, `test_evidence_sets.py`, `test_helixer_runner.py`, `test_interproscan_native.py`, `test_paras.py`, `test_setup_gene_prediction.py`, `test_setup_phibase.py`, `test_vipsania_runner.py`) read `docs/installation.md` and `docs/setup_assets.md`; the tool-status rows (`web/src/tests/virulenceRender.test.mjs`, `resistanceRender.test.mjs`) read `docs/tools.md`; `tests/test_report_names.py` and `tests/test_step_words.py` list the new locations of their kept lines; `web/src/tests/frontendGuidelines.test.mjs` also scans `docs/web_app.md` for the retired focus ring class.
- Messages that pointed to a README section point to the new document (`setup_envs.py`, `server/app.py`, `tool_assets.py`, `workflow/rules/common.smk`, `.github/workflows/ci.yml`, `docs/data_dictionary.md`, `docs/third_party_licenses.md`). `CLAUDE.md` says where the documents are and that the README and these documents name no card, board decision or card number.
- Left alone: `web/src/pages/AboutPipelinePage.tsx` has a comment that names the "Tool integration status & references" table of the README (the table is now in `docs/tools.md`); the web app was not to be edited in this task.
