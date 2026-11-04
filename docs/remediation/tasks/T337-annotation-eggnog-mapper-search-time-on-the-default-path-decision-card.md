# T337 · Annotation: eggNOG-mapper's search time on the default path (decision card)

**Status:** closed (board review of 2026-11-04, decision 77: superseded by decision 69, T593/T594: the Fungi-only eggNOG database at `--dmnd_sensmode default`, sensitive mode opt-in)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S (once decided) · depends on: T271 · spec: `docs/bgc_annotate.md` §18

## Decided (the user, 2026-10-21, decision 42)

- Option A until T282 measures option B on the gold set (the card's recommendation; the sheet's "Keep the sensitive search
  until T282 measures a faster one"): `TOOL_DEFAULTS["eggnog_mapper"]` keeps `--dmnd_sensmode sensitive --dmnd_iterate yes`, and
  a sample's BGC Annotate keeps its eggNOG-mapper run of about 37 min at 10 CPUs. C and D are not taken. Once T282 has measured
  B (the time saved and the annotations lost on the gold set), A or B is chosen again with those numbers. A note under T282's
  status names this measurement.

## Why this card exists (T271, measured 2026-10-20)

T271 made `eggnog_mapper` a default annotator (decision 38) with eggNOG-mapper 3.0.0-beta6's own search defaults
(`TOOL_DEFAULTS["eggnog_mapper"]`: `--dmnd_sensmode sensitive --dmnd_iterate yes`, DIAMOND's own block size 2 and 4
index chunks). On the 177 BGC proteins of Af293 chromosome 6 (one chunk) a run took **2,220 s at 10 CPUs** (19,642 CPU-s,
6.1 GB) and 4,254 s at 5 CPUs; nearly all of it is DIAMOND's iterative search of the 21.6 G letters of
`eggnog_proteins.dmnd` (eggNOG-mapper's annotation itself took 5.6 s). The time depends on the database far more than on
the number of proteins (one search per runner chunk of 2,000), so every sample's BGC Annotate gains about 40 min on a
10-CPU host, and a web job's BGC Annotate (which runs beside Chemical Structure with the job's whole allocation) ends that
much later. A cached re-run costs nothing (0.9 s).

## Options (for the user)

- **A. Keep upstream's defaults** (today): the most sensitive search eggNOG-mapper ships by default; the cost above.
- **B. A faster DIAMOND mode** (`--dmnd_sensmode fast` or `default`, or `--dmnd_iterate no`): to be measured on the same
  proteins and on the gold set (T264/T282) for the annotations lost; a FunSuite choice that departs from upstream's
  defaults, recorded in the options.
- **C. Upstream's memory-driven resources on large hosts** (block size 4 to 8, 1 or 2 index chunks: upstream documents
  peaks of about 40 to 76 GB): faster where the memory exists, but the options would then depend on the host; today they
  are pinned so a run does not.
- **D. The MMseqs2 backend** (`-m mmseqs`, another ~25 GB download at setup): upstream says DIAMOND is "substantially
  faster and lighter" at this scale.

Recommendation: A until T282 measures B on the gold set; C and D are not recommended (host-dependent options; a slower
backend).

## Done when

The user chose; if B, the option is changed in `TOOL_DEFAULTS["eggnog_mapper"]` with the measurement in spec §18, the
tests that pin the options updated, and the cache key changes by itself (the options are in it).

## Board review (2026-11-04)

Closed by the user. The note that T282 would measure option B is void.
