SUMMARY = "Bundled offline openEuler SP4 server filesystem"
LICENSE = "CLOSED"
inherit server-local-component

python () {
    for var in ("SERVER_ROOTFS_BASE", "SERVER_ROOTFS_RPMS"):
        path = d.getVar(var)
        if path:
            bb.parse.mark_dependency(d, path)
        if not path or not os.path.isfile(path):
            raise bb.parse.SkipRecipe("Missing local rootfs input: %s" % (path or var))
}

SRC_URI = "file://${SERVER_ROOTFS_BASE};unpack=0 file://${SERVER_ROOTFS_RPMS};unpack=0"
do_compile[noexec] = "1"

do_deploy() {
    install -d "${DEPLOYDIR}/rootfs"
    cp --reflink=auto --sparse=always "${SERVER_ROOTFS_BASE}" "${DEPLOYDIR}/rootfs/base.ext4"
    install -m0644 "${SERVER_ROOTFS_RPMS}" "${DEPLOYDIR}/rootfs/rpms.txt"
}
