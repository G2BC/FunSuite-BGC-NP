# ==============================================================================
# BGC Annotate rule (T265): the annotators of `tools.bgc_annotate` on the genes of the consolidated BGCs
# ==============================================================================
# It starts after BGC Mining, as `chemical_structure` does, and no edge joins the two rules (decision 30): they are
# independent in the DAG. Each takes every core it is given (decision 17, `rule_cpus`), so under `--cores N` the two
# jobs of one sample run one after the other; they overlap only with a `threads:` override or on a cluster. No later
# rule reads its report until a card makes one read its exports (T280). The genes' translations come from the
# GenBank the consolidation writes beside its report (`consolidated/fungi_bgc_consolidated.gbk`); the consolidated
# report itself is never written by this rule.


rule bgc_annotate:
    input:
        consolidated_json="results/{sample}/consolidated/fungi_bgc_consolidated.json",
        # The BGC Mining outputs the listed annotators read (T267: results/{sample}/antismash for
        # antismash_harvest); the script does not pass them, each annotator finds its own under the sample.
        bgc_mining=get_bgc_annotate_bgc_mining_inputs,
    output:
        # The evidence tables (evidence/), the tools' own files (raw/) and the runner's cache (cache/) are written
        # beside it; only the report is declared, so the cache outlives a rerun of the job.
        report_json="results/{sample}/bgc_annotate/bgc_annotate.json",
    log:
        "logs/{sample}/bgc_annotate.log",
    conda:
        "funsuite-bgc-np"
    threads: rule_cpus("bgc_annotate")
    resources:
        # DeepLoc 2.1's driver (the localization annotator, when the user's licensed copy is installed) peaks at 6-11 GB
        # (T275); the runner itself stays under 1 GB on a chromosome.
        mem_mb=config.get("bgc_annotate", {}).get("mem_mb", 12000),
        time_min=config.get("bgc_annotate", {}).get("time_min", 60),
    params:
        # `bgc_annotate.strategy`: the strategy StrategyFactory resolves (common.smk refuses an unknown name
        # when the workflow is parsed).
        strategy=config.get("bgc_annotate", {}).get("strategy", "ensemble"),
        # The `tools.bgc_annotate` list (the Snakefile's BGC_ANNOTATE_TOOLS), passed as
        # `funsuite bgc-annotate --annotators` even when empty: the job runs exactly these annotators.
        annotators=lambda wildcards: list(BGC_ANNOTATE_TOOLS),
    script:
        "../scripts/run_bgc_annotate.py"
