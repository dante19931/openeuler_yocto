#!/usr/bin/env python3
"""Install an RPM package selection into a fresh ext4 root filesystem."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess


def run(*command, env=None):
    result = subprocess.run(
        [str(part) for part in command], env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    print(result.stdout, end="", flush=True)
    result.check_returncode()
    return result.stdout


def check_execution(arch):
    if arch == platform.machine():
        return
    handler = Path("/proc/sys/fs/binfmt_misc") / f"qemu-{arch}"
    if not handler.is_file():
        raise RuntimeError(f"Register host binfmt qemu-{arch} before installing target RPMs")
    config = handler.read_text()
    if not config.startswith("enabled") or not re.search(r"^flags:.*F", config, re.MULTILINE):
        raise RuntimeError(f"{handler} must be enabled with the F flag for RPM chroot scripts")


def configure_system(root, console):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", console):
        raise ValueError("Invalid console device name")
    etc = root / "etc"
    etc.mkdir(exist_ok=True)
    (etc / "machine-id").write_text("")
    units = root / "usr/lib/systemd/system"
    if units.is_dir():
        system = etc / "systemd/system"
        system.mkdir(parents=True, exist_ok=True)
        target = system / "default.target"
        target.unlink(missing_ok=True)
        target.symlink_to("/usr/lib/systemd/system/multi-user.target")
        if (units / "serial-getty@.service").is_file():
            wants = system / "getty.target.wants"
            wants.mkdir(exist_ok=True)
            link = wants / f"serial-getty@{console}.service"
            link.unlink(missing_ok=True)
            link.symlink_to("/usr/lib/systemd/system/serial-getty@.service")
    selinux = etc / "selinux/config"
    if selinux.is_file():
        config = selinux.read_text()
        policy = re.search(r"^SELINUXTYPE=([\w-]+)$", config, re.MULTILINE)
        enabled = re.search(r"^SELINUX=(enforcing|permissive)$", config, re.MULTILINE)
        if policy and enabled:
            contexts = etc / "selinux" / policy[1] / "contexts/files/file_contexts"
            if not shutil.which("setfiles"):
                raise RuntimeError("Install host setfiles (policycoreutils) to label the SELinux rootfs")
            run("setfiles", "-F", "-r", root, contexts, root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--console", default="ttyS0")
    parser.add_argument("--custom-rpms")
    parser.add_argument("--owner-uid", type=int)
    parser.add_argument("--owner-gid", type=int)
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text())
    capability_line = next(
        line for line in Path("/proc/self/status").read_text().splitlines()
        if line.startswith("CapEff:")
    )
    if not int(capability_line.split()[1], 16) & (1 << 18):
        raise RuntimeError("RPM installroot needs CAP_SYS_CHROOT; configure sudo or a privileged build namespace")
    for filename, expected in config["inputs"].items():
        digest = hashlib.sha256(Path(filename).read_bytes()).hexdigest()
        if digest != expected:
            raise RuntimeError(f"Rootfs input changed, rerun build.sh: {filename}")
    check_execution(config["arch"])
    try:
        build_rootfs(args, config)
    except Exception:
        shutil.rmtree(Path(args.work).resolve() / "rpm-rootfs-staging", ignore_errors=True)
        raise


def build_rootfs(args, config):
    work = Path(args.work).resolve()
    stage = work / "rpm-rootfs-staging"
    result = work / "rpm-rootfs-result"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    root = stage / "root"
    (root / "var/tmp").mkdir(parents=True)
    (root / "var/lib/rpm").mkdir(parents=True)
    (root / "etc/rpm").mkdir(parents=True)
    (root / "etc/rpm/macros").write_text("%_dbpath /var/lib/rpm\n")
    repos = stage / "repos"
    shutil.copytree(config["repos_dir"], repos)
    if args.custom_rpms:
        custom = stage / "custom"
        custom.mkdir()
        packages = sorted(Path(args.custom_rpms).rglob("ecall-*.rpm"))
        if not packages:
            raise RuntimeError("The ecall dependency did not deploy its RPM")
        for package in packages:
            shutil.copy2(package, custom / package.name)
        run("createrepo_c", custom)
        (repos / "ecall.repo").write_text(
            "[server-built-ecall]\nname=Built ecall RPM\nenabled=1\ngpgcheck=0\npriority=1\n"
            f"baseurl={custom.as_uri()}\n"
        )
    dnf_config = stage / "dnf.conf"
    dnf_config.write_text(
        "[main]\ngpgcheck=1\ninstall_weak_deps=False\nkeepcache=True\n"
        "skip_if_unavailable=False\nbest=True\n"
    )
    env = os.environ.copy()
    # openEuler scriptlets expect execution inside the installed root.
    env.pop("RPM_NO_CHROOT_FOR_SCRIPTS", None)
    env["RPM_ETCCONFIGDIR"] = str(root)
    run("rpm", "--root", root, "--dbpath", "/var/lib/rpm", "--initdb", env=env)
    output = run(
        "dnf", "--noplugins", "-y", "-c", dnf_config,
        f"--installroot={root}", f"--forcearch={config['arch']}",
        f"--releasever={config['releasever']}", f"--setopt=reposdir={repos}",
        "install", *config["packages"], env=env,
    )
    if re.search(r"(scriptlet.*failed|Error in (PREIN|POSTIN|PREUN|POSTUN))", output, re.IGNORECASE):
        raise RuntimeError("RPM scriptlet failure, refusing to publish the rootfs")
    manifest = subprocess.check_output([
        "rpm", "--root", str(root), "--dbpath", "/var/lib/rpm", "-qa",
        "--qf", "%{NAME}-%{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}\n",
    ], env=env, text=True)
    installed = sorted(line for line in manifest.splitlines() if line)
    (stage / "rpms.txt").write_text("\n".join(installed) + "\n")
    (stage / "requested-packages.txt").write_text("\n".join(config["packages"]) + "\n")
    shutil.copyfile(args.config, stage / "inputs.json")
    downloaded = stage / "downloaded-rpms"
    downloaded.mkdir()
    if args.custom_rpms:
        for package in custom.glob("*.rpm"):
            shutil.copy2(package, downloaded / package.name)
    cache = root / "var/cache/dnf"
    for package in cache.rglob("*.rpm"):
        target = downloaded / package.name
        if target.exists():
            with target.open("rb") as left, package.open("rb") as right:
                if hashlib.file_digest(left, "sha256").digest() != hashlib.file_digest(right, "sha256").digest():
                    raise RuntimeError(f"Conflicting downloaded RPM filenames: {package.name}")
        shutil.copy2(package, target)
    if any(downloaded.iterdir()):
        run("createrepo_c", downloaded)
    shutil.rmtree(cache, ignore_errors=True)
    configure_system(root, args.console)
    run("mkfs.ext4", "-q", "-F", "-b", "4096", "-L", "openeuler-root",
        "-d", root, stage / "base.ext4", f"{config['size_mib']}M")
    run("e2fsck", "-fn", stage / "base.ext4")
    shutil.rmtree(root)
    shutil.rmtree(result, ignore_errors=True)
    stage.rename(result)
    if args.owner_uid is not None and args.owner_gid is not None:
        for directory, _, files in os.walk(result):
            os.chown(directory, args.owner_uid, args.owner_gid)
            for name in files:
                os.chown(Path(directory) / name, args.owner_uid, args.owner_gid, follow_symlinks=False)


if __name__ == "__main__":
    main()
