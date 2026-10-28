# T462 · ClassyFire: the Fiehn mirror answers a stereo InChIKey with the flat entity, and the client refuses it

**Status:** done (branch `t462-classyfire-stereo-free-match`, this commit, stacked on `t452-step-status-levels`; `python -m pytest -m "not integration" -q` 5819 passed, 0 failed (the 29 new tests of `tests/test_classyfire_stereo_free.py` and 1 of `test_pipeline_runner.py` included; 16 source mutants of the match, cache, status and export code are each caught); `ruff check src workflow tests` 0; `npm --prefix web test` 1800 tests / 1782 pass / 0 fail / 18 skipped, `npm --prefix web run build` green; live: the real `funsuite chemical-classification` on a copy of the Af293 tree classified 2 of 4 structures (T452: 0 of 4), both `exact_inchikey` from the Wishart origin; the flagged path was exercised with the mirror's real recorded answers replayed through the real client and rendered in headless Chrome 156 at 1280 and 390 px, light and dark; unverified: a live run where the stereo-free answer is the only one on offer)

**Feature:** Chemical Classification (Step 4)

Python · effort S · audit issue C19 (the cause of "ClassyFire classified 0 of 4")

## Why this card exists

T452 made the step say `degraded` when ClassyFire classifies none of the structures. Running the real `funsuite chemical-classification` on a copy of the Af293 tree of the audit
(53 BGCs, 4 SMILES) against ClassyFire's real servers on 2026-10-28 reproduced the 0 of 4, and the reasons the step recorded say why, for two of the four SMILES:

> ClassyFire gave no usable answer for entity VDMMFAOUINDEGC-UFBFGSQYSA-N at https://cfb.fiehnlab.ucdavis.edu after 1 attempt(s): ClassyFire answered entity
> VDMMFAOUINDEGC-UHFFFAOYSA-N to a request for VDMMFAOUINDEGC-UFBFGSQYSA-N (HTTP 200)

The mirror answered HTTP 200 with the entity of the **flat** InChIKey (`...-UHFFFAOYSA-N`, no stereo layer) for the stereo key the client asked for, and `parse_entity_response` refuses an
entity whose `inchikey` is not the one requested (`ClassyFireResponseError`, not retryable). The other two SMILES had no entity on either host and the origin's query submission answered
HTTP 500 (`{"status":500,"error":"Internal Server Error"}`, as since 2026-09-23). Nothing was changed by T452.

## Task

1. Check by hand (two entity GETs at most) whether the mirror and the origin answer the flat key for the stereo structures of the Af293 run, and whether the flat entity describes the same molecule's classification.
2. Decide whether the client may take the flat entity when the stereo one is missing (a recorded deviation: `via` `entity_flat`, the requested and the answered key both kept, `method` unchanged, the hash of T452 on the answer), or keeps refusing it. The change is the user's call because it changes which structures get a ChemOnt class.
3. Tests with the recorded answers, docs (`docs/chemical_classification.md`, data dictionary §9).


## Decided

**Board decision 57, 2026-10-28 (PR #345, the user's answer to this card):** "when the mirror answers with the stereo-free entity of a stereo InChIKey, the client accepts it, flagged. It records
`matched_on: stereo_free_inchikey` with both keys, and the web says the class is of the compound without stereochemistry."

## Outcome

**What was found (live, 2026-10-28, three GETs).** The mirror answers HTTP 200 with the entity of the **stereo-free** key for both stereo keys of the Af293 run that T452 saw refused
(`VDMMFAOUINDEGC-UFBFGSQYSA-N` -> the entity of `VDMMFAOUINDEGC-UHFFFAOYSA-N`, `LSGOTAXPWMCUCK-RYUDHWBXSA-N` -> `LSGOTAXPWMCUCK-UHFFFAOYSA-N`; `_id` is the flat key: the mirror keeps one entity per
skeleton) with `classification_version` 2.1. **The Wishart origin answered HTTP 200 for the first stereo key with the entity of exactly that key**, and its kingdom, superclass, class, subclass and direct
parent are the same ChemOnt nodes as the mirror's flat entity (they differ in the alternative parents, the substituents and the `_id` / SMILES fields). The old client stopped at the mirror's refusal and never asked the
origin. The two real bodies of the mirror and the origin's are `tests/fixtures/classyfire/` (README: provenance).

**What changed.**
- `classyfire.py`: `entity_match(query_key, answered_key, flat_key)` is the one rule: `exact_inchikey`, or `stereo_free_inchikey` when the first block and the third block are the same and the second is `UHFFFAOYSA`
  (and, with RDKit's keys, the answered key is the structure's own `stereo_free_inchikey_from_smiles`, so a charged or isotope-labelled structure is not matched to a neutral entity); every other entity stays refused
  (`ClassyFireResponseError`, as before). `ClassyFireClient._lookup` keeps a stereo-free answer **and asks the next host** (an exact entity is better when one holds it; the Af293 live run took the origin's exact
  entities), and takes the stereo-free one only when no host holds the exact one, with T452's `RestResponse` of the answer that held it (hash of its body), never submitting a query. `ClassyFireResult` gains `entity_inchikey` and
  `matched_on` (`inchikey` stays the key asked), the cache entry carries both keys and the flag (an entry whose flag contradicts its keys is ignored; an entry written before T462 reads `matched_on` null: not recorded, never inferred, and
  a flat entity under a stereo key is not recognised as stereo-free from the keys).
- `chemical_classification.py`: `metadata.classyfire_stereo_free` in the report, a last TSV column `classyfire_matched_on` (21 columns). `step_status.py`: the answer counts as answered; `StepToolStatus.caveat` says it and
  `describe()` appends it to the summary. `server/pipeline_runner.py`: the ClassyFire card says how many classes are of the compound without stereochemistry.
- Contract: `models.py` (`CLASSYFIRE_MATCHED_ON`, `ClassyFireMatchedOn`, `CLASSYFIRE_STEREO_FREE_TEXT`, `StepToolStatus.caveat`) -> `bgc.ts` (`ClassyFireMatchedOn`, `ClassyFireMatchKeys`, `caveat`) -> `docs/data_dictionary.md` (§9, §13.B) ->
  `dataIngestion.test.mjs`.
- Web: `utils/classyfireMatch.ts` (the one reader of `matched_on` / `entity_inchikey`, one sentence constant `STEREO_FREE_CLASS_TEXT`), `components/common/ClassyFireMatchNote.tsx` (amber `role="note"` with the sentence and both keys in the
  ClassyFire panel of the Chemical Classification tab; one plain line for an exact answer or a report that does not record the match; the same sentence under a gallery tile that prints ClassyFire's class), `StepStatusNote` prints the caveat.
- Docs: `docs/chemical_classification.md` (§2.4, §3.2, the status section), `docs/data_dictionary.md`, `docs/pipeline_five_steps.md` §5.1, README, CLAUDE.md, `tests/fixtures/README.md`.

**Live check of the step** (`funsuite chemical-classification` on a copy of `results/GCF_000002655.1`, branch code asserted, ClassyFire's real servers, a fresh cache, 11 requests): **2 of 4 classified** (T452: 0 of 4), both
`exact_inchikey` from the origin; the other two: the origin's query submission still answers HTTP 500 and the structures have no entity. Step status: **degraded**, `ClassyFire answered 2 of 4 BGCs (...); Answered every eligible
item: NP-Classifier. Not requested: BGC-MAC, CHAMOIS.` With the mirror's real recorded answers replayed (no network, mirror only) the same step says `ClassyFire's class of the compound without stereochemistry (the service has no entry for this
stereoisomer): 2 of 2 BGCs with a ClassyFire answer.` after the level.

**Recorded deviation from the decision's letter.** The decision says the client accepts the mirror's stereo-free answer. It does, but only after the next host did not hold the exact entity: the user's wording ("the class is of the
compound without stereochemistry") is true of every flagged record, and the Wishart origin turned out to hold the exact entity, so asking it first gives the exact class and no flag for the two structures that started this card. Accepting at once
is a one-line change in `_lookup` if that is not wanted.

**Not done / unverified.** No live run produced a stereo-free answer as the only one on offer (the origin held the exact entity on 2026-10-28): that path is tested with the real recorded bodies and rendered from a real tree of the
step run over them. The two remaining SMILES have no entity and the origin refuses submissions (HTTP 500 since 2026-09-23): unchanged, not this card.
