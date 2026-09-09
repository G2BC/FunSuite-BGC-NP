rule antismash_mining:
    input:
        directory("data/genomes/{sample}"),
    output:
        directory("results/antismash/{sample}"),
    threads: 8
    resources:
        mem_mb=12000,
        time_min=240,
    shell:
        """
        set -euo pipefail
        INPUT_DIR="$(pwd)/{input}"
        OUTPUT_DIR="$(pwd)/{output}"
        mkdir -p "$OUTPUT_DIR"

        GENOME_FILE=$(find "$INPUT_DIR" -maxdepth 1 -type f \( -iname '*.fasta' -o -iname '*.fna' -o -iname '*.fa' -o -iname '*.ffn' \) | head -n 1)
        if [ -z "$GENOME_FILE" ]; then
            echo "No genome sequence file found in {input}" >&2
            exit 1
        fi

        if ! command -v antismash >/dev/null 2>&1; then
            echo "antiSMASH is not installed in the active Conda environment" >&2
            exit 1
        fi

        antismash \
            "$GENOME_FILE" \
            --taxon fungi \
            --output-dir "$OUTPUT_DIR" \
            --cpus {threads} \
            --genefinding-tool none
        """
