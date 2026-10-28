# T490 · Swiss-Prot Fungi reference build: per-EC evidence codes and KEGG cross-references

**Status:** done with one gap (branch `t490-swissprot-per-ec-evidence-ko-xrefs`, this commit; per-EC evidence, the scope record and builder 3 are built and verified on the pinned file, a scratch rebuild into `$SCRATCH` and the whole Af293 tree: 0 of 1,066 genes and 0 of 53 BGC summaries change; **gap: UniProt has written no `DR   KO` line since release 2020_06, so `kegg_ko` is `[]` for all 38,451 entries; the route to a KO is card T496, a decision for the user**; not run: `funsuite setup --tools refhits` in the main checkout, a live Snakemake job, the web)

**Feature:** BGC Annotate · `reference_homology` (T270) · annotation pack 2026-10-28, lane EC, position 2

Python · effort M · depends on: none · prerequisite of T493 (S2 KO support), T474 (REF vote), T476 (names) · related: T445 (claim-level
ECO; this card stores the per-EC evidence T445 reads) · spec §17 · comparison rows A11, A08, A09

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U5** The Swiss-Prot reference set stays **Swiss-Prot Fungi** (UniProt's fungal division). A brief Ascomycota-only instruction of the same day was withdrawn by the user; scope = Fungi for Swiss-Prot and MIBiG 5.
- **U2** EC consensus is essential in BGC annotation. More EC sources are useful, and an EC predictor joins the consensus, as in the *R. edulis* annotation.

## Why this card exists

- **A11.** `reaction_class` and the REF vote of the EC consensus need evidence **per EC**, not per entry. 14 of the 37 Af293 E1 references behind reaction classes are experimental only through FUNCTION text.
- **A08/A09.** The S2 support of an eggNOG KO (a Swiss-Prot reference linked to the same KO) needs UniProt's `DR KO` cross-references. The builder drops them today.
- **Scope stays Fungi (U5).** The current build has 38,451 entries: 12,724 flagged experimental and 17,090 with an EC. Claude Science counted them from `third_party/refhits/swissprot_fungi.refs.tsv` on 2026-10-28; with the pinned taxdump, 35,345 are Ascomycota and 3,106 other fungi.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A11 · 'Experimentally characterised' not enforced per EC for reaction_class.** FunSuite today: swissprot_reference collects every EC of DE and CATALYTIC ACTIVITY whatever its own evidence tag. The entry is 'experimental' when FUNCTION, an EC or a CATALYTIC ACTIVITY carries ECO:0000269. reaction_class is the confirmed E1 reference's full EC list, from one reference and one source.
  Measured: FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 38 genes have a reaction_class. For 14 of the 37 Swiss-Prot E1 references behind them, the experimental basis is ECO:0000269 on FUNCTION only, with no experimental EC or CATALYTIC ACTIVITY. Examples: gliI Q4WMJ9 ('Probable aminotransferase') → EC 2.6.1.-; psoA Q4WAZ9 → EC 2.3.1.-, 6.3.2.-; fsqF Q4WD47 → EC 6.3.2.-; xanG Q4WED5 → EC 1.14.-.-. 25 of the 37 are self-hits (identity ≥0.99).
  Code: src/funsuite_bgc_np/refhits_db.py:621-651; src/funsuite_bgc_np/bgc_annotate/reconcile.py:909-919; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1352-1357; src/funsuite_bgc_np/resources/annotation_policies.yaml:83-85; docs/bgc_annotate.md:1899; docs/bgc_annotate.md:515-524
- **A09 · P4 primary-metabolism filter relies on uncorroborated eggNOG KOs.** FunSuite today: P4 reads any eggNOG kegg_ko on the 2,900-KO list. It flags housekeeping_candidate and, at a BGC edge, sets role housekeeping_likely unless the gene's own class gives a role at E3. eggNOG confidence is not read, and no KofamScan or Swiss-Prot corroboration is required.
  Measured: R. edulis §13 numbers above. FunSuite's own measured false positives (spec §23 item 10): K00002 from an aldo-keto reductase on a zinc ADH (AFUA_6G00510), K01593 on a transposase-domain protein (AFUA_6G09470), K01113 on a zinc ADH (AFUA_6G09590). On Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 95 genes flagged housekeeping_candidate and 29 housekeeping_likely. 40 of the 101 P4-list KO rows on flagged genes have eggNOG confidence 'low'; 5 of the 29 housekeeping_likely genes rest on a 'low' KO. Af293's own proteins are eggNOG seeds (median seed identity 1.0), so these figures are a best case for a novel genome.
  Code: src/funsuite_bgc_np/resources/annotation_policies.yaml:93-106; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1661-1678; docs/bgc_annotate.md:530-555; docs/bgc_annotate.md:3018-3025; src/funsuite_bgc_np/resources/primary_metabolism_kos.yaml:1-20

## Task

1. **Per-EC evidence.**
   - Parse `DE   EC=<ec> {ECO:...}` and each `CC   -!- CATALYTIC ACTIVITY:` block (its `EC=` and `Evidence={ECO:...}`).
   - Store `ec_evidence: {ec: [ECO codes]}` and `ec_experimental: [ec]`. An EC is experimental when ECO:0000269 sits on its CATALYTIC ACTIVITY block or on its `DE` EC.
   - The entry-level `experimental` flag keeps its current meaning; T445 owns that.
2. **KEGG cross-references.** Parse `DR   KO; Kxxxxx; -.` into `kegg_ko: [..]` (UniProt CC BY 4.0).
3. **Scope record.** The manifest and the `reference_homology` tool run record `taxon_scope: Fungi (UniProtKB taxonomic division; NCBI taxid 4751)`. The constant `REFERENCE_TAXON_SCOPE = {"swissprot": "fungi_division", "mibig": [4751]}` makes the scope explicit (any change is a data bump).
4. **Builder bump.** Same pinned `uniprot_sprot_fungi.dat.gz` (2026_03, same sha256), new builder version. Rebuild the leakage-free benchmark DIAMOND database (gold-set accessions and their neighbours at ≥ 95% identity) and report `benchmark_excluded.tsv` counts.
5. **Af293 regression.** No level or role change is expected; the new fields are read only by T493, T474 and T476. Report that the rows are otherwise identical.

## Files

`src/funsuite_bgc_np/refhits_db.py` · `src/funsuite_bgc_np/bgc_annotate/refhits.py` · `src/funsuite_bgc_np/defaults.py` ·
`src/funsuite_bgc_np/setup_tools.py` · `tests/test_refhits_db.py` · `tests/test_reference_homology.py` · `docs/bgc_annotate.md` §17 ·
`docs/data_dictionary.md`

## Verify

```bash
funsuite setup --tools refhits && funsuite setup --check-only --tools refhits
python -m pytest tests/test_refhits_db.py tests/test_reference_homology.py -q
```

## Acceptance

- Every Swiss-Prot Fungi reference has `ec_evidence`, `ec_experimental` and `kegg_ko` fields (empty lists allowed).
- The Outcome reports:
  - how many of the 17,090 EC-bearing entries have at least one experimental EC (expected ≤ 7,099, the number flagged experimental that carry an EC, memory M11);
  - how many entries carry a KO cross-reference.

Commit: `feat(refhits): per-EC evidence codes and KEGG cross-references in the Swiss-Prot Fungi build (T490)`

## What T445 already covered, and what T490 adds

- **T445 (merged, #349) had already:** the claim parser (`refhits_claims.py`: each `FUNCTION` sentence and each `CATALYTIC ACTIVITY`
  line is a claim with its category and its own evidence), the entry-level `experimental` (an experimentally evidenced *activity*),
  `experimental_claims` and `activity_claims`, and the `CATALYTIC ACTIVITY` parse with each line's EC numbers and `Evidence=`
  (`Claim.ec`, `Claim.eco`). It stored the entry's ECs as one list (`ec`) and one boolean (`source_details.ec_with_experimental_evidence`:
  a description tag). It stored **no evidence per EC number** and read **no cross-reference**.
- **T490 adds, on that parser (no second one):** `refhits_claims.ec_evidence` (the evidence codes of each EC, from its own description
  tag and from the `Evidence=` of the `CATALYTIC ACTIVITY` lines that name it, united) and, in the reference table, `ec_evidence`,
  `ec_experimental` and `kegg_ko`; the taxonomic scope of every database in the manifest, in the annotator's parameters and in its summary
  (`REFERENCE_TAXON_SCOPE`, `TAXON_SCOPE_RECORD`); builder version 3 (the pre-flight refuses version 2 and the changed scope), rows
  version 3. The entry-level `experimental` keeps T445's meaning: an experimental EC is no activity claim, so 487 entries have an
  experimental EC and are not `experimental`, and 780 of the 3,763 `experimental` entries with an EC have no experimental EC.
  The `DR   KO` parser is built and tested on a real record of release 2019_05, and finds nothing in the pinned file.

## Outcome

### Numbers (Acceptance)

The pinned `uniprot_sprot_fungi.dat.gz` (release 2026_03, sha256 `f48c3750...`), rebuilt into `$SCRATCH/T490/refhits` by calling
`bootstrap_refhits` (never `funsuite setup`; 307 s, DIAMOND 2.2.8), manifest `swissprot_fungi.ec_and_ko`:

| | entries |
| --- | --- |
| Swiss-Prot Fungi references (each has `ec_evidence`, `ec_experimental` and `kegg_ko`, empty lists allowed) | 38,451 |
| with an EC number | 17,090 (19,050 ECs, 6,910 with no tag at all) |
| **with at least one experimental EC** (`ECO:0000269` on the EC's own `CATALYTIC ACTIVITY` line or description tag) | **3,470** (3,989 ECs); the card expected at most 7,099, the entries T270's flag marked experimental with an EC (checked: 7,099 on the builder-1 table of the main checkout), and all 3,470 are among them |
| `experimental` (T445) and with an EC | 3,763; of them 780 have no experimental EC; 487 of the 3,470 are not `experimental` |
| **with a KO cross-reference** | **0** |

- **The KO gap.** The card said the builder drops `DR   KO; Kxxxxx; -.` lines; the pinned file has none. UniProt stopped writing the
  KO cross-reference with release 2020_06 (ADH1_YEAST, entry version 212 of release 2020_05 has it, version 213 of 2020_06 and every
  later one do not; the REST service of 2026_03 rejects `xref_ko`). The parser is built, strict (a `KO` line with no `K#####` id fails
  the build) and tested on that real 2019_05 record, so a source that carries the lines is read; the pinned one gives `[]`. The entries
  carry `DR   KEGG; <organism>:<gene>; -.` instead (27,117 entries): a KEGG gene, not a KO. **Card T496** (decision for the user,
  recommendation B: KofamScan on the references at setup, after T492) is where a reference gets its KO; **T493's S2 support cannot rest
  on this field until then.**
- Builder 2 against builder 3, same pinned file: the four FASTA files and the four benchmark FASTA files have the same sha256, the
  four `<db>.refs.tsv` differ only by the three keys (0 of 38,451 Swiss-Prot entries differ in any other key; MIBiG, MITE and FunBGCs
  entries carry them as `null`), and `benchmark_excluded.tsv` is the same file. The leakage-free benchmark counts: Swiss-Prot Fungi 38,304
  kept of 38,451 (130 leakage proteins, 17 neighbours at >= 95 % left out), MIBiG 39,846 of 40,007 (158, 3), MITE 512 of 519 (7, 0),
  FunBGCs 6,278 of 6,425 (121, 26); `leakage_not_found` is empty. `built_sha256["refs"]` of the Swiss-Prot source is now `234e9de4...`.

### Af293 regression (whole tree `GCF_000002655.1`, 1,066 genes; no level or role change expected, none found)

Base (this branch's base commit, T445's builder-2 databases of `$SCRATCH/T445/refhits`) and branch (this code, the builder-3 databases)
were both re-run on APFS clones of `results/GCF_000002655.1` (the main tree untouched) with `bgc_annotate` from the runner's own cache:
every heavy annotator's cache matched its key (InterProScan, eggNOG, dbCAN, CUPP, DeepLoc, MEROPS, TCDB: 0 chunks run, the guard that
refuses to run one never fired), `reference_homology` (DIAMOND, 24,617 rows) and reconciliation ran; peak 1.7 GB resident.

- Genes: **0 of 1,066** `GeneAnnotation` records differ in any field (levels E1 31, E2 14, E3 984, E5 37 on both sides; no role, class,
  `reaction_class`, flag, conflict, summary or evidence id changes); **0 of 53** BGC summaries differ; `reconciliation_version` equal.
- Evidence tables: the other 14 are byte for byte the same. `reference_homology.tsv`: 24,617 rows on both sides, **0** non-qualifier
  column differences, **0** rows whose qualifiers differ beyond the three new keys; the 9,314 Swiss-Prot rows carry a dict, a list and
  `[]` for `kegg_ko`, the other 15,303 rows `null`. The annotator's summary differs by `taxon_scope` alone.
- A11, measured on the branch (informational, nothing reads it yet): 25 genes have a `reaction_class` after T445 (it was 38 before); the
  24 with a Swiss-Prot E1-candidate row have 46 distinct such references, 36 with at least one experimental EC and **10 whose ECs have
  none** (`A0A1L9WLH9`, `A0A411PQN6`, `A0A4P8DJW8`, `W3XC32`, `C5FTN0`, ...): T474 can tell an EC that rests on an activity sentence
  alone from one an experiment named.

### Checks

- `python -m pytest -m "not integration" -q` (this worktree's `src`): 6,311 passed, 115 deselected, 706 subtests (5 min 33 s); the two integration tests of
  `tests/test_annotation_refhits.py` pass with DIAMOND (`FUNSUITE_MIBIG_BLAST_ENV`, `FUNSUITE_REFHITS_DIR` at the scratch databases).
  `ruff check src workflow tests`: 0.
- New: `tests/test_refhits_ec_evidence.py` (26 tests on whole real entries of the pinned file and a real 2019_05 record: ADH1_YEAST's
  three ECs with their own codes, an EC experimental through its `CATALYTIC ACTIVITY` line alone, an untagged EC, a similarity code that
  is never the experimental one, the entry flag unchanged, the KO parser, the manifest counts, the scope and its refusal), the fixture
  `tests/fixtures/annotation/ec_evidence/`, the four `refs/*.refs.tsv` of `tests/fixtures/annotation/reference_homology/` regenerated
  from the rebuild (same reference ids; builder-2 lines were first checked equal to the T445 rebuild's).
- The card's Files named `tests/test_refhits_db.py` and `tests/test_reference_homology.py`, which do not exist: the tests are
  `tests/test_annotation_refhits.py`, `tests/test_refhits_claims.py` and the new file. `setup_tools.py` and `defaults.py` needed no change:
  the builder version drives the rebuild through the existing pre-flight, and no number moved.

### Not done / open

- **KO for the references: card T496** (decision for the user).
- `funsuite setup --tools refhits` in the main checkout (only a scratch rebuild); a live Snakemake job; the web (no frontend change: the
  qualifiers are free-form and `web/src` does not name them).
- MIBiG's scope: `REFERENCE_TAXON_SCOPE["mibig"] = [4751]` is the scope of the fungal MIBiG 5 set of T491; this build still holds every
  taxon of MIBiG 4.0 and the manifest says so in words, not as a restriction. T491 applies the scope.

### Run it

```bash
funsuite setup --tools refhits            # once: rebuilds the reference databases (builder version 3); then check:
funsuite setup --check-only --tools refhits
python - <<'PY'
import json, pathlib
m = json.loads((pathlib.Path("third_party/refhits") / "manifest.json").read_text())
print(m["builder_version"], m["reference_taxon_scope"], m["databases"]["swissprot_fungi"]["ec_and_ko"])
PY
funsuite refhits results/NC_007199.1      # refhits.tsv now has the ec_experimental column
python -m pytest tests/test_refhits_ec_evidence.py tests/test_refhits_claims.py tests/test_annotation_refhits.py -q
```
