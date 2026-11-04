# T330 · Annotation: the PTS1 Met and PTS2 Phe extensions are not in the papers the spec cited: keep them with a source, or restrict the rules to the classical consensus (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option C, keep both rules as built until T282's benchmark, then A or B)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T275 (stacked below) · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §9 (the PTS row) and
§14 item 2, and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- Option C (the sheet's "Keep them until the T282 benchmark"): the extended rules stay as T275 built them, every row says
  whether it is classical (`classical_consensus`), and nothing changes now. T282's benchmark measures whether the extended rows
  (`classical_consensus: false`) carry signal; then A (keep them with a verified source, e.g. Petriv et al. 2004 / Kechasov et
  al. 2020) or B (restrict to the classical consensus) follows from it, as the card's recommendation says. A note under T282's
  status names this measurement.

## Why this card exists

Card T275 coded the peroxisomal-signal rules its task gave: PTS1 = C-terminal `[SAC][KRH][LM]`, PTS2 =
`[RK][LVI].{5}[HQ][LAF]` wholly within the first 30 residues (`funsuite-heuristic:pts1` / `pts2`, E4). Spec §9 cited
Gould et al. 1989 for PTS1 and Swinkels et al. 1991 for PTS2 and asked T275 to check, letter for letter, that each
pattern is the paper's. It is not:

- **PTS1.** Gould et al. 1989 (J. Cell Biol. 108:1657–1664, PMID 2654139; read in full by T275 from the scanned PDF of
  PMC2115556) state the consensus Ser/Ala/Cys, Lys/His/Arg, **Leu**: methionine was not tested at the last position
  (Ile, Ser, Val, Glu, Lys and Phe abolished import). The Met of `[LM]` has no source T275 could verify.
- **PTS2.** Swinkels et al. 1991 (EMBO J. 10:3255–3262, PMID 1680677) found the amino-terminal signal of rat thiolase; its
  full text was not reachable from the host (only the abstract, which states no consensus). Kunze et al. 2011 (J. Biol.
  Chem. 286:45048–45062, PMID 22057399, read on PMC3247985) give the canonical consensus `(R/K)(L/V/I)X5(Q/H)(L/A)` and
  cite it to Glover et al. 1994 (J. Biol. Chem. 269:7558–7563); the Phe at the last position appears in Petriv et al.
  2004's much wider consensus `(R/K)(L/V/I/Q)X2(L/V/I/H/Q)(L/S/G/A/K)X(H/Q)(L/A/F)` (J. Mol. Biol. 341:119–134). The
  exact combination `[RK]-[LVI]-x5-[HQ][LAF]` is the genome screen of Kechasov et al. 2020 (Front. Cell Dev. Biol.
  8:593922, PMID 33330478), who attribute it to Kunze et al. 2011, which does not contain it.

T275 kept the card's patterns and wrote what each source states into spec §9 and the rows: each `peroxisomal_signal` row
carries `classical_consensus` (`true` when the motif is also `[SAC][KRH]L` / `[RK][LVI].{5}[HQ][LA]`) and the citation.
On Af293 chromosome 6's 177 BGC genes both hits (AFUA_6G03540's SKL, AFUA_6G03480's PTS2) are classical.

## The decision

- **A. Keep the extended rules** and give the extensions a verified source (for PTS1 Met: e.g. a later mutagenesis or
  a fungal PTS1 analysis; for PTS2: Petriv et al. 2004 / Kechasov et al. 2020 as above), read and cited in spec §9.
- **B. Restrict to the classical consensus** (`[SAC][KRH]L`, `[RK][LVI].{5}[HQ][LA]`): the rows then match the papers
  letter for letter; `classical_consensus` becomes always true and can go.
- **C. Keep both, as now**, and let T282's benchmark decide whether the extended rows (`classical_consensus: false`)
  carry signal.

Recommendation: C until T282 (nothing changes, every row says which kind it is), then A or B from the benchmark.

Files: `src/funsuite_bgc_np/bgc_annotate/localization.py` (`PTS1_RULE`, `PTS2_RULE`, `PTS_CONSENSUS_NOTE`),
`docs/bgc_annotate.md` §9 and §14, `tests/test_annotation_localization.py`.

Verify: `python -m pytest tests/test_annotation_localization.py -q`; for B, the localization version
(`LOCALIZATION_VERSION`) is raised so the cache is renewed.

Commit (B): `fix(annotation): restrict the PTS1 and PTS2 rules to the classical consensus`

## Board review (2026-11-04)

T282's gold set carries no peroxisomal labels (`expected_role` only), so decision 42's option C (wait for T282) cannot be met as written: ask the user to choose A or B now, or to add a PTS truth set to T441. `peroxisomal_signal` informs no level (`never_informs_level`), so the stake is a hint only.
