# T481 · Localisation: a partial-sequence flag for DeepLoc Fast, a classical secretion class, an ER-retention rule and a calibrated GPI proxy

**Status:** done (t481-localisation-secretion-gpi-proxy, this commit; GPI proxy measured under DeepLoc Fast on Swiss-Prot Fungi 2026_03: extended set, 36 positives and 300 of 560 negatives, sensitivity 0.972, specificity 0.987, PPV 0.824 [0.694, 0.917], which reaches the 0.80 minimum by 0.024, so the proxy is used (extended set and proxy on decided by the user: board decision 60, 2026-10-29); the card's literal positives (n = 7) give PPV 0.484 and fail; Af293 cached re-run: classical 68, sp_retained 24, deeploc_extracellular_only 36, not_secreted 938, 24 partial-sequence calls, no InterProScan and no DeepLoc run; unit tier, web tests and build green; the web shows none of the new values: card T505; the margin and the training overlap are in the Outcome)

**Feature:** BGC Annotate · `localization` (T275) · annotation pack 2026-10-28, lane Localisation, position 1

Python · effort M · depends on: none · spec §14 · comparison rows C04, C05, C06, C07, C08, C09, C10

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U6** DeepLoc 2.1 stays on its **Fast** model. The Accurate model is not adopted: its ProtT5-XL encoder is 11,275,562,724 bytes, and the *R. edulis* Docker kit needed a ≥ 24 GB VM. A same-day instruction to use Accurate was withdrawn by the user.
- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.
- **Board decision 60 (the user, 2026-10-29)** The GPI-proxy calibration uses the **extended** set (the card's 7 positives with `FT LIPID` evidence plus the 29 whose `SUBCELLULAR LOCATION` names the GPI anchor with ECO:0000269, 36 in all), and the proxy is **on**: its PPV 0.824 reaches `gpi_proxy_min_ppv` (0.80). The card's literal 7-positive set (PPV 0.484) is kept in the record and does not gate.

## Why this card exists

- **DeepLoc Fast reads only part of long proteins.** It reads at most 1,022 residues (first and last 511). On Af293, 78 of 1,065 BGC proteins are clipped, including 26 of 27 PKS + NRPS (median fraction read 0.46). Their localisation rests on less than half of the sequence.
- **There is no secretion call.** A user reading `localization = Extracellular` gets *R. edulis* definition B, which in *R. edulis* held 179 SignalP-negative proteins. The classical rule (definition A) is SignalP Sec/SPI, no TM helix after the signal peptide, no GPI anchor and no C-terminal [HKR]DEL.
- **No GPI predictor is available.** NetGPI is web-only, so it is not adopted. DeepLoc's "Lipid anchor" on signal-peptide proteins matched NetGPI with sensitivity 0.90 and PPV 0.93 in *R. edulis*, but under the Accurate model. Under Fast it must be measured before use.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **C04 · DeepLoc 2.1 model: Fast (ESM-1b, 1,022-aa window) vs Accurate (ProtT5, 4,000-aa window) on BGC megasynthases.** FunSuite today: Only the Fast model is installed. Accurate is refused because upstream from_pretrained would download ProtT5 at run time, and the refusal text cites "about 32 GB of memory". Proteins >1,022 aa are read as first+last 511 (clip_middle). The qualifiers record model, residues_read and clipped. Level hint E4; the gene-table localization column is DeepLoc's called labels.
  Measured: Window coverage measured here. Af293 FunSuite run: 78 of 1,065 BGC proteins (7.3 %) clipped, but 30 of 77 scaffold_biosynthesis genes (39 %) and 26 of 27 PKS+NRPS (13/14 PKS, 13/13 NRPS; length 661-8,515 aa, median 2,202). Median fraction read 0.46 (min 0.12). Accurate would read 23 of 27 whole (4 are >4,000 aa). R. edulis BGC regions: 58 of 486 proteins >1,022 aa; 20 of 38 core genes clipped, including 20 of 21 PKS/NRPS-class cores; median fraction read 0.41 (min 0.18); 1 core >4,000 aa. Af293 calls on the 30 clipped cores: 25 Cytoplasm, 5 Nucleus/Cytoplasm combinations, so no gross mislocalisation is visible. A direct Fast vs Accurate comparison was NOT run (ESM-1b weights not reachable from granted paths).
  Code: src/funsuite_bgc_np/deeploc2.py:21-29; src/funsuite_bgc_np/deeploc2.py:85-89; src/funsuite_bgc_np/deeploc2.py:157; src/funsuite_bgc_np/deeploc2_driver.py:27-31; src/funsuite_bgc_np/deeploc2_driver.py:49; src/funsuite_bgc_np/bgc_annotate/localization.py:317-336; docs/bgc_annotate.md:815; docs/bgc_annotate.md:1414-1433
- **C05 · "Secreted" definition: classical SP-based rule vs DeepLoc "Extracellular".** FunSuite today: No secretion call exists: grep finds no "secreted"/"secretome" logic in src (only the decision-34 note that input "secreted" notes are not read). The gene table carries localization = DeepLoc Fast labels joined by probability, and tm_count = DeepTMHMM2 segments. A consumer who wants "secreted" must read localization = Extracellular, which is R. edulis Definition B (with the Fast model).
  Measured: §18: B-only = 268 of 922 (29 %); 179 SignalP-negative; 74 GPI-anchored. R. edulis BGC proteins: B 41, A 27, A∩B 25; B-only 16 (12 SignalP-negative, 4 GPI). Af293 FunSuite run (provisional proxy: SignalP+ and no DeepTMHMM2 helix starting after SP end; GPI not applicable, ER rule applied separately): proxy-A 81, DeepLoc Extracellular 115, both 78; B-only 37, of which 36 are SignalP-negative (9 with a DeepTMHMM2 SP). TM helix after SP on 11 of 92 SP+.
  Code: src/funsuite_bgc_np/bgc_annotate/reconcile.py:1430-1446; src/funsuite_bgc_np/resources/annotation_policies.yaml:298-303; src/funsuite_bgc_np/bgc_annotate/export.py:79-99; src/funsuite_bgc_np/consolidation/genome_io.py:24
- **C06 · GPI-anchor prediction.** FunSuite today: No GPI predictor. DeepLoc's membrane types (incl. "Lipid anchor") and probabilities are recorded per protein in qualifiers and as DeepLoc:membrane_type rows (E4). DeepLoc 2.1 output in the Af293 run contains no GPI sorting-signal label (signals seen: SP, NLS, TM, PTS, NES, mitochondrial and chloroplast TP).
  Measured: Measured here from Redulis_v6_secretome_per_protein.tsv, SignalP+ proteins (n = 896): NetGPI GPI 82, DeepLoc Accurate "Lipid anchor" 80, both 74, NetGPI-only 8, lipid-anchor-only 6. Against NetGPI, sensitivity 0.90 and PPV 0.93. §18: 74 GPI proteins sit in DeepLoc "Extracellular". Af293 FunSuite run (Fast): Lipid anchor on 12 of 92 SignalP+ BGC proteins (no NetGPI reference to score against).
  Code: src/funsuite_bgc_np/deeploc2.py:147; src/funsuite_bgc_np/bgc_annotate/localization.py:317-375; docs/bgc_annotate.md:1414-1430
- **C07 · ER retention signal ([HKR]DEL vs PROSITE PS00014).** FunSuite today: No ER-retention rule. PROSITE patterns run in InterProScan (298 PROSITE-pattern rows on Af293 BGC proteins) but PS00014 gives no row at all.
  Measured: Af293 FunSuite run, scanned here from consolidated GBK translations: 1 of 1,066 BGC proteins ends in [HKR]DEL and matches PS00014 (AFUA_1G15050, SignalP+, DeepLoc "Endoplasmic reticulum"). interproscan_ingest.tsv holds 0 PS00014 rows. The likely cause is InterProScan's skip of high-frequency PROSITE patterns (not verified). R. edulis BGC proteins: 0 [HKR]DEL, 0 PS00014.
  Code: src/funsuite_bgc_np/bgc_annotate/localization.py:202-276; results/GCF_000002655.1/bgc_annotate/evidence/interproscan_ingest.tsv
- **C10 · Gene-table localization string encodes probability order (same label set, two strings).** FunSuite today: localization = called labels joined by "; " in descending probability.
  Measured: Af293 FunSuite gene table: "Nucleus; Cytoplasm" on 87 genes and "Cytoplasm; Nucleus" on 83, the same label set; likewise "Lysosome/Vacuole; Cell membrane" 14 vs "Cell membrane; Lysosome/Vacuole" 11.
  Code: src/funsuite_bgc_np/bgc_annotate/reconcile.py:1430-1446; src/funsuite_bgc_np/bgc_annotate/export.py:92-93

## Task

1. **Partial-sequence flag (C04).** `localization_partial_sequence` when `residues_read / length < 0.5`. The summary says "localisation from N% of the sequence".
2. **ER retention (C07), `funsuite-heuristic:er-retention`.** C-terminal `[HKR]DEL$` after the terminal `*` is removed (classical HDEL/KDEL basis, Munro & Pelham 1987; Pelham et al. 1988). Add a `PS00014_broad` boolean as a reporting flag only.
3. **GPI proxy (C06), `funsuite-heuristic:gpi-proxy-deeploc-lipid-anchor`.** The proxy is SignalP Sec/SPI plus DeepLoc membrane type "Lipid anchor".
   - **Calibrate it before use:** a maintainer/benchmark script builds the reference set from the pinned Swiss-Prot Fungi file.
     - Positives: entries with a `FT LIPID` "GPI-anchor amidated …" feature carrying ECO:0000269.
     - Negatives: signal-peptide entries with experimental extracellular or secreted location and no GPI feature.
     - Run DeepLoc Fast on the set and report sensitivity and PPV.
   - When the PPV is below `gpi_proxy_min_ppv` (0.80), the proxy is recorded but not used, and `secretion_class` says `gpi_not_assessed`.
4. **Secretion class (C05), `funsuite-heuristic:classical-secretion`.** `secretion_class` takes one of:
   - `classical`: SignalP Sec/SPI, no DeepTMHMM2 TM helix starting after the signal-peptide end, no GPI proxy, no [HKR]DEL;
   - `sp_retained` (with reasons);
   - `deeploc_extracellular_only` (reported, never merged);
   - `not_secreted`.

   Hint E4; it never sets a role.
5. **PTS concordance (C08).** The summary gives the rule-only, DeepLoc-only and both counts.
6. **Plastid-only calls (C09).** A DeepLoc call whose only labels do not apply to fungi gives `localization = "none applicable (Plastid only)"`, so an empty value means "not run".
7. **New columns (C10).** `localization_top` (highest-probability label) and `localization_set` (labels sorted alphabetically). The old column is kept.
8. **Tests on synthetic records,** and the Af293 counts in the Outcome.

## Files

`src/funsuite_bgc_np/bgc_annotate/localization.py` · `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (`_localization`) · `src/funsuite_bgc_np/consolidation/models.py` · `src/funsuite_bgc_np/bgc_annotate/export.py` · `src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/defaults.py` · `tests/benchmark/gpi_proxy_calibration.py` · `tests/test_localization.py` · `docs/bgc_annotate.md` §14 · `docs/data_dictionary.md`

## Verify

```bash
python -m pytest tests/test_localization.py -q
python tests/benchmark/gpi_proxy_calibration.py   # sensitivity / PPV of the Fast proxy
funsuite bgc-annotate <Af293 run dir>
```

## Acceptance

- The Outcome reports the GPI proxy's sensitivity and PPV under Fast, with n.
- It reports the Af293 `secretion_class` distribution and the number of flagged partial-sequence calls.

Commit: `feat(bgc-annotate): classical secretion class, ER retention, GPI proxy and partial-sequence flag (T481)`

## Outcome

**What was built.** `bgc_annotate/gpi_proxy.py` (the Wilson interval, the confusion statistics, the calibration record and `proxy_usability`),
`tests/benchmark/gpi_proxy_calibration.py` (the maintainer script: reference set from the pinned Swiss-Prot Fungi file, DeepLoc Fast through
FunSuite's own driver in chunks of 40 proteins with a memory watchdog over its process tree, the record) and
`resources/localization/gpi_proxy_calibration.json` (its output; part of `reconciliation_version`). `localization.py`: `er_retention_signal` rows
(`[HKR]DEL$` E4; PS00014's broader `[KRHQSA][DENQ]EL$` E5 with `ps00014_broad`, a reporting flag), `tm_topology_check` rows for the proteins T482's check
names, the peroxisome concordance, the partial-sequence counts. `reconcile.py` and the policies (1.13.0): `localization_top`, `localization_set`,
`localization_fraction_read`, `localization_partial_sequence`, `"none applicable (Plastid only)"`, `gpi_proxy`, `secretion_class`, `secretion_reasons`
and `metadata.reconciliation.secretion`. Contract: vocabulary 1.9.0 (two feature types), `models.py`, `bgc.ts`, `data_dictionary.md`, `dataIngestion.test.mjs`,
the gene table of the exports; spec `docs/bgc_annotate.md` §14.10.

**Design points a reader will ask about.**
- The secretion class is decided by reconciliation from rows, not by the annotator: it depends on policy numbers (`gpi_proxy_min_ppv`) and on DeepLoc's rows,
  which only exist after the cached DeepLoc chunk, so a recalibration or a policy change costs seconds and never a DeepLoc run.
- The ER-retention and topology-check rows are made in `describe()` from the protein and the InterProScan run, next to the run's rows, and follow the protein's
  digest (T345). They add nothing to the cache key, so a tree annotated before the card keeps its DeepLoc rows: only a protein that gains a row is annotated
  again. On Af293 that is one protein (AFUA_1G15050).
- A protein that failed T482's full-length check is `topology_not_assessed`, never "no helix after the signal peptide". That needed a per-protein fact in the
  rows, so the feature type and the rows of T501's tasks 1 and 2 are built here (T501's card says so under its Status); `tm_count` is still T501's.
- Reasons against secretion win over what is not assessed (`sp_retained`); with both halves unassessed the topology is named first.

**The GPI proxy under the Fast model** (Swiss-Prot Fungi 2026_03, `uniprot_sprot_fungi.dat.gz` of 62,662,468 bytes, sha256 `f48c3750...c481f`, equal to the
pin of `refhits_db`; fetched again because setup deletes it after the build; DeepLoc 2.1 Fast, torch 2.5.1; every entry has an annotated signal peptide, SignalP
was not run; seed 481):

| Set | Positives | Negatives | Sensitivity (Wilson 95 %) | Specificity | PPV at the pool's prevalence | PPV as sampled |
|---|---|---|---|---|---|---|
| `card`: `FT LIPID` GPI with ECO:0000269 | 7 | 300 of 560 | 7/7 = 1.00 (0.646 to 1.00) | 296/300 = 0.987 (0.966 to 0.995) | 0.484 (0.268 to 0.732) | 7/11 = 0.636 (0.354 to 0.848) |
| `extended`: the card's plus `SUBCELLULAR LOCATION` GPI-anchor with ECO:0000269 (the gate) | 36 | 300 of 560 | 35/36 = 0.972 (0.858 to 0.995) | 296/300 = 0.987 (0.966 to 0.995) | **0.824 (0.694 to 0.917)** | 35/39 = 0.897 (0.764 to 0.959) |
| `extended` after October 2022 | 0 | 86 | none | 85/86 | none | none |

The card's definition has only 7 positives in this release, which cannot bound a PPV; the 29 more are experimentally evidenced GPI proteins by another field
of the same entries, and leaving them out of the positives *and* out of the negatives lowers the prevalence from 6 % to 1.2 %, which is what drives the
`card` PPV down. The gate reads `extended` (decided by the user, board decision 60, 2026-10-29; it is also the record's `gate_set`). **Noted when deciding:** 0.824 reaches
0.80 by 0.024 and its interval's lower bound is 0.694; DeepLoc 2.1 was trained on UniProt sequences with experimental evidence (the paper: release 2022_10), so most of
these entries were probably in its training data and no entry newer than the data has a positive (0 of 86), so the PPV is optimistic by an unknown amount; the
four false positives (PLB1_ARTBC, SCP76_VERDV, SCP41_VERDV, PLB1_CRYN9) may be GPI proteins. Setting `gpi_proxy_min_ppv` above 0.824, or deleting the record, makes
every would-be classical protein `gpi_not_assessed` with no other change. Peak memory of the DeepLoc processes 6.0 GB (decimal; the watchdog stood at 6 GiB);
1,645 s for 336 proteins on this host.

**Af293** (`results/GCF_000002655.1` cloned with `cp -c -R`, read-only original; `interproscan_ingest` and `localization` re-run from their caches, then
reconciliation; InterProScan, `smips.pl` and DeepLoc made to raise if started; 14 to 25 s): `localization`'s cache key is unchanged (`42d22e4b...`),
`interproscan_ingest`'s too (`3f843dcc...`), 0 proteins searched by `interproscan_ingest`; DeepLoc was **not run**: the one protein whose digest changed
because it gained an ER-retention row (AFUA_1G15050, KDEL at 994 to 997, the one C07 found) was asked of a stand-in driver that replayed upstream's own kept
table. Evidence: 6,275 rows before, 6,276 after, 0 removed, 0 changed, the one added is that row. Reconciliation, 1,066 genes:

| `secretion_class` | genes | | reasons | genes |
|---|---|---|---|---|
| `classical` | 68 | | `tm_helix_after_signal_peptide` | 11 |
| `sp_retained` | 24 | | `gpi_anchor_proxy` | 12 |
| `deeploc_extracellular_only` | 36 | | `er_retention_signal` | 1 |
| `not_secreted` | 938 | | | |
| `topology_not_assessed`, `gpi_not_assessed` | 0 | | | |

92 genes have a SignalP Sec/SPI signal peptide (the comparison's 92); 12 of them are lipid-anchor positive (its 12). With the proxy unusable (no record, run
before the record was written) the same genes are `sp_retained` 12, `gpi_not_assessed` 80, `classical` 0. **Partial-sequence calls: 24 of 1,066** (share read
under 0.5; least 0.12, AFUA_5G12730; 78 genes are clipped at all, as the comparison found). Peroxisome concordance (genes): rule only 16, DeepLoc only 11, both 9.
Plastid-only calls: 0 (none on Af293). `Nucleus; Cytoplasm` 87 genes and `Cytoplasm; Nucleus` 83 are one `localization_set`, `Cytoplasm; Nucleus`; likewise 14 and 11
for `Cell membrane; Lysosome/Vacuole`; 47 `localization` strings are 37 sets. The Af293 record predates T482's check: `full_length_check` is `not_recorded`, so no
`tm_topology_check` row and no `topology_not_assessed` gene; the next real InterProScan run will make them.

**Verified.** `tests/test_annotation_secretion.py` (46: the classes, the usability gate at 0.79 and 0.80, another model or release, the statistics, the contract,
6 reconcile mutants caught), `tests/test_annotation_localization.py` (the ER rule, the rows end to end, a rule change annotating one protein alone, the
topology rows, the concordance, the partial counts; 7 source mutants of `localization.py` caught), `tests/test_gpi_proxy_calibration.py` (9: the reference-set rules on a
synthetic flat file, the statistics, the watchdog), the three tests that pin the vocabulary and threshold lists, `ruff` 0, web tests and build.

**Not verified.** A real InterProScan or DeepLoc run of the new code on a whole tree (the cached re-run is the check, as T482's); `topology_not_assessed` and the
`tm_topology_check` rows on a real run (Af293's record has no check; the unit tests use the stand-in's dropped and truncated topologies); SignalP was not run on the
reference set; no web view shows the new values (card T505).

**Commands.**
```bash
# the unit tests
PYTHONPATH=src python -m pytest -m "not integration" -q tests/test_annotation_secretion.py tests/test_annotation_localization.py tests/test_gpi_proxy_calibration.py
# the calibration (a maintainer's, about 30 minutes and 6 GB; the pinned file is fetched by hand, setup deletes it)
FUNSUITE_DEEPLOC2_ENV=$HOME/miniforge3/envs/funsuite-deeploc2 python tests/benchmark/gpi_proxy_calibration.py \
    --swissprot uniprot_sprot_fungi.dat.gz --work /tmp/gpi --negatives 300 --chunk 40 --write-record
# a sample
funsuite bgc-annotate results/GCF_000002655.1 --annotators interproscan_ingest,localization
```

