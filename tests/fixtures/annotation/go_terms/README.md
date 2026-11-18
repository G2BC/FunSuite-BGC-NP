# go_terms (T792)

No data of its own. `make_go_terms_fixture.py` replays BGC Annotate's reconciliation on kept results trees and writes the record
`metadata.reconciliation.go_terms` (the GO terms of the genes counted by GO slim and tested for over-representation) of each:
`web/src/tests/goTerms.records.json`, which `web/src/tests/goTerms.test.mjs` and `dataIngestion.test.mjs` read.

- Sources: the kept *Fusarium avenaceum* run `GCA_012959155.1` (a genome, 1,685 genes in 81 BGCs, layout 2; BGC Annotate of 2026-11-13) and the kept Starships `SSB002279.1` (46 genes, one
  cluster) and `SSB000683.1` (58 genes, no detected cluster) of the 368-Starship batch (`starbase-curated-ebc-v0.2`). Read only: nothing is written into a tree and no tool is run.
- Command (the unit tier never runs it; the output is committed; about 1 minute on one CPU):
  `FUNSUITE_GO_DIR=<third_party/go> FUNSUITE_ENZYME_DIR=<third_party/enzyme> PYTHONPATH=src python tests/fixtures/annotation/go_terms/make_go_terms_fixture.py web/src/tests/goTerms.records.json genome_fusarium=<results>/GCA_012959155.1 starship_example=<batch>/SSB002279.1 starship_typical=<batch>/SSB000683.1`
- What is kept: each whole record (45 kB for the three: counts, GO ids and names and p-values; no sequence, no path and no locus tag).
- The records equal, term for term, the approved mock-ups' snapshots (`docs/redesign/mockups/data/go_genome_fusarium.json`, `go_starship_example.json`, `go_starship_typical.json`, made from the
  same evidence tables by `docs/redesign/tools/snapshot_go_data.py`); the one difference is the slim of a genome, whose genes the snapshot counts all as `rest` and the record as `cluster`
  (every annotated gene of a genome lies in a cluster).
