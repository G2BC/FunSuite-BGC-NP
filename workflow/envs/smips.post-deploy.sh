#!/bin/sh
# Snakemake runs this after creating workflow/envs/smips.yaml (env activated); after a
# manual `conda env create -f workflow/envs/smips.yaml`, run it once yourself:
#   conda run -n funsuite-smips sh workflow/envs/smips.post-deploy.sh
# smips.pl imports Text::Autoformat (line 54), which has no conda package on conda-forge or
# bioconda (checked 2026-09-23). It is installed from CPAN here with the environment's own
# perl and cpanm, pinned to the release current on 2026-09-23 (pure Perl, with its
# Text::Reform dependency; `make` comes from the env file). Environment-creation time only,
# never at run time; `funsuite setup --check-only` verifies afterwards that every module
# smips.pl imports loads and that the script compiles with this perl.
set -eu
cpanm --notest Text::Autoformat@1.75
perl -e 'for my $m (@ARGV) { eval "require $m; 1" or die "smips.post-deploy.sh: $m did not install\n" }' \
    Text::Autoformat Bio::SeqIO File::Which IPC::System::Simple Sort::Naturally Text::CSV
