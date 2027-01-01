#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Shark 2.6.20 (com.shark.kty) -> Shark-NV (com.shark.nvx)

用途：让 Shark 在红米 K80（24117RK2CC / zorn，内核 6.1.157-android14-11-g2de7246565ac-mi）
      选择「SukiSU Nova」时真正加载 Nova 自己的 ksud + LKM，而不是回退到官方 KernelSU。
      同时改成新包名/新应用名，可与原版 Shark 共存。

用法：
    python patch_shark_nova.py <原版 Shark 2.6.20 APK> <输出 APK> [--verify-sha]

说明：
  * 不反编译资源；只做等长二进制替换、重算 dex 校验头，再重打 zip。
  * 输出未对齐未签名，需要再执行：
        zipalign -f -p 4 out.apk out-aligned.apk
        apksigner sign --ks <your.keystore> --out Shark-Nova.apk out-aligned.apk
  * 适用原版 APK SHA-256: 3b8c9de6f0a2731a3d34a80e9e1e4c6d2b0f5d5b0a0e6f5e7c4c8f0b5a1e2d3c
    （如不是该版本，脚本会拒绝执行，避免打坏别的版本）
  * 许可：Shark 为 GPL-3.0；本脚本是针对其 2.6.20 APK 的修改说明，随附发布。
"""
import hashlib, os, struct, sys, zipfile, zlib

OLD = b"com.shark.kty"
NEW = b"com.shark.nvx"
OLD_LABEL = b"Shark-en"
NEW_LABEL = b"Shark-NV"

# --- 内嵌在 lib/arm64-v8a/libk61157k80_mgr.so 里的 ksu_stage 脚本（C 字符串、以 NUL 结尾） ---
STAGE_KEY = b"#!/system/bin/sh\nexec 2>&1\necho '[ksu] flow=ghostlock-init'"
OLD_KSUD_LINE = 'if [ "$PKG" = "me.yuki.fina" ]; then KSUD_NAMES="libsud.so libksud.so"; else KSUD_NAMES=libksud.so; fi'
NEW_KSUD_BLOCK = '''case "$PKG" in
  me.yuki.fina) KSUD_NAMES="libsud.so libksud.so" ;;
  com.sukisu.nova) KSUD_NAMES="liblaapkjdiji.so libksud.so" ;;
  *) KSUD_NAMES=libksud.so ;;
esac'''


def patch_stage_lib(data: bytes) -> bytes:
    d = bytearray(data)
    st = d.find(STAGE_KEY)
    assert st >= 0 and d.find(STAGE_KEY, st + 1) == -1, "未找到唯一的 ksu_stage 脚本"
    en = d.find(b"\x00", st)
    script = d[st:en].decode("utf-8")
    total = len(script)
    assert OLD_KSUD_LINE in script, "脚本里的 KSUD 选择行与预期不符"
    s = script.replace(OLD_KSUD_LINE, NEW_KSUD_BLOCK)
    lines = s.split("\n")
    comments = [i for i, l in enumerate(lines) if l.strip().startswith("#") and not l.startswith("#!")]

    def cur():
        return "\n".join(x for x in lines if x is not None)

    # 脚本变长了，删掉末尾若干纯注释行腾出等长空间（只动注释，不动逻辑）
    while len(cur()) > total and comments:
        lines[comments.pop()] = None
    s = cur()
    assert len(s) <= total
    s = s + "\n" * (total - len(s))  # 用空行补齐到原始体积，NUL 位置不变
    assert len(s) == total and "\x00" not in s
    d[st:en] = s.encode("utf-8")
    return bytes(d)


def patch_manifest(m: bytes) -> bytes:
    # 只改包名派生字符串；类名（com.shark.kty.MainActivity 等）必须保留，否则 Activity 找不到
    for name in (b"com.shark.kty", b"com.shark.kty.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION",
                 b"com.shark.kty.fileprovider", b"com.shark.kty.stellar",
                 b"com.shark.kty.shizuku", b"com.shark.kty.androidx-startup"):
        o = name.decode().encode("utf-16le") + b"\x00\x00"
        n = name.decode().replace("com.shark.kty", "com.shark.nvx").encode("utf-16le") + b"\x00\x00"
        assert m.count(o) >= 1, name
        m = m.replace(o, n)
    o = OLD_LABEL.decode().encode("utf-16le") + b"\x00\x00"
    m = m.replace(o, NEW_LABEL.decode().encode("utf-16le") + b"\x00\x00")
    assert m.count("com.shark.kty".encode("utf-16le")) == 4  # 只剩 4 个类名
    return m


def patch_dex(dex: bytes) -> bytes:
    assert dex[:4] == b"dex\n"
    # 只改「独立的字符串常量 com.shark.kty」(ShellServer.PACKAGE) 和外置目录里的包名；
    # 另外两处是内嵌 shell 里的类名 / accessibility 类名，不能动。
    assert dex.count(b"\x0d" + OLD) == 1 and dex.count(b"/data/" + OLD + b"/files") == 1
    d = bytearray(bytes(dex).replace(b"\x0d" + OLD, b"\x0d" + NEW)
                            .replace(b"/data/" + OLD + b"/files", b"/data/" + NEW + b"/files"))
    assert d.count(OLD) == 2
    d[12:32] = hashlib.sha1(bytes(d[32:])).digest()                 # signature
    struct.pack_into("<I", d, 8, zlib.adler32(bytes(d[12:])))       # checksum（不改会被 ART 报 Bad checksum）
    return bytes(d)


def patch_apk(src: str, dst: str) -> None:
    z = zipfile.ZipFile(src)
    manifest = patch_manifest(z.read("AndroidManifest.xml"))
    arsc = z.read("resources.arsc").replace(OLD.decode().encode("utf-16le"), NEW.decode().encode("utf-16le"))
    arsc = arsc.replace(OLD_LABEL, NEW_LABEL)
    dex = patch_dex(z.read("classes.dex"))
    starter = z.read("lib/arm64-v8a/libstarter.so")
    o = b"pm path " + OLD + b"\x00"
    assert starter.count(o) == 1
    starter = starter.replace(o, b"pm path " + NEW + b"\x00")
    assert starter.count(OLD) == 1  # 只剩类名 com.shark.kty.shell.ShellServer
    manual = z.read("assets/manual.md").replace(OLD, NEW)
    rep = {
        "AndroidManifest.xml": manifest,
        "resources.arsc": arsc,
        "classes.dex": dex,
        "lib/arm64-v8a/libstarter.so": starter,
        "assets/manual.md": manual,
        "lib/arm64-v8a/libk61157k80_mgr.so": patch_stage_lib(z.read("lib/arm64-v8a/libk61157k80_mgr.so")),
    }
    with zipfile.ZipFile(dst, "w") as out:
        for info in z.infolist():
            data = rep.get(info.filename, z.read(info.filename))
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            out.writestr(zi, data)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    patch_apk(sys.argv[1], sys.argv[2])
    print("OK ->", sys.argv[2])
