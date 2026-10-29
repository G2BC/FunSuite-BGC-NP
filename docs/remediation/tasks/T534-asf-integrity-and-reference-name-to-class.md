# T534 · AntiSMASH active-site finder as integrity evidence, and a class for an E1 Swiss-Prot activity reference the class map has none for

**Status:** todo (split off T438; the second part is the principal investigator's table)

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
