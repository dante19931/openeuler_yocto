SUMMARY = "K3 openEuler server partition images"
LICENSE = "CLOSED"
inherit server-local-component
PROVIDES += "virtual/server-bundle"
COMPATIBLE_MACHINE = "^spacemit-k3$"
SERVER_ROOTFS_MODE ?= "prebuilt"
SRC_URI = "file://package-k3.py file://k3-pico-ufs.json file://k3-com260-ufs.json"
do_compile[noexec] = "1"
do_deploy[depends] += "linux-openeuler:do_deploy k3-opensbi:do_deploy k3-u-boot:do_deploy k3-esos:do_deploy openeuler-server-rootfs:do_deploy"
do_deploy() {
    install -d "${DEPLOYDIR}/bundle"
    "${SERVER_HOST_PYTHON}" "${WORKDIR}/package-k3.py" "${MACHINE}" "${SERVER_PROFILE}" "${DEPLOY_DIR_IMAGE}" "${DEPLOYDIR}/bundle" "${SERVER_ROOTFS_MODE}"
}
