# T216 · Web: the GCF node's keyboard focus ring reads under 3:1 on some rays where it lies over a neighbour's tone-alike shape or the family fill (found in T199)

**Status:** done (settled by T200's ring-tone change, t200-web-svg-focus-ring-third-stroke-for-every-fill; the GCF node's keyboard focus ring, ring-on against ring-off, 24 rays per node, 70 configurations (a family of nine, five families, 36 BGCs, orbit and grid, 1280 and 390 px, light and dark, DPR 1 and 2, with and without a node selected; 792 node-states, 19,008 rays): 217 rays under 3:1 on the base (worst 1.55) to 4 (worst 2.11, card T222: three on one node whose ray runs along its family's cyan label or dashed edge, one unchanged from the base); not verified in Firefox or Safari)

Phase 4 · effort S · depends on: T199, T200 (the user's decision on the ring's tones) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Decided (the user, 2026-10-07)

**Decided by T200's ring-tone decision.** The user decided ONE tone for the three rings that share `SvgFocusRing` (T200, T212, T216): the card T200's candidate, a third stroke, a 1 px line in the canvas colour on each side of the neutral stroke. The "wait for the user's decision on T200 first" of the task card is answered: this card applies that stroke to the GCF node's ring (in `SvgFocusRing`, shared by the three figures), keeps the stroke widths in CSS px and the T181 offsets, and measures the matrix of the "Why" again (no ray under 3:1).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T199)

T199 made the GCF node's keyboard ring the last layer of the figure, so nothing covers it. What is left is the ring's OWN contrast against what lies under it, which T199 measured but did not change. Method (headless Chrome 154, the keyboard-focused state against the same state with the ring group hidden, 24 rays per node, along each ray the best contrast between the two frames inside the ring's band; a ray is "low" below 3:1; 44 configurations of the verification-only family of nine `v`, five families `m` and the 36-BGC stress sample `x`, 1280 and 390 px, light and dark, DPR 1 and 2, orbit and grid, with and without the node selected, 504 node-states): on the T199 branch **71 of 12,096 rays (0.6 %) read under 3:1**, in 13 of the 44 configurations and 51 of the 504 node-states, the worst 1.81:1 (the five-family sample, dark, 1280 px, a node selected); the base read 306 such rays (the ring itself was partly gone). Of the 71, 47 are rays where the ring alone (every other node and every label hidden) reads 3:1 or more but the ring in place reads less, so a neighbour's glow or body is under it (probably a cyan ring stroke over a cyan glow, or the white neutral stroke over a pale node fill: the tones were not read per pixel); 24 are low with every other node hidden too, so over the family's own fill or the canvas (17 of them in the five-family sample, dark, 1280 px). It is the same class as card T200 (the track gene's ring in dark mode) and T212 (the scatter's): the ring is two tones (slate-900 / white under cyan-700 / cyan-400) and a shape of a near tone under it leaves one of them nothing to contrast with.

## Task card

**T216 · Keep the GCF node's ring at 3:1 on every ray** — S · spec — wait for the user's decision on T200 first; the fix should be the same for all three figures.

Files: `web/src/components/common/SvgFocusRing.tsx`, `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce on the base of this card: the matrix above (the verification-only variants; `make_variants.py` of T187 / the T199 scratch scripts, which may be wiped: rebuild a variant from the demo report by giving its BGCs a shared `gcf_id`, never bundled).
2. Apply the ring tone chosen in T200 (for example a third, contrasting tone between the two, or a wider neutral stroke), in `SvgFocusRing` so the three figures share it; keep the stroke widths in CSS px and the T181 offsets.
3. Measure after: no ray under 3:1 at the configurations above, and a bounding-rect A/B of the unaffected pages (0 moved).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8216 --no-browser   # RESULTS = a copy of the demo results plus the one-family variant
```

Done when: no ray of a focused GCF node's ring reads under 3:1 in either theme at 1280 and 390 px, the frontend tests and build pass, and the render check was done.

Commit: `fix(web): the focus ring keeps 3:1 over a neighbouring node's tone`
