SUMMARY = "SpacemiT K3 U-Boot and SPL"
LICENSE = "GPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://Licenses/README;md5=2ca5f2c35c8cc335f0a19756634782f1"
inherit server-local-component
COMPATIBLE_MACHINE = "^spacemit-k3$"

do_configure() {
    export PATH="${K3_HOST_TOOLS}/usr/bin:${K3_SDK_HOST}/bin:$PATH"
    oe_runmake -C "${S}" ARCH=riscv CROSS_COMPILE="${K3_SDK_CROSS}" mrproper
    oe_runmake -C "${S}" ARCH=riscv CROSS_COMPILE="${K3_SDK_CROSS}" "${K3_UBOOT_DEFCONFIG}"
}

do_compile[depends] += "k3-opensbi:do_deploy"
do_compile() {
    export PATH="${K3_HOST_TOOLS}/usr/bin:${K3_SDK_HOST}/bin:$PATH"
    export PYTHONPATH="${K3_HOST_TOOLS}/usr/lib/python3/dist-packages"
    oe_runmake -C "${S}" ARCH=riscv CROSS_COMPILE="${K3_SDK_CROSS}" \
        OPENSBI="${DEPLOY_DIR_IMAGE}/firmware/fw_dynamic.bin" \
        TEE="${K3_SDK_TEE}" FSBL.bin u-boot.itb u-boot-env-default.bin
}

do_deploy() {
    install -d "${DEPLOYDIR}/firmware"
    for image in FSBL.bin u-boot.itb bootinfo_spinor.bin bootinfo_block.bin; do
        install -m 0644 "${S}/$image" "${DEPLOYDIR}/firmware/"
    done
    install -m 0644 "${S}/u-boot-env-default.bin" "${DEPLOYDIR}/firmware/env.bin"
}
