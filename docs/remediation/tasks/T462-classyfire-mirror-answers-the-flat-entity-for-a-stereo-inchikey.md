# T462 · ClassyFire: the Fiehn mirror answers a stereo InChIKey with the flat entity, and the client refuses it

**Status:** todo (found by T452's live check, 2026-10-28; no decision needed to investigate, one is needed to change what the client accepts)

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
