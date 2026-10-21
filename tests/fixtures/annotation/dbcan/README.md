# Real run_dbcan output for the dbCAN annotator (T272)

Genuine data, trimmed, not a hand-written approximation. It exists so that `dbcan`
(`src/funsuite_bgc_np/bgc_annotate/cazy.py`) and the setup tool `dbcan` (`src/funsuite_bgc_np/dbcan.py`, spec
`docs/bgc_annotate.md` §19) are tested against what run_dbcan 5.2.9 answers for real BGC proteins with the dbCAN databases
`funsuite setup --tools dbcan` installs.

## Provenance

| item | value |
| --- | --- |
| tool | run_dbcan 5.2.9 (bioconda `dbcan` 5.2.9, release `v5.2.9`, commit `614c93f`), pyhmmer 0.11.0, DIAMOND 2.2.8 and 2.2.6 (byte-identical tables), in scratch builds of `workflow/envs/dbcan.yaml` (2026-10-21) |
| databases | release `db_v5-2-9_5-5-2026` (`dbcan.s3.us-west-2.amazonaws.com`), fetched by upstream's `run_dbcan database --aws_s3 --no-cgc` and checked against the pins of `dbcan.py`: `CAZy.dmnd`, `dbCAN.hmm` (HMMdb V14), `dbCAN-sub.hmm`, `fam-substrate-mapping.tsv` |
| run | `funsuite bgc-annotate --annotators dbcan --cpus 10` on the 177 BGC proteins of `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`; T271's results tree), one chunk, proteins named by sequence key; options of `TOOL_DEFAULTS["dbcan"]` |
| trimmed by | `python tests/fixtures/annotation/dbcan/trim_dbcan_fixture.py <results>/NC_007199.1 tests/fixtures/annotation/dbcan` (with the funsuite package importable; the same input gives the same bytes) |

## What was kept

- `proteins.fasta`: thirteen BGC proteins, by locus tag, as the BGC Mining GenBank gives them; `bgcs.json`: their consolidated
  BGCs (BGC_007 the gliotoxin cluster, BGC_008 fumiquinazoline, BGC_009 pyripyropene):
  - `AFUA_6G00500` (GH75, chitosan), `AFUA_6G03570` (GH3, EC 3.2.1.21, beta-glucan), `AFUA_6G09540` (AA9) and
    `AFUA_6G09780` (GH18): a family all three methods name; the AA9 LPMO's CBM1 and the chitinase's CBM18 come from
    DIAMOND alone (no row);
  - `AFUA_6G08510`: the dbCAN HMM of the CAZy subfamily `GH16_18`, dbCAN-sub `GH16_e150` and DIAMOND all name `GH16`;
  - `AFUA_6G09790`: CBM50 from dbCAN-sub (two domains) and DIAMOND, no dbCAN HMM;
  - `AFUA_6G12070` (FmqD, the FAD-dependent monooxygenase of the fumiquinazoline cluster) and `AFUA_6G14050` (a
    FAD-binding oxidoreductase of the pyripyropene cluster): AA7 from the dbCAN HMM and dbCAN-sub, no DIAMOND hit:
    `sm_overlap` (P8);
  - `AFUA_6G00520` (dbCAN-sub GT31, DIAMOND GT0) and `AFUA_6G12030` (dbCAN-sub CBM67, DIAMOND GH78): run_dbcan counts two
    tools for the protein, but they name different families: no row;
  - `AFUA_6G12080` (the NRPS FmqA, DIAMOND's GH45 and CBM1 from a *Trichoderma gamsii* gene model at 29.2 % identity) and
    `AFUA_6G09660` (the NRPS GliP, DIAMOND's GT1 at 26.9 %): DIAMOND alone, no row;
  - `AFUA_6G00380`: no hit at all ("searched, no row").
- `overview.tsv`, `dbCAN_hmm_results.tsv`, `dbCANsub_hmm_results.tsv`, `diamond.out`: run_dbcan's own rows for those
  proteins (named by sequence key) under their own headers, unchanged, from the run's `bgc_annotate/raw/dbcan/<chunk>/`.
  Run alone on these thirteen proteins, run_dbcan writes the same overview, dbCAN and dbCAN-sub tables and the same DIAMOND
  rows in another order (the integration test).

## Licences

run_dbcan is GPL-3.0; the dbCAN databases, built from CAZy, state no licence (`docs/third_party_licenses.md` §3.4): the
fixture holds run_dbcan's per-protein output for thirteen proteins (CAZy family and dbCAN-sub model names, positions,
E-values, the substrate and EC strings run_dbcan derives, the names of the DIAMOND subjects), not the databases: no model,
sequence or table of theirs. The proteins are RefSeq's (NCBI, no restriction). Cite dbCAN3 (Zheng et al. 2023, Nucleic
Acids Res. 51:W115, doi:10.1093/nar/gkad328) and CAZy (Drula et al. 2022, Nucleic Acids Res. 50:D571,
doi:10.1093/nar/gkab1045). Recorded in `NOTICE` and `docs/third_party_licenses.md` §3.1.
