# Step 4: Bioactivity and Properties Rule

rule step4_bioactivity_and_properties:
    input:
        structures="results/{sample}/structures/step2_predictions.json",
        classification="results/{sample}/classification/step3_classification.json",
    output:
        bioactivity_json="results/{sample}/bioactivity/step4_bioactivity.json",
        bioactivity_tsv="results/{sample}/bioactivity/bioactivity_predictions.tsv",
    shell:
        """
        set -euo pipefail
        funsuite bioactivity "{input.structures}" \
            --output "{output.bioactivity_json}" \
            --output-tsv "{output.bioactivity_tsv}"
        """

