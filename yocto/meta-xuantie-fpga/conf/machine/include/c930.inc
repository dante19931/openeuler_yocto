require conf/machine/include/riscv/tune-riscv.inc

MACHINEOVERRIDES =. "xuantie-c930:"
PREFERRED_PROVIDER_virtual/kernel = "linux-openeuler"
KBUILD_DEFCONFIG = "openeuler_defconfig"
