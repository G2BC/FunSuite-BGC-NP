# T609 · Setup: proteins of the retired fungal MIBiG entries (from NCBI) and their place in the FunBGCs crosswalk

**Status:** todo (split from T596, which built the crosswalk for the active entries only; needs no decision: D-C3 of board decision 68 already says what a retired entry is for)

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
