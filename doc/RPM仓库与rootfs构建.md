# RPM 仓库与 rootfs 构建

命令从 k3-server-build/ 根目录执行。组件源码仍按 sources.local.conf 配置。rootfs 配置文件为 conf/rootfs.local.conf，也可用 SERVER_ROOTFS_SETTINGS 指定其他文件。

## 构建模式

| 模式 | 输入 |
| --- | --- |
| prebuilt | 沿用现有 base.ext4 和 rpms.txt，默认模式 |
| offline | 通过本地 file:// RPM 仓库和包清单安装全新的 rootfs |
| online | 通过 HTTP/HTTPS 或本地 RPM 仓库和包清单安装全新的 rootfs |

复制 conf/rootfs.local.conf.example 为 conf/rootfs.local.conf 后填写路径，也可以用 --rootfs-mode 在命令行选择模式。

在线示例使用项目附带的官方 SP4 RVA23 源。OS、everything、update、EPOL/main 的 repomd.xml 和主元数据地址已验证可访问。

```bash
export SERVER_ROOTFS_REPOS_DIR="$PWD/conf/rootfs/repos/online"
./build.sh --product k3-pico --rootfs-mode online --target openeuler-server-rootfs
```

## 本地 RPM 仓库

维护一个独立仓库，内容包括 RPM、repodata 和签名公钥。例如先将资源 Git 仓库检出到 /data/rpm-repo，再配置对应的绝对路径。

```text
/data/rpm-repo/
├── riscv64/
│   ├── Packages/
│   │   └── 各软件包及完整依赖.rpm
│   └── repodata/
│       └── repomd.xml 和主元数据
└── keys/
    └── RPM-GPG-KEY-openEuler
```

把 conf/rootfs/repos/offline/local.repo.example 复制到你维护的配置目录，改成实际路径并使用 .repo 后缀。多个 .repo 文件可以分别指向官方 RPM 快照与自研包仓库。自研包仓库如未签名，可在它自己的配置中显式填写 gpgcheck=0。

```bash
export SERVER_ROOTFS_REPOS_DIR="/data/rpm-repo/configs"
./build.sh --product k3-pico --rootfs-mode offline --target openeuler-server-rootfs
```

offline 模式会拒绝启用的 HTTP/HTTPS、mirrorlist、metalink 和远端签名公钥，并检查本地 repodata。构建中使用的 DNF 源限定在所配置的目录。GitLab 等网站托管资源仓库时，可以在准备阶段检出完整内容，再交给这个离线配置。Git LFS 仓库需先下载真实的 LFS 文件。

联网准备 RPM 时，可在带 DNF 下载插件的环境按清单执行 download --resolve --alldeps，并用 createrepo_c 为保存的 RPM 生成元数据。应固定 SP4 riscv64/noarch 包及其完整依赖，保留签名公钥。新增包后同步更新仓库元数据。

## 安装清单

主清单由 SERVER_ROOTFS_PACKAGES 指定，默认 conf/rootfs/package.txt。支持每行一个包名或完整 NEVRA、空行、井号注释和相对当前文件解析的 @include。现有 packages.txt 通过 include 继续参与基础包选择。

```text
@include packages.txt
k3s
iSulad
```

合并顺序为主清单、可选 conf/rootfs/products/<产品>.txt、规格清单。kasan 依次合入 debug.txt 和 kasan.txt。重复的条目会去重，非法条目、循环 include 和空清单会报错。user 清单禁止 ecall。

debug/kasan 默认包含 ecall。若 sources.local.conf 配置了 SERVER_ECALL_SOURCE，rootfs 任务自动依赖 ecall:do_deploy，并将本次生成的 RPM 放入临时本地仓库。若未配置源码，DNF 从你提供的仓库安装清单中的 ecall。主清单可用固定 NEVRA 锁定版本，依赖解析失败会中止构建。

## 工具与运行环境

默认 SERVER_ROOTFS_TOOLS=native，由 Yocto 构建 dnf-native、rpm-native、createrepo-c-native 和 e2fsprogs-native。首次准备这些 native 工具需要完整的源码下载缓存或匹配的 sstate。

当前交付的旧离线包尚未补齐这批新增工具的依赖缓存。准备阶段可显式设置 SERVER_ALLOW_TOOL_DOWNLOADS=1，允许 BitBake 下载工具源码，完成后再保存下载缓存与新的 sstate。默认 BB_NO_NETWORK=1 会阻止缺项时的自动取源。online 模式仅为 rootfs 的安装任务开放网络。

如已在 Ubuntu 宿主安装兼容的 dnf、rpm、createrepo_c，可设置 SERVER_ROOTFS_TOOLS=host。该模式仍由 Yocto 编排，不调用 openEuler Docker。应记录并固定宿主工具版本。

RPM 安装事务需要实际的 chroot 权限。默认 SERVER_ROOTFS_RUNNER=sudo，通过非交互 sudo 执行安装和制镜像，完成后把构建输出交回构建用户。宿主需事先具备相应的 sudo 执行权限。SERVER_ROOTFS_RUNNER=direct 用于已具备 CAP_SYS_CHROOT 的执行上下文。fakeroot 本身无法提供该权限。

安装 RISC-V RPM 的脚本需要主机注册 qemu-riscv64 binfmt，并启用 F 标志，使解释器在 chroot 内可执行。当前主机尚无这项注册，需要宿主管理员完成 QEMU/binfmt 配置。安装脚本失败会中止组包。若目标安装了启用 SELinux 的策略，需要宿主 setfiles（policycoreutils）给根文件系统打标签。

## 产物和完整组包

独立 rootfs 的部署目录为 work/offline/bitbake/<产品>/<规格>/deploy/<产品>/rootfs/。

| 产物 | 含义 |
| --- | --- |
| base.ext4 | 新安装的基础根文件系统 |
| rpms.txt | 实际安装的全部包与版本，包括依赖，格式为 name-epoch:version-release.arch |
| requested-packages.txt | 合并后的安装请求清单 |
| inputs.json | 模式、目标架构、清单和本地输入摘要 |
| downloaded-rpms/ | 远端下载缓存保留的 RPM 和本次构建的 ecall，附仓库元数据。file:// 源已有的其他 RPM 继续由原仓库保存 |

DNF 仓库和包清单由构建入口生成输入快照。修改包清单或本地 repodata 后，重新运行 build.sh，以更新输入摘要并触发构建。构建中输入发生变化会报错。

完整组包时继续使用同一套 base.ext4、rpms.txt 与本次内核的配套模块。通过以下命令生成产品包。

```bash
./build.sh --product k3-pico --rootfs-mode offline
```

rootfs 使用新的暂存目录安装，DNF、脚本或文件系统检查失败时不部署本次结果。官方包的默认账户、安全策略和服务启用状态需要在镜像验收中确认。商业版、调试版和 KASAN 版可以分别维护包清单与仓库快照。

## 已验证范围

已验证官方在线源的元数据、清单合并和离线 URL 检查，以及 BitBake 任务依赖。实际 DNF 从官方 OS 源为 riscv64 bash 解析出 72 个包，并通过 --assumeno 取消安装。使用两个 noarch 测试 RPM，在用户命名空间中验证了本地仓库与 HTTP 仓库的依赖安装、下载包导出、ext4 生成和文件所有者；缺包时会失败并保留上一份成功结果。完整 SP4 RISC-V 安装和实机启动仍需在 native 工具缓存、权限与 QEMU/binfmt 准备齐全后执行。

另以 x86_64 测试 RPM 的静态辅助程序实际执行了 chroot 内的安装后脚本，检查目标根目录中的结果文件通过。该项验证针对安装执行路径，不代表 RISC-V binfmt 已配置完成。CoM260 使用 prebuilt 基础镜像的实机结果另见[上板记录](CoM260非RT上板验证记录.md)，不能替代新 DNF 流程的完整安装验收。
