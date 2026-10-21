# T353 · Web: the BGC Mining role colour reads keywords of the input's product label

**Status:** done (t353-web-the-bgc-mining-role-reads-no-product-keyword, <this commit>; the role is `is_core` then an exact table of the consolidation's `function` (antiSMASH gene kinds), checked against every value on 5 host reports; the scan (TypeScript AST over every source file: 24 reads of `product` / `gene_name`, all shown or searched) and the role oracle run 18 + 4 mutants; base vs branch rendered on NC_007199.1 and NC_007198.1 (gene table, track in BGC Mining colouring, MIBiG Synteny tab; 1280 / 390 px, light / dark): 19 of 177 and 16 of 167 genes change role, the same in the three views, each equal to its build's helper; web 1091 tests, build, pytest and ruff green. Not verified: the gene panel chip in a render (same helper), Firefox / Safari; CoreFinder labels kept outside `function` are card T358)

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

## Outcome

**What the BGC Mining role is built from now.** `getGeneRoleColor` (`web/src/utils/colorScales.ts`) reads two fields and
nothing else: `is_core` (a core gene of any BGC Mining tool: Core Biosynthetic), then the gene kind the consolidation records in
`function`, through one exact table, `BGC_MINING_ROLE_BY_GENE_KIND` (antiSMASH's `GeneFunction` vocabulary, which CoreFinder's
labels share): `biosynthetic` Core Biosynthetic, `biosynthetic-additional` Additional / Tailoring, `transport` Transport /
Efflux, `regulatory` Regulator / TF, `resistance` Resistance, `other` Unknown; any other value (none, `tailoring`, a prototype
key such as `constructor`) is Unknown. Its signature takes no `product`. The substring reading of `function` (`includes('reg')`,
`includes('bio')` ...) went with the product keywords: the table is the producer's vocabulary, checked in the test against the
values `merger.py` and `etl.py` write.

**The values on the host (read with `jq`, never `cat`).** Every gene of the five consolidated reports on this host carries one
of five `function` values: `biosynthetic` (always with `is_core`), `biosynthetic-additional`, `transport`, `regulatory`, `other`
(T281's NC_007199.1 and NC_007198.1 trees; `results/Rickiella_edulis`, `GCF_000585535.1`, `GCF_000219625.1`). antiSMASH's
`resistance` kind is not carried by the merger (it only copies `transport` / `regulatory`) and occurs nowhere. CoreFinder's
in-consolidation run records its tailoring call in `is_tailoring` and its transport and regulatory kinds in
`annotations.corefinder_function`, not in `function` (61 genes on GCF_000585535.1, 19 on GCF_000219625.1, 2 of them `regulatory` by antiSMASH, 1 on NC_007199.1):
the role does not read those, by choice, so the merge of the tools' labels stays in one place, the consolidation; card **T358**
proposes writing them into `function` (recommended, option A) or reading them in the web (B).

**Which genes change role** (base `5769ba7` vs this branch; the two Af293 chromosomes rendered, the others computed with the two
helpers): NC_007199.1 19 of 177 (Regulator to Unknown 12, among them gliZ, fsqA/fmpR, atfD and six other Zn(II)2Cys6 / C6 / bZIP
factors and the zinc ion transporter zrfD; Tailoring to Unknown 6: gliN, fsqC/fmpB, fmqB/fqzB, pyr5, a flavin monooxygenase,
an RNA methyltransferase; Regulator to Tailoring 1: the zinc metallopeptidase AFUA_6G09600, which antiSMASH calls
`biosynthetic-additional`); NC_007198.1 16 of 167 (Regulator to Unknown 11, Transport to Unknown 3 MFS transporters, Regulator
to Tailoring 2 zinc-binding alcohol dehydrogenases); Rickiella edulis 7 of 488 (a "Zinc resistance conferring protein" and a
"suppressor of disruption of TFIIS" among them); GCF_000585535.1 2 of 675; GCF_000219625.1 7 of 769. Every change is a product
keyword the tools never recorded: a gene whose BGC Mining tools say `other` is now Unknown whatever its submitter called it, and
in the BGC Mining colouring its arrow carries no locus tag (the T281 rule for Unknown); BGC Annotate's role, beside it in the
table and the default colouring of the track, is the pipeline's own annotation of the gene (decision 34).

**Live check** (port 8353, base and branch served one after the other over copies of T281's two trees, headless Chrome 155 with
the cache disabled; scripts in `scratchpad/T353/web/`). Every BGC of both samples at 1280 px light: the role of each gene in the
gene table, of each arrow in the track's BGC Mining colouring (from its accessible name) and of each query gene of the MIBiG
Synteny tab (from its fill): base vs branch 19 / 19 / 3 genes change on NC_007199.1 and 16 / 16 / 2 on NC_007198.1, the same
genes in the three views, and 0 rendered roles differ from their own build's helper. BGC_003 and BGC_007 of NC_007199.1 and
BGC_002 of NC_007198.1 at 1280 and 390 px, light and dark: screenshots of the three views, no sideways scroll, no console error.

**The note and the search field.** The note now says what the role is built from ("... never read for a role. The BGC Mining role
is what the BGC Mining tools record: Core Biosynthetic for a core gene of any of them, else the gene kind antiSMASH or CoreFinder
gives it (tailoring, transport, regulatory), else Unknown. ..."). Beside a note this long the search field of the same row
shrank (base: 166 px at 1280, 77 px at 640; with the longer note 107 px at 1280), so the two share a row from 1024 px only
(`lg:`), the field at its 18 rem: measured 288 px at 1280 and 1024, full width under the note from 768 to 320 px, no sideways
scroll at 1280, 1024, 768, 700, 640, 600 (desktop) and 430, 390, 320 (mobile), both themes.

**The scan (T261 extended).** `frontendGuidelines.test.mjs` "No view reads a gene's identity labels for a decision" parses
every source file of the running app with the TypeScript compiler and classifies each read of `product` or `gene_name`: shown (a
JSX child, a `title` / `aria-label` / `alt` / `name` value, a template or a local that is only shown), searched with the person's
own words (`<label>.toLowerCase().includes(<identifier>)` and its `&&` guard; an identifier bound to a literal is a keyword), or
the presence guard of a JSX child. Anything else fails with file:line. On the app it sees 24 reads, all allowed; 18 mutants (the
base reading restored, an optional keyword test, a regex, a comparison, a table key, a switch, an indexed read, a destructured
label, a search for a literal or a constant keyword, a class, a colour, a React key, a gene-name prefix, a local that is also
tested, a presence that picks a role, a guard that decides, a decision in the gene table) all fail it, and one allowed sample
passes. The role oracle (every vocabulary value and 12 non-values, core or not, 12 keywords in three spellings as product and
gene name, 12 real genes of the host's reports with their before / after roles) catches 4 module mutants (the product read
again, a loose match on the kind, `is_core` forgotten, a lookup through the prototype).

**Noticed, not done.** The MIBiG Synteny tab shows a query gene's BGC Mining role by its fill only on the page (the legend that
names it is in the export only), a use of colour alone that predates this card. The track's BGC Mining legend lists its five
roles whether or not the cluster has them (unchanged).
