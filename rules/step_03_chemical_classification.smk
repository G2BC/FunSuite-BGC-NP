# Step 3: Chemical Classification Rule

rule step3_chemical_classification:
    input:
        structures="results/{sample}/structures/step2_predictions.json",
    output:
        classification_json="results/{sample}/classification/step3_classification.json",
        classification_tsv="results/{sample}/classification/chemical_classification.tsv",
    shell:
        """
        set -euo pipefail
        funsuite classify "{input.structures}" \
            --output "{output.classification_json}" \
            --output-tsv "{output.classification_tsv}"
        """

