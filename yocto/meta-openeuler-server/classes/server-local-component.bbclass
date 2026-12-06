inherit deploy nopackages
INHIBIT_DEFAULT_DEPS = "1"
PACKAGE_ARCH = "${MACHINE_ARCH}"
do_install[noexec] = "1"
addtask deploy after do_compile before do_build
