# T264 · BGC Annotate: gold set and test fixtures

**Status:** done (gold-label review answered 2026-10-21, decision 42: extension tier kept, no expected role for the negative controls, the two §4.3 mappings approved, the review notes and the labels without evidence accepted as they are for now, a second source (T324) as future work; t264-bgc-annotate-gold-set-and-fixtures, b9c829f; the gold set, leakage list and tiny set built by `make_gold_set.py` from MIBiG 4.0 (Zenodo 14835872, sha256-pinned) and 16 Swiss-Prot entries pinned by UniSave version, rebuilt twice byte-identical; every label still `curation_status=auto` in the files until the answers are applied there; the card's compounds give 5 labels, the 146-label extension tier is kept; verified offline by `tests/test_annotation_fixtures.py` (22 tests) and the full gates; not verified: no annotator has run on `tiny.faa` yet)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 1 · effort M · depends on: T263 · spec: `docs/bgc_annotate.md` (written by T262) §1, §5

**Order.** After T263; annotator cards use its `tiny` protein set; T282 uses the gold set.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

The gold-label review of this card's Outcome (items 1 to 6) is answered:

- **Item 1** (G1): A, keep the extension tier (146 of the 151 labels).
- **Items 2 and 3** (G4): B, accept the 10 review notes of `gold/review.tsv` and the 25 labels whose MIBiG function records no
  evidence as they are; the option's words are "Accept them as they are for now".
- **Item 4** (G2): A, the negative controls have no expected role: any biosynthetic role given to one is a false positive
  (`housekeeping_likely` is not expected). The eight controls stay as chosen.
- **Item 5** (G3): A, approve the two FunSuite mappings of spec §4.3: `Maturation` becomes `activation_processing`, `Precursor`
  becomes `scaffold_biosynthesis`.
- **Item 6** (card T324): its option 1, a second source curated by the user, with the user's note "future work": T324 is not run
  now.

So T282 is unblocked; T348 (decided A the same day) confirms the class map with the PI before T282 calibrates. Not done by the
board change that records this: the answers are not yet in `gold/gold_expected.tsv`, where every label is still
`curation_status=auto` (the fixture README says the review changes it to `confirmed`, or to `rejected` with the reason; no label
was rejected), and T282 publishes no metric on an `auto` label (its step 5).

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Annotator parsers need real outputs on a small protein set, and the benchmark needs fungal genes with known function from official sources (the pack's F04: no invented accessions or labels). The repository indexes real upstream fixtures in `tests/fixtures/README.md` and keeps the `unit` tier free of assets and network (`pyproject.toml` markers).

## Task card

**T264 · Build the gold set and the tiny protein set from MIBiG and UniProt, with provenance** — M · spec `docs/bgc_annotate.md` (written by T262) §1, §5 —

Files: `tests/fixtures/annotation/` (new: `tiny.faa` ≤ 30 proteins, `gold/gold_expected.tsv`, `gold/leakage.tsv`, `README.md`, `make_gold_set.py`), `tests/fixtures/README.md`, `tests/test_annotation_fixtures.py`, `docs/bgc_annotate.md` (§ benchmark data).

Do:
0. Fetch the latest MIBiG release (record version and licence) and select fungal entries by compound, resolving accessions from the data, never from memory: gliotoxin, viriditoxin, lovastatin, compactin (ML-236B), paxilline, ustiloxin B, a trichothecene, aflatoxin or sterigmatocystin, fumigermin, xanthocillin, mycophenolic acid, aspterric acid, fellutamide B. Several matches → the entry with the most gene annotations, recorded.
1. `gold_expected.tsv`: MIBiG accession, compound, gene, protein accession, sequence key, expected role (MIBiG function → role per spec §4), `curation_status=auto`. Negative controls from UniProt REST (reviewed fungal CYP51, CYP61, β-tubulin, actin, primary HMG-CoA reductase, primary IMPDH, FAS subunits), query recorded.
2. `tiny.faa` covers the classes the annotators need (P450, Zn2Cys6 and C2H2 TFs, MFS, ABC-G, GST, S8 and S9 peptidases, DUF3328, Pyr4-family cyclase, NR-PKS, HR-PKS, NRPS, α/β-hydrolase, SDR, O-methyltransferase, FAD monooxygenase, multicopper oxidase, PLP enzyme, CYP51, actin). Respect each source's licence for what is committed (sequences and accessions only; ≤ 200 KB).
3. `leakage.tsv`: every gold accession; reference databases built in benchmark mode exclude them and their ≥ 95 % identity neighbours (T270, T274).
4. Ask the user to review `gold_expected.tsv`; it stays `auto` until then and T282 publishes no metric on `auto` labels.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_fixtures.py -q
```

Done when: the fixtures and gold set exist with full provenance, every `tiny.faa` key is in the gold table, and the review request is in the report.

Commit: `test(annotation): add the gold set and the tiny protein fixtures from MIBiG and UniProt`

## Outcome

**Built** (`tests/fixtures/annotation/`, README there for every pin, rule, count and licence): `make_gold_set.py`
downloads MIBiG 4.0 (the newest release, 2024-11-15; Zenodo record 14835872 = MIBiG 4.0.1, CC BY 4.0; JSON, GenBank and
protein FASTA pinned by sha256, the md5s equal the record's) and 16 UniProtKB/Swiss-Prot entries (UniSave, pinned by
accession + entry version, sequence checked against the pinned sequence key; the query that chose each one is in the
script and `--requery` re-runs it), applies spec §4.3 through `annotation_vocab.yaml` (never a copied table), and writes
`gold/gold_expected.tsv` (167 rows), `gold/leakage.tsv`, `gold/selection.tsv`, `gold/review.tsv`, `gold/summary.json`
and `tiny.faa` (21 proteins, one per class the card lists, written with the runner's own `proteins_fasta`). Two runs gave
the same bytes. Licences checked: MIBiG CC BY 4.0 (Zenodo metadata, site footer; `docs/bgc_annotate.md` §9 now says
verified), UniProt CC BY 4.0 (its `LICENSE`, whose statement is reproduced in the README and `NOTICE`); committed: accessions,
names, categories and 21 sequences (112 KB in all). The schema file T263 pinned was re-read: same sha256.

**Finding that drives the review.** MIBiG 4.0 records gene functions for 32 active fungal entries (151 genes) and for
5 genes of the card's 13 compounds: only viriditoxin (BGC0001866) has them; gliotoxin's only entry (BGC0000361) is
retired; fumigermin has no entry in 3.1, 4.0 or 5.0rc1; xanthocillin's BGC0001990 (3.1) is gone from 4.0; the other nine
chosen entries record no gene function (`gold/selection.tsv` gives every candidate and why). The builder therefore adds
an **extension tier**: every other active fungal entry with gene functions (31 entries, 146 labels), marked
`selection=extension`. MIBiG 5.0rc1 (2026-09-21, a release candidate, not used) keeps 141 of the 151 labels and drops the
functions of patulin (BGC0000120) and burnettramic acid (BGC0001857).

Counts (positives): `tailoring` 78, `scaffold_biosynthesis` 39, `precursor_biosynthesis` 13, `regulation` 12,
`transport` 7, `activation_processing` 2; none for `resistance_immunity` or `other_enzymatic` (no fungal gene carries
`Resistance/immunity`, `Other`, `Maturation` or `Precursor`). By MIBiG evidence: Knock-out 56, Other in vivo study 52,
Activity assay 26, Heterologous expression 8, none recorded 25. Left out: 0 genes; conflicts: 0. Negative controls: 8
(CYP51 E9QY26, CYP61 Q4WK25, β-tubulin Q4WA70, primary HMG-CoA reductase Q4WHZ1 and IMPDH Q4WHZ9 of Af293; actin
P60010, FAS1 P07149, FAS2 P19097 of S288C). Class exemplars (no role): TRI6, patM, gliG, alp1, ophP, ustYa, paxB, ustD.

**For the user to review** (every label stays `auto` until then; T282 waits):

| # | What | Where | Recommendation |
| --- | --- | --- | --- |
| 1 | Keep the extension tier (146 of 151 labels) or restrict to the card's compounds (5 labels) | `selection` column; `gold/selection.tsv` | keep: the card tier alone cannot calibrate anything |
| 2 | 10 review notes: 5 PKS / PKS–NRPS genes MIBiG files under `Precursor biosynthesis` (vdtA, encA, elcA, KKP04599.1, EPS34234.1), NRPS fmqC under `Tailoring`, GLligase and tlnJ under `Transport`, two regulators named "hypothetical protein" | `gold/review.tsv`, kind `review_note` | decide each: §4.3 calls a core PKS / NRPS `scaffold_biosynthesis`, MIBiG's curators did not for these five |
| 3 | 25 labels whose MIBiG function has an empty evidence list (8 entries) | kind `no_evidence_recorded` | reject or confirm per entry |
| 4 | Negative controls: no expected role (any biosynthetic role is a false positive), or `housekeeping_likely`; and the 8 entries chosen | README, negative-control table | no expected role |
| 5 | The two FunSuite mappings of §4.3 (`Maturation`, `Precursor`) | none of the 151 genes uses them | approve as written |
| 6 | No gold label for `resistance_immunity` / `other_enzymatic` or for the card's compounds besides viriditoxin | new card T324 (`todo (decision needed)`) | decide whether a second source is wanted |

**Verify** (worktree, `PYTHONPATH=<worktree>/src`, root env): `python -m pytest tests/test_annotation_fixtures.py -q`
22 passed; `python -m pytest -m "not integration" -q` 4275 passed, 64 deselected; `ruff check src workflow tests` 0;
`uvx snakefmt==2.0.3 --check workflow Snakefile` 8 files unchanged; `snakemake -n --configfile
.tests/integration/config/config.yaml` dry run OK; `npm --prefix web test` 1012 tests, 994 pass, 0 fail, 18 skipped;
`npm --prefix web run build` built. Live: the builder ran twice against the real Zenodo and UniSave files (identical
output) and `--requery` once (every query picks its pin).

**Not verified:** no annotator has run on `tiny.faa` (the annotator cards measure what their tools say); the class of a
MIBiG tiny protein rests on its MIBiG product name, of a Swiss-Prot one on the Pfam, zinc-finger or keyword record the
builder checks; the correctness of MIBiG's labels is what the review is for.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
