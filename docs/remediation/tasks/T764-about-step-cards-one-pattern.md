# T764 · The About page's six step panels follow one pattern, and a step has one colour

**Status:** done (t764-about-step-cards-one-pattern, this commit; `npm --prefix web test` and `npm --prefix web run build` green, headless Chrome at 1440, 1024, 768, 390 and 320 px in both themes: the six panels have one height at every width; the Python unit tier unchanged, nothing under `src/` or `tests/` was touched)

**Feature:** Web

Web · effort S · depends on: T758 (the reviewed About page) · the user, 2026-11-08: "About Pipeline is not good yet. opt-in: Gene Prediction is not included (the respective tools also). each one of the 6 cards must keep almost the same structure and size. Review the text and the patterns." and, the same day, "choose a color for Step 2 BGC Annotate and highlight the tools in the description"

## The problem

The user looked at an older build of the About page (`#/pipeline`) that still had the old "Structure Routing", "Classification of the Predicted Structure" and "Bioactivity: Not Yet Predicted" panels and no Gene Prediction. Those are gone from `main` (nothing like them is left: the rendered test scans for them and for "not yet", "coming soon" and "planned"), but the six step panels that replaced them were still uneven:

- their bodies ran from 539 to 1,125 characters (1,260 to 676 rendered, rows of 728 px against 618 px at 1440 px, 531 to 814 px at 390 px);
- the subtitles followed three patterns (a kind, a list of tools, a list of what is produced), and "Outputs" mixed file names (`bgc_annotate.json, evidence/*.tsv, exports/`) with descriptions;
- the tools were highlighted in four panels and plain in BGC Annotate;
- BGC Annotate was the one grey panel (slate), the five others had a hue;
- the encyclopedia lacked two Gene Prediction rows the code runs (the Pfam scan, starfish's six-family search), and its section was a bare `div` with a heading in another form than the other sections.

## What was done

- **One pattern for the six panels** (`StepCard` of `pages/AboutPage.tsx`), in this order: the step badge and icon; the title (from the catalogue) with a chip, **Opt-in** (dashed) for Gene Prediction and **Default** for the five others; a one-line subtitle of 40 to 60 characters; ONE paragraph of 220 to 310 characters saying what the step does and decides; a **Tools** line (the main tools by name, an opt-in one marked `(opt-in)`); an **Outputs** line (what the step gives, in words, then the main file type in parentheses). The grid is `auto-rows-fr` and each panel `h-full flex flex-col`, so the six have one height. Text lengths: subtitle + paragraph + Tools + Outputs are 430 to 496 characters (before 627 to 1,211), within 9 % of the median.
- **Tools are highlighted the same way everywhere**: a `<Tool step={...}>` is a `<strong>` in the colour of its step, in the paragraph and in the Tools line (BGC Annotate's names were plain).
- **A colour for BGC Annotate: indigo**, from `web/src/utils/stepColors.ts`, the ONE place a step's hue is chosen (teal, cyan, indigo, emerald, purple, amber). The About page's panels and the home page's step tiles read it (the home tile of BGC Annotate was grey, too); no other place of the app gives a step a colour (the Progress page, the step pages and the BGC page's step tabs are neutral). Contrast, computed from Tailwind's palette: text `indigo-700` on white / slate-50 / slate-100 7.90 / 7.55 / 7.21:1, `indigo-300` and `indigo-400` on dark-950 / dark-900 / dark-800 10.00 / 9.63 / 8.37:1 and 6.68 / 6.43 / 5.60:1; the badge's outline moved from slate to the step's hue in all six steps (3:1 and more in both themes); the panel's own outline stays decoration, like every panel of the app.
- **The encyclopedia and the headings**: rows added for the Pfam scan (Pfam 38.2 with HMMER 3.4 through pyhmmer; Paysan-Lafosse et al. 2025, 10.1093/nar/gkae997, resolved against Crossref on 2026-11-08) and for starfish in Gene Prediction (six Starship families); the intact-model gate's row also says the relaxed rescue and the related-species projection; the section is a labelled `section` with an `h2` id like the others, and the headings are Title Case ("Thresholds: The Web App Runs the Documented Defaults", "Tool Encyclopedia, Integration Status and References"); the Steps paragraph says the opt-in mark and that BGC Annotate also annotates every gene Gene Prediction kept.
- **Moved to the encyclopedia** (already there): the list of annotators of BGC Annotate (InterProScan and SMIPS on the proteins of the BGCs only, the references, orthology, CAZymes, peptidases, transporters, ConTP, integrity, P450, HIT-EC, the virulence and resistance annotators, the curated match), the structure route words, the NPClassifier / ClassyFire notes on fragments, Deep-PK's privacy statement.
- **Tests**: a block of `frontendGuidelines.test.mjs` parses the six `StepCard`s with the TypeScript compiler (structure, subtitle, one paragraph, Tools, Outputs, text length within 15 % of the median, every tool highlighted in its own step's colour) with 33 mutants, and computes the contrast of every tone of `stepColors.ts` with 8; `aboutHelpPages.test.mjs` renders the six panels and checks the chip, the highlighted tools, the Outputs form and the sizes, and that the page promises nothing ("not yet", "coming soon", "planned"). The pins that read the old paragraph of annotators (the ConTP entry, the structure-route scan, the catalogue block) now read the Tools line and the new text.
- `docs/web_app.md`, `docs/tools.md` (two rows, and the stale `AboutPipelinePage.tsx` path) and `CLAUDE.md` describe it.

## Outcome

Measured in headless Chrome 157 (a scratch `funsuite view` on port 8090, the base on 8091), the six panels' heights in px, before then after:

| Width | Before | After |
| --- | --- | --- |
| 1440 | 728, 728, 728, 618, 618, 618 | 442.5 each |
| 1024 | 921 (three), 726 (three) | 527.4 each |
| 768 | 705, 705, 815, 815, 596, 596 | 484.1 each |
| 390 | 531, 661, 815, 640, 596, 531 | 462.5 each |
| 320 | 640, 791, 1,008, 791, 705, 640 | 555 each |

No horizontal page scroll at any width, in either theme; every tool of the Tools line is a `<strong>` in its step's colour (computed colour of BGC Annotate: rgb(67, 56, 202), `indigo-700`).

Noticed, not changed: `NOTICE` (line 253) and `src/funsuite_bgc_np/pfam_db.py` (line 74) cite Pfam as DOI 10.1093/nar/gkae1011, which Crossref resolves to a PRIDE paper; the Pfam 2025 paper is 10.1093/nar/gkae997. A one-line fix for each, outside this card.
