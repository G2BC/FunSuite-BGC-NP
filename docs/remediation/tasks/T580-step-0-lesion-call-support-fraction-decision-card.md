# T580 · Step 0: should a lesion call also need a share of the references that cover the site? (decision card)

**Status:** todo (found by T558 on a real Starship; waits for the user)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · touches T558, T551, T559

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option), sets the `**Status:**` line to `todo (decided <date>: ...)` and adds the board
decision to `docs/remediation/README.md`. A decision card changes no code except the values named under Options.

## Why this card exists

T558 built the lesion call as its card states it: **flagged sites of at least two independent references from different organisms within 10 nt of one another on one strand**
(`TOOL_DEFAULTS["gene_prediction"]["miniprot"]` `lesion_min_organisms` 2, `lesion_window_nt` 10). The reason for the rule is that a single flagged alignment is often false (8.7% to 25.3% of the single
alignments of intact RefSeq genes carry a false frameshift or stop). On the first real Starship the rule confirms nearly everything that is flagged: the evidence set is large (42,385 light-set and 966 OrthoDB
proteins, 672 alignments), so two organisms flag the same misalignment by chance or by the same systematic cause.

## Evidence

- **Starship SSB000004.1** (*Penicillium roqueforti*, 19,953 bp), `funsuite miniprot --cpus 4` on 2026-10-30: 163 of 672 alignments (24%) carry a frameshift or an in-frame stop (214 sites); the rule makes **19 lesion calls** of
  157 of them, and leaves 6 alignments unconfirmed. `evidence/miniprot_lesions.tsv` records, for each call, how many alignments flag it (`call_flagging`) and how many alignments of the strand span it, flagged or not (`call_covering`):

  | Calls | Alignments flagging / covering | Share |
  | --- | --- | --- |
  | 14 of 19 (LC002, LC003, LC005-LC016) | 2 to 17 of 45 to 506 | 0% to 16% |
  | LC004 (a stop on the plus strand) | 2 of 4 | 50% |
  | LC001 (an in-frame stop at 7,805-7,807, minus strand), LC017 (a frameshift at 18,213-18,223, plus), LC018, LC019 | 45 of 45, 56 of 56, 5 of 5, 5 of 6 | 83% to 100% |

  The 14 calls with a share under 16% are sites that a handful of hundreds of alignments flag: the alignments that span them without flagging them see no lesion. The four at 83% to 100% are what every reference sees. Whether LC001 and LC017 are
  real lesions (a read-through stop, an indel) or a feature of the reference proteins cannot be told from this data.
- **Real lesioned copies** (`tests/fixtures/gene_prediction/real/miniprot_af293_locus3k/`, 11 references from 8 organisms): the deleted base is called twice (LC001 by 6 organisms, 8 of 11 alignments; LC002 by 3, 3 of 11), the new stop codon once (6 of 11 alignments, 4 organisms).
  With 11 references the shares are 27% (3 of 11), 55% (6 of 11) and 73% (8 of 11); with hundreds of references the same rule produced the 1% shares above.
- What a call does downstream: the sites of the calls are the intact-model gate's lesion input (D6, D7, T551). A consensus of lesion alignments spans a whole locus (overlapping alignments on a strand are one consensus), so a false call
  inside a real gene's span flags a kept model that stops short of it `possible_truncation_at_lesion`, and a locus with no kept model is listed as a deferred lesion locus.

## Options

- **A (the current behaviour, the card T558's rule):** two organisms within 10 nt. Simple and documented; on large evidence sets it confirms systematic noise. No change.
- **B:** keep A and also require that the alignments flagging the call are at least `lesion_min_fraction` (0.5 proposed) of the alignments of the strand whose span holds the call. The numbers are already recorded per call. On the Starship this keeps LC001, LC004, LC017, LC018 and LC019 (5 of 19) and
  leaves the 14 others unconfirmed; on the test windows it keeps every call at 0.5 except LC002 (3 of 11, 27%). One new number, provisional until the held-out genomes (T441) calibrate it.
- **C:** replace the organism count by a proportion test (the sites of a call come from at least a proportion of the covering references, with a minimum of two organisms). Same effect as B with the minimum folded in.

## Recommendation

B, because the cost is one recorded number and the calls it removes are the ones that hundreds of covering alignments contradict. This card does not decide it.
