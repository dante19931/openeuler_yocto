# Sourced after the BitBake build directory has been selected.
host=$resources/spacemit-host
tee_image=$resources/firmware/spacemit-k3/tee.bin
k3_cross=$resources/toolchains/spacemit-linux/bin/riscv64-unknown-linux-gnu-
esos_bin=$resources/toolchains/spacemit-esos/spacemit-toolchain-elf-newlib-x86_64-v1.0.9/bin
opensbi_source=$(require_local_source SERVER_K3_OPENSBI_SOURCE "${SERVER_K3_OPENSBI_SOURCE:-}" Makefile)
uboot_source=$(require_local_source SERVER_K3_UBOOT_SOURCE "${SERVER_K3_UBOOT_SOURCE:-}" Makefile)
esos_source=$(require_local_source SERVER_K3_ESOS_SOURCE "${SERVER_K3_ESOS_SOURCE:-}" build_top.sh)
for input in "${k3_cross}gcc" "$host/bin/mkimage" "$tee_image" "$esos_bin/riscv64-unknown-elf-gcc"; do
    [[ -r $input ]] || { printf 'Missing bundled K3 input: %s\n' "$input" >&2; exit 2; }
done

stage_source() {
    local origin=$1 destination
    destination=$(realpath -m "$sources/$2")
    if [[ $destination != "$sources/$2" ]]; then
        printf 'Staging path must not resolve through a symlink: %s\n' "$sources/$2" >&2
        return 2
    fi
    if [[ $destination/ == "$origin/"* || $origin/ == "$destination/"* ]]; then
        printf 'Source and staging paths must be separate: %s and %s\n' "$origin" "$destination" >&2
        return 2
    fi
    shift 2
    rsync -a --delete --exclude=/.git --exclude=/oe-logs --exclude=/oe-workdir \
        "$@" "$origin/" "$destination/"
}

stage_source "$opensbi_source" opensbi
stage_source "$uboot_source" u-boot
stage_source "$esos_source" esos --exclude=/tools/toolchain
cat >> conf/local.conf <<EOF
EXTERNALSRC:pn-k3-opensbi = "$sources/opensbi"
EXTERNALSRC:pn-k3-u-boot = "$sources/u-boot"
EXTERNALSRC:pn-k3-esos = "$sources/esos"
K3_SDK_HOST = "$host"
K3_SDK_CROSS = "$k3_cross"
K3_HOST_TOOLS = "$resources/host"
K3_SDK_TEE = "$tee_image"
K3_ESOS_TOOLCHAIN_BIN = "$esos_bin"
K3_ESOS_EPOCH = "$(stat -c %Y "$esos_source/build_top.sh")"
EOF
