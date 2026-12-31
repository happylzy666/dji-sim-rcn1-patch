# DJI 飞行模拟器 RCN1 实景补丁

![License: CC BY-NC-SA 4.0](https://img.shields.io/badge/License-CC%20BY--NC--SA%204.0-lightgrey.svg)

让 **DJI 飞行模拟器 1.4.0（32 位修改版）** 在连接 **RC-N1** 时也能进入并飞实景场景，同时关闭自动更新、保留 RCN2/RCN3 的原有路径。

> 非官方项目，与 DJI 大疆创新无关。仅用于学习、研究与个人非商业使用。  
> 软件及其中 DJI 素材版权归 DJI 大疆创新所有；请勿商用。

## 下载

- **Release 安装包**：[最新 Release](https://github.com/happylzy666/dji-sim-rcn1-patch/releases/latest)
- 资产文件名：`DJI-Simulator-RCN1-Patch-v1.0.0.apk`
- 大小：440,236,565 字节（约 420 MB）
- SHA-256：`45070862ce31fa0094a528a3393c51546f76469d4cb00c04729ad637a818e24c`

安装包基于 **第三方修改版 1.4.0（versionCode 100943，armeabi-v7a）** 制作，请确认你的设备可以运行 32 位应用。

## 它解决了什么

原第三方修改版能识别 RCN1，但 RCN1 只能飞课程、不能飞实景。根因不是场景隐藏，而是“默认飞机 + 绑定检查”：

1. RCN1 在内部对应 `RC151`。`GetSupportedDrones(RC151)` 的列表是 **Air3S、Mini5Pro、Lito1、LitoX1**，不含 Mavic4Pro。
2. Android 上实景模式默认使用 **Mavic4Pro**；课程脚本会提前切到 `LitoX1`，所以课程正常。
3. `DJIDrone.BindRC` 会检查遥控器是否在无人机的 `SupportedRCList` 中；不在就跳过 `DJIFC` 初始化。
4. 因此课程能飞，实景默认机型绑定失败。

补丁做了三件事：

| 改动 | 位置 | 效果 |
|---|---|---|
| RCN1 绑定放行 | `DJIDrone.BindRC`（`libil2cpp.so` 0x15A2818） | 只对 `RC151` 跳过 `SupportedRCList` 拒绝；继续走 `DJIRemoteController → DJIRemoteFC` |
| Mavic4Pro 加入 RCN1 可选列表 | `DJIRC.GetSupportedDrones`（0x15F8890） | RC151 的机型列表变为 Mavic4Pro、Air3S、Mini5Pro、Lito1、LitoX1 |
| 关闭自动更新 | `UpgradeManager.AutoCheckUpgrade`（0x17A8CB4） | 不再自动检查更新、弹新版本窗口或自动下载；设置里的手动检查仍保留 |

RCN2/RCN3 的绑定逻辑和课程脚本没有改动。

## 安装

1. 先备份重要数据（账号、已下载场景等）。
2. 直接安装 Release 里的 APK。它与原第三方修改版使用同一把公开 AOSP testkey 签名，**理论上可以覆盖安装并保留数据**。
3. 如果系统提示签名冲突，卸载旧修改版后再安装（会清除应用数据）。
4. 连接 RCN1，进入实景场景测试。

> 只安装你信任的来源；本项目不提供原版 APK、官方 APK 或解包资源。

## 仓库结构

```text
.
├── README.md
├── LICENSE                 # CC BY-NC-SA 4.0（仅覆盖本项目原创内容）
├── NOTICE.md               # 版权、免责声明与第三方说明
├── CHANGELOG.md
├── docs/
│   ├── 项目总结.md          # 背景、根因、验证与风险
│   └── 技术细节.md          # 地址、字节补丁与复现说明
└── tools/
    └── apply_patches.py    # 对底包 libil2cpp.so 应用功能补丁的脚本
```

## 构建说明

仓库不包含底包 APK，也不包含 DJI 的任何原始资源。`tools/apply_patches.py` 只负责在**你自备的 1.4.0 32 位修改版底包**上应用三处功能补丁：

```bash
python3 tools/apply_patches.py \
  --base /path/to/第三方修改版.apk \
  --out patched.apk \
  --key testkey.pk8 \
  --cert testkey.x509.pem
```

- 底包 SHA-256 见 `docs/技术细节.md`；脚本默认校验底包和 `libil2cpp.so` 哈希。
- 签名密钥使用公开的 AOSP testkey，以便与底包保持相同签名；仓库不附带私钥文件，请从 AOSP 源码获取，或使用你自己的密钥签名（但覆盖安装需要相同签名）。
- 脚本生成的是三处功能补丁；Release 中的最终包以 Release 附件和上面的 SHA-256 为准。

## 验证状态

- 静态验证：补丁字节、反汇编分支、签名指纹、`zipalign`、ZIP 完整性均通过。
- 真机验证：首版 RCN1 实景补丁已由项目作者实机使用；关闭自动更新是在同一补丁上的增量修改。
- 本仓库不提供 RCN1 硬件测试环境，最终包仍建议你自行测试确认。

## 已知限制

- RCN1 实体按键少于 Mavic4Pro 原生配套遥控器，依赖额外按键/波轮的功能可能不可用或不一致；基础飞行与实景进入应可用。
- 设置页的“检查更新”仍可用；如果手动下载并安装官方新版本，RCN1 补丁会被覆盖。
- 自动更新只关闭了 C# `UpgradeManager` 的自动检查入口；如果后续出现其他更新提示，需要按实际现象继续排查。
- 本补丁仅匹配 1.4.0 的 32 位修改版底包，不适用于官方 arm64 + AppGuard 包。

## 许可证

本项目**原创的文档与脚本**采用 [CC BY-NC-SA 4.0](LICENSE)（署名-非商业性使用-相同方式共享 4.0 国际）：

- 不可用于商业目的；
- 必须保留署名；
- 修改、改编或再分发时，需以相同许可证公开分享。

说明：CC BY-NC-SA 4.0 不是 OSI 认可的开源许可证（因为它禁止商业使用），但满足“不可商用 + 相同方式共享”的要求。

**不在许可证范围内**：Release 中的 APK、DJI 飞行模拟器、DJI 商标及任何 DJI 原始素材。其版权归 DJI 大疆创新所有，本项目仅作非商业学习交流用途。

## 致谢

- 原第三方修改版作者（基于原修改版继续完成 RCN1 实景补丁）
- 所有让这个项目变成现实的开源工具与文档
- DJI 飞行模拟器本身

如权利人认为本项目或其 Release 内容侵犯了你的权益，请通过 GitHub Issue 联系，我会尽快处理。
