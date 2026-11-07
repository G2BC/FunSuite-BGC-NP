# T735 · Compound stems: a pinned second source for the pathway intermediates the curated tables do not name

**Status:** todo

**Feature:** BGC Annotate · naming · split off T512 part 2 (2026-11-07)

Python · effort S · depends on: T512 part 2 (the list is built by `build_compound_stems.py` from the curated tables) · spec `docs/bgc_annotate.md` §6.2 P18, §29 items 7 and 14

T512 widened `mibig_compound_stems.yaml` to 828 stems from MIBiG 5.0rc1 and FunBGCs. The curated tables name compounds and a few pathway products, not the intermediates of a pathway, so
three of the five intermediates the original card names are still allowed in a predicted name: **tryprostatin** (only spirotryprostatin and cyclotryprostatin are stems), **versiconal**
and **fumagillol** ("5-dehydro-6-demethoxyfumagillol dioxygenase", "versiconal hemiacetal acetate reductase" are refused today only by N1's `n1_specific_ecs`; an N3 name at R0 and an N6 name can
still carry them).

Task: add a recorded, pinned second source of compound names to the script, as the original card asked: KEGG COMPOUND names of the secondary-metabolite maps the KO specificity table already uses
(`resources/kegg/build_ko_specificity.py`; flagged for decision 13 like the KEGG files), or NPAtlas (its licence and a pinned release). It is a maintainer script reading a pinned download
(`funsuite setup` downloads, nothing at run time): record the source, release, sha256 and size in `mibig_compound_stems.yaml`, its licence in `docs/third_party_licenses.md` and `NOTICE`,
and count how many of the 40 ENZYME, 72 KO and 191 Swiss-Prot names T512 newly refused it changes. Then re-run the Af293 evaluation of P18 under T441's hold-out mode (part 1 of T512) and check the
acceptance: no predicted name carries a compound or intermediate name outside N1's scaffold rule and N3 at R0.
