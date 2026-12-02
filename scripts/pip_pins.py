#!/usr/bin/env python3
"""Write and check the pinned PyPI packages of an environment's post-deploy script.

An environment of ``workflow/envs/`` is built from two pins: the explicit conda package list ``<spec stem>.<platform>.pin.txt`` (made by
``scripts/linux_host/export_env_pins.sh``) and, for the packages conda does not carry, the requirements ``pip`` installs in
``<spec stem>.post-deploy.sh`` (``name==version`` with the sha256 of every file PyPI offers for it on the platforms the suite runs on).
This script makes the second pin and verifies it.

    scripts/pip_pins.py block --prefix <environment> --targets macos-arm64,linux-x86_64
        Print the requirements of every package pip installed into <environment> (PyPI only: a package that came from a URL, a path or a
        VCS is an error), each pinned with the hashes of the files a host of --targets can use. PyPI is asked once per package version
        (--cache DIR keeps the answers). The coverage of every target is checked: a package with no wheel for a target and no sdist is an error,
        and one that can only be built from its sdist is listed on stderr. --linux-only name==version,... adds packages the environment
        needs on Linux x86-64 only (this host's pip never installed them: torch's CUDA wheels, for example), with the marker that says so.
    scripts/pip_pins.py check --prefix <environment> --script workflow/envs/<spec stem>.post-deploy.sh
        Compare the packages pip installed into <environment> with the requirements of the script (the ones whose marker holds on this host):
        a missing, an extra or another version is listed, and the exit status is 1. Reads only.
    scripts/pip_pins.py check --all
        The same for every post-deploy script of workflow/envs/ that pins packages, against every environment this host has built from its spec: the named
        environment (the `name:` of the spec, found with `conda env list --json`) and Snakemake's copy (the directory of --snakemake-conda that holds a copy of the spec or
        of its pin, and of its post-deploy script). Run it on any host after `funsuite setup`; a spec nothing built here is said, not failed.

Needs ``packaging`` (any environment that runs pytest has it); the environment it inspects only needs its own Python.
"""

from __future__ import annotations

import argparse
import filecmp
import itertools
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from packaging import tags
from packaging.markers import Marker
from packaging.utils import canonicalize_name, parse_wheel_filename

#: The hosts the suite runs on, as the platform tags their wheels carry. Linux: glibc wheels only (the conda environments are glibc ones).
#: macOS: the OS version the tags are generated for is far above any wheel's floor, so every ``macosx_X_Y`` wheel counts.
TARGETS = ("macos-arm64", "macos-x86_64", "linux-x86_64")

#: The marker of a requirement that only a Linux x86-64 host installs (--linux-only).
LINUX_ONLY_MARKER = 'sys_platform == "linux" and platform_machine == "x86_64"'

#: The heredoc delimiter the post-deploy scripts put their requirements in.
DELIMITER = "REQ"

#: Run in the environment's own interpreter (stdlib only): the Python version and every installed distribution with how it was installed.
_PROBE = r"""
import importlib.metadata as md, json, sys
rows = []
for dist in md.distributions():
    direct = dist.read_text("direct_url.json")
    rows.append({
        "name": dist.metadata["Name"],
        "version": dist.version,
        "installer": (dist.read_text("INSTALLER") or "").strip(),
        "direct_url": json.loads(direct) if direct else None,
    })
print(json.dumps({"python": list(sys.version_info[:2]), "dists": rows}))
"""


@dataclass(frozen=True)
class Installed:
    name: str
    version: str
    direct_url: dict[str, Any] | None = None

    @property
    def key(self) -> str:
        return str(canonicalize_name(self.name))

    @property
    def editable(self) -> bool:
        return bool(self.direct_url and self.direct_url.get("dir_info", {}).get("editable"))


@dataclass
class Requirement:
    name: str
    version: str
    marker: str | None = None
    hashes: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return str(canonicalize_name(self.name))


def read_environment(prefix: Path) -> tuple[tuple[int, int], list[Installed]]:
    """The Python version of ``prefix`` and the distributions pip (not conda) installed into it."""
    python = prefix / "bin" / "python"
    result = subprocess.run([str(python), "-I", "-c", _PROBE], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(f"pip_pins: {python} did not answer: {result.stderr.strip()[-300:]}")
    data = json.loads(result.stdout)
    pip_installed = [Installed(row["name"], row["version"], row["direct_url"]) for row in data["dists"] if row["installer"] == "pip"]
    return (data["python"][0], data["python"][1]), sorted(pip_installed, key=lambda item: item.key)


# ---------------------------------------------------------------------------
# Which files a host can use
# ---------------------------------------------------------------------------


def target_platforms(target: str) -> list[str]:
    """The platform tags a wheel for ``target`` can carry."""
    if target == "macos-arm64":
        return list(tags.mac_platforms((27, 0), "arm64"))
    if target == "macos-x86_64":
        return list(tags.mac_platforms((27, 0), "x86_64"))
    if target == "linux-x86_64":
        glibc = [f"manylinux_2_{minor}_x86_64" for minor in range(5, 41)]
        return [*glibc, "manylinux2014_x86_64", "manylinux2010_x86_64", "manylinux1_x86_64", "linux_x86_64"]
    raise SystemExit(f"pip_pins: unknown target {target!r} (one of {', '.join(TARGETS)})")


def supported_tags(python: tuple[int, int], target: str) -> set[tags.Tag]:
    """Every tag a CPython ``python`` on ``target`` accepts: its own and ``abi3`` wheels, ``py3`` wheels and the platform-independent ones."""
    platforms = target_platforms(target)
    interpreter = f"cp{python[0]}{python[1]}"
    return set(
        itertools.chain(
            tags.cpython_tags(python, [interpreter], platforms),
            tags.compatible_tags(python, interpreter, platforms),
        )
    )


@dataclass
class Selection:
    hashes: list[str]
    #: Targets for which no wheel exists, so a source build from the sdist would run.
    built_from_source: list[str]
    #: Targets with neither a wheel nor an sdist.
    uncovered: list[str]
    yanked: bool = False


def select_files(files: Iterable[dict[str, Any]], python: tuple[int, int], targets: Iterable[str]) -> Selection:
    """The hashes of the files of one release that a host of ``targets`` can install: its wheels (a wheel counts when one of its tags is
    supported) and its sdist (a source build is the fallback of a target with no wheel)."""
    targets = list(targets)
    wanted = {target: supported_tags(python, target) for target in targets}
    hashes: dict[str, str] = {}
    sdist = None
    covered = dict.fromkeys(targets, False)
    yanked = False
    for entry in files:
        digest = entry["digests"]["sha256"]
        yanked = yanked or bool(entry.get("yanked"))
        if entry["packagetype"] == "sdist":
            sdist = digest
        elif entry["packagetype"] == "bdist_wheel":
            _, _, _, wheel_tags = parse_wheel_filename(entry["filename"])
            for target in targets:
                if wheel_tags & wanted[target]:
                    hashes[entry["filename"]] = digest
                    covered[target] = True
    missing = [target for target, ok in covered.items() if not ok]
    built = [] if not missing or sdist is None else missing
    uncovered = missing if sdist is None else []
    chosen = [hashes[name] for name in sorted(hashes)]
    if sdist is not None:
        chosen.append(sdist)
    return Selection(chosen, built, uncovered, yanked)


# ---------------------------------------------------------------------------
# PyPI
# ---------------------------------------------------------------------------


def release_files(name: str, version: str, cache: Path | None) -> list[dict[str, Any]]:
    """The files of ``name`` ``version`` that PyPI lists (its JSON API), from ``cache`` when it holds the answer."""
    slot = cache / f"{canonicalize_name(name)}-{version}.json" if cache else None
    if slot is not None and slot.is_file():
        return json.loads(slot.read_text(encoding="utf-8"))["urls"]
    request = urllib.request.Request(f"https://pypi.org/pypi/{name}/{version}/json", headers={"User-Agent": "funsuite-pip-pins"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - a fixed https host
                body = response.read().decode("utf-8")
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise SystemExit(f"pip_pins: PyPI has no {name} {version}") from exc
            if attempt == 3:
                raise
        except urllib.error.URLError:
            if attempt == 3:
                raise
        time.sleep(2**attempt)
    if slot is not None:
        slot.parent.mkdir(parents=True, exist_ok=True)
        slot.write_text(body, encoding="utf-8")
    return json.loads(body)["urls"]


# ---------------------------------------------------------------------------
# The block
# ---------------------------------------------------------------------------


def format_requirement(requirement: Requirement) -> str:
    marker = f" ; {requirement.marker}" if requirement.marker else ""
    head = f"{requirement.name}=={requirement.version}{marker}"
    return " \\\n".join([head, *(f"    --hash=sha256:{digest}" for digest in requirement.hashes)])


def build_block(prefix: Path, targets: list[str], cache: Path | None, linux_only: Iterable[str] = ()) -> tuple[str, list[str]]:
    """The requirements text for the PyPI packages of ``prefix`` (and the ``linux_only`` ones, ``name==version``) and the notes about it
    (source builds, yanked releases)."""
    python, installed = read_environment(prefix)
    notes: list[str] = []
    wanted: list[tuple[str, str, str | None, list[str]]] = []
    for item in installed:
        if not item.editable:
            if item.direct_url is not None:
                raise SystemExit(f"pip_pins: {item.name} {item.version} was not installed from PyPI ({item.direct_url}); it cannot be pinned by hash")
            wanted.append((item.name, item.version, None, targets))
    for entry in linux_only:
        name, _, version = entry.partition("==")
        wanted.append((name, version, LINUX_ONLY_MARKER, ["linux-x86_64"]))
    requirements: list[Requirement] = []
    for name, version, marker, where in wanted:
        selection = select_files(release_files(name, version, cache), python, where)
        if selection.uncovered:
            raise SystemExit(f"pip_pins: {name} {version} has no wheel and no sdist for {', '.join(selection.uncovered)}")
        if selection.built_from_source:
            notes.append(f"{name} {version}: no wheel for {', '.join(selection.built_from_source)}; pip would build its sdist")
        if selection.yanked:
            notes.append(f"{name} {version}: a yanked release")
        requirements.append(Requirement(str(canonicalize_name(name)), version, marker, selection.hashes))
    requirements.sort(key=lambda entry: entry.key)
    return "\n".join(format_requirement(entry) for entry in requirements) + "\n", notes


# ---------------------------------------------------------------------------
# Reading a script back
# ---------------------------------------------------------------------------

_HEAD = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*(?P<version>[^\s;\\]+)\s*(?:;\s*(?P<marker>[^\\]*?))?\s*\\?$")
_HASH = re.compile(r"--hash=sha256:(?P<digest>[0-9a-f]{64})")


def heredocs(script: str) -> Iterator[str]:
    """The bodies of the ``pip install ... -r /dev/stdin <<'REQ' ... REQ`` blocks of ``script``: the requirements pip reads from the script itself."""
    pattern = re.compile(rf"-r /dev/stdin\s*<<\s*'{DELIMITER}'[^\n]*\n(?P<body>.*?)^{DELIMITER}$", re.DOTALL | re.MULTILINE)
    for found in pattern.finditer(script):
        yield found.group("body")


def parse_requirements(body: str) -> list[Requirement]:
    """The ``name==version [; marker] --hash=...`` entries of one block (continuation lines joined)."""
    entries: list[Requirement] = []
    joined = re.sub(r"\\\n", " ", body)
    for line in joined.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        hashes = _HASH.findall(line)
        head = _HASH.sub("", line).strip()
        found = _HEAD.match(head)
        if not found:
            raise ValueError(f"not a pinned requirement: {line[:80]!r}")
        entries.append(Requirement(found.group("name"), found.group("version"), found.group("marker") or None, hashes))
    return entries


def script_requirements(script: str) -> list[Requirement]:
    return [entry for body in heredocs(script) for entry in parse_requirements(body)]


def applies(requirement: Requirement, environment: dict[str, str] | None = None) -> bool:
    return requirement.marker is None or Marker(requirement.marker).evaluate(environment)


def compare(installed: Iterable[Installed], required: Iterable[Requirement], environment: dict[str, str] | None = None) -> list[str]:
    """What differs between the packages pip installed and the requirements of the script that was meant to install them."""
    have = {item.key: item for item in installed if not item.editable}
    want = {entry.key: entry for entry in required if applies(entry, environment)}
    problems = [f"missing: {want[key].name}=={want[key].version}" for key in sorted(want.keys() - have.keys())]
    problems += [f"extra (installed by pip, not in the script): {have[key].name}=={have[key].version}" for key in sorted(have.keys() - want.keys())]
    problems += [
        f"version: {have[key].name} is {have[key].version}, the script pins {want[key].version}"
        for key in sorted(have.keys() & want.keys())
        if have[key].version != want[key].version
    ]
    return problems


# ---------------------------------------------------------------------------
# Every environment of a host


def named_prefixes(conda: str) -> dict[str, Path]:
    """``{environment name: prefix}`` of the named environments conda knows (``conda env list --json``, read only)."""
    result = subprocess.run([conda, "env", "list", "--json"], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(f"pip_pins: `{conda} env list --json` failed: {result.stderr.strip()[-300:]}")
    return {Path(prefix).name: Path(prefix) for prefix in json.loads(result.stdout)["envs"]}


def spec_name(spec: Path) -> str | None:
    found = re.search(r"^name:[ \t]*([^\s#]+)", spec.read_text(encoding="utf-8"), re.MULTILINE)
    return found.group(1) if found else None


def snakemake_copies(spec: Path, snakemake_conda: Path) -> list[Path]:
    """The environments Snakemake built from this version of ``spec``: ``<hash>_`` directories whose copy of the spec (``<hash>_.yaml``, kept when it solved the
    spec) or of one of its pins (``<hash>_.pin.txt``, kept instead when it built from a pin) is this spec's, and whose copy of the post-deploy script is its script."""
    if not snakemake_conda.is_dir():
        return []
    stem = spec.name.removesuffix(".yaml")
    pins = sorted(spec.parent.glob(f"{stem}.*.pin.txt"))
    script = spec.with_name(f"{stem}.post-deploy.sh")
    found = []
    for prefix in sorted(snakemake_conda.glob("*_")):
        if not (prefix / "conda-meta").is_dir():
            continue
        copy, pin_copy, script_copy = (prefix.with_name(prefix.name + suffix) for suffix in (".yaml", ".pin.txt", ".post-deploy.sh"))
        if copy.is_file():
            same = filecmp.cmp(copy, spec, shallow=False)
        else:
            same = pin_copy.is_file() and any(filecmp.cmp(pin_copy, pin, shallow=False) for pin in pins)
        if same and (filecmp.cmp(script_copy, script, shallow=False) if script.is_file() and script_copy.is_file() else script.is_file() == script_copy.is_file()):
            found.append(prefix)
    return found


def check_all(specs: Path, snakemake_conda: Path, conda: str) -> int:
    """Check every environment of this host against the post-deploy script of its spec; the exit status is 1 when any differs."""
    prefixes = named_prefixes(conda)
    failed = False
    for script in sorted(specs.glob("*.post-deploy.sh")):
        text = script.read_text(encoding="utf-8")
        if not script_requirements(text):
            continue
        spec = script.with_name(script.name.removesuffix(".post-deploy.sh") + ".yaml")
        name = spec_name(spec)
        targets = ([(f"environment {name}", prefixes[name])] if name in prefixes else []) + [
            (f"Snakemake's {copy.name}", copy) for copy in snakemake_copies(spec, snakemake_conda)
        ]
        if not targets:
            print(f"{script.name}: no environment of {name} and none Snakemake built from {spec.name} on this host")
            continue
        for label, prefix in targets:
            _, installed = read_environment(prefix)
            problems = compare(installed, script_requirements(text))
            failed = failed or bool(problems)
            print(f"{script.name}: {label}: " + ("; ".join(problems) if problems else "the packages pip installed are the script's"))
    return 1 if failed else 0


# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    block = commands.add_parser("block", help="print the pinned requirements of an environment")
    block.add_argument("--prefix", type=Path, required=True)
    block.add_argument("--targets", default="macos-arm64,linux-x86_64", help=f"comma separated, of {', '.join(TARGETS)}")
    block.add_argument("--cache", type=Path, default=None, help="a directory that keeps PyPI's answers")
    block.add_argument("--linux-only", default="", help="name==version,... packages only a Linux x86-64 host installs (written with their marker)")
    check = commands.add_parser("check", help="compare an environment with the requirements of a post-deploy script")
    check.add_argument("--prefix", type=Path)
    check.add_argument("--script", type=Path)
    check.add_argument("--all", action="store_true", help="every post-deploy script of --specs against every environment of this host")
    check.add_argument("--specs", type=Path, default=Path(__file__).resolve().parents[1] / "workflow" / "envs")
    check.add_argument("--snakemake-conda", type=Path, default=Path(__file__).resolve().parents[1] / ".snakemake" / "conda")
    check.add_argument("--conda", default=os.environ.get("CONDA_EXE", "conda"))
    args = parser.parse_args(argv)

    if args.command == "block":
        text, notes = build_block(args.prefix, args.targets.split(","), args.cache, [item for item in args.linux_only.split(",") if item])
        sys.stdout.write(text)
        for note in notes:
            print(f"pip_pins: {note}", file=sys.stderr)
        return 0
    if args.all:
        return check_all(args.specs, args.snakemake_conda, args.conda)
    if args.prefix is None or args.script is None:
        parser.error("check needs --all, or --prefix and --script")
    _, installed = read_environment(args.prefix)
    problems = compare(installed, script_requirements(args.script.read_text(encoding="utf-8")))
    for problem in problems:
        print(f"{args.script.name}: {problem}")
    if not problems:
        count = len([i for i in installed if not i.editable])
        print(f"{args.script.name}: the {count} package{'s' if count != 1 else ''} pip installed into {args.prefix.name} {'are' if count != 1 else 'is'} the script's")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
