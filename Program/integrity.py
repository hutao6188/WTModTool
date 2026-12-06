# -*- coding: utf-8 -*-
"""免费声明 / 防篡改锚点。

本模组为免费创作。此处把「免费声明」正文与其 SHA-256 绑定：
  * 页面里的水印（#wm 的 data-notice）必须与 NOTICE 完全一致；
  * 一旦正文被改动（例如被人改成“收费版”或删掉声明），哈希失配，
    server 进入“文件已损坏”状态：拒绝保存 / 拒绝安装，并在页面顶部提示。

注意：这是**威慑性**的自检，不是密码学级别的版权保护——源码在本地，
有决心的人总能改掉检查本身。但它能保证：任何“只改声明文字就想拿去卖”的
粗暴篡改都会让工具直接不可用。
"""
import hashlib
import re

# ---- 正文（唯一事实来源）
NOTICE = "本模组为免费创作，任何收费售卖均为诈骗，谨防上当受骗"

# ---- 期望哈希：拆成两段，篡改任一段都会失配（避免“整段替换”式简单篡改）
_H1 = "8049a7f8b9751e9ccd52dee4f93bb1e1"
_H2 = "6ee1ab1712592c305b2a56d7f488501d"

# ---- 页面水印元素的 id / 属性名
WM_ID = "wm"
WM_ATTR = "data-notice"


def expected_hash():
    return _H1 + _H2


def sha256_text(text):
    return hashlib.sha256(str(text).strip().encode("utf-8")).hexdigest()


def verify_text(text):
    """正文是否与锚定哈希一致。"""
    try:
        return sha256_text(text) == expected_hash()
    except Exception:
        return False


_NOTICE_RE = re.compile(
    r'id="%s"[^>]*?\b%s="([^"]*)"' % (WM_ID, WM_ATTR))
_NOTICE_RE2 = re.compile(
    r'\b%s="([^"]*)"[^>]*?id="%s"' % (WM_ATTR, WM_ID))


def extract_notice(html):
    """从页面 HTML 里抽出水印正文（#wm 的 data-notice）。"""
    m = _NOTICE_RE.search(html) or _NOTICE_RE2.search(html)
    return m.group(1) if m else None


def check_html_file(path):
    """校验页面文件的水印正文 → (ok, 说明)。

    文件里水印元素缺失 = 声明被删除 = 视为损坏。
    """
    try:
        html = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return False, "无法读取页面文件：%r" % (e,)
    txt = extract_notice(html)
    if txt is None:
        return False, "页面缺少免费声明水印（已被删除）"
    if not verify_text(txt):
        return False, "免费声明水印被篡改（哈希失配）"
    return True, "免费声明完整"


# ---- 用于「自我攻防测试」的篡改用例
def _selftest():
    ok = verify_text(NOTICE)
    bad = verify_text(NOTICE.replace("免费", "收费"))
    missing = verify_text("")
    return ok and (not bad) and (not missing)


if __name__ == "__main__":
    print("NOTICE =", NOTICE)
    print("hash   =", expected_hash())
    print("selftest =", _selftest())
