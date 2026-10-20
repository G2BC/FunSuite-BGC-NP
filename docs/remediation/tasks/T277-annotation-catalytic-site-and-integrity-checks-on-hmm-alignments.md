# T277 · Annotation: catalytic-site and integrity checks on HMM alignments

**Status:** done (t277-annotation-catalytic-integrity, <this commit>; 12 cited rules on 22 Pfam 38.2 models, every one of the 43 references competent and every essential-residue mutant degraded (unit tests and the build), 123 card tests incl. the integration test against the real InterProScan install, 15/15 mutants caught; live on T316's NC_007199.1 tree with InterProScan replayed: 32 domains on 30 genes, 26 competent, 5 truncated_model, 1 degraded, fresh and cached runs byte-identical; web text rendered at 1280/390 light/dark; not verified: the rules on a second genome, the threshold (T282), the extent reading awaits the user (T335))

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T268 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T268.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Homology and EC predictors can keep assigning the original function to enzymes whose catalytic residues are destroyed (the card pack cites a 2026 active-site-disruption benchmark, EnzymARC on bioRxiv, for DIAMOND and CLEAN; *unverified*: read the preprint before quoting it in the spec). Integrity separates a family label from a working enzyme and flags non-catalytic partners (e.g. the viriditoxin dirigent-like α/β-hydrolase VdtD lacks its catalytic serine). antiSMASH `--asf` already checks NRPS/PKS active sites (harvested by T267); this card does not duplicate them.

## Task card

**T277 · Check essential residues on Pfam/HMM alignments and label integrity** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/catalytic.py` (new; pyhmmer), `src/funsuite_bgc_np/resources/catalytic_rules.yaml` (new), `setup_tools.py` (Pfam-A HMMs of the release in the InterProScan run, Pfam 38.2 today; reuse an installed copy through `tool_asset_root` if one exists), `tests/test_annotation_catalytic.py`, `docs/bgc_annotate.md` (§ integrity).

Do:
0. Rules with family, model, essential and supporting positions, citation, status draft|active. Positions come from aligning the literature reference to the model; a rule is active only after a test shows the reference passes and a point-mutated copy fails.
1. Initial rules: P450 (PF00067) heme Cys; α/β-hydrolases (PF00561, PF07859, PF12697) Ser-His-Asp; SDR (PF00106, PF13561) YxxxK; FAD monooxygenase (PF01494) GxGxxG; BVMO (PF00743); class I terpene synthase DDxxD and NSE/DTE; DUF3328 (PF11807) HxxHC; ABC NBD (PF00005) Walker A/B; Zn2Cys6 (PF00172) six Cys; S8/S9 triads; PLP Schiff-base Lys.
2. `integrity_status`: competent | degraded | truncated_model (< 70 % model coverage) | not_assessed | not_applicable; `degraded` is not "nonfunctional". Level E3.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_catalytic.py -q
```

Done when: every active rule passes on its reference and fails on a mutated copy, integrity labels follow the spec, and no NRPS/PKS check duplicates antiSMASH.

Commit: `feat(annotation): check catalytic residues and label enzyme integrity`

## Outcome

Built on `t329-tmbed-or-deeptmhmm2-by-measurement` (79d4dfb), 2026-10-20.

**What was built.** The default annotator `catalytic_integrity` (`src/funsuite_bgc_np/bgc_annotate/catalytic.py`, spec
§16) reads the Pfam matches of `interproscan_ingest`'s run of the BGC proteins (`reads_runs` `interproscan`, decision 41),
groups each model's locations into domains (split hits chained, a restart is another copy), aligns each domain's stretch
to the pinned Pfam 38.2 model with HMMER's `hmmalign` (pyhmmer 0.12.3, in process; alignments kept in
`raw/catalytic_integrity/<chunk>/alignments.sto`) and reads each rule site on its match state. Labels per domain:
`truncated_model` / `degraded` / `competent` / `not_assessed` (§4.4); rows `catalytic_site` (one per site found, with
HMMER's posterior probability and the PIRSR/CDD/SFLD sites InterProScan wrote at the same residue) and `integrity_status`
(`<Pfam>:<label>`), `funsuite-heuristic`, E3. The rules (`resources/catalytic_rules.yaml`) are written by
`resources/build_catalytic_rules.py` from a cited curation: 12 rules (the card's list: P450 heme Cys; alpha/beta-hydrolase
nucleophile and His, acid supporting; SDR Tyr and Lys of YxxxK; class A FAD monooxygenase GxGxxG and DG; BVMO/FMO
FxGxxxH His; class I terpene synthase DDxx(D/E) and NSE/DTE; DUF3328 HxxHC x2; ABC Walker A Lys and the catalytic Glu next
to Walker B; Zn2Cys6 six Cys; S8 and S9 triads; PLP Schiff-base Lys on 7 models), 22 models, 43 pinned references, every
residue cited by M-CSA entry, UniProtKB feature (evidence code checked at the cited position by the build) or PubMed id
(title resolved, words quoted), and five items left out and listed. The match states come from aligning each reference;
the build is byte-reproducible. Setup tool `catalytic_integrity` (`src/funsuite_bgc_np/catalytic_rules.py`, requires
`interproscan`) copies the 22 models from the install's `data/pfam/38.2/pfam_a.hmm` into
`third_party/catalytic_integrity` (`FUNSUITE_CATALYTIC_INTEGRITY_DIR`), refusing any whose version, checksum or sha256 is
not pinned; nothing downloads. Wired: registry and default list, `common.smk` (lists, `READS_RUNS`, parse-time refusal
without `interproscan_ingest`), Snakefile comment, both configs, CLI help, web job record and threshold
(`TOOL_DEFAULTS["bgc_annotate"]["integrity_min_model_coverage"]` 0.70), launcher and About texts.

**The EnzymARC preprint** the card cited is read (abstract, Europe PMC PPR1303247; bioRxiv 2026,
doi:10.64898/2026.08.21.746242) and quoted in spec §9.

**Measured** (spec §16.8; T316's tree of NC_007199.1, 177 BGC proteins, InterProScan replayed from T316's chunk as
T325's agent did): 32 domains on 30 genes, 125 rows (93 sites, 32 labels): 26 competent, 5 truncated_model (two P450s
aligned from state 175/188, a 41 % alpha/beta-hydrolase domain, a 42 % terpene-synthase domain, a FAD monooxygenase whose
GxGxxG lies before its alignment), **1 degraded: AFUA_6G13970, a class A FAD monooxygenase with `GGSIAG` (Ser for the
second Gly)**. 62 of 93 site rows carry a PIRSR/CDD/SFLD site at the same residue (every PLP lysine). The annotator took
0.08 s to read the run and 0.03 s to align; the step 5.5 s at 0.25 GB; a cached re-run aligned nothing and wrote the same
bytes; a run of the full default list (six annotators) took 4.6 s and wrote the same catalytic table.

**Findings and choices.** (1) Pfam's FMO-like model is covered to 41 % by every FMO and BVMO, so coverage is measured on
the model's extent (the states the references align to); card **T335** asks the user to confirm (one label of 32 depends
on it). (2) An essential site past the aligned span is `deleted` when the protein had the residues to hold it (a mutated
His at the model's last states otherwise read as a truncation), `not_covered` (truncation) when the protein ends first.
(3) Known exceptions are measured and listed in the rules (P450cam 48 % of PF00067, FabI's Tyr-X6-Lys, sedolisins, GABA
aminotransferase's Lys in an insertion, kynureninase). (4) antiSMASH `--asf` also checks P450 cysteines: a declared
overlap added to §7 ("inconclusive" for AFUA_6G08460, where this rule finds the cysteine). No rule covers an NRPS or PKS
domain (a test). New card **T334**: the left-out items and the families the BGCs hold without a rule.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
