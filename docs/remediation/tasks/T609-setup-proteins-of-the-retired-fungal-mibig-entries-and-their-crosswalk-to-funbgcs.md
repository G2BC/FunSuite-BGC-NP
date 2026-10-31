# T609 · Setup: proteins of the retired fungal MIBiG entries (from NCBI) and their place in the FunBGCs crosswalk

**Status:** done (branch `t609-retired-mibig-crosswalk`, this commit; builder 3; 125 retired fungal entries translated from NCBI nuccore with a live setup-style build in a scratch root, pinned by content, offline rebuild byte-identical; unit tier green, ruff 0; the main checkout's `third_party/curated_bgc` is NOT rebuilt: the user runs `funsuite setup --tools curated_bgc`)

**Feature:** setup · `curated_bgc` · curated pack 2026-10-30, lane Curated

Python · effort M · depends on: T596 (the tables), T491 (`ncbi_nuccore.locus_proteins`, the NCBI route and the content-manifest mechanism it follows)

## Why this card exists

T596's card text asks for a crosswalk between FunBGCs entries and MIBiG entries "active and retired", and its tables carry every retired entry (125 fungal ones; 108 hold structures, 237 compounds, with their retirement reasons; `donor: false`). The crosswalk could only be built for the active ones, because **no pinned protein set holds a retired entry's proteins** (measured 2026-10-30):

- `refhits` indexes the active fungal entries only (451 entries with proteins in `mibig.faa`; its manifest leaves the retired ones out and counts them);
- MIBiG 4.0's protein FASTA (`mibig_prot_seqs_4.0.fasta`, 2,636 entries) holds none of the 125 fungal entries that 5.0rc1 retires (0 of 125, all 125 are retired in 4.0 too);
- the other offline route, the shared nucleotide record, links only 15 of the 125 to an active fungal entry (the retired gliotoxin BGC0000361 is on `AAHF01000006.1`, a contig of the Af293 assembly, while the active BGC0003307 is on `AY838877.1`); `see_also` names a related entry for 20 of them.

So a retired entry can be found today only through its name or its compounds, which is T597's and T600's business, not a gene-level link. The absence of a crosswalk row for a retired entry is therefore not "no counterpart".

## Task

1. Translate the loci of the 125 fungal retired entries with the route T491 built for the active entries MIBiG 4.0's FASTA does not cover (`ncbi_nuccore.locus_proteins`, NCBI E-utilities at setup only, at most 3 requests a second, `FUNSUITE_NCBI_EMAIL` / `FUNSUITE_NCBI_API_KEY` when set), keeping the cache so a second setup asks NCBI nothing. An entry "spread over multiple contigs" has several loci; an entry whose locus cannot be translated cleanly (a single-gene reference, missing gene annotations, a CDS cut by the locus boundary) is kept with the reason, never dropped silently.
2. Pin the result by content like `resources/refhits/mibig_5.0rc1_fungi.tsv` (entry, loci, record version, protein count, sha256 of the sorted sequences), committed, and refuse any difference at setup. The pins live beside the T596 pin files; `build_mibig5_manifest.py` is the pattern.
3. Put the retired proteins in a database of their own (`mibig_retired.faa` / `.dmnd` in the `curated_bgc` root), **never in `refhits`' `mibig` database**: that one feeds BGC Annotate's donors and every retired entry is `donor: false`.
4. Search the FunBGCs proteins against it with T596's parameters and add rows to `crosswalk.tsv` with `mibig_status: retired` (the column exists since T596), ranked beside the active partners of the same FunBGCs entry; `MibigEntry.proteins` and `protein_source` are filled for the retired entries. Bump `BUILDER_VERSION` (the pre-flight then asks for setup again).
5. Document in `docs/data_dictionary.md` §15.H that a retired partner is a dictionary and corroboration partner only.

## Acceptance

1. Every one of the 125 fungal retired entries has proteins, or a recorded reason why not, in `mibig_entries.jsonl`.
2. FBGC00058 (gliotoxin) lists BGC0000361 (retired, two compounds) among its partners with `mibig_status: retired`, if its translated locus shares the genes (to be measured; the relation is whatever the search gives).
3. `donor` is still `false` for every retired entry, and no retired protein is in `third_party/refhits/`.
4. Offline re-run of setup from the cache gives identical sha256.

Verify: `python -m pytest -m "not integration" -q`; `funsuite setup --tools curated_bgc` once with network, then offline.

## Outcome

**Built.** `curated_bgc/retired.py` (translation, content manifest, NCBI cache, FASTA), `resources/curated_bgc/mibig_5.0rc1_retired_fungi.tsv` (the pin: 125 entries, force-added because `.gitignore` ignores `*.tsv`) and its maintainer script `resources/curated_bgc/build_retired_pins.py` (`--cache DIR`, `--check`); `build.py` (BUILDER_VERSION 2 -> 3: translates the retired entries with `ncbi_nuccore.locus_proteins`, refuses any difference from the pin (`RetiredContentMismatch`), writes `mibig_retired.faa` (a checksummed table) and `mibig_retired.dmnd` (must exist), searches the FunBGCs proteins against it with T596's parameters, fills `MibigEntry.proteins` / `protein_source`); `crosswalk.build_rows(mibig_status_of=)` (rows with `mibig_status: retired`, ranked with the active partners of the same FunBGCs entry; the manifest adds `pairs_by_status`, `retired_entries_with_any_partner`, `counts.mibig_retired`); `ncbi_nuccore.NuccoreUnavailable` (a server that does not answer is never recorded as a result about an entry). `docs/data_dictionary.md` §15.A/H/I and the new §15.M, README, CLAUDE.md and `docs/third_party_licenses.md` follow.

**One change outside setup, on purpose:** `bgc_annotate/curated_match.py` `ReferenceCatalog.locus_partners_of_funbgcs` now returns the rows of ACTIVE MIBiG entries only. Without it the new retired rows would have attached records, counted toward a supercluster and changed T600's results; a retired entry is a dictionary and corroboration only (D-C3). A unit test pins it.

**Measured** (live build of the card's own `build_installation`, scratch root `FUNSUITE_CURATED_BGC_DIR`, MIBiG/FunBGCs/PubChem files copied read-only from the host's `third_party/curated_bgc/cache`, host `refhits` and `taxdump` read-only, DIAMOND 2.2.8, 4 threads; NCBI E-utilities fetched live, 122 requests, about 2.5 minutes for the pin script, the same for setup):

1. **Every one of the 125 fungal retired entries has proteins or a recorded reason**: 65 with proteins (469 proteins), 60 without, each with its `note` in the pin: 45 whose NCBI record has no CDS feature in the locus (the `Missing gene annotations` retirements), 9 whose accession NCBI does not serve (7 assembly `GCA_...` ids, `XXX`, `N/A`), 2 refused with an HTTP status, 2 with `genes.to_add` (MIBiG's own translation, not reproducible) and a record with no CDS, 1 a comma-separated list of accessions in one field and 1 whose only CDS was cut by the locus boundary; 7 of the 65 with proteins also say what was left out (CDS cut by the boundary or pseudo). No entry has several loci in the pinned archive (the 19 "spread over multiple contigs" name one each).
2. **FBGC00058 (gliotoxin) lists BGC0000361 (retired, two compounds)** as rank 2 beside the active BGC0003307 (rank 1, 12 of 12 genes): `overlapping_locus`, 10 shared genes of 12 and 13, mean identity 99.19 %.
3. **`donor` is `false` for all 125** and **0 retired lines are in the host's `third_party/refhits` `mibig.faa` / `mibig.refs.tsv`**; the build stops if `refhits` ever indexes a retired entry (a test).
4. **Offline rebuild from the cache gives identical sha256**: the five tables, `mibig_retired.faa` and `manifest.json` (and, as it happens, `mibig_retired.dmnd` byte for byte); the second build was `offline=True` (no client made, no download).

Crosswalk: 532 pairs (462 active, as T596 measured on this host's `refhits`, plus 70 retired with 46 distinct retired entries as partners); the `mibig_entries_with_*` counts stay the active entries'.

**Decisions made, for the record.** (a) The NCBI answer is cached per `accession_start_stop` and a permanent refusal (an HTTP status, or an answer that is not a GenBank record) is cached too, so an offline rebuild reproduces the same notes; the email of the person who ran setup never reaches a cache file or the pin (URLs are replaced by `<NCBI request>`). (b) A locus MIBiG names without a version is fetched at the version the pin records. (c) An entry with `genes.to_add` is translated anyway (the CDS of the record) and the note says MIBiG's own translation is not reproduced. (d) The pre-flight compares the pin's sha256 (`sources.mibig_retired`) and needs `mibig_retired.dmnd`; `BUILDER_VERSION` 3 asks every installation for setup again.

**Not done / follow-ups.** The 60 entries without proteins stay without (their NCBI records hold no annotation); only a gene-annotated record or MIBiG 5.0 final's own FASTA would change that. The pin must be re-made (`build_retired_pins.py`) if the pinned MIBiG archive moves.

**Verify.** `PYTHONPATH=<worktree>/src python -m pytest tests/test_curated_bgc.py tests/test_curated_retired.py -m "not integration" -q` (124 tests, 2 s: synthetic GenBank records that translate to the test proteins, a stub DIAMOND and `makedb`); `ruff check src workflow tests`; for the user: `funsuite setup --tools curated_bgc` (network once for the 122 NCBI requests, then offline) and `funsuite setup --check-only --tools curated_bgc`.
