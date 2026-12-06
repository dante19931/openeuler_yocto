SUMMARY = "openEuler SP4 kernel from the local integration tree"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=6bc538ed5bd9a7fc9398086aedcd7e46"
PROVIDES += "virtual/kernel"
SERVER_KERNEL_SUFFIX ?= "-${@'rt-' if d.getVar('SERVER_RT') == '1' else ''}${SERVER_PROFILE}"
inherit server-local-component

SRC_URI = "file://user.cfg file://debug.cfg file://kasan.cfg"
SERVER_VENDOR_CONFIG ?= ""
SERVER_BOARD_CONFIG ?= ""
SERVER_KERNEL_IMAGE ?= "Image"
SERVER_KERNEL_IMAGE_PATH ?= "arch/${SERVER_LINUX_ARCH}/boot/${SERVER_KERNEL_IMAGE}"
SERVER_BOOT_DTB ?= "${@os.path.basename(d.getVar('KERNEL_DEVICETREE') or '')}"
SERVER_DTB_TARGET ?= "${@'dtbs' if d.getVar('KERNEL_DEVICETREE') else ''}"
SERVER_KERNEL_MAKE = "ARCH=${SERVER_LINUX_ARCH} CROSS_COMPILE=${SERVER_LINUX_CROSS} O=${B} LOCALVERSION="
do_configure() {
    export PATH="${SERVER_HOST_BIN}:$PATH"
    base="${KBUILD_DEFCONFIG}"
    if [ "${SERVER_RT}" = 1 ]; then
        base="${SERVER_RT_DEFCONFIG}"
    fi
    [ -f "${S}/arch/${SERVER_LINUX_ARCH}/configs/$base" ] || bbfatal "Missing kernel config $base for ${MACHINE}"
    oe_runmake -C "${S}" ${SERVER_KERNEL_MAKE} "$base"
    case "${SERVER_PROFILE}" in
        user) set -- "${WORKDIR}/user.cfg" ;;
        debug) set -- "${WORKDIR}/debug.cfg" ;;
        kasan) set -- "${WORKDIR}/debug.cfg" "${WORKDIR}/kasan.cfg" ;;
    esac
    "${S}/scripts/kconfig/merge_config.sh" -m -O "${B}" "${B}/.config" ${SERVER_VENDOR_CONFIG} ${SERVER_BOARD_CONFIG} "$@"
    "${S}/scripts/config" --file "${B}/.config" --set-str LOCALVERSION "${SERVER_KERNEL_SUFFIX}"
    oe_runmake -C "${S}" ${SERVER_KERNEL_MAKE} olddefconfig
    if [ "${SERVER_RT}" = 1 ]; then
        grep -qx 'CONFIG_PREEMPT_RT=y' "${B}/.config" || bbfatal "PREEMPT_RT did not resolve"
    fi
    if [ "${SERVER_PROFILE}" = kasan ]; then
        grep -qx 'CONFIG_KASAN=y' "${B}/.config" || bbfatal "KASAN did not resolve"
    fi
    if [ "${SERVER_PROFILE}" = user ]; then
        grep -qx '# CONFIG_USB_SUPPORT is not set' "${B}/.config" || bbfatal "USB support is enabled"
    fi
}

do_compile() {
    export PATH="${SERVER_HOST_BIN}:$PATH"
    oe_runmake -C "${S}" ${SERVER_KERNEL_MAKE} "${SERVER_KERNEL_IMAGE}" ${SERVER_DTB_TARGET} modules
}

do_deploy() {
    export PATH="${SERVER_HOST_BIN}:$PATH"
    install -d "${DEPLOYDIR}/kernel"
    install -m0644 "${B}/${SERVER_KERNEL_IMAGE_PATH}" "${DEPLOYDIR}/kernel/${SERVER_KERNEL_IMAGE}"
    if [ -n "${KERNEL_DEVICETREE}" ]; then
        install -m0644 "${B}/arch/${SERVER_LINUX_ARCH}/boot/dts/${KERNEL_DEVICETREE}" "${DEPLOYDIR}/kernel/${SERVER_BOOT_DTB}"
    fi
    install -m0644 "${B}/include/config/kernel.release" "${DEPLOYDIR}/kernel/"
    install -m0644 "${B}/.config" "${DEPLOYDIR}/kernel/config"
    oe_runmake -C "${S}" ${SERVER_KERNEL_MAKE} INSTALL_MOD_PATH="${DEPLOYDIR}/kernel" INSTALL_MOD_STRIP=1 modules_install
    find "${DEPLOYDIR}/kernel/lib/modules" -maxdepth 2 -type l -name build -delete
    find "${DEPLOYDIR}/kernel/lib/modules" -maxdepth 2 -type l -name source -delete
}
