# -*- coding: utf-8 -*-
"""WT 改模工具 —— 便捷更新（检查更新 + 分阶段自更新）。

设计要点（对应需求「便捷更新」）：
* **版本源**：以 `api.github.com` 的仓库 contents 接口读 `wtlib.py` 里的 `TOOL_VERSION`
  为主要通道（自带 git blob sha1 可校验）；`raw.githubusercontent.com` 作为省流量的
  首选试探——它常被 DNS 污染（实测直连 ConnectionReset），连不上就自动落到 api 通道。
* **下载源**：优先 GitHub Release 的 `WTModTool-正式版vX.Y.Z.zip`；仓库还没建 Release 时
  自动落到 `codeload.github.com` 的源码 zip（同样能拿到全部工具文件）。
* **只替换代码文件**：白名单扩展名（.py/.html/.js/.mjs/.bat/.cmd/.ps1/.dll），
  `.json`/`.md`/`.log`/`.png` 等一律不动；`config.json`、`cache/`、`work/`、`logs/`、
  `data/`、`_cross_nation.json`、`_change_country.json`、`_custom_weapons.json`、
  `_server_errors.log`、`.wttool-*`、`_before-*`、下划线开头的开发脚本等**绝不覆盖**。
* **分阶段可回滚**：备份（sha256 清单）→ 替换 → 校验（py_compile + 免费声明水印）→ 失败回滚。
* **自更新自身文件**：Python 进程启动后即读完 .py 源码并关闭句柄，磁盘上的 .py/.html/.bat
  可安全覆盖；`daKernel-dev.dll` 若正被 3D 视图加载则会被锁定 → 记为 deferred，重启后补上。

本模块只依赖标准库 + 同目录的 `integrity.py`（纯函数），可脱离 server 单独测试：
    python updater.py            # 只跑纯函数自测（版本比较 / 路径过滤），不联网
"""
import os
import re
import io
import sys
import json
import time
import base64
import hashlib
import shutil
import ssl
import tempfile
import zipfile
import subprocess
import urllib.request
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent

OWNER = "hutao6188"
REPO = "WTModTool"
BRANCH = "main"
RAW_BASE = "https://raw.githubusercontent.com/%s/%s/%s" % (OWNER, REPO, BRANCH)
API_BASE = "https://api.github.com/repos/%s/%s" % (OWNER, REPO)
CODELOAD_URL = "https://codeload.github.com/%s/%s/zip/refs/heads/%s" % (OWNER, REPO, BRANCH)
_RELEASE_FNAME = "WTModTool-正式版v%s.zip"

TIMEOUT = 25
_MAX_VERSION_BYTES = 4 * 1024 * 1024      # wtlib.py 约 200KB，放宽到 4MB
_MAX_PACKAGE_BYTES = 256 * 1024 * 1024    # 整包上限 256MB
_USER_AGENT = "WTModTool-updater/1.0"

_VERSION_RE = re.compile(r'^TOOL_VERSION\s*=\s*["\']([^"\']+)["\']', re.M)
_WATERMARK_RE = re.compile(r'id="wm"[^>]*?\bdata-notice="([^"]*)"'
                           r'|\bdata-notice="([^"]*)"[^>]*?id="wm"')
# 免费声明正文的期望 sha256（与 integrity.py / index.html 内联自检一致）
_NOTICE_SHA = "8049a7f8b9751e9ccd52dee4f93bb1e16ee1ab1712592c305b2a56d7f488501d"

# 只覆盖这些扩展名的代码/静态文件。.json 不在其中 → config.json / 各种 manifest 天然保留。
REPLACE_EXTS = {".py", ".html", ".js", ".mjs", ".bat", ".cmd", ".ps1", ".dll"}

# fix341（6）：更新只允许这些 Program 子目录（顶层代码文件另按 REPLACE_EXTS 白名单）
UPDATE_ALLOWED_DIRS = ("app", "web", "tools")

# 顶层目录黑名单：用户数据 / 运行时产物 / 开发资料，绝不进入、绝不删除。
PRESERVE_DIRS = {
    "cache", "work", "logs", "data", "__pycache__", ".git",
    "docs", "_gui_offline", "_tree_src", "_verify",
}

# 检查/更新结果的内存缓存（避免玩家连点按钮反复打 GitHub）
_CHECK_CACHE = {"ts": 0.0, "result": None}


def _git_blob_sha1(content):
    """git blob 对象的 sha1 = sha1("blob <size>\\0" + content)。api.github.com 的 sha 就是这个。"""
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _ver_tuple(v):
    """版本号 → 可比较的整数元组（v3.5.3 / 3.5.3 / 3.5.3-beta2 都能安全处理）。"""
    s = (str(v or "")).strip().lstrip("vV")
    out = []
    for p in re.split(r"[^0-9]+", s):
        if p == "":
            continue
        try:
            out.append(int(p))
        except Exception:
            break
    while len(out) < 3:
        out.append(0)
    return tuple(out)


def version_compare(a, b):
    """a>b → 1，相等 → 0，a<b → -1。"""
    ta, tb = _ver_tuple(a), _ver_tuple(b)
    return (ta > tb) - (ta < tb)


def _insecure_allowed(explicit=False):
    """显式不安全开关：allow_insecure=True 或环境变量 WTTOOL_ALLOW_INSECURE_TLS=1。默认严格校验。"""
    try:
        if explicit:
            return True
        return str(os.environ.get("WTTOOL_ALLOW_INSECURE_TLS") or "").strip() in ("1", "true", "yes")
    except Exception:
        return False


def _http_get(url, max_bytes=_MAX_PACKAGE_BYTES, allow_insecure=False):
    """GET 一个 URL，返回 bytes；超时/超长/网络错误都抛异常（中文可读）。

    fix341（6 更新安全）：默认只走 ssl.create_default_context() 严格校验证书；
    校验失败不再静默降级 CERT_NONE → 直接报错并提示显式开关（allow_insecure=True /
    环境变量 WTTOOL_ALLOW_INSECURE_TLS=1，仅兼容代理时使用，风险自负）。
    """
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT,
                                               "Accept": "*/*"})

    def _once(ctx):
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
            data = r.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise RuntimeError("响应超过 %d 字节，已中止" % max_bytes)
            return data

    try:
        return _once(ssl.create_default_context())
    except Exception as e:
        if isinstance(e, urllib.error.HTTPError):
            raise RuntimeError("HTTP %s：%s" % (e.code, url))
        last = e
        # 证书/SSL 相关失败：默认拒绝；只有显式开关才尝试放宽校验（CERT_NONE）
        ssl_fail = isinstance(e, ssl.SSLError) or isinstance(e, ssl.CertificateError) or "CERTIFICATE" in str(e).upper() or "SSL" in str(e).upper()
        if ssl_fail:
            if not _insecure_allowed(allow_insecure):
                raise RuntimeError(
                    "HTTPS 证书校验失败（%s）：已拒绝不安全的自动降级。"
                    "如确因公司代理/自签证书需要兼容，请显式传 allow_insecure=True 或设置环境变量 "
                    "WTTOOL_ALLOW_INSECURE_TLS=1（中间人风险自负）" % str(e)[:180])
            try:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                return _once(ctx)
            except Exception as e2:
                if isinstance(e2, urllib.error.HTTPError):
                    raise RuntimeError("HTTP %s：%s" % (e2.code, url))
                last = e2
        raise RuntimeError("下载失败（%s）：%s" % (url, last))


def _http_get_json(url, allow_insecure=False):
    return json.loads(_http_get(url, _MAX_VERSION_BYTES, allow_insecure=allow_insecure).decode("utf-8", "replace"))



def _read_version_from_text(text):
    m = _VERSION_RE.search(text or "")
    return m.group(1).strip() if m else None


def _read_version_from_file(path):
    return _read_version_from_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def _read_version_from_dir(root):
    return _read_version_from_file(Path(root) / "wtlib.py")


def _fetch_remote_version():
    """读 GitHub 上的最新版本号 → {version, source, verified, sha1, note}。失败抛异常。"""
    errs = []
    # 1) raw（纯文本、省流量；DNS 污染时秒挂，不影响后续）
    try:
        data = _http_get(RAW_BASE + "/wtlib.py", _MAX_VERSION_BYTES)
        v = _read_version_from_text(data.decode("utf-8", "replace"))
        if v:
            return {"version": v, "source": "raw", "verified": False,
                    "sha1": None, "note": "raw.githubusercontent.com"}
    except Exception as e:
        errs.append("raw:%s" % e)
    # 2) api.github.com contents（raw 被墙时的主通道；带 git blob sha1 可校验完整性）
    try:
        j = _http_get_json(API_BASE + "/contents/wtlib.py?ref=" + BRANCH)
        raw = base64.b64decode("".join((j.get("content") or "").split()))
        v = _read_version_from_text(raw.decode("utf-8", "replace"))
        if v:
            sha1 = _git_blob_sha1(raw)
            return {"version": v, "source": "api",
                    "verified": sha1 == (j.get("sha") or ""),
                    "sha1": sha1, "note": "api.github.com"}
    except Exception as e:
        errs.append("api:%s" % e)
    raise RuntimeError("读不到 GitHub 上的最新版本号（%s）" % "；".join(errs))


def check_update(local_version):
    """对照 GitHub 最新版 → 是否有更新。失败也返回结构化结果（ok=False），不抛异常。"""
    try:
        remote = _fetch_remote_version()
    except Exception as e:
        return {"ok": False, "current": str(local_version), "latest": None,
                "hasUpdate": False, "latestNewer": False, "source": None,
                "verified": False, "note": None, "error": str(e),
                "checkedAt": int(time.time())}
    latest = remote["version"]
    newer = version_compare(latest, local_version) > 0
    return {"ok": True, "current": str(local_version), "latest": latest,
            "hasUpdate": newer, "latestNewer": newer,
            "source": remote.get("source"), "verified": remote.get("verified"),
            "sha1": remote.get("sha1"), "note": remote.get("note"), "error": None,
            "checkedAt": int(time.time())}


def check_update_cached(local_version, max_age=60):
    """带 60 秒内存缓存的检查（前端按钮连点不重复打 GitHub）。"""
    now = time.time()
    if _CHECK_CACHE["result"] is not None and (now - _CHECK_CACHE["ts"]) < max_age:
        r = dict(_CHECK_CACHE["result"])
        r["current"] = str(local_version)
        r["hasUpdate"] = version_compare(r.get("latest") or "", local_version) > 0
        r["latestNewer"] = r["hasUpdate"]
        return r
    r = check_update(local_version)
    _CHECK_CACHE["ts"] = now
    _CHECK_CACHE["result"] = dict(r)
    return r


def _release_urls(version):
    """候选 Release 下载地址（tag 可能是 vX.Y.Z 或 X.Y.Z）。"""
    fname = _RELEASE_FNAME % version
    q = urllib.parse.quote(fname)
    return [
        ("https://github.com/%s/%s/releases/download/v%s/%s" % (OWNER, REPO, version, q),
         "release"),
        ("https://github.com/%s/%s/releases/download/%s/%s" % (OWNER, REPO, version, q),
         "release"),
    ]


def release_asset_info(version, allow_insecure=False):
    """从 GitHub API 的 release asset 取 sha256 digest（修复建议 6：发布清单 sha256 钉死）。
    返回 {"sha256": "<hex 或空>", "url": browser_download_url 或 None, "name": ...}。
    取不到（无 Release / API 限流 / 旧接口无 digest）→ sha256 为空，由调用方标记 sha256Verified=false。
    """
    want = _RELEASE_FNAME % str(version)
    for tag in ("v%s" % version, str(version)):
        try:
            j = _http_get_json(API_BASE + "/releases/tags/" + urllib.parse.quote(tag), allow_insecure=allow_insecure)
            assets = j.get("assets") or []
            hit = next((a for a in assets if str(a.get("name")) == want), None)
            if hit is None:
                hit = next((a for a in assets if str(a.get("name") or "").lower().endswith(".zip")), None)
            if hit:
                dig = str(hit.get("digest") or "")
                sha = dig.split(":", 1)[1].lower() if dig.lower().startswith("sha256:") else ""
                if sha and not re.match(r"^[0-9a-f]{64}$", sha):
                    sha = ""
                return {"sha256": sha, "url": hit.get("browser_download_url"), "name": str(hit.get("name") or "")}
        except Exception:
            continue
    return {"sha256": "", "url": None, "name": ""}


def download_package(version, allow_insecure=False):
    """下载最新包 → (bytes, url, kind, meta)。

    fix341：优先 GitHub API 的 release asset（带 sha256 digest 的通道）；sha256 与发布清单不符 → 直接拒绝。
    meta = {"sha256": 实得, "expected": 发布清单 sha, "verified": bool}。Release 无 digest 或走 codeload
    兜底时 verified=False（结果里会明确标出，不再声称「已校验 sha256」）。
    """
    errs = []
    info = release_asset_info(version, allow_insecure=allow_insecure)
    expected = str(info.get("sha256") or "").lower()
    urls = list(_release_urls(version))
    if info.get("url") and info["url"] not in [u for u, _ in urls]:
        urls.insert(0, (info["url"], "release-api"))
    for url, kind in urls:
        try:
            data = _http_get(url, _MAX_PACKAGE_BYTES, allow_insecure=allow_insecure)
            got = hashlib.sha256(data).hexdigest()
            if expected and got.lower() != expected:
                raise RuntimeError("更新包 sha256 与发布清单不符（实得 %s…，清单 %s…），已拒绝" % (got[:16], expected[:16]))
            meta = {"sha256": got, "expected": expected, "verified": bool(expected and got.lower() == expected)}
            return data, url, kind, meta
        except Exception as e:
            errs.append("%s(%s)" % (kind, e))
    try:
        data = _http_get(CODELOAD_URL, _MAX_PACKAGE_BYTES, allow_insecure=allow_insecure)
        got = hashlib.sha256(data).hexdigest()
        meta = {"sha256": got, "expected": expected, "verified": bool(expected and got.lower() == expected)}
        if expected and got.lower() != expected:
            raise RuntimeError("codeload 包 sha256 与发布清单不符（%s…≠%s…），已拒绝" % (got[:16], expected[:16]))
        return data, CODELOAD_URL, "source", meta
    except Exception as e:
        errs.append("codeload(%s)" % e)
    raise RuntimeError("下载更新包失败（%s）" % "；".join(errs))


_ZIP_MAX_TOTAL_UNCOMPRESSED = 512 * 1024 * 1024   # 解压总大小上限
_ZIP_MAX_MEMBERS = 20000


def _zip_member_error(name):
    """zip 成员路径安全校验：返回错误原因，或 None（合法相对路径）。"""
    raw = str(name or "")
    if "\x00" in raw:
        return "包含 NUL"
    n = raw.replace("\\", "/")
    if n.startswith("/"):
        return "绝对路径"
    if re.match(r"^[A-Za-z]:", n):
        return "带盘符的路径"
    parts = [x for x in n.split("/") if x not in ("", ".")]
    if any(x == ".." for x in parts):
        return "包含 ..（路径穿越）"
    if not parts:
        return "空路径"
    return None


def _extract(zip_bytes, dest):
    """fix341（6）：解压前校验每个成员路径（拒绝 .. / 绝对路径 / 盘符 / 符号链接 / 超限）→ zip slip 防护。"""
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    infos = zf.infolist()
    if len(infos) > _ZIP_MAX_MEMBERS:
        raise RuntimeError("更新包成员过多（%d > %d），已拒绝" % (len(infos), _ZIP_MAX_MEMBERS))
    total = 0
    dest_resolved = Path(dest).resolve()
    for info in infos:
        nm = info.filename
        err = _zip_member_error(nm)
        if err:
            raise RuntimeError("更新包包含非法成员路径（%s）：%r —— 已拒绝解压" % (err, nm))
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:      # symlink
            raise RuntimeError("更新包包含符号链接成员：%r —— 已拒绝解压" % nm)
        total += int(info.file_size or 0)
        if total > _ZIP_MAX_TOTAL_UNCOMPRESSED:
            raise RuntimeError("更新包解压后超过上限（%d 字节），已拒绝" % _ZIP_MAX_TOTAL_UNCOMPRESSED)
        n = nm.replace("\\", "/")
        target = (dest_resolved / n).resolve()
        try:
            ok = (target == dest_resolved) or (dest_resolved in target.parents)
        except Exception:
            ok = False
        if not ok:
            raise RuntimeError("更新包成员路径越出解压目录：%r —— 已拒绝解压" % nm)
    bad = zf.testzip()
    if bad is not None:
        raise RuntimeError("更新包已损坏（zip 校验失败：%s）" % bad)
    zf.extractall(dest)
    return zf


def _locate_root(extract_dir):
    """找到解压树里含 server.py + wtlib.py 的目录（顶层可能是 WTModTool-main/ 或正式版vX.Y.Z/）。"""
    hits = sorted(Path(extract_dir).rglob("wtlib.py"))
    for h in hits:
        d = h.parent
        if (d / "server.py").is_file() and (d / "web" / "index.html").is_file():
            return d
    if hits:
        return hits[0].parent
    raise RuntimeError("包里找不到 wtlib.py / server.py，无法更新")


def _should_skip(rel):
    """rel = 相对工具目录的 POSIX 路径。返回 True 表示绝不覆盖。"""
    parts = rel.replace("\\", "/").split("/")
    if not parts or not parts[-1]:
        return True
    name = parts[-1]
    # 隐藏文件 / 下划线开头（开发脚本、_cross_nation.json、_server_errors.log …）
    if name.startswith(".") or name.startswith("_"):
        return True
    top = parts[0]
    if top in PRESERVE_DIRS:
        return True
    if top.startswith(".") or top.startswith("_") or top.startswith("宣传图文"):
        return True
    if rel in ("config.json",):
        return True
    # fix341（6）：路径白名单 —— 只允许更新 Program 代码目录（app/web/tools）+ 顶层代码文件；
    # 其它目录（docs/其它自定义目录等）一律跳过，避免更新误覆盖数据/文档。
    if len(parts) > 1 and top not in UPDATE_ALLOWED_DIRS:
        return True
    if ".." in parts or rel != rel.strip():
        return True
    # 只覆盖代码/静态白名单扩展名；.json/.md/.log/.txt/.png/.avif 等一律不动
    if Path(name).suffix.lower() not in REPLACE_EXTS:
        return True
    return False


def _collect_stage_files(root):
    """遍历解压树，收集要替换的文件（按 _should_skip 过滤）。返回 [{rel, stage}]。"""
    out = []
    base = Path(root)
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(base).as_posix()
        if _should_skip(rel):
            continue
        out.append({"rel": rel, "stage": p})
    return out


def _plan_replace(root, tool_dir):
    """生成替换计划：补齐本地路径、本地是否存在、替换前 sha256。"""
    plan = []
    root_res = Path(tool_dir).resolve()
    for it in _collect_stage_files(root):
        rel = str(it["rel"] or "")
        if _zip_member_error(rel) or (".." in rel.replace("\\", "/").split("/")):
            raise RuntimeError("替换计划包含非法相对路径：%r" % rel)
        tool_path = (Path(tool_dir) / rel)
        try:
            rp = tool_path.resolve()
            if root_res not in rp.parents:
                raise RuntimeError("替换目标越出工具目录：%r" % rel)
        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError("替换目标路径无法解析：%r（%r）" % (rel, e))
        existed = tool_path.is_file()
        before = None
        if existed:
            try:
                before = _sha256(tool_path.read_bytes())
            except Exception:
                before = None
        plan.append({"rel": it["rel"], "stage": it["stage"], "tool": tool_path,
                     "existed": existed, "before": before})
    return plan


def _check_stage_integrity(root):
    """解压树里 web/index.html 的免费声明水印是否完整（防篡改/防下到假包）。"""
    html = Path(root) / "web" / "index.html"
    if not html.is_file():
        return False, "包里缺 web/index.html"
    try:
        txt = html.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return False, "读 web/index.html 失败：%r" % (e,)
    m = _WATERMARK_RE.search(txt)
    notice = (m.group(1) or m.group(2)) if m else None
    if notice is None:
        return False, "包里页面缺少免费声明水印"
    if _sha256(notice.encode("utf-8")) != _NOTICE_SHA:
        return False, "免费声明水印被篡改"
    return True, "免费声明完整"


def _backup(plan, tool_dir, tag):
    """把将要被覆盖的本地文件整体备份（带 sha256 清单），供失败回滚。"""
    ts = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = Path(tool_dir) / ("_before-update-%s-%s" % (tag, ts))
    backup_dir.mkdir(parents=True, exist_ok=False)
    manifest = []
    for it in plan:
        rec = {"rel": it["rel"], "existed": it["existed"], "before": it["before"]}
        if it["existed"] and it["tool"].is_file():
            dst = backup_dir / it["rel"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(it["tool"], dst)
            except Exception:
                rec["backedUp"] = False
        else:
            rec["backedUp"] = False
        manifest.append(rec)
    (backup_dir / "backup.json").write_text(
        json.dumps({"tag": tag, "tool": str(tool_dir), "time": ts,
                    "files": manifest}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return backup_dir, manifest


def _apply_files(plan):
    """把 staging 文件覆盖到工具目录。返回 (replaced, deferred)。"""
    replaced, deferred = [], []
    for it in plan:
        try:
            it["tool"].parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(it["stage"], it["tool"])
            replaced.append(it["rel"])
        except (PermissionError, OSError) as e:
            # 典型：daKernel-dev.dll 正被 3D 视图加载 → 文件被锁，记下等重启补
            deferred.append({"rel": it["rel"], "reason": str(e)})
    return replaced, deferred


def _verify_installed(latest, tool_dir):
    """替换后校验：py_compile 关键 .py + 水印 + 版本号一致。返回 (ok, msg)。"""
    errs = []
    # 1) 语法编译（不 import，不依赖游戏目录）
    targets = ["server.py", "wtlib.py", "updater.py"]
    paths = [str(Path(tool_dir) / t) for t in targets if (Path(tool_dir) / t).is_file()]
    if paths:
        try:
            r = subprocess.run([sys.executable, "-X", "utf8", "-m", "py_compile"] + paths,
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120)
            if r.returncode != 0:
                errs.append("编译失败：" + (r.stderr or r.stdout or "")[-800:])
        except Exception as e:
            errs.append("编译检查失败：%s" % e)
    # 2) 免费声明水印
    ok_int, msg_int = _check_stage_integrity(Path(tool_dir))
    if not ok_int:
        errs.append(msg_int)
    # 3) 版本号一致
    try:
        v = _read_version_from_dir(Path(tool_dir))
        if v != latest:
            errs.append("本地 wtlib.py 版本 %s ≠ 目标 %s" % (v, latest))
    except Exception as e:
        errs.append("读版本失败：%s" % e)
    if errs:
        return False, "；".join(errs)
    return True, "ok"


def _rollback(backup_dir, manifest, tool_dir):
    """回滚：恢复被覆盖的文件；新增的文件（原不存在）删除。"""
    for rec in manifest:
        tool = Path(tool_dir) / rec["rel"]
        try:
            if rec.get("existed") and (backup_dir / rec["rel"]).is_file():
                tool.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup_dir / rec["rel"], tool)
            elif not rec.get("existed"):
                if tool.is_file():
                    tool.unlink()
        except Exception:
            pass


def apply_update(local_version, dry_run=False, allow_insecure=False):
    """一键更新（分阶段可回滚）。返回结构化结果，尽量不抛异常。"""
    local_version = str(local_version)
    # ---- 0) 检查
    chk = check_update(local_version)
    if not chk["ok"]:
        return {"ok": False, "error": chk["error"], **{k: chk[k] for k in
                ("current", "latest", "hasUpdate", "source", "note")}}
    if not chk["hasUpdate"]:
        return {"ok": False, "message": "已是最新版", "current": local_version,
                "latest": chk["latest"], "hasUpdate": False}
    latest = chk["latest"]
    tool_dir = HERE
    tmp = None
    try:
        # ---- 1) 下载
        zip_bytes, url, kind, dlmeta = download_package(latest, allow_insecure=allow_insecure)
        # ---- 2) 解压 + 定位根目录
        tmp = tempfile.mkdtemp(prefix="wttool-upd-")
        _extract(zip_bytes, tmp)
        root = _locate_root(tmp)
        # ---- 3) 下载内容校验：包内版本 == 最新版，且水印完整
        stage_ver = _read_version_from_dir(root)
        if version_compare(stage_ver, latest) != 0:
            raise RuntimeError("包内版本 %s 与最新版 %s 不符，疑似下载到错包/被篡改"
                               % (stage_ver, latest))
        ok_int, msg_int = _check_stage_integrity(root)
        if not ok_int:
            raise RuntimeError("更新包校验不通过：" + msg_int)
        # ---- 4) 生成替换计划
        plan = _plan_replace(root, tool_dir)
        if not plan:
            raise RuntimeError("包里没有可替换的代码文件")
        if dry_run:
            return {"ok": True, "dryRun": True, "current": local_version, "latest": latest,
                    "source": url, "kind": kind, "stageVersion": stage_ver,
                    "integrity": {"ok": ok_int, "msg": msg_int},
                    "sha256": dlmeta.get("sha256"), "sha256Expected": dlmeta.get("expected"),
                    "sha256Verified": bool(dlmeta.get("verified")),
                    "allowInsecure": bool(_insecure_allowed(allow_insecure)),
                    "count": len(plan),
                    "files": [p["rel"] for p in plan]}
        # ---- 5) 备份
        backup_dir, manifest = _backup(plan, tool_dir, "v" + latest)
        # ---- 6) 替换
        replaced, deferred = _apply_files(plan)
        # ---- 7) 校验
        verify_ok, verify_msg = _verify_installed(latest, tool_dir)
        if not verify_ok:
            _rollback(backup_dir, manifest, tool_dir)
            return {"ok": False, "error": "替换后校验失败，已自动回滚：" + verify_msg,
                    "rollback": True, "backupDir": str(backup_dir),
                    "replaced": replaced, "deferred": deferred,
                    "current": local_version, "latest": latest}
        return {"ok": True, "current": local_version, "latest": latest,
                "backupDir": str(backup_dir), "replaced": replaced,
                "deferred": deferred, "restartRequired": True,
                "source": url, "kind": kind,
                "sha256": dlmeta.get("sha256"), "sha256Expected": dlmeta.get("expected"),
                "sha256Verified": bool(dlmeta.get("verified")),
                "allowInsecure": bool(_insecure_allowed(allow_insecure)),
                "message": "已更新到 v%s，重启服务后生效" % latest}
    except Exception as e:
        return {"ok": False, "error": "更新失败：" + str(e),
                "current": local_version, "latest": latest if "latest" in dir() else None}
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


# ================================================================ 自测（不联网，纯函数）
def _selftest():
    ok = True
    def t(name, cond, extra=""):
        nonlocal ok
        if not cond:
            ok = False
        print("  %s %s%s" % ("OK  " if cond else "FAIL", name, ("  " + extra) if extra else ""))

    t("version_compare 3.5.3>3.5.2", version_compare("3.5.3", "3.5.2") == 1)
    t("version_compare v3.5.3==3.5.3", version_compare("v3.5.3", "3.5.3") == 0)
    t("version_compare 3.5.2<3.5.3", version_compare("3.5.2", "3.5.3") == -1)
    t("version_compare 3.9.14>3.9.7", version_compare("3.9.14", "3.9.7") == 1)
    t("version_compare 3.9.14.1.dev>3.9.14", version_compare("3.9.14.1.dev", "3.9.14") == 1)
    t("_ver_tuple 补齐位数", _ver_tuple("3.5") == (3, 5, 0))
    t("config.json 不覆盖", _should_skip("config.json"))
    t("cache 目录不覆盖", _should_skip("cache/units.json"))
    t("work 备份不覆盖", _should_skip("work/_before-x/backup.json"))
    t("下划线脚本不覆盖", _should_skip("_pack.py"))
    t("下划线 manifest 不覆盖", _should_skip("_cross_nation.json"))
    t(".md 文档不覆盖", _should_skip("README.md"))
    t("server.py 覆盖", not _should_skip("server.py"))
    t("web/index.html 覆盖", not _should_skip("web/index.html"))
    t("web/vendor/three.module.js 覆盖", not _should_skip("web/vendor/three.module.js"))
    t("网页版.bat 覆盖", not _should_skip("网页版.bat"))
    t("daKernel-dev.dll 覆盖", not _should_skip("daKernel-dev.dll"))
    t("app/ 下的代码允许更新", not _should_skip("app/webapi/routes.py"))
    t("tools/ 下的脚本允许更新", not _should_skip("tools/check_arch.py"))
    t("白名单外目录不覆盖", _should_skip("README_other/x.py") and _should_skip("docs/foo.py"))
    t("zip 成员 .. 被拒", _zip_member_error("../evil.py") == "包含 ..（路径穿越）")
    t("zip 成员 绝对路径被拒", _zip_member_error("/etc/passwd") == "绝对路径")
    t("zip 成员 盘符路径被拒", _zip_member_error("C:/Windows/x.py") == "带盘符的路径")
    t("zip 成员 反斜杠穿越被拒", _zip_member_error("a\\..\\b.py") == "包含 ..（路径穿越）")
    t("zip 成员 正常路径通过", _zip_member_error("app/webapi/routes.py") is None)
    print("\n  " + ("自测全部通过" if ok else "自测有失败"))
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(_selftest())
