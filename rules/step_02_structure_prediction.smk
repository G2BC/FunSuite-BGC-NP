# Step 2: Chemical Structure Prediction Rule

rule step2_structure_prediction:
    input:
        consolidated_json="results/{sample}/consolidated/fungi_bgc_consolidated.json",
    output:
        predictions_json="results/{sample}/structures/step2_predictions.json",
        predictions_tsv="results/{sample}/structures/maspr_predictions.tsv",
    params:
        engine=lambda wildcards: config.get("step2_engine", "ensemble"),
    shell:
        """
        set -euo pipefail
        funsuite structure "{input.consolidated_json}" \
            --output "{output.predictions_json}" \
            --output-tsv "{output.predictions_tsv}" \
            --engine {params.engine}
        """

