# ==============================================================================
# BGC Annotate rule (T265): the annotators of `tools.bgc_annotate` on the genes of the consolidated BGCs
# ==============================================================================
# It starts after BGC Mining, as `chemical_structure` does, and no edge joins the two rules (decision 30): they are
# independent in the DAG. Each takes every core it is given (decision 17, `rule_cpus`), so under `--cores N` the two
# jobs of one sample run one after the other; they overlap only with a `threads:` override or on a cluster. One rule reads its
# report: `curated_join` (T602, the user's decision of 2026-10-31, "join after both"), which runs when this job and
# `chemical_structure` have both ended, and Chemical Classification (so Bioactivity & Properties) waits for the join; no step reads the summaries
# otherwise (a step that does goes through `load_annotation_features`, T280, never the evidence tables). The job also writes the exports of the summaries (T280: `bgc_annotate/exports/`, the BGC table, the
# GFF3, the gene table and one GenBank per BGC) beside the report. The genes' translations come from the
# GenBank the consolidation writes beside its report (`consolidated/fungi_bgc_consolidated.gbk`); the consolidated
# report itself is never written by this rule. Since decision 41 (T316) the job runs InterProScan 6 (every installed
# member, GO terms and pathways) and SMIPS on the proteins of the consolidated BGCs itself (interproscan_ingest): it
# takes no InterProScan input, Nextflow comes from FUNSUITE_SMIPS_ENV and the member tools run in the container engine
# `funsuite setup` pulled them with, which the onstart gate verifies.


rule bgc_annotate:
    input:
        consolidated_json=L("results/{sample}/consolidated/fungi_bgc_consolidated.json"),
        # The BGC Mining outputs the listed annotators read (T267: results/{sample}/antismash for
        # antismash_harvest); the script does not pass them, each annotator finds its own under the sample.
        # No InterProScan run: interproscan_ingest makes it in this job (decision 41).
        bgc_mining=get_bgc_annotate_bgc_mining_inputs,
    output:
        # The evidence tables (evidence/), the tools' own files (raw/), the runner's cache (cache/), the
        # InterProScan run of the BGC proteins (interproscan/) and the exports (exports/, T280) are written beside
        # it; only the report is declared, so the cache outlives a rerun of the job and only new proteins are
        # searched again.
        report_json=L("results/{sample}/bgc_annotate/bgc_annotate.json"),
    log:
        "logs/{sample}/bgc_annotate.log",
    conda:
        "funsuite-bgc-np"
    threads: rule_cpus("bgc_annotate")
    resources:
        # DeepLoc 2.1's driver (the localization annotator, when the user's licensed copy is installed) peaks at 6-11 GB
        # (T275); the runner itself stays under 1 GB on a chromosome, and Nextflow under 2.5 GB beside the container
        # engine's own memory. InterProScan with every member takes hours on a few hundred proteins (T316).
        mem_mb=config.get("bgc_annotate", {}).get("mem_mb", 12000),
        time_min=config.get("bgc_annotate", {}).get("time_min", 1440),
    params:
        # `bgc_annotate.strategy`: the strategy StrategyFactory resolves (common.smk refuses an unknown name
        # when the workflow is parsed).
        strategy=config.get("bgc_annotate", {}).get("strategy", "ensemble"),
        # The `tools.bgc_annotate` list (the Snakefile's BGC_ANNOTATE_TOOLS), passed as
        # `funsuite bgc-annotate --annotators` even when empty: the job runs exactly these annotators.
        annotators=lambda wildcards: list(BGC_ANNOTATE_TOOLS),
        # `bgc_annotate.eggnog_mapper.sensitive` (T594): passed as `funsuite bgc-annotate --eggnog-sensitive`, eggNOG-mapper's opt-in sensitive
        # search; it is always of the Fungi-only database.
        eggnog_sensitive=lambda wildcards: _eggnog_sensitive(),
        # `bgc_annotate.deeptmhmm2.enabled: false` (T655): passed as `funsuite bgc-annotate --no-deeptmhmm2`, DeepTMHMM2 left out of the InterProScan run
        # (it is the run's critical path on an engine that emulates its image); the onstart gate then verifies InterProScan without it.
        deeptmhmm2=lambda wildcards: not _deeptmhmm2_switched_off(),
        # `bgc_annotate.structure_search.scope` (T287 split (b)): passed as `funsuite bgc-annotate --structure-search-scope` (named only when it is not `all`); the opt-in annotator itself
        # is in the `tools.bgc_annotate` list above when `bgc_annotate.structure_search.enabled` is true.
        structure_search_scope=lambda wildcards: _structure_search_scope(),
        # `bgc_annotate.host_context` (T677 D2): passed as `funsuite bgc-annotate --host-context`, the sample's host (plant, animal, both; `unknown` when
        # undeclared, which names no flag). The annotators whose positive class needs a host read it; the report records it in its metadata.
        host_context=lambda wildcards: _host_context(),
        # `bgc_annotate.holdout` and `bgc_annotate.exclude_reference_taxon` (T441 part (a)): passed as `funsuite bgc-annotate --holdout` (named only when it is not `none`) and one
        # `--exclude-reference-taxon` for each taxid. They hold references out of reference_homology (and curated_match) when the kept DIAMOND tables are read; production names neither.
        holdout=lambda wildcards: _holdout(),
        exclude_reference_taxon=lambda wildcards: _exclude_reference_taxon(),
        # `bgc_annotate.reference_search_depth`: passed as `funsuite bgc-annotate --reference-search-depth` (named only when it is not 25, production's: the targets DIAMOND keeps per query and
        # database, 0 for `all`). Only a hold-out reads a deeper search: it keeps the 25 best hits that stay once the references are left out, so it is exact.
        reference_search_depth=lambda wildcards: _reference_search_depth(),
    script:
        "../scripts/run_bgc_annotate.py"
