# T303 · Web: the navigation strip no longer fits at 1366 and 1440 px with the five-step labels

**Status:** done (branch `t303-compact-step-tabs`, <this commit>; option B applied in `Navbar.tsx` and pinned in `frontendGuidelines.test.mjs`; `npm --prefix web test` 1128 pass / 0 fail / 18 skipped as on the base and `npm --prefix web run build` green; measured in headless Chrome 155 on the demo sample, base against branch, 1440 / 1366 / 1280 / 1024 / 768 / 390 / 320 px, light and dark: the strip fits at 1440, 1366 and 1280 px, nothing moves at 1024 px and below; at 1280 to 1440 px the header is 6 px shorter because the strip's scrollbar is gone; not run: Firefox and Safari, a real phone)

**Feature:** Five steps (found while running T253)

Web · effort S · depends on: T253 (its branch) · spec: `docs/pipeline_five_steps.md` §3.8 (Navbar labels are badge + display
title from the catalogue), CLAUDE.md "Pages must fit 390 and 320 px" (T124: a change to the Navbar is compared with the base at
1280, 1024 and 768 px, where it must not move a pixel), T161/T180 (a strip of tabs scrolls sideways and reveals a focused tab)

## Decided (the user, 2026-10-21, decision 42)

- Option B, "Compact step tabs": the four step tabs lose their icons (the badge names the step) and every tab's padding goes
  from `px-3` to `px-2`; the labels stay the catalogue's (§3.8). The Task card applies as written: the strip measured at 1440,
  1366, 1280, 1024, 768, 390 and 320 px, light and dark, against the base, with the header's height unmoved at 1280, 1024 and
  768 px.
- T351 (the BGC Annotate step page) adds a fifth step tab to the same strip: whichever of the two cards runs second measures the
  strip with five tabs in this compact form.

## Why this card exists (measured on 2026-10-19, branch `t253-five-steps-web-stages-and-labels-from-one-catalogue`)

T253 labels the four step tabs of the header's navigation strip with the catalogue's badge and title, as §3.8 decides:
"Step 1: BGC Mining", "Step 3: Chemical Structure", "Step 4: Chemical Classification", "Step 5: Bioactivity & Properties"
(base: "Step 2: Chemical Structures", "Step 3: Chemotaxonomy", "Step 4: Bioactivity"). The two longer titles make the strip
104 px wider. Measured in headless Chrome 155 with a sample loaded (`navwidth.mjs` of the T253 scratchpad: the strip's
`scrollWidth` / `clientWidth`):

| Window | base (`t252`) | T253 |
| --- | --- | --- |
| 1440 and 1366 px | 1214 / 1214, fits | 1318 / 1214, scrolls (GCF Network half hidden) |
| 1280 px | 1212 / 1208, scrolls by 4 px | 1318 / 1208, scrolls |
| 1024 to 320 px | scrolls | scrolls (106 px more) |

The header's height is unchanged at every width (1280 / 1024 / 768 px: 155 / 155 / 210 px on both builds), nothing leaves the
page sideways, and the strip keeps T180's reveal of a keyboard-focused tab. What changes is that a wide desktop window, where
every tab used to be in view, now shows the last one cut and a scrollbar under the strip.

## Options (for the user)

- **A. Accept it** (the strip is a sideways scroller by design and already scrolled at 1280 px and below). No change.
- **B. Compact step tabs**: drop the four step tabs' icons (the badge names the step) and tighten every tab's padding
  (`px-3` to `px-2`): about 110 px saved, so the strip fits again at 1366 and 1440 px (not at 1280 px, as on the base). The
  labels stay the catalogue's.
- **C. Badge as a chip**: render the badge as a small chip ("3") before the title in the strip only, keeping `stepLabel` as the
  tab's accessible name. Saves about 150 px; changes how the badge looks in the header only.

Recommendation: B (the labels and the badge stay as §3.8 decided; only the tabs' chrome shrinks).

## Task card

Files: `web/src/components/layout/Navbar.tsx`, `web/src/tests/frontendGuidelines.test.mjs` (pin the chosen classes; the T180
strip scan and the T143 focus rings stay green).

Do: apply the option the user chooses; measure the strip at 1440, 1366, 1280, 1024, 768, 390 and 320 px, light and dark, against
T253's build and the base, and check that the header's height does not move at 1280, 1024 and 768 px.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web): the navigation strip fits wide windows with the five-step labels`

## Outcome

Option B as decided (decision 42). `web/src/components/layout/Navbar.tsx`: the four step tabs carry no icon (`STEP_ICONS`
and the five step icons' imports are gone, `dashboardItems` is `{ id, label, path }`, `renderNavButton`'s `icon` is optional and
the `<Icon>` is drawn only for an item that has one) and every tab of the strip takes `px-2` instead of `px-3`. Home, BGC
Explorer, BGC Visualizer, GCF Network and, below 768 px, About and How to Use keep their icon. The labels are the catalogue's
(`stepLabel`, unchanged); T180's `onFocus={revealFocused}` + `scroll-m-1.5` and the T143 ring are on the same button, untouched.

Measured (headless Chrome 155 CDP, `funsuite view` on a scratch copy of the demo results `NC_007199.1`, port 8303 for the base
build and 8304 for the branch build, base = `origin/main` `03395c26`, sample loaded, `#/bgc-mining`, `#/gcf-network` and `#/`;
scripts in `$SCRATCH/T303/`: `measure.mjs`, `compare.mjs`, `focusshots.mjs`, `ring.py`):

| Window | strip content / box, base | strip content / box, branch | header height, base -> branch |
| --- | --- | --- | --- |
| 1440 px | 1318 / 1214, scrolls | 1174 / 1214, fits | 155.19 -> 149.19 px |
| 1366 px | 1318 / 1214, scrolls | 1174 / 1214, fits | 155.19 -> 149.19 px |
| 1280 px | 1318 / 1208, scrolls | 1174 / 1208, fits | 155.19 -> 149.19 px |
| 1024 px | 1318 / 952, scrolls | 1174 / 952, scrolls | 155.19 -> 155.19 px |
| 768 px (desktop, mobile emulation) | 1318 / 712 (718), scrolls | 1174 / 712 (718), scrolls | 210.38 and 176.78 unchanged |
| 390 px, 320 px | 1575 / 350, 280 (356, 286 mobile) | 1415 / 350, 280 (356, 286 mobile) | 110 -> 110 px |

- The strip fits at 1366 and 1440 px as the card wanted, and also at 1280 px (the card estimated about 110 px saved and "not at
  1280"; the saving is 144 px: 4 icons and their 6 px gaps, and 8 px on each of the 8 tabs). At 1280 to 1440 px all 8 tabs are
  wholly in view (the base: 7 of 8), no label is clipped, every tab is at least 24 x 24 px.
- The header is 6 px LOWER at 1280 to 1440 px, which the card did not predict: where the strip scrolled it showed a 6 px classic
  scrollbar under the tabs, and it has none now (the 149 px is what a fitting strip gives; the card says the base before T253
  fitted at 1366 and 1440 px, not re-measured here). Every element below the header moves up 6 px, nothing else: of 642 element boxes outside
  the strip (BGC Mining page; 263 on the GCF page, 159 on the launcher), 614 / 233 / 132 move by exactly that and none by anything
  else. At 1024 px and below not one element moved (0 of 642 / 263 / 159, light and dark, mobile emulation on and off at 768, 390
  and 320 px), the header heights at 768 (210.38) and below 768 (110) are the base's, no page scrolls sideways (document
  `scrollWidth` equals `clientWidth` in every state) and, in mobile emulation, `innerWidth` stays the device width.
- Keyboard: real Tab and Shift+Tab through the strip at 1440, 1366, 1280, 1024, 768, 390 and 320 px, light and dark: the same
  order as the base (Home, Step 1, 3, 4, 5, BGC Explorer, BGC Visualizer, GCF Network; plus About Pipeline and How to Use below
  768 px), Shift+Tab is its exact reverse, every stop is `:focus-visible`. The settled ring (cyan-700 light, cyan-400 dark, read
  from pixels at DPR 2, 3 px outside the box on all four sides) is whole on Home, Step 1, 3, 4, 5, BGC Explorer, BGC Visualizer,
  GCF Network and How to Use, at 1440, 1280, 1024 and 390 px, light and dark, base and branch alike; the gap from a focused
  tab to the strip's edge is 5 px where it no longer scrolls (the base 4.7 px, T180's reveal, unchanged at 1024 px and below).
- Noise floor: the first load of a copied results tree enriches it in place and moved a few SVG and span boxes by 0.1 px in the
  first light-theme pass of the branch run; a second pass, and a base-against-base comparison, show 0 differences.

Tests (`frontendGuidelines.test.mjs`): the T154 pin `px-3 py-1.5 rounded-lg text-nav font-bold` became `px-2`, and a new block
(`compactStepTabFindings`, a TypeScript-AST scan of `Navbar.tsx`) fails on a padding other than `px-2` on the strip tab (or a second
horizontal padding), a step tab with an icon, a back `STEP_ICONS` or step-icon import, step tabs not built from
`stepsWithPages()`, a mandatory icon, an icon drawn unconditionally, any of the other tabs (Home, the three pages, About and How to
Use) losing its icon, and the tab losing `scroll-m-1.5` or its ring pair, with 15 mutants of the source. `steps.test.mjs` is unchanged
and green. Docs: `README.md`, `CLAUDE.md` (the 155-177 px header range now notes 149 px where the strip fits) and
`docs/pipeline_five_steps.md` §3.8.

For card T351 (a FIFTH step tab on the same strip): the strip's box is at most 1214 px at any window (`max-w-7xl` gives the
container 1216 px, the strip's border takes 2), so the content must be 1214 px or less. A "Step 2: BGC Annotate" tab, built the
same way (no icon, `px-2`), is 142.9 px wide and makes the strip 1321 px, 107 px too wide at 1440, 1366 and 1280 px (measured by
adding the tab to the live strip), so with five tabs it scrolls again at every window. Where the 107 px could come from, if T351
wants the strip to fit: the four icons that remain (Home and the three page tabs, 4 x 20 = 80 px), `gap-1` to `gap-0.5` (about
16 px) and `px-2` to `px-1.5` (about 36 px), about 132 px in all, which is cramped (without the padding change it is 96 px, 11
short); or accept the scroll (option A of this card) and keep T180's reveal.
The card T351 must also change `Navbar.tsx` `dashboardItems` (it takes the fifth tab by giving `STEP_ROUTES` a route for BGC
Annotate; `compactStepTabFindings` then needs nothing, because the item stays `{ id, label, path }`).
