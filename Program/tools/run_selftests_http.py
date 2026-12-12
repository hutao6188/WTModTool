# -*- coding: utf-8 -*-
"""把现有 selftest 里硬编码的本机端口重定向到 -Base（run_selftests.ps1 调用）。

为什么需要
----------
7 个现有 selftest 里有 3 个（selftest_api / selftest_tree / selftest_mesh）把
`http://127.0.0.1:8850` 写死在源码里，而重构验证要能在沙箱 8851 上跑同一批用例。
本运行器只在进程内 patch `urllib.request.urlopen`：凡是"指向本机 loopback"的请求，
一律改到目标 Base 的 scheme/host/port，其它地址原样放行；**selftest 源码一行不改**。

用法
----
  python tools/run_selftests_http.py http://127.0.0.1:8851 selftest_api.py [参数...]
"""
import runpy
import sys
import urllib.parse
import urllib.request

LOOPBACK = ("127.0.0.1", "localhost", "::1", "0.0.0.0")


def _target(base):
    t = urllib.parse.urlsplit(base)
    if t.scheme not in ("http", "https") or not t.hostname:
        raise ValueError("Base 不合法（要 http://host:port）：%r" % base)
    port = t.port or (443 if t.scheme == "https" else 80)
    return t.scheme, t.hostname, port


def _rewrite(url, target):
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if host not in LOOPBACK:
        return url
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if (parts.scheme, host, port) == target:
        return url
    netloc = "%s:%d" % (target[1], target[2])
    return urllib.parse.urlunsplit((target[0], netloc, parts.path, parts.query, parts.fragment))


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    if len(sys.argv) < 3:
        print("用法: python tools/run_selftests_http.py <base-url> <selftest_xxx.py> [参数...]")
        return 2
    base, script = sys.argv[1], sys.argv[2]
    rest = sys.argv[3:]
    try:
        target = _target(base)
    except ValueError as e:
        print(str(e))
        return 2

    orig_urlopen = urllib.request.urlopen

    def patched(url, *a, **kw):
        if isinstance(url, str):
            url = _rewrite(url, target)
        elif hasattr(url, "full_url"):
            try:
                url.full_url = _rewrite(url.full_url, target)
            except Exception:
                pass
        return orig_urlopen(url, *a, **kw)

    urllib.request.urlopen = patched
    sys.argv = [script] + rest
    print("[http] Base=%s → 运行 %s%s"
          % (base, script, (" " + " ".join(rest)) if rest else ""))
    # runpy 会以 __main__ 执行；脚本里的 sys.exit 会原样冒泡成本进程退出码
    runpy.run_path(script, run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main())
