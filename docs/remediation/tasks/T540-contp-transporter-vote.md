# T540 · ConTP as a second transporter vote in BGC Annotate (the user, 2026-10-29)

**Status:** done (branch `t540-contp-transporter-vote`; built and verified on 2026-10-29: the three paths, the P7 votes and the Af293 A/B; NOT verified: a web render, CUDA, a build of the environment on another platform; the launcher box is card T541)

**Feature:** BGC Annotate · reconciliation P7 (T279, T342, T485, T501, T522) · annotation pack, lane Families (transport)

Python + web contract · effort L (the build; this session did the facts and a measured probe only) · depends on: T522 · pattern: T471 (HIT-EC) ·
spec `docs/bgc_annotate.md` §6.2 P7, §21, §23

## Decided (the user, 2026-10-29)

- Priority: "prioritize transporters cards ... don't miss this transporter ... another consensus tool maybe. ConTP can give another vote to avoid miss
  real transporters." Sources: <https://github.com/Hill-Wenka/ConTP> and <https://www.nature.com/articles/s42003-026-11044-8> (Communications Biology).
- The rule (the user's answer on the open reading of T522): **"TM + any one vote, or ConTP + TCDB without TM."** The `transport` role is given when
  (a) a TM source that assessed the protein found a segment AND at least one vote among {a TCDB call (T522's), a ConTP transporter call} holds, OR (b)
  ConTP and TCDB both call it a transporter even with no segment. T522's exception stays (a TC subfamily with an unknown topology keeps `transport`,
  flagged `tm_unchecked`). The votes are data in the policies (so curated families or KEGG transporter KOs can be added later without code);
  `transport_role_withheld` says which half is missing; a gene whose role comes from ConTP says so in its summary.

## Decided (the user, 2026-10-29: his answers to the four questions of "Decisions needed", to be recorded on the board as part of decision 62)

1. **Licence: default + notice.** `funsuite setup` downloads ConTP by default (pinned commit `943033b4`, every file pinned by size and sha256) and prints the
   non-commercial licence notice; `--no-contp`, `bgc_annotate.contp.enabled: false` or a web job's JSON boolean `contp` turn it off. It goes in `NOTICE`
   and `docs/third_party_licenses.md`, flagged for decision 13's review (the KOfam precedent, T492 / T500).
2. **Cut-off 0.55.** A ConTP vote = the nearest TC prototype is in a membrane transport class (TCDB 1-5) and its distance is at most 0.55. It is a
   `funsuite-heuristic` constant of `TOOL_DEFAULTS`, provisional until T282 / T538 calibrate it. The row keeps the distance, the TC family and the substrate.
3. **The no-segment branch applies only when the topology is unknown.** "ConTP + TCDB without a segment" counts only where no TM source assessed the protein:
   such a gene keeps `transport` with `tm_unchecked`, as T522 does for an unknown topology; a protein a TM tool found soluble stays withheld.
4. **A Pfam/InterPro transporter-family vote is added.** The families are data in the policies (`curation_status: proposed`, for the PI's review). The rule
   becomes: a TM segment found by a TM source that assessed the protein plus any one of TCDB (a family or subfamily row of a membrane transport class),
   ConTP (at the cut-off) or a Pfam/InterPro transporter family. Otherwise `transport_role_withheld`, whose reason names what is missing. T522's switch
   (`reconcile_transport_requires_tcdb_and_tm`) keeps working: off restores the behaviour before T522.

Also asked by the coordinator: the device is the Apple GPU when present, else the CPU, recorded in the run record, and the calls (vote yes or no at 0.55)
are shown to be the same on CPU and GPU on a sample; a protein over the length ceiling is `not_assessed`, never "no vote".

## Why this card exists

T522 (board decision 61) made `transport` need a TCDB call and a membrane segment. On the Af293 cached tree that withheld the role from 8 genes
(`AFUA_3G02610`, `AFUA_3G15300`, `AFUA_4G00260`, `AFUA_4G01480`, `AFUA_5G10140`, `AFUA_7G00220`, `AFUA_8G00140` (MFS_1) and `AFUA_6G00440` (the cation
diffusion facilitator, whose best TCDB hit `2.A.4` misses T485's coverage floors)): all have 5 to 13 helices and none a TCDB row. The user asked for a
second, independent vote so that a real transporter is not missed.

## Step 1 · The facts about ConTP (fetched 2026-10-29, never guessed)

Read: the repository (`gh api`; it now lives at `Wonka1999/ConTP`, `Hill-Wenka/ConTP` redirects), its `LICENSE`, `README.md`, `script/predict.py`,
`model/ConTP.py`, `utils/__init__.py`, `utils/wrapper/ESM/__init__.py`, `utils/lightning/predict_utils.py`, the two Lightning checkpoints (their pickle
globals with `pickletools`), `data/TP_Substrate.csv`, `temp/tc_classification_split.csv`, and the Supplementary Information (PDF, 25 pages) that the
Nature page links. The paper's main text was not reachable by the fetch tools (the page returned the abstract and the metadata only), so what the
main text says about limitations is unread.

| Question | Fact (source) |
|---|---|
| What it predicts | **The substrate and the TC family of a protein that is already a transporter, never whether a protein is one.** Two heads: `--task substrate` (multi-label over **70** substrate types) and `--task tc` (the nearest of the **1,064** TC prototypes shipped in `temp/inference_tc`; the paper counts 1,352 TC families). README: "annotate novel **transporter** sequences", "Predict substrate specificity of given transporter proteins". There is no "not a transporter" class and no abstention: `predict.py` computes `softmax(-distance)` over the 70 substrate prototypes, keeps every class above 0.034 and, "If empty -> use top1" (`multi_label_from_distance`), so every protein, transporter or not, gets a substrate; the TC head is the `argmin` of the distance, with no cut-off. The training sets (`data/TP_Substrate.csv`: 47,420 sequences, 7,098 TCDB entries plus 40,322 UniRef90 homologues at >= 90 % identity and coverage; `TP_TC.csv`) hold transporters only: no negative set exists in the repository, and the Supplementary Information (searched for non-transporter, negative, decoy, abstain, reject, OOD) reports no evaluation of transporter versus non-transporter discrimination. |
| Inputs | The sequence only. `ESMWrapper` (`utils/wrapper/ESM/__init__.py`): `esm2_t33_650M_UR50D` (fair-esm, layer 33), the **mean over the residues** of the last layer (`value[i, 1:len(seq)+1].mean(0)`, 1,280 numbers), then the three-layer MLP of `model/ConTP.py` (1280 -> 640 -> 640 -> 320, `hparams.yaml`: `hidden_dim: 640`, `out_dim: 320`, `dropout: 0.0`) trained with a supervised contrastive loss; a query is L2-normalised and compared by `torch.cdist` with the L2-normalised class prototypes. ESM-2 650M (MIT, Zenodo 7566741) is already in the torch hub cache of this host (MASPR, BGC-MAC/MAP pin it in `bgc_mac_map.ASSET_FILES`: 2,604,537,549 bytes). |
| Length | Upstream neither truncates (`truncation_seq_length: null`) nor windows. ESM-2 uses rotary position embeddings, so fair-esm 2.0.0 runs proteins longer than 1,022 residues (measured: 11 BGC proteins of 1,033 to 1,467 aa embedded and scored; their TC calls were the right ABC and P-type ATPase families), but ConTP's training set holds 65 of 47,420 sequences over 1,022 (maximum 1,049), so a long protein is outside what the head was fitted on, and attention memory grows with the square of the length (a build needs a ceiling). |
| Licence | **"ConTP Research and Non-Commercial License"** (`LICENSE`, "Copyright (c) 2026 Wenjia He", added to the repository on 2026-08-09; GitHub reports `NOASSERTION`). Research, teaching and internal evaluation are permitted, "by individuals, universities, ... or commercial entities"; **Commercial Use is NOT permitted** without written authorisation ("a commercial product", "a paid or revenue-generating service", "paid consulting, analysis, computation, software-as-a-service", "a commercial production system"); distribution of the software or a modification to third parties "only for academic, scientific, educational, or other non-commercial research purposes" and with a copy of the licence; modifications are to be marked. It covers the checkpoints (files of the repository). It is not compatible with vendoring into this AGPL-3.0-or-later package; a pinned download by the user's own `funsuite setup` (the KOfam precedent, decision 61 item 7) would need the printed notice, `NOTICE` and `docs/third_party_licenses.md` entries and decision 13's review. |
| Weights | Released **inside the repository**, tag `v1.0.0` (2026-08-09, commit `943033b4b312380402db0a0edf983d48483aa613`; no release asset): `ckpt/lightning_logs/{substrate,tc}/checkpoints/last.ckpt` (5,768,824 bytes each; sha256 `17dbb925d0268ca2ac6e0545a8123099808b9c57d3f881d3ca1d9b64e794e755` and `82fc18197d75155623c1645a9e873986ec00937a69311ec89b314fc312c778c0`), the class prototypes `temp/inference_{substrate,tc}/class_embeddings.pth` (90,825 and 1,363,145 bytes; sha256 `0044ef93...` and `6964ee33...`) with `select_cluster.npy`, and `data/{substrate,tc}_mapping.csv`; pinnable by raw URL at that commit. The checkpoints are Lightning pickles whose only non-tensor globals are inert `omegaconf` containers of the hyper-parameters (`pickletools`); upstream loads them with `weights_only=False`, a driver needs an allow-listed unpickler (the probe has one). |
| Runtime | `requirements.txt` pins Python 3.10, `torch==2.6.0+cu124`, Lightning 2.5.6; `--device cuda:0` or `cpu`. The ConTP head is a pure `torch.nn.Module` (`model/ConTP.py`, 5.7 MB of weights): the cost is ESM-2 650M. The Supplement says "2-5 minutes / 1,000 sequences" with a GPU (Table S3). `predict.py` imports the author's `utils` package (omegaconf, fair-esm, Lightning, `tqdm.notebook`; `utils/config.yaml` holds the author's conda path) and defaults to the author's home directory for the checkpoints; it was not run: the probe imports `model/ConTP.py` and the released tensors directly. |
| Reported performance | Supplement Table S2, TP-Substrate (samples average, IID split): precision 0.94, recall 0.82, F1 0.85; TC (weighted): 0.97, 0.96, 0.96. With identity-controlled splits the TC weighted F1 falls to about 0.22-0.25 below 0.90 identity (Figure S7); homology-trap cohort samples-F1 0.86 (n = 69). All of it measures the substrate and the family **among known transporters**. Fungal proteins: the benchmark is TCDB plus UniRef90 homologues, taxon-agnostic; the files carry no organism column and the supplement reports no fungal result. |
| The 0.034 | `--threshold`: "Default: 0.034, which is determined in the training set": a per-class **softmax probability** above which a substrate label is added to the multi-label set (the uniform value over 70 classes is 0.0143). It selects labels; it is not a detection cut-off, and upstream states none. |
| Paper | Feng C, He W, ..., Gao X (2026) "ConTP reshapes transporter functional space to resolve substrate specificity beyond evolutionary proximity", *Communications Biology*, received 2026-03-16, accepted 2026-09-14, published 2026-09-28 (early access), doi 10.1038/s42003-026-11044-8; preprint Research Square rs-9137605. |

## Step 1b · What ConTP gives on this pipeline's data (measured, not assumed)

The probe (`docs/remediation/references/T540_contp_probe/`: `embed.py` = upstream's `ESMWrapper.forward` recipe on the Apple GPU, `contp_scores.py` =
upstream's `model/ConTP.py`, the released checkpoints and class prototypes, `find_nearest_cluster`; results in `results.txt`) was first checked against
ConTP's own test split: on a random 500 of the 24,980 test sequences the top-1 TC prototype is the labelled TC id in **479 of 498** (96.2 %; 485 at the
family level), the paper's order of magnitude (TC F1 0.96). CPU and GPU embeddings agree to 8e-5. Af293 cached tree (`$SCRATCH/T522/tree-branch`):

- **The substrate head is not a detector**: AUROC of its top-1 softmax probability for the 89 `transport` genes against 372 enzyme/TF genes is 0.65 (its
  smallest distance 0.71). Its "labels above 0.034" exist for 999 of 999 genes by construction.
- **The TC head's nearest-prototype distance carries signal**: AUROC 0.955 (0.936 against the 66 enzymes/TFs that have a transmembrane segment). Cut-off
  table, transport-role genes (TCDB + TM, n = 89) against enzymes/TFs (n = 372; with a segment, n = 66):

  | distance <= | share of transport genes | false-call share, all | false-call share, with a segment |
  |---|---|---|---|
  | 0.40 | 0.708 | 0.030 | 0.030 |
  | 0.50 | 0.854 | 0.046 | 0.030 |
  | 0.55 | 0.854 | 0.062 | 0.091 |
  | 0.75 | 0.955 | 0.156 | 0.273 |

  Above 0.55 the membrane enzymes of the BGCs (UbiA prenyltransferases, acyltransferases, terpene cyclases) enter. ConTP's own held-out transporters lie
  within 0.280 (95th percentile), 0.388 (97.5th) and **0.551 (99th)** of their prototype (500 sampled from its test split). A first independent check on
  Swiss-Prot Fungi (150 name-matched transporters, 150 name-matched non-transporters) gave AUROC 0.90, but its negatives are unreliable: the soluble
  helicases, AAA ATPases, E3 ligases and kinases that sit close to prototypes are entries TCDB itself holds as components of transport systems.
- **The 8 genes T522 withheld**, ConTP's top-1 TC prototype and its distance: `AFUA_5G10140` 2.A.1.3 0.230, `AFUA_6G00440` 2.A.4.5 0.211 (the cation
  diffusion facilitator: the right family), `AFUA_8G00140` 2.A.1.2 0.307, `AFUA_3G15300` 2.A.1.2 0.346, `AFUA_4G01480` 2.A.1.2 0.431, `AFUA_7G00220`
  2.A.1.1 0.576, `AFUA_3G02610` 2.A.1.2 0.636, `AFUA_4G00260` 2.A.1.53 0.710. **All 8 get the right TC family** (2.A.1 MFS for the seven MFS genes);
  at a cut-off of 0.50 or 0.55 five of them are inside it, at 0.75 all eight.
- ConTP's TC top-1 equals TCDB's DIAMOND family on 84 of the 89 transport genes (the five others are TCDB classes 8 and 9 accessory and putative systems).
- **ConTP is not independent of TCDB**: it was trained on TCDB's sequences and their UniRef90 homologues. In Af293, 39 of the 137 genes with a TCDB family row
  of class 1-5 or 9 have no membrane segment (helicases, kinases, ubiquitin enzymes, acyl-CoA ligases, multicopper oxidases, SDRs, a cytochrome oxidase
  subunit); ConTP names the same TC family for the ones close to a prototype (`AFUA_5G02410` eIF4A helicase 3.A.18 at 0.251; `AFUA_1G10310`, an
  ABC-domain protein, 3.A.1 at 0.092). Rule (b) ("ConTP + TCDB without a segment") would therefore agree on soluble TCDB entries; see the decisions.
- Cost: 987 proteins of at most 1,022 aa (400,090 residues) in 405 s on the Apple GPU (989 aa/s) at a load average of 35 from other jobs; the same
  model on 4 CPU threads under that load ran at 45 aa/s (3,216 residues in 72 s: about 3 h for Af293's 547,249 residues, not run in full). Peak
  footprint 5.4 GB on the CPU run. Only 237 of 1,066 genes have a membrane segment and 150 a TCDB row of a transport class.

## What changes in the card (findings)

1. **There is no ConTP "transporter call" upstream.** A vote has to be a FunSuite rule on ConTP's TC-head distance (a `funsuite-heuristic` constant,
   provisional like T485's 0.40); the brief's "upstream's own default cut-off" does not exist (the 0.034 is a substrate-label softmax cut).
2. **The reconciliation can only unlock, never create, the role.** `_transport_gate` (T522) withholds a `transport` vote that a class of the class map or a
   characterized reference already casts; a ConTP vote therefore changes only genes that have a transport class (from Pfam or KO evidence) and lack a TCDB
   call: on Af293, exactly the 8. The false calls of the table above never become a role by themselves.
3. **Rule (b) is a no-op on Af293 and weakly motivated**: every Af293 gene with a transport class has a membrane segment (the 89 with the role by the
   rule, 4 to 8 or more helices for the 17 without it), so none can use it; and ConTP and TCDB agree on soluble TCDB entries because they share their
   training data.
4. **A cheaper second vote exists in the pipeline already.** The class of each of the 8 genes comes from Pfam, because none has a TCDB row (the class map
   matches `mfs_transporter` on `PF07690` / `PF00083` or a TCDB 2.A.1 row, and `secondary_transporter` on Pfam alone, here `PF01545` Cation_efflux for
   `AFUA_6G00440`); the votes being data (the user's own wording), a Pfam or InterPro transporter family is an independent, free vote (another method
   and another knowledge base than TCDB).

## Decisions needed (the user; answered on 2026-10-29, all four as recommended, see "Decided" above)

1. **Licence.** ConTP is non-commercial. (a) A default download in `funsuite setup` with the printed notice, `NOTICE` and `third_party_licenses.md`
   entries and decision 13's review, as for KOfam (recommended if ConTP is built; `--no-contp` switches it off); (b) opt-in only (`--contp`, as CUPP
   is), so no run touches it unasked, the T522 genes stay withheld by default; (c) do not use ConTP.
2. **What "a ConTP vote" means** (it has no upstream call): the nearest TC prototype lies in a membrane transport class (TCDB 1-5; 8 and 9 give no vote) **and**
   its distance is at most a cut-off. (a) **0.55**, the 99th percentile of ConTP's own held-out transporters (a number from upstream's data, not from any genome);
   Af293: 5 of the 8 genes, 85 % of the transport genes, 6 % of the enzymes. (b) 0.75: all 8 genes, 16 % false calls (harmless under finding 2, but it
   loosens every other genome). (c) another value.
3. **Rule (b)** "ConTP and TCDB without a membrane segment": keep as worded, restrict it to a protein whose topology is **not assessed** (not one a TM source
   found no segment in), or drop it (recommended: drop or restrict, per finding 3).
4. **Also count a Pfam/InterPro transporter family as a vote** (the same data list; recommended for the transporters that no tool has a call for: it needs no
   new tool and rescues all 8 on Af293), instead of or beside ConTP.

## Task (once decided): the build, after the pattern of T471

Part A, the annotator (rows only; nothing reads them yet): `src/funsuite_bgc_np/contp.py` (setup tool `contp`: the files of the pinned commit, each by size and
sha256, in `third_party/contp` = `FUNSUITE_CONTP_DIR`, with the LICENSE, `funsuite_contp_manifest.json`; the ESM-2 files checked in the torch hub cache by
`bgc_mac_map.ASSET_FILES`' sizes; `check_contp_health`; `ContpDriver`), `contp_driver.py` (JSON in and out, run by path with `-I` in `funsuite-contp`
(`workflow/envs/contp.yaml`: python 3.12, torch with MPS on osx-arm64, numpy, fair-esm 2.0.0; `FUNSUITE_CONTP_ENV`): upstream's `ConTP` class imported from the
pinned copy of `model/ConTP.py`, the checkpoint loaded through the allow-listed unpickler of the probe, the ESM-2 mean as `ESMWrapper.forward`, the device
`cuda` > `mps` > `cpu` recorded, a ceiling on the length, never a download: the driver sets `TORCH_HOME` and refuses a missing file), `bgc_annotate/contp.py`
(annotator `contp`, default, `--no-contp`, `bgc_annotate.contp.enabled`, the web job's `contp`; 250 proteins a chunk, cached by sequence key; one
`transporter_contp` row (`ml_prediction`, E4, in `never_informs_level`, `upstream:contp@1.0.0`, vocabulary 1.19.0) per protein whose distance is within the cut-off:
the prototype id and its TC family, class and name, the distance (`score`), the second prototype, the substrate labels above 0.034 with their probabilities,
and the cut-off with `funsuite-heuristic:contp-distance-cutoff`; every protein's distance kept in the chunk's raw answer, so the cut-off is changed without a run), the
standalone `funsuite contp` / `bootstrap-contp`, the Snakemake adapter and `ToolAdapterFactory`, `setup_tools.py` (`SetupStep("contp", helpers=("contp",))`),
`setup_envs.py`, `tool_assets.py` / `README.md` / `CLAUDE.md` rows, `defaults.py` (`TOOL_DEFAULTS["contp"]`, `["bgc_annotate"]["contp_max_distance"]`,
timeouts), `NOTICE`, `docs/third_party_licenses.md`, `docs/bgc_annotate.md` (new section), `docs/data_dictionary.md`. Tests with a stand-in driver as T471's,
plus an integration test on the real checkpoint.

Part B, the rule (policies 1.29.0, vocabulary 1.19.0; the orchestrator renumbers): P7's `transport_role` gets `votes` (data: `{id, annotator, feature_type,
tc_classes}` for `tcdb` and `contp`, and a Pfam/InterPro family vote if decision 4 says so) and `reconcile._transport_gate` reads them: a segment from a TM
source that assessed the protein plus at least one vote, or the two-vote case of decision 3; T522's unknown-topology exception unchanged;
`transport_role_withheld` names the missing half and the votes that were cast; the gene's summary and `role_source` say when the role rests on ConTP;
models.py -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs`, `annotationRecord.ts` (a tool that did not run is said with its reason, decision 52).
A/B on a clone of `$SCRATCH/T468/tree-branch` (`cp -c -R`) with the guarded recipe of `$SCRATCH/T522/scripts/` allowing `contp,context_ingest,p450,
catalytic_integrity,antismash_harvest,merops,tcdb,transcription_factors`: the ConTP rows of the 1,066 genes, the role of the 8 genes before and after and every
other role that moves, with the reason.

## Files

`src/funsuite_bgc_np/contp.py` · `contp_driver.py` · `bgc_annotate/contp.py` · `bgc_annotate/reconcile.py` · `resources/annotation_policies.yaml` ·
`annotation_vocab.yaml` · `defaults.py` · `cli.py` · `setup_tools.py` · `setup_envs.py` · `consolidation/models.py` · `workflow/envs/contp.yaml` ·
`workflow/rules/common.smk` · `workflow/scripts/adapters/contp.py` · `factory.py` · `web/src/types/bgc.ts` · `web/src/utils/annotationRecord.ts` · `tests/`

## Outcome (2026-10-29)

Built after the pattern of T471, on the user's four answers. **Python:** `contp.py` (the setup tool: ten files of the pinned commit and ESM-2's two files, each by size and
sha256, the licence notice, `check_contp_health`, `ContpDriver`), `contp_driver.py` (JSON in and out; upstream's own `model/ConTP.py`, an allow-listed unpickler, `auto` =
CUDA > MPS > CPU recorded, a 2,000-residue ceiling that gives `not_assessed`), `bgc_annotate/contp.py` (annotator `contp`, default, 250 proteins a chunk, cached by sequence
key, `reading_parameters` + `reread` so a new cut-off re-reads the kept answers and runs no model; the standalone `run_contp`), `reconcile._transport_gate` and
`TransportGate` (P7's `transport_role.votes` are data: TCDB, ConTP, a Pfam transporter family; policies 1.29.0, vocabulary 1.19.0). **Wiring:** `funsuite contp` /
`bootstrap-contp` / `--no-contp`, `bgc_annotate.contp.enabled`, the Snakemake adapter + `ToolAdapterFactory` + `CONFIG_SECTION_KEYS`, the web job's `contp` boolean and
`metadata.parameters.bgc_annotate.contp`, `GET /api/tools/availability` `contp`, `setup_tools.py` (`SetupStep("contp")`), `setup_envs.py` + `workflow/envs/contp.yaml`
(`funsuite-contp`, `FUNSUITE_CONTP_ENV`; `FUNSUITE_CONTP_DIR`), `NOTICE` and `docs/third_party_licenses.md` (flagged for decision 13), README, CLAUDE.md, the config files,
`docs/bgc_annotate.md` §4.1, §6.2 P7, §8 and the new §30, `docs/data_dictionary.md`. **Tests:** `tests/test_contp.py` (48 unit tests with a stand-in driver that runs the
real `run_batch`, and one integration test on the real environment that skips without it), the P7 vote tests with mutants of the gate in `tests/test_annotation_reconcile.py`, the
mechanical list updates, a fixture of six real Af293 proteins.

**Measured (Af293 cached tree, 1,066 genes; base = main `aad01094`, T522's rule; branch = ConTP + the votes).** ConTP on the 1,065 distinct proteins: 154 called, 25 not assessed
(all over 2,000 residues), 886 beyond the cut-off of 0.55; 496.6 s on the Apple GPU (the whole step 568 s), peak 5.98 GB. `transport` 89 to 97 genes. Exactly the eight genes
T522 withheld change, and only their `role` (`unknown_conserved` to `transport`; class, level, integrity, flags other than `transport_role_withheld` (8 to 0) and conflicts
unchanged); no gene lost `transport` and no other gene moved. Each returns through the Pfam vote; five also have a ConTP call (`AFUA_3G15300` 0.346, `AFUA_4G01480` 0.431,
`AFUA_5G10140` 0.230, `AFUA_6G00440` 0.211, `AFUA_8G00140` 0.307), three are beyond the cut-off (`AFUA_3G02610` 0.636, `AFUA_4G00260` 0.710, `AFUA_7G00220` 0.576). A tree
reconciled with `--no-contp` gives the same eight changes through the Pfam vote alone. **CPU against GPU:** the real driver on the 56 proteins nearest the cut-off (49 between
0.50 and 0.60, plus the 8 genes; the GPU run is the whole sample's): maximum distance difference 4.0e-6, the same nearest prototype for 56 of 56, **0 flips** of the call at 0.55
(first run, 38 proteins: 1.5e-6, 0 flips). The CPU is much slower (38 proteins in 239 s and 56 in 367 s on 4 threads under load against 497 s for 1,065 on the GPU).

**Gates (in the worktree):** `ruff check src workflow tests` 0; the full `pytest -m "not integration"` 7,759 passed (and the real-model integration test passes); `uvx snakefmt==2.0.3 --check workflow Snakefile` clean;
`snakemake -n --configfile .tests/integration/config/config.yaml` plans; `npm --prefix web ci`, `npm test` (2049 tests, 0 failing) and `npm run build` pass.

**Not verified:** no web render (the changes of `web/src` are types, the annotator list and the availability type; the launcher has no ConTP box, so the server default of
"on" is all a web job has: **T541**), CUDA (not on this host), a build of `funsuite-contp` on linux-64 or osx-64 (the pins are those of `funsuite-deeploc2`; the environment was
built from the spec on osx-arm64 only), and `funsuite setup --tools contp` itself was not run in the repository (the scratch install used the same `bootstrap_contp` with a scratch
directory). The cut-off (0.55) and the Pfam list are provisional (T282 / T538; the PI reviews the list).

**For the user:** `funsuite setup --tools contp` (about 2.6 GB for ESM-2 650M when `bgc_mac_map` / `maspr` have not already put it in the torch cache, 7.4 MB of ConTP; prints the
non-commercial licence), then `conda deactivate && conda activate funsuite-bgc-np`, then `funsuite contp results/<sample> -o results/<sample>/contp` or
`funsuite bgc-annotate results/<sample>` (`--no-contp` leaves it out).
