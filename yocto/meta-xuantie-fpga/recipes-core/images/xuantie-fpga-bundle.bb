SUMMARY = "XuanTie FPGA deployment entry"
LICENSE = "CLOSED"
inherit server-local-component
COMPATIBLE_MACHINE = "^c930-fpga$"
PROVIDES += "virtual/server-bundle"
do_compile() {
    bbfatal "Supply the C930 FPGA firmware, DTB and loader configuration before deployment"
}
