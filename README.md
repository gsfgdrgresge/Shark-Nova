# Shark-Nova（Shark 2.6.20 的 SukiSU Nova 适配测试版）

对应问题：https://github.com/CYB3R0ID694/Shark-Moto/issues/188

红米 K80（`24117RK2CC` / `zorn`，Android 17 / OS4.0.5.0.XOKCNXM，内核 `6.1.157-android14-11-g2de7246565ac-mi`）上，官方 Shark 2.6.20 选择 **SukiSU Nova** 执行越狱时，只会按 `libksud.so` 查找管理器自带的 ksud；Nova 的 ksud 原生库实际叫 **`lib/arm64/liblaapkjdiji.so`**，找不到就回退到 `/data/adb/ksu/bin/ksud`（官方 KernelSU 3.3.2）并加载官方 `kernelsu.ko`，导致 Nova 管理器仍显示「未安装」。

本仓库提供针对该问题的**测试 APK** 与**可复现的补丁脚本**。

## 下载

- 测试 APK：[`Shark-Nova.apk`](Shark-Nova.apk)（本仓库根目录，约 44 MB；下载页 [Releases](../../releases/tag/v2.6.20-nova.1)）
- 补丁脚本：[`patch_shark_nova.py`](patch_shark_nova.py)

`Shark-Nova.apk` SHA-256：

```
9fd55a3ab50d72b31d29f2599bef24598bd3436926d8eafc134355b6b0cd0692
```

> 注意：这是基于官方 Shark 2.6.20 APK 的**第三方改包**，使用自签名证书，**不是官方发布**；原版 Shark 不做修改，可共存。

## 改动内容

1. `lib/arm64-v8a/libk61157k80_mgr.so` 内嵌的 `ksu_stage` 脚本（等长原位修改，仅改脚本）：

   ```sh
   case "$PKG" in
     me.yuki.fina)    KSUD_NAMES="libsud.so libksud.so" ;;
     com.sukisu.nova) KSUD_NAMES="liblaapkjdiji.so libksud.so" ;;
     *)               KSUD_NAMES=libksud.so ;;
   esac
   ```

2. 包名 `com.shark.kty` → `com.shark.nvx`，应用名 `Shark-en` → `Shark-NV`（AndroidManifest 仅改包名/authorities/自定义权限名，保留类名；`resources.arsc`；dex 中独立的 `com.shark.kty` 常量与外置目录；`libstarter.so` 的 `pm path`；重算 classes.dex 的 SHA-1 与 Adler32 校验头）。
3. 其余功能（漏洞链、日志/历史、拓展功能、Shizuku/Stellar 后端等）与原版一致。

## 实测结果（红米 K80，干净开机后）

```text
[ksu] pkg=com.sukisu.nova apk=/data/app/.../com.sukisu.nova-.../base.apk names=liblaapkjdiji.so libksud.so
[ksu] direct=/data/app/.../lib/arm64/liblaapkjdiji.so file=yes
[ksu] selected=/data/app/.../lib/arm64/liblaapkjdiji.so
[ksu] ksud=/data/local/tmp/ksud_run version=ksud 3.0.0 (uapi: 6)
[ksu] late-load kmi=android14-6.1
[ksu] late-load rc=0
KSU_LOADED
RESULT=SUCCESS
```

- `/proc/modules`：`kernelsu 569344 ... Live`（Nova 的 LKM）
- `/data/adb/ksud --version`：`ksud 3.0.0 (uapi: 6)`
- SukiSU Nova 界面：LKM / 越狱模式·工作中，内核 `v3.0.0-a900f6d8@release`，`su -c id` 为 uid=0

## 复现

```bash
python patch_shark_nova.py <官方 Shark 2.6.20 APK> out-unsigned-unaligned.apk
zipalign -f -p 4 out-unsigned-unaligned.apk out-aligned.apk
apksigner sign --ks your.keystore --out Shark-Nova.apk out-aligned.apk
adb install -r Shark-Nova.apk
```

`patch_shark_nova.py` 会校验原始 APK 内容并做等长替换；若上游版本不同可能断言失败，属预期保护。

## 用法

1. 手机已安装 SukiSU Nova v3.0.0（`com.sukisu.nova`）。
2. 安装 `Shark-Nova.apk`（包名 `com.shark.nvx`，桌面名 **Shark-NV**，可与原版 Shark 共存）。
3. 启动 Shizuku / Stellar 并授权 Shark-NV。
4. ROOT 管理器选 **SukiSU Nova**，点一键越狱；完成后 Nova 应显示「工作中」。
5. 临时 Root 重启即失效，下次开机重新执行即可。

## 说明

- 仅用于自有设备；临时提权可能触发重启/黑屏，风险自负。
- 上游 Shark 为 GPL-3.0；本仓库只分发补丁脚本与说明文本，不包含官方 Shark 源码/原始 APK。测试 APK 为便于作者与用户验证的构建产物；如作者需要，可改为只保留脚本。
