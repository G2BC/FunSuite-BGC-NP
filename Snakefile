from pathlib import Path


include: "rules/common.smk"
include: "rules/bgc_mining.smk"
include: "rules/annotation.smk"
include: "rules/prediction.smk"


GENOMES = sorted(set(glob_wildcards("data/genomes/{sample}/{genome_file}").sample))

# Tools configuration: each tool can be enabled or disabled via config.yaml or --config
ENABLED_TOOLS = config.get("tools", {})
STEP1_TOOLS = ENABLED_TOOLS.get("step1", ["antismash"])
STEP2_TOOLS = ENABLED_TOOLS.get("step2", ["annotate"])
STEP4_TOOLS = ENABLED_TOOLS.get("step4", ["predict"])

TARGETS = []
if GENOMES:
    if "antismash" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/antismash", sample=GENOMES))
    if "corefinder" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/corefinder", sample=GENOMES))
    if "fbgm" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/fbgm", sample=GENOMES))
    if "toucan" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/toucan", sample=GENOMES))
    if "funbgcex" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/funbgcex", sample=GENOMES))
    if "smips" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/smips", sample=GENOMES))
    if "cassis" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/cassis", sample=GENOMES))
    if "icsbgc" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/icsbgc", sample=GENOMES))
    if "starfish" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/starfish", sample=GENOMES))
    if "mibig_blast" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/mibig_blast", sample=GENOMES))
    if "bigscape" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/bigscape", sample=GENOMES))
    if "consolidate" in STEP1_TOOLS or "consolidation" in STEP1_TOOLS:
        TARGETS.extend(expand("results/{sample}/consolidated/fungi_bgc_consolidated.json", sample=GENOMES))
    if "corefinder" in STEP2_TOOLS:
        TARGETS.extend(expand("results/{sample}/corefinder", sample=GENOMES))
    if "annotate" in STEP2_TOOLS:
        TARGETS.extend(expand("results/{sample}/annotations/{sample}.gff3", sample=GENOMES))
    if "predict" in STEP4_TOOLS:
        TARGETS.extend(expand("results/{sample}/predictions/{sample}.tsv", sample=GENOMES))


rule all:
    input:
        TARGETS,


onstart:
    shell("mkdir -p results logs tmp")
    from funsuite_bgc_np.setup_tools import preflight_check_tools

    preflight_check_tools(
        tools={
            "step1": STEP1_TOOLS,
            "step2": STEP2_TOOLS,
            "step4": STEP4_TOOLS,
        },
        auto_download=False,
    )
