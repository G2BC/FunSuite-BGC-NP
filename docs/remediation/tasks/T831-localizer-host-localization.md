# T831 — LOCALIZER: where a secreted protein would go inside the host plant cell

**Status:** built on `t831-localizer-host-localization`; the wrapper, the annotator and the contract are verified against the
real tool on this Mac. Not yet merged.

The user's request of 2026-11-27: "wrap LOCALIZER in FunSuite. It would be a plant-track annotator beside `effector_predict`:
run only under `--host-context plant|both`, on proteins the run already calls secreted, with the signal peptide removed; its rows
evidence at E4, setting no role and no level, as EffectorP's do." And, the same day: "include these results in all downstream
outputs. both starship and genome dashboards."

The question that led to it: a fungal secreted effector that targets plant chloroplasts, as in Damoo et al. (bioRxiv,
doi:10.64898/2026.03.23.713812), whose *Ustilago maydis* UmPce3 reaches the maize chloroplast. The authors used LOCALIZER.

## What it is

LOCALIZER (Sperschneider et al., *Sci. Rep.* 7:44598, 2017, doi:10.1038/srep44598) predicts, for a protein **inside a plant
cell**, a chloroplast transit peptide, a mitochondrial transit peptide or a nuclear localization signal. Its two transit-peptide
classifiers are WEKA 3.6.12 support vector machines over sliding windows of sequence features; the NLS search is a motif scan plus
NLStradamus. Same author as EffectorP 3.0, same licence shape (CSIRO Open Source Software License Agreement (GPLv3)).

It answers a **different question** from BGC Annotate's `localization` annotator (T275), which is about the fungal cell. Fungi
have no chloroplast, so a call here is never a statement about the fungal protein's own compartment. That is why it has its own
feature type and why every sentence the pipeline writes about it says "in the plant cell".

## The three decisions the user took (2026-11-27)

1. **Pin the head commit, no Biopython** (over matching the preprint's number). See the measurements below.
2. **Record all three compartments**, worded "in the plant cell", not chloroplast alone.
3. **Secreted proteins only, cut at the real site**: run only on a protein for which `localization` recorded a signal peptide,
   cut the mature sequence there and pass upstream's `-M`, rather than a row for every protein with upstream's fixed `-S 20`.

## The version trap (measured 2026-11-27)

The newest tag `v1.0.5` (2020-06-25) is three commits behind the head `f9ed4cb6061f148ccd8d1142628cfbad168926a8` (2024-07-31).
Those commits replace Biopython's `ProtParam.ProteinAnalysis.secondary_structure_fraction` and `.aromaticity` with a hand-written
reimplementation and drop the Biopython dependency. **This is not cosmetic.** Biopython 1.82 changed both the letter sets and the
return order of that method (its own docstring: "prior to v1.82, this method wrongly returned (Sheet, Turn, Helix) while claiming
to return (Helix, Turn, Sheet)"), and the `.model` files were never retrained, so a current Biopython feeds the SVMs features they
were not trained on. Biopython 1.79 computes helix=VIYFWL, turn=NPGS, sheet=EMAL in that order — exactly what the head commit
reimplements.

| build | ToxA (upstream's README states `Y (0.877 \| 62-130)`) | UmPce3 (UMAG_05928) |
|---|---|---|
| head commit, no biopython (**pinned**) | `Y (0.877 \| 62-130)` ✓ | `Y (0.999 \| 120-141)` |
| v1.0.5 + biopython 1.79 | `Y (0.877 \| 62-130)` ✓ | `Y (0.999 \| 120-141)` |
| v1.0.5 + biopython 1.88 | `-` — the call is LOST ✗ | `Y (0.999 \| 87-118)` |

**Consequence to state in the docs, not to hide:** the preprint reports UmPce3's transit peptide at **87-118**, which is the
broken build's answer. A correctly pinned FunSuite run reports **120-141** at the same probability 0.999. The chloroplast call
agrees in every build; only the window differs, and ours is the one that reproduces the tool's own documented output.

## Two more measured facts that shaped the build

- **Coordinates are 1-based in the sequence submitted.** `-e -S 20` on the full 178-residue ToxA reports `62-130`; `-M` on the
  same protein pre-stripped by 20 reports `42-110`, at the same probability. So the annotator adds the signal peptide's length
  back and keeps the mature positions beside it. A live run through the wrapper reproduced `62-130` from `42-110`.
- **A protein with an ambiguous residue is not reproducible.** `functions.filterX` replaces every `B`, `Z` and `X` with
  `random.choice` and seeds nothing. Three runs of one 381-residue protein carrying 20 `X` residues gave `0.998 | 89-109`,
  `0.999 | 120-141` and **no call at all**. Such a protein is recorded `not_assessed` with that reason, never scored. Without an
  ambiguous residue the tool is reproducible (three runs, identical line).

## What was built

- `src/funsuite_bgc_np/localizer.py` — the wrapper: pins, asset root (`FUNSUITE_LOCALIZER_DIR`), helper environment
  (`FUNSUITE_LOCALIZER_ENV`), pre-flight, installer, the run (`-e -M`), the parser, and `assessable()` (the ambiguous-residue
  refusal). The 95 MB EMBOSS tarball upstream ships is not installed: `pepstats` comes from the environment's `emboss` package
  through the one launcher FunSuite writes at the path upstream looks it up at, so no upstream file is edited.
- `src/funsuite_bgc_np/resources/localizer/localizer_files.tsv` — the 14 files a run reads, each by size and sha256 (8 MB of a
  123 MB archive).
- `workflow/envs/localizer.yaml` — python 3.12, OpenJDK 17, perl >= 5.30, EMBOSS 6.6.0. **No Biopython, on purpose.**
- `src/funsuite_bgc_np/bgc_annotate/host_localization.py` — the annotator: default, host-gated, `reads_rows = ("localization",)`,
  chunks of 200, one row per compartment called (plus the stated negative and the `not_assessed` row), E4.
- `src/funsuite_bgc_np/bgc_annotate/host_localization_block.py` — the pure rule that copies the rows into the gene and BGC blocks.
  It owns the feature-type name so reconciliation never imports the annotator.
- The contract: vocabulary 1.29.0 (`host_localization` + `host_localization_prediction`), policies 1.60.0 (the type joins
  `never_informs_level`), `GeneAnnotation.host_localization`, `BgcAnnotationSummary.host_localization`, and the exports.

## What it deliberately does not do

- It is **not** a classifier of the virulence axis: P19 does not list it, because no measurement calibrates it. No policy reads
  it at all; it sets no role, level, protein class or EC.
- It makes no claim that a protein is translocated into the host cell. It predicts only what would happen once it is there.
- A `null` block is "not recorded" (an older report, or the host gate), never "nothing is targeted"; `status: assessed` with no
  compartment is a result.

## Verified on this Mac (2026-11-27)

- `funsuite setup`'s own installer path: `bootstrap_localizer` from the pinned archive installed the 14 files, wrote the launcher
  and the manifest, and passed its own deep (sha256) check.
- `check_localizer_health()`: ready, with OpenJDK 17.0.21.1, perl 5.44.0 and EMBOSS 6.6.0.0.
- A real run through `run_localizer` on upstream's four test proteins reproduced upstream's table exactly (`CRN15` nucleus KRKR,
  `Ecp2` and `AVR-Pii` no call, `ToxA` chloroplast 0.877), kept only `input.faa`, `localizer.tsv` and `localizer.log`, and the
  coordinate mapping gave the published `62-130`.
- The gene and BGC blocks, their summaries and the export values were checked against real rows.

## Still open

- No calibration. The level is the cap (E4) and nothing raises it. A measurement in the shape of T688's would be a card of its own.
- EMBOSS 6.6.0 is pinned because bioconda has no 6.5.7 for osx-arm64; 6.6.0's `pepstats` reproduces upstream's documented output,
  which is the evidence we have.
- The GitHub source archive is pinned by sha256 as EffectorP's is; if GitHub ever re-compresses it, setup fails and the pin is
  renewed. The 14 per-file pins are the real guarantee.
