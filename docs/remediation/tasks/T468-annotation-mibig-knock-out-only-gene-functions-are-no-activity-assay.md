# T468 · Annotation: E1 is split into the level and the function that transfers (a MIBiG knock-out alone, a Swiss-Prot phenotype alone)

**Status:** done (t468-e1-split-level-and-function, wip 0a0084c5 and this commit; the split rule decided by the user, board decision 61: E1 from any experimental evidence of a fungal Swiss-Prot entry or a MIBiG gene at the E1 thresholds, reaction class, EC (the EC consensus's REF vote, P17 rule version 2) and reference product name only from a shown activity, GeneAnnotation.function_withheld saying why; Af293 A/B on cached rows with no DIAMOND search: E1 31 to 77 (46 in, none out), no role, class, flag or predicted-name change, 2 reaction classes gained from ECs with their own experimental evidence, 19 accepted ECs lost to the REF gate (ec_ref_require_shown_activity), 3 new P1 conflicts; full gates run by the orchestrator at merge; follow-up card T526)

**Feature:** BGC Annotate

BGC Annotate (Step 2), `reference_homology` · effort S once decided · found by T445 (decision 56, plan section 7 "Q3")

## Why this card exists

- T445 stopped a Swiss-Prot entry from being an E1 reference because of an experiment that shows cluster membership or a phenotype: only an experimentally evidenced *activity* gives E1, and "a knockout phenotype is not enough" for a regulator or a transporter (decision 56).
- MIBiG is read the old way. `refhits_db.parse_mibig` marks a reference `experimental` when its gene function carries any evidence method of the pinned schema (`gene/function.json`: `Activity assay`, `Heterologous expression`, `Knock-out`, `Other in vivo study`), all four treated as experiments. A `Knock-out` says that the gene is needed for a product, which is the cluster-membership evidence T445 removed from Swiss-Prot.
- Measured on the pinned MIBiG 4.0 (908 experimental proteins of 40,007): `Knock-out` alone 497, `Knock-out` with `Other in vivo study` 23, `Other in vivo study` alone 112 (together 632, 70 %); the methods that are assays or expression (`Activity assay`, `Heterologous expression`, alone or together) 276. On the Af293 tree of T445's measurement (31 E1 genes left): 4 rest on MIBiG alone, three of them on a `Knock-out` only (`AFUA_3G12890`, the has cluster's C6 transcription factor, `AFUA_3G12910`, its O-methyltransferase, and `AFUA_3G12960`, its P450), one has an `Activity assay` (`AFUA_8G00540`, psoA).
- The same reading is in two more places that do not give E1: the MIBiG category of a reference is a role vote (P1, E1 candidates only), and T276's known regulators (`resources/tf/known_regulators.tsv`) were chosen by "a FUNCTION comment with `ECO:0000269` that describes a regulator", whose rows are E3 and never E1, so their level does not move.

## Options

- **A (recommended).** A MIBiG gene function is experimental for E1 only when one of its methods is `Activity assay` or `Heterologous expression`. `Knock-out` and `Other in vivo study` stay on the reference as a qualifier (`experimental_claims`-style) and give E3, with the reason on the row and in the summary, as T445 does for Swiss-Prot. Cost: 632 of 908 MIBiG references stop being E1 references; 3 of the 4 MIBiG-only E1 genes of Af293 go to E3 (or E2 where a family and a competent site support it).
- **B.** Leave MIBiG as it is: MIBiG's curators tie a gene to a function with the chemistry of the knock-out's products, which is stronger than a Swiss-Prot sentence's. Cost: the audit's circularity (C03, C05) stays for the 70 %.
- **C.** Knock-out counts for the role vote (E3) and not for E1. Cost: the same as A for the level, plus a rule to keep.

## Do (once decided; A)

1. `refhits_db.parse_mibig`: `experimental` from the methods that are assays; the methods that are not are `experimental_claims` (`knock_out`, `other_in_vivo`) with the reason. Builder version 3 (users re-run `funsuite setup --tools refhits`), `ROWS_VERSION` 3.
2. `reconcile`: the withheld reason is already said in the gene's summary (T445's `e1_withheld`); MIBiG rows get the same qualifier.
3. Docs: spec §17 item 10, the data dictionary, README, CLAUDE.md; the movement table on Af293 (T445's script) and a check of the demoted MIBiG-only genes by hand.

## Verify

```bash
python -m pytest tests/test_annotation_refhits.py tests/test_refhits_claims.py tests/test_annotation_reconcile.py -q
```


## Outcome

### Decision (board decision 61, the user, 2026-10-29)

Not A, B or C of the options above. The user wrote "I think swiss-prot high similarity (restricted to fungi taxonomy) should give E1" and chose **"Split: level vs function"**:

1. **The level.** A hit at the E1 thresholds (identity >= 0.50, both coverages >= 0.80; P450 0.70; class-consistent; integrity competent or not applicable) to a reference with **any** experimental evidence of its function gives E1 again, as before T445: a Swiss-Prot entry with an experimentally evidenced claim of any category (`activity`, `activity_hedged`, `pathway_membership`, `phenotype`, `localisation`, `other`), a MIBiG gene function with any evidence method (`Activity assay`, `Heterologous expression`, `Knock-out`, `Other in vivo study`), a MITE experimental reaction code. A function that rests on similarity (`ECO:0000250`, `305`) never gives E1.
2. **The function.** A reaction class, an EC number (P17's REF family) and a reference product name (P18 rung N3) transfer **only from a shown activity**: a Swiss-Prot `activity` claim (all its ECs), else the ECs with experimental evidence of their own (T490 `ec_experimental`); a MIBiG gene function with `Activity assay` or `Heterologous expression`; MITE as before. An E1 gene whose references show none keeps the level and says why.

### What was built

- **`bgc_annotate/refhits.py`**: `EvidenceRules` (from `TOOL_DEFAULTS["bgc_annotate"]`: `ref_hit_e1_claim_categories`, `ref_hit_activity_claim_categories`, `ref_hit_activity_methods`, checked) and `reference_evidence(meta, rules)`, which turn the metadata a reference already carries (`experimental_claims`, `ec_experimental`, `experimental_basis`) into the row's `experimental` (the E1 level flag), `experimental_activity` (the function flag), `ec_transferable` and, on an E1 hit that shows no activity, `function_withheld` (the reason, in the record's words; it replaces T445's `e1_withheld`). The summary counts `genes_with_experimental_activity_hit` and `genes_with_e1_function_withheld`; `funsuite refhits` writes the new columns. `refhits_db.MIBIG_EVIDENCE_PREFIX` / `mibig_methods` share the MIBiG basis string between the builder and the reader.
- **No rebuild, no new search.** The rules are applied when the rows are read from the databases as builder version 4 made them (`funsuite setup` is not run again; the yaml header of `function_sentence_patterns.yaml` is left byte for byte because its sha256 is in every manifest). The annotator now has a **reading key** (`reading_parameters`: thresholds, `evidence_rules`, `rows_version` 4, `vocabulary_version`) and `ReferenceHomology.reread`, which reads a cached chunk's kept `diamond_<db>.tsv` again, as `dbcan` (T399) and `eggnog_mapper` (T478) do. The cache key keeps the tool run alone (DIAMOND's options, the databases, the builder, the taxon scope), so a cache written before this card is re-read when its tool run is this run's; a chunk whose tables are gone is searched again.
- **`reconcile.py`, policies 1.26.0** (P1): `e1_rows` are the level; `reaction_class` comes from the best E1 reference that transfers (`experimental_activity` or a non-empty `ec_transferable`), `GeneAnnotation.function_withheld` and a summary sentence say why an E1 gene has none; the class check still reads every EC the reference states (it vetoes and transfers nothing); the T445 `e1_withheld` note is gone. `ec_ref_require_shown_activity` in `THRESHOLD_KEYS` and `SWITCH_CARDS`.
- **`ec_consensus.py`, P17 rule version 2**: the REF family proposes only the best hit's `ec_transferable` ECs (switch `ec_ref_require_shown_activity`, true; a row with no such list proposes all its ECs, as before); a reference with experimental evidence whose ECs are not proposed is named in the gene's summary. **`product_names.py`**: rung N3 needs `experimental_activity`.
- **Contract**: `GeneAnnotation.function_withheld` (`models.py`, validator: only on an E1 gene without a reaction class), `web/src/types/bgc.ts`, `docs/data_dictionary.md` §8, vocabulary **1.16.0** (E1's definition). The web reads it in `utils/annotationRecord.ts` only (`functionWithheld`, `FUNCTION_WITHHELD_NOTE`, checked against spec P1) and the evidence drawer prints "No reaction class: <reason>. <note>" instead of "only an E1 reference gives one".
- **Not changed, on purpose**: P1's role votes from MIBiG categories (an E1 candidate of any method still votes); `p450`'s housekeeping classes (a curated list of references, read with the level flag as before T445); the patterns file and the E1 thresholds.
- **Docs**: spec §5 (E1), §6.2 P1, P17, P18, §17 items 5-7 and a new item 14, the data dictionary (`reaction_class`, `function_withheld`, `ec_rule_version`, P17, E1, the thresholds record), README, CLAUDE.md, the fixture README.

### Measured (Af293, whole tree `GCF_000002655.1`, 1,066 genes; 2026-10-29)

Base = main `294ba217`, branch = this commit, both on copies of the same tree with every other annotator from its cache. DIAMOND ran again on the branch (the copy kept no raw tables; 3 chunks, 1,065 proteins); a third copy with the branch's tables put under the old chunk ids and the branch code re-read them (**42 s for the whole step, DIAMOND not run, the evidence table byte for byte the search's**).

| | base | branch |
| --- | --- | --- |
| E1 / E2 / E3 / E5 | 31 / 15 / 983 / 37 | 77 / 9 / 943 / 37 |
| genes with a `reaction_class` | 25 | 27 |
| P1 conflicts | 3 | 6 |

- 46 genes enter E1 (40 from E3, 6 from E2), none leaves; **no role, class, flag or predicted product changes**. 47 genes carry `function_withheld` (44 of the 46 and the 3 MIBiG knock-out genes `AFUA_3G12890`, `AFUA_3G12910`, `AFUA_3G12960` that stayed). Of the 46: 37 rest on membership of a pathway or cluster (alone or with a phenotype, a localisation or other statements), 5 on a phenotype without it, 4 on a localisation alone (`AFUA_1G13210`, `AFUA_4G11240`, `AFUA_5G14610`, `AFUA_6G03580`); by role 19 transport, 12 regulation, 8 tailoring, 3 unknown_conserved, 2 scaffold_biosynthesis, 2 other_enzymatic. Gliotoxin's `gliZ`, `gliA`, `gliI`, `gliM`, `atrC`, `mdr3` and the *xan*, *fsq*, *crm* and *sph* cluster genes are E1 again, each with no reaction class and the reason.
- **Reaction classes: two gained**, `AFUA_3G03440` (`EC 7.-.-.-`) and `AFUA_5G00120` (`EC 1.-.-.-`), both from an EC number whose description tag has `ECO:0000269` on an entry whose only claims are pathway and phenotype: the "EC with its own experimental evidence" clause of the decision. None comes from a knock-out.
- **ECs: 19 genes lose an accepted EC**, none gains one: the REF family no longer proposes the ECs of a reference that shows no activity (e.g. `AFUA_8G00540` psoA, `AFUA_5G02640` xanE, `AFUA_6G09680` gliM, whose only second family was the best hit's EC from its own Swiss-Prot entry). With `ec_ref_require_shown_activity` false the ECs are exactly the base's; the other numbers do not change.
- Three new P1 conflicts (`AFUA_1G17270`, `AFUA_8G00490`, `AFUA_8G00590`): newly E1-level references whose EC contradicts the gene's class, counted E3 as always.

### Verify

```bash
python -m pytest tests/test_annotation_refhits.py tests/test_refhits_claims.py tests/test_annotation_reconcile.py tests/test_ec_consensus.py tests/test_product_name_rungs.py -q
npm --prefix web test
```

### Open (card T526)

The levers the user or the PI may want to move, each a `TOOL_DEFAULTS` line and no rebuild: whether `localisation` (and `other`) give the level (4 genes rest on it alone), whether the REF family needs a shown activity (19 ECs), whether an EC tag with experimental evidence of its own transfers on an entry that claims no activity (2 reaction classes of depth 1), and MIBiG's methods being read per gene, not per function.
