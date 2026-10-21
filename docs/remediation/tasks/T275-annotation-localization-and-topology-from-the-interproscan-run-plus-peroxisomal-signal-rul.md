# T275 · Annotation: localization and topology from the InterProScan run plus peroxisomal-signal rules

**Status:** done (t275-annotation-localization-and-topology, <this commit>; the default annotator `localization` built and wired on the CLI, Snakemake and web paths; verified by 36 new tests (14 of 14 mutants caught), the full unit suite (4,444 passed), ruff, snakefmt, `snakemake -n`, the web gates, and live `funsuite bgc-annotate` runs on Af293 chromosome 6 (177 BGC genes) with the user's DeepLoc 2.1, without it, and on a real `--skip-deep-learning` run; not verified: a live Snakemake job and a live web job of the step, Phobius on real output (not installed), and a source for the PTS1 Met / PTS2 Phe extensions, card T330)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T268 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T268.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **32 (D3)** InterProScan 6 runs **once** per genome, genome-wide, at the start of Step 1, with every member the release offers (FunFam, PANTHER and the licensed SignalP 6, DeepTMHMM and Phobius included); SMIPS reads it and Step 2 ingests it; a container engine and the licences become required.
- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.
- **Answer of 2026-10-19, later in the evening (decision 40).** Localization evidence comes from the genome-wide InterProScan run (SignalP 6 when installed, DeepTMHMM2 by default) and from **DeepLoc 2.1** (Fast model), which T293 installs from the user's licensed copy with a standalone `funsuite deeploc2` command: this card runs it on the BGC genes in Step 2 when it is installed (wired in the CLI, Snakemake and the web runner), reports "not installed" otherwise, and records its 10 localization and 4 membrane-type probabilities as `subcellular_location` / membrane-type hints (never a role, spec §5). Step 2 below ("TMbed or DTU standalones are later cards") no longer applies to DeepLoc 2.1.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Fungal SM steps happen in the ER, peroxisomes, vesicles and vacuoles. Decision 34 removes `secreted`/`membrane` read from input files. The genome-wide InterProScan run (T256) includes the licensed sequence-feature members (SignalP 6, DeepTMHMM, Phobius) by default (decision 32 as amended); TargetP 2 and DeepLoc are not InterProScan members and stay opt-in standalones.

## Task card

**T275 · Ingest signal peptides and TM topology from the InterProScan run; add PTS1/PTS2 rules** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/localization.py` (new), `src/funsuite_bgc_np/annotation_vocab.yaml`, `config/config.yaml`, `tests/test_annotation_localization.py`, `docs/bgc_annotate.md` (§ localization, rule citations).

Do:
0. Ingest SignalP/DeepTMHMM/Phobius rows from the T256 run when present (`source: interproscan6`); never run them again.
1. PTS1 = C-terminal tripeptide `[SAC][KRH][LM]$`; PTS2 = `[RK][LVI].{5}[HQ][LAF]` in the first 30 residues; `method: funsuite-heuristic:pts1` / `pts2`; level E4; cite the sources in the spec.
2. If no licensed member is installed, say so in the report; TMbed or DTU standalones are later cards (decision 15: opt-in).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_localization.py -q
```

Done when: localization rows come from the one InterProScan run and labelled rules, never from input files.

Commit: `feat(annotation): add localization and topology from InterProScan and peroxisomal-signal rules`

## Outcome

**Built** (`src/funsuite_bgc_np/bgc_annotate/localization.py`, spec `docs/bgc_annotate.md` §14): the default annotator
`localization`, which reads `interproscan` like T268 (`reads_bgc_mining_tools`, parse-time check, rule input, web
`--annotators` only with InterProScan) and has three sources:

- the genome-wide InterProScan run's SignalP 6 (when the user's licensed copy is installed), DeepTMHMM2 and Phobius (when
  installed) matches, streamed with `RunJsonStream`, never re-run: one `signal_peptide` or `tm_topology` row per location,
  `feature_id` `<tool>:<accession>`, the member's own `tool`, release and `method` (`upstream:deeptmhmm2@0.1.0`), E3,
  SignalP's probability as `score`; the accession tables come from InterProScan 6.0.3.0's own parsers
  (`modules/{signalp,deeptmhmm2,phobius}/main.nf`, read in the installed release); DeepTMHMM2's `TRANSIT_PEPTIDE` is a
  `tm_topology` row (its README names no organelle);
- the PTS1 / PTS2 rules (`funsuite-heuristic:pts1` / `pts2`, E4), with `classical_consensus` per row;
- DeepLoc 2.1 (Fast) when installed, through T293's `DeepLoc2Driver` (one process per runner chunk of 500 proteins, the
  step's time limit, upstream's table kept in `raw/localization/<chunk>/`): one `subcellular_location` row per localization
  (`DeepLoc:<label>`) and per membrane type (`DeepLoc:membrane_type:<label>`) upstream called, with its probability, E4;
  every probability and the sorting signals in the qualifiers; a `Plastid` call E5 and marked not applicable on fungi,
  chloroplast and thylakoid transit-peptide signals listed as such. Not installed: "not installed (licensed, optional)" in
  the pre-flight (CLI and web log) and the tool run, no row.

**Decisions taken here, by the spec.** (1) TMbed, a member of the run that spec §4.1 does not name, gives no row (counted
in both annotators' summaries); card T329 asks the user. (2) The runner gained one tool run per tool for an annotator that
runs several (`AnnotatorDescription.tool_runs`, as data dictionary §8.F and T263's test anticipated; `not_requested` with
the reason for a member the run left out or a licensed tool not installed) and `Annotator.finish` (the summary made once
every row, cached or new, is known); an annotator's licensed tool is `optional_licensed_tools` (verified by the pre-flight
only when installed). (3) The rows of an InterProScan member name the member as `tool` (not InterProScan) so that each
tool run counts its own proteins; their qualifiers say `source: interproscan6`. (4) DeepLoc's hint level E4, its signals
in the qualifiers (they carry no probability), and its membrane types as `subcellular_location` rows: no new feature type,
so no contract change (the four types exist since T263). (5) `bgc_annotate.mem_mb` 8000 → 12000 (DeepLoc's driver peaked
at 6.3-10.6 GB here).

**The PTS citations, read** (spec §9 updated): Gould et al. 1989 (scanned PDF of PMC2115556, read) state the PTS1
consensus Ser/Ala/Cys, Lys/His/Arg, **Leu**; Met was not tested, and T275 found no source for it. Swinkels et al. 1991's
full text was not reachable (abstract only, no consensus); Kunze et al. 2011 (PMC3247985) give the canonical PTS2
`(R/K)(L/V/I)X5(Q/H)(L/A)` (citing Glover et al. 1994) and Petriv et al. 2004's wider consensus ending `(L/A/F)`; the exact
`[RK]-[LVI]-x5-[HQ][LAF]` is Kechasov et al. 2020's screen motif. The card's patterns are kept; card T330 asks whether to
keep, cite or restrict the extensions.

**Fixture.** `tests/fixtures/annotation/localization/`: T269's real genome-wide run trimmed to seven BGC genes and to
DeepTMHMM2's and TMbed's matches (`trim_localization_run.py`, byte-reproducible). SignalP 6's predictions are not
committed (decision 40, as T268), nor any DeepLoc output: DeepLoc 2.1's licence (`deeploc-2.1_license.txt`, read) forbids
redistribution and publishing benchmark results and says nothing explicit about predictions, so the tests' SignalP,
Phobius and DeepLoc answers are synthetic and say so.

**Measured** (spec §14.7; T269's tree of Af293 chromosome 6, 177 BGC genes, four annotators, 8 CPUs): 1,000 localization
rows on all 177 genes (538 `tm_topology`, 416 `subcellular_location`, 43 `signal_peptide`, 3 `peroxisomal_signal`;
SignalP 21 proteins, DeepTMHMM2 66, DeepLoc 177, rules 3; TMbed's 243 locations on 56 proteins counted, no row); 332 s,
325 s of it DeepLoc's one driver process (177 proteins), maximum resident set 6.3 GB (runner 0.8 GB); DeepLoc's answers
equal `funsuite deeploc2`'s on the same proteins; a re-run read the cache and wrote the same bytes in 5.3 s; the other
three annotators' tables are byte-identical to T269's. On T256's real 37-protein gliotoxin runs: 72 s each, DeepLoc peak
9.8 / 10.6 GB; the `--skip-deep-learning` run gives no SignalP or DeepTMHMM2 row (both `not_requested` with the record's
reason) and DeepLoc rows byte-identical to the full run's; with DeepLoc not installed the rows are the full run's minus
DeepLoc's. No Plastid call occurred on these genes (AFUA_6G12670, where T293 saw one, is no BGC gene).

**Not verified.** A live Snakemake job of the `bgc_annotate` rule (`snakemake -n` only) and a live web job (unit tests of
the pre-flight log and the card line); Phobius on real output (not installed on this host, card T306): its table is
InterProScan's parser's, tested on synthetic matches; the decision that DeepLoc reruns whenever the InterProScan JSON
changes (one cache key per annotator).

**New cards.** T329 (decision: TMbed rows or TMbed out of the default set) and T330 (decision: the PTS extensions).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
