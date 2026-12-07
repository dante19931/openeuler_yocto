#!/usr/bin/env python3
"""Resolve package lists and validate RPM repository configuration."""

import argparse
import configparser
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlparse


def read_packages(paths, stack=()):
    packages = []
    files = []
    for path in paths:
        path = Path(path).resolve(strict=True)
        if path in stack:
            raise ValueError(f"Package list include cycle at {path}")
        files.append(path)
        for number, line in enumerate(path.read_text().splitlines(), 1):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            if line.startswith("@include "):
                included, inputs = read_packages(
                    [path.parent / line.removeprefix("@include ").strip()], (*stack, path)
                )
                packages.extend(included)
                files.extend(inputs)
            elif re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+_.:~^-]*", line):
                packages.append(line)
            else:
                raise ValueError(f"Invalid package specification at {path}:{number}")
    return list(dict.fromkeys(packages)), list(dict.fromkeys(files))


def local_path(url):
    parsed = urlparse(url)
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        raise ValueError(f"Expected an absolute file:// URL: {url}")
    path = Path(unquote(parsed.path))
    if not path.is_absolute():
        raise ValueError(f"Expected absolute repository path: {url}")
    return path.resolve(strict=True)


def repository_inputs(directory, mode, arch, releasever):
    files = sorted(Path(directory).resolve(strict=True).glob("*.repo"))
    if not files:
        raise ValueError(f"No .repo files found in {directory}")
    parser = configparser.ConfigParser(interpolation=None)
    parser.read([str(path) for path in files])
    inputs = list(files)
    enabled = 0
    for section in parser.sections():
        repo = parser[section]
        if not repo.getboolean("enabled", fallback=True):
            continue
        enabled += 1
        urls = repo.get("baseurl", "").split()
        mirrors = repo.get("mirrorlist", "") or repo.get("metalink", "")
        if not urls and not mirrors:
            raise ValueError(f"Repository {section} has no source URL")
        if mode == "offline" and mirrors:
            raise ValueError(f"Offline repository {section} contains mirrorlist/metalink")
        for url in urls:
            url = url.replace("${basearch}", arch).replace("$basearch", arch)
            url = url.replace("${releasever}", releasever).replace("$releasever", releasever)
            scheme = urlparse(url).scheme
            if scheme == "file":
                metadata = local_path(url) / "repodata"
                if not (metadata / "repomd.xml").is_file():
                    raise ValueError(f"Missing repodata/repomd.xml for repository {section}")
                inputs.extend(sorted(p for p in metadata.rglob("*") if p.is_file()))
            elif mode != "online" or scheme not in ("http", "https"):
                raise ValueError(f"Repository {section} is incompatible with {mode} mode")
        for key in repo.get("gpgkey", "").split():
            if urlparse(key).scheme == "file":
                inputs.append(local_path(key))
            elif mode == "offline":
                raise ValueError(f"Offline repository {section} needs a local GPG key")
    if not enabled:
        raise ValueError("No enabled repositories")
    return list(dict.fromkeys(inputs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("online", "offline"), required=True)
    parser.add_argument("--repos", required=True)
    parser.add_argument("--packages", action="append", required=True)
    parser.add_argument("--profile", choices=("user", "debug", "kasan"), required=True)
    parser.add_argument("--arch", default="riscv64")
    parser.add_argument("--releasever", default="24.03")
    parser.add_argument("--size-mib", type=int, default=5120)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        packages, package_files = read_packages(args.packages)
        if not packages:
            raise ValueError("The combined package list is empty")
        if args.profile == "user" and any(p == "ecall" or p.startswith("ecall-") for p in packages):
            raise ValueError("ecall is only allowed in debug/kasan package lists")
        if args.size_mib < 64:
            raise ValueError("Rootfs size must be at least 64 MiB")
        inputs = repository_inputs(args.repos, args.mode, args.arch, args.releasever)
        inputs.extend(package_files)
        config = {
            "mode": args.mode, "repos_dir": str(Path(args.repos).resolve()),
            "packages": packages, "profile": args.profile, "arch": args.arch,
            "releasever": args.releasever, "size_mib": args.size_mib,
            "inputs": {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                       for path in dict.fromkeys(inputs)},
        }
        output = Path(args.output)
        text = json.dumps(config, indent=2, sort_keys=True) + "\n"
        if not output.exists() or output.read_text() != text:
            temporary = output.with_suffix(".tmp")
            temporary.write_text(text)
            temporary.replace(output)
    except (OSError, ValueError, configparser.Error) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
