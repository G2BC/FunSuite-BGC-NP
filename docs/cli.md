# Command-line reference

Every `funsuite` subcommand takes `--help`. The step commands are `funsuite gene-prediction` (opt-in), `bgc-mining`, `bgc-annotate`, `chemical-structure`, `chemical-classification` and `bioactivity-properties`; each tool also has a standalone command. The examples assume the `funsuite-bgc-np` environment is active and the shell has been re-activated after `funsuite setup` ([installation.md](installation.md)). How each tool is wrapped is in [tool_notes.md](tool_notes.md); the tool and step overview is in [tools.md](tools.md).

## Gene Prediction (opt-in)

Gene Prediction accepts **one small genomic sequence per file** (a GenBank or FASTA file with exactly one record, 1 to 1,192,580 bp: 1.5 times the largest Starship, `--max-sequence-bp` sets another limit), in IUPAC DNA with no gene models. A sample folder must hold exactly one such file, which is never picked from several. `funsuite gene-prediction` runs the input guard and then the strategy named by `--strategy`: the default `combined` (the five predictors, the protein evidence, TSEBRA and the rescue), `combined_evm` (EVidenceModeler in TSEBRA's place) or one predictor alone (`geneml`, `tiberius`, `vipsania`, `helixer`, `annevo`; for tests and comparison). The specification is `docs/gene_prediction.md`.

The predictors are installed by `funsuite setup` like every other tool (opt-in governs running, never installing): geneML 1.3.2 (helper environment `funsuite-geneml`, `FUNSUITE_GENEML_ENV`), Tiberius v2.0.9 with its `fungi` weights (`funsuite-tiberius`, `FUNSUITE_TIBERIUS_ENV`, weights in `third_party/tiberius`, `FUNSUITE_TIBERIUS_DIR`), Vipsania 1.1.0 with its `fh1kg88z` model (`funsuite-vipsania`, `FUNSUITE_VIPSANIA_ENV`, model in `third_party/vipsania`, `FUNSUITE_VIPSANIA_DIR`), Helixer v0.3.7 with HelixerPost v0.3.0 and the model `fungi_v0.3_a_0100` (`funsuite-helixer`, `FUNSUITE_HELIXER_ENV`, model in `third_party/helixer`, `FUNSUITE_HELIXER_DIR`) and ANNEVO v2.3.2 (`funsuite-annevo`, `FUNSUITE_ANNEVO_ENV`, files in `third_party/annevo`, `FUNSUITE_ANNEVO_DIR`), which is under a non-commercial licence: it is installed by default after a printed notice, `funsuite setup --skip annevo` opts out.

```bash
funsuite setup --tools geneml,tiberius,vipsania,helixer,annevo # creates the five environments (HelixerPost is compiled; ANNEVO's licence is printed first), downloads Tiberius' weights (29.8 MB), Vipsania's model (100.9 MB) Helixer's model (25.1 MB) and ANNEVO's files (58.7 MB), verifies every sha256
funsuite setup --skip annevo                     # everything but ANNEVO (non-commercial licence): records the opt-out; `funsuite setup --tools annevo` opts back in
funsuite setup --check-only                     # compares the sha256 of geneML's model and of the weights of Tiberius and Vipsania again
funsuite bootstrap-tiberius                     # Tiberius' weights alone (needs funsuite-tiberius created by setup for the pre-flight)
funsuite bootstrap-vipsania                     # Vipsania's model alone (needs funsuite-vipsania created by setup for the pre-flight)
funsuite bootstrap-annevo                       # ANNEVO's files alone, after the licence notice (needs funsuite-annevo created by setup for the pre-flight)
funsuite bootstrap-helixer                      # Helixer's model alone (needs funsuite-helixer created by setup for the pre-flight)
funsuite setup --tools metaeuk,miniprot,orthodb-pezizomycotina,gene_evidence   # Gene Prediction's protein evidence: MetaEuk, the OrthoDB partition (39.2 GB streamed, 8.27 GB kept), the light set and the MetaEuk database
funsuite setup --tools orthodb-pezizomycotina --from-file /path/to/Pezizomycotina_odb13.fa   # register an existing partition (md5 checked), no download
funsuite setup --tools orthodb-pezizomycotina --keep-source            # keep the 39.2 GB archive (resumable) instead of streaming it
funsuite bootstrap-orthodb-pezizomycotina [--from-file PATH | --keep-source]   # the partition alone
```

The protein evidence of one sequence is searched and then aligned; the two commands share an output directory, because miniprot aligns the OrthoDB proteins MetaEuk selected:

```bash
funsuite metaeuk  --assembly path/to/starship.gbk --output-dir results/starship --cpus 4   # minutes: MetaEuk over the 9.5 GB database (7.7 GiB resident)
funsuite miniprot --assembly path/to/starship.gbk --output-dir results/starship --cpus 4   # seconds: miniprot over the light set and the pre-selected OrthoDB proteins (0.2 GB resident)
```

`funsuite miniprot` writes `evidence/miniprot_alignments.tsv` (each alignment with its class), `evidence/miniprot_lesions.tsv` (each flagged frameshift or in-frame stop, the lesion call it belongs to, how many alignments flag and cover it and their fraction: a call needs two organisms and at least half of the covering alignments), `evidence/miniprot_protein_alignments.gff3` (the intact alignments as EVM's `miniprot_protAln` track), `candidates/miniprot.tsv`, `evidence/miniprot.run.json` and miniprot's own GFF3 under `raw/miniprot/`; the details are in `docs/gene_prediction.md` §4.10.

```bash
# Check an input alone: exit 0 (accepted) or 1 (refused; each reason names the file, the value measured, the limit and the option)
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship --check-input
funsuite gene-prediction data/genomes/starship_sample --check-input --max-sequence-bp 1200000

# The default strategy `combined`: the five predictors, MetaEuk and miniprot, TSEBRA, the relaxed rescue, the intact-model gate (about 2 min without MetaEuk, 7 more with it on a 20 kb Starship; 16 GB of RAM or more)
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship --cpus 4
# EVidenceModeler in TSEBRA's place
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship_evm --strategy combined_evm --cpus 4
```

geneML runs as its own process in `funsuite-geneml`, once per sequence (its score threshold depends on its input: under 100 kb a fixed 0.50, from 100 kb a threshold from the valley of the score histogram, else the fallback 0.50; the run record names the mode and the value). It keeps geneML's own files under `<output-dir>/raw/geneml/`, a normalised GFF3 and a table with **every transcript it proposed as a candidate** under `<output-dir>/candidates/` (`geneml.gff3`, `geneml.tsv`, `geneml.run.json`), and `funsuite geneml` keeps no gene (the intact-model gate, the locus tags and the files below are those of `funsuite gene-prediction --strategy geneml`). `--cpus N` is geneML's `-c`; the outputs are byte-identical for `-c 1` and `-c 4`, and the run is bounded by `--timeout-min` (`timeouts.gene_prediction`, `timeouts.geneml`).

```bash
# geneML alone on one sequence (the same guard), standalone
funsuite geneml --assembly path/to/starship.gbk --output-dir results/starship_geneml --cpus 4
# the same predictor as the single-predictor strategy of Gene Prediction (for tests and comparison): it also gates the candidates and writes the genes
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship --strategy geneml
```

**The genes Gene Prediction keeps.** `funsuite gene-prediction --strategy geneml|tiberius` runs the predictor, then the **intact-model gate**: only intact protein-coding models are kept (a start codon ATG and a stop codon, no internal stop, no frameshift, every intron at least 20 nt with a GT-AG, GC-AG or AT-AC splice class read from the sequence, one representative transcript per gene taken from the predictor's own first rank, no coding overlap on one strand; a model whose ORF runs off the end of the sequence is kept as partial). Pseudogenes and degraded models are left for a later module; every rejection is in `rejected_models.tsv` with its rule and value. The kept genes get the locus tags `<record id>_g<NNNNN>` (`SSB000001.1_g00010`, `..._g00020`, by start position) and the step writes, in `<output-dir>`, `<sample>.gbk` (the input record plus a `gene`, `mRNA` and `CDS` per gene with `/locus_tag`, `/codon_start`, `/transl_table=1`, `/translation` and `/inference`), `<sample>.gff3` (one `ID` per CDS), `<sample>.faa` (the proteins with FunSuite's sequence key) and `gene_prediction.json` (the report: input, strategy, the Gene Prediction policy version, each predictor's run, the genes, the rejections, the status level). Zero kept genes is a result (`no_gene_predicted`), a failed predictor is a `failed` report with no gene file. BGC Mining reads these files (below). Specification: [`docs/gene_prediction.md`](gene_prediction.md) §5-§6.

Tiberius follows the same shape (`funsuite tiberius`, `--strategy tiberius`; files under `raw/tiberius/` and `candidates/tiberius.*`). It runs `python -I -m tiberius.main` with the local weights (never `--model_cfg`, which downloads) on the sequence **gzip-compressed**: Tiberius clamps its chunk length to the longest contig of a plain file shorter than the model's 100,080 bp (issue #115; 3,958 of the 4,673 Starships), and never of a `.gz` one. The run **fails** if its console or log says it clamped anyway or if the chunk length its log reports is not the model's `default_seq_len`; it also fails for a sequence under Tiberius' 1,000 bp minimum, which it skips without a word (exit 0, no GFF3). `--cpus N` sets the OpenMP and TensorFlow thread pools; the outputs are byte-identical for 1 and 4 CPUs.

```bash
funsuite tiberius --assembly path/to/starship.gbk --output-dir results/starship_tiberius --cpus 4
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship --strategy tiberius
```

Vipsania (Krieg and Stanke 2026, an unsupervised deep-learning gene finder; MIT code, **weights of an unstated licence**) follows the same shape (`funsuite vipsania`, `--strategy vipsania`; files under `raw/vipsania/` and `candidates/vipsania.*`). It is the slowest and hungriest predictor of Gene Prediction and runs on a CPU as `python -I -m vipsania annotate fh1kg88z <sequence> --model_dir third_party/vipsania -T 200000 -B 1`: a sequence of 20,000 bp or more is predicted at a chunk of 200,000 bp whatever its length (about 90 seconds and 3.6 GB at 4 CPUs for the 60 kb fragment of Af293 chromosome 1, 18 genes); the batch size is 1, not benchmark v1's 4, because Vipsania fills a batch with copies of its last chunk (`-B 4`: 474 s and 10.1 GB, byte-identical output). The run **fails** if the log's chunk length is not the context asked for and for a sequence under Vipsania's 1,000 bp minimum, which it skips without a word. `--cpus N` sets the OpenMP and TensorFlow thread pools; the outputs are byte-identical for 1 and 4 CPUs.

```bash
funsuite vipsania --assembly path/to/starship.gbk --output-dir results/starship_vipsania --cpus 4
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship --strategy vipsania
```

Helixer (Holst et al., *Nature Methods* 2025; Helixer v0.3.7 and HelixerPost v0.3.0 are GPL-3.0 and run only as their own processes, the model is CC-BY-4.0) follows the same shape (`funsuite helixer`, `--strategy helixer`; files under `raw/helixer/` and `candidates/helixer.*`). It is the quickest predictor of Gene Prediction (about 30 seconds and 1.6 GB for the 60 kb fragment of Af293 chromosome 1, 27 transcripts) and, in benchmark v1, the lowest in precision. It runs `Helixer.py --model-filepath third_party/helixer/fungi/fungi_v0.3_a_0100.h5 --subsequence-length 21384 ...` (never `--lineage`, which downloads) and its own parameters stated (`TOOL_DEFAULTS["gene_prediction"]["helixer"]`). **`Helixer.py` exits 0 when HelixerPost fails**: the run is accepted only if its console holds `Helixer successfully finished the annotation`. `--species` (the input's organism, else `unknown`) only prefixes the gene ids; `--cpus N` sets the OpenMP and TensorFlow thread pools, and the outputs are byte-identical for 1 and 4 CPUs.

```bash
funsuite helixer --assembly path/to/starship.gbk --output-dir results/starship_helixer --cpus 4
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship --strategy helixer
```

ANNEVO (Zhang et al., *Nature Methods* 2026) follows the same shape (`funsuite annevo`, `--strategy annevo`; files under `raw/annevo/` and `candidates/annevo.*`) and is the one predictor with a **non-commercial licence** (the ANNEVO Non-Commercial License v1.0: academic institutions and non-profit organizations, non-commercial research). `funsuite setup` prints that licence before it downloads ANNEVO; `funsuite setup --skip annevo` opts out, and then `combined` runs without it (the report says `opted_out`) while `funsuite annevo` refuses to run. It runs `annotation.py -g ... -m third_party/annevo/saved_model/ANNEVO_Fungi.pt -l Fungi ...` from the files `funsuite setup` fetched from the pinned commit (the tag is v2.3.2; the code writes v2.3.1 in its GFF3, and the run record holds both). Its GFF3 has no `##gff-version` line (the normalised copy adds it), and its temporary directory is a short path because PyTorch's shared-memory manager fails on a socket path over 104 bytes. About 21 seconds and 0.9 GB for the 60 kb fragment of Af293 chromosome 1 (16 transcripts); the outputs are byte-identical for 1 and 4 CPUs.

```bash
funsuite annevo --assembly path/to/starship.gbk --output-dir results/starship_annevo --cpus 4
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship --strategy annevo
```

**From Gene Prediction to BGC Mining.** BGC Mining reads Gene Prediction's annotated GenBank only when asked, **by name** (`results/<sample>/gene_prediction/<sample>.gbk`, never the first file of a folder), and refuses an output that is missing, failed, edited or made from another input than the sample's, naming `funsuite gene-prediction`. Gene Prediction writes into `results/<sample>/gene_prediction/` and `--sample-id` names the files after the sample:

```bash
# Gene Prediction on a Starship (the folder holds ONE GenBank or FASTA file), then BGC Mining on what Gene Prediction kept
funsuite gene-prediction data/genomes/SSB000004.1 --strategy geneml --output-dir results/SSB000004.1/gene_prediction
funsuite bgc-mining data/genomes/SSB000004.1 --from-gene-prediction --output-dir results --tools antismash,funbgcex --antismash-annotation-profile minimal --skip-bigscape --skip-mibig-blast
# the same for the consolidation alone; --sample-input compares the sample's own input with the one Gene Prediction recorded
funsuite consolidate results/SSB000004.1 --from-gene-prediction --sample-input data/genomes/SSB000004.1 --skip-bigscape --skip-mibig-blast
```

The consolidated report records `metadata.input_from_step`, the sha256 of Gene Prediction's report and of the original input. In Snakemake, `gene_prediction.enabled: true` in `config/config.yaml` runs the rule `gene_prediction` on every sample before BGC Mining (opt-in; off, a run plans the jobs it always did); the strategy is `combined` by default, or `combined_evm` or one predictor for tests and comparison. A sheet row with `format: fasta` (a sequence with no gene models) is accepted only while Gene Prediction is enabled. See [`config/README.md`](../config/README.md) and `docs/gene_prediction.md` §3.1:

```bash
snakemake -n --configfile .tests/integration/config/config.yaml .tests/integration/config/gene_prediction.yaml   # plans gene_prediction before the mining rules
```

**Host-genome models (NCBI at run time) and their curation.** Host-genome gene models curate Gene Prediction's predictions: `funsuite gene-prediction --use-host-models` (strategies `combined` and `combined_evm`) retrieves genes the predictors missed (`host_recovered`), corrects predictions the protein evidence does not defend (`host_corrected`), keeps the prediction and lists the host model in `host_model_conflicts.tsv` where intact miniprot alignments favour it (`host_model_conflict`: a possible host annotation error), and records the host models that fail the gate on the host sequence itself (`host_model_defect`, `host_model_defects.tsv`), so the errors can go back to Starbase; RefSeq outranks GenBank, GenBank a file you gave (`docs/gene_prediction.md` §5a). `funsuite host-models` (and `funsuite gene-prediction --use-host-models`, `--host-assembly`, `--host-models`) finds the host assembly of the sequence, chooses its annotation, places the sequence on it, lifts the host models onto it and judges them with the intact-model gate: the host is the assembly named by `--host-assembly`, else the GenBank `DBLINK Assembly:` line, else the Starbase comment's `Host-Assembly`, else the organism (and strain) the record states, searched at NCBI Datasets (RefSeq before GenBank: a GenBank assembly with a current annotated paired RefSeq assembly uses RefSeq); **an assembly is a host only if it is of the same species AND the same strain as the input** (the NCBI taxon at the species rank of the pinned taxdump, and the input's `/strain` against the assembly's strain, isolate and culture-collection names; any other assembly, and one whose species or strain is not shown, is `not_same_strain` in `host_models.lookup`, counts as no host found and leaves the genes to the predictors; the pinned taxonomy, `funsuite setup --tools taxdump`, is therefore verified before a host-model run); the placement is minimap2 2.31 (`-x asm5 -c --eqx --cs -N 50 --secondary=yes`), accepted at a full-length identity of 0.99, through the coordinates of the Starbase element rows (a window of the contig), the named contig, or the assembly's genome package. A model that fails the gate on the host itself is a `host_model_defect`; one that is intact on the host and fails on the sequence is a lift artefact (`lift_indel`, `lift_clipped`), never a host error. **This is the one decided exception to "no download at run time"**: every NCBI answer is cached (`~/.cache/funsuite/ncbi/`, or `FUNSUITE_NCBI_CACHE_DIR`; it never expires, delete a file to ask NCBI again), recorded in the report (URL, accession.version, date, bytes, sha256) and, when a fetch fails or `--offline` finds the cache without it, the report says `host_models: unavailable (<reason>)` and the step is `degraded`. Set `FUNSUITE_NCBI_EMAIL` and `FUNSUITE_NCBI_API_KEY` (or `NCBI_API_KEY`) to send your own `email` and `api_key`; requests are at most 2.5 a second.

```bash
conda activate funsuite-bgc-np
funsuite setup --tools minimap2          # once: minimap2 2.31 and GenomeTools 1.6.6 in funsuite-minimap2
conda deactivate && conda activate funsuite-bgc-np
# the host models of one Starship (the host is found from the record's DBLINK, the Starbase comment or the organism name)
funsuite host-models --assembly path/to/SSB000003.1.gbk --output-dir results/SSB000003.1_host --cpus 2
# the same, replaying the cache with no request at all
funsuite host-models --assembly path/to/SSB000003.1.gbk --output-dir results/SSB000003.1_host --offline
# a host you name, or your own model file (a GFF3 in the sequence's coordinates; FILE.provenance.json is optional)
funsuite host-models --assembly path/to/starship.fasta --output-dir results/starship_host --host-assembly GCF_001890105.1
funsuite host-models --assembly path/to/starship.fasta --output-dir results/starship_host --host-models my_models.gff3
# recorded in the Gene Prediction report of a single-predictor run
funsuite gene-prediction --assembly path/to/starship.gbk --output-dir results/starship --strategy geneml --use-host-models
```

It writes `host_model_defects.tsv` (every lifted model that is not intact, with its category, the gate rule, both coordinates and the reason) and `host_models/` (`host_models.gff3`, the intact lifted models, validated by `gt gff3validator` and in the format `--host-models` reads; `lifted.tsv`, every host transcript in the placed span; `host_models.json`, the report block; the minimap2 PAF). In `gene_prediction.json` the block is `host_models` (data dictionary §14.N-§14.V). Specification: [`docs/gene_prediction.md`](gene_prediction.md) §5a.

**starfish's six gene families (always on).** `funsuite gene-prediction` always runs starfish's gene finder (`--starfish` is accepted and does nothing; no option turns it off) (the same upstream toolkit as BGC Mining, with the latest MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1) on the sequence: one `starfish annotate` for each of its six families (the YR captain family, DUF3723, FRE, MYB, NLR, PLP), each in its own directory. The loci are evidence (`evidence/starfish_family_loci.tsv`; starfish's models are **never written as genes** and `starfish consolidate` is not run), and once the genes are final BGC Mining's own `starfish sketch`, family `hmmsearch` and parser name the candidate captains on Gene Prediction's genes (`gene_prediction.json`: `starfish`, `starfish_captains`; a YR locus no kept model overlaps is starfish's own protein, `predicted`, and stays gene-less). `funsuite bgc-mining --from-gene-prediction` and `funsuite consolidate --from-gene-prediction` then **skip starfish** and read `gene_prediction/starfish/` (the report says `skipped in BGC Mining`); Snakemake: implied by `gene_prediction.enabled` (`gene_prediction.starfish: false` beside `enabled: true` stops the workflow when it is parsed). Every family locus becomes a **Starship component** with a state (`intact`; `disrupted`: a called frameshift or in-frame stop in the gene's CDS, in one of its introns or at its terminal stop codon; `truncated`: its protein covers too little of the family profile; `remnant`: domain hits and no gene model) in `gene_prediction.json` (`starship_components`) and `evidence/starship_components.tsv`; BGC Annotate gives the genes of the six families the role `starship_machinery` and names them (`Starship captain prometheusFam (tyrosine recombinase)`, `Starship FRE (ferric reductase)` ...); the final output lists them in `<sample>.starship_summary.tsv` and `<sample>.starship_components.tsv`. Specification: [`docs/gene_prediction.md`](gene_prediction.md) §4.10.

```bash
funsuite gene-prediction data/genomes/SSB000002.1 --strategy geneml --output-dir results/SSB000002.1/gene_prediction
funsuite bgc-mining data/genomes/SSB000002.1 --tools antismash,starfish --from-gene-prediction --output-dir results   # starfish is skipped: Gene Prediction ran it
jq '.starfish.families, .starfish_captains, [.starship_components[] | {component_id, family, locus_tag, state}]' results/SSB000002.1/gene_prediction/gene_prediction.json
```

## Step 1 — BGC Mining

Run all BGC Mining tools together or select specific tools. By default, **Consensus Consolidation (`mine-consolidate`) runs automatically** when mining completes across tools:

```bash
# Run all BGC Mining tools in canonical order with automatic consensus consolidation (CoreFinder off by default)
funsuite bgc-mining data/genomes/NC_007194.1 --tools all --output-dir results

# Enable optional CoreFinder post-consolidation analysis
funsuite bgc-mining data/genomes/NC_007194.1 --tools all --run-corefinder --output-dir results

# Run selected BGC Mining tools
funsuite bgc-mining data/genomes/NC_007194.1 --tools antismash,funbgcex --output-dir results

# Skip automatic consensus consolidation
funsuite bgc-mining data/genomes/NC_007194.1 --tools all --no-consolidate

# One time limit, in minutes, for each tool run of the command (each BGC Mining tool, and the DIAMOND, BiG-SCAPE
# and CoreFinder runs of the consolidation; not one limit for the whole command). Left out, each tool keeps
# its own default (TOOL_TIMEOUTS_MIN in src/funsuite_bgc_np/defaults.py)
funsuite bgc-mining data/genomes/NC_007194.1 --tools antismash,funbgcex --output-dir results --timeout-min 720

# Or run tools individually (each writes to results/<sample>/<tool>/ and does not consolidate)
funsuite antismash data/genomes/NC_007194.1 --output-dir results
funsuite corefinder results/NC_007194.1 --output-dir results
funsuite fbgm data/genomes/NC_007194.1 --output-dir results --cpus 8
funsuite funbgcex data/genomes/NC_007194.1 --output-dir results
# In the pipeline InterProScan 6 and SMIPS run in BGC Annotate, on the proteins of the consolidated BGCs only
#: `funsuite bgc-annotate results/NC_007199.1 --cpus 8` (below). Standalone, on a whole genome:
# InterProScan with every installed member, GO terms and pathways, offline (Nextflow of funsuite-smips via
# FUNSUITE_SMIPS_ENV + the container engine `funsuite setup` used, which must answer); --skip-deep-learning leaves out
# DeepTMHMM2 and SignalP 6, the members that take hours per thousand proteins (TMbed is not run)
funsuite interproscan data/genomes/NC_007199.1 --output-dir results --cpus 4
# SMIPS on that run: the rows of its five members, then the upstream smips.pl (perl 5.22 of funsuite-smips)
funsuite smips data/genomes/NC_007199.1 --output-dir results --interproscan-run
# ... or SMIPS alone, running InterProScan on its five members itself (or --interproscan-tsv <file>, anywhere)
funsuite smips data/genomes/NC_007199.1 --output-dir results --cpus 8
# CASSIS: upstream cassis.pl once per anchor gene (perl of funsuite-cassis via FUNSUITE_CASSIS_ENV + MEME 4.11.2 via
# FUNSUITE_MEME_DIR; >= 1 anchor: --anchor, --anchors-file, or --anchors-from-smips after a standalone `funsuite smips`)
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchor AFUA_6G09660 --cpus 2
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchors-from-smips --cpus 8
# In BGC Mining, CASSIS takes the anchors you name (SMIPS is no BGC Mining tool)
funsuite bgc-mining data/genomes/NC_007199.1 --tools antismash,cassis --cassis-anchor AFUA_6G09660 --cpus 8
# icsbgc: PF05141 anchor scan, then the upstream cassis.pl around every anchor (funsuite-icsbgc env + MEME 4.11.2
# via FUNSUITE_MEME_DIR or --meme-bin-dir); --skip-cassis runs the anchor scan alone (boundary_method = not_computed)
funsuite icsbgc data/genomes/NC_007194.1 --output-dir results --cpus 8
# starfish: candidate captains, family hmmsearch and sketch neighbourhoods in one genome, run with the toolkit env
# that FUNSUITE_STARFISH_ENV names (stored by `funsuite setup`: the egluckthaler::starfish 1.1.0 package on linux-64,
# its recipe replayed on macOS); no element boundaries
funsuite starfish data/genomes/NC_007194.1 --output-dir results --threads 8 --sketch-merge-bp 10000
# bigscape reads the mining tools' GenBank files under the directory (antiSMASH region files, FunBGCeX and icsBGC clusters), copied to
# <output-dir>/funsuite_input/: never consolidated/ or another step's directory, nor antiSMASH's combined .gbk of the annotated input, named after the input file, whose regions are the region files';
# --only names the tool directories to read (the bigscape_clustering rule passes the ones tools.bgc_mining lists, so a leftover
# directory of another tool is not read); a byte-identical copy of a selected file is read once (FunBGCeX writes each BGC twice)
funsuite bigscape results/NC_007194.1 --only antismash,funbgcex --output-dir results/NC_007194.1/bigscape \
  --cutoff 0.30 --classify category --label funsuite   # BiG-SCAPE 2.0.3 `cluster` (seeded launcher)
# mibig-blast writes only <sample>_mibig_blast.tsv/.json into --output-dir (no consolidated/ set) and exits
# non-zero on any MIBiG error; --mibig-dir <dir> names the KnownClusterBlast database, used alone
funsuite mibig-blast results/NC_007194.1 --output-dir results/NC_007194.1/mibig_blast \
  --evalue 1e-10 --cpus 8
# --only names the tool directories whose predictions are searched (the mibig_blast rule passes the ones tools.bgc_mining
# lists, so a leftover directory of another tool is not searched as a current result and consolidation reuses the
# summary); without it every tool directory present is read; a missing directory is an error
funsuite mibig-blast results/NC_007194.1 --only antismash,funbgcex --cpus 8
```

## BGC Mining Consensus Merging & Data Consolidation (`mine-consolidate`)

The consolidation engine (`funsuite mine-consolidate` or `funsuite consolidate`) executes an automated pre- and post-consolidation enrichment pipeline:
1. **Pre-Consolidation MIBiG DIAMOND search**: Runs DIAMOND blastp, with antiSMASH's options, against antiSMASH's KnownClusterBlast MIBiG database for every candidate BGC that has no MIBiG hit (antiSMASH's own KnownClusterBlast hit is kept; FunBGCeX BGCs are searched, since its "Similar BGC" is a FunBGCs-database entry kept in `funbgcs_similar_bgc`, not a MIBiG hit), then ranks the reference clusters with antiSMASH 8.0.4's KnownClusterBlast scoring (`similarity`, `score`, `hits`, `core_gene_hits`, `synteny_score`, `blast_score`; `method: upstream:antismash-kcb-algorithm@8.0.4`), reimplemented line by line — see [docs/bgc_mining.md §5](bgc_mining.md#5-mibig-knownclusterblast-scoring). Its summary goes to `consolidated/<sample>_mibig_blast.tsv/.json`. `results/<sample>/mibig_blast/`, the output of `funsuite mibig-blast` and the `mibig_blast` rule, is only read: its summary is reused instead of searching again when it records the same search (same query proteins, KnownClusterBlast database content, E-value and hit-record format), and otherwise the reason is reported and the search runs (a summary written by an older version, whose gene pairs hold no reference gene positions, is searched again).
2. **Pre-Consolidation BiG-SCAPE 2 Clustering**: Stages every candidate BGC as `consolidated/predicted_bgcs/<tool>_<scaffold>_<original id>.gbk` (LOCUS $\le 16$ characters, only CDS with a declared or derived `/translation` and their exon structure, CDS crossing the candidate's boundary left out and counted in `metadata.bigscape.cds_skipped`, `/gene_kind` only where the source annotation declares it) and runs the upstream BiG-SCAPE 2.0.3 (`python -m big_scape cluster --label funsuite_candidates --classify category --gcf-cutoffs 0.3` by default; `--bigscape-cutoff` / `--bigscape-classify`, or `bigscape.cutoff` / `bigscape.classify` in `config/config.yaml`, set both this run and the `bigscape_clustering` rule). The run goes to `consolidated/bigscape/`, never to `<sample>/bigscape/`, the `bigscape_clustering` rule's output. GCFs and below-cutoff distances are read from that run only (`consolidated/bigscape/output_files/funsuite_candidates_<timestamp>_c<cutoff>/<bin>/`) and recorded in `metadata.bigscape` (`method: upstream:big-scape@2.0.3`); a BiG-SCAPE failure fails the consolidation (use `--skip-bigscape` to consolidate without it). BiG-SCAPE has no seed option, so every run gets `PYTHONHASHSEED=0`, which makes its distances and edges the same from run to run at any core count, and runs through a `python -c` launcher that seeds numpy's global generator with 0 before upstream's own `big_scape.__main__`, which makes the families it calls with an Affinity Propagation that has no `random_state` the same too (FunSuite's reproducibility choice, one tie-breaking outcome among equally valid ones; both seeds are in the manifest and the cache key). See [docs/bgc_mining.md](bgc_mining.md) (BiG-SCAPE 2 bullet, *Reproducibility of a run*).
3. **Consensus Merging**: Harmonizes genomic coordinates (every tool's scaffold name is resolved to the assembly's record id, so FunBGCeX's `NC_007199` and antiSMASH's `NC_007199.1` are one scaffold and one locus is one BGC; an ambiguous name is kept and warned about; [docs/bgc_mining.md §4.1.1](bgc_mining.md#411-scaffold-names-one-spelling-per-assembly-record)), applies FunSuite's own sweeping-interval window consensus algorithm (no upstream consolidation tool runs; every consolidated BGC carries `method: funsuite-heuristic:consensus-sweep`), inherits assigned GCF IDs and top MIBiG hits, measures each BGC's distance to the nearest starfish candidate captain (`funsuite-heuristic:captain-proximity`; never a Starship link, since one genome delimits no element), and extracts sliced regional GenBank records into `clusters/`.
4. **Post-Consolidation CoreFinder (Optional)**: When explicitly requested (`--run-corefinder`), executes **CoreFinder** (ESM-2 + RoBERTa) across all consolidated BGC clusters (`consolidated/clusters/`) to detect core megasynthases, tailoring enzymes, and fine-grained gene roles, producing an enriched consensus database with zero data loss. The run goes to `consolidated/corefinder/`, never to `<sample>/corefinder/`, the `corefinder_annotation` rule's output; a completed run (its own, or one there) is reused only when its summary records the same cluster files and revisions.

A consolidation error at any of these stages fails `funsuite mine-consolidate`, `funsuite bgc-mining` and the web job instead of ending as a warning; see [docs/bgc_mining.md §6](bgc_mining.md#6-output-files-specification) (*Failure behaviour*).

```bash
# Consolidate existing BGC Mining predictions for a sample (runs MIBiG BLAST and BiG-SCAPE 2; CoreFinder off by default)
funsuite mine-consolidate results/NC_007194.1

# Consolidate with explicit assembly and enable optional CoreFinder post-consolidation
funsuite mine-consolidate results/NC_007194.1 \
  --assembly data/genomes/NC_007194.1/NC_007194.1_sequence.gbk \
  --run-corefinder

# Fine-tune pre- and post-consolidation steps
funsuite mine-consolidate results/NC_007194.1 --skip-bigscape --skip-mibig-blast

# Explicit organism metadata (takes precedence over the GenBank ORGANISM/source fields; required for
# FASTA+GFF3 inputs, which carry none). The same flags exist on `funsuite bgc-mining`; in Snakemake use the
# optional `organism`, `strain`, `taxonomy`, `tax_id` columns of your config/samples.tsv (see config/samples.example.tsv).
funsuite mine-consolidate results/NC_007194.1 --organism "Aspergillus fumigatus" --strain Af293 \
  --taxonomy "Eukaryota; Fungi; Dikarya; Ascomycota; Pezizomycotina; Eurotiomycetes; Eurotiales; Aspergillaceae; Aspergillus" \
  --tax-id 330879 --skip-bigscape --skip-mibig-blast

# Alias:
funsuite consolidate results/NC_007194.1
```

Consolidated outputs are written to `results/<sample>/consolidated/`. A gene takes only its identity from the input file: its locus tag, the `gene` / `product` labels, coordinates, strand, gene model and translation. The functional notes an annotator wrote into the input (InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS, CAZy, `db_xref`) are not read and reach no output: the JSON gene has no field for them, the GFF3 writes none, and the GenBank files keep only the identity qualifiers of the input's `gene`, `mRNA` and `CDS` features ([data dictionary §3 and §12](data_dictionary.md)). Functional annotation is BGC Annotate's.
- `fungi_bgc_consolidated.json`: Validated Pydantic JSON schema containing complete consensus super-BGCs, assigned BiG-SCAPE GCF family (`gcf_id`, written only for a run of two or more genomes) or, for one genome, the MIBiG 4.0 entries in the BiG-SCAPE family of the BGC (`reference_family`), top MIBiG hit (`mibig_top_hit`, a MIBiG accession only: FunSuite-scored or carried through from antiSMASH's KnownClusterBlast), FunBGCeX's own "Similar BGC" (`funbgcs_similar_bgc`, an entry of the FunBGCs database, not a MIBiG hit), raw tool evidence provenance, gene features, and mobilome context. Provenance-bearing records carry an optional `method` label (`upstream:<tool>@<version>`, `funsuite-heuristic:<name>` or `not_computed`; see [docs/data_dictionary.md §0](data_dictionary.md#0-provenance-the-method-field)).
- `fungi_bgc_consolidated.tsv`: High-level summary table with consensus classes, evidence tiers (`consensus_tier`: `multi_evidence`, `single_evidence` or `anchor_only`, read from the detector types of the genes of the BGC's core  part d, with `tier_types` and `tier_rule_version` after the core columns; a report from before holds the tool-count words `High`, `Medium`, `Low`), assigned GCF family (`gcf_id`: empty for one genome, whose BGCs have a `reference_family` in the JSON only), the top MIBiG hit as `accession: compound` (the `top_mibig_hit` column carries no percentage; read the JSON for the score), FunBGCeX's FunBGCs entry as `accession: metabolite` (`funbgcs_similar_bgc`), tools present, core genes and the CASSIS-refined bounds (17 columns, then five for the nearest candidate captain: `nearest_captain`, `captain_distance_bp`, `captain_side`, `captain_strand_relation` and `captain_first_gene`, empty for a BGC with no captain within `--captain-max-distance-bp`, 1000 bp by default; the three constant Starship element columns were removed, so a reader that takes columns by position shifts the later ones left by three, but the captain columns come last and move nothing). A `mibig_known_cluster` column follows the core extent's columns when some top hit records a status (`curated_match`: the hit in `top_mibig_hit` may name the BGC; `weak_similarity`: it is kept as evidence only and names nothing), and the GFF3 and GenBank exports carry the same word beside `mibig_hit`.
- `fungi_bgc_consolidated.gff3`: Standardized browser-ready annotation track containing `gcf_id`, MIBiG (`mibig_hit`) and FunBGCs (`funbgcs_similar_bgc`) attributes and, for a BGC with a nearest candidate captain, the `nearest_captain`, `captain_distance_bp`, `captain_side`, `captain_strand_relation` and `captain_first_gene` attributes. A gene whose strand the report does not record (`strand` `0`: a CDS with parts on both strands, a GFF3 `.` or `?`) has `.` in column 7, never `+`.
- `fungi_bgc_consolidated.gbk`: Whole-assembly GenBank file enriched with all consolidated BGC annotations including `/gcf_id`, `/mibig_hit` and `/funbgcs_similar_bgc` qualifiers and, for a BGC with a nearest candidate captain, `/nearest_captain`, `/captain_distance_bp`, `/captain_side`, `/captain_strand_relation` and `/captain_first_gene`.
- `<sample>_mibig_blast.tsv` / `.json`: the MIBiG search behind the consolidated hits (absent with `--skip-mibig-blast`). The JSON records the search (`search`: E-value, KnownClusterBlast directory, version and SHA-256 of `proteins.dmnd` / `clusters.txt`, number and SHA-256 of the query proteins, `only`: the directories they were read from, when `funsuite mibig-blast --only` was given (provenance, not part of the reuse key), and `diagnostics`: the BGCs skipped and searched, the proteins queried and dropped, the DIAMOND rows and what each filter removed, so "no hit" can be told from "nothing was queried" and "everything was filtered") and `reused_from`, the `mibig_blast/` summary it was read from (`null` when consolidation searched itself).
- `clusters/`: Sliced regional GenBank files for each consolidated BGC cluster (`<sample>_BGC001.gbk`, etc.), the CoreFinder input, written when CoreFinder runs inside the consolidation. Each file's DEFINITION names its BGC, scaffold and span (Chemical Classification accepts it as that BGC's region only when they match), and an export removes the `*.gbk` files an earlier one left in `clusters/` and `clusters_excluded/`, so both hold exactly the last run's files. Every CDS carries a `/translation` that was declared by the assembly annotation or derived from the scaffold sequence (exons in transcript order, `/codon_start` applied); translations are never invented. CDS without a derivable translation are removed from the file and listed in its `COMMENT`; BGCs whose scaffold has no sequence, or no translatable CDS, go to `clusters_excluded/` (all-`N` placeholder marked `/note="synthetic placeholder: …"`, CDS `/pseudo`) and are not fed to CoreFinder or BiG-SCAPE.

## BGC Mining Data Flow Architecture

```mermaid
flowchart TD
    subgraph INPUTS["Genomic Inputs (data/raw/ & data/genomes/)"]
        FASTA["Assembly FASTA"]
        GFF["Genome GFF3"]
        GBK["Assembly GenBank"]
    end

    subgraph ENSEMBLE["BGC Mining Tool Ensemble"]
        AS["antiSMASH 8.0 (Profile HMMs)"]
        FBGM["f-BGM (Deep Learning)"]
        STARFISH["starfish (candidate captains, one genome; a distance and an orientation, no Starship call)"]
        FUNBGCEX["FunBGCeX (Curated DB)"]
        SMIPS["SMIPS (upstream smips.pl on InterProScan output)"]
        CASSIS["CASSIS (upstream cassis.pl per anchor gene)"]
        ICSBGC["icsbgc (PF05141 anchor scan only)"]
    end

    subgraph PRE_ENRICH["Pre-Consolidation Enrichment"]
        MIBIG["MIBiG DIAMOND search (KnownClusterBlast scoring)"]
        BIGSCAPE["BiG-SCAPE 2 (GCF Clustering)"]
    end

    subgraph CONSOLIDATOR["FunSuite Consensus Merger (consolidator.py, merger.py)"]
        SWEEP["Sweeping Window O(N log N)"]
        SPAN["Boundary Calculation (min start, max end)"]
        TIER["Evidence tier (detector types of the core genes)"]
        MOBILOME["Nearest starfish captain (heuristic distance, no Starship link)"]
    end

    subgraph POST_ENRICH["Post-Consolidation Deep Learning"]
        COREFINDER["CoreFinder (ESM-2 + RoBERTa Classifier)"]
    end

    subgraph OUTPUTS["Consolidated Database (results/<sample>/consolidated/)"]
        JSON_DB["fungi_bgc_consolidated.json"]
        GBK_DB["fungi_bgc_consolidated.gbk"]
        TSV_DB["fungi_bgc_consolidated.tsv"]
        GFF_DB["fungi_bgc_consolidated.gff3"]
    end

    subgraph FRONTEND["Interactive Visualizer Studio (FunSuite-BGC-NP)"]
        VIEW["GenomicTrackCanvas (60fps Pan/Zoom)"]
        GRAPH["GCF Family Network Graph"]
        EXPORT["Publication Figures (Lossless SVG / 300+ DPI PNG)"]
    end

    INPUTS --> ENSEMBLE
    ENSEMBLE --> PRE_ENRICH
    PRE_ENRICH --> CONSOLIDATOR
    CONSOLIDATOR --> POST_ENRICH
    POST_ENRICH --> OUTPUTS
    OUTPUTS --> FRONTEND
```

## Running the Consolidation Alone

`funsuite consolidate` (alias of `funsuite mine-consolidate`) runs the consensus merge over the tool outputs already in a sample results directory (the former `scripts/run_step1_etl.py` was removed):

The sample directory must exist, here and on `funsuite bigscape` and `funsuite mibig-blast`: a path that is not there (a mistyped sample name) or is a file stops the command with exit 2 and one line, `funsuite: error: Input path does not exist: <path>` or `Input path is not a directory: <path>`, before the pre-flight, the run log and any work, so it makes nothing (no `logs/`, no `<sample>/consolidated/`). Before, `consolidate` made `<sample>/consolidated/`, reported "Consolidated 0 BGC(s) across 0 tool(s)." and exited 0, and the other two failed with a traceback after their pre-flight.

```bash
# Run BGC Mining consensus merging directly
funsuite consolidate results/NC_007194.1

# With custom overlap thresholds, without the BiG-SCAPE and MIBiG enrichment
funsuite consolidate results/NC_007194.1 --min-overlap-bp 1 --min-overlap-fraction 0.1 --skip-bigscape --skip-mibig-blast

# How far a starfish candidate captain may lie from a BGC to be reported as its nearest captain, in bp
# (default 1000, inclusive; consolidation.captain_max_distance_bp in config/config.yaml; also on `funsuite bgc-mining`).
# A BGC with none within it has no nearest captain; the report records the value as
# metadata.captain_max_distance_bp. A value larger than the contig reports the nearest captain at any distance.
funsuite consolidate results/NC_007199.1 --only starfish,icsbgc --skip-bigscape --skip-mibig-blast --captain-max-distance-bp 60000

# Record every gene of a genome that no BGC lists (genes_outside_bgcs and metadata.every_gene; off by default; also on `funsuite bgc-mining`;
# consolidation.every_gene in config/config.yaml; refused with --from-gene-prediction), so that BGC Annotate annotates every gene of the genome,
# 10,000 to 14,000 of them (hours to days: give `funsuite bgc-annotate --timeout-min` more than 1440). It changes no BGC and nothing else of the report.
funsuite consolidate results/NC_007199.1 --assembly data/genomes/NC_007199.1 --skip-bigscape --every-gene

# BiG-SCAPE cutoff/classify and MIBiG E-value of the searches inside consolidation (the `bigscape:` and
# `mibig_blast:` values of config/config.yaml; defaults 0.3, category and 1e-5); metadata.bigscape.cutoff
# records the cutoff that ran
funsuite consolidate results/NC_007194.1 --bigscape-cutoff 0.7 --bigscape-classify category --mibig-evalue 1e-10

# The MIBiG summary of consolidation goes to consolidated/<sample>_mibig_blast.tsv/.json. After
# `funsuite mibig-blast` (or the mibig_blast rule) with the same database and E-value, consolidation
# reuses results/<sample>/mibig_blast/<sample>_mibig_blast.json instead of searching again, and never
# writes there. --mibig-dir names the KnownClusterBlast database (mibig_blast.database_dir).
funsuite mibig-blast results/NC_007194.1 --mibig-dir third_party/antismash/databases
funsuite consolidate results/NC_007194.1 --mibig-dir third_party/antismash/databases --skip-bigscape
# With --only on both (what the mibig_blast and bgc_consolidation rules do with the directories they declare) the two
# searches are the same, so consolidation reuses the summary although a leftover tool directory is on disk
funsuite mibig-blast results/NC_007194.1 --only antismash,funbgcex --mibig-dir third_party/antismash/databases
funsuite consolidate results/NC_007194.1 --only antismash,funbgcex,mibig_blast --mibig-dir third_party/antismash/databases --skip-bigscape

# By default every tool directory under the sample is read (antismash/, funbgcex/, a leftover icsbgc/ ...).
# --only names the ones to read, as the bgc_consolidation rule does with the directories it declares;
# a missing directory is an error and the names are recorded as metadata.only of the report
funsuite consolidate results/NC_007194.1 --only antismash,funbgcex
```

Every tool threshold has one default, `TOOL_DEFAULTS` in `src/funsuite_bgc_np/defaults.py`: the `funsuite` flags and the package's own function defaults (what a web job runs with) read it, `config/config.yaml` states the same values, and the Snakemake adapters and rules pass a flag only when its key is set (see [`config/README.md`](../config/README.md)).

**The web app sets no threshold.** The launcher offers none of them, so a web job runs the documented defaults above. Each job says which it used: its job log lists them (the `[parameters]` lines, after the pre-flight), and the dataset BGC Mining writes carries them as `metadata.parameters` of `results/<sample>/consolidated/fungi_bgc_consolidated.json` (the tool sections are copies of `TOOL_DEFAULTS`, with the CASSIS, icsBGC, MIBiG, BiG-SCAPE seed, consensus-tier, Chemical Classification and Bioactivity & Properties settings the steps read, and the tool `method` labels the report already holds; [`docs/data_dictionary.md` §1.C](data_dictionary.md)). A report from `funsuite bgc-mining` or Snakemake has no such key: its thresholds are its command line and `config/config.yaml`. To use another value, run the CLI and open the results in the web app:

```bash
funsuite bgc-mining data/genomes/NC_007194.1 --tools antismash,funbgcex --bigscape-cutoff 0.5 --mibig-evalue 1e-10 --output-dir results
funsuite view results --host 127.0.0.1 --port 8080 --no-browser
```


## Step 2 — BGC Annotate (`funsuite bgc-annotate`)

BGC Annotate annotates the genes of every consolidated BGC, and no others (`docs/bgc_annotate.md` §1). It reads the BGC Mining report (`consolidated/fungi_bgc_consolidated.json`) for the scope and the GenBank written beside it (`fungi_bgc_consolidated.gbk`) for the genes' translations (the input's `/translation`, else the one `consolidation.genome_io` derives), gives each protein its sequence key (sha256 of the normalized translation) and runs every annotator once per distinct key: a protein that two locus tags carry (a duplicated gene, a gene two BGCs share) is searched once and reported at each tag. Each annotator's proteins go in chunks, run one after the other with every CPU, or side by side for a tool that uses one CPU; a chunk that succeeds is cached whole under `bgc_annotate/cache/<annotator>/` (with its "no hit" proteins recorded as searched) beside a `manifest.json` of the tool's version, the databases and the parameters, so a re-run with nothing changed runs no tool, a new version, database or parameter runs every protein again, and a chunk that failed leaves nothing and is the only one a re-run searches again. The report `bgc_annotate/bgc_annotate.json` (`BgcAnnotateReport`, data dictionary §8) records each annotator's tool run; the evidence tables are `bgc_annotate/evidence/<annotator>.tsv` (and `.bgc.tsv`).

**Built annotators: `antismash_harvest`, `interproscan_ingest`, `context_ingest`, `reference_homology`, `eggnog_mapper`, `kofamscan`, `dbcan`, `merops`, `tcdb`, `localization`, `transcription_factors`, `catalytic_integrity`, `p450`, `ec_predictor_hitec` (HIT-EC 2.0.0, the ML voter of the EC consensus; `--no-hitec` turns it off), `contp` (ConTP 1.0.0, a non-commercial licence: the nearest TC prototype and the substrates of each protein, a vote of the role transport and never a level; `--no-contp` turns it off), `phibase` (a virulence phenotype from PHI-base 4.19, never a function; `docs/bgc_annotate.md` §32.9), `virulence_families` (the curated effector- and virulence-associated families a protein carries, read from the InterProScan and MEROPS rows of the same run; §32.7), `effector_predict` (EffectorP 3.0 on every protein, only under `--host-context plant` or `both`, an `effector_prediction` row at E4 at most and never a role; §32.12), `funvfpred` (FunVFPred on every protein, only under `--host-context animal` or `both`, a `virulence_prediction` row at E5 until locally calibrated and never a role; §32.15), `host_localization` (LOCALIZER, only under `--host-context plant` or `both`, and only on the proteins SignalP 6 or TargetP 2.0 recorded a signal peptide for, cut at that site: where the protein would go **inside a plant cell**, a `host_localization_prediction` row at E4 that no policy reads and that is never a role; it is not the fungal cell's localization, §32.16), `self_resistance` (the two-allele duplicated-core-gene test on the whole proteome with the BUSCO odb12.2 marker profiles; §33.7) and `curated_match` (what a BGC's match to a curated reference, an entry of MIBiG 5.0rc1 or of FunBGCs, may claim, S1 to S4; runs no tool; §31)**, the default list, **and the opt-in `cupp`** (`tools.bgc_annotate: ["antismash_harvest", "interproscan_ingest", "context_ingest", "reference_homology", "eggnog_mapper", "kofamscan", "dbcan", "merops", "tcdb", "localization", "transcription_factors", "catalytic_integrity", "p450", "ec_predictor_hitec"]`). **Reconciliation** (`docs/bgc_annotate.md` §6 and §23) then runs on every run, never listed: from the rows of the annotators that finished it gives every gene one role, one evidence level (E1-E5), its integrity, flags, conflicts and a template summary, and every BGC its counts per role and level, its tailoring profile, TF and TC families and integrity and unknown fractions; **a gene's `ec` holds only the EC numbers at least two independent method families support** (policy P17: orthology, a characterised Swiss-Prot Fungi reference, HIT-EC and the CUPP / dbCAN-sub family classifiers, each voting once; an EC one family alone proposes stays a vote in `ec_votes`, and a class-inconsistent, degraded-domain or ENZYME-deleted EC is rejected with its reason; the gene table has `ec` and `ec_support`, the GFF3 and GenBank `fs_ec` and `fs_ec_support`), written in `bgc_annotate.json` and merged into the dataset the web reads. Its rules are data (`src/funsuite_bgc_np/resources/annotation_policies.yaml`, `annotation_class_map.yaml`, `primary_metabolism_kos.yaml`); P4's primary-metabolism KO list holds the 2,900 KEGG orthologs of 49 named KEGG primary-metabolism maps (KEGG Release 120.0), written once by the maintainer script `resources/build_primary_metabolism_kos.py`, which records the maps, the release and every query; nothing queries KEGG at setup or at run time, and the KEGG content of the committed list stays under KEGG's terms (`NOTICE`). P4 moves a role only for a KO that a KofamScan row of the same protein supports, and an eggNOG-mapper KO that `resources/kegg/ko_specificity.tsv` flags as pathway- or compound-specific (R1-R4, written once by `resources/kegg/build_ko_specificity.py` through KEGG's REST API, `curation_status: reviewed`, its KEGG content under KEGG's terms too) and that no KofamScan row supports informs no level (`docs/bgc_annotate.md` §27.9). `antismash_harvest` runs no tool: it reads the antiSMASH JSON BGC Mining wrote (`results/<sample>/antismash/<genome>.json`, the `full` profile run) and turns every module output into evidence rows, as `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` maps them (`docs/bgc_annotate.md` §11): gene rows for the genes of the consolidated BGCs (rule-profile hits and core-gene calls, NRPS/PKS domains, motifs, modules and antiSMASH's per-domain predictions, terpene domains, smCOG, Resfams (each hit also as a `bacterial_amr_model_hit` row at E5, `matches bacterial AMR profile <name>`, which informs no level and sets no role; `docs/bgc_annotate.md` §9.2), MITE, halogenase hits, Pfam (both hmmer runs, merged), TIGRFAM, Pfam2GO, active-site checks, the gene kind, RRE, RiPP precursors, TTA codons) and BGC rows for the consolidated BGCs that hold an antiSMASH region (KnownClusterBlast, ClusterCompare and ClusterBlast rankings, the NRPS/PKS, terpene and T2PKS product predictions and the motif facts of each CASSIS prediction). Levels follow spec §5: domain-level calls E3, antiSMASH's bacterial-trained predictions E4, TTA codons E5 and never a role (P15). antiSMASH's TFBS hits are read and not ingested (every one of the 50 PWMs of antiSMASH 8.0.4's TFBS finder is a bacterial regulator's): the summary counts them (209 on NC_007199.1) and no row is written; the feature type `antismash_tfbs` is retired in vocabulary 1.3.0, kept so a report written before still loads. What the map does not know is kept as `antismash_other` rows with a snippet and a warning, and the report's `metadata.annotator_summaries.antismash_harvest` says what became of every key of the JSON. It needs antiSMASH in BGC Mining: Snakemake refuses `antismash_harvest` without `antismash` in `tools.bgc_mining` when it parses the config, a web job without antiSMASH does not run it, and a CLI run on such a tree records it as failed, saying why. `interproscan_ingest` runs InterProScan 6 itself, **on the proteins of the consolidated BGCs only** (the BGCs of every BGC Mining tool): every member the install holds, the deep-learning ones included (DeepTMHMM2, TMbed, SignalP 6 when your licensed copy is installed), GO terms and pathways, offline, in chunks of at most 1,000 proteins through the runner's cache (a re-run with nothing changed starts no InterProScan task), then the upstream `smips.pl` on the rows of its five members of each chunk's run. It assembles the run of the scope in `bgc_annotate/interproscan/` (InterProScan's own JSON and TSV, the proteins sent and the record, data dictionary §0d), which `localization`, `transcription_factors` and `catalytic_integrity` read in the same step run, and writes gene rows, each protein tied to its result by its sequence key (`docs/bgc_annotate.md` §12): one `domain` row per location of every member match (the member and its release, the InterPro entry, scores, the model coverage, fragments, sites, InterProScan's representative flag; E3 for a domain or family model, E5 for COILS, MobiDB-lite and AntiFam, E4 for an ML-based domain predictor), one `domain_architecture` per protein (the ordered non-overlapping Pfam and NCBIfam matches, a FunSuite rule), the `go_term` rows (InterPro2GO, and PANTHER's own terms when TreeGrafter assigned a subfamily) and `pathway` rows (MetaCyc, and the Reactome events of fungal species, read from the event's stable id; the other species' copies InterPro lists are counted in the summary, not written), and SMIPS's anchor type as a `miner_core_call` row. The localization members (SignalP 6, DeepTMHMM2, TMbed, Phobius) give no row here: they are the localization annotator's, counted per member in `metadata.annotator_summaries.interproscan_ingest`, which also says which members the run had and why the others did not run. A gene of the consolidated BGCs that InterProScan gave no result for fails the annotator, naming it (the next run searches it again), and the step exits with an error. It needs no BGC Mining tool: every run and web job runs it, and its pre-flight verifies the InterProScan install with every member's data and image, the container engine (which must answer), Nextflow and `smips.pl` before any work. `context_ingest` runs no tool and reads one file, the consolidated report, never a tool's own output again (`docs/bgc_annotate.md` §13): CoreFinder's label of each gene (`corefinder_gene_role`, ML, E4; both ways the report records it, from the `corefinder_annotation` rule's run and from consolidation's `--run-corefinder`) and its product class, the per-gene core calls of f-BGM (E4) and icsbgc (E3) as `miner_core_call` rows (antiSMASH's and SMIPS's are the other two annotators'), each BiG-SCAPE family of the BGC's tool predictions with the other BGCs of the family and their below-cutoff edges, the BGC's top MIBiG hit and FunBGCeX's "Similar BGC" (names only), and, captain-only, a `starship_captain` row for a starfish candidate captain that is a gene of a BGC and a `captain_proximity` row from `nearest_captain` (read, never recomputed; E5, never a role). Every row keeps the `method` its BGC Mining source recorded (a value without one gives no row and a warning). It needs no BGC Mining tool: every run and web job runs it, and `metadata.annotator_summaries.context_ingest` says, per source, what the report records (ingested, not run, skipped with its reason, failed). `localization` says where a protein goes, never what it does (`docs/bgc_annotate.md` §14; its rows are hints, never a role): `signal_peptide` and `tm_topology` rows from the localization members of `interproscan_ingest`'s run of the BGC proteins (SignalP 6 when your licensed copy is installed, DeepTMHMM2, Phobius when installed; read, never run again; E3), `peroxisomal_signal` rows from FunSuite's PTS1 (`[SAC][KRH][LM]` at the C terminus) and PTS2 (`[RK][LVI].{5}[HQ][LAF]` in the first 30 residues) rules (`funsuite-heuristic:pts1` / `pts2`, E4), and, when your licensed DeepLoc 2.1 copy is installed (`funsuite setup --tools deeploc2 --licensed-package deeploc2=<dir>`), `subcellular_location` rows from DeepLoc 2.1's Fast model run on the BGC genes (one per localization and membrane type it called, with its probability and the sorting signals; E4, and E5 for a plastid call, which does not apply to a fungus). The report records one tool run per tool (`SignalP`, `DeepTMHMM2`, `Phobius`, `funsuite`, `DeepLoc`): a tool that did not run (a licensed tool you did not choose at setup: "not chosen at setup", which the pre-flight also prints) is `not_requested` with the reason, and no row is made up. TMbed, a member of the run that spec §4.1 does not name, is counted and gives no row. DeepLoc runs once per chunk of 500 proteins (one driver process, ESM-1b about 7 GB of memory) and is cached like every annotator. It reads `interproscan_ingest`'s run, so a list that names it names `interproscan_ingest` too (`funsuite bgc-annotate --annotators` and the Snakemake parse refuse it otherwise). `transcription_factors` (`docs/bgc_annotate.md` §15) compares the domain matches of the same InterProScan run with the project's transcription-factor list (`src/funsuite_bgc_np/resources/tf/tf_domains.tsv`: 79 InterPro entries of Shelest 2017's Table 1 and IPR012340, the maintainers' own addition (source `PI`), and 109 Pfam families of MycoCosm, roles `dbd`, `coregulator`, `conditional` confirmed, every validation issue against InterPro 110.0 in `docs/tf_list_validation.md`): one `tf_dbd_family` row per family of the list a protein matches (a Pfam family integrated in a listed InterPro entry is one row naming both; E3 for `dbd`, E4 otherwise), one `tf_candidate` row (`tf` with a `dbd` family that counts: a `te_confusable` one does not when the protein also has a transposable-element family of `te_domains.tsv`; else `tf_coregulator`, else `conditional_only`), one `tf_subtype` row for a Zn(2)Cys(6) protein (cysteine spacing, fungal-specific domain PF04082/PF11951, N- or C-terminal domain, coiled coils), all FunSuite rules, and `tf_known_ortholog` rows from DIAMOND against the known regulators `funsuite setup --tools tf_known_regulators` installs (identity >= 0.40, query and target coverage >= 0.60, E3, never E2). It also writes the counts of every list entry among the BGC genes, in the layout of the project's workbook (`bgc_annotate/tables/transcription_factors.family_counts.bgc_genes.tsv`: the BGC-gene counts are enough and no genome-wide domain source is added; the second table of earlier versions, `...family_counts.interproscan_run.tsv`, was byte for byte the first and is gone, and a results tree written by an older version loses the file on its next BGC Annotate run). Its `tf_candidate` row says what the call rests on (`tf_basis`, `dbd_detected`) and reconciliation raises four review flags that change no role, level or class: `tf_without_dbd_check_gene_model` (the call rests on the fungal-specific TF domain PF04082 or PF11951 alone, which is not DNA-binding), `possible_split_tf` (the adjacent same-strand gene of the BGC holds a Zn(2)Cys(6) domain and no such domain), `dbd_motif_noncanonical` (a Zn(2)Cys(6)-only call whose cysteine spacing is not canonical and whose PF00172 integrity is not competent) and `possible_fused_gene_model` (two enzyme or transport classes on domains that do not overlap, cited natural fusions excluded); a switch `tf_superfamily_only_counts_as_dbd` (`TOOL_DEFAULTS["bgc_annotate"]`, True: a family of homologous superfamilies counts by itself) makes such a family count only beside another DNA-binding family when False. It reads `interproscan_ingest`'s run, as `localization` does. `catalytic_integrity` (`docs/bgc_annotate.md` §16) checks, on each Pfam domain of that run whose model a rule of `src/funsuite_bgc_np/resources/catalytic_rules.yaml` names, the residues the rule's sources make essential: the domain's stretch of the protein is aligned to the pinned Pfam 38.2 model with HMMER's own `hmmalign` (pyhmmer; the alignments are kept in `raw/catalytic_integrity/<chunk>/alignments.sto`), each site reads the residue on its match state, and the domain is labelled `truncated_model` (the alignment covers under 70 % of the part of the model the rule's references align to, or does not reach an essential site), `degraded` (an essential residue replaced or deleted: an essential residue is missing, not a call that the protein is nonfunctional), `competent` or `not_assessed`. Rows: one `catalytic_site` per site found (expected and observed residue, state, HMMER's posterior probability, and the sites InterProScan's PIRSR, CDD and SFLD members annotate at the same residue) and one `integrity_status` per domain (`<Pfam accession>:<label>`), all `funsuite-heuristic`, E3. The 12 rules, their 43 cited reference proteins and what was left out are listed in the spec; every reference reads `competent` and, with any essential residue mutated, `degraded` (the tests). No rule covers an NRPS or PKS domain: antiSMASH's `--asf` checks those. It reads `interproscan_ingest`'s run and needs `funsuite setup --tools catalytic_integrity`. `reference_homology` (`docs/bgc_annotate.md` §17) searches every protein of the consolidated BGCs with DIAMOND (`--ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50`, 500 proteins a chunk, DIAMOND's own tables kept in `raw/reference_homology/<chunk>/`) against the four characterized-reference databases `funsuite setup --tools refhits` builds, MIBiG 5.0rc1 (a pre-release; its fungal entries), MITE 1.32, Swiss-Prot Fungi 2026_03 and FunBGCs: one `ref_hit` row per hit (`upstream:diamond@<version>`, the identity and both coverages DIAMOND's), whose qualifiers carry the reference's database, name, function, EC numbers, MIBiG accession and category, MITE reactions, `taxon_is_fungal` and `experimental` (MIBiG: a gene function recorded with evidence; MITE: an evidence code other than inference; Swiss-Prot: a FUNCTION or EC with `ECO:0000269`; FunBGCs: never). A hit to an experimental reference at identity >= 0.50 with both coverages >= 0.80 is hinted `E1`, an E1 candidate that reconciliation and integrity must confirm; another hit at identity >= 0.30 `E3`, below it `E4` (`TOOL_DEFAULTS["bgc_annotate"]`, calibrated). On Af293 chromosome 6 (177 BGC proteins) it wrote 4,185 rows on 118 genes, 45 genes with an E1 candidate (the gliotoxin, fumisoquin, fumiquinazoline and pyripyropene clusters among them), in 11 s at 0.5 GB. `kofamscan` (`docs/bgc_annotate.md` §27) runs KofamScan 1.3.0 (`exec_annotation -f detail-tsv`: HMMER's `hmmsearch` of each of the 27,930 profiles of the KOfam release 2026-09-01 on the proteins, through GNU parallel) on every protein of the consolidated BGCs, 2,000 a chunk with every CPU, KofamScan's table kept in `raw/kofamscan/<chunk>/`: the second source of KEGG orthologs after eggNOG-mapper, with each profile's **own score threshold**. A hit that reaches its KO's threshold is a `kegg_ko` row (`upstream:kofamscan@1.3.0`, E3, like eggNOG's; `score`, `threshold`, `score_ratio`, the KO's definition and the EC numbers of that definition) and every other hit a `kegg_ko_candidate` row (E4; it informs no level and no policy, and is the support the KO corroboration reads). On *A. fumigatus* Af293 (the 1,065 BGC proteins of `GCF_000002655.1`) it wrote 59,977 rows on 945 of 1,066 genes in 465 s at 4 CPUs: 389 `kegg_ko` rows on 369 genes (326 distinct KOs) and 59,588 candidates (86 % of the rows are under half of their threshold); against eggNOG-mapper's KOs, per protein, 292 identical, 29 overlapping, 15 in conflict, 33 KofamScan-only, 199 eggNOG-only and 497 with neither. **The KOfam files are KEGG data (Kanehisa Laboratories): commercial users must obtain authorization from KEGG** (`NOTICE`; `funsuite setup` says so before it downloads). `dbcan` (`docs/bgc_annotate.md` §19) runs run_dbcan 5.2.9 (`CAZyme_annotation --mode protein`, its three methods: DIAMOND against the CAZy sequences, the dbCAN HMMs and the dbCAN-sub HMMs) on every protein of the consolidated BGCs, 2,000 a chunk, run_dbcan's own tables kept in `raw/dbcan/<chunk>/`: one `cazy_family` row (`upstream:run_dbcan@5.2.9`, E3) per CAZy family that at least two of the three methods name on the protein (dbCAN's own recommendation of two tools, applied per family; `TOOL_DEFAULTS["dbcan"]["min_methods_agree"]`), its position and E-value those of the family's best dbCAN HMM domain, and one `cazy_subfamily` row per dbCAN-sub domain of such a family with its substrates, EC numbers and composition; AA1, AA3, AA4 and AA7 rows carry `sm_overlap` (P8). On Af293 chromosome 6 it wrote 25 rows on 12 genes in 35 s at 4.1 GB (DIAMOND); 43 family names that DIAMOND alone gave were left out, among them GH45 on the fumiquinazoline NRPS FmqA and GT1 on the gliotoxin NRPS GliP, transfers from long multidomain database entries. `cupp` (`docs/bgc_annotate.md` §24) is **opt-in** (off unless asked for: `funsuite bgc-annotate --cupp`, `bgc_annotate.cupp.enabled: true`, a web job's `cupp` option, or named in `--annotators`; a run that leaves it off records it `not_requested`): it runs CUPP 4.0.0, the authors' prebuilt `cupp` of the CUPP 2023 release with its 2023.1 library (Barrett and Lange 2019: conserved unique peptide patterns of each CAZy family, clustered into CUPP groups that carry their members' subfamilies and EC numbers), on every protein of the consolidated BGCs, 10,000 a chunk with every CPU (the library is loaded once per process: about 40 s and 11 GB of memory), CUPP's own table kept in `raw/cupp/<chunk>/`: one `cupp_group` row (`upstream:cupp@4.0.0`, E3: a family from a specialized classifier without a verified catalytic site, as dbCAN's) per annotation CUPP marks significant, its `feature_id` the CUPP group (`GH16:21.3`) and its qualifiers the CAZy family, the CUPP branch and the best and full EC numbers and subfamilies as CUPP writes them; an annotation it marks `!` (its score under `--cuppconfidence`) gives no row and is counted. The class map names no `cupp_group` feature: CUPP's family is one vote of the CAZy consensus of reconciliation (a family at least two of dbCAN, CUPP and eggNOG-mapper name gives its CAZy class; dbCAN alone still does), so a gene CUPP alone annotates is `unknown_conserved` at E3. On Af293 chromosome 6 it wrote 11 rows on 11 of 177 genes in 23 s (7 annotations marked `!` left out); against `dbcan` in the same run, 10 genes have the same families, CUPP alone gives GT31 to AFUA_6G00520 (dbCAN's dbCAN-sub GT31 and DIAMOND GT0 disagree, so dbCAN keeps no row), and dbCAN alone gives CBM50 (AFUA_6G09790) and AA7 (AFUA_6G14050, which CUPP marks `!`); no gene's role or level changed, with or without the consensus (AFUA_6G00520 stays `unknown_conserved`: eggNOG-mapper names no CAZy family for it). `merops` (`docs/bgc_annotate.md` §20) searches every protein of the consolidated BGCs with DIAMOND (`--sensitive --evalue 1e-5 --max-target-seqs 5 --max-hsps 1`, 500 proteins a chunk, DIAMOND's table kept in `raw/merops/<chunk>/`) against the 5,098 peptidase and inhibitor units of MEROPS 12.5 `funsuite setup --tools merops` builds: one `peptidase_family` row per protein with a hit, from its best hit (`upstream:diamond@<version>`, E3: a MEROPS family without a verified catalytic site; E4 when the best hit is a MEROPS **non-peptidase homologue**, an identifier with a nine as the first digit after the dot such as `S33.971` or `S09.979`: the row is labelled "S09 non-peptidase homologue", its `non_peptidase_homologue` qualifier is `true` and reconciliation gives it no peptidase class and no E2), its `feature_id` the MEROPS family (`S09`) and its qualifiers the unit hit (MERNUM, MEROPS identifier, name, organism, unit ranges), the family's clan, subclan and name as MEROPS's family table records them, the catalytic type the family's letter names, whether the unit is an inhibitor's or a non-peptidase homologue, the second-best target and every family among the targets. On Af293 chromosome 6 it wrote 5 rows on 5 of 177 genes in under 1 s (M19 on the gliotoxin dipeptidase GliJ at 97.4 % identity to MEROPS's own GliJ, M20, M03, S10 and a weak S09 match covering 7 % of an alpha/beta-hydrolase); on the whole Af293 proteome, 302 of 9,823 proteins in 1.1 s. `tcdb` (`docs/bgc_annotate.md` §21) searches every protein of the consolidated BGCs with DIAMOND (`--more-sensitive --evalue 1e-5 --max-target-seqs 10 --max-hsps 1`, 500 proteins a chunk, DIAMOND's table kept in `raw/tcdb/<chunk>/`) against the 24,279 proteins of TCDB `funsuite setup --tools tcdb` builds from its downloads of 2026-11-04 (TCDB has no numbered release): a protein's best hit transfers its TC family (`transporter_tc`, `2.A.1`, at identity >= 0.25 and query coverage >= 0.60), its subfamily (`transporter_tc`, `2.A.1.2`, at identity >= 0.40 and query and target coverage >= 0.70), both level E3, and the substrates TCDB gives its system (`transporter_substrate`, one row per ChEBI id, at identity >= 0.60 and both coverages >= 0.80), level E4 (`upstream:diamond@<version>`; thresholds in `TOOL_DEFAULTS["bgc_annotate"]`, calibrated); every row names the class, subclass and family with TCDB's own names, the hit and the second-best target. On Af293 chromosome 6 it wrote 26 rows on 19 of 177 genes in 1.7 s: MFS `2.A.1` on six genes, among them the gliotoxin efflux pump GliA at subfamily `2.A.1.3` (DHA2, 47.2 %), ABC-B `3.A.1.201` on an Mdr1 homologue, a P-type ATPase, an aquaporin with water as its one substrate row, and, on six proteins with no transmembrane helix (two SDR oxidoreductases, a GRASP, an FKBP, an acyl-CoA ligase and a P450 matching a TCDB fusion entry), families TCDB counts as transport-related, which reconciliation weighs with the topology (P7, at the TC family level: a TCDB family counts as transport only with a membrane segment, so the GRASP of `9.A.48` is no longer a transporter and the SDRs, the ligase and the P450 keep their enzyme class with a P7 conflict); on the whole Af293 proteome, 1,543 of 9,823 proteins with a family in 3.1 s. `p450` (`docs/bgc_annotate.md` §22) reads the same InterProScan run and, when they ran in the same step run, the rows of `reference_homology`, `eggnog_mapper`, `localization` and `catalytic_integrity`: for each P450 (Pfam PF00067 or IPR001128) its PANTHER family (`cyp_clade`; the subfamily when InterProScan's TreeGrafter assigns one: the release's own script assigns none, and  setup installs upstream's fixed script), its project groups at 40 % and 55 % identity by MMseqs2 (`cyp_project_group`, ids kept stable in `bgc_annotate/cache/p450/project_groups.json`, level E5), its housekeeping class (CYP51 or CYP61, from eggNOG's KEGG ortholog or a characterized Swiss-Prot reference at 0.70 identity; `bgc_self_resistance` or `undetermined` when a cluster's self-resistance CYP51 is as close) or the characterized secondary-metabolite cluster a reference names (`cyp_housekeeping`), and P450-reductase fusions (`cyp_fusion`), with one line per P450 in `tables/p450.candidates.tsv`; it names no CYP and claims no reaction. On Af293 chromosome 6 it found 6 P450s (GliC, GliF, Pyr3, Pyr9 and two others), 6 PANTHER families, 6 singleton groups at both levels, no housekeeping class, 5 P450s of characterized clusters and no fusion, 23 rows, in 3.8 s of MMseqs2; on the gold set's controls eggNOG names cyp51A/cyp51B K05917 and erg5 K09831. A run with no annotator writes a valid report with status `no_annotator_run`. The step never writes the consolidated report (Chemical Structure reads it while BGC Annotate runs); the server's merge puts its summaries in the dataset once reconciliation exists.

**Exports and the reader (data dictionary §8.K).** Every run ends by writing the summaries into `bgc_annotate/exports/`, from the report alone (a role is never derived again): `fungi_bgc_annotated.tsv` (the consolidation's BGC table with each BGC's genes counted per role and per level and per level without those same-strain and same-species hits (`annotation_level_independent_E1`..`E5`), its integrity and unknown fractions, tailoring profile and TF and TC families after its columns), `fungi_bgc_annotated.gff3` (the consolidation's GFF3 with each gene's `protein_id`, `product`, `product_source`, `fs_role`, `fs_class`, `fs_subclass` (a CAZyme's catalytic family), `fs_cazy_families` (every CAZy family of the gene, the carbohydrate-binding modules too: `GH55,CBM50`), `fs_level`, `fs_level_independent` (the level without the hits to references of the same strain or species), `fs_integrity`, `fs_method` and its summary as `Note` on its `CDS` line), `fungi_bgc_annotated_genes.tsv` (one row per gene of each BGC, `sample_id`, `bgc_id`, `locus_tag` and `protein_id` first, then `gene_name`, `product`, `product_source`, `predicted_product`, `predicted_product_source`, and, among the summary's columns, `subclass` and `cazy_families`) and `clusters/<consolidated_id>.gbk` (one GenBank per BGC with the same qualifiers, a `/product` and a `/note` on each gene's CDS, matched by `/locus_tag`; clinker and BiG-SCAPE read them). **Product names (`docs/bgc_annotate.md` §29): a product the input annotated keeps its original product and gene name, byte for byte in every export; FunSuite names only the rest** (the naming policy P18, `docs/bgc_annotate.md` §6.2 and §29: a ranked ladder, ENZYME's accepted name of the consensus EC first, then a core-enzyme architecture, a confirmed Swiss-Prot Fungi reference, the family that gave the class, a KEGG ortholog both annotators give and an InterPro entry, each name cleaned by the International Protein Nomenclature Guidelines' rules; `predicted_product` is computed for every gene and becomes the `product` of an uninformative one, else `hypothetical protein`; its tables in `resources/naming/` are `curation_status: reviewed` (`decided` for the two lists of equivalent names); on Af293 745 of 1,066 genes get a predicted name and 78 of the 271 genes with no informative product; `python src/funsuite_bgc_np/resources/naming/evaluate_product_names.py results/<sample>` measures it): an input product is kept unless the whole of it is on `resources/naming/uninformative_products.yaml` (`hypothetical protein`, `uncharacterized protein` and six equivalents, all chosen by the maintainers, after whitespace, case and a trailing locus tag or protein id), a missing one included; the input `gene` and `product` stay identity labels and move no role, class or level (on Af293, 795 of 1,066 BGC genes keep their product, 271 do not). To see it: `funsuite bgc-annotate results/<sample>`, then `cut -f1-9 results/<sample>/bgc_annotate/exports/fungi_bgc_annotated_genes.tsv | head`. The consolidation's own `consolidated/` exports are never rewritten (Chemical Structure reads them while BGC Annotate runs) and write the same bytes as before; no whole-genome GenBank is exported (the GFF3 carries the summaries at genome coordinates). The steps after BGC Annotate read its summaries only through `funsuite_bgc_np.bgc_annotate.export.load_annotation_features(<sample dir>)`, which never waits and never guesses (`not_available` while there is no report, `no_summary`, `stale` for a report of another BGC Mining run); no step calls it yet (Chemical Structure must not, and Chemical Classification and Bioactivity & Properties have no DAG edge to BGC Annotate).

**Where BGC Annotate's results are in the outputs.** `consolidated/` stays as BGC Mining wrote it, because it is an input of Chemical Structure and BGC Annotate: no summary column is added to `fungi_bgc_consolidated.tsv`, `.gff3` or `.gbk`. **The annotated TSV, GFF3 and GenBank are the copies above, `bgc_annotate/exports/fungi_bgc_annotated.tsv`, `fungi_bgc_annotated.gff3`, `fungi_bgc_annotated_genes.tsv` and `clusters/<consolidated_id>.gbk`**, and they reach you in three places: this page and `docs/bgc_annotate.md` §2.1 name them; the web offers them as downloads (the BGC Annotate page lists each file with its size, the GenBank files and one ZIP of all of them, and a cluster's BGC Annotate tab offers its own GenBank; `GET /api/results/annotation-exports?sample=<name>` lists them and `&file=<name>` sends one as an attachment, an allow-listed name inside `bgc_annotate/exports/`, data dictionary §8.N); and the results ZIP (`GET /api/results/download`) archives the whole tree, exports included. **The JSON** with the summaries is `merged/fungi_bgc_merged.json`: BGC Mining's report with every step's results merged in, the dataset `GET /api/results` serves, on disk. A web job writes it at its end; for a CLI tree run `funsuite merge-reports results/<sample>` after the steps (it runs no tool, merges the reports it finds and skips a step that has not run, exit status 1 when a report exists and cannot be merged); the Snakemake rule `merged_dataset` writes it after the reports of the steps the run makes (`snakemake results/<sample>/merged/fungi_bgc_merged.json`, and it is a target of every sample). Rewriting `consolidated/fungi_bgc_consolidated.json` instead would make the next `snakemake` run plan BGC Annotate, Chemical Structure, Chemical Classification and Bioactivity & Properties again (a real dry run showed it); rewriting `merged/` plans nothing. The web shows the summaries on the BGC page's BGC Annotate tab, on the BGC Annotate page, and, in a few words per cluster, in the dashboard's BGC Annotate card and top hits, the BGC Explorer, the GCF network's details drawer and the Chemical Classification and Bioactivity & Properties tables. The BGC-level evidence rows (`context_rows`) are in none of these: they are `bgc_annotate/bgc_annotate.json` and `evidence/<annotator>.bgc.tsv`.

**In a web job** BGC Annotate starts as soon as BGC Mining ends, at the same time as Chemical Structure, as `funsuite bgc-annotate` with the server's own interpreter (the root environment) and the default annotators whose BGC Mining input the job has, named with `--annotators` (the launcher takes no annotator list; `antismash_harvest` when antiSMASH is among the job's BGC Mining tools, `interproscan_ingest` (InterProScan and SMIPS on the BGC proteins), `context_ingest`, `localization` and `transcription_factors` always), and each of the two is given the job's whole CPU allocation (`metadata.parameters.bgc_annotate` records the annotators, their `thresholds`, `runs_beside` and `cpus`). The opt-in `cupp` joins them when the job's `POST /api/pipeline/start` body carries the JSON boolean `"cupp": true` (recorded in `metadata.parameters.bgc_annotate.cupp`); the launcher's box for it is *Add CUPP groups for the CAZymes* (unticked by default). The JSON boolean `"eggnog_sensitive": true` (the launcher's *Search eggNOG at DIAMOND's sensitive setting* box, unticked by default and reset by *Defaults*) passes `--eggnog-sensitive`: eggNOG-mapper searches DIAMOND's sensitive sensitivity with `--iterate` instead of its default one, still on the Fungi-only database (the only one it searches), recorded in `metadata.parameters.bgc_annotate.eggnog_mapper` (`sensitive`, `options`, `database`); anything but a JSON boolean is refused with `400`. Its annotators' tools are verified before BGC Mining starts (InterProScan with the container engine, which must answer, and `smips.pl`; DeepLoc 2.1 only when your licensed copy is installed; otherwise the job's log says it is not installed and `localization` runs without it). Its one card, "Annotation runner", is filled from `bgc_annotate.json`; the job ends when both branches have ended (BGC Annotate, and Chemical Structure → Chemical Classification → Bioactivity & Properties), and the reports are merged into the dataset once, after both. A failure in either branch fails the job and terminates the other branch's subprocess at once (a step that runs in the server's process, Chemical Classification or Bioactivity & Properties, ends first). **A cancel (*Cancel Job*, `POST /api/pipeline/stop`) throws the same switch:** the BGC Annotate and Chemical Structure subprocesses that run are terminated at once, with every tool they started (InterProScan's Nextflow, DeepLoc, DIAMOND, the BGC-MAP driver...), their cards that were running read `stopped` "Stopped: the job was cancelled", no step starts after them and nothing is merged; a step that runs in the server's process (BGC Mining's tools, Chemical Classification, Bioactivity & Properties) still ends first. The cancel is answered at once; the processes end within seconds (a tool that ignores SIGTERM is killed after 10 s, and the `funsuite` command after 30 s). InterProScan's Docker containers go with them: Nextflow's task wrapper stops and removes each one when it receives the SIGTERM, so none is left after a cancel or a time limit (measured  with up to four containers at once: gone within about 4 s of the signal; only a SIGKILL of Nextflow's own process group would leave a container running). The ZIP download carries the whole `bgc_annotate/` directory.

```bash
funsuite bgc-annotate results/NC_007199.1                     # writes results/NC_007199.1/bgc_annotate/bgc_annotate.json
funsuite bgc-annotate results/NC_007199.1 --annotators ""     # name the annotators (empty: none); default: the built default ones
funsuite bgc-annotate results/NC_007199.1 --cpus 8 --timeout-min 600 --log-dir logs/bgc_annotate
funsuite bgc-annotate results/NC_007199.1 --cupp                # add the opt-in cupp annotator to the default ones
funsuite bgc-annotate results/NC_007199.1 --structure-search    # add the opt-in structure_search annotator: Baktfold (ProstT5 3Di strings on the CPU, Foldseek against Swiss-Prot, AFDBClusters, the PDB and CATH); needs `funsuite setup --tools baktfold_labels` once (17 GB) and about 8 GB of memory; adds E4 classes and names, never a role, and the review flag `structure_te_like` on a dark gene whose structural neighbour is a transposon protein (no role, class or name changes)
funsuite bgc-annotate results/NC_007199.1 --structure-search --structure-search-scope dark   # only the proteins the InterProScan rows of the same run leave unnamed (default: --structure-search-scope all, every protein of 100 residues or more)
funsuite bgc-annotate results/NC_007199.1 --no-hitec            # leave the default-on HIT-EC EC predictor out
funsuite bgc-annotate results/NC_007199.1 --eggnog-sensitive   # eggNOG-mapper at DIAMOND's sensitive setting (opt-in, slower), still on the Fungi-only database
funsuite bgc-annotate results/NC_007199.1 --no-contp           # leave the default-on ConTP transporter annotator (a NON-COMMERCIAL licence) out
funsuite bgc-annotate results/NC_007199.1 --no-deeptmhmm2       # leave DeepTMHMM2, the slowest InterProScan member, out of the run (Snakemake: bgc_annotate.deeptmhmm2.enabled: false; web job: {"deeptmhmm2": false})
funsuite bgc-annotate results/NC_007199.1 --host-context plant  # declare where the host lives: plant | animal (humans included) | both | unknown (default; Snakemake: bgc_annotate.host_context; web job: {"host_context": "plant"})
funsuite bgc-annotate results/NC_007199.1 --holdout species     # BENCHMARK ONLY: leave the genome's own species (genus: also its genus) and every hit at 95 % identity or more out of the four reference databases, when the kept DIAMOND tables are read (no search is repeated; needs the genome's taxon; Snakemake: bgc_annotate.holdout; no web option, a web job runs production)
funsuite bgc-annotate results/NC_007199.1 --exclude-reference-taxon 5062   # leave out the references of a taxon (repeatable; Snakemake: bgc_annotate.exclude_reference_taxon)

# After the steps of a CLI tree: BGC Mining's report with every step's results merged in, written to results/NC_007199.1/merged/fungi_bgc_merged.json
funsuite merge-reports results/NC_007199.1                    # no tool runs; consolidated/ is not touched; a web job and the Snakemake rule merged_dataset write the same file
funsuite export results/NC_007199.1                           # h_final_output/ (final JSON, GenBank, GFF3, bgc_summary / compounds / genes / genome_summary TSVs, README, manifest); no tool runs; docs/results_layout.md

# The characterized-reference search alone (needs `funsuite setup --tools refhits` once): the BGC proteins of a sample,
# or any protein FASTA; writes refhits.tsv (one line per hit with the reference's metadata, the level hint and the taxon relation
# of the reference to the genome: taxon_relation R0..R5, non_independent, ref_taxid ...), refhits.json and DIAMOND's own tables (raw/) into
# results/NC_007199.1/refhits/ (or --output). A sample's relation is made from its own taxon; a FASTA has none unless --tax-id names the genome
# (needs `funsuite setup --tools taxdump` then, which every refhits setup installs)
funsuite refhits results/NC_007199.1
funsuite refhits --fasta proteins.faa --output results/proteins_refhits --cpus 8
funsuite refhits --fasta proteins.faa --output results/proteins_refhits --tax-id 330879   # every hit also gets its reference's relation to the genome (R0 own record ... R5 other)
funsuite refhits --fasta gold_proteins.faa --output results/gold_refhits --benchmark   # the benchmark databases (no leakage proteins)
funsuite refhits --fasta proteins.faa --output results/held_out --holdout genus --tax-id 330879   # the same hold-out as bgc-annotate, for the genome of the FASTA; raw/ keeps DIAMOND's tables whole

# The PHI-base search alone (needs `funsuite setup --tools phibase` once): the BGC proteins of a sample, or any protein FASTA; one line per claim of each hit in
# phibase.tsv (a virulence PHENOTYPE of a mutant, never a function: level hints E2 to E4, a tested negative as polarity negative), phibase.json and DIAMOND's tables (raw/)
# into results/NC_007199.1/phibase/ (or --output). --host-context plant|animal|both|unknown picks the partitions; --organism / --tax-id name the genome of a --fasta search
funsuite phibase results/NC_007199.1 --host-context both --cpus 4
funsuite phibase --fasta proteins.faa --output results/proteins_phibase --host-context plant --organism "Fusarium graminearum" --cpus 2

# eggNOG-mapper alone (needs `funsuite setup --tools eggnog` once: a 46 GB download, of which 27 GB stay, the Fungi-only database included): the BGC proteins of a sample, or any
# protein FASTA; writes eggnog.tsv (one line per protein: seed ortholog, orthologous groups, COG category, KEGG orthologs and
# pathways, EC numbers, GO terms), eggnog.json and eggNOG-mapper's own files (raw/) into results/NC_007199.1/eggnog/ (or --output)
funsuite eggnog results/NC_007199.1
# the opt-in sensitive search (DIAMOND --sensitive --iterate), still on the Fungi-only database; `funsuite bgc-annotate --eggnog-sensitive` does the same for the step
funsuite eggnog results/NC_007199.1 --sensitive
funsuite eggnog --fasta proteins.faa --output results/proteins_eggnog --cpus 8

# KofamScan alone (needs `funsuite setup --tools kofamscan` once, 1.5 GB download, 7.2 GB installed; about 3 minutes for
# a few dozen proteins and about 8 minutes for the 1,065 BGC proteins of a genome at 4 CPUs): the BGC proteins of
# a sample, or any protein FASTA; writes kofamscan.tsv (one line per protein: the KOs that reach their own threshold with their
# definitions and EC numbers, the best hit below its threshold), kofamscan.json and KofamScan's own table (raw/) into
# results/NC_007199.1/kofamscan/ (or --output)
funsuite kofamscan results/NC_007199.1
funsuite kofamscan --fasta proteins.faa --output results/proteins_kofamscan --cpus 8

# run_dbcan alone (needs `funsuite setup --tools dbcan` once, about 7.4 GB): the BGC proteins of a sample, or any protein
# FASTA; writes cazy.tsv (one line per protein: the CAZy families at least two methods name, the dbCAN-sub subfamilies, substrates
# and EC numbers, each method's hits), cazy.json and run_dbcan's own tables (raw/) into results/NC_007199.1/cazy/ (or --output)
funsuite cazy results/NC_007199.1
funsuite cazy --fasta proteins.faa --output results/proteins_cazy --cpus 8

# EffectorP 3.0 alone (a default annotator of the pipeline that runs only under `--host-context plant` or `both`; needs `funsuite setup --tools effectorp` once,
# a 67 MB download and a Java environment; trained on plant-pathogen effectors and meant for secreted proteins, so it applies no host gate here): writes effectorp.tsv (one line per protein: the label
# and the probabilities EffectorP printed), effectorp.json and EffectorP's own files (raw/) into results/NC_007199.1/effectorp/ (or --output); 1,000 proteins take about 10 s
funsuite effectorp results/NC_007199.1
funsuite effectorp --fasta secreted_proteins.faa --output results/secreted_effectorp

# FunVFPred alone (a default annotator of the pipeline that runs only under `--host-context animal` or `both`; needs `funsuite setup --tools funvfpred` once, a 90 MB download
# and a PyTorch environment; answers with the forest FunSuite retrains at setup, `--model authors` with the authors' file; trained on Candida virulence factors, so it applies no host gate here): writes funvfpred.tsv (one line per protein: the forest's label and probabilities), funvfpred_scores.tsv, funvfpred.json and the
# driver's whole answer (raw/) into results/NC_007199.1/funvfpred/ (or --output); about 7 ms a residue on one CPU, so give it --cpus
funsuite funvfpred results/NC_007199.1 --cpus 3
funsuite funvfpred --fasta proteins.faa --output results/proteins_funvfpred --cpus 3
# the same, and declare each protein's overlap with the proteins FunVFPred was trained on (the tables measurement 3 reads)
funsuite funvfpred --fasta gold.faa --output results/gold_funvfpred --cpus 3 --training-overlap all
# the same annotator inside BGC Annotate, for an animal- or human-pathogen genome (E5 rows beside the role; nothing here is a role):
funsuite bgc-annotate results/NC_007199.1 --host-context animal --annotators funvfpred --cpus 3
# LOCALIZER alone (a default annotator of the pipeline that runs only under `--host-context plant` or `both`; needs `funsuite setup --tools localizer`
# once, a 123 MB download of which 8 MB are kept, and an environment with OpenJDK, perl and EMBOSS). It predicts, for a protein INSIDE A PLANT CELL, a
# chloroplast transit peptide, a mitochondrial transit peptide or a nuclear localization signal; it is NOT the fungal cell's localization (fungi have no
# chloroplast): that is `funsuite deeploc2` and the `localization` annotator. This command takes the sequences AS GIVEN and passes them as already mature
# (-M): it cuts no signal peptide, while the host_localization annotator cuts at the cleavage site `localization` recorded and asks only about the
# proteins that have one. It applies no host gate either, and localizer.json says so. A protein with an ambiguous residue (B, Z, X) is refused, because
# upstream draws a random residue for it. Writes localizer.tsv (one line per protein: the compartments, each transit peptide's probability and window,
# the NLS motifs), localizer.json and LOCALIZER's own files (raw/) into results/NC_007199.1/localizer/ (or --output); LOCALIZER is serial and starts
# pepstats, two JVMs and perl for every protein, about one second each
funsuite localizer results/NC_007199.1
funsuite localizer --fasta secreted_proteins.faa --output results/secreted_localizer
# the installation alone (the environment still comes from `funsuite setup --tools localizer`)
funsuite bootstrap-localizer
# the annotator in the pipeline, for a plant pathogen (E4 rows beside the role; nothing here is a role, and no policy reads them)
funsuite bgc-annotate results/NC_007199.1 --host-context plant --annotators localization,interproscan_ingest,host_localization --cpus 3

# Baktfold alone (the structure search; BGC Annotate runs it on the proteins of the BGCs only with the opt-in `funsuite bgc-annotate --structure-search`, below; a plain `funsuite setup` does NOT install it, so it needs `funsuite setup --tools baktfold` once, 17 GB: the database of Zenodo record 23966802 and the ProstT5 weights, or
# `funsuite setup --tools baktfold --baktfold-from-dir DIR` to register a copy you already have): ProstT5 predicts each protein's 3Di structural alphabet on the CPU (always; there is no GPU option,
# about 7 ms a residue on 8 threads) and Foldseek searches it against the Swiss-Prot AlphaFold models, AFDBClusters, the PDB and CATH, offline. Writes baktfold.tsv (one line per protein with its hit
# counts), baktfold_hits_{swissprot,afdbclusters,pdb,cath}.tsv (every hit at E <= 1e-3, up to 1000 a query and database: query, target, bits, fident, evalue, qstart, qend, qlen, tstart, tend, tlen),
# baktfold.json (versions, database release, options, commands, times) and Baktfold's own files (raw/) into results/NC_007199.1/baktfold/ (or --output). No label is transferred: a hit is a similar fold.
# Identifiers of a --fasta are letters, digits and . _ : - only. A first call costs about a minute whatever the input (the databases load); give --cpus
funsuite baktfold results/NC_007199.1 --cpus 3
funsuite baktfold --fasta proteins.faa --output results/proteins_baktfold --cpus 3
# the installation alone, or registering an existing copy (a `baktfold install` directory or another asset root; every file must match its pinned size and sha256)
funsuite bootstrap-baktfold
funsuite bootstrap-baktfold --from-dir /path/to/baktfold_db
# the annotator in the pipeline, for a plant pathogen
funsuite bgc-annotate results/NC_007199.1 --annotators effector_predict --host-context plant

# HIT-EC alone (a default annotator of the pipeline; needs `funsuite setup --tools hitec` once, a 445 MB download): the BGC
# proteins of a sample, or any protein FASTA; writes hitec.tsv (one line per EC predicted: complete or partial, its probability
# and the probability of each level), hitec.json and the driver's whole answer (raw/) into results/NC_007199.1/hitec/ (or --output)
funsuite hitec results/NC_007199.1
funsuite hitec --fasta proteins.faa --output results/proteins_hitec --cpus 4

# ConTP alone (a default annotator of the pipeline; needs `funsuite setup --tools contp` once; a NON-COMMERCIAL licence, the notice is printed
# at setup): the nearest TC prototype, its distance and the substrates of the BGC proteins of a sample, or of any protein FASTA, on the Apple GPU
# (MPS) or CUDA when there is one, else the CPU; writes contp.tsv (one line per protein, with whether its distance is within the cut-off of 0.55),
# contp.json and the driver's whole answer (raw/) into results/NC_007199.1/contp/ (or --output)
funsuite contp results/NC_007199.1
funsuite contp --fasta proteins.faa --output results/proteins_contp --device cpu --cpus 4

# CUPP alone (opt-in in the pipeline; needs `funsuite setup --tools cupp` once, 373 MB download, 1.8 GB installed, about
# 11 GB of memory while it runs): the BGC proteins of a sample, or any protein FASTA; writes cupp.tsv (one line per protein: its
# significant CUPP groups, families, subfamilies, EC numbers and positions, and the annotations CUPP marked not significant),
# cupp.json and CUPP's own table and log (raw/) into results/NC_007199.1/cupp/ (or --output)
funsuite cupp results/NC_007199.1
funsuite cupp --fasta proteins.faa --output results/proteins_cupp --cpus 8
```

**Host context and the virulence and resistance tracks (`docs/bgc_annotate.md` §32 and §33).** `--host-context {plant,animal,both,unknown}` (default `unknown`) says where the host of the organism lives; it is never inferred from the genome, it is handed to every annotator and recorded in the report's `metadata.host_context` (and, for a web job, in `metadata.parameters.bgc_annotate.host_context`). Two submodules sit beside the role and never become one: effector and virulence evidence as an axis (`phibase`: DIAMOND against the host-track partitions of PHI-base 4.19, a virulence phenotype and never a function, spec §32.9; `virulence_families`: the curated effector- and virulence-associated families a protein carries, read from the InterProScan and MEROPS rows already written, spec §32.7; `effector_predict`: EffectorP 3.0 on every protein, only under host context `plant` or `both`, a classifier's call at E4 at most, spec §32.12; `funvfpred`: FunVFPred on every protein, only under host context `animal` or `both`, a classifier's call at E5 until locally calibrated, spec §32.15), and resistance evidence kept in three claims (R1 resembles a known resistance determinant, R2 a duplicated core gene in a BGC, R3 the cluster's self-resistance target), of which none sets `resistance_immunity` (P6: only a confirmed E1 reference does). `self_resistance` is R2: the two-allele duplicated-core-gene test on the whole proteome with the BUSCO odb12.2 marker profiles (spec §33.7). The host context also decides what the pre-flight verifies: EffectorP's and FunVFPred's files and environments are asked for only under a host that runs them, so a run that declares none (the curated-Starship batch) needs neither. `context_ingest` writes two Starship cargo rows (`starship_cargo_position` for a gene, `starship_cargo_bgc` for a BGC, E5, a position that changes no role and no level; **on a Gene Prediction input the input record is the element, and a genome input has no row** because starfish delimits no element on one genome: spec §13 item 10 and §32.8). **Reconciliation reads all of those rows (policy P19, spec §32.11)**: each gene gets a `virulence` block beside its role (`supported` / `candidate` / `tested_negative` / `none`, never a role, no change to its role, class, EC or level), `supported` waits for a release gate (the PHI-base and EffectorP measurements are recorded, so it can be set under `--host-context plant`, for a near-identical PHI-base hit alone: a homologue is E4 and a `candidate`; under `animal`, `both` and `unknown` such a gene is a `candidate` that says it waits for the FunVFPred measurement; `docs/benchmarks/virulence_calibration.md`), and each BGC carries its Starship cargo position; the exports (gene table, GFF3, GenBank, final `genes.tsv` and `bgc_summary.tsv`) carry both. Re-run `funsuite bgc-annotate <sample dir> --host-context plant` (or `animal`, `both`) to get them on a tree annotated before. **The web draws them as data**: the BGC Annotate tab's gene table has a *Virulence* column (drawn only when some gene has a claim: the association in words, its level and the kinds of evidence, a tested negative as evidence against with its species and PubMed id, the plant track's *Effector candidate* chip) and its evidence drawer lists the rows behind the statement with their tool, version, database release, level and polarity; a cluster's summary card says where it lies in its Starship element (`Lies within Starship element <id> (<family>), wholly within` or `partly overlapping, <n> %`; a position, nothing about how it got there); the BGC Annotate page shows the declared host context as a value, and why a tool that needs a declared host was not requested (with the reason the report records), the closed release gate and the statement that no validated host-matched effector predictor exists for human or animal-pathogenic fungi are its tooltip and the About page, never a sentence of the page. A report written by an older version draws nothing of it. **The resistance rows are read the same way (policy P6, spec §33.10)**: each gene with a `bacterial_amr_model_hit`, `self_resistance_candidate` or `bgc_colocation` row gets a `self_resistance` block beside its role and each BGC a `resistance_candidates` block (the candidate genes with copy counts and distance to the BGC boundary and, where the curated target panel matched, the documented target family, always "a configuration documented elsewhere", never this cluster's mode of action); a Gene Prediction single sequence whose BGC genes carry a marker copy is `not_assessable` (undefined, not negative; one whose BGC genes carry none is assessed). No row of the track can give the role `resistance_immunity`, and the policies fail to load if one could. antiSMASH's generic rows for a Resfams hit are capped at E5. New columns: `resistance_candidate_state` / `_count` / `_genes` (BGC table, `bgc_summary.tsv`) and `self_resistance_candidate`, `busco_model`, `target_family` (gene table, `genes.tsv`). **The web draws the resistance track as data too**: a cluster that has a candidate lists it under *Resistance candidates* on its BGC Annotate tab (the gene, its BUSCO marker, the copies in the assembly, in the cluster and outside every BGC, the distance to the cluster's boundary, the documented target family where the panel matched, with the compound, the species, the kind of evidence in the record's words and the reference as a DOI and PubMed link); the gene table gets a *Resistance* column (drawn only when some gene is a candidate or has a bacterial AMR profile: "Duplicated conserved gene in this cluster (self-resistance candidate)", "Matches bacterial AMR profile <name> (Resfams; bacterial model set)"), the step page's overview table a *Resistance candidates* column (drawn only when a cluster has one), and the BGC Annotate page shows the run's value (`Resistance candidates: 17 candidate genes in 14 clusters`, `0` for a run assessed with none, `not assessable` for a Gene Prediction single sequence with a marker copy: undefined is never `0`). "No resistance candidate", "Not assessable — single-sequence input" and the standing sentence "Self-resistance candidates concern a cluster's own product. They are not antifungal-susceptibility predictions and say nothing about clinical resistance." are the tooltips of the heading and of the value (with the same words for a screen reader) and the About page, never a sentence of the page. FunSuite does not annotate clinical resistance of a strain to antifungal drugs.

A sample without its BGC Mining report or GenBank, or an annotator name the runner does not know, is a usage error (exit 2) before any work; an annotator that fails is recorded as `failed` in the report and the command exits 1.

## Step 3 — Chemical Structure (structure route, Stachelhaus-NN, RAIChU & BGC-MAP)

```bash
# Route each BGC's core enzymes, predict specificities, synthesize the SMILES of an assembled NRPS locus, score BGC-MAP match, and render SVG diagrams (Ensemble mode)
# Writes chemical_structure/chemical_structure.json, stachelhaus_nn_predictions.tsv and structure_routes.tsv (one row per BGC and per core enzyme),
# and ends with the routes in plain words and how many BGCs carry a structure:
funsuite chemical-structure results/GCA_014839625.1
column -t -s$'\t' results/GCA_014839625.1/chemical_structure/structure_routes.tsv | cut -c1-200

# Select specific prediction engine (ensemble, maspr = upstream MASPR for every A domain, run by a local batch driver [needs FUNSUITE_MASPR_ENV], antismash, raichu):
funsuite chemical-structure results/GCA_014839625.1 --engine ensemble
funsuite chemical-structure results/GCA_014839625.1 --engine maspr --maspr-k 5 --maspr-flank 250
funsuite chemical-structure results/GCA_014839625.1 --engine antismash
funsuite chemical-structure results/GCA_014839625.1 --engine raichu

# The genes of each BGC the step reads: the core extent BGC Mining recorded (default) or the whole BGC (the union of every prediction, as before):
funsuite chemical-structure results/GCA_014839625.1 --gene-scope core
funsuite chemical-structure results/GCA_014839625.1 --gene-scope envelope
jq '.metadata.gene_scope' results/GCA_014839625.1/chemical_structure/chemical_structure.json   # what each BGC read, and why

# Skip RAIChU chemical structure synthesis / SVG rendering:
funsuite chemical-structure results/GCA_014839625.1 --skip-raichu

# Skip RiPP precursor discovery and structure synthesis:
funsuite chemical-structure results/GCA_014839625.1 --skip-ripp

# Standalone Fungal RiPP precursor hypothesis & 2D linear structure assembly on a regional GenBank:
funsuite ripp results/GCA_014839625.1/antismash/WIWV01000006.1.region001.gbk

# Standalone RiPP mining saving rendered SVGs and JSON output:
funsuite ripp results/GCA_014839625.1/antismash/WIWV01000006.1.region001.gbk \
    --svg-dir results/GCA_014839625.1/chemical_structure/raichu \
    -o results/GCA_014839625.1/chemical_structure/ripp_prediction.json

# Skip BGC-MAP cross-modal structure matching (its score is trained on MIBiG 4.0, which contains Af293: its
# correctness has not been measured, and every place that shows it says so):
funsuite chemical-structure results/GCA_014839625.1 --skip-bgc-map

# Standalone BGC-MAP cross-modal matching score between a BGC and candidate SMILES:
funsuite bgc-map results/GCA_014839625.1/antismash/WIWV01000006.1.region001.gbk "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C"

# Custom SVG directory for RAIChU pathway and product diagrams (the web app shows them only from inside the sample's tree):
funsuite chemical-structure results/GCA_014839625.1 --svg-dir results/GCA_014839625.1/figures/raichu

# With an external A/AT-domain specificity predictions file (TSV/CSV/JSON):
funsuite chemical-structure results/GCA_014839625.1 --maspr-output path/to/external_specificity_predictions.tsv

# MASPR calls combined with the ensemble: standalone `funsuite maspr` (upstream's predictor in a local batch driver, one query per gene, no server)
# writes chemical_structure/maspr_predictions.json, which --maspr-output feeds first into any engine:
funsuite maspr results/GCA_014839625.1 --k 5
conda run -n funsuite-raichu funsuite chemical-structure results/GCA_014839625.1 --maspr-output results/GCA_014839625.1/chemical_structure/maspr_predictions.json
# Install-time assets of MASPR alone (pinned clone + ESM-2 650M prefetch; `funsuite setup` does the same):
funsuite bootstrap-maspr
# Install-time asset of the ensemble's Stachelhaus-NN matcher alone (the sha256-pinned MASPR table):
funsuite setup --tools stachelhaus_nn --skip-snakemake-envs

# PARAS / PARASECT, upstream's local A-domain predictors: standalone, and a fourth Chemical Structure predictor when asked.
# Install once: the helper env funsuite-paras (phase 1) and the four Zenodo models (213 MB, sha256-checked) in third_party/paras,
# then re-activate the root env so FUNSUITE_PARAS_ENV is set:
funsuite setup --tools paras
conda deactivate && conda activate funsuite-bgc-np
funsuite setup --check-only --tools paras                       # the paras row must read ready
# Every A domain of the sample's antiSMASH regions (whole proteins, found by upstream's HMMs) -> chemical_structure/paras_predictions.json
funsuite paras results/GCA_014839625.1 --top-n 5
funsuite paras results/GCA_014839625.1 --model parasect -o parasect.json           # or paras-all-substrates (7 GB), parasect-bacterial
funsuite paras proteins.faa -o proteins_paras.json                                 # a protein FASTA or a GenBank file
# Install-time assets alone (the models; the helper environment is built by `funsuite setup --tools paras`):
funsuite bootstrap-paras
# Chemical Structure asks PARAS about the A domains by default (on by default ): its call is the first
# of the order PARAS, antiSMASH, Stachelhaus-NN, MASPR while its vote fraction is >= 0.60 (provisional); each A domain records the substrate
# called, the one drawn and why (docs/chemical_structure.md §4.3c); metadata.paras names the model, file, sha256 and driver runs
funsuite chemical-structure results/GCA_014839625.1
funsuite chemical-structure results/GCA_014839625.1 --no-paras                           # the other predictors only; PARAS's environment is not required
funsuite chemical-structure results/GCA_014839625.1 --paras-model parasect      # PARASECT (or paras-all-substrates, ~7 GB)

# DeepLoc 2.1, your own licensed copy (installed as in "Licensed tools from your own copies"): the Fast model (ESM-1b)
# in funsuite-deeploc2, one driver process, no network. Writes upstream's own table (deeploc2_results.csv) and
# deeploc2_predictions.json (localizations, signals, membrane types and probabilities per protein, method upstream:deeploc@2.1).
funsuite deeploc2 --fasta ~/Downloads/deeploc2_package/test.fasta --output results/deeploc2-test
funsuite deeploc2 --fasta proteins.faa --output results/proteins_deeploc2 --threads 8
# --model Accurate is refused (ProtT5, ~32 GB of memory, would download its weights at run time)
```

## Step 4 — Chemical Classification (NPClassifier, ClassyFire, MIBiG-hit & rule-based class; opt-in BGC-MAC and CHAMOIS)

```bash
# Install NP-Classifier once (phase 1 builds the 1.9 GB funsuite-npclassifier env, phase 2 clones upstream at
# its pinned commit and downloads the 0.73 GB of Zenodo models; both need the network, nothing else does),
# then re-activate the root env so FUNSUITE_NPCLASSIFIER_ENV is set:
funsuite setup --tools npclassifier
conda deactivate && conda activate funsuite-bgc-np
funsuite setup --check-only                       # the npclassifier row must read ready

# NPClassifier taxonomy of each predicted SMILES (upstream's classifier run
# locally in funsuite-npclassifier: one driver process per sample, no network; install it with
# `funsuite setup --tools npclassifier`), ClassyFire ChemOnt taxonomy
# of the same SMILES (REST service, RDKit InChIKey lookup cached in ~/.funsuite/classyfire/cache),
# MIBiG-hit and FunSuite rule-based class labels. BGC-MAC and CHAMOIS are opt-in: neither runs (every bgc_mac_*
# field and chamois block stays null, the report says "not requested" and neither environment is checked):
funsuite chemical-classification results/GCA_014839625.1

# Opt in to CHAMOIS: ChemOnt classes of every region predicted from its genes (upstream chamois predict
# --cds through FUNSUITE_CHAMOIS_ENV; install it with `funsuite setup --tools chamois`). It runs
# locally and sends nothing anywhere; a region shared by several BGCs is predicted once:
funsuite chemical-classification results/GCA_014839625.1 --chamois

# CHAMOIS alone besides the offline labels (about 2 s for the 30 regions of GCA_014839625.1):
funsuite chemical-classification results/GCA_014839625.1 --chamois --skip-npclassifier --skip-classyfire

# --skip-chamois no longer exists (off is the default): it exits 2 and names --chamois.

# Opt in to BGC-MAC (a secondary opinion that sets no class; its measured correctness is printed by
# `funsuite chemical-classification --help` and in the run log; the web never runs it; Snakemake:
# chemical_classification.bgc_mac.enabled: true). --skip-bgc-mac is kept as an accepted no-op:
funsuite chemical-classification results/GCA_014839625.1 --bgc-mac

# Offline host: ClassyFire needs the network, NP-Classifier does not. Run no NPClassifier / ClassyFire
# (fields stay null, provenance not_computed):
funsuite chemical-classification results/GCA_014839625.1 --skip-npclassifier --skip-classyfire

# Offline host that keeps NP-Classifier (it is local): only ClassyFire is skipped:
funsuite chemical-classification results/GCA_014839625.1 --skip-classyfire

# ClassyFire lookup only (never submit a query: the origin answered HTTP 500 to every submission on
# 2026-09-23), skip the mirror, and a shared cache:
funsuite chemical-classification results/GCA_014839625.1 --classyfire-lookup-only --classyfire-mirror "" \
    --classyfire-cache-dir /shared/funsuite/classyfire-cache

# --npclassifier-endpoint / -timeout / -retries / -rate / -cache-dir (and --endpoint ... --cache-dir of
# `funsuite npclassifier`) were removed : NP-Classifier has no service to point at any more. They
# exit 2 and name `funsuite setup --tools npclassifier` and --timeout-min.

# Standalone NPClassifier (a local run: one driver process, models loaded once): one SMILES (aspirin ->
# pathway "Shikimates and Phenylpropanoids") or every unique SMILES of a BGC Mining, Chemical Structure or Chemical Classification report or a
# one-SMILES-per-line text file:
funsuite npclassifier --smiles "CC(=O)Oc1ccccc1C(=O)O"
funsuite npclassifier --input results/GCA_014839625.1/chemical_structure/chemical_structure.json --output npclassifier_results.json

# Install-time assets of NP-Classifier alone (the pinned clone and the three Zenodo models; the helper
# environment itself is built by `funsuite setup --tools npclassifier`):
funsuite bootstrap-npclassifier

# Standalone ClassyFire: one SMILES (aspirin -> kingdom "Organic compounds" [CHEMONTID:0000000], direct parent
# "Acylsalicylic acids" [CHEMONTID:0004577]) or every unique SMILES of a report; results and failures in one JSON:
funsuite classyfire --smiles "CC(=O)Oc1ccccc1C(=O)O"
funsuite classyfire --input results/GCA_014839625.1/chemical_structure/chemical_structure.json --output classyfire_results.json --lookup-only

# Standalone BGC-MAC 6-class biosynthetic prediction on any regional GenBank:
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000005.1.region001.gbk

# Standalone CHAMOIS on region GenBank files (every record one BGC; results and failures in one JSON,
# the staged input, HDF5 output and its export kept in --workdir):
funsuite chamois results/GCA_014839625.1/antismash/*.region*.gbk --output chamois_results.json --workdir chamois_run

# Ground truth: the same file through upstream's unmodified experiment/predict_new.py (parses its MAC_*.csv):
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000005.1.region001.gbk --upstream-cli

# Input: a sample directory (chemical_structure/chemical_structure.json, else the BGC Mining consolidated report) or a
# report file. A directory with no report, a file that is not JSON and JSON of another shape exit 2 with a
# one-line message naming the file and `funsuite chemical-structure <dir>`; a BGC Mining report read without a Chemical Structure
# report beside it logs a WARNING saying what stays null; a report with 0 BGCs says "0 BGCs in <file>:
# nothing to classify" and exits 0 (a genome with no BGC is a result).

# Outputs:
# - results/<sample>/chemical_classification/chemical_classification.json
# - results/<sample>/chemical_classification/chemical_classification.tsv
```

## Step 5 — Bioactivity & Properties

```bash
# PIKAChU molecular weight and the ADMET-AI profile (through FUNSUITE_ADMET_AI_ENV). Nothing leaves
# the machine: Deep-PK is opt-in, so every deeppk block stays null and the report says "not requested":
funsuite bioactivity-properties results/GCA_014839625.1

# Opt in to Deep-PK: its 73 pharmacokinetic and toxicity endpoints. This SENDS the unique predicted
# SMILES to the University of Queensland server (biosig.lab.uq.edu.au/deeppk), which deletes stored
# data 7 days after the results are ready; one job, 1-5 min:
funsuite bioactivity-properties results/GCA_014839625.1 --deeppk

# Only the toxicity endpoints, a private cache and a longer job deadline (the --deeppk-* options
# need --deeppk; --skip-deeppk no longer exists, since off is the default):
funsuite bioactivity-properties results/GCA_014839625.1 --deeppk --deeppk-pred-type toxicity \
    --deeppk-cache-dir /scratch/deeppk-cache --deeppk-job-timeout 3600

# Standalone Deep-PK on one SMILES or on any BGC Mining, Chemical Structure or Chemical Classification report (JSON to stdout or --output):
funsuite deeppk --smiles "CC(=O)Oc1ccccc1C(=O)O"
funsuite deeppk --input results/GCA_014839625.1/chemical_structure/chemical_structure.json \
    --output results/GCA_014839625.1/bioactivity_properties/deeppk_results.json

# Input: a sample directory (chemical_classification/chemical_classification.json, else the Chemical Structure or BGC Mining report) or a
# report file. A directory with no report, a file that is not JSON and JSON of another shape exit 2 with a
# one-line message naming the file and `funsuite chemical-classification <dir>`; a report read while Chemical Classification's is missing
# logs a WARNING; a report with 0 BGCs says "0 BGCs in <file>: nothing to profile" and exits 0.

# Outputs:
# - results/<sample>/bioactivity_properties/bioactivity_properties.json
# - results/<sample>/bioactivity_properties/bioactivity_predictions.tsv
```

