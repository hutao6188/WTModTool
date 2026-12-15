# -*- coding: utf-8 -*-
"""按需下载 Sculta（AI 智能体友好的纯 Rust 无头 3D 建模引擎）到 Program/work/sculta/。

为什么：本项目做「自定义 3D 模型」原先必须用 Blender（桌面程序 953MB + bpy 脚本 + 手动导出 JSON）；
Sculta 是单个 ~4.7MB 的 Windows exe（另有 npm WASM / MCP server），用声明式 Sculta-Pipe
（box | bevel | cut | add | unwrap ...）就能无头建模，导出 .obj/.glb 后由 `wtmesh.py` 直接写进
载具 .grp。**不随发布包分发**（GPL-3.0，且只有 4MB，按需下载即可）。

用法（在 Program 目录下）：
    python tools/sculta_setup.py                 # 下载当前默认版本到 Program/work/sculta/bin/
    python tools/sculta_setup.py --version v0.4.7
    python tools/sculta_setup.py --force         # 重新下载覆盖
    python tools/sculta_setup.py --mcp           # 额外打印 sculta-mcp 的 MCP 配置片段（给 AI 客户端用）

下载源：GitHub Releases `wrong-nebula/sculta`（`sculta-windows-x86_64.zip` + `.sha256` 校验）。
解压后：work/sculta/bin/sculta.exe（CLI）、work/sculta/bin/sculta-mcp.exe（MCP server）。
配套文档：docs/经验/AI无头建模-Sculta.md
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROG = HERE.parent
WORK = PROG / "work" / "sculta"
BIN = WORK / "bin"
DEFAULT_VERSION = "v0.4.7"
REPO = "wrong-nebula/sculta"
EXTRA_ASSETS = ["sculta-server-windows-x86_64.zip"]     # 可选：HTTP 服务（默认不下）


def _get(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "WTModTool-sculta-setup"})
    return urllib.request.urlopen(req, timeout=timeout).read()


def _ver_of(exe):
    try:
        r = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=20)
        return (r.stdout or r.stderr or "").strip().splitlines()[0] if (r.stdout or r.stderr) else ""
    except Exception as e:
        return "(%r)" % (e,)


def main():
    args = sys.argv[1:]
    ver = DEFAULT_VERSION
    force = False
    want_mcp = False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--version" and i + 1 < len(args):
            ver = args[i + 1]
            i += 2
        elif a == "--force":
            force = True
            i += 1
        elif a == "--mcp":
            want_mcp = True
            i += 1
        else:
            i += 1
    base = "https://github.com/%s/releases/download/%s/" % (REPO, ver)
    zname = "sculta-windows-x86_64.zip"
    zpath = WORK / zname
    exe = BIN / "sculta.exe"
    mcp = BIN / "sculta-mcp.exe"
    BIN.mkdir(parents=True, exist_ok=True)

    if exe.is_file() and not force:
        print("已存在:", exe, "|", _ver_of(exe))
        print("（重新下载：加 --force）")
    else:
        print("下载:", base + zname)
        data = _get(base + zname)
        # ---- SHA-256 校验（sha256 资产里是多行：`<hash>  <文件名>`；取本 zip 那行）
        try:
            sha_txt = _get(base + zname + ".sha256").decode("utf-8", "replace")
            want = None
            for ln in sha_txt.splitlines():
                sp = ln.split()
                if len(sp) >= 2 and sp[-1].strip().lstrip("*") == zname:
                    want = sp[0].strip().lower()
                    break
            if want is None:
                for ln in sha_txt.splitlines():
                    sp = ln.split()
                    if sp and len(sp[0]) == 64:
                        want = sp[0].strip().lower()
                        break
            got = hashlib.sha256(data).hexdigest()
            if want and got != want:
                raise SystemExit("SHA-256 校验失败：期望 %s，实际 %s（下载可能被截断/代理篡改，重试或加 --force）"
                                 % (want, got))
            print("SHA-256 校验:", "OK" if want else "未找到匹配行（跳过）", got[:16], "…")
        except SystemExit:
            raise
        except Exception as e:
            print("警告: 取 .sha256 失败（%r），跳过校验继续解压" % (e,))
        zpath.write_bytes(data)
        print("已下载: %.2f MB -> %s" % (len(data) / 1e6, zpath))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            for fn in ("sculta.exe", "sculta-mcp.exe"):
                if fn in names:
                    z.extract(fn, BIN)
            print("已解压:", [n for n in names if n in ("sculta.exe", "sculta-mcp.exe")], "->", BIN)
        try:
            os.chmod(exe, 0o755)
        except Exception:
            pass
        if exe.is_file():
            print("sculta:", exe, "|", _ver_of(exe))
        else:
            raise SystemExit("解压后没找到 sculta.exe（zip 内容: %s）" % names)

    if want_mcp:
        cfg = {"mcpServers": {"sculta": {"command": str(mcp), "args": []}}}
        print("\n# MCP 配置片段（加到你的 AI 客户端的 mcpServers；DSH 侧由 lead/用户决定是否启用）：")
        print(json.dumps(cfg, ensure_ascii=False, indent=2))
    print("\n用法示例（在 Program 目录下）：")
    print("  work\\sculta\\bin\\sculta.exe eval --strict --out model.obj --render preview.png --draw preview.svg my.sculta")
    print("  work\\sculta\\bin\\sculta.exe eval --strict --out model.glb --scene my.sculta   # 带 UV/多部件")
    print("  python wtmesh.py 原模型.grp model.obj 输出.grp [--node fuse] [--flip-v]")
    print("（Sculta-Pipe 里让车头朝 +Y、上方朝 +Z、宽沿 X；桥接自动转成游戏局部空间 X 前/Y 左/Z 上）")


if __name__ == "__main__":
    main()
