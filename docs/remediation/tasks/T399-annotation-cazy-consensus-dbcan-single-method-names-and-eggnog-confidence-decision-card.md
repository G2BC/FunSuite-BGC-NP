# T399 · Annotation: should a dbCAN method's own family name vote in the CAZy consensus? (decision card)

**Status:** todo (decided 2026-10-22, decision 46: option A, a dbCAN-sub or dbCAN-HMM family alone votes in the CAZy consensus; never DIAMOND alone)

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
