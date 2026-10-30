# T597 · Setup: compound structure table (MIBiG structures, retired-entry structures, PubChem resolution of FunBGCs names) with cross-source QC

**Status:** in progress (code, name rules and synonym table written and run on the real data; tests, recorded fixtures, docs, live build and offline rebuild remain)

**Feature:** setup · `curated_bgc/compounds.tsv` · curated pack 2026-10-30, lane Curated

Python · effort M · depends on: T596

## Why this card exists

FunBGCs records one "representative metabolite" name per entry and no structure; `structure_routing.analog_hits` states that "setup downloads no MIBiG structure and FunBGCs holds none", which is no longer true for MIBiG. Measured (PubChem PUG-REST, 2026-10-30, 766 distinct FunBGCs metabolite names): 509 resolve, each to a single InChIKey skeleton; 257 do not (family or plural names such as "sphingofungins", polymers such as "DHN-melanin", slash-joined pairs such as "triacetylfusarinine C/hydroxyferricrocin", whose parts also do not resolve by those names). Validated against MIBiG's own SMILES on 136 crosswalked same-name pairs: full InChIKey agreement 91, same skeleton with different stereochemistry 19, **different structure 17**, not found 9. The disagreements are in both directions: MIBiG's phomopsin A is C18H24O5 while the compound (PubChem) is the chlorinated hexapeptide C36H45ClN6O12; compactin differs by an opened lactone; "enniatin" resolves to another congener.

## Task

1. One row per distinct curated compound (MIBiG active, MIBiG retired, FunBGCs): name, synonyms, normalised SMILES, InChI, InChIKey, formula, monoisotopic mass (RDKit, version recorded), `structure_source` in the order `mibig` > `mibig_retired` > `pubchem_cid` (a MIBiG `databaseIds` PubChem CID) > `pubchem_name` > `none`, and the source accession(s).
2. Name resolution (FunBGCs names and MIBiG compounds without a structure) runs **at setup only**: PUG-REST name → CID; a name is resolved only if it gives one InChIKey skeleton; names matching the family/polymer/slash rules (a versioned list in `annotation_policies.yaml`) get `structure_source: none` with `reason`; a PI-maintained synonym table (`resources/curated_bgc/synonyms.tsv`) supplies names PubChem misses (TAFC). The raw JSON of every response, the property names requested and the retrieval date are kept in the asset.
3. **QC table** `compound_conflicts.tsv`: where two sources give a structure for the same compound (MIBiG SMILES vs its own PubChem CID; MIBiG vs PubChem by name; active vs retired MIBiG), record formula and skeleton agreement and Morgan-2 Tanimoto; a conflict sets `structure_conflict` on the compound and is shown, never resolved silently. The table doubles as an upstream report list for MIBiG curators.
4. Licences in the manifest: MIBiG CC BY 4.0; FunBGCs MIT; PubChem data as retrieved (record the PubChem release date).

## Acceptance

1. Gliotoxin resolves to InChIKey `FIVPIPIDMRVLAY-RBJBARPLSA-N` from MIBiG BGC0003307 (`structure_source: mibig`) and from PubChem CID 6223 by name, with no conflict.
2. Phomopsin A appears in `compound_conflicts.tsv` with the two formulae; "sphingofungins" and "DHN-melanin" have `structure_source: none` and a reason.
3. The validation numbers above are reproduced from the pinned raw responses (91 / 19 / 17 / 9 of 136).

Verify: unit tests on the resolver rules with recorded PubChem responses; setup offline from cache gives identical sha256.
