---
paths:
  - "web/**"
---

# Frontend checklist (`web/`)

Rules are in `AGENTS.md` (Frontend Accessibility & Quality, Testing & Verification, Data Integrity). Before finishing any change under `web/`:

- Run `npm --prefix web test` (whole suite) and `npm --prefix web run build` (type check). Never finish with failures.
- New component/pattern → extend `web/src/tests/frontendGuidelines.test.mjs` to cover it.
- Font sizes and colors come only from the tokens in `web/src/index.css` and `web/tailwind.config.js`.
- Accent text colours (cyan, emerald, amber, teal, blue, purple, pink, rose) on a light surface are `-700` or darker, with their `dark:` pair (`text-cyan-700 dark:text-cyan-400`): `-600` is 3.68:1 on white and `-500` 2.43:1. A lucide icon (`aria-hidden`, `w-`/`h-`) may keep `-600` (3:1). White text needs a fill of `-700` or darker (also its `hover:` fill). A label on an inline class/role/tool fill takes `color` from `readableTextColor` (`utils/colorScales.ts`), never `text-white`. `frontendGuidelines.test.mjs` (T142) computes each pair from a hex table and fails under 4.5:1 / 3:1; a parent surface it cannot see goes in `PARENT_SURFACES` there, a pair owed to another card in `KNOWN_DEVIATIONS` with the card id.
- Focus ring (T143, T155): `focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none` (cyan-500 is 2.43:1 on white; never use it as a ring). `outline-none` is Tailwind 3's name (`outline-hidden` is Tailwind 4's and emits nothing here): a ring always comes with it (one indicator; the global outline stays only for an element with no ring), and a field with `focus:outline-none` keeps the ring pair beside its `focus:border-*`. Write Tailwind 3.4 names only (`shadow-sm`, `backdrop-blur-sm`, `bg-white/[0.98]`, not `shadow-xs`, `backdrop-blur-xs`, `bg-white/98`): `frontendGuidelines.test.mjs` runs the installed engine over every class and fails a name it draws no rule for. Add `focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900` when the ring touches a filled control, `focus-on-dark` + `focus-visible:ring-cyan-400` on a panel that is dark in both themes, and the same pair for a `focus:border-*`. The colours are the `focus` token in `tailwind.config.js` (read by `index.css` as `--focus-ring`, and by `SvgFocusRing` as `stroke-focus`); `frontendGuidelines.test.mjs` (T143) fails a ring or focus border under 3:1 on white, slate-50, slate-100 / dark-950, dark-900, dark-800, without its `dark:` pair, or merged into its own fill.
- Every surface/border/text class has its light + dark pair (`bg-white dark:bg-dark-900`, `text-slate-600 dark:text-slate-400`).
- No mock data or fallback scores in running views; show dual-theme empty states (see the `frontend-mock-data-policy` skill).
- Check 390 and 320 px: on every page you touched (also with the running-job pill in the header) `document.documentElement.scrollWidth` must not exceed `clientWidth` (`mobile: true` and `false`). A wide table or figure gets its own scroll wrapper (`overflow-x-auto`, positioned by `index.css`; `role="region"`, `aria-label`, `tabIndex={0}` and the focus ring when it holds no focusable control, T154: a scan in `frontendGuidelines.test.mjs` fails any scroller that is neither that nor the holder of a control, and a log or error text in a dark or `overflow-hidden` panel uses `focus-visible:ring-inset`); never `overflow-x: hidden` on the page. The sticky header is two compact rows below 768 px (110 px at 320-767, every `md:` class restores the desktop value; it scrolls away in a window under 500 px high), so a new header control must fit 320 px beside the brand and the running-job pill, or join the tab strip. A button or link with an `aria-label` and a visible label has a name that contains the visible words (SC 2.5.3: `Prev BGC: open the previous cluster`, not `Previous BGC`); the same suite scans for it.
- SVG click targets: a `<g>` / `<circle>` with `onClick` needs `role="button"`, `tabIndex`, `onKeyDown` and `aria-label`, a roving tabindex when the figure has many (arrows via `utils/graphNavigation.ts`), a target of at least 24 CSS px (a transparent hit shape), `SvgFocusRing` for the focus ring, Escape to close what it opens with the focus handed back, and a list or control that reaches the same thing without the figure. Decorative shapes are `aria-hidden="true"`.
- Before adding a component or utility, run the `ponytail` ladder: check `web/src/components`, `web/src/utils`, `web/src/services` and `web/package.json` first.

## Using `ui-ux-master` here

The FunSuite design system already exists, so the skill's "consistency" principle applies: `web/src/index.css` + `web/tailwind.config.js` are the Design System Master. Surface = product (scientific dashboard). Phase 1 only declares deviations; it does not pick a new style, palette or fonts.

- Inter + JetBrains Mono (loaded in `web/index.html`) stay; no font swaps unless asked.
- `AGENTS.md` class pairs win over "never pure white/black"; no palette rewrite.
- Target size: 24×24px is the enforced floor; aim for 44×44px on touch/mobile layouts where feasible.
- The 12.33px typography floor and token scale win over any skill sizing advice.
- New or changed animations get `motion-reduce:` variants; do not retrofit existing ones unless asked.
- Keep the skill's anti-pattern lint, empty/error states, semantic z-index, overflow handling and honesty rule: compute WCAG contrast with code, otherwise report "not verified".
- Refinement verbs are invoked as `/ui-ux-master <verb>` (e.g. `/ui-ux-master audit`) or in plain words; a bare `/audit` is not a command here.
