# K3 UFS 启动成功记录

日期：2026-12-02

## 结果

SpacemiT K3 CoM260 + YMTC YMUS8B5TH1A1C1 已在 openEuler 6.6 上成功从 UFS 启动。

```
Linux openeuler-k3 6.6.0-159.4.10.164.oe2403sp4.riscv64 #13 SMP ...
root: /dev/sda2
sda      119.2G
├─sda1     1G   bootfs
└─sda2    20G   rootfs
eth0: 192.168.50.162/24
```

## 关键修复

1. **UFS host 驱动**：移植主线 v7 `ufs-spacemit` 驱动到 6.6。
2. **核心 FASTAUTO 过渡**：`ufshcd_change_power_mode()` 在 K3/YMTC 上
   必须先切 FASTAUTO，延时 100ms，再切 FAST；直接切 FAST 会导致
   PA_INIT/DL 错误并被 6.6 核心判为 fatal。
   - 厂商 6.18 内核中对应 `CONFIG_SCSI_UFS_SPACEMIT_K3` 代码块。
3. **4K 扇区 GPT**：UFS 逻辑扇区为 4096 字节，启动盘镜像必须使用
   4K GPT（分区起始 LBA 以 4K 为单位），否则内核看不到 sda1/sda2。
4. **内核/模块一致**：重新构建内核后必须同时重建并安装模块；
   BTF 配置变化会导致 `module_layout` CRC 或 BTF 校验失败。

## 镜像与产物

- UFS 4K 镜像：`out/openEuler-24.03-LTS-SP4-RVA23-K3-com260-ufs-4k.img`
- 压缩包：`out/openEuler-24.03-LTS-SP4-RVA23-K3-com260-ufs-4k.img.zst`
- 内核：`out/Image-nobtf`（no-BTF，含 FASTAUTO 修复）
- 实际启动内核：`6.6.0-159.4.10.164.oe2403sp4.riscv64 #13`（BTF 版本，模块匹配）

## 备注

- UFS 启动时内核会提示 `Alternate GPT header not at the end of the disk`
  （镜像大小小于整盘），使用主 GPT 正常启动，可忽略或用 `sgdisk -e` 修正。
- SD 卡仍可作为恢复/维护系统使用。
