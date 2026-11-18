# family_names (T791)

No data of its own. `make_family_names_fixture.py` replays BGC Annotate's reconciliation on a kept results tree and writes the record
`metadata.reconciliation.family_names` (the names of the families the gene and BGC summaries cite) with the ids the summaries cite:
`web/src/tests/familyNames.records.json`, which `web/src/tests/familyNames.test.mjs` and `dataIngestion.test.mjs` read.

- Source: the kept *Fusarium avenaceum* run `GCA_012959155.1` (1,685 genes in 81 BGCs, layout 2; BGC Annotate of 2026-11-13, `bgc_annotate.json`
  and the evidence tables of its 22 annotators). Read only: nothing is written into the tree and no tool is run.
- Command (the unit tier never runs it; the output is committed):
  `FUNSUITE_ENZYME_DIR=<third_party/enzyme> PYTHONPATH=src python tests/fixtures/annotation/family_names/make_family_names_fixture.py <results>/GCA_012959155.1 web/src/tests/familyNames.records.json`
- What is kept: the whole record (153 entries, 40 kB with the counts of the ids each class cites): no sequence, no path and no locus tag.
- The replay reproduced all 1,685 gene summaries of the kept report field for field before the class-map change, and differs from it afterwards in the `subclass` (and the summary
  text that quotes it) of the 13 glycosyltransferases and nowhere else; the names equal the approved mock-ups' snapshot of the served evidence rows
  (`docs/redesign/mockups/data/families_genome_fusarium.json`).
