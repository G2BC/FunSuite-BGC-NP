# ==============================================================================
# Merged dataset rule (T368, board decision 51): BGC Mining's report with every later step's results merged in
# ==============================================================================
# The last rule of a sample: it waits for the report of every step that runs (BGC Annotate always; Chemical Structure,
# Chemical Classification and Bioactivity & Properties when their `tools:` list names them) and writes the dataset the web
# app serves, on disk, as `funsuite merge-reports` and a web job do, so a Snakemake tree, a CLI tree and a web job give the
# same file for the same reports. It never rewrites `consolidated/fungi_bgc_consolidated.json`: that file is an input of
# `chemical_structure` and `bgc_annotate`, so a rewrite (by this rule, a hook or anything else) makes the next `snakemake`
# run plan all four steps again ("updated input files"); a real dry run after such a rewrite showed exactly that. No tool
# runs, nothing is downloaded and nothing needs verifying, so the onstart gate has nothing for it. A merge reads a few JSON
# files in one process: the rule declares no `threads:` (Snakemake's one) and has no config section of its own.


def get_merged_dataset_reports(wildcards):
    """The reports the merged dataset takes in, besides the consolidated report: BGC Annotate's always (its target is
    in every run) and the report of each later step the run makes. Declared so that the rule runs after them and again
    when one of them changes. The command merges every report it finds in the sample's directory, as `GET /api/results`
    does, so a report an earlier run of a step now switched off left in the tree is merged too.
    """
    sample = f"results/{wildcards.sample}"
    reports = [L(f"{sample}/bgc_annotate/bgc_annotate.json")]
    if "chemical_structure" in CHEMICAL_STRUCTURE_TOOLS:
        reports.append(L(f"{sample}/chemical_structure/chemical_structure.json"))
        # the join (T602): the merge puts it into the dataset
        reports.append(L(f"{sample}/chemical_structure/structure_of_record.json"))
    if "chemical_classification" in CHEMICAL_CLASSIFICATION_TOOLS:
        reports.append(
            L(f"{sample}/chemical_classification/chemical_classification.json")
        )
    if "bioactivity_properties" in BIOACTIVITY_PROPERTIES_TOOLS:
        reports.append(
            L(f"{sample}/bioactivity_properties/bioactivity_properties.json")
        )
    return reports


rule merged_dataset:
    input:
        consolidated_json=L("results/{sample}/consolidated/fungi_bgc_consolidated.json"),
        reports=get_merged_dataset_reports,
    output:
        merged_json=L("results/{sample}/merged/fungi_bgc_merged.json"),
    log:
        "logs/{sample}/merged_dataset.log",
    conda:
        "funsuite-bgc-np"
    resources:
        mem_mb=2000,
        time_min=30,
    script:
        "../scripts/run_merged_dataset.py"
