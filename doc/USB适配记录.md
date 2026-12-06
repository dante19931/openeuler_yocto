# K3 USB 适配记录（openEuler 6.6）

## 目标与状态

为 K3 CoM260 增加外接 U 盘能力（USB2/USB3 host）。当前已完成：

- USB2 PHY：`spacemit,k3-usb2-phy`；
- USB3 PHY：`spacemit,k3-usb3-phy`（含 combo PHY/Type-C 方向开关）；
- DWC3 glue：`spacemit,k1-dwc3`；
- DTS：`usb2_host`、`usb3_portb` 及对应 PHY；
- 配置：`USB_DWC3=y`、`PHY_SPACEMIT_* = y`、`USB_DWC3_SPACEMIT=y`。

实机结果：DWC3 glue + xHCI 注册成功：

```text
xhci-hcd xhci-hcd.0.auto: Host supports USB 3.0 SuperSpeed
usb usb1: Product: xHCI Host Controller
usb usb2: Product: xHCI Host Controller
```

外接 U 盘热插拔/挂载测试待补（需要板卡上电并插 U 盘）。

## 代码组成（patch 0002）

| 文件 | 作用 |
| --- | --- |
| `drivers/phy/spacemit/phy-k1-usb2.c` | K1/K3 USB2 PHY |
| `drivers/phy/spacemit/phy-k3-usb3.c` | K3 USB3/Combo PHY |
| `drivers/usb/dwc3/dwc3-spacemit.c` | DWC3 glue：时钟/复位 + populate `snps,dwc3` |
| `drivers/phy/spacemit/Kconfig` / `Makefile` | PHY 配置入口 |
| `drivers/usb/dwc3/Kconfig` / `Makefile` | glue 配置入口 |
| `arch/riscv/boot/dts/spacemit/k3.dtsi` | USB2 host、USB3 portb、U2/U3 PHY、APB spare syscon |
| `arch/riscv/boot/dts/spacemit/k3-com260.dts` | 板级使能 |
| `arch/riscv/configs/openeuler_defconfig` | USB/PHY/glue 配置 |

## 关键适配点（6.18 → 6.6）

1. **USB3 PHY 的 `of_xlate` 签名**
   - 6.18 使用 `const struct of_phandle_args *`；
   - 6.6 的 `phy_ops.of_xlate` 是非 const，增加一个兼容 wrapper，避免改核心。

2. **PHY `.disconnect` 回调**
   - 6.6 `struct phy_ops` 没有 `.disconnect`，删除该回调。

3. **DWC3 需要 glue，不能只写裸 `snps,dwc3`**
   - 裸节点不会按 `bus_early/ref/suspend` 取时钟，导致时钟 enable count 为 0、
     控制器读不到 GSNPSID（报 `not a DesignWare USB3 DRD Core`）；
   - 采用“父节点 `spacemit,k1-dwc3` + 子节点 `snps,dwc3`”：
     - 父节点 glue 负责 `clk_bulk_get_all` + `reset_control_deassert`；
     - 父节点 `of_platform_populate` 创建子设备；
     - 子节点 `snps,dwc3` 由 DWC3 核心 probe。

4. **子节点 reg 翻译**
   - 父节点必须有 `#address-cells = <1>`、`#size-cells = <1>`、`ranges;`；
   - 子节点写成 `reg = <0x81400000 0x10000>;`，否则报 `missing memory resource`。

5. **6.6 的 `platform_driver.remove` 返回 `int`**
   - glue 的 remove 返回 `int` 并 `return 0`。

## 构建方法

```bash
cd /path/to/kernel
git checkout 45113e0c7f31
git apply /path/to/open-euler_build/patches/0001-k3-ufs-6.6.patch
git apply /path/to/open-euler_build/patches/0002-k3-usb-6.6.patch

./scripts/config --enable USB_DWC3
./scripts/config --enable PHY_SPACEMIT_K1_USB2
./scripts/config --enable PHY_SPACEMIT_K3_USB3
./scripts/config --enable USB_DWC3_SPACEMIT
./scripts/config --disable TYPEC      # PHY 为 y 时避免 TYPEC=m 冲突
make ARCH=riscv CROSS_COMPILE=riscv64-linux-gnu- olddefconfig
make ARCH=riscv CROSS_COMPILE=riscv64-linux-gnu- LOCALVERSION= -j$(nproc) Image dtbs
```

内核与模块必须用同一 `.config` 一起构建；只重编 Image 会导致
`disagrees about version of symbol module_layout`。

## 验证

```bash
lsblk
dmesg | grep -i -E 'dwc3|usb3|xhci'
cat /sys/kernel/debug/clk/clk_summary | grep -i usb
```

看到 `xHCI Host Controller` 后，插入 U 盘应出现 `sdb`（UFS 为 `sda`），
再 `mount /dev/sdb1 /mnt` 读写验证。
