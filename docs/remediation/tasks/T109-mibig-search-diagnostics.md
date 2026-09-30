# T109 · MIBiG search diagnostics: record what was queried, what DIAMOND returned and what each filter removed (found in T62)

Phase 4 · effort S · depends on: T98, T73; after T108 (`etl.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

FunSuite's own MIBiG search (T41, `mibig_blast.py`) found no hit on the Af293 sample in T62, and the summary cannot say why. What the code does:

- **Which proteins are queried.** All CDS of each raw pre-merge BGC (`mibig_blast.py:380-457`): from the region's `gbk_path` (antiSMASH only, `parsers/antismash.py:167`), else the CDS overlapping the span in the assembly, else the BGC's `gene_annotations`; a CDS without `/translation` is translated `to_stop=True` (`:419`, `:444`); proteins shorter than 10 aa are dropped (`:396`).
- **Which BGCs are skipped.** A BGC whose parser already set a top hit with an accession is not searched (`:951-955`): antiSMASH regions with a KnownClusterBlast hit and FunBGCeX rows with a "Similar BGC" (`parsers/funbgcex.py:92-99`). So the searched set is the antiSMASH regions where antiSMASH found nothing, FunBGCeX rows without a hit, and the other tools; a SMIPS BGC spans one anchor gene (`parsers/smips.py:331-340`), i.e. one protein.
- **Command and filters.** `diamond blastp --max-target-seqs 10000 --evalue <e> --outfmt 6 ...` (`:459-496`; E-value default `1e-5`, `defaults.py:45`); afterwards identity > 45 and coverage > 40 (exclusive, the values `parse_all_clusters` uses upstream), a reference needs more than one query hit unless the query is a single protein, and more than one distinct subject (`:734,:741-745`): a one-gene query can never rank a multi-gene reference.
- **What is recorded.** The raw DIAMOND rows are discarded with the temporary directory (`:520-530`); the summary keeps the ranked results and `search.query_proteins` (`:856-865`, `:1060-1070`), and the log line "N hit(s)" (`etl.py:227-243`) counts BGCs that received a ranking. "0 hits" therefore cannot tell "DIAMOND returned nothing" from "everything was filtered" from "nothing was queried".

## Task card

**T109 · Make the MIBiG search auditable** — S · spec — · depends T98, T73 (run after T108: `etl.py`)

Files: `src/funsuite_bgc_np/mibig_blast.py`, `src/funsuite_bgc_np/consolidation/etl.py` (the log line only), `tests/test_mibig_blast.py`, `docs/step_01_bgc_mining.md` (§ MIBiG search), `docs/data_dictionary.md` (the summary's `search` block, if it is documented there).

Do:
1. Add a `search.diagnostics` block to the summary JSON, written in the same run that makes the ranking (never recomputed later): BGCs seen; BGCs skipped because the parser already set a hit (count, and their ids); BGCs searched; query proteins, and those dropped for length or for lack of a translation (counts); raw DIAMOND rows; rows left after the identity/coverage filter; references with any row; references that pass the "more than one hit / more than one subject" rule; hits reported. Record the thresholds in force next to them (`evalue`, identity, coverage, minimum hits), read from the constants the code uses.
2. `mibig_search_record` / `MIBIG_REUSE_FIELDS` (the T98 reuse key) stay as they are: diagnostics are outputs, not part of the key. A summary made before this card has no `diagnostics` and is still reusable.
3. The log line at `etl.py:227-243` says what it counts ("N BGC(s) ranked, M searched, K skipped because a parser had already set a hit").
4. Answer the Af293 question with the numbers: run the search on the Af293 sample (`data/genomes/NC_007194.1` or the sample the T62 run used) and write into `docs/step_01_bgc_mining.md` whether 0 hits is expected there (which BGCs were searched, how many rows DIAMOND returned, which filter removed them), or, if the numbers show a defect, stop and describe it in a new card instead of fixing it here. The antiSMASH KnownClusterBlast records of the tracked Af293 fixture are the comparison for BGCs both searches cover; do not alter FunSuite's filters to match antiSMASH.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_mibig_blast.py tests/test_consolidation.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
S="$(mktemp -d)" && cp -R results/GCF_000002655.1 "$S/" 2>/dev/null || true      # any completed Af293 sample
funsuite mibig-blast "$S/GCF_000002655.1" --output-dir "$S/mibig" --log-dir "$S/logs" --cpus 8
jq '.search.diagnostics' "$S/mibig/GCF_000002655.1_mibig_blast.json"
```

Done when: the summary lets a reader tell "nothing queried", "DIAMOND returned nothing" and "everything filtered" apart, the log line no longer calls the number of ranked BGCs "hits" without saying so, and the Af293 result is explained in the docs with the recorded counts.

Commit: `feat(mibig): record the search's counts and filters in the summary`

## Outcome (2026-09-30, branch `t109-mibig-search-diagnostics`)

Done as written: `search.diagnostics` (with `outcome`, `thresholds`, `bgcs`, `query_proteins`, `diamond`, `per_bgc`) is in every summary, and the two log lines say what they count. The Af293 question is answered in `docs/step_01_bgc_mining.md` §5.1 with the recorded counts. In short, on the FunBGCeX + icsbgc sample of T62: 61 BGCs seen, 43 skipped (FunBGCeX had set a "Similar BGC"), 18 searched with 51 proteins; DIAMOND returned 4 318 rows; identity > 45 removed 4 306 of them (3 246 also failed coverage), coverage > 40 removed 2 more; the 10 rows left (2 proteins) hit 10 multi-protein references with one query hit each, and all 10 were dropped by "more than one query hit": 0 ranked. That is what antiSMASH 8.0.4's own scoring code gives on the same rows (0 for FunBGCeX and icsbgc, 25 of 44 antiSMASH regions, identical scores), so **0 is expected and the search has no defect**. What the number hides is recorded as card T134: the 43 skipped BGCs carry FunBGCs-database accessions, not MIBiG ones, and 27 of them have a MIBiG ranking when searched.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
