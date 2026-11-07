# T755 · Small follow-ups after decision 84

**Status:** in progress (t755-small-follow-ups-after-decision-84)

**Feature:** Five steps

Five steps, phase 1 · effort S · depends on: T752 (its branch), T436, T431, T300 · the user, 2026-11-07: "1-4 now"

## The four items

1. **CLAUDE.md's advisory ruff count.** "Verification commands" said ruff's built-in default rules (`ruff check --isolated`) give "~120 findings,
   mostly blind excepts". Measured with the CI environment's ruff (`ruff==0.16.7`): 1,421 on 2026-11-07, led by I001, RUF100, RUF012, RUF059 and
   ISC004; blind excepts (BLE001) are 44.
2. **The dashboard's BGC Annotate card says "Not computed"** for a sample with no BGC Annotate summary (`AnnotationNotComputed`, found by T436).
   Under decision 73 (T629, T630) only a failure keeps one short line and nothing else is said.
3. **A BGC Annotate column that is empty in every row of a listing table is still drawn** (the BGC Explorer, the dashboard's top hits, the two
   Discovery tables; since T436 a cell names only a failed reconciliation's recorded cause).
4. **Lines that still name a step by its number** in `docs/data_dictionary.md` and `docs/gene_prediction.md`, and the reason
   `tests/test_step_words.py` did not catch them.

## Outcome

(filled in below)
