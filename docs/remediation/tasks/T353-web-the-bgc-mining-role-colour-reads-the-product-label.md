# T353 · Web: the BGC Mining role colour reads keywords of the input's product label

**Status:** todo

**Feature:** BGC Annotate (Step 2) / input identity (decision 34)

Web · effort S · depends on: T281 (stacked below) · spec: decision 34, decision 38 (`gene` / `product` are identity labels),
`docs/bgc_annotate.md` §1.4

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (found by T281 on 2026-10-21, not changed there)

Spec §1.4 (decision 38): `gene` and `product` "are shown as the names the submitter gave, are never evidence, never set a role, a
class or a level, and are not parsed for keywords". `getGeneRoleColor` (`web/src/utils/colorScales.ts`), the "BGC Mining role" of
the gene table, the gene panel, the MIBiG Synteny tab and the track's BGC Mining colour mode, does parse `gene.product`:
`prod.includes('p450')`, `'methyl'`, `'oxygenase'` give Tailoring; `'mfs'`, `'abc'` Transport; `'transcription'`, `'zinc'`, `'tf'`
Regulator. So a gene's "BGC Mining role" depends on how the input file's submitter named the product (and `'tf'` matches any
product containing those two letters, `'abc'` any containing those three). T261 removed the input's functional notes but left this
reading; T281 added BGC Annotate's own role beside it (and the track colours by BGC Annotate's role by default when a BGC has a
summary) and did not change it, since the BGC Mining role's meaning is not T281's to change.

## Task

1. Decide the BGC Mining role from the BGC Mining tools only (`gene.function`, `gene.is_core`, the tools' own labels the
   consolidation records), never from `product`; check the consolidation's `function` values on the host samples first, and say
   in the gene table's note what the BGC Mining role is built from.
2. Extend the T261 scan of `frontendGuidelines.test.mjs` so no file reads `product` for a decision (a role, a class, a colour),
   with mutants; render the gene table, the track and the MIBiG Synteny tab before and after on two samples at 1280 / 390 px,
   light and dark, and report which genes change role.

Files: `web/src/utils/colorScales.ts`, `web/src/tests/frontendGuidelines.test.mjs`, docs (`docs/bgc_mining.md` gene table and track).

Commit: `fix(web): the BGC Mining role reads no keyword of the input's product label`
