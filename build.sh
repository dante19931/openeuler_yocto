#!/usr/bin/env bash
set -eo pipefail

project=$(cd "$(dirname "$0")" && pwd)
resources=$project/resources
work=$(realpath -m "${SERVER_WORK_DIR:-$project/work/offline}")
machine=
profile=user
rt=0
task=virtual/server-bundle
while (($#)); do
    case "$1" in
        --product) machine=$2; shift ;;
        --profile) profile=$2; shift ;;
        --rt) rt=1 ;;
        --target) task=$2; shift ;;
        *) printf 'Unknown argument: %s\n' "$1" >&2; exit 2 ;;
    esac
    shift
done
if [[ ! $machine =~ ^[a-z0-9][a-z0-9-]*$ || ! -f $project/conf/products/$machine.conf ]]; then
    printf 'Select a known product with --product.\n' >&2
    exit 2
fi
source "$project/conf/products/$machine.conf"
case "$profile" in
    user|debug|kasan) ;;
    *) printf 'Unknown profile: %s\n' "$profile" >&2; exit 2 ;;
esac
case "$task" in
    parse|components|firmware|linux-openeuler|openeuler-server-rootfs|ecall|virtual/server-bundle) ;;
    *) printf 'Unknown build target: %s\n' "$task" >&2; exit 2 ;;
esac
source_config=${SERVER_SOURCES_CONFIG:-$project/conf/sources.local.conf}
if [[ -n ${SERVER_SOURCES_CONFIG:-} || -e $source_config ]]; then
    if [[ ! -f $source_config || ! -r $source_config ]]; then
        printf 'Cannot read local source configuration: %s\n' "$source_config" >&2
        exit 2
    fi
    source_config=$(realpath -e -- "$source_config")
    source "$source_config"
fi

require_local_source() {
    local name=$1 directory=$2 entry=$3
    if [[ $directory != /* || ! -r $directory/$entry ]]; then
        printf 'Set %s in %s to an absolute local source directory containing %s.\n' \
            "$name" "$source_config" "$entry" >&2
        return 2
    fi
    realpath -e -- "$directory"
}

linux_cross=${SERVER_LINUX_CROSS:-$default_linux_cross}
linux_source=
ecall_source=
if [[ $task = ecall ]]; then
    if [[ $profile = user ]]; then
        printf 'ecall is only available for debug and kasan profiles.\n' >&2
        exit 2
    fi
    ecall_source=$(require_local_source SERVER_ECALL_SOURCE "${SERVER_ECALL_SOURCE:-}" ecall.c)
fi
case "$task" in
    linux-openeuler|virtual/server-bundle)
        linux_source=$(require_local_source SERVER_LINUX_SOURCE "${SERVER_LINUX_SNAPSHOT:-${SERVER_LINUX_SOURCE:-}}" Makefile)
        ;;
esac
if [[ -n $linux_source || -n $ecall_source ]]; then
    if ! "${linux_cross}gcc" -dumpmachine >/dev/null; then
        printf 'Cannot run Linux cross compiler: %s\n' "${linux_cross}gcc" >&2
        exit 2
    fi
fi

poky=$resources/poky
read -r poky_revision < "$project/conf/poky.rev"
if [[ ! -f $poky/oe-init-build-env ]]; then
    printf 'Missing bundled Poky sources: %s\n' "$poky" >&2
    exit 2
fi
[[ $(git -C "$poky" rev-parse HEAD) == "$poky_revision" ]] || {
    printf 'Poky revision differs from %s\n' "$project/conf/poky.rev" >&2
    exit 2
}

build_profile=$profile
if [[ $rt = 1 ]]; then
    build_profile=rt-$profile
fi
sources=$work/sources/$machine/$build_profile
build_dir=$work/bitbake/$machine/$build_profile
mkdir -p "$sources" "$build_dir" "$work/host/usr/bin"
if [[ -x /usr/bin/python3.12 && ! -e $work/host/usr/bin/python3 ]]; then
    ln -s /usr/bin/python3.12 "$work/host/usr/bin/python3"
fi
export PATH="$work/host/usr/bin:$resources/host/usr/bin:$PATH" LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
rootfs_dir=$resources/rootfs/$rootfs_arch/$profile
rootfs_base=${SERVER_ROOTFS_BASE:-$rootfs_dir/base.ext4}
rootfs_rpms=${SERVER_ROOTFS_RPMS:-$rootfs_dir/rpms.txt}
if [[ $task = openeuler-server-rootfs || $task = components || $task = virtual/server-bundle ]]; then
    if [[ ! -r $rootfs_base || ! -r $rootfs_rpms ]]; then
        printf 'Missing offline rootfs or RPM manifest for %s: %s\n' "$profile" "$rootfs_dir" >&2
        exit 2
    fi
fi
rootfs_base=$(realpath -m "$rootfs_base")
rootfs_rpms=$(realpath -m "$rootfs_rpms")
source "$poky/oe-init-build-env" "$build_dir" >/dev/null
cat > conf/bblayers.conf <<EOF
BBPATH = "\${TOPDIR}"
BBFILES ?= ""
BBLAYERS = "$poky/meta $project/yocto/meta-openeuler-server $project/yocto/$bsp_layer"
EOF
cat > conf/local.conf <<EOF
MACHINE = "$machine"
TMPDIR = "$build_dir/tmp"
DEPLOY_DIR_IMAGE = "$build_dir/deploy/$machine"
DL_DIR = "$resources/downloads"
SSTATE_DIR = "$work/sstate"
SSTATE_MIRRORS = "file://.* file://$resources/sstate/PATH"
BB_NO_NETWORK = "1"
CONNECTIVITY_CHECK_URIS = ""
BB_NUMBER_THREADS = "2"
PARALLEL_MAKE = "-j ${SERVER_JOBS:-14}"
BB_GENERATE_MIRROR_TARBALLS = "0"
INHERIT += "externalsrc"
EXTERNALSRC_SYMLINKS = ""
SERVER_PROFILE = "$profile"
SERVER_RT = "$rt"
SERVER_RT_DEFCONFIG = "openeuler_rt_defconfig"
SERVER_LINUX_ARCH = "$linux_arch"
SERVER_LINUX_CROSS = "$linux_cross"
SERVER_HOST_PYTHON = "$(command -v python3)"
SERVER_HOST_BIN = "$resources/host/usr/bin"
SERVER_ROOTFS_BASE = "$rootfs_base"
SERVER_ROOTFS_RPMS = "$rootfs_rpms"
HOSTTOOLS += "bc bison cc cpio debugfs depmod dtc e2fsck flex mkfs.ext4 nproc openssl pahole rsync scons tar whoami"
EOF
if [[ -n $linux_source ]]; then
    printf 'EXTERNALSRC:pn-linux-openeuler = "%s"\n' "$linux_source" >> conf/local.conf
    if [[ -n ${SERVER_LINUX_BUILD:-} ]]; then
        printf 'EXTERNALSRC_BUILD:pn-linux-openeuler = "%s"\n' "$SERVER_LINUX_BUILD" >> conf/local.conf
    fi
fi

if [[ $task = parse ]]; then
    exec bitbake -p
fi
if [[ $task = ecall ]]; then
    printf 'EXTERNALSRC:pn-ecall = "%s"\nHOSTTOOLS += "rpmbuild"\n' "$ecall_source" >> conf/local.conf
    bitbake -c deploy ecall
    mkdir -p "$project/out/$machine/$build_profile/rpms"
    cp -a "$build_dir/deploy/$machine/rpms/." "$project/out/$machine/$build_profile/rpms/"
    printf 'Output: %s\n' "$project/out/$machine/$build_profile/rpms/"
    exit
fi
if [[ -n $bsp_setup && $task != openeuler-server-rootfs && $task != linux-openeuler ]]; then
    source "$project/scripts/$bsp_setup"
fi
if [[ $task = components ]]; then
    exec bitbake -c deploy "${bsp_components[@]}" openeuler-server-rootfs
fi
if [[ $task = firmware ]]; then
    (( ${#bsp_components[@]} > 0 )) || { printf 'No firmware tasks registered for %s\n' "$machine" >&2; exit 2; }
    exec bitbake -c deploy "${bsp_components[@]}"
fi
bitbake -c deploy "$task"
if [[ $task = virtual/server-bundle ]]; then
    mkdir -p "$project/out/$machine/$build_profile"
    cp -a --reflink=auto "$build_dir/deploy/$machine/bundle/." "$project/out/$machine/$build_profile/"
    printf 'Output: %s\n' "$project/out/$machine/$build_profile"
fi
