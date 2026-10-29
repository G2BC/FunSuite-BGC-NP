# T538 · Calibrate the TCDB transporter floors on held-out fungal transporters (the transporter part of T282)

**Status:** done (t538-calibrate-tcdb-floors, this commit; `tcdb_family_min_identity` 0.25 -> 0.20 and `tcdb_family_min_q_coverage` 0.60 -> 0.40, `tcdb_family_min_t_coverage` 0.40 confirmed, chosen by a stated rule over 288 floor settings on 5,912 held-out Swiss-Prot Fungi proteins plus 484 curated Pezizomycotina transporters; recall of the known Pezizomycotina transporters 0.949 -> 0.993, end-to-end precision 0.790 -> 0.726; Af293 cached-tree A/B against main with T522: `transport` 89 -> 98, none lost, `AFUA_6G00440` and three more MFS genes back, three false roles gained (card T539); unit tier 7,738 passed / 0 failed (127 integration deselected), ruff 0, the maintainer script run end to end on the pinned files (about 6 min); no web render, no web change; the subfamily and substrate floors are not calibrated)

**Feature:** BGC Annotate · `tcdb` (T274, T485), reconciliation P7 and T522's transport rule · annotation pack, lane Families

Python + resources · effort M · depends on: T485, T522 · spec `docs/bgc_annotate.md` §21 item 11, §6.2 P7

## Why this card exists (the user, 2026-10-29)

"Prioritize transporters cards ... T282 calibrates the floors. Don't miss this transporter" (`AFUA_6G00440`). The floors of the TC family transfer
(`tcdb_family_min_identity` 0.25, `tcdb_family_min_q_coverage` 0.60, `tcdb_family_min_t_coverage` 0.40) were never measured: identity and
query coverage are the annotation pack's, target coverage is the *R. edulis* report's, which the user kept as provisional until T282 calibrates
it (board decision 61, card T523). Since T522 a gene gets the role `transport` only with a TCDB call and a transmembrane segment, so a real
transporter whose best TCDB hit misses a floor loses its role: `AFUA_6G00440`, a cation diffusion facilitator of Af293 (best hit `2.A.4.5.5`,
identity 0.388, query coverage 0.547, target coverage 0.728; query length 521), is the case in hand. The goal: floors measured on held-out fungal
proteins, so real transporters are kept, with the cost in false calls stated.

## Scope

This card does **the transporter-floor part of T282** and says so in both cards: T282 stays `todo` for the rest of its work (the benchmark
against antiSMASH alone, the other annotators' thresholds, the TC subfamily and substrate floors, the gold labels, the CI lock). Not done here:
the TC substrate floors (no gold set of the substrates of fungal transporters independent of TCDB) and the TCDB families that hold enzymes (card T539).

## Task

1. A maintainer script `tests/benchmark/tcdb_floor_calibration.py` (the pattern of T481's `gpi_proxy_calibration.py`): a gold set from the pinned
   Swiss-Prot Fungi 2026_03 (positives: reviewed fungal entries TCDB lists as transporters or with experimental transport evidence; negatives:
   reviewed fungal entries with an experimentally evidenced non-transport function), DIAMOND against the installed TCDB with the annotator's own
   options, a hold-out (the query's own accessions and every target at >= 95 % identity), a grid of the three family floors, and the choice by a
   stated rule.
2. A committed record `src/funsuite_bgc_np/resources/tcdb/floor_calibration.json` (the gold set's provenance, the whole grid, the chosen point,
   the metrics with intervals) and its reader and rule `bgc_annotate/tcdb_calibration.py`.
3. `TOOL_DEFAULTS["bgc_annotate"]` set from the record, the record cited; a test keeps the defaults equal to the record's choice and the choice
   reproducible from the record's grid.
4. The effect on Af293's BGC genes: `AFUA_6G00440` and every gene that gains or loses a TC family row, and the gene-level A/B of reconciliation on
   the cached tree.
5. Docs: spec §21, `CLAUDE.md`, the T282 and T485 cards.

## Files

`tests/benchmark/tcdb_floor_calibration.py` (new) · `src/funsuite_bgc_np/bgc_annotate/tcdb_calibration.py` (new) ·
`src/funsuite_bgc_np/resources/tcdb/floor_calibration.json` (new) · `src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/bgc_annotate/tcdb.py`
(docstrings) · `tests/test_tcdb_floor_calibration.py` (new) · `tests/test_annotation_tcdb.py`, `tests/test_annotation_tf.py`,
`tests/test_pipeline_runner.py` (the pinned numbers) · `docs/bgc_annotate.md` · `README.md` · `CLAUDE.md` · `docs/data_dictionary.md` ·
the T282 and T485 cards · the new card T539

## Verify

```bash
python -m pytest tests/test_tcdb_floor_calibration.py tests/test_annotation_tcdb.py -q -m "not integration"
FUNSUITE_MIBIG_BLAST_ENV=~/miniforge3/envs/funsuite-mibig-blast FUNSUITE_TCDB_DIR=<main checkout>/third_party/tcdb \
  python tests/benchmark/tcdb_floor_calibration.py --swissprot uniprot_sprot_fungi.dat.gz --go-obo go-basic.obo --work <dir> \
  --af293-tree <an Af293 results tree> --write-record
```

## Outcome

Built on origin/main `004becef` (T522 merged); no policies, class-map or vocabulary change (the floors are thresholds of the `tcdb` rows,
not of reconciliation: policies stay 1.24.0 in this branch's numbering, so the orchestrator's 1.28.0 reservation is unused). `ROWS_VERSION` stays 2
(no row rule changed); the floors are in the cache key, so a cached tcdb tree searches TCDB again (10 s on Af293's 1,065 proteins, nothing else
runs).

**What was built.** `tests/benchmark/tcdb_floor_calibration.py` (the maintainer script: gold set, hold-out, DIAMOND, grid, bootstrap, record;
reads the pinned Swiss-Prot Fungi 2026_03 and Gene Ontology 2026-08-05 files, size and sha256 checked; nothing downloads at run time),
`bgc_annotate/tcdb_calibration.py` (the rule and the record's layout, shared by the script and the tests),
`resources/tcdb/floor_calibration.json` (the record: 288 points with their counts, the chosen point, intervals, strata, the hold-out and rule
sensitivities, the false calls by family, the subfamily table, the Af293 effect, the caveats; 230 KB), `defaults.py` (the numbers, the record cited),
`tests/test_tcdb_floor_calibration.py` (the gold-set rules, hold-out, best hit, floors, counts, vectorised grid against the scalar one, the rule and
the resampled rule, the record's layout, internal consistency and its equality with `TOOL_DEFAULTS`).

**The gold set and the rule** are in spec §21 item 11 and the script's docstring. Positives: 444 reviewed fungal entries with a `DR TCDB` cross-reference
to subclass 1.A, 1.B, 2.A or 3.A (not in a family of protein or RNA machinery) and 178 with an experimentally evidenced GO transport term; negatives:
5,290 reviewed entries with an experimentally evidenced non-transport function and no sign of transport; 484 reviewed Pezizomycotina entries curated as
transporters by similarity and 143 machinery proteins are strata. Hold-out: the query's own accessions and every target at >= 95 % identity. Rule: among
the floors that call a TC family for >= 99 % of the 543 known Pezizomycotina transporters with a helix, the highest precision of the end-to-end call
(TC family AND a transmembrane helix).

**Result.** Identity 0.20, query coverage 0.40, target coverage 0.40. Provisional -> chosen (bootstrap over clusters, 2,000 resamples): recall of the
known Pezizomycotina transporters 0.949 [0.907, 0.974] -> 0.993 [0.984, 0.999]; sensitivity of the end-to-end call 0.897 -> 0.943; specificity 0.931 ->
0.898; precision of the end-to-end call 0.790 -> 0.726 (-0.064 [-0.090, -0.040]); false calls among the negatives 365 -> 540. The TC family of a called
TCDB-listed protein is right for 99.0 % (an upper bound: TCDB classifies its entries by similarity to one another). The target-coverage floor is the
least determined of the three (0, 0.4 and 0.5 win in 36 %, 32 % and 24 % of the resamples; the first two floors 87 % and 74 %).

**A decision of mine, for the user to overturn** (the record keeps what it needs): the first draft of the rule (the highest end-to-end sensitivity over
the pooled gold set with a precision within 0.02 of the provisional floors') chose target coverage 0.60 with precision 0.857, and I dropped it because
(1) on the 484 reviewed Pezizomycotina transporters curated by similarity it gave no gain over the provisional floors (recall 0.950), and (2) on Af293
the floor of 0.60 loses four real transporters (`AFUA_3G03430`, `AFUA_6G06730`, `AFUA_8G02460`, `AFUA_8G06410`). The rule in force puts the user's priority,
not to miss a real transporter, first (a recall target of 99 % in the clade the BGC genes come from) and pays for it in precision; the record's
`frontier` has the choice for 0.95, 0.96, 0.97, 0.98 and 0.995 (e.g. 0.98: identity 0.20, query coverage 0.50, target coverage 0.50, precision 0.764),
and `robustness.pooled_gold_only_rule` the first draft's point.

**Af293 effect** (`GCF_000002655.1`, the tree of T468 re-reconciled on its caches, base `main` with T522 `004becef`, this branch; TCDB searched again,
nothing else run; peak 2.1 GB, 58 s): genes with a TC family row 165 -> 193 (28 gained, none lost), TC rows 214 -> 242; `transport` genes 89 -> 98, none
lost, no level changes, `transport_role_withheld` 8 -> 4, P7 conflicts 51 -> 66 (the new TC rows on proteins with no helix). Of the 8 genes T522 left
without the role, `AFUA_6G00440` (CDF, `2.A.4`), `AFUA_3G02610`, `AFUA_4G01480` and `AFUA_7G00220` (MFS) are back; `AFUA_3G15300` (no hit),
`AFUA_4G00260` and `AFUA_8G00140` (30 % of the protein covered) and `AFUA_5G10140` (71 % identical over 80 % of the protein, 34.6 % of a long TCDB
entry) are not. Five more genes gain `transport`: `AFUA_3G01440` (a threonine/serine exporter, `2.A.79`, 10 helices; real), `AFUA_1G10340` (Mpv17/PMP22,
`1.A.126`; unclear) and three false ones: `AFUA_2G01270` (NADPH oxidase / ferric reductase) and `AFUA_5G10060` (cytochrome b5 reductase), both TCDB class
5 (`5.B.1`, transmembrane electron carriers), and `AFUA_2G17610` (a sulfatase, `2.A.127`). Those are card T539's.

**Not verified**: DeepTMHMM2's call and the class map's domain precedence stand in the gold set for Swiss-Prot's `FT TRANSMEM` (the pooled precision is a
lower bound of the pipeline's); the gene-level A/B is one genome; the subfamily floors (the subfamily is right for about 99 % of the proteins that reach
it at every setting, so only the false calls vary) and the substrate floors are not changed; no web render (no web change).

**New card.** T539 (decision for the user): the TCDB families that hold enzymes or name no solute transport system (class 5, `1.I.1`, `1.A.115`,
`2.A.57`'s P450 fusion, `4.C.1`, `4.D.1` ...) give the class `tcdb_transport_system`; and a hit at a very high identity with low coverage
(`AFUA_5G10140`).

**Commit:** `feat(bgc-annotate): calibrate the TCDB family floors on held-out fungal proteins (T538)`
