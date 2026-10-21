# T371 · Web: the role shown for a gene combines the evidence the pipeline computed (gliZ stays a regulator), never the product label

**Status:** done (t371-the-role-shown-combines-the-evidence, this commit; step 0 answered yes by measurement: on NC_007199.1 (T342's cached tree, main's reconciliation version) and NC_007198.1 (every default annotator, run for this card, 75 min) BGC Annotate's role gives gliZ `regulation` E1, every TF-annotator `tf` gene `regulation` (11 and 10) and every TCDB transport family with DeepTMHMM2 helices `transport` unless an enzyme class decides (1 protease); one helper `geneColour.ts` `geneRole` for the gene table, panel, MIBiG Synteny tab and track; web 1115 tests: 1097 pass, 0 fail, 18 skipped (base 1093 / 1075 / 0 / 18), build, pytest 5186 passed, ruff 0; base vs branch rendered on both chromosomes, every gene of every BGC in 5 views at 1280 px light and 3 BGCs at 1280 / 390 px light / dark: 0 rendered roles differ from their build's helper, no sideways scroll, no console error. Not verified: Firefox / Safari, keyboard sweeps (no focus change); one TF-like gene, AFUA_6G11930, stays Unknown, conserved: decision card T386)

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

**Step 0: the role the user asks for is BGC Annotate's reconciled role, and reconciliation has no gap the user's examples expose.**
Measured gene by gene (scripts in `scratchpad/T371/scripts/step0.mjs`): Af293 chromosome 6 (`NC_007199.1`, T342's tree, every
default annotator served from its cache; its reconciliation version `9b27bc4f...-f7925e95...-1.3.0` is main's, byte for byte the
version the chromosome 5 run wrote with this branch's unchanged backend) and chromosome 5 (`NC_007198.1`: T281's tree had six of the
twelve annotators, no InterProScan, no TF annotator, no localization, so this card ran all twelve on a clone, 75 min, 5.7 GB, no
network).

- **gliZ** (`AFUA_6G09630`): BGC Mining tools `other` (Unknown, T353 and T358 alike); BGC Annotate `regulation` **E1** (TF annotator
  IPR001138 + `tf_known_ortholog` Q4WMK0, characterized reference Swiss-Prot Q4WMK0 at identity 1.00).
- **Transcription factors**: every gene with a TF-annotator `tf_candidate` `tf` row is `regulation`, 11 of 11 on chromosome 6
  (fsqA/fmpR E1, gliZ E1, atfD ...) and 10 of 10 on chromosome 5 (xanC E1, AFUA_5G00135 E1, AFUA_5G01550 E1 ...). The
  `conditional_only` and `tf_coregulator` candidates (2 and 4) are `unknown_conserved`, as P12 decides.
- **TCDB + DeepTMHMM2**: on chromosome 6 the 13 genes with a TC family and DeepTMHMM2 helices are all `transport` (FsqE, GliA,
  FmqE at E1; zrfD 9 helices, the amino acid permease AFUA_6G00412 that the BGC Mining tools call tailoring, the aquaporin, the
  Ca ATPase, RTA1, Pth11 ...); the 6 with a TC family and no helix are not (T342's P7). On chromosome 5, 19 TC genes have helices:
  17 are `transport`; AFUA_5G02760 (TC 8.A.221, class 8: accessory factors give no role, T342) is `unknown_conserved` and
  AFUA_5G12820 (TC 9.B.391, 1 helix, a mitochondrial inner membrane protease) `other_enzymatic`, its peptidase class first in the
  class map's precedence. The 7 TC genes with no helix (eIF4A, a cyclin-dependent kinase, a nuclear pore protein ...) are not.
- **T353's genes**: of the 19 + 16 genes T353 moved from a product keyword, BGC Annotate gives 10 + 9 transcription factors
  `regulation`, 6 tailoring enzymes `tailoring`, zrfD and the three MFS transporters of chromosome 5 `transport`, the zinc
  metallopeptidase `other_enzymatic`, the zinc-binding alcohol dehydrogenases `tailoring`, the LITAF-like protein `transport`, the
  CCCH zinc finger `unknown_conserved` (P12), and **AFUA_6G11930** ("transcription factor domain-containing protein")
  `unknown_conserved` E3. That one is the only TF-named gene whose pipeline evidence the TF annotator does not read: its
  InterProScan rows are CDD `cd12148` (the fungal TF middle homology region) and PANTHER `PTHR47785` ("Zn(II)2Cys6 transcription
  factor-related"), no Pfam row and no DNA-binding domain, while the PI's list counts the same region when Pfam's `PF04082` finds
  it (`AFUA_6G12020`, `PF04082` alone, is `regulation`). It is not one of the user's examples and the web cannot fix it without
  weighing evidence a second time, so it is decision card **T386** (should `cd12148` count as `PF04082`?).
- Where the two sources disagree otherwise, reconciliation's decision is shown, never the BGC Mining tools': fmqC (core by
  antiSMASH and SMIPS) is `tailoring` (MIBiG's own category, with its P1 and P10 conflicts), a kinase antiSMASH calls regulatory
  `unknown_conserved` (P12), the Elf1 ATPase antiSMASH calls transport `unknown_conserved`.

**What the views show now.** One pure helper, `web/src/utils/geneColour.ts` `geneRole(gene, bgc)`, decides the role of the gene table,
the gene panel, the MIBiG Synteny tab and the genomic track (and its minimap): BGC Annotate's role and level where BGC Annotate has a
summary of the gene from a run with an annotator, else the BGC Mining tools' role (`getGeneRoleColor`, T353 and T358; `noAnnotation`
says why: no summary in the dataset, no annotator ran, the gene is not in the summary), with `source`, `sourceWords` and `named`
("Regulation (BGC Annotate)", "Unknown (BGC Mining tools)"). It never reads the product and never weighs evidence (reconciliation
already read the BGC Mining tools' `antismash_gene_kind`, `corefinder_gene_role` and `miner_core_call` rows).
- **Gene table: the two role columns are merged.** "BGC Mining Role" (first, gliZ "Unknown") and "BGC Annotate Role" become one
  "Role (Source)" column (the chip, its source under it), then "Level" (BGC Annotate's, or "Not computed" / "Not in the summary"
  when the role is the BGC Mining tools'). Why: step 0 shows BGC Annotate's role is the combination the user asked for, so a first
  column with the BGC Mining tools' kind alone would keep showing "Unknown" for gliZ beside it; the BGC Mining tools' view stays
  one click away on the track. The note above the table says what the role is built from; a cluster BGC Annotate gives no role
  says "Roles from the BGC Mining tools: BGC Annotate's role and level are not computed." and why.
- **Gene panel**: the chip is the role shown, then "role from BGC Annotate" and the level (or "role from BGC Mining tools"); the
  BGC Annotate section keeps its summary and the evidence button, without a second chip.
- **MIBiG Synteny tab**: a query gene's fill is the role shown, and its role and source are now said in words (the pair's name,
  the figure's accessible name, and a legend on the page, "Query gene: Tailoring (BGC Annotate)", the same as the export's): T353
  noted the page said it by colour alone.
- **Track**: the modes are "Role" (the default) and, beside a BGC Annotate summary, "BGC Mining tools only"; each arrow's name, its
  popover ("Role from: BGC Annotate") and the legend name the source. A gene the summary does not list takes the BGC Mining tools'
  role, said so (until now a neutral "Not in the BGC Annotate summary" fill). `annotatedRole` (no caller left) is removed.

**Which genes change what they show** (base `origin/main` `9815f9a6` against this branch, both served from the same scratch trees,
headless Chrome 155 with the cache off; `scratchpad/T371/web/{render,compare}.mjs`). Every gene of every BGC of both chromosomes
at 1280 px light, five views read from the rendered page: the gene table's role cell, the gene panel's chip (a click on each row),
the track's arrows in each mode, the MIBiG Synteny query genes. 0 of 344 genes show a role that differs from its own build's helper
in any view (base: the BGC Mining role in the table's first role column, the panel and the synteny fill, BGC Annotate's on the
track; branch: `geneRole`). Against the base:
- gene table first role column, gene panel chip: every gene now shows BGC Annotate's role. Same role in other words (Core
  Biosynthetic to Scaffold biosynthesis, Additional / Tailoring to Tailoring, Unknown to Unknown, conserved ...): 113 of 177 and
  129 of 167. **A different role: 64 of 177 on chromosome 6** (Unknown to Regulation 11: gliZ, fsqA, atfD, AFUA_6G00400, 07230, 08540,
  08550, 09580, 12020, 12130, 12160; Unknown to Transport 8, Additional / Tailoring to Transport 1; Unknown to Tailoring 11: gliN,
  fmpB, fqzB, pyr5, pyr7, pyr8, och2 ...; Unknown to Other enzymatic 11; Additional / Tailoring to Other enzymatic 8: gliI, pyr1,
  the zinc metallopeptidase ...; Additional / Tailoring to Unknown, conserved 7: gliT ...; Core Biosynthetic to Tailoring 2: fmqC,
  the UstYa oxidase; Core Biosynthetic, Transport / Efflux, Regulator / TF to Unknown, conserved 1 each; Unknown to
  Transposable-element-derived 1, to Scaffold biosynthesis 1) and **38 of 167 on chromosome 5** (Unknown to Regulation 10: xanC
  and the nine others; Unknown to Transport 9, Additional / Tailoring to Transport 2; Unknown to Other enzymatic 6; Unknown to
  Tailoring 4; Additional / Tailoring to Unknown, conserved 6; Regulator / TF to Unknown, conserved 1, the kinase AFUA_5G04130).
  With main's consolidation AFUA_6G06730 would read Transport / Efflux from the BGC Mining tools (T358; this tree predates it), so
  chromosome 6 would count 63.
- MIBiG Synteny query genes: 18 and 10 query genes, of which 7 and 3 change role (fmqC Core Biosynthetic to Tailoring; fmpB, fqzB,
  pyr5, pyr7, pyr8 Unknown to Tailoring; pyr1 to Other enzymatic; AFUA_5G00135 and AFUA_5G01550 to Regulation, AFUA_5G15010 to
  Transport).
- Track: 0 genes change colour or role words in the default mode (it already showed BGC Annotate's role), 0 in the BGC Mining
  tools mode; the arrows' names, the popover and the legend now add the source.
- With no annotator run (T281's `NC_007199.1_noann` tree, branch only): every gene's role is the BGC Mining tools', said so (gliZ
  "Unknown (BGC Mining tools)", level "Not computed"), and the track offers one mode, worded.

Screenshots (`scratchpad/T371/web/out-{base,branch}/`, `shots-*`, `out-noann/`): BGC_007 (gliZ selected) and BGC_003 (fsqA
selected) of chromosome 6 and BGC_002 of chromosome 5, track, gene table, gene panel and synteny card at 1280 and 390 px, light and
dark: no sideways scroll (`scrollWidth` = `clientWidth`, `innerWidth` = device width at 390 px), no console error. The table is one
column narrower; the note grew by about two lines (13 lines at 390 px).

**Tests.** `web/src/tests/geneRole.test.mjs` (new): a battery on real records (`geneRole.records.json`: 96 genes of the two runs,
with their identity labels, `function`, `is_core` and BGC Annotate's summaries as the server merges them): a hand-written oracle of
42 genes (the user's examples first, P7 and P12 cases, the BGC Mining tools' role of each when BGC Annotate gives none), every gene
against the summary reconciliation wrote, identity labels that never change a role, prototype role names, the modes and the legend;
16 module mutants (the tools' role always, the tools winning over BGC Annotate's unknown, a core call winning, the product read,
the sources swapped, the level dropped, an Unknown fallback, the reason lost, a prototype lookup, the two modes swapped or merged,
tags, the mining mode offered with no summary, the legend's source, order and keying) all caught. `frontendGuidelines.test.mjs`
(T371 block): a TypeScript-AST scan fails a read of `function` / `is_core` outside `colorScales.ts`, any use of `getGeneRoleColor`
outside `geneColour.ts`, and a summary's `.gene.role` outside `components/annotation/` (8 read mutants caught, 3 allowed samples
pass), and pins the source words in the four views (12 view mutants caught); the T261, T281, T207, T310 and T353 pins follow the new
columns, words and anchors. `annotationRecord.test.mjs`' track block follows the new modes.

**Not done / noticed.** Firefox and Safari not rendered; no keyboard sweep (no focus behaviour changed). The track's legend repeats
"(BGC Annotate)" on every entry (unambiguous, a little verbose). AFUA_6G11930 is card T386 (decision needed).
