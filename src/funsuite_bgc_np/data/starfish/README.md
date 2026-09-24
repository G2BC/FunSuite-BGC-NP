# Bundled starfish profile HMMs — attribution

Every file in this directory is a byte-identical copy of the `db/` directory of the
upstream **starfish** repository (https://github.com/egluckthaler/starfish, clone
`37a0544`, release 1.1.0), licensed under the **GNU Affero General Public License v3.0**
(see `third_party/starfish/LICENSE` after `funsuite setup`). They are the authentic
starfish assets, not FunSuite-derived models:

| File | Upstream role |
|---|---|
| `YRsuperfams.p1-512.hmm` | Captain tyrosine-recombinase (DUF3435) superfamily profiles |
| `YRsuperfamRefs.faa` | Reference captain sequences for the superfamilies |
| `duf3723.hmm`, `fre.hmm`, `nlr.hmm`, `plp.hmm`, `myb.hmm` | Starship accessory-gene profiles |

Cite: Gluck-Thaler E., Vogan A. A. (2024). Systematic identification of cargo-carrying
genetic elements reveals new dimensions of eukaryotic diversity. *Nucleic Acids Research*
52(10):5496–5513. DOI [10.1093/nar/gkae327](https://doi.org/10.1093/nar/gkae327).

FunSuite ships them so that `funsuite setup` can seed `~/.funsuite/starfish/db` offline.
They are consumed by the upstream `starfish` CLI once its wrapper lands
(`docs/remediation/tasks/T30`); FunSuite itself no longer runs any HMM search against
them (the former Python reimplementation was removed in T17). The planned single-genome
scope uses only `YRsuperfams.p1-512.hmm` and `YRsuperfamRefs.faa` (`starfish annotate -p/-P`
and the tutorial's captain-family `hmmsearch`). The accessory profiles stay bundled but
unused. Upstream also pairs them with `*.mycoDB.faa` protein sets, which are not bundled
here.
