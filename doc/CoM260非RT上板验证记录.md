# CoM260 非 RT user 镜像上板验证

验证日期：2026-12-07。板卡通过 Windows COM10（CH343，115200 8N1）连接，fastboot USB 为 `361c:1001`，设备号 `COM3K3081280470`。构建宿主为 Ubuntu 26.04 / WSL 2。

## 本次范围与版本

本次从当前工作区的 SP4 Linux 源码构建非 RT user 版本，重新组装并烧写 bootfs/rootfs。板上原 RT 内核发生的 panic 按要求未作排查。GPT、NOR/UFS 启动固件保持原状；本工程生成的固件文件未在此次测试中烧写。

| 项目 | 实测值 |
| --- | --- |
| 板型 | Spacemit K3 CoM260 Kit；U-Boot EEPROM 产品名 `k3_com260_ifx` |
| CPU / 内存 | 8 个在线 CPU，8 GiB DRAM，Linux 可见约 7.7 GiB |
| Linux 源码 | `/home/dante/openeuler/kernel`，Git 基线 `1937857d1df1f34584fb8243d69802d7529bdcd9`，包含本地适配修改 |
| Linux 编译器 | 通用 `riscv64-linux-gnu-gcc`，Ubuntu GCC 15.2.0，Binutils 2.46 |
| kernelrelease | `6.6.0-159.4.10.164.oe2403sp4.riscv64-k3-user` |
| 配置 | 非 RT：`CONFIG_PREEMPT_NONE=y`；USB_SUPPORT、EASY_SHELL 关闭 |
| rootfs | openEuler 24.03 LTS SP4，`rootfs_mode=prebuilt` |
| iSulad | RPM `2.1.6-2.oe2403sp4.riscv64`，客户端与服务端版本均为 2.1.6 |
| k3s | RPM `1.24.2+rc1+k3s2-6.oe2403sp4.riscv64`，版本命令返回成功 |

本次 rootfs 复用离线基础镜像，并写入本次编译的模块。此次结果不代表新增的逐 RPM DNF rootfs 构建流程已完成整机验证。

## 源码和构建

原 Linux 源树已有树内编译产物，因此先准备源码副本，排除 Git、目标文件及镜像，在副本上执行 `make ARCH=riscv mrproper`。原始源树和其产物均保留。

源码副本为 `work/board-validation/k3-com260/linux-source/`。实际构建入口：

```bash
SERVER_SOURCES_CONFIG=/home/dante/openeuler/artifacts/local-build-config/k3-server-build.sources.local.conf \
SERVER_LINUX_SNAPSHOT=/home/dante/openeuler/k3-server-build/work/board-validation/k3-com260/linux-source \
bash build.sh --product k3-com260 --profile user \
  --rootfs-mode prebuilt --target virtual/server-bundle
```

`SERVER_LINUX_SNAPSHOT` 是已有兼容覆盖变量；常规使用也可将副本的绝对路径直接填写为 `SERVER_LINUX_SOURCE`。BitBake 配置 `BB_NO_NETWORK=1`，Poky、工具链、缓存、基础 rootfs 均从本工程离线资源恢复。

内核、模块、OpenSBI、U-Boot、ESOS 构建完成。首次组包时修改清单接口导致一次参数不一致，停止该次任务后重新组包，最终 181 个任务全部成功，其中 169 个任务复用已有结果。未使用失败组包的文件烧写。

`linux-openeuler` 单独构建只部署 Image、DTB、模块和配置，不生成 bootfs，也不更新基础 rootfs。产品 `virtual/server-bundle` 才将这些产物组成配套的 bootfs/rootfs。当前尚未实现独立内核/模块升级 RPM，详见[构建使用说明](构建使用说明.md#修改内核后的构建与烧写)。

## 分区、备份和烧写

U-Boot 只读检查得到 UFS 逻辑扇区为 4096 字节，分区范围与 `k3-com260-ufs.json` 一致：

| 分区 | 起始 LBA | 大小 | 用途 |
| --- | --- | --- | --- |
| sda7 | `0xc00`，即 12 MiB | 256 MiB | bootfs |
| sda8 | `0x10c00`，即 268 MiB | 约 118.9 GiB 分区 | rootfs |

原 rootfs 文件系统实际为 5 GiB。本地已完整回读其文件系统镜像，以及原 256 MiB bootfs，存放在 `work/board-validation/k3-com260/backup/`，附 SHA256SUMS。备份不是整个 128 GB UFS 的全盘镜像。

本次镜像发布目录为 `out/k3-com260/user/`。烧写前两个文件系统检查和整包 SHA256 检查通过，镜像大小小于目标分区大小。实际执行：

```bash
fastboot -S 128M flash rootfs rootfs.img
fastboot -S 128M flash bootfs bootfs.img
```

rootfs 共 22 段，全部 OKAY，总耗时约 196.9 秒；bootfs 一段，OKAY，约 3.5 秒。厂商 fastboot 的 partition-size 查询在 NOR 启动模式下返回 MTD 查询失败，主机因此打印跳过 AVB footer 的警告；分区容量已通过 U-Boot `part start/size` 核对。启动后又从实际 sda7 读取内核和 DTB，确认文件哈希与宿主本次构建产物相同：

```text
Image       719d98a3fb8c9b67a8f9de82c058cd0bf6fe077866c26d8c731e5dcd6c3bd520
CoM260 DTB  42d13d685cb657274af09afeaa224620c1856a50055e6919dc00376b2ff957ee
```

## 实机结果

首次使用一次性的 `init=/bin/bash` 内存启动参数检查系统，随后 `exec /sbin/init` 启动正常 systemd。服务验证 unit 只存在于 `/run`，没有写入持久配置。基础镜像 root 账号沿用默认锁定状态，未设置登录密码或自动登录。

| 检查项 | 结果 |
| --- | --- |
| 新内核启动与 UFS 根分区 | 通过，直接挂载 `/dev/sda8`，无需 initramfs |
| bootfs 内核、DTB 文件 | 实机读取 SHA256 与本次产物一致 |
| 配套模块目录 | `/usr/lib/modules/<kernelrelease>/modules.dep` 存在 |
| 模块 vermagic | 与 `uname -r` 一致，含 SMP / mod_unload / modversions / riscv |
| 实际模块加载 | `modprobe dummy` 和卸载均返回 0 |
| UFS 文件读写 | 创建、同步、复读校验并删除 1 MiB 临时文件，通过；不是性能或耐久测试 |
| user 规格 | ecall、adb/adbd 不存在，内核没有 USB bus |
| k3s 程序 | 版本命令返回 0；未启动 Kubernetes 集群 |
| iSulad | 服务 active，`isula version` 成功返回客户端和服务端版本 |
| SELinux | Enforcing |
| systemd | multi-user.target active，串口进入 openEuler 登录界面 |
| 有线网卡 | dwmac-spacemit-ethqos、RTL8211F PHY 注册为 eth0；NO-CARRIER，未验证联网通信 |
| 虚拟控制台 | systemd-vconsole-setup.service 失败，系统状态为 degraded，原因尚未定位 |
| 复位后的默认启动 | 未验证；最后一次监听未收到复位启动日志 |

一次性 init shell 没有完整 sbin PATH，最初的部分命令查找失败；补齐标准 PATH 后重新检查，模块加载、k3s 与 iSulad 版本命令均通过。保留最初日志和复测日志，最终结果以 `smoke-with-path.log` 为准。

还观察到 DMA32 内存池分配、部分 GPIO 属性、IMA/EVM key 缺失等启动告警，尚未逐项验收。当前结论为非 RT 镜像的基础启动和上述功能验证通过，不作为全部外设、容器运行或生产发行验收通过的结论。虚拟控制台失败需进一步读取 `journalctl -b -u systemd-vconsole-setup.service` 定位。

## 日志与后续验证

详细原始日志保存在本机 `work/board-validation/k3-com260/logs/`，该目录由 Git 忽略：

- `com260-uboot-layout.log`：烧写前分区与启动参数。
- `newkernel-init-shell.log`：新内核启动、UFS 挂载和 shell。
- `smoke-with-path.log`：最终模块、文件哈希、版本及读写检查。
- `systemd-boot.log`：systemd、SELinux、eth0、iSulad 服务端验证和已知告警。
- `default-boot-after-reset.log`：复位后的默认启动日志。

构建、镜像校验和 fastboot 日志也会归档到同一目录。原系统回退资料在 `backup/`。这些文件与编译缓存未加入 Git，也未推送到 GitHub。

后续需要验证网口链路与收发、k3s 集群及离线容器镜像、iSulad 实际容器运行，并处理虚拟控制台失败和其余板级告警。debug、KASAN、RT、Pico 和 C930 不在本次实机结果范围内。
