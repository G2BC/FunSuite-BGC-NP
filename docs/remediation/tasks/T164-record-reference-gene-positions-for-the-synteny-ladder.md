# T164 · record the reference genes' positions and strand the MIBiG hit already carries upstream, and draw the matched reference genes to scale (option B of T159)

Phase 4 · effort M · depends on: T159 (the synteny tab is a ladder of pairs, no reference positions) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; any value not produced by upstream carries `method: funsuite-heuristic:<name>` or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T159)

T159 removed the invented reference coordinates of the inspector's MIBiG synteny tab. The report's `MibigHit.synteny_genes` holds `source_locus`, `target_locus` and `identity` only, so the tab (`web/src/components/inspector/SyntenyTab.tsx`) draws the scored pairs as a ladder in KnownClusterBlast scoring order, not to scale, and says that reference positions are not recorded.

They are not recorded by FunSuite, but the data are there upstream, in the two places that already produce `synteny_genes` (verified on 2026-10-01 against the real Af293 run in `~/funsuite-demo/results/NC_007199.1` and the KnownClusterBlast 4.0 database in `third_party/antismash/databases/knownclusterblast/4.0`):

- **antiSMASH's JSON.** `records[].modules["antismash.modules.clusterblast"].knowncluster.results[].ranking[][1].pairings[]` is `[query entry "input|c<region>|<start>-<end>|<strand>|<cds name>|<product>", query index, subject]`, and `subject` is `{name, genecluster, start, end, strand, annotation, perc_ident, blastscore, perc_coverage, evalue, locus_tag, full_name}`. Example (region 6, BGC0000129.3): `AFUA_6G13920` ↔ subject `start 1, end 1802, strand "-"`; `AFUA_6G13930` ↔ `2042-9433 "-"`; `AFUA_6G13940` ↔ `9927-11819 "+"`. `consolidation/parsers/antismash.py::_kcb_top_hit` reads only `subject["name"]` and `subject["perc_ident"]` from it.
- **FunSuite's DIAMOND search.** `mibig_blast.py::parse_kcb_subject` already parses the same fields into `KcbSubject(start, end, strand, ...)` from the subject id of the database (`proteins.fasta` header `>BGC0000001.5|c1|1-1083|+|AEK75490.1|protein_methyltransferase|AEK75490.1`), and `kcb_hit_record` writes only `subject.name` and `subject.perc_ident`.

**The frame of those positions is the reference cluster, not the MIBiG GenBank record (verified, not assumed).** Gene `NFIA_055490` of BGC0002162.3 is `complement(<7013..>8841)` in the record `https://mibig.secondarymetabolites.org/repository/BGC0002162.3/BGC0002162.3.gbk` (22,477 bp, cluster genes inside it) and `1-1829|-` in the database; `NFIA_055500` is `10001..12477` there and `2989-5465|+` in the database: database position = GenBank position - 7013 + 1, i.e. **1-based inclusive, relative to the first gene of the reference cluster** (the database builder rebases the cluster so that its first gene starts at 1). Intron-containing genes are one span. So the positions are real and consistent within one reference cluster, but they are not MIBiG record coordinates and must not be labelled as such.

## Task card

**T164 · Record `target_start`, `target_end`, `target_strand` of each scored pair and draw the matched reference genes to scale** — M · spec —

Files: `src/funsuite_bgc_np/mibig_blast.py` (`kcb_hit_record`), `src/funsuite_bgc_np/consolidation/parsers/antismash.py` (`_kcb_top_hit`), `tests/test_mibig_blast.py` and the antiSMASH-parser test (new fields; the committed oracle `tests/fixtures/mibig/gliotoxin_region_antismash_kcb.json` holds the subjects), `web/src/types/bgc.ts`, `docs/data_dictionary.md` (§5 `synteny_genes`), `web/src/tests/dataIngestion.test.mjs` (the T159 test that pins a pair to exactly `source_locus` / `target_locus` / `identity` must be changed on purpose), `web/src/utils/syntenyPairs.ts`, `web/src/components/inspector/SyntenyTab.tsx`, `web/src/tests/frontendGuidelines.test.mjs` (the T159 scan forbids a reference x derived from the data: replace it by a scan that the x comes only from the recorded `target_start`/`target_end`), `docs/step_01_bgc_mining.md`, `README.md`, `web/src/pages/HelpPage.tsx`.

Do:
1. Add the three optional fields to every pair, from upstream's own values (antiSMASH: the `subject` dict; `mibig_blast.py`: the `KcbSubject`), `target_strand` as `1` / `-1` (upstream spells it `"+"` / `"-"`: convert once, in the producers), coordinates 1-based inclusive in the reference cluster's own frame (say so in the dictionary and the type). `models.py` types `mibig_top_hit` as a free dict, so the contract changes are `bgc.ts` and the dictionary; an old report without the fields must still load and keeps the ladder.
2. Test the producers against upstream: the antiSMASH-parser values equal the oracle JSON's `subject.start/end/strand`, and `mibig_blast.py` equals the same for the gliotoxin region (`tests/test_mibig_blast.py` already checks the ranking against that oracle).
3. Web: for a hit whose pairs all carry positions, draw the reference genes at their recorded positions on a scale of their own (bp from the reference cluster's first position; the query side keeps its own scale), strand as an arrow, and say in the caption that only the matched reference genes are drawn and that the two scales differ. Pairs without positions (old reports) keep the T159 ladder. Never join a query gene to a reference gene by anything but the recorded pair. Whether to also read the unmatched reference genes' positions from `proteins.fasta` (through `mining.antismash_database_dir()`) is a separate decision: matched genes only is the default.
4. Rendering check on the demo sample (BGC_007, BGC_008, BGC_009 have hits), light and dark, 1280 and 390 px, before and after, as T159.

Verify:

```bash
PYTHONPATH=src python -m pytest -m "not integration" tests/test_mibig_blast.py -q
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
```

Done when: a re-consolidated Af293 report carries the positions of every pair, the tab draws the matched reference genes at those positions with their strand and the caption of the two scales, an old report still shows the ladder, and the tests keep the pair-to-gene rule of T159.

Commit: `feat(web): record the reference gene positions of each KnownClusterBlast pair and draw the matched genes to scale`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
