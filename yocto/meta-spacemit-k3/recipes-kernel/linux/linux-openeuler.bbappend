FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:spacemit-k3 = " file://spacemit-k3.cfg"
SERVER_VENDOR_CONFIG:spacemit-k3 = "${WORKDIR}/spacemit-k3.cfg"
