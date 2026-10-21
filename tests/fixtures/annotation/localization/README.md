# Real InterProScan 6.0.3.0 localization members for the localization annotator (T275)

Genuine output of the genome-wide InterProScan run of BGC Mining (`funsuite interproscan`, T256) on *A. fumigatus* Af293
chromosome 6, trimmed, not a hand-written approximation. It exists so that `localization`
(`src/funsuite_bgc_np/bgc_annotate/localization.py`, spec `docs/bgc_annotate.md` §14) is tested against what InterProScan
6.0.3.0 writes for its localization members: DeepTMHMM2's segments (signal peptide, helices, re-entrant and interfacial
regions, the inside and outside regions of a membrane protein, a transit peptide) and TMbed's, which the annotator counts
and does not turn into rows. The run was made before card T329 took TMbed out of the member set (decision 41): the tests'
stand-in InterProScan (`tests/annotation_interproscan_testkit.py`) serves only the members a run asks for, so TMbed's
matches reach only the test of a JSON that holds a member the run did not ask for (`serve_unasked`).

## Provenance

| item | value |
| --- | --- |
| input | `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`): its 1,248 proteins |
| InterProScan | 6.0.3.0 (`ebi-pf-team/interproscan6` commit `f3dd58b0`), InterPro 110.0, installed by `funsuite setup --tools interproscan`; Docker Desktop; the 20 free members of the default set plus SignalP-Euk from the user's licensed copy (`fast`); `--goterms --pathways --formats json,tsv` (card T256's run, rebuilt in the product layout by T268 and used by T269's tree) |
| trimmed by | `python tests/fixtures/annotation/localization/trim_localization_run.py <results>/NC_007199.1 tests/fixtures/annotation/localization` (with the funsuite package importable; the same input gives the same bytes) |

## What was kept and what was dropped

Every value kept is the one InterProScan or the run's record wrote.

- Seven genes of the consolidated BGCs (`KEEP` in the script): `AFUA_6G13780` (a twelve-helix transporter: DeepTMHMM2's
  helices, inside, outside and interfacial regions, TMbed's helices), `AFUA_6G08480` (a re-entrant region),
  `AFUA_6G14060` (a signal peptide and a helix), `AFUA_6G00360` (DeepTMHMM2's transit peptide alone),
  `AFUA_6G03540` (no localization match; its C terminus is SKL, a PTS1), `AFUA_6G03480` (no localization match, a PTS2
  motif at residues 22-30, 1,675 residues: longer than DeepLoc 2.1's Fast model reads) and `AFUA_6G09530` (no match at
  all: "searched, no hit").
- **Only DeepTMHMM2's and TMbed's matches are kept**: the annotator reads no other member, and **SignalP 6's
  predictions are dropped for licensing** (the user's licensed copy, board decision 40), as in
  `annotation/interproscan_ingest/`. The record still lists SignalP-Euk among the members that ran: in the fixture it
  matched nothing. The tests build SignalP 6 and Phobius matches themselves, in the shape InterProScan 6.0.3.0's parsers
  write, and say they are synthetic.
- `interproscan/interproscan.json`: InterProScan's JSON of the seven results (re-serialised with one-space indentation;
  the annotator reads any layout), its top-level release keys unchanged. `interproscan.tsv`: the rows of the same matches,
  unchanged. `proteins.fasta`: the seven proteins as the run sent them.
- `interproscan/NC_007199.1_interproscan_run.json`: the run's record. `proteome` (proteins, residues, sha256) and
  `results` (sha256 and sizes of the files, rows per analysis) are recomputed for the trimmed files with the product's own
  `interproscan.tsv_summary`; `tasks_by_label` is the original run's. Every absolute path (the install, the input, the
  command line) is `<path>/<its last part>`.

**No DeepLoc 2.1 output is here.** DeepLoc 2.1's academic licence (DTU Health Tech; the user's copy holds it as
`deeploc-2.1_license.txt`) forbids redistributing the program and publishing benchmark results without DTU's consent; it
says nothing explicit about its predictions, so none is committed: the tests answer with a stand-in driver whose table
is synthetic (upstream's header, made-up calls and probabilities), and the real run is recorded in the T275 card and in
spec §14.7.

## How the tests use it since T316

Since decision 41 (T316) BGC Annotate's `interproscan_ingest` runs InterProScan and SMIPS itself, on the proteins of the
consolidated BGCs, and the other annotators read the run it assembles. The fixture is no longer copied into a results tree:
`tests/annotation_interproscan_testkit.py` stands in for Nextflow's and `smips.pl`'s processes only, and answers a chunk with
this run's results (and SMIPS table) for the proteins the chunk sent, so FunSuite's own run, record, SMIPS run, annotator and
assembly code runs as it does for real. The files themselves are unchanged: they are still the genome-wide run described
above.

## Licences

Small analysis results of InterProScan (Apache-2.0) and its DeepTMHMM2 and TMbed members: DeepTMHMM2's downloadable
version is free for academic use (its README; flagged for the AGPL review, decision 13) and TMbed is as
`docs/third_party_licenses.md` section 3.4.1 records. No member database, no model and no prediction of a licensed tool.
