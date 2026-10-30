# T589 · f-BGM "No BGC identified" is an empty result; its ESM-2 weights are fetched by setup; a Step 0 Starship with no BGC is one BGC

**Status:** done (branch `t589-fbgm-empty-and-whole-starship-bgc`, this commit; verified: the unit tier, ruff, snakefmt, `snakemake -n`, the web tests and build, mutants of the new Python rules and of `wholeSequence.ts`, f-BGM run for real on the user's `SSB000029.1` (copy) and on `uploads/SSB000004.1` through Step 0 (geneML) and `funsuite bgc-mining --from-gene-prediction`, the steps after BGC Mining run on the whole-sequence BGC of both, the web rendered in headless Chrome; unverified: BGC Annotate with every default annotator on the whole-sequence BGC (InterProScan alone took more than 35 minutes and the run was stopped), `funsuite setup --tools fbgm` downloading the weights, a web job started from the launcher)

**Feature:** BGC Mining · tool f-BGM + consolidation · Step 0 hand-off

Python + web contract + docs · effort M · depends on: T552 (the Step 0 hand-off), T431 (tool states), T452 (step status)

Board protocol as for every card: one task = one branch in its own worktree; never touch the main checkout, `results/`,
`third_party/`, `~/funsuite-demo/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a
missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; a FunSuite rule carries
`method: funsuite-heuristic:<name>`; every number or switch lives in `TOOL_DEFAULTS`; reports written before the card load unchanged.

## Why this card exists

The user ran a web job on `SSB000029.1` (a Starship sequence, 1,192,580 bp, 27 genes kept by Step 0's combined strategy) on
2026-10-30 and BGC Mining stopped:

> `[09:56:31] ERROR: Pipeline execution failed: f-BGM failed for SSB000029.1: f-bgm.py printed 'Exception: No BGC identified. Please try to adjust the prediction score threshold for more possible results.'. f-bgm.py catches its own errors and exits 0, so the run in .../results/SSB000029.1/fbgm/prediction_result/1793353985 is incomplete; see .../results/SSB000029.1/logs/run-20261030T094216Z-44016/bgc_mining/tool_02_fbgm_ssb000029_1.log.`

and, in the same message:

> "For Starships that run step 0, even if no BGC can be predicted for the starship, the downstream analysis must run normally considering the whole sequence as a BGC."

## Evidence

- **f-BGM's own source at the pinned commit** `1d5430b` (`third_party/fbgm/source/src/model/fbgm/bgc_prediction.py:216-219`):
  after the prediction table is built, `if n_putative_BGC==0: raise Exception("No BGC identified. Please try to adjust the
  prediction score threshold for more possible results.")`. `f-bgm.py:409-410` catches every exception and prints `Exception:
  <message>`, exiting 0. So that line is how upstream says "I ran and found nothing at this threshold"; it is the only
  place the message exists, and no `putative_BGC.csv` is written. FunSuite's wrapper treated every printed `Exception:` as a failure.
- **antiSMASH on the same sample** found 0 regions (`antismash/SSB000029.1.json`: `areas` empty), so the consolidation had no
  prediction at all.
- **The same log** shows f-BGM downloading `https://dl.fbaipublicfiles.com/fair-esm/models/esm2_t30_150M_UR50D.pt` into
  `~/.cache/torch/hub/checkpoints/` during the run (194 s of the 210 s step). Upstream builds `ESMModel` with
  `eval("esm.pretrained." + pretrained_model_name + "()")` (`src/model/fbgm/model.py:260`), the name coming from the Figshare
  file `model/f-BGM/esm_config.json` (`esm2_t30_150M_UR50D`); fair-esm 2.0.0 then reads that checkpoint and its
  `-contact-regression.pt` from the torch hub cache and downloads whichever is missing. Nothing in FunSuite named the file, so it
  was neither installed by `funsuite setup` nor checked by the pre-flight. A grep of the clone for `http`, `urllib`, `socket`,
  `requests`, `hub.`, `download`, `from_pretrained` finds no other network access: that is the only one.
- **Measured** (2026-10-30): the server's `Content-Length` of the checkpoint is 592,774,773 bytes and a second download gave the same
  sha256 `881c7176...2c62`; the regression head is 3,431 bytes, md5 `539e6b14ee5fdb80db9501df9878649f` equals the server's ETag,
  sha256 `6a604b96...38a7`.

## Task

**A. f-BGM: "No BGC identified" is `ran_empty`.** `fbgm.py` recognises exactly that message (`FBGM_NO_BGC_MESSAGE`, quoted from the
source above) printed as `Exception: <message>` and then records the answer instead of raising: `fbgm_manifest.json` gets
`result: "no_bgc_identified"`, `putative_bgc_count: 0`, `upstream_message`, `run_dir`; no CSV is invented. The reader of that record is
one function in `consolidation/parsers/fbgm.py`, used by the wrapper's idempotency check (`is_fbgm_complete`: a re-run reuses the
answer) and by `FBGMParser`, which returns no BGC and says why in `run_notes()` (so `metadata.tool_runs["f-BGM"]` is
`predictions: 0` with the message: the web's `ran_empty`, never `failed`). The record counts only for the newest run directory it names.
Any other printed exception, the same message abbreviated or changed, a run with no CSV and no such record, stays a failure.

**B. f-BGM's ESM-2 150M weights.** `funsuite setup --tools fbgm` fetches the two files into the torch hub cache, each pinned by size and
sha256 (`FBGM_ESM_FILES`, the pattern of MASPR and DeepLoc 2.1); `fbgm_asset_problems` gets an `esm2_150M` key (sizes in the pre-flight,
sha256 in setup's deep check, and it checks that the installed `esm_config.json` still names that model); `run_fbgm` refuses to start
when they are missing, naming `funsuite setup --tools fbgm`; and the run sets `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE` and puts no
network between f-BGM and the cache: a missing file is a pre-flight failure, never a download.

**C. A Step 0 Starship with no BGC is analysed as one BGC.** When the input came from Step 0 (`metadata.input_from_step ==
"gene_prediction"`, T552) and the consolidation of the sample finds no BGC from any tool, it makes one consensus BGC
`BGC_001_<scaffold>` (rule `funsuite-heuristic:whole-starship-bgc`, switch `TOOL_DEFAULTS["whole_starship_bgc"]["enabled"]`, default on,
a `FIXED_SECTIONS` constant) spanning the whole record (1 to its length) with every gene of Step 0, class `Other`, tier `Low` and a new
record `ConsolidatedBGC.whole_sequence` (`WholeSequenceBgc`: method, rule version, reason, the detectors asked and that none called it,
gene count) that says no detector called it. It has no tool prediction, no detector support and so no core (the core-extent rule needs a
detector: the core says why it is empty). The report records the rule in `metadata.whole_starship_bgc` whether or not it applied. Without
Step 0 nothing changes. The downstream steps run on it as on any BGC; the web shows it as "Whole sequence, no detector called it", through
one reader (`utils/wholeSequence.ts`), never as a detected BGC.

Data contract in its three places: `consolidation/models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md`, with
`dataIngestion.test.mjs`. Docs: `docs/bgc_mining.md`, `docs/gene_prediction.md`, `CLAUDE.md` where it names f-BGM and the hand-off.

## Verify

- Unit tests of A, B, C and the web reader, with mutants of each rule.
- A real f-BGM run on the user's `SSB000029.1` (copied to scratch) with the cached weights, then the consolidation from Step 0's output and
  the downstream steps on the whole-sequence BGC; one of `uploads/SSB00000{2,4}.1`.
- `ruff`, the unit tier, `snakefmt`, `snakemake -n`, `npm --prefix web test` and `run build`.

## Outcome

**A.** `fbgm.run_fbgm` treats f-bgm.py's own "No BGC identified. ..." (every printed `Exception:` line must be exactly `FBGM_NO_BGC_MESSAGE`) as an empty answer: `fbgm_manifest.json` records `result: "no_bgc_identified"`, `putative_bgc_count: 0`, the message and the run it ends; `fbgm_no_bgc_record` (parsers/fbgm.py) is the one reader (a record counts only for the newest run directory it names), used by `is_fbgm_complete` (a re-run reuses the answer) and by `FBGMParser` (no BGC, and `run_notes()` carry the message: `metadata.tool_runs["f-BGM"]` is `predictions: 0`, the web's "Ran, called nothing", BGC Mining's status "answered"). Any other message, the sentence abbreviated or extended, or a second different exception, still raises `f-BGM failed`.

**B.** `funsuite setup --tools fbgm` fetches `esm2_t30_150M_UR50D.pt` (592,774,773 bytes) and its `-contact-regression.pt` (3,431 bytes) into torch's hub cache, each pinned by size and sha256 (`FBGM_ESM_FILES`; the checkpoint's sha256 reproduced on a second download); `fbgm_asset_problems` has the key `esm2_150M` (sizes in the pre-flight and `check_tool_health`, sha256 in the install; it also refuses a Figshare `esm_config.json` that names another model, which fair-esm would download), and `run_fbgm` stops before running without them, naming `funsuite setup --tools fbgm`. On the author's host the deep check passes against the files the user's run had downloaded. The rest of the clone has no network access (grep of the pinned source).

**C.** `consolidation/whole_sequence.py` and `ConsensusMerger.whole_sequence_bgcs` (rule version 1, `funsuite-heuristic:whole-starship-bgc`, `TOOL_DEFAULTS["whole_starship_bgc"]["enabled"]` default on, a `FIXED_SECTIONS` constant). Applied only for a Step 0 input with no BGC from any tool, one record of known length and at least one gene: `BGC_001_<scaffold>` spans 1 to the length with every gene, class `Other`, tier `Low`, no tool prediction, no detector support, an empty core with its reason, `whole_sequence` (`WholeSequenceBgc`), and `metadata.whole_starship_bgc` records the rule (applied or not, and why). The MIBiG search and BiG-SCAPE do not see it (their records say so). Contract in `models.py`, `bgc.ts`, data dictionary §1.M and §2.I, `dataIngestion.test.mjs`. Web: `utils/wholeSequence.ts` is the one reader; the page note, the Explorer and dashboard badge in place of the tier, the dashboard tile, the track's export subtitle and the zero-BGC line (`frontendGuidelines.test.mjs`, `wholeSequence.test.mjs` over the real SSB000029.1 record, 22 tests with 19 mutants).

**Real runs** (scratch copies; nothing written into `results/` or `uploads/`): the user's `SSB000029.1` (77,903 bp, 27 genes): f-BGM re-run with the new wrapper (no download: 34 s of embeddings), the consolidation from Step 0's output gives `BGC_001_SSB000029.1`, and BGC Annotate (antismash_harvest, context_ingest, reference_homology, merops, tcdb, kofamscan: 27 genes, E3 9, E5 18, one tailoring gene), Chemical Structure (route `SKIP`: no scaffold-forming core), Chemical Classification and Bioactivity & Properties all complete. `uploads/SSB000004.1` (19,953 bp): Step 0 with geneML kept 7 genes, `funsuite bgc-mining --from-gene-prediction --tools antismash,fbgm` ran antiSMASH (0 regions) and f-BGM ("identified no BGC ... not a failure") and the consolidation made the whole-sequence BGC; the five steps then ran and the web showed it (dashboard, Explorer, BGC page; light and dark, 1280 and 390 px, 0 console errors, no sideways scroll).

**Not done, noticed:** a whole-sequence BGC has no core, so Chemical Structure's default `--gene-scope core` reads no gene and routes it `SKIP` (the truth: no detector nominated a core enzyme); if the user wants the whole sequence read as the core, that is a decision for the core-extent rule (card to be opened on request). The MIBiG search is not run on the whole sequence (it reads predictions). The step status of BGC Mining does not mention the rule (the BGC and the report's record do).
