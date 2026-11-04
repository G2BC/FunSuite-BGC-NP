# T537 · KnownClusterBlast 5.0rc1: the five entries left out and the NCBI route's isoform fidelity

**Status:** todo (item 1 closed in the board review of 2026-11-04, decision 77: none of the five left-out entries is fungal; item 2, the Fusarium isoform of BGC0003222, and item 3, MIBiG 5.0 final, remain)

**Feature:** BGC Mining · `kcb_mibig5` (T536) · annotation pack 2026-10-28, lane MIBiG

Python · effort M · depends on: T536

## What T536 left

1. **Five active entries of MIBiG 5.0rc1 are not in the KnownClusterBlast data** (`entries_left_out` of `funsuite_kcb_manifest.json`): BGC0003182, BGC0003196, BGC0003324 and BGC0003386 list genes MIBiG added
   itself (`genes.to_add`: exon coordinates on a record NCBI does not annotate there, `translation` mostly empty, so MIBiG derives it from the sequence), and BGC0003249 (Harundomycin A, `AP025668`, no coordinates) names a
   whole *Streptomyces* chromosome of 7,536 proteins. For the four, the proteins would come from MIBiG's step (location, strand, genetic code), which FunSuite does not guess; the entries MIBiG 4.0 has a GenBank
   file for already carry theirs (60 entries, identical lists to 4.0's). Option A: derive the four with the cited rule and measure it against the entries that have both (translation of `to_add` genes on
   NCBI records whose 4.0 GenBank file holds the same genes); option B: leave them out until MIBiG 5.0 publishes a GenBank archive or protein FASTA. BGC0003249 needs the entry's real locus from MIBiG (a curation
   question, not a build one).
2. **Alternative isoforms.** The NCBI route renames a repeated locus tag `<tag>_rename<N>` in record order, as MIBiG's files do, but the assignment of `N` and which isoforms MIBiG's antiSMASH-annotated files keep
   differ for entries with many isoforms (BGC0001313 and BGC0001314 against their 4.0 files: 4 and 2 isoforms). Measure on every NCBI-route entry that has a repeated tag (BGC0003222, Fusarium, is one) and decide
   whether a rule closer to the files is worth it; the effect on a similarity is a gene or two of a reference with that many.
3. **When MIBiG 5.0 final publishes a GenBank archive or a protein FASTA**, re-pin `kcb_mibig5` to it (the MIBiG pins, the content manifest, `BUILDER_VERSION`) and drop the NCBI step for every entry it covers.

## Verify

`funsuite setup --tools kcb_mibig5` and `python src/funsuite_bgc_np/resources/kcb/build_kcb_manifest.py --check --cache <scratch>`; `docs/bgc_mining.md` §5.2 is the baseline.
