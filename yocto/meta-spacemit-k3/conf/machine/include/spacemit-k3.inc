require conf/machine/include/riscv/tune-riscv.inc
MACHINEOVERRIDES =. "spacemit-k3:"
PREFERRED_PROVIDER_virtual/kernel = "linux-openeuler"
KBUILD_DEFCONFIG = "openeuler_defconfig"
K3_UBOOT_DEFCONFIG ?= "k3_defconfig"
K3_OPENSBI_PLATFORM ?= "generic"
K3_OPENSBI_DEFCONFIG ?= "k3_defconfig"
PREFERRED_PROVIDER_virtual/server-bundle = "spacemit-k3-bundle"
SERVER_KERNEL_SUFFIX = "-k3-${@'rt-' if d.getVar('SERVER_RT') == '1' else ''}${SERVER_PROFILE}"
