# T578 · Step 0: should MetaEuk's track keep the representatives its default rule suppresses? (decision card)

**Status:** done (t578-metaeuk-overlap-on, decided 2026-10-30: option B; `metaeuk_allow_same_strand_overlaps` is True and the Step 0 policy version is 1.6.0; real run on Starship SSB000004.1 with `--overlap 1`: the same 974 calls and 10 groups, 10 predictions, the 6-exon 2,580-bit locus in the track, 417.6 s at 4 threads, 7.7 GiB; unit tests and gates green; not verified: the track's effect on EVM or TSEBRA, which T559 builds)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · touches T563, T559

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option), sets the `**Status:**` line to `todo (decided <date>: ...)` and adds the board
decision to `docs/remediation/README.md`. A decision card changes no code except the one value named under Options.

## Why this card exists

T561 N5 (decided 2026-10-29) says MetaEuk runs at its default settings. One of its defaults is a rule of `reduceredundancy`
(`excludeSameStrandOverlaps`, MetaEuk 7.bba0d80): the **predictions** it writes leave out every representative that overlaps, on the same
strand, a representative with a better combined E-value, while the groups file still lists the cluster. Two E-values that underflow to 0 tie, and
the tie is broken by the lower start, so the better *bit score* can lose. The EVM protein-evidence track is built from the predictions (T563).

## Evidence

- **Starship SSB000004.1** (*Penicillium roqueforti* CBS 147310, 19,953 bp; Starbase EXP-01), searched on 2026-10-30 against the light set and the OrthoDB
  v13.0 Pezizomycotina partition with `funsuite metaeuk --cpus 4`: 10 groups, 9 predictions.
  - The representative left out: `69789_0:0007b7`, 6 exons, 11,146-15,573 on the plus strand, **2,580 bits**, E-value 0, **633 calls** from 552 OrthoDB organisms **and all 8
    light-set hits** (Swiss-Prot Fungi orthologs from *Aspergillus*, *Phaeosphaeria* and *Coccidioides*).
  - The prediction that suppressed it: `2972119_0:002091`, 4 exons, 9,836-15,561, **1,890 bits**, E-value 0, 14 organisms in its group.
  - Reproduced on a database built from the 966 proteins the run hit: the same 10 groups and 9 predictions; with `reduceredundancy --overlap 1` the predictions are 10
    and the groups are identical.
- What is not affected: the hits table and the pre-selection list every call, so the 966 OrthoDB proteins miniprot aligns include the suppressed group's.
- What is affected: `evidence/metaeuk_protein_alignments.gff3` (the EVM `PROTEIN` track) has no chain for the best-supported locus of this Starship. Whether EVM or TSEBRA
  would have chosen the 6-exon or the 4-exon model is not measured.
- Overlapping chains are normal EVM input (alignments of different proteins to one locus); EVM weighs them.

## Options

- **A (the current behaviour, MetaEuk's default settings):** keep `metaeuk_allow_same_strand_overlaps` off. The track has MetaEuk's predictions; suppressed
  representatives are recorded in the run record and the hits table. No change.
- **B:** turn it on (`TOOL_DEFAULTS["gene_prediction"]["metaeuk_allow_same_strand_overlaps"] = True`, policy version 1.3.0 when the card was written; the version this card set is in the Outcome): `reduceredundancy --overlap 1`, so the track has every
  representative. It departs from "default settings" in one reporting option (not a search parameter: the calls and groups are identical), and EVM sees overlapping chains
  of one protein family.
- **C:** build the track from all representatives of the groups file without `--overlap 1` (the headers of the suppressed ones are in `calls.headersMap.tsv`; their exon
  scores would need MetaEuk's GFF of the calls, which the runner does not keep). Same content as B, more code; not recommended.

## Recommendation

B, because the loss is the best-scoring model and the cost is one reporting option. This card does not decide it.

## Decided (the user, 2026-10-30)

Option **B**: turn on MetaEuk's `--overlap 1`. The orchestrator records the board decision in `docs/remediation/README.md`.

## Outcome

- `TOOL_DEFAULTS["gene_prediction"]["metaeuk_allow_same_strand_overlaps"]` is `True` and the Step 0 policy version is **1.6.0** (1.4.0 is T564's and 1.5.0 T555-T557's, being merged
  to main when this was written; the orchestrator renumbers if the order changes). `run_metaeuk_search` starts `reduceredundancy ... --overlap 1` under the policy, and its suppression
  check is unchanged in logic and now guards the other direction: with the option on, a representative missing from MetaEuk's predictions is a failed run
  (`--overlap 1 was given but N representative(s) are not among MetaEuk's predictions`); with the switch off the runner still accepts and records a suppressed representative
  (`parameters.suppressed`) as T563 built it. The run's note says `--overlap 1: every representative is in the predictions, overlapping ones included`.
- **Real run (2026-10-30, macOS arm64, `funsuite metaeuk --assembly SSB000004.1.gbk --cpus 4`, the full database, the worktree's code):** 974 calls and 10 groups, byte-identical
  `calls.headersMap.tsv` and `groups.tsv` to the run without the option, **10 predictions, 0 suppressed**. The prediction that was missing is there: `69789_0:0007b7`, 6 exons,
  11,146-15,573 `+`, 2,580 bits, E-value 0, 633 calls in its group; the one that suppressed it, `2972119_0:002091` (4 exons, 9,836-15,561, 1,890 bits), is still there.
  The track has 10 chains (the 6 exon rows of the best locus added); the pre-selection is the previous one but for the `is_prediction` flag of that protein (966 proteins either way).
  417.6 s wall (`predictexons` 412.4 s, `reduceredundancy` 0.012 s), CPU 1,533 s + 27 s, peak 7.7 GiB (8,285,749,248 B), 23 splits; the host also ran other jobs.
- Tests: `tests/test_metaeuk_runner.py` reads the previous Starship output with the switch off and the new one (`tests/fixtures/gene_prediction/real/metaeuk_ssb000004_overlap1/`, the five files that
  differ) with the policy on, a default run over the old output fails naming the missing representative, and the policy switch turns the option on and off.
- Docs: `docs/gene_prediction.md` §4.5 (settings, the suppressed-representatives paragraph, the measured table), `docs/data_dictionary.md` §14.D (`same_strand_overlaps_allowed`,
  `suppressed_representatives`), `tests/fixtures/gene_prediction/README.md`.
- Not measured: whether EVM or TSEBRA chooses the 6-exon or the 4-exon model (T559 builds the combination).
