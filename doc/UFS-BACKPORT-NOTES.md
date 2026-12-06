# K3 UFS 6.6 回移调试记录与计划

日期：2026-12-01

## 结论

openEuler 6.6（24.03 SP4，159.4.10）无法初始化 K3 CoM260 上的
YMTC YMUS8B5TH1A1C1（UFS 2.1）：
- U-Boot 和厂商 6.18 内核均可正常识别并读写。
- 6.6 上无论使用厂商 6.18 驱动还是主线 v7 驱动，均在同一阶段失败：
  - UniPro v1.6 init 完成；
  - 随后 UIC 错误（PA_INIT / DL 错误），
  - 核心将 DEVICE_FATAL/PA_INIT 判为 fatal，reset/restore 无法恢复，
  - `/dev/sda` 不出现。

已排除的方向：
- 时钟/频率：ref_clk 19.2MHz、aclk 491.52MHz 正常。
- 中断：APLIC IRQ 135 正常计数。
- 供电/DTS：与厂商节点一致，无 UFS supply/always-on 差异。
- 冷复位（PHY/APMU）无效。
- 清 UIC 错误 + 1s 稳定延时无效。
- `clk_ignore_unused`、`regulator_ignore_unused` 无效。
- `verify_dev_init` 去掉 PM hold/release（对齐 6.18 dev_man_lock）无效。
- 主线 v7 驱动（652 行，适配 6.6 API 后编译通过）仍失败。

## 已保存的实验分支（src/kernel）

- `k3-ufs-wip`：清 UIC 错误 + 1s 延时
- `k3-ufs-apmu`：link startup 前 APMU reset
- `k3-ufs-mainline`：主线 v7 驱动移植（编译通过）
- `k3-ufs-corehack`：probe 阶段忽略 DEVICE_FATAL/PA_INIT
- `k3-ufs-verifylock`：verify_dev_init 跳过 PM hold/release

## 后续：完整 6.6 UFS 核心回移计划

1. 获取 Linux 上游/厂商 6.18 的 `drivers/ufs/core`、`include/ufs` 历史。
2. 以 v6.6 为基线，按提交顺序 cherry-pick UFS 核心改动，
   重点：错误处理（err_handler）、reset/restore、UIC error、
   device init/verify、PM/runtime lock。
3. 每批提交后用 kexec 在板卡验证（SD 6.6 作宿主，kexec-tools 已装）。
4. 若冲突/依赖过多，退回厂商 6.18 内核 + openEuler rootfs 方案。

## 可用备选（已就绪）

- Bianbu 6.18 内核/initrd/dtb：`out/bianbu/bootfs.ext4`
  （`vmlinuz-6.18.3-generic`、`initrd.img-6.18.3-generic`、
  `/spacemit/6.18.3-generic/k3_com260.dtb`）
- 可构建“厂商 6.18 内核 + openEuler rootfs”UFS 镜像。

## 板卡操作备注

- 串口 COM8，115200。
- SD openEuler 6.6 正常；kexec 内核版本带 `+` 时模块 vermagic 不匹配，
  网络/部分模块可能异常，仅用于 UFS probe 验证。
- kexec 后 `reboot -f` 可能挂住，需要断电重上电。
