SUMMARY = "openEuler easy_shell debug client"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://ecall.c;beginline=1;endline=1;md5=fcab174c20ea2e2bc0be64b493708266"
SRC_URI = "file://ecall.spec"
S = "${WORKDIR}/ecall-source"

inherit server-local-component

python () {
    if d.getVar("SERVER_PROFILE") not in ("debug", "kasan"):
        raise bb.parse.SkipRecipe("ecall is only available for debug and kasan profiles")
}

do_compile() {
    "${SERVER_LINUX_CROSS}gcc" -O2 -Wall -Wextra -static -s -march=rv64gc -mabi=lp64d \
        "${S}/ecall.c" -o "${B}/ecall"
}

do_deploy() {
    install -d "${B}/rpm/tmp" "${DEPLOYDIR}/rpms"
    rpmbuild -bb --nodeps --target riscv64 \
        --define "_topdir ${B}/rpm" \
        --define "_tmppath ${B}/rpm/tmp" \
        --define "_sourcedir ${B}" \
        --define "_rpmdir ${DEPLOYDIR}/rpms" \
        --define "ecall_version ${PV}" \
        --define "_rpmformat 4" \
        --define "_binary_payload w9.gzdio" \
        "${WORKDIR}/ecall.spec"
}
