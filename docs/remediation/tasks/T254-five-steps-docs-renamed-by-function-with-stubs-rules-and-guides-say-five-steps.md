# T254 · Five steps: docs renamed by function with stubs; rules and guides say five steps

**Status:** done (t254-five-steps-docs-renamed-by-function, <this commit>; the seven step docs renamed by function with one-line stubs at the old paths, every reader and link moved to the new paths, the guides, rules and skill say five steps by name; verified by pytest unit+heuristic 3975 passed, the new tests/test_docs_layout.py (20 tests, 8 mutants caught), ruff 0, snakefmt clean, snakemake -n 12 jobs, npm test 989 pass / 0 fail / 18 skipped (the base's local-results skips), npm build; no render: web sources changed in comments only; T300's code-output quotes left)

**Feature:** Five steps

Five steps, phase 1 · effort M · depends on: T253 · spec: `docs/pipeline_five_steps.md` (written by T249)

**Order.** Last card of the renumbering train.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **37 (D8)** the annotation card pack v1.4.1 is superseded by board cards T249–T291; its rules live on only where a card restates them.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`AGENTS.md` mandates swappable strategies for "Steps 1–4"; `CLAUDE.md` (139 KB) and `README.md` (367 KB) describe four steps; `docs/step_01_bgc_mining.md`, `docs/step_02_structure_prediction.md`, `docs/step_02_structure_routing*.md` (3), `docs/step_03_chemical_classification.md`, `docs/step_04_bioactivity_and_properties.md` are cited by about 240 historical task cards, which are never edited again.

## Task card

**T254 · Rename the step docs by function, leave stubs, and update the rule files and guides** — M · spec `docs/pipeline_five_steps.md` (written by T249) —

Files: `git mv` of the seven `docs/step_0N_*.md` to function names (`docs/bgc_mining.md`, `docs/chemical_structure.md`, `docs/chemical_structure_routing.md`, `docs/chemical_structure_routing_impact.md`, `docs/chemical_structure_routing_mapping.md`, `docs/chemical_classification.md`, `docs/bioactivity_properties.md`; T262 writes `docs/bgc_annotate.md`) with a one-line stub left at each old path; `AGENTS.md` (Strategy rule: Steps 1–5), `CLAUDE.md` (architecture, layout, outputs), `README.md` (pipeline overview, outputs, commands), `config/README.md`, `docs/data_dictionary.md` (section titles only).

Do:
0. Check T253 merged into the train branch.
1. Rename, stub, then update headings so each doc says its step number once, in its title (orchestration).
2. Update the guides to five steps and the new names; do not rewrite history cards.
3. A test (or the existing doc-row test of `CLAUDE.md`/`README.md`) pins that every stub points to an existing file.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
git grep -n -E "Steps 1.4|Step [1-4]\b" -- AGENTS.md CLAUDE.md README.md config/README.md | wc -l   # only intended mentions remain
```

Done when: every guide describes five steps with function-named files, every old docs path resolves through a stub, and the standard gates pass.

Commit: `docs(pipeline): describe five steps and name the step docs by function`

## Outcome

Run on 2026-10-19 on `t254-five-steps-docs-renamed-by-function` (base `t253-five-steps-web-stages-and-labels-from-one-catalogue`
`cdc692c`). Step 0: T253 is the base of the branch (`git merge-base --is-ancestor`), with T252, T251 and T250 below it.

**Rename and stubs (§3.9).** `git mv` of the seven docs to `docs/bgc_mining.md`, `chemical_structure.md`,
`chemical_structure_routing.md`, `chemical_structure_routing_impact.md`, `chemical_structure_routing_mapping.md`,
`chemical_classification.md` and `bioactivity_properties.md`; each old path holds one line, ``Moved: this guide is now
[`docs/<new>`](<new>) (T254, decision 30: the step docs are named by function).``. The titles are `# Step N — <title>`
(`# Step 3 — Chemical Structure`; the routing documents add `: structure routing design` ...; `docs/bgc_annotate.md`'s title
became `# Step 2 — BGC Annotate: specification`, the rest of it untouched: it was written in the five-step numbering and
approved as written).

**Readers.** One pass over every tracked file but `docs/remediation/`, the spec's rename table and the rule envs replaced the
old docs file names (159 occurrences in 45 files): the pytest readers of the guide (`test_paras.py`,
`test_chemical_structure_iterative_pks.py`, `test_chemical_structure.py`, `test_routing_mapping.py` through
`routing_mapping.MAPPING_SOURCE`), the web tests that quote it (`frontendGuidelines.test.mjs`, `structureRoute.test.mjs`,
`firstDrawableCall.test.mjs`), the code comments of `src/` and `web/src/` (comments only), the docs' own links.
`MAPPING_SOURCE` is also the `routing.mapping_source` a Chemical Structure report records: it now names
`docs/chemical_structure_routing_mapping.md` (data dictionary §7.R says so). Not changed, on purpose: the comments of
`workflow/envs/npclassifier.yaml` and `workflow/envs/paras.yaml` that cite an old path (a comment-only edit of a rule env
renames the env Snakemake builds and forces every host to rerun `funsuite setup`; the stubs keep them resolving, and the new
test lists the two); the run-log paths of `tests/fixtures/starfish/*.json` and the T252 scan's example (log directories, not
docs).

**Prose, one pass.** Every "Step N" of the guides, `README.md`, `CLAUDE.md`, `config/README.md`, the data dictionary, the DMP,
`third_party_licenses.md`, the fixture READMEs, the skill and the comments of `config/config.yaml`, `environment.yml` and
`pyproject.toml` was listed with its context (987 mentions) and rewritten from the **old** number to the step's name in one
pass (825 by the mapping, about 60 by hand, the rest kept): 918 step-number tokens in those files on the base, 73 now. The
lines that T249-T253 had written in the five-step numbering (found with `git blame` against the stack's commits) were read
one by one; the kept ones are the new-numbered titles and badges (the README's pipeline table, docs list and section titles,
`config/config.yaml`'s section headings, the interface labels "Step 3: Chemical Structure" ...), quotes of an older interface
measured by an earlier card (T180's `Step 3: Chemotaxonomy`), the external draft's words in the routing errata (E1, E4, E16,
now annotated with the five-step numbers; the errata's statement "there is no five-step layout" is dated 2026-10-08), the
upstream tools' own "steps" (Fungal_ICSBGCs, `cassis.pl`), and the literal quotes of what the code still prints:
`Step 2 Complete: ...`, `Step 3 Complete`, `Step 4 Complete` and the warning `... the Step 2 tab shows it as text`
(`cli.py`, `chemical_structure.py`; T300 rewrites those strings, and their quotes in `docs/chemical_structure.md`,
`chemical_classification.md` and `bioactivity_properties.md` move with them). `AGENTS.md`: only the Strategy rule changed
(Steps 1–5). Quotes that T253 had changed in the interface or the job texts now match the code: "Class only: the Chemical
Structure step did not predict a structure for this cluster.", "Reason recorded by the Chemical Structure step: ...",
"No Chemical Structure record", "The steps of this job ran, but their results did not all reach the dataset ...: Chemical
Classification report ...", "All Steps of This Job Completed Successfully!". The header comment of
`workflow/envs/admet_ai.yaml` is quoted as it really reads ("Step 4 (`funsuite bioactivity`) ...", which T251 had misquoted),
with the reason it is not edited.

**Five steps in the guides.** `CLAUDE.md`: a paragraph that states the five steps, their order (BGC Annotate and Chemical
Structure side by side once BGC Annotate exists), that BGC Annotate is specified and not built (T263-T282) and that a number
appears only in a badge, the stage order and a docs title; a "Docs" bullet in *Layout* naming the guides, the stubs and the
test; the rule names of *Environment specs* (`bioactivity_properties`, `chemical_structure`). `README.md`: the pipeline table
has five rows (BGC Annotate "planned", no tool, no command yet), the docs tree and the docs list name the five guides, the
routing documents, `pipeline_five_steps.md` and the stubs, and stale names found on the way were fixed (`funsuite
chemical-structure|classify|bioactivity` → the new commands, the Discovery funnel's `#/step2` → `#/chemical-structure`, "All 4
Pipeline Steps ..." → the page's current title, "a web job's 4-step pipeline" → the steps a web job runs). The skill lists the
five steps' strategies (BGC Annotate: none until T265). The DMP describes the five steps. `config/README.md`: the two tool-list
entries `structure` / `bioactivity` named as the `chemical_structure` / `bioactivity_properties` rules. Duplicates the mapping
made ("Chemical Structure structure predictions" ...) were rewritten, and the two ASCII boxes whose class names T251 had
shortened were re-centred. `docs/pipeline_five_steps.md` §3.9 has a *Done by T254* paragraph.

**Anchors.** The headings that named a step by number now name it by function (the four section titles of the data dictionary,
`## 7. Chemical Structure Entities` ...); a script compared every heading's slug before and after: 31 anchors changed and two
links used them (both in the data dictionary, moved). Every relative link of the docs to a `.md` file and every `#anchor` of
those links was then checked against its target (184 links, 0 broken).

**Test.** `tests/test_docs_layout.py` (new, 20 tests): the table equals §3.9 of the spec; each old path is one line linking its
guide and nothing else; each guide's title is `# <step_badge> — <step_title>` from `pipeline_steps` (every step has a guide);
no tracked file of `src`, `tests`, `web/src`, `workflow`, `config`, `.tests` names an old docs file (the two rule envs listed,
and the list fails when one no longer needs it); no doc links to a stub and every docs link to a `.md` file resolves; the
pattern's own oracles. Eight mutants (a test reader and a web test reader back on an old path, a two-line stub, a stub to the
wrong guide, an old title, a README link to a stub, a broken link, a changed spec row) are each caught.

**Verified.** `python -m pytest -m "not integration" -q`: 3975 passed, 64 deselected (base suite plus the 20 new tests).
`ruff check src workflow tests`: 0. `uvx snakefmt==2.0.3 --check workflow Snakefile`: 7 files unchanged. `snakemake -n
--configfile .tests/integration/config/config.yaml`: 12 jobs, nothing to fix. `npm --prefix web test`: 1007 tests, 989 pass, 0
fail, 18 skipped (the tests that need a local results tree, as on the base). `npm --prefix web run build`: built. The card's
grep `git grep -n -E "Steps 1.4|Step [1-4]\b" -- AGENTS.md CLAUDE.md README.md config/README.md | wc -l` prints 0 on macOS
(`\b` is not a word boundary in git's ERE there, spec §2); with `-P` it is 27 (156 on the base), all intended: the
new-numbered titles and badges, the interface labels, T180's measured labels and `CLAUDE.md`'s sentence that "Step 2" is BGC
Annotate.

**Not verified.** No render: the web sources changed in comments only (the card asks for none then). How GitHub renders the
anchors of the new headings: they were computed with GitHub's slug rule, not seen on github.com. History of a moved guide: the old
path still exists (the stub), so a plain `git diff -M` shows a new file and a rewritten stub; `git diff -B -M` pairs each
guide with its old path (checked on the staged commit), `git log --follow` with `-B` was not tried.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
