# SpacemiT K3 Pico-ITX 适配 openEuler 24.03 LTS SP4 总结

> 目标：在 K3 Pico-ITX 上从 UFS 启动 openEuler 6.6，打通 UFS、USB Host，并把分区调整为
> `ESP 256M + bootfs 1G + rootfs 剩余`，rootfs 在线扩容到整分区。
>
> 适用范围：SpacemiT K3 Pico-ITX（K3 CoM260 的代码基础），UFS 为 4K 逻辑扇区。
> 文中命令均在实机验证过；涉及写盘、改分区的操作请先备份。

---

## 1. 硬件与启动链路

| 项目 | 实机情况 |
|---|---|
| 板卡 | SpacemiT K3 Pico-ITX |
| SoC | SpacemiT K3 |
| UFS | YMTC YMUS8B5TH1A1C1，119.2 GiB |
| UFS 逻辑扇区 | **4096 字节**（不是 512） |
| 启动固件 | SPI NOR 中的 U-Boot 2022.10 |
| 启动方式 | U-Boot 从 UFS 的 `bootfs` 分区加载 kernel/initramfs/DTB |
| 串口 | ttyS0，115200 8N1 |
| 系统 | openEuler 24.03 LTS SP4，kernel 6.6.0-159.4.10.164.oe2403sp4.riscv64 |

Pico 原厂分区只有 3 个：

```text
sda1  256M  ESP(vfat)
sda2  256M  bootfs(ext4)
sda3  118.7G rootfs(ext4)
```

U-Boot 使用 GPT 中的 **PARTUUID** 定位分区，关键环境变量：

```text
bootfs_part=2
bootfs_guid=<bootfs 分区 PARTUUID>
rootfs_guid=<rootfs 分区 PARTUUID>
```

因此重分区时**必须保留 sda2/sda3 的 PARTUUID**，否则 U-Boot 找不到根文件系统。

---

## 2. 内核与 DTS 适配

### 2.1 Pico 板级 DTS

文件：`arch/riscv/boot/dts/spacemit/k3-pico.dts`

主要修改：

```dts
/ {
    model = "SpacemiT K3 Pico-ITX";
    compatible = "spacemit,k3-pico-itx", "spacemit,k3";
};
```

- 删除 PMIC 下对 `aux_5v` 的 `vcc_sys-supply` 依赖（`aux_5v` 本身 disabled，保留会导致 regulator 依赖异常）。
- 以太网 PHY 节点改为 `ethernet-phy@1`，compatible 增加 `ethernet-phy-ieee802.3-c22`。
- 显式 enable：
  - `&ufshc`
  - `&usb2_host`、`&usb2_host_u2phy`
  - `&usb3_portb`、`&usb3_portb_u2phy`、`&usb3_portb_u3phy`
  - `&usb3_porta`、`&usb3_portc`、`&usb3_portd` 及其 U2/U3 PHY

### 2.2 USB 控制器补齐

本地 `arch/riscv/boot/dts/spacemit/k3.dtsi` 原来只有：

- `usb2_host`：USB2 Hub（FE1.1S）
- `usb3_portb`：M.2，仅 USB2 PHY

Pico 实际有 A/B/C/D 四个 USB3 控制器。已补：

| 端口 | 用途 | 控制器地址 | PHY |
|---|---|---|---|
| A | Type-C OTG | `cad00000` | U2 `cad20000` + U3 `cad30000` |
| B | M.2 B Key | `81400000` | 仅 U2 |
| C | Bluetooth RTL8852BE | `81700000` | 仅 U2 `81800000` |
| D | Type-C / DP / Power | `81a00000` | U2 `81b00000` + U3 `82100000` |

采用与 portb 相同的结构：

```dts
usb3_porta: usb3@cad00000 {
    compatible = "spacemit,k1-dwc3";
    ...
    dwc3@cad00000 {
        compatible = "snps,dwc3";
        ...
    };
};
```

注意：

- 父节点必须是 `spacemit,k1-dwc3`，由 `dwc3-spacemit.c` 负责时钟、复位、populate 子节点。
- 子节点必须是 `snps,dwc3`。
- 缺少子节点时，DWC3 不会 probe。
- 当前为 **host-only**；Type-C role-switch（FUSB301/ANX7447）和 RTL8852BE 蓝牙尚未接入。

### 2.3 启动参数

Pico bootfs 的 `env_k3.txt` 使用字段：

```text
knl_name=vmlinuz-6.6.0-159.4.10.164.oe2403sp4.riscv64
ramdisk_name=initramfs-6.6.0-159.4.10.164.oe2403sp4.riscv64.img
dtb_dir=spacemit/6.6.0-159.4.10.164.oe2403sp4.riscv64
ramdisk_addr=0x130000000
loglevel=8
commonargs=setenv bootargs plymouth.prefer-fbcon plymouth.ignore-serial-consoles splash
```

DTB 文件名必须是 U-Boot 能匹配的 `k3-pico-itx.dtb`，放在：

```text
spacemit/6.6.0-159.4.10.164.oe2403sp4.riscv64/k3-pico-itx.dtb
```

U-Boot 会自行追加：

```text
root=PARTUUID=<rootfs_guid> bootfs=PARTUUID=<bootfs_guid>
```

不能写死 CoM260 的 `scsi 0:7` / `/dev/sda8`。

---

## 3. 分区扩容（重点）

### 3.1 目标布局

```text
sda1  256M   ESP
sda2  1G     bootfs
sda3  117.9G rootfs（剩余全部）
```

4K 扇区下的数值：

| 分区 | start（4K 扇区） | size（4K 扇区） | 说明 |
|---|---:|---:|---|
| sda1 | 3072 | 65536 | 12MiB 开始，256M |
| sda2 | 68608 | 262144 | 1G |
| sda3 | 330752 | 30915551 | 到最后一个可用扇区 |

磁盘总扇区：`31246336`。

### 3.2 为什么要重建 GPT

原布局中 sda2 只有 256M，sda3 紧跟在 68608+65536=134144 扇区。<br>
要把 sda2 扩到 1G，sda3 的起始位置必须后移到 330752，**不能只改分区大小**，必须重建 GPT 并重新刷 rootfs。

### 3.3 操作步骤

> 板端只有 `fdisk`/`sfdisk`，没有 `sgdisk`/`parted`。以下使用 `sfdisk`。

#### 步骤 1：备份 GPT 和 bootfs

在 Linux 侧或板端：

```bash
dd if=/dev/sda of=pico-gpt-backup.img bs=1M count=16
dd if=/dev/sda2 of=pico-bootfs-backup.img bs=1M
```

#### 步骤 2：确认扇区大小

```bash
blockdev --getss /dev/sda
# 输出 4096

fdisk -l /dev/sda
```

#### 步骤 3：用 sfdisk 重建 GPT

`start` / `size` 的单位是 **4K 扇区**。

```bash
printf 'label: gpt\n'
printf 'label-id: 73347CA0-4AA6-4AF8-93BE-0522F00A352D\n'
printf 'start=3072, size=65536, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name="ESP"\n'
printf 'start=68608, size=262144, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name="bootfs"\n'
printf 'start=330752, size=30915551, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name="rootfs"\n' \
| sfdisk --force /dev/sda
```

说明：

- `--force`：rootfs 正挂载在 sda3，sfdisk 会拒绝操作；`--force` 强制写入。
- 写入后内核会报：

```text
Re-reading the partition table failed.: Device or resource busy
The kernel still uses the old table. The new table will be used at the next reboot.
```

这是正常的，**必须重启**后新表才生效。

#### 步骤 4：恢复 PARTUUID

重建 GPT 会生成新的分区 UUID，必须恢复原值：

```bash
sfdisk --part-uuid /dev/sda 1 e0a9740c-c44d-44b0-b2f7-7604fe9d8389
sfdisk --part-uuid /dev/sda 2 4e2b4e3a-7d0f-451b-a0be-64fdb4edb93f
sfdisk --part-uuid /dev/sda 3 1ae9d614-e071-4cf7-98e6-7957a1a3e81d
```

确认：

```bash
sfdisk -l /dev/sda
```

应看到：

```text
sda1  3072   68607   256M
sda2  68608  330751  1G
sda3  330752 31246302 117.9G
```

#### 步骤 5：重新刷 bootfs 和 rootfs

因为 sda3 起始位置已改变，原 rootfs 数据不再对应新分区，必须重刷：

- `bootfs`：1G ext4 镜像
- `rootfs`：5G ext4 镜像，启动后再扩容

本板 U-Boot 的 `fastboot flash` 对 SCSI/UFS 不可靠（见第 6 节），推荐用 U-Boot 控制台 + `scsi write` 分块写入。

#### 步骤 6：启动后扩容 rootfs

见第 4 节。

---

## 4. rootfs 扩容（重点）

### 4.1 在线扩容（推荐）

确认分区已经是 117.9G：

```bash
lsblk
# sda3 117.9G
```

执行：

```bash
resize2fs /dev/sda3
```

ext4 支持挂载状态下在线扩容。实机日志：

```text
EXT4-fs (sda3): resizing filesystem from 1310720 to 30915551 blocks
The filesystem on /dev/sda3 is now 30915551 (4k) blocks long.
```

验证：

```bash
df -h /
# /dev/sda3  116G  2.8G  109G  3% /
```

### 4.2 离线扩容

如果 rootfs 未挂载：

```bash
e2fsck -f /dev/sda3
resize2fs /dev/sda3
```

### 4.3 注意事项

- `resize2fs` 只扩文件系统，不扩分区；分区必须先通过 GPT 扩到目标大小。
- 5G 镜像刷入 117.9G 分区后，文件系统仍是 5G，必须手动执行 `resize2fs`。
- 不要对**未扩容的分区**直接 `resize2fs`，否则会报 “Nothing to do”。
- 如果 `resize2fs` 提示需要先 `e2fsck`，按提示执行。

---

## 5. bootfs/rootfs 镜像制作

### 5.1 bootfs（1G）

staging 目录包含：

```text
vmlinuz-6.6.0-159.4.10.164.oe2403sp4.riscv64
initramfs-6.6.0-159.4.10.164.oe2403sp4.riscv64.img
config-6.6.0-159.4.10.164.oe2403sp4.riscv64
System.map-6.6.0-159.4.10.164.oe2403sp4.riscv64
env_k3.txt
spacemit/6.6.0-159.4.10.164.oe2403sp4.riscv64/k3-pico-itx.dtb
```

生成：

```bash
mke2fs -q -t ext4 -b 4096 -L bootfs -d stage-pico bootfs-1g.img 1G
e2fsck -fn bootfs-1g.img
```

### 5.2 rootfs（5G）

使用 openEuler RISC-V rootfs 制作 5G ext4 镜像，保留 UUID：

```bash
mke2fs -q -t ext4 -b 4096 -L rootfs -U 520204a0-5cf8-4714-aeaf-a42795e1f7b2 \
       -d rootfs-dir rootfs.img 5G
```

rootfs 的 `/etc/fstab` 使用该 UUID 挂载 `/`。

---

## 6. 刷写方式与踩坑（重点）

### 6.1 FDL 是可靠入口

Pico 的 U-Boot 配置：

```text
CONFIG_BOOTDELAY=0
CONFIG_AUTOBOOT_KEYED=y
CONFIG_AUTOBOOT_STOP_STR="s"
# CONFIG_ZERO_BOOTDELAY_CHECK 未开启
```

因此普通串口发 `s` **无法**停在 U-Boot。可靠方式是：

1. 按住 **FDL** 键，短按 **RST**（或断电重上电）；
2. PC 出现 `361c:1001 SPACEMIT Bootloader Interface`；
3. 在 Windows 执行：

```powershell
fastboot stage FSBL.bin
fastboot continue
fastboot stage u-boot.itb
fastboot continue
```

进入 U-Boot fastboot 或 U-Boot 控制台。

### 6.2 `fastboot flash` 对 UFS 不可靠

实机现象：

```text
getvar:partition-size:bootfs  FAILED (remote: 'can not find mtd part')
fastboot flash bootfs ...
Writing 'bootfs' FAILED (remote: 'can not find partition or devices')
```

原因：该 U-Boot 的 fastboot 后端主要面向 MMC/MTD，未正确支持 SCSI/UFS 分区。<br>
即使某些镜像显示 `OKAY`，重启后 bootfs 也可能没有真正改变。

**不要依赖 Pico U-Boot 的 `fastboot flash` 写 UFS。**

### 6.3 正确方式：U-Boot `scsi write` 分块写

#### 进入 U-Boot 控制台

FDL 加载 U-Boot 后，如果自动启动，可在串口发送 `Ctrl-C` 进入：

```text
=>
```

#### 确认 UFS 和分区

```text
scsi scan
part list scsi 0
gpt enumerate scsi 0
printenv gpt_partition_list
```

注意：这块 U-Boot 的 `part list scsi 0` 有时只打印表头、不列出分区（实测如此），不要据此判断 GPT 损坏；以 `gpt enumerate` 的结果为准。应看到类似：

```text
gpt_partition_list=ESP bootfs rootfs
```

#### 512M 分块

U-Boot `fastboot stage` 单次最大 512M，因此镜像要拆分：

```bash
split -b 512M -d -a 2 bootfs-1g.img bootfs.part
split -b 512M -d -a 2 rootfs.img rootfs.part
```

#### 写 bootfs（sda2，start=0x10c00）

| 块 | U-Boot 命令 |
|---|---|
| 0 | `scsi write 0x140000000 0x10c00 0x20000` |
| 1 | `scsi write 0x140000000 0x30c00 0x20000` |

#### 写 rootfs（sda3，start=0x50c00）

每块 512M = `0x20000` 个 4K 块：

```text
scsi write 0x140000000 0x50c00 0x20000
scsi write 0x140000000 0x70c00 0x20000
scsi write 0x140000000 0x90c00 0x20000
scsi write 0x140000000 0xb0c00 0x20000
scsi write 0x140000000 0xd0c00 0x20000
scsi write 0x140000000 0xf0c00 0x20000
scsi write 0x140000000 0x110c00 0x20000
scsi write 0x140000000 0x130c00 0x20000
scsi write 0x140000000 0x150c00 0x20000
scsi write 0x140000000 0x170c00 0x20000
```

每次流程：

1. U-Boot 控制台执行 `fastboot usb 0`；
2. PC 执行 `fastboot stage rootfs.partNN`；
3. 串口发 `Ctrl-C` 回到 `=>`；
4. 执行对应的 `scsi write`；
5. 重复下一块。

#### 关键坑：`scsi write` 参数是十六进制

U-Boot 的 `scsi write` 把参数按十六进制解析。<br>
如果写：

```text
scsi write 0x140000000 68608 131072
```

实际会变成：

```text
block # 427528, count 1249394
```

即写到 `0x68608`、长度 `0x131072`，完全错误。<br>
**必须写 `0x...`**。

#### 关键坑：`gpt write` 的 start/size 单位是字节

U-Boot 的 `gpt write` 解析器会把 `start`/`size` 除以 `dev_desc->blksz`，因此参数应传**字节数**，不是扇区数。例如：

```text
gpt write scsi 0 "uuid_disk=...;name=ESP,start=12582912,size=268435456,uuid=...;name=bootfs,start=281018368,size=1073741824,uuid=...;name=rootfs,start=1354760192,size=-,uuid=..."
```

其中：

- `12582912` = 3072 × 4096
- `268435456` = 256M
- `281018368` = 68608 × 4096
- `1073741824` = 1G
- `1354760192` = 330752 × 4096
- `size=-` 表示扩展到剩余空间

写完用：

```text
gpt enumerate scsi 0
printenv gpt_partition_list
```

确认分区名。

### 6.4 刷完必须重启

`scsi write` 完成后执行：

```text
reset
```

或断电重启。不要直接 `fastboot continue`，容易回到旧启动流程。

---

## 7. 模块版本不匹配

启动日志出现：

```text
disagrees about version of symbol module_layout
```

原因：

- rootfs 里的 `/lib/modules/6.6...` 来自 openEuler 原厂内核；
- 板子运行的是自己编译的 6.6 Image；
- 内核开了 `CONFIG_MODVERSIONS=y`，`module_layout` 等符号 CRC 不一致。

UFS、USB 存储、USB 控制器是 built-in，不受影响；但 `dwmac_spacemit_ethqos`、`uio`、`sg`、`nfnetlink` 等模块会加载失败。

修复步骤：

```bash
cd /home/dante/openEuler/src/kernel

# 1. 先保证源码树干净，否则 kernelrelease 会带 "+"
git status
# 提交或 stash DTS 改动

make -s ARCH=riscv CROSS_COMPILE=riscv64-linux-gnu- kernelrelease
# 必须是 6.6.0-159.4.10.164.oe2403sp4.riscv64，不能带 +

# 2. 编译模块
make ARCH=riscv CROSS_COMPILE=riscv64-linux-gnu- -j8 modules

# 3. 安装到临时目录
rm -rf /tmp/pico-modroot
make ARCH=riscv CROSS_COMPILE=riscv64-linux-gnu- \
     INSTALL_MOD_PATH=/tmp/pico-modroot \
     INSTALL_MOD_STRIP=1 \
     modules_install

# 4. 替换 rootfs 中 /lib/modules/6.6...，然后
depmod -b <rootfs目录> 6.6.0-159.4.10.164.oe2403sp4.riscv64
```

注意：

- 编译模块的 `.config`、编译器、`Module.symvers` 必须与运行中的 Image 一致。
- 源码树 dirty 时 `kernelrelease` 会追加 `+`，模块 vermagic 会变成 `...riscv64+`，仍然不匹配。
- 替换 rootfs 后建议重新生成 rootfs 镜像并刷入，避免运行中替换不完整。

---

## 8. 验证清单

启动后执行：

```bash
uname -r
lsblk
df -h /
cat /proc/cmdline

# UFS
dmesg | grep -i ufs
ls /dev/sda*

# USB
lsusb
lsblk
dmesg | grep -iE 'usb|scsi|sd '

# 模块
dmesg | grep -i module_layout
modprobe dwmac_spacemit_ethqos
ip link
```

期望：

- `sda1 256M / sda2 1G / sda3 117.9G`
- `/` 为 116G 左右
- U 盘出现为 `sdb`
- 无 `module_layout` 报错
- 网卡能 probe

---

## 9. 其他踩坑

1. **串口 DTR/RTS**
   - PowerShell 打开 COM6 时若 `DtrEnable=true` / `RtsEnable=true`，串口会卡住。
   - 统一设置 `DtrEnable=false`、`RtsEnable=false`。

2. **U-Boot bootdelay=0**
   - 普通串口发 `s` 无法中断自动启动。
   - 必须用 FDL 键进入 MaskROM，再 stage FSBL/U-Boot。

3. **`fastboot reboot` / `fastboot continue`**
   - 该 U-Boot 对 `reboot` 支持不稳定；刷完用 `reset` 或断电。

4. **`sfdisk` 对挂载磁盘报 busy**
   - 需要 `--force`；写完内核不会立即重读，必须重启。

5. **GPT 备份**
   - 重建 GPT 会覆盖磁盘末尾的备份 GPT；如果 rootfs 数据重要，先备份。
   - 本流程会重刷 rootfs，因此可以接受。

6. **PARTUUID 必须保留**
   - U-Boot 使用 `bootfs_guid` / `rootfs_guid`，重建 GPT 后必须用 `sfdisk --part-uuid` 恢复原值。
   - 否则启动会报找不到根文件系统。

7. **bootfs 的 DTB 文件名**
   - 必须是 `k3-pico-itx.dtb`，且位于 `dtb_dir` 对应目录；文件名不对会回退或启动失败。

8. **USB 目前是 host-only**
   - port A/D 的 Type-C role-switch、FUSB301/ANX7447 未接入。
   - port C 的 RTL8852BE 蓝牙子节点未启用。
   - 如需完整 Type-C/蓝牙，需要继续补 DTS 和 `CONFIG_TYPEC`/`BT_HCIBTUSB` 等配置。

---

## 10. 关键文件与路径

| 内容 | 路径 |
|---|---|
| 内核源码 | `/home/dante/openEuler/src/kernel` |
| Pico DTS | `arch/riscv/boot/dts/spacemit/k3-pico.dts` |
| K3 dtsi | `arch/riscv/boot/dts/spacemit/k3.dtsi` |
| Pico DTB | `arch/riscv/boot/dts/spacemit/k3-pico.dtb` |
| bootfs staging | `/home/dante/openEuler/out/pico/stage-pico` |
| bootfs 1G 镜像 | `/home/dante/openEuler/out/pico/bootfs-1g.img` |
| rootfs 5G 镜像 | `/home/dante/openEuler/out/pico/rootfs.img` |
| Windows 镜像目录 | `C:\Users\dante\AppData\Local\Temp\pico-images` |
| 512M 分块目录 | `C:\Users\dante\AppData\Local\Temp\pico-chunks` |
| 原 GPT/bootfs 备份 | `C:\Users\dante\AppData\Local\Temp\pico-backup` |

---

## 11. 一句话总结

K3 Pico 的关键不是驱动本身，而是三件事：

1. **DTS 必须按 Pico 的 USB/UFS 拓扑补齐**，尤其是 port A/C/D 的 PHY 和 `dwc3` 子节点；
2. **4K 扇区 UFS 的 GPT 必须按 4K 扇区重建**，并保留 bootfs/rootfs 的 PARTUUID；
3. **Pico U-Boot 的 fastboot 不可靠写 UFS**，要用 FDL 进入 U-Boot 控制台，按 512M 分块 `fastboot stage` + `scsi write`（十六进制参数）刷写；刷完重启后 `resize2fs` 扩容 rootfs。
