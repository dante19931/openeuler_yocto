SUMMARY = "SpacemiT K3 OpenSBI"
LICENSE = "BSD-2-Clause"
LIC_FILES_CHKSUM = "file://COPYING.BSD;md5=42dd9555eb177f35150cf9aa240b61e5"
inherit server-local-component
COMPATIBLE_MACHINE = "^spacemit-k3$"

do_compile() {
    export PATH="${K3_SDK_HOST}/bin:$PATH"
    oe_runmake -C "${S}" O="${B}" CROSS_COMPILE="${K3_SDK_CROSS}" \
        PLATFORM="${K3_OPENSBI_PLATFORM}" PLATFORM_DEFCONFIG="${K3_OPENSBI_DEFCONFIG}"
}

do_deploy() {
    install -d "${DEPLOYDIR}/firmware"
    for image in fw_dynamic.bin fw_dynamic.itb fw_dynamic.elf; do
        install -m 0644 "${B}/platform/${K3_OPENSBI_PLATFORM}/firmware/$image" "${DEPLOYDIR}/firmware/"
    done
}
