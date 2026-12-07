#!/usr/bin/env python3
"""Build K3 UFS partition images without mounting filesystems."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(*command):
    subprocess.run(command, check=True)


def exists_in_image(image, path):
    result = subprocess.run(
        ["debugfs", "-R", f"stat {path}", image],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    )
    return result.stdout.startswith("Inode:")


def read_image_file(image, path):
    return subprocess.check_output(
        ["debugfs", "-R", f"cat {path}", image], text=True, stderr=subprocess.DEVNULL
    )


def module_labels(image, directory):
    config = read_image_file(image, "/etc/selinux/config")
    policy = re.search(r"^SELINUXTYPE=([\w-]+)$", config, re.MULTILINE)
    if not policy:
        return {}
    contexts = read_image_file(
        image, f"/etc/selinux/{policy[1]}/contexts/files/file_contexts"
    )
    labels = {}
    for name, pattern in {
        "module": "/usr/lib/modules(/.*)?",
        "metadata": "/usr/lib/modules/[^/]+/modules\\..+",
    }.items():
        for line in contexts.splitlines():
            fields = line.split()
            if fields and fields[0] == pattern:
                value = directory / name
                value.write_bytes(fields[-1].encode() + b"\0")
                labels[name] = value
                break
        else:
            raise RuntimeError(f"Missing SELinux file context for {pattern}")
    return labels


def populate_rootfs(base, image, modules, profile):
    run("cp", "--reflink=auto", "--sparse=always", base, image)
    with tempfile.TemporaryDirectory() as scratch:
        directory = Path(scratch)
        labels = module_labels(image, directory)
        commands = []
        if not exists_in_image(image, "/usr/lib/modules"):
            commands.append("mkdir /usr/lib/modules")
            if labels:
                commands.append(f'ea_set -f "{labels["module"]}" /usr/lib/modules security.selinux')
        for path in sorted(modules.rglob("*")):
            relative = path.relative_to(modules.parent)
            target = f"/usr/lib/{relative}"
            if path.is_dir():
                commands.append(f"mkdir {target}")
            elif path.is_file() and not path.is_symlink():
                commands.append(f'write "{path}" {target}')
            else:
                continue
            if labels:
                label = "metadata" if len(relative.parts) == 3 and path.name.startswith("modules.") else "module"
                commands.append(f'ea_set -f "{labels[label]}" {target} security.selinux')
        if profile == "user" and exists_in_image(image, "/usr/bin/ecall"):
            commands.append("rm /usr/bin/ecall")
        batch = directory / "debugfs.commands"
        batch.write_text("\n".join(commands) + "\n")
        result = subprocess.run(
            ["debugfs", "-w", "-f", batch, image],
            text=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True,
        )
    errors = [line for line in result.stderr.splitlines() if not line.startswith("debugfs ")]
    if errors:
        raise RuntimeError("\n".join(errors))
    run("e2fsck", "-fn", image)


def build_bootfs(kernel, layout, output, release):
    boot_part = layout["boot_part"]
    root_part = layout["root_part"]
    dtb = layout["dtb"]
    kernel_name = f"vmlinuz-{release}"
    dtb_dir = f"spacemit/{release}"
    boot = (
        f"if scsi scan && part uuid scsi 0:{root_part} k3_root_guid && "
        f"load scsi 0:{boot_part} ${{kernel_addr_r}} {kernel_name} && "
        f"load scsi 0:{boot_part} ${{fdt_addr_r}} {dtb_dir}/{dtb}; then "
        "setenv bootargs console=ttyS0,115200n8 earlycon=sbi "
        "root=PARTUUID=${k3_root_guid} rootfstype=ext4 rootwait rw; "
        "booti ${kernel_addr_r} - ${fdt_addr_r}; fi"
    )

    config = (kernel / "config").read_text().splitlines()
    required = [
        "CONFIG_EFI_PARTITION=y", "CONFIG_EXT4_FS=y", "CONFIG_BLK_DEV_SD=y",
        "CONFIG_DEVTMPFS_MOUNT=y", "CONFIG_SCSI_UFS_SPACEMIT_K3=y",
    ]
    for option in required:
        if option not in config:
            raise RuntimeError(f"Direct UFS root requires {option}")

    with tempfile.TemporaryDirectory() as directory:
        stage = Path(directory)
        (stage / dtb_dir).mkdir(parents=True)
        shutil.copyfile(kernel / "Image", stage / kernel_name)
        shutil.copyfile(kernel / dtb, stage / dtb_dir / dtb)
        (stage / "env_k3.txt").write_text(
            f"knl_name={kernel_name}\ndtb_dir={dtb_dir}\nramdisk_combo=-\nbootcmd={boot}\n"
        )
        # The command can also be run from the U-Boot console for one-time bring-up.
        (output / "uboot-boot.txt").write_text(boot + "\n")
        size = f"{layout['boot_mib']}M"
        run("mkfs.ext4", "-q", "-F", "-b", "4096", "-L", "bootfs",
            "-d", stage, output / "bootfs.img", size)
        run("e2fsck", "-fn", output / "bootfs.img")


def checksums(output):
    with (output / "SHA256SUMS").open("w") as manifest:
        for path in sorted(output.rglob("*")):
            if path.is_file() and path.name != "SHA256SUMS":
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                manifest.write(f"{digest}  {path.relative_to(output)}\n")


def main():
    _, machine, profile, deployed, destination, rootfs_mode = sys.argv
    if rootfs_mode not in {"prebuilt", "offline", "online"}:
        raise RuntimeError(f"Unexpected rootfs mode: {rootfs_mode}")
    deployed = Path(deployed)
    output = Path(destination)
    layout_path = Path(__file__).with_name(f"{machine}-ufs.json")
    layout = json.loads(layout_path.read_text())
    kernel = deployed / "kernel"
    release = (kernel / "kernel.release").read_text().strip()
    if not re.fullmatch(r"[\w.+-]+", release):
        raise RuntimeError("Unexpected kernel version")
    modules = kernel / "lib/modules"
    if not (modules / release / "modules.dep").is_file():
        raise RuntimeError("Kernel module metadata is missing")
    populate_rootfs(deployed / "rootfs/base.ext4", output / "rootfs.img", modules, profile)
    build_bootfs(kernel, layout, output, release)
    shutil.copytree(deployed / "firmware", output / "firmware", dirs_exist_ok=True)
    rpm_list = deployed / "rootfs/rpms.txt"
    if rpm_list.is_file():
        shutil.copyfile(rpm_list, output / "rpms.txt")
    (output / "manifest.json").write_text(json.dumps({
        "machine": machine,
        "profile": profile,
        "kernelrelease": release,
        "layout": layout,
        "rootfs": "existing-image" if rootfs_mode == "prebuilt" else "dnf-installroot",
        "rootfs_mode": rootfs_mode,
    }, indent=2) + "\n")
    checksums(output)


if __name__ == "__main__":
    main()
