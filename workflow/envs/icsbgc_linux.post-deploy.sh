#!/bin/sh
# THE LINUX TWIN of icsbgc.post-deploy.sh (T662; Snakemake runs it for workflow/envs/icsbgc_linux.yaml, which the rule picks on Linux: setup_envs.rule_env_file).
# Everything below the six added lines is the text of icsbgc.post-deploy.sh (the macOS script, unchanged; keep the two in step: tests/test_rule_env_linux_twins.py).
# The added lines do what `setup_envs.perl_xs_build_environment` does for the named environment funsuite-icsbgc (T658), because Snakemake starts this script
# itself, with `sh` (dash on Debian and Ubuntu) in the activated environment, and conda-forge's perl 5.32.1 cannot then compile Sys::CpuAffinity or List::Util:
#   * its Config.pm finds conda's compiler root in $CC, else $PREFIX, else the directory of $_, which bash exports and dash does not: without any of them it passes
#     `--sysroot=/x86_64-conda-linux-gnu/sysroot` (`fatal error: sys/types.h: No such file or directory`): PREFIX names the environment;
#   * its perl.h includes <xlocale.h>, which glibc dropped in 2.26 and conda-forge's sysroot (2.34) no longer has: a header that includes <locale.h>, in a
#     directory on CPATH (which gcc reads), is the usual fix. The directory lives only while the script runs and nothing it compiles refers to it.
# Snakemake runs this after creating workflow/envs/icsbgc_linux.yaml (env activated); after a
# manual `conda env create -f workflow/envs/icsbgc_linux.yaml`, run it once yourself:
#   conda run -n funsuite-icsbgc sh workflow/envs/icsbgc_linux.post-deploy.sh
# icsbgc delimits every PF05141 anchor with the upstream cassis.pl (T36), whose scripts
# import four Perl modules that have no conda package on conda-forge or bioconda (checked
# 2026-09-23): List::AllUtils, Roman, Sys::CpuAffinity and Text::Autoformat. They are
# installed from CPAN here with the environment's own perl and cpanm, pinned to the releases
# current on 2026-09-23 (the same pins as cassis.post-deploy.sh; Sys::CpuAffinity is XS,
# hence the compiler in the env file). Environment-creation time only, never at run time;
# `funsuite setup --check-only` verifies afterwards that every module loads.
set -eu
PREFIX="${CONDA_PREFIX:?run this script in the activated funsuite-icsbgc environment}"
export PREFIX
shim=$(mktemp -d)
trap 'rm -rf "$shim"' EXIT
printf '#include <locale.h>\n' > "$shim/xlocale.h"
export CPATH="$shim${CPATH:+:$CPATH}"
cpanm --notest \
    List::AllUtils@0.19 \
    Roman@1.24 \
    Sys::CpuAffinity@1.12 \
    Text::Autoformat@1.75
perl -e 'for my $m (@ARGV) { eval "require $m; 1" or die "icsbgc_linux.post-deploy.sh: $m did not install\n" }' \
    List::AllUtils Roman Sys::CpuAffinity Text::Autoformat \
    Bio::SeqIO XML::LibXML Parallel::ForkManager File::Copy::Recursive \
    File::Which IPC::System::Simple Text::CSV
