# T337 · Annotation: eggNOG-mapper's search time on the default path (decision card)

**Status:** todo (decision needed: keep upstream's sensitive iterative search, or a faster one, see Options)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S (once decided) · depends on: T271 · spec: `docs/bgc_annotate.md` §18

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
