# T481 · Localisation: a partial-sequence flag for DeepLoc Fast, a classical secretion class, an ER-retention rule and a calibrated GPI proxy

**Status:** todo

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
