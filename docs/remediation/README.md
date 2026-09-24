# Remediation task board

Source: the tool-integration audit of 2026-09-21/22 (HEAD `1e68edb`). Each task is a self-contained file under `tasks/`; run one task per fresh session and per branch. Update the **Status** column here when a task starts, finishes or blocks (`todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), the task file under `tasks/`, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Decisions (answer before Phase 2/3 tasks that cite them)

1. **TOUCAN (T20/T49):** recommendation: relabel as `funsuite-pfamwin` and skip T49 unless TOUCAN is scientifically required. **Applied in T20** (relabel; the `toucan` identifiers are renamed in T69; T49 stays optional).
2. **Linux-only tools on macOS (T06, T30, T34, T35):** recommendation: containers; wrappers stay "unverified" until run on Linux/HPC. **Applied in T06** (`use_container` toggle, `container:` on the starfish/cassis/smips/icsbgc rules, `workflow/containers/*.def`; the images themselves are unbuilt and unverified on this host).
3. **comBGC (T14):** recommendation: relabel; do not vendor comBGC.
4. **Step 3/4 (T10/T11 now; T38–T40 later):** recommendation: ship nulls immediately, wire the real services afterwards.
5. **Demo data (T07):** recommendation: delete from git now.
6. **T04 approach:** recommendation: optional extras + `pip: -e .` per env (keeps the `funsuite <tool>` contract intact) rather than rewriting all 12 adapters.
7. **starfish scope (T30, T31, T77, T78): one genome only.** **Decided by the user on 2026-09-24**; this is not a recommendation. FunSuite analyses one genome per sample and will not have comparison genomes. starfish delimits a *Starship* by aligning its flanks against the same site left empty in another genome, and `insert` skips the captain's own genome (`main/insert:1455-1458`, clone `37a0544`). So FunSuite runs only `annotate → consolidate → sketch` plus the tutorial's captain-family `hmmsearch`.
   - **In scope:** candidate captains (find) and captain family (classify).
   - **Out of scope, never approximated:** element boundaries (delimit), DRs, TIRs, target sites, cargo, naves, haplotypes and regions. `insert`, `flank`, `summarize`, `extend`, `dereplicate`, `sim`, `group` and `cargo` are never run.
   - This supersedes the audit's C1.1 chain and its "single-genome runs raise a precondition error".
   - Not planned: delimiting by homology to a curated element collection (e.g. starbase, FungAGE). That is a different tool and would need its own verified card.

## Recommended order

T00 → T01 → T02 → T03 → T04 → T05 → T07 → T15 → T16 → T10 → T11 → T67 → T12 → T13 → T14 → T17 → T18 → T19 → T20 → T21 → T22 → T23 → T06 → T45 → T44 → T42 → T43 → T38 → T39 → T40 → T30 → T79 → T31 → T77 → T78 → T32 → T33 → T34 → T35 → T36 → T37 → T41 → T46 → T47 → T48 → T75 → T60 → T61 → T62 → T63 → T64 → T65 → T50 → T51 → T52 → T53 → T49 (if approved). Phase-2 cards after T01/T02 are independent of each other and can run in any order or in parallel branches.

## Tasks

| ID | Task | Phase | Effort | Depends on | Spec | Status | File |
|---|---|---|---|---|---|---|---|
| T00 | Materialize task files | 0 | S | — | D0 | done (this commit) | [T00-materialize-task-files.md](tasks/T00-materialize-task-files.md) |
| T01 | Provenance/`method` field in the data contract | 1 | S | — | C0.1 | done (this commit) | [T01-provenance-method-field-in-the-data-contract.md](tasks/T01-provenance-method-field-in-the-data-contract.md) |
| T02 | Preflight gates on real binaries/weights | 1 | M | — | C0.2 | done (t02-preflight-gates) | [T02-preflight-gates-on-real-binaries-weights.md](tasks/T02-preflight-gates-on-real-binaries-weights.md) |
| T03 | Snakemake path executes (kwarg bug, DAG, `conda:`, adapter env) | 1 | M | — | C0.3 | done (t03-snakemake-path-executes) | [T03-snakemake-path-executes.md](tasks/T03-snakemake-path-executes.md) |
| T04 | `funsuite` importable inside per-tool envs (optional extras) | 1 | M | — | C0.3/C0.4 | done (t04-funsuite-importable-in-envs) | [T04-funsuite-importable-inside-per-tool-envs.md](tasks/T04-funsuite-importable-inside-per-tool-envs.md) |
| T05 | One env spec; no runtime pip; delete root `envs/`,`rules/` | 1 | M | T04 | C0.4 | done (t05-single-env-spec-no-runtime-pip) | [T05-one-env-spec-no-runtime-pip-delete-root-envs-rul.md](tasks/T05-one-env-spec-no-runtime-pip-delete-root-envs-rul.md) |
| T06 | Container support (`container:` + Apptainer defs) | 1 | M | — | C0.5 | done (t06-container-support) | [T06-container-support.md](tasks/T06-container-support.md) |
| T07 | Retract shipped fabricated outputs; remove data fallbacks | 1 | S | — | C0.6 | done (t07-retract-shipped-outputs) | [T07-retract-shipped-fabricated-outputs-remove-data-f.md](tasks/T07-retract-shipped-fabricated-outputs-remove-data-f.md) |
| T10 | Step 3: remove fake ClassyFire/NPClassifier taxonomy | 2 | M | T01 | C1.7/C1.8 | done (t10-step3-remove-fake-taxonomy) | [T10-step-3-remove-fake-classyfire-npclassifier-taxon.md](tasks/T10-step-3-remove-fake-classyfire-npclassifier-taxon.md) |
| T11 | Step 4: remove fake ADMET/QED/bioactivity values | 2 | M | T01 | C1.9 | done (t11-step4-remove-fake-admet) | [T11-step-4-remove-fake-admet-qed-bioactivity-values.md](tasks/T11-step-4-remove-fake-admet-qed-bioactivity-values.md) |
| T12 | Delete method aliases (chemont/npclassifier/chemprop) | 2 | S | — | C1.9 | done (t12-delete-method-aliases) | [T12-delete-method-aliases.md](tasks/T12-delete-method-aliases.md) |
| T13 | MASPR: relabel Stachelhaus matcher, fix constants | 2 | M | T01 | C1.6 | done (t13-maspr-relabel-stachelhaus) | [T13-maspr-relabel-stachelhaus-matcher-fix-constants.md](tasks/T13-maspr-relabel-stachelhaus-matcher-fix-constants.md) |
| T14 | Consolidation: relabel comBGC → FunSuite consensus | 2 | M | T01 | C1.10(1) | done (t14-consolidation-relabel-consensus) | [T14-consolidation-relabel-combgc-funsuite-consensus.md](tasks/T14-consolidation-relabel-combgc-funsuite-consensus.md) |
| T15 | `genome_io.py`: no fabricated translations; strand/phase bugs | 2 | M | — | C1.10(2) | done (t15-genome-io-translations) | [T15-genome-io-py-no-fabricated-translations-strand-p.md](tasks/T15-genome-io-py-no-fabricated-translations-strand-p.md) |
| T16 | `CLASS_MAP` DMATS fix; exact parser lookup | 2 | S | — | C1.10(2) | done (t16-class-map-parser-lookup) | [T16-class-map-dmats-fix-exact-parser-lookup.md](tasks/T16-class-map-dmats-fix-exact-parser-lookup.md) |
| T17 | starfish: delete heuristic engine; disable tool until wrapped | 2 | M | T01,T02 | C1.1 | done (t17-starfish-disable) | [T17-starfish-delete-heuristic-engine-disable-tool-un.md](tasks/T17-starfish-delete-heuristic-engine-disable-tool-un.md) |
| T18 | CASSIS+SMIPS: delete heuristics; disable until wrapped | 2 | M | T01,T02 | C1.3/C1.4 | done (t18-cassis-smips-disable) | [T18-cassis-smips-delete-heuristics-disable-until-wra.md](tasks/T18-cassis-smips-delete-heuristics-disable-until-wra.md) |
| T19 | ICSBGC: delete syntenic heuristic; disable boundaries until wrapped | 2 | M | T01,T02 | C1.5 | done (t19-icsbgc-anchor-only) | [T19-icsbgc-delete-syntenic-heuristic-disable-boundar.md](tasks/T19-icsbgc-delete-syntenic-heuristic-disable-boundar.md) |
| T20 | TOUCAN: delete local models; relabel or disable (decision 1) | 2 | M | T01,T02 | C1.2 | done (t20-pfamwin-relabel) | [T20-toucan-delete-local-models-relabel-or-disable.md](tasks/T20-toucan-delete-local-models-relabel-or-disable.md) |
| T21 | Citations and claims (DOIs, README/About/Help/Discovery, docs) | 2 | M | — | C4.2 | done (t21-citations-and-claims) | [T21-citations-and-claims.md](tasks/T21-citations-and-claims.md) |
| T22 | RiPP engine: relabel as hypothesis; fix Pfam IDs/cyclisation | 2 | M | T01 | C3.5 | in-progress (t22-ripp-hypothesis) | [T22-ripp-engine-relabel-as-hypothesis-fix-pfam-ids-c.md](tasks/T22-ripp-engine-relabel-as-hypothesis-fix-pfam-ids-c.md) |
| T23 | KnownClusterBlast: relabel invented metrics; wire CLI args | 2 | S | T01 | C3.2 | in-progress (t23-mibig-relabel) | [T23-knownclusterblast-relabel-invented-metrics-wire.md](tasks/T23-knownclusterblast-relabel-invented-metrics-wire.md) |
| T30 | starfish wrapper, **single-genome scope** (decision 7): `annotate → consolidate → sketch` + captain-family `hmmsearch`; no element finder (re-scoped 2026-09-24) | 3 | L | T02,T04,T06,T17 | C1.1 (amended) | done (t30-starfish-wrapper; the live run, flag parity with the 1.1.0 package, `sketch` on annotate's `.filt.gff` and the version probes were verified in T31 in a linux/amd64 container emulated on the macOS host, not yet on native Linux; the Snakemake rule route is split to T79; two web strings handed to T78) | [T30-starfish-wrapper.md](tasks/T30-starfish-wrapper.md) |
| T31 | starfish parser + real fixture, **single-genome scope**: candidate captains, families, neighbourhoods; boundaries always `null` (re-scoped 2026-09-24) | 3 | M | T30 | C1.1 (amended) | done (t31-starfish-parser; real fixtures from `funsuite starfish` on Af293 in a linux/amd64 container emulated on the macOS host, with and without gene models, 15 candidate captains; not yet on native Linux; ETL and report schema untouched, T77) | [T31-starfish-parser-real-fixture-tests.md](tasks/T31-starfish-parser-real-fixture-tests.md) |
| T32 | CASSIS env + wrapper (`cassis.pl` per anchor) | 3 | L | T02,T04,T18 | C1.3 | done (t32-cassis-env-wrapper) | [T32-cassis-env-wrapper.md](tasks/T32-cassis-env-wrapper.md) |
| T33 | CASSIS parser + real fixture + tests | 3 | M | T32 | C1.3 | done (t33-cassis-parser) | [T33-cassis-parser-real-fixture-tests.md](tasks/T33-cassis-parser-real-fixture-tests.md) |
| T34 | InterProScan installer + pre-flight completion (re-scoped 2026-09-24 after T35; container route split to T76) | 3 | M | T02,T06 | C2.3 | done (t34-interproscan-installer; InterProScan 5.78-109.0, replaced by InterProScan 6 in T80) | [T34-interproscan-integration.md](tasks/T34-interproscan-integration.md) |
| T35 | SMIPS wrapper + parser (`smips.pl` on InterProScan TSV) | 3 | L | T34,T18 | C1.4 | done (t35-smips-wrapper) | [T35-smips-wrapper-parser.md](tasks/T35-smips-wrapper-parser.md) |
| T36 | ICSBGC: real CASSIS per anchor + parser | 3 | M | T32,T19 | C1.5 | done (t36-icsbgc-real-cassis) | [T36-icsbgc-real-cassis-per-anchor-parser.md](tasks/T36-icsbgc-real-cassis-per-anchor-parser.md) |
| T37 | MASPR wrapper (clone, env, FastAPI adapter) + parser | 3 | L | T02,T04,T13 | C1.6 | done (t37-maspr-wrapper) | [T37-maspr-wrapper-parser.md](tasks/T37-maspr-wrapper-parser.md) |
| T38 | NPClassifier REST adapter | 3 | M | T01,T10 | C1.7 | done (t38-npclassifier-rest-adapter) | [T38-npclassifier-rest-adapter.md](tasks/T38-npclassifier-rest-adapter.md) |
| T39 | ClassyFire REST adapter (+RDKit InChIKey) | 3 | M | T01,T10,T52 | C1.8 | done (t39-classyfire-rest-adapter) | [T39-classyfire-rest-adapter.md](tasks/T39-classyfire-rest-adapter.md) |
| T40 | ADMET-AI env + adapter + parser | 3 | M | T02,T04,T11 | C1.9 | done (t40-admet-ai-env-adapter) | [T40-admet-ai-env-adapter-parser.md](tasks/T40-admet-ai-env-adapter-parser.md) |
| T41 | KnownClusterBlast: antiSMASH scoring algorithm + env | 3 | L | T23 | C3.2 | done (t41-mibig-kcb-scoring; forwarding the database dir into the `mibig_blast` rule env split to T73) | [T41-knownclusterblast-antismash-scoring-algorithm-en.md](tasks/T41-knownclusterblast-antismash-scoring-algorithm-en.md) |
| T42 | CoreFinder: transformers pin, loud failures, prefetch | 3 | M | T02,T15 | C3.1 | done (t42-corefinder-pin-loud-failures) | [T42-corefinder-transformers-pin-loud-failures-prefet.md](tasks/T42-corefinder-transformers-pin-loud-failures-prefet.md) |
| T43 | BGC-MAC/MAP: upstream featurisation, strict load, adapter | 3 | M | T02 | C3.3 | in-progress (t43-bgc-mac-map-upstream-featurisation) | [T43-bgc-mac-map-upstream-featurisation-strict-load-a.md](tasks/T43-bgc-mac-map-upstream-featurisation-strict-load-a.md) |
| T44 | RAIChU: honest inputs, version pin | 3 | M | T01 | C3.4 | in-progress (t44-raichu-honest-inputs) | [T44-raichu-honest-inputs-version-pin.md](tasks/T44-raichu-honest-inputs-version-pin.md) |
| T45 | antiSMASH parser: coordinates, core genes, real fixture | 3 | S | — | C3.6 | in-progress (t45-antismash-parser-fixes) | [T45-antismash-parser-coordinates-core-genes-real-fix.md](tasks/T45-antismash-parser-coordinates-core-genes-real-fix.md) |
| T46 | f-BGM hardening | 3 | S | T04 | C3.7 | done (t46-fbgm-hardening) | [T46-f-bgm-hardening.md](tasks/T46-f-bgm-hardening.md) |
| T47 | FunBGCeX hardening | 3 | S | T04 | C3.7 | done (t47-funbgcex-hardening) | [T47-funbgcex-hardening.md](tasks/T47-funbgcex-hardening.md) |
| T48 | BiG-SCAPE hardening | 3 | M | T04 | C3.7 | done (t48-bigscape-hardening) | [T48-big-scape-hardening.md](tasks/T48-big-scape-hardening.md) |
| T49 | TOUCAN real wrapper (only if decision 1 = wrap) | 3 | XL | T06,T20 | C1.2 | todo | [T49-toucan-real-wrapper.md](tasks/T49-toucan-real-wrapper.md) |
| T50 | BiG-SLiCE integration | 3 | M | T02,T04 | C2.1 | todo | [T50-big-slice-integration.md](tasks/T50-big-slice-integration.md) |
| T51 | CHAMOIS integration | 3 | M | T02,T04 | C2.2 | todo | [T51-chamois-integration.md](tasks/T51-chamois-integration.md) |
| T52 | RDKit as a declared dependency | 3 | S | — | C2.4 | todo | [T52-rdkit-as-a-declared-dependency.md](tasks/T52-rdkit-as-a-declared-dependency.md) |
| T53 | Chemprop / Riedling / Deep-PK (optional; else delete names) | 3 | M | T11 | C2.5 | todo | [T53-chemprop-riedling-deep-pk.md](tasks/T53-chemprop-riedling-deep-pk.md) |
| T60 | Test infrastructure: conftest, markers, samples.tsv, CI | 4 | M | — | C4.1 | done (t60-test-infrastructure) | [T60-test-infrastructure-conftest-markers-samples-tsv.md](tasks/T60-test-infrastructure-conftest-markers-samples-tsv.md) |
| T61 | Web server security | 4 | S | — | C4.3 | todo | [T61-web-server-security.md](tasks/T61-web-server-security.md) |
| T62 | Config single-source, asset-root helper, threads, timeouts | 4 | M | — | C4.4 | todo | [T62-config-single-source-asset-root-helper-threads-t.md](tasks/T62-config-single-source-asset-root-helper-threads-t.md) |
| T63 | ruff cleanup + dead code deletion | 4 | S | T05 | C4.4 | todo | [T63-ruff-cleanup-dead-code-deletion.md](tasks/T63-ruff-cleanup-dead-code-deletion.md) |
| T64 | Web: real GCF distances, novelty threshold, dead fields | 4 | S | T07 | C4.4 | todo | [T64-web-real-gcf-distances-novelty-threshold-dead-fi.md](tasks/T64-web-real-gcf-distances-novelty-threshold-dead-fi.md) |
| T65 | Licensing: LICENSE/NOTICE, data attribution | 4 | S | — | C4.5 | todo | [T65-licensing-license-notice-data-attribution.md](tasks/T65-licensing-license-notice-data-attribution.md) |
| T66 | `bigscape.py`: derive staged CDS translations correctly; keep exon structure | 2 | S | T15 | C1.10(2) | todo | [T66-bigscape-staging-derive-translations-correctly.md](tasks/T66-bigscape-staging-derive-translations-correctly.md) |
| T67 | Web: Step 4 consumers render empty states for not_computed values (split from T11) | 2 | S | T11 | C1.9 | todo | [T67-web-step-4-empty-states-for-not-computed-values.md](tasks/T67-web-step-4-empty-states-for-not-computed-values.md) |
| T68 | Name the Stachelhaus-NN matcher's own identifiers; relabel the remaining web pages (split from T13; narrowed by T37, which took the `maspr` id for the upstream wrapper) | 2 | S | T13,T37 | C1.6 | todo | [T68-rename-maspr-identifiers-and-web-labels.md](tasks/T68-rename-maspr-identifiers-and-web-labels.md) |
| T69 | Rename the `toucan` identifiers to `pfamwin`; relabel the About page (split from T20) | 2 | S | T20 | C1.2 | todo | [T69-rename-toucan-identifiers-and-web-labels.md](tasks/T69-rename-toucan-identifiers-and-web-labels.md) |
| T70 | Web launcher: SMIPS and CASSIS selectable with their inputs (split from T35; InterProScan comes from the server's T80 install or an uploaded TSV, never a request-supplied path) | 4 | S | T34,T35,T33 | C1.4/C1.3 | todo | [T70-web-launcher-smips-cassis-options.md](tasks/T70-web-launcher-smips-cassis-options.md) |
| T71 | Web launcher: icsbgc boundary-calling options (MEME location, anchors-only toggle; split from T36) | 4 | S | T36,T70 | C1.5 | todo | [T71-web-launcher-icsbgc-cassis-options.md](tasks/T71-web-launcher-icsbgc-cassis-options.md) |
| T72 | Stachelhaus-NN reference table is `head -892` of the published 2293-row table (split from T37) | 2 | S | T37 | C1.6 | todo | [T72-stachelhaus-reference-table-is-truncated.md](tasks/T72-stachelhaus-reference-table-is-truncated.md) |
| T73 | `mibig_blast` rule env: forward the KnownClusterBlast database dir (split from T41) | 3 | S | T41 | C3.2 | todo | [T73-mibig-blast-rule-env-database-dir.md](tasks/T73-mibig-blast-rule-env-database-dir.md) |
| T74 | FunBGCeX: drop the unused source clone; surface worker crashes (split from T47) | 3 | S | T47 | C3.7 | todo | [T74-funbgcex-drop-source-clone-surface-worker-crashes.md](tasks/T74-funbgcex-drop-source-clone-surface-worker-crashes.md) |
| T75 | Surface consolidation failures in `discover_bgcs` and the web runner (split from T48) | 3 | S | T48 | C3.7 | done (t75-surface-consolidation-failures) | [T75-surface-consolidation-failures-in-mine-and-web.md](tasks/T75-surface-consolidation-failures-in-mine-and-web.md) |
| T76 | Container route for `smips_mining`: InterProScan image usable with `--use-conda`, data bind-mount, container-aware `onstart` gate (split from T34) | 3 | M | T34,T06 | C2.3/C0.5 | superseded by T80 (InterProScan 6 starts its own member-tool containers; `smips_mining` runs on its conda env and the image was removed. The container-aware gate for starfish/cassis/icsbgc is still open) | [T76-interproscan-container-route.md](tasks/T76-interproscan-container-route.md) |
| T77 | Data contract + consolidation for single-genome starfish records: `starfish_captains`, `nearest_captain` labelled `funsuite-heuristic:captain-proximity`; element fields stay empty (split from T31, decision 7) | 3 | M | T01,T31 | C1.1 (amended) | todo | [T77-starfish-single-genome-data-contract.md](tasks/T77-starfish-single-genome-data-contract.md) |
| T78 | Web: starfish candidate captains + single-genome empty states; unlock `starfish` in the launcher (split from T31, decision 7) | 4 | M | T30,T77 | C1.1 (amended) | todo | [T78-web-starfish-single-genome-views.md](tasks/T78-web-starfish-single-genome-views.md) |
| T79 | starfish: let the `starfish_mining` rule reach the linux-64 starfish toolkit env (helper env + `FUNSUITE_STARFISH_ENV`, container `%environment`); split from T30 | 3 | M | T30,T06 | C1.1 (amended) | todo (variable name to confirm; live part needs a linux-64 host) | [T79-starfish-rule-reaches-toolkit-env.md](tasks/T79-starfish-rule-reaches-toolkit-env.md) |
| T80 | SMIPS on InterProScan 6: Nextflow pipeline pinned to 6.0.2.2, InterPro 110.0 data and member-tool images installed by `funsuite setup`, offline pre-flight and run; supersedes T76 | 3 | L | T34,T35 | C2.3 (amended) | done (t80-interproscan6; installer, pre-flight and a full `funsuite smips` run verified on macOS/arm64 with Docker, fixture `tests/fixtures/smips/interproscan6`; Apptainer/Singularity/Podman routes unverified) | [T80-interproscan6-migration.md](tasks/T80-interproscan6-migration.md) |
