# T220 · Web: a gene that has a name is announced and popped over by its name alone, so its locus tag is never read except from the arrow's own text, which a narrow arrow has not (found in T207)

**Status:** done (t213-t220-t221-t211-t466-t467-t436-t222-web-follow-ups, this commit; `npm --prefix web test` and `run build` green, rendered in headless Chrome 157 on the Af293 tree (BGC_044, gliZ) at 1280 and 390 px, light and dark: the arrow's accessible name starts `gliZ, AFUA_6G09630, ...`, the popover has the `Locus tag:` row, an unnamed gene's has none)

**Feature:** Genomic track

Phase 4 · effort XS · depends on: T207 (a gene whose arrow has no room for its locus tag has none) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T207)

T207 leaves the locus tag out of a gene arrow whose body (the arrow less its head and 4 px, or the part of it in view) is under 8 px, selected, hovered or keyboard-focused too: on the demo's NC_007199.1 a selected gene's arrow carries its tag for 33 of the 165 genes at 1280 px, 14 at 768, 3 at 390 and 2 at 320 (97 have no role colour and never carry one, T178), so on a phone the arrow's own text is the exception. The gene is still named elsewhere, and this card is about the place where that name is not the locus tag:

- `GenomicTrackCanvas.tsx` `GeneArrow`: `const name = gene.gene_name || gene.locus_tag;` and the accessible name (`aria-label`) is `${name}, ${role}, ${product}, ${start} to ${end} bp, ${strand}`. A gene with a name (52 of the demo's 165: `gliZ`, `gliP`, `nrps9`) is announced as `gliZ`, never as `AFUA_6G09630`.
- The popover of a hover or a keyboard focus is titled `{hoveredGene.gene_name || hoveredGene.locus_tag}` and has no row for the locus tag.
- The gene table lists the locus tag under the name of a named gene, and the gene panel's heading (opened by a selection, T193) starts with it, so the tag is one click or one Enter away. What a person who only hovers or tabs over the track cannot learn is the locus tag of a named gene whose arrow is too narrow to carry it: they have the name.

A locus tag is the identifier of a gene in the genome annotation, the one a sample sheet, the CASSIS anchors and the MIBiG synteny table use, so a named gene's popover and accessible name should carry it.

## Task card

**T220 · Add the locus tag to the popover and the accessible name of a gene that has a name** — XS · implementation

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` (`GeneArrow`'s `label`, the popover's header or a row), `web/src/tests/frontendGuidelines.test.mjs` (the T207 scan pins the current name and title: update it with the change).

Proposal (the user decides): a gene whose `gene_name` is not its `locus_tag` keeps its name first and gains the locus tag after it, in the accessible name (`gliZ, AFUA_6G09630, Core biosynthetic, ...`) and as a `Locus tag:` row in the popover (the same label / value pair the other rows use, `font-mono`). The popover's placement is measured from the arrow and does not read the popover's height (`placePopover`), so one more row only makes the box taller; a gene with no name is unchanged (its name is its locus tag). Check the popover's box on a named and an unnamed gene at 1280, 390 and 320 px, and that no resting element moves (the popover exists only while a gene is hovered or focused).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8220 --no-browser   # #/bgcs/BGC_007_NC_007199.1: hover gliZ, then Tab onto it
```

Done when: the popover and the accessible name of a named gene carry its locus tag, an unnamed gene's are as they were, the scan pins both, and the render check was done.

Commit: `fix(web): the popover and the accessible name of a named gene carry its locus tag`

## Decided (the user, 2026-11-07, board decision 84)

"Yes": the card's proposal as written. A gene whose `gene_name` is not its `locus_tag` keeps its name first and gains the locus tag after it in the track arrow's accessible name and as a `Locus tag:` row (`font-mono`) in the popover.

## Outcome

`geneIdentity(gene)` in `web/src/utils/annotationRecord.ts` (the one reader of the input's identity labels: the comparison of a name with the locus tag is a decision the T310 / T353 scan keeps out of components) gives `name`, `locusTagBeside` (null for an unnamed gene or a name equal to the tag) and `nameWithLocusTag`. `GenomicTrackCanvas.tsx` uses it for the arrow's `aria-label` (`gliZ, AFUA_6G09630, Regulation (BGC Annotate), ...`) and for the popover's title and the new `Locus tag:` row (drawn only for a named gene; an unnamed gene's popover and name are as before, and nothing at rest moves because the popover exists only while a gene is hovered or focused). Tests: `annotationRecord.test.mjs` (oracle over the real product fixture's named genes, the unnamed edges, 3 mutants), the T207 block of `frontendGuidelines.test.mjs` (the name, the title and the rows `['Locus tag', 'Role from', 'Product']`, with mutants) and the T310 scan's expectations (the track reads no label itself). `docs/bgc_mining.md` Track 1 says it.
