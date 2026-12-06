# K3 fastboot 烧写（vendor 分区布局，已实机验证）

本文是 2026-12-02 在 SpacemiT K3 CoM260 + openEuler 6.6 上验证通过的流程。
**不需要 SD 卡，也不需要先启动带 UFS 驱动的 Linux**：U-Boot fastboot 自己通过
SCSI 写 UFS。

## 1. 分区布局

`partition_universal.json`（vendor 默认布局，4096 字节扇区）：

| 分区 | 偏移 | 大小 | 说明 |
| --- | --- | --- | --- |
| p1 `env` | 640K | 64K | U-Boot env |
| p2 `bootinfo` | 1M | 128K | 启动介质/FSBL 信息 |
| p3 `fsbl` | 1536K | 512K | |
| p4 `esos` | 4M | 3M | |
| p5 `opensbi` | 7M | 1M | |
| p6 `uboot` | 8M | 4M | |
| p7 `bootfs` | 12M | 256M | 内核/initramfs/dtb/env |
| p8 `rootfs` | 268M | 剩余 | openEuler rootfs |

因此 `bootfs` 访问用 `scsi 0:7`，rootfs 用 `root=/dev/sda8`。

## 2. 构建 bootfs / rootfs / GPT JSON

先确认内核已构建（内核/DTB 取当前 `KERNEL_SRC` 的产物，不再使用 rootfs 里的旧内核）：

```bash
export KERNEL_SRC=/path/to/kernel
export ROOTFS=/path/to/rootfs
make -C "$KERNEL_SRC" ARCH=riscv CROSS_COMPILE=riscv64-linux-gnu- LOCALVERSION= -j$(nproc) Image dtbs
sudo -E ./scripts/finalize.sh    # 安装模块/生成 initramfs（内核配置变更后必须做）
```

构建 fastboot 镜像：

```bash
cd open-euler_build
export KERNEL_SRC=/path/to/kernel
sudo -E ./scripts/fastboot-vendor-images.sh

# 可选：8G rootfs
export ROOT_GB=8
sudo -E ./scripts/fastboot-vendor-images.sh

# 可选：只重建 bootfs
export SKIP_ROOTFS=1
sudo -E ./scripts/fastboot-vendor-images.sh
```

`ROOTFS` 默认是 `build/rootfs`；如果 rootfs 在别的工程目录（例如 `openEuler/build/rootfs`），必须显式 export。
也可以把 `KERNEL_SRC` 写进 `config/kernel.conf`，后续命令就不用带 `-E`。

产物在 `out/fastboot/`：

```text
partition_universal.json
bootfs.img       256MiB ext4（含 vmlinuz/initramfs/dtb/env_k3.txt）
rootfs.img       5GiB ext4（ROOT_GB 可调）
SHA256SUMS
```

脚本要求 `build/rootfs` 已由 `finalize.sh` 生成，且 `config/kernel.conf` 指向
包含 UFS/USB 补丁的内核树。

## 3. 进入 U-Boot fastboot

三种方式（任选）：

1. **串口（推荐）**：启动时按住 `s` 进入 U-Boot Shell，执行：

   ```text
   => fastboot 0
   ```

   注意是 `fastboot 0`，不是 `fastboot usb 0`。
2. **已启动 Linux**：`adb reboot bootloader`（需 ADB 功能）。
3. **FEL+RESET**：按住 FEL 键 + RESET 进 BROM fastboot，再：

   ```bash
   fastboot stage factory/FSBL.bin
   fastboot continue
   sleep 1
   fastboot stage u-boot.itb
   fastboot continue
   ```

主机确认：

```bash
sudo fastboot devices
# COM3K...	 Android Fastboot
```

WSL 需 `usbipd bind/attach` 设备；`fastboot` 需 root（否则 `no permissions`）。

## 4. 烧写

```bash
cd out/fastboot
sudo fastboot flash gpt partition_universal.json
sudo fastboot flash bootfs bootfs.img
sudo fastboot flash rootfs rootfs.img
sudo fastboot reboot
```

`rootfs.img` 是 5G，实测 USB 传输约 200 秒（fastboot 自动 sparse）。

## 5. 已验证结果

- 主机枚举：`361c:1001 SPACEMIT Bootloader Interface`；
- `fastboot flash bootfs` 256M 成功；
- `fastboot flash rootfs` 5G 成功；
- UFS 启动后 `lsblk` 显示 `sda1..sda8`，rootfs 为 `sda8`；
- 内核 `dwc3-spacemit` + xHCI 注册：

  ```text
  xhci-hcd ... Host supports USB 3.0 SuperSpeed
  usb usb1: Product: xHCI Host Controller
  ```

## 6. 已知问题与恢复

### 6.1 `fastboot flash gpt` 未落盘

本板 U-Boot 的 `fastboot flash gpt` 返回 OKAY，但 UFS sector 0 仍为全零，
重启后分区表丢失（`Invalid partition 7`）。此时数据分区内容已写入
（bootfs 12M、rootfs 268M 处 ext4 魔数正确），只需补写 GPT：

```bash
sudo ./scripts/mk-vendor-gpt.py out/fastboot/gpt-vendor-4k.img
# 将该 1MiB 文件放到 TFTP 根目录，U-Boot 中：
#   tftp 0x140000000 gpt-vendor-4k.img
#   scsi writeb 0x140000000 0 0x100000
#   reset
```

若使用 Titan Flasher 或厂商完整 U-Boot，通常不需要这个兜底。

### 6.2 启动参数

`env_k3.txt` 必须使用 `scsi 0:7` 和 `root=/dev/sda8`；否则会出现：

```text
** Invalid partition 7 **
```

或 systemd 卡在 `A start job is running for /dev/disk/by-uuid/...`。

### 6.3 USB 权限

WSL 下必须：

```bash
usbipd bind --busid <id>
usbipd attach --wsl --busid <id>
sudo fastboot devices
```

普通用户会报 `no permissions (missing udev rules?)`。
