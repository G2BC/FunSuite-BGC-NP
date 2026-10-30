# T580 · Step 0: should a lesion call also need a share of the references that cover the site? (decision card)

**Status:** done (decided 2026-10-30: option B, `lesion_min_fraction` 0.5; built on branch t580-lesion-call-support-fraction, policy 1.9.0; unit tier, real re-read on SSB000004.1 and the six real windows; the fraction is provisional until T441)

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

## Decided (the user, 2026-10-30)

**Option B.** Keep the two-organism rule and also require that the alignments flagging the call are at least `lesion_min_fraction` of the alignments of the strand whose span holds the call. The number is
`TOOL_DEFAULTS["gene_prediction"]["miniprot"]["lesion_min_fraction"]` = **0.5**, provisional until the held-out genomes of T441 calibrate it. A candidate under it is `lesion_unconfirmed`, with its fraction in the record.
The orchestrator records the board decision.

## Outcome

Built on `t580-lesion-call-support-fraction` (Step 0 policy **1.9.0**; 1.8.0 is T569's).

- **Rule** (`gene_prediction/miniprot.py`): `call_lesions` still groups the flagged sites into candidates (two organisms within 10 nt on one strand; numbered `LC001...` by position and strand); `call_support` gives each candidate
  `(alignments flagging, alignments that could have flagged)` where the second counts every alignment of the strand, of any class, whose span holds the whole candidate **plus** the ones that flag a site of it (a flagging alignment that ends
  inside a long candidate still saw the lesion, so the fraction never passes 1; on the real Starship the union changes none of the 19 numbers T558 recorded); `confirm_calls` keeps the candidates with `flagging / covering >= lesion_min_fraction`
  (the quotient, so 3 of 10 at 0.3 is kept; 0 is the rule of T558 alone). A candidate keeps its number whether or not it is confirmed, so the numbers of the calls kept can have gaps and a call's number never depends on the fraction.
  The alignments of an unconfirmed candidate are `lesion_unconfirmed`; the gate is given the confirmed calls alone.
- **Record:** `evidence/miniprot_lesions.tsv` gains `candidate`, `call_fraction` and `status` (`called`, `unconfirmed_low_fraction`, `unconfirmed_few_organisms`) and fills the candidate's span, organisms, flagging, covering for an unconfirmed candidate;
  the run record gains `lesions.min_fraction`, `candidate_calls`, `sites_low_fraction`, `calls_under_fraction` and a `fraction` on every call.
- **Real check:** T558's real miniprot output on SSB000004.1 (19,953 bp, 672 alignments), re-read with the new rule (no new miniprot run): 19 candidates, **5 calls kept (LC001 45/45, LC004 2/4, LC017 56/56, LC018 5/5, LC019 5/6)** and 14 under the fraction
  (0.4% to 15.6%); alignments `lesion_called` 157 -> 109, `lesion_unconfirmed` 6 -> 54; 109 alignments go to the gate. On the six real 3 kb windows: stop 6 of 11 (55%) kept; deleted base LC001 8 of 11 (73%) kept, LC002 3 of 11 (27%) unconfirmed (on the minus copy the
  surviving call is LC002, the mirror, which shows the number is stable).
- **Docs:** `docs/gene_prediction.md` §4.9 and §5, `docs/data_dictionary.md` (miniprot `parameters`), `README.md`, `CLAUDE.md` (miniprot variable row), `defaults.py` comments; `web/src/tests/genePrediction.report.json` regenerated (four version strings).
- **Not verified:** a fresh miniprot run (the run is a pure re-read of T558's raw output; the stand-in-miniprot unit tests exercise the run function); 0.5 is a provisional number, not calibrated.

