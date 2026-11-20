# T735 · Compound stems: a pinned second source for the pathway intermediates the curated tables do not name

**Status:** done (part A: branch `t735a-kegg-compound-stems`, merged; part B: branch `t735b-npatlas-compound-stems`, one commit on `origin/main` 65c7c282; NPAtlas v2024_03 built as decided after the maintainer's licence statement of 2026-11-20, list 1.3.0 with 6,703 stems and none of the 1,576 lost, the nine further words the user added to `GENERIC` on 2026-11-20 included; the ladder replay on the kept 368-Starship batch with BOTH sources changes 0 predicted names against the base (1 against the list before either source, the aerobactin name of part A) and no role, level or protein class; unit tests of the script and the list pass; Af293 acceptance of T512 part 1 unverified: no Af293 tree with BGC Annotate's evidence is kept on this Mac)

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

## Measured (2026-11-11, read-only, base `a39796ac`)

The two sources were measured without building anything. Each source's names went through `build_compound_stems.py`'s own `stems_of`, with
no new rule. The product-name ladder was then replayed on the kept 368-Starship batch (25,294 genes, about 90 s a version, nothing written).
The study's report, downloads and scripts are kept in `~/funsuite-batch/t735-study/` (`REPORT.md`) on the maintainer's Mac.

| | (a) KEGG COMPOUND | (b) NPAtlas |
|---|---|---|
| Licence, read 2026-11-11 | "copyright Kanehisa Laboratories"; "Non-academic use of KEGG requires a commercial license"; the REST API is "only for academic use by academic users" (https://www.kegg.jp/kegg/legal.html, https://www.kegg.jp/kegg/rest/). The same terms as the KEGG files already committed (decision 42, flagged for decision 13) | "licensed under a Creative Commons Attribution-Noncommercial 4.0 International License" (https://www.npatlas.org/terms, DB version 2024_09; Zenodo 10.5281/zenodo.13756408 `cc-by-nc-4.0`). Older releases' Zenodo records (v2024_03, 10.5281/zenodo.8144459, and before) say `cc-by-4.0`; the site's terms do not mention them |
| Pin | Not by release. The sha256 of each REST answer plus the "Release 120.0, October 1, 2026" line of `relnote.html`, as T493 pins `ko_specificity.tsv`. A later run reads other bytes (`br08901` already differs from T493's of 2026-10-28) | By Zenodo DOI: v2024_09 TSV 33,324,847 bytes, v2024_03 TSV 33,253,716 bytes |
| Names kept | Compounds only on secondary-metabolite maps (52 maps; R1's rule of the KO table applied to compounds), first name only | Fungal compounds |
| New stems over the 828 | 752 | 5,190 (74 of them occur in any protein name) |
| tryprostatin / versiconal / fumagillol become stems | all three | tryprostatin only (the builder's one-word filter drops "versiconal hemiacetal acetate" and the fumagillol variants) |
| Risky stems | `amino`, `amine`, `hydroxyurea`, `methylmalonyl` (added to `GENERIC`, they refuse nothing) | `peptide` (fails the existing test that no name a table writes carries a stem), `structure`, `orotidine`, `ceramide`, `resorcinol` |
| Further names refused (ENZYME / KO / Swiss-Prot) | 320 / 526 / 96 | 49 / 81 / 92 |
| Of T512's newly refused 40 / 72 / 191, refused by this source alone | 0 / 1 / 0 | 1 / 2 / 1 |
| Batch names changed | **1** with the four `GENERIC` words (23 without them): "aerobactin siderophore biosynthesis IucA/IucC-like domain-containing protein" becomes "PTHR34384 family protein" | 1, harmful: "orotidine-5'-phosphate decarboxylase" becomes "uridine monophosphate synthetase" |

In every variant no gene changed role, level or protein class (names are read by nothing else). Without the narrowing, all KEGG
secondary-map names changed 161 batch names for the worse ("serine/threonine-protein kinase", "pyruvate decarboxylase").

Findings that change the task:
- The batch cannot show a gain. No predicted name in it carries tryprostatin, versiconal, fumagillol, fumitremorgin or chanoclavine, and only
  1 gene is named at N3. The acceptance line already holds there. Af293, which has the fumagillin and fumitremorgin clusters, was not run: no
  Af293 tree with BGC Annotate's evidence is kept on this Mac.
- The card's example "5-dehydro-6-demethoxyfumagillol dioxygenase" is not fixed by either source. The stem test matches whole words and
  `demethoxyfumagillol` is no stem, so N1's `n1_specific_ecs` keeps refusing it. Stems do refuse "versiconal hemiacetal acetate reductase"
  and "tryprostatin B synthase" (KEGG both, NPAtlas the second only).
- `tests/test_product_name_rungs.py` pins the versiconal gap today. A build flips that assertion.

## Decision needed

- **A. KEGG COMPOUND, narrowed:** compounds only on secondary-metabolite maps, first name only, and `amino`, `amine`, `hydroxyurea`,
  `methylmalonyl` added to `GENERIC`.
  - It is the only source that covers all three intermediates.
  - It adds no new licence class, but a fourth KEGG-derived file joins the decision-13 review.
  - The build touches `build_compound_stems.py`, `mibig_compound_stems.yaml` (1.2.0, about 1,576 stems, none lost),
    `tests/test_product_name_rungs.py`, `NOTICE`, `docs/third_party_licenses.md`, `docs/bgc_annotate.md` §29 and this card.
  - No cache key changes; only the first part of `reconciliation_version` moves.
- **B. NPAtlas v2024_03:** the last release whose Zenodo record says CC BY 4.0, after the curators confirm it. It covers tryprostatin only.
- **C. No new source:** close this card. N1's `n1_specific_ecs` already refuses the enzyme names that carry these intermediates, and the
  batch meets the acceptance line. The T512 acceptance line is amended to say so.

Recommendation: **A.** The cost is one maintainer script run and one more KEGG file under a review that is already open. It closes a gap
that genome inputs with these clusters can hit, even though this batch does not. C is the choice if no further KEGG-derived file is wanted
before decision 13 is settled.

## Decided (the user, 2026-11-12)

**A and B: both sources.**

- **A, KEGG COMPOUND narrowed, as measured:** compounds of the 52 secondary-metabolite maps only, first name only, and `amino`, `amine`,
  `hydroxyurea`, `methylmalonyl` added to `GENERIC`. Pinned as T493 pins `ko_specificity.tsv` (the sha256 of each REST answer and the
  release line of `relnote.html`), recorded in `NOTICE` and `docs/third_party_licenses.md`, and flagged for decision 13 like the other KEGG
  files. It can be built now.
- **B, NPAtlas v2024_03** (Zenodo 10.5281/zenodo.8144459, TSV of 33,253,716 bytes, pinned by DOI and sha256): built only after the NPAtlas
  curators confirm that this release is under CC BY 4.0, which its Zenodo record says and the site's terms do not mention. FunSuite asks no
  one: the question is put to the curators by the maintainers, and the answer is recorded in this card and in
  `docs/third_party_licenses.md`. Without it, A is built alone.
- **What B's build must handle, from the measurement above:** `peptide` would fail the test that no name a table writes carries a stem, and
  `structure`, `orotidine`, `ceramide` and `resorcinol` are not compound stems, so all five go to `GENERIC`. That also prevents the one
  harmful batch change ("orotidine-5'-phosphate decarboxylase" becoming "uridine monophosphate synthetase").
- **Licence answer (the user, the maintainer, 2026-11-20), recorded here and in `docs/third_party_licenses.md` and `NOTICE`:** "it is CC BY 4.0. continue with the development". The
  maintainer's statement is that NPAtlas v2024_03 (Zenodo 10.5281/zenodo.8144459) is under CC BY 4.0, which is what that Zenodo record's licence field says (`cc-by-4.0`, read again
  2026-11-20 through Zenodo's API: title "The Natural Products Atlas - data download", version v2024_03, creators Jeffrey A. van Santen, Roger G. Linington and NP Atlas Contributors); the current release, 2024_09
  (Zenodo 10.5281/zenodo.13756408), is CC BY-NC 4.0 and is NOT used. Nothing here says the NPAtlas curators wrote or confirmed anything: the statement is the maintainer's.
- **Nine more `GENERIC` words (the user, 2026-11-20), verbatim: "ok. add them"**, answering the recommendation to ignore all nine that B's first footprint showed: `striatin`, `plastin`, `emerin` (protein-family homonyms of a fungal compound),
  `cerebroside`, `wyosine`, `pyrrolysine` (primary metabolism) and `naphthalene`, `styrene`, `pyrogallol` (substrates that name degradation enzymes). Done as a second commit on the same branch (see "Outcome, part B").
- **The two sources were measured one at a time, never together.** The build replays the product-name ladder on the kept 368-Starship batch
  with both, by the method of `~/funsuite-batch/t735-study/`, and reports every changed name. It flips the versiconal assertion of
  `tests/test_product_name_rungs.py` (A covers versiconal; B does not).

## Outcome

**Part A is built (2026-11-12, branch `t735a-kegg-compound-stems`).** `build_compound_stems.py` gains a third name source, KEGG COMPOUND, and `mibig_compound_stems.yaml` is version 1.2.0.

- **The source.** Five KEGG REST answers read on 2026-11-11 (`info/kegg`, `relnote.html`, `get/br:br08901`, `link/compound/pathway`, `list/compound`), kept in the build cache `--kegg-cache`
  (required; a re-run is offline and writes the same bytes, built twice and compared). The names are the **first name** of each compound whose KEGG maps, overview maps aside, are all
  secondary-metabolite maps (R1 of `ko_specificity.tsv` applied to compounds, through `build_ko_specificity.secondary_metabolite_maps`: 52 maps, less the shared map 00900): 2,328 of 19,689
  compounds, 748 new stems over the 828 (785 stems, 37 already in the list). `amino`, `amine`, `hydroxyurea` and `methylmalonyl` joined `GENERIC`. The build stops if KEGG no longer gives
  `tryprostatin`, `versiconal` and `fumagillol` as stems, if a map or category of the hierarchy is missing, if a compound is on a map the hierarchy does not place or is not in `list/compound`.
- **Pinned as T493 pins `ko_specificity.tsv`:** `source.kegg` records the KEGG Release line (Release 120.0, October 1, 2026), the day (2026-11-11), `info/kegg`'s compound and pathway lines and, for each answer, its
  URL, sha256, size and lines (`list/compound` 990,277 bytes, 19,689 lines, `c9c37544...`; `link/compound/pathway` 494,925 bytes, 19,797 lines, `59051463...`; `get/br:br08901` 25,937 bytes, 661 lines, `33c9a2ef...`;
  `relnote.html` 87,319 bytes, `200aa046...`, the same as T493's; `info/kegg` 811 bytes, `a1f1385f...`). KEGG has no release to pin: a later run reads other bytes (`br08901` already differs from T493's of
  2026-10-28), so only the cache reproduces a build. No new KEGG request was made: the answers are the ones the study of 2026-11-11 saved (one request every 2 s, a generic client name, no personal data),
  copied into the cache layout after checking each against the study's log (size, sha256, lines).
- **Licence.** KEGG's terms read again on 2026-11-11 ("KEGG is an original database product, copyright Kanehisa Laboratories."; "Non-academic use of KEGG requires a commercial license"; the REST API "only for academic use by
  academic users"; the page is silent on copying), unchanged from 2026-10-21. A fourth KEGG-derived file, committed on the terms of `primary_metabolism_kos.yaml` (decision 42) and **flagged for decision 13**: `NOTICE`,
  `docs/third_party_licenses.md` (row of `resources/naming/`), the file's own header, `docs/bgc_annotate.md` section 29 items 7 and 17, `CLAUDE.md`.
- **Measured on the built list.** Names newly refused beyond version 1.1.0: ENZYME 320 of 7,010 (N1), KOfam 526 of 28,453 rows (N5), Swiss-Prot Fungi 96 of 38,451 (N3 away from R0) (`Tryprostatin B synthase ftmB`,
  `Tryprostatin B 6-hydroxylase ftmC`), the numbers the study measured. **Replay of the product-name ladder on the kept 368-Starship batch** (25,294 genes, `runner._reconcile` over the kept evidence tables, the study's
  replay script run once at the base commit `fbb369ef` and once on this branch, one CPU each, nothing written in the batch): exactly **1 predicted name changes**, SSB000598.1_g00370, `aerobactin siderophore biosynthesis IucA/IucC-like domain-containing protein` (N6)
  -> `PTHR34384 family protein` (N6c); **0 genes change in role, level or protein class**; the rung counts are the study's (N0 1,544, N0b 68, N1 155, N2 28, N3 1, N4 1,647, N5 318, N6 5,727, N6c 623, none 15,183).
  No predicted name of the batch carries tryprostatin, versiconal, fumagillol, fumitremorgin or chanoclavine, before or after.
- **Tests** (`tests/test_product_name_rungs.py`): the versiconal gap assertion and the tryprostatin one flipped to refusals; the widened-list test pins version 1.2.0, the three intermediates, the refusal of "versiconal hemiacetal acetate
  reductase", "tryprostatin B synthase", "fumagillol synthase" and the names of primary metabolism that stay allowed ("pyruvate decarboxylase", "serine/threonine-protein kinase", "copper amine oxidase", "methylmalonyl-CoA mutase");
  a synthetic KEGG cache (no request: `urlopen` is made to fail) tests the first-name rule, the secondary-only rule, the overview and shared maps, each stop of the build, the sha256/bytes/lines record and the script end to end.
- **What stays unverified.** (1) The acceptance of T512 part 1 on *A. fumigatus* Af293 under T441's hold-out mode ("no predicted name carries a compound or intermediate name outside N1's scaffold rule and N3 at R0"):
  no Af293 tree with BGC Annotate's evidence is kept on this Mac, so only the batch was replayed, and the batch holds none of the intermediates in a name (it can show no gain). (2) The card's example "5-dehydro-6-demethoxyfumagillol
  dioxygenase" is not fixed by a stem (the stem test matches whole words and `demethoxyfumagillol` is none); it stays refused by N1's `n1_specific_ecs` alone.
- **Part B** was waiting for the licence answer when part A merged; it is built, see "Outcome, part B" below.

## Outcome, part B

**Part B is built (2026-11-20, branch `t735b-npatlas-compound-stems`).** `build_compound_stems.py` gains a fourth name source, NPAtlas v2024_03, and `mibig_compound_stems.yaml` is version 1.3.0 (6,703 stems; the
1,576 of version 1.2.0 are all kept, 5,127 are new; the first build of the day gave 6,712 / 5,136 before the nine words below went to `GENERIC`).

- **Licence.** Answered by the maintainer on 2026-11-20: "it is CC BY 4.0. continue with the development" (see "Decided"). Recorded in `docs/third_party_licenses.md` (the row of `resources/naming/`), `NOTICE` (a new
  NPAtlas entry with the attribution), the list's own header and `source.npatlas`, and stated as the maintainer's statement matching Zenodo's `cc-by-4.0` field; the current release 2024_09 (CC BY-NC 4.0) is not used. The two papers the
  Zenodo record asks to cite are in all four places (Crossref-checked on 2026-11-20): van Santen et al., *Nucleic Acids Research* 2022, 50(D1):D1317-D1323, DOI 10.1093/nar/gkab941, and *ACS Central Science* 2019, 5(11):1824-1833, DOI 10.1021/acscentsci.9b00806.
- **The source.** `--npatlas-tsv` (required, like `--kegg-cache`) is the pinned download: Zenodo 10.5281/zenodo.8144459, `np_atlas_2024_03.tsv`, 33,253,716 bytes, sha256
  `c3075b3c4f1ea9e6774540a37798809dbcdc55e6487ad787e0bc4b7311de4b3e`, md5 `c3095777d62acb660298a0c589437de7` (Zenodo's own, checked as well): the script stops on any other bytes. The file used is the one the 2026-11-11 study
  downloaded (`~/funsuite-batch/t735-study/downloads/npatlas/v2024_03/`), whose size and md5 equal the Zenodo record's (read again through the API on 2026-11-20); nothing was downloaded for this build. The names are every name
  (`compound_names` split at `; `) of the 22,942 compounds whose `origin_type` is `Fungus` (36,395 compounds in the file, 36,396 lines): 22,308 names, 5,658 stems, 5,127 in no other source. The list records source, release, DOI, licence, sha256,
  md5, size, lines, counts and citations under `source.npatlas`. The build reads the curated tables and the saved KEGG answers as for part A and first reproduced list 1.2.0 byte for byte (same tables' sha256, same KEGG answers: no diff).
- **GENERIC.** `peptide`, `structure`, `orotidine`, `ceramide` and `resorcinol` (the user's decision of 2026-11-12) and, from B's first footprint, `striatin`, `plastin`, `emerin`, `cerebroside`, `wyosine`, `pyrrolysine`, `naphthalene`, `styrene` and `pyrogallol` (the user, 2026-11-20: "ok. add them"; the version stays 1.3.0, which was unreleased, and no test pins another). The list was rebuilt twice (identical bytes) from the same KEGG cache and NPAtlas file; no stem of 1.2.0 is lost and the nine are not stems. The names each of the first five keeps allowed, from the corpora: "nonribosomal peptide synthetase", "glutaminyl-peptide cyclotransferase",
  "structure-specific endonuclease subunit SLX4", "orotidine-5'-phosphate decarboxylase", "ceramide glucosyltransferase", "resorcinol 4-hydroxylase"; the nine keep "Striatin Pro11", "plastin-1", "Lap-Emerin-Man domain protein 2", "cerebroside-sulfatase", the tRNA(Phe) wyosine enzymes, "pyrrolysine--tRNA(Pyl) ligase", "naphthalene 1,2-dioxygenase", "styrene monooxygenase" and "pyrogallol 1,2-oxygenase".
- **Measured on the built list** (no pipeline run; ENZYME 04-Nov-2026, 28,453 KOfam definitions, Swiss-Prot Fungi 2026_03, whole-word match). **Further names refused (ENZYME 7,010 / KO 28,453 / Swiss-Prot Fungi 38,451) by B on top of A: 15 / 32 / 45**
  (26 / 47 / 47 before the nine words went to `GENERIC`; the study measured B alone, before the first five did: 49 / 81 / 92); against list 1.1.0, A and B together 335 / 558 / 141. Of the 5,127 new stems, 43 occur in any protein name.
  **Replay of the product-name ladder on the kept 368-Starship batch with both sources** (25,294 genes; the study's `replay_names.py` over `runner._reconcile` on the kept evidence tables, no `python -I`, the base commit `65c7c282` in a detached
  worktree and the branch with the nine words in `GENERIC` (6,703 stems), one CPU each, ~60-100 s a version, nothing written in the batch; run before and after the nine words, the same result): **0 predicted names change** between base (list 1.2.0, A) and branch (1.3.0, A + B), **0 genes change in role, level or protein class**, the rung counts are identical
  (N0 1,544, N0b 68, N1 155, N2 28, N3 1, N4 1,647, N5 318, N6 5,726, N6c 624, none 15,183); the orotidine case, SSB0005289.1_g00010, keeps `orotidine-5'-phosphate decarboxylase` (rung N1). Against list 1.1.0 (neither source) exactly 1 name
  changes, the aerobactin one part A reported, so **A + B together change 1 of 25,294 names**, none other, no role, level or class. The batch holds no name that carries an NPAtlas compound, so it can show no gain.
- **Tests** (`tests/test_product_name_rungs.py`, 171 tests): the list is version 1.3.0 with more than 6,000 stems and the NPAtlas record, the licence statement and the citations in the committed file; NPAtlas-only stems refuse "amichalasine biosynthesis protein",
  "chilenopeptin synthetase" and "aspersteroid A hydroxylase"; the fourteen generic words are no stems, the six real names above and sixteen names that carry the nine words stay allowed, and a test pins the nine as sorted `GENERIC` words that give no stem (the existing test that no name a table writes carries a stem still passes); a synthetic NPAtlas table (no network)
  tests the fungal-only reading, the split at `;`, the blank piece, the pin check (other bytes, other size, a missing file, a table without the columns or without a fungal compound), `--npatlas-tsv` being required and the script end to end.
- **What stays unverified.** (1) The T512 part 1 acceptance on *A. fumigatus* Af293 under T441's hold-out mode: no Af293 tree with BGC Annotate's evidence is kept on this Mac, so only the batch was replayed (it can show no gain). (2) The list is
  `curation_status: auto`; the PI has not reviewed it.
- **Decided (the user, 2026-11-20, "ok. add them").** B's first footprint held nine words beyond the five that look like ordinary protein vocabulary (`striatin`, `plastin`, `emerin`, `cerebroside`, `wyosine`, `pyrrolysine`, `naphthalene`, `styrene`, `pyrogallol`; they refused 26 ENZYME, 47 KOfam and 47 Swiss-Prot names away from R0, e.g. "Striatin Pro11", "plastin-1", "naphthalene 1,2-dioxygenase"). All nine are in `GENERIC` now.
