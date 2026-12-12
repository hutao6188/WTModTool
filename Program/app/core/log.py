# -*- coding: utf-8 -*-
"""app/core/log.py —— 日志 / 错误（MSG/note/错误日志/文件日志）。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path
from .paths import (LOGGER, PROGRAM_DIR, TOOL_DIR)

# ---- 日志本地化：服务端直接把日志按前端语言翻好再发，前端不必再翻（免去词表漏翻 + 抽风） ----
_I18N_CACHE = None


def _i18n_tables():
    global _I18N_CACHE
    if _I18N_CACHE is not None:
        return _I18N_CACHE
    try:
        base = os.path.join(str(PROGRAM_DIR), "web", "i18n")
        zh = json.load(open(os.path.join(base, "zh.json"), encoding="utf-8"))
        byZh, tpls = {}, {}
        for lg in ("ja", "en", "ru", "ko"):
            p = os.path.join(base, lg + ".json")
            if not os.path.isfile(p):
                continue
            d = json.load(open(p, encoding="utf-8"))
            byZh[lg] = {zh[k]: d[k] for k in zh if k in d and zh[k]}
            t = []
            for k in zh:
                if k.startswith("log.") and k in d and "{t" in zh[k]:
                    pat = re.sub(r"\\\{t\d+\\\}", "(.+?)", re.escape(zh[k]))
                    t.append((re.compile("^" + pat + "$"), zh[k], d[k]))
            t.sort(key=lambda x: -len(x[1]))
            tpls[lg] = t
        # 词表：ja 用 data-wordmap.js；en/ru/ko 用 data-wordmap-<lang>.js（若存在）
        wm_all = {}
        for lg in ("ja", "en", "ru", "ko"):
            fn = "data-wordmap.js" if lg == "ja" else "data-wordmap-%s.js" % lg
            p = os.path.join(base, fn)
            wm = {}
            if os.path.isfile(p):
                txt = open(p, encoding="utf-8").read()
                wm = json.loads(txt[txt.index("{"):].rstrip().rstrip(";"))
            wkeys = sorted(wm.keys(), key=len, reverse=True)
            wpat = re.compile("(" + "|".join(re.escape(w) for w in wkeys) + ")") if wkeys else None
            wm_all[lg] = (wm, wpat)
        _I18N_CACHE = (byZh, tpls, wm_all)
    except Exception:
        _I18N_CACHE = ({}, {}, {})
    return _I18N_CACHE


def _wm_lang(s, lang):
    byZh, tpls, wm_all = _i18n_tables()
    wm, wpat = wm_all.get(lang, ({}, None))
    if not s or wpat is None:
        return s
    return wpat.sub(lambda m: wm.get(m.group(0), m.group(0)), s)


def _wm_ja(s):
    return _wm_lang(s, "ja")


def _log_lang(line, lang):
    """一条中文日志 → 指定语言（模板 + 词表）；失败原样返回。"""
    if lang == "zh":
        return line
    byZh, tpls, wm_all = _i18n_tables()
    m = re.match(r"^(\d{2}:\d{2}:\d{2}) (.*)$", line)
    ts, body = (m.group(1), m.group(2)) if m else ("", line)
    out = None
    if body in byZh.get(lang, {}):
        out = byZh[lang][body]
    else:
        for r, zt, jt in tpls.get(lang, []):
            mm = r.match(body)
            if not mm:
                continue
            o = jt
            for i, c in enumerate(mm.groups()):
                cc = c
                if cc and any("\u4e00" <= ch <= "\u9fff" for ch in cc):
                    cc = _wm_lang(cc, lang)
                o = o.replace("{t%d}" % (i + 1), cc)
            out = o
            break
    if out is None:
        out = _wm_lang(body, lang)
    return (ts + " " if ts else "") + out


def _log_ja(line):
    return _log_lang(line, "ja")


# ---------------------------------------------------------------- API 内部错误：日志 + 短错误码
# 500 不再把完整 traceback 塞回前端（会泄露本地绝对路径/源码片段，也没人看得懂）：
# 只回 {"error": "内部错误（id=xxxxxxxx）", "id": ..., "log": ...}，完整 traceback 落到本文件。
ERRLOG = TOOL_DIR / "_server_errors.log"


API_DEBUG = (os.environ.get("WT_DEBUG") == "1")   # 环境变量强制调试（排障用）


ERRLOG_MAX = 512 * 1024                           # 超过就轮转一份 .1（避免无限长）


def _err_id():
    return hashlib.sha1(("%s-%s-%s" % (time.time(), os.getpid(), threading.get_ident()))
                        .encode("utf-8")).hexdigest()[:8]


def log_exception(eid, where, tb):
    """把完整 traceback 写到 _server_errors.log（UTF-8，编不出来就替换，绝不因日志再抛异常）。"""
    try:
        if ERRLOG.is_file() and ERRLOG.stat().st_size > ERRLOG_MAX:
            try:
                os.replace(ERRLOG, ERRLOG.with_name(ERRLOG.name + ".1"))
            except Exception:
                pass
        with open(ERRLOG, "a", encoding="utf-8", errors="replace") as f:
            f.write("\n===== %s  id=%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), eid, where))
            f.write(tb or "")
            f.write("\n")
    except Exception:
        pass
    # 同一份 traceback 也进滚动日志（P1-6）：_server_errors.log 只留最近一次轮转范围，
    # 长期证据在 logs/server.log* 里。
    try:
        if LOGGER is not None:
            LOGGER.error("内部错误 id=%s %s\n%s", eid, where, tb or "")
    except Exception:
        pass


def api_error_payload(e, where="", debug=False):
    """构造 500 响应体：默认简短，debug=True（?debug=1 / WT_DEBUG=1）才带 trace。"""
    eid = _err_id()
    tb = traceback.format_exc()
    log_exception(eid, where, tb if tb and tb.strip() != "NoneType: None" else repr(e))
    body = {"error": "内部错误（id=%s）——详情见工具目录 %s「设置 → 查看错误日志」"
                      % (eid, ERRLOG.name),
            "id": eid, "log": ERRLOG.name}
    if debug:
        body["detail"] = "%s: %s" % (type(e).__name__, e)
        body["trace"] = tb[-4000:]
    return body


def read_error_log_tail(limit=120):
    """读 _server_errors.log 的尾部若干行（给「设置 → 查看错误日志」用）。"""
    try:
        if not ERRLOG.is_file():
            return []
        data = ERRLOG.read_bytes()
        if len(data) > 256 * 1024:
            data = data[-256 * 1024:]
        txt = data.decode("utf-8", "replace")
        lines = txt.splitlines()
        return lines[-max(1, min(int(limit or 120), 1000)):]
    except Exception:
        return []
