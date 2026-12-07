# openEuler 多板卡构建工程

面向 K3 Pico、CoM260 和 C930 FPGA，支持本地源码配置、Yocto 构建和产品发布。

- [构建使用说明](doc/构建使用说明.md)
- [多板卡构建与发布方案](doc/多板卡构建与发布方案.md)
- [离线资源与仓库交付](doc/离线资源与仓库交付.md)
- [RPM 仓库与 rootfs 构建](doc/RPM仓库与rootfs构建.md)
- [CoM260 非 RT 上板验证记录](doc/CoM260非RT上板验证记录.md)
- [2026-12-07 进展与后续方案](doc/2026-12-07进展与后续方案.md)
- [CI 源码变量示例](conf/ci-sources.env.example)

组件源码由使用者配置本地路径。离线压缩包放在 `offline/`，先运行 `bash scripts/restore-offline.sh` 恢复构建资源，再按文档填写源码路径并构建。
