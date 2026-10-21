# T371 · Web: the role shown for a gene combines the evidence the pipeline computed (gliZ stays a regulator), never the product label

**Status:** todo

**Feature:** BGC Annotate (Step 2) / the BGC Mining role (T353, T358)

Web (and reconciliation, if step 0 finds a gap there) · effort M · depends on: T353 (PR #259, not merged: stack on its branch
`t353-web-the-bgc-mining-role-reads-no-product-keyword`), T358 (decided A, decision 42: CoreFinder's tailoring, transport and
regulatory kinds reach `function` on both routes), T281 · spec: decisions 34 and 38 (`gene` and `product` are identity labels),
decision 42 (C353), `docs/bgc_annotate.md` §1.4, §2.7, §6

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/frontend.md`, the skill
`.claude/skills/frontend-mock-data-policy`, the decisions and sections named above, T353's Outcome (on its branch) and the
files listed under **Files**.

## Why this card exists (the user, 2026-10-21, decision 42)

The decision sheet of 2026-10-21 asked the user to confirm T353 (PR #259): "The BGC Mining role reads only the tools' gene kind.
No keyword of the input's product label any more. A gene the tools record as other is Unknown whatever its name says: on chr6
19 of 177 genes change, e.g. the transcription factor gliZ goes from Regulator to Unknown. BGC Annotate's role beside it is
unaffected." The user chose **"Change it"**, with the note:

> "different sources can identify role: for example: transcription factor gliZ must stay as Regulator. TCDB + depptmhmm2 hist are transporters. and so on."

Decisions 34 and 38 stand: the input's `gene` and `product` are identity labels, never read for a role (T353 removed the last
keyword reading and its scan in `frontendGuidelines.test.mjs` keeps it so). What the note changes is the sources: the role that
the gene table, the gene panel, the MIBiG Synteny tab and the track show must not rest on the BGC Mining tools' gene kind alone
when the pipeline computed other evidence for the gene, such as the transcription-factor annotator and its known-regulator
orthologs (T276: GliZ, `AFUA_6G09630`, matches Q4WMK0 at identity 1.0), TCDB with DeepTMHMM2's transmembrane segments (T274,
T275, rule P7) and the other annotators BGC Annotate reconciles.

The BGC page already shows two roles side by side (T281): the "BGC Mining role" (`getGeneRoleColor`,
`web/src/utils/colorScales.ts`; after T353 `is_core`, then `function` through the exact table `BGC_MINING_ROLE_BY_GENE_KIND`)
and BGC Annotate's reconciled role (`annotatedRole`, `web/src/utils/annotationRecord.ts`), which the track uses by default when
the BGC has a summary (`colourModes`, `web/src/utils/geneColour.ts`). On Af293 chromosome 6 reconciliation gives GliZ
`regulation` at E1 (`docs/bgc_annotate.md` §23.10), and T342 (decided A the same day) makes a TCDB family count as transport
only with a membrane segment.

## Task card

0. **The open question, settled first by measurement.** Is the role the user asks for simply BGC Annotate's reconciled role where
   the BGC has a summary (T279, T281), plus the BGC Mining tools' kinds (after T358) where it has none? Check it gene by gene on
   T353's two samples (`NC_007199.1`, `NC_007198.1`): the 19 + 16 genes T353 moved to Unknown (gliZ and the other transcription
   factors among them) and every gene with a TCDB family and DeepTMHMM2 helices; list for each its BGC Mining role (T353 and
   T358), its BGC Annotate role and level, and the role the rule gives. If BGC Annotate's role misses a case the note names (a
   transcription factor, or a TCDB + DeepTMHMM2 transporter, it does not call so), the gap is reconciliation's
   (`bgc_annotate/reconcile.py`, the class map and policies, T348): say so in the Outcome and stop (`blocked`) rather than merge
   evidence a second time in the browser. If the answer is yes, go on.

Files: `web/src/utils/colorScales.ts` (`getGeneRoleColor`), `web/src/utils/geneColour.ts`, `web/src/utils/annotationRecord.ts`
(the one reader of BGC Annotate's summaries), `web/src/components/inspector/GeneFeatureTable.tsx` (the gene table and the gene
panel's chip), `web/src/components/inspector/SyntenyTab.tsx`, `web/src/components/visualizer/GenomicTrackCanvas.tsx`,
`web/src/components/visualizer/MiniMap.tsx`, `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/annotationRecord.test.mjs`,
`docs/bgc_mining.md` (the gene table and the track), `docs/bgc_annotate.md` §2.7.

Do (after step 0):
1. One pure helper decides the role these four views show, from the sources step 0 settled, and says in words which source gave
   it (never colour alone); no view reads `function`, `is_core` or a summary's role itself (extend T353's and T281's one-reader
   scans, with mutants).
2. The gene table's note says what the role is built from; the "BGC Mining role" and BGC Annotate role columns are kept, merged
   or renamed as step 0 implies, and the Outcome says which and why.
3. Render T353's branch against this one on the two samples (gene table, gene panel, MIBiG Synteny tab, track) at 1280 and
   390 px, light and dark; report which genes change role and from which source.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
python -m pytest -m "not integration" -q && ruff check src workflow tests
```

Commit: `feat(web): the role shown for a gene combines the evidence the pipeline computed`

## Outcome

(empty until the card is run)
