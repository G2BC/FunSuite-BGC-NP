#!/usr/bin/env bash
# `funsuite setup` runs this inside the new environment after creating
# workflow/envs/starfish_toolkit_macos.yaml (macOS only); after a manual creation run it once
# yourself (see that file). It is the build.sh of the egluckthaler::starfish 1.1.0 recipe
# (info/recipe/build.sh of starfish-1.1.0-py38_0), run on the commit that package was built
# from: compile CNEFinder, then copy the repository's aux/, main/, bin/, db/ and lib/ into the
# environment prefix, where bin/starfish finds main/ and lib/ (`abs_path($0/../)`). The only
# change is the compiler: the Makefile names Linux's x86_64-conda-linux-gnu-g++, so the env's
# clang++ ($CXX, else c++) is passed instead, with the env's include and lib directories for
# OpenMP, and the macOS SDK of the Xcode Command Line Tools as SDKROOT.
# Environment-creation time only, never at run time. Idempotent: a finished build of this
# commit is left as it is.
set -euo pipefail

commit=37a05449a97a1bdf512d4fafe8342df1d5340bbb
repo=https://github.com/egluckthaler/starfish.git
prefix=${CONDA_PREFIX:?run this inside the activated environment}
marker="$prefix/share/funsuite/starfish-source-commit"
cxx=${CXX:-c++}

if [ -x "$prefix/bin/starfish" ] && [ -x "$prefix/bin/cnef" ] \
    && [ "$(cat "$marker" 2>/dev/null)" = "$commit" ]; then
    exit 0
fi

src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
git -C "$src" init --quiet starfish
git -C "$src/starfish" fetch --quiet --depth 1 "$repo" "$commit"
git -C "$src/starfish" checkout --quiet FETCH_HEAD
[ "$(git -C "$src/starfish" rev-parse HEAD)" = "$commit" ]

# compile CNEFinder
if [ -z "${SDKROOT:-}" ]; then
    SDKROOT=$(xcrun --show-sdk-path 2>/dev/null) || {
        echo "starfish_toolkit_macos.post-deploy.sh: no macOS SDK; install the Xcode Command" \
            "Line Tools ('xcode-select --install') and rerun 'funsuite setup'." >&2
        exit 1
    }
    export SDKROOT
fi
cd "$src/starfish/CNEFinder"
./pre-install.sh
make -f Makefile CC="$cxx" \
    LFLAGS="-std=c++11 -I ./ -I$prefix/include -L$prefix/lib -Wl,-rpath,$prefix/lib"
mv cnef ../bin/

# copy git directory structure to conda package location
cd "$src/starfish"
mkdir -p "$prefix/main" "$prefix/aux" "$prefix/bin" "$prefix/db" "$prefix/lib"
cp -r aux/* "$prefix/aux/"
cp -r main/* "$prefix/main/"
cp -r bin/* "$prefix/bin/"
cp -r db/* "$prefix/db/"
cp -r lib/* "$prefix/lib/"

[[ "$("$prefix/bin/starfish" version)" == *"starfish version 1.1.0"* ]]
mkdir -p "$(dirname "$marker")"
printf '%s\n' "$commit" > "$marker"
