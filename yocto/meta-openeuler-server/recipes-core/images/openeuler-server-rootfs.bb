SUMMARY = "openEuler server filesystem from an image or RPM repositories"
LICENSE = "CLOSED"
inherit server-local-component
SERVER_ROOTFS_MODE ?= "prebuilt"
SERVER_ROOTFS_TOOLS ?= "native"
SERVER_ROOTFS_BUILD_ECALL ?= "0"

python () {
    mode = d.getVar("SERVER_ROOTFS_MODE")
    variables = ("SERVER_ROOTFS_BASE", "SERVER_ROOTFS_RPMS")
    if mode != "prebuilt":
        variables = ("SERVER_ROOTFS_CONFIG",)
    for var in variables:
        path = d.getVar(var)
        if path:
            bb.parse.mark_dependency(d, path)
        if not path or not os.path.isfile(path):
            raise bb.parse.SkipRecipe("Missing local rootfs input: %s" % (path or var))
    uris = ["file://%s;unpack=0" % d.getVar(var) for var in variables]
    if mode != "prebuilt":
        uris.append("file://%s/scripts/assemble-rpm-rootfs.py" % d.getVar("SERVER_PROJECT_DIR"))
        if d.getVar("SERVER_ROOTFS_TOOLS") == "native":
            d.appendVarFlag("do_compile", "depends",
                " dnf-native:do_populate_sysroot rpm-native:do_populate_sysroot"
                " createrepo-c-native:do_populate_sysroot e2fsprogs-native:do_populate_sysroot")
        else:
            d.appendVar("HOSTTOOLS", " dnf rpm createrepo_c")
        if d.getVar("SERVER_ROOTFS_RUNNER") == "sudo":
            d.appendVar("HOSTTOOLS", " sudo")
        if d.getVar("SERVER_ROOTFS_BUILD_ECALL") == "1":
            d.appendVarFlag("do_compile", "depends", " ecall:do_deploy")
    d.setVar("SRC_URI", " ".join(uris))
    if mode == "prebuilt":
        d.setVarFlag("do_compile", "noexec", "1")
    else:
        d.delVarFlag("do_compile", "noexec")
    if mode == "online":
        d.setVarFlag("do_compile", "network", "1")
    else:
        d.delVarFlag("do_compile", "network")
}

HOSTTOOLS_NONFATAL += "setfiles"
EXTRANATIVEPATH += "python3-native"

do_compile() {
    set --
    if [ "${SERVER_ROOTFS_BUILD_ECALL}" = "1" ]; then
        set -- --custom-rpms "${DEPLOY_DIR_IMAGE}/rpms"
    fi
    if [ "${SERVER_ROOTFS_RUNNER}" = "sudo" ]; then
        sudo -n -E env PATH="$PATH" PSEUDO_DISABLED=1 \
            "${SERVER_HOST_PYTHON}" "${WORKDIR}/assemble-rpm-rootfs.py" \
            --config "${SERVER_ROOTFS_CONFIG}" --work "${B}" --console "${SERVER_ROOTFS_CONSOLE}" \
            --owner-uid "$(id -u)" --owner-gid "$(id -g)" "$@"
    else
        "${SERVER_HOST_PYTHON}" "${WORKDIR}/assemble-rpm-rootfs.py" \
            --config "${SERVER_ROOTFS_CONFIG}" --work "${B}" --console "${SERVER_ROOTFS_CONSOLE}" "$@"
    fi
}

do_deploy() {
    install -d "${DEPLOYDIR}/rootfs"
    if [ "${SERVER_ROOTFS_MODE}" = prebuilt ]; then
        cp --reflink=auto --sparse=always "${SERVER_ROOTFS_BASE}" "${DEPLOYDIR}/rootfs/base.ext4"
        install -m0644 "${SERVER_ROOTFS_RPMS}" "${DEPLOYDIR}/rootfs/rpms.txt"
    else
        cp --reflink=auto --sparse=always "${B}/rpm-rootfs-result/base.ext4" "${DEPLOYDIR}/rootfs/base.ext4"
        install -m0644 "${B}/rpm-rootfs-result/rpms.txt" "${DEPLOYDIR}/rootfs/rpms.txt"
        install -m0644 "${B}/rpm-rootfs-result/requested-packages.txt" "${DEPLOYDIR}/rootfs/"
        install -m0644 "${B}/rpm-rootfs-result/inputs.json" "${DEPLOYDIR}/rootfs/"
        cp -a "${B}/rpm-rootfs-result/downloaded-rpms" "${DEPLOYDIR}/rootfs/"
    fi
}
