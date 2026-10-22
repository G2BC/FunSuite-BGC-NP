# T399 · Annotation: should a dbCAN method's own family name vote in the CAZy consensus? (decision card)

**Status:** done (t399-dbcan-single-method-family-votes, the commit that holds this line; option A built: dbCAN's `cazy_family_candidate` row (E4) is its vote in the CAZy consensus, never DIAMOND alone; measured on NC_007199.1 with `--cupp` and without: AFUA_6G00520 becomes `glycosyltransferase`/`tailoring`/E3 with `--cupp`, nothing changes without it, and the P4/P13 edge of AFUA_6G00510 moves with it; dbCAN re-read from its kept tables in 1.5 s, run_dbcan not run; not verified: a browser render (no UI file changed), a host other than this one)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T395 (stacked below) · helps: T348

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §6.2 P8, §19.5 and §23.11.

## Decided (the user, 2026-10-22, decision 46)

- Option A, against the recommendation (B): a family named by dbCAN-sub or dbCAN-HMM alone (never DIAMOND alone) counts as dbCAN's vote in decision 45's CAZy consensus where dbCAN's two-of-three-methods rule kept no `cazy_family` row. dbCAN writes what it names (the card's Task for A: the dbCAN annotator, the vocabulary, P8's `sources`, their tests and docs). Expected on Af293 chromosome 6: AFUA_6G00520 (CUPP GT31:36.1 and dbCAN-sub GT31) becomes `glycosyltransferase`, role `tailoring`, E3, when CUPP runs.
- The second, smaller question (eggNOG-mapper's `low` confidence values) was not put to the user: it stays as built (every value votes, its tier recorded, read by no rule).

## Why this card exists

T395 (decision 45) made a CAZy family give its class when at least two of dbCAN, CUPP and eggNOG-mapper name it, dbCAN alone
still giving it. A tool "names" a family there as its evidence row does: dbCAN's `cazy_family` row, which its own rule
(at least two of run_dbcan's three methods name the family) makes. On Af293 chromosome 6 the consensus changed no gene's
class, role or level (`docs/bgc_annotate.md` §23.11): the one gene the question was about, **AFUA_6G00520**, has CUPP's GT31
(score 197.9) and dbCAN-sub's GT31, but dbCAN's DIAMOND says GT0, so the two-method rule kept no `cazy_family` row, and
eggNOG-mapper names no CAZy family for it (a Fungi-level group of no known family, COG category `S`, no KEGG ortholog; InterPro's
PANTHER calls it a beta-1,3-galactosyltransferase, PTHR23033, which the class map does not read). It stays `unknown_conserved`.

## Options

- **A:** a dbCAN-sub or dbCAN-HMM family name (the two profile methods; never DIAMOND alone, whose single top hit transferred
  GH45 to an NRPS, T272 measured it) counts as dbCAN's vote in the consensus even where the two-method rule kept no row.
  dbCAN would have to write what it names: a new qualifier on a new row type or a `cazy_family_candidate` feature type
  (a contract change through the four places), so that CUPP's GT31 and dbCAN-sub's GT31 on AFUA_6G00520 give it
  `glycosyltransferase`, role `tailoring`, E3. Effort S to M.
- **B (recommended):** leave it as decided. The gene stays `unknown_conserved`, which is what the evidence the upstream tools
  stand behind says; a family one dbCAN method names is exactly what dbCAN's own recommendation leaves out, and one gene on
  one chromosome is not a measurement.

## A second, smaller question

All seven eggNOG-mapper `CAZy` values of the same run are `low` confidence (eggNOG-mapper's own cascade tier of the donor
orthologs), recorded as `confidence` on each row and read by no rule. Counting only `high` or `medium` values would silence
eggNOG-mapper's vote on this data entirely; the recommendation is to keep reading none until a larger sample shows what
`low` is worth (T282's calibration).

## Task

Record the answer in a `## Decided` section here; for A, the dbCAN annotator and the vocabulary, the P8 `sources` and their
tests and docs.

## Outcome

Option A, as the user decided (decision 46). What was built (spec `docs/bgc_annotate.md` §4.1, §5, §6.2 P8 and P14, §19.5, §19.6, §23.12; data dictionary §1.C and §8):

- **dbCAN writes what one profile method names.** A new feature type `cazy_family_candidate` (vocabulary 1.6.0, owner T272, `sequence_model_match`,
  level hint **E4**): one row per CAZy family that the dbCAN HMM or dbCAN-sub names on the protein and that the two-of-three-methods rule kept no
  `cazy_family` row for, **never a family only DIAMOND names** (`cazy.CANDIDATE_METHODS`; its single top hit is the transfer that labelled the NRPS
  FmqA GH45). The row carries a family row's evidence and qualifiers (`methods` the one method, `methods_agreeing` under `min_methods_agree`,
  run_dbcan's own `upstream_tools` and `upstream_recommendation`) plus `candidate_rule` and `vote_only`. A family has a family row or a candidate,
  never both; a candidate's dbCAN-sub domain gets no `cazy_subfamily` row. Why a feature type and not a qualifier of `cazy_family`: every reader of
  that type (the class map's `feature` identifiers, P8's AA label, CUPP's comparison, the summaries) means dbCAN's own recommendation, and a row that
  gave a class alone would have had to be told apart in each of them; a type of its own gives none by construction. E4 because the row is less than
  dbCAN's own recommendation (support; E4's definition says so, §5), and P8 caps it there too.
- **P8's consensus reads it as dbCAN's vote** (policies 1.5.0): each source lists its `feature_types` (dbCAN: `cazy_family`, `cazy_family_candidate`) and
  dbCAN's names its `candidate_feature_type`; an annotator votes once for a family whatever its rows (dbCAN counted twice is refused); the summary says
  that dbCAN's vote is its candidate row; P14 counts the family once; `metadata.reconciliation.cazy_consensus.sources` has the new shape. No class of
  the class map names the new type (comment of the class map updated; version stays 1.1.0).
- **The cache.** The rows are made from run_dbcan's kept tables alone, so the annotator's rows version moved from the cache key to the runner's reading
  key (T333) with `Dbcan.reread`. A bump in the cache key would have re-run run_dbcan on every cached tree: 35 to 54 s a chunk of 2,000 proteins on a quiet
  host, 126.5 s here at 4 CPUs beside two other jobs, 4.1 GB of memory. An existing tree (T395's NC_007199.1 tree, whose cache holds one key with
  `rows_version` 1) pays **1.5 s**: the chunk is read again from `raw/dbcan/<chunk>/`, run_dbcan not run, and the rows are byte-identical to a real run's.
- Tests: `tests/test_annotation_cazy.py` (the candidate rows on the real fixture, DIAMOND alone never one with a mutant that lets it, synthetic hits, the
  reading key, the cache written before this card re-read, the tables gone), `tests/test_annotation_reconcile.py` (`TestP8DbcanCandidate`: AFUA_6G00520's
  case, eggNOG-mapper without CUPP, a candidate alone gives no class and counts at E4, one vote per annotator, a subfamily row no vote, held back against
  dbCAN's own class, an AA candidate, an ignored dbCAN, P14, P4, the run summary, and four mutants of `reconcile.py`: the candidate no source, a candidate
  gives a class alone, rows counted instead of annotators, the E4 cap off), the resource refusals, the contract and runner version checks.
- The eggNOG-mapper `low` confidence values stay as built (every value votes, its tier recorded, read by no rule): the user was not asked.

Measured (2026-10-22, this host; T395's NC_007199.1 trees, 9 BGCs and 177 genes; dbCAN through the real `funsuite bgc-annotate --annotators dbcan`
from its cache, reconciliation alone for the rest because T343's cache key forbids the CLI's full run; base = `main`'s code on the same rows;
scripts in the session scratchpad `T399/`): dbCAN writes 27 rows where it wrote 25, the 25 byte-identical and the two new ones the candidates
AFUA_6G00520 `GT31` (dbCAN-sub `GT31_e197`, DIAMOND GT0) and AFUA_6G12030 `CBM67` (dbCAN-sub `CBM67_e56`, DIAMOND GH78). Without `--cupp`: class,
role, level, subclass, integrity and flags are identical on all 177 genes (two summaries count one more support item). With `--cupp`: **AFUA_6G00520
becomes `glycosyltransferase`, role `tailoring`, E3**; and **AFUA_6G00510** (BGC_001's medium-chain dehydrogenase) keeps its class, role and level but
loses the flag `membership_support_weak` and P4's sentence, because P4's edge ("no gene with an E1-E3 biosynthetic role between it and the end of the
BGC") now stops at the new tailoring gene; BGC_001's role counts, tailoring profile and unknown fraction follow. Details: spec §23.12.
