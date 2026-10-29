# T534 · AntiSMASH active-site finder as integrity evidence, and a class for an E1 Swiss-Prot activity reference the class map has none for

**Status:** done (t534-asf-integrity-and-reference-class, this commit; parts A and B built as code with tests: unit tier, ruff 0, web tests; Af293 A/B on the cached tree: 14 genes gain an integrity, 2 gain a class, no level or other role changes; NOT verified: a web render, a live antiSMASH run, an unrecognised sentence from a newer antiSMASH; the PI's table is `proposed` throughout and the review of the three data files is card T571)

**Feature:** BGC Annotate · `antismash_harvest`, `catalytic_integrity`, reconciliation · development plan §7 Q2 (the last two bullets) and the "issues the plan missed" table, row 2

Python · effort M (part A) and S plus PI review (part B) · after T438 · decision 56 (Q2)

## Why this card exists

T438 lets a characterized reference give E1 whatever the integrity says, as long as no catalytic site is destroyed. Two things the plan's Q2 names are not built:

- **A. The antiSMASH active-site finder (`--asf`) as integrity evidence.** No T277 rule covers an NRPS or PKS domain, so the PKS and NRPS genes of a BGC are `not_assessed`. antiSMASH 8.0.4
  records the active-site checks in its JSON (`antismash.modules.active_site_finder`), per domain; the "scaffold matched GSSS" line of a KS is a separate qualifier. Ingest them as
  `integrity_status` rows with `method: upstream:antismash-asf@<version>`, per domain; an unrecognised message fails loudly; A domains stay `not_assessed`. T267's harvest reads the JSON.
- **B. A class for an E1 reference the class map has none for.** 79 of the 181 Af293 genes that enter E1 under T438 have no protein class (gliT, `AFUA_2G17580` scytalone dehydratase, the
  ergot-alkaloid enzymes easA, easG ...), so their role stays `unknown_conserved` with level E1. The plan: first through the reference's EC, then through a PI-signed
  `resources/refhits/reference_name_to_class.tsv`, seeded from gliK, gliT, ayg1, arp1, tpcI, tpcK, tpcL and helE; the pipeline emits the list of unmapped entries. **The table is the PI's**
  (curation_status `proposed` until signed), so only the code path, the seed and the unmapped report are this card's; no class is given from an unsigned row.

## Do

1. Part A: read `modules["antismash.modules.active_site_finder"]` per record in `antismash_harvest`; map each message to an `integrity_status` label through a documented table (a state
   per domain); record the antiSMASH version; reconciliation reads the rows beside T277's (policies version bump; vocabulary if a feature type changes). An unrecognised message is an error.
2. Part B: the table, its loader (the sha256 in `reconciliation_version`), P1's use of it for an E1 Swiss-Prot reference with a shown activity and no class, `GeneAnnotation` unchanged (a class
   only), the unmapped list in the report's summary. The role the class gives is the class map's own (T348's review applies).
3. Tests, spec, data dictionary, Af293 A/B (genes that gain a class or an integrity, and their roles).

## Verify

```bash
python -m pytest tests/test_annotation_reconcile.py tests/test_annotation_harvest.py -q
```

## Outcome

Built on 2026-10-29 on `t534-asf-integrity-and-reference-class` (off `origin/main` `1797e4c6`). Policies **1.30.0**, vocabulary **1.19.0**, class map **1.6.0** (numbers held for the card by the
orchestrator: main is 1.28.0 and 1.18.0 until T539, which takes 1.29.0). Spec: `docs/bgc_annotate.md` §4.1, §4.4, §6.2 (P1, P16), §7, §11 item 7, §16, §23 items 19 and 20; the data dictionary
§8.B (`integrity`), §8.E (`metadata.reconciliation.reference_class`), §8.J (the vocabulary version, `integrity_status`).

**Part A.** `bgc_annotate/antismash_asf.py` and `antismash_asf_messages.yaml`: every sentence the twelve analyses of antiSMASH 8.0.4's `--asf` can write (read from `analysis.py` in the
`funsuite-antismash` env), the domain it is written on and its meaning (`check`, `inconclusive`, `prediction`, `not_ingested`). `antismash_harvest` writes one `integrity_status` row per
PKS-type domain with a residue check (`<aSDomain>:<state>`, `upstream:antismash-asf@8.0.4`, the KS/AT scaffold half a qualifier); a sentence the table does not list for its domain raises
`UnrecognisedActiveSiteMessage` and the annotator fails, naming it. P450 sentences are recognised and left to `catalytic_integrity` (a second `PF00067` source would override its verdict by
severity); A domains are not checked by the finder and stay `not_assessed`. Reconciliation: P16 `asf.integrity_domains` (KS, AT, ACP, TE) decides which degraded domain counts toward the gene's
`integrity` and blocks E1; `GeneAnnotation.integrity` may be set by `antismash_harvest` alone (models.py).

**Part B.** `bgc_annotate/reference_class.py`, P1 `class_from_reference`, the class map's `ec_defines` and `resources/refhits/reference_name_to_class.tsv` (eight seeds, all `proposed`): see
`docs/bgc_annotate.md` §6.2 P1 and §23 item 20. No class comes from an unsigned row (a mutant test keeps it so); the unmapped entries are in `metadata.reconciliation.reference_class`.

**Af293 A/B** (`GCF_000002655.1`, 1,066 genes; base main `1797e4c6` against this branch on a copy of the same T540-era tree, `reference_homology`, `tcdb` and `p450` re-run once by the base because
their cache key had moved, then every other annotator read from its cache on both sides; no tool but DIAMOND ran): levels unchanged (E1 244, E2 10, E3 775, E5 37). **14 genes gain an integrity of
`competent`** (13 PKS genes and gliP), `e1_without_integrity_check` 167 to 157, 9 of 53 BGCs change `integrity_fraction`, five genes carry the note of a degraded KR or DH. **72 E1 genes have no
class** (the card's 79 was counted on an earlier tree); **2 gain one by the EC route**: `AFUA_5G00130` (afumC) `glycosyltransferase`, role `unknown_conserved` to `tailoring`, and `AFUA_8G00360`
(cwhA) `peptidase`, role to `other_enzymatic`. 70 stay without (68 unmapped entries), the eight seeds among them; the name table gives nothing (nothing signed) and would name 1 gene (ayg1,
`alpha_beta_hydrolase`) once signed.

**For the PI** (card T571): sign or correct the eight rows, review the five `ec_defines` groups and P16's `integrity_domains`, and name a class (or add one to the class map) for the seven seeds no
class fits.

