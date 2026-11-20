# T814 · Web: the gene table's Virulence column shows only the claims that matter

**Status:** done (t814-virulence-column-shows-what-matters; 4,811 web tests pass, 18 skipped for want of local results as before, 0 fail, and the build green; the Python tests that read the docs and the web sources pass (451); seen in the served app on `GCA_012959155.1` at 1280 px: `BGC_004_JABCRA010000001.1` draws one Virulence cell of 35 genes, its S08 family under the chip, the heading tooltip, no sideways scroll)

**Feature:** Web app · the virulence axis in the gene tables (VX-5, WB-14)

TypeScript · effort S · depends on: T687, T719 · spec: `docs/bgc_annotate.md` §32.13; rules VX-5 and WB-14 of `docs/features_and_rules.md`

## The request

The user, 2026-11-20: "I didn't appreciate the way of the data in column 'Virulence' is presented today. It seems that low
confidence predictions are highlighted. Should show information and predictions that really matters."

## What was wrong

The cell wrote every claim of the block (`supported`, `candidate`, `tested_negative`) as a coloured chip with the list of evidence kinds.
On the kept *Fusarium avenaceum* KA13 run (1,685 genes) that meant 955 cells: 943 amber "Virulence candidate" chips at E4 (EffectorP
alone, or a PHI-base homologue that T688/T719 measured to have no reliable floor), 88 "Tested, no virulence phenotype" (homology too, no
floor reliable for a negative), and the 12 `supported` genes lost among them. The dashboard's panel already charts the supported genes
only (WB-18); the gene table did not.

## What changed

- `utils/annotationRecord.ts`: `VIRULENCE_CELL_LEVELS` (E1, E2, E3; E3 is `policies:P19.supported_max_level`), `VirulenceBlockView.strong`
  (supported, or a candidate at those levels), `basisWords` (the virulence family, else the PHI-base claim) and `inCell = strong || effectorChip`;
  `VIRULENCE_COLUMN_TITLE`, the heading's tooltip.
- `components/annotation/VirulenceAxis.tsx` `VirulenceCell`: the chip with its level, what it rests on, "Also tested negative" beside it, the
  effector chip. No evidence-kind list, no tested-negative-only line, no Starship position (the element's, the same in every row).
- `GeneRoleTable.tsx`, `StarshipGenesTable.tsx`: the heading carries the tooltip.
- The evidence drawer is unchanged: every claim, the tested negatives as evidence against, the kinds, the position and the rows.

On the kept run the cell now holds 12 genes in 11 of 81 clusters (S08 subtilases 6, CFEM 2, CVNH 2, hydrophobin 1, M36 fungalysin 1), each
with its family. No role, level or record changes: the browser reads the producer's level and filters only what it draws.

## Outcome

Tests: `annotationRecord.test.mjs` (the rule over real and derived blocks, tied to `supported_max_level`, five new mutants),
`virulenceRender.test.mjs` (the cell rendered: a candidate at E2 with its PHI-base claim, E4 candidates and a tested negative draw no column,
no Starship chip), the T687 block of `frontendGuidelines.test.mjs` (the cell gated by `strong`, its basis, the chip in the drawer only, four
new mutants). Docs: `docs/bgc_annotate.md` §32.13, VX-5 and WB-14 of `docs/features_and_rules.md`, `CLAUDE.md`.
