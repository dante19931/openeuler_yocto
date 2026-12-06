SUMMARY = "SpacemiT K3 ESOS firmware"
LICENSE = "CLOSED"
inherit server-local-component
COMPATIBLE_MACHINE = "^spacemit-k3$"

do_compile() {
    export PATH="${K3_HOST_TOOLS}/usr/bin:${K3_SDK_HOST}/bin:$PATH"
    export SOURCE_DATE_EPOCH="${K3_ESOS_EPOCH}"
    export RTT_EXEC_PATH="${K3_ESOS_TOOLCHAIN_BIN}"
    [ -x "$RTT_EXEC_PATH/riscv64-unknown-elf-gcc" ] || bbfatal "Missing bundled ESOS toolchain at $RTT_EXEC_PATH"
    cd "${S}"
    mkdir -p bsp/spacemit .env/packages tools
    printf '%s\n' 'export TOP_TARGET_CHIP=rt24' > bsp/spacemit/.esos_top.config
    touch .env/packages/Kconfig bsp/spacemit/rtconfig.h
    bash ./build_top.sh
    [ -s bsp/spacemit/esos.itb ] || bbfatal "ESOS build did not produce its FIT image"
}

do_deploy() {
    install -Dm0644 "${S}/bsp/spacemit/esos.itb" "${DEPLOYDIR}/firmware/esos.itb"
}
