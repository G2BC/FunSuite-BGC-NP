# T303 · Web: the navigation strip no longer fits at 1366 and 1440 px with the five-step labels

**Status:** todo (decided 2026-10-21, decision 42: option B, compact step tabs: no icons on the four step tabs and `px-2` padding)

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

(empty until the card is run)
